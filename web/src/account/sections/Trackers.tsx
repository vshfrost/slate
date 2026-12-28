import { useProwlarr } from "../../prowlarr/ProwlarrAccess";
import { Icon } from "../../icons/Icon";
import { Button } from "../../ui/Button";
import { Switch } from "../../ui/Switch";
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
        <ul aria-label="Трекери" className="grid gap-1">
          {trackers.map((name) => (
            <li key={name} className="rounded-card border border-line bg-surface px-4">
              <Switch label={name} checked={draft.enabled.includes(name)} onChange={() => { toggle(name); }} />
            </li>
          ))}
        </ul>
      )}
      {errors["trackers"] !== undefined && <p role="alert" className="text-danger">{errors["trackers"]}</p>}
      <div className="grid gap-2">
        <p className="text-muted">Додавати трекери й входити в них треба в Prowlarr: slate лише вмикає чи вимикає їх для пошуку.</p>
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
            <code className="rounded-card bg-surface px-3 py-2">{prowlarr.command}</code>
          </>
        )}
        {error !== null && <p role="alert" className="text-danger">{error}</p>}
      </div>
    </div>
  );
}
