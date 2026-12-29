import os
import re
import json
import html
import sys
import hashlib
import hmac
import time
import urllib.parse
import urllib.request
import urllib.error
from pathlib import Path
from datetime import datetime, date, timedelta
from html.parser import HTMLParser
from zoneinfo import ZoneInfo

# Belarus IT Lead Hunter
# Autonomous test mode: python bot.py --self-test

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")
CRM_API_URL = os.environ.get("CRM_API_URL", "").strip().rstrip("/")
if not CRM_API_URL and Path("crm_endpoint.txt").exists():
    CRM_API_URL = Path("crm_endpoint.txt").read_text(encoding="utf-8").strip().rstrip("/")
STATE_FILE = Path("seen_leads.json")
MINSK_TZ = ZoneInfo("Europe/Minsk")
MAX_DESCRIPTION_LENGTH = 1800
MIN_TEXT_LENGTH = 20
REQUEST_TIMEOUT = 20
MAX_FETCH_PAGES = 15  # Up to 300 posts when catching up after downtime.
USER_AGENT = "Mozilla/5.0 (compatible; BelarusITLeadHunter/1.0)"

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
    "golubin_channel": {
        "name": "Golubin — заявки для фрилансеров",
        "url": "https://t.me/s/golubin_channel",
        "geo_required": True,
        "belarus_source": False,
        "marketplace_source": False,
    },
    "freelancebay": {
        "name": "Бухта Фриланса",
        "url": "https://t.me/s/freelancebay",
        "geo_required": True,
        "belarus_source": False,
        "marketplace_source": False,
    },
    "freelancetaverna": {
        "name": "Фриланс Таверна",
        "url": "https://t.me/s/freelancetaverna",
        "geo_required": True,
        "belarus_source": False,
        "marketplace_source": False,
    },
    "FreeVacanciesIT": {
        "name": "IT Фриланс | Вакансии и разовая работа",
        "url": "https://t.me/s/FreeVacanciesIT",
        "geo_required": True,
        "belarus_source": False,
        "marketplace_source": False,
    },
    "zerocode_jobs": {
        "name": "Запили мне, зерокодер",
        "url": "https://t.me/s/zerocode_jobs",
        "geo_required": True,
        "belarus_source": False,
        "marketplace_source": False,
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
    r"(?:ищу|ищем|ищут|нужен|нужна|требуется)\s+(?:веб[- ]?)?разработчик\w*",
    r"(?:ищу|ищем|ищут)\s+(?:человека|специалиста)\s+(?:который|для|на)",
    r"нужен\s+(?:человек|специалист)\s+.{0,30}(?:сайт|лендинг|бот|приложени)",
    r"(?:сделать|переделать|создать|разработать)\s+(?:сайт|лендинг|бот|приложени|веб[- ]?сервис)",
]

# These indicate staff recruitment and are rejected, even when technical skills are mentioned.
EMPLOYMENT_MARKERS = [
    r"\bваканси\w*\b", r"\bв штат\b", r"\bштатн\w* сотрудник\w*\b",
    r"\bтрудоустройств\w*\b", r"\bоформление по тк\b", r"\bзарплат\w*\b",
    r"\bоклад\b", r"\bграфик работы\b", r"\bполная занятость\b",
    r"\bпостоянная работа\b", r"\bработа в офисе\b", r"\bищем в команду на постоянной основе\b",
    r"\bfull[- ]?time\b", r"\bfulltime\b", r"\bpart[- ]?time\b",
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
    r"\+375", r"\bbyr\b", r"\bbyn\b", r"\bбел\.руб\b",
]

# Explicit foreign customer geographies are rejected rather than sent for review.
FOREIGN_GEO_PATTERNS = [
    r"\bросси[яи]\b", r"\bрф\b", r"\bмоскв[аы]\b", r"\bсанкт[- ]?петербург\b", r"\bспб\b",
    r"\bекатеринбург\b", r"\bновосибирск\b", r"\bказан[ьи]\b", r"\bкраснодар\b",
    r"\bнижн(?:ий|его) новгород\b", r"\bростов[- ]?на[- ]?дону\b", r"\bсамар[аы]\b",
    r"\bукраин[аы]\b", r"\bказахстан\b", r"\bалмат[ыы]\b", r"\bташкент\b",
    r"\bузбекистан\b", r"\bгрузи[яи]\b", r"\bармени[яи]\b", r"\bазербайджан\b",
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
    if has_any(normalize(text), [r"\bбеларус\w*\b", r"\bрб\b", r"\+375", r"\bbyn\b", r"\bbyr\b", r"\bбел\.руб\b"]):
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
    if re.search(r"(?:https?://)?(?:www\.)?kwork\.(?:ru|com)\b", clean, re.IGNORECASE):
        return {"status": "reject", "reason": "Источник Kwork исключён: заказчикам нельзя написать без неподходящих условий регистрации", "score": 0}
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

    has_belarus_geo = has_any(clean, BELARUS_PATTERNS)
    has_foreign_geo = has_any(clean, FOREIGN_GEO_PATTERNS)
    if has_foreign_geo and has_belarus_geo:
        return {"status": "review", "reason": "В публикации указаны разные географии; требуется уточнить местонахождение заказчика", "score": 50}
    if has_foreign_geo and not has_belarus_geo:
        return {"status": "reject", "reason": "Заказчик или проект явно привязан к другой стране/городу, а не к Беларуси", "score": 0}
    if source_config and source_config.get("geo_required") and not has_belarus_geo:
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


def urlopen_with_retry(request, timeout=REQUEST_TIMEOUT, attempts=3):
    """Retry temporary GET failures without retrying Telegram sendMessage POSTs."""
    retryable_statuses = {429, 500, 502, 503, 504}
    for attempt in range(attempts):
        try:
            return urllib.request.urlopen(request, timeout=timeout)
        except urllib.error.HTTPError as exc:
            if exc.code not in retryable_statuses or attempt + 1 >= attempts:
                raise
            retry_after = exc.headers.get("Retry-After") if exc.headers else None
            try:
                delay = float(retry_after) if retry_after else 2 ** attempt
            except (TypeError, ValueError):
                delay = 2 ** attempt
            delay = min(max(delay, 1.0), 8.0)
            print(f"  Временный HTTP {exc.code}; повтор через {delay:g} сек.")
            time.sleep(delay)
        except urllib.error.URLError:
            if attempt + 1 >= attempts:
                raise
            delay = min(2 ** attempt, 8)
            print(f"  Сетевая ошибка; повтор через {delay} сек.")
            time.sleep(delay)
    raise RuntimeError("Запрос не выполнен после повторных попыток")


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
        with urlopen_with_retry(request, timeout=REQUEST_TIMEOUT) as response:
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


PROMO_TAIL_PATTERNS = [
    r"(?:больше вакансий|больше проектов) в (?:нашем )?боте.*$",
    r"(?:поддержи(?:те)?|поддержать) (?:наш )?канал.*$",
    r"(?:разместить вакансию|разместить рекламу|реклама на бирже).*?$",
    r"(?:спасибо за поддержку|спасибо за подписку).*?$",
]


def clean_post_text(text):
    """Remove channel promotion, hashtags and tracking links from a copied brief."""
    value = html.unescape(text or "")
    value = re.sub(r"https?://\S+", " ", value, flags=re.IGNORECASE)
    for pattern in PROMO_TAIL_PATTERNS:
        value = re.sub(pattern, " ", value, flags=re.IGNORECASE)
    value = re.sub(r"(?<!\w)#[\wа-яё-]+", " ", value, flags=re.IGNORECASE)
    value = re.sub(r"\b(?:узнать больше|откликнуться|больше вакансий)\b", " ", value, flags=re.IGNORECASE)
    value = re.sub(r"[⚡👉‼️🤝📌💰🤖📣🔸🔺✅🔥⭐]+", " ", value)
    value = re.sub(r"[|•]+", " ", value)
    value = re.sub(r"\s+", " ", value).strip(" -—:;,.! ")
    return value


def make_post_title(post, cleaned):
    supplied = clean_post_text(post.get("title", ""))
    if supplied and len(supplied) <= 100 and not re.search(r"\b(?:ищем|ищу|нужен|нужна|требуется)\b", supplied, re.I):
        return supplied[:100]
    text = cleaned
    low = normalize(text)
    if "1с-битрикс" in low or "1с битрикс" in low:
        return "Разработка сайта на 1С-Битрикс"
    if "mini app" in low or "miniapp" in low:
        return "Разработка Telegram Mini App"
    if re.search(r"telegram\s*bot|телеграм\s*(?:бот|бота)|чат-бот", low):
        return "Разработка Telegram-бота"
    if re.search(r"автоматизац", low):
        return "Автоматизация бизнес-процессов"
    if re.search(r"интеграц", low):
        return "Интеграция IT-систем"
    if re.search(r"api|backend|бэкенд", low):
        return "Разработка API и серверной части"
    if re.search(r"сайт|лендинг|интернет-магазин|веб-платформ", low):
        return "Разработка сайта или веб-платформы"
    if re.search(r"приложени", low):
        return "Разработка приложения"
    if re.search(r"парсер|скрипт", low):
        return "Разработка скрипта или парсера"
    return (text[:90].rsplit(" ", 1)[0] if len(text) > 90 else text) or "IT-проект"


def safe_url(value):
    value = (value or "").strip()
    parsed = urllib.parse.urlparse(value)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return ""
    return value


def contact_html(text, links=None):
    contacts = extract_contacts(text)
    rendered = []
    for username in contacts.get("telegram", [])[:3]:
        rendered.append(f'<a href="https://t.me/{safe(username.lstrip("@"))}">{safe(username)}</a>')
    for email in contacts.get("email", [])[:2]:
        rendered.append(f'<a href="mailto:{safe(email)}">{safe(email)}</a>')
    for phone in contacts.get("phone", [])[:2]:
        tel = re.sub(r"[^+0-9]", "", phone)
        rendered.append(f'<a href="tel:{safe(tel)}">{safe(phone)}</a>')
    if not rendered and links:
        for link in links:
            match = re.fullmatch(r"https?://t\.me/([A-Za-z0-9_]{5,32})/?", link or "", re.I)
            if match:
                user = "@" + match.group(1)
                rendered.append(f'<a href="{safe(link)}">{safe(user)}</a>')
                break
    return ", ".join(rendered)


def external_link_label(text):
    value = normalize(text)
    if has_any(value, [r"узнать\s+больше", r"подробност\w*\s+(?:проекта|заказа)", r"подробнее", r"описание\s+проекта", r"ссылк\w*\s+(?:на\s+)?тз", r"техническ\w*\s+задан"]):
        return "Подробности проекта"
    if has_any(value, [r"тз\s*[:：]", r"техническое задание", r"ссылка на тз"]):
        return "Техническое задание"
    return "Ссылка из публикации"


def make_unified_lead_message(post, source_name, result):
    status = result.get("status")
    if status == "hot":
        header = "🔥 <b>ГОРЯЧИЙ ЛИД</b>"
    else:
        header = "🟡 <b>НА ПРОВЕРКУ</b>"

    raw = post.get("text", "")
    cleaned = clean_post_text(raw)
    title = make_post_title(post, cleaned)
    description = shorten(cleaned, 950)
    lines = [header, f"<b>{safe(title)}</b>", "", "<b>Что требуется</b>", safe(description)]

    location = extract_location(raw + " " + " ".join(post.get("links", [])))
    budget = extract_budget(raw)
    deadline = result.get("deadline")
    technologies = extract_technologies(raw)
    if location:
        lines.append(f"<b>География:</b> {safe(location)}")
    if budget:
        lines.append(f"<b>Бюджет:</b> {safe(budget)}")
    if deadline:
        lines.append(f"<b>Срок:</b> {safe(datetime.strptime(deadline, '%Y-%m-%d').strftime('%d.%m.%Y'))}")
    if technologies:
        lines.append(f"<b>Технологии:</b> {safe(', '.join(technologies))}")

    contact = contact_html(raw, post.get("links", []))
    lines.append(f"<b>Контакт:</b> {contact or 'не указан в публикации'}")

    if status != "hot":
        lines.extend(["", f"<b>Почему на проверке:</b> {safe(result.get('reason', 'Недостаточно данных'))}"])

    external_links = []
    for url in post.get("links", []):
        url = safe_url(url)
        if not url:
            continue
        host = urllib.parse.urlparse(url).netloc.lower()
        if host.endswith("t.me") or host == "fuzz.by" or host.endswith(".fuzz.by") or "kwork." in host:
            continue
        if any(x in host for x in ("telega.in", "telepost.me", "telegram.org")):
            continue
        if url not in external_links:
            external_links.append(url)
    if external_links:
        link_label = external_link_label(raw)
        lines.extend(["", f'<a href="{safe(external_links[0])}">{safe(link_label)}</a>'])
    original = safe_url(post.get("url", ""))
    if original:
        lines.extend([f'<a href="{safe(original)}">Оригинальная публикация</a>'])
    published = format_published(post.get("published"))
    source_tail = f"Источник: {safe(source_name)}"
    if published:
        source_tail += f" · {safe(published)}"
    lines.extend(["", f'<i>{source_tail}</i>'])
    return "\n".join(lines)



def build_crm_lead(post, source_name, result, lead_type):
    raw = post.get("text", "") or ""
    cleaned = clean_post_text(raw)
    links = []
    for value in post.get("links", []):
        url = safe_url(value)
        if url and url not in links:
            links.append(url)
    return {
        "fingerprint": lead_fingerprint(raw or post.get("url", "")),
        "type": lead_type,
        "source": source_name,
        "source_url": safe_url(post.get("url", "")),
        "title": make_post_title(post, cleaned),
        "description": shorten(cleaned, 8000),
        "original_text": shorten(raw, 12000),
        "geography": extract_location(raw),
        "budget": extract_budget(raw),
        "deadline": result.get("deadline"),
        "technologies": extract_technologies(raw),
        "contacts": extract_contacts(raw),
        "links": links,
        "reason": result.get("reason", ""),
        "expired": bool(result.get("expired")),
        "source_published_at": post.get("published"),
    }


def crm_request(path, payload):
    if not CRM_API_URL:
        raise RuntimeError("CRM_API_URL не настроен")
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    signature = hmac.new(TOKEN.encode("utf-8"), body, hashlib.sha256).hexdigest()
    request = urllib.request.Request(
        CRM_API_URL + path, data=body,
        headers={"Content-Type": "application/json", "X-CRM-Signature": signature, "User-Agent": USER_AGENT},
        method="POST",
    )
    with urlopen_with_retry(request, timeout=REQUEST_TIMEOUT) as response:
        result = json.loads(response.read().decode("utf-8"))
    if not isinstance(result, dict) or result.get("error"):
        raise RuntimeError(f"CRM API вернул ошибку: {result}")
    return result


def publish_lead_to_crm(lead, legacy_message):
    """Store a lead centrally; retain legacy Telegram output until CRM is deployed."""
    if not CRM_API_URL:
        send_telegram(legacy_message)
        return True
    result = crm_request("/api/internal/ingest", {"leads": [lead]})
    return int(result.get("inserted", 0)) > 0

def make_message(post, source_name, result):
    return make_unified_lead_message(post, source_name, result)


def make_review_message(post, source_name, result):
    return make_unified_lead_message(post, source_name, result)


class FuzzIndexParser(HTMLParser):
    """Collect public order detail URLs and their visible titles from Fuzz.by."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.current = None

    def handle_starttag(self, tag, attrs):
        if tag.lower() != "a":
            return
        attrs = dict(attrs)
        href = attrs.get("href", "")
        if re.match(r"^https://fuzz\.by/orders/|^/orders/", href, re.I):
            self.current = {"href": urllib.parse.urljoin("https://fuzz.by/", href), "parts": [], "title": attrs.get("title", "")}

    def handle_data(self, data):
        if self.current is not None:
            self.current["parts"].append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self.current is not None:
            item = self.current
            item["text"] = re.sub(r"\s+", " ", " ".join(item.pop("parts"))).strip()
            self.links.append(item)
            self.current = None


class FuzzDetailParser(HTMLParser):
    """Extract visible detail-page text, headings and outgoing links."""
    SKIP = {"script", "style", "noscript", "svg"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.links = []
        self.headings = []
        self.skip_depth = 0
        self.heading_depth = 0
        self.heading_parts = []
        self.published = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        tag = tag.lower()
        if tag in self.SKIP:
            self.skip_depth += 1
            return
        if self.skip_depth:
            return
        if tag in ("h1", "h2"):
            self.heading_depth += 1
            if self.heading_depth == 1:
                self.heading_parts = []
        if tag == "a" and attrs.get("href"):
            self.links.append(urllib.parse.urljoin("https://fuzz.by/", attrs["href"]))
        if tag == "time" and attrs.get("datetime"):
            self.published = attrs["datetime"]

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in self.SKIP and self.skip_depth:
            self.skip_depth -= 1
            return
        if self.skip_depth:
            return
        if tag in ("h1", "h2") and self.heading_depth:
            self.heading_depth -= 1
            if self.heading_depth == 0:
                heading = re.sub(r"\s+", " ", " ".join(self.heading_parts)).strip()
                if heading:
                    self.headings.append(heading)

    def handle_data(self, data):
        if self.skip_depth or not data.strip():
            return
        self.parts.append(data)
        if self.heading_depth:
            self.heading_parts.append(data)


def fetch_text_url(url, timeout=REQUEST_TIMEOUT, extra_headers=None):
    headers = {"User-Agent": USER_AGENT, "Accept": "text/html,application/json;q=0.9,*/*;q=0.8"}
    if extra_headers:
        headers.update(extra_headers)
    request = urllib.request.Request(url, headers=headers)
    with urlopen_with_retry(request, timeout=timeout) as response:
        return response.read().decode("utf-8", errors="replace"), dict(response.headers.items())


def lead_fingerprint(text):
    normalized = normalize(clean_post_text(text))
    normalized = re.sub(r"[^a-zа-я0-9]+", "", normalized)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def process_fuzz_website(state, dry_run=False):
    """Read Fuzz.by's public customer-order listing. Baseline old cards on first run."""
    print("\nИсточник: Fuzz.by — открытая веб-лента")
    html_page, _ = fetch_text_url("https://fuzz.by/", timeout=REQUEST_TIMEOUT)
    parser = FuzzIndexParser()
    parser.feed(html_page)
    # Prefer the descriptive title anchor; the same URL may also have a 'Подробнее' anchor.
    found = {}
    for item in parser.links:
        url = item["href"]
        if url not in found or len(item.get("text", "")) > len(found[url].get("text", "")):
            found[url] = item
    ordered = list(found.values())
    if not ordered:
        raise RuntimeError("В открытой ленте Fuzz.by не найдены карточки заказов")

    web_state = state.setdefault("fuzz_web", {"initialized": False, "processed_urls": []})
    processed_list = list(web_state.get("processed_urls", []))
    processed = set(processed_list)
    if not web_state.get("initialized"):
        web_state["processed_urls"] = [x["href"] for x in ordered][-5000:]
        web_state["initialized"] = True
        web_state["last_baseline_at"] = datetime.now(MINSK_TZ).isoformat()
        save_state(state)
        print(f"Начальная отметка Fuzz.by сохранена: {len(ordered)} карточек; старый архив пропущен.")
        return {"new": 0, "hot": 0, "review": 0, "reject": 0, "sent": 0}

    new_items = [x for x in ordered if x["href"] not in processed][:3]
    counts = {"new": len(new_items), "hot": 0, "review": 0, "reject": 0, "sent": 0}
    fingerprints = set(state.get("sent_fingerprints", []))
    config = {"name": "Fuzz.by", "geo_required": False, "belarus_source": True, "marketplace_source": True}

    for item in new_items:
        detail_html, _ = fetch_text_url(item["href"], timeout=REQUEST_TIMEOUT)
        detail = FuzzDetailParser()
        detail.feed(detail_html)
        detail_text = re.sub(r"\s+", " ", " ".join(detail.parts)).strip()
        title = detail.headings[0] if detail.headings else item.get("text") or "Заказ Fuzz.by"
        # Avoid mixing the entire related-orders/footer block into the task description.
        description = detail_text
        marker = normalize(description).find("описание")
        if marker >= 0:
            description = description[marker:]
        description = re.split(r"(?:другие заказы|похожие заказы|информация|контакты fuzz\.by)", description, flags=re.I)[0].strip()
        post = {"title": title, "text": description, "url": item["href"], "links": detail.links, "published": detail.published}
        result = analyze_post(description, config)
        fp = lead_fingerprint(description)
        if result["status"] in ("hot", "review"):
            if fp in fingerprints:
                print(f"Дубликат Fuzz.by пропущен: {title}")
            elif not dry_run:
                lead_type = "hot" if result["status"] == "hot" else "review"
                legacy_message = make_unified_lead_message(post, "Fuzz.by", result)
                if publish_lead_to_crm(build_crm_lead(post, "Fuzz.by", result, lead_type), legacy_message):
                    counts["sent"] += 1
                fingerprints.add(fp)
                state["sent_fingerprints"] = list(fingerprints)[-5000:]
            if result["status"] == "hot": counts["hot"] += 1
            else: counts["review"] += 1
        else:
            counts["reject"] += 1
        processed.add(item["href"])
        processed_list.append(item["href"])
        web_state["processed_urls"] = processed_list[-5000:]
        if not dry_run:
            save_state(state)
        print(f"  {title}: {result['status']} — {result['reason']}")
    return counts


DIGITAL_PASSPORT_CATEGORIES = [
    ("medicinskie-centry", "Медицинские центры"),
    ("stomatologii", "Стоматологии"),
    ("medicinskie-laboratorii-i-analizy", "Медицинские лаборатории"),
    ("logistika-i-sklady", "Логистика и склады"),
    ("obrazovanie-i-obuchenie", "Образование"),
    ("promyshlennoe-oborudovanie", "Промышленное оборудование"),
    ("elektronika-i-elektrooborudovanie", "Электроника и производство"),
    ("proizvodstvo-mebeli", "Производство мебели"),
    ("izdeliya-iz-plastika-i-pvh", "Изделия из пластика"),
    ("bumaga-i-upakovka", "Упаковка и картон"),
    ("opt-oborudovanie-i-tehnika", "Оптовое оборудование"),
    ("opt-elektronika-i-kompyutery", "Оптовая электроника"),
    ("restorany-i-obshchepit", "Рестораны и общепит"),
]


def prospect_directions(category, item):
    mapping = {
        "medicinskie-centry": ["Онлайн-запись и личный кабинет пациента", "CRM и автоматизация обращений", "Интеграции с учётными системами"],
        "stomatologii": ["Онлайн-запись и напоминания", "CRM пациентов", "Сайт с формами заявок"],
        "medicinskie-laboratorii-i-analizy": ["Онлайн-заказ услуг и результатов", "Интеграции и автоматизация документооборота", "Личный кабинет клиента"],
        "logistika-i-sklady": ["Отслеживание заказов и грузов", "Интеграция учётных систем и CRM", "Автоматизация складских процессов"],
        "obrazovanie-i-obuchenie": ["Личный кабинет ученика", "Платформа обучения и тестирования", "Автоматизация оплат и уведомлений"],
        "promyshlennoe-oborudovanie": ["B2B-каталог и кабинет заказчика", "Учёт заявок и сервисного обслуживания", "Интеграция CRM и ERP"],
        "elektronika-i-elektrooborudovanie": ["Каталог продукции и B2B-заказы", "Интеграция с учётными системами", "CRM дилеров и клиентов"],
        "proizvodstvo-mebeli": ["Онлайн-каталог и конфигуратор продукции", "Расчёт заказов и заявок", "CRM и автоматизация продаж"],
        "izdeliya-iz-plastika-i-pvh": ["B2B-каталог и запросы на расчёт", "Автоматизация заказов", "Интеграция CRM и склада"],
        "bumaga-i-upakovka": ["Каталог продукции и B2B-кабинет", "Автоматизация расчётов и заказов", "Интеграция с учётными системами"],
        "opt-oborudovanie-i-tehnika": ["B2B-каталог и личные кабинеты", "Автоматизация заявок и прайс-листов", "CRM и интеграция склада"],
        "opt-elektronika-i-kompyutery": ["Каталог с обновлением остатков", "B2B-кабинет для дилеров", "Интеграция заказов с CRM/ERP"],
        "restorany-i-obshchepit": ["Онлайн-заказы и бронирование", "Программа лояльности", "Интеграция доставки и CRM"],
    }
    return mapping.get(category, ["Автоматизация бизнес-процессов", "Интеграция CRM и учётных систем", "Корпоративный сайт или личный кабинет"])


def make_prospect_message(item, category_slug, category_name, source_url):
    name = item.get("display_name") or item.get("short_name") or "Компания без названия"
    city = item.get("city") or "Беларусь"
    activity = item.get("oked_name") or category_name
    domain = (item.get("domain") or "").strip()
    website = domain if domain.startswith(("http://", "https://")) else ("https://" + domain if domain else "")
    passport = item.get("passport_url") or source_url
    status = item.get("verification_status") or "Указана в отраслевом каталоге"
    directions = prospect_directions(category_slug, item)
    lines = [
        "🏢 <b>ПОТЕНЦИАЛЬНЫЙ КЛИЕНТ</b>",
        f"<b>{safe(name)}</b>",
        "",
        f"<b>Сфера:</b> {safe(activity)}",
        f"<b>География:</b> {safe(city)}, Беларусь",
        f"<b>Статус данных:</b> {safe(status)}",
        "",
        "<b>Возможные IT-направления</b>",
    ]
    lines.extend(f"• {safe(value)}" for value in directions)
    lines.append("<i>Это гипотезы для изучения, подтверждённая потребность в разработке не обнаружена.</i>")
    if website:
        lines.append(f'<b>Сайт:</b> <a href="{safe(website)}">{safe(domain)}</a>')
    if passport:
        lines.append(f'<a href="{safe(passport)}">Паспорт компании</a>')
    lines.extend(["", f"<i>Источник: Digital Passport Belarus · {safe(category_name)}</i>"])
    return "\n".join(lines)


def fetch_json_with_etag(url, etag=None):
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if etag:
        headers["If-None-Match"] = etag
    request = urllib.request.Request(url, headers=headers)
    try:
        with urlopen_with_retry(request, timeout=REQUEST_TIMEOUT) as response:
            body = response.read().decode("utf-8", errors="replace")
            return json.loads(body), response.headers.get("ETag"), False
    except urllib.error.HTTPError as exc:
        if exc.code == 304:
            return None, etag, True
        raise


def process_digital_passport_prospects(state, dry_run=False, today=None):
    """Low-rate, keyless public JSON catalog scan. Four categories, up to 8 prospects per week."""
    today = today or datetime.now(MINSK_TZ).date()
    cfg = state.setdefault("prospects", {})
    cfg.setdefault("seen_unps", [])
    cfg.setdefault("seen_domains", [])
    cfg.setdefault("etags", {})
    cfg.setdefault("category_cursor", 0)
    cfg.setdefault("last_scan_date", "")
    seen_unps = set(cfg.get("seen_unps", []))
    seen_domains = set(cfg.get("seen_domains", []))
    last_scan = cfg.get("last_scan_date", "")
    if last_scan:
        try:
            if (today - date.fromisoformat(last_scan)).days < 7:
                print("Потенциальные клиенты: недельный интервал ещё не наступил.")
                return {"sent": 0, "new": 0, "errors": 0}
        except ValueError:
            pass

    total_sent = 0
    total_new = 0
    errors = 0
    start = int(cfg.get("category_cursor", 0)) % len(DIGITAL_PASSPORT_CATEGORIES)
    selected = [DIGITAL_PASSPORT_CATEGORIES[(start + i) % len(DIGITAL_PASSPORT_CATEGORIES)] for i in range(4)]
    candidates = []
    queued_unps = set()
    queued_domains = set()
    for slug, label in selected:
        url = f"https://digitalpassport.by/katalog/{slug}.json"
        try:
            data, etag, not_modified = fetch_json_with_etag(url, cfg["etags"].get(slug))
            if etag:
                cfg["etags"][slug] = etag
            if not_modified:
                print(f"  {label}: без изменений (HTTP 304)")
                continue
            if not isinstance(data, dict) or not isinstance(data.get("items"), list):
                raise ValueError("неожиданный формат JSON-каталога")
            items = data["items"]
            print(f"  {label}: получено карточек {len(items)}")
            category_url = f"https://digitalpassport.by/katalog/{slug}"
            added_for_category = 0
            for item in items:
                if not isinstance(item, dict):
                    continue
                unp = re.sub(r"\D", "", str(item.get("unp", "")))
                domain = (item.get("domain") or "").lower().strip().removeprefix("www.")
                name = item.get("display_name") or item.get("short_name")
                if (len(unp) != 9 or not name or not domain or domain in seen_domains or unp in seen_unps
                        or domain in queued_domains or unp in queued_unps):
                    continue
                candidates.append((item, slug, label, category_url, unp, domain))
                queued_unps.add(unp)
                queued_domains.add(domain)
                # Keep the company stream diverse: at most two new records from a category per scan.
                added_for_category += 1
                if added_for_category >= 2:
                    break
        except Exception as exc:
            errors += 1
            print(f"  ОШИБКА {label}: {type(exc).__name__}: {exc}")

    for item, slug, label, source_url, unp, domain in candidates[:8]:
        message = make_prospect_message(item, slug, label, source_url)
        if not dry_run:
            if CRM_API_URL:
                prospect = {
                    "fingerprint": "company:" + unp,
                    "type": "prospect",
                    "source": "Digital Passport Belarus",
                    "source_url": item.get("passport_url") or source_url,
                    "title": item.get("display_name") or item.get("short_name") or "Компания без названия",
                    "description": f"Сфера: {item.get('oked_name') or label}. География: {item.get('city') or 'Беларусь'}, Беларусь.",
                    "original_text": "",
                    "client_name": item.get("display_name") or item.get("short_name"),
                    "geography": f"{item.get('city') or 'Беларусь'}, Беларусь",
                    "contacts": {},
                    "links": (["https://" + domain] if domain else []) + ([item.get("passport_url")] if item.get("passport_url") else []),
                    "potential_directions": prospect_directions(slug, item),
                    "unp": unp,
                    "company_domain": domain,
                    "reason": "Компания присутствует в публичном отраслевом каталоге; подтверждённая потребность в разработке не обнаружена.",
                }
                if publish_lead_to_crm(prospect, message):
                    total_sent += 1
            else:
                send_telegram(message)
                total_sent += 1
        total_new += 1
        seen_unps.add(unp)
        seen_domains.add(domain)
        cfg["seen_unps"] = list(seen_unps)[-10000:]
        cfg["seen_domains"] = list(seen_domains)[-10000:]
        if not dry_run:
            save_state(state)
    cfg["seen_unps"] = list(seen_unps)[-10000:]
    cfg["seen_domains"] = list(seen_domains)[-10000:]
    # If one or more category feeds failed, retry the same group tomorrow.
    # Successful categories have ETags and will answer with HTTP 304, while a
    # failed category gets another chance. Do not lose it for a whole week.
    if errors:
        cfg["last_scan_date"] = (today - timedelta(days=6)).isoformat()
    else:
        cfg["category_cursor"] = (start + 4) % len(DIGITAL_PASSPORT_CATEGORIES)
        cfg["last_scan_date"] = today.isoformat()
    if not dry_run:
        save_state(state)
    print(f"Потенциальные клиенты: новых {total_new}, отправлено {total_sent}, ошибок источника {errors}")
    return {"sent": total_sent, "new": total_new, "errors": errors}


def check_kwork_link(text, links=None):
    joined = (text or "") + " " + " ".join(links or [])
    return bool(re.search(r"(?:https?://)?(?:www\.)?kwork\.(?:ru|com)\b", joined, re.I))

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
        fingerprint = lead_fingerprint(post["text"])
        sent_fingerprints = set(state.get("sent_fingerprints", []))
        duplicate_sent = result["status"] in ("hot", "review") and fingerprint in sent_fingerprints
        if duplicate_sent:
            print(f"  #{post['id']}: дубликат из другого источника — сообщение не повторяется")
        elif result["status"] == "hot":
            counts["hot"] += 1
            message = make_message(post, config["name"], result)
            if not dry_run:
                crm_lead = build_crm_lead(post, config["name"], result, "hot")
                if publish_lead_to_crm(crm_lead, message):
                    counts["sent"] += 1
        elif not duplicate_sent and result["status"] == "review":
            counts["review"] += 1
            message = make_review_message(post, config["name"], result)
            if not dry_run:
                crm_lead = build_crm_lead(post, config["name"], result, "review")
                if publish_lead_to_crm(crm_lead, message):
                    counts["sent"] += 1
        elif result["status"] == "reject":
            counts["reject"] += 1
            message = None
        if not duplicate_sent and result["status"] in ("hot", "review"):
            sent_fingerprints.add(fingerprint)
            state["sent_fingerprints"] = list(sent_fingerprints)[-5000:]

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


def run_self_tests():
    import tempfile
    global STATE_FILE, fetch_posts, send_telegram, TOKEN, CHAT_ID, fetch_json_with_etag, CRM_API_URL, urlopen_with_retry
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
        ("Job developer проектный тизер", "⚡ Сайт-каталог B2B с CMS и закрытыми файлами. УЗНАТЬ БОЛЬШЕ https://kwork.ru/project/123", "reject", {"geo_required": True, "marketplace_source": True}),
        ("Тизер без географической проблемы всё равно на проверку", "⚡ Сайт-каталог B2B с CMS. УЗНАТЬ БОЛЬШЕ https://kwork.ru/project/123 Минск", "reject", {"geo_required": False, "marketplace_source": True}),
        ("Job developer партнерская программа", "⚡ Внедрение партнёрской программы. УЗНАТЬ БОЛЬШЕ https://kwork.ru/project/123", "reject", {"geo_required": True, "marketplace_source": True}),
        ("Fuzz рекрутер", "Нужен рекрутер в туристическое агентство, подбор менеджеров и SMM специалистов. Минск.", "reject", {"geo_required": False, "belarus_source": True, "marketplace_source": True}),
        ("Fuzz бухгалтер", "Нужен опытный бухгалтер для вновь открытого ООО, услуги, УСН, 4 человека. Минск.", "reject", {"geo_required": False, "belarus_source": True, "marketplace_source": True}),
        ("Fuzz графический дизайнер конспекта", "Ищем графического дизайнера для разработки конспекта по русскому языку для курсов. Требуется оформление уроков. Минск.", "reject", {"geo_required": False, "belarus_source": True, "marketplace_source": True}),
        ("Fuzz SMM", "Ищем специалиста на фрилансе для создания соцсетей Instagram Telegram TikTok для магазина одежды. Минск.", "reject", {"geo_required": False, "belarus_source": True, "marketplace_source": True}),
        ("Fuzz отзывы", "Размещение отзывов на Google и Яндекс картах. Брест.", "reject", {"geo_required": False, "belarus_source": True, "marketplace_source": True}),
        ("Fuzz интерьерная навигация", "Разработать интерьерный код мест общего пользования и навигацию в жилом доме. Минск.", "reject", {"geo_required": False, "belarus_source": True, "marketplace_source": True}),
        ("Fuzz логотип и визитки", "Разработка логотипа, макета визиток, рекламных буклетов и фирменного стиля. Минск.", "reject", {"geo_required": False, "belarus_source": True, "marketplace_source": True}),
        ("Fuzz Tsegla заказ сайта", "Заказ на разработку сайта для производства плитки и кирпича ручной формовки. Корпоративный сайт и форма заявки. Выполнить до: 31.12.2026. Минск.", "hot", {"geo_required": False, "belarus_source": True, "marketplace_source": True}),
        ("Job developer WordPress teaser", "⚡ Создание кастомных записей WordPress. УЗНАТЬ БОЛЬШЕ https://kwork.ru/project/123", "reject", {"geo_required": True, "marketplace_source": True}),
        ("Опыт как требование подрядчику", "Ищем исполнителя для разработки сайта на Python. Опыт работы от 3 лет, оплата по договору, Минск.", "hot", {"geo_required": True}),
        ("Личный кабинет партнёров как функция", "Нужно разработать сайт с личным кабинетом партнёра и учётом комиссий. Ищем подрядчика, Минск.", "hot", {"geo_required": True}),
        ("Модуль партнёрской программы CRM", "Ищем исполнителя для разработки модуля партнёрской программы в CRM, Минск.", "hot", {"geo_required": True}),
        ("Платформа обучения сотрудников", "Ищем подрядчика для создания платформы онлайн-обучения сотрудников с тестами и отчётами, Минск.", "hot", {"geo_required": True}),
        ("Явный поиск партнёра", "Ищем партнёра для совместной разработки CRM и обмена клиентами.", "reject", {"geo_required": True}),
        ("Штатная вакансия с опытом", "Ищем Python-разработчика в штат, опыт работы от 5 лет, зарплата от 4000 BYN.", "reject", {"geo_required": True}),
        ("Kwork полностью исключён", "Ищем разработчика сайта в Минске https://kwork.ru/project/123", "reject", {"geo_required": False}),
        ("Golubin проект с белорусской географией", "Требуется создать лендинг из четырёх блоков для компании в Беларуси. Бюджет обсуждается.", "hot", {"geo_required": True}),
        ("FreelanceBay без географии", "Задача: разработка Web App в Telegram для проекта по созданию AI-помощника. Ищем разработчика.", "review", {"geo_required": True}),
        ("Иностранный заказчик Москва", "Ищем исполнителя для разработки сайта. Заказчик находится в Москве, Россия.", "reject", {"geo_required": True}),
        ("FreelanceTaverna проектный сайт", "Ищу разработчика сайтов на Tilda. Нужен лендинг для компании в Минске, бюджет обсуждается.", "hot", {"geo_required": True}),
        ("FreelanceTaverna штатная вакансия", "Ищем веб-разработчика в штат на постоянную работу, зарплата и график.", "reject", {"geo_required": True}),
        ("FreeVacanciesIT проект без географии", "Нужно разработать сайт на 1С-Битрикс и подключить платежную систему. Бюджет 100000 рублей за проект.", "review", {"geo_required": True}),
        ("Zerocode зарубежная вакансия", "Ищем Python-разработчика в офис. Москва, Россия. Full-time, зарплата обсуждается.", "reject", {"geo_required": True}),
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

    weak_domain_location = extract_location("Сайт заказчика: https://example.by")
    weak_domain_geo_ok = weak_domain_location is None and analyze_post(
        "Ищем исполнителя для разработки сайта на Python. Подробности на https://example.by/project",
        {"geo_required": True}, today=today
    )["status"] == "review"
    print(f"{'PASS' if weak_domain_geo_ok else 'FAIL'} | Один домен .by не считается подтверждением географии")
    if not weak_domain_geo_ok:
        failures.append(("weak geo", "domain .by alone is not proof of Belarus", weak_domain_location))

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
    message_ok = "&lt;script&gt;" in rendered and "<script>" not in rendered and "https://example.by/task?a=1&amp;b=2" in rendered and "Оригинальная публикация" in rendered and "Оценка фильтра" not in rendered and "/100" not in rendered
    print(f"{'PASS' if message_ok else 'FAIL'} | Безопасное форматирование карточки и ссылок")
    if not message_ok:
        failures.append(("message formatting", "escaped HTML and links", rendered))

    hidden_link_label = external_link_label("Разработать сайт. УЗНАТЬ БОЛЬШЕ")
    plain_link_label = external_link_label("Нужно разработать сайт. Ссылка на сайт компании приложена.")
    link_label_ok = hidden_link_label == "Подробности проекта" and plain_link_label == "Ссылка из публикации"
    print(f"{'PASS' if link_label_ok else 'FAIL'} | Названия внешних ссылок соответствуют контексту")
    if not link_label_ok:
        failures.append(("external link label", "context-aware labels", (hidden_link_label, plain_link_label)))

    # Verify source-specific cleanup, the new Fuzz parsers and standardized message format.
    noisy = "⚡ Разработать адаптивный сайт на 1С-Битрикс под ключ 👉 УЗНАТЬ БОЛЬШЕ #1с #битрикс Больше проектов в нашем боте 🤖"
    cleaned = clean_post_text(noisy)
    cleanup_ok = "1С-Битрикс" in cleaned and "УЗНАТЬ БОЛЬШЕ" not in cleaned and "Больше проектов" not in cleaned and "#битрикс" not in cleaned
    print(f"{'PASS' if cleanup_ok else 'FAIL'} | Очистка рекламного хвоста и хештегов")
    if not cleanup_ok:
        failures.append(("source cleanup", "clean project text without promo", cleaned))

    index_fixture = "<a href='/orders/site-test/'>Разработка корпоративного сайта</a><a href='/orders/site-test/'>Подробнее</a><a href='/about'>О компании</a>"
    index_parser = FuzzIndexParser()
    index_parser.feed(index_fixture)
    index_ok = len(index_parser.links) == 2 and index_parser.links[0]["href"] == "https://fuzz.by/orders/site-test/" and index_parser.links[0]["text"] == "Разработка корпоративного сайта"
    print(f"{'PASS' if index_ok else 'FAIL'} | Fuzz.by: извлечение ссылок и названий заказов")
    if not index_ok:
        failures.append(("fuzz index parser", "one order, title anchor and details anchor", index_parser.links))

    detail_fixture = "<html><h1>Создание сайта</h1><p>Город: Минск</p><p>Описание</p><p>Ищем исполнителя для разработки сайта на Python.</p><p>Telegram: @client_test</p><time datetime='2026-12-29T10:00:00+00:00'></time><script>noise()</script></html>"
    detail_parser = FuzzDetailParser()
    detail_parser.feed(detail_fixture)
    detail_text = " ".join(detail_parser.parts)
    detail_ok = detail_parser.headings == ["Создание сайта"] and "Минск" in detail_text and "client_test" in detail_text and detail_parser.published == "2026-12-29T10:00:00+00:00" and "noise" not in detail_text
    print(f"{'PASS' if detail_ok else 'FAIL'} | Fuzz.by: извлечение описания, контакта и даты")
    if not detail_ok:
        failures.append(("fuzz detail parser", "title/text/contact/date; skip script", (detail_parser.headings, detail_text, detail_parser.published)))

    prospect_fixture = {
        "unp": "101477932", "display_name": "ОДО «Медицинский центр Кравира»", "short_name": "Кравира",
        "city": "Минск", "oked_name": "Общая врачебная практика", "domain": "kravira.by",
        "verification_status": "Сверено с госреестром", "passport_url": "https://digitalpassport.by/company.json"
    }
    prospect_message = make_prospect_message(prospect_fixture, "medicinskie-centry", "Медицинские центры", "https://digitalpassport.by/katalog/medicinskie-centry")
    prospect_ok = "ПОТЕНЦИАЛЬНЫЙ КЛИЕНТ" in prospect_message and "kravira.by" in prospect_message and "потребность в разработке не обнаружена" in prospect_message and "https://digitalpassport.by/company.json" in prospect_message
    print(f"{'PASS' if prospect_ok else 'FAIL'} | Карточка потенциального клиента: сайт, паспорт и пометка о гипотезах")
    if not prospect_ok:
        failures.append(("prospect card", "company info, web, passport, hypothesis label", prospect_message))

    # Mock four public directory JSON feeds. No external API or credentials are used.
    old_fetch_json = fetch_json_with_etag
    old_send = send_telegram
    old_state_file = STATE_FILE
    old_crm_url = CRM_API_URL
    fake_messages = []
    def fake_company_feed(url, etag=None):
        slug = url.rsplit("/", 1)[-1].removesuffix(".json")
        items = []
        for number in range(2):
            unp = str(100000000 + DIGITAL_PASSPORT_CATEGORIES.index((slug, dict(DIGITAL_PASSPORT_CATEGORIES).get(slug, ""))) * 10 + number)
            items.append({
                "unp": unp, "display_name": f"ООО Тестовая компания {slug} {number}",
                "short_name": f"Тест {number}", "city": "Минск", "oked_name": "Тестовая деятельность",
                "domain": f"test-{slug}-{number}.by", "verification_status": "Сверено с госреестром",
                "passport_url": f"https://digitalpassport.by/{unp}.json"
            })
        return {"items": items}, '"fixture-etag"', False
    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            STATE_FILE = Path(temp_dir) / "seen_leads.json"
            CRM_API_URL = ""  # Never send synthetic test companies to the live CRM.
            send_telegram = lambda message: fake_messages.append(message)
            fetch_json_with_etag = fake_company_feed
            prospect_state = {}
            first_scan = process_digital_passport_prospects(prospect_state, today=today)
            first_ok = first_scan["new"] == 8 and first_scan["sent"] == 8 and len(fake_messages) == 8 and len(prospect_state["prospects"]["seen_unps"]) == 8
            second_scan = process_digital_passport_prospects(prospect_state, today=date(2026, 12, 30))
            second_ok = second_scan["sent"] == 0
        directory_ok = first_ok and second_ok
    except Exception as exc:
        directory_ok = False
        first_ok = second_ok = False
        directory_error = repr(exc)
    finally:
        fetch_json_with_etag = old_fetch_json
        send_telegram = old_send
        STATE_FILE = old_state_file
        CRM_API_URL = old_crm_url
    print(f"{'PASS' if directory_ok else 'FAIL'} | Каталог компаний: 8 новых карточек, сохранение УНП и недельная дедупликация")
    if not directory_ok:
        failures.append(("digital passport module", "first scan sends 8; next scan respects interval", locals().get("directory_error", (first_scan if 'first_scan' in locals() else None, second_scan if 'second_scan' in locals() else None))))

    # Check that every source adapter is public and the excluded platform is absent.
    sources_ok = all(key in SOURCES for key in ("fuzz_by", "digitaltender", "job_developer", "golubin_channel", "freelancebay", "freelancetaverna", "FreeVacanciesIT", "zerocode_jobs")) and not any("kwork" in config.get("url", "").lower() for config in SOURCES.values())
    print(f"{'PASS' if sources_ok else 'FAIL'} | Реестр источников: 8 Telegram-лент подключены, Kwork отсутствует")
    if not sources_ok:
        failures.append(("source registry", "8 Telegram feeds and no Kwork", list(SOURCES)))

    # Temporary HTTP errors are retried; Telegram POST is deliberately not wrapped.
    old_urlopen_retry, old_sleep = urllib.request.urlopen, time.sleep
    retry_calls = []
    def retry_fixture(request, timeout=None):
        retry_calls.append(request.full_url)
        if len(retry_calls) == 1:
            raise urllib.error.HTTPError(request.full_url, 503, "temporary", {"Retry-After": "0"}, None)
        return PageResponse(b"recovered")
    try:
        urllib.request.urlopen = retry_fixture
        time.sleep = lambda seconds: None
        with urlopen_with_retry(urllib.request.Request("https://example.test/feed")) as response:
            retry_body = response.read()
        retry_ok = retry_body == b"recovered" and len(retry_calls) == 2
    finally:
        urllib.request.urlopen, time.sleep = old_urlopen_retry, old_sleep
    print(f"{'PASS' if retry_ok else 'FAIL'} | Повтор GET при временном HTTP 503")
    if not retry_ok:
        failures.append(("http retry", "retry 503 then recover", (retry_calls, locals().get("retry_body"))))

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

    # CRM payload normalization: keep the exact business facts, URLs and extracted contact data.
    crm_fixture = {
        "title": "Разработка корпоративного сайта",
        "text": "Ищем подрядчика для разработки корпоративного сайта на Python. Минск. Бюджет: 1500 BYN. Telegram: @client_test.",
        "url": "https://t.me/fuzz_by/777",
        "links": ["https://example.by/brief"],
        "published": "2026-12-29T10:00:00+00:00",
    }
    crm_result_fixture = {"reason": "Подтверждённая IT-задача", "deadline": "2027-01-15", "expired": False}
    crm_payload = build_crm_lead(crm_fixture, "Fuzz.by", crm_result_fixture, "hot")
    crm_payload_ok = (
        crm_payload["type"] == "hot" and crm_payload["source_url"] == crm_fixture["url"]
        and crm_payload["geography"] == "Минск" and "Python" in crm_payload["technologies"]
        and "1500 BYN" in crm_payload["budget"] and "@client_test" in crm_payload["contacts"].get("telegram", [])
        and crm_payload["links"] == crm_fixture["links"] and crm_payload["fingerprint"]
    )
    print(f"{'PASS' if crm_payload_ok else 'FAIL'} | CRM: нормализация заявки, бюджета, города, технологии, контакта и ссылок")
    if not crm_payload_ok:
        failures.append(("CRM payload", "complete normalized hot lead", crm_payload))

    # CRM transport: HMAC signature must match the exact compact UTF-8 request body; no token is sent in headers.
    old_crm_url, old_token, old_opener = CRM_API_URL, TOKEN, urlopen_with_retry
    crm_capture = {}
    class CRMResponse:
        def __init__(self, value): self.value = value
        def __enter__(self): return self
        def __exit__(self, exc_type, exc, tb): return False
        def read(self): return self.value
    def fake_crm_opener(request, timeout=None):
        crm_capture["url"] = request.full_url
        crm_capture["headers"] = {k.lower(): v for k, v in request.header_items()}
        crm_capture["body"] = request.data
        return CRMResponse(b'{"inserted":1,"duplicates":0}')
    try:
        CRM_API_URL, TOKEN, urlopen_with_retry = "https://crm.example.workers.dev", "test-bot-token", fake_crm_opener
        crm_sent = publish_lead_to_crm(crm_payload, "legacy fallback")
        expected_signature = hmac.new(TOKEN.encode(), crm_capture["body"], hashlib.sha256).hexdigest()
        crm_transport_ok = (
            crm_sent and crm_capture["url"] == CRM_API_URL + "/api/internal/ingest"
            and crm_capture["headers"].get("x-crm-signature") == expected_signature
            and "test-bot-token" not in str(crm_capture["headers"])
            and json.loads(crm_capture["body"].decode())["leads"][0]["type"] == "hot"
        )
    finally:
        CRM_API_URL, TOKEN, urlopen_with_retry = old_crm_url, old_token, old_opener
    print(f"{'PASS' if crm_transport_ok else 'FAIL'} | CRM: HMAC-подпись, компактный JSON и отсутствие токена в заголовках")
    if not crm_transport_ok:
        failures.append(("CRM transport", "signed ingestion request without token disclosure", crm_capture))

    total = len(tests) + 23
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
    print("\nЗапускаем единый поиск IT-заказчиков и потенциальных клиентов...")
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

    # Fuzz.by has a direct public order catalog in addition to its Telegram mirror.
    try:
        result = process_fuzz_website(state)
        for key in total:
            total[key] += result.get(key, 0)
    except Exception as exc:
        error_text = f"Fuzz.by web: {type(exc).__name__}: {exc}"
        source_errors.append(error_text)
        print(f"ОШИБКА источника {error_text}")

    # Public structured Belarusian company catalog. No API key, account or paid API required.
    try:
        prospect_result = process_digital_passport_prospects(state)
        total["sent"] += prospect_result.get("sent", 0)
    except Exception as exc:
        error_text = f"Потенциальные клиенты Digital Passport: {type(exc).__name__}: {exc}"
        source_errors.append(error_text)
        print(f"ОШИБКА источника {error_text}")

    print("\nЗакупки: официальные порталы доступны для просмотра, но открытый машинный feed/API без авторизации в проверенных источниках не подтверждён; автоматический сбор не включён, чтобы не использовать закрытые или предполагаемые endpoints.")
    save_state(state)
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
        print("Проверяйте предупреждения источников. Ошибка одного источника не останавливает остальные.")


if __name__ == "__main__":
    main()
