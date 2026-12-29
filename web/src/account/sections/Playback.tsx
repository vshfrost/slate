import { useId } from "react";

import { Line, Toggle } from "../Rows";
import type { SectionProps } from "./props";

// Що вміє телевізор і що slate готує з скачаного: бітрейт, Dolby Vision, ремукс, перетворення.
export function Playback({ draft, errors, change }: SectionProps) {
  const id = useId();
  return (
    <div>
      <Line title="Найбільший бітрейт телевізора, Мбіт/с" about="Межа для телевізора." htmlFor={id} error={errors["mbps"]}>
        <input id={id} type="text" inputMode="numeric" className="field st-number" value={draft.mbps} aria-invalid={errors["mbps"] === undefined ? undefined : true}
          aria-describedby={errors["mbps"] === undefined ? undefined : `${id}-error`} onChange={(event) => { change({ mbps: event.target.value }); }} />
      </Line>
      <div className="st-line">
        <Toggle label="Телевізор показує Dolby Vision" about="Телевізор підтримує цей формат." checked={draft.tvDv}
          onChange={(event) => { change({ tvDv: event.target.checked }); }} />
      </div>
      <div className="st-line">
        <Toggle label="Автоматичний ремукс після скачування" about="Перепаковувати відео в сумісний контейнер." checked={draft.remux}
          onChange={(event) => { change({ remux: event.target.checked, dv: event.target.checked && draft.dv }); }} />
      </div>
      <div className="st-line">
        <Toggle label="Перетворювати Dolby Vision P7 на P8.1" about={draft.remux ? "Для сумісності під час ремуксу." : "Спочатку ввімкніть ремукс."} checked={draft.remux && draft.dv}
          disabled={!draft.remux} onChange={(event) => { change({ dv: event.target.checked }); }} />
      </div>
      {errors["dv"] !== undefined && <p role="alert" className="mt-3 text-danger">{errors["dv"]}</p>}
    </div>
  );
}
