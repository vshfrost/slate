import type { Page } from "@playwright/test";

import { spyFetch, stopClock } from "./support/page";
import { catalogTitle, found, mockCatalog, mockCatalogPosters, mockSeasons, openBoard, searchView } from "./support/search";
import { bodies, expect, mockGet, mockSend, test } from "./support/test";

// Вибір тайтла: ⌘K, пауза 350 мс, постери з каталогу, стрілки й Enter, «Шукати за текстом». Трекерів до вибору не питаємо.

const TYPING_PAUSE_MS = 350;

const DUNE_2021 = catalogTitle(22, "movie", "Дюна", 2021, { poster: "https://image.tmdb.org/t/p/w500/dune.jpg", in_collection: true });
const DUNE_1984 = catalogTitle(11, "movie", "Дюна", 1984, { in_waitlist: true });
const PROPHECY = catalogTitle(33, "tv", "Дюна: Пророцтво", 2024);
const TITLES = [DUNE_2021, DUNE_1984, PROPHECY];

const menu = (page: Page) => page.getByRole("navigation", { name: "Меню" });
const panel = (page: Page) => page.getByRole("region", { name: "Пошук", exact: true });
const field = (page: Page) => panel(page).getByRole("textbox", { name: "Що шукати" });
const option = (page: Page, name: RegExp | string) => panel(page).getByRole("option", { name });
const textSearch = (page: Page) => panel(page).getByRole("button", { name: "Шукати за текстом" });

// Дошка з каталогом, у якому ці тайтли; пошук відкрито кнопкою меню.
async function openPicker(page: Page, titles = TITLES): Promise<void> {
  await mockCatalogPosters(page);
  await mockCatalog(page, titles);
  await openBoard(page);
  await menu(page).getByRole("link", { name: "Пошук", exact: true }).click();
  await expect(field(page)).toBeFocused();
}

const catalogCalls = async (calls: () => Promise<{ method: string; path: string; search: string }[]>) =>
  (await calls()).filter((call) => call.path === "/board/catalog").map((call) => new URLSearchParams(call.search).get("query"));

test.describe("відкриття пошуку", () => {
  for (const [name, combo] of [["⌘K", "Meta+K"], ["Ctrl+K", "Control+K"]] as const) {
    test(`${name} відкриває пошук із полем у фокусі`, async ({ page }) => {
      await openBoard(page);
      await page.keyboard.press(combo);
      await expect(panel(page)).toBeVisible();
      await expect(field(page)).toBeFocused();
    });
  }

  test("Ctrl+K, коли екран пошуку вже відкрито, лишає його й ставить фокус у поле", async ({ page }) => {
    await openBoard(page);
    await page.keyboard.press("Control+K");
    await expect(panel(page)).toBeVisible();
    await menu(page).getByRole("link", { name: "Колекція" }).focus();
    await page.keyboard.press("Control+K");
    await expect(panel(page)).toBeVisible();
    await expect(page).toHaveURL("/search");
    await expect(field(page)).toBeFocused();
  });

  test("Ctrl+K працює й з поля вводу: екран лишається, введене не губиться", async ({ page }) => {
    await openBoard(page);
    await page.keyboard.press("Control+K");
    await field(page).fill("дюна");
    await page.keyboard.press("Control+K");
    await expect(panel(page)).toBeVisible();
    await expect(field(page)).toHaveValue("дюна");
  });
});

test.describe("пошук тайтлів у каталозі", () => {
  test("запит іде через 350 мс після останнього символу, не раніше", async ({ page }) => {
    await stopClock(page);
    const calls = await spyFetch(page);
    await mockCatalog(page, TITLES);
    await openBoard(page);
    await page.keyboard.press("Control+K");
    await field(page).pressSequentially("Дюна");
    await page.clock.runFor(TYPING_PAUSE_MS - 1);
    expect(await catalogCalls(calls)).toEqual([]);
    await page.clock.runFor(1);
    await expect.poll(() => catalogCalls(calls)).toEqual(["Дюна"]);
  });

  test("кожен символ відсуває запит: на «Дюна» піде один запит, а не чотири", async ({ page }) => {
    await stopClock(page);
    const calls = await spyFetch(page);
    await mockCatalog(page, TITLES);
    await openBoard(page);
    await page.keyboard.press("Control+K");
    for (const letter of "Дюна") {
      await field(page).pressSequentially(letter);
      await page.clock.runFor(TYPING_PAUSE_MS - 50);
    }
    await page.clock.runFor(TYPING_PAUSE_MS);
    await expect.poll(() => catalogCalls(calls)).toEqual(["Дюна"]);
  });

  test("відповідь на попередній запит не перекриває відповідь на новіший", async ({ page }) => {
    await stopClock(page);
    let releaseOld: () => void = () => undefined;
    const old = new Promise<void>((resolve) => { releaseOld = resolve; });
    await mockCatalog(page, async (url) => {
      if (url.searchParams.get("query") === "Дю") {
        await old;
        return found([catalogTitle(1, "movie", "Дюймовочка", 1964)]);
      }
      return found([PROPHECY]);
    });
    const calls = await spyFetch(page);
    await openBoard(page);
    await page.keyboard.press("Control+K");
    await field(page).pressSequentially("Дю");
    await page.clock.runFor(TYPING_PAUSE_MS);
    await expect.poll(() => catalogCalls(calls)).toEqual(["Дю"]);
    await field(page).pressSequentially("на");
    await page.clock.runFor(TYPING_PAUSE_MS);
    await expect(option(page, /Дюна: Пророцтво/)).toBeVisible();
    releaseOld();
    await expect.poll(async () => (await calls()).every((call) => call.done)).toBe(true);
    await expect(option(page, /Дюймовочка/)).toHaveCount(0);
    await expect(option(page, /Дюна: Пророцтво/)).toBeVisible();
  });

  test("тайтл показано з постером, роком і типом; «У колекції» й «Автопошук» видно", async ({ page }) => {
    await openPicker(page);
    await field(page).fill("Дюна");
    await expect(panel(page).getByRole("option")).toHaveCount(3);
    const dune = option(page, /Дюна.*2021/);
    await expect(dune).toContainText("Фільм");
    await expect(dune).toContainText("У колекції");
    await expect(dune.locator("img")).toHaveAttribute("src", "https://image.tmdb.org/t/p/w500/dune.jpg");
    await expect(option(page, /Дюна.*1984/)).toContainText("Автопошук");
    await expect(option(page, /Дюна.*1984/)).not.toContainText("У колекції");
    await expect(option(page, /Пророцтво.*2024/)).toContainText("Серіал");
    await expect(option(page, /Пророцтво.*2024/)).not.toContainText("Автопошук");
  });

  test("тайтл без постера малює «Без постера»", async ({ page }) => {
    await openPicker(page, [DUNE_1984]);
    await field(page).fill("Дюна 1984");
    await expect(option(page, /Дюна.*1984/).getByRole("img", { name: "Без постера" })).toBeVisible();
  });
});

test.describe("вибір тайтла з клавіатури й мишею", () => {
  const pick = (page: Page) => mockGet(page, "/board/searches/abc", { json: searchView() });

  test("перший тайтл виділено; стрілки ходять колом, Enter вибирає виділений", async ({ page }) => {
    await openPicker(page);
    await field(page).fill("Дюна");
    await expect(option(page, /Дюна.*2021/)).toHaveAttribute("aria-selected", "true");
    await page.keyboard.press("ArrowDown");
    await expect(option(page, /Дюна.*1984/)).toHaveAttribute("aria-selected", "true");
    await expect(option(page, /Дюна.*2021/)).toHaveAttribute("aria-selected", "false");
    await page.keyboard.press("ArrowUp");
    await page.keyboard.press("ArrowUp");
    await expect(option(page, /Пророцтво/)).toHaveAttribute("aria-selected", "true");
    await page.keyboard.press("ArrowDown");
    await expect(option(page, /Дюна.*2021/)).toHaveAttribute("aria-selected", "true");
  });

  test("Enter шле вибраний тайтл: id, тип і назву, і веде на видачу", async ({ page }) => {
    await pick(page);
    await mockSeasons(page, [], "none");
    const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "abc" } });
    await openPicker(page);
    await field(page).fill("Дюна");
    await expect(option(page, /Пророцтво/)).toBeVisible();
    await page.keyboard.press("ArrowDown");
    await page.keyboard.press("ArrowDown");
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL("/search/abc");
    expect(bodies(sent)).toEqual([{ query: "Дюна: Пророцтво", tmdb_id: 33, kind: "tv" }]);
  });

  test("клік по тайтлу вибирає саме його", async ({ page }) => {
    await pick(page);
    const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "abc" } });
    await openPicker(page);
    await field(page).fill("Дюна");
    await option(page, /Дюна.*1984/).click();
    await expect(page).toHaveURL("/search/abc");
    expect(bodies(sent)).toEqual([{ query: "Дюна", tmdb_id: 11, kind: "movie" }]);
  });

  test("Enter без стрілок бере перший тайтл", async ({ page }) => {
    await pick(page);
    const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "abc" } });
    await openPicker(page);
    await field(page).fill("Дюна");
    await expect(option(page, /Дюна.*2021/)).toBeVisible();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL("/search/abc");
    expect(bodies(sent)).toEqual([{ query: "Дюна", tmdb_id: 22, kind: "movie" }]);
  });

  test("сервер відмовив — текст помилки біля поля, вікно лишається, тайтли на місці", async ({ page }) => {
    await mockSend(page, "POST", "/board/searches", { status: 503, json: { code: "catalog_unavailable", message: "Каталог не відповідає. Спробуй пізніше." } });
    await openPicker(page);
    await field(page).fill("Дюна");
    await option(page, /Дюна.*2021/).click();
    await expect(panel(page).getByRole("alert")).toContainText("Каталог не відповідає. Спробуй пізніше.");
    await expect(option(page, /Дюна.*2021/)).toBeVisible();
  });
});

test.describe("Enter, поки каталог відповідає", () => {
  test("Enter одразу після введення вибирає перший тайтл, щойно каталог відповів", async ({ page }) => {
    await mockGet(page, "/board/searches/abc", { json: searchView() });
    const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "abc" } });
    await openPicker(page);
    await field(page).fill("Дюна");
    await field(page).press("Enter");
    await expect(page).toHaveURL("/search/abc");
    expect(bodies(sent)).toEqual([{ query: "Дюна", tmdb_id: 22, kind: "movie" }]);
  });
});

test.describe("трекери до вибору тайтла", () => {
  test("поки тайтл не вибрано, пошуку роздач нема: лише читання каталогу, навіть коли збіг один", async ({ page }) => {
    await stopClock(page);
    const calls = await spyFetch(page);
    await mockCatalogPosters(page);
    await mockCatalog(page, [DUNE_2021]);
    await openBoard(page);
    await page.keyboard.press("Control+K");
    await field(page).pressSequentially("Дюна 2021");
    await page.clock.runFor(TYPING_PAUSE_MS);
    await expect(option(page, /Дюна.*2021/)).toBeVisible();
    await page.clock.runFor(10_000);
    const asked = await calls();
    expect(asked.filter((call) => call.method !== "GET")).toEqual([]);
    expect(asked.filter((call) => call.path.startsWith("/board/searches"))).toEqual([]);
  });
});

test.describe("шукати за текстом", () => {
  test("збігів нема — сказано, і є «Шукати за текстом», що шле лише текст", async ({ page }) => {
    const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "abc" } });
    await mockGet(page, "/board/searches/abc", { json: searchView({ chosen: false, tmdb_id: null, kind: null }) });
    await openPicker(page, []);
    await field(page).fill("  Інтерстеллар  ");
    await expect(panel(page).getByText("Збігів у каталозі немає")).toBeVisible();
    await textSearch(page).click();
    await expect(page).toHaveURL("/search/abc");
    expect(bodies(sent)).toEqual([{ query: "Інтерстеллар" }]);
  });

  test("каталог не відповідає (503) — текст сервера, і пошук за текстом лишається", async ({ page }) => {
    await mockCatalogPosters(page);
    await mockCatalog(page, () => ({ status: 503, json: { code: "catalog_unavailable", message: "Каталог не відповідає. Спробуй пізніше." } }));
    await openBoard(page);
    await menu(page).getByRole("link", { name: "Пошук", exact: true }).click();
    await field(page).fill("Дюна");
    await expect(panel(page).getByRole("alert")).toContainText("Каталог не відповідає. Спробуй пізніше.");
    await expect(textSearch(page)).toBeVisible();
    await expect(panel(page).getByRole("option")).toHaveCount(0);
  });

  test("каталог не на зв'язку — загальний текст і «Шукати за текстом»", async ({ page }) => {
    await mockCatalog(page, () => "offline");
    await openBoard(page);
    await menu(page).getByRole("link", { name: "Пошук", exact: true }).click();
    await field(page).fill("Дюна");
    await expect(panel(page).getByRole("alert")).toContainText("Не вдалося запитати каталог");
    await expect(textSearch(page)).toBeVisible();
  });

  test("тайтли знайдено — «Шукати за текстом» не заважає вибору", async ({ page }) => {
    await openPicker(page);
    await field(page).fill("Дюна");
    await expect(option(page, /Дюна.*2021/)).toBeVisible();
    await expect(textSearch(page)).toHaveCount(0);
  });

  test("Enter без збігів теж шукає за текстом", async ({ page }) => {
    const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "abc" } });
    await mockGet(page, "/board/searches/abc", { json: searchView({ chosen: false, tmdb_id: null, kind: null }) });
    await openPicker(page, []);
    await field(page).fill("Інтерстеллар");
    await expect(textSearch(page)).toBeVisible();
    await field(page).press("Enter");
    await expect(page).toHaveURL("/search/abc");
    expect(bodies(sent)).toEqual([{ query: "Інтерстеллар" }]);
  });

  test("порожнє поле нічого не питає й нічого не пропонує", async ({ page }) => {
    await stopClock(page);
    const calls = await spyFetch(page);
    await mockCatalog(page, TITLES);
    await openBoard(page);
    await page.keyboard.press("Control+K");
    await field(page).fill("   ");
    await field(page).press("Enter");
    await page.clock.runFor(TYPING_PAUSE_MS * 3);
    expect(await catalogCalls(calls)).toEqual([]);
    await expect(textSearch(page)).toHaveCount(0);
    await expect(panel(page).getByRole("option")).toHaveCount(0);
  });
});

// Поведінка, яка вже була на червоному коміті: тести пройшли б і без коду, тож вони тут, а не в червоних комітах.
test.describe("запобіжники", () => {
  test("кнопка «Пошук» у меню відкриває той самий пошук", async ({ page }) => {
    await openBoard(page);
    await menu(page).getByRole("link", { name: "Пошук", exact: true }).click();
    await expect(field(page)).toBeFocused();
  });
});
