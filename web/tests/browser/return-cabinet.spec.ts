import type { Page } from "@playwright/test";

import { openCabinet, openSettings, sectionIndex } from "./support/account";
import { spyWrites, stopClock } from "./support/page";
import { expectScroll, holdEscape, menuLink, mockWaitlist, scrolled, toWaitlist } from "./support/return";
import { expect, test } from "./support/test";
import { mockWall } from "./support/wall";

// Повернення в кабінет: той самий розділ налаштувань і прокрутка, Esc — крок назад.

test.use({ viewport: { width: 1024, height: 500 } });

const waitlist = (page: Page) => page.getByRole("heading", { level: 1, name: "Автопошук" });
const section = (page: Page, name: string) => page.getByRole("heading", { level: 2, name, exact: true });
const overview = (page: Page) => page.getByRole("region", { name: "Наступні перевірки" });
const time = (page: Page) => page.getByRole("textbox", { name: "Лист очікування · час 1" });
const question = (page: Page) => page.getByRole("dialog", { name: "Незбережені зміни" });

async function open(page: Page): Promise<void> {
  await stopClock(page);
  await mockWall(page, []);
  await mockWaitlist(page);
  await openCabinet(page);
}

// Кабінет, у який прийшли з листа очікування: крок назад веде туди.
async function openFromWaitlist(page: Page): Promise<void> {
  await open(page);
  await toWaitlist(page);
  await menuLink(page, "Налаштування").click();
  await expect(overview(page)).toBeVisible();
}

async function scrollDown(page: Page): Promise<number> {
  await page.evaluate(() => { window.scrollTo(0, 150); });
  const place = await scrolled(page);
  expect(place).toBe(150);
  return place;
}

// Незбережена зміна, фокус уже не в полі.
async function changeTime(page: Page): Promise<void> {
  await openSettings(page, "Розклад");
  await time(page).fill("10:30");
  await time(page).blur();
}

test("розділ налаштувань і прокрутка → «Лист очікування» → назад: усе на місці", async ({ page }) => {
  await open(page);
  await openSettings(page, "Розклад");
  const place = await scrollDown(page);
  await toWaitlist(page);
  await page.goBack();
  await expect(section(page, "Розклад")).toBeVisible();
  await expectScroll(page, place);
});

test("розділ відкрито відліком листа, вибрано інший → після повернення той, що вибрали", async ({ page }) => {
  await mockWall(page, []);
  await mockWaitlist(page);
  await openCabinet(page);
  await toWaitlist(page);
  await page.getByRole("button", { name: "Розклад перевірок", exact: true }).click();
  await expect(section(page, "Розклад")).toBeVisible();
  await sectionIndex(page).getByRole("button", { name: "Відтворення", exact: true }).click();
  await toWaitlist(page);
  await page.goBack();
  await expect(section(page, "Відтворення")).toBeVisible();
});

test("налаштування закрили шестернею → після повернення огляд", async ({ page }) => {
  await mockWall(page, []);
  await mockWaitlist(page);
  await openCabinet(page);
  await toWaitlist(page);
  await page.getByRole("button", { name: "Розклад перевірок", exact: true }).click();
  await expect(section(page, "Розклад")).toBeVisible();
  await page.getByRole("button", { name: "Огляд", exact: true }).click();
  await toWaitlist(page);
  await page.goBack();
  await expect(overview(page)).toBeVisible();
  await expect(sectionIndex(page)).toHaveCount(0);
});

test("Esc в огляді: крок назад", async ({ page }) => {
  await openFromWaitlist(page);
  await page.keyboard.press("Escape");
  await expect(waitlist(page)).toBeVisible();
});

test("Esc у налаштуваннях: крок назад", async ({ page }) => {
  await openFromWaitlist(page);
  await openSettings(page, "Розклад");
  await page.keyboard.press("Escape");
  await expect(waitlist(page)).toBeVisible();
});

test("кабінет відкрито за прямим посиланням: Esc веде в колекцію", async ({ page }) => {
  await open(page);
  await page.keyboard.press("Escape");
  await expect(page).toHaveURL("/");
});

test("у полі введення Esc сторінку не закриває, поза полем — крок назад", async ({ page }) => {
  await openFromWaitlist(page);
  await openSettings(page, "Розклад");
  for (const field of [time(page), page.getByRole("combobox").first()]) {
    await field.focus();
    await page.keyboard.press("Escape");
    await expect(field).toBeFocused();
    await expect(page).toHaveURL("/account");
  }
  await page.getByRole("combobox").first().blur();
  await page.keyboard.press("Escape");
  await expect(waitlist(page)).toBeVisible();
});

test("утримана Esc — один крок", async ({ page }) => {
  await openFromWaitlist(page);
  await holdEscape(page, () => expect(waitlist(page)).toBeVisible());
  await expect(page).toHaveURL("/wait");
});

test("є незбережені зміни: Esc показує запитання, нічого не губиться", async ({ page }) => {
  await openFromWaitlist(page);
  await changeTime(page);
  await holdEscape(page, () => expect(question(page)).toBeVisible());
  // Автоповтори не закривають запитання, яке щойно зʼявилося.
  await expect(question(page)).toBeVisible();
  await question(page).getByRole("button", { name: "Залишитися" }).click();
  await expect(time(page)).toHaveValue("10:30");
  await expect(page).toHaveURL("/account");
  // Удруге Esc питає так само. Спершу вікно має зникнути: інакше цей Esc закрив би ще старе.
  await expect(question(page)).toHaveCount(0);
  await time(page).blur();
  await page.keyboard.press("Escape");
  await expect(question(page)).toBeVisible();
  await question(page).getByRole("button", { name: "Відкинути" }).click();
  await expect(waitlist(page)).toBeVisible();
});

test("повернення в кабінет надсилає лише запити GET", async ({ page }) => {
  const writes = await spyWrites(page);
  await openFromWaitlist(page);
  await openSettings(page, "Розклад");
  await toWaitlist(page);
  await page.goBack();
  await expect(section(page, "Розклад")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(waitlist(page)).toBeVisible();
  expect(await writes()).toEqual([]);
});
