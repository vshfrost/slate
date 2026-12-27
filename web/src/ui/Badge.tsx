import { Icon, type IconName } from "../icons/Icon";

export type BadgeState = "available" | "downloading" | "watched" | "wishlist" | "found" | "waiting";

const ICONS: Record<BadgeState, IconName> = {
  available: "play",
  downloading: "download-simple",
  watched: "check",
  wishlist: "clock",
  found: "check",
  waiting: "clock",
};

const NAMES: Record<BadgeState, string> = {
  available: "Доступно",
  downloading: "Скачується",
  watched: "Переглянуто",
  wishlist: "Додано з листа очікування",
  found: "Знайдено",
  waiting: "Ще чекаємо",
};

// Значок стану тайтла: 24 px, значення завжди в назві для читача екрана.
export function Badge({ state, percent }: { state: BadgeState; percent?: number }) {
  const shown = state === "downloading" && percent !== undefined ? `${String(Math.round(percent))}%` : null;
  const name = shown === null ? NAMES[state] : `${NAMES[state]}, ${shown}`;
  return (
    <span role="img" aria-label={name} className="inline-flex min-h-[24px] min-w-[24px] items-center justify-center gap-1 rounded-full bg-secondary px-1 text-xs text-text">
      <Icon name={ICONS[state]} size={16} className="shrink-0" />
      {shown !== null && <span aria-hidden="true">{shown}</span>}
    </span>
  );
}
