import type { Page } from "@playwright/test";

import type { WaitCheck, WaitConditions, WaitItem } from "../../../src/waitlist/types";
import { account, mockSettings } from "./account";
import { expect, mockGet } from "./test";
import { mockPosters } from "./wall";

export const WAITLIST = "/board/waitlist";
export const ACCOUNT = "/board/account";

// Мови налаштувань кабінету в їхньому порядку: з них вибирають мови умов.
export const LANGUAGES = ["uk", "en"];

// Наступна перевірка листа: 03:30 за київським часом, тобто 01:30 UTC. Годинник тесту стоїть на 01:00 UTC (`stopClock`).
export const NEXT_CHECK = "2026-01-01T03:30:00+02:00";

export const CONDITIONS: WaitConditions = {
  resolutions: ["1080p", "4K"],
  ranges: ["SDR", "HDR", "Dolby Vision"],
  sources: ["web-dl", "bluray", "remux"],
  languages: ["uk"],
  auto_add: true,
};

export const IDLE: WaitCheck = { state: "idle", checked: 0, total: 0, last_checked_at: null, error: null };

export const entry = (patch: Partial<WaitItem> = {}): WaitItem => ({
  id: "w1",
  title: "Початок",
  year: 2010,
  season: null,
  kind: "movie",
  poster: "/board/waitlist/w1/poster",
  added_at: "2026-01-02T10:00:00Z",
  state: "waiting",
  stage: "waiting",
  auto: null,
  version: 3,
  needs_language: false,
  conditions: CONDITIONS,
  check: IDLE,
  ...patch,
});

// Запис, що вже має додану версію й шукає кращу.
export const better = (patch: Partial<WaitItem> = {}): WaitItem =>
  entry({ stage: "better", auto: { method: "stream", quality: "1080p", others: 0, error: null }, ...patch });

// Відкриває розділ «Лист очікування». `list` читається на кожен запит: тест міняє його, як міняв би сервер.
export async function openWaitlist(page: Page, list: WaitItem[], languages: string[] = LANGUAGES): Promise<void> {
  await mockPosters(page);
  await mockGet(page, WAITLIST, () => ({ json: { items: list, languages } }));
  await mockGet(page, ACCOUNT, { json: account({ next_checks: { waitlist: NEXT_CHECK, series: NEXT_CHECK } }) });
  await mockSettings(page);
  await page.goto("/wait");
  await expect(page.getByRole("heading", { level: 1, name: "Лист очікування" })).toBeVisible();
  // Заголовок видно ще до відповідей: чекаємо сам лист і відлік.
  await expect(page.getByText("Завантаження…", { exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: /^До перевірки/ })).toBeVisible();
}

// Конструктор умов запису: вікно з назвою тайтла.
export const builder = (page: Page, title = "Початок") => page.getByRole("dialog", { name: title, exact: true });

// Відкриває конструктор кліком по постеру.
export async function openBuilder(page: Page, list: WaitItem[], title = "Початок"): Promise<void> {
  await openWaitlist(page, list);
  await page.getByRole("list", { name: "Постери" }).getByRole("button", { name: title }).click();
  await expect(builder(page, title)).toBeVisible();
}
