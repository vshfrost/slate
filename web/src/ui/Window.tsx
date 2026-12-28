import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";

import { Button } from "./Button";

const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

// Відкриті вікна знизу догори: Escape стосується лише верхнього.
const stack: symbol[] = [];

// Скляне вікно: Escape закриває верхнє, Tab не виходить за вікно, фокус повертається туди, звідки відкрили.
export function Window({ title, onClose, wide = false, children }: { title: string; onClose: () => void; wide?: boolean; children?: ReactNode }) {
  const titleId = useId();
  const dialog = useRef<HTMLDivElement>(null);
  const body = useRef<HTMLDivElement>(null);
  const close = useRef(onClose);
  const [opener] = useState(() => document.activeElement);

  useEffect(() => {
    close.current = onClose;
  });

  useEffect(() => {
    const id = Symbol("window");
    stack.push(id);
    const initial = body.current?.querySelector<HTMLElement>("[data-autofocus]") ?? body.current?.querySelector<HTMLElement>(FOCUSABLE) ?? dialog.current?.querySelector<HTMLElement>(FOCUSABLE);
    initial?.focus();

    const onKey = (event: globalThis.KeyboardEvent) => {
      if (event.key === "Escape" && stack[stack.length - 1] === id) {
        event.stopPropagation();
        close.current();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      stack.splice(stack.indexOf(id), 1);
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

  return (
    <div className="backdrop fixed inset-0 z-30 grid place-items-center p-8">
      <div ref={dialog} role="dialog" aria-modal="true" aria-labelledby={titleId} onKeyDown={trapTab} className={`window glass${wide ? " window-wide" : ""}`}>
        <div className="flex items-start justify-between gap-4">
          <h2 id={titleId} className="text-xl">{title}</h2>
          <Button variant="ghost" onClick={() => { onClose(); }}>Закрити</Button>
        </div>
        <div ref={body} className="mt-4">{children}</div>
      </div>
    </div>
  );
}
