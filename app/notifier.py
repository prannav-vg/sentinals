"""Telegram alerts via the Bot HTTP API (a REST API: we just send HTTP requests)."""
import html
import json

import requests

from app.settings import env

ICON = {"HIGH": "🚨", "MEDIUM": "⚠️", "LOW": "ℹ️"}


class TelegramNotifier:
    def __init__(self):
        self.token = env("TELEGRAM_BOT_TOKEN", required=True)
        self.chat_id = env("TELEGRAM_CHAT_ID", required=True)
        self.base = f"https://api.telegram.org/bot{self.token}"

    def send_text(self, text):
        r = requests.post(f"{self.base}/sendMessage",
                          data={"chat_id": self.chat_id, "text": text, "parse_mode": "HTML"}, timeout=15)
        r.raise_for_status()

    def send_followup(self, row):
        """Second message for HIGH alerts: the AI explanation, sent after the instant photo alert."""
        e = html.escape
        verdict = "⚠️ AI agrees: suspicious" if row.ai_suspicious else "✅ AI thinks this may be normal"
        text = (f"🤖 <b>AI review</b> of the {e(row.rule.replace('_', ' '))} alert "
                f"({row.created_at:%H:%M:%S})\n{verdict} ({e(row.ai_severity or '')})\n\n"
                f"<i>{e(row.ai_summary or '')}</i>\n👉 {e(row.ai_action or '')}")
        self.send_text(text)

    def send_alert(self, row):
        sev = row.final_severity or row.severity
        e = html.escape
        lines = [
            f"{ICON.get(sev, '')} <b>{sev}: {e(row.rule.replace('_', ' ').title())}</b>",
            f"📷 {e(row.camera_id)}" + (f" · zone <b>{e(row.zone)}</b>" if row.zone else ""),
            f"🕒 {row.created_at:%d %b %Y, %H:%M:%S}",
            f"📊 Rule score {row.risk_score}/100",
        ]
        if row.ai_summary:
            lines += ["", f"🤖 <i>{e(row.ai_summary)}</i>"]
        if row.ai_action:
            lines.append(f"👉 {e(row.ai_action)}")
        caption = "\n".join(lines)[:1024]          # Telegram caption limit
        buttons = {"inline_keyboard": [[
            {"text": "✅ Correct", "callback_data": f"fb:{row.id}:correct"},
            {"text": "❌ False alarm", "callback_data": f"fb:{row.id}:false_alarm"},
        ]]} if row.id else None
        data = {"chat_id": self.chat_id, "caption": caption, "parse_mode": "HTML"}
        if buttons:
            data["reply_markup"] = json.dumps(buttons)
        with open(row.snapshot_path, "rb") as photo:
            r = requests.post(f"{self.base}/sendPhoto", data=data,
                              files={"photo": photo}, timeout=30)
        r.raise_for_status()
