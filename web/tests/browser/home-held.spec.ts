import { cardOf } from "./support/title";
import { stopClock } from "./support/page";
import { expect, mockGet, test } from "./support/test";
import { item, items, mockWall, wallLinks, wallPart } from "./support/wall";
import type { WallItem } from "../../src/api";

// Те, що головна вже вміє: порожня колекція, збої сервісів, живе оновлення, клавіатура.

const REFRESH_MS = 5000;

test("порожня колекція → «Тут поки нічого немає»", async ({ page }) => {
  await mockWall(page, []);
  await page.goto("/");
  await expect(page.getByRole("status")).toHaveText("Тут поки нічого немає");
});

test("slate не відповідає → зрозуміле повідомлення й «Повторити»", async ({ page }) => {
  await mockWall(page, () => "offline");
  await page.goto("/");
  await expect(page.getByRole("alert")).toContainText("Не вдалося завантажити");
  await expect(page.getByRole("button", { name: "Повторити" })).toBeVisible();
});

test("TorrServer мовчить → стіна на місці й сказано, що саме не відповідає", async ({ page }) => {
  await mockWall(page, (url) => wallPart(url, items(2), ["torrserver"]));
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(2);
  await expect(page.getByText(/TorrServer не відповідає/)).toBeVisible();
});

test("стіна оновлюється сама: відсоток змінився, прокрутка й фокус на місці", async ({ page }) => {
  await page.setViewportSize({ width: 1194, height: 834 });
  const all: WallItem[] = items(24).map((entry, n) => (n === 5 ? { ...entry, downloading: 10 } : entry));
  await mockWall(page, all);
  await stopClock(page);
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(24);
  const focused = wallLinks(page).nth(8);
  await focused.focus();
  await page.evaluate(() => {
    window.scrollTo(0, 400);
  });
  const before = await page.evaluate(() => window.scrollY);
  all[5] = item(6, { downloading: 60 });
  await page.clock.runFor(REFRESH_MS);
  await expect(wallLinks(page).nth(5)).toHaveAccessibleName(/60%/);
  await expect(focused).toBeFocused();
  expect(await page.evaluate(() => window.scrollY)).toBe(before);
});

test("з клавіатури: Tab доходить до постера, фокус видно, Enter відкриває картку", async ({ page }) => {
  await mockWall(page, [item(1, { title: "Дюна" })]);
  await page.route(
    (url) => url.pathname === "/board/titles/w1",
    (route) => route.fulfill({ status: 404, json: {} }),
  );
  await page.goto("/");
  const card = wallLinks(page);
  await expect(card).toBeVisible();
  await page.getByRole("link", { name: "Налаштування" }).focus();
  await page.keyboard.press("Tab");
  await expect(card).toBeFocused();
  await expect(card).toHaveCSS("outline-style", "solid");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/title\/w1$/);
});

test("збій першої порції → «Не вдалося завантажити» і «Повторити», повтор показує стіну", async ({ page }) => {
  let calls = 0;
  await mockWall(page, (url) => (++calls === 1 ? { status: 500, json: { code: "internal_error" } } : wallPart(url, items(3))));
  await page.goto("/");
  await expect(page.getByRole("alert")).toContainText("Не вдалося завантажити");
  await page.getByRole("button", { name: "Повторити" }).click();
  await expect(wallLinks(page)).toHaveCount(3);
});

test.describe("дотик", () => {
  test.use({ hasTouch: true, isMobile: true, viewport: { width: 834, height: 1194 } });

  test("перший дотик відкриває картку, а не показує назву", async ({ page }) => {
    await mockWall(page, [item(1, { title: "Дюна", available: true })]);
    await mockGet(page, "/board/titles/w1", { json: cardOf({ id: "w1", title: "Дюна", available: false }) });
    await page.goto("/");
    await wallLinks(page).tap();
    await expect(page).toHaveURL(/\/title\/w1$/);
    await expect(page.getByRole("heading", { level: 1, name: "Дюна" })).toBeVisible();
  });
});
