import type { Page } from "@playwright/test";

import type { WallItem } from "../../src/api";
import type { Download, Release } from "../../src/title/types";
import { stopClock } from "./support/page";
import { expect, test } from "./support/test";
import { cardOf, full, nextPoll, openTitle } from "./support/title";
import { item, mockWall, wallLinks } from "./support/wall";

const downloading = (percent: number, patch: Partial<Download> = {}): Release =>
  full({ download: { percent, speed: 4_800_000, eta: 600, remux: null, ...patch } });

const block = (page: Page) => page.getByRole("group", { name: "Скачування", exact: true });
const inBlock = (page: Page, text: string) => block(page).getByText(text, { exact: true });
const releases = (page: Page) => page.getByRole("group", { name: "Роздача", exact: true });
const badge = (page: Page, name: string) => page.getByRole("img", { name, exact: true });

test.describe("стіна: живий відсоток", () => {
  const dune = (patch: Partial<WallItem>) => item(1, { id: "t1", title: "Дюна", year: 2021, poster: null, ...patch });

  test("відсоток на значку оновлюється сам, без перезавантаження сторінки", async ({ page }) => {
    const all = [dune({ downloading: 10 })];
    await stopClock(page);
    await mockWall(page, all);
    await page.goto("/");
    await expect(badge(page, "Скачується, 10%")).toBeVisible();
    all[0] = dune({ downloading: 35 });
    await nextPoll(page);
    await expect(badge(page, "Скачується, 35%")).toBeVisible();
    await expect(badge(page, "Скачується, 10%")).toHaveCount(0);
  });

  test("значок «доступно» з'являється, коли скачування закінчилось", async ({ page }) => {
    const all = [dune({ downloading: 99 })];
    await stopClock(page);
    await mockWall(page, all);
    await page.goto("/");
    await expect(badge(page, "Скачується, 99%")).toBeVisible();
    all[0] = dune({ available: true });
    await nextPoll(page);
    await expect(wallLinks(page)).toHaveAccessibleName(/Доступно/);
    await expect(page.getByRole("img", { name: /Скачується/ })).toHaveCount(0);
  });
});

test.describe("картка: прогрес скачування", () => {
  test("відсоток, швидкість, час до кінця й стан ремуксу", async ({ page }) => {
    await openTitle(page, cardOf({ downloading: 40, releases: [downloading(40)] }));
    await expect(block(page).getByRole("progressbar", { name: "Скачування" })).toHaveAttribute("aria-valuenow", "40");
    await expect(inBlock(page, "40%")).toBeVisible();
    await expect(inBlock(page, "Швидкість: 4,8 МБ/с")).toBeVisible();
    await expect(inBlock(page, "Лишилось: 10 хв")).toBeVisible();
    await expect(inBlock(page, "Ремукс: ще не почався")).toBeVisible();
  });

  test("час до кінця невідомий → «невідомо»", async ({ page }) => {
    await openTitle(page, cardOf({ releases: [downloading(10, { eta: null, speed: 0 })] }));
    await expect(inBlock(page, "Лишилось: невідомо")).toBeVisible();
  });

  test("скачано → 100% і стан ремуксу, без швидкості й часу", async ({ page }) => {
    await openTitle(page, cardOf({ releases: [downloading(100, { speed: 0, eta: 0, remux: "remuxing" })] }));
    await expect(inBlock(page, "100%")).toBeVisible();
    await expect(inBlock(page, "Ремукс: триває")).toBeVisible();
    await expect(block(page).getByText(/Швидкість/)).toHaveCount(0);
    await expect(block(page).getByText(/Лишилось/)).toHaveCount(0);
  });

  test("роздача не качається → блоку скачування нема", async ({ page }) => {
    await openTitle(page, cardOf());
    await expect(block(page)).toHaveCount(0);
  });

  test("дані оновлюються самі: новий відсоток, швидкість і ремукс без перезавантаження", async ({ page }) => {
    await stopClock(page);
    let card = cardOf({ downloading: 40, releases: [downloading(40)] });
    const reads = await openTitle(page, card, () => card);
    await expect(inBlock(page, "40%")).toBeVisible();
    card = cardOf({ downloading: null, releases: [downloading(100, { speed: 0, eta: 0, remux: "analyzing" })] });
    await nextPoll(page);
    await expect(inBlock(page, "100%")).toBeVisible();
    await expect(inBlock(page, "Ремукс: аналіз")).toBeVisible();
    await expect(block(page).getByText(/Швидкість/)).toHaveCount(0);
    expect(reads).toHaveLength(2);
  });

  test("оновлення не скидає вибрану роздачу", async ({ page }) => {
    // Якість вибраної роздачі в новій відповіді інша: видно, що оновлення вже намальоване.
    const two = (quality: string) => cardOf({ releases: [downloading(40), full({ id: "o", name: "Рік S01", hash: "o1", quality })] });
    await stopClock(page);
    let card = two("2160p");
    const reads = await openTitle(page, card, () => card);
    const other = releases(page).getByRole("button", { name: "Рік S01", exact: true });
    await other.click();
    card = two("1080p");
    await nextPoll(page);
    await expect(page.getByText("1080p", { exact: true })).toBeVisible();
    await expect(other).toHaveAttribute("aria-pressed", "true");
    expect(reads).toHaveLength(2);
  });
});
