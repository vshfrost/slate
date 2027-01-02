import { useEffect, useRef, useState } from "react";

import { Icon } from "../../icons/Icon";
import { useProwlarr } from "../../prowlarr/ProwlarrAccess";
import { Button } from "../../ui/Button";
import { Toggle } from "../Rows";
import type { Account } from "../types";
import { loadTrackers, testTracker, type CheckResult, type Privacy, type TrackerRow } from "../trackersApi";
import type { SectionProps } from "./props";

const UNAVAILABLE = "Prowlarr не відповідає: трекери змінити не можна.";
const LAST = "Останній увімкнений трекер вимкнути не можна: пошуку потрібне хоч одне джерело.";

const PRIVACY: Record<Privacy, string> = { public: "Публічний", semi_private: "Напівприватний", private: "Приватний" };

type Label = "Працює" | "Помилка" | "Вимкнено" | "Потрібен вхід" | "Перевіряємо";
type Shown = { label: Label; note: string | null };

type Loaded = { kind: "loading" } | { kind: "failed" } | { kind: "ready"; rows: TrackerRow[] };
// Перевірка всіх: `at` — яка за рахунком; після кінця чи зупинки `at` — скільки дійшло.
type Batch = { at: number; total: number; phase: "running" | "done" | "stopped" };

// Стан рядка: що відбувається зараз, потім що сказала остання перевірка, потім що знає сервер.
function shownOf(row: TrackerRow, { on, checking, result, login }: { on: boolean; checking: boolean; result: CheckResult | undefined; login: boolean }): Shown {
  if (checking) return { label: "Перевіряємо", note: null };
  if (!on) return { label: "Вимкнено", note: null };
  if (result !== undefined) {
    if (result.status === "ok") return { label: "Працює", note: null };
    return { label: result.status === "off" ? "Вимкнено" : "Помилка", note: result.reason };
  }
  if (login) return { label: "Потрібен вхід", note: null };
  if (row.problem !== null) return { label: "Помилка", note: row.problem };
  return { label: "Працює", note: null };
}

function progressText({ at, total, phase }: Batch): string {
  if (phase === "running") return `Перевіряємо ${String(at)} з ${String(total)}`;
  if (phase === "stopped") return `Зупинено: перевірено ${String(at)} з ${String(total)}`;
  return `Перевірено ${String(total)} з ${String(total)}`;
}

function OpenProwlarr({ account }: { account: Account }) {
  const { open, error } = useProwlarr();
  if (!account.prowlarr.available) {
    return (
      <>
        <p className="text-muted">Відкрити Prowlarr з борди не вийде. На сервері виконайте команду</p>
        <code className="st-code">{account.prowlarr.command}</code>
      </>
    );
  }
  return (
    <>
      <button type="button" onClick={open} aria-label="Відкрити Prowlarr" className="st-jump">
        Відкрити Prowlarr
        <Icon name="arrow-up-right" size={19} />
      </button>
      {error !== null && <p role="alert" className="text-danger">{error}</p>}
    </>
  );
}

// Трекери пошуку: у slate їх лише вмикають, вимикають і перевіряють; додавання й вхід — у Prowlarr.
export function Trackers({ draft, errors, change, data, account }: SectionProps & { account: Account }) {
  const [loaded, setLoaded] = useState<Loaded>({ kind: "loading" });
  const [results, setResults] = useState<Record<number, CheckResult>>({});
  const [checking, setChecking] = useState<number | null>(null);
  const [batch, setBatch] = useState<Batch | null>(null);
  const alive = useRef(true);
  const stopping = useRef(false);

  useEffect(() => {
    alive.current = true;
    loadTrackers().then(
      (rows) => { if (alive.current) setLoaded(rows === null ? { kind: "failed" } : { kind: "ready", rows }); },
      () => { if (alive.current) setLoaded({ kind: "failed" }); },
    );
    // Пішли з розділу: нові перевірки не починаються (поточна доходить до кінця, її результат нікуди не йде).
    return () => { alive.current = false; };
  }, []);

  const { trackers } = data;
  const busy = checking !== null;
  const login = account.statuses.some((one) => one.id === "prowlarr" && one.state === "login_required");

  const toggle = (name: string) => {
    const on = draft.enabled.includes(name) ? draft.enabled.filter((one) => one !== name) : [...draft.enabled, name];
    // Порядок як у Prowlarr, а не як людина натискала: так «нічого не змінено» видно по чернетці.
    change({ enabled: (trackers ?? []).filter((one) => on.includes(one)) });
  };

  const check = async (id: number) => {
    setChecking(id);
    const result = await testTracker(id);
    if (!alive.current) return;
    setResults((before) => ({ ...before, [id]: result }));
    setChecking(null);
  };

  // Через функцію: після присвоєння `false` TypeScript вважає прапорець незмінним, а його ставить кнопка «Зупинити».
  const stopAsked = (): boolean => stopping.current;

  const checkAll = async (rows: TrackerRow[]) => {
    const ids = rows.filter((row) => draft.enabled.includes(row.name)).map((row) => row.id);
    stopping.current = false;
    let at = 0;
    for (const id of ids) {
      if (!alive.current || stopAsked()) break;
      at += 1;
      setBatch({ at, total: ids.length, phase: "running" });
      await check(id);
    }
    if (alive.current) setBatch({ at, total: ids.length, phase: stopAsked() && at < ids.length ? "stopped" : "done" });
  };

  const running = batch?.phase === "running";
  const rows = loaded.kind === "ready" && trackers !== null ? loaded.rows : null;
  return (
    <div className="grid gap-6">
      {loaded.kind === "loading" && trackers !== null && <p role="status" className="text-muted">Завантаження…</p>}
      {loaded.kind !== "loading" && rows === null && <p className="text-danger">{UNAVAILABLE}</p>}
      {rows !== null && (
        <div className="grid gap-3">
          <div className="flex flex-wrap items-center gap-3">
            <Button disabled={busy} onClick={() => { void checkAll(rows); }}>Перевірити всі</Button>
            {running && <Button onClick={() => { stopping.current = true; }}>Зупинити</Button>}
            {batch !== null && <p role="status" className="text-muted">{progressText(batch)}</p>}
          </div>
          <ul aria-label="Трекери">
            {rows.map((row) => {
              const on = draft.enabled.includes(row.name);
              const last = on && draft.enabled.length === 1;
              const shown = shownOf(row, { on, checking: checking === row.id, result: results[row.id], login });
              return (
                <li key={row.id} className="st-line">
                  <Toggle label={row.name} checked={on} disabled={last} {...(last ? { about: LAST } : {})} onChange={() => { toggle(row.name); }} />
                  <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-2">
                    <span className="text-muted">{PRIVACY[row.privacy]}</span>
                    <strong className="font-medium">{shown.label}</strong>
                    <Button disabled={busy} aria-label={`Перевірити ${row.name}`} onClick={() => { void check(row.id); }}>Перевірити</Button>
                  </div>
                  {shown.note !== null && <p className="st-about">{shown.note}</p>}
                </li>
              );
            })}
          </ul>
        </div>
      )}
      {errors["trackers"] !== undefined && <p role="alert" className="text-danger">{errors["trackers"]}</p>}
      <div className="grid gap-2">
        <OpenProwlarr account={account} />
      </div>
    </div>
  );
}
