import { createHmac } from "node:crypto";
import { verifyTelegramInitData } from "../src/index.js";

const botToken = "123456789:TEST_TOKEN_FOR_LOCAL_TEST";
const user = { id: 123456789, first_name: "Test" };
const authDate = Math.floor(Date.now() / 1000);

const params = new URLSearchParams({
  auth_date: String(authDate),
  query_id: "AAHdF6IQAAAAAN0XohDhrOrc",
  user: JSON.stringify(user)
});

const dataCheckString = [...params.entries()]
  .sort(([a], [b]) => a.localeCompare(b))
  .map(([key, value]) => `${key}=${value}`)
  .join("\n");

const secretKey = createHmac("sha256", "WebAppData")
  .update(botToken)
  .digest();

const hash = createHmac("sha256", secretKey)
  .update(dataCheckString)
  .digest("hex");

params.set("hash", hash);

const valid = await verifyTelegramInitData(params.toString(), botToken);

if (String(valid.id) !== String(user.id)) {
  throw new Error("Valid Telegram signature returned wrong user");
}

const tampered = new URLSearchParams(params);
tampered.set("user", JSON.stringify({ id: 999, first_name: "Hacker" }));

let rejected = false;

try {
  await verifyTelegramInitData(tampered.toString(), botToken);
} catch {
  rejected = true;
}

if (!rejected) {
  throw new Error("Tampered Telegram signature was accepted");
}

console.log("PASS | Valid signature accepted; tampered payload rejected");
