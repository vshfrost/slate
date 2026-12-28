// Фейковий qBittorrent WebAPI для E2E: вхід з паролем FAKE_QBIT_PASSWORD, список, додавання й видалення й зупинка торентів.
//   POST /__torrents  → {hash, progress, …}: такий торент є у qBittorrent (наявний — оновлюється)
//   GET  /__requests  → шляхи прийнятих викликів, поля додавань і видалень; DELETE — очистити все
// Веб-інтерфейс для борди (docs/qbittorrent-board.md): GET / → сторінка з кукі, яку браузеру не віддають; пауза, продовження
// й ліміт швидкості → 200.
//   GET  /__web  → запити веб-інтерфейсу [{method, path, cookie, authorization, body}]; DELETE — очистити
import { createServer } from "node:http";

const password = process.env.FAKE_QBIT_PASSWORD ?? "";
const port = Number(process.env.PORT ?? "8091");

let torrents = [];
let requests = [];
let added = [];
let deleted = [];
let stopped = [];
let web = [];

function upsert(torrent) {
  const found = torrents.find((t) => t.hash === torrent.hash);
  if (found) Object.assign(found, torrent);
  else torrents.push(torrent);
}

createServer((req, res) => {
  const chunks = [];
  req.on("data", (chunk) => chunks.push(chunk));
  req.on("end", () => {
    const path = new URL(req.url ?? "/", "http://fake").pathname;
    const body = Buffer.concat(chunks).toString("utf8");
    const json = (status, payload) => {
      res.writeHead(status, { "content-type": "application/json" });
      res.end(JSON.stringify(payload));
    };
    if (path === "/__requests") {
      if (req.method === "DELETE") [requests, torrents, added, deleted, stopped] = [[], [], [], [], []];
      return json(200, { requests, added, deleted, stopped });
    }
    if (path === "/__torrents") {
      upsert(JSON.parse(body));
      return json(200, { ok: true });
    }
    if (path === "/__web") {
      if (req.method === "DELETE") web = [];
      return json(200, { requests: web });
    }
    requests.push(path);
    web.push({ method: req.method, path, cookie: req.headers.cookie ?? "", authorization: req.headers.authorization ?? null, body });
    if (path === "/api/v2/auth/login") {
      if (new URLSearchParams(body).get("password") !== password) return res.writeHead(200).end("Fails.");
      return res.writeHead(200, { "set-cookie": "SID=e2e; HttpOnly; path=/" }).end("Ok.");
    }
    if (req.headers.cookie !== "SID=e2e") return json(403, {});
    const form = Object.fromEntries(new URLSearchParams(body));
    if (path === "/") {
      res.writeHead(200, { "content-type": "text/html", "set-cookie": "SID=refreshed; path=/" });
      return res.end("<html><title>qBittorrent</title></html>");
    }
    if (["/api/v2/torrents/pause", "/api/v2/torrents/resume", "/api/v2/transfer/setDownloadLimit"].includes(path)) {
      return res.writeHead(200).end();
    }
    if (path === "/api/v2/torrents/info") return json(200, torrents);
    if (path === "/api/v2/sync/maindata") return json(200, { server_state: { free_space_on_disk: 500 * 1024 ** 3 } });
    if (path === "/api/v2/torrents/pieceStates") return json(200, [2, 2, 0, 2]);
    if (path === "/api/v2/torrents/createCategory") return res.writeHead(200).end();
    if (path === "/api/v2/torrents/add") {
      added.push(form);
      const hash = /urn:btih:([0-9a-f]{40})/i.exec(form.urls ?? "")?.[1];
      if (!hash) return res.writeHead(200).end("Fails.");
      upsert({ hash, name: form.rename, category: form.category, progress: 0, size: 1024 ** 3, amount_left: 1024 ** 3, dlspeed: 0, eta: 8640000 });
      return res.writeHead(200).end("Ok.");
    }
    if (path === "/api/v2/torrents/stop") {
      stopped.push(form.hashes);
      return res.writeHead(200).end();
    }
    if (path === "/api/v2/torrents/delete") {
      deleted.push(form);
      torrents = torrents.filter((t) => t.hash !== form.hashes);
      return res.writeHead(200).end();
    }
    return json(404, {});
  });
// Простій не закриває з'єднання (типово ~6 с): інакше клієнт бере його саме тоді, коли фейк рве, — «other side closed».
}).listen(port, "0.0.0.0", () => console.log(`fake qbittorrent on :${port}`)).keepAliveTimeout = 0;
