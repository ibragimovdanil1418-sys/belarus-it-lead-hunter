
import os
import json
import urllib.request
import urllib.parse

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

message = (
    "Бот Belarus IT Lead Hunter запущен!\n\n"
    "Связь с GitHub Actions установлена.\n"
    "Следующий этап — подключение источников лидов по Беларуси."
)

url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
data = urllib.parse.urlencode({
    "chat_id": CHAT_ID,
    "text": message
}).encode()

request = urllib.request.Request(url, data=data)

with urllib.request.urlopen(request, timeout=30) as response:
    result = json.loads(response.read().decode())

if not result.get("ok"):
    raise RuntimeError("Telegram не подтвердил отправку сообщения")

print("Сообщение успешно отправлено в Telegram.")
