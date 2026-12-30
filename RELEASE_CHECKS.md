# Release 2.0 — verification record

Local checks performed while preparing this package:

- Python syntax compilation: passed (Python 3.13.5).
- Scanner self-test: passed.
- Unit tests: 7 passed.
- GitHub Actions workflow YAML parsing: passed.
- CRM request HMAC generation and strict inserted/duplicate acknowledgement: covered by a mocked unit test.
- CRM Worker ingestion contract: checked against the repository's current `worker/src/index.js`; payload fields and `type=prospect` match the existing endpoint.
- Existing CRM Worker, Telegram bot, Mini App and D1 files are not changed by this package.

Checks not performed in this environment:

- The runtime container had no outbound package-network access, so `osmium` could not be installed here. The real Geofabrik PBF parser could not be executed against a live Belarus extract.
- No live PBF download, Tavily request, authenticated CRM ingest, Telegram notification or production GitHub Actions run was performed. These require the repository's GitHub runner and user-owned secrets.
- The existing Node.js Worker tests are added to the release workflow, but were not executable locally because the repository's Worker files are not mounted in this package workspace.

Do not treat this local test record as a production end-to-end certification. The workflow runs the additional integration tests and live pipeline on the user's GitHub runner after the package is installed and the required secrets are present.
