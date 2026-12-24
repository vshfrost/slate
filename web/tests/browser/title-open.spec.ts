import type { Page } from "@playwright/test";

import type { TitleCard } from "../../src/title/types";
import { stopClock } from "./support/page";
import { expect, mockGet, test, type Reply, type Responder } from "./support/test";
import { cardOf, mockPlay } from "./support/title";
import { item, mockWall, wallLinks } from "./support/wall";

const WALL_POSTER = "IMG:/works/t1/poster?size=small";
const CARD_POSTER = "IMG:/works/t1/poster";

// Один перехід браузера: що названо в мить виклику й коли оновлення завершилось, і як рухається постер.
type Transition = {
  before: string[];
  after: string[] | null;
  motion: { duration: number; easing: string } | null;
  finished: boolean;
};

// Стежить за View Transitions, не підмінюючи їх: перехід виконує сам браузер. Викликати до відкриття сторінки.
async function watchTransitions(page: Page): Promise<() => Promise<Transition[]>> {
  await page.addInitScript(() => {
    const log: Transition[] = [];
    Object.assign(window, { transitionLog: log });
    const named = () => [...document.querySelectorAll('[data-vt="poster"]')].map((node) => `${node.tagName}:${node.getAttribute("src") ?? ""}`);
    const start = document.startViewTransition.bind(document);
    document.startViewTransition = (update) => {
      const step: Transition = { before: named(), after: null, motion: null, finished: false };
      log.push(step);
      const transition = start(async () => {
        if (typeof update === "function") await update();
        step.after = named();
      });
      void transition.ready.then(
        () => {
          for (const { effect } of document.getAnimations()) {
            if (effect instanceof KeyframeEffect && effect.pseudoElement === "::view-transition-group(title-poster)") {
              step.motion = { duration: Number(effect.getTiming().duration), easing: effect.getKeyframes()[0]?.easing ?? "" };
            }
          }
        },
        () => undefined, // пропущений перехід лишає motion порожнім: перевірка руху впаде
      );
      void transition.finished.then(() => {
        step.finished = true;
      });
      return transition;
    };
  });
  return () => page.evaluate(() => (window as Window & typeof globalThis & { transitionLog: Transition[] }).transitionLog);
}

// Браузер, що не вміє View Transitions.
async function withoutTransitions(page: Page): Promise<void> {
  await page.addInitScript(() => {
    Reflect.deleteProperty(Document.prototype, "startViewTransition");
  });
}

const supportsTransitions = (page: Page) => page.evaluate(() => "startViewTransition" in document);

const heading = (page: Page) => page.getByRole("heading", { level: 1, name: "Дюна" });
const close = (page: Page) => page.getByRole("region", { name: "Картка тайтла" }).getByRole("button", { name: "Закрити" });

// API зі стіною з одним тайтлом і його карткою. Повертає запити стіни.
async function mockBoard(page: Page, card: TitleCard = cardOf(), reply: Reply | Responder = { json: card }): Promise<URL[]> {
  // Час стоїть: фонове оновлення стіни й картки та межа очікування картки перед переходом не спрацьовують.
  // Самі переходи браузера йдуть своїм часом.
  await stopClock(page);
  const poster = card.poster === null ? null : `${card.poster}?size=small`;
  const requests = await mockWall(page, [item(1, { id: card.id, title: card.title, poster, available: card.available })]);
  await mockGet(page, `/board/titles/${card.id}`, reply);
  await mockPlay(page, card);
  return requests;
}

async function openWall(page: Page, card?: TitleCard, reply?: Reply | Responder) {
  const requests = await mockBoard(page, card, reply);
  await page.goto("/");
  const link = wallLinks(page);
  await expect(link).toHaveCount(1);
  return { link, requests };
}

test.describe("відкриття: без переходу", () => {
  test("браузер не вміє View Transitions → картка відкривається одразу", async ({ page }) => {
    await withoutTransitions(page);
    const { link } = await openWall(page);
    expect(await supportsTransitions(page)).toBe(false);
    await link.click();
    await expect(heading(page)).toBeVisible();
  });

  test("зменшення руху → перехід не запускається, картка відкривається одразу", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    const transitions = await watchTransitions(page);
    const { link } = await openWall(page);
    await link.click();
    await expect(heading(page)).toBeVisible();
    expect(await transitions()).toEqual([]);
  });

  test("/title/<id> напряму → та сама картка, стіна не вантажиться", async ({ page }) => {
    const transitions = await watchTransitions(page);
    await mockBoard(page);
    const asked: string[] = [];
    page.on("request", (request) => {
      if (request.resourceType() === "fetch") asked.push(new URL(request.url()).pathname);
    });
    await page.goto("/title/t1");
    await expect(heading(page)).toBeVisible();
    await expect(page.getByText("UA, EN", { exact: true })).toBeVisible();
    expect(await transitions()).toEqual([]);
    // Картка тайтла, що є на телевізорі, питає ще й про відтворення; після відповіді запитів більше нема.
    await expect(page.getByRole("link", { name: "Відтворити", exact: true })).toBeVisible();
    expect(asked).toEqual(["/board/titles/t1", "/board/titles/t1/play"]);
  });
});

test.describe("відкриття: постер розгортається в картку", () => {
  test("у мить, коли оновлення завершилось (новий знімок), у картці вже є постер, а не «Завантаження…»", async ({ page }) => {
    const transitions = await watchTransitions(page);
    let release: () => void = () => undefined;
    const held = new Promise<void>((resolve) => {
      release = resolve;
    });
    let asked = 0;
    const { link } = await openWall(page, cardOf(), async () => {
      asked++;
      await held;
      return { json: cardOf() };
    });
    await link.click();
    await expect.poll(() => asked).toBe(1);
    // Картки ще нема: перехід чекає на її дані, на екрані стіна.
    await expect.poll(transitions).toMatchObject([{ after: null }]);
    await expect(heading(page)).toHaveCount(0);
    release();
    await expect(heading(page)).toBeVisible();
    await expect.poll(transitions).toMatchObject([{ after: [CARD_POSTER] }]);
  });

  test("клік по постеру запускає перехід: у мить старту названо лише постер стіни, після — лише постер картки", async ({ page }) => {
    const transitions = await watchTransitions(page);
    const { link } = await openWall(page);
    await link.click();
    await expect(heading(page)).toBeVisible();
    await expect.poll(transitions).toMatchObject([{ before: [WALL_POSTER], after: [CARD_POSTER], finished: true }]);
    await expect(page.locator('[data-vt="poster"]')).toHaveAttribute("src", "/works/t1/poster");
  });

  test("тайтл без постера теж відкривається з переходом: назва є на заглушці", async ({ page }) => {
    const transitions = await watchTransitions(page);
    const { link } = await openWall(page, cardOf({ poster: null }));
    await link.click();
    await expect(heading(page)).toBeVisible();
    const steps = await transitions();
    expect(steps).toHaveLength(1);
    expect(steps[0]?.before).toHaveLength(1);
  });

  test("постер рухається 650 мс за cubic-bezier(.19,.85,.22,1)", async ({ page }) => {
    const transitions = await watchTransitions(page);
    const { link } = await openWall(page);
    await link.click();
    await expect.poll(transitions).toMatchObject([{ motion: { duration: 650, easing: "cubic-bezier(0.19, 0.85, 0.22, 1)" } }]);
    await expect(page.locator(".title-poster")).toHaveCSS("view-transition-name", "title-poster");
  });
});

test.describe("повернення: назад до стіни", () => {
  // Картка, відкрита зі стіни; перехід відкриття вже закінчився.
  async function openFromWall(page: Page) {
    const transitions = await watchTransitions(page);
    const { link, requests } = await openWall(page);
    // Позначка на самому посиланні: після повернення вона є, лише якщо стіну не перемальовували наново.
    await link.evaluate((node) => {
      node.setAttribute("data-seen", "true");
    });
    await link.click();
    await expect(heading(page)).toBeVisible();
    await expect.poll(transitions).toMatchObject([{ finished: true }]);
    return { transitions, link, requests };
  }

  test("«Закрити» запускає перехід назад: у мить старту названо лише постер картки, після — постер стіни", async ({ page }) => {
    const { transitions } = await openFromWall(page);
    await close(page).click();
    await expect(heading(page)).toHaveCount(0);
    await expect.poll(transitions).toMatchObject([{}, { before: [CARD_POSTER], after: [WALL_POSTER] }]);
  });

  test("назва зі стіни знімається, коли перехід закінчився", async ({ page }) => {
    const { transitions } = await openFromWall(page);
    await close(page).click();
    await expect.poll(transitions).toMatchObject([{}, { after: [WALL_POSTER], finished: true }]);
    await expect(page.locator('[data-vt="poster"]')).toHaveCount(0);
  });

  test("Escape теж закриває картку", async ({ page }) => {
    const { link } = await openFromWall(page);
    await page.keyboard.press("Escape");
    await expect(heading(page)).toHaveCount(0);
    await expect(link).toBeVisible();
  });

  test("стіна не вантажиться знову, а фокус повертається на постер", async ({ page }) => {
    const { link, requests } = await openFromWall(page);
    await close(page).click();
    await expect(heading(page)).toHaveCount(0);
    await expect(link).toBeFocused();
    await expect(link).toHaveAttribute("data-seen", "true");
    expect(requests).toHaveLength(1);
  });

  test("поки картка відкрита, стіна позаду схована від читача екрана", async ({ page }) => {
    await openFromWall(page);
    await expect(page.getByRole("link", { name: /Дюна/, includeHidden: true })).toHaveCount(1);
    await expect(page.getByRole("link", { name: /Дюна/ })).toHaveCount(0);
  });

  test("картка відкрита напряму: «Закрити» веде на стіну без переходу, якщо браузер його не вміє", async ({ page }) => {
    await withoutTransitions(page);
    await mockBoard(page);
    await page.goto("/title/t1");
    await expect(heading(page)).toBeVisible();
    expect(await supportsTransitions(page)).toBe(false);
    await close(page).click();
    await expect(wallLinks(page)).toHaveAccessibleName(/Дюна/);
    await expect(heading(page)).toHaveCount(0);
  });

  test("зменшення руху → повернення без переходу", async ({ page }) => {
    const { transitions, link } = await openFromWall(page);
    await page.emulateMedia({ reducedMotion: "reduce" });
    await close(page).click();
    await expect(link).toBeVisible();
    await expect(heading(page)).toHaveCount(0);
    expect(await transitions()).toHaveLength(1);
  });
});
