import { createHash } from "node:crypto";

import { expect, test } from "@playwright/test";

import { ADMIN_ID, telegram, uniqueMarker, USER_ID } from "../support/stack";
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

test("/log, /watched і «📝»: стрім потрапляє в журнал, нотатка лягає в запис", async () => {
  const id = uniqueMarker("film").replaceAll("-", "");
  const hash = createHash("sha1").update(id).digest("hex");
  await stream({ title: id, ua: `Фільм ${id}`, release: `${id} 2021 1080p WEB-DL Ukr`, hash });

  await telegram.reset();
  await telegram.say(ADMIN_ID, "/log");
  const journal = await shown(/^send/, id);
  expect(text(journal.body)).toContain("▶️ стрім");

  await telegram.say(ADMIN_ID, "/watched");
  const sent = await shown(/^send/, id);
  expect(text(sent.body)).toContain("1080p");
  // Клавіатура додається редагуванням уже надісланого повідомлення.
  const list = await shown(/^edit/, id, "📝 1");
  await telegram.press(ADMIN_ID, { ...list, message_id: Number(list.body["message_id"]) }, "📝 1");
  await shown(/^send/, "Напиши нотатку");
  await telegram.say(ADMIN_ID, `нотатка ${id}`);
  await shown(/^send/, "нотатку записано");

  await telegram.reset();
  await telegram.say(USER_ID, "/watched");
  const seen = await shown(/^send/, `📝 нотатка ${id}`);
  expect(labels(seen.body)).toEqual([]);
});
