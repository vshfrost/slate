import { useCallback, useEffect, useRef, useState, type MouseEvent } from "react";
import { Link, useNavigate } from "react-router";

import { loadWall, reloadWall, type WallItem, type WallPage } from "./api";
import { OUTAGES } from "./outages";
import { POLL_MS } from "./poll";
import { preloadCard, withinWait } from "./title/preload";
import { canAnimate, openCard } from "./transition";
import { Badge } from "./ui/Badge";
import { Button } from "./ui/Button";
import { EmptyState } from "./ui/EmptyState";
import { NoPoster } from "./ui/NoPoster";

type State =
  | { kind: "loading" }
  | { kind: "error" }
  | { kind: "empty" }
  | { kind: "ready"; page: WallPage; more: "idle" | "loading" | "error" };

// Головний екран: стіна постерів усього, що є в slate; довга стіна підвантажується під час прокрутки.
export function Wall() {
  const [attempt, setAttempt] = useState(0);
  return (
    <section aria-labelledby="wall-title">
      <h1 id="wall-title" className="sr-only">
        Тайтли
      </h1>
      {/* key: повтор перемонтовує завантаження, без ручного скидання стану. */}
      <WallData key={attempt} retry={() => { setAttempt(attempt + 1); }} />
    </section>
  );
}

function WallData({ retry }: { retry: () => void }) {
  const [state, setState] = useState<State>({ kind: "loading" });
  const busy = useRef(false);
  const signal = useRef<AbortSignal | null>(null);
  const loaded = useRef(0);

  // Запит частини: стан міняється лише у відповіді, тож його можна викликати з ефекту.
  const request = useCallback((initial: boolean) => {
    const current = signal.current;
    if (current === null || busy.current) return;
    busy.current = true;
    loadWall(loaded.current, current).then(
      (page) => {
        busy.current = false;
        if (page === null || (initial && page.items.length === 0)) {
          setState({ kind: "empty" });
          return;
        }
        loaded.current += page.items.length;
        setState((s) => {
          const before = s.kind === "ready" ? s.page.items : [];
          return { kind: "ready", page: { ...page, items: [...before, ...page.items] }, more: "idle" };
        });
      },
      () => {
        busy.current = false;
        if (current.aborted) return;
        setState((s) => (s.kind === "ready" ? { ...s, more: "error" } : { kind: "error" }));
      },
    );
  }, []);

  // Стіна жива: відсотки скачування, значок «доступно» й прибрані (також з Telegram) тайтли оновлюються самі.
  // Оновлюється вже підвантажене, без зайвого: прокрутка й підвантаження не збиваються.
  useEffect(() => {
    const timer = setInterval(() => {
      const current = signal.current;
      if (current === null || busy.current || loaded.current === 0 || document.hidden) return;
      busy.current = true;
      reloadWall(loaded.current, current).then(
        (page) => {
          busy.current = false;
          if (page === null) return;
          loaded.current = page.items.length;
          setState((s) => (s.kind === "ready" ? { kind: "ready", page, more: s.more } : s));
        },
        () => {
          busy.current = false; // збій оновлення лишає на екрані те, що вже є
        },
      );
    }, POLL_MS);
    return () => { clearInterval(timer); };
  }, []);

  const loadMore = useCallback(() => {
    if (busy.current) return;
    setState((s) => (s.kind === "ready" ? { ...s, more: "loading" } : s));
    request(false);
  }, [request]);

  useEffect(() => {
    const controller = new AbortController();
    signal.current = controller.signal;
    request(true);
    return () => {
      controller.abort();
      busy.current = false;
    };
  }, [request]);

  const sentinel = useRef<HTMLDivElement>(null);
  const waiting = state.kind === "ready" && state.more === "idle" && state.page.items.length < state.page.total;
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

  switch (state.kind) {
    case "loading":
      return <EmptyState>Завантаження…</EmptyState>;
    case "empty":
      return <EmptyState>Тут поки нічого немає</EmptyState>;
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
          <ul aria-label="Тайтли" className="wall">
            {state.page.items.map((item) => (
              <li key={item.id}>
                <Card item={item} />
              </li>
            ))}
          </ul>
          <div ref={sentinel} aria-hidden="true" className="h-px" />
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

function Card({ item }: { item: WallItem }) {
  const navigate = useNavigate();
  const to = `/title/${encodeURIComponent(item.id)}`;
  // Звичайний клік розгортає постер у картку; клік із Ctrl, Shift чи середня кнопка лишаються браузеру.
  const open = (event: MouseEvent<HTMLAnchorElement>) => {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    const link = event.currentTarget;
    openCard(link, () => navigate(to, { flushSync: true }), canAnimate() ? withinWait(preloadCard(item.id)) : undefined);
  };
  return (
    <Link to={to} className="wall-card" onClick={open}>
      {item.poster === null ? (
        <NoPoster className="wall-poster" data-poster-of={item.id} />
      ) : (
        <img src={item.poster} alt="" className="wall-poster" data-poster-of={item.id} loading="lazy" />
      )}
      <span className="wall-title">{item.title}</span>
      <span className="wall-badges">
        {item.available && <Badge state="available" />}
        {item.downloading !== null && <Badge state="downloading" percent={item.downloading} />}
        {item.watched && <Badge state="watched" />}
        {item.found && <Badge state="found" />}
        {item.wishlist && <Badge state="wishlist" />}
      </span>
    </Link>
  );
}
