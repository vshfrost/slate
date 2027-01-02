import type { Page } from "@playwright/test";

import { mockSettings } from "./support/account";
import { stopClock } from "./support/page";
import { expect, mockGet, test } from "./support/test";
import { mockPosters } from "./support/wall";
import { better, entry, LANGUAGES, openWaitlist, WAITLIST } from "./support/waitlist";

// Групи листа очікування, відлік до перевірки й хвилі (SL-199, частина 1).

const GROUPS = ["Усі", "Очікуємо", "Шукаємо краще", "Потрібне рішення", "Помилка"];

const group = (page: Page, name: string) => page.getByRole("button", { name: new RegExp(`^${name}\\s*\\d+$`) });
const posters = (page: Page) => page.getByRole("list", { name: "Постери" });
const titlesShown = (page: Page) => posters(page).getByRole("button").evaluateAll((nodes) => nodes.map((node) => node.getAttribute("aria-label")));

const LIST = [
  entry({ id: "w1", title: "Початок" }),
  entry({ id: "w2", title: "Дюна", stage: "adding" }),
  better({ id: "w3", title: "Матриця" }),
  entry({ id: "w4", title: "Інтерстеллар", state: "found" }),
  entry({ id: "w5", title: "Омен", stage: "error", auto: { method: "download", quality: "4K", others: 0, error: "Скачування зникло з qBittorrent" } }),
];

test.describe("групи", () => {
  test("п'ять груп із кількістю записів у кожній", async ({ page }) => {
    await openWaitlist(page, LIST);
    const counts = await Promise.all(GROUPS.map((name) => group(page, name).innerText().then((text) => text.replace(/\s+/g, " ").trim())));
    expect(counts).toEqual(["Усі 5", "Очікуємо 2", "Шукаємо краще 1", "Потрібне рішення 1", "Помилка 1"]);
  });

  test("тайтл видно у своїй групі й лише в ній", async ({ page }) => {
    await openWaitlist(page, LIST);
    const expected: Record<string, string[]> = {
      Усі: ["Початок", "Дюна", "Матриця", "Інтерстеллар", "Омен"],
      Очікуємо: ["Початок", "Дюна"],
      "Шукаємо краще": ["Матриця"],
      "Потрібне рішення": ["Інтерстеллар"],
      Помилка: ["Омен"],
    };
    for (const name of GROUPS) {
      await group(page, name).click();
      await expect(group(page, name)).toHaveAttribute("aria-pressed", "true");
      expect(await titlesShown(page), name).toEqual(expected[name]);
    }
  });

  test("відкрита група лишається після оновлення сторінки", async ({ page }) => {
    await openWaitlist(page, LIST);
    await group(page, "Шукаємо краще").click();
    await page.reload();
    await expect(group(page, "Шукаємо краще")).toHaveAttribute("aria-pressed", "true");
    expect(await titlesShown(page)).toEqual(["Матриця"]);
  });

  test("«Потрібне рішення» лише коли slate чекає на людину: додана версія — «Шукаємо краще»", async ({ page }) => {
    // Версію додано (стрім чи скачування), людина нічого не мусить вирішувати.
    await openWaitlist(page, [better({ id: "w1", title: "Початок" }), better({ id: "w2", title: "Дюна", auto: { method: "download", quality: "4K HDR10", others: 2, error: null } })]);
    await expect(group(page, "Потрібне рішення")).toHaveText(/0$/);
    await expect(group(page, "Шукаємо краще")).toHaveText(/2$/);
    await group(page, "Потрібне рішення").click();
    await expect(page.getByRole("status")).toHaveText("У групі «Потрібне рішення» нічого немає");
  });

  test("запис, який перевіряють чи додають, рішення не просить", async ({ page }) => {
    await openWaitlist(page, [entry({ stage: "adding", check: { state: "checking", checked: 1, total: 4, last_checked_at: null, error: null } })]);
    await expect(group(page, "Потрібне рішення")).toHaveText(/0$/);
    await expect(group(page, "Очікуємо")).toHaveText(/1$/);
  });

  test("порожня група — зрозумілий текст", async ({ page }) => {
    await openWaitlist(page, [entry()]);
    await group(page, "Помилка").click();
    await expect(page.getByRole("status")).toHaveText("У групі «Помилка» нічого немає");
    await expect(posters(page).getByRole("button")).toHaveCount(0);
  });

  test("порожній лист — текст веде до пошуку, а груп нема", async ({ page }) => {
    await openWaitlist(page, []);
    await expect(page.getByRole("status")).toHaveText("Лист очікування порожній. Знайди фільм чи серіал у пошуку й натисни «Додати до листа очікування» — slate стежитиме за роздачами.");
    await expect(page.getByRole("button", { name: /^Усі\s*\d+$/ })).toHaveCount(0);
  });

  test("постер серіалу називає сезон, фільму — ні", async ({ page }) => {
    await openWaitlist(page, [entry(), entry({ id: "w2", title: "Дюна: Пророцтво", season: 2, kind: "tv" })]);
    expect(await titlesShown(page)).toEqual(["Початок", "Дюна: Пророцтво · сезон 2"]);
  });

  test("нема постера — заглушка «Без постера»", async ({ page }) => {
    await openWaitlist(page, [entry({ poster: null })]);
    await expect(posters(page).getByRole("img", { name: "Без постера" })).toBeVisible();
  });
});

test.describe("відлік до перевірки", () => {
  const countdown = (page: Page) => page.getByRole("button", { name: /^До перевірки/ });

  test("іде за розкладом: до найближчої перевірки, і кожну секунду менше", async ({ page }) => {
    await stopClock(page);
    await openWaitlist(page, [entry()]);
    await expect(countdown(page)).toContainText("00:30:00");
    await page.clock.runFor(5000);
    await expect(countdown(page)).toContainText("00:29:55");
  });

  test("клік по відліку відкриває розклад перевірок", async ({ page }) => {
    await openWaitlist(page, [entry()]);
    await countdown(page).click();
    await expect(page).toHaveURL("/settings/schedule");
    await expect(page.getByRole("heading", { level: 2, name: "Розклад перевірок", exact: true })).toBeVisible();
    await expect(page.getByRole("textbox", { name: "Лист очікування · час 1" })).toHaveValue("09:00");
  });

  test("час перевірки невідомий (кабінет мовчить) — відлік без часу, а розклад відкривається", async ({ page }) => {
    await mockPosters(page);
    await mockGet(page, WAITLIST, { json: { items: [entry()], languages: LANGUAGES } });
    await mockSettings(page);
    await page.goto("/wait");
    await expect(page.getByRole("button", { name: "Розклад перевірок", exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: /^До перевірки/ })).toHaveCount(0);
  });
});

test.describe("хвилі", () => {
  const waves = (page: Page) => page.locator("[data-waves]");
  const motion = (page: Page) => waves(page).locator("path").first().evaluate((node) => getComputedStyle(node).animationName);

  test("рухаються, поки рух не зменшено", async ({ page }) => {
    await openWaitlist(page, [entry()]);
    await expect(waves(page)).toBeVisible();
    expect(await motion(page)).not.toBe("none");
  });

  test("зменшення руху: хвилі стоять, а відлік іде", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await stopClock(page);
    await openWaitlist(page, [entry()]);
    await expect(waves(page)).toBeVisible();
    expect(await motion(page)).toBe("none");
    await expect(page.getByRole("button", { name: /^До перевірки/ })).toContainText("00:30:00");
    await page.clock.runFor(3000);
    await expect(page.getByRole("button", { name: /^До перевірки/ })).toContainText("00:29:57");
  });

  test("хвилі прикраса: від скрінрідера сховані", async ({ page }) => {
    await openWaitlist(page, [entry()]);
    await expect(waves(page)).toHaveAttribute("aria-hidden", "true");
  });
});
