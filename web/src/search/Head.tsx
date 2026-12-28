import { Icon } from "../icons/Icon";
import { Button } from "../ui/Button";
import { NoPoster } from "../ui/NoPoster";
import type { SearchView } from "./types";
import "./search.css";

const KIND = { movie: "Фільм", tv: "Серіал" } as const;

// Шапка видачі: постер, назва, рік і тип, сезон серіалу (його можна змінити) і підказка «Уже на телевізорі».
export function Head({ view, labelId, busy, onSeason }: { view: SearchView; labelId: string; busy: boolean; onSeason: (season: number) => void }) {
  const meta = [view.year === null ? null : String(view.year), view.kind === null ? null : KIND[view.kind]].filter((part) => part !== null).join(" · ");
  const season = view.season;
  return (
    <header className="sheet-head">
      {view.poster === null ? <NoPoster className="rounded-card" /> : <img src={view.poster} alt="" className="aspect-[2/3] w-full rounded-card object-cover" />}
      <div className="grid gap-3">
        <h1 id={labelId} className="font-heading text-3xl">{view.title}</h1>
        {meta !== "" && <p className="text-muted">{meta}</p>}
        {view.chosen && view.kind === "tv" && (
          <div role="group" aria-label="Сезон" className="flex items-center gap-2">
            {season === null ? (
              <span className="text-muted">Сезон визначається</span>
            ) : (
              <>
                <Button aria-label="Попередній сезон" disabled={busy || season <= 1} onClick={() => { onSeason(season - 1); }}><Icon name="arrow-left" size={18} /></Button>
                <span>{`Сезон ${String(season)}`}</span>
                <Button aria-label="Наступний сезон" disabled={busy} onClick={() => { onSeason(season + 1); }}><Icon name="arrow-right" size={18} /></Button>
              </>
            )}
          </div>
        )}
        {view.on_tv !== null && <p className="text-accent-light">{view.on_tv.hint}</p>}
      </div>
    </header>
  );
}
