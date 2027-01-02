import type { Locator, Page } from "@playwright/test";

import type { Settings } from "../../../src/account/types";
import { openCabinet, openSettings, SETTINGS, settingsForm } from "./account";
import { expect } from "./test";

// Помічники вигляду налаштувань кабінету за макетом docs/web-board (розділ «Кабінет»): обчислені стилі при 1440×900, допуск ±2 px.

export const SIZES = [
  { width: 834, height: 1194 },
  { width: 1194, height: 834 },
  { width: 1440, height: 900 },
  { width: 2560, height: 1440 },
];

export const SECTION_NAMES = ["Мови пошуку", "Якість відтворення", "Ліміти завантажень", "Розклад перевірок", "Трекери", "Сервіси"];

export const WHITE = "rgb(255, 255, 255)";
export const GREY = "rgb(147, 145, 157)";
export const LEAD = "rgb(179, 177, 188)";

export const css = (locator: Locator, names: string[]): Promise<Record<string, string>> =>
  locator.evaluate((node, props) => {
    const style = getComputedStyle(node);
    return Object.fromEntries(props.map((name) => [name, style.getPropertyValue(name)]));
  }, names);

export const px = (value: string | undefined): number => parseFloat(value ?? "NaN");

export function near(actual: number, expected: number, tolerance = 2): void {
  if (Math.abs(actual - expected) > tolerance) throw new Error(`${String(actual)} не в межах ${String(expected)} ± ${String(tolerance)}`);
}

export const alpha = (color: string | undefined): number => {
  const parts = /rgba?\(([^)]+)\)/.exec(color ?? "")?.[1]?.split(",").map((part) => parseFloat(part)) ?? [];
  return parts[3] ?? 1;
};

export const box = async (locator: Locator) => {
  const found = await locator.boundingBox();
  if (found === null) throw new Error("елемента нема на сторінці");
  return found;
};

// Налаштування відкритого розділу; `patch` міняє збережені значення, `trackers` — перелік трекерів Prowlarr.
export async function openSection(page: Page, section: string, options: { patch?: Partial<Settings>; trackers?: string[] | null } = {}): Promise<void> {
  const { patch = {}, trackers } = options;
  const data = settingsForm({ settings: { ...SETTINGS, ...patch }, ...(trackers === undefined ? {} : { trackers }) });
  await openCabinet(page, { form: { reads: [{ json: data }] } });
  await openSettings(page, section);
  await page.mouse.move(0, 0);
}

// Вміст відкритого розділу: область, названа його заголовком.
export const content = (page: Page, section: string): Locator => page.getByRole("region", { name: section, exact: true });

// Вміст розділу, коли він показаний: без цього тест падав би на таймауті пошуку елемента, а не на перевірці.
export async function shown(page: Page, section: string): Promise<Locator> {
  const body = content(page, section);
  await expect(body).toBeVisible();
  return body;
}
