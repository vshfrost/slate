import { useCallback, useEffect, useRef, useState } from "react";

import { Icon } from "../icons/Icon";
import { NoPoster } from "../ui/NoPoster";
import type { CatalogTitle } from "./types";
import "./search.css";

export const optionId = (title: CatalogTitle) => `title-${title.kind}-${String(title.tmdb_id)}`;

const seasonsWord = (count: number) => {
  const tail = count % 100;
  const last = count % 10;
  if (tail >= 11 && tail <= 14) return "сезонів";
  if (last === 1) return "сезон";
  return last >= 2 && last <= 4 ? "сезони" : "сезонів";
};

// Друга строка під назвою: «2026 · Фільм»; серіал — «1990 · Серіал · 145 сезонів», а з номером у запиті — «1990 · Серіал · Сезон 67».
const caption = (title: CatalogTitle, named: number | null) => {
  const year = title.year === null ? [] : [String(title.year)];
  if (title.kind === "movie") return [...year, "Фільм"].join(" · ");
  const seasons = named !== null ? [`Сезон ${String(named)}`] : title.seasons === null ? [] : [`${String(title.seasons)} ${seasonsWord(title.seasons)}`];
  return [...year, "Серіал", ...seasons].join(" · ");
};

// Тайтли каталогу одним рядом: «Збігів — N / Обери тайтл» і клавіші гортання над ним, під постером назва, рік і тип,
// «У колекції» й «Автопошук» на самому постері. Фокус лишається в полі: виділений тайтл вибирають стрілки
// (`aria-activedescendant` поля) і Enter, клік вибирає одразу. Виділений постер завжди видно.
export function Titles({ id, titles, active, named, onPick }: { id: string; titles: CatalogTitle[]; active: number; named: number | null; onPick: (title: CatalogTitle) => void }) {
  const list = useRef<HTMLUListElement>(null);
  const [reach, setReach] = useState({ back: false, forth: false });

  useEffect(() => {
    list.current?.children[active]?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [active]);

  const measure = useCallback(() => {
    const node = list.current;
    if (node === null) return;
    setReach({ back: node.scrollLeft > 1, forth: node.scrollLeft + node.clientWidth < node.scrollWidth - 1 });
  }, []);

  useEffect(() => {
    measure();
    const node = list.current;
    if (node === null) return;
    const observer = new ResizeObserver(measure);
    observer.observe(node);
    return () => { observer.disconnect(); };
  }, [measure, titles]);

  const slide = (way: 1 | -1) => {
    const node = list.current;
    const first = node?.firstElementChild;
    if (node === null || !first) return;
    const behavior = matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth";
    node.scrollBy({ left: way * (first.getBoundingClientRect().width + 10), behavior });
  };

  return (
    <>
      <div className="matchbar">
        <small>Збігів — {titles.length} / Обери тайтл</small>
        {titles.length > 1 && (
          <div className="flex gap-2">
            <button type="button" className="btn match-key" aria-label="Попередній тайтл" disabled={!reach.back}
              onMouseDown={(event) => { event.preventDefault(); }} onClick={() => { slide(-1); }}><Icon name="arrow-left" size={18} /></button>
            <button type="button" className="btn match-key" aria-label="Наступний тайтл" disabled={!reach.forth}
              onMouseDown={(event) => { event.preventDefault(); }} onClick={() => { slide(1); }}><Icon name="arrow-right" size={18} /></button>
          </div>
        )}
      </div>
      <ul ref={list} id={id} role="listbox" aria-label="Тайтли" className="matches" onScroll={measure}>
        {titles.map((title, index) => (
          <li key={optionId(title)} id={optionId(title)} role="option" aria-selected={index === active} data-active={index === active}
            className="match" onMouseDown={(event) => { event.preventDefault(); }} onClick={() => { onPick(title); }}>
            {title.poster === null ? <NoPoster className="match-art" /> : <img src={title.poster} alt="" className="match-art" />}
            <strong>{title.title}</strong>
            <small>{caption(title, named)}</small>
            {(title.in_collection || title.in_waitlist) && (
              <span className="marks">
                {title.in_collection && <span className="mark"><Icon name="check" size={18} />У колекції</span>}
                {title.in_waitlist && <span className="mark"><Icon name="clock" size={18} />Автопошук</span>}
              </span>
            )}
          </li>
        ))}
      </ul>
    </>
  );
}
