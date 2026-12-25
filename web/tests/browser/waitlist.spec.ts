import type { Page } from "@playwright/test";

import type { FoundRow, TitleCard } from "../../src/title/types";
import type { Proposal, WaitItem, WaitWork } from "../../src/waitlist/types";
import { spyWrites } from "./support/page";
import { row as searchRow, searchView } from "./support/search";
import { expect, mockGet, mockSend, test, type Reply } from "./support/test";
import { cardOf, openTitle } from "./support/title";
import { entry, openWaitlist, WAITLIST } from "./support/waitlist";
import { item, mockWall, wallLinks } from "./support/wall";

const PROPOSAL = `${WAITLIST}/proposal`;
const WORK: WaitWork = { tmdb_id: 27205, kind: "movie", title: "Inception", year: 2010, poster: null };
const ADDED: Reply = { json: { status: "added", message: null } };

const row = (page: Page, text: string) => page.getByRole("listitem").filter({ hasText: text });
const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });

// Відповідь каталогу на назву. Повертає адреси запитів по порядку.
async function mockProposal(page: Page, proposal: Proposal): Promise<URL[]> {
  const asked: URL[] = [];
  await mockGet(page, PROPOSAL, (url) => {
    asked.push(url);
    return { json: proposal };
  });
  return asked;
}

async function ask(page: Page, query: string): Promise<void> {
  await page.getByRole("textbox", { name: "Назва" }).fill(query);
  await button(page, "Знайти").click();
}

test.describe("лист очікування: список", () => {
  test("рядок має постер, назву, рік і дату додавання", async ({ page }) => {
    await openWaitlist(page, [entry()]);
    const line = row(page, "Початок");
    await expect(line.getByRole("img", { name: "Початок" })).toHaveAttribute("src", "/board/waitlist/w1/poster");
    await expect(line.getByText("2010", { exact: true })).toBeVisible();
    await expect(line.getByText(/2 січня 2026/)).toBeVisible();
  });

  test("серіал показує сезон, фільм — ні", async ({ page }) => {
    await openWaitlist(page, [entry(), entry({ id: "w2", title: "Дюна: Пророцтво", year: 2024, season: 2, kind: "tv", poster: null })]);
    await expect(row(page, "Дюна: Пророцтво").getByText("Сезон 2", { exact: true })).toBeVisible();
    await expect(row(page, "Початок")).toBeVisible();
    await expect(row(page, "Початок").getByText(/Сезон/)).toHaveCount(0);
    await expect(page.getByText(/Сезон 1/)).toHaveCount(0);
  });

  test("нема постера → заглушка «Без постера»", async ({ page }) => {
    await openWaitlist(page, [entry({ poster: null })]);
    await expect(page.getByRole("img", { name: "Без постера" })).toBeVisible();
  });

  test("порожній лист: «Лист очікування порожній», а форма додавання лишається", async ({ page }) => {
    await openWaitlist(page, []);
    await expect(page.getByRole("status")).toHaveText("Лист очікування порожній");
    await expect(page.getByRole("textbox", { name: "Назва" })).toBeVisible();
  });
});

test.describe("лист очікування: додати за назвою", () => {
  test("питає, чи це той твір, і лише після «Так» додає", async ({ page }) => {
    const sent = await spyWrites(page);
    const asked = await mockProposal(page, { status: "confirm", work: WORK, season: null });
    await mockSend(page, "POST", WAITLIST, ADDED);
    await openWaitlist(page, []);
    await ask(page, "Inception");
    await expect(page.getByText("Inception (2010)", { exact: true })).toBeVisible();
    await expect(page.getByText("Це той фільм?")).toBeVisible();
    expect(await sent()).toEqual([]);
    expect(asked.map((url) => url.searchParams.get("query"))).toEqual(["Inception"]);

    await button(page, "Так").click();
    await expect(page.getByText("Додано в лист очікування")).toBeVisible();
    expect(await sent()).toEqual([{ method: "POST", path: WAITLIST, body: { query: "Inception", tmdb_id: 27205, kind: "movie" } }]);
  });

  test("серіал: «Чекаємо сезон N»", async ({ page }) => {
    const work: WaitWork = { ...WORK, kind: "tv", title: "Дюна: Пророцтво", year: 2024 };
    await mockProposal(page, { status: "confirm", work, season: 2 });
    await openWaitlist(page, []);
    await ask(page, "Дюна: Пророцтво");
    await expect(page.getByText("Чекаємо сезон 2")).toBeVisible();
    await expect(page.getByText("Це той серіал?")).toBeVisible();
  });

  test("«Ні» нічого не додає", async ({ page }) => {
    const sent = await spyWrites(page);
    await mockProposal(page, { status: "confirm", work: WORK, season: null });
    await openWaitlist(page, []);
    await ask(page, "Inception");
    await button(page, "Ні").click();
    await expect(page.getByText("Це той фільм?")).toHaveCount(0);
    expect(await sent()).toEqual([]);
  });

  test("точного збігу нема → варіанти й «Жоден»; варіант і є підтвердження", async ({ page }) => {
    const sent = await spyWrites(page);
    await mockProposal(page, {
      status: "choose",
      options: [
        { ...WORK, tmdb_id: 438631, title: "Дюна", year: 2021 },
        { ...WORK, tmdb_id: 90228, title: "Дюна: Пророцтво", kind: "tv", year: 2024 },
      ],
    });
    await mockSend(page, "POST", WAITLIST, ADDED);
    await openWaitlist(page, []);
    await ask(page, "Дюна");
    await expect(page.getByText("Точного збігу нема. Який твір чекаємо?")).toBeVisible();
    await expect(button(page, "Жоден")).toBeVisible();
    await button(page, "Дюна: Пророцтво (2024)").click();
    await expect(page.getByText("Додано в лист очікування")).toBeVisible();
    expect(await sent()).toEqual([{ method: "POST", path: WAITLIST, body: { query: "Дюна", tmdb_id: 90228, kind: "tv" } }]);
  });

  test("той самий твір удруге → «вже чекаємо»", async ({ page }) => {
    await mockProposal(page, { status: "confirm", work: WORK, season: null });
    await mockSend(page, "POST", WAITLIST, { json: { status: "already", message: null } });
    await openWaitlist(page, [entry()]);
    await ask(page, "Inception");
    await button(page, "Так").click();
    await expect(page.getByText("Цей твір уже чекаємо")).toBeVisible();
  });

  test("каталог мовчить → «не додано» з причиною, нічого не відправлено", async ({ page }) => {
    const message = "Каталог не відповідає — у лист не додано. Спробуй пізніше.";
    const sent = await spyWrites(page);
    await mockProposal(page, { status: "catalog_down", message });
    await openWaitlist(page, []);
    await ask(page, "Inception");
    await expect(page.getByRole("alert")).toHaveText(message);
    expect(await sent()).toEqual([]);
  });

  test("каталог не знає твору → «не додано» з причиною", async ({ page }) => {
    const message = "Каталог не знає такого твору — у лист не додано.";
    await mockProposal(page, { status: "unknown", message });
    await openWaitlist(page, []);
    await ask(page, "Вигадка");
    await expect(page.getByRole("alert")).toHaveText(message);
  });

  test("після додавання список читається знову", async ({ page }) => {
    const list: WaitItem[] = [];
    await mockProposal(page, { status: "confirm", work: WORK, season: null });
    await mockSend(page, "POST", WAITLIST, () => {
      list.push(entry({ title: "Inception" }));
      return ADDED;
    });
    await openWaitlist(page, list);
    await expect(page.getByText("Лист очікування порожній")).toBeVisible();
    await ask(page, "Inception");
    await button(page, "Так").click();
    await expect(row(page, "Inception")).toBeVisible();
  });
});

test.describe("лист очікування: прибрати", () => {
  const remove = (page: Page) => button(page, "Прибрати «Початок»");
  const question = (page: Page) => page.getByRole("dialog", { name: "Прибрати з листа" });

  test("питає підтвердження і нічого не робить до «Прибрати»", async ({ page }) => {
    const sent = await spyWrites(page);
    await openWaitlist(page, [entry()]);
    await remove(page).click();
    await expect(question(page).getByText("Прибрати «Початок» з листа очікування?")).toBeVisible();
    expect(await sent()).toEqual([]);
  });

  test("підтвердження → запит і запис зникає зі списку", async ({ page }) => {
    const list = [entry()];
    const sent = await spyWrites(page);
    await mockSend(page, "DELETE", `${WAITLIST}/w1`, () => {
      list.length = 0;
      return { status: 204 };
    });
    await openWaitlist(page, list);
    await remove(page).click();
    await question(page).getByRole("button", { name: "Прибрати", exact: true }).click();
    await expect(page.getByRole("status")).toHaveText("Лист очікування порожній");
    expect(await sent()).toEqual([{ method: "DELETE", path: `${WAITLIST}/w1`, body: null }]);
  });

  test("«Скасувати» лишає запис і нічого не шле", async ({ page }) => {
    const sent = await spyWrites(page);
    await openWaitlist(page, [entry()]);
    await remove(page).click();
    await question(page).getByRole("button", { name: "Скасувати" }).click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await expect(row(page, "Початок")).toBeVisible();
    expect(await sent()).toEqual([]);
  });
});

test.describe("стіна: значки листа", () => {
  test("знайдене — значок «Знайдено», без «Додано з листа очікування»", async ({ page }) => {
    await mockWall(page, [item(1, { title: "Матриця", found: true })]);
    await page.goto("/");
    await expect(wallLinks(page).getByRole("img", { name: "Знайдено" })).toBeVisible();
    await expect(page.getByRole("img", { name: "Додано з листа очікування" })).toHaveCount(0);
  });

  test("додане з листа — значок «Додано з листа очікування» лишається", async ({ page }) => {
    await mockWall(page, [item(1, { title: "Матриця", wishlist: true, available: true })]);
    await page.goto("/");
    await expect(wallLinks(page).getByRole("img", { name: "Додано з листа очікування" })).toBeVisible();
    await expect(page.getByRole("img", { name: "Знайдено" })).toHaveCount(0);
  });
});

test.describe("картка знайденого", () => {
  const ROWS: FoundRow[] = [{ n: 1, quality: "2160p WEB-DL", ua: true, size: 40_000_000_000, seeders: 12 }];
  const plain = (patch: Partial<TitleCard> = {}): TitleCard =>
    cardOf({ title: "Матриця", year: 1999, available: false, releases: [], history: [], origin: "watched", ...patch });
  const found = (rows: FoundRow[] = ROWS): TitleCard => plain({ found: { id: "w1", rows } });
  const ADDING: Reply = { status: 202, json: { status: "adding" } };
  const orderPath = (n: number) => `${WAITLIST}/w1/rows/${String(n)}`;

  // Картка з журналом запитів зі зміною.
  async function open(page: Page, card: TitleCard) {
    const sent = await spyWrites(page);
    await openTitle(page, card);
    return sent;
  }

  test("значок «Знайдено» і три дії: «Стрімити», «Скачати», «Ще чекаємо»", async ({ page }) => {
    await openTitle(page, found());
    await expect(page.getByRole("img", { name: "Знайдено" })).toBeVisible();
    await expect(page.getByText("2160p WEB-DL", { exact: true })).toBeVisible();
    await expect(button(page, "Стрімити")).toBeVisible();
    await expect(button(page, "Скачати")).toBeVisible();
    await expect(button(page, "Ще чекаємо")).toBeVisible();
  });

  test("«Стрімити» ставить роздачу й каже, що додаємо", async ({ page }) => {
    await mockSend(page, "POST", orderPath(1), ADDING);
    const sent = await open(page, found());
    await button(page, "Стрімити").click();
    await expect(page.getByText(/Додаємо/)).toBeVisible();
    expect(await sent()).toEqual([{ method: "POST", path: orderPath(1), body: { action: "stream" } }]);
  });

  test("«Скачати» шле дію скачування", async ({ page }) => {
    await mockSend(page, "POST", orderPath(1), ADDING);
    const sent = await open(page, found());
    await button(page, "Скачати").click();
    await expect(page.getByText(/Додаємо/)).toBeVisible();
    expect(await sent()).toEqual([{ method: "POST", path: orderPath(1), body: { action: "download" } }]);
  });

  test("кілька роздач: у кожної свої «Стрімити» і «Скачати» за її номером", async ({ page }) => {
    await mockSend(page, "POST", orderPath(2), ADDING);
    const sent = await open(page, found([...ROWS, { n: 2, quality: "1080p BDRip", ua: false, size: 9_000_000_000, seeders: null }]));
    await row(page, "1080p BDRip").getByRole("button", { name: "Скачати" }).click();
    await expect(page.getByText(/Додаємо/)).toBeVisible();
    expect(await sent()).toEqual([{ method: "POST", path: orderPath(2), body: { action: "download" } }]);
  });

  test("«Ще чекаємо» повертає запис у лист і прибирає дії", async ({ page }) => {
    await mockSend(page, "POST", `${WAITLIST}/w1/keep`, { status: 204 });
    const sent = await open(page, found());
    await button(page, "Ще чекаємо").click();
    await expect(page.getByText("Повернено в лист очікування")).toBeVisible();
    await expect(button(page, "Стрімити")).toHaveCount(0);
    expect(await sent()).toEqual([{ method: "POST", path: `${WAITLIST}/w1/keep`, body: null }]);
  });

  test("запис уже зник (404) → пояснення, а не мовчання", async ({ page }) => {
    await mockSend(page, "POST", orderPath(1), { status: 404, json: { code: "not_found", message: "Запису вже нема в листі" } });
    await openTitle(page, found());
    await button(page, "Скачати").click();
    await expect(page.getByRole("alert")).toHaveText("Запису вже нема в листі");
  });

  test("картка без знайденого не має цих дій", async ({ page }) => {
    await openTitle(page, plain());
    for (const name of ["Стрімити", "Скачати", "Ще чекаємо"]) await expect(button(page, name)).toHaveCount(0);
  });

  test("додане з листа — значок лишається й у картці", async ({ page }) => {
    await openTitle(page, plain({ wishlist: true, available: true }));
    await expect(page.getByRole("img", { name: "Додано з листа очікування" })).toBeVisible();
  });
});

test.describe("картка знайденого: видача пошуку", () => {
  const plain = (patch: Partial<TitleCard> = {}): TitleCard =>
    cardOf({ title: "Матриця", year: 1999, available: false, releases: [], history: [], origin: "watched", ...patch });
  const SEARCH = searchView({
    groups: [
      { heading: "Українською", rows: [searchRow(1, "4K", "WEB-DL", { mark: "stream", reason: "стрім", badge: "Найстабільніший стрім" })] },
      { heading: "Російською", rows: [searchRow(3, "1080p", "WEB-DL", { mark: "stream", reason: "стрім", warning: "Можливі паузи: запас швидкості невеликий" })] },
    ],
    best_download: searchRow(2, "1080p", "WEB-DL", { action: "download", best_download: true, reason: "скачати ~5 год" }),
  });
  const card = (): TitleCard =>
    plain({ found: { id: "w1", rows: [{ n: 1, quality: "2160p WEB-DL", ua: true, size: 40_000_000_000, seeders: 12 }], search: SEARCH } });
  const ADDING: Reply = { status: 202, json: { status: "adding" } };
  const orderPath = (n: number) => `${WAITLIST}/w1/rows/${String(n)}`;

  test("групи за мовами, поради й відзнаки — як у видачі пошуку", async ({ page }) => {
    await openTitle(page, card());
    await expect(page.getByRole("heading", { name: "Українською" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Російською" })).toBeVisible();
    await expect(page.getByText("Найстабільніший стрім")).toBeVisible();
    await expect(page.getByText("Можливі паузи: запас швидкості невеликий")).toBeVisible();
    await expect(page.getByText("скачати ~5 год")).toBeVisible();
    await expect(page.getByText("Найкраще для скачування")).toBeVisible();
  });

  test("кожна роздача видачі має «Стрімити» і «Скачати»", async ({ page }) => {
    await openTitle(page, card());
    for (const name of ["4K · WEB-DL", "1080p · WEB-DL"]) {
      const item = page.getByRole("listitem", { name });
      for (const action of ["Стрімити", "Скачати"]) await expect(item.getByRole("button", { name: action, exact: true })).not.toHaveCount(0);
    }
  });

  test("«Скачати» роздачу іншої мови шле її номер із видачі", async ({ page }) => {
    await mockSend(page, "POST", orderPath(3), ADDING);
    const sent = await spyWrites(page);
    await openTitle(page, card());
    await page.getByRole("heading", { name: "Російською" }).locator("xpath=..").getByRole("button", { name: "Скачати", exact: true }).click();
    await expect(page.getByText(/Додаємо/)).toBeVisible();
    expect(await sent()).toEqual([{ method: "POST", path: orderPath(3), body: { action: "download" } }]);
  });

  test("нічого не натиснуто — жодного запису на сервер", async ({ page }) => {
    const sent = await spyWrites(page);
    await openTitle(page, card());
    await expect(page.getByRole("heading", { name: "Українською" })).toBeVisible();
    expect(await sent()).toEqual([]);
  });

  test("додати не вдалося — причина на картці, кнопки лишаються", async ({ page }) => {
    await mockSend(page, "POST", orderPath(1), { status: 500, json: { code: "failed", message: "Не вдалося поставити задачу" } });
    await openTitle(page, card());
    await page.getByRole("listitem", { name: "4K · WEB-DL" }).getByRole("button", { name: "Стрімити", exact: true }).click();
    await expect(page.getByRole("alert")).toHaveText("Не вдалося поставити задачу");
    await expect(page.getByRole("listitem", { name: "4K · WEB-DL" }).getByRole("button", { name: "Стрімити", exact: true })).toBeEnabled();
  });
});
