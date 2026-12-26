"use strict";
// The first scene: shows one recorded contact after the other. Without this file the page stands still.
(() => {
  const scene = document.getElementById("scene");
  const button = document.getElementById("still");
  const lamp = scene.querySelector(".led");
  const list = scene.querySelector(".ticker");
  const calls = [...list.children];
  if (calls.length < 2) return;
  let at = 0;
  let timer = 0;

  const show = () => {
    calls.forEach((call, n) => call.classList.toggle("on", n === at));
    lamp.classList.remove("call");
    void lamp.offsetWidth; // starts the animation again
    lamp.classList.add("call");
  };
  const play = () => {
    timer = setInterval(() => {
      at = (at + 1) % calls.length;
      show();
    }, 3600);
  };
  const pause = () => clearInterval(timer);

  list.classList.add("live");
  show();
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  scene.classList.add("live");
  button.hidden = false;
  button.addEventListener("click", () => {
    const still = scene.classList.toggle("still");
    button.textContent = still ? "Play" : "Pause";
    if (still) pause();
    else play();
  });
  play();
})();
