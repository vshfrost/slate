import type { SeasonMark } from "../ui/seasonGrid";
import type { Release, TitleCard } from "./types";

// Сезон колекції й його єдина активна роздача.
export type Season = { number: number; release: Release };

// Активна роздача серіалу, коли про сезони нічого не відомо: перша не замінена.
export const activeOf = (card: TitleCard): Release | undefined => card.releases.find((r) => !r.replaced) ?? card.releases[0];

// Сезони колекції за зростанням. У сезоні активна одна роздача — перша не замінена; інші лишаються лише в «Історії».
// Роздача без даних про серії сезону не має: її не показано, поки є хоч один відомий сезон.
export function seasonsOf(card: TitleCard): Season[] {
  const found = new Map<number, Release>();
  for (const release of card.releases) {
    if (release.replaced === true || release.series === null) continue;
    if (!found.has(release.series.season)) found.set(release.series.season, release);
  }
  return [...found].map(([number, release]) => ({ number, release })).sort((a, b) => a.number - b.number);
}

// Сезон, який дивилися останнім, якщо він у колекції, інакше найновіший наявний.
export function defaultSeason(card: TitleCard, seasons: Season[]): number | null {
  const played = card.last_played?.season ?? null;
  if (played !== null && seasons.some((s) => s.number === played)) return played;
  return seasons[seasons.length - 1]?.number ?? null;
}

// Вибір людини тримає номер сезону, а не місце: картка оновлюється сама, а сезон міг зникнути з колекції.
export function chosenSeason(card: TitleCard, seasons: Season[], picked: number | null): Season | undefined {
  const wanted = picked !== null && seasons.some((s) => s.number === picked) ? picked : defaultSeason(card, seasons);
  return seasons.find((s) => s.number === wanted);
}

// Позначки сезонів для сітки. «Ще не вийшов» картка не знає: це дані каталогу (SL-260).
export function seasonMarks(card: Pick<TitleCard, "plays" | "last_played" | "waits">, seasons: Season[]): Record<number, SeasonMark[]> {
  throw new Error(`не реалізовано: ${String(card.plays.length)} ${String(seasons.length)}`);
}
