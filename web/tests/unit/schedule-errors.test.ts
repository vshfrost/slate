import { describe, expect, it } from "vitest";

import { mistakes, NOT_TIME, SAME_TIMES, type Draft } from "../../src/account/draft";

const draftWith = (wait: string[], series: string[] = []): Draft => ({
  enabled: [],
  wait,
  series,
  timezone: "Europe/Kyiv",
  remux: false,
  dv: false,
  limit: "100",
  tvDv: false,
  mbps: "50",
  languages: ["uk"],
  quality: "1080p",
  screeners: false,
});

describe("помилки часу розкладу", () => {
  it("дубль в автопошуку → «Часи не мають повторюватися.» біля другого", () => {
    expect(mistakes(draftWith(["09:00", "09:00"]), false)).toEqual({ "wait.1": SAME_TIMES });
    expect(SAME_TIMES).toBe("Часи не мають повторюватися.");
  });

  it("дубль у нових серіях → помилка біля другого", () => {
    expect(mistakes(draftWith([], ["18:30", "18:30"]), false)).toEqual({ "series.1": SAME_TIMES });
  });

  it.each(["24:00", "23:60", "9:00", "abc", ""])("%s → помилка формату", (time) => {
    expect(mistakes(draftWith([time]), false)).toEqual({ "wait.0": NOT_TIME });
  });

  it.each(["00:00", "23:59"])("%s → без помилки", (time) => {
    expect(mistakes(draftWith([time], [time]), false)).toEqual({});
  });
});
