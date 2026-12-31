// Copying playlists from Spotify: paste a link to a playlist, or to your profile for all of them. The reading and matching is
// copylists.py's; this is the window for it, and what a copied playlist says and offers on the Playlists page (sonora.js).
(function () {
  "use strict";
  const MD = window.MD, kit = MD && MD.kit;
  if (!kit || window.ON_PHONE || !MD.served) return;
  const { el, icon, put, num, plural, toast, lost } = MD, { go, more, btn, sheet, wait } = kit;
  const at = u => u ? "/api/pic?t=" + encodeURIComponent(MD.ART) + "&u=" + encodeURIComponent(u) : "";
  const pic = u => { const a = el("div", "art"); a.append(icon("list")); if (u) { const i = el("img"); i.alt = ""; i.loading = "lazy"; i.src = at(u); i.onerror = () => i.remove(); a.append(i); } return a; };
  const flip = (title, help, on) => { const l = el("label", "set"), w = el("span", "grow"), s = el("span", "switch"), x = el("input"); x.type = "checkbox"; x.setAttribute("role", "switch"); x.checked = on; w.append(el("b", "", title), el("span", "grey", help)); s.append(x, el("i")); l.append(w, s); l.box = x; return l; };
  let onDraw = null, ran = null;

  function open(link) {
    const sh = sheet("Copy a playlist from Spotify", "Same songs, same order, kept here as your own playlist.", "studio copying"), form = el("div", "copy-ask"), input = el("input"), body = el("div", "copy-body");
    input.type = "text"; input.placeholder = "Paste a link to a playlist, or to your profile"; input.setAttribute("aria-label", "Spotify link"); input.spellcheck = false; input.autocomplete = "off";
    let turn = 0, over = false; sh.onclose(() => { over = true; if (onDraw === draw) onDraw = null; });
    const look = btn("Look", () => read(() => go("copy/look", { link: input.value.trim() })), { main: true });
    form.append(input, look); sh.inside.append(form, body);
    input.addEventListener("keydown", ev => { if (ev.key === "Enter") look.click(); });
    input.addEventListener("paste", () => setTimeout(() => { if (/open\.spotify\.com|spotify\.link/.test(input.value)) look.click(); }, 0));
    function help() {
      const ways = el("div", "copy-ways"), way = (title, ...t) => { const d = el("div"); d.append(el("b", "", title), ...t); return d; };
      ways.append(way("One playlist", el("p", "grey", "In Spotify, open it and choose ··· then Share, then Copy link to playlist.")), way("All your public ones", el("p", "grey", "Open your profile in Spotify, choose ··· then Copy link to profile.")),
        way("Private playlists too", el("p", "grey", "Nightsung doesn't sign in to Spotify, so it can't see these by a link. Ask Spotify for your account data (on its website, under Account, then Privacy). They email you a .zip with every playlist in it."), btn("Choose the data file…", () => read(() => go("copy/file", {})), { icon: "folder" })));
      body.replaceChildren(ways); sh.foot();
    }
    function read(ask) {
      const mine = ++turn, w = el("p", "grey copy-wait"); w.append(icon("spin", "spin"), " Reading… A long playlist takes a moment."); body.replaceChildren(w); sh.foot(); sh.say(""); look.disabled = true;
      ask().then(r => {
        if (mine !== turn || over) return; look.disabled = false;
        if (r.ok === false) { help(); sh.say(r.message, true); return; }
        if (r.kind === "none") { help(); sh.say(r.told || ""); return; }
        if (r.kind === "playlist") one(r); else several(r);
      }).catch(() => { if (mine === turn && !over) { look.disabled = false; help(); lost(); } });
    }
    const keepRow = () => flip("Keep it the same as on Spotify", "Checked every 6 hours while the app is open. Songs you add there download by themselves, and what you take out there goes out here.", false);
    const make = (keys, get, keep) => go("copy/make", { keys, get, keep }).then(r => { if (r.ok === false) { sh.say(r.message, true); return; } ran = true; onDraw = draw; busy(); }).catch(lost);
    function one(r) {
      const top = el("div", "copy-top"), w = el("div"), gone = r.count - r.have, keep = keepRow(), list = el("ol", "copy-songs");
      w.append(el("b", "copy-name", r.name), el("span", "grey", (r.by ? "by " + r.by + " · " : "") + plural(r.count, "song")), el("p", "", gone ? r.have ? num(r.have) + " are on this PC. " + (gone === 1 ? "1 isn't yet." : num(gone) + " aren't yet.") : "None of them are on this PC yet." : "All of them are on this PC."));
      if (r.here) w.append(el("p", "grey", "You copied it before, as “" + r.here + "”. Copying it again brings that one up to date."));
      top.append(pic(r.cover), w); r.rows.forEach(s => { const li = el("li", s.have ? "" : "off"), t = el("span"); t.append(el("b", "", s.title), el("span", "grey", s.by)); li.append(t, el("span", "grey", s.have ? "" : "Not here yet")); list.append(li); });
      body.replaceChildren(top, keep, list);
      sh.foot(...(gone ? [btn("Only copy it", () => make([r.link], false, keep.box.checked)), btn(gone === 1 ? "Copy it and get the missing song" : "Copy it and get the " + num(gone) + " missing", () => make([r.link], true, keep.box.checked), { main: true })] : [btn("Copy the playlist", () => make([r.link], false, keep.box.checked), { main: true })]));
      sh.say(gone ? "Missing songs keep their place in the playlist and slot in when they land." : "");
    }
    function several(r) {
      const list = el("ul", "copy-lists"), boxes = [], links = r.lists.some(p => !p.key.startsWith("file:")), keep = keepRow(), get = flip("Get the songs I don't have", "They download one after the other. Without this, only the playlists are made.", false), all = btn("", () => { const on = boxes.some(b => !b.checked); boxes.forEach(b => { b.checked = on; }); count(); });
      r.lists.forEach(p => {
        const li = el("li"), l = el("label"), c = el("input"), w = el("span"); c.type = "checkbox"; c.checked = p.own && !p.here; c.value = p.key; c.addEventListener("change", () => count());
        w.append(el("b", "", p.name), el("span", "grey", [p.count ? plural(p.count, "song") + ", " + num(p.have) + " here" : "", !p.own && p.by ? "by " + p.by : "", p.here ? "Copied already" : ""].filter(Boolean).join(" · "))); l.append(c, pic(p.cover), w); li.append(l); list.append(li); boxes.push(c);
      });
      const yes = btn("", () => make(boxes.filter(b => b.checked).map(b => b.value), get.box.checked, links && keep.box.checked), { main: true });
      const count = () => { const n = boxes.filter(b => b.checked).length; yes.disabled = !n; put(yes, n ? "Copy " + plural(n, "playlist") : "Copy"); put(all, n === boxes.length ? "Untick all" : "Tick all"); };
      const head = el("div", "copy-head"); head.append(el("b", "copy-name", r.name), all); body.replaceChildren(head, list, get, ...(links ? [keep] : [])); sh.foot(yes); count();
    }
    function busy() {
      const say = el("p", "grey"), bar = el("div", "meter"), fill = el("i"); bar.setAttribute("role", "progressbar"); bar.append(fill); body.replaceChildren(say, bar); form.hidden = true; sh.foot(); sh.say("You can close this and go on listening."); body.bar = { say, bar, fill }; draw();
    }
    function draw() {
      if (over || !body.bar) return; const s = (more() || {}).copied || {};
      if (s.status === "running") { put(body.bar.say, (s.step || "Working…") + (s.total > 1 ? " " + (s.at + 1) + " of " + s.total : "")); body.bar.bar.classList.toggle("unknown", !(s.total > 1)); body.bar.fill.style.transform = s.total > 1 ? "scaleX(" + s.at / s.total + ")" : ""; return; }
      if (!s.told) return; onDraw = null; body.bar = null; sh.say(""); body.replaceChildren(el("p", "", s.told)); sh.foot(btn("Copy another", () => { sh.close(); open(); }), btn("See my playlists", () => { sh.close(); if (MD.openLists) MD.openLists(); }, { main: true }));
    }
    help(); if (link) { input.value = link; look.click(); } else input.focus();
  }

  /** What a copied playlist adds to its menu. */
  const items = p => [
    p.missing > 0 && { icon: "down", words: "Get the " + (p.missing === 1 ? "missing song" : num(p.missing) + " missing songs"), run: () => go("copy/get", { id: p.id }).then(r => toast(r.message)).catch(lost) },
    p.missing > 0 && { icon: "look", words: "See what's missing…", run: () => go("copy/missing", { id: p.id }).then(r => { const sh = sheet("Not on this PC yet", "From “" + p.name + "”", "studio copying"), l = el("ol", "copy-songs"); r.rows.forEach(s => { const li = el("li"), t = el("span"); t.append(el("b", "", s.title), el("span", "grey", s.by)); li.append(t); l.append(li); }); sh.inside.append(l); const b = btn("Get " + (r.rows.length === 1 ? "it" : "them all"), () => wait(b, "Adding…", () => go("copy/get", { id: p.id })).then(x => { sh.close(); toast(x.message); }), { main: true }); sh.foot(b); }).catch(lost) },
    p.link && { icon: "again", words: "Bring it up to date with Spotify", run: () => go("copy/make", { keys: [p.link], get: false, keep: false }).then(r => { ran = true; if (r.ok === false) toast(r.message); }).catch(lost) }
  ].filter(Boolean);

  let n = null;
  MD.draws.push(() => {
    const s = (more() || {}).copied; if (!s) return;
    if (n !== null && s.n !== n && MD.playlistsFresh) MD.playlistsFresh();
    if (n !== null && s.n !== n && ran && !onDraw && s.told) toast(s.told); n = s.n; if (s.status === "idle" && !onDraw) ran = null; if (onDraw) onDraw();
  });
  MD.copies = { open, items };
})();
