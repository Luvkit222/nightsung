// YouTube next to the app, in the same window: opening it, and what the app does while a video plays. The window program puts it there
// (desktop/src/side.rs) with its buttons around it (yt.html); this side pauses the music for a video, and takes over what you want to download.
(function () {
  "use strict";
  const MD = window.MD, lib = MD && MD.lib;
  if (!lib || window.ON_PHONE || !(window.NIGHTSUNG_WINDOW >= 4) || !window.BroadcastChannel) return;
  const { el, icon, toast } = MD, media = lib.media, line = new BroadcastChannel("nightsung-yt");
  const search = q => "https://www.youtube.com/results?" + new URLSearchParams({ search_query: q });
  let there = false, playing = false, owed = false, back = 0, mine = "", sign = "";

  function open(url) { there = true; window.open("/nightsung/side" + (url ? "?" + new URLSearchParams({ u: url }) : "")); mark(); }
  function close() { window.open("/nightsung/side-close"); }
  function tell(all) {
    if (!there) return;
    const s = lib.now(), css = getComputedStyle(document.body), m = { song: s ? { title: s.title, by: s.who || s.artist } : null, dark: css.colorScheme.includes("dark"),
      colours: Object.fromEntries(["--solid", "--text", "--grey", "--accent", "--on-accent", "--row", "--line"].map(n => [n, css.getPropertyValue(n).trim()])) }, now = JSON.stringify(m);
    if (all || now !== sign) { sign = now; line.postMessage(m); }
  }
  /** The music waits while a video plays, and goes on a moment after it stops. */
  function heard(on) {
    if (on === playing) return; playing = on; clearTimeout(back);
    if (on) { if (!media.paused) { owed = true; mine = "pause"; media.pause(); } }
    else if (owed) back = setTimeout(() => { if (owed && !playing && media.paused) { owed = false; mine = "play"; media.play().catch(() => { mine = ""; }); } }, 1200);
  }
  line.onmessage = ev => {
    const m = ev.data || {};
    if (m.hello) { there = true; mark(); tell(true); }
    if ("playing" in m) { heard(m.playing === true); tell(); }
    if (typeof m.get === "string" && /^https:\/\/www\.youtube\.com\/(watch\?v=|shorts\/)[\w-]+$/.test(m.get) && MD.get) { MD.get.take(m.get); toast("The link is in the box. Check that it's the right song, then get it."); }
  };
  // you start the music yourself: the video stops for it. You pause it yourself: it stays paused.
  media.addEventListener("play", () => { if (mine === "play") { mine = ""; return; } owed = false; if (playing) window.open("/nightsung/side-pause"); });
  media.addEventListener("pause", () => { if (mine === "pause") mine = ""; else owed = false; });
  ["play", "loadstart"].forEach(e => media.addEventListener(e, () => setTimeout(tell, 60)));
  MD.ytClosed = () => { there = false; heard(false); mark(); };

  // ---- where it's opened: the menu, a key, and "Look on YouTube" anywhere
  const ask = document.querySelector('.bar [data-go="ask"]'), side = el("button", ask ? ask.className : ""); side.type = "button"; side.append(icon("film"), el("span", "", "YouTube")); side.title = "YouTube next to your music (Ctrl+Y)"; side.addEventListener("click", () => there ? close() : open()); if (ask) ask.after(side);
  const mark = () => side.setAttribute("aria-pressed", there);
  document.addEventListener("keydown", ev => { if (ev.ctrlKey && !ev.shiftKey && !ev.altKey && ev.key.toLowerCase() === "y" && !ev.target.closest("input, textarea")) { ev.preventDefault(); there ? close() : open(); } });
  const real = window.open.bind(window);
  window.open = (url, ...more) => { const u = String(url || ""); if (/^https:\/\/(www\.|m\.)?(youtube\.com\/|youtu\.be\/)/.test(u)) { open(u.replace("://m.", "://www.")); return null; } return real(url, ...more); };
  document.addEventListener("click", ev => { const a = ev.target.closest && ev.target.closest('a[href^="https://www.youtube.com/"], a[href^="https://youtu.be/"]'); if (a && !ev.ctrlKey) { ev.preventDefault(); open(a.href); } });
  MD.yt = { open, close, find: (title, by) => open(search((by ? by + " " : "") + title)), there: () => there };
  mark();
})();
