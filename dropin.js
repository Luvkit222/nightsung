// Drag songs or folders onto the window, and look through them before anything is added: who they're by, which ones you have already
// (with yours next to it), and where each will go. The work on the files is dropped.py's; it gets copies, so your own files stay put.
(function () {
  "use strict";
  const MD = window.MD, lib = MD && MD.lib, kit = MD && MD.kit;
  if (!lib || !kit || window.ON_PHONE || !MD.served) return;
  const { el, icon, put, num, plural, clock, toast, lost, TOKEN } = MD, { go, more, btn, sheet, pick, wait, listen } = kit, body = document.body;
  const MUSIC = /\.(mp3|m4a|flac|ogg|opus|wav|aac|wma|aiff?|alac)$/i, SIDE = /\.(lrc|txt)$/i, MOST = 5000;
  const plain = t => String(t || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase(), songs = n => plural(n, "song");
  let win = null;

  // ==== What's dragged =========================================================================================
  const cover = el("div", "offer-drop drop-music"), inCover = el("div"), says = el("b"), under = el("span", "grey"); cover.hidden = true; cover.setAttribute("aria-hidden", "true"); inCover.append(icon("note"), says, under); cover.append(inCover); body.append(cover);
  let mine = false, depth = 0;
  const takes = ev => { if (mine || body.classList.contains("welcoming")) return false; const t = [...ev.dataTransfer.types], open = document.querySelector("dialog[open]"); return t.includes("Files") && !t.includes("text/uri-list") && (!open || !!win && open === win.d); };
  const hide = () => { cover.hidden = true; depth = 0; };
  addEventListener("dragstart", () => { mine = true; }, true); addEventListener("dragend", () => { mine = false; }, true);
  addEventListener("dragenter", ev => { if (!takes(ev)) return; ev.preventDefault(); depth++; if (win && win.busy) return; put(says, win ? "Drop to add these too" : "Drop to look through them"); put(under, "Songs or whole folders. Your own files stay where they are."); if (win) win.d.append(cover); else body.append(cover); cover.hidden = false; }, true);
  addEventListener("dragleave", () => { if (!cover.hidden && --depth <= 0) hide(); }, true);
  addEventListener("dragover", ev => { if (takes(ev)) { ev.preventDefault(); ev.dataTransfer.dropEffect = "copy"; } }, true);
  addEventListener("drop", ev => {
    if (!takes(ev)) return; ev.preventDefault(); ev.stopPropagation(); hide();
    const items = [...ev.dataTransfer.items].map(i => i.webkitGetAsEntry && i.webkitGetAsEntry()).filter(Boolean), flat = [...ev.dataTransfer.files];    // both only work right now
    (items.length ? walk(items) : Promise.resolve(flat.map(f => ({ file: f, name: f.name })))).then(take).catch(lost);
  }, true);
  /** Every file in what was dropped, folders and all. */
  async function walk(entries) {
    const out = [], read = async (e, at) => {
      if (out.length > MOST * 2) return;
      if (e.isFile) { if (MUSIC.test(e.name) || SIDE.test(e.name)) out.push({ file: await new Promise((y, n) => e.file(y, n)), name: at + e.name }); return; }
      const r = e.createReader(); for (;;) { const some = await new Promise((y, n) => r.readEntries(y, n)); if (!some.length) break; for (const x of some) await read(x, at + e.name + "/"); }
    };
    for (const e of entries) await read(e, ""); return out;
  }
  function choose(folder) { const i = el("input"); i.type = "file"; i.multiple = true; if (folder) i.webkitdirectory = true; else i.accept = ".mp3,.m4a,.flac,.ogg,.opus,.wav,.aac,.wma,.aif,.aiff,.lrc"; i.addEventListener("change", () => take([...i.files].map(f => ({ file: f, name: f.webkitRelativePath || f.name })))); i.click(); }

  function take(all) {
    const music = all.filter(f => MUSIC.test(f.name) && f.file.size), key = f => f.name.replace(/\.[^.]+$/, "").toLowerCase(), byName = new Map(music.map(f => [key(f), f]));
    if (!music.length) { toast(all.length ? "There's no music in that." : "Nightsung takes songs here: MP3, M4A, FLAC, OGG, OPUS, WAV and more."); return; }
    if (music.length > MOST) { toast("That's " + num(music.length) + " songs. Up to " + num(MOST) + " fit at once: try a folder at a time."); return; }
    all.filter(f => SIDE.test(f.name) && byName.has(key(f)) && f.file.size < 2e6).forEach(f => { (byName.get(key(f)).side = byName.get(key(f)).side || []).push(f); });
    music.sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }));
    if (win) win.add(music); else open(music);
  }

  // ==== The window ==============================================================================================
  function open(first) {
    const tops = [...new Set(first.map(f => f.name.includes("/") ? f.name.split("/")[0] : ""))], sh = sheet("Bring in " + songs(first.length), (tops.length === 1 && tops[0] ? "From “" + tops[0] + "”. " : "") + "These are copies: your own files stay where they are.", "dropin"), d = sh.d;
    const bar = el("div", "meter"), fill = el("i"), step = el("p", "grey drop-step"), tools = el("div", "drop-tools"), tabs = el("div", "tabs"), find = el("input", "wide"), quick = el("div", "drop-quick"), who = el("ul", "drop-who"), list = el("div", "drop-list"), cols = el("div", "drop-cols"), keys = el("p", "grey drop-keys", "Arrow keys move, Space ticks, Enter listens.");
    bar.setAttribute("role", "progressbar"); bar.append(fill); find.type = "search"; find.placeholder = "Find in these"; find.setAttribute("aria-label", "Find in these songs"); who.setAttribute("aria-label", "Artists"); list.setAttribute("role", "list");
    tools.append(tabs, find); cols.append(who, list); sh.inside.append(bar, step, tools, quick, cols);
    const files = [], picks = {}, edits = {}; let id = "", rows = [], came = 0, failed = 0, next = 0, tab = "all", artist = "", q = "", keep = false, playlist = "", shown = 300, over = false, asking = false, again = false, touched = new Set(), reading = null;
    const me = win = { d, busy: false, add: some => { some.forEach(f => files.push(f)); put(d.querySelector("h2"), "Bring in " + songs(files.length)); pump(); } };
    sh.onclose(() => { over = true; win = null; if (me.busy !== "filing") go("drop/close", { id }).catch(() => {}); if (reading) reading.abort(); });
    find.addEventListener("input", () => { q = plain(find.value); shown = 300; draw(); });

    // ---- the copies go over, three at a time ----
    const size = first.reduce((a, f) => a + f.file.size, 0);
    go("drop/open", { size }).then(r => { if (r.ok === false) { sh.say(r.message, true); bar.hidden = true; return; } id = r.id; if (over) { go("drop/close", { id }); return; } me.add(first); }).catch(lost);
    const send = (f, n) => fetch("/api/drop?id=" + id + "&n=" + n + "&name=" + encodeURIComponent(f.name), { method: "POST", headers: { "X-MD-Token": TOKEN }, body: f.file, signal: reading.signal }).then(r => r.json());
    let hands = 0;
    function pump() {
      reading = reading || new AbortController();
      while (hands < 3 && next < files.length && !over) {
        const n = next++, f = files[n]; hands++;
        (async () => { try { for (const s of f.side || []) await send(s, n).catch(() => {}); const r = await send(f, n); if (!r.ok) { failed++; f.why = r.message; } } catch (e) { if (!over) failed++; } hands--; came++; progress(); pump(); })();
      }
      progress();
    }
    function progress() {
      const done = came >= files.length; bar.hidden = done; fill.style.transform = "scaleX(" + came / Math.max(1, files.length) + ")"; put(step, done ? failed ? songs(failed) + " couldn't be read." : "" : "Reading " + num(came) + " of " + num(files.length) + "…"); step.hidden = !step.textContent;
      if (done || came % 25 === 3 || !rows.length && came) ask();
    }
    function ask() {
      if (over || !id) return; if (asking) { again = true; return; } asking = true;
      go("drop/rows", { id, edits, keep }).then(r => { asking = false; if (over) return; if (r.ok === false) { sh.say(r.message, true); return; } rows = r.rows; rows.forEach(s => { if (!touched.has(s.n)) picks[s.n] = s.state === "new" ? "add" : ""; else if (s.state === "name") picks[s.n] = ""; s.who = s.artist || "No artist"; s.hay = plain([s.title, s.artist, s.album, s.from].join(" ")); }); draw(); if (again) { again = false; ask(); } }).catch(() => { asking = false; if (!over) lost(); });
    }

    // ---- the list ----
    const TABS = { all: ["All", () => true], new: ["New", s => s.state === "new"], have: ["Have already", s => s.state === "have" || s.state === "twice"], name: ["Need a name", s => s.state === "name"] };
    const kept = {}, on = s => !!picks[s.n], set = (s, v) => { if (s.state === "name") return; if (picks[s.n]) kept[s.n] = picks[s.n]; picks[s.n] = v; touched.add(s.n); };
    const yes = s => s.state === "have" ? kept[s.n] || (s.better ? "swap" : "both") : "add", way = s => s.to.split("/").slice(0, -1).filter((p, i, a) => !/ \(Audio\)$/.test(p) || p.replace(/ \(Audio\)$/, "") !== a[i - 1]).join(" › "), seen = () => rows.filter(s => TABS[tab][1](s) && (!artist || s.who === artist) && (!q || s.hay.includes(q)));
    const art = s => { const a = el("div", "art"); a.append(icon("note")); if (s.art) { const i = el("img"); i.alt = ""; i.loading = "lazy"; i.src = "/api/drop/art?t=" + encodeURIComponent(TOKEN) + "&id=" + id + "&n=" + s.n; i.onerror = () => i.remove(); a.append(i); } return a; };
    const hear = s => () => Promise.resolve("/api/drop/song?t=" + encodeURIComponent(TOKEN) + "&id=" + id + "&n=" + s.n);
    function draw() {
      const n = k => rows.filter(TABS[k][1]).length;
      if (tab !== "all" && !n(tab)) tab = "all";
      tabs.replaceChildren(...Object.keys(TABS).filter(k => k === "all" || n(k)).map(k => { const b = el("button", "", TABS[k][0] + " " + num(n(k))); b.type = "button"; if (k === tab) b.setAttribute("aria-current", "true"); b.addEventListener("click", () => { tab = k; shown = 300; list.scrollTop = 0; draw(); }); return b; }));
      tools.hidden = !rows.length;
      // the artists
      const names = new Map(); rows.filter(s => TABS[tab][1](s)).forEach(s => { const w = names.get(s.who) || { n: 0, s }; w.n++; if (!w.s.art && s.art) w.s = s; names.set(s.who, w); }); if (artist && !names.has(artist)) artist = "";
      const one = (name, words, count, s) => { const li = el("li"), b = el("button"); b.type = "button"; b.append(s ? art(s) : (() => { const a = el("div", "art"); a.append(icon("person")); return a; })(), el("span", "", words), el("span", "grey", num(count))); if (name === artist) b.setAttribute("aria-current", "true"); b.addEventListener("click", () => { artist = name; shown = 300; list.scrollTop = 0; draw(); }); li.append(b); return li; };
      const at = who.scrollTop; who.hidden = names.size < 2; cols.classList.toggle("one", names.size < 2);
      who.replaceChildren(one("", "Everyone", rows.filter(s => TABS[tab][1](s)).length), ...[...names].sort((a, b) => a[0].localeCompare(b[0])).map(([k, w]) => one(k, k, w.n, w.s))); who.scrollTop = at;
      // quick choices
      const now = seen(), better = rows.filter(s => s.better && picks[s.n] !== "swap"), can = now.filter(s => s.state === "new" || tab === "have" && s.state !== "name"), some = can.some(s => !on(s));
      quick.replaceChildren(...(can.length > 1 ? [btn(some ? "Tick " + "the " + num(can.length) + (tab === "have" ? " you have" : " new ones") : "Untick " + (tab === "have" ? "these" : "the new ones"), () => { can.forEach(s => set(s, some ? on(s) ? picks[s.n] : yes(s) : "")); draw(); })] : []),
        ...(better.length ? [btn("Swap mine for the " + (better.length === 1 ? "better one" : num(better.length) + " better ones"), () => { better.forEach(s => set(s, "swap")); draw(); }, { icon: "spark", title: "Where the one you dragged in sounds better than yours" })] : []), keys); quick.hidden = !rows.length;
      // the songs, by album
      const focus = list.contains(document.activeElement) && document.activeElement.closest(".drop-song"), back = focus && focus.dataset.n, top = list.scrollTop, groups = new Map();
      now.slice(0, shown).forEach(s => { const k = s.who + "\n" + (s.album || s.from || ""); (groups.get(k) || groups.set(k, []).get(k)).push(s); });
      list.replaceChildren(...[...groups.values()].map(group), ...(now.length > shown ? [btn("Show more", () => { shown += 300; draw(); })] : []), ...(rows.length && !now.length ? [el("p", "grey", "Nothing here.")] : []));
      list.scrollTop = top; if (back) { const r = list.querySelector('[data-n="' + back + '"]'); if (r) r.focus({ preventScroll: true }); }
      feet();
    }
    function group(g) {
      const box = el("section"), head = el("header"), w = el("div"), c = el("input"), can = g.filter(s => s.state !== "name"), n = can.filter(on).length; c.type = "checkbox"; c.checked = n > 0; c.indeterminate = n > 0 && n < can.length; c.disabled = !can.length; c.setAttribute("aria-label", "Tick this album");
      c.addEventListener("change", () => { const all = n < can.length; can.forEach(s => set(s, all ? on(s) ? picks[s.n] : yes(s) : "")); draw(); });
      w.append(el("b", "", g[0].album || (g[0].from ? "From “" + g[0].from.split("/").pop() + "”" : "No album")), el("span", "grey", g[0].who + " · " + songs(g.length))); const ways = new Set(g.filter(s => on(s) && picks[s.n] !== "swap").map(way)); if (ways.size === 1) w.append(el("span", "grey", "Goes to " + [...ways][0]));
      head.append(c, art(g.find(s => s.art) || g[0]), w); if (g.length > 1) box.append(head); box.append(...g.map(s => row(s, g.length < 2, ways.size > 1))); return box;
    }
    function row(s, alone, showWay) {
      const r = el("div", "drop-song is-" + s.state), c = el("input"), w = el("div", "drop-words"), side = el("div", "drop-side"), ear = listen(hear(s)); r.dataset.n = s.n; r.tabIndex = 0; r.setAttribute("role", "listitem"); c.type = "checkbox"; c.checked = on(s); c.disabled = s.state === "name"; c.tabIndex = -1; c.setAttribute("aria-label", "Add " + s.title);
      c.addEventListener("change", () => { set(s, c.checked ? yes(s) : ""); draw(); }); ear.classList.add("drop-ear"); ear.tabIndex = -1;
      w.append(el("b", "", s.title || files[s.n].name.split("/").pop()), el("span", "grey", [s.artist, alone && s.album, s.seconds ? clock(s.seconds) : "", s.kind].filter(Boolean).join(" · ")));
      if (s.state === "name" || s.state === "twice") w.append(el("span", "drop-why", s.why)); else if (on(s) && picks[s.n] !== "swap" && (alone || showWay)) { const to = el("span", "grey drop-to", "Goes to " + way(s)); to.title = s.to; w.append(to); }
      side.append(ear, (() => { const b = btn("", () => fix(s), { icon: "pen", title: "Change its name, artist or album" }); b.classList.add("round"); b.setAttribute("aria-label", "Change its name, artist or album"); b.tabIndex = -1; return b; })()); r.classList.toggle("alone", alone); r.append(c, ...(alone ? [art(s)] : []), w, side);
      if (s.state === "have") {
        const m = s.mine, y = el("div", "drop-mine"), t = el("span"), long = m.seconds && Math.abs(m.seconds - s.seconds) > 3; t.append(el("b", "", "You have it"), " · " + [m.seconds ? clock(m.seconds) : "", m.kind].filter(Boolean).join(" · ") + (s.better ? ". This one sounds better." : m.good > s.good * 1.15 ? ". Yours sounds better." : long ? ". Yours has another length." : "")); t.title = m.file;
        const say = pick([["", "Skip it"], ["swap", "Swap mine for this one"], ["both", "Keep both"]], picks[s.n] === "add" ? "both" : picks[s.n] || "", "What to do with it"); say.addEventListener("change", () => { set(s, say.value); draw(); }); const theirs = listen(kit.hearFile(m.file), true); put(theirs.lastChild, "Listen to mine"); y.append(t, theirs, say); r.append(y); if (s.better) r.classList.add("better");
      }
      return r;
    }
    list.addEventListener("keydown", ev => {
      const r = ev.target.closest(".drop-song"); if (!r || ev.target !== r) return; const all = [...list.querySelectorAll(".drop-song")], i = all.indexOf(r), s = rows.find(x => x.n === +r.dataset.n);
      if (ev.key === "ArrowDown" || ev.key === "ArrowUp") { const t = all[i + (ev.key === "ArrowDown" ? 1 : -1)]; if (t) { t.focus(); t.scrollIntoView({ block: "nearest" }); } } else if (ev.key === " ") { set(s, on(s) ? "" : yes(s)); draw(); } else if (ev.key === "Enter") r.querySelector(".drop-ear").click(); else return;
      ev.preventDefault(); ev.stopPropagation();
    });
    /** Its name, artist and album; for the whole album at once when more songs came with it. */
    function fix(s) {
      const f = sheet("What is it?", files[s.n].name), t = kit.field("Title", s.title), a = kit.field("Artist", s.artist), b = kit.field("Album", s.album, { hint: "Leave empty for a single" }), more = rows.filter(x => x.n !== s.n && x.from === s.from && x.album === s.album && (s.from || s.album)), l = el("label", "set"), c = el("input"); c.type = "checkbox"; l.append(c, el("span", "grow", "Artist and album for the " + num(more.length) + " others in there too"));
      const ok = btn("Save", () => { if (!t[1].value.trim() || !a[1].value.trim()) { f.say("It needs a title and an artist.", true); return; } edits[s.n] = { ...edits[s.n], title: t[1].value, artist: a[1].value, album: b[1].value }; touched.delete(s.n); if (c.checked) more.forEach(x => { edits[x.n] = { ...edits[x.n], artist: a[1].value, album: b[1].value }; touched.delete(x.n); }); f.close(); ask(); }, { main: true });
      f.inside.append(t[0], a[0], b[0], ...(more.length ? [l] : [])); f.d.addEventListener("keydown", ev => { if (ev.key === "Enter" && ev.target.tagName === "INPUT") ok.click(); }); f.foot(btn("Cancel", f.close), ok); (s.artist ? t : a)[1].focus();
    }

    // ---- the lower edge: where to, and yes ----
    const where = pick([["", "Sort them for me"], ["keep", "Keep my folders"]], "", "Where they go"), lists = el("select"); lists.setAttribute("aria-label", "Put them in a playlist too");
    where.title = "Sorted: Artist, Albums, Album. Or in the folders they came in."; where.addEventListener("change", () => { keep = where.value === "keep"; ask(); });
    const fillLists = names => { lists.replaceChildren(...[["", "No playlist"], ...names.map(n => ["=" + n, "Also in “" + n + "”"]), ["+", "New playlist…"]].map(([v, w]) => { const o = el("option", "", w); o.value = v; return o; })); lists.value = playlist && names.includes(playlist) ? "=" + playlist : ""; };
    let known = []; fillLists(known); go("lists", {}).then(r => { known = r.lists.map(p => p.name); fillLists(known); }).catch(() => {});
    lists.addEventListener("change", () => { if (lists.value === "+") { lists.value = playlist ? "=" + playlist : ""; kit.typed("New playlist", "The songs you add go in it.", tops.length === 1 ? tops[0] : "", "Use it", name => { if (!name) return Promise.resolve({ ok: false, message: "Give it a name." }); playlist = name; if (!known.includes(name)) known.push(name); fillLists(known); return Promise.resolve({ ok: true, message: "It's made when you add the songs." }); }); } else playlist = lists.value.slice(1); });
    const add = btn("Add", file, { main: true });
    function feet() {
      const n = rows.filter(on), swap = n.filter(s => picks[s.n] === "swap").length, plus = n.length - swap, waiting = came < files.length;
      put(add, waiting ? "Still reading…" : swap && plus ? "Add " + num(plus) + ", swap " + num(swap) : swap ? "Swap " + songs(swap) : plus ? "Add " + songs(plus) : "Nothing ticked"); add.disabled = waiting || !n.length; sh.foot(where, lists, btn("Cancel", sh.close), add);
    }
    function file() {
      const go_ = {}; rows.forEach(s => { if (picks[s.n]) go_[s.n] = picks[s.n]; });
      add.disabled = true; go("drop/file", { id, picks: go_, edits, keep, list: playlist }).then(r => { if (r.ok === false) { add.disabled = false; sh.say(r.message, true); return; } me.busy = "filing"; me.n = ((more() || {}).dropped || {}).n; sh.inside.replaceChildren(kit.busyBar(), el("p", "grey", "Putting them in their places…")); sh.foot(); sh.say("You can close this and go on listening."); watch(); }).catch(() => { add.disabled = false; lost(); });
    }
    function watch() {
      const was = me.n, look = () => {
        const s = (more() || {}).dropped || {}; if (s.status !== "idle" || s.n === was && !s.told) return; MD.draws.splice(MD.draws.indexOf(look), 1); if (MD.playlistsFresh) MD.playlistsFresh(); if (over) { toast(s.told); return; }
        go("drop/added", {}).then(r => { const done = el("p", "drop-told", s.told), got = r.files.map(f => lib.find(f)).filter(Boolean); const wall = el("div", "drop-wall"), al = new Set(); got.forEach(s => { if (al.size < 9 && s.flags & 1 && !al.has(s.album || s.file)) { al.add(s.album || s.file); const i = el("img"); i.alt = ""; i.src = lib.address("art", s.file); wall.append(i); } }); d.classList.add("done"); put(d.querySelector("h2"), r.files.length ? "They're in" : "Nothing changed"); put(sh.under, ""); sh.inside.replaceChildren(...(al.size ? [wall] : []), done); sh.say(/ added to your library/.test(s.told) ? /swapped/.test(s.told) ? "Undo for the added ones is under Organize, Clean up." : "Undo is under Organize, Clean up." : ""); sh.foot(btn("Bring in more", () => { sh.close(); choose(false); }), ...(got.length ? [btn("Play them", () => { sh.close(); lib.start(got, 0); }, { icon: "play" })] : []), btn("Done", sh.close, { main: true })); }).catch(lost);
      }; MD.draws.push(look); setTimeout(look, 400);
    }
    feet();
  }

  // ==== The button, for who'd rather not drag ====================================================================
  const refresh = MD.$("libAgain"); if (refresh) { const b = el("button", "btn round"); b.type = "button"; b.title = "Bring in songs or a folder. You can also drag them onto the window."; b.setAttribute("aria-label", "Bring in songs"); b.append(icon("down")); b.addEventListener("click", () => { const sh = sheet("Bring in songs", "You can also drag songs or folders onto the window, any time."); sh.foot(btn("Choose songs…", () => { sh.close(); choose(false); }, { icon: "note" }), btn("Choose a folder…", () => { sh.close(); choose(true); }, { icon: "folder", main: true })); }); refresh.before(b); }
  MD.dropin = { take, choose };
})();
