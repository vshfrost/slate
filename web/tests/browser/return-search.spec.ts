import type { Page } from "@playwright/test";

import { spyWrites, stopClock } from "./support/page";
import { card, expectOffset, holdEscape, mockWaitlist, offsetOf, toWaitlist } from "./support/return";
import { row, searchView } from "./support/search";
import { expect, mockGet, mockSend, test } from "./support/test";
import { cardOf, openTitle } from "./support/title";
import { item, mockWall, wallLinks } from "./support/wall";

// Повернення у видачу пошуку й вихід із неї.

test.use({ viewport: { width: 1024, height: 600 } });

const rows = Array.from({ length: 14 }, (_, n) => row(n + 1, `1080p №${String(n + 1)}`, "Toloka"));
const view = searchView({ groups: [{ heading: "Українською", rows }] });

const heading = (page: Page) => page.getByRole("heading", { level: 1, name: "Дюна: Частина друга" });
const sheet = (page: Page) => page.getByRole("dialog", { name: "Дюна: Частина друга" });
// «Технічні характеристики» версії: розгортають швидкість і факти про файл.
const summary = (page: Page, n: number) => page.getByRole("listitem", { name: `1080p №${String(n)} · Toloka`, exact: true }).getByRole("button", { name: "Технічні характеристики" });

const mockSearch = (page: Page, id: string, current = () => view) =>
  mockGet(page, `/board/searches/${id}`, () => ({ json: { ...current(), id } }));

// Видача за прямим посиланням.
async function openDirect(page: Page, current = () => view): Promise<void> {
  await stopClock(page);
  await mockWaitlist(page);
  await mockWall(page, [item(1, { title: "Матриця" })]);
  await mockSearch(page, "abc", current);
  await page.goto("/search/abc");
  await expect(heading(page)).toBeVisible();
}

// Видача, відкрита з картки «Знайти роздачу». `ids` — які пошуки по черзі заводить сервер.
async function openFromCard(page: Page, current = () => view, ids = ["abc"]) {
  await stopClock(page);
  await mockWaitlist(page);
  await mockWall(page, []);
  let started = 0;
  const posts = await mockSend(page, "POST", "/board/searches", () => ({ json: { id: ids[started++] ?? "" } }));
  for (const id of ids) await mockSearch(page, id, current);
  await openTitle(page, cardOf({ available: false, releases: [] }));
  await card(page).getByRole("button", { name: "Знайти роздачу" }).click();
  await expect(heading(page)).toBeVisible();
  return posts;
}

type Way = [string, (page: Page) => Promise<unknown>];
const CLOSE: Way = ["«Закрити»", (page) => sheet(page).getByRole("button", { name: "Закрити" }).click()];
const ESCAPE: Way = ["Esc", (page) => page.keyboard.press("Escape")];
const BACK: Way = ["«Назад» браузера", (page) => page.goBack()];

async function expectCard(page: Page): Promise<void> {
  await expect(page).toHaveURL("/title/t1");
  await expect(card(page).getByRole("heading", { level: 1, name: "Дюна" })).toBeVisible();
}

// Розгортає сьому роздачу, гортає `part` і повертає, де опинилися.
async function expandAndScroll(page: Page, part: string): Promise<number> {
  await summary(page, 7).click();
  await expect(summary(page, 7)).toHaveAttribute("aria-expanded", "true");
  await page.locator(part).evaluate((node) => { node.scrollTop = 250; });
  const place = await offsetOf(page.locator(part));
  expect(place).toBe(250);
  return place;
}

const PARTS: [string, boolean, string][] = [
  ["з постером", true, ".sheet-panel"],
  ["за текстом, без постера", false, ".sheet"],
];

for (const [name, chosen, part] of PARTS) {
  test(`видача ${name} → «Лист очікування» → назад: та сама роздача розгорнута, прокрутка та сама`, async ({ page }) => {
    await openDirect(page, () => ({ ...view, chosen }));
    const place = await expandAndScroll(page, part);
    await toWaitlist(page);
    await page.goBack();
    await expect(summary(page, 7)).toHaveAttribute("aria-expanded", "true");
    await expect(page.getByRole("button", { name: "Технічні характеристики", expanded: true })).toHaveCount(1);
    await expectOffset(page.locator(part), place);
  });
}

test.describe("видачу відкрито з картки", () => {
  for (const [name, leave] of [CLOSE, ESCAPE]) {
    test(`${name}: крок назад у картку`, async ({ page }) => {
      await openFromCard(page);
      await leave(page);
      await expectCard(page);
      // Саме крок назад, а не нова адреса: «Вперед» повертає видачу.
      await page.goForward();
      await expect(heading(page)).toBeVisible();
    });
  }

  for (const [name, leave] of [CLOSE, BACK]) {
    test(`після «Повторити» ${name} теж веде в картку`, async ({ page }) => {
      let expired = true;
      await openFromCard(page, () => (expired ? { ...view, status: "expired", message: "Пошук застарів." } : view), ["abc", "def"]);
      expired = false;
      await page.getByRole("button", { name: "Повторити" }).click();
      await expect(page).toHaveURL("/search/def");
      await expect(heading(page)).toBeVisible();
      await leave(page);
      await expectCard(page);
    });
  }

  test("утримана Esc — один крок: лишаємося на картці", async ({ page }) => {
    await openFromCard(page);
    await holdEscape(page, () => expect(card(page)).toBeVisible());
    await expectCard(page);
  });

  test("повернення у видачу й вихід із неї надсилають лише запити GET", async ({ page }) => {
    const writes = await spyWrites(page);
    await openFromCard(page);
    await toWaitlist(page);
    await page.goBack();
    await expect(heading(page)).toBeVisible();
    await sheet(page).getByRole("button", { name: "Закрити" }).click();
    await expectCard(page);
    // Єдиний запит зі зміною — пошук, який людина сама запустила з картки.
    expect((await writes()).map((call) => `${call.method} ${call.path}`)).toEqual(["POST /board/searches"]);
  });
});

test.describe("видачу відкрито з картки: «Назад» браузера", () => {
  test("крок назад у картку", async ({ page }) => {
    await openFromCard(page);
    await page.goBack();
    await expectCard(page);
  });
});

test.describe("видачу відкрито за прямим посиланням", () => {
  for (const [name, leave] of [CLOSE, ESCAPE]) {
    test(`${name}: веде в колекцію`, async ({ page }) => {
      await openDirect(page);
      await leave(page);
      await expect(page).toHaveURL("/");
      await expect(wallLinks(page)).toHaveCount(1);
    });
  }

  test("після «Повторити» «Закрити» веде в колекцію", async ({ page }) => {
    let expired = true;
    await mockSend(page, "POST", "/board/searches", { json: { id: "def" } });
    await mockSearch(page, "def");
    await openDirect(page, () => (expired ? { ...view, status: "expired", message: "Пошук застарів." } : view));
    expired = false;
    await page.getByRole("button", { name: "Повторити" }).click();
    await expect(page).toHaveURL("/search/def");
    await sheet(page).getByRole("button", { name: "Закрити" }).click();
    await expect(page).toHaveURL("/");
  });
});

test("пошук за цей час застарів → повідомлення й «Повторити», новий пошук сам не запускається", async ({ page }) => {
  const writes = await spyWrites(page);
  let expired = false;
  await openDirect(page, () => (expired ? { ...view, status: "expired", message: "Пошук застарів." } : view));
  await expandAndScroll(page, ".sheet-panel");
  await toWaitlist(page);
  expired = true;
  await page.goBack();
  await expect(sheet(page).getByRole("status")).toHaveText("Пошук застарів.");
  await expect(page.getByRole("button", { name: "Повторити" })).toBeVisible();
  await page.clock.runFor(10_000);
  expect(await writes()).toEqual([]);
});
