import type { Locator, Page } from "@playwright/test";

import type { TorrentView } from "../../src/torrent/types";
import { rendered, spyFetch, stopClock } from "./support/page";
import { GB, openBoard } from "./support/search";
import { expect, mockGet, mockSend, test } from "./support/test";
import { dropOnPage, FILE_PATH, mockTorrent, torrentFile, torrentWindow, work } from "./support/torrent";

const CHOICE = `${FILE_PATH}/choice`;
const BUTTONS = ["Стрімити", "Скачати", "Виріши за мене"];
const WHY = "швидкість роздачі 96 Мбіт/с, для перегляду потрібно 32 Мбіт/с";

const ready = (patch: Partial<TorrentView>): Partial<TorrentView> => ({
  stage: "ready",
  measured_mbps: 96,
  bitrate_mbps: 32,
  why: WHY,
  ...patch,
});

const button = (dialog: Locator, name: string) => dialog.getByRole("button", { name });
const recommendedButtons = (dialog: Locator) => dialog.locator("[data-recommended]");

async function drop(page: Page, file = torrentFile()): Promise<void> {
  await openBoard(page);
  await dropOnPage(page, file);
}

async function dropReady(page: Page, state: Partial<TorrentView>): Promise<Locator> {
  await mockTorrent(page, state);
  await drop(page);
  return torrentWindow(page);
}

test.describe("порада після заміру", () => {
  test("порада «стрім» — підсвічено «Стрімити», поруч причина з числами", async ({ page }) => {
    const dialog = await dropReady(page, ready({ advice: "🟢 стрім" }));
    await expect(dialog.getByText("Радимо стрімити")).toBeVisible();
    await expect(dialog.getByText(WHY)).toBeVisible();
    await expect(button(dialog, "Стрімити")).toHaveAttribute("data-recommended", "true");
    await expect(button(dialog, "Скачати")).not.toHaveAttribute("data-recommended");
  });

  test("порада «скачати» — підсвічено «Скачати»", async ({ page }) => {
    const why = "швидкість роздачі 20 Мбіт/с, для перегляду потрібно 80 Мбіт/с";
    const dialog = await dropReady(page, ready({ advice: "🟢 скачати", why }));
    await expect(dialog.getByText("Радимо скачати")).toBeVisible();
    await expect(dialog.getByText(why)).toBeVisible();
    await expect(button(dialog, "Скачати")).toHaveAttribute("data-recommended", "true");
    await expect(button(dialog, "Стрімити")).not.toHaveAttribute("data-recommended");
  });

  test("порада «не брати» — нічого не підсвічено, але вибір лишається", async ({ page }) => {
    const why = "швидкість роздачі 1 Мбіт/с, для перегляду потрібно 32 Мбіт/с";
    const dialog = await dropReady(page, ready({ advice: "🔴 не брати (мало сідерів)", why }));
    await expect(dialog.getByText("🔴 не брати (мало сідерів)", { exact: true })).toBeVisible();
    await expect(recommendedButtons(dialog)).toHaveCount(0);
    for (const name of BUTTONS) {
      await expect(button(dialog, name)).toBeEnabled();
    }
  });

  test("порада «мало даних» — нічого не підсвічено", async ({ page }) => {
    const dialog = await dropReady(page, ready({ advice: "🔵 мало даних", why: null }));
    await expect(dialog.getByText("🔵 мало даних", { exact: true })).toBeVisible();
    await expect(recommendedButtons(dialog)).toHaveCount(0);
  });

  test("порада «скачати (мало даних)» — нічого не підсвічено: сервер її не виконує", async ({ page }) => {
    const dialog = await dropReady(page, ready({ advice: "🔵 скачати (мало даних)", why: null }));
    await expect(dialog.getByText("🔵 скачати (мало даних)", { exact: true })).toBeVisible();
    await expect(recommendedButtons(dialog)).toHaveCount(0);
  });

  test("виміряти не вдалось — так і сказано, поради нема, вибір лишається", async ({ page }) => {
    const dialog = await dropReady(page, { stage: "unmeasured" });
    await expect(dialog.getByText("Виміряти швидкість не вдалось. Поради нема — вибери сам.")).toBeVisible();
    await expect(recommendedButtons(dialog)).toHaveCount(0);
    for (const name of BUTTONS) {
      await expect(button(dialog, name)).toBeEnabled();
    }
  });

  test("замір зірвався — причина, вибір лишається", async ({ page }) => {
    const dialog = await dropReady(page, { stage: "failed", reason: "TorrServer не відповідає" });
    await expect(dialog.getByText("TorrServer не відповідає")).toBeVisible();
    await expect(button(dialog, "Стрімити")).toBeEnabled();
    await expect(button(dialog, "Скачати")).toBeEnabled();
  });

  test("«Виріши за мене» і після заміру показує причину, якщо сервер не додав нічого", async ({ page }) => {
    const note = "Нічого не додано: порада — не брати";
    const dialog = await dropReady(page, ready({ advice: "🔴 не брати (мало сідерів)", auto: true, note }));
    await expect(dialog.getByText(note)).toBeVisible();
  });
});

test.describe("диск і дублі", () => {
  test("не влізе на диск — «Скачати» неактивна з поясненням, «Стрімити» активна", async ({ page }) => {
    const dialog = await dropReady(page, { fits: false, size: 200 * GB });
    await expect(button(dialog, "Скачати")).toBeDisabled();
    await expect(button(dialog, "Стрімити")).toBeEnabled();
    await expect(dialog.getByText("Не влізе на диск — скачати не можна")).toBeVisible();
  });

  test("влізе на диск — так і сказано, «Скачати» активна", async ({ page }) => {
    const dialog = await dropReady(page, { fits: true });
    await expect(dialog.getByText("Вміститься на диску")).toBeVisible();
    await expect(button(dialog, "Скачати")).toBeEnabled();
  });

  test("уже додано — так і сказано", async ({ page }) => {
    const dialog = await dropReady(page, { owned: "✅ вже на стрімі" });
    await expect(dialog.getByText("✅ вже на стрімі")).toBeVisible();
  });

  test("ще не додано — про «вже» нічого не сказано", async ({ page }) => {
    const dialog = await dropReady(page, { owned: null });
    await expect(dialog.getByText(/вже на/)).toHaveCount(0);
  });
});

test.describe("після вибору й за браком часу", () => {
  test("додавання йде — кнопки неактивні", async ({ page }) => {
    const dialog = await dropReady(page, { stage: "chosen", choice: "stream" });
    await expect(dialog.getByText("Стрім додається")).toBeVisible();
    for (const name of BUTTONS) {
      await expect(button(dialog, name)).toBeDisabled();
    }
  });

  test("15 хвилин без вибору — файл прибрано, кнопки неактивні, пояснення", async ({ page }) => {
    const dialog = await dropReady(page, { stage: "expired" });
    await expect(dialog.getByText("Файл прибрано, бо вибору не було 15 хвилин. Додай його знову.")).toBeVisible();
    await expect(button(dialog, "Стрімити")).toBeDisabled();
  });

  test("вибір після прибирання (409) — текст помилки сервера, вікно лишається", async ({ page }) => {
    await mockSend(page, "POST", CHOICE, { status: 409, json: { code: "conflict", message: "Вибір уже зроблено" } });
    const dialog = await dropReady(page, {});
    await button(dialog, "Стрімити").click();
    await expect(page.getByRole("alert")).toContainText("Вибір уже зроблено");
    await expect(dialog).toBeVisible();
  });
});

test.describe("помилки файлу", () => {
  for (const message of ["це не файл .torrent", "файл .torrent пошкоджено", "у торренті нема відео"]) {
    test(`сервер відмовив — «${message}»: текст у вікні, вибору нема`, async ({ page }) => {
      await mockSend(page, "POST", "/torrent-files", { status: 422, json: { code: "invalid_value", message } });
      await drop(page);
      const dialog = page.getByRole("dialog", { name: "Не вдалося відкрити" });
      await expect(dialog.getByRole("alert")).toContainText(message);
      await expect(button(dialog, "Стрімити")).toHaveCount(0);
      await button(dialog, "Закрити").click();
      await expect(page.getByRole("dialog")).toHaveCount(0);
    });
  }

  test("файл більший за 10 МБ — відмова без надсилання", async ({ page }) => {
    const calls = await spyFetch(page);
    await drop(page, torrentFile("Великий.torrent", 10 * 1024 ** 2 + 1));
    await expect(page.getByRole("alert")).toContainText("файл .torrent більший за 10 МБ");
    expect((await calls()).filter((call) => call.path.startsWith("/torrent-files"))).toEqual([]);
  });

  test("мережа впала — «Не вдалося надіслати файл»", async ({ page }) => {
    await mockSend(page, "POST", "/torrent-files", "offline");
    await drop(page);
    await expect(page.getByRole("alert")).toContainText("Не вдалося надіслати файл. Спробуй ще раз.");
  });

  test("поки файл читається — «Читаємо файл…»", async ({ page }) => {
    await mockSend(page, "POST", "/torrent-files", () => new Promise<never>(() => undefined));
    await drop(page);
    await expect(page.getByText("Читаємо файл…")).toBeVisible();
  });
});

test.describe("«Інший твір»: збої", () => {
  async function searchByTitle(page: Page, dialog: Locator, query: string): Promise<void> {
    await dialog.getByRole("button", { name: "Інший твір" }).click();
    const field = page.getByRole("textbox", { name: "Назва твору" });
    await field.fill(query);
    await field.press("Enter");
  }

  test("нічого не знайдено — так і сказано", async ({ page }) => {
    await mockGet(page, `${FILE_PATH}/works`, { json: [] });
    const dialog = await dropReady(page, {});
    await searchByTitle(page, dialog, "Нема такого");
    await expect(dialog.getByText("Нічого не знайдено")).toBeVisible();
  });

  test("каталог мовчить, вибір не вдався — текст помилки, твір не змінився", async ({ page }) => {
    const other = work({ tmdb_id: 99, title: "Початок світу", year: 1999 });
    await mockGet(page, `${FILE_PATH}/works`, { json: [other] });
    await mockSend(page, "PUT", `${FILE_PATH}/work`, { status: 409, json: { code: "conflict", message: "Вибір уже зроблено" } });
    const dialog = await dropReady(page, {});
    await searchByTitle(page, dialog, "Початок");
    await button(dialog, "Початок світу (1999)").click();
    await expect(dialog.getByText("Вибір уже зроблено")).toBeVisible();
    await expect(dialog.getByText("Початок (2010)", { exact: true })).toBeVisible();
  });

  test("збій опитування стану — «Не вдалося оновити стан», вибір лишається", async ({ page }) => {
    await mockTorrent(page, {});
    // Пізніша підміна GET перекриває опитування з mockTorrent: завантаження вдале, стан — ні.
    await mockGet(page, FILE_PATH, "offline");
    await stopClock(page);
    await drop(page);
    const dialog = await torrentWindow(page);
    await rendered(page);
    await page.clock.runFor(1500);
    await expect(dialog.getByText("Не вдалося оновити стан")).toBeVisible();
    await expect(button(dialog, "Стрімити")).toBeEnabled();
  });
});
