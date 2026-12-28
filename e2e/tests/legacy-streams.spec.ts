import { randomBytes } from "node:crypto";

import { expect, test } from "@playwright/test";

import { FAKE_TORRSERVER_URL, importWithoutHistory, jellyfin, strmFiles, torrserver, uniqueMarker } from "../support/stack";

const STREAM_BASE = "http://tv-lan.e2e.test:8090"; // SLATE_STREAM_BASE_URL з infra/e2e.env

test("перенесення читає старий список із TorrServer і пише .strm на кожну серію", async () => {
  await torrserver.reset();
  const name = uniqueMarker("legacy").replaceAll("-", "");
  const hash = randomBytes(20).toString("hex");
  await fetch(`${FAKE_TORRSERVER_URL}/torrents`, {
    method: "POST",
    body: JSON.stringify({ action: "add", link: hash, hash, title: `${name} (Сезон 1) [2019]`, save_to_db: true }),
  });
  await torrserver.files(hash, [
    { id: 1, path: `${name}/${name}.S01E01.mkv`, length: 1000 },
    { id: 2, path: `${name}/${name}.S01E02.mkv`, length: 1000 },
  ]);
  const refreshed = await jellyfin.refreshes();

  expect(importWithoutHistory()).toContain("стріми: перенесено 1, вже було 0");

  const folder = `shows/${name} (2019)/Season 01`;
  expect(strmFiles()[`${folder}/${name} S01E01.strm`]).toBe(`${STREAM_BASE}/stream?link=${hash}&index=1&play`);
  expect(strmFiles()[`${folder}/${name} S01E02.strm`]).toBe(`${STREAM_BASE}/stream?link=${hash}&index=2&play`);
  expect(await jellyfin.refreshes()).toBeGreaterThan(refreshed);
  // Крім власного «add» тесту, TorrServer просили лише список файлів.
  expect((await torrserver.requests()).map((request) => request.action)).toEqual(["add", "stat"]);
  expect(importWithoutHistory()).toContain("стріми: перенесено 0, вже було 1");
});
