// The visualizer: the scenes of the launch animations (launch.js), moving with the music, over the whole of the big player. It's
// the fourth way to look at the song that plays, next to Artwork, Lyrics and Queue (nowplaying.js). Only here is there anything to
// work out for it: with another view open, or the window out of sight, nothing is drawn.
(function () {
  "use strict";
  const MD = window.MD, lib = MD && MD.lib, L = window.Launch;
  if (!lib || !L || window.ON_PHONE || !MD.np) return;
  const { $, el, icon, keep, kept } = MD, body = document.body, stage = $("stage"), media = lib.media, calm = matchMedia("(prefers-reduced-motion: reduce)");
  const box = el("div", "vis"), row = el("div", "vis-pick"), none = el("p", "vis-none grey");
  box.setAttribute("aria-hidden", "true"); row.setAttribute("role", "radiogroup"); row.setAttribute("aria-label", "Visualizer");
  stage.insertBefore(box, stage.firstChild); stage.append(row, none);
  const STYLES = L.STYLES.filter(s => L.DEEP.includes(s.id)).concat([{ id: "turns", name: "Take turns" }]);
  let style = kept("visual", "hole"), shown = "", canvas = null, paint = null, frame = 0, ear = null, data = null, t = 0, last = 0, k = 0, slow = 0, scale = 1, top = .3, art = "", swapAt = 0;
  if (!STYLES.some(s => s.id === style)) style = "hole";
  const chips = STYLES.map(s => {
    const b = el("button", "vis-chip", s.name); b.type = "button"; b.setAttribute("role", "radio"); b.dataset.id = s.id;
    b.addEventListener("click", () => pick(s.id)); row.append(b); return b;
  });
  const mark = () => chips.forEach(b => { const on = b.dataset.id === style; b.setAttribute("aria-checked", on); b.tabIndex = on ? 0 : -1; });
  row.addEventListener("keydown", ev => {
    const by = { ArrowRight: 1, ArrowLeft: -1 }[ev.key]; if (!by) return;
    ev.preventDefault(); ev.stopPropagation();
    const i = (chips.findIndex(b => b.dataset.id === style) + by + chips.length) % chips.length; chips[i].focus(); pick(STYLES[i].id);
  });
  function pick(id) { style = id; keep("visual", id); mark(); show(id === "turns" ? L.DEEP[Math.floor(Math.random() * L.DEEP.length)] : id); }
  function show(id) { shown = id; k = 0; t = 0; swapAt = performance.now(); if (id === "covers") covers(); }
  mark();

  // ==== What the music does ===================================================================================
  const music = { bass: 0, middle: 0, high: 0, live: 1, spec: new Float32Array(24) }, EDGE = Array.from({ length: 25 }, (_, i) => 36 * Math.pow(12000 / 36, i / 24));
  let calmBass = 0;
  function hear(dt) {
    const g = MD.player && MD.player.wired && MD.player.wired();
    if (g && !ear) { ear = g.ctx.createAnalyser(); ear.fftSize = 4096; ear.smoothingTimeConstant = 0; ear.minDecibels = -85; ear.maxDecibels = -12; g.pre.connect(ear); data = new Uint8Array(ear.frequencyBinCount); }
    const quiet = !ear || media.paused || MD.away, wide = ear ? ear.context.sampleRate / 4096 : 1;
    if (!quiet) ear.getByteFrequencyData(data);
    let most = 0; const now = [];
    for (let i = 0; i < 24; i++) {
      const a = Math.max(1, Math.floor(EDGE[i] / wide)), b = Math.max(a + 1, Math.ceil(EDGE[i + 1] / wide)); let v = 0;
      if (!quiet) for (let j = a; j < b; j++) v = Math.max(v, data[j]);
      now[i] = v / 255 * (.72 + i / 24 * .5); most = Math.max(most, now[i]);
    }
    top += (Math.max(.25, most) - top) * Math.min(1, dt * (most > top ? 6 : .25));                // soft songs move as much as loud ones
    for (let i = 0; i < 24; i++) { const v = Math.pow(Math.min(1, now[i] / top), 1.7), s = music.spec[i]; music.spec[i] = s + (v - s) * Math.min(1, dt * (v > s ? 34 : 7)); }
    const mean = (a, b) => { let s = 0; for (let i = a; i < b; i++) s += music.spec[i]; return s / (b - a); };
    const low = mean(0, 6); calmBass += (low - calmBass) * Math.min(1, dt * 1.6);                 // a beat is what stands out from the bass that's always there
    const hit = Math.min(1, Math.max(0, low - calmBass * .72) * 2.1), soft = calm.matches ? .25 : 1;
    music.bass += (hit * soft - music.bass) * Math.min(1, dt * (hit > music.bass ? 40 : 8)); music.middle = mean(8, 15) * soft * .9; music.high = mean(17, 24) * soft;
    return quiet ? 0 : mean(0, 24);
  }

  // ==== Drawing ===============================================================================================
  const open = () => MD.np.open() && MD.np.mode() === "visual" && !document.hidden;
  function fit() { if (!canvas) return; const w = Math.max(2, Math.round(box.clientWidth * Math.min(devicePixelRatio || 1, 1.5) * scale)), h = Math.max(2, Math.round(box.clientHeight * Math.min(devicePixelRatio || 1, 1.5) * scale)); if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; } }
  function draw(now) {
    frame = 0;
    if (!open()) { stop(); return; }
    const dt = Math.min(.1, (now - last) / 1000 || .016); last = now;
    const loud = hear(dt); t += dt * (media.paused ? .25 : (calm.matches ? .35 : .55) + loud * .9 + music.bass * .5); k = Math.min(1, k + dt / 1.8);
    if (style === "turns" && now - swapAt > 45000) show(L.DEEP[(L.DEEP.indexOf(shown) + 1) % L.DEEP.length]);
    // too much for this PC: fewer, bigger dots
    if (dt > .03) { if (++slow > 40 && scale > .4) { scale *= .8; slow = 0; fit(); } } else slow = Math.max(0, slow - .5);
    try { paint.draw(shown, 2.6 + t, k, 0, music); } catch (e) { console.warn(e); failed(); return; }
    frame = requestAnimationFrame(draw);
  }
  function failed() { none.textContent = "This PC can't draw the visualizer."; stop(); }
  function start() {
    if (frame || !open()) return;
    if (MD.player && MD.player.graph) MD.player.graph();
    if (!paint) {
      canvas = el("canvas"); box.replaceChildren(canvas);
      canvas.addEventListener("webglcontextlost", ev => { ev.preventDefault(); stop(true); setTimeout(start, 500); });
      try { paint = L.painter(canvas, ""); } catch (e) { paint = null; }
      if (!paint) return failed();
    }
    none.textContent = MD.away ? "The music plays on another device, so there's nothing to hear here." : "";
    fit(); if (!shown) pick(style); if (shown === "covers") covers();
    last = performance.now(); frame = requestAnimationFrame(draw);
  }
  function stop(all) { cancelAnimationFrame(frame); frame = 0; if (all || !MD.np.open()) { if (paint) paint.done(); paint = null; canvas = null; shown = ""; art = ""; box.replaceChildren(); } }
  /** The covers in the tunnel are of what's in the queue, and then of the rest of your library. */
  function covers() {
    const q = lib.queue(), seen = new Set(), all = [...q.list.slice(Math.max(0, q.at)), ...lib.songs()].filter(s => s && s.flags & 1 && !seen.has(s.who + s.album) && seen.add(s.who + s.album)).slice(0, 16), key = all.map(s => s.file).join("|");
    if (!all.length || key === art) return; art = key;
    const c = el("canvas"), g = c.getContext("2d"), S = 256; c.width = c.height = S * 4;
    Promise.all(all.map(s => new Promise(done => { const i = new Image(); i.onload = () => done(i); i.onerror = () => done(null); i.src = lib.address("art", s.file); }))).then(pics => {
      pics = pics.filter(Boolean); if (!pics.length || art !== key || !paint) return;
      for (let i = 0; i < 16; i++) { const p = pics[i % pics.length], n = Math.min(p.naturalWidth, p.naturalHeight); g.drawImage(p, (p.naturalWidth - n) / 2, (p.naturalHeight - n) / 2, n, n, i % 4 * S, (i >> 2) * S, S, S); }
      paint.art(c);
    });
  }
  addEventListener("resize", fit);
  document.addEventListener("visibilitychange", start);
  new MutationObserver(start).observe(body, { attributes: true, attributeFilter: ["class", "data-np"] });
  MD.visual = { pick, style: () => style, music, state: () => ({ shown, frame: !!frame, scale }) };
  start();
})();
