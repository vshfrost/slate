import { describe, expect, it } from "vitest";

import page from "../../index.html?raw";
import tokens from "../../src/styles.css?raw";

const fonts = import.meta.glob("../../public/fonts/*", { query: "?raw", import: "default" });

// Усі файли стилів борди: токени й спільне в styles.css, решта — по одному файлу на екран.
const sheets = import.meta.glob<string>("../../src/**/*.css", { query: "?raw", import: "default", eager: true });
const css = [tokens, ...Object.entries(sheets).filter(([path]) => !path.endsWith("/styles.css")).map(([, text]) => text)].join("\n");
const screenFile = (name: string): string => Object.entries(sheets).find(([path]) => path.endsWith(`/${name}`))?.[1] ?? "";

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
    expect(media("prefers-color-scheme: light")).toBe("");
  });

  it("у світлій темі системи вікна теж темні: правил для світлої теми нема", () => {
    expect(css).not.toMatch(/prefers-color-scheme:\s*light/);
    expect(css).not.toContain("#f6f9ff");
  });

  it("скляна клавіша: розмиття 16 px, насиченість 162%, яскравість .83, радіус 23% розміру", () => {
    const key = rule(".key");
    expect(css).toContain("--lens: blur(16px) saturate(162%) brightness(.83)");
    expect(key).toContain("var(--lens)");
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
    for (const selector of [".key", ".glass", ".btn", ".btn-primary", ".field", ".switch"]) expect(fallback, selector).toContain(selector);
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

  it("кнопка — скляна клавіша: 52 px, радіус 23% висоти, відступи 8×17, скло й тіні меню", () => {
    const btn = rule(".btn");
    expect(btn).toContain("--btn: 52px");
    expect(btn).toContain("min-height: var(--btn)");
    expect(btn).toContain("calc(var(--btn) * .23)");
    expect(btn).toContain("padding: 8px 17px");
    expect(btn).toContain("var(--lens)");
    expect(btn).toContain("var(--rim)");
    expect(btn).not.toContain("9999px");
  });

  it("скло клавіші, кнопки, поля й перемикача — одне: змінні --lens і --rim задано спільно", () => {
    expect(css).toContain("--lens: blur(16px) saturate(162%) brightness(.83)");
    expect(css.match(/--lens:/g)?.length).toBe(1);
    expect(css.match(/--rim:/g)?.length).toBe(1);
    expect(rule(".key")).toContain("var(--rim)");
  });

  it("головна дія — фіолетове скло #602bbb ≈61% з межею #b08bf3 ≈50%, градієнта нема", () => {
    const primary = rule(".btn-primary");
    expect(primary).toContain("#602bbb9c");
    expect(primary).toContain("#b08bf380");
    expect(css).not.toContain("#7a38e0");
    expect(primary).not.toContain("linear-gradient(160deg");
  });

  it("вибраний варіант і поточна вкладка: тло #5820b9a6, межа #ccadff78", () => {
    // Без блоку @supports not: там вибрана клавіша лише темнішає (контраст), а не стає фіолетовою.
    const withoutFallback = css.replace(`@supports not${css.slice(css.indexOf("@supports not") + 13, css.indexOf("{", css.indexOf("@supports not")))}{${supportsNot()}}`, "");
    const selected = withoutFallback.match(/[^{}]*aria-(?:pressed|selected)="true"[^{}]*\{[^}]*\}/g) ?? [];
    expect(selected.length).toBeGreaterThan(0);
    for (const block of selected) {
      expect(block).toContain("#5820b9a6");
      expect(block).toContain("#ccadff78");
    }
  });

  it("поле — та сама клавіша: від 52 px, 16 px, скло", () => {
    const field = rule(".field");
    expect(field).toContain("min-height: var(--btn)");
    expect(field).toContain("font-size: 16px");
    expect(field).toContain("var(--lens)");
  });

  it("перемикач — повзунок 56×32 без системного вигляду, ціль для дотику від 44 px", () => {
    const sw = rule(".switch");
    expect(sw).toContain("width: 56px");
    expect(sw).toContain("height: 32px");
    expect(sw).toContain("appearance: none");
    expect(rule(".switch-label")).toContain("min-height: 44px");
  });

  it("клавіша закриття: 52×52 праворуч під меню, у ній kbd «esc»", () => {
    const close = rule(".close");
    expect(close).toContain("width: var(--btn)");
    expect(close).toContain("height: var(--btn)");
    expect(css).toMatch(/\.close-fixed\s*\{[^}]*right:\s*var\(--edge\)/);
    expect(css).toMatch(/\.close-fixed\s*\{[^}]*top:\s*calc\(var\(--edge\) \+ var\(--key\) \+ var\(--gap\)\)/);
  });

  it("клавіші, що менші за 44 px, нема: min-width і min-height", () => {
    expect(rule(".key")).toContain("min-width: 44px");
    expect(rule(".key")).toContain("min-height: 44px");
    expect(rule(".btn")).toMatch(/min-width:\s*44px/);
  });
});

describe("тема: стилі по екранах", () => {
  const screens: [string, string[]][] = [
    ["wall.css", [".wall", ".wall-card", ".wall-mark"]],
    ["title.css", [".title-card", ".title-grid", ".title-poster"]],
    ["search.css", [".sheet", ".sheet-head", ".title-option"]],
    ["waitlist.css", [".wait-grid", ".wait-tile", ".waves", ".builder-actions"]],
    ["notices.css", [".window-side", ".notice-row", ".notice-art"]],
    ["torrent.css", [".dropzone", ".dropzone-sheet"]],
  ];

  it("кожен екран має свій файл", () => {
    for (const [file, selectors] of screens) {
      expect(screenFile(file), file).not.toBe("");
      for (const selector of selectors) expect(screenFile(file), `${file}: ${selector}`).toContain(`${selector} {`);
    }
  });

  it("styles.css містить лише токени й спільне: правил екранів у ньому нема", () => {
    for (const [, selectors] of screens) {
      for (const selector of selectors) expect(tokens, selector).not.toContain(`${selector} {`);
    }
    for (const shared of ["@theme", ".btn {", ".field {", ".key {", ".window {", ".glass {", ".switch {", "@supports not"]) {
      expect(tokens, shared).toContain(shared);
    }
  });

  it("правило екрана не лежить у двох файлах", () => {
    for (const [file, selectors] of screens) {
      for (const [other, text] of Object.entries(sheets)) {
        if (other.endsWith(`/${file}`)) continue;
        for (const selector of selectors) expect(text, `${other}: ${selector}`).not.toContain(`${selector} {`);
      }
    }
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

  it("esc та інші kbd — Inter 15 px, моноширинного шрифту нема", () => {
    const kbd = rule("kbd");
    expect(kbd).toContain("font-family: var(--font-body)");
    expect(kbd).toContain("font-weight: 500");
    expect(css).not.toMatch(/monospace|ui-monospace|Courier/i);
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

  it("текст на головній дії (#fbf8ff на #602bbb ≈61% над панеллю) читається: від 4.5:1", () => {
    const mix = (fg: number[], bg: number[], alpha: number): string =>
      `#${fg.map((c, i) => Math.round(c * alpha + (bg[i] ?? 0) * (1 - alpha)).toString(16).padStart(2, "0")).join("")}`;
    const over = mix([0x60, 0x2b, 0xbb], [0x24, 0x24, 0x28], 0x9c / 255);
    expect(ratio("#fbf8ff", over)).toBeGreaterThanOrEqual(4.5);
  });
});
