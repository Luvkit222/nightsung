// Follow & support: a heart button at the bottom of the menu, and now and then a small card beside it
// that says who made the app and where to follow or support Luvkit.
// Only the links below are used. Nothing is sent anywhere; the app just remembers on this PC
// how often the card was shown (localStorage).
(function () {
  "use strict";

  // ==== Edit your links here. An empty link is hidden, so nothing ever points nowhere. ==============
  const DONATE = "https://ko-fi.com/luvkit222";            // Ko-fi tip page
  const LINKS = [
    { name: "All links", url: "https://luvkit222.github.io/" },     // TikTok and others go on that page: no new version needed for it
    { name: "Instagram", url: "https://www.instagram.com/luvkit222/" },
    { name: "GitHub",    url: "https://github.com/Luvkit222" },
    { name: "Discord",   url: "" },                        // paste the invite link here, e.g. https://discord.gg/…
  ];

  // The free projects this app is built on (full list with licenses: CREDITS.md)
  const CREDITS = [
    { name: "spotDL", url: "https://github.com/spotDL/spotify-downloader" },
    { name: "scdl",   url: "https://github.com/scdl-org/scdl" },
    { name: "yt-dlp", url: "https://github.com/yt-dlp/yt-dlp" },
  ];

  // ==== When the card shows up by itself ===========================================================
  const FIRST_AFTER_OPENS = 3;          // never on the first few opens
  const EVERY_DAYS = 14;                // then at most once every two weeks
  const DELAY_MS = 90 * 1000;           // and only after the app has been open for a while

  const KEY = "luvkit.support";
  const DAY = 24 * 60 * 60 * 1000;
  const read = () => { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { return {}; } };
  const save = s => { try { localStorage.setItem(KEY, JSON.stringify(s)); } catch (e) { /* private mode */ } };

  const HEART = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 21s-7.5-4.6-9.6-9.2C.9 8.4 3 4.5 6.7 4.5c2.1 0 3.6 1.1 4.3 2.4.7-1.3 2.2-2.4 4.3-2.4 3.7 0 5.8 3.9 4.3 7.3C19.5 16.4 12 21 12 21z"/></svg>';

  function make(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text) n.textContent = text;
    return n;
  }
  function link(cls, text, url) {
    const a = make("a", cls, text);
    a.href = url; a.target = "_blank"; a.rel = "noopener noreferrer";
    return a;
  }

  let card = null;
  function close() {
    if (!card) return;
    card.classList.remove("on");
    const gone = card; card = null;
    gone.inert = true;
    const b = document.getElementById("lkBtn"); if (b) b.setAttribute("aria-expanded", "false");
    setTimeout(() => gone.remove(), 180);
  }

  function open(byItself) {
    if (card) return;
    card = make("aside", "lk-card");
    card.setAttribute("role", "dialog");
    card.setAttribute("aria-label", "Follow and support Luvkit");

    const x = make("button", "lk-x", "×");
    x.type = "button"; x.title = "Close"; x.setAttribute("aria-label", "Close");
    x.onclick = () => { close(); const b = document.getElementById("lkBtn"); if (b) b.focus(); };

    const head = make("div", "lk-head");
    head.append(make("strong", "", "Made by Luvkit"),
                make("p", "", "Free, and made with love. If you like it, come say hi."));

    const row = make("div", "lk-links");
    LINKS.filter(l => l.url).forEach(l => row.append(link("lk-chip", l.name, l.url)));

    const foot = make("div", "lk-foot");
    if (DONATE) foot.append(link("lk-main", "Support Luvkit", DONATE));

    const thanks = make("p", "lk-thanks", "Built with ");
    CREDITS.forEach((c, i) => {
      if (i) thanks.append(i === CREDITS.length - 1 ? " & " : ", ");
      thanks.append(link("", c.name, c.url));
    });

    card.append(x, head, row, ...(DONATE ? [foot] : []), thanks);

    if (byItself) {
      const later = make("div", "lk-later");
      const never = make("button", "lk-text", "Don't show this again");
      never.type = "button";
      never.onclick = () => { const s = read(); s.never = true; save(s); close(); };
      later.append(never);
      card.append(later);
    }

    document.body.append(card);
    card.offsetWidth;                                       // so it grows out of the heart instead of just being there
    card.classList.add("on");
    const b = document.getElementById("lkBtn"); if (b) b.setAttribute("aria-expanded", "true");
  }

  function addButton() {
    const before = document.getElementById("themeBtn");
    if (!before || document.getElementById("lkBtn")) return;
    const b = make("button", "btn round lk-btn");
    b.id = "lkBtn"; b.type = "button";
    b.title = "Follow & support"; b.setAttribute("aria-label", "Follow and support");
    b.innerHTML = HEART;
    b.setAttribute("aria-expanded", "false");
    b.onclick = () => (card ? close() : open(false));
    before.before(b);
  }

  function maybeShow() {
    const s = read();
    s.opens = (s.opens || 0) + 1;
    save(s);
    if (s.never || s.opens < FIRST_AFTER_OPENS) return;
    if (s.shown && Date.now() - s.shown < EVERY_DAYS * DAY) return;
    setTimeout(() => {
      if (document.hidden || document.querySelector("dialog[open]")) return;   // don't interrupt
      const now = read(); now.shown = Date.now(); save(now);
      open(true);
    }, DELAY_MS);
  }

  document.addEventListener("keydown", e => { if (e.key === "Escape" && card) close(); });
  document.addEventListener("pointerdown", e => { if (card && !e.target.closest(".lk-card, #lkBtn")) close(); });
  addButton();
  maybeShow();
})();
