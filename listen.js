// Listening: even volume, crossfade, the sleep timer, the keyboard's media keys and a mini player
// that stays on top. library.js has the player; this adds to it.
(function () {
  "use strict";
  const MD = window.MD, lib = MD && MD.lib, kit = MD && MD.kit;
  if (!lib || !kit) return;
  const { $, el, icon, put, toast, lost, served, keep, kept, plural, num } = MD;
  const { go, more, wait } = kit;
  const media = lib.media, P = lib.parts;
  const on = () => { const m = more(); return !!(m && m.v >= 6); };
  const TARGET = -14;                      // how loud every song is played with Even volume (LUFS)
  let even = kept("even", "") === "1", cross = +kept("crossfade", "0") || 0;
  let sleepAt = 0, sleepEnd = false, sleepTimer = 0, sleeping = false;

  // ==== Even volume ===========================================================================
  // Each song is measured once (the PC does it the first time it's played, or all at once from
  // Settings); loud songs are then turned down to the same loudness. Quiet ones can't be turned up
  // past the volume you set.
  const loud = new Map();
  let gain = 1, gainGoal = 1, asking = "", ramp = 0;
  const gainFor = s => { const v = s && loud.get(s.file); return even && v != null && !lib.film() ? Math.min(1, Math.pow(10, (TARGET - v) / 20)) : 1; };
  function setGain(goal, slow) {
    gainGoal = goal; clearInterval(ramp);
    if (!slow) { gain = goal; lib.setGain(gain); return; }
    ramp = setInterval(() => {
      gain += (gainGoal - gain) * 0.25;
      if (Math.abs(gainGoal - gain) < 0.005) { gain = gainGoal; clearInterval(ramp); }
      lib.setGain(gain);
    }, 60);
  }
  function measure() {
    const s = lib.now();
    if (!s) return;
    if (!even || !served || !on() || loud.has(s.file)) return setGain(gainFor(s));
    setGain(gainFor(s));
    if (asking === s.file) return;
    asking = s.file;
    go("loud", { files: [s.file], measure: true }).then(r => {
      Object.entries(r.songs || {}).forEach(([f, v]) => loud.set(f, v));
      if (lib.now() && lib.now().file === s.file) setGain(gainFor(s), true);
    }).catch(() => {}).then(() => { if (asking === s.file) asking = ""; });
  }
  media.addEventListener("loadstart", measure);
  function setEven(yes) {
    even = yes; keep("even", yes ? "1" : "");
    measure(); drawSettings();
    toast(yes ? "Even volume is on: loud songs are turned down to match the others." : "Even volume is off.");
  }

  // ==== Crossfade ===============================================================================
  // The end of a song keeps playing on its own while the next one starts, one fading out as the
  // other fades in. Not for music videos.
  const tail = new Audio();
  tail.preload = "auto";
  let fading = null, ready = "";
  function stopTail() {
    fading = null; ready = "";
    tail.pause(); tail.removeAttribute("src"); tail.load();
    lib.setFade(sleeping ? 0 : 1);
  }
  media.addEventListener("timeupdate", () => {
    if (!cross || fading || sleeping || sleepEnd || lib.film() || !lib.now() || media.paused) return;
    const long = media.duration, left = long - media.currentTime;
    if (!isFinite(left) || long < cross * 2 + 10 || !lib.goesOn()) return;
    if (left <= cross + 4 && ready !== media.currentSrc) { ready = media.currentSrc; tail.src = ready; tail.load(); }
    if (left <= cross && ready === media.currentSrc) startFade(left);
  });
  function startFade(left) {
    const vol = media.volume;
    if (MD.player && MD.player.join) MD.player.join(tail);
    tail.currentTime = media.currentTime + 0.05;
    tail.volume = vol;
    tail.play().catch(() => {});
    fading = { t0: performance.now(), long: Math.max(1, left) * 1000, vol };
    lib.setFade(0);
    lib.step(1, true);
    tick();
  }
  function tick() {
    if (!fading) return;
    const k = Math.min(1, (performance.now() - fading.t0) / fading.long);
    tail.volume = Math.max(0, Math.min(1, fading.vol * Math.cos(k * Math.PI / 2)));
    lib.setFade(Math.sin(k * Math.PI / 2));
    if (k >= 1) stopTail(); else setTimeout(tick, 50);
  }
  media.addEventListener("pause", () => { if (fading && performance.now() - fading.t0 > 800) stopTail(); });
  function setCross(n) {
    cross = n; keep("crossfade", String(n));
    if (!n && fading) stopTail();
    drawSettings();
    toast(n ? "Songs now fade into each other over " + n + " seconds." : "Crossfade is off: each song plays to its end.");
  }

  // ==== Sleep timer ================================================================================
  function setSleep(min) {
    clearTimeout(sleepTimer); sleepAt = 0; sleepEnd = false;
    if (min === "end") { sleepEnd = true; toast("The music stops at the end of this song."); }
    else if (min) { sleepAt = Date.now() + min * 60000; sleepTimer = setTimeout(goToSleep, min * 60000); toast("The music stops in " + min + " minutes."); }
    else toast("The sleep timer is off.");
    drawButton();
  }
  function goToSleep() {             // fades out over 8 seconds, then stops
    sleeping = true; sleepAt = 0;
    if (fading) stopTail();
    const t0 = performance.now();
    const down = () => {
      const k = Math.min(1, (performance.now() - t0) / 8000);
      lib.setFade(1 - k);
      if (k < 1 && !media.paused) return setTimeout(down, 80);
      media.pause(); sleeping = false; lib.setFade(1); drawButton();
    };
    down();
  }
  MD.onEnded = () => {
    if (!sleepEnd) return true;
    sleepEnd = false; drawButton();
    toast("The music stopped, as you asked. Good night.");
    return false;
  };
  const sleepWords = () => sleepEnd ? "Stops after this song" : sleepAt ? "Stops in " + Math.max(1, Math.round((sleepAt - Date.now()) / 60000)) + " min" : "Sleep timer";

  // ==== The keyboard's media keys and Windows' volume pop-up ===========================================
  // library.js tells it the song and handles play, pause, next and back; this adds jumping around.
  if ("mediaSession" in navigator) {
    const handle = (k, f) => { try { navigator.mediaSession.setActionHandler(k, f); } catch (e) { /* an older browser */ } };
    handle("seekto", d => { if (d && isFinite(d.seekTime)) media.currentTime = d.seekTime; });
    handle("seekbackward", d => { media.currentTime = Math.max(0, media.currentTime - (d && d.seekOffset || 10)); });
    handle("seekforward", d => { media.currentTime = Math.min(media.duration || 0, media.currentTime + (d && d.seekOffset || 10)); });
    handle("stop", () => media.pause());
    let told = 0;
    const where = () => {
      try {
        if (!isFinite(media.duration) || !media.duration) return;
        navigator.mediaSession.setPositionState({ duration: media.duration, position: Math.min(media.currentTime, media.duration), playbackRate: media.playbackRate || 1 });
      } catch (e) { /* not supported */ }
    };
    media.addEventListener("timeupdate", () => { if (Date.now() - told > 4000) { told = Date.now(); where(); } });
    ["seeked", "durationchange", "play"].forEach(e => media.addEventListener(e, where));
    ["play", "pause"].forEach(e => media.addEventListener(e, () => { navigator.mediaSession.playbackState = media.paused ? "paused" : "playing"; }));
  }

  // ==== The mini player =============================================================================
  // A small window that stays on top of the others (Chrome and Edge can do it).
  let pip = null;
  async function mini() {
    if (window.NIGHTSUNG_WINDOW) {
      if (window.NIGHTSUNG_WINDOW >= 2) window.open("/nightsung/mini");
      else toast("The mini player needs the newest Nightsung window. Install the latest setup once, from nightsung's page on GitHub.");
      return;
    }
    if (pip) { pip.focus(); return; }
    if (!("documentPictureInPicture" in window)) {
      toast("A mini player that stays on top needs a recent Chrome or Edge. Open the app in one of them to use it.");
      return;
    }
    let w;
    try { w = await window.documentPictureInPicture.requestWindow({ width: 360, height: 112 }); } catch (e) { toast("The mini player couldn't open."); return; }
    pip = w;
    const css = getComputedStyle(document.body), color = n => css.getPropertyValue(n).trim();
    const style = w.document.createElement("style");
    style.textContent = `
      html, body { margin: 0; height: 100%; }
      body { display: flex; align-items: center; gap: 12px; padding: 12px; box-sizing: border-box; overflow: hidden;
             background: ${color("--solid") || "#1D1D1F"}; color: ${color("--text") || "#fff"}; font: 14px/1.3 ${color("--font") || "system-ui, sans-serif"}; user-select: none; }
      .pic { width: 84px; height: 84px; flex: none; border-radius: 4px; background: ${color("--row") || "#212123"} center/cover; display: grid; place-items: center; }
      .pic svg { width: 32px; height: 32px; opacity: .5; }
      .words { min-width: 0; flex: 1; display: grid; gap: 2px; }
      .words b, .words span { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
      .words span { opacity: .7; font-size: 13px; }
      .keys { display: flex; gap: 2px; margin-top: 6px; }
      button { width: 38px; height: 38px; border: 0; border-radius: 50%; background: none; color: inherit; display: grid; place-items: center; cursor: pointer; padding: 0; }
      button:hover { background: rgba(127,127,127,.2); }
      button.main { background: ${color("--accent") || "#F1F1EF"}; color: ${color("--on-accent") || "#141415"}; }
      svg.i { width: 20px; height: 20px; fill: none; stroke: currentColor; stroke-width: 1.6; stroke-linecap: round; stroke-linejoin: round; }
      svg.solid { fill: currentColor; }
      .bar { height: 3px; border-radius: 2px; background: rgba(127,127,127,.3); margin-top: 6px; overflow: hidden; }
      .bar i { display: block; height: 100%; width: 0; background: ${color("--accent") || "#F1F1EF"}; }`;
    w.document.head.append(style);
    w.document.title = "Nightsung";
    const sprite = document.querySelector("svg defs");
    if (sprite) w.document.body.append(sprite.closest("svg").cloneNode(true));
    const d = w.document, mk = (tag, cls) => { const e = d.createElement(tag); if (cls) e.className = cls; return e; };
    const pic = mk("div", "pic"), words = mk("div", "words"), title = mk("b"), by = mk("span"), keys = mk("div", "keys"), bar = mk("div", "bar"), fill = mk("i");
    pic.append(icon("note"));
    const key = (name, label, run, cls) => { const b = mk("button", cls); b.type = "button"; b.title = label; b.setAttribute("aria-label", label); b.append(icon(name)); b.addEventListener("click", run); return b; };
    const back = key("prev", "Previous song", () => lib.step(-1)), play = key("play", "Play", () => lib.toggle(), "main"), next = key("next", "Next song", () => lib.step(1));
    keys.append(back, play, next); bar.append(fill); words.append(title, by, keys, bar);
    d.body.append(pic, words);
    const paint = () => {
      const s = lib.now();
      title.textContent = s ? s.title : "Nothing playing";
      by.textContent = s ? s.artist : "";
      pic.style.backgroundImage = s && s.flags & 1 ? "url(\"" + location.origin + lib.address("art", s.file) + "\")" : "";
      pic.firstChild.style.display = s && s.flags & 1 ? "none" : "";
      play.replaceChildren(icon(media.paused ? "play" : "pause", "solid"));
      fill.style.width = media.duration ? media.currentTime / media.duration * 100 + "%" : "0";
    };
    const events = ["play", "pause", "loadstart", "timeupdate"];
    events.forEach(e => media.addEventListener(e, paint));
    paint();
    w.addEventListener("pagehide", () => { events.forEach(e => media.removeEventListener(e, paint)); pip = null; });
  }

  // The app's own small window can't reach this page, so they talk over a channel: this side says what's playing, that side what to do.
  if (window.NIGHTSUNG_WINDOW >= 2 && window.BroadcastChannel) {
    const line = new BroadcastChannel("nightsung-mini"); let there = 0, before = "";
    const tell = () => {
      if (Date.now() - there > 6000) return;
      const s = lib.now(), css = getComputedStyle(document.body), w = lib.words(), t = media.currentTime, sung = s && w.file === s.file ? w.lines.filter(l => l.text && (l.at == null ? l.t : l.at) <= t + .1).pop() : null, like = P.vol && document.querySelector("#player .like");
      const now = { title: s ? s.title : "", by: s ? s.artist : "", art: s && s.flags & 1 ? lib.address("art", s.file) : "", paused: media.paused, long: media.duration || s && s.seconds || 0, liked: !!like && like.getAttribute("aria-pressed") === "true", line: sung ? sung.text : "",
        dark: css.colorScheme.includes("dark"), colours: Object.fromEntries(["--solid", "--text", "--grey", "--accent", "--on-accent", "--row"].map(n => [n, css.getPropertyValue(n).trim()])) }, sign = JSON.stringify(now);
      line.postMessage({ at: t, now: sign === before ? null : now }); before = sign;
    };
    line.onmessage = ev => {
      const m = ev.data || {}; there = Date.now();
      if (m.do === "hello") before = ""; else if (m.do === "toggle") lib.toggle(); else if (m.do === "next") lib.step(1); else if (m.do === "back") lib.step(-1);
      else if (m.do === "like") { const l = document.querySelector("#player .like"); if (l) l.click(); } else if (m.do === "seek" && isFinite(m.to) && media.duration) media.currentTime = m.to * media.duration;
      if (m.do !== "here") setTimeout(tell, 30);
    };
    ["play", "pause", "loadstart", "timeupdate", "seeked"].forEach(e => media.addEventListener(e, tell));
  }

  // ==== The player's button ============================================================================
  const opts = MD.button("round-btn listen-btn", "sliders", "Speed, sound, sleep timer and more", openMenu);
  P.big.before(opts);
  function openMenu() {
    MD.menu([
      MD.player && { icon: "clock", words: "Speed: " + (MD.player.speed() === 1 ? "normal" : MD.player.speedWord(MD.player.speed())), run: () => MD.player.speedMenu(opts) },
      MD.player && { icon: "wave", words: "Sound: " + MD.player.sound(), run: () => MD.player.soundMenu(opts) },
      { icon: even ? "check" : "wave", words: even ? "Even volume: on" : "Even volume", run: () => setEven(!even) },
      { icon: cross ? "check" : "repeat", words: cross ? "Crossfade: " + cross + " seconds" : "Crossfade", run: () => MD.menu([0, 3, 6, 10].map(n => ({
        icon: n === cross ? "check" : "clock", words: n ? n + " seconds" : "Off", run: () => setCross(n) })), opts, 0, 0, "Crossfade") },
      { icon: sleepAt || sleepEnd ? "check" : "moon", words: sleepWords(), run: () => MD.menu([
        ...[15, 30, 45, 60, 90].map(n => ({ icon: "clock", words: n + " minutes", run: () => setSleep(n) })),
        { icon: "stop", words: "At the end of this song", run: () => setSleep("end") },
        (sleepAt || sleepEnd) && { icon: "cross", words: "Turn it off", run: () => setSleep(0) }].filter(Boolean), opts, 0, 0, "Stop the music in…") },
      !window.ON_PHONE && { icon: "mini", words: "Mini player on top", run: mini }
    ].filter(Boolean), opts, 0, 0, "Listening");
  }
  function drawButton() {
    opts.hidden = !served || !on();
    const set = !!(sleepAt || sleepEnd);
    opts.setAttribute("aria-pressed", set);
    const words = set ? sleepWords() : "Speed, sound, sleep timer and more";
    if (opts.title !== words) { opts.title = words; opts.setAttribute("aria-label", words); opts.replaceChildren(icon(set ? "moon" : "sliders")); }
  }
  setInterval(() => { if (sleepAt) drawButton(); }, 30000);

  // ==== Settings ===================================================================================
  let S = null;
  function settings() {
    if (S || !on() || !$("controlRows").children.length) return;
    const sec = el("section", "choices");
    const sw = (title, help, get, set) => {
      const l = el("label", "set"), w = el("span", "grow"), s = el("span", "switch"), x = el("input");
      x.type = "checkbox"; x.setAttribute("role", "switch"); w.append(el("b", "", title), el("span", "grey", help)); s.append(x, el("i")); l.append(w, s);
      x.addEventListener("change", () => set(x.checked));
      return { l, x, get };
    };
    const ev = sw("Even volume", "Loud songs are turned down to match the others, so you don't have to reach for the volume. Each song is measured once, the first time it plays.", () => even, setEven);
    const all = MD.buttonRow("Measure them all now", "", "Measure", () => {
      const b = all.querySelector("button");
      if (more().loud.status === "running") return go("loud/stop", {}).catch(lost);
      wait(b, "Starting…", () => go("loud/all", {})).then(r => { if (r.message) toast(r.message); });
    });
    const cr = el("label", "set"), cw = el("span", "grow"), pick = el("select");
    cw.append(el("b", "", "Crossfade"), el("span", "grey", "The next song starts while the last one fades out. Not for music videos."));
    [[0, "Off"], [3, "3 seconds"], [6, "6 seconds"], [10, "10 seconds"]].forEach(([v, w]) => { const o = el("option", "", w); o.value = v; pick.appendChild(o); });
    pick.setAttribute("aria-label", "Crossfade");
    pick.addEventListener("change", () => setCross(+pick.value));
    cr.append(cw, pick);
    const keys = el("div", "set"), kw = el("span", "grow");
    kw.append(el("b", "", "Media keys and Windows"), el("span", "grey", "The play, pause, next and back keys on your keyboard work, and the song shows in Windows' volume pop-up with its cover. The sleep timer and the mini player are on the player's " + "sliders button."));
    keys.append(kw);
    sec.append(el("h3", "", "Listening"), ev.l, all, cr, keys);
    $("controlRows").firstElementChild.after(sec);
    S = { ev, all, pick };
    drawSettings();
  }
  function drawSettings() {
    if (!S) return;
    const m = more(), l = m && m.loud;
    S.ev.x.checked = even;
    S.pick.value = String(cross);
    if (!l) return;
    const run = l.status === "running";
    put(S.all.querySelector(".grey"), run ? "Measuring: " + num(l.done) + " of " + num(l.total) + "…" : num(l.known) + (l.known === 1 ? " song is" : " songs are") + " measured. The others are measured as they play.");
    put(S.all.querySelector("button"), run ? "Stop" : "Measure");
  }

  // ==== Keeping up with the app ===================================================================
  function draw() {
    drawButton();
    if (!on()) return;
    settings();
    if (body().dataset.page === "controls") drawSettings();
  }
  const body = () => document.body;
  MD.listen = { mini, setSleep, setEven, setCross, stops: () => sleepEnd || sleeping || !!sleepAt && sleepAt - Date.now() < 25000 };
  MD.draws.push(draw);
  document.addEventListener("md-page", draw);
  drawButton();
})();
