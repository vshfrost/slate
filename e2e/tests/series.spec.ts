import { createHash } from "node:crypto";

import { expect, test } from "@playwright/test";

import {
  hasButton, PROWLARR_API_KEY, prowlarr, runInApp, strmFiles, telegram, catalog, torrserver, uniqueMarker, USER_ID,
} from "../support/stack";

test.beforeEach(async () => {
  await telegram.reset();
});

const text = (body: Record<string, any>) => String(body["caption"] ?? body["text"] ?? "");
const calls = async (method: RegExp, fragment: string) =>
  (await telegram.calls()).filter((call) => method.test(call.method) && text(call.body).includes(fragment));
const wait = { timeout: 30_000 };
const STREAM_BASE = "http://tv-lan.e2e.test:8090"; // SLATE_STREAM_BASE_URL з infra/e2e.env

/** hash .torrent фейкового Prowlarr з таким імʼям усередині. */
const hashOf = (name: string) =>
  createHash("sha1").update(`d6:lengthi1e4:name${Buffer.byteLength(name)}:${name}e`).digest("hex");

/** Планова перевірка, не чекаючи 09:00 чи 18:00. */
const SCAN = `
import asyncio
from bootstrap.container import build_container
from bootstrap.settings import Settings

async def main():
    container = build_container(Settings())
    await container.job_queue.enqueue("series_scan", {})
    await container.engine.dispose()

asyncio.run(main())
`;

test("неповний серіал оновлюється: нова роздача, переглянуте, 🆕, повідомлення й /series", async () => {
  const id = uniqueMarker("show").replaceAll("-", "");
  const [first, second] = [`${id}-v1`, `${id}-v2`];
  const [oldHash, newHash] = [hashOf(first), hashOf(second)];
  const episode = (n: number, fileId: number) => ({ id: fileId, path: `Show/${id}.S01E0${n}.mkv`, length: 1000 });
  await torrserver.files(oldHash, [episode(1, 1), episode(2, 2)]);
  await torrserver.files(newHash, [episode(1, 4), episode(2, 5), episode(3, 6)]);
  await catalog.title({
    query: id, id: Number.parseInt(oldHash.slice(0, 7), 16), title: id, media_type: "tv", runtime: 0,
    names: { "uk-UA": id, "en-US": id }, release_date: "2021-09-15", seasons: [{ season_number: 1, episode_count: 10 }],
  });
  await prowlarr.torrent(id, first);
  await prowlarr.releases(id, [{
    title: `${id} S01 2021 1080p WEB-DL Ukr`, indexer: "Toloka", size: 1024 ** 3, seeders: 120, leechers: 3,
    categories: [{ id: 5000 }], infoHash: oldHash,
    downloadUrl: `http://fake-prowlarr:9696/1/download?apikey=${PROWLARR_API_KEY}&link=${id}`,
  }]);

  await telegram.say(USER_ID, id);
  const result = async () => (await calls(/^(send|editMessage)/, "Українською")).filter((call) => text(call.body).includes(id));
  await expect.poll(async () => (await result()).length, wait).toBeGreaterThan(0);
  await telegram.press(USER_ID, (await result()).at(-1)!, "1");
  /** Повідомлення саме цього серіалу: видачу сумнівного збігу відрізняє від картки кнопка. */
  const own = async (method: RegExp, fragment: string) => (await calls(method, fragment)).filter((call) => text(call.body).includes(id));
  const card = async () => (await own(/^send/, "S01 2021")).filter((call) => hasButton(call, "▶️ Стрім"));
  await expect.poll(async () => (await card()).length, wait).toBe(1);
  await telegram.press(USER_ID, (await card())[0]!, "▶️ Стрім");
  await expect.poll(async () => (await own(/^editMessage/, "📺 серіал неповний (2 з 10)")).length, wait).toBeGreaterThan(0);

  await torrserver.view(oldHash, 1);
  await prowlarr.torrent(id, second);
  const scan = runInApp(SCAN);
  expect(scan.ok, scan.output).toBe(true);

  await expect.poll(async () => (await own(/^send/, "📺 +1 нові серії (тепер 3 з 10)")).length, wait).toBe(1);
  const titles = await torrserver.titles();
  expect(titles[newHash]).toMatch(/^🆕 \+1 · /);
  await expect.poll(async () => (await torrserver.titles())[oldHash], wait).toBeUndefined();
  expect(await torrserver.viewed(newHash)).toEqual([4]);
  const folder = `shows/${id} (2021)/Season 01`;
  expect(strmFiles()[`${folder}/${id} S01E03.strm`]).toBe(`${STREAM_BASE}/stream?link=${newHash}&index=6&play`);
  expect(strmFiles()[`${folder}/${id} S01E01.strm`]).toBe(`${STREAM_BASE}/stream?link=${newHash}&index=4&play`);

  await telegram.say(USER_ID, "/series");
  await expect.poll(async () => (await calls(/^send/, `${id} · S01 — 3 з 10 · 🆕 +1`)).length, wait).toBe(1);
});
