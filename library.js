// The Library page and the player. index.html hands over its helpers as window.MD.
(function () {
  "use strict";
  const { $, el, icon, put, post, plural, num, clock, toast, lost, sure, ask, goTo, served, TOKEN } = window.MD;
  const body = document.body, page = $("libPage");
  if (!page) return;

  // What you chose last time. (Not being able to remember it is no problem.)
  const keep = (k, v) => { try { localStorage.setItem("md-" + k, v); } catch (e) { /* fine */ } };
  const kept = (k, other) => { try { return localStorage.getItem("md-" + k) || other; } catch (e) { return other; } };
  const button = (cls, name, words, run) => {
    const b = el("button", cls);
    b.type = "button"; b.title = words; b.setAttribute("aria-label", words);
    if (name) b.appendChild(icon(name));
    b.addEventListener("click", run);
    return b;
  };
  const plain = t => t.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  const order = new Intl.Collator(undefined, { numeric: true, sensitivity: "base" }).compare;
  // The artist a song is filed under (its folder: Artist > Albums, EPs or Singles > ...), and which of those it's in.
  const TYPE_RE = /^(albums|eps|singles|unreleased|mixes)$/i, TYPE = { albums: "Albums", eps: "EPs", singles: "Singles", unreleased: "Unreleased", mixes: "Mixes" };
  function placeOf(s) {
    const parts = s.file.split("/"); if (parts[0][0] === "*") parts.shift();      // in another music folder: "*Its name/…"
    for (let i = 1; i < parts.length - 1; i++) if (TYPE_RE.test(parts[i])) return [parts[i - 1], TYPE[parts[i].toLowerCase()]];
    return [s.home || s.artist, ""];
  }
  const yearOf = s => +String(s.year || "").slice(0, 4) || 0;
  let fresh = 0;                               // goes up when a file may have changed, so the old sound isn't remembered
  const address = (what, file) => what === "art"      // a cover keeps its address until the song changes, so it stays remembered between starts
    ? "/api/song/art?t=" + encodeURIComponent(window.MD.ART || TOKEN) + "&v=" + ((byFile.get(file) || {}).when || 0) + "&file=" + encodeURIComponent(file)
    : "/api/song/" + what + "?t=" + encodeURIComponent(TOKEN) + (what === "file" && fresh ? "&n=" + fresh : "") + "&file=" + encodeURIComponent(file);
  const library = () => { const s = window.MD.state(); return s && s.library || null; };

  /** Songs are here, but not one album: why? */
  function noAlbums(l, working) {
    if (working) return l && l.step || "Reading albums and covers…";
    const setup = (window.MD.state() || {}).setup || {};
    if (setup.state !== "ready" && setup.state !== "checking") return "Your songs are here. To see their albums and covers, click Needs setup in the menu, then Set up. You do that once.";
    return "None of your songs say which album they're on. You find all of them under Songs.";
  }

  // ---- Your songs --------------------------------------------------------------------
  let songs = [], byFile = new Map(), run = -1, loading = false, tempos = {}, keys = {}, tempoN = -1, tempoAsking = false;
  // each song's tempo comes separately: it's worked out in the background, a few at a time
  function getTempos() {
    if (tempoAsking || !served) return;
    tempoAsking = true;
    post("/api/more/tempo/all", {}).then(r => {
      if (!r || !r.tempos) return;
      tempos = r.tempos; keys = r.keys || {};
      let changed = false;
      songs.forEach(s => { const b = tempos[s.file] || 0; if (s.bpm !== b) { s.bpm = b; changed = true; } const k = s.file in keys ? keys[s.file] : -1; if (s.key !== k) { s.key = k; changed = true; } });
      if (!changed || body.dataset.page !== "library") return;
      if ((sorts.songs === "bpm" || sorts.songs === "key") && group === "songs" && !inside) pick(); else drawItems(true);
    }).catch(() => { /* no tempos yet: the column stays empty */ }).then(() => { tempoAsking = false; });
  }
  function load(again) {
    if (loading || !served) return;
    loading = true;
    post("/api/songs", { again: !!again }).then(r => {
      run = r.run;
      songs = r.rows.map(row => {
        const s = {};
        r.keys.forEach((k, i) => { s[k] = row[i]; });
        [s.who, s.kind] = placeOf(s);
        s.who = s.who || s.home || s.artist;
        s.hay = plain([s.title, s.artist, s.home, s.who, s.album].join(" "));
        s.bpm = tempos[s.file] || 0; s.key = s.file in keys ? keys[s.file] : -1;
        return s;
      });
      whoKnown = new Set([...WHOLE, ...songs.map(s => plain(s.who))]);
      byFile = new Map(songs.map(s => [s.file, s]));
      list = list.map(s => byFile.get(s.file) || s);
      if (now) {
        const had = now.video; now = byFile.get(now.file) || now;
        if (now.video && !had) videoCame();
        else if (film && now.video !== had) play(now, 0, media.paused);      // you chose another video of it
      }
      pick();
      document.dispatchEvent(new Event("md-songs"));
      getTempos();
    }).catch(() => { /* the page says when the app has closed */ }).then(() => { loading = false; drawWords(); });
  }

  // ---- The page ------------------------------------------------------------------------
  let group = kept("group", "songs"), look = "list", size = +kept("size", "200");
  // each view keeps its own look: songs as a table, albums and artists as pictures
  const LOOKS = ["list", "compact", "grid"];
  const looks = { songs: kept("look-songs", "list"), albums: kept("look-albums", window.ON_PHONE ? "list" : "grid"), artists: kept("look-artists", window.ON_PHONE ? "list" : "grid") };
  Object.keys(looks).forEach(k => { if (!LOOKS.includes(looks[k])) looks[k] = k === "songs" || window.ON_PHONE ? "list" : "grid"; });
  const lookKey = () => inside || group === "songs" ? "songs" : group;
  // each view has its own order, and Albums can show only one kind
  const SORT_CHOICES = { songs: [["added", "Recently added"], ["artist", "By artist"], ["title", "By title"], ["album", "By album"], ["year", "Newest releases"], ["long", "Longest first"], ["key", "By key"], ["bpm", "By tempo"]],
    albums: [["name", "By name"], ["by", "By artist"], ["year", "Newest first"], ["most", "Most songs"]], artists: [["name", "By name"], ["most", "Most songs"]] };
  const TITLES = { songs: "Songs", albums: "Albums", artists: "Artists" };
  // the song table starts out newest-added first (once); after that it remembers what you chose
  if (!kept("sort-v2", "")) { keep("sort", "added"); keep("sort-v2", "1"); }
  let sortBack = kept("sort-back", "") === "1";      // the same column clicked again turns the order around
  const sorts = { songs: kept("sort", "added"), albums: kept("sort-albums", "name"), artists: kept("sort-artists", "name") };
  Object.keys(sorts).forEach(g => { if (!SORT_CHOICES[g].some(c => c[0] === sorts[g])) sorts[g] = SORT_CHOICES[g][0][0]; });
  let kindOnly = kept("kinds", "all");
  let find = "", only = false, inside = null, shown = [];
  const box = $("libBox"), space = $("libSpace");
  if (!["songs", "albums", "artists"].includes(group)) group = "songs";
  look = looks[group];
  size = Math.min(300, Math.max(110, size || 170));

  // Keys (tempo.py): 0 to 11 are C, C#, D… major, 12 to 23 C, C#, D… minor. DJs put them on a wheel, 1A to 12B: neighbours sound good together.
  const NOTES = ["C", "C♯", "D", "E♭", "E", "F", "F♯", "G", "A♭", "A", "B♭", "B"];
  const wheel = k => { if (!(k >= 0)) return { n: 0, minor: false, at: 99, code: "", name: "" }; const minor = k > 11, n = ((k + (minor ? 3 : 0)) % 12 * 7 + 7) % 12 + 1; return { n, minor, at: n * 2 + (minor ? 0 : 1), code: n + (minor ? "A" : "B"), name: NOTES[k % 12] + (minor ? " minor" : " major") }; };
  const SORTS = {
    artist: (a, b) => order(a.who, b.who) || order(a.album, b.album) || a.track - b.track || order(a.title, b.title),
    title: (a, b) => order(a.title, b.title) || order(a.artist, b.artist),
    album: (a, b) => order(a.album || "￿", b.album || "￿") || a.track - b.track || order(a.title, b.title),
    long: (a, b) => b.seconds - a.seconds,
    year: (a, b) => yearOf(b) - yearOf(a) || SORTS.artist(a, b),
    added: (a, b) => (b.added || 0) - (a.added || 0) || SORTS.artist(a, b),
    bpm: (a, b) => (a.bpm || 0) - (b.bpm || 0) || SORTS.artist(a, b),
    key: (a, b) => wheel(a.key).at - wheel(b.key).at || (a.bpm || 0) - (b.bpm || 0) || SORTS.artist(a, b)
  };
  // songs without a tempo (or date) yet always go last, whichever way round
  const LAST = { bpm: s => !s.bpm, key: s => !(s.key >= 0), added: s => !s.added };
  function songOrder(key) {
    const by = SORTS[key] || SORTS.artist, last = LAST[key], k = sortBack ? -1 : 1;
    return (a, b) => (last ? last(a) - last(b) : 0) || k * by(a, b);
  }
  const SETS = {
    name: (a, b) => order(a.name, b.name), by: (a, b) => order(a.by, b.by) || b.year - a.year || order(a.name, b.name),
    year: (a, b) => b.year - a.year || order(a.name, b.name), most: (a, b) => b.songs.length - a.songs.length || order(a.name, b.name)
  };
  const KINDS = [["Albums", "Albums", "Album"], ["EPs", "EPs", "EP"], ["Singles", "Singles", "Single"], ["Unreleased", "Unreleased", "Unreleased"], ["Mixes", "Mixes", "Mix"], ["", "Other songs", ""]];
  const kindWord = g => (KINDS.find(k => k[0] === g.kind) || [])[2] || "";
  const TRACKS = (a, b) => order(a.album, b.album) || a.track - b.track || order(a.file, b.file);

  const moved = () => document.dispatchEvent(new Event("md-place"));      // trail.js keeps where you've been, for Back
  function pick() {
    if (chosen.size) { chosen.clear(); chosenAt = -1; }
    moved();
    if (artistOf && !inside) { if (run >= 0) drawArtist(); drawWords(); return; }
    artistBox.hidden = true;
    look = looks[lookKey()];
    // what to show: the songs, or albums, or artists
    const words = plain(find).split(/\s+/).filter(Boolean);
    let these = songs.filter(s => (!only || s.video) && words.every(w => s.hay.includes(w)));
    if (inside) these = these.filter(s => inside.of(s));
    if (window.MD.libKeep) these = these.filter(window.MD.libKeep);
    // a playlist keeps its own order
    const ord = inside && inside.order ? new Map(inside.order.map((f, k) => [f, k])) : null;
    if (group === "songs" || inside) shown = these.sort(ord ? (a, b) => ord.get(a.file) - ord.get(b.file) : inside ? TRACKS : songOrder(sorts.songs));
    else {
      const sets = new Map(), album = group === "albums";
      these.forEach(s => {
        const name = album ? s.album : s.who;
        if (!name) return;
        const by = album ? s.home || s.who : s.who, key = album ? plain(by) + "|" + plain(name) : plain(name);
        if (!sets.has(key)) sets.set(key, { name, by, album, key, songs: [],
          of: album ? x => x.album && plain(x.home || x.who) + "|" + plain(x.album) === key : x => plain(x.who) === key });
        sets.get(key).songs.push(s);
      });
      let list = [...sets.values()];
      list.forEach(g => {
        g.pic = g.songs.find(s => s.flags & 1);
        g.year = Math.max(0, ...g.songs.map(yearOf));
        if (album) { const k = {}; g.songs.forEach(s => { k[s.kind] = (k[s.kind] || 0) + 1; }); g.kind = Object.keys(k).sort((a, b) => k[b] - k[a])[0] || ""; }
        g.sub = album ? [g.by, g.year || "", kindWord(g)].filter(Boolean).join(" · ") : plural(g.songs.length, "song");
        g.file = "group " + g.key;
      });
      if (album && kindOnly !== "all") list = list.filter(g => g.kind === kindOnly);
      shown = list.sort(SETS[sorts[group]] || SETS.name);
    }
    box.scrollTop = Math.min(box.scrollTop, 1e7);
    drawWords(); drawItems(true);              // words first: they decide what shows, so the rows measure the right width
  }

  function drawWords() {
    const l = library(), working = l && l.status === "running";
    const films = songs.reduce((n, s) => n + (s.video ? 1 : 0), 0);
    const profile = !!artistOf && !inside;
    put($("libTitle"), profile ? "" : inside ? inside.name : window.ON_PHONE ? "Your music" : TITLES[group]);
    put($("libKind"), profile || !inside ? "" : inside.kind || (inside.album ? "Album" : "Artist"));
    page.classList.toggle("on-artist", profile);
    page.classList.toggle("is-inside", !!inside && !profile);
    page.dataset.group = inside ? "songs" : group; page.dataset.look = look;
    drawCover(profile ? null : inside);
    put($("libLine"), profile ? "" : chosen.size ? plural(chosen.size, "song") + " selected. Right-click one for what to do, or press Esc to let go." : inside ? (inside.album ? inside.by + " · " : "") + plural(shown.length, "song") + howLong(shown)
      : !songs.length ? "" : group === "songs" ? num(shown.length) + (shown.length === 1 ? " song" : " songs") + howLong(shown) +
        (shown.length !== songs.length ? " (of " + num(songs.length) + ")" : "") + (working ? ". Still looking…" : "")
      : num(songs.length) + (songs.length === 1 ? " song" : " songs") + (films ? ", " + num(films) + " with a music video" : "") + (working ? ". Still looking…" : ""));
    $("libBack").hidden = !inside && !artistOf;
    ["libPlay", "libMix"].forEach(id => { $(id).disabled = !shown.length; $(id).hidden = profile; });
    $("libAgain").disabled = !l || working;
    page.querySelector(".lib-tools").hidden = profile;
    const none = !shown.length && !profile, searched = find || only;
    const noLiked = !searched && (inside ? inside.liked : window.MD.libKeep) && !window.MD.liked().size;
    $("libEmpty").hidden = !none; box.hidden = !shown.length;
    if (none) put($("libNone"), !served ? "Your songs show up here when the app is running. Click one to play it." :
      l && l.error ? l.error : working || loading || !l ? l && l.step || "Looking through your music…" :
      noLiked ? "No liked songs yet. Click the heart on the player, or right-click a song, to add one." :
      searched || inside || window.MD.libKeep ? "No songs match that." :
      songs.length && group === "albums" ? noAlbums(l, working) : "There are no songs in your music library folder yet.");
    page.querySelectorAll("[data-group]").forEach(b => b.setAttribute("aria-pressed", b.dataset.group === group));
    page.querySelectorAll("[data-look]").forEach(b => b.setAttribute("aria-pressed", b.dataset.look === look));
    $("libOnly").setAttribute("aria-pressed", only);
    $("libSizer").hidden = look !== "grid";
    const sortBox = $("libSort");
    if (sortBox.dataset.group !== group) {
      sortBox.replaceChildren(...SORT_CHOICES[group].map(([v, w]) => { const o = el("option", "", w); o.value = v; return o; }));
      sortBox.dataset.group = group;
    }
    sortBox.hidden = !!inside;
    sortBox.value = sorts[group];
    $("libKinds").hidden = group !== "albums" || !!inside;
    $("libKinds").querySelectorAll("[data-kind]").forEach(b => b.setAttribute("aria-pressed", b.dataset.kind === kindOnly));
    // the names over the columns of the song table; click one to sort by it, drag one to move it
    const head = $("libHead");
    if (head) {
      head.hidden = profile || look !== "list" || !(group === "songs" || inside) || !shown.length;
      if (!head.hidden) drawHead();
    }
    if (window.MD.libDrawn) window.MD.libDrawn();
  }
  function howLong(list) {                     // " · 1 hr 12 min"
    const t = list.reduce((n, s) => n + (s.seconds || 0), 0);
    if (!t) return "";
    const all = Math.max(1, Math.round(t / 60)), h = Math.floor(all / 60), m = all % 60;
    return " · " + (h ? num(h) + " hr" + (m ? " " + m + " min" : "") : m + " min");
  }
  function drawCover(set) {                    // the big picture next to an album's or playlist's name
    const c = $("libCover");
    if (!c) return;
    const pic = set ? (shown.find(s => !s.songs && s.flags & 1) || shown.find(s => !s.songs)) : null, own = set && set.picture, key = own || (pic ? pic.file : "");
    c.hidden = !set;
    if (c.dataset.file === key) return;
    c.dataset.file = key;
    if (own) { const i = el("img"); i.alt = ""; i.src = own; c.replaceChildren(i); return; }
    const a = art(pic), img = a.querySelector("img");
    if (img) { img.src = img.dataset.src; img.removeAttribute("data-src"); }
    c.replaceChildren(...a.childNodes);
  }

  // ---- The song table's columns: you choose their order by dragging the names at the top ----------
  const COLS = {
    title: { name: "Title", sort: "title", w: "minmax(0,2.2fr)" },
    album: { name: "Album", sort: "album", w: "minmax(0,1.3fr)", cls: "al" },
    added: { name: "Date added", sort: "added", w: "112px", cls: "ad" },
    bpm: { name: "Tempo", sort: "bpm", w: "64px", cls: "bp", tip: "Beats a minute" },
    key: { name: "Key", sort: "key", w: "52px", cls: "bp", tip: "The key, as on a DJ's wheel" },
    time: { name: "Time", sort: "long", w: "56px", cls: "len", icon: "clock" }
  };
  let cols = kept("cols", "").split(",").filter(c => COLS[c]);
  cols = [...new Set(cols.concat(Object.keys(COLS)))];
  // the narrower the window, the fewer columns fit
  const DROP = [[900, "added"], [840, "key"], [760, "bpm"], [640, "album"]];
  function colsShown() {
    const wide = space.clientWidth || box.clientWidth || innerWidth;
    if (window.ON_PHONE) return ["title"];
    return cols.filter(c => !DROP.some(([w, name]) => name === c && wide < w));
  }
  function colTemplate(shownCols) {
    return ["30px"].concat(shownCols.map(c => COLS[c].w), ["30px", "30px", "40px"]).join(" ");
  }
  let headSig = "";
  function drawHead() {
    const row = $("libHead").querySelector(".row"), vis = colsShown(), sig = vis.join() + "|" + sorts.songs + sortBack + !!inside;
    page.style.setProperty("--song-cols", colTemplate(vis));
    if (sig === headSig && row.children.length) return;
    headSig = sig;
    const parts = [el("span", "n", "#")];
    vis.forEach(c => {
      const d = COLS[c], b = el("button", "col" + (d.cls ? " " + d.cls : ""));
      b.type = "button"; b.dataset.col = c; b.dataset.sort = d.sort;
      b.title = (d.tip ? d.tip + ". " : "") + (inside ? "Drag to move this column" : "Click to sort, drag to move this column");
      if (d.icon) { b.appendChild(icon(d.icon)); b.appendChild(el("span", "sr", d.name)); } else b.append(d.name);
      const on = !inside && sorts.songs === d.sort;
      b.classList.toggle("on", on);
      if (on) { b.setAttribute("aria-sort", (d.sort === "long" || d.sort === "added") !== sortBack ? "descending" : "ascending"); b.appendChild(icon("chev", "arrow" + (sortBack ? " flip" : ""))); }
      parts.push(b);
    });
    parts.push(el("span", "has-h"), el("span"), el("span"));
    row.replaceChildren(...parts);
  }
  // dragging a column's name: it follows the pointer, and the others make room when you let go
  (function dragColumns() {
    const head = $("libHead");
    if (!head) return;
    let grab = null;
    head.addEventListener("pointerdown", ev => {
      const b = ev.target.closest("button[data-col]");
      if (!b || ev.button !== 0) return;
      grab = { b, x: ev.clientX, moved: false, id: ev.pointerId };
    });
    head.addEventListener("pointermove", ev => {
      if (!grab || ev.pointerId !== grab.id) return;
      const dx = ev.clientX - grab.x;
      if (!grab.moved && Math.abs(dx) < 6) return;
      if (!grab.moved) { grab.moved = true; grab.b.setPointerCapture(ev.pointerId); grab.b.classList.add("moving"); head.classList.add("dragging"); }
      grab.b.style.transform = "translateX(" + dx + "px)";
      const others = [...head.querySelectorAll("button[data-col]")].filter(x => x !== grab.b);
      let before = null;
      for (const o of others) { const r = o.getBoundingClientRect(); if (ev.clientX < r.left + r.width / 2) { before = o; break; } }
      grab.before = before;
      head.querySelectorAll(".drop-here").forEach(x => x.classList.remove("drop-here", "drop-end"));
      if (before) before.classList.add("drop-here"); else if (others.length) others[others.length - 1].classList.add("drop-here", "drop-end");
    });
    const let_go = ev => {
      if (!grab || ev.pointerId !== grab.id) return;
      const g = grab; grab = null;
      head.classList.remove("dragging");
      head.querySelectorAll(".drop-here").forEach(x => x.classList.remove("drop-here", "drop-end"));
      g.b.classList.remove("moving"); g.b.style.transform = "";
      if (!g.moved) {                          // a plain click sorts
        if (inside || ev.type === "pointercancel") return;
        const key = g.b.dataset.sort;
        if (sorts.songs === key) sortBack = !sortBack; else { sorts.songs = key; sortBack = false; }
        keep("sort", sorts.songs); keep("sort-back", sortBack ? "1" : "");
        box.scrollTop = 0; pick();
        return;
      }
      const moving = g.b.dataset.col, to = g.before ? g.before.dataset.col : null;
      const next = cols.filter(c => c !== moving);
      const at = to ? next.indexOf(to) : next.length;
      next.splice(at < 0 ? next.length : at, 0, moving);
      if (next.join() !== cols.join()) { cols = next; keep("cols", cols.join()); headSig = ""; drawHead(); drawItems(true); }
    };
    head.addEventListener("pointerup", let_go);
    head.addEventListener("pointercancel", let_go);
  })();
  const dayWords = new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", year: "numeric" });
  const dayOf = t => t ? dayWords.format(new Date(t * 1000)) : "";
  // the heart shows on the songs you like; click it to like or unlike
  const likedSet = () => window.MD.liked ? window.MD.liked() : null;
  function heart(s) {
    const L = likedSet(), yes = !!L && L.has(s.file);
    const b = el("button", "like-mark" + (yes ? " yes" : ""));
    b.type = "button"; b.dataset.file = s.file;
    b.title = yes ? "Remove from Liked songs" : "Add to Liked songs"; b.setAttribute("aria-label", b.title);
    b.setAttribute("aria-pressed", yes);
    b.appendChild(icon("heart"));
    b.addEventListener("click", ev => { ev.stopPropagation(); if (window.MD.setLike) window.MD.setLike([s.file], !b.classList.contains("yes")); });
    return b;
  }
  function hearts() {                          // the likes changed: show it on every song on screen
    const L = likedSet();
    if (!L) return;
    page.querySelectorAll(".like-mark").forEach(b => {
      const yes = L.has(b.dataset.file);
      if (b.classList.contains("yes") === yes) return;
      b.classList.toggle("yes", yes); b.setAttribute("aria-pressed", yes);
      b.title = yes ? "Remove from Liked songs" : "Add to Liked songs"; b.setAttribute("aria-label", b.title);
    });
  }

  // Only the songs you can see are on the page, so thousands of them stay quick.
  const showPics = where => where.querySelectorAll("img[data-src]").forEach(p => { p.src = p.dataset.src; p.removeAttribute("data-src"); });
  let items = new Map(), drawing = 0, picTimer = 0, rowSig = "";
  /** How tall a list or an artist's page can be: from where it starts, down to the player or the end of the window. */
  const roomFor = e => Math.max(320, innerHeight - e.getBoundingClientRect().top - scrollY - (window.ON_PHONE ? parseFloat(getComputedStyle(body).paddingBottom) + 14 : body.classList.contains("playing") ? (innerWidth <= 860 ? 220 : 110) : 14));
  function drawItems(fresh) {
    const sig = look + "|" + colsShown().join();     // the window got narrower or wider: other columns fit
    if (sig !== rowSig) { rowSig = sig; fresh = true; if (!$("libHead").hidden) drawHead(); }
    if (fresh) { items.forEach(e => e.remove()); items = new Map(); }
    if (body.dataset.page !== "library" || box.hidden && !shown.length) return;
    box.hidden = !shown.length;
    const tall = roomFor(box);
    if (box.style.height !== tall + "px") box.style.height = tall + "px";
    box.className = "lib-box as-" + look + " of-" + (inside ? "songs" : group);
    const wide = space.clientWidth, cols = look === "grid" ? Math.max(2, Math.floor((wide + 4) / (size + 4))) : 1;
    const w = Math.floor(wide / cols), h = look === "grid" ? w + 62 : look === "list" ? 62 : 42;
    space.style.height = Math.ceil(shown.length / cols) * h + "px";
    const first = Math.max(0, Math.floor(box.scrollTop / h) - 2) * cols;
    const last = Math.min(shown.length, (Math.ceil((box.scrollTop + tall) / h) + 2) * cols);
    items.forEach((e, i) => { if (i < first || i >= last) { e.remove(); items.delete(i); } });
    for (let i = first; i < last; i++) {
      let e = items.get(i);
      if (!e) { e = item(shown[i], i); items.set(i, e); space.appendChild(e); }
      e.style.width = w + "px";
      e.style.transform = "translate(" + (i % cols) * w + "px," + Math.floor(i / cols) * h + "px)";
    }
    marks();
    clearTimeout(picTimer);                   // pictures wait until you stop scrolling
    if (fresh) showPics(space); else picTimer = setTimeout(() => showPics(space), 80);
  }
  const redraw = () => { if (!drawing) drawing = requestAnimationFrame(() => { drawing = 0; drawItems(); }); };

  function art(s, cls) {
    const a = el("div", "art" + (cls ? " " + cls : ""));
    a.appendChild(icon("note"));
    if (s && s.flags & 1) {
      const img = el("img");
      img.alt = ""; img.draggable = false; img.dataset.src = address("art", s.file);
      img.addEventListener("error", () => img.remove());
      a.appendChild(img);
    }
    return a;
  }

  function item(s, i) {
    const set = !!s.songs, e = el("div", "song"), pic = art(set ? s.pic : s), go = el("div", "go");
    if (set && !s.album && window.MD.faces) window.MD.faces.face(pic, s.name);     // a picture you chose for this artist
    e.tabIndex = 0; e.dataset.file = s.file; e.setAttribute("role", "button");
    if (set) e.dataset.opens = "";               // glide.js moves the page when one of these opens
    const name = set ? s.name : s.title, by = set ? s.sub : s.artist;
    e.setAttribute("aria-label", (set ? "Open " : "Play ") + name + (by ? ", " + by : ""));
    e.title = name + (by ? "\n" + by : "");
    if (!set) { go.appendChild(icon("play")); pic.appendChild(go); }
    const has = el("span", "has");
    if (!set && s.video) {
      has.appendChild(icon("film")); has.title = "Music video: click to watch it"; has.classList.add("link");
      has.addEventListener("click", ev => { if (chosen.size || ev.ctrlKey || ev.metaKey || ev.shiftKey) return; ev.stopPropagation(); watchVideo(s); });
    } else has.classList.add("nothing");
    const dots = set ? el("span") : button("dots", "dots", "More for " + s.title, ev => { ev.stopPropagation(); menu(songItems(s), dots); });
    const words = el("div", "words"), text = el("div", "t");
    const linkBy = d => {                        // the artist's name opens their page
      if (set || !s.who) return d;
      d.classList.add("link"); putNames(d, by); if (!d.childElementCount) d.title = "Go to " + s.who; d.dataset.opens = "";
      d.addEventListener("click", ev => { if (chosen.size || ev.ctrlKey || ev.metaKey || ev.shiftKey) return; ev.stopPropagation(); openArtist(whoAt(ev, s)); });
      return d;
    };
    text.append(el("div", "name", name), linkBy(el("div", "by", by)));
    if (look === "grid") { words.append(text, dots); e.append(pic, words); if (!set && s.video) e.appendChild(has); }
    else if (look === "list" && set) { e.classList.add("set"); e.append(el("div", "n", String(i + 1)), pic, text, linkBy(el("div", "cell by", by)), el("div", "cell al", ""), has, el("div", "len", ""), dots); }
    else if (look === "list") {
      // the song table: number, then your columns in your order, then video, heart and more
      e.classList.add("row-cols");
      e.appendChild(el("div", "n", String(i + 1)));
      colsShown().forEach(c => {
        if (c === "title") { const t = el("div", "c-title"); t.append(pic, text); e.appendChild(t); }
        else if (c === "album") e.appendChild(linkAlbum(el("div", "cell al"), s));
        else if (c === "added") e.appendChild(el("div", "cell ad", dayOf(s.added)));
        else if (c === "key") { const k = wheel(s.key), b = el("div", "cell bp", k.code); if (k.code) b.title = k.name; e.appendChild(b); }
        else if (c === "bpm") { const b = el("div", "cell bp", s.bpm ? String(s.bpm) : ""); if (s.bpm) b.title = s.bpm + " beats a minute"; e.appendChild(b); }
        else if (c === "time") e.appendChild(el("div", "len", s.seconds ? clock(s.seconds) : ""));
      });
      e.append(has, heart(s), dots);
    }
    else e.append(el("div", "name", name), linkBy(el("div", "cell", by)), set ? el("div", "cell al") : linkAlbum(el("div", "cell al"), s), el("div", "cell yr", set ? "" : String(s.year || "").slice(0, 4)),
      el("div", "cell gn", set ? "" : s.genre), has, el("div", "len", set || !s.seconds ? "" : clock(s.seconds)), dots);
    const open = () => {
      if (set && !s.album) openArtist(s.name);
      else if (set) { listTop = find ? 0 : box.scrollTop; inside = s; find = $("libFind").value = ""; box.scrollTop = 0; pick(); }
      else if (now && now.file === s.file) toggle();
      else start(shown, i);
    };
    e.addEventListener("click", ev => {
      if (!set && (ev.ctrlKey || ev.metaKey || ev.shiftKey)) choose(s, i, ev.shiftKey);
      else if (!set && chosen.size) choose(s, i);
      else open();
    });
    e.addEventListener("keydown", ev => { if (ev.target === e && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); open(); } });
    window.MD.right(e, () => set ? setItems(s) : songItems(s));
    return e;
  }
  // Where you were in the list, and on an artist's page, so Back puts you in the same spot
  let listTop = 0, artistTop = 0;
  // Ctrl-click picks more songs, Shift-click a row of them. The right-click menu then works on them all.
  let chosen = new Set(), chosenAt = -1;
  function choose(s, i, reach) {
    if (reach && chosenAt >= 0) for (let k = Math.min(i, chosenAt); k <= Math.max(i, chosenAt); k++) chosen.add(shown[k].file);
    else if (chosen.has(s.file)) chosen.delete(s.file); else chosen.add(s.file);
    chosenAt = i;
    marks(); drawWords();
  }
  function unchoose() { if (!chosen.size) return; chosen.clear(); chosenAt = -1; marks(); drawWords(); }
  function marks() {                           // which song is playing
    artistBox.querySelectorAll(".a-track").forEach(e => e.classList.toggle("on", !!now && e.dataset.file === now.file));
    items.forEach(e => {
      e.classList.toggle("chosen", chosen.has(e.dataset.file));
      const on = !!now && e.dataset.file === now.file, go = e.querySelector(".go");
      if (e.classList.contains("on") === on && !on) return;
      e.classList.toggle("on", on);
      if (go) go.replaceChildren(icon(on && !media.paused ? "pause" : "play", on && !media.paused ? "lines" : ""));
    });
  }

  box.addEventListener("scroll", redraw, { passive: true });
  addEventListener("resize", redraw);
  let typing;
  $("libFind").addEventListener("input", () => { clearTimeout(typing); typing = setTimeout(() => { find = $("libFind").value; box.scrollTop = 0; pick(); }, 150); });
  page.querySelectorAll("[data-group]").forEach(b => b.addEventListener("click", () => { group = b.dataset.group; inside = null; artistOf = null; keep("group", group); box.scrollTop = 0; pick(); }));
  $("libKinds").querySelectorAll("[data-kind]").forEach(b => b.addEventListener("click", () => { kindOnly = b.dataset.kind; keep("kinds", kindOnly); box.scrollTop = 0; pick(); }));
  page.querySelectorAll("[data-look]").forEach(b => b.addEventListener("click", () => { look = looks[lookKey()] = b.dataset.look; keep("look-" + lookKey(), look); box.scrollTop = 0; drawItems(true); drawWords(); drawItems(); }));
  $("libSort").addEventListener("change", () => { sorts[group] = $("libSort").value; keep(group === "songs" ? "sort" : "sort-" + group, sorts[group]); box.scrollTop = 0; pick(); });
  const sized = () => $("libSize").style.setProperty("--at", (size - 110) / 1.9 + "%");
  $("libSize").value = size; sized();
  $("libSize").addEventListener("input", () => { size = +$("libSize").value; sized(); keep("size", size); redraw(); });
  $("libOnly").addEventListener("click", () => { only = !only; box.scrollTop = 0; pick(); });
  $("libBack").addEventListener("click", () => {
    const toArtist = !!(inside && inside.from);
    if (toArtist) { artistOf = inside.from; inside = null; }
    else if (inside) inside = null;
    else artistOf = null;
    box.scrollTop = 0; pick();
    if (toArtist) artistBox.scrollTop = artistTop;
    else if (listTop) { box.scrollTop = listTop; drawItems(true); }
  });
  $("libAgain").addEventListener("click", () => load(true));
  const everything = () => artistOf && !inside ? artistSongs() : shown.length && shown[0].songs ? shown.flatMap(g => [...g.songs].sort(TRACKS)) : shown;
  $("libPlay").addEventListener("click", () => { const all = everything(); if (all.length) start(all, 0); });
  $("libMix").addEventListener("click", () => {
    const all = everything();
    if (!all.length) return;
    shuffle = true; keep("shuffle", "1");
    start(all, Math.floor(Math.random() * all.length));
  });

  // ---- An artist's page: what you have of theirs, and everything they've released -------------
  let artistOf = null, playCounts = {}, popularMore = false, catalogSig = "", catalogRows = null, catalogFor = "";
  const artistBox = $("libArtist");
  const SECTION_NAMES = { Albums: "Albums", EPs: "EPs", Singles: "Singles and songs", "": "Other songs" };
  const ONE_KIND = { Albums: "Album", EPs: "EP", Singles: "Single" };
  const splitNames = a => plain(a || "").split(/\s*(?:,|&|\/|;|\bfeat\.?|\bft\.?|\bfeaturing\b|\bwith\b|\bx\b)\s*/).map(t => t.trim()).filter(Boolean);
  const WHOLE = new Set(["tyler, the creator", "car, the garden", "earth, wind & fire", "crosby, stills & nash", "crosby, stills, nash & young", "emerson, lake & palmer", "blood, sweat & tears", "now, now", "hello, i'm sorry"]);
  let whoKnown = WHOLE;
  /** The artists in "A, B feat. C", with what's between them: [[name, before]]. A name with a comma of its own stays whole. */
  function namesIn(text) {
    const bits = String(text || "").split(/(, | feat\.? | ft\.? | featuring )/i), out = [];
    for (let i = 0; i < bits.length; i += 2) {
      let name = bits[i], end = i;
      for (let j = i + 2, longer = name; j < bits.length && j <= i + 6 && bits[j - 1] === ", "; j += 2) { longer += ", " + bits[j]; if (whoKnown.has(plain(longer))) { name = longer; end = j; } }
      if (name.trim()) out.push([name, i ? bits[i - 1] : ""]);
      i = end;
    }
    return out;
  }
  /** Writes the artists of a song in `node`, each one to click on (its data-who). */
  function putNames(node, text) {
    if (node.names === text) return node;
    node.names = text;
    const all = namesIn(text);
    if (all.length < 2) node.textContent = text || "";
    else node.replaceChildren(...all.flatMap(([name, before]) => { const a = el("span", "one-name", name); a.dataset.who = name; a.dataset.opens = ""; a.title = "Go to " + name; return before ? [document.createTextNode(before), a] : [a]; }));
    return node;
  }
  const whoAt = (ev, s) => { const n = ev.target.closest && ev.target.closest("[data-who]"); return n && plain(n.dataset.who) !== plain(s.who) ? n.dataset.who : s.who; };
  const artistSongs = () => artistOf ? songs.filter(s => plain(s.who) === artistOf.key) : [];
  const guestSongs = () => artistOf ? songs.filter(s => plain(s.who) !== artistOf.key &&
    s.hay.includes(artistOf.key) && (splitNames(s.artist).includes(artistOf.key) || namesIn(s.artist).some(n => plain(n[0]) === artistOf.key) || splitNames((s.title.match(/[(\[](?:feat|ft|with)\.?\s+([^)\]]*)[)\]]/i) || [])[1]).includes(artistOf.key))) : [];

  function openArtist(name) {
    if (!name) return;
    closeMenu();
    const key = plain(name);
    if (!artistOf && !inside) listTop = find ? 0 : box.scrollTop;
    if (!artistOf || artistOf.key !== key) { playCounts = {}; popularMore = false; }
    artistOf = { name, key };
    inside = null; find = ""; $("libFind").value = "";
    if (chosen.size) { chosen.clear(); chosenAt = -1; }
    if (body.dataset.page !== "library") goTo("library");
    artistBox.scrollTop = 0;
    pick();
    const files = artistSongs().map(s => s.file);
    if (files.length && served) post("/api/more/plays/counts", { files }).then(r => {
      if (r && r.counts && artistOf && artistOf.key === key) { playCounts = r.counts; if (!inside) drawArtist(); }
    }).catch(() => { /* no play counts: the newest songs show instead */ });
  }

  /** A song's album, as its own page. Back goes to where you were: the list, or the artist's page. */
  const albumWords = s => "Go to " + (s.kind === "Albums" || !ONE_KIND[s.kind] ? "the album" : s.kind === "EPs" ? "the EP" : "the single") + " " + s.album;
  function openAlbum(s) {
    if (!s || !s.album || !s.who) return;
    closeMenu();
    const mine = artistOf && artistOf.key === plain(s.who), by = s.home || s.who, key = plain(by) + "|" + plain(s.album);
    if (inside && inside.album && inside.songs.some(x => x.file === s.file)) { if (body.dataset.page !== "library") goTo("library"); return; }      // it's open already
    if (!artistOf && !inside) listTop = find ? 0 : box.scrollTop;
    if (mine && !inside) artistTop = artistBox.scrollTop;
    if (!mine) artistOf = null;
    const its = x => !!x.album && plain(x.home || x.who) + "|" + plain(x.album) === key, these = songs.filter(its), k = {};
    these.forEach(x => { k[x.kind] = (k[x.kind] || 0) + 1; });
    find = ""; $("libFind").value = "";
    if (chosen.size) { chosen.clear(); chosenAt = -1; }
    inside = { name: s.album, by, album: true, key, songs: these, pic: these.find(x => x.flags & 1), year: Math.max(0, ...these.map(yearOf)), of: its,
      kind: ONE_KIND[Object.keys(k).sort((a, b) => k[b] - k[a])[0]] || "", from: mine ? artistOf : undefined };
    if (body.dataset.page !== "library") goTo("library");
    box.scrollTop = 0; pick();
  }
  /** Makes an album's name open that album. */
  const linkAlbum = (d, s) => {
    d.textContent = s.album || "";
    if (!s.album || !s.who || inside && inside.album) return d;      // on the album's own page it's just words
    const a = el("span", "link", s.album); a.title = albumWords(s); a.dataset.opens = "";
    a.addEventListener("click", ev => { if (chosen.size || ev.ctrlKey || ev.metaKey || ev.shiftKey) return; ev.stopPropagation(); openAlbum(s); });
    d.replaceChildren(a);
    return d;
  };

  function artistHeight() {
    if (body.dataset.page === "library" && artistOf && !inside && !artistBox.hidden) artistBox.style.height = roomFor(artistBox) + "px";
  }
  const smallBtn = (cls, name, words, run) => { const b = el("button", "btn" + (cls ? " " + cls : "")); b.type = "button"; if (name) b.appendChild(icon(name)); b.append(words); b.addEventListener("click", run); return b; };

  // a song as a row: number, picture, name and artist, album, plays or length
  function trackRow(s, i, list, extraWords) {
    const r = el("div", "a-track");
    r.tabIndex = 0; r.dataset.file = s.file; r.setAttribute("role", "button");
    r.setAttribute("aria-label", "Play " + s.title);
    const n = el("span", "a-n", String(i + 1)), go = el("span", "a-go"); go.appendChild(icon("play"));
    const t = el("div", "a-t"); const by_ = putNames(el("div", "by link"), s.artist);
    by_.addEventListener("click", ev => { const who = whoAt(ev, s); if (!ev.target.dataset.who || artistOf && plain(who) === artistOf.key) return; ev.stopPropagation(); openArtist(who); });
    t.append(el("div", "name", s.title), by_);
    r.append(n, go, art(s, "a-small"), t, linkAlbum(el("div", "a-al"), s), el("div", "a-x", extraWords || ""), heart(s), el("div", "len", s.seconds ? clock(s.seconds) : ""),
      button("dots", "dots", "More for " + s.title, ev => { ev.stopPropagation(); menu(songItems(s), ev.currentTarget); }));
    const run = () => { if (now && now.file === s.file) toggle(); else start(list, i); };
    r.addEventListener("click", run);
    r.addEventListener("keydown", ev => { if (ev.target === r && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); run(); } });
    window.MD.right(r, () => songItems(s));
    return r;
  }
  // a release (or music video) as a card
  function card(pic, name, sub, run, right, cover) {
    const c = el("div", "a-card");
    c.tabIndex = 0; c.setAttribute("role", "button"); c.setAttribute("aria-label", name + (sub ? ", " + sub : ""));
    c.title = name + (sub ? "\n" + sub : "");
    if (cover) {
      const a = el("div", "art"); a.appendChild(icon("note"));
      const img = el("img"); img.alt = ""; img.loading = "lazy"; img.referrerPolicy = "no-referrer"; img.src = cover;
      img.addEventListener("error", () => img.remove());
      a.appendChild(img); c.appendChild(a);
    } else c.appendChild(art(pic));
    c.append(el("div", "name", name), el("div", "by", sub));
    if (run) {
      c.addEventListener("click", ev => { if (!ev.target.closest("button")) run(); });
      c.addEventListener("keydown", ev => { if (ev.target === c && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); run(); } });
    }
    if (right) window.MD.right(c, right);
    return c;
  }
  function section(title, more) {
    const s = el("section", "a-sec"), h = el("div", "a-head");
    h.appendChild(el("h3", "", title));
    if (more) h.appendChild(more);
    s.appendChild(h);
    return s;
  }

  function drawArtist() {
    shown = []; items.forEach(e => e.remove()); items = new Map(); box.hidden = true;
    artistBox.hidden = false;
    const mine = artistSongs(), guest = guestSongs(), key = artistOf.key;
    const parts = [];

    // their releases, from your files
    const sets = new Map(), loose = [];
    mine.forEach(s => {
      if (s.kind === "Unreleased" || s.kind === "Mixes") return;              // listed on their own below
      if (!s.album && s.kind !== "Singles") { loose.push(s); return; }      // no album: listed as songs below
      const name = s.album || s.title, k = plain(name);
      if (!sets.has(k)) sets.set(k, { name, by: artistOf.name, album: true, key: plain(s.home || s.who) + "|" + k, songs: [], from: artistOf,
        of: x => plain(x.who) === key && plain(x.album || x.title) === k });
      sets.get(k).songs.push(s);
    });
    const releases = [...sets.values()];
    releases.forEach(g => {
      const k = {}; g.songs.forEach(s => { k[s.kind] = (k[s.kind] || 0) + 1; });
      g.kind = Object.keys(k).sort((a, b) => k[b] - k[a])[0] || "";
      g.year = Math.max(0, ...g.songs.map(yearOf));
      g.pic = g.songs.find(s => s.flags & 1);
    });
    releases.sort((a, b) => b.year - a.year || order(a.name, b.name));
    const howMany = kind => releases.filter(g => g.kind === kind).length;

    // the top of the page
    const hero = el("div", "a-hero");
    const pic = art(mine.find(s => s.flags & 1) || guest.find(s => s.flags & 1), "a-pic");
    const words = el("div", "a-words");
    const videos = mine.filter(s => s.video), mixed = mine.filter(s => s.kind === "Mixes").sort((a, b) => order(a.title, b.title));
    const line = [plural(mine.length, "song"), howMany("Albums") && plural(howMany("Albums"), "album"), howMany("EPs") && plural(howMany("EPs"), "EP"),
      howMany("Singles") && plural(howMany("Singles"), "single"), mixed.length && plural(mixed.length, "mix", "mixes"), videos.length && plural(videos.length, "music video")].filter(Boolean).join(" · ");
    const acts = el("div", "a-acts");
    const all = () => [...mine].sort((a, b) => yearOf(b) - yearOf(a) || TRACKS(a, b));
    acts.append(
      smallBtn("main", "play", "Play", () => { const l = all(); if (l.length) start(l, 0); }),
      smallBtn("", "shuffle", "Shuffle", () => { const l = all(); if (!l.length) return; shuffle = true; keep("shuffle", "1"); start(l, Math.floor(Math.random() * l.length)); }),
      smallBtn("", "spark", "Everything they've released", () => { const c = artistBox.querySelector(".a-cat:not(.a-fresh)"); if (c) c.scrollIntoView({ behavior: "smooth", block: "start" }); }),
      button("round-btn", "dots", "More for " + artistOf.name, ev => menu(artistMenu(mine), ev.currentTarget)));
    words.append(el("p", "a-eyebrow", "Artist"), el("h2", "a-name", artistOf.name), el("p", "a-line", mine.length ? line : "None of their own songs are in your library, only ones they're on."), acts);
    hero.append(pic, words);
    if (window.MD.faces) window.MD.faces.dress(hero, pic, artistOf.name);          // your own picture and banner, if you chose them
    window.MD.right(hero, () => artistMenu(mine));
    parts.push(hero);

    // what's new from them, when you ask
    if (window.MD.artistNews) parts.push(window.MD.artistNews(artistOf.name, section));

    // Popular: what you play most, or their newest songs
    if (mine.length) {
      const played = mine.filter(s => playCounts[s.file]).sort((a, b) => playCounts[b.file] - playCounts[a.file]);
      const rest = mine.filter(s => !playCounts[s.file]).sort((a, b) => yearOf(b) - yearOf(a) || TRACKS(a, b));
      const top = [...played, ...rest].slice(0, popularMore ? 10 : 5);
      const more = mine.length > 5 ? smallBtn("quiet", "", popularMore ? "Show less" : "Show more", () => { popularMore = !popularMore; drawArtist(); }) : null;
      const sec = section(played.length ? "Popular with you" : "Their newest songs", more);
      const list = el("div", "a-tracks");
      top.forEach((s, i) => list.appendChild(trackRow(s, i, top, playCounts[s.file] ? plural(playCounts[s.file], "play") : "")));
      const allSongs = smallBtn("quiet", "list", "See all " + plural(mine.length, "song"), () => {
        artistTop = artistBox.scrollTop;
        inside = { name: artistOf.name, by: artistOf.name, songs: mine, from: artistOf, key: "artist|" + key, of: x => plain(x.who) === key };
        box.scrollTop = 0; pick();
      });
      allSongs.dataset.opens = "";
      sec.append(list, allSongs);
      parts.push(sec);
    }

    // their albums, EPs and singles
    ["Albums", "EPs", "Singles", ""].forEach(kind => {
      const these = releases.filter(g => g.kind === kind);
      if (!these.length) return;
      const sec = section(SECTION_NAMES[kind]), row = el("div", "a-cards");
      these.forEach(g => {
        g.sub = [g.year || "", ONE_KIND[g.kind] || "", plural(g.songs.length, "song")].filter(Boolean).join(" · ");
        const c = card(g.pic, g.name, g.sub, () => { artistTop = artistBox.scrollTop; inside = g; box.scrollTop = 0; pick(); }, () => setItems(g));
        c.dataset.opens = ""; c.dataset.file = "group " + g.key;
        row.appendChild(c);
      });
      sec.appendChild(row);
      parts.push(sec);
    });

    // songs that aren't on any release
    if (loose.length) {
      const sec = section(releases.length ? "Songs without an album" : "Their songs"), list = el("div", "a-tracks"), sorted = [...loose].sort((a, b) => order(a.title, b.title));
      sorted.slice(0, 50).forEach((s, i) => list.appendChild(trackRow(s, i, sorted)));
      sec.appendChild(list);
      if (sorted.length > 50) sec.appendChild(el("p", "grey a-note", "And " + plural(sorted.length - 50, "more song") + ". Click See all above to see them all."));
      parts.push(sec);
    }

    if (mixed.length) {
      const sec = section("Mixes"), list = el("div", "a-tracks");
      mixed.slice(0, 50).forEach((s, i) => list.appendChild(trackRow(s, i, mixed)));
      sec.appendChild(list);
      if (mixed.length > 50) sec.appendChild(el("p", "grey a-note", "And " + plural(mixed.length - 50, "more mix", "more mixes") + "."));
      parts.push(sec);
    }

    const unreleased = mine.filter(s => s.kind === "Unreleased").sort((a, b) => order(a.title, b.title));
    if (unreleased.length) {
      const sec = section("Unreleased"), list = el("div", "a-tracks");
      unreleased.slice(0, 50).forEach((s, i) => list.appendChild(trackRow(s, i, unreleased)));
      sec.appendChild(list);
      parts.push(sec);
    }

    // music videos
    if (videos.length) {
      const sec = section("Music videos"), row = el("div", "a-cards wide");
      videos.slice(0, 24).forEach(s => row.appendChild(card(s, s.title, s.album || "", () => watchVideo(s), () => songItems(s))));
      sec.appendChild(row);
      parts.push(sec);
    }

    // songs of other artists they're on
    if (guest.length) {
      const sec = section("Appears on"), list = el("div", "a-tracks");
      guest.slice(0, 10).forEach((s, i) => list.appendChild(trackRow(s, i, guest)));
      sec.appendChild(list);
      if (guest.length > 10) sec.appendChild(el("p", "grey a-note", "And " + plural(guest.length - 10, "more song") + ". Search for “" + artistOf.name + "” in Songs to see them all."));
      parts.push(sec);
    }

    // everything they've released, from Spotify
    const cat = section("Everything they've released");
    cat.classList.add("a-cat");
    cat.appendChild(el("div", "a-cat-body"));
    parts.push(cat);

    artistBox.replaceChildren(...parts);
    drawCatalog(true);
    showPics(artistBox);
    artistHeight();
    marks();
  }

  function artistMenu(mine) {
    const x = extra(), free = mine.filter(s => !(s.flags & 4));
    return [
      mine.length && { icon: "play", words: "Play all their songs", run: () => start([...mine].sort(TRACKS), 0) },
      mine.length && now && { icon: "next", words: "Play them next", run: () => after([...mine].sort(TRACKS)) },
      "-",
      x && free.length && { icon: "pen", words: "Edit details of all " + free.length + "…", run: () => x.details(free) },
      window.MD.artistNews && { icon: "bell", words: "Check for new releases", run: () => window.MD.artistNews.check(artistOf.name) },
      { icon: "down", words: "Find missing songs in Organize", run: () => window.MD.checkArtist(artistOf.name) },
      window.MD.faces && { icon: "pic", words: "Change their picture or banner…", run: () => window.MD.faces.edit(artistOf.name) },
      x && mine.length && { icon: "lines", words: "Save as a playlist…", run: () => x.saveList(mine, artistOf.name) },
      "-",
      mine.length && { icon: "folder", words: "Open their folder", run: () => show(mine[0].file.split("/").slice(0, Math.max(1, mine[0].file.split("/").indexOf(mine[0].file.split("/").find(p => TYPE_RE.test(p))))).join("/")) },
      { icon: "back", words: "Back to your music", run: () => { artistOf = null; pick(); } }
    ];
  }

  // The whole catalog comes from Spotify through the same check as Organize > Incomplete releases.
  function catalogState() { const s = window.MD.state(); return s && s.catalog || null; }
  function catalogWatch() {
    const c = catalogState();
    const sig = c ? [c.status, c.run, c.step, c.error, c.artist && c.artist.name].join("|") : "";
    if (sig !== catalogSig) drawCatalog();
  }
  function drawCatalog(rebuilt) {
    const at = artistBox.querySelector(".a-cat-body");
    if (!at || !artistOf) return;
    const c = catalogState(), key = artistOf.key;
    const sig = c ? [c.status, c.run, c.step, c.error, c.artist && c.artist.name].join("|") : "";
    if (!rebuilt && sig === catalogSig) return;
    catalogSig = sig;
    const ours = c && c.artist && c.artist.name && plain(c.artist.name) === key;
    const asked = catalogFor === key;
    const kids = [];
    if (!c) kids.push(el("p", "grey", "This shows when the app is running."));
    else if (c.status === "running" && (asked || ours)) kids.push(el("p", "a-wait", c.step || "Asking Spotify…"));
    else if (c.status === "error" && asked) kids.push(el("p", "grey", c.error), askButton("Try again"));
    else if (c.status === "done" && ours) {
      const want = key + "|" + c.run;
      if (catalogRows && catalogRows.for === want) kids.push(...catalogView(catalogRows.rows, c));
      else {
        kids.push(el("p", "a-wait", "Reading their releases…"));
        post("/api/catalog/list", { which: "all" }).then(r => { catalogRows = { for: want, rows: r.rows || [] }; catalogSig = ""; drawCatalog(); }).catch(() => {});
      }
    } else {
      if (c.status === "running") kids.push(el("p", "grey", "It's checking " + (c.artist && c.artist.name || "another artist") + " right now. Try again when that's done."));
      else kids.push(el("p", "grey", "See every album, EP and single " + artistOf.name + " has on Spotify, and which ones you already have. You can download the ones you're missing."), askButton("Check Spotify"));
    }
    at.replaceChildren(...kids);
  }
  function askButton(words) {
    return smallBtn("main", "look", words, () => {
      catalogFor = artistOf.key; catalogRows = null;
      post("/api/catalog/start", { who: artistOf.name, kinds: ["Albums", "EPs", "Singles"] }).then(r => { if (!r.ok) toast(r.message); catalogSig = ""; drawCatalog(); }).catch(lost);
    });
  }
  function catalogView(rows, c) {
    const out = [];
    const missing = rows.filter(r => r.have < r.total), songsMissing = missing.reduce((n, r) => n + r.missing.length, 0);
    const line = el("div", "a-cat-line");
    line.append(el("p", "grey", plural(rows.length, "release") + " on Spotify. You have " + (rows.length - missing.length) + " complete" +
      (missing.length ? ", " + missing.length + " not complete or not on this PC" : "") + "." + (c.note ? " " + c.note : "")));
    if (songsMissing) line.appendChild(smallBtn("main", "down", "Get everything missing (" + plural(songsMissing, "song") + ")", () =>
      sure("Download " + plural(songsMissing, "song") + "?", "They're added to your download list, the same way as pasting their links.", "Download")
        .then(yes => { if (yes) getReleases(missing.map(r => r.id)); })));
    line.appendChild(smallBtn("quiet", "again", "Check again", () => { catalogFor = artistOf.key; post("/api/catalog/start", { who: artistOf.name, kinds: ["Albums", "EPs", "Singles"] }).then(r => { if (!r.ok) toast(r.message); }).catch(lost); }));
    out.push(line);
    ["Albums", "EPs", "Singles"].forEach(kind => {
      const these = rows.filter(r => r.kind === kind).sort((a, b) => String(b.year).localeCompare(String(a.year)) || order(a.name, b.name));
      if (!these.length) return;
      out.push(el("h4", "a-sub", SECTION_NAMES[kind] === "Singles and songs" ? "Singles" : SECTION_NAMES[kind]));
      const row = el("div", "a-cards");
      these.forEach(r => {
        const done = r.have >= r.total;
        const k = card(null, r.name, [r.year, ONE_KIND[r.kind]].filter(Boolean).join(" · "), null, null, r.cover);
        const badge = el("span", "a-badge " + (done ? "have" : r.have ? "some" : "none"), done ? "In your library" : r.have ? r.have + " of " + r.total + " songs" : "Not on this PC");
        k.appendChild(badge);
        if (!done) {
          const get = smallBtn("quiet small", "down", r.have ? "Get the other " + r.missing.length : "Get it", () => getReleases([r.id]));
          get.title = r.missing.slice(0, 12).join(", ");
          k.appendChild(get);
        }
        if (done) {
          const g = sets_for(r.name);
          if (g) { k.addEventListener("click", ev => { if (!ev.target.closest("button")) { artistTop = artistBox.scrollTop; inside = g; box.scrollTop = 0; pick(); } }); k.classList.add("can"); k.dataset.opens = ""; }
        }
        row.appendChild(k);
      });
      out.push(row);
    });
    return out;
  }
  function sets_for(name) {                     // the release of yours with this name, to open it
    const k = plain(name), key = artistOf.key, these = songs.filter(s => plain(s.who) === key && plain(s.album || s.title) === k);
    return these.length ? { name, by: artistOf.name, album: true, key: key + "|" + k, songs: these, from: artistOf, of: x => plain(x.who) === key && plain(x.album || x.title) === k } : null;
  }
  function getReleases(ids) {
    post("/api/catalog/download", { ids }).then(r => toast(r.ok ? r.message || "They're on your download list." : r.message)).catch(lost);
  }
  addEventListener("resize", artistHeight);
  // Something above it or the player came, went or grew: an album's heading that's on its way out, say. Then there's another height for it.
  const again = () => { artistHeight(); redraw(); };
  const around = new ResizeObserver(again);
  [...page.children].forEach(e => { if (e !== artistBox && e !== box) around.observe(e); });
  around.observe($("player"));
  document.addEventListener("md-page", again);

  // ---- The right-click menu ------------------------------------------------------------
  // index.html keeps what each thing's menu holds (MD.right); anything without one gets the page's own.
  const extra = () => { const s = window.MD.state(); return s && s.more && window.MD.extra || null; };   // more.js, when the app can do it
  let open = null;
  const closer = () => { const b = el("button", "leave", "Cancel"); b.type = "button"; b.addEventListener("click", closeMenu); return b; };
  function closeMenu() { if (open) { const back = open.back; open.box.remove(); open = null; if (back && back.isConnected) back.focus({ preventScroll: true }); } }
  let lastAt = { from: null, x: 0, y: 0 };      // where the last menu opened, so a second step opens in the same spot
  /** items: { icon, words, run, sub } or "-" for a line. sub: it opens another menu */
  function menu(items, from, x, y, title) {
    closeMenu();
    lastAt = { from, x, y };
    items = items.filter(it => it && !(window.ON_PHONE && (it.icon === "folder" || /\bfolder\b/i.test(it.words)) && /^(Show|Open)/.test(it.words)));   // a folder would open on the PC
    while (items[0] === "-") items.shift();
    while (items[items.length - 1] === "-") items.pop();
    items = items.filter((it, i) => it !== "-" || items[i - 1] !== "-");
    if (!items.length) return;
    const m = el("div", "menu");
    m.setAttribute("role", "menu");
    if (title) m.appendChild(el("p", "menu-top", title));
    items.forEach(it => {
      if (it === "-") { m.appendChild(el("hr")); return; }
      const b = el("button"); b.type = "button"; b.setAttribute("role", "menuitem");
      b.append(icon(it.icon), el("span", "", it.words));
      if (it.sub) { b.classList.add("has-sub"); b.setAttribute("aria-haspopup", "menu"); b.append(el("span", "menu-sub", "›")); }
      b.addEventListener("click", () => { closeMenu(); it.run(); });
      m.appendChild(b);
    });
    (document.querySelector("dialog[open]") || body).appendChild(m);
    if (window.ON_PHONE) m.appendChild(el("hr")), m.appendChild(closer());
    if (from) { const r = from.getBoundingClientRect(); x = r.right - m.offsetWidth; y = r.bottom + 4; }
    m.style.left = Math.max(8, Math.min(x, innerWidth - m.offsetWidth - 8)) + "px";
    m.style.top = Math.max(8, Math.min(y, innerHeight - m.offsetHeight - 8)) + "px";
    const at = m.getBoundingClientRect();       // it grows out of the spot you clicked
    m.style.transformOrigin = (from ? at.width : Math.max(0, x - at.left)) + "px " + Math.max(0, Math.min(at.height, y - at.top)) + "px";
    open = { box: m, back: from };
    const all = [...m.querySelectorAll("button")];
    all[0].focus({ preventScroll: true });
    m.addEventListener("keydown", ev => {
      const i = all.indexOf(document.activeElement);
      if (ev.key === "ArrowDown" || ev.key === "ArrowUp") { ev.preventDefault(); all[(i + (ev.key === "ArrowDown" ? 1 : all.length - 1)) % all.length].focus(); }
      if (ev.key === "Escape" || ev.key === "Tab") { ev.preventDefault(); ev.stopPropagation(); closeMenu(); }
    });
    m.addEventListener("contextmenu", ev => { ev.preventDefault(); ev.stopPropagation(); });
  }
  addEventListener("pointerdown", ev => { if (open && !open.box.contains(ev.target)) { open.box.remove(); open = null; } }, true);
  box.addEventListener("scroll", () => { if (open) { open.box.remove(); open = null; } }, { passive: true });
  document.addEventListener("contextmenu", ev => {
    const t = ev.target;
    if (t.closest("input:not([type=range]):not([type=checkbox]), textarea, pre, [contenteditable]") || String(getSelection())) return;   // the browser's own Copy and Paste
    let items = null, at = t;
    while (at && at !== document && !items) { const f = window.MD.rights.get(at); if (f) items = f(t); at = at.parentNode; }
    if (!items && t.closest("dialog, .menu")) return;
    ev.preventDefault();
    menu(items && items.length ? items : pageItems(), null, ev.clientX, ev.clientY);
  });

  const show = file => ask("/api/song/show", { file });
  const toBin = these => sure(these.length === 1 ? "Move this song to the Recycle Bin?" : "Move " + plural(these.length, "song") + " to the Recycle Bin?",
    (these.length === 1 ? "“" + these[0].title + "” leaves" : "They leave") + " your library. You can get " + (these.length === 1 ? "it" : "them") + " back from the Recycle Bin.", "Move")
    .then(yes => {
      if (!yes) return;
      if (now && these.includes(now)) { media.pause(); media.removeAttribute("src"); media.load(); }
      unchoose();
      ask("/api/song/bin", { files: these.map(s => s.file) });
    });
  const after = these => { list.splice(at + 1, 0, ...these); toast(these.length === 1 ? "“" + these[0].title + "” plays next." : plural(these.length, "song") + " play next."); drawPlayer(); };
  const copyLink = s => navigator.clipboard.writeText("https://open.spotify.com/track/" + s.spotify).then(() => toast("The Spotify link is copied."), () => toast("It couldn't be copied."));

  const extras = files => window.MD.menuExtras ? window.MD.menuExtras(files) : [];
  const later = these => { list.push(...these); toast(these.length === 1 ? "“" + these[0].title + "” is in the queue." : plural(these.length, "song") + " added to the queue."); drawPlayer(); };

  // What the right-click menu shows. The listening things come first; the tools that change files sit in their
  // own menu, Edit & organize. Settings > Right-click menu turns any of them off (kept on this PC).
  const MENU_PLAY = [["queue", "Play next and Add to queue", ""], ["video", "Watch the music video", "When the song has one."],
    ["like", "Add to Liked songs", ""], ["playlist", "Add to playlist", "Or start a new one."],
    ["similar", "Songs like this", "Finds songs in your library that sound alike."], ["artist", "Go to the artist", ""], ["album", "Go to the album", ""],
    ["studio", "Mix, split & share", "Songs that mix well, its parts, a loop or clip, a lyric card."], ["missing", "Find missing songs", "On albums and artists."], ["link", "Copy Spotify link", "When the song is matched with Spotify."]];
  const MENU_TOOLS = [["tools", "Show Edit & organize", "Off hides all the tools below from the right-click menu. The Organize page still has them."],
    ["fix", "Fix or check this song", ""], ["edit", "Edit details", "And Edit this album, Move to another release."], ["swap", "Swap for another version", ""],
    ["getvideo", "Choose or get the music video", ""], ["check", "What is this? and Review later", ""],
    ["folder", "Show in folder", ""], ["bin", "Move to Recycle Bin", ""]];
  const shows = k => kept("menu-" + k, "1") !== "0";
  const real = items => items.some(it => it && it !== "-");
  /** Another menu in the same spot, with Back to the one before. */
  function subMenu(title, make, back) {
    const { from, x, y } = lastAt;
    menu([back && { icon: "back", words: "Back", run: () => menu(back(), from, x, y) }, back && "-", ...make()], from, x, y, title);
  }
  const toolsItem = (make, back) => shows("tools") && real(make()) ? ["-", { icon: "wand", words: "Edit & organize", sub: true, run: () => subMenu("Edit & organize", make, back) }] : [];
  function likeItem(files) {
    const M = window.MD;
    if (!shows("like") || !M.setLike || !M.liked || !files.length || (M.likeOn && !M.likeOn())) return null;
    const L = M.liked(), all = files.every(f => L.has(f)), one = files.length === 1;
    return { icon: "heart", words: all ? (one ? "Remove from Liked songs" : "Remove these from Liked songs") : (one ? "Add to Liked songs" : "Add these to Liked songs"), run: () => M.setLike(files, !all) };
  }
  function listItem(these, name, back) {
    const x = extra();
    if (!shows("playlist") || !x) return null;
    const make = () => window.MD.playlistChoices ? window.MD.playlistChoices(these, name) : [{ icon: "lines", words: "New playlist…", run: () => x.saveList(these, name) }];
    if (window.MD.playlistsFresh) window.MD.playlistsFresh();
    return { icon: "lines", words: "Add to playlist", sub: true, run: () => subMenu("Add to playlist", make, back) };
  }
  const queueItems = (these, one) => shows("queue") && now ? [
    { icon: "next", words: one ? "Play next" : "Play them next", run: () => after(these) },
    { icon: "queue", words: one ? "Add to queue" : "Add them to the queue", run: () => later(these) }] : [];

  function songItems(s) {
    if (chosen.size > 1 && chosen.has(s.file)) return manyItems(songs.filter(x => chosen.has(x.file)));
    const x = extra(), playing = now && now.file === s.file, back = () => songItems(s);
    return [
      !playing && { icon: "play", words: "Play", run: () => start(shown.includes(s) ? shown : [s], Math.max(0, shown.indexOf(s))) },
      ...(playing ? [] : queueItems([s], true)),
      shows("video") && s.video && { icon: "film", words: "Watch the music video", run: () => watchVideo(s) },
      "-",
      likeItem([s.file]),
      listItem([s], "", back),
      shows("similar") && x && { icon: "note", words: "Songs like this", run: () => x.like(s) },
      "-",
      shows("artist") && s.who && !(artistOf && !inside && plain(s.who) === artistOf.key) && { icon: "person", words: "Go to " + s.who, run: () => openArtist(s.who) },
      shows("album") && s.who && s.album && !(inside && inside.album && inside.songs.some(x => x.file === s.file)) && { icon: "disc", words: albumWords(s), run: () => openAlbum(s) },
      shows("link") && s.spotify && { icon: "paste", words: "Copy Spotify link", run: () => copyLink(s) },
      ...(shows("studio") && window.MD.studio ? ["-", { icon: "wave", words: "Mix, split & share", sub: true, run: () => subMenu("Mix, split & share", () => window.MD.studio.items(s), back) }] : []),
      ...toolsItem(() => songTools(s), back)
    ];
  }
  function songTools(s) {
    const x = extra(), free = !(s.flags & 4);
    return [
      shows("fix") && x && window.MD.songTasks && { icon: "wand", words: "Fix or check this song…", run: () => window.MD.songTasks(s) },
      shows("edit") && free && (x ? { icon: "pen", words: "Edit…", run: () => x.edit(s) } : { icon: "pen", words: "Edit details…", run: () => edit(s) }),
      shows("edit") && free && window.MD.covers && { icon: "pic", words: "Design a cover…", run: () => window.MD.covers.forSongs([s]) },
      shows("swap") && free && x && { icon: "repeat", words: "Swap for another version…", run: () => x.swap(s) },
      shows("getvideo") && (x ? { icon: "film", words: "Choose the music video…", run: () => x.videos(s) } : !s.video && { icon: "film", words: "Get the music video", run: () => getVideo(s) }),
      ...(shows("check") ? extras([s.file]) : []),
      "-",
      shows("folder") && { icon: "folder", words: "Show in folder", run: () => show(s.file) },
      shows("bin") && free && { icon: "bin", words: "Move to Recycle Bin…", run: () => toBin([s]) }
    ];
  }
  function manyItems(these) {
    const x = extra(), free = these.filter(s => !(s.flags & 4)), back = () => manyItems(these);
    return [
      { icon: "play", words: "Play these " + these.length, run: () => start(these, 0) },
      ...queueItems(these, false),
      "-",
      likeItem(these.map(s => s.file)),
      listItem(these, "", back),
      ...toolsItem(() => [
        shows("edit") && x && free.length && { icon: "pen", words: "Edit details of all " + free.length + "…", run: () => x.details(free) },
        shows("edit") && x && free.length && { icon: "folder", words: "Move to another release…", run: () => x.move(free) },
        shows("edit") && x && x.toMixes && free.length && { icon: "wave", words: "They're mixes…", run: () => x.toMixes(free) },
        ...(shows("check") ? extras(these.map(s => s.file)) : []),
        "-",
        shows("bin") && free.length && { icon: "bin", words: "Move to Recycle Bin…", run: () => toBin(free) }
      ], back),
      "-",
      { icon: "cross", words: "Let go of them", run: unchoose }
    ];
  }
  function setItems(g) {                       // an album or an artist
    const x = extra(), these = [...g.songs].sort(TRACKS), album = !!g.album, free = these.filter(s => !(s.flags & 4)), who = album ? these[0].who : g.name;
    const parts = these[0].file.split("/"), folder = (album ? parts.slice(0, -1) : parts.slice(0, Math.min(parts[0][0] === "*" ? 2 : 1, parts.length - 1))).join("/"), back = () => setItems(g);
    return [
      { icon: "play", words: "Play", run: () => start(these, 0) },
      { icon: "shuffle", words: "Shuffle", run: () => { shuffle = true; keep("shuffle", "1"); start(these, Math.floor(Math.random() * these.length)); } },
      ...queueItems(these, true),
      "-",
      likeItem(these.map(s => s.file)),
      listItem(these, g.name, back),
      shows("artist") && who && !(artistOf && !inside && plain(who) === artistOf.key) && { icon: "person", words: album ? "Go to " + who : "Open the artist's page", run: () => openArtist(who) },
      !album && window.MD.artistNews && { icon: "bell", words: "Check for new releases", run: () => { openArtist(who); window.MD.artistNews.check(who); } },
      shows("missing") && { icon: "down", words: "Find missing songs", run: () => window.MD.checkArtist(who || g.by) },
      ...toolsItem(() => [
        shows("edit") && x && free.length && { icon: "pen", words: album ? "Edit this album…" : "Edit details of all " + free.length + "…", run: () => x.details(free, album ? g.name : "") },
        shows("edit") && album && free.length && window.MD.covers && { icon: "pic", words: "Design a cover…", run: () => window.MD.covers.forSongs(free, g.name, who || g.by) },
        shows("edit") && x && album && free.length && { icon: "folder", words: "Move to another release…", run: () => x.move(free) },
        "-",
        shows("folder") && folder && { icon: "folder", words: "Open folder", run: () => show(folder) },
        shows("bin") && free.length && { icon: "bin", words: "Move to Recycle Bin…", run: () => toBin(free) }
      ], back)
    ];
  }
  /** What can be done with any file in the library, wherever it's listed. */
  function fileItems(file) {
    const s = byFile.get(file), x = extra(), folder = file.split("/").slice(0, -1).join("/");
    if (s) return songItems(s);
    return [
      x && /\.(mp3|m4a|flac|ogg|opus|wav|aac)$/i.test(file) && { icon: "play", words: "Play", run: () => x.playFile(file) },
      ...(/\.(mp3|m4a|flac|ogg|opus|wav|aac|mp4|m4v|webm|mov|mkv)$/i.test(file) ? extras([file]) : []),
      { icon: "folder", words: "Show in folder", run: () => x ? x.folder(file) : show(file) },
      x && folder && { icon: "folder", words: "Open its folder", run: () => x.folder(folder) },
      { icon: "paste", words: "Copy its name", run: () => navigator.clipboard.writeText(file.split("/").pop()).then(() => toast("Copied."), () => {}) }
    ];
  }
  function pageItems() {                       // a right-click on nothing in particular
    const here = body.dataset.page, x = extra();
    return [
      now && { icon: media.paused ? "play" : "pause", words: media.paused ? "Play" : "Pause", run: toggle },
      now && { icon: "next", words: "Next song", run: () => step(1) },
      "-",
      here === "library" && { icon: "again", words: "Refresh", run: () => load(true) },
      here === "library" && (inside || artistOf) && { icon: "back", words: "Back", run: () => $("libBack").click() },
      x && { icon: "check", words: "How healthy is my library?", run: () => goTo("health") },
      here !== "library" && { icon: "note", words: "Go to my library", run: () => goTo("library") },
      { icon: "folder", words: "Open my music folder", run: () => post("/api/open-folder").then(r => { if (!r.ok) toast(r.message); }).catch(lost) },
      { icon: document.documentElement.dataset.theme === "dark" ? "sun" : "moon", words: "Switch colours", run: () => $("themeBtn").click() }
    ];
  }
  /** The music video on a phone: the phone's own video player, and then back to the song. */
  function phoneVideo(s) {
    const d = el("dialog", "phone-video"), v = el("video"), x = button("round-btn", "cross", "Close", () => d.close()), going = now === s && !media.paused, spot = now === s ? media.currentTime : 0;
    v.controls = v.autoplay = v.playsInline = true; v.src = address("file", s.video);
    v.addEventListener("loadedmetadata", () => { if (spot && spot < v.duration - 2) v.currentTime = spot; }, { once: true });
    v.addEventListener("error", () => { if (d.open) { d.close(); toast("This phone can't play that music video."); } });
    v.addEventListener("ended", () => d.close());
    d.append(x, v); body.appendChild(d); media.pause(); d.showModal();
    d.addEventListener("close", () => {
      const at = v.currentTime; v.pause(); v.removeAttribute("src"); v.load(); d.remove();
      if (now === s && going) { if (at && at < (media.duration || 0) - 2) media.currentTime = at; media.play().catch(() => {}); }
    });
  }
  function watchVideo(s) { if (window.ON_PHONE) { if (s.video) phoneVideo(s); return; } wantVideo = true; keep("video", "1"); size_ = "big"; start([s], 0); }

  function edit(s) {
    const d = el("dialog"), form = el("form"), two = el("div", "two"), inputs = {};
    d.id = "editSong";
    form.method = "dialog";
    form.appendChild(el("h2", "", "Edit details"));
    [["title", "Title"], ["artist", "Artist"], ["album", "Album"], ["year", "Year"], ["genre", "Genre"]].forEach(([k, words]) => {
      const l = el("label", "", words), i = el("input", "wide");
      i.type = "text"; i.value = s[k] || ""; inputs[k] = i; l.appendChild(i); form.appendChild(l);
    });
    const no = el("button", "btn", "Cancel"), yes = el("button", "btn main", "Save");
    no.type = "button"; yes.type = "submit";
    no.addEventListener("click", () => d.close());
    two.append(no, yes); form.appendChild(two); d.appendChild(form); body.appendChild(d);
    d.addEventListener("close", () => d.remove());
    form.addEventListener("submit", () => {
      const tags = {};
      Object.keys(inputs).forEach(k => { const v = inputs[k].value.trim(); if (v !== String(s[k] || "")) tags[k] = v; });
      if (Object.keys(tags).length) post("/api/song/edit", { file: s.file, tags })
        .then(r => toast(r.ok ? "Saved. You can undo it under Organize, Clean up." : r.message)).catch(lost);
    });
    d.showModal();
  }

  // ---- The player --------------------------------------------------------------------------
  // One player for both: the same spot in the song carries over between audio and music video.
  // On a phone the sound has its own player, so it goes on with the screen off; videos open on their own.
  const media = window.ON_PHONE ? el("audio") : $("film"), bar = $("player"), stage = $("stage");
  let list = [], at = -1, now = null, film = false, size_ = "", problems = 0;
  let wantVideo = kept("video", "") === "1", shuffle = kept("shuffle", "") === "1", repeat = kept("repeat", "off");
  let mixed = [], broken = new Set(), hoping = "";
  // the volume you set; Even volume and fading in and out turn it down from there
  let userVol = Math.min(1, Math.max(0, +kept("volume", "1"))), gainNow = 1, fadeNow = 1, away = null;          // away: the sound is on another device (casting.js), so it's silent here
  const applyVol = () => { media.volume = away ? 0 : Math.min(1, Math.max(0, userVol * gainNow * fadeNow)); };
  applyVol();

  function start(these, i) {
    list = these.filter(s => !s.songs); at = Math.max(0, i); mixed = [];
    size_ = size_ === "big" ? "big" : wantVideo ? "mini" : size_;
    play(list[at]);
  }
  function play(s, from, paused) {
    if (!s) return;
    const other = !now || now.file !== s.file;
    if (window.ON_PHONE && other) wantVideo = false;
    now = s; film = !window.ON_PHONE && wantVideo && !!s.video && !broken.has(s.video);
    body.classList.add("playing"); bar.hidden = false;
    media.src = address("file", film ? s.video : s.file);
    media.onloadedmetadata = () => { if (from) media.currentTime = Math.max(0, Math.min(from, media.duration - 1)); };
    if (!paused) { const p = media.play(); if (p) p.catch(() => drawPlayer()); }
    if (other) newSong();
    else wordsShown();
    drawPlayer(); marks(); redraw();
  }
  function toggle() {
    if (!now) return;
    if (media.error || !media.currentSrc) play(now);
    else if (media.paused) media.play().catch(() => { /* drawn by its events */ });
    else media.pause();
  }
  /** Which song comes next by itself, or -1. With shuffle it's drawn here once, and step() keeps to it. */
  let drawn = null;
  function nextAt() {
    if (repeat === "one" || !list.length) return -1;
    if (shuffle) {
      if (drawn && drawn.list === list && drawn.from === at && drawn.past === mixed.length && drawn.long === list.length) return drawn.to;
      const left = list.map((_, i) => i).filter(i => i !== at && !mixed.includes(i));
      if (!left.length) return -1;
      drawn = { list, from: at, past: mixed.length, long: list.length, to: left[Math.floor(Math.random() * left.length)] };
      return drawn.to;
    }
    return at + 1 < list.length ? at + 1 : repeat === "all" && list.length > 1 ? 0 : -1;
  }
  function step(by, itself) {
    if (!list.length) return;
    if (by < 0 && media.currentTime > 4) { media.currentTime = 0; return; }
    if (itself && repeat === "one") { media.currentTime = 0; media.play(); return; }
    if (shuffle && by > 0) {
      const soon = nextAt();
      mixed.push(at);
      const left = list.map((_, i) => i).filter(i => !mixed.includes(i));
      if (!left.length) { mixed = []; if (itself && repeat === "off") return drawPlayer(); }
      at = left.includes(soon) ? soon : left.length ? left[Math.floor(Math.random() * left.length)] : Math.floor(Math.random() * list.length);
    } else if (shuffle && mixed.length) at = mixed.pop();
    else {
      if (itself && at + by >= list.length && repeat === "off") return drawPlayer();
      at = (at + by + list.length) % list.length;
    }
    play(list[at]);
  }
  function setVideo(on) {
    if (window.ON_PHONE && on && now && now.video) return phoneVideo(now);
    wantVideo = on; keep("video", on ? "1" : "");
    if (!now) return;
    hoping = "";
    const spot = media.currentTime, still = media.paused;
    if (on) { size_ = "big"; if (now.video) broken.delete(now.video); } else if (film) size_ = "";
    if ((on && !!now.video) !== film) play(now, spot, still);
    drawPlayer();
  }
  function getVideo(s) {
    if (now && now.file === s.file) hoping = s.file;
    post("/api/song/video", { file: s.file }).then(r => { if (!r.ok) toast(r.message); else toast("Looking for the music video of “" + s.title + "”…"); }).catch(lost);
  }
  function videoCame() {                       // the video you asked for has arrived
    if (hoping !== now.file) return;
    hoping = "";
    if (wantVideo) { size_ = "big"; play(now, media.currentTime, media.paused); }
  }

  media.addEventListener("ended", () => { if (window.MD.onEnded && window.MD.onEnded() === false) return drawPlayer(); step(1, true); });
  ["play", "pause", "waiting", "playing"].forEach(e => media.addEventListener(e, () => { drawPlayer(); marks(); }));
  media.addEventListener("playing", () => { problems = 0; });
  ["timeupdate", "durationchange", "seeked"].forEach(e => media.addEventListener(e, drawTime));
  media.addEventListener("error", () => {
    if (!now || !media.getAttribute("src")) return;
    if (film) { broken.add(now.video); toast("This music video can't be played here, so you're hearing the song instead."); play(now, media.currentTime); return; }
    if (!served || !window.MD.connected()) return;
    toast("“" + now.title + "” can't be played here (" + now.file.split(".").pop().toUpperCase() + ")." + (window.ON_PHONE ? "" : " Right-click it and choose Show in folder to open it in another player."));
    drawPlayer();
    if (problems++ < 3 && list.length > 1 && repeat !== "one") setTimeout(() => { if (media.error) step(1, true); }, 1500);
  });

  // What's on the bar
  const $p = {};
  (function build() {
    const keys = el("div", "keys"), cover = button("cover art", "", "Show the song big, with its words", () => { size_ = size_ === "big" ? (film ? "mini" : "") : "big"; drawPlayer(); });
    $p.shuffle = button("round-btn spare", "shuffle", "Shuffle", () => { shuffle = !shuffle; mixed = []; keep("shuffle", shuffle ? "1" : ""); drawPlayer(); });
    $p.back = button("round-btn", "prev", "Previous song", () => step(-1));
    $p.play = button("round-btn main", "play", "Play", toggle);
    $p.next = button("round-btn", "next", "Next song", () => step(1));
    $p.repeat = button("round-btn spare", "repeat", "Repeat", () => { repeat = { off: "all", all: "one", one: "off" }[repeat] || "off"; keep("repeat", repeat); drawPlayer(); });
    keys.append($p.shuffle, $p.back, $p.play, $p.next, $p.repeat);
    const mid = el("div", "now"), said = el("div", "said-now"), seek = el("div", "seek");
    $p.title = el("b"); $p.by = el("span", "link"); $p.on = el("span", "link on-album"); const who = el("span", "said-who"); who.append($p.by, $p.on); said.append($p.title, who);
    $p.on.dataset.opens = "";
    const toAlbum = ev => { if (!now || !now.who || !now.album) return; ev.stopPropagation(); if (size_ === "big") { size_ = film ? "mini" : ""; drawPlayer(); } openAlbum(now); };
    $p.on.addEventListener("click", toAlbum); $p.title.addEventListener("click", toAlbum);
    $p.by.title = "Go to the artist";
    $p.by.addEventListener("click", ev => { ev.stopPropagation(); if (!now || !now.who) return; if (size_ === "big") { size_ = film ? "mini" : ""; drawPlayer(); } openArtist(whoAt(ev, now)); });
    $p.from = el("span", "", "0:00"); $p.to = el("span", "", "0:00"); $p.seek = el("input", "line");
    $p.seek.type = "range"; $p.seek.min = 0; $p.seek.max = 1000; $p.seek.value = 0; $p.seek.setAttribute("aria-label", "Where in the song");
    seek.append($p.from, $p.seek, $p.to); mid.append(said, seek);
    const ends = el("div", "ends"), kind = el("div", "kind");
    kind.setAttribute("role", "group"); kind.setAttribute("aria-label", "Audio or music video");
    $p.audio = button("", "note", "Just the song", () => setVideo(false)); $p.audio.append("Audio");
    $p.video = button("", "film", "The music video", () => setVideo(true)); $p.video.append("Video");
    kind.append($p.audio, $p.video);
    $p.mute = button("round-btn mute", "loud", "Mute", () => { if (away) { away.muted = !away.muted; away.mute(away.muted); return drawVolume(); } media.muted = !media.muted; });
    $p.vol = el("input", "line vol"); $p.vol.type = "range"; $p.vol.min = 0; $p.vol.max = 100; $p.vol.setAttribute("aria-label", "Volume");
    $p.big = button("round-btn", "grow", "Show big", () => cover.click());
    ends.append(kind, $p.mute, $p.vol, $p.big);
    $p.cover = cover;
    $p.cover.dataset.opens = $p.big.dataset.opens = "big"; $p.by.dataset.opens = "";
    bar.append(keys, cover, mid, ends);
    let held = false;
    const spot = () => $p.seek.value / 1000 * (media.duration || 0);
    $p.seek.addEventListener("input", () => { held = true; put($p.from, clock(spot())); $p.seek.style.setProperty("--at", $p.seek.value / 10 + "%"); });
    $p.seek.addEventListener("change", () => { held = false; if (media.duration) media.currentTime = spot(); });
    $p.held = () => held;
    $p.vol.addEventListener("input", () => { const to = $p.vol.value / 100; if (away) { away.vol = to; away.muted = false; away.set(to); return drawVolume(); } media.muted = false; userVol = to; keep("volume", userVol); applyVol(); drawVolume(); });
    media.addEventListener("volumechange", drawVolume);
    const corner = el("div", "corner");
    $p.small = button("round-btn", "shrink", "Make it small", () => { size_ = size_ === "big" ? (film ? "mini" : "") : "big"; drawPlayer(); });
    $p.full = button("round-btn", "full", "Full screen", () => { if (document.fullscreenElement) document.exitFullscreen(); else $("filmBox").requestFullscreen().catch(() => toast("Full screen isn't available in this window.")); });
    $p.small.dataset.opens = "big";
    corner.append($p.full, $p.small);
    stage.appendChild(corner);
    media.addEventListener("click", toggle);
    media.addEventListener("dblclick", () => $p.full.click());
    const side = el("div", "side-now"), words = el("div");
    $p.bigArt = el("div", "art"); $p.bigTitle = el("h2"); $p.bigBy = el("p", "grey");
    words.append($p.bigTitle, $p.bigBy);
    $p.offer = el("div", "offer"); $p.sung = el("div", "sung");
    $p.offerWords = el("p"); $p.offerMeter = el("div", "meter"); $p.offerMeter.appendChild(el("i"));
    $p.offerGet = el("button", "btn main"); $p.offerGet.type = "button"; $p.offerGet.append(icon("down"), "Get the music video");
    $p.offerGet.addEventListener("click", () => { if (now) getVideo(now); });
    $p.offer.append($p.offerWords, $p.offerMeter, $p.offerGet);
    side.append($p.bigArt, words, $p.offer);
    const wordSide = el("div", "word-side");
    $p.tools = el("div", "word-tools");
    wordSide.append($p.sung, $p.tools);
    $("cardNow").append(side, wordSide);
    const flowing = el("div", "flowing");          // the cover, melting slowly behind the words
    flowing.append(el("i"), el("i"));
    stage.insertBefore(flowing, stage.firstChild);
    $p.flowing = flowing;
    $p.sung.addEventListener("wheel", ev => { if (lines.length) { ev.preventDefault(); pull(ev.deltaY); } }, { passive: false });
    let touch = null;
    $p.sung.addEventListener("touchstart", ev => { touch = ev.touches[0].clientY; }, { passive: true });
    $p.sung.addEventListener("touchmove", ev => { if (!lines.length || touch === null) return; ev.preventDefault(); pull(touch - ev.touches[0].clientY); touch = ev.touches[0].clientY; }, { passive: false });
    window.MD.right(bar, () => now ? songItems(now) : null);
    window.MD.right(stage, () => now ? songItems(now).concat(["-", { icon: "cross", words: "Close", run: () => $p.small.click() }]) : null);
    drawVolume();
  })();
  function drawVolume() {
    const v = (away ? away.muted : media.muted) ? 0 : Math.round((away ? away.vol : userVol) * 100);
    $p.vol.value = v; $p.vol.style.setProperty("--at", v + "%");
    $p.mute.replaceChildren(icon(v ? "loud" : "quiet"));
    const words = v ? "Mute" : "Sound on"; $p.mute.title = words; $p.mute.setAttribute("aria-label", words);
  }
  function drawTime() {
    const long = media.duration && isFinite(media.duration) ? media.duration : now && now.seconds || 0, t = media.currentTime || 0;
    put($p.to, clock(long));
    if (!$p.held()) {
      put($p.from, clock(t));
      $p.seek.value = long ? t / long * 1000 : 0;
      $p.seek.style.setProperty("--at", (long ? t / long * 100 : 0) + "%");
      $p.seek.setAttribute("aria-valuetext", clock(t) + " of " + clock(long));
    }
    if (media.paused) drawSung(t); else wake();
  }
  function swapPic(where, s) {
    if (where.dataset.file === s.file + s.flags) return;
    where.dataset.file = s.file + s.flags;
    where.replaceChildren(...art(s).childNodes);
    const img = where.querySelector("img");
    if (img) { img.src = img.dataset.src; img.removeAttribute("data-src"); }
  }
  let drew = "";
  let wasBig = false;
  function drawPlayer() {
    if (!now) return;
    const going = !media.paused && !media.error, l = library();
    put($p.title, now.title); putNames($p.by, now.artist); put($p.on, now.album && now.album !== now.title ? now.album : "");
    const toIt = now.album && now.who ? albumWords(now) : ""; $p.title.classList.toggle("link", !!toIt);
    if ($p.on.title !== toIt) $p.title.title = $p.on.title = toIt;
    swapPic($p.cover, now);
    const look_ = going ? "pause" : "play";
    if ($p.play.dataset.now !== look_) {
      $p.play.dataset.now = look_; $p.play.replaceChildren(icon(look_, "solid"));
      $p.play.title = going ? "Pause" : "Play"; $p.play.setAttribute("aria-label", $p.play.title);
    }
    $p.shuffle.setAttribute("aria-pressed", shuffle);
    $p.shuffle.title = shuffle ? "Shuffle is on" : "Shuffle";
    $p.repeat.setAttribute("aria-pressed", repeat !== "off");
    const r = { off: "Repeat", all: "Repeating everything", one: "Repeating this song" }[repeat] || "Repeat";
    if ($p.repeat.title !== r) { $p.repeat.title = r; $p.repeat.setAttribute("aria-label", r); $p.repeat.replaceChildren(icon(repeat === "one" ? "once" : "repeat")); }
    const onVideo = film || wantVideo && size_ === "big";      // what you're getting, not just what you'd like
    $p.audio.setAttribute("aria-pressed", !onVideo); $p.video.setAttribute("aria-pressed", onVideo);
    $p.video.classList.toggle("none", !now.video);
    $p.video.title = now.video ? "The music video" : "You don't have this music video yet";
    // the big picture
    if (size_ === "mini" && !film && !wantVideo) size_ = "";
    const seen = size_ === "big" || size_ === "mini" && film;
    if (document.fullscreenElement === $("filmBox") && !film) document.exitFullscreen();
    stage.hidden = !seen;
    if (wasBig !== (seen && size_ === "big")) { wasBig = !wasBig; moved(); }
    const cls = "stage " + (size_ === "big" ? "big" : "mini") + (film ? " film-on" : "");
    const grew = seen && size_ === "big" && !/ big/.test(drew);
    if (seen && drew !== cls) stage.className = drew = cls;
    if (!seen) drew = "";
    if (grew && !still.matches && !document.documentElement.classList.contains("moving"))      // glide.js moves it when you click
      stage.animate([{ opacity: 0, transform: "translateY(12px)" }, { opacity: 1, transform: "none" }], { duration: 260, easing: "cubic-bezier(.22,1,.36,1)" });
    body.style.overflow = seen && size_ === "big" ? "hidden" : "";
    $p.full.hidden = !film;
    const words = size_ === "big" ? (film ? "Make it small" : "Close") : "Make it big";
    if ($p.small.title !== words) { $p.small.title = words; $p.small.setAttribute("aria-label", words); $p.small.replaceChildren(icon(size_ === "big" ? (film ? "shrink" : "cross") : "grow")); }
    const big = size_ === "big" ? "Show small" : "Show big";
    if ($p.big.title !== big) { $p.big.title = big; $p.big.setAttribute("aria-label", big); $p.big.replaceChildren(icon(size_ === "big" ? "shrink" : "grow")); }
    if (seen && !film) {
      swapPic($p.bigArt, now);
      put($p.bigTitle, now.title); window.ON_PHONE ? put($p.bigBy, [now.artist, now.album].filter(Boolean).join(" · ")) : putNames($p.bigBy, now.artist);
      const got = l && l.getting ? l.getting[now.file] : undefined, busy = got !== undefined;
      $p.offer.hidden = !wantVideo;
      $p.offerGet.hidden = busy; $p.offerMeter.hidden = !busy;
      put($p.offerWords, busy ? (got > 0.05 ? "Downloading the music video…" : "Looking for the music video…") :
        now.video ? "This music video can't be played here, so you're hearing the song instead." :
        told && told.file === now.file && !told.ok ? told.message : "You don't have the music video of this song yet, so you're hearing the song.");
      if (now.video) $p.offerGet.hidden = true;
      $p.offerMeter.classList.toggle("unknown", !(got > 0.05));
      $p.offerMeter.firstChild.style.transform = got > 0.05 ? "scaleX(" + Math.min(1, got) + ")" : "";
    }
    stage.classList.toggle("liquid", seen && !film && mode === "liquid");
    if (window.MD.extra && window.MD.extra.wordTools) window.MD.extra.wordTools($p.tools);
    drawTime();
    wake();
  }
  function newSong() {
    put($p.from, "0:00");
    getWords();
    const pics = $p.flowing.querySelectorAll("i");
    pics.forEach(i => { i.style.backgroundImage = now.flags & 1 ? "url(\"" + address("art", now.file) + "\")" : ""; });
    if ("mediaSession" in navigator) {
      const pic = now.flags & 1 ? [{ src: location.origin + address("art", now.file) }] : [];
      navigator.mediaSession.metadata = new MediaMetadata({ title: now.title, artist: now.artist, album: now.album, artwork: pic });
    }
  }
  if ("mediaSession" in navigator) [["play", toggle], ["pause", toggle], ["previoustrack", () => step(-1)], ["nexttrack", () => step(1)]].forEach(([k, f]) => {
    try { navigator.mediaSession.setActionHandler(k, f); } catch (e) { /* an older browser */ }
  });

  // ---- The words, lighting up as they're sung --------------------------------------------------
  // They're looked for by themselves when a song starts, and the app saves what it finds with the song. When each line and
  // word is due, and how closely they follow, is insync.js; how a word looks when it lights up is the mode. Once Lyric sync
  // is set up, the app listens to the song too (wordtimes.py), and then it's known when each word is really sung.
  const MODES = [["liquid", "Liquid"], ["fade", "Fade in"], ["slide", "Slide"], ["fill", "Fill with colour"], ["line", "One line at a time"], ["simple", "Simple"]];
  const still = matchMedia("(prefers-reduced-motion: reduce)"), insync = window.MD.insync;
  let mode = kept("words", "liquid"), wordsOf = "", lines = [], plainWords = "", sungNow = -2, drift = 0, driftTimer = 0, tops = [], flow = null, waking = 0, melt = 0;
  let timed = [], rhythm = null, shift = 0, heardIt = "", loudness = 0, asked = "";       // the lines as they came, how the song moves, by how many seconds you've moved the words, and whether the app has listened to it
  if (!MODES.some(m => m[0] === mode)) mode = "liquid";
  const HUSH = 5;                              // seconds without singing that get three dots, counting in the next line
  function getWords(search) {
    if (!served || !now || (wordsOf === now.file && !search)) return;
    const file = wordsOf = now.file;
    lines = timed = []; plainWords = ""; sungNow = -2; drift = 0; flow = null; rhythm = null; shift = 0; heardIt = asked = "";
    $p.sung.className = "sung";
    $p.sung.replaceChildren(el("p", "grey soft", "Looking for the words…"));
    post("/api/song/words", { file, find: !!search, auto: true }).then(r => { if (wordsOf === file) showWords(r); }).catch(() => { if (wordsOf === file) wordsOf = ""; });
  }
  const secs = m => +m[1] * 60 + +m[2];
  /** One line of timed words. A time inside it, <0:12.40>, belongs to the word after it. */
  function lineOf(t, raw) {
    if (!/<\d+:\d+(?:\.\d+)?>/.test(raw)) { const text = raw.trim(); return { t, text, parts: insync.split(text) }; }
    const parts = [], bits = raw.split(/<\d+:\d+(?:\.\d+)?>/), marks = [...raw.matchAll(/<(\d+):(\d+(?:\.\d+)?)>/g)].map(secs);
    let open = false, last = null;
    bits.forEach((bit, i) => {
      const at = i ? marks[i - 1] : t, words = insync.split(bit.trim()), on = open && /^\S/.test(bit);      // the rest of the word before it
      words.forEach((w, k) => { if (!k && on && parts.length) { parts[parts.length - 1].text += w.text; parts[parts.length - 1].syl += w.syl; } else parts.push(Object.assign(w, { at: k ? null : at, space: parts.length > 0 && (k ? w.space : true) })); });
      if (bit.trim()) open = /\S$/.test(bit); else last = i ? marks[i - 1] : last;
    });
    parts.forEach((w, i) => { if (w.at == null) { const j = parts.findIndex((x, n) => n > i && x.at != null), before = parts[i - 1].at, until = j < 0 ? last || before + .4 * (parts.length - i + 1) : parts[j].at; w.at = before + (until - before) / ((j < 0 ? parts.length : j) - i + 1); } });
    return { t: parts.length ? Math.min(t, parts[0].at) : t, text: parts.map(w => (w.space ? " " : "") + w.text).join(""), parts, marks: parts.length ? parts.map(w => w.at) : null, own: parts.length > 0 };
  }
  function showWords(r) {
    const re = /\[(\d+):(\d+(?:\.\d+)?)\]/g;
    timed = []; plainWords = (r.plain || "").replace(/\[[^\]]*\]/g, ""); sungNow = -2; drift = 0; flow = null;
    $p.sung.className = "sung";
    (r.synced || "").split(/\r?\n/).forEach(line => {
      const raw = line.replace(re, "");
      for (const m of line.matchAll(re)) timed.push(lineOf(secs(m), raw));
    });
    timed.sort((a, b) => a.t - b.t);
    lines = timed;
    $p.sung.scrollTop = 0;
    if (timed.length) { place(r); lay(); }
    else if (plainWords.trim()) { $p.sung.classList.add("still"); $p.sung.textContent = plainWords; }
    else {
      const none = el("div", "none"), b = el("button", "btn", "Look again"); b.type = "button";
      b.addEventListener("click", () => getWords(true));
      none.append(el("span", "grey", r.message || "There are no words saved for this song."), b);
      $p.sung.replaceChildren(none);
    }
    drawPlayer();
  }
  const own = () => timed.some(x => x.own);                          // the words came with a time for each one
  /** What the app knows from listening: for each line [start, end, [when each word starts]], or [start] when its words didn't fit. */
  function place(r) {
    const words = own() ? null : r.words;
    shift = r.shift || 0; heardIt = words ? "yes" : r.hard ? "no" : r.tried ? "once" : "";
    timed.forEach((x, i) => {
      const got = words && words[i];
      if (x.own) return;
      x.at = got ? got[0] : null;
      x.marks = got && got[2] && got[2].length === x.parts.length ? got[2] : null; x.till = x.marks ? got[1] : 0;
    });
  }
  /** It has listened to this song now: the words that are on the page go to their places. */
  function placed() {
    const file = wordsOf;
    if (!timed.length) return;
    post("/api/song/words", { file }).then(r => { if (wordsOf === file && timed.length && r.synced) { place(r); lay(); insync.told(); } }).catch(() => {});
  }
  /** The words are on the screen: ask how the song moves, and have the app listen to it. Not at once, you may be skipping through songs. */
  function learn() {
    const file = asked = wordsOf;
    rhythm = null;
    if (served) setTimeout(() => {
      if (wordsOf !== file || !timed.length) return;
      post("/api/more/words/rhythm", { file }).then(r => { if (wordsOf === file && r && (rhythm = insync.read(r))) insync.told(); }).catch(() => { /* no beat and no glow, then */ });
      if (!own() && !heardIt) listen();
    }, 1200);
  }
  /** hard: you asked for it, so it may take minutes. The song after this one is next, so that it's ready when it starts. */
  const listen = hard => post("/api/more/words/exact", { file: wordsOf, next: hard ? "" : (list[at + 1] || {}).file || "", hard: !!hard }).catch(() => ({}));
  /** Work out the times, and draw the lines when that's needed. */
  function lay() {
    const long = media.duration || now && now.seconds || 0;
    const all = timed.map(x => Object.assign({}, x, { t: (x.at == null ? x.t : x.at) + shift, till: x.till ? x.till + shift : 0, parts: x.parts.map(p => Object.assign({}, p)), marks: x.marks && x.marks.map(t => t + shift) }));
    insync.time(all, long);
    // where nobody sings for a while: three dots, that count in the next line
    const out = [];
    let over = 0;
    all.forEach((x, i) => {
      if (!x.text) { if (i + 1 < all.length && x.end - Math.max(over, x.from) >= HUSH - 1.5) return; if (x.end - x.from < 1.2) return; out.push(x); return; }
      if (x.from - over >= HUSH) out.push({ t: over + .3, from: over + .3, end: x.from, text: "", hush: true });
      out.push(x); over = x.end;
    });
    out.forEach(x => {
      if (x.text) return;
      const n = 3, each = Math.min(1, Math.max(.3, (x.end - x.from) / (n + 1)));
      x.parts = Array.from({ length: n }, (_, k) => ({ text: "", t: x.end - each * (n - k), end: x.end - each * (n - k - 1), space: k > 0 }));
    });
    for (let i = 1; i < out.length; i++) out[i].from = Math.max(out[i].from, out[i - 1].from + .05);
    const sign = out.map(x => x.text + (x.hush ? "|" : "")).join("\n"), again = !flow || flow.sign !== sign;
    lines = out;
    if (again) {
      flow = el("div", "flow"); flow.sign = sign;
      flow.append(...lines.map(x => {
        x.p = el("p", "go-to" + (x.text ? "" : " hush"));
        x.parts.forEach((w, k) => { w.el = el("span", "", w.text); w.el.style.setProperty("--k", k); x.p.append(w.space ? " " : "", w.el); });
        if (!x.text) x.p.setAttribute("aria-hidden", "true");
        return x.p;
      }));
      flow.addEventListener("click", ev => { const x = lines[[...flow.children].indexOf(ev.target.closest("p"))]; if (!x) return; media.currentTime = Math.max(0, x.from - .05); drift = 0; if (media.paused) toggle(); });
      $p.sung.replaceChildren(flow);
      tops = []; sungNow = -2;
    } else lines.forEach((x, i) => { x.p = flow.children[i]; const spans = x.p.querySelectorAll("span"); x.parts.forEach((w, k) => { w.el = spans[k]; }); });
    follow();
  }
  /** The preset says how early each line comes up, how it gets there and how the words light up. */
  function follow() {
    if (!flow) return;
    const P = insync.preset();
    lines.forEach((x, i) => {
      const before = i ? lines[i - 1] : null, soon = x.from - P.lead;
      x.up = P.by === "line" || !before ? soon : Math.max(soon, Math.min(before.end - .12, x.from - .16));      // not before the line above it has been sung
      if (before) x.up = Math.max(x.up, before.up + .05);
      x.lit = -1;
      x.parts.forEach(w => { w.el.className = ""; w.el.style.removeProperty("--p"); });
    });
    $p.sung.className = "sung timed look-" + mode + " by-" + P.by + (P.bounce ? " bounce" : "") + (P.glow ? " glow" : "");
    $p.sung.style.setProperty("--glide", P.glide + "s");
    sungNow = -2;
    if (!stage.hidden) drawSung(media.currentTime);
  }
  document.addEventListener("md-sync", () => { if (flow) follow(); });
  function wordsShown() { sungNow = -2; }
  function setMode(m) {
    mode = m; keep("words", m);
    follow();
    drawPlayer();
  }
  /** Words that come too early or too late: from now on, this song's come `by` seconds later. */
  function setShift(by) {
    if (!timed.length) return;
    shift = Math.round(Math.max(-10, Math.min(10, by)) * 100) / 100;
    lay(); insync.told();
    post("/api/more/words/shift", { file: wordsOf, by: shift, exact: heardIt === "yes" }).then(r => { if (r.ok === false) toast(r.message); }).catch(() => {});
  }
  function pull(by) {                          // look ahead or back; it returns to the singing by itself
    const most = tops.length ? tops[tops.length - 1] : 0, at = lines[sungNow] ? tops[sungNow] : 0;
    drift = Math.max(-at, Math.min(most - at, drift + by));
    clearTimeout(driftTimer);
    driftTimer = setTimeout(() => { drift = 0; settle(); }, 3500);
    flow.classList.add("pulled"); settle();
    setTimeout(() => { if (flow) flow.classList.remove("pulled"); }, 120);
  }
  function settle() {                          // put every line where it belongs; the ones further down follow a little later, like something poured
    if (!flow) return;
    tops = lines.map(x => x.p.offsetTop);
    const i = Math.max(0, sungNow), p = lines[i].p, y = $p.sung.clientHeight * (mode === "line" ? .5 : .36) - tops[i] - p.offsetHeight / 2 - drift;
    lines.forEach((x, k) => {
      const d = k - i, off = Math.abs(d);
      x.p.style.transitionDelay = mode === "simple" || drift ? "" : d > 0 && d < 9 ? d * 32 + "ms" : "";
      x.p.style.setProperty("--y", y + "px");
      x.p.style.setProperty("--off", Math.min(5, off));
      x.p.classList.toggle("now", k === sungNow);
      x.p.classList.toggle("past", k < sungNow);
      x.p.classList.toggle("far", off > 1);
    });
  }
  /** The new line ripples like water for a moment. */
  function ripple(p) {
    const wave = document.querySelector("#liquid feDisplacementMap"), noise = document.querySelector("#liquid feTurbulence");
    const started = performance.now(), mine = ++melt;
    p.style.filter = "url(#liquid)";
    (function frame(t) {
      const k = Math.min(1, (t - started) / 700);
      if (k < 1 && mine === melt && mode === "liquid") {
        wave.setAttribute("scale", (20 * Math.pow(1 - k, 2.2)).toFixed(1));
        noise.setAttribute("baseFrequency", "0.008 " + (0.02 + .03 * (1 - k)).toFixed(4));
        requestAnimationFrame(frame);
      } else p.style.filter = "";
    })(started);
  }
  /** What you hear at this moment. Sound that goes through the tone controls, or to wireless headphones, arrives a little later. */
  const heard = t => away ? t : t - ((window.MD.player ? window.MD.player.behind() : 0) + insync.late()) * (media.playbackRate || 1);
  function drawSung(at) {
    if (!flow || !lines.length || film || stage.hidden) return;
    if (asked !== wordsOf && $p.sung.clientHeight) learn();
    const t = heard(at), P = insync.preset(), rate = media.playbackRate || 1;
    let i = -1;
    while (i + 1 < lines.length && lines[i + 1].up - (rate - 1) * P.lead <= t) i++;
    if (i !== sungNow || !tops.length) {
      const jumped = sungNow === -2 || Math.abs(i - sungNow) > 1;
      sungNow = i;
      settle();
      if (mode === "liquid" && lines[i] && lines[i].text && !jumped && !still.matches) ripple(lines[i].p);
    }
    for (let k = Math.max(0, i - 1); k <= i; k++) light(lines[k], t, P, k === i);
    const p = i >= 0 && lines[i].text ? lines[i].p : null;
    if (p && P.bounce && rhythm && !still.matches) p.style.setProperty("--beat", beatAt(t).toFixed(3));
    if (p && P.glow) { const v = rhythm ? insync.level(rhythm, t) : .8; loudness += (v - loudness) * (v > loudness ? .35 : .12); p.style.setProperty("--voice", loudness.toFixed(3)); }
  }
  /** The words of a line that have been sung light up, and the one that's being sung fills. */
  function light(x, t, P) {
    let n = -1;
    if (P.by === "line" && x.text) n = x.parts.length - 1;
    else while (n + 1 < x.parts.length && x.parts[n + 1].t - .06 <= t) n++;
    if (n !== x.lit) {
      x.parts.forEach((w, k) => { w.el.classList.toggle("lit", k <= n); w.el.classList.toggle("on", k === n); if (k < n) w.el.style.setProperty("--p", "100%"); else if (k > n) w.el.style.setProperty("--p", "0%"); });
      x.lit = n;
    }
    if (n >= 0 && (P.by === "sweep" || mode === "fill")) { const w = x.parts[n]; w.el.style.setProperty("--p", P.by === "line" ? "100%" : Math.max(0, Math.min(100, (t - w.t + .03) / Math.max(.12, w.end - w.t) * 100)).toFixed(1) + "%"); }
  }
  /** 1 on the beat, and fading until the next. */
  function beatAt(t) {
    const b = rhythm.beats;
    let lo = 0, hi = b.length;
    while (lo < hi) { const m = (lo + hi) >> 1; if (b[m] <= t) lo = m + 1; else hi = m; }
    const since = lo ? t - b[lo - 1] : 9, until = lo < b.length ? b[lo] - t : 9;
    return Math.max(Math.exp(-since * 6.5), until < .07 ? 1 - until / .07 : 0);
  }
  function wake() {                            // as smooth as the screen while the words can be seen
    if (waking) return;
    (function frame() {
      waking = 0;
      if (!flow || stage.hidden || film || media.paused) return;
      drawSung(media.currentTime);
      waking = requestAnimationFrame(frame);
    })();
  }
  media.addEventListener("seeked", () => { if (flow && media.paused) drawSung(media.currentTime); });
  addEventListener("resize", () => { if (flow && !stage.hidden) settle(); });

  // ---- The keyboard -------------------------------------------------------------------------------
  addEventListener("keydown", ev => {
    if (ev.key === "Escape" && chosen.size && !now) unchoose();
    if (!now || ev.ctrlKey || ev.altKey || ev.metaKey || document.querySelector("dialog[open]")) return;
    const t = ev.target, writing = /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName) && t.type !== "range";
    if (ev.key === "Escape" && chosen.size) { unchoose(); return; }
    if (ev.key === "Escape" && size_ === "big" && !document.fullscreenElement) { size_ = film ? "mini" : ""; drawPlayer(); return; }
    if (writing || ev.defaultPrevented) return;
    if (ev.key === " " && !/^(BUTTON|A|SUMMARY)$/.test(t.tagName)) { ev.preventDefault(); toggle(); }
    else if (t.type !== "range" && (ev.key === "ArrowRight" || ev.key === "ArrowLeft") && media.duration && !t.closest("[role=menu]"))
      media.currentTime = Math.max(0, Math.min(media.duration - 1, media.currentTime + (ev.key === "ArrowRight" ? 5 : -5)));
    else if (ev.key === "m" || ev.key === "M") $p.mute.click();
  });

  // ---- Keeping up with the app ----------------------------------------------------------------------
  let told = null, lastPage = "";
  function draw() {
    const l = library(), here = body.dataset.page;
    if (l) {
      if (l.video_told && (!told || told.n !== l.video_told.n)) {
        const first = told === null && !hoping;
        told = l.video_told;
        if (!first) toast(told.ok ? "The music video is ready." : told.message);
      } else if (!l.video_told && told === null) told = { n: -1 };
      const arrived = here === "library" && lastPage !== here;
      if ((arrived && run < 0) || run >= 0 && run !== l.run) load();
    }
    const st = window.MD.state(), t = st && st.more && st.more.tempo;
    if (t && t.n !== tempoN && run >= 0) { tempoN = t.n; getTempos(); }
    if (here === "library") { drawWords(); if (lastPage !== here) drawItems(true); if (artistOf && !inside) catalogWatch(); }
    if (l || here !== "library") lastPage = here;
    if (now) drawPlayer();
  }
  Object.assign(window.MD, {
    menu, closeMenu, fileItems, keep, kept, button, menuParts: { play: MENU_PLAY, tools: MENU_TOOLS },
    lib: { songs: () => songs, find: f => byFile.get(f), ready: () => run >= 0, load, start, openArtist, whoAt, openAlbum, albumWords, edit, songItems, wheel, after, toBin, unchoose, getVideo, watchVideo, setMode, MODES, media, address, art, toggle,
      now: () => now, mode: () => mode, big: () => !stage.hidden && size_ === "big", words: () => ({ file: wordsOf, lines: timed, plain: plainWords }), sync: () => ({ timed: timed.length > 0, by: shift, how: own() ? "own" : heardIt, rhythm }), setShift, placed, listen: () => listen(true),
      again: () => { wordsOf = ""; if (now) getWords(); },
      showWords: r => showWords(r),
      stop: () => { fresh++; media.pause(); media.removeAttribute("src"); media.load(); drawPlayer(); },
      replay: s => { if (now && now.file === s.file) play(s, 0); },
      step, next: () => list[nextAt()] || null, refilter: () => pick(), hearts, parts: $p,
      // for the menu on the left: open a view, a playlist or a genre, and see what's coming up
      show: o => { artistOf = null; listTop = 0; if (o.group) { group = o.group; keep("group", group); } inside = o.inside || null; if ("find" in o) find = $("libFind").value = o.find;
        box.scrollTop = 0; pick(); },
      // for Back and Forward (trail.js): where you are in here, and going back to it
      place: () => ({ group, inside, artistOf, find, only, y: artistOf && !inside ? artistBox.scrollTop : box.scrollTop, listTop, artistTop }),
      putBack: p => {
        ({ group, inside, artistOf, find, only, listTop, artistTop } = p);
        $("libFind").value = find; keep("group", group);
        box.scrollTop = 0; pick();
        if (artistOf && !inside) artistBox.scrollTop = p.y;
        else if (p.y) { box.scrollTop = p.y; drawItems(true); }
      },
      state: () => ({ group, inside, artist: !!artistOf && !inside, artistKey: artistOf && !inside ? artistOf.key : "", find, shown: shown.length }),
      queue: () => ({ list, at, shuffle, mixed }),
      jump: i => { if (list[i]) { at = i; play(list[at]); } },
      clearNext: () => { if (!now) return; list = [now]; at = 0; mixed = []; drawPlayer(); }, film: () => film, repeat: () => repeat, userVol: () => userVol,
      setAway: a => { away = a; applyVol(); drawVolume(); }, drawVolume,
      setGain: g => { gainNow = g; applyVol(); }, setFade: f => { fadeNow = f; applyVol(); },
      goesOn: () => repeat !== "one" && list.length > 1 && (repeat === "all" || (shuffle ? mixed.length + 1 < list.length : at + 1 < list.length)) }
  });
  window.MD.draws.push(draw);
  document.addEventListener("md-page", () => { closeMenu(); if (size_ === "big") { size_ = film ? "mini" : ""; } draw(); });
  draw();
})();
