import type { Page } from "@playwright/test";

import { stopClock } from "./support/page";
import { expect, mockGet, test, type Reply } from "./support/test";
import { cardOf, mockPlay } from "./support/title";
import { openImport } from "./support/torrent";
import { item, items, mockWall, wallLinks } from "./support/wall";

// Поведінка, що вже трималась до нової основи (тести пройшли б і до коду): адреси, повернення з картки,
// зменшення руху, вікно пошуку без прокручування вбік, назви кнопок.

const NOT_FOUND: Reply = { status: 404, json: { code: "not_found" } };
const SIZES = [
  { width: 834, height: 1194 },
  { width: 1194, height: 834 },
  { width: 1440, height: 900 },
  { width: 2560, height: 1440 },
];
const ADDRESSES: [string, string, (page: Page) => Promise<unknown>][] = [
  ["/", "Колекція", (page) => mockWall(page, [])],
  ["/title/7", "Тайтл", (page) => mockGet(page, "/board/titles/7", NOT_FOUND)],
  ["/search/abc", "Пошук у мережі", (page) => mockGet(page, "/board/searches/abc", NOT_FOUND)],
  ["/wait", "Лист очікування", (page) => mockGet(page, "/board/waitlist", { json: { items: [] } })],
  ["/settings/status", "Кабінет", (page) => mockGet(page, "/board/account", NOT_FOUND)],
];
const menu = (page: Page) => page.getByRole("navigation", { name: "Меню" });
const keys = (page: Page) => menu(page).locator("a, button");
const heading = (page: Page, name: string) => page.getByRole("heading", { level: 1, name, exact: true });

test.describe("адреси", () => {
  for (const [path, title, mock] of ADDRESSES) {
    test(`${path}: оновлення сторінки лишає той самий розділ`, async ({ page }) => {
      await mock(page);
      await page.goto(path);
      await expect(heading(page, title)).toBeVisible();
      await page.reload();
      await expect(heading(page, title)).toBeVisible();
      await expect(page).toHaveURL(path);
    });
  }

  test("«Назад» і «Вперед» ходять по розділах у тому ж порядку", async ({ page }) => {
    await mockWall(page, []);
    await mockGet(page, "/board/waitlist", { json: { items: [] } });
    await mockGet(page, "/board/account", NOT_FOUND);
    await page.goto("/");
    await menu(page).getByRole("link", { name: "Автопошук" }).click();
    await expect(heading(page, "Лист очікування")).toBeVisible();
    await menu(page).getByRole("link", { name: "Налаштування" }).click();
    await expect(heading(page, "Кабінет")).toBeVisible();
    await page.goBack();
    await expect(page).toHaveURL("/wait");
    await expect(heading(page, "Лист очікування")).toBeVisible();
    await page.goBack();
    await expect(page).toHaveURL("/");
    await expect(heading(page, "Колекція")).toBeVisible();
    await page.goForward();
    await expect(page).toHaveURL("/wait");
  });
});


test.describe("повернення з картки", () => {
  test("стіна лишається на тій самій позиції, фокус на картці, з якої відкрили", async ({ page }) => {
    await stopClock(page);
    const all = items(24).map((one) => item(Number(one.id.slice(1)), { available: true }));
    await mockWall(page, all);
    for (const one of all) {
      const card = cardOf({ id: one.id, title: one.title });
      await mockGet(page, `/board/titles/${one.id}`, { json: card });
      await mockPlay(page, card);
    }
    await page.goto("/");
    await expect(wallLinks(page).first()).toBeVisible();
    const target = wallLinks(page).nth(10);
    await target.scrollIntoViewIfNeeded();
    await page.evaluate(() => { window.scrollBy(0, 40); });
    const before = await page.evaluate(() => window.scrollY);
    expect(before).toBeGreaterThan(200);
    await target.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("region", { name: "Картка тайтла" })).toBeVisible();
    await page.getByRole("region", { name: "Картка тайтла" }).getByRole("button", { name: "Закрити" }).click();
    await expect(page.getByRole("region", { name: "Картка тайтла" })).toHaveCount(0);
    await expect(page).toHaveURL("/");
    expect(Math.abs((await page.evaluate(() => window.scrollY)) - before)).toBeLessThanOrEqual(1);
    await expect(wallLinks(page).nth(10)).toBeFocused();
  });

});

test.describe("зменшення руху", () => {
  test("відкрите вікно меню з анімацією не рухається: анімацій і переходів нема", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await mockWall(page, []);
    await page.goto("/");
    await menu(page).getByRole("link", { name: "Пошук", exact: true }).click();
    await expect(page.getByRole("region", { name: "Пошук" })).toBeVisible();
    expect(await page.evaluate(() => document.getAnimations().length)).toBe(0);
    const durations = await keys(page).evaluateAll((nodes) => nodes.map((node) => getComputedStyle(node).transitionDuration));
    expect(durations.every((value) => value.split(",").every((part) => parseFloat(part) === 0))).toBe(true);
  });
});

test.describe("вікно пошуку й назви кнопок", () => {
  for (const size of SIZES) {
    test(`${String(size.width)}×${String(size.height)}: вікно пошуку теж без прокручування вбік`, async ({ page }) => {
      await page.setViewportSize(size);
      await mockWall(page, items(6));
      await page.goto("/");
      await menu(page).getByRole("link", { name: "Пошук", exact: true }).click();
      await expect(page.getByRole("region", { name: "Пошук" })).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
    });
  }

  test("усі кнопки без видимого тексту мають назву", async ({ page }) => {
    await mockWall(page, items(2));
    await page.goto("/");
    await openImport(page);
    const unnamed = await page.evaluate(() =>
      [...document.querySelectorAll<HTMLElement>("button, a[href]")]
        .filter((node) => node.textContent.trim() === "" && !node.getAttribute("aria-label") && !node.getAttribute("aria-labelledby") && !node.querySelector("img[alt]:not([alt=''])"))
        .map((node) => node.outerHTML.slice(0, 80)),
    );
    expect(unnamed).toEqual([]);
  });
});
