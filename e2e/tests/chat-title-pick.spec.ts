import { expect, test } from "@playwright/test";

import { askFor, pickFirst, searched } from "../support/chat";
import { catalog, newTmdbId, newUserId, prowlarr, telegram, type TelegramCall, uniqueMarker, USER_ID } from "../support/stack";

test.beforeEach(async () => {
  await telegram.reset();
});

const labels = (call: TelegramCall): string[] =>
  call.body["reply_markup"].inline_keyboard.flat().map((button: { text: string }) => button.text);
const asked = async (query: string) => (await prowlarr.requests()).filter((request) => request.query === query);

test("/find показує тайтл у таблиці, трекерів питають лише після вибору", async () => {
  const query = uniqueMarker("дюна");
  await catalog.title({ query, id: newTmdbId(), title: query, runtime: 166, release_date: "2021-09-15" });

  const list = await askFor(USER_ID, query);
  expect(labels(list)).toEqual([`🎞 ${query}, 2021, фільм`]);
  expect(await asked(query)).toEqual([]);

  await pickFirst(USER_ID, list);
  await expect.poll(async () => (await telegram.texts()).join()).toContain(`Зрозумів, шукаю ${query}`);
  await searched(query);
  expect((await asked(query)).length).toBeGreaterThan(0);
});

test("збігів у каталозі нема → пояснення й «Шукати за текстом»", async () => {
  const query = uniqueMarker("вигадка");

  const list = await askFor(USER_ID, query);
  expect(String(list.body["text"])).toContain(`У каталозі нічого не знайшов за «${query}»`);
  expect(labels(list)).toEqual(["Шукати за текстом"]);
  expect(await asked(query)).toEqual([]);

  await pickFirst(USER_ID, list);
  await searched(query);
  expect((await asked(query)).length).toBeGreaterThan(0);
});

test("кнопку натиснула інша людина → пошук не стартує, автор списку ще може вибрати", async () => {
  const query = uniqueMarker("чужий-вибір");
  await catalog.title({ query, id: newTmdbId(), title: query, runtime: 100, release_date: "2021-09-15" });

  const list = await askFor(USER_ID, query);
  await telegram.press(newUserId(), list, labels(list)[0]!, "Степан");
  await expect.poll(async () => (await telegram.texts()).join()).toContain("лише той, хто питав");
  expect(await asked(query)).toEqual([]);
  expect((await telegram.texts()).join()).not.toContain(`Зрозумів, шукаю ${query}`);

  await pickFirst(USER_ID, list);
  await searched(query);
});
