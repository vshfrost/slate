import type { Page } from "@playwright/test";

import type { Work } from "../../src/search/types";
import { spyFetch, stopClock } from "./support/page";
import { openBoard, row, searchView } from "./support/search";
import { bodies, expect, mockGet, mockSend, test, type Reply } from "./support/test";
import { mockWall } from "./support/wall";

const POLL_MS = 2000;
const SEARCH = "/board/searches/abc";
const WAIT = `${SEARCH}/wait`;

const STABLE = "Найстабільніший стрім";
const ukrainian = row(1, "4K Dolby Vision", "WEB-DL", { mark: "stream", badge: STABLE });
const english = row(3, "4K HDR10", "WEB-DL", { mark: "stream", badge: STABLE });
const pauses = row(2, "1080p", "WEB-DL", {
  mark: "stream",
  warning: "Можливі паузи: запас швидкості невеликий",
  reason: "стрім, дай буфер",
  have_mbps: 27,
});
const download = row(4, "1080p", "BDRip", { action: "download", reason: "скачати ~5 год", have_mbps: 9, best_download: true });

const GROUPS = [
  { heading: "Українською", rows: [ukrainian] },
  { heading: "Англійською", rows: [english] },
];
const READY = searchView({ groups: GROUPS, best_download: download });

const menu = (page: Page) => page.getByRole("navigation", { name: "Меню" });
const panel = (page: Page) => page.getByRole("dialog", { name: "Пошук", exact: true });
const field = (page: Page) => page.getByRole("textbox", { name: "Що шукати" });
const find = (page: Page) => page.getByRole("button", { name: "Знайти в мережі" });
const results = (page: Page) => page.getByRole("dialog", { name: /Дюна/ });
const line = (page: Page, name: string) => page.getByRole("listitem", { name, exact: true });

async function openPanel(page: Page): Promise<void> {
  await openBoard(page);
  await menu(page).getByRole("button", { name: "Пошук" }).click();
}

// Адреса пошуку, відкрита напряму, з однією незмінною відповіддю.
async function openSearch(page: Page, view = READY): Promise<void> {
  await mockGet(page, SEARCH, { json: view });
  await page.goto("/search/abc");
  await expect(results(page)).toBeVisible();
}

test.describe("поле пошуку", () => {
  test("лупа в меню відкриває поле з підписом і кнопку «Знайти в мережі»", async ({ page }) => {
    await openPanel(page);
    await expect(panel(page).getByRole("textbox", { name: "Що шукати" })).toBeFocused();
    await expect(panel(page).getByRole("button", { name: "Знайти в мережі" })).toBeVisible();
  });

  test("саме введення тексту не запускає пошук у мережі: іде лише читання стіни й листа очікування", async ({ page }) => {
    await stopClock(page);
    const calls = await spyFetch(page);
    await openPanel(page);
    const before = (await calls()).length;
    await field(page).pressSequentially("Дюна");
    await page.clock.runFor(POLL_MS);
    const asked = (await calls()).slice(before);
    expect(asked.filter((call) => call.method !== "GET")).toEqual([]);
    expect(asked.filter((call) => call.path.startsWith("/board/searches"))).toEqual([]);
  });

  test("кнопка «Знайти в мережі» запускає пошук і веде на його адресу", async ({ page }) => {
    const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "abc" } });
    await mockGet(page, SEARCH, { json: searchView() });
    await openPanel(page);
    await field(page).fill("Дюна");
    await find(page).click();
    await expect(page).toHaveURL("/search/abc");
    expect(bodies(sent)).toEqual([{ query: "Дюна" }]);
  });

  test("Enter у полі теж запускає пошук", async ({ page }) => {
    const sent = await mockSend(page, "POST", "/board/searches", { status: 202, json: { id: "abc" } });
    await mockGet(page, SEARCH, { json: searchView() });
    await openPanel(page);
    await field(page).fill("Дюна");
    await field(page).press("Enter");
    await expect(page).toHaveURL("/search/abc");
    expect(sent).toHaveLength(1);
  });

  test("порожнє поле: Enter і кнопка нічого не шлють", async ({ page }) => {
    await stopClock(page);
    const calls = await spyFetch(page);
    await openPanel(page);
    const before = (await calls()).length;
    await field(page).fill("   ");
    await field(page).press("Enter");
    await expect(find(page)).toBeDisabled();
    await page.clock.runFor(POLL_MS);
    expect(await calls()).toHaveLength(before);
  });

  test("сервер відмовив — текст помилки біля поля, вікно лишається", async ({ page }) => {
    await mockSend(page, "POST", "/board/searches", { status: 422, json: { code: "invalid_value", message: "Напиши, що шукати" } });
    await openPanel(page);
    await field(page).fill("Дюна");
    await field(page).press("Enter");
    await expect(panel(page).getByRole("alert")).toContainText("Напиши, що шукати");
    await expect(panel(page)).toBeVisible();
  });
});

test.describe("пошук у мережі: стан", () => {
  test("оновлення сторінки: пошук читається за адресою", async ({ page }) => {
    const calls = await spyFetch(page);
    await openSearch(page);
    const first = (await calls()).find((call) => call.path.startsWith("/board/searches"));
    expect(first).toMatchObject({ method: "GET", path: SEARCH, search: "", file: null });
  });

  test("шукає — «Шукаю в мережі…», потім «Перевірено N зі M» зі смугою", async ({ page }) => {
    const replies = [
      searchView({ status: "searching", checked: 0, total: 0 }),
      searchView({ status: "checking", checked: 2, total: 5 }),
      searchView({ status: "ready", checked: 5, total: 5 }),
    ];
    await mockGet(page, SEARCH, () => ({ json: replies.shift() ?? READY }));
    await stopClock(page);
    await page.goto("/search/abc");
    await expect(page.getByText("Шукаю в мережі…")).toBeVisible();
    await page.clock.runFor(POLL_MS);
    await expect(page.getByText("Перевірено 2 зі 5")).toBeVisible();
    await expect(page.getByRole("progressbar", { name: "Перевірено" })).toHaveAttribute("aria-valuenow", "40");
    await page.clock.runFor(POLL_MS);
    await expect(page.getByText(/Перевірено/)).toHaveCount(0);
  });

  test("готовий пошук більше не опитується", async ({ page }) => {
    await stopClock(page);
    const calls = await spyFetch(page);
    await openSearch(page);
    await page.clock.runFor(10_000);
    expect((await calls()).filter((call) => call.path === SEARCH)).toHaveLength(1);
  });

  test("один запит стану не вдався → результати лишаються, опитування триває з тим самим інтервалом", async ({ page }) => {
    const replies: Reply[] = [
      { json: searchView({ status: "checking", checked: 2, total: 5, groups: GROUPS }) },
      "offline",
      { json: searchView({ status: "checking", checked: 4, total: 5, groups: GROUPS }) },
    ];
    await mockGet(page, SEARCH, () => replies.shift() ?? { json: READY });
    await stopClock(page);
    const calls = await spyFetch(page);
    const polls = async () => (await calls()).filter((call) => call.path === SEARCH);
    const kept = async () => {
      await expect(page.getByText("Перевірено 2 зі 5")).toBeVisible();
      await expect(line(page, "4K Dolby Vision · WEB-DL")).toBeVisible();
      await expect(page.getByRole("alert")).toHaveCount(0);
    };
    await page.goto("/search/abc");
    await expect(page.getByText("Перевірено 2 зі 5")).toBeVisible();
    await page.clock.runFor(POLL_MS);
    // Другий запит зірвався, і сторінка це вже опрацювала: наступний таймер стоїть.
    await expect.poll(async () => (await polls()).map((call) => call.done)).toEqual([true, true]);
    await kept();
    await page.clock.runFor(1000);
    expect(await polls()).toHaveLength(2);
    await kept();
    await page.clock.runFor(1500);
    expect(await polls()).toHaveLength(3);
    await expect(page.getByText("Перевірено 4 зі 5")).toBeVisible();
  });

  test("перше завантаження не вдалося → помилка й «Повторити», і повтор показує пошук", async ({ page }) => {
    const replies: Reply[] = ["offline"];
    await mockGet(page, SEARCH, () => replies.shift() ?? { json: READY });
    await page.goto("/search/abc");
    const alert = page.getByRole("alert");
    await expect(alert).toContainText("Не вдалося завантажити");
    await alert.getByRole("button", { name: "Повторити" }).click();
    await expect(results(page)).toBeVisible();
  });

  test("пошук не знайдено (404) — зрозумілий текст і лист очікування не пропонується", async ({ page }) => {
    await mockGet(page, SEARCH, { status: 404, json: { code: "not_found" } });
    await page.goto("/search/abc");
    await expect(page.getByText("Пошук застарів або не знайдений. Повтори пошук.")).toBeVisible();
    await expect(page.getByRole("button", { name: "Чекати", exact: true })).toHaveCount(0);
  });

  test("збій пошуку — текст помилки", async ({ page }) => {
    const message = "Пошук не вдався: Prowlarr не відповідає. Спробуй пізніше.";
    await mockGet(page, SEARCH, { json: searchView({ status: "failed", message }) });
    await page.goto("/search/abc");
    await expect(page.getByRole("alert")).toContainText(message);
  });

  test("нічого не знайдено — текст сервера й «Чекати»", async ({ page }) => {
    await openSearch(page, searchView({ total: 0, checked: 0, message: "Нічого не знайдено." }));
    await expect(page.getByText("Нічого не знайдено.")).toBeVisible();
    await expect(page.getByRole("button", { name: "Чекати", exact: true })).toBeVisible();
  });

  test("пошук старший за добу — текст сервера, дій нема", async ({ page }) => {
    await openSearch(page, searchView({ status: "expired", message: "Пошук застарів, повтори.", groups: GROUPS }));
    await expect(page.getByText("Пошук застарів, повтори.")).toBeVisible();
    await expect(page.getByRole("button", { name: "Стрімити" })).toHaveCount(0);
  });

  test("«Закрити» веде на борду", async ({ page }) => {
    await mockWall(page, []);
    await openSearch(page);
    await results(page).getByRole("button", { name: "Закрити" }).click();
    await expect(page).toHaveURL("/");
  });
});

test.describe("пошук у мережі: результати", () => {
  test("групи за мовами з заголовками й рядками", async ({ page }) => {
    await openSearch(page);
    await expect(results(page).getByRole("heading", { name: "Українською" })).toBeVisible();
    await expect(results(page).getByRole("heading", { name: "Англійською" })).toBeVisible();
    await expect(line(page, "4K Dolby Vision · WEB-DL")).toBeVisible();
    await expect(line(page, "4K HDR10 · WEB-DL")).toBeVisible();
  });

  test("рядок показує відзнаку, швидкість, потребу, розмір і причину", async ({ page }) => {
    await openSearch(page);
    const item = line(page, "4K Dolby Vision · WEB-DL");
    await expect(item.getByText(STABLE, { exact: true })).toBeVisible();
    await expect(item.getByText("Є 150 Мбіт/с · потрібно 17,9 Мбіт/с · 20 ГБ", { exact: true })).toBeVisible();
    await expect(item.getByText("стрім", { exact: true })).toBeVisible();
    await expect(item.getByRole("button", { name: "Стрімити" })).toBeVisible();
  });

  test("відзнака є в усіх мовах", async ({ page }) => {
    await openSearch(page);
    await expect(page.getByText(STABLE, { exact: true })).toHaveCount(2);
    await expect(line(page, "4K Dolby Vision · WEB-DL").getByText(STABLE, { exact: true })).toBeVisible();
    await expect(line(page, "4K HDR10 · WEB-DL").getByText(STABLE, { exact: true })).toBeVisible();
  });

  test("запас від 1,3 до 2 — без відзнаки, з попередженням про паузи", async ({ page }) => {
    await openSearch(page, searchView({ groups: [{ heading: "Українською", rows: [pauses] }] }));
    const item = line(page, "1080p · WEB-DL");
    await expect(item.getByText("Можливі паузи: запас швидкості невеликий")).toBeVisible();
    await expect(item.getByText(STABLE)).toHaveCount(0);
  });

  test("швидкість чи потреба невідома — це видно, відзнаки нема", async ({ page }) => {
    const unknown = row(1, "4K Dolby Vision", "WEB-DL", { mark: "stream", have_mbps: null, need_mbps: null });
    await openSearch(page, searchView({ groups: [{ heading: "Українською", rows: [unknown] }] }));
    const item = line(page, "4K Dolby Vision · WEB-DL");
    await expect(item.getByText("Є невідомо · потрібно невідомо · 20 ГБ", { exact: true })).toBeVisible();
    await expect(item.getByText(STABLE)).toHaveCount(0);
  });

  test("«Найкраще для скачування» — одна позначка, дія «Скачати»", async ({ page }) => {
    await openSearch(page);
    await expect(page.getByText("Найкраще для скачування", { exact: true })).toHaveCount(1);
    await expect(line(page, "1080p · BDRip").getByRole("button", { name: "Скачати" })).toBeVisible();
  });

  test("кнопки «Інші варіанти» нема: показано лише групи й найкраще для скачування", async ({ page }) => {
    await openSearch(page);
    await expect(page.getByRole("listitem")).toHaveCount(3);
    await expect(page.getByRole("button", { name: "Інші варіанти" })).toHaveCount(0);
  });

  test("тайтл уже на телевізорі — підказка й усі роздачі", async ({ page }) => {
    await openSearch(page, { ...READY, on_tv: { hint: "Уже на телевізорі" } });
    await expect(page.getByText("Уже на телевізорі")).toBeVisible();
    await expect(line(page, "4K Dolby Vision · WEB-DL")).toBeVisible();
    await expect(line(page, "4K Dolby Vision · WEB-DL").getByRole("button", { name: "Стрімити" })).toBeEnabled();
  });

  test("роздача, яку вже додано, каже про це й не має кнопки дії", async ({ page }) => {
    const added = row(1, "4K Dolby Vision", "WEB-DL", { mark: "stream", added: "✅ вже на стрімі" });
    await openSearch(page, searchView({ groups: [{ heading: "Українською", rows: [added] }] }));
    const item = line(page, "4K Dolby Vision · WEB-DL");
    await expect(item.getByText("✅ вже на стрімі")).toBeVisible();
    await expect(item.getByRole("button", { name: "Стрімити" })).toHaveCount(0);
  });
});

test.describe("пошук у мережі: дії", () => {
  test("«Стрімити» шле дію рядка й показує, що роздачу додають", async ({ page }) => {
    const sent = await mockSend(page, "POST", `${SEARCH}/rows/1`, { status: 202, json: { status: "adding" } });
    await openSearch(page);
    const item = line(page, "4K Dolby Vision · WEB-DL");
    await item.getByRole("button", { name: "Стрімити" }).click();
    await expect(item.getByText("Додається…")).toBeVisible();
    await expect.poll(() => bodies(sent)).toEqual([{ action: "stream", confirmed: false }]);
  });

  test("«Скачати» шле дію download", async ({ page }) => {
    const sent = await mockSend(page, "POST", `${SEARCH}/rows/4`, { status: 202, json: { status: "adding" } });
    await openSearch(page);
    await line(page, "1080p · BDRip").getByRole("button", { name: "Скачати" }).click();
    await expect.poll(() => bodies(sent)).toEqual([{ action: "download", confirmed: false }]);
  });

  test("сервер каже, що роздача вже додана, — рядок показує позначку, дубля нема", async ({ page }) => {
    await mockSend(page, "POST", `${SEARCH}/rows/1`, { json: { status: "already", added: "✅ вже на стрімі" } });
    await openSearch(page);
    const item = line(page, "4K Dolby Vision · WEB-DL");
    await item.getByRole("button", { name: "Стрімити" }).click();
    await expect(item.getByText("✅ вже на стрімі")).toBeVisible();
  });

  test("стрім видалить скачане — рядок питає, «Замінити» шле запит із підтвердженням заміни", async ({ page }) => {
    const ask = "У Jellyfin уже є скачана версія: «Дюна». Стрім замінить її: скачані файли буде видалено, коли стрім додасться. Замінити?";
    let first = true;
    const sent = await mockSend(page, "POST", `${SEARCH}/rows/1`, () => {
      const answer: Reply = first ? { status: 409, json: { code: "needs_replace_confirmation", message: ask } } : { status: 202, json: { status: "adding" } };
      first = false;
      return answer;
    });
    await openSearch(page);
    const item = line(page, "4K Dolby Vision · WEB-DL");
    await item.getByRole("button", { name: "Стрімити" }).click();
    await expect(item.getByRole("alert")).toContainText("скачана версія");
    await item.getByRole("button", { name: "Замінити" }).click();
    await expect(item.getByText("Додається…")).toBeVisible();
    await expect.poll(() => bodies(sent)).toEqual([
      { action: "stream", confirmed: false },
      { action: "stream", confirmed: false, replace_confirmed: true },
    ]);
  });

  test("«Скасувати» під питанням про заміну повертає кнопку «Стрімити» без нового запиту", async ({ page }) => {
    const sent = await mockSend(page, "POST", `${SEARCH}/rows/1`, { status: 409, json: { code: "needs_replace_confirmation", message: "Замінити скачану версію?" } });
    await openSearch(page);
    const item = line(page, "4K Dolby Vision · WEB-DL");
    await item.getByRole("button", { name: "Стрімити" }).click();
    await item.getByRole("button", { name: "Скасувати" }).click();
    await expect(item.getByRole("button", { name: "Стрімити" })).toBeVisible();
    expect(sent).toHaveLength(1);
  });

  test("збій додавання — текст помилки біля рядка", async ({ page }) => {
    await mockSend(page, "POST", `${SEARCH}/rows/1`, { status: 409, json: { code: "conflict", message: "Пошук застарів, повтори." } });
    await openSearch(page);
    const item = line(page, "4K Dolby Vision · WEB-DL");
    await item.getByRole("button", { name: "Стрімити" }).click();
    await expect(item.getByRole("alert")).toContainText("Пошук застарів, повтори.");
  });
});

test.describe("пошук у мережі: «Чекати»", () => {
  const work: Work = { tmdb_id: 1, kind: "movie", title: "Дюна: Частина друга", year: 2024 };
  const question = (page: Page) => page.getByRole("dialog", { name: "Чекати", exact: true });
  const wait = (page: Page) => page.getByRole("button", { name: "Чекати", exact: true }).click();

  test("«Чекати» питає, чи це той твір, і «Так» додає в лист очікування", async ({ page }) => {
    await mockGet(page, WAIT, { json: { status: "confirm", work, season: null } });
    const sent = await mockSend(page, "POST", WAIT, { json: { status: "added" } });
    await openSearch(page);
    await wait(page);
    await expect(question(page).getByText("Дюна: Частина друга (2024)", { exact: true })).toBeVisible();
    await expect(question(page).getByText("Це той фільм?")).toBeVisible();
    await question(page).getByRole("button", { name: "Так" }).click();
    await expect(page.getByText("Додано в лист очікування")).toBeVisible();
    expect(bodies(sent)).toEqual([{ tmdb_id: 1, kind: "movie" }]);
  });

  test("точного збігу нема — вибір із варіантів", async ({ page }) => {
    const other: Work = { ...work, tmdb_id: 2, title: "Дюна", year: 1984 };
    await mockGet(page, WAIT, { json: { status: "choose", options: [work, other] } });
    const sent = await mockSend(page, "POST", WAIT, { json: { status: "added" } });
    await openSearch(page);
    await wait(page);
    await question(page).getByRole("button", { name: "Дюна (1984)" }).click();
    await expect.poll(() => bodies(sent)).toEqual([{ tmdb_id: 2, kind: "movie" }]);
  });

  test("твір уже в листі — це сказано", async ({ page }) => {
    await mockGet(page, WAIT, { json: { status: "confirm", work, season: 2 } });
    await mockSend(page, "POST", WAIT, { json: { status: "already" } });
    await openSearch(page);
    await wait(page);
    await expect(question(page).getByText("Чекаємо сезон 2")).toBeVisible();
    await question(page).getByRole("button", { name: "Так" }).click();
    await expect(page.getByText("Цей твір уже в листі очікування")).toBeVisible();
  });

  test("каталог не відповідає — текст сервера, нічого не додано", async ({ page }) => {
    const message = "Каталог не відповідає — у лист не додано. Спробуй пізніше.";
    await mockGet(page, WAIT, { json: { status: "catalog_down", message } });
    await openSearch(page);
    await wait(page);
    await expect(page.getByText(message)).toBeVisible();
  });
});
