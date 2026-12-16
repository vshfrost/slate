// Фейковий Jellyfin для E2E: POST /Library/Refresh з ключем API (інакше 401).
//   GET /__requests → кількість прийнятих оновлень {refreshes}
import { createServer } from "node:http";

const apiKey = process.env.FAKE_JELLYFIN_API_KEY ?? "";
const port = Number(process.env.PORT ?? "8096");
let refreshes = 0;

function send(res, status, payload) {
  res.writeHead(status, { "content-type": "application/json" });
  res.end(payload === undefined ? "" : JSON.stringify(payload));
}

createServer((req, res) => {
  req.resume();
  req.on("end", () => {
    if (req.url === "/__requests") return send(res, 200, { refreshes });
    if (req.method !== "POST" || req.url !== "/Library/Refresh") return send(res, 404, {});
    if (req.headers.authorization !== `MediaBrowser Token="${apiKey}"`) return send(res, 401, {});
    refreshes += 1;
    return send(res, 204);
  });
}).listen(port, "0.0.0.0", () => console.log(`fake jellyfin on :${port}`));
