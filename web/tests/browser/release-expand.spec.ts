import type { Locator, Page } from "@playwright/test";

import { mockCatalogPosters, row, searchView, GB } from "./support/search";
import { bodies, expect, mockGet, mockSend, test, type Reply } from "./support/test";

// Рядок роздачі: розгортання з порівнянням швидкості й пояснення, стани, що видно без розгортання.

const SEARCH = "/board/searches/abc";
const NAME = "4K Dolby Vision · WEB-DL";

const stream = row(1, "4K Dolby Vision", "WEB-DL", { mark: "stream", reason: "швидкості достатньо для перегляду без пауз" });
const other = row(2, "1080p", "WEB-DL", { mark: "stream", reason: "інше пояснення", have_mbps: 40, need_mbps: 12 });
const download = row(4, "1080p", "BDRip", { action: "download", size: 12 * GB, best_download: true });
const VIEW = searchView({ groups: [{ heading: "Українською", rows: [stream, other] }], best_download: download });

const results = (page: Page) => page.getByRole("dialog", { name: /Дюна/ });
const line = (page: Page, name: string) => page.getByRole("listitem", { name, exact: true });
const summary = (item: Locator) => item.getByRole("button", { expanded: false }).or(item.getByRole("button", { expanded: true }));

async function openSearch(page: Page, view = VIEW): Promise<void> {
  await mockCatalogPosters(page);
  await mockGet(page, SEARCH, { json: view });
  await page.goto("/search/abc");
  await expect(results(page)).toBeVisible();
}

// Рядок, який можна розгорнути: перше, що перевіряє кожен тест, — що розгортач є й рядок згорнутий.
async function collapsed(page: Page, name = NAME): Promise<Locator> {
  const item = line(page, name);
  await expect(summary(item)).toHaveAttribute("aria-expanded", "false");
  return item;
}

const angle = (target: Locator) =>
  target.evaluate((node) => {
    const [a = 1, b = 0] = (getComputedStyle(node).transform.match(/-?[\d.]+/g) ?? []).map(Number);
    return (Math.atan2(b, a) * 180) / Math.PI;
  });

test.describe("розгортання рядка", () => {
  test("згорнутий рядок швидкість не показує", async ({ page }) => {
    await openSearch(page);
    const item = line(page, NAME);
    await expect(summary(item)).toHaveAttribute("aria-expanded", "false");
    await expect(item.getByText(/Доступно/)).toBeHidden();
    await expect(item.getByText(/Потрібно/)).toBeHidden();
    await expect(item.getByText("швидкості достатньо для перегляду без пауз")).toBeHidden();
  });

  test("натиснуто рядок → доступна й потрібна швидкість з поясненням", async ({ page }) => {
    await openSearch(page);
    const item = await collapsed(page);
    await summary(item).click();
    await expect(summary(item)).toHaveAttribute("aria-expanded", "true");
    await expect(item.getByText("Доступно 150 Мбіт/с", { exact: true })).toBeVisible();
    await expect(item.getByText("Потрібно 17,9 Мбіт/с", { exact: true })).toBeVisible();
    await expect(item.getByText("швидкості достатньо для перегляду без пауз", { exact: true })).toBeVisible();
  });

  test("повторне натискання згортає, сусідній рядок не чіпає", async ({ page }) => {
    await openSearch(page);
    const item = await collapsed(page);
    await summary(item).click();
    await expect(line(page, "1080p · WEB-DL").getByText(/Доступно/)).toBeHidden();
    await summary(item).click();
    await expect(summary(item)).toHaveAttribute("aria-expanded", "false");
    await expect(item.getByText(/Доступно/)).toBeHidden();
  });

  test("з клавіатури: Enter на рядку розгортає його", async ({ page }) => {
    await openSearch(page);
    const item = await collapsed(page);
    await summary(item).focus();
    await page.keyboard.press("Enter");
    await expect(item.getByText("Доступно 150 Мбіт/с", { exact: true })).toBeVisible();
  });

  test("стрілка повертається на 90°", async ({ page }) => {
    await openSearch(page);
    const item = await collapsed(page);
    const caret = item.locator('[data-icon="caret-right"]');
    const closed = await angle(caret);
    await summary(item).click();
    await expect.poll(async () => Math.round((await angle(caret)) - closed)).toBe(90);
    await summary(item).click();
    await expect.poll(async () => Math.round(await angle(caret))).toBe(Math.round(closed));
  });

  test("швидкість невідома → «невідомо»", async ({ page }) => {
    const unknown = row(1, "4K Dolby Vision", "WEB-DL", { mark: "stream", have_mbps: null, need_mbps: null });
    await openSearch(page, searchView({ groups: [{ heading: "Українською", rows: [unknown] }] }));
    const item = await collapsed(page);
    await summary(item).click();
    await expect(item.getByText("Доступно невідомо", { exact: true })).toBeVisible();
    await expect(item.getByText("Потрібно невідомо", { exact: true })).toBeVisible();
  });
});

test.describe("стани видно без розгортання", () => {
  test("«Вже додано» з відповіддю сервера, дії нема", async ({ page }) => {
    const added = row(1, "4K Dolby Vision", "WEB-DL", { mark: "stream", added: "✅ вже на стрімі" });
    await openSearch(page, searchView({ groups: [{ heading: "Українською", rows: [added] }] }));
    const item = line(page, NAME);
    await expect(item.getByText("Вже додано", { exact: true })).toBeVisible();
    await expect(item.getByText("вже на стрімі", { exact: true })).toBeVisible();
    await expect(item.getByRole("button", { name: "Стрімити" })).toHaveCount(0);
    await expect(summary(item)).toHaveAttribute("aria-expanded", "false");
  });

  test("бракує місця → «Скачати» вимкнено й видно, скільки бракує", async ({ page }) => {
    await openSearch(page, { ...VIEW, space_left: 10 * GB });
    const item = line(page, "1080p · BDRip");
    await expect(item.getByRole("button", { name: "Скачати" })).toBeDisabled();
    await expect(item.getByText("Бракує 2 ГБ. Потрібно 12 ГБ, доступно 10 ГБ", { exact: true })).toBeVisible();
    await expect(summary(item)).toHaveAttribute("aria-expanded", "false");
  });

  test("підтвердження дії проти поради видно в рядку, а «Додати все одно» шле підтвердження", async ({ page }) => {
    const ask = "Швидкості мало для стріму. Додати все одно?";
    let first = true;
    const sent = await mockSend(page, "POST", `${SEARCH}/rows/1`, () => {
      const answer: Reply = first ? { status: 409, json: { code: "needs_confirmation", message: ask } } : { status: 202, json: { status: "adding" } };
      first = false;
      return answer;
    });
    await openSearch(page);
    const item = line(page, NAME);
    await item.getByRole("button", { name: "Стрімити" }).click();
    await expect(item.getByRole("alert")).toHaveText(ask);
    await expect(summary(item)).toHaveAttribute("aria-expanded", "false");
    await item.getByRole("button", { name: "Додати все одно" }).click();
    await expect(item.getByText("Додається…")).toBeVisible();
    await expect.poll(() => bodies(sent)).toEqual([{ action: "stream", confirmed: false }, { action: "stream", confirmed: true }]);
  });
});

// Поведінка, яка вже була на червоному коміті: тести пройшли б і без коду, тож вони тут, а не в червоних комітах.
test.describe("запобіжники", () => {
  test("натискання дії не розгортає рядок", async ({ page }) => {
    await mockSend(page, "POST", `${SEARCH}/rows/1`, { status: 202, json: { status: "adding" } });
    await openSearch(page);
    const item = line(page, NAME);
    await item.getByRole("button", { name: "Стрімити" }).click();
    await expect(item.getByText(/Доступно/)).toBeHidden();
  });

  test("сумнівний збіг видно в рядку", async ({ page }) => {
    const doubtful = row(1, "4K Dolby Vision", "WEB-DL", { mark: "stream", title: "Dune.1984.1080p.WEB-DL" });
    await openSearch(page, searchView({ chosen: false, tmdb_id: null, kind: null, groups: [{ heading: "Українською", rows: [doubtful] }] }));
    await expect(line(page, NAME).getByText("Сумнівний збіг: Dune.1984.1080p.WEB-DL", { exact: true })).toBeVisible();
  });

  test("збій додавання — текст помилки в рядку, дія лишається", async ({ page }) => {
    await mockSend(page, "POST", `${SEARCH}/rows/1`, { status: 409, json: { code: "conflict", message: "Пошук застарів, повтори." } });
    await openSearch(page);
    const item = line(page, NAME);
    await item.getByRole("button", { name: "Стрімити" }).click();
    await expect(item.getByRole("alert")).toContainText("Пошук застарів, повтори.");
    await expect(item.getByRole("button", { name: "Стрімити" })).toBeVisible();
  });
});
