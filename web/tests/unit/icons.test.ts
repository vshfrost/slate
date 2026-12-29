import { describe, expect, it } from "vitest";

const sources = import.meta.glob<string>("../../src/**/*.tsx", { query: "?raw", import: "default", eager: true });
const iconFiles = import.meta.glob<string>("../../src/icons/*", { query: "?raw", import: "default", eager: true });

const MENU_ICONS = ["magnifying-glass", "squares-four", "plus", "clock", "bell", "user", "x"];

describe("іконки Phosphor Regular", () => {
  it("ліцензія MIT лежить поруч з іконками", () => {
    const license = Object.entries(iconFiles).find(([path]) => path.endsWith("Phosphor-LICENSE.txt"))?.[1] ?? "";
    expect(license).toContain("MIT License");
    expect(license).toContain("Phosphor Icons");
  });

  it("у коді борди є контури іконок меню й спільних кнопок", () => {
    const code = Object.entries(iconFiles).filter(([path]) => /\.tsx?$/.test(path)).map(([, text]) => text).join("\n");
    for (const name of MENU_ICONS) expect(code, name).toContain(`"${name}"`);
    expect(code).toContain('viewBox="0 0 256 256"');
  });

  it("`<svg` є лише в компоненті іконки (і в рамці перетягування Edge та хвилях листа очікування й пошуку, що не іконки): власних контурів нема", () => {
    const own = Object.entries(sources).filter(([path, text]) => text.includes("<svg") && !path.includes("/icons/") && !path.endsWith("/torrent/Edge.tsx") && !path.endsWith("/waitlist/Waves.tsx") && !path.endsWith("/search/Flow.tsx")).map(([path]) => path);
    expect(own).toEqual([]);
  });

  it("іконка бере колір від тексту й прихована від скрінрідера", () => {
    const code = Object.entries(iconFiles).map(([, text]) => text).join("\n");
    expect(code).toContain('aria-hidden="true"');
    expect(code).toContain("currentColor");
    expect(code).not.toMatch(/https?:\/\//);
    expect(code).not.toContain("<use");
  });
});
