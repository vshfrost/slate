import type { Locator, Page } from "@playwright/test";

import { mockCatalogPosters, row, searchView, GB } from "./support/search";
import { expect, mockGet, test } from "./support/test";
import { mockWall } from "./support/wall";

// Видача як у макеті: постер і панель, назва, заголовки мов, компактні рядки. Числа — обчислені стилі макета при 1440×900, допуск ±2 px.

const SEARCH = "/board/searches/abc";
const POSTER = "https://image.tmdb.org/t/p/w500/dune.jpg";
const STABLE = "Найстабільніший стрім";

const plain = row(1, "4K Dolby Vision", "WEB-DL", { mark: "stream" });
const advised = row(2, "4K HDR10", "WEB-DL", { mark: "stream", badge: STABLE });
const pauses = row(3, "1080p", "WEB-DL", { mark: "stream", warning: "Можливі паузи під час стріму", have_mbps: 20 });
const download = row(4, "1080p", "BDRip", { action: "download", reason: "скачати ~5 год", size: 12 * GB, best_download: true });
const VIEW = searchView({
  poster: POSTER,
  groups: [
    { heading: "Українською", rows: [plain, advised] },
    { heading: "Англійською", rows: [pauses] },
  ],
  best_download: download,
});

const results = (page: Page) => page.getByRole("dialog", { name: /Дюна/ });
const line = (page: Page, name: string) => page.getByRole("listitem", { name, exact: true });
const menu = (page: Page) => page.getByRole("navigation", { name: "Меню" });

async function openSearch(page: Page, view = VIEW): Promise<void> {
  await mockWall(page, []);
  await mockCatalogPosters(page);
  await mockGet(page, SEARCH, { json: view });
  await page.goto("/search/abc");
  await expect(results(page)).toBeVisible();
}

const box = async (target: Locator) => {
  const found = await target.boundingBox();
  if (found === null) throw new Error("елемента нема на екрані");
  return found;
};
const style = async <K extends keyof CSSStyleDeclaration>(target: Locator, names: K[]): Promise<Record<K, string>> => {
  const found = await target.evaluate((node, wanted) => wanted.map((name) => (getComputedStyle(node)[name] as string)), names);
  return Object.fromEntries(names.map((name, at) => [name, found[at]])) as Record<K, string>;
};
const near = (value: number, wanted: number, by = 2) => { expect(Math.abs(value - wanted)).toBeLessThanOrEqual(by); };

test.describe("постер і панель", () => {
  test("постер ліворуч на всю висоту, 593×890, праворуч панель #222226 з радіусом 15 px", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openSearch(page);
    const poster = await box(results(page).locator("img").first());
    near(poster.width, 593);
    near(poster.height, 890);
    expect(poster.x).toBeLessThanOrEqual(6);
    const panel = results(page).locator(".sheet-panel");
    const frame = await box(panel);
    expect(frame.x).toBeGreaterThanOrEqual(poster.x + poster.width - 1);
    near(frame.height, 890);
    expect(await style(panel, ["backgroundColor", "borderTopLeftRadius"])).toEqual({ backgroundColor: "rgb(34, 34, 38)", borderTopLeftRadius: "15px" });
  });

  test("без постера заглушка займає те саме місце", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openSearch(page, { ...VIEW, poster: null });
    const poster = await box(results(page).getByRole("img", { name: "Без постера" }));
    near(poster.width, 593);
    near(poster.height, 890);
  });
});

test.describe("шапка панелі", () => {
  test("назва — Manrope 700, 51 px; рік і тип — 11 px", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openSearch(page);
    const title = await style(results(page).getByRole("heading", { level: 1 }), ["fontFamily", "fontWeight", "fontSize"]);
    expect(title.fontFamily).toMatch(/^"?Manrope/);
    expect(title.fontWeight).toBe("700");
    near(parseFloat(title.fontSize), 51);
    expect((await style(results(page).getByText("2024 · Фільм", { exact: true }), ["fontSize"])).fontSize).toBe("11px");
  });

  test("заголовок мови — Manrope 700, 18 px, з кількістю роздач", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openSearch(page);
    const heading = results(page).getByRole("heading", { level: 2, name: /Українською/ });
    await expect(heading).toHaveText("Українською · 2");
    const found = await style(heading, ["fontFamily", "fontWeight", "fontSize"]);
    expect(found.fontFamily).toMatch(/^"?Manrope/);
    expect(found.fontWeight).toBe("700");
    near(parseFloat(found.fontSize), 18, 0.5);
    await expect(results(page).getByRole("heading", { level: 2, name: /Англійською/ })).toHaveText("Англійською · 1");
  });
});

test.describe("рядок роздачі", () => {
  test.beforeEach(async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openSearch(page);
  });

  test("без рамки, лише лінія #ffffff1c зверху", async ({ page }) => {
    const found = await style(line(page, "4K Dolby Vision · WEB-DL"), [
      "borderTopWidth", "borderTopColor", "borderRightWidth", "borderBottomWidth", "borderLeftWidth", "borderTopLeftRadius",
    ]);
    expect(found).toEqual({
      borderTopWidth: "1px",
      borderTopColor: "rgba(255, 255, 255, 0.11)",
      borderRightWidth: "0px",
      borderBottomWidth: "0px",
      borderLeftWidth: "0px",
      borderTopLeftRadius: "0px",
    });
  });

  test("якість 18,7 px, джерело й розмір 14 px, один рядок заввишки 74 px", async ({ page }) => {
    const item = line(page, "4K Dolby Vision · WEB-DL");
    near(parseFloat((await style(item.getByText("4K Dolby Vision", { exact: true }), ["fontSize"])).fontSize), 18.7, 0.3);
    expect((await style(item.getByText("WEB-DL · 20 ГБ", { exact: true }), ["fontSize"])).fontSize).toBe("14px");
    near((await box(item)).height, 74);
  });

  test("рядок із порадою й попередженням — не вищий за 122 px", async ({ page }) => {
    expect((await box(line(page, "4K HDR10 · WEB-DL"))).height).toBeLessThanOrEqual(124);
    expect((await box(line(page, "1080p · WEB-DL"))).height).toBeLessThanOrEqual(124);
  });

  test("порада #c6a6ff, а «Можливі паузи під час стріму» #efc187, не колір помилки", async ({ page }) => {
    const advice = line(page, "4K HDR10 · WEB-DL").getByText(STABLE, { exact: true });
    expect((await style(advice, ["color"])).color).toBe("rgb(198, 166, 255)");
    const warning = line(page, "1080p · WEB-DL").getByText("Можливі паузи під час стріму", { exact: true });
    await expect(warning).toBeVisible();
    expect((await style(warning, ["color"])).color).toBe("rgb(239, 193, 135)");
  });

  test("«Стрімити» і «Скачати» — клавіша в правому краї рядка", async ({ page }) => {
    for (const [name, action] of [["4K Dolby Vision · WEB-DL", "Стрімити"], ["1080p · BDRip", "Скачати"]] as const) {
      const item = line(page, name);
      const frame = await box(item);
      const key = await box(item.getByRole("button", { name: action }));
      near(key.x + key.width, frame.x + frame.width, 2);
      expect(key.y).toBeGreaterThanOrEqual(frame.y);
      expect(key.y + key.height).toBeLessThanOrEqual(frame.y + frame.height);
      const text = await box(item.getByText("4K Dolby Vision", { exact: true }).or(item.getByText("1080p", { exact: true })));
      expect(key.x).toBeGreaterThanOrEqual(text.x + text.width);
    }
  });

  test("унизу «Чекаєш на іншу версію?» і «Додати до листа очікування» праворуч", async ({ page }) => {
    const ask = results(page).getByText("Чекаєш на іншу версію?", { exact: true });
    await expect(ask).toBeVisible();
    const key = results(page).getByRole("button", { name: "Додати до листа очікування", exact: true });
    const [a, b, last] = [await box(ask), await box(key), await box(line(page, "1080p · BDRip"))];
    expect(b.x).toBeGreaterThanOrEqual(a.x + a.width);
    expect(a.y).toBeGreaterThanOrEqual(last.y + last.height - 1);
    near(b.y + b.height / 2, a.y + a.height / 2, 30);
  });
});

test.describe("під меню", () => {
  test("вміст панелі прокручується під меню, заголовок починається нижче меню й esc", async ({ page }) => {
    await page.setViewportSize({ width: 1194, height: 834 });
    const many = Array.from({ length: 12 }, (_, n) => row(10 + n, `${String(1000 + n)}p`, "WEB-DL"));
    await openSearch(page, { ...VIEW, groups: [{ heading: "Українською", rows: many }] });
    const keys = await Promise.all((await menu(page).locator("a, button").all()).map(box));
    const menuBottom = Math.max(...keys.map((key) => key.y + key.height));
    const close = await box(results(page).getByRole("button", { name: "Закрити" }));
    const heading = await box(results(page).getByRole("heading", { level: 1 }));
    expect(heading.y).toBeGreaterThanOrEqual(menuBottom);
    expect(heading.y).toBeGreaterThanOrEqual(close.y + close.height);
    const panel = results(page).locator(".sheet-panel");
    await expect(panel).toBeVisible();
    expect(await panel.evaluate((node) => node.scrollHeight > node.clientHeight)).toBe(true);
    const first = line(page, "1000p · WEB-DL");
    const before = await box(first);
    await panel.evaluate((node, top) => { node.scrollTop = top; }, before.y);
    await expect.poll(async () => (await box(first)).y).toBeLessThan(menuBottom);
  });

  test("пошук за текстом без тайтла починається під меню", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openSearch(page, searchView({ chosen: false, tmdb_id: null, kind: null, year: null, poster: null, groups: VIEW.groups }));
    const keys = await Promise.all((await menu(page).locator("a, button").all()).map(box));
    const menuBottom = Math.max(...keys.map((key) => key.y + key.height));
    await expect(results(page).locator(".sheet-panel")).toBeVisible();
    expect((await box(results(page).locator(".sheet-panel"))).y).toBeGreaterThanOrEqual(menuBottom - 1);
    await expect(results(page).locator("img")).toHaveCount(0);
  });
});

const SIZES = [
  { width: 834, height: 1194 },
  { width: 1194, height: 834 },
  { width: 1440, height: 900 },
  { width: 2560, height: 1440 },
] as const;

const LONG = row(20, "2160p Dolby Vision HDR10+ Remux", "BDRemux Hybrid-Imax-Edition-Extended-Cut", { mark: "stream", badge: STABLE, warning: "Можливі паузи під час стріму" });

test.describe("розміри", () => {
  for (const size of SIZES) {
    test(`${String(size.width)}×${String(size.height)}: без горизонтального прокручування, текст не обрізано`, async ({ page }) => {
      await page.setViewportSize(size);
      await openSearch(page, { ...VIEW, groups: [{ heading: "Українською", rows: [LONG, plain, advised, pauses] }] });
      await expect(results(page).locator(".sheet-panel")).toBeVisible();
      const found = await page.evaluate(() => {
        const dialog = document.querySelector('[role="dialog"]') as HTMLElement;
        const panel = dialog.querySelector(".sheet-panel") as HTMLElement;
        const edge = panel.getBoundingClientRect();
        const clipped: string[] = [];
        for (const node of panel.querySelectorAll<HTMLElement>("*")) {
          if (node.textContent.trim() === "" || node.closest("[hidden]") !== null) continue;
          const rect = node.getBoundingClientRect();
          if (rect.right > edge.right + 1 || rect.left < edge.left - 1) clipped.push(`${node.tagName}:${node.textContent.slice(0, 30)}`);
          if (getComputedStyle(node).overflowX !== "visible" && node.scrollWidth > node.clientWidth + 1) clipped.push(`scroll:${node.tagName}`);
        }
        return {
          page: document.documentElement.scrollWidth - document.documentElement.clientWidth,
          dialog: dialog.scrollWidth - dialog.clientWidth,
          panel: panel.scrollWidth - panel.clientWidth,
          clipped,
        };
      });
      expect(found).toEqual({ page: 0, dialog: 0, panel: 0, clipped: [] });
      const poster = await box(results(page).locator("img").first());
      expect(poster.x + poster.width).toBeLessThanOrEqual(size.width);
      expect((await box(results(page).locator(".sheet-panel"))).x).toBeGreaterThanOrEqual(poster.x + poster.width - 1);
    });
  }
});

test.describe("доступність", () => {
  test("кнопки не менші за 44×44, контраст тексту від 4.5:1, фокус видно", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openSearch(page);
    await expect(results(page).locator(".sheet-panel")).toBeVisible();
    const small = await results(page).getByRole("button").evaluateAll((nodes) =>
      nodes.map((node) => ({ name: node.textContent.trim() || (node.getAttribute("aria-label") ?? ""), box: node.getBoundingClientRect() }))
        .filter((found) => found.box.width < 44 - 0.5 || found.box.height < 44 - 0.5).map((found) => found.name));
    expect(small).toEqual([]);

    const weak = await results(page).locator(".sheet-panel").evaluate((panel) => {
      const parse = (value: string) => (value.match(/[\d.]+/g) ?? []).map(Number);
      const channel = (v: number) => { const s = v / 255; return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4; };
      const light = (c: number[]) => 0.2126 * channel(c[0] ?? 0) + 0.7152 * channel(c[1] ?? 0) + 0.0722 * channel(c[2] ?? 0);
      const mix = (front: number[], back: number[]) => { const a = front[3] ?? 1; return [0, 1, 2].map((i) => (front[i] ?? 0) * a + (back[i] ?? 0) * (1 - a)); };
      const backdrop = (node: Element): number[] => {
        let under = parse(getComputedStyle(panel).backgroundColor);
        const chain: Element[] = [];
        for (let at: Element | null = node; at !== null && at !== panel.parentElement; at = at.parentElement) chain.unshift(at);
        for (const at of chain) { const fill = parse(getComputedStyle(at).backgroundColor); if (fill.length > 0 && (fill[3] ?? 1) > 0) under = mix(fill, under); }
        return under;
      };
      const bad: string[] = [];
      for (const node of panel.querySelectorAll<HTMLElement>("*")) {
        const own = [...node.childNodes].some((child) => child.nodeType === Node.TEXT_NODE && (child.textContent ?? "").trim() !== "");
        if (!own || node.closest("[hidden]") !== null) continue;
        const under = backdrop(node);
        const ink = mix(parse(getComputedStyle(node).color), under);
        const [hi, lo] = [light(ink), light(under)].sort((a, b) => b - a) as [number, number];
        if ((hi + 0.05) / (lo + 0.05) < 4.5) bad.push(`${node.textContent.trim().slice(0, 30)} ${getComputedStyle(node).color}`);
      }
      return bad;
    });
    expect(weak).toEqual([]);

    const seen: { name: string; outline: string }[] = [];
    for (let step = 0; step < 14; step += 1) {
      await page.keyboard.press("Tab");
      seen.push(await page.locator(":focus").evaluate((node) => ({ name: node.textContent.trim().slice(0, 20) || (node.getAttribute("aria-label") ?? ""), outline: `${getComputedStyle(node).outlineStyle} ${getComputedStyle(node).outlineWidth}` })));
    }
    expect(seen.filter((found) => found.outline.startsWith("none"))).toEqual([]);
    expect(seen.some((found) => found.name === "Стрімити")).toBe(true);
  });
});
