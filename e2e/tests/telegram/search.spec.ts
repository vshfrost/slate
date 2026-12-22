import { expect, test } from "@playwright/test";

import {
  API_URL, bearer, CHAT_TOKEN, prowlarr, runningServices, telegram, catalog, uniqueMarker, USER_ID,
} from "../../support/stack";

test.beforeEach(async () => {
  await telegram.reset();
});

test("стек із каналом telegram: чат читає процес slate, notificator і його входу нема", async () => {
  const services = runningServices();
  expect(services).toContain("telegram");
  expect(services).not.toContain("notificator");

  const inbound = await fetch(`${API_URL}/chat/inbound`, { method: "POST", headers: bearer(CHAT_TOKEN), body: "{}" });
  expect(inbound.status).toBe(404);
});

test("/find → «Що шукати?» → відповідь → результат новим повідомленням з кнопками", async () => {
  const query = uniqueMarker("дюна");
  await catalog.title({ query, id: 693134, title: query, poster_path: "/dune.jpg", runtime: 166 });
  await prowlarr.releases(query, [{
    title: "Дюна 2024 2160p WEB-DL HDR Ukr", indexer: "Toloka", size: 20 * 1024 ** 3, seeders: 120, leechers: 3,
    categories: [{ id: 2000 }], magnetUrl: `magnet:?xt=urn:btih:${"a".repeat(40)}`,
  }]);

  await telegram.say(USER_ID, "/find");
  const question = async () => (await telegram.calls()).find((c) => c.body["reply_markup"]?.force_reply);
  await expect.poll(question).toBeTruthy();
  await telegram.say(USER_ID, query, undefined, (await question())!.message_id);

  await expect.poll(async () => (await telegram.texts()).join()).toContain(`Зрозумів, шукаю ${query}`);
  await expect.poll(async () => (await telegram.calls()).find((c) => c.method === "sendPhoto"), { timeout: 20_000 }).toBeTruthy();
  const calls = await telegram.calls();
  const acknowledged = calls.findIndex((c) => String(c.body["text"]).includes(`Зрозумів, шукаю ${query}`));
  const result = calls.findIndex((c) => c.method === "sendPhoto");
  expect(result).toBeGreaterThan(acknowledged);
  expect(String(calls[result]!.body["caption"])).toContain("Українською");
  const labels = calls[result]!.body["reply_markup"].inline_keyboard.flat().map((b: { text: string }) => b.text);
  expect(labels).toEqual(["1", "⏳ Чекати"]);
  // Підтвердження лишається як було: результат його не переписує.
  const edits = calls.filter((c) => c.method.startsWith("editMessage") && c.message_id === calls[acknowledged]!.message_id);
  expect(edits).toEqual([]);
});
