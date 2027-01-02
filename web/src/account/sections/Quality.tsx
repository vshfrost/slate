import { useId } from "react";

import { Button } from "../../ui/Button";
import { QUALITIES } from "../languages";
import { Toggle } from "../Rows";
import type { SectionProps } from "./props";

const BITRATES = ["50", "100", "150", "200"];

// Якість відтворення від головного до рідкісного: мінімальна якість, максимальний бітрейт, екранки, сумісність із телевізором.
export function Quality({ draft, errors, change }: SectionProps) {
  const id = useId();
  const mbps = draft.mbps.trim();
  return (
    <div className="grid gap-8">
      <section className="grid gap-3">
        <h3 id={`${id}-quality`} className="st-h3">Мінімальна якість</h3>
        <p className="st-about !mt-0">У пошуку показуємо версії з такою або вищою роздільною здатністю.</p>
        <div role="group" aria-labelledby={`${id}-quality`} aria-describedby={errors["quality"] === undefined ? undefined : `${id}-quality-error`} className="flex flex-wrap gap-2">
          {[...QUALITIES].reverse().map((quality) => (
            <Button key={quality} aria-pressed={draft.quality === quality} onClick={() => { change({ quality }); }}>{quality}</Button>
          ))}
        </div>
        {errors["quality"] !== undefined && <p id={`${id}-quality-error`} role="alert" className="text-danger">{errors["quality"]}</p>}
      </section>
      <section className="grid gap-3">
        <h3 id={`${id}-mbps`} className="st-h3">Максимальний бітрейт</h3>
        <p className="st-about !mt-0">Скільки даних за секунду може відтворити твій телевізор без пауз, у Мбіт/с.</p>
        <div role="group" aria-labelledby={`${id}-mbps`} className="flex flex-wrap items-center gap-2">
          {BITRATES.map((rate) => (
            <Button key={rate} aria-pressed={mbps === rate} onClick={() => { change({ mbps: rate }); }}>{rate}</Button>
          ))}
          <input type="text" inputMode="numeric" aria-label="Власний бітрейт, Мбіт/с" className="field st-number" value={draft.mbps}
            aria-invalid={errors["mbps"] === undefined ? undefined : true} aria-describedby={errors["mbps"] === undefined ? undefined : `${id}-mbps-error`}
            onChange={(event) => { change({ mbps: event.target.value }); }} />
        </div>
        {errors["mbps"] !== undefined && <p id={`${id}-mbps-error`} role="alert" className="text-danger">{errors["mbps"]}</p>}
      </section>
      <div className="st-line">
        <Toggle label="Показувати екранки" about="Додавати до результатів пошуку записи з кінозалу." checked={draft.screeners} onChange={(event) => { change({ screeners: event.target.checked }); }} />
      </div>
      <section className="grid gap-1">
        <h3 id={`${id}-compat`} className="st-h3">Сумісність із телевізором</h3>
        <div role="group" aria-labelledby={`${id}-compat`}>
          <div className="st-line">
            <Toggle label="Автоматичний ремукс після скачування" about="Перепаковувати відео в сумісний контейнер." checked={draft.remux}
              onChange={(event) => { change({ remux: event.target.checked, dv: event.target.checked && draft.dv }); }} />
          </div>
          <div className="st-line">
            <Toggle label="Телевізор показує Dolby Vision" about="Телевізор підтримує цей формат." checked={draft.tvDv}
              onChange={(event) => { change({ tvDv: event.target.checked }); }} />
          </div>
          <div className="st-line">
            <Toggle label="Перетворювати Dolby Vision P7 на P8.1" about={draft.remux ? "Для сумісності під час ремуксу." : "Спочатку ввімкніть ремукс."} checked={draft.remux && draft.dv}
              disabled={!draft.remux} onChange={(event) => { change({ dv: event.target.checked }); }} />
          </div>
          {errors["dv"] !== undefined && <p role="alert" className="mt-3 text-danger">{errors["dv"]}</p>}
        </div>
      </section>
    </div>
  );
}
