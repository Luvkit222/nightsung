// Covers with depth: the cover on the big player moves a little, as if what's in front of it stood closer to you. It follows the
// mouse, and drifts by itself. How far away each spot is, is a guess from the picture alone: what differs from the edges and sits
// near the middle is taken for the front. Made here on this PC; the picture itself isn't changed.
(function () {
  "use strict";
  const MD = window.MD, lib = MD && MD.lib;
  if (!lib || window.ON_PHONE || !MD.np) return;
  const { el, keep, kept } = MD, media = lib.media, spot = lib.parts.bigArt, calm = matchMedia("(prefers-reduced-motion: reduce)");
  let on = kept("deep", "1") === "1", gl = null, canvas = null, at = null, tex = [], frame = 0, now = "", x = 0, y = 0, mx = 0, my = 0, size = 0, came = 0;
  const VS = "attribute vec2 a; varying vec2 v; void main() { v = a * .5 + .5; gl_Position = vec4(a, 0., 1.); }";
  const FS = `precision highp float; varying vec2 v; uniform sampler2D pic, far; uniform vec2 go; uniform float zoom, shine;
    void main() {
      vec2 uv = (vec2(v.x, 1. - v.y) - .5) / zoom + .5, step_ = go / 14., p = uv + go * .5; float deep = 1.;
      float over = 1. - texture2D(far, p).r;
      for (int i = 0; i < 14; i++) {                       // from the front to the back, until something is in the way
        vec2 q = p - step_; float d = deep - 1. / 14., less = d - texture2D(far, q).r;
        if (less <= 0.) { float k = over / max(.0001, over - less); p = mix(p, q, k); break; }          // and then the exact spot between the last two
        p = q; deep = d; over = less;
      }
      vec3 c = texture2D(pic, clamp(p, .002, .998)).rgb; float front = texture2D(far, p).r;
      c *= 1. + (front - .5) * .10 * shine; c += vec3(.09) * shine * smoothstep(.34, 0., abs(dot(v - .5 + go * 9., normalize(vec2(1., .6)))));
      gl_FragColor = vec4(c, 1.);
    }`;
  function make() {
    canvas = el("canvas", "deep"); canvas.setAttribute("aria-hidden", "true");
    gl = canvas.getContext("webgl", { alpha: false, antialias: false }); if (!gl) return false;
    const p = gl.createProgram(); [[gl.VERTEX_SHADER, VS], [gl.FRAGMENT_SHADER, FS]].forEach(([k, src]) => { const s = gl.createShader(k); gl.shaderSource(s, src); gl.compileShader(s); gl.attachShader(p, s); });
    gl.linkProgram(p); if (!gl.getProgramParameter(p, gl.LINK_STATUS)) { gl = null; return false; }
    gl.useProgram(p); gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0); gl.bindAttribLocation(p, 0, "a"); const a = gl.getAttribLocation(p, "a"); gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, 2, gl.FLOAT, false, 0, 0);
    at = {}; ["pic", "far", "go", "zoom", "shine"].forEach(n => { at[n] = gl.getUniformLocation(p, n); });
    tex = [0, 1].map(i => { const t = gl.createTexture(); gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, t); [[gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE], [gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR]].forEach(([k, v]) => gl.texParameteri(gl.TEXTURE_2D, k, v)); return t; });
    gl.uniform1i(at.pic, 0); gl.uniform1i(at.far, 1);
    canvas.addEventListener("webglcontextlost", () => { gl = null; canvas.remove(); });
    return true;
  }
  /** 0 is far, 1 is close: how much a spot differs from the colours along the edge, and how near it is to the middle. Then blurred. */
  function depths(img) {
    const n = 64, c = el("canvas"); c.width = c.height = n; const g = c.getContext("2d", { willReadFrequently: true }); g.drawImage(img, 0, 0, n, n);
    const d = g.getImageData(0, 0, n, n).data, edge = [0, 0, 0]; let count = 0;
    for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) if (i < 5 || j < 5 || i >= n - 5) { const k = (j * n + i) * 4; for (let q = 0; q < 3; q++) edge[q] += d[k + q]; count++; }
    for (let q = 0; q < 3; q++) edge[q] /= count;
    let m = new Float32Array(n * n), most = 1;
    for (let k = 0; k < n * n; k++) { const v = Math.hypot(d[k * 4] - edge[0], d[k * 4 + 1] - edge[1], d[k * 4 + 2] - edge[2]); m[k] = v; most = Math.max(most, v); }
    for (let k = 0; k < n * n; k++) { const i = (k % n) / n - .5, j = Math.floor(k / n) / n - .54; m[k] = Math.pow(m[k] / most, .7) * .62 + Math.exp(-(i * i + j * j) * 7) * .38; }
    for (let r = 0; r < 5; r++) { const o = new Float32Array(n * n); for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) { let s = 0, c_ = 0; for (let b = -2; b <= 2; b++) { const q = r % 2 ? Math.min(n - 1, Math.max(0, i + b)) + j * n : i + Math.min(n - 1, Math.max(0, j + b)) * n; s += m[q]; c_++; } o[i + j * n] = s / c_; } m = o; }
    let lo = 1, hi = 0; m.forEach(v => { lo = Math.min(lo, v); hi = Math.max(hi, v); });
    const out = g.createImageData(n, n); m.forEach((v, k) => { const b = Math.round((v - lo) / (hi - lo || 1) * 255); out.data[k * 4] = out.data[k * 4 + 1] = out.data[k * 4 + 2] = b; out.data[k * 4 + 3] = 255; });
    g.putImageData(out, 0, 0); return c;
  }
  const wanted = () => on && !calm.matches && MD.np.open() && MD.np.mode() !== "visual" && !["record", "cd"].includes(document.body.dataset.coverBig) && !document.hidden;
  function look() {
    const img = spot.querySelector("img"); if (!wanted() || !img) { if (canvas && canvas.isConnected) canvas.remove(); now = ""; return; }
    if (!img.complete || !img.naturalWidth) { img.addEventListener("load", look, { once: true }); return; }
    if (canvas && canvas.parentNode === spot && now === img.src) { if (!frame) frame = requestAnimationFrame(draw); return; }
    if (!gl && !make()) { on = false; return; }
    try {
      gl.activeTexture(gl.TEXTURE1); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, depths(img));
      gl.activeTexture(gl.TEXTURE0); const n = Math.min(img.naturalWidth, img.naturalHeight), c = el("canvas"); c.width = c.height = Math.min(1400, n); c.getContext("2d").drawImage(img, (img.naturalWidth - n) / 2, (img.naturalHeight - n) / 2, n, n, 0, 0, c.width, c.width);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, c);
    } catch (e) { return; }
    now = img.src; came = performance.now(); paint(came); spot.append(canvas);
    if (!frame) frame = requestAnimationFrame(draw);
  }
  function paint(t) {
    const w = Math.round(Math.min(1400, (spot.clientWidth || 300) * 1.25 * Math.min(2, devicePixelRatio || 1))); if (w !== size || canvas.width !== w) { size = w; canvas.width = canvas.height = w; gl.viewport(0, 0, w, w); }
    const s = (t - came) / 1000, in_ = Math.min(1, s / 1.4), soft = in_ * in_ * (3 - 2 * in_);                     // it starts from the flat picture
    x += ((mx * .7 + Math.sin(s * .52) * .75) - x) * .045; y += ((my * .7 + Math.sin(s * .37 + 1) * .6) - y) * .045;
    gl.uniform2f(at.go, x * .042 * soft, y * .042 * soft); gl.uniform1f(at.zoom, 1 + .055 * soft); gl.uniform1f(at.shine, soft);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
  function draw(t) { frame = 0; if (!wanted() || !gl || !canvas.isConnected) { look(); return; } paint(t); frame = requestAnimationFrame(draw); }
  addEventListener("pointermove", ev => { mx = ev.clientX / innerWidth * 2 - 1; my = ev.clientY / innerHeight * 2 - 1; }, { passive: true });
  new MutationObserver(m => { if (m.some(r => [...r.addedNodes].some(n => n !== canvas))) look(); }).observe(spot, { childList: true });
  new MutationObserver(look).observe(document.body, { attributes: true, attributeFilter: ["class", "data-np", "data-cover-big"] });
  document.addEventListener("visibilitychange", look); calm.addEventListener("change", look);
  MD.deep = { on: () => on, set: yes => { on = yes; keep("deep", yes ? "1" : ""); look(); } };
  look();
})();
