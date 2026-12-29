PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
  telegram_id TEXT PRIMARY KEY,
  username TEXT,
  first_name TEXT,
  last_name TEXT,
  role TEXT NOT NULL DEFAULT 'manager' CHECK(role IN ('owner','admin','manager','technical','viewer')),
  role_source TEXT NOT NULL DEFAULT 'telegram' CHECK(role_source IN ('telegram','manual')),
  active INTEGER NOT NULL DEFAULT 1,
  last_chat_check_at TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS leads (
  id TEXT PRIMARY KEY,
  fingerprint TEXT NOT NULL UNIQUE,
  type TEXT NOT NULL CHECK(type IN ('hot','prospect','review')),
  source TEXT NOT NULL,
  source_url TEXT,
  title TEXT NOT NULL,
  description TEXT,
  original_text TEXT,
  client_name TEXT,
  geography TEXT,
  budget TEXT,
  deadline TEXT,
  technologies_json TEXT NOT NULL DEFAULT '[]',
  contacts_json TEXT NOT NULL DEFAULT '{}',
  links_json TEXT NOT NULL DEFAULT '[]',
  potential_directions_json TEXT NOT NULL DEFAULT '[]',
  unp TEXT,
  company_domain TEXT,
  reason TEXT,
  pipeline_status TEXT NOT NULL DEFAULT 'new' CHECK(pipeline_status IN ('new','assigned','contacted','negotiation','proposal_sent','deal','won','rejected','archived')),
  expired INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  source_published_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_leads_type_created ON leads(type, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_leads_status_created ON leads(pipeline_status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_leads_source ON leads(source);
CREATE INDEX IF NOT EXISTS idx_leads_domain ON leads(company_domain);

CREATE TABLE IF NOT EXISTS lead_assignments (
  lead_id TEXT NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
  telegram_id TEXT NOT NULL REFERENCES users(telegram_id) ON DELETE CASCADE,
  responsibility TEXT NOT NULL DEFAULT 'Менеджер',
  assigned_by TEXT NOT NULL,
  assigned_at TEXT NOT NULL,
  PRIMARY KEY (lead_id, telegram_id)
);
CREATE INDEX IF NOT EXISTS idx_assignments_user ON lead_assignments(telegram_id, assigned_at DESC);

CREATE TABLE IF NOT EXISTS comments (
  id TEXT PRIMARY KEY,
  lead_id TEXT NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
  telegram_id TEXT NOT NULL REFERENCES users(telegram_id),
  body TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_comments_lead ON comments(lead_id, created_at);

CREATE TABLE IF NOT EXISTS notes (
  id TEXT PRIMARY KEY,
  lead_id TEXT NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
  telegram_id TEXT NOT NULL REFERENCES users(telegram_id),
  body TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_notes_lead ON notes(lead_id, created_at DESC);

CREATE TABLE IF NOT EXISTS tasks (
  id TEXT PRIMARY KEY,
  lead_id TEXT NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
  title TEXT NOT NULL,
  description TEXT,
  assigned_to TEXT REFERENCES users(telegram_id),
  due_at TEXT,
  status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','done','cancelled')),
  created_by TEXT NOT NULL REFERENCES users(telegram_id),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  last_reminder_sent_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_tasks_due ON tasks(status, due_at);
CREATE INDEX IF NOT EXISTS idx_tasks_lead ON tasks(lead_id, created_at DESC);

CREATE TABLE IF NOT EXISTS activity_log (
  id TEXT PRIMARY KEY,
  lead_id TEXT NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
  telegram_id TEXT,
  event_type TEXT NOT NULL,
  details_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_activity_lead ON activity_log(lead_id, created_at DESC);

CREATE TABLE IF NOT EXISTS ai_messages (
  id TEXT PRIMARY KEY,
  lead_id TEXT NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
  telegram_id TEXT NOT NULL REFERENCES users(telegram_id),
  role TEXT NOT NULL CHECK(role IN ('user','assistant')),
  body TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ai_lead ON ai_messages(lead_id, created_at);

CREATE TABLE IF NOT EXISTS notification_outbox (
  id TEXT PRIMARY KEY,
  body TEXT NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  sent_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_outbox_pending ON notification_outbox(sent_at, created_at);

CREATE TABLE IF NOT EXISTS settings (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS communications (
  id TEXT PRIMARY KEY,
  lead_id TEXT NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
  telegram_id TEXT NOT NULL REFERENCES users(telegram_id),
  channel TEXT NOT NULL CHECK(channel IN ('telegram','email','phone','meeting','other')),
  direction TEXT NOT NULL CHECK(direction IN ('outbound','inbound')),
  body TEXT NOT NULL,
  contacted_at TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_communications_lead ON communications(lead_id, contacted_at DESC);

CREATE TABLE IF NOT EXISTS ai_usage (
  usage_date TEXT PRIMARY KEY,
  call_count INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL
);
