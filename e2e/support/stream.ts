import { expect } from "@playwright/test";

import { prowlarr, telegram, catalog, torrserver, USER_ID } from "./stack";

const text = (body: Record<string, any>) => String(body["caption"] ?? body["text"] ?? "");
const calls = async (method: RegExp, fragment: string) =>
  (await telegram.calls()).filter((call) => method.test(call.method) && text(call.body).includes(fragment));
const hasButton = (body: Record<string, any>, label: string) =>
  (body["reply_markup"]?.inline_keyboard ?? []).flat().some((button: { text: string }) => button.text.includes(label));
const wait = { timeout: 30_000 };

/** Пошук однієї роздачі, картка й «▶️ Стрім»; чекає на повідомлення про успіх. */
export async function stream(work: { title: string; ua: string; release: string; hash: string }) {
  const query = work.title;
  // Файл фільму названо твором: інакше назву стріму взяли б з роздачі.
  if (!/S\d\d/.test(work.release)) await torrserver.files(work.hash, [{ id: 1, path: `${work.title}.2021.mkv`, length: 1000 }]);
  await catalog.title({
    query, id: Number.parseInt(work.hash.slice(0, 7), 16), title: work.title, runtime: 100,
    names: { "uk-UA": work.ua, "en-US": work.title }, release_date: "2021-09-15",
  });
  await prowlarr.releases(query, [{
    title: work.release, indexer: "Toloka", size: 1024 ** 3, seeders: 120, leechers: 3, categories: [{ id: 2000 }],
    magnetUrl: `magnet:?xt=urn:btih:${work.hash}`, infoHash: work.hash,
  }]);
  await telegram.say(USER_ID, query);
  const result = async () => (await calls(/^(send|editMessage)/, "Сторінка 1")).filter((call) => text(call.body).includes(query));
  await expect.poll(async () => (await result()).length, wait).toBeGreaterThan(0);
  await telegram.press(USER_ID, (await result()).at(-1)!, "1");
  const card = async () => (await calls(/^send/, work.release)).filter((call) => hasButton(call.body, "▶️ Стрім"));
  await expect.poll(async () => (await card()).length, wait).toBe(1);
  await telegram.press(USER_ID, (await card())[0]!, "▶️ Стрім");
  await expect.poll(async () => (await calls(/^editMessage/, "▶️ додано, за хвилину буде в Jellyfin")).length, wait).toBeGreaterThan(0);
}
