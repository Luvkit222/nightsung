// Finding music on every site, SoundCloud, new releases, more of Clean up, Health's charts, and the
// copies suggested for failed songs. more.js hands over its helpers as window.MD.kit.
(function () {
  "use strict";
  const MD = window.MD, K = MD && MD.kit;
  if (!K) return;
  const { $, el, icon, put, post, plural, num, clock, toast, lost, sure, ask, goTo, served, smallButton, makeGroup, songText, options } = MD;
  const { btn, label, wait, pick, sheet, busyBar, listen, hearLink, review, section, go, more, newer, leaf, songsWord, main, right, calm } = K;
  const body = document.body, st = () => MD.state() || {};
  if (!served) body.classList.remove("notnew");
  const draws = [];
  const line = (cls, text) => el("p", "grey " + (cls || ""), text || "");
  const part = (...x) => x.filter(Boolean).join(" · ");
  /** A progress line with a Stop button. */
  function progress(stop) {
    const box = el("div", "live prog"), top = el("div", "pace-top"), words = el("span", "grow"), m = busyBar();
    top.append(words); if (stop) top.append(btn("Stop", stop)); box.append(top, m); box.hidden = true;
    return { box, show(on, text, at, total) { box.hidden = !on; put(words, text || ""); m.classList.toggle("unknown", !total); m.firstChild.style.transform = total ? "scaleX(" + Math.min(1, at / total) + ")" : ""; } };
  }

  // ==== Finding music on every site ========================================================
  const links = $("links"), addPanel = links.closest("section");
  const find = el("section", "panel for-download is-new findbox"), fWords = el("input"), fSay = el("p", "says");
  fWords.type = "search"; fWords.placeholder = "Song name or artist"; fWords.setAttribute("aria-label", "Search for music"); fWords.autocomplete = "off"; fWords.spellcheck = false;
  fSay.setAttribute("role", "status");
  const fGo = btn("Find", () => look(fWords.value.trim(), fGo), { main: true, icon: "look" });
  const fAI = btn("Ask AI", () => {
    if (!more().ai.on) return sure("Choose an AI helper first?", "It works out which song you mean from a line you remember, or how it feels.", "Open Settings").then(y => { if (y) MD.settings("aiPart"); });
    look(fWords.value.trim(), fAI, true);
  }, { icon: "spark", title: "Say what it's like, or a line you remember" });
  const fAcross = progress(() => go("find/stop", {}).catch(lost));
  { const two = el("div", "two"); two.append(fAI, fGo);
    find.append(el("h2", "", "Search for music"), line("hint", "Type a song's name or an artist: it looks on Spotify, YouTube and 7 more sites at once. Don't know the name? Describe it, or type a line you remember, and click Ask AI."), fWords, two, fSay, fAcross.box);
    addPanel.before(find); }
  fWords.addEventListener("keydown", ev => { if (ev.key === "Enter") fGo.click(); });
  function look(text, b, ai) {
    put(fSay, ""); fSay.classList.remove("warn");
    if (!text) { fWords.focus(); fWords.placeholder = ai ? "Say what it's like, or a line you remember" : "Song name or artist"; return Promise.resolve(); }
    if (/^\S*open\.spotify\.com\/\S+$/i.test(text)) { links.value = text; links.dispatchEvent(new Event("input")); $("addBtn").click(); fWords.value = ""; return Promise.resolve(); }
    const bad = why => { put(fSay, why); fSay.classList.add("warn"); };
    return wait(b, ai ? "Thinking…" : "Looking…", () => go(ai ? "find/ai" : "find", { text })).then(r => {
      if (!r.ok) return bad(r.message || "");
      found(r, /^\S+\.\S+\/\S+$/.test(text), ai);
    });
  }
  function found(r, all, ai) {
    const sites = x => (x.sites || ["Spotify"]).slice(0, 3).join(", ") + (x.sites && x.sites.length > 3 ? " and " + (x.sites.length - 3) + " more" : "");
    const sh = review(r.name || (ai ? "Is it one of these?" : "What I found"), part(songsWord(r.rows.length), r.silent && r.silent.length ? "No answer from " + r.silent.join(", ") : "", (r.lost || []).length ? "Not found: " + r.lost.slice(0, 4).join(", ") : "") + ". Tick the ones you want.",
      r.rows.map(x => ({ id: x.id, song: x, title: x.title, under: part(x.artists.join(", "), x.album && x.album !== x.title ? x.album : "", x.seconds ? clock(x.seconds) : "", x.have ? "You have it" : ""), third: sites(x), hear: x.hear, on: all && !x.have })),
      n => "Download " + songsWord(n), picked => go("get", { songs: picked.map(x => x.song), name: r.name || "Songs you found" }));
    return sh;
  }
  // The Add music box takes links from other sites, and plain names, too.
  const lines = () => links.value.split(/\r?\n/).map(l => l.trim()).filter(Boolean), isSpotify = l => /spotify\.(com|link)|^spotify:/i.test(l);
  $("addBtn").addEventListener("click", ev => {
    const list = lines(), others = list.filter(l => !isSpotify(l));
    if (!newer() || others.length !== 1 || list.length !== 1) return;
    ev.stopImmediatePropagation();
    put($("msg"), ""); $("rejects").replaceChildren();
    const text = others[0];
    wait($("addBtn"), "Looking…", () => go("find", { text })).then(r => {
      if (!r.ok) { const li = el("li", "", r.message); return $("rejects").replaceChildren(li); }
      links.value = ""; put($("linkCheck"), "");
      found(r, /^\S+\.\S+\/\S+$/.test(text));
    });
  }, true);
  links.addEventListener("input", () => {
    const list = lines();
    if (!newer() || list.length !== 1 || isSpotify(list[0])) return;
    put($("linkCheck"), /\.\S+\//.test(list[0]) ? "Ready: I'll show the songs at that link." : "Ready: I'll look for that on every site."); $("linkCheck").classList.remove("warn");
  });
  let findN = null;
  draws.push(m => {
    put($("linkHint"), "Spotify links, one per line. A link from another music site works too, or just a song's name.");
    const f = m.find, on = f.status === "running";
    fAcross.show(on, "Getting “" + f.now + "”", f.done, f.total);
    if (findN !== null && findN !== f.n && f.told) toast(f.told);
    findN = f.n;
  });
  // How many songs at once
  const AT_ONCE = [1, 2, 3, 4, 5, 6, 8, 10, 12].map(n => [n, n === 1 ? "1 song" : n + " songs"]);
  AT_ONCE.unshift([0, "Automatic"]);
  { const row = MD.selectRow("at_once", "Songs at the same time", "", AT_ONCE); row.classList.add("is-new", "at-once"); $("alsoVideos").closest("label").after(row); }

  // ---- Copies of a song that couldn't be downloaded ------------------------------------
  MD.hints = (s, li) => {
    if (s.hints === undefined || !newer() && served) return;
    const box = el("div", "hintbox");
    if (s.looking) { const p = line(); p.append(icon("spin", "spin"), " Looking for copies of it…"); box.append(p); }
    else if (s.hints === null) { if (!options().recommend) return; box.append(line("", "I'll look for copies of it when nothing is downloading.")); }
    else {
      const again = btn("Look again", () => ask("/api/more/hints/again", { id: s.id }), { icon: "again" });
      if (!s.hints.length) { const p = el("div", "acts"); p.append(line("grow", "Nothing like it turned up on YouTube, SoundCloud, Audius or the Internet Archive."), again); box.append(p); }
      else {
        box.append(el("b", "", s.hints.length === 1 ? "Is this it?" : "Is it one of these?"));
        s.hints.forEach(h => {
          const c = el("div", "copy"), t = el("div", "grow"), acts = el("div", "acts");
          t.append(el("b", "", h.title), el("span", "grey", part(h.source, h.by, h.seconds ? clock(h.seconds) : "", h.views ? h.views + " plays" : "")));
          if (h.warn) { const w = el("div", "chips-in"); w.append(el("span", "chip warn", h.warn)); t.append(w); }
          acts.append(listen(hearLink(h.link)), smallButton("Download this one", b => ask("/api/failed/pick", { id: s.id, link: h.link }, b), !h.warn));
          c.append(t, acts); box.append(c);
          MD.right(c, () => [...MD.buttonItems(c), { icon: "paste", words: "Copy its link", run: () => MD.copyText(h.link) }]);
        });
        const p = el("div", "acts"); p.append(again); box.append(p);
      }
    }
    li.appendChild(box);
  };

  // ==== SoundCloud =======================================================================
  const C = section("for-organize part-match is-new", "SoundCloud", right);
  put(C.line, "See which songs on a SoundCloud page aren't on this PC yet");
  const cTools = el("div", "tools"), cLink = el("input", "find"), cErr = el("p", "why"), cBox = el("div", "groups"), cNote = el("p", "grey note");
  cLink.type = "text"; cLink.placeholder = "A link to the likes, a playlist or a profile"; cLink.setAttribute("aria-label", "SoundCloud link"); cLink.spellcheck = false;
  const cGo = btn("Compare", () => { if (!cGo.disabled) { cGo.disabled = true; go("cloud/start", { link: cLink.value.trim() }).then(r => { if (!r.ok) { toast(r.message); cGo.disabled = false; } }).catch(() => { cGo.disabled = false; lost(); }); } }, { main: true }), cAcross = progress(() => go("cloud/stop", {}).catch(lost));
  cLink.addEventListener("keydown", ev => { if (ev.key === "Enter") cGo.click(); });
  cTools.append(cLink, cGo); C.s.append(cTools, cAcross.box, cErr, cNote, cBox); cErr.hidden = cNote.hidden = true;
  const song = (r, li) => { songText(li, r.title, r.artist, r.seconds ? clock(r.seconds) : ""); if (r.link) li.appendChild(listen(hearLink(r.link))); };
  const both = (r, li) => songText(li, r.title + " by " + r.artist, r.file ? "You have: " + r.file.split("/").join(" › ") : "", r.why || "");
  const decide = same => (ids, g) => go("cloud/decide", { same, rows: g.rows.filter(r => !ids || ids.includes(r.id)).map(r => ({ id: r.id, file: r.file })) });
  const cloudGroup = (which, pic, title, about, o) => makeGroup(cBox, Object.assign({ icon: pic, title, about, list: "/api/more/cloud/list", body: { which }, search: true, pick: true, row: song, file: which === "ask" || which === "both" }, o));
  const cGroups = {
    missing: cloudGroup("missing", "down", "Missing", "On SoundCloud, but not on this PC.", { open: true, note: (g, n) => "The same song comes from Spotify when it's there, with its cover. If not, straight from SoundCloud.", buttons: [
      { main: true, all: true, one: "Download it", icon: "down", label: (n, g) => n ? "Download " + songsWord(n) : g.find ? "Download these" : "Download all " + num(g.count), run: ids => ask("/api/more/cloud/get", ids ? { ids } : {}) },
      { one: "Not interested", icon: "cross", label: n => "Not interested", run: ids => go("cloud/ignore", { ids: ids || undefined, on: true }) }] }),
    ask: cloudGroup("ask", "alert", "Is it the same song?", "You have something close.", { warn: true, row: both, buttons: [
      { main: true, one: "They're the same", icon: "check", label: n => "They're the same", run: decide(true) }, { one: "Not the same", icon: "cross", label: n => "Not the same", run: decide(false) }] }),
    both: cloudGroup("both", "check", "On this PC", "You have these.", { pick: false, row: both }),
    locked: cloudGroup("locked", "stop", "Only a preview", "SoundCloud plays these in full only for people who pay.", { buttons: [
      { one: "Look for it on Spotify", icon: "look", label: n => "Look on Spotify", run: ids => ask("/api/more/cloud/get", { ids: ids || [] }) }] }),
    ignored: cloudGroup("ignored", "cross", "Not interested", "You said no to these.", { buttons: [{ one: "Put it back", icon: "back", label: n => "Put back", run: ids => go("cloud/ignore", { ids: ids || undefined, on: false }) }] })
  };
  let cOpened = null, cTyped = false;
  cLink.addEventListener("input", () => { cTyped = true; });
  draws.push(m => {
    const c = m.cloud;
    if (!c) { C.s.hidden = true; return; }
    const on = c.status === "running";
    if (!cTyped && c.link && cLink.value !== c.link && document.activeElement !== cLink) cLink.value = c.link;
    cGo.disabled = on; put(cGo, c.counts ? "Compare again" : "Compare");
    put(C.line, c.counts ? part(c.name ? "“" + c.name + "”" : "", songsWord(c.counts.all), c.when ? "Checked at " + c.when : "") : "See which songs on a SoundCloud page aren't on this PC yet");
    cAcross.show(on, c.step, c.at, c.total);
    cErr.hidden = !c.error; put(cErr, c.error);
    const note = [c.told, c.notes].filter(Boolean).join(" "); cNote.hidden = !note; put(cNote, note);
    cBox.hidden = !c.counts;
    if (c.counts) { Object.keys(cGroups).forEach(k => cGroups[k].update(c.counts[k] || 0, "run" + c.run, cOpened === null)); cOpened = c.run; }
  });

  // ==== New releases =====================================================================
  const N = section("for-organize part-new is-new", "New releases", right);
  const nGo = btn("Check now", () => go("new/start", {}).then(r => { if (!r.ok) toast(r.message); }).catch(lost), { main: true }), nAcross = progress(() => go("new/stop", {}).catch(lost)), nErr = el("p", "why"), nBox = el("div", "groups");
  const nNone = el("p", "empty grey", "Looks up your artists and lists what they put out lately that you don't have. Nothing downloads until you say so.");
  N.head.append(nGo);
  N.s.append(nAcross.box, nErr, nNone, nBox, MD.switchRow("new_music", "Tell me about new music", "Checks your artists every so often, when nothing is downloading."));
  nErr.hidden = true;
  const day = d => { const x = new Date(d + "T12:00"); return /^\d{4}-\d\d-\d\d$/.test(d || "") && !isNaN(x) ? x.toLocaleDateString(undefined, { dateStyle: "medium" }) : d || ""; };
  const nGroup = makeGroup(nBox, { icon: "note", title: "New from your artists", about: "The latest first.", list: "/api/more/new/list", search: true, pick: true, open: true, file: false,
    row: (r, li) => { songText(li, r.name, part(r.artist, (r.kind || "").replace(/s$/, ""), day(r.date)), r.have ? "You have " + r.have + " of " + r.total : songsWord(r.total)); if (r.fresh) li.appendChild(el("span", "chip", "New")); li.title = (r.missing || []).slice(0, 12).join(", "); },
    items: r => [MD.youtube(r.name, r.artist)],
    buttons: [{ main: true, all: true, one: "Download it", icon: "down", label: (n, g) => n ? "Download " + plural(n, "release") : g.find ? "Download these" : "Download them all", run: ids => ask("/api/more/new/get", ids ? { ids } : {}) },
      { one: "Not interested", icon: "cross", label: n => "Not interested", run: (ids, g) => go("new/gone", { ids: ids || g.rows.map(r => r.id) }) }] });
  let nOpened = false, nNews = null, nSeen = -1;
  draws.push(m => {
    const v = m.new, on = v.status === "running", here = body.dataset.page === "organize" && body.dataset.part === "new";
    nGo.disabled = on; put(nGo, on ? "Checking…" : v.last ? "Check again" : "Check now");
    put(N.line, on ? "" : v.last ? part(v.count ? plural(v.count, "release") + " you don't have" : "Nothing new", "Last checked " + new Date(v.last * 1000).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })) : "");
    nAcross.show(on, v.step, v.at, v.total); nErr.hidden = !v.error; put(nErr, v.error);
    nNone.hidden = on || v.count > 0; if (v.last && !v.count) put(nNone, "Nothing new from your artists. You have it all.");
    nBox.hidden = !v.count;
    if (here && v.count) { nGroup.update(v.count, "run" + v.run + "|" + v.count, !nOpened); nOpened = true; }
    $("newCount").hidden = !v.fresh; put($("newCount"), num(v.fresh));
    if (here && v.fresh && nSeen !== v.run) { nSeen = v.run; setTimeout(() => go("new/seen", {}).catch(() => {}), 4000); }
    if (nNews !== null && nNews !== v.news.n && v.news.words) toast(v.news.words);
    nNews = v.news.n;
  });

  // ==== Clean up: more to work with =======================================================
  const KINDS = { name: ["File names", "renamed"], place: ["Wrong folder", "moved"], title: ["Titles inside files", "retitled"], artist: ["Artist names", "fixed"], album: ["Album names", "fixed"], owner: ["Album artist", "filled in"], track: ["Track number", "filled in"], same: ["Year and genre", "filled in"] };
  const preB = btn("Preview everything", () => preview(), { icon: "look" }), pastB = btn("Past changes", () => wait(pastB, "One moment…", () => go("clean/rounds", {})).then(past), { icon: "clock" });
  preB.classList.add("is-new"); pastB.classList.add("is-new");
  $("undoBtn").before(preB, pastB);
  const show = s => s.split("/").join(" › ");
  function preview() {
    const n = st().cleanup && st().cleanup.counts;
    if (!n) return $("scanBtn").click();
    const kinds = Object.keys(KINDS).filter(k => n[k]), on = new Set(kinds);
    if (!kinds.length) return toast("Everything is tidy. There's nothing to change.");
    const sh = sheet("Nothing has changed yet", "Choose what to include, and see what would happen.", "wide"), chips = el("div", "chips"), sums = el("div", "sums"), list = el("div", "befores-in");
    const few = btn("Try it on 5 songs", () => doIt(few, true)), all = btn("", () => doIt(all), { main: true });
    let turn = 0;
    const picks = () => Object.fromEntries([...on].map(k => [k, null]));
    kinds.forEach(k => {
      const b = btn(KINDS[k][0] + " " + num(n[k]), () => { on.has(k) ? on.delete(k) : on.add(k); b.setAttribute("aria-pressed", on.has(k)); paint(); });
      b.setAttribute("aria-pressed", "true"); chips.appendChild(b);
    });
    function paint() {
      const me = ++turn;
      few.disabled = all.disabled = true;
      go("clean/preview", { picks: picks() }).then(p => {
        if (me !== turn || !sh.d.open) return;
        sums.replaceChildren(...[["Songs", num(p.songs)], ["Changes", num(p.changes)], ["New folders", num(p.folders)]].map(([k, v]) => { const d = el("div"); d.append(el("b", "", v), el("span", "grey", k)); return d; }));
        list.replaceChildren(...Object.keys(p.samples).flatMap(k => [el("h3", "", KINDS[k][0] + ", " + songsWord(p.counts[k])), ...p.samples[k].map(x => {
          const d = el("div", "stays-2"), was = KINDS[k][1] === "renamed" || k === "place" ? show(x.file) : x.was || "Blank";
          const a = el("div"), b = el("div"); a.append(el("span", "chip quiet", "Before"), el("span", "grey", was)); b.append(el("span", "chip", "After"), el("span", "", show(x.to)));
          if (KINDS[k][1] !== "renamed" && k !== "place") d.appendChild(el("b", "", leaf(x.file)));
          d.append(a, b); MD.right(d, () => MD.fileItems(x.file)); return d;
        }), p.counts[k] > p.samples[k].length ? line("", "And " + num(p.counts[k] - p.samples[k].length) + " more.") : ""]));
        few.disabled = all.disabled = !p.songs; few.hidden = p.songs <= 5; label(all, "Change " + songsWord(p.songs));
        if (!p.songs) list.replaceChildren(line("empty", "Nothing is ticked."));
      }).catch(lost);
    }
    function doIt(b, some) {
      wait(b, "Working…", () => go("clean/apply", { picks: picks(), few: !!some }).then(r => r.ok ? settled().then(() => r) : r)).then(r => {
        if (!r.ok) return sh.say(r.message, true);
        if (!some) { sh.close(); return toast("Done. You can undo it under Past changes."); }
        sh.say("5 songs are done. Look at them, then do the rest. Past changes can put them back.");
        paint();
      });
    }
    sh.inside.append(chips, sums, list); sh.foot(btn("Cancel", sh.close), few, all);
    paint();
  }
  /** When the change that's being made is finished. */
  function settled() {
    return new Promise(done => { let n = 0; const t = setInterval(() => { const c = st().cleanup; if (++n > 4 && (!c || c.status !== "running") || n > 4000) { clearInterval(t); done(); } }, 150); });
  }
  const moment = w => { const d = new Date(String(w || "").replace(" ", "T")); return isNaN(d) ? w : d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }); };
  function past(r) {
    if (!r.ok) return toast(r.message);
    const sh = sheet("Past changes", r.rows.length ? "The latest first. Undoing one also undoes the ones above it." : "Nothing has been changed yet.", "wide"), ul = el("ul", "songs big");
    const words = { moved: "moved", named: "renamed", details: "details changed", covers: "covers changed" };
    r.rows.forEach(x => {
      const li = el("li"), b = btn(x.n === 1 ? "Undo" : "Undo back to here", () => sure(x.n === 1 ? "Undo this change?" : "Undo the last " + num(x.n) + " changes?", "The songs get their old names, places and details back.", "Undo")
        .then(y => y && wait(b, "Undoing…", () => go("clean/undo", { n: x.n }).then(a => a.ok ? settled().then(() => a) : a)).then(a => { if (!a.ok) return sh.say(a.message, true); sh.close(); toast("Undone."); })));
      songText(li, [moment(x.when), songsWord(x.songs)].filter(Boolean).join(", "), Object.keys(x.kinds).map(k => num(x.kinds[k]) + " " + words[k]).join(", "), x.names.join(", "));
      li.appendChild(b); ul.appendChild(li);
    });
    sh.inside.append(ul);
  }
  const W = section("for-organize part-clean is-new", "More you could do", right);
  put(W.line, "Each one shows you a list first. Nothing changes until you agree.");
  const wGrid = el("div", "cardgrid"), wSaid = {}, run = t => () => MD.extra.runTool(t);
  W.s.append(wGrid);
  [["genre", "note", "Missing genres", "Looks up what kind of music each song is.", "Find genres", run("genres")],
    ["art", "pic", "Missing covers", "Finds the pictures of songs that have none.", "Find covers", run("art")],
    ["words", "mic", "Missing words", "Looks up lyrics, and saves them with the songs.", "Find words", run("words")],
    ["details", "look", "Messy names", "Works out the real title and artist.", "Work them out", run("detective")],
    ["twins", "copy", "Duplicates", "Songs you have more than once.", "Compare them", () => goTo("organize", "twins")],
    ["", "alert", "Wrong versions", "Live, slowed or too-long copies you may not want.", "Find them", run("wrong")],
    ["", "pen", "Same artist, two names", "Artists written in more than one way.", "Find them", run("artists")],
    ["", "folder", "Folder check-up", "Files that aren't music, and songs set aside.", "Check", () => goTo("organize", "folders")],
    ["", "list", "Another folder layout", "See before and after, for every song.", "Preview", () => { goTo("organize", "clean"); $("arrangeBtn").click(); $("arrangeBox").scrollIntoView({ block: "nearest" }); }]
  ].forEach(([key, pic, title, help, words, act]) => {
    const c = el("div", "tool"), top = el("div", "tool-top"), b = el("span", "badge"), t = el("span", "grow"), acts = el("div", "acts"), said = line();
    top.style.cursor = "default"; b.appendChild(icon(pic)); t.append(el("b", "", title), el("span", "grey", help)); top.append(b, t);
    acts.append(said, btn(words, act)); c.append(top, acts); wGrid.appendChild(c);
    if (key) wSaid[key] = said;
    MD.right(c, () => [{ icon: pic, words, run: act }]);
  });
  let wSign = "";
  draws.push(() => {
    if (body.dataset.page !== "organize" || body.dataset.part !== "clean") return;
    const c = st().cleanup || {}, sign = (st().library && st().library.run) + "|" + c.run;
    preB.hidden = !c.counts; preB.disabled = pastB.disabled = c.status === "running";
    if (sign === wSign || c.status === "running") return;
    wSign = sign;
    go("health", {}).then(r => r.rows && r.rows.forEach(x => { if (wSaid[x.id]) put(wSaid[x.id], x.percent >= 100 ? "Nothing to do." : x.said.replace(/^(\d\S* songs?) don't\.$/, "$1 to do.").replace(/^As far as I've looked: (.+)\.$/, "$1 done so far.")); })).catch(() => { wSign = ""; });
  });

  // ==== Health over time ===================================================================
  const ns = "http://www.w3.org/2000/svg", svg = (name, o) => { const x = document.createElementNS(ns, name); Object.keys(o).forEach(k => x.setAttribute(k, o[k])); return x; };
  const short = d => new Date(d + "T12:00").toLocaleDateString(undefined, { month: "short", day: "numeric" });
  function card(title, under) { const c = el("div", "chart"); c.append(el("h3", "", title), line("", under)); return c; }
  /** A line over time. points: [[day, value]] */
  function lineChart(points, unit) {
    const box = el("div", "plot"), vals = points.map(p => p[1]), top = unit === "%" ? 100 : Math.max(...vals), low = Math.min(...vals), room = Math.max((top - low) * .25, unit === "%" ? 4 : 2);
    const from = Math.max(0, low - room), to = unit === "%" ? 100 : top + room, w = 600, h = 150;
    const x = i => points.length === 1 ? w / 2 : i / (points.length - 1) * w, y = v => h - (v - from) / (to - from || 1) * h;
    const s = svg("svg", { viewBox: "0 0 600 150", preserveAspectRatio: "none", role: "img" });
    s.setAttribute("aria-label", "From " + vals[0] + unit + " on " + short(points[0][0]) + " to " + vals[vals.length - 1] + unit + " on " + short(points[points.length - 1][0]));
    [0, .5, 1].forEach(f => s.appendChild(svg("line", { x1: 0, x2: w, y1: h * f, y2: h * f, class: "rule" })));
    const path = points.map((p, i) => (i ? "L" : "M") + x(i).toFixed(1) + " " + y(p[1]).toFixed(1)).join("");
    if (points.length > 1) s.append(svg("path", { d: path + "L" + w + " " + h + "L0 " + h + "Z", class: "under" }), svg("path", { d: path, class: "over" }));
    const dot = el("i", "dot"), tip = el("span", "tip"), ends = el("div", "ends");
    const at = i => { dot.style.left = tip.style.left = x(i) / w * 100 + "%"; dot.style.top = y(points[i][1]) / h * 100 + "%"; put(tip, short(points[i][0]) + ": " + num(points[i][1]) + unit); tip.style.transform = "translateX(" + (i / Math.max(1, points.length - 1) * -100) + "%)"; };
    at(points.length - 1);
    box.addEventListener("pointermove", ev => { const r = s.getBoundingClientRect(); at(Math.max(0, Math.min(points.length - 1, Math.round((ev.clientX - r.left) / r.width * (points.length - 1))))); });
    box.addEventListener("pointerleave", () => at(points.length - 1));
    const hold = el("div", "hold"); hold.append(s, dot, tip);
    ends.append(el("span", "grey", short(points[0][0])), el("span", "grey", "Today"));
    box.append(hold, ends);
    return box;
  }
  function barChart(rows) {
    const box = el("div", "bars"), most = Math.max(1, ...rows.map(r => r.n));
    rows.forEach((r, i) => { const c = el("div", "bar-col"), b = el("i"); b.style.height = Math.max(r.n ? 3 : 1, r.n / most * 100) + "%"; c.title = "Week of " + short(r.week) + ": " + songsWord(r.n); c.append(el("span", "grey", r.n === most || i === rows.length - 1 ? num(r.n) : ""), b); box.appendChild(c); });
    const out = el("div", "plot"), ends = el("div", "ends"); ends.append(el("span", "grey", "Week of " + short(rows[0].week)), el("span", "grey", "This week")); out.append(box, ends);
    return out;
  }
  function charts(r) {
    if (!r.past) return [];
    const grid = el("div", "charts"), past = r.past.filter(p => p.overall != null).slice(-120), now = r.overall, then = r.then;
    const by = then && then.overall != null && now != null ? Math.round(now) - Math.round(then.overall) : null;
    const a = card("Progress", by === null ? "Today is the first day with a score. The line grows from here, day by day." : by ? (by > 0 ? "Up " : "Down ") + Math.abs(by) + (Math.abs(by) === 1 ? " point" : " points") + " since " + short(then.day) + "." : "The same as on " + short(then.day) + ".");
    const tabs = el("div", "tabs vidtabs"), spot = el("div"); let which = MD.kept("healthline", "overall");
    const draw = () => { spot.replaceChildren(past.length ? lineChart(past.map(p => [p.day, which === "songs" ? p.songs : Math.round(p.overall)]), which === "songs" ? " songs" : "%") : ""); tabs.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", b.dataset.k === which)); };
    [["overall", "Score"], ["songs", "Songs"]].forEach(([k, words]) => { const b = el("button", "", words); b.type = "button"; b.dataset.k = k; b.addEventListener("click", () => { which = k; MD.keep("healthline", k); draw(); }); tabs.appendChild(b); });
    a.append(tabs, spot); if (past.length > 1) draw(); else { tabs.hidden = true; spot.replaceChildren(past.length ? lineChart(past.map(p => [p.day, Math.round(p.overall)]), "%") : ""); }
    grid.appendChild(a);
    if (r.added && r.added.length) { const total = r.added.reduce((n, w) => n + w.n, 0), b = card("Songs added", songsWord(total) + " in the last " + r.added.length + " weeks."); b.append(barChart(r.added)); grid.appendChild(b); }
    const t = r.tidied || {}, done = [["moved", "moved to a better folder"], ["named", "renamed"], ["details", "details fixed"], ["covers", "covers added"]].filter(([k]) => t[k]);
    if (done.length) { const c = card("Tidied so far", "Everything here can still be undone."), d = el("div", "sums"); done.forEach(([k, words]) => { const x = el("div"); x.append(el("b", "", num(t[k])), el("span", "grey", words)); d.appendChild(x); }); c.append(d); grid.appendChild(c); }
    return [grid];
  }
  MD.newer = { on: () => newer(), look: text => { goTo("download"); fWords.value = text; fGo.click(); fWords.scrollIntoView({ block: "center" }); }, health: r => charts(r) };

  // ==== Settings =========================================================================
  let built = false;
  function settings() {
    if (built || !newer() || !$("aiPart")) return;
    built = true;
    const p = el("section", "choices"), q = el("section", "choices");
    p.append(el("h3", "", "Downloads"), MD.selectRow("at_once", "Songs at the same time", "Automatic finds the quickest number by itself, and eases off when YouTube asks for a break. Pick your own from the next link on.", AT_ONCE),
      MD.switchRow("get_genre", "Find each new song's genre", "Looked up and saved in the file. Left blank if nobody knows it."));
    q.append(el("h3", "", "Suggestions"), MD.switchRow("recommend", "Suggest copies of failed songs", "Looks around for each one while nothing is downloading. You choose."),
      MD.switchRow("new_music", "Tell me about new music", "When an artist you have puts something out."));
    $("controlRows").children[0].after(p, q);
    MD.choiceDraws.forEach(f => f(options()));
  }
  MD.draws.push(() => {
    settings();
    if (newer()) draws.forEach(f => f(more()));
  });
  document.addEventListener("md-page", () => { if (newer()) draws.forEach(f => f(more())); });
  if (!served) { put($("linkHint"), "Spotify links, one per line. A link from another music site works too, or just a song's name."); [cBox, nBox].forEach(x => { x.hidden = true; }); preB.hidden = pastB.hidden = true; }
})();
