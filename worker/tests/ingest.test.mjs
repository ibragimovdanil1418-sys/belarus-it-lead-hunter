import worker from "../src/index.js";
import { createHmac } from "node:crypto";

const botToken = "987654:test-crm-token";
const sentMessages = [];
const fingerprints = new Set();
const outbox = [];

const fakeDB = {
  prepare(sql) {
    const statement = {
      sql,
      args: [],
      bind(...args) { this.args = args; return this; },
      async first() {
        if (this.sql.includes("SELECT value FROM settings WHERE key='bot_username'")) return { value: "crm_testbot" };
        return null;
      },
      async all() {
        if (this.sql.includes("SELECT id,body FROM notification_outbox")) return { results: outbox.map(x => ({ ...x })) };
        return { results: [] };
      },
      async run() {
        if (this.sql.includes("INSERT OR IGNORE INTO leads")) {
          const fingerprint = this.args[1];
          if (fingerprints.has(fingerprint)) return { meta: { changes: 0 } };
          fingerprints.add(fingerprint);
          return { meta: { changes: 1 } };
        }
        if (this.sql.includes("INSERT INTO notification_outbox")) {
          outbox.push({ id: this.args[0], body: this.args[1] });
          return { meta: { changes: 1 } };
        }
        if (this.sql.includes("UPDATE notification_outbox")) {
          const index = outbox.findIndex(x => x.id === this.args[1]);
          if (index >= 0) outbox.splice(index, 1);
          return { meta: { changes: 1 } };
        }
        return { meta: { changes: 1 } };
      }
    };
    return statement;
  }
};

const originalFetch = globalThis.fetch;
globalThis.fetch = async (url, options = {}) => {
  if (String(url).startsWith("https://api.telegram.org/")) {
    const payload = JSON.parse(options.body || "{}");
    if (String(url).endsWith("/sendMessage")) sentMessages.push(payload);
    return new Response(JSON.stringify({ ok: true, result: { message_id: sentMessages.length + 1, username: "crm_testbot" } }), { status: 200, headers: { "content-type": "application/json" } });
  }
  throw new Error(`Unexpected network access in test: ${url}`);
};

try {
  const env = { DB: fakeDB, TELEGRAM_BOT_TOKEN: botToken, TELEGRAM_CHAT_ID: "-1005739282531" };
  async function send(lead) {
    const body = JSON.stringify({ leads: [lead] });
    const signature = createHmac("sha256", botToken).update(body).digest("hex");
    const request = new Request("https://crm.example.workers.dev/api/internal/ingest", {
      method: "POST",
      headers: { "content-type": "application/json", "X-CRM-Signature": signature },
      body
    });
    const response = await worker.fetch(request, env, { waitUntil() {} });
    return { status: response.status, data: await response.json() };
  }

  const hot = {
    fingerprint: "hot:test:001", type: "hot", source: "Тестовый источник",
    source_url: "https://t.me/test/1", title: "Тестовая разработка Telegram-бота",
    description: "Нужна разработка Telegram-бота в Минске.", geography: "Минск, Беларусь"
  };
  const first = await send(hot);
  if (first.status !== 200 || first.data.inserted !== 1 || first.data.notifications_sent !== 1) throw new Error(`hot ingest failed: ${JSON.stringify(first)}`);
  if (!sentMessages[0]?.text?.includes("+1 горячая заявка") || !sentMessages[0].text.includes("Открыть карточку в CRM")) throw new Error("hot notification message is incomplete");
  if (!sentMessages[0].text.includes("t.me/crm_testbot?start=lead_")) throw new Error("CRM deep link is missing");

  const duplicate = await send(hot);
  if (duplicate.status !== 200 || duplicate.data.inserted !== 0 || duplicate.data.duplicates !== 1 || sentMessages.length !== 1) throw new Error("duplicate was not suppressed");

  const prospect = { ...hot, fingerprint: "prospect:test:002", type: "prospect", title: "Тестовая компания" };
  const second = await send(prospect);
  if (second.status !== 200 || second.data.inserted !== 1 || !sentMessages[1]?.text?.includes("+1 потенциальная фирма")) throw new Error("prospect notification failed");

  console.log("PASS | CRM ingest stores a hot lead and immediately notifies the Telegram group");
  console.log("PASS | Telegram notification includes the Mini App deep link");
  console.log("PASS | duplicate lead is not stored or announced twice");
  console.log("PASS | prospect notification uses the correct category label");
} finally {
  globalThis.fetch = originalFetch;
}
