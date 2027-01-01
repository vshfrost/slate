import type { Page } from "@playwright/test";

import { catalogTitle, mockCatalog, openBoard } from "./support/search";
import { expect, test } from "./support/test";

// Поведінка пошуку на весь екран, яка вже виконувалась на старому вікні: тести проходять і без нового коду,
// тому вони окремо від червоних (SL-206).

const SIZES = [
  { width: 834, height: 1194 },
  { width: 1194, height: 834 },
  { width: 1440, height: 900 },
  { width: 2560, height: 1440 },
];

const DUNE = catalogTitle(22, "movie", "Дюна", 2021);
const OLD = catalogTitle(11, "movie", "Дюна", 1984);
const PROPHECY = catalogTitle(33, "tv", "Дюна: Пророцтво", 2024);

const panel = (page: Page) => page.getByRole("region", { name: "Пошук", exact: true });
const field = (page: Page) => panel(page).getByRole("textbox", { name: "Що шукати" });
const option = (page: Page, name: RegExp | string) => panel(page).getByRole("option", { name });
const retry = (page: Page) => panel(page).getByRole("button", { name: "Повторити" });
const textSearch = (page: Page) => panel(page).getByRole("button", { name: "Шукати за текстом" });

async function openSearch(page: Page, titles = [DUNE, PROPHECY]): Promise<void> {
  await mockCatalog(page, titles);
  await openBoard(page);
  await page.keyboard.press("Control+K");
  await expect(field(page)).toBeFocused();
}

test.describe("пошук на весь екран: що вже було", () => {
  const clipped = (page: Page) =>
    page.evaluate(() => {
      const found: string[] = [];
      for (const node of document.querySelectorAll<HTMLElement>("[aria-label=Пошук] *")) {
        const own = [...node.childNodes].some((child) => child.nodeType === Node.TEXT_NODE && (child.textContent ?? "").trim() !== "");
        const rect = node.getBoundingClientRect();
        if (!own || rect.width === 0 || node.closest(".sr-only") !== null) continue; // прихований заголовок екрана 1×1 px навмисно
        const label = node.textContent.trim().slice(0, 30);
        if (rect.left < -1 || rect.right > window.innerWidth + 1) found.push(`${label}: поза вікном`);
        if (getComputedStyle(node).overflowX !== "visible" && node.scrollWidth > node.clientWidth + 1) found.push(`${label}: обрізано`);
      }
      return found;
    });

  for (const size of SIZES) {
    for (const [state, titles, text] of [["порожній запит", [DUNE], ""], ["збіги", [DUNE, OLD, PROPHECY], "Дюна"], ["збігів нема", [], "Інтерстеллар"]] as const) {
      test(`${String(size.width)}×${String(size.height)}, ${state}: без горизонтального прокручування й обрізаного тексту`, async ({ page }) => {
        await page.setViewportSize(size);
        await openSearch(page, [...titles]);
        if (text !== "") {
          await field(page).fill(text);
          await expect(titles.length > 0 ? panel(page).getByRole("option").first() : textSearch(page)).toBeVisible();
        }
        const wide = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
        expect(wide).toBeLessThanOrEqual(0);
        expect(await clipped(page)).toEqual([]);
      });
    }
  }

  test("кнопки екрана не менші за 44×44", async ({ page }) => {
    await openSearch(page);
    await field(page).fill("Дюна");
    await expect(panel(page).getByRole("option")).toHaveCount(2);
    const small = await page.evaluate(() =>
      [...document.querySelectorAll<HTMLElement>("[aria-label=Пошук] button, [aria-label=Пошук] a, [aria-label=Пошук] input")]
        .map((node) => ({ name: node.getAttribute("aria-label") ?? node.textContent.slice(0, 30), rect: node.getBoundingClientRect() }))
        .filter(({ rect }) => rect.width > 0 && (rect.width < 44 || rect.height < 44))
        .map(({ name, rect }) => `${name}: ${String(Math.round(rect.width))}×${String(Math.round(rect.height))}`),
    );
    expect(small).toEqual([]);
  });

  test("контраст тексту від 4.5:1 проти #19191c у порожньому стані й зі збігами", async ({ page }) => {
    const contrast = () =>
      page.evaluate(() => {
        const light = (channel: number) => {
          const value = channel / 255;
          return value <= 0.03928 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
        };
        const lum = (rgb: number[]) => 0.2126 * light(rgb[0] ?? 0) + 0.7152 * light(rgb[1] ?? 0) + 0.0722 * light(rgb[2] ?? 0);
        const back = lum([25, 25, 28]);
        const bad: string[] = [];
        for (const node of document.querySelectorAll<HTMLElement>("[aria-label=Пошук] *")) {
          const own = [...node.childNodes].some((child) => child.nodeType === Node.TEXT_NODE && (child.textContent ?? "").trim() !== "");
          if (!own || node.getBoundingClientRect().width === 0 || node.closest("button:disabled") !== null) continue;
          const parts = /rgba?\(([^)]+)\)/.exec(getComputedStyle(node).color)?.[1]?.split(",").map((part) => parseFloat(part)) ?? [];
          const ratio = (lum(parts) + 0.05) / (back + 0.05);
          if (ratio < 4.5) bad.push(`${node.textContent.trim().slice(0, 30)}: ${ratio.toFixed(2)}`);
        }
        return bad;
      });
    await openSearch(page);
    expect(await contrast()).toEqual([]);
    await field(page).fill("Дюна");
    await expect(panel(page).getByRole("option")).toHaveCount(2);
    expect(await contrast()).toEqual([]);
  });

  test("каталог не відповідає — те саме: «Шукати за текстом» і «Повторити»", async ({ page }) => {
    await mockCatalog(page, () => ({ status: 503, json: { code: "catalog_unavailable", message: "Каталог не відповідає. Спробуй пізніше." } }));
    await openBoard(page);
    await page.keyboard.press("Control+K");
    await field(page).fill("Дюна");
    await expect(panel(page).getByRole("alert")).toContainText("Каталог не відповідає. Спробуй пізніше.");
    await expect(textSearch(page)).toBeVisible();
    await expect(retry(page)).toBeVisible();
  });

  test("стрілки вліво й вправо в середині тексту двигають курсор, а не вибір", async ({ page }) => {
    await openSearch(page, [DUNE, OLD]);
    await field(page).fill("Дюна");
    await expect(panel(page).getByRole("option")).toHaveCount(2);
    await field(page).press("Home");
    await page.keyboard.press("ArrowRight");
    await expect(option(page, /Дюна.*2021/)).toHaveAttribute("aria-selected", "true");
  });
});
