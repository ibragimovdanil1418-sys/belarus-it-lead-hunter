#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Independent Belarus company-prospect scanner.

This revision keeps the existing companies.directory API and CRM contract.
Source failures are reported as failures (not as an empty successful scan).
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

API_URL = "https://companies.directory/api/public/country/belarus/rows"
SOURCE_PAGE = "https://companies.directory/belarus"
SOURCE_LABEL = "companies.directory (Foursquare / Overture; CC BY 4.0)"
USER_AGENT = "BelarusITLeadHunter/1.1 (+https://github.com/ibragimovdanil1418-sys/belarus-it-lead-hunter)"
STATE_FILE = Path("company_state.json")
ENDPOINT_FILE = Path("crm_endpoint.txt")
MINSK_TZ = ZoneInfo("Europe/Minsk")
REQUEST_TIMEOUT = 15
MAX_RESPONSE_BYTES = 350_000
QUERY_BATCH_SIZE = 5
DEFAULT_MAX_PER_RUN = 10
MAX_SEEN = 20_000
MAX_PENDING = 2_000

CITIES = [
    "Minsk", "Минск", "Gomel", "Гомель", "Brest", "Брест",
    "Grodno", "Гродно", "Mogilev", "Могилёв", "Vitebsk", "Витебск",
    "Bobruisk", "Бобруйск", "Baranovichi", "Барановичи",
    "Borisov", "Борисов", "Pinsk", "Пинск", "Mozyr", "Мозырь",
    "Lida", "Лида", "Orsha", "Орша", "Novopolotsk", "Новополоцк",
    "Polotsk", "Полоцк", "Soligorsk", "Солигорск",
]
SUBINDUSTRIES = [
    "Restaurant", "Cafe", "Coffee Shop", "Fast Food Restaurant",
    "Bakery", "Pizzeria", "Beauty Salon", "Hair Salon", "Nail Salon",
    "Barbershop", "Automotive Repair Shop", "Car Wash", "Tire Shop",
    "Florist", "Flower Shop", "Clothing Store", "Dental Clinic",
    "Dentist's Office", "Hotel", "Gym", "Construction Company",
]
CATEGORY_RU = {
    "Restaurant": "Ресторан", "Cafe": "Кафе", "Coffee Shop": "Кофейня",
    "Fast Food Restaurant": "Быстрое питание", "Bakery": "Пекарня",
    "Pizzeria": "Пиццерия", "Beauty Salon": "Салон красоты",
    "Hair Salon": "Парикмахерская", "Nail Salon": "Ногтевая студия",
    "Barbershop": "Барбершоп", "Automotive Repair Shop": "Автосервис / СТО",
    "Car Wash": "Автомойка", "Tire Shop": "Шиномонтаж",
    "Florist": "Флористика", "Flower Shop": "Цветочный магазин",
    "Clothing Store": "Магазин одежды", "Dental Clinic": "Стоматология",
    "Dentist's Office": "Стоматологический кабинет", "Hotel": "Гостиница / отель",
    "Gym": "Фитнес-клуб", "Construction Company": "Строительная компания",
}
DIRECTIONS = {
    "Restaurant": ["Сайт и меню с актуальными позициями", "Онлайн-заказ / доставка", "Бронирование столиков", "CRM и программа лояльности"],
    "Cafe": ["Сайт и онлайн-меню", "Предзаказ и доставка", "Бронирование столиков", "CRM и программа лояльности"],
    "Coffee Shop": ["Сайт и онлайн-меню", "Предзаказ напитков", "Программа лояльности", "Автоматизация повторных заказов"],
    "Fast Food Restaurant": ["Онлайн-заказ и доставка", "Каталог меню", "Программа лояльности", "Интеграция заказов"],
    "Bakery": ["Каталог продукции", "Предзаказ и самовывоз", "Онлайн-заказ", "Программа лояльности"],
    "Pizzeria": ["Онлайн-заказ пиццы", "Каталог и конструктор заказа", "Доставка и оплата", "CRM повторных заказов"],
    "Beauty Salon": ["Онлайн-запись", "Расписание и напоминания", "CRM клиентов", "Программа лояльности"],
    "Hair Salon": ["Онлайн-запись", "Расписание мастеров", "Напоминания клиентам", "CRM и повторные визиты"],
    "Nail Salon": ["Онлайн-запись", "Портфолио работ", "Расписание и напоминания", "CRM клиентов"],
    "Barbershop": ["Онлайн-запись", "Выбор мастера и времени", "Напоминания", "CRM и программа лояльности"],
    "Automotive Repair Shop": ["Онлайн-запись на обслуживание", "Форма заявки и расчёта", "CRM клиентов и автомобилей", "Напоминания о ТО"],
    "Car Wash": ["Онлайн-запись", "Выбор услуги и времени", "Абонементы и лояльность", "CRM клиентов"],
    "Tire Shop": ["Онлайн-запись на шиномонтаж", "Сезонная запись", "Напоминания клиентам", "CRM"],
    "Florist": ["Каталог букетов", "Интернет-магазин", "Заказ и доставка", "Сезонные предложения и лояльность"],
    "Flower Shop": ["Каталог букетов", "Интернет-магазин", "Заказ и доставка", "CRM повторных заказов"],
    "Clothing Store": ["Каталог товаров", "Интернет-магазин", "Онлайн-оплата и доставка", "Программа лояльности"],
    "Dental Clinic": ["Онлайн-запись", "Расписание врачей", "Напоминания о приёмах", "CRM пациентов"],
    "Dentist's Office": ["Онлайн-запись", "Сайт с услугами и врачами", "Напоминания о приёмах", "CRM пациентов"],
    "Hotel": ["Модуль бронирования", "Онлайн-оплата", "Сайт с номерами и тарифами", "CRM гостей"],
    "Gym": ["Расписание занятий", "Онлайн-запись", "Абонементы и платежи", "CRM клиентов"],
    "Construction Company": ["Сайт-портфолио", "Форма расчёта / заявки", "Каталог услуг", "CRM обращений"],
}
SOCIAL_HOSTS = {"facebook.com", "www.facebook.com", "instagram.com", "www.instagram.com", "vk.com", "www.vk.com", "t.me", "taplink.cc", "www.taplink.cc", "linktr.ee", "www.linktr.ee"}
CHAIN_TERMS = ["ozon", "wildberries", "mcdonald", "макдональд", "kfc", "burger king", "starbucks", "ikea", "zara", "h&m", "5 элемент", "5element", "евроопт", "европочта", "fix price"]
ACTION_TERMS = ["заказать", "заказ онлайн", "онлайн-заказ", "корзина", "доставка", "записаться", "онлайн-запись", "бронирование", "забронировать", "book", "booking", "reserve", "reservation", "appointment", "order online", "checkout", "cart"]
EMAIL_RE = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.I)
PHONE_RE = re.compile(r"(?<!\w)(?:\+?\d[\d\s().-]{7,}\d)(?!\w)")

def today_minsk() -> str:
    return datetime.now(timezone.utc).astimezone(MINSK_TZ).date().isoformat()

def load_state() -> dict[str, Any]:
    if not STATE_FILE.exists():
        return {"cursor": 0, "last_scan_date": "", "seen_fingerprints": [], "pending": []}
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("state root must be an object")
        data.setdefault("cursor", 0)
        data.setdefault("last_scan_date", "")
        data.setdefault("last_query_batch_successful", False)
        data.setdefault("seen_fingerprints", [])
        data.setdefault("pending", [])
        if not isinstance(data["seen_fingerprints"], list) or not isinstance(data["pending"], list):
            raise ValueError("invalid state list")
        return data
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise RuntimeError(f"Не удалось прочитать {STATE_FILE}: {exc}") from exc

def save_state(state: dict[str, Any]) -> None:
    state["seen_fingerprints"] = list(dict.fromkeys(state.get("seen_fingerprints", [])))[-MAX_SEEN:]
    state["pending"] = state.get("pending", [])[-MAX_PENDING:]
    tmp = STATE_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(STATE_FILE)

def query_plan() -> list[dict[str, str]]:
    plan = []
    for sub in SUBINDUSTRIES:
        plan.append({"city": "", "subindustry": sub, "has_website": ""})
        plan.append({"city": "", "subindustry": sub, "has_website": "1"})
    for city in CITIES:
        for sub in SUBINDUSTRIES:
            plan.append({"city": city, "subindustry": sub, "has_website": ""})
    return plan

def fetch_json(url: str) -> dict[str, Any]:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
                raw = response.read(MAX_RESPONSE_BYTES + 1)
                if len(raw) > MAX_RESPONSE_BYTES:
                    raise ValueError("ответ каталога превышает допустимый размер")
                payload = json.loads(raw.decode("utf-8"))
                if not isinstance(payload, dict):
                    raise ValueError("неожиданный формат ответа каталога")
                if payload.get("error"):
                    raise RuntimeError(str(payload.get("message") or payload["error"]))
                return payload
        except urllib.error.HTTPError as exc:
            body = exc.read(1000).decode("utf-8", "replace").strip()
            if exc.code == 429 and attempt < 2:
                try:
                    wait = max(30, int(exc.headers.get("Retry-After", "30")))
                except (TypeError, ValueError):
                    wait = 30
                print(f"API rate limit: пауза {min(wait, 60)} сек.")
                time.sleep(min(wait, 60))
                continue
            detail = body or "(тело ответа пустое)"
            raise RuntimeError(f"Каталог вернул HTTP {exc.code} для {url}. Ответ сервера: {detail}") from exc
        except (urllib.error.URLError, TimeoutError):
            if attempt >= 2:
                raise
            time.sleep(2 ** attempt)
    raise RuntimeError("не удалось получить ответ каталога")

def fetch_query(query: dict[str, str]) -> list[dict[str, Any]]:
    params = {"subindustry": query["subindustry"]}
    if query.get("city"):
        params["city"] = query["city"]
    if query.get("has_website") == "1":
        params["has_website"] = "1"
        params["sort"] = "coverage"
    else:
        params["sort"] = "name"
    url = f"{API_URL}?{urllib.parse.urlencode(params)}"
    payload = fetch_json(url)
    rows = payload.get("rows", [])
    if not isinstance(rows, list):
        raise ValueError("поле rows отсутствует или имеет неверный тип")
    result = []
    for row in rows:
        if isinstance(row, dict):
            item = dict(row)
            item["_query_city"] = query.get("city", "")
            item["_query_subindustry"] = query["subindustry"]
            item["_query_has_website"] = query.get("has_website", "")
            result.append(item)
    if query.get("has_website") != "1":
        result.sort(key=lambda item: bool(item.get("website") or item.get("domain")))
    return result

def normalise(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip().casefold()

def normalise_domain(value: str | None) -> str:
    if not value:
        return ""
    raw = str(value).strip()
    if not raw:
        return ""
    if "://" not in raw:
        raw = "https://" + raw
    try:
        return (urllib.parse.urlsplit(raw).hostname or "").lower().removeprefix("www.").strip(".")
    except ValueError:
        return ""

def stable_fingerprint(row: dict[str, Any]) -> str:
    identity = "|".join([
        normalise_domain(str(row.get("website") or row.get("domain") or "")),
        normalise(row.get("name") or row.get("company_name")),
        normalise(row.get("locality") or row.get("city") or row.get("_query_city")),
        normalise(row.get("address")),
        normalise(row.get("subindustry") or row.get("_query_subindustry")),
        normalise(row.get("row_key") or row.get("id") or row.get("record_id")),
    ])
    return "companies-directory:" + hashlib.sha256(identity.encode("utf-8")).hexdigest()

def is_chain_or_non_target(name: str) -> bool:
    value = normalise(name)
    return any(term in value for term in CHAIN_TERMS)

def check_website(website: str) -> dict[str, Any]:
    if not website:
        return {"status": "not_listed", "score": 85, "online_status": "not_checked",
                "signals": ["Сайт не указан в публичной карточке; это не доказывает, что сайта нет."],
                "checked_at": None, "contacts": {}}
    raw = website.strip()
    if "://" not in raw:
        raw = "https://" + raw
    try:
        request = urllib.request.Request(raw, headers={"User-Agent": USER_AGENT, "Range": "bytes=0-262143"})
        with urllib.request.urlopen(request, timeout=8) as response:
            status = int(getattr(response, "status", 200))
            final_url = response.geturl()
            content_type = response.headers.get("Content-Type", "").lower()
            body = response.read(262144).decode("utf-8", "replace")
        title_match = re.search(r"<title[^>]*>(.*?)</title>", body, re.I | re.S)
        title = re.sub(r"\s+", " ", title_match.group(1)).strip() if title_match else ""
        viewport = bool(re.search(r'<meta[^>]+name=["\']viewport["\']', body, re.I))
        action = any(term in body.lower() for term in ACTION_TERMS)
        score = 25 + (0 if viewport else 20) + (0 if title else 10) + (0 if "description" in body.lower() else 5) + (15 if not action else 0)
        signals = []
        if not viewport: signals.append("Не обнаружен meta viewport.")
        if not title: signals.append("Заголовок страницы отсутствует.")
        if action: signals.append("На главной странице найдены признаки онлайн-заказа или записи.")
        else: signals.append("На главной странице не найдены явные признаки заказа/записи; другие страницы не проверялись.")
        emails = list(dict.fromkeys(EMAIL_RE.findall(body)))[:5]
        phones = list(dict.fromkeys(PHONE_RE.findall(body)))[:5]
        contacts = {}
        if emails: contacts["email"] = emails
        if phones: contacts["phone_from_site"] = phones
        return {"status": "active" if status < 400 else "unavailable", "score": min(90, score),
                "online_status": "detected" if action else "not_detected_on_homepage",
                "signals": signals, "checked_at": datetime.now(timezone.utc).isoformat(), "contacts": contacts}
    except Exception as exc:
        return {"status": "unknown", "score": 55, "online_status": "not_checked",
                "signals": [f"Проверка сайта не дала надёжного результата: {type(exc).__name__}."],
                "checked_at": None, "contacts": {}}

def category_label(row: dict[str, Any]) -> str:
    raw = str(row.get("subindustry") or row.get("_query_subindustry") or row.get("industry") or "Местный бизнес")
    return CATEGORY_RU.get(raw, raw)

def directions_for(row: dict[str, Any]) -> list[str]:
    sub = str(row.get("subindustry") or row.get("_query_subindustry") or "")
    return DIRECTIONS.get(sub, ["Современный сайт с описанием услуг", "Онлайн-заявка или запись", "CRM и автоматизация работы с клиентами"])

def make_company_lead(row: dict[str, Any], website_result: dict[str, Any]) -> dict[str, Any] | None:
    name = str(row.get("name") or row.get("company_name") or "").strip()
    if not name or is_chain_or_non_target(name):
        return None
    city = str(row.get("locality") or row.get("city") or row.get("_query_city") or "").strip()
    region = str(row.get("region") or "").strip()
    address = str(row.get("address") or "").strip()
    if not city and not region:
        return None
    category = category_label(row)
    website = str(row.get("website") or row.get("domain") or "").strip()
    domain = normalise_domain(website)
    if domain in SOCIAL_HOSTS:
        website, domain = "", ""
    location = ", ".join(part for part in (address, city, region, "Беларусь") if part)
    contacts: dict[str, Any] = {}
    for key, value in (("phone", row.get("tel") or row.get("phone")), ("email", row.get("email")),
                       ("facebook", row.get("facebook_id") or row.get("facebook")), ("instagram", row.get("instagram"))):
        if value:
            contacts[key] = str(value)
    contacts.update({k: v for k, v in website_result.get("contacts", {}).items() if v and k not in contacts})
    links = []
    if website: links.append(website if "://" in website else "https://" + website)
    for key, prefix in (("facebook", "https://facebook.com/"), ("instagram", "https://instagram.com/")):
        value = row.get(key) or row.get(key + "_id")
        if value:
            value = str(value)
            links.append(value if value.startswith("http") else prefix + value.lstrip("@"))
    score = int(website_result.get("score", 50))
    signals = list(website_result.get("signals", [])) + ["Наличие мобильного приложения не проверялось."]
    if not website: signals.append("Отсутствие сайта не подтверждено: в источнике просто нет URL.")
    description = "\n".join([
        f"Категория: {category}", f"Местоположение: {location}",
        f"Сайт: {website or 'не указан в источнике'}",
        f"Статус проверки сайта: {website_result.get('status', 'unknown')}",
        f"Оценка цифрового потенциала: {score}/100 (эвристика, не подтверждённая потребность).",
        f"Онлайн-заказ / запись: {website_result.get('online_status', 'not_checked')}",
        "Мобильное приложение: не проверено", "", "Сигналы:", *[f"• {x}" for x in signals],
    ])
    original = json.dumps(row, ensure_ascii=False, separators=(",", ":"))[:12000]
    return {
        "fingerprint": stable_fingerprint(row), "type": "prospect", "source": SOURCE_LABEL,
        "source_url": str(row.get("url") or row.get("profile_url") or SOURCE_PAGE),
        "title": f"{category} · {name}"[:180], "description": description[:8000],
        "original_text": original, "client_name": name[:250], "geography": location[:250],
        "contacts": contacts, "links": list(dict.fromkeys(links))[:12],
        "potential_directions": directions_for(row), "company_domain": domain or None,
        "unp": str(row.get("unp") or row.get("registration_number") or "") or None,
        "reason": f"Категория: {category}. Оценка цифрового потенциала: {score}/100. Каталог не подтверждает, что компания ищет подрядчика; проверь данные перед контактом."[:1000],
    }

def crm_url() -> str:
    value = os.environ.get("CRM_API_URL", "").strip().rstrip("/")
    if not value and ENDPOINT_FILE.exists():
        value = ENDPOINT_FILE.read_text(encoding="utf-8").strip().rstrip("/")
    if not value:
        raise RuntimeError("CRM_API_URL не задан и crm_endpoint.txt не найден")
    return value

def post_to_crm(leads: list[dict[str, Any]]) -> dict[str, Any]:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("Не задан GitHub Secret TELEGRAM_BOT_TOKEN")
    body = json.dumps({"leads": leads}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    signature = hmac.new(token.encode("utf-8"), body, hashlib.sha256).hexdigest()
    request = urllib.request.Request(crm_url() + "/api/internal/ingest", data=body,
        headers={"Content-Type": "application/json", "X-CRM-Signature": signature, "User-Agent": USER_AGENT}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read(1000).decode("utf-8", "replace")
        raise RuntimeError(f"CRM HTTP {exc.code}: {detail}") from exc
    if not isinstance(payload, dict) or payload.get("error"):
        raise RuntimeError(f"CRM вернула ошибку: {payload}")
    return payload

def fetch_next_batch(state: dict[str, Any]) -> None:
    plan = query_plan()
    cursor = int(state.get("cursor", 0)) % len(plan)
    pending = list(state.get("pending", []))
    successful = 0
    for offset in range(QUERY_BATCH_SIZE):
        query = plan[(cursor + offset) % len(plan)]
        try:
            rows = fetch_query(query)
        except Exception as exc:
            print(f"ОШИБКА ИСТОЧНИКА. Запрос не пройден: {query}", file=sys.stderr)
            print(f"Причина: {type(exc).__name__}: {exc}", file=sys.stderr)
            print("Курсор не продвинут, дата успешного запуска не записана.", file=sys.stderr)
            raise
        for row in rows:
            row["_source_name"] = SOURCE_LABEL
            pending.append(row)
        successful += 1
        state["cursor"] = (cursor + offset + 1) % len(plan)
        print(f"  {query['city']} · {query['subindustry']} · сайт={query['has_website']}: получено {len(rows)}")
        time.sleep(1.2)
    state["pending"] = pending[-MAX_PENDING:]
    state["last_query_batch_successful"] = successful == QUERY_BATCH_SIZE

def run_scan(force: bool = False, dry_run: bool = False) -> int:
    state = load_state()
    today = today_minsk()
        if (
        not force
        and state.get("last_scan_date") == today
        and state.get("last_query_batch_successful") is True
    ):
        print("Сканер компаний уже успешно выполнялся сегодня; повторный запуск пропущен.")
        return 0
    if not state.get("pending"):
        fetch_next_batch(state)
    pending = state.get("pending", [])
    if not pending:
        state["last_scan_date"] = today
        state["last_query_batch_successful"] = True
        save_state(state)
        print("Источник успешно ответил, но в этой выборке нет записей.")
        return 0
    seen = set(state.get("seen_fingerprints", []))
    max_per_run = max(1, min(50, int(os.environ.get("COMPANY_SCAN_MAX_PER_RUN", DEFAULT_MAX_PER_RUN))))
    selected, processed_rows, website_checks = [], 0, 0
    for row in pending:
        if len(selected) >= max_per_run:
            break
        processed_rows += 1
        fp = stable_fingerprint(row)
        if fp in seen:
            continue
        name = str(row.get("name") or row.get("company_name") or "").strip()
        if not name or is_chain_or_non_target(name):
            seen.add(fp)
            continue
        website = str(row.get("website") or row.get("domain") or "").strip()
        if normalise_domain(website) in SOCIAL_HOSTS:
            website = ""
        if website and website_checks < 10:
            result = check_website(website)
            website_checks += 1
        elif website:
            result = {"status": "not_checked", "score": 45, "online_status": "not_checked",
                      "signals": ["Сайт указан в каталоге, но проверка отложена."], "checked_at": None, "contacts": {}}
        else:
            result = check_website("")
        lead = make_company_lead(row, result)
        if lead: selected.append(lead)
        else: seen.add(fp)
    if dry_run:
        for lead in selected:
            print(json.dumps(lead, ensure_ascii=False, indent=2))
        return 0
    inserted = duplicates = 0
    posted = []
    for start in range(0, len(selected), 5):
        batch = selected[start:start + 5]
        result = post_to_crm(batch)
        inserted += int(result.get("inserted", 0))
        duplicates += int(result.get("duplicates", 0))
        posted.extend(item["fingerprint"] for item in batch)
        print(f"CRM: добавлено {result.get('inserted', 0)}, дубликатов {result.get('duplicates', 0)}")
    seen.update(posted)
    state["pending"] = pending[processed_rows:]
    state["seen_fingerprints"] = list(seen)[-MAX_SEEN:]
    state["last_scan_date"] = today
    state["last_query_batch_successful"] = True
    save_state(state)
    print(f"ИТОГ: новых карточек {inserted}, дубликатов {duplicates}, в очереди {len(state['pending'])}, проверок сайтов {website_checks}.")
    return 0

def self_test() -> None:
    sample = {"name": "Цветочная мастерская Ромашка", "locality": "Gomel",
              "region": "Gomel Region", "subindustry": "Flower Shop", "website": "",
              "tel": "+375 29 123-45-67", "instagram": "@romashka"}
    lead = make_company_lead(sample, check_website(""))
    assert lead and lead["type"] == "prospect"
    assert lead["company_domain"] is None
    assert "Цветочный магазин" in lead["title"]
    assert stable_fingerprint(sample) == stable_fingerprint(dict(sample))
    assert is_chain_or_non_target("Ozon пункт выдачи")
    assert len(query_plan()) > 100
    # Verify a failed source request cannot be mistaken for an empty success.
    try:
        fetch_json("https://127.0.0.1:1/unreachable")
    except Exception:
        pass
    else:
        raise AssertionError("unreachable endpoint unexpectedly succeeded")
    print("PASS | scanner self-tests: CRM lead shape, deduplication, query plan, source error handling")

def main() -> int:
    parser = argparse.ArgumentParser(description="Сборщик потенциальных компаний Беларуси")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    return run_scan(force=args.force, dry_run=args.dry_run)

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ОШИБКА СКАНЕРА КОМПАНИЙ: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
