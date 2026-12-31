// Covers the way you like them. Two things: how all covers look in the app (Settings > General > Album covers), and a designer to
// change one: the picture, its colours, a frame, and words on it. What you design is saved into the songs themselves (undo is
// under Organize, Clean up), or with a playlist.
(function () {
  "use strict";
  const MD = window.MD, lib = MD && MD.lib, kit = MD && MD.kit;
  if (!lib || !kit || window.ON_PHONE) return;
  const { $, el, icon, put, plural, toast, lost, keep, kept } = MD, { go, btn, sheet, pick, wait } = kit, body = document.body, media = lib.media;

  // ==== How covers look ========================================================================================
  const LOOK = {
    shape: ["Shape", [["soft", "Soft"], ["square", "Square"], ["round", "Rounded"], ["circle", "Circle"], ["leaf", "Leaf"]]],
    edge: ["Around it", [["none", "Nothing"], ["line", "Thin line"], ["shadow", "Shadow"], ["glow", "Glow"], ["paper", "White frame"]]],
    tone: ["Colours", [["real", "As they are"], ["muted", "Muted"], ["warm", "Warm"], ["mono", "Black and white"]]],
    move: ["When you point at one", [["none", "Nothing"], ["lift", "Lifts up"], ["tilt", "Tilts in 3D"], ["shine", "Shines"]]],
    big: ["On the big player", [["cover", "The cover"], ["record", "Spinning record"], ["cd", "Spinning CD"], ["photo", "Instant photo"]]]
  };
  const first = k => LOOK[k][1][0][0], now = {};
  for (const k in LOOK) { const v = kept("cover-" + k, ""); now[k] = LOOK[k][1].some(x => x[0] === v) ? v : first(k); }
  const wear = () => { for (const k in LOOK) { if (now[k] === first(k)) body.removeAttribute("data-cover-" + k); else body.setAttribute("data-cover-" + k, now[k]); } };
  const set = (k, v) => { now[k] = v; keep("cover-" + k, v); wear(); };
  wear();
  const spin = () => body.toggleAttribute("data-spinning", !media.paused && !media.ended); ["play", "playing", "pause", "ended", "emptied"].forEach(e => media.addEventListener(e, spin));
  // tilting follows the mouse
  const TILT = ".as-grid .song, .l-card, .h-card, .a-card"; let tilted = null;
  addEventListener("pointermove", ev => {
    if (now.move !== "tilt" && now.move !== "shine") return;
    const c = ev.target.closest && ev.target.closest(TILT), a = c && c.querySelector(".art"); if (tilted && tilted !== a) { tilted.style.removeProperty("--rx"); tilted.style.removeProperty("--ry"); } tilted = a; if (!a) return;
    const r = a.getBoundingClientRect(), x = Math.max(0, Math.min(1, (ev.clientX - r.left) / r.width)), y = Math.max(0, Math.min(1, (ev.clientY - r.top) / r.height)); a.style.setProperty("--ry", (x - .5) * 22 + "deg"); a.style.setProperty("--rx", (.5 - y) * 22 + "deg"); a.style.setProperty("--sx", x * 100 + "%"); a.style.setProperty("--sy", y * 100 + "%");
  }, { passive: true });

  // ==== The designer ===========================================================================================
  const S = 1000, UI = '"Figtree", "Segoe UI", sans-serif';
  const FONTS = { clean: ["Clean", "700", UI], thin: ["Light", "300", '"Segoe UI Light", "Segoe UI", sans-serif'], serif: ["Bookish", "700", 'Georgia, "Times New Roman", serif'], fat: ["Poster", "400", 'Impact, "Arial Black", sans-serif'], type: ["Typewriter", "400", '"Courier New", monospace'], hand: ["Handwritten", "400", '"Segoe Print", "Ink Free", "Comic Sans MS", cursive'], script: ["Script", "400", '"Segoe Script", "Brush Script MT", cursive'] };
  const BASE = { zoom: 1, x: 0, y: 0, turn: 0, flip: false, light: 100, contrast: 100, colour: 100, warm: 0, blur: 0, two: "", dark: "#1b1030", bright: "#ffb27a", grain: 0, shade: 0, frame: "none", paper: "#f5f1e8", words: [] };
  const words = (o, t) => ({ text: t, font: "clean", size: 90, ink: "#ffffff", x: 70, y: 860, side: "left", caps: false, ...o });
  // ready-made ones to start from; the words are the album's own
  const IDEAS = {
    plain: ["Original", () => ({})],
    night: ["Night", () => ({ light: 72, contrast: 118, colour: 80, warm: -16, shade: 55, grain: 14 })],
    film: ["Old film", () => ({ light: 108, contrast: 86, colour: 72, warm: 26, grain: 34, shade: 30 })],
    mono: ["Black and white", () => ({ colour: 0, contrast: 124, grain: 20, shade: 24 })],
    duo: ["Two colours", () => ({ two: "on", contrast: 112 })],
    title: ["Big title", (t, a) => ({ blur: 6, light: 62, words: [words({ font: "fat", size: 190, y: 700, caps: true }, t), words({ size: 52, y: 890 }, a)] })],
    photo: ["Instant photo", (t, a) => ({ frame: "photo", light: 104, contrast: 94, colour: 88, warm: 12, words: [words({ font: "hand", size: 58, ink: "#2b2622", x: 500, y: 868, side: "center" }, t)] })],
    book: ["Paperback", (t, a) => ({ frame: "paper", colour: 82, words: [words({ font: "serif", size: 72, ink: "#26211c", x: 500, y: 856, side: "center" }, t), words({ font: "serif", size: 38, ink: "#6a6058", x: 500, y: 932, side: "center" }, a)] })],
    disc: ["Record", () => ({ frame: "record" })]
  };
  const noise = (() => { let c = null; return () => { if (c) return c; c = el("canvas"); c.width = c.height = 250; const g = c.getContext("2d"), d = g.createImageData(250, 250); for (let i = 0; i < d.data.length; i += 4) { const v = Math.random() * 255; d.data[i] = d.data[i + 1] = d.data[i + 2] = v; d.data[i + 3] = 255; } g.putImageData(d, 0, 0); return c; }; })();
  const rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));

  /** The picture itself, in a square of n: moved, coloured and shaded, but without frame or words. */
  function photo(o, img, n) {
    const c = el("canvas"); c.width = c.height = n; const g = c.getContext("2d", { willReadFrequently: o.two === "on" }), k = n / S;
    g.fillStyle = o.dark; g.fillRect(0, 0, n, n);
    if (img) {
      const w = img.naturalWidth || img.width, h = img.naturalHeight || img.height, fit = Math.max(n / w, n / h) * o.zoom, f = [];
      if (o.light !== 100) f.push("brightness(" + o.light + "%)"); if (o.contrast !== 100) f.push("contrast(" + o.contrast + "%)"); if (o.colour !== 100) f.push("saturate(" + o.colour + "%)"); if (o.blur) f.push("blur(" + o.blur * k + "px)");
      g.save(); g.filter = f.join(" ") || "none"; g.translate(n / 2 + o.x * k, n / 2 + o.y * k); g.rotate(o.turn * Math.PI / 180); if (o.flip) g.scale(-1, 1); const grow = o.blur ? 1 + o.blur * .006 : 1; g.imageSmoothingQuality = "high"; g.drawImage(img, -w * fit * grow / 2, -h * fit * grow / 2, w * fit * grow, h * fit * grow); g.restore();
    }
    if (o.two === "on") {
      const d = g.getImageData(0, 0, n, n), p = d.data, a = rgb(o.dark), b = rgb(o.bright);
      for (let i = 0; i < p.length; i += 4) { const v = (p[i] * .3 + p[i + 1] * .59 + p[i + 2] * .11) / 255; p[i] = a[0] + (b[0] - a[0]) * v; p[i + 1] = a[1] + (b[1] - a[1]) * v; p[i + 2] = a[2] + (b[2] - a[2]) * v; }
      g.putImageData(d, 0, 0);
    }
    if (o.warm) { g.globalCompositeOperation = "soft-light"; g.globalAlpha = Math.min(1, Math.abs(o.warm) / 100 * 1.2); g.fillStyle = o.warm > 0 ? "#ff8a1f" : "#1f6bff"; g.fillRect(0, 0, n, n); g.globalAlpha = 1; g.globalCompositeOperation = "source-over"; }
    if (o.shade) { const r = g.createRadialGradient(n / 2, n / 2, n * .28, n / 2, n / 2, n * .75); r.addColorStop(0, "rgba(0,0,0,0)"); r.addColorStop(1, "rgba(0,0,0," + o.shade / 100 + ")"); g.fillStyle = r; g.fillRect(0, 0, n, n); }
    if (o.grain) { g.globalCompositeOperation = "overlay"; g.globalAlpha = o.grain / 100 * .8; const t = g.createPattern(noise(), "repeat"); t.setTransform(new DOMMatrix().scale(Math.max(.5, k * 2))); g.fillStyle = t; g.fillRect(0, 0, n, n); g.globalAlpha = 1; g.globalCompositeOperation = "source-over"; }
    return c;
  }
  const said = w => w.caps ? w.text.toUpperCase() : w.text;
  /** Sets the font so that the words fit on the cover. Longer than two lines' worth gets smaller. */
  function type(g, w, k) { const f = FONTS[w.font] || FONTS.clean, room = (w.side === "center" ? 900 : S - w.x - 40) * k; let size = w.size * k; g.font = f[1] + " " + size + "px " + f[2]; const wide = Math.max(...said(w).split("\n").map(t => g.measureText(t).width), 1); if (wide > room) { size = Math.max(14 * k, size * room / wide); g.font = f[1] + " " + size + "px " + f[2]; } return size; }
  function draw(c, o, img) {
    const n = c.width, k = n / S, g = c.getContext("2d"); g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = 1; g.filter = "none"; g.shadowColor = "transparent"; g.clearRect(0, 0, n, n);
    const inside = { none: [0, 0, 1], line: [0, 0, 1], paper: [.12, .06, .76], photo: [.07, .06, .86], record: [.29, .29, .42] }[o.frame] || [0, 0, 1], p = photo(o, img, Math.round(n * (o.frame === "record" ? .42 : 1)));
    if (o.frame === "record") {
      g.fillStyle = o.paper; g.fillRect(0, 0, n, n); g.save(); g.beginPath(); g.arc(n / 2, n / 2, n * .465, 0, 7); g.shadowColor = "rgba(0,0,0,.4)"; g.shadowBlur = 40 * k; g.shadowOffsetY = 12 * k; g.fillStyle = "#121214"; g.fill(); g.restore();
      for (let r = .24; r < .455; r += .0052) { g.beginPath(); g.arc(n / 2, n / 2, n * r, 0, 7); g.strokeStyle = "rgba(255,255,255," + (.035 + .035 * Math.sin(r * 160)) + ")"; g.lineWidth = 1.6 * k; g.stroke(); }
      const s = g.createConicGradient(.5, n / 2, n / 2); [0, .5].forEach(a => { s.addColorStop(a + .02, "rgba(255,255,255,0)"); s.addColorStop(a + .1, "rgba(255,255,255,.2)"); s.addColorStop(a + .18, "rgba(255,255,255,0)"); }); g.beginPath(); g.arc(n / 2, n / 2, n * .46, 0, 7); g.fillStyle = s; g.fill();
      g.save(); g.beginPath(); g.arc(n / 2, n / 2, n * .21, 0, 7); g.clip(); g.drawImage(p, n * .29, n * .29, n * .42, n * .42); g.restore(); g.beginPath(); g.arc(n / 2, n / 2, n * .017, 0, 7); g.fillStyle = o.paper; g.fill();
    } else if (o.frame === "paper" || o.frame === "photo") {
      const [x, y, w] = inside, h = o.frame === "photo" ? .74 : .7; g.fillStyle = o.paper; g.fillRect(0, 0, n, n); g.drawImage(p, 0, n * (1 - h / w) / 2, n, n * h / w, n * x, n * y, n * w, n * h); g.strokeStyle = "rgba(0,0,0,.14)"; g.lineWidth = 2 * k; g.strokeRect(n * x, n * y, n * w, n * h);
    } else { g.drawImage(p, 0, 0); if (o.frame === "line") { g.strokeStyle = o.paper; g.lineWidth = 10 * k; g.strokeRect(42 * k, 42 * k, n - 84 * k, n - 84 * k); } }
    o.words.forEach(w => { if (!w.text.trim()) return; const size = type(g, w, k); g.textAlign = w.side; g.textBaseline = "alphabetic"; g.fillStyle = w.ink; const dark = rgb(w.ink).reduce((a, b) => a + b, 0) < 330; g.shadowColor = dark ? "transparent" : "rgba(0,0,0,.35)"; g.shadowBlur = 18 * k; said(w).split("\n").forEach((t, i) => g.fillText(t, w.x * k, w.y * k + i * size * 1.05)); g.shadowColor = "transparent"; });
  }
  const load = src => new Promise(done => { if (!src) return done(null); const i = new Image(); i.onload = () => done(i); i.onerror = () => done(null); i.src = src; });
  /** Four covers in one picture, for a playlist that has none of its own. */
  async function four(songs) {
    const seen = new Set(), pics = (await Promise.all(songs.filter(s => s.flags & 1 && !seen.has(s.album || s.file) && seen.add(s.album || s.file)).slice(0, 4).map(s => load(lib.address("art", s.file))))).filter(Boolean); if (!pics.length) return null; if (pics.length < 4) return pics[0];
    const c = el("canvas"), g = c.getContext("2d"); c.width = c.height = S; pics.forEach((p, i) => { const n = Math.min(p.naturalWidth, p.naturalHeight); g.drawImage(p, (p.naturalWidth - n) / 2, (p.naturalHeight - n) / 2, n, n, i % 2 * S / 2, (i >> 1) * S / 2, S / 2, S / 2); }); return c;
  }

  /** `it`: { songs, title, artist } for an album or a song, or { list, songs, title } for a playlist. */
  async function design(it) {
    const list = it.list, free = it.songs.filter(s => !(s.flags & 4)), sh = sheet("Design a cover", list ? "For the playlist “" + it.title + "”" : "“" + it.title + "”" + (it.artist ? " by " + it.artist : "") + (free.length > 1 ? ", for its " + plural(free.length, "song") : ""), "wide design");
    const box = el("div", "design-in"), stage = el("div", "design-stage"), c = el("canvas"), side = el("div", "design-side"), tabs = el("div", "tabs design-tabs"), panel = el("div", "design-panel"), ideas = el("div", "design-ideas"), drop = el("p", "grey design-tip", "Drag the picture or the words to move them. Scroll to zoom. Drop another picture on it to use that.");
    c.width = c.height = S; c.tabIndex = 0; c.setAttribute("role", "img"); c.setAttribute("aria-label", "Preview of the cover"); stage.append(c); side.append(tabs, panel); box.append(stage, side); sh.inside.append(ideas, box);
    let o = { ...BASE, words: [] }, img = null, was = null, tab = "picture", hot = -1, over = false, queued = false, idea = "plain"; const past = [];
    sh.onclose(() => { over = true; removeEventListener("paste", paste); });
    const paint = () => { if (queued || over) return; queued = true; requestAnimationFrame(() => { queued = false; draw(c, o, img); }); };
    const note = () => { past.push(JSON.stringify(o)); if (past.length > 40) past.shift(); back.disabled = false; };
    const back = btn("Undo", () => { const p = past.pop(); if (p) { o = JSON.parse(p); hot = Math.min(hot, o.words.length - 1); show(); paint(); } back.disabled = !past.length; }); back.disabled = true;
    const use = p => { if (!p) { toast("That picture couldn't be opened. Try a JPG or PNG."); return; } note(); img = p; o.zoom = 1; o.x = o.y = o.turn = 0; thumbs(); show(); paint(); };
    const file = f => { if (!f || !/^image\//.test(f.type)) return; const u = URL.createObjectURL(f); load(u).then(use); };
    const choose = () => { const i = el("input"); i.type = "file"; i.accept = "image/*"; i.addEventListener("change", () => file(i.files[0])); i.click(); };
    const paste = ev => { const f = [...(ev.clipboardData || {}).files || []].find(x => /^image\//.test(x.type)); if (f) { ev.preventDefault(); file(f); } }; addEventListener("paste", paste);
    stage.addEventListener("dragover", ev => { ev.preventDefault(); stage.classList.add("over"); }); stage.addEventListener("dragleave", () => stage.classList.remove("over")); stage.addEventListener("drop", ev => { ev.preventDefault(); ev.stopPropagation(); stage.classList.remove("over"); file(ev.dataTransfer.files[0]); });
    // moving things on the cover itself
    const where = ev => { const r = c.getBoundingClientRect(); return [(ev.clientX - r.left) / r.width * S, (ev.clientY - r.top) / r.height * S]; };
    const hit = (x, y) => { const g = c.getContext("2d"); for (let i = o.words.length - 1; i >= 0; i--) { const w = o.words[i], size = type(g, w, 1), lines = said(w).split("\n"), wide = Math.max(...lines.map(t => g.measureText(t).width)), left = w.side === "center" ? w.x - wide / 2 : w.x; if (w.text.trim() && x > left - 14 && x < left + wide + 14 && y > w.y - size && y < w.y + (lines.length - 1) * size * 1.05 + size * .3) return i; } return -1; };
    c.addEventListener("pointerdown", ev => { ev.preventDefault(); c.focus({ preventScroll: true }); const [x, y] = where(ev), i = hit(x, y); note(); c.setPointerCapture(ev.pointerId); const w = i >= 0 ? o.words[i] : null, a = w ? [w.x, w.y] : [o.x, o.y]; if (w) { hot = i; tab = "words"; show(); }
      const move = e => { const [p, q] = where(e); if (w) { w.x = Math.round(a[0] + p - x); w.y = Math.round(a[1] + q - y); if (w.side === "center" && Math.abs(w.x - 500) < 14) w.x = 500; } else { o.x = a[0] + p - x; o.y = a[1] + q - y; } paint(); }, up = () => { c.removeEventListener("pointermove", move); c.removeEventListener("pointerup", up); c.removeEventListener("pointercancel", up); }; c.addEventListener("pointermove", move); c.addEventListener("pointerup", up); c.addEventListener("pointercancel", up); });
    c.addEventListener("wheel", ev => { ev.preventDefault(); o.zoom = Math.max(.4, Math.min(5, o.zoom * Math.exp(-ev.deltaY * .001))); if (tab === "picture") show(); paint(); }, { passive: false });
    c.addEventListener("keydown", ev => { const d = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[ev.key]; if (!d) return; ev.preventDefault(); ev.stopPropagation(); const n = ev.shiftKey ? 20 : 4, w = tab === "words" && o.words[hot]; note(); if (w) { w.x += d[0] * n; w.y += d[1] * n; } else { o.x += d[0] * n; o.y += d[1] * n; } paint(); });

    // the controls
    const slide = (label, key, min, max, step = 1, on = o) => { const l = el("label", "design-row"), i = el("input", "line"), v = el("output"); i.type = "range"; i.min = min; i.max = max; i.step = step; i.value = on[key]; const at = () => { i.style.setProperty("--at", (i.value - min) / (max - min) * 100 + "%"); put(v, String(Math.round(i.value * (step < 1 ? 100 : 1)))); }; i.addEventListener("pointerdown", note); i.addEventListener("keydown", note); i.addEventListener("input", () => { on[key] = +i.value; at(); paint(); }); at(); l.append(el("span", "", label), i, v); return l; };
    const ink = (label, key, on = o) => { const l = el("label", "design-row ink"), i = el("input"); i.type = "color"; i.value = on[key]; i.addEventListener("click", note); i.addEventListener("input", () => { on[key] = i.value; paint(); }); l.append(el("span", "", label), i); return l; };
    const chips = (pairs, value, run, label) => { const d = el("div", "design-chips"); d.setAttribute("role", "group"); d.setAttribute("aria-label", label); pairs.forEach(([k, n]) => { const b = el("button", "chip", n); b.type = "button"; b.setAttribute("aria-pressed", k === value); b.addEventListener("click", () => { note(); run(k); show(); paint(); }); d.append(b); }); return d; };
    const PANELS = {
      picture: () => [chipRow(btn("Choose a picture…", choose, { icon: "pic" }), btn("Back to the old one", () => use(was)), btn("Flip", () => { note(); o.flip = !o.flip; paint(); })), slide("Zoom", "zoom", .4, 5, .01), slide("Turn", "turn", -180, 180), drop],
      colours: () => [slide("Light", "light", 20, 200), slide("Contrast", "contrast", 40, 200), slide("Colour", "colour", 0, 250), slide("Cold to warm", "warm", -100, 100), slide("Blur", "blur", 0, 60), slide("Grain", "grain", 0, 100), slide("Dark edges", "shade", 0, 100), chips([["", "Real colours"], ["on", "Two colours"]], o.two, v => { o.two = v; }, "Colours"), ...(o.two ? [ink("Dark parts", "dark"), ink("Light parts", "bright")] : [])],
      frame: () => [chips([["none", "None"], ["line", "Line"], ["paper", "Paper"], ["photo", "Instant photo"], ["record", "Record"]], o.frame, v => { o.frame = v; }, "Frame"), ...(o.frame !== "none" ? [ink("Its colour", "paper")] : [])],
      words: () => {
        const add = btn("Add words", () => { note(); o.words.push(words({ y: Math.max(140, 860 - o.words.length * 130) }, o.words.length ? it.artist || "Words" : it.title)); hot = o.words.length - 1; show(); paint(); }, { icon: "pen" }), w = o.words[hot]; if (!w) return [add, el("p", "grey", o.words.length ? "Click words on the cover to change them." : "The title, the artist, or anything you like.")];
        const t = el("textarea", "wide"); t.rows = 2; t.value = w.text; t.setAttribute("aria-label", "The words"); t.addEventListener("focus", note); t.addEventListener("input", () => { w.text = t.value.slice(0, 200); paint(); });
        const f = pick(Object.keys(FONTS).map(k => [k, FONTS[k][0]]), w.font, "Font"); f.addEventListener("change", () => { note(); w.font = f.value; paint(); });
        return [t, f, slide("Size", "size", 24, 360, 1, w), ink("Colour", "ink", w), chips([["left", "Left"], ["center", "Middle"]], w.side, v => { w.side = v; w.x = v === "center" ? 500 : 70; }, "Where"), chips([["", "As typed"], ["on", "CAPITALS"]], w.caps ? "on" : "", v => { w.caps = !!v; }, "Letters"), chipRow(add, btn("Remove these", () => { note(); o.words.splice(hot, 1); hot = o.words.length - 1; show(); paint(); }))];
      }
    };
    function chipRow(...b) { const d = el("div", "design-chips"); d.append(...b); return d; }
    const names = { picture: "Picture", colours: "Colours", frame: "Frame", words: "Words" };
    Object.keys(names).forEach(k => { const b = el("button", "", names[k]); b.type = "button"; b.dataset.tab = k; b.addEventListener("click", () => { tab = k; if (k === "words" && hot < 0) hot = o.words.length - 1; show(); }); tabs.append(b); });
    function show() { [...tabs.children].forEach(b => b.dataset.tab === tab ? b.setAttribute("aria-current", "true") : b.removeAttribute("aria-current")); panel.replaceChildren(...PANELS[tab]()); }
    function thumbs() {
      ideas.replaceChildren(...Object.keys(IDEAS).map(k => { const b = el("button", "design-idea"), p = el("canvas"); b.type = "button"; b.setAttribute("aria-pressed", k === idea); p.width = p.height = 148; const made = { ...BASE, words: [], ...tones(), ...IDEAS[k][1](it.title, it.artist || "") }; draw(p, made, img); b.append(p, el("span", "", IDEAS[k][0])); b.addEventListener("click", () => { note(); idea = k; o = { ...JSON.parse(JSON.stringify(made)), zoom: o.zoom, x: o.x, y: o.y, turn: o.turn, flip: o.flip }; hot = o.words.length - 1; [...ideas.children].forEach(x => x.setAttribute("aria-pressed", x === b)); show(); paint(); }); return b; }));
    }
    let tone = null; const tones = () => tone ? { dark: tone[0], bright: tone[1] } : {};
    const out = () => { const x = el("canvas"); x.width = x.height = S; draw(x, o, img); return x.toDataURL("image/jpeg", .92); };
    const save = btn(list ? "Use this cover" : free.length > 1 ? "Save to " + plural(free.length, "song") : "Save to the song", () => wait(save, "Saving…", () => list ? go("lists/cover", { id: list.id, picture: out() }) : go("song/cover", { files: free.map(s => s.file), picture: out() })).then(r => { if (r.ok === false) { sh.say(r.message, true); return; } sh.close(); toast(list ? r.message : "The new cover is on its way into " + (free.length > 1 ? "the songs" : "the song") + ". Undo is under Organize, Clean up."); if (list && MD.playlistsFresh) MD.playlistsFresh(); }).catch(lost), { main: true });
    const keepPic = btn("Save as a picture", () => { const a = el("a"); a.href = out(); a.download = ([it.artist, it.title].filter(Boolean).join(" - ") + " (cover).jpg").replace(/[<>:"/\\|?*]/g, " "); a.click(); toast("Saved in your Downloads folder."); });
    save.disabled = !list && !free.length; sh.foot(back, ...(list && list.cover ? [btn("Use the songs' covers", () => go("lists/cover", { id: list.id }).then(r => { sh.close(); toast(r.message); if (MD.playlistsFresh) MD.playlistsFresh(); }).catch(lost))] : []), keepPic, save);
    show(); const withArt = it.songs.find(s => s.flags & 1), [p, t] = await Promise.all([list ? list.cover ? load(MD.listCover(list)) : four(it.songs) : load(withArt ? lib.address("art", withArt.file) : ""), withArt && MD.toneOf ? MD.toneOf(withArt) : null, document.fonts.load("700 60px Figtree").catch(() => {})]);
    if (over) return; img = was = p; if (t) { const hex = (h, s, l) => { const x = el("canvas").getContext("2d"); x.fillStyle = "hsl(" + h + "," + s + "%," + l + "%)"; return x.fillStyle; }; tone = [hex(t.h, 60, 12), hex((t.h + 30) % 360, 85, 74)]; Object.assign(o, tones()); } if (!img) sh.say("There's no picture yet. Choose one, or start with words."); thumbs(); show(); paint();
  }
  const forSongs = (songs, title, artist) => design({ songs, title: title || (songs.length === 1 ? songs[0].title : songs[0].album) || "Cover", artist: artist || songs[0].home || songs[0].artist });

  // ==== In Settings ============================================================================================
  function tryOut(show) {                      // a few of your own covers, to see each choice at once
    if (show.children.length || body.dataset.page !== "controls") return; const seen = new Set();
    lib.songs().filter(s => s.flags & 1 && !seen.has(s.album) && seen.add(s.album)).slice(0, 4).forEach(s => { const d = el("div", "l-card"), a = el("div", "art"), i = el("img"); i.alt = ""; i.src = lib.address("art", s.file); a.append(i); d.append(a); show.append(d); });
  }
  function settings() {
    const rows = $("controlRows"); if (!rows || !rows.children.length) return; if ($("coverLooks")) { tryOut($("coverLooks").querySelector(".cover-try")); return; } const colours = [...rows.children].find(n => (n.querySelector("h3") || {}).textContent === "Colours"); if (!colours) return;
    const part = el("section", "choices"), show = el("div", "cover-try"); part.id = "coverLooks"; part.append(el("h3", "", "Album covers"), el("p", "grey", "How covers look everywhere in the app. To change the picture itself, right-click an album, a song or a playlist and choose Design a cover."));
    part.append(show); tryOut(show);
    for (const k in LOOK) part.append(row(k));
    colours.after(part); if (MD.newSettings) MD.newSettings();
  }
  function row(k) {
    const r = el("div", "set cover-set"), g = el("div", "design-chips"); g.setAttribute("role", "radiogroup"); g.setAttribute("aria-label", LOOK[k][0]); LOOK[k][1].forEach(([v, n]) => { const b = el("button", "chip", n); b.type = "button"; b.setAttribute("role", "radio"); b.setAttribute("aria-checked", now[k] === v); b.addEventListener("click", () => { set(k, v); [...g.children].forEach(x => x.setAttribute("aria-checked", x === b)); }); g.append(b); }); r.append(el("b", "", LOOK[k][0]), g); return r;
  }
  MD.draws.push(() => { if (lib.songs().length) settings(); }); document.addEventListener("md-page", settings);
  MD.covers = { design, forSongs, forList: (p, songs) => design({ list: p, songs, title: p.name }), draw, look: () => ({ ...now }), set, row, IDEAS, BASE };
})();
