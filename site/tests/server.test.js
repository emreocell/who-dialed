"use strict";
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const http = require("node:http");
const os = require("node:os");
const path = require("node:path");
const zlib = require("node:zlib");
const { createSite, unpack } = require("../../server.cjs");

/** An archive as GitHub makes it: everything in one folder, after a header that is not a file. */
function archive(files) {
  const parts = [];
  const add = (name, body, type) => {
    const head = Buffer.alloc(512);
    head.write(name, 0);
    head.write(body.length.toString(8).padStart(11, "0"), 124);
    head.write(type, 156);
    parts.push(head, body, Buffer.alloc((512 - (body.length % 512)) % 512));
  };
  add("pax_global_header", Buffer.from("52 comment=abc\n"), "g");
  add("who-dialed-pages/", Buffer.alloc(0), "5");
  for (const [name, text] of Object.entries(files)) add(`who-dialed-pages/${name}`, Buffer.from(text), "0");
  return zlib.gzipSync(Buffer.concat([...parts, Buffer.alloc(1024)]));
}

/** Stands in for GitHub. github.files is what it has now, null when it is down. */
async function setUp(t, files) {
  const github = { files, asked: 0 };
  const listen = async (handler) => {
    const server = http.createServer(handler);
    await new Promise((done) => server.listen(0, "127.0.0.1", done));
    t.after(() => server.close());
    return `http://127.0.0.1:${server.address().port}`;
  };
  const source = await listen((_, response) => {
    github.asked++;
    if (github.files) response.end(archive(github.files));
    else response.writeHead(500).end();
  });
  const folder = fs.mkdtempSync(path.join(os.tmpdir(), "who-dialed-"));
  t.after(() => fs.rmSync(folder, { recursive: true }));
  return { github, folder, source, listen };
}

test("reads the files of an archive, without its folder", () => {
  const long = "x".repeat(700);
  const files = unpack(archive({ "index.html": "home", "image/app.html": long, "empty.txt": "" }));
  assert.deepEqual([...files].map(([name, body]) => [name, body.toString()]),
    [["index.html", "home"], ["image/app.html", long], ["empty.txt", ""]]);
});

test("serves the pages, and nothing else", async (t) => {
  const { folder, source, listen } = await setUp(t, { "index.html": "home", "image/app.html": "app", "api/index.json": "{}" });
  const home = await listen(createSite({ source, folder }));
  for (const [address, status, type, body] of [
    ["/", 200, "text/html; charset=utf-8", "home"], ["/index.html?x=1", 200, "text/html; charset=utf-8", "home"],
    ["/image/app.html", 200, "text/html; charset=utf-8", "app"], ["/api/index.json", 200, "application/json", "{}"],
    ["/server.cjs", 404, "text/plain; charset=utf-8", "Not found"], ["/%2e%2e/package.json", 404, "text/plain; charset=utf-8", "Not found"],
    ["/%", 404, "text/plain; charset=utf-8", "Not found"],
  ]) {
    const answer = await fetch(home + address);
    assert.deepEqual([answer.status, answer.headers.get("content-type"), await answer.text()], [status, type, body], address);
  }
  assert.equal((await fetch(home, { method: "POST" })).status, 405);
  const head = await fetch(home, { method: "HEAD" });
  assert.deepEqual([head.status, await head.text()], [200, ""]);
});

test("shows new recordings without another publication, and asks once an hour", async (t) => {
  const { github, folder, source, listen } = await setUp(t, { "index.html": "old" });
  let now = 0;
  const home = await listen(createSite({ source, folder, clock: () => now }));
  const read = async () => (await fetch(home)).text();
  assert.deepEqual(await Promise.all([read(), read()]), ["old", "old"]);
  github.files = { "index.html": "new" };
  assert.equal(await read(), "old");
  assert.equal(github.asked, 1);
  now += 61 * 60 * 1000;
  assert.equal(await read(), "new");
  assert.equal(github.asked, 2);
});

test("keeps the pages it has when GitHub does not answer", async (t) => {
  t.mock.method(console, "error", () => {});
  const { github, folder, source, listen } = await setUp(t, null);
  fs.writeFileSync(path.join(folder, "index.html"), "from the build");
  let now = 0;
  const home = await listen(createSite({ source, folder, clock: () => now }));
  const read = async () => (await fetch(home)).text();
  assert.equal(await read(), "from the build");
  now += 61 * 60 * 1000;
  github.files = { "other.html": "not the site" };
  assert.equal(await read(), "from the build");
});
