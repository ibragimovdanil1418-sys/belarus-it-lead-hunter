from __future__ import annotations
import json
import re
import urllib.parse
import urllib.request

UA = "BelarusITLeadHunter/3.0"

def translate_be_to_ru(value: str, timeout: int = 7) -> str:
    """Best-effort public translation. Original name must always be retained by caller."""
    source = re.sub(r"\s+", " ", str(value or "")).strip()
    if not source or len(source) > 180:
        return source
    # Avoid sending Latin-only brands or legal abbreviations to a machine translator.
    if not re.search(r"[іўЎІў]", source, re.I):
        return source
    query = urllib.parse.urlencode({"q": source, "langpair": "be|ru"})
    request = urllib.request.Request(
        "https://api.mymemory.translated.net/get?" + query,
        headers={"User-Agent": UA, "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read(120_000).decode("utf-8"))
        if payload.get("responseStatus") != 200:
            return source
        translated = re.sub(r"\s+", " ", str(payload.get("responseData", {}).get("translatedText") or "")).strip()
        if not translated or len(translated) > 180:
            return source
        # Reject obvious API/error payloads and empty/untranslated responses.
        if translated.casefold() == source.casefold() and re.search(r"[іўЎІў]", translated, re.I):
            return source
        return translated
    except Exception:
        return source
