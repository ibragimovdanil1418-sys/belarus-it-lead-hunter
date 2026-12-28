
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
CHANNEL = "fuzz_by"
STATE_FILE = Path("seen_leads.json")


# Слова и направления, которые действительно относятся к разработке
TECH_KEYWORDS = {
    "сайт": 25,
    "веб-разработ": 35,
    "веб-приложен": 35,
    "мобильн приложен": 35,
    "приложен": 25,
    "telegram-бот": 40,
    "телеграм-бот": 40,
    "бота": 25,
    "crm": 30,
    "автоматизац": 30,
    "интеграц": 25,
    "api": 25,
    "программист": 35,
    "разработчик": 35,
    "backend": 30,
    "frontend": 30,
    "saas": 30,
    "mvp": 30,
    "интернет-магазин": 30,
    "личный кабинет": 30,
}

INTENT_KEYWORDS = [
    "ищем",
    "нужен",
    "нужна",
    "нужно",
    "требуется",
    "требуются",
    "заказать",
    "заказчик",
    "ищу исполнителя",
    "ищу разработчика",
    "создать",
    "разработать",
    "сделать",
    "разработка",
]

DESIGN_ONLY = [
    "графического дизайнера",
    "веб-дизайнера",
    "дизайнера",
    "иллюстратора",
    "монтажера",
    "копирайтера",
    "переводчика",
]


class TelegramParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.posts = []
        self.current = None
        self.depth = 0
        self.capture = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)

        if tag == "div":
            classes = attrs.get("class", "").split()

            if "tgme_widget_message_wrap" in classes:
                self.current = {"text": "", "url": ""}
                self.depth = 1
                self.capture = True
                return

            if self.capture:
                self.depth += 1

        if self.capture and self.current and tag == "a":
            href = attrs.get("href", "")
            if f"/{CHANNEL}/" in href:
                self.current["url"] = (
                    "https://t.me" + href
                    if href.startswith("/")
                    else href
                )

    def handle_endtag(self, tag):
        if self.capture and tag == "div":
            self.depth -= 1

            if self.depth <= 0:
                if self.current and self.current["text"].strip():
                    self.posts.append(self.current)

                self.current = None
                self.capture = False

    def handle_data(self, data):
        if self.capture and self.current:
            self.current["text"] += data


def fetch_page():
    request = urllib.request.Request(
        SOURCE,
        headers={"User-Agent": "Mozilla/5.0"}
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", errors="replace")


def get_post_id(url):
    match = re.search(rf"/{CHANNEL}/(\d+)", url)
    return int(match.group(1)) if match else 0


def clean_text(raw):
    text = html.unescape(raw)
    text = text.replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text).strip()

    # Убираем название канала в начале
    text = re.sub(
        r"^Fuzz\.by\s*\|\s*Фриланс\s*\|\s*Беларусь",
        "",
        text,
        flags=re.IGNORECASE
    ).strip()

    # Убираем реакции, просмотры и время в конце публикации
    text = re.sub(r"(?:❤|❤️)\s*\d+.*$", "", text).strip()

    return text


def analyze_post(text):
    lower = text.lower()

    matched = [
        word for word in TECH_KEYWORDS
        if word in lower
    ]

    has_intent = any(
        word in lower for word in INTENT_KEYWORDS
    )

    has_tech = bool(matched)

    # Не принимаем обычные дизайнерские и прочие вакансии
    design_only = any(
        word in lower for word in DESIGN_ONLY
    )

    if not has_intent or not has_tech:
        return 0, matched

    if design_only and not any(
        word in lower
        for word in [
            "разработчик",
            "программист",
            "crm",
            "api",
            "backend",
            "frontend",
            "автоматизац",
            "интеграц",
            "сайт",
            "приложен",
            "бот",
        ]
    ):
        return 0, matched

    score = sum(TECH_KEYWORDS[word] for word in matched)
    return min(score, 100), matched


def extract_field(text, label):
    pattern = rf"{label}\s*:\s*(.*?)(?=\s*(?:📍|🗂|⏳|📞|💰|$))"
    match = re.search(pattern, text, flags=re.IGNORECASE)

    return match.group(1).strip() if match else "Не указано"


def load_state():
    if not STATE_FILE.exists():
        return None

    try:
        data = json.loads(
            STATE_FILE.read_text(encoding="utf-8")
        )

        # Поддержка старого формата: список URL
        if isinstance(data, list):
            return {
                "last_post_id": 0,
                "processed_urls": data
            }

        return data

    except (json.JSONDecodeError, OSError):
        return None


def save_state(last_post_id, processed_urls):
    data = {
        "last_post_id": last_post_id,
        "processed_urls": sorted(set(processed_urls))
    }

    STATE_FILE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )


def send_telegram(message):
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"

    data = json.dumps({
        "chat_id": CHAT_ID,
        "text": message,
        "disable_web_page_preview": True
    }).encode("utf-8")

    request = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"}
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.loads(response.read().decode())

    if not result.get("ok"):
        raise RuntimeError("Telegram не подтвердил отправку")


def make_message(text, score, matched, url):
    city = extract_field(text, r"📍\s*Город")
    category = extract_field(text, r"🗂\s*Категория")
    price = extract_field(text, r"💰\s*Цена")
    deadline = extract_field(text, r"⏳\s*Выполнить до")
    contact = extract_field(text, r"📞\s*Контакт заказчика")

    return (
        "🟢 НОВАЯ ЗАЯВКА НА IT-РАЗРАБОТКУ\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        f"🎯 Оценка совпадения: {score}/100\n"
        f"🔎 Направления: {', '.join(matched)}\n\n"
        f"📍 Город: {city}\n"
        f"🗂 Категория: {category}\n"
        f"💰 Бюджет: {price}\n"
        f"⏳ Срок: {deadline}\n\n"
        f"📝 Описание:\n{text[:1800]}\n\n"
        f"📞 Контакт: {contact}\n\n"
        f"🔗 Источник: {url}"
    )


def main():
    print("Проверяем Fuzz.by...")

    page = fetch_page()
    parser = TelegramParser()
    parser.feed(page)

    posts = []

    for post in parser.posts:
        url = post["url"]
        post_id = get_post_id(url)

        if not url or not post_id:
            continue

        posts.append({
            "id": post_id,
            "url": url,
            "text": clean_text(post["text"])
        })

    posts.sort(key=lambda item: item["id"])

    if not posts:
        print("Публикации не найдены.")
        return

    state = load_state()

    # Первый запуск новой версии: запоминаем старые записи,
    # но не отправляем их в группу.
    if state is None or not state.get("last_post_id"):
        last_id = max(post["id"] for post in posts)

        old_urls = (
            state.get("processed_urls", [])
            if state else []
        )

        save_state(last_id, old_urls)

        print(
            f"Начальная отметка сохранена: публикация #{last_id}. "
            "Старые записи пропущены."
        )
        return

    last_id = int(state["last_post_id"])
    processed = set(state.get("processed_urls", []))

    new_posts = [
        post for post in posts
        if post["id"] > last_id
    ]

    sent = 0
    new_last_id = last_id

    for post in new_posts:
        new_last_id = max(new_last_id, post["id"])

        if post["url"] in processed:
            continue

        score, matched = analyze_post(post["text"])
        processed.add(post["url"])

        # Не отправляем слабые или неподходящие совпадения
        if score < 35:
            continue

        message = make_message(
            post["text"],
            score,
            matched,
            post["url"]
        )

        send_telegram(message)
        sent += 1

    save_state(new_last_id, processed)

    print(
        f"Проверка завершена. "
        f"Новых публикаций: {len(new_posts)}. "
        f"Отправлено заявок: {sent}."
    )


if __name__ == "__main__":
    main()
