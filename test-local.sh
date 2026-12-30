#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python -m py_compile bot.py company_scanner.py lead_hunter/*.py
python bot.py --self-test
python company_scanner.py --self-test
python -m unittest discover -s tests -v
node --check worker/src/index.js
node --check public/app.js
node worker/tests/auth.test.mjs
node worker/tests/ingest.test.mjs
python - <<'PY'
import sqlite3, tomllib
from pathlib import Path
config = tomllib.loads(Path('worker/wrangler.toml').read_text(encoding='utf-8'))
assert config['triggers']['crons'] == ['0 * * * *']
connection = sqlite3.connect(':memory:')
connection.executescript(Path('worker/migrations/0001_init.sql').read_text(encoding='utf-8'))
tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
required = {'users','leads','lead_assignments','comments','notes','tasks','activity_log','ai_messages','notification_outbox','settings','communications','ai_usage'}
assert required <= tables, required - tables
assert 'last_reminder_sent_at' in {row[1] for row in connection.execute('PRAGMA table_info(tasks)')}
print('PASS | Wrangler config, 12 D1 tables and reminder schema')
PY
