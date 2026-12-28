// Фейковий TorrServer для E2E: POST /torrents (list, add, get, rem), POST /torrent/upload, GET /stream (&stat — файли, &preload).
// Будь-який торент має один файл — sample.mkv (2 с відео H.264 і українська доріжка AAC), потік віддається з Range.
//   POST /viewed (list, set) — позначки переглянутого
//   GET /__requests → виклики [{action, hash, title, save}]; DELETE — очистити журнал і торенти
//   POST /__files   → {hash, files: [{id, path, length}]}: файли цього торента замість sample.mkv
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { createServer } from "node:http";

const port = Number(process.env.PORT ?? "8090");
const sample = readFileSync(new URL("./sample.mkv", import.meta.url));

/** @type {Map<string, {hash: string, title: string}>} */
const torrents = new Map();
let requests = [];
/** @type {Map<string, unknown[]>} */
const files = new Map();
/** @type {Map<string, Set<number>>} */
const viewed = new Map();

function send(res, status, payload) {
  res.writeHead(status, { "content-type": "application/json" });
  res.end(payload === undefined ? "" : JSON.stringify(payload));
}

function stream(req, res) {
  const range = /^bytes=(\d+)-(\d*)$/.exec(req.headers.range ?? "");
  if (!range) {
    res.writeHead(200, { "content-length": sample.length, "accept-ranges": "bytes" });
    return res.end(sample);
  }
  const start = Number(range[1]);
  const end = Math.min(range[2] ? Number(range[2]) : sample.length - 1, sample.length - 1);
  if (start > end) {
    res.writeHead(416, { "content-range": `bytes */${sample.length}` });
    return res.end();
  }
  res.writeHead(206, {
    "content-length": end - start + 1,
    "content-range": `bytes ${start}-${end}/${sample.length}`,
    "accept-ranges": "bytes",
  });
  return res.end(sample.subarray(start, end + 1));
}

/** hash .torrent із фейкового Prowlarr: SHA-1 словника info, що стоїть у ньому останнім. */
function uploadedHash(body) {
  const start = body.indexOf("4:info") + "4:info".length;
  const end = body.indexOf("\r\n--", start) - 1;
  return createHash("sha1").update(body.subarray(start, end)).digest("hex");
}

createServer((req, res) => {
  const chunks = [];
  req.on("data", (chunk) => chunks.push(chunk));
  req.on("end", () => {
    const url = new URL(req.url ?? "/", "http://fake");
    const body = Buffer.concat(chunks);
    if (url.pathname === "/__requests") {
      if (req.method === "DELETE") {
        requests = [];
        torrents.clear();
        viewed.clear();
      }
      return send(res, 200, { requests });
    }
    if (url.pathname === "/__files") {
      const wanted = JSON.parse(body.toString("utf8"));
      files.set(wanted.hash, wanted.files);
      return send(res, 200, {});
    }
    if (url.pathname === "/stream" && url.searchParams.has("stat")) {
      const hash = url.searchParams.get("link") ?? "";
      if (!torrents.has(hash)) return send(res, 404, {});
      const action = url.searchParams.has("preload") ? "preload" : "stat";
      requests.push({ action, hash, title: "", save: url.searchParams.has("save") });
      const file_stats = files.get(hash) ?? [{ id: 1, path: "sample.mkv", length: sample.length }];
      return send(res, 200, { hash, file_stats });
    }
    if (url.pathname === "/stream") {
      return torrents.has(url.searchParams.get("link") ?? "") ? stream(req, res) : send(res, 404, {});
    }
    if (url.pathname === "/torrent/upload") {
      const hash = uploadedHash(body);
      const title = /name="title"\r\n\r\n([^\r]*)/.exec(body.toString("utf8"))?.[1] ?? "";
      torrents.set(hash, { hash, title });
      requests.push({ action: "upload", hash, title, save: body.includes('name="save"') });
      return send(res, 200, { hash, title });
    }
    if (url.pathname === "/viewed") {
      const { action, hash, file_index } = JSON.parse(body.toString("utf8"));
      const marks = viewed.get(hash) ?? new Set();
      if (action === "set") viewed.set(hash, marks.add(file_index));
      if (action === "list") return send(res, 200, [...marks].map((index) => ({ hash, file_index: index })));
      return send(res, 200);
    }
    if (url.pathname !== "/torrents") return send(res, 404, {});
    const { action, hash, link, title = "", save_to_db } = JSON.parse(body.toString("utf8"));
    if (action === "list") return send(res, 200, [...torrents.values()]);
    if (action === "get") {
      if (!torrents.has(hash)) return send(res, 404, {});
      requests.push({ action, hash, title: "", save: false });
      // байт за секунду: 48 Мбіт/с
      return send(res, 200, { ...torrents.get(hash), download_speed: 6_000_000 });
    }
    if (action === "set") {
      if (!torrents.has(hash)) return send(res, 404, {});
      torrents.set(hash, { hash, title });
      return send(res, 200);
    }
    const id = hash ?? /urn:btih:([0-9a-f]{40})/i.exec(link)?.[1].toLowerCase();
    requests.push({ action, hash: id, title, save: Boolean(save_to_db) });
    if (action === "add") {
      torrents.set(id, { hash: id, title });
      return send(res, 200, { hash: id, title });
    }
    if (action === "rem") {
      torrents.delete(id);
      return send(res, 200);
    }
    return send(res, 400, {});
  });
// Простій не закриває з'єднання (типово ~6 с): інакше клієнт бере його саме тоді, коли фейк рве, — «other side closed».
}).listen(port, "0.0.0.0", () => console.log(`fake torrserver on :${port}`)).keepAliveTimeout = 0;
