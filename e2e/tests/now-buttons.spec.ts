import { createHash } from "node:crypto";

import { expect, test } from "@playwright/test";

import { addStream, labels, shown, text } from "../support/lists";
import { jellyfin, qbittorrent, strmFiles, telegram, torrserver, uniqueMarker, USER_ID } from "../support/stack";
import { stream } from "../support/stream";

const sha1 = (value: string) => createHash("sha1").update(value).digest("hex");

/** `/now` показує всі стріми й скачування стека: без чужих рядків номери й сторінки визначені. */
async function emptyNow(): Promise<void> {
  await torrserver.reset();
  await qbittorrent.reset();
}

test.beforeEach(async () => {
  await telegram.reset();
  await emptyNow();
});

test.afterEach(emptyNow);

test("спорожніле /now саме міняється на «Зараз нічого нема.» без кнопок, а свіже /now показує новий стрім", async () => {
  const id = uniqueMarker("fresh").replaceAll("-", "");
  await qbittorrent.torrent(sha1(`${id}-download`), 0.5, { name: id, category: "slate", size: 1024 ** 3, amount_left: 1024 ** 3 / 2 });
  await telegram.say(USER_ID, "/now");
  const list = await shown(/^send/, `⬇️ ${id}`);
  expect(text(list)).toContain("Завантажується");

  // Скачування зникло: самооновлення (раз на 10 с) лишає лише «Зараз нічого нема.».
  await qbittorrent.reset();
  const emptied = await shown(/^editMessage/, "Зараз нічого нема.", (call) => call.message_id === list.message_id);
  expect(labels(emptied)).toEqual([]);

  await addStream(sha1(id), `Фільм ${id}`);
  await telegram.say(USER_ID, "/now");
  const fresh = await shown(/^send/, `▶️ Фільм ${id}`);
  expect(labels(fresh)).toEqual([`▶️ Фільм ${id}`]);
});

test("/now понад 15 тайтлів гортається кнопками «▶️» й «◀️»", async () => {
  const id = uniqueMarker("page").replaceAll("-", "");
  // Двозначні номери в назвах: список за назвою, тож порядок у таблиці збігається з номером у назві.
  const title = (n: number) => `${id} ${String(n).padStart(2, "0")}`;
  for (let n = 1; n <= 17; n++) await addStream(sha1(title(n)), title(n));

  await telegram.say(USER_ID, "/now");
  const first = await shown(/^send/, `▶️ ${title(1)}`);
  expect(text(first)).toContain(`▶️ ${title(12)}`);
  expect(text(first)).not.toContain(title(13));
  expect(labels(first)).toEqual([...Array.from({ length: 12 }, (_, i) => `▶️ ${title(i + 1)}`), "▶️"]);

  await telegram.reset();
  await telegram.press(USER_ID, first, "▶️");
  const second = await shown(/^send/, `▶️ ${title(13)}`);
  expect(text(second)).toContain(`▶️ ${title(17)}`);
  expect(text(second)).not.toContain(title(12));
  expect(labels(second)).toEqual([...Array.from({ length: 5 }, (_, i) => `▶️ ${title(i + 13)}`), "◀️"]);

  await telegram.reset();
  await telegram.press(USER_ID, second, "◀️");
  const back = await shown(/^send/, `▶️ ${title(1)}`);
  expect(text(back)).not.toContain(title(13));
});

test("«Ні» під питанням про стрім нічого не прибирає: торент, .strm і Jellyfin як були, а /now свіже", async () => {
  const id = uniqueMarker("keep").replaceAll("-", "");
  const hash = sha1(id);
  await stream({ title: id, ua: `Фільм ${id}`, release: `${id} 2021 1080p WEB-DL Ukr`, hash });
  const file = `movies/${id} (2021)/${id} (2021).strm`;
  expect(Object.keys(strmFiles())).toContain(file);

  await telegram.reset();
  await telegram.say(USER_ID, "/now");
  const list = await shown(/^send/, `▶️ Фільм ${id}`);
  await telegram.press(USER_ID, list, `▶️ Фільм ${id}, 2021`);
  const card = await shown(/^send/, `▶️ Фільм ${id} (2021)`);
  expect(labels(card)).toEqual(["🗑 Прибрати", "← До списку"]);
  await telegram.press(USER_ID, card, "🗑 Прибрати");
  const question = await shown(/^send/, "Прибрати зі стріму");
  const refreshes = await jellyfin.refreshes();

  await telegram.reset();
  await telegram.press(USER_ID, question, "Ні");

  const fresh = await shown(/^send/, `▶️ Фільм ${id}`);
  expect(text(fresh)).toContain("Доступно до перегляду");
  // Прибирання почалося б повідомленням «⏳ прибираю зі стріму …» ще до нового списку.
  expect((await telegram.texts()).join()).not.toContain("прибираю зі стріму");
  expect(Object.keys(await torrserver.titles())).toContain(hash);
  expect(Object.keys(strmFiles())).toContain(file);
  expect(await jellyfin.refreshes()).toBe(refreshes);
});
