import type { Page } from "@playwright/test";

import type { WaitItem } from "../../../src/waitlist/types";
import { expect, mockGet } from "./test";
import { mockPosters } from "./wall";

export const WAITLIST = "/board/waitlist";

export const entry = (patch: Partial<WaitItem> = {}): WaitItem => ({
  id: "w1",
  title: "Початок",
  year: 2010,
  season: null,
  kind: "movie",
  poster: "/board/waitlist/w1/poster",
  added_at: "2026-01-02T10:00:00Z",
  state: "waiting",
  ...patch,
});

// Відкриває розділ «Лист очікування». `list` читається на кожен запит: тест міняє його, як міняв би сервер.
export async function openWaitlist(page: Page, list: WaitItem[]): Promise<void> {
  await mockPosters(page);
  await mockGet(page, WAITLIST, () => ({ json: { items: list } }));
  await page.goto("/wait");
  await expect(page.getByRole("heading", { level: 1, name: "Лист очікування" })).toBeVisible();
}
