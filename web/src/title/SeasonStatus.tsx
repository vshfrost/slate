import { useEffect, useId, useState } from "react";

import { Icon } from "../icons/Icon";
import { Button } from "../ui/Button";
import { Window } from "../ui/Window";
import * as fmt from "./format";
import { loadSeriesCheck, setWatching } from "./seriesApi";
import type { Release, SeriesState } from "./types";

// Чому «Стежити» недоступне: `reason` картки (docs/series.md, «Стежити чи припинити»).
const WHY: Record<string, string> = {
  magnet: "Роздача додана як magnet: з нього нових серій не підтягнути",
  own_torrent: "Роздача додана власним .torrent: з нього нових серій не підтягнути",
  no_link: "Не збережено посилання на роздачу: стежити нема за чим",
  total_unknown: "Невідомо, скільки серій має бути: стежити нема за чим",
  replaced: "Стеження вимкнено: нова роздача цього сезону не оновлюється",
};
const WHY_OTHER = "Стежити за цією роздачею не можна";

const message = (error: unknown, fallback: string): string => (error instanceof Error ? error.message : fallback);

function Count({ series }: { series: SeriesState }) {
  if (series.total === null) return <strong>Кількість серій невідома</strong>;
  if (series.have >= series.total) {
    return (
      <strong className="inline-flex items-center gap-1"><Icon name="check" size={18} />Усі серії доступні</strong>
    );
  }
  return <strong>{`${String(series.have)} із ${String(series.total)} серій`}</strong>;
}

// Час наступної перевірки з кабінету; кабінет не відповів — так і сказано.
function NextCheck() {
  const [at, setAt] = useState<string | null | undefined>(undefined);
  useEffect(() => {
    const controller = new AbortController();
    loadSeriesCheck(controller.signal).then(setAt, () => { if (!controller.signal.aborted) setAt(null); });
    return () => { controller.abort(); };
  }, []);
  if (at === undefined) return null;
  return <span className="text-muted">{at === null ? "Час наступної перевірки невідомий" : `Наступна перевірка ${fmt.checkTime(at)}`}</span>;
}

// Серії сезону вибраної роздачі й стеження за ним. «Стежити» вмикає одразу, «Припинити стеження» питає підтвердження.
export function SeasonStatus({ release, onChanged }: { release: Release; onChanged: () => void }) {
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const why = useId();
  const series = release.series;
  if (series === null) return null;

  const close = () => {
    setAsking(false);
    setError(null);
  };
  const change = (on: boolean) => {
    setBusy(true);
    setWatching(release.hash, on).then(
      () => {
        setBusy(false);
        close();
        onChanged();
      },
      (failed: unknown) => {
        setBusy(false);
        setError(message(failed, on ? "Не вдалося ввімкнути стеження" : "Не вдалося припинити стеження"));
      },
    );
  };

  const complete = series.total !== null && series.have >= series.total;
  const blocked = !series.watching && !series.can_watch ? (series.reason === null ? WHY_OTHER : (WHY[series.reason] ?? WHY_OTHER)) : null;

  return (
    <section aria-label="Серії сезону" className="title-status">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <Count series={series} />
        {series.new > 0 && <span>{`Нових серій: ${String(series.new)}`}</span>}
        {series.stale && <span className="text-muted">Роздача застаріла: давно не оновлювалась</span>}
        <div className="ml-auto flex flex-wrap items-center justify-end gap-x-3 gap-y-2">
          {series.watching ? (
            <>
              <span className="text-accent">Стежимо</span>
              {series.paused ? <span className="text-muted">Перевірки призупинено</span> : <NextCheck />}
              <Button variant="ghost" className="title-key text-accent" aria-label="Припинити стеження" title="Припинити стеження" onClick={() => { setAsking(true); }}>
                <Icon name="bell-ringing" size={21} />
              </Button>
            </>
          ) : (
            !complete && (
              <Button variant="primary" disabled={!series.can_watch || busy} aria-describedby={blocked === null ? undefined : why} onClick={() => { change(true); }}>
                <span className="inline-flex items-center gap-2"><Icon name="bell" size={18} />Стежити</span>
              </Button>
            )
          )}
        </div>
      </div>
      {blocked !== null && !complete && <small id={why} className="text-muted">{blocked}</small>}
      {!asking && error !== null && <p role="alert" className="text-danger">{error}</p>}
      {asking && (
        <Window title="Припинити стеження?" onClose={close}>
          <div className="grid gap-4">
            <p>{`Сезон ${String(series.season)}. Нові серії цієї роздачі не додаватимуться автоматично. Доступні серії залишаться.`}</p>
            {error !== null && <p role="alert" className="text-danger">{error}</p>}
            <div className="flex flex-wrap gap-2">
              <Button disabled={busy} onClick={() => { change(false); }}>Припинити стеження</Button>
              <Button variant="ghost" onClick={close}>Скасувати</Button>
            </div>
          </div>
        </Window>
      )}
    </section>
  );
}
