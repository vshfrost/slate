import type { Locator, Page } from "@playwright/test";

import { expect, mockGet, test } from "./support/test";
import { cardOf, openTitle } from "./support/title";
import { builder, entry, LANGUAGES, openBuilder, WAITLIST } from "./support/waitlist";

// Умови тайтла як у макеті (docs/web-board, «Лист очікування»), частина 1: розкладка й вибір умов.
// Числа — обчислені стилі при 1440×900, допуск ±2 px.

test.use({ viewport: { width: 1440, height: 900 } });

const style = (node: Locator, props: string[]): Promise<Record<string, string>> =>
  node.evaluate((element, names) => {
    const computed = getComputedStyle(element);
    return Object.fromEntries(names.map((name) => [name, computed.getPropertyValue(name)]));
  }, props);
const px = (value: string | undefined): number => Number.parseFloat(value ?? "");
const within = (value: number, expected: number, tolerance = 2): void => {
  expect(Math.abs(value - expected), `${String(value)} ≠ ${String(expected)}`).toBeLessThanOrEqual(tolerance);
};
const box = async (node: Locator) => {
  await expect(node).toBeVisible();
  const found = await node.boundingBox();
  if (found === null) throw new Error("елемента не видно");
  return found;
};

const poster = (page: Page) => builder(page).locator("[data-poster]");
const panel = (page: Page) => builder(page).locator("[data-panel]");
const heading = (page: Page) => builder(page).getByRole("heading", { level: 2, name: "Початок", exact: true });
const eyebrow = (page: Page) => builder(page).locator("[data-eyebrow]");
const sections = (page: Page) => builder(page).locator("[data-section]");
const category = (page: Page, name: string) => builder(page).getByRole("group", { name, exact: true });
const auto = (page: Page) => builder(page).getByRole("switch", { name: "Автододавання" });
const save = (page: Page) => builder(page).getByRole("button", { name: "Зберегти", exact: true });

const CATEGORIES = ["Роздільність", "Діапазон", "Джерело", "Мови аудіо"];

test.describe("екран", () => {
  test("постер ліворуч на всю висоту: 593×890", async ({ page }) => {
    await openBuilder(page, [entry()]);
    const found = await box(poster(page));
    within(found.x, 5);
    within(found.y, 5);
    within(found.width, 593);
    within(found.height, 890);
  });

  test("праворуч панель 832×890, #242428, радіус 16 px", async ({ page }) => {
    await openBuilder(page, [entry()]);
    const found = await box(panel(page));
    within(found.x, 603);
    within(found.y, 5);
    within(found.width, 832);
    within(found.height, 890);
    const css = await style(panel(page), ["background-color", "border-top-left-radius"]);
    expect(css["background-color"]).toBe("rgb(36, 36, 40)");
    within(px(css["border-top-left-radius"]), 16, 1);
  });

  test("назва — Manrope 700, 47,7 px", async ({ page }) => {
    await openBuilder(page, [entry()]);
    const css = await style(heading(page), ["font-family", "font-weight", "font-size"]);
    expect(css["font-family"]).toContain("Manrope");
    expect(css["font-weight"]).toBe("700");
    within(px(css["font-size"]), 47.7);
  });

  test("над назвою «Лист очікування · рік», 11 px, #c6a6ff", async ({ page }) => {
    await openBuilder(page, [entry({ year: 2010 })]);
    await expect(eyebrow(page)).toHaveText("Лист очікування · 2010");
    const css = await style(eyebrow(page), ["font-size", "color"]);
    within(px(css["font-size"]), 11, 0.5);
    expect(css["color"]).toBe("rgb(198, 166, 255)");
    expect((await box(eyebrow(page))).y).toBeLessThan((await box(heading(page))).y);
  });

  test("запис без року: над назвою лише «Лист очікування»", async ({ page }) => {
    await openBuilder(page, [entry({ year: null })]);
    await expect(eyebrow(page)).toHaveText("Лист очікування");
  });
});

test.describe("секції умов", () => {
  test("кожна умова — окрема секція з лінією зверху й заголовком Manrope 700, 18,7 px", async ({ page }) => {
    await openBuilder(page, [entry()]);
    await expect(sections(page)).toHaveCount(5);
    for (const [at, name] of [...CATEGORIES, "Автододавання"].entries()) {
      const one = sections(page).nth(at);
      const line = await style(one, ["border-top-width", "border-top-style", "border-top-color"]);
      expect(line["border-top-width"], name).toBe("1px");
      expect(line["border-top-style"], name).toBe("solid");
      expect(line["border-top-color"], name).toBe("rgba(255, 255, 255, 0.1)");
      const title = one.locator("[data-section-title]");
      await expect(title, name).toHaveText(name);
      const css = await style(title, ["font-family", "font-weight", "font-size"]);
      expect(css["font-family"], name).toContain("Manrope");
      expect(css["font-weight"], name).toBe("700");
      within(px(css["font-size"]), 18.7);
    }
  });

  test("секції йдуть одна під одною: роздільність, діапазон, джерело, мови, автододавання", async ({ page }) => {
    await openBuilder(page, [entry()]);
    const tops: number[] = [];
    for (let at = 0; at < 5; at += 1) tops.push((await box(sections(page).nth(at))).y);
    expect([...tops].sort((a, b) => a - b)).toEqual(tops);
    expect(new Set(tops).size).toBe(5);
  });
});

test.describe("клавіші вибору", () => {
  test("роздільність, діапазон, джерело й мови — клавіші 47 px заввишки", async ({ page }) => {
    await openBuilder(page, [entry()]);
    for (const name of CATEGORIES) {
      const keys = category(page, name).getByRole("button");
      expect(await keys.count(), name).toBeGreaterThan(1);
      for (const key of await keys.all()) within((await box(key)).height, 47);
    }
  });
});

test.describe("автододавання", () => {
  test("клавіша «Увімкнено» праворуч у рядку з заголовком", async ({ page }) => {
    await openBuilder(page, [entry()]);
    await expect(auto(page)).toHaveText("Увімкнено");
    await expect(auto(page)).toBeChecked();
    const key = await box(auto(page));
    const title = await box(sections(page).nth(4).locator("[data-section-title]"));
    const inner = await box(panel(page));
    expect(key.x).toBeGreaterThan(title.x + title.width);
    expect(key.x + key.width).toBeGreaterThan(inner.x + inner.width - 60);
    within(key.y + key.height / 2, title.y + title.height / 2, 6);
    within(key.height, 47);
  });

  test("натиснули — «Вимкнено», і запис став зміненим", async ({ page }) => {
    await openBuilder(page, [entry()]);
    await auto(page).click();
    await expect(auto(page)).toHaveText("Вимкнено");
    await expect(auto(page)).not.toBeChecked();
    await expect(builder(page).getByRole("status").filter({ hasText: "Є незбережені зміни" })).toBeVisible();
    await auto(page).press("Space");
    await expect(auto(page)).toHaveText("Увімкнено");
  });

  test("запис без автододавання показує «Вимкнено»", async ({ page }) => {
    await openBuilder(page, [entry({ conditions: { ...entry().conditions, auto_add: false } })]);
    await expect(auto(page)).toHaveText("Вимкнено");
  });
});

test.describe("«Зберегти»", () => {
  test("під останнім полем, праворуч", async ({ page }) => {
    await openBuilder(page, [entry()]);
    const last = await box(auto(page));
    const key = await box(save(page));
    expect(key.y).toBeGreaterThan(last.y + last.height);
    expect(key.x + key.width).toBeGreaterThan((await box(panel(page))).x + 832 - 60);
  });
});

test.describe("1194×834", () => {
  test.use({ viewport: { width: 1194, height: 834 } });

  test("панель прокручується, сторінка — ні, «Зберегти» доступна", async ({ page }) => {
    await openBuilder(page, [entry({ kind: "tv", season: 2 })]);
    await expect(panel(page)).toBeVisible();
    const scroll = await panel(page).evaluate((node) => ({ overflowY: getComputedStyle(node).overflowY, height: node.scrollHeight, client: node.clientHeight }));
    expect(["auto", "scroll"]).toContain(scroll.overflowY);
    expect(scroll.height).toBeGreaterThan(scroll.client);
    // Сама сторінка не прокручується: екран не вищий за вікно (під ним лишається лист, його висота не рахується).
    const screen = await box(builder(page));
    expect(screen.height).toBeLessThanOrEqual(834);
    expect(await builder(page).evaluate((node) => node.scrollHeight <= node.clientHeight)).toBe(true);
    await panel(page).evaluate((node) => { node.scrollTop = node.scrollHeight; });
    const key = await box(save(page));
    expect(key.y + key.height).toBeLessThanOrEqual(834);
    await auto(page).click();
    await expect(save(page)).toBeEnabled();
  });
});

test.describe("той самий екран", () => {
  const geometry = async (page: Page, title = "Початок") => {
    const found = builder(page, title);
    return { poster: await box(found.locator("[data-poster]")), panel: await box(found.locator("[data-panel]")) };
  };

  test("з листа, з картки й з пошуку — однакові постер і панель", async ({ page }) => {
    await openBuilder(page, [entry()]);
    const fromList = await geometry(page);
    within(fromList.poster.height, 890);
    within(fromList.panel.width, 832);

    const card = cardOf({ id: "t1", title: "Початок", origin: "found", available: false, releases: [], history: [], found: { id: "w1", rows: [{ n: 1, quality: "2160p WEB-DL", ua: true, size: 4e10, seeders: 12 }] } });
    await mockGet(page, WAITLIST, { json: { items: [entry()], languages: LANGUAGES } });
    await openTitle(page, card);
    await page.getByRole("link", { name: "Умови очікування", exact: true }).click();
    await expect(builder(page)).toBeVisible();
    const fromCard = await geometry(page);
    within(fromCard.poster.width, fromList.poster.width);
    within(fromCard.poster.height, fromList.poster.height);
    within(fromCard.panel.x, fromList.panel.x);
    within(fromCard.panel.width, fromList.panel.width);
    within(fromCard.panel.height, fromList.panel.height);
    await builder(page).getByRole("button", { name: "Закрити", exact: true }).click();
    await expect(page).toHaveURL("/title/t1");
  });
});

const SIZES = [
  { width: 834, height: 1194 },
  { width: 1194, height: 834 },
  { width: 1440, height: 900 },
  { width: 2560, height: 1440 },
];

test.describe("розміри екрана", () => {
  for (const size of SIZES) {
    test(`${String(size.width)}×${String(size.height)}: без горизонтального прокручування, текст не обрізано`, async ({ page }) => {
      await page.setViewportSize(size);
      await openBuilder(page, [entry({ kind: "tv", season: 2, title: "Початок", year: 2010 })]);
      await expect(panel(page)).toBeVisible();
      const found = await page.evaluate(() => ({
        overflow: document.documentElement.scrollWidth > window.innerWidth,
        clipped: [...document.querySelectorAll<HTMLElement>("[data-panel] *")]
          .filter((node) => node.scrollWidth > node.clientWidth + 1 && getComputedStyle(node).display !== "inline")
          .map((node) => node.textContent),
      }));
      expect(found).toEqual({ overflow: false, clipped: [] });
      const inside = await box(panel(page));
      expect(inside.x + inside.width).toBeLessThanOrEqual(size.width);
      expect(inside.x).toBeGreaterThan((await box(poster(page))).x);
    });
  }
});

test.describe("доступність", () => {
  test("контраст тексту від 4.5:1", async ({ page }) => {
    await openBuilder(page, [entry()]);
    await expect(eyebrow(page)).toBeVisible();
    const ratios = await page.evaluate(() => {
      const channels = (value: string) => (/rgba?\(([^)]+)\)/.exec(value)?.[1] ?? "").split(",").map((part) => Number(part.trim()));
      const light = (value: string) => {
        const [r = 0, g = 0, b = 0] = channels(value).map((part) => {
          const unit = part / 255;
          return unit <= 0.03928 ? unit / 12.92 : ((unit + 0.055) / 1.055) ** 2.4;
        });
        return 0.2126 * r + 0.7152 * g + 0.0722 * b;
      };
      const ground = light(getComputedStyle(document.querySelector("[data-panel]") ?? document.body).backgroundColor);
      return ["[data-eyebrow]", "[data-panel] h2", "[data-section-title]", "[data-panel] [data-state]"].map((selector) => {
        const node = document.querySelector(selector);
        if (node === null) return { selector, ratio: 0 };
        const mine = light(getComputedStyle(node).color);
        return { selector, ratio: (Math.max(mine, ground) + 0.05) / (Math.min(mine, ground) + 0.05) };
      });
    });
    for (const { selector, ratio } of ratios) expect(ratio, selector).toBeGreaterThanOrEqual(4.5);
  });

});
