import { expect, test } from "@playwright/test";

import { labels, shown, text } from "../support/lists";
import { hashOf, streamIncompleteSeries } from "../support/series";
import { ADMIN_ID, strmFiles, telegram, torrserver, uniqueMarker } from "../support/stack";

test.beforeEach(async () => {
  await telegram.reset();
});

// Відмову на «✖» людині без ролі admin перевіряє chat-logs.spec.ts («відмова за роллю лишає подію в лозі…»).
test("admin тисне «✖ N» у /series — slate перестає стежити, а роздача лишається на стрімі", async () => {
  // Назва на «aaa» стоїть на початку списку за назвою: кнопки «✖» є лише під першими 15 рядками.
  const id = uniqueMarker("aaa").replaceAll("-", "");
  await streamIncompleteSeries(id, `${id}-v1`);
  await telegram.reset();

  await telegram.say(ADMIN_ID, "/series");
  const list = await shown(/^send/, `${id} · S01`);
  const number = new RegExp(`(\\d+)\\. ${id} · S01`).exec(text(list))![1];
  expect(labels(list)).toContain(`✖ ${number}`);
  await telegram.press(ADMIN_ID, list, `✖ ${number}`);

  await shown(/^send/, `Більше не стежу: ${id} · S01. Роздача лишилась на стрімі.`);
  await telegram.reset();
  await telegram.say(ADMIN_ID, "/series");
  expect(text(await shown(/^send/, "📺 Серіали"))).not.toContain(id);
  expect(Object.keys(await torrserver.titles())).toContain(hashOf(`${id}-v1`));
  expect(Object.keys(strmFiles())).toContain(`shows/${id} (2021)/Season 01/${id} S01E01.strm`);
});
