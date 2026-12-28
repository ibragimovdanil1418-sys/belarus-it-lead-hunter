import os
import re
import json
import html
import sys
import urllib.request
import urllib.error
import urllib.parse
from pathlib import Path
from datetime import datetime, date
from html.parser import HTMLParser
from zoneinfo import ZoneInfo

# Belarus IT Lead Hunter
# Autonomous test mode: python bot.py --self-test

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")
STATE_FILE = Path("seen_leads.json")
MINSK_TZ = ZoneInfo("Europe/Minsk")
MAX_DESCRIPTION_LENGTH = 1800
MIN_TEXT_LENGTH = 20
REQUEST_TIMEOUT = 20
MAX_FETCH_PAGES = 15  # Up to 300 posts when catching up after downtime.
PROSPECT_SCAN_INTERVAL_DAYS = 7
MAX_PROSPECTS_PER_DIGEST = 8
OVERPASS_URL = "https://overpass.private.coffee/api/interpreter"
USER_AGENT = "BelarusITLeadHunter/1.1 (contact: project maintainer via Telegram bot)"

SOURCES = {
    "fuzz_by": {
        "name": "Fuzz.by",
        "url": "https://t.me/s/fuzz_by",
        "geo_required": False,
        "belarus_source": True,
        "marketplace_source": True,
    },
    "digitaltender": {
        "name": "DIGITAL Tender",
        "url": "https://t.me/s/digitaltender",
        "geo_required": True,
        "belarus_source": False,
        "marketplace_source": True,
    },
    "job_developer": {
        "name": "Фриланс для разработчиков",
        "url": "https://t.me/s/job_developer",
        "geo_required": True,
        "belarus_source": False,
        "marketplace_source": True,
    },
}

# IT technology / deliverable signals. A keyword alone never makes a lead hot.
IT_PATTERNS = [
    r"\bpython\b", r"\bjavascript\b", r"\btypescript\b", r"\bnode\.?js\b",
    r"\breact\b", r"\bvue\b", r"\bangular\b", r"\bhtml\b", r"\bcss\b",
    r"\bphp\b", r"\bjava\b", r"\bc#\b", r"\bgo\b", r"\bkotlin\b", r"\bswift\b",
    r"\bflutter\b", r"\bdart\b", r"\bruby\b", r"\blaravel\b", r"\bdjango\b", r"\bfastapi\b", r"\bflask\b",
    r"\bwordpress\b", r"\bdocker\b", r"\bkubernetes\b", r"\baws\b", r"\bazure\b",
    r"\bbackend\b", r"\bfrontend\b", r"\bfull[ -]?stack\b", r"\bapi\b",
    r"\bsql\b", r"\bpostgres(?:ql)?\b", r"\bmysql\b", r"\bmongodb\b",
    r"\btelegram\s*(?:bot|mini\s*app)\b", r"\bmini\s*app\b", r"\bweb\s*app(?:lication)?\b",
    r"\bвеб[- ]?приложени", r"\bвеб[- ]?сервис", r"\bсайт\w*\b", r"\bлендинг\w*\b", r"\bwordpress\b",
    r"\bпрограмм(?:а|ное обеспечение|ный код|ировани)\b",
    r"\bразработ\w{0,30}\b.{0,35}\b(сайт|приложени|бот|сервис|api|парсер|скрипт|crm|платформ|веб)\w*",
    r"\b(сайт|приложени|бот|сервис|api|парсер|скрипт|crm|платформ|веб)\w*.{0,35}\bразработ\w*",
    r"\bпарсер\w*\b", r"\bскрипт\w*\b",
    r"\bбаз[аы] данных\b", r"\bcrm\b", r"\bличн(?:ый|ого) кабинет\b",
    r"\bтестировани\w*\b", r"\bqa\b", r"\bdevops\b", r"\bci/?cd\b",
    r"\bавтоматизац\w*.{0,35}(?:бизнес[- ]?процесс\w*|обработк\w* заказ\w*|заявок|данных|таблиц|рутин\w*)",
    r"\b(?:бизнес[- ]?процесс\w*|обработк\w* заказ\w*|заявок|данных|таблиц|рутин\w*).{0,35}автоматизац\w*",
    r"\b(?:интеграц\w*.{0,30}(?:api|crm|сайт|сервис|систем|данных)|(?:api|crm|сайт|сервис|систем|данных).{0,30}интеграц\w*)",
    r"\b(?:ai|ии|нейросет\w*).{0,30}(?:интеграц\w*|разработ\w*|внедр\w*)",
    r"\b(?:интеграц\w*|разработ\w*|внедр\w*).{0,30}(?:ai|ии|нейросет\w*)",
    r"\bдоработ(?:ка|ать|ки)\b", r"\bисправ(?:ить|ление) ошибок\b", r"\bрефакторинг\b",
    r"\bприложени\w*\b", r"\bмобильн(?:ое|ого) приложени\w*\b", r"\bинтернет[- ]?магазин\w*\b", r"\bчат[- ]?бот\w*\b",
    r"\bобработк\w* данных\b", r"\bаналитик\w* данных\b", r"\bоблачн\w* инфраструктур\w*\b", r"\bбот\w*\b",
    r"\bплатформ\w*\b",
]

DELIVERABLE_PATTERNS = [
    r"\bсайт\w*\b", r"\bвеб[- ]?приложени\w*\b", r"\bвеб[- ]?сервис\w*\b", r"\bлендинг\w*\b", r"\bwordpress\b",
    r"\bприложени\w*\b", r"\bтелеграм\s*(?:бот|mini app)\b", r"\btelegram\s*(?:bot|mini app)\b",
    r"\bmini\s*app\b", r"\bбот\w*\b", r"\bapi\b", r"\bbackend\b", r"\bfrontend\b",
    r"\bпарсер\w*\b", r"\bскрипт\w*\b",
    r"\bбаз[аы] данных\b", r"\bcrm\b", r"\bличн\w* кабинет\b", r"\bтестировани\w*\b",
    r"\bqa\b", r"\bdevops\b", r"\bci/?cd\b", r"\bдоработ\w*\b", r"\bрефакторинг\b",
    r"\bисправ\w* ошибок\b", r"\bмобильн\w* приложени\w*\b", r"\bинтернет[- ]?магазин\w*\b",
    r"\bчат[- ]?бот\w*\b", r"\bплатформ\w*\b", r"\bобработк\w* данных\b",
]


PROJECT_INTENT = [
    r"ищем исполнител", r"ищу исполнител", r"нужен исполнител", r"нужна команд[аы]",
    r"ищем подрядчик", r"ищу подрядчик", r"нужен подрядчик", r"требуется подрядчик",
    r"(?:ищем|ищу|нужен|нужна|требуется)\s+(?:python[- ]?)?разработ\w{0,20}\s+для\b",
    r"ищем специалиста для проекта", r"нужен специалист для проекта",
    r"ищем специалиста", r"нужен специалист", r"требуется специалист",
    r"нужно внедрить", r"необходимо внедрить", r"требуется настроить", r"нужно настроить",
    r"требуется интеграция", r"нужно интегрировать", r"есть заказ", r"разместили заказ",
    r"задача\s*[:：]", r"устранить ошибк\w*", r"исправить ошибк\w*", r"нужно убрать", r"необходимо убрать",
    r"нужен\s+.{0,30}\b(?:сайт|приложени|бот|сервис|парсер|скрипт|интернет[- ]?магазин)\w*",
    r"нужна\s+.{0,30}\b(?:разработк|автоматизац|интеграц|доработк)\w*",
    r"заказать", r"заказ на", r"требуется разработать", r"нужно разработать",
    r"нужно создать", r"необходимо создать", r"нужно сделать", r"необходимо сделать",
    r"для создания", r"сделать проект", r"разработать проект",
    r"доработать", r"создать сервис", r"создать сайт", r"создать приложение",
    r"ищем специалиста для проекта", r"есть задача", r"техническое задание",
    r"выполнить проект", r"разовая задача", r"оплата за проект", r"оплата за результат",
]

# These indicate staff recruitment and are rejected, even when technical skills are mentioned.
EMPLOYMENT_MARKERS = [
    r"\bваканси\w*\b", r"\bв штат\b", r"\bштатн\w* сотрудник\w*\b",
    r"\bтрудоустройств\w*\b", r"\bоформление по тк\b", r"\bзарплат\w*\b",
    r"\bоклад\b", r"\bграфик работы\b", r"\bполная занятость\b",
    r"\bпостоянная работа\b", r"\bработа в офисе\b", r"\bищем в команду на постоянной основе\b",
    r"\bформирует команду\b", r"\bнабираем в команду\b", r"\bищем в команду\b",
]

# Reject explicit partner-seeking and collaboration offers, not product features
# such as a partner portal, partner cabinet, or referral module inside software.
HARD_COOPERATION_MARKERS = [
    r"\bищем партн[её]р\w*\b", r"\bищу партн[её]р\w*\b",
    r"\bнужен партн[её]р\w*\b", r"\bнужна партн[её]р\w*\b",
    r"\bприглашаем партн[её]р\w*\b", r"\bпредлагаем партн[её]рств\w*\b",
    r"\bсовместн(?:ая|ый|ое) разработк\w*\b",
    r"\bобмен клиентами\b", r"\bобмен услугами\b", r"\bвзаимный пиар\b",
    r"\bищем коллег\b", r"\bединомышленник\w*\b", r"\bсубподряд\w*\b",
    r"\bобъединить усилия\b",
]

COOPERATION_MARKERS = [
    r"\bпредлагаем сотрудничество\b", r"\bищем сотрудничество\b",
    r"\bсотрудничество на взаимовыгодных условиях\b", r"\bсотрудничать\b",
]

AD_MARKERS = [
    r"\bкурс\w*\s+(?:по\s+)?(?:python|программирован\w*|разработ\w*|тестирован\w*|javascript)\b",
    r"\b(?:набор|запись|регистрац\w*|приглашаем|купить|продажа|реклама).{0,40}\b(?:курс\w*|обучени\w*|вебинар\w*|интенсив\w*)",
    r"\b(?:курс\w*|обучени\w*|вебинар\w*|интенсив\w*).{0,40}\b(?:набор|запись|скидк\w*|промокод|купить|регистрируйт\w*)",
    r"\bпромокод\b", r"\bскидка\s*\d+%", r"\bрекламируем\b",
    r"\bнаш продукт\b", r"\bпопробуйте наш сервис\b",
]

NON_IT_OBJECTS = [
    r"\bлоготип\w*\b", r"\bвизитк\w*\b", r"\bбуклет\w*\b", r"\bфирменн(?:ый|ого) стиль\b",
    r"\bдизайн интерьера\b", r"\bинтерьерн\w* навигац\w*\b", r"\bремонт ковр\w*\b",
    r"\bпришить\b.*\b(тесьм|бахром)\w*\b", r"\bполиграфи\w*\b",
]

BELARUS_PATTERNS = [
    r"\bбеларус(?:ь|и|ью|ский|кая|ское)?\b", r"\bрб\b", r"\bминск\w*\b", r"\bгомел\w*\b",
    r"\bбрест\w*\b", r"\bвитебск\w*\b", r"\bгродно\w*\b", r"\bмогил[её]в\w*\b",
    r"\bбобруйск\w*\b", r"\bбаранович\w*\b", r"\bпинск\w*\b", r"\bборисов\w*\b",
    r"\bсолигорск\w*\b", r"\bжлобин\w*\b", r"\bмолодечно\w*\b", r"\bорша\b",
    r"\+375", r"\bbyr\b", r"\bbyn\b", r"\bбел\.руб\b", r"\.by\b",
]

CONTACT_PATTERNS = {
    "telegram": r"(?<![\w])@[A-Za-z0-9_]{5,32}",
    "email": r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
    "phone": r"(?<!\w)(?:\+375|\+7|\+\d{1,3})[\s()\-\d]{7,16}\d",
}

DEADLINE_CONTEXT = r"\b(?:при[её]м заявок до|принимаем до|актуально до|завершить до|срок|дедлайн|до)\b"
DATE_PATTERNS = [
    r"\b(\d{1,2})[./](\d{1,2})[./](\d{4})\b",
    r"\b(\d{4})-(\d{2})-(\d{2})\b",
]


def normalize(text):
    text = html.unescape(text or "")
    text = text.replace("ё", "е").replace("Ё", "Е")
    return re.sub(r"\s+", " ", text).strip().lower()


def has_any(text, patterns):
    return any(re.search(pattern, text, re.IGNORECASE) for pattern in patterns)


def extract_contacts(text):
    found = {}
    for kind, pattern in CONTACT_PATTERNS.items():
        values = list(dict.fromkeys(re.findall(pattern, text or "", re.IGNORECASE)))
        if values:
            found[kind] = values[:5]
    return found


def extract_budget(text):
    patterns = [
        r"(?:бюджет|оплата|стоимость|цена)\s*[:—-]?\s*(?:от\s*)?\d[\d\s.,]*(?:\s*до\s*\d[\d\s.,]*)?\s*(?:byn|byr|бел\.?\s*руб\.?|руб\.?|р\.?|usd|eur|\$|€)",
        r"(?:бюджет|оплата|стоимость|цена)\s*[:—-]?\s*(?:договорн\w*|обсужда\w*|по\s+договор[её]нност\w*)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text or "", re.IGNORECASE)
        if match:
            return re.sub(r"\s+", " ", match.group(0)).strip()
    return None


def extract_location(text):
    cities = ["Минск", "Гомель", "Брест", "Витебск", "Гродно", "Могилев", "Могилёв", "Бобруйск", "Барановичи", "Пинск", "Борисов", "Солигорск", "Жлобин", "Молодечно", "Орша"]
    for city in cities:
        if re.search(r"\b" + re.escape(city) + r"\w*\b", text or "", re.IGNORECASE):
            return city
    if has_any(normalize(text), [r"\bбеларус\w*\b", r"\bрб\b", r"\+375", r"\bbyn\b", r"\.by\b"]):
        return "Беларусь"
    return None


def extract_technologies(text):
    names = ["Python", "JavaScript", "TypeScript", "Java", "PHP", "C#", "Go", "Kotlin", "Swift", "Node.js", "React", "Vue", "Angular", "Flutter", "Dart", "Ruby", "Laravel", "Django", "FastAPI", "Flask", "WordPress", "Docker", "Kubernetes", "AWS", "Azure", "HTML", "CSS", "SQL", "PostgreSQL", "MySQL", "MongoDB", "API", "Telegram Bot", "Telegram Mini App", "QA", "DevOps", "CI/CD"]
    found = []
    for name in names:
        pattern = r"(?<![A-Za-z0-9])" + re.escape(name) + r"(?![A-Za-z0-9])"
        if re.search(pattern, text or "", re.IGNORECASE):
            found.append(name)
    return found[:10]


def extract_deadline(text, today=None):
    """Return (date, is_expired). Only explicit full dates near deadline wording count."""
    today = today or datetime.now(MINSK_TZ).date()
    source = text or ""
    for match in re.finditer(DEADLINE_CONTEXT, source, re.IGNORECASE):
        window = source[match.start():match.start() + 100]
        for pattern in DATE_PATTERNS:
            date_match = re.search(pattern, window)
            if not date_match:
                continue
            try:
                parts = date_match.groups()
                if len(parts[0]) == 4:
                    parsed = date(int(parts[0]), int(parts[1]), int(parts[2]))
                else:
                    parsed = date(int(parts[2]), int(parts[1]), int(parts[0]))
                return parsed, parsed < today
            except ValueError:
                continue
    return None, False


def is_belarus_related(text, source_config=None):
    if source_config and source_config.get("belarus_source"):
        return True
    return has_any(normalize(text), BELARUS_PATTERNS)


def analyze_post(text, source_config=None, today=None):
    """Return a stable classification dict: hot, review, reject."""
    raw = (text or "").strip()
    clean = normalize(raw)
    if len(clean) < MIN_TEXT_LENGTH:
        return {"status": "reject", "reason": "Слишком мало содержательной информации", "score": 0}

    # Clearly non-IT design/physical services are rejected unless the text also
    # contains a distinct software deliverable (e.g. UI/UX for an application).
    non_it = has_any(clean, NON_IT_OBJECTS)
    explicit_software_scope = has_any(clean, [
        r"\bразработ\w*\s+(?:новый\s+)?(?:сайт|веб[- ]?сервис|веб[- ]?приложени|приложени|бот|парсер|скрипт|платформ|crm)\w*",
        r"\bсоздать\w*\s+(?:новый\s+)?(?:сайт|веб[- ]?сервис|веб[- ]?приложени|приложени|бот|парсер|скрипт|платформ|crm)\w*",
        r"\bдоработ\w*\s+(?:сайт|приложени|бот|сервис)\w*",
        r"\b(?:ui/?ux|ux/ui)\b", r"интерфейс\w*.{0,30}(?:приложени|сайт|веб)",
        r"(?:приложени|сайт|веб).{0,30}интерфейс\w*",
        r"\b(?:исправить|устранить)\s+ошибк\w*.{0,20}сайт\w*",
    ])
    if non_it and not explicit_software_scope:
        return {"status": "reject", "reason": "Нерелевантная услуга: дизайн или физическая услуга без IT-разработки", "score": 0}

    # Ads and courses are not customer demand.
    if has_any(clean, AD_MARKERS) and not has_any(clean, [
        r"разработ\w*.{0,35}платформ\w*.{0,20}обуч",
        r"создать.{0,30}образовательн\w*.{0,20}приложени",
        r"разработ\w*.{0,30}систем\w*.{0,20}обуч",
        r"(?:создать|разработ\w*|нужно|требуется).{0,40}(?:приложени\w*|платформ\w*|систем\w*).{0,30}обуч",
    ]):
        return {"status": "reject", "reason": "Реклама курсов или чужого продукта", "score": 0}

    it_hits = [p for p in IT_PATTERNS if re.search(p, clean, re.IGNORECASE)]
    project_hits = [p for p in PROJECT_INTENT if re.search(p, clean, re.IGNORECASE)]
    has_it = bool(it_hits)
    marketplace_post = bool(source_config and source_config.get("marketplace_source")) and has_any(clean, [
        r"тип работы\s*[:：]\s*разовая", r"задача\s*[:：]", r"выполнить до\s*:",
        r"цена\s*:", r"описание\s*:", r"⚡"
    ])
    has_project = bool(project_hits) or (marketplace_post and has_any(clean, DELIVERABLE_PATTERNS))

    # Partnership / subcontract / exchange proposals are never treated as customer demand.
    if has_any(clean, HARD_COOPERATION_MARKERS):
        return {"status": "reject", "reason": "Партнёрство, совместный проект, субподряд или обмен клиентами", "score": 0}

    # The word «сотрудничество» alone may be used for a genuine commercial brief.
    contractor_intent = has_any(clean, [r"ищем исполнител", r"ищу исполнител", r"нужен исполнител", r"ищем подрядчик", r"нужен подрядчик", r"требуется подрядчик"])
    concrete_paid_project = has_project and has_it and has_any(clean, DELIVERABLE_PATTERNS) and contractor_intent
    if has_any(clean, COOPERATION_MARKERS) and not concrete_paid_project:
        return {"status": "reject", "reason": "Предложение о сотрудничестве без конкретного заказа подрядчику", "score": 0}

    if has_any(clean, EMPLOYMENT_MARKERS):
        return {"status": "reject", "reason": "Штатная вакансия, а не заказ на проект", "score": 0}

    if not has_it:
        return {"status": "reject", "reason": "Не обнаружена IT-задача", "score": 0}

    if not has_project:
        return {"status": "review", "reason": "Есть IT-тематика, но не подтверждён запрос на исполнителя", "score": 35}

    if not has_any(clean, DELIVERABLE_PATTERNS):
        return {"status": "review", "reason": "Есть запрос на IT-специалиста, но конкретная задача не описана", "score": 45}

    if marketplace_post and has_any(clean, [r"узнать\s+больше", r"подробности\s+по\s+ссылке"]) and not has_any(clean, [r"\bописание\s*:", r"\bтз\b", r"\bбюджет\b", r"\bоплата\b", r"\bсроки?\b"]):
        return {"status": "review", "reason": "Подробности проекта скрыты за внешней ссылкой; проверить оригинал", "score": 40}

    deadline, expired = extract_deadline(raw, today=today)
    if expired:
        return {"status": "review", "reason": f"Срок заявки истёк ({deadline.strftime('%d.%m.%Y')}); проверить актуальность", "score": 45, "deadline": deadline.isoformat(), "expired": True}

    if source_config and source_config.get("geo_required") and not is_belarus_related(raw, source_config):
        return {"status": "review", "reason": "География Беларуси не подтверждена", "score": 55}

    score = 65 + min(20, len(it_hits) * 5) + (10 if has_any(clean, [r"\bбюджет\b", r"\bоплат\w*\b", r"\bстоимость\b"]) else 0)
    return {"status": "hot", "reason": "Подтверждена IT-задача с намерением найти исполнителя", "score": min(score, 95), "deadline": deadline.isoformat() if deadline else None, "expired": False}


class TelegramPostParser(HTMLParser):
    """Extract Telegram public channel posts from t.me/s/<channel> HTML."""
    VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.posts = []
        self.current = None
        self.stack = []
        self.text_depth = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = set((attrs.get("class") or "").split())
        if self.current is None and tag == "div" and "tgme_widget_message" in classes and attrs.get("data-post"):
            post_ref = attrs["data-post"]
            post_id = post_ref.rsplit("/", 1)[-1]
            self.current = {"id": int(post_id) if post_id.isdigit() else 0,
                            "url": "https://t.me/" + post_ref,
                            "text_parts": [], "links": [], "published": None}
            self.stack = [(tag, False, True)]
            self.text_depth = 0
            return
        if self.current is None:
            return
        is_text = tag == "div" and "tgme_widget_message_text" in classes
        if is_text:
            self.text_depth += 1
        if self.text_depth > 0 and tag == "a" and attrs.get("href"):
            self.current["links"].append(attrs["href"])
        if tag == "time" and attrs.get("datetime"):
            self.current["published"] = attrs["datetime"]
        if tag not in self.VOID_TAGS:
            self.stack.append((tag, is_text, False))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if self.current is None:
            return
        # Find matching open tag from the inside out and close it plus malformed descendants.
        match_index = None
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                match_index = i
                break
        if match_index is None:
            return
        removed = self.stack[match_index:]
        self.stack = self.stack[:match_index]
        self.text_depth -= sum(1 for _, is_text, _ in removed if is_text)
        if self.text_depth < 0:
            self.text_depth = 0
        if any(is_wrapper for _, _, is_wrapper in removed):
            self._finish_post()

    def handle_data(self, data):
        if self.current is not None and self.text_depth > 0 and data:
            self.current["text_parts"].append(data)

    def _finish_post(self):
        post = self.current
        self.current = None
        self.stack = []
        self.text_depth = 0
        if not post:
            return
        post["text"] = re.sub(r"\s+", " ", " ".join(post.pop("text_parts"))).strip()
        post["links"] = list(dict.fromkeys(post["links"]))
        if post["id"] and post["text"]:
            self.posts.append(post)


def fetch_posts(channel, url, since_id=None):
    """Fetch recent posts and page backwards until the saved checkpoint is reached.

    Telegram's public preview normally exposes about 20 posts per page. Without
    pagination, a busy channel could publish more than 20 posts between runs and
    the bot would silently skip the older unseen posts.
    """
    unique = {}
    page_url = url
    pages = 0
    checkpoint = int(since_id or 0)

    while True:
        request = urllib.request.Request(page_url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
            page = response.read().decode("utf-8", errors="replace")

        parser = TelegramPostParser()
        parser.feed(page)
        page_posts = parser.posts
        pages += 1

        for post in page_posts:
            unique[post["id"]] = post

        if not page_posts or checkpoint <= 0:
            break

        oldest_id = min(post["id"] for post in page_posts)
        if oldest_id <= checkpoint:
            break

        if pages >= MAX_FETCH_PAGES:
            raise RuntimeError(
                f"Обнаружено более {MAX_FETCH_PAGES * 20} публикаций после сохранённой отметки "
                f"№{checkpoint}. Отметка не будет сдвинута, чтобы не потерять старые заявки."
            )

        separator = "&" if "?" in url else "?"
        page_url = f"{url}{separator}before={oldest_id}"

    return [unique[key] for key in sorted(unique)]


def load_state():
    if not STATE_FILE.exists():
        return {"last_post_id": 0, "processed_urls": [], "sources": {}}
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("state root must be object")
        data.setdefault("last_post_id", 0)
        data.setdefault("processed_urls", [])
        data.setdefault("sources", {})
        if not isinstance(data["processed_urls"], list):
            data["processed_urls"] = []
        if not isinstance(data["sources"], dict):
            data["sources"] = {}
        return data
    except (json.JSONDecodeError, OSError, ValueError) as exc:
        raise RuntimeError(f"Не удалось прочитать {STATE_FILE}: {exc}")


def save_state(state):
    temp = STATE_FILE.with_suffix(".json.tmp")
    temp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(STATE_FILE)


def send_telegram(text):
    if not TOKEN or not CHAT_ID:
        raise RuntimeError("Не заданы TELEGRAM_BOT_TOKEN или TELEGRAM_CHAT_ID в GitHub Secrets")
    payload = json.dumps({"chat_id": CHAT_ID, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}).encode("utf-8")
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
        result = json.loads(response.read().decode("utf-8"))
    if not result.get("ok"):
        raise RuntimeError(f"Telegram API error: {result}")


def safe(value):
    return html.escape(str(value or ""), quote=True)


def shorten(text, limit=MAX_DESCRIPTION_LENGTH):
    text = re.sub(r"\s+", " ", text or "").strip()
    if len(text) <= limit:
        return text
    return text[:limit - 1].rsplit(" ", 1)[0] + "…"


def format_published(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.astimezone(MINSK_TZ).strftime("%d.%m.%Y %H:%M")
    except (ValueError, TypeError):
        return None


def make_message(post, source_name, result):
    contacts = extract_contacts(post.get("text", ""))
    contact_lines = []
    for kind, label in (("telegram", "Telegram"), ("email", "Email"), ("phone", "Телефон")):
        if contacts.get(kind):
            contact_lines.append(f"{label}: {', '.join(contacts[kind])}")
    deadline = result.get("deadline")
    lines = [
        "🔥 <b>НАЙДЕНА IT-ЗАЯВКА</b>",
        f"Источник: {safe(source_name)}",
        f"Оценка фильтра: {result.get('score', 0)}/100",
        "",
        f"<b>Описание:</b> {safe(shorten(post.get('text', '')))}",
    ]
    published = format_published(post.get("published"))
    technologies = extract_technologies(post.get("text", ""))
    budget = extract_budget(post.get("text", ""))
    location = extract_location(post.get("text", "") + " " + " ".join(post.get("links", [])))
    if published:
        lines.append(f"Дата публикации: {safe(published)}")
    if technologies:
        lines.append(f"Технологии: {safe(', '.join(technologies))}")
    if location:
        lines.append(f"География: {safe(location)}")
    if budget:
        lines.append(f"Бюджет: {safe(budget)}")
    if deadline:
        lines.append(f"Срок: {safe(datetime.strptime(deadline, '%Y-%m-%d').strftime('%d.%m.%Y'))}")
    if contact_lines:
        lines.extend(["", "<b>Контакты:</b>", *[safe(line) for line in contact_lines]])
    external_links = [u for u in post.get("links", []) if u.startswith("http") and "t.me/" not in u][:3]
    if external_links:
        lines.extend(["", "Ссылки из публикации:"])
        lines.extend([f"<a href=\"{safe(u)}\">Открыть ссылку</a>" for u in external_links])
    lines.extend(["", f"<a href=\"{safe(post.get('url', ''))}\">Открыть оригинальную публикацию</a>"])
    return "\n".join(lines)


def make_review_message(post, source_name, result):
    contacts = extract_contacts(post.get("text", ""))
    contact_values = []
    for values in contacts.values():
        contact_values.extend(values)
    lines = [
        "🟡 <b>ЗАЯВКА НА ПРОВЕРКУ</b>",
        f"Источник: {safe(source_name)}",
        f"Причина: {safe(result.get('reason', 'Требуется проверка'))}",
        f"Оценка фильтра: {result.get('score', 0)}/100",
        "",
        f"<b>Описание:</b> {safe(shorten(post.get('text', '')))}",
    ]
    published = format_published(post.get("published"))
    technologies = extract_technologies(post.get("text", ""))
    budget = extract_budget(post.get("text", ""))
    location = extract_location(post.get("text", "") + " " + " ".join(post.get("links", [])))
    if published:
        lines.append(f"Дата публикации: {safe(published)}")
    if technologies:
        lines.append(f"Технологии: {safe(', '.join(technologies))}")
    if location:
        lines.append(f"География: {safe(location)}")
    if budget:
        lines.append(f"Бюджет: {safe(budget)}")
    if contact_values:
        lines.extend(["", f"Контакты: {safe(', '.join(contact_values[:8]))}"])
    external_links = [u for u in post.get("links", []) if u.startswith("http") and "t.me/" not in u][:3]
    if external_links:
        lines.extend(["", "Ссылки из публикации:"])
        lines.extend([f"<a href=\"{safe(u)}\">Открыть ссылку</a>" for u in external_links])
    lines.extend(["", f"<a href=\"{safe(post.get('url', ''))}\">Открыть оригинальную публикацию</a>"])
    return "\n".join(lines)


def process_source(channel, config, state, dry_run=False):
    print(f"\nИсточник: {config['name']}")
    if channel == "fuzz_by":
        last_id = int(state.get("last_post_id", 0) or 0)
        processed_list = list(state.get("processed_urls", []))
        processed = set(processed_list)
        source_state = None
    else:
        source_state = state.setdefault("sources", {}).setdefault(channel, {"last_post_id": 0, "processed_urls": []})
        last_id = int(source_state.get("last_post_id", 0) or 0)
        processed_list = list(source_state.get("processed_urls", []))
        processed = set(processed_list)

    posts = fetch_posts(channel, config["url"], since_id=last_id)
    print(f"Получено публикаций: {len(posts)}")
    if not posts:
        raise RuntimeError("Не удалось извлечь публикации: возможно, Telegram изменил HTML-структуру или источник временно недоступен")

    if last_id == 0:
        newest = max((p["id"] for p in posts), default=0)
        if channel == "fuzz_by":
            state["last_post_id"] = newest
        else:
            source_state["last_post_id"] = newest
        save_state(state)
        print(f"Начальная отметка сохранена на публикации №{newest}. Старые публикации пропущены.")
        return {"new": 0, "hot": 0, "review": 0, "reject": 0, "sent": 0}

    new_posts = [p for p in posts if p["id"] > last_id and p["url"] not in processed]
    print(f"Новых публикаций: {len(new_posts)}")
    counts = {"new": len(new_posts), "hot": 0, "review": 0, "reject": 0, "sent": 0}

    for post in new_posts:
        analysis_text = post["text"] + " " + " ".join(post.get("links", []))
        result = analyze_post(analysis_text, config)
        if result["status"] == "hot":
            counts["hot"] += 1
            message = make_message(post, config["name"], result)
            if not dry_run:
                send_telegram(message)
                counts["sent"] += 1
        elif result["status"] == "review":
            counts["review"] += 1
            message = make_review_message(post, config["name"], result)
            if not dry_run:
                send_telegram(message)
                counts["sent"] += 1
        else:
            counts["reject"] += 1
            message = None

        if post["url"] not in processed:
            processed.add(post["url"])
            processed_list.append(post["url"])
        last_id = max(last_id, post["id"])
        if channel == "fuzz_by":
            state["last_post_id"] = last_id
            state["processed_urls"] = processed_list[-5000:]
        else:
            source_state["last_post_id"] = last_id
            source_state["processed_urls"] = processed_list[-5000:]
        if not dry_run:
            save_state(state)
        print(f"  #{post['id']}: {result['status']} — {result['reason']}")

    return counts



# ---------------------------------------------------------------------------
# Potential-client discovery (separate from hot freelance leads)
# Data source: OpenStreetMap via Overpass. This identifies real mapped
# organizations in Belarus; it does NOT claim that they currently need IT.
# ---------------------------------------------------------------------------

OVERPASS_QUERY = r'''[out:json][timeout:90];
area["ISO3166-1"="BY"]["admin_level"="2"]->.belarus;
(
  nwr(area.belarus)["office"="company"]["name"]["website"];
  nwr(area.belarus)["office"="company"]["name"]["contact:website"];
  nwr(area.belarus)["industrial"]["name"]["website"];
  nwr(area.belarus)["industrial"]["name"]["contact:website"];
  nwr(area.belarus)["craft"]["name"]["website"];
  nwr(area.belarus)["craft"]["name"]["contact:website"];
  nwr(area.belarus)["shop"]["name"]["website"];
  nwr(area.belarus)["shop"]["name"]["contact:website"];
  nwr(area.belarus)["tourism"="hotel"]["name"]["website"];
  nwr(area.belarus)["tourism"="hotel"]["name"]["contact:website"];
  nwr(area.belarus)["healthcare"]["name"]["website"];
  nwr(area.belarus)["healthcare"]["name"]["contact:website"];
  nwr(area.belarus)["amenity"~"hospital|clinic|university|college"]["name"]["website"];
  nwr(area.belarus)["amenity"~"hospital|clinic|university|college"]["name"]["contact:website"];
);
out center tags 500;
'''


def fetch_osm_companies():
    """Fetch a bounded batch of mapped Belarusian organizations from Overpass."""
    payload = urllib.parse.urlencode({"data": OVERPASS_QUERY}).encode("utf-8")
    request = urllib.request.Request(
        OVERPASS_URL,
        data=payload,
        headers={
            "User-Agent": USER_AGENT,
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=100) as response:
        data = json.loads(response.read().decode("utf-8"))
    elements = data.get("elements")
    if not isinstance(elements, list):
        raise RuntimeError("Overpass вернул ответ без списка организаций")
    return elements


def _first_tag(tags, *keys):
    for key in keys:
        value = (tags or {}).get(key)
        if value and str(value).strip():
            return str(value).strip()
    return None


def classify_company_sector(tags):
    tags = tags or {}
    if tags.get("industrial"):
        return "Производство / промышленность", 35
    if tags.get("craft"):
        return "Производство / ремесленное предприятие", 30
    if tags.get("office") == "company":
        return "Коммерческая компания", 25
    if tags.get("shop"):
        return "Торговля", 25
    if tags.get("tourism") == "hotel":
        return "Гостиничный бизнес", 30
    if tags.get("healthcare") or tags.get("amenity") in ("hospital", "clinic"):
        return "Медицина", 30
    if tags.get("amenity") in ("university", "college"):
        return "Образование", 25
    return "Организация", 15


def normalize_business_website(value):
    if not value:
        return None
    value = str(value).strip().split(";")[0]
    if not value:
        return None
    if not re.match(r"^https?://", value, re.IGNORECASE):
        value = "https://" + value
    try:
        parsed = urllib.parse.urlsplit(value)
        if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
            return None
        if parsed.username or parsed.password:
            return None
    except ValueError:
        return None
    return value


def parse_osm_companies(elements):
    """Convert OSM elements to deduplicated, contactable business prospects."""
    found = {}
    for element in elements or []:
        tags = element.get("tags") or {}
        name = _first_tag(tags, "name", "name:ru", "name:be", "official_name")
        if not name or len(name) < 2:
            continue
        website = normalize_business_website(_first_tag(tags, "website", "contact:website", "url"))
        email = _first_tag(tags, "contact:email", "email")
        phone = _first_tag(tags, "contact:phone", "phone")
        # Do not surface anonymous map points with no public business contact.
        if not any((website, email, phone)):
            continue
        sector, sector_score = classify_company_sector(tags)
        score = sector_score + (20 if website else 0) + (12 if email else 0) + (8 if phone else 0)
        city = _first_tag(tags, "addr:city", "addr:place")
        address_parts = [
            _first_tag(tags, "addr:street"),
            _first_tag(tags, "addr:housenumber"),
        ]
        address = " ".join(part for part in address_parts if part) or None
        element_type = element.get("type", "")
        element_id = element.get("id")
        if not element_type or not element_id:
            continue
        osm_url = f"https://www.openstreetmap.org/{element_type}/{element_id}"
        key = f"{element_type}/{element_id}"
        found[key] = {
            "id": key,
            "name": name,
            "sector": sector,
            "score": score,
            "city": city,
            "address": address,
            "website": website,
            "email": email,
            "phone": phone,
            "osm_url": osm_url,
        }
    return sorted(found.values(), key=lambda item: (-item["score"], item["name"].casefold()))


def make_prospect_digest(prospects):
    lines = [
        "🏢 <b>ПОТЕНЦИАЛЬНЫЕ КЛИЕНТЫ — БЕЛАРУСЬ</b>",
        "Источник: OpenStreetMap · данные организаций, не заявки на разработку.",
        "Потребность в IT не подтверждена — перед контактом нужна проверка сайта и бизнеса.",
        "",
    ]
    for index, item in enumerate(prospects, 1):
        lines.append(f"<b>{index}. {safe(item['name'])}</b> — {safe(item['sector'])}")
        if item.get("city"):
            lines.append(f"Город: {safe(item['city'])}")
        if item.get("address"):
            lines.append(f"Адрес: {safe(item['address'])}")
        if item.get("website"):
            lines.append(f"Сайт: <a href=\"{safe(item['website'])}\">открыть</a>")
        if item.get("email"):
            lines.append(f"Публичный email: {safe(item['email'])}")
        if item.get("phone"):
            lines.append(f"Публичный телефон: {safe(item['phone'])}")
        lines.append(f"<a href=\"{safe(item['osm_url'])}\">Источник / карточка OSM</a>")
        lines.append("")
    lines.append("© OpenStreetMap contributors · ODbL")
    return "\n".join(lines).strip()


def run_prospect_discovery(state, force=False, dry_run=False):
    """Weekly company discovery; stored inside existing seen_leads.json."""
    prospect_state = state.setdefault("prospect_discovery", {
        "last_scan_date": None,
        "processed_ids": [],
    })
    today = datetime.now(MINSK_TZ).date()
    last_scan = prospect_state.get("last_scan_date")
    if not force and last_scan:
        try:
            last_date = date.fromisoformat(last_scan)
            if (today - last_date).days < PROSPECT_SCAN_INTERVAL_DAYS:
                print(f"\nПотенциальные клиенты: следующий плановый поиск после {last_date + __import__('datetime').timedelta(days=PROSPECT_SCAN_INTERVAL_DAYS)}")
                return {"scanned": 0, "selected": 0, "sent": 0, "skipped": True}
        except (TypeError, ValueError):
            pass

    print("\nПоиск потенциальных клиентов в Беларуси (OpenStreetMap)...")
    elements = fetch_osm_companies()
    candidates = parse_osm_companies(elements)
    processed = set(prospect_state.get("processed_ids", []))
    selected = [item for item in candidates if item["id"] not in processed][:MAX_PROSPECTS_PER_DIGEST]
    print(f"Организаций получено: {len(elements)}; с публичным контактом: {len(candidates)}; новых в подборке: {len(selected)}")

    if selected:
        message = make_prospect_digest(selected)
        if dry_run:
            print("Пробный запуск: сообщение не отправлено.")
        else:
            send_telegram(message)
            prospect_state["processed_ids"] = (prospect_state.get("processed_ids", []) + [item["id"] for item in selected])[-10000:]
            prospect_state["last_scan_date"] = today.isoformat()
            save_state(state)
    else:
        if not dry_run:
            prospect_state["last_scan_date"] = today.isoformat()
            save_state(state)
    return {"scanned": len(elements), "selected": len(selected), "sent": 0 if dry_run or not selected else 1, "skipped": False}

def run_self_tests():
    import tempfile
    global STATE_FILE, fetch_posts, fetch_osm_companies, send_telegram, TOKEN, CHAT_ID
    today = date(2026, 12, 29)
    tests = [
        ("Mini App заказ", "Ищем исполнителя для разработки Telegram Mini App с личным кабинетом и оплатой. Бюджет договорной, Минск.", "hot", {"geo_required": False}),
        ("Автоматизация", "Нужно создать Python-скрипт для автоматизации обработки заказов. Оплата за проект, Гомель.", "hot", {"geo_required": False}),
        ("Сайт без бюджета", "Ищем подрядчика: нужно разработать сайт для компании в Минске. Бюджет обсудим.", "hot", {"geo_required": False}),
        ("API проект", "Нужен подрядчик для разработки API и backend сервиса. Техническое задание есть, оплата по договору, Беларусь.", "hot", {"geo_required": False}),
        ("Штатная вакансия", "Вакансия: ищем Python-разработчика в штат, полная занятость, зарплата по итогам собеседования.", "reject", {"geo_required": False}),
        ("Партнёрство", "Ищем партнера для совместной разработки и обмена клиентами.", "reject", {"geo_required": False}),
        ("Курсы", "Набор на курс Python-разработчика, скидка 20%, записывайтесь на обучение.", "reject", {"geo_required": False}),
        ("Образовательное приложение как IT-заказ", "Нужно создать приложение для обучения с домашними тестами и статистикой, ищем исполнителя, бюджет договорной, Минск.", "hot", {"geo_required": False}),
        ("Логотип", "Нужно разработать логотип и фирменный стиль для производства мебели.", "reject", {"geo_required": False}),
        ("Логотип для сайта", "Нужно разработать логотип для сайта компании и макет визитки.", "reject", {"geo_required": False}),
        ("Полиграфия", "Ищем дизайнера для визиток и буклетов.", "reject", {"geo_required": False}),
        ("Интерьер", "Нужна интерьерная навигация жилого дома.", "reject", {"geo_required": False}),
        ("UI UX без деталей", "Ищем UI/UX дизайнера для интерфейса мобильного приложения.", "review", {"geo_required": False}),
        ("Неясная разработка без IT-признаков", "Ищем специалиста по разработке, подробности в личных сообщениях.", "reject", {"geo_required": False}),
        ("Сотрудничество но заказ", "Ищем сотрудничество: нужен подрядчик для разработки сайта каталога, бюджет 3000 BYN, Минск.", "hot", {"geo_required": False}),
        ("Обмен клиентами", "Предлагаем сотрудничество и обмен клиентами между агентствами.", "reject", {"geo_required": False}),
        ("Партнёрский проект с бюджетом", "Ищем партнера для совместной разработки CRM, бюджет 5000 BYN.", "reject", {"geo_required": False}),
        ("Субподряд", "Ищем субподрядчика для совместной разработки сайта, бюджет 3000 BYN.", "reject", {"geo_required": False}),
        ("Дизайн приложения", "Требуется разработать UI/UX интерфейс для приложения на React, Минск.", "hot", {"geo_required": False}),
        ("Просрочено", "Ищем разработчика для создания Telegram Mini App. Срок до 10.08.2026, Минск.", "review", {"geo_required": False}),
        ("Нет географии", "Ищем исполнителя для разработки сайта на Python. Оплата по договору.", "review", {"geo_required": True}),
        ("География подтверждена", "Ищем исполнителя для разработки сайта на Python. Оплата по договору, Минск.", "hot", {"geo_required": True}),
        ("Не IT", "Ищем мастера, чтобы пришить тесьму и бахрому к ковру.", "reject", {"geo_required": False}),
        ("Ищем разработчика для сайта", "Ищем Python-разработчика для создания сайта каталога. Бюджет 1500 BYN, Минск.", "hot", {"geo_required": True}),
        ("Нужен Python-специалист без описания задачи", "Ищем исполнителя со знанием Python, подробности обсудим в личке.", "review", {"geo_required": False}),
        ("Разработка без IT-контекста", "Ищем автора для разработки конспекта по русскому языку.", "reject", {"geo_required": False}),
        ("Постоянная работа", "Ищем JavaScript-разработчика на постоянную работу в офис, зарплата от 4000 рублей.", "reject", {"geo_required": False}),
        ("Проектный UI UX", "Нужно разработать интерфейс веб-приложения, ищем исполнителя, бюджет договорной, Минск.", "hot", {"geo_required": True}),
        ("Fuzz ошибка Joomla с истекшим сроком", "Устранить ошибку на сайте Joomla. Задача ее убрать. Выполнить до: 17.10.2026. Минск.", "review", {"geo_required": False, "belarus_source": True, "marketplace_source": True}),
        ("Fuzz заказ сайта с будущим сроком", "Заказ на разработку сайта для производства. Описание: корпоративный сайт, форма заявки. Выполнить до: 31.12.2026. Минск.", "hot", {"geo_required": False, "belarus_source": True, "marketplace_source": True}),
        ("Криптообменник: слово курс не реклама курса", "Нужен современный сайт онлайн-обменника криптовалют с автоматическим расчетом курса и админ-панелью. Минск.", "hot", {"geo_required": False, "belarus_source": True, "marketplace_source": True}),
        ("DIGITAL Tender штатная вакансия", "Тип работы: постоянная. Формирует команду специалистов. Задача: разработка сайтов и интеграция API. Полная занятость, зарплата.", "reject", {"geo_required": True, "marketplace_source": True}),
        ("DIGITAL Tender разовая Python задача", "Тип работы: разовая. Задача: Python-скрипты и Excel, очистка дублей и небольшой Telegram-бот. Оплата по договоренности.", "review", {"geo_required": True, "marketplace_source": True}),
        ("Постоянная задача без признаков найма", "Тип работы: постоянная. Задача: поддержка и доработка сайта на WordPress по договору с оплатой за задачи, Минск.", "hot", {"geo_required": True, "marketplace_source": True}),
        ("Маркетинговая вакансия с упоминанием автоматизации", "Тип работы: постоянная. Задача: писать статьи на тему SEO, автоматизации, технологий и digital.", "reject", {"geo_required": True, "marketplace_source": True}),
        ("Job developer проектный тизер", "⚡ Сайт-каталог B2B с CMS и закрытыми файлами. УЗНАТЬ БОЛЬШЕ https://kwork.ru/project/123", "review", {"geo_required": True, "marketplace_source": True}),
        ("Тизер без географической проблемы всё равно на проверку", "⚡ Сайт-каталог B2B с CMS. УЗНАТЬ БОЛЬШЕ https://kwork.ru/project/123 Минск", "review", {"geo_required": False, "marketplace_source": True}),
        ("Job developer партнерская программа", "⚡ Внедрение партнёрской программы. УЗНАТЬ БОЛЬШЕ https://kwork.ru/project/123", "reject", {"geo_required": True, "marketplace_source": True}),
        ("Fuzz рекрутер", "Нужен рекрутер в туристическое агентство, подбор менеджеров и SMM специалистов. Минск.", "reject", {"geo_required": False, "belarus_source": True, "marketplace_source": True}),
        ("Fuzz бухгалтер", "Нужен опытный бухгалтер для вновь открытого ООО, услуги, УСН, 4 человека. Минск.", "reject", {"geo_required": False, "belarus_source": True, "marketplace_source": True}),
        ("Fuzz графический дизайнер конспекта", "Ищем графического дизайнера для разработки конспекта по русскому языку для курсов. Требуется оформление уроков. Минск.", "reject", {"geo_required": False, "belarus_source": True, "marketplace_source": True}),
        ("Fuzz SMM", "Ищем специалиста на фрилансе для создания соцсетей Instagram Telegram TikTok для магазина одежды. Минск.", "reject", {"geo_required": False, "belarus_source": True, "marketplace_source": True}),
        ("Fuzz отзывы", "Размещение отзывов на Google и Яндекс картах. Брест.", "reject", {"geo_required": False, "belarus_source": True, "marketplace_source": True}),
        ("Fuzz интерьерная навигация", "Разработать интерьерный код мест общего пользования и навигацию в жилом доме. Минск.", "reject", {"geo_required": False, "belarus_source": True, "marketplace_source": True}),
        ("Fuzz логотип и визитки", "Разработка логотипа, макета визиток, рекламных буклетов и фирменного стиля. Минск.", "reject", {"geo_required": False, "belarus_source": True, "marketplace_source": True}),
        ("Fuzz Tsegla заказ сайта", "Заказ на разработку сайта для производства плитки и кирпича ручной формовки. Корпоративный сайт и форма заявки. Выполнить до: 31.12.2026. Минск.", "hot", {"geo_required": False, "belarus_source": True, "marketplace_source": True}),
        ("Job developer WordPress teaser", "⚡ Создание кастомных записей WordPress. УЗНАТЬ БОЛЬШЕ https://kwork.ru/project/123", "review", {"geo_required": True, "marketplace_source": True}),
        ("Опыт как требование подрядчику", "Ищем исполнителя для разработки сайта на Python. Опыт работы от 3 лет, оплата по договору, Минск.", "hot", {"geo_required": True}),
        ("Личный кабинет партнёров как функция", "Нужно разработать сайт с личным кабинетом партнёра и учётом комиссий. Ищем подрядчика, Минск.", "hot", {"geo_required": True}),
        ("Модуль партнёрской программы CRM", "Ищем исполнителя для разработки модуля партнёрской программы в CRM, Минск.", "hot", {"geo_required": True}),
        ("Платформа обучения сотрудников", "Ищем подрядчика для создания платформы онлайн-обучения сотрудников с тестами и отчётами, Минск.", "hot", {"geo_required": True}),
        ("Явный поиск партнёра", "Ищем партнёра для совместной разработки CRM и обмена клиентами.", "reject", {"geo_required": True}),
        ("Штатная вакансия с опытом", "Ищем Python-разработчика в штат, опыт работы от 5 лет, зарплата от 4000 BYN.", "reject", {"geo_required": True}),
    ]
    failures = []
    print("Автономные тесты классификатора:")
    for name, text, expected, cfg in tests:
        actual = analyze_post(text, cfg, today=today)["status"]
        ok = actual == expected
        print(f"{'PASS' if ok else 'FAIL'} | {name}: ожидалось {expected}, получено {actual}")
        if not ok:
            failures.append((name, expected, actual))

    deadline, expired = extract_deadline("Срок выполнения до 10.08.2026", today=today)
    date_ok = deadline == date(2026, 8, 10) and expired
    print(f"{'PASS' if date_ok else 'FAIL'} | Извлечение просроченного срока")
    if not date_ok:
        failures.append(("deadline parser", "2026-08-10 expired", str((deadline, expired))))
    unrelated_deadline, _ = extract_deadline("Подробности проекта опубликованы 10.08.2026", today=today)
    unrelated_ok = unrelated_deadline is None
    print(f"{'PASS' if unrelated_ok else 'FAIL'} | Дата без контекста срока не считается дедлайном")
    if not unrelated_ok:
        failures.append(("false deadline", None, unrelated_deadline))

    contacts = extract_contacts("Пишите @example_team или на test@example.by, телефон +375 29 123-45-67")
    contacts_ok = "@example_team" in contacts.get("telegram", []) and "test@example.by" in contacts.get("email", []) and bool(contacts.get("phone"))
    print(f"{'PASS' if contacts_ok else 'FAIL'} | Извлечение публичных контактов")
    if not contacts_ok:
        failures.append(("contacts", "telegram/email/phone", str(contacts)))

    budget_ok = bool(extract_budget("Бюджет: 1500 BYN")) and bool(extract_budget("Цена: 300р.")) and bool(extract_budget("Оплата: по договорённости"))
    techs = extract_technologies("Разработка на JavaScript и Node.js")
    tech_ok = "JavaScript" in techs and "Node.js" in techs and "Java" not in techs
    print(f"{'PASS' if budget_ok else 'FAIL'} | Извлечение бюджета в BYN, рублях и по договорённости")
    print(f"{'PASS' if tech_ok else 'FAIL'} | Точное извлечение технологий без ложного Java из JavaScript")
    if not budget_ok:
        failures.append(("budget", "1500 BYN / 300р. / по договорённости", None))
    if not tech_ok:
        failures.append(("technology extraction", "JavaScript and Node.js only", techs))

    fixture = ("<div class='tgme_widget_message_wrap'><div class='tgme_widget_message' data-post='fuzz_by/101'><div class='tgme_widget_message_bubble'><div class='tgme_widget_message_text js-message_text'>Ищем исполнителя для разработки <b>Python</b>-скрипта. <a href='https://example.by/task'>ТЗ</a><br>Минск.</div><div class='tgme_widget_message_footer'><time datetime='2026-12-29T10:00:00+00:00'></time></div></div></div></div>"
               "<div class='tgme_widget_message_wrap'><div class='tgme_widget_message' data-post='fuzz_by/102'><div class='tgme_widget_message_text'>Нужно создать сайт на React, бюджет 1000 BYN.</div></div></div>")
    parser = TelegramPostParser()
    parser.feed(fixture)
    parser_ok = len(parser.posts) == 2 and parser.posts[0]["id"] == 101 and "Python" in parser.posts[0]["text"] and "https://example.by/task" in parser.posts[0]["links"] and parser.posts[0]["published"] is not None
    print(f"{'PASS' if parser_ok else 'FAIL'} | Парсер Telegram HTML: вложенные теги, ID, ссылка и дата")
    if not parser_ok:
        failures.append(("telegram parser", "2 posts with text/link/date", parser.posts))

    # Verify Telegram ?before= pagination catches up across multiple 20-post pages.
    def make_page(ids):
        return "".join(
            f'<div class="tgme_widget_message" data-post="fuzz_by/{post_id}">'
            f'<div class="tgme_widget_message_text">Ищем исполнителя для разработки сайта №{post_id}, Минск.</div>'
            f'</div>' for post_id in ids
        )
    page_responses = [make_page([103, 102]).encode(), make_page([101, 100]).encode()]
    page_calls = []
    class PageResponse:
        def __init__(self, content): self.content = content
        def __enter__(self): return self
        def __exit__(self, exc_type, exc, tb): return False
        def read(self): return self.content
    old_page_urlopen = urllib.request.urlopen
    def pagination_urlopen(request, timeout=None):
        page_calls.append(request.full_url)
        index = 1 if "before=102" in request.full_url else 0
        return PageResponse(page_responses[index])
    try:
        urllib.request.urlopen = pagination_urlopen
        paged = fetch_posts("fuzz_by", "https://t.me/s/fuzz_by", since_id=100)
        pagination_ok = [post["id"] for post in paged] == [100, 101, 102, 103] and len(page_calls) == 2
    finally:
        urllib.request.urlopen = old_page_urlopen
    print(f"{'PASS' if pagination_ok else 'FAIL'} | Telegram pagination: пропущенные страницы до сохранённой отметки")
    if not pagination_ok:
        failures.append(("telegram pagination", [100, 101, 102, 103], [post["id"] for post in paged]))

    old_state_file, old_fetch_posts, old_send_telegram = STATE_FILE, fetch_posts, send_telegram
    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            STATE_FILE = Path(temp_dir) / "seen_leads.json"
            original = {"last_post_id": 79, "processed_urls": [f"https://t.me/fuzz_by/{i}" for i in range(1, 7)]}
            STATE_FILE.write_text(json.dumps(original), encoding="utf-8")
            loaded = load_state()
            state_ok = loaded["last_post_id"] == 79 and len(loaded["processed_urls"]) == 6
            save_state(loaded)
            reloaded = load_state()
            state_ok = state_ok and reloaded["last_post_id"] == 79 and len(reloaded["processed_urls"]) == 6
            print(f"{'PASS' if state_ok else 'FAIL'} | Совместимость seen_leads.json (Fuzz #79 и 6 URL)")
            if not state_ok:
                failures.append(("state compatibility", "last_post_id=79; 6 URLs", reloaded))

            sample_posts = [{"id": 80, "url": "https://t.me/fuzz_by/80", "text": "Ищем исполнителя для разработки Telegram Mini App, Минск, бюджет 1000 BYN", "links": []}]
            fetch_posts = lambda channel, url, since_id=None: sample_posts
            send_telegram = lambda message: (_ for _ in ()).throw(AssertionError("dry-run must not send Telegram messages"))
            before = len(reloaded["processed_urls"])
            first = process_source("fuzz_by", SOURCES["fuzz_by"], reloaded, dry_run=True)
            second = process_source("fuzz_by", SOURCES["fuzz_by"], reloaded, dry_run=True)
            dedupe_ok = first["new"] == 1 and second["new"] == 0 and reloaded["last_post_id"] == 80 and len(reloaded["processed_urls"]) == before + 1
            print(f"{'PASS' if dedupe_ok else 'FAIL'} | Дедупликация и dry-run без отправки в Telegram")
            if not dedupe_ok:
                failures.append(("dedupe/dry-run", "first=1, second=0, no send", (first, second, reloaded)))

            source_posts = [{"id": 10, "url": "https://t.me/digitaltender/10", "text": "Старый проект Python, задача: разработка сайта", "links": []}]
            fetch_posts = lambda channel, url, since_id=None: source_posts
            initialized = process_source("digitaltender", SOURCES["digitaltender"], reloaded, dry_run=True)
            checkpoint_ok = initialized["new"] == 0 and reloaded["sources"]["digitaltender"]["last_post_id"] == 10
            source_posts = [{"id": 11, "url": "https://t.me/digitaltender/11", "text": "Тип работы: разовая. Задача: Python-скрипты и Telegram-бот. Оплата по договоренности.", "links": []}]
            next_run = process_source("digitaltender", SOURCES["digitaltender"], reloaded, dry_run=True)
            checkpoint_ok = checkpoint_ok and next_run["new"] == 1 and next_run["review"] == 1 and reloaded["sources"]["digitaltender"]["last_post_id"] == 11
            print(f"{'PASS' if checkpoint_ok else 'FAIL'} | Первичная отметка и последующий сбор нового источника")
            if not checkpoint_ok:
                failures.append(("new source checkpoint", "skip old, collect next post", (initialized, next_run, reloaded.get("sources"))))
    finally:
        STATE_FILE, fetch_posts, send_telegram = old_state_file, old_fetch_posts, old_send_telegram

    # Message formatting must escape untrusted post text and retain usable links.
    message_post = {"text": "Ищем исполнителя для разработки сайта <script>alert(1)</script>, Минск, бюджет 1000 BYN", "url": "https://t.me/fuzz_by/999", "links": ["https://example.by/task?a=1&b=2"], "published": "2026-12-29T10:00:00+00:00"}
    message_result = analyze_post(message_post["text"], SOURCES["fuzz_by"], today=today)
    rendered = make_message(message_post, "Fuzz.by", message_result)
    message_ok = "&lt;script&gt;" in rendered and "<script>" not in rendered and "https://example.by/task?a=1&amp;b=2" in rendered and "Открыть оригинальную публикацию" in rendered
    print(f"{'PASS' if message_ok else 'FAIL'} | Безопасное форматирование карточки и ссылок")
    if not message_ok:
        failures.append(("message formatting", "escaped HTML and links", rendered))

    # Mock Telegram API: confirm HTML parse mode without making a network request.
    class FakeResponse:
        def __enter__(self): return self
        def __exit__(self, exc_type, exc, tb): return False
        def read(self): return b'{"ok": true, "result": {"message_id": 1}}'
    old_urlopen, old_token, old_chat_id = urllib.request.urlopen, TOKEN, CHAT_ID
    captured = {}
    def fake_urlopen(request, timeout=None):
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        return FakeResponse()
    try:
        urllib.request.urlopen = fake_urlopen
        TOKEN, CHAT_ID = "test-token", "-100123"
        send_telegram("<b>test</b>")
        api_ok = captured.get("payload", {}).get("parse_mode") == "HTML" and captured.get("payload", {}).get("chat_id") == "-100123"
    finally:
        urllib.request.urlopen, TOKEN, CHAT_ID = old_urlopen, old_token, old_chat_id
    print(f"{'PASS' if api_ok else 'FAIL'} | Telegram API: HTML parse mode и тестовый вызов без сети")
    if not api_ok:
        failures.append(("telegram payload", "parse_mode=HTML", captured))


    # Potential-client module tests: parse real-company-like OSM records,
    # require public business contact, classify sectors, and avoid repeat sends.
    osm_fixture = [
        {"type": "node", "id": 101, "tags": {"name": "Минский завод", "industrial": "metal", "website": "zavod.by", "phone": "+375 17 000-00-00", "addr:city": "Минск"}},
        {"type": "way", "id": 102, "tags": {"name": "Гомельская клиника", "healthcare": "clinic", "contact:email": "info@example.by", "addr:city": "Гомель"}},
        {"type": "node", "id": 103, "tags": {"name": "Без контакта", "office": "company"}},
        {"type": "node", "id": 104, "tags": {"name": "Отель", "tourism": "hotel", "website": "https://hotel.by"}},
    ]
    osm_parsed = parse_osm_companies(osm_fixture)
    osm_ok = len(osm_parsed) == 3 and osm_parsed[0]["id"] == "node/101" and osm_parsed[0]["website"] == "https://zavod.by" and any(x["sector"] == "Медицина" for x in osm_parsed)
    print(f"{'PASS' if osm_ok else 'FAIL'} | Потенциальные клиенты: фильтр организаций, отрасль и публичные контакты")
    if not osm_ok:
        failures.append(("OSM prospect parsing", "3 contactable businesses, no contactless company", osm_parsed))

    digest = make_prospect_digest(osm_parsed[:1])
    digest_ok = "ПОТЕНЦИАЛЬНЫЕ КЛИЕНТЫ" in digest and "Потребность в IT не подтверждена" in digest and "openstreetmap.org/node/101" in digest and "&lt;" not in digest
    print(f"{'PASS' if digest_ok else 'FAIL'} | Карточка потенциального клиента и указание источника")
    if not digest_ok:
        failures.append(("prospect digest", "OSM attribution and no false IT-need claim", digest))

    old_fetch_osm, old_send = fetch_osm_companies, send_telegram
    old_state_file = STATE_FILE
    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            STATE_FILE = Path(temp_dir) / "seen_leads.json"
            fetch_osm_companies = lambda: osm_fixture
            sent_messages = []
            send_telegram = lambda message: sent_messages.append(message)
            prospect_test_state = {}
            prospect_first = run_prospect_discovery(prospect_test_state, force=True)
            prospect_second = run_prospect_discovery(prospect_test_state, force=True)
            prospect_ok = prospect_first["selected"] == 3 and prospect_second["selected"] == 0 and len(sent_messages) == 1 and "prospect_discovery" in load_state()
            print(f"{'PASS' if prospect_ok else 'FAIL'} | Поиск компаний: отправка без дублей и сохранение в существующее состояние")
            if not prospect_ok:
                failures.append(("prospect dedupe", "one digest and persistent checkpoint", (prospect_first, prospect_second, len(sent_messages))))
    finally:
        fetch_osm_companies, send_telegram, STATE_FILE = old_fetch_osm, old_send, old_state_file

    total = len(tests) + 15
    print(f"\nИТОГ ТЕСТОВ: {total - len(failures)}/{total} пройдено")
    if failures:
        print("Ошибки:")
        for item in failures:
            print(" -", item)
        return 1
    return 0

def main():
    if "--self-test" in sys.argv:
        raise SystemExit(run_self_tests())
    if not TOKEN or not CHAT_ID:
        raise RuntimeError("Не заданы TELEGRAM_BOT_TOKEN или TELEGRAM_CHAT_ID в GitHub Secrets")

    print("Проверяем встроенные тесты...")
    if run_self_tests() != 0:
        raise RuntimeError("Автотесты не пройдены. Поиск остановлен, Telegram-сообщения не отправлялись.")
    print("\nЗапускаем многоканальный поиск...")
    state = load_state()
    total = {"new": 0, "hot": 0, "review": 0, "reject": 0, "sent": 0}
    source_errors = []
    for channel, config in SOURCES.items():
        try:
            result = process_source(channel, config, state)
            for key in total:
                total[key] += result.get(key, 0)
        except Exception as exc:
            error_text = f"{config['name']}: {type(exc).__name__}: {exc}"
            source_errors.append(error_text)
            print(f"ОШИБКА источника {error_text}")
    save_state(state)
    try:
        prospect_result = run_prospect_discovery(state, force=("--prospects-now" in sys.argv))
        print(f"Потенциальные клиенты: найдено в подборке {prospect_result['selected']}, отправлено дайджестов {prospect_result['sent']}")
    except Exception as exc:
        error_text = f"Поиск потенциальных клиентов: {type(exc).__name__}: {exc}"
        source_errors.append(error_text)
        print(f"ОШИБКА {error_text}")
    print("\n========== ИТОГ ==========")
    print(f"Новых публикаций: {total['new']}")
    print(f"Горячих заявок: {total['hot']}")
    print(f"На проверку: {total['review']}")
    print(f"Отклонено: {total['reject']}")
    print(f"Отправлено в Telegram: {total['sent']}")
    print("==========================")
    if source_errors:
        warning = "Ошибки чтения источников: " + " | ".join(source_errors)
        print(f"::warning::{warning}")
        print("Проверьте предупреждения выше. Состояние успешно сохранено, чтобы не повторять уже обработанные публикации.")


if __name__ == "__main__":
    main()
