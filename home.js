// The Home page, liked songs, and finding a song by its words. newest.py answers it.
(function () {
  "use strict";
  const MD = window.MD, lib = MD && MD.lib, kit = MD && MD.kit;
  if (!lib || !kit) return;
  const { $, el, icon, put, plural, num, toast, lost, goTo, served } = MD;
  const { btn, go, more, section, sheet, main } = kit;
  const body = document.body;
  const on = () => { const m = more(); return !!(m && m.v >= 6); };
  const here = page => body.dataset.page === page;
  const show = img => { if (img && img.dataset.src) { img.loading = "lazy"; img.src = img.dataset.src; img.removeAttribute("data-src"); } };
  const picOf = (s, cls) => { const a = lib.art(s, cls); show(a.querySelector("img")); return a; };

  // ==== Liked songs =========================================================================
  let liked = new Set(), likesRun = -1, likedOnly = false, likesBusy = false;
  function getLikes() {
    if (likesBusy) return;
    likesBusy = true;
    go("likes", {}).then(r => {
      liked = new Set(r.files || []); likesRun = r.run;
      drawHeart();
      if (likedOnly || MD.likedShown) lib.refilter();
      if (lib.hearts) lib.hearts();
    }).catch(() => {}).then(() => { likesBusy = false; });
  }
  function setLike(files, yes) {
    files.forEach(f => { if (yes) liked.add(f); else liked.delete(f); });
    drawHeart();
    if (likedOnly || MD.likedShown) lib.refilter();
    if (lib.hearts) lib.hearts();
    return go("likes/set", { files, on: yes }).then(r => { if (!r.ok) toast(r.message); else if (files.length > 1 || !lib.now() || lib.now().file !== files[0]) toast(r.message); }).catch(lost);
  }
  MD.liked = () => liked;
  MD.setLike = setLike;
  MD.likeOn = on;                    // the right-click menu (library.js) shows Add to Liked songs when this is true

  // a heart on the player
  const heart = MD.button("round-btn like", "heart", "Add to Liked songs", () => { const s = lib.now(); if (s) setLike([s.file], !liked.has(s.file)); });
  lib.parts.mute.parentNode.prepend(heart);
  function drawHeart() {
    const s = lib.now(), yes = !!s && liked.has(s.file);
    heart.hidden = !served || !on();
    heart.classList.toggle("on", yes); heart.setAttribute("aria-pressed", yes);
    const words = yes ? "Remove from Liked songs" : "Add to Liked songs";
    if (heart.title !== words) { heart.title = words; heart.setAttribute("aria-label", words); }
  }
  ["loadstart", "play"].forEach(e => lib.media.addEventListener(e, drawHeart));

  // "Liked" in the library
  $("libLiked").addEventListener("click", () => {
    likedOnly = !likedOnly;
    MD.libKeep = likedOnly ? s => liked.has(s.file) : null;
    $("libLiked").setAttribute("aria-pressed", likedOnly);
    lib.refilter();
  });
  MD.showLiked = () => { if (!likedOnly) $("libLiked").click(); goTo("library"); };

  // ==== Finding a song by its words ===========================================================
  $("libWords").addEventListener("click", findWords);
  function findWords() {
    const sh = sheet("Find a song by its words", "Type a line you remember. It looks through the words saved with your songs.", "wide words-find");
    const [l, i] = kit.field("", "", { hint: "A line from the song" });
    i.type = "search"; i.setAttribute("aria-label", "Words from the song");
    const note = el("p", "grey"), ul = el("ul", "songs plays h-found");
    note.setAttribute("role", "status");
    let wait = 0, n = 0;
    function look() {
      const q = i.value.trim(), me = ++n;
      clearTimeout(wait);
      if (q.length < 3) { ul.replaceChildren(); put(note, ""); return; }
      go("wordsearch", { q }).then(r => {
        if (me !== n || !sh.d.open) return;
        if (!r.ok) { put(note, r.message); ul.replaceChildren(); return; }
        const songs = r.songs.map(x => lib.find(x.file)).filter(Boolean);
        ul.replaceChildren(...r.songs.filter(x => lib.find(x.file)).map((x, k) => {
          const s = lib.find(x.file), li = el("li"), words = el("div", "grow");
          li.tabIndex = 0; li.setAttribute("role", "button"); li.setAttribute("aria-label", "Play " + s.title);
          words.append(el("b", "", s.title), el("span", "grey", s.artist), el("q", "h-line", x.line));
          li.append(picOf(s), words);
          const play = () => { lib.start(songs, k); sh.close(); };
          li.addEventListener("click", play);
          li.addEventListener("keydown", ev => { if (ev.key === "Enter") play(); });
          MD.right(li, () => lib.songItems(s));
          return li;
        }));
        put(note, (r.total ? plural(r.total, "song") + " with those words" : "No song has those words") +
          (r.reading ? ". Still reading the words of your songs: " + num(r.done) + " of " + num(r.of) + "…" :
            ". " + num(r.with_words) + " of your songs have their words saved" + (r.with_words < 100 ? "; Smart sort can find the words of the others." : ".")));
        if (r.reading) wait = setTimeout(look, 2500);
      }).catch(lost);
    }
    i.addEventListener("input", () => { clearTimeout(wait); wait = setTimeout(look, 300); });
    sh.onclose(() => { n++; clearTimeout(wait); });
    sh.inside.append(l, note, ul);
    i.focus();
  }

  // ==== Home ===================================================================================
  const H = section("for-home wide-page is-home home", "", main, $("libPage"));
  put(H.title, window.ON_PHONE ? "Your music" : "Home");     // the phone already says Home at the top
  const again = MD.button("btn round", "again", "Refresh", () => drawHome(true));
  H.head.appendChild(again);
  const box = el("div", "home-in");
  H.s.appendChild(box);

  function card(o) {
    const c = el("div", "h-card" + (o.round ? " round" : "")), pic = o.pic || el("div", "art"), go_ = el("button", "h-play");
    c.tabIndex = 0; c.setAttribute("role", "button"); c.setAttribute("aria-label", o.label || o.title);
    go_.type = "button"; go_.title = "Play"; go_.setAttribute("aria-label", "Play " + o.title); go_.append(icon("play", "solid"));
    const words = el("div", "h-words");
    words.append(el("b", "", o.title), el("span", "grey", o.sub || ""));
    c.append(pic, words);
    if (o.play) { c.appendChild(go_); go_.addEventListener("click", ev => { ev.stopPropagation(); o.play(); }); }
    if (o.open) c.dataset.opens = "";              // glide.js moves the page when one of these opens
    c.addEventListener("click", o.open || o.play);
    c.addEventListener("keydown", ev => { if (ev.target === c && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); (o.open || o.play)(); } });
    if (o.menu) MD.right(c, o.menu);
    return c;
  }
  const songCard = (songs, i) => card({ pic: picOf(songs[i]), title: songs[i].title, sub: songs[i].artist, play: () => lib.start(songs, i), menu: () => lib.songItems(songs[i]) });
  function shelf(title, under, cards, tools) {
    const s = el("section", "h-shelf"), top = el("div", "h-top"), words = el("div", "grow"), row = el("div", "h-row");
    words.append(el("h3", "", title));
    if (under) words.append(el("p", "grey", under));
    top.append(words, ...(tools || []));
    row.append(...cards);
    s.append(top, row);
    return s;
  }
  const empty = (title, words) => { const s = el("section", "h-shelf"); s.append(el("h3", "", title), el("p", "grey h-empty", words)); return s; };

  let homeSign = "", busy = false, due = false, waiting = false, last = 0;
  function drawHome(force) {
    if (!served || !on()) return;
    if (!lib.ready()) { if (!waiting) { waiting = true; lib.load(); } return; }
    if (busy) { due = due || !!force; return; }                  // asked again meanwhile: look again when it's here
    if (!force && Date.now() - last < 4000) return;
    busy = true; again.disabled = true;
    go("home", {}).then(r => { last = Date.now(); if (r.ok !== false) paint(r); }).catch(() => {}).then(() => { busy = false; again.disabled = false; if (due) { due = false; drawHome(true); } });
  }
  function paint(r) {
    const songsOf = files => files.map(f => lib.find(f)).filter(Boolean);
    const recent = songsOf(r.recent), week = songsOf(r.week), then = songsOf(r.then), likes = songsOf(r.liked);
    const parts = [];
    // jump back in: the songs you played last, as tiles
    if (recent.length) {
      const grid = el("div", "h-quick");
      recent.slice(0, 8).forEach((s, i) => {
        const t = el("button", "h-tile"); t.type = "button";
        t.append(picOf(s), el("b", "", s.title));
        t.title = s.title + (s.artist ? " · " + s.artist : "");
        t.addEventListener("click", () => lib.start(recent, i));
        MD.right(t, () => lib.songItems(s));
        grid.appendChild(t);
      });
      parts.push(grid);
    } else parts.push(el("p", "grey h-empty", "Play something from your Library, and the songs you listen to show up here."));
    if (recent.length > 8) parts.push(shelf("Recently played", "", recent.map((s, i) => songCard(recent, i))));
    parts.push(week.length ? shelf("New this week", plural(r.week_n, "song") + " came in the last 7 days", week.map((s, i) => songCard(week, i)),
      [btn("Play all", () => lib.start(week, 0), { icon: "play" })]) : empty("New this week", "No new songs in the last 7 days. Download some from the Download page."));
    if (r.artists.length) parts.push(shelf(r.artists.some(a => a.plays) ? "Your top artists" : "Your artists", r.artists.some(a => a.plays) ? "Who you've played most in the last 3 months" : "The artists you have the most songs of",
      r.artists.map(a => {
        const s = lib.find(a.file), who = s && s.who || a.name;
        return card({ round: true, pic: s ? picOf(s) : el("div", "art"), title: who, sub: a.plays ? plural(a.plays, "play") : a.songs ? plural(a.songs, "song") : "Artist",
          open: () => lib.openArtist(who) });
      })));
    if (r.releases.length) parts.push(shelf("New releases from your artists", "Out lately, and not all on this PC yet", r.releases.map(x => {
      const pic = el("div", "art h-rel"); pic.append(icon(x.kind === "Albums" ? "grid" : "note"));
      return card({ pic, title: x.name, sub: x.artist + " · " + (x.kind || "").replace(/s$/, "") + " · " + x.date, open: () => goTo("organize", "new") });
    }), [btn("See them all", () => goTo("organize", "new"), { icon: "chev" })]));
    else if (!r.news_on) parts.push(empty("New releases from your artists", "Switch on New music in Settings, and new songs from your artists show up here."));
    parts.push(then.length ? shelf("On this day", "What you were playing around " + r.then_day, then.map((s, i) => songCard(then, i)), [btn("Play them", () => lib.start(then, 0), { icon: "play" })])
      : empty("On this day", "A year from now, the songs you're playing these days show up here."));
    parts.push(likes.length ? shelf("Liked songs", plural(r.liked_n, "song") + ". Click the heart on the player, or right-click a song, to add it.", likes.map((s, i) => songCard(likes, i)),
      [btn("Play all", () => lib.start(likes, 0), { icon: "play" }), btn("See all", () => MD.showLiked(), { icon: "chev" })])
      : empty("Liked songs", "Click the heart on the player, or right-click a song and choose Add to Liked songs."));
    box.replaceChildren(...parts);
  }

  // ==== Keeping up with the app ===================================================================
  let started = false;
  function draw() {
    const m = more();
    if (served) {
      body.classList.toggle("nothome", !on());
      if (!on() && m && here("home")) goTo("download");
    }
    if (!on()) return;
    if (!started) {                        // the app opens on Home
      started = true;
      if (here("download") && !location.hash) goTo("home");
    }
    if (m.likes !== likesRun) getLikes();
    drawHeart();
    if (here("home")) {
      const l = MD.state().library, sign = [lib.ready(), l && l.run, m.likes, m.new && m.new.count].join("|");
      if (sign !== homeSign) { homeSign = sign; drawHome(true); } else drawHome();
    }
  }
  MD.home = { on, setLike };
  MD.draws.push(draw);
  document.addEventListener("md-songs", () => { waiting = false; if (MD.state() && here("home")) { homeSign = ""; draw(); } });
  document.addEventListener("md-page", () => { if (here("home")) { homeSign = ""; draw(); } });
  if (!served) {
    body.classList.remove("nothome");
    heart.hidden = true;
    box.append(el("p", "empty grey", "Your Home page shows up here when the app is running: what you played lately, new songs, your top artists, new releases and your liked songs."));
  }
})();
