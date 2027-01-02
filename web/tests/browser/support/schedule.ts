import type { Locator, Page } from "@playwright/test";

import { account, mockSettings, SETTINGS, settingsForm } from "./account";
import { mockGet } from "./test";
import { ACCOUNT } from "./waitlist";

// Помічники розкладу перевірок: списки часу, наступні перевірки до збереження й після.

export const WAIT = "Лист очікування";
export const SERIES = "Нові серії";
export const OLD = { waitlist: "2026-03-29T09:00:00+03:00", series: "2026-03-29T21:15:00+03:00" };
export const NEW = { waitlist: "2026-03-29T08:00:00+02:00", series: "2026-03-29T20:15:00+02:00" };

export const group = (page: Page, name: string): Locator => page.getByRole("region", { name, exact: true });
export const time = (page: Page, name: string, at: number): Locator => page.getByRole("textbox", { name: `${name} · час ${String(at)}` });
export const save = (page: Page): Locator => page.getByRole("button", { name: "Зберегти й повернутися", exact: true });
export const WARNING = "Між перевірками менше 15 хвилин. Попередня перевірка ще може тривати.";

export type Checks = { waitlist: string; series: string };

// Кабінет: перед збереженням називає `before`, після — `after`. `start` — звідки відкривають розклад.
export async function openSchedule(page: Page, { before = OLD, after = NEW, start = "/settings/schedule" }: { before?: Checks; after?: Checks; start?: string } = {}): Promise<void> {
  let saved = false;
  await mockGet(page, ACCOUNT, () => ({ json: account({ next_checks: saved ? after : before }) }));
  await mockSettings(page, { saves: [{ json: settingsForm({ settings: { ...SETTINGS, timezone: "UTC" } }) }] });
  await page.route(
    (url) => url.pathname === "/board/settings",
    (route) => {
      if (route.request().method() === "PUT") saved = true;
      return route.fallback();
    },
  );
  await page.goto(start);
}

