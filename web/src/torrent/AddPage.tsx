import { useEffect, useRef, useState, type ChangeEvent, type ReactNode, type SubmitEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router";

import { ApiError } from "../search/api";
import { Button } from "../ui/Button";
import { Field } from "../ui/Field";
import { NoPoster } from "../ui/NoPoster";
import { Progress } from "../ui/Progress";
import { choose, findWorks, loadTorrent, pickWork, uploadTorrent } from "./api";
import { fileSize, named, speed } from "./format";
import type { Action, TorrentView, TorrentWork } from "./types";

const POLL_MS = 1500; // доки замір іде, питаємо стан раз на 1,5 с
const EXPIRE_MS = 15 * 60 * 1000; // стільки сервер тримає файл без вибору
const MAX_BYTES = 10 * 1024 ** 2;
const STEPS = [
  ["connecting", "Підключаємося до роздачі…"],
  ["measuring", "Міряємо швидкість…"],
  ["reading", "Читаємо відео…"],
] as const;

const NOT_TORRENT = "Це не файл .torrent. Вибери файл із розширенням .torrent.";
const TOO_BIG = "Файл перевищує 10 МБ. Вибери менший .torrent.";
// Відмови сервера (docs/torrent-file.md) → окреме пояснення; інший текст показуємо як є.
const EXPLAINED: Record<string, string> = {
  "це не файл .torrent": NOT_TORRENT,
  "файл .torrent пошкоджено": "Файл пошкоджений. Спробуй інший .torrent.",
  "файл .torrent більший за 10 МБ": TOO_BIG,
  "у торренті нема відео": "У цій роздачі нема відео. Вибери інший .torrent.",
};
const REPLACE = "Замінити поточну версію на телевізорі? Нова роздача стане активною.";
const EXPIRED = "Файл прибрано, бо вибору не було 15 хвилин. Додай його знову.";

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

type Session = { key: number; file: File; skipped: number };
type Dropped = { files?: File[] } | null;

// Екран «Додати роздачу» (/add): вибрати чи перетягнути файл, побачити, що в ньому, і вибрати спосіб.
// Файл, скинутий на іншу сторінку, приходить у `location.state.files`.
export function AddPage() {
  const location = useLocation();
  const { key } = location;
  const state = location.state as Dropped;
  const [session, setSession] = useState<Session | null>(null);
  const [seen, setSeen] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const pick = useRef<HTMLButtonElement>(null);

  const take = (files: File[]) => {
    const [first] = files;
    if (first !== undefined) setSession((old) => ({ key: (old?.key ?? 0) + 1, file: first, skipped: files.length - 1 }));
  };
  const dropped = state?.files;
  if (dropped !== undefined && seen !== key) {
    setSeen(key);
    take(dropped);
  }

  useEffect(() => {
    if (session === null) pick.current?.focus();
  }, [session]);

  const choosing = () => { input.current?.click(); };

  return (
    <section aria-labelledby="add-title" className="page-top px-8 pb-8">
      <h1 id="add-title" className="font-heading text-3xl">Додати роздачу</h1>
      <input ref={input} type="file" accept=".torrent" hidden aria-label="Файл .torrent"
        onChange={(event: ChangeEvent<HTMLInputElement>) => {
          take(Array.from(event.target.files ?? []));
          event.target.value = "";
        }} />
      <div className="mt-6 grid max-w-3xl gap-6">
        {session === null ? (
          <div className="grid justify-items-start gap-4">
            <p className="text-muted">Перетягни .torrent на будь-яку сторінку або вибери файл. Файл читає сервер, у браузері він не лишається.</p>
            <Button ref={pick} variant="primary" onClick={choosing}>Вибрати файл</Button>
          </div>
        ) : (
          <Intake key={session.key} file={session.file} skipped={session.skipped} onPick={choosing} onAgain={() => { setSession(null); }} />
        )}
      </div>
    </section>
  );
}

type State = { kind: "uploading" } | { kind: "refused"; text: string } | { kind: "view"; view: TorrentView };

function refusal(file: File): string | null {
  if (!/\.torrent$/i.test(file.name)) return NOT_TORRENT;
  return file.size > MAX_BYTES ? TOO_BIG : null;
}

function Intake({ file, skipped, onPick, onAgain }: { file: File; skipped: number; onPick: () => void; onAgain: () => void }) {
  const [state, setState] = useState<State>(() => {
    const text = refusal(file);
    return text === null ? { kind: "uploading" } : { kind: "refused", text };
  });
  const started = useRef(false);

  useEffect(() => {
    if (started.current || refusal(file) !== null) return;
    started.current = true;
    uploadTorrent(file).then(
      (view) => { setState({ kind: "view", view }); },
      (error: unknown) => {
        const text = error instanceof ApiError ? (EXPLAINED[error.message] ?? error.message) : "Не вдалося надіслати файл. Спробуй ще раз.";
        setState({ kind: "refused", text });
      },
    );
  }, [file]);

  if (state.kind === "refused") {
    return (
      <div className="grid justify-items-start gap-4">
        <h2 className="text-xl">Не вдалося відкрити</h2>
        <p role="alert" className="text-danger">{state.text}</p>
        <Button variant="primary" onClick={onPick}>Вибрати інший файл</Button>
      </div>
    );
  }
  if (state.kind === "uploading") return <p role="status" className="text-muted">Читаємо файл…</p>;
  return <Details initial={state.view} skipped={skipped} onAgain={onAgain} />;
}

function Details({ initial, skipped, onAgain }: { initial: TorrentView; skipped: number; onAgain: () => void }) {
  const [view, setView] = useState(initial);
  const [stale, setStale] = useState(false);
  const [timedOut, setTimedOut] = useState(false);
  const [error, setError] = useState<string | undefined>();
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState<"stream" | "download" | null>(null);
  const navigate = useNavigate();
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

  useEffect(() => {
    const timer = setTimeout(() => { setTimedOut(true); }, EXPIRE_MS);
    return () => { clearTimeout(timer); };
  }, []);

  // Вибір зроблено (людиною чи «Виріши за мене») — головна з доданим тайтлом.
  const finished = view.choice;
  useEffect(() => {
    if (finished === null) return;
    const title = view.work === null ? view.name : named(view.work);
    void navigate("/", { state: { added: { title, how: finished, why: view.auto ? view.why : null } } });
  }, [finished, navigate, view.auto, view.name, view.why, view.work]);

  const decide = (action: Action) => {
    setBusy(true);
    setError(undefined);
    setAsking(null);
    choose(view.id, action).then(
      (next) => { setBusy(false); setView(next); },
      (failure: unknown) => { setBusy(false); setError(failed(failure, "Не вдалося додати")); },
    );
  };
  // Є активна версія на телевізорі — спершу попереджаємо, що нова її замінить.
  const act = (action: "stream" | "download") => {
    if (view.replaces) setAsking(action);
    else decide(action);
  };

  const expired = view.stage === "expired" || (timedOut && view.choice === null);
  const waiting = view.auto && view.choice === null && view.note === null;
  const advised = recommended(view.advice);
  const mark = (action: "stream" | "download") => (advised === action && view.stage === "ready" ? { "data-recommended": "true" } : {});
  const noDisk = !view.fits;
  const have = view.owned !== null;
  const measured = step(view) < 0;

  return (
    <div className="grid min-w-0 gap-6">
      <section className="grid min-w-0 gap-1">
        <strong className="[overflow-wrap:anywhere]">{view.name}</strong>
        <p className="text-muted">{fileSize(view.size)}</p>
        {skipped > 0 && <p className="text-muted">{`Взято лише перший файл, ще ${String(skipped)} пропущено`}</p>}
        <details className="mt-2">
          <summary className="cursor-pointer text-accent-light">{`Файли роздачі · ${String(view.files.length)}`}</summary>
          <ul className="mt-2 grid gap-1">
            {view.files.map((item) => (
              <li key={item.path} className="flex min-w-0 justify-between gap-4 text-sm">
                <span className="min-w-0 [overflow-wrap:anywhere]">{item.path}</span>
                <span className="shrink-0 text-muted">{fileSize(item.size)}</span>
              </li>
            ))}
          </ul>
        </details>
      </section>

      <Work view={view} locked={view.choice !== null || expired} onPicked={setView} />

      <section className="grid gap-1">
        <p>{view.fits ? "Вміститься на диску" : "Не влізе на диск — скачати не можна"}</p>
        {view.short !== null && <p className="text-danger">{`Бракує ${fileSize(view.short)}`}</p>}
      </section>

      {expired ? (
        <section className="grid justify-items-start gap-3 rounded-card border border-line p-4">
          <p>{EXPIRED}</p>
          <Button variant="primary" onClick={onAgain}>Додати знову</Button>
        </section>
      ) : have ? (
        <section className="grid justify-items-start gap-3 rounded-card border border-line p-4">
          <h3 className="text-lg">Уже додано</h3>
          <p>{view.owned}</p>
          {view.card !== null && <Link to={`/title/${view.card}`} className="btn btn-primary">Відкрити картку</Link>}
        </section>
      ) : (
        <>
          {measured && (
            <dl className="grid grid-cols-[max-content_1fr] gap-x-6 gap-y-1">
              <dt className="text-muted">Швидкість</dt>
              <dd>{speed(view.measured_mbps)}</dd>
              <dt className="text-muted">Для перегляду потрібно</dt>
              <dd>{speed(view.bitrate_mbps)}</dd>
            </dl>
          )}
          <Advice view={view} stale={stale} />
          {error !== undefined && <p role="alert" className="text-danger">{error}</p>}
          {asking !== null ? (
            <div className="grid gap-3">
              <p role="alert">{REPLACE}</p>
              <div className="flex flex-wrap gap-2">
                <Button variant="primary" disabled={busy} onClick={() => { decide(asking); }}>Замінити</Button>
                <Button onClick={() => { setAsking(null); }}>Скасувати</Button>
              </div>
            </div>
          ) : (
            <div className="grid gap-2">
              <div className="grid grid-cols-2 gap-2">
                <Button variant={advised === "stream" && view.stage === "ready" ? "primary" : "secondary"} disabled={busy} onClick={() => { act("stream"); }} {...mark("stream")}>Стрімити</Button>
                <Button variant={advised === "download" && view.stage === "ready" ? "primary" : "secondary"} disabled={busy || noDisk} onClick={() => { act("download"); }} {...mark("download")}>Скачати</Button>
              </div>
              <Button variant="ghost" disabled={busy || waiting} onClick={() => { decide("auto"); }}>{waiting ? "Додамо після заміру" : "Виріши за мене"}</Button>
            </div>
          )}
        </>
      )}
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
  } else {
    body = <p>Виміряти швидкість не вдалось. Поради нема — вибери сам.</p>;
  }
  return (
    <section aria-live="polite" className="grid gap-2 rounded-card border border-line p-4">
      {body}
      {view.note !== null && <p>{view.note}</p>}
      {view.auto && view.note !== null && <p className="text-muted">Для автоматичного вибору бракує даних. Вибери спосіб сам.</p>}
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
        <div className="flex min-w-0 items-center gap-3">
          {current !== null && <Poster work={current} className="w-16 shrink-0 rounded-card" testId="work-poster" />}
          <div className="grid min-w-0">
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
