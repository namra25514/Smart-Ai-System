"""Optional Telegram alert when the guard blocks an attack. Needs TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID."""
import json, os, urllib.request

def send_alert(text):
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not (token and chat):
        return False
    try:
        request = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage",
            json.dumps({"chat_id": chat, "text": text[:500]}).encode(), {"Content-Type": "application/json"})
        urllib.request.urlopen(request, timeout=10).close()
        return True
    except Exception:
        return False
