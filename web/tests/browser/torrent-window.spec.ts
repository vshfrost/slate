import type { Locator, Page } from "@playwright/test";

import { rendered, spyFetch, stopClock, type Fetched } from "./support/page";
import { openBoard } from "./support/search";
import { bodies, expect, mockGet, mockSend, test } from "./support/test";
import {
  dropOnPage,
  FILE_PATH,
  addScreen,
  filesTransfer,
  mockTorrent,
  pickFile,
  readFile,
  torrentFile,
  torrentView,
  tmdbPoster,
  work,
} from "./support/torrent";
import { item, mockWall } from "./support/wall";

const POLL_MS = 1500;
const CHOICE = `${FILE_PATH}/choice`;
const BUTTONS = ["Стрімити", "Скачати", "Виріши за мене"];

const zone = (page: Page) => page.getByRole("dialog", { name: "Додати роздачу" });
const edge = (page: Page) => page.getByTestId("edge");
const contour = (page: Page) => edge(page).locator("path").getAttribute("d");
const plus = (page: Page) => page.getByRole("navigation", { name: "Меню" }).getByRole("link", { name: "Додати роздачу" }).click();
const uploads = (calls: Fetched[]) => calls.filter((call) => call.method === "POST" && call.path === "/torrent-files");
const polls = (calls: Fetched[]) => calls.filter((call) => call.method === "GET" && call.path === FILE_PATH);

const dragOver = async (page: Page) => page.locator("body").dispatchEvent("dragenter", { dataTransfer: await filesTransfer(page, [torrentFile()]) });

test.describe("плюс і перетягування: окремий екран і контур", () => {
  test("плюс у меню відкриває екран /add з «Вибрати файл», без вікна", async ({ page }) => {
    await openBoard(page);
    await plus(page);
    await expect(page).toHaveURL(/\/add$/);
    await expect(addScreen(page).getByRole("heading", { name: "Додати роздачу" })).toBeVisible();
    await expect(addScreen(page).getByRole("button", { name: "Вибрати файл" })).toBeFocused();
    await expect(page.getByRole("dialog")).toHaveCount(0);
  });

  test("файл над сторінкою показує накладку й контур, а коли файл пішов — вони зникають", async ({ page }) => {
    await openBoard(page);
    await expect(edge(page)).toHaveCount(0);
    const dataTransfer = await filesTransfer(page, [torrentFile()]);
    await page.locator("body").dispatchEvent("dragenter", { dataTransfer });
    await expect(zone(page)).toBeVisible();
    await expect(edge(page)).toBeVisible();
    await page.locator("body").dispatchEvent("dragleave", { dataTransfer });
    await expect(zone(page)).toHaveCount(0);
    await expect(edge(page)).toHaveCount(0);
  });

  test("перетягування тексту, а не файлу, накладки не відкриває", async ({ page }) => {
    await openBoard(page);
    const text = await page.evaluateHandle(() => {
      const transfer = new DataTransfer();
      transfer.setData("text/plain", "Дюна");
      return transfer;
    });
    await page.locator("body").dispatchEvent("dragenter", { dataTransfer: text });
    await rendered(page);
    await expect(zone(page)).toHaveCount(0);
    await dragOver(page);
    await expect(zone(page)).toBeVisible();
  });

  test("контур рухається", async ({ page }) => {
    await stopClock(page);
    await openBoard(page);
    await dragOver(page);
    await expect(edge(page)).toBeVisible();
    const before = await contour(page);
    expect(before).toBeTruthy();
    await page.clock.runFor(1000);
    expect(await contour(page)).not.toBe(before);
  });

  test("зі зменшенням руху контур нерухомий", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await stopClock(page);
    await openBoard(page);
    await dragOver(page);
    await expect(edge(page)).toBeVisible();
    const before = await contour(page);
    expect(before).toBeTruthy();
    await page.clock.runFor(1000);
    expect(await contour(page)).toBe(before);
  });

  test("Escape під час перетягування прибирає накладку, нічого не надсилаючи", async ({ page }) => {
    const calls = await spyFetch(page);
    await openBoard(page);
    await dragOver(page);
    await expect(zone(page)).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(zone(page)).toHaveCount(0);
    expect((await calls()).filter((call) => call.path.startsWith("/torrent-files"))).toEqual([]);
  });

  test("Escape, натиснутий тієї ж миті, як з'явилась накладка, не губиться", async ({ page }) => {
    await openBoard(page);
    // Спостерігач спрацьовує одразу після зміни DOM — раніше, ніж устигає відкладений ефект React.
    await page.evaluate(() => {
      new MutationObserver((_, observer) => {
        if (document.querySelector(".dropzone") === null) return;
        observer.disconnect();
        document.body.dataset.escaped = "true";
        document.body.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
      }).observe(document.body, { childList: true, subtree: true });
    });
    await dragOver(page);
    await expect(page.locator("body")).toHaveAttribute("data-escaped", "true");
    await expect(zone(page)).toHaveCount(0);
  });
});

test.describe("файл на екрані: назва, розмір, файли, твір", () => {
  test("файл, скинутий будь-де на сторінці, іде на сервер і відкриває вікно з даними", async ({ page }) => {
    await mockTorrent(page, {});
    const calls = await spyFetch(page);
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    const dialog = await readFile(page);
    expect(uploads(await calls()).map((call) => call.file)).toEqual([torrentFile()]);
    await expect(dialog.getByText("Inception.2010.2160p.UHD.BluRay", { exact: true })).toBeVisible();
    await expect(dialog.getByText(/26 ГБ/)).toBeVisible();
    await expect(dialog.getByText("Файли роздачі · 2")).toBeVisible();
    await expect(dialog.getByText("Inception.2010.mkv")).toBeAttached();
    await expect(dialog.getByText("Inception.2010.uk.srt")).toBeAttached();
    await expect(dialog.getByText("Початок (2010)", { exact: true })).toBeVisible();
    await expect(zone(page)).toHaveCount(0);
    await expect(page).toHaveURL(/\/add$/);
  });

  test("файл, вибраний кнопкою «Вибрати файл», відкриває той самий екран", async ({ page }) => {
    await mockTorrent(page, {});
    const calls = await spyFetch(page);
    await openBoard(page);
    await plus(page);
    const chooser = page.waitForEvent("filechooser");
    await page.getByRole("button", { name: "Вибрати файл" }).click();
    await chooser;
    await pickFile(page, torrentFile("Інший.torrent"));
    const dialog = await readFile(page);
    expect(uploads(await calls()).map((call) => call.file)).toEqual([torrentFile("Інший.torrent")]);
    await expect(dialog.getByText("Початок (2010)", { exact: true })).toBeVisible();
  });

  test("кілька файлів — береться перший, про решту сказано", async ({ page }) => {
    await mockTorrent(page, {});
    const calls = await spyFetch(page);
    await openBoard(page);
    await dropOnPage(page, torrentFile("Перший.torrent"), torrentFile("Другий.torrent"), torrentFile("Третій.torrent"));
    const dialog = await readFile(page);
    await expect(dialog.getByText("Взято лише перший файл, ще 2 пропущено")).toBeVisible();
    expect(uploads(await calls()).map((call) => call.file)).toEqual([torrentFile("Перший.torrent")]);
  });

  test("один файл — про решту нічого не сказано", async ({ page }) => {
    await mockTorrent(page, {});
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    const dialog = await readFile(page);
    await expect(dialog.getByText(/пропущено/)).toHaveCount(0);
  });

  test("твір не впізнано — так і сказано", async ({ page }) => {
    await mockTorrent(page, { work: null, options: [], doubt: false });
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    await expect(page.getByText("Твір не впізнано")).toBeVisible();
  });

  test("каталог не певен — сказано, що твір під сумнівом", async ({ page }) => {
    await mockTorrent(page, { doubt: true, work: null, options: [work(), work({ tmdb_id: 1, title: "Початок. Нова ера", year: 2024 })] });
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    await expect(page.getByText("Не певні, що це за твір")).toBeVisible();
  });
});

test.describe("вибір: «Стрімити», «Скачати», «Виріши за мене»", () => {
  test("усі три активні одразу, ще до заміру", async ({ page }) => {
    await mockTorrent(page, { stage: "connecting" });
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    const dialog = await readFile(page);
    for (const name of BUTTONS) {
      await expect(dialog.getByRole("button", { name })).toBeEnabled();
    }
  });

  test("«Стрімити» шле stream і веде на головну з доданим тайтлом", async ({ page }) => {
    const change = await mockTorrent(page, {});
    const sent = await mockSend(page, "POST", CHOICE, () => ({ json: change({ stage: "chosen", choice: "stream" }) }));
    const calls = await spyFetch(page);
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    const dialog = await readFile(page);
    await mockWall(page, [item(1, { title: "Початок", year: 2010 })]);
    await dialog.getByRole("button", { name: "Стрімити" }).click();
    await expect(page).toHaveURL(/\/$/);
    await expect(page.getByRole("list", { name: "Тайтли" }).getByRole("link")).toHaveCount(1);
    await expect(page.getByRole("status").filter({ hasText: "Додано" })).toHaveText("Додано: Початок (2010) — стрім");
    expect(bodies(sent)).toEqual([{ action: "stream" }]);
    expect((await calls()).filter((call) => call.path === CHOICE)).toMatchObject([{ method: "POST", search: "" }]);
  });

  test("«Скачати» шле download і теж веде на головну", async ({ page }) => {
    const change = await mockTorrent(page, {});
    const sent = await mockSend(page, "POST", CHOICE, () => ({ json: change({ stage: "chosen", choice: "download" }) }));
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    const dialog = await readFile(page);
    await mockWall(page, [item(1, { title: "Початок", year: 2010 })]);
    await dialog.getByRole("button", { name: "Скачати" }).click();
    await expect(page.getByRole("status").filter({ hasText: "Додано" })).toHaveText("Додано: Початок (2010) — скачування");
    expect(bodies(sent)).toEqual([{ action: "download" }]);
  });

  test("«Виріши за мене» шле auto, кнопка стає «Додамо після заміру», екран лишається", async ({ page }) => {
    const change = await mockTorrent(page, {});
    const sent = await mockSend(page, "POST", CHOICE, () => ({ json: change({ auto: true }) }));
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    const dialog = await readFile(page);
    await dialog.getByRole("button", { name: "Виріши за мене" }).click();
    await expect(page.getByRole("button", { name: "Додамо після заміру" })).toBeDisabled();
    expect(bodies(sent)).toEqual([{ action: "auto" }]);
    await expect(dialog).toBeVisible();
  });

  test("вихід з екрана без вибору — нічого не додано", async ({ page }) => {
    await mockTorrent(page, {});
    const calls = await spyFetch(page);
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    const dialog = await readFile(page);
    await page.getByRole("navigation", { name: "Меню" }).getByRole("link", { name: "Головна" }).click();
    await expect(dialog).toHaveCount(0);
    expect((await calls()).filter((call) => call.method !== "GET" && call.path !== "/torrent-files")).toEqual([]);
  });

  test("після виходу з екрана стан більше не опитується", async ({ page }) => {
    await mockTorrent(page, { stage: "connecting" });
    await stopClock(page);
    const calls = await spyFetch(page);
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    const dialog = await readFile(page);
    await rendered(page);
    await page.clock.runFor(POLL_MS);
    expect(polls(await calls())).toHaveLength(1);
    await page.getByRole("navigation", { name: "Меню" }).getByRole("link", { name: "Головна" }).click();
    await expect(dialog).toHaveCount(0);
    await page.clock.runFor(10_000);
    expect(polls(await calls())).toHaveLength(1);
  });
});

test.describe("замір: три етапи", () => {
  test("підключення, швидкість і читання відео — три етапи, поточний позначено", async ({ page }) => {
    await mockTorrent(page, { stage: "connecting" }, { stage: "measuring" }, { stage: "reading" });
    await stopClock(page);
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    const dialog = await readFile(page);
    const step = (label: string) => dialog.getByText(label, { exact: true });
    for (const label of ["Підключаємося до роздачі…", "Міряємо швидкість…", "Читаємо відео…"]) {
      await expect(step(label)).toBeAttached();
    }
    await expect(dialog.getByText("Етап 1 з 3")).toBeVisible();
    await expect(step("Підключаємося до роздачі…")).toHaveAttribute("aria-current", "step");
    await rendered(page);
    await page.clock.runFor(POLL_MS);
    await expect(dialog.getByText("Етап 2 з 3")).toBeVisible();
    await expect(step("Міряємо швидкість…")).toHaveAttribute("aria-current", "step");
    await rendered(page);
    await page.clock.runFor(POLL_MS);
    await expect(dialog.getByText("Етап 3 з 3")).toBeVisible();
    await expect(step("Читаємо відео…")).toHaveAttribute("aria-current", "step");
  });

  test("замір скінчився — опитування припиняється", async ({ page }) => {
    const done = torrentView({
      stage: "ready",
      advice: "🟢 стрім",
      measured_mbps: 96,
      bitrate_mbps: 32,
      why: "швидкість роздачі 96 Мбіт/с, для перегляду потрібно 32 Мбіт/с",
    });
    await mockTorrent(page, { stage: "measuring" }, done);
    await stopClock(page);
    const calls = await spyFetch(page);
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    await readFile(page);
    await rendered(page);
    await page.clock.runFor(POLL_MS);
    await expect(page.getByText("Радимо стрімити")).toBeVisible();
    await rendered(page);
    expect(polls(await calls())).toHaveLength(1);
    await page.clock.runFor(10_000);
    expect(polls(await calls())).toHaveLength(1);
  });
});

test.describe("«Інший тайтл»: пошук за назвою і вибір", () => {
  const other = work({ tmdb_id: 99, title: "Початок світу", year: 1999 });
  const WORKS = `${FILE_PATH}/works`;
  const WORK = `${FILE_PATH}/work`;

  async function openSearchByTitle(page: Page) {
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    const dialog = await readFile(page);
    await dialog.getByRole("button", { name: "Інший тайтл" }).click();
    return { dialog, field: dialog.getByRole("textbox", { name: "Назва твору" }) };
  }

  test("пошук за назвою показує твори, вибір ставить твір у вікно", async ({ page }) => {
    const change = await mockTorrent(page, {});
    const queries: (string | null)[] = [];
    await mockGet(page, WORKS, (url) => {
      queries.push(url.searchParams.get("query"));
      return { json: [other] };
    });
    const sent = await mockSend(page, "PUT", WORK, () => ({ json: change({ work: other, options: [other] }) }));
    const { dialog, field } = await openSearchByTitle(page);
    await field.fill("Початок світу");
    await dialog.getByRole("button", { name: "Знайти" }).click();
    await dialog.getByRole("button", { name: "Початок світу (1999)" }).click();
    await expect(field).toHaveCount(0);
    await expect(dialog.getByText("Початок світу (1999)", { exact: true })).toBeVisible();
    expect(queries).toEqual(["Початок світу"]);
    expect(bodies(sent)).toEqual([{ tmdb_id: 99, kind: "movie" }]);
  });

  test("Enter у полі теж шукає", async ({ page }) => {
    await mockTorrent(page, {});
    const queries: (string | null)[] = [];
    await mockGet(page, WORKS, (url) => {
      queries.push(url.searchParams.get("query"));
      return { json: [other] };
    });
    const { dialog, field } = await openSearchByTitle(page);
    await field.fill("Початок");
    await field.press("Enter");
    await expect(dialog.getByRole("button", { name: "Початок світу (1999)" })).toBeVisible();
    expect(queries).toEqual(["Початок"]);
  });

  test("вибір твору не додає роздачу", async ({ page }) => {
    const change = await mockTorrent(page, {});
    await mockGet(page, WORKS, { json: [other] });
    await mockSend(page, "PUT", WORK, () => ({ json: change({ work: other }) }));
    const calls = await spyFetch(page);
    const { dialog, field } = await openSearchByTitle(page);
    await field.fill("Початок");
    await field.press("Enter");
    await dialog.getByRole("button", { name: "Початок світу (1999)" }).click();
    await expect(field).toHaveCount(0);
    expect((await calls()).filter((call) => call.path === CHOICE)).toEqual([]);
  });
});

test.describe("постер твору у вікні", () => {
  const dune = work({ tmdb_id: 438631, title: "Дюна", year: 2021, poster: tmdbPoster("dune") });
  const other = work({ tmdb_id: 99, title: "Початок світу", year: 1999, poster: tmdbPoster("world") });
  const WORKS = `${FILE_PATH}/works`;
  const WORK = `${FILE_PATH}/work`;
  const poster = (dialog: Locator) => dialog.getByTestId("work-poster");

  async function opened(page: Page) {
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    return readFile(page);
  }

  test("твір визначено — у вікні постер, назва й рік", async ({ page }) => {
    await mockTorrent(page, { work: dune, options: [dune] });
    const dialog = await opened(page);
    await expect(poster(dialog)).toHaveAttribute("src", tmdbPoster("dune"));
    await expect(dialog.getByText("Дюна (2021)", { exact: true })).toBeVisible();
  });

  test("на вибір кілька творів — постер біля кожного", async ({ page }) => {
    await mockTorrent(page, { doubt: true, work: null, options: [dune, other] });
    const dialog = await opened(page);
    await dialog.getByRole("button", { name: "Інший тайтл" }).click();
    await expect(dialog.getByRole("button", { name: "Дюна (2021)" }).locator("img")).toHaveAttribute("src", tmdbPoster("dune"));
    await expect(dialog.getByRole("button", { name: "Початок світу (1999)" }).locator("img")).toHaveAttribute("src", tmdbPoster("world"));
  });

  test("вибрано інший твір — постер змінюється", async ({ page }) => {
    const change = await mockTorrent(page, { work: dune, options: [dune, other] });
    await mockGet(page, WORKS, { json: [other] });
    await mockSend(page, "PUT", WORK, () => ({ json: change({ work: other, options: [other] }) }));
    const dialog = await opened(page);
    await expect(poster(dialog)).toHaveAttribute("src", tmdbPoster("dune"));
    await dialog.getByRole("button", { name: "Інший тайтл" }).click();
    await dialog.getByRole("button", { name: "Початок світу (1999)" }).click();
    await expect(poster(dialog)).toHaveAttribute("src", tmdbPoster("world"));
  });

  test("постера нема — «Без постера», як на стіні", async ({ page }) => {
    const bare = work({ poster: null });
    const bareOther = work({ tmdb_id: 99, title: "Початок світу", year: 1999, poster: null });
    await mockTorrent(page, { work: bare, options: [bare, bareOther] });
    const dialog = await opened(page);
    await expect(poster(dialog)).toHaveAccessibleName("Без постера");
    await dialog.getByRole("button", { name: "Інший тайтл" }).click();
    await expect(dialog.getByRole("button", { name: "Початок світу (1999)" }).getByRole("img", { name: "Без постера" })).toBeVisible();
  });
});
