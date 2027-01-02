import type { Page } from "@playwright/test";

import { openCabinet, openSettings } from "./support/account";
import { expect, mockGet, test, type Reply } from "./support/test";
import { items, mockWall } from "./support/wall";

// Основа нового вигляду: розміри, ціль для дотику, клавіатура, назви кнопок-значків, шрифти.

const NOT_FOUND: Reply = { status: 404, json: { code: "not_found" } };

const SIZES = [
  { width: 834, height: 1194 },
  { width: 1194, height: 834 },
  { width: 1440, height: 900 },
  { width: 2560, height: 1440 },
];

const ADDRESSES: [string, (page: Page) => Promise<unknown>][] = [
  ["/", (page) => mockWall(page, items(60))],
  ["/title/7", (page) => mockGet(page, "/board/titles/7", NOT_FOUND)],
  ["/search/abc", (page) => mockGet(page, "/board/searches/abc", NOT_FOUND)],
  ["/wait", (page) => mockGet(page, "/board/waitlist", { json: { items: [] } })],
  ["/settings/status", (page) => mockGet(page, "/board/account", NOT_FOUND)],
  ["/add", () => Promise.resolve()],
];

const menu = (page: Page) => page.getByRole("navigation", { name: "Меню" });
const keys = (page: Page) => menu(page).locator("a, button");

test.describe("розміри без горизонтального прокручування", () => {
  for (const size of SIZES) {
    for (const [path, mock] of ADDRESSES) {
      test(`${String(size.width)}×${String(size.height)} ${path}`, async ({ page }) => {
        await page.setViewportSize(size);
        await mock(page);
        await page.goto(path);
        await expect(keys(page)).toHaveCount(path === "/" ? 5 : 6);
        const { scroll, client } = await page.evaluate(() => ({
          scroll: document.documentElement.scrollWidth,
          client: document.documentElement.clientWidth,
        }));
        expect(scroll).toBeLessThanOrEqual(client);
        // Меню цілком у вікні.
        for (const box of await keys(page).evaluateAll((nodes) => nodes.map((node) => node.getBoundingClientRect().toJSON() as DOMRect))) {
          expect(box.left).toBeGreaterThanOrEqual(0);
          expect(box.right).toBeLessThanOrEqual(size.width);
          expect(box.top).toBeGreaterThanOrEqual(0);
        }
      });
    }
  }
});

const SECTIONS = ["Мови пошуку", "Якість відтворення", "Ліміти завантажень", "Розклад перевірок", "Трекери", "Сервіси", "Стан системи"];

test.describe("налаштування без горизонтального прокручування", () => {
  const overflow = (page: Page) =>
    page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, client: document.documentElement.clientWidth, body: document.body.scrollWidth }));

  for (const size of SIZES) {
    test(`${String(size.width)}×${String(size.height)}: стан системи й кожен із шести розділів`, async ({ page }) => {
      await page.setViewportSize(size);
      await openCabinet(page, { form: { reads: [{ json: { revision: "r1", settings: { disabled_trackers: [], wait_times: ["06:00", "09:00", "12:00", "18:00", "23:30"], series_times: ["08:00", "21:15"], timezone: "Europe/Warsaw", remux: true, remux_dv: false, download_limit_gb: 70, tv_dolby_vision: true, tv_max_mbps: 150, languages: ["uk", "ru", "en", "pl", "de", "fr"], min_quality: "1080p", screeners: false }, trackers: ["Rutracker", "Toloka", "Кінохвиля", "NoNaMe Club", "UATorrent", "Nyaa.si", "TorrentGalaxy"] } }] } });
      const shown = await overflow(page);
      expect(shown.scroll).toBeLessThanOrEqual(shown.client);
      await expect(page.getByRole("region", { name: "qBittorrent", exact: true })).toBeVisible();
      for (const section of SECTIONS) {
        await openSettings(page, section);
        const now = await overflow(page);
        expect(now.scroll, section).toBeLessThanOrEqual(now.client);
        expect(now.body, section).toBeLessThanOrEqual(now.client);
      }
    });
  }
});

test.describe("ціль для дотику від 44×44", () => {
  for (const size of SIZES.slice(0, 2)) {
    test(`${String(size.width)}×${String(size.height)}: клавіші меню, кнопки й поля у вікні пошуку`, async ({ page }) => {
      await page.setViewportSize(size);
      await mockWall(page, items(6));
      await page.goto("/");
      await menu(page).getByRole("link", { name: "Пошук", exact: true }).click();
      const dialog = page.getByRole("region", { name: "Пошук" });
      await expect(dialog).toBeVisible();
      // Вікно з'являється з масштабом .98: міряємо, коли анімація закінчилась.
      await page.evaluate(() => Promise.all(document.getAnimations().map((animation) => animation.finished)));
      const small = await page.evaluate(() => {
        const targets = [...document.querySelectorAll<HTMLElement>("nav a, nav button, [aria-label=Пошук] button, [aria-label=Пошук] input, [aria-label=Пошук] a")];
        return targets
          .map((node) => ({ name: node.getAttribute("aria-label") ?? node.textContent, box: node.getBoundingClientRect() }))
          .filter(({ box }) => box.width > 0 && (box.width < 44 || box.height < 44))
          .map(({ name, box }) => `${name}: ${String(Math.round(box.width))}×${String(Math.round(box.height))}`);
      });
      expect(small).toEqual([]);
    });
  }
});

test.describe("клавіатура й назви", () => {
  test("Tab проходить меню зліва направо в порядку з макета, фокус видно", async ({ page }) => {
    await mockWall(page, []);
    await page.goto("/");
    await expect(menu(page)).toBeVisible();
    const names = ["Колекція", "Пошук", "Автопошук", "Сповіщення", "Налаштування"];
    for (const name of names) {
      await page.keyboard.press("Tab");
      const focused = page.locator(":focus");
      await expect(focused).toHaveAccessibleName(name);
      const outline = await focused.evaluate((node) => {
        const style = getComputedStyle(node);
        return { style: style.outlineStyle, width: parseFloat(style.outlineWidth) };
      });
      expect(outline.style).not.toBe("none");
      expect(outline.width).toBeGreaterThanOrEqual(2);
    }
  });

  test("кожна клавіша меню має назву, а її іконка прихована від скрінрідера й не картинка зовні", async ({ page }) => {
    await mockWall(page, []);
    await page.goto("/");
    const info = await keys(page).evaluateAll((nodes) =>
      nodes.map((node) => ({
        name: node.getAttribute("aria-label") ?? node.textContent.trim(),
        icons: [...node.querySelectorAll("svg")].map((svg) => ({ hidden: svg.getAttribute("aria-hidden"), viewBox: svg.getAttribute("viewBox"), external: svg.querySelector("use, image") !== null })),
      })),
    );
    expect(info).toHaveLength(5);
    for (const key of info) {
      expect(key.name).not.toBe("");
      expect(key.icons).toEqual([{ hidden: "true", viewBox: "0 0 256 256", external: false }]);
    }
  });

});

test.describe("шрифти", () => {
  test("заголовки — Manrope, решта — Inter; їх віддає сервер борди, не мережа", async ({ page }) => {
    const served: string[] = [];
    page.on("response", (response) => {
      if (new URL(response.url()).pathname.startsWith("/fonts/")) served.push(`${new URL(response.url()).pathname} ${String(response.status())}`);
    });
    await mockGet(page, "/board/waitlist", { json: { items: [] } });
    await page.goto("/wait");
    await expect(page.getByRole("heading", { level: 1, name: "Лист очікування" })).toBeVisible();
    const families = await page.evaluate(async () => {
      await document.fonts.ready;
      const family = (selector: string) => getComputedStyle(document.querySelector(selector) as Element).fontFamily;
      return { heading: family("h1"), body: family("body"), ready: [...document.fonts].filter((face) => face.status === "loaded").map((face) => face.family.replaceAll('"', "")) };
    });
    expect(families.heading).toMatch(/^"?Manrope"?, "?Inter"?, Arial, sans-serif$/);
    expect(families.body).toMatch(/^"?Inter"?, Arial, sans-serif$/);
    expect([...new Set(families.ready)].sort()).toEqual(["Inter", "Manrope"]);
    expect(served.sort()).toEqual(["/fonts/Inter.woff2 200", "/fonts/Manrope.woff2 200"]);
  });
});
