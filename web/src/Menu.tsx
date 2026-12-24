import { useState, type ReactNode } from "react";
import { NavLink } from "react-router";

import { NoticesWindow } from "./notices/NoticesWindow";
import type { Notices } from "./notices/useNotices";
import { SearchPanel } from "./search/SearchPanel";
import { AddTorrent } from "./torrent/AddTorrent";
import { Window } from "./ui/Window";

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
// notices — живі сповіщення дзвіночка; unread — лише число для лічильника, коли списку нема.
export function Menu({ unread = 0, notices }: { unread?: number; notices?: Notices }) {
  const [open, setOpen] = useState<string | null>(null);

  const panelButton = (name: string, icon: ReactNode, count = 0) => (
    <button key={name} type="button" aria-label={count > 0 ? `${name}, нових: ${String(count)}` : name} aria-haspopup="dialog"
      aria-expanded={open === name} className={`${ITEM} relative`} onClick={() => { setOpen(name); }}>
      {icon}
      {count > 0 && (
        <span aria-hidden="true" className="absolute top-1.5 right-1.5 grid min-w-5 place-items-center rounded-full bg-accent px-1 text-xs font-semibold text-bg">
          {count > 99 ? "99+" : count}
        </span>
      )}
    </button>
  );

  return (
    <>
      <nav aria-label="Меню" className="fixed inset-y-0 right-0 z-10 flex w-menu flex-col items-center gap-2 border-l border-line bg-bg py-4">
        {PANELS.map(({ name, icon }) => panelButton(name, icon))}
        <NavLink to="/wait" aria-label="Лист очікування" className={ITEM}>{CLOCK}</NavLink>
        {panelButton("Сповіщення", BELL, notices?.unread ?? unread)}
        <NavLink to="/account" aria-label="Кабінет" className={ITEM}>{USER}</NavLink>
      </nav>
      {open === "Пошук" && <SearchPanel onClose={() => { setOpen(null); }} />}
      <AddTorrent requested={open === "Додати роздачу"} onDismiss={() => { setOpen((now) => (now === "Додати роздачу" ? null : now)); }} />
      {open === "Сповіщення" && notices !== undefined && <NoticesWindow notices={notices} onClose={() => { setOpen(null); }} />}
      {open !== null && open !== "Пошук" && open !== "Додати роздачу" && !(open === "Сповіщення" && notices !== undefined) && (
        <Window title={open} onClose={() => { setOpen(null); }}>
          <p className="text-muted">Ця частина з’явиться пізніше.</p>
        </Window>
      )}
    </>
  );
}
