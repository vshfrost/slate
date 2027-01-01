import type { Page } from "@playwright/test";

import { catalogTitle, mockCatalog, mockCatalogPosters, openBoard, searchField, searchScreen } from "./support/search";
import { expect, test } from "./support/test";

// Екран пошуку `/search` (SL-240): адреса, вхід із меню й клавіатури, порожнє поле, картки збігів.

const POSTER = "https://image.tmdb.org/t/p/w500/dune.jpg";

const menu = (page: Page) => page.getByRole("navigation", { name: "Меню" });
const option = (page: Page, name: RegExp | string) => searchScreen(page).getByRole("option", { name });

test.describe("адреса /search", () => {
  test("«Пошук» у меню веде на /search, поле в фокусі", async ({ page }) => {
    await openBoard(page);
    await menu(page).getByRole("link", { name: "Пошук", exact: true }).click();
    await expect(page).toHaveURL("/search");
    await expect(searchScreen(page)).toBeVisible();
    await expect(searchField(page)).toBeFocused();
  });

  for (const [name, combo] of [["⌘K", "Meta+K"], ["Ctrl+K", "Control+K"], ["/", "/"]] as const) {
    test(`${name} із колекції відкриває /search`, async ({ page }) => {
      await openBoard(page);
      await page.keyboard.press(combo);
      await expect(page).toHaveURL("/search");
      await expect(searchField(page)).toBeFocused();
    });
  }

  test("оновлення сторінки на /search: екран на місці, поле порожнє", async ({ page }) => {
    await page.goto("/search");
    await expect(searchField(page)).toBeFocused();
    await page.reload();
    await expect(searchScreen(page)).toBeVisible();
    await expect(searchField(page)).toHaveValue("");
  });

  test("Esc і «Закрити» повертають у колекцію", async ({ page }) => {
    await openBoard(page);
    await page.keyboard.press("Control+K");
    await expect(searchField(page)).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(page).toHaveURL("/");
    await page.keyboard.press("Control+K");
    await expect(searchField(page)).toBeFocused();
    await searchScreen(page).getByRole("button", { name: "Закрити" }).click();
    await expect(page).toHaveURL("/");
  });

  test("меню позначає «Пошук» поточним розділом", async ({ page }) => {
    await page.goto("/search");
    await expect(menu(page).locator('[aria-current="page"]')).toHaveAccessibleName("Пошук");
  });
});

test.describe("порожнє поле", () => {
  test("підказка й «Відкрити .torrent-файл», що веде на /add; інших кнопок і прикладів нема", async ({ page }) => {
    await page.goto("/search");
    await expect(searchScreen(page).getByText("Знайди фільм або серіал", { exact: true })).toBeVisible();
    await expect(searchScreen(page).getByRole("button")).toHaveText(["esc", "Відкрити .torrent-файл"]);
    await expect(searchScreen(page).getByRole("option")).toHaveCount(0);
    await expect(searchScreen(page).getByRole("link")).toHaveCount(0);
    await searchScreen(page).getByRole("button", { name: "Відкрити .torrent-файл" }).click();
    await expect(page).toHaveURL("/add");
  });
});

test.describe("картки збігів", () => {
  async function open(page: Page, items = [catalogTitle(22, "movie", "Дюна", 2021, { poster: POSTER })], season: number | null = null) {
    await mockCatalogPosters(page);
    await mockCatalog(page, items, season);
    await page.goto("/search");
    await searchField(page).fill("Дюна");
    await expect(searchScreen(page).getByRole("option").first()).toBeVisible();
  }

  test("фільм: постер, назва, «рік · Фільм»", async ({ page }) => {
    await open(page);
    await expect(option(page, /Дюна/).locator("img")).toHaveAttribute("src", POSTER);
    await expect(option(page, /Дюна/).getByText("Дюна", { exact: true })).toBeVisible();
    await expect(option(page, /Дюна/).getByText("2021 · Фільм", { exact: true })).toBeVisible();
  });

  test("без постера — «Без постера»", async ({ page }) => {
    await open(page, [catalogTitle(22, "movie", "Дюна", 2021)]);
    await expect(option(page, /Дюна/).getByRole("img", { name: "Без постера" })).toBeVisible();
  });

  for (const [count, word] of [[1, "1 сезон"], [3, "3 сезони"], [5, "5 сезонів"], [11, "11 сезонів"], [21, "21 сезон"], [145, "145 сезонів"]] as const) {
    test(`серіал із ${String(count)} сезонами: «${word}»`, async ({ page }) => {
      await open(page, [catalogTitle(50, "tv", "Архів", 1990, { seasons: count })]);
      await expect(option(page, /Архів/).getByText(`1990 · Серіал · ${word}`, { exact: true })).toBeVisible();
    });
  }

  test("серіал без відомої кількості сезонів: лише «рік · Серіал»", async ({ page }) => {
    await open(page, [catalogTitle(50, "tv", "Архів", 1990)]);
    await expect(option(page, /Архів/).getByText("1990 · Серіал", { exact: true })).toBeVisible();
  });

  test("номер сезону в запиті: серіал показує «Сезон 67», а не кількість, фільм сезону не має", async ({ page }) => {
    await open(page, [catalogTitle(50, "tv", "Архів", 1990, { seasons: 145 }), catalogTitle(22, "movie", "Архів", 2021)], 67);
    await expect(option(page, /Архів.*1990/).getByText("1990 · Серіал · Сезон 67", { exact: true })).toBeVisible();
    await expect(option(page, /Архів.*2021/).getByText("2021 · Фільм", { exact: true })).toBeVisible();
  });

  test("«У колекції» й «Автопошук» — позначками; без них позначок нема", async ({ page }) => {
    await open(page, [
      catalogTitle(1, "movie", "Один", 2001, { in_collection: true }),
      catalogTitle(2, "movie", "Два", 2002, { in_waitlist: true }),
      catalogTitle(3, "movie", "Три", 2003, { in_collection: true, in_waitlist: true }),
      catalogTitle(4, "movie", "Чотири", 2004),
    ]);
    await expect(option(page, /Один/)).toContainText("У колекції");
    await expect(option(page, /Один/)).not.toContainText("Автопошук");
    await expect(option(page, /Два/)).toContainText("Автопошук");
    await expect(option(page, /Два/)).not.toContainText("У колекції");
    await expect(option(page, /Три/)).toContainText("У колекції");
    await expect(option(page, /Три/)).toContainText("Автопошук");
    await expect(option(page, /Чотири/).getByText(/У колекції|Автопошук/)).toHaveCount(0);
  });

  test("до 10 збігів: усі десять у ряду", async ({ page }) => {
    const ten = Array.from({ length: 10 }, (_, index) => catalogTitle(100 + index, "movie", `Фільм ${String(index + 1)}`, 2000 + index));
    await open(page, ten);
    await expect(searchScreen(page).getByRole("option")).toHaveCount(10);
    await expect(searchScreen(page).getByText("Збігів — 10", { exact: false })).toBeVisible();
  });
});
