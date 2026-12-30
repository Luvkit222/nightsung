// The Assistant in Organize: you talk to it, it keeps your rules, runs a routine on a schedule and
// reports back. more.js hands over its helpers as window.MD.kit. assistant.py does the work.
(function () {
  "use strict";
  const MD = window.MD, K = MD && MD.kit;
  if (!K) return;
  const { $, el, icon, put, plural, num, toast, lost, sure, goTo, served, options } = MD;
  const { btn, wait, field, pick, sheet, busyBar, section, go, more, songsWord, right } = K;
  const body = document.body, lib = MD.lib, left = document.querySelector("main > .left");
  const on = () => !!(more() && more().v >= 5), shown = () => body.dataset.page === "organize" && body.dataset.part === "assist";
  if (!served) body.classList.remove("notassist");
  const line = (cls, text) => el("p", "grey " + (cls || ""), text || "");
  const said = r => { if (r && r.message) toast(r.message); return r; };
  const call = (what, data, b, words) => (b ? wait(b, words || "One moment…", () => go(what, data || {})) : go(what, data || {}).catch(() => { lost(); return { ok: false }; })).then(said);
  const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"], LONG = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
  let page = { messages: [], rules: [], jobs: [], schedule: { on: false, days: [0, 1, 2, 3, 4, 5, 6], time: "03:00", jobs: [], wake: false }, ai: true }, run = -1, loading = false, first = true;

  // ==== Talking =============================================================================
  const A = section("for-organize part-assist", "Assistant", right);
  put(A.line, "Tell it how you like your music, and it looks after it");
  A.s.id = "assistBox";
  const fresh = btn("Clear chat", () => sure("Clear the chat?", "Your rules and the schedule stay.", "Clear it").then(y => y && call("assist/forget", {})));
  A.head.append(fresh);
  const talk = el("div", "talk"), working = el("div", "talk-work"), workWords = el("span", "grow"), workStop = btn("Stop", () => call("assist/stop", {}, workStop, "Stopping…")), form = el("form", "talk-type"), box = el("textarea"), send = el("button", "btn main round"), tries = el("div", "chips talk-tries");
  talk.setAttribute("role", "log"); talk.setAttribute("aria-label", "The conversation"); talk.tabIndex = 0;
  working.append(icon("spin", "spin"), workWords, workStop); working.hidden = true;
  box.rows = 1; box.placeholder = "Ask, or tell it what to do"; box.setAttribute("aria-label", "Your message"); box.maxLength = 1500; box.autocomplete = "off"; box.enterKeyHint = "send";
  send.type = "submit"; send.title = "Send"; send.setAttribute("aria-label", "Send"); send.append(icon("send"));
  form.append(box, send);
  ["What's new this week?", "Do the whole routine now", "Put slowed versions in Singles", "Run every night at 3", "Suggest new music I'd like"].forEach(t => {
    const b = btn(t, () => { if (!served) return; tell(t); });
    tries.append(b);
  });
  A.s.append(talk, working, tries, form);
  const grow = () => { box.style.height = "auto"; box.style.height = Math.min(140, box.scrollHeight + 2) + "px"; };
  box.addEventListener("input", grow);
  box.addEventListener("keydown", ev => { if (ev.key === "Enter" && !ev.shiftKey && !ev.isComposing) { ev.preventDefault(); form.requestSubmit(); } });
  form.addEventListener("submit", ev => { ev.preventDefault(); const t = box.value.trim(); if (t && served) tell(t); });
  function tell(text) {
    box.value = ""; grow();
    stick = true;
    go("assist/say", { text }).then(r => { if (!r.ok) { toast(r.message); if (!box.value) box.value = text; } }).catch(() => { lost(); if (!box.value) box.value = text; });
  }

  let stick = true;                     // stay at the newest message
  talk.addEventListener("scroll", () => { stick = talk.scrollHeight - talk.scrollTop - talk.clientHeight < 60; }, { passive: true });
  const when = t => { const d = new Date(t * 1000), now = new Date(), days = Math.round((new Date(now).setHours(0, 0, 0, 0) - new Date(d).setHours(0, 0, 0, 0)) / 864e5); return (days === 0 ? "Today" : days === 1 ? "Yesterday" : d.toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" })) + ", " + d.toLocaleTimeString(undefined, { timeStyle: "short" }); };
  const jump = (card, main) => btn(card.words, () => goTo(card.page, card.part || undefined), { main });
  function list(rows, most) {           // a few rows, and a button for the rest
    const d = el("div"), ul = el("ul", "songs big");
    const fill = n => ul.replaceChildren(...rows.slice(0, n));
    fill(most); d.append(ul);
    if (rows.length > most) { const b = btn("See all " + rows.length, () => { fill(rows.length); b.remove(); }); d.append(b); }
    return d;
  }
  const row = (title, under, start) => { const li = el("li"), t = el("div", "grow"); t.append(el("b", "", title), el("span", "grey", under || "")); if (start) li.append(start); li.append(t); return li; };

  const CARDS = {
    ok(m, c) {
      const out = el("div"), acts = el("div", "acts");
      out.append(list(c.sample.map(x => { const p = x.file.split("/"); return row(p.pop().replace(/\.\w+$/, ""), p.join(" › ") + (x.to ? "  →  " + (x.to.includes("/") ? x.to.split("/").slice(0, -1).join(" › ") : x.to) : "")); }), 4));
      if (c.n > c.sample.length) out.append(line("", "…and " + num(c.n - c.sample.length) + " more."));
      if (c.state) out.append(line("", c.state === "yes" ? "You said yes." : "Left alone."));
      else { const yes = btn(c.words, () => call("assist/yes", { id: m.id, yes: true }, yes), { main: true }); acts.append(yes, btn("No, leave them", () => call("assist/yes", { id: m.id, yes: false }))); out.append(acts, line("note", "You can undo it afterwards.")); }
      return out;
    },
    get(m, c) {
      const out = el("div"), acts = el("div", "acts"), off = new Set();
      const yes = btn("", () => call("assist/yes", { id: m.id, yes: true, ids: c.rows.map(r => r.id).filter(i => !off.has(i)) }, yes), { main: true });
      const count = () => { const n = c.rows.length - off.size; put(yes, n === c.rows.length && n > 1 ? "Download all " + n : n === 1 ? "Download it" : "Download " + n); yes.disabled = !n; };
      out.append(list(c.rows.map(r => {
        const t = el("input"); t.type = "checkbox"; t.checked = true; t.setAttribute("aria-label", r.title); t.disabled = !!c.state;
        t.addEventListener("change", () => { t.checked ? off.delete(r.id) : off.add(r.id); count(); });
        return row(r.title, (r.artists || []).join(", "), t);
      }), 8));
      count();
      if (c.state) out.append(line("", c.state === "yes" ? "Added to the queue." : "Not downloaded.")); else { acts.append(yes, btn("No thanks", () => call("assist/yes", { id: m.id, yes: false }))); out.append(acts); }
      return out;
    },
    songs(m, c) {
      const out = el("div"), acts = el("div", "acts"), songs = c.files.map(f => lib.find(f)).filter(Boolean);
      if (!songs.length) return line("", lib.ready() ? "They aren't in your library any more." : "One moment…");
      out.append(list(songs.map((s, i) => { const li = row(s.title, s.artist); li.classList.add("tap"); li.tabIndex = 0; const play = () => lib.start(songs, i); li.addEventListener("click", play); li.addEventListener("keydown", ev => { if (ev.key === "Enter") play(); }); MD.right(li, () => lib.songItems(s)); return li; }), 5));
      acts.append(btn("Play", () => lib.start(songs, 0), { icon: "play", main: true }), btn("Save as a playlist", () => MD.extra.saveList(songs, c.name)));
      out.append(acts);
      return out;
    },
    open: (m, c) => { const acts = el("div", "acts"); acts.append(jump(c, true)); return acts; },
    undo(m) {
      if (m.id !== Math.max(...page.messages.filter(x => x.card && x.card.kind === "undo").map(x => x.id))) return null;       // only the newest change
      const acts = el("div", "acts"), b = btn("Undo", () => call("assist/undo", {}, b, "Undoing…")); acts.append(b); return acts;
    }
  };
  function bubble(m, before) {
    const b = el("div", "said " + m.who + (m.bad ? " bad" : "")), text = el("div", "bubble", m.text), out = [];
    b.append(text);
    if (m.rows) text.append(list(m.rows.map(r => {
      const badge = el("span", "badge"); badge.append(icon(r.ok ? "check" : "alert"));
      const li = row(r.name, r.said, badge);
      if (r.go) li.append(jump(r.go)); else if (r.tool && MD.extra) li.append(btn("See them", () => MD.extra.showTool(r.tool)));
      return li;
    }), 20));
    const card = m.card && CARDS[m.card.kind] && CARDS[m.card.kind](m, m.card);
    if (card) text.append(card);
    if (!before || m.when - before.when > 3600) out.push(el("p", "talk-when", when(m.when)));
    return [...out, b];
  }
  let sign = "";
  function drawTalk() {
    const busy = more() && more().assist.busy, now = run + "|" + busy + "|" + lib.ready();
    if (now === sign) return;
    sign = now;
    const list = page.messages;
    const hello = el("div", "said it"); hello.append(el("div", "bubble", page.ai ? "Hi! Tell me what to do with your music, or how you always want things done. Say “always” or “never” and I'll remember it as a rule." : "Hi! To chat with me, choose an AI helper in Settings. Your rules and the schedule work without one."));
    const parts = list.length ? list.flatMap((m, i) => bubble(m, list[i - 1])) : [hello];
    if (busy) { const d = el("div", "said it"), b = el("div", "bubble thinking"); b.setAttribute("aria-label", "Thinking"); b.append(el("i"), el("i"), el("i")); d.append(b); parts.push(d); }
    talk.replaceChildren(...parts);
    tries.hidden = list.length > 2; fresh.hidden = !list.length;
    if (stick) { talk.scrollTop = talk.scrollHeight; requestAnimationFrame(() => { talk.scrollTop = talk.scrollHeight; }); }
  }

  // ==== My rules ============================================================================
  const R = section("for-organize part-assist", "My rules", left);
  put(R.line, "It follows these every time");
  R.s.classList.remove("queue");
  const rList = el("ul", "songs big rules");
  R.head.append(btn("Add", () => rule(null)));
  R.s.append(rList);
  const ABOUT = [["protect", "Never touch an artist's songs"], ["place", "Put some songs in a certain folder"], ["genre", "An artist is always one genre"], ["no_new", "No new music from an artist"], ["note", "Something else to remember"]];
  function rule(r) {
    const sh = sheet(r ? "Change this rule" : "New rule", "You can also just tell the assistant, in your own words.");
    const kind = pick(ABOUT, r ? r.kind : "protect", "What kind of rule"), kindL = el("label", "field", "What should it do?"); kindL.append(kind); kind.classList.add("wide");
    const [aL, a] = field("Artist", r && r.artist), [vL, v] = field("Version", r && r.version, { hint: "Slowed, Live, Remix…" }), [gL, g] = field("Genre", r && r.genre), [tL, t] = field("Words in the title", r && r.title), [nL, n] = field("In your own words", r && r.kind === "note" ? r.text : "", { area: true });
    const to = pick([["Singles", "Singles"], ["EPs", "EPs"], ["Albums", "Albums"]], r && r.to || "Singles", "Folder"), toL = el("label", "field", "Put them in"); toL.append(to); to.classList.add("wide");
    const hint = line("", "Fill in at least one of these. Songs that fit all of them go there.");
    const show = () => { const k = kind.value; aL.hidden = k === "note"; gL.hidden = k !== "genre" && k !== "place"; vL.hidden = tL.hidden = toL.hidden = hint.hidden = k !== "place"; nL.hidden = k !== "note"; };
    kind.addEventListener("change", show); show();
    a.setAttribute("list", "artistNames");
    const form = el("div", "rule-form"); form.append(kindL, toL, hint, aL, vL, gL, tL, nL); sh.inside.append(form);
    const ok = btn("Save", () => {
      const k = kind.value, given = { kind: k, artist: k === "note" ? "" : a.value, genre: k === "genre" || k === "place" ? g.value : "", version: k === "place" ? v.value : "", title: k === "place" ? t.value : "", to: k === "place" ? to.value : "", text: k === "note" ? n.value : "" };
      const missing = k === "note" ? !n.value.trim() && "Say what to remember." : k === "place" ? !(a.value + v.value + g.value + t.value).trim() && "Say which songs." : !a.value.trim() ? "Say which artist." : k === "genre" && !g.value.trim() && "Say which genre.";
      if (missing) return sh.say(missing, true);
      wait(ok, "Saving…", () => go(r ? "rules/edit" : "rules/add", r ? Object.assign(given, { id: r.id }) : given)).then(x => { if (x.ok) sh.close(); else sh.say(x.message, true); });
    }, { main: true });
    const drop = r && btn("Remove", () => call("rules/remove", { id: r.id }, drop).then(() => sh.close()));
    sh.foot(drop || btn("Cancel", sh.close), ok);
  }
  function drawRules() {
    rList.replaceChildren(...page.rules.map(r => {
      const li = row(r.text, r.how), b = MD.button("round-btn", "pen", "Change or remove this rule", () => rule(r));
      li.append(b);
      MD.right(li, () => [{ icon: "pen", words: "Change it…", run: () => rule(r) }, { icon: "cross", words: "Remove it", run: () => call("rules/remove", { id: r.id }) }]);
      return li;
    }));
    if (!page.rules.length) rList.append(el("li", "grey none", "None yet. Try telling it “never touch” and an artist's name."));
  }

  // ==== The schedule ==========================================================================
  const S = section("for-organize part-assist", "Schedule", left);
  S.s.classList.remove("queue");
  const bySelf = el("label", "switch big-switch"), onBox = el("input"), onWords = el("span", "", "Run by itself"); onBox.type = "checkbox"; onBox.setAttribute("role", "switch"); bySelf.append(onBox, el("i"), onWords);
  const days = el("div", "days"), time = el("input"), timeL = el("label", "field time-of", "At"); days.setAttribute("role", "group"); days.setAttribute("aria-label", "Days");
  time.type = "time"; time.required = true; timeL.append(time);
  DAYS.forEach((d, i) => { const b = el("button", "day", d.slice(0, 2)); b.type = "button"; b.title = LONG[i]; b.setAttribute("aria-label", LONG[i]); b.addEventListener("click", () => {
    const now = page.schedule.days, next = now.includes(i) ? now.filter(x => x !== i) : [...now, i];
    if (next.length) set({ days: next }); else toast("Keep at least one day.");
  }); days.append(b); });
  const jobsBox = el("details", "jobpick"), jobsSum = el("summary", "", ""), jobsWords = el("span", "", "What it does"), jobList = el("div", "jobs"); jobsSum.append(jobsWords, icon("chev", "turn")); jobsBox.append(jobsSum, jobList);
  const wake = el("label", "set"), ww = el("span", "grow"), ws = el("span", "switch"), wb = el("input"); wb.type = "checkbox"; wb.setAttribute("role", "switch"); ww.append(el("b", "", "Wake the PC for it"), el("span", "grey", "Keep the charger plugged in. It doesn't work on every laptop.")); ws.append(wb, el("i")); wake.append(ww, ws); wake.classList.add("pc-only");
  const nextUp = line("note"), runB = btn("Run it now", () => call(more().night.busy ? "assist/stop" : "assist/run", {}, runB, more().night.busy ? "Stopping…" : "Starting…")); runB.classList.add("wide");
  const stay = MD.switchRow("stay_open", "Keep the app running when I close its window", "It has to be running when the time comes.");
  S.s.append(bySelf, days, timeL, jobsBox, stay, wake, nextUp, runB);
  function set(given) {
    Object.assign(page.schedule, given); drawSchedule();
    go("assist/schedule", given).then(r => { if (r.message && (given.wake || given.on !== undefined)) toast(r.message); }).catch(lost);
  }
  onBox.addEventListener("change", () => set({ on: onBox.checked }));
  wb.addEventListener("change", () => set({ wake: wb.checked }));
  time.addEventListener("change", () => { if (time.value) set({ time: time.value }); });
  let jSign = "";
  function drawSchedule() {
    const s = page.schedule;
    onBox.checked = s.on; wb.checked = s.wake; if (document.activeElement !== time) time.value = s.time;
    [...days.children].forEach((b, i) => b.setAttribute("aria-pressed", s.days.includes(i)));
    wake.hidden = stay.hidden = !s.on;
    const js = JSON.stringify([page.jobs, s.jobs]);
    if (js === jSign) return;
    jSign = js;
    put(jobsWords, "What it does (" + s.jobs.length + ")");
    jobList.replaceChildren(...page.jobs.map(j => {
      const d = el("div", "job"), l = el("label", "tick"), t = el("input"), w = el("span");
      t.type = "checkbox"; t.checked = s.jobs.includes(j.id) && !j.why; t.disabled = !!j.why;
      w.append(el("b", "", j.name), el("span", "grey", j.why || j.help)); l.append(t, w); d.append(l);
      t.addEventListener("change", () => set({ jobs: page.jobs.map(x => x.id).filter(x => x === j.id ? t.checked : page.schedule.jobs.includes(x)) }));
      return d;
    }));
  }
  const nextWords = t => { const d = new Date(t * 1000), days = Math.round((new Date(d).setHours(0, 0, 0, 0) - new Date().setHours(0, 0, 0, 0)) / 864e5); return (days === 0 ? "today" : days === 1 ? "tomorrow" : "on " + d.toLocaleDateString(undefined, { weekday: "long" })) + " at " + d.toLocaleTimeString(undefined, { timeStyle: "short" }); };

  // ==== Keeping up with the app =================================================================
  function load() {
    if (loading || !served) return;
    loading = true;
    const wanted = more().assist.run;
    go("assist", {}).then(r => { page = r; run = r.run; if (first) { first = false; stick = true; } drawRules(); drawSchedule(); drawTalk(); if (shown() && !document.hidden) go("assist/seen", {}).catch(() => {}); })
      .catch(() => { run = wanted; }).then(() => { loading = false; });
  }
  function draw() {
    if (!on()) return;
    const a = more().assist, n = more().night, sm = more().smart;
    $("assistDot").hidden = !a.unread || shown() && !document.hidden;
    body.classList.toggle("assist-news", a.unread > 0 && !(shown() && !document.hidden));
    if (!shown()) return;
    if (!lib.ready()) lib.load();
    if (run !== a.run) load(); else { drawTalk(); if (a.unread && !document.hidden) go("assist/seen", {}).catch(() => {}); }
    working.hidden = !n.busy;
    if (n.busy) put(workWords, n.stopping ? "Stopping…" : n.name ? n.name + (sm.status === "running" && sm.total ? ", " + num(sm.done) + " of " + num(sm.total) : "") + "…" : "Waiting for the downloads to finish…");
    if (!runB.querySelector(".spin")) put(runB, n.busy ? "Stop" : "Run it now");
    put(nextUp, a.next ? "Next time: " + nextWords(a.next) + "." : "Off. You can still run it yourself.");
  }
  MD.assist = { on };
  MD.draws.push(draw);
  document.addEventListener("md-page", () => { if (shown()) { stick = true; talk.scrollTop = talk.scrollHeight; } draw(); });
  document.addEventListener("visibilitychange", draw);
  MD.choiceDraws.forEach(f => { if (MD.state()) f(options()); });
  if (!served) { drawTalk(); drawRules(); drawSchedule(); runB.disabled = true; put(nextUp, "Off. You can still run it yourself."); }
})();
