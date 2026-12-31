// Settings > About: which version this is, what's new in it, the newest one, whether it updates by itself, and going back to an older one.
// updater.py reads the versions from GitHub and puts them in.
(function () {
  "use strict";
  const MD = window.MD, kit = MD && MD.kit;
  if (!kit || window.ON_PHONE || !MD.served) return;
  const { $, el, icon, put, toast, lost, sure } = MD, { go, more, btn, wait } = kit;
  const upd = () => (more() || {}).update || {}, plain = t => String(t || "").replace(/^v/, ""), parts = t => plain(t).split(".").map(Number);
  const older = (a, b) => { const x = parts(a), y = parts(b); for (let i = 0; i < 3; i++) if (x[i] !== y[i]) return x[i] < y[i]; return false; };
  const dated = d => d ? new Date(d + "T12:00").toLocaleDateString(undefined, { year: "numeric", month: "long", day: "numeric" }) : "";
  let S = null, rows = null, asking = false, trouble = "", open = new Set(), all = false;

  /** The words that go with a version, from GitHub: headings, lists and bold. How to install it is left out. */
  function notes(text) {
    const box = el("div", "ab-notes"); let ul = null, skip = false, code = false;
    const line = (n, t) => { t.split(/(\*\*[^*]+\*\*|`[^`]+`)/).forEach(b => { if (/^\*\*/.test(b)) n.append(el("b", "", b.slice(2, -2))); else n.append(b.replace(/^`|`$/g, "")); }); return n; };
    String(text || "").split(/\r?\n/).forEach(t => {
      if (/^```/.test(t)) { code = !code; return; }
      if (code) return;
      const h = /^#+\s*(.+)/.exec(t);
      if (h) { skip = /^(get it|install|download)/i.test(h[1]); ul = null; if (!skip) box.append(el("h4", "", h[1])); return; }
      if (skip || !t.trim()) return;
      const li = /^\s*[-*]\s+(.+)/.exec(t);
      if (li) { if (!ul) box.append(ul = el("ul")); ul.append(line(el("li"), li[1])); } else { ul = null; box.append(line(el("p"), t)); }
    });
    if (!box.children.length) box.append(el("p", "grey", "No notes for this version."));
    return box;
  }
  function read(again) {
    if (asking) return; asking = true; trouble = "";
    go("update/versions", { again: !!again }).then(r => { rows = r.rows || []; trouble = r.ok === false ? r.message : ""; if (rows.length && !open.size) open.add(rows[0].tag); }).catch(() => { trouble = "The list couldn't be read. Try again."; }).then(() => { asking = false; S.sign = ""; draw(); });
  }
  function change(v) {
    const u = upd(), back = older(v.tag, u.now), name = plain(v.tag);
    sure((back ? "Go back to version " : "Update to version ") + name + "?", back ? "Nightsung closes and opens again as version " + name + ". What came after it is gone until you update again, and updating by itself is switched off, so it stays there. Your music isn't touched, and your settings, playlists and likes are copied first, to be safe."
      : "Nightsung closes and opens again in a few seconds. Your music, settings and playlists stay.", back ? "Go back" : "Update")
      .then(y => { if (y) go("update/go", { tag: v.tag }).then(r => { if (r && r.message) toast(r.message); }).catch(lost); });
  }
  function row(v, i) {
    const u = upd(), mine = plain(v.tag) === u.now, li = el("li"), head = el("div", "ab-head"), t = el("button", "ab-open"), on = open.has(v.tag), w = el("span");
    t.type = "button"; t.setAttribute("aria-expanded", on); w.append(el("b", "", "Version " + plain(v.tag)), el("span", "grey", dated(v.date))); t.append(icon("chev"), w);
    t.addEventListener("click", () => { on ? open.delete(v.tag) : open.add(v.tag); S.sign = ""; draw(); });
    head.append(t);
    if (mine) head.append(el("span", "ab-mine", "You have this one")); else if (!u.dev) { const b = btn(older(v.tag, u.now) ? "Go back to this" : "Update to this", () => change(v)); b.disabled = busy(); head.append(b); }
    li.append(head); if (on) li.append(notes(v.notes)); return li;
  }
  const busy = () => ["checking", "fetching", "restarting"].includes(upd().status);
  function build() {
    const box = $("controlRows"); if (S || !box || !box.children.length || !more()) return;
    const about = el("section", "choices"), top = el("div", "ab-top"), logo = el("span", "ab-logo"), words = el("div", "grow"), name = el("b", "", "Nightsung"), says = el("p", "grey"), main = btn("Check for updates", () => {
      const u = upd(); if (u.newer && !u.dev) wait(main, "Starting…", () => go("update/now", {})).then(r => r && r.message && toast(r.message)).catch(lost);
      else { go("update/check", {}).then(r => r && r.message && toast(r.message)).catch(lost); read(true); }
    }, { main: true });
    const mark = el("img"); mark.src = "icon.svg"; mark.alt = ""; logo.append(mark); says.setAttribute("role", "status");
    words.append(name, says); top.append(logo, words, main);
    const page = el("a", "btn", "Its page on GitHub"); page.href = "https://github.com/Luvkit222/nightsung"; page.target = "_blank"; page.rel = "noopener noreferrer";
    const bug = el("a", "btn", "Report a problem"); bug.href = page.href + "/issues"; bug.target = "_blank"; bug.rel = page.rel;
    const links = el("div", "ab-links"); const chat = el("a", "btn", "Chat on Discord"); chat.href = "https://discord.gg/cEKeZqtp22"; chat.target = "_blank"; chat.rel = page.rel; links.append(chat, page, bug);
    about.append(el("h3", "", "About Nightsung"), top, MD.switchRow("auto_update", "Update by itself", "New versions download in the background and go in the next time you close Nightsung. Off: you choose when."), links);
    const list = el("section", "choices"), ul = el("ul", "ab-list"), say = el("p", "grey set-note"), rest = btn("Show older versions", () => { all = true; S.sign = ""; draw(); });
    list.append(el("h3", "", "What's new"), say, ul, rest);
    box.append(about, list); S = { name, says, main, ul, say, rest, sign: "" }; if (MD.newSettings) MD.newSettings();
  }
  function draw() {
    build(); if (!S) return;
    const u = upd(); if (!u.now) return;
    put(S.name, "Nightsung " + u.now);
    put(S.says, u.dev ? "The copy the app is built from. It doesn't update itself." : u.status === "checking" ? "Looking for a newer version…" : u.told || (u.newer ? "Version " + plain(u.latest) + " is out." : "Made by Luvkit. Free, and open to everyone."));
    if (!S.main.querySelector(".spin")) put(S.main, u.newer && !u.dev ? (u.staged ? "Restart to update" : "Update now") : "Check for updates");
    S.main.disabled = busy();
    if (document.body.dataset.page === "controls" && document.body.dataset.setCat === "about" && !rows && !asking && !trouble) read();
    const sign = [u.now, u.status, asking, trouble, rows && rows.length, all].join("|"); if (sign === S.sign) return; S.sign = sign;
    put(S.say, asking && !rows ? "Reading the versions from GitHub…" : trouble || "Every version that's on GitHub. You can go back to an older one if something doesn't work for you."); S.say.classList.toggle("warn-text", !!trouble);
    const show = (rows || []).filter((v, i) => all || i < 4 || plain(v.tag) === u.now); S.ul.replaceChildren(...show.map(row)); S.rest.hidden = !rows || show.length === rows.length;
  }
  MD.draws.push(draw); document.addEventListener("md-page", () => setTimeout(draw)); document.addEventListener("click", ev => { if (ev.target.closest && ev.target.closest(".set-tabs")) { trouble = ""; setTimeout(draw); } });
  MD.about = () => { MD.goTo("controls"); const b = document.querySelector('.set-tabs [data-cat="about"]'); if (b) b.click(); };
})();
