// Health › Problems and "Is everything working?": anything that went wrong, in plain words, with a
// button that goes where it can be fixed, and a quick check of what the app needs. doctor.py answers the check.
(function () {
  "use strict";
  const MD = window.MD, kit = MD && MD.kit;
  if (!kit) return;
  const { el, put, num, served, goTo, sure, ask, plural } = MD;
  const { btn, wait, go, more } = kit;
  const body = document.body, page = document.querySelector("section.for-health");
  if (!page || !served) return;

  // Problems go at the top, and only show when there are some; the check sits under the score
  const probBox = el("div", "doctor"), box = el("div", "doctor"), probHead = el("h3", "", "Problems"), probList = el("ul", "doc-list");
  probBox.hidden = true;
  const checkHead = el("div", "doc-head"), checkWords = el("div", "grow"), checkList = el("ul", "doc-list"), checkSaid = el("p", "grey small");
  checkWords.append(el("h3", "", "Is everything working?"), checkSaid);
  put(checkSaid, "Checks the internet, Spotify, YouTube Music, the download engine, your music folder and more. Nothing is changed by looking.");
  const runBtn = btn("Run a check", () => check(), { main: true, icon: "again" });
  checkHead.append(checkWords, runBtn);
  probBox.append(probHead, probList);
  box.append(checkHead, checkList);
  page.insertBefore(probBox, page.querySelector(".head").nextSibling);
  page.appendChild(box);

  const settings = id => () => MD.settings(id);
  const FIX = {
    setup: ["Set it up", settings("engBtn")],
    folder: ["Choose the folder", settings("changeBtn")],
    ai: ["AI helper settings", settings("aiPart")],
    sync: ["Set up", () => sure("Set up lyric sync?", "It's a one-time download of about 840 MB, kept on this PC. Your music never leaves this PC.", "Download").then(y => y && ask("/api/more/sync/setup", {}))],
  };
  if (window.ON_PHONE) ["setup", "folder", "sync"].forEach(k => { FIX[k] = []; });      // done on the PC, so a phone says what's wrong and no more
  const MARK = { true: ["ok", "✓", "Fine"], false: ["bad", "!", "Needs a look"], null: ["info", "i", "Just so you know"] };

  function row(ok, name, said, fixWords, fixRun) {
    const li = el("li", "doc " + MARK[ok][0]), mark = el("span", "doc-mark", MARK[ok][1]), words = el("div", "grow");
    mark.title = MARK[ok][2]; mark.setAttribute("aria-label", MARK[ok][2]);
    words.append(el("b", "", name), el("span", "grey", said));
    li.append(mark, words);
    if (fixWords) li.appendChild(btn(fixWords, fixRun));
    return li;
  }

  // ---- Is everything working? --------------------------------------------------------------
  let lastCheck = null;
  function check() {
    checkList.replaceChildren(kit.busyBar());
    return wait(runBtn, "Checking…", () => go("check", {})).then(r => {
      if (!r.ok || !Array.isArray(r.rows)) { checkList.replaceChildren(row(false, "The check didn't finish", r.message || "The app's engine didn't answer. Try again; if it keeps happening, close the app and open it again.")); return; }
      lastCheck = new Date();
      const bad = r.rows.filter(x => x.ok === false).length;
      put(checkSaid, (bad ? plural(bad, "thing") + " need" + (bad === 1 ? "s" : "") + " a look." : "Everything the app needs is working.") +
        " Checked at " + lastCheck.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }) + ".");
      checkSaid.classList.toggle("warn-text", !!bad);
      checkList.replaceChildren(...r.rows.map(x => { const f = x.fix && FIX[x.fix]; return row(x.ok, x.name, x.said, f && f[0], f && f[1]); }));
    });
  }

  // ---- Problems: anything that stopped with an error -----------------------------------------
  function problems() {
    const s = MD.state() || {}, m = more() || {}, out = [];
    const job = (v, name, pageName, part) => { if (v && v.error && v.status !== "running") out.push([name, v.error, pageName, part]); };
    if (s.setup && s.setup.state === "needs") out.push(["Download engine", "Missing: " + (s.setup.missing || []).join(", ") + ". Nothing can download until it's set up" + (window.ON_PHONE ? " on the PC." : "."), "fix", "setup"]);
    const failed = (s.failed || []).length;
    if (failed) out.push(["Downloads", plural(failed, "song") + " couldn't be downloaded.", "download"]);
    job(s.library, "Reading your music", "library");
    job(s.match, "Comparing with Spotify", "organize", "match");
    job(m.cloud, "Comparing with SoundCloud", "organize", "match");
    job(m.elsewhere, "Music match", "organize", "match");
    job(s.cleanup, "Tidy up", "organize", "clean");
    job(m.sweep, "Checking your artists", "organize", "gaps");
    job(m.new, "New releases", "organize", "new");
    job(m.checkup, "Folder check-up", "organize", "folders");
    job(m.smart, "Smart sort", "organize", "smart");
    job(m.lost, "Unreleased", "organize", "lost");
    job(m.scdl, "SoundCloud download", "download");
    job(m.find, "Getting a song from another site", "download");
    job(m.backup, "Backup", "controls");
    job(m.sync, "Lyric sync", "library");
    return out;
  }
  let probSign = "";
  MD.draws.push(drawProblems);
  document.addEventListener("md-page", drawProblems);
  function drawProblems() {
    if (body.dataset.page !== "health") return;
    const list = problems(), sign = JSON.stringify(list);
    if (sign === probSign) return;
    probSign = sign;
    probBox.hidden = !list.length;
    put(probHead, list.length === 1 ? "1 problem" : num(list.length) + " problems");
    probList.replaceChildren(...list.map(([name, why, where, part]) => where === "fix"
      ? row(false, name, why, FIX[part][0], FIX[part][1])
      : row(false, name, why, "Go there", () => goTo(where, part))));
  }
})();
