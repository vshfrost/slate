import { useEffect, useId, useRef, useState } from "react";

import { Icon } from "../../icons/Icon";
import { Button } from "../../ui/Button";
import { LANGUAGES, QUALITIES, languageName } from "../languages";
import { Toggle } from "../Rows";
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

      <section className="grid gap-3">
        <h3 id={`${id}-quality`} className="st-h3">Найнижча якість</h3>
        <div role="group" aria-labelledby={`${id}-quality`} aria-describedby={errors["quality"] === undefined ? undefined : `${id}-quality-error`} className="flex flex-wrap gap-2">
          {[...QUALITIES].reverse().map((quality) => (
            <Button key={quality} aria-pressed={draft.quality === quality} onClick={() => { change({ quality }); }}>{quality}</Button>
          ))}
        </div>
        {errors["quality"] !== undefined && <p id={`${id}-quality-error`} role="alert" className="text-danger">{errors["quality"]}</p>}
      </section>
      <div className="st-line">
        <Toggle label="Шукати екранки" about="Включати записи з кінозалу в результати пошуку." checked={draft.screeners} onChange={(event) => { change({ screeners: event.target.checked }); }} />
      </div>
    </div>
  );
}
