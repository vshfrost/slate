import { useEffect, useRef, useState, type KeyboardEvent, type SubmitEvent } from "react";
import { useLocation, useNavigate } from "react-router";

import { Button } from "../ui/Button";
import { Field } from "../ui/Field";
import { Window } from "../ui/Window";
import { FILTERS, useNarrow } from "./narrow";
import { useStartSearch } from "./useStartSearch";

// Лупа в меню: поле, фільтри й «Знайти в мережі». Запит і фільтр звужують стіну одразу й нічого не питають
// у трекерів: пошук у мережі йде кнопкою чи Enter. Вікно можна закрити — запит і фільтр лишаються.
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
  const [inside, setInside] = useState(false); // фокус у полі чи на фільтрах: тоді фільтри видно
  const zone = useRef<HTMLDivElement>(null);
  const empty = query.trim() === "";

  // Збіги видно на стіні: з іншого розділу чи картки йдемо на неї, щойно запит чи фільтр змінилися.
  const toWall = () => {
    if (pathname !== "/") void navigate("/");
  };

  const submit = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!empty) start(query.trim());
  };

  const buttons = () => [...(zone.current?.querySelectorAll<HTMLButtonElement>("[data-filter]") ?? [])];
  const input = () => zone.current?.querySelector("input");

  const fromField = (event: KeyboardEvent) => {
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
        <Button type="submit" variant="primary" disabled={empty || busy}>Знайти в мережі</Button>
      </form>
    </Window>
  );
}
