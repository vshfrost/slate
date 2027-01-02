import type { ReactNode } from "react";
import { Link } from "react-router";

import { Icon, type IconName } from "../icons/Icon";
import { Progress } from "../ui/Progress";
import type { Section } from "./draft";
import type { Account, Disk, ServiceStatus } from "./types";

const comma = (value: number) => String(Math.round(value * 10) / 10).replace(".", ",");
const gb = (bytes: number) => `${comma(bytes / 1024 ** 3)} ГБ`;

// Чотири сервіси в порядку макета; Telegram — у «Сервісах» налаштувань.
const TILES: [string, string, IconName][] = [
  ["jellyfin", "Jellyfin", "monitor-play"],
  ["torrserver", "TorrServer", "screencast"],
  ["prowlarr", "Prowlarr", "magnifying-glass-plus"],
  ["qbittorrent", "qBittorrent", "download-simple"],
];

type Open = (section: Section) => void;

// Клавіша сервісу заввишки 96–128 px: причина збою лежить у власному блоці, що прокручується, тож висота ряду не росте.
function Tile({ name, icon, status, problems }: { name: string; icon: IconName; status: ServiceStatus | undefined; problems: string[] }) {
  const trouble = status !== undefined && status.state !== "ok";
  const advice = trouble ? status.advice : null;
  return (
    <section aria-label={name} className="ov-tile">
      <div className="ov-tile-head">
        <Icon name={icon} size={28} className="shrink-0 text-accent-light" />
        <h3>{name}</h3>
      </div>
      {status !== undefined && <strong className={trouble ? "text-danger" : ""}>{status.label}</strong>}
      {(problems.length > 0 || advice !== null) && (
        // Прокрутка клавіатурою: без фокуса текст причини, що не вмістився, був би недосяжний.
        <div className="ov-reason" tabIndex={0}>
          {problems.map((text) => <p key={text} className="text-danger">{text}</p>)}
          {advice !== null && <p>{advice}</p>}
        </div>
      )}
    </section>
  );
}

function Head({ children }: { children: ReactNode }) {
  return (
    <span className="ov-head">
      {children}
      <Icon name="arrow-up-right" size={19} className="ov-jump" />
    </span>
  );
}

function Space({ disk, open }: { disk: Disk | null; open: Open }) {
  if (disk === null) {
    return (
      <section aria-label="Місце" className="ov-space">
        <button type="button" className="ov-hit" onClick={() => { open("limits"); }}>
          <Head>Місце на диску</Head>
          <span className="ov-note">Місце невідоме</span>
        </button>
      </section>
    );
  }
  const left = Math.max(0, disk.limit_bytes - disk.used_bytes);
  const tight = disk.free_bytes !== null && disk.free_bytes < left;
  return (
    <section aria-label="Місце" className="ov-space">
      <button type="button" className="ov-hit" onClick={() => { open("limits"); }}>
        <Head>Можна скачати ще</Head>
        <span className="ov-figure"><span>{comma(disk.available_bytes / 1024 ** 3)}</span>{" "}<span className="ov-unit">ГБ</span></span>
      </button>
      <Progress label="Місце, зайняте slate" value={(disk.used_bytes / disk.limit_bytes) * 100} className="ov-bar" />
      <div className="ov-meta">
        <span>{`Використано ${gb(disk.used_bytes)}`}</span>
        <span>{`Ліміт ${gb(disk.limit_bytes)}`}</span>
      </div>
      {disk.free_bytes === null && <p className="ov-note">Вільне місце невідоме</p>}
      {disk.free_bytes !== null && !tight && <p className="ov-note">{`Вільно на диску ${gb(disk.free_bytes)}`}</p>}
      {disk.free_bytes !== null && tight && <p className="ov-note ov-warn">{`Вільно на диску ${gb(disk.free_bytes)} — менше за залишок ліміту ${gb(left)}`}</p>}
    </section>
  );
}

// Настінний час із відповіді («2026-03-29T09:00:00+03:00» → «09:00» і «29.03»): пояс уже врахував сервер.
function when(iso: string): { time: string; date: string | null } {
  const match = /^\d{4}-(\d\d)-(\d\d)T(\d\d:\d\d)/.exec(iso);
  return match === null ? { time: iso, date: null } : { time: match[3] ?? "", date: `${match[2] ?? ""}.${match[1] ?? ""}` };
}

function Check({ name, iso, open }: { name: string; iso: string; open: Open }) {
  const { time, date } = when(iso);
  return (
    <button type="button" className="ov-hit" onClick={() => { open("schedule"); }}>
      <Head>{name}</Head>
      <time dateTime={iso} className="ov-time">{time}</time>
      {date !== null && <small className="ov-date">{date}</small>}
    </button>
  );
}

// «Стан системи»: сервіси, місце, наступні перевірки. Збій сервісу видно в його клавіші, решта працює.
// Місце й час відкривають свій розділ налаштувань; «Налаштування» — розділи з початку.
export function Overview({ account, open }: { account: Account; open: Open }): ReactNode {
  return (
    <div className="ov">
      <header className="flex items-center justify-between gap-4">
        <h2 className="font-heading text-2xl">Стан системи</h2>
        <Link to="/settings/languages" replace className="btn">Налаштування</Link>
      </header>
      <div role="group" aria-label="Сервіси" className="ov-tiles">
        {TILES.map(([id, name, icon]) => (
          <Tile key={id} name={name} icon={icon} status={account.statuses.find((one) => one.id === id)}
            problems={account.problems.filter((one) => one.service.toLowerCase() === name.toLowerCase()).map((one) => one.text)} />
        ))}
      </div>
      <Space disk={account.disk} open={open} />
      <section aria-label="Наступні перевірки" className="ov-checks">
        <Check name="Лист очікування" iso={account.next_checks.waitlist} open={open} />
        <Check name="Нові серії" iso={account.next_checks.series} open={open} />
      </section>
      <small className="ov-version">{`slate ${account.version}`}</small>
    </div>
  );
}
