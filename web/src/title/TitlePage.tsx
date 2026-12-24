import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { useNavigate, useParams } from "react-router";

import { loadSection, type Loaded } from "../api";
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
import { PlayActions } from "./PlayActions";
import { ReleaseActions } from "./ReleaseActions";
import { SeriesStatus } from "./SeriesStatus";
import type { TitleCard } from "./types";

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
        <svg viewBox="0 0 24 24" className="size-6 fill-none stroke-current stroke-[1.25]" aria-hidden="true" strokeLinecap="round">
          <path d="M6 6l12 12M18 6 6 18" />
        </svg>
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
      {state.kind === "empty" && <EmptyState>Тут поки нічого немає</EmptyState>}
      {state.kind === "error" && (
        <div role="alert" className="flex items-center gap-4 px-8 py-8 text-danger">
          <p>Не вдалося завантажити. Перевір, що slate працює, і спробуй ще раз.</p>
          <Button onClick={retry}>Повторити</Button>
        </div>
      )}
    </>
  );
}

const plain = (known: string | null, label: string): ReactNode => known ?? `${label}: ${fmt.UNKNOWN}`;

function Content({ card, reload }: { card: TitleCard; reload: () => void }) {
  // Вибір тримає id роздачі, а не місце: список може змінитися, поки людина дивиться.
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const release = card.releases.find((r) => r.id === selectedId) ?? card.releases[0];
  const languages = release?.audio_languages;
  const hasState = card.available || card.downloading !== null || card.watched || card.found !== null || card.wishlist;

  return (
    <article aria-labelledby="title-name" className="title-grid">
      {card.poster === null ? (
        <NoPoster className="title-poster" data-vt="poster" />
      ) : (
        <img src={card.poster} alt="" className="title-poster" data-vt="poster" />
      )}
      <div className="min-w-0">
        {card.unavailable.map((source) => (
          <p key={source} className="mb-2 text-muted">{OUTAGES[source] ?? `${source} не відповідає.`}</p>
        ))}
        <h1 id="title-name" className="text-4xl leading-tight">{card.title}</h1>
        <p className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-muted">
          <span>{card.year === null ? `Рік: ${fmt.UNKNOWN}` : card.year}</span>
          <span>{plain(release?.quality ?? null, "Якість")}</span>
          <span>
            {languages === null || languages === undefined
              ? `Мови аудіо: ${fmt.UNKNOWN}`
              : languages.length === 0
                ? "Мови аудіо: немає"
                : languages.join(", ")}
          </span>
        </p>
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
        {card.found !== null && <FoundActions found={card.found} />}
        {card.releases.length > 1 && (
          <div role="group" aria-label="Роздача" className="mt-6 flex flex-wrap gap-2">
            {card.releases.map((r) => (
              <Button key={r.id} variant={r === release ? "primary" : "secondary"} aria-pressed={r === release} onClick={() => { setSelectedId(r.id); }}>
                {r.name}
              </Button>
            ))}
          </div>
        )}
        <PlayActions card={card} release={release} />
        {/* key: відкрите питання «Перестати стежити» не переходить на іншу роздачу. */}
        {release !== undefined && <SeriesStatus key={release.id} release={release} onChanged={reload} />}
        {release?.download != null && <DownloadBlock download={release.download} />}
        {release !== undefined && <ReleaseActions release={release} reload={reload} />}
        <div className="mt-6">
          <Tabs
            label="Дані тайтла"
            tabs={[
              { id: "note", label: "Нотатка", content: <NoteTab id={card.id} note={card.note} /> },
              { id: "file", label: "Файл", content: release === undefined ? <p>Роздач немає</p> : <FileTab release={release} /> },
              { id: "history", label: "Історія", content: <HistoryTab card={card} /> },
            ]}
          />
        </div>
      </div>
    </article>
  );
}
