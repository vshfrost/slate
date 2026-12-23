import { useState } from "react";

import { Button } from "../ui/Button";
import { Window } from "../ui/Window";
import { removeRelease, type RemoveMode } from "./removeApi";
import type { Release } from "./types";

type Pending = { hash: string; name: string; mode: RemoveMode };

const QUESTION: Record<RemoveMode, { title: string; text: (name: string) => string }> = {
  stream: {
    title: "Прибрати стрім?",
    text: (name) => `Стрім «${name}» зникне з телевізора. Тайтл і історія лишаться на борді.`,
  },
  files: {
    title: "Видалити з файлами?",
    text: (name) => `Торент «${name}» буде видалено разом з файлами. Тайтл і історія лишаться на борді.`,
  },
  torrent: {
    title: "Прибрати лише торент?",
    text: (name) => `Торент «${name}» буде прибрано. Файли лишаться в Jellyfin, тайтл і далі буде доступним.`,
  },
};

// Прибрати стрім чи скачане вибраної роздачі: кожна дія — після підтвердження.
export function ReleaseActions({ release, reload }: { release: Release; reload: () => void }) {
  const [pending, setPending] = useState<Pending | null>(null);
  const [queued, setQueued] = useState<{ hash: string; mode: RemoveMode } | null>(null);
  const [problem, setProblem] = useState<{ hash: string; text: string } | null>(null);

  const ask = (mode: RemoveMode) => {
    setPending({ hash: release.hash, name: release.name, mode });
  };
  const confirm = async () => {
    if (pending === null) return;
    const target = pending;
    setPending(null);
    setProblem(null);
    const result = await removeRelease(target.hash, target.mode);
    if (result === "queued") setQueued({ hash: target.hash, mode: target.mode });
    if (result === "gone") setProblem({ hash: target.hash, text: "Роздачі вже нема: список оновлено." });
    if (result === "failed") setProblem({ hash: target.hash, text: "Не вдалося прибрати. Спробуй ще раз." });
    reload();
  };

  const stream = release.streaming;
  const download = release.download !== null;
  // «Прибираємо…» лише поки вибране ще на місці: далі це каже сама картка.
  const busy = queued !== null && queued.hash === release.hash && (queued.mode === "stream" ? stream : download);

  return (
    <div className="mt-4 grid gap-3">
      {(stream || download) && (
        <div role="group" aria-label="Дії з роздачею" className="flex flex-wrap gap-2">
          {stream && <Button variant="danger" onClick={() => { ask("stream"); }}>Прибрати</Button>}
          {download && <Button variant="danger" onClick={() => { ask("files"); }}>Видалити з файлами</Button>}
          {download && <Button onClick={() => { ask("torrent"); }}>Лише торент</Button>}
        </div>
      )}
      {release.kept && !download && <p className="text-muted">Файли лишились у Jellyfin.</p>}
      {busy && <p role="status" className="text-muted">Прибираємо…</p>}
      {problem !== null && problem.hash === release.hash && <p role="alert" className="text-danger">{problem.text}</p>}
      {pending !== null && (
        <Window title={QUESTION[pending.mode].title} onClose={() => { setPending(null); }}>
          <p>{QUESTION[pending.mode].text(pending.name)}</p>
          <div className="mt-6 flex gap-3">
            <Button variant="danger" onClick={() => { void confirm(); }}>Так</Button>
            <Button onClick={() => { setPending(null); }}>Ні</Button>
          </div>
        </Window>
      )}
    </div>
  );
}
