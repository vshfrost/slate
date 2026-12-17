// Фейковий Prowlarr для E2E: GET /api/v1/search з ключем у заголовку X-Api-Key (інакше 401).
//   POST /__releases  → {query, releases}: що віддати на запит; {query, status}: відповісти помилкою
//   GET  /<n>/download?apikey=…&link=<id> → .torrent роздачі <id> (без ключа 401)
//   POST /__torrents  → {link, name}: топік оновився — .torrent <link> тепер з іншим вмістом
//   GET  /__requests  → прийняті пошуки [{query, categories, type, key}]; DELETE — очистити журнал
import { createServer } from "node:http";

const apiKey = process.env.FAKE_PROWLARR_API_KEY ?? "";
const port = Number(process.env.PORT ?? "9696");

/** @type {Map<string, {releases?: unknown[], status?: number}>} */
const answers = new Map();
let requests = [];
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
    if (url.pathname.endsWith("/download")) {
      if (url.searchParams.get("apikey") !== apiKey) return send(res, 401, {});
      const link = url.searchParams.get("link");
      const name = torrents.get(link) ?? `${link}.mkv`;
      res.writeHead(200, { "content-type": "application/x-bittorrent" });
      return res.end(`d8:announce3:url4:infod6:lengthi1e4:name${Buffer.byteLength(name)}:${name}ee`);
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
}).listen(port, "0.0.0.0", () => console.log(`fake prowlarr on :${port}`));
