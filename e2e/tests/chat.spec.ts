import { createHash } from "node:crypto";

import { expect, test } from "@playwright/test";

import {
  API_URL, bearer, newUserId, prowlarr, runningServices, strmFiles, telegram, catalog, torrserver, uniqueMarker,
  USER_ID, type TelegramCall,
} from "../support/stack";
import { searchFor } from "../support/chat";

test.beforeEach(async () => {
  await telegram.reset();
});

const text = (body: Record<string, any>) => String(body["caption"] ?? body["text"] ?? "");
const calls = async (method: RegExp, fragment: string) =>
  (await telegram.calls()).filter((call) => method.test(call.method) && text(call.body).includes(fragment));
const wait = { timeout: 30_000 };
/** Останнє повідомлення з `fragment`, що годиться: чуже чи без потрібної кнопки пропускається. */
const shown = async (method: RegExp, fragment: string, fits: (call: TelegramCall) => boolean = () => true) => {
  const found = async () => (await calls(method, fragment)).filter(fits);
  await expect.poll(async () => (await found()).length, wait).toBeGreaterThan(0);
  return (await found()).at(-1)!;
};

/** Одна роздача в Prowlarr і назва в каталозі; повертає назву, за якою її шукати. */
async function work(hash: string) {
  const query = uniqueMarker("film").replaceAll("-", "");
  const release = `${query} 2021 1080p WEB-DL Ukr`;
  await catalog.title({
    query, id: Number.parseInt(hash.slice(0, 7), 16), title: query, runtime: 100,
    names: { "uk-UA": `Фільм ${query}`, "en-US": query }, release_date: "2021-09-15",
  });
  await prowlarr.releases(query, [{
    title: release, indexer: "Toloka", size: 1024 ** 3, seeders: 120, leechers: 3, categories: [{ id: 2000 }],
    magnetUrl: `magnet:?xt=urn:btih:${hash}`, infoHash: hash,
  }]);
  return { query, release };
}

const newHash = () => createHash("sha1").update(uniqueMarker("telegram")).digest("hex");

test("чат читає процес telegram, входу /chat/inbound нема", async () => {
  expect(runningServices()).toContain("telegram");

  const inbound = await fetch(`${API_URL}/chat/inbound`, { method: "POST", headers: bearer("e2e-any-token"), body: "{}" });
  expect(inbound.status).toBe(404);
});

test("натискання кнопки доходить до сценарію: номер ▶️ одразу стрімить", async () => {
  const hash = newHash();
  const { query, release } = await work(hash);

  const own = (call: TelegramCall) => text(call.body).includes(query);
  await searchFor(USER_ID, query);
  await telegram.pressWith(USER_ID, await shown(/^send/, "Українською", own), "▶️");

  await shown(/^editMessage/, "▶️ додано, за хвилину буде в Jellyfin", own);
  expect(Object.keys(strmFiles())).toContain(`movies/${query} (2021)/${query} (2021).strm`);
  expect((await torrserver.requests()).find((r) => r.hash === hash && r.action === "add" && r.save)).toBeTruthy();
  // Обидва натискання (тайтл у списку й номер ▶️) підтверджені Telegram без «Кнопка застаріла».
  const answers = (await telegram.calls()).filter((c) => c.method === "answerCallbackQuery");
  expect(answers).toHaveLength(2);
  expect(answers.map((c) => c.body["text"])).toEqual([undefined, undefined]);
});

test("перше повідомлення нової людини реєструє її, результат тегає автора", async () => {
  const userId = newUserId();
  const { query } = await work(newHash());

  await searchFor(userId, query, "Олена");

  await shown(/^send/, "Вітаю, Олена!");
  const result = await shown(/^send/, "Українською", (call) => text(call.body).includes(query));
  expect(text(result.body).startsWith(`<a href="tg://user?id=${userId}">Олена</a>\n`)).toBe(true);
});
