import { expect, test } from "@playwright/test";

import { episode, hashOf, streamIncompleteSeries } from "../support/series";
import { prowlarr, runInApp, strmFiles, telegram, torrserver, uniqueMarker, USER_ID } from "../support/stack";

test.beforeEach(async () => {
  await telegram.reset();
});

const text = (body: Record<string, any>) => String(body["caption"] ?? body["text"] ?? "");
const calls = async (method: RegExp, fragment: string) =>
  (await telegram.calls()).filter((call) => method.test(call.method) && text(call.body).includes(fragment));
const wait = { timeout: 30_000 };
const STREAM_BASE = "http://tv-lan.e2e.test:8090"; // SLATE_STREAM_BASE_URL з infra/e2e.env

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

test("неповний серіал оновлюється: нова роздача, переглянуте, 🆕, повідомлення й /series", async ({ request }) => {
  const id = uniqueMarker("show").replaceAll("-", "");
  const [first, second] = [`${id}-v1`, `${id}-v2`];
  const [oldHash, newHash] = [hashOf(first), hashOf(second)];
  await torrserver.files(newHash, [episode(id, 1, 4), episode(id, 2, 5), episode(id, 3, 6)]);
  await streamIncompleteSeries(id, first);
  /** Повідомлення саме цього серіалу. */
  const own = async (method: RegExp, fragment: string) => (await calls(method, fragment)).filter((call) => text(call.body).includes(id));

  await torrserver.view(oldHash, 1);
  await prowlarr.torrent(id, second);
  const scan = runInApp(SCAN);
  expect(scan.ok, scan.output).toBe(true);

  await expect.poll(async () => (await own(/^send/, "📺 Сезон 1, нова серія 3 (тепер 3 з 10)")).length, wait).toBe(1);
  const notices = await (await request.get("/board/notifications")).json();
  const notice = notices.items.find((item: { title: string }) => item.title.includes(id));
  expect(notice).toMatchObject({ kind: "episodes", text: "📺 Сезон 1, нова серія 3 (тепер 3 з 10)", season: 1, episodes: [3] });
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
