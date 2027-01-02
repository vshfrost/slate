import { useId } from "react";
import { Link } from "react-router";

import { Icon } from "../../icons/Icon";
import { Progress } from "../../ui/Progress";
import { Line } from "../Rows";
import { wholeGb } from "../space";
import type { Account, Disk } from "../types";
import type { SectionProps } from "./props";

const gb = (bytes: number) => `${String(wholeGb(bytes))} ГБ`;

// Скільки ще можна скачати: число дає сервер за тим самим правилом, що й дозвіл на скачування. Невідомо — так і пишемо, а не 0.
function Space({ disk }: { disk: Disk | null }) {
  if (disk === null) {
    return (
      <section aria-label="Місце для завантажень" className="st-line">
        <p role="alert" className="text-danger">Не вдалося перевірити вільне місце.</p>
        <Link to="/settings/services" replace className="st-jump">
          Сервіси
          <Icon name="arrow-up-right" size={19} />
        </Link>
      </section>
    );
  }
  const left = Math.max(0, disk.limit_bytes - disk.used_bytes);
  const tight = disk.free_bytes !== null && disk.free_bytes < left;
  return (
    <section aria-label="Місце для завантажень" className="st-line">
      <p className="st-left">Можна завантажити ще <strong>{gb(disk.available_bytes)}</strong></p>
      <Progress label="Зайнято з ліміту" value={(disk.used_bytes / disk.limit_bytes) * 100} className="ov-bar" />
      <div className="ov-meta">
        <span>{`Ліміт ${gb(disk.limit_bytes)}`}</span>
        <span>{`Зайнято ${gb(disk.used_bytes)}`}</span>
      </div>
      {disk.free_bytes === null && <p className="ov-note">Вільне місце невідоме</p>}
      {disk.free_bytes !== null && !tight && <p className="ov-note">{`Вільно на диску ${gb(disk.free_bytes)}`}</p>}
      {disk.free_bytes !== null && tight && <p className="ov-note ov-warn">{`Вільно на диску ${gb(disk.free_bytes)} — менше за залишок ліміту ${gb(left)}`}</p>}
    </section>
  );
}

// Ліміт місця під скачування і скільки його ще лишилося.
export function Download({ draft, errors, change, account }: SectionProps & { account: Account }) {
  const id = useId();
  const error = errors["limit"];
  return (
    <>
      <Space disk={account.disk} />
      <Line title="Ліміт скачувань, ГБ" about="Зменшення ліміту не видаляє файлів: нові скачування чекають, поки місця стане." htmlFor={id} error={error}>
        <input id={id} type="text" inputMode="numeric" className="field st-number" value={draft.limit} aria-invalid={error === undefined ? undefined : true}
          aria-describedby={error === undefined ? undefined : `${id}-error`} onChange={(event) => { change({ limit: event.target.value }); }} />
      </Line>
    </>
  );
}
