import type { Locator } from "@playwright/test";

import { expect, mockGet, test } from "./support/test";
import { cardOf } from "./support/title";
import { item, items, mockWall, wallLinks } from "./support/wall";

// Що в новому вигляді колекції лишилося як було: ці перевірки проходили б і до зміни, тож вони окремо від червоних.

async function box(locator: Locator) {
  const found = await locator.boundingBox();
  if (found === null) throw new Error("Елемента нема на екрані");
  return found;
}

test("усе вміщається в одну порцію → кнопки «Показати ще» нема", async ({ page }) => {
  await mockWall(page, items(5));
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(5);
  await expect(page.getByRole("button", { name: "Показати ще", exact: true })).toHaveCount(0);
});

test("сервер типу не дав (`null` чи нема поля) → тип не показуємо, рік лишається", async ({ page }) => {
  await mockWall(page, [item(1, { title: "Дюна", year: 2021, kind: null }), item(2, { title: "Матриця", year: 1999 })]);
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(2);
  await expect(wallLinks(page).nth(0).locator(".wall-title small")).toHaveText("2021");
  await expect(wallLinks(page).nth(1).locator(".wall-title small")).toHaveText("1999");
});

test("доступний тайтл без стану → зони стану нема", async ({ page }) => {
  await mockWall(page, [item(1, { available: true })]);
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(1);
  await expect(wallLinks(page).nth(0).locator(".wall-state")).toHaveCount(0);
});

test("скачується → смуга прогресу за відсотком", async ({ page }) => {
  await mockWall(page, [item(1, { downloading: 40 })]);
  await page.goto("/");
  const card = wallLinks(page).nth(0);
  const track = await box(card.locator(".wall-meter"));
  const fill = await box(card.locator(".wall-meter-fill"));
  expect(fill.width / track.width).toBeCloseTo(0.4, 1);
});

test("знайдене, що чекає рішення, без роздачі → веде на картку, як раніше, а напису стану нема", async ({ page }) => {
  await mockWall(page, [item(1, { title: "Дюна", available: false, found: true })]);
  await mockGet(page, "/board/titles/w1", { json: cardOf({ id: "w1", title: "Дюна", available: false }) });
  await page.goto("/");
  const card = wallLinks(page).nth(0);
  await expect(card.locator(".wall-state")).toHaveCount(0);
  await card.click();
  await expect(page).toHaveURL(/\/title\/w1$/);
  await expect(page.getByRole("heading", { level: 1, name: "Дюна" })).toBeVisible();
});
