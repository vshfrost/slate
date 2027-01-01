import { expect, test } from "@playwright/test";

import {
  BOT_USERNAME, menuRegistrations, pickFirst, pressData, reader, sayAs, searched, searchFor, sentWith, textsAfterVersion,
  titleList,
} from "../support/chat";
import { ADMIN_ID, BUILD_VERSION, CHAT_ID, newUserId, prowlarr, telegram, uniqueMarker, USER_ID } from "../support/stack";

test.beforeEach(async () => {
  await telegram.reset();
});

const VERSION = expect.stringContaining(`slate ${BUILD_VERSION}`);

test("під час запуску бот реєструє меню всіх команд українською", async () => {
  const before = (await menuRegistrations()).length;
  reader.stop();
  await reader.start();

  const registrations = await menuRegistrations();
  expect(registrations).toHaveLength(before + 1);
  expect(registrations.at(-1)).toEqual([
    { command: "find", description: "Знайти фільм чи серіал" },
    { command: "now", description: "Що зараз на стрімі та скачується" },
    { command: "wait", description: "Лист очікування" },
    { command: "watched", description: "Переглянуте" },
    { command: "log", description: "Журнал додавань" },
    { command: "series", description: "Серіали, за якими стежимо" },
    { command: "version", description: "Версія slate" },
  ]);
});

test("«🔎 Знайти» під полем вводу питає «Що шукати?», а відповідь запускає пошук", async () => {
  const query = uniqueMarker("кнопка");
  await telegram.say(USER_ID, "/version");
  const version = await sentWith(`slate ${BUILD_VERSION}`);
  expect(version.body["reply_markup"].keyboard).toEqual([[{ text: "/find\n🔎 Знайти" }, { text: "/now\n🍿 Що є" }]]);

  // Натискання кнопки під полем вводу — звичайне повідомлення з її текстом: команда, а під нею назва.
  await telegram.say(USER_ID, "/find\n🔎 Знайти");
  const question = await sentWith("Що шукати?");
  expect(question.body["reply_markup"]).toEqual({ force_reply: true, selective: true });
  await telegram.say(USER_ID, query, undefined, question.message_id);
  // Запитання прибрало кнопки під полем вводу: їх повертає повідомлення, що йде ще до списку тайтлів.
  const searching = await sentWith("Шукаю в каталозі…");
  expect(searching.body["reply_markup"].keyboard).toEqual(version.body["reply_markup"].keyboard);
  await pickFirst(USER_ID, await titleList(query));

  await sentWith(`Зрозумів, шукаю ${query}`);
  await searched(query);
  expect((await prowlarr.requests()).map((request) => request.query)).toContain(query);
});

test("/find з іменем цього бота шукає назву", async () => {
  const query = uniqueMarker("свій-бот");

  await searchFor(USER_ID, query, undefined, `/find@${BOT_USERNAME}`);

  await sentWith(`Зрозумів, шукаю ${query}`);
  await searched(query);
});

test("/find для іншого бота лишається без відповіді", async () => {
  await telegram.say(newUserId(), `/find@other_e2e_bot ${uniqueMarker("чужий-бот")}`);

  expect(await textsAfterVersion()).toEqual([VERSION]);
});

const ignored: [string, () => Promise<unknown>][] = [
  ["звичайний текст знайомої людини", () => telegram.say(USER_ID, uniqueMarker("балачка"))],
  ["звичайний текст нової людини", () => telegram.say(newUserId(), uniqueMarker("балачка"))],
  [
    "команда з іншого чату",
    () => sayAs({ user_id: newUserId(), text: `/find ${uniqueMarker("інший-чат")}`, chat_id: CHAT_ID - 1 }),
  ],
  [
    "команда від бота",
    () => sayAs({ user_id: newUserId(), text: `/find ${uniqueMarker("бот")}`, is_bot: true }),
  ],
];

for (const [what, write] of ignored) {
  // Нема ні «шукаю», ні вітання нової людини: пошук не почався.
  test(`${what} лишається без відповіді й нічого не запускає`, async () => {
    await write();

    expect(await textsAfterVersion()).toEqual([VERSION]);
  });
}

test("відповідь на чуже «Що шукати?» нічого не запускає", async () => {
  const foreign = uniqueMarker("чужа-відповідь");
  const own = uniqueMarker("своя-відповідь");
  await telegram.say(USER_ID, "/find");
  const question = await sentWith("Що шукати?");

  await telegram.say(ADMIN_ID, foreign, undefined, question.message_id);
  await telegram.say(newUserId(), foreign, undefined, question.message_id);

  expect(await textsAfterVersion()).toEqual([expect.stringContaining("Що шукати?"), VERSION]);

  // Запитання лишилось дійсним для того, кого питали: чужі відповіді його не забрали.
  await telegram.say(USER_ID, own, undefined, question.message_id);
  await pickFirst(USER_ID, await titleList(own));
  await searched(own);
  expect((await telegram.texts()).join()).not.toContain(foreign);
});

test("натискання кнопки з невідомим ключем → «Кнопка застаріла», дії нема", async () => {
  await telegram.say(USER_ID, "/version");
  const version = await sentWith(`slate ${BUILD_VERSION}`);
  await telegram.reset();

  await pressData(newUserId(), version.message_id!, "unknown-key");

  // Єдине нове повідомлення — відповідь на /version: ні дії кнопки, ні вітання нової людини.
  expect(await textsAfterVersion()).toEqual([VERSION]);
  const calls = await telegram.calls();
  expect(calls.filter((call) => call.method === "answerCallbackQuery").map((call) => call.body)).toEqual([
    { callback_query_id: expect.any(String), text: "Кнопка застаріла", show_alert: true },
  ]);
  expect(calls.filter((call) => call.method.startsWith("edit"))).toEqual([]);
});
