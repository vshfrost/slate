import type { Page } from "@playwright/test";

import { stopClock } from "./support/page";
import { expect, mockGet, test, type Reply } from "./support/test";
import { mockWall } from "./support/wall";

// Головне меню: підписи, «Назад», клавіші, вхід в імпорт, лічильник дзвоника, розміри екранів.

const NOT_FOUND: Reply = { status: 404, json: { code: "not_found" } };
const SIZES = [
  { width: 834, height: 1194 },
  { width: 1194, height: 834 },
  { width: 1440, height: 900 },
  { width: 2560, height: 1440 },
];

const menu = (page: Page) => page.getByRole("navigation", { name: "Меню" });
const search = (page: Page) => page.getByRole("region", { name: "Пошук" });
const mockAccount = (page: Page) => mockGet(page, "/board/account", NOT_FOUND);

test.describe("склад і підписи", () => {
  test("«Колекція», «Пошук», «Автопошук» мають видимий підпис; плюса й кабінету нема", async ({ page }) => {
    await mockWall(page, []);
    await page.goto("/");
    for (const [role, name] of [["link", "Колекція"], ["link", "Пошук"], ["link", "Автопошук"]] as const) {
      await expect(menu(page).getByRole(role, { name, exact: true })).toHaveText(name);
    }
    await expect(menu(page).getByRole("link", { name: "Налаштування" })).toHaveAttribute("href", "/settings/languages");
    await expect(menu(page).getByRole("link", { name: "Додати роздачу" })).toHaveCount(0);
    await expect(menu(page).getByRole("link", { name: "Кабінет" })).toHaveCount(0);
  });

  test("у колекції «Назад» немає і порожнього місця замість нього теж", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await mockWall(page, []);
    await page.goto("/");
    await expect(menu(page).getByRole("button", { name: /^Назад/ })).toHaveCount(0);
    const first = await menu(page).getByRole("link", { name: "Колекція" }).elementHandle();
    // Обидві позиції — в один момент: меню прикріплене праворуч і може зсунутися між двома окремими вимірами.
    const [linkX, barX] = await menu(page).evaluate(
      (bar, link) => [link.getBoundingClientRect().x, bar.getBoundingClientRect().x],
      first,
    );
    expect(linkX).toBeCloseTo(barX, 0);
  });

  test("шестерня в колекції відкриває «Мови пошуку»", async ({ page }) => {
    await mockWall(page, []);
    await mockAccount(page);
    await page.goto("/");
    await menu(page).getByRole("link", { name: "Налаштування" }).click();
    await expect(page).toHaveURL("/settings/languages");
    await expect(menu(page).locator('[aria-current="page"]')).toHaveAccessibleName("Налаштування");
  });
});

test.describe("«Назад»", () => {
  test("з налаштувань «Назад · Колекція» веде в колекцію, як Esc", async ({ page }) => {
    await mockWall(page, []);
    await mockAccount(page);
    await page.goto("/");
    await menu(page).getByRole("link", { name: "Налаштування" }).click();
    const back = menu(page).getByRole("button", { name: "Назад · Колекція" });
    await expect(back).toHaveText("Назад");
    await back.click();
    await expect(page).toHaveURL("/");
    await menu(page).getByRole("link", { name: "Налаштування" }).click();
    await expect(page).toHaveURL("/settings/languages");
    // Адреса міняється раніше, ніж з'являється екран: без цього Escape іноді йде ще в колекцію.
    await expect(page.getByRole("heading", { level: 1, name: "Кабінет" })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page).toHaveURL("/");
  });

  test("з налаштувань, відкритого з автопошуку, читач екрана чує назву сторінки «Автопошук»", async ({ page }) => {
    await mockWall(page, []);
    await mockGet(page, "/board/waitlist", { json: { items: [] } });
    await mockAccount(page);
    await page.goto("/");
    await menu(page).getByRole("link", { name: "Автопошук" }).click();
    await menu(page).getByRole("link", { name: "Налаштування" }).click();
    await expect(menu(page).getByRole("button", { name: "Назад · Автопошук" })).toBeVisible();
    await menu(page).getByRole("button", { name: "Назад · Автопошук" }).click();
    await expect(page).toHaveURL("/wait");
  });
});

test.describe("Esc у мить появи екрана", () => {
  // Escape шле сама сторінка, щойно заголовок нового екрана стає частиною DOM: клавіша з тесту так рано не встигає.
  const escapeOnArrival = (page: Page, title: string) =>
    page.evaluate((title) => {
      const watcher = new MutationObserver(() => {
        if (![...document.querySelectorAll("h1")].some((heading) => heading.textContent === title)) return;
        watcher.disconnect();
        document.activeElement?.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
        document.body.dataset["escaped"] = "true";
      });
      watcher.observe(document.body, { childList: true, subtree: true });
    }, title);

  for (const [screen, link, title] of [["налаштувань, відкритих", "Налаштування", "Кабінет"], ["автопошуку, відкритого", "Автопошук", "Автопошук"]] as const) {
    test(`Esc у мить появи ${screen} з колекції, повертає в колекцію`, async ({ page }) => {
      await mockWall(page, []);
      await mockGet(page, "/board/waitlist", { json: { items: [] } });
      await mockAccount(page);
      await page.goto("/");
      const entry = menu(page).getByRole("link", { name: link, exact: true });
      await expect(entry).toBeVisible();
      await escapeOnArrival(page, title);
      await entry.click();
      await expect(page.locator("body")).toHaveAttribute("data-escaped", "true");
      await expect(page.getByRole("heading", { level: 1, name: title })).toHaveCount(0);
      await expect(page).toHaveURL("/");
    });
  }
});

test.describe("вхід в імпорт", () => {
  test("у вікні пошуку «Відкрити .torrent-файл» веде на /add і відкриває вибір файлу", async ({ page }) => {
    await mockWall(page, []);
    await page.goto("/");
    await menu(page).getByRole("link", { name: "Пошук", exact: true }).click();
    const chooser = page.waitForEvent("filechooser");
    await search(page).getByRole("button", { name: "Відкрити .torrent-файл" }).click();
    await expect(page).toHaveURL("/add");
    await chooser;
    await expect(menu(page).locator('[aria-current="page"]')).toHaveAccessibleName("Пошук");
  });
});

test.describe("клавіші", () => {
  test("Ctrl+K відкриває пошук на будь-якій сторінці", async ({ page }) => {
    await mockAccount(page);
    await page.goto("/settings/status");
    await expect(menu(page)).toBeVisible();
    await page.keyboard.press("Control+k");
    await expect(search(page)).toBeVisible();
  });

  test("«/» відкриває пошук у колекції, а в полі введення друкується", async ({ page }) => {
    await mockWall(page, []);
    await page.goto("/");
    await expect(menu(page)).toBeVisible();
    await page.keyboard.press("/");
    await expect(search(page)).toBeVisible();
    await expect(search(page).getByRole("textbox", { name: "Що шукати" })).toBeFocused();
    await page.keyboard.type("/ab");
    await expect(search(page).getByRole("textbox", { name: "Що шукати" })).toHaveValue("/ab");
  });

  test("«/» поза колекцією пошук не відкриває", async ({ page }) => {
    await mockAccount(page);
    await page.goto("/settings/status");
    await expect(menu(page)).toBeVisible();
    await page.keyboard.press("/");
    await expect(search(page)).toHaveCount(0);
    await expect(page).toHaveURL("/settings/status");
  });
});

test.describe("лічильник дзвоника", () => {
  const unread = (count: number) => ({ json: { unread: count, items: [] } });

  test("показує число непрочитаних", async ({ page }) => {
    await mockWall(page, []);
    await mockGet(page, "/board/notifications", unread(7));
    await page.goto("/");
    await expect(menu(page).getByRole("button", { name: "Сповіщення, нових: 7" }).locator(".key-count")).toHaveText("7");
  });

  test("понад 99 → «99+»", async ({ page }) => {
    await mockWall(page, []);
    await mockGet(page, "/board/notifications", unread(150));
    await page.goto("/");
    await expect(menu(page).locator(".key-count")).toHaveText("99+");
  });
});

test.describe("розміри екранів", () => {
  for (const size of SIZES) {
    test(`${String(size.width)}×${String(size.height)}: меню в один рядок, підписи цілі, кожен пункт не менший за 44×44`, async ({ page }) => {
      await page.setViewportSize(size);
      await mockWall(page, []);
      await mockAccount(page);
      await page.goto("/settings/status");
      const keys = menu(page).locator("a, button");
      await expect(keys).toHaveCount(6);
      const boxes = await keys.evaluateAll((nodes) => nodes.map((node) => ({ box: node.getBoundingClientRect().toJSON() as DOMRect, clipped: node.scrollWidth > node.clientWidth })));
      expect(new Set(boxes.map(({ box }) => Math.round(box.top))).size).toBe(1);
      for (const { box, clipped } of boxes) {
        expect(clipped).toBe(false);
        expect(box.width).toBeGreaterThanOrEqual(44);
        expect(box.height).toBeGreaterThanOrEqual(44);
        expect(box.right).toBeLessThanOrEqual(size.width);
      }
    });

    test(`${String(size.width)}×${String(size.height)}: меню не закриває заголовок сторінки`, async ({ page }) => {
      await stopClock(page);
      await page.setViewportSize(size);
      await mockGet(page, "/board/waitlist", { json: { items: [] } });
      await page.goto("/wait");
      const heading = page.getByRole("heading", { level: 1, name: "Автопошук" });
      await expect(heading).toBeVisible();
      // Межі самого тексту: сам заголовок — блок на всю ширину.
      const title = await heading.evaluate((node) => {
        const range = document.createRange();
        range.selectNodeContents(node);
        return range.getBoundingClientRect().toJSON() as DOMRect;
      });
      const bar = await menu(page).boundingBox();
      expect(bar).not.toBeNull();
      if (bar === null) return;
      const apart = title.right <= bar.x || title.top >= bar.y + bar.height;
      expect(apart).toBe(true);
    });
  }
});
