import type { Page } from "@playwright/test";

import { spyFetch } from "./support/page";
import { catalogTitle, mockCatalog, mockSeasons, openBoard, searchField, searchScreen, searchView, seasonRows } from "./support/search";
import { seasonCell } from "./support/series";
import { bodies, expect, mockGet, mockSend, test } from "./support/test";

// Екран пошуку: порожні й збійні стани, повернення з версій, клавіатура.

const menu = (page: Page) => page.getByRole("navigation", { name: "Меню" });
const back = (page: Page) => menu(page).getByRole("button", { name: /Назад/ });
const option = (page: Page, name: RegExp | string) => searchScreen(page).getByRole("option", { name });
const textSearch = (page: Page) => searchScreen(page).getByRole("button", { name: "Шукати за текстом" });

const TEN = Array.from({ length: 10 }, (_, index) => catalogTitle(100 + index, "movie", `Дюна ${String(index + 1)}`, 2000 + index));

const catalogCalls = async (calls: () => Promise<{ path: string; search: string }[]>) =>
  (await calls()).filter((call) => call.path === "/board/catalog").map((call) => new URLSearchParams(call.search).get("query"));

async function startable(page: Page) {
  await mockGet(page, "/board/searches/abc", { json: searchView() });
  return mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "abc" } });
}

test.describe("нічого не знайдено", () => {
  test("каталог нічого не дав — «Збігів у каталозі немає» й «Шукати за текстом», що шле лише текст", async ({ page }) => {
    const sent = await startable(page);
    await mockCatalog(page, []);
    await openBoard(page);
    await page.keyboard.press("Control+K");
    await searchField(page).fill("Інтерстеллар");
    await expect(searchScreen(page).getByText("Збігів у каталозі немає")).toBeVisible();
    await textSearch(page).click();
    await expect(page).toHaveURL("/search/abc");
    expect(bodies(sent)).toEqual([{ query: "Інтерстеллар" }]);
  });

  test("каталог мовчить — текст помилки, «Шукати за текстом» і «Повторити»", async ({ page }) => {
    await mockCatalog(page, () => ({ status: 503, json: { code: "catalog_unavailable", message: "Каталог не відповідає. Спробуй пізніше." } }));
    await openBoard(page);
    await page.keyboard.press("Control+K");
    await searchField(page).fill("Дюна");
    await expect(searchScreen(page).getByRole("alert")).toContainText("Каталог не відповідає. Спробуй пізніше.");
    await expect(textSearch(page)).toBeVisible();
    await expect(searchScreen(page).getByRole("button", { name: "Повторити" })).toBeVisible();
  });
});

test.describe("повернення з версій", () => {
  async function openTen(page: Page) {
    await page.setViewportSize({ width: 1194, height: 834 });
    const sent = await startable(page);
    await mockCatalog(page, TEN);
    const calls = await spyFetch(page);
    await openBoard(page);
    await page.keyboard.press("Control+K");
    await searchField(page).fill("Дюна");
    await expect(searchScreen(page).getByRole("option")).toHaveCount(10);
    return { sent, calls };
  }

  test("той самий запит і вибраний збіг, каталог удруге не питали", async ({ page }) => {
    const { sent, calls } = await openTen(page);
    await page.keyboard.press("ArrowDown");
    await page.keyboard.press("ArrowDown");
    await expect(option(page, /Дюна 3/)).toHaveAttribute("aria-selected", "true");
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL("/search/abc");
    expect(bodies(sent)).toEqual([{ query: "Дюна 3", tmdb_id: 102, kind: "movie" }]);
    await back(page).click();
    await expect(page).toHaveURL("/search");
    await expect(searchField(page)).toHaveValue("Дюна");
    await expect(option(page, /Дюна 3/)).toHaveAttribute("aria-selected", "true");
    expect(await catalogCalls(calls)).toEqual(["Дюна"]);
  });

  test("прокрутка ряду збігів та сама (±2 px), вибраний збіг видно", async ({ page }) => {
    await openTen(page);
    await page.keyboard.press("ArrowUp");
    await expect(option(page, /Дюна 10/)).toHaveAttribute("aria-selected", "true");
    const list = searchScreen(page).getByRole("listbox", { name: "Тайтли" });
    const before = await list.evaluate((node) => node.scrollLeft);
    expect(before).toBeGreaterThan(0);
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL("/search/abc");
    await back(page).click();
    await expect(option(page, /Дюна 10/)).toBeInViewport();
    expect(Math.abs((await list.evaluate((node) => node.scrollLeft)) - before)).toBeLessThanOrEqual(2);
  });

  test("Esc із версій теж повертає до запиту", async ({ page }) => {
    await openTen(page);
    await page.keyboard.press("Enter");
    await expect(page.getByRole("dialog", { name: /Дюна/ })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page).toHaveURL("/search");
    await expect(searchField(page)).toHaveValue("Дюна");
  });

  test("«Дюна» → «Автопошук» у меню → назад: запит і збіг на місці", async ({ page }) => {
    await openTen(page);
    await mockGet(page, "/board/waitlist", { json: { items: [] } });
    await page.keyboard.press("ArrowDown");
    await menu(page).getByRole("link", { name: "Автопошук" }).click();
    await expect(page).toHaveURL("/wait");
    await back(page).click();
    await expect(searchField(page)).toHaveValue("Дюна");
    await expect(option(page, /Дюна 2/)).toHaveAttribute("aria-selected", "true");
  });

  test("«Архів S67» лишається текстом запиту після повернення, навіть коли сезон на версіях перемкнули", async ({ page }) => {
    await mockSeasons(page, seasonRows(145));
    await mockCatalog(page, [catalogTitle(50, "tv", "Архів", 1990, { seasons: 145 })], 67);
    await mockGet(page, "/board/searches/abc", { json: searchView({ tmdb_id: 50, kind: "tv", season: 68 }) });
    await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "abc" } });
    await openBoard(page);
    await page.keyboard.press("Control+K");
    await searchField(page).fill("Архів S67");
    await expect(option(page, /Архів/)).toBeVisible();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL("/search/abc");
    await back(page).click();
    await expect(searchField(page)).toHaveValue("Архів S67");
    await expect(option(page, /Архів/)).toContainText("Сезон 67");
  });
});

test.describe("лише з клавіатури", () => {
  test("Ctrl+K, текст, стрілки вибирають, Enter відкриває вибраний збіг", async ({ page }) => {
    const sent = await startable(page);
    await mockCatalog(page, TEN);
    await openBoard(page);
    await page.keyboard.press("Control+K");
    await expect(searchField(page)).toBeFocused();
    await page.keyboard.type("Дюна");
    await expect(searchScreen(page).getByRole("option")).toHaveCount(10);
    await page.keyboard.press("ArrowDown");
    await page.keyboard.press("ArrowRight");
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL("/search/abc");
    expect(bodies(sent)).toEqual([{ query: "Дюна 3", tmdb_id: 102, kind: "movie" }]);
  });

  test("серіал: Enter на збігу, Enter у сітці — усе без миші", async ({ page }) => {
    const sent = await startable(page);
    await mockSeasons(page, seasonRows(3));
    await mockCatalog(page, [catalogTitle(50, "tv", "Архів", 1990, { seasons: 3 })]);
    await openBoard(page);
    await page.keyboard.press("Control+K");
    await expect(searchField(page)).toBeFocused();
    await page.keyboard.type("Архів");
    await expect(option(page, /Архів/)).toBeVisible();
    await page.keyboard.press("Enter");
    await expect(seasonCell(page, 3)).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL("/search/abc");
    expect(bodies(sent)).toEqual([{ query: "Архів", tmdb_id: 50, kind: "tv", season: 3 }]);
  });
});
