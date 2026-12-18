// Фейковий Jellyfin для E2E: POST /Library/Refresh з ключем API (інакше 401).
//   GET /Sessions з тим самим ключем → ніхто нічого не дивиться
//   POST /Items/RemoteSearch/Movie і /Series з тим самим ключем → каталог назв (як TMDB через Jellyfin):
//     SearchInfo.Name — пошук мовою запиту, SearchInfo.ProviderIds.Tmdb — той самий твір іншою мовою
//   POST /__titles → {query, id, title, poster_path, names, release_date, seasons}: твір на такий пошук (як у fake-tmdb);
//                    {query, status}: помилка. seasons → це серіал (без ProductionYear, лише PremiereDate)
//   GET /__requests → кількість оновлень {refreshes}, запитів сесій {sessions} і пошуків {searches: [{kind, name, language, tmdb}]}
import { createServer } from "node:http";

const apiKey = process.env.FAKE_JELLYFIN_API_KEY ?? "";
const port = Number(process.env.PORT ?? "8096");
let refreshes = 0;
let sessions = 0;
const titles = [];
const searches = [];

function send(res, status, payload) {
  res.writeHead(status, { "content-type": "application/json" });
  res.end(payload === undefined ? "" : JSON.stringify(payload));
}

const languages = { uk: "uk-UA", en: "en-US" };

function remoteSearch(res, kind, body) {
  const { Name: name, MetadataLanguage: language, ProviderIds: ids } = body.SearchInfo ?? {};
  const tmdb = ids?.Tmdb ?? null;
  searches.push({ kind, name: name ?? null, language, tmdb });
  const isSeries = (t) => Boolean(t.seasons);
  const found = tmdb
    ? titles.findLast((t) => String(t.id) === tmdb && (isSeries(t) ? "Series" : "Movie") === kind)
    : titles.findLast((t) => t.query === name && (isSeries(t) ? "Series" : "Movie") === kind);
  if (found?.status) return send(res, found.status, {});
  if (!found) return send(res, 200, []);
  const date = found.release_date ? `${found.release_date}T00:00:00.0000000Z` : null;
  return send(res, 200, [{
    Name: tmdb ? (found.names?.[languages[language]] ?? found.title) : name,
    ProductionYear: isSeries(found) || !found.release_date ? null : Number(found.release_date.slice(0, 4)),
    PremiereDate: date,
    ImageUrl: found.poster_path ? `https://image.tmdb.org/t/p/original${found.poster_path}` : null,
    ProviderIds: { Tmdb: String(found.id), Imdb: `tt${found.id}` },
    SearchProviderName: "TheMovieDb",
  }]);
}

createServer((req, res) => {
  const chunks = [];
  req.on("data", (chunk) => chunks.push(chunk));
  req.on("end", () => {
    if (req.url === "/__requests") return send(res, 200, { refreshes, sessions, searches });
    if (req.url === "/__titles" && req.method === "POST") {
      titles.push(JSON.parse(Buffer.concat(chunks).toString("utf8")));
      return send(res, 200, { ok: true });
    }
    const authorized = req.headers.authorization === `MediaBrowser Token="${apiKey}"`;
    if (req.method === "GET" && req.url === "/Sessions") {
      if (!authorized) return send(res, 401, {});
      sessions += 1;
      return send(res, 200, [{ UserName: "tv" }]);
    }
    const remote = /^\/Items\/RemoteSearch\/(Movie|Series)$/.exec(req.url ?? "");
    if (req.method === "POST" && remote) {
      if (!authorized) return send(res, 401, {});
      return remoteSearch(res, remote[1], JSON.parse(Buffer.concat(chunks).toString("utf8")));
    }
    if (req.method !== "POST" || req.url !== "/Library/Refresh") return send(res, 404, {});
    if (!authorized) return send(res, 401, {});
    refreshes += 1;
    return send(res, 204);
  });
}).listen(port, "0.0.0.0", () => console.log(`fake jellyfin on :${port}`));
