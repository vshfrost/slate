import { Field } from "../../ui/Field";
import { Switch } from "../../ui/Switch";
import type { SectionProps } from "./props";

// Що вміє телевізор і що slate готує з скачаного: бітрейт, Dolby Vision, ремукс, перетворення.
export function Playback({ draft, errors, change }: SectionProps) {
  return (
    <div className="grid max-w-md gap-4">
      <Field type="text" inputMode="numeric" label="Найбільший бітрейт телевізора, Мбіт/с" value={draft.mbps} error={errors["mbps"]}
        onChange={(event) => { change({ mbps: event.target.value }); }} />
      <Switch label="Телевізор показує Dolby Vision" checked={draft.tvDv} onChange={(event) => { change({ tvDv: event.target.checked }); }} />
      <Switch label="Автоматичний ремукс після скачування" checked={draft.remux}
        onChange={(event) => { change({ remux: event.target.checked, dv: event.target.checked && draft.dv }); }} />
      <Switch label="Перетворювати Dolby Vision P7 на P8.1" checked={draft.remux && draft.dv} disabled={!draft.remux}
        onChange={(event) => { change({ dv: event.target.checked }); }} />
      <small className="text-muted">Перетворення Dolby Vision доступне, поки ввімкнено ремукс.</small>
      {errors["dv"] !== undefined && <p role="alert" className="text-danger">{errors["dv"]}</p>}
    </div>
  );
}
