import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router";

import { Icon, type IconName } from "./icons/Icon";
import { NoticesWindow } from "./notices/NoticesWindow";
import type { Notices } from "./notices/useNotices";
import { useStepBack } from "./place";
import { SearchPanel } from "./search/SearchPanel";
import { AddTorrent } from "./torrent/AddTorrent";
import { Window } from "./ui/Window";

const KEY = "key";
const NAMED = "key named";

// Назва сторінки для «Назад · …»: запис історії (`idx`) → назва його сторінки. Записи, яких не бачили, вважаємо колекцією.
const pages = new Map<number, string>();
const pageName = (pathname: string): string => {
  if (pathname.startsWith("/title/")) return "Картка";
  if (pathname.startsWith("/search/")) return "Пошук";
  if (pathname === "/add") return "Відкрити .torrent";
  if (pathname === "/wait") return "Автопошук";
  if (pathname === "/account") return "Налаштування";
  return "Колекція";
};

// Поле введення: «/» у ньому друкується.
const FIELD = "input, textarea, select, [contenteditable]";

// Меню завжди вгорі праворуч: «← Назад» (крім колекції), «Колекція», «Пошук», «Автопошук», дзвоник, шестерня (кабінет, /account).
// Поточний розділ — aria-current="page". Імпорт .torrent (/add) відкривається з вікна пошуку й теж позначає «Пошук».
// notices — живі сповіщення дзвіночка; unread — лише число для лічильника, коли списку нема.
export function Menu({ unread = 0, notices }: { unread?: number; notices?: Notices }) {
  const [open, setOpen] = useState<string | null>(null);
  const { pathname } = useLocation();
  const back = useStepBack();
  const index = (history.state as { idx?: number } | null)?.idx ?? 0;
  pages.set(index, pageName(pathname));
  const previous = pages.get(index - 1) ?? "Колекція";
  const onWall = pathname === "/";
  // Перехід на іншу адресу (зокрема «Колекція» поверх вікна) закриває вікна меню.
  const [seen, setSeen] = useState(pathname);
  if (seen !== pathname) {
    setSeen(pathname);
    setOpen(null);
  }

  // ⌘K і Ctrl+K відкривають пошук з будь-якого місця, навіть з поля вводу; удруге — закривають.
  // «/» — лише в колекції й не в полі введення.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "/" && onWall && !event.metaKey && !event.ctrlKey && !event.altKey && !event.isComposing) {
        const inField = event.target instanceof Element && event.target.closest(FIELD) !== null;
        if (inField || document.querySelector('[role="dialog"]') !== null) return;
        event.preventDefault();
        setOpen("Пошук");
        return;
      }
      if (!(event.metaKey || event.ctrlKey) || event.altKey || event.shiftKey) return;
      if (event.code !== "KeyK" && event.key.toLowerCase() !== "k") return;
      event.preventDefault();
      if (!event.repeat) setOpen((now) => (now === "Пошук" ? null : "Пошук"));
    };
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("keydown", onKey); };
  }, [onWall]);

  const label = (name: string, icon: IconName) => (
    <>
      <Icon name={icon} />
      {name}
    </>
  );
  const searching = open === "Пошук" || pathname.startsWith("/search/") || pathname === "/add";

  return (
    <>
      <nav aria-label="Меню" className="menu">
        {!onWall && (
          <button type="button" aria-label={`Назад · ${previous}`} className={NAMED} onClick={back}>
            {label("Назад", "arrow-left")}
          </button>
        )}
        <Link to="/" className={NAMED} aria-current={onWall || pathname.startsWith("/title/") ? "page" : undefined}>{label("Колекція", "squares-four")}</Link>
        <button type="button" aria-haspopup="dialog" aria-expanded={open === "Пошук"} aria-current={searching ? "page" : undefined}
          className={NAMED} onClick={() => { setOpen("Пошук"); }}>{label("Пошук", "magnifying-glass")}</button>
        <Link to="/wait" className={NAMED} aria-current={pathname === "/wait" ? "page" : undefined}>{label("Автопошук", "clock")}</Link>
        <BellKey count={notices?.unread ?? unread} open={open === "Сповіщення"} onOpen={() => { setOpen("Сповіщення"); }} />
        <Link to="/account" aria-label="Налаштування" className={KEY} aria-current={pathname === "/account" ? "page" : undefined}>
          <Icon name="gear" />
        </Link>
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

function BellKey({ count, open, onOpen }: { count: number; open: boolean; onOpen: () => void }) {
  return (
    <button type="button" aria-label={count > 0 ? `Сповіщення, нових: ${String(count)}` : "Сповіщення"} aria-haspopup="dialog" aria-expanded={open}
      className={KEY} onClick={onOpen}>
      <Icon name="bell" />
      {count > 0 && <span aria-hidden="true" className="key-count">{count > 99 ? "99+" : count}</span>}
    </button>
  );
}
