// What can be done with a song's sound: the equalizer, songs that mix well with this one, splitting it into its parts, looping
// and cutting out a piece, and showing it in your Discord status. The work on the files is studio.py's.
(function () {
  "use strict";
  const MD = window.MD, lib = MD && MD.lib, kit = MD && MD.kit;
  if (!lib || !kit || window.ON_PHONE || !MD.served) return;
  const { $, el, icon, put, clock, toast, lost, options, choose, TOKEN } = MD, { go, more, btn, sheet, pick, wait } = kit, media = lib.media;
  const state = () => (more() || {}).studio || { status: "idle" };
  const slider = (min, max, step, value, label) => { const i = el("input", "line"); i.type = "range"; i.min = min; i.max = max; i.step = step; i.value = value; i.setAttribute("aria-label", label); const at = () => i.style.setProperty("--at", (i.value - min) / (max - min) * 100 + "%"); i.addEventListener("input", at); i.set = v => { i.value = v; at(); }; at(); return i; };
  const switched = (title, help, get, set) => {
    const l = el("label", "set"), w = el("span", "grow"), s = el("span", "switch"), x = el("input"); x.type = "checkbox"; x.setAttribute("role", "switch"); x.checked = get();
    w.append(el("b", "", title), el("span", "grey", help)); s.append(x, el("i")); l.append(w, s); x.addEventListener("change", () => set(x.checked)); l.box = x; return l;
  };

  // ==== The equalizer =========================================================================================
  function equalizer() {
    const E = MD.player.eq, sh = sheet("Equalizer", "Drag a slider to make those notes louder or softer. What you change is heard at once.", "eq");
    const names = el("div", "eq-names"), c = el("canvas", "eq-curve"), row = el("div", "eq-bands"), word = f => f < 1000 ? String(f) : f / 1000 + "k", bands = [];
    c.setAttribute("aria-hidden", "true");
    const line = () => {
      const w = c.width = c.clientWidth * 2 || 1300, h = c.height = 240, x = c.getContext("2d"), css = getComputedStyle(c), v = E.curve(E.gains()), y = d => h / 2 - d / 14 * (h / 2 - 8);
      x.strokeStyle = css.getPropertyValue("--line"); x.lineWidth = 2; x.beginPath(); x.moveTo(0, h / 2); x.lineTo(w, h / 2); x.stroke();
      x.beginPath(); v.forEach((d, i) => x.lineTo(i / 59 * w, y(Math.max(-14, Math.min(14, d))))); x.strokeStyle = css.getPropertyValue("--accent"); x.lineWidth = 5; x.lineJoin = "round"; x.stroke();
    };
    const drawAll = () => {
      const g = E.gains(), is = E.chosen(); bands.forEach((b, i) => { b.input.value = g[i]; put(b.out, (g[i] > 0 ? "+" : "") + g[i]); }); line();
      names.replaceChildren(...[...Object.keys(E.SOUNDS).map(k => [k, E.SOUNDS[k][0].replace(/ \(.*/, "")]), ...E.names().map(n => ["own:" + n, n])].map(([k, n]) => { const b = el("button", "chip", n); b.type = "button"; b.setAttribute("aria-pressed", k === is); b.addEventListener("click", () => { E.choose(k); drawAll(); }); return b; }));
      drop.hidden = !is.startsWith("own:"); save.disabled = is !== "own";
    };
    E.BANDS.forEach((f, i) => {
      const b = el("label", "eq-band"), input = el("input"), out = el("output"); input.type = "range"; input.min = -12; input.max = 12; input.step = 1; input.setAttribute("aria-label", word(f) + " hertz");
      input.addEventListener("input", () => { const g = E.gains(); g[i] = +input.value; E.slide(g); drawAll(); }); input.addEventListener("dblclick", () => { const g = E.gains(); g[i] = 0; E.slide(g); drawAll(); });
      b.append(out, input, el("span", "", word(f))); row.append(b); bands.push({ input, out });
    });
    const save = btn("Save this sound…", () => MD.kit.typed("Save this sound", "It's then in the list, here and on the player.", "", "Save", n => { n = n.slice(0, 30); if (n) { E.save(n); drawAll(); } return Promise.resolve(n ? { ok: true, message: "Saved." } : { ok: false, message: "Give it a name." }); }));
    const drop = btn("Remove this sound", () => { E.drop(E.chosen().slice(4)); drawAll(); }), flat = btn("Back to normal", () => { E.choose("flat"); drawAll(); });
    sh.inside.append(names, c, row); sh.foot(drop, flat, save); drawAll();
  }

  // ==== Songs that mix well ===================================================================================
  /** How well b follows a: from 0 to 1, by their keys (neighbours on the wheel) and how far their tempos are apart. */
  function fits(a, b) {
    const p = lib.wheel(a.key), q = lib.wheel(b.key); if (!p.n || !q.n || !a.bpm || !b.bpm) return null;
    const far = Math.min((p.n - q.n + 12) % 12, (q.n - p.n + 12) % 12), key = p.code === q.code ? 1 : far === 0 ? .92 : far === 1 && p.minor === q.minor ? .94 : far === 1 ? .6 : 0;
    const by = [1, 2, .5].map(m => b.bpm * m / a.bpm).sort((x, y) => Math.abs(x - 1) - Math.abs(y - 1))[0], off = Math.abs(by - 1);
    if (!key || off > .08) return null;
    return { score: key * (1 - off * 5), why: p.code === q.code ? "Same key" : far === 0 ? "Its other half" : far === 1 && p.minor === q.minor ? "Next key over" : "Close key", by };
  }
  const mixes = (s, all) => all.filter(x => x.file !== s.file).map(x => ({ s: x, f: fits(s, x) })).filter(x => x.f).sort((x, y) => y.f.score - x.f.score || x.s.artist.localeCompare(y.s.artist));
  /** A set: each song fits the one before it, and nobody comes twice in a row. */
  function chain(s, all, n) {
    const out = [s], left = new Set(all.filter(x => x.file !== s.file));
    while (out.length < n) { const last = out[out.length - 1], near = mixes(last, [...left]).filter(x => x.s.artist !== last.artist); const next = near[Math.floor(Math.random() * Math.min(3, near.length))]; if (!next) break; out.push(next.s); left.delete(next.s); }
    return out;
  }
  function mixesWith(s) {
    const w = lib.wheel(s.key), sh = sheet("Mixes well with…", "“" + s.title + "” by " + s.artist, "studio");
    if (!w.n || !s.bpm) { const t = (more() || {}).tempo || {}; sh.inside.append(el("p", "grey", options().auto_tempo === false ? "This needs each song's tempo and key. Switch on “Work out each song's tempo and key” in Settings, Library." : "The app hasn't worked out this song's tempo and key yet. It does that by itself while it's quiet" + (t.done ? ", and has done " + MD.num(t.done) + " songs so far." : "."))); return; }
    const near = mixes(s, lib.songs()), now = el("p", "mix-now"), list = el("ul", "mix-list"); now.append(el("b", "", w.code + ", " + w.name), el("span", "grey", s.bpm + " beats a minute")); sh.inside.append(now);
    if (!near.length) { sh.inside.append(el("p", "grey", "Nothing in your library comes close to it in both key and tempo yet.")); return; }
    near.slice(0, 60).forEach(({ s: x, f }) => {
      const li = el("li"), who = el("div"), a = lib.art(x), img = a.querySelector("img"); if (img && img.dataset.src) { img.src = img.dataset.src; img.removeAttribute("data-src"); }
      who.append(el("b", "", x.title), el("span", "by", x.artist)); li.append(a, who, el("span", "num", f.why), el("span", "num", lib.wheel(x.key).code + "  " + x.bpm), btn("Next", ev => { lib.after([x]); ev.currentTarget.disabled = true; }, { title: "Play it after this song" })); list.append(li);
    });
    sh.inside.append(list);
    sh.foot(btn("Play a set that flows", () => { const set = chain(s, lib.songs(), 25); sh.close(); lib.start(set, 0); toast(set.length + " songs, each in tune with the one before."); }, { main: true }));
  }

  // ==== Splitting a song ======================================================================================
  const WORDS = { Voice: "Voice", Music: "Music", Drums: "Drums", Bass: "Bass", Other: "The rest" };
  let splitOpen = null;
  function split(s) {
    const sh = sheet("Split into parts", "“" + s.title + "” by " + s.artist, "studio"); let mixer = null, was = "", over = false;
    const draw = again => {
      if (over) return;
      const st = state(), mine = st.status !== "idle" && st.file === s.file, sign = mine ? "busy" : st.status !== "idle" ? "other" : "idle" + st.n;
      if (mine) { if (was !== "busy") { was = "busy"; const bar = el("div", "meter"), fill = el("i"); bar.append(fill); bar.setAttribute("role", "progressbar"); const say = el("p", "grey"); sh.inside.replaceChildren(say, bar); sh.bar = { bar, fill, say }; sh.foot(btn("Stop", () => go("studio/stop", {}).catch(lost))); }
        put(sh.bar.say, st.step || "Working…"); sh.bar.bar.classList.toggle("unknown", !st.p); sh.bar.fill.style.width = st.p ? st.p * 100 + "%" : ""; sh.say("You can close this and go on listening."); return; }
      if (sign === was && !again) return; was = sign;
      go("studio/parts", { file: s.file }).then(r => {
        if (over || state().status !== "idle" && state().file === s.file) return;
        sh.say(st.told && st.told !== "Done." && st.file === s.file ? st.told : "", true);
        if (r.parts && r.parts.length) { if (!mixer) mixer = desk(s, r.parts, sh, () => how(r)); } else how(r);
      }).catch(lost);
    };
    const how = r => {
      if (mixer) { mixer.stop(); mixer = null; }
      const box = el("div", "split-how"), busy = state().status !== "idle", card = (title, text, need, four) => { const b = el("button", "split-card"); b.type = "button"; b.disabled = busy; b.append(el("b", "", title), el("span", "grey", text), el("span", "grey", need ? "Fetches about " + need + " MB first, once" : "Ready to go"));
        b.addEventListener("click", () => go("studio/split", { file: s.file, four }).then(x => { if (!x.ok) sh.say(x.message, true); }).catch(lost)); return b; };
      box.append(card("Voice and music", "For karaoke, or just the singing. The quickest.", r.need[0], false), card("Voice, drums, bass and the rest", "For remixes and edits. Takes about three times as long.", r.need[1], true));
      sh.inside.replaceChildren(box, el("p", "grey", busy ? "It's still splitting another song." : "It happens on this PC and takes a few minutes. Your own file stays as it is.")); sh.foot();
    };
    splitOpen = draw; sh.onclose(() => { over = true; splitOpen = null; if (mixer) mixer.stop(); }); draw();
  }
  /** The parts next to each other, playing in step: turn each one up or down. */
  function desk(s, names, sh, again) {
    const set = names.includes("Drums") ? names.filter(n => n !== "Music") : names, ctx = new AudioContext(), parts = [], bar = el("div", "part-bar"), at = el("span", "", "0:00"), to = el("span", "", "0:00"), line = slider(0, 1000, 1, 0, "Where in the song"), rows = el("div");
    let on = false, t0 = 0, from = 0, long = 0, timer = 0, over = false, held = false;
    const play = MD.button("round-btn main", "play", "Play", () => on ? halt() : run()); play.disabled = true;
    const where = () => on ? Math.min(long, from + ctx.currentTime - t0) : from, look = () => { play.replaceChildren(icon(on ? "pause" : "play")); play.title = on ? "Pause" : "Play"; play.setAttribute("aria-label", play.title); };
    const tick = () => { if (!held) { put(at, clock(where())); line.set(long ? where() / long * 1000 : 0); } if (on && where() >= long) { halt(); from = 0; tick(); } };
    const cut = () => parts.forEach(p => { if (p.src) { p.src.onended = null; try { p.src.stop(); } catch (e) { /* not started */ } p.src = null; } });
    function run() { if (!media.paused) media.pause(); ctx.resume(); if (from >= long - .1) from = 0; t0 = ctx.currentTime + .06; parts.forEach(p => { p.src = ctx.createBufferSource(); p.src.buffer = p.sound; p.src.connect(p.gain); p.src.start(t0, from); }); on = true; look(); clearInterval(timer); timer = setInterval(tick, 200); }
    function halt() { from = where(); cut(); on = false; clearInterval(timer); look(); tick(); }
    line.addEventListener("input", () => { held = true; put(at, clock(line.value / 1000 * long)); }); line.addEventListener("change", () => { held = false; const was = on; if (on) halt(); from = line.value / 1000 * long; if (was) run(); tick(); });
    const alone = () => parts.some(p => p.solo.getAttribute("aria-pressed") === "true"), levels = () => parts.forEach(p => { const v = p.mute.getAttribute("aria-pressed") === "true" || alone() && p.solo.getAttribute("aria-pressed") !== "true" ? 0 : p.vol.value / 100; p.gain.gain.setTargetAtTime(v, ctx.currentTime, .02); });
    set.forEach(n => {
      const row = el("div", "part"), vol = slider(0, 150, 1, 100, WORDS[n] + ", how loud"), flip = (words, label) => { const b = el("button", "chip", words); b.type = "button"; b.setAttribute("aria-pressed", "false"); b.setAttribute("aria-label", label); b.addEventListener("click", () => { b.setAttribute("aria-pressed", b.getAttribute("aria-pressed") !== "true"); levels(); }); return b; };
      const p = { name: n, vol, mute: flip("Off", WORDS[n] + " off"), solo: flip("Alone", "Only " + WORDS[n].toLowerCase()), gain: ctx.createGain(), src: null, sound: null }; p.gain.connect(ctx.destination); vol.addEventListener("input", levels); row.append(el("b", "", WORDS[n]), vol, p.solo, p.mute); rows.append(row); parts.push(p);
    });
    bar.append(play, at, line, to); sh.inside.replaceChildren(bar, rows); sh.say("Loading the parts…");
    sh.foot(btn("Split it again…", again), btn("Open the folder", () => go("studio/open", { file: s.file }).then(r => { if (!r.ok) toast(r.message); }).catch(lost)), ...(set.length === 2 ? [btn("Karaoke", () => { parts[0].mute.setAttribute("aria-pressed", "true"); levels(); if (!on) run(); }, { main: true })] : []));
    Promise.all(parts.map(p => fetch("/api/part?" + new URLSearchParams({ t: TOKEN, file: s.file, n: p.name })).then(r => { if (!r.ok) throw new Error("gone"); return r.arrayBuffer(); }).then(b => ctx.decodeAudioData(b)).then(b => { p.sound = b; }))).then(() => { if (over) return; long = parts[0].sound.duration; put(to, clock(long)); play.disabled = false; sh.say(""); }).catch(() => { if (!over) sh.say("The parts couldn't be loaded.", true); });
    return { stop() { over = true; clearInterval(timer); cut(); parts.forEach(p => { p.sound = null; }); ctx.close(); } };
  }

  // ==== A piece of a song: loop it, slow it down, keep it =======================================================
  let loop = null;
  const stopLoop = () => { if (loop) { cancelAnimationFrame(loop.frame); loop = null; } };
  function piece(s) {
    if (!lib.now() || lib.now().file !== s.file) lib.start([s], 0);
    const sh = sheet("Loop and clip", "“" + s.title + "” by " + s.artist, "studio"), box = el("div", "clip-shape"), c = el("canvas"), say = el("p", "grey", "Reading the song…"), row = el("div", "clip-row"), row2 = el("div", "clip-row"), was = media.playbackRate;
    let shape = null, long = s.seconds || media.duration || 0, a = 0, b = 0, frame = 0, over = false, loops = true;
    const time = t => Math.floor(t / 60) + ":" + (t % 60).toFixed(1).padStart(4, "0"), read = v => { const m = String(v).trim().match(/^(?:(\d+):)?(\d+(?:[.,]\d+)?)$/); return m ? (+m[1] || 0) * 60 + parseFloat(m[2].replace(",", ".")) : NaN; };
    const edge = label => { const e = el("button", "clip-edge"); e.type = "button"; e.setAttribute("role", "slider"); e.setAttribute("aria-label", label); return e; }, ea = edge("Start"), eb = edge("End");
    const typed = label => { const l = el("label", "field", label), i = el("input"); i.type = "text"; i.setAttribute("aria-label", label); l.append(i); l.i = i; return l; }, ta = typed("Start"), tb = typed("End"), len = el("span", "grey");
    const place = (from, to, jump) => { a = Math.max(0, Math.min(from, long - .5)); b = Math.min(long, Math.max(to, a + .5)); ea.style.left = a / long * 100 + "%"; eb.style.left = b / long * 100 + "%"; [[ea, a], [eb, b]].forEach(([e, t]) => { e.setAttribute("aria-valuenow", t.toFixed(1)); e.setAttribute("aria-valuetext", time(t)); }); if (document.activeElement !== ta.i) ta.i.value = time(a); if (document.activeElement !== tb.i) tb.i.value = time(b); put(len, (b - a).toFixed(1) + " seconds"); if (loop) { loop.a = a; loop.b = b; } if (jump) media.currentTime = a; paint(); };
    function paint() {
      if (!shape) return; const w = c.width = c.clientWidth * 2, h = c.height = c.clientHeight * 2, x = c.getContext("2d"), css = getComputedStyle(c), dim = css.getPropertyValue("--grey"), hot = css.getPropertyValue("--accent"), n = Math.floor(w / 7);
      for (let i = 0; i < n; i++) { const t = i / n * long, v = shape[Math.floor(i / n * shape.length)] / 100, in_ = t >= a && t <= b; x.globalAlpha = in_ ? 1 : .35; x.fillStyle = in_ ? hot : dim; const y = Math.max(4, v * h * .86); x.beginPath(); x.roundRect(i * 7, (h - y) / 2, 4, y, 2); x.fill(); }
      x.globalAlpha = 1; x.fillStyle = css.getPropertyValue("--text"); x.fillRect(media.currentTime / long * w - 1.5, 0, 3, h);
    }
    const tick = () => { if (over) return; paint(); frame = setTimeout(tick, 80); };
    const drag = (ev, which) => { ev.preventDefault(); const r = box.getBoundingClientRect(), to = e => Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)) * long; let first = null; if (!which) { first = to(ev); }
      const move = e => { const t = to(e); if (which === "a") place(Math.min(t, b - .5), b); else if (which === "b") place(a, Math.max(t, a + .5)); else if (Math.abs(t - first) > long * .004) place(Math.min(first, t), Math.max(first, t)); }, up = e => { removeEventListener("pointermove", move); removeEventListener("pointerup", up); if (!which && Math.abs(to(e) - first) <= long * .004) media.currentTime = to(e); else if (which !== "b") media.currentTime = a; else media.currentTime = Math.max(a, b - 2); };
      addEventListener("pointermove", move); addEventListener("pointerup", up); };
    ea.addEventListener("pointerdown", ev => { ev.stopPropagation(); drag(ev, "a"); }); eb.addEventListener("pointerdown", ev => { ev.stopPropagation(); drag(ev, "b"); }); box.addEventListener("pointerdown", ev => drag(ev, ""));
    [[ea, 0], [eb, 1]].forEach(([e, end]) => e.addEventListener("keydown", ev => { const by = { ArrowLeft: -1, ArrowRight: 1 }[ev.key]; if (!by) return; ev.preventDefault(); ev.stopPropagation(); const d = by * (ev.shiftKey ? 1 : .1); if (end) place(a, b + d); else place(a + d, b); }));
    [[ta, 0], [tb, 1]].forEach(([l, end]) => l.i.addEventListener("change", () => { const t = read(l.i.value); if (isFinite(t)) { if (end) place(a, t); else place(t, Math.max(b, t + .5), true); } l.i.value = time(end ? b : a); }));
    const repeat = el("button", "chip", "Loop"), playB = MD.button("round-btn main", "pause", "Pause", () => lib.toggle()), looks = () => { playB.replaceChildren(icon(media.paused ? "play" : "pause")); playB.title = media.paused ? "Play" : "Pause"; playB.setAttribute("aria-label", playB.title); };
    repeat.type = "button"; const setLoop = yes => { loops = yes; repeat.setAttribute("aria-pressed", yes); stopLoop(); if (!yes) return; loop = { a, b, frame: 0, file: s.file }; const l = loop; const watch = () => { if (loop !== l) return; if (!lib.now() || lib.now().file !== l.file) { stopLoop(); return; } if (media.currentTime >= l.b || media.ended) { media.currentTime = l.a; if (media.paused) media.play(); } l.frame = requestAnimationFrame(watch); }; watch(); };
    repeat.addEventListener("click", () => setLoop(!loops));
    const rate = slider(50, 150, 5, 100, "Speed"), rateSays = el("span", "", "100%"); rate.style.width = "160px"; rate.addEventListener("input", () => { media.preservesPitch = true; media.playbackRate = rate.value / 100; put(rateSays, rate.value + "%"); });
    const kinds = pick([["mp3", "MP3"], ["wav", "WAV (for FL Studio and the like)"], ["m4r", "iPhone ringtone"]], "mp3", "What kind of file"), soft = switched("Fade in and out", "So the clip doesn't start or stop suddenly.", () => true, () => {});
    const save = btn("Save this piece", () => wait(save, "Saving…", () => go("studio/clip", { file: s.file, start: a, end: b, kind: kinds.value, speed: rate.value / 100, soft: soft.box.checked })).then(r => { sh.say(r.ok ? "Saved as " + r.name : r.message, !r.ok); if (r.ok) sh.foot(btn("Open the folder", () => go("studio/open", {}).then(x => { if (!x.ok) toast(x.message); }).catch(lost)), save); }), { main: true });
    save.disabled = true; row.append(playB, repeat, ta, tb, len); row2.append(el("span", "", "Speed"), rate, rateSays, kinds); box.append(c, ea, eb); sh.inside.append(say, box, row, row2, soft); sh.foot(save);
    ["play", "pause"].forEach(e => media.addEventListener(e, looks)); looks();
    sh.onclose(() => { over = true; clearTimeout(frame); stopLoop(); ["play", "pause"].forEach(e => media.removeEventListener(e, looks)); if (media.playbackRate !== was) { media.playbackRate = was; if (MD.applySpeed) MD.applySpeed(); } });
    go("studio/shape", { file: s.file }).then(r => { if (over) return; if (!r.ok) { put(say, r.message); return; } shape = r.shape; long = r.seconds; put(say, "Drag across the song to choose a piece, or drag its ends."); const at = lib.now() && lib.now().file === s.file ? media.currentTime : 0; place(at, at + 15); setLoop(true); save.disabled = false; tick(); }).catch(lost);
  }

  // ==== In the menus ==========================================================================================
  const items = s => [
    { icon: "disc", words: "Mixes well with…", run: () => mixesWith(s) },
    { icon: "queue", words: "Split into parts…", run: () => split(s) },
    { icon: "repeat", words: "Loop and clip…", run: () => piece(s) },
    MD.cards && { icon: "pic", words: "Lyric card…", run: () => MD.cards.open(s) }
  ].filter(Boolean);

  // ==== Your Discord status ===================================================================================
  let told = "", asked = 0;
  function tell() {
    const s = lib.now(), on = options().discord === true && s && !media.paused && !media.ended, sign = on ? s.file + "|" + Math.round((Date.now() / 1000 - media.currentTime) / 3) : "";
    if (sign === told) return;
    clearTimeout(asked); asked = setTimeout(() => { told = sign; go("discord/now", on ? { file: s.file, at: media.currentTime, long: media.duration || s.seconds || 0 } : {}).catch(() => { told = ""; }); }, 700);
  }
  ["playing", "pause", "seeked", "ended", "emptied"].forEach(e => media.addEventListener(e, tell));

  // ==== Settings ==============================================================================================
  let S = null;
  function settings() {
    const rows = $("controlRows"); if (S || !rows || !rows.children.length || !more()) return;
    const listen = [...rows.children].find(n => (n.querySelector("h3") || {}).textContent === "Listening"); if (!listen) return;
    const deep = MD.deep && switched("Moving covers", "The cover on the big player gets depth, drifts slowly and follows your mouse.", MD.deep.on, MD.deep.set), gap = MD.gapless && switched("Gapless", "One song runs into the next without a silence in between. Crossfade takes its place when that's on.", MD.gapless.on, MD.gapless.set);
    listen.append(...[gap, deep].filter(Boolean), MD.buttonRow("Equalizer", "Ten bands, ready-made sounds, and your own.", "Open", equalizer));
    const sec = el("section", "choices"), own = more().discord || {}, dis = MD.switchRow("discord", "Show the song in your Discord status", "Your friends on Discord see what you're playing, from the Discord program on this PC. Off until you switch it on."), said = el("p", "grey");
    sec.append(el("h3", "", "Discord"), dis);
    if (!own.own) { const l = el("div", "set"), w = el("span", "grow"), g = el("span", "inset"), i = el("input"); i.type = "text"; i.value = options().discord_id || ""; i.placeholder = "Application ID"; i.setAttribute("aria-label", "Discord application ID"); w.append(el("b", "", "Application ID"), el("span", "grey", "Discord wants a number for each program that does this. Make one for free at discord.com/developers, call it Nightsung, and paste its Application ID.")); g.append(i, btn("Save", () => { choose({ changes: { discord_id: i.value.replace(/\D/g, "") } }); told = ""; setTimeout(tell, 800); })); l.append(w, g); sec.append(l); }
    sec.append(said); listen.after(sec); S = { said }; if (MD.newSettings) MD.newSettings();
  }
  MD.choiceDraws.push(() => { told = "?"; tell(); });
  function draw() {
    settings(); if (splitOpen) splitOpen();
    if (S) put(S.said, options().discord ? (more().discord || {}).told || ((more().discord || {}).ready ? "Play a song to see it there." : "It starts once the application ID is filled in.") : "");
  }
  MD.studio = { items, equalizer, split, piece, mixesWith, mixes, fits, chain };
  MD.draws.push(draw); document.addEventListener("md-page", draw); draw();
})();
