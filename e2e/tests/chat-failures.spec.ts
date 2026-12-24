import { expect, test } from "@playwright/test";

import { deliveryStates, faults, reader, redeliver, searched, textsAfterVersion } from "../support/chat";
import { telegram, uniqueMarker, USER_ID } from "../support/stack";

test.beforeEach(async () => {
  await telegram.reset();
});

// Навіть коли тест упав посередині, решта тестів дістає справний Telegram і запущену службу.
test.afterEach(async () => {
  await faults.restore();
  await reader.start();
});

const accepted = (query: string) => `Зрозумів, шукаю ${query}`;

test("Telegram відмовляє або не відповідає під час надсилання → кожна подія доходить після відновлення рівно раз", async () => {
  const refused = uniqueMarker("відмова");
  const dropped = uniqueMarker("обрив");
  /** Скільки надсилань із `query` Telegram не прийняв: «шукаю» й результат пошуку. */
  const failed = async (query: string) =>
    (await faults.refused()).filter((call) => String(call.body["text"]).includes(query)).length;

  await faults.refuse(["sendMessage"], 403);
  await telegram.say(USER_ID, `/find ${refused}`);
  await expect.poll(() => failed(refused), { timeout: 20_000 }).toBeGreaterThanOrEqual(2);
  await faults.drop(["sendMessage"]);
  await telegram.say(USER_ID, `/find ${dropped}`);
  await expect.poll(() => failed(dropped), { timeout: 20_000 }).toBeGreaterThanOrEqual(2);
  expect(await telegram.texts()).toEqual([]);

  await faults.restore();

  // Повтор доставки — за SLATE_DELIVERY_RETRY_BASE_SECONDS стека. Усі задачі доставки чотирьох подій виконані, тож удруге їх нема кому надіслати.
  await expect
    .poll(
      () => {
        const states = deliveryStates([refused, dropped]);
        return states.length >= 4 && states.every((state) => state === "succeeded");
      },
      { timeout: 60_000, intervals: [2_000] },
    )
    .toBe(true);
  for (const query of [refused, dropped]) {
    expect((await telegram.texts()).filter((text) => text.includes(accepted(query)))).toHaveLength(1);
    await searched(query);
  }
});

test("перезапуск служби telegram: оброблене не виконується вдруге, надіслане під час простою — рівно раз", async () => {
  const handled = uniqueMarker("до-перезапуску");
  const missed = uniqueMarker("під-час-простою");
  await telegram.say(USER_ID, `/find ${handled}`);
  await searched(handled);

  reader.stop();
  await telegram.reset();
  // Telegram ще раз віддає вже оброблене: відсіяти його має позиція, яку slate зберіг у базі.
  await redeliver();
  await telegram.say(USER_ID, `/find ${missed}`);
  await reader.start();

  await searched(missed);
  const texts = await textsAfterVersion();
  expect(texts.filter((text) => text.includes(handled))).toEqual([]);
  expect(texts.filter((text) => text.includes(accepted(missed)))).toHaveLength(1);
});
