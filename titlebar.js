// The bar at the top of the window (desktop/src/bar.rs) takes the colour of the menu, so the two and the player make one frame.
// It goes along when the colours change, and with the big player it takes the colour behind the cover.
(function () {
  "use strict";
  const MD = window.MD, lib = MD && MD.lib;
  if (!lib || window.ON_PHONE || !(window.NIGHTSUNG_WINDOW >= 3)) return;
  const body = document.body, menu = document.querySelector("main > .bar") || body, dot = document.createElement("canvas"); dot.width = dot.height = 1;
  const pen = dot.getContext("2d", { willReadFrequently: true });
  const hex = rgb => [...rgb].slice(0, 3).map(n => Math.max(0, Math.min(255, Math.round(n))).toString(16).padStart(2, "0")).join("");
  /** Any css colour as numbers: the browser gives back things like oklab(…). */
  const numbers = css => { pen.clearRect(0, 0, 1, 1); pen.fillStyle = css; pen.fillRect(0, 0, 1, 1); return pen.getImageData(0, 0, 1, 1).data; };
  let told = "", timer = 0, until = 0, behind = { file: "", rgb: null };

  /** The upper edge of the big player: the cover, blurred and darkened there (.np-back). */
  function backdrop() {
    const s = lib.now(); if (!s || !(s.flags & 1)) return [8, 6, 5];
    if (behind.file !== s.file) {
      behind = { file: s.file, rgb: null }; const img = new Image(), file = s.file;
      img.onload = () => { if (behind.file !== file) return; pen.drawImage(img, 0, 0, img.naturalWidth, img.naturalHeight * .3, 0, 0, 1, 1); behind.rgb = [...pen.getImageData(0, 0, 1, 1).data].map((n, i) => n * .36 * .5 + [8, 6, 5, 0][i] * .5); follow(); };
      img.src = lib.address("art", s.file);
    }
    return behind.rgb || [8, 6, 5];
  }
  const wanted = () => body.classList.contains("welcoming") ? numbers(getComputedStyle(document.querySelector(".welcome")).backgroundColor) : !body.classList.contains("np-on") ? numbers(getComputedStyle(menu).backgroundColor) : body.dataset.np === "visual" ? [5, 5, 6] : backdrop();
  function send() {
    const c = hex(wanted());
    if (c !== told) { told = c; window.open("/nightsung/bar?c=" + c); }
  }
  /** Colours fade from one to the next, so look again a few times. */
  function follow() {
    until = performance.now() + 1300; if (timer) return;
    const step = () => { send(); timer = performance.now() < until ? setTimeout(step, 90) : 0; }; timer = setTimeout(step, 20);
  }
  const eye = new MutationObserver(follow);
  eye.observe(document.documentElement, { attributes: true, attributeFilter: ["class", "data-theme"] }); eye.observe(body, { attributes: true, attributeFilter: ["class", "data-np"] });
  document.addEventListener("md-tone", follow); lib.media.addEventListener("loadedmetadata", follow); follow();
  MD.titlebar = { follow, wanted: () => hex(wanted()), told: () => told };
})();
