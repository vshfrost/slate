import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router";

import { Icon, type IconName } from "./icons/Icon";
import { NoticesWindow } from "./notices/NoticesWindow";
import type { Notices } from "./notices/useNotices";
import { SearchPanel } from "./search/SearchPanel";
import { AddTorrent } from "./torrent/AddTorrent";
import { Window } from "./ui/Window";

const KEY = "key";

// Меню завжди вгорі праворуч: пошук, головна, додати роздачу (екран /add), лист очікування, сповіщення, кабінет.
// Підписів нема на екрані, але назва кожного пункту є в доступному імені. Поточний розділ — aria-current="page".
// notices — живі сповіщення дзвіночка; unread — лише число для лічильника, коли списку нема.
export function Menu({ unread = 0, notices }: { unread?: number; notices?: Notices }) {
  const [open, setOpen] = useState<string | null>(null);
  const { pathname } = useLocation();
  // Перехід на іншу адресу (зокрема «Головна» поверх вікна) закриває вікна меню.
  const [seen, setSeen] = useState(pathname);
  if (seen !== pathname) {
    setSeen(pathname);
    setOpen(null);
  }

  // ⌘K і Ctrl+K відкривають пошук з будь-якого місця, навіть з поля вводу; удруге — закривають.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (!(event.metaKey || event.ctrlKey) || event.altKey || event.shiftKey) return;
      if (event.code !== "KeyK" && event.key.toLowerCase() !== "k") return;
      event.preventDefault();
      if (!event.repeat) setOpen((now) => (now === "Пошук" ? null : "Пошук"));
    };
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("keydown", onKey); };
  }, []);

  const panelButton = (name: string, icon: IconName, count = 0, current = false) => (
    <button key={name} type="button" aria-label={count > 0 ? `${name}, нових: ${String(count)}` : name} aria-haspopup="dialog"
      aria-expanded={open === name} aria-current={current ? "page" : undefined} className={KEY} onClick={() => { setOpen(name); }}>
      <Icon name={icon} />
      {count > 0 && <span aria-hidden="true" className="key-count">{count > 99 ? "99+" : count}</span>}
    </button>
  );
  // state — що передати екрану: плюс просить його одразу відкрити вибір файлу.
  const link = (to: string, name: string, icon: IconName, current: boolean, state?: { pick: true }) => (
    <Link to={to} state={state} aria-label={name} aria-current={current ? "page" : undefined} className={KEY}>
      <Icon name={icon} />
    </Link>
  );

  return (
    <>
      <nav aria-label="Меню" className="menu">
        {panelButton("Пошук", "magnifying-glass", 0, pathname.startsWith("/search/"))}
        {link("/", "Головна", "squares-four", pathname === "/" || pathname.startsWith("/title/"))}
        {link("/add", "Додати роздачу", "plus", pathname === "/add", { pick: true })}
        {link("/wait", "Лист очікування", "clock", pathname === "/wait")}
        {panelButton("Сповіщення", "bell", notices?.unread ?? unread)}
        {link("/account", "Кабінет", "user", pathname === "/account")}
      </nav>
      {open === "Пошук" && <SearchPanel onClose={() => { setOpen(null); }} />}
      <AddTorrent />
      {open === "Сповіщення" && notices !== undefined && <NoticesWindow notices={notices} onClose={() => { setOpen(null); }} />}
      {open !== null && open !== "Пошук" && !(open === "Сповіщення" && notices !== undefined) && (
        <Window title={open} onClose={() => { setOpen(null); }}>
          <p className="text-muted">Ця частина з’явиться пізніше.</p>
        </Window>
      )}
    </>
  );
}
