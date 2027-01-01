import type { Page } from "@playwright/test";

import { spyWrites, stopClock } from "./support/page";
import { card, expectScroll, mockWaitlist, scrolled, toThirdPart, toWaitlist } from "./support/return";
import { expect, mockGet, test } from "./support/test";
import { cardOf } from "./support/title";
import { items, mockWall, offsets, wallLinks, wallPart } from "./support/wall";

// Повернення в колекцію: те саме місце, з якого пішли.

test.use({ viewport: { width: 1024, height: 600 } });

async function openWall(page: Page, all = items(100)) {
  await stopClock(page);
  const requests = await mockWall(page, all);
  await mockWaitlist(page);
  await page.goto("/");
  return requests;
}

// Відкриває з клавіатури картку постера, верх якого вже за краєм вікна: прокрутка при цьому не міняється.
async function openCutPoster(page: Page) {
  // 53-й постер: від нього до низу третьої порції далі за запас підвантаження (800 px), четверта не вантажиться.
  const poster = wallLinks(page).nth(52);
  const id = 53;
  await mockGet(page, `/board/titles/w${String(id)}`, { json: cardOf({ id: `w${String(id)}`, title: `Тайтл ${String(id)}`, available: false }) });
  await poster.evaluate((node) => {
    window.scrollTo(0, node.getBoundingClientRect().top + window.scrollY + 100);
    (node as HTMLElement).focus({ preventScroll: true });
  });
  const place = await scrolled(page);
  await page.keyboard.press("Enter");
  await expect(card(page).getByRole("heading", { level: 1, name: "Тайтл 53" })).toBeVisible();
  return { poster, place };
}

test("третя порція → «Лист очікування» → «Назад» браузера: ті самі порції й та сама прокрутка", async ({ page }) => {
  const requests = await openWall(page);
  const place = await toThirdPart(page);
  await toWaitlist(page);
  requests.length = 0;
  await page.goBack();
  await expect(wallLinks(page)).toHaveCount(72);
  await expectScroll(page, place);
  expect(offsets(requests)).toEqual(["0", "24", "48"]);
});

test("з колекції пішли «Вперед» браузера → «Назад»: прокрутка та сама", async ({ page }) => {
  await openWall(page);
  await toWaitlist(page);
  await page.goBack();
  const place = await toThirdPart(page);
  await page.goForward();
  await expect(page.getByRole("heading", { level: 1, name: "Лист очікування" })).toBeVisible();
  await page.goBack();
  await expect(wallLinks(page)).toHaveCount(72);
  await expectScroll(page, place);
});

test("картка → «Назад» браузера: фокус на тому самому постері, сторінка до нього не підстрибує", async ({ page }) => {
  await openWall(page);
  await toThirdPart(page);
  const { poster, place } = await openCutPoster(page);
  await page.goBack();
  await expect(card(page)).toHaveCount(0);
  await expect(poster).toBeFocused();
  await expectScroll(page, place);
});

test("картка → «Лист очікування» → назад двічі: ті самі порції, прокрутка й фокус на постері", async ({ page }) => {
  await openWall(page);
  await toThirdPart(page);
  const { poster, place } = await openCutPoster(page);
  await toWaitlist(page);
  await page.goBack();
  await expect(card(page).getByRole("heading", { level: 1, name: "Тайтл 53" })).toBeVisible();
  await page.goBack();
  await expect(wallLinks(page)).toHaveCount(72);
  await expect(poster).toBeFocused();
  await expectScroll(page, place);
});

test("порція під час відновлення не завантажилась → видно вже отримане й «Повторити»", async ({ page }) => {
  await stopClock(page);
  let fail = false;
  await mockWall(page, (url) => {
    if (url.searchParams.get("offset") === "24" && fail) return { status: 500, json: { code: "internal_error" } };
    return wallPart(url, items(100));
  });
  await mockWaitlist(page);
  await page.goto("/");
  await toThirdPart(page);
  await toWaitlist(page);
  fail = true;
  await page.goBack();
  const alert = page.getByRole("alert");
  await expect(alert).toContainText("Не вдалося підвантажити");
  await expect(wallLinks(page)).toHaveCount(24);
  fail = false;
  await alert.getByRole("button", { name: "Повторити" }).click();
  await expect(wallLinks(page)).toHaveCount(48);
});

test("поки людини не було, тайтлів поменшало → показано наявні, помилки нема", async ({ page }) => {
  const all = items(100);
  await openWall(page, all);
  await toThirdPart(page);
  await toWaitlist(page);
  all.splice(60);
  await page.goBack();
  await expect(wallLinks(page)).toHaveCount(60);
  await expect(page.getByRole("alert")).toHaveCount(0);
});

test("повернення в колекцію через картку надсилає лише запити GET", async ({ page }) => {
  const writes = await spyWrites(page);
  await openWall(page);
  await toThirdPart(page);
  const { poster } = await openCutPoster(page);
  await toWaitlist(page);
  await page.goBack();
  await expect(card(page).getByRole("heading", { level: 1, name: "Тайтл 53" })).toBeVisible();
  await page.goBack();
  await expect(poster).toBeFocused();
  expect(await writes()).toEqual([]);
});
