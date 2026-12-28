
import os
import re
import json
import html
import urllib.request
import urllib.error
from pathlib import Path
from datetime import datetime, date
from html.parser import HTMLParser
from zoneinfo import ZoneInfo


# --------------------------------------------------
# НАСТРОЙКИ
# --------------------------------------------------

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

STATE_FILE = Path("seen_leads.json")

MIN_TEXT_LENGTH = 20
MAX_DESCRIPTION_LENGTH = 1800

SOURCES = {
    "fuzz_by": {
        "name": "Fuzz.by",
        "url": "https://t.me/s/fuzz_by",
        "geo_required": False
    },
    "digitaltender": {
        "name": "DIGITAL Tender",
        "url": "https://t.me/s/digitaltender",
        "geo_required": True
    },
    "job_developer": {
        "name": "Фриланс для разработчиков",
        "url": "https://t.me/s/job_developer",
        "geo_required": True
    }
}


# --------------------------------------------------
# IT-НАПРАВЛЕНИЯ
# --------------------------------------------------

IT_PATTERNS = {
    "Сайты и веб-разработка": [
        r"\bсайт\b", r"веб[\s-]?сайт", r"лендинг",
        r"\blanding\b", r"интернет[\s-]?магазин",
        r"\bweb[\s-]?app\b", r"веб[\s-]?приложение",
        r"веб[\s-]?сервис", r"сайт[\s-]?(?:компании|магазин|каталог)"
    ],

    "Приложения и платформы": [
        r"мобильн\w*\s+приложен",
        r"\bandroid\b", r"\bios\b",
        r"личн\w*\s+кабинет",
        r"\bплатформ\w*", r"\bsaas\b",
        r"\bcrm\b", r"\berp\b",
        r"программн\w*\s+продукт"
    ],

    "Telegram-разработка": [
        r"telegram[\s-]?бот",
        r"телеграм[\s-]?бот",
        r"telegram\s+mini\s+app",
        r"mini[\s-]?app",
        r"\bwebapp\b",
        r"чат[\s-]?бот",
        r"бот\w*\s+(?:для|в|на)\s+(?:telegram|телеграм)"
    ],

    "Backend и программирование": [
        r"\bpython\b", r"\bjavascript\b", r"\btypescript\b",
        r"\bnode\.?js\b", r"\bbackend\b",
        r"\bback[\s-]?end\b", r"\bfrontend\b",
        r"\bfront[\s-]?end\b", r"\bfull[\s-]?stack\b",
        r"\bapi\b", r"баз\w*\s+данн",
        r"\bsql\b", r"парсер",
        r"скрипт", r"автоматизац",
        r"интеграц", r"программирован"
    ],

    "Тестирование и QA": [
        r"\bqa\b",
        r"тестирован\w*\s+(?:по|программ|приложен|сайт|сервис)",
        r"автотест", r"\bselenium\b",
        r"\bplaywright\b"
    ],

    "DevOps и инфраструктура": [
        r"\bdocker\b", r"\bci\s*/?\s*cd\b",
        r"\bdevops\b", r"деплой",
        r"развёртыван", r"развертыван",
        r"серверн\w*\s+инфраструктур",
        r"настройк\w*\s+сервер"
    ],

    "AI и нейросети": [
        r"\bai\b", r"\bии\b",
        r"нейросет", r"машинн\w*\s+обучен",
        r"\bllm\b", r"chatgpt",
        r"интеграц\w*\s+(?:с\s+)?(?:ии|нейросет|chatgpt)"
    ],

    "Поддержка и доработка": [
        r"исправлен\w*\s+(?:ошиб|баг)",
        r"\bбаги?\b",
        r"доработк\w*\s+(?:сайт|приложен|бот|сервис|платформ)",
        r"рефакторинг", r"техническ\w*\s+поддержк",
        r"исправить\s+ошибк"
    ],

    "UI/UX для цифровых продуктов": [
        r"\bui\s*/?\s*ux\b",
        r"ux[\s-]?дизайн",
        r"ui[\s-]?дизайн",
        r"дизайн\s+(?:интерфейс|приложен|сайт|личн\w*\s+кабинет)",
        r"интерфейс\s+(?:сайта|приложен|сервис)"
    ]
}


# --------------------------------------------------
# КОММЕРЧЕСКИЕ НАМЕРЕНИЯ
# --------------------------------------------------

PROJECT_INTENT = [
    r"ищем\s+исполнител",
    r"ищу\s+исполнител",
    r"ищем\s+разработчик",
    r"ищу\s+разработчик",
    r"нужен\s+разработчик",
    r"нужна\s+команда\s+разработ",
    r"нужен\s+подрядчик",
    r"ищем\s+подрядчик",
    r"заказать\s+разработ",
    r"заказ\w*\s+на\s+разработ",
    r"требуется\s+разработ",
    r"нужно\s+разработ",
    r"нужно\s+создать",
    r"необходимо\s+создать",
    r"нужн\w*\s+сделать",
    r"есть\s+(?:задача|проект)",
    r"имеется\s+(?:задача|проект)",
    r"ищем\s+специалист\w*\s+для\s+разработ",
    r"ищем\s+команду\s+для",
    r"требуется\s+исполнитель",
    r"нужен\s+исполнитель",
    r"готовы\s+оплатить",
    r"оплачиваем\w*\s+задач"
]

AMBIGUOUS_INTENT = [
    r"ищем\s+программист",
    r"ищу\s+программист",
    r"ищем\s+специалист",
    r"требуется\s+специалист",
    r"нужен\s+специалист",
    r"ищем\s+разработчик"
]

EMPLOYMENT_MARKERS = [
    r"в\s+штат",
    r"штатн\w*\s+сотрудник",
    r"трудоустройств",
    r"официальн\w*\s+трудоустройств",
    r"зарплат",
    r"оклад",
    r"резюме",
    r"график\s+работ",
    r"полная\s+занятость",
    r"частичная\s+занятость",
    r"оформление\s+по\s+трудовому",
    r"вакансия",
    r"\bjunior\b",
    r"\bmiddle\b",
    r"\bsenior\b"
]

COOPERATION_MARKERS = [
    r"ищем\s+партн[её]р",
    r"ищу\s+партн[её]р",
    r"совместн\w*\s+проект",
    r"обмен\s+клиент",
    r"обмен\s+услуг",
    r"предлагаем\s+сотрудничеств",
    r"ищем\s+субподрядчик",
    r"ищем\s+единомышленник",
    r"партн[её]рств",
    r"взаимовыгодн\w*\s+сотрудничеств"
]

AD_MARKERS = [
    r"подписывайтесь",
    r"записывайтесь\s+на\s+курс",
    r"купить\s+курс",
    r"наш\s+курс",
    r"обучаем\s+программированию",
    r"приглашаем\s+на\s+вебинар",
    r"продаём\s+обучение",
    r"продвигаем\s+свой\s+продукт"
]

NON_IT_OBJECTS = [
    r"ремонт\w*\s+(?:мебел|ковр|диван)",
    r"пошив\w*\s+(?:одежд|штор)",
    r"логотип",
    r"визитк",
    r"буклет",
    r"фирменн\w*\s+стил",
    r"дизайн\s+интерьер",
    r"интерьерн\w*\s+дизайн",
    r"архитектурн\w*\s+проект",
    r"перевод\w*\s+текст",
    r"копирайтинг",
    r"написание\s+статей"
]


# --------------------------------------------------
# ГЕОГРАФИЯ БЕЛАРУСИ
# --------------------------------------------------

BELARUS_PATTERNS = [
    r"\bбеларусь\b",
    r"\bбеларуси\b",
    r"\bбеларусью\b",
    r"\bбелорусск\w*",
    r"\bреспублика\s+беларусь\b",
    r"\bрб\b",
    r"\bминск\b",
    r"\bгомель\b",
    r"\bбрест\b",
    r"\bвитебск\b",
    r"\bгродно\b",
    r"\bмогил[её]в\b",
    r"\bбарановичи\b",
    r"\bбобруйск\b",
    r"\bборисов\b",
    r"\bпинск\b",
    r"\bмолодечно\b",
    r"\bсолигорск\b",
    r"\bbyn\b",
    r"белорусск\w*\s+руб",
    r"\+375\b",
    r"\b375\s*\(?\d{2}\)?"
]


def is_belarus_related(text):
    return any(
        re.search(pattern, text, re.I)
        for pattern in BELARUS_PATTERNS
    )


# --------------------------------------------------
# ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ
# --------------------------------------------------

def matches(text, patterns):
    return [
        pattern
        for pattern in patterns
        if re.search(pattern, text, re.I)
    ]


def today_minsk():
    return datetime.now(
        ZoneInfo("Europe/Minsk")
    ).date()


def extract_date(text):

    patterns = [
        r"(?:выполнить\s+до|срок|дедлайн|до)\s*[:\-]?\s*"
        r"(\d{1,2}\.\d{1,2}\.\d{4,})",
        r"(\d{1,2}\.\d{1,2}\.\d{4,})"
    ]

    for pattern in patterns:
        found = re.search(pattern, text, re.I)

        if not found:
            continue

        raw = found.group(1)

        try:
            parts = raw.split(".")

            if len(parts[2]) != 4:
                return None, "invalid"

            parsed = date(
                int(parts[2]),
                int(parts[1]),
                int(parts[0])
            )

            return parsed, "valid"

        except (ValueError, IndexError):
            return None, "invalid"

    return None, "none"


def extract_field(text, labels):

    for label in labels:
        pattern = (
            r"(?:^|\n)\s*" + label +
            r"\s*[:\-]\s*([^\n]+)"
        )

        found = re.search(pattern, text, re.I)

        if found:
            return found.group(1).strip()

    return "Не указано"


def clean_text(text):
    text = html.unescape(text)
    text = re.sub(r"\r", "", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def safe(value):
    return html.escape(str(value), quote=True)


def shorten(text, limit):
    text = text.strip()

    if len(text) <= limit:
        return text

    return text[:limit].rsplit(" ", 1)[0] + "..."


# --------------------------------------------------
# ПАРСЕР TELEGRAM
# --------------------------------------------------

class TelegramParser(HTMLParser):

    VOID_TAGS = {
        "br", "img", "hr", "meta", "link",
        "input", "source", "area", "base",
        "embed", "param", "track", "wbr"
    }

    def __init__(self, channel):
        super().__init__(convert_charrefs=True)

        self.channel = channel
        self.posts = []

        self.current = None
        self.wrapper_depth = 0

        self.capture_text = False
        self.text_depth = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = attrs.get("class", "").split()

        if tag == "div" and "tgme_widget_message_wrap" in classes:
            self.current = {
                "text": "",
                "url": ""
            }
            self.wrapper_depth = 1

        elif self.current is not None and tag == "div":
            self.wrapper_depth += 1

        if self.current is None:
            return

        if "tgme_widget_message" in classes:
            post_ref = attrs.get("data-post", "")

            if post_ref.startswith(self.channel + "/"):
                self.current["url"] = (
                    "https://t.me/" + post_ref
                )

        if "tgme_widget_message_text" in classes:
            self.capture_text = True
            self.text_depth = 1
            return

        if self.capture_text:
            if tag == "br":
                self.current["text"] += "\n"

            elif tag not in self.VOID_TAGS:
                self.text_depth += 1

    def handle_startendtag(self, tag, attrs):
        if self.capture_text and tag == "br":
            self.current["text"] += "\n"

    def handle_data(self, data):
        if self.current is not None and self.capture_text:
            self.current["text"] += data

    def handle_endtag(self, tag):
        if self.current is None:
            return

        if self.capture_text and tag not in self.VOID_TAGS:
            self.text_depth -= 1

            if self.text_depth <= 0:
                self.capture_text = False
                self.text_depth = 0

        if tag == "div":
            self.wrapper_depth -= 1

            if self.wrapper_depth <= 0:
                text = clean_text(self.current["text"])
                url = self.current["url"]

                if text and url:
                    self.posts.append({
                        "text": text,
                        "url": url
                    })

                self.current = None
                self.wrapper_depth = 0
                self.capture_text = False
                self.text_depth = 0


# --------------------------------------------------
# АНАЛИЗ ПУБЛИКАЦИИ
# --------------------------------------------------

def analyze_post(text):

    text_lower = text.lower()

    directions = []

    for direction, patterns in IT_PATTERNS.items():
        if matches(text_lower, patterns):
            directions.append(direction)

    intent_matches = matches(
        text_lower, PROJECT_INTENT
    )

    ambiguous_matches = matches(
        text_lower, AMBIGUOUS_INTENT
    )

    employment_matches = matches(
        text_lower, EMPLOYMENT_MARKERS
    )

    cooperation_matches = matches(
        text_lower, COOPERATION_MARKERS
    )

    ad_matches = matches(
        text_lower, AD_MARKERS
    )

    non_it_matches = matches(
        text_lower, NON_IT_OBJECTS
    )

    has_it = bool(directions)
    has_project_intent = bool(intent_matches)

    deadline, deadline_status = extract_date(text)

    deadline_expired = (
        deadline is not None
        and deadline < today_minsk()
    )

    budget = extract_field(
        text,
        [r"💰\s*цена", r"цена", r"бюджет", r"стоимость"]
    )

    city = extract_field(
        text,
        [r"📍\s*город", r"город", r"место"]
    )

    category = extract_field(
        text,
        [r"категория", r"направление"]
    )

    contact = extract_field(
        text,
        [r"контакт", r"связь", r"телефон", r"telegram"]
    )

    if contact == "Не указано":
        username = re.search(
            r"@[A-Za-z0-9_]{5,}",
            text
        )

        if username:
            contact = username.group(0)

    result = {
        "status": "reject",
        "score": 0,
        "directions": directions,
        "reasons": [],
        "deadline": deadline,
        "deadline_status": deadline_status,
        "deadline_expired": deadline_expired,
        "budget": budget,
        "city": city,
        "category": category,
        "contact": contact
    }

    if not has_it:
        if non_it_matches:
            result["reasons"].append(
                "Обнаружена услуга вне IT-разработки."
            )
        else:
            result["reasons"].append(
                "Не обнаружены признаки IT-задачи."
            )

        return result

    if employment_matches and not has_project_intent:
        result["reasons"].append(
            "Похоже на поиск штатного сотрудника."
        )
        return result

    if cooperation_matches and not has_project_intent:
        result["reasons"].append(
            "Похоже на предложение партнёрства, а не заказ."
        )
        return result

    if ad_matches and not has_project_intent:
        result["reasons"].append(
            "Похоже на рекламную публикацию."
        )
        return result

    score = 35
    score += min(len(directions) * 8, 24)

    if has_project_intent:
        score += 25
        result["reasons"].append(
            "Есть признаки поиска исполнителя для проекта."
        )

    elif ambiguous_matches:
        score += 8
        result["reasons"].append(
            "Намерение заказчика неоднозначно."
        )

    else:
        result["reasons"].append(
            "IT-задача есть, но заказ на исполнение не подтверждён."
        )

    if len(text) > 250:
        score += 5

    score = min(score, 100)
    result["score"] = score

    if deadline_expired:
        result["status"] = "review"
        result["reasons"].append(
            "Срок выполнения прошёл. Нужно проверить актуальность."
        )
        return result

    if deadline_status == "invalid":
        result["status"] = "review"
        result["reasons"].append(
            "Не удалось корректно распознать дату срока."
        )
        return result

    if has_project_intent:
        result["status"] = "hot"
        return result

    result["status"] = "review"

    return result


# --------------------------------------------------
# ФОРМИРОВАНИЕ TELEGRAM-СООБЩЕНИЙ
# --------------------------------------------------

def make_message(post, result):

    description = shorten(
        post["text"],
        MAX_DESCRIPTION_LENGTH
    )

    directions = ", ".join(
        result["directions"]
    ) or "Не определено"

    deadline = "Не указан"

    if result["deadline"] is not None:
        deadline = result["deadline"].strftime("%d.%m.%Y")

    lines = [
        "🔥 <b>НАЙДЕНА IT-ЗАЯВКА</b>",
        "",
        f"📡 <b>Источник:</b> {safe(post['source_name'])}",
        f"📊 <b>Оценка:</b> {result['score']}/100",
        f"🧩 <b>Направления:</b> {safe(directions)}",
        f"📍 <b>Город:</b> {safe(result['city'])}",
        f"📂 <b>Категория:</b> {safe(result['category'])}",
        f"💰 <b>Бюджет:</b> {safe(result['budget'])}",
        f"⏳ <b>Срок:</b> {safe(deadline)}",
        "",
        "<b>Почему найдено:</b>"
    ]

    for reason in result["reasons"]:
        lines.append("• " + safe(reason))

    lines.extend([
        "",
        "<b>Описание:</b>",
        safe(description),
        "",
        f"👤 <b>Контакт:</b> {safe(result['contact'])}",
        "",
        f'🔗 <a href="{safe(post["url"])}">Открыть источник</a>'
    ])

    return "\n".join(lines)


def make_review_message(post, result):

    description = shorten(
        post["text"],
        MAX_DESCRIPTION_LENGTH
    )

    directions = ", ".join(
        result["directions"]
    ) or "Не определено"

    lines = [
        "🔎 <b>IT-ПУБЛИКАЦИЯ — НУЖНА ПРОВЕРКА</b>",
        "",
        f"📡 <b>Источник:</b> {safe(post['source_name'])}",
        f"📊 <b>Оценка:</b> {result['score']}/100",
        f"🧩 <b>Направления:</b> {safe(directions)}",
        "",
        "<b>Причина проверки:</b>"
    ]

    for reason in result["reasons"]:
        lines.append("• " + safe(reason))

    lines.extend([
        "",
        "<b>Описание:</b>",
        safe(description),
        "",
        f"👤 <b>Контакт:</b> {safe(result['contact'])}",
        "",
        f'🔗 <a href="{safe(post["url"])}">Открыть источник</a>'
    ])

    return "\n".join(lines)


def make_geo_review_message(post):

    description = shorten(
        post["text"],
        MAX_DESCRIPTION_LENGTH
    )

    return "\n".join([
        "🌍 <b>IT-ПУБЛИКАЦИЯ — ПРОВЕРИТЬ ГЕОГРАФИЮ</b>",
        "",
        f"📡 <b>Источник:</b> {safe(post['source_name'])}",
        "",
        "Связь проекта с Беларусью не подтверждена.",
        "Автоматически горячей заявкой не считается.",
        "",
        "<b>Описание:</b>",
        safe(description),
        "",
        f'🔗 <a href="{safe(post["url"])}">Открыть источник</a>'
    ])


# --------------------------------------------------
# TELEGRAM API
# --------------------------------------------------

def send_telegram(message):

    url = (
        f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    )

    payload = {
        "chat_id": CHAT_ID,
        "text": message,
        "parse_mode": "HTML",
        "disable_web_page_preview": True
    }

    data = json.dumps(payload).encode("utf-8")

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
            response.read().decode("utf-8")
        )

    if not result.get("ok"):
        raise RuntimeError(
            "Telegram не подтвердил отправку сообщения."
        )


# --------------------------------------------------
# СОХРАНЕНИЕ ИСТОРИИ
# --------------------------------------------------

def load_state():

    if not STATE_FILE.exists():
        return {
            "last_post_id": 0,
            "processed_urls": [],
            "sources": {}
        }

    try:
        with STATE_FILE.open(
            "r",
            encoding="utf-8"
        ) as file:
            state = json.load(file)

        state.setdefault("last_post_id", 0)
        state.setdefault("processed_urls", [])
        state.setdefault("sources", {})

        return state

    except (json.JSONDecodeError, OSError):
        raise RuntimeError(
            "Не удалось прочитать seen_leads.json. "
            "Останавливаю работу, чтобы не потерять историю."
        )


def save_state(state):

    temporary = STATE_FILE.with_suffix(".tmp")

    with temporary.open(
        "w",
        encoding="utf-8"
    ) as file:
        json.dump(
            state,
            file,
            ensure_ascii=False,
            indent=2
        )

    temporary.replace(STATE_FILE)


# --------------------------------------------------
# ЗАГРУЗКА ПУБЛИКАЦИЙ
# --------------------------------------------------

def fetch_posts(channel):

    source = SOURCES[channel]

    request = urllib.request.Request(
        source["url"],
        headers={
            "User-Agent": (
                "Mozilla/5.0 "
                "(compatible; BelarusITLeadHunter/3.0)"
            )
        }
    )

    with urllib.request.urlopen(
        request,
        timeout=30
    ) as response:
        page = response.read().decode(
            "utf-8",
            errors="replace"
        )

    parser = TelegramParser(channel)
    parser.feed(page)

    posts = []

    for post in parser.posts:

        found = re.search(
            rf"{re.escape(channel)}/(\d+)$",
            post["url"]
        )

        if not found:
            continue

        post_id = int(found.group(1))

        if len(post["text"]) < MIN_TEXT_LENGTH:
            continue

        post["id"] = post_id
        post["source_name"] = source["name"]

        posts.append(post)

    unique = {
        post["id"]: post
        for post in posts
    }

    return sorted(
        unique.values(),
        key=lambda item: item["id"]
    )


# --------------------------------------------------
# ОБРАБОТКА ОДНОГО ИСТОЧНИКА
# --------------------------------------------------

def process_source(channel, state, totals):

    config = SOURCES[channel]

    print(f"\nИсточник: {config['name']}")

    posts = fetch_posts(channel)

    print(
        f"Получено публикаций: {len(posts)}"
    )

    # Для Fuzz сохраняем прежнюю структуру истории.
    if channel == "fuzz_by":
        source_state = state

    else:
        source_state = state["sources"].setdefault(
            channel,
            {
                "last_post_id": 0,
                "processed_urls": []
            }
        )

    last_id = int(
        source_state.get("last_post_id", 0)
    )

    processed = set(
        source_state.get("processed_urls", [])
    )

    # Первый запуск нового источника:
    # пропускаем старый архив.
    if last_id == 0:

        if posts:
            source_state["last_post_id"] = max(
                post["id"] for post in posts
            )

        source_state["processed_urls"] = sorted(
            processed
        )

        save_state(state)

        print(
            "Начальная отметка сохранена. "
            "Старые публикации пропущены."
        )

        return

    new_posts = [
        post for post in posts
        if post["id"] > last_id
        and post["url"] not in processed
    ]

    print(
        f"Новых публикаций: {len(new_posts)}"
    )

    for post in new_posts:

        print(
            f"Анализируем {channel} №{post['id']}..."
        )

        text = post["text"]

        totals["new"] += 1

        # География для дополнительных источников.
        if (
            config["geo_required"]
            and not is_belarus_related(text)
        ):

            send_telegram(
                make_geo_review_message(post)
            )

            totals["review"] += 1

        else:

            result = analyze_post(text)

            if result["status"] == "hot":

                send_telegram(
                    make_message(post, result)
                )

                totals["hot"] += 1

            elif result["status"] == "review":

                send_telegram(
                    make_review_message(post, result)
                )

                totals["review"] += 1

            else:
                totals["rejected"] += 1

        # Сохраняем обработанную публикацию.
        processed.add(post["url"])

        source_state["processed_urls"] = sorted(
            processed
        )[-3000:]

        source_state["last_post_id"] = post["id"]

        save_state(state)


# --------------------------------------------------
# ОСНОВНАЯ РАБОТА
# --------------------------------------------------

def main():

    print("Запускаем многоканальный поиск...")

    state = load_state()

    totals = {
        "new": 0,
        "hot": 0,
        "review": 0,
        "rejected": 0
    }

    for channel in SOURCES:

        try:
            process_source(
                channel,
                state,
                totals
            )

        except Exception as error:

            print(
                f"Ошибка источника {channel}: {error}"
            )

            # Не останавливаем остальные источники,
            # если один временно недоступен.
            continue

    print("\n========== ИТОГ ==========")
    print(f"Новых публикаций: {totals['new']}")
    print(f"Горячих заявок: {totals['hot']}")
    print(f"На проверку: {totals['review']}")
    print(f"Отклонено: {totals['rejected']}")
    print("==========================")


if __name__ == "__main__":

    try:
        main()

    except urllib.error.HTTPError as error:
        print(
            f"HTTP-ошибка: {error.code} {error.reason}"
        )
        raise

    except urllib.error.URLError as error:
        print(
            f"Ошибка подключения: {error.reason}"
        )
        raise

    except Exception as error:
        print(f"Критическая ошибка: {error}")
        raise
