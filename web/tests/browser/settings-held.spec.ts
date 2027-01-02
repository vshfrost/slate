import { mockAccount, mockSettings } from "./support/account";
import { stopClock } from "./support/page";
import { expect, test } from "./support/test";
import { mockWall } from "./support/wall";

// Межі, які старий код уже тримав: вони пройшли б і до змін, тож окремо від червоних тестів.

test("невідомий розділ — «Сторінку не знайдено»", async ({ page }) => {
  await page.goto("/settings/nothing");
  await expect(page.getByRole("heading", { level: 1, name: "Сторінку не знайдено" })).toBeVisible();
});

test("налаштування відкрито за прямим посиланням: «Назад» веде в колекцію", async ({ page }) => {
  await stopClock(page);
  await mockWall(page, []);
  await mockAccount(page);
  await mockSettings(page);
  await page.goto("/settings/limits");
  await page.getByRole("navigation", { name: "Меню" }).getByRole("button", { name: /^Назад/ }).click();
  await expect(page).toHaveURL("/");
});
