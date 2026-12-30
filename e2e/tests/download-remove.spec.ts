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
// Число й одиниця в тексті розділені нерозривним пробілом: порівнюємо зі звичайним.
const text = (call: TelegramCall) => String(call.body["caption"] ?? call.body["text"] ?? "").replaceAll("\u00a0", " ");
const labels = (call: TelegramCall): string[] =>
  (call.body["reply_markup"]?.inline_keyboard ?? []).flat().map((button: { text: string }) => button.text);
/** `count`-й виклик із `fragment`: чекає, поки він надійде. */
async function shown(method: RegExp, fragment: string, count = 1): Promise<TelegramCall> {
  const found = async () => (await telegram.calls()).filter((c) => method.test(c.method) && text(c).includes(fragment));
  await expect.poll(async () => (await found()).length, wait).toBe(count);
  return (await found()).at(-1)!;
}

/** `count`-й список `/now`: від картки, що теж має «💾 назва», його відрізняє кнопка з назвою. */
async function listed(button: string, count: number): Promise<TelegramCall> {
  const found = async () =>
    (await telegram.calls()).filter((c) => /^send/.test(c.method) && labels(c).includes(button));
  await expect.poll(async () => (await found()).length, wait).toBe(count);
  return (await found()).at(-1)!;
}

test("«🗑 З файлами»: «Ні» не видаляє нічого, «Так» видаляє торент разом із файлами", async () => {
  const name = uniqueMarker("remove");
  const hash = createHash("sha1").update(name).digest("hex");
  // Скачане раніше: воно вже є в qBittorrent у категорії slate.
  await qbittorrent.torrent(hash, 1, { name, category: "slate", size: 1024 ** 3, amount_left: 0, state: "uploading" });
  const confirmation = `Видалити «${name}» разом із файлами?`;
  /** Від списку `/now` до питання про видалення з файлами. */
  const ask = async (list: TelegramCall, count: number) => {
    await telegram.press(USER_ID, list, `💾 ${name}`);
    const card = await shown(/^send/, "лишиться на диску й у Jellyfin", count);
    expect(labels(card)).toEqual(["🗑 З файлами", "🗑 Лише торент", "← До списку"]);
    await telegram.press(USER_ID, card, "🗑 З файлами");
    const question = await shown(/^send/, confirmation, count);
    expect(labels(question)).toEqual(["Так", "Ні"]);
    return question;
  };

  await telegram.say(USER_ID, "/now");
  const question = await ask(await listed(`💾 ${name}`, 1), 1);
  await telegram.press(USER_ID, question, "Ні");
  // «Ні» показує свіжий список: скачування на місці.
  const list = await listed(`💾 ${name}`, 2);
  expect((await qbittorrent.state()).deleted).toEqual([]);

  const again = await ask(list, 2);
  expect((await qbittorrent.state()).deleted).toEqual([]);
  const refreshes = await jellyfin.refreshes();
  await telegram.press(USER_ID, again, "Так");

  const removed = await shown(/^editMessage/, "видалено з файлами");
  expect(text(removed)).toContain(`🧹 видалено з файлами: ${name}`);
  expect((await qbittorrent.state()).deleted).toEqual([{ hashes: hash, deleteFiles: "true" }]);
  expect(await jellyfin.refreshes()).toBeGreaterThan(refreshes);

  await telegram.say(USER_ID, "/now");
  await shown(/^send/, "Зараз нічого нема.");
});
