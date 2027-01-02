import { stopClock } from "./support/page";
import { mockWaitlist, toWaitlist } from "./support/return";
import { advised, searchView } from "./support/search";
import { bodies, expect, mockGet, mockSend, test } from "./support/test";
import { fourK, openVersions, press, READY, recommended, series, sheet, SPEED_OK, withVersions } from "./support/versions";
import type { Page } from "@playwright/test";

// Поведінка екрана версій, яка вже була до SL-251: ці тести проходять і без нового коду, тому вони тут, а не в червоному коміті.

const fold = (page: Page) => page.getByRole("button", { name: /^(Інші|Усі) версії/ });
const seasonGroup = (page: Page) => sheet(page).getByRole("group", { name: "Сезон" });

test("єдина версія — «Інших версій» нема", async ({ page }) => {
  await openVersions(page, withVersions([fourK], advised(1, "stream", SPEED_OK)));
  await expect(fold(page)).toHaveCount(0);
});

test("пошук іде, а порад ще нема — «Рекомендуємо» не показуємо", async ({ page }) => {
  await openVersions(page, { ...READY, status: "checking", checked: 3, total: 8, recommendation: null });
  await expect(recommended(page)).toHaveCount(0);
});

test("фільм: про серії ні слова", async ({ page }) => {
  await openVersions(page);
  await expect(recommended(page).getByText(/серій|сезон/)).toHaveCount(0);
});

test("кращої нема — рядка про неї нема", async ({ page }) => {
  await openVersions(page);
  await expect(recommended(page).getByText(/Є .*, але/)).toHaveCount(0);
});

test("активної версії нема — про заміну нічого", async ({ page }) => {
  await openVersions(page);
  await expect(recommended(page).getByText(/Замінить/)).toHaveCount(0);
});

test("інший сезон — новий пошук і нова видача", async ({ page }) => {
  const two = series({ versions: [fourK], recommendation: advised(1, "stream", SPEED_OK) });
  const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "def" } });
  await mockGet(page, "/board/searches/def", { json: { ...two, id: "def", season: 3 } });
  await openVersions(page, two);
  await press(seasonGroup(page).getByRole("button", { name: "Наступний сезон" }));
  await expect(page).toHaveURL("/search/def");
  expect(bodies(sent)).toEqual([{ query: "Архів", tmdb_id: 33, kind: "tv", season: 3 }]);
  await expect(seasonGroup(page).getByText("Сезон 3", { exact: true })).toBeVisible();
});

test("пошук і так за текстом — «Шукати за текстом» не пропонуємо", async ({ page }) => {
  await openVersions(page, searchView({ chosen: false, tmdb_id: null, kind: null, message: "Доступних версій поки немає." }));
  await expect(sheet(page).getByRole("button", { name: "Шукати за текстом" })).toHaveCount(0);
});

test("є версії — «Увімкнути автопошук» не показуємо", async ({ page }) => {
  await openVersions(page);
  await expect(sheet(page).getByRole("button", { name: "Увімкнути автопошук" })).toHaveCount(0);
});

test("за вибраним тайтлом попередження про текст нема", async ({ page }) => {
  await openVersions(page);
  await expect(sheet(page).getByText(/Пошук за текстом/)).toHaveCount(0);
});

test("застарів — повідомлення й «Повторити»", async ({ page }) => {
  await openVersions(page, searchView({ status: "expired", message: "Пошук застарів, повтори." }));
  await expect(sheet(page).getByRole("status")).toHaveText("Пошук застарів, повтори.");
  await expect(sheet(page).getByRole("button", { name: "Повторити" })).toBeVisible();
});

test("збій — текст помилки й «Повторити»", async ({ page }) => {
  await openVersions(page, searchView({ status: "failed", message: "Prowlarr не відповідає." }));
  await expect(sheet(page).getByRole("alert")).toHaveText("Prowlarr не відповідає.");
  await expect(sheet(page).getByRole("button", { name: "Повторити" })).toBeVisible();
});

test.use({ viewport: { width: 1024, height: 600 } });

test("сезон серіалу той самий після автопошуку й назад: видача за тією ж адресою", async ({ page }) => {
  await stopClock(page);
  await mockWaitlist(page);
  await openVersions(page, series({ versions: [fourK], recommendation: advised(1, "stream", SPEED_OK) }));
  await expect(seasonGroup(page).getByText("Сезон 2", { exact: true })).toBeVisible();
  await toWaitlist(page);
  await page.goBack();
  await expect(page).toHaveURL("/search/abc");
  await expect(seasonGroup(page).getByText("Сезон 2", { exact: true })).toBeVisible();
});
