import { expect, test } from "@playwright/test";

import { streamIncompleteSeries } from "../support/series";
import { ADMIN_ID, serviceLog, telegram, TELEGRAM_BOT_TOKEN, uniqueMarker, USER_ID } from "../support/stack";
import { searchFor } from "../support/chat";

test.beforeEach(async () => {
  await telegram.reset();
});

test("відмова за роллю лишає подію в лозі, а її текст — ні", async () => {
  const id = uniqueMarker("denied").replaceAll("-", "");
  await streamIncompleteSeries(id, `${id}-v1`);
  await telegram.reset();
  // Кнопки «✖» бот дає лише на /series адміна, а натиснути їх у групі може будь-хто.
  await telegram.say(ADMIN_ID, "/series");
  const listed = async () => (await telegram.calls()).find((c) => c.method === "sendMessage" && String(c.body["text"]).includes(`${id} · S01`));
  await expect.poll(listed).toBeTruthy();
  const list = (await listed())!;
  const button = `✖ ${new RegExp(`(\\d+)\\. ${id} · S01`).exec(String(list.body["text"]))![1]}`;
  const data: string = list.body["reply_markup"].inline_keyboard.flat().find((b: { text: string }) => b.text === button).callback_data;
  await telegram.reset();

  await telegram.press(USER_ID, list, button, "Denied Name");
  await expect.poll(() => telegram.texts()).toHaveLength(1);
  expect((await telegram.texts())[0]).toContain("У тебе немає доступу");

  const log = serviceLog("telegram");
  expect(log).toContain(`access denied chat_user_id=${USER_ID} `);
  expect(log).toContain("reason=role");
  expect(log).not.toContain(id);
  expect(log).not.toContain(data);
  expect(log).not.toContain("Denied Name");

  // Та сама кнопка в адміна діє: відмова була саме за роллю. Заодно серіал не лишається під наглядом.
  await telegram.press(ADMIN_ID, list, button);
  await expect.poll(async () => (await telegram.texts()).join()).toContain(`Більше не стежу: ${id}`);
});

test("текст знайомого й токен бота не потрапляють у лог", async () => {
  const marker = uniqueMarker("admin-text");
  await telegram.say(ADMIN_ID, `/version ${marker}`);
  await searchFor(ADMIN_ID, marker);
  // Чотири відповіді: версія, список тайтлів, «шукаю» й результат пошуку — його задача триває після команди, тож чекаємо й на нього.
  await expect.poll(() => telegram.texts(), { timeout: 20_000 }).toHaveLength(4);

  for (const service of ["app", "telegram", "worker"] as const) {
    const log = serviceLog(service);
    expect(log).not.toContain(marker);
    expect(log).not.toContain(TELEGRAM_BOT_TOKEN);
  }
});
