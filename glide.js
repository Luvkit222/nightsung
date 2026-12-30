// How the app moves. The highlight of every row of tabs slides over to the one you click. Pages slide in the
// direction you went, what you open comes towards you, and a cover flies from where you clicked to where it
// belongs. Nothing moves when the PC asks for less motion. The numbers are in tasks.css.
(function () {
  "use strict";
  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  const picked = 'button[aria-current], button[aria-pressed="true"]';
  const known = new WeakMap();
  const sizes = new ResizeObserver(list => list.forEach(e => { const t = e.target.closest(".tabs"); if (t) place(t, false); }));

  function skip(tabs) {
    return !!tabs.closest(".phone .bar, .phone .parts");
  }
  function setup(tabs) {
    if (known.has(tabs) || skip(tabs)) return;
    const pill = document.createElement("i");
    pill.className = "glide"; pill.setAttribute("aria-hidden", "true");
    tabs.prepend(pill);
    if (getComputedStyle(tabs).position === "static") tabs.style.position = "relative";
    known.set(tabs, { pill, at: null, anim: null });
    new MutationObserver(() => place(tabs, true)).observe(tabs, { subtree: true, attributes: true, attributeFilter: ["aria-current", "aria-pressed", "hidden"] });
    sizes.observe(tabs);
    [...tabs.children].forEach(b => { if (b !== pill) sizes.observe(b); });
    place(tabs, false);
  }
  function place(tabs, moving) {
    const k = known.get(tabs);
    if (!k) return;
    const on = [...tabs.querySelectorAll(":scope > " + picked.split(", ").join(", :scope > "))].filter(b => !b.hidden);
    const b = on.length === 1 ? on[0] : null;
    if (!b || !b.offsetWidth) {            // none, several, or not on the screen: the plain look
      tabs.classList.toggle("glided", false);
      k.pill.classList.remove("on");
      if (!b) k.at = null;
      return;
    }
    const to = { x: b.offsetLeft, y: b.offsetTop, w: b.offsetWidth, h: b.offsetHeight };
    const from = k.at, same = from && from.x === to.x && from.y === to.y && from.w === to.w && from.h === to.h;
    k.at = to;
    tabs.classList.add("glided");
    const p = k.pill;
    p.style.width = to.w + "px"; p.style.height = to.h + "px";
    p.style.transform = "translate(" + to.x + "px," + to.y + "px)";
    p.classList.add("on");
    if (!moving || !from || same || calm.matches || !p.animate || !from.w) return;
    if (k.anim) k.anim.cancel();
    const frame = r => ({ transform: "translate(" + r.x + "px," + r.y + "px)", width: r.w + "px", height: r.h + "px" });
    k.anim = p.animate([frame(from), frame(to)], { duration: 260, easing: "cubic-bezier(.22,1,.36,1)" });
    k.anim.onfinish = () => { k.anim = null; };
  }
  function scan(root) { (root || document).querySelectorAll(".tabs").forEach(setup); }

  // pages arriving
  let was = "";
  function arrive() {
    const b = document.body, now = b.dataset.page + "|" + (b.dataset.page === "organize" ? b.dataset.part : "");
    if (now === was) return;
    const first = !was;
    was = now;
    scan();
    if (first || calm.matches || root.classList.contains("moving")) return;      // move() does it
    cascade();
    document.querySelectorAll("main > *:not(.bar)").forEach(e => {
      if (!e.offsetParent && getComputedStyle(e).position !== "fixed") return;
      if (getComputedStyle(e).position === "fixed") return;
      e.classList.remove("arrive");
      void e.offsetWidth;
      e.classList.add("arrive");
      e.addEventListener("animationend", () => e.classList.remove("arrive"), { once: true });
    });
    document.querySelectorAll(".tabs").forEach(t => place(t, true));
  }

  // ---- The pages themselves ----------------------------------------------------------------------
  // A click on something that opens a page is caught here, then passed on while the browser films the change
  // (a "view transition"). The rest of the app doesn't know: it just gets its click. From the keyboard, and in
  // a browser that can't do this, arrive() above is used instead.
  const root = document.documentElement;
  const MOVERS = "[data-go], [data-part-go], .bar [data-lib], .side-list, .b-tile, .l-card, #libBack, [data-group], [data-opens]";
  const seen = e => { if (!e || !e.isConnected || !e.getClientRects().length) return false; const r = e.getBoundingClientRect(); return r.width > 8 && r.bottom > 40 && r.top < innerHeight - 40; };
  const at = id => document.getElementById(id);
  let moving = null, named = null;
  const unname = () => { if (named) { named.style.viewTransitionName = ""; named = null; } };
  const name = e => { unname(); named = e; e.style.viewTransitionName = "cover"; };
  const big = () => !!(window.MD && MD.lib && MD.lib.big());

  /** Which way it goes: along the menu or the tabs, "in" to something, "out" of it, or the player growing. */
  function wayOf(b) {
    if (b.id === "libBack") return "out";
    if (b.dataset.opens === "big") {
      if (!big()) return "big";
      return b.getAttribute("aria-pressed") === "false" ? "" : "small";        // words and queue swap places in the big player
    }
    const row = b.closest(".bar, .dock") || b.closest(".parts, .tabs");
    if (!row) return "in";
    const on = [...row.querySelectorAll('[aria-current], [aria-pressed="true"]')].find(e => e.offsetWidth && e.matches(MOVERS));
    if (on === b) {                        // you're here already, unless you're inside an album or a search
      const s = b.matches('[data-lib]:not([data-lib="liked"]), [data-group]') && window.MD && MD.lib && MD.lib.state();
      return s && (s.inside || s.artist || s.find) ? "out" : "";
    }
    if (!on) return "in";
    const a = on.getBoundingClientRect(), z = b.getBoundingClientRect(), x = z.left - a.left, y = z.top - a.top;
    return Math.abs(y) > Math.abs(x) ? y > 0 ? "down" : "up" : x > 0 ? "right" : "left";
  }
  const heroPic = () => [at("libCover"), document.querySelector("#libArtist .a-pic")].find(seen) || null;
  const bigPic = () => { const p = window.MD && MD.lib && MD.lib.parts; return p && seen(p.bigArt) ? p.bigArt : null; };
  function coverFrom(b, way) {
    if (way === "big") return [MD.lib.parts.cover].find(seen) || null;
    if (way === "small") return bigPic();
    if (way === "out") return b.id === "libBack" ? heroPic() : null;
    if (way !== "in" && !b.matches(".side-list")) return null;
    const pic = b.querySelector(".art");
    return seen(pic) ? pic : null;
  }
  function coverTo(way, left) {
    if (way === "big") return bigPic();
    if (way === "small") return [MD.lib.parts.cover].find(seen) || null;
    if (way !== "out") return document.body.dataset.page === "library" ? heroPic() : null;
    const key = left && "group " + (left.inside ? left.inside.key : left.artistKey);
    const tile = key && [...document.querySelectorAll("#libSpace .song, #libArtist .a-card")].find(e => e.dataset.file === key && e.getClientRects().length);
    const pic = tile && tile.querySelector(".art"), boxed = tile && tile.closest(".lib-box, #libArtist");
    if (!seen(pic)) return null;
    const p = pic.getBoundingClientRect(), b = boxed ? boxed.getBoundingClientRect() : p;
    return p.top > b.top - p.height / 2 && p.bottom < b.bottom + p.height / 2 ? pic : null;      // only when it's on the screen
  }
  const ready = e => {                     // its picture, but never wait long for it
    const img = e && e.querySelector("img");
    return img && img.src && img.decode ? Promise.race([img.decode().catch(() => {}), new Promise(r => setTimeout(r, 90))]) : null;
  };
  /** Covers and rows come up one after the other. */
  function cascade(but) {
    const all = [...document.querySelectorAll(".h-card, .l-card, .b-tile, .a-card, #libSpace .song, .a-track")].filter(e => e !== but && !(but && e.contains(but)) && seen(e)).slice(0, 28);
    const places = new Map(all.map(e => [e, e.getBoundingClientRect()]));
    all.sort((a, b) => places.get(a).top - places.get(b).top || places.get(a).left - places.get(b).left);
    all.forEach((e, i) => e.animate([{ opacity: 0, translate: "0 16px" }, { opacity: 1, translate: "0 0" }],
      { duration: 320, delay: Math.min(i * 16, 260), easing: "cubic-bezier(.22,1,.36,1)", fill: "backwards" }));
  }

  function move(b, way) {
    const st = window.MD && MD.lib && MD.lib.state();
    unname();
    const from = coverFrom(b, way);
    if (from) name(from);
    root.classList.add("moving");
    root.dataset.way = way;
    root.dataset.held = b.matches("[data-part-go]") ? "parts" : b.matches("[data-group]") ? "tools" : "";
    let passed = false;
    const pass = () => { if (!passed) { passed = true; b.click(); } };
    let t;
    try {
      t = moving = document.startViewTransition(async () => {
        pass();
        if (moving !== t) return;          // you clicked on already
        unname();
        const to = from ? coverTo(way, st) : null;
        if (to) { await ready(to); if (moving !== t) return; name(to); }
        if (way !== "big" && way !== "small") cascade(to);
      });
    } catch (e) { clear(); pass(); return; }
    function clear() { unname(); moving = null; root.classList.remove("moving"); delete root.dataset.way; delete root.dataset.held; }
    const quiet = () => {};
    t.ready.catch(quiet); t.updateCallbackDone.catch(quiet);
    t.finished.catch(quiet).then(() => { if (moving === t) clear(); });
  }
  if (document.startViewTransition) addEventListener("click", ev => {
    if (!ev.isTrusted || !ev.detail || ev.button || ev.ctrlKey || ev.shiftKey || ev.metaKey || ev.altKey) return;
    if (calm.matches || document.hidden || !ev.target.closest) return;
    const b = ev.target.closest(MOVERS), near = ev.target.closest("button, a, input, select, [role=button], .link");
    if (!b || near && near !== b && b.contains(near)) return;                 // a button inside the card: its own job
    if (b.disabled || document.querySelector("dialog[open], .song.chosen")) return;
    const way = wayOf(b);
    if (!way) return;
    ev.stopImmediatePropagation(); ev.preventDefault();
    move(b, way);
  }, true);

  // While the browser films a change, the page under it gets no clicks: they land on nothing. So a press ends the
  // film at once, and its click goes to what is under the pointer.
  let pressed = null;
  if (document.startViewTransition) {
    addEventListener("pointerdown", ev => {
      pressed = moving;
      if (moving && moving.skipTransition) moving.skipTransition();
    }, true);
    addEventListener("click", ev => {
      const t = pressed;
      pressed = null;
      if (!t || !ev.isTrusted || !ev.detail || ev.button || ev.target !== root) return;
      const { clientX: x, clientY: y } = ev;
      t.finished.catch(() => {}).then(() => {
        const e = document.elementFromPoint(x, y), b = e && e.closest(MOVERS + ", button, a, input, select, [role=button], .song");
        if (!b || b.disabled) return;
        if (b.matches("input, select")) b.focus();
        e.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true, view: window, detail: 1, clientX: x, clientY: y }));
      });
    }, true);
  }

  function start() {
    scan();
    new MutationObserver(arrive).observe(document.body, { attributes: true, attributeFilter: ["data-page", "data-part"] });
    new MutationObserver(list => list.forEach(m => m.addedNodes.forEach(n => {
      if (n.nodeType !== 1) return;
      if (n.classList.contains("tabs")) setup(n); else if (n.querySelector(".tabs")) n.querySelectorAll(".tabs").forEach(setup);
    }))).observe(document.body, { childList: true, subtree: true });
    arrive();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
})();
