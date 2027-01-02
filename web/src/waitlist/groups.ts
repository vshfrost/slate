import type { WaitItem } from "./types";

// Групи листа. «Потрібне рішення» — лише коли slate справді чекає на людину (знайдено, а вона ще не вирішила);
// додана версія — вже «Шукаємо краще». Запис, який саме додаємо (`adding`), лежить лише в «Усі»: власної групи в нього нема.
export const GROUPS = [
  { key: "all", name: "Усі" },
  { key: "waiting", name: "Очікуємо" },
  { key: "better", name: "Шукаємо краще" },
  { key: "decision", name: "Потрібне рішення" },
  { key: "error", name: "Помилка" },
] as const;

export type GroupKey = (typeof GROUPS)[number]["key"];

export function groupOf(item: WaitItem): Exclude<GroupKey, "all"> | "adding" {
  if (item.stage === "adding") return "adding";
  if (item.stage === "error") return "error";
  if (item.state === "found") return "decision";
  if (item.stage === "better") return "better";
  return "waiting";
}

export const inGroup = (item: WaitItem, key: GroupKey) => key === "all" || groupOf(item) === key;

export const groupKey = (value: string | null): GroupKey => GROUPS.find((one) => one.key === value)?.key ?? "all";

export const groupName = (key: GroupKey) => GROUPS.find((one) => one.key === key)?.name ?? "Усі";
