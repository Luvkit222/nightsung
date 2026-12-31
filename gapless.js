// Gapless: one song runs into the next without a silence in between. The player can only hold one song, and needs a moment
// to change it. So the PC makes one piece of sound out of the end of this song and the beginning of the next (studio.py),
// and that piece plays while the player changes songs behind it:
//
//   the player   ...song A.........| (closed)  A ends, B starts, B is lined up | song B...
//   the piece               (closed)|..end of A, beginning of B................|
//
// Both changes happen where the two sound exactly the same. To find that, the last moments of both are laid over each other
// (`apart`). When anything doesn't fit, the player simply changes songs the way it always did.
(function () {
  "use strict";
  const MD = window.MD, lib = MD && MD.lib;
  if (!lib || window.ON_PHONE || !MD.served) return;
  const media = lib.media, { TOKEN, keep, kept } = MD, SIZE = 32768;
  let on = kept("gapless", "1") === "1", job = null, wrong = 0;
  const same = (p, q) => !!p && !!q && p.file === q.file;                // the library may have been read again in the meantime
  const later = ms => new Promise(r => setTimeout(r, ms));
  const wanted = () => on && !MD.away && !lib.film() && !media.muted && media.playbackRate === 1 && kept("crossfade", "0") === "0" && !(MD.listen && MD.listen.stops && MD.listen.stops()) && wrong < 3;

  // ==== How far apart two recordings of the same sound are ====================================================
  function fft(re, im) {
    const n = re.length;
    for (let i = 1, j = 0; i < n; i++) { let b = n >> 1; for (; j & b; b >>= 1) j ^= b; j ^= b; if (i < j) { let t = re[i]; re[i] = re[j]; re[j] = t; t = im[i]; im[i] = im[j]; im[j] = t; } }
    for (let len = 2; len <= n; len <<= 1) {
      const a = -2 * Math.PI / len, wr = Math.cos(a), wi = Math.sin(a), h = len >> 1;
      for (let i = 0; i < n; i += len) {
        let cr = 1, ci = 0;
        for (let k = i; k < i + h; k++) {
          const xr = re[k + h] * cr - im[k + h] * ci, xi = re[k + h] * ci + im[k + h] * cr;
          re[k + h] = re[k] - xr; im[k + h] = im[k] - xi; re[k] += xr; im[k] += xi;
          const t = cr * wr - ci * wi; ci = cr * wi + ci * wr; cr = t;
        }
      }
    }
  }
  /** By how many samples `a` is ahead of `b`, or null when they aren't the same sound. {n, sure}; n is 0 with silence. */
  function apart(a, b, most) {
    const N = SIZE * 2, ar = new Float64Array(N), ai = new Float64Array(N), br = new Float64Array(N), bi = new Float64Array(N);
    let ea = 0, eb = 0;
    for (let i = 0; i < SIZE; i++) { ar[i] = a[i]; br[i] = b[i]; ea += a[i] * a[i]; eb += b[i] * b[i]; }
    if (ea / SIZE < 1e-8 && eb / SIZE < 1e-8) return { n: 0, sure: 1, quiet: true };
    if (!ea || !eb) return null;
    fft(ar, ai); fft(br, bi);
    for (let i = 0; i < N; i++) { const r = ar[i] * br[i] + ai[i] * bi[i], m = ai[i] * br[i] - ar[i] * bi[i]; ar[i] = r; ai[i] = -m; }
    fft(ar, ai);                                                     // backwards, by way of the other sign
    let best = 0, at = 0;
    for (let k = -most; k <= most; k++) { const v = ar[(k + N) % N] / N; if (v > best) { best = v; at = k; } }
    // the part of both that lies on top of each other
    let ta = 0, tb = 0;
    for (let i = Math.max(0, at); i < SIZE + Math.min(0, at); i++) { ta += a[i] * a[i]; tb += b[i - at] * b[i - at]; }
    return { n: -at, sure: best / (Math.sqrt(ta * tb) || 1) };        // what came in later sits further to the right
  }

  // ==== The piece =============================================================================================
  const clean = j => { if (!j) return; if (job === j) job = null; j.over = true; if (j.src) { try { j.src.stop(j.g.ctx.currentTime + .05); } catch (e) { /* never started */ } setTimeout(() => { [j.src, j.hear, j.mine].forEach(n => n.disconnect()); if (j.ear) j.g.late.disconnect(j.ear); j.sound = null; }, 300); } };
  /** Back to the player alone, at once. */
  function drop(why) {
    const j = job; if (!j) return;
    if (j.g) { const t = j.g.ctx.currentTime; j.mine.gain.cancelScheduledValues(t); j.mine.gain.setTargetAtTime(0, t, .008); j.g.gate.gain.cancelScheduledValues(t); j.g.gate.gain.setTargetAtTime(1, t, .008); }
    if (why === "wrong") wrong++;
    j.why = why; MD.gapless.last = { why }; clean(j);
  }
  async function prepare(a, b) {
    const j = job = { a, b, state: "getting" };
    try {
      const g = MD.player.wired(); if (!g || g.ctx.state !== "running") throw new Error("no sound yet");
      j.g = g;
      const r = await fetch("/api/join?" + new URLSearchParams({ t: TOKEN, a: a.file, b: b.file, rate: g.ctx.sampleRate }));
      if (!r.ok) throw new Error("no piece");
      j.split = +r.headers.get("X-Split"); j.sound = await g.ctx.decodeAudioData(await r.arrayBuffer());
      if (job === j) j.state = "ready";
    } catch (e) { j.state = "none"; }
  }
  const listenTo = (g, node) => { const n = g.ctx.createAnalyser(); n.fftSize = SIZE; node.connect(n); return n; };
  /** Plays the piece from `off` seconds in, starting at the clock's `when`. Not to be heard until its gate opens. */
  function run(j, when, off) {
    const old = j.src; if (old) old.stop(when);
    j.src = j.g.ctx.createBufferSource(); j.src.buffer = j.sound; j.src.connect(j.hear); j.src.start(when, off); j.t0 = when; j.off = off;
  }
  const at = (j, t) => j.off + (t === undefined ? j.g.ctx.currentTime : t) - j.t0;            // where the piece is
  /** How many seconds the player is ahead of the piece, measured a few times. */
  async function measure(j, most) {
    const x = new Float32Array(SIZE), y = new Float32Array(SIZE), rate = j.g.ctx.sampleRate, got = [];
    for (let i = 0; i < 4 && !j.over; i++) {
      j.ear.getFloatTimeDomainData(x); j.own.getFloatTimeDomainData(y);
      const r = apart(x, y, Math.round(most * rate)); if (r && r.quiet) return 0;
      if (r && r.sure > .7) got.push(r.n);
      await later(23);
    }
    if (got.length < 2) return null;
    got.sort((p, q) => p - q);
    return got[got.length >> 1] / rate;
  }
  /** One gate closes while the other opens. Both let the same sound through, so nobody hears it. */
  function swap(j, toPiece) {
    const t = j.g.ctx.currentTime + .03, turn = (p, from, to) => { p.cancelScheduledValues(0); p.setValueAtTime(from, t); p.linearRampToValueAtTime(to, t + .02); };
    turn(j.mine.gain, toPiece ? 0 : media.volume, toPiece ? media.volume : 0); turn(j.g.gate.gain, toPiece ? 1 : 0, toPiece ? 0 : 1);
  }
  async function begin(j) {
    j.state = "in";
    const g = j.g, ctx = g.ctx;
    j.hear = ctx.createGain(); j.mine = ctx.createGain(); j.mine.gain.value = 0; j.hear.connect(j.mine); j.mine.connect(g.pre);
    j.own = listenTo(g, j.hear); j.ear = listenTo(g, g.late);
    const vol = () => media.volume || 1;
    run(j, ctx.currentTime + .05, Math.max(0, j.split - (media.duration - media.currentTime)));
    await later(950); if (j.over) return;
    const first = await measure(j, .45); if (j.over) return;
    if (first === null) return drop("wrong");
    const when = ctx.currentTime + .06; run(j, when, Math.max(0, at(j, when) + first));
    await later(880); if (j.over) return;
    const still = await measure(j, .05); if (j.over) return;
    if (still === null || Math.abs(still) > .0006 || !vol()) return drop("wrong");
    if (media.duration - media.currentTime < .3 || !same(lib.next(), j.b) || !wanted()) return drop("changed");
    swap(j, true); j.state = "playing"; j.fit = [first, still];
  }
  /** The next song has been put in the player: line it up with the piece, and hand over. */
  async function finish(j) {
    j.state = "out";
    const g = j.g, ctx = g.ctx;
    j.mine.gain.setTargetAtTime(media.volume, ctx.currentTime, .02);              // Even volume may want it louder or softer
    for (let go = 0; go < 3; go++) {
      while (!j.over && (media.paused || media.readyState < 3)) { if (at(j) > j.sound.duration - 1) return drop("late"); await later(30); }
      if (j.over) return;
      // the player goes a little ahead, and is then held back by exactly that much
      g.late.delayTime.value = 0;
      j.seeking = true; media.currentTime = Math.max(0, at(j) - j.split) + .3 + go * .25;
      await later(1050); j.seeking = false; if (j.over) return;
      const ahead = await measure(j, .6); if (j.over) return;
      if (ahead === null || ahead < 0 || ahead > .95) continue;
      g.late.delayTime.value = ahead;
      await later(860); if (j.over) return;
      const still = await measure(j, .05); if (j.over) return;
      if (still === null || Math.abs(still) > .0006) continue;
      swap(j, false); await later(120);
      wrong = 0; MD.gapless.last = { why: "", fit: [...j.fit, ahead, still] }; clean(j); return;
    }
    drop("wrong");
  }

  // The sound's way out is set up as a song starts: halfway through, that could be heard. Only after a click, or it would stay silent.
  media.addEventListener("loadstart", () => { if (on && MD.player && !MD.player.wired() && navigator.userActivation && navigator.userActivation.hasBeenActive) MD.player.graph(); });

  // ==== When ==================================================================================================
  media.addEventListener("timeupdate", () => {
    const left = media.duration - media.currentTime, a = lib.now();
    if (!isFinite(left) || !a || media.paused || media.duration < 40 || left > 22) return;
    if (!job) {
      if (left < 9 || !wanted() || !MD.player || !MD.player.wired()) return;
      const b = lib.next(); if (b && !same(a, b) && !(b.seconds && b.seconds < 40)) prepare(a, b);
    } else if (job.state === "ready" && left < 7.5) { if (left > 3.2 && wanted() && same(lib.next(), job.b) && same(lib.now(), job.a)) begin(job); else drop("changed"); }
  });
  media.addEventListener("loadstart", () => {
    const j = job, g = j && j.g; if (!j) return;
    if (j.state === "playing" && same(lib.now(), j.b) && at(j) > j.split - 1.5) finish(j);
    else { drop("changed"); if (g && !j.src) g.gate.gain.value = 1; }
  });
  media.addEventListener("ended", () => { const j = job; if (j && j.state === "playing") setTimeout(() => { if (job === j && !same(lib.now(), j.b)) drop("stopped"); }, 80); });
  media.addEventListener("pause", () => { const j = job; if (j && j.src && !media.ended) setTimeout(() => { if (job === j && media.paused && !media.ended && media.readyState > 1) drop("paused"); }, 0); });
  media.addEventListener("seeking", () => { const j = job; if (j && j.src && !j.seeking) { if (media.currentTime < .05 && j.state === "out") return; drop("moved"); } });
  media.addEventListener("ratechange", () => { if (job && job.src && media.playbackRate !== 1) drop("speed"); });
  media.addEventListener("volumechange", () => { const j = job; if (j && j.mine && (j.state === "playing" || j.state === "out")) j.mine.gain.setTargetAtTime(media.muted ? 0 : media.volume, j.g.ctx.currentTime, .02); });
  // a new song that didn't come through here isn't held back any more
  media.addEventListener("loadstart", () => { const g = !job && MD.player && MD.player.wired(); if (g) g.late.delayTime.value = 0; });

  MD.gapless = { on: () => on, set: yes => { on = yes; wrong = 0; keep("gapless", yes ? "1" : ""); if (!yes) drop("off"); }, apart, last: null, state: () => job && job.state };
})();
