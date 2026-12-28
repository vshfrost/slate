import type { Page } from "@playwright/test";

import type { SeriesState } from "../../src/title/types";
import { spyWrites, stopClock } from "./support/page";
import { expect, mockSend, test } from "./support/test";
import { cardOf, full, nextPoll, openTitle } from "./support/title";
import { item, mockWall, wallLinks } from "./support/wall";

const UNWATCH = "/board/releases/aa11/unwatch";

const state = (patch: Partial<SeriesState> = {}): SeriesState => ({ season: 1, have: 5, total: 10, new: 0, stale: false, ...patch });
const watched = () => cardOf({ releases: [full({ hash: "aa11", series: state() })] });

const exact = (page: Page, text: string) => page.getByText(text, { exact: true });
const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });
const question = (page: Page) => page.getByRole("dialog", { name: "Перестати стежити?" });
const confirm = (page: Page) => question(page).getByRole("button", { name: "Перестати стежити", exact: true });

test.describe("картка серіалу: ще виходить", () => {
  test("серіал триває → у стані «Ще виходить»", async ({ page }) => {
    await openTitle(page, cardOf({ running: true }));
    await expect(page.getByRole("group", { name: "Стан" }).getByText("Ще виходить", { exact: true })).toBeVisible();
  });

  test("завершений чи невідомо → без позначки", async ({ page }) => {
    await openTitle(page, cardOf({ running: false }));
    await expect(page.getByText("Ще виходить")).toHaveCount(0);
  });

  test("на стіні позначки «ще виходить» нема", async ({ page }) => {
    await mockWall(page, [item(1, { id: "t1", title: "Дюна" })]);
    await page.goto("/");
    await expect(wallLinks(page)).toHaveAccessibleName("Дюна");
    await expect(page.getByText("Ще виходить")).toHaveCount(0);
  });
});

test.describe("картка серіалу: стан сезону", () => {
  test("неповний серіал → «5 з 10»", async ({ page }) => {
    await openTitle(page, cardOf({ releases: [full({ series: state() })] }));
    await expect(exact(page, "5 з 10")).toBeVisible();
  });

  test("нові серії позначені числом", async ({ page }) => {
    await openTitle(page, cardOf({ releases: [full({ series: state({ new: 2 }) })] }));
    await expect(exact(page, "Нових серій: 2")).toBeVisible();
  });

  test("роздача, що не оновлюється, позначена", async ({ page }) => {
    await openTitle(page, cardOf({ releases: [full({ series: state({ stale: true }) })] }));
    await expect(exact(page, "Роздача не оновлюється")).toBeVisible();
  });

  test("без нових серій і зі свіжою роздачею — лише «5 з 10»", async ({ page }) => {
    await openTitle(page, cardOf({ releases: [full({ series: state() })] }));
    await expect(exact(page, "5 з 10")).toBeVisible();
    await expect(page.getByText(/Нових серій/)).toHaveCount(0);
    await expect(exact(page, "Роздача не оновлюється")).toHaveCount(0);
  });

  test("роздача без стеження → стану серіалу й кнопки нема", async ({ page }) => {
    await openTitle(page, cardOf());
    await expect(page.getByText(/ з /)).toHaveCount(0);
    await expect(button(page, "Перестати стежити")).toHaveCount(0);
  });

  test("кілька сезонів → стан показано для вибраного", async ({ page }) => {
    await openTitle(
      page,
      cardOf({
        kind: "tv",
        releases: [
          full({ id: "n", name: "Рік S02", hash: "n2", series: state({ season: 2, have: 3, total: 8 }) }),
          full({ id: "o", name: "Рік S01", hash: "o1", series: state({ season: 1, have: 10, total: 10 }) }),
        ],
      }),
    );
    await expect(exact(page, "3 з 8")).toBeVisible();
    await button(page, "Рік S01").click();
    await expect(exact(page, "10 з 10")).toBeVisible();
    await expect(exact(page, "3 з 8")).toHaveCount(0);
  });
});

test.describe("картка серіалу: «Перестати стежити»", () => {
  test("натискання лише питає, нічого не змінює", async ({ page }) => {
    const sent = await spyWrites(page);
    await openTitle(page, watched());
    await button(page, "Перестати стежити").click();
    await expect(question(page).getByText(/Торент лишиться/)).toBeVisible();
    expect(await sent()).toEqual([]);
  });

  test("«Скасувати» закриває вікно без запиту", async ({ page }) => {
    const sent = await spyWrites(page);
    await openTitle(page, watched());
    await button(page, "Перестати стежити").click();
    await question(page).getByRole("button", { name: "Скасувати" }).click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    expect(await sent()).toEqual([]);
    await expect(exact(page, "5 з 10")).toBeVisible();
  });

  test("підтвердження знімає стеження, і стан серіалу зникає", async ({ page }) => {
    // Годинник стоїть: картку перечитує сама дія, а не фонове оновлення.
    await stopClock(page);
    const sent = await spyWrites(page);
    let card = watched();
    await mockSend(page, "POST", UNWATCH, () => {
      card = cardOf({ releases: [full({ hash: "aa11", series: null })] });
      return { status: 204 };
    });
    const reads = await openTitle(page, card, () => card);
    await button(page, "Перестати стежити").click();
    await confirm(page).click();
    await expect(exact(page, "5 з 10")).toHaveCount(0);
    await expect(page.getByRole("dialog")).toHaveCount(0);
    expect(await sent()).toEqual([{ method: "POST", path: UNWATCH, body: null }]);
    expect(reads).toHaveLength(2);
  });

  test("вибрану роздачу прибрали, поки питання відкрите → вікно зникає, інший сезон не знімається", async ({ page }) => {
    await stopClock(page);
    const sent = await spyWrites(page);
    const other = full({ id: "n", name: "Рік S02", hash: "n2", series: state({ season: 2, have: 3, total: 8 }) });
    let card = cardOf({ kind: "tv", releases: [other, full({ id: "o", name: "Рік S01", hash: "o1", series: state() })] });
    await openTitle(page, card, () => card);
    await button(page, "Рік S01").click();
    await button(page, "Перестати стежити").click();
    await expect(question(page)).toBeVisible();
    // Борда сама перечитує картку: вибраної роздачі вже нема, на її місці інший сезон.
    card = cardOf({ kind: "tv", releases: [other] });
    await nextPoll(page);
    await expect(exact(page, "3 з 8")).toBeVisible();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    expect(await sent()).toEqual([]);
  });

  test("збій сервера → сказано, стан лишається", async ({ page }) => {
    await mockSend(page, "POST", UNWATCH, { status: 503, json: { code: "unavailable", message: "Не вдалося" } });
    await openTitle(page, watched());
    await button(page, "Перестати стежити").click();
    await confirm(page).click();
    await expect(page.getByRole("alert")).toHaveText("Не вдалося");
    await expect(exact(page, "5 з 10")).toBeVisible();
  });
});

test.describe("картка: переглянуте", () => {
  test("додивлений фільм → дата", async ({ page }) => {
    await openTitle(page, cardOf({ watched: true, last_played: { at: "2026-03-02T12:00:00Z", season: null, episode: null } }));
    await expect(exact(page, "Переглянуто 02.03.2026")).toBeVisible();
  });

  test("додивлений серіал → дата, сезон і остання серія", async ({ page }) => {
    await openTitle(page, cardOf({ watched: true, last_played: { at: "2026-03-02T12:00:00Z", season: 1, episode: 4 } }));
    await expect(exact(page, "Переглянуто 02.03.2026 · сезон 1, серія 4")).toBeVisible();
  });

  test("нічого не переглянуто → рядка нема", async ({ page }) => {
    await openTitle(page, cardOf());
    await expect(page.getByText(/^Переглянуто /)).toHaveCount(0);
  });
});
