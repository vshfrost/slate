import type { Page } from "@playwright/test";

import { stopClock } from "./support/page";
import { expect, mockGet, test, type Reply } from "./support/test";
import { cardOf, mockPlay } from "./support/title";
import { item, items, mockWall, wallLinks } from "./support/wall";

// Основа нового вигляду: меню вгорі праворуч на кожній сторінці, поточний розділ, «Головна», адреси, повернення з картки.

const NOT_FOUND: Reply = { status: 404, json: { code: "not_found" } };

const MENU = ["Пошук", "Головна", "Додати роздачу", "Лист очікування", "Сповіщення", "Кабінет"] as const;

// Адреса, розділ меню, що її позначає, і заголовок розділу.
const ADDRESSES: [string, (typeof MENU)[number], string, (page: Page) => Promise<unknown>][] = [
  ["/", "Головна", "Тайтли", (page) => mockWall(page, [])],
  ["/title/7", "Головна", "Тайтл", (page) => mockGet(page, "/board/titles/7", NOT_FOUND)],
  ["/search/abc", "Пошук", "Пошук у мережі", (page) => mockGet(page, "/board/searches/abc", NOT_FOUND)],
  ["/wait", "Лист очікування", "Лист очікування", (page) => mockGet(page, "/board/waitlist", { json: { items: [] } })],
  ["/account", "Кабінет", "Кабінет", (page) => mockGet(page, "/board/account", NOT_FOUND)],
];

const menu = (page: Page) => page.getByRole("navigation", { name: "Меню" });
const keys = (page: Page) => menu(page).locator("a, button");
const heading = (page: Page, name: string) => page.getByRole("heading", { level: 1, name, exact: true });
const current = (page: Page) => menu(page).locator('[aria-current="page"]');

test.describe("меню на кожній сторінці", () => {
  for (const [path, section, title, mock] of ADDRESSES) {
    test(`${path}: шість пунктів по порядку, вгорі праворуч, позначено «${section}»`, async ({ page }) => {
      await page.setViewportSize({ width: 1440, height: 900 });
      await mock(page);
      await page.goto(path);
      await expect(heading(page, title)).toBeVisible();
      await expect(keys(page)).toHaveCount(MENU.length);
      expect(await keys(page).evaluateAll((nodes) => nodes.map((node) => node.getAttribute("aria-label")?.replace(/, нових: \d+$/, "")))).toEqual([...MENU]);
      await expect(current(page)).toHaveCount(1);
      await expect(current(page)).toHaveAccessibleName(section);
      // Горизонтальна смуга в правому верхньому куті: усі клавіші в один ряд і в межах верхньої чверті.
      const boxes = await keys(page).evaluateAll((nodes) => nodes.map((node) => node.getBoundingClientRect().toJSON() as DOMRect));
      expect(new Set(boxes.map((box) => Math.round(box.top))).size).toBe(1);
      for (const box of boxes) {
        expect(box.top).toBeLessThan(120);
        expect(box.right).toBeLessThanOrEqual(1440);
        expect(box.left).toBeGreaterThan(1440 / 2);
      }
    });
  }

  test("невідома адреса: меню є, поточного розділу нема", async ({ page }) => {
    await page.goto("/nothing/here");
    await expect(keys(page)).toHaveCount(MENU.length);
    await expect(current(page)).toHaveCount(0);
  });
});

test.describe("«Головна»", () => {
  for (const [path, , title, mock] of ADDRESSES.filter(([address]) => address !== "/")) {
    test(`з ${path} відкриває стіну`, async ({ page }) => {
      await mock(page);
      await mockWall(page, items(3));
      await page.goto(path);
      await expect(heading(page, title)).toBeVisible();
      await menu(page).getByRole("link", { name: "Головна", exact: true }).click();
      await expect(page).toHaveURL("/");
      await expect(heading(page, "Тайтли")).toBeVisible();
      await expect(wallLinks(page)).toHaveCount(3);
    });
  }
});

test.describe("повернення з картки", () => {
  test("Головна на картці закриває її й показує стіну", async ({ page }) => {
    await stopClock(page);
    await mockWall(page, [item(1, { id: "t1", title: "Дюна" })]);
    const card = cardOf();
    await mockGet(page, "/board/titles/t1", { json: card });
    await mockPlay(page, card);
    await page.goto("/title/t1");
    await expect(page.getByRole("heading", { level: 1, name: "Дюна" })).toBeVisible();
    await menu(page).getByRole("link", { name: "Головна" }).click();
    await expect(page).toHaveURL("/");
    await expect(wallLinks(page)).toHaveCount(1);
  });
});

