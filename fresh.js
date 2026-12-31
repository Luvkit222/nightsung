// New releases of one artist: a small part on their page, with a button that asks Spotify about them and nobody else. The check of
// everyone you have (Organize > New releases) isn't needed for it. releases.py does the asking.
(function () {
  "use strict";
  const MD = window.MD, lib = MD && MD.lib, kit = MD && MD.kit;
  if (!lib || !kit || !MD.served) return;
  const { el, put, plural, toast, lost } = MD, { go, more, btn } = kit, ONE = { Albums: "Album", EPs: "EP", Singles: "Single" };
  const plain = s => String(s || "").normalize("NFKC").toLowerCase().trim();
  let at = null;                              // {name, box, got, run, asked}
  const state = () => (more() || {}).new || {};
  const day = d => new Date(d + "T12:00").toLocaleDateString(undefined, { month: "short", day: "numeric" });
  const ago = t => { const m = Math.round((Date.now() / 1000 - t) / 60); return m < 2 ? "just now" : m < 60 ? m + " minutes ago" : m < 1440 ? plural(Math.round(m / 60), "hour") + " ago" : plural(Math.round(m / 1440), "day") + " ago"; };
  function read(a) { go("new/artist", { artist: a.name }).then(r => { if (at === a) { a.got = r; draw(true); } }).catch(() => {}); }
  function check(name) {
    go("new/start", { artist: name }).then(r => { if (r && r.ok === false) return toast(r.message); if (at && plain(at.name) === plain(name)) { at.asked = true; draw(true); } }).catch(lost);
  }
  function get(ids) { go("new/get", { ids }).then(r => toast(r && r.message || "They're on your download list.")).catch(lost); }
  function card(r) {
    const c = el("div", "a-card"), pic = el("div", "art"); pic.append(MD.icon("note"));
    if (r.cover) { const i = el("img"); i.alt = ""; i.src = "/api/pic?t=" + encodeURIComponent(MD.ART) + "&u=" + encodeURIComponent(r.cover); i.addEventListener("error", () => i.remove()); pic.append(i); }
    const b = btn(r.missing.length < r.total ? "Get the other " + r.missing.length : "Get it", () => get([r.id]), { icon: "down" }); b.classList.add("quiet", "small"); b.title = r.missing.slice(0, 12).join(", ");
    c.title = r.name; c.append(pic, el("div", "name", r.name), el("div", "by", day(r.date) + " · " + (ONE[r.kind] || "Release")), b); return c;
  }
  function draw(anyway) {
    const a = at; if (!a || !a.box.isConnected && !anyway) return;
    const s = state(), mine = s.status === "running" && plain(s.only) === plain(a.name), sign = [s.run, mine, s.status, s.error].join("|");
    if (!anyway && sign === a.sign) return;
    if (a.sign && a.was && !mine) read(a);                     // it's done: what did it find?
    a.sign = sign; a.was = mine;
    const g = a.got, line = el("div", "a-cat-line"), kids = [line], days = g && g.days || 60;
    if (mine) line.append(el("p", "a-wait", "Asking Spotify about " + a.name + "…"));
    else {
      const rows = g && g.rows || [];
      const words = a.asked && s.error ? s.error : !g ? "" : rows.length ? plural(rows.length, "new release") + " you don't have, from the last two months. Checked " + (g.at ? ago(g.at) : "before") + "."
        : !g.at ? "See if " + a.name + " put out something new in the last two months. Only this artist is checked." : !g.known ? "Spotify doesn't have an artist with exactly this name."
        : "Nothing new in the last two months that you don't have. Checked " + ago(g.at) + ".";
      line.append(el("p", "grey", words));
      if (rows.length > 1) line.append(btn("Get all " + rows.length, () => get(rows.map(r => r.id)), { main: true, icon: "down" }));
      const b = btn(g && g.at ? "Check again" : "Check for new releases", () => check(a.name), { icon: "bell", main: !(g && g.at) }); b.disabled = s.status === "running"; if (b.disabled) b.title = "It's checking " + (s.only || "all your artists") + " right now.";
      line.append(b);
      if (rows.length) { const c = el("div", "a-cards"); c.append(...rows.map(card)); kids.push(c); }
    }
    a.box.replaceChildren(...kids);
  }
  /** The part on an artist's page (library.js asks for it each time it draws the page). */
  MD.artistNews = (name, section) => {
    const sec = section("New releases"), box = el("div", "a-new"), old = at && at.name === name ? at : null;
    sec.classList.add("a-cat", "a-fresh"); sec.append(box); at = { name, box, got: old && old.got, sign: old && old.sign || "", was: old && old.was, asked: old && old.asked };
    if (!at.got) read(at);
    draw(true); return sec;
  };
  MD.artistNews.check = check;
  MD.draws.push(() => draw());
})();
