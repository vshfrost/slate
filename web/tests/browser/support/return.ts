import type { Locator, Page } from "@playwright/test";

import { rendered } from "./page";
import { expect, mockGet } from "./test";
import { wallLinks } from "./wall";

// Помічники тестів повернення: куди й звідки людина йде і де вона була.

export const card = (page: Page): Locator => page.getByRole("region", { name: "Картка тайтла" });

export const menuLink = (page: Page, name: string): Locator => page.getByRole("navigation", { name: "Меню" }).getByRole("link", { name, exact: true });

export const mockWaitlist = (page: Page) => mockGet(page, "/board/waitlist", { json: { items: [], languages: [] } });

// Іде в «Лист очікування» з меню й чекає, доки він відкриється.
export async function toWaitlist(page: Page): Promise<void> {
  await menuLink(page, "Лист очікування").click();
  await expect(page.getByRole("heading", { level: 1, name: "Лист очікування" })).toBeVisible();
}

export const scrolled = (page: Page): Promise<number> => page.evaluate(() => window.scrollY);

// Колекція, прокручена в межах третьої порції (вікно 1024×600, у списку понад 72 тайтли). Повертає прокрутку.
export async function toThirdPart(page: Page): Promise<number> {
  await expect(wallLinks(page)).toHaveCount(24);
  for (const count of [48, 72]) {
    await page.evaluate(() => { window.scrollTo(0, document.documentElement.scrollHeight); });
    await expect(wallLinks(page)).toHaveCount(count);
  }
  await page.evaluate(() => { window.scrollTo(0, 5000); });
  const place = await scrolled(page);
  expect(place).toBe(5000);
  return place;
}

// Прокрутка та сама, що була (±2 px).
export async function expectScroll(page: Page, place: number): Promise<void> {
  await expect.poll(async () => Math.abs((await scrolled(page)) - place)).toBeLessThanOrEqual(2);
}

// Прокрутка елемента, що гортається сам (`scrollTop` чи `scrollLeft`).
export const offsetOf = (part: Locator, side: "scrollTop" | "scrollLeft" = "scrollTop"): Promise<number> =>
  part.evaluate((node, key) => node[key], side);

export async function expectOffset(part: Locator, place: number, side: "scrollTop" | "scrollLeft" = "scrollTop"): Promise<void> {
  await expect.poll(async () => Math.abs((await offsetOf(part, side)) - place)).toBeLessThanOrEqual(2);
}

// Esc, який не відпускають: перший натиск і автоповтори. `first` — чекає на крок першого натиску.
export async function holdEscape(page: Page, first: () => Promise<unknown>): Promise<void> {
  await page.keyboard.down("Escape");
  await first();
  await page.keyboard.down("Escape");
  await page.keyboard.down("Escape");
  await page.keyboard.up("Escape");
  await rendered(page);
  await rendered(page);
}
