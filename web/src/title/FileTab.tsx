import type { ReactNode } from "react";

import * as fmt from "./format";
import type { Release } from "./types";

const orUnknown = <T,>(value: T | null, show: (value: T) => ReactNode): ReactNode => (value === null ? fmt.UNKNOWN : show(value));

// Перелік доріжок: невідомо — файл не перевіряли, «немає» — перевірили й доріжок нема.
function List<T>({ items, line }: { items: T[] | null; line: (item: T) => string }) {
  if (items === null) return fmt.UNKNOWN;
  if (items.length === 0) return "немає";
  return (
    <ul className="grid gap-1">
      {items.map((item, index) => (
        <li key={index}>{line(item)}</li>
      ))}
    </ul>
  );
}

// Дані файлу вибраної роздачі.
export function FileTab({ release }: { release: Release }) {
  const rows: [string, ReactNode][] = [
    ["Відео", orUnknown(release.video, fmt.video)],
    ["HDR", release.video?.hdr ?? fmt.UNKNOWN],
    ["Бітрейт відео", orUnknown(release.video?.bitrate ?? null, fmt.megabits)],
    ["Аудіо", <List key="a" items={release.audio} line={fmt.audio} />],
    ["Субтитри", <List key="s" items={release.subtitles} line={fmt.subtitle} />],
    ["Тривалість", orUnknown(release.duration, fmt.clock)],
    ["Розмір", orUnknown(release.size, fmt.size)],
    ["Назва роздачі", release.release_name ?? fmt.UNKNOWN],
    ["Трекер", release.tracker ?? fmt.UNKNOWN],
    ["Хеш", <span key="h" className="break-all">{release.hash}</span>],
    ["Роздають", orUnknown(release.seeders, String)],
    ["Качають", orUnknown(release.leechers, String)],
    ["Порада", release.advice ?? fmt.UNKNOWN],
    ["Перевірка", release.check ?? fmt.UNKNOWN],
    ["Пікова швидкість", fmt.speed(release.peak_mbps)],
    ["Середня швидкість", fmt.speed(release.average_mbps)],
    ["Скачування тривало", orUnknown(release.download_seconds, fmt.clock)],
    ["Скачування завершено", orUnknown(release.download_complete, (done) => (done ? "так" : "ні (торент прибрано до завершення)"))],
    ["Ремукс", fmt.remux(release.remux)],
  ];
  return (
    <dl className="grid grid-cols-[minmax(9rem,max-content)_1fr] gap-x-6 gap-y-3">
      {rows.map(([label, value]) => (
        <div key={label} className="contents">
          <dt className="text-muted">{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}
