// Music match: one box for a Spotify, SoundCloud or Apple Music link, or a song or artist's name.
// Spotify and SoundCloud links go to their own checks; Apple Music and names are checked here.
(function () {
  "use strict";
  const MD = window.MD, K = MD && MD.kit;
  if (!K) return;
  const { $, el, put, plural, num, toast, lost, ask, served, makeGroup, songText } = MD;
  const { btn, busyBar, section, go, more, songsWord, right, calm } = K;
  const part = (...x) => x.filter(Boolean).join(" · ");
  const near = node => node && node.scrollIntoView({ behavior: calm.matches ? "auto" : "smooth", block: "start" });

  // ---- what's in the box ------------------------------------------------------------------
  function kindOf(text) {
    const t = text.trim();
    if (!t) return "";
    if (/^(?:https?:\/\/)?(?:open|play)\.spotify\.com\/|^spotify:/i.test(t)) return "spotify";
    if (/^(?:https?:\/\/)?(?:www\.|m\.|on\.)?soundcloud\.com\//i.test(t)) return "soundcloud";
    if (/^(?:https?:\/\/)?(?:[\w-]+\.)*apple\.com\//i.test(t)) return "apple";
    if (/^(?:https?:\/\/|www\.)\S+$/i.test(t)) return "other";
    return "name";
  }
  const SAYS = { spotify: "Spotify link", soundcloud: "SoundCloud link", apple: "Apple Music link", name: "Search Spotify", other: "Not a link I know" };

  // ---- the box, at the top of the tab ------------------------------------------------------
  const box = el("section", "panel for-organize part-match mm-box"), row = el("div", "mm-row"), input = el("input", "find"), chip = el("span", "chip mm-chip"), say = el("p", "says");
  input.type = "text"; input.spellcheck = false; input.autocomplete = "off";
  input.placeholder = "Paste a Spotify, SoundCloud or Apple Music link, or type a song or artist";
  input.setAttribute("aria-label", "A link, or a song or artist");
  say.setAttribute("role", "status");
  const goBtn = btn("Compare", () => start(), { main: true, icon: "look" });
  row.append(input, chip, goBtn);
  box.append(el("h2", "", "Music match"), el("p", "grey hint", "See what you already have and what's missing. Nothing on your PC is moved or changed until you say so."), row, say);
  chip.hidden = true;
  const spotPanel = $("spotLinks") && $("spotLinks").closest("section");
  if (spotPanel) spotPanel.before(box);
  input.addEventListener("input", () => { const k = kindOf(input.value); chip.hidden = !k; put(chip, SAYS[k] || ""); chip.classList.toggle("warn", k === "other"); put(say, ""); });
  input.addEventListener("keydown", ev => { if (ev.key === "Enter") start(); });

  function start() {
    const text = input.value.trim(), k = kindOf(text);
    put(say, ""); say.classList.remove("warn");
    if (!text) { input.focus(); return; }
    if (k === "other") { put(say, "That link isn't from Spotify, SoundCloud or Apple Music."); say.classList.add("warn"); return; }
    if (k === "spotify") {
      const links = $("spotLinks"), lines = links.value.split(/\n/).map(x => x.trim()).filter(Boolean);
      if (!lines.includes(text)) links.value = [...lines, text].join("\n");
      $("compareBtn").click(); input.value = ""; chip.hidden = true;
      put(say, "Comparing your Spotify links. The results are below.");
      return near($("match"));
    }
    if (k === "soundcloud") {
      const link = document.querySelector('input[aria-label="SoundCloud link"]');
      if (!link) { put(say, "The SoundCloud check isn't ready yet. Try again in a moment."); return; }
      link.value = text; link.dispatchEvent(new Event("input"));
      const b = link.parentElement.querySelector("button"); if (b) b.click();
      input.value = ""; chip.hidden = true;
      put(say, "Comparing the SoundCloud page. The results are below.");
      return near(link.closest("section"));
    }
    goBtn.disabled = true;
    go("elsewhere/start", { text }).then(r => {
      goBtn.disabled = false;
      if (!r.ok) { put(say, r.message); say.classList.add("warn"); return; }
      near(E.s);
    }).catch(() => { goBtn.disabled = false; lost(); });
  }

  // ---- results for Apple Music and names -----------------------------------------------------
  const E = section("for-organize part-match is-new mm-results", "Music match", right, $("match"));
  const bar = el("div", "live prog"), top = el("div", "pace-top"), step = el("span", "grow"), meter = busyBar();
  top.append(step, btn("Stop", () => go("elsewhere/stop", {}).catch(lost))); bar.append(top, meter); bar.hidden = true;
  const err = el("p", "why"), note = el("p", "grey note"), sum = el("div", "mm-sum"), groupsBox = el("div", "groups"), whole = el("div", "mm-whole");
  E.s.append(bar, err, note, sum, whole, groupsBox); err.hidden = note.hidden = true;
  const both = (r, li) => songText(li, r.title + " by " + r.artist, r.file ? "You have: " + r.file.split("/").join(" › ") : "", r.why || "");
  const decide = same => (ids, g) => go("elsewhere/decide", { same, rows: g.rows.filter(r => !ids || ids.includes(r.id)).map(r => ({ id: r.id, file: r.file })) });
  const group = (which, pic, title, about, o) => makeGroup(groupsBox, Object.assign({ icon: pic, title, about, list: "/api/more/elsewhere/list", body: { which }, search: true, pick: true,
    row: (r, li) => songText(li, r.title, r.artist, r.seconds ? Math.floor(r.seconds / 60) + ":" + String(r.seconds % 60).padStart(2, "0") : ""), file: which === "ask" || which === "both" }, o));
  const groups = {
    missing: group("missing", "down", "Missing", "Not on this PC yet.", { open: true, note: () => "Each comes from Spotify when the same song is there, with its cover. If not, from YouTube Music or another site.", buttons: [
      { main: true, all: true, one: "Get it", icon: "down", label: (n, g) => n ? "Get " + songsWord(n) : g.find ? "Get these" : "Get all missing", run: ids => ask("/api/more/elsewhere/get", ids ? { ids } : {}) },
      { one: "Not interested", icon: "cross", label: () => "Not interested", run: ids => go("elsewhere/ignore", { ids: ids || undefined, on: true }) }] }),
    ask: group("ask", "alert", "Close match?", "You have something close. Is it the same song?", { warn: true, open: true, row: both, buttons: [
      { main: true, one: "They're the same", icon: "check", label: () => "They're the same", run: decide(true) }, { one: "Not the same", icon: "cross", label: () => "Not the same", run: decide(false) }] }),
    both: group("both", "check", "You have it", "Already on this PC.", { pick: false, row: both }),
    ignored: group("ignored", "cross", "Not interested", "You said no to these.", { buttons: [{ one: "Put it back", icon: "back", label: () => "Put back", run: ids => go("elsewhere/ignore", { ids: ids || undefined, on: false }) }] })
  };
  let opened = null;
  function draw() {
    const m = more(), x = m && m.elsewhere;
    if (!x) { E.s.hidden = true; return; }
    const on = x.status === "running", c = x.counts;
    E.s.hidden = !on && !c && !x.error;
    goBtn.disabled = on;
    put(E.title, x.kind === "name" ? "Search results" : x.kind === "apple" ? "From Apple Music" : "Music match");
    put(E.line, c ? part(x.name, songsWord(c.all), x.when ? "Checked at " + x.when : "") : "");
    bar.hidden = !on; put(step, x.step || "");
    meter.classList.toggle("unknown", !x.total); meter.firstChild.style.transform = x.total ? "scaleX(" + Math.min(1, x.at / x.total) + ")" : "";
    err.hidden = !x.error; put(err, x.error);
    const told = [x.told, x.notes].filter(Boolean).join(" "); note.hidden = !told; put(note, told);
    groupsBox.hidden = !c;
    if (!c) { sum.replaceChildren(); whole.replaceChildren(); return; }
    const have = c.both || 0, sig = [x.run, have, c.missing, c.ask].join("|");
    if (sum.dataset.sig !== sig) {
      sum.dataset.sig = sig;
      const good = !c.missing && !c.ask, share = c.all ? have / c.all : 0, m2 = el("div", "meter"), fill = el("i");
      m2.appendChild(fill); fill.style.transform = "scaleX(" + share.toFixed(3) + ")";
      sum.replaceChildren(el("b", "", good ? "You have every one" : num(have) + " of " + num(c.all) + " are on this PC"),
        el("span", "grey", [c.missing ? num(c.missing) + " missing" : "", c.ask ? num(c.ask) + " to check" : ""].filter(Boolean).join(", ")), m2);
      // a name that is an artist: offer their whole catalogue too
      whole.replaceChildren();
      const words = (x.name || "").replace(/^“|”$/g, "").trim().toLowerCase();
      if (x.kind === "name" && words && MD.checkArtist) {
        const b = btn("See everything they've released", () => MD.checkArtist(x.name.replace(/^“|”$/g, "")), { icon: "spark" });
        b.hidden = true; whole.appendChild(b);
        go("elsewhere/list", { which: "missing" }).then(r => go("elsewhere/list", { which: "both" }).then(r2 => {
          const rows = [...(r.rows || []), ...(r2.rows || [])];
          b.hidden = !rows.some(s => String(s.artist || "").toLowerCase().split(/\s*,\s*/).includes(words));
        })).catch(() => {});
      }
    }
    Object.keys(groups).forEach(k => groups[k].update(c[k] || 0, "run" + x.run, opened === null));
    opened = x.run;
  }
  MD.draws.push(draw);
  document.addEventListener("md-page", draw);
  if (served) draw();
})();
