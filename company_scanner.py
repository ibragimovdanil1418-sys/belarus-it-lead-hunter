#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""OSM/Geofabrik discovery -> evidence-based web research -> existing CRM."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from lead_hunter.crm_client import post_batch
from lead_hunter.normalization import fingerprint, normalise_domain
from lead_hunter.osm_source import build_jsonl, read_window
from lead_hunter.researcher import research_company
from lead_hunter.state import load_state, save_state

STATE_PATH = Path(os.environ.get("COMPANY_SCAN_STATE", "company_state.json"))
DEFAULT_MAX_PER_RUN = 10
MAX_SCAN_RECORDS = 2500
MAX_SEEN = 50000
SOURCE_NAME = "OpenStreetMap / Geofabrik Belarus (ODbL)"

CATEGORY_RU = {
    "shop": {"supermarket":"Супермаркет", "convenience":"Магазин у дома", "clothes":"Магазин одежды", "beauty":"Магазин косметики", "florist":"Цветочный магазин", "bakery":"Пекарня", "books":"Книжный магазин", "electronics":"Магазин электроники", "car_repair":"Автосервис", "car":"Автомагазин", "hairdresser":"Парикмахерская", "beauty_salon":"Салон красоты", "optician":"Оптика", "furniture":"Мебельный магазин", "hardware":"Строительный магазин", "mall":"Торговый центр"},
    "amenity": {"restaurant":"Ресторан", "cafe":"Кафе", "fast_food":"Быстрое питание", "dentist":"Стоматология", "clinic":"Клиника", "doctors":"Медицинский кабинет", "bank":"Банк", "pharmacy":"Аптека", "car_rental":"Прокат автомобилей", "fuel":"АЗС", "school":"Образовательная организация", "language_school":"Языковая школа", "fitness_centre":"Фитнес-клуб", "spa":"SPA-салон", "veterinary":"Ветеринарная клиника"},
    "office": {"company":"Компания", "it":"IT-компания", "insurance":"Страховая компания", "estate_agent":"Агентство недвижимости", "accountant":"Бухгалтерская компания", "lawyer":"Юридическая компания", "advertising_agency":"Рекламное агентство", "architect":"Архитектурное бюро", "consulting":"Консалтинговая компания"},
    "craft": {"carpenter":"Столярная мастерская", "electrician":"Электромонтажная компания", "plumber":"Сантехническая компания", "builder":"Строительная компания", "photographer":"Фотостудия", "shoemaker":"Ремонт обуви", "tailor":"Ателье"},
    "tourism": {"hotel":"Отель", "guest_house":"Гостевой дом", "hostel":"Хостел", "motel":"Мотель", "museum":"Музей"},
    "healthcare": {"clinic":"Клиника", "dentist":"Стоматология", "doctor":"Медицинский кабинет", "physiotherapist":"Физиотерапия"},
    "leisure": {"fitness_centre":"Фитнес-клуб", "sports_centre":"Спортивный центр", "sports_hall":"Спортивный зал"},
}
DIRECTIONS = {
    "Ресторан": ["Сайт с меню и актуальными предложениями", "Онлайн-заказ и доставка", "Бронирование столиков", "CRM и программа лояльности"],
    "Кафе": ["Сайт и онлайн-меню", "Предзаказ и доставка", "Бронирование", "CRM постоянных гостей"],
    "Салон красоты": ["Онлайн-запись", "Расписание мастеров", "Напоминания клиентам", "CRM и повторные визиты"],
    "Стоматология": ["Сайт услуг и врачей", "Онлайн-запись", "Напоминания о приёмах", "CRM обращений"],
    "Автосервис": ["Сайт услуг и прайс-лист", "Онлайн-запись на обслуживание", "CRM клиентов и автомобилей", "Автоматизация напоминаний о ТО"],
    "Отель": ["Сайт номеров и тарифов", "Модуль бронирования", "Онлайн-оплата", "CRM гостей"],
    "Магазин одежды": ["Каталог товаров", "Интернет-магазин", "Онлайн-оплата и доставка", "CRM и программа лояльности"],
    "Цветочный магазин": ["Каталог букетов", "Интернет-магазин", "Заказ и доставка", "Сезонные предложения и CRM"],
}


def md5_file(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def category(row: dict[str, Any]) -> str:
    key, value = str(row.get("category_key") or ""), str(row.get("category_value") or "")
    return CATEGORY_RU.get(key, {}).get(value, value.replace("_", " ").capitalize() if value else "Местная компания")


def make_lead(row: dict[str, Any], research: dict[str, Any]) -> dict[str, Any] | None:
    name = str(row.get("name") or "").strip()
    city = str(row.get("city") or "").strip()
    address = str(row.get("address") or "").strip()
    if not name or not (city or address or (row.get("lat") is not None and row.get("lon") is not None)):
        return None
    cat = category(row)
    website = str(row.get("website") or "").strip()
    domain = normalise_domain(website)
    location_parts = [address, city, str(row.get("region") or ""), "Беларусь"]
    location = ", ".join(dict.fromkeys(x for x in location_parts if x))
    if not city and not address and row.get("lat") is not None:
        location = f"Координаты: {row['lat']}, {row['lon']}, Беларусь"
    contacts: dict[str, Any] = {}
    for key in ("phone", "email", "facebook", "instagram"):
        if row.get(key): contacts[key] = str(row[key])
    contacts.update(research.get("contacts", {}))
    links = list(dict.fromkeys([str(x) for x in ([row.get("source_url")] + research.get("links", [])) if x]))
    evidence = research.get("evidence", [])
    evidence_lines = [f"- {item.get('claim','')} Источник: {item.get('url','')}" for item in evidence if item.get("url")]
    signals = [str(x) for x in research.get("signals", [])]
    score = int(research.get("digital_potential_score", 50))
    description = "\n".join([
        f"Категория: {cat}", f"Адрес: {location}", f"Сайт из OSM: {website or 'не указан'}",
        f"Онлайн-заказ/запись: {research.get('online_order_or_booking', 'not_confirmed')}",
        f"Оценка цифрового потенциала: {score}/100 (эвристика для приоритизации, не подтверждённая потребность).",
        f"Статус веб-поиска: {research.get('search_status', 'unknown')}",
        f"Исследовано: {research.get('researched_at', '')}", "", "Наблюдения:",
        *[f"- {x}" for x in signals], "", "Подтверждающие источники:", *(evidence_lines or ["- Дополнительные веб-источники не получены."]),
        "", "Важно: наличие потребности в разработке не установлено. Проверяйте компанию и факты перед контактом.",
    ])
    source_url = str(row.get("source_url") or "https://www.openstreetmap.org/")
    return {
        "fingerprint": fingerprint({"name": name, "city": city, "address": address, "website": website}),
        "type": "prospect", "source": SOURCE_NAME, "source_url": source_url,
        "title": f"{cat} · {name}"[:180], "description": description[:8000],
        "original_text": json.dumps({"osm": row, "research": research}, ensure_ascii=False)[:12000],
        "client_name": name[:250], "geography": location[:250], "contacts": contacts,
        "links": links[:12], "potential_directions": DIRECTIONS.get(cat, [
            "Современный сайт с описанием услуг", "Онлайн-заявки и запись", "CRM и автоматизация работы с клиентами"
        ]), "company_domain": domain or None,
        "reason": f"Источник: OpenStreetMap. Цифровой потенциал: {score}/100. Оценка основана только на перечисленных наблюдениях; потребность не подтверждена."[:1000],
    }


def prepare_osm_cache(pbf: Path, cache: Path) -> tuple[str, int]:
    if not pbf.is_file() or pbf.stat().st_size == 0:
        raise RuntimeError(f"PBF-файл не найден или пуст: {pbf}")
    digest = md5_file(pbf)
    meta = cache.with_suffix(cache.suffix + ".meta.json")
    valid = False
    if cache.exists() and meta.exists():
        try: valid = json.loads(meta.read_text(encoding="utf-8")).get("md5") == digest
        except (OSError, json.JSONDecodeError): valid = False
    if not valid:
        count = build_jsonl(pbf, cache)
        meta.write_text(json.dumps({"md5": digest, "records": count}, indent=2), encoding="utf-8")
    else:
        count = int(json.loads(meta.read_text(encoding="utf-8")).get("records", 0))
    return digest, count


def run(args: argparse.Namespace) -> int:
    state = load_state(STATE_PATH)
    digest, source_count = prepare_osm_cache(Path(args.pbf), Path(args.osm_cache))
    if state.get("osm_md5") != digest:
        print(f"Новая версия Geofabrik PBF: {digest}; курсор OSM сброшен.")
        state["osm_md5"], state["osm_offset"] = digest, 0
    offset = int(state.get("osm_offset", 0))
    max_per_run = max(1, min(30, int(os.environ.get("COMPANY_SCAN_MAX_PER_RUN", DEFAULT_MAX_PER_RUN))))
    rows, _window_end, eof = read_window(Path(args.osm_cache), offset, MAX_SCAN_RECORDS)
    print(f"OSM: записей в кэше {source_count}; позиция {offset}; просмотрено до {len(rows)}.")
    seen = set(state.get("seen_fingerprints", []))
    run_seen: set[str] = set()
    selected: list[dict[str, Any]] = []
    consumed = 0
    researched = 0
    api_key = os.environ.get("TAVILY_API_KEY", "").strip()
    for index, row in enumerate(rows):
        consumed = index + 1
        fp = fingerprint(row)
        if fp in seen or fp in run_seen:
            continue
        run_seen.add(fp)
        if not row.get("name") or not (row.get("city") or row.get("address") or row.get("lat") is not None):
            continue
        research = research_company(row, api_key)
        researched += 1
        lead = make_lead(row, research)
        if lead:
            selected.append(lead)
        if len(selected) >= max_per_run:
            break
    if not rows:
        next_offset = 0
    else:
        next_offset = offset + consumed
        if eof and consumed >= len(rows):
            next_offset = 0

    if args.dry_run:
        print(json.dumps({"selected": selected, "next_offset": next_offset}, ensure_ascii=False, indent=2))
        return 0

    inserted = duplicates = 0
    # Do not persist the cursor or seen-set until every batch has been accepted.
    for start in range(0, len(selected), 5):
        result = post_batch(selected[start:start + 5])
        inserted += result["inserted"]
        duplicates += result["duplicates"]
        print(f"CRM подтвердил пачку: inserted={result['inserted']}, duplicates={result['duplicates']}.")

    seen.update(item["fingerprint"] for item in selected)
    state["seen_fingerprints"] = list(seen)[-MAX_SEEN:]
    state["osm_offset"] = next_offset
    state["osm_md5"] = digest
    state["last_scan_date"] = datetime.now(timezone.utc).date().isoformat()
    state["last_run_successful"] = True
    state["stats"] = {"source_records": source_count, "scanned_this_run": consumed,
                      "researched_this_run": researched, "selected": len(selected),
                      "inserted": inserted, "duplicates": duplicates,
                      "search_api_configured": bool(api_key)}
    save_state(STATE_PATH, state)
    print("\nИТОГ СКАНИРОВАНИЯ")
    print(f"Объектов OSM в кэше: {source_count}")
    print(f"Просмотрено: {consumed}; исследовано: {researched}; подготовлено: {len(selected)}")
    print(f"CRM: добавлено {inserted}; уже существовало {duplicates}")
    print(f"Следующая позиция: {next_offset}; Tavily: {'включён' if api_key else 'НЕ НАСТРОЕН'}")
    if not api_key:
        print("ВНИМАНИЕ: без TAVILY_API_KEY нет полноценного поиска сайтов и соцсетей по названию компании.")
    return 0


def self_test() -> None:
    from lead_hunter.normalization import fingerprint
    from lead_hunter.osm_source import is_business, make_record
    from lead_hunter.researcher import _public_http_url
    sample_tags = {"name": "Тестовая кофейня", "amenity": "cafe", "addr:city": "Гомель", "website": "https://example.by"}
    record = make_record(sample_tags, "node", 123, 52.43, 31.01)
    assert record and record["city"] == "Гомель"
    assert is_business(sample_tags)
    assert not is_business({"name": "Жилой дом", "building": "yes"})
    assert fingerprint({"name":"Кафе А", "city":"Гомель"}) == fingerprint({"name":"Кафе А", "city":"Гомель"})
    assert fingerprint({"name":"Кафе А", "city":"Гомель"}) != fingerprint({"name":"Кафе Б", "city":"Гомель"})
    for url in ("file:///etc/passwd", "http://127.0.0.1", "http://169.254.169.254/latest/meta-data"):
        try: _public_http_url(url)
        except ValueError: pass
        else: raise AssertionError(f"Unsafe URL was accepted: {url}")
    lead = make_lead(record, {"digital_potential_score": 50, "signals": [], "evidence": [], "links": [], "contacts": {}, "search_status":"not_configured"})
    assert lead and lead["type"] == "prospect" and lead["fingerprint"].startswith("by-company:")
    print("PASS | OSM business filtering and record mapping")
    print("PASS | source-independent fingerprinting")
    print("PASS | SSRF URL scheme/private-IP guards")
    print("PASS | CRM prospect payload contract")


def main() -> int:
    parser = argparse.ArgumentParser(description="Belarus IT Lead Hunter: OSM + web research + CRM")
    parser.add_argument("--pbf", default=".cache/belarus-latest.osm.pbf")
    parser.add_argument("--osm-cache", default=".cache/belarus-companies.jsonl")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    return run(args)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ОШИБКА СКАНЕРА: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
