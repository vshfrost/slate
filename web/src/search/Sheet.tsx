import { useEffect, useRef, type ReactNode } from "react";

import { Icon } from "../icons/Icon";
import { Button } from "../ui/Button";

// Видача на весь екран: вміст прокручується під меню, а заголовок починається нижче нього й кнопки «Закрити».
// Escape закриває лише її саму: коли поверх відкрите вікно (меню, «Додати до листа очікування»), воно закривається першим.
export function Sheet({ labelId, onClose, children }: { labelId: string; onClose: () => void; children: ReactNode }) {
  const root = useRef<HTMLDivElement>(null);
  const close = useRef(onClose);
  useEffect(() => {
    close.current = onClose;
  });

  useEffect(() => {
    root.current?.focus({ preventScroll: true });
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape" && document.querySelectorAll('[role="dialog"]').length === 1) close.current();
    };
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("keydown", onKey); };
  }, []);

  return (
    <div ref={root} tabIndex={-1} role="dialog" aria-labelledby={labelId} className="sheet">
      <Button variant="ghost" aria-label="Закрити" className="title-close" onClick={onClose}>
        <Icon name="x" />
      </Button>
      <div className="sheet-inner">{children}</div>
    </div>
  );
}
