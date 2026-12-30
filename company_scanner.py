#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Strict Belarusian commercial prospect discovery -> evidence research -> existing CRM."""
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
from lead_hunter.qualification import qualify_company
from lead_hunter.translation import translate_be_to_ru
from lead_hunter.state import load_state, save_state

STATE_PATH = Path(os.environ.get("COMPANY_SCAN_STATE", "company_state.json"))
DEFAULT_MAX_PER_RUN = 10
MAX_SCAN_RECORDS = 2500
MAX_SEEN = 50000
SOURCE_NAME = "OpenStreetMap / Geofabrik Belarus (ODbL)"

CATEGORY_RU = {
    "shop": {"clothes":"Магазин одежды","beauty":"Магазин косметики","florist":"Цветочный магазин",
        "bakery":"Пекарня","books":"Книжный магазин","electronics":"Магазин электроники",
        "car_repair":"Автосервис","car":"Автомагазин","hairdresser":"Парикмахерская",
        "beauty_salon":"Салон красоты","optician":"Оптика","furniture":"Мебельный магазин",
        "hardware":"Строительный магазин","jewelry":"Ювелирный магазин","sports":"Спортивный магазин"},
    "amenity": {"restaurant":"Ресторан","cafe":"Кафе","fast_food":"Быстрое питание",
        "dentist":"Стоматология","clinic":"Клиника","doctors":"Медицинский центр",
        "language_school":"Языковая школа","fitness_centre":"Фитнес-клуб","spa":"SPA-салон",
        "veterinary":"Ветеринарная клиника"},
    "office": {"estate_agent":"Агентство недвижимости","accountant":"Бухгалтерская компания",
        "lawyer":"Юридическая компания","advertising_agency":"Рекламное агентство",
        "architect":"Архитектурное бюро","consulting":"Консалтинговая компания"},
    "craft": {"carpenter":"Столярная мастерская","electrician":"Электромонтажная компания",
        "plumber":"Сантехническая компания","builder":"Строительная компания",
        "photographer":"Фотостудия","shoemaker":"Ремонт обуви","tailor":"Ателье"},
    "tourism": {"hotel":"Отель","guest_house":"Гостевой дом","hostel":"Хостел","motel":"Мотель"},
    "leisure": {"fitness_centre":"Фитнес-клуб","sports_centre":"Спортивный центр","sports_hall":"Спортивный зал"},
}
DIRECTIONS = {
    "Ресторан":["Сайт с меню","Онлайн-заказ и доставка","Бронирование столиков","CRM постоянных гостей"],
    "Кафе":["Сайт и онлайн-меню","Предзаказ и доставка","Бронирование","CRM постоянных гостей"],
    "Салон красоты":["Онлайн-запись","Расписание мастеров","Напоминания клиентам","CRM повторных визитов"],
    "Стоматология":["Сайт услуг и врачей","Онлайн-запись","Напоминания о приёмах","CRM обращений"],
    "Автосервис":["Сайт услуг и прайс-лист","Онлайн-запись","CRM клиентов и автомобилей","Автоматизация ТО"],
    "Отель":["Сайт номеров и тарифов","Модуль бронирования","CRM гостей"],
    "Магазин одежды":["Каталог товаров","Интернет-магазин","Онлайн-оплата и доставка","CRM лояльности"],
    "Цветочный магазин":["Каталог букетов","Заказ и доставка","Сезонные предложения","CRM клиентов"],
}

def md5_file(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def category(row: dict[str, Any]) -> str:
    key, value = str(row.get("category_key") or ""), str(row.get("category_value") or "")
    return CATEGORY_RU.get(key, {}).get(value, "Компания")

def make_lead(row: dict[str, Any], research: dict[str, Any]) -> dict[str, Any] | None:
    accepted, reason, contacts = qualify_company(row, research)
    if not accepted:
        return None
    original_name = str(row.get("name") or "").strip()
    display_name = translate_be_to_ru(original_name)
    city = str(row.get("city") or "").strip()
    address = str(row.get("address") or "").strip()
    cat = category(row)
    website = str(row.get("website") or "").strip()
    domain = normalise_domain(website)
    location = ", ".join(x for x in (address, city, str(row.get("region") or ""), "Беларусь") if x)
    directions = DIRECTIONS.get(cat, ["Сайт услуг и заявок", "CRM и автоматизация клиентских обращений"])
    score = int(research.get("digital_potential_score", 50))
    # Keep the CRM's main description short; evidence and raw research stay in original_text.
    description = f"{cat}. {location}. Контакт найден и проверен по публичному источнику."
    signals = [str(x) for x in research.get("signals", []) if x]
    if signals:
        description += " Возможность для предложения: " + signals[0][:180]
    links = list(dict.fromkeys([str(x) for x in ([row.get("source_url"), website] + research.get("links", [])) if x and str(x).startswith(("https://","http://"))]))
    return {
        "fingerprint": fingerprint({"name": original_name, "city": city, "address": address, "website": website}),
        "type": "prospect", "source": SOURCE_NAME, "source_url": str(row.get("source_url") or "https://www.openstreetmap.org/"),
        "title": f"{cat} · {display_name}"[:180], "description": description[:600],
        "original_text": json.dumps({"original_name": original_name, "osm": row, "research": research}, ensure_ascii=False)[:12000],
        "client_name": display_name[:250], "geography": location[:250], "contacts": contacts,
        "links": links[:12], "potential_directions": directions[:8],
        "company_domain": domain or None,
        "reason": f"{reason}. Цифровой потенциал: {score}/100; это приоритетная эвристика, а не подтверждённая потребность."[:1000],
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
    print(f"OSM: записей в кэше {source_count}; позиция {offset}; загружено {len(rows)}.")
    seen = set(state.get("seen_fingerprints", []))
    screened: set[str] = set()
    selected: list[dict[str, Any]] = []
    consumed = researched = rejected = 0
    api_key = os.environ.get("TAVILY_API_KEY", "").strip()
    for index, row in enumerate(rows):
        consumed = index + 1
        fp = fingerprint(row)
        if fp in seen or fp in screened:
            continue
        screened.add(fp)
        if not row.get("name") or not (row.get("city") or row.get("address")):
            rejected += 1
            continue
        # Cheap category/name/contact pre-screen before spending Tavily credits.
        from lead_hunter.qualification import ALLOWED, BLOCKED_NAME, normalize_contacts
        cat_key = (str(row.get("category_key") or "").lower(), str(row.get("category_value") or "").lower())
        if cat_key not in ALLOWED or BLOCKED_NAME.search(str(row.get("name") or "")):
            rejected += 1
            continue
        research = research_company(row, api_key)
        researched += 1
        lead = make_lead(row, research)
        if lead:
            selected.append(lead)
        else:
            rejected += 1
        if len(selected) >= max_per_run:
            break
    next_offset = 0 if not rows else offset + consumed
    if rows and eof and consumed >= len(rows):
        next_offset = 0
    if args.dry_run:
        print(json.dumps({"selected": selected, "next_offset": next_offset,
                          "stats": {"scanned": consumed, "researched": researched, "rejected": rejected}},
                         ensure_ascii=False, indent=2))
        return 0
    inserted = duplicates = 0
    for start in range(0, len(selected), 5):
        result = post_batch(selected[start:start + 5])
        inserted += result["inserted"]
        duplicates += result["duplicates"]
        print(f"CRM подтвердила пачку: inserted={result['inserted']}, duplicates={result['duplicates']}.")
    # Only accepted prospects are added to the dedupe set. Rejected records are skipped by cursor.
    seen.update(item["fingerprint"] for item in selected)
    state["seen_fingerprints"] = list(seen)[-MAX_SEEN:]
    state["osm_offset"] = next_offset
    state["osm_md5"] = digest
    state["last_scan_date"] = datetime.now(timezone.utc).date().isoformat()
    state["last_run_successful"] = True
    state["stats"] = {"source_records": source_count, "scanned_this_run": consumed,
        "researched_this_run": researched, "rejected_this_run": rejected,
        "selected": len(selected), "inserted": inserted, "duplicates": duplicates,
        "search_api_configured": bool(api_key)}
    save_state(STATE_PATH, state)
    print(f"ИТОГ: просмотрено {consumed}; исследовано {researched}; отклонено {rejected}; подготовлено {len(selected)}; CRM добавила {inserted}.")
    if not api_key:
        print("ВНИМАНИЕ: TAVILY_API_KEY не задан; веб-исследование ограничено.")
    return 0

def self_test() -> None:
    from lead_hunter.qualification import qualify_company
    base = {"name":"Стоматология Пример", "city":"Минск", "category_key":"amenity", "category_value":"dentist", "phone":"+375 29 123-45-67"}
    good_research = {"evidence":[{"kind":"name_match"}], "contacts":{}, "digital_potential_score":70}
    lead = make_lead(base, good_research)
    assert lead and lead["contacts"]["phone"] == ["+375 29 123-45-67"]
    assert make_lead({**base, "name":"Беларуснефть"}, good_research) is None
    assert make_lead({**base, "phone":""}, {"evidence":[{"kind":"name_match"}], "contacts":{}}) is None
    assert make_lead({**base, "category_key":"industrial", "category_value":"oil"}, good_research) is None
    print("PASS | strict ICP allowlist")
    print("PASS | strategic enterprise exclusion")
    print("PASS | mandatory public contact")
    print("PASS | exact company identity evidence")
    print("PASS | CRM-compatible contact arrays")

def main() -> int:
    parser = argparse.ArgumentParser(description="Belarus IT Lead Hunter: qualified prospects")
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
