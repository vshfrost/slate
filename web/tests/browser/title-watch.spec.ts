import type { Page } from "@playwright/test";

import type { SeriesState, TitleCard } from "../../src/title/types";
import { mockAccount } from "./support/account";
import { spyWrites, stopClock } from "./support/page";
import { overflow, season, seasonKey, SIZES, tvCard } from "./support/series";
import { expect, mockSend, test } from "./support/test";
import { openTitle } from "./support/title";

const WATCH = "/board/releases/hash1/watch";
const UNWATCH = "/board/releases/hash1/unwatch";
const NEXT = "2026-12-29T09:00:00+02:00";

const exact = (page: Page, text: string) => page.getByText(text, { exact: true });
const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });
const question = (page: Page) => page.getByRole("dialog", { name: "Припинити стеження?" });

const incomplete = (patch: Partial<SeriesState> = {}): TitleCard => tvCard([season(1, { have: 6, total: 8, ...patch })]);
const following = (patch: Partial<SeriesState> = {}): TitleCard => incomplete({ watching: true, can_watch: false, ...patch });

test.describe("стеження: «Стежити» й «Припинити стеження»", () => {
  test("неповний сезон без стеження → «Стежити», «Припинити стеження» нема", async ({ page }) => {
    await openTitle(page, incomplete());
    await expect(button(page, "Стежити")).toBeEnabled();
    await expect(button(page, "Припинити стеження")).toHaveCount(0);
  });


  test("«Стежити» вмикає стеження: запит за hash сезону, далі «Припинити стеження»", async ({ page }) => {
    await stopClock(page);
    const sent = await spyWrites(page);
    let card = incomplete();
    await mockSend(page, "POST", WATCH, () => {
      card = following();
      return { status: 204 };
    });
    const reads = await openTitle(page, card, () => card);
    await button(page, "Стежити").click();
    await expect(button(page, "Припинити стеження")).toBeVisible();
    await expect(button(page, "Стежити")).toHaveCount(0);
    expect(await sent()).toEqual([{ method: "POST", path: WATCH, body: null }]);
    expect(reads).toHaveLength(2);
  });

  test("сервер не дозволив → причина від сервера, «Стежити» лишається", async ({ page }) => {
    await mockSend(page, "POST", WATCH, { status: 409, json: { code: "series_complete", message: "Усі серії сезону вже є" } });
    await openTitle(page, incomplete());
    await button(page, "Стежити").click();
    await expect(page.getByRole("alert")).toHaveText("Усі серії сезону вже є");
    await expect(button(page, "Стежити")).toBeEnabled();
  });

  test("зі стеженням → кнопка-значок «Припинити стеження» з назвою; натискання лише питає", async ({ page }) => {
    const sent = await spyWrites(page);
    await openTitle(page, following());
    await expect(button(page, "Припинити стеження")).toBeVisible();
    await expect(button(page, "Припинити стеження").getByText("Припинити стеження")).toHaveCount(0);
    await button(page, "Припинити стеження").click();
    await expect(question(page).getByText(/Доступні серії залишаться/)).toBeVisible();
    await expect(question(page).getByText(/Сезон 1/)).toBeVisible();
    expect(await sent()).toEqual([]);
  });

  test("«Скасувати» закриває питання без запиту, стеження лишається", async ({ page }) => {
    const sent = await spyWrites(page);
    await openTitle(page, following());
    await button(page, "Припинити стеження").click();
    await question(page).getByRole("button", { name: "Скасувати" }).click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await expect(button(page, "Припинити стеження")).toBeVisible();
    expect(await sent()).toEqual([]);
  });

  test("підтвердження вимикає стеження: запит, далі «Стежити», серії лишаються", async ({ page }) => {
    await stopClock(page);
    const sent = await spyWrites(page);
    let card = following();
    await mockSend(page, "POST", UNWATCH, () => {
      card = incomplete();
      return { status: 204 };
    });
    const reads = await openTitle(page, card, () => card);
    await button(page, "Припинити стеження").click();
    await question(page).getByRole("button", { name: "Припинити стеження", exact: true }).click();
    await expect(button(page, "Стежити")).toBeVisible();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await expect(exact(page, "6 із 8 серій")).toBeVisible();
    expect(await sent()).toEqual([{ method: "POST", path: UNWATCH, body: null }]);
    expect(reads).toHaveLength(2);
  });

  test("збій вимкнення → сказано, стеження лишається", async ({ page }) => {
    await mockSend(page, "POST", UNWATCH, { status: 503, json: { code: "unavailable", message: "Не вдалося" } });
    await openTitle(page, following());
    await button(page, "Припинити стеження").click();
    await question(page).getByRole("button", { name: "Припинити стеження", exact: true }).click();
    await expect(question(page).getByRole("alert")).toHaveText("Не вдалося");
    await expect(button(page, "Припинити стеження").first()).toBeVisible();
  });

  test("стеження одне на сезон: інший сезон має своє", async ({ page }) => {
    await openTitle(page, tvCard([season(1, { have: 6, total: 8, watching: true, can_watch: false }), season(2, { have: 3, total: 10 })]));
    await expect(seasonKey(page, 2)).toHaveAttribute("aria-pressed", "true");
    await expect(button(page, "Стежити")).toBeVisible();
    await seasonKey(page, 1).click();
    await expect(button(page, "Припинити стеження")).toBeVisible();
    await expect(button(page, "Стежити")).toHaveCount(0);
  });

  test("зміна сезону, поки питання відкрите → питання зникає без запиту, інший сезон не знімається", async ({ page }) => {
    const sent = await spyWrites(page);
    await openTitle(page, tvCard([season(1, { have: 6, total: 8, watching: true, can_watch: false }), season(2, { have: 3, total: 10, watching: true, can_watch: false })]));
    await seasonKey(page, 1).click();
    await button(page, "Припинити стеження").click();
    await expect(question(page)).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await seasonKey(page, 2).click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    expect(await sent()).toEqual([]);
  });
});

test.describe("стеження: роздача не оновлюється", () => {
  const reasons = [
    { reason: "magnet", text: "Роздача додана як magnet: з нього нових серій не підтягнути" },
    { reason: "own_torrent", text: "Роздача додана власним .torrent: з нього нових серій не підтягнути" },
    { reason: "no_link", text: "Не збережено посилання на роздачу: стежити нема за чим" },
    { reason: "total_unknown", text: "Невідомо, скільки серій має бути: стежити нема за чим" },
    { reason: "replaced", text: "Стеження вимкнено: нова роздача цього сезону не оновлюється" },
  ] as const;
  for (const one of reasons) {
    test(`${one.reason} → «Стежити» недоступне, причина видна й пов'язана з кнопкою`, async ({ page }) => {
      const sent = await spyWrites(page);
      await openTitle(page, incomplete({ can_watch: false, reason: one.reason, total: one.reason === "total_unknown" ? null : 8 }));
      const watch = button(page, "Стежити");
      await expect(watch).toBeDisabled();
      await expect(exact(page, one.text)).toBeVisible();
      const described = await watch.getAttribute("aria-describedby");
      expect(described).not.toBeNull();
      await expect(page.locator(`[id="${described ?? ""}"]`)).toHaveText(one.text);
      expect(await sent()).toEqual([]);
    });
  }

  test("невідома причина → загальне пояснення, а не порожнє місце", async ({ page }) => {
    await openTitle(page, incomplete({ can_watch: false, reason: "щось нове" }));
    await expect(button(page, "Стежити")).toBeDisabled();
    await expect(exact(page, "Стежити за цією роздачею не можна")).toBeVisible();
  });
});

test.describe("стеження: перевірки", () => {
  test("стеження активне → час наступної перевірки з кабінету", async ({ page }) => {
    await mockAccount(page, { next_checks: { waitlist: "2026-12-30T10:00:00+02:00", series: NEXT } });
    await openTitle(page, following());
    await expect(exact(page, "Наступна перевірка 29.12 о 09:00")).toBeVisible();
    await expect(exact(page, "Перевірки призупинено")).toHaveCount(0);
  });

  test("кабінет не відповів → «Час наступної перевірки невідомий», стеження працює", async ({ page }) => {
    await openTitle(page, following());
    await expect(exact(page, "Час наступної перевірки невідомий")).toBeVisible();
    await expect(button(page, "Припинити стеження")).toBeVisible();
  });

  test("трекер вимкнено → «Перевірки призупинено», часу нема", async ({ page }) => {
    await mockAccount(page, { next_checks: { waitlist: NEXT, series: NEXT } });
    await openTitle(page, following({ paused: true }));
    await expect(exact(page, "Перевірки призупинено")).toBeVisible();
    await expect(page.getByText(/Наступна перевірка/)).toHaveCount(0);
    await expect(button(page, "Припинити стеження")).toBeVisible();
  });


});

test.describe("стеження: застаріла роздача", () => {
  test("роздача застаріла → позначка; дій з питання «Стежити далі» і «Знайти іншу роздачу» ще нема", async ({ page }) => {
    await openTitle(page, following({ stale: true }));
    await expect(exact(page, "Роздача застаріла: давно не оновлювалась")).toBeVisible();
    await expect(button(page, "Стежити далі")).toHaveCount(0);
    await expect(button(page, "Знайти іншу роздачу")).toHaveCount(0);
  });


  test("позначка є й без стеження", async ({ page }) => {
    await openTitle(page, incomplete({ stale: true }));
    await expect(exact(page, "Роздача застаріла: давно не оновлювалась")).toBeVisible();
  });
});

test.describe("стеження: клавіатура й розкладка", () => {
  const outline = (page: Page) =>
    page.evaluate(() => {
      const style = getComputedStyle(document.activeElement as HTMLElement);
      return style.outlineStyle === "none" || style.outlineWidth === "0px" ? "none" : "visible";
    });

  test("«Стежити» досяжне з клавіатури, фокус видно", async ({ page }) => {
    await openTitle(page, incomplete());
    await button(page, "Стежити").focus();
    expect(await outline(page)).toBe("visible");
  });

  test("«Припинити стеження»: фокус видно, Enter питає, Escape закриває питання без запиту й вертає фокус", async ({ page }) => {
    const sent = await spyWrites(page);
    await openTitle(page, following());
    await button(page, "Припинити стеження").focus();
    expect(await outline(page)).toBe("visible");
    await page.keyboard.press("Enter");
    await expect(question(page)).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await expect(button(page, "Припинити стеження")).toBeFocused();
    expect(await sent()).toEqual([]);
  });

  test("Enter на «Стежити» вмикає стеження", async ({ page }) => {
    await stopClock(page);
    let card = incomplete();
    const sent = await mockSend(page, "POST", WATCH, () => {
      card = following();
      return { status: 204 };
    });
    await openTitle(page, card, () => card);
    await button(page, "Стежити").focus();
    await page.keyboard.press("Enter");
    await expect(button(page, "Припинити стеження")).toBeVisible();
    expect(sent).toHaveLength(1);
  });

  for (const size of SIZES) {
    test(`${size.name}: зі стеженням, часом, позначкою й поясненням — без горизонтального прокручування`, async ({ page }) => {
      await page.setViewportSize({ width: size.width, height: size.height });
      await mockAccount(page, { next_checks: { waitlist: NEXT, series: NEXT } });
      const watched = season(1, { have: 6, total: 8, watching: true, can_watch: false, stale: true, new: 2 });
      // Сезон 1 дивилися останнім: відкрито його, а сезон 2 з поясненням — після перемикання.
      await openTitle(page, tvCard([watched, season(2, { can_watch: false, reason: "own_torrent" })], { last_played: { at: "2026-03-02T12:00:00Z", season: 1, episode: 2 } }));
      await expect(exact(page, "Наступна перевірка 29.12 о 09:00")).toBeVisible();
      let spill = await overflow(page);
      expect(spill.page).toBeLessThanOrEqual(0);
      expect(spill.card).toBeLessThanOrEqual(0);
      await seasonKey(page, 2).click();
      await expect(button(page, "Стежити")).toBeDisabled();
      spill = await overflow(page);
      expect(spill.page).toBeLessThanOrEqual(0);
      expect(spill.card).toBeLessThanOrEqual(0);
    });
  }
});
