import { createHash } from "node:crypto";

import { expect, test } from "@playwright/test";

import { jellyfin, prowlarr, strmFiles, telegram, tmdb, torrserver, uniqueMarker, USER_ID } from "../support/stack";

test.beforeEach(async () => {
  await telegram.reset();
});

const text = (body: Record<string, any>) => String(body["caption"] ?? body["text"] ?? "");
const calls = async (method: RegExp, fragment: string) =>
  (await telegram.calls()).filter((call) => method.test(call.method) && text(call.body).includes(fragment));
const wait = { timeout: 30_000 };
const STREAM_BASE = "http://tv-lan.e2e.test:8090"; // SLATE_STREAM_BASE_URL з infra/e2e.env

/** Пошук однієї роздачі, картка й «▶️ Стрім»; чекає на повідомлення про успіх. */
async function stream(work: { title: string; ua: string; release: string; hash: string }) {
  const query = work.title;
  await tmdb.title({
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
  await expect.poll(async () => (await calls(/^send/, work.release)).length, wait).toBe(1);
  await telegram.press(USER_ID, (await calls(/^send/, work.release))[0]!, "▶️ Стрім");
  await expect.poll(async () => (await calls(/^editMessage/, "▶️ додано, за хвилину буде в Jellyfin")).length, wait).toBeGreaterThan(0);
}

const newHash = () => createHash("sha1").update(uniqueMarker("stream")).digest("hex");

test("«Стрім» зберігає торент у TorrServer, кладе .strm з адресою для ТВ і перечитує Jellyfin", async () => {
  const id = uniqueMarker("film").replaceAll("-", "");
  const hash = newHash();
  const before = await jellyfin.refreshes();

  await stream({ title: id, ua: `Фільм ${id}`, release: `${id} 2021 1080p WEB-DL Ukr`, hash });

  expect(strmFiles()[`movies/${id} (2021)/${id} (2021).strm`]).toBe(`${STREAM_BASE}/stream?link=${hash}&index=1&play`);
  expect(await jellyfin.refreshes()).toBe(before + 1);
  const mine = async () => (await torrserver.requests()).filter((r) => r.hash === hash);
  const added = (await mine()).find((r) => r.action === "add" && r.save);
  expect(added?.title).toBe(`Фільм ${id} / ${id} · 2021 · 1080p · WEB-DL · UA`);
  expect((await mine()).map((r) => r.action)).toContain("preload");
  // Замір швидкості рою йде після додавання.
  await expect.poll(async () => (await mine()).filter((r) => r.action === "get").length, wait).toBeGreaterThan(0);
});

test("серіал — по .strm на кожну серію в теці сезону", async () => {
  const id = uniqueMarker("series").replaceAll("-", "");
  const hash = newHash();
  await torrserver.files(hash, [
    { id: 1, path: "Show/Show.S01E01.mkv", length: 1000 },
    { id: 2, path: "Show/Show.S01E02.mkv", length: 1000 },
  ]);

  await stream({ title: id, ua: `Серіал ${id}`, release: `${id} S01 2021 1080p WEB-DL Ukr`, hash });

  const files = strmFiles();
  const folder = `shows/${id} (2021)/Season 01`;
  expect(files[`${folder}/${id} S01E01.strm`]).toBe(`${STREAM_BASE}/stream?link=${hash}&index=1&play`);
  expect(files[`${folder}/${id} S01E02.strm`]).toBe(`${STREAM_BASE}/stream?link=${hash}&index=2&play`);
});
