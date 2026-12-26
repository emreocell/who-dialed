"use strict";
const test = require("node:test");
const assert = require("node:assert");
const { readServices, parseRef, check } = require("../assets/compose.js");

const images = (text) => readServices(text).services.map((s) => [s.name, s.image]);
const repo = (text) => { const r = parseRef(text); return [r.repo, r.tag, r.digest]; };

const block = (env, off = "Set it.") => ({ off, env, checked: "2026-12-26" });
const release = (version, contacts = [], more = {}) =>
  ({ version, digest: "", minutes: 15, recorded: "2026-12-26", asked: [], note: "", contacts, ...more });
const KNOWN = JSON.parse(JSON.stringify({
  redis: { refs: ["redis:8"], blocks: [], releases: [release("8")] },
  n8n: { refs: ["n8nio/n8n:latest"], blocks: [block({ N8N_DIAG: "false" }), block({}, "")],
    releases: [release("3.7.6", [["ph.n8n.io", [0], ""], ["api.n8n.io", [1], ""], ["new.n8n.io", [], ""]])] },
  ml: { refs: ["ghcr.io/immich-app/immich-machine-learning:v3.3.5"], blocks: [block({ ORT: "1" })],
    releases: [release("v3.3.5", [["events.microsoft.com", [0], ""]], { digest: "sha256:aa" }), release("v3.3.6")] },
  sonarr: { refs: ["lscr.io/linuxserver/sonarr:latest"], blocks: [], releases: [release("4.0.1-ls1")] },
}));
const one = (text) => check(text, KNOWN).services[0];

test("references", () => {
  assert.deepEqual(repo("docker.io/library/redis"), ["redis", "", ""]);
  assert.deepEqual(repo("index.docker.io/grafana/grafana:12"), ["grafana/grafana", "12", ""]);
  assert.deepEqual(repo("localhost:5000/a/b"), ["localhost:5000/a/b", "", ""]);
  assert.deepEqual(repo("localhost:5000/a/b:1.2@sha256:ff"), ["localhost:5000/a/b", "1.2", "sha256:ff"]);
  assert.deepEqual(repo("ghcr.io/library/redis:8"), ["ghcr.io/library/redis", "8", ""]);
  assert.deepEqual(repo("${REG:-docker.io}/redis:${TAG:-${OTHER:-8}}"), ["redis", "8", ""]);
  assert.deepEqual(repo("redis:${TAG-7}"), ["redis", "7", ""]);
  assert.equal(parseRef("redis:$TAG").missing[0], "TAG");
  assert.equal(parseRef("redis:$TAG").repo, "redis");
  assert.equal(parseRef("${IMAGE}").repo, "");
  assert.equal(parseRef("${IMAGE:?set it}").repo, "");
  assert.equal(parseRef("two words").repo, "");
});

test("quotes, comments, CRLF, byte order mark", () => {
  const text = "\ufeffservices: # all\r\n  a:\r\n    image: \"redis:8\" # cache\r\n  'b':\r\n    \"image\" : 'n8nio/n8n'\r\n" +
    "  # c:\r\n  #   image: no\r\n  d:\r\n    image: redis#8 # x\r\n";
  assert.deepEqual(images(text), [["a", "redis:8"], ["b", "n8nio/n8n"], ["d", "redis#8"]]);
});

test("tabs", () => {
  assert.deepEqual(images("services:\n\ta:\n\t\timage:\tredis\n  \n"), [["a", "redis"]]);
});

test("anchors, aliases and merges", () => {
  const text = `
x-base: &base
  image: redis:8
  environment: &env
    A: "1"
x-img: &img n8nio/n8n
services:
  a:
    <<: *base
  b:
    <<: [*base]
    image: *img
  c: &c
    image: &i redis:7
  d: *c
  e: { <<: *base, restart: always }
`;
  assert.deepEqual(images(text), [["a", "redis:8"], ["b", "n8nio/n8n"], ["c", "redis:7"], ["d", "redis:7"], ["e", "redis:8"]]);
});

test("several documents, anchors do not cross", () => {
  const text = "services:\n  a:\n    image: &i redis\n---\nservices:\n  b:\n    image: n8nio/n8n\n  c:\n    image: *i\n...\n";
  assert.deepEqual(images(text), [["a", "redis"], ["b", "n8nio/n8n"], ["c", ""]]);
});

test("image: inside other text is not an image", () => {
  const text = `services:
  a:
    command: |
      image: evil

      more
    labels:
    - image=no
    - key: x
      image: nested
    x: {image: nested}
    image: redis
  b:
    build: .
    description: "a: b
      image: no"
    healthcheck:
      test: ["CMD", "x",
        "image: y"
      ]
volumes:
  image: {}
`;
  assert.deepEqual(images(text), [["a", "redis"], ["b", ""]]);
});

test("flow style and the old format without services", () => {
  assert.deepEqual(images('services: {a: {image: "redis:8", environment: [A=1]}, b: {image: n8nio/n8n:1.2}}'),
    [["a", "redis:8"], ["b", "n8nio/n8n:1.2"]]);
  assert.deepEqual(images("web:\n  image: redis\n  ports:\n    - 80:80\n"), [["web", "redis"]]);
});

test("names that exist on every object are not known images", () => {
  for (const name of ["constructor", "__proto__", "toString"]) {
    const service = one(`services:\n  ${name}:\n    image: ${name}\n`);
    assert.equal(service.name, name);
    assert.equal(service.status, "unknown");
  }
});

test("broken input never throws and is reported", () => {
  for (const text of ["", "{", "[[[", "services:\n  a:\n    image: \"redis", "a: b: c", "- - -", "services:\n  a:\n   image: redis\n     x: 1\n  y",
    "services: *none", "{".repeat(50000), "a: &a\n  <<: *a", "? x", "\0", "- ".repeat(20000)]) {
    assert.ok(Array.isArray(check(text, KNOWN).services));
  }
  assert.deepEqual(readServices("services:\n  a:\n    image: redis\n  ???\n").problems.length, 1);
  assert.deepEqual(images("services:\n  a:\n    image: redis\n      ports: x\n"), [["a", "redis"]]);
});

test("long hostile input stays fast", () => {
  const start = Date.now();
  check("services:\n" + "  a: \"\n".repeat(20000), KNOWN);
  check("x: " + " #".repeat(200000) + "\n" + "${".repeat(5000), KNOWN);
  check("services:\n  a:\n    image: " + "${A:-".repeat(5000), KNOWN);
  assert.ok(Date.now() - start < 3000);
});

test("status of a service", () => {
  assert.equal(one("services: {a: {image: docker.io/library/redis}}").status, "nobody");
  assert.equal(one("services: {a: {image: linuxserver/sonarr}}").status, "nobody");
  assert.equal(one("services: {a: {image: ghcr.io/linuxserver/sonarr}}").status, "nobody");
  assert.equal(one("services: {a: {image: me/redis}}").status, "unknown");
  assert.equal(one("services: {a: {build: .}}").status, "none");
});

test("the tag chooses the release", () => {
  const at = (tag) => one(`services: {a: {image: "ghcr.io/immich-app/immich-machine-learning${tag}"}}`);
  assert.deepEqual([at(":v3.3.5").release.version, at(":v3.3.5").note], ["v3.3.5", ""]);
  assert.equal(at(":3.3.6").status, "nobody");
  assert.equal(at(":v3.3.5-cuda").release.version, "v3.3.5");
  assert.match(at(":v3.3.5-cuda").note, /v3\.3\.5-cuda/);
  assert.equal(at(":v3.3.1").release.version, "v3.3.5");
  assert.equal(at(":v3").release.version, "v3.3.6");
  assert.equal(at(":v4.0").release.version, "v3.3.6");
  assert.equal(at(":release").release.version, "v3.3.6");
  assert.equal(at("").release.version, "v3.3.6");
  assert.equal(at("@sha256:aa").release.version, "v3.3.5");
  assert.match(at("@sha256:bb").note, /digest/);
  assert.match(at(":${V}").note, /V/);
});

test("lines to add", () => {
  const service = (env) => one(`services:\n  a:\n    image: n8nio/n8n\n${env}`);
  assert.equal(service("").add, 'environment:\n  N8N_DIAG: "false"');
  assert.equal(service("    environment:\n      TZ: UTC\n").add, 'N8N_DIAG: "false"');
  assert.equal(service("    environment:\n      - TZ=UTC\n").add, '- "N8N_DIAG=false"');
  assert.equal(service("    environment:\n    - N8N_DIAG=False\n").add, "");
  const other = service("    environment:\n      N8N_DIAG: ${D:-true}\n");
  assert.equal(other.add, "");
  assert.deepEqual(other.change, [{ key: "N8N_DIAG", now: "true", wanted: "false" }]);
  assert.deepEqual(service("").contacts.map((c) => c.state), ["environment", "none found", "unexplained"]);
});

test("environment that comes from an anchor", () => {
  const text = "x: &x\n  environment:\n    TZ: UTC\nservices:\n  a:\n    <<: *x\n    image: n8nio/n8n\n";
  assert.equal(one(text).shared, true);
  assert.equal(one(text).add, 'environment:\n  N8N_DIAG: "false"');
});

test("a dollar sign survives compose", () => {
  const known = { x: { refs: ["x/x"], blocks: [block({ A: 'a$b"' })], releases: [release("1", [["h", [0], ""]])] } };
  assert.equal(check("services: {a: {image: x/x}}", known).services[0].add, 'environment:\n  A: "a$$b\\""');
});

test("a note about a setting that does not work here is kept", () => {
  const known = { x: { refs: ["x/x"], blocks: [{ off: "", env: {}, note: "QUIET=1 needs a license.", checked: "" }],
    releases: [release("1", [["h", [0], ""]])] } };
  const [contact] = check("services:\n  a:\n    image: x/x\n", known).services[0].contacts;
  assert.equal(contact.state, "none found");
  assert.equal(contact.note, "QUIET=1 needs a license.");
});
