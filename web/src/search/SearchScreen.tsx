import { useEffect, useId, useLayoutEffect, useRef, useState, type KeyboardEvent, type SubmitEvent } from "react";
import { useNavigate } from "react-router";

import { Icon } from "../icons/Icon";
import { useKeepPlace, useSavedPlace, useStepBack } from "../place";
import { Button } from "../ui/Button";
import { CloseKey } from "../ui/CloseKey";
import { SeasonPicker } from "../ui/SeasonPicker";
import type { SeasonMark } from "../ui/seasonGrid";
import { addToWaitlist, ApiError, findSeasons, findTitles } from "./api";
import { Flow } from "./Flow";
import { decideSeason, outcomeOf, rememberedSeason, rememberSeason, type Outcome } from "./pickSeason";
import { optionId, Titles } from "./Titles";
import type { CatalogTitle, SeasonRow } from "./types";
import { useStartSearch } from "./useStartSearch";
import "./search.css";

const TYPING_PAUSE_MS = 350; // скільки чекаємо після останнього символу, перш ніж питати каталог
const CATALOG_DOWN = "Не вдалося запитати каталог. Перевір, що slate працює.";

// Відповідь каталогу на конкретний текст: відповідь на старіший текст її не підмінює.
type Lookup = { text: string; season: number | null } & ({ kind: "found"; titles: CatalogTitle[] } | { kind: "none" } | { kind: "error"; message: string });

// Вибраний серіал: сезони вантажаться, сітка, межі, сезон, що не вийшов, чи збій каталогу.
type Choice = { series: CatalogTitle } & (
  | { kind: "loading" }
  | { kind: "grid"; rows: SeasonRow[]; current: number }
  | { kind: "range"; season: number; last: number }
  | { kind: "upcoming"; season: number; waiting: boolean; added?: string }
  | { kind: "error"; message: string }
);

// Що екран памʼятає для запису історії: запит, відповідь каталогу, виділений збіг і прокрутка.
type Place = { query: string; lookup: Lookup | null; active: number; top: number; left: number };

// Підказка клавіш у полі: ⌘ K на Mac, Ctrl K на решті.
const KEYS = /Mac|iPhone|iPad/.test(navigator.userAgent) ? ["⌘", "K"] : ["Ctrl", "K"];

const marksOf = (rows: SeasonRow[]): Record<number, SeasonMark[]> =>
  Object.fromEntries(rows.map((row) => [row.season, [...(row.in_collection ? ["collection" as const] : []), ...(row.in_waitlist ? ["auto" as const] : []), ...(row.upcoming ? ["upcoming" as const] : [])]]));

// `/search`: екран на всю площу з великим полем. Через 350 мс після введення каталог показує до 10 тайтлів одним рядом
// постерів, і лише вибраний тайтл (чи «Шукати за текстом», коли збігів нема) починає пошук роздач. Фільм відкриває версії
// одразу, серіал — сезон із запиту («Архів S67»), вибраний раніше вручну чи сітку сезонів. Запит живе в памʼяті запису
// історії (`place.ts`), а не в адресі: повернення з версій віддає той самий запит, збіг і прокрутку.
export function SearchScreen() {
  const back = useStepBack();
  const navigate = useNavigate();
  const { start, busy, error } = useStartSearch(() => undefined);
  const saved = useSavedPlace("search") as Place | undefined;
  const listId = useId();
  const errorId = `${listId}-error`;
  const root = useRef<HTMLDivElement>(null);
  const [query, setQuery] = useState(saved?.query ?? "");
  const text = query.trim();
  const [lookup, setLookup] = useState<Lookup | null>(saved?.lookup ?? null);
  const [active, setActive] = useState(saved?.active ?? 0);
  const [again, setAgain] = useState(0);
  const [choice, setChoice] = useState<Choice | null>(null);
  const choosing = useRef<AbortController | null>(null);
  const [opener] = useState(() => document.activeElement);

  const waitingEnter = useRef(false); // Enter натиснули, поки каталог ще не відповів: вирішить відповідь
  const decide = useRef<(found: CatalogTitle[]) => void>(() => undefined);
  const answered = useRef(lookup); // відповідь, що вже є: повернення з версій її не питає вдруге
  useEffect(() => {
    answered.current = lookup;
  });

  useEffect(() => {
    root.current?.querySelector<HTMLElement>("[data-autofocus]")?.focus();
    return () => {
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus();
    };
  }, [opener]);

  // Esc — крок назад; розгорнута сітка сезонів закривається першою (вона гасить Esc сама), вікно над екраном — теж.
  // useLayoutEffect: слухач уже є, коли екран з'являється, і Escape одразу після нього не губиться.
  useLayoutEffect(() => {
    const onKey = (event: globalThis.KeyboardEvent) => {
      if (event.key !== "Escape" || event.repeat || document.querySelector('[role="dialog"]') !== null) return;
      back();
    };
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("keydown", onKey); };
  }, [back]);

  useKeepPlace<Place>("search", true,
    () => ({ query, lookup, active, top: root.current?.scrollTop ?? 0, left: root.current?.querySelector(".matches")?.scrollLeft ?? 0 }),
    (place) => {
      if (root.current === null) return;
      root.current.scrollTop = place.top;
      const row = root.current.querySelector(".matches");
      if (row !== null) row.scrollLeft = place.left;
    });

  useEffect(() => {
    const known = answered.current;
    if (text === "" || (known !== null && known.text === text && known.kind !== "error")) return;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      const settle = (found: CatalogTitle[]) => {
        if (!waitingEnter.current) return;
        waitingEnter.current = false;
        decide.current(found);
      };
      findTitles(text, controller.signal).then(
        (answer) => {
          if (controller.signal.aborted) return;
          setActive(0);
          const season = answer.season;
          setLookup(answer.items.length === 0 ? { text, season, kind: "none" } : { text, season, kind: "found", titles: answer.items });
          settle(answer.items);
        },
        (failure: unknown) => {
          if (controller.signal.aborted) return;
          setLookup({ text, season: null, kind: "error", message: failure instanceof ApiError ? failure.message : CATALOG_DOWN });
          settle([]);
        },
      );
    }, TYPING_PAUSE_MS);
    return () => {
      clearTimeout(timer);
      controller.abort();
      waitingEnter.current = false;
    };
  }, [text, again]);

  // Інший текст — інший список: вибраний серіал із нього не лишається.
  useEffect(() => {
    return () => {
      choosing.current?.abort();
      setChoice(null);
    };
  }, [text]);

  const current = lookup !== null && lookup.text === text ? lookup : null; // відповідь на цей самий текст
  const titles = current?.kind === "found" ? current.titles : [];
  const named = current?.season ?? null;
  const textual = current !== null && current.kind !== "found"; // тайтла в каталозі нема: лишається пошук за текстом
  const gridShown = choice?.kind === "grid";

  // Вибір серіалу вирішено: версії сезону стартують одразу, решта — повідомлення чи сітка під полем.
  const show = (series: CatalogTitle, outcome: Outcome, rows: SeasonRow[]) => {
    if (outcome.kind === "open") start(series.title, { tmdb_id: series.tmdb_id, kind: series.kind, ...(outcome.season === null ? {} : { season: outcome.season }) });
    else if (outcome.kind === "grid") setChoice({ series, kind: "grid", rows, current: outcome.current });
    else setChoice({ series, ...outcome });
  };

  const pick = (title: CatalogTitle) => {
    if (choice?.kind === "loading") return;
    if (title.kind === "movie") {
      start(title.title, { tmdb_id: title.tmdb_id, kind: title.kind });
      return;
    }
    choosing.current?.abort();
    const controller = new AbortController();
    choosing.current = controller;
    setChoice({ series: title, kind: "loading" });
    findSeasons(title.tmdb_id, controller.signal).then(
      (grid) => {
        if (controller.signal.aborted) return;
        if (grid.status === "catalog_down") setChoice({ series: title, kind: "error", message: CATALOG_DOWN });
        else show(title, decideSeason(grid.items, named, rememberedSeason(text, title.tmdb_id)), grid.items);
      },
      (failure: unknown) => {
        if (controller.signal.aborted) return;
        setChoice({ series: title, kind: "error", message: failure instanceof ApiError ? failure.message : CATALOG_DOWN });
      },
    );
  };

  // Сезон із сітки: запамʼятати для цього запиту й серіалу, тоді версії чи автопошук.
  const pickSeason = (season: number) => {
    if (choice?.kind !== "grid") return;
    rememberSeason(text, choice.series.tmdb_id, season);
    show(choice.series, outcomeOf(choice.rows, season), choice.rows);
  };

  const waitFor = (series: CatalogTitle, season: number) => {
    addToWaitlist(series.title, series.tmdb_id, season).then(
      (result) => {
        const added = result.status === "added" ? "Додано в автопошук" : result.status === "already" ? "Уже в автопошуку" : (result.message ?? CATALOG_DOWN);
        setChoice((now) => (now?.kind === "upcoming" ? { ...now, added } : now));
      },
      (failure: unknown) => {
        const added = failure instanceof Error ? failure.message : "Не вдалося додати";
        setChoice((now) => (now?.kind === "upcoming" ? { ...now, added } : now));
      },
    );
  };

  useEffect(() => {
    // Перший тайтл, а без тайтлів — пошук за текстом.
    decide.current = (found) => {
      const first = found[0];
      if (first === undefined) start(text);
      else pick(first);
    };
  });

  const submit = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (gridShown) return;
    if (titles.length > 0) {
      const title = titles[active];
      if (title !== undefined) pick(title);
    } else if (textual) {
      start(text);
    } else if (text !== "") {
      waitingEnter.current = true;
    }
  };

  // Вниз і вгору ходять по ряду колом; вліво й вправо — лише коли курсор у кінці тексту, інакше це правка тексту.
  const fromField = (event: KeyboardEvent<HTMLInputElement>) => {
    if (titles.length === 0 || gridShown || event.nativeEvent.isComposing) return;
    const input = event.currentTarget;
    const vertical = event.key === "ArrowDown" || event.key === "ArrowUp";
    const sideways = (event.key === "ArrowLeft" || event.key === "ArrowRight") && input.selectionStart === input.value.length && input.selectionEnd === input.value.length;
    if (!vertical && !sideways) return;
    event.preventDefault();
    const step = event.key === "ArrowDown" || event.key === "ArrowRight" ? 1 : -1;
    setActive((now) => (now + step + titles.length) % titles.length);
  };

  return (
    <div className="screen-backdrop fixed inset-0 z-30">
      <section ref={root} aria-label="Пошук" className="finder">
        <h1 className="sr-only">Пошук</h1>
        <form onSubmit={submit} className="contents">
          <CloseKey fixed onClick={back} />
          <label className="spot">
            <Icon name="magnifying-glass" size={34} />
            <input data-autofocus type="text" aria-label="Що шукати" placeholder="Назва або рік" autoComplete="off" value={query}
              aria-invalid={error === undefined ? undefined : true} aria-describedby={error === undefined ? undefined : errorId} aria-controls={titles.length > 0 && !gridShown ? listId : undefined}
              aria-activedescendant={titles[active] === undefined || gridShown ? undefined : optionId(titles[active])}
              onChange={(event) => { setQuery(event.target.value); }} onKeyDown={fromField} />
            <span aria-hidden="true">{KEYS.map((key) => <kbd key={key}>{key}</kbd>)}</span>
          </label>
          <div className="finder-body">
            {error !== undefined && <p id={errorId} role="alert" className="finder-note text-danger">{error}</p>}
            {text === "" && <p role="status" className="finder-note">Знайди фільм або серіал</p>}
            {text === "" && (
              <div className="finder-actions">
                <Button onClick={() => { void navigate("/add", { state: { pick: true } }); }}>Відкрити .torrent-файл</Button>
              </div>
            )}
            {text !== "" && current === null && (
              <>
                <Flow />
                <p role="status" className="finder-note">Шукаємо в каталозі…</p>
              </>
            )}
            {choice?.kind === "grid" && (
              <>
                <div className="finder-actions">
                  <Button onClick={() => { setChoice(null); }}>Назад до списку</Button>
                </div>
                <p className="finder-note">{`${choice.series.title} — обери сезон`}</p>
                <div className="finder-seasons">
                  <SeasonPicker open seasons={choice.rows.map((row) => row.season)} current={choice.current} marks={marksOf(choice.rows)} onPick={pickSeason} />
                </div>
              </>
            )}
            {choice?.kind === "loading" && <p role="status" className="finder-note">Завантажую сезони…</p>}
            {choice?.kind === "error" && <p role="alert" className="finder-note text-danger">{choice.message}</p>}
            {choice?.kind === "range" && (
              <p role="alert" className="finder-note">{`Сезону ${String(choice.season)} немає: у «${choice.series.title}» сезони від 1 до ${String(choice.last)}. Зміни номер у запиті.`}</p>
            )}
            {choice?.kind === "upcoming" && (
              <>
                <p role="status" className="finder-note">{`Сезон ${String(choice.season)} ще не вийшов, версій поки немає.`}</p>
                {choice.added !== undefined && <p role="status" className="finder-note">{choice.added}</p>}
                {choice.waiting && choice.added === undefined && <p role="status" className="finder-note">{`Сезон ${String(choice.season)} уже в автопошуку.`}</p>}
                {!choice.waiting && choice.added === undefined && (
                  <div className="finder-actions">
                    <Button variant="primary" onClick={() => { waitFor(choice.series, choice.season); }}>Автопошук</Button>
                  </div>
                )}
              </>
            )}
            {titles.length > 0 && !gridShown && <Titles id={listId} titles={titles} active={active} named={named} onPick={pick} />}
            {current?.kind === "none" && <p role="status" className="finder-note">Збігів у каталозі немає</p>}
            {current?.kind === "error" && <p role="alert" className="finder-note text-danger">{current.message}</p>}
            {(textual || choice?.kind === "error") && (
              <div className="finder-actions">
                <Button variant="primary" disabled={busy} onClick={() => { start(text); }}>Шукати за текстом</Button>
                {textual && <Button onClick={() => { setLookup(null); setAgain(again + 1); }}>Повторити</Button>}
              </div>
            )}
          </div>
        </form>
      </section>
    </div>
  );
}
