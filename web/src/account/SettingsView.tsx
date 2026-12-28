import { useEffect, useRef, useState, type ReactNode } from "react";
import { useBlocker } from "react-router";

import { Icon } from "../icons/Icon";
import { Button } from "../ui/Button";
import { Window } from "../ui/Window";
import { draftOf, fromServer, isDirty, merge, mistakes, NOT_SAVED, sectionOf, SECTIONS, toBody, type Draft, type Errors, type Section } from "./draft";
import { Download } from "./sections/Download";
import { Playback } from "./sections/Playback";
import { Schedule } from "./sections/Schedule";
import { Search } from "./sections/Search";
import { Services } from "./sections/Services";
import { Trackers } from "./sections/Trackers";
import { loadSettings, saveSettings } from "./settingsApi";
import type { Account, SettingsData } from "./types";

const CHANGED = "Налаштування вже змінили деінде. Ваші зміни не втрачено: перевірте їх і збережіть ще раз.";
const LOAD_FAILED = "Не вдалося завантажити налаштування";

// Шестерня під кнопкою кабінету: у налаштуваннях називається «Огляд» і веде назад.
export function Gear({ settings, onClick }: { settings: boolean; onClick: () => void }) {
  return (
    <div className="flex justify-end">
      <Button aria-label={settings ? "Огляд" : "Налаштування"} className="!px-3 min-w-[44px]" onClick={onClick}>
        <Icon name="gear" size={24} />
      </Button>
    </div>
  );
}

type Loading = { kind: "loading" } | { kind: "failed" } | { kind: "ready"; data: SettingsData };

// Налаштування кабінету. Значення читаються з сервера щоразу, коли їх відкривають: правка починається з чинних,
// а не з тих, що були при відкритті кабінету.
export function SettingsView({ account, close, saved, section }: { account: Account; close: () => void; saved: () => void; section?: Section }) {
  const [attempt, setAttempt] = useState(0);
  // key: повтор перемонтовує завантаження, без ручного скидання стану.
  return <Loader key={attempt} account={account} close={close} saved={saved} section={section} retry={() => { setAttempt(attempt + 1); }} />;
}

function Loader({ account, close, saved, section, retry }: { account: Account; close: () => void; saved: () => void; section?: Section; retry: () => void }) {
  const [state, setState] = useState<Loading>({ kind: "loading" });
  useEffect(() => {
    let current = true;
    loadSettings().then(
      (data) => { if (current) setState({ kind: "ready", data }); },
      () => { if (current) setState({ kind: "failed" }); },
    );
    return () => { current = false; };
  }, []);

  if (state.kind === "loading") {
    return (
      <div className="grid gap-6">
        <Gear settings onClick={close} />
        <p role="status" className="text-muted">Завантаження…</p>
      </div>
    );
  }
  if (state.kind === "failed") {
    return (
      <div className="grid gap-6">
        <Gear settings onClick={close} />
        <div role="alert" className="flex items-center gap-4 text-danger">
          <p>{LOAD_FAILED}</p>
          <Button onClick={retry}>Повторити</Button>
        </div>
      </div>
    );
  }
  return <Editor account={account} first={state.data} close={close} saved={saved} section={section} />;
}

function Body({ section, ...props }: { section: Section; account: Account; draft: Draft; errors: Errors; change: (patch: Partial<Draft>) => void; data: SettingsData }): ReactNode {
  switch (section) {
    case "Пошук": return <Search {...props} />;
    case "Розклад": return <Schedule {...props} />;
    case "Трекери": return <Trackers {...props} prowlarr={props.account.prowlarr} />;
    case "Завантаження": return <Download {...props} />;
    case "Відтворення": return <Playback {...props} />;
    case "Сервіси": return <Services account={props.account} />;
  }
}

function Editor({ account, first, close, saved, section: opened }: { account: Account; first: SettingsData; close: () => void; saved: () => void; section?: Section }) {
  const [data, setData] = useState(first);
  const [draft, setDraft] = useState(() => draftOf(first));
  const [section, setSection] = useState<Section>(opened ?? "Пошук");
  const [serverErrors, setServerErrors] = useState<Errors>({});
  const [notice, setNotice] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const [saving, setSaving] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const busy = useRef(false);

  const dirty = isDirty(draft, data);
  const mine = mistakes(draft, data.trackers !== null);
  const errors: Errors = { ...serverErrors, ...mine };
  const broken = new Set(Object.keys(errors).map(sectionOf));
  const blocker = useBlocker(dirty);
  const asking = leaving || blocker.state === "blocked";

  // Оновлення сторінки зі змінами питає браузер.
  useEffect(() => {
    if (!dirty) return;
    const warn = (event: BeforeUnloadEvent) => { event.preventDefault(); };
    window.addEventListener("beforeunload", warn);
    return () => { window.removeEventListener("beforeunload", warn); };
  }, [dirty]);

  const change = (patch: Partial<Draft>) => {
    setDraft((now) => ({ ...now, ...patch }));
    setServerErrors({});
    setDone(false);
  };

  // Чи збережено. Відмову й конфлікт пояснює сам, залишаючи введене на місці.
  const save = async (): Promise<boolean> => {
    if (busy.current || Object.keys(mine).length > 0) return false;
    busy.current = true;
    setSaving(true);
    setNotice(null);
    try {
      const result = await saveSettings(toBody(draft, data));
      if (result.kind === "saved") {
        setData(result.data);
        setDraft(draftOf(result.data));
        setServerErrors({});
        setDone(true);
        saved();
        return true;
      }
      if (result.kind === "refused") {
        const shown = fromServer(result.errors);
        setServerErrors(shown.errors);
        setNotice(shown.notice);
        const first = Object.keys(shown.errors)[0];
        if (first !== undefined) setSection(sectionOf(first));
      } else if (result.kind === "changed") {
        try {
          const fresh = await loadSettings();
          setDraft(merge(draft, data, fresh));
          setData(fresh);
          setNotice(CHANGED);
        } catch {
          setNotice(NOT_SAVED);
        }
      } else {
        setNotice(NOT_SAVED);
      }
      return false;
    } finally {
      busy.current = false;
      setSaving(false);
    }
  };

  const stay = () => {
    setLeaving(false);
    if (blocker.state === "blocked") blocker.reset();
  };
  const discard = () => {
    if (blocker.state === "blocked") blocker.proceed();
    else close();
  };
  const saveAndLeave = async () => {
    const blocked = blocker.state === "blocked";
    if (!(await save())) {
      stay();
      return;
    }
    if (blocked) blocker.proceed();
    else close();
  };

  return (
    <div className="grid gap-6">
      <Gear settings onClick={() => { if (dirty) setLeaving(true); else close(); }} />
      <div className="grid gap-6 lg:grid-cols-[15rem_minmax(0,1fr)]">
        <nav aria-label="Розділи налаштувань" className="flex flex-wrap content-start gap-2 lg:grid">
          {SECTIONS.map((name) => (
            <button key={name} type="button" aria-current={name === section ? "true" : undefined} aria-label={broken.has(name) ? `${name} — є помилка` : undefined}
              onClick={() => { setSection(name); }}
              className={`btn justify-start gap-2 px-4 aria-[current=true]:border-accent-light aria-[current=true]:bg-secondary ${broken.has(name) ? "text-danger" : ""}`}>
              <span className="flex items-center gap-2">
                {name}
                {broken.has(name) && <Icon name="warning-circle" size={18} />}
              </span>
            </button>
          ))}
        </nav>
        <section className="glass grid min-w-0 content-start gap-6 rounded-panel p-6">
          <h2 className="text-2xl">{section}</h2>
          <Body section={section} account={account} draft={draft} errors={errors} change={change} data={data} />
          {notice !== null && <p role="alert" className="text-danger">{notice}</p>}
          <footer className="flex flex-wrap items-center justify-between gap-4 border-t border-line pt-4">
            <p role="status" className="text-muted">{done && !dirty ? "Збережено" : dirty ? "Є незбережені зміни" : ""}</p>
            <div className="flex gap-2">
              <Button disabled={!dirty || saving} onClick={() => { setDraft(draftOf(data)); setServerErrors({}); setNotice(null); }}>Скасувати зміни</Button>
              <Button variant="primary" disabled={!dirty || saving || Object.keys(mine).length > 0} onClick={() => { void save(); }}>Зберегти</Button>
            </div>
          </footer>
        </section>
      </div>
      {asking && (
        <Window title="Незбережені зміни" onClose={stay}>
          <div className="grid gap-4">
            <p>Налаштування змінено, але не збережено.</p>
            {Object.keys(mine).length > 0 && <small className="text-muted">Щоб зберегти, спершу виправте значення з поясненням.</small>}
            <div className="flex flex-wrap justify-end gap-2">
              <Button onClick={stay}>Залишитися</Button>
              <Button variant="danger" onClick={discard}>Відкинути</Button>
              <Button variant="primary" disabled={saving || Object.keys(mine).length > 0} onClick={() => { void saveAndLeave(); }}>Зберегти</Button>
            </div>
          </div>
        </Window>
      )}
    </div>
  );
}
