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

function Rows({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-[minmax(9rem,max-content)_minmax(0,1fr)] gap-x-6 gap-y-3">
      {rows.map(([label, value]) => (
        <div key={label} className="contents">
          <dt className="text-muted">{label}</dt>
          <dd className="break-words">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

// Дані файлу активної роздачі: головне одразу, решта під «Докладніше».
export function FileTab({ release }: { release: Release }) {
  const video = release.video;
  const main: [string, ReactNode][] = [
    ["Якість", release.quality ?? fmt.UNKNOWN],
    ["Джерело й розмір", `${release.tracker ?? fmt.UNKNOWN} · ${release.size === null ? fmt.UNKNOWN : fmt.size(release.size)}`],
    ["Відео", fmt.videoMain(video)],
    ["Динамічний діапазон", video?.hdr ?? fmt.UNKNOWN],
    ["Аудіодоріжки", fmt.languages(release.audio)],
    ["Субтитри", fmt.languages(release.subtitles)],
    ["Тривалість", orUnknown(release.duration, fmt.clock)],
  ];
  const details: [string, ReactNode][] = [
    ["Відеокодек", video?.codec ?? fmt.UNKNOWN],
    ["Роздільність", fmt.resolution(video)],
    ["Частота кадрів", fmt.frameRate(video)],
    ["Бітрейт відео", orUnknown(video?.bitrate ?? null, fmt.megabits)],
    ["Аудіо", <List key="a" items={release.audio} line={fmt.audio} />],
    ["Формат субтитрів", <List key="s" items={release.subtitles} line={fmt.subtitle} />],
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
    <div className="grid gap-4">
      <Rows rows={main} />
      <details className="title-more">
        <summary className="cursor-pointer text-muted">Докладніше</summary>
        <div className="pt-4">
          <Rows rows={details} />
        </div>
      </details>
    </div>
  );
}
