import { expect, test } from "@playwright/test";

import { ADMIN_ID, BUILD_VERSION, newUserId, USER_ID, telegram, uniqueMarker } from "../support/stack";
import { searchFor } from "../support/chat";

test.beforeEach(async () => {
  await telegram.reset();
});

for (const [role, userId] of [
  ["адмін", ADMIN_ID],
  ["користувач", USER_ID],
] as const) {
  test(`${role} пише /version у чаті → у чат іде версія збірки`, async () => {
    await telegram.say(userId, "/version");
    await expect.poll(() => telegram.texts()).toHaveLength(1);
    const [text] = await telegram.texts();
    expect(text).toContain(`slate ${BUILD_VERSION}`);
  });
}

test("нова людина пише /version → вітання на імʼя й версія", async () => {
  await telegram.say(newUserId(), "/version", "Олег");
  await expect.poll(() => telegram.texts()).toHaveLength(2);
  const [greeting, version] = await telegram.texts();
  expect(greeting).toContain("Вітаю, Олег!");
  expect(version).toContain(`slate ${BUILD_VERSION}`);
});

test("перше натискання кнопки новою людиною → вітання й дія кнопки", async () => {
  const query = uniqueMarker("first-press");
  await searchFor(USER_ID, query);
  const nothing = async () =>
    (await telegram.calls()).find((c) => ["Нічого не знайдено", query].every((part) => String(c.body["text"]).includes(part)));
  await expect.poll(nothing, { timeout: 30_000 }).toBeTruthy();
  const result = (await nothing())!;
  await telegram.reset();

  await telegram.press(newUserId(), result, "⏳ Чекати", "Степан");
  await expect.poll(() => telegram.texts()).toHaveLength(2);
  const [greeting, reply] = await telegram.texts();
  expect(greeting).toContain("Вітаю, Степан!");
  expect(reply).toContain("Каталог не знає такого твору — у лист не додано.");
});

test("знайомий з невідомою командою отримує підказку", async () => {
  await telegram.say(USER_ID, "/dance");
  await expect.poll(() => telegram.texts()).toHaveLength(1);
  expect((await telegram.texts())[0]).toContain(
    "Доступні команди: /find, /version, /now, /wait, /watched, /log, /series",
  );
});
