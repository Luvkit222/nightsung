// Back and forward: the side buttons of a mouse, Alt with the arrow keys, a swipe on a phone. They walk through the pages
// you've opened, as they do in a browser, and they stay inside the app.
//
// Each page you open is a real step in the browser's history, which only holds its number and name. What it showed (which
// album, how far down) is kept here. library.js says where you are in the library, and can go back there.
(function () {
  "use strict";
  const MD = window.MD, lib = MD && MD.lib;
  if (!lib || !lib.place || !MD.address) return;
  const body = document.body, SOON = 1500;      // a page that opens longer than this after a click or a key opened by itself: not a step
  const steps = [];                             // what each step showed
  let at = history.state && history.state.step || 0, waiting = 0, touched = -SOON, up = false, there = false;
  MD.trail = true;
  history.scrollRestoration = "manual";         // the browser would scroll to the top: it looks when the page has already changed

  const here = () => {
    const page = body.dataset.page;
    return { page, part: page === "organize" ? body.dataset.part : "", big: lib.big(), view: body.dataset.lib || "", lib: page === "library" ? lib.place() : null, down: scrollY };
  };
  const called = x => x ? [x.key, x.kind, x.name].join("|") : "";
  const same = (a, b) => !!a && a.page === b.page && a.part === b.part && a.big === b.big && (!a.lib || !b.lib ||
    a.view === b.view && a.lib.group === b.lib.group && called(a.lib.inside) === called(b.lib.inside) && called(a.lib.artistOf) === called(b.lib.artistOf));
  const write = (how, p) => { steps[at] = p; history[how]({ step: at, page: p.page, part: p.part }, "", MD.address(p.page, p.part)); };

  // ---- A page has opened ------------------------------------------------------------------------
  function later() { if (!waiting) waiting = setTimeout(record, 0); }          // one click can change several things: one step
  function record() {
    waiting = 0;
    const now = here(), was = steps[at], put = up || was && was.big && !now.big && was.page === now.page;
    up = false;
    if (same(was, now)) { steps[at] = now; return; }
    if (put && at && same(steps[at - 1], now)) { there = true; history.back(); return; }     // its own Back button, or the big player put away
    if (performance.now() - touched > SOON) return write("replaceState", now);
    steps.length = ++at;                                                       // what was ahead is gone
    write("pushState", now);
  }
  document.addEventListener("md-page", later);
  document.addEventListener("md-place", later);
  const back = document.getElementById("libBack");
  if (back) back.addEventListener("click", () => { up = true; }, true);
  ["pointerdown", "click", "keydown"].forEach(e => addEventListener(e, ev => { if (ev.isTrusted && !(ev.button > 2) && !ev.altKey) touched = performance.now(); }, true));
  addEventListener("scroll", () => { if (!waiting) { const now = here(); if (same(steps[at], now)) steps[at] = now; } }, { capture: true, passive: true });

  // ---- Back to one, or forward again ----------------------------------------------------------------
  addEventListener("popstate", ev => {
    at = ev.state && ev.state.step || 0;
    if (there) { there = false; return; }                                      // you're looking at it already: only the count moves
    show(steps[at] || { page: ev.state && ev.state.page || body.dataset.page, part: ev.state && ev.state.part || "", big: false, lib: null, down: 0 });
  });
  function show(p) {
    document.querySelectorAll("dialog[open]").forEach(d => d.close());
    MD.closeMenu();
    if (p.page !== body.dataset.page || p.part && p.part !== body.dataset.part) MD.goTo(p.page, p.part || undefined);      // this puts the big player away too
    else if (lib.big() && !p.big) lib.parts.cover.click();
    if (p.lib) { if (MD.libView) MD.libView(p.view); lib.putBack(p.lib); }
    if (p.big && !lib.big() && lib.now()) lib.parts.cover.click();
    if (!p.big) scrollTo(0, p.down);
    clearTimeout(waiting); waiting = 0;
    steps[at] = here();
  }

  // ---- Where the buttons and keys have nothing to go to --------------------------------------------------
  // The browser moves by itself. It's only stopped with something open in front of the page (that closes instead), and at the
  // first page in the app's own window, where the starting screen would be next.
  function stop(ev, isBack) {
    const front = [...document.querySelectorAll("dialog[open]")].pop();
    if (front || document.querySelector(".menu")) { ev.preventDefault(); if (isBack) front ? front.close() : MD.closeMenu(); }
    else if (isBack && !at && window.NIGHTSUNG_WINDOW) ev.preventDefault();
  }
  addEventListener("mouseup", ev => { if (ev.button === 3 || ev.button === 4) stop(ev, ev.button === 3); }, true);
  addEventListener("keydown", ev => {
    const k = ev.key;
    if (ev.altKey && (k === "ArrowLeft" || k === "ArrowRight") || k === "BrowserBack" || k === "BrowserForward") stop(ev, k === "ArrowLeft" || k === "BrowserBack");
  }, true);

  write("replaceState", here());
})();
