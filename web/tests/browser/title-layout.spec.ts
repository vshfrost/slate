import type { Page } from "@playwright/test";

import { expect, mockGet, test } from "./support/test";
import { cardOf, full, openTitle } from "./support/title";
import { mockPosters } from "./support/wall";

const SIZES = [
  { name: "834×1194", width: 834, height: 1194 },
  { name: "1194×834", width: 1194, height: 834 },
  { name: "1440×900", width: 1440, height: 900 },
  { name: "2560×1440", width: 2560, height: 1440 },
] as const;

type Box = { x: number; y: number; width: number; height: number };
const box = async (page: Page, selector: string): Promise<Box> => {
  const found = await page.locator(selector).first().boundingBox();
  if (found === null) throw new Error(`${selector} не видно`);
  return found;
};

test.describe("картка: розкладка", () => {
  for (const size of SIZES) {
    test(`${size.name}: без горизонтального прокручування, постер ліворуч, вкладки на місці`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await openTitle(page, cardOf());
      const scroll = await page.evaluate(() => ({
        page: document.documentElement.scrollWidth - window.innerWidth,
        card: (document.querySelector(".title-card")?.scrollWidth ?? 0) - (document.querySelector(".title-card")?.clientWidth ?? 0),
      }));
      expect(scroll.page).toBeLessThanOrEqual(0);
      expect(scroll.card).toBeLessThanOrEqual(0);

      const poster = await box(page, ".title-card .title-poster");
      const heading = await box(page, ".title-card h1");
      const tabs = await box(page, '.title-card [role="tablist"]');
      const panel = await box(page, ".title-card .title-tabs");
      const wanted = Math.min(size.width * 0.48, ((size.height - 10) * 2) / 3);
      expect(Math.abs(poster.width - wanted)).toBeLessThanOrEqual(2);
      expect(heading.x).toBeGreaterThanOrEqual(poster.x + poster.width - 1);
      if (size.width > size.height) {
        // Горизонтально вкладки лишаються праворуч від постера.
        expect(tabs.x).toBeGreaterThanOrEqual(poster.x + poster.width - 1);
      } else {
        // Вертикально — на всю ширину під постером.
        expect(tabs.y).toBeGreaterThanOrEqual(poster.y + poster.height - 1);
        expect(panel.width).toBeGreaterThanOrEqual(size.width * 0.8);
      }
      expect(tabs.y).toBeGreaterThan(heading.y);
    });
  }

  test("вкладки не виходять за екран по висоті в 1440×900", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openTitle(page, cardOf());
    const tabs = await box(page, '.title-card [role="tablist"]');
    expect(tabs.y + tabs.height).toBeLessThanOrEqual(900);
  });

  test("довга назва → не більше трьох рядків, повна в тексті й підказці", async ({ page }) => {
    const long = "Дуже довга назва тайтла, що не вміщається в один рядок і тягнеться далеко за межі звичайної довжини назви фільму, " +
      "бо автор вирішив пояснити в ній усе: і про що фільм, і хто його зняв, і чому його варто дивитися саме зараз, а не колись пізніше";
    await page.setViewportSize({ width: 1194, height: 834 });
    await openTitle(page, cardOf({ title: long }));
    const heading = page.getByRole("heading", { level: 1 });
    await expect(heading).toHaveText(long);
    await expect(heading).toHaveAttribute("title", long);
    const lines = await heading.evaluate((element) => {
      const style = getComputedStyle(element);
      return element.getBoundingClientRect().height / parseFloat(style.lineHeight);
    });
    expect(lines).toBeLessThanOrEqual(3.05);
  });
});

test.describe("картка: клавіатура", () => {
  test("усі дії досяжні Tab-ом по порядку, і в кожної видно фокус", async ({ page }) => {
    await openTitle(page, cardOf({ releases: [full({ streaming: true })] }));
    // Поки `/play` без відповіді, «Відтворити» — неактивна кнопка, і Tab її минає.
    await expect(page.getByRole("link", { name: "Відтворити" })).toBeVisible();
    const seen: { name: string; outline: string }[] = [];
    for (let i = 0; i < 16; i += 1) {
      await page.keyboard.press("Tab");
      seen.push(
        await page.evaluate(() => {
          const element = document.activeElement as HTMLElement;
          const style = getComputedStyle(element);
          const name = element.getAttribute("aria-label") ?? element.textContent.trim();
          return { name, outline: style.outlineStyle === "none" || style.outlineWidth === "0px" ? "none" : "visible" };
        }),
      );
    }
    const names = seen.map((item) => item.name);
    const order = ["TMDB", "Відтворити", "Інша роздача", "Видалити роздачу", "Нотатка"];
    let from = 0;
    for (const wanted of order) {
      const at = names.findIndex((name, index) => index >= from && name.startsWith(wanted));
      expect(at, `${wanted} серед ${names.join(" | ")}`).toBeGreaterThanOrEqual(0);
      from = at + 1;
    }
    for (const item of seen.filter((s) => order.some((o) => s.name.startsWith(o)))) expect(item.outline, item.name).toBe("visible");
  });

  test("кнопки й посилання картки мають назви", async ({ page }) => {
    await openTitle(page, cardOf({ releases: [full({ streaming: true })] }));
    const unnamed = await page.evaluate(() =>
      [...document.querySelectorAll(".title-card button, .title-card a")]
        .filter((element) => (element.getAttribute("aria-label") ?? element.textContent).trim() === "")
        .map((element) => element.outerHTML),
    );
    expect(unnamed).toEqual([]);
  });

  test("Enter на «Інша роздача» відкриває питання, Escape закриває лише його", async ({ page }) => {
    await openTitle(page, cardOf());
    await page.getByRole("button", { name: "Інша роздача", exact: true }).focus();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("dialog", { name: "Інша роздача" })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await expect(page.getByRole("region", { name: "Картка тайтла" })).toBeVisible();
  });

  test("вкладки перемикаються стрілками", async ({ page }) => {
    await openTitle(page, cardOf());
    await page.getByRole("tab", { name: "Нотатка" }).focus();
    await page.keyboard.press("ArrowRight");
    await expect(page.getByRole("tab", { name: "Файл" })).toHaveAttribute("aria-selected", "true");
    await page.keyboard.press("ArrowRight");
    await expect(page.getByRole("tab", { name: "Історія" })).toBeFocused();
  });
});

test.describe("картка: адреса", () => {
  test("відкрита за прямою адресою → працює: дані, вкладки й «Закрити»", async ({ page }) => {
    await openTitle(page, cardOf());
    await expect(page).toHaveURL(/\/title\/t1$/);
    await expect(page.getByRole("tab")).toHaveCount(3);
    await expect(page.getByRole("button", { name: "Закрити", exact: true })).toBeVisible();
  });

  test("невідомий id → зрозумілий стан, а не порожній екран", async ({ page }) => {
    await mockPosters(page);
    await mockGet(page, "/board/titles/nope", { status: 404, json: { code: "not_found", message: "Тайтла нема" } });
    await page.goto("/title/nope");
    await expect(page.getByRole("status")).toHaveText("Тайтла вже нема. Його могли прибрати.");
    await expect(page.getByRole("button", { name: "Закрити", exact: true })).toBeVisible();
  });

  test("збій завантаження → причина й «Повторити»", async ({ page }) => {
    await mockPosters(page);
    await mockGet(page, "/board/titles/t1", { status: 500, json: { code: "x", message: "x" } });
    await page.goto("/title/t1");
    await expect(page.getByRole("alert")).toContainText("Не вдалося завантажити");
    await expect(page.getByRole("button", { name: "Повторити", exact: true })).toBeVisible();
  });
});
