// Keeps the words of a song with the singing. library.js draws them; this says when each line and each word is due.
// Best: the app has listened to the song and knows when each word is sung (wordtimes.py). Until then it goes by the time
// written for each line, how many syllables it has, and how fast this song's lines usually go. It also holds the presets:
// how early a line comes up, how its words light up, and whether they move with the beat or glow with the voice (rhythm.py).
(function () {
  "use strict";
  const MD = window.MD;
  if (!MD) return;
  // library.js has these two for everyone, but it needs this file first
  const kept = (k, other) => { try { return localStorage.getItem("md-" + k) || other; } catch (e) { return other; } };
  const keep = (k, v) => { try { localStorage.setItem("md-" + k, v); } catch (e) { /* fine */ } };
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

  // ==== The presets =======================================================================================
  // lead: how long before it's sung a line comes up. glide: how long that takes. by: each word when it's sung, colour that
  // runs through the words, or the line as a whole. bounce: moves with the beat. glow: gets brighter with the voice.
  const PRESETS = [
    { id: "natural", name: "Natural", about: "Each word lights up as it's sung", lead: .34, glide: .62, by: "word" },
    { id: "sing", name: "Sing along", about: "The next line is ready early, and colour runs through every word", lead: .8, glide: .55, by: "sweep" },
    { id: "beat", name: "On the beat", about: "The words bounce with the beat", lead: .3, glide: .5, by: "word", bounce: 1 },
    { id: "voice", name: "With the voice", about: "The louder the singing, the brighter the words", lead: .34, glide: .62, by: "word", glow: 1 },
    { id: "ahead", name: "Read ahead", about: "Whole lines, a second before they're sung", lead: 1.15, glide: .8, by: "line" },
    { id: "calm", name: "Calm", about: "Whole lines, with slow and soft moves", lead: .55, glide: 1.35, by: "line" }];
  let now = PRESETS.find(p => p.id === kept("sync-preset", "")) || PRESETS[0];

  // ==== Syllables ===========================================================================================
  const BLOCKS = /[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]/;       // Japanese, Chinese and Korean: about one a letter, and no spaces to go by
  function syllables(word) {
    const own = (word.match(new RegExp(BLOCKS, "g")) || []).length;
    if (own) return own;
    const w = word.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
    const latin = w.replace(/[^a-z]/g, "");
    if (latin) return Math.max(1, (latin.replace(/([^aeiouyl])e$|([^aeiouysxz])es$|([^aeiouytd])ed$/, "$1$2$3").match(/[aeiouy]+/g) || []).length);
    const other = (w.match(/[\u0430\u0435\u0451\u0438\u043e\u0443\u044b\u044d\u044e\u044f\u0456\u0457\u0454\u03b1\u03b5\u03b7\u03b9\u03bf\u03c5\u03c9]/g) || []).length;      // Cyrillic and Greek
    return other || (/[\p{L}\p{N}]/u.test(w) ? Math.max(1, Math.round(w.length / 2.5)) : 0);
  }
  /** A line in the parts that light up one by one: { text, syl, space }. A part is a word; in Japanese, Chinese and Korean it's a letter. */
  function split(text) {
    const out = [];
    text.split(/\s+/).filter(Boolean).forEach((w, i) => {
      const bits = BLOCKS.test(w) ? w.match(/[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af][^\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]*|[^\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]+/g) : [w];
      bits.forEach((b, k) => out.push({ text: b, syl: syllables(b), space: i > 0 && k === 0 }));
    });
    return out;
  }

  // ==== How the song moves ======================================================================================
  const LEVELS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz";
  /** What rhythm.py said, ready to use: { step, voice: how loud the singing is, from 0 to 1, beats, bpm }. */
  const read = r => r && r.voice ? { step: r.step, voice: Float32Array.from(r.voice, c => LEVELS.indexOf(c) / 61), beats: r.beats || [], bpm: r.bpm || 0 } : null;
  const level = (r, t) => { const k = t / r.step - .5, i = Math.floor(k); return i < 0 || i + 1 >= r.voice.length ? 0 : r.voice[i] + (r.voice[i + 1] - r.voice[i]) * (k - i); };

  // ==== When each word is due ====================================================================================
  /** Give every line its start and end (from, end), and every word its time (t, end). lines: { t, text, parts, marks, till } in
      order; marks are the times of its parts when they're known, and till is when the last one is over. long: how long the song is. */
  function time(lines, long) {
    lines.forEach((x, i) => {
      const next = i + 1 < lines.length ? lines[i + 1].t : Math.min(x.t + 12, long || x.t + 12);
      x.gap = Math.max(.3, next - x.t); x.syl = x.parts.reduce((n, p) => n + p.syl, 0) || 1;
      x.from = x.t; x.end = x.t + x.gap;
    });
    const sung = lines.filter(x => x.text), paces = sung.filter(x => x.syl > 2 && x.gap < 12).map(x => x.gap / x.syl).sort((a, b) => a - b);
    const pace = clamp((paces.length ? paces[paces.length >> 2] : .3) * .85, .11, .5);          // seconds to a syllable: lines sung right through say it best
    sung.forEach(x => {
      const parts = x.parts;
      if (x.marks) {
        x.from = x.marks[0];
        x.end = Math.max(x.marks[parts.length - 1] + .15, x.till || Math.min(x.t + x.gap, x.marks[parts.length - 1] + Math.max(.35, parts[parts.length - 1].syl * pace * 1.6)));
        parts.forEach((p, i) => { p.t = x.marks[i]; p.end = i + 1 < parts.length ? Math.max(p.t + .05, x.marks[i + 1]) : x.end; });
        return;
      }
      // As long as so many syllables take in this song, drawn towards the time there is. How much: measured on real songs,
      // next to when each word was really sung. Half the words come within .2 s that way, and three in four within .4 s
      const want = x.syl * pace, sings = Math.min(x.gap * .97, Math.max(.4, Math.sqrt(want * Math.min(x.gap * .92, want * 1.5)))), all = parts.reduce((n, p) => n + p.syl + .3, 0);
      let before = 0;
      x.from = x.t - .05; x.end = x.from + sings;
      parts.forEach(p => { p.t = x.from + sings * before / all; before += p.syl + .3; p.end = x.from + sings * before / all; });
    });
  }

  // ==== For the rest of the app =====================================================================================
  const told = () => document.dispatchEvent(new Event("md-sync"));                // something about the timing has changed: draw it again
  let late = Math.max(0, Math.min(1, +kept("sync-late", "0") || 0));               // kept for each device: it's about what you listen with
  MD.insync = { PRESETS, told, preset: () => now, set(id) { now = PRESETS.find(p => p.id === id) || PRESETS[0]; keep("sync-preset", now.id); told(); },
    late: () => late, setLate(s) { late = clamp(Math.round(s * 100) / 100, 0, 1); keep("sync-late", late); told(); },
    syllables, split, read, level, time };
})();
