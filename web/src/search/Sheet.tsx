import { useEffect, useRef, type ReactNode } from "react";

import { CloseKey } from "../ui/CloseKey";
import "./search.css";

// Видача на весь екран: вміст прокручується під меню, а заголовок починається нижче нього й кнопки «Закрити».
// Escape закриває лише її саму: коли поверх відкрите вікно (меню, «Додати до листа очікування»), воно закривається першим.
export function Sheet({ labelId, onClose, children }: { labelId: string; onClose: () => void; children: ReactNode }) {
  const closer = useRef<HTMLButtonElement>(null);
  const close = useRef(onClose);
  useEffect(() => {
    close.current = onClose;
  });

  useEffect(() => {
    closer.current?.focus({ preventScroll: true });
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape" && document.querySelectorAll('[role="dialog"]').length === 1) close.current();
    };
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("keydown", onKey); };
  }, []);

  return (
    <div role="dialog" aria-labelledby={labelId} className="sheet">
      <CloseKey ref={closer} fixed onClick={onClose} />
      <div className="sheet-inner">{children}</div>
    </div>
  );
}
