// Jobs on one song, from its right-click menu, without leaving the page you're on:
// check its title, look it up on the web, find its cover, words or genre, name it by listening,
// find its duplicates, tidy its file name. Smart sort does the work, on that song alone.
(function () {
  "use strict";
  const MD = window.MD, K = MD && MD.kit;
  if (!K) return;
  const { el, icon, put, plural, clock, toast, lost, sure } = MD;
  const { btn, wait, field, sheet, busyBar, listen, hearFile, go, more, newer, leaf } = K;
  const lib = MD.lib;
  const where = f => f.replace(/^\*/, "").split("/").join(" › ");
  const names = o => [o.artist, o.title].filter(Boolean).join(" - ");
  const say = (out, text, cls) => out.replaceChildren(el("p", cls || "grey", text));

  // id, picture, name, what it does, when it's offered
  const TASKS = [
    ["check", "spark", "Check the title", "Makes sure it's a real song, with the music websites and the AI helper. Tells you if the file is broken."],
    ["web", "look", "Look it up on the web", "Shows what the music websites have that could be this song. Pick one to name and file it."],
    ["detective", "look", "Work out its real name", "For messy names: finds the real title and artist."],
    ["wrong", "alert", "Is it the wrong version?", "Checks it isn't a live, slowed or too-long copy."],
    ["twins", "copy", "Find its duplicates", "Other copies of it in your library. Keep one, recycle the rest."],
    ["art", "pic", "Find its cover", "Looks for its picture, or a sharper one if it's small and blurry."],
    ["words", "mic", "Find its words", "Looks up the lyrics and saves them."],
    ["genres", "note", "Find its genre", "Looks up what kind of music it is.", s => !s.genre && newer()],
    ["versions", "copy", "Label its version", "Says if it's live, slowed, a remix and so on."],
    ["covers", "note", "Is it a cover song?", "Files a cover under who really sang it."],
    ["listen", "mic", "Name it by listening", "Sends a short sound print to Shazam, never the song itself."],
    ["names", "pen", "Use its file name", "Takes the title and artist from the file name."],
    ["swap", "repeat", "Swap for another version", "Hear the copies it can find, and keep the one you like."]
  ];
  const EDITABLE = /^(check|detective|covers|listen|versions|review|mixes)$/;

  function songTasks(s) {
    if (!s) return;
    const sh = sheet("Fix or check this song", names(s) || leaf(s.file), "wide tasks-sheet");
    const grid = el("div", "task-grid"), out = el("div", "task-out");
    const locked = !!(s.flags & 4);
    let busy = false;
    TASKS.forEach(([id, pic, name, help, when]) => {
      if (when && !when(s)) return;
      if (locked && id !== "web" && id !== "twins" && id !== "check") return;
      const b = el("button", "task");
      b.type = "button"; b.dataset.task = id;
      const badge = el("span", "badge"); badge.appendChild(icon(pic));
      const w = el("span", "grow"); w.append(el("b", "", name), el("span", "grey", help));
      b.append(badge, w);
      b.addEventListener("click", () => {
        if (busy) return;
        grid.querySelectorAll(".task").forEach(t => t.setAttribute("aria-pressed", t === b));
        grid.classList.add("picked");
        run(id);
      });
      grid.appendChild(b);
    });
    sh.inside.append(el("p", "grey", locked ? "This song is in an Unreleased folder, so it's never changed. You can still check it." : "Pick what to do. Only this song is looked at; nothing changes until you say so."), grid, out);
    let gone = false;
    sh.onclose(() => { gone = true; });
    function run(id) {
      sh.say("");
      if (id === "web") return webLook(s.file, out, "", () => gone);
      if (id === "twins") return twinsOf(s, out);
      if (id === "names") { sh.close(); return MD.extra.fromNames([{ file: s.file }]); }
      if (id === "swap") { sh.close(); return MD.extra.swap(s); }
      smartOne(id, s, out, () => gone, v => { busy = v; });
    }
    out.appendChild(el("p", "grey task-hint", "Tip: everything here also works on your whole library under Organize."));
  }

  /** Run one Smart sort tool on one song, then show what it found. */
  function smartOne(tool, s, out, gone, setBusy) {
    const m = more();
    if (!m) return say(out, "This needs the app to be running.");
    if (m.smart.status === "running") return say(out, "Smart sort is busy with something else right now. Try again when it's done, or stop it under Organize › Smart sort.", "why");
    if (tool === "listen" && !m.smart.can_listen)
      return sure("Set up listening?", "It's a small one-time download, kept with this app. To name a song it sends a short sound print to Shazam, never the song itself.", "Set up")
        .then(yes => { if (yes) { go("smart/start", { tool: "setup" }).catch(lost); say(out, "Setting up listening. Try again in a minute."); } });
    if (tool === "moods" && !m.ai.on) return say(out, "This needs an AI helper. Choose one in Settings.", "why");
    const step = el("p", "grey", "Working on it…"), bar = busyBar();
    out.replaceChildren(bar, step);
    setBusy(true);
    const before = m.smart.run;
    go("smart/start", { tool, files: [s.file], again: true, alone: true }).then(r => {
      if (!r.ok) { setBusy(false); return say(out, r.message, "why"); }
      const t = setInterval(() => {
        const v = more() && more().smart;
        if (gone()) { clearInterval(t); setBusy(false); return; }
        if (!v) return;
        if (v.status === "running") { put(step, v.step || "Working on it…"); return; }
        if (v.run === before) return;
        clearInterval(t); setBusy(false);
        if (v.error) return say(out, v.error, "why");
        go("smart/rows", { tool }).then(rr => found(tool, s, out, rr, v.alone)).catch(() => { lost(); });
      }, 300);
    }).catch(() => { setBusy(false); lost(); });
  }

  function found(tool, s, out, r, alone) {
    const ids = new Set(alone && alone.tool === tool ? alone.rows : []);
    const rows = (r.rows || []).filter(x => ids.has(x.id) || x.file === s.file);
    if (!rows.length) {
      const later = new Set((more() && more().later) || []);
      if (tool === "check" && later.has(s.file)) {
        out.replaceChildren(el("p", "why", "Its title couldn't be found on any music website, so it's in To review."));
        const b = btn("Look it up on the web", () => webLook(s.file, out, ""), { main: true, icon: "look" });
        out.appendChild(b);
        return;
      }
      const good = { check: "It's a real song: the music websites know it by this name.", wrong: "It looks like the right version.", art: "No cover was found for it.",
        words: "Its words were saved, or none could be found.", genres: "No genre was found for it.", detective: "Its name already looks right.", covers: "It doesn't look like a cover.",
        listen: "Nothing could name it.", versions: "It's the original version." }[tool] || "Nothing to change.";
      out.replaceChildren(el("p", "", good));
      if (alone && alone.told && tool !== "check") out.appendChild(el("p", "grey", alone.told));
      return;
    }
    out.replaceChildren(...rows.map(x => oneRow(tool, s, out, x, r.sure || 85)));
  }

  function oneRow(tool, s, out, x, sureAt) {
    const box = el("div", "task-row"), was = x.was || {}, now = x.now || {}, acts = el("div", "acts");
    const song = lib.find(x.file) || s;
    box.append(el("span", "chip " + (x.sure >= sureAt ? "" : "quiet"), x.sure >= sureAt ? "Sure" : x.sure + "% sure"));
    if (x.kind === "broken") {
      box.append(el("b", "", "This file seems broken"), el("p", "grey", x.why));
      acts.append(btn("Get a good copy", () => MD.extra.swap(song), { main: true, icon: "repeat" }));
      if (!(song.flags & 4)) acts.append(btn("Move to Recycle Bin", () => lib.toBin([song]), { icon: "bin" }));
      acts.append(btn("Leave it", () => go("smart/dismiss", { tool, ids: [x.id] }).then(() => say(out, "Left as it is.")).catch(lost)));
      box.appendChild(acts);
      return box;
    }
    if (tool === "wrong") {
      box.append(el("b", "", names(was) || leaf(x.file)), el("p", "grey", x.why));
      acts.append(btn("Find the right one", () => MD.extra.swap(song), { main: true }),
        btn("It's fine", () => go("smart/dismiss", { tool, ids: [x.id] }).then(() => say(out, "Kept as it is.")).catch(lost)));
      box.appendChild(acts);
      return box;
    }
    box.append(el("div", "grey", "Now: " + (names(was) || leaf(x.file))));
    const edits = {};
    let fields = null;
    if (tool === "genres") {
      const [l, g] = field("Genre", now.genre || "");
      box.appendChild(l); fields = () => ({ genre: g.value.trim() });
    } else if (EDITABLE.test(tool) && (now.title || now.artist)) {
      const pair = el("div", "pair"), [l1, t] = field("Title", now.title || ""), [l2, a] = field("Artist", now.artist || "");
      pair.append(l1, l2); box.appendChild(pair);
      fields = () => ({ title: t.value.trim(), artist: a.value.trim() });
    } else box.append(el("b", "", tool === "art" ? "A cover was found." : tool === "words" ? "Its words were found." : names(now) || "A change was found."));
    box.append(el("p", "grey", x.why));
    if (x.to && x.to !== x.file) box.append(el("p", "grey", "It would go in: " + where(x.to)));
    const use = btn("Use it", () => {
      if (fields) {
        const f = fields();
        if (f.title === "" || f.artist === "" || f.genre === "") return toast("Fill in every box first.");
        edits[x.id] = f;
      }
      wait(use, "Changing…", () => go("smart/apply", { tool, ids: [x.id], edits })).then(z => {
        if (!z.ok) return toast(z.message || "That couldn't be done.");
        say(out, z.message || "Done. You can undo it under Organize › Clean up.");
      });
    }, { main: true, icon: "check" });
    acts.append(listen(hearFile(x.file)));
    if (x.link) acts.append(btn("Open its page", () => window.open(x.link, "_blank", "noopener"), { icon: "look" }));
    acts.append(btn("Leave it", () => go("smart/dismiss", { tool, ids: [x.id] }).then(() => say(out, "Left as it is.")).catch(lost)), use);
    box.appendChild(acts);
    return box;
  }

  /** What the music websites have that could be this file, to choose from. */
  function webLook(file, out, query, gone) {
    out.replaceChildren(busyBar(), el("p", "grey", "Asking the music websites…"));
    go("web/options", { file, query }).then(r => {
      if (gone && gone()) return;
      if (!r.ok) return say(out, r.message || "That couldn't be looked up.", "why");
      const top = el("div", "web-top"), [l, q] = field("Search for", r.query || "");
      q.addEventListener("keydown", ev => { if (ev.key === "Enter") again.click(); });
      const again = btn("Search again", () => webLook(file, out, q.value.trim(), gone), { icon: "look" });
      const google = btn("Search Google", () => window.open("https://www.google.com/search?q=" + encodeURIComponent(q.value.trim() || r.query), "_blank", "noopener"));
      top.append(l, again, google);
      const list = el("ul", "songs big web-list");
      (r.rows || []).forEach(x => {
        const li = el("li"), pic = el("div", "art web-art");
        pic.appendChild(icon("note"));
        if (x.art) { const img = el("img"); img.alt = ""; img.referrerPolicy = "no-referrer"; img.src = x.art; img.addEventListener("error", () => img.remove()); pic.appendChild(img); }
        const text = el("div", "grow");
        text.append(el("b", "", x.title + " by " + x.artists.join(", ")),
          el("span", "grey", [x.album, x.seconds ? clock(x.seconds) + (r.seconds ? " (yours is " + clock(r.seconds) + ")" : "") : "", "on " + x.sites.join(", ")].filter(Boolean).join(" · ")));
        const acts = el("div", "acts");
        if (x.link) acts.append(MD.button("btn round", "look", "Open its page", () => window.open(x.link, "_blank", "noopener")));
        const use = btn("Use this", () => wait(use, "Changing…", () => go("web/use", { file, title: x.title, artist: x.artist, album: x.album })).then(z => {
          if (!z.ok) return toast(z.message || "That couldn't be done.");
          say(out, "Renamed to “" + x.title + "” by " + x.artist + " and filed with their music. You can undo it under Organize › Clean up.");
        }), { main: x === r.rows[0] });
        acts.append(use);
        li.append(pic, text, el("span", "chip " + (x.sure >= 85 ? "" : "quiet"), x.sure >= 85 ? "Close match" : x.sure ? x.sure + "% like it" : "Maybe"), acts);
        list.appendChild(li);
      });
      const kids = [top];
      if (r.rows && r.rows.length) kids.push(el("p", "grey", "Closest first. “Use this” gives the song that name and files it with that artist's music."), list);
      else kids.push(el("p", "why", "None of the music websites know a song like this. Try other words, search Google, or type the name yourself."));
      // or type it yourself
      const own = el("details", "said own-name"), form = el("div", "pair");
      const [a1, tt] = field("Title", r.title || ""), [a2, aa] = field("Artist", r.artist || ""), [a3, al] = field("Album (if you know it)", "");
      form.append(a1, a2, a3);
      const save = btn("Use these names", () => wait(save, "Changing…", () => go("web/use", { file, title: tt.value.trim(), artist: aa.value.trim(), album: al.value.trim() })).then(z => {
        if (!z.ok) return toast(z.message || "That couldn't be done.");
        say(out, "Saved and filed. You can undo it under Organize › Clean up.");
      }), { main: true });
      own.append(el("summary", "", "Type the name yourself"), form, save);
      kids.push(own);
      out.replaceChildren(...kids);
    }).catch(() => { say(out, "The app isn't answering.", "why"); });
  }
  function webSheet(file) {
    const s = lib.find(file);
    const sh = sheet("Look it up on the web", s ? names(s) : leaf(file), "wide tasks-sheet"), out = el("div", "task-out");
    sh.inside.appendChild(out);
    let gone = false; sh.onclose(() => { gone = true; });
    webLook(file, out, "", () => gone);
  }

  /** The other copies of one song. */
  function twinsOf(s, out) {
    out.replaceChildren(busyBar(), el("p", "grey", "Looking for other copies…"));
    go("twins", { find: s.title, loose: true, keep: MD.kept("twKeep", "best"), show: "all", every: true }).then(r => {
      if (!r.ok) return say(out, r.message, "why");
      const g = (r.groups || []).find(x => x.songs.some(y => y.file === s.file));
      if (!g) return say(out, "There's only one copy of this song in your library.");
      let keep = g.keep;
      const ul = el("ul", "songs big twin-pick");
      g.songs.forEach(x => {
        const li = el("li"), l = el("label", "choice grow"), r2 = el("input"), w = el("div", "grow");
        r2.type = "radio"; r2.name = "taskTwin"; r2.checked = x.file === keep;
        r2.addEventListener("change", () => { keep = x.file; paint(); });
        w.append(el("span", "", leaf(x.file) + (x.file === s.file ? " (this one)" : "")), el("span", "grey", where(x.file)),
          el("span", "grey", [x.seconds ? clock(x.seconds) : "", x.type, x.kbps ? x.kbps + " kbps" : "", x.art ? "" : "no cover"].filter(Boolean).join(" · ")));
        l.append(r2, w); li.append(l, el("span", "chip keepchip", "Keep"), listen(hearFile(x.file), true));
        ul.appendChild(li);
      });
      const others = () => g.songs.filter(x => x.file !== keep).map(x => x.file);
      const bin = btn("", () => sure("Move " + plural(others().length, "copy", "copies") + " to the Recycle Bin?", "“" + leaf(keep) + "” stays. You can get the others back from the Recycle Bin.", "Move")
        .then(yes => yes && wait(bin, "Moving…", () => go("twins/bin", { files: others(), keep: MD.kept("twKeep", "best"), loose: true })).then(z => {
          if (!z.ok) return toast(z.message);
          say(out, z.message || "Done. One copy stays.");
        })), { main: true, icon: "bin" });
      const apart = btn("They're different songs", () => go("twins/keep_apart", { files: g.songs.map(x => x.file) }).then(() => say(out, "Noted. They won't be counted as duplicates again.")).catch(lost));
      function paint() {
        [...ul.children].forEach((li, i) => li.classList.toggle("keep", g.songs[i].file === keep));
        bin.replaceChildren(icon("bin"), others().length === 1 ? "Recycle the other one" : "Recycle the other " + others().length);
      }
      const acts = el("div", "acts"); acts.append(apart, bin);
      out.replaceChildren(el("p", "grey", plural(g.songs.length, "copy", "copies") + " of “" + g.title + "”." + (g.why ? " " + g.why : "") + " Pick the one to keep."), ul, acts);
      paint();
    }).catch(() => say(out, "The app isn't answering.", "why"));
  }

  Object.assign(MD, { songTasks, webSheet });
})();
