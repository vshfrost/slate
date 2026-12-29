import { useId } from "react";

import { Line } from "../Rows";
import type { SectionProps } from "./props";

// Ліміт місця під скачування.
export function Download({ draft, errors, change }: SectionProps) {
  const id = useId();
  return (
    <Line title="Ліміт скачувань, ГБ" htmlFor={id} error={errors["limit"]}>
      <input id={id} type="text" inputMode="numeric" className="field st-number" value={draft.limit} aria-invalid={errors["limit"] === undefined ? undefined : true}
        aria-describedby={errors["limit"] === undefined ? undefined : `${id}-error`} onChange={(event) => { change({ limit: event.target.value }); }} />
    </Line>
  );
}
