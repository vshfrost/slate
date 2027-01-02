import { useId } from "react";
import { Link } from "react-router";

import { Icon } from "../icons/Icon";
import { Button } from "../ui/Button";
import { gigabytes, mbps } from "./format";
import type { Action, Row } from "./types";
import { audioOf, completeness, heading, languagesOf, nameOf, safeUrl, subtitlesOf, videoOf } from "./words";

// `sending` — запит іде; `adding` — сервер прийняв; `tv` — на телевізорі вже є версія, нова її замінить; `question` — дія проти поради;
// `replace` — стрім видалить скачану версію (питає сервер); `dropped` — замір застарів, швидкості вже бракує. `tv`, `question`
// і `replace` чекають «Замінити» чи «Додати все одно».
export type Local =
  | { kind: "sending" }
  | { kind: "adding" }
  | { kind: "already"; text: string }
  | { kind: "error"; text: string }
  | { kind: "tv"; text: string }
  | { kind: "question"; text: string }
  | { kind: "replace"; text: string; confirmed: boolean }
  | { kind: "dropped"; text: string };

export const PAUSES_ASK = "Можливі паузи. Усе одно додати?";
export const DOWNLOADS_DOWN = "Завантаження недоступне: qBittorrent не відповідає.";

// Мітка сервера починається з емодзі («✅ вже на стрімі»): на екрані лишається лише текст, а позначку дає значок.
const plain = (label: string) => label.replace(/^[^\p{L}\p{N}]+/u, "");

// Частка шкали: доступна й потрібна швидкість мірою більшої з них із запасом.
const share = (value: number, scale: number) => `${String((value * 100) / scale)}%`;

const LimitsLink = () => (
  <Link to="/settings/limits" className="rel-link">Ліміти завантажень<Icon name="arrow-up-right" size={16} /></Link>
);

type Props = {
  row: Row;
  main: boolean;
  season: number | null; // сезон серіалу: кнопка називає його
  action: Action; // що робить кнопка: рекомендація чи дія самого рядка
  note: string; // під заголовком: причина поради чи як дивитися
  better: string | null; // «Є 4K, але бракує 12 ГБ»
  tv: boolean; // на телевізорі вже є версія: нова її замінить
  block: string | null; // чому скачування неможливе; null — можливе
  local: Local | undefined;
  specs: boolean;
  onSpecs: (n: number) => void;
  onAct: (row: Row, action: Action) => void;
  onConfirm: (row: Row, action: Action, local: Local) => void;
  onCancel: (row: Row) => void;
};

// Версія: заголовок, повнота сезону, мови, причина, дія й «Технічні характеристики». Головна — картка «Рекомендуємо»,
// решта — рядки «Інших версій».
export function Version({ row, main, season, action, note, better, tv, block, local, specs, onSpecs, onAct, onConfirm, onCancel }: Props) {
  const specsId = useId();
  const Title = main ? "h2" : "h3";
  const name = nameOf(row);
  const added = local?.kind === "already" ? local.text : row.added;
  const next = local?.kind === "dropped" ? "download" : action;
  const blocked = next === "download" ? block : null;
  const asking = local?.kind === "tv" || local?.kind === "question" || local?.kind === "replace";
  const pageUrl = safeUrl(row.page_url);
  const completion = completeness(row);
  const of = season === null ? "" : ` сезон ${String(season)}`;
  const label = next === "stream" ? (season === null ? "Додати до колекції" : `Додати${of} до колекції`) : `Завантажити${of} · ${gigabytes(row.size)}`;

  const body = (
    <>
      <div className="rel-top">
        <div className="rel-title">
          <Title>{heading(row)}</Title>
          {completion !== null && <p className="rel-eps">{completion}</p>}
          {(row.language_state === "likely" && languagesOf(row) !== "") && <p className="rel-dim">за назвою</p>}
          {row.language_state === "unknown" && (
            <p className="rel-warn">
              <Icon name="warning" size={18} /><span>Мови невідомі</span>
              {pageUrl !== null && <a href={pageUrl} target="_blank" rel="noopener noreferrer" className="rel-link">Опис роздачі<Icon name="arrow-up-right" size={16} /></a>}
            </p>
          )}
          <p>{note}</p>
          {main && row.badge !== null && <p className="rel-rec"><Icon name="sparkle" size={18} />{row.badge}</p>}
          {row.warning !== null && <p className="rel-warn"><Icon name="warning" size={18} />{row.warning}</p>}
          {row.title !== null && <p className="rel-bad">{`Сумнівний збіг: ${row.title}`}</p>}
          {better !== null && <p className="rel-dim">{better}</p>}
        </div>
        <div className="rel-slot">
          {added !== null ? (
            <>
              <span className="rel-owned"><Icon name="check" size={18} />У колекції</span>
              {plain(added) !== "" && <span className="text-muted">{plain(added)}</span>}
            </>
          ) : local?.kind === "sending" ? (
            <span className="text-muted">Додаю…</span>
          ) : local?.kind === "adding" ? (
            <span className="text-muted">Додається…</span>
          ) : asking ? null : (
            <>
              <Button variant={main ? "primary" : "secondary"} disabled={blocked !== null}
                onClick={() => { onAct(row, next); }}>{label}</Button>
              {tv && <span className="text-muted">Замінить поточну версію</span>}
              {blocked !== null && <span className="rel-bad">{blocked}</span>}
              {blocked !== null && <LimitsLink />}
            </>
          )}
        </div>
      </div>
      {local?.kind === "dropped" && added === null && <p role="alert" className="rel-ask">{local.text}</p>}
      {asking && added === null && (
        <div className="rel-ask">
          <p role="alert">{local.text}</p>
          <div className="flex flex-wrap items-center gap-4">
            <Button variant="primary" onClick={() => { onConfirm(row, next, local); }}>{local.kind === "question" ? "Додати все одно" : "Замінити"}</Button>
            <Button onClick={() => { onCancel(row); }}>Скасувати</Button>
          </div>
        </div>
      )}
      {local?.kind === "error" && added === null && <p role="alert" className="rel-ask text-danger">{local.text}</p>}
      <button type="button" className="rel-fold" aria-expanded={specs} aria-controls={specsId} onClick={() => { onSpecs(row.n); }}>
        <Icon name="caret-right" size={16} className="rel-caret" />Технічні характеристики
      </button>
      <div id={specsId} hidden={!specs} className="rel-specs">
        <Specs row={row} />
      </div>
    </>
  );
  return main ? <section aria-label="Рекомендуємо" className="rel-main"><div className="rel-badge"><Icon name="sparkle" size={20} />Рекомендуємо</div>{body}</section> : <li aria-label={name} className="rel-other">{body}</li>;
}

// Характеристики прочитаного файлу й шкала швидкості. Невідоме показуємо як невідоме: нуля замість нього нема.
function Specs({ row }: { row: Row }) {
  const { facts, have_mbps: have, need_mbps: need } = row;
  const known = have !== null && need !== null;
  const scale = Math.max(have ?? 0, need ?? 0) * 1.12;
  const rows: [string, string][] = [
    ["Якість", row.quality],
    ["Джерело й розмір", row.source === "" ? gigabytes(row.size) : `${row.source} · ${gigabytes(row.size)}`],
    ...(facts === null ? [] : ([["Відео", videoOf(facts)], ["Звук", audioOf(facts)], ["Субтитри", subtitlesOf(facts)]] as [string, string][])),
    ...(row.tracker === "" ? [] : ([["Трекер", row.tracker]] as [string, string][])),
  ];
  return (
    <>
      <dl>
        {rows.map(([term, value]) => <div key={term}><dt>{term}</dt><dd>{value}</dd></div>)}
      </dl>
      {facts === null && <p className="rel-dim">Файл не перевірено</p>}
      <div className="rel-speed">
        {have === null ? <div>Швидкість невідома</div> : <div>{"Доступно "}<b>{mbps(have)}</b></div>}
        {need !== null && <div>{"Потрібно "}<b>{mbps(need)}</b></div>}
        {row.speed_source === "estimated" && <div className="rel-dim">Оцінка за сідерами</div>}
        {known && (
          <div role="img" aria-label="Шкала швидкості" className="rel-rail">
            <i className={have >= need ? "" : "short"} style={{ width: share(have, scale) }} />
            <u style={{ left: share(need, scale) }} />
          </div>
        )}
      </div>
    </>
  );
}
