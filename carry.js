// Music that comes by itself (playlists you follow, new releases), taking your music with you (a USB
// stick, playlist files), and looking after the library (copies that aren't the quality they say, the
// space it takes). newest.py answers it.
(function () {
  "use strict";
  const MD = window.MD, lib = MD && MD.lib, kit = MD && MD.kit;
  if (!lib || !kit) return;
  const { $, el, icon, put, plural, num, toast, lost, sure, served, songText } = MD;
  const { btn, go, more, section, sheet, wait, main, busyBar, field } = kit;
  const body = document.body;
  const on = () => { const m = more(); return !!(m && m.v >= 6); };
  const here = page => body.dataset.page === page;
  const said = r => { if (r && r.message) toast(r.message); return r; };
  const bytes = n => n >= 1e12 ? (n / 1e12).toFixed(1) + " TB" : n >= 1e9 ? (n / 1e9).toFixed(1) + " GB" : n >= 1e6 ? Math.round(n / 1e6) + " MB" : n > 0 ? Math.max(1, Math.round(n / 1e3)) + " KB" : "0 KB";
  const ago = t => { const m = Math.round((Date.now() / 1000 - t) / 60); return !t ? "not yet" : m < 2 ? "just now" : m < 60 ? m + " minutes ago" : m < 1440 ? plural(Math.round(m / 60), "hour") + " ago" : plural(Math.round(m / 1440), "day") + " ago"; };
  function switchRow(title, help, change) {
    const l = el("label", "set"), w = el("span", "grow"), s = el("span", "switch"), x = el("input");
    x.type = "checkbox"; x.setAttribute("role", "switch"); w.append(el("b", "", title), el("span", "grey", help)); s.append(x, el("i")); l.append(w, s);
    x.addEventListener("change", () => change(x.checked, x));
    return { l, x };
  }
  const meter = () => { const m = busyBar(); m.hidden = true; return m; };
  const fill = (m, done, total) => { m.classList.toggle("unknown", !total); m.firstChild.style.transform = total ? "scaleX(" + Math.min(1, done / total) + ")" : ""; };

  // ==== Music that comes by itself (Settings) =============================================
  const F = section("for-controls is-home comes", "Music that comes by itself", document.querySelector("main > .left"));
  F.title.id = "comesTitle"; F.s.setAttribute("aria-labelledby", "comesTitle");
  put(F.line, "Follow a Spotify playlist, and songs added to it later download by themselves");
  const [fl, fi] = field("", "", { hint: "Spotify playlist link" });
  fi.setAttribute("aria-label", "Spotify playlist link");
  const fNow = el("label", "tick"), fNowBox = el("input");
  fNowBox.type = "checkbox"; fNow.append(fNowBox, el("span", "", "Also get the songs it has now that I don't"));
  const fAdd = btn("Follow", () => wait(fAdd, "Following…", () => go("follow/add", { link: fi.value, now: fNowBox.checked })).then(r => {
    if (r.ok) { fi.value = ""; fNowBox.checked = false; toast(r.message); loadFollows(); } else put(fSay, r.message);
  }), { main: true, icon: "link" });
  fi.addEventListener("keydown", ev => { if (ev.key === "Enter") fAdd.click(); });
  fi.addEventListener("input", () => put(fSay, ""));
  const fRow = el("div", "row-add"), fSay = el("p", "says"), fList = el("ul", "songs follows"), fCheck = btn("Check them now", () => go("follow/check", {}).then(r => { if (!r.ok) toast(r.message); }).catch(lost), { icon: "again" });
  fSay.setAttribute("role", "status");
  fRow.append(fl, fAdd);
  const auto = switchRow("New releases download by themselves", "When one of your artists puts out something new, it's added to the queue. It's checked a few times a day while the app is open.",
    (yes, x) => { x.disabled = true; go("auto/new", { on: yes }).then(said).catch(lost).then(() => { x.disabled = false; }); });
  F.s.append(fRow, fNow, fSay, fList, fCheck, auto.l);
  let fSign = "";
  function loadFollows() {
    go("follow", {}).then(r => {
      fList.replaceChildren(...(r.lists || []).map(f => {
        const li = el("li"), words = el("div", "grow"), off = btn("Stop following", () => sure("Stop following “" + (f.name || "this playlist") + "”?", "Songs it brought stay in your library.", "Stop following")
          .then(y => { if (y) go("follow/remove", { link: f.link }).then(said).then(loadFollows).catch(lost); }));
        words.append(el("b", "", f.name || "Reading it…"), el("span", f.error ? "warn-text" : "grey", f.error ||
          (f.count ? plural(f.count, "song") + " · checked " + ago(f.last) + (f.got ? " · " + plural(f.got, "song") + " downloaded by itself" : "") : "Not read yet")));
        li.append(icon("link"), words, off);
        return li;
      }));
      fCheck.hidden = !(r.lists || []).length;
    }).catch(() => {});
  }

  // ==== Take your music with you (Settings) =========================================================
  let T = null;
  function takeIt() {
    if (T || !on() || !$("controlRows").children.length) return;
    const sec = el("section", "choices");
    const to = MD.buttonRow("Where they go", "", "Choose…", () => wait(to.querySelector("button"), "Choosing…", () => go("carry/choose", {})).then(r => { if (!r.ok && r.message) toast(r.message); plan(); }));
    to.querySelector("button").classList.add("pc-only");
    const what = el("div", "set"), ww = el("span", "grow"), pick = el("select");
    ww.append(el("b", "", "What to copy"), el("span", "grey", ""));
    [["all", "Everything"], ["liked", "My liked songs"], ["lists", "Some playlists…"], ["artists", "Some artists…"]].forEach(([v, w]) => { const o = el("option", "", w); o.value = v; pick.appendChild(o); });
    pick.setAttribute("aria-label", "What to copy");
    what.append(ww, pick);
    let chosen = { lists: [], artists: [] };
    pick.addEventListener("change", () => { if (pick.value === "lists") chooseLists(); else if (pick.value === "artists") chooseArtists(); else plan(); });
    const go_ = MD.buttonRow("Copy", "Songs already there are skipped; nothing there is replaced or deleted. Your playlists go along as files the car or phone can open.", "Copy now", () => {
      if (more().carry.status === "running") return go("carry/stop", {}).catch(lost);
      go("carry/start", job()).then(r => { if (!r.ok) toast(r.message); }).catch(lost);
    });
    const bar = meter();
    const files = MD.buttonRow("Playlists as files", "Saves your playlists as .m3u8 files that VLC, Windows Media Player and most car stereos open.", "Save as files…", exportLists);
    sec.append(el("h3", "", "Take your music with you"), el("p", "grey", "Copy songs to a USB stick, an SD card, or a phone that shows up as a drive in File Explorer, keeping the folders they're in."),
      to, what, go_, bar, files);
    const kids = [...$("controlRows").children], backup = kids.find(k => k.querySelector("h3") && k.querySelector("h3").textContent === "Backup");
    (backup || kids[kids.length - 1]).after(sec);
    const job = () => ({ what: pick.value, lists: chosen.lists, artists: chosen.artists });
    let planned = "";
    function plan() {
      const sign = JSON.stringify(job()) + more().carry.to;
      if (sign === planned) return;
      planned = sign;
      go("carry/plan", job()).then(r => {
        put(ww.lastChild, plural(r.n, "song") + ", " + bytes(r.bytes) + (r.free != null ? ". " + bytes(r.free) + " free there" + (r.free < r.bytes ? ": they may not all fit." : ".") : ""));
      }).catch(() => {});
    }
    function chooseLists() {
      go("lists", {}).then(r => {
        const rows = (r.lists || []).map(p => ({ id: p.id, title: p.name, under: plural(p.files.length, "song"), on: chosen.lists.includes(p.id) }));
        if (!rows.length) { toast("You don't have any playlists yet."); pick.value = "all"; plan(); return; }
        kit.review("Which playlists?", "Their songs are copied, and the playlists go along as files.", rows, n => "Copy " + plural(n, "playlist"), picked => {
          chosen.lists = picked.map(x => x.id); planned = ""; plan(); return { ok: true };
        });
      }).catch(lost);
    }
    function chooseArtists() {
      const names = [...new Set(lib.songs().map(s => s.who).filter(Boolean))].sort((a, b) => a.localeCompare(b));
      if (!names.length) { toast("Your songs are still being read. Try again in a moment."); return; }
      const sh = kit.review("Which artists?", "All of their songs are copied.", names.map(n => ({ id: n, title: n, under: plural(lib.songs().filter(s => s.who === n).length, "song"), on: chosen.artists.includes(n) })),
        n => "Copy " + plural(n, "artist"), picked => { chosen.artists = picked.map(x => x.id); planned = ""; plan(); return { ok: true }; });
      return sh;
    }
    T = { to, go_, bar, plan, ww };
  }
  function exportLists() {
    go("lists", {}).then(r => {
      const rows = [{ id: "liked", title: "Liked songs", under: plural(MD.liked ? MD.liked().size : 0, "song"), on: true },
        ...(r.lists || []).map(p => ({ id: p.id, title: p.name, under: plural(p.files.length, "song"), on: true }))];
      kit.review("Save playlists as files", "Then choose the folder they go in. Files that are there already are kept; new ones get a number.", rows, n => "Save " + plural(n, "playlist") + "…",
        picked => go("lists/export", { ids: picked.filter(x => x.id !== "liked").map(x => x.id), liked: picked.some(x => x.id === "liked") }));
    }).catch(lost);
  }

  // ==== Space and quality (Health page) ================================================================
  const Q = section("for-health wide-page is-home", "Space your music takes", main);
  put(Q.line, "Which artists and kinds of files take the most room");
  const qBox = el("div", "space"), qAgain = MD.button("btn round", "again", "Look again", () => space(true));
  Q.head.appendChild(qAgain); Q.s.appendChild(qBox);
  let qDone = false;
  function space(again) {
    qAgain.disabled = true;
    go("space", { again: !!again }).then(r => {
      qDone = true;
      if (!r.ok) { qBox.replaceChildren(el("p", "grey", r.message)); return; }
      const top = el("div", "space-top"), used = r.disk - r.free, disk = el("div", "disk"), mine = el("i", "mine"), other = el("i", "other");
      mine.style.width = r.total / r.disk * 100 + "%"; other.style.width = Math.max(0, used - r.total) / r.disk * 100 + "%";
      disk.append(mine, other);
      top.append(el("b", "big", bytes(r.total)), el("span", "grey", " in " + plural(r.files, "file") + ". " + bytes(r.free) + " free of " + bytes(r.disk) + " on that drive."));
      const key = el("p", "grey key"); key.append(el("span", "k-dot k-mine"), "Your music", el("span", "k-dot k-other"), "Everything else on the drive");
      const list = (title, rows) => {
        const c = el("div", "chart"), ul = el("ul", "space-list"), most = Math.max(1, ...rows.map(x => x.bytes));
        c.append(el("h3", "", title));
        rows.forEach(x => {
          const li = el("li"), b = el("span", "space-bar"), w = el("i");
          w.style.width = x.bytes / most * 100 + "%"; b.appendChild(w);
          li.append(el("span", "grow", x.name), b, el("span", "grey", bytes(x.bytes)));
          if (x.files != null && title.startsWith("Artists") && !/^[_(]/.test(x.name) && lib.songs().some(s => s.who === x.name)) { li.title = plural(x.files, "file"); li.classList.add("link"); li.addEventListener("click", () => lib.openArtist(x.name)); }
          ul.appendChild(li);
        });
        c.appendChild(ul);
        return c;
      };
      const charts = el("div", "charts");
      charts.append(list("Artists that take the most", r.artists.slice(0, 12)), list("By kind", r.kinds), list("By file type", r.types));
      qBox.replaceChildren(top, disk, key, charts);
    }).catch(() => {}).then(() => { qAgain.disabled = false; });
  }

  const K = section("for-health wide-page is-home", "Copies that aren't the quality they say", main);
  put(K.line, "Some files say they're 320 kbps or lossless but were made from a low-quality copy: you can't get the missing sound back. This listens for it.");
  const kGo = btn("Check my songs", () => {
    if (more().quality.status === "running") return go("quality/stop", {}).catch(lost);
    go("quality/start", {}).then(r => { if (!r.ok) toast(r.message); }).catch(lost);
  }, { icon: "wave" });
  K.head.appendChild(kGo);
  const kBar = meter(), kList = el("ul", "songs"), kNote = el("p", "grey note");
  K.s.append(kBar, kNote, kList);
  let kSign = "";
  function quality() {
    go("quality", {}).then(r => {
      put(kNote, !r.checked ? "Not checked yet. It takes a few seconds a song, so a big library takes a while; you can stop and carry on later." :
        r.rows.length ? plural(r.rows.length, "song") + " of " + num(r.checked) + " checked " + (r.rows.length === 1 ? "sounds like a low-quality copy." : "sound like low-quality copies.") + " Many songs that came from YouTube are like this. To replace one, look for a better copy."
          : "All " + num(r.checked) + " songs checked sound as good as they say.");
      kList.replaceChildren(...r.rows.slice(0, 300).map(x => {
        const li = el("li"), s = lib.find(x.file);
        songText(li, x.title, x.artist, x.why);
        const better = btn("Find a better copy", () => MD.webSheet ? MD.webSheet(x.file) : toast("Right-click it and choose Swap for another version."), { icon: "look" });
        li.append(better);
        MD.right(li, () => s ? lib.songItems(s) : MD.fileItems(x.file));
        return li;
      }));
    }).catch(() => {});
  }

  // ==== Keeping up with the app ===================================================================
  let lastPage = "";
  function draw() {
    if (!on()) return;
    const m = more(), page = body.dataset.page, arrived = page !== lastPage;
    lastPage = page;
    if (page === "controls") {
      auto.x.checked = !!m.auto_new;
      const sign = m.follow.status + m.follow.n + (m.follow.status === "running" ? "" : "x");
      if (arrived || sign !== fSign) { fSign = sign; loadFollows(); }
      put(F.line, m.follow.status === "running" ? m.follow.step : "Follow a Spotify playlist, and songs added to it later download by themselves");
    }
    if (page === "controls") {
      takeIt();
      if (T) {
        const c = m.carry, run = c.status === "running";
        put(T.to.querySelector(".grey"), c.to || "Not chosen yet. Plug in a USB stick first.");
        put(T.go_.querySelector(".grey"), run ? "Copying: " + num(c.done) + " of " + num(c.total) + "…" : c.error || c.told || "Songs already there are skipped; nothing there is replaced or deleted. Your playlists go along as files the car or phone can open.");
        T.go_.querySelector(".grey").classList.toggle("warn-text", !!c.error && !run);
        put(T.go_.querySelector("button"), run ? "Stop" : "Copy now");
        T.go_.querySelector("button").disabled = !c.to;
        T.bar.hidden = !run; fill(T.bar, c.done, c.total);
        if (arrived) T.plan();
      }
    }
    if (page === "health") {
      if (arrived || !qDone) { if (arrived) space(false); }
      const q = m.quality, run = q.status === "running";
      kBar.hidden = !run; fill(kBar, q.done, q.total);
      kGo.replaceChildren(icon(run ? "stop" : "wave"), run ? "Stop (" + num(q.done) + " of " + num(q.total) + ")" : "Check my songs");
      const sign = q.status + q.found + (run ? Math.floor(q.done / 50) : "");
      if (arrived || sign !== kSign) { kSign = sign; quality(); }
      if (q.error) put(kNote, q.error);
    }
  }
  MD.carry = { on };
  MD.draws.push(draw);
  document.addEventListener("md-page", draw);
  if (!served) {
    fCheck.hidden = true; kGo.hidden = qAgain.hidden = true;
    qBox.append(el("p", "empty grey", "How much room your music takes shows up here when the app is running."));
    kNote.textContent = "This check runs when the app is running.";
  }
})();
