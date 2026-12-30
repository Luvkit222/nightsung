// Organize › Lyrics: words that light up in time for every song in the library, worked out in the
// background a few songs at a time. all_words.py answers it.
(function () {
  "use strict";
  const MD = window.MD, lib = MD && MD.lib, kit = MD && MD.kit;
  if (!lib || !kit) return;
  const { el, put, num, toast, lost, sure, ask, served, makeGroup, songText } = MD;
  const { btn, label, wait, section, go, more, busyBar, right } = kit;
  const body = document.body;

  const L = section("for-organize part-lyrics", "Lyrics for everything", right);
  put(L.line, "Words that light up in time, for every song you have");
  const how = el("ol", "steps grey");
  [["Takes the voice out", " of each song, so the music doesn't get in the way."],
   ["Writes down what's sung", ", with the time of every word."],
   ["Checks it", " against the words found online. An AI helper, if you've chosen one, fixes misheard words and says when it isn't sure."],
   ["Saves the words beside the song", ". Words you already have are never replaced."]]
    .forEach(([b, rest]) => { const li = el("li"); li.append(el("b", "", b), rest); how.appendChild(li); });
  const note = el("p", "grey small", "The AI helper doesn't hear the song itself: it reads what was heard and the words found online. "
    + "Listening and writing happen on this PC. To find words, each song's title, artist and length are sent to lrclib.net and YouTube Music. It works a few songs at a time, at low priority so the PC stays quick. A big library takes days, and it carries on where it left off.");

  const setup = el("div", "callout"), setupSay = el("p"), setupGo = btn("Set up", () => sure("Set up lyric sync?", "It's a one-time download of about 840 MB, kept on this PC. Your music never leaves this PC.", "Download").then(y => y && ask("/api/more/sync/setup", {})), { main: true, icon: "down" });
  setupGo.classList.add("pc-only");
  setup.append(setupSay, setupGo);
  const aiTip = el("p", "grey small"), aiGo = btn("Choose an AI helper", () => MD.settings("aiPart"));
  aiTip.append("No AI helper is chosen, so words are only checked against the ones found online. ", aiGo);

  const deep = el("label", "tick"), deepBox = el("input");
  deepBox.type = "checkbox";
  deep.append(deepBox, el("span", "", "Also listen to songs that already have timed words online, to double-check them (much slower)"));
  const goBtn = btn("Start", () => wait(goBtn, "Starting…", () => go("allwords/start", { thorough: deepBox.checked })).then(r => { if (!r.ok && r.message) toast(r.message); }), { main: true, icon: "play" });
  const stopBtn = btn("Stop", () => go("allwords/stop", {}).catch(lost), { icon: "stop" });
  const overBtn = btn("Look at every song again", () => sure("Look at every song again?", "It forgets which songs it has looked at. Words already saved stay as they are.", "Start over").then(y => y && go("allwords/over", {}).then(r => { if (!r.ok) toast(r.message); }).catch(lost)), { icon: "again" });
  const row = el("div", "tools"); row.append(goBtn, stopBtn, overBtn);

  const live = el("div", "live"), liveSay = el("p"), bar = busyBar();
  bar.classList.remove("unknown");
  live.append(liveSay, bar);
  const told = el("p", "says");
  const mend = el("p", "grey small", "Couldn't be read: the song file is damaged or too odd to listen to. Couldn't be saved: the drive was full or the folder can't be written to. 'Look at every song again' tries them again.");
  mend.hidden = true;
  const counts = el("div", "chips-in");
  const box = el("div", "groups");
  L.s.append(how, note, setup, aiTip, deep, row, live, told, counts, mend, box);

  const unsure = makeGroup(box, { icon: "alert", title: "Worth a look", about: "Songs where the words may be wrong. Play one to check, then press 'These look right'.", open: true, warn: true,
    list: "/api/more/allwords/list", body: {}, search: true, pick: true,
    row: (r, li) => songText(li, r.title, r.artist, r.why),
    items: r => { const s = lib.find(r.file); return s ? [{ icon: "play", words: "Play it with its words", run: () => lib.start([s], 0) }] : []; },
    buttons: [{ main: false, all: true, icon: "check", one: "The words look right", label: n => n ? "These look right" : "They all look right",
      run: ids => go("allwords/fine", ids ? { ids } : {}).catch(lost) }] });

  const NAMES = { had: "Had them already", online: "From online", ai: "Checked by AI", words: "Words you had, now timed", ear: "Written by ear",
    none: "No words found", long: "Too long (a mix)", skip: "Left alone", failed: "Couldn't be read", unsaved: "Couldn't be saved" };
  const ahead = s => !s ? "" : s < 90 ? "about a minute" : s < 5400 ? "about " + Math.round(s / 60) + " minutes" : s < 172800 ? "about " + Math.round(s / 3600) + " hours" : "about " + Math.round(s / 86400) + " days";
  let shownRun = -1, sign = "";

  function draw() {
    const m = more();
    if (!m || !m.allwords || body.dataset.page !== "organize" || body.dataset.part !== "lyrics") return;
    const v = m.allwords, s = m.sync, busy = v.status !== "idle";
    setup.hidden = v.ready;
    put(setupSay, s.status === "setup" ? s.step + " " + Math.round((s.p || 0) * 100) + "%" : window.ON_PHONE ? "This needs lyric sync. Set it up on the PC: Settings, Playback & lyrics, Set up." : "This needs lyric sync, a one-time download of about 840 MB.");
    setupGo.disabled = s.status === "setup";
    aiTip.hidden = v.ai || !v.ready;
    deep.hidden = !v.ready; deepBox.disabled = busy;
    if (!busy) deepBox.checked = v.thorough;
    goBtn.hidden = busy || !v.ready; stopBtn.hidden = v.status !== "running"; overBtn.hidden = busy || !v.done;
    if (!goBtn.disabled) label(goBtn, v.done && v.todo ? "Carry on" : "Start", "play");
    live.hidden = !busy;
    if (busy) {
      const total = v.total || 0;
      put(liveSay, [v.step, v.title ? "“" + v.title + "”" : "", total ? num(v.at) + " of " + num(total) + " songs" : "", v.left ? ahead(v.left) + " left" : ""].filter(Boolean).join(" · "));
      bar.firstChild.style.transform = "scaleX(" + (total ? Math.min(1, v.at / total) : 0) + ")";
    }
    put(told, busy ? "" : v.told); told.hidden = busy || !v.told;
    told.classList.toggle("warn-text", !!v.problem);
    const bad = !!(v.counts.failed || v.counts.unsaved);
    mend.hidden = !bad;
    const sig = JSON.stringify(v.counts);
    if (sig !== sign) {
      sign = sig;
      counts.replaceChildren(...Object.keys(NAMES).filter(k => v.counts[k]).map(k => el("span", "chip quiet" + (k === "failed" || k === "unsaved" ? " warn-text" : ""), NAMES[k] + ": " + num(v.counts[k]))));
    }
    unsure.update(v.unsure, "u" + v.unsure + "|" + v.run, shownRun !== v.run && shownRun === -1);
    shownRun = v.run;
  }
  if (!served) { L.s.hidden = true; return; }
  MD.draws.push(draw);
  document.addEventListener("md-page", draw);
})();
