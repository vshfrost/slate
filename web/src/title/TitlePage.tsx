import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router";

import { loadSection, type Loaded } from "../api";
import { Icon } from "../icons/Icon";
import { cardPath, takePreloaded } from "./preload";
import { OUTAGES } from "../outages";
import { POLL_MS } from "../poll";
import { closeCard } from "../transition";
import { Badge } from "../ui/Badge";
import { Button } from "../ui/Button";
import { EmptyState } from "../ui/EmptyState";
import { NoPoster } from "../ui/NoPoster";
import { Tabs } from "../ui/Tabs";
import { DownloadBlock } from "./DownloadBlock";
import { FileTab } from "./FileTab";
import { FoundActions } from "./FoundActions";
import * as fmt from "./format";
import { HistoryTab } from "./HistoryTab";
import { NoteTab } from "./NoteTab";
import { NEW_TAB, PlayActions } from "./PlayActions";
import { OtherRelease } from "./OtherRelease";
import { RemoveActions } from "./RemoveActions";
import { SeriesStatus } from "./SeriesStatus";
import type { Release, TitleCard } from "./types";

type State = { kind: "loading" } | { kind: "error" } | Loaded;

// Повна картка тайтла `/title/<id>`: на весь екран поверх стіни, яка лишається під нею.
export function TitlePage() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const [attempt, setAttempt] = useState(0);
  const root = useRef<HTMLDivElement>(null);

  const close = () => { closeCard(id, () => navigate("/", { flushSync: true })); };
  const closeRef = useRef(close);
  useEffect(() => {
    closeRef.current = close;
  });

  useEffect(() => {
    root.current?.focus({ preventScroll: true });
    // Escape закриває картку, якщо над нею нема вікна меню: воно закривається першим.
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape" && document.querySelector('[role="dialog"]') === null) closeRef.current();
    };
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("keydown", onKey); };
  }, []);

  return (
    <div ref={root} tabIndex={-1} role="region" aria-label="Картка тайтла" className="title-card">
      <Button variant="ghost" aria-label="Закрити" className="title-close" onClick={close}>
        <Icon name="x" />
        <kbd className="text-sm text-muted">esc</kbd>
      </Button>
      {/* key: повтор перемонтовує завантаження, без ручного скидання стану. */}
      <TitleData key={`${id}#${String(attempt)}`} id={id} retry={() => { setAttempt(attempt + 1); }} />
    </div>
  );
}

function TitleData({ id, retry }: { id: string; retry: () => void }) {
  const [state, setState] = useState<State>(() => takePreloaded(id) ?? { kind: "loading" });
  const [preset] = useState(state.kind);

  useEffect(() => {
    if (preset === "ready") return;
    const controller = new AbortController();
    loadSection(cardPath(id), controller.signal).then(
      (loaded) => { setState(loaded); },
      () => { if (!controller.signal.aborted) setState({ kind: "error" }); },
    );
    return () => { controller.abort(); };
  }, [id, preset]);

  // Картка живе: скачування, ремукс і прибирання (також з Telegram) видно без перезавантаження.
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);
  const reload = useCallback(() => {
    loadSection(cardPath(id), new AbortController().signal).then(
      (loaded) => { if (alive.current) setState(loaded); },
      () => undefined, // збій оновлення лишає на екрані те, що вже є
    );
  }, [id]);
  const ready = state.kind === "ready";
  useEffect(() => {
    if (!ready) return;
    const timer = setInterval(() => { if (!document.hidden) reload(); }, POLL_MS);
    return () => { clearInterval(timer); };
  }, [ready, reload]);

  if (state.kind === "ready") return <Content card={state.data as TitleCard} reload={reload} />;
  // Поки картки нема, розділ усе одно має заголовок: назва тайтла невідома.
  return (
    <>
      <h1 className="sr-only">Тайтл</h1>
      {state.kind === "loading" && <EmptyState>Завантаження…</EmptyState>}
      {state.kind === "empty" && <EmptyState>Тайтла вже нема. Його могли прибрати.</EmptyState>}
      {state.kind === "error" && (
        <div role="alert" className="flex items-center gap-4 px-8 py-8 text-danger">
          <p>Не вдалося завантажити. Перевір, що slate працює, і спробуй ще раз.</p>
          <Button onClick={retry}>Повторити</Button>
        </div>
      )}
    </>
  );
}

const KIND = { movie: "Фільм", tv: "Серіал" } as const;

// Активна роздача фільму одна: перша не замінена. Заміщені лишаються лише в «Історії».
const activeOf = (card: TitleCard): Release | undefined => card.releases.find((r) => !r.replaced) ?? card.releases[0];

function Content({ card, reload }: { card: TitleCard; reload: () => void }) {
  // Серіал до картки сезонів (SL-195): роздачі різних сезонів, як і раніше, вибирає перемикач. Вибір тримає id, а не місце.
  const seasons = card.kind === "tv";
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const release = seasons ? (card.releases.find((r) => r.id === selectedId) ?? card.releases[0]) : activeOf(card);
  const hasState = card.available || card.downloading !== null || card.watched || card.found !== null || card.wishlist;

  return (
    <article aria-labelledby="title-name" className="title-grid">
      {card.poster === null ? (
        <NoPoster className="title-poster" data-vt="poster" />
      ) : (
        <img src={card.poster} alt="" className="title-poster" data-vt="poster" />
      )}
      <div className="title-main">
        {card.unavailable.map((source) => (
          <p key={source} className="mb-2 text-muted">{OUTAGES[source] ?? `${source} не відповідає.`}</p>
        ))}
        <p className="flex flex-wrap gap-x-4 gap-y-1 text-muted">
          {card.kind !== null && <span>{KIND[card.kind]}</span>}
          <span>{card.year === null ? `Рік: ${fmt.UNKNOWN}` : card.year}</span>
          <span>{card.genres === null ? `Жанр: ${fmt.UNKNOWN}` : card.genres.join(", ")}</span>
          {card.kind !== "tv" && <span>{card.runtime_min === null ? `Тривалість: ${fmt.UNKNOWN}` : fmt.runtime(card.runtime_min)}</span>}
        </p>
        <h1 id="title-name" title={card.title} className="title-name">{card.title}</h1>
        <div role="group" aria-label="Стан" className="mt-3 flex flex-wrap items-center gap-2">
          {card.available && <Badge state="available" />}
          {card.downloading !== null && <Badge state="downloading" percent={card.downloading} />}
          {card.watched && <Badge state="watched" />}
          {card.found !== null && <Badge state="found" />}
          {card.wishlist && <Badge state="wishlist" />}
          {card.running && <span className="rounded-full bg-secondary px-2 text-sm">Ще виходить</span>}
          {!hasState && <span className="text-muted">Поки не на телевізорі</span>}
        </div>
        {card.last_played !== null && <p className="mt-2 text-muted">{fmt.lastPlayed(card.last_played)}</p>}
        <p className="mt-4">{card.overview ?? "Опису нема"}</p>
        {card.found !== null && <FoundActions found={card.found} />}
        {seasons && card.releases.length > 1 && (
          <div role="group" aria-label="Роздача" className="mt-5 flex flex-wrap gap-2">
            {card.releases.map((r) => (
              <Button key={r.id} variant={r === release ? "primary" : "secondary"} aria-pressed={r === release} onClick={() => { setSelectedId(r.id); }}>
                {r.name}
              </Button>
            ))}
          </div>
        )}
        <div className="mt-5 flex flex-wrap items-center gap-2">
          <a className="btn" href={card.info_url} {...NEW_TAB}>
            <span className="inline-flex items-center gap-2">TMDB<Icon name="arrow-up-right" size={18} /></span>
          </a>
          <PlayActions card={card} release={release} />
          <OtherRelease card={card} release={release} />
          {release !== undefined && <RemoveActions release={release} reload={reload} />}
        </div>
        {/* key: відкрите питання «Перестати стежити» не переходить на іншу роздачу. */}
        {release !== undefined && <SeriesStatus key={release.id} release={release} onChanged={reload} />}
        {release?.download != null && <div className="mt-4"><DownloadBlock download={release.download} /></div>}
      </div>
      <div className="title-tabs">
        <Tabs
          label="Дані тайтла"
          tabs={[
            { id: "note", label: "Нотатка", content: <NoteTab id={card.id} note={card.note} /> },
            { id: "file", label: "Файл", content: release === undefined ? <p>Роздач немає</p> : <FileTab release={release} /> },
            { id: "history", label: "Історія", content: <HistoryTab card={card} /> },
          ]}
        />
      </div>
    </article>
  );
}
