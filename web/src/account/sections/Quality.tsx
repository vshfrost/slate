import { useId } from "react";

import { Button } from "../../ui/Button";
import { QUALITIES } from "../languages";
import { Toggle } from "../Rows";
import { Playback } from "./Playback";
import type { SectionProps } from "./props";

// Якість відтворення: найнижча якість у пошуку, екранки, бітрейт, Dolby Vision, ремукс.
export function Quality(props: SectionProps) {
  const { draft, errors, change } = props;
  const id = useId();
  return (
    <div className="grid gap-8">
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
      <Playback {...props} />
    </div>
  );
}
