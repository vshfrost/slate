import type { Page } from "@playwright/test";

import { spyFetch } from "./support/page";
import { row, searchView } from "./support/search";
import { bodies, expect, mockGet, mockSend, test } from "./support/test";
import { mockWall } from "./support/wall";

// Збої й відновлення: оновлення сторінки, пошук упав, застарів чи нічого не знайшов — окремі стани й «Повторити».

const SEARCH = "/board/searches/abc";
const FRESH = "/board/searches/def";

const results = (page: Page) => page.getByRole("dialog", { name: /Слово пацана|Дюна/ });
const again = (page: Page) => results(page).getByRole("button", { name: "Повторити" });

const dune = { query: "Дюна", tmdb_id: 22, kind: "movie" } as const;
const wordOfBoy = { query: "Слово пацана", tmdb_id: 33, kind: "tv", season: 2 } as const;
const viewOf = (patch: Parameters<typeof searchView>[0] = {}) => searchView({ title: "Дюна", year: 2021, tmdb_id: 22, ...patch });
const seriesOf = (patch: Parameters<typeof searchView>[0] = {}) =>
  searchView({ title: "Слово пацана", query: "Слово пацана", year: 2023, tmdb_id: 33, kind: "tv", season: 2, ...patch });

async function openSearch(page: Page, view: ReturnType<typeof searchView>): Promise<void> {
  await mockWall(page, []);
  await mockGet(page, SEARCH, { json: view });
  await page.goto("/search/abc");
  await expect(results(page)).toBeVisible();
}

test.describe("оновлення сторінки", () => {
  test("той самий пошук: адреса, тайтл, сезон і роздачі лишаються, нового пошуку не запущено", async ({ page }) => {
    const calls = await spyFetch(page);
    const ready = seriesOf({ groups: [{ heading: "Українською", rows: [row(1, "1080p", "WEB-DL", { mark: "stream" })] }] });
    await openSearch(page, ready);
    await page.reload();
    await expect(page).toHaveURL("/search/abc");
    await expect(results(page).getByText("Сезон 2", { exact: true })).toBeVisible();
    await expect(page.getByRole("listitem", { name: "1080p · WEB-DL" })).toBeVisible();
    const asked = await calls();
    expect(asked.filter((call) => call.method !== "GET")).toEqual([]);
  });
});

test.describe("пошук упав", () => {
  const message = "Пошук не вдався: Prowlarr не відповідає. Спробуй пізніше.";

  test("текст помилки й «Повторити», що запускає той самий пошук наново", async ({ page }) => {
    const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "def" } });
    await mockGet(page, FRESH, { json: viewOf({ id: "def" }) });
    await openSearch(page, viewOf({ status: "failed", message }));
    await expect(results(page).getByRole("alert")).toContainText(message);
    await again(page).click();
    await expect(page).toHaveURL("/search/def");
    expect(bodies(sent)).toEqual([dune]);
  });

  test("серіал повторюється з тим самим сезоном", async ({ page }) => {
    const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "def" } });
    await mockGet(page, FRESH, { json: seriesOf({ id: "def" }) });
    await openSearch(page, seriesOf({ status: "failed", message }));
    await again(page).click();
    await expect(page).toHaveURL("/search/def");
    expect(bodies(sent)).toEqual([wordOfBoy]);
  });

  test("пошук за текстом повторюється за текстом", async ({ page }) => {
    const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "def" } });
    await mockGet(page, FRESH, { json: viewOf({ id: "def", chosen: false }) });
    await openSearch(page, viewOf({ status: "failed", message, chosen: false, tmdb_id: null, kind: null }));
    await again(page).click();
    await expect(page).toHaveURL("/search/def");
    expect(bodies(sent)).toEqual([{ query: "Дюна" }]);
  });

  test("повтор не вдався — текст помилки біля кнопки, видача лишається", async ({ page }) => {
    await mockSend(page, "POST", "/board/searches", { status: 503, json: { code: "catalog_unavailable", message: "Каталог не відповідає. Спробуй пізніше." } });
    await openSearch(page, viewOf({ status: "failed", message }));
    await again(page).click();
    await expect(results(page).getByRole("alert").filter({ hasText: "Каталог не відповідає" })).toBeVisible();
    await expect(page).toHaveURL("/search/abc");
    await expect(again(page)).toBeEnabled();
  });
});

test.describe("пошук застарів", () => {
  test("окремий стан із текстом сервера, без дій над роздачами, і «Повторити»", async ({ page }) => {
    const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "def" } });
    await mockGet(page, FRESH, { json: viewOf({ id: "def" }) });
    await openSearch(page, viewOf({ status: "expired", message: "Пошук застарів, повтори.", groups: [{ heading: "Українською", rows: [row(1, "1080p", "WEB-DL")] }] }));
    await expect(results(page).getByText("Пошук застарів, повтори.")).toBeVisible();
    await expect(results(page).getByRole("button", { name: "Додати до колекції" })).toHaveCount(0);
    await again(page).click();
    await expect(page).toHaveURL("/search/def");
    expect(bodies(sent)).toEqual([dune]);
  });
});

test.describe("нічого не знайдено", () => {
  test("окремий стан із текстом сервера, «Повторити» й «Увімкнути автопошук»", async ({ page }) => {
    const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "def" } });
    await mockGet(page, FRESH, { json: viewOf({ id: "def" }) });
    await openSearch(page, viewOf({ total: 0, checked: 0, message: "Нічого не знайдено." }));
    await expect(results(page).getByText("Нічого не знайдено.")).toBeVisible();
    await expect(results(page).getByRole("button", { name: "Увімкнути автопошук" })).toBeVisible();
    await again(page).click();
    await expect(page).toHaveURL("/search/def");
    expect(bodies(sent)).toEqual([dune]);
  });

});

// Поведінка, яка вже була на червоному коміті: тести пройшли б і без коду, тож вони тут, а не в червоних комітах.
test.describe("запобіжники", () => {
  test("коли роздачі є, «Повторити» не пропонується", async ({ page }) => {
    await openSearch(page, viewOf({ groups: [{ heading: "Українською", rows: [row(1, "1080p", "WEB-DL", { mark: "stream" })] }] }));
    await expect(results(page).getByRole("button", { name: "Повторити" })).toHaveCount(0);
  });
});
