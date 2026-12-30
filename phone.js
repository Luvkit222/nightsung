// The app on a phone: a menu along the bottom, a small player that stays, and keeping in touch with
// the PC. phone.py adds this and phone.css to the page; on the PC it isn't used.
(function () {
  "use strict";
  const MD = window.MD, { $, el, icon, put, goTo } = MD, body = document.body;

  // ---- The menu along the bottom
  const dock = document.querySelector(".bar .tabs"), PICS = { home: "home", download: "down", library: "note", organize: "folder", ask: "spark", controls: "sliders" };
  dock.className = "dock";
  const act = dock.querySelector('[data-go="activity"]');          // Activity is up beside the title
  if (act) act.classList.remove("side-only");
  dock.querySelectorAll(".side-only").forEach(e => e.remove());   // the PC's menu on the left has more in it
  dock.querySelectorAll("button").forEach(b => {
    const pic = PICS[b.dataset.go];
    if (pic) { const words = el("span", "", b.textContent.trim()); b.replaceChildren(icon(pic), words); return; }
    const count = b.querySelector(".act-n"), words = (b.querySelector("span") || b).textContent.trim();   // Health too
    b.className = "btn round is-more" + (b === act ? " act-top" : ""); b.title = words; b.setAttribute("aria-label", words); b.replaceChildren(icon(b === act ? "pulse" : "pie"), ...(count ? [count] : []));
    $("themeBtn").before(b);
  });
  body.append(dock);
  dock.addEventListener("click", ev => { if (ev.target.closest("button[aria-current]")) scrollTo({ top: 0, behavior: "smooth" }); });
  const title = document.querySelector(".bar h1"), NAMES = { home: "Home", download: "Download", library: "Library", organize: "Organize", ask: "Ask AI", controls: "Settings", health: "Health", activity: "Activity" };
  const named = () => put(title, NAMES[body.dataset.page] || "Nightsung");
  document.addEventListener("md-page", named); named();

  $("pill").addEventListener("click", () => goTo("activity"));

  // ---- The player: tap it to see the song big
  document.querySelector("#player .now").addEventListener("click", ev => { if (ev.target.closest(".said-now") && !body.matches(".song-big")) $("player").querySelector(".cover").click(); });
  const stage = $("stage"), bigger = () => body.classList.toggle("song-big", !stage.hidden && stage.classList.contains("big"));
  new MutationObserver(bigger).observe(stage, { attributes: true, attributeFilter: ["hidden", "class"] });
  let from = null;                                        // ...and swipe down to put it away
  stage.addEventListener("touchstart", ev => { from = ev.target.closest(".sung") ? null : ev.touches[0].clientY; }, { passive: true });
  stage.addEventListener("touchend", ev => { if (from !== null && ev.changedTouches[0].clientY - from > 70) $("player").querySelector(".cover").click(); from = null; });

  // ---- Holding a finger on something does what a right-click does. Android does that by itself.
  if (!/Android/.test(navigator.userAgent)) {
    let hold = 0, x = 0, y = 0, just = 0;
    addEventListener("touchstart", ev => {
      clearTimeout(hold);
      const t = ev.target;
      if (ev.touches.length !== 1 || t.closest("input, textarea, select, .dock, .menu, .sung")) return;
      x = ev.touches[0].clientX; y = ev.touches[0].clientY;
      hold = setTimeout(() => { just = Date.now(); t.dispatchEvent(new MouseEvent("contextmenu", { bubbles: true, cancelable: true, clientX: x, clientY: y })); }, 520);
    }, { passive: true });
    addEventListener("touchmove", ev => { if (Math.hypot(ev.touches[0].clientX - x, ev.touches[0].clientY - y) > 9) clearTimeout(hold); }, { passive: true });
    ["touchend", "touchcancel"].forEach(e => addEventListener(e, () => clearTimeout(hold), { passive: true }));
    addEventListener("click", ev => { if (Date.now() - just < 900) { just = 0; ev.preventDefault(); ev.stopPropagation(); } }, true);
  }

  // ---- Copying: a phone's browser only offers that on pages with https, so it's done the old way
  if (!navigator.clipboard) Object.defineProperty(navigator, "clipboard", { value: { writeText: text => new Promise((ok, no) => {
    const t = el("textarea", "offpage"); t.value = text; t.readOnly = true;
    (document.querySelector("dialog[open]") || body).append(t); t.select(); t.setSelectionRange(0, text.length);
    const done = document.execCommand("copy"); t.remove(); done ? ok() : no();
  }) } });

  // ---- Keeping in touch with the PC
  put($("offlineTitle"), "I can't reach your PC."); put($("offlineText"), "Check that it's on and awake, that Nightsung is open on it, and that this phone is on the same Wi-Fi. I'll keep trying.");
  let trying = 0;
  MD.reach = () => {
    clearTimeout(trying);
    fetch("/phone/in").then(r => r.json()).then(r => { if (r.ok) MD.again(); else location.reload(); }).catch(() => { trying = setTimeout(MD.reach, 3000); });
  };
  let away = 0;
  document.addEventListener("visibilitychange", () => { if (document.hidden) away = Date.now(); else if (Date.now() - away > 15000) MD.reach(); });
  addEventListener("pageshow", ev => { if (ev.persisted) MD.reach(); });
  setInterval(() => { if (!$("closed").hidden) fetch("/phone/in").then(r => { if (r.ok) location.reload(); }).catch(() => {}); }, 5000);   // it was quit on the PC
  if (/^#k=/.test(location.hash)) history.replaceState(null, "", "/");
  dispatchEvent(new Event("resize"));
})();
