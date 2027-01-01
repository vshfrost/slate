import type { Page } from "@playwright/test";

import type { TitleCard } from "../../src/title/types";
import { stopClock } from "./support/page";
import { openGrid, pickSeason, season, seasonCell, seasonKeys, seasonToggle, tvCard } from "./support/series";
import { expect, test } from "./support/test";
import { mockNote, nextPoll, openTitle, ready } from "./support/title";

const exact = (page: Page, text: string) => page.getByText(text, { exact: true });
const playLink = (page: Page) => page.getByRole("link", { name: "Відтворити", exact: true });
const opened = (page: Page, card: TitleCard, current?: () => TitleCard) =>
  openTitle(page, card, current, (release) => ({ json: ready({ url: `http://jellyfin.test/${release}` }) }));

test.describe("картка серіалу: який сезон відкрито", () => {
  test("дивилися сезон 2 з трьох → відкрито другий", async ({ page }) => {
    const card = tvCard([season(1), season(3), season(2)], { last_played: { at: "2026-03-02T12:00:00Z", season: 2, episode: 4 } });
    await opened(page, card);
    await expect(seasonToggle(page)).toHaveText("Сезон 2");
    await expect(seasonToggle(page)).not.toHaveText("Сезон 1");
    await expect(seasonToggle(page)).not.toHaveText("Сезон 3");
    await expect(playLink(page)).toHaveAttribute("href", "http://jellyfin.test/rel2");
  });

  test("нічого не дивилися → найновіший наявний сезон", async ({ page }) => {
    await opened(page, tvCard([season(2), season(5), season(1)]));
    await expect(seasonToggle(page)).toHaveText("Сезон 5");
    await expect(playLink(page)).toHaveAttribute("href", "http://jellyfin.test/rel5");
  });

  test("дивилися сезон, якого нема в колекції → найновіший наявний", async ({ page }) => {
    const card = tvCard([season(1), season(2)], { last_played: { at: "2026-03-02T12:00:00Z", season: 4, episode: 1 } });
    await opened(page, card);
    await expect(seasonToggle(page)).toHaveText("Сезон 2");
    await openGrid(page);
    await expect(seasonCell(page, 4)).toHaveCount(0);
  });

  test("показано лише сезони з колекції: у сітці «01» і «03», сезону 2 нема", async ({ page }) => {
    await opened(page, tvCard([season(1), season(3)], { seasons: 8 }));
    await openGrid(page);
    await expect(seasonKeys(page).locator("[data-season]")).toHaveText(["01", "03"]);
    await expect(seasonCell(page, 2)).toHaveCount(0);
  });

});

test.describe("картка серіалу: перемикання сезону", () => {
  const two = () =>
    tvCard([
      season(1, { have: 6, total: 8, watching: true, can_watch: false }, { quality: "1080p" }),
      season(2, { have: 8, total: 8, can_watch: false, reason: "complete" }, { quality: "2160p" }),
    ]);

  test("інший сезон → змінюються роздача, «Файл», серії й стеження", async ({ page }) => {
    await opened(page, two());
    // Відкрито сезон 2: усі серії є, стеження нема.
    await expect(exact(page, "Усі серії доступні")).toBeVisible();
    await expect(playLink(page)).toHaveAttribute("href", "http://jellyfin.test/rel2");
    await page.getByRole("tab", { name: "Файл" }).click();
    await expect(page.getByText("Трекер 2 ·")).toBeVisible();
    await expect(page.getByRole("button", { name: "Припинити стеження" })).toHaveCount(0);

    await pickSeason(page, 1);
    await expect(seasonToggle(page)).toHaveText("Сезон 1");
    await expect(exact(page, "6 із 8 серій")).toBeVisible();
    await expect(exact(page, "Усі серії доступні")).toHaveCount(0);
    await expect(playLink(page)).toHaveAttribute("href", "http://jellyfin.test/rel1");
    await expect(page.getByText("Трекер 1 ·")).toBeVisible();
    await expect(page.getByText("Трекер 2 ·")).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Припинити стеження", exact: true })).toBeVisible();
  });

  test("вибраний сезон лишається вибраним після фонового оновлення", async ({ page }) => {
    await stopClock(page);
    await opened(page, two());
    await pickSeason(page, 1);
    await nextPoll(page);
    await expect(seasonToggle(page)).toHaveText("Сезон 1");
    await expect(exact(page, "6 із 8 серій")).toBeVisible();
  });

  test("вибраний сезон зник із колекції → відкрито найновіший наявний", async ({ page }) => {
    await stopClock(page);
    let card = two();
    await opened(page, card, () => card);
    await pickSeason(page, 1);
    card = tvCard([season(2, { have: 8, total: 8, can_watch: false, reason: "complete" })]);
    await nextPoll(page);
    await openGrid(page);
    await expect(seasonCell(page, 1)).toHaveCount(0);
    await expect(seasonToggle(page)).toHaveText("Сезон 2");
    await expect(exact(page, "Усі серії доступні")).toBeVisible();
  });

  test("нотатка спільна: незбережений текст лишається при зміні сезону", async ({ page }) => {
    const card = two();
    await mockNote(page, card);
    await opened(page, card);
    const note = page.getByRole("textbox", { name: "Спільна нотатка" });
    await note.fill("Дивитися разом");
    await pickSeason(page, 1);
    await expect(note).toHaveValue("Дивитися разом");
    await pickSeason(page, 2);
    await expect(note).toHaveValue("Дивитися разом");
  });

  test("нотатка записується до тайтла, а не до сезону: однаковий запит з будь-якого сезону", async ({ page }) => {
    const card = tvCard([season(1), season(2)], { note: { text: "Стара", revision: 3 } });
    const { puts } = await mockNote(page, card);
    await opened(page, card);
    await pickSeason(page, 1);
    await expect(page.getByRole("textbox", { name: "Спільна нотатка" })).toHaveValue("Стара");
    await page.getByRole("textbox", { name: "Спільна нотатка" }).fill("Нова");
    await page.getByRole("button", { name: "Зберегти", exact: true }).click();
    await expect.poll(() => puts).toEqual([{ text: "Нова", revision: 3 }]);
  });
});

test.describe("картка серіалу: одна активна роздача сезону", () => {
  test("кілька активних роздач одного сезону → показано одну, вибору роздачі нема", async ({ page }) => {
    const first = season(2, {}, { id: "a", hash: "ha", tracker: "Перший", name: "Дюна S02 1080p" });
    const second = season(2, {}, { id: "b", hash: "hb", tracker: "Другий", name: "Дюна S02 2160p" });
    const asked = await opened(page, tvCard([season(1), first, second]));
    await openGrid(page);
    await expect(seasonKeys(page).locator("[data-season]")).toHaveCount(2);
    await expect(page.getByRole("group", { name: "Роздача", exact: true })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Дюна S02 1080p", exact: true })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Дюна S02 2160p", exact: true })).toHaveCount(0);
    await expect(playLink(page)).toHaveCount(1);
    await expect(playLink(page)).toHaveAttribute("href", "http://jellyfin.test/a");
    await page.getByRole("tab", { name: "Файл" }).click();
    await expect(page.getByText("Перший ·")).toBeVisible();
    await expect(page.getByText("Другий ·")).toHaveCount(0);
    expect(asked.length).toBeGreaterThan(0);
  });

  test("замінена роздача сезону не показується разом з активною", async ({ page }) => {
    const old = season(2, {}, { id: "old", hash: "ho", tracker: "Стара", replaced: true });
    await opened(page, tvCard([old, season(2, {}, { id: "new", hash: "hn", tracker: "Нова" })]));
    await expect(playLink(page)).toHaveAttribute("href", "http://jellyfin.test/new");
    await page.getByRole("tab", { name: "Файл" }).click();
    await expect(page.getByText("Нова ·")).toBeVisible();
    await expect(page.getByText("Стара ·")).toHaveCount(0);
  });
});

test.describe("картка серіалу: кількість серій", () => {
  const cases = [
    { name: "6 із 8", series: { have: 6, total: 8 }, text: "6 із 8 серій" },
    { name: "усі є", series: { have: 8, total: 8, can_watch: false, reason: "complete" }, text: "Усі серії доступні" },
    { name: "більше, ніж очікували", series: { have: 9, total: 8, can_watch: false, reason: "complete" }, text: "Усі серії доступні" },
    { name: "скільки має бути — невідомо", series: { have: 6, total: null, can_watch: false, reason: "total_unknown" }, text: "Кількість серій невідома" },
  ] as const;
  for (const one of cases) {
    test(`${one.name} → «${one.text}»`, async ({ page }) => {
      await opened(page, tvCard([season(1, one.series)]));
      await expect(exact(page, one.text)).toBeVisible();
      for (const other of cases.filter((c) => c.text !== one.text)) await expect(exact(page, other.text)).toHaveCount(0);
    });
  }


});


test.describe("картка серіалу: порядок Tab", () => {
  test("Tab іде від сезонів до дій: сезони, «Стежити», «TMDB», «Відтворити»", async ({ page }) => {
    await opened(page, tvCard([season(1, { have: 6, total: 8 }), season(2, { have: 6, total: 8 })]));
    // Поки `/play` без відповіді, «Відтворити» — неактивна кнопка, і Tab її минає.
    await expect(playLink(page)).toBeVisible();
    const names: string[] = [];
    for (let i = 0; i < 12; i += 1) {
      await page.keyboard.press("Tab");
      names.push(await page.evaluate(() => (document.activeElement as HTMLElement).getAttribute("aria-label") ?? (document.activeElement as HTMLElement).textContent.trim()));
    }
    let from = 0;
    for (const wanted of ["Попередній сезон", "Сезон 2", "Стежити", "TMDB", "Відтворити"]) {
      const at = names.findIndex((name, index) => index >= from && name.startsWith(wanted));
      expect(at, `${wanted} серед ${names.join(" | ")}`).toBeGreaterThanOrEqual(0);
      from = at + 1;
    }
  });

});
