import { expect, test } from "@playwright/test";

import { ADMIN_ID, bearer, CHAT_ID, CHAT_TOKEN, NOTIFICATOR_CLIENT_TOKEN, telegram } from "../support/stack";

const inbound = { text: "/version", user: { id: ADMIN_ID, name: "Admin" }, chat: CHAT_ID, message_id: 1 };
const action = { data: { action: "version" }, user: { id: ADMIN_ID, name: "Admin" }, chat: CHAT_ID, message_id: 1 };

for (const [path, body] of [
  ["/chat/inbound", inbound],
  ["/chat/action", action],
] as const) {
  test.describe(`POST ${path}`, () => {
    test.beforeEach(async () => {
      await telegram.reset();
    });

    test("без токена → 401", async ({ request }) => {
      const response = await request.post(path, { data: body });
      expect(response.status()).toBe(401);
    });

    test("не Bearer-схема → 401", async ({ request }) => {
      const response = await request.post(path, { data: body, headers: { Authorization: `Basic ${CHAT_TOKEN}` } });
      expect(response.status()).toBe(401);
    });

    test("чужий токен → 403", async ({ request }) => {
      const response = await request.post(path, { data: body, headers: bearer("not-the-service-token-at-all") });
      expect(response.status()).toBe(403);
    });

    test("токен клієнта slate у notificator не є сервісним токеном → 403", async ({ request }) => {
      const response = await request.post(path, { data: body, headers: bearer(NOTIFICATOR_CLIENT_TOKEN) });
      expect(response.status()).toBe(403);
    });

    test("перевірка токена йде раніше за тіло: хибне тіло без токена → 401", async ({ request }) => {
      const response = await request.post(path, { data: { nonsense: true } });
      expect(response.status()).toBe(401);
    });

    test("відхилений запит нічого не виконує", async ({ request }) => {
      const rejected = await request.post(path, { data: body, headers: bearer("not-the-service-token-at-all") });
      expect(rejected.status()).toBe(403);
      // Контрольний запит із правильним токеном дає рівно одну відповідь: від відхиленого нічого не лишилося.
      const accepted = await request.post(path, { data: body, headers: bearer(CHAT_TOKEN) });
      expect(accepted.status()).toBe(204);
      await expect.poll(() => telegram.texts()).toHaveLength(1);
    });

    test("правильний токен → 204, відповідь іде в чат через notificator", async ({ request }) => {
      const response = await request.post(path, { data: body, headers: bearer(CHAT_TOKEN) });
      expect(response.status()).toBe(204);
      await expect.poll(() => telegram.texts()).toHaveLength(1);
    });

    test("правильний токен, хибне тіло → 422 без повернення тексту", async ({ request }) => {
      const response = await request.post(path, {
        data: { text: "secret-echo-check", user: "not-an-object" },
        headers: bearer(CHAT_TOKEN),
      });
      expect(response.status()).toBe(422);
      expect(await response.text()).not.toContain("secret-echo-check");
    });
  });
}

test("GET /healthz лишається відкритим без токена", async ({ request }) => {
  expect((await request.get("/healthz")).status()).toBe(200);
});
