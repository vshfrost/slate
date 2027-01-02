import { useEffect, useId, useRef, useState } from "react";

import { Icon } from "../../icons/Icon";
import { Button } from "../../ui/Button";
import { LANGUAGES, languageName } from "../languages";
import type { SectionProps } from "./props";

type Move = { code: string; way: "up" | "down" };

// Мови пошуку з пріоритетом: перетягування й кнопки «Вище», «Нижче», «Прибрати»; хоча б одна лишається.
export function Languages({ draft, errors, change }: SectionProps) {
  const id = useId();
  const [query, setQuery] = useState<string | null>(null); // null — пошук закритий
  const [dragged, setDragged] = useState<number | null>(null);
  // Після переміщення кнопкою фокус лишається на ній, щоб клавіатурою можна було йти далі.
  const [moved, setMoved] = useState<Move | null>(null);
  const list = useRef<HTMLUListElement>(null);
  const addButton = useRef<HTMLButtonElement>(null);
  const only = draft.languages.length === 1;
  const text = (query ?? "").trim().toLocaleLowerCase();
  const found = LANGUAGES.filter(([code, name]) => `${name} ${code}`.toLocaleLowerCase().includes(text));
  const addable = found.filter(([code]) => !draft.languages.includes(code));
  // Пояснення про дубль — лише коли запит щось знайшов, а додати нічого не можна.
  const listed = found.length > 0 && addable.length === 0;
  const add = (code: string) => {
    change({ languages: [...draft.languages, code] });
    setQuery(null);
    addButton.current?.focus();
  };

  useEffect(() => {
    if (moved === null) return;
    const row = [...(list.current?.children ?? [])].find((item) => item.getAttribute("data-language") === moved.code);
    const wanted = row?.querySelector<HTMLButtonElement>(`[data-move="${moved.way}"]`);
    const other = row?.querySelector<HTMLButtonElement>(`[data-move="${moved.way === "up" ? "down" : "up"}"]`);
    (wanted?.disabled === false ? wanted : other)?.focus();
  }, [moved]);

  const place = (from: number, to: number) => {
    if (from === to) return;
    const next = [...draft.languages];
    const [one] = next.splice(from, 1);
    if (one !== undefined) next.splice(to, 0, one);
    change({ languages: next });
  };
  const step = (index: number, way: "up" | "down") => {
    const code = draft.languages[index];
    if (code === undefined) return;
    place(index, index + (way === "up" ? -1 : 1));
    setMoved({ code, way });
  };

  return (
    <div className="grid gap-8">
      <div className="grid gap-3">
        <p className="st-about">Розташуй мови за пріоритетом. Перша мова найважливіша. Її шукаємо першою. Якість важливіша за мову.</p>
        <ul ref={list} aria-label="Мови пошуку" aria-describedby={errors["languages"] === undefined ? undefined : `${id}-languages`}>
          {draft.languages.map((code, index) => (
            <li key={code} data-language={code} draggable
              onDragStart={() => { setDragged(index); }}
              onDragOver={(event) => { if (dragged !== null) event.preventDefault(); }}
              onDrop={(event) => {
                event.preventDefault();
                if (dragged !== null) place(dragged, index);
                setDragged(null);
              }}
              onDragEnd={() => { setDragged(null); }}
              className={`st-lang ${dragged === index ? "opacity-50" : ""}`}>
              <span className="st-handle"><Icon name="dots-six-vertical" size={22} /></span>
              <small className="st-small">{String(index + 1).padStart(2, "0")}</small>
              <b className="st-title">{languageName(code)}</b>
              <small className="st-small">{code.toUpperCase()}</small>
              <Button data-move="up" disabled={index === 0} aria-label={`Вище ${languageName(code)}`} className="st-mini" onClick={() => { step(index, "up"); }}>
                <Icon name="arrow-up" size={18} />
              </Button>
              <Button data-move="down" disabled={index === draft.languages.length - 1} aria-label={`Нижче ${languageName(code)}`} className="st-mini"
                onClick={() => { step(index, "down"); }}>
                <Icon name="arrow-down" size={18} />
              </Button>
              <Button disabled={only} aria-label={`Прибрати ${languageName(code)}`} className="st-mini"
                onClick={() => { change({ languages: draft.languages.filter((one) => one !== code) }); }}>
                <Icon name="x" size={18} />
              </Button>
            </li>
          ))}
        </ul>
        {only && <small className="text-muted">Хоча б одна мова має лишитися.</small>}
        {errors["languages"] !== undefined && <p id={`${id}-languages`} role="alert" className="text-danger">{errors["languages"]}</p>}
        {query === null ? (
          <div>
            <Button ref={addButton} onClick={() => { setQuery(""); }}>
              <span className="flex items-center gap-2"><Icon name="plus" size={18} />Додати мову</span>
            </Button>
          </div>
        ) : (
          <div className="grid gap-2">
            <div className="flex items-center gap-2">
              <input type="search" autoFocus aria-label="Назва або код мови" placeholder="Назва або код мови" className="field" value={query}
                onChange={(event) => { setQuery(event.target.value); }}
                onKeyDown={(event) => {
                  if (event.key === "Enter") {
                    event.preventDefault();
                    const first = addable[0];
                    if (first !== undefined) add(first[0]);
                  } else if (event.key === "Escape") {
                    event.preventDefault();
                    setQuery(null);
                    addButton.current?.focus();
                  }
                }} />
              <Button aria-label="Закрити пошук" className="st-mini" onClick={() => { setQuery(null); }}>
                <Icon name="x" size={18} />
              </Button>
            </div>
            <ul aria-label="Мови, які можна додати" className="grid gap-1">
              {addable.map(([code, name]) => (
                <li key={code} className="st-lang">
                  <b className="st-title">{name}</b>
                  <small className="st-small">{code.toUpperCase()}</small>
                  <Button aria-label={`Додати ${name}`} className="st-mini" onClick={() => { add(code); }}>
                    <Icon name="plus" size={18} />
                  </Button>
                </li>
              ))}
            </ul>
            {listed && <small className="text-muted">Ця мова вже є в списку.</small>}
            {addable.length === 0 && !listed && <small className="text-muted">Немає інших збігів.</small>}
          </div>
        )}
      </div>
    </div>
  );
}
