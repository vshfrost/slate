import type { Locator, Page } from "@playwright/test";

import type { WallItem } from "../../../src/api";
import { expect } from "./test";
import { item, mockWall, wallPart } from "./wall";

// Помічники тестів фільтрів колекції.

export const quick = (page: Page, name: string): Locator => page.getByRole("group", { name: "Швидкі фільтри" }).getByRole("button", { name, exact: true });
export const filtersButton = (page: Page): Locator => page.getByRole("button", { name: /^Фільтри/ });
export const sortBox = (page: Page): Locator => page.getByLabel("Порядок");
export const panel = (page: Page): Locator => page.getByRole("region", { name: "Фільтри" });

// Вибирає швидкий фільтр: спершу перевіряє, що він є.
export async function pressQuick(page: Page, name: string): Promise<void> {
  await expect(quick(page, name)).toBeVisible();
  await quick(page, name).click();
}

export async function openPanel(page: Page): Promise<Locator> {
  await expect(filtersButton(page)).toBeVisible();
  await filtersButton(page).click();
  await expect(panel(page)).toBeVisible();
  return panel(page);
}

// Тайтли з іменами за фільтром у запиті: `pick` повертає, що віддати на ці параметри.
export async function mockFiltered(page: Page, pick: (params: URLSearchParams) => WallItem[]): Promise<URL[]> {
  return mockWall(page, (url) => wallPart(url, pick(url.searchParams)));
}

export const named = (...titles: string[]): WallItem[] => titles.map((title, n) => item(n + 1, { title, id: `n-${title}` }));

// Параметри останнього запиту стіни без `limit` і `offset`.
export function lastFilters(requests: URL[]): Record<string, string> {
  const params = new URLSearchParams(requests[requests.length - 1]?.search);
  params.delete("limit");
  params.delete("offset");
  return Object.fromEntries(params);
}
