// Your profile (name, picture, banner, a few words, the playlists you want to show), and your own
// pictures and banners for artists. myprofile.py keeps them on this PC; music files are never changed.
(function () {
  "use strict";
  const MD = window.MD, lib = MD && MD.lib, kit = MD && MD.kit;
  if (!lib || !kit) return;
  const { $, el, icon, put, plural, toast, lost, goTo, served } = MD;
  const { btn, go, section, sheet, main } = kit;
  const body = document.body;
  const plain = t => String(t || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/\s+/g, " ").trim();
  const whoOf = name => name === "me" ? "me" : "artist:" + plain(name);
  let data = { me: {}, artists: {} };

  const url = n => "/api/picture?n=" + encodeURIComponent(n) + "&t=" + encodeURIComponent(MD.ART);
  const slotOf = who => who === "me" ? data.me : (data.artists[who.slice(7)] || {});
  function took(r) {
    if (r && r.ok === false) { toast(r.message || "That didn't work."); return false; }
    if (r && r.me) data = { me: r.me || {}, artists: r.artists || {} };
    return true;
  }
  function redraw() {
    if (lib.refilter && body.dataset.page === "library") lib.refilter();
    drawSide(); drawPage();
  }

  // ==== Choosing a picture: shrunk on this PC first, so it's small and quick ===============================
  function shrink(file, kind) {
    return new Promise((done, fail) => {
      const img = new Image(), at = URL.createObjectURL(file);
      img.onload = () => {
        const w = img.naturalWidth, h = img.naturalHeight, c = document.createElement("canvas");
        let sx = 0, sy = 0, sw = w, sh = h, ow, oh;
        if (kind === "pic") {                            // a square from the middle
          const side = Math.min(w, h); sx = (w - side) / 2; sy = (h - side) / 2; sw = sh = side;
          ow = oh = Math.min(640, side);
        } else {
          const k = Math.min(1, 2200 / w, 1400 / h); ow = Math.round(w * k); oh = Math.round(h * k);
        }
        c.width = ow; c.height = oh;
        c.getContext("2d").drawImage(img, sx, sy, sw, sh, 0, 0, ow, oh);
        URL.revokeObjectURL(at);
        done(c.toDataURL("image/jpeg", 0.88));
      };
      img.onerror = () => { URL.revokeObjectURL(at); fail(new Error("not a picture")); };
      img.src = at;
    });
  }
  function choose(who, kind) {
    return new Promise(done => {
      const input = el("input"); input.type = "file"; input.accept = "image/*";
      input.addEventListener("change", () => {
        const f = input.files && input.files[0];
        if (!f) return done(false);
        shrink(f, kind).then(d => go("picture/set", { who, kind, data: d }))
          .then(r => { const ok = took(r); if (ok) redraw(); done(ok); })
          .catch(() => { toast("That file couldn't be opened as a picture."); done(false); });
      });
      input.click();
    });
  }
  function reset(who, kind) {
    return go("picture/reset", { who, kind }).then(r => { took(r); redraw(); }).catch(lost);
  }

  // ==== Artists: your picture on their page and their card, your banner behind their name ==================
  function face(pic, name) {
    const own = (data.artists[plain(name)] || {}).pic;
    if (!own || !pic) return;
    let img = pic.querySelector("img");
    if (!img) { img = el("img"); img.alt = ""; img.draggable = false; pic.appendChild(img); }
    img.removeAttribute("data-src"); img.src = url(own);
    pic.classList.add("own-pic");
  }
  function dress(hero, pic, name) {
    face(pic, name);
    const banner = (data.artists[plain(name)] || {}).banner;
    if (banner) {
      const b = el("img", "a-banner"); b.alt = ""; b.draggable = false; b.src = url(banner);
      hero.classList.add("has-banner");
      hero.prepend(b, el("div", "a-shade"));
    }
    const edit = MD.button("round-btn a-edit", "pic", "Change the picture or banner", ev => { ev.stopPropagation(); editPictures(name); });
    hero.appendChild(edit);
  }

  /** The window for changing a picture and a banner, for an artist or for you. */
  function pictureRows(who, where, after) {
    const s = slotOf(who), mine = who === "me";
    const row = (kind, title, help) => {
      const r = el("div", "pf-row"), prev = el("div", "pf-prev " + kind), words = el("div", "grow"), acts = el("div", "pf-acts");
      if (s[kind]) { const i = el("img"); i.alt = ""; i.src = url(s[kind]); prev.appendChild(i); } else prev.appendChild(icon(kind === "pic" ? "person" : "pic"));
      words.append(el("b", "", title), el("p", "grey", help));
      const again = () => pictureRows(who, where, after);
      acts.append(btn(s[kind] ? "Change…" : "Choose…", () => choose(who, kind).then(ok => { if (ok) { again(); if (after) after(); } }), { icon: "pic" }));
      if (s[kind]) acts.append(btn(kind === "pic" && !mine ? "Use the album art" : "Remove", () => reset(who, kind).then(() => { again(); if (after) after(); })));
      r.append(prev, words, acts);
      return r;
    };
    where.replaceChildren(
      row("pic", mine ? "Profile picture" : "Profile picture", mine ? "A round picture next to your name." : "Shown instead of their album art."),
      row("banner", "Banner", "A wide picture across the top of the page."));
  }
  function editPictures(name) {
    const who = whoOf(name), sh = sheet("Pictures for " + name, "Only this app shows them. Your music files aren't changed."), box = el("div", "pf-rows");
    sh.inside.appendChild(box);
    pictureRows(who, box);
    sh.foot(btn("Done", sh.close, { main: true }));
  }

  // ==== Your profile ============================================================================================
  const lists = () => (MD.lists ? MD.lists.get() : Promise.resolve([]));
  const myName = () => data.me.name || "Your profile";
  const P = section("for-profile wide-page me-page", "", main, $("libPage"));
  P.head.remove();
  const page = el("div", "me-in"); P.s.appendChild(page);

  function avatar(cls) {
    const a = el("div", "me-av " + (cls || ""));
    if (data.me.pic) { const i = el("img"); i.alt = ""; i.draggable = false; i.src = url(data.me.pic); a.appendChild(i); }
    else a.append(el("span", "", (data.me.name || "?").trim().charAt(0).toUpperCase() || "?"));
    return a;
  }

  let waits = 0;
  function drawPage() {
    if (body.dataset.page !== "profile") return;
    if (!lib.ready()) { lib.load(); if (waits++ < 40) setTimeout(drawPage, 500); } else waits = 0;
    const me = data.me, top = el("div", "me-top" + (me.banner ? " has-banner" : ""));
    if (me.banner) { const b = el("img", "me-banner"); b.alt = ""; b.src = url(me.banner); top.append(b); }
    top.append(el("div", "me-shade"));
    const av = avatar("big"); av.title = "Change your picture"; av.tabIndex = 0; av.setAttribute("role", "button");
    av.addEventListener("click", () => choose("me", "pic"));
    const words = el("div", "me-words");
    words.append(el("p", "a-eyebrow", "Profile"), el("h2", "a-name", myName()));
    if (me.bio) words.append(el("p", "me-bio", me.bio));
    const line = el("p", "a-line"); words.append(line);
    const acts = el("div", "a-acts");
    acts.append(btn("Edit profile", editProfile, { main: true, icon: "pen" }), btn("Choose playlists", choosePlaylists, { icon: "list" }));
    words.append(acts);
    const bannerBtn = MD.button("round-btn a-edit", "pic", me.banner ? "Change the banner" : "Add a banner", () => choose("me", "banner"));
    top.append(av, words, bannerBtn);

    const shelf = el("div", "me-shelf");
    page.replaceChildren(top, shelf);
    lists().then(all => {
      const shown = (me.shown || []).map(id => all.find(p => String(p.id) === id)).filter(Boolean);
      const liked = MD.liked ? MD.liked().size : 0;
      put(line, [plural(all.length, "playlist"), liked && plural(liked, "liked song"), plural(lib.songs().length, "song") + " in your library"].filter(Boolean).join(" · "));
      const h = el("h3", "me-h", "Playlists");
      if (!shown.length && !me.liked) {
        const e = el("div", "empty grey");
        e.append(el("p", "", all.length ? "Choose which of your playlists to show here." : "No playlists yet. Right-click a song and choose Add to playlist, or ask Ask AI to make one."));
        if (all.length) e.append(btn("Choose playlists", choosePlaylists, { icon: "list" }));
        shelf.replaceChildren(h, e);
        return;
      }
      const row = el("div", "me-cards");
      if (me.liked && MD.lists) row.appendChild(card("Liked songs", plural(liked, "song"), likedPic(), () => MD.lists.liked()));
      shown.forEach(p => row.appendChild(card(p.name, "Playlist · " + plural(p.files.length, "song"), MD.lists.mosaic(p.files, p), () => MD.lists.open(p), () => MD.lists.play(p))));
      shelf.replaceChildren(h, row);
    }).catch(() => {});
  }
  function likedPic() { const a = el("div", "art mosaic liked-art"); a.append(icon("heart")); return a; }
  function card(name, sub, pic, open, play) {
    const c = el("div", "l-card"), words = el("div", "words"), text = el("div");
    c.tabIndex = 0; c.setAttribute("role", "button"); c.setAttribute("aria-label", "Open " + name); c.title = name;
    if (play) {
      const p = el("button", "l-play"); p.type = "button"; p.title = "Play"; p.setAttribute("aria-label", "Play " + name); p.appendChild(icon("play"));
      p.addEventListener("click", ev => { ev.stopPropagation(); play(); });
      pic.appendChild(p);
    }
    text.append(el("div", "name", name), el("div", "by", sub));
    words.append(text); c.append(pic, words);
    c.addEventListener("click", open);
    c.addEventListener("keydown", ev => { if (ev.target === c && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); open(); } });
    return c;
  }

  function save(change) {
    const me = Object.assign({ name: data.me.name || "", bio: data.me.bio || "", shown: data.me.shown || [], liked: !!data.me.liked }, change);
    return go("profile/save", me).then(r => { took(r); redraw(); return r; });
  }
  function editProfile() {
    const sh = sheet("Edit profile", "Kept on this PC only."), [nl, name] = kit.field("Your name", data.me.name || "", { hint: "What to call you" });
    const [bl, bio] = kit.field("About you", data.me.bio || "", { area: true, hint: "A few words, if you like" });
    name.maxLength = 60; bio.maxLength = 400; bio.rows = 3;
    const pics = el("div", "pf-rows");
    sh.inside.append(nl, bl, pics);
    pictureRows("me", pics);
    const ok = btn("Save", () => kit.wait(ok, "Saving…", () => save({ name: name.value.trim(), bio: bio.value.trim() }))
      .then(r => { if (r && r.ok !== false) { sh.close(); toast("Profile saved."); } else sh.say((r && r.message) || "It couldn't be saved.", true); }), { main: true });
    sh.foot(btn("Cancel", sh.close), ok);
    name.focus();
  }
  function choosePlaylists() {
    lists().then(all => {
      const sh = sheet("Playlists on your profile", "Tick the ones to show."), box = el("div", "pf-picks"), ticks = [];
      const tick = (id, words, sub, on) => {
        const l = el("label", "tick pf-pick"), i = el("input"); i.type = "checkbox"; i.checked = on; i.value = id;
        l.append(i, el("span", "", words), el("small", "grey", sub)); ticks.push(i); return l;
      };
      const shown = new Set(data.me.shown || []);
      box.append(tick("__liked", "Liked songs", plural(MD.liked ? MD.liked().size : 0, "song"), !!data.me.liked));
      all.forEach(p => box.append(tick(String(p.id), p.name, plural(p.files.length, "song"), shown.has(String(p.id)))));
      if (!all.length) box.append(el("p", "grey", "You have no playlists yet."));
      sh.inside.appendChild(box);
      const ok = btn("Save", () => kit.wait(ok, "Saving…", () => save({
        liked: ticks.some(i => i.value === "__liked" && i.checked),
        shown: ticks.filter(i => i.value !== "__liked" && i.checked).map(i => i.value) })).then(r => { if (r && r.ok !== false) sh.close(); }), { main: true });
      sh.foot(btn("Cancel", sh.close), ok);
    });
  }

  // ==== In the menu on the left: you, at the top =================================================================
  const nav = document.querySelector(".bar .tabs");
  const side = el("button", "side-only me-side"); side.type = "button"; side.dataset.go = "profile";
  side.addEventListener("click", () => goTo("profile"));
  if (nav) nav.prepend(side);
  function drawSide() {
    side.replaceChildren(avatar("small"), el("span", "", myName()));
    side.title = data.me.name ? "Your profile" : "Make your profile";
  }
  drawSide();

  document.addEventListener("md-page", drawPage);
  if (location.hash === "#profile") goTo("profile");
  if (served) go("profile/get", {}).then(r => {
    took(r);
    drawSide(); drawPage();
    if (Object.keys(data.artists).length && lib.refilter && body.dataset.page === "library") lib.refilter();
  }).catch(() => {});

  MD.faces = { face, dress, edit: editPictures, data: () => data };
})();
