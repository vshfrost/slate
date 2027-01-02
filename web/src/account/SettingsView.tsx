import { useEffect, useId, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { Link, useBlocker, useNavigate } from "react-router";

import { Icon } from "../icons/Icon";
import { useStepBack } from "../place";
import { Button } from "../ui/Button";
import { Window } from "../ui/Window";
import { ACCOUNTS, addressOf, CHANGED, draftOf, fromServer, isDirty, merge, mistakes, NOT_SAVED, sectionOf, SECTIONS, STATUS, TITLES, toBody, type Draft, type Errors, type Page, type Section } from "./draft";
import { Accounts } from "./Accounts";
import { Download } from "./sections/Download";
import { Languages } from "./sections/Languages";
import { Quality } from "./sections/Quality";
import { Schedule } from "./sections/Schedule";
import { Services } from "./sections/Services";
import { Trackers } from "./sections/Trackers";
import { loadSettings, saveSettings } from "./settingsApi";
import { Status } from "./Status";
import type { Account, SettingsData } from "./types";

const LOAD_FAILED = "Не вдалося завантажити налаштування";

// Пояснення під заголовком розділу.
const LEADS: Record<Section | typeof ACCOUNTS, string> = {
  accounts: "Поки що один спільний акаунт, його створено автоматично. Йому належать перегляди; решта налаштувань спільна.",
  languages: "Шукаємо роздачі цими мовами; чим вище мова, тим важливіша. Порядок міняють перетягуванням або кнопками.",
  quality: "Від головного до рідкісного: мінімальна якість, межа бітрейта, екранки й сумісність із телевізором.",
  limits: "Менший ліміт нічого не видаляє: нові скачування чекають, поки місця стане.",
  schedule: "Щоденні перевірки листа очікування й нових серій за вибраним часовим поясом.",
  trackers: "Додавати трекери й входити в них треба в Prowlarr: slate лише вмикає чи вимикає їх для пошуку.",
  services: "Сервіси, до яких підключений slate, і його версія.",
};
const pad = (number: number): string => String(number).padStart(2, "0");

// Рамка розділів: меню розділів ліворуч (кожен — посилання з адресою; «Стан системи» окремо знизу), заголовок і вміст праворуч.
// Зміна розділу замінює запис історії, тож «Назад» веде не на попередній розділ, а на екран, з якого відкрили налаштування.
function Frame({ page, broken, children }: { page: Section | typeof ACCOUNTS; broken: Set<Section>; children: ReactNode }) {
  const id = useId();
  return (
    <div className="st">
      <div className="st-grid">
        <nav aria-label="Розділи налаштувань" className="st-index">
          {/* «Акаунти» — окремо над нумерованим списком. */}
          <Link to={addressOf(ACCOUNTS)} replace aria-current={page === ACCOUNTS ? "page" : undefined} className="st-accounts">
            {TITLES[ACCOUNTS]}
          </Link>
          {SECTIONS.map((name, at) => (
            <Link key={name} to={addressOf(name)} replace aria-current={name === page ? "page" : undefined} aria-label={broken.has(name) ? `${TITLES[name]} — є помилка` : undefined}
              className={broken.has(name) ? "st-bad" : undefined}>
              <small aria-hidden="true">{pad(at + 1)}</small>
              <span className="flex items-center gap-3">
                {TITLES[name]}
                {broken.has(name) && <Icon name="warning-circle" size={24} />}
              </span>
            </Link>
          ))}
          {/* «Стан системи» — окремий вигляд: крок, з якого «Назад» повертає на розділ. */}
          <Link to={addressOf(STATUS)} className="st-status">
            Стан системи
            <Icon name="arrow-up-right" size={19} />
          </Link>
        </nav>
        <section aria-labelledby={`${id}-title`} className="st-main">
          {page !== ACCOUNTS && <small className="st-count">{`${pad(SECTIONS.indexOf(page) + 1)} / ${pad(SECTIONS.length)}`}</small>}
          <h2 id={`${id}-title`} className="st-h2">{TITLES[page]}</h2>
          <p className="st-lead">{LEADS[page]}</p>
          {children}
        </section>
      </div>
    </div>
  );
}

type Loading = { kind: "loading" } | { kind: "failed" } | { kind: "ready"; data: SettingsData };

type Props = { account: Account; page: Page; onDrawn: () => void };

// Налаштування. Значення читаються з сервера, коли екран відкривають: правка починається з чинних, а не з тих, що були
// при відкритті сторінки.
export function SettingsView(props: Props) {
  const [attempt, setAttempt] = useState(0);
  // key: повтор перемонтовує завантаження, без ручного скидання стану.
  return <Loader key={attempt} {...props} retry={() => { setAttempt(attempt + 1); }} />;
}

function Loader({ retry, ...props }: Props & { retry: () => void }) {
  const { page, account, onDrawn } = props;
  const [state, setState] = useState<Loading>({ kind: "loading" });
  useEffect(() => {
    let current = true;
    loadSettings().then(
      (data) => { if (current) setState({ kind: "ready", data }); },
      () => { if (current) setState({ kind: "failed" }); },
    );
    return () => { current = false; };
  }, []);

  if (state.kind === "ready") return <Editor {...props} first={state.data} />;
  // «Стан системи» налаштувань не потребує, тож не чекає на них.
  if (page === STATUS) return <Status account={account} onDrawn={onDrawn} />;
  if (page === ACCOUNTS) return <AccountsView onDrawn={onDrawn} />;
  return (
    <Frame page={page} broken={new Set()}>
      {state.kind === "loading" ? (
        <p role="status" className="text-muted">Завантаження…</p>
      ) : (
        <div role="alert" className="flex items-center gap-4 text-danger">
          <p>{LOAD_FAILED}</p>
          <Button onClick={retry}>Повторити</Button>
        </div>
      )}
    </Frame>
  );
}

// «Акаунти» налаштувань не потребують, тож не чекають на них.
export function AccountsView({ onDrawn }: { onDrawn: () => void }) {
  return (
    <Frame page={ACCOUNTS} broken={new Set()}>
      <Accounts onDrawn={onDrawn} />
    </Frame>
  );
}

function Body({ section, ...props }: { section: Section; account: Account; draft: Draft; errors: Errors; change: (patch: Partial<Draft>) => void; data: SettingsData }): ReactNode {
  switch (section) {
    case "languages": return <Languages {...props} />;
    case "quality": return <Quality {...props} />;
    case "limits": return <Download {...props} />;
    case "schedule": return <Schedule {...props} />;
    case "trackers": return <Trackers {...props} prowlarr={props.account.prowlarr} />;
    case "services": return <Services account={props.account} />;
  }
}

function Editor({ account, first, page, onDrawn }: Props & { first: SettingsData }) {
  const [data, setData] = useState(first);
  const [draft, setDraft] = useState(() => draftOf(first));
  const [serverErrors, setServerErrors] = useState<Errors>({});
  const [notice, setNotice] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const busy = useRef(false);
  const navigate = useNavigate();
  const back = useStepBack();

  const dirty = isDirty(draft, data);
  const mine = mistakes(draft, data.trackers !== null);
  const errors: Errors = { ...serverErrors, ...mine };
  const broken = new Set(Object.keys(errors).map(sectionOf));
  // Межа — вихід за налаштування: між розділами й «Станом системи» чернетка йде разом із людиною.
  // Ref, а не `dirty`: після збереження вихід має бути вільним уже цієї миті, до нового відмальовування.
  const unsaved = useRef(dirty);
  useLayoutEffect(() => { unsaved.current = dirty; }, [dirty]);
  const blocker = useBlocker(({ nextLocation }) => unsaved.current && !nextLocation.pathname.startsWith("/settings/"));
  const asking = blocker.state === "blocked";

  useLayoutEffect(() => { onDrawn(); }, [onDrawn]);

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
        unsaved.current = false;
        setData(result.data);
        setDraft(draftOf(result.data));
        setServerErrors({});
        return true;
      }
      if (result.kind === "refused") {
        const shown = fromServer(result.errors);
        setServerErrors(shown.errors);
        setNotice(shown.notice);
        const first = Object.keys(shown.errors)[0];
        if (first !== undefined) void navigate(addressOf(sectionOf(first)), { replace: true });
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

  const stay = () => { if (blocker.state === "blocked") blocker.reset(); };
  const discard = () => { if (blocker.state === "blocked") blocker.proceed(); };
  const saveAndReturn = async () => {
    if (await save()) back();
  };
  const saveAndLeave = async () => {
    if (await save()) discard();
    else stay();
  };

  const view =
    page === STATUS ? (
      <Status account={account} onDrawn={onDrawn} />
    ) : page === ACCOUNTS ? (
      <AccountsView onDrawn={onDrawn} />
    ) : (
      <Frame page={page} broken={broken}>
        <Body section={page} account={account} draft={draft} errors={errors} change={change} data={data} />
        {notice !== null && <p role="alert" className="mt-4 text-danger">{notice}</p>}
        <footer className="st-foot">
          <p role="status" className="st-about !m-0">{dirty ? "Є незбережені зміни" : ""}</p>
          <div className="flex gap-2">
            <Button disabled={!dirty || saving} onClick={() => { setDraft(draftOf(data)); setServerErrors({}); setNotice(null); }}>Скасувати зміни</Button>
            <Button variant="primary" disabled={!dirty || saving || Object.keys(mine).length > 0} onClick={() => { void saveAndReturn(); }}>Зберегти й повернутися</Button>
          </div>
        </footer>
      </Frame>
    );

  return (
    <>
      {view}
      {asking && (
        <Window title="Незбережені зміни" onClose={stay}>
          <div className="grid gap-4">
            <p>Налаштування змінено, але не збережено.</p>
            {Object.keys(mine).length > 0 && <small className="text-muted">Щоб зберегти, спершу виправте значення з поясненням.</small>}
            <div className="flex flex-wrap justify-end gap-2">
              <Button onClick={stay}>Залишитися</Button>
              <Button variant="danger" onClick={discard}>Відкинути</Button>
              <Button variant="primary" disabled={saving || Object.keys(mine).length > 0} onClick={() => { void saveAndLeave(); }}>Зберегти й вийти</Button>
            </div>
          </div>
        </Window>
      )}
    </>
  );
}
