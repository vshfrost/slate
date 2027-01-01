import { useEffect, useRef, type ReactNode } from "react";

import { CloseKey } from "../ui/CloseKey";
import "./search.css";

// Видача на весь екран: постер ліворуч, панель з вмістом праворуч. Вміст панелі прокручується під меню, а заголовок починається нижче нього й кнопки «Закрити».
// Без постера (`art` порожній — пошук за текстом) панель починається під меню.
// Escape закриває лише її саму: коли поверх відкрите вікно (меню, «Додати до листа очікування»), воно закривається першим.
export function Sheet({ labelId, art, onClose, children }: { labelId: string; art: ReactNode; onClose: () => void; children: ReactNode }) {
  const closer = useRef<HTMLButtonElement>(null);
  const close = useRef(onClose);
  useEffect(() => {
    close.current = onClose;
  });

  useEffect(() => {
    closer.current?.focus({ preventScroll: true });
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !event.repeat && document.querySelectorAll('[role="dialog"]').length === 1) close.current();
    };
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("keydown", onKey); };
  }, []);

  return (
    <div role="dialog" aria-labelledby={labelId} className={art === null ? "sheet raw" : "sheet"}>
      <CloseKey ref={closer} fixed onClick={onClose} />
      {art !== null && <div className="sheet-art">{art}</div>}
      <div className="sheet-panel">
        <div className="sheet-inner">{children}</div>
      </div>
    </div>
  );
}
