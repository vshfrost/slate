import { describe, expect, it } from "vitest";

import page from "../../index.html?raw";
import css from "../../src/styles.css?raw";

const fonts = import.meta.glob("../../public/fonts/*", { query: "?raw", import: "default" });

// Блок @media за початком умови, з вкладеними дужками.
function media(condition: string): string {
  const start = css.indexOf(`@media (${condition})`);
  if (start < 0) return "";
  const open = css.indexOf("{", start);
  let depth = 0;
  for (let i = open; i < css.length; i += 1) {
    if (css[i] === "{") depth += 1;
    if (css[i] === "}" && --depth === 0) return css.slice(open + 1, i);
  }
  return "";
}

const rule = (selector: string): string => {
  const at = css.indexOf(`${selector} {`);
  if (at < 0) return "";
  return css.slice(at, css.indexOf("}", at));
};

describe("тема: темна стіна", () => {
  it("токени з макета", () => {
    for (const token of ["#060d1b", "#0e1c32", "#f6f9ff", "#bdcbe1", "#96ccff", "#244578", "#c5dfff30", "#ffaab8"]) {
      expect(css).toContain(token);
    }
  });

  it("сторінка темна й не залежить від теми системи", () => {
    expect(rule("html")).toContain("color-scheme: dark");
    expect(page).toContain('<meta name="color-scheme" content="dark" />');
    expect(media("prefers-color-scheme: light")).not.toMatch(/(^|\s)(html|body|main)\s*[,{]/);
  });

  it("у світлій темі світлішають лише вікна", () => {
    const light = media("prefers-color-scheme: light");
    expect(light).toContain(".window");
    expect(light).toContain("--color-text");
  });

  it("повна картка лишається темною: окремого світлого правила для неї нема", () => {
    expect(media("prefers-color-scheme: light")).not.toContain(".card");
  });

  it("скло: градієнт, розмиття 26 px, насиченість 145%", () => {
    const glass = rule(".glass");
    expect(glass).toContain("#20365cd9");
    expect(glass).toContain("#091428dd");
    expect(glass).toContain("blur(26px)");
    expect(glass).toContain("saturate(145%)");
  });

  it("вікно: радіус 26 px", () => {
    expect(rule(".window")).toContain("border-radius: 26px");
  });

  it("меню завширшки 82 px", () => {
    expect(css).toMatch(/--spacing-menu:\s*82px/);
  });

  it("кнопки й поля від 44 px, основа 15 px, поля 16 px", () => {
    expect(rule(".btn")).toContain("min-height: 44px");
    expect(rule(".field")).toContain("min-height: 44px");
    expect(rule(".field")).toContain("font-size: 16px");
    expect(rule("html")).toContain("font-size: 15px");
  });
});

describe("тема: шрифти", () => {
  it("заголовки — Montserrat, решта — Open Sans", () => {
    expect(css).toMatch(/--font-heading:\s*"Montserrat"/);
    expect(css).toMatch(/--font-body:\s*"Open Sans"/);
    expect(rule("html")).toContain("var(--font-body)");
    expect(rule("h1, h2, h3, .font-heading")).toContain("var(--font-heading)");
  });

  it("товщина: заголовки 300, текст 320, поля 350, кнопки 450", () => {
    expect(rule("h1, h2, h3, .font-heading")).toContain("font-weight: 300");
    expect(rule("html")).toContain("font-weight: 320");
    expect(rule(".field")).toContain("font-weight: 350");
    expect(rule(".btn")).toContain("font-weight: 450");
  });

  it("шрифти й ліцензії лежать у релізі (public/fonts) і кирилиця є в самих файлах", () => {
    expect(Object.keys(fonts).map((path) => path.split("/").pop()).sort()).toEqual([
      "Montserrat-OFL.txt",
      "Montserrat.ttf",
      "OpenSans-OFL.txt",
      "OpenSans.ttf",
    ]);
    expect(css).toContain('url("/fonts/Montserrat.ttf")');
    expect(css).toContain('url("/fonts/OpenSans.ttf")');
  });

  it("із зовнішніх сайтів нічого не вантажиться", () => {
    expect(css).not.toMatch(/https?:\/\//);
    expect(css).not.toMatch(/@import\s+url/);
    expect(page).not.toMatch(/(src|href)="https?:/);
  });
});

describe("зменшення руху", () => {
  const reduced = media("prefers-reduced-motion: reduce");

  it("вимикає анімації, переходи й плавну прокрутку", () => {
    expect(reduced).toMatch(/animation:\s*none\s*!important/);
    expect(reduced).toMatch(/transition:\s*none\s*!important/);
    expect(reduced).toMatch(/scroll-behavior:\s*auto\s*!important/);
  });

  it("спільні елементи (View Transitions) теж не рухаються", () => {
    expect(reduced).toContain("::view-transition-group(*)");
  });

  it("анімації вікон описані лише поза блоком зменшення руху", () => {
    expect(css).toContain("@keyframes window-in");
    expect(reduced).not.toContain("@keyframes");
  });
});

describe("фокус і контраст", () => {
  it("фокус видно: контур 2 px акцентом", () => {
    expect(rule(":focus-visible")).toContain("outline: 2px solid var(--color-accent)");
  });

  it("світле вікно задає темні кольори тексту, допоміжного й небезпеки", () => {
    const light = media("prefers-color-scheme: light");
    for (const name of ["--color-text", "--color-muted", "--color-accent", "--color-danger"]) {
      expect(light).toContain(name);
    }
  });

  it("значок і смуга прогресу у світлому вікні: контраст не нижче AA", () => {
    const light = media("prefers-color-scheme: light");
    const value = (name: string): string => new RegExp(`${name}:\\s*(#[0-9a-f]{6})`, "i").exec(light)?.[1] ?? "";
    const lum = (hex: string): number => {
      const [r, g, b] = [1, 3, 5].map((i) => {
        const c = parseInt(hex.slice(i, i + 2), 16) / 255;
        return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
      });
      return 0.2126 * (r ?? 0) + 0.7152 * (g ?? 0) + 0.0722 * (b ?? 0);
    };
    const ratio = (a: string, b: string): number => {
      const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
      return ((hi ?? 0) + 0.05) / ((lo ?? 0) + 0.05);
    };
    const secondary = value("--color-secondary");
    expect(secondary).not.toBe("");
    expect(ratio(value("--color-text"), secondary)).toBeGreaterThanOrEqual(4.5);
    expect(ratio(value("--color-accent"), secondary)).toBeGreaterThanOrEqual(3);
  });
});
