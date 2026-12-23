import type { ReactNode } from "react";

import { Progress } from "../ui/Progress";
import type { Account, Disk, Settings, Telegram } from "./types";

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

const Panel = ({ title, children }: { title: string; children: ReactNode }) => (
  <section className="glass grid gap-4 rounded-panel p-6">
    <h3 className="text-xl">{title}</h3>
    {children}
  </section>
);

function Services({ services }: { services: Account["services"] }) {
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
      </div>
    </section>
  );
}

function SettingsPanel({ settings }: { settings: Settings }) {
  const every = (times: string[]) => `Щодня о ${times.join(" і ")}`;
  return (
    <Panel title="Пошук і перегляд">
      <Facts rows={[
        ["Вимкнені трекери", settings.disabled_trackers.length === 0 ? "немає" : settings.disabled_trackers.join(", ")],
        ["Лист очікування", every(settings.wait_times)],
        ["Нові серії", every(settings.series_times)],
        ["Часовий пояс", settings.timezone],
        ["Ремукс", settings.remux ? "Автоматично після скачування" : "Вимкнено"],
        ["Dolby Vision", `Перетворення P7 → P8.1 ${settings.remux_dv ? "увімкнено" : "вимкнено"}`],
      ]} />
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

// Кабінет: лише перегляд. Збій сервісу не закриває кабінет: він названий угорі, а його частина «невідома».
export function AccountPage({ account }: { account: Account }) {
  return (
    <div className="grid gap-8">
      <small className="text-muted">{`slate ${account.version}`}</small>
      {account.problems.length > 0 && (
        <ul role="alert" className="grid gap-1 text-danger">
          {account.problems.map((problem) => <li key={problem.service}>{problem.text}</li>)}
        </ul>
      )}
      <Services services={account.services} />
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
