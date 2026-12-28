import type { Page } from "@playwright/test";

import { expect, mockGet, mockSend, test } from "./support/test";
import { cardOf, openTitle } from "./support/title";

const other = (page: Page) => page.getByRole("button", { name: "Інша роздача", exact: true });
const find = (page: Page) => page.getByRole("button", { name: "Знайти роздачу", exact: true });
const warning = (page: Page) => page.getByRole("dialog", { name: "Інша роздача" });

// Пошук, який запускає картка, і адреса, на яку вона веде.
async function searches(page: Page) {
  await mockGet(page, "/board/searches/s1", { status: 404, json: { code: "not_found", message: "нема" } });
  return mockSend(page, "POST", "/board/searches", { json: { id: "s1" } });
}

test.describe("картка: «Інша роздача»", () => {
  test("є роздача → «Інша роздача», а «Знайти роздачу» нема", async ({ page }) => {
    await openTitle(page, cardOf());
    await expect(other(page)).toBeVisible();
    await expect(find(page)).toHaveCount(0);
  });

  test("натискання лише питає: «Замінить поточну версію на телевізорі», пошуку ще нема", async ({ page }) => {
    const sent = await searches(page);
    await openTitle(page, cardOf());
    await other(page).click();
    await expect(warning(page).getByText(/Замінить поточну версію на телевізорі/)).toBeVisible();
    expect(sent).toHaveLength(0);
  });

  test("«Скасувати» закриває питання без пошуку", async ({ page }) => {
    const sent = await searches(page);
    await openTitle(page, cardOf());
    await other(page).click();
    await warning(page).getByRole("button", { name: "Скасувати", exact: true }).click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    expect(sent).toHaveLength(0);
  });

  test("«Шукати» → пошук за цим тайтлом і перехід на його сторінку", async ({ page }) => {
    const sent = await searches(page);
    await openTitle(page, cardOf({ info_url: "https://www.themoviedb.org/movie/438631?language=uk-UA" }));
    await other(page).click();
    await warning(page).getByRole("button", { name: "Шукати", exact: true }).click();
    await expect(page).toHaveURL(/\/search\/s1$/);
    expect(sent).toHaveLength(1);
    expect(sent[0]?.postDataJSON()).toEqual({ query: "Дюна", tmdb_id: 438631, kind: "movie" });
  });

  test("серіал → пошук за серіалом", async ({ page }) => {
    const sent = await searches(page);
    await openTitle(page, cardOf({ kind: "tv", info_url: "https://www.themoviedb.org/tv/1399?language=uk-UA" }));
    await other(page).click();
    await warning(page).getByRole("button", { name: "Шукати", exact: true }).click();
    await expect(page).toHaveURL(/\/search\/s1$/);
    expect(sent[0]?.postDataJSON()).toEqual({ query: "Дюна", tmdb_id: 1399, kind: "tv" });
  });

  test("id твору нема → пошук за назвою", async ({ page }) => {
    const sent = await searches(page);
    await openTitle(page, cardOf({ kind: null, info_url: "https://www.themoviedb.org/search?query=%D0%94%D1%8E%D0%BD%D0%B0&language=uk-UA" }));
    await other(page).click();
    await warning(page).getByRole("button", { name: "Шукати", exact: true }).click();
    await expect(page).toHaveURL(/\/search\/s1$/);
    expect(sent[0]?.postDataJSON()).toEqual({ query: "Дюна" });
  });
});

test.describe("картка: «Знайти роздачу»", () => {
  const history = () => cardOf({ origin: "watched", available: false, watched: true, releases: [], history: [] });

  test("без роздачі → «Знайти роздачу» одразу шукає, без попередження про заміну", async ({ page }) => {
    const sent = await searches(page);
    await openTitle(page, history());
    await find(page).click();
    await expect(page).toHaveURL(/\/search\/s1$/);
    expect(sent[0]?.postDataJSON()).toEqual({ query: "Дюна", tmdb_id: 438631, kind: "movie" });
  });

  test("збій запуску пошуку → причина, картка лишається", async ({ page }) => {
    await mockSend(page, "POST", "/board/searches", { status: 503, json: { code: "unavailable", message: "Prowlarr не відповідає" } });
    await openTitle(page, history());
    await find(page).click();
    await expect(page.getByRole("alert")).toContainText("Prowlarr не відповідає");
    await expect(page.getByRole("heading", { level: 1, name: "Дюна" })).toBeVisible();
  });
});
