// The full view of the song that's playing: its cover on the cover's own colours, with the buttons coming up when you
// move. Four ways to look at it: Artwork, Lyrics, Queue and Visualizer (visual.js). It re-dresses the big player that library.js and sonora.js
// build (PC only), so playing, the words and the queue all work the way they did. It also reads a song's main colour
// from its cover, for this view and for the rest of the app (colours.js part below).
(function () {
  "use strict";
  const MD = window.MD, lib = MD && MD.lib;
  if (!lib || !lib.parts || window.ON_PHONE) return;
  const { $, el, icon, put, kept, keep } = MD, body = document.body, root = document.documentElement;
  const p = lib.parts, media = lib.media, stage = $("stage"), card = $("cardNow"), still = matchMedia("(prefers-reduced-motion: reduce)");
  const bar = $("player"), side = card.querySelector(".side-now"), clock = MD.clock;
  if (!side) return;

  // ==== The colour of a cover ==============================================================================
  const tones = new Map();
  /** The main colour of a song's cover as {h, s, l}, or null when there's no cover or it's grey. */
  function toneOf(song) {
    if (!song || !(song.flags & 1)) return Promise.resolve(null);
    const key = song.album && song.who ? song.who + "|" + song.album : song.file;
    if (tones.has(key)) return tones.get(key);
    const job = new Promise(done => {
      const img = new Image();
      img.onerror = () => { tones.delete(key); done(null); };
      img.onload = () => { try { done(mainTone(img)); } catch (e) { done(null); } };
      img.src = lib.address("art", song.file);
    });
    tones.set(key, job);
    if (tones.size > 200) tones.delete(tones.keys().next().value);
    return job;
  }
  function mainTone(img) {
    const n = 48, c = document.createElement("canvas"); c.width = c.height = n;
    const x = c.getContext("2d", { willReadFrequently: true });
    x.drawImage(img, 0, 0, n, n);
    const d = x.getImageData(0, 0, n, n).data, bins = Array.from({ length: 24 }, () => [0, 0, 0, 0]);
    for (let i = 0; i < d.length; i += 4) {
      const r = d[i] / 255, g = d[i + 1] / 255, b = d[i + 2] / 255, hi = Math.max(r, g, b), lo = Math.min(r, g, b), l = (hi + lo) / 2, span = hi - lo;
      if (span < .09 || l < .08 || l > .95) continue;
      const s = span / (1 - Math.abs(2 * l - 1));
      const h = (hi === r ? ((g - b) / span + 6) % 6 : hi === g ? (b - r) / span + 2 : (r - g) / span + 4) * 60;
      const weight = span * (1 - Math.abs(l - .55)), bin = bins[Math.floor(h / 15) % 24], a = h * Math.PI / 180;
      bin[0] += weight; bin[1] += Math.cos(a) * weight; bin[2] += Math.sin(a) * weight; bin[3] += s * weight;
    }
    const best = bins.reduce((a, b) => b[0] > a[0] ? b : a);
    if (best[0] < n * n * .006) return null;                   // a black and white cover
    return { h: Math.round((Math.atan2(best[2], best[1]) * 180 / Math.PI + 360) % 360), s: Math.min(1, best[3] / best[0]) };
  }
  MD.toneOf = toneOf;

  // ==== What's added to the big player ======================================================================
  const back = el("div", "np-back"); back.setAttribute("aria-hidden", "true"); back.append(el("i"), el("i"));
  stage.insertBefore(back, stage.firstChild);

  const name = el("div", "np-name"), heart = MD.button("np-heart", "heart", "Add to Liked songs", () => { const l = bar.querySelector(".like"); if (l) l.click(); });
  p.bigTitle.parentNode.insertBefore(name, p.bigTitle);
  name.parentNode.classList.add("np-words");
  name.append(p.bigTitle, heart);
  p.bigBy.classList.add("np-by");
  const onAlbum = el("p", "grey np-by np-album"), both = el("div", "np-who"); p.bigBy.after(both); both.append(p.bigBy, onAlbum);
  onAlbum.addEventListener("click", () => { const s = lib.now(); if (s && s.album) { leave(); lib.openAlbum(s); } });
  p.bigBy.addEventListener("click", ev => { const s = lib.now(); if (s && s.who) { leave(); lib.openArtist(lib.whoAt(ev, s)); } });

  const foot = el("div", "np-foot"), seek = el("div", "np-seek"), from = el("span", "", "0:00"), to = el("span", "", "0:00"), line = el("input", "line");
  line.type = "range"; line.min = 0; line.max = 1000; line.value = 0; line.setAttribute("aria-label", "Where in the song");
  seek.append(from, line, to);
  const round = (pic, label, run, cls) => MD.button("round-btn" + (cls ? " " + cls : ""), pic, label, run);
  const b = {
    cast: round("cast", "Play on another device", () => MD.cast && MD.cast.pick(b.cast), "np-cast"),
    more: round("sliders", "Sound and speed", () => moreMenu(), "np-more"),
    shuffle: round("shuffle", "Shuffle", () => p.shuffle.click(), "spare"),
    prev: round("prev", "Previous song", () => p.back.click()),
    play: round("play", "Play", () => p.play.click(), "np-play"),
    next: round("next", "Next song", () => p.next.click()),
    repeat: round("repeat", "Repeat", () => p.repeat.click(), "spare"),
    mute: round("loud", "Mute", () => p.mute.click())
  };
  const row = el("div", "np-keys"), a = el("div", "np-side"), mid = el("div", "np-mid"), z = el("div", "np-side end");
  const volBox = el("div", "np-vol"), vol = el("input", "line");
  vol.type = "range"; vol.min = 0; vol.max = 100; vol.setAttribute("aria-label", "Volume");
  vol.addEventListener("input", () => { p.vol.value = vol.value; p.vol.dispatchEvent(new Event("input", { bubbles: true })); });
  volBox.append(vol, b.mute);
  a.append(b.cast, b.more); mid.append(b.shuffle, b.prev, b.play, b.next, b.repeat); z.append(volBox);
  row.append(a, mid, z); foot.append(seek, row);

  const corner = el("div", "np-corner"), pill = el("div", "np-modes"), modes = {};
  pill.setAttribute("role", "group"); pill.setAttribute("aria-label", "What to show");
  [["art", "disc", "Artwork"], ["words", "singer", "Lyrics"], ["queue", "queue", "Queue"], ["visual", "wave", "Visualizer"]].forEach(([k, pic, label]) => {
    const m = modes[k] = MD.button("np-mode", pic, label, () => look(k)); m.dataset.tip = label; pill.appendChild(m);
  });
  const out = MD.button("round-btn np-leave", "leave", "Leave now playing", () => leave());
  out.dataset.opens = "big"; out.dataset.tip = "Leave now playing";
  corner.append(pill, out);
  stage.append(foot, corner);

  // ==== Artwork, Lyrics or Queue ==============================================================================
  let mode = kept("np", "art");
  if (!modes[mode]) mode = "art";
  const open = () => lib.big() && !lib.film();
  function dress() {
    body.dataset.np = mode;
    body.classList.toggle("q-on", mode === "queue");
    Object.keys(modes).forEach(k => modes[k].setAttribute("aria-pressed", k === mode));
  }
  /** Change what's beside the cover; the cover slides to its new place. */
  function look(to) {
    if (!modes[to]) return;
    const change = () => { mode = to; keep("np", to); dress(); MD.queueDrawn && MD.queueDrawn(); dispatchEvent(new Event("resize")); };
    if (!open() || to === mode) { change(); return; }
    const parts = [p.bigArt, name.parentNode], was = parts.map(e => e.getBoundingClientRect());
    change();
    if (still.matches) return;
    parts.forEach((e, i) => {
      const n = e.getBoundingClientRect(), o = was[i], k = i ? 1 : o.width / n.width;
      const x = o.left + o.width / 2 - (n.left + n.width / 2), y = o.top - n.top;
      if (Math.abs(x) + Math.abs(y) < 1) return;
      e.animate([{ transform: "translate(" + x + "px," + y + "px) scale(" + k + ")" }, { transform: "none" }], { duration: 460, easing: "cubic-bezier(.32,.72,0,1)" });
    });
    const beside = card.querySelector(mode === "queue" ? ".queue-side" : ".word-side");
    if ((mode === "words" || mode === "queue") && beside) beside.animate([{ opacity: 0, transform: "translateX(28px)" }, { opacity: 1, transform: "none" }], { duration: 420, delay: 60, easing: "cubic-bezier(.22,1,.36,1)", fill: "backwards" });
  }
  function leave() { if (lib.big()) p.cover.click(); }
  MD.np = { look, open, leave, mode: () => mode };

  // ==== The buttons hide when you sit back, and come up when you move ============================================
  const REST = 2800;
  let timer = 0, spot = "", moved = 0;
  const trying = () => !!stage.querySelector(".sync-box:not([hidden], .none)") && performance.now() - moved < 20000;      // seeing what a preset does takes a while
  const busy = () => trying() || foot.matches(":hover") || corner.matches(":hover") || !!document.querySelector(".menu, dialog[open]") || stage.contains(document.activeElement) && document.activeElement.matches(":focus-visible");
  function rest() { if (!open()) return; if (busy()) { timer = setTimeout(rest, 1200); return; } body.classList.add("np-idle"); }
  function stir() { moved = performance.now(); body.classList.remove("np-idle"); clearTimeout(timer); if (open()) timer = setTimeout(rest, REST); }
  stage.addEventListener("pointermove", ev => { const at = ev.screenX + "," + ev.screenY; if (at !== spot) { spot = at; stir(); } });
  stage.addEventListener("pointerdown", stir);
  stage.addEventListener("wheel", stir, { passive: true });
  stage.addEventListener("pointerleave", () => { if (open()) { clearTimeout(timer); timer = setTimeout(rest, 900); } });
  addEventListener("keydown", stir, true);

  // ==== The whole screen ========================================================================================
  function whole() {
    if (document.fullscreenElement) document.exitFullscreen();
    else root.requestFullscreen().catch(() => MD.toast("Full screen isn't available in this window."));
  }
  p.bigArt.addEventListener("dblclick", whole);
  addEventListener("keydown", ev => {
    if (!open() || ev.ctrlKey || ev.altKey || ev.metaKey || ev.defaultPrevented || /^(INPUT|TEXTAREA|SELECT)$/.test(ev.target.tagName) && ev.target.type !== "range") return;
    if (document.querySelector("dialog[open]")) return;
    if (ev.key === "f" || ev.key === "F") whole();
    else if (ev.key === "1") look("art"); else if (ev.key === "2") look("words"); else if (ev.key === "3") look("queue"); else if (ev.key === "4") look("visual");
  });
  function moreMenu() {
    const s = lib.now(), pl = MD.player;
    if (!s) return;
    const on = document.fullscreenElement;
    MD.menu([
      pl && { icon: "clock", words: "Speed: " + (pl.speed() === 1 ? "normal" : pl.speedWord(pl.speed())), run: () => setTimeout(() => pl.speedMenu(b.more), 0) },
      pl && { icon: "wave", words: "Sound: " + pl.sound(), run: () => setTimeout(() => pl.soundMenu(b.more), 0) },
      ...(MD.studio ? [...MD.studio.items(s), "-"] : []),
      { icon: "film", words: s.video ? "Play the music video" : "Get the music video", run: () => s.video ? p.video.click() : lib.getVideo(s) },
      { icon: "full", words: on ? "Back to the window" : "Fill the whole screen", run: whole }
    ].filter(Boolean), b.more, 0, 0, "This song");
  }

  // ==== Keeping it up to date ======================================================================================
  let held = false, layer = 0, pic = "", shown = false;
  line.addEventListener("input", () => { held = true; put(from, clock(line.value / 1000 * (media.duration || 0))); line.style.setProperty("--at", line.value / 10 + "%"); });
  line.addEventListener("change", () => { held = false; if (media.duration) media.currentTime = line.value / 1000 * media.duration; });
  function time() {
    if (held || !open()) return;
    const s = lib.now(), long = media.duration && isFinite(media.duration) ? media.duration : s && s.seconds || 0, at = media.currentTime || 0;
    put(from, clock(at)); put(to, clock(long));
    line.value = long ? at / long * 1000 : 0;
    line.style.setProperty("--at", (long ? at / long * 100 : 0) + "%");
    line.setAttribute("aria-valuetext", clock(at) + " of " + clock(long));
  }
  ["timeupdate", "durationchange", "seeked", "loadstart"].forEach(e => media.addEventListener(e, time));
  const same = (a_, b_) => {                          // this button looks the same as the one on the bar
    const on = a_.getAttribute("aria-pressed"), t = a_.title || a_.getAttribute("aria-label") || "";
    if (on !== null) b_.setAttribute("aria-pressed", on);
    if (b_.title !== t) { b_.title = t; b_.setAttribute("aria-label", t); }
    const u = a_.querySelector("use"), mine = b_.querySelector("use");
    if (u && mine && mine.getAttribute("href") !== u.getAttribute("href")) b_.replaceChildren(a_.querySelector("svg").cloneNode(true));
  };
  function sync() {
    same(p.play, b.play); same(p.shuffle, b.shuffle); same(p.repeat, b.repeat); same(p.mute, b.mute);
    const l = bar.querySelector(".like"), song = lib.now();
    put(onAlbum, song && song.album && song.album !== song.title ? song.album : ""); onAlbum.title = onAlbum.textContent ? lib.albumWords(song) : "";
    heart.hidden = !l;
    if (l) { heart.setAttribute("aria-pressed", l.getAttribute("aria-pressed") === "true"); if (heart.title !== l.title) { heart.title = l.title; heart.setAttribute("aria-label", l.title); } }
    vol.value = p.vol.value; vol.style.setProperty("--at", vol.value + "%");
    b.cast.hidden = !MD.cast;
    time();
  }
  const watch = new MutationObserver(sync);
  watch.observe(bar, { subtree: true, attributes: true, childList: true, attributeFilter: ["aria-pressed", "title"] });
  ["volumechange", "play", "pause", "loadstart"].forEach(e => media.addEventListener(e, sync));

  /** The cover behind everything, and its colour on the buttons. */
  function paint() {
    const s = lib.now();
    if (!s) return;
    const src = s.flags & 1 ? lib.address("art", s.file) : "";
    if (src !== pic) {
      pic = src;
      const next = () => {
        if (pic !== src) return;
        const on = back.children[layer = 1 - layer], off = back.children[1 - layer];
        on.style.backgroundImage = src ? "url(\"" + src + "\")" : "";
        on.classList.add("on"); off.classList.remove("on");
      };
      if (!src) next(); else { const img = new Image(); img.onload = img.onerror = next; img.src = src; }
    }
    toneOf(s).then(t => {
      if (lib.now() !== s) return;
      stage.style.setProperty("--np-accent", t ? "hsl(" + t.h + " " + Math.round(Math.max(.4, Math.min(.72, t.s)) * 100) + "% 76%)" : "#F1F1EF");
      document.dispatchEvent(new CustomEvent("md-tone", { detail: t }));
    });
  }
  media.addEventListener("loadstart", paint);

  const behind = () => [document.querySelector("main > .bar, .bar"), ...document.querySelectorAll("main > *:not(.bar)"), bar].filter(Boolean);
  function seen() {
    const now = open();
    body.classList.toggle("np-on", now);
    if (now === shown) return;
    shown = now;
    behind().forEach(e => { e.inert = now; });        // the Tab key stays in this view
    if (now) { dress(); sync(); paint(); stir(); dispatchEvent(new Event("resize")); }
    else {
      clearTimeout(timer); body.classList.remove("np-idle");
      if (document.fullscreenElement === root) document.exitFullscreen();
    }
  }
  new MutationObserver(seen).observe(stage, { attributes: true, attributeFilter: ["class", "hidden"] });
  MD.right(p.bigArt, () => lib.now() ? lib.songItems(lib.now()) : null);
  dress(); sync(); seen(); paint();
})();
