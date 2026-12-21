import { expect, test } from "@playwright/test";

import { ADMIN_ID, BUILD_VERSION, bearer, CHAT_ID, CHAT_TOKEN, newUserId, USER_ID, telegram } from "../support/stack";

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

test("кнопка version від користувача → у чат іде версія збірки", async ({ request }) => {
  const response = await request.post("/chat/action", {
    data: { data: { action: "version" }, user: { id: USER_ID, name: "U" }, chat: CHAT_ID, message_id: 5 },
    headers: bearer(CHAT_TOKEN),
  });
  expect(response.status()).toBe(204);
  await expect.poll(() => telegram.texts()).toHaveLength(1);
  expect((await telegram.texts())[0]).toContain(`slate ${BUILD_VERSION}`);
});

test("нова людина пише /version → вітання на імʼя й версія", async () => {
  await telegram.say(newUserId(), "/version", "Олег");
  await expect.poll(() => telegram.texts()).toHaveLength(2);
  const [greeting, version] = await telegram.texts();
  expect(greeting).toContain("Вітаю, Олег!");
  expect(version).toContain(`slate ${BUILD_VERSION}`);
});

test("перше натискання кнопки новою людиною → вітання й версія", async ({ request }) => {
  const response = await request.post("/chat/action", {
    data: { data: { action: "version" }, user: { id: newUserId(), name: "S" }, chat: CHAT_ID, message_id: 6 },
    headers: bearer(CHAT_TOKEN),
  });
  expect(response.status()).toBe(204);
  await expect.poll(() => telegram.texts()).toHaveLength(2);
  const [greeting, version] = await telegram.texts();
  expect(greeting).toContain("Вітаю, S!");
  expect(version).toContain(`slate ${BUILD_VERSION}`);
});

test("знайомий з невідомою командою отримує підказку", async () => {
  await telegram.say(USER_ID, "/dance");
  await expect.poll(() => telegram.texts()).toHaveLength(1);
  expect((await telegram.texts())[0]).toContain(
    "Доступні команди: /find, /version, /downloads, /now, /wait, /watched, /log, /series",
  );
});
