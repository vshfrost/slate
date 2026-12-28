import { useState } from "react";

import { Icon } from "../icons/Icon";
import { useStartSearch } from "../search/useStartSearch";
import type { Pick } from "../search/api";
import { Button } from "../ui/Button";
import { Window } from "../ui/Window";
import type { Release, TitleCard } from "./types";

const TMDB_WORK = /themoviedb\.org\/(movie|tv)\/(\d+)/;

// Пошук за твором, якщо адреса TMDB його називає; інакше за назвою.
function pickOf(card: TitleCard): Pick | undefined {
  const found = TMDB_WORK.exec(card.info_url);
  if (found === null) return undefined;
  return { tmdb_id: Number(found[2]), kind: found[1] === "tv" ? "tv" : "movie" };
}

// «Інша роздача» (є роздача: спершу попередження, що вона замінить поточну версію) чи «Знайти роздачу» (роздачі нема).
export function OtherRelease({ card, release }: { card: TitleCard; release: Release | undefined }) {
  const [asking, setAsking] = useState(false);
  const { start, busy, error } = useStartSearch(() => { setAsking(false); });
  const search = () => { start(card.title, pickOf(card)); };

  if (release === undefined) {
    // Знайдене з листа має власні дії вибору роздачі.
    if (card.found !== null) return null;
    return (
      <>
        <Button disabled={busy} onClick={search}>
          <span className="inline-flex items-center gap-2"><Icon name="magnifying-glass-plus" size={18} />Знайти роздачу</span>
        </Button>
        {error !== undefined && <p role="alert" className="basis-full text-danger">{error}</p>}
      </>
    );
  }
  return (
    <>
      <Button onClick={() => { setAsking(true); }}>
        <span className="inline-flex items-center gap-2"><Icon name="magnifying-glass-plus" size={18} />Інша роздача</span>
      </Button>
      {asking && (
        <Window title="Інша роздача" onClose={() => { setAsking(false); }}>
          <p>Замінить поточну версію на телевізорі: нова роздача стане активною, коли її перевірять.</p>
          {error !== undefined && <p role="alert" className="mt-3 text-danger">{error}</p>}
          <div className="mt-6 flex flex-wrap gap-3">
            <Button variant="primary" disabled={busy} onClick={search}>Шукати</Button>
            <Button onClick={() => { setAsking(false); }}>Скасувати</Button>
          </div>
        </Window>
      )}
    </>
  );
}
