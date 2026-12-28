import type { Page } from "@playwright/test";

import type { Play, Release, TitleCard } from "../../src/title/types";
import { mockServicePage } from "./support/account";
import { recordFetches, rendered, stopClock } from "./support/page";
import { expect, test, type Reply } from "./support/test";
import { cardOf, full, JELLYFIN, nextPoll, openTitle, ready, type PlayReply } from "./support/title";

// Сторінка Jellyfin у новій вкладці — заглушка: до справжньої адреси нічого не йде.
const JELLYFIN_SITE = "http://192.168.1.20:8096/";

const answer = (play: Play): PlayReply => () => ({ json: play });
const yes = ready({ transcode: "yes", reasons: ["браузер не вміє відео цього кодека", "браузер не вміє звук цього кодека"] });

// Картка з підміненим «Відтворити». Повертає id роздач, про які борда питала, по порядку.
async function open(page: Page, card: TitleCard, reply: PlayReply = answer(ready())): Promise<string[]> {
  const asked: string[] = [];
  await openTitle(page, card, undefined, (release) => {
    asked.push(release);
    return reply(release);
  });
  return asked;
}

const playLink = (page: Page) => page.getByRole("link", { name: "Відтворити", exact: true });
const playButton = (page: Page) => page.getByRole("button", { name: "Відтворити", exact: true });
const versions = (page: Page) => page.getByRole("group", { name: "Роздача", exact: true });
const text = (page: Page, value: string) => page.getByText(value, { exact: true });
// Роздача, що качається чи вже докачана.
const loading = (percent: number, patch: Partial<Release> = {}): Release => full({ download: { percent, speed: 0, eta: null, remux: null, problem: null }, ...patch });

// Тест 1: посилання.
test.describe("картка: «TMDB»", () => {
  test("веде на сторінку твору в TMDB у новій вкладці", async ({ page }) => {
    await open(page, cardOf({ info_url: "https://www.themoviedb.org/movie/438631?language=uk-UA" }));
    const link = page.getByRole("link", { name: "TMDB", exact: true });
    await expect(link).toHaveAttribute("href", "https://www.themoviedb.org/movie/438631?language=uk-UA");
    await expect(link).toHaveAttribute("target", "_blank");
    await expect(link).toHaveAttribute("rel", /noopener/);
  });

  test("id твору нема → посилання на пошук TMDB за назвою, теж у новій вкладці", async ({ page }) => {
    const search = "https://www.themoviedb.org/search?query=%D0%94%D1%8E%D0%BD%D0%B0&language=uk-UA";
    await open(page, cardOf({ info_url: search }));
    const link = page.getByRole("link", { name: "TMDB", exact: true });
    await expect(link).toHaveAttribute("href", search);
    await expect(link).toHaveAttribute("target", "_blank");
  });
});

test.describe("картка: «Відтворити»", () => {
  test("тайтл у Jellyfin → посилання на нього в новій вкладці", async ({ page }) => {
    await open(page, cardOf());
    await expect(playLink(page)).toHaveAttribute("href", JELLYFIN);
    await expect(playLink(page)).toHaveAttribute("target", "_blank");
    await expect(playLink(page)).toHaveAttribute("rel", /noopener/);
  });

  test("питає Jellyfin про активну версію, а вибору версії біля кнопки нема", async ({ page }) => {
    const replaced = full({ id: "o", name: "Рік S01", hash: "o1", replaced: true });
    const asked = await open(page, cardOf({ releases: [replaced, full({ id: "n", name: "Рік S02", hash: "n2" })] }));
    await expect(playLink(page)).toBeVisible();
    await expect(versions(page)).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Рік S01", exact: true })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Рік S02", exact: true })).toHaveCount(0);
    expect(asked).toEqual(["n"]);
  });

  test("«Відтворити» відкриває саме активну версію", async ({ page }) => {
    const replaced = full({ id: "o", name: "Рік S01", hash: "o1", replaced: true });
    await open(page, cardOf({ releases: [replaced, full({ id: "n", name: "Рік S02", hash: "n2" })] }), (release) => ({
      json: ready({ url: `http://192.168.1.20:8096/web/#/details?id=${release}` }),
    }));
    await expect(playLink(page)).toHaveAttribute("href", "http://192.168.1.20:8096/web/#/details?id=n");
  });

  test("кнопки «Трейлер» нема", async ({ page }) => {
    await open(page, cardOf());
    await expect(playLink(page)).toBeVisible();
    await expect(page.getByRole("link", { name: /Трейлер/ })).toHaveCount(0);
    await expect(page.getByRole("button", { name: /Трейлер/ })).toHaveCount(0);
  });

  test("історичний тайтл без роздачі → «Знайти роздачу» замість «Відтворити»", async ({ page }) => {
    const fetches = await recordFetches(page);
    const asked = await open(page, cardOf({ origin: "watched", available: false, watched: true, releases: [], history: [] }));
    await rendered(page);
    await expect(page.getByRole("button", { name: "Знайти роздачу", exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Інша роздача", exact: true })).toHaveCount(0);
    await expect(playButton(page)).toHaveCount(0);
    await expect(playLink(page)).toHaveCount(0);
    await expect(text(page, "Уже немає на телевізорі")).toHaveCount(0);
    expect(await fetches("GET", "/board/titles/t1/play")).toBe(0);
    expect(asked).toEqual([]);
  });

  test("тайтла вже нема на телевізорі → кнопка неактивна з поясненням, Jellyfin не питають", async ({ page }) => {
    const fetches = await recordFetches(page);
    const asked = await open(page, cardOf({ available: false }));
    await rendered(page);
    await expect(playButton(page)).toBeDisabled();
    await expect(text(page, "Уже немає на телевізорі")).toBeVisible();
    await expect(playLink(page)).toHaveCount(0);
    expect(await fetches("GET", "/board/titles/t1/play")).toBe(0);
    expect(asked).toEqual([]);
  });

  test("тайтл прибрали з телевізора, поки картка відкрита → кнопка стає неактивною з поясненням", async ({ page }) => {
    await stopClock(page);
    let card = cardOf();
    await openTitle(page, card, () => card);
    await expect(playLink(page)).toHaveAttribute("href", JELLYFIN);
    card = cardOf({ available: false });
    await nextPoll(page);
    await expect(playButton(page)).toBeDisabled();
    await expect(text(page, "Уже немає на телевізорі")).toBeVisible();
    await expect(playLink(page)).toHaveCount(0);
  });

  test("тайтл ще качається, готової роздачі нема → «Jellyfin ще не бачить файл», про відтворення не питають", async ({ page }) => {
    const fetches = await recordFetches(page);
    const asked = await open(page, cardOf({ available: false, downloading: 40, releases: [loading(40)] }));
    await rendered(page);
    await expect(playButton(page)).toBeDisabled();
    await expect(text(page, "Jellyfin ще не бачить файл")).toBeVisible();
    await expect(text(page, "Уже немає на телевізорі")).toHaveCount(0);
    await expect(playLink(page)).toHaveCount(0);
    expect(await fetches("GET", "/board/titles/t1/play")).toBe(0);
    expect(asked).toEqual([]);
  });

  test("скачування завершилось при відкритій картці → «Відтворити» стає активною без перезавантаження", async ({ page }) => {
    await stopClock(page);
    let card = cardOf({ available: false, downloading: 40, releases: [loading(40)] });
    await openTitle(page, card, () => card);
    await expect(playButton(page)).toBeDisabled();
    await expect(text(page, "Jellyfin ще не бачить файл")).toBeVisible();
    card = cardOf({ available: true, downloading: null, releases: [loading(100)] });
    await nextPoll(page);
    await expect(playLink(page)).toHaveAttribute("href", JELLYFIN);
  });

  test("вибрана роздача докачалась, а тайтл уже був на телевізорі → Jellyfin питають знову", async ({ page }) => {
    await stopClock(page);
    const streaming = full({ id: "o", name: "Рік S01", hash: "o1", streaming: true });
    const series = (percent: number, downloading: number | null) =>
      cardOf({ available: true, downloading, releases: [loading(percent, { id: "n", name: "Рік S02", hash: "n2" }), streaming] });
    let card = series(40, 40);
    let play: Play = { state: "not_seen", url: null, transcode: "unknown", reasons: [] };
    const asked: string[] = [];
    await openTitle(page, card, () => card, (release) => {
      asked.push(release);
      return { json: play };
    });
    await expect(text(page, "Jellyfin ще не бачить файл")).toBeVisible();
    card = series(100, null);
    play = ready();
    await nextPoll(page);
    await expect(playLink(page)).toHaveAttribute("href", JELLYFIN);
    expect(asked).toEqual(["n", "n"]);
  });

  test("тайтл на телевізорі, а інша роздача качається → «Відтворити» активна", async ({ page }) => {
    const releases = [full({ id: "o", name: "Рік S01", hash: "o1", streaming: true }), loading(40, { id: "n", name: "Рік S02", hash: "n2" })];
    const asked = await open(page, cardOf({ available: true, downloading: 40, releases }));
    await expect(playLink(page)).toHaveAttribute("href", JELLYFIN);
    expect(asked).toEqual(["o"]);
  });

  test("тайтл лише знайдено з листа очікування → кнопки «Відтворити» нема, «TMDB» є", async ({ page }) => {
    const fetches = await recordFetches(page);
    const found = { id: "w1", rows: [{ n: 1, quality: "2160p WEB-DL", ua: true, size: 40_000_000_000, seeders: 12 }] };
    await open(page, cardOf({ origin: "found", found, available: false, releases: [], history: [] }));
    await rendered(page);
    await expect(page.getByRole("link", { name: "TMDB", exact: true })).toBeVisible();
    await expect(playButton(page)).toHaveCount(0);
    await expect(playLink(page)).toHaveCount(0);
    await expect(text(page, "Уже немає на телевізорі")).toHaveCount(0);
    expect(await fetches("GET", "/board/titles/t1/play")).toBe(0);
  });

  test("Jellyfin ще не бачить тайтл → кнопка неактивна з поясненням", async ({ page }) => {
    await open(page, cardOf(), answer({ state: "not_seen", url: null, transcode: "unknown", reasons: [] }));
    await expect(text(page, "Jellyfin ще не бачить файл")).toBeVisible();
    await expect(playButton(page)).toBeDisabled();
  });

  test("Jellyfin не відповідає → кнопка неактивна з поясненням", async ({ page }) => {
    await open(page, cardOf(), answer({ state: "jellyfin_down", url: null, transcode: "unknown", reasons: [] }));
    await expect(text(page, "Jellyfin не відповідає")).toBeVisible();
    await expect(playButton(page)).toBeDisabled();
  });

  test("slate не відповів про відтворення → кнопка неактивна з поясненням", async ({ page }) => {
    await open(page, cardOf(), () => ({ status: 500, json: {} }));
    await expect(text(page, "Не вдалося перевірити Jellyfin")).toBeVisible();
    await expect(playButton(page)).toBeDisabled();
  });

  test("поки відповіді нема, кнопка неактивна", async ({ page }) => {
    const asked = await open(page, cardOf(), () => new Promise<Reply>(() => undefined));
    await expect.poll(() => asked).toEqual(["h1"]);
    await expect(playButton(page)).toBeDisabled();
    await expect(playLink(page)).toHaveCount(0);
  });
});

// Тест 2: попап про перекодування.
test.describe("картка: попап про перекодування", () => {
  test("перекодування не потрібне → без попапа", async ({ page, context }) => {
    await mockServicePage(context, JELLYFIN_SITE);
    await open(page, cardOf());
    const tab = context.waitForEvent("page");
    await playLink(page).click();
    await expect(await tab).toHaveURL(JELLYFIN);
    await expect(page.getByRole("dialog")).toHaveCount(0);
  });

  test("перекодування потрібне → попап з причинами замість переходу", async ({ page, context }) => {
    await open(page, cardOf(), answer(yes));
    await playLink(page).click();
    const dialog = page.getByRole("dialog", { name: "Потрібне перекодування" });
    await expect(dialog.getByText("браузер не вміє відео цього кодека", { exact: true })).toBeVisible();
    await expect(dialog.getByText("браузер не вміє звук цього кодека", { exact: true })).toBeVisible();
    expect(context.pages()).toHaveLength(1);
  });

  test("«Усе одно відкрити» → тайтл у Jellyfin у новій вкладці", async ({ page, context }) => {
    await mockServicePage(context, JELLYFIN_SITE);
    await open(page, cardOf(), answer(yes));
    await playLink(page).click();
    const link = page.getByRole("dialog").getByRole("link", { name: "Усе одно відкрити", exact: true });
    await expect(link).toHaveAttribute("href", JELLYFIN);
    await expect(link).toHaveAttribute("target", "_blank");
    await expect(link).toHaveAttribute("rel", /noopener/);
    const tab = context.waitForEvent("page");
    await link.click();
    await expect(await tab).toHaveURL(JELLYFIN);
  });

  test("«Скасувати» закриває попап", async ({ page }) => {
    await open(page, cardOf(), answer(yes));
    await playLink(page).click();
    await page.getByRole("dialog").getByRole("button", { name: "Скасувати", exact: true }).click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
  });

  test("невідомо, чи потрібне перекодування → попап каже, що перевірити не вдалося", async ({ page }) => {
    await open(page, cardOf(), answer(ready({ transcode: "unknown" })));
    await playLink(page).click();
    const dialog = page.getByRole("dialog", { name: "Не вдалося перевірити формат" });
    await expect(dialog.getByText(/Невідомо, чи відтворить браузер цей файл без перекодування/)).toBeVisible();
    await expect(dialog.getByRole("link", { name: "Усе одно відкрити", exact: true })).toHaveAttribute("href", JELLYFIN);
    await expect(dialog.getByRole("button", { name: "Скасувати", exact: true })).toBeVisible();
  });
});
