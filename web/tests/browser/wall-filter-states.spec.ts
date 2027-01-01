import { rendered, stopClock } from "./support/page";
import { toThirdPart } from "./support/return";
import { expect, test } from "./support/test";
import { items, mockWall, wallLinks, wallPart } from "./support/wall";
import { lastFilters, mockFiltered, named, openPanel, pressQuick, quick } from "./support/wall-filters";

const REFRESH_MS = 5000;

test.use({ viewport: { width: 1024, height: 600 } });

test("зміна фільтра → список з першої порції, а не з місця, де були", async ({ page }) => {
  const requests = await mockFiltered(page, (params) => (params.has("quick") ? items(100).slice(0, 60) : items(100)));
  await page.goto("/");
  await toThirdPart(page);
  requests.length = 0;
  await pressQuick(page, "Не переглянуті");
  await expect(wallLinks(page)).toHaveCount(24);
  expect(requests.map((url) => url.searchParams.get("offset"))).toEqual(["0"]);
  expect(await page.evaluate(() => window.scrollY)).toBe(0);
});

test("запізніла відповідь старого фільтра нового списку не замінює", async ({ page }) => {
  let release: () => void = () => undefined;
  const held = new Promise<void>((resolve) => {
    release = resolve;
  });
  const requests = await mockWall(page, async (url) => {
    const which = url.searchParams.get("quick");
    if (which === "unwatched") await held;
    return wallPart(url, which === "new_episodes" ? named("Нова серія") : which === "unwatched" ? named("Старий") : items(3));
  });
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(3);
  await pressQuick(page, "Не переглянуті");
  await expect.poll(() => requests.some((url) => url.searchParams.get("quick") === "unwatched")).toBe(true);
  await pressQuick(page, "Нові серії");
  await expect(wallLinks(page)).toHaveAccessibleName("Нова серія Недоступно");
  release();
  await rendered(page);
  await rendered(page);
  await expect(wallLinks(page)).toHaveAccessibleName("Нова серія Недоступно");
  await expect(quick(page, "Нові серії")).toHaveAttribute("aria-pressed", "true");
});

test("опитування раз на 5 секунд не скидає ні фільтра, ні прокрутки", async ({ page }) => {
  const requests = await mockFiltered(page, (params) => (params.get("kind") === "tv" ? items(100) : items(10)));
  await stopClock(page);
  await page.goto("/");
  const filters = await openPanel(page);
  await filters.getByRole("button", { name: "Серіал" }).click();
  await expect(wallLinks(page)).toHaveCount(24);
  await page.evaluate(() => { window.scrollTo(0, 300); });
  const before = await page.evaluate(() => window.scrollY);
  requests.length = 0;
  await page.clock.runFor(REFRESH_MS);
  await expect.poll(() => requests.length).toBeGreaterThan(0);
  expect(requests.map((url) => url.searchParams.get("kind"))).toEqual(requests.map(() => "tv"));
  await expect(wallLinks(page)).toHaveCount(24);
  expect(lastFilters(requests)).toEqual({ kind: "tv", sort: "relevance" });
  await expect(page.getByRole("button", { name: "Серіал", pressed: true })).toBeVisible();
  expect(await page.evaluate(() => window.scrollY)).toBe(before);
});

test("за фільтрами нічого → «Нічого за цими фільтрами» зі «Скинути», що повертає список", async ({ page }) => {
  const requests = await mockFiltered(page, (params) => (params.has("quick") ? [] : items(3)));
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(3);
  await pressQuick(page, "Нові серії");
  await expect(page.getByRole("status")).toContainText("Нічого за цими фільтрами");
  await expect(quick(page, "Нові серії")).toBeVisible();
  await page.getByRole("status").getByRole("button", { name: "Скинути" }).click();
  await expect(wallLinks(page)).toHaveCount(3);
  expect(lastFilters(requests)).toEqual({ sort: "relevance" });
  await expect(quick(page, "Усі")).toHaveAttribute("aria-pressed", "true");
});

test("збій першої порції після зміни фільтра → помилка з «Повторити», фільтр лишається", async ({ page }) => {
  let fail = true;
  await mockWall(page, (url) => {
    if (url.searchParams.get("quick") === "unwatched" && fail) return { status: 500, json: { code: "internal_error" } };
    return wallPart(url, items(3));
  });
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(3);
  await pressQuick(page, "Не переглянуті");
  const alert = page.getByRole("alert");
  await expect(alert).toContainText("Не вдалося завантажити");
  await expect(quick(page, "Не переглянуті")).toHaveAttribute("aria-pressed", "true");
  fail = false;
  await alert.getByRole("button", { name: "Повторити" }).click();
  await expect(wallLinks(page)).toHaveCount(3);
  await expect(quick(page, "Не переглянуті")).toHaveAttribute("aria-pressed", "true");
});

test("збій наступної порції при фільтрі → наявне лишається, «Повторити» дописує", async ({ page }) => {
  let fail = true;
  await mockWall(page, (url) => {
    if (url.searchParams.get("offset") === "24" && fail) return { status: 500, json: { code: "internal_error" } };
    return wallPart(url, items(100));
  });
  await page.goto("/");
  await pressQuick(page, "Нові серії");
  await expect(wallLinks(page)).toHaveCount(24);
  await page.evaluate(() => { window.scrollTo(0, document.documentElement.scrollHeight); });
  const alert = page.getByRole("alert");
  await expect(alert).toContainText("Не вдалося підвантажити");
  await expect(wallLinks(page)).toHaveCount(24);
  fail = false;
  await alert.getByRole("button", { name: "Повторити" }).click();
  await expect(wallLinks(page)).toHaveCount(48);
});
