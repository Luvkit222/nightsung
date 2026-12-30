/* YouTube's own window, for when it wants proof that you're not a robot.
   The app's window opens YouTube's real page in a second window (desktop/src/main.rs). You do what it asks there,
   and the pass YouTube hands out goes to the downloads (tube.py). Nothing here answers the check for you. */
(() => {
  const MD = window.MD, kit = MD.kit;
  if (!MD.served || window.ON_PHONE || !kit) return;
  const { el, icon, put, toast, lost } = MD, { btn, go } = kit;
  const inApp = () => !!window.NIGHTSUNG_WINDOW;                 // set by main.rs: a normal browser can't open that window
  const tube = () => (MD.state() || {}).tube || {}, rests = () => (MD.state() || {}).youtube_rests || "";
  const call = what => window.open("/nightsung/" + what);         // main.rs catches these; no page is opened
  const turned = () => ((MD.state() || {}).failed || []).filter(s => !s.busy && /not a robot/i.test(s.why || "")), robots = () => turned().length;
  const waits = () => turned().map(s => s.rest).filter(Boolean);        // when those are tried again by themselves
  let sheet = null, opened = false;                  // opened: you used it since the page loaded

  /** What's going on with YouTube, in two lines. */
  function words() {
    const t = tube(), n = robots();
    if (t.status === "checking") return ["Asking YouTube…", "This takes a few seconds.", "spin"];
    if (t.status === "in") return ["YouTube let you in", t.signed ? "Downloads use your visit until Nightsung closes. They go a little slower, to keep your account safe." : "Downloads use your visit until Nightsung closes.", "check"];
    if (t.status === "offline") return ["YouTube couldn't be reached", "Check your internet connection, then try again.", "alert"];
    if (t.status === "no" && opened) return ["YouTube still says no", t.signed ? "Wait a few hours, or sign in with another account." : "Sign in inside the YouTube window. That's what it usually wants.", "alert"];
    if (t.status === "old") return ["YouTube wants to see you again", "Open its window once more and press I'm done.", "alert"];
    if (n && (!MD.options().auto_retry || waits().length === n)) return ["YouTube wants proof you're not a robot", MD.plural(n, "song waits", "songs wait") + " for it. Open YouTube and pass the check to get " + (n > 1 ? "them" : "it") + " sooner, or "
      + (MD.options().auto_retry ? "leave " + (n > 1 ? "them" : "it") + ": I'll try " + (new Set(waits()).size > 1 ? "each again at its own time" : "again " + waits()[0]) : "try " + (n > 1 ? "them" : "it") + " yourself later") + ".", "film"];
    if (n || rests()) return ["YouTube wants proof you're not a robot", (n ? MD.plural(n, "song waits", "songs wait") + " for it. " : "") + "Show it yourself in a small window, and the downloads carry on.", "film"];
    return null;
  }
  const openIt = () => {
    if (!inApp()) return toast("Open Nightsung in its own window first. A normal browser can't do this.");
    opened = true; steps(); call("youtube");
  };
  const done = () => { opened = true; call("youtube-done"); };

  // ---- the window with the steps ---------------------------------------------------------------------------
  function steps() {
    if (sheet) return;
    const sh = sheet = kit.sheet("Show YouTube it's you", "YouTube's real page is open in its own window. Nightsung doesn't read what you type there. It only keeps the pass YouTube gives you.", "tube-sheet");
    const ol = el("ol", "tube-steps");
    [["Look for a check", "If YouTube shows a puzzle or a tick box, do it there."],
     ["No check? Sign in", "YouTube usually wants that instead. Use a spare Google account: YouTube can lock an account that downloads a lot."],
     ["Press I'm done", "Closing the YouTube window does the same."]].forEach(([a, b]) => { const li = el("li"); li.append(el("b", "", a), el("span", "grey", b)); ol.append(li); });
    const now = el("div", "tube-now"); now.hidden = true;
    const again = btn("Show its window", () => call("youtube")), ok = btn("I'm done", done, { main: true });
    sh.inside.append(ol, now); sh.foot(again, ok);
    let was = tube().status || "";
    const draw = () => {
      const t = tube(), w = words(), asking = t.status === "checking";
      ok.disabled = again.disabled = asking;
      if (t.status === was && !asking && !now.childNodes.length) return;
      was = t.status; now.hidden = !w;
      if (w) { const s = el("span", "grow"); s.append(el("b", "", w[0]), el("span", "grey", w[1])); now.className = "tube-now " + (t.status || ""); now.replaceChildren(icon(w[2], w[2] === "spin" ? "spin" : ""), s); }
      if (t.status === "in") { sh.foot(btn("Close", sh.close, { main: true })); }
    };
    MD.draws.push(draw); draw();
    sh.onclose(() => { sheet = null; const i = MD.draws.indexOf(draw); if (i >= 0) MD.draws.splice(i, 1); });
  }

  // ---- the card, on the Activity page and in "What failed" ------------------------------------------------------
  /** Fills `box`, or makes a new one. null when there's nothing to say. */
  function card(box) {
    const w = words(), t = tube();
    if (!w || (t.status === "in" && !opened)) return null;
    const sign = w.join("|") + inApp();
    if (box && box.dataset.sign === sign) return box;
    const c = box || el("div"), s = el("div", "grow");
    c.className = "tube-card" + (t.status === "in" ? " good" : ""); c.dataset.sign = sign;
    s.append(el("b", "", w[0]), el("span", "grey", w[1]));
    c.replaceChildren(icon(w[2], w[2] === "spin" ? "spin" : ""), s);
    if (t.status !== "checking" && t.status !== "in") c.append(btn("Open YouTube", openIt, { main: true }));
    if (t.status === "in") c.append(MD.button("btn round", "cross", "Hide", () => { opened = false; MD.redraw ? MD.redraw() : MD.render(); }));
    return c;
  }

  // ---- in Settings -----------------------------------------------------------------------------------------------
  const part = el("section", "choices"), row = el("div", "set"), rw = el("span", "grow"), line = el("span", "grey"), forget = btn("Forget it", () => go("tube/forget", {}).then(() => { call2("youtube-forget"); toast("Forgotten. You're signed out of YouTube in Nightsung."); }).catch(lost)), open = btn("Open YouTube", openIt);
  const call2 = what => { if (inApp()) call(what); };
  rw.append(el("b", "", "When YouTube wants proof you're not a robot"), line); row.append(rw, forget, open);
  part.append(el("h3", "", "YouTube"), row);
  MD.$("controlRows").append(part);
  let first = true;
  MD.draws.push(() => {
    const t = tube();
    if (!MD.state()) return;
    const w = t.status && words();
    put(line, w ? w[0] + ". " + w[1] : "Show it yourself in YouTube's own window. Use a spare account if it asks you to sign in.");
    forget.hidden = !t.status && !t.wanted;
    if (first) { first = false; if (inApp() && t.wanted && !t.status) call("youtube-again"); }       // last time's visit, without showing a window
  });
  MD.tube = { open: openIt, card };
})();
