import type { Page } from "@playwright/test";

import type { TitleCard } from "../../src/title/types";
import { stopClock } from "./support/page";
import { overflow, season, seasonKey, seasonKeys, SIZES, tvCard } from "./support/series";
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
    await expect(seasonKey(page, 2)).toHaveAttribute("aria-pressed", "true");
    await expect(seasonKey(page, 1)).toHaveAttribute("aria-pressed", "false");
    await expect(seasonKey(page, 3)).toHaveAttribute("aria-pressed", "false");
    await expect(playLink(page)).toHaveAttribute("href", "http://jellyfin.test/rel2");
  });

  test("нічого не дивилися → найновіший наявний сезон", async ({ page }) => {
    await opened(page, tvCard([season(2), season(5), season(1)]));
    await expect(seasonKey(page, 5)).toHaveAttribute("aria-pressed", "true");
    await expect(playLink(page)).toHaveAttribute("href", "http://jellyfin.test/rel5");
  });

  test("дивилися сезон, якого нема в колекції → найновіший наявний", async ({ page }) => {
    const card = tvCard([season(1), season(2)], { last_played: { at: "2026-03-02T12:00:00Z", season: 4, episode: 1 } });
    await opened(page, card);
    await expect(seasonKey(page, 2)).toHaveAttribute("aria-pressed", "true");
    await expect(seasonKey(page, 4)).toHaveCount(0);
  });

  test("показано лише сезони з колекції: кнопка кожного має назву «Сезон N»", async ({ page }) => {
    await opened(page, tvCard([season(1), season(3)], { seasons: 8 }));
    await expect(seasonKeys(page).getByRole("button")).toHaveText(["01", "03"]);
    await expect(seasonKey(page, 1)).toBeVisible();
    await expect(seasonKey(page, 2)).toHaveCount(0);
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

    await seasonKey(page, 1).click();
    await expect(seasonKey(page, 1)).toHaveAttribute("aria-pressed", "true");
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
    await seasonKey(page, 1).click();
    await nextPoll(page);
    await expect(seasonKey(page, 1)).toHaveAttribute("aria-pressed", "true");
    await expect(exact(page, "6 із 8 серій")).toBeVisible();
  });

  test("вибраний сезон зник із колекції → відкрито найновіший наявний", async ({ page }) => {
    await stopClock(page);
    let card = two();
    await opened(page, card, () => card);
    await seasonKey(page, 1).click();
    card = tvCard([season(2, { have: 8, total: 8, can_watch: false, reason: "complete" })]);
    await nextPoll(page);
    await expect(seasonKey(page, 1)).toHaveCount(0);
    await expect(seasonKey(page, 2)).toHaveAttribute("aria-pressed", "true");
    await expect(exact(page, "Усі серії доступні")).toBeVisible();
  });

  test("нотатка спільна: незбережений текст лишається при зміні сезону", async ({ page }) => {
    const card = two();
    await mockNote(page, card);
    await opened(page, card);
    const note = page.getByRole("textbox", { name: "Спільна нотатка" });
    await note.fill("Дивитися разом");
    await seasonKey(page, 1).click();
    await expect(note).toHaveValue("Дивитися разом");
    await seasonKey(page, 2).click();
    await expect(note).toHaveValue("Дивитися разом");
  });

  test("нотатка записується до тайтла, а не до сезону: однаковий запит з будь-якого сезону", async ({ page }) => {
    const card = tvCard([season(1), season(2)], { note: { text: "Стара", revision: 3 } });
    const { puts } = await mockNote(page, card);
    await opened(page, card);
    await seasonKey(page, 1).click();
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
    await expect(seasonKeys(page).getByRole("button")).toHaveCount(2);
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


test.describe("картка серіалу: розкладка й клавіатура", () => {
  const many = () =>
    tvCard(Array.from({ length: 14 }, (_, index) => season(index + 1, { have: 6, total: 8 })), {
      title: "Дуже довга назва серіалу, що тягнеться через увесь екран і ще трохи далі, щоб перевірити перенос рядків у картці",
    });

  for (const size of SIZES) {
    test(`${size.name}: чотирнадцять сезонів без горизонтального прокручування, усі кнопки в межах картки`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await opened(page, many());
      await expect(seasonKeys(page).getByRole("button")).toHaveCount(14);
      const spill = await overflow(page);
      expect(spill.page).toBeLessThanOrEqual(0);
      expect(spill.card).toBeLessThanOrEqual(0);
      const outside = await page.evaluate(() => {
        const main = document.querySelector(".title-main")?.getBoundingClientRect();
        if (main === undefined) return ["нема .title-main"];
        return [...document.querySelectorAll('[aria-label="Сезони"] button')]
          .filter((button) => button.getBoundingClientRect().right > main.right + 1)
          .map((button) => button.getAttribute("aria-label") ?? "");
      });
      expect(outside).toEqual([]);
    });
  }

  test("сезони перемикаються клавіатурою, фокус видно й він лишається на кнопці", async ({ page }) => {
    await opened(page, tvCard([season(1, { have: 6, total: 8 }), season(2, { have: 8, total: 8, can_watch: false, reason: "complete" })]));
    await seasonKey(page, 1).focus();
    const outline = await seasonKey(page, 1).evaluate((element) => {
      const style = getComputedStyle(element);
      return style.outlineStyle === "none" || style.outlineWidth === "0px" ? "none" : "visible";
    });
    expect(outline).toBe("visible");
    await page.keyboard.press("Enter");
    await expect(seasonKey(page, 1)).toHaveAttribute("aria-pressed", "true");
    await expect(exact(page, "6 із 8 серій")).toBeVisible();
    await expect(seasonKey(page, 1)).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(seasonKey(page, 2)).toBeFocused();
    await page.keyboard.press("Space");
    await expect(seasonKey(page, 2)).toHaveAttribute("aria-pressed", "true");
    await expect(exact(page, "Усі серії доступні")).toBeVisible();
  });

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
    for (const wanted of ["Сезон 1", "Сезон 2", "Стежити", "TMDB", "Відтворити"]) {
      const at = names.findIndex((name, index) => index >= from && name.startsWith(wanted));
      expect(at, `${wanted} серед ${names.join(" | ")}`).toBeGreaterThanOrEqual(0);
      from = at + 1;
    }
  });

});
