import type { ReactNode } from "react";

import { Icon, type IconName } from "../icons/Icon";
import { Progress } from "../ui/Progress";
import { Facts } from "./Facts";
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

function Tile({ name, icon, status, problems }: { name: string; icon: IconName; status: ServiceStatus | undefined; problems: string[] }) {
  const trouble = status !== undefined && status.state !== "ok";
  return (
    <section aria-label={name} className="glass grid min-h-24 content-start gap-1 rounded-panel p-4">
      <div className="flex items-center gap-3">
        <Icon name={icon} size={32} className="shrink-0 text-accent-light" />
        <h3 className="text-xl">{name}</h3>
      </div>
      {status !== undefined && <strong className={`font-medium ${trouble ? "text-danger" : ""}`}>{status.label}</strong>}
      {problems.map((text) => <p key={text} className="text-danger">{text}</p>)}
      {trouble && status.advice !== null && <p className="text-muted">{status.advice}</p>}
    </section>
  );
}

function Space({ disk }: { disk: Disk | null }) {
  return (
    <section aria-label="Місце" className="glass grid content-start gap-3 rounded-panel p-6">
      <h3 className="text-xl">Місце на диску</h3>
      {disk === null ? (
        <p>Місце невідоме</p>
      ) : (
        <>
          <strong className="font-medium">{`Зайнято ${gb(disk.used_bytes)} з ${gb(disk.limit_bytes)}`}</strong>
          <Progress label="Місце, зайняте slate" value={(disk.used_bytes / disk.limit_bytes) * 100} />
          <small className="text-muted">{`Ліміт ${gb(disk.limit_bytes)}`}</small>
          <small className="text-muted">{`Можна скачати ще ${gb(disk.available_bytes)}`}</small>
          <small className="text-muted">{disk.free_bytes === null ? "Вільне місце невідоме" : `Вільно на диску ${gb(disk.free_bytes)}`}</small>
        </>
      )}
    </section>
  );
}

// Настінний час із відповіді («2026-03-29T09:00:00+03:00» → «29.03 о 09:00»): пояс уже врахував сервер.
function when(iso: string): string {
  const match = /^\d{4}-(\d\d)-(\d\d)T(\d\d:\d\d)/.exec(iso);
  return match === null ? iso : `${match[2] ?? ""}.${match[1] ?? ""} о ${match[3] ?? ""}`;
}

function Checks({ checks }: { checks: Account["next_checks"] }) {
  return (
    <section aria-label="Наступні перевірки" className="glass grid content-start gap-3 rounded-panel p-6">
      <h3 className="text-xl">Наступні перевірки</h3>
      <Facts rows={[["Лист очікування", when(checks.waitlist)], ["Нові серії", when(checks.series)]]} />
    </section>
  );
}

// Огляд кабінету: сервіси, місце, наступні перевірки. Збій сервісу видно в його плитці, решта працює.
export function Overview({ account }: { account: Account }): ReactNode {
  return (
    <div className="grid gap-6">
      <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        {TILES.map(([id, name, icon]) => (
          <Tile key={id} name={name} icon={icon} status={account.statuses.find((one) => one.id === id)}
            problems={account.problems.filter((one) => one.service.toLowerCase() === name.toLowerCase()).map((one) => one.text)} />
        ))}
      </div>
      <div className="grid items-start gap-4 lg:grid-cols-2">
        <Space disk={account.disk} />
        <Checks checks={account.next_checks} />
      </div>
      <small className="text-muted">{`slate ${account.version}`}</small>
    </div>
  );
}
