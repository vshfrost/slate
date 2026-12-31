import type { Page } from "@playwright/test";

import { mockCatalogPosters, searchView } from "./support/search";
import { expect, mockGet, test } from "./support/test";

// Сторінка вибраного тайтла до відповіді трекерів: постер, назва, «рік · Фільм» і «Шукаю в мережі…».

const SEARCH = "/board/searches/abc";
const POSTER = "https://image.tmdb.org/t/p/w500/dune.jpg";

const results = (page: Page) => page.getByRole("dialog", { name: "Дюна" });

async function openSearching(page: Page, poster: string | null): Promise<void> {
  await mockCatalogPosters(page);
  await mockGet(page, SEARCH, {
    json: searchView({ title: "Дюна", year: 2021, poster, tmdb_id: 22, status: "searching", checked: 0, total: 0 }),
  });
  await page.goto("/search/abc");
  await expect(results(page)).toBeVisible();
}

test.describe("вибраний тайтл, пошук іде", () => {
  test("видно постер, назву, «рік · Фільм» і «Шукаю в мережі…»", async ({ page }) => {
    await openSearching(page, POSTER);
    await expect(results(page).locator("img").first()).toHaveAttribute("src", POSTER);
    await expect(results(page).getByRole("heading", { name: "Дюна" })).toBeVisible();
    await expect(results(page).getByText("2021 · Фільм", { exact: true })).toBeVisible();
    await expect(results(page).getByText("Шукаю в мережі…")).toBeVisible();
  });

  test("постера нема — «Без постера», решта даних на місці", async ({ page }) => {
    await openSearching(page, null);
    await expect(results(page).getByRole("img", { name: "Без постера" })).toBeVisible();
    await expect(results(page).getByText("2021 · Фільм", { exact: true })).toBeVisible();
    await expect(results(page).getByText("Шукаю в мережі…")).toBeVisible();
  });
});
