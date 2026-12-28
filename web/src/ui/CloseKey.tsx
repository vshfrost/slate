import type { Ref } from "react";

// Закрити екран, картку чи вікно: клавіша 52×52 з «esc», назва для скрінрідера — `label`.
// fixed — закріплена праворуч під меню (екран і картка), інакше стоїть у потоці (вікно).
export function CloseKey({ label = "Закрити", fixed = false, onClick, ref, ...props }: { label?: string; fixed?: boolean; onClick: () => void; ref?: Ref<HTMLButtonElement>; "data-close"?: string }) {
  return (
    <button ref={ref} type="button" aria-label={label} className={`btn close${fixed ? " close-fixed" : ""}`} onClick={onClick} {...props}>
      <kbd>esc</kbd>
    </button>
  );
}
