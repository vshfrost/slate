import type { ReactNode } from "react";

import { Icon } from "../../icons/Icon";
import { useProwlarr } from "../../prowlarr/ProwlarrAccess";
import { Facts } from "../Facts";
import type { Account, ProwlarrButton, Service, ServiceStatus } from "../types";

const UNKNOWN = "невідомо";

type Id = "jellyfin" | "prowlarr" | "telegram" | "torrserver" | "qbittorrent";
type Problem = Exclude<ServiceStatus["state"], "ok">;

// Порядок розділу не залежить від порядку у відповіді.
const ORDER: { id: Id; name: string; about: string; impact: string }[] = [
  { id: "jellyfin", name: "Jellyfin", about: "Дивитися фільми та серіали, вибирати озвучення й субтитри.", impact: "Каталог фільмів і серіалів і перегляд можуть бути недоступні." },
  { id: "prowlarr", name: "Prowlarr", about: "Додавати, змінювати, перевіряти й видаляти трекери та налаштування пошуку.", impact: "Пошук на трекерах та перевірки можуть не виконатися." },
  { id: "telegram", name: "Telegram", about: "Сповіщення в групі.", impact: "Сповіщення в групі не надходитимуть." },
  { id: "torrserver", name: "TorrServer", about: "Перевіряти активні стріми й підготовку відео до перегляду.", impact: "Перегляд без завантаження тимчасово недоступний." },
  { id: "qbittorrent", name: "qBittorrent", about: "Скачування: черга, пауза й обмеження швидкості.", impact: "Черга скачувань, пауза й обмеження швидкості недоступні." },
];

const HAPPENED: Record<Problem, (name: string) => string> = {
  down: (name) => `${name} не відповідає.`,
  not_configured: (name) => `${name} не налаштовано.`,
  login_required: (name) => `${name} не прийняв вхід.`,
};

// Порада, коли сервер її не дав.
const TODO: Record<Problem, (name: string) => string> = {
  down: (name) => `Перевірте, чи працює ${name} на сервері, і оновіть сторінку.`,
  not_configured: (name) => `Підключіть ${name} на сервері й оновіть сторінку.`,
  login_required: (name) => `Увійдіть у ${name} на сервері заново й оновіть сторінку.`,
};

// Проблема: що сталося, що не працює через це, що зробити.
function Trouble({ name, impact, state, advice, reported }: { name: string; impact: string; state: Problem; advice: string | null; reported: string | undefined }) {
  return (
    <Facts
      rows={[
        ["Що сталося", reported ?? HAPPENED[state](name)],
        ["Що не працює", impact],
        ["Що зробити", advice ?? TODO[state](name)],
      ]}
    />
  );
}

function Head({ name, about, status }: { name: string; about: string; status: ServiceStatus | undefined }) {
  return (
    <div className="flex items-center justify-between gap-4">
      <span className="st-text">
        <h3 className="st-title">{name}</h3>
        <p className="st-about">{about}</p>
      </span>
      {status !== undefined && <strong className="font-medium">{status.label}</strong>}
    </div>
  );
}

const OPEN = (
  <>
    Відкрити
    <Icon name="arrow-up-right" size={19} />
  </>
);

// «Відкрити ↗» лише там, де сервіс підключено й працює. Jellyfin — посилання, Prowlarr — кнопка: доступ дає натискання.
function OpenJellyfin({ service }: { service: Service | undefined }) {
  if (service === undefined) return null;
  return (
    <a href={service.url} target="_blank" rel="noopener noreferrer" aria-label="Відкрити Jellyfin" className="st-jump">
      {OPEN}
    </a>
  );
}

function OpenProwlarr({ button }: { button: ProwlarrButton }) {
  const { open, error } = useProwlarr();
  if (!button.available) {
    return (
      <>
        <p className="text-muted">Відкрити з борди не вийде. На сервері виконайте команду</p>
        <code className="st-code">{button.command}</code>
      </>
    );
  }
  return (
    <>
      <button type="button" onClick={open} aria-label="Відкрити Prowlarr" className="st-jump">
        {OPEN}
      </button>
      {error !== null && <p role="alert" className="text-danger">{error}</p>}
    </>
  );
}

// Підключений Telegram — група й бот; ні — команда, якщо сервер не дав свою пораду.
function Telegram({ account, advised }: { account: Account; advised: boolean }) {
  const { telegram } = account;
  const bot = telegram.bot === null ? UNKNOWN : `${telegram.bot.name} · @${telegram.bot.username}`;
  if (telegram.connected) return <Facts rows={[["Група", telegram.group ?? UNKNOWN], ["Бот", bot]]} />;
  if (advised) return null;
  return (
    <>
      <p>Не підключено. На сервері виконайте команду</p>
      <code className="st-code">{telegram.command}</code>
    </>
  );
}

// Сервіси: п'ять рядків зі станом і порадою, «Відкрити ↗» лише в Jellyfin і Prowlarr, версія slate.
export function Services({ account }: { account: Account }) {
  return (
    <div>
      {ORDER.map(({ id, name, about, impact }) => {
        const status = account.statuses.find((one) => one.id === id);
        const reported = account.problems.find((one) => one.service.toLowerCase() === name.toLowerCase())?.text;
        const state = status?.state;
        const trouble = status !== undefined && state !== undefined && state !== "ok" ? { state, advice: status.advice } : null;
        const connected = status?.state === "ok";
        let extra: ReactNode = null;
        if (id === "jellyfin" && connected) extra = <OpenJellyfin service={account.services.find((one) => one.id === "jellyfin")} />;
        if (id === "prowlarr" && connected) extra = <OpenProwlarr button={account.prowlarr} />;
        return (
          <section key={id} aria-label={name} className="st-line grid gap-3">
            <Head name={name} about={account.services.find((one) => one.id === id)?.description ?? about} status={status} />
            {trouble !== null && <Trouble name={name} impact={impact} state={trouble.state} advice={trouble.advice} reported={reported} />}
            {id === "telegram" && <Telegram account={account} advised={trouble?.advice != null} />}
            {extra}
          </section>
        );
      })}
      <div className="st-line">
        <Facts rows={[["Версія slate", account.version]]} />
      </div>
    </div>
  );
}
