import type { ReactNode } from "react";

// Вибір із кількох варіантів — секція з лінією зверху й заголовком: клавіші `aria-pressed`, натиснуте видно кольором і чути скрінрідеру.
// `locked` — варіант, який не можна зняти (останній): лишається в порядку Tab, `aria-disabled` читається.
export function Choice({ legend, options, chosen, locked = [], onToggle, children }: {
  legend: string;
  options: [value: string, name: string][];
  chosen: string[];
  locked?: string[];
  onToggle: (value: string) => void;
  children?: ReactNode;
}) {
  return (
    <fieldset data-section="" className="cond">
      <legend className="cond-legend"><span data-section-title="" className="cond-title">{legend}</span></legend>
      <div className="cond-keys">
        {options.map(([value, name]) => {
          const isLocked = locked.includes(value);
          return (
            <button key={value} type="button" className="btn" aria-pressed={chosen.includes(value)} aria-disabled={isLocked || undefined}
              onClick={() => { if (!isLocked) onToggle(value); }}>
              {name}
            </button>
          );
        })}
      </div>
      {children}
    </fieldset>
  );
}
