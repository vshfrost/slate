import type { Locator, Page } from "@playwright/test";

import { openCabinet, openSettings, sectionLink, settingsForm, tracker, type Answer, type TrackerItem } from "./support/account";
import { expect, test } from "./support/test";

// Розділ «Трекери»: перевірка одного й усіх. Рядки й вмикання — settings-trackers.spec.ts.

const ITEMS: TrackerItem[] = [
  tracker(3, "Rutracker", { privacy: "semi_private", enabled: false }),
  tracker(7, "Toloka"),
  tracker(9, "Knaben", { privacy: "public" }),
  tracker(11, "Кінохвиля"),
];
const FORM = { reads: [{ json: settingsForm({ trackers: ["Rutracker", "Toloka", "Knaben", "Кінохвиля"] }) }] };

const REASONS = {
  ok: "Трекер відповів.",
  failed: "Трекер не прийняв перевірку.",
  timeout: "Трекер не відповів за 30 секунд.",
  gone: "Prowlarr уже не знає цього трекера.",
  off: "Трекер вимкнений у Prowlarr.",
};
const ok = (status: keyof typeof REASONS): Answer => ({ json: { status, reason: REASONS[status] } });

type Held = { release: (answer?: Answer) => void };

// Відповіді `POST /board/trackers/<id>/test`: готова, або така, що чекає `release`. Повертає id, що приходили по порядку.
async function mockChecks(page: Page, answers: Record<number, Answer | "held">): Promise<{ asked: number[]; held: Record<number, Held> }> {
  const asked: number[] = [];
  const held: Record<number, Held> = {};
  const waiting: Record<number, Promise<Answer>> = {};
  for (const [id, answer] of Object.entries(answers)) {
    if (answer !== "held") continue;
    waiting[Number(id)] = new Promise<Answer>((resolve) => {
      held[Number(id)] = { release: (late = ok("ok")) => { resolve(late); } };
    });
  }
  await page.route(
    (url) => /^\/board\/trackers\/\d+\/test$/.test(url.pathname),
    async (route) => {
      if (route.request().method() !== "POST") return route.fallback();
      const id = Number(/\/(\d+)\/test$/.exec(new URL(route.request().url()).pathname)?.[1]);
      asked.push(id);
      const answer = answers[id];
      return route.fulfill((answer === "held" ? await waiting[id] : answer) ?? ok("ok"));
    },
  );
  return { asked, held };
}

async function open(page: Page): Promise<Locator> {
  await openCabinet(page, { form: FORM, trackers: ITEMS });
  const main = await openSettings(page, "Трекери");
  await expect(checkAll(page)).toBeVisible();
  return main;
}

const row = (page: Page, name: string): Locator => page.getByRole("list", { name: "Трекери", exact: true }).getByRole("listitem").filter({ has: page.getByRole("switch", { name, exact: true }) });
const check = (page: Page, name: string): Locator => page.getByRole("button", { name: `Перевірити ${name}`, exact: true });
const checkAll = (page: Page): Locator => page.getByRole("button", { name: "Перевірити всі", exact: true });
const stop = (page: Page): Locator => page.getByRole("button", { name: "Зупинити", exact: true });
const progress = (page: Page): Locator => page.getByRole("status").filter({ hasText: /\d з \d/ });

test.describe("перевірка одного", () => {
  test("«Перевірити» → запит лише за цей трекер", async ({ page }) => {
    const { asked } = await mockChecks(page, {});
    await open(page);
    await check(page, "Knaben").click();
    await expect(row(page, "Knaben")).toContainText("Працює");
    expect(asked).toEqual([9]);
  });

  test("поки триває: у рядку «Перевіряємо», кнопка недоступна, решта рядків не міняється", async ({ page }) => {
    const { held } = await mockChecks(page, { 9: "held" });
    await open(page);
    await check(page, "Knaben").click();
    await expect(row(page, "Knaben")).toContainText("Перевіряємо");
    await expect(check(page, "Knaben")).toBeDisabled();
    await expect(row(page, "Toloka")).not.toContainText("Перевіряємо");
    held[9]?.release();
    await expect(row(page, "Knaben")).toContainText("Працює");
    await expect(check(page, "Knaben")).toBeEnabled();
  });

  test("поки триває, інші «Перевірити» й «Перевірити всі» теж недоступні: сервер перевіряє по одному", async ({ page }) => {
    const { held } = await mockChecks(page, { 9: "held" });
    await open(page);
    await check(page, "Knaben").click();
    await expect(check(page, "Toloka")).toBeDisabled();
    await expect(checkAll(page)).toBeDisabled();
    held[9]?.release();
    await expect(check(page, "Toloka")).toBeEnabled();
    await expect(checkAll(page)).toBeEnabled();
  });

  for (const [status, label] of [["failed", "Помилка"], ["timeout", "Помилка"], ["gone", "Помилка"], ["off", "Вимкнено"]] as const) {
    test(`${status} → «${label}» і причина від сервера`, async ({ page }) => {
      await mockChecks(page, { 7: ok(status) });
      await open(page);
      await check(page, "Toloka").click();
      await expect(row(page, "Toloka")).toContainText(label);
      await expect(row(page, "Toloka")).toContainText(REASONS[status]);
    });
  }

  test("після помилки повторна перевірка з успіхом прибирає причину", async ({ page }) => {
    const answers: Record<number, Answer | "held"> = { 7: ok("failed") };
    await mockChecks(page, answers);
    await open(page);
    await check(page, "Toloka").click();
    await expect(row(page, "Toloka")).toContainText(REASONS.failed);
    answers[7] = ok("ok");
    await check(page, "Toloka").click();
    await expect(row(page, "Toloka")).toContainText("Працює");
    await expect(row(page, "Toloka")).not.toContainText(REASONS.failed);
  });

  test("сервер відмовив (409 або 503) → «Помилка» з поясненням, перевірка не лишається висіти", async ({ page }) => {
    await mockChecks(page, { 7: { status: 409, json: { code: "test_running", message: "Перевірка вже йде" } }, 9: { status: 503, json: { code: "prowlarr_unavailable", message: "Недоступно" } } });
    await open(page);
    await check(page, "Toloka").click();
    await expect(row(page, "Toloka")).toContainText("Помилка");
    await expect(row(page, "Toloka")).toContainText("Перевірка вже йде. Спробуйте за хвилину.");
    await check(page, "Knaben").click();
    await expect(row(page, "Knaben")).toContainText("Prowlarr не відповідає.");
    await expect(check(page, "Knaben")).toBeEnabled();
  });
});

test.describe("перевірити всі", () => {
  test("лише увімкнені в slate, по черзі, із лічильником «1 з 3», «2 з 3», «3 з 3»", async ({ page }) => {
    const { asked, held } = await mockChecks(page, { 7: "held", 9: "held", 11: "held" });
    await open(page);
    await checkAll(page).click();
    await expect(progress(page)).toContainText("1 з 3");
    await expect(row(page, "Toloka")).toContainText("Перевіряємо");
    expect(asked).toEqual([7]);
    held[7]?.release();
    await expect(progress(page)).toContainText("2 з 3");
    await expect(row(page, "Knaben")).toContainText("Перевіряємо");
    expect(asked).toEqual([7, 9]);
    held[9]?.release();
    await expect(progress(page)).toContainText("3 з 3");
    held[11]?.release();
    await expect(row(page, "Кінохвиля")).toContainText("Працює");
    expect(asked).toEqual([7, 9, 11]);
    expect(asked).not.toContain(3);
  });

  test("помилка одного не зупиняє інших", async ({ page }) => {
    const { asked } = await mockChecks(page, { 7: ok("failed"), 9: ok("timeout") });
    await open(page);
    await checkAll(page).click();
    await expect.poll(() => asked).toEqual([7, 9, 11]);
    await expect(progress(page)).toContainText("Перевірено 3 з 3");
    await expect(row(page, "Toloka")).toContainText(REASONS.failed);
    await expect(row(page, "Knaben")).toContainText(REASONS.timeout);
  });

  test("«Зупинити» → нові не починаються, поточна доходить до кінця", async ({ page }) => {
    const { asked, held } = await mockChecks(page, { 7: "held" });
    await open(page);
    await checkAll(page).click();
    await expect(row(page, "Toloka")).toContainText("Перевіряємо");
    await stop(page).click();
    held[7]?.release();
    await expect(row(page, "Toloka")).toContainText("Працює");
    await expect(checkAll(page)).toBeEnabled();
    await expect(stop(page)).toHaveCount(0);
    await expect(row(page, "Knaben")).not.toContainText("Перевіряємо");
    expect(asked).toEqual([7]);
  });

  test("«Зупинити» видно лише поки йде перевірка всіх", async ({ page }) => {
    const { held } = await mockChecks(page, { 7: "held" });
    await open(page);
    await expect(stop(page)).toHaveCount(0);
    await checkAll(page).click();
    await expect(stop(page)).toBeVisible();
    await stop(page).click();
    held[7]?.release();
    await expect(stop(page)).toHaveCount(0);
  });

  test("закінчили → лічильник лишається з підсумком, кнопку можна натиснути знову", async ({ page }) => {
    const { asked } = await mockChecks(page, {});
    await open(page);
    await checkAll(page).click();
    await expect(progress(page)).toContainText("3 з 3");
    await expect(checkAll(page)).toBeEnabled();
    await checkAll(page).click();
    await expect.poll(() => asked.length).toBe(6);
  });
});

test.describe("вихід із розділу", () => {
  test("пішов, поки йде перевірка всіх → наступні не починаються", async ({ page }) => {
    const { asked, held } = await mockChecks(page, { 7: "held" });
    await open(page);
    await checkAll(page).click();
    await expect(row(page, "Toloka")).toContainText("Перевіряємо");
    await sectionLink(page, "Ліміти завантажень").click();
    held[7]?.release();
    await page.waitForTimeout(300);
    expect(asked).toEqual([7]);
  });

  test("повернувся → перевірка не відновлюється сама", async ({ page }) => {
    const { asked, held } = await mockChecks(page, { 7: "held" });
    await open(page);
    await checkAll(page).click();
    await expect(row(page, "Toloka")).toContainText("Перевіряємо");
    await sectionLink(page, "Ліміти завантажень").click();
    held[7]?.release();
    await sectionLink(page, "Трекери").click();
    await expect(row(page, "Toloka")).toBeVisible();
    await expect(checkAll(page)).toBeEnabled();
    await page.waitForTimeout(300);
    expect(asked).toEqual([7]);
  });
});
