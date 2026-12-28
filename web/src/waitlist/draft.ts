import { LANGUAGES } from "../account/languages";
import type { WaitConditions } from "./types";

export const RESOLUTIONS: [string, string][] = [["720p", "720p"], ["1080p", "1080p"], ["4K", "4K"]];
export const RANGES: [string, string][] = [["SDR", "SDR"], ["HDR", "HDR"], ["Dolby Vision", "Dolby Vision"]];
export const SOURCES: [string, string][] = [["cam", "екранка"], ["web-dl", "WEB-DL"], ["bluray", "Blu-ray"], ["remux", "REMUX"]];

export const languageName = (code: string) => LANGUAGES.find(([one]) => one === code)?.[1] ?? code;

export const CATEGORIES = ["resolutions", "ranges", "sources", "languages"] as const;
export type Category = (typeof CATEGORIES)[number];

const same = (a: string[], b: string[]) => a.length === b.length && a.every((value, at) => value === b[at]);

export const copyOf = (conditions: WaitConditions): WaitConditions => ({
  resolutions: [...conditions.resolutions],
  ranges: [...conditions.ranges],
  sources: [...conditions.sources],
  languages: [...conditions.languages],
  auto_add: conditions.auto_add,
});

export const isDirty = (draft: WaitConditions, base: WaitConditions) =>
  draft.auto_add !== base.auto_add || CATEGORIES.some((one) => !same(draft[one], base[one]));

// Значення вибрано чи знято; порядок завжди як у переліку, а в категорії лишається хоча б одне значення.
export function toggled(chosen: string[], value: string, all: string[]): string[] {
  const next = chosen.includes(value) ? chosen.filter((one) => one !== value) : [...chosen, value];
  return all.filter((one) => next.includes(one));
}

// Чужа правка прийшла, поки людина правила: що вона не чіпала — стає таким, як у чужій правці; її правки лишаються.
export function merged(draft: WaitConditions, before: WaitConditions, fresh: WaitConditions): WaitConditions {
  const next = copyOf(fresh);
  for (const category of CATEGORIES) if (!same(draft[category], before[category])) next[category] = [...draft[category]];
  if (draft.auto_add !== before.auto_add) next.auto_add = draft.auto_add;
  return next;
}
