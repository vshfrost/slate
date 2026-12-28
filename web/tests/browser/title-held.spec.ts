import type { Page } from "@playwright/test";

import type { TitleCard } from "../../src/title/types";
import { mockAccount } from "./support/account";
import { season, seasonKeys, tvCard } from "./support/series";
import { expect, test } from "./support/test";
import { cardOf, full, openTitle, ready } from "./support/title";

// Ці тести проходили вже на червоній точці: вони стережуть поведінку, яка була до картки SL-195, і не мали б зламатися.
const NEXT = "2026-12-29T09:00:00+02:00";
const exact = (page: Page, text: string) => page.getByText(text, { exact: true });
const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });
const playLink = (page: Page) => page.getByRole("link", { name: "Відтворити", exact: true });
const opened = (page: Page, card: TitleCard) => openTitle(page, card, () => card, (release) => ({ json: ready({ url: `http://jellyfin.test/${release}` }) }));
const incomplete = (patch = {}) => tvCard([season(1, { have: 6, total: 8, ...patch })]);
const following = (patch = {}) => tvCard([season(1, { have: 6, total: 8, watching: true, can_watch: false, ...patch })]);

test.describe("картка серіалу: те, що вже трималося", () => {
  test("фільм → сезонів нема", async ({ page }) => {
    await opened(page, cardOf());
    await expect(seasonKeys(page)).toHaveCount(0);
  });

  test("нові серії позначені числом", async ({ page }) => {
    await opened(page, tvCard([season(1, { have: 6, total: 8, new: 2 })]));
    await expect(exact(page, "Нових серій: 2")).toBeVisible();
  });

  test("роздача без даних про серії → сезонів і кількості нема, сама роздача є", async ({ page }) => {
    await opened(page, tvCard([full({ id: "x", hash: "hx", series: null })]));
    await expect(seasonKeys(page)).toHaveCount(0);
    await expect(page.getByText(/ із \d+ серій|Усі серії доступні|Кількість серій невідома/)).toHaveCount(0);
    await expect(playLink(page)).toHaveAttribute("href", "http://jellyfin.test/x");
  });

  test("кнопки й посилання серіалу мають назви", async ({ page }) => {
    await opened(page, tvCard([season(1, { have: 6, total: 8, watching: true, can_watch: false }), season(2)]));
    const unnamed = await page.evaluate(() =>
      [...document.querySelectorAll(".title-card button, .title-card a")]
        .filter((element) => (element.getAttribute("aria-label") ?? element.textContent).trim() === "")
        .map((element) => element.outerHTML),
    );
    expect(unnamed).toEqual([]);
  });

  test("повний сезон → кнопок стеження нема", async ({ page }) => {
    await openTitle(page, incomplete({ have: 8, can_watch: false, reason: "complete" }));
    await expect(button(page, "Стежити")).toHaveCount(0);
    await expect(button(page, "Припинити стеження")).toHaveCount(0);
  });

  test("без стеження → про перевірки нічого", async ({ page }) => {
    await mockAccount(page, { next_checks: { waitlist: NEXT, series: NEXT } });
    await openTitle(page, incomplete());
    await expect(page.getByText(/Наступна перевірка|Перевірки призупинено|Час наступної/)).toHaveCount(0);
  });

  test("нові серії при стеженні позначені числом", async ({ page }) => {
    await openTitle(page, following({ new: 2 }));
    await expect(exact(page, "Нових серій: 2")).toBeVisible();
  });

  test("свіжа роздача → позначки нема", async ({ page }) => {
    await openTitle(page, following());
    await expect(page.getByText(/Роздача застаріла/)).toHaveCount(0);
  });
});

test.describe("картка серіалу: нема роздач", () => {
  test("роздач нема → сезонів не показано, є «Знайти роздачу»", async ({ page }) => {
    await opened(page, tvCard([], { available: false, watched: true, last_played: { at: "2026-03-02T12:00:00Z", season: 1, episode: 4 } }));
    await expect(seasonKeys(page)).toHaveCount(0);
    await expect(page.getByRole("button", { name: /^Сезон \d+$/ })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Знайти роздачу", exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Стежити", exact: true })).toHaveCount(0);
  });
});
