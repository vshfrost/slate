import { expect, test } from "./support/test";
import { entry, openWaitlist } from "./support/waitlist";

// Цілі для дотику листа очікування: у нових клавіш (групи, гортання, відлік) вони й так від 44×44, тест це береже.

test.use({ viewport: { width: 834, height: 1194 } });

test("кнопки листа очікування — не менше 44×44 px", async ({ page }) => {
  await openWaitlist(page, Array.from({ length: 8 }, (_, n) => entry({ id: `w${String(n + 1)}`, title: `Тайтл ${String(n + 1)}` })));
  await expect(page.locator("[data-timer]")).toBeVisible();
  const small = await page.locator("section button").evaluateAll((nodes) =>
    nodes
      .map((node) => ({ name: node.getAttribute("aria-label") ?? node.textContent.trim(), box: node.getBoundingClientRect() }))
      .filter(({ box }) => box.width > 0 && (box.width < 43.9 || box.height < 43.9))
      .map(({ name }) => name),
  );
  expect(small).toEqual([]);
});
