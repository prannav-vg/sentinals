"""Background alert worker (producer/consumer pattern).

The video loop (producer) drops events into a queue and immediately goes back to
watching. Worker threads (consumers) do the slow work: database, Gemini, Telegram.

Reliability rules (learned the hard way in testing — Gemini returned 503 and alerts
arrived 2 minutes late):
1. HIGH events: ALERT FIRST, explain later. The phone gets the photo instantly;
   the AI explanation follows as a second message.
2. MEDIUM/LOW events: wait for the AI (so it can filter false alarms), but only
   within a time budget. No answer in time → send on the rule's severity.
3. Several worker threads, so one slow event never blocks the next.
"""
import json
import queue
import threading
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from datetime import datetime

from app.db import EventRow, Session

RANK = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}


class AlertWorker:
    def __init__(self, notifier=None, explainer=None, cfg=None):
        cfg = cfg or {}
        self.notifier, self.explainer = notifier, explainer
        self.min_alert = cfg.get("min_alert_severity", "MEDIUM")   # don't ping phone for LOW
        self.ai_filter = cfg.get("ai_filter", True)                # Stage 3 can mute false alarms
        self.ai_budget = cfg.get("ai_budget_seconds", 12)          # max wait for AI on MEDIUM/LOW
        self.retries = cfg.get("retries", 3)
        self.q = queue.Queue()
        self._stop = threading.Event()
        self._ai_pool = ThreadPoolExecutor(max_workers=4)
        self.threads = [threading.Thread(target=self._run, daemon=True)
                        for _ in range(cfg.get("workers", 3))]
        for t in self.threads:
            t.start()

    # called from the video loop: must be instant
    def submit(self, record):
        self.q.put(record)

    def _run(self):
        while not (self._stop.is_set() and self.q.empty()):
            try:
                record = self.q.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                self._handle(record)
            except Exception as e:                       # never let one bad event kill the worker
                print(f"[worker] failed: {e}")
            self.q.task_done()

    def _retry(self, fn, what):
        for attempt in range(1, self.retries + 1):
            try:
                return fn()
            except Exception as e:
                if attempt == self.retries:
                    raise
                wait = 2 ** attempt                      # exponential backoff: 2, 4 s
                print(f"[worker] {what} failed ({str(e)[:80]}); retry {attempt}/{self.retries} in {wait}s")
                time.sleep(wait)

    def _send(self, row):
        self._retry(lambda: self.notifier.send_alert(row), "Telegram")
        row.alert_sent = True
        row.alert_delay_s = (datetime.now() - row.created_at).total_seconds()
        print(f"[alert] sent {row.final_severity} {row.rule} in {row.alert_delay_s:.1f}s")

    def _apply_ai(self, row, ai):
        row.ai_suspicious, row.ai_severity = ai["suspicious"], ai["severity"]
        row.ai_summary, row.ai_action = ai["summary"], ai["action"]
        row.ai_latency_s, row.ai_tokens = ai["latency"], ai["tokens"]
        print(f"[ai] {row.rule}: suspicious={ai['suspicious']} sev={ai['severity']} "
              f"({ai['latency']:.1f}s, {ai.get('model', '')}) {ai['summary']}")

    def _handle(self, rec):
        row = EventRow(created_at=datetime.fromisoformat(rec["time"]), camera_id=rec["camera_id"],
                       rule=rec["rule"], zone=rec["zone"], track_id=rec["track_id"],
                       risk_score=rec["risk_score"], severity=rec["severity"],
                       reasons=json.dumps(rec["reasons"]), snapshot_path=rec["snapshot"],
                       strip_path=rec.get("strip"))
        row.final_severity = row.severity
        with Session() as s:                   # save first → the row gets an id (used by feedback buttons)
            s.add(row)
            s.commit()

        # start the AI call in the background right away (it runs while we decide)
        future = self._ai_pool.submit(self.explainer.explain, row) if self.explainer else None

        if row.severity == "HIGH":
            # ---- RULE 1: alert first, explain later ----
            if self.notifier:
                try:
                    self._send(row)
                except Exception as e:
                    row.error = f"telegram: {e}"
            if future:
                try:
                    ai = future.result(timeout=60)
                    self._apply_ai(row, ai)
                    if self.notifier and row.alert_sent:
                        self.notifier.send_followup(row)          # the explanation as a 2nd message
                except Exception as e:
                    row.error = (row.error or "") + f" ai: {str(e)[:200]}"
        else:
            # ---- RULE 2: let the AI filter, within a time budget ----
            if future:
                try:
                    ai = future.result(timeout=self.ai_budget)
                    self._apply_ai(row, ai)
                    if self.ai_filter and not ai["suspicious"]:
                        row.final_severity = "LOW"                # AI says normal → downgrade
                    elif ai["suspicious"] and RANK[ai["severity"]] > RANK[row.severity]:
                        row.final_severity = ai["severity"]       # AI sees more danger → upgrade
                except FutureTimeout:
                    row.error = f"ai: no answer within {self.ai_budget}s budget"
                    print(f"[ai] {row.rule}: no answer in {self.ai_budget}s → using rule severity")
                except Exception as e:
                    row.error = f"ai: {str(e)[:200]}"
                    print(f"[ai] {row.rule}: AI unavailable → using rule severity")
            row.muted = RANK[row.final_severity] < RANK[self.min_alert]
            if row.muted:
                print(f"[alert] muted {row.rule} (final severity {row.final_severity})")
            elif self.notifier:
                try:
                    self._send(row)
                except Exception as e:
                    row.error = (row.error or "") + f" telegram: {e}"

        with Session() as s:                   # save AI + alert results
            s.merge(row)
            s.commit()

    def stop(self, timeout=90):
        """Finish queued alerts before exiting."""
        self._stop.set()
        for t in self.threads:
            t.join(timeout=timeout)
        self._ai_pool.shutdown(wait=False, cancel_futures=True)
