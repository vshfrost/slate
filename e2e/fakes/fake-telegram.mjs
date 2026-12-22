// Фейковий Telegram Bot API для E2E slate: читач чату (справжній notificator або `bootstrap.telegram` slate) опитує
// його (getUpdates), а відповіді йдуть у нього ж.
//   POST /bot<токен>/<метод>  → відповідь у форматі Telegram; токен звіряється з FAKE_TELEGRAM_TOKEN (інакше 401)
//   POST /__say               → людина пише в чат: {user_id, name?, text, reply_to?} → update `message` у черзі getUpdates
//   POST /__press             → людина тисне кнопку: {user_id, message_id, data} → update `callback_query`
//   GET  /__requests          → прийняті виклики (крім getUpdates) [{method, body}] у порядку надходження
//   DELETE /__requests        → очистити журнал і чергу update-ів
// Чат один: FAKE_TELEGRAM_CHAT_ID (бот слухає лише свій чат).
import { createServer } from "node:http";

const token = process.env.FAKE_TELEGRAM_TOKEN ?? "";
const chatId = Number(process.env.FAKE_TELEGRAM_CHAT_ID ?? "0");
const port = Number(process.env.PORT ?? "8081");
const POLL_HOLD_MS = 1500;

/** @type {{method: string, body: any}[]} */
let requests = [];
/** @type {{update_id: number, message: any}[]} */
let updates = [];
let updateId = 1000;
let messageId = 100;
/** @type {(() => void)[]} */
let waiters = [];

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
    case "sendPhoto":
      return send(res, 200, { ok: true, result: sent(body) });
    case "editMessageText":
    case "editMessageCaption":
    case "editMessageReplyMarkup":
      return send(res, 200, { ok: true, result: { message_id: Number(body.message_id), chat: chat(), date: 0, text: body.text ?? body.caption } });
    case "answerCallbackQuery":
    case "setMyCommands":
      return send(res, 200, { ok: true, result: true });
    default:
      return send(res, 404, { ok: false, error_code: 404, description: `Not Found: ${method}` });
  }
}

function say({ user_id, name = "E2E User", text, reply_to }) {
  updates.push({
    update_id: ++updateId,
    message: {
      message_id: ++messageId,
      from: { id: Number(user_id), is_bot: false, first_name: name },
      chat: chat(),
      date: 0,
      text,
      ...(reply_to ? { reply_to_message: { message_id: Number(reply_to), chat: chat(), date: 0 } } : {}),
    },
  });
  const wake = waiters;
  waiters = [];
  wake.forEach((w) => w());
}

function press({ user_id, message_id, data }) {
  updates.push({
    update_id: ++updateId,
    callback_query: {
      id: String(updateId),
      from: { id: Number(user_id), is_bot: false, first_name: "E2E User" },
      message: { message_id: Number(message_id), chat: chat(), date: 0 },
      data,
    },
  });
  const wake = waiters;
  waiters = [];
  wake.forEach((w) => w());
}

createServer((req, res) => {
  const chunks = [];
  req.on("data", (chunk) => chunks.push(chunk));
  req.on("end", () => {
    const path = new URL(req.url ?? "/", "http://fake").pathname;
    let body = {};
    try {
      body = chunks.length > 0 ? JSON.parse(Buffer.concat(chunks).toString("utf8")) : {};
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
    // message_id — id надісланого повідомлення: кнопку під ним тест натискає саме з ним.
    const call = { method: match[2], body, message_id: /^send/.test(match[2]) ? messageId + 1 : Number(body.message_id) };
    if (match[2] !== "getUpdates") requests.push(call);
    return telegram(res, match[2], body);
  });
}).listen(port, "0.0.0.0", () => console.log(`fake telegram on :${port}`));
