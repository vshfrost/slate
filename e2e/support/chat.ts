// Помічники E2E групи, меню, збоїв і борди: керування фейковим Telegram і службою telegram.
import { execFileSync } from "node:child_process";

import { expect } from "@playwright/test";

import { BUILD_VERSION, composeArgs, FAKE_TELEGRAM_URL, runInApp, telegram, USER_ID, type TelegramCall } from "./stack";

/** Імʼя, яке фейковий Telegram віддає на getMe. */
export const BOT_USERNAME = "slate_e2e_bot";

const wait = { timeout: 30_000 };

async function fake(path: string, method = "GET", body?: unknown): Promise<any> {
  const response = await fetch(
    `${FAKE_TELEGRAM_URL}${path}`,
    body === undefined ? { method } : { method, body: JSON.stringify(body) },
  );
  if (!response.ok) throw new Error(`fake telegram ${path}: ${response.status}`);
  return response.json();
}

/** Повідомлення, якого `telegram.say` не вміє: з іншого чату (`chat_id`) чи від бота (`is_bot`). */
export const sayAs = (message: { user_id: number; text: string; chat_id?: number; is_bot?: boolean }) =>
  fake("/__say", "POST", message);

/** Натискання з довільними даними кнопки. */
export const pressData = (userId: number, messageId: number, data: string) =>
  fake("/__press", "POST", { user_id: userId, message_id: messageId, data });

/** Telegram віддає останнє оновлення ще раз: так буває, доки бот не підтвердив його позицією. */
export const redeliver = () => fake("/__redeliver", "POST");

/** Збої фейкового Telegram; після тесту обовʼязково `restore`. */
export const faults = {
  refuse: (methods: string[], status: number) => fake("/__fail", "POST", { methods, status }),
  drop: (methods: string[]) => fake("/__fail", "POST", { methods, drop: true }),
  refused: async (): Promise<TelegramCall[]> => (await fake("/__fail")).refused,
  restore: () => fake("/__fail", "DELETE"),
};

/** Команди кожної реєстрації меню від запуску фейкового Telegram. */
export const menuRegistrations = async (): Promise<{ command: string; description: string }[][]> =>
  (await fake("/__menu")).registrations;

const compose = (...args: string[]) => execFileSync("docker", [...composeArgs, ...args], { encoding: "utf8" });

/** Служба `telegram` — процес, що читає чат. */
export const reader = {
  stop: () => void compose("stop", "telegram"),
  /** Запускає зупинену службу й чекає, доки бот зареєструє меню: це перше, що він робить у Telegram. */
  async start(): Promise<void> {
    if (compose("ps", "--status", "running", "--services").split("\n").includes("telegram")) return;
    const before = (await menuRegistrations()).length;
    compose("start", "telegram");
    await expect.poll(async () => (await menuRegistrations()).length, { timeout: 60_000 }).toBeGreaterThan(before);
  },
};

/** Чекає на повідомлення бота з `fragment` у тексті. */
export async function sentWith(fragment: string): Promise<TelegramCall> {
  const found = async () =>
    (await telegram.calls()).find((call) => (call.method === "sendMessage" || call.method === "sendRichMessage") && String(call.body["text"]).includes(fragment));
  await expect.poll(found, wait).toBeTruthy();
  return (await found())!;
}

/** Чекає список тайтлів на запит `query` (повідомлення з кнопками, у тексті — запит у лапках). */
export async function titleList(query: string): Promise<TelegramCall> {
  const found = async () =>
    (await telegram.calls())
      .filter((call) => (call.method === "sendMessage" || call.method === "sendRichMessage") && String(call.body["text"]).includes(`«${query}»`))
      .filter((call) => (call.body["reply_markup"]?.inline_keyboard ?? []).length > 0)
      .at(-1);
  await expect.poll(found, wait).toBeTruthy();
  return (await found())!;
}

/** Пише `command query` (типово `/find`) і чекає список тайтлів; трекерів бот ще не питає. */
export async function askFor(userId: number, query: string, name?: string, command = "/find"): Promise<TelegramCall> {
  await telegram.say(userId, `${command} ${query}`, name);
  return titleList(query);
}

/** Вибирає в списку першу кнопку: тайтл, а коли каталог нічого не дав, — «Шукати за текстом». Далі бот шукає. */
export async function pickFirst(userId: number, list: TelegramCall, name?: string): Promise<void> {
  const first: { text: string } = list.body["reply_markup"].inline_keyboard.flat()[0];
  await telegram.press(userId, list, first.text, name);
}

/** `/find query`, список тайтлів і вибір першого з них: так починається пошук людини в чаті. */
export async function searchFor(userId: number, query: string, name?: string, command = "/find"): Promise<void> {
  await pickFirst(userId, await askFor(userId, query, name, command), name);
}

/**
 * Чекає результат пошуку, для якого нема роздач, і повертає його текст. Кожен тест, що почав пошук,
 * дочікується його, щоб результат не прийшов у чат наступного тесту.
 */
export async function searched(query: string): Promise<string> {
  const results = async () =>
    (await telegram.texts()).filter((text) => text.includes(query) && text.includes("Нічого не знайдено"));
  await expect.poll(async () => (await results()).length, wait).toBe(1);
  return (await results())[0]!;
}

/**
 * Пише /version і чекає відповіді: бот читає чат по черзі, тож усе написане раніше він уже обробив.
 * Повертає всі тексти бота в чаті.
 */
export async function textsAfterVersion(): Promise<string[]> {
  await telegram.say(USER_ID, "/version");
  await sentWith(`slate ${BUILD_VERSION}`);
  return telegram.texts();
}

/** Стани задач повторної доставки для подій, у тексті яких є один із `markers` (читає базу з контейнера app). */
export function deliveryStates(markers: string[]): string[] {
  const script = `
import json, os
import psycopg

url = os.environ["SLATE_DATABASE_URL"].replace("+psycopg", "")
with psycopg.connect(url) as conn:
    rows = conn.execute(
        "SELECT j.state FROM jobs j JOIN board_events e ON j.payload->>'event_id' = replace(e.id::text, '-', '') "
        "WHERE j.kind = 'channel_deliver' AND (e.title || e.text) LIKE ANY(%s)",
        ([f"%{marker}%" for marker in ${JSON.stringify(markers)}],),
    ).fetchall()
print(json.dumps([row[0] for row in rows]))
`;
  const result = runInApp(script);
  if (!result.ok) throw new Error(`не вдалося прочитати чергу: ${result.output}`);
  return JSON.parse(result.output.trim().split("\n").at(-1)!) as string[];
}
