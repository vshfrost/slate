import type { Page } from "@playwright/test";

import { expect, test } from "./support/test";
import { cardOf, openTitle } from "./support/title";
import { item, mockWall, wallLinks } from "./support/wall";

const exact = (page: Page, text: string) => page.getByText(text, { exact: true });

test.describe("картка серіалу: ще виходить", () => {
  test("серіал триває → у стані «Ще виходить»", async ({ page }) => {
    await openTitle(page, cardOf({ running: true }));
    await expect(page.getByRole("group", { name: "Стан" }).getByText("Ще виходить", { exact: true })).toBeVisible();
  });

  test("завершений чи невідомо → без позначки", async ({ page }) => {
    await openTitle(page, cardOf({ running: false }));
    await expect(page.getByText("Ще виходить")).toHaveCount(0);
  });

  test("на стіні позначки «ще виходить» нема", async ({ page }) => {
    await mockWall(page, [item(1, { id: "t1", title: "Дюна" })]);
    await page.goto("/");
    await expect(wallLinks(page)).toHaveAccessibleName("Дюна Недоступно");
    await expect(page.getByText("Ще виходить")).toHaveCount(0);
  });
});

test.describe("картка: переглянуте", () => {
  test("додивлений фільм → дата", async ({ page }) => {
    await openTitle(page, cardOf({ watched: true, last_played: { at: "2026-03-02T12:00:00Z", season: null, episode: null } }));
    await expect(exact(page, "Переглянуто 02.03.2026")).toBeVisible();
  });

  test("додивлений серіал → дата, сезон і остання серія", async ({ page }) => {
    await openTitle(page, cardOf({ watched: true, last_played: { at: "2026-03-02T12:00:00Z", season: 1, episode: 4 } }));
    await expect(exact(page, "Переглянуто 02.03.2026 · сезон 1, серія 4")).toBeVisible();
  });

  test("нічого не переглянуто → рядка нема", async ({ page }) => {
    await openTitle(page, cardOf());
    await expect(page.getByText(/^Переглянуто /)).toHaveCount(0);
  });
});
