import { defineConfig } from "@playwright/test";

import { API_URL, CHANNEL } from "./support/stack";

// Стек піднімають окремо (docker compose, див. docs/testing.md); тести не залежать від порядку.
// Тести чату ділять один чат фейкового Telegram, тому файли йдуть по черзі (workers: 1).
export default defineConfig({
  testDir: "tests",
  // Тести в tests/telegram/ — для стека з каналом telegram, решта — для notificator.
  ...(CHANNEL === "telegram" ? { testMatch: "telegram/*.spec.ts" } : { testIgnore: "telegram/**" }),
  fullyParallel: false,
  workers: 1,
  forbidOnly: Boolean(process.env["CI"]),
  retries: 0,
  // Окремий крок чекає до 30 с: тайм-аут тесту з кількох кроків більший, щоб падав саме крок і було видно який.
  timeout: 120_000,
  reporter: process.env["CI"] ? [["list"], ["html", { open: "never" }]] : "list",
  use: { baseURL: API_URL },
});
