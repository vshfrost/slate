import { expect, test } from "@playwright/test";

import { newUserId, runInApp, telegram, uniqueMarker } from "../support/stack";

// Адаптер Messenger перевіряється без команд чату: Python у контейнері app збирає Container з його ж оточення
// (справжній адаптер, справжній notificator, фейковий Telegram) і викликає порт.
const POSTER = "https://img.example/poster.jpg";

const script = (body: string) => `
import asyncio, json
from application.ports.messenger import Button, MessageEdit, OutgoingMessage
from bootstrap.container import build_container
from bootstrap.settings import Settings
from domain.identity.access import Action
from domain.identity.ids import UserId
from domain.identity.role import Role
from domain.identity.user import ChatUserId, User

async def main():
    container = build_container(Settings())
    messenger = container.messenger
${body.replace(/^/gm, "    ")}

asyncio.run(main())
`;

test.beforeEach(async () => {
  await telegram.reset();
});

test("send: текст і кнопки доходять у чат як inline-клавіатура", async () => {
  const marker = uniqueMarker("send");
  const run = runInApp(
    script(`
sent = await messenger.send(OutgoingMessage(title="Заголовок", text="${marker}", buttons=((Button("Версія", Action.VERSION),),)))
print(json.dumps({"id": sent.id}))
`),
  );
  expect(run.ok, run.output).toBe(true);
  await expect
    .poll(async () => (await telegram.calls()).find((c) => c.method === "sendMessage" && String(c.body["text"]).includes(marker)))
    .toBeTruthy();
  const call = (await telegram.calls()).find((c) => c.method === "sendMessage")!;
  expect(String(call.body["text"])).toContain("Заголовок");
  expect(call.body["reply_markup"].inline_keyboard[0][0].text).toBe("Версія");
});

/** Python, що реєструє людину чату з іменем `name` і кладе її id користувача в `author`. */
const register = (chatUserId: number, name: string) => `
author = UserId(uuid.uuid4())
async with container.unit_of_work() as tx:
    await tx.users.add(User(id=author, chat_user_id=ChatUserId("${chatUserId}"), role=Role.USER), name="${name}")
    await tx.commit()
`;

const sentText = async (marker: string) => (await telegram.texts()).find((t) => t.includes(marker));

test("send: mention тегає людину на імʼя з telegram_users", async () => {
  const marker = uniqueMarker("mention");
  const userId = newUserId();
  const run = runInApp(
    `import uuid\n` +
      script(`${register(userId, "Олена")}
await messenger.send(OutgoingMessage(title="Пошук", text="${marker}", mention=author))
`),
  );
  expect(run.ok, run.output).toBe(true);
  await expect.poll(() => sentText(marker), { timeout: 15_000 }).toBeTruthy();
  expect(await sentText(marker)).toMatch(new RegExp(`^<a href="tg://user\\?id=${userId}">Олена</a>\n`));
});

test("send: людину без імені чи невідому не тегають, повідомлення доходить", async () => {
  const nameless = uniqueMarker("nameless");
  const unknown = uniqueMarker("unknown");
  const run = runInApp(
    `import uuid\n` +
      script(`${register(newUserId(), "")}
await messenger.send(OutgoingMessage(title="Пошук", text="${nameless}", mention=author))
await messenger.send(OutgoingMessage(title="Пошук", text="${unknown}", mention=UserId(uuid.uuid4())))
`),
  );
  expect(run.ok, run.output).toBe(true);
  for (const marker of [nameless, unknown]) {
    await expect.poll(() => sentText(marker), { timeout: 15_000 }).toBeTruthy();
    expect(await sentText(marker)).not.toContain("tg://user");
  }
});

test("send: картинка йде як фото з підписом", async () => {
  const marker = uniqueMarker("photo");
  const run = runInApp(
    script(`
await messenger.send(OutgoingMessage(title="Постер", text="${marker}", image="${POSTER}"))
`),
  );
  expect(run.ok, run.output).toBe(true);
  await expect.poll(async () => (await telegram.calls()).find((c) => c.method === "sendPhoto")).toBeTruthy();
  const call = (await telegram.calls()).find((c) => c.method === "sendPhoto")!;
  expect(call.body["photo"]).toBe(POSTER);
  expect(String(call.body["caption"])).toContain(marker);
});

test("edit: змінений текст доходить як editMessageText", async () => {
  const marker = uniqueMarker("edit");
  const run = runInApp(
    script(`
sent = await messenger.send(OutgoingMessage(title="Пошук", text="шукаю"))
await messenger.edit(sent, MessageEdit(text="${marker}"))
`),
  );
  expect(run.ok, run.output).toBe(true);
  await expect
    .poll(async () => (await telegram.calls()).find((c) => c.method === "editMessageText" && String(c.body["text"]).includes(marker)), {
      timeout: 15_000,
    })
    .toBeTruthy();
});

test("edit: підпис фото змінюється як editMessageCaption", async () => {
  const marker = uniqueMarker("caption");
  const run = runInApp(
    script(`
sent = await messenger.send(OutgoingMessage(title="Постер", text="старий підпис", image="${POSTER}"))
await messenger.edit(sent, MessageEdit(text="${marker}"))
`),
  );
  expect(run.ok, run.output).toBe(true);
  await expect
    .poll(async () => (await telegram.calls()).find((c) => c.method === "editMessageCaption" && String(c.body["caption"]).includes(marker)), {
      timeout: 15_000,
    })
    .toBeTruthy();
});

test("send: notificator недоступний → MessengerUnavailable, а не мовчазна втрата", async () => {
  const run = runInApp(
    `
import asyncio
from application.ports.messenger import MessengerUnavailable, OutgoingMessage
from infrastructure.notificator.messenger import NotificatorMessenger

async def main():
    messenger = NotificatorMessenger(base_url="http://127.0.0.1:9", token="x" * 16, callback_url="http://app:8000/chat/action")
    try:
        await messenger.send(OutgoingMessage(title="t", text="x"))
    except MessengerUnavailable:
        print("unavailable")

asyncio.run(main())
`,
  );
  expect(run.ok, run.output).toBe(true);
  expect(run.output.trim()).toBe("unavailable");
});

test("send: notificator відмовив (хибний токен) → MessengerUnavailable", async () => {
  const run = runInApp(
    `
import asyncio
from application.ports.messenger import MessengerUnavailable, OutgoingMessage
from bootstrap.settings import Settings
from infrastructure.notificator.messenger import NotificatorMessenger

async def main():
    s = Settings()
    messenger = NotificatorMessenger(base_url=str(s.notificator_url), token="wrong-client-token-0000", callback_url=str(s.chat_callback_url))
    try:
        await messenger.send(OutgoingMessage(title="t", text="x"))
    except MessengerUnavailable as error:
        print("unavailable")
        assert "wrong-client-token-0000" not in str(error)

asyncio.run(main())
`,
  );
  expect(run.ok, run.output).toBe(true);
  expect(run.output.trim()).toBe("unavailable");
});

test("send: повна сторінка кирилицею (4000 знаків) доходить цілою", async () => {
  const marker = uniqueMarker("long");
  const run = runInApp(
    script(`
await messenger.send(OutgoingMessage(title="Переглянуте", text="${marker} " + "ї" * 3900))
`),
  );
  expect(run.ok, run.output).toBe(true);
  await expect
    .poll(async () => (await telegram.texts()).find((t) => t.includes(marker))?.includes("ї".repeat(3900)), { timeout: 15_000 })
    .toBe(true);
});
