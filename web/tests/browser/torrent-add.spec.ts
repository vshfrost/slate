import type { Locator, Page } from "@playwright/test";

import { mockAccount, openCabinet, openSettings } from "./support/account";
import { rendered, spyFetch } from "./support/page";
import { GB, openBoard } from "./support/search";
import { bodies, expect, mockGet, mockSend, test } from "./support/test";
import { addScreen, dropOnPage, FILE_PATH, mockTorrent, pickFile, readFile, torrentFile } from "./support/torrent";
import { item, mockWall } from "./support/wall";

// Екран «Додати роздачу»: де приймає файл, що каже про роздачу, що пропонує, куди веде після вибору.

const CHOICE = `${FILE_PATH}/choice`;
const REPLACE = "Замінити поточну версію на телевізорі? Нова роздача стане активною.";
const WHY = "швидкість роздачі 96 Мбіт/с, для перегляду потрібно 32 Мбіт/с";
const SIZES = [
  { width: 834, height: 1194 },
  { width: 1194, height: 834 },
  { width: 1440, height: 900 },
  { width: 2560, height: 1440 },
];

const uploads = async (calls: () => Promise<{ method: string; path: string }[]>) =>
  (await calls()).filter((call) => call.method === "POST" && call.path === "/torrent-files");
const button = (screen: Locator, name: string) => screen.getByRole("button", { name });

test.describe("файл приймає будь-яка сторінка, коли вікно не відкрите", () => {
  for (const path of ["/", "/wait", "/account"]) {
    test(`файл, скинутий на ${path}, відкриває екран /add з даними роздачі`, async ({ page }) => {
      await mockTorrent(page, {});
      await mockWall(page, []);
      await mockGet(page, "/board/waitlist", { json: { items: [] } });
      await mockAccount(page);
      await page.goto(path);
      await expect(page.getByRole("navigation", { name: "Меню" })).toBeVisible();
      await dropOnPage(page, torrentFile());
      await expect(page).toHaveURL(/\/add$/);
      await readFile(page);
    });
  }

  test("екран /add пам'ятає, що це «Додати роздачу» у меню", async ({ page }) => {
    await openBoard(page);
    await page.getByRole("navigation", { name: "Меню" }).getByRole("link", { name: "Додати роздачу" }).click();
    await expect(page.getByRole("navigation", { name: "Меню" }).locator('[aria-current="page"]')).toHaveAccessibleName("Додати роздачу");
  });

  test("відкрите вікно пошуку: скинутий файл ігнорується, нічого не надсилається", async ({ page }) => {
    await mockTorrent(page, {});
    const calls = await spyFetch(page);
    await openBoard(page);
    await page.getByRole("navigation", { name: "Меню" }).getByRole("button", { name: "Пошук" }).click();
    await expect(page.getByRole("dialog", { name: "Пошук" })).toBeVisible();
    await dropOnPage(page, torrentFile());
    await rendered(page);
    await expect(page).not.toHaveURL(/\/add$/);
    await expect(page.getByRole("dialog", { name: "Пошук" })).toBeVisible();
    expect(await uploads(calls)).toEqual([]);
  });
});

test.describe("незбережені налаштування", () => {
  const limit = (page: Page) => page.getByRole("textbox", { name: "Ліміт скачувань, ГБ" });
  const question = (page: Page) => page.getByRole("dialog", { name: "Незбережені зміни" });

  async function editing(page: Page) {
    await mockTorrent(page, {});
    const calls = await spyFetch(page);
    const { saved } = await openCabinet(page);
    await openSettings(page, "Завантаження");
    await limit(page).fill("123");
    return { calls, saved };
  }

  test("файл, скинутий на налаштування зі змінами, питає один раз; «Залишитися» нічого не губить", async ({ page }) => {
    const { calls } = await editing(page);
    await dropOnPage(page, torrentFile());
    await expect(question(page)).toBeVisible();
    await expect(page.getByRole("dialog")).toHaveCount(1);
    expect(await uploads(calls)).toEqual([]);
    await question(page).getByRole("button", { name: "Залишитися" }).click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await expect(page).toHaveURL(/\/account$/);
    await expect(limit(page)).toHaveValue("123");
    expect(await uploads(calls)).toEqual([]);
  });

  test("«Відкинути» відкриває екран /add і читає скинутий файл", async ({ page }) => {
    const { saved } = await editing(page);
    await dropOnPage(page, torrentFile());
    await question(page).getByRole("button", { name: "Відкинути" }).click();
    await expect(page).toHaveURL(/\/add$/);
    await readFile(page);
    expect(saved).toEqual([]);
  });

  test("«Зберегти» зберігає налаштування, далі відкриває екран /add і читає скинутий файл", async ({ page }) => {
    const { saved } = await editing(page);
    await dropOnPage(page, torrentFile());
    await question(page).getByRole("button", { name: "Зберегти" }).click();
    await expect(page).toHaveURL(/\/add$/);
    await readFile(page);
    expect(saved.map((body) => body.download_limit_gb)).toEqual([123]);
  });

  test("налаштування без змін: файл відкриває екран одразу, без питання", async ({ page }) => {
    await mockTorrent(page, {});
    await openCabinet(page);
    await openSettings(page);
    await dropOnPage(page, torrentFile());
    await expect(page).toHaveURL(/\/add$/);
    await readFile(page);
    await expect(page.getByRole("dialog")).toHaveCount(0);
  });
});

test.describe("тайтл не впізнано", () => {
  test("не впізнано — можна вибрати інший, і він ставиться на екран", async ({ page }) => {
    const other = { tmdb_id: 99, kind: "movie" as const, title: "Початок світу", year: 1999, poster: null };
    const change = await mockTorrent(page, { work: null, options: [], doubt: false });
    await mockGet(page, `${FILE_PATH}/works`, { json: [other] });
    await mockSend(page, "PUT", `${FILE_PATH}/work`, () => ({ json: change({ work: other, options: [other] }) }));
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    const screen = await (async () => {
      await expect(addScreen(page).getByText("Твір не впізнано")).toBeVisible();
      return addScreen(page);
    })();
    await button(screen, "Інший тайтл").click();
    await screen.getByRole("textbox", { name: "Назва твору" }).fill("Початок");
    await screen.getByRole("textbox", { name: "Назва твору" }).press("Enter");
    await button(screen, "Початок світу (1999)").click();
    await expect(screen.getByText("Початок світу (1999)", { exact: true })).toBeVisible();
    await expect(screen.getByText("Твір не впізнано")).toHaveCount(0);
  });
});

test.describe("роздача вже є", () => {
  test("є картка — «Відкрити картку» веде на тайтл, додавання нема", async ({ page }) => {
    await mockTorrent(page, { owned: "✅ вже на стрімі", card: "abc-1" });
    await mockGet(page, "/board/titles/abc-1", { status: 404, json: { code: "not_found" } });
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    const screen = await readFile(page);
    await expect(screen.getByText("Уже додано")).toBeVisible();
    await expect(button(screen, "Стрімити")).toHaveCount(0);
    await expect(button(screen, "Скачати")).toHaveCount(0);
    await expect(button(screen, "Виріши за мене")).toHaveCount(0);
    await screen.getByRole("link", { name: "Відкрити картку" }).click();
    await expect(page).toHaveURL(/\/title\/abc-1$/);
  });

  test("замір іще йде — «Уже додано» замість вибору способу", async ({ page }) => {
    await mockTorrent(page, { owned: "✅ вже на стрімі", card: "abc-1", stage: "connecting" });
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    const screen = addScreen(page);
    await expect(screen.getByText("Уже додано")).toBeVisible();
    await expect(button(screen, "Стрімити")).toHaveCount(0);
    await expect(button(screen, "Скачати")).toHaveCount(0);
    await expect(button(screen, "Виріши за мене")).toHaveCount(0);
  });

  test("картки не знайдено — «Уже додано» без посилання", async ({ page }) => {
    await mockTorrent(page, { owned: "✅ вже на стрімі", card: null });
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    const screen = await readFile(page);
    await expect(screen.getByText("Уже додано")).toBeVisible();
    await expect(screen.getByRole("link", { name: "Відкрити картку" })).toHaveCount(0);
    await expect(button(screen, "Стрімити")).toHaveCount(0);
  });
});

test.describe("швидкість, місце й порада", () => {
  test("швидкість не виміряно — «Немає даних», поради нема, спосіб вибирає людина", async ({ page }) => {
    await mockTorrent(page, { stage: "unmeasured" });
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    const screen = await readFile(page);
    await expect(screen.locator("dt:text-is('Швидкість') + dd")).toHaveText("Немає даних");
    await expect(screen.getByText(/Радимо/)).toHaveCount(0);
    await expect(screen.locator("[data-recommended]")).toHaveCount(0);
    await expect(button(screen, "Стрімити")).toBeEnabled();
    await expect(button(screen, "Скачати")).toBeEnabled();
  });

  test("виміряно — швидкість і потрібний бітрейт видно в цифрах", async ({ page }) => {
    await mockTorrent(page, { stage: "ready", advice: "🟢 стрім", measured_mbps: 96, bitrate_mbps: 32, why: WHY });
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    const screen = await readFile(page);
    await expect(screen.locator("dt:text-is('Швидкість') + dd")).toHaveText("96 Мбіт/с");
    await expect(screen.locator("dt:text-is('Для перегляду потрібно') + dd")).toHaveText("32 Мбіт/с");
  });

  test("нема місця — «Скачати» вимкнено, видно, скільки бракує", async ({ page }) => {
    await mockTorrent(page, { fits: false, size: 200 * GB, short: 50 * GB });
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    const screen = await readFile(page);
    await expect(button(screen, "Скачати")).toBeDisabled();
    await expect(button(screen, "Стрімити")).toBeEnabled();
    await expect(screen.getByText("Бракує 50 ГБ")).toBeVisible();
  });

  test("місця досить — про нестачу нічого не сказано", async ({ page }) => {
    await mockTorrent(page, { fits: true });
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    await expect(await readFile(page)).not.toContainText("Бракує");
  });
});

test.describe("«Виріши за мене»", () => {
  test("порада є — файл додано, на головній сказано спосіб і причину", async ({ page }) => {
    const change = await mockTorrent(page, { stage: "ready", advice: "🟢 стрім", measured_mbps: 96, bitrate_mbps: 32, why: WHY });
    const sent = await mockSend(page, "POST", CHOICE, () => ({ json: change({ stage: "chosen", choice: "stream", auto: true }) }));
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    const screen = await readFile(page);
    await mockWall(page, [item(1, { title: "Початок", year: 2010 })]);
    await button(screen, "Виріши за мене").click();
    await expect(page.getByRole("status").filter({ hasText: "Додано" })).toHaveText(`Додано: Початок (2010) — стрім. ${WHY}`);
    expect(bodies(sent)).toEqual([{ action: "auto" }]);
  });

  test("даних бракує — сервер нічого не додав: пояснення, вибір лишається людині", async ({ page }) => {
    const note = "Нічого не додано: мало даних для поради";
    await mockTorrent(page, { stage: "unmeasured", auto: true, note });
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    const screen = await readFile(page);
    await expect(screen.getByText(note)).toBeVisible();
    await expect(screen.getByText("Для автоматичного вибору бракує даних. Вибери спосіб сам.")).toBeVisible();
    await expect(button(screen, "Стрімити")).toBeEnabled();
    await expect(button(screen, "Скачати")).toBeEnabled();
    await expect(page).toHaveURL(/\/add$/);
  });
});

test.describe("заміна активної версії", () => {
  test("у твору є активна версія — перед додаванням попередження, нічого не шлеться, доки не підтверджено", async ({ page }) => {
    const change = await mockTorrent(page, { replaces: true });
    const sent = await mockSend(page, "POST", CHOICE, () => ({ json: change({ stage: "chosen", choice: "stream" }) }));
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    const screen = await readFile(page);
    await button(screen, "Стрімити").click();
    await expect(screen.getByRole("alert")).toHaveText(REPLACE);
    expect(bodies(sent)).toEqual([]);
    await button(screen, "Скасувати").click();
    await expect(screen.getByRole("alert")).toHaveCount(0);
    expect(bodies(sent)).toEqual([]);
    await button(screen, "Скачати").click();
    await button(screen, "Замінити").click();
    await expect(page).toHaveURL(/\/$/);
    expect(bodies(sent)).toEqual([{ action: "download" }]);
  });

  test("«Виріши за мене» спершу попереджає про заміну — auto не шлеться, доки не підтверджено", async ({ page }) => {
    const change = await mockTorrent(page, { replaces: true });
    const sent = await mockSend(page, "POST", CHOICE, () => ({ json: change({ stage: "chosen", choice: "stream", auto: true }) }));
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    const screen = await readFile(page);
    await button(screen, "Виріши за мене").click();
    await expect(screen.getByRole("alert")).toHaveText(REPLACE);
    expect(bodies(sent)).toEqual([]);
  });

  test("«Виріши за мене» → «Замінити» — надсилається саме auto", async ({ page }) => {
    const change = await mockTorrent(page, { replaces: true });
    const sent = await mockSend(page, "POST", CHOICE, () => ({ json: change({ stage: "chosen", choice: "stream", auto: true }) }));
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    const screen = await readFile(page);
    await button(screen, "Виріши за мене").click();
    await expect(screen.getByRole("alert")).toHaveText(REPLACE);
    await button(screen, "Замінити").click();
    await expect(page).toHaveURL(/\/$/);
    expect(bodies(sent)).toEqual([{ action: "auto" }]);
  });

  test("«Виріши за мене» → «Скасувати» — нічого не шлеться, кнопки вибору знову видно", async ({ page }) => {
    const change = await mockTorrent(page, { replaces: true });
    const sent = await mockSend(page, "POST", CHOICE, () => ({ json: change({ stage: "chosen", choice: "stream", auto: true }) }));
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    const screen = await readFile(page);
    await button(screen, "Виріши за мене").click();
    await expect(screen.getByRole("alert")).toHaveText(REPLACE);
    await button(screen, "Скасувати").click();
    await expect(screen.getByRole("alert")).toHaveCount(0);
    for (const name of ["Стрімити", "Скачати", "Виріши за мене"]) await expect(button(screen, name)).toBeVisible();
    expect(bodies(sent)).toEqual([]);
  });

  test("активної версії нема — додається одразу, без попередження", async ({ page }) => {
    const change = await mockTorrent(page, { replaces: false });
    const sent = await mockSend(page, "POST", CHOICE, () => ({ json: change({ stage: "chosen", choice: "stream" }) }));
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    const screen = await readFile(page);
    await button(screen, "Стрімити").click();
    await expect(page).toHaveURL(/\/$/);
    expect(bodies(sent)).toEqual([{ action: "stream" }]);
  });
});

test.describe("розміри без горизонтального прокручування", () => {
  const long = "Дуже.довга.назва.роздачі.без.пробілів.".repeat(8);
  for (const size of SIZES) {
    test(`${String(size.width)}×${String(size.height)}: вибір файлу й результат`, async ({ page }) => {
      await page.setViewportSize(size);
      await mockTorrent(page, {
        name: long,
        files: [{ path: `${long}/${long}.mkv`, size: 25 * GB }],
        stage: "ready",
        advice: "🟢 стрім",
        why: WHY,
        measured_mbps: 96,
        bitrate_mbps: 32,
        owned: null,
        replaces: true,
      });
      await openBoard(page);
      await page.goto("/add");
      const fits = () => page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth);
      await expect(addScreen(page).getByRole("button", { name: "Вибрати файл" })).toBeVisible();
      expect(await fits()).toBe(true);
      await pickFile(page);
      await expect(addScreen(page).getByRole("button", { name: "Стрімити" })).toBeVisible();
      await addScreen(page).getByText(/Файли роздачі/).click();
      expect(await fits()).toBe(true);
      await button(addScreen(page), "Стрімити").click();
      await expect(addScreen(page).getByRole("alert")).toBeVisible();
      expect(await fits()).toBe(true);
    });
  }
});

test.describe("клавіатура й назви", () => {
  test("«Вибрати файл» у фокусі з початку й відкриває вибір файлу з Enter", async ({ page }) => {
    await openBoard(page);
    // Слухач стоїть заздалегідь: Playwright вмикає перехоплення вікна вибору не миттєво, і з пізнім слухачем Enter іноді його випереджав.
    const chooser = page.waitForEvent("filechooser");
    await page.goto("/add");
    await expect(button(addScreen(page), "Вибрати файл")).toBeFocused();
    await page.keyboard.press("Enter");
    await chooser;
  });

  test("усі дії результату досяжні Tab і виконуються з клавіатури, фокус видно", async ({ page }) => {
    const change = await mockTorrent(page, { stage: "ready", advice: "🟢 стрім", measured_mbps: 96, bitrate_mbps: 32, why: WHY });
    const sent = await mockSend(page, "POST", CHOICE, () => ({ json: change({ stage: "chosen", choice: "stream" }) }));
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    const screen = await readFile(page);
    const reached: string[] = [];
    for (let step = 0; step < 14 && !reached.includes("Виріши за мене"); step += 1) {
      await page.keyboard.press("Tab");
      const focused = page.locator(":focus");
      if (!(await screen.locator(":focus").count())) continue;
      reached.push((await focused.getAttribute("aria-label")) ?? ((await focused.textContent()) ?? "").trim());
      const outline = await focused.evaluate((node) => {
        const style = getComputedStyle(node);
        return { style: style.outlineStyle, width: parseFloat(style.outlineWidth) };
      });
      expect(outline.style).not.toBe("none");
      expect(outline.width).toBeGreaterThanOrEqual(2);
    }
    expect(reached).toEqual(expect.arrayContaining(["Інший тайтл", "Стрімити", "Скачати", "Виріши за мене"]));
    await button(screen, "Стрімити").focus();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/\/$/);
    expect(bodies(sent)).toEqual([{ action: "stream" }]);
  });

  test("кнопки й посилання екрана мають назву; значки приховані від скрінрідера", async ({ page }) => {
    await mockTorrent(page, { owned: "✅ вже на стрімі", card: "abc-1" });
    await openBoard(page);
    await dropOnPage(page, torrentFile());
    const screen = await readFile(page);
    const controls = await screen.locator("button, a[href]").evaluateAll((nodes) =>
      nodes.map((node) => ({
        name: (node.getAttribute("aria-label") ?? node.textContent).trim(),
        icons: [...node.querySelectorAll("svg")].map((svg) => svg.getAttribute("aria-hidden")),
      })),
    );
    expect(controls.length).toBeGreaterThan(0);
    for (const control of controls) {
      expect(control.name).not.toBe("");
      expect(control.icons.every((hidden) => hidden === "true")).toBe(true);
    }
  });
});
