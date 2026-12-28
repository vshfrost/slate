import type { Locator } from "@playwright/test";

import { expect, test } from "./support/test";
import { SIZES, season, tvCard } from "./support/series";
import { cardOf, full, openTitle } from "./support/title";

type Box = { x: number; y: number; width: number; height: number };
const box = async (target: Locator): Promise<Box> => {
  const found = await target.boundingBox();
  if (found === null) throw new Error("елемента не видно");
  return found;
};
const css = (target: Locator, property: string) => target.evaluate((node, name) => getComputedStyle(node).getPropertyValue(name), property);
const main = (page: import("@playwright/test").Page) => page.locator(".title-card .title-main");
const streamed = () => cardOf({ releases: [full({ streaming: true })] });
const actions = (page: import("@playwright/test").Page) => ({
  play: page.getByRole("link", { name: "Відтворити" }),
  bin: page.getByRole("button", { name: "Видалити роздачу" }),
});

test.describe("картка: розміри, текст і кнопки", () => {
  const LONG = "Дуже довга назва тайтла, що не вміщається в один рядок і тягнеться далеко за межі звичайної довжини назви фільму";
  for (const size of SIZES) {
    test(`${size.name}: без горизонтального прокручування, текст не обрізано`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await openTitle(page, tvCard([season(1, { watching: true }), season(2, { watching: true })], { title: LONG }));
      const wide = await page.evaluate(() => ({
        page: document.documentElement.scrollWidth - window.innerWidth,
        card: (document.querySelector(".title-card")?.scrollWidth ?? 0) - (document.querySelector(".title-card")?.clientWidth ?? 0),
        clipped: [...document.querySelectorAll<HTMLElement>(".title-card h1, .title-card p, .title-card small, .title-card .btn, .title-card strong")]
          .filter((node) => node.scrollWidth > node.clientWidth + 1 && getComputedStyle(node).overflowX !== "visible")
          .map((node) => node.textContent),
      }));
      expect(wide.page).toBeLessThanOrEqual(0);
      expect(wide.card).toBeLessThanOrEqual(0);
      expect(wide.clipped).toEqual([]);
      const top = await box(main(page));
      const heading = await box(page.getByRole("heading", { level: 1 }));
      expect(heading.x + heading.width).toBeLessThanOrEqual(top.x + top.width);
      for (const key of await page.locator(".title-card button, .title-card a").all()) {
        if (!(await key.isVisible())) continue;
        const rect = await box(key);
        expect(rect.width, String(await key.textContent())).toBeGreaterThanOrEqual(43.5);
        expect(rect.height).toBeGreaterThanOrEqual(43.5);
      }
    });
  }

  test("контраст тексту панелей від 4.5:1", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openTitle(page, cardOf());
    const low = await page.evaluate(() => {
      const channel = (value: number) => {
        const s = value / 255;
        return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
      };
      const luminance = (rgb: string) => {
        const [r = 0, g = 0, b = 0] = rgb.match(/[\d.]+/g)?.map(Number) ?? [];
        return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
      };
      const background = luminance(getComputedStyle(document.querySelector(".title-main") as Element).backgroundColor);
      return [...document.querySelectorAll(".title-main h1, .title-main p, .title-main small, .title-main span")]
        .filter((node) => node.children.length === 0 && node.textContent.trim() !== "")
        .map((node) => {
          const text = luminance(getComputedStyle(node).color);
          const ratio = (Math.max(text, background) + 0.05) / (Math.min(text, background) + 0.05);
          return { text: node.textContent, ratio };
        })
        .filter((item) => item.ratio < 4.5);
    });
    expect(low).toEqual([]);
  });

  test("фокус клавіатури видно на «TMDB», «Відтворити» і кошику", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await openTitle(page, streamed());
    for (const key of [page.getByRole("link", { name: "TMDB" }), actions(page).play, actions(page).bin]) {
      await key.focus();
      await page.keyboard.press("Shift+Tab");
      await page.keyboard.press("Tab");
      await expect(key).toBeFocused();
      expect(await css(key, "outline-style")).not.toBe("none");
      expect(parseFloat(await css(key, "outline-width"))).toBeGreaterThanOrEqual(2);
    }
  });
});
