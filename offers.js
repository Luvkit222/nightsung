/* Small offers: a link you just copied, a link dropped on the window, and "it's ready" when a download is done. */
(() => {
  const MD = window.MD, kit = MD.kit, lib = MD.lib;
  if (!MD.served || window.ON_PHONE || !kit || !MD.get) return;
  const { $, el, icon, put, toast, lost, plural, options, goTo } = MD, { btn } = kit, body = document.body;
  const inApp = () => !!window.NIGHTSUNG_WINDOW;
  const G = MD.get;

  // ==== One card in the corner ===========================================================================
  const spot = el("div", "offer"); spot.hidden = true; spot.setAttribute("role", "status");
  body.append(spot);
  new ResizeObserver(() => { if (spot.offsetHeight) body.style.setProperty("--offer-h", spot.offsetHeight + "px"); }).observe(spot);      // a note sits above it (offers.css)
  let timer = 0, kind = "";
  function hide() {
    clearTimeout(timer);
    if (spot.hidden) return;
    kind = "";
    const end = () => { if (!kind) spot.hidden = true; };
    if (kit.calm.matches || document.hidden) return end();
    spot.animate([{ opacity: 1, translate: "0 0" }, { opacity: 0, translate: "0 10px" }], { duration: 160, easing: "ease-in" }).finished.then(end, end);
  }
  function show(what, pic, title, line, buttons, stay) {
    clearTimeout(timer); kind = what;
    const c = G.cover("", pic), w = el("div", "offer-words"), t = el("b", "", title), l = el("span", "grey", line), b = el("div", "offer-btns");
    w.append(t, l); b.append(...buttons);
    spot.replaceChildren(c.box, w, MD.button("btn round", "cross", "Close", hide), b);
    const was = spot.hidden; spot.hidden = false;
    if (was && !kit.calm.matches) spot.animate([{ opacity: 0, translate: "0 16px" }, { opacity: 1, translate: "0 0" }], { duration: 320, easing: "cubic-bezier(.2,.8,.2,1)" });
    const wait = () => { clearTimeout(timer); timer = setTimeout(hide, stay); };
    spot.onmouseenter = () => clearTimeout(timer); spot.onmouseleave = wait; wait();
    return { c, t, l };
  }

  // ==== A link you copied =================================================================================
  const NAMES = { track: "song", album: "album", playlist: "playlist", artist: "artist" };
  const seen = new Set([MD.kept("offered", "")]);
  const oneLink = t => { t = (t || "").trim(); return t.length < 400 && !/\s/.test(t) && (G.isSpotify(t) || G.isCloud(t)) ? t : ""; };
  const there = u => ((MD.state() || {}).queue || []).some(it => it.url && u.includes(it.url.split("?")[0].split("/").pop()));
  function offer(link) {
    const sp = G.isSpotify(link), sc = sp ? {} : MD.scdl.kindOf(link), k = sp ? NAMES[(link.match(/(track|album|playlist|artist)[/:]/) || [])[1]] || "" : { track: "song", set: "playlist" }[sc.kind] || "";
    const helper = ((kit.more() || {}).scdl || {}).missing;
    let name = "", pic = "";
    const get = btn("Download", () => {
      if (!sp && (!k || helper)) { hide(); G.take(link); return; }                // a profile: first pick what you want from it
      kit.wait(get, "Adding…", () => sp ? G.add(link) : G.cloudGo(link, "uploads", name, pic)).then(r => { hide(); toast(r && r.ok === false ? r.message : "It's in your downloads."); }).catch(lost);
      }, { main: true });
    const s = show("link", sp ? { album: "disc", playlist: "list", artist: "person" }[k] || "note" : "cloud", "Get this" + (k ? " " + k : "") + "?", "You copied a " + (sp ? "Spotify" : "SoundCloud") + " link.", [
      btn("Look first", () => { hide(); G.take(link); }),
      get], 20000);
    kit.go("look/first", { text: link }).then(a => { if (!a.name) return; name = a.name; pic = a.cover || ""; if (kind !== "link") return; put(s.t, a.name); put(s.l, "You copied this" + (k ? " " + k : " link") + (a.by ? " by " + a.by : "") + ". Get it?"); if (a.cover) s.c.set(G.address(a.cover)); }).catch(() => {});
  }
  function spotLink() {
    if (!MD.connected() || !options().offer_links || document.querySelector("dialog[open]") || !navigator.clipboard || !navigator.clipboard.readText) return;
    const read = () => navigator.clipboard.readText().then(t => {
      const link = oneLink(t);
      if (!link || seen.has(link)) return;
      seen.add(link); MD.keep("offered", link);                         // each copied link is offered once
      if (!there(link) && !(G.box.value || "").includes(link)) offer(link);
    }).catch(() => {});
    if (inApp()) return read();
    if (navigator.permissions) navigator.permissions.query({ name: "clipboard-read" }).then(p => { if (p.state === "granted") read(); }, () => {});   // never ask in a browser
  }
  addEventListener("focus", () => setTimeout(spotLink, 250));
  body.addEventListener("copy", ev => setTimeout(() => navigator.clipboard.readText && inApp() && navigator.clipboard.readText().then(t => { const l = oneLink(t); if (l) seen.add(l); }).catch(() => {}), 60));   // copied here: nothing to offer

  // ==== Dropped on the window ==================================================================================
  const drop = el("div", "offer-drop"), dropIn = el("div"); drop.hidden = true; drop.setAttribute("aria-hidden", "true");
  dropIn.append(icon("link"), el("b", "", "Drop to download"), el("span", "grey", "A link, or the name of a song"));
  drop.append(dropIn); body.append(drop);
  let mine = false, inside = 0;
  // A link counts even when a shortcut file comes with it (a link out of Firefox, a shortcut from the desktop). Plain words only without files.
  const takes = ev => { if (mine || document.querySelector("dialog[open]")) return false; const t = [...ev.dataTransfer.types]; return t.includes("text/uri-list") || t.includes("text/plain") && !t.includes("Files"); };
  const over = () => { drop.hidden = true; inside = 0; };
  addEventListener("dragstart", () => { mine = true; }, true);
  addEventListener("dragend", () => { mine = false; over(); }, true);
  addEventListener("dragenter", ev => { if (takes(ev)) { inside++; drop.hidden = false; ev.preventDefault(); } });
  addEventListener("dragleave", ev => { if (!drop.hidden && --inside <= 0) over(); });
  addEventListener("dragover", ev => { if (!drop.hidden) { ev.preventDefault(); ev.dataTransfer.dropEffect = "copy"; } else if (!mine && [...ev.dataTransfer.types].includes("Files") && !ev.defaultPrevented) { ev.preventDefault(); ev.dataTransfer.dropEffect = "none"; } });
  addEventListener("drop", ev => {
    if (drop.hidden) { if (!mine && !ev.defaultPrevented) ev.preventDefault(); return; }       // a file dropped here must not replace the page
    ev.preventDefault();
    const text = (ev.dataTransfer.getData("text/uri-list") || ev.dataTransfer.getData("text/plain") || "").split(/\r?\n/).map(t => t.trim()).filter(t => t && t[0] !== "#").slice(0, 50).join("\n");
    over();
    if (text) G.take(text.slice(0, 8000));
  });

  // ==== "Your album is ready" =============================================================================
  let wasCloud = false, wasFound = false, was = null;                // how each download stood the last time
  const FOUND = 999999999;                                           // what came from other sites has no number of its own, and Windows' message carries digits only
  const working = s => s === "waiting" || s === "downloading";
  function play(id) { if (String(id) === "0") return G.playCloud(); if (String(id) === String(FOUND)) return G.playFound(); const it = ((MD.state() || {}).queue || []).find(q => String(q.id) === String(id)); if (it && it.landed) G.play(it); }
  const WHAT = { track: "song", album: "album", playlist: "playlist", artist: "artist", songs: "songs" };
  function ready(it) {
    if (!it.landed) return;
    if (it.landed > 1 || it.one || it.song || !it.id || it.id === FOUND || !it.todo && it.kind !== "songs") return tell(it);
    // one song out of a longer list: say which one
    kit.go("getting/songs", { id: it.id }).then(a => { const got = (a.rows || []).filter(s => s.state === "done"); return got.length === 1 ? got[0] : null; }).catch(() => null)
      .then(song => tell(song ? Object.assign({}, it, { song: song.id, name: song.title, by: (song.artists || []).join(", ") }) : it));
  }
  function tell(it) {
    const left = (it.todo || 0), word = it.song || it.landed === 1 && (it.total <= 1 || left) ? "song" : WHAT[it.kind] || "music", title = "Your " + word + (word === "songs" ? " are" : " is") + " ready";      // one landed and others didn't: one song is ready, not "your songs"
    const line = [it.name || it.latest, it.by && it.by !== it.name ? "by " + it.by : ""].filter(Boolean).join(" ") + (left ? ". " + plural(left, it.song ? "other song" : "song") + " couldn't be downloaded." : "");
    if (document.hasFocus()) {
      if (/^(download|activity)$/.test(body.dataset.page) || body.classList.contains("np-on")) return;       // you can see it there
      const s = show("ready", "note", title, line, [btn("Show", () => { hide(); goTo("download"); }), btn("Play", () => { hide(); play(it.id); }, { main: true, icon: "play" })], 12000);
      const art = it.cover || ""; if (art) s.c.set(/^https?:/.test(art) ? G.address(art) : art); else if (it.song || it.one) s.c.set(G.bySong(it.song || it.one));
      return;
    }
    if (inApp()) { window.open("/nightsung/toast?" + new URLSearchParams({ title, line, id: String(it.id), cover: /^https:/.test(it.cover || "") ? G.address(it.cover) : it.song || it.one ? G.bySong(it.song || it.one) : "" })); return; }
    if ("Notification" in window && Notification.permission === "granted") { const n = new Notification(title, { body: line, tag: "ready-" + it.id }); n.onclick = () => { window.focus(); play(it.id); n.close(); }; }
  }
  MD.draws.push(() => {
    const s = MD.state();
    if (!s || !MD.connected()) return;
    const now = new Map((s.queue || []).map(it => [it.id, it.status]));
    if (was && options().tell_ready) (s.queue || []).forEach(it => { if (working(was.get(it.id)) && !working(it.status) && it.status !== "cancelled") ready(it); });
    const c = (kit.more() || {}).scdl, on = !!c && c.status === "running";                  // SoundCloud has its own line
    if (wasCloud && !on && c && c.landed && options().tell_ready) ready({ id: 0, landed: c.landed, total: c.landed, kind: "", name: MD.kept("cloud-name", "") || c.told || "From SoundCloud", cover: MD.kept("cloud-cover", "") });
    const f = (kit.more() || {}).find, fOn = !!f && f.status === "running";                // and so have songs from other sites
    if (wasFound && !fOn && f && f.landed && options().tell_ready) ready({ id: FOUND, landed: f.landed, total: f.landed, kind: "", name: MD.kept("find-name", "") || "From other sites", cover: MD.kept("find-cover", "") });
    wasCloud = on; wasFound = fOn; was = now;
  });

  // ==== In Settings ===========================================================================================
  const part = el("section", "choices");
  part.append(el("h3", "", "Small offers"), MD.switchRow("offer_links", "Offer links I copied", "Copy a Spotify or SoundCloud link, open Nightsung, and it asks if you want it."), MD.switchRow("tell_ready", "Tell me when music is ready", "A Windows message with a Play button, when you're doing something else."));
  $("controlRows").append(part);
  MD.offers = { play, offer, ready, hide };
  if (inApp()) setTimeout(spotLink, 1500);
})();
