import { useRef, useState, type ReactNode } from "react";
import { NavLink } from "react-router";

const ICON = "size-6 fill-none stroke-current stroke-[1.25]";
const ITEM =
  "grid size-14 place-items-center rounded-full text-muted transition-colors hover:text-text aria-[current=page]:text-accent";

const Svg = ({ children }: { children: ReactNode }) => (
  <svg viewBox="0 0 24 24" className={ICON} aria-hidden="true" strokeLinecap="round" strokeLinejoin="round">
    {children}
  </svg>
);

const PANELS = [
  { name: "Пошук", icon: <Svg><circle cx="11" cy="11" r="6.5" /><path d="m16 16 4.5 4.5" /></Svg> },
  { name: "Додати роздачу", icon: <Svg><path d="M12 5v14M5 12h14" /></Svg> },
] as const;

const BELL = <Svg><path d="M6 17V11a6 6 0 1 1 12 0v6l1.5 2h-15zM10 21h4" /></Svg>;
const CLOCK = <Svg><circle cx="12" cy="12" r="8.5" /><path d="M12 7v5l3 2" /></Svg>;
const USER = <Svg><circle cx="12" cy="8.5" r="3.5" /><path d="M5 20c.8-3.6 3.6-5.5 7-5.5s6.2 1.9 7 5.5" /></Svg>;

// Меню завжди праворуч. Підписів нема на екрані, але назва кожного пункту є в доступному імені.
export function Menu(_props: { unread?: number }) {
  const [open, setOpen] = useState<string | null>(null);
  const trigger = useRef<HTMLButtonElement | null>(null);

  const toggle = (name: string, button: HTMLButtonElement) => {
    trigger.current = button;
    setOpen(name);
  };
  const close = () => {
    setOpen(null);
    trigger.current?.focus();
  };
  const panelButton = (name: string, icon: ReactNode) => (
    <button key={name} type="button" aria-label={name} aria-haspopup="dialog" aria-expanded={open === name}
      className={ITEM} onClick={(event) => { toggle(name, event.currentTarget); }}>
      {icon}
    </button>
  );

  return (
    <>
      <nav aria-label="Меню" className="fixed inset-y-0 right-0 z-10 flex w-menu flex-col items-center gap-2 border-l border-line bg-bg py-4">
        {PANELS.map(({ name, icon }) => panelButton(name, icon))}
        <NavLink to="/wait" aria-label="Лист очікування" className={ITEM}>{CLOCK}</NavLink>
        {panelButton("Сповіщення", BELL)}
        <NavLink to="/account" aria-label="Кабінет" className={ITEM}>{USER}</NavLink>
      </nav>
      {open !== null && <Panel name={open} onClose={close} />}
    </>
  );
}

function Panel({ name, onClose }: { name: string; onClose: () => void }) {
  return (
    <div role="dialog" aria-label={name} aria-modal="false"
      onKeyDown={(event) => { if (event.key === "Escape") onClose(); }}
      className="fixed top-4 right-24 z-20 w-96 rounded-window border border-line bg-surface p-6 shadow-2xl">
      <h2 className="font-heading text-xl font-light">{name}</h2>
      <p className="mt-2 text-muted">Ця частина з’явиться пізніше.</p>
      <button type="button" autoFocus onClick={onClose} className="mt-4 min-h-11 rounded-full border border-line px-6 font-medium">
        Закрити
      </button>
    </div>
  );
}
