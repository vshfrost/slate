import { useEffect, useRef, useState, type ReactNode, type SubmitEvent } from "react";

import { ApiError } from "../search/api";
import { Button } from "../ui/Button";
import { Field } from "../ui/Field";
import { Progress } from "../ui/Progress";
import { NoPoster } from "../ui/NoPoster";
import { Window } from "../ui/Window";
import { choose, findWorks, loadTorrent, pickWork, uploadTorrent } from "./api";
import { fileSize, named } from "./format";
import type { Action, TorrentView, TorrentWork } from "./types";

const POLL_MS = 1500; // доки замір іде, питаємо стан раз на 1,5 с
const MAX_BYTES = 10 * 1024 ** 2;
const STEPS = [
  ["connecting", "Підключаємося до роздачі…"],
  ["measuring", "Міряємо швидкість…"],
  ["reading", "Читаємо відео…"],
] as const;

// Текст помилки slate показуємо як є; збій мережі чи коду — загальним текстом.
const failed = (error: unknown, fallback: string) => (error instanceof ApiError ? error.message : fallback);
const step = (view: TorrentView) => STEPS.findIndex(([stage]) => stage === view.stage);

// Порада сервера → яка кнопка рекомендована; решта порад («не брати», «мало даних») нічого не підсвічує.
function recommended(advice: string | null): "stream" | "download" | null {
  if (advice === null || advice.startsWith("🔴") || advice.includes("мало даних")) return null;
  if (advice.includes("скачати")) return "download";
  return advice.includes("стрім") ? "stream" : null;
}

function polling(view: TorrentView): boolean {
  if (step(view) >= 0) return true;
  return view.auto && view.choice === null && view.note === null && view.stage === "ready";
}

type State = { kind: "uploading" } | { kind: "refused"; text: string } | { kind: "view"; view: TorrentView };

// Вікно файлу .torrent: що в ньому, твір, місце, замір і порада. Закрите без вибору — нічого не додано.
export function TorrentWindow({ file, skipped, onClose }: { file: File; skipped: number; onClose: () => void }) {
  const [state, setState] = useState<State>(() => (file.size > MAX_BYTES ? { kind: "refused", text: "файл .torrent більший за 10 МБ" } : { kind: "uploading" }));
  const started = useRef(false);

  useEffect(() => {
    if (started.current || file.size > MAX_BYTES) return;
    started.current = true;
    uploadTorrent(file).then(
      (view) => { setState({ kind: "view", view }); },
      (error: unknown) => { setState({ kind: "refused", text: failed(error, "Не вдалося надіслати файл. Спробуй ще раз.") }); },
    );
  }, [file]);

  if (state.kind === "refused") {
    return (
      <Window title="Не вдалося відкрити" onClose={onClose}>
        <p role="alert" className="text-danger">{state.text}</p>
      </Window>
    );
  }
  return (
    <Window title="Додати з .torrent" onClose={onClose}>
      {state.kind === "uploading" ? <p role="status" className="text-muted">Читаємо файл…</p> : <Details initial={state.view} skipped={skipped} />}
    </Window>
  );
}

function Details({ initial, skipped }: { initial: TorrentView; skipped: number }) {
  const [view, setView] = useState(initial);
  const [stale, setStale] = useState(false);
  const [error, setError] = useState<string | undefined>();
  const [busy, setBusy] = useState(false);
  const live = polling(view);

  useEffect(() => {
    if (!live) return;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      loadTorrent(view.id, controller.signal).then(
        (next) => { setStale(false); setView(next); },
        () => { if (!controller.signal.aborted) setStale(true); },
      );
    }, POLL_MS);
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [live, view, stale]);

  const decide = (action: Action) => {
    setBusy(true);
    setError(undefined);
    choose(view.id, action).then(
      (next) => { setBusy(false); setView(next); },
      (failure: unknown) => { setBusy(false); setError(failed(failure, "Не вдалося додати")); },
    );
  };

  const closed = view.choice !== null || view.stage === "chosen" || view.stage === "expired";
  const waiting = view.auto && view.choice === null;
  const advised = recommended(view.advice);
  const mark = (action: "stream" | "download") => (advised === action && view.stage === "ready" ? { "data-recommended": "true" } : {});
  const noDisk = !view.fits;

  return (
    <div className="grid gap-4">
      <section className="grid gap-1">
        <strong>{view.name}</strong>
        <p className="text-muted">{fileSize(view.size)}</p>
        {skipped > 0 && <p className="text-muted">{`Взято лише перший файл, ще ${String(skipped)} пропущено`}</p>}
        <details className="mt-2">
          <summary className="cursor-pointer text-accent-light">{`Файли роздачі · ${String(view.files.length)}`}</summary>
          <ul className="mt-2 grid gap-1">
            {view.files.map((item) => (
              <li key={item.path} className="flex justify-between gap-4 text-sm">
                <span>{item.path}</span>
                <span className="shrink-0 text-muted">{fileSize(item.size)}</span>
              </li>
            ))}
          </ul>
        </details>
      </section>

      <Work view={view} locked={closed} onPicked={setView} />

      <section className="grid gap-1">
        <p>{view.fits ? "Вміститься на диску" : "Не влізе на диск — скачати не можна"}</p>
        {view.owned !== null && <p>{view.owned}</p>}
      </section>

      <Advice view={view} stale={stale} />

      {error !== undefined && <p role="alert" className="text-danger">{error}</p>}

      <div className="grid gap-2">
        <div className="grid grid-cols-2 gap-2">
          <Button variant={advised === "stream" && view.stage === "ready" ? "primary" : "secondary"} disabled={closed || busy} onClick={() => { decide("stream"); }} {...mark("stream")}>Стрімити</Button>
          <Button variant={advised === "download" && view.stage === "ready" ? "primary" : "secondary"} disabled={closed || busy || noDisk} onClick={() => { decide("download"); }} {...mark("download")}>Скачати</Button>
        </div>
        <Button variant="ghost" disabled={closed || busy || waiting} onClick={() => { decide("auto"); }}>{waiting ? "Додамо після заміру" : "Виріши за мене"}</Button>
      </div>
    </div>
  );
}

function Advice({ view, stale }: { view: TorrentView; stale: boolean }) {
  const current = step(view);
  let body: ReactNode;
  if (current >= 0) {
    body = (
      <>
        <ol className="grid gap-1">
          {STEPS.map(([stage, label], index) => (
            <li key={stage} aria-current={index === current ? "step" : undefined} className={index === current ? "text-accent-light" : "text-muted"}>{label}</li>
          ))}
        </ol>
        <Progress label="Етап заміру" value={((current + 1) / STEPS.length) * 100} />
        <small className="text-muted">{`Етап ${String(current + 1)} з ${String(STEPS.length)}`}</small>
      </>
    );
  } else if (view.stage === "ready" && view.advice !== null) {
    const kind = recommended(view.advice);
    body = (
      <>
        <h3 className="text-lg">{kind === "stream" ? "Радимо стрімити" : kind === "download" ? "Радимо скачати" : view.advice}</h3>
        {view.why !== null && <p>{view.why}</p>}
      </>
    );
  } else if (view.stage === "failed") {
    body = (
      <>
        <h3 className="text-lg">Замір не вдався</h3>
        {view.reason !== null && <p>{view.reason}</p>}
        <p className="text-muted">Поради нема — вибери сам.</p>
      </>
    );
  } else if (view.stage === "chosen") {
    body = <p>{view.choice === "stream" ? "Стрім додається" : view.choice === "download" ? "Скачування додається" : "Додаємо…"}</p>;
  } else if (view.stage === "expired") {
    body = <p>Файл прибрано, бо вибору не було 15 хвилин. Додай його знову.</p>;
  } else {
    body = <p>Виміряти швидкість не вдалось. Поради нема — вибери сам.</p>;
  }
  return (
    <section aria-live="polite" className="grid gap-2 rounded-card border border-line p-4">
      {body}
      {view.note !== null && <p>{view.note}</p>}
      {stale && <p className="text-danger">Не вдалося оновити стан</p>}
    </section>
  );
}

// Постер твору; нема — «Без постера», як на стіні.
function Poster({ work, className, testId }: { work: TorrentWork; className: string; testId?: string }) {
  return work.poster === null ? (
    <NoPoster className={className} data-testid={testId} />
  ) : (
    <img src={work.poster} alt="" className={`aspect-[2/3] object-cover ${className}`} data-testid={testId} loading="lazy" />
  );
}

// Знайдений твір і «Інший твір»: пошук за назвою в каталозі й вибір з варіантів.
function Work({ view, locked, onPicked }: { view: TorrentView; locked: boolean; onPicked: (view: TorrentView) => void }) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<TorrentWork[] | null>(null);
  const [error, setError] = useState<string | undefined>();
  const current = view.work;
  const options = results ?? view.options.filter((work) => work.tmdb_id !== current?.tmdb_id || work.kind !== current.kind);

  const search = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (query.trim() === "") return;
    setError(undefined);
    findWorks(view.id, query.trim()).then(setResults, (failure: unknown) => { setError(failed(failure, "Не вдалося знайти")); });
  };

  const pick = (work: TorrentWork) => {
    setError(undefined);
    pickWork(view.id, work).then(
      (next) => { setOpen(false); setResults(null); setQuery(""); onPicked(next); },
      (failure: unknown) => { setError(failed(failure, "Не вдалося вибрати")); },
    );
  };

  return (
    <section className="grid gap-2">
      <div className="flex items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          {current !== null && <Poster work={current} className="w-16 shrink-0 rounded-card" testId="work-poster" />}
          <div className="grid">
            <small className="text-muted">Знайдений твір</small>
            {current !== null ? <strong>{named(current)}</strong> : <strong>{view.doubt ? "Не певні, що це за твір" : "Твір не впізнано"}</strong>}
          </div>
        </div>
        {!open && <Button variant="ghost" disabled={locked} onClick={() => { setOpen(true); }}>Інший твір</Button>}
      </div>
      {open && (
        <div className="grid gap-2">
          <form onSubmit={search} className="grid gap-2">
            <Field label="Назва твору" data-autofocus autoComplete="off" value={query} onChange={(event) => { setQuery(event.target.value); }} />
            <Button type="submit" disabled={query.trim() === ""}>Знайти</Button>
          </form>
          {results?.length === 0 && <p role="status" className="text-muted">Нічого не знайдено</p>}
          <div className="flex flex-wrap gap-2">
            {options.map((work) => (
              <Button key={`${work.kind}${String(work.tmdb_id)}`} onClick={() => { pick(work); }}>
                <Poster work={work} className="w-10 shrink-0 rounded" />
                {named(work)}
              </Button>
            ))}
          </div>
          {error !== undefined && <p role="alert" className="text-danger">{error}</p>}
        </div>
      )}
    </section>
  );
}
