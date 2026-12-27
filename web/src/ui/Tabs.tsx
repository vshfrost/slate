import { useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";

// Вкладки з клавіатури: стрілки, Home і End; у фокусі лише вибрана вкладка (roving tabindex).
export function Tabs({ label, tabs }: { label: string; tabs: { id: string; label: string; content: ReactNode }[] }) {
  const base = useId();
  const [selected, setSelected] = useState(0);
  const refs = useRef<(HTMLButtonElement | null)[]>([]);

  const go = (index: number) => {
    const next = (index + tabs.length) % tabs.length;
    setSelected(next);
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
    <div>
      <div role="tablist" aria-label={label} onKeyDown={onKey} className="flex gap-2 border-b border-line">
        {tabs.map((tab, index) => (
          <button key={tab.id} ref={(node) => { refs.current[index] = node; }} type="button" role="tab"
            id={`${base}-${tab.id}`} aria-selected={index === selected} aria-controls={`${base}-panel`}
            tabIndex={index === selected ? 0 : -1} onClick={() => { setSelected(index); }}
            className={`min-h-11 px-4 font-[450] ${index === selected ? "border-b-2 border-accent-light text-accent-light" : "text-muted hover:text-text"}`}>
            {tab.label}
          </button>
        ))}
      </div>
      {current !== undefined && (
        <div role="tabpanel" id={`${base}-panel`} aria-labelledby={`${base}-${current.id}`} tabIndex={0} className="pt-4">
          {current.content}
        </div>
      )}
    </div>
  );
}
