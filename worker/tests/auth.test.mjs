import { verifyTelegramInitData } from "../src/index.js";
import { createHmac } from "node:crypto";

const botToken = "123456:test-token";
const telegramUser = JSON.stringify({ id: 123456789, first_name: "Test", username: "tester" });
const params = new URLSearchParams({
  query_id: "AAE-test-query",
  user: telegramUser,
  auth_date: String(Math.floor(Date.now() / 1000)),
  signature: "third-party-signature-field"
});
const dataCheckString = [...params.entries()]
  .sort(([a], [b]) => a.localeCompare(b))
  .map(([key, value]) => `${key}=${value}`)
  .join("\n");
const secretKey = createHmac("sha256", botToken).update("WebAppData").digest();
const hash = createHmac("sha256", secretKey).update(dataCheckString).digest("hex");
const validInitData = new URLSearchParams(params);
validInitData.set("hash", hash);

const verified = await verifyTelegramInitData(validInitData.toString(), botToken);
if (verified.id !== 123456789) throw new Error("Valid Telegram initData was not accepted");

const tampered = new URLSearchParams(validInitData);
tampered.set("user", JSON.stringify({ id: 1, first_name: "Impostor" }));
let tamperedRejected = false;
try {
  await verifyTelegramInitData(tampered.toString(), botToken);
} catch {
  tamperedRejected = true;
}
if (!tamperedRejected) throw new Error("Tampered Telegram initData was accepted");

console.log("PASS | Telegram initData: valid signature accepted; tampered payload rejected");
