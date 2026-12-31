import { createHash, randomUUID } from "node:crypto";

import { expect, test } from "@playwright/test";

import { labels, shown, text } from "../support/lists";
import {
  catalog, newTmdbId, prowlarr, qbittorrent, runInApp, telegram, torrserver, uniqueMarker, USER_ID,
} from "../support/stack";
import { askFor } from "../support/chat";

// Лист спільний, а waitlist.spec чекає порожнього: кожен тест прибирає тайтли зі своєю міткою.
let marker = "";

test.beforeEach(async () => {
  marker = uniqueMarker("list").replaceAll("-", "");
  await telegram.reset();
  await qbittorrent.reset();
});

test.afterEach(async () => {
  inWaitlist(`
        for entry in await tx.waitlist.all():
            if "${marker}" in entry.ua or "${marker}" in entry.en:
                await tx.waitlist.remove(entry.id)`);
  await qbittorrent.reset();
});

/** Виконує `body` (відступ 8 пробілів) з unit of work `tx` застосунку, а `after` — після коміту. */
function inWaitlist(body: string, after = ""): void {
  const result = runInApp(`
import asyncio
from datetime import UTC, datetime
from uuid import UUID
from application.ports.waitlist import WaitEntry
from bootstrap.container import build_container
from bootstrap.settings import Settings

async def main():
    container = build_container(Settings())
    async with container.unit_of_work() as tx:
${body}
        await tx.commit()
${after}
    await container.engine.dispose()

asyncio.run(main())
`);
  expect(result.ok, result.output).toBe(true);
}

/** Тайтл уже в листі, без пошуку й питання: фільм 2021 року або (`series`) 2 сезон серіалу 2024. Повертає id запису. */
function waiting(name: string, { series = false, tmdbId = newTmdbId() } = {}): string {
  const entryId = randomUUID().replaceAll("-", "");
  const work = series
    ? `kind="tv", ua="Серіал ${name}", year=2024, season=2`
    : `kind="movie", ua="Фільм ${name}", year=2021, season=None`;
  inWaitlist(`
        await tx.waitlist.add(WaitEntry(
            id=UUID(hex="${entryId}"), tmdb_id=${tmdbId}, en="${name}", ${work}, added_at=datetime.now(UTC),
        ))`);
  return entryId;
}

const movie = (name: string, id = newTmdbId()) =>
  catalog.title({
    query: name, id, title: name, runtime: 100,
    names: { "uk-UA": `Фільм ${name}`, "en-US": name }, release_date: "2021-09-15",
  });

const series = (name: string) =>
  catalog.title({
    query: name, id: newTmdbId(), title: name, media_type: "tv", runtime: 0,
    names: { "uk-UA": `Серіал ${name}`, "en-US": name }, release_date: "2019-05-01",
    seasons: [{ season_number: 1, episode_count: 8 }, { season_number: 2, episode_count: 8 }],
  });

/**
 * Пошук за текстом без роздач і «⏳ Чекати» під ним: бот питає, який твір чекати.
 * Каталог тайтлів додаємо після списку, тож у списку лише «Шукати за текстом».
 */
async function pressWait(query: string, register: () => Promise<void> = async () => {}): Promise<void> {
  const list = await askFor(USER_ID, query);
  await register();
  await telegram.press(USER_ID, list, "Шукати за текстом");
  const nothing = await shown(/^send/, "Нічого не знайдено", (call) => text(call).includes(query));
  await telegram.press(USER_ID, nothing, "⏳ Чекати");
}

/** Фільм і серіал з однією назвою: точного збігу нема, бот дає вибрати. */
async function choice(name: string) {
  await pressWait(name, async () => {
    await movie(name);
    await series(name);
  });
  const question = await shown(/^send/, "Точного збігу нема. Який твір чекаємо?", (call) => labels(call).includes(`${name} (2021)`));
  expect(labels(question)).toEqual([`${name} (2021)`, `${name} (2019)`, "Жоден"]);
  return question;
}

/** Відповідь на `/wait`. */
async function waitList(): Promise<string> {
  await telegram.reset();
  await telegram.say(USER_ID, "/wait");
  return text(await shown(/^send/, "Лист очікування"));
}

/**
 * Серіал у листі, про роздачі якого щойно написала перевірка за розкладом: «1» — ▶️ 1080p (`hash`),
 * «2» — ⬇️ 4K (`hash4k`): файл завеликий, тож порада «скачати».
 * Ставимо задачу перевірки саме цього тайтла (`wait_check`): планова `wait_scan` відсуває кожен наступний на 5 хв.
 */
async function offered(name: string, hash: string) {
  const hash4k = createHash("sha1").update(`${name}4k`).digest("hex");
  const tmdbId = newTmdbId();
  await catalog.title({
    query: name, id: tmdbId, title: name, media_type: "tv", runtime: 50,
    names: { "uk-UA": `Серіал ${name}`, "en-US": name }, release_date: "2024-04-10",
    seasons: [{ season_number: 2, episode_count: 2 }],
  });
  await torrserver.files(hash, [
    { id: 1, path: `Show/${name}.S02E01.mkv`, length: 1000 },
    { id: 2, path: `Show/${name}.S02E02.mkv`, length: 1000 },
  ]);
  await torrserver.files(hash4k, [{ id: 1, path: `Show/${name}.S02E01.mkv`, length: 10 ** 9 }]);
  await prowlarr.releases(name, [{
    title: `${name} S02 2024 1080p WEB-DL Ukr`, indexer: "Toloka", size: 2 * 1024 ** 3, seeders: 120, leechers: 3,
    categories: [{ id: 5000 }], magnetUrl: `magnet:?xt=urn:btih:${hash}`, infoHash: hash,
  }, {
    title: `${name} S02 2024 2160p WEB-DL Ukr`, indexer: "Toloka", size: 4 * 1024 ** 3, seeders: 120, leechers: 3,
    categories: [{ id: 5000 }], magnetUrl: `magnet:?xt=urn:btih:${hash4k}`, infoHash: hash4k,
  }]);
  const entryId = waiting(name, { series: true, tmdbId });
  inWaitlist("        pass", `    await container.job_queue.enqueue("wait_check", {"wait_id": "${entryId}", "user_id": None})`);
  return shown(/^send/, `Серіал ${name} (2024), сезон 2: зʼявилась роздача`);
}

test("вибраний з кількох варіантів твір лягає в лист", async () => {
  const question = await choice(marker);

  await telegram.press(USER_ID, question, `${marker} (2019)`);

  await shown(/^send/, `Додано в лист очікування: Серіал ${marker} (2019), сезон 2`);
  const list = await waitList();
  expect(list).toContain(`Серіал ${marker} (2019), сезон 2 · серіал`);
  expect(list).not.toContain(`Фільм ${marker}`);
});

test("«Жоден» під вибором твору нічого не додає в лист", async () => {
  const question = await choice(marker);

  await telegram.press(USER_ID, question, "Жоден");

  await shown(/^send/, "Добре, у лист не додано.");
  expect(await waitList()).not.toContain(marker);
});

test("«Ні» під «Це той фільм?» нічого не додає в лист", async () => {
  await pressWait(marker, () => movie(marker));
  const question = await shown(/^send/, "Це той фільм?", (call) => text(call).includes(marker));

  await telegram.press(USER_ID, question, "Ні");

  await shown(/^send/, "Добре, у лист не додано.");
  expect(await waitList()).not.toContain(marker);
});

test("вибраний у списку тайтлів серіал лягає в лист без повторного питання", async () => {
  await movie(marker);
  await series(marker);
  const list = await askFor(USER_ID, marker);
  // Назва збіглась із серіалом дослівно: його сезони йдуть окремими рядками, а сезон 2 одразу запускає пошук.
  const pick = labels(list).find((label) => label.includes("Сезон 2"))!;
  await telegram.press(USER_ID, list, pick);
  const nothing = await shown(/^send/, "Нічого не знайдено", (call) => text(call).includes(marker));
  await telegram.press(USER_ID, nothing, "⏳ Чекати");

  await shown(/^send/, `Додано в лист очікування: Серіал ${marker} (2019), сезон 2`);
  const waiting = await waitList();
  expect(waiting).toContain(`Серіал ${marker} (2019), сезон 2 · серіал`);
  expect(waiting).not.toContain(`Фільм ${marker}`);
});

test("«2» (⬇️) з повідомлення листа кладе торент у qBittorrent і прибирає тайтл", async () => {
  const hash = createHash("sha1").update(marker).digest("hex");
  const hash4k = createHash("sha1").update(`${marker}4k`).digest("hex");
  const offer = await offered(marker, hash);

  await telegram.press(USER_ID, offer, "2");

  await shown(/^editMessage/, "⬇️ качаю", (call) => text(call).includes(marker));
  expect((await qbittorrent.state()).added).toEqual([
    expect.objectContaining({ category: "slate", urls: expect.stringContaining(hash4k) }),
  ]);
  expect(await waitList()).not.toContain(marker);
});

test("«⏳ Ще чекаємо» з повідомлення листа лишає тайтл і нічого не качає", async () => {
  const offer = await offered(marker, createHash("sha1").update(marker).digest("hex"));

  await telegram.press(USER_ID, offer, "⏳ Ще чекаємо");

  await shown(/^send/, `Чекаємо далі: Серіал ${marker} (2024), сезон 2`);
  // Скачування почалося б повідомленням «⏳ додаю на скачування …» ще в самому натисканні.
  expect((await telegram.texts()).join()).not.toContain("додаю на скачування");
  expect(await waitList()).toContain(`Серіал ${marker} (2024), сезон 2 · серіал`);
  expect((await qbittorrent.state()).added).toEqual([]);
});

test("«🗑 N» у /wait прибирає саме цей тайтл", async () => {
  waiting(marker);
  waiting(`${marker}next`);
  await telegram.say(USER_ID, "/wait");
  const list = await shown(/^send/, `Фільм ${marker} (2021)`);
  const number = new RegExp(`(\\d+)\\. Фільм ${marker} \\(2021\\)`).exec(text(list))![1];

  await telegram.press(USER_ID, list, `🗑 ${number}`);

  await shown(/^send/, `🗑 Прибрано з листа: Фільм ${marker} (2021)`);
  const left = await waitList();
  expect(left).not.toContain(`Фільм ${marker} (2021)`);
  expect(left).toContain(`Фільм ${marker}next (2021)`);
});
