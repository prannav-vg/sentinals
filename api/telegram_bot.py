"""Listens for taps on the ✅ / ❌ buttons under Telegram alerts and saves them as feedback.

Uses "long polling": we ask Telegram "any new button presses?" and it holds the request
open up to 25 s until something happens. Runs as a background thread inside the API.
"""
import threading
import time
from datetime import datetime

import requests

from app.db import EventRow, Session
from app.settings import env


def save_feedback(event_id: int, label: str, source: str) -> bool:
    if label not in ("correct", "false_alarm"):
        return False
    with Session() as s:
        row = s.get(EventRow, event_id)
        if not row:
            return False
        row.feedback, row.feedback_source, row.feedback_at = label, source, datetime.now()
        s.commit()
    return True


class FeedbackListener:
    def __init__(self):
        token = env("TELEGRAM_BOT_TOKEN")
        self.enabled = bool(token)
        self.base = f"https://api.telegram.org/bot{token}"
        self.offset = 0
        self._stop = threading.Event()

    def start(self):
        if not self.enabled:
            print("[telegram] no token, feedback listener off")
            return
        threading.Thread(target=self._run, daemon=True).start()
        print("[telegram] feedback listener on")

    def stop(self):
        self._stop.set()

    def _run(self):
        while not self._stop.is_set():
            try:
                r = requests.get(f"{self.base}/getUpdates",
                                 params={"offset": self.offset, "timeout": 25,
                                         "allowed_updates": '["callback_query"]'}, timeout=35)
                for upd in r.json().get("result", []):
                    self.offset = upd["update_id"] + 1          # mark as handled
                    cq = upd.get("callback_query")
                    if cq:
                        self._handle(cq)
            except Exception as e:
                print(f"[telegram] poll error: {e}")
                time.sleep(5)

    def _handle(self, cq):
        try:
            _, event_id, label = cq.get("data", "").split(":")
            ok = save_feedback(int(event_id), label, "telegram")
        except ValueError:
            ok = False
        text = ("Thanks! Marked as ✅ correct" if label == "correct" else "Thanks! Marked as ❌ false alarm") \
            if ok else "Could not save feedback"
        requests.post(f"{self.base}/answerCallbackQuery",
                      data={"callback_query_id": cq["id"], "text": text}, timeout=10)
        print(f"[telegram] feedback event {event_id}: {label} ({'saved' if ok else 'failed'})")
