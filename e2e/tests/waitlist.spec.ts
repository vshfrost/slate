import { createHash } from "node:crypto";

import { expect, test } from "@playwright/test";

import {
  prowlarr, runInApp, strmFiles, telegram, catalog, torrserver, uniqueMarker, USER_ID, type TelegramCall,
} from "../support/stack";
import { searchFor } from "../support/chat";

test.beforeEach(async () => {
  await telegram.reset();
});

const text = (call: TelegramCall) => String(call.body["caption"] ?? call.body["text"] ?? "");
const calls = async (method: RegExp, fragment: string) =>
  (await telegram.calls()).filter((call) => method.test(call.method) && text(call).includes(fragment));
const wait = { timeout: 30_000 };

/** Останнє повідомлення з `fragment`, а коли задано `own` — лише те, де є і він. */
async function message(method: RegExp, fragment: string, own = ""): Promise<TelegramCall> {
  const found = async () => (await calls(method, fragment)).filter((call) => text(call).includes(own));
  await expect.poll(async () => (await found()).length, wait).toBeGreaterThan(0);
  return (await found()).at(-1)!;
}

/** Те саме, що робить розклад о 09:00 і 18:00: задача перевірки листа в черзі. */
function scanNow(key: string): void {
  const result = runInApp(`
import asyncio
from bootstrap.container import build_container
from bootstrap.settings import Settings

async def main():
    container = build_container(Settings())
    await container.job_queue.enqueue("wait_scan", {}, unique_key="${key}")
    await container.engine.dispose()

asyncio.run(main())
`);
  expect(result.ok, result.output).toBe(true);
}

/** Вимикає автододавання в записі листа з англійською назвою `title`. */
function disableAutoAdd(title: string): void {
  const result = runInApp(`
import asyncio
from dataclasses import replace
from bootstrap.container import build_container
from bootstrap.settings import Settings
from infrastructure.db.unit_of_work import unit_of_work_factory

async def main():
    container = build_container(Settings())
    uow = unit_of_work_factory(container.engine)
    async with uow() as tx:
        for entry in await tx.waitlist.all():
            if ${JSON.stringify(title)} == entry.en:
                await tx.waitlist.change(replace(entry, conditions=replace(entry.conditions, auto_add=False)))
        await tx.commit()
    await container.engine.dispose()

asyncio.run(main())
`);
  expect(result.ok, result.output).toBe(true);
}

test("«Чекати» → перевірка за розкладом → «стрімити» з повідомлення кладе .strm і прибирає тайтл", async () => {
  const id = uniqueMarker("wait").replaceAll("-", "");
  const hash = createHash("sha1").update(id).digest("hex");
  await catalog.title({
    query: id, id: Number.parseInt(hash.slice(0, 7), 16), title: id, runtime: 50,
    names: { "uk-UA": `Серіал ${id}`, "en-US": id }, release_date: "2024-04-10",
    seasons: [{ season_number: 0, episode_count: 3 }, { season_number: 2, episode_count: 2 }],
  });
  await torrserver.files(hash, [
    { id: 1, path: `Show/${id}.S02E01.mkv`, length: 1000 },
    { id: 2, path: `Show/${id}.S02E02.mkv`, length: 1000 },
  ]);

  await searchFor(USER_ID, id);
  const empty = await message(/^send/, "Нічого не знайдено", id);
  await telegram.press(USER_ID, empty, "⏳ Чекати");
  await message(/^send/, `Додано в лист очікування: Серіал ${id} (2024), сезон 2`);

  await prowlarr.releases(id, [{
    title: `${id} S02 2024 1080p WEB-DL Ukr`, indexer: "Toloka", size: 2 * 1024 ** 3, seeders: 120, leechers: 3,
    categories: [{ id: 5000 }], magnetUrl: `magnet:?xt=urn:btih:${hash}`, infoHash: hash,
  }]);
  // Тест про ручну пропозицію: автододавання (умови за замовчуванням) вимикаємо, інакше роздачу додасть сам slate.
  disableAutoAdd(id);
  scanNow(`e2e:${id}`);
  const offer = await message(/^send/, `Серіал ${id} (2024), сезон 2: зʼявилась роздача`);

  await telegram.press(USER_ID, offer, "1");
  await message(/^editMessage/, "▶️ додано, за хвилину буде в Jellyfin", id);
  expect(Object.keys(strmFiles())).toContain(`shows/${id} (2024)/Season 02/${id} S02E01.strm`);

  await telegram.say(USER_ID, "/wait");
  await message(/^send/, "Лист очікування порожній.");
});
