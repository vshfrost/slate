import { loadSection, type Loaded } from "../api";

// Дані картки, завантажені до старту переходу: у новому знімку постер картки вже мусить бути.
const preloaded = new Map<string, Loaded>();
// Скільки перехід чекає на дані: далі картка відкривається й сама показує завантаження.
export const PRELOAD_WAIT_MS = 1500;

export const cardPath = (id: string) => `/board/titles/${encodeURIComponent(id)}`;

// Починає вантажити картку; `promise` завжди завершується (помилку покаже сама картка).
// `abandon` — перехід більше не чекає: запізнілі дані не кладемо, щоб вони не вскочили в наступне відкриття.
export function preloadCard(id: string): { promise: Promise<void>; abandon: () => void } {
  let abandoned = false;
  const promise = loadSection(cardPath(id), new AbortController().signal).then(
    (loaded) => { if (!abandoned) preloaded.set(id, loaded); },
    () => { /* картка сама завантажить і покаже помилку */ },
  );
  return { promise, abandon: () => { abandoned = true; } };
}

// Віддає завантажене раніше один раз: повторне відкриття бере свіжі дані.
export function takePreloaded(id: string): Loaded | undefined {
  const loaded = preloaded.get(id);
  preloaded.delete(id);
  return loaded;
}

export const withinWait = ({ promise, abandon }: { promise: Promise<void>; abandon: () => void }): Promise<void> =>
  Promise.race([
    promise,
    new Promise<void>((resolve) => { setTimeout(() => { abandon(); resolve(); }, PRELOAD_WAIT_MS); }),
  ]);
