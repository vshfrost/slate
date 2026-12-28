import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// У тестах Tailwind не потрібен, а тести теми читають усі файли стилів як текст (?raw) — без обробки плагіном.
export default defineConfig(({ mode }) => ({
  plugins: [react(), ...(mode === "test" ? [] : [tailwindcss()])],
  server: {
    // Розробка: API slate на 127.0.0.1:8000, борда на :5173.
    proxy: { "/board": "http://127.0.0.1:8000" },
  },
  test: {
    // Лише *.test.*: файли Playwright (tests/browser/*.spec.ts) Vitest не запускає.
    include: ["tests/**/*.test.{ts,tsx}"],
    globals: true,
    // Файли стилів читаються тестами як текст (?raw), тож vitest не має їх обнуляти.
    css: { include: [/\.css/] },
  },
}));
