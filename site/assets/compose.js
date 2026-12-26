"use strict";
// Reads as much YAML as compose files use, finds the images and looks them up. No DOM here, so Node can test it.
(function (root) {
  const FLOW_LINES = 500; // longest quoted or bracketed value

  // ---- YAML ----

  function documents(text) {
    const docs = [[]];
    text.replace(/^﻿/, "").split(/\r\n|\r|\n/).forEach((raw, index) => {
      if (raw[0] === "%") return;
      if (/^(---|\.\.\.)(\s|$)/.test(raw)) {
        docs.push([]);
        raw = "   " + raw.slice(3);
      }
      let indent = 0;
      let at = 0;
      for (; at < raw.length; at++) {
        if (raw[at] === "\t") indent += 8 - (indent % 8);
        else if (raw[at] === " " || raw[at] === " ") indent++;
        else break;
      }
      const rest = raw.slice(at).trimEnd();
      if (rest && rest[0] !== "#") docs[docs.length - 1].push({ indent, text: rest, number: index + 1 });
    });
    return docs;
  }

  const isDash = (line) => /^-(\s|$)/.test(line.text);

  function endOfQuote(text, start) {
    const quote = text[start];
    for (let i = start + 1; i < text.length; i++) {
      if (quote === '"' && text[i] === "\\") i++;
      else if (text[i] === quote) {
        if (quote === "'" && text[i + 1] === "'") i++;
        else return i;
      }
    }
    return -1;
  }

  function unquote(text) {
    const inner = text.slice(1, -1).replace(/\n/g, " ");
    if (text[0] === "'") return inner.replace(/''/g, "'");
    return inner.replace(/\\(?:x([0-9a-f]{2})|u([0-9a-f]{4})|(.))/gi, (all, x, u, c) =>
      x || u ? String.fromCharCode(parseInt(x || u, 16)) : { n: "\n", t: "\t", r: "\r", 0: "\0" }[c] ?? c);
  }

  // "key: rest" -> { key, rest }, otherwise null
  function splitKey(text) {
    let end;
    let key;
    if (text[0] === '"' || text[0] === "'") {
      end = endOfQuote(text, 0) + 1;
      if (!end) return null;
      key = unquote(text.slice(0, end));
      while (text[end] === " " || text[end] === "\t") end++;
      if (text[end] !== ":" || !/^(\s|$)/.test(text.slice(end + 1, end + 2))) return null;
    } else {
      if (/^[[\]{},|>%@`#*!&]|^[-?](\s|$)/.test(text)) return null;
      end = text.search(/:(\s|$)/);
      if (end < 0) return null;
      key = text.slice(0, end).trimEnd();
      if (/\s#/.test(key)) return null;
    }
    return { key, rest: text.slice(end + 1).trimStart() };
  }

  function stripComment(text) {
    const at = text.search(/\s#/);
    return (at < 0 ? text : text.slice(0, at)).trimEnd();
  }

  // shared: keys whose value is written somewhere else in the file
  const newMap = () => Object.assign(new Map(), { shared: new Set() });

  function merge(map, sources) {
    for (const source of sources.flat()) {
      if (!(source instanceof Map)) continue;
      for (const [key, value] of source) {
        if (map.has(key)) continue;
        map.set(key, value);
        map.shared.add(key);
      }
    }
    return map;
  }

  const EARLY = {}; // thrown when a quoted or bracketed value goes on in the next line

  // A quoted or bracketed value that fills the whole text
  function parseFlow(text, anchors) {
    let pos = 0;

    function space() {
      for (;;) {
        while (/\s/.test(text[pos] ?? "")) pos++;
        if (text[pos] !== "#" || !/\s/.test(text[pos - 1] ?? "")) return;
        while (pos < text.length && text[pos] !== "\n") pos++;
      }
    }

    function parseItems(close, item) {
      pos++;
      for (;;) {
        space();
        if (text[pos] === close) break;
        if (text[pos] === ",") pos++;
        else item();
      }
      pos++;
    }

    function value() {
      space();
      if (pos >= text.length) throw EARLY;
      const c = text[pos];
      const start = pos;
      if (c === "&" || c === "!" || c === "*") {
        while (pos < text.length && !/[\s,[\]{}]/.test(text[pos])) pos++;
        const name = text.slice(start + 1, pos);
        if (c === "*") return anchors.get(name) ?? null;
        const inner = value();
        if (c === "&") anchors.set(name, inner);
        return inner;
      }
      if (c === '"' || c === "'") {
        const end = endOfQuote(text, pos);
        if (end < 0) throw EARLY;
        pos = end + 1;
        return unquote(text.slice(start, pos));
      }
      if (c === "[") {
        const list = [];
        parseItems("]", () => {
          const inner = value();
          space();
          if (text[pos] !== ":") return list.push(inner);
          pos++; // a pair inside a list has no meaning for us
          return value();
        });
        return list;
      }
      if (c === "{") {
        const map = newMap();
        const merges = [];
        parseItems("}", () => {
          const key = String(value());
          space();
          if (text[pos] !== ":") return map.set(key, null);
          pos++;
          space();
          if (text[pos] === "*" && key !== "<<") map.shared.add(key);
          const inner = /[,}]/.test(text[pos] ?? "") ? null : value();
          return key === "<<" ? merges.push(inner) : map.set(key, inner);
        });
        return merge(map, merges);
      }
      const ends = () => /[,[\]{}\n]/.test(text[pos])
        || (text[pos] === ":" && /^([\s,[\]{}]|$)/.test(text.slice(pos + 1, pos + 2)))
        || (text[pos] === "#" && /\s/.test(text[pos - 1]));
      while (pos < text.length && !ends()) pos++;
      if (pos === start) throw new SyntaxError("unexpected " + c);
      return text.slice(start, pos).trimEnd();
    }

    const found = value();
    space();
    if (pos < text.length) throw new SyntaxError("text after the value");
    return found;
  }

  function parseDocument(lines, problems) {
    const anchors = new Map();
    let at = 0;

    // Takes further lines until the value is complete.
    function parseLongFlow(text, goesOn) {
      for (let taken = 0; ; taken++) {
        try {
          return parseFlow(text, anchors);
        } catch (error) {
          if (error !== EARLY) throw error;
          if (taken === FLOW_LINES || !goesOn()) throw new SyntaxError("no end");
          text += "\n" + lines[at++].text;
        }
      }
    }

    // text: what follows "key:" or "-"; parent: the indent that deeper lines must exceed
    function parseValue(text, parent, line, dashMayAlign) {
      let anchor = null;
      for (let m; (m = /^([&!])(\S*)(\s+|$)/.exec(text));) {
        if (m[1] === "&") anchor = m[2];
        text = text.slice(m[0].length);
      }
      const deeper = () => at < lines.length && lines[at].indent > parent;
      let value;
      if (text === "" || text[0] === "#") {
        const next = lines[at];
        const aligned = dashMayAlign && next && next.indent === parent && isDash(next);
        value = deeper() || aligned ? parseNode(parent) : null;
      } else if (text[0] === "|" || text[0] === ">") {
        const block = [];
        while (deeper()) block.push(lines[at++].text);
        value = block.join(text[0] === "|" ? "\n" : " ");
      } else if (text[0] === "*") {
        value = anchors.get(stripComment(text).slice(1)) ?? null;
      } else if (/["'[{]/.test(text[0])) {
        const start = at;
        const closes = () => at < lines.length && lines[at].indent === parent && /^[\]}]/.test(lines[at].text);
        try {
          value = parseLongFlow(text, () => deeper() || closes());
        } catch (error) {
          if (!(error instanceof SyntaxError)) throw error;
          problems.push(line.number);
          at = start;
          value = null;
        }
      } else {
        value = stripComment(text);
        while (deeper() && !isDash(lines[at]) && !splitKey(lines[at].text)) value += " " + stripComment(lines[at++].text);
      }
      if (anchor !== null) anchors.set(anchor, value);
      return value;
    }

    function parseMap(indent) {
      const map = newMap();
      const merges = [];
      while (at < lines.length && lines[at].indent >= indent) {
        const line = lines[at++];
        const pair = line.indent === indent && splitKey(line.text);
        if (!pair) {
          problems.push(line.number);
          continue;
        }
        const value = parseValue(pair.rest, indent, line, true);
        if (pair.key === "<<") merges.push(value);
        else {
          map.set(pair.key, value);
          if (pair.rest[0] === "*") map.shared.add(pair.key);
        }
      }
      return merge(map, merges);
    }

    function parseList(indent) {
      const list = [];
      while (at < lines.length && lines[at].indent === indent && isDash(lines[at])) {
        const line = lines[at];
        const rest = line.text.slice(1).trimStart();
        if (rest === "" || rest[0] === "#") {
          at++;
          list.push(parseValue("", indent, line, false));
        } else { // "- a: 1" is a map that starts behind the dash
          lines[at] = { indent: indent + line.text.length - rest.length, text: rest, number: line.number };
          list.push(parseNode(indent));
        }
      }
      return list;
    }

    function parseNode(parent) {
      const line = lines[at];
      if (isDash(line)) return parseList(line.indent);
      if (splitKey(line.text)) return parseMap(line.indent);
      at++;
      return parseValue(line.text, parent, line, false);
    }

    let top;
    while (at < lines.length) {
      const start = lines[at];
      try {
        const value = parseNode(-1);
        if (top === undefined) top = value;
        else problems.push(start.number);
      } catch (error) {
        if (!(error instanceof RangeError)) throw error;
        problems.push(start.number); // nested too deeply
        break;
      }
    }
    return top;
  }

  // ---- compose ----

  // ${A:-default} and friends without an environment. A variable without a default becomes \0.
  function interpolate(text, missing = [], depth = 0) {
    let out = "";
    for (let i = 0; i < text.length; i++) {
      if (text[i] !== "$") {
        out += text[i];
        continue;
      }
      if (text[i + 1] === "$") {
        out += "$";
        i++;
        continue;
      }
      const name = /^\{?([A-Za-z_]\w*)/.exec(text.slice(i + 1, i + 200));
      if (!name) {
        out += "$";
        continue;
      }
      let end = i + name[0].length;
      let sign = "";
      let other = "";
      if (text[i + 1] === "{") {
        const rest = end + 1;
        end = rest;
        for (let open = 1; end < text.length; end++) {
          if (text[end] === "}" && --open === 0) break;
          if (text[end] === "$" && text[end + 1] === "{") open++;
        }
        [, sign = "", other] = /^(?::?([-+?]))?([^]*)$/.exec(text.slice(rest, end));
      }
      if (sign === "-" && depth < 20) out += interpolate(other, missing, depth + 1);
      else if (sign !== "+") {
        missing.push(name[1]);
        out += "\0";
      }
      i = end;
    }
    return out;
  }

  // Docker Hub names lose registry and "library/", so that all spellings of an image are equal.
  function parseRef(raw) {
    const missing = [];
    const text = interpolate(raw.replace(/\0/g, "").trim(), missing);
    const nothing = { repo: "", tag: "", digest: "", missing };
    if (!text || /\s/.test(text)) return nothing;
    const [name, digest = ""] = text.split("@");
    const colon = name.indexOf(":", name.lastIndexOf("/") + 1);
    const repo = colon < 0 ? name : name.slice(0, colon);
    if (repo.includes("\0")) return nothing;
    return {
      repo: repo.toLowerCase().replace(/^(index\.|registry-1\.)?docker\.io\//, "").replace(/^library\/(?=[^/]+$)/, ""),
      tag: colon < 0 ? "" : name.slice(colon + 1),
      digest,
      missing,
    };
  }

  function readServices(text) {
    const services = [];
    const problems = [];
    for (const lines of documents(text)) {
      const top = parseDocument(lines, problems);
      if (!(top instanceof Map)) continue;
      let found = top.get("services");
      if (!top.has("services")) { // the first compose format had no "services:"
        found = new Map([...top].filter(([name, value]) => !name.startsWith("x-") && value instanceof Map && (value.has("image") || value.has("build"))));
      }
      if (!(found instanceof Map)) continue;
      for (const [name, service] of found) {
        if (!(service instanceof Map)) continue;
        const image = service.get("image");
        services.push({
          name,
          image: typeof image === "string" ? image : "",
          environment: service.get("environment") ?? null,
          shared: service.shared.has("environment"),
          envFile: service.has("env_file"),
        });
      }
    }
    return { services, problems: [...new Set(problems)].sort((a, b) => a - b) };
  }

  // ---- looking up ----

  // LinuxServer publishes the same images in three places, n8n in two.
  const canonical = (repo) => repo.replace(/^(lscr|ghcr)\.io\/linuxserver\//, "linuxserver/").replace(/^docker\.n8n\.io\//, "");

  const numbers = (version) => {
    const found = /^(?:v|version-|release-)?(\d{1,15}(?:\.\d{1,15})*)/i.exec(version);
    return found && found[1].split(".").map(Number);
  };

  const compare = (a, b) => {
    for (let i = 0; i < Math.max(a.length, b.length); i++) {
      const difference = (a[i] ?? 0) - (b[i] ?? 0);
      if (difference) return difference;
    }
    return 0;
  };

  // The recorded release that says most about a tag, and a note when it is not exactly that one.
  function pickRelease(releases, ref) {
    const newest = releases.at(-1);
    const same = ref.digest && releases.find((r) => r.digest === ref.digest);
    if (same) return { release: same, note: "" };
    if (ref.tag.includes("\0")) {
      return { release: newest, note: `The tag needs the variable ${ref.missing.join(", ")}. Shown is the newest recorded release, ${newest.version}.` };
    }
    const wanted = numbers(ref.tag);
    let release = newest;
    if (wanted) {
      const plain = (version) => version.replace(/^v/i, "");
      const exact = releases.find((r) => plain(r.version) === plain(ref.tag));
      if (exact) return { release: exact, note: "" };
      const known = releases.filter((r) => numbers(r.version));
      const inside = known.filter((r) => wanted.every((n, i) => (numbers(r.version)[i] ?? 0) === n));
      const upTo = known.filter((r) => compare(numbers(r.version), wanted) <= 0);
      release = inside.at(-1) ?? upTo.at(-1) ?? known[0] ?? newest;
    }
    const says = ref.tag ? `the tag ${ref.tag}` : ref.digest ? "a digest that we have not recorded" : "no tag";
    return { release, note: `Your file has ${says}. Shown is the recorded release ${release.version}.` };
  }

  // What the service sets already: key -> value, null when the value is not in the file
  function currentEnvironment(node) {
    const now = new Map();
    const read = (value) => {
      const found = typeof value === "string" ? interpolate(value) : "\0";
      return found.includes("\0") ? null : found;
    };
    if (node instanceof Map) for (const [key, value] of node) now.set(key, read(value));
    if (Array.isArray(node)) {
      for (const item of node) {
        if (typeof item !== "string") continue;
        const at = item.indexOf("=");
        if (at < 0) now.set(item, null);
        else now.set(item.slice(0, at), read(item.slice(at + 1)));
      }
    }
    return now;
  }

  const yaml = (text) => JSON.stringify(text.replace(/\$/g, "$$$$")); // compose reads $$ as $

  function environmentLines(service, wanted) {
    const now = currentEnvironment(service.environment);
    const own = Boolean(service.environment) && !service.shared;
    const list = own && Array.isArray(service.environment);
    const change = [];
    const lines = [];
    for (const [key, value] of wanted) {
      if (!now.has(key)) lines.push(list ? `- ${yaml(`${key}=${value}`)}` : `${own ? "" : "  "}${key}: ${yaml(value)}`);
      else if ((now.get(key) ?? "").toLowerCase() !== value.toLowerCase()) change.push({ key, now: now.get(key), wanted: value });
    }
    if (lines.length && !own) lines.unshift("environment:");
    return { add: lines.join("\n"), change, own };
  }

  function check(text, images) {
    const known = new Map();
    for (const [name, image] of Object.entries(images)) {
      for (const ref of image.refs) known.set(canonical(parseRef(ref).repo), name);
    }
    const { services, problems } = readServices(text);

    function look(service) {
      if (!service.image) return { ...service, status: "none" };
      const ref = parseRef(service.image);
      const id = known.get(canonical(ref.repo));
      if (!ref.repo || id === undefined) return { ...service, status: "unknown", missing: ref.repo ? [] : ref.missing };
      const image = images[id];
      const { release, note } = pickRelease(image.releases, ref);
      const wanted = new Map();
      const contacts = release.contacts.map(([host, numbersOfBlocks, writtenFor]) => {
        const blocks = numbersOfBlocks.map((n) => image.blocks[n]);
        for (const block of blocks) for (const [key, value] of Object.entries(block.env)) wanted.set(key, value);
        let state = "unexplained";
        if (blocks.some((b) => Object.keys(b.env).length)) state = "environment";
        else if (blocks.some((b) => b.off)) state = "by hand";
        else if (blocks.length) state = "none found";
        return { host, state, writtenFor, off: blocks.map((b) => b.off).filter(Boolean),
          note: blocks.map((b) => b.note).filter(Boolean).join(" "), checked: blocks[0]?.checked ?? "" };
      });
      return { ...service, status: contacts.length ? "contacts" : "nobody", id, release, note, contacts, ...environmentLines(service, wanted) };
    }
    return { problems, services: services.map(look) };
  }

  const api = { readServices, parseRef, check };
  if (typeof module !== "undefined") module.exports = api;
  else root.compose = api;
})(globalThis);
