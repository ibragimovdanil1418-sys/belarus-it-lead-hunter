
import os
import re
import json
import html
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

SOURCE = "https://t.me/s/fuzz_by"
STATE_FILE = Path("seen_leads.json")

KEYWORDS = {
    "сайт": 30,
    "разработ": 35,
    "приложен": 35,
    "telegram-бот": 40,
    "телеграм-бот": 40,
    "crm": 30,
    "автоматизац": 25,
    "интеграц": 25,
    "api": 20,
    "программ": 25,
    "веб-приложен": 35,
    "личный кабинет": 25,
    "интернет-магазин": 30,
    "saas": 30,
    "mvp": 35,
}

class TelegramParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.posts = []
        self.depth = 0
        self.current = None
        self.capture = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)

        if tag == "div":
            classes = attrs.get("class", "").split()

            if "tgme_widget_message_wrap" in classes:
                self.current = {
                    "text": "",
                    "url": ""
                }
                self.depth = 1
                self.capture = True
                return

            if self.capture:
                self.depth += 1

        if self.capture and self.current and tag == "a":
            href = attrs.get("href", "")
            if "/fuzz_by/" in href:
                self.current["url"] = "https://t.me" + href if href.startswith("/") else href

    def handle_endtag(self, tag):
        if not self.capture:
            return

        if tag == "div":
            self.depth -= 1

            if self.depth <= 0:
                if self.current and self.current["text"].strip():
                    self.posts.append(self.current)

                self.current = None
                self.capture = False

    def handle_data(self, data):
        if self.capture and self.current:
            self.current["text"] += data


def fetch_page(url):
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0"}
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", errors="replace")


def score_post(text):
    lower = text.lower()
    score = 0
    matched = []

    for keyword, points in KEYWORDS.items():
        if keyword in lower:
            score += points
            matched.append(keyword)

    return min(score, 100), matched


def load_seen():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return []


def send_telegram(text):
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"

    data = json.dumps({
        "chat_id": CHAT_ID,
        "text": text,
        "disable_web_page_preview": True
    }).encode()

    request = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"}
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.loads(response.read().decode())

    if not result.get("ok"):
        raise RuntimeError("Telegram не подтвердил отправку")


def main():
    print("Проверяем публичный источник Fuzz.by...")

    page = fetch_page(SOURCE)
    parser = TelegramParser()
    parser.feed(page)

    seen = set(load_seen())
    new_seen = set(seen)
    sent = 0

    for post in parser.posts:
        text = re.sub(r"\s+", " ", html.unescape(post["text"])).strip()
        url = post["url"]

        if not url or url in seen:
            continue

        score, matched = score_post(text)

        if score < 35:
            continue

        message = (
            "НАЙДЕНА IT-ЗАЯВКА\n\n"
            f"Оценка: {score}/100\n"
            f"Совпадения: {', '.join(matched)}\n\n"
            f"{text[:2500]}\n\n"
            f"Источник: {url}"
        )

        send_telegram(message)
        new_seen.add(url)
        sent += 1

    STATE_FILE.write_text(
        json.dumps(sorted(new_seen), ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    print(f"Проверка завершена. Отправлено новых заявок: {sent}")


if __name__ == "__main__":
    main()
