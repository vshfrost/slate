import { createHash } from "node:crypto";

import { expect, test } from "@playwright/test";

import {
  hasButton, jellyfin, prowlarr, strmFiles, telegram, catalog, torrserver, uniqueMarker, USER_ID, type TelegramCall,
} from "../support/stack";

test.beforeEach(async () => {
  await telegram.reset();
  // /now показує всі стріми стека й понад 15 рядків ділить на сторінки: чужі прибираємо, щоб свій був на першій.
  await torrserver.reset();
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

test("/now показує стрім, а «🗑» після «Так» прибирає торент, .strm і перечитує Jellyfin", async () => {
  const id = uniqueMarker("now").replaceAll("-", "");
  const hash = createHash("sha1").update(id).digest("hex");
  const release = `${id} 2021 1080p WEB-DL Ukr`;
  await catalog.title({
    query: id, id: Number.parseInt(hash.slice(0, 7), 16), title: id, runtime: 100,
    names: { "uk-UA": `Фільм ${id}`, "en-US": id }, release_date: "2021-09-15",
  });
  await prowlarr.releases(id, [{
    title: release, indexer: "Toloka", size: 1024 ** 3, seeders: 120, leechers: 3, categories: [{ id: 2000 }],
    magnetUrl: `magnet:?xt=urn:btih:${hash}`, infoHash: hash,
  }]);
  await torrserver.files(hash, [{ id: 1, path: `${id}.2021.mkv`, length: 1000 }]);
  const file = `movies/${id} (2021)/${id} (2021).strm`;
  const own = (call: TelegramCall) => text(call.body).includes(id);
  await telegram.say(USER_ID, id);
  await telegram.press(USER_ID, await shown(/^send/, "Українською", own), "1");
  await telegram.press(USER_ID, await shown(/^send/, release, (call) => hasButton(call, "▶️ Стрім")), "▶️ Стрім");
  await shown(/^editMessage/, "▶️ додано", own);
  expect(Object.keys(strmFiles())).toContain(file);

  await telegram.say(USER_ID, "/now");
  const list = await shown(/^send/, `▶️ Фільм ${id}`);
  // Номер беремо з рядка свого стріму.
  const number = new RegExp(`(\\d+)\\. ▶️ Фільм ${id}`).exec(text(list.body))![1];
  await telegram.press(USER_ID, list, `🗑 ${number}`);
  const question = await shown(/^send/, "Прибрати зі стріму");
  expect(Object.keys(strmFiles())).toContain(file);
  const before = await jellyfin.refreshes();
  await telegram.press(USER_ID, question, "Так");

  await shown(/^editMessage/, "прибрано зі стріму");
  expect(Object.keys(strmFiles())).not.toContain(file);
  expect((await torrserver.requests()).filter((r) => r.hash === hash).map((r) => r.action)).toContain("rem");
  expect(await jellyfin.refreshes()).toBe(before + 1);
});
