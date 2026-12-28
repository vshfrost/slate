import { createHash } from "node:crypto";

import { expect, test } from "@playwright/test";

import {
  catalog, hasButton, newTmdbId, prowlarr, runInApp, telegram, torrserver, uniqueMarker, USER_ID, type TelegramCall,
} from "../support/stack";
import { searchFor } from "../support/chat";

const text = (call: TelegramCall) => String(call.body["caption"] ?? call.body["text"] ?? "");
const wait = { timeout: 30_000 };

/** Останнє нове повідомлення бота з `fragment`. */
async function message(fragment: string): Promise<TelegramCall> {
  const found = async () =>
    (await telegram.calls()).filter((call) => /^send/.test(call.method) && text(call).includes(fragment));
  await expect.poll(async () => (await found()).length, wait).toBeGreaterThan(0);
  return (await found()).at(-1)!;
}

/** Виконує `body` в контейнері app: `container` зібраний, `entry` — запис листа з англійською назвою `title` чи None. */
function withEntry(title: string, body: string): void {
  const result = runInApp(`
import asyncio
from bootstrap.container import build_container
from bootstrap.settings import Settings
from infrastructure.db.unit_of_work import unit_of_work_factory

async def main():
    container = build_container(Settings())
    uow = unit_of_work_factory(container.engine)
    async with uow() as tx:
        entry = next((e for e in await tx.waitlist.all() if e.en == ${JSON.stringify(title)}), None)
${body}
    await container.engine.dispose()

asyncio.run(main())
`);
  expect(result.ok, result.output).toBe(true);
}

// Стек живе між прогонами, а waitlist.spec чекає порожнього листа: свій запис прибираємо й після падіння.
let added = "";

test.beforeEach(async () => {
  await telegram.reset();
});

test.afterEach(() => {
  withEntry(added, `
        if entry is not None:
            await tx.waitlist.remove(entry.id)
            await tx.commit()
`);
});

test("фільм у листі: перевірка знаходить роздачу й шле «зʼявилась роздача» з кнопками", async () => {
  const id = uniqueMarker("waitfilm").replaceAll("-", "");
  added = id;
  const hash = createHash("sha1").update(id).digest("hex");
  // Без `seasons` це фільм: тривалість віддає фейковий Wikidata лише за IMDb-id з Jellyfin.
  await catalog.title({
    query: id, id: newTmdbId(), title: id, runtime: 155,
    names: { "uk-UA": `Фільм ${id}`, "en-US": id }, release_date: "2024-04-10",
  });
  await torrserver.files(hash, [{ id: 1, path: `${id}.2024.mkv`, length: 1000 }]);

  await searchFor(USER_ID, id);
  const empty = await message("Нічого не знайдено");
  await telegram.press(USER_ID, empty, "⏳ Чекати");
  await message(`Додано в лист очікування: Фільм ${id} (2024)`);

  await prowlarr.releases(`${id} 2024`, [{
    title: `${id} 2024 1080p WEB-DL Ukr`, indexer: "Toloka", size: 8 * 1024 ** 3, seeders: 120, leechers: 3,
    categories: [{ id: 2000 }], magnetUrl: `magnet:?xt=urn:btih:${hash}`, infoHash: hash,
  }]);
  // Тест про ручну пропозицію: автододавання (умови за замовчуванням) вимикаємо, інакше роздачу додасть сам slate.
  withEntry(id, `
        from dataclasses import replace
        await tx.waitlist.change(replace(entry, conditions=replace(entry.conditions, auto_add=False)))
        await tx.commit()
`);
  // Задача перевірки лише свого запису, не чекаючи розкладу.
  withEntry(id, `
        await container.job_queue.enqueue(
            "wait_check",
            {"wait_id": entry.id.hex, "user_id": str(entry.user_id)},
            unique_key="e2e:${id}",
        )
`);

  const offer = await message(`Фільм ${id} (2024): зʼявилась роздача`);
  for (const label of ["1", "⏳ Ще чекаємо"]) expect(hasButton(offer, label), label).toBe(true);
});
