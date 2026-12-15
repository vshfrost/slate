import { expect, test } from "@playwright/test";

import {
  ADMIN_ID, bearer, CHAT_ID, CHAT_TOKEN, NOTIFICATOR_CLIENT_TOKEN, serviceLog, STRANGER_ID, telegram, uniqueMarker,
} from "../support/stack";

test.beforeEach(async () => {
  await telegram.reset();
});

test("відмова невідомій людині лишає подію в лозі, а її текст — ні", async ({ request }) => {
  const marker = uniqueMarker("stranger-text");
  const response = await request.post("/chat/inbound", {
    data: { text: `/version ${marker}`, user: { id: STRANGER_ID, name: "Stranger Name" }, chat: CHAT_ID, message_id: 11 },
    headers: bearer(CHAT_TOKEN),
  });
  expect(response.status()).toBe(204);
  await expect.poll(() => telegram.texts()).toHaveLength(1);

  const log = serviceLog("app");
  expect(log).toContain(`access denied chat_user_id=${STRANGER_ID} `);
  expect(log).toContain("reason=unknown_user");
  expect(log).not.toContain(marker);
  expect(log).not.toContain("Stranger Name");
});

test("текст знайомого й токени не потрапляють у лог app", async ({ request }) => {
  const marker = uniqueMarker("admin-text");
  await telegram.say(ADMIN_ID, `/version ${marker}`);
  await request.post("/chat/inbound", {
    data: { text: marker, user: { id: ADMIN_ID, name: "Admin" }, chat: CHAT_ID, message_id: 12 },
    headers: bearer(CHAT_TOKEN),
  });
  await request.post("/chat/inbound", { data: { text: marker }, headers: bearer("wrong-token-for-the-log-check") });
  await expect.poll(() => telegram.texts()).toHaveLength(2);

  const log = serviceLog("app");
  expect(log).not.toContain(marker);
  expect(log).not.toContain(CHAT_TOKEN);
  expect(log).not.toContain(NOTIFICATOR_CLIENT_TOKEN);
  expect(log).not.toContain("wrong-token-for-the-log-check");
});
