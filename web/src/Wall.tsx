import { useCallback, useEffect, useRef, useState, type MouseEvent } from "react";
import { Link, useNavigate } from "react-router";

import { loadWall, reloadWall, type Narrow, type WallItem, type WallPage } from "./api";
import { Icon } from "./icons/Icon";
import { OUTAGES } from "./outages";
import { POLL_MS } from "./poll";
import { FILTERS, isNarrowed, matchesWords, useNarrow } from "./search/narrow";
import { useStartSearch } from "./search/useStartSearch";
import { preloadCard, withinWait } from "./title/preload";
import { canAnimate, openCard } from "./transition";
import { Badge } from "./ui/Badge";
import { Button } from "./ui/Button";
import { EmptyState } from "./ui/EmptyState";
import { NoPoster } from "./ui/NoPoster";
import { loadWaitlist } from "./waitlist/api";
import type { WaitItem } from "./waitlist/types";
import "./wall.css";

type State =
  | { kind: "loading" }
  | { kind: "error" }
  | { kind: "empty" }
  // raw — скільки тайтлів уже забрано з сервера (зсув наступної порції); на екрані їх може бути менше, якщо порції повторились.
  | { kind: "ready"; page: WallPage; raw: number; more: "idle" | "loading" | "error" };

// Головний екран: стіна постерів усього, що є в slate; довга стіна підвантажується під час прокрутки.
export function Wall() {
  const [attempt, setAttempt] = useState(0);
  const { applied } = useNarrow();
  return (
    <section aria-labelledby="wall-title">
      <h1 id="wall-title" className="sr-only">
        Тайтли
      </h1>
      {/* key: повтор чи інший пошук чи фільтр перемонтовує завантаження, без ручного скидання стану. */}
      <WallData key={`${String(attempt)}|${applied.filter}|${applied.q}`} narrow={applied} retry={() => { setAttempt(attempt + 1); }} />
    </section>
  );
}

function WallData({ retry, narrow }: { retry: () => void; narrow: Narrow }) {
  const [state, setState] = useState<State>({ kind: "loading" });
  // Збіги з листа очікування: лише коли є запит; `null` — ще читаємо.
  // Тайтли, чию картку відкрили: крапка «нове» зникає одразу, не чекаючи наступного оновлення стіни.
  const [opened, setOpened] = useState<ReadonlySet<string>>(new Set());
  const [waitMatches, setWaitMatches] = useState<WaitItem[] | null>(narrow.q === "" ? [] : null);
  const busy = useRef(false);
  const signal = useRef<AbortSignal | null>(null);
  const loaded = useRef(0);
  const shown = useRef(false); // перше завантаження вдалося: стіну (і порожню) далі оновлюємо
  const queued = useRef(false); // низ досягнуто, доки йшов інший запит

  // Запит частини: стан міняється лише у відповіді, тож його можна викликати з ефекту.
  const request = useCallback((initial: boolean) => {
    const current = signal.current;
    if (current === null || busy.current) return;
    busy.current = true;
    loadWall(loaded.current, current, undefined, narrow).then(
      (page) => {
        busy.current = false;
        shown.current = true;
        if (page === null || (initial && page.items.length === 0)) {
          setState({ kind: "empty" });
          return;
        }
        loaded.current += page.items.length;
        const raw = loaded.current;
        setState((s) => {
          const before = s.kind === "ready" ? s.page.items : [];
          // Тайтли додаються й зникають, поки гортаємо: порція може почати з уже показаного.
          const known = new Set(before.map((entry) => entry.id));
          const fresh = page.items.filter((entry) => !known.has(entry.id));
          return { kind: "ready", page: { ...page, items: [...before, ...fresh] }, raw, more: "idle" };
        });
      },
      () => {
        busy.current = false;
        if (current.aborted) return;
        setState((s) => (s.kind === "ready" ? { ...s, more: "error" } : { kind: "error" }));
      },
    );
  }, [narrow]);

  // Стіна жива: відсотки скачування, значок «доступно» й прибрані (також з Telegram) тайтли оновлюються самі.
  // Оновлюється вже підвантажене, без зайвого: прокрутка й підвантаження не збиваються.
  useEffect(() => {
    const timer = setInterval(() => {
      const current = signal.current;
      if (current === null || busy.current || !shown.current || document.hidden) return;
      busy.current = true;
      // Відкладене підвантаження йде після оновлення, вже з новим зсувом.
      const resume = () => {
        busy.current = false;
        if (!queued.current) return;
        queued.current = false;
        if (loaded.current > 0) request(false);
      };
      // Порожню стіну читаємо з першої частини: перечитувати в ній нема чого.
      (loaded.current === 0 ? loadWall(0, current, undefined, narrow) : reloadWall(loaded.current, current, narrow)).then(
        (page) => {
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
  }, [request, narrow]);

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
    };
  }, [request]);

  useEffect(() => {
    if (narrow.q === "") return;
    const controller = new AbortController();
    loadWaitlist(controller.signal).then(
      (list) => { setWaitMatches(list.filter((entry) => matchesWords(`${entry.title} ${String(entry.year ?? "")}`, narrow.q))); },
      () => { if (!controller.signal.aborted) setWaitMatches([]); },
    );
    return () => { controller.abort(); };
  }, [narrow.q]);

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

  const narrowed = isNarrowed(narrow);
  const total = state.kind === "ready" ? state.page.total : 0;
  const waitGroup = waitMatches !== null && waitMatches.length > 0 ? <WaitGroup items={waitMatches} /> : null;

  switch (state.kind) {
    case "loading":
      return <EmptyState>Завантаження…</EmptyState>;
    case "empty":
      if (!narrowed) return <EmptyState>Тут поки нічого немає</EmptyState>;
      return (
        <>
          <NarrowBar narrow={narrow} total={0} />
          {waitGroup}
          {waitMatches !== null && waitMatches.length === 0 && <NoMatches query={narrow.q} />}
        </>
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
          {narrowed && <NarrowBar narrow={narrow} total={total} />}
          {state.page.unavailable.length > 0 && (
            <div className="px-8 pt-4 text-muted">
              {state.page.unavailable.map((source) => (
                <p key={source}>{OUTAGES[source] ?? `${source} не відповідає.`}</p>
              ))}
            </div>
          )}
          <ul aria-label="Тайтли" className="wall">
            {state.page.items.map((entry) => {
              const item = entry.unopened && opened.has(entry.id) ? { ...entry, unopened: false } : entry;
              return (
                <li key={item.id}>
                  <Card item={item} onOpen={() => { setOpened((set) => new Set(set).add(item.id)); }} />
                </li>
              );
            })}
          </ul>
          <div ref={sentinel} aria-hidden="true" className="h-px" />
          {state.more === "error" && (
            <div role="alert" className="flex items-center gap-4 px-8 py-6 text-danger">
              <p>Не вдалося підвантажити решту стіни.</p>
              <Button onClick={() => { loadMore(); }}>Повторити</Button>
            </div>
          )}
          {waitGroup}
        </>
      );
  }
}

// Над звуженою стіною: що саме діє й скільки знайдено; хрестик скидає і пошук, і фільтр.
function NarrowBar({ narrow, total }: { narrow: Narrow; total: number }) {
  const { reset } = useNarrow();
  const label = [
    narrow.filter === "all" ? null : FILTERS.find((filter) => filter.code === narrow.filter)?.label,
    narrow.q === "" ? null : `«${narrow.q}»`,
    String(total),
  ].filter((part) => part != null).join(" · ");
  return (
    <div className="flex items-center gap-4 px-8 pt-6 text-muted">
      <p>{label}</p>
      <Button variant="ghost" aria-label="Скинути пошук та фільтри" onClick={reset}>
        <Icon name="x" size={18} />
      </Button>
    </div>
  );
}

// Нічого не знайдено: так і сказано. Із запитом є вихід — шукати в мережі.
function NoMatches({ query }: { query: string }) {
  const { start, busy, error } = useStartSearch(() => undefined);
  const { panelOpen } = useNarrow();
  if (query === "") return <EmptyState>Немає таких тайтлів</EmptyState>;
  return (
    <div className="grid justify-items-center gap-4">
      <EmptyState>Збігів немає</EmptyState>
      {/* Під відкритим вікном пошуку така кнопка вже є в самому вікні. */}
      {!panelOpen && <Button variant="primary" disabled={busy} onClick={() => { start(query); }}>Знайти в мережі</Button>}
      {error !== undefined && <p role="alert" className="text-danger">{error}</p>}
    </div>
  );
}

// Збіги з листа очікування — окремою групою під стіною; у картку їм іти нікуди, тож вони відкривають умови запису, а закриття вертає на стіну.
function WaitGroup({ items }: { items: WaitItem[] }) {
  return (
    <section aria-labelledby="wall-wait" className="pt-8">
      <h2 id="wall-wait" className="px-8 pb-2 font-heading text-xl">{`Лист очікування · ${String(items.length)}`}</h2>
      <ul aria-label="Лист очікування" className="wall">
        {items.map((entry) => (
          <li key={entry.id}>
            <Link to={{ pathname: "/wait", search: `?entry=${encodeURIComponent(entry.id)}` }} state={{ from: "/" }} className="wall-card">
              {entry.poster === null ? <NoPoster className="wall-poster" /> : <img src={entry.poster} alt="" className="wall-poster" loading="lazy" />}
              <span className="wall-title">{entry.title}</span>
              <span className="wall-badges"><Badge state="waiting" /></span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}

// Що малювати на постері: один значок за пріоритетом — помилка, скачування, нове, переглянуто.
// Тайтл лише з історії (нема роздачі, жодного стану) — приглушений і без значків.
function isHistorical(item: WallItem): boolean {
  return !item.available && item.downloading === null && item.problem === null && !item.unopened && !item.new_episodes && !item.found;
}

function Mark({ item }: { item: WallItem }) {
  if (item.problem !== null) {
    return (
      <span role="img" aria-label="Помилка скачування" className="wall-mark wall-mark-error">
        <Icon name="download-simple" />
        <Icon name="warning-circle" className="wall-fail" />
      </span>
    );
  }
  if (item.downloading !== null) {
    const percent = Math.round(item.downloading);
    return (
      <>
        <span role="img" aria-label={`Скачується, ${String(percent)}%`} className="wall-mark">
          <Icon name="download-simple" />
        </span>
        <span aria-hidden="true" className="wall-meter">
          <span className="wall-meter-fill" style={{ width: `${String(percent)}%` }} />
        </span>
      </>
    );
  }
  if (item.new_episodes || item.unopened) {
    return <span role="img" aria-label={item.new_episodes ? "Нові серії" : "Нове"} className="wall-mark wall-dot" />;
  }
  if (item.watched) {
    return (
      <span role="img" aria-label="Переглянуто" className="wall-mark">
        <Icon name="check" />
      </span>
    );
  }
  return null;
}

function Card({ item, onOpen }: { item: WallItem; onOpen: () => void }) {
  const navigate = useNavigate();
  const [broken, setBroken] = useState(false);
  const to = `/title/${encodeURIComponent(item.id)}`;
  const historical = isHistorical(item);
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
      {/* Заглушка вже несе назву в alt: другий раз її читач екрана не чує. */}
      <span className="wall-title" aria-hidden={placeholder ? true : undefined}>
        <span className="wall-name">{item.title}</span>
        {item.year !== null && <small aria-hidden="true">{item.year}</small>}
      </span>
      {item.available && <span className="sr-only">Доступно</span>}
      {item.available && <Icon name="play" className="wall-play" />}
      {!historical && <Mark item={item} />}
    </Link>
  );
}
