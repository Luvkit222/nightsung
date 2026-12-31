// More music folders than one: the list under "Music library" in Settings. The main folder is where new music goes and what's sorted;
// the others are played from. places.py and music_downloader.py do the work and remember them.
(function () {
  "use strict";
  const MD = window.MD, lib = MD && MD.lib, kit = MD && MD.kit;
  if (!lib || !kit || window.ON_PHONE || !MD.served) return;
  const { $, el, icon, put, plural, toast, lost, sure } = MD, { go, btn, wait } = kit;
  /** The list, for Settings and for the first start. */
  function list(o) {
    const box = el("div", "places"), rows = el("ul"), add = btn("Add another folder…", () => wait(add, "Choosing…", () => go("places/add", {})).then(r => { if (r && r.message) toast(r.message); if (r && r.ok && o && o.added) o.added(); }), { icon: "folder" });
    if (!(o && o.bare)) box.append(el("b", "", "Other music folders"), el("p", "grey", "Songs in these show up in your library too. New music goes to the folder above, and only that one is sorted.")); box.append(rows, add); let sign = "";
    box.draw = () => {
      const all = (MD.state() || {}).places || [], now = JSON.stringify(all); if (now === sign) return; sign = now; rows.hidden = !all.length;
      rows.replaceChildren(...all.map(p => {
        const li = el("li"), w = el("div"), more = el("button", "btn round"); more.type = "button"; more.title = "More"; more.setAttribute("aria-label", "More for " + p.name); more.append(icon("dots"));
        w.append(el("b", "", p.name), el("span", "grey", p.path), el("span", p.there ? "grey" : "warn-text", p.there ? plural(p.songs, "song") : "Not connected. Its songs come back when you plug it in."));
        const items = () => [{ icon: "folder", words: "Show in File Explorer", run: () => go("song/folder", { file: "*" + p.name + "/" }).then(r => { if (r.ok === false) toast(r.message); }).catch(lost) },
          { icon: "home", words: "Make this the main folder", run: () => sure("Make “" + p.name + "” your main folder?", "New music goes there from now on, and that's the one that's sorted. Your main folder of now joins this list. Playlists and likes stay as they are.", "Make it the main one").then(y => y && go("places/main", { name: p.name }).then(r => toast(r.message)).catch(lost)) },
          { icon: "cross", words: "Take it off the list", run: () => sure("Take “" + p.name + "” off the list?", "Its songs leave your library here. The files stay where they are, and if you add it again, your playlists and likes fit again.", "Take it off").then(y => y && go("places/remove", { name: p.name }).then(r => toast(r.message)).catch(lost)) }];
        more.addEventListener("click", () => MD.menu(items(), more)); MD.right(li, items); li.append(icon("folder"), w, more); return li;
      }));
    };
    box.draw(); return box;
  }
  const at = $("folder"), mine = at && list(); if (mine) { const two = at.parentNode.querySelector(".two"); (two || at).after(mine); MD.draws.push(mine.draw); }
  MD.places = { list };
})();
