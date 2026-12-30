/* Playing on another device: a Chromecast, a TV or a speaker (casting.py talks to it).
   The player here stays in charge and goes on as usual, only without its sound: the device is told about every
   song, pause and jump, and the player here is set to where the device says it is. */
(() => {
  const MD = window.MD, kit = MD.kit, lib = MD.lib;
  if (!MD.served || window.ON_PHONE || !kit || !lib || !lib.parts) return;
  const { el, icon, put, toast } = MD, { btn, go } = kit, media = lib.media, p = lib.parts;
  const cast = () => (kit.more() || {}).cast || {}, on = () => (cast().status === "on" ? cast().on : null);
  const BEHIND = 0.25, OFF = 0.7;             // seconds: the player here ends just after the device does; more than OFF apart is put right
  let mine = false, sheet = null;              // mine: this page picked the device, so this page drives it
  let sent = "", asked = 0, timer = 0, held = false, sorry = "", skips = 0, leaving = false;
  const quiet = { play: 0, pause: 0, seeked: 0 };        // things the player does because of the device, not because of you
  const tell = (what, body) => { asked = Date.now(); return go("cast/" + what, body || {}).catch(() => { /* the next news puts it right */ }); };
  const key = () => { const s = lib.now(); return s ? s.file + (lib.film() ? "|film" : "") : ""; };

  // ---- the device follows the player -------------------------------------------------------------------------
  function load() {
    clearTimeout(timer);
    timer = setTimeout(() => {
      const s = lib.now();
      if (!MD.away || !s) return;
      sent = key(); held = false;
      tell("play", { file: s.file, video: lib.film(), at: media.currentTime > 1.5 ? media.currentTime : 0, paused: media.paused });
    }, 250);
  }
  const ours = e => { if (!quiet[e]) return false; quiet[e] = 0; return true; };
  const over = () => ["ended", "stopped", "broken"].includes((cast().play || {}).state);
  media.addEventListener("loadedmetadata", () => { if (MD.away) load(); });
  media.addEventListener("ended", () => { sent = ""; });
  ["play", "pause"].forEach(e => media.addEventListener(e, () => {
    const was = ours(e);
    if (!MD.away || was || media.ended || media.readyState < 1) return;
    held = false;
    if (key() !== sent || over()) { if (e === "play") load(); return; }
    tell("go", { play: e === "play" });
  }));
  media.addEventListener("seeked", () => {
    const was = ours("seeked");
    if (!MD.away || was || media.ended) return;
    if (key() !== sent || over()) return load();
    const there = where();
    if (there === null || Math.abs(there - media.currentTime) > OFF) tell("seek", { at: media.currentTime });
  });

  // ---- the player follows the device -----------------------------------------------------------------------------
  /** Where the device is in the song, in seconds. null when it hasn't said. */
  function where() {
    const d = cast().play;
    if (!d || d.file !== (lib.now() || {}).file) return null;
    return d.at + (d.state === "playing" ? Date.now() / 1000 - d.since : 0);
  }
  const still = () => { if (!media.paused) { quiet.pause = 1; media.pause(); } };
  const onward = () => { if (media.paused) { quiet.play = 1; media.play().catch(() => { quiet.play = 0; }); } };
  function follow() {
    const d = cast().play, s = lib.now();
    if (!MD.away || !d || !s || d.file !== s.file || key() !== sent && !sent) return;
    const since = Date.now() - asked;
    if (d.state === "broken") {
      if (sorry === s.file) return;
      sorry = s.file; still();
      toast("“" + s.title + "” can't be played on " + on().name + ".");
      if (skips++ < 3) lib.step(1, true);
      return;
    }
    if (d.state === "loading" || d.state === "waiting") { if (since > 4000 && !media.paused) { held = true; still(); } return; }
    if (d.state === "playing") {
      skips = 0; sorry = "";
      if (held) { held = false; onward(); }
      else if (media.paused && since > 2500 && !media.ended) onward();        // somebody pressed play on the device
      const t = where() - BEHIND;
      if (since > 1200 && !media.seeking && t > 0 && t < (media.duration || 0) - 0.5 && (media.currentTime - t > 0.4 || t - media.currentTime > OFF)) { quiet.seeked = 1; media.currentTime = t; }
    } else if ((d.state === "paused" || d.state === "stopped") && since > 2500) {
      still();
      if (d.state === "paused" && Math.abs(media.currentTime - d.at) > OFF && !media.seeking) { quiet.seeked = 1; media.currentTime = d.at; }
    }
  }
  setInterval(() => { if (MD.away) follow(); }, 1000);

  // ---- starting and stopping -----------------------------------------------------------------------------------------
  function begin() {
    const c = cast();
    let last = 0;
    const send = () => { clearTimeout(last); last = setTimeout(() => { if (MD.away === away) tell("volume", { to: away.vol }); }, 120); away.touched = Date.now(); };
    const away = { id: c.on.id, vol: typeof c.vol === "number" ? c.vol : 0.5, muted: !!c.muted, touched: 0,
      set: () => { if ((cast().muted)) tell("mute", { on: false }); send(); }, mute: on => { away.touched = Date.now(); tell("mute", { on }); } };
    MD.away = away; lib.setAway(away);
    if (MD.applySpeed) MD.applySpeed();
    sent = ""; held = false; sorry = ""; skips = 0;
    if (lib.now()) load();
    toast(lib.now() ? "Playing on " + c.on.name + "." : "Connected to " + c.on.name + ". Pick something to play.");
  }
  function end() {
    if (!leaving) still();                       // it ended by itself: don't suddenly be loud here
    leaving = mine = false; clearTimeout(timer);
    MD.away = null; lib.setAway(null);
    if (MD.applySpeed) MD.applySpeed();
    if (cast().error && !sheet) toast(cast().error);
  }
  const here = () => { leaving = true; tell("leave"); };
  addEventListener("pagehide", () => { if (mine) fetch("/api/more/cast/leave", { method: "POST", keepalive: true, headers: { "Content-Type": "application/json", "X-MD-Token": MD.TOKEN }, body: "{}" }).catch(() => {}); });

  // ---- choosing a device ------------------------------------------------------------------------------------------------
  const KIND = { cast: "film", audio: "loud", group: "cast" };
  function pick() {
    if (sheet) return;
    const sh = sheet = kit.sheet("Play on another device", "Chromecast, TVs and speakers on your Wi-Fi.", "cast-sheet");
    const list = el("div", "cast-list"), bar = kit.busyBar(), said = el("div", "cast-help");
    said.setAttribute("role", "status");
    sh.inside.append(list, bar, said);
    const again = btn("Look again", () => go("cast/look"), { icon: "again" }), get = btn("Get the casting part", () => go("cast/install"), { main: true, icon: "down" });
    let sign = "";
    const line = (pic, name, under, chosen, busy, run) => {
      const b = el("button", "cast-row"), s = el("span", "grow");
      b.type = "button"; s.append(el("b", "", name), el("span", "grey", under));
      b.append(icon(pic), s); if (busy) b.append(icon("spin", "spin")); else if (chosen) b.append(icon("check"));
      b.setAttribute("aria-pressed", !!chosen); b.disabled = busy;
      b.addEventListener("click", run);
      return b;
    };
    const draw = () => {
      const c = cast(), now = JSON.stringify([c.missing, c.adding, c.line, c.looking, c.looked, c.devices, c.status, c.on, c.error]);
      if (now === sign) return;
      sign = now;
      const rows = c.devices || [], none = !c.missing && !rows.length;
      const focus = [...list.children].indexOf(document.activeElement);
      list.replaceChildren(line("home", "This PC", c.status === "idle" ? "The sound comes out here" : "Bring the sound back here", c.status === "idle", false, () => { if (c.status !== "idle") { here(); sh.close(); } }),
        ...rows.map(d => { const me = c.on && c.on.id === d.id;
          return line(KIND[d.kind] || "cast", d.name, me && c.status === "connecting" ? "Connecting…" : d.kind === "group" ? "A group of speakers" : d.model || "Google Cast", me && c.status === "on", me && c.status === "connecting",
            () => { if (me) return; mine = true; go("cast/connect", { id: d.id }).then(r => { if (!r.ok) { mine = false; sh.say(r.message, true); } }); }); }));
      if (focus >= 0 && list.children[focus]) list.children[focus].focus();
      bar.hidden = !(c.adding || c.looking && !rows.length);
      said.replaceChildren();
      if (c.missing && !c.adding) said.append(el("p", "grey", "Casting needs one free extra, PyChromecast (a few MB). It's fetched once."));
      else if (c.adding) said.append(el("p", "grey", c.line || "Getting the casting part…"));
      else if (none && c.looking) said.append(el("p", "grey", "Looking around your home Wi-Fi…"));
      else if (none && c.looked) {
        const ul = el("ul");
        ["Switch the Chromecast, TV or speaker on.", "Put it on the same Wi-Fi as this PC. A guest Wi-Fi doesn't count.", "If Windows asks whether Python may use your home network, choose Allow."].forEach(t => ul.append(el("li", "", t)));
        said.append(el("b", "", "Nothing found yet"), ul);
      }
      sh.say(c.error || "", !!c.error);
      if (c.missing) { get.disabled = !!c.adding; sh.foot(get); } else { again.disabled = !!c.looking; sh.foot(again); }
    };
    const added = () => { draw(); if (cast().status === "on" && mine && MD.away && !sh.done) { sh.done = true; setTimeout(sh.close, 700); } };
    if (cast().status === "on") sh.done = true;
    MD.draws.push(added); draw();
    sh.onclose(() => { sheet = null; const i = MD.draws.indexOf(added); if (i >= 0) MD.draws.splice(i, 1); });
    if (!cast().missing && !cast().looking) go("cast/look");
  }

  // ---- the button in the player -------------------------------------------------------------------------------------------
  const b = MD.button("round-btn cast-btn", "cast", "Play on another device", () => pick());
  p.mute.before(b);
  const at = el("button", "cast-on"); at.type = "button"; at.hidden = true; at.append(icon("cast"), el("span"));
  at.addEventListener("click", () => pick());
  p.title.parentNode.append(at);
  MD.draws.push(() => {
    if (!MD.state()) return;
    const d = on(), words = d ? "Playing on " + d.name : "Play on another device";
    if (d && mine && (!MD.away || MD.away.id !== d.id)) begin();
    else if (!d && MD.away && cast().status === "idle") end();
    else if (!d && mine && cast().status === "idle" && cast().error) mine = false;
    if (MD.away && d && Date.now() - MD.away.touched > 1500 && typeof cast().vol === "number" && (MD.away.vol !== cast().vol || MD.away.muted !== !!cast().muted)) {
      MD.away.vol = cast().vol; MD.away.muted = !!cast().muted; lib.drawVolume();              // turned with the TV's own remote
    }
    [b, document.querySelector(".np-cast")].forEach(x => { if (x && x.title !== words) { x.title = words; x.setAttribute("aria-label", words); x.classList.toggle("on", !!d); x.setAttribute("aria-pressed", !!d); } });
    at.hidden = !d; put(at.lastChild, d ? d.name : ""); at.title = words;
    document.body.classList.toggle("casting", !!d);
    follow();
  });
  MD.cast = { pick };
})();
