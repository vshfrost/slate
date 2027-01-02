import type { Account } from "../../src/account/types";
import { expect, mockGet, test, type Reply } from "./support/test";

// Стани розділу (Section) на кабінеті: це єдиний розділ борди, що ним користується.
const ACCOUNT: Account = {
  version: "1.2.3",
  services: [],
  prowlarr: { available: false, command: "slate prowlarr" },
  qbittorrent: { available: false, command: "slate setup qbittorrent" },
  disk: null,
  telegram: { connected: false, group: null, bot: null, command: "slate setup telegram" },
  settings: {
    disabled_trackers: [],
    wait_times: ["09:00", "18:00"],
    series_times: ["09:00", "18:00"],
    timezone: "Europe/Kyiv",
    remux: true,
    remux_dv: false,
    download_limit_gb: 70,
    tv_dolby_vision: true,
    tv_max_mbps: 150,
    languages: ["uk"],
    min_quality: "1080p",
    screeners: false,
  },
  statuses: [],
  next_checks: { waitlist: "2026-01-01T09:00:00+02:00", series: "2026-01-01T09:00:00+02:00" },
  problems: [],
};

test("поки дані йдуть — «Завантаження…»", async ({ page }) => {
  await mockGet(page, "/board/account", () => new Promise<Reply>(() => undefined));
  await page.goto("/settings/status");
  await expect(page.getByRole("status")).toHaveText("Завантаження…");
});

const EMPTY: [string, Reply][] = [
  ["сервер каже, що даних нема (404)", { status: 404, json: { code: "not_found" } }],
  ["порожній список", { json: [] }],
];
for (const [name, reply] of EMPTY) {
  test(`${name} → «Тут поки нічого немає»`, async ({ page }) => {
    await mockGet(page, "/board/account", reply);
    await page.goto("/settings/status");
    await expect(page.getByRole("status")).toHaveText("Тут поки нічого немає");
  });
}

test("сервер відповів помилкою 500 → «Не вдалося завантажити»", async ({ page }) => {
  await mockGet(page, "/board/account", { status: 500, json: { code: "internal_error" } });
  await page.goto("/settings/status");
  await expect(page.getByRole("alert")).toContainText("Не вдалося завантажити");
});

test("API не відповідає → помилка з «Повторити», меню лишається видимим", async ({ page }) => {
  await mockGet(page, "/board/titles", "offline");
  await page.goto("/");
  await expect(page.getByRole("alert")).toContainText("Не вдалося завантажити");
  await expect(page.getByRole("button", { name: "Повторити" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Меню" }).getByRole("link", { name: "Налаштування" })).toBeVisible();
});

test("«Повторити» питає API ще раз, і дані з'являються", async ({ page }) => {
  let calls = 0;
  await mockGet(page, "/board/account", () => (++calls === 1 ? "offline" : { json: ACCOUNT }));
  await page.goto("/settings/status");
  await page.getByRole("button", { name: "Повторити" }).click();
  await expect(page.getByText("slate 1.2.3")).toBeVisible();
  await expect(page.getByRole("alert")).toHaveCount(0);
});
