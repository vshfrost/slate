import { useState, type ReactNode } from "react";

import { useProwlarr } from "../prowlarr/ProwlarrAccess";
import { useQBittorrent } from "../qbittorrent/QBittorrentAccess";
import { Button } from "../ui/Button";
import { Progress } from "../ui/Progress";
import { Window } from "../ui/Window";
import { languageName } from "./languages";
import { SettingsForm } from "./SettingsForm";
import { loadSettings } from "./settingsApi";
import type { Account, Disk, ProwlarrButton, Settings, SettingsData, Telegram } from "./types";

const comma = (value: number) => String(Math.round(value * 10) / 10).replace(".", ",");
const gb = (bytes: number) => `${comma(bytes / 1024 ** 3)} ГБ`;
const UNKNOWN = "невідомо";

function Facts({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2">
      {rows.map(([label, value]) => (
        <div key={label} className="contents">
          <dt className="text-muted">{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

const Panel = ({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) => (
  <section className="glass grid gap-4 rounded-panel p-6">
    <div className="flex items-center justify-between gap-4">
      <h3 className="text-xl">{title}</h3>
      {action}
    </div>
    {children}
  </section>
);

const PROWLARR_ABOUT = "Додавати, змінювати, перевіряти й видаляти трекери та налаштування пошуку.";
const QBITTORRENT_ABOUT = "Дивитися чергу скачувань, ставити на паузу й продовжувати, обмежувати швидкість.";

type ServiceAccess = { open: () => void; error: string | null };

// Сервіс відкривається не посиланням: доступ дає натискання, а закрити його вміє лише борда.
function AccessCard({ name, about, button, access }: { name: string; about: string; button: ProwlarrButton; access: ServiceAccess }) {
  const { open, error } = access;
  if (!button.available) {
    return (
      <div className="glass grid gap-2 rounded-panel p-6">
        <h3 className="text-xl">{name}</h3>
        <p className="text-muted">Відкрити з борди не вийде. На сервері виконайте команду</p>
        <code className="rounded-card bg-surface px-3 py-2">{button.command}</code>
      </div>
    );
  }
  return (
    <div className="grid gap-2">
      <button type="button" onClick={open} aria-label={`${name} · відкрити в новій вкладці`}
        className="glass grid gap-2 rounded-panel p-6 text-left">
        <h3 className="text-xl">{name}</h3>
        <p className="text-muted">{about}</p>
      </button>
      {error !== null && <p role="alert" className="text-danger">{error}</p>}
    </div>
  );
}

function Services({ services, prowlarr, qbittorrent }: { services: Account["services"]; prowlarr: ProwlarrButton; qbittorrent: ProwlarrButton }) {
  const prowlarrAccess = useProwlarr();
  const qbittorrentAccess = useQBittorrent();
  return (
    <section className="grid gap-4">
      <h2 className="text-2xl">Сервіси</h2>
      <div className="grid grid-cols-2 gap-4">
        {services.map((service) => (
          <a key={service.id} href={service.url} target="_blank" rel="noopener noreferrer"
            aria-label={`${service.name} · відкрити в новій вкладці`} className="glass grid gap-2 rounded-panel p-6">
            <h3 className="text-xl">{service.name}</h3>
            <p className="text-muted">{service.description}</p>
          </a>
        ))}
        <AccessCard name="Prowlarr" about={PROWLARR_ABOUT} button={prowlarr} access={prowlarrAccess} />
        <AccessCard name="qBittorrent" about={QBITTORRENT_ABOUT} button={qbittorrent} access={qbittorrentAccess} />
      </div>
    </section>
  );
}

// Форма читає налаштування з сервера щоразу: правка починається з чинних значень, а не з тих, що були при відкритті кабінету.
type Editing = { kind: "form"; data: SettingsData } | { kind: "failed" } | null;

function SettingsPanel({ settings: first }: { settings: Settings }) {
  const [settings, setSettings] = useState(first);
  const [editing, setEditing] = useState<Editing>(null);
  const every = (times: string[]) => `Щодня о ${times.join(" і ")}`;
  const open = async () => {
    try {
      setEditing({ kind: "form", data: await loadSettings() });
    } catch {
      setEditing({ kind: "failed" });
    }
  };
  return (
    <Panel title="Пошук і перегляд" action={<Button onClick={() => { void open(); }}>Редагувати</Button>}>
      <Facts rows={[
        ["Вимкнені трекери", settings.disabled_trackers.length === 0 ? "немає" : settings.disabled_trackers.join(", ")],
        ["Лист очікування", every(settings.wait_times)],
        ["Нові серії", every(settings.series_times)],
        ["Часовий пояс", settings.timezone],
        ["Ремукс", settings.remux ? "Автоматично після скачування" : "Вимкнено"],
        ["Dolby Vision", `Перетворення P7 → P8.1 ${settings.remux_dv ? "увімкнено" : "вимкнено"}`],
        ["Місце під скачування", `${String(settings.download_limit_gb)} ГБ`],
        ["Телевізор", `Dolby Vision ${settings.tv_dolby_vision ? "є" : "немає"} · до ${String(settings.tv_max_mbps)} Мбіт/с`],
        ["Мови пошуку", settings.languages.map(languageName).join(", ")],
        ["Найнижча якість", settings.min_quality],
        ["Екранки", settings.screeners ? "Шукати" : "Не шукати"],
      ]} />
      {editing !== null && (
        <Window title="Пошук і перегляд" onClose={() => { setEditing(null); }}>
          {editing.kind === "failed" ? (
            <p role="alert" className="text-danger">Не вдалося завантажити налаштування</p>
          ) : (
            <SettingsForm data={editing.data} onClose={() => { setEditing(null); }}
              onSaved={(saved) => { setSettings(saved.settings); setEditing(null); }} />
          )}
        </Window>
      )}
    </Panel>
  );
}

function DiskPanel({ disk }: { disk: Disk | null }) {
  return (
    <Panel title="Місце на диску">
      {disk === null ? (
        <p>Місце невідоме</p>
      ) : (
        <div className="grid gap-2">
          <strong className="font-medium">{`Зайнято ${gb(disk.used_bytes)} з ${gb(disk.limit_bytes)}`}</strong>
          <Progress label="Місце, зайняте slate" value={(disk.used_bytes / disk.limit_bytes) * 100} />
          <small className="text-muted">{`Можна скачати ще ${gb(disk.available_bytes)}`}</small>
        </div>
      )}
    </Panel>
  );
}

function TelegramPanel({ telegram }: { telegram: Telegram }) {
  if (!telegram.connected) {
    return (
      <Panel title="Telegram">
        <p>Не підключено. На сервері виконайте команду</p>
        <code className="rounded-card bg-surface px-3 py-2">{telegram.command}</code>
      </Panel>
    );
  }
  const bot = telegram.bot === null ? UNKNOWN : `${telegram.bot.name} · @${telegram.bot.username}`;
  return (
    <Panel title="Telegram">
      <strong className="font-medium">Підключено</strong>
      <Facts rows={[["Група", telegram.group ?? UNKNOWN], ["Бот", bot]]} />
    </Panel>
  );
}

// Кабінет: налаштування правляться формою. Збій сервісу не закриває кабінет: він названий угорі, а його частина «невідома».
export function AccountPage({ account }: { account: Account }) {
  return (
    <div className="grid gap-8">
      <small className="text-muted">{`slate ${account.version}`}</small>
      {account.problems.length > 0 && (
        <ul role="alert" className="grid gap-1 text-danger">
          {account.problems.map((problem) => <li key={problem.service}>{problem.text}</li>)}
        </ul>
      )}
      <Services services={account.services} prowlarr={account.prowlarr} qbittorrent={account.qbittorrent} />
      <section className="grid gap-4">
        <h2 className="text-2xl">Налаштування slate</h2>
        <div className="grid grid-cols-2 items-start gap-4">
          <SettingsPanel settings={account.settings} />
          <div className="grid gap-4">
            <DiskPanel disk={account.disk} />
            <TelegramPanel telegram={account.telegram} />
          </div>
        </div>
      </section>
    </div>
  );
}
