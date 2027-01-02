import type { Locator, Page } from "@playwright/test";

import { expect, test } from "./support/test";
import { better, entry, openWaitlist } from "./support/waitlist";

// Лист очікування як у макеті (docs/web-board, «Лист очікування»), частина 2: групи, ряд постерів і клавіші гортання.
// Числа — обчислені стилі при 1440×900, допуск ±2 px.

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
  const found = await node.boundingBox();
  if (found === null) throw new Error("елемента не видно");
  return found;
};

const many = (count: number) => Array.from({ length: count }, (_, n) => entry({ id: `w${String(n + 1)}`, title: `Тайтл ${String(n + 1)}` }));
const row = (page: Page) => page.getByRole("list", { name: "Постери" });
const tiles = (page: Page) => row(page).getByRole("button");
const group = (page: Page, name: string) => page.getByRole("button", { name: new RegExp(`^${name}\\s*\\d+$`) });
const previous = (page: Page) => page.getByRole("button", { name: "Попередні постери", exact: true });
const following = (page: Page) => page.getByRole("button", { name: "Наступні постери", exact: true });
const scrolled = (page: Page) => row(page).evaluate((node) => node.scrollLeft);
const atEnd = (page: Page) => row(page).evaluate((node) => node.scrollLeft + node.clientWidth >= node.scrollWidth - 1);

test.describe("групи", () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test("клавіші з кількістю #d4beff, вибрана виділена", async ({ page }) => {
    await openWaitlist(page, [entry(), better({ id: "w2", title: "Дюна" })]);
    const count = group(page, "Усі").locator("b");
    expect((await style(count, ["color"]))["color"]).toBe("rgb(212, 190, 255)");
    within(px((await style(count, ["font-size"]))["font-size"]), 13);
    const chosen = await style(group(page, "Усі"), ["background-color"]);
    await group(page, "Шукаємо краще").click();
    await expect(group(page, "Шукаємо краще")).toHaveAttribute("aria-pressed", "true");
    await expect(group(page, "Усі")).toHaveAttribute("aria-pressed", "false");
    // Колір змінюється плавно, тож чекаємо кінця переходу.
    await expect.poll(async () => (await style(group(page, "Усі"), ["background-color"]))["background-color"]).not.toBe(chosen["background-color"]);
    await expect.poll(async () => (await style(group(page, "Шукаємо краще"), ["background-color"]))["background-color"]).toBe(chosen["background-color"]);
  });

  test("клавіші гортання праворуч від груп", async ({ page }) => {
    await openWaitlist(page, many(8));
    await expect(previous(page)).toBeVisible();
    const last = await box(group(page, "Помилка"));
    const back = await box(previous(page));
    const forth = await box(following(page));
    expect(back.x).toBeGreaterThanOrEqual(last.x + last.width);
    expect(forth.x).toBeGreaterThan(back.x);
  });
});

test.describe("ряд постерів", () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test("один ряд, що гортається: 354 px, проміжок 5 px, радіус 12 px", async ({ page }) => {
    await openWaitlist(page, many(8));
    const first = await box(tiles(page).nth(0));
    const second = await box(tiles(page).nth(1));
    within(first.width, 354);
    within(first.height, 531);
    within(second.x - (first.x + first.width), 5);
    expect(second.y).toBe(first.y);
    expect((await style(tiles(page).first(), ["border-top-left-radius"]))["border-top-left-radius"]).toBe("12px");
    const css = await row(page).evaluate((node) => ({ scroll: node.scrollWidth, client: node.clientWidth, flow: getComputedStyle(node).overflowX }));
    expect(css.scroll).toBeGreaterThan(css.client);
    expect(["auto", "scroll"]).toContain(css.flow);
  });

  test("стан запису — позначка вгорі ліворуч, 14 px на темному тлі", async ({ page }) => {
    await openWaitlist(page, [entry(), better({ id: "w2", title: "Дюна" })]);
    const tile = tiles(page).first();
    const flag = tile.locator("[data-flag]");
    await expect(flag).toHaveText("Очікуємо");
    await expect(tiles(page).nth(1).locator("[data-flag]")).toHaveText("Шукаємо краще");
    const css = await style(flag, ["font-size", "background-color"]);
    within(px(css["font-size"]), 14);
    const [, , , alpha] = /rgba\((\d+), (\d+), (\d+), ([\d.]+)\)/.exec(css["background-color"] ?? "") ?? [];
    expect(Number(alpha)).toBeGreaterThan(0.5);
    const outer = await box(tile);
    const inner = await box(flag);
    within(inner.x - outer.x, 12);
    within(inner.y - outer.y, 12);
  });

  test("запис, який перевіряють, — «Перевіряємо…»", async ({ page }) => {
    await openWaitlist(page, [entry({ check: { state: "checking", checked: 1, total: 4, last_checked_at: null, error: null } })]);
    await expect(tiles(page).first().locator("[data-flag]")).toHaveText("Перевіряємо…");
  });
});

test.describe("клавіші гортання", () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test("гортати нема куди — клавіші вимкнені", async ({ page }) => {
    await openWaitlist(page, many(2));
    await expect(previous(page)).toBeDisabled();
    await expect(following(page)).toBeDisabled();
  });

  test("на початку вимкнена лише «Попередні», «Наступні» гортає на крок і вмикає «Попередні»", async ({ page }) => {
    await openWaitlist(page, many(8));
    await expect(previous(page)).toBeDisabled();
    await expect(following(page)).toBeEnabled();
    await following(page).click();
    await expect.poll(() => scrolled(page)).toBeGreaterThan(300);
    await expect(previous(page)).toBeEnabled();
    await previous(page).click();
    await expect.poll(() => scrolled(page)).toBe(0);
  });

  test("у кінці ряду «Наступні» вимкнена", async ({ page }) => {
    // Без плавної прокрутки: кожен крок завершується одразу.
    await page.emulateMedia({ reducedMotion: "reduce" });
    await openWaitlist(page, many(8));
    // Клавіша вмикається й вимикається вже після заміру ряду, тож кінець ряду бачимо з прокрутки, а не з її стану.
    await expect(following(page)).toBeEnabled();
    for (let step = 0; step < 8 && !(await atEnd(page)); step++) {
      const before = await scrolled(page);
      await following(page).click();
      await expect.poll(() => scrolled(page)).toBeGreaterThan(before);
    }
    await expect(following(page)).toBeDisabled();
    await expect(previous(page)).toBeEnabled();
  });
});

const SIZES = [
  { width: 834, height: 1194 },
  { width: 1194, height: 834 },
  { width: 1440, height: 900 },
  { width: 2560, height: 1440 },
];

test.describe("розміри", () => {
  for (const size of SIZES) {
    test(`${String(size.width)}×${String(size.height)}: без горизонтального прокручування, текст не обрізано, постер як на стіні`, async ({ page }) => {
      await page.setViewportSize(size);
      await openWaitlist(page, many(8));
      await expect(page.locator("[data-timer]")).toBeVisible();
      const page_ = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, client: document.documentElement.clientWidth }));
      expect(page_.scroll).toBeLessThanOrEqual(page_.client);
      const clipped = await page.locator("h1, h1 ~ p, [data-caption], [data-timer], [data-when], section button").evaluateAll((nodes) =>
        nodes
          .filter((node) => node.getClientRects().length > 0 && node.closest("ul") === null)
          .filter((node) => node.scrollWidth > node.clientWidth + 1 || node.getBoundingClientRect().right > document.documentElement.clientWidth)
          .map((node) => node.textContent.trim().slice(0, 30)),
      );
      expect(clipped).toEqual([]);
      within((await box(tiles(page).first())).width, (size.width - 25) / 4);
    });
  }
});

test.describe("доступність", () => {
  test.use({ viewport: { width: 834, height: 1194 } });

  test("контраст тексту від 4.5:1", async ({ page }) => {
    await openWaitlist(page, many(8));
    // Відлік з'являється, коли кабінет назвав час перевірки.
    await expect(page.locator("[data-timer]")).toBeVisible();
    await expect(tiles(page).first().locator("[data-flag]")).toBeVisible();
    const ratios = await page.evaluate(() => {
      const channels = (value: string) => (/rgba?\(([^)]+)\)/.exec(value)?.[1] ?? "").split(",").map((part) => Number(part.trim()));
      const light = (value: string) => {
        const [r = 0, g = 0, b = 0] = channels(value).map((part) => {
          const unit = part / 255;
          return unit <= 0.03928 ? unit / 12.92 : ((unit + 0.055) / 1.055) ** 2.4;
        });
        return 0.2126 * r + 0.7152 * g + 0.0722 * b;
      };
      const ground = light(getComputedStyle(document.body).backgroundColor);
      const pick = (selector: string) => document.querySelector(selector);
      const names = ["h1", "h1 ~ p", "[data-caption]", "[data-timer]", "[data-when]", "[aria-pressed] b", "[data-flag]"];
      return names.map((selector) => {
        const node = pick(selector);
        if (node === null) return { selector, ratio: 0 };
        const mine = light(getComputedStyle(node).color);
        // Позначка лежить на власному темному тлі, решта — на тлі сторінки.
        const base = selector === "[data-flag]" ? light("rgb(25, 25, 28)") : ground;
        const [bright, dark] = mine > base ? [mine, base] : [base, mine];
        return { selector, ratio: (bright + 0.05) / (dark + 0.05) };
      });
    });
    for (const { selector, ratio } of ratios) expect(ratio, selector).toBeGreaterThanOrEqual(4.5);
  });

  test("фокус видно: контур 2 px на відліку, групі, клавіші гортання й постері", async ({ page }) => {
    await openWaitlist(page, many(8));
    await expect(following(page)).toBeVisible();
    const targets = [
      page.getByRole("button", { name: "Розклад перевірок", exact: true }),
      group(page, "Усі"),
      following(page),
      tiles(page).first(),
    ];
    for (const target of targets) {
      await target.focus();
      await page.keyboard.press("Shift+Tab");
      await page.keyboard.press("Tab");
      const outline = await target.evaluate((node) => `${getComputedStyle(node).outlineStyle} ${getComputedStyle(node).outlineWidth}`);
      expect(outline).toBe("solid 2px");
    }
  });
});
