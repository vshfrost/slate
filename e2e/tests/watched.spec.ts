import { createHash } from "node:crypto";

import { expect, test } from "@playwright/test";

import { ADMIN_ID, bearer, JELLYFIN_WEBHOOK_SECRET, telegram, uniqueMarker, USER_ID } from "../support/stack";
import { stream } from "../support/stream";

test.beforeEach(async () => {
  await telegram.reset();
});

const text = (body: Record<string, any>) => String(body["caption"] ?? body["text"] ?? "");
const labels = (body: Record<string, any>): string[] =>
  (body["reply_markup"]?.inline_keyboard ?? []).flat().map((b: { text: string }) => b.text);
const wait = { timeout: 30_000 };
const shown = async (method: RegExp, fragment: string, button?: string) => {
  const find = async () =>
    (await telegram.calls()).filter(
      (c) => method.test(c.method) && text(c.body).includes(fragment) && (!button || labels(c.body).includes(button)),
    );
  await expect.poll(async () => (await find()).length, wait).toBeGreaterThan(0);
  return (await find()).at(-1)!;
};

test("/watched читає історію вебхука Jellyfin: довга українська сторінка доходить, нотатка лягає в запис", async ({ request }) => {
  const marker = uniqueMarker("log").slice(0, 12);
  // Найновіший запис (№1) людина чату сама поставила на стрім — тож нотатку до нього пише вона.
  const own = `${marker}own`;
  const hash = createHash("sha1").update(own).digest("hex");
  await stream({ title: own, ua: `Фільм ${own}`, release: `${own} 2021 1080p WEB-DL Ukr`, hash });
  await telegram.reset();
  // Двадцять довгих кириличних записів — найбільше повідомлення списку; час новіший за все, що вже є в базі.
  const start = Date.now();
  for (let n = 1; n <= 20; n++) {
    const response = await request.post("/jellyfin/webhook", {
      headers: bearer(JELLYFIN_WEBHOOK_SECRET),
      data: {
        NotificationType: "PlaybackStop",
        ItemType: "Movie",
        Name: n === 20 ? own : `${marker} ${n} ${"Дюна ".repeat(12)}`,
        Year: 2021,
        PlayedToCompletion: true,
        UtcTimestamp: new Date(start + n * 1000).toISOString(),
      },
    });
    expect(response.status()).toBeLessThan(300);
  }
  await telegram.say(ADMIN_ID, "/watched");
  // Клавіатура додається редагуванням уже надісланого повідомлення.
  const sent = await shown(/^send/, `1. ${own} `);
  const list = await shown(/^edit/, `1. ${own} `, "📝 нотатка 1–10");
  expect(text(sent.body)).not.toContain("E2E User");

  // Нотатку до тайтла пише будь-хто: admin, що роздачу не додавав, теж, а нотатка одна — друга заміняє першу.
  await telegram.press(ADMIN_ID, { ...list, message_id: Number(list.body["message_id"]) }, "📝 нотатка 1–10");
  const numbers = await shown(/^edit/, `1. ${own} `, "📝 1");
  await telegram.press(ADMIN_ID, { ...numbers, message_id: Number(numbers.body["message_id"]) }, "📝 1");
  const adminQuestion = await shown(/^send/, "Напиши нотатку");
  await telegram.say(ADMIN_ID, `нотатка адміна ${marker}`, undefined, adminQuestion.message_id);
  await shown(/^send/, "нотатку записано");
  await telegram.reset();

  await telegram.press(USER_ID, { ...numbers, message_id: Number(numbers.body["message_id"]) }, "📝 1");
  const question = await shown(/^send/, "Напиши нотатку");
  await telegram.say(USER_ID, `нотатка ${marker}`, undefined, question.message_id);
  await shown(/^send/, "нотатку записано");

  await telegram.reset();
  await telegram.say(USER_ID, "/watched");
  await shown(/^send/, `📝 нотатка ${marker}`);
});

test("/log показує стрім у журналі всім у чаті, а в /watched його нема", async () => {
  const id = uniqueMarker("film").replaceAll("-", "");
  const hash = createHash("sha1").update(id).digest("hex");
  await stream({ title: id, ua: `Фільм ${id}`, release: `${id} 2021 1080p WEB-DL Ukr`, hash });

  await telegram.reset();
  await telegram.say(USER_ID, "/log");
  const journal = await shown(/^send/, id);
  expect(text(journal.body)).toContain("▶️ стрім");
  expect(text(journal.body)).toContain("1080p");

  await telegram.reset();
  await telegram.say(USER_ID, `/log ${id}-ручний`);
  await shown(/^send/, id);
  await telegram.reset();
  await telegram.say(USER_ID, "/watched");
  const watched = await shown(/^send/, "📜 Переглянуте");
  expect(text(watched.body)).not.toContain(id);
});
