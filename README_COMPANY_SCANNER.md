# Belarus IT Lead Hunter — release 2.0

This release replaces the broken `companies.directory` scanner with a separate discovery and research pipeline. It does not change the Telegram bot, CRM Worker, Mini App, D1 schema, authentication, or the existing `/api/internal/ingest` contract.

## Pipeline

1. Download the current Belarus extract from Geofabrik (`belarus-latest.osm.pbf`).
2. Verify the file against Geofabrik's published MD5 checksum.
3. Parse business-oriented OpenStreetMap objects (nodes and ways) with `pyosmium`; exclude generic buildings, roads and residential objects.
4. Normalize companies and deduplicate by website domain, otherwise by normalized name + city + address. The fingerprint does not include the OSM object ID, so a second OSM object/source for the same company does not automatically create a second CRM card.
5. Research each selected company with Tavily Search and, when an OSM website is known, perform a bounded HTTPS/HTTP homepage check. Evidence is stored with source URLs. Search results are evidence leads, not proof of ownership; confirm the official identity before contacting.
6. Send `type=prospect` cards to the existing CRM in batches of no more than five, using the existing HMAC-SHA256 contract.
7. Advance the OSM cursor only after every CRM batch has been accepted. If a later batch fails after an earlier one was accepted, the next run safely retries; CRM fingerprint deduplication handles already accepted cards.

## Required one-time GitHub Secrets

The scheduled workflow intentionally fails fast if either secret is missing:

- `TELEGRAM_BOT_TOKEN` — existing secret, used only to sign the CRM request. The scanner does not send Telegram messages itself.
- `TAVILY_API_KEY` — Tavily Search API key used to discover company websites, public profiles, contact pages and online-order/booking evidence. Add it under **Repository → Settings → Secrets and variables → Actions → New repository secret**. Never put the key in source code or `company_state.json`.

Without `TAVILY_API_KEY`, the local scanner can still inspect known OSM websites, but it cannot perform a genuine web search for companies without a known URL. The production workflow therefore requires this key rather than silently pretending research is complete.

## Workflow and runtime

- Workflow: `.github/workflows/company-scan.yml`
- Schedule: daily at 05:02 Minsk time (UTC+3).
- Maximum CRM additions per run: 10 (change `COMPANY_SCAN_MAX_PER_RUN` in the workflow if needed; the code caps it at 30).
- Maximum source records examined per run: 2,500.
- PBF and parsed JSONL cache live in `.cache/` on the GitHub runner and are not committed to the repository.
- The cache key uses the current Geofabrik MD5. A changed PBF causes a new cache and resets the OSM cursor while retaining CRM fingerprints.
- `company_state.json` is committed after a successful run so the scan resumes after runner shutdown.

## Evidence and scoring

The 0–100 digital-potential score is a prioritization heuristic, not a verified statement that a company needs a developer. The CRM description separates observed signals from unverified assumptions. A missing website tag is not described as proof that no website exists. An unconfirmed online booking/order feature is not described as absent. Mobile apps are not declared absent unless separately verified.

Tavily result snippets and URLs are recorded as search evidence. They can be stale, refer to a similarly named business, or be third-party directory pages. They must be checked before outreach. The scanner does not fabricate contact details or claim a prospect requested IT services.

## 2GIS and Yandex Maps

This release does not scrape 2GIS or Yandex Maps. Their terms restrict automated extraction and commercial reuse. Do not copy their directory/map data into the CRM unless you have the required written authorization or a separate lawful data source/license. An operator manually viewing a map does not by itself grant a right to bulk-copy or commercially reuse its data.

## OpenStreetMap licensing

OpenStreetMap data is made available under the Open Database License (ODbL). Keep the attribution in CRM/source descriptions and preserve the ODbL notice when redistributing derived databases. Geofabrik's PBF is a data extract, not a license waiver. Review the current OSM/Geofabrik attribution and ODbL requirements before external redistribution or combining the database with other datasets.

Attribution: © OpenStreetMap contributors, ODbL 1.0. Data extract: Geofabrik, Belarus.

## Local verification

Python 3.11+ is required. Install dependencies and run:

```bash
python -m pip install -r requirements.txt
python company_scanner.py --self-test
python -m unittest discover -s tests -v
```

To run the full scan locally, download the Geofabrik PBF and run:

```bash
TELEGRAM_BOT_TOKEN="..." TAVILY_API_KEY="..." \
python company_scanner.py --pbf .cache/belarus-latest.osm.pbf --osm-cache .cache/belarus-companies.jsonl
```

Use `--dry-run` to inspect the prepared CRM payload without sending it. Do not paste secrets into chat or commit them.

## Operational notes

- The old `companies.directory` API returned HTTP 404. This release removes it from the active discovery path.
- The CRM endpoint must remain HTTPS and the existing HMAC secret must match the Worker configuration.
- CRM batch responses are accepted only if `inserted + duplicates` equals the number of submitted records.
- State is written atomically. Source/parse/research/CRM errors fail the run and do not advance the saved cursor.
- The scanner never writes the PBF into Git history.
- OSM tags are community-maintained and incomplete. The source does not guarantee every business is represented or every listing is current.
