/* The app takes on a little of the colour of the cover that's playing. nowplaying.js reads the colour. */
(() => {
  "use strict";
  const MD = window.MD, lib = MD && MD.lib;
  if (!lib || !MD.toneOf || window.ON_PHONE) return;
  const { el, options, switchRow, $ } = MD, root = document.documentElement, body = document.body;
  const wash = el("div", "wash"), layers = [el("i"), el("i")];
  wash.setAttribute("aria-hidden", "true"); wash.append(...layers); body.prepend(wash);
  let top = 0, tone = null, sign = "";
  function dress() {
    const t = options().cover_colours ? tone : null, now = t ? t.h + "|" + t.s.toFixed(2) : "";
    if (now === sign) return;
    sign = now;
    root.classList.toggle("toned", !!t);
    const was = layers[top], on = layers[top = 1 - top];
    if (t) {
      const c = "hsl(" + t.h + " " + Math.round(Math.max(.3, Math.min(.7, t.s)) * 100) + "% 50%)";
      root.style.setProperty("--tone", c); on.style.setProperty("--wash", c);
    }
    on.classList.toggle("on", !!t); was.classList.remove("on");
  }
  document.addEventListener("md-tone", ev => { tone = ev.detail; dress(); });
  MD.draws.push(() => { if (tone && !lib.now()) tone = null; dress(); });
  const part = el("section", "choices");
  part.append(el("h3", "", "Colours"), switchRow("cover_colours", "Colours from the cover", "The app softly takes on the colours of the album that's playing. Black and white covers leave it as it is."));
  $("controlRows").append(part);
})();
