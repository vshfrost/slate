import { expectScroll, scrolled, toThirdPart } from "./support/return";
import { expect, mockGet, test } from "./support/test";
import { cardOf } from "./support/title";
import { items, wallLinks } from "./support/wall";
import { mockFiltered, openPanel, pressQuick, quick, sortBox } from "./support/wall-filters";

test.use({ viewport: { width: 1024, height: 600 } });

test("стрілки рухають фокус по сітці: ліворуч-праворуч на одну плитку, вгору-вниз на ряд", async ({ page }) => {
  await mockFiltered(page, () => items(12));
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(12);
  await wallLinks(page).nth(5).focus();
  await page.keyboard.press("ArrowRight");
  await expect(wallLinks(page).nth(6)).toBeFocused();
  await page.keyboard.press("ArrowDown");
  await expect(wallLinks(page).nth(10)).toBeFocused();
  await page.keyboard.press("ArrowLeft");
  await expect(wallLinks(page).nth(9)).toBeFocused();
  await page.keyboard.press("ArrowUp");
  await expect(wallLinks(page).nth(5)).toBeFocused();
});

test("Enter на постері відкриває картку", async ({ page }) => {
  await mockFiltered(page, () => items(8));
  await mockGet(page, "/board/titles/w3", { json: cardOf({ id: "w3", title: "Тайтл 3", available: false }) });
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(8);
  await wallLinks(page).nth(1).focus();
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("region", { name: "Картка тайтла" }).getByRole("heading", { level: 1, name: "Тайтл 3" })).toBeVisible();
});

test("картка → «Назад»: той самий фільтр, порядок, порції й прокрутка", async ({ page }) => {
  const requests = await mockFiltered(page, () => items(100));
  await mockGet(page, "/board/titles/w60", { json: cardOf({ id: "w60", title: "Тайтл 60", available: false }) });
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(24);
  await pressQuick(page, "Не переглянуті");
  const filters = await openPanel(page);
  await filters.getByRole("button", { name: "Серіал" }).click();
  await expect(sortBox(page)).toBeVisible();
  await sortBox(page).selectOption({ label: "Назва" });
  const place = await toThirdPart(page);
  await wallLinks(page).nth(59).evaluate((node) => {
    window.scrollTo(0, 5000);
    (node as HTMLElement).focus({ preventScroll: true });
  });
  const kept = await scrolled(page);
  expect(kept).toBe(place);
  await page.keyboard.press("Enter");
  await expect(page.getByRole("region", { name: "Картка тайтла" }).getByRole("heading", { level: 1, name: "Тайтл 60" })).toBeVisible();
  requests.length = 0;
  await page.goBack();
  await expect(wallLinks(page)).toHaveCount(72);
  await expectScroll(page, place);
  await expect(quick(page, "Не переглянуті")).toHaveAttribute("aria-pressed", "true");
  await expect(sortBox(page)).toHaveValue("title");
  await expect(page.getByRole("button", { name: /^Фільтри/ })).toHaveAccessibleName("Фільтри 1");
  await expect(wallLinks(page).nth(59)).toBeFocused();
  expect(requests.every((url) => url.searchParams.get("quick") === "unwatched" && url.searchParams.get("kind") === "tv" && url.searchParams.get("sort") === "title")).toBe(true);
});
