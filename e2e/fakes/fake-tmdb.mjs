// Фейковий TMDB API v3 для E2E: пошук, тривалість фільму й сезони серіалу; api_key звіряється (інакше 401).
//   POST /__titles    → {query, language, id, title, poster_path, runtime, names, release_date}: фільм на такий пошук;
//                       names — назви за мовою ({"uk-UA": …}); {query, status}: помилка;
//                       seasons ([{season_number, episode_count}]) — тоді це серіал
//   GET  /__requests  → прийняті пошуки [{query, language, year}]; DELETE — очистити журнал
import { createServer } from "node:http";

const apiKey = process.env.FAKE_TMDB_API_KEY ?? "";
const port = Number(process.env.PORT ?? "8083");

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
    if (url.searchParams.get("api_key") !== apiKey) return send(res, 401, {});
    if (url.pathname === "/3/search/multi") {
      const query = url.searchParams.get("query");
      const language = url.searchParams.get("language");
      requests.push({ query, language, year: url.searchParams.get("year") });
      const found = titles.find((t) => t.query === query);
      if (found?.status) return send(res, found.status, {});
      const results = found
        ? [{
            id: found.id, media_type: found.seasons ? "tv" : "movie",
            title: found.title, name: found.title, poster_path: found.poster_path,
          }]
        : [];
      return send(res, 200, { results });
    }
    const movie = /^\/3\/movie\/(\d+)$/.exec(url.pathname);
    if (movie) {
      const found = titles.find((t) => t.id === Number(movie[1]));
      const title = found?.names?.[url.searchParams.get("language")] ?? found?.title;
      const details = found && { runtime: found.runtime, title, release_date: found.release_date };
      return send(res, found ? 200 : 404, details ?? {});
    }
    const show = /^\/3\/tv\/(\d+)$/.exec(url.pathname);
    if (show) {
      const found = titles.find((t) => t.id === Number(show[1]) && t.seasons);
      const name = found?.names?.[url.searchParams.get("language")] ?? found?.title;
      const details = found && {
        name, first_air_date: found.release_date, seasons: found.seasons, episode_run_time: [found.runtime],
      };
      return send(res, found ? 200 : 404, details ?? {});
    }
    return send(res, 404, {});
  });
}).listen(port, "0.0.0.0", () => console.log(`fake tmdb on :${port}`));
