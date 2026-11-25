"""Background alert worker (producer/consumer pattern).

The video loop (producer) drops events into a queue and immediately goes back to
watching. This thread (consumer) does the slow work: database, Gemini, Telegram.
If the network is down, it retries instead of crashing the whole system.
"""
import json
import queue
import threading
import time
from datetime import datetime

from app.db import EventRow, Session

RANK = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}


class AlertWorker:
    def __init__(self, notifier=None, explainer=None, cfg=None):
        cfg = cfg or {}
        self.notifier, self.explainer = notifier, explainer
        self.min_alert = cfg.get("min_alert_severity", "MEDIUM")   # don't ping phone for LOW
        self.ai_filter = cfg.get("ai_filter", True)                # Stage 3 can mute false alarms
        self.retries = cfg.get("retries", 3)
        self.q = queue.Queue()
        self._stop = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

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
                wait = 2 ** attempt                      # exponential backoff: 2, 4, 8 s
                print(f"[worker] {what} failed ({e}); retry {attempt}/{self.retries} in {wait}s")
                time.sleep(wait)
        raise RuntimeError(f"{what} failed after {self.retries} retries")

    def _handle(self, rec):
        # 1) save event
        row = EventRow(created_at=datetime.fromisoformat(rec["time"]), camera_id=rec["camera_id"],
                       rule=rec["rule"], zone=rec["zone"], track_id=rec["track_id"],
                       risk_score=rec["risk_score"], severity=rec["severity"],
                       reasons=json.dumps(rec["reasons"]), snapshot_path=rec["snapshot"],
                       strip_path=rec.get("strip"))
        final = row.severity

        # 2) GenAI second opinion
        if self.explainer:
            try:
                ai = self._retry(lambda: self.explainer.explain(row), "Gemini")
                row.ai_suspicious, row.ai_severity = ai["suspicious"], ai["severity"]
                row.ai_summary, row.ai_action = ai["summary"], ai["action"]
                row.ai_latency_s, row.ai_tokens = ai["latency"], ai["tokens"]
                if self.ai_filter and not ai["suspicious"] and row.severity != "HIGH":
                    final = "LOW"                         # AI says normal → downgrade (never for HIGH)
                elif ai["suspicious"] and RANK[ai["severity"]] > RANK[final]:
                    final = ai["severity"]                # AI sees more danger → upgrade
                print(f"[ai] {row.rule}: suspicious={ai['suspicious']} → {final} "
                      f"({ai['latency']:.1f}s) {ai['summary']}")
            except Exception as e:
                row.error = f"ai: {e}"                    # AI down → fall back to rule severity
        row.final_severity = final
        row.muted = RANK[final] < RANK[self.min_alert]

        # 3) phone alert
        if self.notifier and not row.muted:
            try:
                self._retry(lambda: self.notifier.send_alert(row), "Telegram")
                row.alert_sent = True
                row.alert_delay_s = (datetime.now() - row.created_at).total_seconds()
                print(f"[alert] sent {final} {row.rule} in {row.alert_delay_s:.1f}s")
            except Exception as e:
                row.error = (row.error or "") + f" telegram: {e}"
        elif row.muted:
            print(f"[alert] muted {row.rule} (final severity {final})")

        with Session() as s:
            s.add(row)
            s.commit()

    def stop(self, timeout=60):
        """Finish queued alerts before exiting."""
        self._stop.set()
        self.thread.join(timeout=timeout)
