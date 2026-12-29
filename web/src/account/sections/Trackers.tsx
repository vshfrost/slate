import { useProwlarr } from "../../prowlarr/ProwlarrAccess";
import { Icon } from "../../icons/Icon";
import { Button } from "../../ui/Button";
import { Toggle } from "../Rows";
import type { ProwlarrButton } from "../types";
import type { SectionProps } from "./props";

// Трекери пошуку: у slate їх лише вмикають і вимикають, додавання й вхід — у Prowlarr.
export function Trackers({ draft, errors, change, data, prowlarr }: SectionProps & { prowlarr: ProwlarrButton }) {
  const { open, error } = useProwlarr();
  const { trackers } = data;
  const toggle = (name: string) => {
    const on = draft.enabled.includes(name) ? draft.enabled.filter((one) => one !== name) : [...draft.enabled, name];
    // Порядок як у Prowlarr, а не як людина натискала: так «нічого не змінено» видно по чернетці.
    change({ enabled: (trackers ?? []).filter((one) => on.includes(one)) });
  };
  return (
    <div className="grid gap-6">
      {trackers === null ? (
        <p className="text-danger">Prowlarr не відповідає: трекери змінити не можна.</p>
      ) : (
        <ul aria-label="Трекери">
          {trackers.map((name) => (
            <li key={name} className="st-line">
              <Toggle label={name} checked={draft.enabled.includes(name)} onChange={() => { toggle(name); }} />
            </li>
          ))}
        </ul>
      )}
      {errors["trackers"] !== undefined && <p role="alert" className="text-danger">{errors["trackers"]}</p>}
      <div className="grid gap-2">
        {prowlarr.available ? (
          <div className="flex flex-wrap gap-2">
            <Button disabled={trackers === null} onClick={open}>
              <span className="flex items-center gap-2"><Icon name="plus" size={18} />Додати трекер</span>
            </Button>
            <Button disabled={trackers === null} onClick={open}>
              <span className="flex items-center gap-2"><Icon name="arrow-up-right" size={18} />Вхід у трекер</span>
            </Button>
          </div>
        ) : (
          <>
            <p className="text-muted">Відкрити Prowlarr з борди не вийде. На сервері виконайте команду</p>
            <code className="st-code">{prowlarr.command}</code>
          </>
        )}
        {error !== null && <p role="alert" className="text-danger">{error}</p>}
      </div>
    </div>
  );
}
