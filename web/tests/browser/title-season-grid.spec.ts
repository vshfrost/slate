import type { Page } from "@playwright/test";

import type { PlayGroup } from "../../src/title/types";
import { manySeasons, nextSeason, openGrid, overflow, pickSeason, prevSeason, season, seasonCell, seasonKeys, seasonToggle, SIZES, tvCard } from "./support/series";
import { expect, test } from "./support/test";
import { openTitle } from "./support/title";

const legend = (page: Page) => seasonKeys(page).getByRole("list", { name: "Позначки", exact: true });
const views = (...watched: [season: number, episode: number][]): PlayGroup[] => [
  { version: null, views: watched.map(([n, episode]) => ({ at: "2026-03-02T12:00:00Z", season: n, episode })) },
];

test.describe("сезони в картці: рядок «‹ Сезон N ›»", () => {
  test("один сезон → «Сезон 1», обидві стрілки вимкнені", async ({ page }) => {
    await openTitle(page, manySeasons(1));
    await expect(seasonToggle(page)).toHaveText("Сезон 1");
    await expect(prevSeason(page)).toBeDisabled();
    await expect(nextSeason(page)).toBeDisabled();
  });

  test("відкрито найновіший із трьох → «‹» перемикає на 2, потім на 1; біля 1 «‹» вимкнена", async ({ page }) => {
    await openTitle(page, manySeasons(3));
    await expect(seasonToggle(page)).toHaveText("Сезон 3");
    await expect(nextSeason(page)).toBeDisabled();
    await expect(prevSeason(page)).toBeEnabled();
    await prevSeason(page).click();
    await expect(seasonToggle(page)).toHaveText("Сезон 2");
    await prevSeason(page).click();
    await expect(seasonToggle(page)).toHaveText("Сезон 1");
    await expect(prevSeason(page)).toBeDisabled();
    await expect(nextSeason(page)).toBeEnabled();
  });

  test("«›» перемикає на наступний сезон; біля останнього «›» вимкнена", async ({ page }) => {
    await openTitle(page, manySeasons(3, { last_played: { at: "2026-03-02T12:00:00Z", season: 1, episode: 2 } }));
    await expect(seasonToggle(page)).toHaveText("Сезон 1");
    await nextSeason(page).click();
    await expect(seasonToggle(page)).toHaveText("Сезон 2");
    await nextSeason(page).click();
    await expect(seasonToggle(page)).toHaveText("Сезон 3");
    await expect(nextSeason(page)).toBeDisabled();
  });

  test("у сезонів з прогалинами стрілка веде до сусіднього наявного сезону", async ({ page }) => {
    await openTitle(page, tvCard([season(1), season(4), season(9)]));
    await expect(seasonToggle(page)).toHaveText("Сезон 9");
    await prevSeason(page).click();
    await expect(seasonToggle(page)).toHaveText("Сезон 4");
    await prevSeason(page).click();
    await expect(seasonToggle(page)).toHaveText("Сезон 1");
  });

  test("натиск на «Сезон N» розгортає сітку на місці: під рядком, того самого розміру, картка та сама", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openTitle(page, manySeasons(5));
    await expect(seasonToggle(page)).toHaveAttribute("aria-expanded", "false");
    await expect(seasonKeys(page).locator("[data-season]")).toHaveCount(0);
    const before = await seasonToggle(page).boundingBox();
    await seasonToggle(page).click();
    await expect(seasonToggle(page)).toHaveAttribute("aria-expanded", "true");
    await expect(seasonKeys(page).locator("[data-season]")).toHaveText(["01", "02", "03", "04", "05"]);
    const after = await seasonToggle(page).boundingBox();
    expect(after?.x).toBe(before?.x);
    expect(after?.width).toBe(before?.width);
    expect(after?.height).toBe(before?.height);
    const cell = await seasonCell(page, 1).boundingBox();
    expect(cell?.y).toBeGreaterThan((after?.y ?? 0) + (after?.height ?? 0) - 1);
    expect(new URL(page.url()).pathname).toBe("/title/t1");
  });

  test("натиск на «Сезон N» ще раз згортає сітку", async ({ page }) => {
    await openTitle(page, manySeasons(5));
    await expect(seasonToggle(page)).toBeVisible();
    await seasonToggle(page).click();
    await seasonToggle(page).click();
    await expect(seasonToggle(page)).toHaveAttribute("aria-expanded", "false");
    await expect(seasonKeys(page).locator("[data-season]")).toHaveCount(0);
  });

  test("вибір сезону в сітці → сезон змінено, сітку згорнуто", async ({ page }) => {
    await openTitle(page, manySeasons(5));
    await openGrid(page);
    await seasonCell(page, 2).click();
    await expect(seasonToggle(page)).toHaveText("Сезон 2");
    await expect(seasonToggle(page)).toHaveAttribute("aria-expanded", "false");
    await expect(seasonKeys(page).locator("[data-season]")).toHaveCount(0);
  });

  test("у сітці вибраний сезон виділено", async ({ page }) => {
    await openTitle(page, manySeasons(5));
    await pickSeason(page, 2);
    await openGrid(page);
    await expect(seasonCell(page, 2)).toHaveAttribute("aria-pressed", "true");
    await expect(seasonCell(page, 3)).toHaveAttribute("aria-pressed", "false");
  });
});

test.describe("сезони в картці: позначки й легенда", () => {
  const marked = () =>
    tvCard(
      [season(1, { new: 2 }), season(2, { total: 10 }), season(3), season(4), season(5)],
      {
        last_played: { at: "2026-03-02T12:00:00Z", season: 3, episode: 4 },
        plays: views([2, 10], [3, 4]),
        waits: [{ id: "w1", season: 4 }],
      },
    );

  test("кожна позначка — у назві клітинки для читача екрана", async ({ page }) => {
    await openTitle(page, marked());
    await openGrid(page);
    await expect(seasonCell(page, 1)).toHaveAttribute("aria-label", "Сезон 1 · У колекції · Нові серії");
    await expect(seasonCell(page, 2)).toHaveAttribute("aria-label", "Сезон 2 · У колекції · Переглянуто");
    await expect(seasonCell(page, 3)).toHaveAttribute("aria-label", "Сезон 3 · У колекції · Дивлюся");
    await expect(seasonCell(page, 4)).toHaveAttribute("aria-label", "Сезон 4 · У колекції · В автопошуку");
    await expect(seasonCell(page, 5)).toHaveAttribute("aria-label", "Сезон 5 · У колекції");
  });

  test("легенда пояснює лише використані позначки", async ({ page }) => {
    await openTitle(page, marked());
    await openGrid(page);
    await expect(legend(page).getByRole("listitem")).toHaveText([/У колекції/, /Нові серії/, /Переглянуто/, /Дивлюся/, /В автопошуку/]);
    await expect(legend(page)).not.toContainText("Ще не вийшов");
  });

  test("позначок, крім «У колекції», нема → у легенді одна позначка", async ({ page }) => {
    await openTitle(page, manySeasons(3));
    await openGrid(page);
    await expect(legend(page).getByRole("listitem")).toHaveText([/У колекції/]);
  });

  test("сітка згорнута → легенди нема", async ({ page }) => {
    await openTitle(page, marked());
    await expect(legend(page)).toHaveCount(0);
  });
});

test.describe("сезони в картці: без горизонтального прокручування", () => {
  for (const count of [1, 5, 37, 145]) {
    for (const size of SIZES) {
      test(`${String(count)} сезонів, ${size.name}: рядок і розгорнута сітка в межах картки`, async ({ page }) => {
        await page.setViewportSize({ width: size.width, height: size.height });
        await openTitle(page, manySeasons(count, { title: "Дуже довга назва серіалу, що тягнеться через увесь екран і ще трохи далі, щоб перевірити перенос рядків у картці" }));
        for (const expanded of [false, true]) {
          if (expanded) await openGrid(page);
          const spill = await overflow(page);
          expect(spill.page).toBeLessThanOrEqual(0);
          expect(spill.card).toBeLessThanOrEqual(0);
          const outside = await page.evaluate(() => {
            const main = document.querySelector(".title-main")?.getBoundingClientRect();
            if (main === undefined) return ["нема .title-main"];
            return [...document.querySelectorAll('[aria-label="Сезони"] button, [aria-label="Сезони"] input')]
              .filter((node) => node.getBoundingClientRect().right > main.right + 1)
              .map((node) => node.getAttribute("aria-label") ?? node.textContent);
          });
          expect(outside).toEqual([]);
        }
      });
    }
  }
});
