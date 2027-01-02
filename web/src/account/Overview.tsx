import type { ReactNode } from "react";
import { Link } from "react-router";

import { Icon, type IconName } from "../icons/Icon";
import { Progress } from "../ui/Progress";
import type { Section } from "./draft";
import { when } from "./schedule";
import { wholeGb } from "./space";
import type { Account, Disk, ServiceStatus } from "./types";

// Цілі гігабайти, як у «Лімітах завантажень»: одна цифра в обох місцях.
const gb = (bytes: number) => `${String(wholeGb(bytes))} ГБ`;

const UNKNOWN = "Невідомо";

// Два сервіси в порядку макета; решта (TorrServer, qBittorrent, Telegram) — у «Сервісах» налаштувань.
const TILES: [string, string, IconName][] = [
  ["jellyfin", "Jellyfin", "monitor-play"],
  ["prowlarr", "Prowlarr", "magnifying-glass-plus"],
];

type Open = (section: Section) => void;

const problemsOf = (account: Account, name: string) => account.problems.filter((one) => one.service.toLowerCase() === name.toLowerCase()).map((one) => one.text);

// Клавіша сервісу веде в «Сервіси»; причина лежить поруч із кнопкою, а не в ній: її блок фокусований і прокручується.
// Клавіша сервісу заввишки 96–128 px: причина збою лежить у власному блоці, що прокручується, тож висота ряду не росте.
function Tile({ name, icon, status, problems, open }: { name: string; icon: IconName; status: ServiceStatus | undefined; problems: string[]; open: Open }) {
  const trouble = status !== undefined && status.state !== "ok";
  const advice = trouble ? status.advice : null;
  const label = status === undefined ? UNKNOWN : status.label;
  return (
    <section aria-label={name} className="ov-tile">
      <div className="ov-tile-head">
        <Icon name={icon} size={28} className="shrink-0 text-accent-light" />
        <h3>{name}</h3>
        <Icon name="arrow-up-right" size={19} className="ov-jump" />
      </div>
      {/* Кнопка накриває всю клавішу (`::after`), тож заголовок лишається заголовком, а не вмістом кнопки. */}
      <button type="button" aria-label={`${name}: ${label}`} className="ov-tile-hit" onClick={() => { open("services"); }}>
        <strong className={trouble ? "text-danger" : ""}>{label}</strong>
      </button>
      {(status === undefined || problems.length > 0 || advice !== null) && (
        // Прокрутка клавіатурою: без фокуса текст причини, що не вмістився, був би недосяжний.
        <div className="ov-reason" tabIndex={0}>
          {status === undefined && <p>Сервер не повідомив стан сервісу.</p>}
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

function Space({ disk, problems, open }: { disk: Disk | null; problems: string[]; open: Open }) {
  if (disk === null) {
    return (
      <section aria-label="Місце" className="ov-space">
        <button type="button" className="ov-hit" onClick={() => { open("limits"); }}>
          <Head>Можна скачати ще</Head>
          <span className="ov-figure ov-unknown">{UNKNOWN}</span>
          <span className="ov-note">Не вдалося перевірити вільне місце.</span>
          {problems.map((text) => <span key={text} className="ov-note ov-problem">{text}</span>)}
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
        <span className="ov-figure"><span>{String(wholeGb(disk.available_bytes))}</span>{" "}<span className="ov-unit">ГБ</span></span>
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

function Check({ name, iso, open }: { name: string; iso: string | null; open: Open }) {
  const { time, date } = when(iso ?? "");
  return (
    <button type="button" className="ov-hit" onClick={() => { open("schedule"); }}>
      <Head>{name}</Head>
      {iso === null || iso === "" ? (
        <>
          <span className="ov-time ov-unknown">{UNKNOWN}</span>
          <small className="ov-date">Сервер не повідомив час наступної перевірки.</small>
        </>
      ) : (
        <>
          <time dateTime={iso} className="ov-time">{time}</time>
          {date !== null && <small className="ov-date">{date}</small>}
        </>
      )}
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
            problems={problemsOf(account, name)} open={open} />
        ))}
      </div>
      <Space disk={account.disk} problems={problemsOf(account, "qBittorrent")} open={open} />
      <section aria-label="Наступні перевірки" className="ov-checks">
        <Check name="Автопошук" iso={account.next_checks.waitlist} open={open} />
        <Check name="Оновлення серіалів" iso={account.next_checks.series} open={open} />
      </section>
      <small className="ov-version">{`slate ${account.version}`}</small>
    </div>
  );
}
