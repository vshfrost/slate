// Фейковий Telegram Bot API для E2E slate: читач чату (`bootstrap.telegram`) опитує його (getUpdates),
// а відповіді йдуть у нього ж.
//   POST /bot<токен>/<метод>  → відповідь у форматі Telegram; токен звіряється з FAKE_TELEGRAM_TOKEN (інакше 401)
//   POST /__say               → людина пише в чат: {user_id, name?, text, reply_to?} → update `message` у черзі getUpdates;
//                               chat_id — з іншого чату, is_bot — пише бот
//   POST /__redeliver         → останній update знову в черзі (так Telegram віддає непідтверджений): бот з позиції далі його не отримає
//   POST /__fail              → збій методів: {methods, status} — відповідь з помилкою; {methods, drop: true} — обрив з'єднання
//   GET  /__fail              → виклики, що впали: {refused: [{method, body}]}; DELETE /__fail — знову все працює
//   GET  /__menu              → {registrations}: команди кожного прийнятого setMyCommands; DELETE /__requests їх не чистить
//   POST /__press             → людина тисне кнопку: {user_id, name?, message_id, data} → update `callback_query`
//   GET  /__requests          → прийняті виклики (крім getUpdates) [{method, body}] у порядку надходження
//   DELETE /__requests        → очистити журнал і чергу update-ів
// Чат один: FAKE_TELEGRAM_CHAT_ID (бот слухає лише свій чат).
import { createServer } from "node:http";

const token = process.env.FAKE_TELEGRAM_TOKEN ?? "";
const chatId = Number(process.env.FAKE_TELEGRAM_CHAT_ID ?? "0");
const port = Number(process.env.PORT ?? "8081");
const POLL_HOLD_MS = 1500;
const BOT = { id: 1, is_bot: true, first_name: "slate", username: "slate_e2e_bot" };

/** @type {{method: string, body: any}[]} */
let requests = [];
/** @type {{update_id: number, message: any}[]} */
let updates = [];
let updateId = 1000;
let messageId = 100;
/** @type {(() => void)[]} */
let waiters = [];
/** @type {{update_id: number} | undefined} */
let lastUpdate;
/** @type {{methods: string[], status?: number, drop?: boolean}} */
let failure = { methods: [] };
/** @type {{method: string, body: any}[]} */
let refused = [];
/** @type {unknown[]} */
let menus = [];

/** Тіло multipart/form-data: текстові поля; JSON-поля (rich_message) розбираються, файли відкидаються. */
function multipart(buffer, contentType) {
  const boundary = /boundary=(.+)$/.exec(contentType)?.[1];
  const body = {};
  if (!boundary) return body;
  for (const part of buffer.toString("latin1").split(`--${boundary}`)) {
    const match = /name="([^"]+)"(; filename="[^"]*")?[^]*?\r\n\r\n([^]*)\r\n$/.exec(part);
    if (!match || match[2]) continue;
    const value = Buffer.from(match[3], "latin1").toString("utf8");
    try {
      body[match[1]] = match[1] === "chat_id" ? value : JSON.parse(value);
    } catch {
      body[match[1]] = value;
    }
  }
  return body;
}

/** Картка (rich_message) для тестів: текст — HTML без тегів (підписи кнопок у квадратних дужках, рядком на ряд), кнопки — як inline_keyboard (по ряду на tg-button-row і по ряду на клітинку таблиці). */
function flattenRich(body) {
  const html = String(body.rich_message?.html ?? "");
  const keyboard = (row) =>
    [...row.matchAll(/<tg-button\b([^>]*)>([^]*?)<\/tg-button>/g)].map((button) => ({
      text: unescape(button[2]),
      callback_data: unescape(/data="([^"]*)"/.exec(button[1])?.[1] ?? ""),
      ...(/style="primary"/.test(button[1]) ? { style: "primary" } : {}),
      ...(/style="link"/.test(button[1]) ? { style: "link" } : {}),
    }));
  const rows = [...html.matchAll(/<tg-button-row[^>]*>([^]*?)<\/tg-button-row>|<td>([^]*?)<\/td>/g)].map((row) =>
    keyboard(row[1] ?? row[2]),
  );
  const text = unescape(
    html
      .replace(/<td>([^]*?)<\/td>/g, (_cell, content) => {
        const buttons = [...content.matchAll(/<tg-button\b[^>]*>([^]*?)<\/tg-button>/g)].map((b) => `[${b[1]}]`).join(" ");
        // Опис клітинки стоїть після кнопки через <br>.
        const note = content.replace(/<tg-button\b[^>]*>[^]*?<\/tg-button>/g, "").replace(/<br\s*\/?>/g, "\n");
        return `\n${buttons}\n${note}\n`;
      })
      .replace(/<tg-button-row[^>]*>([^]*?)<\/tg-button-row>/g, (_row, buttons) =>
        `\n${[...buttons.matchAll(/<tg-button\b[^>]*>([^]*?)<\/tg-button>/g)].map((b) => `[${b[1]}]`).join(" ")}\n`)
      .replace(/<img[^>]*>/g, "")
      // Посилання на людину лишається тегом: тест перевіряє, що картку відкриває тег автора.
      .replace(/<(?!\/?a\b)[^>]+>/g, "\n"),
  )
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean)
    .join("\n");
  return { ...body, text, reply_markup: { inline_keyboard: rows }, poster: /<img /.test(html) };
}

const unescape = (text) => text.replaceAll("&lt;", "<").replaceAll("&gt;", ">").replaceAll("&quot;", '"').replaceAll("&amp;", "&");

function send(res, status, payload) {
  const text = JSON.stringify(payload);
  res.writeHead(status, { "content-type": "application/json", "content-length": Buffer.byteLength(text) });
  res.end(text);
}

const chat = () => ({ id: chatId, type: "supergroup" });
const sent = (body) => ({ message_id: ++messageId, chat: chat(), date: 0, text: body.text ?? body.caption });

function getUpdates(res, body) {
  const offset = Number(body.offset ?? 0);
  updates = updates.filter((u) => u.update_id >= offset);
  const ready = () => updates.length > 0;
  const answer = () => send(res, 200, { ok: true, result: updates });
  if (ready()) return answer();
  const timer = setTimeout(() => {
    waiters = waiters.filter((w) => w !== wake);
    answer();
  }, POLL_HOLD_MS);
  const wake = () => {
    clearTimeout(timer);
    answer();
  };
  waiters.push(wake);
}

function telegram(res, method, body) {
  switch (method) {
    case "getUpdates":
      return getUpdates(res, body);
    case "sendMessage":
    case "sendRichMessage":
    case "sendPhoto":
      return send(res, 200, { ok: true, result: sent(body) });
    case "editMessageText":
    case "editMessageCaption":
    case "editMessageReplyMarkup":
      return send(res, 200, { ok: true, result: { message_id: Number(body.message_id), chat: chat(), date: 0, text: body.text ?? body.caption } });
    case "getMe":
      return send(res, 200, { ok: true, result: BOT });
    case "setMyCommands":
      menus.push(body.commands);
      return send(res, 200, { ok: true, result: true });
    case "answerCallbackQuery":
      return send(res, 200, { ok: true, result: true });
    default:
      return send(res, 404, { ok: false, error_code: 404, description: `Not Found: ${method}` });
  }
}

/** Кладе update у чергу й будить getUpdates, що чекає. */
function enqueue(update) {
  lastUpdate = update;
  updates = [...updates.filter((u) => u.update_id !== update.update_id), update];
  const wake = waiters;
  waiters = [];
  wake.forEach((w) => w());
}

function say({ user_id, name = "E2E User", text, reply_to, chat_id, is_bot = false }) {
  const where = chat_id ? { id: Number(chat_id), type: "supergroup" } : chat();
  enqueue({
    update_id: ++updateId,
    message: {
      message_id: ++messageId,
      from: { id: Number(user_id), is_bot, first_name: name },
      chat: where,
      date: 0,
      text,
      ...(reply_to ? { reply_to_message: { message_id: Number(reply_to), chat: where, date: 0 } } : {}),
    },
  });
}

function press({ user_id, name = "E2E User", message_id, data }) {
  enqueue({
    update_id: ++updateId,
    callback_query: {
      id: String(updateId),
      from: { id: Number(user_id), is_bot: false, first_name: name },
      message: { message_id: Number(message_id), chat: chat(), date: 0 },
      data,
    },
  });
}

createServer((req, res) => {
  const chunks = [];
  req.on("data", (chunk) => chunks.push(chunk));
  req.on("end", () => {
    const path = new URL(req.url ?? "/", "http://fake").pathname;
    let body = {};
    try {
      const raw = Buffer.concat(chunks);
      const type = String(req.headers["content-type"] ?? "");
      body = type.startsWith("multipart/form-data") ? multipart(raw, type) : chunks.length > 0 ? JSON.parse(raw.toString("utf8")) : {};
    } catch {
      return send(res, 400, { ok: false, error_code: 400, description: "Bad Request: invalid JSON" });
    }
    if (path === "/__requests") {
      if (req.method === "DELETE") {
        requests = [];
        updates = [];
        return send(res, 200, { ok: true });
      }
      return send(res, 200, { requests });
    }
    if (path === "/__menu") return send(res, 200, { registrations: menus });
    if (path === "/__fail") {
      if (req.method === "POST") failure = body;
      if (req.method === "DELETE") {
        failure = { methods: [] };
        refused = [];
      }
      return send(res, 200, { refused });
    }
    if (path === "/__redeliver" && req.method === "POST") {
      if (lastUpdate) enqueue(lastUpdate);
      return send(res, 200, { ok: true });
    }
    if (path === "/__press" && req.method === "POST") {
      press(body);
      return send(res, 200, { ok: true });
    }
    if (path === "/__say" && req.method === "POST") {
      say(body);
      return send(res, 200, { ok: true });
    }
    const match = /^\/bot([^/]+)\/([A-Za-z]+)$/.exec(path);
    if (!match) return send(res, 404, { ok: false, error_code: 404, description: "Not Found" });
    if (match[1] !== token) return send(res, 401, { ok: false, error_code: 401, description: "Unauthorized" });
    if (body.rich_message) body = flattenRich(body);
    if (failure.methods.includes(match[2])) {
      refused.push({ method: match[2], body });
      if (failure.drop) return req.socket.destroy();
      return send(res, failure.status, { ok: false, error_code: failure.status, description: "Fake Telegram failure" });
    }
    // message_id — id надісланого повідомлення: кнопку під ним тест натискає саме з ним.
    const call = { method: match[2], body, message_id: /^send/.test(match[2]) ? messageId + 1 : Number(body.message_id) };
    if (match[2] !== "getUpdates") requests.push(call);
    return telegram(res, match[2], body);
  });
// Простій не закриває з'єднання (типово ~6 с): інакше клієнт бере його саме тоді, коли фейк рве, — «other side closed».
}).listen(port, "0.0.0.0", () => console.log(`fake telegram on :${port}`)).keepAliveTimeout = 0;
