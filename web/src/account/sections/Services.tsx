import type { ReactNode } from "react";

import { useProwlarr } from "../../prowlarr/ProwlarrAccess";
import { useQBittorrent } from "../../qbittorrent/QBittorrentAccess";
import { Facts } from "../Facts";
import type { Account, ProwlarrButton, ServiceStatus } from "../types";

const PROWLARR_ABOUT = "Додавати, змінювати, перевіряти й видаляти трекери та налаштування пошуку.";
const QBITTORRENT_ABOUT = "Дивитися чергу скачувань, ставити на паузу й продовжувати, обмежувати швидкість.";
const UNKNOWN = "невідомо";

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
      <button type="button" onClick={open} aria-label={`${name} · відкрити в новій вкладці`} className="glass grid gap-2 rounded-panel p-6 text-left">
        <h3 className="text-xl">{name}</h3>
        <p className="text-muted">{about}</p>
      </button>
      {error !== null && <p role="alert" className="text-danger">{error}</p>}
    </div>
  );
}

function Telegram({ account, status }: { account: Account; status: ServiceStatus | undefined }) {
  const { telegram } = account;
  const problem = account.problems.find((one) => one.service.toLowerCase() === "telegram");
  const bot = telegram.bot === null ? UNKNOWN : `${telegram.bot.name} · @${telegram.bot.username}`;
  let body: ReactNode;
  if (telegram.connected) {
    body = (
      <>
        {problem !== undefined && <p className="text-danger">{problem.text}</p>}
        {status?.advice != null && <p className="text-muted">{status.advice}</p>}
        <Facts rows={[["Група", telegram.group ?? UNKNOWN], ["Бот", bot]]} />
      </>
    );
  } else {
    body = (
      <>
        <p>Не підключено. На сервері виконайте команду</p>
        <code className="rounded-card bg-surface px-3 py-2">{telegram.command}</code>
      </>
    );
  }
  return (
    <section aria-label="Telegram" className="glass grid gap-3 rounded-panel p-6">
      <div className="flex items-center justify-between gap-4">
        <h3 className="text-xl">Telegram</h3>
        {status !== undefined && <strong className="font-medium">{status.label}</strong>}
      </div>
      {body}
    </section>
  );
}

// Сервіси: посилання на Jellyfin і TorrServer, доступ до Prowlarr і qBittorrent, версія slate, стан Telegram.
export function Services({ account }: { account: Account }) {
  const prowlarr = useProwlarr();
  const qbittorrent = useQBittorrent();
  return (
    <div className="grid gap-6">
      <Facts rows={[["Версія slate", account.version]]} />
      <div className="grid gap-4 md:grid-cols-2">
        {account.services.map((service) => (
          <a key={service.id} href={service.url} target="_blank" rel="noopener noreferrer" aria-label={`${service.name} · відкрити в новій вкладці`}
            className="glass grid gap-2 rounded-panel p-6">
            <h3 className="text-xl">{service.name}</h3>
            <p className="text-muted">{service.description}</p>
          </a>
        ))}
        <AccessCard name="Prowlarr" about={PROWLARR_ABOUT} button={account.prowlarr} access={prowlarr} />
        <AccessCard name="qBittorrent" about={QBITTORRENT_ABOUT} button={account.qbittorrent} access={qbittorrent} />
      </div>
      <Telegram account={account} status={account.statuses.find((one) => one.id === "telegram")} />
    </div>
  );
}
