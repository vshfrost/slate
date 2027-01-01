import { useEffect, useId, useLayoutEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";

import { CloseKey } from "./CloseKey";

const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

// Відкриті вікна знизу догори: Escape стосується лише верхнього.
const stack: symbol[] = [];

// Скляне вікно: Escape закриває верхнє, Tab не виходить за вікно, фокус повертається туди, звідки відкрили.
// side — бічна панель праворуч на всю висоту (центр сповіщень): клік поза нею теж закриває, «Закрити» має свою назву `closeLabel`.
// screen — екран на весь розмір (умови тайтла): без скла, заголовка й клавіші «Закрити» — їх ставить вміст; назва вікна — `title`.
export function Window({ title, onClose, screen = false, side = false, closeLabel = "Закрити", children }: { title: string; onClose: () => void; screen?: boolean; side?: boolean; closeLabel?: string; children?: ReactNode }) {
  const titleId = useId();
  const dialog = useRef<HTMLDivElement>(null);
  const body = useRef<HTMLDivElement>(null);
  const close = useRef(onClose);
  const pressed = useRef(false); // кнопку миші натиснули поза панеллю: клік, що почався в ній, а скінчився поза нею, не закриває
  const [opener] = useState(() => document.activeElement);

  useEffect(() => {
    close.current = onClose;
  });

  // useLayoutEffect: слухач уже є, коли вікно з'являється, і Escape одразу після нього не губиться.
  useLayoutEffect(() => {
    const id = Symbol("window");
    stack.push(id);
    const onKey = (event: globalThis.KeyboardEvent) => {
      if (event.key === "Escape" && stack[stack.length - 1] === id) {
        event.stopPropagation();
        if (!event.repeat) close.current(); // утримана клавіша не закриває те, що під вікном
      }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      stack.splice(stack.indexOf(id), 1);
    };
  }, []);

  // useLayoutEffect: фокус уже всередині, коли вікно з'являється, і перші Tab не губляться.
  useLayoutEffect(() => {
    const initial = body.current?.querySelector<HTMLElement>("[data-autofocus]") ?? body.current?.querySelector<HTMLElement>(FOCUSABLE) ?? dialog.current?.querySelector<HTMLElement>(FOCUSABLE);
    initial?.focus();
  }, []);

  useEffect(() => {
    return () => {
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus();
    };
  }, [opener]);

  const trapTab = (event: KeyboardEvent) => {
    if (event.key !== "Tab" || dialog.current === null) return;
    const items = [...dialog.current.querySelectorAll<HTMLElement>(FOCUSABLE)];
    const first = items[0];
    const last = items[items.length - 1];
    if (first === undefined || last === undefined) return;
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  };

  if (screen) {
    return (
      <div className="screen-backdrop fixed inset-0 z-30">
        <div ref={dialog} role="dialog" aria-modal="true" aria-label={title} onKeyDown={trapTab} className="screen-window">
          <div ref={body} className="contents">{children}</div>
        </div>
      </div>
    );
  }

  return (
    <div
      className={`backdrop fixed inset-0 z-30 ${side ? "side-backdrop" : "grid place-items-center p-8"}`}
      onMouseDown={side ? (event) => { pressed.current = event.target === event.currentTarget; } : undefined}
      onClick={side ? (event) => { if (pressed.current && event.target === event.currentTarget) onClose(); } : undefined}
    >
      <div ref={dialog} role="dialog" aria-modal="true" aria-labelledby={titleId} onKeyDown={trapTab} className={`window glass${side ? " window-side" : ""}`}>
        <div className="flex items-start justify-between gap-4">
          <h2 id={titleId} className="text-xl">{title}</h2>
          <CloseKey label={closeLabel} data-close="" onClick={() => { onClose(); }} />
        </div>
        <div ref={body} className={side ? "window-body" : "mt-4"}>{children}</div>
      </div>
    </div>
  );
}
