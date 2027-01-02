import { describe, expect, it } from "vitest";

import { wholeGb } from "../../src/account/space";

const GB = 1024 ** 3;

describe("wholeGb", () => {
  it("округлює вниз: 40,9 ГБ — це 40", () => {
    expect(wholeGb(40.9 * GB)).toBe(40);
  });

  it("менше за гігабайт — 0, а не 1", () => {
    expect(wholeGb(GB - 1)).toBe(0);
  });

  it("гігабайт — це 1024³ байтів, а не мільярд", () => {
    expect(wholeGb(GB)).toBe(1);
    expect(wholeGb(1e9)).toBe(0);
    expect(wholeGb(2e9)).toBe(1);
    expect(wholeGb(40 * GB)).toBe(40);
  });

  it("від'ємне значення — 0", () => {
    expect(wholeGb(-5 * GB)).toBe(0);
  });
});
