import { createHash } from "node:crypto";

import { expect, test } from "@playwright/test";

import {
  downloadedMp4, jellyfin, prowlarr, putDownload, qbittorrent, telegram, catalog, torrserver, uniqueMarker, USER_ID,
} from "../support/stack";
import { searchFor } from "../support/chat";

test.beforeEach(async () => {
  await telegram.reset();
  await qbittorrent.reset();
  // /now показує й стріми стека: чужі прибираємо, щоб своє скачування лишилось на першій сторінці.
  await torrserver.reset();
});

const text = (body: Record<string, any>) => String(body["caption"] ?? body["text"] ?? "");
const calls = async (method: RegExp, fragment: string) =>
  (await telegram.calls()).filter((call) => method.test(call.method) && text(call.body).includes(fragment));
const wait = { timeout: 30_000 };
const shown = async (method: RegExp, fragment: string) => {
  await expect.poll(async () => (await calls(method, fragment)).length, wait).toBeGreaterThan(0);
  return (await calls(method, fragment)).at(-1)!;
};

test("«Скачати» качає послідовно, /now показує прогрес, готове оголошується й прибирається після «Так»", async () => {
  test.setTimeout(150_000);
  const id = uniqueMarker("download").replaceAll("-", "");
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
  const name = `Фільм ${id} / ${id} · 2021 · 1080p · WEB-DL · UA`;
  await torrserver.files(hash, [{ id: 1, path: `${id}.2021.mkv`, length: 1024 ** 3 }]);

  await searchFor(USER_ID, id);
  const result = async () => (await calls(/^(send|editMessage)/, "Українською")).filter((call) => text(call.body).includes(id));
  await expect.poll(async () => (await result()).length, wait).toBeGreaterThan(0);
  // Файл завеликий для стріму за 2 с відео: кнопка ⬇️ є, і вона скачує одразу.
  await expect.poll(async () => (await result()).filter((call) => text(call.body).includes("⬇️")).length, wait).toBeGreaterThan(0);
  await telegram.pressWith(USER_ID, (await result()).at(-1)!, "⬇️");
  // Лише своє скачування: правка попереднього тесту може дійти вже після reset.
  await expect.poll(async () => (await calls(/^editMessage/, "⬇️ качаю")).filter((c) => text(c.body).includes(id)).length, wait).toBeGreaterThan(0);

  const [form] = (await qbittorrent.state()).added;
  expect(form).toMatchObject({ category: "slate", sequentialDownload: "true", firstLastPiecePrio: "true", rename: name });

  await telegram.say(USER_ID, "/now");
  const list = await shown(/^send/, `⬇️ Фільм ${id}, 2021`);
  expect(text(list.body)).toContain("Завантажується");
  await telegram.press(USER_ID, list, `⬇️ Фільм ${id}, 2021`);
  const card = await shown(/^send/, `⬇️ Фільм ${id} (2021)`);
  expect(text(card.body)).toContain("Готово з початку 50%");

  const before = await jellyfin.refreshes();
  await qbittorrent.torrent(hash, 1);
  await expect.poll(async () => (await calls(/^send/, name)).filter((c) => text(c.body).includes("готово в Jellyfin")).length, { timeout: 70_000 }).toBe(1);
  expect(await jellyfin.refreshes()).toBe(before + 1);

  // Докачане перейшло в «Доступно до перегляду»: список правиться сам.
  const done = await shown(/^editMessage/, `💾 Фільм ${id}, 2021`);
  expect(text(done.body)).toContain("Доступно до перегляду");
  await telegram.press(USER_ID, done, `💾 Фільм ${id}, 2021`);
  const downloaded = await shown(/^send/, `💾 Фільм ${id} (2021)`);
  await telegram.press(USER_ID, downloaded, "🗑 Лише торент");
  const question = await shown(/^send/, "Прибрати лише торент");
  expect((await qbittorrent.state()).deleted).toEqual([]);
  await telegram.press(USER_ID, question, "Так");
  await expect.poll(async () => (await qbittorrent.state()).deleted, wait).toEqual([{ hashes: hash, deleteFiles: "false" }]);
});

test("скачаний mp4 з moov у кінці ремукситься на місці: торент зупинено, людині сказано", async () => {
  test.setTimeout(150_000);
  const id = uniqueMarker("remux").replaceAll("-", "");
  const hash = createHash("sha1").update(id).digest("hex");
  const release = `${id} 2021 1080p WEB-DL Ukr`;
  const file = `${id}.mp4`;
  await torrserver.files(hash, [{ id: 1, path: `${id}.2021.mkv`, length: 1024 ** 3 }]);
  await prowlarr.releases(id, [{
    title: release, indexer: "Toloka", size: 1024 ** 3, seeders: 120, leechers: 3, categories: [{ id: 2000 }],
    magnetUrl: `magnet:?xt=urn:btih:${hash}`, infoHash: hash,
  }]);

  await searchFor(USER_ID, id);
  const result = async () => (await calls(/^(send|editMessage)/, "Українською")).filter((call) => text(call.body).includes(id));
  await expect.poll(async () => (await result()).length, wait).toBeGreaterThan(0);
  // Файл завеликий для стріму за 2 с відео: кнопка ⬇️ є, і вона скачує одразу.
  await expect.poll(async () => (await result()).filter((call) => text(call.body).includes("⬇️")).length, wait).toBeGreaterThan(0);
  await telegram.pressWith(USER_ID, (await result()).at(-1)!, "⬇️");
  await expect.poll(async () => (await calls(/^editMessage/, "⬇️ качаю")).filter((c) => text(c.body).includes(id)).length, wait).toBeGreaterThan(0);

  putDownload("fakes/slow.mp4", file);
  expect(downloadedMp4(file).moovFirst).toBe(false);
  const sessions = await jellyfin.sessions();
  await qbittorrent.torrent(hash, 1, { content_path: `/downloads/${file}`, state: "uploading" });

  await expect.poll(async () => (await calls(/^send/, "ремукс готовий")).filter((c) => text(c.body).includes(id)).length, { timeout: 90_000 }).toBe(1);
  const after = downloadedMp4(file);
  expect(after.moovFirst).toBe(true);
  expect(after.files.filter((name) => name.startsWith(".slate-"))).toEqual([]);
  expect((await qbittorrent.state()).stopped).toContain(hash);
  expect(await jellyfin.sessions()).toBeGreaterThan(sessions);
});
