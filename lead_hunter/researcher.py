from __future__ import annotations
import http.client
import ipaddress
import json
import re
import socket
import ssl
import urllib.parse
from datetime import datetime, timezone
from typing import Any

UA = "BelarusITLeadHunter/2.0 (+https://github.com/ibragimovdanil1418-sys/belarus-it-lead-hunter)"
MAX_PAGE_BYTES = 350_000


def _public_http_url(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Разрешены только публичные HTTP(S)-адреса")
    host = parsed.hostname.rstrip(".")
    try:
        addresses = {ipaddress.ip_address(host)} if _is_ip(host) else {
            ipaddress.ip_address(item[4][0]) for item in socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
        }
    except (OSError, ValueError) as exc:
        raise ValueError("Не удалось безопасно разрешить домен") from exc
    if not addresses or any(not ip.is_global for ip in addresses):
        raise ValueError("URL указывает на непубличный IP-адрес")
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path or "/", parsed.query, ""))


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def _resolve_public_target(url: str) -> tuple[urllib.parse.SplitResult, str, int, str]:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Разрешены только публичные HTTP(S)-адреса")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    if port not in {80, 443} or (parsed.scheme == "https" and port != 443) or (parsed.scheme == "http" and port != 80):
        raise ValueError("Разрешены только стандартные HTTP/HTTPS-порты")
    host = parsed.hostname.rstrip(".")
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        addresses = list(dict.fromkeys(info[4][0] for info in infos))
        parsed_ips = [ipaddress.ip_address(item) for item in addresses]
    except (OSError, ValueError) as exc:
        raise ValueError("Не удалось безопасно разрешить домен") from exc
    if not parsed_ips or any(not ip.is_global for ip in parsed_ips):
        raise ValueError("URL указывает на непубличный IP-адрес")
    # Return the already-resolved public IP and connect directly to it below.
    # This prevents a second DNS lookup (DNS-rebinding window) by the HTTP client.
    return parsed, host, port, addresses[0]


def safe_fetch(url: str, max_redirects: int = 3) -> tuple[str, str, int]:
    current = url
    for _ in range(max_redirects + 1):
        parsed, host, port, pinned_ip = _resolve_public_target(current)
        target = urllib.parse.urlunsplit(("", "", parsed.path or "/", parsed.query, ""))
        headers = {"Host": parsed.netloc, "User-Agent": UA, "Accept": "text/html,application/xhtml+xml"}
        if parsed.scheme == "https":
            raw = socket.create_connection((pinned_ip, port), timeout=10)
            context = ssl.create_default_context()
            conn = http.client.HTTPSConnection(host, port, timeout=10, context=context)
            conn.sock = context.wrap_socket(raw, server_hostname=host)
        else:
            conn = http.client.HTTPConnection(host, port, timeout=10)
            conn.sock = socket.create_connection((pinned_ip, port), timeout=10)
        try:
            conn.request("GET", target, headers=headers)
            response = conn.getresponse()
            if response.status in {301, 302, 303, 307, 308} and response.getheader("Location"):
                current = urllib.parse.urljoin(current, response.getheader("Location"))
                continue
            if response.status >= 400:
                raise ValueError(f"Сайт вернул HTTP {response.status}")
            content_type = response.getheader("Content-Type", "").lower()
            if "html" not in content_type and "text/" not in content_type:
                raise ValueError("Сайт вернул не HTML-контент")
            body = response.read(MAX_PAGE_BYTES + 1)
            if len(body) > MAX_PAGE_BYTES:
                body = body[:MAX_PAGE_BYTES]
            return body.decode("utf-8", "replace"), current, int(response.status)
        finally:
            conn.close()
    raise ValueError("Слишком много перенаправлений")

def _text(html: str) -> str:
    html = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", html)
    html = re.sub(r"(?s)<[^>]+>", " ", html)
    return re.sub(r"\s+", " ", html).strip()


def _tavily_search(query: str, api_key: str) -> list[dict[str, Any]]:
    body = json.dumps({"api_key": api_key, "query": query, "search_depth": "basic", "max_results": 5,
                       "include_answer": False, "include_raw_content": False}).encode("utf-8")
    request = urllib.request.Request("https://api.tavily.com/search", data=body,
        headers={"Content-Type": "application/json", "User-Agent": UA}, method="POST")
    with urllib.request.urlopen(request, timeout=20) as response:
        payload = json.loads(response.read(1_000_000).decode("utf-8"))
    results = payload.get("results", [])
    return [x for x in results if isinstance(x, dict) and x.get("url")][:5]


def _analyse_text(page_text: str, url: str, name: str, evidence: list[dict[str, str]], signals: list[str], contacts: dict[str, str]) -> None:
    normalized_text = re.sub(r"\s+", " ", page_text).casefold()
    normalized_name = re.sub(r"\s+", " ", name).casefold()
    name_match = bool(normalized_name and normalized_name in normalized_text)
    if name_match:
        evidence.append({"url": url, "claim": "На странице найдено точное текстовое совпадение названия компании; принадлежность страницы компании требует проверки.", "kind": "name_match"})
    if re.search(r"(?i)онлайн.?запис|записат|book an appointment|appointment|записаться", page_text):
        signals.append("На проверенной странице найден текстовый признак онлайн-записи.")
        evidence.append({"url": url, "claim": "На странице присутствует текстовый признак онлайн-записи.", "kind": "booking"})
    if re.search(r"(?i)корзин|оформить заказ|купить|order online|checkout|доставка", page_text):
        signals.append("На проверенной странице найден текстовый признак заказа/покупки/доставки.")
        evidence.append({"url": url, "claim": "На странице присутствует текстовый признак онлайн-заказа, покупки или доставки.", "kind": "commerce"})
    crm_terms = [term for term in ("Битрикс24", "amoCRM", "Мегаплан", "RetailCRM", "1С-Битрикс", "CRM", "онлайн-касса", "автоматизация") if term.casefold() in normalized_text]
    if crm_terms and name_match:
        signals.append("На странице компании упоминаются инструменты CRM/автоматизации: " + ", ".join(crm_terms[:4]) + ".")
        evidence.append({"url": url, "claim": "На странице с совпадением названия найдены упоминания: " + ", ".join(crm_terms[:4]) + ".", "kind": "automation"})
    if name_match:
        emails = list(dict.fromkeys(re.findall(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", page_text, re.I)))[:2]
        phones = list(dict.fromkeys(re.findall(r"(?<!\w)\+?\d[\d ()-]{7,}\d(?!\w)", page_text)))[:2]
        if emails and "email_from_research" not in contacts: contacts["email_from_research"] = ", ".join(emails)
        if phones and "phone_from_research" not in contacts: contacts["phone_from_research"] = ", ".join(phones)


def research_company(company: dict[str, Any], api_key: str = "") -> dict[str, Any]:
    name = str(company.get("name") or "").strip()
    city = str(company.get("city") or "Беларусь").strip()
    evidence: list[dict[str, str]] = []
    signals: list[str] = []
    links: list[str] = []
    contacts: dict[str, str] = {}
    site = str(company.get("website") or "").strip()
    if site and "://" not in site:
        site = "https://" + site
    if site:
        try:
            html, final_url, status = safe_fetch(site)
            links.append(final_url)
            evidence.append({"url": final_url, "claim": f"Сайт, указанный в OpenStreetMap, отвечает HTTP {status}; принадлежность сайта компании отдельно не подтверждена.", "kind": "website"})
            _analyse_text(_text(html), final_url, name, evidence, signals, contacts)
        except Exception as exc:
            signals.append(f"Проверка сайта не завершена: {type(exc).__name__}.")
            evidence.append({"url": site, "claim": "Сайт не удалось надёжно проверить автоматическим запросом.", "kind": "check_error"})
    else:
        signals.append("В OpenStreetMap сайт не указан; отсутствие сайта не установлено.")

    search_status = "not_configured"
    if api_key:
        search_status = "completed"
        query = f'"{name}" {city} Беларусь официальный сайт контакты запись заказ CRM соцсети'
        try:
            results = _tavily_search(query, api_key)
            for index, result in enumerate(results[:5]):
                url = str(result.get("url") or "")
                title = str(result.get("title") or "Результат поиска")[:180]
                snippet = re.sub(r"\s+", " ", str(result.get("content") or "")).strip()[:600]
                if not url:
                    continue
                if url not in links: links.append(url)
                if snippet:
                    evidence.append({"url": url, "claim": f"Фрагмент поисковой выдачи: {title}. {snippet}", "kind": "search_result"})
                # Independently inspect up to three candidate pages. Search snippets
                # alone are never promoted to confirmed company facts.
                if index < 3:
                    try:
                        html, final_url, status = safe_fetch(url)
                        page_text = _text(html)
                        if final_url not in links: links.append(final_url)
                        evidence.append({"url": final_url, "claim": f"Кандидатная страница открывается (HTTP {status}); это само по себе не подтверждает её принадлежность компании.", "kind": "candidate_page"})
                        _analyse_text(page_text, final_url, name, evidence, signals, contacts)
                    except Exception:
                        pass
        except Exception as exc:
            search_status = "error"
            signals.append(f"Веб-поиск временно не выполнен: {type(exc).__name__}.")
    else:
        signals.append("Веб-поиск не настроен: отсутствует TAVILY_API_KEY; исследование ограничено данными OSM и проверкой известного сайта.")

    online = any(x["kind"] in {"booking", "commerce"} for x in evidence)
    score = 35
    if not site: score += 20
    if site and not any(x["kind"] == "website" for x in evidence): score += 10
    if online: score -= 15
    if contacts: score -= 5
    score = max(10, min(85, score))
    return {
        "researched_at": datetime.now(timezone.utc).isoformat(), "search_status": search_status,
        "digital_potential_score": score, "signals": list(dict.fromkeys(signals)),
        "evidence": evidence[:16], "links": list(dict.fromkeys(links))[:12], "contacts": contacts,
        "online_order_or_booking": "detected" if online else "not_confirmed",
    }
