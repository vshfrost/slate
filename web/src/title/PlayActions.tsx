import { useEffect, useId, useState } from "react";

import { loadSection } from "../api";
import { Button } from "../ui/Button";
import { Window } from "../ui/Window";
import type { Play, Release, TitleCard } from "./types";

type State = { kind: "loading" } | { kind: "error" } | { kind: "ready"; play: Play };

const BLOCKED = {
  not_on_tv: "Уже немає на телевізорі",
  not_seen: "Jellyfin ще не бачить файл",
  jellyfin_down: "Jellyfin не відповідає",
} as const;
const CHECK_FAILED = "Не вдалося перевірити Jellyfin";

// Зовнішні посилання: завжди нова вкладка, без доступу до цієї.
const NEW_TAB = { target: "_blank", rel: "noopener noreferrer" } as const;

// «Інформація» (TMDB) і «Відтворити» (Jellyfin) вибраної роздачі. Jellyfin питаємо наперед, а не по кліку:
// перехід у нову вкладку після очікування відповіді браузер вважав би небажаним вікном.
export function PlayActions({ card, release }: { card: TitleCard; release: Release | undefined }) {
  const loading = release?.download != null && release.download.percent < 100;
  return (
    <div className="mt-6">
      <div className="flex flex-wrap gap-2">
        <a className="btn" href={card.info_url} {...NEW_TAB}>Інформація</a>
        {/* Лише знайдене з листа на телевізор ще не додавали: відтворювати нема чого.
            key: картка сама оновлюється — інша роздача, докачана чи зникла з телевізора питається з чистого стану. */}
        {card.origin !== "found" && (
          <PlayButton key={`${release?.id ?? ""}:${String(card.available)}:${String(loading)}`} card={card} releaseId={release?.id} />
        )}
      </div>
    </div>
  );
}

function PlayButton({ card, releaseId }: { card: TitleCard; releaseId: string | undefined }) {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [asking, setAsking] = useState(false);
  const hint = useId();
  const asked = card.available && releaseId !== undefined;

  useEffect(() => {
    if (!asked) return;
    const controller = new AbortController();
    const path = `/board/titles/${encodeURIComponent(card.id)}/play?release=${encodeURIComponent(releaseId)}`;
    loadSection(path, controller.signal).then(
      (loaded) => { setState(loaded.kind === "ready" ? { kind: "ready", play: loaded.data as Play } : { kind: "error" }); },
      () => { if (!controller.signal.aborted) setState({ kind: "error" }); },
    );
    return () => { controller.abort(); };
  }, [asked, card.id, releaseId]);

  const play = state.kind === "ready" ? state.play : null;
  if (play?.state === "ready" && play.url !== null) {
    const url = play.url;
    return (
      <>
        <a
          className="btn btn-primary"
          href={url}
          {...NEW_TAB}
          onClick={(event) => {
            // Без перекодування — просто перехід за посиланням; інакше спершу попередження.
            if (play.transcode === "no") return;
            event.preventDefault();
            setAsking(true);
          }}
        >
          Відтворити
        </a>
        {asking && <TranscodeWindow play={play} url={url} onClose={() => { setAsking(false); }} />}
      </>
    );
  }

  // Тайтла нема на телевізорі: ще качається — Jellyfin файлу не бачить, інакше його вже прибрали.
  const absent = card.downloading === null ? BLOCKED.not_on_tv : BLOCKED.not_seen;
  const why = !card.available ? absent : play !== null && play.state !== "ready" ? BLOCKED[play.state] : state.kind === "error" ? CHECK_FAILED : null;
  return (
    <>
      <Button variant="primary" disabled aria-describedby={why === null ? undefined : hint}>Відтворити</Button>
      {why !== null && <small id={hint} className="basis-full text-muted">{why}</small>}
    </>
  );
}

function TranscodeWindow({ play, url, onClose }: { play: Play; url: string; onClose: () => void }) {
  const unknown = play.transcode === "unknown";
  return (
    <Window title={unknown ? "Не вдалося перевірити формат" : "Потрібне перекодування"} onClose={onClose}>
      {unknown ? (
        <p>Невідомо, чи відтворить браузер цей файл без перекодування.</p>
      ) : (
        <>
          <ul className="list-disc pl-6">
            {play.reasons.map((reason) => <li key={reason}>{reason}</li>)}
          </ul>
          <p className="mt-3">Jellyfin перетворить відео під час перегляду. Це може зайняти більше часу.</p>
        </>
      )}
      <div className="mt-6 flex flex-wrap gap-2">
        <a className="btn btn-primary" href={url} {...NEW_TAB} onClick={onClose}>Усе одно відкрити</a>
        <Button onClick={onClose}>Скасувати</Button>
      </div>
    </Window>
  );
}
