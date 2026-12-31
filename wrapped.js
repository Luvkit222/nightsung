// Your Wrapped: a week, a month, a year or all along, as a show with your own music. wrapped.py works out the numbers.
// One ring runs through all of it: every spoke is a day you listened (an hour, on the slide about the time of day), as long as you
// listened. It moves from slide to slide, and what the slide is about lights up. The cover sits in the middle, like a record's label.
(function () {
  "use strict";
  const MD = window.MD, lib = MD && MD.lib, kit = MD && MD.kit;
  if (!lib || !kit || window.ON_PHONE || !MD.served) return;
  const { el, icon, put, num, plural, toast, lost, kept, keep, sure } = MD, { go, btn, wait } = kit;
  const calm = matchMedia("(prefers-reduced-motion: reduce)"), TAU = Math.PI * 2, FONT = '"Figtree", "Segoe UI Variable Display", "Segoe UI", system-ui, sans-serif';
  const mix = (a, b, t) => a + (b - a) * t, clamp = (v, a, b) => Math.max(a, Math.min(b, v)), out = t => 1 - Math.pow(1 - t, 3);
  const date = s => new Date(s + "T12:00"), said = (d, o) => d.toLocaleDateString(undefined, o), DAY = 864e5;
  const hourName = h => new Date(2020, 0, 1, h).toLocaleTimeString(undefined, { hour: "numeric" });
  const long = m => { const d = Math.floor(m / 1440), h = Math.floor(m % 1440 / 60); return d ? plural(d, "day") + (h ? " and " + plural(h, "hour") : "") : h ? plural(h, "hour") + (m % 60 ? " and " + plural(m % 60, "minute") : "") : plural(m, "minute"); };
  /** What a period is called. */
  function called(w) {
    if (w === "all") return "All your music";
    if (w.length === 4) return w;
    if (w.length === 7) return said(date(w + "-15"), { month: "long", year: "numeric" });
    const a = date(w), b = new Date(+a + 6 * DAY); return said(a, { month: "short", day: "numeric" }) + " to " + said(b, { month: "short", day: "numeric" });
  }
  const songOf = x => x && x.file && lib.find(x.file) || null;

  // ==== The ring ==============================================================================================
  /** One spoke for each day (a month each, over more than two years). {v: 0..1 each, at: day → spoke} */
  function spokes(r) {
    const a = date(r.start), n = Math.max(1, Math.round((date(r.end) - a) / DAY)), wide = n > 750 ? 30.44 : 1, sum = new Array(Math.ceil(n / wide)).fill(0);
    const at = d => clamp(Math.floor(Math.round((date(d) - a) / DAY) / wide), 0, sum.length - 1);
    Object.entries(r.days).forEach(([d, m]) => { sum[at(d)] += m; });
    const most = Math.max(1, ...sum); return { v: sum.map(m => Math.sqrt(m / most)), at, months: wide > 1 };
  }
  /** Draws it. o: {x, y, r, v, turn, grow 0..1, light: [from, to] or null, dim 0..1, hue, sat, alpha} */
  function ring(g, o) {
    const n = o.v.length, w = clamp(TAU * o.r / n * .56, 1.1, o.r * .2), lit = new Path2D(), rest = new Path2D();
    for (let i = 0; i < n; i++) {
      const a = -Math.PI / 2 + (i + .5) / n * TAU + o.turn, up = clamp(o.grow * 1.6 - i / n * .6, 0, 1), len = o.r * (.035 + .5 * o.v[i] * out(up)), c = Math.cos(a), s = Math.sin(a), on = o.light && i >= o.light[0] && i <= o.light[1];
      const p = on ? lit : rest; p.moveTo(o.x + c * o.r, o.y + s * o.r); p.lineTo(o.x + c * (o.r + len * (on ? 1.08 : 1)), o.y + s * (o.r + len * (on ? 1.08 : 1)));
    }
    g.save(); g.lineCap = n > 60 ? "butt" : "round"; g.lineWidth = w; g.globalAlpha = o.alpha == null ? 1 : o.alpha;
    g.strokeStyle = "hsl(" + o.hue + " " + o.sat + "% " + 66 + "% / " + mix(.92, .26, o.dim) + ")"; g.stroke(rest);
    if (o.light) { g.lineWidth = Math.max(w, o.light[0] === o.light[1] ? 5 : 2.6); g.strokeStyle = "#FFA24A"; g.shadowColor = "rgba(255,140,50,.8)"; g.shadowBlur = 18; g.stroke(lit); }
    g.restore();
  }
  const picture = s => new Promise(done => { if (!s || !(s.flags & 1)) return done(null); const i = new Image(); i.onload = () => done(i); i.onerror = () => done(null); i.src = lib.address("art", s.file); });
  function label(g, img, x, y, r, alpha) {
    if (!img || alpha <= 0) return; const n = Math.min(img.width, img.height);
    g.save(); g.globalAlpha = alpha; g.beginPath(); g.arc(x, y, r, 0, TAU); g.clip(); g.drawImage(img, (img.width - n) / 2, (img.height - n) / 2, n, n, x - r, y - r, r * 2, r * 2); g.restore();
  }

  // ==== The slides ============================================================================================
  function slides(r, say) {
    const days = spokes(r), hours = { v: (m => r.hours.map(h => Math.sqrt(h / m)))(Math.max(1, ...r.hours)) }, S = [], one = r.songs[0], first = r.artists[0];
    const add = (ring, song, make, more) => S.push(Object.assign({ ring, song: songOf(song), make, set: days, light: null, long: 7000 }, more));
    const cover = (x, cls) => { const s = songOf(x), a = el("span", "wr-art " + (cls || "")); a.append(icon("note")); if (s && s.flags & 1) { const i = el("img"); i.alt = ""; i.src = lib.address("art", s.file); a.append(i); } return a; };
    const text = (big, small, cls) => { const b = el("div", "wr-text " + (cls || "")); b.append(el("h2", "", big)); [].concat(small || []).filter(Boolean).forEach(t => b.append(typeof t === "string" ? el("p", "", t) : t)); return b; };
    const all = r.which === "all", part = r.which.length === 4 ? "year" : r.which.length === 7 ? "month" : "week", right = { x: .73, y: .52, r: .27 };
    const range = r.from === r.to ? "on " + said(date(r.from), { month: "long", day: "numeric" }) : "between " + said(date(r.from), { month: "long", day: "numeric", year: all ? "numeric" : undefined }) + " and " + said(date(r.to), { month: "long", day: "numeric", year: all ? "numeric" : undefined });

    add({ x: .5, y: .5, r: .31 }, one, () => { const b = text(all ? "Everything you've played" : part === "week" ? "Your week" : called(r.which), [plural(r.plays, "play") + " " + range + ". Every line around this is one " + (days.months ? "month" : "day") + "."], "mid open"); return b; }, { long: 5500, open: true });
    add({ x: .5, y: .5, r: .43 }, one, () => {
      const b = el("div", "wr-text mid"), n = el("div", "wr-num", "0"); b.append(n, el("p", "wr-lead", r.minutes === 1 ? "minute of music" : "minutes of music"), el("p", "", r.minutes > 119 ? "That's " + long(r.minutes) + " without a break." : ""));
      if (r.was && r.was.minutes > Math.max(9, r.minutes * .2)) { const d = Math.round((r.minutes / r.was.minutes - 1) * 100); b.append(el("p", "", d ? (d > 300 ? "Over " + Math.floor(r.minutes / r.was.minutes) + " times as much as in " : Math.abs(d) + "% " + (d > 0 ? "more" : "less") + " than in ") + (part === "week" ? "the week before" : called(r.was.which)) + "." : "Just as much as in " + called(r.was.which) + ".")); }
      b.start = () => { if (calm.matches) return put(n, num(r.minutes)); const t0 = performance.now(), step = t => { const k = clamp((t - t0) / 2200, 0, 1); put(n, num(Math.round(r.minutes * out(k)))); if (k < 1 && n.isConnected) requestAnimationFrame(step); }; requestAnimationFrame(step); };
      return b;
    });
    if (!all || r.days_n > 30) { const at = new Date(r.first.when * 1000); add(right, r.first, () => text(r.first.title, [r.first.artist, (r.earlier ? "The first song of your " + part : "The first song that was counted") + ", on " + said(at, { weekday: "long", month: "long", day: "numeric", year: all ? "numeric" : undefined }) + " at " + at.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" }) + "."]), { light: [days.at(r.from), days.at(r.from)], pic: true }); }
    const list = (title, rows, round) => { const b = el("div", "wr-text"), ol = el("ol", "wr-list"); b.append(el("h2", "small", title)); rows.forEach((x, i) => { const li = el("li"), w = el("span", "grow"); li.style.setProperty("--n", rows.length - 1 - i); w.append(el("b", "", x.title || x.name), el("small", "", x.sub)); li.append(el("i", "", String(i + 1)), cover(x, round ? "round" : ""), w); ol.append(li); }); b.append(ol); return b; };
    if (r.songs.length > 1) add({ x: .8, y: .5, r: .3 }, one, () => list("The songs you kept coming back to", r.songs.map(s => ({ title: s.title, file: s.file, sub: s.artist + ", " + plural(s.n, "play") }))), { long: 9000 });
    add({ x: .7, y: .5, r: .3 }, one, () => text(one.title, [one.artist, "Your most played song. You heard it " + plural(one.n, "time") + (one.minutes > 1 ? ", " + long(one.minutes) + " in all" : "") + "."], "big"), { pic: true, long: 9000 });
    if (r.artists.length > 1) add({ x: .84, y: .56, r: .33 }, first, () => list("Your artists", r.artists.map(a => ({ name: a.name, file: a.file, sub: plural(a.minutes, "minute") + ", " + plural(a.n, "play") })), true), { long: 9000 });
    if (r.genres.length > 2 && r.genre_known > .3) add({ x: .82, y: .44, r: .24 }, r.songs[1] || one, () => {
      const b = el("div", "wr-text"), box = el("div", "wr-genres"), most = r.genres[0].share; b.append(el("h2", "small", "Mostly " + r.genres[0].name));
      r.genres.forEach((g, i) => { const d = el("div"); d.style.setProperty("--n", i); d.style.setProperty("--w", Math.max(.06, g.share / most)); d.append(el("i"), el("b", "", g.name), el("span", "", Math.round(g.share * 100) + "%")); box.append(d); });
      b.append(box); if (r.genre_known < .9) b.append(el("p", "", "Going by the songs whose genre is known.")); return b;
    });
    if (r.days_n > 1) { const d = date(r.big.day); add(right, r.big.song, () => text(said(d, { month: "long", day: "numeric", year: all ? "numeric" : undefined }), ["Your biggest day: " + long(r.big.minutes) + " of music on one " + said(d, { weekday: "long" }) + ".", r.big.song.title + " by " + r.big.song.artist + " was the song of that day."]), { light: [days.at(r.big.day), days.at(r.big.day)], pic: true }); }
    const peak = r.hours.indexOf(Math.max(...r.hours)); add({ x: .72, y: .52, r: .25 }, r.songs[2] || one, () => text("Around " + hourName(peak), ["That's when you listen most. Here every line is an hour of the day, with midnight at the top."]), { set: hours, light: [peak, peak], clock: true });
    if (r.run.days > 2) { const a = date(r.run.from), b = new Date(+a + (r.run.days - 1) * DAY), iso = d => new Date(d - d.getTimezoneOffset() * 6e4).toISOString().slice(0, 10); add({ x: .28, y: .5, r: .26 }, r.songs[3] || one, () => text(plural(r.run.days, "day") + " in a row", ["Music every single day, from " + said(a, { month: "long", day: "numeric" }) + " to " + said(b, { month: "long", day: "numeric" }) + ".", r.days_n > r.run.days ? "You listened on " + plural(r.days_n, "day") + " in all." : ""], "right"), { light: [days.at(r.run.from), days.at(iso(b))] }); }
    if (r.new_songs > 4) add({ x: .5, y: .5, r: .4 }, r.songs[4] || one, () => text(num(r.new_songs) + " new songs", ["You'd never played them before" + (r.new_artists > 1 ? ", and " + num(r.new_artists) + " artists were new to you too" : "") + "."], "mid"));
    add({ x: .5, y: .5, r: .46 }, first, () => text(r.you.name, [r.you.words], "mid big"), { long: 9000, you: true });
    S.push({ ring: { x: .5, y: .5, r: .62 }, song: songOf(one), set: days, light: null, long: 0, faint: true, make: () => last(r, say) });
    return S;
  }

  // ==== The picture at the end ==================================================================================
  const SHAPES = { story: [1080, 1920, "Tall, for stories"], post: [1080, 1350, "Post"] };
  function cut(x, t, most) { t = String(t || ""); if (x.measureText(t).width <= most) return t; while (t.length > 1 && x.measureText(t + "…").width > most) t = t.slice(0, -1); return t.trimEnd() + "…"; }
  function card(c, r, shape, pics, tone) {
    const [w, h] = SHAPES[shape], g = c.getContext("2d"), tall = shape === "story", m = 80, hue = tone ? tone.h : 28, sat = tone ? Math.round(clamp(tone.s, .3, .6) * 100) : 24, light = "#F6F4F0", dim = "rgba(246,244,240,.68)";
    c.width = w; c.height = h; const back = g.createLinearGradient(0, 0, w * .5, h); back.addColorStop(0, "hsl(" + hue + " " + sat + "% 17%)"); back.addColorStop(1, "hsl(" + hue + " " + Math.round(sat * .7) + "% 6%)"); g.fillStyle = back; g.fillRect(0, 0, w, h);
    const f = (s, b) => { g.font = b + " " + s + "px " + FONT; }, write = (t, x, y, most, al) => { g.textAlign = al || "left"; g.fillText(most ? cut(g, t, most) : t, x, y); };
    const R = tall ? 250 : 178, cy = tall ? 500 : 336; ring(g, { x: w / 2, y: cy, r: R, v: spokes(r).v, turn: 0, grow: 1, light: null, dim: 0, hue, sat: sat + 20 }); label(g, pics[0], w / 2, cy, R * .86, 1);
    if (!pics[0]) { g.fillStyle = "rgba(255,255,255,.06)"; g.beginPath(); g.arc(w / 2, cy, R * .86, 0, TAU); g.fill(); }
    let y = tall ? 1010 : 716; f(tall ? 92 : 74, 700); g.fillStyle = light; write(r.which === "all" ? "All my music" : r.which.length === 10 ? "My week" : "My " + called(r.which), w / 2, y, w - m * 2, "center");
    f(tall ? 40 : 34, 500); g.fillStyle = dim; y += tall ? 62 : 52; write(num(r.minutes) + " minutes, " + r.you.name.replace(/^The /, "the "), w / 2, y, w - m * 2, "center");
    const col = (w - m * 2 - 50) / 2, step = tall ? 96 : 70; y += tall ? 118 : 86; [["Songs", r.songs.map(s => s.title)], ["Artists", r.artists.map(a => a.name)]].forEach(([t, rows], k) => {
      const x = m + k * (col + 50); f(tall ? 34 : 30, 500); g.fillStyle = dim; write(t, x, y);
      rows.slice(0, 5).forEach((s, i) => { const at = y + (tall ? 72 : 56) + i * step; f(tall ? 40 : 34, 700); g.fillStyle = "#FFA24A"; write(String(i + 1), x, at); f(tall ? 40 : 34, 600); g.fillStyle = light; write(s, x + 46, at, col - 46); });
    });
    f(28, 600); g.fillStyle = dim; write("Nightsung", w / 2, h - (tall ? 90 : 50), 0, "center");
  }
  function last(r, say) {
    const b = el("div", "wr-last"), c = el("canvas"), side = el("div", "wr-last-side"); let shape = SHAPES[kept("wrap-shape", "story")] ? kept("wrap-shape", "story") : "story", pics = null, tone = null;
    c.setAttribute("role", "img"); c.setAttribute("aria-label", "Your Wrapped as a picture: " + num(r.minutes) + " minutes, most played " + r.songs[0].title + " by " + r.songs[0].artist);
    const paint = () => { if (pics) card(c, r, shape, pics, tone); }, blob = () => new Promise((ok, no) => c.toBlob(x => x ? ok(x) : no(new Error("no picture")), "image/png"));
    const shapes = el("div", "wr-shapes"); Object.entries(SHAPES).forEach(([k, s]) => { const x = el("button", "", s[2]); x.type = "button"; x.setAttribute("aria-pressed", k === shape); x.addEventListener("click", () => { shape = k; keep("wrap-shape", k); shapes.querySelectorAll("button").forEach(y => y.setAttribute("aria-pressed", y === x)); paint(); }); shapes.append(x); });
    side.append(el("h2", "small", "Take it with you"), shapes,
      btn("Save picture", () => blob().then(x => { const a = el("a"); a.href = URL.createObjectURL(x); a.download = "Nightsung Wrapped " + r.which + ".png"; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 6e4); say("Saved in your Downloads folder."); }).catch(() => say("The picture couldn't be saved.")), { main: true, icon: "down" }),
      btn("Copy picture", () => navigator.clipboard.write([new ClipboardItem({ "image/png": blob() })]).then(() => say("Copied. Paste it anywhere.")).catch(() => say("It couldn't be copied. Save it instead.")), { icon: "copy" }),
      btn("Make a playlist of these songs", ev => { const files = r.songs.map(s => s.file).filter(Boolean); if (!files.length) return say("None of these songs are on this PC yet."); go("lists/save", { name: "Wrapped " + called(r.which), files }).then(x => say(x && x.ok === false ? x.message : "Saved under Playlists.")).catch(() => say("It couldn't be saved.")); }, { icon: "lines" }),
      btn("Watch it again", () => b.again && b.again(), { icon: "again" }));
    b.append(c, side);
    Promise.all([picture(songOf(r.songs[0])), MD.toneOf && songOf(r.songs[0]) ? MD.toneOf(songOf(r.songs[0])) : null, ...["500 30px Figtree", "600 30px Figtree", "700 30px Figtree"].map(f => document.fonts.load(f).catch(() => 0))]).then(x => { pics = [x[0]]; tone = x[1]; paint(); });
    return b;
  }

  // ==== The show ==============================================================================================
  let open_ = null;
  function show(r) {
    if (open_) open_.close();
    const d = el("dialog", "wr"), sky = el("canvas"), hold = el("div", "wr-hold"), bars = el("div", "wr-bars"), tools = el("div", "wr-tools"), told = el("p", "wr-told"); told.setAttribute("role", "status"); d.setAttribute("aria-label", "Your Wrapped: " + called(r.which));
    let tellAt = 0; const say = t => { put(told, t); told.classList.add("on"); clearTimeout(tellAt); tellAt = setTimeout(() => told.classList.remove("on"), 3200); };
    const S = slides(r, say), g = sky.getContext("2d"), was = !lib.media.paused; if (was) lib.media.pause();
    let at = -1, begun = 0, spent = 0, paused = false, raf = 0, over = false, lastT = 0, turn = 0, quiet = kept("wrap-quiet", "") === "1";
    const now = { x: .5, y: .5, r: .05, hue: 28, sat: 40, dim: 0, grow: 0, alpha: 1, back: 9 }, want = { hue: 28, sat: 40 }, pics = []; let set = null, swap = null, clock = 0;
    // ---- its music: a bit out of the middle of a song, one fading into the next
    let voice = null; const level = () => quiet ? 0 : clamp(lib.media.volume, .05, 1) * .8;
    function fade(a, to, end) { clearInterval(a.fading); const from = a.volume, t0 = performance.now(); a.fading = setInterval(() => { const k = clamp((performance.now() - t0) / 900, 0, 1); a.volume = clamp(mix(from, to, k), 0, 1); if (k >= 1) { clearInterval(a.fading); if (end) { a.pause(); a.removeAttribute("src"); a.load(); } } }, 40); }
    function sound(s) {
      if (voice && s && voice.file === s.file) return; if (!s) return;
      if (voice) fade(voice, 0, true);
      const a = voice = new Audio(lib.address("file", s.file)); a.file = s.file; a.volume = 0; a.addEventListener("loadedmetadata", () => { if (isFinite(a.duration) && a.duration > 60) a.currentTime = a.duration * .34; }, { once: true });
      if (!paused) a.play().then(() => { if (a === voice) fade(a, level()); }).catch(() => {});
    }
    // ---- from one to the next
    S.forEach(() => { const b = el("span"); b.append(el("i")); bars.append(b); });
    function to(n) {
      if (n < 0) n = 0; if (n >= S.length || n === at) return;
      const s = S[n], old = [...hold.children], page = s.make(); at = n; begun = performance.now(); spent = 0;
      old.forEach(x => { if (x.classList.contains("out") || calm.matches) return x.remove(); x.classList.replace("in", "out"); setTimeout(() => x.remove(), 320); });
      page.classList.add("in"); page.again = () => { at = -1; to(0); }; hold.append(page); if (page.start) page.start();
      [...bars.children].forEach((b, i) => { b.firstChild.style.transform = "scaleX(" + (i < n ? 1 : 0) + ")"; });
      if (s.set !== set) { swap = { set: s.set, t: performance.now() }; if (!set) { set = s.set; swap = null; } }
      d.classList.toggle("end", n === S.length - 1); sound(s.song);
      if (s.pic) picture(s.song).then(i => { if (at === n && !over) pics.push({ img: i, a: 0, n }); });
      (MD.toneOf && s.song ? MD.toneOf(s.song) : Promise.resolve(null)).then(t => { if (at === n) { want.hue = t ? t.h : 28; want.sat = t ? clamp(Math.round(t.s * 100), 30, 62) : 26; } }).catch(() => {});
      put(live, page.textContent);
    }
    const next = () => to(at + 1), back = () => { if (performance.now() - begun > 2500 && !S[at].last) { const n = at; at = -1; to(n); } else to(at - 1); };
    const live = el("p", "sr-only"); live.setAttribute("aria-live", "polite");
    function pause(on) { paused = on; if (on) spent += performance.now() - begun; else begun = performance.now(); d.classList.toggle("paused", on); pBtn.replaceChildren(icon(on ? "play" : "pause")); pBtn.setAttribute("aria-label", on ? "Go on" : "Pause"); if (voice) on ? voice.pause() : voice.play().catch(() => {}); }
    const pBtn = MD.button("btn round", "pause", "Pause", () => pause(!paused)), mBtn = MD.button("btn round", quiet ? "quiet" : "loud", quiet ? "Sound on" : "Sound off", () => { quiet = !quiet; keep("wrap-quiet", quiet ? "1" : ""); mBtn.replaceChildren(icon(quiet ? "quiet" : "loud")); mBtn.setAttribute("aria-label", quiet ? "Sound on" : "Sound off"); if (voice) fade(voice, level()); });
    const prev = MD.button("wr-side left", "back", "The one before", back), fwd = MD.button("wr-side right", "back", "The next one", next);
    tools.append(pBtn, mBtn, MD.button("btn round", "cross", "Close", () => d.close()));
    d.append(sky, hold, bars, prev, fwd, tools, told, live);
    hold.addEventListener("click", ev => { if (ev.target.closest("button, canvas, a")) return; ev.clientX < innerWidth * .3 ? back() : next(); });
    d.addEventListener("keydown", ev => { ev.stopPropagation(); if (ev.key === "ArrowRight") next(); else if (ev.key === "ArrowLeft") back(); else if (ev.key === " " && !ev.target.closest("button")) { ev.preventDefault(); pause(!paused); } });
    d.addEventListener("close", () => { over = true; open_ = null; cancelAnimationFrame(raf); if (voice) fade(voice, 0, true); d.remove(); if (was) lib.media.play().catch(() => {}); });
    // ---- each frame
    function frame(t) {
      if (over) return; raf = requestAnimationFrame(frame);
      const dt = clamp((t - lastT) / 1000, 0, .05), s = S[at], W = d.clientWidth, H = d.clientHeight, q = Math.min(2, devicePixelRatio || 1); lastT = t;
      if (sky.width !== Math.round(W * q) || sky.height !== Math.round(H * q)) { sky.width = Math.round(W * q); sky.height = Math.round(H * q); }
      const e = calm.matches ? 1 : 1 - Math.exp(-dt * 3.4), small = W < 820, R = s.ring;
      now.x = mix(now.x, small ? .5 : R.x, e); now.y = mix(now.y, small && R.x !== .5 ? .3 : R.y, e); now.r = mix(now.r, small && R.x !== .5 ? .2 : R.r, e); now.dim = mix(now.dim, s.light ? 1 : 0, e); now.alpha = mix(now.alpha, s.faint ? .16 : R.x === .5 && !s.open ? .62 : 1, e);
      let dh = (want.hue - now.hue + 540) % 360 - 180; now.hue = (now.hue + dh * e * .7 + 360) % 360; now.sat = mix(now.sat, want.sat, e);
      if (swap) { const k = clamp((t - swap.t) / 380, 0, 1); now.grow = 1 - k; if (k >= 1) { set = swap.set; swap = null; turn = 0; } } else now.grow = calm.matches ? 1 : Math.min(1, now.grow + dt / 1.5);
      clock = mix(clock, s.clock && !swap ? 1 : 0, e); if (!s.clock && !calm.matches) turn += dt * .035;
      g.setTransform(q, 0, 0, q, 0, 0);
      const hue = Math.round(now.hue), sat = Math.round(now.sat), min = Math.min(W, H), x = now.x * W, y = now.y * H, r_ = now.r * min;
      g.fillStyle = "hsl(" + hue + " " + Math.round(sat * .7) + "% 6%)"; g.fillRect(0, 0, W, H);
      const b = g.createRadialGradient(x, y, 0, x, y, Math.max(W, H) * .8); b.addColorStop(0, "hsl(" + hue + " " + sat + "% 21%)"); b.addColorStop(1, "hsl(" + hue + " " + sat + "% 6% / 0)"); g.fillStyle = b; g.fillRect(0, 0, W, H);
      for (let i = pics.length - 1; i >= 0; i--) { const p = pics[i]; p.a = clamp(p.a + (p.n === at ? dt * 1.8 : -dt * 2.6), 0, 1); if (!p.a && p.n !== at) { pics.splice(i, 1); continue; } label(g, p.img, x, y, r_ * .87, p.a); }
      ring(g, { x, y, r: r_, v: set.v, turn: s.clock ? 0 : turn, grow: now.grow, light: swap ? null : s.light && s.set === set ? s.light : null, dim: now.dim, hue, sat: sat + 18, alpha: now.alpha });
      if (clock > .02) { g.save(); g.globalAlpha = clock * .8; g.fillStyle = "#F6F4F0"; g.font = "500 16px " + FONT; g.textAlign = "center"; g.textBaseline = "middle"; [0, 6, 12, 18].forEach(h => { const a = -Math.PI / 2 + (h + .5) / 24 * TAU; g.fillText(hourName(h), x + Math.cos(a) * r_ * .76, y + Math.sin(a) * r_ * .82); }); g.restore(); }
      if (s.long && !paused && !document.hidden && !calm.matches) { const k = (spent + t - begun) / s.long; bars.children[at].firstChild.style.transform = "scaleX(" + clamp(k, 0, 1) + ")"; if (k >= 1) next(); } else if (!s.long) bars.children[at].firstChild.style.transform = "scaleX(1)";
    }
    document.body.append(d); d.tabIndex = -1; d.showModal(); d.focus(); open_ = d; d.wr = { to, at: () => at, n: S.length, pause }; to(0); lastT = performance.now(); raf = requestAnimationFrame(frame);
  }
  function start(which) { return go("wrapped", { which }).then(r => { if (!r.plays) return toast(r.message || "There's nothing in " + called(which) + " yet. Play some songs first."); show(r); }).catch(lost); }

  // ==== Choosing what to look at ================================================================================
  function choose() {
    const sh = kit.sheet("Your Wrapped", "What you've listened to, as a show with your own music. All of it is worked out on this PC.", "wide wr-sheet"), grid = el("div", "wr-pick"), early = el("div", "wr-early"), spot = el("section", "wr-spot"); sh.inside.append(grid, early, spot);
    function draw(c) {
      const year = c.years[0] || { id: String(new Date().getFullYear()), minutes: 0 }, month = c.months[0] || { id: "", minutes: 0 }, one = (title, p, sub) => { const b = el("button", "wr-choice"); b.type = "button"; b.disabled = !p.minutes; b.append(el("b", "", title), el("span", "grey", p.minutes ? num(p.minutes) + " minutes" : "Nothing yet")); b.addEventListener("click", () => { sh.close(); start(p.id); }); return b; };
      grid.replaceChildren(one(year.id, year), one(month.id ? said(date(month.id + "-15"), { month: "long" }) : "This month", month), one("This week", c.week), one("All time", c.all));
      const old = [...c.years.slice(1), ...c.months.slice(1)]; early.hidden = !old.length;
      if (old.length) { const s = el("select"); s.setAttribute("aria-label", "An earlier year or month"); s.append(...old.map(p => { const o = el("option", "", called(p.id) + ", " + num(p.minutes) + " minutes"); o.value = p.id; return o; })); early.replaceChildren(el("span", "grey", "Earlier"), s, btn("Watch", () => { sh.close(); start(s.value); })); }
      const sp = c.spotify, words = el("div", "grow"), add = btn(sp.plays ? "Add another file…" : "Choose the file…", () => wait(add, "Reading…", () => go("wrapped/bring", {})).then(r => { if (r && r.message) toast(r.message); load(); }).catch(lost), { icon: "folder" }), acts = el("div", "wr-acts"); acts.append(add);
      words.append(el("b", "", "Your Spotify history"), el("p", "grey", sp.plays ? num(sp.plays) + " plays, from " + said(new Date(sp.from * 1000), { month: "long", year: "numeric" }) + " to " + said(new Date(sp.to * 1000), { month: "long", year: "numeric" }) + "." : (c.own ? "Nightsung has counted since " + said(new Date(c.own * 1000), { month: "long", day: "numeric", year: "numeric" }) + ". " : "") + "Bring in what you played on Spotify before that, and it all counts."));
      if (sp.plays) acts.append(btn("Take it out", () => sure("Take your Spotify history out?", "The numbers go back to what you played in Nightsung. The file from Spotify stays where it is, so you can add it again.", "Take it out").then(y => y && go("wrapped/forget", {}).then(r => { toast(r.message); load(); }).catch(lost))));
      const how = el("details"), ol = el("ol"), page = el("a", "", "Spotify's privacy page"); page.href = "https://www.spotify.com/account/privacy/"; page.target = "_blank"; page.rel = "noopener noreferrer"; const li = el("li"); li.append("Open ", page, " and sign in.");
      ol.append(li, el("li", "", "Under “Download your data”, tick “Account data” for the last year, which takes a few days. Or tick “Extended streaming history” for all of it, which can take 30 days."), el("li", "", "Click “Request data”, and confirm it in the email they send you."), el("li", "", "When the .zip arrives, choose it here. It doesn't need unpacking."));
      how.append(el("summary", "", "How to get it"), ol, el("p", "grey", "Only the songs, the times and how long you listened are kept, on this PC. Where you were and which device you used are left out.")); how.open = !sp.plays;
      spot.replaceChildren(words, acts, how);
    }
    const load = () => go("wrapped/choices", {}).then(draw).catch(lost); load(); return sh;
  }
  MD.wrapped = { choose, start, show };

  // ---- where it's found: the menu, "Your music story", and Home around New Year
  const liked = document.querySelector('.bar [data-lib="liked"]'), side = el("button", "side-only wr-menu"); side.type = "button"; side.append(icon("wrap"), el("span", "", "Wrapped")); side.addEventListener("click", choose); if (liked) { side.className = liked.className + " wr-menu"; liked.after(side); }
  const story = [...document.querySelectorAll(".is-latest.for-health")].find(s => /music story/i.test((s.querySelector("h2") || {}).textContent || "")); if (story) story.querySelector(".head").append(btn("Your Wrapped", choose, { icon: "wrap" }));
  const day = new Date(), y = String(day.getMonth() === 11 ? day.getFullYear() : day.getFullYear() - 1); let asked = false;
  const offer = () => {
    if (asked || !(day.getMonth() === 11 || !day.getMonth()) || kept("wrap-seen", "") === y || document.body.dataset.page !== "home" || !MD.connected()) return;
    const home = document.querySelector(".home .home-in"); if (!home) return; asked = true;
    go("wrapped/choices", {}).then(c => {
      const p = c.years.find(x => x.id === y); if (!p || p.minutes < 30) return;
      const s = el("div", "recap-strip"), w = el("span", "grow"), off = () => { keep("wrap-seen", y); s.remove(); };
      w.append(el("b", "", "Your " + y + " Wrapped"), el("span", "grey", num(p.minutes) + " minutes of music" + (c.spotify.plays ? "" : " in Nightsung. Your Spotify history can be added") + ".")); s.append(icon("wrap"), w, btn("Watch it", () => { off(); start(y); }, { main: true }), MD.button("btn round", "cross", "Hide", off)); home.before(s);
    }).catch(() => {});
  };
  MD.draws.push(offer); document.addEventListener("md-page", offer);
})();
