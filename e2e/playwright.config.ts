import { defineConfig } from "@playwright/test";

import { API_URL } from "./support/stack";

// Стек піднімають окремо (docker compose, див. docs/testing.md); тести не залежать від порядку.
export default defineConfig({
  testDir: "tests",
  fullyParallel: true,
  forbidOnly: Boolean(process.env["CI"]),
  retries: 0,
  reporter: process.env["CI"] ? [["list"], ["html", { open: "never" }]] : "list",
  use: { baseURL: API_URL },
});
