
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


# Технические направления и их вес
TECH_KEYWORDS = {
    # Разработка
    "разработ": 25,
    "программист": 30,
    "python": 30,
    "javascript": 30,
    "typescript": 25,
    "node.js": 30,
    "nodejs": 30,
    "backend": 25,
    "frontend": 25,
    "fullstack": 30,
    "full-stack": 30,

    # Продукты
    "сайт": 25,
    "веб-приложен": 30,
    "мобильн приложен": 30,
    "приложен": 20,
    "интернет-магазин": 25,
    "личный кабинет": 25,
    "saas": 25,
    "mvp": 25,
    "crm": 25,

    # Автоматизация и интеграции
    "telegram-бот": 35,
    "телеграм-бот": 35,
    "бота": 20,
    "автоматизац": 30,
    "интеграц": 25,
    "api": 25,
    "парсер": 25,
    "парсинг": 25,
    "скрипт": 20,
    "база данных": 25,
    "обработк данных": 25,

    # Тестирование
    "qa": 25,
    "тестиров": 25,
    "автотест": 30,
    "selenium": 25,
    "playwright": 25,

    # Инфраструктура
    "devops": 30,
    "docker": 20,
    "ci/cd": 25,
    "сервер": 15,
    "развертыван": 20,
    "развёртыван": 20,

    # AI и аналитика
    "искусственн интеллект": 25,
    "нейросет": 25,
    "machine learning": 25,
    "машинное обучение": 25,
    "ai-интеграц": 30,
}


# Признаки реального заказа
PROJECT_INTENT = [
    "ищем исполнителя",
    "ищу исполнителя",
    "ищем разработчика",
    "ищу разработчика",
    "нужен подрядчик",
    "ищем подрядчика",
    "заказать разработку",
    "заказать сайт",
    "заказать приложение",
    "нужно разработать",
    "нужно создать",
    "требуется разработать",
    "требуется создать",
    "нужно доработать",
    "ищем специалиста для проекта",
    "есть задача",
    "есть проект",
    "нужна разработка",
    "нужна автоматизация",
    "требуется разработка",
    "сделать сайт",
    "создать сайт",
    "разработать сайт",
    "создать приложение",
    "разработать приложение",
    "разработать бота",
    "доработать сайт",
    "доработать приложение",
    "исправить ошибки",
    "техническое задание",
    "ищем команду разработчиков",
]


# Признаки обычного найма сотрудников
EMPLOYMENT_KEYWORDS = [
    "в штат",
    "штатный сотрудник",
    "постоянную работу",
    "постоянная работа",
    "трудоустройство",
    "оформление по тк",
    "оформление в штат",
    "график работы",
    "заработная плата",
    "зарплата",
    "оклад",
    "социальный пакет",
    "полная занятость",
    "частичная занятость",
    "резюме",
    "собеседование",
    "офисная работа",
    "удаленная работа",
    "удалённая работа",
    "junior developer",
    "middle developer",
    "senior developer",
    "ищем в команду сотрудника",
    "вакансия",
]


# Признаки сотрудничества, которое пока не интересует
COOPERATION_KEYWORDS = [
    "ищем партнера",
    "ищу партнера",
    "ищем партнёра",
    "ищу партнёра",
    "предлагаем партнерство",
    "предлагаем партнёрство",
    "совместный проект",
    "совместная разработка",
    "взаимовыгодное сотрудничество",
    "обмен клиентами",
    "ищем субподрядчика",
    "ищу субподрядчика",
    "предлагаем сотрудничество",
    "ищем коллег",
    "ищем единомышленников",
]


# Признаки рекламы и продвижения
AD_KEYWORDS = [
    "записывайтесь на курс",
    "набор на курс",
    "обучающий курс",
    "купить курс",
    "продаем обучение",
    "продаём обучение",
    "подписывайтесь на канал",
    "регистрируйтесь на вебинар",
    "бесплатный вебинар",
    "продаю свои услуги",
    "предлагаю свои услуги",
    "продвижение моего проекта",
    "реклама моего проекта",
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
            self.current["text"] += " " + data


def fetch_page():
    request = urllib.request.Request(
        SOURCE,
        headers={"User-Agent": "Mozilla/5.0"}
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode(
            "utf-8",
            errors="replace"
        )


def get_post_id(url):
    match = re.search(rf"/{CHANNEL}/(\d+)", url)
    return int(match.group(1)) if match else 0


def clean_text(raw):
    text = html.unescape(raw)
    text = text.replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text).strip()

    text = re.sub(
        r"^Fuzz\.by\s*\|\s*Фриланс\s*\|\s*Беларусь",
        "",
        text,
        flags=re.IGNORECASE
    ).strip()

    text = re.sub(
        r"(?:❤|❤️)\s*\d+.*$",
        "",
        text
    ).strip()

    return text


def find_matches(text, keywords):
    lower = text.lower()

    return [
        word for word in keywords
        if word in lower
    ]


def analyze_post(text):
    lower = text.lower()

    tech_matches = [
        word for word in TECH_KEYWORDS
        if word in lower
    ]

    intent_matches = find_matches(
        text,
        PROJECT_INTENT
    )

    employment_matches = find_matches(
        text,
        EMPLOYMENT_KEYWORDS
    )

    cooperation_matches = find_matches(
        text,
        COOPERATION_KEYWORDS
    )

    ad_matches = find_matches(
        text,
        AD_KEYWORDS
    )

    score = sum(
        TECH_KEYWORDS[word]
        for word in tech_matches
    )

    has_tech = bool(tech_matches)
    has_intent = bool(intent_matches)

    # Явная реклама
    if ad_matches and not has_intent:
        return {
            "type": "reject",
            "score": 0,
            "reason": "Рекламная публикация",
            "tech": tech_matches
        }

    # Предложения сотрудничества
    # Исключение: если явно ищут исполнителя на конкретную задачу,
    # рассматриваем публикацию как возможный заказ.
    if cooperation_matches and not has_intent:
        return {
            "type": "reject",
            "score": 0,
            "reason": "Предложение сотрудничества",
            "tech": tech_matches
        }

    # Обычный поиск штатного сотрудника
    if employment_matches and not has_intent:
        return {
            "type": "reject",
            "score": 0,
            "reason": "Поиск штатного сотрудника",
            "tech": tech_matches
        }

    # Не найдено ни технической тематики, ни признаков заказа
    if not has_tech and not has_intent:
        return {
            "type": "reject",
            "score": 0,
            "reason": "Нет признаков IT-заказа",
            "tech": tech_matches
        }

    # Техническая тема есть, но намерение автора неясно
    if has_tech and not has_intent:
        return {
            "type": "review",
            "score": min(score, 100),
            "reason": "Есть IT-тематика, но не подтверждён поиск исполнителя",
            "tech": tech_matches
        }

    # Автор ищет исполнителя, но техническая задача неясна
    if has_intent and not has_tech:
        return {
            "type": "review",
            "score": 30,
            "reason": "Есть намерение заказать работу, но IT-направление не подтверждено",
            "tech": tech_matches
        }

    # Обычная вакансия с техническими словами
    if employment_matches and not any(
        phrase in lower
        for phrase in [
            "по договору подряда",
            "на проект",
            "разовая задача",
            "выполнить проект",
            "ищем подрядчика",
            "нужен подрядчик",
            "ищем исполнителя",
            "ищу исполнителя"
        ]
    ):
        return {
            "type": "reject",
            "score": 0,
            "reason": "Похоже на вакансию штатного специалиста",
            "tech": tech_matches
        }

    # Коммерческий заказ
    score += 25

    score = min(score, 100)

    if score >= 45:
        return {
            "type": "hot",
            "score": score,
            "reason": "Найдены признаки IT-задачи и поиска исполнителя",
            "tech": tech_matches
        }

    return {
        "type": "review",
        "score": score,
        "reason": "Недостаточно признаков для уверенного решения",
        "tech": tech_matches
    }


def extract_field(text, label):
    pattern = (
        rf"{label}\s*:\s*(.*?)"
        rf"(?=\s*(?:📍|🗂|⏳|📞|💰|$))"
    )

    match = re.search(
        pattern,
        text,
        flags=re.IGNORECASE
    )

    return match.group(1).strip() if match else "Не указано"


def load_state():
    if not STATE_FILE.exists():
        return None

    try:
        data = json.loads(
            STATE_FILE.read_text(encoding="utf-8")
        )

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
        json.dumps(
            data,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )


def send_telegram(message):
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"

    data = json.dumps({
        "chat_id": CHAT_ID,
        "text": message,
        "parse_mode": "HTML",
        "disable_web_page_preview": True
    }).encode("utf-8")

    request = urllib.request.Request(
        url,
        data=data,
        headers={
            "Content-Type": "application/json"
        }
    )

    with urllib.request.urlopen(
        request,
        timeout=30
    ) as response:
        result = json.loads(
            response.read().decode()
        )

    if not result.get("ok"):
        raise RuntimeError(
            "Telegram не подтвердил отправку"
        )


def make_message(text, analysis, url):
    city = extract_field(text, r"📍\s*Город")
    category = extract_field(text, r"🗂\s*Категория")
    price = extract_field(text, r"💰\s*Цена")
    deadline = extract_field(text, r"⏳\s*Выполнить до")
    contact = extract_field(
        text,
        r"📞\s*Контакт заказчика"
    )

    safe = lambda value: html.escape(
        str(value),
        quote=False
    )

    directions = ", ".join(
        analysis["tech"]
    ) or "Не определены"

    return (
        "<b>🟢 ГОРЯЧИЙ IT-ЛИД</b>\n"
        "━━━━━━━━━━━━━━━━━━\n\n"

        f"<b>Оценка:</b> {analysis['score']}/100\n"
        f"<b>Почему найден:</b> {safe(analysis['reason'])}\n"
        f"<b>Направления:</b> {safe(directions)}\n\n"

        f"<b>Город:</b> {safe(city)}\n"
        f"<b>Категория:</b> {safe(category)}\n"
        f"<b>Бюджет:</b> {safe(price)}\n"
        f"<b>Срок:</b> {safe(deadline)}\n\n"

        f"<b>Описание:</b>\n{safe(text[:2200])}\n\n"

        f"<b>Контакт:</b> {safe(contact)}\n\n"

        f'<b>Источник:</b> <a href="{safe(url)}">Открыть публикацию</a>'
    )


def make_review_message(text, analysis, url):
    safe = lambda value: html.escape(
        str(value),
        quote=False
    )

    directions = ", ".join(
        analysis["tech"]
    ) or "Не определены"

    return (
        "<b>🟡 IT-ПУБЛИКАЦИЯ НА ПРОВЕРКУ</b>\n"
        "━━━━━━━━━━━━━━━━━━\n\n"

        f"<b>Оценка:</b> {analysis['score']}/100\n"
        f"<b>Причина:</b> {safe(analysis['reason'])}\n"
        f"<b>Направления:</b> {safe(directions)}\n\n"

        f"<b>Описание:</b>\n{safe(text[:2200])}\n\n"

        f'<b>Источник:</b> <a href="{safe(url)}">Открыть публикацию</a>'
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

    posts.sort(
        key=lambda item: item["id"]
    )

    if not posts:
        print("Публикации не найдены.")
        return

    state = load_state()

    # Первый запуск: сохраняем текущую отметку
    # и не отправляем старые публикации.
    if state is None or not state.get("last_post_id"):
        last_id = max(
            post["id"]
            for post in posts
        )

        old_urls = (
            state.get("processed_urls", [])
            if state else []
        )

        save_state(last_id, old_urls)

        print(
            f"Начальная отметка сохранена: "
            f"публикация #{last_id}. "
            "Старые записи пропущены."
        )
        return

    last_id = int(
        state["last_post_id"]
    )

    processed = set(
        state.get("processed_urls", [])
    )

    new_posts = [
        post for post in posts
        if post["id"] > last_id
    ]

    sent_hot = 0
    sent_review = 0
    new_last_id = last_id

    for post in new_posts:
        new_last_id = max(
            new_last_id,
            post["id"]
        )

        if post["url"] in processed:
            continue

        analysis = analyze_post(
            post["text"]
        )

        processed.add(
            post["url"]
        )

        if analysis["type"] == "hot":
            message = make_message(
                post["text"],
                analysis,
                post["url"]
            )

            send_telegram(message)
            sent_hot += 1

        elif analysis["type"] == "review":
            message = make_review_message(
                post["text"],
                analysis,
                post["url"]
            )

            send_telegram(message)
            sent_review += 1

        else:
            print(
                f"Отклонено #{post['id']}: "
                f"{analysis['reason']}"
            )

        # Сохраняем обработку после каждой публикации
        save_state(
            new_last_id,
            processed
        )

    save_state(
        new_last_id,
        processed
    )

    print(
        f"Проверка завершена. "
        f"Новых публикаций: {len(new_posts)}. "
        f"Горячих лидов: {sent_hot}. "
        f"На проверку: {sent_review}."
    )


if __name__ == "__main__":
    main()
