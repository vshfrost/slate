import type { Page } from "@playwright/test";

import type { Release, TitleCard } from "../../src/title/types";
import { spyWrites, stopClock } from "./support/page";
import { expect, mockSend, test } from "./support/test";
import { cardOf, full, openTitle } from "./support/title";

const QUEUED = { status: 202, json: { status: "queued" } };

const streaming = (patch: Partial<Release> = {}): Release => full({ streaming: true, ...patch });
const downloaded = (patch: Partial<Release> = {}): Release => full({ download: { percent: 100, speed: 0, eta: 0, remux: "clean", problem: null }, ...patch });

const trash = (page: Page) => page.getByRole("button", { name: "Видалити роздачу", exact: true });
const choice = (page: Page, name: string) => page.getByRole("dialog", { name: "Що прибрати?" }).getByRole("button", { name, exact: true });
const question = (page: Page, name: string) => page.getByRole("dialog", { name });
const answer = (page: Page, name: "Так" | "Ні") => page.getByRole("dialog").getByRole("button", { name, exact: true });

// Кошик → вибір → питання.
async function ask(page: Page, name: "Прибрати стрім" | "Прибрати лише торент" | "Видалити з файлами"): Promise<void> {
  await trash(page).click();
  await choice(page, name).click();
}

const removal = (hash: string) => `/board/releases/${hash}/remove`;
const removed = (hash: string, mode: "stream" | "files" | "torrent") => ({ method: "POST", path: removal(hash), body: { mode } });

// Картка з підміненим прибиранням роздачі `hash` і журналом запитів зі зміною.
async function open(page: Page, card: TitleCard, hash = "aa11") {
  const sent = await spyWrites(page);
  await mockSend(page, "POST", removal(hash), QUEUED);
  await openTitle(page, card);
  return sent;
}

test.describe("кошик", () => {
  test("без стріму й скачування кошика нема", async ({ page }) => {
    await openTitle(page, cardOf({ releases: [full()] }));
    await expect(trash(page)).toHaveCount(0);
  });

  test("стрім → у виборі лише «Прибрати стрім»", async ({ page }) => {
    await openTitle(page, cardOf({ releases: [streaming()] }));
    await trash(page).click();
    await expect(choice(page, "Прибрати стрім")).toBeVisible();
    await expect(choice(page, "Видалити з файлами")).toHaveCount(0);
    await expect(choice(page, "Прибрати лише торент")).toHaveCount(0);
  });

  test("скачане → у виборі «Прибрати лише торент» і «Видалити з файлами»", async ({ page }) => {
    await openTitle(page, cardOf({ releases: [downloaded()] }));
    await trash(page).click();
    await expect(choice(page, "Прибрати лише торент")).toBeVisible();
    await expect(choice(page, "Видалити з файлами")).toBeVisible();
    await expect(choice(page, "Прибрати стрім")).toHaveCount(0);
  });

  test("стрім і скачування однієї роздачі → усі три дії", async ({ page }) => {
    await openTitle(page, cardOf({ releases: [downloaded({ streaming: true })] }));
    await trash(page).click();
    await expect(choice(page, "Прибрати стрім")).toBeVisible();
    await expect(choice(page, "Видалити з файлами")).toBeVisible();
    await expect(choice(page, "Прибрати лише торент")).toBeVisible();
  });

  test("«Скасувати» у виборі закриває його без запитів", async ({ page }) => {
    const sent = await open(page, cardOf({ releases: [streaming()] }));
    await trash(page).click();
    await page.getByRole("dialog", { name: "Що прибрати?" }).getByRole("button", { name: "Скасувати", exact: true }).click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    expect(await sent()).toEqual([]);
  });
});

test.describe("прибрати стрім", () => {
  test("без підтвердження нічого не йде: питання, «Ні» його закриває", async ({ page }) => {
    const sent = await open(page, cardOf({ releases: [streaming()] }));
    await ask(page, "Прибрати стрім");
    await expect(question(page, "Прибрати стрім?").getByText(/Стрім «Дюна» зникне з телевізора/)).toBeVisible();
    expect(await sent()).toEqual([]);
    await answer(page, "Ні").click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    expect(await sent()).toEqual([]);
  });

  test("«Так» шле запит прибрати стрім цієї роздачі за hash", async ({ page }) => {
    const sent = await open(page, cardOf({ releases: [streaming({ hash: "aa11" })] }));
    await ask(page, "Прибрати стрім");
    await answer(page, "Так").click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    expect(await sent()).toEqual([removed("aa11", "stream")]);
  });
});

test.describe("прибрати скачане", () => {
  test("«Видалити з файлами» → окреме підтвердження називає наслідок, «Так» шле mode=files", async ({ page }) => {
    const sent = await open(page, cardOf({ releases: [downloaded({ hash: "bb22" })] }), "bb22");
    await ask(page, "Видалити з файлами");
    await expect(question(page, "Видалити з файлами?").getByText(/разом з файлами/)).toBeVisible();
    expect(await sent()).toEqual([]);
    await answer(page, "Так").click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    expect(await sent()).toEqual([removed("bb22", "files")]);
  });

  test("«Прибрати лише торент» → окреме підтвердження: файли лишаться в Jellyfin; «Так» шле mode=torrent", async ({ page }) => {
    const sent = await open(page, cardOf({ releases: [downloaded({ hash: "bb22" })] }), "bb22");
    await ask(page, "Прибрати лише торент");
    await expect(question(page, "Прибрати лише торент?").getByText(/Файли лишаться в Jellyfin/)).toBeVisible();
    expect(await sent()).toEqual([]);
    await answer(page, "Так").click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    expect(await sent()).toEqual([removed("bb22", "torrent")]);
  });

  test("відмова на питанні про файли нічого не шле, кошик лишається", async ({ page }) => {
    const sent = await open(page, cardOf({ releases: [downloaded({ hash: "bb22" })] }), "bb22");
    await ask(page, "Видалити з файлами");
    await answer(page, "Ні").click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    expect(await sent()).toEqual([]);
    await expect(trash(page)).toBeVisible();
  });

  test("торент прибрано, файли лишились → картка каже про це", async ({ page }) => {
    await openTitle(page, cardOf({ available: true, releases: [full({ kept: true })] }));
    await expect(page.getByText(/Файли лишились у Jellyfin/)).toBeVisible();
    await expect(page.getByRole("img", { name: "Доступно", exact: true })).toBeVisible();
  });
});

test.describe("яка саме роздача", () => {
  test("прибирається активна, а не заміщена", async ({ page }) => {
    const replaced = streaming({ id: "o", name: "Рік S01", hash: "o1", replaced: true });
    const sent = await open(page, cardOf({ releases: [replaced, streaming({ id: "n", name: "Рік S02", hash: "n2" })] }), "n2");
    await ask(page, "Прибрати стрім");
    await expect(question(page, "Прибрати стрім?").getByText(/Рік S02/)).toBeVisible();
    await answer(page, "Так").click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    expect(await sent()).toEqual([removed("n2", "stream")]);
  });
});

test.describe("після прибирання", () => {
  // Годинник стоїть: картку перечитує сама дія, а не фонове оновлення.
  test.beforeEach(async ({ page }) => {
    await stopClock(page);
  });

  test("картка оновлюється: стрім прибрано → «Доступно» зникає, тайтл лишається", async ({ page }) => {
    let card = cardOf({ available: true, releases: [streaming()] });
    await mockSend(page, "POST", removal("aa11"), () => {
      card = cardOf({ available: false, releases: [full()] });
      return QUEUED;
    });
    await openTitle(page, card, () => card);
    await expect(page.getByRole("img", { name: "Доступно", exact: true })).toBeVisible();
    await ask(page, "Прибрати стрім");
    await answer(page, "Так").click();
    await expect(page.getByText("Поки не на телевізорі", { exact: true })).toBeVisible();
    await expect(page.getByRole("heading", { level: 1, name: "Дюна" })).toBeVisible();
    await expect(page.getByRole("img", { name: "Доступно", exact: true })).toHaveCount(0);
  });

  test("Прибирання йде в черзі → картка каже «Прибираємо…»", async ({ page }) => {
    await open(page, cardOf({ releases: [streaming()] }));
    await ask(page, "Прибрати стрім");
    await answer(page, "Так").click();
    await expect(page.getByText("Прибираємо…", { exact: true })).toBeVisible();
  });

  test("роздачі вже нема (404) → повідомлення, картка оновлюється", async ({ page }) => {
    let card = cardOf({ releases: [streaming()] });
    await mockSend(page, "POST", removal("aa11"), () => {
      card = cardOf({ releases: [full()] });
      return { status: 404, json: { detail: "gone" } };
    });
    await openTitle(page, card, () => card);
    await ask(page, "Прибрати стрім");
    await answer(page, "Так").click();
    await expect(page.getByRole("alert")).toContainText("Роздачі вже нема");
    await expect(trash(page)).toHaveCount(0);
  });

  test("збій сервера → повідомлення, кошик лишається для повтору", async ({ page }) => {
    await mockSend(page, "POST", removal("aa11"), { status: 500, json: { detail: "boom" } });
    await openTitle(page, cardOf({ releases: [streaming()] }));
    await ask(page, "Прибрати стрім");
    await answer(page, "Так").click();
    await expect(page.getByRole("alert")).toContainText("Не вдалося прибрати");
    await expect(trash(page)).toBeVisible();
  });
});
