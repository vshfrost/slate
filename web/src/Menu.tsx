import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router";

import { Icon, type IconName } from "./icons/Icon";
import { NoticesWindow } from "./notices/NoticesWindow";
import type { Notices } from "./notices/useNotices";
import { useStepBack } from "./place";
import { AddTorrent } from "./torrent/AddTorrent";
import { Window } from "./ui/Window";

const KEY = "key";
const NAMED = "key named";

// Назва сторінки для «Назад · …»: запис історії (`idx`) → назва його сторінки. Записи, яких не бачили, вважаємо колекцією.
const pages = new Map<number, string>();
const pageName = (pathname: string): string => {
  if (pathname.startsWith("/title/")) return "Картка";
  if (pathname === "/search" || pathname.startsWith("/search/")) return "Пошук";
  if (pathname === "/add") return "Відкрити .torrent";
  if (pathname === "/wait") return "Автопошук";
  if (pathname.startsWith("/settings/")) return "Налаштування";
  return "Колекція";
};

// Куди веде шестерня звідки її відкрили; колекція — до акаунтів, пошук — до мов.
function settingsFor(pathname: string, notices: boolean): string {
  if (notices) return "/settings/services";
  if (pathname.startsWith("/title/") || pathname.startsWith("/search/")) return "/settings/quality";
  if (pathname === "/add") return "/settings/limits";
  if (pathname === "/wait") return "/settings/schedule";
  if (pathname === "/") return "/settings/accounts";
  return "/settings/languages";
}

// Поле введення: «/» у ньому друкується.
const FIELD = "input, textarea, select, [contenteditable]";

// Меню завжди вгорі праворуч: «← Назад» (крім колекції), «Колекція», «Пошук» (/search), «Автопошук», дзвоник, шестерня (налаштування, /settings/…).
// Поточний розділ — aria-current="page". Імпорт .torrent (/add) відкривається з екрана пошуку й теж позначає «Пошук».
// notices — живі сповіщення дзвіночка; unread — лише число для лічильника, коли списку нема.
export function Menu({ unread = 0, notices }: { unread?: number; notices?: Notices }) {
  const [open, setOpen] = useState<string | null>(null);
  const { pathname } = useLocation();
  const back = useStepBack();
  const navigate = useNavigate();
  const index = (history.state as { idx?: number } | null)?.idx ?? 0;
  pages.set(index, pageName(pathname));
  const previous = pages.get(index - 1) ?? "Колекція";
  const onWall = pathname === "/";
  const inSettings = pathname.startsWith("/settings/");
  // Перехід на іншу адресу (зокрема «Колекція» поверх вікна) закриває вікна меню.
  const [seen, setSeen] = useState(pathname);
  if (seen !== pathname) {
    setSeen(pathname);
    setOpen(null);
  }

  // ⌘K і Ctrl+K відкривають екран пошуку з будь-якого місця, навіть з поля вводу; на самому екрані лише ставлять фокус у поле.
  // «/» — лише в колекції й не в полі введення.
  useEffect(() => {
    const search = () => {
      if (pathname === "/search") document.querySelector<HTMLElement>("[data-autofocus]")?.focus();
      else void navigate("/search");
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "/" && onWall && !event.metaKey && !event.ctrlKey && !event.altKey && !event.isComposing) {
        const inField = event.target instanceof Element && event.target.closest(FIELD) !== null;
        if (inField || document.querySelector('[role="dialog"]') !== null) return;
        event.preventDefault();
        search();
        return;
      }
      if (!(event.metaKey || event.ctrlKey) || event.altKey || event.shiftKey) return;
      if (event.code !== "KeyK" && event.key.toLowerCase() !== "k") return;
      event.preventDefault();
      if (!event.repeat) search();
    };
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("keydown", onKey); };
  }, [onWall, pathname, navigate]);

  const label = (name: string, icon: IconName) => (
    <>
      <Icon name={icon} />
      {name}
    </>
  );
  const searching = pathname.startsWith("/search") || pathname === "/add";

  return (
    <>
      <nav aria-label="Меню" className="menu">
        {!onWall && (
          <button type="button" aria-label={`Назад · ${previous}`} className={NAMED} onClick={back}>
            {label("Назад", "arrow-left")}
          </button>
        )}
        <Link to="/" className={NAMED} aria-current={onWall || pathname.startsWith("/title/") ? "page" : undefined}>{label("Колекція", "squares-four")}</Link>
        <Link to="/search" className={NAMED} aria-current={searching ? "page" : undefined}>{label("Пошук", "magnifying-glass")}</Link>
        <Link to="/wait" className={NAMED} aria-current={pathname === "/wait" ? "page" : undefined}>{label("Автопошук", "clock")}</Link>
        <BellKey count={notices?.unread ?? unread} open={open === "Сповіщення"} onOpen={() => { setOpen("Сповіщення"); }} />
        {inSettings ? (
          // У налаштуваннях шестерня повертає туди, звідки їх відкрили.
          <button type="button" aria-label="Налаштування" aria-current="page" className={KEY} onClick={back}>
            <Icon name="gear" />
          </button>
        ) : (
          <Link to={settingsFor(pathname, open === "Сповіщення")} aria-label="Налаштування" className={KEY}>
            <Icon name="gear" />
          </Link>
        )}
      </nav>
      <AddTorrent />
      {open === "Сповіщення" && notices !== undefined && <NoticesWindow notices={notices} onClose={() => { setOpen(null); }} />}
      {open !== null && !(open === "Сповіщення" && notices !== undefined) && (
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
