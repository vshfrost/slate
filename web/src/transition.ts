// Постер розгортається в картку й назад як спільний елемент (View Transitions, docs/web-board).
// Ім'я `title-poster` мусить мати рівно один елемент у кожному знімку, тож його ставить сам перехід.
const MARK = "data-vt";

// Елемент, що відкрив картку: фокус повертається на нього.
let opener: HTMLElement | null = null;

const reducedMotion = () => typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
const canAnimate = () => "startViewTransition" in document && !reducedMotion();

const posterOf = (id: string): Element | undefined =>
  [...document.querySelectorAll("[data-poster-of]")].find((node) => node.getAttribute("data-poster-of") === id);

// Відкриває картку з постера `link` (посилання на стіні); без переходу — одразу.
export function openCard(link: HTMLElement, update: () => void | Promise<void>): void {
  opener = link;
  const poster = link.querySelector("[data-poster-of]");
  if (poster === null || !canAnimate()) {
    void update();
    return;
  }
  poster.setAttribute(MARK, "poster");
  document.startViewTransition(async () => {
    poster.removeAttribute(MARK);
    await update();
  });
}

// Закриває картку тайтла `id`: постер летить назад на стіну, фокус повертається на нього.
export function closeCard(id: string, update: () => void | Promise<void>): void {
  const restore = () => {
    if (opener?.isConnected) opener.focus({ preventScroll: true });
  };
  // Стіна ще може бути `inert`, коли оновлення завершилось: фокус, що не втримався, повторюємо.
  const retry = () => {
    if (document.activeElement === null || document.activeElement === document.body) restore();
  };
  if (!canAnimate()) {
    void Promise.resolve(update()).then(() => {
      restore();
      requestAnimationFrame(retry);
    });
    return;
  }
  let target: Element | undefined;
  const transition = document.startViewTransition(async () => {
    await update();
    target = posterOf(id);
    target?.setAttribute(MARK, "poster");
    restore();
  });
  void transition.finished.finally(() => {
    target?.removeAttribute(MARK);
    retry();
  });
}
