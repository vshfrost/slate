import type { Locator, Page } from "@playwright/test";

import { mockNotices, notice, noticesWindow } from "./support/notices";
import { openBoard } from "./support/search";
import { expect, test } from "./support/test";

// Панель сповіщень як у макеті (docs/web-board, «Сповіщення»): шрифти, час під текстом, крапка нового, клавіша «esc».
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

const recent = () => new Date(Date.now() - 5 * 60_000).toISOString();
const FRESH = notice({ id: "n1", title: "⬇️ готово в Jellyfin", text: "Dune", at: recent(), unread: true });
const OLD = notice({ id: "n2", title: "Старе", text: "Давно", at: "2020-01-01T10:00:00Z", unread: false });

async function open(page: Page, items = [FRESH, OLD]): Promise<Locator> {
  await mockNotices(page, items);
  await openBoard(page);
  await page.getByRole("navigation", { name: "Меню" }).getByRole("button", { name: /^Сповіщення/ }).click();
  const panel = noticesWindow(page);
  await expect(panel).toBeVisible();
  return panel;
}
const row = (panel: Locator, title: string) => panel.getByRole("listitem").filter({ hasText: title });

test.describe("заголовок і клавіша закриття", () => {
  test("заголовок панелі — 32 px", async ({ page }) => {
    const panel = await open(page);
    const css = await style(panel.getByRole("heading", { level: 2, name: "Сповіщення", exact: true }), ["font-size"]);
    within(px(css["font-size"]), 32);
  });

  test("закриває клавіша «esc» 52×52", async ({ page }) => {
    const panel = await open(page);
    const close = panel.getByRole("button", { name: "Закрити сповіщення", exact: true });
    await expect(close).toHaveText("esc");
    const found = await box(close);
    within(found.width, 52);
    within(found.height, 52);
  });

});

test.describe("рядок", () => {
  test("назва — Manrope 700, 18 px", async ({ page }) => {
    const panel = await open(page);
    const css = await style(row(panel, "⬇️ готово в Jellyfin").getByText("⬇️ готово в Jellyfin", { exact: true }), ["font-family", "font-weight", "font-size"]);
    expect(css["font-family"]).toContain("Manrope");
    expect(css["font-weight"]).toBe("700");
    within(px(css["font-size"]), 18, 0.5);
  });

  test("текст — 15 px, #e0dfe7", async ({ page }) => {
    const panel = await open(page);
    const css = await style(row(panel, "Dune").getByText("Dune", { exact: true }), ["font-size", "color"]);
    within(px(css["font-size"]), 15, 0.5);
    expect(css["color"]).toBe("rgb(224, 223, 231)");
  });

  test("час — 13 px під текстом", async ({ page }) => {
    const panel = await open(page);
    const line = row(panel, "Dune");
    const time = line.locator("time");
    within(px((await style(time, ["font-size"]))["font-size"]), 13, 0.5);
    const text = await box(line.getByText("Dune", { exact: true }));
    const found = await box(time);
    expect(found.y).toBeGreaterThanOrEqual(text.y + text.height - 1);
    within(found.x, text.x);
  });

  test("нове — крапка 8 px #c59aff біля назви, напису «Нове» нема", async ({ page }) => {
    const panel = await open(page);
    const line = row(panel, "⬇️ готово в Jellyfin");
    await expect(panel.getByText("Нове", { exact: true })).toHaveCount(0);
    const dot = line.getByRole("img", { name: "Нове", exact: true });
    const found = await box(dot);
    within(found.width, 8, 0.5);
    within(found.height, 8, 0.5);
    expect((await style(dot, ["background-color"]))["background-color"]).toBe("rgb(197, 154, 255)");
    const title = await box(line.getByText("⬇️ готово в Jellyfin", { exact: true }));
    expect(found.x).toBeGreaterThanOrEqual(title.x + title.width - 1);
    expect(found.y).toBeGreaterThanOrEqual(title.y - 2);
    expect(found.y + found.height).toBeLessThanOrEqual(title.y + title.height + 2);
  });

  test("прочитане — без крапки", async ({ page }) => {
    const panel = await open(page);
    await expect(row(panel, "Старе").getByRole("img", { name: "Нове", exact: true })).toHaveCount(0);
  });

});

test.describe("групи", () => {
  test("заголовок групи — Inter 500, 12 px, #dec8ff", async ({ page }) => {
    const panel = await open(page);
    const heading = panel.getByRole("heading", { level: 3, name: "За останню годину", exact: true });
    const css = await style(heading, ["font-family", "font-weight", "font-size", "color"]);
    expect(css["font-family"]).toContain("Inter");
    expect(css["font-weight"]).toBe("500");
    within(px(css["font-size"]), 12, 0.5);
    expect(css["color"]).toBe("rgb(222, 200, 255)");
  });
});

test.describe("розміри, цілі, контраст, фокус", () => {
  const SIZES = [
    { width: 834, height: 1194 },
    { width: 1194, height: 834 },
    { width: 1440, height: 900 },
    { width: 2560, height: 1440 },
  ];
  const long = "Дуже.довга.назва.сповіщення.без.пробілів.".repeat(6);

  for (const size of SIZES) {
    test(`${String(size.width)}×${String(size.height)}: без горизонтального прокручування, текст не обрізано`, async ({ page }) => {
      await page.setViewportSize(size);
      const panel = await open(page, [{ ...FRESH, title: long, text: long }, OLD]);
      await expect(panel.getByRole("img", { name: "Нове", exact: true })).toBeVisible();
      const report = await page.evaluate(() => ({
        page: document.documentElement.scrollWidth <= document.documentElement.clientWidth,
        clipped: [...document.querySelectorAll('[role="dialog"] li *')]
          .filter((node) => !node.classList.contains("sr-only") && node.scrollWidth > node.clientWidth + 1 && getComputedStyle(node).overflowX !== "visible")
          .map((node) => node.className),
        outside: [...document.querySelectorAll('[role="dialog"] li *')]
          .filter((node) => {
            const rect = node.getBoundingClientRect();
            return rect.width > 0 && (rect.right > innerWidth + 1 || rect.left < -1);
          })
          .map((node) => node.className),
      }));
      expect(report).toEqual({ page: true, clipped: [], outside: [] });
    });
  }

  test("кнопки панелі не менші за 44×44", async ({ page }) => {
    const panel = await open(page);
    await expect(panel.getByRole("img", { name: "Нове", exact: true })).toBeVisible();
    const small = await panel.locator("button, a[href]").evaluateAll((nodes) =>
      nodes
        .map((node) => ({ name: node.getAttribute("aria-label") ?? node.textContent, rect: node.getBoundingClientRect() }))
        .filter(({ rect }) => rect.width < 43.5 || rect.height < 43.5)
        .map(({ name }) => name),
    );
    expect(small).toEqual([]);
  });

  test("контраст тексту рядка й групи — від 4.5:1", async ({ page }) => {
    const panel = await open(page);
    await expect(panel.getByRole("img", { name: "Нове", exact: true })).toBeVisible();
    const worst = await panel.evaluate((root) => {
      const parse = (value: string): number[] => (value.match(/[\d.]+/g) ?? []).map(Number);
      const light = (channels: number[]) => {
        const [r = 0, g = 0, b = 0] = channels.map((value) => {
          const unit = value / 255;
          return unit <= 0.03928 ? unit / 12.92 : ((unit + 0.055) / 1.055) ** 2.4;
        });
        return 0.2126 * r + 0.7152 * g + 0.0722 * b;
      };
      const backdrop = (node: Element): number[] => {
        let under = [36, 36, 40];
        const chain: Element[] = [];
        for (let at: Element | null = node; at !== null; at = at.parentElement) chain.unshift(at);
        for (const item of chain) {
          const [r = 0, g = 0, b = 0, a = 1] = parse(getComputedStyle(item).backgroundColor);
          if (a > 0) under = under.map((base, index) => a * (index === 0 ? r : index === 1 ? g : b) + (1 - a) * base);
        }
        return under;
      };
      let lowest = 21;
      for (const node of root.querySelectorAll("h3, li span, li time, li p")) {
        if (!node.textContent.trim() || (node.children.length > 0 && node.tagName !== "SPAN")) continue;
        const [r = 0, g = 0, b = 0] = parse(getComputedStyle(node).color);
        const a = light([r, g, b]);
        const b2 = light(backdrop(node));
        lowest = Math.min(lowest, (Math.max(a, b2) + 0.05) / (Math.min(a, b2) + 0.05));
      }
      return lowest;
    });
    expect(worst).toBeGreaterThanOrEqual(4.5);
  });

  test("фокус на клавіші «esc» і на рядку видно", async ({ page }) => {
    const panel = await open(page);
    await expect(panel.getByRole("img", { name: "Нове", exact: true })).toBeVisible();
    for (const target of [panel.getByRole("button", { name: "Закрити сповіщення", exact: true }), row(panel, "⬇️ готово в Jellyfin").getByRole("button").first()]) {
      await target.focus();
      await page.keyboard.press("Shift+Tab");
      await page.keyboard.press("Tab");
      const outline = await style(target, ["outline-style", "outline-width"]);
      expect(outline["outline-style"]).not.toBe("none");
      expect(px(outline["outline-width"])).toBeGreaterThanOrEqual(2);
    }
  });
});
