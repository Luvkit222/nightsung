// Lyric cards: a few lines of a song as a picture, or as a short film with the music, to share. Drawn on this PC; it only goes
// somewhere if you share it.
(function () {
  "use strict";
  const MD = window.MD, lib = MD && MD.lib, kit = MD && MD.kit;
  if (!lib || !kit || window.ON_PHONE || !MD.served) return;
  const { el, icon, post, toast, lost, kept, keep } = MD, { btn, sheet, pick, wait } = kit;
  const FONT = '"Figtree", "Segoe UI Variable Display", "Segoe UI", system-ui, sans-serif', MOST = 6, LONG = 30;
  const SHAPES = { story: [1080, 1920, "Tall, for stories and TikTok"], post: [1080, 1350, "Post"], square: [1080, 1080, "Square"] };
  const LOOKS = { colour: "The cover's colour", cover: "The cover, blurred", night: "Black hole" };
  const loadPic = s => new Promise(done => { if (!s || !(s.flags & 1)) return done(null); const i = new Image(); i.onload = () => done(i); i.onerror = () => done(null); i.src = lib.address("art", s.file); });
  /** The words as [{t, text}], t null when it isn't known when they're sung. */
  function read(r) {
    const all = [];
    String(r.synced || "").split(/\r?\n/).forEach(l => { const m = l.match(/^((?:\[\d+:\d+(?:\.\d+)?\])+)(.*)$/); if (!m) return; const text = m[2].replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim(); [...m[1].matchAll(/\[(\d+):(\d+(?:\.\d+)?)\]/g)].forEach(k => all.push({ t: +k[1] * 60 + +k[2], text })); });
    all.sort((x, y) => x.t - y.t);
    // when the app has listened to the song it knows better, and words you moved stay moved
    all.forEach((l, i) => { const got = r.words && r.words[i]; if (got && got[0] != null) l.t = got[0]; l.t += r.shift || 0; }); all.forEach((l, i) => { l.end = all[i + 1] ? all[i + 1].t : null; });
    if (all.some(l => l.text)) return all.filter(l => l.text);
    return String(r.plain || "").split(/\r?\n/).map(x => x.trim()).filter(x => x && !/^\[.*\]$/.test(x)).map(text => ({ t: null, text }));
  }
  function rows(x, text, most) {
    const out = [];
    text.split(/\s+/).forEach(w => { const last = out[out.length - 1], next = last === undefined ? w : last + " " + w; if (last === undefined || x.measureText(next).width > most) out.push(w); else out[out.length - 1] = next; });
    return out;
  }
  const cut = (x, t, most) => { if (x.measureText(t).width <= most) return t; while (t.length > 1 && x.measureText(t + "…").width > most) t = t.slice(0, -1); return t.trimEnd() + "…"; };
  /** Draws a card. `at`: seconds into the film, or null for the picture; `lit`: which line is sung now. */
  function draw(c, o, at, lit) {
    const [w, h] = SHAPES[o.shape], x = c.getContext("2d"), m = 92, tall = o.shape === "story";
    if (c.width !== w || c.height !== h) { c.width = w; c.height = h; }
    const hue = o.tone ? o.tone.h : 28, sat = o.tone ? Math.max(.3, Math.min(.66, o.tone.s)) : .08, tone = (s, l) => "hsl(" + hue + " " + Math.round(sat * s) + "% " + l + "%)";
    x.textBaseline = "alphabetic"; x.textAlign = "left"; x.globalAlpha = 1;
    if (o.look === "cover" && o.pic) {
      if (!o.soft) { o.soft = el("canvas"); o.soft.width = o.soft.height = 540; const g = o.soft.getContext("2d"), n = Math.min(o.pic.naturalWidth, o.pic.naturalHeight); g.filter = "blur(34px) saturate(1.25) brightness(.46)"; g.drawImage(o.pic, (o.pic.naturalWidth - n) / 2, (o.pic.naturalHeight - n) / 2, n, n, -60, -60, 660, 660); }
      const k = Math.max(w, h) * (1.12 + (at || 0) * .006), turn = (at || 0) * .012;
      x.save(); x.translate(w / 2, h / 2); x.rotate(turn); x.drawImage(o.soft, 20, 20, 500, 500, -k * .56, -k * .56, k * 1.12, k * 1.12); x.restore(); x.fillStyle = "rgba(8,7,7,.18)"; x.fillRect(0, 0, w, h);
    } else if (o.look === "night" && o.hole) {
      x.fillStyle = "#050506"; x.fillRect(0, 0, w, h); o.hole.draw("hole", 3 + (at || 0) * .7, 1, 0);
      const k = Math.max(w * 1.5, h * .5); x.drawImage(o.hole.canvas, 0, 0, o.hole.canvas.width, o.hole.canvas.height, w / 2 - k / 2, tall ? h * .06 : -k * .10, k, k * .72);
      const g = x.createLinearGradient(0, h * .2, 0, h * .62); g.addColorStop(0, "rgba(5,5,6,.05)"); g.addColorStop(1, "rgba(5,5,6,.82)"); x.fillStyle = g; x.fillRect(0, 0, w, h);
    } else {
      const s = (at || 0) * .1, g = x.createLinearGradient(w * (.1 + .2 * Math.sin(s)), 0, w * (.8 - .2 * Math.sin(s)), h);
      g.addColorStop(0, tone(88, 38)); g.addColorStop(.6, tone(80, 22)); g.addColorStop(1, tone(70, 12)); x.fillStyle = g; x.fillRect(0, 0, w, h);
    }
    // the song, at the bottom
    const pic = 116, y0 = h - (tall ? 250 : 92) - pic, light = "#FBF9F5", dim = "rgba(251,249,245,.72)";
    if (o.pic) { const n = Math.min(o.pic.naturalWidth, o.pic.naturalHeight); x.save(); x.beginPath(); x.roundRect(m, y0, pic, pic, 14); x.clip(); x.drawImage(o.pic, (o.pic.naturalWidth - n) / 2, (o.pic.naturalHeight - n) / 2, n, n, m, y0, pic, pic); x.restore(); }
    const l = o.pic ? m + pic + 28 : m, name = 250;
    x.fillStyle = light; x.font = "700 38px " + FONT; x.fillText(cut(x, o.song.title, w - l - m - name), l, y0 + 52); x.fillStyle = dim; x.font = "500 33px " + FONT; x.fillText(cut(x, o.song.artist, w - l - m - name), l, y0 + 96);
    x.textAlign = "right"; x.font = "600 30px " + FONT; x.fillText("Nightsung", w - m, y0 + 96); x.textAlign = "left";
    // the lines, as big as they fit
    const top = tall ? 260 : m + 20, room = y0 - top - 70; let size = tall ? 98 : 92, lines = [], high = 0;
    for (; size > 34; size -= 3) { x.font = "750 " + size + "px " + FONT; lines = o.lines.map(t => rows(x, t.text, w - m * 2)); high = lines.reduce((s, r) => s + r.length * size * 1.14, 0) + (lines.length - 1) * size * .42; if (high <= room && lines.flat().every(t => x.measureText(t).width <= w - m * 2)) break; }
    let y = o.look === "night" ? top + room - high : top + (tall ? (room - high) / 2 : Math.max(0, (room - high) / 2));
    x.shadowColor = o.look === "colour" ? "transparent" : "rgba(0,0,0,.45)"; x.shadowBlur = 26; x.fillStyle = light;
    lines.forEach((r, i) => { x.globalAlpha = lit === undefined ? 1 : i === lit ? 1 : i < lit ? .5 : .3; r.forEach(t => { x.fillText(t, m, y + size * .86); y += size * 1.14; }); y += size * .42; });
    x.globalAlpha = 1; x.shadowColor = "transparent";
  }

  async function open(song) {
    const sh = sheet("Lyric card", "Pick up to " + MOST + " lines. It's drawn on this PC and only goes somewhere if you share it.", "wide lyric");
    const c = el("canvas"), box = el("div", "lyric-in"), side = el("div", "lyric-side"), list = el("ul", "lyric-lines"), wait_ = el("p", "grey", "Getting the words…");
    const o = { song, shape: SHAPES[kept("card-shape", "story")] ? kept("card-shape", "story") : "story", look: LOOKS[kept("card-look", "colour")] ? kept("card-look", "colour") : "colour", lines: [], pic: null, tone: null, hole: null };
    const shapes = pick(Object.keys(SHAPES).map(k => [k, SHAPES[k][2]]), o.shape, "Shape"), looks = pick(Object.entries(LOOKS), o.look, "Background");
    c.setAttribute("role", "img"); side.append(looks, shapes, wait_); box.append(c, side); sh.inside.append(box);
    let words = [], from = 0, to = 0, over = false, making = null;
    const paint = () => { if (!o.lines.length) return; if (o.look === "night" && !o.hole && window.Launch) { const d = el("canvas"); d.width = 1000; d.height = 720; try { o.hole = window.Launch.painter(d, ""); } catch (e) { o.hole = null; } } draw(c, o, null); c.setAttribute("aria-label", o.lines.map(l => l.text).join(" / ") + ", " + song.title + " by " + song.artist); };
    shapes.addEventListener("change", () => { o.shape = shapes.value; keep("card-shape", o.shape); paint(); }); looks.addEventListener("change", () => { o.look = looks.value; keep("card-look", o.look); paint(); });
    const blob = () => new Promise((ok, no) => c.toBlob(b => b ? ok(b) : no(new Error("no picture")), "image/png"));
    const give = (b, end) => { const a = el("a"); a.href = URL.createObjectURL(b); a.download = (song.artist + " - " + song.title + " (lyrics)." + end).replace(/[<>:"/\\|?*]/g, " "); a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60000); };
    const save = btn("Save picture", () => blob().then(b => { give(b, "png"); toast("Saved in your Downloads folder."); }).catch(lost), { main: true });
    const copy = btn("Copy picture", () => navigator.clipboard.write([new ClipboardItem({ "image/png": blob() })]).then(() => toast("Copied. Paste it anywhere.")).catch(() => toast("The picture couldn't be copied. Save it instead.")));
    const film = btn("Save as a film", () => { if (making) { making.abort(); return; } record(); });
    [save, copy, film].forEach(b => { b.disabled = true; }); sh.foot(film, copy, save);
    sh.onclose(() => { over = true; if (making) making.abort(); if (o.hole) o.hole.done(); });
    const choose = () => {
      o.lines = words.slice(from, to + 1); [...list.children].forEach((li, i) => li.firstChild.setAttribute("aria-pressed", i >= from && i <= to));
      const timed = o.lines.every(l => l.t !== null); film.disabled = !timed; film.title = timed ? "" : "This needs words that light up in time."; save.disabled = copy.disabled = false; paint();
    };
    /** From the first line you chose to the end of the last: when the next one starts, or a few seconds later. */
    const span = () => { const a = Math.max(0, o.lines[0].t - .35), last = o.lines[o.lines.length - 1]; return [a, Math.min(a + LONG, last.end ? Math.min(last.end, last.t + 9) : last.t + 5)]; };
    async function record() {
      const kind = ["video/mp4;codecs=avc1.640028,mp4a.40.2", "video/mp4", "video/webm;codecs=vp9,opus", "video/webm"].find(k => window.MediaRecorder && MediaRecorder.isTypeSupported(k));
      if (!kind) return sh.say("This PC can't make films here. The picture works.", true);
      const [a, b] = span(), stop = making = new AbortController(), sound = new Audio(); let ctx, rec, frame = 0; const bits = [];
      const was = [...film.childNodes]; film.replaceChildren(icon("stop"), "Stop"); [save, copy, looks, shapes].forEach(n => { n.disabled = true; });
      const wasPlaying = !lib.media.paused; if (wasPlaying) lib.media.pause();
      try {
        sound.src = lib.address("file", song.file); sound.preload = "auto"; await new Promise((ok, no) => { sound.onloadedmetadata = ok; sound.onerror = () => no(new Error("sound")); }); sound.currentTime = a; await new Promise(ok => { sound.onseeked = ok; });
        ctx = new AudioContext(); const out = ctx.createMediaStreamDestination(), vol = ctx.createGain(); ctx.createMediaElementSource(sound).connect(vol); vol.connect(out); vol.connect(ctx.destination);
        const pics = c.captureStream(30); rec = new MediaRecorder(new MediaStream([...pics.getVideoTracks(), ...out.stream.getAudioTracks()]), { mimeType: kind, videoBitsPerSecond: 9e6, audioBitsPerSecond: 256000 });
        rec.ondataavailable = ev => { if (ev.data.size) bits.push(ev.data); };
        const step = () => {
          const t = sound.currentTime; let lit = -1; o.lines.forEach((l, i) => { if (t >= l.t - .08) lit = i; }); draw(c, o, t - a, lit);
          sh.say("Filming: " + Math.max(0, Math.ceil(b - t)) + " seconds to go. It plays while it's made.");
          if (t >= b - .5) vol.gain.setTargetAtTime(0, ctx.currentTime, .12);
        };
        step(); rec.start(1000); await sound.play();
        await new Promise((ok, no) => { stop.signal.onabort = () => no(new Error("stopped")); const go = () => { if (stop.signal.aborted) return; step(); if (sound.currentTime >= b || sound.ended) ok(); else frame = setTimeout(go, 1000 / 30); }; go(); });
        await new Promise(ok => { rec.onstop = ok; rec.stop(); }); const end = kind.includes("mp4") ? "mp4" : "webm"; give(new Blob(bits, { type: kind.split(";")[0] }), end); toast("The film is in your Downloads folder.");
        sh.say("");
      } catch (e) { sh.say(e.message === "stopped" ? "" : "The film couldn't be made.", e.message !== "stopped"); if (rec && rec.state !== "inactive") rec.stop(); }
      clearTimeout(frame); sound.pause(); sound.removeAttribute("src"); if (ctx) ctx.close(); making = null; film.replaceChildren(...was); [save, copy, looks, shapes].forEach(n => { n.disabled = false; }); if (!over) paint(); if (wasPlaying && !over) lib.media.play();
    }
    const [r, pic, tone] = await Promise.all([post("/api/song/words", { file: song.file }).catch(() => ({})), loadPic(song), MD.toneOf ? MD.toneOf(song) : null, document.fonts.load("750 60px Figtree").catch(() => {})]);
    if (over) return;
    words = read(r || {}); o.pic = pic; o.tone = tone;
    if (!words.length) { wait_.textContent = "There are no words for this song yet. Show it big and choose Lyrics to look for them."; c.hidden = true; return; }
    wait_.remove(); side.append(list);
    words.forEach((l, i) => { const li = el("li"), b = el("button", "", l.text); b.type = "button"; b.addEventListener("click", ev => {
      if ((ev.shiftKey || i === to + 1 || i === from - 1) && Math.max(to, i) - Math.min(from, i) < MOST) { from = Math.min(from, i); to = Math.max(to, i); } else if (i === to && to > from) to--; else if (i === from && to > from) from++; else from = to = i; choose(); }); li.append(b); list.append(li); });
    const playing = lib.now() && lib.now().file === song.file ? lib.media.currentTime : -1; let near = 0; if (words[0].t !== null && playing > 0) words.forEach((l, i) => { if (l.t <= playing) near = i; });
    from = near; to = Math.min(words.length - 1, near + 1); choose(); list.children[from].scrollIntoView({ block: "center" });
  }
  MD.cards = { open, read, draw };
})();
