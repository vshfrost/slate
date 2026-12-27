import { createHash } from "node:crypto";

import { expect, test } from "@playwright/test";

import {
  newTmdbId, prowlarr, qbittorrent, strmFiles, telegram, catalog, torrserver, uniqueMarker, USER_ID, type TelegramCall,
} from "../support/stack";
import { searchFor } from "../support/chat";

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
  await searchFor(USER_ID, query);
}

test("видача лише з груп: решта роздач без кнопки «Інші варіанти», нічого не шукається вдруге й не додається", async () => {
  const query = uniqueMarker("pages").replaceAll("-", "");
  const hash = newHash();
  await torrserver.files(hash, [{ id: 1, path: `${query}.2021.mkv`, length: 1000 }]);
  // Одна роздача 1080p іде в групу. Десять інших 1080p тієї самої мови в групу не потрапляють.
  const hashes = Array.from({ length: 10 }, newHash);
  for (const h of hashes) await torrserver.files(h, [{ id: 1, path: `${query}.2021.mkv`, length: 1000 }]);
  const others = hashes.map((h, i) =>
    release(`${query} 2021 1080p WEB-DL Ukr`, { indexer: `Tracker${i}`, seeders: 90 - i, ...magnet(h) }),
  );
  await find(query, [release(`${query} 2021 1080p WEB-DL Ukr`, magnet(hash)), ...others]);

  const first = await shown(/^send/, "Українською", query);
  // Перше повідомлення може прийти, поки перевірка триває; кінцевий вигляд — після правок того самого повідомлення.
  const latest = async () =>
    (await telegram.calls()).filter((c) => c.message_id === first.message_id && /^(send|editMessage)/.test(c.method)).at(-1)!;
  await expect.poll(async () => text(await latest()), wait).not.toContain("⏳ Перевірка триває");
  const result = await latest();
  expect(content(result)).toBe("Українською\n1. 1080p · ▶️ стрім");
  expect(labels(result)).toEqual(["1", "⏳ Чекати"]);

  expect((await prowlarr.requests()).filter((r) => r.query === query)).toHaveLength(1);
  expect(await streamed(hash)).toEqual([]);
  expect((await qbittorrent.state()).added).toEqual([]);
  expect(await calls(/^send/, "Українською", query)).toHaveLength(1);
});

test("роздача, яку порадник радить не брати, у видачу не потрапляє: питання «Стрімити, скачати чи ні?» нема", async () => {
  const query = uniqueMarker("question").replaceAll("-", "");
  const [first, second] = [newHash(), newHash()];
  for (const hash of [first, second]) {
    await torrserver.files(hash, [{ id: 1, path: `${query}.2021.mkv`, length: 1000 }]);
  }
  // ISO/BDMV порадник радить не брати.
  await find(query, [
    release(`${query} 2021 2160p BDMV Ukr`, magnet(first)),
    release(`${query} 2021 1080p BDMV Ukr`, magnet(second)),
  ]);
  const result = await shown(/^send/, "Нічого придатного", query);
  expect(labels(result)).toEqual(["⏳ Чекати"]);
  expect(await calls(/^send/, "Стрімити, скачати чи ні?", query)).toEqual([]);
  expect(await streamed(first)).toEqual([]);
  expect((await qbittorrent.state()).added).toEqual([]);
  expect(Object.keys(strmFiles()).filter((path) => path.includes(query))).toEqual([]);
});
