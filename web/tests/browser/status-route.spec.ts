import type { Page } from "@playwright/test";

import { mockAccount, mockSettings, sectionLink } from "./support/account";
import { stopClock } from "./support/page";
import { mockWaitlist } from "./support/return";
import { expect, test } from "./support/test";
import { cardOf, openTitle } from "./support/title";
import { mockWall } from "./support/wall";

// Маршрут «Стану системи»: картка → шестерня → розділ → «Стан системи» → назад. Поведінка, що вже трималася.

test.use({ viewport: { width: 1440, height: 900 } });

const menu = (page: Page) => page.getByRole("navigation", { name: "Меню" });
const back = (page: Page) => menu(page).getByRole("button", { name: /^Назад/ });
const heading = (page: Page, name: string) => page.getByRole("heading", { level: 2, name, exact: true });
const dune = (page: Page) => page.getByRole("heading", { level: 1, name: "Дюна" });

async function toStatus(page: Page): Promise<void> {
  await stopClock(page);
  await mockWall(page, []);
  await mockWaitlist(page);
  await mockAccount(page);
  await mockSettings(page);
  await openTitle(page, cardOf());
  await menu(page).getByRole("link", { name: "Налаштування", exact: true }).click();
  await expect(page).toHaveURL("/settings/quality");
  await sectionLink(page, "Ліміти завантажень").click();
  await expect(heading(page, "Ліміти завантажень")).toBeVisible();
  await sectionLink(page, "Стан системи").click();
  await expect(heading(page, "Стан системи")).toBeVisible();
}

test("«Дюна» → шестерня → «Ліміти» → «Стан системи» → назад → «Ліміти» → назад → «Дюна» кнопкою", async ({ page }) => {
  await toStatus(page);
  await back(page).click();
  await expect(page).toHaveURL("/settings/limits");
  await expect(heading(page, "Ліміти завантажень")).toBeVisible();
  await back(page).click();
  await expect(dune(page)).toBeVisible();
});

test("той самий маршрут клавішею Esc", async ({ page }) => {
  await toStatus(page);
  await page.keyboard.press("Escape");
  await expect(page).toHaveURL("/settings/limits");
  await expect(heading(page, "Ліміти завантажень")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dune(page)).toBeVisible();
});

test("показник «Стану системи» замінює його, а не додає крок: назад — на розділ, звідки прийшли, потім на «Дюну»", async ({ page }) => {
  await toStatus(page);
  await page.getByRole("main").getByRole("region", { name: "Jellyfin", exact: true }).getByRole("button").click();
  await expect(page).toHaveURL("/settings/services");
  await back(page).click();
  await expect(page).toHaveURL("/settings/limits");
  await back(page).click();
  await expect(dune(page)).toBeVisible();
});
