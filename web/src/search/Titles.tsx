import { useEffect, useRef } from "react";

import { Icon } from "../icons/Icon";
import { NoPoster } from "../ui/NoPoster";
import type { CatalogTitle } from "./types";
import "./search.css";

const KIND = { movie: "Фільм", tv: "Серіал" } as const;

export const optionId = (title: CatalogTitle) => `title-${title.kind}-${String(title.tmdb_id)}`;

// Тайтли каталогу: постер, назва, рік і тип, «У колекції» чи «В очікуванні». Фокус лишається в полі;
// виділений тайтл вибирають стрілки (`aria-activedescendant` поля) і Enter, клік вибирає одразу.
export function Titles({ id, titles, active, onPick }: { id: string; titles: CatalogTitle[]; active: number; onPick: (title: CatalogTitle) => void }) {
  const list = useRef<HTMLUListElement>(null);
  useEffect(() => {
    list.current?.children[active]?.scrollIntoView({ block: "nearest" });
  }, [active]);

  return (
    <ul ref={list} id={id} role="listbox" aria-label="Тайтли" className="grid grid-cols-[repeat(auto-fill,minmax(7.5rem,1fr))] gap-3">
      {titles.map((title, index) => (
        <li key={optionId(title)} id={optionId(title)} role="option" aria-selected={index === active} data-active={index === active}
          className="title-option" onMouseDown={(event) => { event.preventDefault(); }} onClick={() => { onPick(title); }}>
          {title.poster === null ? <NoPoster className="rounded-card" /> : <img src={title.poster} alt="" className="aspect-[2/3] w-full rounded-card object-cover" />}
          <strong className="mt-2 block font-medium">{title.title}</strong>
          <span className="text-muted text-sm">{title.year === null ? KIND[title.kind] : `${String(title.year)} · ${KIND[title.kind]}`}</span>
          {title.in_collection && <span className="mark"><Icon name="check" size={18} />У колекції</span>}
          {title.in_waitlist && <span className="mark"><Icon name="clock" size={18} />В очікуванні</span>}
        </li>
      ))}
    </ul>
  );
}
