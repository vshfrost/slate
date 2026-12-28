import type { Page } from "@playwright/test";

import type { WaitItem } from "../../src/waitlist/types";
import { spyWrites } from "./support/page";
import { expect, mockGet, mockSend, test } from "./support/test";
import { cardOf, openTitle } from "./support/title";
import { item as wallItem, mockWall, wallLinks } from "./support/wall";
import { builder, CONDITIONS, entry, LANGUAGES, openBuilder, openWaitlist, WAITLIST } from "./support/waitlist";

// Дії над записом, помилки, повернення, розміри й клавіатура (SL-199, частина 3).

const CHECK = `${WAITLIST}/w1/check`;
const check = (page: Page) => builder(page).getByRole("button", { name: "Перевірити зараз", exact: true });
const stop = (page: Page) => builder(page).getByRole("button", { name: "Припинити стеження", exact: true });

test.describe("перевірка триває", () => {
  const RUNNING = { state: "checking", checked: 3, total: 10, last_checked_at: null, error: null } as const;

  test("видно хід, а «Перевірити зараз» не запускає другу перевірку", async ({ page }) => {
    const sent = await spyWrites(page);
    await openBuilder(page, [entry({ check: RUNNING })]);
    await expect(builder(page).getByText("Перевіряємо: 3 з 10", { exact: true })).toBeVisible();
    await expect(builder(page).getByRole("progressbar", { name: "Перевірка" })).toHaveAttribute("aria-valuenow", "3");
    await expect(builder(page).getByRole("progressbar", { name: "Перевірка" })).toHaveAttribute("aria-valuemax", "10");
    await expect(check(page)).toBeDisabled();
    await check(page).click({ force: true });
    expect(await sent()).toEqual([]);
  });

  test("натиснули «Перевірити зараз» — запит один, далі видно хід, а потім кінець", async ({ page }) => {
    const sent = await spyWrites(page);
    const list: WaitItem[] = [entry()];
    await mockSend(page, "POST", CHECK, () => {
      list[0] = entry({ check: RUNNING });
      return { status: 202, json: { status: "checking" } };
    });
    await openBuilder(page, list);
    await check(page).click();
    await expect(builder(page).getByText("Перевіряємо: 3 з 10", { exact: true })).toBeVisible();
    await expect(check(page)).toBeDisabled();
    // Сервер сам рухає хід: борда перечитує лист, поки перевірка йде.
    list[0] = entry({ check: { state: "checking", checked: 7, total: 10, last_checked_at: null, error: null } });
    await expect(builder(page).getByText("Перевіряємо: 7 з 10", { exact: true })).toBeVisible({ timeout: 10_000 });
    list[0] = entry({ check: { state: "idle", checked: 0, total: 0, last_checked_at: "2026-01-01T01:05:00Z", error: null } });
    await expect(builder(page).getByText(/^Перевіряємо/)).toHaveCount(0, { timeout: 10_000 });
    await expect(check(page)).toBeEnabled();
    expect((await sent()).filter((call) => call.method === "POST")).toHaveLength(1);
  });

  test("перевірка вже триває на сервері (409) — пояснення, а не друга", async ({ page }) => {
    await mockSend(page, "POST", CHECK, { status: 409, json: { code: "conflict", message: "Перевірка вже триває" } });
    await openBuilder(page, [entry()]);
    await check(page).click();
    await expect(builder(page).getByRole("alert")).toHaveText("Перевірка вже триває");
  });
});

test.describe("знайдено без автододавання", () => {
  const FOUND = entry({
    state: "found",
    conditions: { ...CONDITIONS, auto_add: false },
    offer: { n: 2, quality: "4K HDR10", method: "download", others: 1 },
  });
  const add = (page: Page) => builder(page).getByRole("button", { name: "Додати", exact: true });
  const keep = (page: Page) => builder(page).getByRole("button", { name: "Ще чекаємо", exact: true });

  test("показує знайдену версію, «Додати» і «Ще чекаємо»", async ({ page }) => {
    await openBuilder(page, [FOUND]);
    await expect(builder(page).getByText("Знайдено: 4K HDR10", { exact: true })).toBeVisible();
    await expect(builder(page).getByText("Скачування · ще 1 варіант")).toBeVisible();
    await expect(add(page)).toBeVisible();
    await expect(keep(page)).toBeVisible();
  });

  test("«Додати» ставить цю версію так, як її знайдено", async ({ page }) => {
    const sent = await spyWrites(page);
    await mockSend(page, "POST", `${WAITLIST}/w1/rows/2`, { status: 202, json: { status: "adding" } });
    await openBuilder(page, [FOUND]);
    await add(page).click();
    await expect(builder(page).getByText("Додаємо…", { exact: true })).toBeVisible();
    expect(await sent()).toEqual([{ method: "POST", path: `${WAITLIST}/w1/rows/2`, body: { action: "download" } }]);
  });

  test("«Ще чекаємо» повертає запис у «Очікуємо»", async ({ page }) => {
    const sent = await spyWrites(page);
    const list: WaitItem[] = [FOUND];
    await mockSend(page, "POST", `${WAITLIST}/w1/keep`, () => {
      list[0] = entry({ conditions: FOUND.conditions });
      return { status: 204 };
    });
    await openBuilder(page, list);
    await keep(page).click();
    await expect(builder(page).getByText(/^Знайдено:/)).toHaveCount(0);
    expect(await sent()).toEqual([{ method: "POST", path: `${WAITLIST}/w1/keep`, body: null }]);
  });

  test("не знайдено — цих кнопок нема", async ({ page }) => {
    await openBuilder(page, [entry()]);
    await expect(add(page)).toHaveCount(0);
    await expect(keep(page)).toHaveCount(0);
  });

  test("«Додати» не вдалося — причина, кнопки лишаються", async ({ page }) => {
    await mockSend(page, "POST", `${WAITLIST}/w1/rows/2`, { status: 409, json: { code: "conflict", message: "Інша заміна ще триває" } });
    await openBuilder(page, [FOUND]);
    await add(page).click();
    await expect(builder(page).getByRole("alert")).toHaveText("Інша заміна ще триває");
    await expect(add(page)).toBeEnabled();
  });
});

test.describe("помилка", () => {
  const SPACE = "Бракує місця: потрібно 10 ГБ, доступно 2 ГБ, бракує 8 ГБ";
  const failed = (error: string) => entry({ stage: "error", auto: { method: "download", quality: "4K", others: 0, error } });

  test("називає причину й дає повторити", async ({ page }) => {
    const sent = await spyWrites(page);
    await mockSend(page, "POST", CHECK, { status: 202, json: { status: "checking" } });
    await openBuilder(page, [failed("Скачування зникло з qBittorrent")]);
    await expect(builder(page).getByRole("alert")).toContainText("Скачування зникло з qBittorrent");
    await builder(page).getByRole("button", { name: "Повторити", exact: true }).click();
    await expect.poll(async () => (await sent()).map((call) => `${call.method} ${call.path}`)).toEqual([`POST ${CHECK}`]);
  });

  test("для місця: скільки бракує", async ({ page }) => {
    await openBuilder(page, [failed(SPACE)]);
    await expect(builder(page).getByRole("alert")).toContainText("бракує 8 ГБ");
  });

  test("перевірка не вдалася (Prowlarr мовчить) — причина й повтор", async ({ page }) => {
    await openBuilder(page, [entry({ check: { state: "idle", checked: 0, total: 0, last_checked_at: null, error: "Prowlarr не відповідає" } })]);
    await expect(builder(page).getByRole("alert")).toContainText("Prowlarr не відповідає");
    await expect(builder(page).getByRole("button", { name: "Повторити", exact: true })).toBeVisible();
  });

  test("без помилки «Повторити» нема", async ({ page }) => {
    await openBuilder(page, [entry()]);
    await expect(builder(page).getByRole("button", { name: "Повторити", exact: true })).toHaveCount(0);
    await expect(builder(page).getByRole("alert")).toHaveCount(0);
  });

  test("нема жодної мови запису в налаштуваннях — просить вибрати мову", async ({ page }) => {
    await openBuilder(page, [entry({ needs_language: true, conditions: { ...CONDITIONS, languages: [] } })]);
    await expect(builder(page).getByRole("alert")).toContainText("Вибери хоча б одну мову");
  });
});

test.describe("«Припинити стеження»", () => {
  const box = (locator: ReturnType<typeof stop>) => locator.boundingBox();

  test("питає підтвердження на тому самому місці, нічого не зсуваючи", async ({ page }) => {
    const sent = await spyWrites(page);
    await openBuilder(page, [entry()]);
    // Вікно з'являється з анімацією (масштаб): міряємо, коли вона скінчилась.
    await page.evaluate(() => Promise.all(document.getAnimations().filter((animation) => animation.effect?.getComputedTiming().iterations !== Infinity).map((animation) => animation.finished)));
    const checkBefore = await box(check(page));
    const stopBefore = await box(stop(page));
    const panelBefore = await box(builder(page).getByRole("group", { name: "Дії" }));
    await stop(page).click();
    await expect(builder(page).getByText("Припинити стеження за «Початок»? Додана роздача лишиться.")).toBeVisible();
    // Клавіша під курсором піднімається на 1 px за 200 мс: відводимо курсор і чекаємо кінця переходу, щоб міряти спокійне місце.
    await page.mouse.move(0, 0);
    await page.evaluate(() => Promise.all(document.getAnimations().filter((animation) => animation.effect?.getComputedTiming().iterations !== Infinity).map((animation) => animation.finished)));
    // «Припинити стеження» стоїть, де стояло; «Скасувати» — на місці «Перевірити зараз».
    expect(await box(stop(page))).toEqual(stopBefore);
    expect(await box(builder(page).getByRole("button", { name: "Скасувати", exact: true }))).toEqual(checkBefore);
    expect(await box(builder(page).getByRole("group", { name: "Дії" }))).toEqual(panelBefore);
    await expect(check(page)).toHaveCount(0);
    expect(await sent()).toEqual([]);
  });

  test("«Скасувати» повертає кнопки й нічого не шле", async ({ page }) => {
    const sent = await spyWrites(page);
    await openBuilder(page, [entry()]);
    await stop(page).click();
    await builder(page).getByRole("button", { name: "Скасувати", exact: true }).click();
    await expect(check(page)).toBeVisible();
    await expect(builder(page).getByText(/Додана роздача лишиться/)).toHaveCount(0);
    expect(await sent()).toEqual([]);
  });

  test("підтвердження прибирає лише запис листа: додана роздача лишається", async ({ page }) => {
    const sent = await spyWrites(page);
    const list: WaitItem[] = [entry({ stage: "better", auto: { method: "stream", quality: "1080p", others: 0, error: null } })];
    await mockSend(page, "DELETE", `${WAITLIST}/w1`, () => {
      list.length = 0;
      return { status: 204 };
    });
    await openBuilder(page, list);
    await stop(page).click();
    await stop(page).click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await expect(page.getByRole("status")).toContainText("Лист очікування порожній");
    // Жодного запиту про торент чи тайтл: лише запис листа.
    expect(await sent()).toEqual([{ method: "DELETE", path: `${WAITLIST}/w1`, body: null }]);
  });

  test("не вдалося — причина на місці, запис лишається", async ({ page }) => {
    await mockSend(page, "DELETE", `${WAITLIST}/w1`, { status: 500, json: { code: "internal", message: "Внутрішня помилка" } });
    await openBuilder(page, [entry()]);
    await stop(page).click();
    await stop(page).click();
    await expect(builder(page).getByRole("alert")).toHaveText("Внутрішня помилка");
    await expect(builder(page).getByRole("button", { name: "Скасувати", exact: true })).toBeVisible();
  });
});

test.describe("повернення туди, звідки відкрито", () => {
  test("з листа: адреса тримає відкритий запис, закриття лишає ту саму групу", async ({ page }) => {
    await openWaitlist(page, [entry(), entry({ id: "w2", title: "Дюна", stage: "error", auto: { method: "stream", quality: "1080p", others: 0, error: "x" } })]);
    await page.getByRole("button", { name: /^Помилка\s*\d+$/ }).click();
    await page.getByRole("list", { name: "Постери" }).getByRole("button", { name: "Дюна" }).click();
    await expect(page).toHaveURL(/entry=w2/);
    await builder(page, "Дюна").getByRole("button", { name: "Закрити", exact: true }).click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await expect(page.getByRole("button", { name: /^Помилка\s*\d+$/ })).toHaveAttribute("aria-pressed", "true");
  });

  test("з картки: умови відкриваються поверх листа, закриття повертає на картку", async ({ page }) => {
    const card = cardOf({ id: "t1", title: "Матриця", origin: "found", available: false, releases: [], history: [], found: { id: "w1", rows: [{ n: 1, quality: "2160p WEB-DL", ua: true, size: 4e10, seeders: 12 }] } });
    await mockGet(page, WAITLIST, { json: { items: [entry({ id: "w1", title: "Матриця" })], languages: LANGUAGES } });
    await openTitle(page, card);
    await page.getByRole("link", { name: "Умови очікування", exact: true }).click();
    await expect(builder(page, "Матриця")).toBeVisible();
    await builder(page, "Матриця").getByRole("button", { name: "Закрити", exact: true }).click();
    await expect(page).toHaveURL("/title/t1");
    await expect(page.getByRole("heading", { level: 1, name: "Матриця" })).toBeVisible();
  });

  test("з пошуку на стіні: закриття повертає на стіну, пошук лишається", async ({ page }) => {
    const walls = [wallItem(1, { id: "dune", title: "Дюна", year: 2021 })];
    await mockWall(page, walls);
    await mockGet(page, WAITLIST, { json: { items: [entry({ id: "w1", title: "Дюна: Частина третя", year: 2027 })], languages: LANGUAGES } });
    await page.goto("/");
    await expect(wallLinks(page)).toHaveCount(1);
    await page.getByRole("navigation", { name: "Меню" }).getByRole("button", { name: "Пошук" }).click();
    await page.getByRole("textbox", { name: "Що шукати" }).fill("дюна");
    await page.keyboard.press("Escape");
    await page.getByRole("region", { name: /^Лист очікування/ }).getByRole("link", { name: /Дюна: Частина третя/ }).click();
    await expect(builder(page, "Дюна: Частина третя")).toBeVisible();
    await builder(page, "Дюна: Частина третя").getByRole("button", { name: "Закрити", exact: true }).click();
    await expect(page).toHaveURL("/");
    await expect(page.getByRole("region", { name: /^Лист очікування/ })).toBeVisible();
  });

  test("запису нема (вже прибрано) — пояснення й «Закрити», а не порожнє вікно", async ({ page }) => {
    await mockWall(page, []);
    await openWaitlist(page, [entry()]);
    await page.goto("/wait?entry=missing");
    await expect(page.getByRole("dialog", { name: "Запису нема в листі" })).toBeVisible();
    await page.getByRole("dialog").getByRole("button", { name: "Закрити", exact: true }).click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
  });
});

const SIZES = [
  { width: 834, height: 1194 },
  { width: 1194, height: 834 },
  { width: 1440, height: 900 },
  { width: 2560, height: 1440 },
];

test.describe("розміри без горизонтального прокручування", () => {
  const many = Array.from({ length: 24 }, (_, n) => entry({ id: `w${String(n + 1)}`, title: `Дуже довга назва фільму для перевірки переносу ${String(n + 1)}`, season: n % 2 === 0 ? null : 2, kind: n % 2 === 0 ? "movie" : "tv" }));
  const overflow = (page: Page) => page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, client: document.documentElement.clientWidth }));

  for (const size of SIZES) {
    test(`${String(size.width)}×${String(size.height)}: лист і конструктор`, async ({ page }) => {
      await page.setViewportSize(size);
      await openWaitlist(page, many);
      let measured = await overflow(page);
      expect(measured.scroll, "лист").toBeLessThanOrEqual(measured.client);
      await page.getByRole("list", { name: "Постери" }).getByRole("button").first().click();
      await expect(page.getByRole("dialog")).toBeVisible();
      measured = await overflow(page);
      expect(measured.scroll, "конструктор").toBeLessThanOrEqual(measured.client);
      const dialog = await page.getByRole("dialog").boundingBox();
      expect(dialog?.x).toBeGreaterThanOrEqual(0);
      expect((dialog?.x ?? 0) + (dialog?.width ?? 0)).toBeLessThanOrEqual(size.width);
      // Кнопки дій видно без горизонтальної прокрутки.
      const actions = await page.getByRole("dialog").getByRole("button", { name: "Припинити стеження", exact: true }).boundingBox();
      expect((actions?.x ?? 0) + (actions?.width ?? 0)).toBeLessThanOrEqual(size.width);
    });
  }
});

test.describe("клавіатура й назви", () => {
  test("усе в листі досяжне Tab: групи, відлік, постери", async ({ page }) => {
    await openWaitlist(page, [entry(), entry({ id: "w2", title: "Дюна" })]);
    const seen: string[] = [];
    for (let step = 0; step < 24; step += 1) {
      await page.keyboard.press("Tab");
      seen.push(await page.evaluate(() => {
        const node = document.activeElement;
        return node?.getAttribute("aria-label") ?? node?.textContent.replace(/\s+/g, " ").trim() ?? "";
      }));
    }
    for (const name of [/^До перевірки/, /^Усі\s*2$/, /^Очікуємо\s*2$/, /^Помилка\s*0$/, /^Початок$/, /^Дюна$/]) expect(seen.some((one) => name.test(one)), String(name)).toBe(true);
  });

  test("Enter відкриває запис, Escape закриває, фокус повертається на постер", async ({ page }) => {
    await openWaitlist(page, [entry()]);
    const poster = page.getByRole("list", { name: "Постери" }).getByRole("button", { name: "Початок" });
    await poster.focus();
    await page.keyboard.press("Enter");
    await expect(builder(page)).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await expect(poster).toBeFocused();
  });

  test("Escape, натиснута щойно вікно з'явилося, закриває його", async ({ page }) => {
    // Escape з самої сторінки тієї миті, коли вікно потрапило в DOM: натискання ззовні так точно не влучить.
    await page.addInitScript(() => {
      const appeared = new MutationObserver(() => {
        if (document.querySelector('[role="dialog"]') === null) return;
        appeared.disconnect();
        document.body.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
        Object.assign(window, { escapeSent: true });
      });
      appeared.observe(document, { childList: true, subtree: true });
    });
    await openWaitlist(page, [entry()]);
    await page.getByRole("list", { name: "Постери" }).getByRole("button", { name: "Початок" }).click();
    await page.waitForFunction(() => "escapeSent" in window);
    await expect(page.getByRole("dialog")).toHaveCount(0);
  });

  test("конструктор: кожна дія досяжна Tab, фокус видно", async ({ page }) => {
    await openBuilder(page, [entry({ kind: "tv", season: 2, title: "Початок" })]);
    const seen: string[] = [];
    const focused: boolean[] = [];
    for (let step = 0; step < 30; step += 1) {
      await page.keyboard.press("Tab");
      const info = await page.evaluate(() => {
        const node = document.activeElement as HTMLElement | null;
        const label = node?.getAttribute("aria-label") ?? node?.closest("label")?.textContent ?? node?.textContent ?? "";
        const style = node === null ? null : getComputedStyle(node);
        return { label: label.replace(/\s+/g, " ").trim(), visible: style !== null && (style.outlineStyle !== "none" || style.boxShadow !== "none") };
      });
      seen.push(info.label);
      focused.push(info.visible);
    }
    for (const name of ["Попередній сезон", "Наступний сезон", "720p", "Українська", "Автододавання", "Перевірити зараз", "Припинити стеження", "Закрити"]) expect(seen.some((one) => one.includes(name)), name).toBe(true);
    expect(focused.every(Boolean), "фокус видно скрізь").toBe(true);
  });

  test("кнопки-значки мають назви", async ({ page }) => {
    await openBuilder(page, [entry({ kind: "tv", season: 2 })]);
    const nameless = await page.getByRole("dialog").locator("button, [role=button], a").evaluateAll((nodes) =>
      nodes.filter((node) => (node.getAttribute("aria-label") ?? node.textContent).trim() === "").map((node) => node.outerHTML),
    );
    expect(nameless).toEqual([]);
    const icons = await page.locator("main svg:not([aria-hidden=true])").count();
    expect(icons).toBe(0);
  });
});
