import type { Page } from "@playwright/test";

import { mockAccount, mockSettings, openCabinet, openSettings, sectionLink } from "./support/account";
import { spyWrites, stopClock } from "./support/page";
import { expectScroll, holdEscape, menuLink, mockWaitlist, scrolled, toWaitlist } from "./support/return";
import { expect, test } from "./support/test";
import { mockWall } from "./support/wall";

// Повернення в налаштування: той самий розділ і прокрутка, Esc — крок назад.

test.use({ viewport: { width: 1024, height: 500 } });

const waitlist = (page: Page) => page.getByRole("heading", { level: 1, name: "Автопошук" });
const section = (page: Page, name: string) => page.getByRole("heading", { level: 2, name, exact: true });
const time = (page: Page) => page.getByRole("textbox", { name: "Лист очікування · час 1" });
const question = (page: Page) => page.getByRole("dialog", { name: "Незбережені зміни" });

async function open(page: Page): Promise<void> {
  await stopClock(page);
  await mockWall(page, []);
  await mockWaitlist(page);
  await openCabinet(page);
}

// Налаштування, у які прийшли з листа очікування: крок назад веде туди.
async function openFromWaitlist(page: Page): Promise<void> {
  await stopClock(page);
  await mockWall(page, []);
  await mockWaitlist(page);
  await mockAccount(page);
  await mockSettings(page);
  await page.goto("/wait");
  await expect(waitlist(page)).toBeVisible();
  await menuLink(page, "Налаштування").click();
  await expect(section(page, "Розклад перевірок")).toBeVisible();
}

async function scrollDown(page: Page): Promise<number> {
  await page.evaluate(() => { window.scrollTo(0, 150); });
  const place = await scrolled(page);
  expect(place).toBe(150);
  return place;
}

// Незбережена зміна, фокус уже не в полі.
async function changeTime(page: Page): Promise<void> {
  await time(page).fill("10:30");
  await time(page).blur();
}

test("розділ налаштувань і прокрутка → «Лист очікування» → назад: усе на місці", async ({ page }) => {
  await open(page);
  await openSettings(page, "Розклад перевірок");
  const place = await scrollDown(page);
  await toWaitlist(page);
  await page.goBack();
  await expect(section(page, "Розклад перевірок")).toBeVisible();
  await expect(page).toHaveURL("/settings/schedule");
  await expectScroll(page, place);
});

test("розділ відкрито відліком листа, вибрано інший → після повернення той, що вибрали", async ({ page }) => {
  await mockWall(page, []);
  await mockWaitlist(page);
  await mockAccount(page);
  await mockSettings(page);
  await page.goto("/wait");
  await page.getByRole("button", { name: "Розклад перевірок", exact: true }).click();
  await expect(section(page, "Розклад перевірок")).toBeVisible();
  await sectionLink(page, "Якість відтворення").click();
  await toWaitlist(page);
  await page.goBack();
  await expect(section(page, "Якість відтворення")).toBeVisible();
});

test("«Стан системи» → «Лист очікування» → назад: той самий «Стан системи»", async ({ page }) => {
  await open(page);
  await toWaitlist(page);
  await page.goBack();
  await expect(page).toHaveURL("/settings/status");
  await expect(section(page, "Стан системи")).toBeVisible();
});

test("Esc у «Стані системи»: крок назад до розділу, звідки зайшли, далі — до списку очікування", async ({ page }) => {
  await openFromWaitlist(page);
  await openSettings(page, "Стан системи");
  await page.keyboard.press("Escape");
  await expect(page).toHaveURL("/settings/schedule");
  await page.keyboard.press("Escape");
  await expect(waitlist(page)).toBeVisible();
});

test("Esc у налаштуваннях: крок назад", async ({ page }) => {
  await openFromWaitlist(page);
  await openSettings(page, "Розклад перевірок");
  await page.keyboard.press("Escape");
  await expect(waitlist(page)).toBeVisible();
});

test("налаштування відкрито за прямим посиланням: Esc веде в колекцію", async ({ page }) => {
  await open(page);
  await page.keyboard.press("Escape");
  await expect(page).toHaveURL("/");
});

test("у полі введення Esc сторінку не закриває, поза полем — крок назад", async ({ page }) => {
  await openFromWaitlist(page);
  for (const field of [time(page), page.getByRole("combobox").first()]) {
    await field.focus();
    await page.keyboard.press("Escape");
    await expect(field).toBeFocused();
    await expect(page).toHaveURL("/settings/schedule");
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
  await expect(page).toHaveURL("/settings/schedule");
  // Удруге Esc питає так само. Спершу вікно має зникнути: інакше цей Esc закрив би ще старе.
  await expect(question(page)).toHaveCount(0);
  await time(page).blur();
  await page.keyboard.press("Escape");
  await expect(question(page)).toBeVisible();
  await question(page).getByRole("button", { name: "Відкинути" }).click();
  await expect(waitlist(page)).toBeVisible();
});

test("повернення в налаштування надсилає лише запити GET", async ({ page }) => {
  const writes = await spyWrites(page);
  await openFromWaitlist(page);
  await toWaitlist(page);
  await page.goBack();
  await expect(section(page, "Розклад перевірок")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(waitlist(page)).toBeVisible();
  expect(await writes()).toEqual([]);
});
