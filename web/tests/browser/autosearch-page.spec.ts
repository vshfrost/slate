import type { Locator, Page } from "@playwright/test";

import { account, mockSettings } from "./support/account";
import { stopClock } from "./support/page";
import { expect, mockGet, test } from "./support/test";
import { mockPosters } from "./support/wall";
import { ACCOUNT, better, builder, entry, LANGUAGES, openWaitlist, WAITLIST } from "./support/waitlist";

// Сторінка автопошуку (SL-262): опис, розклад, відлік, групи, постери.

const group = (page: Page, name: string) => page.getByRole("button", { name: new RegExp(`^${name}\\s*\\d+$`) });
const posters = (page: Page) => page.getByRole("list", { name: "Постери" });
const schedule = (page: Page) => page.getByRole("button", { name: "Розклад перевірок", exact: true });
const clock = (page: Page) => page.locator("[data-clock]");
const box = async (node: Locator) => {
  const found = await node.boundingBox();
  if (found === null) throw new Error("елемента не видно");
  return found;
};

test.describe("опис і розклад", () => {
  test("заголовок «Автопошук» і опис пояснюють, що робить автопошук", async ({ page }) => {
    await openWaitlist(page, [entry()]);
    await expect(page.getByRole("heading", { level: 1, name: "Автопошук", exact: true })).toBeVisible();
    await expect(page.getByText("За розкладом шукаємо кращі версії фільмів і серіалів. Перевіримо відтворення й автоматично оновимо версію в колекції. Якщо автоматичне додавання вимкнено, спершу запитаємо тебе.")).toBeVisible();
    await expect(page.getByRole("heading", { level: 1, name: "Лист очікування" })).toHaveCount(0);
  });

  test("«Розклад перевірок ↗» стоїть над годинником і відкриває розклад", async ({ page }) => {
    await openWaitlist(page, [entry()]);
    const link = await box(schedule(page));
    const time = await box(clock(page));
    expect(link.y + link.height).toBeLessThanOrEqual(time.y + 1);
    await expect(schedule(page).locator("svg")).toHaveCount(1);
    await schedule(page).click();
    await expect(page).toHaveURL("/settings/schedule");
    await expect(page.getByRole("textbox", { name: "Лист очікування · час 1" })).toHaveValue("09:00");
  });

  test("годинник — не кнопка: відкриває розклад лише посилання над ним", async ({ page }) => {
    await openWaitlist(page, [entry()]);
    await expect(page.getByRole("button", { name: /^До перевірки/ })).toHaveCount(0);
    await expect(clock(page)).toContainText("До перевірки");
  });

  test("відлік іде до next_checks.waitlist із сервера, а не до next_checks.series", async ({ page }) => {
    await stopClock(page);
    await mockPosters(page);
    await mockGet(page, WAITLIST, { json: { items: [entry()], languages: LANGUAGES } });
    await mockGet(page, ACCOUNT, { json: account({ next_checks: { waitlist: "2026-01-01T04:00:00+02:00", series: "2026-01-01T09:00:00+02:00" } }) });
    await mockSettings(page);
    await page.goto("/wait");
    await expect(clock(page)).toContainText("01:00:00");
    await page.clock.runFor(5000);
    await expect(clock(page)).toContainText("00:59:55");
  });

  test("час невідомий → лише «Розклад перевірок ↗», годинника нема", async ({ page }) => {
    await mockPosters(page);
    await mockGet(page, WAITLIST, { json: { items: [entry()], languages: LANGUAGES } });
    await mockSettings(page);
    await page.goto("/wait");
    await expect(schedule(page)).toBeVisible();
    await expect(clock(page)).toHaveCount(0);
  });
});

test.describe("додаємо", () => {
  const LIST = [
    entry({ id: "w1", title: "Початок" }),
    entry({ id: "w2", title: "Дюна", stage: "adding" }),
    better({ id: "w3", title: "Матриця" }),
  ];

  test("запис, який додаємо, — лише в «Усі» з написом «Додаю…»", async ({ page }) => {
    await openWaitlist(page, LIST);
    await expect(group(page, "Усі")).toHaveText(/3$/);
    await expect(group(page, "Очікуємо")).toHaveText(/1$/);
    await expect(group(page, "Шукаємо краще")).toHaveText(/1$/);
    await expect(group(page, "Потрібне рішення")).toHaveText(/0$/);
    await expect(group(page, "Помилка")).toHaveText(/0$/);
    await expect(posters(page).getByRole("button", { name: "Дюна" }).locator("[data-flag]")).toHaveText("Додаю…");
  });

  test("«Додаю…» немає в жодній іншій групі", async ({ page }) => {
    await openWaitlist(page, LIST);
    for (const name of ["Очікуємо", "Шукаємо краще", "Потрібне рішення", "Помилка"]) {
      await group(page, name).click();
      await expect(posters(page).getByRole("button", { name: "Дюна" })).toHaveCount(0);
    }
  });

  test("запис, який додаємо і перевіряємо, підписаний «Додаю…», а не «Перевіряємо…»", async ({ page }) => {
    await openWaitlist(page, [entry({ stage: "adding", check: { state: "checking", checked: 1, total: 4, last_checked_at: null, error: null } })]);
    await expect(posters(page).getByRole("button").first().locator("[data-flag]")).toHaveText("Додаю…");
  });
});

test.describe("постери", () => {
  test("серіал підписано назвою й сезоном, два сезони — два постери", async ({ page }) => {
    await openWaitlist(page, [
      entry({ id: "w1", title: "Дюна: Пророцтво", kind: "tv", season: 1 }),
      entry({ id: "w2", title: "Дюна: Пророцтво", kind: "tv", season: 2 }),
    ]);
    const names = await posters(page).getByRole("button").evaluateAll((nodes) => nodes.map((node) => node.getAttribute("aria-label")));
    expect(names).toEqual(["Дюна: Пророцтво · сезон 1", "Дюна: Пророцтво · сезон 2"]);
    await expect(group(page, "Усі")).toHaveText(/2$/);
    await expect(posters(page).getByText("Дюна: Пророцтво · сезон 2")).toBeVisible();
  });

  test("постер відкриває чинні умови запису", async ({ page }) => {
    await openWaitlist(page, [entry({ id: "w1", title: "Початок" })]);
    await posters(page).getByRole("button", { name: "Початок" }).click();
    await expect(builder(page)).toBeVisible();
    await expect(page).toHaveURL(/entry=w1/);
  });

  test("«Потрібне рішення» з причиною unknown_languages: екрана версій ще нема → умови запису", async ({ page }) => {
    await openWaitlist(page, [entry({ id: "w4", title: "Інтерстеллар", state: "found", offer: { n: 1, quality: "4K", method: "download", others: 0, reason: "unknown_languages", count: 1 } })]);
    await group(page, "Потрібне рішення").click();
    await posters(page).getByRole("button", { name: "Інтерстеллар" }).click();
    await expect(builder(page, "Інтерстеллар")).toBeVisible();
    await expect(page).toHaveURL(/entry=w4/);
  });
});

test.describe("порожньо", () => {
  test("порожній список: текст веде до пошуку", async ({ page }) => {
    await openWaitlist(page, []);
    await expect(page.getByRole("status")).toHaveText("Лист очікування порожній. Знайди фільм чи серіал у пошуку й натисни «Додати до листа очікування» — slate стежитиме за роздачами.");
  });

  test("порожня група: текст про групу, а не про весь список", async ({ page }) => {
    await openWaitlist(page, [entry()]);
    await group(page, "Помилка").click();
    await expect(page.getByRole("status")).toHaveText("У групі «Помилка» нічого немає");
  });
});
