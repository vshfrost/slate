import { expect, test } from "@playwright/test";

import {
  ADMIN_ID, bearer, CHAT_ID, CHAT_TOKEN, NOTIFICATOR_CLIENT_TOKEN, serviceLog, telegram, uniqueMarker, USER_ID,
} from "../support/stack";

test.beforeEach(async () => {
  await telegram.reset();
});

test("відмова за роллю лишає подію в лозі, а її текст — ні", async ({ request }) => {
  const marker = uniqueMarker("denied-text");
  const response = await request.post("/chat/action", {
    data: { data: { action: "unwatch", v: marker }, user: { id: USER_ID, name: "Denied Name" }, chat: CHAT_ID, message_id: 11 },
    headers: bearer(CHAT_TOKEN),
  });
  expect(response.status()).toBe(204);
  await expect.poll(() => telegram.texts()).toHaveLength(1);

  const log = serviceLog("app");
  expect(log).toContain(`access denied chat_user_id=${USER_ID} `);
  expect(log).toContain("reason=role");
  expect(log).not.toContain(marker);
  expect(log).not.toContain("Denied Name");
});

test("текст знайомого й токени не потрапляють у лог app", async ({ request }) => {
  const marker = uniqueMarker("admin-text");
  await telegram.say(ADMIN_ID, `/version ${marker}`);
  await request.post("/chat/inbound", {
    data: { text: marker, user: { id: ADMIN_ID, name: "Admin" }, chat: CHAT_ID, message_id: 12 },
    headers: bearer(CHAT_TOKEN),
  });
  await request.post("/chat/inbound", { data: { text: marker }, headers: bearer("wrong-token-for-the-log-check") });
  // Три відповіді: версія, «шукаю» й результат пошуку — його задача триває після запиту, тож чекаємо й на нього.
  await expect.poll(() => telegram.texts(), { timeout: 20_000 }).toHaveLength(3);

  const log = serviceLog("app");
  expect(log).not.toContain(marker);
  expect(log).not.toContain(CHAT_TOKEN);
  expect(log).not.toContain(NOTIFICATOR_CLIENT_TOKEN);
  expect(log).not.toContain("wrong-token-for-the-log-check");
});
