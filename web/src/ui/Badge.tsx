import type { ReactNode } from "react";

export type BadgeState = "available" | "downloading" | "watched" | "wishlist" | "found" | "waiting";

const Icon = ({ children }: { children: ReactNode }) => (
  <svg viewBox="0 0 24 24" className="size-4 shrink-0 fill-none stroke-current stroke-[1.5]" aria-hidden="true" strokeLinecap="round" strokeLinejoin="round">
    {children}
  </svg>
);

const ICONS: Record<BadgeState, ReactNode> = {
  available: <Icon><path d="M8 5.5v13l11-6.5z" /></Icon>,
  downloading: <Icon><path d="M12 4v12m-5-5 5 5 5-5" /></Icon>,
  watched: <Icon><path d="M2.5 12S6 6 12 6s9.5 6 9.5 6-3.5 6-9.5 6-9.5-6-9.5-6z" /><path d="m9.5 12 1.8 1.8 3.4-3.6" /></Icon>,
  wishlist: <Icon><path d="M7 4h10v16l-5-3.5L7 20z" /></Icon>,
  found: <Icon><path d="M7 4h10v16l-5-3.5L7 20z" /><path d="m9.5 10.5 1.8 1.8 3.2-3.4" /></Icon>,
  waiting: <Icon><circle cx="12" cy="12" r="8.5" /><path d="M12 7v5l3 2" /></Icon>,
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
      {ICONS[state]}
      {shown !== null && <span aria-hidden="true">{shown}</span>}
    </span>
  );
}
