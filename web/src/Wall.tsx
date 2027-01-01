import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent, type MouseEvent } from "react";
import { Link, useNavigate } from "react-router";

import { loadWall, loadWallParts, reloadWall, WALL_PART, type WallItem, type WallPage } from "./api";
import { Icon, type IconName } from "./icons/Icon";
import { OUTAGES } from "./outages";
import { useKeepPlace, useSavedPlace } from "./place";
import { POLL_MS } from "./poll";
import { preloadCard, withinWait } from "./title/preload";
import { canAnimate, openCard, posterOf } from "./transition";
import { Button } from "./ui/Button";
import { EmptyState } from "./ui/EmptyState";
import { NoPoster } from "./ui/NoPoster";
import { titlesCount, wallCaption, wallStatus, type WallStatus } from "./wallStatus";
import { WallFilters } from "./WallFilters";
import { appliedCount, isNarrowed, NO_FILTERS, resetFilters, wallQuery, type Filters } from "./wallFilters";
import "./wall.css";

type State =
  | { kind: "loading" }
  | { kind: "error" }
  | { kind: "empty" }
  // raw — скільки тайтлів уже забрано з сервера (зсув наступної порції); на екрані їх може бути менше, якщо порції повторились.
  | { kind: "ready"; page: WallPage; raw: number; more: "idle" | "loading" | "error" };

// Що памʼятає стіна, коли з неї йдуть: фільтри й порядок, скільки тайтлів забрано, прокрутка й постер, на якому був фокус.
type Place = { filters: Filters; count: number; scroll: number; poster: string | null };

const focusedPoster = (): string | null =>
  document.activeElement?.closest(".wall-card")?.querySelector("[data-poster-of]")?.getAttribute("data-poster-of") ?? null;

// Головний екран: стіна постерів усього, що є в slate; довга стіна підвантажується під час прокрутки.
// `shown` — стіна на виду, а не під карткою.
export function Wall({ shown }: { shown: boolean }) {
  return (
    <section aria-labelledby="wall-title">
      <WallData shown={shown} />
    </section>
  );
}

function WallData({ shown }: { shown: boolean }) {
  const [state, setState] = useState<State>({ kind: "loading" });
  // Тайтли, чию картку відкрили: крапка «нове» зникає одразу, не чекаючи наступного оновлення стіни.
  const [opened, setOpened] = useState<ReadonlySet<string>>(new Set());
  const busy = useRef(false);
  const signal = useRef<AbortSignal | null>(null);
  const loaded = useRef(0);
  const live = useRef(false); // перше завантаження вдалося: стіну (і порожню) далі оновлюємо
  const queued = useRef(false); // низ досягнуто, доки йшов інший запит
  const saved = useSavedPlace("wall") as Place | undefined;
  const [filters, setFilters] = useState<Filters>(() => saved?.filters ?? NO_FILTERS);
  const [attempt, setAttempt] = useState(0); // «Повторити» після збою першої порції
  const [seen, setSeen] = useState(false); // стіна вже була на екрані: рядок фільтрів не зникає під час перезавантаження
  const [panel, setPanel] = useState(false);
  const until = useRef(saved?.count ?? 0); // повернулися: стільки тайтлів треба довантажити одразу; після першої порції — 0
  const queryKey = wallQuery(filters).toString();
  const query = useMemo(() => new URLSearchParams(queryKey), [queryKey]);
  const chosen = useRef<string | null>(null); // тайтл, чию картку відкривають: браузер міг не дати посиланню фокус

  // Запит частини: стан міняється лише у відповіді, тож його можна викликати з ефекту.
  const request = useCallback((initial: boolean) => {
    const current = signal.current;
    if (current === null || busy.current) return;
    busy.current = true;
    loadWallParts(loaded.current, initial ? until.current : 0, current, query).then(
      (result) => {
        // Відповідь на запит, який уже скасовано (змінили фільтр): її не показуємо й стану не чіпаємо.
        if (current.aborted) return;
        busy.current = false;
        live.current = true;
        if (initial) until.current = 0;
        if (result === null || (initial && result.page.items.length === 0)) {
          setState({ kind: "empty" });
          return;
        }
        const { page, end: raw, failed } = result;
        loaded.current = raw;
        setState((s) => {
          const before = s.kind === "ready" ? s.page.items : [];
          // Тайтли додаються й зникають, поки гортаємо: порція може почати з уже показаного.
          const known = new Set(before.map((entry) => entry.id));
          const fresh = page.items.filter((entry) => !known.has(entry.id) && known.add(entry.id));
          return { kind: "ready", page: { ...page, items: [...before, ...fresh] }, raw, more: failed ? "error" : "idle" };
        });
      },
      () => {
        if (current.aborted) return;
        busy.current = false;
        setState((s) => (s.kind === "ready" ? { ...s, more: "error" } : { kind: "error" }));
      },
    );
  }, [query]);

  // Стіна жива: відсотки скачування, значок «доступно» й прибрані (також з Telegram) тайтли оновлюються самі.
  // Оновлюється вже підвантажене, без зайвого: прокрутка й підвантаження не збиваються.
  useEffect(() => {
    const timer = setInterval(() => {
      const current = signal.current;
      if (current === null || busy.current || !live.current || document.hidden) return;
      busy.current = true;
      // Відкладене підвантаження йде після оновлення, вже з новим зсувом.
      const resume = () => {
        busy.current = false;
        if (!queued.current) return;
        queued.current = false;
        if (loaded.current > 0) request(false);
      };
      // Порожню стіну читаємо з першої частини: перечитувати в ній нема чого.
      (loaded.current === 0 ? loadWall(0, current, WALL_PART, query) : reloadWall(loaded.current, current, query)).then(
        (page) => {
          if (current.aborted) return;
          if (page !== null) {
            loaded.current = page.items.length;
            setState((s) => {
              if (page.items.length === 0) return { kind: "empty" };
              return { kind: "ready", page, raw: page.items.length, more: s.kind === "ready" ? s.more : "idle" };
            });
          }
          resume();
        },
        () => {
          if (!current.aborted) resume(); // збій оновлення лишає на екрані те, що вже є
        },
      );
    }, POLL_MS);
    return () => { clearInterval(timer); };
  }, [request, query]);

  const loadMore = useCallback(() => {
    setState((s) => (s.kind === "ready" ? { ...s, more: "loading" } : s));
    if (busy.current) queued.current = true;
    else request(false);
  }, [request]);

  useEffect(() => {
    const controller = new AbortController();
    signal.current = controller.signal;
    request(true);
    return () => {
      controller.abort();
      busy.current = false;
      queued.current = false;
      loaded.current = 0;
      live.current = false;
    };
  }, [request, attempt]);

  // Інші фільтри чи порядок — список із першої порції; запит зі старими параметрами скасовує ефект вище.
  const change = (next: Filters) => {
    until.current = 0;
    setFilters(next);
    setState({ kind: "loading" });
    window.scrollTo(0, 0);
  };
  const retry = () => {
    setState({ kind: "loading" });
    setAttempt((n) => n + 1);
  };
  if (state.kind === "ready" && !seen) setSeen(true);

  useKeepPlace<Place>(
    "wall",
    shown && state.kind === "ready",
    () => {
      const poster = chosen.current ?? focusedPoster();
      chosen.current = null;
      return { filters, count: loaded.current, scroll: window.scrollY, poster };
    },
    (place) => {
      window.scrollTo(0, place.scroll);
      if (place.poster !== null) posterOf(place.poster)?.closest("a")?.focus({ preventScroll: true });
    },
  );

  const sentinel = useRef<HTMLDivElement>(null);
  const waiting = state.kind === "ready" && state.more === "idle" && state.raw < state.page.total;
  const count = state.kind === "ready" ? state.page.items.length : 0;
  useEffect(() => {
    const node = sentinel.current;
    if (!waiting || node === null) return;
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) loadMore();
      },
      { rootMargin: "800px 0px" },
    );
    observer.observe(node);
    return () => { observer.disconnect(); };
  }, [waiting, count, loadMore]);

  const narrowed = isNarrowed(filters);
  const onKeyDown = (event: KeyboardEvent<HTMLElement>) => {
    const step = ARROWS[event.key];
    if (step === undefined || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    const cards = Array.from(event.currentTarget.querySelectorAll<HTMLElement>("a.wall-card"));
    const at = cards.findIndex((card) => card === event.target);
    const next = cards[at + step];
    if (at < 0 || next === undefined) return;
    event.preventDefault();
    next.focus();
  };

  return (
    <>
      <div className="wall-head">
        <h1 id="wall-title">Колекція</h1>
        {state.kind === "ready" && <span className="wall-total" aria-live="polite">{titlesCount(state.page.total)}</span>}
      </div>
      {(seen || narrowed || filters.sort !== NO_FILTERS.sort) && (
        <WallFilters filters={filters} applied={appliedCount(filters)} open={panel} onOpen={setPanel} onChange={change} />
      )}
      <WallBody state={state} opened={opened} narrowed={narrowed} retry={retry} loadMore={loadMore} sentinel={sentinel} onKeyDown={onKeyDown}
        reset={() => { change(resetFilters(filters)); }} onOpen={(id) => {
          chosen.current = id;
          setOpened((set) => new Set(set).add(id));
        }} />
    </>
  );
}

// Стрілки по сітці з чотирьох колонок: на скільки постерів зсунути фокус.
const ARROWS: Partial<Record<string, number>> = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -4, ArrowDown: 4 };

function WallBody({ state, opened, narrowed, retry, reset, loadMore, sentinel, onOpen, onKeyDown }: {
  state: State;
  opened: ReadonlySet<string>;
  narrowed: boolean;
  retry: () => void;
  reset: () => void;
  onKeyDown: (event: KeyboardEvent<HTMLElement>) => void;
  loadMore: () => void;
  sentinel: React.RefObject<HTMLDivElement | null>;
  onOpen: (id: string) => void;
}) {
  switch (state.kind) {
    case "loading":
      return <EmptyState>Завантаження…</EmptyState>;
    case "empty":
      return narrowed ? (
        <EmptyState>
          Нічого за цими фільтрами <Button className="ml-4" onClick={reset}>Скинути</Button>
        </EmptyState>
      ) : (
        <EmptyState>Тут поки нічого немає</EmptyState>
      );
    case "error":
      return (
        <div role="alert" className="flex items-center gap-4 px-8 py-8 text-danger">
          <p>Не вдалося завантажити. Перевір, що slate працює, і спробуй ще раз.</p>
          <Button onClick={retry}>Повторити</Button>
        </div>
      );
    case "ready":
      return (
        <>
          {state.page.unavailable.length > 0 && (
            <div className="px-8 pt-4 text-muted">
              {state.page.unavailable.map((source) => (
                <p key={source}>{OUTAGES[source] ?? `${source} не відповідає.`}</p>
              ))}
            </div>
          )}
          <ul aria-label="Тайтли" className="wall" onKeyDown={onKeyDown}>
            {state.page.items.map((entry) => {
              const item = entry.unopened && opened.has(entry.id) ? { ...entry, unopened: false } : entry;
              return (
                <li key={item.id}>
                  <Card item={item} onOpen={() => { onOpen(item.id); }} />
                </li>
              );
            })}
          </ul>
          <div ref={sentinel} aria-hidden="true" className="h-px" />
          {state.more === "idle" && state.raw < state.page.total && (
            <div className="wall-more">
              <Button onClick={loadMore}>Показати ще</Button>
            </div>
          )}
          {state.more === "error" && (
            <div role="alert" className="flex items-center gap-4 px-8 py-6 text-danger">
              <p>Не вдалося підвантажити решту стіни.</p>
              <Button onClick={() => { loadMore(); }}>Повторити</Button>
            </div>
          )}
        </>
      );
  }
}

// Тайтл лише з історії (нема роздачі, жодного стану) — приглушений.
function isHistorical(item: WallItem): boolean {
  return !item.available && item.downloading === null && item.problem === null && !item.unopened && !item.new_episodes && !item.found;
}

const STATE_ICONS: Partial<Record<WallStatus["kind"], IconName>> = { problem: "warning-circle", downloading: "download-simple", watched: "check" };

// Напис про стан внизу постера: справжній текст, тож його читає і читач екрана.
function StateLabel({ item }: { item: WallItem }) {
  const status = wallStatus(item);
  if (status === null) return null;
  const icon = STATE_ICONS[status.kind];
  return (
    <>
      <span className={`wall-state wall-state-${status.kind}`}>
        {icon !== undefined && <Icon name={icon} />}
        {status.text}
      </span>
      {item.downloading !== null && item.problem === null && (
        <span aria-hidden="true" className="wall-meter">
          <span className="wall-meter-fill" style={{ width: `${String(Math.round(item.downloading))}%` }} />
        </span>
      )}
    </>
  );
}

function Card({ item, onOpen }: { item: WallItem; onOpen: () => void }) {
  const navigate = useNavigate();
  const [broken, setBroken] = useState(false);
  const to = `/title/${encodeURIComponent(item.id)}`;
  const historical = isHistorical(item);
  const caption = wallCaption(item);
  const placeholder = item.poster === null || broken;
  // Звичайний клік розгортає постер у картку; клік із Ctrl, Shift чи середня кнопка лишаються браузеру.
  const open = (event: MouseEvent<HTMLAnchorElement>) => {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    onOpen();
    const link = event.currentTarget;
    openCard(link, () => navigate(to, { flushSync: true }), canAnimate() ? withinWait(preloadCard(item.id)) : undefined);
  };
  return (
    <Link to={to} className={`wall-card${historical ? " wall-muted" : ""}`} onClick={open}>
      {placeholder ? (
        <NoPoster alt={item.title} className="wall-poster" data-poster-of={item.id} />
      ) : (
        <img src={item.poster ?? undefined} alt="" className="wall-poster" data-poster-of={item.id} loading="lazy" onError={() => { setBroken(true); }} />
      )}
      <span className="wall-foot">
        {/* Заглушка вже несе назву в alt: другий раз її читач екрана не чує. */}
        <span className="wall-title" aria-hidden={placeholder ? true : undefined}>
          <span className="wall-name">{item.title}</span>
          {caption !== "" && <small aria-hidden="true">{caption}</small>}
        </span>
        <StateLabel item={item} />
      </span>
      {item.available && <span className="sr-only">Доступно</span>}
      {item.available && <Icon name="play" className="wall-play" />}
    </Link>
  );
}
