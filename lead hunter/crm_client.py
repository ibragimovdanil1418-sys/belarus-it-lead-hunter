from __future__ import annotations
import hashlib
import hmac
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

UA = "BelarusITLeadHunter/2.0 (+https://github.com/ibragimovdanil1418-sys/belarus-it-lead-hunter)"


def endpoint() -> str:
    value = os.environ.get("CRM_API_URL", "").strip().rstrip("/")
    if not value:
        file = Path("crm_endpoint.txt")
        if file.exists(): value = file.read_text(encoding="utf-8").strip().rstrip("/")
    parsed = urllib.parse.urlsplit(value)
    if parsed.scheme != "https" or not parsed.netloc:
        raise RuntimeError("CRM endpoint должен быть корректным HTTPS URL")
    return value


def post_batch(leads: list[dict[str, Any]]) -> dict[str, int]:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("Не задан GitHub Secret TELEGRAM_BOT_TOKEN для HMAC-подписи CRM")
    if not 1 <= len(leads) <= 5:
        raise ValueError("CRM принимает от 1 до 5 карточек за запрос")
    body = json.dumps({"leads": leads}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    signature = hmac.new(token.encode("utf-8"), body, hashlib.sha256).hexdigest()
    request = urllib.request.Request(endpoint() + "/api/internal/ingest", data=body,
        headers={"Content-Type": "application/json", "X-CRM-Signature": signature, "User-Agent": UA}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            payload = json.loads(response.read(1_000_000).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"CRM вернула HTTP {exc.code}: {exc.read(1200).decode('utf-8','replace')}") from exc
    if not isinstance(payload, dict) or payload.get("error"):
        raise RuntimeError(f"CRM вернула некорректный ответ: {payload!r}")
    inserted, duplicates = int(payload.get("inserted", -1)), int(payload.get("duplicates", -1))
    if inserted < 0 or duplicates < 0 or inserted + duplicates != len(leads):
        raise RuntimeError(f"CRM не подтвердила приём всей пачки: {payload!r}")
    return {"inserted": inserted, "duplicates": duplicates}
