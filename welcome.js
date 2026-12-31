// The first start: five short screens. Hello, where your music is, the helper programs, how it looks, and ready.
// Only somebody new sees them (music_downloader.py says so with the option "welcome", which also keeps the screen you were on).
// The helpers go on installing in the background, with a small bar in the corner once the app is open.
(function () {
  "use strict";
  const MD = window.MD, lib = MD && MD.lib, kit = MD && MD.kit;
  if (!lib || !kit || window.ON_PHONE || !MD.served) return;
  const { el, icon, put, num, plural, post, toast, lost, choose, options } = MD, { go, btn, wait } = kit, body = document.body, calm = matchMedia("(prefers-reduced-motion: reduce)");
  const setup = () => (MD.state() || {}).setup || {}, LAST = 5;
  let page = null, corner = null, asked = false, wasBusy = false;

  /** 0 to 1, from "Step 2 of 3: …". */
  const far = su => { const m = /Step (\d) of (\d)/.exec(su.step || ""); return m ? (m[1] - .5) / m[2] : .04; };
  const doing = su => (su.step || "Starting…").replace(/^Step \d of \d: /, "");
  const setUp = () => post("/api/setup").then(r => { if (!r.ok && r.message) toast(r.message); return r; }).catch(lost);

  function open(from, again) {
    if (page) return;
    const box = el("section", "welcome"), sky = el("canvas", "welcome-sky"), inner = el("div", "welcome-in"), main = el("div", "welcome-page"), foot = el("div", "welcome-foot"), dots = el("div", "welcome-dots"), acts = el("div", "welcome-acts"), said = el("p", "welcome-said"), others = [];
    let at = 0, draws = null, over = false, musicSaid = "", frame = 0, board = null;
    box.setAttribute("role", "dialog"); box.setAttribute("aria-modal", "true"); box.setAttribute("aria-label", "Set up Nightsung"); sky.setAttribute("aria-hidden", "true"); said.setAttribute("role", "status");
    for (let i = 1; i <= LAST; i++) dots.append(el("i")); dots.setAttribute("role", "img");
    foot.append(dots, acts); inner.append(main, said, foot); box.append(sky, inner);
    const hide = n => { if (n !== box && n.id !== "toast" && !n.inert && !/^(SCRIPT|STYLE|LINK)$/.test(n.tagName) && !n.classList.contains("launch")) { n.inert = true; others.push(n); } };
    [...body.children].forEach(hide); body.append(box); body.classList.add("welcoming");
    box.addEventListener("keydown", ev => ev.stopPropagation());                     // the app's own keys wait
    const say = t => put(said, t || "");

    // ---- the black hole behind the first screen ----
    function fly() {
      if (!window.Launch || frame) return; const t0 = performance.now(); let last = 0;
      const k = Math.min(1, 1100 / innerWidth); sky.width = Math.round(innerWidth * k); sky.height = Math.round(innerHeight * k);
      try { board = window.Launch.painter(sky, ""); } catch (e) { board = null; } if (!board) return;
      const step = now => { frame = 0; if (over || at !== 1) { if (board) { board.done(); board = null; } return; } if (!calm.matches || !last) frame = requestAnimationFrame(step); if (now - last < 30) return; last = now; try { board.draw("hole", calm.matches ? 3 : 2.4 + (now - t0) / 1000 * .6, 1, 0); } catch (e) { sky.hidden = true; } };
      frame = requestAnimationFrame(step);
    }

    const title = (h, p) => { const d = el("header"), t = el("h1", "", h); t.tabIndex = -1; d.append(t); if (p) d.append(el("p", "", p)); return d; };
    const card = (pic, name, help, act) => { const c = el("div", "welcome-card"), w = el("div"), i = el("span", "welcome-pic"); i.append(icon(pic)); w.append(el("b", "", name), el("p", "grey", help)); c.append(i, w); if (act) c.append(act); c.words = w.lastChild; return c; };
    const next = (words, o) => btn(words || "Next", () => show(at + 1), { main: true, ...o }), back = () => btn("Back", () => show(at - 1));

    const SCREENS = {
      1() {
        const logo = el("img", "welcome-logo"); logo.src = "icon.svg"; logo.alt = "";
        main.replaceChildren(logo, title("Welcome to Nightsung", "A music player for the songs you own. Setting it up takes a few minutes, and most of that goes by itself."));
        acts.append(btn("I'll look around first", () => close()), next("Get started")); fly();
      },
      2() {
        const now = el("div", "welcome-now"), where = el("code"), count = el("b"); now.append(icon("folder"), where, count);
        const pick = btn("Choose a folder…", () => wait(pick, "Choosing…", () => post("/api/pick-folder")).then(r => { if (r && r.ok) { musicSaid = "mine"; read(); } else if (r && r.message) say(r.message); }).catch(lost));
        const none = btn("Start empty", () => { musicSaid = "none"; show(3); });
        const cards = el("div", "welcome-cards"); cards.append(card("folder", "I have music on this PC or a drive", "Choose the folder it's in. Folders inside it count too, and nothing is moved or changed.", pick), card("down", "I don't have any yet", "Nightsung makes a folder for the songs you'll add.", none));
        const more = MD.places && MD.places.list({ bare: true, added: () => { musicSaid = "mine"; read(); } });       // folders on other drives, and so on
        main.replaceChildren(title("Where's your music?"), cards, now, ...(more ? [more] : []));
        go("welcome/music", {}).then(r => {                                          // songs in Windows' own Music folder?
          if (at !== 2 || !r || !r.songs || r.now) return;
          const use = btn("Use this folder", () => wait(use, "One moment…", () => go("welcome/use", {})).then(x => { if (x && x.ok !== false) { musicSaid = "mine"; read(); } }).catch(lost), { main: true });
          cards.prepend(card("note", "Use your Windows Music folder", (r.more ? "More than " : "") + plural(r.songs, "song") + " found in " + r.folder, use));
        }).catch(() => {});
        const read = () => { post("/api/songs", { again: true }).catch(() => {}); draw(); };
        const draw = () => { const s = MD.state() || {}, l = s.library || {}, busy = l.status === "running", n = Math.max((l.count || 0) - (s.places || []).reduce((k, p) => k + (p.songs || 0), 0), busy ? +((/([\d,.]+)/.exec(l.step || "") || [])[1] || "0").replace(/\D/g, "") : 0); put(where, s.save_folder || ""); now.hidden = !s.save_folder; put(count, l.error && musicSaid ? l.error : n ? plural(n, "song") + (busy ? " so far…" : " found") : busy ? "Looking…" : musicSaid ? "No songs in it yet" : ""); if (more) { more.hidden = !(musicSaid === "mine" || again || (s.places || []).length); more.draw(); } if (musicSaid === "mine" && go2.textContent !== "Next") { go2.replaceWith(go2 = next()); } };
        let go2 = btn("Skip", () => show(3)); if (musicSaid === "mine" || again) go2 = next(); acts.append(back(), go2);
        if (musicSaid || again) post("/api/songs", { again: true }).catch(() => {}); draws = draw; draw();
      },
      3() {
        const list = el("ul", "welcome-list"), bar = el("div", "meter"), fill = el("i"), step = el("p", "grey"), note = el("p", "grey", "They're free and come from their own makers. You need the internet for this, once.");
        [["disc", "Reads your albums and covers", ""], ["down", "Downloads music from a link", ""], ["note", "Turns downloads into music files", ""]].forEach(([i, t]) => { const li = el("li"); li.append(icon(i), t); list.append(li); });
        bar.setAttribute("role", "progressbar"); bar.setAttribute("aria-label", "Setting up"); bar.append(fill);
        main.replaceChildren(title("Get the helpers", "Nightsung needs a few small programs to do its work. One click gets them all."), list, bar, step, note);
        let was = "";
        draws = () => {
          const su = setup(), busy = su.state === "running", ok = su.state === "ready", failed = !busy && /didn't/.test(su.message || ""), sign = su.state + failed;
          bar.hidden = !busy; fill.style.transform = "scaleX(" + far(su) + ")"; put(step, busy ? doing(su) + ". This takes a few minutes: just go on, it keeps going." : ok ? "All there. Nothing left to do here." : failed ? su.message : ""); step.classList.toggle("warn", failed); list.classList.toggle("done", ok); note.hidden = busy || ok;
          if (sign === was) return; was = sign;
          acts.replaceChildren(back(), ...(ok || busy ? [next()] : [btn("Do this later", () => show(4)), btn(failed ? "Set up again" : "Set up", () => setUp(), { main: true })])); 
        }; draws();
      },
      4() {
        const themes = el("div", "welcome-themes"), dress = () => [...themes.children].forEach(b => b.setAttribute("aria-checked", b.dataset.look === document.documentElement.dataset.theme)); themes.setAttribute("role", "radiogroup"); themes.setAttribute("aria-label", "Dark or light");
        [["dark", "Dark", "moon"], ["light", "Light", "sun"]].forEach(([k, n, i]) => { const b = el("button", "welcome-theme " + k); b.type = "button"; b.dataset.look = k; b.setAttribute("role", "radio"); b.append(icon(i), n); b.addEventListener("click", () => { if (document.documentElement.dataset.theme !== k) MD.$("themeBtn").click(); [...themes.children].forEach(x => x.setAttribute("aria-checked", x === b)); }); themes.append(b); }); dress();
        const part = (h, ...n) => { const s = el("section", "welcome-part"); s.append(el("h2", "", h), ...n); return s; }, tries = el("div", "welcome-try"), own = [...new Map(lib.songs().filter(s => s.flags & 1).map(s => [s.album || s.file, s])).values()].slice(0, 4);
        for (let i = 0; i < 4; i++) { const c = el("div", "l-card"), a = el("div", "art made made-" + i); if (own[i]) { const p = el("img"); p.alt = ""; p.src = lib.address("art", own[i].file); a.append(p); } c.append(a); tries.append(c); }
        const rows = MD.covers ? ["shape", "move", "big"].map(k => MD.covers.row(k)) : [];
        main.replaceChildren(title("Make it yours", "You can change all of this later in Settings."), part("Dark or light", themes), ...(MD.launchCards ? [part("When Nightsung opens", MD.launchCards())] : []), ...(rows.length ? [part("Album covers", tries, ...rows)] : []));
        acts.append(back(), next()); if (options()) MD.choiceDraws.forEach(f => f(options()));
      },
      5() {
        const wall = el("div", "welcome-wall"), count = el("p", "welcome-count"), left = el("p", "grey"), seen = new Set(); wall.setAttribute("aria-hidden", "true");
        main.replaceChildren(wall, title("You're ready"), count, left);
        const first = btn("Get my first songs", () => { close(); MD.goTo("download"); }, { main: true }), openIt = btn("Open Nightsung", () => close(), { main: true }); let now = null;
        draws = () => {
          const songs = lib.songs(), l = (MD.state() || {}).library || {}, su = setup(), albums = new Set(songs.map(s => s.album).filter(Boolean)).size, busy = l.status === "running";
          for (const s of songs) { if (seen.size >= 21) break; const k = s.album || s.file; if (!(s.flags & 1) || seen.has(k)) continue; seen.add(k); const i = el("img"); i.alt = ""; i.style.setProperty("--n", seen.size); i.src = lib.address("art", s.file); i.onerror = () => i.remove(); wall.append(i); }
          wall.hidden = !seen.size;
          put(count, songs.length ? plural(songs.length, "song") + (albums ? " and " + plural(albums, "album") : "") + (busy ? " so far" : "") : busy ? l.step || "Looking through your music…" : "Your library is empty for now. Paste a link to a song, an album or a playlist to fill it.");
          put(left, su.state === "running" ? "The helpers are still installing. Albums and covers show up when that's done." : su.state === "needs" ? "The helpers aren't there yet, so albums and covers don't show. Click Needs setup in the menu when you have a minute." : "");
          const want = songs.length || busy || su.state !== "ready" ? openIt : first; if (want !== now) { now = want; acts.replaceChildren(back(), want); }
        }; draws();
      }
    };
    function show(n) {
      if (over) return; at = Math.max(1, Math.min(LAST, n)); draws = null; say(""); acts.replaceChildren(); box.dataset.at = at; main.scrollTop = 0; SCREENS[at]();
      [...dots.children].forEach((d, i) => { d.className = i + 1 === at ? "on" : i + 1 < at ? "past" : ""; }); dots.setAttribute("aria-label", "Screen " + at + " of " + LAST);
      if (!again) choose({ changes: { welcome: at } });
      const h = main.querySelector("h1"); if (h) h.focus({ preventScroll: true });
      if (MD.titlebar) MD.titlebar.follow();
    }
    function close() {
      if (over) return; over = true; if (!again) choose({ changes: { welcome: 0 } }); others.forEach(n => { n.inert = false; });
      body.classList.remove("welcoming"); box.classList.add("bye"); const gone = () => box.remove(); if (calm.matches) gone(); else setTimeout(gone, 420); page = null; if (MD.titlebar) MD.titlebar.follow(); draw();
    }
    page = { draw: () => { if (draws) draws(); }, show, close }; show(from || 1);
  }

  // ---- the small bar in the corner, while the helpers go on installing ----
  function drawCorner() {
    const su = setup(), busy = su.state === "running" && !su.version && !page;
    if (busy && !corner) { corner = el("div", "welcome-corner"); const b = el("div", "meter"); b.append(el("i")); corner.append(el("b", "", "Setting up Nightsung"), el("span", "grey"), b); corner.setAttribute("role", "status"); body.append(corner); }
    if (corner) { corner.hidden = !busy; if (busy) { put(corner.children[1], doing(su)); corner.querySelector("i").style.transform = "scaleX(" + far(su) + ")"; } }
    if (wasBusy && su.state === "ready" && !page) toast("Nightsung is all set up."); wasBusy = busy;
  }
  function draw() {
    const o = MD.state() && options(); if (!o) return;
    if (!asked) { asked = true; if (o.welcome > 0) open(o.welcome); settings(); }
    if (page) page.draw(); drawCorner();
  }
  function settings() {
    const s = [...document.querySelectorAll("#controlRows section")].find(n => (n.querySelector("h3") || {}).textContent === "Opening the app"); if (!s) return;
    s.append(MD.buttonRow("The setup screens", "The five screens from the first start, to go through again. Your settings stay until you change them there.", "Open them", () => open(1, true)));
  }
  MD.draws.push(draw); MD.welcome = { open: n => open(n || 1, true), at: () => page };
})();
