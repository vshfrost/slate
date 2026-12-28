import { useEffect, useId, useRef, useState } from "react";

import { Icon } from "../../icons/Icon";
import { Button } from "../../ui/Button";
import { Switch } from "../../ui/Switch";
import { LANGUAGES, QUALITIES, languageName } from "../languages";
import type { SectionProps } from "./props";

type Move = { code: string; way: "up" | "down" };

// Мови з пріоритетом: перетягування й кнопки «Вище», «Нижче», «Прибрати»; хоча б одна лишається.
export function Search({ draft, errors, change }: SectionProps) {
  const id = useId();
  const [newLanguage, setNewLanguage] = useState("");
  const [dragged, setDragged] = useState<number | null>(null);
  // Після переміщення кнопкою фокус лишається на ній, щоб клавіатурою можна було йти далі.
  const [moved, setMoved] = useState<Move | null>(null);
  const list = useRef<HTMLUListElement>(null);
  const only = draft.languages.length === 1;
  const addable = LANGUAGES.filter(([code]) => !draft.languages.includes(code));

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
        <h3 className="text-lg">Мови</h3>
        <p className="text-muted">Шукаємо роздачі цими мовами; чим вище мова, тим важливіша. Порядок міняють перетягуванням або кнопками.</p>
        <ul ref={list} aria-label="Мови пошуку" aria-describedby={errors["languages"] === undefined ? undefined : `${id}-languages`} className="grid gap-2">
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
              className={`flex items-center gap-3 rounded-card border border-line bg-surface px-3 py-1 ${dragged === index ? "opacity-50" : ""}`}>
              <Icon name="dots-six-vertical" size={20} className="shrink-0 text-muted" />
              <span className="min-w-0 flex-1">{languageName(code)}</span>
              <Button data-move="up" disabled={index === 0} aria-label={`Вище ${languageName(code)}`} className="!px-3 min-w-[44px]" onClick={() => { step(index, "up"); }}>
                <Icon name="arrow-up" size={18} />
              </Button>
              <Button data-move="down" disabled={index === draft.languages.length - 1} aria-label={`Нижче ${languageName(code)}`} className="!px-3 min-w-[44px]"
                onClick={() => { step(index, "down"); }}>
                <Icon name="arrow-down" size={18} />
              </Button>
              <Button disabled={only} aria-label={`Прибрати ${languageName(code)}`} className="!px-3 min-w-[44px]"
                onClick={() => { change({ languages: draft.languages.filter((one) => one !== code) }); }}>
                <Icon name="x" size={18} />
              </Button>
            </li>
          ))}
        </ul>
        {only && <small className="text-muted">Хоча б одна мова має лишитися.</small>}
        {errors["languages"] !== undefined && <p id={`${id}-languages`} role="alert" className="text-danger">{errors["languages"]}</p>}
        <div className="flex flex-wrap items-center gap-2">
          <select aria-label="Нова мова" className="field !w-auto" value={newLanguage} onChange={(event) => { setNewLanguage(event.target.value); }}>
            {addable.map(([code, name]) => <option key={code} value={code}>{name}</option>)}
          </select>
          <Button disabled={addable.length === 0}
            onClick={() => { change({ languages: [...draft.languages, addable.some(([code]) => code === newLanguage) ? newLanguage : (addable[0]?.[0] ?? "")] }); }}>
            <span className="flex items-center gap-2"><Icon name="plus" size={18} />Додати мову</span>
          </Button>
        </div>
      </div>

      <div className="grid gap-2">
        <label htmlFor={`${id}-quality`} className="text-muted">Найнижча якість</label>
        <select id={`${id}-quality`} className="field !w-auto" value={draft.quality} aria-invalid={errors["quality"] === undefined ? undefined : true}
          aria-describedby={errors["quality"] === undefined ? undefined : `${id}-quality-error`} onChange={(event) => { change({ quality: event.target.value }); }}>
          {QUALITIES.map((quality) => <option key={quality} value={quality}>{quality}</option>)}
        </select>
        {errors["quality"] !== undefined && <p id={`${id}-quality-error`} role="alert" className="text-danger">{errors["quality"]}</p>}
      </div>
      <Switch label="Шукати екранки" checked={draft.screeners} onChange={(event) => { change({ screeners: event.target.checked }); }} />
    </div>
  );
}
