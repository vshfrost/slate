import type { Page } from "@playwright/test";

import type { FoundRow, TitleCard } from "../../src/title/types";
import { spyWrites } from "./support/page";
import { row as searchRow, searchView } from "./support/search";
import { expect, mockSend, test, type Reply } from "./support/test";
import { cardOf, openTitle } from "./support/title";
import { WAITLIST } from "./support/waitlist";
import { item, mockWall, wallLinks } from "./support/wall";

const row = (page: Page, text: string) => page.getByRole("listitem").filter({ hasText: text });
const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });

test.describe("стіна: значки листа", () => {
  // Нова головна показує лише чотири стани: переглянуто, скачування, помилка, нове (docs/web-board, «Стіна»).
  test("знайдене й додане з листа окремих значків на стіні не мають", async ({ page }) => {
    await mockWall(page, [item(1, { title: "Матриця", found: true }), item(2, { title: "Дюна", wishlist: true, available: true })]);
    await page.goto("/");
    await expect(wallLinks(page)).toHaveCount(2);
    await expect(wallLinks(page).getByRole("img")).toHaveCount(0);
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
