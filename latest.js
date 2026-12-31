// Overnight mode, stuck songs, To review, file types, playlists that build themselves, the backup,
// your phone and your music story. more.js and newer.js hand over their helpers as window.MD.kit.
(function () {
  "use strict";
  const MD = window.MD, K = MD && MD.kit;
  if (!K) return;
  const { $, el, icon, put, plural, num, clock, size, toast, lost, sure, ask, goTo, served, smallButton, songText, options } = MD;
  const { btn, label, wait, field, pick, sheet, busyBar, listen, hearFile, section, go, more, leaf, songsWord, main, right } = K;
  const body = document.body, st = () => MD.state() || {}, lib = MD.lib;
  const on = () => !!(more() && more().v >= 4);
  if (!served) body.classList.remove("notlatest");
  const draws = [], here = (page, part) => body.dataset.page === page && (!part || body.dataset.part === part);
  const line = (cls, text) => el("p", "grey " + (cls || ""), text || "");
  const dots = (...x) => x.filter(Boolean).join(" · "), where = f => f.replace(/^\*/, "").split("/").join(" › ");
  const said = r => { if (r && r.message) toast(r.message); return r; };
  const call = (what, data, b, words) => (b ? wait(b, words || "One moment…", () => go(what, data || {})) : go(what, data || {}).catch(() => { lost(); return { ok: false }; })).then(said);
  const moment = t => new Date(t * 1000).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
  /** A tick box with words beside it. */
  function tick(words, checked, run) {
    const l = el("label", "tick"), t = el("input");
    t.type = "checkbox"; t.checked = !!checked; l.append(t, el("span", "", words));
    if (run) t.addEventListener("change", () => run(t.checked));
    return [l, t];
  }
  /** When the change that's being made is finished. */
  const settled = () => new Promise(done => { let n = 0; const t = setInterval(() => { const c = st().cleanup; if (++n > 4 && (!c || c.status !== "running") || n > 4000) { clearInterval(t); done(); } }, 150); });

  // ==== Right-click on any song =============================================================
  MD.menuExtras = files => {
    if (!on() || !files.length) return [];
    const f = files[0], one = files.length === 1, later = new Set(more().later || []), all = files.every(x => later.has(x));
    return [
      { icon: "look", words: one ? "What is this?" : "What are these?", run: () => identify(files) },
      one && !/\.mp3$/i.test(f) && { icon: "copy", words: "Is there an MP3 of this?", run: () => other(f) },
      all ? { icon: "check", words: "Done reviewing", run: () => call("later/done", { files }) } : { icon: "clock", words: "Review later", run: () => call("later/add", { files }) }
    ].filter(Boolean);
  };
  const identify = files => MD.extra.runTool("listen", files);

  // ==== Overnight mode ======================================================================
  const nightHome = right.querySelector(".part-smart");
  const O = section("for-organize part-smart is-latest", "Overnight mode", right, nightHome);
  put(O.line, "Does the slow jobs while you sleep, and keeps this PC awake until they're done. Leave the app open and the charger plugged in.");
  const oGo = btn("Start", () => call("night/start", picked(), oGo, "Starting…"), { main: true, icon: "moon" }), oStop = btn("Stop", () => call("night/stop", {}, oStop, "Stopping…"));
  const oList = el("div", "jobs"), oBar = el("div", "live prog"), oWords = el("span", "grow"), oMeter = busyBar(), oRep = el("div", "nightly"), oMore = el("details", "jobpick");
  O.head.append(oGo, oStop);
  { const top = el("div", "pace-top"); top.append(oWords); oBar.append(top, oMeter); const sum = el("summary", "", "Choose the jobs"); sum.append(icon("chev", "turn")); oMore.append(sum, oList); }
  O.s.append(oRep, oBar, oMore);
  const oTicks = {}, oBatch = pick([10, 25, 50, 100].map(n => [n, "Next " + n]), 50, "How many songs a night"), [oFillRow, oFill] = tick("Fill in the genres it's sure of. You can undo that.", true, () => save());
  oBatch.addEventListener("change", () => save());
  const picked = () => ({ jobs: Object.keys(oTicks).length ? Object.keys(oTicks).filter(k => oTicks[k].checked) : undefined, batch: +oBatch.value, fill: oFill.checked });
  const save = () => go("night/choose", picked()).catch(lost);
  let oLoaded = "";
  function loadNight() {
    const sign = String(more().smart.can_listen) + (more().backup.to || "") + (st().match && st().match.run) + "|" + more().night.busy;
    if (sign === oLoaded) return;
    oLoaded = sign;
    go("night", {}).then(r => {
      oBatch.value = String(r.state.batch); oFill.checked = r.state.fill;
      oList.replaceChildren(...r.rows.map(j => {
        const row = el("div", "job"), [l, t] = tick("", j.on && !j.why, save), words = l.lastChild;
        words.append(el("b", "", j.id === "get" && r.left ? j.name + " (" + num(r.left) + " left)" : j.name), el("span", "grey", j.why || j.help));
        t.disabled = !!j.why; oTicks[j.id] = t; row.append(l);
        if (j.id === "get" && !j.why) row.append(oBatch);
        return row;
      }), oFillRow);
    }).catch(() => { oLoaded = ""; });
  }
  draws.push(m => {
    const n = m.night, s = m.smart, name = { [n.job]: n.name || "Working", get: "Adding songs to the queue", genres: "Looking up genres", words: "Finding lyrics", wrong: "Checking for wrong versions", review: "Going through the Review folder", detective: "Naming songs", check: "Checking titles", listen: "Listening to songs", art: "Finding covers", backup: "Backing up", tidy: "Removing empty folders" };
    if (!here("organize", "smart")) return;
    loadNight();
    oGo.hidden = n.busy; oStop.hidden = !n.busy; oMore.hidden = n.busy; oBar.hidden = !n.busy;
    if (n.busy) {
      const b = m.backup, smart = s.status === "running";
      put(oWords, n.stopping ? "Stopping…" : n.job ? name[n.job] + (n.job === "backup" ? ". " + b.step : smart ? ": " + s.step + (s.total ? " " + num(s.done) + " of " + num(s.total) : "") : "…") : "Waiting for the downloads to finish…");
      const total = n.job === "backup" ? b.total : smart ? s.total : 0, done = n.job === "backup" ? b.done : s.done;
      oMeter.classList.toggle("unknown", !total); oMeter.firstChild.style.transform = total ? "scaleX(" + Math.min(1, done / total) + ")" : "";
    }
    const rep = n.report || {}, told = JSON.stringify([rep, n.busy]);
    if (oRep.dataset.told === told) return;
    oRep.dataset.told = told;
    oRep.hidden = !(rep.rows || []).length;
    if (oRep.hidden) return;
    const ul = el("ul", "songs big");
    rep.rows.forEach(x => {
      const li = el("li"), t = el("div", "grow"), b = el("span", "badge"); b.appendChild(icon(x.ok ? "check" : "alert")); t.append(el("b", "", x.name), el("span", "grey", x.said)); li.append(b, t);
      if (!n.busy && /^(genres|wrong|review|detective|check|listen|art)$/.test(x.id) && (m.smart.tools[x.id] || {}).rows) li.append(btn("See them", () => MD.extra.showTool(x.id)));
      ul.appendChild(li);
    });
    const head = el("div", "acts"); head.append(el("h3", "grow", n.busy ? "So far tonight" : rep.stopped ? "You stopped it. Here's what got done" : rep.end ? "Finished " + moment(rep.end) : "It was cut short. Here's what got done"));
    if (!n.busy) head.append(btn("Hide", () => go("night/seen", {}).catch(lost)));
    oRep.replaceChildren(head, ul);
  });

  // ==== Stuck songs =========================================================================
  const X = section("for-download is-latest", "Stuck songs", $("heldBox").parentNode, $("heldBox").nextSibling);
  X.s.hidden = true;
  put(X.line, "These were downloaded, but never reached their folder");
  const xFile = btn("", () => fileStuck(), { main: true }), xBin = btn("Recycle Bin", () => binStuck()), xAgain = btn("Download again", () => call("stuck/again", { ids: [...xPick] }, xAgain, "Adding…")), xTools = el("div", "tools"), xList = el("ul", "songs big");
  xTools.append(xFile, xAgain, xBin); X.s.append(xTools, xList);
  let xRows = [], xPick = new Set(), xEdits = {}, xSign = null, xBusy = false, xAfter = false;
  function stuck(again) {
    const s = st(), idle = !(s.queue || []).some(q => q.status === "downloading"), sign = (s.cleanup || {}).run + "|" + idle + "|" + (s.save_folder || "");
    if (xBusy || !again && sign === xSign || (s.cleanup || {}).status === "running") return;
    xSign = sign; xBusy = true;
    go("stuck", { edits: xEdits }).then(r => {
      const old = new Set(xRows.map(x => x.id));
      xRows = (r.rows || []).concat((r.unfinished || []).map(u => Object.assign(u, { half: true })));
      xRows.forEach(x => { if (!old.has(x.id) && x.to) xPick.add(x.id); });
      xPick = new Set([...xPick].filter(i => xRows.some(x => x.id === i)));
      drawStuck();
    }).catch(() => { xSign = null; }).then(() => { xBusy = false; });
  }
  X.s.id = "stuckBox";
  MD.stuck = () => xRows.length;                  // how many wait there, for the Download page's list
  function drawStuck() {
    X.s.hidden = !xRows.length;
    if (MD.redraw) MD.redraw();
    const paint = () => {
      const p = xRows.filter(x => xPick.has(x.id)), can = p.filter(x => x.to).length, again = p.filter(x => x.half && x.song && !x.have).length;
      put(xFile, can ? "File " + songsWord(can) : "File them"); xFile.disabled = !can; xAgain.hidden = !xRows.some(x => x.half && x.song && !x.have); xAgain.disabled = !again; xBin.disabled = !p.length;
    };
    xList.replaceChildren(...xRows.map(x => {
      const li = el("li"), [l, t] = tick("", xPick.has(x.id), y => { y ? xPick.add(x.id) : xPick.delete(x.id); paint(); }), text = el("div", "grow"), acts = el("div", "acts");
      t.setAttribute("aria-label", "Select " + x.title);
      text.append(el("b", "", dots(x.title || leaf(x.id), x.artist)));
      text.append(el("span", "grey", x.half ? x.have ? "Half-finished, and you have this song already." : x.song ? "It never finished downloading. It can be downloaded again." : "It never finished downloading." : [x.why, x.to ? "Goes to " + where(x.to) : ""].filter(Boolean).join(" ")));
      const edit = { icon: "pen", words: "Change its name…", run: () => editStuck(x) };
      if (!x.half) acts.append(listen(hearFile(x.file)), MD.button("btn round", "pen", edit.words, edit.run));
      li.append(l, text, acts);
      MD.right(li, () => [!x.half && edit, ...MD.fileItems(x.id)].filter(Boolean));
      return li;
    }));
    paint();
  }
  function editStuck(x) {
    const sh = sheet("Change its name", leaf(x.id)), form = el("div", "form"), [l1, title] = field("Title", x.title), [l2, artist] = field("Artist", x.artist), [l3, album] = field("Album or EP", x.album);
    form.append(l1, l2, l3); sh.inside.append(form);
    const ok = btn("OK", () => { xEdits[x.id] = { title: title.value.trim(), artist: artist.value.trim(), album: album.value.trim() }; xPick.add(x.id); sh.close(); stuck(true); }, { main: true });
    sh.foot(btn("Cancel", sh.close), ok); title.focus();
  }
  function fileStuck() {
    wait(xFile, "Filing…", () => go("stuck/file", { ids: [...xPick], edits: xEdits }).then(r => r.ok ? settled().then(() => r) : r)).then(r => { if (!r.ok) return toast(r.message); toast("Filed. You can undo it under Clean up."); xSign = null; stuck(); });
  }
  function binStuck() {
    sure("Move " + songsWord(xPick.size) + " to the Recycle Bin?", "You can get them back from there.", "Move to Recycle Bin").then(y => y && call("stuck/bin", { ids: [...xPick] }, xBin).then(() => stuck(true)));
  }
  draws.push(() => { if (here("download")) stuck(); });

  // ==== To review ===========================================================================
  const V = section("for-organize part-later is-latest", "To review", right);
  put(V.line, "Songs you put aside to look at later. " + (window.ON_PHONE ? "Hold your finger on any song" : "Right-click any song") + " and choose Review later.");
  const vList = el("ul", "songs big"), vNone = el("p", "empty grey", "Nothing to review."), vDone = btn("Clear list", () => sure("Clear the list?", "No files are deleted or moved.", "Clear list").then(y => y && call("later/done", { files: (more().later || []) })));
  V.head.append(vDone); V.s.append(vNone, vList);
  let vSign = null;
  draws.push(m => {
    const list = m.later || [], c = $("laterCount");
    c.hidden = !list.length; put(c, num(list.length)); vDone.hidden = !list.length; vNone.hidden = list.length > 0;
    if (!here("organize", "later")) return;
    const sign = JSON.stringify(list) + (st().library && st().library.run);
    if (sign === vSign) return;
    vSign = sign;
    if (!list.length) return vList.replaceChildren();
    go("later/list", {}).then(r => vList.replaceChildren(...r.rows.map(x => {
      const li = el("li"), text = el("div", "grow"), acts = el("div", "acts"), song = lib.find(x.file);
      text.append(el("b", "", dots(x.title, x.artist)), el("span", "grey", x.here ? where(x.file) : "It isn't there any more."));
      if (x.why) text.append(el("span", "grey later-why", x.why));
      if (x.here) acts.append(listen(hearFile(x.file)), btn("Look it up", () => MD.webSheet(x.file), { icon: "look" }), btn("What is it?", () => identify([x.file])));
      if (x.here && song) acts.append(MD.button("btn round", "pen", "Edit", () => MD.extra.edit(song)));
      acts.append(btn("Keep", () => call("later/done", { files: [x.file] }), { main: true }));
      if (x.here && song && !(song.flags & 4)) acts.append(MD.button("btn round", "bin", "Move to Recycle Bin", () => lib.toBin([song])));
      li.append(text, acts); MD.right(li, () => MD.fileItems(x.file)); return li;
    }))).catch(() => { vSign = null; });
  });

  // ==== MP3 or MPEG-4? ======================================================================
  const Y = section("for-organize part-twins is-latest", "MP3 or MPEG-4?", right);
  put(Y.line, "Finds songs you have both as an MPEG-4 file (M4A, MP4) and as an MP3 or WAV");
  const yGo = btn("Check", () => check(), { main: true, icon: "look" }), yBox = el("div", "piled");
  Y.head.append(yGo); Y.s.append(yBox);
  let yPick = new Map();
  function check() {
    return wait(yGo, "Checking…", () => go("types", {})).then(r => { if (!r.ok) return toast(r.message); put(yGo, "Check again"); yPick = new Map(); types(r); });
  }
  const copyRow = (s, extra) => { const d = el("div", "grow"); d.append(el("b", "", s.title + (s.artist ? " by " + s.artist : "")), el("span", "grey", dots(s.type, s.seconds ? clock(s.seconds) : "", s.kbps ? s.kbps + " kbps" : "", s.size ? size(s.size) : "", extra || "")), el("span", "grey", where(s.file))); return d; };
  function types(r) {
    const out = [], sums = el("div", "sums"), chunk = (title, under, open, rows) => { const d = el("details", "group"), top = el("summary"), w = el("span", "grow"), ul = el("ul", "songs big"); w.append(el("b", "", title), el("span", "grey", under)); top.append(w, el("span", "chip", num(rows.length)), icon("chev", "turn")); const inn = el("div", "in"); inn.append(ul); d.append(top, inn); d.open = open; const fill = () => { if (d.open && !ul.children.length) ul.append(...rows.map(x => x())); }; d.addEventListener("toggle", fill); fill(); return [d, inn]; };
    r.counts.forEach(([k, n]) => { const d = el("div"); d.append(el("b", "", num(n)), el("span", "grey", k === "M4A" ? "M4A (MPEG-4)" : k)); sums.appendChild(d); });
    out.push(sums);
    if (r.pairs.length) {
      const bin = btn("", () => sure("Move " + songsWord(yPick.size) + " to the Recycle Bin?", "The copy you chose of each song stays.", "Move to Recycle Bin").then(y => y && wait(bin, "Moving…", () => binCopies([...yPick.values()].flat())).then(x => { toast(x.message); check(); })), { main: true });
      const paint = () => { const n = [...yPick.values()].flat().length; put(bin, n ? "Move " + num(n) + " to the Recycle Bin" : "Tick the ones to remove"); bin.disabled = !n; };
      const [d, inn] = chunk("You have both", "The MP3 stays, unless you choose the other one.", true, r.pairs.map(g => () => {
        const li = el("li", "both"), box = el("div", "grow");
        g.songs.forEach(s => {
          const row = el("div", "copy"), t = el("input"), l = el("label", "tick");
          t.type = "checkbox"; t.setAttribute("aria-label", "Remove " + leaf(s.file)); t.dataset.file = s.file;
          t.addEventListener("change", () => {
            const off = [...box.querySelectorAll("input:checked")].map(i => i.dataset.file);
            if (off.length === g.songs.length) { t.checked = false; return toast("One copy stays."); }
            off.length ? yPick.set(g.id, off) : yPick.delete(g.id); paint();
          });
          l.append(t, el("span", "", "Remove")); row.append(copyRow(s), el("span", "chip " + (s.type === "MP3" ? "" : "quiet"), s.type), listen(hearFile(s.file), true), l);
          MD.right(row, () => MD.fileItems(s.file)); box.append(row);
        });
        if (g.why) box.append(el("p", "why", g.why));
        li.append(box); return li;
      }));
      const tools = el("div", "tools"); tools.append(btn("Tick every MPEG-4 copy", () => { r.pairs.forEach(g => { if (!g.why) { const off = g.songs.filter(s => /^(M4A|MP4)$/.test(s.type) && s.file !== g.keep).map(s => s.file); if (off.length) yPick.set(g.id, off); } }); inn.querySelectorAll("input").forEach(i => { i.checked = [...yPick.values()].flat().includes(i.dataset.file); }); paint(); }), bin);
      inn.prepend(tools); paint(); out.push(d);
      if (r.pairs_total > r.pairs.length) inn.append(line("more", "And " + num(r.pairs_total - r.pairs.length) + " more. Do these first."));
    } else out.push(line("note", "You don't have any song as both MPEG-4 and MP3 or WAV."));
    const video = v => () => { const li = el("li"), t = el("div", "grow"); t.append(el("b", "", dots(v.title, v.artist)), el("span", "grey", where(v.file))); li.append(t, listen(hearFile(v.file))); if (!v.song) li.append(btn("Get the song", () => MD.newer.look(dots(v.title, v.artist).replace(" · ", " ")))); MD.right(li, () => MD.fileItems(v.file)); return li; };
    const alone = r.videos.filter(v => !v.song), mated = r.videos.filter(v => v.song);
    if (alone.length) out.push(chunk("Only a video", "MP4 videos you don't seem to have the song of.", false, alone.map(video))[0]);
    if (mated.length) out.push(chunk("A video and the song", "Nothing to do: these are music videos of songs you have.", false, mated.map(video))[0]);
    if (r.odd.length) out.push(chunk("Other kinds of file", "Not MP3, MP4 or WAV.", false, r.odd.map(s => () => { const li = el("li"); li.append(copyRow(s), listen(hearFile(s.file)), btn("Find an MP3", () => swapIt(s.file))); MD.right(li, () => MD.fileItems(s.file)); return li; }))[0]);
    yBox.replaceChildren(...out);
  }
  const swapIt = f => { const s = lib.find(f); s ? MD.extra.swap(s) : toast("That song isn't in your library any more."); };
  const binCopies = files => MD.post("/api/song/bin", { files });
  /** One song: is there an MP3 of it? */
  function other(f) {
    const sh = sheet("Is there an MP3 of this?", leaf(f)), bar = busyBar();
    sh.inside.append(bar);
    go("types/of", { file: f }).then(r => {
      bar.remove();
      if (!r.ok) return sh.say(r.message, true);
      const song = lib.find(f), free = song && !(song.flags & 4), ul = el("ul", "songs big"), rows = r.rows;
      sh.inside.append(line("", !rows.length ? (r.video ? "This is a video. You don't have the song on its own." : "No. This is the only copy you have.") : r.mp3 ? "Yes, you have it as an MP3 too." : "No MP3, but you have another copy."));
      rows.forEach(s => { const li = el("li"), far = r.seconds && s.seconds && Math.abs(s.seconds - r.seconds) > 10; li.append(copyRow(s, far ? "a different length" : ""), listen(hearFile(s.file), true)); ul.append(li); });
      sh.inside.append(ul);
      const b = [btn("Close", sh.close)];
      if (!rows.length) b.push(r.video ? btn("Get the song", () => { sh.close(); MD.newer.look((r.title + " " + r.artist).trim()); }, { main: true }) : btn("Find an MP3 online", () => { sh.close(); swapIt(f); }, { main: true }));
      else if (free) b.push(btn("Remove this " + r.type, () => sure("Move this " + r.type + " to the Recycle Bin?", "The other copy stays.", "Move to Recycle Bin").then(y => y && binCopies([f]).then(x => { sh.close(); toast(x.message); })), { main: true }));
      sh.foot(...b);
    }).catch(() => { sh.close(); lost(); });
  }

  // ==== Music videos and folders ============================================================
  const Z = section("for-organize part-folders is-latest", "Music videos and loose songs", right);
  put(Z.line, "Puts each one with its artist: Singles, EPs or Albums, then the release, then Video or Audio.");
  const zGo = btn("Look", () => look(), { main: true, icon: "look" }), zBox = el("div"), zRows = el("section", "choices");
  Z.head.append(zGo);
  zRows.append(MD.switchRow("empty_folders", "Remove empty folders", "After songs are sorted, and once a day. Never inside Unreleased."), MD.switchRow("type_folders", "Singles, EPs and Albums for every artist", "Makes the three folders if they aren't there."),
    (() => { const r = MD.buttonRow("Do it now", "", "Remove empty folders", () => call("tidy/empty", {})), a = el("div", "acts"); r.append(a); a.append(r.querySelector("button"), btn("Make the folders", () => call("tidy/types", {}))); return r; })());
  Z.s.append(zBox, zRows);
  function look() {
    return wait(zGo, "Looking…", () => go("stray", {})).then(r => {
      if (!r.ok) return toast(r.message);
      if (!r.rows.length) return zBox.replaceChildren(line("empty", "Everything is with its artist."));
      const pickd = new Set(r.rows.filter(x => x.tick && x.to).map(x => x.id)), ul = el("ul", "songs big"), tools = el("div", "tools"), boxes = new Map();
      const mv = btn("", () => wait(mv, "Moving…", () => go("stray/fix", { ids: [...pickd] }).then(a => a.ok ? settled().then(() => a) : a)).then(a => { toast(a.ok ? "Moved. You can undo it under Clean up." : a.message); if (a.ok) look(); }), { main: true });
      const [all, every] = tick("Select all", false, y => { r.rows.forEach(x => { if (x.to) y ? pickd.add(x.id) : pickd.delete(x.id); }); paint(); });
      const paint = () => { boxes.forEach((t, id) => { t.checked = pickd.has(id); }); put(mv, pickd.size ? "Move " + num(pickd.size) : "Move"); mv.disabled = !pickd.size; every.checked = pickd.size === r.rows.filter(x => x.to).length; };
      tools.append(all, mv);
      r.rows.forEach(x => {
        const li = el("li"), t = el("div", "grow");
        if (x.to) { const [l, b] = tick("", false, y => { y ? pickd.add(x.id) : pickd.delete(x.id); paint(); }); b.setAttribute("aria-label", "Move " + leaf(x.file)); boxes.set(x.id, b); li.append(l); }
        t.append(el("div", "grey", where(x.file)), el("b", "", x.to ? where(x.to) : "Not sure"), x.why ? el("span", "grey", x.why) : "");
        li.append(t, listen(hearFile(x.file)));
        if (!x.to) li.append(btn("What is it?", () => identify([x.file])));
        MD.right(li, () => MD.fileItems(x.file)); ul.append(li);
      });
      const good = r.rows.filter(x => x.to), lost_ = r.rows.length - good.length;
      tools.hidden = !good.length;
      zBox.replaceChildren(line("note", !good.length ? "I can't tell who " + (lost_ === 1 ? "this one is" : "these are") + " by." : plural(good.filter(x => x.kind === "video").length, "video") + " and " + songsWord(good.filter(x => x.kind === "song").length) + " could be in a better place. Nothing moves until you say so."), tools, ul); paint();
    });
  }

  // ==== The rest of your Spotify songs ======================================================
  const B = section("for-organize part-match is-latest", "Get the rest, a few at a time", right, $("match").nextSibling);
  const bN = pick([10, 25, 50, 100].map(n => [n, n + " songs"]), 25, "How many songs"), bGo = btn("Download", () => call("batch/get", { n: +bN.value }, bGo, "Adding…").then(() => { bSign = null; }), { main: true, icon: "down" }), bList = el("div"), bTools = el("div", "tools");
  bTools.append(bN, bGo); B.s.append(bTools, bList); bN.addEventListener("change", () => { bSign = null; batch(); });
  let bSign = null;
  function batch() {
    const s = st(), sign = (s.match || {}).run + "|" + JSON.stringify((s.match || {}).counts) + "|" + (s.queue || []).length + "|" + bN.value;
    if (sign === bSign) return;
    bSign = sign;
    go("batch", { n: +bN.value }).then(r => {
      B.s.hidden = !r.left;
      put(B.line, songsWord(r.left) + " to go" + (r.failed ? ", not counting " + num(r.failed) + " that couldn't be found" : "") + ". The artists you like most come first.");
      bGo.disabled = !r.songs.length; label(bGo, r.songs.length ? "Download " + songsWord(r.songs.length) : "They're in the queue", "down");
      const d = el("details", "said"), ul = el("ul", "songs"); d.append(el("summary", "grey", "See which ones: " + r.artists.map(a => a.name + " (" + a.n + ")").join(", ")), ul);
      r.songs.forEach(x => { const li = el("li"); songText(li, x.title, x.artist); ul.append(li); });
      bList.replaceChildren(...(r.songs.length ? [d] : []));
    }).catch(() => { bSign = null; });
  }
  B.s.hidden = true;
  draws.push(() => { if (here("organize", "match")) batch(); });

  // ==== What is this? ======================================================================
  const twoSwitches = () => { const p = el("div", "choices"); p.append(MD.switchRow("hear_words", "Listen to the words too", "When the sound isn't enough: writes down some of the singing on this PC and looks it up. 1 to 2 minutes a song."),
    MD.switchRow("watch_videos", "Let Claude look at videos", "Sends a few still pictures of a video nobody can name. It reads titles and credits, and never names people by their face.")); return p; };
  MD.listenMore = (box, r) => {
    if (!on()) return;
    const u = r.unsure || [];
    if (u.length) {
      const d = el("details", "said"), ul = el("ul", "songs big"); d.append(el("summary", "grey", "Not sure (" + num(u.length) + "). These stay as they are"), ul);
      u.forEach(x => { const li = el("li"); songText(li, x.title || leaf(x.file), where(x.file), x.seconds ? clock(x.seconds) : ""); li.append(listen(hearFile(x.file)), btn("Try again", () => identify([x.file]))); MD.right(li, () => MD.fileItems(x.file)); ul.append(li); });
      box.append(d);
    }
    const p = twoSwitches(); box.append(p); MD.choiceDraws.slice(-2).forEach(f => f(options()));
  };

  // ==== Playlists that build themselves =====================================================
  const L = section("for-ask wide-page is-latest", "Playlists that build themselves", main), lList = el("ul", "songs big"), lNote = line("note");
  put(L.line, "They change by themselves every day. Any music player can open them.");
  L.head.append(btn("Make your own", () => ownList())); L.s.append(lList, lNote);
  let lChoices = [], lSign = null;
  function lists() {
    const sign = JSON.stringify(((st().library || {}).lists || []).map(x => [x.id, x.songs])) + (st().library || {}).run;
    if (sign === lSign) return;
    lSign = sign;
    go("selflists", {}).then(r => {
      lChoices = r.choices;
      lList.replaceChildren(...r.rows.map(x => {
        const li = el("li"), t = el("div", "grow"), sw = el("label", "switch"), box = el("input"); box.type = "checkbox"; box.checked = x.on; box.setAttribute("role", "switch"); box.setAttribute("aria-label", x.name);
        t.append(el("b", "", x.name), el("span", "grey", x.help + (x.on ? " " + songsWord(x.songs) + " today." : "")));
        box.addEventListener("change", () => { box.disabled = true; go(box.checked ? "selflists/on" : "selflists/off", { id: x.id }).then(a => { if (a.message) toast(a.message); lSign = null; lists(); }).catch(lost); });
        sw.append(box, el("i")); li.append(t);
        if (x.mine) li.append(MD.button("btn round", "bin", "Remove", () => sure("Remove “" + x.name + "”?", "The playlist stays; it just stops changing.", "Remove").then(y => y && call("selflists/remove", { id: x.id }).then(() => { lSign = null; lists(); }))));
        li.append(sw); return li;
      }));
      const share = r.songs ? r.moods / r.songs : 1; lNote.hidden = share > .5;
      put(lNote, "Late night, Gym and Feel good go by a song's mood, and I know that for " + num(r.moods) + " of " + songsWord(r.songs) + " so far. Run Moods and genres in Smart sort to do the rest.");
    }).catch(() => { lSign = null; });
  }
  function ownList() {
    const sh = sheet("Make your own", "Songs that fit everything you choose, new ones every day."), form = el("div", "form"), [l1, name] = field("Name", ""), [l2, genre] = field("Genre", "", { hint: "Any" }), moods = el("div", "chips"), chosen = new Set();
    lChoices.forEach(m => { const b = btn(m, () => { chosen.has(m) ? chosen.delete(m) : chosen.add(m); b.setAttribute("aria-pressed", chosen.has(m)); }); b.setAttribute("aria-pressed", "false"); moods.append(b); });
    const [l3, un] = tick("Only songs I haven't heard for two months", false);
    form.append(l1, l2, l3); sh.inside.append(form, el("h3", "", "Mood"), moods);
    const ok = btn("Make it", () => wait(ok, "Making it…", () => go("selflists/add", { name: name.value, genre: genre.value, moods: [...chosen], unheard: un.checked })).then(r => { if (!r.ok) return sh.say(r.message, true); sh.close(); toast(r.message); lSign = null; lists(); }), { main: true });
    sh.foot(btn("Cancel", sh.close), ok); name.focus();
  }
  draws.push(() => { if (here("ask")) lists(); });

  // ==== Your music story ====================================================================
  const M = section("for-health wide-page is-latest", "Your music story", main), mBox = el("div"), mPick = el("select");
  M.head.append(mPick); M.s.append(mBox); mPick.setAttribute("aria-label", "Month");
  const monthName = k => new Date(k + "-15T12:00").toLocaleDateString(undefined, { month: "long", year: "numeric" });
  let mSign = null;
  function story() {
    go("story", { month: mPick.value }).then(r => {
      mPick.hidden = r.months.length < 2;
      mPick.replaceChildren(...r.months.map(k => { const o = el("option", "", monthName(k)); o.value = k; return o; })); mPick.value = r.month;
      put(M.line, monthName(r.month));
      if (!r.plays) return mBox.replaceChildren(line("empty", "Play some songs and your top artists and songs show up here. I've only just started counting, so older listening isn't in it."));
      const sums = el("div", "sums"), hour = r.hours.indexOf(Math.max(...r.hours)), time = new Date(2020, 0, 1, hour).toLocaleTimeString(undefined, { hour: "numeric" });
      [["Songs played", num(r.plays)], ["Time listening", r.minutes < 60 ? plural(r.minutes, "minute") : plural(Math.round(r.minutes / 60), "hour")], ["Different songs", num(r.different)], ["You listen most around", time]].forEach(([k, v]) => { const d = el("div"); d.append(el("b", "", v), el("span", "grey", k)); sums.append(d); });
      const grid = el("div", "charts"), chart = (title, rows) => { const c = el("div", "chart"), ol = el("ol", "songs big tops"); c.append(el("h3", "", title)); rows.forEach(x => ol.append(x)); c.append(ol); return c; };
      const bars = el("div", "chart"), plot = el("div", "bars"), most = Math.max(1, ...r.days);
      r.days.forEach((n, i) => { const c = el("div", "bar-col"), b = el("i"); b.style.height = Math.max(n ? 4 : 1, n / most * 100) + "%"; c.title = (i + 1) + ": " + songsWord(n); c.append(b); plot.append(c); });
      bars.append(el("h3", "", "Day by day"), plot);
      grid.append(chart("Top artists", r.artists.map(a => { const li = el("li"); songText(li, a.name, songsWord(a.n) + (a.minutes ? ", " + plural(a.minutes, "minute") : "")); return li; })),
        chart("Top songs", r.songs.map(s => { const li = el("li"); songText(li, s.title, s.artist, plural(s.n, "time")); MD.right(li, () => MD.fileItems(s.file)); return li; })), bars);
      mBox.replaceChildren(sums, grid, ...(r.since && monthName(new Date(r.since * 1000).toISOString().slice(0, 7)) === monthName(r.month) ? [line("note", "Counting since " + moment(r.since) + ".")] : []));
    }).catch(() => { mSign = null; });
  }
  mPick.addEventListener("change", story);
  draws.push(() => { const sign = here("health"); if (sign && sign !== mSign) story(); mSign = sign; });

  // ---- what's playing is counted
  let playing = "";
  const tell = f => { if (!on() || f === playing) return; playing = f; go("plays/playing", { file: f }).catch(() => {}); };
  lib.media.addEventListener("playing", () => { const s = lib.now(); tell(s ? s.file : ""); });
  ["pause", "ended", "emptied"].forEach(e => lib.media.addEventListener(e, () => tell("")));

  // ==== Settings ============================================================================
  let built = false;
  function settings() {
    if (built || !on() || !$("aiPart")) return;
    built = true;
    const b = el("section", "choices"), p = el("section", "choices"), w = twoSwitches();
    w.className = "choices"; w.prepend(el("h3", "", "What is this song?"));
    // the backup
    const bTo = MD.buttonRow("Where it goes", "", "Choose a folder", () => wait(bTo.querySelector("button"), "Choosing…", () => go("backup/choose", {})).then(said)), bNow = MD.buttonRow("Back up", "", "Back up now", () => call(more().backup.status === "running" ? "backup/stop" : "backup/start", {}));
    bTo.querySelector("button").classList.add("pc-only");
    const day = el("label", "set"), dw = el("span", "grow"), ds = el("span", "switch"), db = el("input"); db.type = "checkbox"; db.setAttribute("role", "switch"); dw.append(el("b", "", "Every day"), el("span", "grey", "When the app is open and the drive is plugged in.")); ds.append(db, el("i")); day.append(dw, ds);
    db.addEventListener("change", () => go("backup/daily", { on: db.checked }).catch(lost));
    const bBar = busyBar(); bBar.hidden = true;
    b.append(el("h3", "", "Backup"), line("", "Copies new songs to another drive. It only adds: nothing is deleted or replaced there, or here."), bTo, bNow, bBar, day);
    // the phone
    const on_ = el("label", "set"), pw = el("span", "grow"), ps = el("span", "switch"), pb = el("input"); pb.type = "checkbox"; pb.setAttribute("role", "switch"); pw.append(el("b", "", "Use it on your phone"), el("span", "grey", "The whole app, made for a phone. On your own Wi-Fi, while this PC is on and the app is open. Use this only on Wi-Fi you trust. The connection isn't encrypted.")); ps.append(pb, el("i")); on_.append(pw, ps);
    pb.addEventListener("change", () => { pb.disabled = true; go(pb.checked ? "phone/on" : "phone/off", {}).then(said).catch(lost).then(() => { pb.disabled = false; }); });
    const card = el("div", "phonecard"), adr = el("b", "big"), code = el("b", "big"), a = el("div"), c = el("div"), err = el("p", "why"), qr = el("div", "qr"), side = el("div", "qr-words");
    a.append(el("span", "grey", "Or open this on your phone"), adr); c.append(el("span", "grey", "Passcode"), code);
    side.append(el("b", "", "Point your phone's camera at the square"), el("span", "grey", "It opens the app, already signed in. Each square works once, for 10 minutes; a new one appears by itself."), a, c);
    card.append(qr, side, line("", "The first time, Windows may ask whether Python may use your network: allow private networks. To keep it like an app, choose Add to Home Screen in your phone's browser."));
    const pNew = MD.buttonRow("Phones signed in", "", "Sign out every phone", () => sure("Sign out every phone?", "Each one has to scan the square or type the new passcode to get back in.", "Sign them out").then(y => y && call("phone/code", {})));
    const pHere = MD.buttonRow("Another network", "", "Use it here too", () => sure("Use it on this network too?", "Anyone on it can reach the sign-in page, but needs your passcode to get in. Say yes only on a network you trust.", "Use it here").then(y => y && call("phone/here", {})));
    const pStay = MD.switchRow("stay_open", "Keep the app running when I close its window", "So your phone and your assistant's schedule keep working. Switch it off and the app closes when you close its window.");
    p.append(el("h3", "", "Phone"));
    if (window.ON_PHONE) p.append(MD.buttonRow("This phone", "Signed in. The rest of the phone settings are on the PC.", "Sign out", () => fetch("/out", { method: "POST", headers: { "X-MD-Token": MD.TOKEN } }).then(r => r.json()).then(r => { if (r.message) alert(r.message); location.reload(); }).catch(lost)), pStay);
    else p.append(on_, pHere, err, card, pNew, pStay);
    let qSign = "", qWhen = 0;
    const square = f => {                      // the square to scan; a new one once it's been used, or is getting old
      const sign = f.address + f.phones + f.code;
      if (window.ON_PHONE || !f.on || document.hidden || sign === qSign && Date.now() - qWhen < 240000) return;
      qSign = sign; qWhen = Date.now();
      go("phone/qr", {}).then(r => { qr.hidden = !r.side; if (r.side) qr.innerHTML = '<svg viewBox="0 0 ' + +r.side + " " + +r.side + '" role="img" aria-label="A square to scan with your phone" shape-rendering="crispEdges"><path fill="#fff" d="M0 0h' + +r.side + "v" + +r.side + 'H0z"/><path fill="#000" d="' + String(r.path).replace(/[^Mhvz\d -]/g, "") + '"/></svg>'; }).catch(() => { qr.hidden = true; });
    };
    setInterval(() => { if (on() && here("controls")) square(more().phone); }, 15000);
    const kids = $("controlRows").children; kids[0].after(p, b, w);
    MD.choiceDraws.forEach(f => f(options()));
    draws.push(m => {
      if (!here("controls")) return;
      const k = m.backup, run = k.status === "running", f = m.phone;
      put(bTo.querySelector(".grey"), k.to || "Not chosen yet. A USB drive works well."); put(bNow.querySelector(".grey"), run ? k.step : k.error || dots(k.told, k.when ? "Last: " + k.when : "") || "Not backed up yet.");
      put(bNow.querySelector("button"), run ? "Stop" : "Back up now"); bNow.querySelector("button").disabled = !k.to; bBar.hidden = !run; bBar.classList.toggle("unknown", !k.total); bBar.firstChild.style.transform = k.total ? "scaleX(" + k.done / k.total + ")" : ""; db.checked = k.daily;
      if (!pb.disabled) pb.checked = f.wanted; card.hidden = pNew.hidden = !f.on; pHere.hidden = !f.away; put(pHere.querySelector(".grey"), f.error); err.hidden = !f.error || f.away; put(err, f.error); put(adr, f.address.replace("http://", "")); put(code, f.code.replace(/(...)(...)/, "$1 $2")); put(pNew.querySelector(".grey"), f.phones ? plural(f.phones, "phone") + (f.phones === 1 ? " is" : " are") + " signed in." : "None yet."); square(f);
    });
  }

  // ==== Keeping up with the app =============================================================
  function draw() {
    if (!on()) return;
    settings();
    if (!lib.ready() && here("organize", "later")) lib.load();
    draws.forEach(f => f(more()));
  }
  MD.latest = { on };
  MD.draws.push(draw);
  document.addEventListener("md-page", draw);
  if (!served) { oBar.hidden = oRep.hidden = oStop.hidden = true; mPick.hidden = true; vDone.hidden = true; mBox.append(line("empty", "Your top artists and songs show up here when the app is running.")); }
})();
