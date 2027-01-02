import { useId } from "react";

import { Icon } from "../../icons/Icon";
import { Button } from "../../ui/Button";
import { Line } from "../Rows";
import { isClock, nextLabel, tooClose } from "../schedule";
import type { Account } from "../types";
import type { SectionProps } from "./props";

const ZONES: [string, string][] = [
  ["Europe/Kyiv", "Київ"],
  ["Europe/Warsaw", "Варшава"],
  ["Europe/Berlin", "Берлін"],
  ["Europe/London", "Лондон"],
  ["UTC", "UTC"],
];
const withZone = (current: string): [string, string][] => (ZONES.some(([value]) => value === current) ? ZONES : [...ZONES, [current, current]]);

// Час нової перевірки: перша вільна година, починаючи з 12:00.
function freeTime(times: string[]): string {
  for (let step = 0; step < 24; step += 1) {
    const time = `${String((12 + step) % 24).padStart(2, "0")}:00`;
    if (!times.includes(time)) return time;
  }
  return "12:00";
}

type Group = { key: "wait" | "series"; title: string; next: "waitlist" | "series" };
const GROUPS: [Group, Group] = [
  { key: "wait", title: "Лист очікування", next: "waitlist" },
  { key: "series", title: "Нові серії", next: "series" },
];
const CLOSE = "Між перевірками менше 15 хвилин. Попередня перевірка ще може тривати.";

function TimeGroup({ group, other, account, draft, errors, change }: SectionProps & { account: Account; group: Group; other: Group }) {
  const id = useId();
  const times = draft[group.key];
  const only = times.length === 1;
  const set = (next: string[]) => { change({ [group.key]: next }); };
  return (
    <section aria-labelledby={`${id}-title`} className="st-block grid gap-3">
      <h3 id={`${id}-title`} className="st-h3">{group.title}</h3>
      <p className="st-about !m-0">{nextLabel(account.next_checks[group.next])}</p>
      <ul aria-label={group.title} className="grid gap-2">
        {times.map((time, index) => {
          const key = `${group.key}.${String(index)}`;
          const error = errors[key];
          const name = `${group.title} · час ${String(index + 1)}`;
          return (
            <li key={index} className="grid gap-1">
              <div className="flex items-center gap-2">
                <input type="text" inputMode="numeric" placeholder="ГГ:ХХ" autoComplete="off" aria-label={name} value={time} aria-invalid={error === undefined ? undefined : true}
                  aria-describedby={error === undefined ? undefined : `${id}-${String(index)}-error`} className="field !w-32 tabular-nums"
                  onChange={(event) => { set(times.map((one, at) => (at === index ? event.target.value.trim() : one))); }} />
                <Button disabled={!isClock(time) || draft[other.key].includes(time)} aria-label={`Копіювати ${time} у «${other.title}»`} onClick={() => { change({ [other.key]: [...draft[other.key], time] }); }}>
                  Копіювати
                </Button>
                <Button disabled={only} aria-label={`Прибрати ${name}`} className="!px-3 min-w-[44px]" onClick={() => { set(times.filter((_, at) => at !== index)); }}>
                  <Icon name="x" size={18} />
                </Button>
              </div>
              {error !== undefined && <p id={`${id}-${String(index)}-error`} role="alert" className="text-danger">{error}</p>}
            </li>
          );
        })}
      </ul>
      {only && <small className="text-muted">Хоча б один час має лишитися.</small>}
      <div>
        <Button aria-label={`Додати час, ${group.title}`} onClick={() => { set([...times, freeTime(times)]); }}>
          <span className="flex items-center gap-2"><Icon name="plus" size={18} />Додати час</span>
        </Button>
      </div>
      {tooClose(times) && <p role="status" className="text-muted">{CLOSE}</p>}
      {errors[group.key] !== undefined && <p role="alert" className="text-danger">{errors[group.key]}</p>}
    </section>
  );
}

// Щоденні перевірки листа й серій: будь-яка кількість різних часів у форматі 24 год за вибраним часовим поясом.
export function Schedule(props: SectionProps & { account: Account }) {
  const id = useId();
  const { draft, errors, change } = props;
  const error = errors["timezone"];
  return (
    <div>
      <Line title="Часовий пояс" about="Усі перевірки щодня · 24 год" htmlFor={`${id}-zone`} error={error === undefined ? undefined : error}>
        <select id={`${id}-zone`} className="field !w-auto" value={draft.timezone} aria-invalid={error === undefined ? undefined : true}
          aria-describedby={error === undefined ? undefined : `${id}-zone-error`} onChange={(event) => { change({ timezone: event.target.value }); }}>
          {withZone(draft.timezone).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
      </Line>
      <TimeGroup group={GROUPS[0]} other={GROUPS[1]} {...props} />
      <TimeGroup group={GROUPS[1]} other={GROUPS[0]} {...props} />
    </div>
  );
}
