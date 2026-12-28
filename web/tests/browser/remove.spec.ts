import type { Page } from "@playwright/test";

import type { Release, TitleCard } from "../../src/title/types";
import { spyWrites, stopClock } from "./support/page";
import { expect, mockSend, test } from "./support/test";
import { cardOf, full, nextPoll, openTitle } from "./support/title";

const QUEUED = { status: 202, json: { status: "queued" } };

const streaming = (patch: Partial<Release> = {}): Release => full({ streaming: true, ...patch });
const downloaded = (patch: Partial<Release> = {}): Release => full({ download: { percent: 100, speed: 0, eta: 0, remux: "clean", problem: null }, ...patch });

const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });
const question = (page: Page, name: string) => page.getByRole("dialog", { name });
const answer = (page: Page, name: "Так" | "Ні") => page.getByRole("dialog").getByRole("button", { name, exact: true });
const releases = (page: Page) => page.getByRole("group", { name: "Роздача", exact: true });

const removal = (hash: string) => `/board/releases/${hash}/remove`;
const removed = (hash: string, mode: "stream" | "files" | "torrent") => ({ method: "POST", path: removal(hash), body: { mode } });

// Картка з підміненим прибиранням роздачі `hash` і журналом запитів зі зміною.
async function open(page: Page, card: TitleCard, hash = "aa11") {
  const sent = await spyWrites(page);
  await mockSend(page, "POST", removal(hash), QUEUED);
  await openTitle(page, card);
  return sent;
}

test.describe("прибрати стрім", () => {
  test("стрім → «Прибрати», а кнопок скачаного нема", async ({ page }) => {
    await openTitle(page, cardOf({ releases: [streaming()] }));
    await expect(button(page, "Прибрати")).toBeVisible();
    await expect(button(page, "Видалити з файлами")).toHaveCount(0);
    await expect(button(page, "Лише торент")).toHaveCount(0);
  });

  test("без підтвердження нічого не йде: питання, «Ні» його закриває", async ({ page }) => {
    const sent = await open(page, cardOf({ releases: [streaming()] }));
    await button(page, "Прибрати").click();
    await expect(question(page, "Прибрати стрім?")).toBeVisible();
    expect(await sent()).toEqual([]);
    await answer(page, "Ні").click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    expect(await sent()).toEqual([]);
  });

  test("«Так» шле запит прибрати стрім цієї роздачі за hash", async ({ page }) => {
    const sent = await open(page, cardOf({ releases: [streaming({ hash: "aa11" })] }));
    await button(page, "Прибрати").click();
    await answer(page, "Так").click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    expect(await sent()).toEqual([removed("aa11", "stream")]);
  });

  test("роздача, якої ні стрімлять, ні качають → кнопок прибирання нема", async ({ page }) => {
    await openTitle(page, cardOf({ releases: [full()] }));
    await expect(button(page, "Прибрати")).toHaveCount(0);
    await expect(button(page, "Лише торент")).toHaveCount(0);
  });
});

test.describe("прибрати скачане", () => {
  test("скачане → «Видалити з файлами» і «Лише торент»", async ({ page }) => {
    await openTitle(page, cardOf({ releases: [downloaded()] }));
    await expect(button(page, "Видалити з файлами")).toBeVisible();
    await expect(button(page, "Лише торент")).toBeVisible();
    await expect(button(page, "Прибрати")).toHaveCount(0);
  });

  test("«Видалити з файлами» → підтвердження називає наслідок, «Так» шле mode=files", async ({ page }) => {
    const sent = await open(page, cardOf({ releases: [downloaded({ hash: "bb22" })] }), "bb22");
    await button(page, "Видалити з файлами").click();
    await expect(question(page, "Видалити з файлами?").getByText(/разом з файлами/)).toBeVisible();
    expect(await sent()).toEqual([]);
    await answer(page, "Так").click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    expect(await sent()).toEqual([removed("bb22", "files")]);
  });

  test("«Лише торент» → попередження, що файли лишаться в Jellyfin; «Так» шле mode=torrent", async ({ page }) => {
    const sent = await open(page, cardOf({ releases: [downloaded({ hash: "bb22" })] }), "bb22");
    await button(page, "Лише торент").click();
    await expect(question(page, "Прибрати лише торент?").getByText(/Файли лишаться в Jellyfin/)).toBeVisible();
    expect(await sent()).toEqual([]);
    await answer(page, "Так").click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    expect(await sent()).toEqual([removed("bb22", "torrent")]);
  });

  test("стрім і скачування однієї роздачі → обидва набори кнопок", async ({ page }) => {
    await openTitle(page, cardOf({ releases: [downloaded({ streaming: true })] }));
    await expect(button(page, "Прибрати")).toBeVisible();
    await expect(button(page, "Видалити з файлами")).toBeVisible();
  });

  test("торент прибрано, файли лишились → картка каже про це", async ({ page }) => {
    await openTitle(page, cardOf({ available: true, releases: [full({ kept: true })] }));
    await expect(page.getByText(/Файли лишились у Jellyfin/)).toBeVisible();
    await expect(page.getByRole("img", { name: "Доступно", exact: true })).toBeVisible();
  });
});

test.describe("яка саме роздача", () => {
  const two = (): TitleCard =>
    cardOf({
      releases: [streaming({ id: "n", name: "Рік S02", hash: "n2" }), streaming({ id: "o", name: "Рік S01", hash: "o1" })],
    });
  const older = (page: Page) => releases(page).getByRole("button", { name: "Рік S01", exact: true });

  // Картка з двома роздачами, що живе: `change` підміняє відповідь наступного читання.
  async function openTwo(page: Page) {
    let card = two();
    await stopClock(page);
    const sent = await spyWrites(page);
    await mockSend(page, "POST", removal("o1"), QUEUED);
    await openTitle(page, card, () => card);
    const change = (next: TitleCard) => {
      card = next;
    };
    return { sent, change };
  }

  test("прибирається вибрана в перемикачі, а не перша", async ({ page }) => {
    const sent = await open(page, two(), "o1");
    await older(page).click();
    await button(page, "Прибрати").click();
    await answer(page, "Так").click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    expect(await sent()).toEqual([removed("o1", "stream")]);
  });

  test("список змінився до натискання → прибирається вибрана, не сусідня", async ({ page }) => {
    const { sent, change } = await openTwo(page);
    await older(page).click();
    // Поки людина дивилась, додали нову роздачу й вона стала першою: «Рік S01» зсунулась.
    change(cardOf({ releases: [streaming({ id: "z", name: "Рік S03", hash: "z3" }), ...two().releases] }));
    await nextPoll(page);
    await expect(releases(page).getByRole("button")).toHaveText(["Рік S03", "Рік S02", "Рік S01"]);
    await expect(older(page)).toHaveAttribute("aria-pressed", "true");
    await button(page, "Прибрати").click();
    await answer(page, "Так").click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    expect(await sent()).toEqual([removed("o1", "stream")]);
  });

  test("вибрану роздачу вже прибрали → ніщо не вибрано мовчки, а перша не прибирається", async ({ page }) => {
    const { sent, change } = await openTwo(page);
    await older(page).click();
    await button(page, "Прибрати").click();
    await expect(question(page, "Прибрати стрім?")).toBeVisible();
    // Питання відкрите, а роздачу прибрали десь ще (Telegram).
    change(cardOf({ releases: [streaming({ id: "n", name: "Рік S02", hash: "n2" })] }));
    await nextPoll(page);
    // Роздача лишилась одна — перемикач зник: нова відповідь уже на екрані.
    await expect(releases(page)).toHaveCount(0);
    await answer(page, "Так").click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    expect(await sent()).toEqual([removed("o1", "stream")]);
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
    await button(page, "Прибрати").click();
    await answer(page, "Так").click();
    await expect(page.getByText("Поки не на телевізорі", { exact: true })).toBeVisible();
    await expect(page.getByRole("heading", { level: 1, name: "Дюна" })).toBeVisible();
    await expect(page.getByRole("img", { name: "Доступно", exact: true })).toHaveCount(0);
  });

  test("Прибирання йде в черзі → картка каже «Прибираємо…»", async ({ page }) => {
    await open(page, cardOf({ releases: [streaming()] }));
    await button(page, "Прибрати").click();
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
    await button(page, "Прибрати").click();
    await answer(page, "Так").click();
    await expect(page.getByRole("alert")).toContainText("Роздачі вже нема");
    await expect(button(page, "Прибрати")).toHaveCount(0);
  });

  test("збій сервера → повідомлення, кнопка лишається для повтору", async ({ page }) => {
    await mockSend(page, "POST", removal("aa11"), { status: 500, json: { detail: "boom" } });
    await openTitle(page, cardOf({ releases: [streaming()] }));
    await button(page, "Прибрати").click();
    await answer(page, "Так").click();
    await expect(page.getByRole("alert")).toContainText("Не вдалося прибрати");
    await expect(button(page, "Прибрати")).toBeVisible();
  });
});
