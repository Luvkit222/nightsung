// Health, Ask AI, Duplicates, Folder check-up, Smart sort, Unreleased, and the windows that open
// from a right-click. index.html hands over its helpers as window.MD, library.js the player as MD.lib.
(function () {
  "use strict";
  const MD = window.MD, lib = MD && MD.lib;
  if (!lib) return;
  const { $, el, icon, put, post, plural, num, clock, span, size, toast, lost, sure, ask, goTo, served, TOKEN, smallButton, makeGroup, songText, choose, options } = MD;
  const body = document.body, calm = matchMedia("(prefers-reduced-motion: reduce)");
  const more = () => { const s = MD.state(); return s && s.more || null; };
  const PHONE = !!window.ON_PHONE;
  const newer = () => !!(more() && more().v >= 3);
  const go = (what, data) => post("/api/more/" + what, data);
  const songsWord = n => plural(n, "song");
  const leaf = f => f.split("/").pop(), path = f => f.replace(/^\*/, "").split("/").slice(0, -1).join(" › ");
  const main = document.querySelector("main"), right = document.querySelector("main > .right");
  MD.more = true;
  if (!served) body.classList.remove("nomore");

  // ==== Small pieces ==================================================================
  function btn(label, run, o) {
    const b = smallButton(label, run, o && o.main);
    if (o && o.icon) b.prepend(icon(o.icon));
    if (o && o.title) b.title = o.title;
    return b;
  }
  /** Change a button's words, keeping its picture. */
  function label(b, text, pic) { if (b.textContent !== text) b.replaceChildren(...(pic ? [icon(pic)] : []), text); }
  /** Do something slow from a button: it waits, says what went wrong, and comes back. */
  function wait(b, words, work) {
    const was = [...b.childNodes];
    b.disabled = true; b.replaceChildren(icon("spin", "spin"), words);
    return work().catch(() => { lost(); return { ok: false, message: "" }; }).then(r => { b.disabled = false; b.replaceChildren(...was); return r; });
  }
  function field(label, value, o) {
    const l = el("label", "field", label), i = el(o && o.area ? "textarea" : "input", "wide");
    if (!(o && o.area)) i.type = o && o.type || "text";
    i.value = value || ""; i.spellcheck = false; i.autocomplete = "off";
    if (o && o.hint) i.placeholder = o.hint;
    l.appendChild(i);
    return [l, i];
  }
  function pick(list, value, label) {
    const s = el("select");
    list.forEach(([v, words]) => { const o = el("option", "", words); o.value = v; s.appendChild(o); });
    s.value = value; s.setAttribute("aria-label", label);
    return s;
  }
  /** A window over the page. */
  function sheet(title, under, cls) {
    const d = el("dialog", "sheet " + (cls || "")), top = el("div", "head"), words = el("div", "grow"), inside = el("div", "sheet-in"), said = el("p", "says"), foot = el("div", "two");
    words.append(el("h2", "", title), el("p", "grey", under || ""));
    top.append(words, MD.button("btn round", "cross", "Close", () => d.close()));
    said.setAttribute("role", "status");
    foot.hidden = true;
    d.append(top, inside, said, foot);
    body.appendChild(d);
    const gone = [hush];
    d.addEventListener("close", () => { gone.forEach(f => f()); d.remove(); });
    d.addEventListener("click", ev => { if (ev.target === d) { const r = d.getBoundingClientRect(); if (ev.clientX < r.left || ev.clientX > r.right || ev.clientY < r.top || ev.clientY > r.bottom) d.close(); } });
    d.showModal();
    return { d, inside, under: words.lastChild, close: () => d.close(), onclose: f => gone.push(f),
      say: (text, warn) => { put(said, text || ""); said.classList.toggle("warn", !!warn); },
      foot: (...b) => { foot.hidden = !b.length; foot.replaceChildren(...b); } };
  }
  const busyBar = () => { const m = el("div", "meter unknown"); m.appendChild(el("i")); m.setAttribute("role", "progressbar"); return m; };
  /** One line of text to type. */
  function typed(title, under, value, yes, run) {
    const sh = sheet(title, under), [l, i] = field("", value);
    const save = btn(yes, () => wait(save, "Saving…", () => run(i.value.trim())).then(r => { if (r.ok) { sh.close(); toast(r.message || "Saved."); } else sh.say(r.message, true); }), { main: true });
    i.setAttribute("aria-label", title);
    i.addEventListener("keydown", ev => { if (ev.key === "Enter") save.click(); });
    sh.inside.appendChild(l); sh.foot(btn("Cancel", sh.close), save);
    i.focus(); i.select();
  }
  // a message while a window is open shows above it
  new MutationObserver(() => {
    const t = $("toast");
    if (!t.showPopover) return;
    try {
      if (!t.hidden && document.querySelector("dialog[open]")) { t.popover = "manual"; t.hidePopover(); t.showPopover(); }
      else if (t.hidden && t.popover) t.removeAttribute("popover");
    } catch (e) { /* it shows behind, then */ }
  }).observe($("toast"), { attributes: true, attributeFilter: ["hidden"], childList: true });

  // ---- Listening to something before choosing it -------------------------------------------
  const ear = new Audio();
  let earBtn = null;
  const paintEar = (b, what) => { b.replaceChildren(icon({ off: "play", wait: "spin", on: "stop" }[what], what === "wait" ? "spin" : ""), { off: "Listen", wait: "Fetching…", on: "Stop" }[what]); };
  function hush() { ear.pause(); if (earBtn) paintEar(earBtn, "off"); earBtn = null; }
  ear.addEventListener("ended", hush);
  ear.addEventListener("error", () => { if (earBtn) { hush(); toast("That one can't be played here."); } });
  lib.media.addEventListener("play", hush);
  /** get: () => a promise of an address, or an error's words. together: start where the last one was. */
  function listen(get, together) {
    const b = btn("", () => {
      if (earBtn === b) return hush();
      const spot = together && earBtn ? ear.currentTime : 0;
      hush(); earBtn = b; paintEar(b, "wait");
      get().then(src => {
        if (earBtn !== b) return;
        lib.media.pause();
        ear.src = src; ear.volume = lib.media.volume;
        ear.onloadedmetadata = () => { if (spot > 2 && spot < ear.duration - 5) ear.currentTime = spot; };
        paintEar(b, "on");
        ear.play().catch(() => {});
      }, why => { if (earBtn === b) hush(); toast(typeof why === "string" && why ? why : "That one couldn't be fetched."); });
    });
    paintEar(b, "off");
    return b;
  }
  const hearLink = link => () => go("swap/hear", { link }).then(r => { if (!r.ok) throw r.message; return "/api/copy?t=" + encodeURIComponent(TOKEN) + "&id=" + r.id; });
  const hearFile = file => () => Promise.resolve(lib.address("file", file));

  /** A list of songs to play. */
  function songList(files, o) {
    const songs = files.map(f => lib.find(f)).filter(Boolean), ul = el("ul", "songs plays");
    songs.slice(0, 200).forEach((s, i) => {
      const li = el("li"), pic = lib.art(s), img = pic.querySelector("img");
      if (img) { img.loading = "lazy"; img.src = img.dataset.src; img.removeAttribute("data-src"); }
      li.tabIndex = 0; li.setAttribute("role", "button"); li.setAttribute("aria-label", "Play " + s.title);
      li.appendChild(pic); songText(li, s.title, s.artist, s.seconds ? clock(s.seconds) : "");
      const play = () => lib.start(songs, i);
      li.addEventListener("click", play);
      li.addEventListener("keydown", ev => { if (ev.key === "Enter") play(); });
      MD.right(li, () => lib.songItems(s));
      ul.appendChild(li);
    });
    const tools = el("div", "tools");
    tools.append(btn("Play all", () => lib.start(songs, 0), { main: true, icon: "play" }), btn("Save as a playlist", () => saveList(songs, o && o.name), { icon: "lines" }));
    const box = el("div");
    if (songs.length) box.append(tools, ul); else box.append(el("p", "empty grey", "Nothing to show."));
    return box;
  }
  /** Suggestions to say yes or no to. rows: [{ id, title, under, third, on, off }] */
  function review(title, under, rows, yes, run) {
    const sh = sheet(title, under, "wide"), ul = el("ul", "songs");
    const boxes = rows.map(r => {
      const li = el("li"), l = el("label", "tick"), x = el("input");
      x.type = "checkbox"; x.checked = !!r.on; x.disabled = !!r.off; x.setAttribute("aria-label", r.title);
      l.appendChild(x); li.appendChild(l); songText(li, r.title, r.under, r.third);
      if (rows.some(x => x.hear)) { const h = el("span", "hear"); if (r.hear) h.append(listen(hearLink(r.hear))); li.appendChild(h); }
      if (r.file) MD.right(li, () => MD.fileItems(r.file));
      ul.appendChild(li);
      x.addEventListener("change", count);
      return x;
    });
    const all = btn("Select all", () => { const on = boxes.some(b => !b.checked && !b.disabled); boxes.forEach(b => { if (!b.disabled) b.checked = on; }); count(); });
    const ok = btn("", () => wait(ok, "One moment…", () => Promise.resolve(run(rows.filter((r, i) => boxes[i].checked)))).then(r => {
      if (r && r.ok === false) sh.say(r.message, true); else { sh.close(); if (r && r.message) toast(r.message); }
    }), { main: true });
    function count() { const n = boxes.filter(b => b.checked).length; label(ok, yes(n)); ok.disabled = !n; }
    sh.inside.append(ul); sh.foot(all, btn("Cancel", sh.close), ok);
    count();
    return sh;
  }

  // ==== Editing a song =================================================================
  function optionRow(pic, title, help, run) {
    const b = el("button", "opt"), words = el("span", "grow");
    b.type = "button";
    words.append(el("b", "", title), el("span", "grey", help));
    b.append(icon(pic), words, icon("chev", "side-on"));
    b.addEventListener("click", run);
    return b;
  }
  function edit(s) {
    const sh = sheet("Edit", s.title + (s.artist ? " by " + s.artist : ""), "edit");
    const then = f => () => { sh.close(); f(); };
    const list = el("div", "opts");
    list.append(...[
      optionRow("repeat", "Swap for another version", "Hear the copies I can find, and keep the one you like.", then(() => swap(s))),
      optionRow("pen", "Change the details", "Title, artist, album, date and genre.", then(() => details([s]))),
      optionRow("pic", "Change the cover", PHONE ? "Choose a picture from this phone." : "Another picture, other colours, a frame, or words on it.", then(() => cover([s]))),
      optionRow("film", "Choose the music video", "Official or fan-made. Get one, or several to switch between.", then(() => videos(s))),
      optionRow("words", "Type or paste the words", "Or fix the ones that are there.", then(() => wordsSheet(s))),
      !(s.flags & 4) && optionRow("mic", "Sync the words to the singing", "The app listens and works out when each line starts.", then(() => syncNow(s))),
      optionRow("play", "Sync the words by hand", (PHONE ? "Tap the button" : "Press Space") + " the moment each line begins.", then(() => { const n = lib.now(); if (n && n.file === s.file) return handSync(s); lib.start([s], 0); setTimeout(() => handSync(s), 700); })),
      optionRow("again", "Look for the words again", "Searches for better words online.", then(() => lookAgain(s))),
      optionRow("look", "Find its details for me", "Looks the song up and suggests its real title and artist.", then(() => runTool("detective", [s.file]))),
      !inMixes(s.file) && optionRow("wave", "It's a mix", "Moves it to the artist's Mixes folder, next to Albums, EPs and Singles.", then(() => toMixes([s]))),
      optionRow("folder", inMixes(s.file) ? "Take it out of Mixes" : "Move to another release", "Puts it in another artist's or album's folder.", then(() => move([s]))),
      optionRow("note", "Rename the file", leaf(s.file), then(() => rename(s))),
      optionRow("bin", "Move to the Recycle Bin", "You can get it back from there.", then(() => lib.toBin([s])))].filter(Boolean));
    sh.inside.appendChild(list);
    MD.right(list, () => lib.songItems(s));
  }
  function rename(s) {
    const name = leaf(s.file), end = name.lastIndexOf(".");
    typed("Rename the file", "Its folder stays the same. You can undo it under Organize, Clean up.", name.slice(0, end), "Rename", v => go("song/rename", { file: s.file, name: v }));
  }
  function details(songs, album) {
    const one = songs.length === 1, sh = sheet(album ? "Edit this album" : one ? "Change the details" : "Edit " + plural(songs.length, "song"), one ? leaf(songs[0].file) : "Only what you type in changes, in all of them.");
    const fields = one ? [["title", "Title"], ["artist", "Artist"], ["albumartist", "Album artist"], ["album", "Album"], ["track", "Track number"], ["year", "Year or date"], ["genre", "Genre"]]
      : [["artist", "Artist"], ["albumartist", "Album artist"], ["album", "Album"], ["year", "Year or date"], ["genre", "Genre"]];
    const form = el("div", "form"), inputs = {}, was = {};
    fields.forEach(([k, words]) => {
      const same = songs.every(s => String(s[k] || "") === String(songs[0][k] || ""));
      was[k] = same ? String(songs[0][k] || "") : "";
      const [l, i] = field(words, was[k], { hint: same ? "" : "Different in each" });
      inputs[k] = i; form.appendChild(l);
    });
    if (one && served) go("song/details", { file: songs[0].file }).then(r => { if (r.ok && r.tags) Object.keys(inputs).forEach(k => { if (inputs[k].value === was[k]) inputs[k].value = was[k] = r.tags[k] || ""; }); }).catch(() => {});
    sh.inside.appendChild(form);
    const save = btn("Save", () => {
      const tags = {};
      Object.keys(inputs).forEach(k => { const v = inputs[k].value.trim(); if (v !== was[k]) tags[k] = v; });
      if (!Object.keys(tags).length) return sh.close();
      wait(save, "Saving…", () => post("/api/song/edit", { files: songs.map(s => s.file), tags })).then(r => { if (r.ok) { sh.close(); toast("Saved. You can undo it under Organize, Clean up."); } else sh.say(r.message, true); });
    }, { main: true });
    form.addEventListener("keydown", ev => { if (ev.key === "Enter") save.click(); });
    sh.foot(btn("Change the cover…", () => { sh.close(); cover(songs); }, { icon: "pic" }), btn("Cancel", sh.close), save);
  }
  function cover(songs) {
    if (MD.covers) return MD.covers.forSongs(songs);             // the designer (covers.js); on a phone, only another picture
    const i = el("input");
    i.type = "file"; i.accept = "image/*";
    i.addEventListener("change", () => {
      const f = i.files[0];
      if (!f) return;
      createImageBitmap(f).then(p => {
        const c = el("canvas"), k = Math.min(1, 1000 / Math.max(p.width, p.height));
        c.width = Math.round(p.width * k); c.height = Math.round(p.height * k);
        c.getContext("2d").drawImage(p, 0, 0, c.width, c.height);
        return ask("/api/more/song/cover", { files: songs.map(s => s.file), picture: c.toDataURL("image/jpeg", .9) });
      }).catch(() => toast("That picture couldn't be opened. Try a JPG or PNG."));
    });
    i.click();
  }
  // ---- Mixes: Artist › Mixes, loose, and left there by tidying -----------------------------
  const inMixes = f => /(^|\/)mixes\/[^/]+$/i.test(f) && f.split("/").length >= 3;
  function toMixes(songs) {
    const s = songs[0], sh = sheet("It's a mix", songs.length === 1 ? s.title + (s.artist ? " by " + s.artist : "") : songsWord(songs.length)), form = el("div", "form");
    const [l1, artist] = field("Whose Mixes folder", s.home || s.artist), where = el("div", "mix-moves");
    form.append(l1, where); sh.inside.appendChild(form);
    let n = 0, ready = false;
    const look = () => {
      const mine = ++n; ready = false; yes.disabled = true;
      if (!artist.value.trim()) return where.replaceChildren(el("p", "grey", "Type the artist first."));
      where.replaceChildren(el("p", "grey", "Working out where…"));
      go("song/mix", { files: songs.map(x => x.file), artist: artist.value, look: true }).then(r => {
        if (mine !== n) return;
        if (!r.ok) return where.replaceChildren(el("p", "warn", r.message));
        const moves = r.moves || [];
        if (!moves.length) return where.replaceChildren(el("p", "grey", "Already in " + r.to.replace(/\//g, " › ") + "."));
        const ul = el("ul", "mix-list");
        moves.slice(0, 30).forEach(m => { const li = el("li"); li.append(el("span", "grey", path(m.from) || "Your music folder"), el("span", "mix-arrow", " → "), el("b", "", path(m.to))); ul.appendChild(li); });
        where.replaceChildren(el("p", "", moves.length === 1 ? "It will move from and to:" : plural(moves.length, "song") + " will move:"), ul,
          ...(moves.length > 30 ? [el("p", "grey", "And " + plural(moves.length - 30, "more") + ".")] : []),
          el("p", "grey", "The file and its details stay the same. You can undo it under Organize, Clean up."));
        ready = true; yes.disabled = false;
      }).catch(() => where.replaceChildren(el("p", "warn", "The app's engine isn't answering.")));
    };
    let timer = 0;
    artist.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(look, 350); });
    const yes = btn("Move to Mixes", () => ready && wait(yes, "Moving…", () => go("song/mix", { files: songs.map(x => x.file), artist: artist.value }))
      .then(r => { if (r.ok) { sh.close(); lib.unchoose(); toast(r.message || "Moved to Mixes. You can undo it under Organize, Clean up."); } else sh.say(r.message, true); }), { main: true, icon: "wave" });
    sh.foot(btn("Cancel", sh.close), yes);
    look();
  }
  function move(songs) {
    const s = songs[0], sh = sheet("Move to another release", songs.length === 1 ? s.title : songsWord(songs.length)), form = el("div", "form");
    const [l1, artist] = field("Artist", s.home || s.artist), [l2, album] = field("Release", s.album);
    const l3 = el("label", "field", "Type"), kind = pick([["Albums", "Album"], ["EPs", "EP"], ["Singles", "Single"], ["Mixes", "Mix"]], /\/EPs\//.test(s.file) ? "EPs" : /\/Singles\//.test(s.file) ? "Singles" : "Albums", "Type");
    l3.appendChild(kind); form.append(l1, l3, l2); sh.inside.appendChild(form);
    const mixed = () => { l2.hidden = kind.value === "Mixes"; };
    kind.addEventListener("change", mixed);
    const yes = btn("Move", () => kind.value === "Mixes" ? (sh.close(), toMixes(songs.map(x => Object.assign({}, x, { home: artist.value })))) : wait(yes, "Moving…", () => go("song/move", { files: songs.map(x => x.file), artist: artist.value, kind: kind.value, album: album.value }))
      .then(r => { if (r.ok) { sh.close(); lib.unchoose(); toast(r.message || "Moved. You can undo it under Organize, Clean up."); } else sh.say(r.message, true); }), { main: true });
    sh.foot(btn("Cancel", sh.close), yes);
  }
  function saveList(songs, name) {
    typed("Save as a playlist", songsWord(songs.length) + ". Any music player can open it.", name || "My playlist", "Save", v => go("lists/save", { name: v, files: songs.map(s => s.file) }).then(r => { drawLists(true); lib.unchoose(); return r; }));
  }
  const folder = file => ask("/api/more/song/folder", { file });
  function playFile(file) {
    const s = { file, title: leaf(file).replace(/\.\w+$/, ""), artist: path(file), home: "", album: "", seconds: 0, flags: 4, video: "", hay: "" };
    lib.start([s], 0);
  }

  // ---- Swapping it for another version -------------------------------------------------
  const swap = s => swapSheet({ file: s.file, title: s.title, artist: s.artist, seconds: s.seconds });
  const swapFailed = f => swapSheet({ failed: f.id, title: f.title, artist: f.artist, seconds: f.seconds || 0 });
  function swapSheet(w) {
    const sh = sheet(w.file ? "Swap for another version" : "Choose a copy", w.title + (w.artist ? " by " + w.artist : ""), "wide");
    const yours = el("div", "mine"), tools = el("div", "tools"), bar = busyBar(), ul = el("ul", "copies");
    if (w.file) {
      const text = el("div", "grow"), from = el("span", "grey", w.seconds ? clock(w.seconds) : "");
      text.append(el("b", "", "The one you have"), from);
      yours.append(icon("note"), text, listen(hearFile(w.file), true));
      go("song/details", { file: w.file }).then(r => { if (r.ok) put(from, [w.seconds ? clock(w.seconds) : "", r.name ? leaf(w.file).split(".").pop().toUpperCase() + ", " + size(r.size) : "", /youtu/.test(r.from || "") ? "from YouTube" : /soundcloud/.test(r.from || "") ? "from SoundCloud" : r.from].filter(Boolean).join(" · ")); }).catch(() => {});
      sh.inside.appendChild(yours);
    }
    const find = el("input", "find"), again = btn("Search", () => look(find.value.trim()), { icon: "look" });
    const helper = btn("Ask AI which", () => wait(helper, "Thinking…", () => go("swap/judge", { song: w, rows: found })).then(r => {
      if (!r.ok) return sh.say(r.message, true);
      const li = ul.children[r.n];
      ul.querySelectorAll(".best").forEach(x => x.remove());
      li.querySelector(".chips-in").prepend(el("span", "chip best", "AI's choice"));
      li.scrollIntoView({ block: "nearest" }); sh.say(r.why);
    }), { icon: "spark" });
    find.type = "search"; find.value = (w.artist ? w.artist + " " : "") + w.title; find.setAttribute("aria-label", "Search for copies");
    find.addEventListener("keydown", ev => { if (ev.key === "Enter") again.click(); });
    tools.append(find, again, helper);
    helper.hidden = true;
    sh.inside.append(tools, bar, ul);
    let found = [], n = 0;
    function look(query) {
      const mine = ++n;
      bar.hidden = false; ul.replaceChildren(); sh.say("Looking on YouTube Music, YouTube, SoundCloud" + (newer() ? " and the Internet Archive…" : "…")); hush();
      go("swap/find", { file: w.file, failed: w.failed, query }).then(r => {
        if (mine !== n) return;
        bar.hidden = true;
        found = r.found || [];
        sh.say(r.ok ? found.length ? "" : "Nothing was found. Try other words." : r.message, !r.ok);
        helper.hidden = !found.length || !(more() && more().ai.on);
        ul.replaceChildren(...found.map(copy));
      }).catch(() => { if (mine === n) { bar.hidden = true; sh.say("Couldn't reach Nightsung. Is it still running?", true); } });
    }
    function copy(c, i) {
      const li = el("li", "copy" + (c.have ? " have" : "")), text = el("div", "grow"), chips = el("div", "chips-in");
      text.append(el("b", "", c.title), el("span", "grey", [c.by, c.source, c.views ? c.views + " plays" : ""].filter(Boolean).join(" · ")), chips);
      if (c.have) chips.appendChild(el("span", "chip", "The one you have"));
      else if (!i) chips.appendChild(el("span", "chip", "Closest match"));
      const off = Math.abs(c.off || 0);
      chips.appendChild(el("span", "chip " + (off > 12 ? "warn" : "quiet"), (c.seconds ? clock(c.seconds) : "Length not known") + (!c.seconds ? "" : off > 2 ? ", " + span(off) + (c.off > 0 ? " longer" : " shorter") : off || !w.seconds ? "" : ", same length")));
      if (c.other) chips.appendChild(el("span", "chip warn", c.other));
      const acts = el("div", "acts");
      const use = btn(w.file ? "Use this one" : "Download this one", () => take(c, use), { main: !i });
      acts.append(listen(hearLink(c.link), true), use);
      if (c.have) use.hidden = true;
      li.append(text, acts);
      MD.right(li, () => [...MD.buttonItems(li), { icon: "look", words: "Open its page", run: () => window.open(c.link, "_blank", "noopener") }, { icon: "paste", words: "Copy its link", run: () => MD.copyText(c.link) }]);
      return li;
    }
    function take(c, use) {
      if (!w.file) return ask("/api/failed/pick", { id: w.failed, link: c.link }, use).then(r => { if (r.ok) sh.close(); });
      sure("Swap for this version?", "Your copy of “" + w.title + "” goes to the Recycle Bin. The new one keeps its name, cover and details.", "Swap").then(yes => {
        if (!yes) return;
        const playing = lib.now() && lib.now().file === w.file;
        hush(); lib.media.pause();
        if (playing) lib.stop();
        ul.querySelectorAll("button").forEach(b => { b.disabled = true; });
        sh.say("Getting it ready…");
        wait(use, "Swapping…", () => go("swap/use", { file: w.file, link: c.link })).then(r => {
          if (!r.ok) { ul.querySelectorAll("button").forEach(b => { b.disabled = false; }); sh.say(r.message, true); return; }
          sh.close(); toast(r.message);
          lib.load(true);
          if (playing) setTimeout(() => { const s = lib.find(r.file) || lib.find(w.file); if (s) lib.replay(s); }, 2500);
        });
      });
    }
    look("");
  }

  // ---- Choosing the music video ----------------------------------------------------------
  const KINDS = { official: "Official", fan: "Fan-made", lyrics: "Lyrics", live: "Live", still: "Just a picture" };
  let videoSheet = null;
  function videos(s) {
    const sh = sheet("Music videos", s.title + (s.artist ? " by " + s.artist : ""), "wide"), mine = el("div"), bar = busyBar(), tools = el("div", "tools"), ul = el("ul", "copies vids");
    const find = el("input", "find"), tabs = el("div", "tabs vidtabs"), progress = el("div", "live prog"), words = el("b", "", "Downloading…"), meter = el("div", "meter");
    meter.appendChild(el("i")); progress.append(words, meter); progress.hidden = true;
    find.type = "search"; find.value = (s.artist ? s.artist + " " : "") + s.title; find.setAttribute("aria-label", "Search for videos");
    const again = btn("Search", () => look(find.value.trim()), { icon: "look" });
    find.addEventListener("keydown", ev => { if (ev.key === "Enter") again.click(); });
    tools.append(find, again);
    let rows = [], only = "", have = [], picked = new Set(), run = 0;
    const getB = btn("Download", () => get(false), { main: true, icon: "down" }), putB = btn("Replace the one I have", () => {
      sure("Replace the music video?", "The one you have now goes to the Recycle Bin.", "Replace").then(yes => yes && get(true));
    });
    sh.inside.append(mine, progress, tools, tabs, bar, ul);
    sh.foot(putB, getB);
    const get = replace => {
      const list = rows.filter(r => picked.has(r.link)).map(r => ({ link: r.link, kind: r.kind }));
      wait(getB, "Starting…", () => go("video/get", { file: s.file, videos: list, replace })).then(r => { sh.say(r.message, !r.ok); if (r.ok) { picked.clear(); paint(); } });
    };
    function drawMine() {
      mine.replaceChildren();
      if (!have.length) return;
      mine.appendChild(el("p", "label", "On this PC"));
      have.forEach(v => {
        const r = el("div", "mine"), text = el("div", "grow"), acts = el("div", "acts");
        text.append(el("b", "", v.kind), el("span", "grey", v.name + " · " + size(v.size)));
        if (v.playing) acts.append(el("span", "chip", "Plays with the song"), btn("Watch", () => { sh.close(); lib.watchVideo(lib.find(s.file) || s); }, { icon: "play" }));
        else acts.append(btn("Use this one", b => wait(b, "Switching…", () => go("video/use", { file: s.file, video: v.file })).then(r => { if (r.ok) { lib.load(true); fetchMine(); } else sh.say(r.message, true); })));
        const out = MD.button("btn round", "bin", "Move to the Recycle Bin", () => sure("Move this music video to the Recycle Bin?", "“" + v.name + "” goes. The song stays.", "Move").then(yes => {
          if (!yes) return;
          if (lib.now() && lib.now().video === v.file) lib.stop();
          go("video/bin", { file: s.file, video: v.file }).then(r => { if (!r.ok) sh.say(r.message, true); lib.load(true); fetchMine(); }).catch(lost);
        }));
        acts.appendChild(out); r.append(icon("film"), text, acts); mine.appendChild(r);
        MD.right(r, () => [...MD.buttonItems(r), { icon: "folder", words: "Show in folder", run: () => folder(v.file) }]);
      });
      paint();
    }
    const fetchMine = () => go("video/mine", { file: s.file }).then(r => { if (r.ok) { have = r.mine; drawMine(); } }).catch(() => {});
    function look(query) {
      const n = ++run;
      bar.hidden = false; ul.replaceChildren(); sh.say("Looking on YouTube…");
      go("video/find", { file: s.file, query }).then(r => {
        if (n !== run) return;
        bar.hidden = true;
        if (!r.ok) return sh.say(r.message, true);
        rows = r.rows; have = r.mine; sh.say(rows.length ? "" : "No videos were found. Try other words.");
        drawMine(); draw();
      }).catch(() => { bar.hidden = true; lost(); });
    }
    function draw() {
      const kinds = Object.keys(KINDS).filter(k => rows.some(r => r.kind === k));
      tabs.hidden = kinds.length < 2;
      tabs.replaceChildren(...["", ...kinds].map(k => {
        const b = el("button", "", (k ? KINDS[k] : "All") + " " + (k ? rows.filter(r => r.kind === k).length : rows.length));
        b.type = "button"; b.setAttribute("aria-pressed", only === k);
        b.addEventListener("click", () => { only = k; draw(); });
        return b;
      }));
      ul.replaceChildren(...rows.filter(r => !only || r.kind === only).map(r => {
        const li = el("li", "copy"), l = el("label", "tick"), x = el("input"), text = el("div", "grow"), chips = el("div", "chips-in"), acts = el("div", "acts");
        x.type = "checkbox"; x.checked = picked.has(r.link); x.setAttribute("aria-label", "Choose " + r.title);
        x.addEventListener("change", () => { if (x.checked) picked.add(r.link); else picked.delete(r.link); paint(); });
        l.appendChild(x);
        text.append(el("b", "", r.title), el("span", "grey", [r.by, r.views ? r.views + " views" : "", r.seconds ? clock(r.seconds) : ""].filter(Boolean).join(" · ")), chips);
        chips.appendChild(el("span", "chip" + (r.kind === "official" ? "" : " quiet"), KINDS[r.kind] || r.kind));
        const see = el("a", "btn", "Watch first"); see.href = r.link; see.target = "_blank"; see.rel = "noreferrer noopener";
        acts.appendChild(see);
        li.append(l, text, acts);
        MD.right(li, () => [{ icon: "down", words: "Download this one", run: () => { picked = new Set([r.link]); draw(); get(false); } }, ...MD.buttonItems(li), { icon: "paste", words: "Copy its link", run: () => MD.copyText(r.link) }]);
        return li;
      }));
      paint();
    }
    function paint() {
      getB.disabled = !picked.size; label(getB, picked.size > 1 ? "Download " + picked.size + " videos" : "Download", "down");
      putB.hidden = !have.length; putB.disabled = picked.size !== 1;
    }
    let toldN = null;
    videoSheet = { draw() {
      const l = MD.state() && MD.state().library, got = l && l.getting ? l.getting[s.file] : undefined;
      progress.hidden = got === undefined;
      meter.classList.toggle("unknown", !(got > .05));
      meter.firstChild.style.transform = got > .05 ? "scaleX(" + Math.min(1, got) + ")" : "";
      const n = l && l.video_told ? l.video_told.n : 0;
      if (toldN !== null && n !== toldN) { fetchMine(); if (l.video_told.file === s.file) sh.say(l.video_told.ok ? "It's here. It plays when you press Video." : l.video_told.message, !l.video_told.ok); }
      toldN = n;
    } };
    sh.onclose(() => { videoSheet = null; });
    videoSheet.draw();
    look("");
  }

  // ---- Sounds like this --------------------------------------------------------------------
  let likeSheet = null;
  function like(s) {
    go("like", { file: s.file }).then(r => {
      if (!r.ok) return toast(r.message);
      if (!r.need) {
        const sh = sheet("Sounds like “" + s.title + "”", songsWord(r.files.length - 1) + " from your library.", "wide");
        sh.inside.appendChild(songList(r.files, { name: "Like " + s.title }));
        return;
      }
      const sh = sheet("Sounds like this", "To compare songs by their sound, I listen to your library once. It takes a while and you can keep using the app.");
      const line = el("p", "grey"), meter = el("div", "meter"), b = btn("Start listening", () => go("sounds/start", {}).then(x => { if (!x.ok) sh.say(x.message, true); }).catch(lost), { main: true });
      meter.appendChild(el("i")); sh.inside.append(line, meter); sh.foot(btn("Close", sh.close), b);
      likeSheet = { draw() {
        const st = more() ? more().sound : { status: "idle" }, on = st.status === "running";
        put(line, on ? num(st.done) + " of " + num(st.total) + " songs" : st.status === "done" ? "Done. Choose “Sounds like this” again." : num(r.done) + " of " + num(r.total) + " songs listened to so far.");
        meter.hidden = !on; meter.firstChild.style.transform = "scaleX(" + (st.total ? st.done / st.total : 0) + ")";
        b.disabled = on; put(b, on ? "Listening…" : "Start listening");
      } };
      sh.onclose(() => { likeSheet = null; }); likeSheet.draw();
    }).catch(lost);
  }

  // ==== How closely the words keep up with the singing ===================================
  // insync.js has the presets. You choose one under the words in the big player, or in Settings.
  const sync = MD.insync;
  /** The presets to choose from: names in a row, or cards that show what each one does. */
  function presets(cards) {
    const box = el("div", cards ? "sync-cards" : "sync-picks");
    box.setAttribute("role", "radiogroup"); box.setAttribute("aria-label", "How the words keep up with the song");
    const all = sync.PRESETS.map(p => {
      const b = el("button", cards ? "sync-card" : "sync-pick"); b.type = "button"; b.setAttribute("role", "radio");
      if (cards) {
        const show = el("span", "sync-show show-" + p.id); show.setAttribute("aria-hidden", "true");
        ["Sing", "it", "with", "me"].forEach((w, k) => { const i = el("i", "", w); i.style.setProperty("--k", k); show.append(i, " "); });
        b.append(show, el("b", "", p.name), el("span", "grey", p.about));
      } else b.textContent = p.name;
      b.addEventListener("click", () => sync.set(p.id));
      box.appendChild(b);
      return b;
    });
    box.addEventListener("keydown", ev => {
      const by = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[ev.key], i = all.indexOf(document.activeElement);
      if (!by || i < 0) return;
      ev.preventDefault(); ev.stopPropagation();
      const to = all[(i + by + all.length) % all.length]; to.focus(); to.click();
    });
    const draw = () => sync.PRESETS.forEach((p, i) => { const on = p === sync.preset(); all[i].setAttribute("aria-checked", on); all[i].tabIndex = on ? 0 : -1; });
    document.addEventListener("md-sync", draw); draw();
    return box;
  }
  // ==== What plays when the app opens (launch.js) =============================================
  /** Sixteen of your covers in one picture: the window program shows them while the app itself is still starting. */
  async function launchCovers() {
    const seen = new Set(), all = lib.songs().filter(s => s.flags & 1 && s.album && !seen.has(s.album) && seen.add(s.album));
    if (all.length < 4) return "";
    for (let i = all.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [all[i], all[j]] = [all[j], all[i]]; }
    const c = el("canvas"), g = c.getContext("2d"), S = 256, got = []; c.width = c.height = S * 4;
    for (let i = 0; i < all.length && i < 40 && got.length < 16; i++) {
      const img = new Image(); img.src = "/api/song/art?t=" + encodeURIComponent(MD.ART) + "&file=" + encodeURIComponent(all[i].file);
      try { await img.decode(); if (img.naturalWidth) got.push(img); } catch (e) { /* that one has none after all */ }
    }
    if (got.length < 4) return "";
    for (let i = 0; i < 16; i++) { const p = got[i % got.length], k = Math.min(p.naturalWidth, p.naturalHeight); g.drawImage(p, (p.naturalWidth - k) / 2, (p.naturalHeight - k) / 2, k, k, i % 4 * S, (i >> 2) * S, S, S); }
    return c.toDataURL("image/jpeg", .82);
  }
  let coversNow = null;
  const freshCovers = () => coversNow = coversNow || launchCovers().then(url => { if (url) { MD.keep("launch-covers", Date.now()); go("launch/covers", { jpg: url.split(",")[1] }); } return url; }).catch(() => "");
  if (!window.ON_PHONE) setTimeout(() => {             // other ones every week, when the app has nothing else to do
    if (["covers", "surprise"].includes(options().launch) && Date.now() - MD.kept("launch-covers", 0) > 6048e5 && lib.songs().length) freshCovers();
  }, 45000);
  /** The animations to choose from: cards that show each one, small. One drawing board makes all of the pictures. */
  function launches() {
    const L = window.Launch, box = el("div", "sync-cards launch-cards"), all = [], calm = matchMedia("(prefers-reduced-motion: reduce)");
    box.setAttribute("role", "radiogroup"); box.setAttribute("aria-label", "What plays when the app opens");
    if (!L) return box;
    let board = null, frame = 0, t0 = 0, turn = 0, shown = false, art = MD.kept("launch-covers", 0) ? "launch_covers.jpg?t=" + encodeURIComponent(MD.ART) : "";
    const mine = () => freshCovers().then(url => { if (url && url !== art) { art = url; if (board) { board.done(); board = null; } t0 = 0; } });
    const watch = async id => { if (id === "covers" || id === "surprise") await mine(); const p = L.play({ style: L.choose(id), art, open: true }); p.finish(); };
    L.STYLES.forEach(s => {
      const wrap = el("div", "launch-card"), b = el("button", "sync-card"), pic = el("canvas"); b.type = "button"; b.setAttribute("role", "radio"); pic.width = 320; pic.height = 180; pic.setAttribute("aria-hidden", "true");
      b.append(pic, el("b", "", s.name), el("span", "grey", s.about)); wrap.append(b);
      b.addEventListener("click", () => { if (options().launch !== s.id) choose({ changes: { launch: s.id } }); if (s.id === "covers" || s.id === "surprise") mine(); });
      if (s.id !== "off") { const see = el("button", "launch-see"); see.type = "button"; see.title = "Watch " + s.name; see.setAttribute("aria-label", "Watch " + s.name); see.append(icon("play")); see.addEventListener("click", () => watch(s.id)); wrap.append(see); }
      box.append(wrap); all.push({ id: s.id, b, g: pic.getContext("2d"), drawn: false });
    });
    box.addEventListener("keydown", ev => {
      const by = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[ev.key], i = all.findIndex(x => x.b === document.activeElement);
      if (!by || i < 0) return;
      ev.preventDefault(); ev.stopPropagation();
      const to = all[(i + by + all.length) % all.length].b; to.focus(); to.click();
    });
    const words = (g, text) => { g.fillStyle = "#0a0a0c"; g.fillRect(0, 0, 320, 180); g.fillStyle = "#77757f"; g.font = "600 17px " + getComputedStyle(body).fontFamily; g.textAlign = "center"; g.fillText(text, 160, 96); };
    const logo = new Image(); logo.src = "icon.svg"; logo.onload = () => { all.forEach(x => { x.drawn = false; }); wake(); };
    const one = (x, t) => {
      if (x.id === "off") { if (!x.drawn) words(x.g, "No animation"); x.drawn = true; return; }
      if (x.id === "simple" || !board) { x.g.fillStyle = "#060607"; x.g.fillRect(0, 0, 320, 180); x.g.globalAlpha = x.id === "simple" && !calm.matches ? Math.min(1, Math.max(.25, Math.sin(t * .9) + .75)) : 1; if (logo.naturalWidth) x.g.drawImage(logo, 110, 40, 100, 100); x.g.globalAlpha = 1; return; }
      const s = x.id === "surprise" ? L.DEEP[Math.floor(t / 2.2) % L.DEEP.length] : x.id, own = x.id === "surprise" ? 2.4 + t % 2.2 : calm.matches ? 3 : 2.4 + t;
      board.draw(s, own, 1, 0); x.g.drawImage(board.canvas, 0, 0, 320, 180);
    };
    const draw = now => {
      frame = 0;
      if (!shown || document.hidden || !box.isConnected) return;
      if (!t0) { t0 = now; const c = el("canvas"); c.width = 320; c.height = 180; try { board = L.painter(c, art); } catch (e) { board = null; } }
      const t = (now - t0) / 1000, first = all.some(x => !x.drawn);
      try { (first ? all : [0, 1, 2].map(k => all[(turn + k) % all.length])).forEach(x => { one(x, t); x.drawn = true; }); } catch (e) { board = null; }       // three at a time is enough, and easy on the PC
      turn += 3;
      if (!calm.matches) frame = requestAnimationFrame(draw);
    };
    function wake() { if (!frame && shown) frame = requestAnimationFrame(draw); }
    new IntersectionObserver(([e]) => { shown = e.isIntersecting; if (shown) wake(); else if (board && !box.offsetWidth) { board.done(); board = null; t0 = 0; } }).observe(box);
    document.addEventListener("visibilitychange", wake);
    MD.choiceDraws.push(o => all.forEach(x => { const on = o.launch === x.id; x.b.setAttribute("aria-checked", on); x.b.tabIndex = on ? 0 : -1; }));
    return box;
  }
  /** A time with a button on each side of it. step(-1 or 1) changes it. */
  function stepper(less, more_, step) {
    const box = el("div", "sync-step"), val = el("output", "", ""), a = btn(less, () => step(-1)), b = btn(more_, () => step(1));
    box.append(a, val, b);
    return { box, less: a, more: b, put: t => put(val, t) };
  }
  /** What opens under the words: the presets, how exactly this song is timed, and moving its words. */
  function syncBox() {
    const box = el("div", "sync-box"), say = el("p", "grey"), row = el("div", "sync-row"), how = el("span", "grey grow"), hear = btn("Time every word", () => timeWords());
    const at = stepper("Earlier", "Later", by => lib.setShift(Math.round((lib.sync().by + by * .1) * 10) / 10));
    row.append(how, hear, at.box);
    box.append(presets(), say, row);
    box.hidden = true;
    const draw = () => {
      if (box.hidden || !lib.now()) return;
      const p = sync.preset(), w = lib.sync(), x = more().exact, on = x.busy === lib.now().file;
      put(say, p.about + "." + (p.bounce && w.rhythm && !w.rhythm.beats.length ? " This song has no steady beat, so they only light up as they're sung." : ""));
      put(how, w.how === "own" || w.how === "yes" ? "Every word of this song is timed." : on ? "Listening to every word… " + Math.round((x.p || 0) * 100) + "%" : w.how === "no" ? "Timed by the line: the singing doesn't fit these words, or is too unclear." : "Timed by the line. The words in between are a good guess.");
      hear.hidden = w.how === "own" || w.how === "yes" || w.how === "no" || on;
      at.put(Math.abs(w.by) < .05 ? "0 s" : (w.by > 0 ? "+" : "\u2212") + Math.abs(w.by).toFixed(1) + " s");
    };
    document.addEventListener("md-sync", draw);
    return { box, draw };
  }
  /** You asked for it: the voice is taken out of the music first, and that takes a few minutes. */
  function timeWords() {
    lib.listen().then(r => {
      if (!r.need) { toast(r.ok === false ? r.message : "It listens to the song now. That takes a few minutes, and you can go on."); return; }
      setUpSync("It works out when each word is sung.");
    });
  }

  // ==== The words of a song =============================================================
  let wordRow = null;
  /** The buttons under the words in the big player. library.js calls this each time it draws. */
  function wordTools(node) {
    const s = lib.now();
    if (!s || !more()) return;
    if (!wordRow) {
      // only what helps you read along: how they look is in Settings, and changing them is under Edit
      const open = on => { wordRow.sync.box.hidden = !on; wordRow.how.setAttribute("aria-expanded", on); wordRow.sync.draw(); dispatchEvent(new Event("resize")); };      // the words above get less room, or more
      wordRow = { sync: syncBox(), how: btn("", () => open(wordRow.sync.box.hidden)), now: btn("Sync to the singing", () => syncNow(lib.now())), other: btn("Translate", () => translate(lib.now())), about: btn("What's it about?", () => about(lib.now())), prog: el("div", "sync-now"), step: el("span", "grey"), meter: el("div", "meter"), stop: btn("Stop", () => go("sync/stop", {}).catch(lost)) };
      wordRow.meter.appendChild(el("i")); wordRow.prog.append(wordRow.step, wordRow.meter, wordRow.stop);
      wordRow.how.title = "How the words keep up with the song"; wordRow.how.setAttribute("aria-expanded", "false");
      wordRow.sync.box.addEventListener("keydown", ev => { if (ev.key === "Escape") { ev.stopPropagation(); open(false); wordRow.how.focus(); } });
      const name = () => put(wordRow.how, "Sync: " + sync.preset().name);
      document.addEventListener("md-sync", name); name();
      node.replaceChildren(wordRow.sync.box, wordRow.how, wordRow.now, wordRow.other, wordRow.about, wordRow.prog);
      MD.right(node, () => wordItems(lib.now()));
    }
    const w = lib.words(), sy = more().sync, mine = sy.status === "running" && sy.file === s.file, setting = sy.status === "setup", some = w.lines.length || w.plain.trim();
    wordRow.other.hidden = wordRow.about.hidden = !some;
    wordRow.how.hidden = !w.lines.length; wordRow.now.hidden = !!w.lines.length || !some || mine || setting;       // words without times can get them
    wordRow.sync.box.classList.toggle("none", !w.lines.length); wordRow.sync.draw();
    wordRow.prog.hidden = !(mine || setting);
    put(wordRow.step, setting ? "Setting up: " + sy.step : sy.step || "Starting…");
    wordRow.meter.firstChild.style.transform = "scaleX(" + (sy.p || 0) + ")";
  }
  const wordItems = s => s ? [
    { icon: "spark", words: "Translate…", run: () => translate(s) },
    { icon: "spark", words: "What's it about?", run: () => about(s) },
    "-",
    { icon: "pen", words: "Edit…", run: () => edit(s) }] : [];
  const lookAgain = s => post("/api/song/words", { file: s.file, find: true, auto: true }).then(r => { const n = lib.now(); if (n && n.file === s.file) lib.showWords(r); if (r.message) toast(r.message); }).catch(lost);
  const SYNC_AT_PC = "Lyric sync isn't set up yet. That's done on the PC: Settings, Playback & lyrics, Set up.";
  function syncNow(s) {
    go("sync/start", { file: s.file }).then(r => {
      if (!r.need) { if (!r.ok) toast(r.message); return; }
      setUpSync("It listens to the singing and works out when each line and each word is sung.");
    }).catch(lost);
  }
  function setUpSync(what) {
    if (PHONE) return toast(SYNC_AT_PC);
    sure("Set up lyric sync?", "It's a one-time download of about 840 MB, kept on this PC. " + what + " Your music never leaves this PC.", "Download").then(yes => yes && ask("/api/more/sync/setup", {}));
  }
  function wordsSheet(s) {
    const sh = sheet("Words", s.title, "wide"), [l, box] = field("", "", { area: true, hint: "Type or paste the words, one line at a time." });
    box.classList.add("tall"); box.setAttribute("aria-label", "Words");
    sh.inside.appendChild(l);
    post("/api/song/words", { file: s.file }).then(r => { if (!box.value) box.value = r.plain || (r.synced || "").replace(/^(\[[^\]]*\])+ ?/gm, ""); }).catch(() => {});
    const save = btn("Save", () => wait(save, "Saving…", () => go("words/save", { file: s.file, text: box.value })).then(r => { if (r.ok) { sh.close(); toast(r.message); lib.again(); } else sh.say(r.message, true); }), { main: true });
    sh.foot(btn("Sync to the singing", () => { sh.close(); syncNow(s); }, { icon: "mic" }), btn("Sync by hand", () => { sh.close(); lib.start([s], 0); setTimeout(() => handSync(s), 700); }), save);
    box.focus();
  }
  function handSync(s) {
    const w = lib.words(), had = w.lines.length ? w.lines.map(x => x.text) : w.plain.split(/\r?\n/).map(x => x.trim());
    const texts = had.filter(Boolean), times = new Array(texts.length).fill(null), media = lib.media;
    if (!texts.length) return wordsSheet(s);
    const sh = sheet("Sync by hand", "Press Start, then " + (PHONE ? "tap the big button" : "press Space (or the big button)") + " the moment each line begins.", "wide"), ul = el("ul", "taps"), b = el("button", "btn main big tap", "Start");
    let at = 0, going = false;
    b.type = "button";
    const rows = texts.map((t, i) => {
      const li = el("li"), when = el("span", "grey", "–");
      li.append(when, el("span", "", t)); li.title = "Start again from this line";
      li.addEventListener("click", () => { at = i; for (let k = i; k < times.length; k++) times[k] = null; const back = i ? times[i - 1] : 0; if (media.duration) media.currentTime = Math.max(0, (back || 0) - 2); if (going) media.play(); paint(); });
      ul.appendChild(li);
      return [li, when];
    });
    function paint() {
      rows.forEach(([li, when], i) => { li.className = i === at ? "now" : i < at ? "done" : ""; put(when, times[i] == null ? "–" : clock(times[i]) + "." + Math.floor(times[i] * 10 % 10)); });
      put(b, !going ? "Start" : at < texts.length ? "Now: " + texts[at] : "All done. Press Save.");
      b.disabled = going && at >= texts.length;
      save.disabled = times.some(t => t == null);
      const li = rows[Math.min(at, rows.length - 1)][0];
      ul.scrollTo({ top: li.offsetTop - ul.clientHeight / 2, behavior: "smooth" });
    }
    function tap() {
      if (!going) { going = true; media.currentTime = 0; media.play().catch(() => {}); return paint(); }
      if (at < texts.length) { times[at] = Math.max(0, media.currentTime - .12); at++; paint(); }
    }
    const nudge = by => { times.forEach((t, i) => { if (t != null) times[i] = Math.max(0, t + by); }); paint(); };
    const save = btn("Save", () => wait(save, "Saving…", () => go("sync/save", { file: s.file, lines: texts.map((t, i) => [times[i], t]).filter(x => x[0] != null) }))
      .then(r => { if (r.ok) { sh.close(); toast(r.message); lib.again(); } else sh.say(r.message, true); }), { main: true });
    b.addEventListener("click", tap);
    sh.d.addEventListener("keydown", ev => { if (ev.key === " ") { ev.preventDefault(); ev.stopPropagation(); if (!ev.repeat) tap(); } if (ev.key === "Backspace" && at > 0) { at--; times[at] = null; paint(); } });
    sh.d.addEventListener("keyup", ev => { if (ev.key === " ") ev.preventDefault(); });
    sh.inside.append(ul, b);
    sh.foot(btn("All a bit earlier", () => nudge(-.2)), btn("All a bit later", () => nudge(.2)), save);
    paint(); b.focus();
  }
  function translate(s) {
    const sh = sheet("Translate the words", s.title, "wide"), tools = el("div", "tools"), out = el("div", "twolang"), [l, lang] = field("", MD.kept("language", "English"), { hint: "Language" });
    lang.setAttribute("aria-label", "Language");
    const b = btn("Translate", () => { MD.keep("language", lang.value); wait(b, "Translating…", () => go("words/help", { file: s.file, how: "translate", language: lang.value })).then(r => {
      if (!r.ok) return sh.say(r.message, true);
      out.replaceChildren(...r.of.flatMap((line, i) => [el("p", "grey", line), el("p", "", r.lines[i] || "")]));
    }); }, { main: true, icon: "spark" });
    tools.append(l, b); sh.inside.append(tools, out);
  }
  function about(s) {
    const sh = sheet("What's it about?", s.title + (s.artist ? " by " + s.artist : "")), bar = busyBar();
    sh.inside.appendChild(bar);
    go("words/help", { file: s.file, how: "explain" }).then(r => { bar.remove(); if (r.ok) sh.inside.appendChild(el("p", "", r.about)); else sh.say(r.message, true); }).catch(lost);
  }

  // ==== Pages and parts =================================================================
  function section(cls, title, where, before) {
    const s = el("section", "queue panel " + cls), head = el("div", "head"), words = el("div", "grow"), line = el("p", "grey");
    words.append(el("h2", "", title), line); head.appendChild(words); s.appendChild(head);
    line.setAttribute("role", "status");
    if (before) where.insertBefore(s, before); else where.appendChild(s);
    return { s, head, line, title: words.firstChild };
  }

  // ---- Health ------------------------------------------------------------------------------
  const H = section("for-health wide-page", "Health", main);
  put(H.line, "What is complete in your library, and what is missing");
  const healthBox = el("div"); H.s.appendChild(healthBox);
  const healthAgain = btn("Check again", () => health(true), { icon: "again" }); H.head.appendChild(healthAgain);
  const dl = el("div", "live dlbox"); dl.hidden = true;
  let healthSign = "", healthBusy = false, healthDrawn = false;
  const FIXES = { blank: ["Fix these", () => { goTo("organize", "clean"); scanIf(); }], scan: ["Check now", () => { goTo("organize", "clean"); $("scanBtn").click(); }], clean: ["Tidy up", () => goTo("organize", "clean")],
    twins: ["See them", () => goTo("organize", "twins")], match: ["See what's missing", () => goTo("organize", "match")], art: ["Find covers", () => runTool("art")],
    genres: ["Find genres", () => runTool("genres")], words: ["Find the words", () => runTool("words")], moods: ["Add them", () => runTool("moods")] };
  function scanIf() { const c = MD.state() && MD.state().cleanup; if (c && !c.counts) $("scanBtn").click(); }
  function ring(percent) {
    const ns = "http://www.w3.org/2000/svg", s = document.createElementNS(ns, "svg"), long = 2 * Math.PI * 52;
    s.setAttribute("viewBox", "0 0 120 120"); s.setAttribute("class", "ring"); s.setAttribute("aria-hidden", "true");
    ["back", "fill"].forEach(c => { const o = document.createElementNS(ns, "circle"); o.setAttribute("cx", 60); o.setAttribute("cy", 60); o.setAttribute("r", 52); o.setAttribute("class", c); s.appendChild(o); });
    s.lastChild.style.strokeDasharray = long; s.lastChild.style.strokeDashoffset = long;
    requestAnimationFrame(() => requestAnimationFrame(() => { s.lastChild.style.strokeDashoffset = long * (1 - (percent || 0) / 100); }));
    return s;
  }
  function health(force) {
    if (!served || healthBusy) return;
    const st = MD.state(), sign = st ? [st.library && st.library.run, st.cleanup && st.cleanup.run, st.match && st.match.run].join() : "";
    if (!force && sign === healthSign) return;
    healthSign = sign; healthBusy = true; healthAgain.disabled = true;
    if (!healthDrawn) healthBox.replaceChildren(busyBar());
    go("health", {}).then(r => { healthDrawn = true; showHealth(r); }).catch(() => { healthSign = ""; }).then(() => { healthBusy = false; healthAgain.disabled = false; });
  }
  function showHealth(r) {
    const o = r.overall, top = el("div", "hp-top"), dial = el("div", "dial"), big = el("div", "big"), words = el("div", "grow");
    big.append(el("b", "", o == null ? "–" : o + "%")); dial.append(ring(o), big);
    const bad = r.rows.filter(x => x.percent != null && x.weight && x.percent < 98).sort((a, b) => a.percent - b.percent);
    words.append(el("h3", "", o == null ? "Nothing to check yet" : o >= 100 ? "Everything is complete" : o >= 95 ? "Almost everything is complete" : o >= 80 ? "Mostly complete" : o >= 60 ? "Some things are missing" : "A lot is missing"),
      el("p", "grey", (r.songs ? num(r.songs) + " songs by " + num(r.artists) + " artists, " + span(r.seconds) + " of music." : "There are no songs in your music folder yet.") + (bad.length ? " Lowest: “" + bad[0].name + "”." : "")));
    const f = el("dl", "facts");
    [["Songs", num(r.songs)], ["Artists", num(r.artists)], ["Failed downloads", num(r.failed)], ["Waiting for your OK", num(r.held)]].forEach(([k, v]) => { const d = el("div"); d.append(el("dt", "", k), el("dd", "", v)); f.appendChild(d); });
    words.appendChild(f); top.append(dial, words);
    const list = el("ul", "hp");
    r.rows.forEach(x => {
      const li = el("li"), text = el("div", "grow"), m = el("div", "meter"), known = x.percent != null;
      text.append(el("b", "", x.name), el("span", "grey", x.said)); m.appendChild(el("i"));
      m.firstChild.style.transform = "scaleX(" + (known ? x.percent / 100 : 0) + ")";
      li.className = !known ? "unknown" : x.percent < 60 ? "poor" : x.percent < 98 ? "fair" : "";
      const p = el("span", "pc", known ? (x.percent < 100 ? Math.min(99, Math.floor(x.percent)) : 100) + "%" : "–"), fix = FIXES[x.fix];
      li.append(p, text, m);
      const act = el("span", "fixit");
      if (fix && (!known || x.percent < 100)) act.appendChild(btn(fix[0], fix[1]));
      li.appendChild(act); list.appendChild(li);
      MD.right(li, () => [...MD.buttonItems(li), { icon: "again", words: "Check again", run: () => health(true) }]);
    });
    if (r.then && r.then.rows) [...list.children].forEach((li, i) => {           // how each has moved
      const x = r.rows[i], was = r.then.rows[x.id], by = x.percent == null || was == null ? 0 : Math.round(x.percent) - Math.round(was);
      if (by) li.querySelector(".pc").appendChild(el("small", by > 0 ? "up" : "down", (by > 0 ? "+" : "−") + Math.abs(by)));
    });
    healthBox.replaceChildren(top, dl, ...(MD.newer ? MD.newer.health(r) : []), list);
  }
  function drawDownloads() {
    const st = MD.state(), busy = st.queue.filter(i => i.status === "downloading" || i.status === "waiting");
    dl.hidden = !busy.length;
    if (!busy.length) return;
    const done = busy.reduce((n, i) => n + (i.progress || 0), 0) / busy.length;
    const now = busy.find(i => i.status === "downloading") || busy[0];
    if (!dl.children.length) { const t = el("div", "pace-top"), g = el("div", "grow"), m = el("div", "meter"); m.appendChild(el("i")); g.append(el("strong", "", ""), el("span", "grey", "")); t.append(el("b", "", ""), g, btn("Watch", () => goTo("download"))); dl.append(t, m); }
    put(dl.querySelector("b"), Math.floor(done * 100) + "%");
    put(dl.querySelector("strong"), "Downloading " + plural(busy.length, "link"));
    put(dl.querySelector(".grow .grey"), (now.name || now.kind_word || "") + (now.total ? ", " + (now.done || 0) + " of " + now.total : ""));
    dl.querySelector("i").style.transform = "scaleX(" + done + ")";
  }

  // ---- Duplicates ----------------------------------------------------------------------------
  const T = section("for-organize part-twins", "Duplicates", right);
  const twTools = el("div", "tools"), twFind = el("input", "find"), twBox = el("div", "twins"), twNone = el("p", "empty grey", "Looking for songs you have more than once…");
  twFind.type = "search"; twFind.placeholder = "Search"; twFind.setAttribute("aria-label", "Search duplicates");
  let twTimer = 0, twins = [], twSign = "", twShown = 40, twSays = {}, twCounts = null, twApart = 0;
  const twTicked = new Set();
  twFind.addEventListener("input", () => { clearTimeout(twTimer); twTimer = setTimeout(() => twLoad(true), 250); });
  // which to show, in what order, and which copy stays
  let twShow = "all", twLoose = false, twDoubt = false;
  const twKeep = pick([["best", "Keep the best quality"], ["mp3", "Keep the MP3"], ["newest", "Keep the newest"], ["oldest", "Keep the oldest"], ["album", "Keep the one on an album"], ["big", "Keep the biggest file"], ["small", "Keep the smallest file"]], MD.kept("twKeep", "best"), "Which copy stays");
  const twSort = pick([["size", "Most space first"], ["copies", "Most copies first"], ["new", "Newest first"], ["name", "By name"]], MD.kept("twSort", "size"), "Order");
  twKeep.addEventListener("change", () => { MD.keep("twKeep", twKeep.value); twins.forEach(g => { g.pick = ""; }); twLoad(true); });
  twSort.addEventListener("change", () => { MD.keep("twSort", twSort.value); twLoad(true); });
  const twTabs = el("div", "tabs vidtabs"), twClose = el("label", "tick"), twCloseBox = el("input"), twActs = el("div", "tools twinacts");
  twTabs.setAttribute("role", "group"); twTabs.setAttribute("aria-label", "Show");
  [["all", "All"], ["sure", "Sure"], ["doubt", "Doubtful"], ["exact", "Exact copies"]].forEach(([k, words]) => { const b = el("button", "", words); b.type = "button"; b.dataset.show = k; b.addEventListener("click", () => { twShow = k; twShown = 40; twLoad(true); }); twTabs.appendChild(b); });
  twCloseBox.type = "checkbox"; twClose.append(twCloseBox, el("span", "", "Look closer"));
  twClose.title = "Also finds copies whose names or lengths aren't quite the same. Check these by ear.";
  twCloseBox.addEventListener("change", () => { twLoose = twCloseBox.checked; twLoad(true); });
  const how = o => Object.assign({ find: twFind.value }, newer() ? { keep: twKeep.value, loose: twLoose, sort: twSort.value, show: twShow } : {}, o);
  const goes = g => g.songs.filter(s => s.file !== (g.pick || g.keep));
  const twAll = btn("", () => {
    const some = twins.filter(g => twTicked.has(g.id));
    if (some.length) return twPreview(some);
    if (!newer()) return twPreview(twins.filter(g => twDoubt || !g.why));
    wait(twAll, "Counting…", () => go("twins", how({ every: true, show: twShow === "exact" ? "exact" : twDoubt ? "all" : "sure" }))).then(r => {
      if (!r.ok) return toast(r.message);
      const mine = new Map(twins.map(g => [g.id, g.pick]));
      twPreview(r.groups.filter(g => twDoubt || !g.why).map(g => Object.assign(g, { pick: g.songs.some(s => s.file === mine.get(g.id)) ? mine.get(g.id) : "" })));
    });
  }, { main: true, icon: "bin" });
  const twDoubtRow = el("label", "tick"), twDoubtBox = el("input");
  twDoubtBox.type = "checkbox"; twDoubtRow.append(twDoubtBox, el("span", "", "Doubtful ones too"));
  twDoubtRow.title = "Also recycle the extra copies of songs that may not be the same. Check those by ear first.";
  twDoubtBox.addEventListener("change", () => { twDoubt = twDoubtBox.checked; twDraw(); });
  const twScan = btn("Scan for duplicates", () => { twScanning = true; lib.load(true); twLoad(true); drawScan(); }, { main: true, icon: "look" });
  let twScanning = false;
  function drawScan() {
    const l = MD.state() && MD.state().library, busy = !!l && l.status === "running";
    if (!busy && twScanning && l) twScanning = l.status === "running";
    twScan.disabled = busy || !served;
    label(twScan, busy ? "Scanning…" : "Scan for duplicates", busy ? "spin" : "look");
    const sp = twScan.querySelector("svg"); if (sp) sp.classList.toggle("spin", busy);
  }
  T.head.appendChild(twScan);
  MD.draws.push(drawScan);
  const twTick = btn("Tick all shown", () => { const list = twins.slice(0, twShown), on = list.some(g => !twTicked.has(g.id)); list.forEach(g => on ? twTicked.add(g.id) : twTicked.delete(g.id)); twDraw(); });
  const twAI = btn("Ask AI about the doubtful ones", () => wait(twAI, "Thinking…", () => go("twins/judge", newer() ? { loose: twLoose } : {})).then(r => { if (!r.ok) return toast(r.message); Object.assign(twSays, r.says); twDraw(); }), { icon: "spark" });
  const twKept = btn("", () => wait(twKept, "One moment…", () => go("twins/apart", {})).then(r => review("Kept apart", "You said these aren't the same. Tick any to count as duplicates again.",
    r.rows.map(x => ({ id: x.id, file: x.a, title: x.title, under: x.artist, third: leaf(x.a) + " and " + leaf(x.b) })), n => "Put back " + num(n), some => go("twins/together", { ids: some.map(x => x.id) }).then(() => { twLoad(true); }))));
  twTools.append(twFind, twKeep, twSort, twClose);
  twActs.append(twAll, twDoubtRow, twTick, twAI, twKept);
  T.s.append(twTools, twTabs, twActs, twNone, twBox);
  const twBin = (files, o) => go("twins/bin", Object.assign({ files }, newer() ? { keep: twKeep.value, loose: twLoose } : {}, o)).then(r => { if (r.message) toast(r.message); twSign = ""; twLoad(true); return r; });
  function twLoad(force) {
    const l = MD.state() && MD.state().library;
    if (!served || !l) return;
    const sign = l.run + "|" + JSON.stringify(how());
    if (!force && sign === twSign) return;
    twSign = sign;
    go("twins", how()).then(r => {
      if (twSign !== sign) return;
      if (!r.ok) return put(twNone, r.message);
      const picks = new Map(twins.map(g => [g.id, g.pick]));
      twins = r.groups; twins.forEach(g => { const p = picks.get(g.id); if (p && g.songs.some(s => s.file === p)) g.pick = p; });
      const here = new Set(twins.map(g => g.id)); twTicked.forEach(id => { if (!here.has(id)) twTicked.delete(id); });
      twCounts = r.counts || null; twApart = r.apart || 0;
      put(T.line, r.total ? plural(r.total, "song") + " more than once. The extra copies take up " + size(r.size) + "." : "");
      twDraw();
    }).catch(() => { twSign = ""; });
  }
  function twDraw() {
    const n = newer(), safe = twCounts ? twShow === "exact" ? twCounts.exact : twDoubt ? twCounts.all : twCounts.sure : twins.filter(g => twDoubt || !g.why).length, some = twTicked.size;
    [twKeep, twSort, twClose].forEach(x => { x.hidden = !n; });
    twTabs.hidden = !n || !twCounts;
    twTabs.querySelectorAll("button").forEach(b => { const k = b.dataset.show; b.setAttribute("aria-pressed", k === twShow); if (twCounts) put(b, { all: "All", sure: "Sure", doubt: "Doubtful", exact: "Exact copies" }[k] + " " + num(twCounts[k])); });
    twNone.hidden = twins.length > 0;
    put(twNone, twFind.value ? "Nothing matches that search." : twCounts && twCounts.all ? "None of that kind." : "No duplicates. Every song is here only once.");
    label(twAll, some ? "Recycle extra copies of the " + num(some) + " ticked" : "Recycle all extra copies (" + num(safe) + (safe === 1 ? " song" : " songs") + ")", "bin");
    twAll.title = "Shows you what goes before anything moves. One copy of each song stays.";
    twAll.hidden = !some && !safe; twTick.hidden = !twins.length;
    twDoubtRow.hidden = !twCounts || !twCounts.doubt || twShow === "exact";
    twAI.hidden = !twins.some(g => g.why) || !(more() && more().ai.on);
    twKept.hidden = !n || !twApart; label(twKept, "Kept apart (" + num(twApart) + ")", "back");
    twBox.replaceChildren(...twins.slice(0, twShown).map(twin));
    if (twins.length > twShown) twBox.appendChild(btn("Show more", () => { twShown += 60; twDraw(); }));
  }
  /** What would happen, before anything does. */
  function twPreview(groups) {
    if (!groups.length) return toast("There are no sure duplicates left. Look at the others one by one.");
    let left = groups.slice();
    const sh = sheet("Nothing has changed yet", "", "wide"), sums = el("div", "sums"), list = el("ul", "songs big"), opts = el("div", "opts-in");
    const tick = (words, help, on) => { const l = el("label", "tick"), x = el("input"), t = el("span"); x.type = "checkbox"; x.checked = on; t.append(el("b", "", words), el("span", "grey", help)); l.append(x, t); opts.appendChild(l); return x; };
    const merge = newer() && tick("Hand over the details first", "The copy that stays gets any cover, year or genre only the others have.", true);
    const aside = newer() && tick("Set the extras aside instead", "They go in a “_Duplicates” folder in your library, and Clean up can undo it.", false);
    const doing = () => ({ merge: !!(merge && merge.checked), aside: !!(aside && aside.checked) });
    const one = btn("Try it on one song", () => run([left[0]], one)), all = btn("", () => run(left, all), { main: true });
    function run(some, b) {
      const files = some.flatMap(g => goes(g).map(s => s.file));
      wait(b, "One moment…", () => twBin(files, doing())).then(r => {
        if (!r.ok) return sh.say(r.message, true);
        some.forEach(g => twTicked.delete(g.id));
        left = left.filter(g => !some.includes(g));
        if (!left.length) return sh.close();
        sh.say("Done with “" + some[0].title + "”. Have a look at it, then do the rest.");
        paint();
      });
    }
    function paint() {
      const extra = left.flatMap(goes), where = doing().aside ? "Set aside" : "Recycle Bin";
      sums.replaceChildren(...[["Songs", num(left.length)], ["Copies that go", num(extra.length)], ["Space", size(extra.reduce((n, s) => n + s.size, 0))], ["Copies that stay", num(left.length)]].map(([k, v]) => { const d = el("div"); d.append(el("b", "", v), el("span", "grey", k)); return d; }));
      list.replaceChildren(...left.slice(0, 150).map(g => {
        const li = el("li"), t = el("div"), kept = g.pick || g.keep;
        t.append(el("b", "", g.title + (g.artist ? " by " + g.artist : "")));
        const line = (cls, words, s) => { const d = el("div", "stays"); d.append(el("span", "chip " + cls, words), el("span", "grey", s.file.split("/").join(" › "))); t.appendChild(d); };
        g.songs.forEach(s => s.file === kept ? line("", "Stays", s) : line("quiet", where, s));
        li.append(t, listen(hearFile(kept)));
        MD.right(li, () => MD.fileItems(kept));
        return li;
      }));
      if (left.length > 150) list.appendChild(el("li", "grey", "And " + num(left.length - 150) + " more songs."));
      label(all, (doing().aside ? "Set aside " : "Recycle ") + (extra.length === 1 ? "1 extra copy" : num(extra.length) + " extra copies"), doing().aside ? "folder" : "bin"); one.hidden = left.length < 2;
    }
    if (aside) aside.addEventListener("change", paint);
    sh.inside.append(sums, opts, list); sh.foot(btn("Cancel", sh.close), one, all);
    put(sh.under, "One copy of each song stays. This is what would go.");
    paint();
  }
  /** The copies next to each other. */
  function twCompare(g) {
    const sh = sheet(g.title, g.artist, "wide"), grid = el("div", "sides");
    const facts = [["Folder", s => path(s.file)], ["Length", s => s.seconds ? clock(s.seconds) : ""], ["Quality", s => [s.type, s.kbps ? s.kbps + " kbps" : ""].filter(Boolean).join(", ")], ["Size", s => size(s.size)], ["Title", s => s.title], ["Album", s => s.album], ["Year", s => s.year],
      ["Genre", s => s.genre], ["Cover", s => s.art ? "Yes" : "None"], ["Words", s => s.words ? "Saved" : "None"], ["Added", s => s.when ? new Date(s.when * 1000).toLocaleDateString(undefined, { dateStyle: "medium" }) : ""]];
    g.songs.forEach(s => {
      const c = el("div", "side-card"), d = el("dl"), keepB = btn("Keep this one", () => { g.pick = s.file; sh.close(); twDraw(); }, { main: s.file === (g.pick || g.keep), icon: "check" });
      c.append(el("b", "", leaf(s.file)));
      facts.forEach(([k, f]) => { if (s.when === undefined && k === "Added") return; const v = f(s), odd = g.songs.some(o => f(o) !== v), x = el("div", odd ? "odd" : ""); x.append(el("dt", "grey", k), el("dd", "", v || "–")); d.appendChild(x); });
      const acts = el("div", "acts"); acts.append(listen(hearFile(s.file), true), keepB);
      c.append(d, acts); grid.appendChild(c);
      MD.right(c, () => MD.fileItems(s.file));
    });
    sh.inside.append(el("p", "grey", "What's different stands out. While one plays, click Listen on another to switch at the same spot."), grid);
  }
  function twin(g, n) {
    const box = el("div", "twin"), top = el("div", "twin-top"), text = el("div", "grow"), ul = el("ul"), says = twSays[g.id];
    const tick = el("label", "tick"), tickBox = el("input");
    tickBox.type = "checkbox"; tickBox.checked = twTicked.has(g.id); tickBox.setAttribute("aria-label", "Tick " + g.title); tick.appendChild(tickBox);
    tickBox.addEventListener("change", () => { tickBox.checked ? twTicked.add(g.id) : twTicked.delete(g.id); const s = window.scrollY; twDraw(); window.scrollTo(0, s); });
    text.append(el("b", "", g.title), el("span", "grey", [g.artist, g.saves ? size(g.saves) + " extra" : ""].filter(Boolean).join(" · ")));
    top.append(tick, text); if (g.exact) top.appendChild(el("span", "chip", "Exact copies"));
    box.appendChild(top);
    if (g.why) box.classList.add("doubt");
    if (g.why || says) box.appendChild(el("p", "grey why-line", [g.why, says ? "AI: " + (says.same ? "the same song. " : "not the same. ") + says.why : ""].filter(Boolean).join(" ")));
    const kept = () => g.pick || g.keep;
    g.songs.forEach(s => {
      const li = el("li"), l = el("label", "choice grow"), r = el("input"), words = el("div", "grow");
      r.type = "radio"; r.name = "twin" + n; r.checked = s.file === kept(); r.setAttribute("aria-label", "Keep " + s.file);
      r.addEventListener("change", () => { g.pick = s.file; paint(); });
      words.append(el("span", "", leaf(s.file)), el("span", "grey", path(s.file)),
        el("span", "grey", [s.seconds ? clock(s.seconds) : "", s.type, s.kbps ? s.kbps + " kbps" : "", size(s.size), s.art ? "" : "no cover"].filter(Boolean).join(" · ")));
      l.append(r, words); li.append(l, el("span", "chip keepchip", "Keep"), listen(hearFile(s.file), true));
      MD.right(li, () => [{ icon: "check", words: "Keep this one", run: () => { g.pick = s.file; twDraw(); } }, { icon: "grid", words: "Compare them", run: () => twCompare(g) }, ...MD.fileItems(s.file)]);
      ul.appendChild(li);
    });
    function paint() { [...ul.children].forEach((li, i) => li.classList.toggle("keep", g.songs[i].file === kept())); }
    const acts = el("div", "acts"), rest = () => goes(g).map(s => s.file);
    const out = btn(g.songs.length === 2 ? "Recycle the other one" : "Recycle the other " + (g.songs.length - 1), () => sure("Move " + (rest().length === 1 ? "the other copy" : "the other " + rest().length + " copies") + " to the Recycle Bin?", "“" + leaf(kept()) + "” stays.", "Move")
      .then(yes => yes && wait(out, "Moving…", () => twBin(rest()))), { main: !g.why, icon: "bin" });
    const both = btn("Keep them all", () => wait(both, "Saving…", () => go("twins/keep_apart", { files: g.songs.map(s => s.file) })).then(() => twLoad(true)));
    acts.append(btn("Compare", () => twCompare(g)), btn("Preview", () => twPreview([g])), both, out); box.append(ul, acts);
    paint();
    return box;
  }

  // ---- The folder check-up ----------------------------------------------------------------------
  const F = section("for-organize part-folders", "Folder check-up", right);
  const fStart = btn("Check my folders", () => go("checkup/start", {}).then(r => { if (!r.ok) toast(r.message); }).catch(lost), { main: true }); F.head.appendChild(fStart);
  const fBar = busyBar(), fErr = el("p", "why"), fNone = el("p", "empty grey", "This goes through every folder, Quarantine too, and lists anything that isn't music, music that could go back in your library, and songs you already have. Nothing moves until you say so."), fBox = el("div", "groups");
  F.s.append(fBar, fErr, fNone, fBox);
  const sized = (r, li) => { songText(li, leaf(r.file), [path(r.file), r.why, r.size ? size(r.size) : ""].filter(Boolean).join(". ")); };
  const toRow = (r, li) => { const t = el("div"); t.append(el("div", "grey", r.file.split("/").join(" › ")), el("b", "", r.to.split("/").join(" › "))); li.appendChild(t); };
  const fixer = (which, label, o) => ({ main: o.main, one: label.replace(/ these.*$/, o.one || ""), icon: o.icon, all: true, label: n => n ? label.replace("these", n === 1 ? "it" : n) : label, run: (ids, g) =>
    sure(o.sure(ids ? ids.length : g.total), o.text, o.yes).then(yes => yes && ask("/api/more/checkup/fix", { which, ids: ids || undefined, bin: !!o.bin })) });
  const things = n => n === 1 ? "this one" : "these " + num(n);
  const binIt = which => fixer(which, "Move these to the Recycle Bin", { one: " to the Recycle Bin", icon: "bin", bin: true, sure: n => "Move " + things(n) + " to the Recycle Bin?", text: "You can get " + "anything back from the Recycle Bin.", yes: "Move" });
  const asideIt = which => fixer(which, "Set these aside", { one: " aside", icon: "folder", sure: n => "Set " + things(n) + " aside?", text: "They go in a folder of their own inside your library, out of the way. You can undo it.", yes: "Set aside" });
  const checks = {
    new: makeGroup(fBox, { icon: "note", title: "Music set aside that you don't have", about: "In Quarantine, but it belongs in your library.", list: "/api/more/checkup/list", body: { which: "new" }, search: true, pick: true, open: true, row: toRow,
      buttons: [fixer("new", "Put these in my library", { one: " in my library", main: true, icon: "folder", sure: n => "Put " + things(n) + " in your library?", text: "Each goes to its artist's folder. You can undo it.", yes: "Move" })] }),
    again: makeGroup(fBox, { icon: "copy", title: "Set aside, and you already have them", about: "Copies of songs that are in your library.", list: "/api/more/checkup/list", body: { which: "again" }, search: true, pick: true,
      row: (r, li) => songText(li, leaf(r.file), path(r.file), "You have: " + r.to), buttons: [Object.assign(binIt("again"), { main: true })], items: r => [{ icon: "folder", words: "Show the one you have", run: () => folder(r.to) }] }),
    unsure: makeGroup(fBox, { icon: "alert", title: "Set aside, not sure what they are", about: "They don't say their title or artist.", list: "/api/more/checkup/list", body: { which: "unsure" }, search: true, pick: true, warn: true, row: sized,
      buttons: [{ main: true, all: true, one: "Work out what it is", icon: "look", label: n => n ? "Use the file name for " + num(n) : "Use the file names", run: (ids, g) => fromNames(g.rows.filter(r => !ids || ids.includes(r.id))) }, binIt("unsure")] }),
    other: makeGroup(fBox, { icon: "alert", title: "Not music", about: "Files that aren't songs or music videos.", list: "/api/more/checkup/list", body: { which: "other" }, search: true, pick: true, warn: true, row: sized, buttons: [asideIt("other"), binIt("other")] }),
    locked: makeGroup(fBox, { icon: "alert", title: "Locked songs", about: "Only iTunes can play these.", list: "/api/more/checkup/list", body: { which: "locked" }, search: true, pick: true, row: sized, buttons: [asideIt("locked")] }),
    empty: makeGroup(fBox, { icon: "folder", title: "Empty folders", about: "There's nothing in them.", list: "/api/more/checkup/list", body: { which: "empty" }, search: true, pick: true, row: (r, li) => songText(li, r.file.split("/").join(" › "), ""),
      items: r => [{ icon: "folder", words: "Open this folder", run: () => folder(r.file) }], file: false,
      buttons: [fixer("empty", "Remove these", { one: " this folder", icon: "bin", sure: n => "Remove " + things(n) + "?", text: "Only folders with nothing in them go.", yes: "Remove" })] })
  };
  let fOpened = null;
  function drawFolders(c) {
    const on = c.status === "running", n = c.counts || {}, total = Object.values(n).reduce((a, b) => a + b, 0), done = c.status === "done";
    fStart.disabled = on; put(fStart, on ? "Looking…" : done ? "Check again" : "Check my folders");
    put(F.line, on ? c.step : done ? total ? num(total) + (total === 1 ? " thing" : " things") + " to look at." : "" : "");
    fBar.hidden = !on; fErr.hidden = !c.error; put(fErr, c.error);
    fNone.hidden = on || done && total > 0 || !!c.error;
    if (done && !total) put(fNone, "All clean. There's only music in your music folder.");
    fBox.hidden = !done || !total;
    if (done) { Object.keys(checks).forEach(k => checks[k].update(n[k] || 0, "run" + c.run, fOpened === null)); fOpened = c.run; }
  }

  // ---- Smart sort --------------------------------------------------------------------------------------
  const TOOLS = [["check", "spark", "Title check", "Checks every title is a real song, with the music websites and the AI helper. Lists broken files. Ones it can't confirm go in To review."],
    ["detective", "look", "Song detective", "Works out the real title and artist of songs with messy names."],
    ["mixes", "film", "YouTube mixes", "Finds the video, and uses the YouTuber as the artist and the day it came out as the date."],
    ["wrong", "alert", "Wrong versions", "Songs that came out as a live, slowed or too-long copy."],
    ["versions", "copy", "Version spotter", "Labels live, slowed and remix versions, and shows songs you have several of."],
    ["artists", "pen", "Same artist, two names", "Finds artists written in more than one way."],
    ["art", "pic", "Missing or blurry covers", "Finds the pictures of songs that have none, and sharper ones for small, blurry covers."],
    ["words", "mic", "Missing words", "Looks up the lyrics of every song and saves them."],
    ["genres", "note", "Missing genres", "Looks up what kind of music each song is, and shows you first."],
    ["moods", "spark", "Moods and genres", "Tags every song, so you can ask for “something calm”. Needs an AI helper."],
    ["covers", "note", "Cover songs", "Files cover versions under who really sang them."],
    ["notmusic", "stop", "Not really music", "Sound effects, samples and recordings."],
    ["review", "folder", "The Review folder", "Works out what's in it and where it goes."],
    ["listen", "note", "Name that song", "Listens to songs and videos nothing else can name. Sends a short sound print to Shazam."]];
  const S = section("for-organize part-smart", "Smart sort", right);
  const sBar = el("div", "live prog"), sWords = el("span", "grow"), sMeter = el("div", "meter"), sErr = el("p", "why"), sGrid = el("div", "cardgrid"), sBox = el("div");
  put(S.line, "It only suggests. Nothing changes until you say yes.");
  sMeter.appendChild(el("i"));
  { const t = el("div", "pace-top"); t.append(sWords, btn("Stop", () => go("smart/stop", {}).catch(lost))); sBar.append(t, sMeter); }
  S.s.append(sBar, sErr, sGrid, sBox);
  let sTool = "", sSign = "", sWant = "", sPicked = new Set();
  const sCards = {};
  TOOLS.forEach(([id, pic, name, help]) => {
    const c = el("div", "tool"), top = el("button", "tool-top"), b = el("span", "badge"), words = el("span", "grow"), told = el("p", "grey");
    top.type = "button"; b.appendChild(icon(pic)); words.append(el("b", "", name), el("span", "grey", help));
    top.append(b, words); c.append(top);
    const foot = el("div", "acts"), start = btn("Start", () => runTool(id)), see = btn("", () => show(id), { main: true });
    foot.append(told, see, start); c.appendChild(foot);
    top.addEventListener("click", () => see.hidden ? start.click() : show(id));
    sGrid.appendChild(c); sCards[id] = { c, start, see, told };
  });
  const show = id => { sTool = sTool === id ? "" : id; sSign = ""; sPicked.clear(); drawSmart(); if (sTool) sBox.scrollIntoView({ block: "nearest", behavior: calm.matches ? "auto" : "smooth" }); };
  function runTool(id, files) {
    goTo("organize", "smart");
    const m = more();
    if (id === "listen" && m && !m.smart.can_listen)
      return sure("Set up listening?", "It's a small one-time download, kept with this app. To name a song it sends a short sound print to Shazam, never the song itself.", "Set up").then(yes => yes && ask("/api/more/smart/start", { tool: "setup" }));
    sWant = id;
    return ask("/api/more/smart/start", Object.assign({ tool: id }, files ? { files, again: true } : {})).then(r => { if (!r.ok) sWant = ""; });
  }
  const mixes = files => runTool("mixes", files);
  function drawSmart() {
    const m = more();
    if (!m) return;
    const v = m.smart, on = v.status === "running", name = id => (TOOLS.find(t => t[0] === id) || [])[2] || "Getting ready";
    sBar.hidden = !on; put(sWords, name(v.tool) + ": " + v.step + (v.total ? " " + num(v.done) + " of " + num(v.total) : ""));
    sMeter.classList.toggle("unknown", !v.total); sMeter.firstChild.style.transform = v.total ? "scaleX(" + v.done / v.total + ")" : "";
    sErr.hidden = !v.error || on; put(sErr, v.error);
    TOOLS.forEach(([id]) => {
      const t = v.tools[id], c = sCards[id], n = t ? t.rows : 0;
      c.c.hidden = id === "genres" && !newer();
      c.start.disabled = on; put(c.start, id === "listen" && !v.can_listen ? "Set up" : on && v.tool === id ? "Working…" : t && t.left ? "Carry on" : t ? "Again" : "Start");
      c.see.hidden = !n && !((id === "versions" || id === "listen") && t); put(c.see, sTool === id ? "Hide" : n ? "See " + num(n) : "See");
      put(c.told, t ? t.told : ""); c.c.classList.toggle("on", sTool === id);
    });
    if (sWant && !on && v.tool === sWant) { const t = v.tools[sWant]; if (t && (t.rows || sWant === "versions" || sWant === "listen")) { sTool = sWant; sSign = ""; } else if (t && t.told) toast(t.told); sWant = ""; }
    const sign = sTool + "|" + v.run + "|" + (v.tools[sTool] ? v.tools[sTool].rows : 0);
    if (!sTool) { sBox.replaceChildren(); sSign = ""; return; }
    if (sign === sSign) return;
    sSign = sign;
    const tool = sTool;
    go("smart/rows", { tool }).then(r => { if (tool === sTool) results(tool, r); }).catch(() => { sSign = ""; });
  }
  function results(tool, r) {
    const box = el("div", "group found"), tools = el("div", "tools"), ul = el("ul", "songs big"), edits = {}, ticks = new Map();
    box.appendChild(el("h3", "", (TOOLS.find(t => t[0] === tool) || [])[2]));
    const use = btn("", () => {
      const ids = [...sPicked], changed = {};
      ids.forEach(i => { if (edits[i]) changed[i] = edits[i]; });
      wait(use, "Changing…", () => go("smart/apply", { tool, ids, edits: changed })).then(x => { if (x.message) toast(x.message); if (x.ok) { toast(x.message || "Done. You can undo it under Clean up."); sPicked.clear(); } });
    }, { main: true });
    const no = btn("", () => wait(no, "One moment…", () => go("smart/dismiss", { tool, ids: [...sPicked] })).then(() => sPicked.clear()));
    const rows = r.rows || [], sures = rows.filter(x => x.sure >= (r.sure || 85));
    const all = btn("Select the sure ones (" + num(sures.length) + ")", () => { sPicked = new Set(sures.map(x => x.id)); paint(); }), every = btn("Select all", () => { const on = sPicked.size < rows.length; sPicked = new Set(on ? rows.map(x => x.id) : []); paint(); });
    if (tool === "wrong") tools.append(btn("Leave them all", () => go("smart/dismiss", { tool, ids: rows.map(x => x.id) }).catch(lost)));
    else tools.append(every, ...(sures.length && sures.length < rows.length ? [all] : []), no, use);
    function paint() {
      ticks.forEach((x, id) => { x.checked = sPicked.has(id); });
      const n = sPicked.size;
      put(use, tool === "notmusic" ? "Set " + num(n) + " aside" : tool === "artists" ? "Merge " + num(n) : "Use " + num(n)); put(no, "Leave " + num(n) + " as they are"); use.disabled = no.disabled = !n;
    }
    rows.forEach(x => {
      const li = el("li"), text = el("div", "grow"), was = x.was || {}, now = x.now || {}, acts = el("div", "acts");
      if (tool !== "wrong") {
        const l = el("label", "tick"), t = el("input");
        t.type = "checkbox"; t.setAttribute("aria-label", "Select " + (now.title || x.file)); ticks.set(x.id, t);
        t.addEventListener("change", () => { if (t.checked) sPicked.add(x.id); else sPicked.delete(x.id); paint(); });
        l.appendChild(t); li.appendChild(l);
      }
      const names = o => [o.artist, o.title].filter(Boolean).join(" - ");
      if (x.kind === "broken") text.append(el("b", "", names(was) || leaf(x.file)), el("div", "why", "This file seems broken."), el("div", "grey", x.file));
      else if (tool === "artists") text.append(el("div", "grey", was.artist), el("b", "", now.artist));
      else if (tool === "genres") text.append(el("div", "grey", names(was) || leaf(x.file)), el("b", "", now.genre || ""));
      else if (tool === "notmusic" || tool === "art" || tool === "wrong") text.append(el("b", "", names(was) || leaf(x.file)), el("div", "grey", x.file));
      else text.append(el("div", "grey", names(was) || leaf(x.file)), el("b", "", names(now) + (now.year ? ", " + now.year : "")), el("div", "grey", x.to && x.to !== x.file ? x.to.split("/").join(" › ") : x.file));
      text.append(el("div", "grey", x.why));
      li.appendChild(text);
      li.appendChild(el("span", "chip " + (x.sure >= (r.sure || 85) ? "" : "quiet"), x.sure >= (r.sure || 85) ? "Sure" : x.sure + "% sure"));
      const song = lib.find(x.file);
      const look = { icon: "pen", words: "Change the suggestion…", run: () => suggest(x, edits, text, tool) };
      if (x.kind === "broken") { acts.append(btn("Get a good copy", () => swap(song || { file: x.file, title: was.title || leaf(x.file), artist: was.artist || "", seconds: x.seconds }), { main: true }));
        if (song && !(song.flags & 4)) acts.append(MD.button("btn round", "bin", "Move to Recycle Bin", () => lib.toBin([song]))); }
      else if (tool === "wrong") acts.append(btn("Find the right one", () => swap(song || { file: x.file, title: was.title || leaf(x.file), artist: was.artist || "", seconds: x.seconds }), { main: true }),
        btn("It's fine", () => go("smart/dismiss", { tool, ids: [x.id] }).catch(lost)));
      else if (/check|detective|mixes|covers|review|listen|versions|genres/.test(tool)) acts.appendChild(MD.button("btn round", "pen", look.words, look.run));
      if (!x.file.startsWith("artist:") && tool !== "art" && tool !== "artists") acts.prepend(listen(hearFile(x.file)));
      li.appendChild(acts);
      MD.right(li, () => [...(tool !== "wrong" && x.kind !== "broken" ? [{ icon: "check", words: "Use this", run: () => { sPicked = new Set([x.id]); paint(); use.click(); } }, /check|detective|mixes|covers|review|listen|versions|genres/.test(tool) && look] : MD.buttonItems(li)),
        { icon: "cross", words: "Leave it as it is", run: () => go("smart/dismiss", { tool, ids: [x.id] }).catch(lost) }, x.link && { icon: "look", words: "Open its page", run: () => window.open(x.link, "_blank", "noopener") }, "-",
        ...(x.file.startsWith("artist:") ? [] : MD.fileItems(x.file))]);
      ul.appendChild(li);
    });
    if (rows.length) box.append(tools, ul);
    if ((r.families || []).length) {
      const d = el("details", "said fam"), list = el("ul", "songs");
      d.append(el("summary", "grey", "Songs you have in more than one version (" + num(r.families.length) + ")"), list);
      r.families.forEach(g => { const li = el("li"); songText(li, g.title, g.artist, g.songs.map(s => s.version).join(", ")); MD.right(li, () => MD.fileItems(g.songs[0].file)); list.appendChild(li); });
      box.appendChild(d);
    }
    if (tool === "listen" && MD.listenMore) MD.listenMore(box, r);
    if (!rows.length && !(r.families || []).length && !(r.unsure || []).length) box.appendChild(el("p", "grey", "Nothing left here."));
    sPicked = new Set([...sPicked].filter(id => ticks.has(id)));
    paint(); sBox.replaceChildren(box);
  }
  function suggest(x, edits, text, tool) {
    if (tool === "genres") return typed("Change the genre", leaf(x.file), (edits[x.id] || x.now).genre || "", "OK", v => {
      if (!v) return Promise.resolve({ ok: false, message: "Type a genre first." });
      edits[x.id] = { genre: v }; put(text.querySelector("b"), v); sPicked.add(x.id);
      const t = text.parentNode.querySelector("input"); t.checked = true; t.dispatchEvent(new Event("change"));
      return Promise.resolve({ ok: true, message: "Changed. Click Use to save it." });
    });
    const sh = sheet("Change the suggestion", leaf(x.file)), form = el("div", "form"), now = Object.assign({}, x.now, edits[x.id]);
    const [l1, title] = field("Title", now.title), [l2, artist] = field("Artist", now.artist);
    form.append(l1, l2); sh.inside.appendChild(form);
    sh.foot(btn("Cancel", sh.close), btn("OK", () => { edits[x.id] = { title: title.value.trim(), artist: artist.value.trim() }; put(text.querySelector("b"), artist.value.trim() + " - " + title.value.trim()); sPicked.add(x.id); sh.close(); const t = text.parentNode.querySelector("input"); t.checked = true; t.dispatchEvent(new Event("change")); }, { main: true }));
  }
  /** Titles from file names, without the "320" and the like. */
  function fromNames(rows) {
    const sh = sheet("Use the file names", "Check what I made of each name, change anything, then save.", "wide"), ul = el("ul", "songs big names"), bar = busyBar();
    sh.inside.append(bar, ul);
    go("names/guess", { files: rows.map(r => r.file) }).then(r => {
      bar.remove();
      if (!r.ok) return sh.say(r.message, true);
      const lines = r.rows.map(x => {
        const li = el("li"), l = el("label", "tick"), t = el("input"), box = el("div", "grow"), pair = el("div", "pair"), title = el("input"), artist = el("input");
        t.type = "checkbox"; t.checked = true; t.setAttribute("aria-label", "Change " + x.file); l.appendChild(t);
        title.type = artist.type = "text"; title.value = x.title; artist.value = x.artist; title.placeholder = "Title"; artist.placeholder = "Artist";
        title.setAttribute("aria-label", "Title"); artist.setAttribute("aria-label", "Artist");
        pair.append(title, artist); box.append(el("div", "grey", x.file.split("/").join(" › ")), pair); li.append(l, box, listen(hearFile(x.file)));
        MD.right(li, () => MD.fileItems(x.file)); ul.appendChild(li);
        return { x, t, title, artist };
      });
      const also = el("label", "tick"), ren = el("input"); ren.type = "checkbox"; ren.checked = true; also.append(ren, el("span", "", "Tidy the file names too"));
      sh.inside.prepend(also);
      const save = btn("Save", () => wait(save, "Saving…", () => go("names/save", { rows: lines.filter(y => y.t.checked).map(y => ({ file: y.x.file, title: y.title.value, artist: y.artist.value, name: ren.checked ? y.x.name : "" })) }))
        .then(z => { if (z.ok) { sh.close(); toast("Saved. You can undo it under Clean up."); } else sh.say(z.message, true); }), { main: true });
      sh.foot(btn("Cancel", sh.close), save);
    }).catch(() => { sh.close(); lost(); });
  }

  // ---- Every artist at once ------------------------------------------------------------------------------
  const W = section("for-organize part-gaps", "All my artists", right, right.querySelector(".part-gaps"));
  const wGo = btn("Check them all", () => sweep(false), { main: true }), wNew = btn("Start over", () => sure("Check every artist again?", "It forgets what it found and looks them all up again.", "Start over").then(y => y && sweep(true))), wStop = btn("Stop", () => go("sweep/stop", {}).catch(lost));
  const wMeter = el("div", "meter"), wErr = el("p", "why"), wNote = el("p", "grey"), wBox = el("div", "groups");
  wMeter.appendChild(el("i")); W.head.append(wNew, wStop, wGo); W.s.append(wNote, wMeter, wErr, wBox);
  const sweep = again => go("sweep/start", { kinds: MD.kindBoxes.filter(b => b.checked).map(b => b.value), again }).then(r => { if (!r.ok) toast(r.message); }).catch(lost);
  const ONE = { Albums: "Album", EPs: "EP", Singles: "Single" };
  const gaps = r => g => (g.all ? g.rows : g.rows.filter(x => g.picked.has(x.id))).reduce((n, x) => n + x.missing.length, 0);
  const wGroup = makeGroup(wBox, { icon: "alert", title: "Not complete", about: "Releases you have some of, by every artist.", open: true, warn: true, list: "/api/more/sweep/list", body: {}, search: true, pick: true,
    row: (r, li) => songText(li, r.artist + " - " + r.name, [ONE[r.kind] || r.kind, r.year].filter(Boolean).join(", ") + ". " + r.have + " of " + plural(r.total, "song"), "Missing: " + r.missing.join(", ")),
    items: r => [{ icon: "look", words: "Check only " + r.artist, run: () => MD.checkArtist(r.artist) }], file: false,
    buttons: [{ main: true, icon: "down", one: "Download its missing songs", label: (n, g) => n ? "Download " + plural(gaps()(g), "missing song") : "Download missing songs",
      run: (ids, g) => MD.watch(go("sweep/get", ids ? { ids } : { find: g.find })) }] });
  let wOpened = false;
  function drawSweep(v) {
    const on = v.status === "running";
    wGo.hidden = on; wStop.hidden = !on; wNew.hidden = on || !v.checked || !!(v.status === "stopped"); put(wGo, v.checked ? "Check the rest" : "Check them all");
    put(W.line, on ? v.step : v.checked ? num(v.checked) + (v.checked === 1 ? " artist checked. " : " artists checked. ") + (v.count ? plural(v.count, "release") + " not complete, " + songsWord(v.songs) + " missing." : "Nothing is missing.") : "Looks up every artist in your library, and lists every release that isn't complete.");
    put(wNote, on && v.total ? num(v.at) + " of " + num(v.total) + " artists" + (v.count ? ". " + plural(v.count, "release") + " not complete so far" : "") : v.lost && !on ? plural(v.lost, "artist") + " couldn't be found on Spotify." : ""); wNote.hidden = !wNote.textContent;
    wMeter.hidden = !on; wMeter.firstChild.style.transform = "scaleX(" + (v.total ? v.at / v.total : 0) + ")";
    wErr.hidden = !v.error; put(wErr, v.error);
    wBox.hidden = !v.count;
    if (v.count) { wGroup.update(v.count, "run" + v.run + "|" + v.count, !wOpened); wOpened = true; }
  }

  // ---- Songs that never came out -------------------------------------------------------------------------
  const U = section("for-organize part-lost", "Unreleased songs", right);
  const uForm = el("div", "tools"), uName = el("input", "find"), uFind = btn("Find", () => go("lost/find", { artist: uName.value.trim() }).then(r => { if (!r.ok && r.message) toast(r.message); }).catch(lost), { main: true, icon: "look" }), uStop = btn("Stop", () => go("lost/stop", {}).catch(lost));
  uName.type = "text"; uName.placeholder = "Artist's name"; uName.setAttribute("aria-label", "Artist's name"); uName.setAttribute("list", "artistNames"); uName.autocomplete = "off";
  uName.addEventListener("keydown", ev => { if (ev.key === "Enter") uFind.click(); });
  uForm.append(uName, uFind, uStop);
  const uBar = busyBar(), uErr = el("p", "why"), uNone = el("p", "empty grey", "Type an artist to find songs they never put out. I look on YouTube and SoundCloud, and leave out everything that's on Spotify or already on this PC."), uBox = el("div", "groups");
  const LABEL = { artist: "From the artist", demo: "Demo", snippet: "Snippet", live: "Live", unsure: "Not sure" };
  U.s.append(uForm, uBar, uErr, uNone, uBox);
  const uGroup = makeGroup(uBox, { icon: "note", title: "Found", about: "Listen first. Fan titles are often wrong.", open: true, list: "/api/more/lost/list", body: {}, search: true, pick: true, file: false,
    row: (r, li) => { songText(li, r.title, [r.said !== r.title ? "“" + r.said + "”" : "", "Posted by " + r.by, clock(r.seconds), r.source].filter(Boolean).join(". ")); li.append(el("span", "chip " + (r.label === "artist" ? "" : "quiet"), LABEL[r.label] || r.label));
      const acts = el("div", "acts"); acts.append(listen(hearLink(r.link))); li.appendChild(acts); },
    items: r => [{ icon: "look", words: "Open its page", run: () => window.open(r.link, "_blank", "noopener") }, ...(r.copies || []).slice(1).map((c, i) => ({ icon: "look", words: "Open another copy: " + c.by, run: () => window.open(c.link, "_blank", "noopener") })), { icon: "paste", words: "Copy its link", run: () => MD.copyText(r.link) }],
    buttons: [{ main: true, icon: "down", one: "Download it", label: n => n ? "Download " + songsWord(n) : "Download", run: ids => ask("/api/more/lost/get", { ids }) }] });
  const uOutBox = el("div", "groups");
  const uCheck = btn("Has anything come out?", () => ask("/api/more/lost/check", {}), { icon: "again" });
  U.head.appendChild(uCheck);
  const uOut = makeGroup(uOutBox, { icon: "check", title: "Out now", about: "These came out, so “(Unreleased)” can go from their names.", open: true, list: "/api/more/lost/out", body: {}, pick: true,
    row: (r, li) => songText(li, r.now, r.title + " by " + r.artist, r.album),
    buttons: [{ main: true, all: true, icon: "pen", one: "Use its real name", label: n => n ? "Rename " + num(n) : "Rename them all", run: ids => ask("/api/more/lost/name", ids ? { ids } : {}) }] });
  U.s.insertBefore(uOutBox, uBar);
  let uRun = null;
  function drawLost(v) {
    const on = v.status === "running";
    uFind.hidden = uCheck.disabled = on; uStop.hidden = !on; uBar.hidden = !on;
    put(U.line, on ? v.step + (v.total > 1 ? " " + (v.at + 1) + " of " + v.total : /^Asking Spotify/.test(v.step) ? " This can take a couple of minutes." : "") : v.told);
    uErr.hidden = !v.error; put(uErr, v.error);
    uNone.hidden = on || v.count > 0 || !!v.error; uBox.hidden = !v.count; uOutBox.hidden = !v.out;
    if (v.count) uGroup.update(v.count, "run" + v.run, uRun !== v.artist);
    if (v.out) uOut.update(v.out, "run" + v.run, false);
    if (v.count) uRun = v.artist;
    if (uRun === v.artist) put(uGroup.box.querySelector("summary b"), v.artist ? "Found for " + v.artist : "Found");
  }

  // ---- A second opinion, and copying Spotify playlists ---------------------------------------------------
  const helpers = el("div", "tools helpers");
  const second = btn("Get a second opinion", () => wait(second, "Thinking…", () => go("second", {})).then(r => {
    if (!r.ok) return toast(r.message);
    review("A second opinion", "Ticked ones are the same song, as the AI sees it. Change any you disagree with.", r.rows.map(x => ({ id: x.id, file: x.file, title: x.title + " by " + x.artist, under: "Yours: " + x.file, third: x.why, on: x.same })), n => "Save my answers", picked => {
      const yes = new Set(picked.map(x => x.id + x.file));
      return r.rows.reduce((p, x) => p.then(() => post("/api/match/decide", { id: x.id, file: x.file, same: yes.has(x.id + x.file) })), Promise.resolve()).then(() => ({ ok: true, message: "Saved." }));
    });
  }), { icon: "spark" });
  const copyLists = btn("Make these playlists on this PC", () => wait(copyLists, "Making them…", () => go("lists/copy", {})).then(r => { toast(r.message); drawLists(true); }), { icon: "lines" });
  helpers.append(second, copyLists);
  $("matchResult").after(helpers);

  // ==== Ask AI =============================================================================
  const A = section("for-ask wide-page", "Ask AI", main);
  put(A.line, "Ask in your own words");
  const aTip = el("p", "wait"), aTabs = el("div", "tabs"), aBox = el("textarea"), aTry = el("div", "chips"), aRow = el("div", "two"), aSay = el("p", "says"), aOut = el("div"), aPic = el("input");
  const WAYS = { ask: ["Find my songs", "What would you like to hear?", "Something calm for a late night", ["Something calm for tonight", "Songs from the 2010s", "Upbeat songs under 3 minutes"], "Find"],
    dj: ["DJ", "What are you in the mood for? Leave it empty for a surprise.", "", ["Surprise me", "A road trip", "Wind me down"], "Start the set"],
    plan: ["Tell it what to do", "Say what to change. You see the list first, and nothing changes until you agree.", "Set the genre of all my Nova Hale songs to indie pop", ["Make all titles start every word with a capital", "Make a playlist of every live version", "Fill in the year of songs that have none"], "Show me first"],
    scout: ["Find new music", "What kind of new music? Leave it empty for anything that fits your library.", "", ["Anything that fits", "Something like my favourites, but calmer", "New artists only"], "Find music"],
    paste: ["Paste a list", "Paste any list of songs, or a picture of one, and I'll find them to download.", "1. Nova Hale - Paper Skies", [], "Find these songs"] };
  let way = MD.kept("way", "ask");
  if (!WAYS[way]) way = "ask";
  aBox.setAttribute("aria-label", "Ask");
  aPic.type = "file"; aPic.accept = "image/png,image/jpeg,image/webp"; aPic.hidden = true;
  const aGo = btn("", () => asked(), { main: true }), aPicB = btn("Use a picture…", () => aPic.click(), { icon: "pic" });
  aTabs.setAttribute("role", "group"); aTabs.setAttribute("aria-label", "What to do");
  Object.keys(WAYS).forEach(k => { const b = el("button", "", WAYS[k][0]); b.type = "button"; b.dataset.way = k; b.addEventListener("click", () => { way = k; MD.keep("way", k); aOut.replaceChildren(); put(aSay, ""); aBox.value = ""; drawAsk(); aBox.focus(); }); aTabs.appendChild(b); });
  aRow.append(aPicB, aGo);
  A.s.append(aTip, aTabs, aBox, aTry, aRow, aSay, aOut, aPic);
  { const b = btn("Choose one", () => MD.settings("aiPart")); aTip.append("Simple questions and pasted lists work already. For everything else, choose an AI helper. ", b); }
  function drawAsk() {
    const w = WAYS[way], on = !more() || more().ai.on;
    aTip.hidden = on; aBox.placeholder = w[1] + (w[2] ? "\nFor example: " + w[2] : "");
    aTabs.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", b.dataset.way === way));
    if (aTry.dataset.way !== way) { aTry.dataset.way = way; aTry.replaceChildren(...w[3].map(t => btn(t, () => { aBox.value = t; asked(); }))); put(aGo, w[4]); }
    aPicB.hidden = way !== "paste";
  }
  aBox.addEventListener("keydown", ev => { if (ev.key === "Enter" && !ev.shiftKey && way !== "paste") { ev.preventDefault(); asked(); } });
  aPic.addEventListener("change", () => { const f = aPic.files[0]; aPic.value = ""; if (!f) return; const r = new FileReader(); r.onload = () => asked(r.result); r.readAsDataURL(f); });
  A.s.addEventListener("paste", ev => { const f = [...ev.clipboardData.files].find(x => /^image\//.test(x.type)); if (f && way === "paste") { ev.preventDefault(); const r = new FileReader(); r.onload = () => asked(r.result); r.readAsDataURL(f); } });
  function asked(picture) {
    const text = aBox.value.trim(), k = way;
    put(aSay, ""); aSay.classList.remove("warn"); aOut.replaceChildren();
    const job = { ask: () => go("ask", { text }), dj: () => go("dj", { text: /^surprise me$/i.test(text) ? "" : text }), plan: () => go("plan", { text }), scout: () => go("scout", { text }), paste: () => go("paste", picture ? { picture } : { text }) }[k];
    if (aGo.disabled) return;
    wait(aGo, "One moment…", job).then(r => {
      if (way !== k) return;
      if (!r.ok) { aSay.classList.add("warn"); return put(aSay, r.message || ""); }
      if (k === "ask" || k === "dj") {
        put(aSay, [r.said, r.note].filter(Boolean).join(" ") || (r.files.length ? "" : "Nothing in your library fits that."));
        if (k === "dj") { const set = r.files.map(f => lib.find(f)).filter(Boolean); if (set.length) lib.start(set, 0); }
        if (r.files.length) aOut.appendChild(songList(r.files, { name: text || "DJ set" }));
      } else if (k === "plan") {
        put(aSay, r.say);
        if (r.rows.length) review("Is this what you meant?", r.say, r.rows.map(x => ({ id: x.id, file: x.file, title: leaf(x.file), under: x.was || x.now ? x.was + " → " + x.now : path(x.file), on: true })),
          n => r.kind === "playlist" ? "Make the playlist" : "Change " + songsWord(n), picked => go("plan/do", { ids: picked.map(x => x.id) }));
        else if (r.kind !== "none") put(aSay, r.say + " No songs need that.");
      } else {
        const rows = r.rows || [];
        put(aSay, [rows.length ? "" : newer() ? "I couldn't find any of those anywhere." : "I couldn't find any of those on Spotify.", (r.lost || []).length ? "Not found: " + r.lost.slice(0, 8).join(", ") + (r.lost.length > 8 ? "…" : "") : ""].filter(Boolean).join(" "));
        if (rows.length) review(k === "scout" ? "New music for you" : "Songs I found", "Tick the ones you want.", rows.map(x => ({ id: x.id, song: x, title: x.title, hear: x.hear, under: x.artists.join(", ") + (x.album ? " · " + x.album : "") + (x.sites && !x.spotify ? " · " + x.sites[0] : "") + (x.have ? ". You have it." : ""), third: x.sure || k === "scout" ? "" : "You asked for: " + x.asked, on: !x.have && (k === "paste" && x.sure) })),
          n => "Download " + songsWord(n), picked => go("get", { songs: picked.map(x => x.song), name: k === "scout" ? "From the music scout" : "Songs from your list" }));
      }
    });
  }
  // playlists
  const P = section("for-ask wide-page", "Playlists", main), pBox = el("ul", "songs big");
  put(P.line, "Any music player can open these"); P.s.appendChild(pBox);
  let listsDrew = false;
  function drawLists(force) {
    if (!served || listsDrew && !force) return;
    listsDrew = true;
    go("lists", {}).then(r => {
      P.s.hidden = !r.lists.length;
      pBox.replaceChildren(...r.lists.map(p => {
        const li = el("li"), acts = el("div", "acts"), songs = () => p.files.map(f => lib.find(f)).filter(Boolean);
        songText(li, p.name, songsWord(p.files.length) + (p.when ? ". " + p.when : ""));
        acts.append(btn("Play", () => { const s = songs(); if (s.length) lib.start(s, 0); else toast("Its songs aren't here any more."); }, { icon: "play", main: true }), btn("See the songs", () => { const sh = sheet(p.name, "", "wide"); sh.inside.appendChild(songList(p.files, { name: p.name })); }),
          btn("Remove", () => sure("Remove “" + p.name + "”?", "Only the playlist goes. Its songs stay.", "Remove").then(y => y && go("lists/forget", { id: p.id }).then(() => drawLists(true)))));
        li.appendChild(acts); MD.right(li, () => MD.buttonItems(li));
        return li;
      }));
    }).catch(() => { listsDrew = false; });
  }

  // ==== Settings =========================================================================
  let aiPart = null;
  function buildSettings() {
    if (aiPart || !more()) return;
    const rows = $("controlRows"), ai = more().ai, pcOnly = r => { r.classList.add("pc-only"); return r; };
    const part = (title, ...list) => { const p = el("section", "choices"); p.append(el("h3", "", title), ...list); return p; };
    const WHERE = { local: " (on this PC, free)", plan: " (no key needed)", key: " (needs a key)" };
    const GETS = " It gets song, artist, album, playlist, file and folder names, lyrics, your rules, what you type, a few facts about your library, and pictures you add (or stills from videos, if you switch that on). Never your music files.";
    const SAYS = "It suggests, and you say yes first. Only the assistant works by itself: it does the jobs you ask for or schedule, and follows your rules. It asks before changing more than 20 songs in one go, except when it fills in empty genres, adds missing lyrics or files new downloads. It never sends songs to the Recycle Bin.";
    const which = MD.selectRow("ai", "AI helper", SAYS + GETS, [["", "None"], ...ai.providers.map(p => [p.id, p.name + WHERE[p.where]])], o => o.ai || "");
    const line = (title, help, input, b) => { const r = el("div", "set"), w = el("span", "grow"); w.append(el("b", "", title), el("span", "grey", help)); const g = el("span", "inset"); g.append(input, b); r.append(w, g); return r; };
    const key = el("input"); key.type = "password"; key.placeholder = "Paste your key"; key.autocomplete = "off"; key.className = "textlike"; key.setAttribute("aria-label", "Key");
    const keyB = btn("Save", () => wait(keyB, "Saving…", () => go("ai/key", { name: options().ai, key: key.value })).then(r => { key.value = ""; toast(r.message); }));
    const keyRow = line("Key", "Kept on this PC, locked to your Windows account.", key, keyB);
    const addr = el("input"); addr.type = "text"; addr.placeholder = "https://…"; addr.setAttribute("aria-label", "Address");
    const addrB = btn("Save", () => choose({ changes: { ai_address: addr.value.trim() } }));
    const addrRow = line("Address", "Where the service answers.", addr, addrB);
    const model = el("input"); model.type = "text"; model.placeholder = "Automatic"; model.setAttribute("list", "aiModels"); model.setAttribute("aria-label", "Model"); model.autocomplete = "off";
    const dlst = el("datalist"); dlst.id = "aiModels";
    const modelB = btn("See them", () => wait(modelB, "Asking…", () => go("ai/models", {})).then(r => { if (!r.ok) return toast(r.message); dlst.replaceChildren(...r.models.map(m => { const o = el("option"); o.value = m; return o; })); toast(plural(r.models.length, "model") + " to choose from. Click in the box to see them."); model.focus(); }));
    model.addEventListener("change", () => choose({ changes: { ai_model: model.value.trim() } }));
    const modelRow = line("Model", "Leave empty to let the app choose.", model, modelB);
    const test = MD.buttonRow("Does it work?", "Asks it one short question.", "Test", ev => { const b = ev.currentTarget; wait(b, "Asking…", () => go("ai/test", {})).then(r => toast(r.message || (r.ok ? "It works." : "It didn't answer."))); });
    aiPart = part("AI helper", which, pcOnly(keyRow), pcOnly(addrRow), modelRow, test, dlst); aiPart.id = "aiPart";
    const syncRow = MD.buttonRow("Lyric sync", "", "Set up", () => setUpSync("It listens to the singing and works out when each line and each word is sung."));
    pcOnly(syncRow.querySelector("button"));
    const lookRow = el("label", "set pickone"), lookWords = el("span", "grow"), lookSel = pick(lib.MODES, lib.mode(), "How the words move");
    lookWords.append(el("b", "", "How the words move"), el("span", "grey", "While a song plays and its words are timed to the singing."));
    lookRow.append(lookWords, lookSel); lookSel.addEventListener("change", () => lib.setMode(lookSel.value));
    const keepUp = el("div", "set sync-set"), keepWords = el("span", "grow");
    keepWords.append(el("b", "", "How the words keep up with the song"), el("span", "grey", "Also on the lyrics page, under the words."));
    keepUp.append(keepWords, presets(true));
    const lateRow = el("div", "set pickone"), lateWords = el("span", "grow"), late = stepper("Less", "More", by => sync.setLate(sync.late() + by * .05));
    lateWords.append(el("b", "", "Wireless headphones or speaker"), el("span", "grey", "They play a little late, so the words come too early. Add time until it fits. Only for this device."));
    lateRow.append(lateWords, late.box);
    const drawLate = () => { late.put(sync.late() ? sync.late().toFixed(2) + " s" : "0 s"); late.less.disabled = !sync.late(); };
    document.addEventListener("md-sync", drawLate); drawLate();
    const mySwitch = (title, help, get, set) => {                 // for this device: not one of the app's own options
      const row = el("label", "set"), w = el("span", "grow"), sw = el("span", "switch"), box = el("input");
      box.type = "checkbox"; box.setAttribute("role", "switch"); box.checked = get(); box.addEventListener("change", () => set(box.checked));
      w.append(el("b", "", title), el("span", "grey", help)); sw.append(box, el("i")); row.append(w, sw);
      return row;
    };
    const words = part("Words", keepUp, lookRow, lateRow, MD.switchRow("auto_words", "Find the words when a song plays", "They're saved with the song for good."), syncRow, MD.switchRow("auto_exact", "Time every word", "Once lyric sync is set up. The app listens to a song when you open its lyrics, and from then on each word lights up when it's really sung. Takes about 20 seconds, once for each song."),
      MD.switchRow("auto_sync", "Sync words to the singing by itself", "For songs whose words don't light up yet. Takes a few minutes each, in the background."));
    const acts = mySwitch("Show changes as they happen", "Songs fly to their new folders and names type themselves in, under Organize.", () => MD.kept("acts", "1") === "1", on => MD.keep("acts", on ? "1" : "0"));
    const launchRow = el("div", "set sync-set"), launchWords = el("span", "grow");
    launchWords.append(el("b", "", "What plays when it opens"), el("span", "grey", "It takes about three seconds. Click it or press a key to skip it. Off opens the app quickest."));
    launchRow.append(launchWords, launches()); MD.launchCards = launches;
    const app = part("Opening the app", MD.buttonRow("An icon on your desktop", "Double-click it to open Nightsung, with no browser needed.", "Add icon", ev => { const b = ev.currentTarget; wait(b, "Adding…", () => go("shortcut", {})).then(r => toast(r.message)); }));
    const anim = part("Animations", acts), launchPart = part("Launch animation", launchRow);
    const tempoPart = part("Tempo", MD.switchRow("auto_tempo", "Work out each song's tempo and key", "For the Tempo and Key columns under Songs, and for songs that mix well. It listens to a bit of each song while the app is otherwise quiet. Nothing is written into your music files."));
    const upd = MD.buttonRow("Version", "", "Check for updates", ev => {
      const u = (more() || {}).update || {}, b = ev.currentTarget;
      if (u.newer && !u.dev) wait(b, "Starting…", () => go("update/now", {})).then(r => r && r.message && toast(r.message));
      else go("update/check", {}).then(r => r && r.message && toast(r.message));
    });
    const updates = part("Updates", upd, MD.switchRow("auto_update", "Update by itself", "New versions download in the background and go in the next time you close Nightsung. Your music, settings and playlists are never touched."));
    rows.prepend(pcOnly(app), pcOnly(launchPart), pcOnly(updates)); rows.append(aiPart, words, pcOnly(tempoPart), anim);
    MD.choiceDraws.push(() => {
      const u = more() ? more().update : null, b = upd.querySelector("button");
      if (!u) return;
      const busy = ["checking", "fetching", "restarting"].includes(u.status);
      put(upd.querySelector(".grey"), "You have version " + u.now + (u.dev ? ", the copy the app is built from (it doesn't update itself)" : "") + ". " + (u.status === "checking" ? "Looking…" : u.told || ""));
      if (!b.querySelector(".spin")) b.textContent = u.newer && !u.dev ? (u.staged ? "Restart to update" : "Update now") : "Check for updates";
      b.disabled = busy;
    });
    MD.choiceDraws.push(o => {
      const p = ai.providers.find(x => x.id === o.ai), keys = (more() || { ai: { keys: [] } }).ai.keys || [], has = p && keys.includes(p.id);
      put(which.querySelector(".grey"), p && p.id === "claude" ? ai.plan === false ? "Claude Code isn't on this PC yet. Install it and sign in, then come back." : "Uses the subscription you're signed in to Claude Code with. No key needed." + GETS : SAYS + GETS);
      keyRow.hidden = !p || p.where !== "key"; addrRow.hidden = o.ai !== "other"; modelRow.hidden = test.hidden = !p;
      key.placeholder = has ? "Saved. Paste a new one to change it" : "Paste your key";
      if (document.activeElement !== model) model.value = o.ai_model || "";
      if (document.activeElement !== addr) addr.value = o.ai_address || "";
      const sy = more() ? more().sync : {};
      put(syncRow.querySelector(".grey"), sy.ready ? "Ready. " + (PHONE ? "Hold your finger on a song" : "Right-click a song") + ", then Edit." : sy.status === "setup" ? sy.step + " " + Math.round((sy.p || 0) * 100) + "%" : "Listens to the singing on this PC, so words light up in time. " + (PHONE ? "You set it up on the PC." : "About 840 MB."));
      syncRow.querySelector("button").hidden = !!sy.ready; syncRow.querySelector("button").disabled = sy.status === "setup";
    });
    MD.choiceDraws.forEach(f => f(options()));
  }

  // ==== Watching changes happen ============================================================
  let didN = null, acting = null;
  function drawDid() {
    const c = MD.state().cleanup, d = c && c.did;
    if (!d) return;
    if (didN === null) { didN = d.n; return; }
    if (d.n === didN) return;
    didN = d.n;
    if (d.rows && MD.kept("acts", "1") === "1" && !calm.matches && !document.hidden && body.dataset.page === "organize") act(d);
  }
  const bare = f => leaf(f).replace(/\.\w{2,4}$/, "");
  const pause = ms => new Promise(r => setTimeout(r, ms));
  /** One name turns into another, letter by letter. */
  function typeOver(node, from, to) {
    let same = 0;
    while (same < from.length && same < to.length && from[same] === to[same]) same++;
    const out = from.length - same, into = to.length - same;
    const t1 = Math.min(380, out * 16), t2 = Math.min(900, into * 34), started = performance.now();
    node.classList.add("typing");
    return new Promise(done => (function frame(t) {
      const k = t - started;
      if (k < t1) put(node, from.slice(0, from.length - Math.floor(out * k / t1)));
      else if (k < t1 + t2) put(node, to.slice(0, same + Math.ceil(into * (k - t1) / t2)));
      else { put(node, to); node.classList.remove("typing"); return done(); }
      requestAnimationFrame(frame);
    })(started));
  }
  function act(d) {
    if (acting) acting.end();
    const p = section("for-organize acts", d.back ? "Putting things back" : "Tidying up", right, right.firstChild);
    const grid = el("div", "live-grid"), tiles = el("div", "tiles"), cards = el("div", "cards"), pile = el("div", "pile"), extra = el("p", "more");
    const me = { over: false, end() { me.over = true; p.s.remove(); $("fly").querySelectorAll(".acted").forEach(x => x.remove()); if (acting === me) acting = null; } };
    acting = me;
    p.head.appendChild(MD.button("btn round", "cross", "Close", me.end));
    put(p.line, plural(d.total, "change") + (d.back ? " undone." : "."));
    const stage = el("div", "live"); pile.appendChild(tiles); grid.append(pile, cards); stage.append(grid, extra); p.s.appendChild(stage);
    const made = new Map();
    const card = (id, name, under, pic) => {
      if (!made.has(id) && made.size >= 8) id = "…";
      if (!made.has(id)) {
        const c = el("div", "card"), text = el("div"), em = el("em"), n = el("span", "", "0");
        text.append(el("b", "", id === "…" ? "Other folders" : name), el("small", "", id === "…" ? "" : under)); em.appendChild(n); c.append(icon(pic || "folder"), text, em);
        cards.appendChild(c); made.set(id, { c, n, count: 0 });
      }
      return made.get(id);
    };
    const jobs = d.rows.map(r => {
      const t = el("div", "tile"), b = el("b"), small = el("small");
      t.append(b, small);
      if (r.kind === "name") { put(b, bare(r.was)); put(small, "File name"); }
      else if (r.kind === "tags") { put(b, r.what[0][1] || "(blank)"); put(small, { title: "Title", artist: "Artist", album: "Album", year: "Date", genre: "Genre", albumartist: "Album artist", track: "Track" }[r.what[0][0]] || r.what[0][0]); }
      else if (r.kind === "move") { const to = r.now.split("/").slice(0, -1); if (/ \((Audio|Video)\)$/.test(to[to.length - 1] || "") && to.length > 1) to.pop(); const home = card(to.join("/"), to[to.length - 1] || "Music", to.slice(0, -1).join(" › ")); put(b, bare(r.was)); put(small, path(r.was)); r.home = home; }
      else if (r.kind === "bin") { r.home = card("bin", "Recycle Bin", "You can get them back", "bin"); put(b, bare(r.file)); put(small, path(r.file)); }
      else { put(b, bare(r.file)); put(small, r.why); }
      tiles.appendChild(t);
      MD.right(t, () => MD.fileItems(r.now && r.kind !== "tags" ? r.now : r.file || r.was));
      return [r, t, b];
    });
    cards.hidden = !made.size; grid.classList.toggle("one", !made.size);
    put(extra, d.total > d.rows.length ? "+ " + num(d.total - d.rows.length) + " more" : "");
    if (p.s.getBoundingClientRect().top < 0 || p.s.getBoundingClientRect().bottom > innerHeight) p.s.scrollIntoView({ block: "start", behavior: "smooth" });
    const flyTo = async ([r, t]) => {
      const from = t.getBoundingClientRect(), box = pile.getBoundingClientRect(), ghost = t.cloneNode(true);
      if (from.top < box.top - 10 || from.bottom > box.bottom + 30) t.scrollIntoView({ block: "nearest" });
      const a = t.getBoundingClientRect(), to = r.home.c.getBoundingClientRect();
      ghost.classList.add("acted");
      Object.assign(ghost.style, { left: a.left + "px", top: a.top + "px", width: a.width + "px", height: a.height + "px" });
      $("fly").appendChild(ghost); t.style.visibility = "hidden";
      const dx = to.left + to.width / 2 - a.left - a.width / 2, dy = to.top + to.height / 2 - a.top - a.height / 2, bin = r.kind === "bin", lift = Math.min(130, 30 + Math.hypot(dx, dy) * .25), steps = [];
      for (let i = 0; i <= 16; i++) { const k = i / 16, mid = Math.sin(Math.PI * k), sc = 1 - (bin ? .95 : .72) * Math.max(0, (k - .4) / .6);
        steps.push({ transform: `translate(${(dx * k).toFixed(1)}px,${(dy * k - lift * mid).toFixed(1)}px) rotate(${(mid * (bin ? 14 : 5) * Math.sign(dx || 1)).toFixed(1)}deg) scale(${sc.toFixed(3)})`, opacity: k < .85 ? 1 : (1 - k) / .15 }); }
      await ghost.animate(steps, { duration: 560, easing: "cubic-bezier(.45,.05,.4,1)" }).finished.catch(() => {});
      ghost.remove(); t.remove();
      if (me.over) return;
      r.home.count++; put(r.home.n, String(r.home.count));
      r.home.c.animate([{ transform: "none" }, { transform: "scale(1.06)" }, { transform: "none" }], { duration: 260, easing: "ease-out" });
    };
    (async () => {
      await pause(450);
      const gap = Math.max(50, Math.min(220, 5200 / jobs.length)), all = [];
      for (const job of jobs) {
        if (me.over) return;
        const [r, t, b] = job;
        t.classList.add("busy");
        all.push((async () => {
          if (r.kind === "name") await typeOver(b, bare(r.was), bare(r.now));
          else if (r.kind === "tags") { for (const [, was, now] of r.what.slice(0, 1)) await typeOver(b, was, now || "(blank)"); }
          else if (r.kind === "stuck") { t.classList.add("bad"); await t.animate([0, -6, 6, -5, 5, -3, 0].map(x => ({ transform: `translateX(${x}px)` })), { duration: 380 }).finished.catch(() => {}); }
          else await flyTo(job);
          t.classList.remove("busy");
          if (r.kind === "name" || r.kind === "tags") t.classList.add("settled");
        })());
        await pause(gap);
      }
      await Promise.all(all);
      if (me.over) return;
      const stuck = d.rows.filter(r => r.kind === "stuck").length;
      put(p.title, d.back ? "Put back" : "Done"); put(p.line, plural(d.total - stuck, "change") + (d.back ? " undone" : " made") + (stuck ? ". " + stuck + (stuck === 1 ? " needs" : " need") + " a look." : d.rows.every(r => r.kind === "bin") ? ". You can get it back from the Recycle Bin." : d.back ? "." : ". You can undo it under Clean up."));
      if (!stuck) { await pause(7000); if (!me.over && !p.s.matches(":hover")) { await p.s.animate([{ opacity: 1 }, { opacity: 0, transform: "translateY(-8px)" }], { duration: 250 }).finished.catch(() => {}); me.end(); } }
    })();
  }

  // ==== Keeping up with the app ============================================================
  let syncTold = null, exactN = null;
  function draw() {
    const st = MD.state(), m = more();
    if (!m) return;
    const page = body.dataset.page, part = body.dataset.part;
    buildSettings();
    drawDid();
    if (videoSheet) videoSheet.draw();
    if (likeSheet) likeSheet.draw();
    if (exactN === null) exactN = m.exact.n;
    else if (exactN !== m.exact.n) { exactN = m.exact.n; if (m.exact.told) toast(m.exact.told); if (lib.now() && m.exact.done.includes(lib.now().file)) lib.placed(); }
    if (syncTold === null) syncTold = m.sync.n;
    else if (syncTold !== m.sync.n) { syncTold = m.sync.n; if (m.sync.told) toast(m.sync.told); if (lib.now() && (m.sync.file === lib.now().file || !m.sync.file)) lib.again(); }
    if (page === "health") { drawDownloads(); health(); }
    if (page === "ask") { drawAsk(); drawLists(); if (!lib.ready()) lib.load(); }
    second.hidden = !m.ai.on || !(st.match.counts && st.match.counts.ask && st.match.status === "done");
    copyLists.hidden = !(st.match.status === "done" && st.match.counts && st.match.counts.both);
    helpers.hidden = second.hidden && copyLists.hidden;
    if (page !== "organize") return;
    if (!lib.ready()) lib.load();
    if (part === "gaps") drawSweep(m.sweep);
    if (part === "twins") { twLoad(); }
    if (part === "folders") drawFolders(m.checkup);
    if (part === "smart") drawSmart();
    if (part === "lost") drawLost(m.lost);
  }
  MD.kit = { btn, label, wait, field, pick, sheet, busyBar, typed, listen, hearLink, hearFile, review, section, go, more, newer, leaf, path, songsWord, main, right, calm, optionRow, health: () => health(true), healthBox, scanIf };
  MD.extra = { runTool, showTool: id => { goTo("organize", "smart"); if (sTool !== id) show(id); else sBox.scrollIntoView({ block: "nearest" }); }, edit, swap, swapFailed, videos, like, details, move, toMixes, saveList, playFile, folder, mixes, fromNames, wordTools };
  MD.draws.push(draw);
  document.addEventListener("md-page", () => { if (body.dataset.page === "organize" && body.dataset.part === "lost" && served && !$("artistNames").children.length) post("/api/catalog/artists").then(r => $("artistNames").replaceChildren(...r.names.map(n => { const o = el("option"); o.value = n; return o; }))).catch(() => {}); draw(); });
  drawAsk();
  if (!served) { P.s.hidden = true; helpers.hidden = true; fBar.hidden = sBar.hidden = uBar.hidden = wMeter.hidden = wStop.hidden = wNew.hidden = uStop.hidden = true; [fErr, sErr, uErr, wErr].forEach(x => { x.hidden = true; }); twNone.textContent = "Duplicates show up here when the app is running."; twTools.hidden = true; [uOutBox, wBox, uBox, fBox].forEach(x => { x.hidden = true; }); healthBox.appendChild(el("p", "empty grey", "Your library's health shows up here when the app is running.")); aTip.hidden = true; }
})();
