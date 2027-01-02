import type { Page } from "@playwright/test";

import { mockAccount, mockSettings, sectionLink } from "./support/account";
import { bell, mockNotices, noticesWindow } from "./support/notices";
import { stopClock } from "./support/page";
import { expectScroll, mockWaitlist, toThirdPart } from "./support/return";
import { expect, mockGet, test, type Reply } from "./support/test";
import { items, mockWall, wallLinks } from "./support/wall";

// Шестерня знає, звідки її відкрили: куди веде, як повертає, що пам'ятає. Розділи й адреси — settings-addresses.spec.ts.

test.use({ viewport: { width: 1024, height: 600 } });

const NOT_FOUND: Reply = { status: 404, json: { code: "not_found" } };
const menu = (page: Page) => page.getByRole("navigation", { name: "Меню" });
const gear = (page: Page) => menu(page).getByRole("link", { name: "Налаштування", exact: true });
const back = (page: Page) => menu(page).getByRole("button", { name: /^Назад/ });
const heading = (page: Page, name: string) => page.getByRole("heading", { level: 2, name, exact: true });

async function mockApi(page: Page): Promise<void> {
  await stopClock(page);
  await mockWall(page, items(100));
  await mockWaitlist(page);
  await mockAccount(page);
  await mockSettings(page);
}

// Звідки відкривають шестерню й куди вона веде.
const GEAR: [string, string, string, (page: Page) => Promise<unknown>][] = [
  ["колекція", "/", "/settings/languages", () => Promise.resolve()],
  ["пошук", "/search", "/settings/languages", () => Promise.resolve()],
  ["картка тайтла", "/title/7", "/settings/quality", (page) => mockGet(page, "/board/titles/7", NOT_FOUND)],
  ["версії пошуку", "/search/abc", "/settings/quality", (page) => mockGet(page, "/board/searches/abc", NOT_FOUND)],
  ["імпорт .torrent", "/add", "/settings/limits", () => Promise.resolve()],
  ["автопошук", "/wait", "/settings/schedule", () => Promise.resolve()],
];

test.describe("куди веде шестерня", () => {
  for (const [from, path, to] of GEAR) {
    test(`${from} (${path}) → ${to}`, async ({ page }) => {
      await mockApi(page);
      const [, , , mock] = GEAR.find(([name]) => name === from) ?? [];
      await mock?.(page);
      await page.goto(path);
      await expect(gear(page)).toHaveAttribute("href", to);
      await gear(page).click();
      await expect(page).toHaveURL(to);
      await expect(menu(page).locator('[aria-current="page"]')).toHaveAccessibleName("Налаштування");
    });
  }

  test("сповіщення → Сервіси", async ({ page }) => {
    await mockApi(page);
    await mockNotices(page, []);
    await page.goto("/");
    await bell(page).click();
    await expect(noticesWindow(page)).toBeVisible();
    await expect(gear(page)).toHaveAttribute("href", "/settings/services");
    await gear(page).click();
    await expect(page).toHaveURL("/settings/services");
    await expect(heading(page, "Сервіси")).toBeVisible();
  });
});

test.describe("зміна розділу й «Назад»", () => {
  test("розділи змінюють адресу, а «Назад» веде на початковий екран, а не на попередній розділ", async ({ page }) => {
    await mockApi(page);
    await page.goto("/search");
    await gear(page).click();
    for (const name of ["Ліміти завантажень", "Розклад перевірок", "Трекери", "Мови пошуку"]) await sectionLink(page, name).click();
    await expect(page).toHaveURL("/settings/languages");
    await back(page).click();
    await expect(page).toHaveURL("/search");
  });

  test("«Назад» браузера після зміни розділів теж веде на початковий екран", async ({ page }) => {
    await mockApi(page);
    await page.goto("/wait");
    await gear(page).click();
    await expect(page).toHaveURL("/settings/schedule");
    await sectionLink(page, "Сервіси").click();
    await sectionLink(page, "Якість відтворення").click();
    await page.goBack();
    await expect(page).toHaveURL("/wait");
  });

  test("Esc у налаштуваннях веде на початковий екран", async ({ page }) => {
    await mockApi(page);
    await page.goto("/add");
    await gear(page).click();
    await sectionLink(page, "Трекери").click();
    await page.keyboard.press("Escape");
    await expect(page).toHaveURL("/add");
  });

  test("шестерня в налаштуваннях теж повертає", async ({ page }) => {
    await mockApi(page);
    await page.goto("/search");
    await gear(page).click();
    await sectionLink(page, "Сервіси").click();
    await menu(page).getByRole("button", { name: "Налаштування", exact: true }).click();
    await expect(page).toHaveURL("/search");
  });

  test("«Стан системи» — крок, і «Назад» з нього повертає на розділ, звідки прийшли, а потім на початковий екран", async ({ page }) => {
    await mockApi(page);
    await page.goto("/search");
    await gear(page).click();
    await sectionLink(page, "Ліміти завантажень").click();
    await sectionLink(page, "Стан системи").click();
    await expect(page).toHaveURL("/settings/status");
    await back(page).click();
    await expect(page).toHaveURL("/settings/limits");
    await expect(heading(page, "Ліміти завантажень")).toBeVisible();
    await back(page).click();
    await expect(page).toHaveURL("/search");
  });

  test("з колекції: прокрутка після «Назад» та сама", async ({ page }) => {
    await mockApi(page);
    await page.goto("/");
    const place = await toThirdPart(page);
    await gear(page).click();
    await expect(page).toHaveURL("/settings/languages");
    await sectionLink(page, "Трекери").click();
    await back(page).click();
    await expect(wallLinks(page)).toHaveCount(72);
    await expectScroll(page, place);
  });

  test("після оновлення сторінки налаштувань «Назад» веде в колекцію", async ({ page }) => {
    await mockApi(page);
    await page.goto("/wait");
    await gear(page).click();
    await sectionLink(page, "Сервіси").click();
    await page.reload();
    await expect(heading(page, "Сервіси")).toBeVisible();
    await expect(back(page)).toHaveAccessibleName("Назад · Колекція");
    await back(page).click();
    await expect(page).toHaveURL("/");
  });
});

test("посилання «Розклад перевірок» на екрані автопошуку веде на /settings/schedule", async ({ page }) => {
  await mockApi(page);
  await page.goto("/wait");
  await page.getByRole("button", { name: "Розклад перевірок", exact: true }).click();
  await expect(page).toHaveURL("/settings/schedule");
  await expect(heading(page, "Розклад перевірок")).toBeVisible();
});
