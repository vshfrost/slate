import type { Locator, Page } from "@playwright/test";

import { advised, GB, mockCatalogPosters, row, searchView, type Found, type Version } from "./search";
import { expect, mockGet } from "./test";
import { mockWall } from "./wall";

// Екран версій `/search/abc`: шапка, «Рекомендуємо», «Інші версії», підвал.

export const SEARCH = "/board/searches/abc";
export const sheet = (page: Page): Locator => page.getByRole("dialog", { name: /Дюна|Архів/ });
export const recommended = (page: Page): Locator => sheet(page).getByRole("region", { name: "Рекомендуємо" });
export const others = (page: Page): Locator => sheet(page).getByRole("group", { name: "Інші версії" });
export const foldButton = (page: Page, name: RegExp | string): Locator => sheet(page).getByRole("button", { name });
// Версія в «Інших версіях» чи «Усіх версіях»: `aria-label` — «якість · джерело».
export const line = (page: Page, name: string): Locator => sheet(page).getByRole("listitem", { name, exact: true });

// Дві версії фільму: 4K стрімиться (рекомендація), 1080p — завантаження.
export const fourK = row(1, "4K Dolby Vision", "WEB-DL", {
  mark: "stream",
  action: "stream",
  languages: ["uk", "en"],
  size: 24 * GB,
  have_mbps: 142,
  need_mbps: 38,
  facts: {
    video: { codec: "HEVC", width: 3840, height: 2160, hdr: "Dolby Vision" },
    audio: [
      { language: "uk", title: null, channels: 6, state: "confirmed" },
      { language: "en", title: null, channels: 6, state: "confirmed" },
    ],
    subtitles: [{ language: "uk", format: "srt" }],
  },
});
export const fullHd = row(2, "1080p", "BDRip", {
  mark: "download",
  action: "download",
  reason: "скачати ~5 год",
  have_mbps: 9,
  need_mbps: 17.9,
  size: 12 * GB,
});
export const SPEED_OK = "Можна дивитися без повного завантаження, швидкість 3,7× від потрібної.";

export const READY: Found = searchView({
  versions: [fourK, fullHd],
  recommendation: advised(1, "stream", SPEED_OK),
});

export const series = (patch: Partial<Found> = {}): Found =>
  searchView({ title: "Архів", query: "Архів", year: 1990, kind: "tv", tmdb_id: 33, season: 2, ...patch });

export async function openVersions(page: Page, view: Found = READY): Promise<void> {
  await mockWall(page, []);
  await mockCatalogPosters(page);
  await mockGet(page, SEARCH, { json: view });
  await page.goto("/search/abc");
  await expect(sheet(page)).toBeVisible();
}

export const withVersions = (versions: Version[], recommendation: Found["recommendation"], patch: Partial<Found> = {}): Found =>
  searchView({ versions, recommendation, ...patch });

// Натискає кнопку чи посилання: спершу перевіряє, що воно є, щоб відсутність падала на `expect`, а не на очікуванні кліку.
export async function press(target: Locator): Promise<void> {
  await expect(target).toBeVisible();
  await target.click();
}

export async function pressTwice(target: Locator): Promise<void> {
  await expect(target).toBeVisible();
  await target.dblclick();
}
