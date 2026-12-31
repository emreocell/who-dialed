"use strict";
/**
 * Serves the site from Google AI Studio, which runs Node but has no Python for site/build.py.
 * The finished pages come from the branch "pages", which .github/workflows/pages.yml writes after every change of the
 * data. They are read again every hour, so new recordings appear without another publication.
 *
 *   node server.cjs        serve
 *   node server.cjs build  put the pages and this file into dist/, for a start while GitHub does not answer
 */
const fs = require("node:fs");
const http = require("node:http");
const path = require("node:path");
const zlib = require("node:zlib");

const SOURCE = process.env.PAGES_ARCHIVE || "https://codeload.github.com/emreocell/who-dialed/tar.gz/refs/heads/pages";
const DIST = path.basename(__dirname) === "dist" ? __dirname : path.join(__dirname, "dist");
const HOUR = 60 * 60 * 1000;
const TYPES = {
  ".css": "text/css; charset=utf-8", ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
  ".json": "application/json", ".svg": "image/svg+xml", ".txt": "text/plain; charset=utf-8", ".webp": "image/webp",
  ".woff2": "font/woff2", ".xml": "application/xml",
};
const PACKED = new Set([".webp", ".woff2"]);  // gzip would not make them smaller

/** The files of a .tar.gz from GitHub as name -> content, without the folder around them. */
function unpack(archive) {
  const tar = zlib.gunzipSync(archive, { maxOutputLength: 100e6 });
  const files = new Map();
  for (let at = 0; tar[at]; ) {
    const field = (from, length) => tar.toString("utf8", at + from, at + from + length).split("\0")[0];
    const name = [field(345, 155), field(0, 100)].filter(Boolean).join("/");
    const size = parseInt(field(124, 12), 8);
    if (field(156, 1) === "0") files.set(name.slice(name.indexOf("/") + 1), tar.subarray(at + 512, at + 512 + size));
    at += 512 + Math.ceil(size / 512) * 512;
  }
  return files;
}

async function download(source) {
  const answer = await fetch(source, { signal: AbortSignal.timeout(8000) });
  if (!answer.ok) throw new Error(`${source} answered ${answer.status}`);
  const files = unpack(Buffer.from(await answer.arrayBuffer()));
  if (!files.has("index.html")) throw new Error(`${source} has no index.html`);
  return files;
}

function readFolder(folder) {
  const files = new Map();
  if (!fs.existsSync(folder)) return files;
  for (const name of fs.readdirSync(folder, { recursive: true })) {
    const file = path.join(folder, name);
    if (fs.statSync(file).isFile()) files.set(name.replaceAll("\\", "/"), fs.readFileSync(file));
  }
  files.delete("server.cjs");
  return files;
}

/** Answers requests from memory, so an address can never reach a file that is not a page. */
function createSite({ source = SOURCE, folder = DIST, clock = Date.now } = {}) {
  let files = readFolder(folder), checked = -Infinity, running = Promise.resolve();
  const refresh = () => {
    if (clock() - checked > HOUR) {
      checked = clock();
      running = download(source).then((found) => { files = found; }, (error) => console.error(`Kept the old pages: ${error.message}`));
    }
    return running;
  };
  return async (request, response) => {
    const send = (status, type, body, more = {}) => {
      response.writeHead(status, { "content-type": type, "content-length": body.length, "x-content-type-options": "nosniff", ...more });
      response.end(request.method === "HEAD" ? undefined : body);
    };
    if (request.method !== "GET" && request.method !== "HEAD") return send(405, TYPES[".txt"], "Only GET", { allow: "GET, HEAD" });
    await refresh();
    const name = request.url.split("?")[0].slice(1) || "index.html";
    const body = files.get(name);
    if (!body) return send(404, TYPES[".txt"], "Not found");
    const kind = path.extname(name), headers = { "cache-control": "public, max-age=600", vary: "accept-encoding" };
    const type = TYPES[kind] || "application/octet-stream";
    if (PACKED.has(kind) || !/\bgzip\b/.test(request.headers["accept-encoding"] || "")) return send(200, type, body, headers);
    send(200, type, zlib.gzipSync(body), { ...headers, "content-encoding": "gzip" });
  };
}

async function build() {
  const files = await download(SOURCE);
  fs.rmSync(DIST, { recursive: true, force: true });
  for (const [name, body] of files) {
    const file = path.join(DIST, name);
    if (path.relative(DIST, file).startsWith("..")) throw new Error(`${name} is outside of the site`);
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, body);
  }
  fs.copyFileSync(__filename, path.join(DIST, "server.cjs"));
  console.log(`${files.size} files, written to ${DIST}`);
}

module.exports = { createSite, unpack };

if (require.main === module) {
  if (process.argv[2] === "build") {
    build().catch((error) => { console.error(error.message); process.exitCode = 1; });
  } else {
    const port = Number(process.env.PORT) || 3000;  // AI Studio shows what answers on port 3000
    http.createServer(createSite()).listen(port, "0.0.0.0", () => console.log(`http://localhost:${port}`));
  }
}
