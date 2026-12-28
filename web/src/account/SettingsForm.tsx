import { useId, useState, type SyntheticEvent } from "react";

import { Button } from "../ui/Button";
import { Field } from "../ui/Field";
import { useUnsaved } from "../torrent/unsaved";
import { loadSettings, saveSettings, type FieldError } from "./settingsApi";
import { LANGUAGES, QUALITIES, languageName } from "./languages";
import type { SettingsData } from "./types";

const ZONES: [string, string][] = [
  ["Europe/Kyiv", "Київ"],
  ["Europe/Warsaw", "Варшава"],
  ["Europe/Berlin", "Берлін"],
  ["Europe/London", "Лондон"],
  ["UTC", "UTC"],
];

const NO_TRACKER = "Виберіть хоча б один трекер.";
const CHANGED = "Налаштування вже змінили. Нижче нові значення: перевірте їх і збережіть ще раз.";
const NOT_SAVED = "Не вдалося зберегти. Спробуйте ще раз.";
const NOT_LIMIT = "Вкажіть ціле число гігабайт більше нуля.";
const NO_LANGUAGE = "Залишіть хоча б одну мову.";
const NOT_MBPS = "Вкажіть ціле число Мбіт/с більше нуля.";
// Ціле число більше нуля: без знака, дробу й нулів попереду.
const WHOLE = /^[1-9]\d*$/;

const PAIR = 2;
type Pair = [string, string];
type Draft = {
  enabled: string[]; wait: Pair; series: Pair; timezone: string; remux: boolean; dv: boolean;
  // Ліміт і бітрейт — текст поля: що вписано, те й перевіряється.
  limit: string; tvDv: boolean; mbps: string;
  languages: string[]; quality: string; screeners: boolean;
};
// Ключі — місця біля полів: кожен час окремо, решта за назвою.
type Errors = Partial<Record<"trackers" | "wait0" | "wait1" | "series0" | "series1" | "timezone" | "dv" | "limit" | "mbps" | "languages" | "quality", string>>;

function draftOf({ settings, trackers }: SettingsData): Draft {
  return {
    enabled: (trackers ?? []).filter((name) => !settings.disabled_trackers.some((off) => off.toLowerCase() === name.toLowerCase())),
    wait: [settings.wait_times[0] ?? "", settings.wait_times[1] ?? ""],
    series: [settings.series_times[0] ?? "", settings.series_times[1] ?? ""],
    timezone: settings.timezone,
    remux: settings.remux,
    // Без ремуксу перетворення Dolby Vision недоступне, тож і не вважається увімкненим.
    dv: settings.remux && settings.remux_dv,
    limit: String(settings.download_limit_gb),
    tvDv: settings.tv_dolby_vision,
    mbps: String(settings.tv_max_mbps),
    languages: settings.languages,
    quality: settings.min_quality,
    screeners: settings.screeners,
  };
}

// Те саме перевіряє сервер; тут — щоб пояснення з'явилося біля поля без запиту.
function mistakes(draft: Draft, known: boolean): Errors {
  const errors: Errors = {};
  if (known && draft.enabled.length === 0) errors.trackers = NO_TRACKER;
  const pair = (values: Pair, key: "wait" | "series", what: string) => {
    const empty = values.findIndex((time) => time === "");
    if (empty >= 0) errors[`${key}${String(empty)}` as keyof Errors] = `Вкажіть час перевірки ${what}.`;
    else if (values[0] === values[1]) errors[`${key}1`] = `Вкажіть два різні часи перевірки ${what}.`;
  };
  pair(draft.wait, "wait", "листа");
  pair(draft.series, "series", "серій");
  if (draft.languages.length === 0) errors.languages = NO_LANGUAGE;
  if (!WHOLE.test(draft.limit.trim())) errors.limit = NOT_LIMIT;
  if (!WHOLE.test(draft.mbps.trim())) errors.mbps = NOT_MBPS;
  return errors;
}

function fromServer(refusals: FieldError[]): { errors: Errors; notice: string | null } {
  const errors: Errors = {};
  let notice: string | null = null;
  for (const { field, message } of refusals) {
    if (field === "disabled_trackers") errors.trackers = message;
    else if (field === "wait_times") errors.wait1 = message;
    else if (field === "series_times") errors.series1 = message;
    else if (field === "timezone") errors.timezone = message;
    else if (field === "download_limit_gb") errors.limit = message;
    else if (field === "tv_max_mbps") errors.mbps = message;
    else if (field === "languages") errors.languages = message;
    else if (field === "min_quality") errors.quality = message;
    else if (field === "remux_dv" || field === "remux") errors.dv = message;
    else notice = message;
  }
  return { errors, notice: notice ?? (refusals.length === 0 ? NOT_SAVED : null) };
}

const withZone = (current: string): [string, string][] => (ZONES.some(([value]) => value === current) ? ZONES : [...ZONES, [current, current]]);

export function SettingsForm({ data: first, onSaved, onClose }: { data: SettingsData; onSaved: (data: SettingsData) => void; onClose: () => void }) {
  const [data, setData] = useState(first);
  const [draft, setDraft] = useState(() => draftOf(first));
  const [errors, setErrors] = useState<Errors>({});
  const [notice, setNotice] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [newLanguage, setNewLanguage] = useState("");
  const trackersId = useId();
  const known = data.trackers !== null;
  useUnsaved(JSON.stringify(draft) !== JSON.stringify(draftOf(data)));

  const change = (patch: Partial<Draft>) => { setDraft((now) => ({ ...now, ...patch })); };
  const setTime = (key: "wait" | "series", index: 0 | 1, value: string) => {
    const times: Pair = [...draft[key]];
    times[index] = value;
    change({ [key]: times });
  };
  const toggle = (name: string) => {
    change({ enabled: draft.enabled.includes(name) ? draft.enabled.filter((one) => one !== name) : [...draft.enabled, name] });
  };

  const submit = async (event: SyntheticEvent) => {
    event.preventDefault();
    const found = mistakes(draft, known);
    setErrors(found);
    setNotice(null);
    if (Object.keys(found).length > 0) return;
    setSaving(true);
    const result = await saveSettings({
      revision: data.revision,
      ...(data.trackers === null ? {} : { disabled_trackers: data.trackers.filter((name) => !draft.enabled.includes(name)) }),
      // Форма правит перші два часи; решту, збережену раніше, не губимо.
      wait_times: [...draft.wait, ...data.settings.wait_times.slice(PAIR)],
      series_times: [...draft.series, ...data.settings.series_times.slice(PAIR)],
      timezone: draft.timezone,
      remux: draft.remux,
      remux_dv: draft.remux && draft.dv,
      download_limit_gb: Number(draft.limit.trim()),
      tv_dolby_vision: draft.tvDv,
      tv_max_mbps: Number(draft.mbps.trim()),
      languages: draft.languages,
      min_quality: draft.quality,
      screeners: draft.screeners,
    });
    if (result.kind === "saved") {
      onSaved(result.data);
      return;
    }
    if (result.kind === "refused") {
      const shown = fromServer(result.errors);
      setErrors(shown.errors);
      setNotice(shown.notice);
    } else if (result.kind === "changed") {
      try {
        const fresh = await loadSettings();
        setData(fresh);
        setDraft(draftOf(fresh));
        setNotice(CHANGED);
      } catch {
        setNotice(NOT_SAVED);
      }
    } else {
      setNotice(NOT_SAVED);
    }
    setSaving(false);
  };

  const times = (key: "wait" | "series", label: string) => (
    <div className="grid grid-cols-2 gap-4">
      {([0, 1] as const).map((index) => (
        <Field key={index} type="time" label={`${label} · перевірка ${String(index + 1)}`} value={draft[key][index]}
          error={errors[`${key}${String(index)}` as keyof Errors]} onChange={(event) => { setTime(key, index, event.target.value); }} />
      ))}
    </div>
  );
  const move = (index: number, step: -1 | 1) => {
    const next = [...draft.languages];
    const [one] = next.splice(index, 1);
    if (one !== undefined) next.splice(index + step, 0, one);
    change({ languages: next });
  };
  const addable = LANGUAGES.filter(([code]) => !draft.languages.includes(code));
  const zoneErrorId = `${trackersId}-zone`;
  const dvErrorId = `${trackersId}-dv`;

  return (
    <form noValidate onSubmit={(event) => { void submit(event); }} className="grid gap-6">
      <fieldset className="grid gap-2" aria-describedby={errors.trackers === undefined ? undefined : `${trackersId}-error`}>
        <legend className="mb-2 text-muted">Трекери для пошуку</legend>
        {data.trackers === null ? (
          <p>Перелік трекерів зараз недоступний: Prowlarr не відповідає.</p>
        ) : (
          <div className="flex flex-wrap gap-x-6 gap-y-2">
            {data.trackers.map((name) => (
              <label key={name} className="flex min-h-11 items-center gap-2">
                <input type="checkbox" checked={draft.enabled.includes(name)} onChange={() => { toggle(name); }} className="size-5 accent-accent" />
                {name}
              </label>
            ))}
          </div>
        )}
        <small className="text-muted">Додавати нові трекери можна в Prowlarr.</small>
        {errors.trackers !== undefined && <p id={`${trackersId}-error`} role="alert" className="text-danger">{errors.trackers}</p>}
      </fieldset>

      <section className="grid gap-4">
        <h3 className="text-lg">Щоденні перевірки</h3>
        {times("wait", "Лист очікування")}
        {times("series", "Нові серії")}
        <div className="grid gap-2">
          <label htmlFor={`${trackersId}-tz`} className="text-muted">Часовий пояс</label>
          <select id={`${trackersId}-tz`} className="field" value={draft.timezone} aria-invalid={errors.timezone === undefined ? undefined : true}
            aria-describedby={errors.timezone === undefined ? undefined : zoneErrorId} onChange={(event) => { change({ timezone: event.target.value }); }}>
            {withZone(draft.timezone).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
          {errors.timezone !== undefined && <p id={zoneErrorId} role="alert" className="text-danger">{errors.timezone}</p>}
        </div>
      </section>

      <fieldset className="grid gap-2">
        <legend className="mb-2 text-muted">Підготовка відео</legend>
        <label className="flex min-h-11 items-center gap-2">
          <input type="checkbox" checked={draft.remux} onChange={(event) => { change({ remux: event.target.checked, dv: event.target.checked && draft.dv }); }} className="size-5 accent-accent" />
          Автоматичний ремукс після скачування
        </label>
        <label className="flex min-h-11 items-center gap-2">
          <input type="checkbox" checked={draft.remux && draft.dv} disabled={!draft.remux} onChange={(event) => { change({ dv: event.target.checked }); }}
            aria-describedby={errors.dv === undefined ? undefined : dvErrorId} className="size-5 accent-accent" />
          Перетворювати Dolby Vision P7 на P8.1
        </label>
        <small className="text-muted">Перетворення Dolby Vision доступне під час ремуксу.</small>
        {errors.dv !== undefined && <p id={dvErrorId} role="alert" className="text-danger">{errors.dv}</p>}
      </fieldset>

      <section className="grid gap-4">
        <h3 className="text-lg">Місце й телевізор</h3>
        <Field type="text" inputMode="numeric" label="Ліміт скачувань, ГБ" value={draft.limit} error={errors.limit}
          onChange={(event) => { change({ limit: event.target.value }); }} />
        <label className="flex min-h-11 items-center gap-2">
          <input type="checkbox" checked={draft.tvDv} onChange={(event) => { change({ tvDv: event.target.checked }); }} className="size-5 accent-accent" />
          Телевізор показує Dolby Vision
        </label>
        <Field type="text" inputMode="numeric" label="Найбільший бітрейт телевізора, Мбіт/с" value={draft.mbps} error={errors.mbps}
          onChange={(event) => { change({ mbps: event.target.value }); }} />
        <small className="text-muted">Менший ліміт нічого не видаляє: нові скачування чекають, поки місця стане.</small>
      </section>

      <section className="grid gap-4">
        <h3 className="text-lg">Мови й якість пошуку</h3>
        <div className="grid gap-2">
          <span className="text-muted">Мови за порядком</span>
          <ul aria-label="Мови пошуку" aria-describedby={errors.languages === undefined ? undefined : `${trackersId}-languages`} className="grid gap-2">
            {draft.languages.map((code, index) => (
              <li key={code} className="flex flex-wrap items-center justify-between gap-2">
                <span>{languageName(code)}</span>
                <span className="flex gap-2">
                  <Button disabled={index === 0} onClick={() => { move(index, -1); }}>{`Вище ${languageName(code)}`}</Button>
                  <Button disabled={index === draft.languages.length - 1} onClick={() => { move(index, 1); }}>{`Нижче ${languageName(code)}`}</Button>
                  <Button onClick={() => { change({ languages: draft.languages.filter((one) => one !== code) }); }}>{`Прибрати ${languageName(code)}`}</Button>
                </span>
              </li>
            ))}
          </ul>
          {errors.languages !== undefined && <p id={`${trackersId}-languages`} role="alert" className="text-danger">{errors.languages}</p>}
          <div className="flex flex-wrap items-center gap-2">
            <select aria-label="Нова мова" className="field" value={newLanguage} onChange={(event) => { setNewLanguage(event.target.value); }}>
              {addable.map(([code, name]) => <option key={code} value={code}>{name}</option>)}
            </select>
            <Button disabled={addable.length === 0}
              onClick={() => { change({ languages: [...draft.languages, addable.some(([code]) => code === newLanguage) ? newLanguage : (addable[0]?.[0] ?? "")] }); }}>
              Додати мову
            </Button>
          </div>
        </div>
        <div className="grid gap-2">
          <label htmlFor={`${trackersId}-quality`} className="text-muted">Найнижча якість</label>
          <select id={`${trackersId}-quality`} className="field" value={draft.quality} aria-invalid={errors.quality === undefined ? undefined : true}
            aria-describedby={errors.quality === undefined ? undefined : `${trackersId}-quality-error`} onChange={(event) => { change({ quality: event.target.value }); }}>
            {QUALITIES.map((quality) => <option key={quality} value={quality}>{quality}</option>)}
          </select>
          {errors.quality !== undefined && <p id={`${trackersId}-quality-error`} role="alert" className="text-danger">{errors.quality}</p>}
        </div>
        <label className="flex min-h-11 items-center gap-2">
          <input type="checkbox" checked={draft.screeners} onChange={(event) => { change({ screeners: event.target.checked }); }} className="size-5 accent-accent" />
          Шукати екранки
        </label>
      </section>

      {notice !== null && <p role="alert" className="text-danger">{notice}</p>}
      <footer className="flex flex-wrap items-center justify-between gap-4">
        <small className="text-muted">Налаштування спільні для всіх і діють одразу.</small>
        <div className="flex gap-2">
          <Button type="submit" variant="primary" disabled={saving}>Зберегти</Button>
          <Button onClick={onClose}>Скасувати</Button>
        </div>
      </footer>
    </form>
  );
}
