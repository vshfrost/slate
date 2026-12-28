import { useEffect, useId, useRef, useState, type KeyboardEvent, type SubmitEvent } from "react";
import { useLocation, useNavigate } from "react-router";

import { Button } from "../ui/Button";
import { Field } from "../ui/Field";
import { Window } from "../ui/Window";
import { ApiError, findTitles } from "./api";
import { FILTERS, useNarrow } from "./narrow";
import { optionId, Titles } from "./Titles";
import type { CatalogTitle } from "./types";
import { useStartSearch } from "./useStartSearch";

const TYPING_PAUSE_MS = 350; // скільки чекаємо після останнього символу, перш ніж питати каталог
const CATALOG_DOWN = "Не вдалося запитати каталог. Перевір, що slate працює.";

// Відповідь каталогу на конкретний текст: відповідь на старіший текст її не підмінює.
type Lookup = { text: string } & ({ kind: "found"; titles: CatalogTitle[] } | { kind: "none" } | { kind: "error"; message: string });

// Лупа в меню і ⌘K / Ctrl+K: поле, фільтри й тайтли каталогу. Запит звужує стіну одразу; через 350 мс після введення
// каталог показує тайтли, і лише вибраний тайтл (чи «Шукати за текстом», коли збігів нема) починає пошук роздач.
// Трекерів до цього не питаємо. Вікно можна закрити — запит і фільтр лишаються.
export function SearchPanel({ onClose }: { onClose: () => void }) {
  const narrow = useNarrow();
  const { query, filter } = narrow;
  const { setPanelOpen } = narrow;
  useEffect(() => {
    setPanelOpen(true);
    return () => { setPanelOpen(false); };
  }, [setPanelOpen]);
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const { start, busy, error } = useStartSearch(onClose);
  const listId = useId();
  const text = query.trim();
  const [lookup, setLookup] = useState<Lookup | null>(null);
  const [active, setActive] = useState(0);
  const [again, setAgain] = useState(0);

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
      waitingEnter.current = false;
    };
  }, [text, again]);

  const current = lookup !== null && lookup.text === text ? lookup : null; // відповідь на цей самий текст
  const titles = current?.kind === "found" ? current.titles : [];
  const textual = current !== null && current.kind !== "found"; // тайтла в каталозі нема: лишається пошук за текстом
  const [inside, setInside] = useState(false); // фокус у полі чи на фільтрах: тоді фільтри видно
  const zone = useRef<HTMLDivElement>(null);

  // Збіги видно на стіні: з іншого розділу чи картки йдемо на неї, щойно запит чи фільтр змінилися.
  const toWall = () => {
    if (pathname !== "/") void navigate("/");
  };

  const pick = (title: CatalogTitle) => { start(title.title, { tmdb_id: title.tmdb_id, kind: title.kind }); };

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

  const buttons = () => [...(zone.current?.querySelectorAll<HTMLButtonElement>("[data-filter]") ?? [])];
  const input = () => zone.current?.querySelector("input");

  const fromField = (event: KeyboardEvent) => {
    if (titles.length > 0 && (event.key === "ArrowDown" || event.key === "ArrowUp")) {
      event.preventDefault();
      setActive((now) => (now + (event.key === "ArrowDown" ? 1 : -1) + titles.length) % titles.length);
      return;
    }
    if (event.key !== "ArrowDown") return;
    event.preventDefault();
    (buttons().find((button) => button.getAttribute("aria-pressed") === "true") ?? buttons()[0])?.focus();
  };

  const fromFilters = (event: KeyboardEvent) => {
    const all = buttons();
    const at = all.findIndex((button) => button === document.activeElement);
    if (event.key === "Escape") {
      event.stopPropagation(); // вікно лишається: Escape лише вертає з фільтрів у поле
      input()?.focus();
    } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      all[(at + (event.key === "ArrowDown" ? 1 : -1) + all.length) % all.length]?.focus();
    }
  };

  return (
    <Window title="Пошук" onClose={onClose}>
      <form onSubmit={submit} className="grid gap-4">
        <div ref={zone} className="grid gap-4"
          onFocus={() => { setInside(true); }}
          onBlur={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) setInside(false); }}>
          <Field label="Що шукати" data-autofocus value={query} error={error} autoComplete="off"
            aria-controls={titles.length > 0 ? listId : undefined} aria-activedescendant={titles[active] === undefined ? undefined : optionId(titles[active])}
            onChange={(event) => { narrow.setQuery(event.target.value); toWall(); }} onKeyDown={fromField} />
          {/* Без фокуса фільтри невидимі, але місце лишається: вікно по центру, і висота не стрибає між mousedown і mouseup.
              mousedown не забирає фокус із поля: фільтри не зникають, поки по них клікають. */}
          <div role="group" aria-label="Фільтри" className={`flex flex-wrap gap-2 ${inside ? "" : "invisible"}`} onKeyDown={fromFilters}
            onMouseDown={(event) => { event.preventDefault(); }}>
            {FILTERS.map(({ code, label }) => (
              <Button key={code} data-filter={code} aria-pressed={filter === code} variant={filter === code ? "primary" : "secondary"}
                onClick={() => { narrow.setFilter(code); toWall(); }}>
                {label}
              </Button>
            ))}
          </div>
        </div>
        {text !== "" && current === null && <p role="status" className="text-muted">Шукаємо в каталозі…</p>}
        {titles.length > 0 && <Titles id={listId} titles={titles} active={active} onPick={pick} />}
        {current?.kind === "none" && <p role="status" className="text-muted">Збігів у каталозі немає</p>}
        {current?.kind === "error" && <p role="alert" className="text-danger">{current.message}</p>}
        {textual && (
          <div className="flex flex-wrap gap-2">
            <Button type="submit" variant="primary" disabled={busy}>Шукати за текстом</Button>
            {current.kind === "error" && <Button onClick={() => { setLookup(null); setAgain(again + 1); }}>Повторити</Button>}
          </div>
        )}
      </form>
    </Window>
  );
}
