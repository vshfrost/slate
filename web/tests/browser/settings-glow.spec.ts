import { mockAccount, mockSettings, openSettings, SECTION_ADDRESSES } from "./support/account";
import { expect, test } from "./support/test";
import { item, mockWall, wallLinks } from "./support/wall";

// «Підсвічення курсора»: перемикача в налаштуваннях нема (рішення 20), а підсвітка колекції працює й без нього.
// Ці перевірки проходили б і до зміни розділу «Сервіси», тож вони окремо від червоних.

test("жоден розділ налаштувань не має перемикача «Підсвічення курсора»", async ({ page }) => {
  await mockAccount(page);
  await mockSettings(page);
  await page.goto("/settings/status");
  for (const [section] of SECTION_ADDRESSES) {
    const main = await openSettings(page, section);
    await expect(main.getByRole("switch", { name: /Підсвічення курсора/ }), section).toHaveCount(0);
    await expect(main.getByText("Підсвічення курсора"), section).toHaveCount(0);
  }
});

test("підсвітка колекції: наведення → решта стіни темнішає", async ({ page }) => {
  await mockWall(page, [item(1, { available: true }), item(2, { available: true })]);
  await page.goto("/");
  await wallLinks(page).nth(0).hover();
  await expect(wallLinks(page).nth(1).locator(".wall-poster")).toHaveCSS("filter", "saturate(1) brightness(0.78)");
  await expect(wallLinks(page).nth(0).locator(".wall-poster")).toHaveCSS("filter", "saturate(1)");
});

test("зменшений рух → підсвітка лишається, але без плавного переходу", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await mockWall(page, [item(1, { available: true }), item(2, { available: true })]);
  await page.goto("/");
  await wallLinks(page).nth(0).hover();
  const other = wallLinks(page).nth(1).locator(".wall-poster");
  await expect(other).toHaveCSS("filter", "saturate(1) brightness(0.78)");
  await expect(other).toHaveCSS("transition-duration", "0s");
});
