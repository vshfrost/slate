import type { Page } from "@playwright/test";

import type { Notice } from "../../src/notices/api";
import { mockNotices, notice, noticesWindow } from "./support/notices";
import { openBoard } from "./support/search";
import { expect, mockGet, test } from "./support/test";

// Центр сповіщень, дії та закриття: дії листа очікування, застаріла чи закрита дія, прибирання, Esc і клік поза панеллю, клавіатура.

const bell = (page: Page, name = "Сповіщення") => page.getByRole("navigation", { name: "Меню" }).getByRole("button", { name, exact: true });

async function openCenter(page: Page, name?: string) {
  await bell(page, name).click();
  const panel = noticesWindow(page);
  await expect(panel).toBeVisible();
  return panel;
}

const found = (patch: Partial<Notice> = {}) =>
  notice({
    kind: "found",
    title: "🎬 Dune: зʼявилась роздача",
    link: { kind: "wait", id: "" },
    actions: [
      { action: "add", label: "Додати" },
      { action: "keep", label: "Ще чекаємо" },
    ],
    ...patch,
  });
const three = () => [notice({ id: "a", title: "Перше", link: null }), notice({ id: "b", title: "Друге", link: null }), notice({ id: "c", title: "Трете", link: null })];
const dismissOf = (panel: ReturnType<typeof noticesWindow>, title: string) => panel.getByRole("button", { name: `Прибрати сповіщення · ${title}`, exact: true });

test.describe("центр сповіщень: дії листа", () => {

  test("питання вже закрите в Telegram: показано, що вирішено, кнопок нема, нічого не надіслано", async ({ page }) => {
    const server = await mockNotices(page, [found({ unread: false, actions: [], resolved: "Ще чекаємо (у Telegram)" })]);
    await openBoard(page);
    const panel = await openCenter(page);
    await expect(panel.getByRole("status")).toHaveText("Ще чекаємо (у Telegram)");
    await expect(panel.getByRole("button", { name: "Додати", exact: true })).toHaveCount(0);
    await expect(panel.getByRole("button", { name: "Ще чекаємо", exact: true })).toHaveCount(0);
    expect(server.writes).toEqual([]);
  });
});

test.describe("центр сповіщень: прибрати", () => {
  test("«Прибрати» шле DELETE, рядок зникає, лічильник у меню не росте", async ({ page }) => {
    const server = await mockNotices(page, three());
    await openBoard(page);
    const panel = await openCenter(page, "Сповіщення, нових: 3");
    await dismissOf(panel, "Друге").click();
    await expect(panel.getByRole("listitem")).toHaveCount(2);
    await expect(panel.getByText("Друге", { exact: true })).toHaveCount(0);
    expect(server.writes).toContainEqual({ method: "DELETE", path: "/board/notifications/b" });
  });

  test("прибрано середнє → фокус на «Прибрати» наступного", async ({ page }) => {
    await mockNotices(page, three());
    await openBoard(page);
    const panel = await openCenter(page, "Сповіщення, нових: 3");
    await dismissOf(panel, "Друге").click();
    await expect(dismissOf(panel, "Трете")).toBeFocused();
  });

  test("прибрано останнє → фокус на «Прибрати» попереднього", async ({ page }) => {
    await mockNotices(page, three());
    await openBoard(page);
    const panel = await openCenter(page, "Сповіщення, нових: 3");
    await dismissOf(panel, "Трете").click();
    await expect(dismissOf(panel, "Друге")).toBeFocused();
  });

  test("прибрано єдине → «Сповіщень поки нема», фокус на «Закрити сповіщення»", async ({ page }) => {
    await mockNotices(page, [notice({ link: null })]);
    await openBoard(page);
    const panel = await openCenter(page, "Сповіщення, нових: 1");
    await panel.getByRole("button", { name: /^Прибрати сповіщення/ }).click();
    await expect(panel.getByRole("status")).toHaveText("Сповіщень поки нема");
    await expect(panel.getByRole("button", { name: "Закрити сповіщення" })).toBeFocused();
  });

  test("прибрати з клавіатури: Enter на «Прибрати», фокус переходить на сусіднє", async ({ page }) => {
    const server = await mockNotices(page, three());
    await openBoard(page);
    const panel = await openCenter(page, "Сповіщення, нових: 3");
    await dismissOf(panel, "Перше").focus();
    await page.keyboard.press("Enter");
    await expect(dismissOf(panel, "Друге")).toBeFocused();
    expect(server.writes).toContainEqual({ method: "DELETE", path: "/board/notifications/a" });
  });
});

test.describe("центр сповіщень: закриття", () => {

  test("клік поза панеллю закриває її, фокус повертається в меню", async ({ page }) => {
    await mockNotices(page, [notice()]);
    await openBoard(page);
    await openCenter(page, "Сповіщення, нових: 1");
    await page.mouse.click(40, 400);
    await expect(noticesWindow(page)).toHaveCount(0);
    await expect(bell(page)).toBeFocused();
  });

  test("«Закрити сповіщення» закриває панель, фокус у меню", async ({ page }) => {
    await mockNotices(page, [notice()]);
    await openBoard(page);
    const panel = await openCenter(page, "Сповіщення, нових: 1");
    await panel.getByRole("button", { name: "Закрити сповіщення" }).click();
    await expect(panel).toHaveCount(0);
    await expect(bell(page)).toBeFocused();
  });
});

test.describe("центр сповіщень: клавіатура", () => {
  test("відкрито → фокус у панелі; Tab веде по рядку, «Прибрати» і діях, не виходить за панель", async ({ page }) => {
    await mockNotices(page, [found({ unread: false })]);
    await mockGet(page, "/board/waitlist", { json: { items: [] } });
    await openBoard(page);
    const panel = await openCenter(page);
    await expect(panel.locator(":focus")).toHaveCount(1);
    const order: string[] = [];
    for (let step = 0; step < 6; step += 1) {
      order.push(await page.evaluate(() => document.activeElement?.getAttribute("aria-label") ?? document.activeElement?.textContent ?? ""));
      await page.keyboard.press("Tab");
      expect(await panel.evaluate((node) => node.contains(document.activeElement))).toBe(true);
    }
    expect(order.join("|")).toContain("Прибрати сповіщення · 🎬 Dune: зʼявилась роздача");
    expect(order).toContain("Додати");
    expect(order).toContain("Ще чекаємо");
    expect(order).toContain("Закрити сповіщення");
  });

  test("у кожної кнопки панелі є назва, а сфокусована має видиму обводку", async ({ page }) => {
    await mockNotices(page, [found({ unread: false }), notice({ id: "n2", link: null })]);
    await openBoard(page);
    const panel = await openCenter(page, "Сповіщення, нових: 1");
    const names = await panel.getByRole("button").evaluateAll((nodes) => nodes.map((node) => (node.getAttribute("aria-label") ?? node.textContent).trim()));
    expect(names.length).toBeGreaterThanOrEqual(5);
    expect(names.every((name) => name !== "")).toBe(true);
    const dismiss = dismissOf(panel, "⬇️ готово в Jellyfin");
    await dismiss.focus();
    await expect(dismiss).toBeFocused();
    await expect(dismiss).toHaveCSS("outline-style", "solid");
    await expect(dismiss).toHaveCSS("outline-width", "2px");
    const size = await dismiss.boundingBox();
    expect(size?.width).toBeGreaterThanOrEqual(44);
    expect(size?.height).toBeGreaterThanOrEqual(44);
  });
});
