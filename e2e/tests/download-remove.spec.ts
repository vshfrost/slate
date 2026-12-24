import { createHash } from "node:crypto";

import { expect, test } from "@playwright/test";

import { jellyfin, qbittorrent, telegram, torrserver, uniqueMarker, USER_ID, type TelegramCall } from "../support/stack";

test.beforeEach(async () => {
  await telegram.reset();
  await qbittorrent.reset();
  // /now показує й стріми стека: чужі прибираємо, щоб своє скачування лишилось на першій сторінці.
  await torrserver.reset();
});

const wait = { timeout: 30_000 };
const text = (call: TelegramCall) => String(call.body["caption"] ?? call.body["text"] ?? "");
/** Текст повідомлення без шапки (тег автора, заголовок, «slate · info»). */
const content = (call: TelegramCall) => text(call).split("slate · info\n\n")[1];
const labels = (call: TelegramCall): string[] =>
  (call.body["reply_markup"]?.inline_keyboard ?? []).flat().map((button: { text: string }) => button.text);
/** `count`-й виклик із `fragment`: чекає, поки він надійде. */
async function shown(method: RegExp, fragment: string, count = 1): Promise<TelegramCall> {
  const found = async () => (await telegram.calls()).filter((c) => method.test(c.method) && text(c).includes(fragment));
  await expect.poll(async () => (await found()).length, wait).toBe(count);
  return (await found()).at(-1)!;
}

test("«🧹 Видалити з файлами»: «Ні» не видаляє нічого, «Так» видаляє торент разом із файлами", async () => {
  const name = uniqueMarker("remove");
  const hash = createHash("sha1").update(name).digest("hex");
  // Скачане раніше: воно вже є в qBittorrent у категорії slate.
  await qbittorrent.torrent(hash, 1, { name, category: "slate", size: 1024 ** 3, amount_left: 0, state: "uploading" });
  const line = `⬇️ ${name} · ✅ готово · 1 ГБ`;
  const confirmation = `Видалити «${name}» разом із файлами?`;
  /** Від списку `/now` до питання про видалення з файлами. */
  const ask = async (list: TelegramCall, count: number) => {
    // Номер беремо з рядка свого скачування.
    const number = new RegExp(`(\\d+)\\. ⬇️ ${name}`).exec(text(list))![1];
    await telegram.press(USER_ID, list, `🗑 ${number}`);
    const card = await shown(/^send/, `${name}\nЩо прибрати?`, count);
    expect(labels(card)).toEqual(["🧹 Видалити з файлами", "лише торент"]);
    await telegram.press(USER_ID, card, "🧹 Видалити з файлами");
    const question = await shown(/^send/, confirmation, count);
    expect(content(question)).toBe(confirmation);
    expect(labels(question)).toEqual(["Так", "Ні"]);
    return question;
  };

  await telegram.say(USER_ID, "/now");
  const question = await ask(await shown(/^send/, line), 1);
  await telegram.press(USER_ID, question, "Ні");
  // «Ні» повертає до списку: скачування на місці.
  const list = await shown(/^send/, line, 2);
  expect((await qbittorrent.state()).deleted).toEqual([]);

  const again = await ask(list, 2);
  expect((await qbittorrent.state()).deleted).toEqual([]);
  const refreshes = await jellyfin.refreshes();
  await telegram.press(USER_ID, again, "Так");

  const removed = await shown(/^editMessage/, "видалено з файлами");
  expect(content(removed)).toBe(`🧹 видалено з файлами: ${name}`);
  expect((await qbittorrent.state()).deleted).toEqual([{ hashes: hash, deleteFiles: "true" }]);
  expect(await jellyfin.refreshes()).toBeGreaterThan(refreshes);

  await telegram.say(USER_ID, "/now");
  await shown(/^send/, "Зараз нічого нема.");
});
