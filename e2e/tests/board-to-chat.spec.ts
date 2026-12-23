import { expect, test } from "@playwright/test";

import { searched } from "../support/chat";
import { ADMIN_ID, telegram, uniqueMarker } from "../support/stack";

test.beforeEach(async () => {
  await telegram.reset();
});

test("пошук з борди зʼявляється в групі Telegram без тегу людини", async ({ request }) => {
  const fromChat = uniqueMarker("з-чату");
  const fromBoard = uniqueMarker("з-борди");
  // Автор дій з борди — перша людина slate. Результат її пошуку з чату тегає її, тож тегнути є кого.
  await telegram.say(ADMIN_ID, `/find ${fromChat}`, "Оля");
  expect(await searched(fromChat)).toContain(`<a href="tg://user?id=${ADMIN_ID}">Оля</a>`);
  await telegram.reset();

  const started = await request.post("/board/searches", { data: { query: fromBoard } });
  expect(started.status()).toBe(202);

  expect(await searched(fromBoard)).not.toContain("tg://user");
});
