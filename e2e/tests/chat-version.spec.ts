import { expect, test } from "@playwright/test";

import { ADMIN_ID, BUILD_VERSION, bearer, CHAT_ID, CHAT_TOKEN, STRANGER_ID, USER_ID, telegram } from "../support/stack";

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

test("невідома людина пише /version → «немає доступу», версії нема", async () => {
  await telegram.say(STRANGER_ID, "/version");
  await expect.poll(() => telegram.texts()).toHaveLength(1);
  const [text] = await telegram.texts();
  expect(text).toContain("Немає доступу");
  expect(text).not.toContain(BUILD_VERSION);
});

test("невідома людина натискає кнопку → «немає доступу», версії нема", async ({ request }) => {
  const response = await request.post("/chat/action", {
    data: { data: { action: "version" }, user: { id: STRANGER_ID, name: "S" }, chat: CHAT_ID, message_id: 6 },
    headers: bearer(CHAT_TOKEN),
  });
  expect(response.status()).toBe(204);
  await expect.poll(() => telegram.texts()).toHaveLength(1);
  const [text] = await telegram.texts();
  expect(text).toContain("Немає доступу");
  expect(text).not.toContain(BUILD_VERSION);
});

test("знайомий з невідомою командою отримує підказку", async () => {
  await telegram.say(USER_ID, "/dance");
  await expect.poll(() => telegram.texts()).toHaveLength(1);
  expect((await telegram.texts())[0]).toContain("Доступні команди: /version");
});

test("notificator реєструє команду /version у меню бота", async () => {
  await expect
    .poll(async () => (await telegram.calls()).some((call) => call.method === "setMyCommands"), { timeout: 15_000 })
    .toBe(true);
});
