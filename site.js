"use strict";
// Search and filter for lists of images, copy buttons everywhere. The pages work without this file.
window.addCopyButtons = (root) => {
  for (const pre of root.querySelectorAll("pre[data-copy]")) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "copy";
    button.textContent = "Copy";
    button.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(pre.textContent);
        button.textContent = "Copied";
      } catch {
        getSelection().selectAllChildren(pre);
        button.textContent = "Selected, now press Ctrl+C";
      }
      setTimeout(() => { button.textContent = "Copy"; }, 3000);
    });
    pre.after(button);
  }
};
window.addCopyButtons(document);

const filter = document.getElementById("filter");
if (filter) {
  const words = document.getElementById("words");
  const kind = document.getElementById("kind");
  const groups = [...document.querySelectorAll("[data-kind]")];
  const entries = [...document.querySelectorAll(".directory li")].reverse();
  const apply = () => {
    const wanted = words.value.toLowerCase().split(/\s+/).filter(Boolean);
    let shown = 0;
    for (const group of groups) {
      const fits = (!kind.value || group.dataset.kind === kind.value) && wanted.every((w) => group.dataset.words.includes(w));
      group.hidden = !fits;
      if (fits) shown++;
    }
    let any = false; // a letter goes when no entry below it is left
    for (const entry of entries) {
      if (entry.className === "letter") {
        entry.hidden = !any;
        any = false;
      } else any ||= !entry.hidden;
    }
    document.getElementById("count").textContent = shown === groups.length ? "" : `${shown} of ${groups.length} images`;
  };
  filter.hidden = false;
  filter.addEventListener("input", apply);
  filter.addEventListener("submit", (event) => event.preventDefault());
  apply(); // the browser may have kept the old input
}
