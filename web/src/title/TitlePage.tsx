import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";

import { loadSection, type Loaded } from "../api";
import { Icon } from "../icons/Icon";
import { cardPath, takePreloaded } from "./preload";
import { OUTAGES } from "../outages";
import { useKeepPlace, useSavedPlace } from "../place";
import { POLL_MS } from "../poll";
import { closeCard } from "../transition";
import { Badge } from "../ui/Badge";
import { Button } from "../ui/Button";
import { CloseKey } from "../ui/CloseKey";
import { EmptyState } from "../ui/EmptyState";
import { NoPoster } from "../ui/NoPoster";
import { SeasonPicker } from "../ui/SeasonPicker";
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
import { SeasonStatus } from "./SeasonStatus";
import { activeOf, chosenSeason, seasonMarks, seasonsOf } from "./seasons";
import type { Release, TitleCard } from "./types";
import "./title.css";

type State = { kind: "loading" } | { kind: "error" } | Loaded;

// Повна картка тайтла `/title/<id>`: на весь екран поверх стіни, яка лишається під нею.
export function TitlePage() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const { key } = useLocation();
  const [attempt, setAttempt] = useState(0);
  const root = useRef<HTMLDivElement>(null);
  const leaving = useRef(false); // крок уже зроблено: другий клік не ступає ще раз
  const left = useRef<(() => void) | undefined>(undefined);

  // Інша адреса вже на екрані: перехід закриття може знімати новий кадр.
  useLayoutEffect(() => () => {
    leaving.current = false;
    left.current?.();
  }, [key]);

  // Той самий крок, що й «Назад» браузера. Картку відкрито за прямим посиланням (перший запис, "default") —
  // назад нема куди, тож у колекцію.
  const close = () => {
    if (leaving.current) return;
    leaving.current = true;
    closeCard(id, () => new Promise<void>((resolve) => {
      left.current = resolve;
      void (key === "default" ? navigate("/", { flushSync: true }) : navigate(-1));
    }));
  };
  const closeRef = useRef(close);
  useEffect(() => {
    closeRef.current = close;
  });

  useEffect(() => {
    root.current?.focus({ preventScroll: true });
    // Escape закриває картку, якщо над нею нема вікна меню: воно закривається першим.
    const onKey = (event: KeyboardEvent) => {
      // Утримана клавіша — один крок: автоповтори не рахуються.
      if (event.key === "Escape" && !event.repeat && document.querySelector('[role="dialog"]') === null) closeRef.current();
    };
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("keydown", onKey); };
  }, []);

  return (
    <div ref={root} tabIndex={-1} role="region" aria-label="Картка тайтла" className="title-card">
      <CloseKey fixed onClick={close} />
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

// Активна версія одним рядком над діями: якість, джерело, розмір.
function VersionLine({ release }: { release: Release }) {
  return (
    <div role="group" aria-label="Активна версія" className="title-version">
      <span>{release.quality ?? fmt.UNKNOWN}</span>
      <span>{release.tracker ?? fmt.UNKNOWN}</span>
      <span>{release.size === null ? fmt.UNKNOWN : fmt.size(release.size)}</span>
    </div>
  );
}

// «Очікування» у рядку вкладок: для знайденого з листа — одразу його умови, інакше сам лист.
function WaitLink({ card }: { card: TitleCard }) {
  const { pathname } = useLocation();
  const search = card.found === null ? "" : `?entry=${encodeURIComponent(card.found.id)}`;
  return (
    <Link to={{ pathname: "/wait", search }} state={{ from: pathname }} className="btn">
      <span className="inline-flex items-center gap-2"><Icon name="clock" size={21} />Очікування</span>
    </Link>
  );
}

const KIND = { movie: "Фільм", tv: "Серіал" } as const;

// Що памʼятає картка, коли з неї йдуть: сезон, вкладку, розкрите «Докладніше» і прокрутку того, що гортається.
type Place = { season: number | null; tab: number; details: boolean; scroll: number[] };

const scrollable = (article: HTMLElement | null): Element[] =>
  [article?.closest(".title-card"), article?.querySelector(".title-main"), article?.querySelector(".title-tabs")].filter((part) => part != null);

function Content({ card, reload }: { card: TitleCard; reload: () => void }) {
  // Серіал: сезони колекції, у кожного одна активна роздача; вибір тримає номер сезону, а не місце.
  // Фільм (і серіал без жодного відомого сезону): одна активна роздача — перша не замінена.
  const saved = useSavedPlace("card") as Place | undefined;
  const [picked, setPicked] = useState<number | null>(saved?.season ?? null);
  const [tab, setTab] = useState(saved?.tab ?? 0);
  const article = useRef<HTMLElement>(null);
  const seasons = card.kind === "tv" ? seasonsOf(card) : [];
  const season = chosenSeason(card, seasons, picked);
  const release: Release | undefined = season === undefined ? activeOf(card) : season.release;
  const hasState = card.available || card.downloading !== null || card.watched || card.found !== null || card.wishlist;

  useKeepPlace<Place>(
    "card",
    true,
    () => ({
      season: season?.number ?? null,
      tab,
      details: article.current?.querySelector("details")?.open ?? false,
      scroll: scrollable(article.current).map((part) => part.scrollTop),
    }),
    (place) => {
      const details = article.current?.querySelector("details");
      if (details != null) details.open = place.details;
      // Спершу розкрите: без нього прокручувати нема куди.
      scrollable(article.current).forEach((part, index) => { part.scrollTop = place.scroll[index] ?? 0; });
    },
  );

  return (
    <article ref={article} aria-labelledby="title-name" className="title-grid">
      {card.poster === null ? (
        <NoPoster className="title-poster" data-vt="poster" />
      ) : (
        <img src={card.poster} alt="" className="title-poster" data-vt="poster" />
      )}
      <div className="title-main">
        <div className="title-top">
          {card.unavailable.map((source) => (
            <p key={source} className="mb-2 text-muted">{OUTAGES[source] ?? `${source} не відповідає.`}</p>
          ))}
          <div className="title-kind">
            {card.kind !== null && <span>{KIND[card.kind]}</span>}
            <div role="group" aria-label="Стан" className="flex flex-wrap items-center gap-2">
              {card.available && <Badge state="available" />}
              {card.downloading !== null && <Badge state="downloading" percent={card.downloading} />}
              {card.watched && <Badge state="watched" />}
              {card.found !== null && <Badge state="found" />}
              {card.wishlist && <Badge state="wishlist" />}
              {card.running && <span className="rounded-full bg-secondary px-2 text-sm">Ще виходить</span>}
              {!hasState && <span>Поки не на телевізорі</span>}
            </div>
          </div>
          <p className="title-meta">
            <span>{card.year === null ? `Рік: ${fmt.UNKNOWN}` : card.year}</span>
            <span>{card.genres === null ? `Жанр: ${fmt.UNKNOWN}` : card.genres.join(", ")}</span>
            {card.kind !== "tv" && <span>{card.runtime_min === null ? `Тривалість: ${fmt.UNKNOWN}` : fmt.runtime(card.runtime_min)}</span>}
          </p>
          <h1 id="title-name" title={card.title} className="title-name">{card.title}</h1>
          {card.last_played !== null && <p className="mt-2 text-muted">{fmt.lastPlayed(card.last_played)}</p>}
          <p className="title-story">{card.overview ?? "Опису нема"}</p>
        </div>
        <div className="title-bottom">
          {card.found !== null && <FoundActions found={card.found} />}
          {season !== undefined && <SeasonPicker seasons={seasons.map((one) => one.number)} current={season.number} marks={seasonMarks(card, seasons)} onPick={setPicked} />}
          {release !== undefined && <VersionLine release={release} />}
          {/* key: відкрите питання «Припинити стеження» не переходить на інший сезон. */}
          {release !== undefined && <SeasonStatus key={release.id} release={release} onChanged={reload} />}
          {/* Клавіша «TMDB» лежить угорі праворуч ліворуч від «esc» (CloseKey), а в порядку Tab іде перед діями. */}
          <a className="btn title-tmdb" href={card.info_url} {...NEW_TAB}>TMDB</a>
          <div className="title-actions">
            <PlayActions card={card} release={release} />
            <OtherRelease card={card} release={release} />
            {release !== undefined && <RemoveActions release={release} reload={reload} />}
          </div>
          {release?.download != null && <DownloadBlock download={release.download} />}
        </div>
      </div>
      <div className="title-tabs">
        <Tabs
          label="Дані тайтла"
          selected={tab}
          onSelect={setTab}
          trailing={<WaitLink card={card} />}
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
