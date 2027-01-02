// Розклад перевірок: чиста логіка без відображення.

// Час доби 00:00–23:59.
const CLOCK = /^([01]\d|2[0-3]):[0-5]\d$/;
export const isClock = (time: string): boolean => CLOCK.test(time);

const DAY = 24 * 60;
const MIN_GAP = 15;

const minutes = (time: string): number => Number(time.slice(0, 2)) * 60 + Number(time.slice(3));

// Чи є в списку два часи ближче ніж за 15 хвилин, зокрема через північ. Хибні часи й дублі сюди не потрапляють:
// це помилки біля поля, а не попередження.
export function tooClose(times: string[]): boolean {
  const sorted = [...new Set(times.filter(isClock))].map(minutes).sort((a, b) => a - b);
  const first = sorted[0];
  if (first === undefined || sorted.length < 2) return false;
  return sorted.some((at, index) => (sorted[index + 1] ?? first + DAY) - at < MIN_GAP);
}

// Настінний час із відповіді («2026-03-29T09:00:00+03:00» → «09:00» і «29.03»): пояс уже врахував сервер.
export function when(iso: string): { time: string; date: string | null } {
  const match = /^\d{4}-(\d\d)-(\d\d)T(\d\d:\d\d)/.exec(iso);
  return match === null ? { time: iso, date: null } : { time: match[3] ?? "", date: `${match[2] ?? ""}.${match[1] ?? ""}` };
}

// «Наступна перевірка 29.03 о 09:00» з часу відповіді сервера.
export function nextLabel(iso: string | null): string {
  if (iso === null || iso === "") return "Наступна перевірка невідома";
  const { time, date } = when(iso);
  return date === null ? `Наступна перевірка ${time}` : `Наступна перевірка ${date} о ${time}`;
}
