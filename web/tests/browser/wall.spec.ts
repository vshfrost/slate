import { expect, test } from "./support/test";
import { item, mockWall, wallLinks, wallPart } from "./support/wall";

test("заголовок розділу є, тайтли — посиланнями на картку в порядку відповіді", async ({ page }) => {
  await mockWall(page, [item(1, { title: "Дюна", id: "a1" }), item(2, { title: "Матриця", id: "b2" })]);
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1, name: "Тайтли" })).toBeAttached();
  const links = wallLinks(page);
  await expect(links).toHaveCount(2);
  await expect(links.nth(0)).toHaveAttribute("href", "/title/a1");
  await expect(links.nth(0)).toHaveAccessibleName("Дюна");
  await expect(links.nth(1)).toHaveAttribute("href", "/title/b2");
  await expect(links.nth(1)).toHaveAccessibleName("Матриця");
});

test("перша частина — 48 тайтлів: limit=48 і offset=0", async ({ page }) => {
  const requests = await mockWall(page, [item(1)]);
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(1);
  expect(requests[0]?.searchParams.get("limit")).toBe("48");
  expect(requests[0]?.searchParams.get("offset")).toBe("0");
});

test("постер береться з адреси відповіді й не дублює назву для читача екрана", async ({ page }) => {
  await mockWall(page, [item(1, { title: "Дюна", poster: "/works/d/poster?size=small" })]);
  await page.goto("/");
  const poster = wallLinks(page).locator("img");
  await expect(poster).toHaveAttribute("src", "/works/d/poster?size=small");
  await expect(poster).toHaveAttribute("alt", "");
});

test("постера нема → заглушка «Без постера» і назва в тексті картки", async ({ page }) => {
  await mockWall(page, [item(1, { title: "Дюна", poster: null })]);
  await page.goto("/");
  const link = wallLinks(page);
  await expect(link.getByRole("img", { name: "Без постера" })).toBeVisible();
  await expect(link.getByText("Дюна", { exact: true })).toBeAttached();
});

test("порожня стіна → «Тут поки нічого немає»", async ({ page }) => {
  await mockWall(page, []);
  await page.goto("/");
  await expect(page.getByRole("status")).toHaveText("Тут поки нічого немає");
  await expect(page.getByRole("heading", { level: 1, name: "Тайтли" })).toBeAttached();
});

test("значки: доступно, скачується з відсотком і переглянуто — одночасно, з текстом для читача екрана", async ({ page }) => {
  await mockWall(page, [item(1, { title: "Дюна", available: true, downloading: 42, watched: true })]);
  await page.goto("/");
  const link = wallLinks(page);
  await expect(link.getByRole("img", { name: "Доступно" })).toBeVisible();
  await expect(link.getByRole("img", { name: "Скачується, 42%" })).toBeVisible();
  await expect(link.getByRole("img", { name: "Переглянуто" })).toBeVisible();
  await expect(link).toHaveAccessibleName(/Скачується, 42%/);
});

test("лише переглянуто → лише один значок", async ({ page }) => {
  await mockWall(page, [item(1, { watched: true })]);
  await page.goto("/");
  const badges = wallLinks(page).getByRole("img");
  await expect(badges).toHaveCount(1);
  await expect(badges).toHaveAccessibleName("Переглянуто");
});

test("без стану → без значків", async ({ page }) => {
  await mockWall(page, [item(1)]);
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(1);
  await expect(wallLinks(page).getByRole("img")).toHaveCount(0);
});

test("«ще виходить» на стіні не показується: значків листа очікування нема", async ({ page }) => {
  await mockWall(page, [item(1, { available: true, downloading: 10, watched: true })]);
  await page.goto("/");
  await expect(wallLinks(page)).toHaveCount(1);
  for (const name of ["Ще чекаємо", "Знайдено", "Додано з листа очікування"]) {
    await expect(page.getByRole("img", { name })).toHaveCount(0);
  }
});

const OUTAGES = [
  { when: "TorrServer мовчить", unavailable: ["torrserver"], torrserver: 1, qbittorrent: 0 },
  { when: "qBittorrent мовчить", unavailable: ["qbittorrent"], torrserver: 0, qbittorrent: 1 },
  { when: "обидва мовчать", unavailable: ["torrserver", "qbittorrent"], torrserver: 1, qbittorrent: 1 },
  { when: "усе працює", unavailable: [], torrserver: 0, qbittorrent: 0 },
];
for (const { when, unavailable, torrserver, qbittorrent } of OUTAGES) {
  test(`${when} → стіна на місці, названо лише те, що не відповідає`, async ({ page }) => {
    await mockWall(page, (url) => wallPart(url, [item(1)], unavailable));
    await page.goto("/");
    await expect(wallLinks(page)).toHaveCount(1);
    await expect(page.getByText(/TorrServer не відповідає/)).toHaveCount(torrserver);
    await expect(page.getByText(/qBittorrent не відповідає/)).toHaveCount(qbittorrent);
  });
}

test("API мовчить → «Не вдалося завантажити» з «Повторити», і повтор показує стіну", async ({ page }) => {
  let calls = 0;
  await mockWall(page, (url) => (++calls === 1 ? "offline" : wallPart(url, [item(1)])));
  await page.goto("/");
  await expect(page.getByRole("alert")).toContainText("Не вдалося завантажити");
  await page.getByRole("button", { name: "Повторити" }).click();
  await expect(wallLinks(page)).toHaveCount(1);
});
