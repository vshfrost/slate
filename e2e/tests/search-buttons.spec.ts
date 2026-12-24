import { createHash } from "node:crypto";

import { expect, test } from "@playwright/test";

import {
  newTmdbId, prowlarr, qbittorrent, strmFiles, telegram, catalog, torrserver, uniqueMarker, USER_ID, type TelegramCall,
} from "../support/stack";

test.beforeEach(async () => {
  await telegram.reset();
  await qbittorrent.reset();
});

const wait = { timeout: 30_000 };
const STREAM_BASE = "http://tv-lan.e2e.test:8090"; // SLATE_STREAM_BASE_URL з infra/e2e.env

const text = (call: TelegramCall) => String(call.body["caption"] ?? call.body["text"] ?? "");
/** Текст повідомлення без шапки (тег автора, заголовок, «slate · info»). */
const content = (call: TelegramCall) => text(call).split("slate · info\n\n")[1];
const labels = (call: TelegramCall): string[] =>
  (call.body["reply_markup"]?.inline_keyboard ?? []).flat().map((button: { text: string }) => button.text);
/** Виклики з `fragment` і `own`: стек спільний, тож чужі повідомлення пропускаємо. */
const calls = async (method: RegExp, fragment: string, own: string) =>
  (await telegram.calls()).filter(
    (call) => method.test(call.method) && text(call).includes(fragment) && text(call).includes(own),
  );
/** `count`-й такий виклик: чекає, поки він надійде. */
async function shown(method: RegExp, fragment: string, own: string, count = 1): Promise<TelegramCall> {
  await expect.poll(async () => (await calls(method, fragment, own)).length, wait).toBe(count);
  return (await calls(method, fragment, own)).at(-1)!;
}
/** `count`-та правка повідомлення `message`. */
async function edit(message: TelegramCall, count: number): Promise<TelegramCall> {
  const edits = async () =>
    (await telegram.calls()).filter((c) => c.method.startsWith("editMessage") && c.message_id === message.message_id);
  await expect.poll(async () => (await edits()).length, wait).toBe(count);
  return (await edits()).at(-1)!;
}

const newHash = () => createHash("sha1").update(uniqueMarker("buttons")).digest("hex");
const release = (title: string, extra: Record<string, unknown>) => ({
  title, indexer: "Toloka", size: 1024 ** 3, seeders: 120, leechers: 3, categories: [{ id: 2000 }], ...extra,
});
const magnet = (hash: string) => ({ magnetUrl: `magnet:?xt=urn:btih:${hash}`, infoHash: hash });
/** Адди в TorrServer зі збереженням, тобто стрім: тимчасовий торент перевірки не зберігається. */
const streamed = async (hash: string) =>
  (await torrserver.requests()).filter((r) => r.hash === hash && r.action === "add" && r.save);

async function find(query: string, releases: unknown[]): Promise<void> {
  await catalog.title({ query, id: newTmdbId(), title: query, runtime: 100, release_date: "2021-09-15" });
  await prowlarr.releases(query, releases);
  await telegram.say(USER_ID, `/find ${query}`);
}

test("«Інші варіанти» відкриває решту роздач, а «▶️» і «◀️» гортають їх у тому самому повідомленні", async () => {
  const query = uniqueMarker("pages").replaceAll("-", "");
  const hash = newHash();
  await torrserver.files(hash, [{ id: 1, path: `${query}.2021.mkv`, length: 1000 }]);
  // Одна роздача 1080p йде на першу сторінку. Десять інших 1080p тієї самої мови — в «Інших варіантах»:
  // неперевірені роздачі з видачі тепер відсіюються, тож кожна має свій hash і файл.
  const hashes = Array.from({ length: 10 }, newHash);
  for (const h of hashes) await torrserver.files(h, [{ id: 1, path: `${query}.2021.mkv`, length: 1000 }]);
  const others = hashes.map((h, i) =>
    release(`${query} 2021 1080p WEB-DL Ukr`, { indexer: `Tracker${i}`, seeders: 90 - i, ...magnet(h) }),
  );
  await find(query, [release(`${query} 2021 1080p WEB-DL Ukr`, magnet(hash)), ...others]);

  const rows = (from: number, to: number) =>
    Array.from(
      { length: to - from + 1 },
      (_, i) => `${from + i}. 1080p WEB-DL · 1 ГБ · 👤${92 - from - i} · 🇺🇦 · 🟢 стрім`,
    ).join("\n");
  const first = "Українською\n1. 1080p · ▶️ стрім";
  const second = `${rows(2, 9)}\n\nСторінка 1 з 2 · інших 10`;
  const third = `${rows(10, 11)}\n\nСторінка 2 з 2 · інших 10`;
  const secondLabels = ["2", "3", "4", "5", "6", "7", "8", "9", "◀️", "▶️", "⏳ Чекати"];

  const result = await shown(/^send/, "Українською", query);
  expect(content(result)).toBe(first);
  expect(labels(result)).toEqual(["1", "Інші варіанти", "⏳ Чекати"]);

  await telegram.press(USER_ID, result, "Інші варіанти");
  const opened = await edit(result, 1);
  expect(content(opened)).toBe(second);
  expect(labels(opened)).toEqual(secondLabels);

  await telegram.press(USER_ID, opened, "▶️");
  const last = await edit(result, 2);
  expect(content(last)).toBe(third);
  expect(labels(last)).toEqual(["10", "11", "◀️", "⏳ Чекати"]);

  await telegram.press(USER_ID, last, "◀️");
  const back = await edit(result, 3);
  expect(content(back)).toBe(second);
  expect(labels(back)).toEqual(secondLabels);

  await telegram.press(USER_ID, back, "◀️");
  const start = await edit(result, 4);
  expect(content(start)).toBe(first);
  expect(labels(start)).toEqual(["1", "Інші варіанти", "⏳ Чекати"]);

  // Гортання не шукає вдруге, нічого не додає й не шле видачу новим повідомленням.
  expect((await prowlarr.requests()).filter((r) => r.query === query)).toHaveLength(1);
  expect(await streamed(hash)).toEqual([]);
  expect((await qbittorrent.state()).added).toEqual([]);
  expect(await calls(/^send/, "Українською", query)).toHaveLength(1);
});

test("номер без поради питає «стрім, скачати чи ні»: «Ні» нічого не додає, «▶️ Стрім» стрімить, «⬇️ Скачати» скачує", async () => {
  const query = uniqueMarker("question").replaceAll("-", "");
  const [first, second] = [newHash(), newHash()];
  for (const hash of [first, second]) {
    await torrserver.files(hash, [{ id: 1, path: `${query}.2021.mkv`, length: 1000 }]);
  }
  // ISO/BDMV порадник радить не брати: номер такої роздачі не запускає нічого сам.
  await find(query, [
    release(`${query} 2021 2160p BDMV Ukr`, magnet(first)),
    release(`${query} 2021 1080p BDMV Ukr`, magnet(second)),
  ]);
  const result = await shown(/^send/, "Нічого придатного", query);
  expect(labels(result)).toEqual(["Інші варіанти", "⏳ Чекати"]);
  await telegram.press(USER_ID, result, "Інші варіанти");
  const others = await edit(result, 1);
  expect(labels(others)).toEqual(["1", "2", "◀️", "⏳ Чекати"]);

  await telegram.press(USER_ID, others, "1");
  const question = await shown(/^send/, "Стрімити, скачати чи ні?", query);
  expect(text(question)).toContain("<b>Роздача 1</b>");
  expect(content(question)).toBe(`${query} 2021 2160p BDMV Ukr\n\n🔴 не брати (ISO)\nСтрімити, скачати чи ні?`);
  expect(labels(question)).toEqual(["▶️ Стрім", "⬇️ Скачати", "Ні"]);

  // Видачу прибрано на першу сторінку, щоб було видно: «Ні» повертає туди, звідки питали.
  await telegram.press(USER_ID, others, "◀️");
  expect(labels(await edit(result, 2))).toEqual(["Інші варіанти", "⏳ Чекати"]);
  await telegram.press(USER_ID, question, "Ні");
  const returned = await edit(result, 3);
  expect(content(returned)).toBe(content(others));
  expect(labels(returned)).toEqual(["1", "2", "◀️", "⏳ Чекати"]);
  expect(await streamed(first)).toEqual([]);
  expect((await qbittorrent.state()).added).toEqual([]);
  expect(Object.keys(strmFiles()).filter((path) => path.includes(query))).toEqual([]);

  await telegram.press(USER_ID, returned, "1");
  await telegram.press(USER_ID, await shown(/^send/, "Стрімити, скачати чи ні?", query, 2), "▶️ Стрім");
  await shown(/^editMessage/, "▶️ додано, за хвилину буде в Jellyfin", query);
  expect(await streamed(first)).toHaveLength(1);
  expect(strmFiles()[`movies/${query} (2021)/${query} (2021).strm`]).toBe(`${STREAM_BASE}/stream?link=${first}&index=1&play`);
  expect((await qbittorrent.state()).added).toEqual([]);

  await telegram.press(USER_ID, returned, "2");
  const another = await shown(/^send/, `${query} 2021 1080p BDMV Ukr`, query);
  expect(text(another)).toContain("<b>Роздача 2</b>");
  await telegram.press(USER_ID, another, "⬇️ Скачати");
  await shown(/^editMessage/, "⬇️ качаю", query);
  const { added } = await qbittorrent.state();
  expect(added).toHaveLength(1);
  expect(added[0]).toMatchObject({ category: "slate", urls: `magnet:?xt=urn:btih:${second}` });
  expect(await streamed(second)).toEqual([]);
});
