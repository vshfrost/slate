import { useState } from "react";

import { failure } from "../search/api";
import { Button } from "../ui/Button";
import { Window } from "../ui/Window";
import type { Release } from "./types";

async function stopWatching(hash: string): Promise<void> {
  const response = await fetch(`/board/releases/${encodeURIComponent(hash)}/unwatch`, { method: "POST", headers: { Accept: "application/json" } });
  if (!response.ok) throw await failure(response);
}

// Стан сезону вибраної роздачі: скільки серій є, нові, не оновлюється; «Перестати стежити» — після підтвердження.
export function SeriesStatus({ release, onChanged }: { release: Release; onChanged: () => void }) {
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const series = release.series;
  if (series === null) return null;

  const close = () => {
    setAsking(false);
    setError(null);
  };
  const confirm = () => {
    stopWatching(release.hash).then(
      () => {
        close();
        onChanged();
      },
      (failed: unknown) => { setError(failed instanceof Error ? failed.message : "Не вдалося перестати стежити"); },
    );
  };

  return (
    <section aria-label="Серіал" className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2">
      <span>{`${String(series.have)} з ${String(series.total)}`}</span>
      {series.new > 0 && <span>{`Нових серій: ${String(series.new)}`}</span>}
      {series.stale && <span className="text-muted">Роздача не оновлюється</span>}
      <Button variant="secondary" onClick={() => { setAsking(true); }}>Перестати стежити</Button>
      {asking && (
        <Window title="Перестати стежити?" onClose={close}>
          <div className="grid gap-4">
            <p>Нові серії цього сезону більше не підтягуватимуться. Торент лишиться, і серіал далі можна дивитися.</p>
            {error !== null && <p role="alert" className="text-danger">{error}</p>}
            <div className="flex flex-wrap gap-2">
              <Button onClick={confirm}>Перестати стежити</Button>
              <Button variant="ghost" onClick={close}>Скасувати</Button>
            </div>
          </div>
        </Window>
      )}
    </section>
  );
}
