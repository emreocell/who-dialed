"use strict";
// Shows what compose.js found. Pasted text only ever becomes text nodes, never HTML.
(() => {
  const form = document.getElementById("stack");
  const input = document.getElementById("compose-file");
  const result = document.getElementById("result");
  const summary = document.getElementById("summary");

  const make = (tag, ...children) => {
    const node = document.createElement(tag);
    node.append(...children);
    return node;
  };
  const withClass = (node, name) => {
    node.className = name;
    return node;
  };
  const pageOf = (service) => {
    const link = make("a", service.id);
    link.href = `image/${encodeURIComponent(service.id)}.html`;
    return link;
  };
  const code = (text) => {
    const node = make("pre", text);
    node.dataset.copy = "";
    return node;
  };
  const count = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

  function basis(service) {
    const { release } = service;
    const looked = release.asked.length ? ` It looked up ${release.asked.join(", ")} in DNS without contacting it.` : "";
    return [`Recorded for ${release.minutes} minutes without a user on ${release.recorded || "an unknown date"}, release ${release.version}.`,
      service.note, release.note].filter(Boolean).join(" ") + looked;
  }

  function howToStop(contact) {
    const written = (contact.note ? ` ${contact.note}` : "")
      + (contact.writtenFor ? ` (Written for ${contact.writtenFor}, another host of the same site.)` : "");
    if (contact.state === "unexplained") return "No explanation yet.";
    if (contact.state === "none found") {
      return `We found no setting that turns it off${contact.checked ? ` (checked ${contact.checked})` : ""}.${written}`;
    }
    return (contact.off.join(" ") || "Set the lines below.") + written;
  }

  function contactsSomebody(service) {
    const part = withClass(make("section", make("h3", `${service.name}: `, pageOf(service))), "entry");
    const list = make("dl");
    for (const contact of service.contacts) list.append(make("dt", make("code", contact.host)), make("dd", howToStop(contact)));
    part.append(make("p", basis(service)), withClass(list, "hosts"));
    if (service.add) {
      const where = service.own
        ? `Add to the environment: that ${service.name} already has:`
        : `Add to the service ${service.name}:`;
      part.append(make("p", where), code(service.add));
      if (service.shared) {
        part.append(make("p", "The environment: of this service comes from an anchor. A second one would replace it, so add the lines where the anchor is defined, or in a compose.override.yaml."));
      }
    }
    for (const { key, now, wanted } of service.change) {
      const has = now === null ? "gets its value from outside this file" : `is set to "${now}"`;
      part.append(make("p", make("code", key), ` ${has}. The explanation names "${wanted}". Change it by hand, because your value may have a reason.`));
    }
    if (service.contacts.some((c) => c.state === "environment") && !service.add && !service.change.length) {
      part.append(make("p", "Your file already has the environment lines that we know."));
    }
    if (service.envFile) part.append(make("p", "This service also has an env_file, which is not read here."));
    return part;
  }

  function section(title, intro, services, show) {
    if (!services.length) return;
    result.append(make("h2", title));
    if (intro) result.append(make("p", intro));
    result.append(...show(services));
  }
  const asList = (line) => (services) => [make("ul", ...services.map((s) => make("li", ...line(s))))];

  function run() {
    result.replaceChildren();
    if (!input.value.trim()) {
      summary.textContent = "Nothing pasted yet.";
      return;
    }
    const { services, problems } = window.compose.check(input.value, window.WHO_DIALED);
    const by = (status) => services.filter((s) => s.status === status);
    const unknown = [...by("unknown"), ...by("none")];
    summary.textContent = services.length
      ? `${count(services.length, "service")}: ${by("contacts").length} with an image that contacts somebody, ${by("nobody").length} that contacted nobody, ${unknown.length} not known.`
      : "No service with an image was found. Is this a compose file?";

    section("Contacts somebody", "", by("contacts"), (list) => list.map(contactsSomebody));
    section("Contacted nobody", "", by("nobody"), asList((s) => [`${s.name}: `, pageOf(s), `. ${basis(s)}`]));
    section("Not known", "We have no recording of these. The command who-dialed record IMAGE makes one on your machine.", unknown, asList((s) => {
      if (s.status === "none") return [`${s.name}: no image is named here. It may be built from source or come from another file.`];
      const why = s.missing.length ? ` needs the variable ${s.missing.join(", ")}, which is not in this file.` : "";
      return [`${s.name}: `, make("code", s.image), why];
    }));
    if (problems.length) {
      const lines = problems.slice(0, 20).join(", ") + (problems.length > 20 ? " and more" : "");
      result.append(make("h2", "Not understood"), make("p", `Line ${lines}. Services there may be missing above.`));
    }
    window.addCopyButtons(result);
  }

  form.hidden = false;
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    run();
  });
})();
