import { expect } from "@playwright/test";

import { FAKE_TORRSERVER_URL, telegram, type TelegramCall } from "./stack";

export const text = (call: TelegramCall) => String(call.body["caption"] ?? call.body["text"] ?? "");

/** Підписи кнопок під повідомленням, рядок за рядком. */
export const labels = (call: TelegramCall): string[] =>
  (call.body["reply_markup"]?.inline_keyboard ?? []).flat().map((button: { text: string }) => button.text);

/** Останній виклик `method` з `fragment`, що годиться під `fits`; чекає, доки він зʼявиться. */
export async function shown(
  method: RegExp,
  fragment: string,
  fits: (call: TelegramCall) => boolean = () => true,
): Promise<TelegramCall> {
  const found = async () =>
    (await telegram.calls()).filter((call) => method.test(call.method) && text(call).includes(fragment) && fits(call));
  await expect.poll(async () => (await found()).length, { timeout: 30_000 }).toBeGreaterThan(0);
  return (await found()).at(-1)!;
}

/** Стрім прямо у фейковому TorrServer: рядок `/now` без пошуку. */
export async function addStream(hash: string, title: string): Promise<void> {
  const response = await fetch(`${FAKE_TORRSERVER_URL}/torrents`, {
    method: "POST",
    body: JSON.stringify({ action: "add", hash, title }),
  });
  if (!response.ok) throw new Error(`fake torrserver: ${response.status}`);
}
