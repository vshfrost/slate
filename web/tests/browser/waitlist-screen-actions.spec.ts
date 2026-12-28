import type { Locator, Page } from "@playwright/test";

import { expect, test } from "./support/test";
import { builder, entry, openBuilder } from "./support/waitlist";

// Умови тайтла як у макеті (docs/web-board, «Лист очікування»), частина 2: дії під станом запису й підтвердження на їхньому місці.

test.use({ viewport: { width: 1440, height: 900 } });

const box = async (node: Locator) => {
  await expect(node).toBeVisible();
  const found = await node.boundingBox();
  if (found === null) throw new Error("елемента не видно");
  return found;
};

const stop = (page: Page) => builder(page).getByRole("button", { name: "Припинити стеження", exact: true });
const first = (page: Page) => builder(page).getByRole("group", { name: "Роздільність", exact: true });
const state = (page: Page) => builder(page).locator("[data-state]");
const RUNNING = { state: "checking", checked: 3, total: 10, last_checked_at: null, error: null } as const;
const settled = (page: Page) => page.evaluate(() => Promise.all(document.getAnimations().filter((one) => one.effect?.getComputedTiming().iterations !== Infinity).map((one) => one.finished)));

test.describe("дії", () => {
  test("стоять під станом запису й над умовами, угорі панелі", async ({ page }) => {
    await openBuilder(page, [entry({ check: RUNNING })]);
    await settled(page);
    await expect(builder(page).getByRole("progressbar", { name: "Перевірка" })).toBeVisible();
    const progress = await box(builder(page).getByRole("progressbar", { name: "Перевірка" }));
    const dated = await box(state(page));
    const keys = await box(stop(page));
    const conditions = await box(first(page));
    expect(keys.y).toBeGreaterThan(dated.y + dated.height);
    expect(keys.y).toBeGreaterThan(progress.y + progress.height);
    expect(keys.y + keys.height).toBeLessThan(conditions.y);
    expect(keys.y).toBeLessThan(450);
  });

});

test.describe("підтвердження «Припинити стеження»", () => {
  test("питання не лежить на клавішах і не виходить за панель", async ({ page }) => {
    await openBuilder(page, [entry()]);
    await stop(page).click();
    const question = await box(builder(page).getByText("Припинити стеження за «Початок»? Додана роздача лишиться."));
    const keys = await box(stop(page));
    const inside = await box(builder(page).locator("[data-panel]"));
    expect(question.y >= keys.y + keys.height || question.y + question.height <= keys.y).toBe(true);
    expect(question.x + question.width).toBeLessThanOrEqual(inside.x + inside.width);
  });

});
