// Фейковий qBittorrent WebAPI для E2E: вхід з паролем FAKE_QBIT_PASSWORD і список торентів.
//   POST /__torrents  → {hash, progress}: такий торент є у qBittorrent
//   GET  /__requests  → шляхи прийнятих викликів; DELETE — очистити журнал і торенти
import { createServer } from "node:http";

const password = process.env.FAKE_QBIT_PASSWORD ?? "";
const port = Number(process.env.PORT ?? "8091");

let torrents = [];
let requests = [];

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
      if (req.method === "DELETE") [requests, torrents] = [[], []];
      return json(200, { requests });
    }
    if (path === "/__torrents") {
      torrents.push(JSON.parse(body));
      return json(200, { ok: true });
    }
    requests.push(path);
    if (path === "/api/v2/auth/login") {
      if (new URLSearchParams(body).get("password") !== password) return res.writeHead(200).end("Fails.");
      return res.writeHead(200, { "set-cookie": "SID=e2e; HttpOnly; path=/" }).end("Ok.");
    }
    if (path === "/api/v2/torrents/info" && req.headers.cookie === "SID=e2e") return json(200, torrents);
    return json(403, {});
  });
}).listen(port, "0.0.0.0", () => console.log(`fake qbittorrent on :${port}`));
