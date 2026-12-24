import type { Page } from "@playwright/test";

import type { Row, SearchView } from "../../../src/search/types";
import { expect, mockGet } from "./test";
import { mockWall } from "./wall";

export const GB = 1024 ** 3;

export const row = (n: number, quality: string, source: string, patch: Partial<Row> = {}): Row => ({
  n,
  mark: null,
  quality,
  source,
  badge: null,
  best_download: false,
  action: "stream",
  reason: "стрім",
  warning: null,
  have_mbps: 150,
  need_mbps: 17.9,
  size: 20 * GB,
  added: null,
  title: null,
  checked: true,
  ua: true,
  ...patch,
});

export const searchView = (patch: Partial<SearchView> = {}): SearchView => ({
  id: "abc",
  query: "Дюна",
  title: "Дюна: Частина друга",
  year: 2024,
  status: "ready",
  checked: 5,
  total: 5,
  message: null,
  notes: [],
  on_tv: null,
  groups: [],
  best_download: null,
  ...patch,
});

// Порожня стіна. Напис з'являється після відповіді API, тож обробники сторінки вже стоять.
export async function openBoard(page: Page): Promise<void> {
  await mockWall(page, []);
  // Введення в полі пошуку читає й лист очікування.
  await mockGet(page, "/board/waitlist", { json: { items: [] } });
  await page.goto("/");
  await expect(page.getByRole("status")).toHaveText("Тут поки нічого немає");
}
