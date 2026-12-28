// Фейковий Jellyfin для E2E: POST /Library/Refresh з ключем API (інакше 401).
//   GET /Sessions з тим самим ключем → ніхто нічого не дивиться
//   POST /Items/RemoteSearch/Movie і /Series з тим самим ключем → каталог назв (як TMDB через Jellyfin):
//     SearchInfo.Name — пошук мовою запиту, SearchInfo.ProviderIds.Tmdb — той самий твір іншою мовою
//   POST /__titles → {query, id, title, poster_path, names, release_date, seasons}: твір на такий пошук ;
//                    {query, status}: помилка. seasons → це серіал (без ProductionYear, лише PremiereDate)
//   GET /Items?IncludeItemTypes=…&StartIndex&Limit з тим самим ключем → предмети з /__items (Id, Type, SeriesId, ProviderIds, MediaSources[].Path)
//   GET /Users → один користувач tv; GET /Shows/<id>/Episodes → перша серія серіалу
//   POST /Items/<id>/PlaybackInfo?UserId=… → без AudioStreamIndex: DefaultAudioStreamIndex 1, DirectPlay; з ним — відповідь за playback предмета
//   POST /__items → {id, type: Movie|Episode|Series, seriesId, tmdb, source, playback: {reasons: [коди]}}: предмет Jellyfin; reasons порожні чи нема — без перекодування
//   GET /__requests → кількість оновлень {refreshes}, запитів сесій {sessions} і пошуків {searches: [{kind, name, language, tmdb}]}
import { createServer } from "node:http";

const apiKey = process.env.FAKE_JELLYFIN_API_KEY ?? "";
const port = Number(process.env.PORT ?? "8096");
let refreshes = 0;
let sessions = 0;
const titles = [];
const searches = [];
const items = [];
const playbackInfos = [];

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
    if (req.url === "/__requests") return send(res, 200, { refreshes, sessions, searches, playbackInfos });
    if (req.url === "/__items" && req.method === "POST") {
      items.push(JSON.parse(Buffer.concat(chunks).toString("utf8")));
      return send(res, 200, { ok: true });
    }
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
    const url = new URL(req.url ?? "/", "http://fake");
    if (req.method === "GET" && url.pathname === "/Items") {
      if (!authorized) return send(res, 401, {});
      const types = (url.searchParams.get("IncludeItemTypes") ?? "").split(",");
      const start = Number(url.searchParams.get("StartIndex") ?? "0");
      const limit = Number(url.searchParams.get("Limit") ?? "100");
      const found = items.filter((i) => types.includes(i.type)).slice(start, start + limit);
      return send(res, 200, {
        Items: found.map((i) => ({
          Id: i.id,
          Type: i.type,
          SeriesId: i.seriesId ?? null,
          ProviderIds: i.tmdb ? { Tmdb: String(i.tmdb) } : {},
          MediaSources: i.source ? [{ Path: i.source }] : [],
        })),
      });
    }
    if (req.method === "GET" && url.pathname === "/Users") {
      if (!authorized) return send(res, 401, {});
      return send(res, 200, [{ Id: "user-tv", Name: "tv" }]);
    }
    const episodes = /^\/Shows\/([^/]+)\/Episodes$/.exec(url.pathname);
    if (req.method === "GET" && episodes) {
      if (!authorized) return send(res, 401, {});
      const first = items.find((i) => i.type === "Episode" && i.seriesId === episodes[1]);
      return send(res, 200, { Items: first ? [{ Id: first.id }] : [] });
    }
    const info = /^\/Items\/([^/]+)\/PlaybackInfo$/.exec(url.pathname);
    if (req.method === "POST" && info) {
      if (!authorized) return send(res, 401, {});
      const item = items.find((i) => i.id === info[1]);
      if (!item) return send(res, 404, {});
      const body = JSON.parse(Buffer.concat(chunks).toString("utf8"));
      playbackInfos.push({
        id: item.id,
        userId: url.searchParams.get("UserId"),
        audioStreamIndex: body.AudioStreamIndex ?? null,
        profile: Boolean(body.DeviceProfile?.DirectPlayProfiles),
      });
      if (body.AudioStreamIndex === undefined) {
        return send(res, 200, { MediaSources: [{ DefaultAudioStreamIndex: 1, SupportsDirectPlay: true, SupportsDirectStream: true }] });
      }
      const reasons = item.playback?.reasons ?? [];
      if (reasons.length === 0) return send(res, 200, { MediaSources: [{ SupportsDirectPlay: true, SupportsDirectStream: true }] });
      return send(res, 200, {
        MediaSources: [{
          SupportsDirectPlay: false,
          SupportsDirectStream: false,
          TranscodingUrl: `/videos/${item.id}/master.m3u8?MediaSourceId=x&TranscodeReasons=${reasons.join(",")}`,
        }],
      });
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
// Простій не закриває з'єднання (типово ~6 с): інакше клієнт бере його саме тоді, коли фейк рве, — «other side closed».
}).listen(port, "0.0.0.0", () => console.log(`fake jellyfin on :${port}`)).keepAliveTimeout = 0;
