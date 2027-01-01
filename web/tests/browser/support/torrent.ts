import type { Locator, Page } from "@playwright/test";

import type { TorrentView, TorrentWork } from "../../../src/torrent/types";
import { GB } from "./search";
import { expect, mockGet, mockSend } from "./test";

export const FILE_PATH = "/torrent-files/f1";

// Постер у відповіді API — адреса TMDB (https): браузер бере його звідти, тож у тесті його підміняє сам тест.
export const tmdbPoster = (name: string) => `https://image.tmdb.org/t/p/w500/${name}.jpg`;

export const work = (patch: Partial<TorrentWork> = {}): TorrentWork => ({
  tmdb_id: 27205,
  kind: "movie",
  title: "Початок",
  year: 2010,
  poster: null,
  ...patch,
});

// Відповідь API файлу .torrent (docs/torrent-file.md).
export const torrentView = (patch: Partial<TorrentView> = {}): TorrentView => ({
  id: "f1",
  name: "Inception.2010.2160p.UHD.BluRay",
  size: 26 * GB,
  files: [
    { path: "Inception.2010.mkv", size: 25 * GB },
    { path: "Inception.2010.uk.srt", size: 10 * 1024 ** 2 },
  ],
  fits: true,
  owned: null,
  work: work(),
  doubt: false,
  options: [work()],
  stage: "unmeasured",
  measured_mbps: null,
  bitrate_mbps: null,
  advice: null,
  why: null,
  reason: null,
  choice: null,
  auto: false,
  note: null,
  short: null,
  card: null,
  replaces: false,
  ...patch,
});

// Сервер файлу: перший стан — відповідь на завантаження, далі — на опитування, по черзі (останній повторюється).
// Повертає зміну стану з боку сервера (вибір, інший твір): відтоді віддається змінений.
export async function mockTorrent(page: Page, ...states: Partial<TorrentView>[]): Promise<(patch: Partial<TorrentView>) => TorrentView> {
  await page.route(
    (url) => url.origin === "https://image.tmdb.org",
    (route) => route.fulfill({ contentType: "image/svg+xml", body: '<svg xmlns="http://www.w3.org/2000/svg" width="2" height="3"/>' }),
  );
  const queue = states.map((state) => torrentView(state));
  let last = queue[0] ?? torrentView();
  const next = () => {
    last = queue.shift() ?? last;
    return last;
  };
  await mockSend(page, "POST", "/torrent-files", () => ({ status: 201, json: next() }));
  await mockGet(page, FILE_PATH, () => ({ json: next() }));
  return (patch) => {
    queue.length = 0;
    last = { ...last, ...patch };
    return last;
  };
}

export type Dropped = { name: string; size: number };
export const torrentFile = (name = "Inception.torrent", size = 4096): Dropped => ({ name, size });

// Файли, які тягнуть на сторінку: DataTransfer зі справжніми File, зроблений у самій сторінці.
export const filesTransfer = (page: Page, files: Dropped[]) =>
  page.evaluateHandle((list) => {
    const transfer = new DataTransfer();
    for (const { name, size } of list) {
      transfer.items.add(new File([new Uint8Array(size)], name, { type: "application/x-bittorrent" }));
    }
    return transfer;
  }, files);

export async function dropOnPage(page: Page, ...files: Dropped[]): Promise<void> {
  const dataTransfer = await filesTransfer(page, files);
  for (const type of ["dragenter", "dragover", "drop"]) {
    await page.locator("body").dispatchEvent(type, { dataTransfer });
  }
}

// Екран «Додати роздачу» (адреса /add) з уже прочитаним файлом: спершу він показує «Читаємо файл…».
export const addScreen = (page: Page): Locator => page.getByRole("region", { name: "Додати роздачу" });

export async function readFile(page: Page): Promise<Locator> {
  const screen = addScreen(page);
  await expect(screen.getByText(torrentView().name, { exact: true })).toBeVisible();
  return screen;
}

// Файл, вибраний кнопкою «Вибрати файл» через прихований input.
export async function pickFile(page: Page, file: Dropped = torrentFile()): Promise<void> {
  await page.getByLabel("Файл .torrent", { exact: true }).setInputFiles({
    name: file.name,
    mimeType: "application/x-bittorrent",
    buffer: Buffer.alloc(file.size),
  });
}

// Вхід в імпорт: «Пошук» у меню, у вікні — «Відкрити .torrent-файл» (як раніше плюс).
export async function openImport(page: Page): Promise<void> {
  await page.getByRole("navigation", { name: "Меню" }).getByRole("button", { name: "Пошук", exact: true }).click();
  await page.getByRole("dialog", { name: "Пошук" }).getByRole("button", { name: "Відкрити .torrent-файл" }).click();
}
