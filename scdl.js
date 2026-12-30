// Songs straight from SoundCloud (scdl does the downloading): one song, a playlist, or a profile's
// uploads, likes, playlists or reposts. The card sits on the Download page, under Add music.
(function () {
  "use strict";
  const MD = window.MD, K = MD && MD.kit;
  if (!K) return;
  const { $, el, put, lost, toast, plural } = MD;
  const { btn, wait, busyBar, go, more, newer } = K;
  const links = $("links"), addPanel = links && links.closest("section");
  if (!addPanel) return;

  const KINDS = [["uploads", "Uploads"], ["likes", "Likes"], ["playlists", "Playlists"], ["reposts", "Reposts"], ["all", "Everything"]];
  const PAGES = { likes: "likes", tracks: "uploads", "popular-tracks": "uploads", reposts: "reposts", sets: "playlists", albums: "playlists" };

  /** What a link is, the same way the app reads it: "track", "set", "profile", "short", or "" with why not. */
  function kindOf(text) {
    text = text.trim().replace(/^[<"']+|[>"']+$/g, "");
    if (!text) return { kind: "" };
    if (!/^https?:\/\//i.test(text)) text = "https://" + text;
    let u; try { u = new URL(text); } catch (e) { return { kind: "", why: "That isn't a SoundCloud link I can read." }; }
    const host = u.hostname.toLowerCase().replace(/^(www|m)\./, "");
    if (host === "on.soundcloud.com") return { kind: "short" };
    if (host !== "soundcloud.com") return { kind: "", why: "That isn't a SoundCloud link." };
    const parts = u.pathname.split("/").filter(Boolean);
    if (!parts.length) return { kind: "" };
    if (parts.length === 1 || (parts.length === 2 && PAGES[parts[1]])) return { kind: "profile", page: parts.length === 2 ? PAGES[parts[1]] : "" };
    return { kind: parts[1] === "sets" ? "set" : "track" };
  }

  MD.scdl = { kindOf, KINDS };             // for the one box on the Download page (get.js)

  // ---- the card ---------------------------------------------------------------------------
  const card = el("section", "panel for-download scdl-card"), head = el("div", "head");
  const title = el("h2", "grow"), tLabel = el("label", "", "From SoundCloud");
  tLabel.htmlFor = "scdlLink"; title.append(tLabel);
  const paste = btn("Paste", () => {
    if (!navigator.clipboard || !navigator.clipboard.readText) return link.focus();
    navigator.clipboard.readText().then(t => { if (t) { link.value = t.trim(); typed(); } }).catch(() => link.focus());
  }, { icon: "paste" });
  head.append(title, paste);
  const link = el("input", "scdl-link");
  link.id = "scdlLink"; link.type = "text"; link.placeholder = "https://soundcloud.com/…"; link.spellcheck = false; link.autocomplete = "off";
  link.setAttribute("aria-describedby", "scdlHint");
  const hint = el("p", "grey hint", "A link to a song, a playlist, or somebody's profile.");
  hint.id = "scdlHint";
  const check = el("p", "says");
  check.setAttribute("aria-live", "polite");

  // what to get from a profile
  const kinds = el("fieldset", "types scdl-kinds"), legend = el("legend", "", "From this profile, get");
  kinds.append(legend);
  KINDS.forEach(([value, words], i) => {
    const l = el("label"), r = el("input"); r.type = "radio"; r.name = "scdlKind"; r.value = value; if (!i) r.checked = true;
    l.append(r, el("span", "", words)); kinds.append(l);
  });
  kinds.hidden = true;
  const chosen = () => (kinds.querySelector("input:checked") || {}).value || "uploads";

  function switchRow(words, help, on) {
    const row = el("label", "switch scdl-opt"), box = el("input"), text = el("span", "grow");
    box.type = "checkbox"; box.setAttribute("role", "switch"); box.checked = on;
    text.append(el("b", "", words), el("small", "grey", help));
    row.append(box, el("i"), text);
    return [row, box];
  }
  const [bestRow, best] = switchRow("Best quality", "The artist's original file, when they allow it.", true);
  const [flacRow, flac] = switchRow("Keep lossless originals lossless", "Saves WAV or AIFF originals as FLAC. Bigger files.", false);
  const [skipRow, skip] = switchRow("Skip songs I already got from SoundCloud", "", true);
  best.addEventListener("change", () => { flacRow.hidden = !best.checked; });

  const getBtn = btn("Download", start, { main: true, icon: "down" });
  getBtn.classList.add("big");
  const install = btn("Install the SoundCloud downloader", () => wait(install, "Starting…", () => go("scdl/install", {})).then(r => { if (!r.ok && r.message) toast(r.message); }), { main: true, icon: "down" });
  install.classList.add("big", "pc-only"); install.hidden = true;
  const needs = el("p", "grey hint", "SoundCloud downloads use scdl, a free helper. It takes about a minute to add, once.");
  needs.hidden = true;

  // progress, with Stop
  const prog = el("div", "live prog scdl-prog"), pTop = el("div", "pace-top"), pWords = el("span", "grow"), bar = busyBar();
  pTop.append(pWords, btn("Stop", () => go("scdl/stop", {}).catch(lost)));
  prog.append(pTop, bar); prog.hidden = true;
  const told = el("p", "says"), why = el("p", "says warn");
  told.setAttribute("role", "status"); why.setAttribute("role", "alert");

  card.append(head, link, hint, check, kinds, bestRow, flacRow, skipRow, needs, install, getBtn, prog, told, why);
  addPanel.after(card);

  // ---- its line in Settings, under spotDL's "Download engine" -------------------------------
  const engPanel = $("engTitle") && $("engTitle").closest("section");
  const engRow = el("div", "engine scdl-engine"), engText = el("div", "grow"), engNote = el("span", "grey");
  engText.append(el("b", "", "SoundCloud downloader"), engNote);
  const engBtn = btn("Update", () => wait(engBtn, "Starting…", () => go("scdl/install", {}))
    .then(r => { if (!r.ok && r.message) toast(r.message); }));
  engBtn.classList.add("pc-only");
  engRow.append(engText, engBtn);
  const engSays = el("p", "says");
  engSays.setAttribute("role", "status");
  if (engPanel) engPanel.append(engRow, engSays);

  // ---- typing a link ----------------------------------------------------------------------
  let lastPage = "";
  function typed() {
    const k = kindOf(link.value);
    kinds.hidden = k.kind !== "profile";
    if (k.kind === "profile" && k.page && k.page !== lastPage) {
      const r = kinds.querySelector('input[value="' + k.page + '"]'); if (r) r.checked = true;
    }
    lastPage = k.page || "";
    put(check, k.why || (k.kind === "track" ? "One song." : k.kind === "set" ? "A playlist or album: every song on it." : k.kind === "short" ? "A short link: it gets what it points to." : ""));
    check.classList.toggle("warn", !!k.why);
  }
  link.addEventListener("input", typed);
  link.addEventListener("keydown", ev => { if (ev.key === "Enter") getBtn.click(); });

  function start() {
    const text = link.value.trim();
    put(why, ""); put(told, "");
    if (!text) { link.focus(); put(check, "Paste a link from SoundCloud first."); check.classList.add("warn"); return Promise.resolve(); }
    const k = kindOf(text);
    if (k.why) { link.focus(); return Promise.resolve(); }
    return wait(getBtn, "Starting…", () => go("scdl/start", { link: text, what: chosen(), original: best.checked, flac: best.checked && flac.checked, skip: skip.checked }))
      .then(r => { if (!r.ok && r.message) put(why, r.message); });
  }

  // ---- what the app says --------------------------------------------------------------------
  let seenRun = -1;
  function draw() {
    const m = more();
    if (!newer() || !m || !m.scdl) { card.hidden = engRow.hidden = engSays.hidden = true; return; }
    card.hidden = engRow.hidden = engSays.hidden = false;
    const s = m.scdl, on = s.status === "running";
    const fetching = on && /^Adding the SoundCloud/.test(s.step || "");
    put(engNote, fetching ? s.step : s.missing ? "Not added yet. Needed for SoundCloud links." : "scdl " + (s.version || ""));
    put(engBtn, s.missing ? "Add" : "Update");
    engBtn.disabled = on;
    engBtn.title = on && !fetching ? "You can update when SoundCloud isn't downloading." : "";
    put(engSays, on ? "" : s.error && /SoundCloud downloader/.test(s.error) ? s.error : /SoundCloud downloader/.test(s.told || "") ? s.told : "");
    engSays.classList.toggle("warn", !on && !!s.error);
    install.hidden = needs.hidden = !s.missing || on;
    getBtn.hidden = !!s.missing;
    getBtn.disabled = on;
    link.disabled = on;
    prog.hidden = !on;
    if (on) {
      put(pWords, s.step || "Working…");
      const total = s.total || 0, at = Math.max(0, (s.at || 1) - 1) + (s.p || 0) / 100;
      bar.classList.toggle("unknown", !(s.song && (total > 0)));
      bar.firstChild.style.transform = s.song && total ? "scaleX(" + Math.min(1, at / total) + ")" : "";
    }
    put(told, on ? "" : s.told || "");
    put(why, on ? "" : s.error || "");
    skipRow.querySelector("small").textContent = s.remembered ? "It remembers " + plural(s.remembered, "song") + " it got before." : "It remembers what it got, so a playlist can be topped up later.";
    if (s.run !== seenRun) { seenRun = s.run; if (!on && s.told && !s.error && /^Got /.test(s.told)) link.value = ""; }
  }
  MD.draws.push(draw);
  document.addEventListener("md-page", draw);
})();
