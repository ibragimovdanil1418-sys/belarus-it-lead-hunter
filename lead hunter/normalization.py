from __future__ import annotations
import hashlib
import re
import unicodedata
from urllib.parse import urlsplit


def clean(value: object) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def key_text(value: object) -> str:
    value = unicodedata.normalize("NFKC", clean(value)).casefold()
    return re.sub(r"[^\w]+", " ", value, flags=re.UNICODE).strip()


def normalise_domain(value: object) -> str:
    raw = clean(value)
    if not raw:
        return ""
    if "://" not in raw:
        raw = "https://" + raw
    try:
        host = (urlsplit(raw).hostname or "").lower().rstrip(".")
        return host.removeprefix("www.")
    except ValueError:
        return ""


def fingerprint(company: dict) -> str:
    domain = normalise_domain(company.get("website") or company.get("domain"))
    if domain:
        identity = "domain|" + domain
    else:
        identity = "|".join((
            "name", key_text(company.get("name")),
            key_text(company.get("city") or company.get("locality")),
            key_text(company.get("address")),
        ))
    return "by-company:" + hashlib.sha256(identity.encode("utf-8")).hexdigest()
