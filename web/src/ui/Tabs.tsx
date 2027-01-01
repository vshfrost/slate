import { useId, useRef, type KeyboardEvent, type ReactNode } from "react";

// Вкладки з клавіатури: стрілки, Home і End; у фокусі лише вибрана вкладка (roving tabindex).
// `selected` — номер вибраної вкладки, його тримає власник. `trailing` — дія в тому самому рядку праворуч (не вкладка).
export function Tabs({ label, tabs, selected, onSelect, trailing }: { label: string; tabs: { id: string; label: string; content: ReactNode }[]; selected: number; onSelect: (index: number) => void; trailing?: ReactNode }) {
  const base = useId();
  const refs = useRef<(HTMLButtonElement | null)[]>([]);

  const go = (index: number) => {
    const next = (index + tabs.length) % tabs.length;
    onSelect(next);
    refs.current[next]?.focus();
  };
  const onKey = (event: KeyboardEvent) => {
    const step: Record<string, () => void> = {
      ArrowRight: () => { go(selected + 1); },
      ArrowLeft: () => { go(selected - 1); },
      Home: () => { go(0); },
      End: () => { go(tabs.length - 1); },
    };
    const action = step[event.key];
    if (action !== undefined) {
      event.preventDefault();
      action();
    }
  };

  const current = tabs[selected];
  return (
    <div className="tabs">
      <div role="tablist" aria-label={label} onKeyDown={onKey} className="tabs-list">
        {tabs.map((tab, index) => (
          <button key={tab.id} ref={(node) => { refs.current[index] = node; }} type="button" role="tab"
            id={`${base}-${tab.id}`} aria-selected={index === selected} aria-controls={`${base}-panel`}
            tabIndex={index === selected ? 0 : -1} onClick={() => { onSelect(index); }}
            className="btn">
            {tab.label}
          </button>
        ))}
      </div>
      {current !== undefined && (
        <div role="tabpanel" id={`${base}-panel`} aria-labelledby={`${base}-${current.id}`} tabIndex={0} className="tabs-panel">
          {current.content}
        </div>
      )}
      {/* Після панелі в порядку Tab, але в рядку вкладок праворуч. */}
      {trailing !== undefined && <div className="tabs-trailing">{trailing}</div>}
    </div>
  );
}
