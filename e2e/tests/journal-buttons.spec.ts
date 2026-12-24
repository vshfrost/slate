import { expect, test } from "@playwright/test";

import { runInApp, telegram, type TelegramCall, uniqueMarker, USER_ID } from "../support/stack";

// Записи цього файлу старі, тож не зсувають чужі рядки з першої сторінки; після тестів їх прибрано.
const marker = uniqueMarker("buttons");
// Понад сторінку (20): є «▶️» і десятки номерів, хоч би які записи лишили інші тести.
const ROWS = 25;
const wait = { timeout: 30_000 };

const text = (call: TelegramCall) => String(call.body["text"] ?? "");
const labels = (call: TelegramCall): string[] =>
  (call.body["reply_markup"]?.inline_keyboard ?? []).flat().map((b: { text: string }) => b.text);

function inDatabase(body: string): void {
  const result = runInApp(`
import asyncio, os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import text

from application.ports.played import Played
from application.ports.viewing import View
from domain.identity.user import ChatUserId
from infrastructure.db.engine import create_engine
from infrastructure.db.unit_of_work import unit_of_work_factory

async def main():
    engine = create_engine(os.environ["SLATE_DATABASE_URL"])
    old = datetime(2000, 1, 1, tzinfo=UTC)
    async with unit_of_work_factory(engine)() as tx:
${body}
        await tx.commit()
    await engine.dispose()

asyncio.run(main())
`);
  expect(result.ok, result.output).toBe(true);
}

test.beforeAll(() => {
  inDatabase(`
        user = await tx.users.find_by_chat_user_id(ChatUserId("${USER_ID}"))
        for n in range(${ROWS}):
            at = old + timedelta(minutes=n)
            title = f"${marker} {n}"
            await tx.played.add(Played(
                id=uuid4(), key=f"movie|{title}", kind="movie", title=title,
                year=None, season=None, last_episode=None, played_at=at,
            ))
            await tx.viewing.add_view(View(
                id=uuid4(), user_id=user.id, title=title, quality="1080p",
                tracker="Toloka", info_hash="0" * 40, watched_at=at,
            ))
`);
});

test.afterAll(() => {
  inDatabase(`
        for table in ("played", "views"):
            await tx.session.execute(text(f"DELETE FROM {table} WHERE title LIKE '${marker} %'"))
`);
});

test.beforeEach(async () => {
  await telegram.reset();
});

/** Пише команду й чекає редагування, яким під списком зʼявляється клавіатура. */
async function open(command: string): Promise<TelegramCall> {
  await telegram.say(USER_ID, command);
  return edited((call) => labels(call).includes("▶️"));
}

/** Натискає кнопку під повідомленням і повертає те, на що бот його змінив. */
async function press(message: TelegramCall, label: string): Promise<TelegramCall> {
  await telegram.reset();
  await telegram.press(USER_ID, message, label);
  return edited((call) => call.message_id === message.message_id);
}

async function edited(match: (call: TelegramCall) => boolean): Promise<TelegramCall> {
  const find = async () => (await telegram.calls()).filter((c) => /^edit/.test(c.method) && match(c));
  await expect.poll(async () => (await find()).length, wait).toBeGreaterThan(0);
  return (await find()).at(-1)!;
}

/** Перший рядок списку з номером `number`: «21. Назва». */
const line = (message: TelegramCall, number: number) =>
  text(message).split("\n").find((l) => l.startsWith(`${number}. `));

test("/watched: «▶️» і «◀️» гортають, «↩️» повертає з номерів нотаток до списку", async () => {
  const first = await open("/watched");
  expect(line(first, 1)).toBeDefined();

  const second = await press(first, "▶️");
  expect(line(second, 21)).toBeDefined();
  expect(line(second, 1)).toBeUndefined();

  const back = await press(second, "◀️");
  expect(text(back)).toBe(text(first));
  expect(labels(back)).toEqual(labels(first));

  const numbers = await press(back, "📝 нотатка 11–20");
  expect(labels(numbers)).toEqual([...Array.from({ length: 10 }, (_, i) => `📝 ${11 + i}`), "↩️"]);

  const list = await press(numbers, "↩️");
  expect(text(list)).toBe(text(first));
  expect(labels(list)).toEqual(labels(first));
});

test("/log: сторінки гортаються, номер відкриває картку, «Назад» веде на ту саму сторінку", async () => {
  const first = await open("/log");

  const numbers = await press(first, "🔎 1–10");
  expect(labels(numbers)).toEqual([...Array.from({ length: 10 }, (_, i) => String(1 + i)), "↩️"]);
  const list = await press(numbers, "↩️");
  expect(text(list)).toBe(text(first));
  expect(labels(list)).toEqual(labels(first));

  const second = await press(list, "▶️");
  const entry = line(second, 21);
  expect(entry).toBeDefined();

  // Скільки записів на другій сторінці, залежить від інших тестів: понад 12 номери сховані в десятки.
  const tens = labels(second).find((label) => label.startsWith("🔎 21–"));
  const choice = tens ? await press(second, tens) : second;
  const card = await press(choice, "21");
  // Довгу назву чужого запису список обрізає «…», картка показує повністю.
  expect(text(card)).toContain(entry!.slice("21. ".length).replace(/…$/, ""));
  expect(text(card)).toContain("Хеш: ");
  expect(labels(card)).toEqual(["↩️ Назад"]);

  const again = await press(card, "↩️ Назад");
  expect(text(again)).toBe(text(second));
  expect(labels(again)).toEqual(labels(second));

  const home = await press(again, "◀️");
  expect(text(home)).toBe(text(first));
});
