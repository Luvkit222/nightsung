// What failed: every song that didn't make it, sorted by the album, EP or single it's from. Tick the ones you want and try
// them now, or try all of them. Opened from the Failed card in Live sort, the Download page and the Activity page.
(function () {
  "use strict";
  const MD = window.MD, kit = MD && MD.kit;
  if (!kit || !MD.get) return;
  const { el, icon, put, plural, post, toast, lost } = MD, { btn, sheet } = kit;
  const short = id => String(id).split("/track/").pop().split("?")[0], songsWord = n => plural(n, "song");
  const KINDS = [["", "All"], ["Albums", "Albums"], ["EPs", "EPs"], ["Singles", "Singles"], ["other", "Other"]], ONE = { Albums: "Album", EPs: "EP", Singles: "Single" };
  const listed = () => ((MD.state() || {}).failed || []);
  const kindOf = s => s.type || "other";

  /** {demo: songs} made-up ones, {run: songs, over} what failed in this download, or {} everything in the list. */
  function open(o) {
    o = o || {};
    const sh = sheet("What failed", "", "wide fail-sheet"), tabs = el("div", "tabs fail-kinds"), which = el("div", "tabs fail-which"), box = el("div", "fail-groups"), bar = el("div", "fail-bar");
    const picked = new Set(), shut = new Set(), pics = new Map();
    let kind = "", mine = !!o.run, was = "";
    const here = new Set((o.run || []).map(s => short(s.id)));
    const getBtn = btn("", () => send("fix")), gone = btn("Remove from the list", () => send("clear"));
    tabs.setAttribute("role", "group"); tabs.setAttribute("aria-label", "Sort by"); which.setAttribute("role", "group"); which.setAttribute("aria-label", "Which songs");
    bar.append(tabs, which);
    sh.inside.append(bar, box);

    /** The songs to show, with what can be done with each: those still in a running download can only be looked at. */
    function all() {
      if (o.demo) return o.demo.map(s => Object.assign({ demo: true }, s));
      const now = listed(), known = new Set(now.map(s => s.id)), late = (o.run || []).filter(s => !known.has(short(s.id)));
      const still = o.run && !o.over && !done() ? late.map(s => Object.assign({}, s, { id: short(s.id), wait: true })) : [];
      return (mine ? now.filter(s => here.has(s.id)) : now).concat(still);
    }
    const done = () => !((MD.state() || {}).queue || []).some(q => q.status === "downloading");
    const shownSongs = () => all().filter(s => !kind || kindOf(s) === kind);

    function send(what, ids) {
      const free = shownSongs().filter(s => !s.busy && !s.wait), want = ids || (picked.size ? free.filter(s => picked.has(s.id)) : free).map(s => s.id);
      if (o.demo) return toast("This is only a demo. Nothing was really downloaded.");
      if (!want.length) return;
      const run = () => post(what === "clear" ? "/api/failed/clear" : "/api/failed/fix", { ids: want }).then(a => { want.forEach(id => picked.delete(id)); if (a.message) toast(a.message); draw(); }).catch(lost);
      if (what === "clear" && want.length > 1) return MD.sure("Remove " + songsWord(want.length) + " from this list?", "No files are deleted. The app just stops trying to get them.", "Remove").then(y => { if (y) run(); });
      run();
    }
    function row(s) {
      const li = el("li"), l = el("label"), c = el("input"), w = el("span", "fail-song"), side = el("span", "fail-side");
      c.type = "checkbox"; c.checked = picked.has(s.id); c.disabled = !!(s.busy || s.wait);
      c.setAttribute("aria-label", s.title);
      c.addEventListener("change", () => { c.checked ? picked.add(s.id) : picked.delete(s.id); foot(); ticks(); });
      const when = s.rest ? MD.get.later(s.rest) + "." : "";
      w.append(el("b", "", s.title), el("span", "grey", s.busy ? "On its way again." : s.wait ? "I'll try it again before this download ends." : when || reason(s)));
      l.append(c, w); li.append(l);
      if (!s.busy && !s.wait) {
        const get = btn("Try now", () => send("fix", [s.id]));
        side.append(get);
        if (!s.demo && MD.get.failedMenu) { const more = MD.button("btn round", "dots", "More for " + s.title, () => MD.menu(MD.get.failedMenu(s, sh.close), more)); side.append(more); MD.right(li, () => MD.get.failedMenu(s, sh.close)); }
      } else side.append(icon("spin", "spin"));
      li.append(side); li.box = c; li.song = s.id;
      return li;
    }
    const reason = s => {
      const why = /not a robot/.test(s.why || "") ? "YouTube wanted proof you're not a robot." : (s.why || "It couldn't be downloaded.");
      return /[.!?]$/.test(why) ? why : why + ".";
    };
    function group(name, songs) {
      const g = el("section", "fail-group"), head = el("div", "fail-head"), c = el("input"), w = el("div", "fail-words"), ul = el("ul"), key = name, first = songs[0];
      const pic = MD.get.cover("", first.type === "Singles" ? "note" : "disc"), free = songs.filter(s => !s.busy && !s.wait), fold = MD.button("btn round fail-fold", "chev", "Show or hide the songs", () => { shut.has(key) ? shut.delete(key) : shut.add(key); g.classList.toggle("shut"); fold.setAttribute("aria-expanded", !shut.has(key)); });
      fold.setAttribute("aria-expanded", !shut.has(key)); g.classList.toggle("shut", shut.has(key));
      c.type = "checkbox"; c.disabled = !free.length; c.setAttribute("aria-label", "All failed songs from " + (first.album || "this group"));
      c.addEventListener("change", () => { free.forEach(s => c.checked ? picked.add(s.id) : picked.delete(s.id)); foot(); ticks(); });
      if (!first.demo) pic.set(MD.get.bySong(first.id));
      w.append(el("b", "", first.album || first.by || first.artist || "Other songs"), el("span", "grey", [first.album ? first.by || first.artist : "Album not known", ONE[first.type], songsWord(songs.length) + " failed"].filter(Boolean).join(" · ")));
      const every = btn(free.length > 1 ? "Try these " + free.length + " now" : "Try now", () => send("fix", free.map(s => s.id)));
      every.hidden = free.length < 2;
      head.append(c, pic.box, w, every, fold);
      ul.append(...songs.map(row)); g.append(head, ul);
      g.box = c; g.free = free.map(s => s.id);
      return g;
    }
    function ticks() {
      box.querySelectorAll(".fail-group").forEach(g => {
        const n = g.free.filter(id => picked.has(id)).length;
        g.box.checked = !!n && n === g.free.length; g.box.indeterminate = n > 0 && n < g.free.length;
        g.querySelectorAll("li").forEach(li => { li.box.checked = picked.has(li.song); });
      });
    }
    function foot() {
      const free = shownSongs().filter(s => !s.busy && !s.wait), n = free.filter(s => picked.has(s.id)).length;
      put(getBtn.querySelector("span") || getBtn, n ? "Try " + songsWord(n) + " now" : free.length > 1 ? "Try all " + free.length + " now" : "Try now");
      getBtn.classList.toggle("main", !!n || free.some(s => !s.rest));          // every song waits for its time: no hurry
      put(gone.querySelector("span") || gone, n ? "Remove " + songsWord(n) : "Remove all");
      getBtn.disabled = gone.disabled = !free.length;
    }
    function draw() {
      if (!sh.d.isConnected) return;
      const every = all(), count = {}, sign = JSON.stringify([every.map(s => [s.id, s.busy, s.wait, s.why, s.rest]), kind, mine]);
      if (sign === was) return;
      was = sign;
      every.forEach(s => { count[kindOf(s)] = (count[kindOf(s)] || 0) + 1; });
      if (kind && !count[kind]) kind = "";
      [...picked].forEach(id => { if (!every.some(s => s.id === id && !s.busy && !s.wait)) picked.delete(id); });
      tabs.replaceChildren(...KINDS.filter(([k]) => !k || count[k]).map(([k, words]) => { const b = el("button", "", words), n = el("i", "get-n", String(k ? count[k] : every.length)); b.type = "button"; b.append(n); b.setAttribute("aria-pressed", k === kind); b.addEventListener("click", () => { kind = k; draw(); }); return b; }));
      tabs.hidden = tabs.children.length < 3;
      const other = o.run && !o.demo && listed().some(s => !here.has(s.id));
      which.hidden = !other;
      if (other) which.replaceChildren(...[[true, "This download"], [false, "Everything"]].map(([v, words]) => { const b = el("button", "", words); b.type = "button"; b.setAttribute("aria-pressed", v === mine); b.addEventListener("click", () => { mine = v; kind = ""; draw(); }); return b; }));
      const groups = new Map();
      shownSongs().forEach(s => { const k = s.album ? s.album + "\n" + (s.by || s.artist) : "\n" + (s.by || s.artist); groups.has(k) ? groups.get(k).push(s) : groups.set(k, [s]); });
      const order = { Albums: 0, EPs: 1, Singles: 2, other: 3 };
      const sorted = [...groups].sort((a, b) => order[kindOf(a[1][0])] - order[kindOf(b[1][0])] || b[1].length - a[1].length);
      const at = sh.inside.scrollTop;
      const named = every.filter(s => s.album), albums = new Set(named.map(s => s.album + "\n" + (s.by || s.artist))).size;       // counted from the same songs as the number before it
      const from = !albums ? "" : named.length === every.length ? " from " + plural(albums, "release") : ", " + named.length + " of them from " + plural(albums, "release");
      put(sh.under, o.demo ? "Made-up songs, so you can see how it works." : every.length ? songsWord(every.length) + from + ". Try them all now, or tick only the ones you want." : "");
      const robots = !o.demo && every.some(s => /not a robot/.test(s.why || "")) && MD.tube && MD.tube.card();
      box.replaceChildren(...(robots ? [robots] : []), ...(sorted.length ? sorted.map(([k, songs]) => group(k, songs)) : [nothing()]));
      sh.inside.scrollTop = at;
      sh.foot(...(every.length ? [gone, getBtn] : [btn("Close", sh.close)]));
      ticks(); foot();
    }
    function nothing() { const n = el("div", "get-none"); n.append(icon("check"), el("b", "", "Nothing here any more"), el("p", "grey", "Every song that failed has been fixed or removed.")); return n; }
    MD.draws.push(draw);
    sh.onclose(() => { const i = MD.draws.indexOf(draw); if (i >= 0) MD.draws.splice(i, 1); });
    draw();
  }
  MD.failed = { open };
})();
