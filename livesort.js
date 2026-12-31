// Live sort: while music comes in, its covers go round until they're here, and then land in their folder (the Activity page).
// It only shows what the app says has really happened, or the labelled demo. Five ways to see the same thing:
//   tornado   the covers go round in a whirlwind; what's coming in hangs at the front, and drops out of the bottom into its folder
//   hole      they circle a black hole; each one falls in, and its folder lights up
//   portal    they're pulled into one ring of light, and come out of the other one, over their folder; what fails is thrown back out
//   crate     they stand in a crate of records and flip past; the ones coming in are held up with their record out, and drop into their folder
//   simple    three plain lists: Found, Folders and Failed
(function () {
  "use strict";
  const MD = window.MD, kit = MD && MD.kit;
  const live = document.getElementById("live");
  if (!kit || !kit.rows || !live || !MD.joined) return;
  const { $, el, icon, put, plural, post, toast, lost, ask, copyText, keep, kept, served } = MD;
  const calm = matchMedia("(prefers-reduced-motion: reduce)"), small = matchMedia("(max-width: 620px)");
  const TAU = Math.PI * 2, SETTLED = { filed: 1, look: 1, owned: 1, held: 1 }, WAITING = { found: 1, busy: 1 };
  const MODES = [["tornado", "Tornado"], ["hole", "Black hole"], ["portal", "Portal"], ["crate", "Vinyl crate"], ["simple", "Simple"]];
  const mix = (a, b, t) => a + (b - a) * t, soft = t => t * t * (3 - 2 * t), out = t => 1 - Math.pow(1 - t, 3), clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const cloudRuns = () => { const c = ((MD.state() || {}).more || {}).scdl; return !!c && c.status === "running"; };
  const run = () => cloudRuns() || (MD.state() && MD.state().queue || []).some(i => i.status === "downloading");

  let mode = kept("live-mode", window.ON_PHONE ? "simple" : "tornado");
  if (!MODES.some(m => m[0] === mode)) mode = "tornado";
  const using = () => calm.matches ? "simple" : mode;      // the PC asks for less motion: the plain lists

  // ==== What's going on ==================================================================================
  let latest = null, fromApp = null, gotOne = false, demo = null, foldTimer = 0;
  let shown = { run: null, states: new Map(), pics: new Map(), flying: new Map() };

  function clear() {
    clearTimeout(foldTimer);
    latest = null; shown = { run: null, states: new Map(), pics: new Map(), flying: new Map() };
    whirl.clear(); lists.clear();
  }
  function hide() { clear(); live.hidden = true; if (MD.sorting) MD.sorting(); }
  function fold() {
    const mine = shown.run;
    if (calm.matches || document.hidden) return hide();
    live.animate([{ opacity: 1, transform: "none" }, { opacity: 0, transform: "translateY(-8px)" }], { duration: 250, easing: "ease-in" })
      .finished.then(() => { if (shown.run === mine) hide(); }).catch(() => {});
  }
  const visible = () => !document.hidden && live.getClientRects().length > 0;

  /** Show how things are now. `moving`: what has just changed may be seen changing. */
  function draw(now, moving) {
    clearTimeout(foldTimer);
    if (shown.run !== now.run) { clear(); shown.run = now.run; }
    const appears = live.hidden;
    latest = now; live.hidden = false;
    moving = moving && !calm.matches && visible();
    if (appears && moving) live.animate([{ opacity: 0, transform: "translateY(-8px)" }, { opacity: 1, transform: "none" }], { duration: 250 });
    const landed = [];
    now.songs.forEach(s => {
      const was = shown.states.get(s.id);
      if (was !== s.state && SETTLED[s.state] && (was || moving)) landed.push(s);
      if (s.state === "filed" && s.folder) shown.pics.set(s.folder, s);      // a folder wears the cover of what came in last
      shown.states.set(s.id, s.state);
    });
    const simple = using() === "simple";
    stage.dataset.mode = using();
    whirl.box.hidden = simple; lists.box.hidden = !simple;
    if (simple) { whirl.clear(); lists.draw(now); } else { lists.clear(); whirl.draw(now, landed, moving); }
    trays(now);
    const total = now.songs.filter(s => s.state !== "gone").length + (now.more || 0), left = now.songs.filter(s => WAITING[s.state]).length + (now.more || 0);
    put($("liveLine"), now.done ? now.line : (now.run === "demo" ? "Demo: " : "") + (total ? total - left + " of " + plural(total, "song") + " sorted" : "Getting the list of songs…"));
    if (now.done && !failedOf(now).length) foldTimer = setTimeout(fold, 8000);      // what failed stays until you've seen it
    if (MD.sorting) MD.sorting();
  }
  const failedOf = now => now ? now.songs.filter(s => s.state === "look") : [];
  function openFailed() { if (MD.failed) MD.failed.open(shown.run === "demo" ? { demo: failedOf(latest) } : { run: failedOf(latest), over: !!(fromApp && fromApp.done) }); }

  /** A right-click on a song: where it is, and what can be done with it. */
  function itemsOf(s) {
    const mine = MD.songCalled(s.title, s.artist), more = MD.state() && MD.state().more, real = MD.state() && !String(s.id).startsWith("demo");
    return [...(mine && MD.lib ? MD.lib.songItems(mine) : []),
      real && s.folder && { icon: "folder", words: "Open the folder it's in", run: () => more ? ask("/api/more/song/folder", { file: s.folder }) : ask("/api/open-folder", {}) },
      !mine && MD.youtube(s.title, s.artist),
      { icon: "paste", words: "Copy its name", run: () => copyText((s.artist ? s.artist + " - " : "") + s.title) }];
  }
  const folderItems = f => shown.run === "demo" ? null : [{ icon: "folder", words: "Open this folder", run: () => MD.state() && MD.state().more ? ask("/api/more/song/folder", { file: f.id }) : ask("/api/open-folder", {}) },
    { icon: "paste", words: "Copy its name", run: () => copyText(f.name) }];

  // ==== Parts they share ====================================================================================
  /** A cover. The made-up songs of the demo have painted ones. */
  function art(cls) {
    const a = el("span", "ls-art " + (cls || "")), pic = el("i");
    let was = null;
    a.append(icon("note"), pic);
    return { box: a, set(s) {
      const to = s ? s.paint || (u => u && "url(\"" + u + "\") center / cover")(MD.joined.picture(s)) || "" : "";
      if (to !== was) { was = to; pic.style.background = to; }
    } };
  }
  function folderCard(f) {
    const c = { el: el("div", "ls-card"), art: art("mid"), num: el("em") }, words = el("span", "ls-words");
    words.append(el("b", "", f.name), el("small", "", f.under));
    c.el.append(c.art.box, words, c.num);
    if (f.new) c.el.append(el("span", "newtag", "New"));
    c.el.title = f.name + (f.under ? ", " + f.under : "");
    MD.right(c.el, () => folderItems(f));
    return c;
  }
  function bump(c) {
    c.el.animate([{ transform: "none" }, { transform: "scale(1.05)" }, { transform: "none" }], { duration: 300, easing: "ease-out" });
    c.num.animate([{ transform: "translateY(70%)", opacity: 0 }, { transform: "none", opacity: 1 }], { duration: 240, easing: "ease-out" });
  }
  function failedCard() {
    const c = { el: el("button", "ls-card fail"), art: { box: el("span", "ls-art mid") }, num: el("em") }, words = el("span", "ls-words"), title = el("b"), line = el("small");
    c.el.type = "button"; c.art.box.append(icon("alert")); words.append(title, line); c.el.append(c.art.box, words, c.num);
    c.el.addEventListener("click", openFailed);
    c.set = n => { c.el.disabled = !n; put(title, "Failed"); put(line, n ? "See why" : "Nothing so far"); put(c.num, n ? String(n) : ""); };
    return c;
  }

  // the songs you have already, and the ones that wait for your OK: one line each, under everything
  const trayBox = el("div", "ls-trays"), tray = {};
  [["owned", "check", "Already in your library"], ["held", "clock", "Waiting for your OK"], ["had", "check", "Got from SoundCloud before, so skipped"]].forEach(([k, pic, words]) => {
    const t = tray[k] = { el: el("p", "ls-tray"), n: el("b"), names: el("span", "grey") };
    t.el.append(icon(pic), el("span", "", words), t.n, t.names); t.el.hidden = true; trayBox.append(t.el);
  });
  function trays(now) {
    Object.entries(tray).forEach(([k, t]) => {
      const s = now.songs.filter(x => x.state === k);
      if (k === "had") { t.el.hidden = !now.had; put(t.n, String(now.had || 0)); return; }
      t.el.hidden = !s.length; put(t.n, String(s.length)); put(t.names, s.slice(-6).reverse().map(x => x.title).join(", ") + (s.length > 6 ? "…" : ""));
    });
  }

  // ==== Simple: three lists ===================================================================================
  const lists = (() => {
    const box = el("div", "ls-lists"), MOST = 60;
    const column = (title, cls) => {
      const c = { box: el("section", cls), n: el("i"), ul: el("ul"), none: el("p", "grey") }, h = el("h4", "", title);
      h.append(c.n); c.box.append(h, c.none, c.ul); box.append(c.box);
      return c;
    };
    const found = column("Found", "ls-found"), folders = column("Folders", "ls-folders"), failed = column("Failed", "ls-failed");
    const why = kit.btn("See what went wrong", openFailed); why.hidden = true; failed.box.append(why);
    const songRow = () => {
      const r = { li: el("li", "ls-row"), art: art("mid"), title: el("b"), by: el("small"), what: el("span", "grey ls-what"), bar: el("u") }, words = el("span", "ls-words");
      words.append(r.title, r.by); r.li.append(r.art.box, words, r.what, r.bar);
      MD.right(r.li, () => itemsOf(r.s));
      return r;
    };
    const song = (r, s) => { r.s = s; r.art.set(s); put(r.title, s.title); put(r.by, s.artist || ""); r.li.title = s.title + (s.artist ? ", " + s.artist : ""); };
    const drawFound = kit.rows(found.ul, songRow, (r, s) => {
      song(r, s);
      const on = s.state === "busy";
      r.li.classList.toggle("busy", on);
      put(r.what, on ? Math.round((s.p || 0) * 100) + "%" : ""); r.bar.style.transform = "scaleX(" + (on ? s.p || 0 : 0) + ")";
    });
    const drawFailed = kit.rows(failed.ul, songRow, (r, s) => { song(r, s); put(r.by, [s.artist, s.why].filter(Boolean).join(" · ")); r.li.title = s.why || ""; });
    const drawFolders = kit.rows(folders.ul, f => { const c = folderCard(f), li = el("li"); li.append(c.el); return { li, c, n: 0 }; }, (r, f) => {
      const more = r.n && f.count > r.n;
      r.n = f.count; put(r.c.num, String(f.count)); r.c.art.set(shown.pics.get(f.id));
      if (more && visible() && !calm.matches) bump(r.c);
    });
    return { box,
      clear() { if (!found.ul.children.length && !folders.ul.children.length && !failed.ul.children.length) return; [drawFound, drawFailed, drawFolders].forEach(f => f([])); [found, folders, failed].forEach(c => c.ul.replaceChildren()); },
      draw(now) {
        const wait = now.songs.filter(s => s.state === "busy").concat(now.songs.filter(s => s.state === "found")), bad = failedOf(now);
        put(found.n, wait.length ? String(wait.length + (now.more || 0)) : ""); put(folders.n, now.folders.length ? String(now.folders.length) : ""); put(failed.n, bad.length ? String(bad.length) : "");
        put(found.none, wait.length + (now.more || 0) > MOST ? "And " + (wait.length + (now.more || 0) - Math.min(MOST, wait.length)) + " more after these" : wait.length ? "" : now.songs.length ? "All songs are sorted." : "Getting the list of songs…");
        put(folders.none, now.folders.length ? "" : "They show up here as songs come in."); put(failed.none, bad.length ? "" : "Nothing so far.");
        failed.box.classList.toggle("some", bad.length > 0); why.hidden = !bad.length;
        drawFound(wait.slice(0, MOST)); drawFolders([...now.folders].reverse()); drawFailed(bad.slice(0, MOST));
      },
      step(moves) { if (!latest) return; latest.songs.forEach(s => { if (moves[s.id] != null) s.p = moves[s.id]; }); lists.draw(latest); } };
  })();

  // ==== The three that move =======================================================================================
  // Every cover is an element of its own, put in its place on each frame. The wind and the light are painted on two sheets:
  // one behind everything, and one between the covers at the back and the ones at the front.
  const whirl = (() => {
    const box = el("div", "ls-whirl"), sky = el("div", "ls-sky"), land = el("div", "ls-land"), more = el("p", "ls-more"), moreCards = el("p", "ls-card ls-rest");
    const back = el("canvas"), front = el("canvas"), failed = failedCard();
    back.className = "ls-back"; front.className = "ls-front"; moreCards.hidden = true;
    sky.append(back, front, more); land.append(moreCards, failed.el); box.append(sky, land);
    const tiles = new Map(), cards = new Map(), going = [];
    let W = 0, H = 0, ALL = 0, dots = 0, raf = 0, last = 0, time = 0, spin = [0, 0], places = [0, 0], gulp = 0, wind = [], stars = [], clock = 0, waiting = 0;
    const A = back.getContext("2d"), B = front.getContext("2d");
    let ink = "241,241,239";

    // ---- a tornado ------------------------------------------------------------------------------------
    const tornado = {
      rings: () => small.matches ? [[.42, 3], [.03, 5]] : [[.42, 6], [.02, 9]], turns: [.7, .42],      // the ones that are next hang lowest
      axis(h) { return [W / 2 + Math.sin(time * .9 + h * 3.1) * W * .028 * (.3 + h), H * .2 + h * H * .72]; },
      wide(h) { return Math.min(W * .4, 350) * (.05 + .95 * Math.pow(Math.max(0, 1 - h), 1.55)); },
      at(h, angle, k = 1) { const [x, y] = this.axis(h), r = this.wide(h) * k; return [x + Math.cos(angle) * r, y + Math.sin(angle) * r * .22]; },
      busy(j, n) { const [x, y] = this.axis(.8), gap = small.matches ? 104 : 158, off = j - (n - 1) / 2; return [x + off * gap + Math.sin(time * 1.3 + j * 2) * 9, y - Math.abs(off) * 10 + Math.sin(time * 1.9 + j * 1.7) * 5]; },
      seed() { wind = Array.from({ length: small.matches ? 70 : 130 }, () => ({ h: Math.pow(Math.random(), .8), a: Math.random() * TAU, long: .5 + Math.random() * 1.5, k: .86 + Math.random() * .5, w: .7 + Math.random() * 1.7, v: .8 + Math.random() * .5 })); },
      paint(dt) {
        wind.forEach(p => {
          p.a += dt * (1 + 2.8 * p.h) * p.v; p.h -= dt * .018; if (p.h < 0) p.h = 1;
          // one line of wind, its part at the back on the one sheet and the part at the front on the other
          const n = 9;
          for (const [g, isFront] of [[A, false], [B, true]]) {
            let open = false;
            g.beginPath();
            for (let i = 0; i <= n; i++) {
              const a = p.a - p.long * (1 - i / n), on = Math.sin(a) >= 0 === isFront, [x, y] = this.at(p.h, a, p.k);
              if (on && open) g.lineTo(x, y); else if (on) { g.moveTo(x, y); open = true; } else open = false;
            }
            g.lineWidth = p.w * (isFront ? 1.15 : .9); g.strokeStyle = "rgba(" + ink + "," + (isFront ? .2 : .11) * (.45 + .55 * p.h) + ")"; g.stroke();
          }
        });
        const [tx, ty] = this.axis(1);                                         // dust where it touches down
        for (let i = 0; i < 16; i++) { const a = time * (1.6 + i % 5 * .2) + i * 2.4, r = 14 + (i * 37 % 60) + Math.sin(time * 2 + i) * 6; B.beginPath(); B.arc(tx + Math.cos(a) * r, ty + Math.sin(a) * r * .22, 1.2 + i % 3 * .7, 0, TAU); B.fillStyle = "rgba(" + ink + ",.22)"; B.fill(); }
      },
      /** Out of the bottom, and over to its folder. */
      filed(q, f, to) {
        const [x, y] = this.axis(1);
        if (q < .45) { const a = q / .45, e = a * a; return { x: mix(f.x, x, e) + Math.sin(a * 8) * (1 - a) * 42, y: mix(f.y, y, e), k: mix(f.k, .32, e), turn: Math.sin(a * 8) * 14 }; }
        const b = (q - .45) / .55; return { x: mix(x, to.x, out(b)), y: mix(y, to.y, soft(b)) - Math.sin(Math.PI * b) * 40, k: mix(.32, to.k, b) };
      }
    };

    // ---- a black hole ------------------------------------------------------------------------------------
    const TILT = -.24;
    const hole = {
      rings: () => small.matches ? [[.72, 3], [1, 5]] : [[.72, 6], [1, 8]], turns: [.34, .2],
      r: () => Math.min(H * .17, W * .12),
      mid: () => [W / 2, H * .44],
      wide: k => Math.min(W * .42, 400) * k,
      at(k, angle, flat = .34) { const [cx, cy] = this.mid(), r = this.wide(k), x = Math.cos(angle) * r, y = Math.sin(angle) * r * flat; return [cx + x * Math.cos(TILT) - y * Math.sin(TILT), cy + x * Math.sin(TILT) + y * Math.cos(TILT)]; },
      busy(j, n) { const [cx, cy] = this.mid(), gap = small.matches ? 104 : 158, off = j - (n - 1) / 2; return [cx + off * gap + Math.sin(time * .9 + j * 2) * 8, cy + H * .29 - off * 16 + Math.sin(time * 1.5 + j * 1.7) * 5]; },
      seed() {
        wind = Array.from({ length: small.matches ? 90 : 170 }, () => { const k = Math.pow(Math.random(), 1.35); return { k, a: Math.random() * TAU, long: .35 + Math.random() * 1.1, w: .7 + Math.random() * 2, v: .8 + Math.random() * .4 }; });
        stars = Array.from({ length: 90 }, () => ({ x: Math.random(), y: Math.random(), r: Math.random() * 1.1 + .3, a: Math.random() * TAU }));
      },
      paint(dt) {
        const [cx, cy] = this.mid(), r = this.r(), size = Math.max(W, H);
        const bg = A.createRadialGradient(cx, cy, r * .5, cx, cy, size * .62);
        bg.addColorStop(0, "#2B190F"); bg.addColorStop(.4, "#140D0D"); bg.addColorStop(1, "#070708"); A.fillStyle = bg; A.fillRect(0, 0, W, H);
        stars.forEach(s => { A.beginPath(); A.arc(s.x * W, s.y * H, s.r, 0, TAU); A.fillStyle = "rgba(255,244,228," + (.25 + .2 * Math.sin(time * .9 + s.a)) + ")"; A.fill(); });
        const glow = A.createRadialGradient(cx, cy, r * .9, cx, cy, r * (2.3 + gulp * .8));
        glow.addColorStop(0, "rgba(255,138,43," + (.55 + gulp * .4) + ")"); glow.addColorStop(1, "rgba(255,138,43,0)"); A.fillStyle = glow; A.fillRect(0, 0, W, H);
        // the hole itself lies between the two halves of the light around it
        B.beginPath(); B.arc(cx, cy, r, 0, TAU); B.fillStyle = "#050506"; B.fill();
        B.beginPath(); B.arc(cx, cy, r * (1.03 + gulp * .05), 0, TAU); B.lineWidth = r * (.085 + gulp * .09); const rim = B.createLinearGradient(cx - r, cy - r * .4, cx + r, cy + r * .4);
        rim.addColorStop(0, "#FFC070"); rim.addColorStop(.42, "#FFF8EA"); rim.addColorStop(1, "#FF9A45"); B.strokeStyle = rim; B.stroke();
        wind.forEach(p => {
          p.a += dt * p.v * (2.1 - 1.5 * p.k); p.k -= dt * .02; if (p.k < 0) p.k = 1;
          const far = mix(1.35, 3.5, p.k) * r, n = 10, heat = 1 - p.k, c = [255, Math.round(mix(110, 244, heat * heat)), Math.round(mix(28, 222, heat * heat * heat))];
          for (const [g, isFront] of [[A, false], [B, true]]) {
            let open = false;
            g.beginPath();
            for (let i = 0; i <= n; i++) {
              const a = p.a - p.long * (1 - i / n), on = Math.sin(a) >= 0 === isFront, x = Math.cos(a) * far, y = Math.sin(a) * far * .25;
              const X = cx + x * Math.cos(TILT) - y * Math.sin(TILT), Y = cy + x * Math.sin(TILT) + y * Math.cos(TILT);
              if (on && open) g.lineTo(X, Y); else if (on) { g.moveTo(X, Y); open = true; } else open = false;
            }
            const side = .72 - .28 * Math.cos(p.a);                         // what comes towards you is brighter
            g.lineWidth = p.w; g.strokeStyle = "rgba(" + c + "," + (.1 + .5 * heat) * side * (1 + gulp * .5) + ")"; g.stroke();
          }
        });
        going.forEach(t => {                                                  // what went in: a light that runs to its folder
          if (t.go.kind !== "filed" || t.go.q < .68 || !t.go.to) return;
          const b = soft(clamp((t.go.q - .68) / .32, 0, 1)), a = Math.max(0, b - .28), px = q => [mix(cx, t.go.to.x, q), mix(cy, t.go.to.y, q)], [x1, y1] = px(a), [x2, y2] = px(b);
          const g = B.createLinearGradient(x1, y1, x2, y2); g.addColorStop(0, "rgba(255,190,110,0)"); g.addColorStop(1, "rgba(255,240,214,.95)");
          B.beginPath(); B.moveTo(x1, y1); B.lineTo(x2, y2); B.lineCap = "round"; B.lineWidth = 3.5; B.strokeStyle = g; B.stroke(); B.lineCap = "butt";
        });
      },
      /** Round and in, stretched on the way. */
      filed(q, f) {
        const a = clamp(q / .7, 0, 1), [cx, cy] = this.mid();
        if (f.r == null) { const dx = f.x - cx, dy = f.y - cy; f.angle = Math.atan2((-dx * Math.sin(TILT) + dy * Math.cos(TILT)) / .5, dx * Math.cos(TILT) + dy * Math.sin(TILT)); f.r = Math.hypot((dx * Math.cos(TILT) + dy * Math.sin(TILT)), (-dx * Math.sin(TILT) + dy * Math.cos(TILT)) / .5); }
        const turn = f.angle + a * a * 6.6, r = f.r * Math.pow(1 - a, 1.15), x = Math.cos(turn) * r, y = Math.sin(turn) * r * .5;
        if (a > .96 && !f.in) { f.in = true; gulp = 1; }
        return { x: cx + x * Math.cos(TILT) - y * Math.sin(TILT), y: cy + x * Math.sin(TILT) + y * Math.cos(TILT), k: mix(f.k, .1, a), turn: turn * 57.3 + 90, long: 1 + 1.5 * a * a, o: a >= 1 ? 0 : 1 - Math.max(0, a - .8) * 3, behind: Math.sin(turn) < 0 && a > .3 };
      }
    };

    // ---- two portals ----------------------------------------------------------------------------------------
    // In on the left, out on the right. Each ring takes the colour of the cover that goes through it.
    const REST = [[124, 108, 255], [54, 214, 190]], hues = new Map(), pen = el("canvas").getContext("2d", { willReadFrequently: true });
    const vivid = c => { const hi = Math.max(...c), lo = Math.min(...c); return (hi - lo) * (.35 + hi / 255); };
    /** Light enough to glow, whatever the cover is like. */
    const glowing = c => { const hi = Math.max(...c, 1), k = 235 / hi, g = c.map(v => Math.min(255, v * k)); return g.map(v => Math.round(mix(255, v, .86))); };
    function hue(s) {
      const key = s.cover || s.id;
      if (hues.has(key)) return hues.get(key);
      hues.set(key, null);
      if (s.paint) { const all = (s.paint.match(/#[0-9A-F]{6}/gi) || []).map(h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16))).sort((a, b) => vivid(b) - vivid(a)); if (all.length) hues.set(key, glowing(all[0])); return hues.get(key); }
      const from = MD.joined.picture(s);
      if (from) { const img = new Image(); img.onload = () => { try {
        pen.canvas.width = pen.canvas.height = 10; pen.drawImage(img, 0, 0, 10, 10);
        const d = pen.getImageData(0, 0, 10, 10).data; let best = null;
        for (let i = 0; i < d.length; i += 4) { const c = [d[i], d[i + 1], d[i + 2]]; if (!best || vivid(c) > vivid(best)) best = c; }
        if (best && vivid(best) > 22) hues.set(key, glowing(best));
      } catch (e) { /* it keeps the colour it had */ } }; img.src = from; }
      return null;
    }
    const portal = {
      tone: REST.map(c => [...c]), want: REST.map(c => [...c]), flash: [0, 0], since: [-99, -99],
      rings: () => small.matches ? [[.8, 3], [1.12, 5]] : [[.8, 5], [1.12, 8]], turns: [.42, .26], far: 2.1, long: 1.5,
      high: () => Math.min(H * .29, W * .2),
      mid(i) { return [W * (small.matches ? [.27, .77] : [.29, .76])[i], H * (i ? .5 : .42)]; },
      at(k, angle) { const [cx, cy] = this.mid(0), r = this.high() * 1.5 * k; return [cx + Math.cos(angle) * Math.min(r * 1.25, W * .215 * k), cy + Math.sin(angle) * r * .62 + Math.sin(time * 1.1 + angle * 3) * 4]; },
      busy(j, n) { const gap = small.matches ? 104 : 158, off = j - (n - 1) / 2; return [W * (n > 3 ? .5 : small.matches ? .5 : .42) + off * gap + Math.sin(time * 1.1 + j * 2) * 7, H * .755 + Math.sin(time * 1.7 + j * 1.7) * 5]; },
      seed() {
        wind = Array.from({ length: small.matches ? 60 : 110 }, (_, i) => ({ i: i % 2, a: Math.random() * TAU, long: .3 + Math.random() * 1.2, w: .7 + Math.random() * 2, v: .7 + Math.random() * .9, k: Math.random() }));
        stars = Array.from({ length: 80 }, () => ({ x: Math.random(), y: Math.random(), r: Math.random() * 1.1 + .3, a: Math.random() * TAU }));
      },
      /** A song goes through ring `i`. */
      through(i, s) { this.want[i] = hue(s) || REST[i]; this.flash[i] = 1; this.since[i] = time; },
      paint(dt) {
        const ry = this.high(), c = i => this.tone[i].map(Math.round).join(",");
        const bg = A.createLinearGradient(0, 0, W, H); bg.addColorStop(0, "#0E0B1C"); bg.addColorStop(.55, "#08090F"); bg.addColorStop(1, "#07130F"); A.fillStyle = bg; A.fillRect(0, 0, W, H);
        stars.forEach(s => { A.beginPath(); A.arc(s.x * W, s.y * H, s.r, 0, TAU); A.fillStyle = "rgba(230,232,255," + (.2 + .16 * Math.sin(time * .9 + s.a)) + ")"; A.fill(); });
        [0, 1].forEach(i => {
          this.flash[i] = Math.max(0, this.flash[i] - dt * 1.5);
          if (time - this.since[i] > 2.4) this.want[i] = REST[i];                  // nothing came through for a while: its own colour again
          this.tone[i] = this.tone[i].map((v, n) => mix(v, this.want[i][n], 1 - Math.exp(-dt * 5)));
          const [cx, cy] = this.mid(i), f = this.flash[i], b = ry * (1 + f * .07 + Math.sin(time * 1.6 + i * 2) * .012), a = b * .56;
          const glow = A.createRadialGradient(cx, cy, b * .3, cx, cy, b * (1.75 + f * .5));
          glow.addColorStop(0, "rgba(" + c(i) + "," + (.34 + f * .4) + ")"); glow.addColorStop(1, "rgba(" + c(i) + ",0)"); A.fillStyle = glow; A.fillRect(0, 0, W, H);
          // what's behind it: a tunnel that turns
          A.save(); A.beginPath(); A.ellipse(cx, cy, a, b, 0, 0, TAU); A.clip();
          const deep = A.createRadialGradient(cx, cy, 0, cx, cy, b); deep.addColorStop(0, "rgba(" + (i ? "240,250,255" : "4,4,10") + "," + (i ? .2 + f * .6 : 1) + ")"); deep.addColorStop(.35, "#06060C"); deep.addColorStop(1, "rgba(" + c(i) + ",.42)");
          A.fillStyle = "#06060C"; A.fillRect(cx - a, cy - b, a * 2, b * 2); A.fillStyle = deep; A.fillRect(cx - a, cy - b, a * 2, b * 2);
          for (let n = 0; n < 7; n++) {                                       // rings that run in on the left, and out on the right
            const q = ((time * (.22 + f * .5) + n / 7) % 1 + 1) % 1, k = i ? q : 1 - q;
            A.beginPath(); A.ellipse(cx, cy, a * k, b * k, 0, 0, TAU); A.lineWidth = .6 + 2 * k; A.strokeStyle = "rgba(" + c(i) + "," + (.42 * k * (1 - Math.abs(k - .6))).toFixed(3) + ")"; A.stroke();
          }
          A.restore();
          // the ring itself
          for (const [w, o, col] of [[ry * .15, .16 + f * .2, c(i)], [ry * .07, .55 + f * .3, c(i)], [ry * .024, .95, this.tone[i].map(v => Math.round(mix(v, 255, .72))).join(",")]]) { A.beginPath(); A.ellipse(cx, cy, a, b, 0, 0, TAU); A.lineWidth = w; A.strokeStyle = "rgba(" + col + "," + o + ")"; A.stroke(); }
        });
        wind.forEach(p => {                                                     // light that runs round the rings and flies off
          const [cx, cy] = this.mid(p.i), f = this.flash[p.i]; p.a += dt * p.v * (p.i ? 1.5 : -1.5) * (1 + f); p.k += dt * .22 * p.v; if (p.k > 1) p.k = 0;
          const out_ = p.i ? 1 + p.k * .42 : 1.42 - p.k * .42, b = ry * out_, a = b * .56, fade = Math.sin(Math.PI * p.k);
          B.beginPath(); B.ellipse(cx, cy, a, b, 0, p.a, p.a + p.long * (1.5 - out_ * .6)); B.lineWidth = p.w; B.strokeStyle = "rgba(" + c(p.i) + "," + (.55 * fade * (1 + f * .6)).toFixed(3) + ")"; B.stroke();
        });
        going.forEach(t => {                                                    // the way between the two, while a song is on it
          if (t.go.kind !== "filed" || t.go.q < .34 || t.go.q > .66) return;
          const b = (t.go.q - .34) / .32, [x1, y1] = this.mid(0), [x2, y2] = this.mid(1), at = q => [mix(x1, x2, q), mix(y1, y2, q) - Math.sin(Math.PI * q) * H * .26];
          for (let n = 0; n < 14; n++) { const q = soft(clamp(b, 0, 1)) - n * .022; if (q <= 0 || q >= 1) continue; const [x, y] = at(q); B.beginPath(); B.arc(x, y, Math.max(.6, 4.6 - n * .3), 0, TAU); B.fillStyle = "rgba(" + this.tone[0].map((v, m) => Math.round(mix(v, this.tone[1][m], q))).join(",") + "," + (.95 - n * .065) + ")"; B.fill(); }
        });
      },
      /** Drawn long and thin into the one, and out of the other the same way. */
      filed(q, f, to, s) {
        const [x1, y1] = this.mid(0), [x2, y2] = this.mid(1);
        if (q < .36) {
          const a = q / .36, e = a * a, near = clamp((a - .55) / .45, 0, 1);
          if (a > .8 && !f.in) { f.in = true; this.through(0, s); }
          return { x: mix(f.x, x1, e), y: mix(f.y, y1, e) - Math.sin(Math.PI * a) * 26, k: mix(f.k, .34, e), turn: Math.sin(a * 5) * 9 * (1 - a), wide: 1 - near * .82, tall: 1 + near * .9, o: a > .97 ? 0 : 1 };
        }
        if (q < .64) return { x: x1, y: y1, k: .1, o: 0 };
        const b = (q - .64) / .36, near = clamp(1 - b / .4, 0, 1), e = out(b);
        if (!f.out) { f.out = true; this.through(1, s); }
        return { x: mix(x2, to.x, soft(b)), y: mix(y2, to.y, b * b) - Math.sin(Math.PI * b) * 22, k: mix(.5, to.k, e), turn: (1 - b) * -8, wide: 1 - near * .75, tall: 1 + near * .8, o: Math.min(1, b * 9) };
      },
      /** What failed goes in, and is thrown straight back out. */
      look(q, f, to, s) {
        const [x, y] = this.mid(0);
        if (q < .34) { const a = q / .34, e = a * a; return { x: mix(f.x, x, e), y: mix(f.y, y, e), k: mix(f.k, .5, e), turn: 0, wide: 1 - clamp((a - .7) / .3, 0, 1) * .5 }; }
        if (!f.in) { f.in = true; this.want[0] = [255, 96, 84]; this.flash[0] = 1; this.since[0] = time; }
        const b = (q - .34) / .66; return { x: mix(x, to.x, soft(b)), y: mix(y, to.y, b * b) - Math.sin(Math.PI * b) * 130, k: mix(.5, to.k, b), turn: b * 540 };
      }
    };

    // ---- a crate of records ----------------------------------------------------------------------------------
    // The ones on their way stand behind each other on the left, and tip forward one by one, as when you dig through them.
    const crate = {
      rings: () => [[0, small.matches ? 8 : 13]], turns: [0], long: 1.35, name: null, near: 99, beat: 0,
      size: () => Math.min(H * .4, W * (small.matches ? .3 : .19)),
      foot: () => [W * (small.matches ? .25 : .23), H * .84],
      at() { const [x, y] = this.foot(); return [x, y - this.size() * 1.4]; },
      hold: n => (small.matches ? [.62, .62, .5, .44] : [1.12, .98, .74, .6, .5])[n - 1] || .44,
      gap(n) { return SIZE() * this.hold(n) * (small.matches ? 1.3 : 1.62); },
      busy(j, n) { return [W * (small.matches ? .7 : .69) + (j - (n - 1) / 2) * this.gap(n) - SIZE() * this.hold(n) * .2, H * .43 + Math.sin(time * 1.3 + j * 1.9) * 4]; },
      seed() { stars = Array.from({ length: 34 }, () => ({ x: Math.random(), y: Math.random(), r: Math.random() * 1.2 + .4, a: Math.random() * TAU })); },
      /** Where one of them stands: how far back it is, and how far it has tipped over. */
      stand(t) {
        const n = t.of, now = Math.floor(this.beat) + soft(clamp((this.beat % 1 - .5) / .5, 0, 1)); let d = ((t.slot - now) % n + n) % n; if (d > n - 1) d -= n;
        const [x, y] = this.foot(), over = Math.max(0, -d), deep = Math.max(0, d), k = this.size() / SIZE() * (1 - deep * .026);
        if (d > -.5 && d < this.near) { this.near = d; this.name = t.s; }
        return { x: x + Math.sin(t.slot * 7.3) * 2.5, foot: y - deep * H * .021, k, tip: over * 96, o: d > n - 2 ? n - 1 - d : over > .9 ? (1 - over) * 10 : 1, z: 46 - Math.round(deep * 2) };
      },
      wood(g, x, y, w, h, tone, at) {
        const c = g.createLinearGradient(x, y, x, y + h); c.addColorStop(0, tone[0]); c.addColorStop(1, tone[1]); g.fillStyle = c; g.beginPath(); g.roundRect(x, y, w, h, 3); g.fill();
        g.save(); g.clip(); g.strokeStyle = "rgba(48,24,8,.2)"; g.lineWidth = 1;
        for (let i = 1; i < 5; i++) { const yy = y + h * i / 5 + Math.sin(at * 3 + i * 2) * 2; g.beginPath(); g.moveTo(x, yy); g.bezierCurveTo(x + w * .3, yy + Math.sin(at + i) * 4, x + w * .6, yy - Math.cos(at * 2 + i) * 4, x + w, yy + Math.sin(i) * 2); g.stroke(); }
        g.restore(); g.fillStyle = "rgba(255,226,180,.22)"; g.fillRect(x + 2, y, w - 4, 1);
      },
      paint(dt) {
        this.beat += dt * .95; const [cx, foot] = this.foot(), S = this.size(), w = S * 1.26, top = foot - S * .2, bottom = Math.min(H - 8, foot + S * .24), L = cx - w / 2;
        const bg = A.createRadialGradient(W * .5, H * .1, 10, W * .5, H * .3, Math.max(W, H) * .75); bg.addColorStop(0, "#4A3222"); bg.addColorStop(.45, "#291B14"); bg.addColorStop(1, "#130D0B"); A.fillStyle = bg; A.fillRect(0, 0, W, H);
        stars.forEach(s => { A.beginPath(); A.arc(((s.x + time * .004) % 1) * W, (s.y + Math.sin(time * .25 + s.a) * .02) * H, s.r, 0, TAU); A.fillStyle = "rgba(255,222,176," + (.12 + .1 * Math.sin(time * .7 + s.a)) + ")"; A.fill(); });      // dust in the light
        const floor = A.createLinearGradient(0, bottom - 10, 0, H); floor.addColorStop(0, "rgba(0,0,0,.5)"); floor.addColorStop(1, "rgba(0,0,0,.1)"); A.fillStyle = floor; A.fillRect(0, bottom - 6, W, H);
        // behind the records: the inside of the crate, going back
        const far = 13 * H * .021 * .92, k = .7; A.fillStyle = "#1A100A"; A.beginPath(); A.moveTo(L, bottom); A.lineTo(L, top); A.lineTo(cx - w / 2 * k, top - far); A.lineTo(cx + w / 2 * k, top - far); A.lineTo(L + w, top); A.lineTo(L + w, bottom); A.fill();
        [[L, cx - w / 2 * k], [L + w, cx + w / 2 * k]].forEach(([a, b]) => { A.strokeStyle = "#8A5A33"; A.lineWidth = 6; A.lineCap = "round"; A.beginPath(); A.moveTo(a, top + 3); A.lineTo(b, top - far); A.stroke(); A.lineCap = "butt"; });
        this.wood(A, cx - w / 2 * k, top - far - 4, w * k, 9, ["#7A4E2B", "#5C391E"], 5);
        // in front of them: two boards, and a card with the name of the one you see
        const h = (bottom - top - 5) / 2; this.wood(B, L - 3, top, w + 6, h, ["#B98148", "#96632F"], 1); this.wood(B, L - 3, top + h + 5, w + 6, h, ["#A87340", "#845528"], 2);
        B.fillStyle = "rgba(30,14,4,.55)"; [[L + 7, top + h / 2], [L + w - 7, top + h / 2], [L + 7, bottom - h / 2], [L + w - 7, bottom - h / 2]].forEach(([x, y]) => { B.beginPath(); B.arc(x, y, 2, 0, TAU); B.fill(); });
        const waits = [...tiles.values()].some(t => t.s.state === "found"); if (!waits) this.name = null; this.near = 99;
        const pw = w * .8, ph = Math.min(44, bottom - top - 12), px = cx - pw / 2, py = (top + bottom) / 2 - ph / 2;
        B.fillStyle = "#F3E7CF"; B.beginPath(); B.roundRect(px, py, pw, ph, 3); B.fill();
        const fit = (text, font, max) => { B.font = font; if (B.measureText(text).width <= max) return text; let n = text.length; while (n > 1 && B.measureText(text.slice(0, n) + "…").width > max) n--; return text.slice(0, n).trimEnd() + "…"; };
        const s = this.name, face = getComputedStyle(live).fontFamily; B.textAlign = "center"; B.textBaseline = "middle"; B.fillStyle = "#2A1A0E"; B.fillText(fit(s ? s.title : "All of them are out", "650 14px " + face, pw - 16), cx, py + ph * (s && s.artist ? .34 : .5));
        if (s && s.artist) { B.fillStyle = "#6B543F"; B.fillText(fit(s.artist, "500 12.5px " + face, pw - 16), cx, py + ph * .7); } B.textAlign = "start"; B.textBaseline = "alphabetic";
        // the ones coming in: their record slides out as the song gets here
        tiles.forEach(t => { if (t.s.state === "busy" && !t.go) this.disc(t.x + SIZE() * t.k * (.16 + .4 * (t.s.p || 0)), t.y, SIZE() * t.k * .47, t.o, hue(t.s)); });
      },
      disc(x, y, r, o, tone) {
        B.save(); B.globalAlpha = o; B.beginPath(); B.arc(x, y, r, 0, TAU); B.fillStyle = "#0C0B0C"; B.fill(); B.lineWidth = .7;
        for (let i = 0; i < 7; i++) { B.beginPath(); B.arc(x, y, r * (.46 + i * .075), 0, TAU); B.strokeStyle = "rgba(255,255,255," + (i % 3 ? .05 : .1) + ")"; B.stroke(); }
        const a = time * 2.4; for (const q of [a, a + Math.PI]) { B.beginPath(); B.moveTo(x, y); B.arc(x, y, r * .98, q, q + .38); B.fillStyle = "rgba(255,255,255,.07)"; B.fill(); }
        B.beginPath(); B.arc(x, y, r * .33, 0, TAU); B.fillStyle = "rgb(" + (tone || [240, 160, 80]).join(",") + ")"; B.fill(); B.beginPath(); B.arc(x, y, r * .045, 0, TAU); B.fillStyle = "#0C0B0C"; B.fill(); B.restore();
      },
      /** Up, over its own crate, and down into it. */
      filed(q, f, to) {
        const high = Math.min(f.y, to.y - SIZE() * .75) - 6;
        if (q < .62) { const a = q / .62, e = soft(a); return { x: mix(f.x, to.x, e), y: mix(f.y, high, e) - Math.sin(Math.PI * a) * 30, k: mix(f.k, Math.max(.5, to.k), e), turn: Math.sin(Math.PI * a) * -9 }; }
        const b = (q - .62) / .38, e = b * b; return { x: to.x, y: mix(high, to.y, e), k: mix(Math.max(.5, to.k), to.k, e), turn: 0 };
      }
    };
    const scene = () => ({ hole, portal, crate })[using()] || tornado;

    // ---- the covers ----------------------------------------------------------------------------------------
    function tile(s) {
      const t = { s, el: el("div", "ls-tile"), art: art("large"), title: el("b"), by: el("small"), bar: el("u"), x: W / 2, y: -40, k: .3, o: 0, w: 0, z: 0, angle: 0, ring: -1, slot: 0, h: 0 }, words = el("span", "ls-words");
      words.append(t.title, t.by); t.words = words; t.art.box.append(t.bar); t.el.append(t.art.box, words);
      MD.right(t.el, () => itemsOf(t.s));
      box.append(t.el);
      return t;
    }
    function dress(t) {
      const s = t.s;
      t.art.set(s); put(t.title, s.title); put(t.by, s.artist || ""); t.el.title = s.title + (s.artist ? ", " + s.artist : "");
      t.el.classList.toggle("busy", s.state === "busy"); t.bar.style.transform = "scaleX(" + (s.state === "busy" ? s.p || 0 : 0) + ")";
    }
    /** The middle of something on the page, in this box. */
    function spot(node, k) {
      if (!node || !node.isConnected || !node.getClientRects().length) return null;
      const r = node.getBoundingClientRect(), b = box.getBoundingClientRect();
      return { x: r.left + r.width / 2 - b.left, y: r.top + r.height / 2 - b.top, k: k || r.width / SIZE() };
    }
    const SIZE = () => (small.matches ? 48 : 64) * (using() === "crate" ? 2 : 1);

    function place(t, dt) {
      const sc = scene(), ease = 1 - Math.exp(-dt * 4.2);
      if (t.go) {
        const g = t.go, q = g.q = clamp((time - g.at) / g.long, 0, 1);
        g.to = g.where() || g.to || { x: W / 2, y: H, k: .4 };
        const e = soft(q), p = g.kind === "filed" ? sc.filed(q, g.from, g.to, t.s) : g.kind === "look" && sc.look ? sc.look(q, g.from, g.to, t.s)
          : { x: mix(g.from.x, g.to.x, e), y: mix(g.from.y, g.to.y, e) - Math.sin(Math.PI * q) * (g.kind === "look" ? 110 : 60), k: mix(g.from.k, g.to.k, e), turn: g.kind === "look" ? e * 360 : 0 };
        t.x = p.x; t.y = p.y; t.k = p.k;
        const long = p.long || 1;
        t.el.style.transform = "translate(" + t.x.toFixed(1) + "px," + t.y.toFixed(1) + "px) translate(-50%,-50%) rotate(" + (p.turn || 0).toFixed(1) + "deg) scale(" + (t.k * long * (p.wide || 1)).toFixed(3) + "," + (t.k / Math.sqrt(long) * (p.tall || 1)).toFixed(3) + ")";
        t.el.style.opacity = p.o == null ? 1 : p.o; t.el.style.zIndex = p.behind ? 30 : 140; t.words.style.opacity = 0;
        if (q >= 1) { t.el.remove(); going.splice(going.indexOf(t), 1); g.done(); }
        return;
      }
      if (sc.stand && t.s.state !== "busy") {
        const p = sc.stand(t), S = SIZE(); if (t.fresh) { t.fresh = false; t.k = p.k; t.o = 0; t.lift = 0; }
        t.lift = mix(t.lift == null ? 0 : t.lift, 1, ease); t.o = p.o * t.lift; t.k = p.k; t.x = p.x; t.y = p.foot - S * p.k / 2; t.w = 0; t.z = p.z;
        t.el.style.transform = "translate(-50%,-50%) translate(" + t.x.toFixed(1) + "px," + p.foot.toFixed(1) + "px) perspective(900px) rotateX(" + (-p.tip).toFixed(1) + "deg) scale(" + p.k.toFixed(3) + ") translateY(-50%)";
        t.el.style.opacity = t.o.toFixed(3); t.el.style.zIndex = p.z; t.words.style.opacity = 0; return;
      }
      let x, y, k, o, z, words;
      if (t.s.state === "busy") {
        [x, y] = sc.busy(t.slot, t.of); k = sc.hold ? sc.hold(t.of) : 1.14; o = 1; z = 110 + t.slot; words = 1;
      } else {
        const want = spin[t.ring] + t.slot / t.of * TAU;
        let by = (want - t.angle) % TAU; if (by > Math.PI) by -= TAU; if (by < -Math.PI) by += TAU;
        t.angle += by * ease;
        const near = (Math.sin(t.angle) + 1) / 2;
        [x, y] = sc.at(t.h, t.angle); k = mix(.52, 1, near) * (t.ring ? 1 : .92); o = mix(.42, 1, near); z = near > .5 ? 60 + Math.round(near * 40) : 5 + Math.round(near * 40); words = clamp((near - .6) / .25, 0, 1);
        if (words) for (const n of tiles.values()) if (n !== t && n.z > z && Math.abs(n.x - x) < SIZE() * 1.9 && n.y - y > -SIZE() * .6 && n.y - y < SIZE() * 1.9) { words = 0; break; }      // its words would be under another cover
      }
      const go = t.fresh ? 1 : ease * 1.4;
      if (t.fresh) { t.fresh = false; t.k = .2; t.o = 0; }
      t.x = mix(t.x, x, Math.min(1, go)); t.y = mix(t.y, y, Math.min(1, go)); t.k = mix(t.k, k, ease); t.o = mix(t.o, o, ease); t.w = mix(t.w, words, Math.min(1, ease * 1.6)); t.z = z;
      t.el.style.transform = "translate(" + t.x.toFixed(1) + "px," + t.y.toFixed(1) + "px) translate(-50%,-50%) scale(" + t.k.toFixed(3) + ")";
      t.el.style.opacity = t.o.toFixed(3); t.el.style.zIndex = z; t.words.style.opacity = (t.w * t.o).toFixed(2);
    }
    function send(t, kind, where, long, done) {
      t.go = { kind, where, long, done, at: time, q: 0, from: { x: t.x, y: t.y, k: t.k } };
      t.el.classList.remove("busy"); going.push(t);
    }

    // ---- each frame -----------------------------------------------------------------------------------------
    function measure() {
      const w = sky.clientWidth, h = sky.clientHeight, all = box.clientHeight, d = Math.min(2, devicePixelRatio || 1);
      if (!w || !h) return false;
      if (w === W && h === H && all === ALL && d === dots) return true;
      W = w; H = h; ALL = all; dots = d;
      [[back, A, h], [front, B, all]].forEach(([c, g, high]) => { c.width = Math.round(w * d); c.height = Math.round(high * d); c.style.height = high + "px"; g.setTransform(d, 0, 0, d, 0, 0); });      // the light goes on down to the folders
      return true;
    }
    function frame(now) {
      raf = 0;
      if (!visible() || box.hidden || !measure()) { settle(); return; }
      const dt = clamp((now - last) / 1000, 0, .05); last = now; time += dt;
      gulp = Math.max(0, gulp - dt * 2);
      scene().turns.forEach((v, i) => { spin[i] += dt * v; });
      A.clearRect(0, 0, W, H); B.clearRect(0, 0, W, ALL);
      scene().paint(dt);
      tiles.forEach(t => place(t, dt)); [...going].forEach(t => place(t, dt));
      raf = requestAnimationFrame(frame);
    }
    function wake() { if (!raf && !box.hidden && visible()) { last = performance.now(); raf = requestAnimationFrame(frame); } }
    /** Nobody is looking: what's in the air has landed. */
    function settle() { going.splice(0).forEach(t => { t.el.remove(); t.go.done(true); }); }

    let seeded = "";
    function theme() {
      const c = getComputedStyle(live).color.match(/\d+/g); if (c) ink = c.slice(0, 3).join(",");
      if (seeded !== using()) { seeded = using(); scene().seed(); }
    }
    const count = (id, by) => shown.flying.set(id, Math.max(0, (shown.flying.get(id) || 0) + by));
    function counts() {
      if (!latest) return;
      latest.folders.forEach(f => { const c = cards.get(f.id); if (c) put(c.num, String(Math.max(0, f.count - (shown.flying.get(f.id) || 0)))); });
      failed.set(Math.max(0, failedOf(latest).length - (shown.flying.get("failed") || 0)));
    }
    return { box, wake,
      clear() { cancelAnimationFrame(raf); raf = 0; places = [0, 0]; tiles.forEach(t => t.el.remove()); tiles.clear(); going.splice(0).forEach(t => t.el.remove()); cards.forEach(c => c.el.remove()); cards.clear(); moreCards.hidden = true; failed.set(0); put(more, ""); },
      draw(now, landed, moving) {
        theme(); if (!measure()) moving = false;
        // the folders: as many as fit, the ones that were used last
        const room = Math.max(1, Math.floor((land.clientWidth || 700) / (small.matches ? 160 : 196)) - (small.matches ? 0 : 1));
        now.folders.forEach(f => {
          let c = cards.get(f.id);
          if (!c) { c = folderCard(f); c.used = 0; cards.set(f.id, c); land.insertBefore(c.el, moreCards); if (!moving) c.art.set(shown.pics.get(f.id)); if (moving) c.el.animate([{ opacity: 0, transform: "scale(.7)" }, { opacity: 1, transform: "none" }], { duration: 300, easing: "cubic-bezier(.2,.9,.2,1)" }); }
          if (c.was !== f.count) { c.was = f.count; c.used = ++clock; }
        });
        const order = [...cards.entries()].sort((a, b) => b[1].used - a[1].used);
        order.forEach(([, c], i) => { c.el.hidden = i >= room; });
        moreCards.hidden = now.folders.length <= room; put(moreCards, "+ " + plural(now.folders.length - room, "more folder", "more folders"));
        // the songs that are there now
        landed.forEach(s => {
          const t = tiles.get(s.id), c = cards.get(s.folder);
          tiles.delete(s.id);
          const wear = () => { if (c) c.art.set(shown.pics.get(s.folder) || s); };
          if (!t || !moving) { if (t) t.el.remove(); wear(); return; }
          t.s = s;
          if (s.state === "filed") {
            count(s.folder, 1);
            send(t, "filed", () => spot(c && !c.el.hidden ? c.art.box : moreCards), scene().long || (using() === "hole" ? 1.25 : 1.05), quiet => { count(s.folder, -1); wear(); counts(); if (!quiet && c) { bump(c); if (using() === "hole") c.el.animate([{ boxShadow: "0 0 0 1px rgba(255,176,90,.9), 0 0 26px rgba(255,150,60,.75)" }, { boxShadow: "0 0 0 1px rgba(255,176,90,0), 0 0 26px rgba(255,150,60,0)" }], { duration: 900 }); } });
          } else if (s.state === "look") {
            count("failed", 1);
            send(t, "look", () => spot(failed.art.box, .5), scene().look ? 1.35 : .95, quiet => { count("failed", -1); counts(); if (!quiet) { bump(failed); failed.art.box.animate([0, -14, 12, -8, 5, 0].map(d => ({ transform: "rotate(" + d + "deg)" })), { duration: 420 }); } });
          } else send(t, s.state, () => spot(tray[s.state] && tray[s.state].el, .3), .8, () => {});
        });
        // the ones still to come
        const busy = now.songs.filter(s => s.state === "busy").slice(0, small.matches ? 3 : 5), rings = scene().rings(), cap = rings.reduce((n, r) => n + r[1], 0);
        const rest = now.songs.filter(s => s.state === "found"), wait = rest.slice(0, cap), show = new Set([...busy, ...wait].map(s => s.id));
        tiles.forEach((t, id) => { if (!show.has(id)) { t.el.remove(); tiles.delete(id); } });
        const fill = s => { let t = tiles.get(s.id); if (!t) { t = tile(s); t.angle = Math.random() * TAU; t.fresh = true; if (W) [t.x, t.y] = scene().at(scene().far || (using() === "hole" ? 1.7 : -.12), t.angle); tiles.set(s.id, t); } t.s = s; dress(t); return t; };
        busy.forEach((s, j) => { const t = fill(s); t.ring = -1; t.slot = j; t.of = busy.length; });
        // the ones on their way each keep their place; one that moves up takes a place that has come free
        let at = 0;
        rings.forEach(([h, n], ring) => {
          const here = wait.slice(at, at + n).map(fill), taken = new Set();
          at += n;
          places[ring] = clamp(Math.max(places[ring], here.length), 3, n);
          here.forEach(t => { if (t.ring === ring && t.slot < places[ring] && !taken.has(t.slot)) taken.add(t.slot); else t.ring = -1; });
          here.forEach(t => { if (t.ring < 0) { t.ring = ring; t.slot = 0; while (taken.has(t.slot)) t.slot++; taken.add(t.slot); } t.h = h; t.of = places[ring]; });
        });
        waiting = rest.length - wait.length + (now.more || 0);
        put(more, waiting > 0 ? "+ " + waiting + " more on their way" : "");
        counts(); wake();
      },
      step(moves) { tiles.forEach((t, id) => { if (moves[id] != null) { t.s.p = moves[id]; dress(t); } }); } };
  })();

  // ==== The page =====================================================================================================
  const stage = el("div", "ls");
  stage.append(whirl.box, lists.box, trayBox);
  live.append(stage);
  const picker = el("div", "tabs ls-modes");
  picker.setAttribute("role", "group"); picker.setAttribute("aria-label", "How Live sort looks");
  MODES.forEach(([id, words]) => {
    const b = el("button", "", words); b.type = "button"; b.dataset.mode = id; b.setAttribute("aria-pressed", id === mode);
    b.addEventListener("click", () => {
      mode = id; keep("live-mode", id);
      picker.querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", x.dataset.mode === id));
      if (calm.matches && id !== "simple") toast("Your PC asks for less movement, so this stays with the plain lists.");
      if (latest) { const now = latest, was = shown.run; whirl.clear(); lists.clear(); shown.flying.clear(); shown.run = was; draw(now, false); }
    });
    picker.append(b);
  });
  $("demoBtn").before(picker);
  document.addEventListener("md-page", () => whirl.wake());
  document.addEventListener("visibilitychange", () => whirl.wake());
  calm.addEventListener("change", () => { if (latest) draw(latest, false); });
  new ResizeObserver(() => { if (latest && !whirl.box.hidden) whirl.draw(latest, [], false); }).observe(stage);

  // ==== From the app ====================================================================================================
  const on = () => $("liveSort").checked;
  function take(now) {
    const first = !gotOne;
    gotOne = true; fromApp = now;
    if (!on() || first && now.done) return;
    if (demo) stopDemo();
    draw(now, !first);
    drawDemo();
  }
  function step(moves) { if (demo || !on() || !latest) return; (using() === "simple" ? lists : whirl).step(moves); }
  function switched() {
    if (!on()) { stopDemo(); hide(); }
    else if (fromApp && !fromApp.done) draw(fromApp, false);
    picker.hidden = !on();
    drawDemo();
  }
  $("liveSort").addEventListener("change", () => {
    switched();
    if (served) post("/api/live-sort", { on: on() }).then(r => { if (!r.ok) toast(r.message); }).catch(lost);
  });

  // ==== The demo: made-up songs ============================================================================================
  const PAINT = {
    "Paper Skies": "radial-gradient(circle at 70% 32%, #FFE9C7 0 15%, transparent 16%), linear-gradient(165deg, #274690 0 48%, #F4A259 49% 74%, #C8553D 75%)",
    "Low Tide EP": "repeating-radial-gradient(circle at 50% 108%, #0B3C49 0 9%, #1B7F8C 10% 18%), #0B3C49",
    "Slow Morning": "radial-gradient(circle at 50% 78%, #FFF1C9 0 24%, transparent 25%), linear-gradient(#F7B2A6, #FBD8A6)",
    "Night Signal": "radial-gradient(circle at 28% 30%, #F1F1EF 0 5%, transparent 6%), conic-gradient(from 200deg at 28% 30%, #2B1B4D, #7A3FF2 34%, #2B1B4D 60%)",
    "Window Seat": "linear-gradient(90deg, transparent 46%, #1D2B24 46% 54%, transparent 54%), linear-gradient(transparent 46%, #1D2B24 46% 54%, transparent 54%), linear-gradient(#8FD3B6, #E9F5C4)" };
  const DEMO = [["First Light", 0], ["Harbour Glass", 1], ["Paper Skies", 0], ["Slow Morning", 2], ["Kite Weather", 0], ["Undertow", 1], ["Static Garden", 3, "look"], ["Northbound", 0], ["Night Signal", 3], ["Salt Air", 1],
    ["Old Favourite", 2, "owned"], ["Window Seat", 4], ["Low Tide", 1], ["Last Bus Home", 0], ["Radio Moon", 3], ["Second Cup", 2], ["Rope and Anchor", 1], ["Ghost Frequency", 3, "look"], ["Rain on Glass", 4], ["Cloud Atlas Blues", 0]];
  const OF = [["Paper Skies", "Nova Hale", "Nova Hale, Albums", true], ["Low Tide EP", "Mira Sol", "Mira Sol, EPs", false], ["Slow Morning", "The Lantern Club", "The Lantern Club, Singles", true], ["Night Signal", "Juno Static", "Juno Static, Albums", true], ["Window Seat", "Nova Hale", "Nova Hale, Singles", false]];
  function startDemo() {
    const now = { run: "demo", done: false, line: "", folders: [], songs: DEMO.map(([title, r], i) => ({ id: "demo" + i, title, artist: OF[r][1], state: "found", p: 0, folder: "", why: "", album: OF[r][0], by: OF[r][1], type: OF[r][2].split(", ")[1], paint: PAINT[OF[r][0]] })) };
    const timers = [], at = (ms, f) => timers.push(setTimeout(f, ms)), again = () => draw(now, true), EACH = 820, LONG = 2300;
    hide();
    demo = { timers };
    again();
    DEMO.forEach(([, r, where], i) => {
      const s = now.songs[i], start = 1500 + i * EACH;
      at(start, () => { s.state = "busy"; s.p = .06; again(); });
      for (let k = 1; k < 6; k++) at(start + LONG * k / 6, () => { s.p = k / 6; (using() === "simple" ? lists : whirl).step({ [s.id]: s.p }); });
      at(start + LONG, () => {
        if (where === "look") { s.state = "look"; s.why = i < 10 ? "It couldn't be found on YouTube." : "The site didn't answer."; }
        else if (where === "owned") s.state = "owned";
        else {
          let f = now.folders.find(x => x.id === OF[r][0]);
          if (!f) now.folders.push(f = { id: OF[r][0], name: OF[r][0], under: OF[r][2], new: OF[r][3], count: 0 });
          f.count++; s.state = "filed"; s.folder = f.id;
        }
        again();
      });
    });
    at(1500 + (DEMO.length - 1) * EACH + LONG + 1500, () => {
      const n = k => now.songs.filter(s => s.state === k).length;
      now.done = true;
      now.line = n("filed") + " songs filed into " + now.folders.length + " folders. " + n("look") + " failed. " + n("owned") + " already in your library. (Demo: nothing was downloaded.)";
      again();
      demo = null; drawDemo();
    });
    drawDemo();
    live.scrollIntoView({ block: "nearest", behavior: calm.matches ? "auto" : "smooth" });
  }
  function stopDemo() { if (demo) demo.timers.forEach(clearTimeout); demo = null; drawDemo(); }
  function drawDemo() {
    const b = $("demoBtn");
    b.hidden = !on(); b.disabled = !!demo || run();
    put(b.lastElementChild, demo ? "Playing…" : "Watch a demo");
    b.title = run() ? "You can watch it when nothing is downloading." : "Made-up songs, so nothing is downloaded.";
  }
  $("demoBtn").addEventListener("click", startDemo);

  MD.live = { take, step, switched, drawDemo, lost: () => { gotOne = false; }, hide: () => { stopDemo(); hide(); }, over: () => !demo && shown.run !== null && (shown.run === "demo" || !!(fromApp && fromApp.done)) };
  picker.hidden = !on();
  if (MD.lastLive && MD.lastLive()) take(MD.lastLive());
  drawDemo();
})();
