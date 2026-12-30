/* Quick search: press Ctrl+K anywhere, type a few letters, press Enter.
   It looks through your songs, albums, artists and playlists, the pages and the settings. */
(() => {
  "use strict";
  const MD = window.MD, lib = MD && MD.lib, kit = MD && MD.kit;
  if (!lib || !kit || window.ON_PHONE) return;
  const { $, el, icon, goTo, num, lost } = MD, body = document.body;
  const plain = t => String(t || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();

  // ==== What there is to find ===============================================================================
  let from = null, songs = [], albums = [], artists = [], lists = [];
  /** The library, ready to be looked through. Only made again when the library has changed. */
  function learn() {
    const all = lib.songs();
    if (all === from) return;
    from = all;
    const al = new Map(), ar = new Map();
    songs = all.map((s, i) => {
      const who = s.home || s.who || s.artist, t = plain(s.title), w = plain(s.artist || who), b = plain(s.album);
      if (who) {
        const k = plain(who), a = ar.get(k) || { name: who, n: 0, words: " " + k, starts: k, pic: null };
        a.n++; if (!a.pic && s.flags & 1) a.pic = s; ar.set(k, a);
        if (s.album) {
          const key = k + "|" + b, x = al.get(key) || { name: s.album, who, n: 0, words: " " + b + " " + k, starts: b, pic: s, one: s };
          x.n++; if (!(x.pic.flags & 1) && s.flags & 1) x.pic = s; al.set(key, x);
        }
      }
      return { s, i, starts: t, words: " " + t + " " + w + " " + b, n: 0 };
    });
    albums = [...al.values()].filter(a => a.n > 1); artists = [...ar.values()];
  }
  /** Every word you typed has to start a word of it. Better matches get a higher number, no match gets 0. */
  function fits(x, q, words) {
    for (const w of words) if (!x.words.includes(" " + w)) return 0;
    return x.starts === q ? 5 : x.starts.startsWith(q + " ") ? 4 : x.starts.startsWith(q) ? 3 : (" " + x.starts).includes(" " + q) ? 2 : 1;
  }
  const best = (all, q, words, most) => all.map(x => [fits(x, q, words), x]).filter(r => r[0]).sort((a, b) => b[0] - a[0] || b[1].n - a[1].n || a[1].starts.length - b[1].starts.length).slice(0, most);

  const page = (name, pic, go, more) => ({ name, pic, run: go, words: " " + plain(name + " " + (more || "")), starts: plain(name), n: 0, kind: "page" });
  const side = v => () => { const b = document.querySelector('.bar button[data-lib="' + v + '"]'); if (b) b.click(); };
  const PAGES = [page("Home", "home", () => goTo("home")), page("Download", "down", () => goTo("download"), "get music link add"), page("Activity", "pulse", () => goTo("activity"), "live sort tasks working on"),
    page("Songs", "note", side("songs"), "library"), page("Albums", "disc", side("albums"), "library"), page("Artists", "person", side("artists"), "library"), page("Playlists", "list", side("lists"), "library"), page("Liked songs", "heart", () => MD.showLiked && MD.showLiked(), "favourites hearts"),
    page("Organize", "folder", () => goTo("organize"), "sort match twins folders new music"), page("Health", "pie", () => goTo("health"), "music story recap space"), page("Ask AI", "spark", () => goTo("ask"), "assistant playlist"), page("Settings", "sliders", () => goTo("controls"), "options")];
  const press = b => b && b.click(), big = to => () => { if (!MD.np) return; MD.np.look(to); if (!MD.np.open()) press(lib.parts.cover); };
  const DO = [page("Play or pause", "play", () => lib.toggle(), "stop music"), page("Next song", "next", () => press(lib.parts.next), "skip"), page("Previous song", "prev", () => press(lib.parts.back), "back"),
    page("Show big", "grow", big("art"), "full screen artwork now playing"), page("Lyrics", "words", big("words"), "words"), page("What's next", "queue", big("queue"), "queue"),
    page("Dark or light", "moon", () => press($("themeBtn")), "theme colours")];
  DO.forEach(d => { d.playing = !/Dark/.test(d.name); });
  /** The switches in Settings, by the name they have there. */
  function settings() {
    return [...document.querySelectorAll("#controlRows .set b, #controlRows section > h3")].map(b => b.textContent.trim()).filter((t, i, a) => t && a.indexOf(t) === i)
      .map(t => Object.assign(page(t, "sliders", () => { goTo("controls"); const f = document.querySelector('input[aria-label="Search settings"]'); if (f) { f.value = t; f.dispatchEvent(new Event("input", { bubbles: true })); } }), { kind: "setting" }));
  }

  // ==== The window =============================================================================================
  let d = null, input = null, list = null, note = null, rows = [], at = 0, places = [];
  function build() {
    d = el("dialog", "quick"); d.setAttribute("aria-label", "Quick search");
    const top = el("div", "quick-top"), keys = el("div", "quick-keys grey");
    input = el("input"); input.type = "text"; input.placeholder = "Find a song, a page or a setting"; input.autocomplete = "off"; input.spellcheck = false;
    [["role", "combobox"], ["aria-expanded", "true"], ["aria-controls", "quickList"], ["aria-autocomplete", "list"], ["aria-label", "Find a song, a page or a setting"]].forEach(a => input.setAttribute(...a));
    list = el("div", "quick-list"); list.id = "quickList"; list.setAttribute("role", "listbox"); list.setAttribute("aria-label", "Found");
    note = el("span"); note.setAttribute("role", "status");
    top.append(icon("look"), input, el("kbd", "", "Esc"));
    [["↑ ↓", "choose"], ["Enter", "open"]].forEach(([k, w]) => { const s = el("span"); s.append(el("kbd", "", k), w); keys.append(s); });
    keys.prepend(note);
    d.append(top, list, keys); body.append(d);
    input.addEventListener("input", draw);
    d.addEventListener("keydown", ev => {
      if (ev.key === "ArrowDown" || ev.key === "ArrowUp") { ev.preventDefault(); if (rows.length) mark((at + (ev.key === "ArrowDown" ? 1 : rows.length - 1)) % rows.length, true); }
      else if (ev.key === "Enter" && !ev.isComposing) { ev.preventDefault(); if (rows[at]) choose(rows[at]); }
      else if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === "k") { ev.preventDefault(); ev.stopPropagation(); d.close(); }
    });
    d.addEventListener("click", ev => { if (ev.target === d) d.close(); });
  }
  function mark(i, scroll) {
    at = i;
    rows.forEach((r, k) => { r.li.classList.toggle("on", k === i); r.li.setAttribute("aria-selected", k === i); });
    const r = rows[i];
    if (r) { input.setAttribute("aria-activedescendant", r.li.id); if (scroll) r.li.scrollIntoView({ block: "nearest" }); } else input.removeAttribute("aria-activedescendant");
  }
  function choose(r) { d.close(); r.run(); }
  function row(pic, title, under, does, run, menu) {
    const li = el("div", "quick-row"), w = el("span", "grow");
    li.id = "quick" + rows.length; li.setAttribute("role", "option");
    w.append(el("b", "", title)); if (under) w.append(el("span", "grey", under));
    li.append(pic, w, el("span", "quick-does grey", does));
    const r = { li, run }, i = rows.length;
    li.addEventListener("mousemove", () => { if (at !== i) mark(i); });
    li.addEventListener("click", () => choose(r));
    if (menu) MD.right(li, menu);
    rows.push(r);
    return li;
  }
  const sign = (name, round) => { const b = el("span", "art quick-sign" + (round ? " round" : "")); b.append(icon(name)); return b; };
  const cover = (s, round) => { const a = lib.art(s), img = a.querySelector("img"); if (img && img.dataset.src) { img.src = img.dataset.src; img.removeAttribute("data-src"); } if (round) a.classList.add("round"); return a; };
  const group = (title, kids) => { if (!kids.length) return []; const g = el("div", "quick-group"); g.setAttribute("role", "group"); g.setAttribute("aria-label", title); g.append(el("h3", "", title), ...kids); return [g]; };

  function draw() {
    const typedIn = input.value.trim(), q = plain(typedIn), words = q.split(" ").filter(Boolean), out = [];
    rows = [];
    if (!q) {
      const now = lib.now();
      out.push(...group("Go to", PAGES.map(p => row(sign(p.pic), p.name, "", "Open", p.run))));
      if (now) out.unshift(...group("Playing", [row(cover(now), now.title, now.artist, lib.media.paused ? "Play" : "Pause", () => lib.toggle(), () => lib.songItems(now)), ...DO.filter(x => /^(Next|Lyrics)/.test(x.name)).map(x => row(sign(x.pic), x.name, "", "Do it", x.run))]));
      note.textContent = lib.ready() ? num(songs.length) + " songs" : "Loading your songs…";
    } else {
      const link = MD.get && MD.get.isLink && MD.get.isLink(typedIn);
      const so = best(songs, q, words, 6), al = best(albums, q, words, 4), ar = best(artists, q, words, 3), li = best(lists, q, words, 3);
      const pages = best([...PAGES, ...DO.filter(x => !x.playing || lib.now())], q, words, 4), se = best(places, q, words, 3), found = so.map(r => r[1].s);
      const groups = link ? [] : [
        [so, () => group("Songs", so.map((r, i) => row(cover(r[1].s), r[1].s.title, [r[1].s.artist, r[1].s.album].filter(Boolean).join(" · "), "Play", () => lib.start(found, i), () => lib.songItems(r[1].s))))],
        [ar, () => group("Artists", ar.map(r => row(r[1].pic ? cover(r[1].pic, true) : sign("person", true), r[1].name, MD.plural(r[1].n, "song"), "Open", () => lib.openArtist(r[1].name))))],
        [al, () => group("Albums", al.map(r => row(cover(r[1].pic), r[1].name, r[1].who + " · " + MD.plural(r[1].n, "song"), "Open", () => lib.openAlbum(r[1].one))))],
        [li, () => group("Playlists", li.map(r => row(sign("list"), r[1].name, MD.plural(r[1].p.files.length, "song"), "Open", () => MD.lists.open(r[1].p))))],
        [pages, () => group("Pages and buttons", pages.map(r => row(sign(r[1].pic), r[1].name, "", PAGES.includes(r[1]) ? "Open" : "Do it", r[1].run)))],
        [se, () => group("Settings", se.map(r => row(sign("sliders"), r[1].name, "", "Show", r[1].run)))]];
      // the group with the best match comes first
      groups.filter(g => g[0].length).map((g, i) => [g[0][0][0], i, g[1]]).sort((a, b) => (b[0] >= 3 ? b[0] : 0) - (a[0] >= 3 ? a[0] : 0) || a[1] - b[1]).forEach(g => out.push(...g[2]()));
      const more = [];
      if (!link && so.length) more.push(row(sign("note"), "See every song with “" + typedIn + "”", "", "Open", () => { goTo("library"); lib.show({ group: "songs", find: typedIn }); }));
      if (MD.get) more.push(row(sign("down"), link ? "Get this link" : "Look for “" + typedIn + "” to download", "", "Open", () => { goTo("download"); MD.get.take(typedIn); }));
      out.push(...group("More", more));
      note.textContent = link ? "A link" : rows.length > more.length ? "" : "Nothing here by that name";
    }
    list.replaceChildren(...out); list.scrollTop = 0; mark(0);
  }
  function open() {
    if (d && d.open) return;
    if (document.querySelector("dialog[open]")) return;             // another question comes first
    if (!d) build();
    if (MD.closeMenu) MD.closeMenu();
    input.value = ""; learn(); places = settings(); draw(); d.showModal(); input.focus();
    const again = () => { if (d.open) { learn(); draw(); } };
    if (!lib.ready()) { lib.load(); let n = 0; const t = setInterval(() => { if (lib.ready() || ++n > 40) { clearInterval(t); again(); } }, 250); }
    if (MD.lists) MD.lists.get().then(all => { lists = (all || []).map(p => ({ p, name: p.name, words: " " + plain(p.name), starts: plain(p.name), n: p.files.length })); if (input.value) again(); }).catch(lost);
  }
  addEventListener("keydown", ev => {
    if (!(ev.ctrlKey || ev.metaKey) || ev.altKey || ev.shiftKey || ev.key.toLowerCase() !== "k") return;
    ev.preventDefault(); open();
  });
  // the shortcut, next to Search on the left
  const s = document.querySelector('.bar button[data-lib="search"]');
  if (s) { s.append(el("kbd", "side-key", "Ctrl K")); s.title = "Search. Press Ctrl+K anywhere to find something fast."; }
  MD.quick = { open };
})();
