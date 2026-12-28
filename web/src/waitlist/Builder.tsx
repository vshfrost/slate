import { useEffect, useRef, useState } from "react";
import { useBlocker } from "react-router";

import { Icon } from "../icons/Icon";
import { ApiError } from "../search/api";
import { Button } from "../ui/Button";
import { NoPoster } from "../ui/NoPoster";
import { Switch } from "../ui/Switch";
import { Window } from "../ui/Window";
import { checkNow, keepWaiting, orderRow, removeEntry, saveConditions } from "./api";
import { copyOf, isDirty, languageName, merged, RANGES, RESOLUTIONS, SOURCES, toggled } from "./draft";
import type { WaitConditions, WaitItem } from "./types";

const FAILED = "Не вдалося виконати. Спробуй ще раз.";
const STALE = "Хтось уже змінив ці умови. Ми підтягнули його зміни, а твої правки лишились на місці — перевір і збережи ще раз.";
const reason = (error: unknown) => (error instanceof Error ? error.message : FAILED);

const more = (n: number) => {
  const last = n % 10;
  const word = n % 100 >= 11 && n % 100 <= 14 ? "варіантів" : last === 1 ? "варіант" : last >= 2 && last <= 4 ? "варіанти" : "варіантів";
  return `${String(n)} ${word}`;
};

const date = (iso: string) => new Date(iso).toLocaleDateString("uk-UA", { day: "numeric", month: "long", year: "numeric" });

type Ask = { kind: "close" } | { kind: "season"; to: number } | null;

// Конструктор умов запису: постер ліворуч, умови праворуч. Усе, що людина не зберегла, питає перед закриттям і зміною сезону.
export function Builder({ item, languages, onClose, reload, onRemoved, changed }: {
  item: WaitItem;
  languages: string[];
  onClose: () => void;
  reload: () => Promise<void>;
  onRemoved: () => void;
  changed: (item: WaitItem) => void;
}) {
  const [base, setBase] = useState(item);
  const [draft, setDraft] = useState(() => copyOf(item.conditions));
  const [notice, setNotice] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);
  const [ask, setAsk] = useState<Ask>(null);
  const [stopping, setStopping] = useState(false);
  const [adding, setAdding] = useState(false);
  const working = useRef(false);
  const leaving = useRef(false);

  const dirty = isDirty(draft, base.conditions);

  // Сервер віддав нову версію запису (наша правка, чужа правка чи хід перевірки): підтягуємо, правки людини лишаємо.
  if (item !== base) {
    if (item.version !== base.version) setDraft((now) => merged(now, base.conditions, item.conditions));
    setBase(item);
  }

  const blocker = useBlocker(() => dirty && !leaving.current);
  const blocked = blocker.state === "blocked";
  const question = ask !== null || blocked;

  useEffect(() => {
    if (!dirty) return;
    const warn = (event: BeforeUnloadEvent) => { event.preventDefault(); };
    window.addEventListener("beforeunload", warn);
    return () => { window.removeEventListener("beforeunload", warn); };
  }, [dirty]);

  const leave = (then: () => void) => {
    leaving.current = true;
    if (blocked) blocker.proceed();
    else then();
  };

  // Чи збережено. Відмову й конфлікт пояснює сам, лишаючи введене на місці.
  const save = async (season?: number, conditions: WaitConditions = draft): Promise<boolean> => {
    if (working.current) return false;
    working.current = true;
    setBusy(true);
    setNotice(null);
    try {
      const saved = await saveConditions(item.id, { ...conditions, version: base.version, ...(season === undefined ? {} : { season }) });
      changed(saved);
      setDone(true);
      return true;
    } catch (error) {
      if (error instanceof ApiError && error.code === "stale_version") {
        setNotice(STALE);
        await reload().catch(() => undefined);
      } else setNotice(reason(error));
      return false;
    } finally {
      working.current = false;
      setBusy(false);
    }
  };

  const change = (patch: Partial<WaitConditions>) => {
    setDraft((now) => ({ ...now, ...patch }));
    setDone(false);
    setNotice(null);
  };

  const attempt = async (action: () => Promise<unknown>): Promise<boolean> => {
    if (working.current) return false;
    working.current = true;
    setBusy(true);
    setNotice(null);
    try {
      await action();
      return true;
    } catch (error) {
      setNotice(reason(error));
      return false;
    } finally {
      working.current = false;
      setBusy(false);
    }
  };

  const verify = async () => {
    if (dirty && !(await save())) return;
    if (await attempt(() => checkNow(item.id))) await reload().catch(() => undefined);
  };

  const stop = async () => {
    if (await attempt(() => removeEntry(item.id))) {
      leaving.current = true;
      await reload().catch(() => undefined);
      onRemoved();
    }
  };

  const add = async () => {
    const offer = item.offer;
    if (offer === null || offer === undefined) return;
    setAdding(true);
    if (await attempt(() => orderRow(item.id, offer.n, offer.method))) await reload().catch(() => undefined);
    else setAdding(false);
  };

  const keep = async () => {
    if (await attempt(() => keepWaiting(item.id))) await reload().catch(() => undefined);
  };

  const season = (delta: number) => {
    if (item.season === null) return;
    const to = item.season + delta;
    if (dirty) setAsk({ kind: "season", to });
    else void save(to, base.conditions);
  };

  const stay = () => {
    setAsk(null);
    if (blocked) blocker.reset();
  };

  const discard = () => {
    const was = ask;
    setAsk(null);
    setDraft(copyOf(base.conditions));
    setDone(false);
    if (was?.kind === "season") void save(was.to, base.conditions);
    else leave(onClose);
  };

  const saveAndGo = async () => {
    const was = ask;
    setAsk(null);
    if (was?.kind === "season") {
      await save(was.to);
      return;
    }
    if (await save()) leave(onClose);
    else if (blocked) blocker.reset();
  };

  const checking = item.check.state === "checking";
  const needsLanguage = draft.languages.length === 0;
  const fail = item.stage === "error" ? (item.auto?.error ?? "Не вдалося додати") : item.check.error;
  const checked = item.check.checked;
  const total = item.check.total;

  return (
    <>
      <Window title={item.title} wide onClose={() => { if (dirty) setAsk({ kind: "close" }); else leave(onClose); }}>
        <div className="grid gap-6 sm:grid-cols-[minmax(7rem,12rem)_minmax(0,1fr)]">
          <div>
            {item.poster === null ? <NoPoster className="rounded-card" /> : <img src={item.poster} alt="" className="aspect-[2/3] w-full rounded-card object-cover" />}
          </div>
          <div className="grid min-w-0 content-start gap-4">
            <p className="text-muted">
              {item.year !== null && <span>{`${String(item.year)} · `}</span>}
              {`Додано ${date(item.added_at)}`}
            </p>

            {item.season !== null && (
              <div role="group" aria-label="Сезон" className="flex items-center gap-2">
                <Button aria-label="Попередній сезон" className="!px-3 min-w-[44px]" disabled={busy || item.season <= 1} onClick={() => { season(-1); }}>
                  <Icon name="arrow-left" size={18} />
                </Button>
                <span>{`Сезон ${String(item.season)}`}</span>
                <Button aria-label="Наступний сезон" className="!px-3 min-w-[44px]" disabled={busy} onClick={() => { season(1); }}>
                  <Icon name="arrow-right" size={18} />
                </Button>
              </div>
            )}

            {item.state === "found" && (
              <section aria-label="Знайдено" className="grid gap-2 rounded-card border border-line p-4">
                {item.offer === null || item.offer === undefined ? (
                  <p>Знайдено роздачі. Вибери версію на картці тайтла.</p>
                ) : (
                  <>
                    <p>{`Знайдено: ${item.offer.quality}`}</p>
                    <p className="text-muted">{`${item.offer.method === "stream" ? "Стрім" : "Скачування"}${item.offer.others > 0 ? ` · ще ${more(item.offer.others)}` : ""}`}</p>
                    {adding && <p role="status">Додаємо…</p>}
                    <div className="flex flex-wrap gap-2">
                      <Button variant="primary" disabled={busy || adding} onClick={() => { void add(); }}>Додати</Button>
                      <Button disabled={busy || adding} onClick={() => { void keep(); }}>Ще чекаємо</Button>
                    </div>
                  </>
                )}
              </section>
            )}

            {fail !== null && (
              <div className="flex flex-wrap items-center gap-3 text-danger">
                <p role="alert" className="min-w-0 grow">{fail}</p>
                <Button disabled={busy || checking} onClick={() => { void verify(); }}>Повторити</Button>
              </div>
            )}
            {draft.languages.length === 0 && item.needs_language && (
              <p role="alert" className="text-danger">Жодної мови запису немає в налаштуваннях. Вибери хоча б одну мову.</p>
            )}

            <Checks legend="Роздільність" all={RESOLUTIONS} chosen={draft.resolutions} onChange={(next) => { change({ resolutions: next }); }} />
            <Checks legend="Діапазон" all={RANGES} chosen={draft.ranges} onChange={(next) => { change({ ranges: next }); }} />
            <Checks legend="Джерело" all={SOURCES} chosen={draft.sources} onChange={(next) => { change({ sources: next }); }} />
            <Checks legend="Мови аудіо" all={languages.map((code): [string, string] => [code, languageName(code)])} chosen={draft.languages} onChange={(next) => { change({ languages: next }); }} />
            <Switch label="Автододавання" checked={draft.auto_add} onChange={(event) => { change({ auto_add: event.target.checked }); }} />

            <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-3">
              <p role="status" className="text-muted">{dirty ? "Є незбережені зміни" : done ? "Збережено" : ""}</p>
              <Button variant="primary" disabled={!dirty || busy || needsLanguage} onClick={() => { void save(); }}>Зберегти</Button>
            </footer>
            {notice !== null && <p role="alert" className="text-danger">{notice}</p>}

            {checking && (
              <div className="grid gap-2">
                <p>{total > 0 ? `Перевіряємо: ${String(checked)} з ${String(total)}` : "Перевіряємо…"}</p>
                {total > 0 && (
                  <div role="progressbar" aria-label="Перевірка" aria-valuemin={0} aria-valuemax={total} aria-valuenow={checked} className="h-2 w-full overflow-hidden rounded-full bg-secondary">
                    <div className="h-full rounded-full bg-accent-light" style={{ width: `${String(Math.min(100, Math.round((checked / total) * 100)))}%` }} />
                  </div>
                )}
              </div>
            )}
            {!checking && item.check.last_checked_at !== null && <p className="text-muted">{`Остання перевірка: ${new Date(item.check.last_checked_at).toLocaleString("uk-UA", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" })}`}</p>}

            {/* Сталі місця, завжди в межах вікна: підтвердження стає на місце кнопок, нічого не зсуваючи. */}
            <div className="builder-actions">
              <p className="min-h-[3.5rem] text-muted" aria-live="polite">
                {stopping ? `Припинити стеження за «${item.title}»? Додана роздача лишиться.` : dirty ? "Спершу збережемо зміни умов." : ""}
              </p>
              <div role="group" aria-label="Дії" className="grid grid-cols-2 gap-2">
                {stopping ? (
                  <>
                    <Button disabled={busy} onClick={() => { setStopping(false); }}>Скасувати</Button>
                    <Button variant="danger" disabled={busy} onClick={() => { void stop(); }}>Припинити стеження</Button>
                  </>
                ) : (
                  <>
                    <Button disabled={busy || checking || needsLanguage} onClick={() => { void verify(); }}>Перевірити зараз</Button>
                    <Button variant="danger" disabled={busy} onClick={() => { setStopping(true); }}>Припинити стеження</Button>
                  </>
                )}
              </div>
            </div>
          </div>
        </div>
      </Window>
      {question && (
        <Window title="Незбережені зміни" onClose={stay}>
          <div className="grid gap-4">
            <p>{ask?.kind === "season" ? "Умови змінено, але не збережено. Перед зміною сезону їх можна зберегти чи відкинути." : "Умови змінено, але не збережено."}</p>
            <div className="flex flex-wrap justify-end gap-2">
              <Button onClick={stay}>Залишитися</Button>
              <Button variant="danger" onClick={discard}>Відкинути</Button>
              <Button variant="primary" disabled={busy || needsLanguage} onClick={() => { void saveAndGo(); }}>Зберегти</Button>
            </div>
          </div>
        </Window>
      )}
    </>
  );
}

// Категорія умов: кілька значень, але не жодного. Останнє значення не знімається: `aria-disabled` лишає його в порядку Tab.
function Checks({ legend, all, chosen, onChange }: { legend: string; all: [string, string][]; chosen: string[]; onChange: (next: string[]) => void }) {
  const last = chosen.length === 1;
  const values = all.map(([value]) => value);
  return (
    <fieldset className="grid gap-1">
      <legend className="mb-1">{legend}</legend>
      <div className="flex flex-wrap gap-x-4">
        {all.map(([value, name]) => {
          const locked = last && chosen.includes(value);
          return (
            <label key={value} className="flex min-h-[44px] items-center gap-2">
              <input type="checkbox" className="size-5 accent-accent" checked={chosen.includes(value)} aria-disabled={locked || undefined}
                onChange={() => { if (!locked) onChange(toggled(chosen, value, values)); }} />
              {name}
            </label>
          );
        })}
      </div>
      {last && <small className="text-muted">Лишається хоча б одне значення</small>}
    </fieldset>
  );
}

