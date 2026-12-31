// The Download page: one box that takes a link, a few links or just a name, a look at what's there before you
// get it, and one list where everything you asked for shows up once. getting.py answers it.
(function () {
  "use strict";
  const MD = window.MD, lib = MD && MD.lib, kit = MD && MD.kit;
  if (!lib || !kit || !kit.rows || !MD.scdl) return;
  const { $, el, icon, put, post, plural, num, clock, span, size, toast, lost, sure, ask, goTo, served, options, keep, kept } = MD;
  const { btn, wait, go, more, section, main, listen, hearLink, songsWord, busyBar } = kit;
  const body = document.body, PHONE = !!window.ON_PHONE, st = () => MD.state() || {};
  const links = $("links"), addPanel = links.closest("section"), failedBox = $("failedBox"), queueBox = $("rows").closest("section");
  const MP3 = 24000, VIDEO = 330000, SONG = 210;         // bytes a second of music and of a 1080p video; a usual song's seconds
  const part = (...x) => x.filter(Boolean).join(" · ");
  const round = (name, words, run) => MD.button("btn round", name, words, run);

  // ==== The page ========================================================================================
  const P = section("for-download wide-page get-page", "Download", main);
  P.head.hidden = true;
  [addPanel, queueBox, failedBox, document.querySelector(".findbox"), document.querySelector(".scdl-card")].forEach(x => { if (x) x.classList.add("get-old"); });

  // ---- something is in the way --------------------------------------------------------------------------
  const guard = el("div", "get-guard"), gWords = el("div", "grow"), gTitle = el("b"), gLine = el("span"), gBtn = btn("Open Settings", () => MD.settings("engBtn"));
  guard.setAttribute("role", "status"); guard.hidden = true;
  gWords.append(gTitle, gLine); guard.append(icon("alert"), gWords, gBtn);

  // ---- the box --------------------------------------------------------------------------------------------
  const form = el("div", "get-box"), box = el("textarea"), paste = btn("Paste", pasteIn, { icon: "paste" }), goBtn = btn("Download", start, { main: true }), aiBtn = btn("Ask AI", () => find(read().text, aiBtn, true), { icon: "spark" });
  const label = el("label", "get-name", "Get music"), hint = el("p", "grey get-hint"), say = el("p", "get-say"), optBtn = el("button", "get-opts"), optWords = el("span"), under = el("div", "get-under");
  box.id = "getLinks"; label.htmlFor = box.id; box.rows = 1; box.spellcheck = false; box.autocomplete = "off"; box.placeholder = PHONE ? "Paste a link or type a song" : "Paste a link, drop one here, or type a song";
  box.setAttribute("aria-describedby", "getSay"); say.id = "getSay"; say.setAttribute("role", "status");
  aiBtn.hidden = true; goBtn.classList.add("get-go");
  optBtn.type = "button"; optBtn.setAttribute("aria-expanded", "false"); optBtn.append(icon("sliders"), optWords, icon("chev", "turn"));
  const row = el("div", "get-line"); row.append(box, paste, aiBtn, goBtn);
  under.append(hint, optBtn);
  form.append(label, row, say, under);
  put(hint, "Spotify, SoundCloud and other music sites. Songs, albums, playlists and artists.");

  // ---- the options, out of the way until you want them -----------------------------------------------------
  const drawer = el("div", "get-drawer"), drawerIn = el("div"), grid = el("div", "get-choices");
  drawer.inert = true;
  const types = addPanel.querySelector(".types"), videos = $("alsoVideos").closest("label"), speed = addPanel.querySelector(".at-once");
  videos.removeAttribute("style");
  function remembered(name, words, help, other) {
    const l = el("label", "switch"), x = el("input"), w = el("span", "grow");
    x.type = "checkbox"; x.setAttribute("role", "switch"); x.checked = kept(name, other) === "1";
    w.append(el("span", "", words)); if (help) w.append(el("small", "grey", help));
    l.append(x, el("i"), w);
    x.addEventListener("change", () => keep(name, x.checked ? "1" : "0"));
    return [l, x];
  }
  const [bestRow, best] = remembered("cloud-best", "The artist's original file", "When they allow it.", "1"), [flacRow, flac] = remembered("cloud-flac", "Keep it lossless", "Saved as FLAC. Bigger files.", "0"),
        [skipRow, skip] = remembered("cloud-skip", "Skip what I already got there", "", "1");
  const music = el("div"), cloud = el("div");
  music.append(el("h3", "", "Files"), types, videos); if (speed) music.append(speed);
  cloud.append(el("h3", "", "From SoundCloud"), bestRow, flacRow, skipRow);
  const flacShow = () => { flacRow.hidden = !best.checked; }; best.addEventListener("change", flacShow); flacShow();
  grid.append(music, cloud); drawerIn.append(grid); drawer.append(drawerIn);
  optBtn.addEventListener("click", () => {
    const on = !drawer.classList.contains("open");
    drawer.classList.toggle("open", on); drawer.inert = !on; optBtn.setAttribute("aria-expanded", on);
  });
  const formatNow = () => (document.querySelector("input[name=fmt]:checked") || {}).value || "mp3";
  function optionsSay() {
    const o = options();
    put(optWords, [formatNow().toUpperCase(), o.videos ? "with music videos" : "", o.at_once ? o.at_once + " at once" : "automatic speed"].filter(Boolean).join(", "));
  }
  types.addEventListener("change", optionsSay);

  // ---- what's there, before you get it ------------------------------------------------------------------------
  const look = el("div", "get-look"); look.hidden = true;

  // ==== Reading what's in the box =========================================================================
  const clean = t => t.trim().replace(/^[<"']+|[>"']+$/g, "");
  const isSpotify = l => /spotify\.(com|link)\/|^spotify:/i.test(l), isCloud = l => /(^|\/\/|\.)soundcloud\.com\/./i.test(l), isLink = l => /^(https?:\/\/)?[\w-]+(\.[\w-]+)+\/\S+$/i.test(l);
  const kindOf = l => isSpotify(l) ? "spotify" : isCloud(l) ? "cloud" : isLink(l) ? "site" : "name";
  function read() {
    const lines = box.value.split(/\r?\n/).map(clean).filter(Boolean);
    if (!lines.length) return { kind: "none", text: "", lines };
    if (lines.length === 1) return { kind: kindOf(lines[0]), text: lines[0], lines };
    return { kind: lines.some(l => kindOf(l) !== "name") ? "many" : "name", text: lines.join(" "), lines };
  }
  let turn = 0, timer = 0, was = "", shown = null;          // shown: what the card under the box is about
  const tell = (text, warn) => { put(say, text || ""); say.classList.toggle("warn", !!warn); };
  function grow() { box.style.height = "auto"; box.style.height = Math.min(168, box.scrollHeight + 2) + "px"; }
  function typed(soon) {
    grow();
    const r = read(), sign = r.lines.join("\n");
    if (sign === was) return;
    was = sign; turn++; clearTimeout(timer); tell(""); hideLook();
    paintGo();
    if (r.kind === "spotify" || r.kind === "cloud" || r.kind === "many") timer = setTimeout(() => peek(r), soon ? 0 : 300);
    else if (r.kind === "site") timer = setTimeout(() => find(r.text, goBtn), soon ? 0 : 700);
  }
  function paintGo() {
    const r = read(), m = more(), n = shown && shown.count ? shown.count() : null;
    aiBtn.hidden = !(r.kind === "name" && m && m.ai && m.ai.on);
    const words = shown && shown.kind === "found" ? n ? "Download " + songsWord(n) : "Download" : r.kind === "name" ? "Find" : r.kind === "site" ? "Show the songs"
      : shown && shown.words ? shown.words(n) : r.kind === "many" ? "Download all" : "Download";
    if (!goBtn.querySelector(".spin")) put(goBtn, words);
    goBtn.disabled = !MD.connected() || n === 0 || !!goBtn.querySelector(".spin");
  }
  box.addEventListener("input", () => typed());
  box.addEventListener("keydown", ev => {
    if (ev.key === "Enter" && !ev.shiftKey && !ev.isComposing) { ev.preventDefault(); if (!goBtn.disabled) goBtn.click(); }
    if (ev.key === "Escape" && box.value) { ev.stopPropagation(); empty(); }
  });
  function empty() { box.value = ""; was = "\0"; typed(); was = ""; }
  function pasteIn() {
    const byHand = () => { box.focus(); tell(PHONE ? "Hold your finger on the box, then tap Paste." : "Click in the box and press Ctrl+V."); };
    if (!navigator.clipboard || !navigator.clipboard.readText) return byHand();
    navigator.clipboard.readText().then(text => {
      text = (text || "").trim();
      if (!text) return tell("There's nothing copied yet. In Spotify, " + (PHONE ? "tap Share, then Copy link." : "right-click a song or album, then Share, Copy link."));
      const r = read();
      box.value = (r.lines.length && r.kind !== "name" ? box.value.trim() + "\n" : "") + text;
      box.focus(); typed(true);
    }).catch(byHand);
  }

  // ==== The look ==============================================================================================
  const address = u => "/api/pic?t=" + encodeURIComponent(MD.ART) + "&u=" + encodeURIComponent(u), bySong = id => "/api/pic?t=" + encodeURIComponent(MD.ART) + "&song=" + encodeURIComponent(id);
  /** A cover, with a picture of what it is until it's there (or when there is none). */
  function cover(cls, name) {
    const c = el("div", "get-cover " + (cls || ""));
    c.append(icon(name || "note"));
    let src = "";
    return { box: c, set(to, pic) {
      if (pic) { const u = c.querySelector("svg use"); if (u.getAttribute("href") !== "#i-" + pic) u.setAttribute("href", "#i-" + pic); }
      if (!to || to === src) return;
      src = to;
      const i = el("img"); i.alt = ""; i.decoding = "async";
      i.addEventListener("load", () => { if (src !== to) return; c.querySelectorAll("img").forEach(x => x.remove()); c.append(i); });
      i.addEventListener("error", () => { if (src === to) src = ""; });
      i.src = to;
    } };
  }
  const WORD = { track: "Song", album: "Album", playlist: "Playlist", artist: "Artist", soundcloud: "SoundCloud" };
  function hideLook() { shown = null; look.hidden = true; look.replaceChildren(); }
  function showLook(x) { shown = x; look.hidden = false; paintGo(); }
  /** The top of the card: cover, name, who it's by, and a line about it. */
  function topOf(kind, name, by, pic) {
    const t = el("div", "get-top"), c = cover("big", kind === "artist" ? "person" : kind === "playlist" ? "list" : "disc"), w = el("div", "get-about");
    const n = el("b", "get-title", name || ""), a = el("span", "grey", by || ""), f = el("p", "get-facts"), s = el("p", "grey get-need");
    if (pic) c.set(address(pic));
    w.append(n, a, f, s); t.append(c.box, w);
    return { t, w, c, name: n, by: a, facts: f, need: s };
  }
  const kindLine = r => r.kind === "track" ? "Song" : WORD[r.kind] || "";

  function peek(r) {
    const mine = turn;
    if (r.kind === "many") return peekMany(r, mine);
    if (r.kind === "cloud") return peekCloud(r, mine);
    const t = topOf("album", "", ""), wait = el("div", "get-wait");
    t.name.classList.add("blank"); t.by.classList.add("blank");
    wait.append(icon("spin", "spin"), "Looking at what's there. You can press Download already.");
    look.replaceChildren(t.t, wait);
    showLook({ kind: "spotify", text: r.text });
    go("look/first", { text: r.text }).then(a => {
      if (mine !== turn || t.done || !a.name) return;
      t.name.classList.remove("blank"); t.by.classList.remove("blank"); put(t.name, a.name); put(t.by, a.by || ""); if (a.cover) t.c.set(address(a.cover));
    }).catch(() => {});
    go("look", { text: r.text }).then(a => {
      if (mine !== turn) return;
      t.done = true;
      if (a.ok === false) { if (t.name.textContent) { wait.replaceChildren(a.message); } else { hideLook(); paintGo(); } if (!t.name.textContent) tell(a.message, true); return; }
      drawLook(a, t);
    }, () => { if (mine === turn) { hideLook(); paintGo(); lost(); } });
  }

  function drawLook(a, t) {
    const artist = a.kind === "artist", rows = a.rows || [], free = rows.filter(x => !x.have), picked = new Set(free.map(x => x.id));
    const T = topOf(a.kind, a.name, artist ? "Artist" : a.by, a.cover);
    const secs = rows.reduce((n, x) => n + (x.seconds || 0), 0);
    put(T.facts, artist ? plural(rows.length, "release") : part(kindLine(a), a.year, a.kind === "track" ? secs ? clock(secs) : "" : plural(a.total, "song"), a.kind !== "track" && secs ? span(secs) : ""));
    const kids = [T.t];
    const need = () => {
      const on = rows.filter(x => picked.has(x.id)), s = on.reduce((n, x) => n + (artist ? x.total * SONG : x.seconds || SONG), 0), b = s * (MP3 + (options().videos ? VIDEO : 0)), room = (more().getting || {}).room || {};
      const over = room.free != null && b > room.free - 7e8;
      T.need.classList.toggle("warn-text", over);
      const own = rows.length - free.length;
      put(T.need, [own ? a.kind === "track" ? "You have this song." : own === rows.length ? "You have every song." : "You have " + num(own) + " already." : "",
        on.length ? "Needs about " + size(b) + (room.free != null ? over ? ", but " + (room.drive || "your drive") + " only has " + size(Math.max(0, room.free)) + " free." : " of the " + size(room.free) + " free" + (room.drive ? " on " + room.drive : "") : "") : ""].filter(Boolean).join(" ").replace(/ on ([A-Z]):$/, " on drive $1."));
    };
    const me = { kind: "spotify", text: a.link, count: () => picked.size, words: n => artist ? n === rows.length ? "Download everything" : "Download " + plural(n, "release") : "Download " + (a.kind === "track" && n ? "song" : n ? songsWord(n) : ""),
      whole: () => artist ? picked.size === rows.length : free.length > 0 && picked.size === free.length && free.every(x => picked.has(x.id)), ids: () => [...picked], link: a.link, changed: need };
    if (a.kind !== "track" || rows.some(x => x.have)) {
      const ul = el("ul", "get-songs"), open = kept("get-songs", "1") === "1", bar = el("div", "get-tick"), all = el("button", "get-all"), see = el("button", "get-all");
      const boxes = new Map();
      const paint = () => { boxes.forEach((x, id) => { x.checked = picked.has(id); x.closest("li").classList.toggle("off", !x.checked); }); put(all, picked.size === rows.length ? "Untick all" : "Tick all"); need(); paintGo(); };
      all.type = see.type = "button";
      all.addEventListener("click", () => { if (picked.size === rows.length) picked.clear(); else rows.forEach(x => picked.add(x.id)); paint(); });
      const seen = on => { ul.hidden = !on; all.hidden = !on || rows.length < 2; put(see, on ? "Hide the list" : artist ? "Choose releases" : "Choose songs"); see.setAttribute("aria-expanded", on); };
      see.addEventListener("click", () => { const on = ul.hidden; keep("get-songs", on ? "1" : "0"); seen(on); });
      rows.forEach((x, i) => {
        const li = el("li"), l = el("label"), c = el("input"), w = el("span", "get-words");
        c.type = "checkbox"; c.addEventListener("change", () => { c.checked ? picked.add(x.id) : picked.delete(x.id); paint(); });
        w.append(el("b", "", x.title), el("span", "grey", artist ? x.under : x.artists.join(", ")));
        const pic = artist ? cover("small", "disc") : null;
        if (pic) lazily(li, () => x.cover && pic.set(address(x.cover)));
        l.append(c, artist ? pic.box : el("span", "grey get-no", String(i + 1)), w);
        if (x.have) l.append(el("span", "chip quiet", "You have it"));
        l.append(el("span", "grey get-time", artist ? songsWord(x.total) : x.seconds ? clock(x.seconds) : ""));
        li.append(l); ul.append(li); boxes.set(x.id, c);
      });
      bar.append(see, all); kids.push(bar, ul); seen(open); paint();
    }
    if (a.kind === "playlist" && MD.copies) { const b = el("button", "get-all", "Keep it as a playlist here too"); b.type = "button"; b.addEventListener("click", () => MD.copies.open(a.link)); (kids[1] && kids[1].classList.contains("get-tick") ? kids[1] : T.w).append(b); }
    look.replaceChildren(...kids);
    showLook(me); need(); paintGo();
  }
  const near = "IntersectionObserver" in window ? new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { near.unobserve(e.target); const f = waiting.get(e.target); if (f) f(); } }), { rootMargin: "200px" }) : null, waiting = new WeakMap();
  const lazily = (node, f) => { if (!near) return f(); waiting.set(node, f); near.observe(node); };

  function peekMany(r, mine) {
    const good = r.lines.filter(l => isSpotify(l) || isCloud(l)), ul = el("ul", "get-songs"), facts = el("p", "get-facts", plural(r.lines.length, "link"));
    r.lines.forEach(l => { const li = el("li", "get-flat"), c = cover("small", "link"), w = el("span", "get-words"); w.append(el("b", "", l.replace(/^https?:\/\//, "").split("?")[0]), el("span", "grey", kindOf(l) === "name" ? "Not a link: look for names one at a time" : kindOf(l) === "site" ? "From another site: paste it by itself" : "")); li.append(c.box, w); ul.append(li); li.parts = { c, w, l }; });
    look.replaceChildren(facts, ul);
    showLook({ kind: "many", lines: r.lines });
    if (good.length) go("look", { links: good }).then(a => {
      if (mine !== turn || !a.links) return;
      const there = new Map([...ul.children].map(li => [li.parts.l, li]));
      a.links.forEach(x => { const li = there.get(x.asked); if (!li) return; if (x.name) put(li.parts.w.firstChild, x.name); put(li.parts.w.lastChild, WORD[x.kind] || ""); if (x.cover) li.parts.c.set(address(x.cover)); });
    }).catch(() => {});
  }

  function peekCloud(r, mine) {
    const k = MD.scdl.kindOf(r.text), m = more() || {}, T = topOf("playlist", r.text.replace(/^https?:\/\/(www\.|m\.)?/, "").split("?")[0], "SoundCloud");
    if (k.why) return tell(k.why, true);
    put(T.facts, k.kind === "track" ? "One song" : k.kind === "set" ? "Every song on this playlist" : k.kind === "short" ? "Whatever this short link points to" : "Everything you pick from this profile");
    const kids = [T.t];
    let what = k.page || kept("cloud-what", "uploads"), pic = "";
    if (k.kind === "profile") {
      const seg = el("div", "tabs get-what"); seg.setAttribute("role", "group"); seg.setAttribute("aria-label", "From this profile, get");
      MD.scdl.KINDS.forEach(([v, words]) => { const b = el("button", "", words); b.type = "button"; b.setAttribute("aria-pressed", v === what); b.addEventListener("click", () => { what = v; keep("cloud-what", v); [...seg.querySelectorAll("button")].forEach(x => x.setAttribute("aria-pressed", x === b)); }); seg.append(b); });
      kids.push(seg);
    }
    if (m.scdl && m.scdl.missing) kids.push(el("p", "grey get-need", PHONE ? CLOUD_AT_PC : "This needs a free helper, scdl. It's added once, and takes about a minute."));
    look.replaceChildren(...kids);
    showLook({ kind: "cloud", text: r.text, name: () => T.name.textContent, pic: () => pic, what: () => what, words: () => m.scdl && m.scdl.missing && !PHONE ? "Add the helper" : "Download" });
    go("look/first", { text: r.text }).then(a => { if (mine !== turn || !a.name) return; put(T.name, a.name); if (a.cover) { T.c.set(address(a.cover)); pic = a.cover; } }).catch(() => {});
  }

  // ---- songs by name, or at another site's link ---------------------------------------------------------------
  function find(text, b, ai) {
    const mine = turn;
    if (!text) { box.focus(); return Promise.resolve(); }
    tell("");
    return wait(b, ai ? "Thinking…" : "Looking…", () => go(ai ? "find/ai" : "find", { text: text.slice(0, 500) })).then(r => {
      if (mine !== turn) return paintGo();
      if (r.ok === false || !r.rows) { tell(r.message || "", true); return paintGo(); }
      drawFound(r, kindOf(text) !== "name", ai);
    });
  }
  function drawFound(r, all, ai) {
    const picked = new Set(all ? r.rows.filter(x => !x.have).map(x => x.id) : []), ul = el("ul", "get-songs");
    const sure1 = !all && r.rows[0] && !r.rows[0].have ? r.rows[0].id : "";
    const top = el("div", "get-tick"), facts = el("p", "get-facts", r.name || (ai ? "Is it one of these?" : all ? songsWord(r.rows.length)   : sure1 ? "Best match is ticked" : "Tick what you want"));
    top.append(facts);
    r.rows.forEach(x => {
      const li = el("li"), l = el("label"), c = el("input"), pic = cover("small", "note"), w = el("span", "get-words"), sites = x.sites || ["Spotify"];
      c.type = "checkbox"; c.checked = picked.has(x.id) || x.id === sure1; if (c.checked) picked.add(x.id);
      c.addEventListener("change", () => { c.checked ? picked.add(x.id) : picked.delete(x.id); paintGo(); });
      if (x.art) lazily(li, () => pic.set(address(x.art))); else if (x.spotify) lazily(li, () => pic.set(bySong(x.spotify)));
      w.append(el("b", "", x.title), el("span", "grey", part(x.artists.join(", "), x.album && x.album !== x.title ? x.album : "", x.version || "")));
      l.append(c, pic.box, w);
      if (x.have) l.append(el("span", "chip quiet", "You have it"));
      l.append(el("span", "grey get-from", sites.slice(0, 2).join(", ") + (sites.length > 2 ? " +" + (sites.length - 2) : "")), el("span", "grey get-time", x.seconds ? clock(x.seconds) : ""));
      li.append(l); if (x.hear) li.append(listen(hearLink(x.hear)));
      ul.append(li);
    });
    const kids = [top, ul], silent = (r.silent || []).length ? "No answer from " + r.silent.join(", ") + "." : "", gone = (r.lost || []).length ? "Not found: " + r.lost.slice(0, 4).join(", ") + "." : "";
    if (silent || gone) kids.push(el("p", "grey get-need", [gone, silent].filter(Boolean).join(" ")));
    look.replaceChildren(...kids);
    showLook({ kind: "found", count: () => picked.size, get: () => {
      const first = r.rows.find(x => picked.has(x.id)) || {}, busy = ((more() || {}).find || {}).status === "running";      // what its line in the list is called
      keep("find-name", busy ? "" : r.name || (picked.size === 1 ? first.title : "") || ""); keep("find-cover", first.art || "");
      return go("find/get", { ids: [...picked], name: r.name || "" || (picked.size === 1 ? first.title : "Songs you found") });
    } });
  }

  // ==== Getting it ================================================================================================
  function start() {
    const r = read(), s = shown;
    if (r.kind === "none") { box.focus(); return tell("Paste a link or type a song's name first."); }
    const got = a => { if (a && a.message && a.ok !== false) toast(a.message); empty(); showTab("all"); };
    const no = a => { tell(a && a.message || "That didn't work. Try again.", true); paintGo(); };
    if (s && s.kind === "found") return wait(goBtn, "Adding…", s.get).then(a => a.ok === false ? no(a) : got(a));
    if (r.kind === "name" || r.kind === "site") return find(r.text, goBtn);
    if (r.kind === "cloud") return startCloud(r.text, s, got, no);
    if (s && s.link && !s.whole()) return wait(goBtn, "Adding…", () => go("look/get", { link: s.link, ids: s.ids() })).then(a => a.ok === false ? no(a) : got(a));
    const mine = r.lines.filter(isSpotify), cloudy = r.lines.filter(l => kindOf(l) === "cloud"), rest = r.lines.filter(l => !mine.includes(l) && !cloudy.includes(l));
    const add = mine.length ? wait(goBtn, "Adding…", () => post("/api/add", { text: mine.join("\n"), format: formatNow(), videos: $("alsoVideos").checked })) : Promise.resolve({ added: 0, rejected: [] });
    return add.then(a => {
      if (!Array.isArray(a.rejected)) return no(a);
      const again = a.rejected.map(x => x.line).concat(rest), first = cloudy.shift(), words = [a.added ? a.added > 1 ? plural(a.added, "download") + " added." : "" : "", a.duplicates ? "Already in the list." : "",
        a.added && st().setup && st().setup.state !== "ready" ? "It starts when setup is finished." : ""].filter(Boolean).join(" ");
      const end = why => {
        const left = again.concat(cloudy);
        if (!left.length && !why) return got({ message: words });
        box.value = left.join("\n"); was = "\0"; typed();
        tell([words, why || (a.rejected[0] ? a.rejected[0].reason : cloudy.length ? "SoundCloud links go one at a time. This one is next." : "Those lines aren't links. Look for names one at a time.")].filter(Boolean).join(" "), !!why || !!a.rejected.length);
      };
      if (!first) return end();
      return cloudGo(first, "uploads", "").then(c => { if (c.ok === false) again.unshift(first); end(c.ok === false ? c.message : ""); });
    });
  }
  function cloudGo(link, what, name, pic) {
    keep("cloud-name", name || ""); keep("cloud-cover", pic || "");
    return go("scdl/start", { link, what, original: best.checked, flac: best.checked && flac.checked, skip: skip.checked }).catch(() => ({ ok: false, message: "" }));
  }
  const CLOUD_AT_PC = "SoundCloud needs a free helper first. Add it on the PC: Settings, Downloads, Add.";
  function startCloud(text, s, got, no) {
    const m = more();
    if (PHONE && m && m.scdl && m.scdl.missing) { no({ message: CLOUD_AT_PC }); return Promise.resolve(); }
    if (m && m.scdl && m.scdl.missing) return wait(goBtn, "Adding it…", () => go("scdl/install", {})).then(a => { if (a.ok === false) no(a); else tell("The helper is being added. Press Download when it's done."); });
    return wait(goBtn, "Starting…", () => cloudGo(text, s && s.what ? s.what() : "uploads", s && s.name ? s.name() : "", s && s.pic ? s.pic() : "")).then(a => a.ok === false ? no(a) : got(a));
  }

  // ==== Everything you asked for, once ==============================================================================
  const strip = el("div", "get-strip"), sWords = el("span", "grow"), sMeter = busyBar(), listHead = el("div", "get-head"), tabs = el("div", "tabs get-tabs");
  const watch = () => btn("Watch them land", () => goTo("activity"), { icon: "pulse" }), sWatch = watch();
  strip.append(sWords, sWatch, sMeter); strip.hidden = true;
  tabs.setAttribute("role", "group"); tabs.setAttribute("aria-label", "Show");
  const TABS = [["all", "All"], ["down", "Downloading"], ["need", "Needs you"], ["done", "Done"]], tabBtn = {};
  let tab = "all";
  TABS.forEach(([id, words]) => { const b = el("button", "", words), n = el("i", "get-n"); b.type = "button"; b.append(n); b.n = n; b.setAttribute("aria-pressed", id === tab); b.addEventListener("click", () => showTab(id)); tabBtn[id] = b; tabs.append(b); });
  const clear = btn("Clear finished", () => post("/api/clear").then(() => { keep("cloud-gone", String(((more() || {}).scdl || {}).run)); keep("find-gone", String(((more() || {}).find || {}).n)); draw(); }).catch(lost));
  const byAlbum = btn("Sort by album", () => MD.failed.open());
  const fixAll = btn("Fix them all", () => ask("/api/failed/fix", {}, fixAll), { main: true }), clearFailed = btn("Clear failed", () => $("failedClear").click());
  listHead.append(tabs, el("span", "grow"), byAlbum, fixAll, clearFailed, clear);
  const ul = el("ul", "get-list"), none = el("div", "get-none"), nTitle = el("b"), nWords = el("p", "grey"), others = el("div", "get-others");
  none.append(icon("down"), nTitle, nWords);
  const tucked = el("details", "get-tucked"), tSum = el("summary"), tIn = el("div");
  tSum.append(el("span", "", "Technical details"), icon("chev", "turn"));
  tIn.append($("log")); $("details").remove(); tucked.append(tSum, tIn);
  tucked.open = kept("get-tucked", "0") === "1";
  tucked.addEventListener("toggle", () => keep("get-tucked", tucked.open ? "1" : "0"));
  [$("heldBox"), $("stuckBox")].forEach(x => { if (x) others.append(x); });
  P.s.append(guard, form, drawer, look, strip, listHead, others, ul, none, tucked);

  function showTab(id) { tab = id; TABS.forEach(([x]) => tabBtn[x].setAttribute("aria-pressed", x === id)); draw(); }

  const STEPS = { "Searching for song": "Finding", "Getting audio meta": "Finding", "Downloading": "Downloading", "Converting": "Converting", "Embedding metadata": "Adding the cover to" };
  const meter = () => { const m = MD.pace && MD.pace(); return m && !m.ended ? m : null; };
  /** What a download says about itself. */
  function lineOf(it) {
    const many = !(it.kind === "track" || it.one), n = it.total || it.expect || 0;
    if (it.status === "waiting") return [room().stop && "Waiting: " + room().stop.replace(/^The/, "the"), it.by, many && n ? songsWord(n) : "", room().stop ? "" : "Waiting"].filter(Boolean).join(" · ");
    if (it.status === "downloading") {
      if (it.latest === "Music videos") return "Getting the music videos, " + (it.done || 0) + " of " + it.total;
      if (it.latest === "Filing…" || it.latest === "Cancelling…") return it.latest === "Filing…" ? "Putting it in your library…" : "Stopping…";
      const song = (it.active || [])[0], now = song ? (STEPS[song.step] || "Downloading") + (many ? " " + song.name : "") : "";
      if (it.progress == null) return now || "Getting the list of songs…";
      return part(many ? (it.done || 0) + " of " + num(it.total) + " songs" : it.by, now || (many ? "" : "Starting…"));
    }
    if (it.told) return part(it.by, it.todo || !n ? it.saved + " of " + songsWord(n || it.saved + it.todo) + " here" : songsWord(it.saved) + " here", it.todo ? "the rest needs you" : "", it.videos_wait ? "its music videos wait for YouTube" : "");
    if (it.status === "cancelled") return part("Stopped", it.saved ? songsWord(it.saved) + " got here first" : "");
    if (it.status === "done" && it.held && (st().held || []).length) return part(it.by, "Waiting for your OK");
    return it.status === "done" ? part(it.by, it.message || (n ? songsWord(n) : "")) : it.message || "It didn't work.";
  }
  const room = () => ((more() || {}).getting || {}).room || {};
  /** What a failed song with a time of its own says: "at 2:10 PM", "tomorrow at 9:00 AM" or "on Dec 23". */
  const later = rest => options().auto_retry ? "I'll try again " + rest : "Waiting until " + rest.replace(/^(at|on) /, "");
  function items() {
    const s = st(), m = more() || {}, out = [];
    const busy = new Set();
    (s.queue || []).forEach(it => {
      if (it.told && !it.saved) return;                         // all of it is in the failed songs below
      const when = it.status === "downloading" ? 0 : it.status === "waiting" ? 1 : /failed|problems/.test(it.status) && !it.told ? 2 : 3;
      if (when < 2 && it.one) busy.add(it.one);
      out.push({ id: "q" + it.id, type: "q", it, tab: ["down", "down", "need", "done"][when], at: when * 1e6 + (when < 2 ? +it.id || 0 : 5e5 - (+it.id || 0)) });
    });
    const f = m.find, fOn = !!f && f.status === "running";              // from other sites: it stays when it has songs to play, or something to say
    if (fOn || f && (f.landed || /Couldn't get/.test(f.told || "")) && String(f.n) !== kept("find-gone", "")) out.push({ id: "find", type: "find", it: f, tab: fOn ? "down" : f.landed ? "done" : "need", at: fOn ? 10 : f.landed ? 3e6 + 1 : 2e6 + 1 });
    const c = m.scdl, gone = kept("cloud-gone", "");
    if (c && (c.status === "running" || (c.told || c.error) && String(c.run) !== gone)) out.push({ id: "scdl", type: "scdl", it: c, tab: c.status === "running" ? "down" : c.error ? "need" : "done", at: c.status === "running" ? 11 : c.error ? 2e6 : 3e6 });
    (s.failed || []).forEach((x, i) => { if (!x.busy) out.push({ id: "f" + x.id, type: "f", it: x, tab: "need", at: 2.5e6 + i }); });
    return out.sort((a, b) => a.at - b.at);
  }

  function makeRow(item) {
    const r = { li: el("li", "get-row"), item, title: el("b", "get-what-name"), line: el("span", "grey get-what-line"), side: el("div", "get-side"), bar: busyBar(), extra: el("div", "get-extra"), sign: "", open: false };
    r.cover = cover("", item.type === "scdl" ? "cloud" : "note"); r.doing = el("span", "grey get-doing"); r.doing.hidden = true;
    r.words = el("div", "get-words"); r.words.append(r.title, r.line, r.bar, r.doing);
    r.li.append(r.cover.box, r.words, r.side, r.extra); r.extra.hidden = true;
    MD.right(r.li, () => menuOf(r));
    return r;
  }
  /** What can be done with a song that failed. `first` closes the window it was opened from. */
  const failedMenu = (it, first) => menuOf({ item: { type: "f", it } }).map(x => x && x.run ? Object.assign({}, x, { run: () => { if (first && /…$|What went/.test(x.words)) first(); x.run(); } }) : x);
  const act = (path, data) => post(path, data).then(a => { if (!a.ok && a.message) toast(a.message); return a; }).catch(lost);
  function menuOf(r) {
    const { type, it } = r.item;
    if (type === "q") return [
      it.landed && { icon: "play", words: "Play", run: () => play(it) },
      canOpen(it) && { icon: "lines", words: r.open ? "Hide the songs" : "Show the songs", run: () => unfold(r) },
      it.status !== "waiting" && it.status !== "cancelled" && { icon: "folder", words: "Open folder", run: () => act("/api/open-folder", { id: it.id }) }, "-",
      it.todo && !/waiting|downloading/.test(it.status) && { icon: "again", words: "Try " + songsWord(it.todo) + " again", run: () => act("/api/retry", { id: it.id }) },
      (it.status === "cancelled" || it.videos_wait && !/waiting|downloading/.test(it.status)) && !it.todo && { icon: "again", words: "Try again", run: () => act("/api/retry", { id: it.id }) },
      /^https/.test(it.url || "") && { icon: "copy", words: "Copy its Spotify link", run: () => MD.copyText(it.url) }, it.name && { icon: "paste", words: "Copy its name", run: () => MD.copyText(it.name) }, "-",
      it.status === "downloading" ? { icon: "stop", words: "Stop", run: () => act("/api/cancel", { id: it.id }) } : { icon: "cross", words: "Remove from the list", run: () => act("/api/remove", { id: it.id }) }];
    if (type === "f") return [
      { icon: "again", words: "Try it now", run: () => ask("/api/failed/fix", { id: it.id }) },
      { icon: "look", words: "Choose a copy…", run: () => MD.extra && MD.extra.swapFailed(it) },
      { icon: "link", words: "Use a link I have…", run: () => linkFor(it) },
      MD.youtube(it.title, it.artist), "-",
      { icon: "words", words: "What went wrong", run: () => { const sh = kit.sheet("What went wrong", it.title + " by " + it.artist); sh.inside.append(el("p", "", it.why || "It couldn't be downloaded.")); if (it.said) sh.inside.append(el("pre", "get-said", it.said)); sh.foot(btn("Close", sh.close)); } },
      { icon: "paste", words: "Copy its name", run: () => MD.copyText(it.artist + " - " + it.title) }, "-",
      { icon: "cross", words: "Remove from the list", run: () => ask("/api/failed/clear", { id: it.id }) }];
    return [it.status !== "running" && { icon: "cross", words: "Remove from the list", run: () => { if (type === "scdl") keep("cloud-gone", String(it.run)); else keep("find-gone", String(it.n)); draw(); } },
      it.status === "running" && { icon: "stop", words: "Stop", run: () => go(type === "scdl" ? "scdl/stop" : "find/stop", {}).catch(lost) }];
  }
  function linkFor(s) {
    const sh = kit.sheet("Use a link I have", s.title + " by " + s.artist), [l, i] = kit.field("", "", { hint: "A link from YouTube, SoundCloud, Bandcamp or archive.org" });
    const ok = btn("Use this link", () => wait(ok, "Checking…", () => post("/api/failed/pick", { id: s.id, link: i.value.trim() })).then(a => { if (a.ok === false) sh.say(a.message, true); else { sh.close(); if (a.message) toast(a.message); } }), { main: true });
    i.setAttribute("aria-label", "Link"); i.addEventListener("keydown", ev => { if (ev.key === "Enter") ok.click(); });
    sh.inside.append(l); sh.foot(btn("Cancel", sh.close), ok); i.focus();
  }
  const one = it => it.kind === "track" || !!it.one;
  const canOpen = it => !it.one && it.kind !== "track" && (it.total || it.expect || 0) > 1 && it.status !== "waiting";

  function updateRow(r, item) {
    r.item = item;
    const { type, it } = item;
    let bar = null, pic = "", main = [], look = "", over = false;
    if (type === "q") {
      put(r.title, it.name || it.kind_word || "Music");
      put(r.line, lineOf(it));
      r.cover.set(it.cover ? address(it.cover) : it.one ? bySong(it.one) : "", it.kind === "artist" ? "person" : it.kind === "playlist" ? "list" : it.one || it.kind === "track" ? "note" : "disc");
      if (it.status === "downloading") { const m = one(it) && meter(), p = m && m.total === 1 && m.share ? m.share : it.progress; bar = p || (it.active || []).length && p != null ? p : "?"; }
      look = it.status === "downloading" ? "on" : it.status === "waiting" ? "wait" : item.tab === "need" ? "bad" : it.status === "cancelled" ? "off" : "ok";
      over = canOpen(it);
      main = [it.status, !!it.landed, it.todo, over, it.told, it.videos_wait, it.status === "downloading" && over].join();
    } else if (type === "f") {
      put(r.title, it.title);
      put(r.line, part(it.artist, it.rest ? later(it.rest) : /not a robot/.test(it.why) ? "YouTube asked for a break" : it.why || "It couldn't be downloaded"));
      r.cover.set(bySong(it.id)); look = "bad"; main = "f" + !!(it.hints || []).length;
    } else if (type === "find") {
      const on = it.status === "running";
      put(r.title, on ? "“" + it.now + "”" : kept("find-name", "") || "From other sites");
      put(r.line, on ? "From another site" + (it.total > 1 ? " · " + Math.min(it.done + 1, it.total) + " of " + it.total : "") : it.told);
      if (on) bar = it.total > 1 ? it.done / it.total : "?";
      if (kept("find-cover", "")) r.cover.set(address(kept("find-cover", "")));
      look = on ? "on" : it.landed ? "ok" : "bad"; main = "find" + on + !!it.landed;
    } else {
      const on = it.status === "running", at = Math.max(0, (it.at || 1) - 1) + (it.p || 0) / 100;
      put(r.title, kept("cloud-name", "") || "SoundCloud");
      put(r.line, on ? part("SoundCloud", it.step || "Working…") : it.error || it.told);
      if (on) bar = it.song && it.total ? Math.min(1, at / it.total) : "?";
      if (kept("cloud-cover", "")) r.cover.set(address(kept("cloud-cover", "")));
      look = on ? "on" : it.error ? "bad" : "ok"; main = "scdl" + on + !!it.landed;
    }
    r.li.dataset.look = look;
    showBig(r, type === "q" && it.status === "downloading" && over && !!MD.joined);
    if (type === "q" && !it.cover && !it.one && it.status !== "waiting" && over && !r.big) joinCover(r);
    r.bar.hidden = bar == null;
    r.bar.classList.toggle("unknown", bar === "?");
    r.bar.firstChild.style.transform = typeof bar === "number" ? "scaleX(" + bar.toFixed(3) + ")" : "";
    if (typeof bar === "number") r.bar.setAttribute("aria-valuenow", Math.round(bar * 100)); else r.bar.removeAttribute("aria-valuenow");
    if (r.sign !== String(main)) {
      r.sign = String(main);
      const side = [];
      if (type === "scdl" && it.status === "running") side.push(watch());
      if (type === "scdl" && it.landed) side.push(btn("Play", playCloud, { icon: "play", main: it.status !== "running" }));
      if (type === "find" && it.landed) side.push(btn("Play", playFound, { icon: "play", main: it.status !== "running" }));
      if (type === "q") {
        if (it.landed) side.push(btn("Play", () => play(r.item.it), { icon: "play", main: it.status === "done" || it.told }));
        if (r.big) side.push(watch());
        if ((it.todo && !it.told || it.videos_wait) && /failed|problems/.test(it.status)) side.push(btn("Try again", b => { b.disabled = true; act("/api/retry", { id: it.id }).then(() => { b.disabled = false; }); }, { main: true }));
        if (it.status === "cancelled") side.push(btn("Try again", b => { b.disabled = true; act("/api/retry", { id: it.id }).then(() => { b.disabled = false; }); }));
        if (it.status === "downloading") side.push(round("stop", "Stop", () => act("/api/cancel", { id: it.id })));
        if (it.status === "waiting") side.push(round("cross", "Remove from the list", () => act("/api/remove", { id: it.id })));
        if (over) { const b = round("chev", "Show the songs", () => unfold(r)); b.classList.add("get-fold"); b.setAttribute("aria-expanded", r.open); side.push(b); }
        if (it.status !== "waiting") side.push(round("dots", "More", ev => MD.menu(menuOf(r), side[side.length - 1])));
      } else if (type === "f") {
        side.push(btn("Try now", b => ask("/api/failed/fix", { id: it.id }, b), { main: true }), round("dots", "More", () => MD.menu(menuOf(r), side[1])));
      } else if (it.status === "running") side.push(round("stop", "Stop", () => go(type === "scdl" ? "scdl/stop" : "find/stop", {}).catch(lost)));
      else side.push(round("cross", "Remove from the list", () => menuOf(r)[0].run()));
      r.side.replaceChildren(...side);
    }
    if (type === "f") {                                // copies of it that were found elsewhere
      const sign = JSON.stringify([it.hints, it.looking]);
      if (r.hints !== sign) { r.hints = sign; const li = el("div"); if (it.looking || (it.hints || []).length) MD.hints(it, li); r.extra.replaceChildren(...li.childNodes); r.extra.hidden = !r.extra.childNodes.length; }
    } else if (type === "q") {
      if (r.open && !over) { r.open = false; r.extra.hidden = true; }
      if (r.open || r.big) songsOf(r);
    }
  }

  // ---- the songs of one download -------------------------------------------------------------------------------------
  function unfold(r) {
    r.open = !r.open; r.extra.hidden = !r.open;
    const b = r.side.querySelector(".get-fold"); if (b) { b.setAttribute("aria-expanded", r.open); b.title = r.open ? "Hide the songs" : "Show the songs"; b.setAttribute("aria-label", b.title); }
    if (r.open) { r.told = ""; songsOf(r); }
  }
  /** The one that's coming in now is shown big, with the covers of its songs joined into one picture. */
  function showBig(r, on) {
    if (on === !!r.big) return;
    r.big = on ? r.joined || (r.joined = MD.joined.make()) : null;
    r.li.classList.toggle("big", on); r.doing.hidden = !on; r.cover.box.hidden = on;
    if (!on) { r.joined.box.remove(); r.about.replaceWith(r.words, r.side); return; }
    r.about = el("div", "get-aside"); r.words.before(r.about); r.about.append(r.words, r.side);       // beside the picture, or under it
    r.li.prepend(r.big.box); r.told = "";
  }
  function drawBig(r) {
    const it = r.item.it, m = meter(), on = (m && m.songs || []).filter(s => !r.rows || r.rows.some(x => x.id === s.id)), many = r.rows ? r.rows.length : it.total || it.expect || 0;
    if (r.rows) r.big.set(r.rows, new Map(on.map(s => [s.id, s.p])), r.li.clientWidth - 2 * parseFloat(getComputedStyle(r.li).paddingLeft));
    const alone = m && (m.total || 0) <= many, titles = on.slice(0, 2).map(s => s.title);
    if (it.progress != null && !/…$/.test(it.latest || "") && it.latest !== "Music videos") put(r.line, part((it.done || 0) + " of " + songsWord(it.total || many), alone && m.left != null ? "about " + span(m.left) + " left" : ""));
    put(r.doing, part(titles.length ? (on.every(s => s.doing === "Converting") ? "Converting " : "Downloading ") + titles.join(" and ") + (on.length > 2 ? " and " + (on.length - 2) + " more" : "") : "", m && m.speed ? size(m.speed) + "/s" : "", m && m.retrying ? "trying " + songsWord(m.retrying) + " again" : ""));
  }
  /** One without a cover of its own (songs from here and there) gets a small one made of theirs. */
  function joinCover(r) {
    if (r.joinedOnce || !MD.joined) return;
    r.joinedOnce = true;
    go("getting/songs", { id: r.item.it.id }).then(a => { if (a.rows) MD.joined.small(r.cover.box, a.rows); }).catch(() => { r.joinedOnce = false; });
  }
  function songsOf(r) {
    const it = r.item.it, sign = [it.done, it.saved, it.status, it.total].join();
    if (r.told !== sign) {
      r.told = sign;
      go("getting/songs", { id: it.id }).then(a => {
        if (!a.rows || !(r.open || r.big)) return;
        r.rows = a.rows;
        if (r.big) drawBig(r);
        if (!r.open) return;
        if (!r.list) { r.list = el("ul", "get-in"); r.extra.replaceChildren(r.list); }
        r.songs = new Map();
        r.list.replaceChildren(...a.rows.map((s, i) => {
          const li = el("li"), no = el("span", "grey get-no", String(i + 1)), w = el("span", "get-words"), what = el("span", "grey get-time", s.state === "failed" ? "Needs you" : s.seconds ? clock(s.seconds) : "");
          w.append(el("b", "", s.title), el("span", "grey", (s.artists || []).join(", ")));
          if (s.state) { li.dataset.state = s.state; no.replaceChildren(icon(s.state === "done" ? "check" : "alert")); }
          li.append(no, w, what); r.songs.set(s.id, { li, no, what, i, s });
          return li;
        }));
        liveSongs(r);
      }).catch(() => {});
    } else liveSongs(r);
  }
  function liveSongs(r) {
    if (r.big) drawBig(r);
    if (!r.songs || !r.open) return;
    const now = new Map(((meter() || {}).songs || []).map(s => [s.id, s]));
    r.songs.forEach((x, id) => {
      if (x.s.state) return;
      const s = now.get(id), on = !!s;
      if (x.on !== on) { x.on = on; x.no.replaceChildren(on ? icon("spin", "spin") : String(x.i + 1)); x.li.dataset.state = on ? "on" : ""; }
      put(x.what, on ? s.p ? Math.round(s.p * 100) + "%" : s.doing || "" : x.s.seconds ? clock(x.s.seconds) : "");
    });
  }

  // ---- playing it, even while the rest is still on its way --------------------------------------------------------------
  let along = null;                   // { id, files, n }: more songs of this download join the player as they land
  function play(it) {
    const id = it.id, tries = { n: 0 };
    const go1 = () => go("getting/files", { id }).then(a => {
      const songs = (a.files || []).map(lib.find).filter(Boolean);
      if (songs.length) { lib.start(songs, 0); along = { id, files: new Set(songs.map(s => s.file)), n: it.landed }; return; }
      if (++tries.n > 12) return toast("It isn't in your library list yet. Try again in a moment.");
      if (a.files && a.files.length && tries.n === 3) lib.load(true);
      setTimeout(go1, 700);
    }).catch(lost);
    go1();
  }
  /** What came from SoundCloud has no number of its own: 0. */
  const cloudIt = () => ({ id: 0, landed: ((more() || {}).scdl || {}).landed || 0 }), playCloud = () => play(cloudIt());
  /** Nor has what came from other sites: -1. */
  const foundIt = () => ({ id: -1, landed: ((more() || {}).find || {}).landed || 0 }), playFound = () => play(foundIt());
  function joinIn() {
    if (!along || along.busy) return;
    const now = () => along.id === -1 ? foundIt() : along.id ? (st().queue || []).find(x => x.id === along.id) : cloudIt();
    const it = now(), q = lib.queue();
    if (!it || !q.list.some(s => along.files.has(s.file))) { along = null; return; }
    if (it.landed === along.n && (along.late || 0) < 1) return;
    const mine = along;
    mine.busy = true;
    go("getting/files", { id: it.id }).then(a => {
      const there = (a.files || []).filter(f => !mine.files.has(f)), songs = there.map(lib.find).filter(Boolean);
      if (along === mine && songs.length) { songs.forEach(s => mine.files.add(s.file)); lib.queue().list.push(...songs); if (MD.queueDrawn) MD.queueDrawn(); }
      mine.n = it.landed; mine.late = there.length - songs.length;
      mine.tries = mine.late && !songs.length ? (mine.tries || 0) + 1 : 0;
      return true;
    }).catch(() => false).then(ok => {
      mine.busy = false;
      if (!ok || along !== mine) return;
      // the last song lands as the download says it's done, and nothing is said after that: so it looks again by itself
      const more = (now() || {}).landed !== mine.n;
      if (more || mine.late > 0 && mine.tries < 15) { if (!more && mine.tries === 4) lib.load(true); setTimeout(joinIn, 700); }
    });
  }

  // ==== Drawing ==================================================================================================================
  const drawList = kit.rows(ul, makeRow, updateRow);
  const NONE = { all: ["Nothing here yet", "Paste a link above, or type a song. It shows up here while it downloads, and stays until you clear it."], down: ["Nothing is downloading", ""], need: ["Nothing needs you", "Songs that couldn't be downloaded wait here."], done: ["Nothing finished yet", ""] };
  function drawStrip() {
    const m = meter(), s = st(), on = !!m && body.dataset.page === "download";
    // one download on its own says all of this itself (showBig); with more behind it, this is about all of them together
    const coming = (s.queue || []).filter(x => /waiting|downloading/.test(x.status)), big = !!MD.joined && coming.some(x => x.status === "downloading" && canOpen(x));
    strip.hidden = !on || !(m.total > 1) || big && coming.length === 1;
    if (strip.hidden) return;
    sWatch.hidden = big;
    const left = m.left != null ? "about " + span(m.left) + " left" : "", lanes = s.lanes || options().at_once;
    put(sWords, [m.total > 1 ? num(m.done) + " of " + songsWord(m.total) : "1 song", left, m.speed ? size(m.speed) + "/s" : "", m.total > 1 && lanes > 1 ? lanes + " at once" : "", m.retrying ? "trying " + songsWord(m.retrying) + " again" : ""].filter(Boolean).join(" · "));
    sMeter.classList.toggle("unknown", m.share == null);
    sMeter.firstChild.style.transform = m.share == null ? "" : "scaleX(" + m.share.toFixed(3) + ")";
  }
  function drawGuard() {
    const s = st(), r = room(), su = s.setup || {}, waits = (s.queue || []).filter(x => x.status === "waiting").length;
    let t = "", l = "", go = false;
    if (su.state === "needs" || su.state === "running") { t = su.state === "needs" ? "One-time setup is needed" : "Setting things up"; l = su.state === "needs" ? (PHONE ? "On the PC, click" : "Click") + " Set up in Settings, under Downloads. It installs everything by itself." : (su.step || "Starting…") + " Downloads start when it's done."; go = su.state === "needs"; }
    else if (r.gone) { t = r.stop + "."; l = (waits ? "Downloads wait, and carry on by themselves when it's back." : "Plug it in, or choose another music folder in Settings" + (PHONE ? " on the PC." : ".")); go = true; }
    else if (r.stop) { t = r.stop + "."; l = "Only " + size(r.free) + " free. " + (waits ? "Downloads wait, and carry on by themselves when there's space." : "Free up some space first."); go = true; }
    else if (s.youtube_rests) { t = "YouTube asked for a break."; l = options().auto_retry ? "I look for the songs it turns down on SoundCloud and Bandcamp, and try them on YouTube again " + s.youtube_rests + "." : "Songs it turns down wait under Needs you. You can try them again " + s.youtube_rests + " or later."; }
    else if (r.tight) { t = "Space is running low."; l = size(r.free) + " free" + (r.drive ? " on " + r.drive : "") + ". That's about " + songsWord(Math.max(1, Math.floor((r.free - 7e8) / (SONG * MP3) / 100) * 100)) + "."; }
    guard.hidden = !t; put(gTitle, t); put(gLine, l); gBtn.hidden = !go || PHONE;
    guard.classList.toggle("calm", !!t && !r.stop && su.state !== "needs");
  }
  function draw() {
    optionsSay(); paintGo(); drawGuard(); joinIn();
    if (shown && shown.changed) shown.changed();
    if (body.dataset.page !== "download") return;
    const all = items(), s = st(), held = (s.held || []).length, stuck = MD.stuck ? MD.stuck() : 0;
    const n = { all: 0, down: 0, need: held + stuck, done: 0 };
    all.forEach(x => { if (x.type !== "find" || x.tab !== "need") n[x.tab]++; });       // a note about a try that brought nothing isn't one more song
    TABS.forEach(([id]) => { put(tabBtn[id].n, id !== "all" && n[id] ? num(n[id]) : ""); });
    tabBtn.need.classList.toggle("has", n.need > 0);
    const failed = all.filter(x => x.type === "f").length, list = all.filter(x => tab === "all" || x.tab === tab);
    drawList(list);
    const also = tab === "all" || tab === "need";
    others.hidden = !also || !(held + stuck);
    byAlbum.hidden = fixAll.hidden = !(also && failed > 1); clearFailed.hidden = !(tab === "need" && failed > 1); clear.hidden = !(tab !== "need" && tab !== "down" && all.some(x => x.tab === "done"));
    none.hidden = !!list.length || !others.hidden;
    put(nTitle, NONE[tab][0]); put(nWords, NONE[tab][1]);
    drawStrip();
  }
  const pace = MD.onPace;
  MD.onPace = () => { if (pace) pace(); drawStrip(); if (body.dataset.page === "download") [...openRows()].forEach(liveSongs); };
  const openRows = () => kit.rows.of(ul).filter(r => r.open || r.big);
  MD.draws.push(draw);
  MD.redraw = draw;
  document.addEventListener("md-page", draw);

  // ==== For the rest of the app =====================================================================================================
  MD.get = {
    /** Put a link or a name in the box, as if you had typed it. */
    take(text) { if (body.dataset.page !== "download") goTo("download"); scrollTo({ top: 0 }); box.value = String(text || "").trim(); was = "\0"; typed(true); if (read().kind === "name") goBtn.click(); else box.focus({ preventScroll: true }); },
    add: text => post("/api/add", { text, format: formatNow(), videos: $("alsoVideos").checked }),
    failedMenu, later, play, playCloud, playFound, cover, address, bySong, cloudGo, kindOf, isSpotify, isCloud, isLink, start: () => goBtn.click(), room, box
  };
  if (MD.newer) MD.newer.look = text => MD.get.take(text);
  typed(); draw();
  if (!served) { none.hidden = false; put(nTitle, NONE.all[0]); put(nWords, NONE.all[1]); }
})();
