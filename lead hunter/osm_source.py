from __future__ import annotations
import json
from pathlib import Path
from typing import Any

# Only business-oriented OSM feature classes are admitted. Generic residential,
# road, natural and administrative objects are intentionally excluded.
BUSINESS_KEY_ORDER = (
    "shop", "office", "craft", "amenity", "healthcare", "tourism",
    "leisure", "industrial", "club", "landuse",
)
BUSINESS_KEYS = set(BUSINESS_KEY_ORDER)
EXCLUDED = {"bench", "waste_basket", "vending_machine", "parking", "bicycle_parking", "atm"}


def is_business(tags: dict[str, str]) -> bool:
    if not tags.get("name"):
        return False
    for key in BUSINESS_KEYS:
        value = tags.get(key, "").strip().lower()
        if value and value not in EXCLUDED:
            return True
    return False


def make_record(tags: dict[str, str], osm_type: str, osm_id: int, lat: float | None = None, lon: float | None = None) -> dict[str, Any] | None:
    if not is_business(tags):
        return None
    city = tags.get("addr:city") or tags.get("addr:place") or tags.get("is_in:city") or ""
    street = tags.get("addr:street", "")
    house = tags.get("addr:housenumber", "")
    address = " ".join(x for x in (street, house) if x).strip()
    category_key = next((k for k in BUSINESS_KEY_ORDER if tags.get(k, "").strip() and tags.get(k, "").lower() not in EXCLUDED), "business")
    return {
        "name": tags["name"].strip(), "city": city.strip(), "region": tags.get("addr:state", "").strip(),
        "address": address, "postcode": tags.get("addr:postcode", "").strip(),
        "category_key": category_key, "category_value": tags.get(category_key, "").strip(),
        "website": tags.get("contact:website") or tags.get("website") or "",
        "phone": tags.get("contact:phone") or tags.get("phone") or "",
        "email": tags.get("contact:email") or tags.get("email") or "",
        "facebook": tags.get("contact:facebook") or tags.get("facebook") or "",
        "instagram": tags.get("contact:instagram") or tags.get("instagram") or "",
        "opening_hours": tags.get("opening_hours", ""),
        "osm_type": osm_type, "osm_id": int(osm_id), "lat": lat, "lon": lon,
        "source_url": f"https://www.openstreetmap.org/{osm_type}/{osm_id}",
    }


def build_jsonl(pbf_path: Path, output_path: Path) -> int:
    try:
        import osmium
    except ImportError as exc:
        raise RuntimeError("Не установлен пакет osmium. Установите requirements.txt") from exc

    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = output_path.with_suffix(output_path.suffix + ".tmp")
    count = 0

    class Handler(osmium.SimpleHandler):
        def __init__(self):
            super().__init__()
            self.file = tmp.open("w", encoding="utf-8")

        def write(self, record):
            nonlocal count
            if record:
                self.file.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
                count += 1

        def node(self, obj):
            tags = dict(obj.tags)
            if is_business(tags):
                self.write(make_record(tags, "node", obj.id, obj.location.lat, obj.location.lon))

        def way(self, obj):
            tags = dict(obj.tags)
            if is_business(tags):
                self.write(make_record(tags, "way", obj.id))

        def relation(self, obj):
            # Relations are omitted to avoid duplicate multipolygon/business records.
            return

    handler = Handler()
    try:
        handler.apply_file(str(pbf_path), locations=False)
    finally:
        handler.file.close()
    tmp.replace(output_path)
    return count


def read_window(jsonl_path: Path, offset: int, max_records: int) -> tuple[list[dict[str, Any]], int, bool]:
    records: list[dict[str, Any]] = []
    current = 0
    next_offset = offset
    eof = True
    with jsonl_path.open("r", encoding="utf-8") as source:
        for line in source:
            if current < offset:
                current += 1
                continue
            if len(records) >= max_records:
                eof = False
                break
            current += 1
            next_offset = current
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(row, dict):
                records.append(row)
    return records, next_offset, eof
