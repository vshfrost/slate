import type { Page } from "@playwright/test";

import { bell, mockNotices, notice, noticesWindow } from "./support/notices";
import { rendered, stopClock } from "./support/page";
import { card, mockWaitlist } from "./support/return";
import { expect, mockGet, test } from "./support/test";
import { cardOf } from "./support/title";
import { item, mockWall, wallLinks } from "./support/wall";

// «Закрити», Esc і «Назад» браузера з картки — один і той самий крок.

type Way = [string, (page: Page) => Promise<unknown>];
const CLOSE: Way = ["«Закрити»", (page) => card(page).getByRole("button", { name: "Закрити" }).click()];
const ESCAPE: Way = ["Esc", (page) => page.keyboard.press("Escape")];
const BACK: Way = ["«Назад» браузера", (page) => page.goBack()];

const title = (page: Page, name: string) => card(page).getByRole("heading", { level: 1, name, exact: true });

async function mockCard(page: Page, id: string, name: string): Promise<void> {
  await mockGet(page, `/board/titles/${id}`, { json: cardOf({ id, title: name, available: false }) });
}

// Відкриває картку зі сповіщення: так вона відкривається з будь-якого екрана.
async function openFromNotice(page: Page, name: string): Promise<void> {
  await bell(page).click();
  await noticesWindow(page).locator(".notice-link").filter({ hasText: name }).click();
  await expect(title(page, name)).toBeVisible();
}

async function mockBoard(page: Page): Promise<void> {
  await stopClock(page);
  await mockWall(page, []);
  await mockNotices(page, [
    notice({ id: "n1", text: "Дюна", unread: false, link: { kind: "title", id: "t1" } }),
    notice({ id: "n2", text: "Прибуття", unread: false, link: { kind: "title", id: "t2" } }),
  ]);
  await mockCard(page, "t1", "Дюна");
  await mockCard(page, "t2", "Прибуття");
}

// Esc, який не відпускають: перший натиск і автоповтори. `first` — чекає на крок першого натиску.
async function holdEscape(page: Page, first: () => Promise<unknown>): Promise<void> {
  await page.keyboard.down("Escape");
  await first();
  await page.keyboard.down("Escape");
  await page.keyboard.down("Escape");
  await page.keyboard.up("Escape");
  await rendered(page);
  await rendered(page);
}

test.describe("картку відкрито з колекції", () => {
  for (const [name, leave] of [CLOSE, ESCAPE, BACK]) {
    test(`${name}: крок назад у колекцію, фокус на постері`, async ({ page }) => {
      await stopClock(page);
      await mockWall(page, [item(1, { id: "t1", title: "Дюна" })]);
      await mockCard(page, "t1", "Дюна");
      await page.goto("/");
      await wallLinks(page).click();
      await expect(title(page, "Дюна")).toBeVisible();
      await leave(page);
      await expect(card(page)).toHaveCount(0);
      await expect(page).toHaveURL("/");
      await expect(wallLinks(page)).toBeFocused();
      // Саме крок назад, а не нова адреса: «Вперед» повертає картку.
      await page.goForward();
      await expect(title(page, "Дюна")).toBeVisible();
    });
  }
});

test.describe("картку відкрито з іншого екрана", () => {
  for (const [name, leave] of [CLOSE, ESCAPE, BACK]) {
    test(`${name}: веде на той екран`, async ({ page }) => {
      await mockBoard(page);
      await mockWaitlist(page);
      await page.goto("/wait");
      await openFromNotice(page, "Дюна");
      await leave(page);
      await expect(page).toHaveURL("/wait");
      await expect(card(page)).toHaveCount(0);
    });
  }
});

test.describe("утримання Esc — один крок", () => {
  test("картка поверх картки → лише на попередню", async ({ page }) => {
    await mockBoard(page);
    await mockWaitlist(page);
    await page.goto("/wait");
    await openFromNotice(page, "Дюна");
    await openFromNotice(page, "Прибуття");
    await holdEscape(page, () => expect(title(page, "Дюна")).toBeVisible());
    await expect(page).toHaveURL("/title/t1");
    await expect(title(page, "Дюна")).toBeVisible();
  });

  test("картка з пошуку → пошук лишається відкритим", async ({ page }) => {
    await mockBoard(page);
    await mockGet(page, "/board/searches/abc", { status: 404, json: { code: "not_found" } });
    await page.goto("/search/abc");
    await openFromNotice(page, "Дюна");
    await holdEscape(page, () => expect(card(page)).toHaveCount(0));
    await expect(page).toHaveURL("/search/abc");
  });

  test("вікно над карткою → закрите лише вікно", async ({ page }) => {
    await mockBoard(page);
    await page.goto("/title/t1");
    await card(page).getByRole("button", { name: "Інша роздача" }).click();
    const window = page.getByRole("dialog", { name: "Інша роздача" });
    await expect(window).toBeVisible();
    await holdEscape(page, () => expect(window).toHaveCount(0));
    await expect(page).toHaveURL("/title/t1");
    await expect(title(page, "Дюна")).toBeVisible();
  });
});

test.describe("картку відкрито за прямим посиланням", () => {
  for (const [name, leave] of [CLOSE, ESCAPE]) {
    test(`${name}: веде в колекцію`, async ({ page }) => {
      await stopClock(page);
      await mockWall(page, [item(1, { id: "t1", title: "Дюна" })]);
      await mockCard(page, "t1", "Дюна");
      await page.goto("/title/t1");
      await expect(title(page, "Дюна")).toBeVisible();
      await leave(page);
      await expect(page).toHaveURL("/");
      await expect(wallLinks(page)).toHaveCount(1);
    });
  }
});

test("вікно над карткою: Esc закриває лише вікно", async ({ page }) => {
  await mockBoard(page);
  await page.goto("/title/t1");
  await card(page).getByRole("button", { name: "Інша роздача" }).click();
  const window = page.getByRole("dialog", { name: "Інша роздача" });
  await expect(window).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(window).toHaveCount(0);
  await rendered(page);
  await expect(page).toHaveURL("/title/t1");
  await expect(title(page, "Дюна")).toBeVisible();
});

test("у колекції Esc нічого не змінює", async ({ page }) => {
  await stopClock(page);
  await mockWall(page, [item(1, { title: "Дюна" })]);
  await page.goto("/");
  await wallLinks(page).focus();
  await page.keyboard.press("Escape");
  await rendered(page);
  await expect(page).toHaveURL("/");
  await expect(wallLinks(page)).toBeFocused();
  await expect(page.getByRole("dialog")).toHaveCount(0);
});
