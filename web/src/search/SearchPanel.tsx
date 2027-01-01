import { useEffect, useId, useRef, useState, type KeyboardEvent, type SubmitEvent } from "react";
import { useNavigate } from "react-router";

import { Icon } from "../icons/Icon";
import { Button } from "../ui/Button";
import { CloseKey } from "../ui/CloseKey";
import { Window } from "../ui/Window";
import { ApiError, findSeasons, findTitles } from "./api";
import { Flow } from "./Flow";
import { optionId, Titles } from "./Titles";
import type { CatalogTitle } from "./types";
import { useStartSearch } from "./useStartSearch";
import "./search.css";

const TYPING_PAUSE_MS = 350; // скільки чекаємо після останнього символу, перш ніж питати каталог
const CATALOG_DOWN = "Не вдалося запитати каталог. Перевір, що slate працює.";

// Відповідь каталогу на конкретний текст: відповідь на старіший текст її не підмінює.
type Lookup = { text: string } & ({ kind: "found"; titles: CatalogTitle[] } | { kind: "none" } | { kind: "error"; message: string });

// Серіал, чиї сезони розкривають: ще вантажаться, готові чи не завантажились. `from` — який тайтл був виділений до розкриття.
type Seasons = { from: number; series: CatalogTitle } & ({ kind: "loading" } | { kind: "ready"; titles: CatalogTitle[] } | { kind: "error"; message: string });

// Підказка клавіш у полі: ⌘ K на Mac, Ctrl K на решті.
const KEYS = /Mac|iPhone|iPad/.test(navigator.userAgent) ? ["⌘", "K"] : ["Ctrl", "K"];

// Лупа в меню і ⌘K / Ctrl+K: екран на всю площу з великим полем. Через 350 мс після введення каталог показує тайтли
// одним рядом постерів, і лише вибраний тайтл (чи «Шукати за текстом», коли збігів нема) починає пошук роздач.
// Трекерів до цього не питаємо. Стіну пошук не звужує: запит живе лише тут і зникає разом з екраном.
export function SearchPanel({ onClose }: { onClose: () => void }) {
  const { start, busy, error } = useStartSearch(onClose);
  const navigate = useNavigate();
  const listId = useId();
  const errorId = `${listId}-error`;
  const [query, setQuery] = useState("");
  const text = query.trim();
  const [lookup, setLookup] = useState<Lookup | null>(null);
  const [active, setActive] = useState(0);
  const [again, setAgain] = useState(0);
  const [seasons, setSeasons] = useState<Seasons | null>(null);
  const expanding = useRef<AbortController | null>(null);

  const waitingEnter = useRef(false); // Enter натиснули, поки каталог ще не відповів: вирішить відповідь
  const decide = useRef<(found: CatalogTitle[]) => void>(() => undefined);

  useEffect(() => {
    if (text === "") return;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      const settle = (found: CatalogTitle[]) => {
        if (!waitingEnter.current) return;
        waitingEnter.current = false;
        decide.current(found);
      };
      findTitles(text, controller.signal).then(
        (titles) => {
          if (controller.signal.aborted) return;
          setActive(0);
          setLookup(titles.length === 0 ? { text, kind: "none" } : { text, kind: "found", titles });
          settle(titles);
        },
        (failure: unknown) => {
          if (controller.signal.aborted) return;
          setLookup({ text, kind: "error", message: failure instanceof ApiError ? failure.message : CATALOG_DOWN });
          settle([]);
        },
      );
    }, TYPING_PAUSE_MS);
    return () => {
      clearTimeout(timer);
      controller.abort();
      expanding.current?.abort();
      setSeasons(null); // інший текст — інший список: розкритий серіал із нього не лишається
      waitingEnter.current = false;
    };
  }, [text, again]);

  const current = lookup !== null && lookup.text === text ? lookup : null; // відповідь на цей самий текст
  const found = current?.kind === "found" ? current.titles : [];
  const titles = seasons?.kind === "ready" ? seasons.titles : found;
  const textual = current !== null && current.kind !== "found"; // тайтла в каталозі нема: лишається пошук за текстом

  // Нерозкритий серіал спершу показує сезони, пошук не стартує; сезон, фільм чи серіал без сезонів запускають його одразу.
  const expand = (series: CatalogTitle) => {
    expanding.current?.abort();
    const controller = new AbortController();
    expanding.current = controller;
    setSeasons({ from: active, series, kind: "loading" });
    findSeasons(series.tmdb_id, controller.signal).then(
      (items) => {
        if (controller.signal.aborted) return;
        setActive(0);
        setSeasons({ from: active, series, kind: "ready", titles: items });
      },
      (failure: unknown) => {
        if (controller.signal.aborted) return;
        setSeasons({ from: active, series, kind: "error", message: failure instanceof ApiError ? failure.message : CATALOG_DOWN });
      },
    );
  };

  const back = () => {
    if (seasons === null) return;
    setActive(seasons.from);
    setSeasons(null);
  };

  const pick = (title: CatalogTitle) => {
    if (seasons?.kind === "loading") return;
    if (title.expandable) expand(title);
    else start(title.title, { tmdb_id: title.tmdb_id, kind: title.kind, ...(title.season === null ? {} : { season: title.season }) });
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
    if (titles.length === 0 || event.nativeEvent.isComposing) return;
    const input = event.currentTarget;
    const vertical = event.key === "ArrowDown" || event.key === "ArrowUp";
    const sideways = (event.key === "ArrowLeft" || event.key === "ArrowRight") && input.selectionStart === input.value.length && input.selectionEnd === input.value.length;
    if (!vertical && !sideways) return;
    event.preventDefault();
    const step = event.key === "ArrowDown" || event.key === "ArrowRight" ? 1 : -1;
    setActive((now) => (now + step + titles.length) % titles.length);
  };

  return (
    <Window title="Пошук" screen onClose={onClose}>
      <form onSubmit={submit} className="finder">
        <CloseKey fixed onClick={onClose} />
        <label className="spot">
          <Icon name="magnifying-glass" size={34} />
          <input data-autofocus type="text" aria-label="Що шукати" placeholder="Назва або рік" autoComplete="off" value={query}
            aria-invalid={error === undefined ? undefined : true} aria-describedby={error === undefined ? undefined : errorId} aria-controls={titles.length > 0 ? listId : undefined}
            aria-activedescendant={titles[active] === undefined ? undefined : optionId(titles[active])}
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
          {seasons !== null && seasons.kind !== "loading" && (
            <div className="finder-actions">
              <Button onClick={back}>Назад до списку</Button>
            </div>
          )}
          {seasons?.kind === "loading" && <p role="status" className="finder-note">Завантажую сезони…</p>}
          {seasons?.kind === "error" && <p role="alert" className="finder-note text-danger">{seasons.message}</p>}
          {titles.length > 0 && <Titles id={listId} titles={titles} active={active} heading={seasons?.kind === "ready" ? "Обери сезон" : undefined} onPick={pick} />}
          {current?.kind === "none" && <p role="status" className="finder-note">Збігів у каталозі немає</p>}
          {current?.kind === "error" && <p role="alert" className="finder-note text-danger">{current.message}</p>}
          {textual && (
            <div className="finder-actions">
              <Button type="submit" variant="primary" disabled={busy}>Шукати за текстом</Button>
              <Button onClick={() => { setLookup(null); setAgain(again + 1); }}>Повторити</Button>
            </div>
          )}
        </div>
      </form>
    </Window>
  );
}
