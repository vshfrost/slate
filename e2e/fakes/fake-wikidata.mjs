// Фейковий Wikidata Query Service для E2E (без ключа): тривалість фільму за IMDb-id.
//   POST /__titles   → {id, runtime}: фільм з IMDb-id "tt<id>" (як віддає фейковий Jellyfin) і тривалістю в хвилинах
//                      {id, silent: true}: на цей фільм не відповідати (запит висить, поки клієнт не кине)
//   GET  /__requests → прийняті запити про тривалість [{imdb, userAgent}]; DELETE — очистити журнал
//   GET  /sparql?query=…&format=json → SPARQL-відповідь {results: {bindings: [{d: {value}}]}}
import { createServer } from "node:http";

const port = Number(process.env.PORT ?? "8088");

const titles = [];
let requests = [];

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
    if (url.pathname === "/__titles" && req.method === "POST") {
      titles.push(JSON.parse(Buffer.concat(chunks).toString("utf8")));
      return send(res, 200, { ok: true });
    }
    if (url.pathname !== "/sparql") return send(res, 404, {});
    const query = url.searchParams.get("query") ?? "";
    const imdb = /wdt:P345\s+"(tt\d+)"/.exec(query)?.[1];
    // Мова оригіналу (P364) — окремий запит: журнал `requests` — про тривалість; мови фейк не знає.
    if (query.includes("wdt:P364")) return send(res, 200, { results: { bindings: [] } });
    // Жанри (P136) для картки борди: теж не тривалість, журнал їх не рахує; жанрів фейк не знає.
    if (query.includes("wdt:P136")) return send(res, 200, { results: { bindings: [] } });
    requests.push({ imdb, userAgent: req.headers["user-agent"] ?? "" });
    const found = titles.findLast((t) => `tt${t.id}` === imdb);
    if (found?.silent) return; // не відповідаємо: клієнт кине за своїм таймаутом
    const bindings = found?.runtime ? [{ d: { type: "literal", value: String(found.runtime) } }] : [];
    return send(res, 200, { results: { bindings } });
  });
// Простій не закриває з'єднання (типово ~6 с): інакше клієнт бере його саме тоді, коли фейк рве, — «other side closed».
}).listen(port, "0.0.0.0", () => console.log(`fake wikidata on :${port}`)).keepAliveTimeout = 0;
