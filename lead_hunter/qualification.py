from __future__ import annotations
import re
from typing import Any

# Narrow commercial ICP. Broad office/company/industrial tags are intentionally excluded.
ALLOWED = {
    ("shop", "clothes"), ("shop", "beauty"), ("shop", "florist"),
    ("shop", "bakery"), ("shop", "books"), ("shop", "electronics"),
    ("shop", "car_repair"), ("shop", "car"), ("shop", "hairdresser"),
    ("shop", "beauty_salon"), ("shop", "optician"), ("shop", "furniture"),
    ("shop", "hardware"), ("shop", "jewelry"), ("shop", "sports"),
    ("amenity", "restaurant"), ("amenity", "cafe"), ("amenity", "fast_food"),
    ("amenity", "dentist"), ("amenity", "clinic"), ("amenity", "doctors"),
    ("amenity", "language_school"), ("amenity", "fitness_centre"),
    ("amenity", "spa"), ("amenity", "veterinary"),
    ("office", "estate_agent"), ("office", "accountant"), ("office", "lawyer"),
    ("office", "advertising_agency"), ("office", "architect"), ("office", "consulting"),
    ("craft", "carpenter"), ("craft", "electrician"), ("craft", "plumber"),
    ("craft", "builder"), ("craft", "photographer"), ("craft", "shoemaker"),
    ("craft", "tailor"),
    ("tourism", "hotel"), ("tourism", "guest_house"), ("tourism", "hostel"),
    ("tourism", "motel"),
    ("leisure", "fitness_centre"), ("leisure", "sports_centre"),
    ("leisure", "sports_hall"),
}
BLOCKED_NAME = re.compile(
    r"(?i)(беларуснефть|белэнерго|белтрансгаз|белорусская железная дорога|"
    r"национальный аэропорт|республиканское унитарное|"
    r"\bРУП\b|\bРПУП\b|министерство|государственный комитет|"
    r"государственное учреждение|районный исполнительный комитет)"
)
PHONE_RE = re.compile(r"(?<!\w)(?:\+?\d[\d\s().-]{6,}\d)(?!\w)")
EMAIL_RE = re.compile(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b")

def normalize_contacts(row: dict[str, Any], research: dict[str, Any]) -> dict[str, list[str]]:
    found = research.get("contacts") or {}
    if not isinstance(found, dict):
        found = {}
    raw_phone = [row.get("phone"), found.get("phone"), found.get("phone_from_research")]
    raw_email = [row.get("email"), found.get("email"), found.get("email_from_research")]
    raw_tg = [row.get("telegram"), row.get("contact:telegram"), found.get("telegram")]
    def values(items, pattern):
        out = []
        for item in items:
            if not item:
                continue
            for part in re.split(r"[,;\n]", str(item)):
                value = part.strip()
                if value and pattern.search(value) and value not in out:
                    out.append(value)
        return out[:3]
    return {
        "phone": values(raw_phone, PHONE_RE),
        "email": values(raw_email, EMAIL_RE),
        "telegram": values(raw_tg, re.compile(r"(?i)(?:@?[A-Za-z0-9_]{5,32}|https?://t\.me/[A-Za-z0-9_]{5,32})")),
    }

def qualify_company(row: dict[str, Any], research: dict[str, Any]) -> tuple[bool, str, dict[str, list[str]]]:
    name = str(row.get("name") or "").strip()
    if not name:
        return False, "Нет названия", {}
    if BLOCKED_NAME.search(name):
        return False, "Крупная государственная или стратегическая организация исключена целевым профилем", {}
    category = (str(row.get("category_key") or "").lower(), str(row.get("category_value") or "").lower())
    if category not in ALLOWED:
        return False, "Категория не входит в целевой профиль IT-клиентов", {}
    if not (row.get("city") or row.get("address")):
        return False, "Не подтверждено местонахождение", {}
    contacts = normalize_contacts(row, research)
    if not any(contacts.values()):
        return False, "Не найден публичный проверяемый контакт", contacts
    evidence = research.get("evidence") or []
    exact_identity = any(isinstance(item, dict) and item.get("kind") == "name_match" for item in evidence)
    if not exact_identity:
        return False, "Не подтверждена связь найденных веб-страниц с компанией", contacts
    return True, "Целевая категория, контакт и совпадение названия подтверждены", contacts
