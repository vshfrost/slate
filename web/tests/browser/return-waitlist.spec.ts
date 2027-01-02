import type { Page } from "@playwright/test";

import { account } from "./support/account";
import { bell, noticesWindow } from "./support/notices";
import { rendered, spyWrites, stopClock } from "./support/page";
import { expectOffset, expectScroll, holdEscape, menuLink, offsetOf, scrolled } from "./support/return";
import { expect, mockGet, test } from "./support/test";
import { ACCOUNT, builder, entry, NEXT_CHECK, openWaitlist } from "./support/waitlist";
import { mockWall } from "./support/wall";

// Повернення в лист очікування: та сама група й прокрутка, Esc — крок назад.

test.use({ viewport: { width: 1024, height: 500 } });

const many = () => Array.from({ length: 24 }, (_, n) => entry({ id: `w${String(n + 1)}`, title: `Фільм ${String(n + 1)}` }));

const title = (page: Page) => page.getByRole("heading", { level: 1, name: "Лист очікування" });
const posters = (page: Page) => page.getByRole("list", { name: "Постери" });
const group = (page: Page) => page.getByRole("button", { name: /^Очікуємо/ });
const dialogs = (page: Page) => page.getByRole("dialog");

async function open(page: Page, list = many()): Promise<void> {
  await stopClock(page);
  await mockWall(page, []);
  await openWaitlist(page, list);
}

async function toCabinet(page: Page): Promise<void> {
  await menuLink(page, "Налаштування").click();
  await expect(page.getByRole("heading", { level: 1, name: "Кабінет" })).toBeVisible();
}

// Лист, у який прийшли з кабінету: крок назад веде туди.
async function openFromCabinet(page: Page, list = many()): Promise<void> {
  await open(page, list);
  await toCabinet(page);
  await menuLink(page, "Автопошук").click();
  await expect(posters(page)).toBeVisible();
}

type Place = { page: number; row: number };

// Група «Очікуємо», сторінка прогорнута вниз, а ряд постерів — вправо.
async function choose(page: Page): Promise<Place> {
  await group(page).click();
  await expect(group(page)).toHaveAttribute("aria-pressed", "true");
  await page.evaluate(() => { window.scrollTo(0, 120); });
  await posters(page).evaluate((node) => { node.scrollLeft = 900; });
  const place = { page: await scrolled(page), row: await offsetOf(posters(page), "scrollLeft") };
  expect(place.page).toBe(120);
  expect(place.row).toBeGreaterThan(500);
  return place;
}

async function expectChosen(page: Page, place: Place): Promise<void> {
  await expect(group(page)).toHaveAttribute("aria-pressed", "true");
  await expectOffset(posters(page), place.row, "scrollLeft");
  await expectScroll(page, place.page);
}

// Відкриває запис, не прокручуючи ряд до постера.
async function openEntry(page: Page, name = "Фільм 5"): Promise<void> {
  await posters(page).getByRole("button", { name, exact: true }).evaluate((node) => { (node as HTMLElement).click(); });
  await expect(builder(page, name)).toBeVisible();
}

const closeEntry = async (page: Page, name = "Фільм 5") => {
  await builder(page, name).getByRole("button", { name: "Закрити", exact: true }).click();
  await expect(dialogs(page)).toHaveCount(0);
};

test("група й прокрутка в обох напрямках → інший розділ → «Назад»: усе на місці", async ({ page }) => {
  await open(page);
  const place = await choose(page);
  await toCabinet(page);
  await page.goBack();
  await expectChosen(page, place);
});

// Відлік із часом вищий за порожній: прокрутка, відновлена до відповіді, зʼїхала б на різницю.
test("час наступної перевірки прийшов пізніше за список: прокрутка однаково та сама", async ({ page }) => {
  await open(page);
  const place = await choose(page);
  await toCabinet(page);
  let answer: () => void = () => undefined;
  const held = new Promise<void>((resolve) => { answer = resolve; });
  await mockGet(page, ACCOUNT, async () => {
    await held;
    return { json: account({ next_checks: { waitlist: NEXT_CHECK, series: NEXT_CHECK } }) };
  });
  await page.goBack();
  await expect(posters(page)).toBeVisible();
  await rendered(page);
  answer();
  await expect(page.getByRole("button", { name: /^До перевірки/ })).toBeVisible();
  await expectChosen(page, place);
});

test("з листа пішли «Вперед» браузера → «Назад»: група й прокрутка ті самі", async ({ page }) => {
  await open(page);
  await toCabinet(page);
  await page.goBack();
  await expect(posters(page)).toBeVisible();
  const place = await choose(page);
  await page.goForward();
  await expect(page.getByRole("heading", { level: 1, name: "Кабінет" })).toBeVisible();
  await page.goBack();
  await expectChosen(page, place);
});

test("із відкритого запису в інший розділ → «Назад» → закрити: група й прокрутка ті самі", async ({ page }) => {
  await open(page);
  const place = await choose(page);
  await openEntry(page);
  await toCabinet(page);
  await page.goBack();
  await expect(builder(page, "Фільм 5")).toBeVisible();
  await closeEntry(page);
  await expectChosen(page, place);
});

test("запис за цей час зник: показано список, помилки нема", async ({ page }) => {
  const list = many();
  await open(page, list);
  const place = await choose(page);
  await openEntry(page);
  await toCabinet(page);
  list.splice(4, 1);
  await page.goBack();
  await expect(page).toHaveURL("/wait?group=waiting");
  await expect(posters(page).getByRole("button")).toHaveCount(23);
  await expect(dialogs(page)).toHaveCount(0);
  await expect(page.getByRole("alert")).toHaveCount(0);
  await expectChosen(page, place);
});

test("Esc у листі: крок назад", async ({ page }) => {
  await openFromCabinet(page);
  await page.keyboard.press("Escape");
  await expect(page).toHaveURL("/settings/schedule");
});

test("відкрили й закрили запис → Esc веде на попередній розділ, а не знову в лист", async ({ page }) => {
  await openFromCabinet(page);
  await openEntry(page);
  await closeEntry(page);
  await page.keyboard.press("Escape");
  await expect(page).toHaveURL("/settings/schedule");
});

test("лист відкрито за прямим посиланням: Esc веде в колекцію", async ({ page }) => {
  await open(page);
  await page.keyboard.press("Escape");
  await expect(page).toHaveURL("/");
});

test("пряме посилання, потім інша група: Esc однаково веде в колекцію", async ({ page }) => {
  await open(page);
  await group(page).click();
  await expect(page).toHaveURL("/wait?group=waiting");
  await page.keyboard.press("Escape");
  await expect(page).toHaveURL("/");
});

test("утримана Esc — один крок", async ({ page }) => {
  await openFromCabinet(page);
  await holdEscape(page, () => expect(page).toHaveURL("/settings/schedule"));
  await expect(page).toHaveURL("/settings/schedule");
});

test("повернення в лист надсилає лише запити GET", async ({ page }) => {
  const writes = await spyWrites(page);
  await openFromCabinet(page);
  await openEntry(page);
  await toCabinet(page);
  await page.goBack();
  await closeEntry(page);
  await expect(posters(page)).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page).toHaveURL("/settings/schedule");
  expect(await writes()).toEqual([]);
});

test("відкрили запис і закрили: група й прокрутка ті самі", async ({ page }) => {
  await open(page);
  const place = await choose(page);
  await openEntry(page);
  await closeEntry(page);
  await expectChosen(page, place);
});

test("запис зник, а повернулися в лист: список без нього, помилки нема", async ({ page }) => {
  const list = many();
  await open(page, list);
  await openEntry(page);
  await closeEntry(page);
  await toCabinet(page);
  list.splice(4, 1);
  await page.goBack();
  await expect(posters(page).getByRole("button")).toHaveCount(23);
  await expect(page.getByRole("alert")).toHaveCount(0);
});

test("над листом відкрито запис: утримана Esc закриває лише його", async ({ page }) => {
  await openFromCabinet(page);
  await openEntry(page);
  await holdEscape(page, () => expect(dialogs(page)).toHaveCount(0));
  await expect(page).toHaveURL("/wait");
  await expect(title(page)).toBeVisible();
});

test("над листом відкрито сповіщення: Esc закриває лише вікно", async ({ page }) => {
  await openFromCabinet(page);
  await bell(page).click();
  await expect(noticesWindow(page)).toBeVisible();
  await holdEscape(page, () => expect(noticesWindow(page)).toHaveCount(0));
  await expect(page).toHaveURL("/wait");
});

test("у записі незбережені зміни: Esc питає, нічого не губиться", async ({ page }) => {
  await openFromCabinet(page);
  await openEntry(page);
  const resolution = builder(page, "Фільм 5").getByRole("button", { name: "4K", exact: true });
  await resolution.click();
  await page.keyboard.press("Escape");
  const question = page.getByRole("dialog", { name: "Незбережені зміни" });
  await expect(question).toBeVisible();
  await question.getByRole("button", { name: "Залишитися" }).click();
  await expect(resolution).toHaveAttribute("aria-pressed", "false");
  await expect(page).toHaveURL("/wait?entry=w5");
});
