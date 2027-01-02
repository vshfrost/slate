// Фейковий Prowlarr для E2E: GET /api/v1/search з ключем у заголовку X-Api-Key (інакше 401).
//   POST /__releases  → {query, releases}: що віддати на запит; {query, status}: відповісти помилкою
//   GET  /<n>/download?apikey=…&link=<id> → .torrent роздачі <id> (без ключа 401)
//   POST /__torrents  → {link, name}: топік оновився — .torrent <link> тепер з іншим вмістом
//   POST /__indexers  → {indexers, statuses}: що віддають /api/v1/indexer і /api/v1/indexerstatus; POST /__down → {down}: Prowlarr мовчить (503)
//   GET  /api/v1/indexer, /indexer/<id>, /indexerstatus; POST /api/v1/indexer/test (тіло = відповідь /indexer/<id>, 200 {}); GET /__tested → прийняті тіла
//   GET  /__requests  → прийняті пошуки [{query, categories, type, key}]; DELETE — очистити журнал
// Веб-інтерфейс із входом за формою (Prowlarr з борди, docs/prowlarr-board.md):
//   POST /login (username, password з FAKE_PROWLARR_USER/PASSWORD) → 302 і кукі ProwlarrAuth; без неї сторінки → 302 /login
//   GET  /__web  → запити сторінок [{method, path, cookie, authorization, body}]; DELETE — очистити
import { createServer } from "node:http";

const apiKey = process.env.FAKE_PROWLARR_API_KEY ?? "";
const port = Number(process.env.PORT ?? "9696");
const webUser = process.env.FAKE_PROWLARR_USER ?? "";
const webPassword = process.env.FAKE_PROWLARR_PASSWORD ?? "";
const SESSION = "e2e-prowlarr-session";
let web = [];

/** @type {Map<string, {releases?: unknown[], status?: number}>} */
const answers = new Map();
let requests = [];
let indexers = [];
let statuses = [];
let down = false;
let tested = [];
/** @type {Map<string, string>} */
const torrents = new Map();

function send(res, status, payload) {
  res.writeHead(status, { "content-type": "application/json" });
  res.end(JSON.stringify(payload));
}

createServer((req, res) => {
  const chunks = [];
  req.on("data", (chunk) => chunks.push(chunk));
  req.on("end", () => {
    const url = new URL(req.url ?? "/", "http://fake");
    if (url.pathname === "/__requests") {
      if (req.method === "DELETE") requests = [];
      return send(res, 200, { requests });
    }
    if (url.pathname === "/__releases" && req.method === "POST") {
      const { query, ...answer } = JSON.parse(Buffer.concat(chunks).toString("utf8"));
      answers.set(query, answer);
      return send(res, 200, { ok: true });
    }
    if (url.pathname === "/__torrents" && req.method === "POST") {
      const { link, name } = JSON.parse(Buffer.concat(chunks).toString("utf8"));
      torrents.set(link, name);
      return send(res, 200, { ok: true });
    }
    if (url.pathname === "/__indexers" && req.method === "POST") {
      ({ indexers = [], statuses = [] } = JSON.parse(Buffer.concat(chunks).toString("utf8")));
      tested = [];
      return send(res, 200, { ok: true });
    }
    if (url.pathname === "/__down" && req.method === "POST") {
      ({ down } = JSON.parse(Buffer.concat(chunks).toString("utf8")));
      return send(res, 200, { ok: true });
    }
    if (url.pathname === "/__tested") return send(res, 200, { tested });
    if (url.pathname.endsWith("/download")) {
      if (url.searchParams.get("apikey") !== apiKey) return send(res, 401, {});
      const link = url.searchParams.get("link");
      const name = torrents.get(link) ?? `${link}.mkv`;
      res.writeHead(200, { "content-type": "application/x-bittorrent" });
      return res.end(`d8:announce3:url4:infod6:lengthi1e4:name${Buffer.byteLength(name)}:${name}ee`);
    }
    if (url.pathname === "/__web") {
      if (req.method === "DELETE") web = [];
      return send(res, 200, { requests: web });
    }
    if (url.pathname === "/login" && req.method === "POST") {
      const form = new URLSearchParams(Buffer.concat(chunks).toString("utf8"));
      const ok = form.get("username") === webUser && form.get("password") === webPassword && webUser !== "";
      res.writeHead(ok ? 302 : 200, ok ? { location: "/", "set-cookie": `ProwlarrAuth=${SESSION}; path=/; httponly` } : {});
      return res.end();
    }
    if (!url.pathname.startsWith("/api/")) {
      const cookie = req.headers.cookie ?? "";
      web.push({
        method: req.method,
        path: url.pathname,
        cookie,
        authorization: req.headers.authorization ?? null,
        body: Buffer.concat(chunks).toString("utf8"),
      });
      if (!cookie.includes(`ProwlarrAuth=${SESSION}`)) {
        res.writeHead(302, { location: "/login" });
        return res.end();
      }
      res.writeHead(200, { "content-type": "text/html", "set-cookie": "ProwlarrAuth=refreshed; path=/" });
      return res.end("<html><title>Prowlarr</title></html>");
    }
    if (url.pathname.startsWith("/api/v1/indexer")) {
      if (req.headers["x-api-key"] !== apiKey) return send(res, 401, {});
      if (down) return send(res, 503, {});
      if (url.pathname === "/api/v1/indexer" && req.method === "GET") return send(res, 200, indexers);
      if (url.pathname === "/api/v1/indexerstatus") return send(res, 200, statuses);
      if (url.pathname === "/api/v1/indexer/test" && req.method === "POST") {
        tested.push(JSON.parse(Buffer.concat(chunks).toString("utf8")));
        return send(res, 200, {});
      }
      const found = indexers.find((item) => `/api/v1/indexer/${item.id}` === url.pathname);
      return found ? send(res, 200, found) : send(res, 404, {});
    }
    if (url.pathname !== "/api/v1/search") return send(res, 404, {});
    const query = url.searchParams.get("query") ?? "";
    requests.push({
      query,
      categories: url.searchParams.getAll("categories"),
      type: url.searchParams.get("type"),
      key: req.headers["x-api-key"] === apiKey,
    });
    if (req.headers["x-api-key"] !== apiKey) return send(res, 401, {});
    const answer = answers.get(query) ?? { releases: [] };
    return answer.status ? send(res, answer.status, {}) : send(res, 200, answer.releases);
  });
// Простій не закриває з'єднання (типово ~6 с): інакше клієнт бере його саме тоді, коли фейк рве, — «other side closed».
}).listen(port, "0.0.0.0", () => console.log(`fake prowlarr on :${port}`)).keepAliveTimeout = 0;
