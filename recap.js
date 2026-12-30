/* Your month as a picture: your top songs and artists, to keep or to share. The numbers come from your music
   story (plays.py). The picture is drawn here, on this PC; nothing is sent anywhere. */
(() => {
  "use strict";
  const MD = window.MD, lib = MD && MD.lib, kit = MD && MD.kit;
  if (!lib || !kit || !MD.served) return;
  const { el, icon, num, plural, toast, lost, kept, keep } = MD, { btn, go } = kit;
  const FONT = '"Figtree", "Segoe UI Variable Display", "Segoe UI", system-ui, sans-serif';
  const month = k => new Date(k + "-15T12:00"), nameOf = (k, o) => month(k).toLocaleDateString(undefined, o);
  const SHAPES = { story: { w: 1080, h: 1920, name: "Tall, for stories" }, post: { w: 1080, h: 1350, name: "Post" } };

  const loadPic = s => new Promise(done => {
    if (!s || !(s.flags & 1)) return done(null);
    const img = new Image(); img.onload = () => done(img); img.onerror = () => done(null); img.src = lib.address("art", s.file);
  });
  function cut(x, text, most) {
    text = String(text || "");
    if (x.measureText(text).width <= most) return text;
    while (text.length > 1 && x.measureText(text + "…").width > most) text = text.slice(0, -1);
    return text.trimEnd() + "…";
  }
  function box(x, l, t, w, h, r) { x.beginPath(); x.roundRect(l, t, w, h, r); }
  function cover(x, img, l, t, size, r, tone) {
    x.save(); box(x, l, t, size, size, r); x.clip();
    if (img) { const n = Math.min(img.width, img.height); x.drawImage(img, (img.width - n) / 2, (img.height - n) / 2, n, n, l, t, size, size); }
    else {
      x.fillStyle = tone(30, 34); x.fillRect(l, t, size, size);
      x.strokeStyle = tone(30, 70); x.lineWidth = size * .035; x.lineCap = x.lineJoin = "round";
      const k = size / 24, p = new Path2D(); p.addPath(new Path2D("M9 18V6l10-2v12M9 18a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0M19 16a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0"), new DOMMatrix([k * .55, 0, 0, k * .55, l + size * .21, t + size * .21]));
      x.stroke(p);
    }
    x.restore();
  }
  /** Draws the picture. `r` is the month's numbers, `pics` the covers of its songs, `mood` the colour of the first one. */
  function draw(c, r, shape, pics, mood) {
    const { w, h } = SHAPES[shape], tall = shape === "story", x = c.getContext("2d"), m = 84;
    const hue = mood ? mood.h : 40, sat = mood ? Math.max(.25, Math.min(.6, mood.s)) : .03;
    const tone = (s, l) => "hsl(" + hue + " " + Math.round(sat * s * 1.6) + "% " + l + "%)";
    c.width = w; c.height = h;
    const f = (size, weight) => { x.font = weight + " " + size + "px " + FONT; };
    const write = (text, l, t, most, right) => { x.textAlign = right ? "right" : "left"; x.fillText(most ? cut(x, text, most) : text, l, t); };
    const back = x.createLinearGradient(0, 0, w * .35, h);
    back.addColorStop(0, tone(62, 27)); back.addColorStop(.55, tone(52, 13)); back.addColorStop(1, tone(40, 7));
    x.fillStyle = back; x.fillRect(0, 0, w, h);
    const light = "#F6F5F2", dim = "rgba(246,245,242,.66)";
    x.textBaseline = "alphabetic";
    // the month
    x.fillStyle = light; f(tall ? 132 : 104, 700); let y = tall ? 210 : 164;
    const name = cut(x, nameOf(r.month, { month: "long" }), w - m * 2 - 190); write(name, m - 6, y);
    f(tall ? 46 : 40, 500); x.fillStyle = dim; write(r.month.slice(0, 4), w - m, y, 0, true);
    // the song you played most
    const first = r.songs[0], size = tall ? 560 : 380; y += tall ? 80 : 60;
    x.save(); x.shadowColor = "rgba(0,0,0,.45)"; x.shadowBlur = 70; x.shadowOffsetY = 26; x.fillStyle = "#000"; box(x, m, y, size, size, 30); x.fill(); x.restore();
    cover(x, pics[0], m, y, size, 30, tone);
    const l = m + size + 48, room = w - l - m;
    const lines = (text, most, n) => {
      const out = [""];
      for (const word of String(text || "").split(/\s+/)) { const next = (out[out.length - 1] + " " + word).trim(); if (x.measureText(next).width <= most || !out[out.length - 1]) out[out.length - 1] = next; else out.push(word); }
      if (out.length > n) out.splice(n - 1, out.length, out.slice(n - 1).join(" "));
      return out.map(t => cut(x, t, most));
    };
    f(34, 500); x.fillStyle = dim; write("Song of the month", l, y + 34, room);
    f(tall ? 58 : 52, 700); x.fillStyle = light; let ty = y + (tall ? 112 : 104);
    lines(first.title, room, tall ? 4 : 3).forEach(t => { write(t, l, ty); ty += tall ? 66 : 60; });
    f(36, 500); x.fillStyle = dim; write(first.artist, l, ty, room); write(plural(first.n, "play"), l, ty + 48, room);
    y += size + (tall ? 104 : 78);
    // two lists next to each other
    const half = (w - m * 2 - 56) / 2, step = tall ? 104 : 84, thumb = tall ? 76 : 62;
    f(38, 700); x.fillStyle = light; write("More you played", m, y); write("Top artists", m + half + 56, y);
    const most = 6;
    r.songs.slice(1, most).forEach((s, i) => {
      const t = y + 40 + i * step; cover(x, pics[i + 1], m, t, thumb, 12, tone);
      f(30, 600); x.fillStyle = light; write(s.title, m + thumb + 22, t + thumb / 2 - 4, half - thumb - 22);
      f(26, 500); x.fillStyle = dim; write(s.artist, m + thumb + 22, t + thumb / 2 + 30, half - thumb - 22);
    });
    r.artists.slice(0, most - 1).forEach((a, i) => {
      const t = y + 40 + i * step, at = m + half + 56;
      f(38, 700); x.fillStyle = dim; write(String(i + 1), at, t + thumb / 2 + 13);
      f(30, 600); x.fillStyle = light; write(a.name, at + 50, t + thumb / 2 - 4, half - 50);
      f(26, 500); x.fillStyle = dim; write(plural(a.n, "play"), at + 50, t + thumb / 2 + 30, half - 50);
    });
    // the sums, along the bottom
    const foot = h - (tall ? 190 : 118), sums = [[num(r.plays), r.plays === 1 ? "play" : "plays"], [num(r.minutes), r.minutes === 1 ? "minute" : "minutes"], [num(r.different), r.different === 1 ? "song" : "different songs"]];
    if (tall) {
      x.fillStyle = "rgba(246,245,242,.16)"; x.fillRect(m, foot - 120, w - m * 2, 2);
      sums.forEach(([n, t], i) => { const at = m + i * (w - m * 2) / 3; f(64, 700); x.fillStyle = light; write(n, at, foot); f(30, 500); x.fillStyle = dim; write(t, at, foot + 44); });
    }
    f(30, 600); x.fillStyle = dim; write("Nightsung", w - m, h - 64, 0, true);
    if (!tall) { f(30, 500); write(sums.map(s => s.join(" ")).join(", "), m, h - 64, w - m * 2 - 200); }
  }

  function open(which) {
    const sh = kit.sheet("Your month as a picture", "Drawn on this PC. It only goes somewhere if you share it.", "wide recap");
    const c = el("canvas"), side = el("div", "recap-side"), months = el("select"), box = el("div", "recap-in"), say = el("p", "grey");
    let shape = SHAPES[kept("recap-shape", "story")] ? kept("recap-shape", "story") : "story", now = null, n = 0;
    c.setAttribute("role", "img"); months.setAttribute("aria-label", "Month");
    const shapes = kit.pick(Object.keys(SHAPES).map(k => [k, SHAPES[k].name]), shape, "Shape");
    shapes.addEventListener("change", () => { shape = shapes.value; keep("recap-shape", shape); paint(); });
    months.addEventListener("change", () => get(months.value));
    const blob = () => new Promise((ok, no) => c.toBlob(b => b ? ok(b) : no(new Error("no picture")), "image/png"));
    const save = btn("Save picture", () => blob().then(b => { const a = el("a"); a.href = URL.createObjectURL(b); a.download = "Nightsung " + now.r.month + ".png"; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60000); toast("Saved in your Downloads folder."); }).catch(() => toast("The picture couldn't be saved.")), { main: true, icon: "down" });
    const copy = btn("Copy picture", () => navigator.clipboard.write([new ClipboardItem({ "image/png": blob() })]).then(() => toast("Copied. Paste it anywhere.")).catch(() => toast("The picture couldn't be copied. Save it instead.")), { icon: "copy" });
    side.append(months, shapes, say); box.append(c, side); sh.inside.append(box); sh.foot(copy, save);
    const paint = () => { if (!now) return; draw(c, now.r, shape, now.pics, now.mood); c.dataset.shape = shape; };
    function get(k) {
      const me = ++n; save.disabled = copy.disabled = true;
      return go("story", { month: k || "" }).then(async r => {
        if (me !== n) return;
        months.replaceChildren(...r.months.map(m => { const o = el("option", "", nameOf(m, { month: "long", year: "numeric" })); o.value = m; return o; })); months.value = r.month; months.hidden = r.months.length < 2;
        if (!r.plays) { c.hidden = shapes.hidden = true; say.textContent = "Play some songs first. Your top songs and artists show up here."; return; }
        const songs = r.songs.map(s => lib.find(s.file) || null), pics = await Promise.all(songs.slice(0, 6).map(loadPic)), mood = MD.toneOf && songs[0] ? await MD.toneOf(songs[0]) : null;
        await Promise.all(["500 30px Figtree", "600 30px Figtree", "700 30px Figtree"].map(f => document.fonts.load(f))).catch(() => {});
        if (me !== n || !sh.d.open) return;
        now = { r, pics, mood }; paint(); save.disabled = copy.disabled = false;
        c.setAttribute("aria-label", nameOf(r.month, { month: "long", year: "numeric" }) + ": most played " + r.songs[0].title + " by " + r.songs[0].artist);
      }).catch(lost);
    }
    Promise.resolve(lib.ready() || lib.load()).then(() => { let t = 0; const wait = () => lib.ready() || ++t > 40 ? get(which) : setTimeout(wait, 200); wait(); });
  }
  MD.recap = { open };

  // a button at "Your music story", for the month you're looking at
  const story = [...document.querySelectorAll(".is-latest.for-health")].find(s => /music story/i.test((s.querySelector("h2") || {}).textContent || ""));
  if (story) { const pick = story.querySelector(".head select"); story.querySelector(".head").append(btn("Make a picture", () => open(pick ? pick.value : ""), { icon: "pic" })); }

  // in the first days of a month, Home says the last one is ready
  const day = new Date(), last = new Date(day.getFullYear(), day.getMonth() - 1, 15), key = last.getFullYear() + "-" + String(last.getMonth() + 1).padStart(2, "0");
  if (day.getDate() > 10 || kept("recap-seen", "") === key) return;
  let asked = false;
  const offer = () => {
    if (asked || document.body.dataset.page !== "home" || !MD.connected()) return;
    const home = document.querySelector(".home .home-in"); if (!home) return;
    asked = true;
    go("story", { month: key }).then(r => {
      if (r.month !== key || r.plays < 10) return;
      const s = el("div", "recap-strip"), w = el("span", "grow"), off = () => { keep("recap-seen", key); s.remove(); };
      w.append(el("b", "", "Your " + nameOf(key, { month: "long" }) + " is ready"), el("span", "grey", plural(r.plays, "play") + ". See your top songs and artists as a picture."));
      s.append(icon("pic"), w, btn("Show me", () => { off(); open(key); }, { main: true }), MD.button("btn round", "cross", "Hide", off));
      home.before(s);
    }).catch(() => {});
  };
  MD.draws.push(offer); document.addEventListener("md-page", offer);   // when the app has news, and when you come to Home
})();
