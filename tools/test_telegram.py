"""Day 1 check: sends a text message to your phone.  python -m tools.test_telegram"""
from app.notifier import TelegramNotifier

TelegramNotifier().send_text("✅ <b>Sentinel</b> is connected. Alerts will arrive here.")
print("sent — check Telegram on your phone")
