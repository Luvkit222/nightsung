// The Activity page: everything the app is doing in one list, what comes next, and what has finished. A small card at
// the bottom of the menu shows the same thing from any page. activity.py makes the list; this only draws it.
(function () {
  "use strict";
  const MD = window.MD, kit = MD && MD.kit;
  if (!kit) return;
  const { el, icon, put, plural, num, span, size, toast, lost, goTo, served } = MD;
  const { btn, go, section, main } = kit;
  const body = document.body, calm = matchMedia("(prefers-reduced-motion: reduce)");
  const EASE = "cubic-bezier(.22,1,.36,1)", NS = "http://www.w3.org/2000/svg";
  const list = () => { const s = MD.state(); return s && s.activity; };

  // ==== Small parts =================================================================================
  /** A ring that fills up, with a picture in the middle. Nothing known yet: a piece of it goes round. */
  function ring(cls) {
    const box = el("span", "act-ring " + (cls || "")), s = document.createElementNS(NS, "svg");
    s.setAttribute("viewBox", "0 0 40 40"); s.setAttribute("aria-hidden", "true");
    ["way", "done"].forEach(c => { const k = document.createElementNS(NS, "circle"); Object.entries({ cx: 20, cy: 20, r: 17, pathLength: 100, class: c }).forEach(([a, v]) => k.setAttribute(a, v)); s.append(k); });
    const pic = el("span", "act-pic");
    box.append(s, pic);
    let was = "";
    return { box, set(name, p, look) {
      if (name !== was) { was = name; pic.replaceChildren(icon(name)); }
      box.classList.toggle("unknown", p == null);
      box.classList.toggle("over", look === "over"); box.classList.toggle("bad", look === "bad");
      s.lastChild.style.strokeDashoffset = p == null ? "" : String(100 - 100 * Math.max(.015, p));
    } };
  }
  const moving = e => !calm.matches && !document.hidden && e.getClientRects().length;
  /** Rows that keep their place: new ones come in, old ones fold away, the rest slide to where they belong. */
  const all = new WeakMap();
  function rows(ul, make, update) {
    const kept = new Map();
    let first = true;
    all.set(ul, kept);
    return items => {
      const was = new Map([...kept].map(([id, r]) => [id, moving(r.li) ? r.li.getBoundingClientRect().top : null]));
      const want = new Set(items.map(i => i.id));
      kept.forEach((r, id) => {
        if (want.has(id)) return;
        kept.delete(id);
        if (!moving(r.li)) { r.li.remove(); return; }
        r.li.inert = true;
        r.li.style.overflow = "hidden";
        r.li.animate([{ height: r.li.offsetHeight + "px", opacity: 1 }, { opacity: 0, offset: .5 }, { height: 0, opacity: 0, paddingTop: 0, paddingBottom: 0, marginTop: 0 }],
          { duration: 260, easing: EASE }).onfinish = () => r.li.remove();
      });
      items.forEach((item, i) => {
        let r = kept.get(item.id);
        const fresh = !r;
        if (fresh) { r = make(item); kept.set(item.id, r); }
        update(r, item);
        const there = [...ul.children].filter(c => !c.inert)[i];
        if (there !== r.li) ul.insertBefore(r.li, there || null);
        if (fresh && !first && moving(r.li)) r.li.animate([{ opacity: 0, transform: "translateY(10px)" }, { opacity: 1, transform: "none" }], { duration: 300, easing: EASE });
      });
      kept.forEach((r, id) => {
        const from = was.get(id);
        if (from == null || !moving(r.li)) return;
        const by = from - r.li.getBoundingClientRect().top;
        if (Math.abs(by) > 2 && Math.abs(by) < 900) r.li.animate([{ transform: "translateY(" + by + "px)" }, { transform: "none" }], { duration: 300, easing: EASE });
      });
      first = false;
    };
  }
  rows.of = ul => all.has(ul) ? [...all.get(ul).values()] : [];
  kit.rows = rows; kit.ring = ring;
  const ago = t => {
    const s = Date.now() / 1000 - t;
    if (s < 60) return "Just now";
    if (s < 3600) return Math.floor(s / 60) + " min ago";
    const d = new Date(t * 1000), today = new Date().toDateString() === d.toDateString();
    return today ? d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }) : d.toLocaleDateString(undefined, { month: "short", day: "numeric" }) + ", " + d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  };
  const isGet = j => j.id.startsWith("get-");
  const meter = () => { const m = MD.pace && MD.pace(); return m && !m.ended ? m : null; };
  /** About how long is left, in seconds; 0 while that can't be said. */
  function left(j) {
    if (isGet(j)) { const m = meter(); return m && m.left || 0; }
    const spent = Date.now() / 1000 - j.began;
    return j.p > .03 && j.total > 3 && spent > 15 ? spent * (1 - j.p) / j.p : 0;
  }
  const share = j => { const m = isGet(j) && meter(), p = m && m.share != null && (list().now.filter(isGet).length === 1 && !list().next.some(n => n.drop)) ? m.share : j.p; return p; };
  const percent = p => p == null ? "" : Math.floor(p * 100) + "%";

  // ==== The page ====================================================================================
  const A = section("for-activity wide-page act-page", "Activity", main);
  const clear = btn("Clear finished", () => go("activity/clear", {}).catch(lost));
  A.head.append(clear);
  const note = el("p", "act-note"), noteWords = el("span");
  note.append(icon("clock"), noteWords); note.hidden = true;
  const tubeBox = el("div"); tubeBox.hidden = true;
  const none = el("div", "act-none"), noneRing = ring("big");
  noneRing.set("check", 1, "over");
  const noneWords = el("div");
  noneWords.append(el("b", "", "All quiet"), el("p", "grey", "Downloads, scans, sorting and everything else the app works on show up here while they run."));
  none.append(noneRing.box, noneWords);
  // the Live sort: songs fall into their folders, and the ones that fail into Failed (index.html draws it)
  const sorter = el("div", "act-sort"), sortHead = el("div", "act-sort-head"), sortWords = el("div", "grow"), sortIdle = el("span", "grey", "Watch songs drop into their folders while they download."), live = MD.$("live");
  const failBtn = btn("", () => MD.failed.open()), hideBtn = btn("Hide", () => MD.live.hide());
  MD.sorting = () => {
    if (!live) return;
    const s = MD.state(), n = (s && s.failed || []).length, on = !live.hidden;
    sortIdle.hidden = on; sorter.classList.toggle("on", on);
    MD.$("liveLine").hidden = !on;
    hideBtn.hidden = !on || !MD.live.over();
    failBtn.hidden = on || !n || !MD.failed;
    if (n) put(failBtn, plural(n, "failed song"));
  };
  if (live) {
    const foot = MD.$("demoBtn").closest(".foot");
    sortWords.append(el("h3", "", "Live sort"), sortIdle, MD.$("liveLine"));
    sortHead.append(sortWords, failBtn, hideBtn, MD.$("demoBtn"), MD.$("liveSort").closest("label"));
    live.querySelector(".live-top").remove(); foot.remove();
    sorter.append(sortHead, live);
  }
  function part(title) { const box = el("div", "act-part"), ul = el("ul", "act-list"); box.append(el("h3", "", title), ul); box.hidden = true; return { box, ul }; }
  const nowPart = part("Now"), nextPart = part("Next"), donePart = part("Finished");
  A.s.append(tubeBox, note, none, sorter, nowPart.box, nextPart.box, donePart.box);
  if (!served) { clear.hidden = true; }

  const open = j => goTo(j.page, j.part || undefined);
  function row(cls, item) {
    const r = { li: el("li", "act-row " + cls), name: el("button", "act-name"), line: el("span", "grey act-line"), side: el("div", "act-side"), item };
    r.name.type = "button"; r.name.dataset.opens = "page";
    r.name.addEventListener("click", () => { if (r.item.page) open(r.item); });
    const words = el("div", "act-words"); words.append(r.name, r.line);
    r.words = words;
    return r;
  }
  function songRow() {
    const r = { li: el("li", "act-song"), name: el("b"), what: el("span", "grey"), bar: el("i") }, m = el("div", "meter");
    m.append(r.bar); r.li.append(r.name, r.what, m);
    return r;
  }
  const drawNow = rows(nowPart.ul, j => {
    const r = row("now", j);
    r.ring = ring(); r.pct = el("b", "act-pct"); r.left = el("span", "grey act-left");
    r.stop = btn("Stop", () => {
      r.stop.disabled = true;
      go("activity/stop", { id: r.item.id }).then(a => { if (!a.ok) { r.stop.disabled = false; toast(a.message); } }).catch(() => { r.stop.disabled = false; lost(); });
    });
    const nums = el("div", "act-nums"); nums.append(r.pct, r.left);
    r.side.append(nums, r.stop);
    r.songs = el("ul", "act-songs"); r.songs.hidden = true;
    r.drawSongs = rows(r.songs, songRow, (x, s) => {
      put(x.name, s.title); x.li.title = [s.title, s.artist].filter(Boolean).join(", ");
      put(x.what, (s.doing || "Starting") + (s.p ? " " + Math.round(s.p * 100) + "%" : ""));
      x.bar.style.transform = "scaleX(" + s.p + ")";
    });
    r.li.append(r.ring.box, r.words, r.side, r.songs);
    return r;
  }, (r, j) => {
    r.item = j;
    const p = share(j), m = isGet(j) ? meter() : null, time = left(j);
    r.ring.set(j.icon, p);
    put(r.name, j.title);
    put(r.line, [j.step, m && m.speed ? size(m.speed) + "/s" : "", m && m.bytes ? size(m.bytes) + " so far" : ""].filter(Boolean).join(", "));
    put(r.pct, percent(p)); put(r.left, time ? "About " + span(time) + " left" : "");
    r.stop.hidden = !j.stop;
    const songs = m ? m.songs : [];
    r.songs.hidden = !songs.length;
    r.drawSongs(songs);
  });
  const drawNext = rows(nextPart.ul, j => {
    const r = row("next", j), b = el("span", "act-dot"); b.append(icon(j.icon));
    const away = btn("Remove", () => { away.disabled = true; go("activity/drop", { id: r.item.id }).then(a => { if (!a.ok) { away.disabled = false; toast(a.message); } }).catch(() => { away.disabled = false; lost(); }); });
    r.away = away;
    r.side.append(away); r.li.append(b, r.words, r.side);
    return r;
  }, (r, j) => { r.item = j; put(r.name, j.title); put(r.line, j.step); r.away.hidden = !j.drop; });
  const drawDone = rows(donePart.ul, j => {
    const r = row("done", j);
    r.mark = el("span", "act-dot"); r.when = el("span", "grey act-left");
    r.side.append(r.when); r.li.append(r.mark, r.words, r.side);
    return r;
  }, (r, j) => {
    r.item = j;
    const look = j.stopped ? "stop" : j.ok ? "check" : "alert";
    if (r.look !== look) { r.look = look; r.mark.replaceChildren(icon(look)); r.li.classList.toggle("bad", look === "alert"); }
    put(r.name, j.title); put(r.line, j.told);
    put(r.when, ago(j.when) + (j.took >= 60 ? ", took " + span(j.took) : ""));
  });

  function drawPage() {
    const a = list();
    if (!a || body.dataset.page !== "activity") return;
    const rest = MD.state().youtube_rests, songs = a.next.filter(n => n.drop).length;
    put(A.line, a.now.length ? plural(a.now.length, "thing") + " running" + (songs ? ", " + num(songs) + " waiting" : "") : songs ? num(songs) + " waiting" : "Nothing running right now");
    const tube = MD.tube && MD.tube.card(tubeBox);
    tubeBox.hidden = !tube; note.hidden = !rest || !!tube;
    if (rest) put(noteWords, "YouTube asked for a break after a lot of downloads. " + (MD.options().auto_retry ? "I look for the songs it turns down on SoundCloud and Bandcamp, and try them on YouTube again " + rest + "." : "Songs it turns down wait under Needs you on the Download page. You can try them again " + rest + " or later."));
    none.hidden = !!(a.now.length || a.next.length) || !!live && !live.hidden;
    MD.sorting();
    nowPart.box.hidden = !a.now.length; nextPart.box.hidden = !a.next.length; donePart.box.hidden = !a.recent.length; clear.hidden = !a.recent.length;
    drawNow(a.now); drawNext(a.next);
    drawDone(a.recent.map(r => Object.assign({ id: r.when + r.title }, r)));
  }

  // ==== In the menu: how many, and a small card while something runs ===================================
  const side = document.querySelector('.bar [data-go="activity"]'), bar = document.querySelector(".bar");
  const badge = el("i", "act-n"); badge.hidden = true;
  if (side) side.append(badge);
  const card = el("button", "act-card"), cardRing = ring("small"), cName = el("b"), cLine = el("span", "grey"), cWords = el("span", "act-words");
  card.type = "button"; card.dataset.opens = "page"; card.hidden = true;
  cWords.append(cName, cLine); card.append(cardRing.box, cWords);
  card.addEventListener("click", () => goTo("activity"));
  bar.append(card);
  let shown = false, newest = null, bye = 0;
  function show(on) {
    if (on === shown) return;
    shown = on;
    if (on) card.hidden = false;
    if (calm.matches || document.hidden) { card.hidden = !on; return; }
    const a = card.animate([{ opacity: 0, transform: "translateY(12px) scale(.97)" }, { opacity: 1, transform: "none" }], { duration: on ? 320 : 180, easing: EASE, direction: on ? "normal" : "reverse", fill: "backwards" });
    a.onfinish = () => { card.hidden = !shown; };
  }
  function drawCard() {
    const a = list();
    if (!a) return;
    const busy = a.now.filter(j => !j.quiet || j.p != null && j.id !== "tempo"), j = busy.find(isGet) || busy[0], last = a.recent[0];
    badge.hidden = !a.now.length; put(badge, String(a.now.length));
    const key = last ? last.when + last.title : "";
    if (newest === null) newest = key;
    if (j) {
      clearTimeout(bye); bye = 0; newest = key;
      const p = share(j), time = left(j);
      cardRing.set(j.icon, p);
      put(cName, j.title);
      put(cLine, [percent(p), time ? span(time) + " left" : j.step].filter(Boolean).join(", "));
      card.title = "What the app is doing";
      card.classList.remove("over");
      show(true);
    } else if (key !== newest && last) {                  // it just ended: say how it went, then go away
      newest = key;
      cardRing.set(last.stopped ? "stop" : last.ok ? "check" : "alert", 1, last.ok ? "over" : "bad");
      put(cName, last.title); put(cLine, last.told);
      card.classList.add("over");
      show(true);
      clearTimeout(bye); bye = setTimeout(() => { bye = 0; show(false); }, 6000);
    } else if (!bye) show(false);
  }
  function draw() { drawCard(); drawPage(); }
  MD.draws.push(draw);
  MD.onPace = draw;
  document.addEventListener("md-page", drawPage);
  setInterval(() => { const a = list(); if (a && !document.hidden && (a.now.length || body.dataset.page === "activity")) draw(); }, 5000);
  if (location.hash === "#activity") goTo("activity");
})();
