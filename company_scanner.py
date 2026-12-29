#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Independent Belarus company-prospect scanner for Belarus IT Lead Hunter.

Source:
  companies.directory public country endpoint:
  https://companies.directory/api/public/country/belarus/rows

The public endpoint requires no API key and documents a limit of 60 requests/minute.
This scanner makes at most five requests per daily run, queues returned rows, and
posts no more than COMPANY_SCAN_MAX_PER_RUN prospects to the existing CRM ingest API.

It does not contact businesses. It only records public business information.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import html.parser
import hmac
import ipaddress
import json
import os
import re
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo
from urllib.request import HTTPRedirectHandler, build_opener


API_URL = "https://companies.directory/api/public/country/belarus/rows"
SOURCE_PAGE = "https://companies.directory/belarus"
SOURCE_LABEL = "companies.directory (Foursquare / Overture; CC BY 4.0)"
USER_AGENT = "BelarusITLeadHunter/1.0 (+https://github.com/ibragimovdanil1418-sys/belarus-it-lead-hunter)"
STATE_FILE = Path("company_state.json")
ENDPOINT_FILE = Path("crm_endpoint.txt")
MINSK_TZ = ZoneInfo("Europe/Minsk")
REQUEST_TIMEOUT = 12
MAX_RESPONSE_BYTES = 350_000
QUERY_BATCH_SIZE = 5
DEFAULT_MAX_PER_RUN = 10
MAX_SEEN = 20_000
MAX_PENDING = 2_000
WEBSITE_CHECK_LIMIT = 10

# API filters are exact-match fields. The city/subindustry plan rotates over time.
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
    "Restaurant": "Ресторан",
    "Cafe": "Кафе",
    "Coffee Shop": "Кофейня",
    "Fast Food Restaurant": "Быстрое питание",
    "Bakery": "Пекарня",
    "Pizzeria": "Пиццерия",
    "Beauty Salon": "Салон красоты",
    "Hair Salon": "Парикмахерская",
    "Nail Salon": "Ногтевая студия",
    "Barbershop": "Барбершоп",
    "Automotive Repair Shop": "Автосервис / СТО",
    "Car Wash": "Автомойка",
    "Tire Shop": "Шиномонтаж",
    "Florist": "Флористика",
    "Flower Shop": "Цветочный магазин",
    "Clothing Store": "Магазин одежды",
    "Dental Clinic": "Стоматология",
    "Dentist's Office": "Стоматологический кабинет",
    "Hotel": "Гостиница / отель",
    "Gym": "Фитнес-клуб",
    "Construction Company": "Строительная компания",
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

CHAIN_TERMS = [
    "ozon", "wildberries", "wildberries", "mcdonald", "макдональд",
    "kfc", "burger king", "starbucks", "ikea", "zara", "h&m",
    "5 элемент", "5element", "евроопт", "европочта", "fix price",
]

ACTION_TERMS = [
    "заказать", "заказ онлайн", "онлайн-заказ", "корзина", "доставка",
    "записаться", "онлайн-запись", "бронирование", "забронировать",
    "book", "booking", "reserve", "reservation", "appointment",
    "order online", "checkout", "cart",
]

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
        data.setdefault("seen_fingerprints", [])
        data.setdefault("pending", [])
        if not isinstance(data["seen_fingerprints"], list):
            data["seen_fingerprints"] = []
        if not isinstance(data["pending"], list):
            data["pending"] = []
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
    plan: list[dict[str, str]] = []
    # First cover each target category across the whole country. The public API
    # documents has_website=1, but not has_website=0, so the first query is
    # deliberately unfiltered and missing website values are prioritised locally.
    for subindustry in SUBINDUSTRIES:
        plan.append({"city": "", "subindustry": subindustry, "has_website": ""})
        plan.append({"city": "", "subindustry": subindustry, "has_website": "1"})
    # Then broaden coverage by locality, including both Latin and Cyrillic spellings.
    for city in CITIES:
        for subindustry in SUBINDUSTRIES:
            plan.append({"city": city, "subindustry": subindustry, "has_website": ""})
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
            if exc.code == 429 and attempt < 2:
                retry_after = exc.headers.get("Retry-After", "")
                try:
                    wait = max(30, int(retry_after))
                except (TypeError, ValueError):
                    wait = 30
                print(f"  API ограничил частоту запросов; пауза {wait} сек.")
                time.sleep(min(wait, 60))
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            if attempt >= 2:
                raise
            time.sleep(2 ** attempt)
    raise RuntimeError("не удалось получить ответ каталога")


def fetch_query(query: dict[str, str]) -> list[dict[str, Any]]:
    params: dict[str, str] = {"subindustry": query["subindustry"]}
    if query.get("city"):
        params["city"] = query["city"]
    if query.get("has_website") == "1":
        params["has_website"] = "1"
        params["sort"] = "coverage"
    else:
        # The public API documents no negative has_website filter.
        params["sort"] = "name"
    payload = fetch_json(f"{API_URL}?{urllib.parse.urlencode(params)}")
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
    # Unfiltered results are sorted locally so records with no listed website
    # are considered before businesses that already have a domain.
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
        host = urllib.parse.urlsplit(raw).hostname or ""
    except ValueError:
        return ""
    return host.lower().removeprefix("www.").strip(".")


def stable_fingerprint(row: dict[str, Any]) -> str:
    domain = normalise_domain(str(row.get("website") or row.get("domain") or ""))
    # Include name and locality: unrelated SMEs can share Taplink/social hosts.
    identity = "|".join([
        domain,
        normalise(row.get("name") or row.get("company_name")),
        normalise(row.get("locality") or row.get("city") or row.get("_query_city")),
        normalise(row.get("address")),
        normalise(row.get("subindustry") or row.get("_query_subindustry")),
        normalise(row.get("row_key") or row.get("id") or row.get("record_id")),
    ])
    digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()
    return "companies-directory:" + digest


def is_chain_or_non_target(name: str) -> bool:
    value = normalise(name)
    return any(term in value for term in CHAIN_TERMS)


def public_url_check(url: str) -> None:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("разрешены только публичные HTTP(S)-адреса")
    if parsed.username or parsed.password:
        raise ValueError("URL с логином или паролем запрещён")
    host = parsed.hostname.lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
        raise ValueError("локальные адреса запрещены")
    try:
        literal = ipaddress.ip_address(host)
        addresses = [literal]
    except ValueError:
        records = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
        addresses = [ipaddress.ip_address(item[4][0]) for item in records]
    if not addresses or any(not address.is_global for address in addresses):
        raise ValueError("адрес разрешается в непубличный IP")


class SafeRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        public_url_check(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class HomepageParser(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title_parts: list[str] = []
        self.description = ""
        self.viewport = False
        self.text_parts: list[str] = []
        self.anchor_parts: list[str] = []
        self.current_anchor: list[str] | None = None
        self.skip_depth = 0
        self.in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {key.lower(): (value or "") for key, value in attrs}
        tag = tag.lower()
        if tag in {"script", "style", "noscript", "svg"}:
            self.skip_depth += 1
        if tag == "title":
            self.in_title = True
        if tag == "meta":
            name = values.get("name", "").lower()
            if name == "viewport":
                self.viewport = True
            if name == "description":
                self.description = values.get("content", "").strip()
        if tag == "a":
            self.current_anchor = []

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag == "title":
            self.in_title = False
        if tag == "a" and self.current_anchor is not None:
            self.anchor_parts.append(" ".join(self.current_anchor))
            self.current_anchor = None
        if tag in {"script", "style", "noscript", "svg"} and self.skip_depth:
            self.skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self.skip_depth:
            return
        value = re.sub(r"\s+", " ", data).strip()
        if not value:
            return
        if self.in_title:
            self.title_parts.append(value)
        self.text_parts.append(value)
        if self.current_anchor is not None:
            self.current_anchor.append(value)


def check_website(website: str) -> dict[str, Any]:
    if not website:
        return {
            "status": "not_listed",
            "score": 85,
            "online_status": "not_checked",
            "signals": ["Сайт не указан в публичной карточке каталога; это не доказывает, что сайта нет — нужна ручная проверка."],
            "checked_at": None,
            "contacts": {},
        }

    raw = website.strip()
    if "://" not in raw:
        raw = "https://" + raw
    try:
        public_url_check(raw)
        opener = build_opener(SafeRedirectHandler)
        request = urllib.request.Request(
            raw,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/xhtml+xml",
                "Range": "bytes=0-262143",
            },
        )
        with opener.open(request, timeout=8) as response:
            status_code = int(getattr(response, "status", 200))
            final_url = response.geturl()
            public_url_check(final_url)
            content_type = response.headers.get("Content-Type", "").lower()
            body = response.read(262144)
        checked_at = datetime.now(timezone.utc).isoformat()
        if "html" not in content_type and body[:100].lstrip().lower().startswith((b"<!doctype html", b"<html")) is False:
            return {
                "status": "active",
                "score": 35,
                "online_status": "not_checked",
                "signals": ["Сайт отвечает, но главная страница не распознана как HTML."],
                "checked_at": checked_at,
                "contacts": {},
            }

        parser = HomepageParser()
        parser.feed(body.decode("utf-8", "replace"))
        title = " ".join(parser.title_parts).strip()
        page_text = " ".join(parser.text_parts).lower()
        action_text = (page_text + " " + " ".join(parser.anchor_parts).lower())
        action_found = any(term in action_text for term in ACTION_TERMS)

        signals: list[str] = []
        score = 25
        if not parser.viewport:
            score += 20
            signals.append("Не обнаружен meta viewport — возможная проблема мобильной версии.")
        if not title or normalise(title) in {"home", "index", "главная", "untitled"}:
            score += 10
            signals.append("Заголовок страницы отсутствует или выглядит шаблонным.")
        if not parser.description:
            score += 5
            signals.append("Не обнаружено meta description.")
        if urllib.parse.urlsplit(final_url).scheme != "https":
            score += 5
            signals.append("Сайт открывается без HTTPS.")
        if action_found:
            online_status = "detected"
            signals.append("На главной странице обнаружены признаки онлайн-заказа или записи.")
        else:
            online_status = "not_detected_on_homepage"
            score += 15
            signals.append("На проверенной главной странице не обнаружены явные ссылки на онлайн-заказ или запись; это не доказывает отсутствие функции на других страницах.")
        if status_code >= 400:
            score += 20
            signals.append(f"Сайт ответил HTTP {status_code}.")
        score = max(0, min(90, score))

        contacts: dict[str, Any] = {}
        emails = list(dict.fromkeys(EMAIL_RE.findall(body.decode("utf-8", "replace"))))[:5]
        phones = list(dict.fromkeys(PHONE_RE.findall(body.decode("utf-8", "replace"))))[:5]
        if emails:
            contacts["email"] = emails
        if phones:
            contacts["phone_from_site"] = phones

        return {
            "status": "active" if status_code < 400 else "unavailable",
            "score": score,
            "online_status": online_status,
            "signals": signals or ["Сайт отвечает; явные проблемы на главной странице не обнаружены."],
            "checked_at": checked_at,
            "contacts": contacts,
        }
    except ValueError as exc:
        return {
            "status": "blocked",
            "score": 50,
            "online_status": "not_checked",
            "signals": [f"Проверка сайта пропущена по соображениям безопасности: {exc}"],
            "checked_at": None,
            "contacts": {},
        }
    except urllib.error.HTTPError as exc:
        checked_at = datetime.now(timezone.utc).isoformat()
        if exc.code in (404, 410):
            return {
                "status": "unavailable",
                "score": 80,
                "online_status": "not_checked",
                "signals": [f"Сайт вернул HTTP {exc.code}; возможно, адрес не работает."],
                "checked_at": checked_at,
                "contacts": {},
            }
        return {
            "status": "unknown",
            "score": 55,
            "online_status": "not_checked",
            "signals": [f"Сайт не удалось полноценно проверить (HTTP {exc.code}); это не считается подтверждением его неработоспособности."],
            "checked_at": checked_at,
            "contacts": {},
        }
    except Exception as exc:
        return {
            "status": "unknown",
            "score": 55,
            "online_status": "not_checked",
            "signals": [f"Не удалось проверить сайт: {type(exc).__name__}. Нужна ручная проверка."],
            "checked_at": None,
            "contacts": {},
        }


def category_label(row: dict[str, Any]) -> str:
    raw = str(row.get("subindustry") or row.get("_query_subindustry") or row.get("industry") or "Местный бизнес")
    return CATEGORY_RU.get(raw, raw)


def directions_for(row: dict[str, Any]) -> list[str]:
    sub = str(row.get("subindustry") or row.get("_query_subindustry") or "")
    return DIRECTIONS.get(sub, [
        "Современный сайт с описанием услуг",
        "Онлайн-заявка или запись, если это подходит бизнесу",
        "CRM и автоматизация работы с клиентами",
    ])


def make_company_lead(row: dict[str, Any], website_result: dict[str, Any]) -> dict[str, Any] | None:
    name = str(row.get("name") or row.get("company_name") or "").strip()
    if not name or is_chain_or_non_target(name):
        return None

    city = str(row.get("locality") or row.get("city") or row.get("_query_city") or "").strip()
    region = str(row.get("region") or "").strip()
    address = str(row.get("address") or "").strip()
    category = category_label(row)
    website = str(row.get("website") or row.get("domain") or "").strip()
    domain = normalise_domain(website)
    if domain in SOCIAL_HOSTS:
        # A social profile / link-in-bio is not treated as a company website.
        website = ""
        domain = ""
    location = ", ".join(part for part in [address, city, region, "Беларусь"] if part)
    if not city and not region:
        return None

    contacts: dict[str, Any] = {}
    phone = row.get("tel") or row.get("phone")
    email = row.get("email")
    facebook = row.get("facebook_id") or row.get("facebook")
    instagram = row.get("instagram")
    if phone:
        contacts["phone"] = str(phone)
    if email:
        contacts["email"] = str(email)
    if facebook:
        contacts["facebook"] = str(facebook)
    if instagram:
        contacts["instagram"] = str(instagram)
    for key, value in website_result.get("contacts", {}).items():
        if value and key not in contacts:
            contacts[key] = value

    links: list[str] = []
    if website:
        links.append(website if "://" in website else "https://" + website)
    if facebook:
        fb = str(facebook)
        links.append(fb if fb.startswith("http") else "https://facebook.com/" + fb.lstrip("@"))
    if instagram:
        ig = str(instagram)
        links.append(ig if ig.startswith("http") else "https://instagram.com/" + ig.lstrip("@"))
    links = list(dict.fromkeys(links))[:12]

    score = int(website_result.get("score", 50))
    site_status = str(website_result.get("status", "unknown"))
    online_status = str(website_result.get("online_status", "not_checked"))
    app_status = "not_checked"
    signals = list(website_result.get("signals", []))
    signals.append("Наличие мобильного приложения не проверялось.")
    if not website:
        signals.append("Отсутствие сайта не подтверждено: в источнике просто нет URL.")
    description_lines = [
        f"Категория: {category}",
        f"Местоположение: {location}",
        f"Сайт: {website or 'не указан в источнике'}",
        f"Статус проверки сайта: {site_status}",
        f"Оценка цифрового потенциала: {score}/100 (эвристическая оценка, не факт о потребности компании).",
        f"Онлайн-заказ / запись: {online_status}",
        "Мобильное приложение: не проверено",
        "",
        "Сигналы:",
        *[f"• {item}" for item in signals],
    ]
    title = f"{category} · {name}"[:180]
    fingerprint = stable_fingerprint(row)
    source_record_id = row.get("id") or row.get("row_key") or row.get("record_id")
    original = json.dumps(row, ensure_ascii=False, separators=(",", ":"))[:12000]

    return {
        "fingerprint": fingerprint,
        "type": "prospect",
        "source": SOURCE_LABEL,
        "source_url": str(row.get("url") or row.get("profile_url") or SOURCE_PAGE),
        "title": title,
        "description": "\n".join(description_lines)[:8000],
        "original_text": original,
        "client_name": name[:250],
        "geography": location[:250],
        "contacts": contacts,
        "links": links,
        "potential_directions": directions_for(row),
        "company_domain": domain or None,
        "unp": str(row.get("unp") or row.get("registration_number") or "") or None,
        "reason": (
            f"Категория: {category}. Эвристическая оценка цифрового потенциала: {score}/100. "
            "Публичный каталог не подтверждает, что компания ищет подрядчика; перед контактом проверь данные вручную."
        )[:1000],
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
    request = urllib.request.Request(
        crm_url() + "/api/internal/ingest",
        data=body,
        headers={
            "Content-Type": "application/json",
            "X-CRM-Signature": signature,
            "User-Agent": USER_AGENT,
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict) or payload.get("error"):
        raise RuntimeError(f"CRM вернула ошибку: {payload}")
    return payload


def fetch_next_batch(state: dict[str, Any]) -> None:
    plan = query_plan()
    cursor = int(state.get("cursor", 0)) % len(plan)
    pending = state.get("pending", [])
    successful = 0
    for offset in range(QUERY_BATCH_SIZE):
        query = plan[(cursor + offset) % len(plan)]
        try:
            rows = fetch_query(query)
            for row in rows:
                row["_source_name"] = SOURCE_LABEL
                pending.append(row)
            successful += 1
            state["cursor"] = (cursor + offset + 1) % len(plan)
            print(
                f"  {query['city']} · {query['subindustry']} · "
                f"сайт={query['has_website']}: получено {len(rows)}"
            )
        except Exception as exc:
            print(f"  ОШИБКА каталога {query}: {type(exc).__name__}: {exc}")
            break
        time.sleep(1.2)
    state["pending"] = pending[-MAX_PENDING:]
    state["last_query_batch_successful"] = successful == QUERY_BATCH_SIZE


def run_scan(force: bool = False, dry_run: bool = False) -> int:
    state = load_state()
    today = today_minsk()
    if not force and state.get("last_scan_date") == today:
        print("Сканер компаний уже выполнялся сегодня; пропускаем повторный запуск.")
        return 0

    if not state.get("pending"):
        fetch_next_batch(state)

    pending = state.get("pending", [])
    if not pending:
        state["last_scan_date"] = today
        save_state(state)
        print("Новых записей в текущей выборке нет. Курсор источника сохранён.")
        return 0

    seen = set(state.get("seen_fingerprints", []))
    max_per_run = max(1, min(50, int(os.environ.get("COMPANY_SCAN_MAX_PER_RUN", DEFAULT_MAX_PER_RUN))))
    selected: list[dict[str, Any]] = []
    processed_rows = 0
    website_checks = 0

    for row in pending:
        if len(selected) >= max_per_run:
            break
        processed_rows += 1
        fingerprint = stable_fingerprint(row)
        if fingerprint in seen:
            continue
        name = str(row.get("name") or row.get("company_name") or "").strip()
        if not name or is_chain_or_non_target(name):
            seen.add(fingerprint)
            continue
        website = str(row.get("website") or row.get("domain") or "").strip()
        if normalise_domain(website) in SOCIAL_HOSTS:
            website = ""
        if website and website_checks < WEBSITE_CHECK_LIMIT:
            result = check_website(website)
            website_checks += 1
        elif website:
            result = {
                "status": "not_checked",
                "score": 45,
                "online_status": "not_checked",
                "signals": ["Сайт указан в каталоге, но автоматическая проверка отложена до следующего цикла."],
                "checked_at": None,
                "contacts": {},
            }
        else:
            result = check_website("")
        lead = make_company_lead(row, result)
        if lead:
            selected.append(lead)
        else:
            seen.add(fingerprint)

    if dry_run:
        for lead in selected:
            print(json.dumps(lead, ensure_ascii=False, indent=2))
        return len(selected)

    posted_fingerprints: list[str] = []
    inserted_total = 0
    duplicate_total = 0
    for start in range(0, len(selected), 5):
        batch = selected[start:start + 5]
        result = post_to_crm(batch)
        inserted_total += int(result.get("inserted", 0))
        duplicate_total += int(result.get("duplicates", 0))
        posted_fingerprints.extend(item["fingerprint"] for item in batch)
        print(
            f"  CRM: добавлено {result.get('inserted', 0)}, "
            f"дубликатов {result.get('duplicates', 0)}"
        )

    seen.update(posted_fingerprints)
    # Remove exactly the rows we examined. Any unprocessed rows remain queued.
    state["pending"] = pending[processed_rows:]
    state["seen_fingerprints"] = list(seen)[-MAX_SEEN:]
    state["last_scan_date"] = today
    save_state(state)

    print(
        f"КОМПАНИИ: новых карточек {inserted_total}, дубликатов {duplicate_total}, "
        f"в очереди осталось {len(state['pending'])}, проверок сайтов {website_checks}."
    )
    print("Источник: companies.directory public API; контакты не отправлялись, только сохранены в CRM.")
    return inserted_total


def self_test() -> None:
    sample = {
        "name": "Цветочная мастерская Ромашка",
        "locality": "Gomel",
        "region": "Gomel Region",
        "subindustry": "Flower Shop",
        "website": "",
        "tel": "+375 29 123-45-67",
        "instagram": "@romashka",
    }
    result = check_website("")
    lead = make_company_lead(sample, result)
    assert lead is not None
    assert lead["type"] == "prospect"
    assert lead["company_domain"] is None
    assert "Цветочный магазин" in lead["title"]
    assert "не проверено" in lead["description"].lower()
    assert stable_fingerprint(sample) == stable_fingerprint(dict(sample))
    assert any(not item["city"] for item in query_plan())
    assert all(item["has_website"] in ("", "1") for item in query_plan())
    assert is_chain_or_non_target("Ozon пункт выдачи")
    try:
        public_url_check("http://127.0.0.1")
    except ValueError:
        pass
    else:
        raise AssertionError("private IP must be rejected")
    parser = HomepageParser()
    parser.feed('<html><head><title>Demo</title><meta name="viewport" content="width=device-width"><meta name="description" content="Demo"></head><body><a href="/booking">Записаться</a></body></html>')
    assert parser.viewport and "Demo" in parser.title_parts
    assert "Записаться" in " ".join(parser.anchor_parts)
    print("PASS | company scanner self-tests: classification, fingerprint, URL safety, website parser")


def main() -> int:
    parser = argparse.ArgumentParser(description="Сборщик потенциальных компаний Беларуси")
    parser.add_argument("--self-test", action="store_true", help="выполнить локальные тесты без сети")
    parser.add_argument("--force", action="store_true", help="разрешить повторный запуск в тот же день")
    parser.add_argument("--dry-run", action="store_true", help="собрать и показать карточки без отправки в CRM")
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
        raise
