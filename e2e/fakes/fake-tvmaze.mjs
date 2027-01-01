// Фейковий TVmaze API для E2E (без ключа): серіали за IMDb-id, сезони й тривалість серії.
//   POST /__titles   → {id, runtime, seasons: [{season_number, episode_count}]}: серіал з IMDb-id "tt<id>" (як віддає фейковий Jellyfin);
//                      season_number 0 (спецвипуски) у сезони не потрапляє; episode_count відсутній → сезон анонсовано;
//                      premiere_date (YYYY-MM-DD) — необов'язкова дата виходу сезону
//   GET  /__requests → прийняті запити [{path}]; DELETE — очистити журнал
import { createServer } from "node:http";

const port = Number(process.env.PORT ?? "8087");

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
    requests.push({ path: `${url.pathname}${url.search}` });
    if (url.pathname === "/lookup/shows") {
      const imdb = url.searchParams.get("imdb");
      const found = titles.findLast((t) => `tt${t.id}` === imdb);
      return found
        ? send(res, 200, { id: found.id, runtime: null, averageRuntime: found.runtime || null })
        : send(res, 404, {});
    }
    const seasons = /^\/shows\/(\d+)\/seasons$/.exec(url.pathname);
    if (seasons) {
      const found = titles.findLast((t) => t.id === Number(seasons[1]));
      if (!found) return send(res, 404, {});
      return send(
        res,
        200,
        (found.seasons ?? [])
          .filter((s) => s.season_number > 0)
          .map((s) => ({ number: s.season_number, episodeOrder: s.episode_count ?? null, premiereDate: s.premiere_date ?? null })),
      );
    }
    return send(res, 404, {});
  });
// Простій не закриває з'єднання (типово ~6 с): інакше клієнт бере його саме тоді, коли фейк рве, — «other side closed».
}).listen(port, "0.0.0.0", () => console.log(`fake tvmaze on :${port}`)).keepAliveTimeout = 0;
