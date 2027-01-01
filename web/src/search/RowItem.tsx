import { useId } from "react";

import { Icon } from "../icons/Icon";
import { Button } from "../ui/Button";
import { amount, gigabytes, mbps } from "./format";
import type { Row } from "./types";

// `tv` — на телевізорі вже є активна версія, нова її замінить; `question` — дія проти поради рядка;
// `replace` — стрім видалить скачану версію (питає сервер). Усі три чекають «Замінити» чи «Додати все одно».
export type Local =
  | { kind: "adding" }
  | { kind: "already"; text: string }
  | { kind: "error"; text: string }
  | { kind: "tv"; text: string }
  | { kind: "question"; text: string }
  | { kind: "replace"; text: string; confirmed: boolean };

const ACTION = { stream: "Стрімити", download: "Скачати" } as const;

// Мітка сервера починається з емодзі («✅ вже на стрімі»): на екрані лишається лише текст, а позначку дає значок.
const plain = (label: string) => label.replace(/^[^\p{L}\p{N}]+/u, "");

// Частка шкали: доступна й потрібна швидкість мірою більшої з них із запасом.
const share = (value: number, scale: number) => `${String((value * 100) / scale)}%`;

// Один рядок роздачі: якість, джерело з розміром, порада чи попередження й дія праворуч.
// Швидкість і пояснення ховаються в розгортання; «Вже додано», брак місця, питання й сумнівний збіг видно одразу.
type Props = {
  row: Row;
  local: Local | undefined;
  spaceLeft: number | null;
  open: boolean;
  onToggle: (n: number) => void;
  onAct: (row: Row) => void;
  onConfirm: (row: Row, local: Local) => void;
  onCancel: (row: Row) => void;
};

export function RowItem({ row, local, spaceLeft, open, onToggle, onAct, onConfirm, onCancel }: Props) {
  const detailsId = useId();
  const name = row.source === "" ? row.quality : `${row.quality} · ${row.source}`;
  const info = row.source === "" ? gigabytes(row.size) : `${row.source} · ${gigabytes(row.size)}`;
  const added = local?.kind === "already" ? local.text : row.added;
  // Скачування не вміщається в залишок: кнопку вимкнено, видно, скільки бракує.
  const short = row.action === "download" && spaceLeft !== null && row.size > 0 && row.size > spaceLeft ? row.size - spaceLeft : null;
  const asking = local?.kind === "tv" || local?.kind === "question" || local?.kind === "replace";
  const known = row.have_mbps !== null && row.need_mbps !== null;
  const scale = known ? Math.max(row.have_mbps ?? 0, row.need_mbps ?? 0) * 1.12 : 1;
  const enough = known && (row.have_mbps ?? 0) >= (row.need_mbps ?? 0);
  return (
    <li aria-label={name} className="rel-row">
      <button type="button" className="rel-summary" aria-expanded={open} aria-controls={detailsId} onClick={() => { onToggle(row.n); }}>
        <Icon name="caret-right" size={16} className="rel-caret" />
        <strong>{row.quality}</strong>
        <small>{info}</small>
        {row.badge !== null && <span className="rel-rec"><Icon name="sparkle" size={18} />{row.badge}</span>}
        {row.best_download && <span className="rel-rec"><Icon name="sparkle" size={18} />Найкраще для скачування</span>}
        {row.warning !== null && <span className="rel-warn"><Icon name="warning" size={18} />{row.warning}</span>}
        {row.title !== null && <span className="rel-bad">{`Сумнівний збіг: ${row.title}`}</span>}
        {short !== null && spaceLeft !== null && <span className="rel-bad">{`Бракує ${amount(short)}. Потрібно ${amount(row.size)}, доступно ${amount(spaceLeft)}`}</span>}
      </button>
      <div className="rel-slot">
        {added !== null ? (
          <>
            <span className="rel-owned"><Icon name="check" size={18} />Вже додано</span>
            {plain(added) !== "" && <span className="text-muted">{plain(added)}</span>}
          </>
        ) : local?.kind === "adding" ? (
          <span className="text-muted">Додається…</span>
        ) : asking ? null : (
          <Button variant="primary" disabled={short !== null} onClick={() => { onAct(row); }}>{ACTION[row.action]}</Button>
        )}
      </div>
      {asking && added === null && (
        <div className="rel-ask">
          <p role="alert">{local.text}</p>
          <div className="flex flex-wrap items-center gap-4">
            <Button variant="primary" onClick={() => { onConfirm(row, local); }}>{local.kind === "question" ? "Додати все одно" : "Замінити"}</Button>
            <Button onClick={() => { onCancel(row); }}>Скасувати</Button>
          </div>
        </div>
      )}
      {local?.kind === "error" && added === null && <p role="alert" className="rel-ask text-danger">{local.text}</p>}
      <div id={detailsId} hidden={!open} className="rel-speed">
        <div>{"Доступно "}<b>{mbps(row.have_mbps)}</b></div>
        <div>{"Потрібно "}<b>{mbps(row.need_mbps)}</b></div>
        {known && (
          <div className="rel-rail" aria-hidden="true">
            <i className={enough ? "" : "short"} style={{ width: share(row.have_mbps ?? 0, scale) }} />
            <u style={{ left: share(row.need_mbps ?? 0, scale) }} />
          </div>
        )}
        <p>{row.reason}</p>
      </div>
    </li>
  );
}
