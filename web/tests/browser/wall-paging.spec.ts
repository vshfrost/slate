import type { Page } from "@playwright/test";

import type { WallItem } from "../../src/api";
import { expect, test } from "./support/test";
import { item, items, mockWall, offsets, wallLinks, wallPart } from "./support/wall";

const REFRESH_MS = 5000;

// Низьке вікно: перша частина (48 тайтлів) вища за екран разом із запасом підвантаження (800 px).
test.use({ viewport: { width: 1024, height: 600 } });

const scrollTo = (page: Page, edge: "top" | "bottom") =>
  page.evaluate((to) => {
    window.scrollTo(0, to === "top" ? 0 : document.documentElement.scrollHeight);
  }, edge);

// Чекає кадр, у якому спрацьовують спостерігачі за прокруткою. Через IntersectionObserver,
// а не requestAnimationFrame: той зупиняє годинник тесту.
const rendered = (page: Page) =>
  page.evaluate(
    () =>
      new Promise<void>((resolve) => {
        const observer = new IntersectionObserver(() => {
          observer.disconnect();
          resolve();
        });
        observer.observe(document.body);
      }),
  );

// Час стоїть, доки тест сам його не посуне.
async function stopClock(page: Page): Promise<void> {
  await page.clock.install({ time: new Date("2026-01-01T00:00:00Z") });
  await page.clock.pauseAt(new Date("2026-01-01T01:00:00Z"));
}

test("прокрутка до низу → наступна частина дописується до наявних", async ({ page }) => {
  const requests = await mockWall(page, items(100));
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(48);
  await rendered(page);
  expect(offsets(requests)).toEqual(["0"]);
  await scrollTo(page, "bottom");
  await expect(wallLinks(page)).toHaveCount(96);
  expect(offsets(requests)).toEqual(["0", "48"]);
  await expect(wallLinks(page).nth(0)).toHaveAccessibleName("Тайтл 1");
  await expect(wallLinks(page).nth(48)).toHaveAccessibleName("Тайтл 49");
});

test("усе завантажено → більше не питає", async ({ page }) => {
  const requests = await mockWall(page, items(100));
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(48);
  await scrollTo(page, "bottom");
  await expect(wallLinks(page)).toHaveCount(96);
  await scrollTo(page, "bottom");
  await expect(wallLinks(page)).toHaveCount(100);
  await scrollTo(page, "top");
  await rendered(page);
  await scrollTo(page, "bottom");
  await rendered(page);
  expect(offsets(requests)).toEqual(["0", "48", "96"]);
});

test("короткий список → наступної частини не просить", async ({ page }) => {
  const requests = await mockWall(page, items(2));
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(2);
  await scrollTo(page, "bottom");
  await rendered(page);
  expect(offsets(requests)).toEqual(["0"]);
});

test("збій наступної частини → наявне лишається, є «Повторити», і повтор дописує частину", async ({ page }) => {
  let fail = true;
  await mockWall(page, (url) => {
    if (url.searchParams.get("offset") === "48" && fail) return { status: 500, json: { code: "internal_error" } };
    return wallPart(url, items(100));
  });
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(48);
  await scrollTo(page, "bottom");
  const alert = page.getByRole("alert");
  await expect(alert).toContainText("Не вдалося підвантажити");
  await expect(wallLinks(page)).toHaveCount(48);
  fail = false;
  await alert.getByRole("button", { name: "Повторити" }).click();
  await expect(wallLinks(page)).toHaveCount(96);
  await expect(alert).toHaveCount(0);
});

test("низ досягнуто під час фонового оновлення → наступна частина підвантажується без нової прокрутки", async ({ page }) => {
  let release: () => void = () => undefined;
  const held = new Promise<void>((resolve) => {
    release = resolve;
  });
  let fromStart = 0;
  const requests = await mockWall(page, async (url) => {
    // Другий запит від початку стіни — фонове оновлення: відповідь чекає, доки тест її не відпустить.
    if (url.searchParams.get("offset") === "0" && ++fromStart === 2) await held;
    return wallPart(url, items(100));
  });
  await stopClock(page);
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(48);
  await page.clock.runFor(REFRESH_MS);
  await expect.poll(() => offsets(requests)).toEqual(["0", "0"]);
  await scrollTo(page, "bottom");
  await rendered(page);
  expect(offsets(requests)).toEqual(["0", "0"]);
  release();
  await expect(wallLinks(page)).toHaveCount(96);
  expect(offsets(requests)).toEqual(["0", "0", "48"]);
});

test("стіна була порожня, тайтл додали → він з'являється без перезавантаження сторінки", async ({ page }) => {
  const all: WallItem[] = [];
  await mockWall(page, all);
  await stopClock(page);
  await page.goto("/");
  await expect(page.getByRole("status")).toHaveText("Тут поки нічого немає");
  all.push(item(1, { title: "Дюна" }));
  await page.clock.runFor(REFRESH_MS);
  await expect(wallLinks(page)).toHaveAccessibleName("Дюна");
});

test("зі стіни зник останній тайтл → «Тут поки нічого немає»", async ({ page }) => {
  const all = items(1);
  await mockWall(page, all);
  await stopClock(page);
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(1);
  all.length = 0;
  await page.clock.runFor(REFRESH_MS);
  await expect(page.getByRole("status")).toHaveText("Тут поки нічого немає");
  await expect(page.getByRole("link", { name: "Тайтл 1" })).toHaveCount(0);
});
