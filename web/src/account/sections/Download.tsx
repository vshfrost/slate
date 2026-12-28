import { Field } from "../../ui/Field";
import type { SectionProps } from "./props";

// Ліміт місця під скачування.
export function Download({ draft, errors, change }: SectionProps) {
  return (
    <div className="grid max-w-md gap-3">
      <Field type="text" inputMode="numeric" label="Ліміт скачувань, ГБ" value={draft.limit} error={errors["limit"]}
        onChange={(event) => { change({ limit: event.target.value }); }} />
      <small className="text-muted">Менший ліміт нічого не видаляє: нові скачування чекають, поки місця стане.</small>
    </div>
  );
}
