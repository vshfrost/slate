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

// Блок `@supports not (...)` з тілом до закриття дужки.
function supportsNot(): string {
  const start = css.indexOf("@supports not");
  if (start < 0) return "";
  const open = css.indexOf("{", start);
  let depth = 0;
  for (let i = open; i < css.length; i += 1) {
    if (css[i] === "{") depth += 1;
    if (css[i] === "}" && --depth === 0) return css.slice(open + 1, i);
  }
  return "";
}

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

const rule = (selector: string): string => {
  const at = css.indexOf(`${selector} {`);
  if (at < 0) return "";
  return css.slice(at, css.indexOf("}", at));
};

describe("тема: темна стіна", () => {
  it("токени з макета", () => {
    for (const token of ["#19191c", "#242428", "#f2f2f4", "#98989f", "#7431d8", "#c6a6ff", "#ffffff1a", "#ffb1ad", "#efc187", "#5820b9a6", "#ccadff78"]) {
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

  it("скляна клавіша: розмиття 16 px, насиченість 162%, яскравість .83, радіус 23% розміру", () => {
    const key = rule(".key");
    expect(key).toContain("blur(16px) saturate(162%) brightness(.83)");
    expect(key).toContain("calc(var(--key) * .23)");
    expect(css).toMatch(/--key:\s*clamp\(35px,\s*12vw,\s*52px\)/);
    expect(css).toMatch(/--gap:\s*clamp\(3px,\s*1vw,\s*8px\)/);
    expect(css).toMatch(/--edge:\s*clamp\(7px,\s*2vw,\s*20px\)/);
  });

  it("активна клавіша: тло #5820b9a6, межа #ccadff78", () => {
    expect(rule('.key[aria-current="page"]')).toContain("#5820b9a6");
    expect(rule('.key[aria-current="page"]')).toContain("#ccadff78");
  });

  it("без розмиття в браузері тло клавіші й вікна темне й майже непрозоре", () => {
    const fallback = media("not (backdrop-filter: blur(1px)) and not (-webkit-backdrop-filter: blur(1px))") || supportsNot();
    expect(fallback).toContain(".key");
    expect(fallback).toContain(".glass");
    for (const hex of fallback.match(/#[0-9a-f]{8}\b/gi) ?? []) {
      expect(parseInt(hex.slice(7, 9), 16)).toBeGreaterThanOrEqual(0xe6);
    }
    const colors = fallback.match(/#[0-9a-f]{6}(?:[0-9a-f]{2})?\b/gi) ?? [];
    expect(colors.length).toBeGreaterThan(1);
    for (const color of colors) expect(ratio("#f2f2f4", color.slice(0, 7))).toBeGreaterThanOrEqual(4.5);
  });

  it("вікно: радіус 26 px", () => {
    expect(rule(".window")).toContain("border-radius: 26px");
  });

  it("кнопки й поля від 44 px, поля 16 px", () => {
    expect(rule(".btn")).toContain("min-height: 44px");
    expect(rule(".field")).toContain("min-height: 44px");
    expect(rule(".field")).toContain("font-size: 16px");
    expect(rule(".key")).toContain("min-width: 44px");
    expect(rule(".key")).toContain("min-height: 44px");
  });
});

describe("тема: шрифти", () => {
  it("заголовки — Manrope, решта — Inter, запасні Arial і sans-serif", () => {
    expect(css).toMatch(/--font-heading:\s*"Manrope",\s*"Inter",\s*Arial,\s*sans-serif/);
    expect(css).toMatch(/--font-body:\s*"Inter",\s*Arial,\s*sans-serif/);
    expect(rule("html")).toContain("var(--font-body)");
    expect(rule("h1, h2, h3, .font-heading")).toContain("var(--font-heading)");
    expect(rule("html")).toContain("font-synthesis: none");
  });

  it("Montserrat і Open Sans прибрано з теми", () => {
    expect(css).not.toMatch(/Montserrat|Open Sans|OpenSans/);
    expect(page).not.toMatch(/Montserrat|Open Sans|OpenSans/);
  });

  it("товщина: заголовки 700, великі цифри 500, текст 400, кнопки й поля 500, основа 15 px", () => {
    expect(rule("h1, h2, h3, .font-heading")).toContain("font-weight: 700");
    expect(rule(".figure")).toContain("font-weight: 500");
    expect(rule(".figure")).toContain("tabular-nums lining-nums");
    expect(rule("html")).toContain("font-weight: 400");
    expect(rule(".field")).toContain("font-weight: 500");
    expect(rule(".btn")).toContain("font-weight: 500");
    expect(rule("html")).toContain("font-size: 15px");
  });

  it("шрифти й ліцензії лежать у релізі (public/fonts), кирилиця в самих файлах", () => {
    expect(Object.keys(fonts).map((path) => path.split("/").pop()).sort()).toEqual([
      "Inter-OFL.txt",
      "Inter.woff2",
      "Manrope-OFL.txt",
      "Manrope.woff2",
    ]);
    expect(css).toContain('url("/fonts/Manrope.woff2")');
    expect(css).toContain('url("/fonts/Inter.woff2")');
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

  it("текст і допоміжний текст на тлі й панелі: контраст від 4.5:1", () => {
    const token = (name: string): string => new RegExp(`--color-${name}:\\s*(#[0-9a-f]{6})\\b`, "i").exec(css)?.[1] ?? "";
    for (const text of ["text", "muted", "accent-light", "danger", "warning"]) {
      for (const ground of ["bg", "surface"]) {
        expect(token(text), text).not.toBe("");
        expect(ratio(token(text), token(ground)), `${text} на ${ground}`).toBeGreaterThanOrEqual(4.5);
      }
    }
    expect(ratio("#b3b1bc", token("surface"))).toBeGreaterThanOrEqual(4.5);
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
