// The covers of a download, joined into one picture (the Download page, get.js). Each release is a block of it, and each of
// its songs a piece of that block. A piece is grey until its song is here and fills up from the bottom while it comes in,
// so the picture is also how far along it is.
(function () {
  "use strict";
  const MD = window.MD;
  if (!MD || !MD.kit) return;
  const { el, icon } = MD, calm = matchMedia("(prefers-reduced-motion: reduce)"), small_ = matchMedia("(max-width: 620px)");
  const FINE = 36;                               // more songs than this on one release: it fills as a whole
  const short = id => String(id).split("/").pop();
  /** Where a song's cover is: at the address the app knows, or the app looks it up by the song. "" when it isn't on Spotify. */
  const picture = s => s.cover ? "/api/pic?t=" + encodeURIComponent(MD.ART) + "&u=" + encodeURIComponent(s.cover)
    : /^[A-Za-z0-9]{22}$/.test(short(s.id)) ? "/api/pic?t=" + encodeURIComponent(MD.ART) + "&song=" + short(s.id) : "";

  /** The songs by the release they're on, in the order they were asked for. */
  function blocks(songs) {
    const by = new Map();
    songs.forEach(s => {
      const key = s.cover || (s.album ? s.album + "|" + (s.by || (s.artists || [])[0] || "") : s.id);
      if (!by.has(key)) by.set(key, { name: s.album || s.title, pic: picture(s), songs: [] });
      by.get(key).songs.push(s);
    });
    return [...by.values()];
  }

  /** How blocks with so many songs fit in a picture this wide and high: squares in two rows, or in four when there are many.
      A big block takes four squares. More are made big until the picture is a full rectangle; `spare` squares stay plain when
      that can't be done. `shown` is less than all of them when there's no room: one square then says how many more.
      `at` says where each one goes: [row, column] of its first square. */
  function plan(sizes, wide, high) {
    const n = sizes.length;
    if (n === 1) return { rows: 2, cols: 2, big: new Set([0]), shown: 1, at: [[0, 0]], spare: [] };
    let rows = 2, most = Math.floor(wide / (high / 2) + .01);
    if (n > most * 2) { rows = 4; most = Math.floor(wide / (high / 4) + .01); }
    const all = Math.max(rows, most * rows), shown = n > all ? all - 1 : n, tiles = Math.min(n, all), big = new Set();
    const order = sizes.slice(0, shown).map((k, i) => i).sort((a, b) => sizes[b] - sizes[a] || a - b), used = () => tiles + 3 * big.size;
    const grow = i => { if (!big.has(i) && used() + 3 <= all) big.add(i); };
    order.forEach(i => { if (sizes[i] > 2 || n === 2) grow(i); });
    order.forEach(i => { if (used() % rows) grow(i); });
    if (used() % rows) [...big].reverse().forEach(i => { if (used() % rows) big.delete(i); });      // no room to grow: smaller instead
    if (rows === 4 && big.size === tiles && tiles % 2) big.delete([...big].pop());                    // an odd one out can't stand alone
    if (rows === 4 && !(used() % 4)) while (used() + 12 <= all * .7 && big.size + 4 <= shown / 3) order.filter(i => !big.has(i)).slice(0, 4).forEach(i => big.add(i));      // not a narrow strip
    // squares are given out four at a time, to one big block or to four small ones, so a big one always has its place
    const cells = [], down = rows / 2, small = [];
    for (let i = 0; i < tiles; i++) {
      if (big.has(i)) { cells.push([i]); continue; }
      if (!small.length || small[small.length - 1].length === 4) { small.push([]); cells.push(small[small.length - 1]); }
      small[small.length - 1].push(i);
    }
    let tail = [];                               // the last small ones, a column at a time
    const move = () => { const c = small.pop(); cells.splice(cells.indexOf(c), 1); tail = c.concat(tail); };
    if (small.length && (small[small.length - 1].length < 4 || n > all)) move();
    while (cells.length % down && small.length) move();
    const at = [], spare = [], strips = Math.ceil(cells.length / down) * 2, cols = strips + Math.ceil(tail.length / rows);
    cells.forEach((c, k) => { const r = k % down * 2, x = Math.floor(k / down) * 2; c.forEach((i, m) => { at[i] = [r + m % 2, x + (m >> 1)]; }); });
    tail.forEach((i, k) => { at[i] = [k % rows, strips + Math.floor(k / rows)]; });
    if (cells.length % down) for (let m = 0; m < 4; m++) spare.push([2 + m % 2, strips - 2 + (m >> 1)]);
    for (let k = tail.length; k % rows; k++) spare.push([k % rows, cols - 1]);
    return { rows, cols, big, shown, at, spare };
  }

  /** The pieces of one block, as parts of it from 0 to 1: rows with nearly the same number each, so they fill it. */
  function pieces(n) {
    const rows = Math.max(1, Math.round(Math.sqrt(n))), out = [];
    for (let r = 0, left = n; r < rows; r++) {
      const here = Math.ceil(left / (rows - r));
      left -= here;
      for (let c = 0; c < here; c++) out.push({ x: c / here, y: r / rows, w: 1 / here, h: 1 / rows });
    }
    return out;
  }
  const pct = v => (Math.max(0, v) * 100).toFixed(3) + "%";
  /** The part of a piece that's in colour, from the bottom up. (A hair wider, so no line shows between two pieces.) */
  const clip = (b, p) => "inset(" + [b.y + b.h * (1 - p), 1 - b.x - b.w - .002, 1 - b.y - b.h - .002, b.x].map(pct).join(" ") + ")";

  function make() {
    const box = el("div", "joined");
    let sign = "", list = [], parts = new Map(), states = new Map(), paged = false;
    box.setAttribute("role", "img");

    function build(now, wide) {
      const high = small_.matches ? 132 : 176, sizes = list.map(b => b.songs.length), fit = plan(sizes, wide, high), n = fit.shown;
      paged = n < list.length;                   // more releases than fit: a page of them at a time, the one that's coming in
      const busy = list.findIndex(b => b.songs.some(s => now.has(s.id))), open = busy < 0 ? list.findIndex(b => b.songs.some(s => states.get(s.id) !== "done")) : busy;
      const first = paged ? Math.min(Math.floor((open < 0 ? list.length - 1 : open) / n) * n, list.length - n) : 0, after = list.length - first - n;
      const at = paged ? plan(sizes.slice(first, first + n).concat(after ? [1] : []), wide, high) : fit;
      const put = (e, [r, c], big) => { e.style.gridArea = (r + 1) + " / " + (c + 1) + (big ? " / span 2 / span 2" : ""); return e; };
      parts = new Map();
      box.style.setProperty("--rows", at.rows);
      box.style.setProperty("--high", (at.cols * high / at.rows > wide * .62 ? wide / at.cols * at.rows : high) + "px");      // a wide one goes from edge to edge
      box.replaceChildren(...list.slice(first, first + n).map((b, i) => put(block(b), at.at[i], at.big.has(i))), ...at.spare.map(to => put(el("div", "j-block"), to)));
      if (after) { const m = el("div", "j-block j-more"); m.append(el("b", "", "+" + after)); box.append(put(m, at.at[n])); }
    }
    function block(b) {
      const d = el("div", "j-block");
      const img = cls => { const i = el(b.pic ? "img" : "i", cls); if (b.pic) { i.alt = ""; i.decoding = "async"; i.draggable = false; i.addEventListener("error", () => { i.hidden = true; }); i.src = b.pic; } return i; };
      const one = (part, songs) => {
        const x = { part, songs, name: b.name, lit: img("j-lit"), edge: el("u"), over: el("span"), p: -1 };
        Object.assign(x.over.style, { left: pct(part.x), top: pct(part.y), width: pct(part.w), height: pct(part.h) });
        Object.assign(x.edge.style, { left: pct(part.x), width: pct(part.w) });
        d.append(x.lit, x.edge, x.over);
        songs.forEach(s => parts.set(s.id, x));
      };
      const none = icon("disc"), grey = img("j-grey");
      grey.addEventListener("load", () => none.remove());
      d.append(none, grey);
      if (b.songs.length > FINE) one({ x: 0, y: 0, w: 1, h: 1 }, b.songs);
      else pieces(b.songs.length).forEach((part, i) => one(part, [b.songs[i]]));
      return d;
    }
    function paint(now, still) {
      new Set(parts.values()).forEach(x => {
        const share = s => states.get(s.id) === "done" ? 1 : states.get(s.id) === "failed" ? 0 : Math.min(.97, now.get(s.id) || 0);
        const p = x.songs.reduce((n, s) => n + share(s), 0) / x.songs.length, was = x.p, busy = p < 1 && x.songs.some(s => now.has(s.id)), bad = x.songs.length === 1 && states.get(x.songs[0].id) === "failed";
        x.over.classList.toggle("bad", bad);
        if (x.songs.length === 1) x.over.title = [x.songs[0].title, x.name !== x.songs[0].title ? x.name : "", p >= 1 ? "It's here" : bad ? "Needs you" : busy ? Math.round(p * 100) + "%" : "Waiting"].filter(Boolean).join(" · ");
        x.edge.hidden = !(busy && p > 0);
        if (p === was) return;
        x.p = p;
        x.lit.style.clipPath = clip(x.part, p);
        x.edge.style.top = pct(x.part.y + x.part.h * (1 - p));
        if (p >= 1 && was >= 0 && !still && !calm.matches) x.lit.animate([{ filter: "brightness(1.9)" }, { filter: "none" }], { duration: 800, easing: "ease-out" });
      });
    }
    return { box,
      /** songs: { id, title, artists, album, cover, state }. now: a Map of the ones coming in, song -> 0 to 1. wide: the room there is. */
      set(songs, now, wide) {
        states = new Map(songs.map(s => [s.id, s.state]));
        const next = [Math.round(wide), ...songs.map(s => [s.id, s.cover, s.album])].join("|");
        const fresh = next !== sign || paged && now.size && ![...now.keys()].some(id => parts.has(id));
        if (fresh) { sign = next; list = blocks(songs); build(now, wide); }
        paint(now, fresh);
        box.setAttribute("aria-label", "The covers of these songs. " + songs.filter(s => s.state === "done").length + " of " + songs.length + " are here.");
      } };
  }

  /** Up to four covers joined into one small one, for a download without a cover of its own. */
  function small(box, songs) {
    const pics = [...new Set(blocks(songs).map(b => b.pic).filter(Boolean))].slice(0, 4);
    if (!pics.length) return;
    const four = el("span", "j-four of" + pics.length);
    pics.forEach(src => { const i = el("img"); i.alt = ""; i.decoding = "async"; i.addEventListener("error", () => i.remove()); i.src = src; four.append(i); });
    box.querySelectorAll("img, .j-four").forEach(x => x.remove());
    box.append(four);
  }

  MD.joined = { make, small, plan, pieces, blocks, picture };
})();
