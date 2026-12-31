// The music-player layout: your library in the menu on the left (Search, Songs, Albums, Artists, Playlists),
// playlists as pictures, a Search page with things to browse, the queue beside the big player, and
// Settings sorted into tabs with a search box. sonora.css dresses it. The phone page keeps its own menu.
(function () {
  "use strict";
  const MD = window.MD, { $, el, icon, put, post, goTo } = MD, body = document.body, lib = MD.lib;
  const PHONE = !!window.ON_PHONE || document.documentElement.classList.contains("phone");
  const plain = t => String(t || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/\s+/g, " ").trim();
  const songsWord = n => MD.plural ? MD.plural(n, "song") : n + (n === 1 ? " song" : " songs");

  // ==== Settings in tabs ===================================================================================
  const CATS = [["general", "General", "sliders"], ["downloads", "Downloads", "down"], ["files", "Library & files", "folder"],
    ["playback", "Playback & lyrics", "note"], ["ai", "AI", "spark"], ["devices", "Phone & backup", "drive"], ...(window.ON_PHONE ? [] : [["about", "About", "info"]])];
  const WHERE = {
    "Opening the app": "general", "Launch animation": "general", "Start button": "general", "Animations": "general", "Colours": "general", "Album covers": "general",
    "By itself": "downloads", "YouTube": "downloads", "Small offers": "downloads", "Downloads": "downloads", "Songs I already have": "downloads", "Music videos": "downloads", "Suggestions": "downloads",
    "Filing": "files", "File names": "files",
    "Listening": "playback", "Discord": "general", "Words": "playback", "What is this song?": "playback",
    "AI helper": "ai",
    "About Nightsung": "about", "What's new": "about",
    "Phone": "devices", "Backup": "devices", "Take your music with you": "devices"
  };
  const rowsBox = $("controlRows");
  MD.newSettings = () => apply();               // a part came later (studio.js)
  const panels = [["presetTitle", "general"], ["libTitle", "files"], ["engTitle", "downloads"], ["comesTitle", "downloads"]]
    .map(([id, cat]) => { const p = document.querySelector('main > .left > section[aria-labelledby="' + id + '"]'); if (p) p.dataset.cat = cat; return p; }).filter(Boolean);
  let cat = MD.kept ? MD.kept("set-tab", "general") : "general";
  if (!CATS.some(c => c[0] === cat)) cat = "general";

  const top = el("section", "set-top for-controls"), findBox = el("label", "set-find"), find = el("input"), tabs = el("nav", "tabs set-tabs"), none = el("p", "grey set-none");
  top.setAttribute("aria-label", "Settings");
  const words = el("div", "set-words");
  words.append(el("h2", "", "Settings"), el("p", "grey", "Changes save by themselves"));
  find.type = "search"; find.placeholder = "Search settings"; find.setAttribute("aria-label", "Search settings"); find.autocomplete = "off"; find.spellcheck = false;
  findBox.append(icon("look"), find);
  tabs.setAttribute("aria-label", "Kinds of settings");
  CATS.forEach(([id, name, pic]) => {
    const b = el("button"); b.type = "button"; b.dataset.cat = id; b.append(icon(pic), el("span", "", name));
    b.addEventListener("click", () => { cat = id; if (MD.keep) MD.keep("set-tab", id); find.value = ""; apply(); });
    tabs.appendChild(b);
  });
  none.hidden = true; none.textContent = "No settings match that.";
  top.append(words, findBox, tabs, none);
  const left = document.querySelector("main > .left");
  if (left) left.before(top);

  function kindOf(sec) {
    if (sec.dataset.cat) return sec.dataset.cat;
    const h = sec.querySelector(":scope > h3");
    sec.dataset.cat = (h && WHERE[h.textContent.trim()]) || "general";
    return sec.dataset.cat;
  }
  const groups = () => [...panels, ...(rowsBox ? rowsBox.children : [])].filter(n => n.tagName === "SECTION" || n.classList.contains("choices"));
  const rowsOf = n => n.parentNode === rowsBox ? [...n.children].filter(c => !/^(H3|DATALIST|P)$/.test(c.tagName)) : [];
  function apply() {
    const q = plain(find.value);
    let seen = 0;
    groups().forEach(n => {
      const c = kindOf(n), rows = rowsOf(n);
      if (!q) { n.classList.toggle("cat-off", c !== cat); rows.forEach(r => r.classList.remove("cat-off")); if (c === cat) seen++; return; }
      const h = n.querySelector(":scope > h3, :scope h2"), titleHit = h && plain(h.textContent).includes(q);
      let any = !!titleHit;
      if (rows.length) rows.forEach(r => { const hit = titleHit || plain(r.textContent).includes(q); r.classList.toggle("cat-off", !hit); any = any || hit; });
      else any = any || plain(n.textContent).includes(q);
      n.classList.toggle("cat-off", !any);
      if (any && !n.hidden) seen++;
    });
    tabs.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", !q && b.dataset.cat === cat));
    tabs.classList.toggle("dim", !!q);
    none.hidden = !q || seen > 0;
    body.dataset.setCat = q ? "find" : cat;
  }
  /** Opens Settings at one thing in it (its id): the kind it's under, and then the thing itself. */
  MD.settings = id => {
    goTo("controls");
    const x = $(id), under = x && groups().find(n => n.contains(x));
    if (!under) return;
    cat = kindOf(under); find.value = ""; apply();
    x.scrollIntoView({ block: x === under ? "start" : "center" });
    x.focus({ preventScroll: true });
  };
  // ---- Right-click menu: a switch for each thing it can show (kept on this PC, like the other look choices) ----
  WHERE["Right-click menu"] = WHERE["Right-click: Edit & organize"] = "general";
  if (rowsBox && MD.menuParts) {
    const subRows = [];
    const menuRow = ([key, title, help], sub) => {
      const row = el("label", "set" + (sub ? " menu-subrow" : "")), words = el("span", "grow"), sw = el("span", "switch"), box = el("input");
      box.type = "checkbox"; box.setAttribute("role", "switch");
      box.checked = MD.kept("menu-" + key, "1") !== "0";
      words.append(el("b", "", title), el("span", "grey", help || ""));
      sw.append(box, el("i"));
      row.append(words, sw);
      box.addEventListener("change", () => { MD.keep("menu-" + key, box.checked ? "1" : "0"); if (key === "tools") dimTools(); });
      if (sub) subRows.push([row, box]);
      return row;
    };
    const dimTools = () => { const on = MD.kept("menu-tools", "1") !== "0"; subRows.forEach(([r, b]) => { r.classList.toggle("off", !on); b.disabled = !on; }); };
    const play = el("section", "choices"), tools = el("section", "choices");
    play.append(el("h3", "", "Right-click menu"), el("p", "grey set-note", "What shows when you right-click a song, an album or an artist. Play is always there."),
      ...MD.menuParts.play.map(p => menuRow(p)));
    tools.append(el("h3", "", "Right-click: Edit & organize"), el("p", "grey set-note", "The tools that change your files sit in their own menu, so they're never clicked by accident."),
      ...MD.menuParts.tools.map((p, i) => menuRow(p, i > 0)));
    rowsBox.append(play, tools);
    dimTools();
  }
  find.addEventListener("input", apply);
  find.addEventListener("keydown", ev => { if (ev.key === "Escape" && find.value) { ev.stopPropagation(); find.value = ""; apply(); } });
  if (rowsBox) new MutationObserver(apply).observe(rowsBox, { childList: true });
  apply();

  // ==== Feels like a program: no browser right-click menu (Back, Print, Inspect), no Print or page source keys ======
  if (!PHONE) {
    addEventListener("contextmenu", ev => {           // runs after the app's own right-click menus
      if (ev.defaultPrevented) return;
      const t = ev.target;
      if (t.closest && t.closest("input:not([type=range]):not([type=checkbox]), textarea, pre, [contenteditable]")) return;
      if (String(getSelection())) return;
      ev.preventDefault();
    });
    addEventListener("keydown", ev => {
      const k = String(ev.key || "").toLowerCase();
      if ((ev.ctrlKey || ev.metaKey) && !ev.altKey && (k === "p" || k === "u")) ev.preventDefault();
      if (k === "f7") ev.preventDefault();             // caret browsing
    });
  }

  if (PHONE || !lib) return;          // the rest is for the PC's menu on the left

  // ==== The menu on the left: Search, Songs, Albums, Artists, Playlists, Liked songs =========================
  const listsBtn = document.querySelector('.bar button[data-lib="lists"]');
  if (listsBtn && !document.querySelector('.bar button[data-lib="liked"]')) {
    const b = el("button", "side-only lib-side"); b.type = "button"; b.dataset.lib = "liked";
    b.append(icon("heart"), el("span", "", "Liked songs"));
    listsBtn.after(b);
  }
  const side = [...document.querySelectorAll(".bar button[data-lib]")];
  let mine = false;
  const groupOf = v => ["songs", "albums", "artists"].includes(v) ? v : "songs";
  function openLib(view, inside) {
    if (view === "liked" && !inside) return openLiked();
    body.dataset.lib = view;
    MD.likedShown = view === "liked";
    lib.show({ group: groupOf(view), inside: inside || null, find: "" });
    mine = true;
    if (body.dataset.page !== "library") goTo("library"); else { mine = false; mark(); }
    if (view === "lists") drawLists(true);
    if (view === "search") setTimeout(() => $("libFind").focus(), 60);
  }
  side.forEach(b => b.addEventListener("click", () => openLib(b.dataset.lib)));
  function mark() {
    const here = body.dataset.page === "library" ? body.dataset.lib : "";
    side.forEach(b => { if (b.dataset.lib === here) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current"); });
  }
  MD.libView = view => { body.dataset.lib = view; MD.likedShown = view === "liked"; mark(); if (view === "lists") drawLists(); };      // trail.js: back to it
  document.addEventListener("md-page", () => {
    if (body.dataset.page === "library" && !mine) {             // came from somewhere else, like an artist on Home
      const st = lib.state();
      body.dataset.lib = st.group;
    }
    mine = false; mark();
  });
  body.dataset.lib = body.dataset.lib || lib.state().group;
  mark();

  // ==== The menu folds: the ☰ button makes it a strip of icons; Library, Tools and Playlists fold away ==========
  const sideBar = document.querySelector(".bar"), nav = sideBar && sideBar.querySelector(".tabs"), root = document.documentElement;
  if (sideBar && nav) {
    const burger = el("button", "btn round side-burger");
    burger.type = "button"; burger.append(icon("lines"));
    sideBar.querySelector("h1").after(burger);
    // Settings, the moon and the heart sit together at the bottom, so folding Tools never hides Settings
    const foot = el("div", "side-foot"), setOld = nav.querySelector('[data-go="controls"]');
    const setBtn = el("button", "btn round side-set");
    setBtn.type = "button"; setBtn.dataset.go = "controls"; setBtn.title = "Settings"; setBtn.setAttribute("aria-label", "Settings");
    setBtn.append(icon("sliders"));
    setBtn.addEventListener("click", () => goTo("controls"));
    if (setOld) setOld.classList.add("side-hide");
    foot.append(...[$("themeBtn"), setBtn, sideBar.querySelector("[data-start]")].filter(Boolean));
    sideBar.append(foot);
    const names = () => nav.querySelectorAll("button");
    const strip = matchMedia("(min-width: 621px) and (max-width: 1040px)");      // a narrow window: the menu is pictures only (musicapp.css)
    function named() {                        // pictures only: each says its name when you point at it
      const on = strip.matches || root.classList.contains("side-rail");
      names().forEach(b => { const name = [...b.children].filter(n => n.tagName === "SPAN").map(n => n.textContent).join(" ").trim() || b.textContent.trim(); if (on) b.title = b.title || name; else if (b.title === name) b.removeAttribute("title"); });
    }
    strip.addEventListener("change", named);
    function rail(on) {
      root.classList.toggle("side-rail", on);
      MD.keep("side-rail", on ? "1" : "0");
      burger.title = on ? "Show the menu" : "Make the menu smaller";
      burger.setAttribute("aria-label", burger.title);
      burger.setAttribute("aria-expanded", String(!on));
      named();
    }
    burger.addEventListener("click", () => rail(!root.classList.contains("side-rail")));
    rail(MD.kept("side-rail", "0") === "1");

    // a caret on each heading folds what's under it, and it stays folded next time
    const folded = key => MD.kept("side-fold-" + key, "0") === "1";
    function foldable(label, key, apply) {
      label.classList.add("side-fold");
      label.removeAttribute("aria-hidden");
      label.setAttribute("role", "button"); label.tabIndex = 0;
      if (!label.querySelector(".fold-caret")) label.append(icon("chev", "fold-caret"));
      const set = shut => { label.setAttribute("aria-expanded", String(!shut)); label.title = shut ? "Show" : "Hide"; apply(shut); };
      const flip = () => { const shut = !folded(key); MD.keep("side-fold-" + key, shut ? "1" : "0"); set(shut); };
      label.addEventListener("click", flip);
      label.addEventListener("keydown", ev => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); flip(); } });
      set(folded(key));
    }
    [...nav.querySelectorAll(":scope > .side-label")].forEach(label => {
      const key = plain(label.textContent), group = [];
      for (let n = label.nextElementSibling; n && !n.classList.contains("side-label") && n.id !== "sideLists"; n = n.nextElementSibling) group.push(n);
      foldable(label, key, shut => group.forEach(n => n.classList.toggle("fold-off", shut)));
    });
    MD.sideFold = (label, box) => foldable(label, "playlists", shut => box.classList.toggle("folded", shut));
  }

  // what the Library page shows on top of the songs: the playlists, or things to browse
  let songCount = -1;
  MD.libDrawn = () => {
    const st = lib.state(), v = body.dataset.lib, plainView = !st.inside && !st.artist;
    const listing = v === "lists" && plainView, browsing = v === "search" && plainView && !st.find;
    $("libPage").classList.toggle("listing", listing);
    $("libPage").classList.toggle("browsing", browsing);
    $("libPage").dataset.view = v || "";
    $("libLists").hidden = !listing; $("libBrowse").hidden = !browsing;
    if (listing) { put($("libTitle"), "Playlists"); put($("libLine"), lists ? lists.length + (lists.length === 1 ? " playlist" : " playlists") : ""); }
    if (v === "search" && plainView) { put($("libTitle"), "Search"); if (browsing) put($("libLine"), "Browse all"); }
    const n = lib.songs().length;
    if (n !== songCount) { songCount = n; browsed = -1; drawSideLists(); if (listing) drawLists(); }
    if (browsing) drawBrowse();
  };

  // ==== Playlists =======================================================================================
  let lists = null, asked = 0;
  function getLists(force) {
    if (!MD.served) return Promise.resolve([]);
    if (lists && !force && Date.now() - asked < 20000) return Promise.resolve(lists);
    asked = Date.now();
    return post("/api/more/lists", {}).then(r => { lists = (r && r.lists) || []; drawSideLists(); return lists; }).catch(() => lists || []);
  }
  const songsOf = p => p.files.map(f => lib.find(f)).filter(Boolean);
  /** A playlist's own picture, when it has one (covers.js, or from Spotify). */
  MD.listCover = p => "/api/listcover?t=" + encodeURIComponent(MD.ART) + "&id=" + encodeURIComponent(p.id) + "&v=" + p.cover;
  function mosaic(files, p) {
    const box = el("div", "art mosaic"), pics = [], albums = new Set();
    if (p && p.cover) { const img = el("img"); img.alt = ""; img.draggable = false; img.loading = "lazy"; img.src = MD.listCover(p); img.onerror = () => img.remove(); box.append(icon("list"), img); return box; }
    for (const f of files) {
      const s = lib.find(f);
      if (s && s.flags & 1 && !albums.has(plain(s.album || s.file))) { albums.add(plain(s.album || s.file)); pics.push(s); }
      if (pics.length === 4) break;
    }
    const use = pics.length === 4 ? pics : pics.slice(0, 1);
    box.classList.toggle("four", use.length === 4);
    box.appendChild(icon("list"));
    use.forEach(s => { const img = el("img"); img.alt = ""; img.draggable = false; img.loading = "lazy"; img.src = lib.address("art", s.file); img.onerror = () => img.remove(); box.appendChild(img); });
    return box;
  }
  function openList(p) {
    const set = new Set(p.files);
    openLib("lists", { name: p.name, kind: "Playlist", picture: p.cover ? MD.listCover(p) : "", order: p.files, of: s => set.has(s.file) });
  }
  function playList(p, mix) {
    const s = songsOf(p);
    if (!s.length) return MD.toast("Its songs aren't here any more.");
    lib.start(s, mix ? Math.floor(Math.random() * s.length) : 0);
  }
  function forget(p) {
    MD.sure("Remove “" + p.name + "”?", "Only the playlist goes. Its songs stay.", "Remove").then(y => {
      if (y) post("/api/more/lists/forget", { id: p.id }).then(() => getLists(true)).then(() => drawLists()).catch(MD.lost);
    });
  }
  const listItems = p => [{ icon: "play", words: "Play", run: () => playList(p) }, { icon: "shuffle", words: "Shuffle", run: () => playList(p, true) },
    { icon: "list", words: "See the songs", run: () => openList(p) },
    ...(MD.copies && p.spotify ? ["-", ...MD.copies.items(p)] : []), "-",
    ...(MD.covers ? [{ icon: "pic", words: "Design a cover…", run: () => MD.covers.forList(p, songsOf(p)) }] : []),
    ...(MD.kit ? [{ icon: "pen", words: "Rename…", run: () => MD.kit.typed("Rename the playlist", "", p.name, "Rename", name => post("/api/more/lists/rename", { id: p.id, name }).then(r => { getLists(true).then(() => drawLists()); return r; })) }] : []),
    { icon: "bin", words: "Remove playlist", run: () => forget(p) }];
  const under = p => "Playlist · " + songsWord(p.files.length) + (p.missing ? " · " + p.missing + " missing" : "");
  /** The first tile of the page: bring one over from Spotify (copylists.js). */
  function copyCard() {
    const c = el("button", "l-card copy-card"), a = el("span", "art"), w = el("span", "words"), t = el("span"); c.type = "button"; a.append(icon("down")); t.append(el("span", "name", "Copy from Spotify"), el("span", "by", "Your playlists, brought over")); w.append(t); c.append(a, w); c.addEventListener("click", () => MD.copies.open()); return c;
  }
  const extraCards = () => MD.copies ? [copyCard()] : [];
  function drawLists(force) {
    getLists(force).then(all => {
      const box = $("libLists");
      if (!all.length) {
        const e = el("div", "empty grey");
        e.append(el("p", "", "No playlists yet."), el("p", "", "Ask AI can make one for you, and any list of songs has a Save as a playlist button. Right-click a song and choose Add to playlist."));
        box.replaceChildren(likedCard(), ...extraCards(), e); MD.libDrawn(); return;
      }
      box.replaceChildren(likedCard(), ...extraCards(), ...all.map(p => {
        const c = el("div", "l-card"), go = el("button", "l-play"), dots = el("button", "dots");
        c.tabIndex = 0; c.setAttribute("role", "button"); c.setAttribute("aria-label", "Open " + p.name); c.title = p.name;
        go.type = "button"; go.title = "Play"; go.setAttribute("aria-label", "Play " + p.name); go.appendChild(icon("play"));
        go.addEventListener("click", ev => { ev.stopPropagation(); playList(p); });
        dots.type = "button"; dots.title = "More"; dots.setAttribute("aria-label", "More for " + p.name); dots.appendChild(icon("dots"));
        dots.addEventListener("click", ev => { ev.stopPropagation(); MD.menu(listItems(p), dots); });
        const pic = mosaic(p.files, p); pic.appendChild(go);
        const words = el("div", "words"), text = el("div");
        text.append(el("div", "name", p.name), el("div", "by", under(p)));
        words.append(text, dots);
        c.append(pic, words);
        c.addEventListener("click", () => openList(p));
        c.addEventListener("keydown", ev => { if (ev.target === c && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); openList(p); } });
        MD.right(c, () => listItems(p));
        return c;
      }));
      MD.libDrawn();
    });
  }
  function drawSideLists() {
    const box = $("sideLists");
    if (!box) return;
    box.hidden = !lists || !lists.length;
    if (box.hidden) return;
    const head = el("p", "side-label", "Playlists");
    if (MD.sideFold) MD.sideFold(head, box);
    box.replaceChildren(head, ...lists.slice(0, 30).map(p => {
      const b = el("button", "side-list"), w = el("span", "words");
      b.type = "button"; b.title = p.name;
      w.append(el("b", "", p.name), el("small", "", "Playlist · " + songsWord(p.files.length)));
      b.append(mosaic(p.files, p), w);
      b.addEventListener("click", () => openList(p));
      MD.right(b, () => listItems(p));
      return b;
    }));
  }
  MD.lists = { get: getLists, open: openList, play: playList, mosaic, liked: openLiked };   // for your profile (profile.js)
  setTimeout(() => getLists(true), 1200);
  addEventListener("focus", () => getLists());

  // ==== Liked songs: a page of their own, newest first ====================================================
  const likedSet = () => (MD.liked ? MD.liked() : new Set());
  function openLiked() {
    openLib("liked", { name: "Liked songs", kind: "Playlist", liked: true, get order() { return [...likedSet()].reverse(); }, of: s => likedSet().has(s.file) });
  }
  MD.openLiked = openLiked;
  function likedCard() {
    const c = el("div", "l-card liked-card"), go = el("button", "l-play"), pic = el("div", "art mosaic liked-art"), words = el("div", "words"), text = el("div");
    c.tabIndex = 0; c.setAttribute("role", "button"); c.setAttribute("aria-label", "Open Liked songs"); c.title = "Liked songs";
    go.type = "button"; go.title = "Play"; go.setAttribute("aria-label", "Play Liked songs"); go.appendChild(icon("play"));
    go.addEventListener("click", ev => { ev.stopPropagation(); const f = [...likedSet()].reverse().map(x => lib.find(x)).filter(Boolean); if (f.length) lib.start(f, 0); else MD.toast("No liked songs yet."); });
    pic.append(icon("heart"), go);
    text.append(el("div", "name", "Liked songs"), el("div", "by", "Playlist · " + songsWord(likedSet().size)));
    words.append(text);
    c.append(pic, words);
    c.addEventListener("click", openLiked);
    c.addEventListener("keydown", ev => { if (ev.target === c && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); openLiked(); } });
    return c;
  }

  // ==== Add to playlist, from the right-click menu ========================================================
  MD.playlistsFresh = () => { asked = 0; getLists().then(() => { if (body.dataset.lib === "lists") drawLists(); }); };
  MD.openLists = () => openLib("lists");
  MD.playlistChoices = (songs, name) => {
    const x = MD.extra, files = songs.map(s => s.file);
    return [
      x && { icon: "lines", words: "New playlist…", run: () => { x.saveList(songs, name); setTimeout(() => getLists(true), 1500); } },
      lists && lists.length && "-",
      ...(lists || []).slice(0, 40).map(p => {
        const all = files.every(f => p.files.includes(f));
        return { icon: all ? "check" : "list", words: p.name, run: () => all ? MD.toast("Already in “" + p.name + "”.") :
          post("/api/more/lists/add", { id: p.id, files }).then(r => { MD.toast(r.message || (r.ok ? "Added." : "It couldn't be added.")); return getLists(true); }).then(() => drawLists()).catch(MD.lost) };
      })
    ];
  };

  // ==== Search: a big box, and kinds of music to browse ====================================================
  const firstGenre = s => String(s.genre || "").split(/[;,/]/)[0].trim();
  const yearOf = s => parseInt(String(s.year || "").slice(0, 4), 10) || 0;
  let browsed = -1;
  function drawBrowse() {
    const all = lib.songs();
    if (browsed === all.length) return;
    browsed = all.length;
    const tiles = [];
    const genres = new Map(), decades = new Map();
    all.forEach(s => {
      const g = firstGenre(s); if (g) { const k = plain(g); if (!genres.has(k)) genres.set(k, { name: g, n: 0 }); genres.get(k).n++; }
      const y = yearOf(s); if (y > 1900) { const d = Math.floor(y / 10) * 10; decades.set(d, (decades.get(d) || 0) + 1); }
    });
    [...genres.entries()].sort((a, b) => b[1].n - a[1].n).slice(0, 24)
      .forEach(([k, g]) => tiles.push({ name: g.name, n: g.n, kind: "Genre", of: s => plain(firstGenre(s)) === k }));
    [...decades.entries()].sort((a, b) => b[0] - a[0])
      .forEach(([d, n]) => tiles.push({ name: d + "s", n, kind: "Decade", of: s => Math.floor(yearOf(s) / 10) * 10 === d }));
    const films = all.filter(s => s.video).length;
    if (films) tiles.push({ name: "Music videos", n: films, kind: "Songs with a video", of: s => !!s.video });
    const box = $("libBrowse");
    if (!tiles.length) { box.replaceChildren(el("p", "grey", all.length ? "Type above to find songs, albums and artists." : "")); return; }
    const shown = new Set();
    box.replaceChildren(...tiles.map(t => {
      const b = el("button", "b-tile");
      b.type = "button";
      const words = el("span", "words"), mine = all.filter(t.of);
      words.append(el("b", "", t.name), el("small", "", songsWord(t.n)));
      // a cover from inside, one that no other tile shows yet when there is one
      const own = mine.filter(s => s.flags & 1), pick = own.find(s => !shown.has(s.album || s.file)) || own[0] || mine[0];
      if (pick) shown.add(pick.album || pick.file);
      const pic = lib.art(pick), img = pic.querySelector("img");
      if (img) { img.loading = "lazy"; img.src = img.dataset.src; img.removeAttribute("data-src"); }
      b.append(words, pic);
      b.addEventListener("click", () => { lib.show({ group: "songs", inside: { name: t.name, kind: t.kind, of: t.of }, find: "" }); });
      return b;
    }));
  }

  // ==== The queue beside the big player ======================================================================
  const p = lib.parts, card = $("cardNow"), stage = $("stage");
  if (!p || !card) return;
  const qSide = el("div", "queue-side"), qHead = el("div", "q-head"), qList = el("div", "q-list"), qClear = el("button", "btn small quiet");
  qClear.type = "button"; qClear.textContent = "Clear up next";
  qClear.addEventListener("click", () => { lib.clearNext(); drawQueue(); });
  qHead.append(el("h3", "", "Queue"), qClear);
  qSide.append(qHead, qList);
  card.appendChild(qSide);

  const showWords = MD.button("round-btn", "words", "Lyrics", () => side_("words"));
  const showQueue = MD.button("round-btn", "queue", "Queue", () => side_("queue"));
  const ends = $("player").querySelector(".ends");
  showWords.dataset.opens = showQueue.dataset.opens = "big";
  if (ends) { ends.insertBefore(showWords, p.mute || null); ends.insertBefore(showQueue, p.mute || null); }
  function side_(what) {
    const big = lib.big(), q = body.classList.contains("q-on");
    if (big && (what === "queue") === q) { p.cover.click(); return; }      // the same button again puts it away
    body.classList.toggle("q-on", what === "queue");
    if (MD.np) MD.np.look(what);
    if (!big) p.cover.click();
    drawQueue(); pressed();
  }
  function pressed() {
    const big = lib.big(), q = body.classList.contains("q-on");
    showWords.setAttribute("aria-pressed", big && !q);
    showQueue.setAttribute("aria-pressed", big && q);
  }
  new MutationObserver(() => { pressed(); if (lib.big() && body.classList.contains("q-on")) drawQueue(); })
    .observe(stage, { attributes: true, attributeFilter: ["class", "hidden"] });

  function qRow(s, i, cls) {
    const r = el("div", "q-row" + (cls ? " " + cls : "")), w = el("div", "words");
    r.tabIndex = 0; r.setAttribute("role", "button"); r.title = s.title + (s.artist ? "\n" + s.artist : "");
    w.append(el("b", "", s.title), el("span", "", s.artist || ""));
    r.append(lib.art(s, "q-art"), w, el("span", "len", s.seconds ? MD.clock(s.seconds) : ""));
    const img = r.querySelector("img[data-src]"); if (img) { img.src = img.dataset.src; img.removeAttribute("data-src"); }
    if (cls !== "now") {
      r.addEventListener("click", () => lib.jump(i));
      r.addEventListener("keydown", ev => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); lib.jump(i); } });
    }
    MD.right(r, () => lib.songItems(s));
    return r;
  }
  function drawQueue() {
    if (!body.classList.contains("q-on")) return;
    const { list, at, shuffle, mixed } = lib.queue(), out = [];
    const past = (shuffle ? mixed : list.map((_, i) => i).slice(0, Math.max(0, at))).slice(-8);
    if (past.length) { out.push(el("p", "q-label", "Played")); past.forEach(i => list[i] && out.push(qRow(list[i], i, "past"))); }
    if (list[at]) { out.push(el("p", "q-label", "Now playing")); out.push(qRow(list[at], at, "now")); }
    const next = shuffle ? list.map((_, i) => i).filter(i => i !== at && !mixed.includes(i)) : list.map((_, i) => i).slice(at + 1);
    out.push(el("p", "q-label", next.length ? "Up next" + (shuffle ? " · shuffled, so any of these can come next" : "") : "Nothing else is queued."));
    next.slice(0, 80).forEach(i => out.push(qRow(list[i], i)));
    if (next.length > 80) out.push(el("p", "grey q-more", "and " + songsWord(next.length - 80) + " more"));
    qClear.hidden = !next.length;
    qList.replaceChildren(...out);
    const now = qList.querySelector(".now"); if (now) now.scrollIntoView({ block: "center" });
  }
  ["loadstart", "play"].forEach(e => lib.media.addEventListener(e, () => { if (lib.big()) drawQueue(); }));
  MD.queueDrawn = drawQueue;
  pressed();

  // ==== A fuller player: speed, sound presets, a control deck on the big view, more keys ===================
  const media = lib.media, bar = $("player"), clock = MD.clock || (t => Math.floor(t / 60) + ":" + String(Math.floor(t % 60)).padStart(2, "0"));
  const SPEEDS = [0.75, 1, 1.25, 1.5, 2];
  // each sound: its name, and how much louder or softer (dB) each of the ten bands gets
  const BANDS = [31, 62, 125, 250, 500, 1000, 2000, 4000, 8000, 16000];
  const SOUNDS = { flat: ["Normal", [0, 0, 0, 0, 0, 0, 0, 0, 0, 0]], bass: ["More bass", [6, 6, 5, 2, 0, 0, 0, -1, -1, -1]], voice: ["Clear voices", [-4, -3, -2, 0, 2, 4, 4, 3, 1, 0]],
    bright: ["Brighter", [-1, -1, -1, 0, 0, 0, 1, 3, 5, 5]], warm: ["Warm", [3, 3, 3, 2, 1, 1, 0, -2, -3, -3]], night: ["Late night (softer highs)", [1, 1, 1, 0, 0, 0, -2, -4, -6, -7]],
    hiphop: ["Hip-hop", [5, 5, 4, 1, -1, 0, 1, 1, 2, 2]], electro: ["Electronic", [5, 4, 2, 0, -2, 0, 1, 2, 4, 4]], rock: ["Rock", [4, 3, 1, -1, -2, 0, 2, 3, 4, 4]],
    acoustic: ["Acoustic", [2, 2, 2, 1, 1, 0, 1, 2, 2, 1]], small: ["Small speakers", [-6, -2, 3, 4, 2, 0, 1, 2, 2, 1]] };
  const kept_ = (k, d) => MD.kept ? MD.kept(k, d) : d, keep_ = (k, v) => { if (MD.keep) MD.keep(k, v); };
  let speed = +kept_("speed", "1") || 1, sound = kept_("sound", "flat");
  if (!SPEEDS.includes(speed)) speed = 1;
  // your own: "own" is where the sliders are now, and "own:…" are the ones you saved under a name
  const tenOf = v => Array.isArray(v) && v.length === 10 ? v.map(x => Math.max(-12, Math.min(12, +x || 0))) : null;
  let own = null, saved = {};
  try { own = tenOf(JSON.parse(kept_("sound-own", "null"))); Object.entries(JSON.parse(kept_("sounds-saved", "{}"))).forEach(([n, v]) => { if (tenOf(v)) saved[n] = tenOf(v); }); } catch (e) { /* none yet */ }
  const isSound = k => !!SOUNDS[k] || k === "own" && !!own || k.startsWith("own:") && !!saved[k.slice(4)];
  const soundName = k => SOUNDS[k] ? SOUNDS[k][0] : k === "own" ? "Your own" : k.slice(4), gainsOf = k => SOUNDS[k] ? SOUNDS[k][1] : k === "own" ? own : saved[k.slice(4)];
  if (!isSound(sound)) sound = "flat";
  const speedWord = s => (s === 1 ? "1" : String(s)) + "×";

  function applySpeed() {
    const now = MD.away ? 1 : speed;                 // a Cast device plays at normal speed
    media.preservesPitch = true; media.defaultPlaybackRate = now;
    if (media.playbackRate !== now) media.playbackRate = now;
  }
  ["loadedmetadata", "play"].forEach(e => media.addEventListener(e, applySpeed));
  MD.applySpeed = applySpeed;
  function setSpeed(s) { if (MD.away) return MD.toast("Other devices play at normal speed. Stop casting to change it."); speed = s; keep_("speed", String(s)); applySpeed(); sync(); MD.toast && MD.toast(s === 1 ? "Normal speed." : "Playing at " + speedWord(s) + " speed."); }

  // What the music goes through on its way out. Set up on first use, since a computer only lets a page start sound after a click.
  //   the player -> late (gapless.js lines two songs up with it) -> gate -+-> pre -> ten bands -> out -> the speakers
  //                      another sound, such as gapless.js's own --------+
  let eq = null;
  function wire() {
    if (eq !== null) return eq;
    try {
      const C = window.AudioContext || window.webkitAudioContext, ctx = new C({ latencyHint: "balanced" });
      const src = ctx.createMediaElementSource(media), late = ctx.createDelay(1), gate = ctx.createGain(), pre = ctx.createGain(), out = ctx.createGain();
      const bands = BANDS.map((f, i) => { const b = ctx.createBiquadFilter(); b.type = i === 0 ? "lowshelf" : i === 9 ? "highshelf" : "peaking"; b.frequency.value = i === 0 ? 40 : i === 9 ? 13000 : f; b.Q.value = 1.1; return b; });
      src.connect(late); late.connect(gate); gate.connect(pre);
      bands.reduce((from, b) => { from.connect(b); return b; }, pre).connect(out); out.connect(ctx.destination);
      eq = { ctx, late, gate, pre, bands, out };
      media.addEventListener("play", () => { if (ctx.state === "suspended") ctx.resume(); });
      ctx.addEventListener("statechange", () => { if (ctx.state !== "running" && ctx.state !== "closed" && !media.paused) ctx.resume(); });      // another pair of headphones, say
      tune(0);
    } catch (e) { eq = false; }
    return eq;
  }
  /** The bands to the chosen sound. What gets louder is made up for before it, so nothing crackles. */
  function tune(soft) {
    const g = gainsOf(sound), t = eq.ctx.currentTime, set = (p, v) => soft ? p.setTargetAtTime(v, t, soft) : p.setValueAtTime(v, t);
    eq.bands.forEach((b, i) => set(b.gain, g[i]));
    set(eq.pre.gain, Math.pow(10, -Math.max(0, ...curve(g)) / 20));
  }
  /** How the ten sliders work out together, at 60 places from low to high (dB). Bands next to each other add up. */
  const PLACES = Float32Array.from({ length: 60 }, (_, i) => 20 * Math.pow(1000, i / 59));
  let ruler = null;
  function curve(g) {
    const sum = new Array(60).fill(0), mag = new Float32Array(60), ph = new Float32Array(60);
    if (!ruler) {
      const C = window.OfflineAudioContext, ctx = new C(1, 1, 48000);
      ruler = BANDS.map((f, i) => { const b = ctx.createBiquadFilter(); b.type = i === 0 ? "lowshelf" : i === 9 ? "highshelf" : "peaking"; b.frequency.value = i === 0 ? 40 : i === 9 ? 13000 : f; b.Q.value = 1.1; return b; });
    }
    ruler.forEach((b, i) => { if (!g[i]) return; b.gain.value = g[i]; b.getFrequencyResponse(PLACES, mag, ph); mag.forEach((m, k) => { sum[k] += 20 * Math.log10(m); }); });
    return sum;
  }
  function applySound() {
    if (sound === "flat" && !eq) return;
    const e = wire();
    if (!e) return;
    tune(.05);
    if (e.ctx.state === "suspended") e.ctx.resume();
  }
  function setSound(k) { sound = k; keep_("sound", k); applySound(); sync(); }
  if (sound !== "flat") {
    const first = () => { removeEventListener("pointerdown", first, true); removeEventListener("keydown", first, true); applySound(); };
    addEventListener("pointerdown", first, true); addEventListener("keydown", first, true);
  }
  const speedMenu = at => MD.menu(SPEEDS.map(s => ({ icon: s === speed ? "check" : "clock", words: s === 1 ? "Normal (1×)" : speedWord(s), run: () => setSpeed(s) })), at, 0, 0, "Speed");
  const soundMenu = at => MD.menu([...Object.keys(SOUNDS), ...Object.keys(saved).map(n => "own:" + n), own && "own"].filter(Boolean).map(k => ({ icon: k === sound ? "check" : "wave", words: soundName(k), run: () => setSound(k) }))
    .concat(MD.studio ? ["-", { icon: "sliders", words: "Equalizer…", run: () => MD.studio.equalizer() }] : []), at, 0, 0, "Sound");
  /** Sound that goes through the tone controls is heard this many seconds later than the player says. */
  const behind = () => eq ? Math.max(0, Math.min(.5, eq.ctx.outputLatency || eq.ctx.baseLatency || 0)) + eq.late.delayTime.value : 0;
  /** Another player's sound goes the same way as the music (crossfade's), once the music goes through here. */
  const joined = new WeakSet();
  const join = other => { if (!eq || joined.has(other)) return; try { eq.ctx.createMediaElementSource(other).connect(eq.pre); joined.add(other); } catch (e) { /* it goes straight to the speakers */ } };
  MD.player = { speedMenu, soundMenu, speed: () => speed, sound: () => soundName(sound), speedWord, behind, join, wired: () => eq || null, graph: () => { const e = wire(); if (e && e.ctx.state === "suspended") e.ctx.resume(); return e || null; }, setSpeed,
    eq: { BANDS, SOUNDS, curve, chosen: () => sound, gains: () => [...gainsOf(sound)], choose: setSound, names: () => Object.keys(saved),
      slide: g => { own = tenOf(g); keep_("sound-own", JSON.stringify(own)); setSound("own"); },
      save: n => { saved[n] = tenOf(gainsOf(sound)); keep_("sounds-saved", JSON.stringify(saved)); setSound("own:" + n); },
      drop: n => { delete saved[n]; keep_("sounds-saved", JSON.stringify(saved)); if (sound === "own:" + n) setSound("flat"); } } };

  // the deck under the big cover: seek bar, the main buttons, and a row of extras
  const sideNow = card.querySelector(".side-now");
  const deck = el("div", "deck"), seek = el("div", "d-seek"), from = el("span", "", "0:00"), to = el("span", "", "0:00"), line = el("input", "line");
  line.type = "range"; line.min = 0; line.max = 1000; line.value = 0; line.setAttribute("aria-label", "Where in the song");
  seek.append(from, line, to);
  const keyB = (pic, label, run, cls) => MD.button("round-btn" + (cls ? " " + cls : ""), pic, label, run);
  const d = {
    shuffle: keyB("shuffle", "Shuffle", () => p.shuffle.click(), "spare"),
    rew: keyB("rew10", "Back 10 seconds", () => jump(-10)),
    prev: keyB("prev", "Previous song", () => p.back.click()),
    play: keyB("play", "Play", () => p.play.click(), "main"),
    next: keyB("next", "Next song", () => p.next.click()),
    fwd: keyB("fwd10", "Forward 10 seconds", () => jump(10)),
    repeat: keyB("repeat", "Repeat", () => p.repeat.click(), "spare")
  };
  const keys = el("div", "d-keys");
  keys.append(d.shuffle, d.rew, d.prev, d.play, d.next, d.fwd, d.repeat);
  const chip = (pic, label, run) => { const b = el("button", "d-chip"); b.type = "button"; b.title = label; b.setAttribute("aria-label", label); b.append(icon(pic), el("span")); b.addEventListener("click", run); return b; };
  const likeBtn = () => bar.querySelector(".like");
  d.like = chip("heart", "Add to Liked songs", () => { const l = likeBtn(); if (l) l.click(); });
  d.speed = chip("clock", "Speed", () => speedMenu(d.speed));
  d.sound = chip("wave", "Sound", () => soundMenu(d.sound));
  d.mute = keyB("loud", "Mute", () => p.mute.click(), "d-mute");
  d.vol = el("input", "line d-vol"); d.vol.type = "range"; d.vol.min = 0; d.vol.max = 100; d.vol.setAttribute("aria-label", "Volume");
  d.vol.addEventListener("input", () => { p.vol.value = d.vol.value; p.vol.dispatchEvent(new Event("input", { bubbles: true })); });
  const volBox = el("div", "d-volume"); volBox.append(d.mute, d.vol);
  const chips = el("div", "d-chips"); chips.append(d.like, d.speed, d.sound, volBox);
  deck.append(seek, keys, chips);
  if (sideNow) sideNow.appendChild(deck);

  function jump(by) { if (media.duration) media.currentTime = Math.max(0, Math.min(media.duration - 0.5, media.currentTime + by)); }
  let held = false;
  line.addEventListener("input", () => { held = true; from.textContent = clock(line.value / 1000 * (media.duration || 0)); line.style.setProperty("--at", line.value / 10 + "%"); });
  line.addEventListener("change", () => { held = false; if (media.duration) media.currentTime = line.value / 1000 * media.duration; });
  function drawTime() {
    if (held || !lib.big()) return;
    const dur = media.duration || 0, at = media.currentTime || 0, v = dur ? Math.round(at / dur * 1000) : 0;
    from.textContent = clock(at); to.textContent = dur ? clock(dur) : "0:00";
    if (+line.value !== v) { line.value = v; line.style.setProperty("--at", v / 10 + "%"); }
  }
  ["timeupdate", "durationchange", "seeked", "loadstart"].forEach(e => media.addEventListener(e, drawTime));
  const copy = (from_, to_) => {                 // the deck's button looks the same as the bar's
    const on = from_.getAttribute("aria-pressed"), t = from_.title || from_.getAttribute("aria-label") || "";
    if (on !== null) to_.setAttribute("aria-pressed", on); else to_.removeAttribute("aria-pressed");
    if (to_.title !== t) { to_.title = t; to_.setAttribute("aria-label", t); }
    const u = from_.querySelector("use"), mine = to_.querySelector("use");
    if (u && mine && mine.getAttribute("href") !== u.getAttribute("href")) to_.replaceChildren(from_.querySelector("svg").cloneNode(true));
  };
  function sync() {
    copy(p.play, d.play); copy(p.shuffle, d.shuffle); copy(p.repeat, d.repeat);
    const l = likeBtn();
    if (l) { d.like.setAttribute("aria-pressed", l.getAttribute("aria-pressed") === "true"); d.like.title = l.title; d.like.lastChild.textContent = l.getAttribute("aria-pressed") === "true" ? "Liked" : "Like"; }
    d.speed.lastChild.textContent = speedWord(speed); d.speed.classList.toggle("on", speed !== 1);
    d.speed.title = "Speed: " + (speed === 1 ? "normal" : speedWord(speed));
    d.sound.lastChild.textContent = soundName(sound).replace(/ \(.*\)$/, ""); d.sound.classList.toggle("on", sound !== "flat");
    d.sound.title = "Sound: " + soundName(sound);
    d.vol.value = p.vol.value; d.vol.style.setProperty("--at", d.vol.value + "%");
    copy(p.mute, d.mute);
    drawTime();
  }
  const watch = new MutationObserver(sync);
  [p.play, p.shuffle, p.repeat, p.mute].forEach(b => b && watch.observe(b, { attributes: true, childList: true, attributeFilter: ["aria-pressed", "title", "aria-label"] }));
  ["volumechange", "play", "pause", "loadstart"].forEach(e => media.addEventListener(e, sync));
  new MutationObserver(() => { if (lib.big()) sync(); }).observe(stage, { attributes: true, attributeFilter: ["class", "hidden"] });
  setTimeout(() => { const l = likeBtn(); if (l) watch.observe(l, { attributes: true, attributeFilter: ["aria-pressed", "title"] }); sync(); }, 0);

  // turning the volume with the mouse wheel, over the volume slider or the speaker button
  [p.vol, p.mute, d.vol, d.mute].forEach(e => e && e.addEventListener("wheel", ev => {
    ev.preventDefault();
    media.muted = false;
    p.vol.value = Math.max(0, Math.min(100, +p.vol.value + (ev.deltaY < 0 ? 5 : -5)));
    p.vol.dispatchEvent(new Event("input", { bubbles: true }));
  }, { passive: false }));

  // more keys: Ctrl+arrows for the next song and the volume, L to like, [ and ] for speed
  addEventListener("keydown", ev => {
    if (!lib.now() || ev.altKey || ev.metaKey || ev.defaultPrevented || document.querySelector("dialog[open]")) return;
    const t = ev.target;
    if (/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName) && t.type !== "range" || t.isContentEditable) return;
    if (ev.ctrlKey && (ev.key === "ArrowRight" || ev.key === "ArrowLeft")) { ev.preventDefault(); (ev.key === "ArrowRight" ? p.next : p.back).click(); }
    else if (ev.ctrlKey && (ev.key === "ArrowUp" || ev.key === "ArrowDown")) {
      ev.preventDefault(); media.muted = false;
      p.vol.value = Math.max(0, Math.min(100, +p.vol.value + (ev.key === "ArrowUp" ? 5 : -5)));
      p.vol.dispatchEvent(new Event("input", { bubbles: true }));
    }
    else if (ev.ctrlKey) return;
    else if (ev.key === "l" || ev.key === "L") { const l = likeBtn(); if (l) l.click(); }
    else if (ev.key === "]" || ev.key === "[") { const i = SPEEDS.indexOf(speed) + (ev.key === "]" ? 1 : -1); if (SPEEDS[i]) setSpeed(SPEEDS[i]); }
  });
  applySpeed();
})();
