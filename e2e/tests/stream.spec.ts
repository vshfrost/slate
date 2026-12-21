import { createHash } from "node:crypto";

import { expect, test } from "@playwright/test";

import { jellyfin, strmFiles, telegram, torrserver, uniqueMarker } from "../support/stack";
import { stream } from "../support/stream";

test.beforeEach(async () => {
  await telegram.reset();
});

const wait = { timeout: 30_000 };
const STREAM_BASE = "http://tv-lan.e2e.test:8090"; // SLATE_STREAM_BASE_URL з infra/e2e.env

const newHash = () => createHash("sha1").update(uniqueMarker("stream")).digest("hex");

test("«Стрім» зберігає торент у TorrServer, кладе .strm з адресою для ТВ і перечитує Jellyfin", async () => {
  const id = uniqueMarker("film").replaceAll("-", "");
  const hash = newHash();
  const before = await jellyfin.refreshes();

  await stream({ title: id, ua: `Фільм ${id}`, release: `${id} 2021 1080p WEB-DL Ukr`, hash });

  expect(strmFiles()[`movies/${id} (2021)/${id} (2021).strm`]).toBe(`${STREAM_BASE}/stream?link=${hash}&index=1&play`);
  expect(await jellyfin.refreshes()).toBe(before + 1);
  const mine = async () => (await torrserver.requests()).filter((r) => r.hash === hash);
  const added = (await mine()).find((r) => r.action === "add" && r.save);
  expect(added?.title).toBe(`Фільм ${id} / ${id} · 2021 · 1080p · WEB-DL · UA`);
  expect((await mine()).map((r) => r.action)).toContain("preload");
  // Замір швидкості рою йде після додавання.
  await expect.poll(async () => (await mine()).filter((r) => r.action === "get").length, wait).toBeGreaterThan(0);
});

test("серіал — по .strm на кожну серію в теці сезону", async () => {
  const id = uniqueMarker("series").replaceAll("-", "");
  const hash = newHash();
  await torrserver.files(hash, [
    { id: 1, path: `Show/${id}.S01E01.mkv`, length: 1000 },
    { id: 2, path: `Show/${id}.S01E02.mkv`, length: 1000 },
  ]);

  await stream({ title: id, ua: `Серіал ${id}`, release: `${id} S01 2021 1080p WEB-DL Ukr`, hash });

  const files = strmFiles();
  const folder = `shows/${id} (2021)/Season 01`;
  expect(files[`${folder}/${id} S01E01.strm`]).toBe(`${STREAM_BASE}/stream?link=${hash}&index=1&play`);
  expect(files[`${folder}/${id} S01E02.strm`]).toBe(`${STREAM_BASE}/stream?link=${hash}&index=2&play`);
});
