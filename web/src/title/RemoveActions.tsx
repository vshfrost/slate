import { useState } from "react";

import { Icon } from "../icons/Icon";
import { Button } from "../ui/Button";
import { Window } from "../ui/Window";
import { removeRelease, type RemoveMode } from "./removeApi";
import type { Release } from "./types";

type Pending = { hash: string; name: string; mode: RemoveMode };

const CHOICE: Record<RemoveMode, string> = { stream: "Прибрати стрім", torrent: "Прибрати лише торент", files: "Видалити з файлами" };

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

// Кошик активної роздачі: вибір дії, далі окреме підтвердження кожної.
export function RemoveActions({ release, reload }: { release: Release; reload: () => void }) {
  const [choosing, setChoosing] = useState(false);
  const [pending, setPending] = useState<Pending | null>(null);
  const [queued, setQueued] = useState<{ hash: string; mode: RemoveMode } | null>(null);
  const [problem, setProblem] = useState<{ hash: string; text: string } | null>(null);

  const ask = (mode: RemoveMode) => {
    setChoosing(false);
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
  // «Прибираємо…» лише поки роздача ще на місці: далі це каже сама картка.
  const busy = queued !== null && queued.hash === release.hash && (queued.mode === "stream" ? stream : download);
  const modes: RemoveMode[] = [...(stream ? (["stream"] as const) : []), ...(download ? (["torrent", "files"] as const) : [])];

  return (
    <>
      {modes.length > 0 && (
        <Button variant="danger" aria-label="Видалити роздачу" title="Видалити роздачу" className="title-key ml-auto" onClick={() => { setChoosing(true); }}>
          <Icon name="trash" size={21} />
        </Button>
      )}
      {release.kept && !download && <p className="basis-full text-muted">Файли лишились у Jellyfin.</p>}
      {busy && <p role="status" className="basis-full text-muted">Прибираємо…</p>}
      {problem !== null && problem.hash === release.hash && <p role="alert" className="basis-full text-danger">{problem.text}</p>}
      {choosing && (
        <Window title="Що прибрати?" onClose={() => { setChoosing(false); }}>
          <div className="grid gap-2">
            {modes.map((mode) => (
              <Button key={mode} variant={mode === "files" ? "danger" : "secondary"} onClick={() => { ask(mode); }}>{CHOICE[mode]}</Button>
            ))}
            <Button variant="ghost" onClick={() => { setChoosing(false); }}>Скасувати</Button>
          </div>
        </Window>
      )}
      {pending !== null && (
        <Window title={QUESTION[pending.mode].title} onClose={() => { setPending(null); }}>
          <p>{QUESTION[pending.mode].text(pending.name)}</p>
          <div className="mt-6 flex gap-3">
            <Button variant="danger" onClick={() => { void confirm(); }}>Так</Button>
            <Button onClick={() => { setPending(null); }}>Ні</Button>
          </div>
        </Window>
      )}
    </>
  );
}
