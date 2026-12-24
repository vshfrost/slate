import { defineConfig } from "@playwright/test";

const BOARD = "http://127.0.0.1:4173";

// Борда в Chromium: зібрана й віддана статично, API кожен тест підміняє сам (tests/browser/support/test.ts).
export default defineConfig({
  testDir: "tests/browser",
  testMatch: "**/*.spec.ts",
  fullyParallel: true,
  workers: "100%",
  forbidOnly: Boolean(process.env["CI"]),
  retries: 0,
  reporter: "list",
  use: { baseURL: BOARD },
  webServer: {
    command: "npx vite build && npx vite preview --host 127.0.0.1 --port 4173 --strictPort",
    url: BOARD,
    reuseExistingServer: false,
  },
});
