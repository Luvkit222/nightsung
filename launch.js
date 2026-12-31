// The launch animations: what you see while the app starts. All in 3D, drawn by the graphics card, with no other files.
// Two places play them. The window program (desktop/src/main.rs) puts this script into its starting screen, where the first
// part plays while the app is still getting ready. It ends in black, and the app's own page opens out of that black. In a normal
// browser, and for the previews in Settings, the page plays all of it. So nothing in here needs the rest of the app.
(function () {
  "use strict";
  if (window.Launch) return;

  const STYLES = [
    { id: "hole", name: "Event Horizon", about: "You circle a black hole, and fall in" },
    { id: "record", name: "Turntable", about: "A record drops, spins and catches the light" },
    { id: "covers", name: "Your covers", about: "A flight through a tunnel of your own albums" },
    { id: "city", name: "Sound city", about: "Towers that move like music, at night" },
    { id: "stars", name: "Stardust", about: "Thousands of sparks find each other" },
    { id: "rings", name: "Rings of light", about: "Rings of glowing metal turn until they line up" },
    { id: "surprise", name: "Surprise me", about: "Another one each time" },
    { id: "simple", name: "Simple", about: "The logo fades in and out" },
    { id: "off", name: "Off", about: "Straight to the app" }];
  const DEEP = ["hole", "record", "covers", "city", "stars", "rings"];
  const INTRO = 2.3, DIVE = .7, OPEN = 1.05;                         // seconds
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v)), mix = (a, b, k) => a + (b - a) * k;
  const out = k => 1 - Math.pow(1 - clamp(k, 0, 1), 4), both = k => { k = clamp(k, 0, 1); return k * k * k * (k * (k * 6 - 15) + 10); };

  // ==== The drawings ===========================================================================================
  const QUAD = "attribute vec2 a; varying vec2 v; void main() { v = a; gl_Position = vec4(a, 0., 1.); }";
  const HEAD = `precision highp float; uniform vec2 res; uniform float t, k, d; uniform vec3 eye; uniform mat3 cam;
    float hash(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
    uniform float bass, middle, high, live;
    float stars(vec3 q) { vec3 n = abs(q); vec2 s = n.x > n.y && n.x > n.z ? q.yz / n.x : n.y > n.z ? q.xz / n.y : q.xy / n.z;
      s *= 34.; vec2 c = floor(s); float h = hash(c + floor(q.xy * 1.01)); return smoothstep(.965, 1., h) * exp(-dot(fract(s) - .5, fract(s) - .5) * 34.); }`;
  // The mesh drawings share this: from a place in the world to a place on the screen.
  const SEE = `uniform vec3 eye; uniform mat3 cam; uniform vec2 res; uniform float t, k, d, bass, middle, high, live;
    vec4 see(vec3 p) { vec3 q = (p - eye) * cam; return vec4(q.x * 1.6 * min(1., res.y / res.x) * max(1., res.x / res.y * .0 + 1.), q.y * 1.6 * min(1., res.y / res.x) * res.x / res.y, q.z * 1.004 - .1, q.z); }`;

  // Light bends around the hole: each ray is followed step by step, and the glowing disk is seen from above, below and behind.
  const HOLE = HEAD + `varying vec2 v;
    void main() {
      vec2 uv = v * res / max(res.x, res.y);
      vec3 dir = normalize(cam * vec3(uv, 1.6)), p = eye, sky = dir, col = vec3(0.);
      vec3 turn = cross(p, dir); float spin = dot(turn, turn), left = 1.; bool gone = false;
      for (int i = 0; i < 96; i++) {
        float r2 = dot(p, p), r = sqrt(r2);
        if (r2 < 1.) { gone = true; break; }
        if (r > 34. && dot(p, sky) > 0.) break;
        float s = clamp(r * .11, .05, 2.2);
        sky -= 1.5 * spin * p / (r2 * r2 * r) * s;
        vec3 q = p + sky * s;
        if (p.y * q.y < 0.) {
          vec3 c = mix(p, q, p.y / (p.y - q.y)); float R = length(c.xz);
          if (R > 2.1 && R < 8.6) {
            float a = atan(c.z, c.x), w = t * 5. / pow(R, 1.5);
            float bands = .55 + .25 * sin(R * 9. + sin(a * 2. - w * 2.) * 1.2) + .2 * sin(R * 23. + a * 3. - w * 3.) + (.16 + high * .5) * sin(R * 51. - a * 2. + w * 2.);
            float lit = bands * smoothstep(2.1, 2.7, R) * pow(1. - smoothstep(2.6, 8.6, R), 1.35) * smoothstep(8.8, 8., R + (1. - k) * 7.5);
            vec3 way = normalize(vec3(-c.z, 0., c.x));
            lit *= 1. + bass * 1.3 * smoothstep(5.4, 2.4, R) + middle * .8 * smoothstep(2.6, 6., R); float near = 1. + .62 * dot(way, -normalize(sky)); lit *= near * near * near;                  // the side that comes towards you is brighter
            col += left * lit * 1.9 * mix(vec3(1., .34, .07), vec3(1., .86, .64), clamp(lit * .9 + (3.4 - R) * .32, 0., 1.));
            left *= 1. - clamp(lit * .85, 0., .8);
          }
        }
        p = q;
      }
      if (!gone) col += left * stars(normalize(sky)) * vec3(.85, .9, 1.) * .9;
      col *= k * (1. - smoothstep(.72, 1., d));
      gl_FragColor = vec4(1. - exp(-col * 1.25), 1.);
    }`;

  // A record: a flat disk that tumbles in. The grooves catch the light in two long wedges, like the real thing.
  const RECORD = HEAD + `varying vec2 v; uniform mat3 lie;
    void main() {
      vec2 uv = v * res / max(res.x, res.y);
      vec3 dir = normalize(cam * vec3(uv, 1.6)), n = lie[1], col = mix(vec3(.030, .022, .030), vec3(.10, .045, .02), exp(-dot(uv, uv) * 5.)) * k;
      float up = dot(n, dir), far = -dot(eye, n) / up;
      if (far > 0.) {
        vec3 p = eye + dir * far; vec2 q = vec2(dot(p, lie[0]), dot(p, lie[2])); float R = length(q), a = atan(q.y, q.x) + t * 3.4, soft = far * 1.6 / res.x;
        vec3 side = up > 0. ? -n : n, away = R > 0. ? (lie[0] * q.x + lie[2] * q.y) / R : lie[0], along = cross(side, away);
        float in_ = 1. - smoothstep(1. - soft, 1. + soft, R);
        vec3 disk = vec3(.012, .011, .013);
        float groove = .5 + .5 * sin(R * 420.), gap = smoothstep(.006, .0, abs(R - .55)) + smoothstep(.006, .0, abs(R - .74)) + smoothstep(.006, .0, abs(R - .88));
        for (int i = 0; i < 3; i++) {
          float f = float(i); vec3 lamp = normalize(vec3(sin(f * 2.1 + t * .5) * 1.6, 1.5 + f * .2, cos(f * 2.1 + t * .5) * 1.6 - .4)), h = normalize(lamp - dir);
          float x = dot(h, along), shine = exp(-x * x * 90.) * (.55 + .45 * groove) * (1. + middle * 1.4 * step(.5, fract(R * 9. - t * .6))) + exp(-x * x * 900.) * .7;
          disk += shine * (i == 0 ? vec3(1., .62, .30) : i == 1 ? vec3(.80, .74, 1.) * .5 : vec3(1., .40, .20) * .55) * smoothstep(.36, .42, R) * (1. - gap * .7);
          disk += pow(max(0., dot(h, side)), 160.) * .35;
        }
        disk += vec3(1., .75, .5) * smoothstep(soft * 3. + .008, 0., abs(R - .992)) * .28;
        float label = 1. - smoothstep(.36 - soft, .36 + soft, R);
        vec3 tag = vec3(.05, .024, .016) + vec3(1., .42, .10) * exp(-abs(R - .205) * 26.) * .8 + vec3(1., .86, .62) * smoothstep(.016 + soft, .0, abs(R - .2)) * (1.3 + bass * 1.5);
        tag += vec3(1., .6, .25) * smoothstep(.02, .0, abs(length(q * vec2(1., 3.6) * mat2(cos(a), -sin(a), sin(a), cos(a))) - .33)) * .8 * step(.19, R);
        tag *= smoothstep(.185 - soft, .195 + soft, R);
        disk = mix(disk, tag, label);
        col = mix(col, disk, in_);
        float beat = max(0., t - 1.55), wave = 0.;                                      // it lands: rings of sound run out from under it
        for (int i = 0; i < 4; i++) { float w = beat * 1.5 - float(i) * .55; wave += smoothstep(.06, .0, abs(R - 1. - w)) * exp(-w * 1.3) * step(0., w); }
        col += (1. - in_) * vec3(1., .5, .2) * (wave * .5 + exp(-(R - 1.) * 5.) * (.16 + bass * .9) * k + live * high * .5 * smoothstep(.04, .0, abs(fract((R - 1.) * 2.4 - t * .8) - .5)) * exp(-(R - 1.) * 3.));
      }
      col *= 1. - smoothstep(.7, 1., d);
      gl_FragColor = vec4(1. - exp(-col * 1.5), 1.);
    }`;

  // What's behind the towers, the covers and the rings: stars, and a black sun with a ring of fire.
  const SKY = HEAD + `varying vec2 v; uniform vec3 sun; uniform float big; uniform vec3 low;
    void main() {
      vec2 uv = v * res / max(res.x, res.y); vec3 dir = normalize(cam * vec3(uv, 1.6)), to = normalize(sun - eye);
      vec3 col = stars(dir) * vec3(.8, .86, 1.) * .8 * (dot(low, low) > .001 ? smoothstep(.02, .12, dir.y) : 1.) + low * exp(-max(0., dir.y) * 6.) * step(.001, dot(low, low));
      float away = acos(clamp(dot(dir, to), -1., 1.)) / big;
      col += vec3(1., .36, .08) * exp(-max(0., away - 1.) * (2.1 - bass * .9)) * (.55 + bass * .6) + vec3(1., .80, .52) * exp(-abs(away - 1.06) * 17.) * (1.7 + bass * 1.2);
      col *= smoothstep(.96, 1.02, away) * k * (1. - smoothstep(.72, 1., d));
      gl_FragColor = vec4(1. - exp(-col * 1.3), 1.);
    }`;

  const TOWER_V = SEE + `uniform float spec[24]; attribute vec3 a; attribute vec4 b; varying vec3 face; varying vec3 where_; varying float tall;
    float sway(vec2 c, float s) { return .5 + .5 * sin(c.x * 1.7 + s * 2.3 + sin(c.y * .9 + s * 1.3) * 1.8); }
    void main() {
      float row = b.y + floor(eye.z / 1.5), side = abs(b.x);
      float s = t * 1.7, h = .35 + (.6 + min(4.6, side * .62)) * pow(sway(vec2(b.x, row), s), 2.) * (.55 + .45 * abs(sin(t * 3.1 + b.z * .4)));
      if (live > .5) { float own = fract(sin(dot(vec2(abs(b.x), row), vec2(3.7, 17.3))) * 917.3); h = .3 + spec[int(mod(floor(side * 1.6 + own * 5.), 24.))] * (1.6 + min(4.8, side * .7)) * (.6 + own * .6); }
      h *= smoothstep(0., .55, k * 1.75 - b.y * .022);
      vec3 p = vec3(b.x * 1.5 + a.x * .52, a.y * h, row * 1.5 + a.z * .52);
      tall = h; where_ = vec3(a.x, a.y * h, a.z); face = vec3(b.w, p.z - eye.z, fract(sin(dot(vec2(b.x, row), vec2(12.9, 78.2))) * 43758.5)); gl_Position = see(p);
    }`;
  const TOWER_F = `precision highp float; varying vec3 face; varying vec3 where_; varying float tall; uniform float k, d, t;
    void main() {
      float top = step(1.5, face.x), side = face.x < .5 ? where_.z : where_.x;
      vec3 warm = mix(vec3(1., .42, .12), vec3(.62, .36, 1.), step(.72, face.z));
      vec3 col = vec3(.020, .014, .030) + warm * exp((where_.y - tall) * 2.4) * .55;
      vec2 w = vec2(side * 3.4, where_.y * 4.2); vec2 c = floor(w), f = fract(w);
      float on = step(.62, fract(sin(dot(c + face.z * 9., vec2(41.3, 17.7))) * 9631.7)) * step(.2, f.x) * step(f.x, .8) * step(.3, f.y) * step(f.y, .72);
      col += (1. - top) * on * vec3(1., .74, .42) * .55;
      col = mix(col, warm * 1.5 + .25, top);
      col += warm * smoothstep(.07, .0, tall - where_.y) * (1. - top) * 1.4;
      float fog = 1. - exp(-pow(max(0., face.y) * .034, 2.));
      col = mix(col, vec3(.20, .070, .055) * k, fog * .93);
      gl_FragColor = vec4((1. - exp(-col * 1.35)) * (1. - smoothstep(.72, 1., d)), 1.);
    }`;

  const RING_V = SEE + `attribute vec3 a; attribute vec3 b; uniform mat3 pose; uniform float wide, fat; varying vec3 n, to;
    void main() { vec3 mid = vec3(a.x, 0., a.y) * wide, p = pose * (mid + b * vec3(1., 2.6, 1.) * fat); n = pose * normalize(b * vec3(1., .4, 1.)); to = p - eye; gl_Position = see(p); }`;
  const RING_F = `precision highp float; varying vec3 n, to; uniform float k, d, hot, t;
    void main() {
      vec3 m = normalize(n), e = normalize(to), r = reflect(e, m); float edge = pow(1. - abs(dot(m, e)), 2.5);
      float sweep = pow(max(0., sin(r.x * 3. + r.y * 5. + t * 1.4) * .5 + .5), 7.);
      vec3 col = mix(vec3(.10, .035, .012), vec3(1., .47, .13), .25 + .5 * max(0., r.y)) * .8 + vec3(1., .85, .62) * sweep * 1.3 + vec3(1., .5, .16) * edge * 1.2;
      col = mix(col, vec3(1., .82, .55) * 1.8, hot);
      gl_FragColor = vec4((1. - exp(-col * k * 1.3)) * (1. - smoothstep(.72, 1., d)), 1.);
    }`;

  const DUST_V = SEE + `attribute vec4 a; attribute vec4 b; uniform float dots; varying vec3 tint; varying float lit;
    void main() {
      float own = clamp((k * 1.55 - b.x * .55), 0., 1.), go = own * own * (3. - 2. * own), spin = t * .55 + (1. - go) * (3. + b.y * 5.);
      float s = sin(spin), c = cos(spin), away = 5. + b.z * 16.;
      vec3 home = a.xyz; float w = a.w > .5 ? t * (1.1 + b.y * .5) : 0.; home.xz = mat2(cos(w), sin(w), -sin(w), cos(w)) * home.xz; home *= a.w > .5 ? 1. + middle * .5 * b.y * b.y : 1. + bass * (.10 + b.y * b.y * b.y * .55); if (a.w > .5) home.y += high * .55 * (b.w - .5) * b.y;
      float tip = -.30, tl = .34; if (a.w > .5) { home.yz = mat2(cos(tl), sin(tl), -sin(tl), cos(tl)) * home.yz; home.xy = mat2(cos(tip), sin(tip), -sin(tip), cos(tip)) * home.xy; }
      vec3 far = vec3(c * away, (b.w - .5) * 7. * (1. - b.z * .4), s * away);
      vec3 p = mix(far, home, go); p.xz = mat2(cos((1. - go) * 1.6), sin((1. - go) * 1.6), -sin((1. - go) * 1.6), cos((1. - go) * 1.6)) * p.xz;
      p += normalize(home + (b.xyz - .5)) * d * d * (3. + b.y * 9.);
      p += (b.wzx - .5) * .05 * sin(t * 2. + b.y * 40.);
      gl_Position = see(p); gl_PointSize = dots * (1. + bass * .35) * (.6 + b.y * b.y * 2.2) / max(.4, gl_Position.w);
      lit = (.35 + .65 * go) * smoothstep(0., .12, k) * (.75 + .25 * sin(t * 5. + b.x * 60.)) * (1. + (a.w > .5 ? middle : bass) * .9) * (1. - smoothstep(.75, 1., d));
      tint = a.w > .5 ? mix(vec3(1., .42, .12), vec3(1., .80, .52), b.z) : mix(vec3(1., .74, .44), vec3(1., .97, .92), b.y);
      tint = mix(mix(vec3(.55, .62, 1.), vec3(.86, .52, 1.), b.x), tint, go);
    }`;
  const DUST_F = `precision mediump float; varying vec3 tint; varying float lit; void main() { vec2 q = gl_PointCoord - .5; float r = dot(q, q); if (r > .25) discard; gl_FragColor = vec4(tint * lit * (exp(-r * 16.) - .018), 1.); }`;

  const COVER_V = SEE + `attribute vec2 a; attribute vec4 b; uniform float run; varying vec2 spot, tile; varying float far;
    void main() {
      float z = mod(b.y - run, 44.) - 2., hit = bass * (.5 + .5 * sin(b.y * .8 + b.x * 2.)) + high * step(.7, fract(b.z * .37)) * .7, turn = b.x + z * .035 + t * .10 + (1. - k) * 1.6, r = 2.75 + b.w * .7 - hit * .45;
      vec3 out_ = vec3(cos(turn), sin(turn), 0.), side = vec3(-out_.y, out_.x, 0.);
      vec3 p = vec3(0., 0., eye.z + z) + out_ * r + side * a.x * (.82 + hit * .22) + vec3(0., 0., 1.) * a.y * (.82 + hit * .22) - out_ * abs(a.y) * .10;
      spot = a; tile = vec2(mod(b.z, 4.), floor(b.z / 4.)); far = z; gl_Position = see(p);
    }`;
  const COVER_F = `precision highp float; varying vec2 spot, tile; varying float far; uniform sampler2D art; uniform float k, d;
    void main() {
      vec2 q = abs(spot) - .88; float edge = length(max(q, 0.)) - .10; if (edge > .02) discard;
      vec3 col = texture2D(art, (tile + (vec2(spot.y, spot.x) * .49 + .5)) / 4.).rgb;
      col *= mix(1.12, .0, smoothstep(5., 38., far)) * smoothstep(-1., 1.5, far + 1.); col += vec3(1., .45, .15) * smoothstep(8., 34., far) * .22 * (1. - smoothstep(34., 42., far));
      gl_FragColor = vec4(col * smoothstep(0., .5, k) * (1. - smoothstep(.72, 1., d)), 1.);
    }`;

  // The way into the app: the black goes, each time in the manner of what came before it. What's see-through shows the app.
  const DOOR = `precision highp float; varying vec2 v; uniform vec2 res; uniform float o, t; uniform int kind;
    float hash(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
    float soft(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); return mix(mix(hash(i), hash(i + vec2(1., 0.)), f.x), mix(hash(i + vec2(0., 1.)), hash(i + 1.), f.x), f.y); }
    void main() {
      vec2 uv = v * res / max(res.x, res.y); float R = length(uv), a = atan(uv.y, uv.x), full = length(res) / max(res.x, res.y), at = o * o * (full + .35), gap, rim = 0.; vec3 hot = vec3(1., .55, .2);
      if (kind == 0) { gap = at - R * (1. + .05 * sin(a * 3. + t * 4.) + .03 * sin(a * 7. - t * 6.)); rim = exp(-abs(gap) * 26.) + exp(-abs(gap) * 5.) * .4; }
      else if (kind == 1) { gap = at - R; rim = exp(-abs(gap) * 40.) + step(gap, 0.) * exp(gap * 5.) * (.25 + .25 * sin(R * 190.)); }
      else if (kind == 2) { vec2 c = floor((uv + 2.) * 6.), f = fract((uv + 2.) * 6.) - .5; float own = clamp(o * 2.6 - length((c + .5) / 6. - 2.) * 1.25 - hash(c) * .35, 0., 1.); own = own * own * (3. - 2. * own); vec2 q = abs(f) - .5 * (1. - own); gap = max(q.x, q.y); rim = exp(-abs(gap) * 18.) * step(.01, own) * step(own, .995) * .8; hot = vec3(1., .62, .34); }
      else if (kind == 3) { float c = floor((uv.x + 2.) * 19.), h = o * o * 3.1 - .42 * hash(vec2(c, 3.)) - .30 * abs(uv.x) - .1; gap = h - (uv.y + .5 * res.y / max(res.x, res.y) * 2.) ; rim = exp(-abs(gap) * 22.) * step(.0, h); hot = mix(vec3(1., .45, .14), vec3(.66, .4, 1.), step(.72, hash(vec2(c, 9.)))); }
      else if (kind == 4) { float n = soft(uv * 9. + 4.) * .6 + soft(uv * 27.) * .4; gap = o * 1.9 - n - R * .45 - .15; rim = exp(-abs(gap) * 30.) * 1.1 * step(.02, o); hot = mix(vec3(1., .7, .4), vec3(.72, .66, 1.), n); }
      else { gap = at - R; rim = exp(-abs(gap) * 46.) + exp(-abs(gap + .12) * 60.) * .7 + exp(-abs(gap + .26) * 70.) * .45; }
      float dark = 1. - smoothstep(-.004, .012, gap); rim *= smoothstep(0., .1, o) * (1. - smoothstep(.72, 1., o)); dark *= 1. - smoothstep(.9, 1., o);
      vec3 col = hot * rim * 1.2 + vec3(1.) * rim * rim * .35; float cover = clamp(dark + max(col.r, max(col.g, col.b)), 0., 1.);
      gl_FragColor = vec4(vec3(.02, .02, .023) * dark + col, cover);
    }`;

  // ==== Shapes ================================================================================================
  const towers = () => {
    const A = [], B = [], F = [[0, [[-1, 0, -1], [-1, 0, 1], [-1, 1, 1], [-1, 1, -1]]], [0, [[1, 0, 1], [1, 0, -1], [1, 1, -1], [1, 1, 1]]], [1, [[1, 0, -1], [-1, 0, -1], [-1, 1, -1], [1, 1, -1]]], [2, [[-1, 1, -1], [-1, 1, 1], [1, 1, 1], [1, 1, -1]]]];
    for (let z = -1; z < 44; z++) for (let x = -11; x <= 11; x++) if (Math.abs(x) > 1) for (const [f, c] of F) for (const i of [0, 1, 2, 0, 2, 3]) { A.push(...c[i]); B.push(x, z, Math.abs(x), f); }
    return { a: [3, A], b: [4, B] };
  };
  const torus = () => {
    const A = [], B = [], N = 144, M = 14, put = (i, j) => { const u = i / N * Math.PI * 2, w = j / M * Math.PI * 2, c = Math.cos(u), s = Math.sin(u); A.push(c, s, 0); B.push(c * Math.cos(w), Math.sin(w), s * Math.cos(w)); };
    for (let i = 0; i < N; i++) for (let j = 0; j < M; j++) { put(i, j); put(i + 1, j); put(i + 1, j + 1); put(i, j); put(i + 1, j + 1); put(i, j + 1); }
    return { a: [3, A], b: [3, B] };
  };
  const dust = () => {
    const A = [], B = [], R = Math.random;
    for (let i = 0; i < 15000; i++) {
      const u = R() * Math.PI * 2;
      if (i % 5 < 2) { const r = 1 + (R() + R() - 1) * .055; A.push(Math.cos(u) * r, Math.sin(u) * r, (R() - .5) * .1, 0); }
      else { const r = 1.32 + Math.pow(R(), 1.4) * 1.05; A.push(Math.cos(u) * r, (R() - .5) * .05, Math.sin(u) * r, 1); }
      B.push(R(), R(), R(), R());
    }
    return { a: [4, A], b: [4, B] };
  };
  const covers = () => {
    const A = [], B = [];
    for (let i = 0; i < 176; i++) { const ring = Math.floor(i / 8); for (const [x, y] of [[-1, -1], [1, -1], [1, 1], [-1, -1], [1, 1], [-1, 1]]) { A.push(x, y); B.push((i % 8) / 8 * Math.PI * 2 + (ring % 2) * .39, ring * 2, (i * 7 + ring * 3) % 16, ((i * 37) % 11) / 11); } }
    return { a: [2, A], b: [4, B] };
  };
  /** Sixteen made-up covers, for when there are none of your own yet. */
  function madeUp() {
    const c = document.createElement("canvas"), g = c.getContext("2d"), S = 256; c.width = c.height = S * 4;
    const SETS = [["#2b1d5e", "#f3e3b8"], ["#e8703a", "#1c2455"], ["#0f6f73", "#f6c65b"], ["#7a1f3d", "#f0b35a"], ["#1f63c4", "#e9f3ff"], ["#ece8df", "#d9472f"], ["#14161c", "#ff8a2b"], ["#c9d8c3", "#2f5d43"]];
    for (let i = 0; i < 16; i++) {
      const x = i % 4 * S, y = (i >> 2) * S, [back, ink] = SETS[i % 8]; g.save(); g.beginPath(); g.rect(x, y, S, S); g.clip(); g.fillStyle = back; g.fillRect(x, y, S, S); g.fillStyle = g.strokeStyle = ink; g.translate(x + S / 2, y + S / 2); g.lineWidth = 7;
      if (i % 4 === 0) { g.beginPath(); g.arc(0, 0, 66, 0, 7); g.fill(); g.fillStyle = back; g.beginPath(); g.arc(28 - i * 3, -16, 58, 0, 7); g.fill(); }
      else if (i % 4 === 1) for (let r = 18; r < 170; r += 19) { g.beginPath(); g.arc(0, 60, r, Math.PI, 0); g.stroke(); }
      else if (i % 4 === 2) for (let b = -5; b < 6; b++) { const h = 24 + Math.abs(Math.sin(b * 2.1 + i)) * 110; g.fillRect(b * 20 - 6, -h / 2, 12, h); }
      else { g.rotate(i); g.fillRect(-90, -90, 90, 90); g.globalAlpha = .55; g.fillRect(0, 0, 90, 90); g.beginPath(); g.arc(45, -45, 45, 0, 7); g.fill(); }
      g.restore();
    }
    return c;
  }

  // ==== Turning and looking ========================================================================================
  const norm = a => { const l = Math.hypot(...a) || 1; return a.map(x => x / l); }, cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  /** The three directions of a camera at `eye` that looks at `at`: right, up, ahead. */
  const look = (eye, at, roll) => {
    const f = norm(at.map((x, i) => x - eye[i])), r0 = norm(cross([0, 1, 0], f)), u0 = cross(f, r0), c = Math.cos(roll || 0), s = Math.sin(roll || 0);
    return [...r0.map((x, i) => x * c + u0[i] * s), ...u0.map((x, i) => x * c - r0[i] * s), ...f];
  };
  const times = (a, b) => { const m = []; for (let c = 0; c < 3; c++) for (let r = 0; r < 3; r++) m.push(a[r] * b[c * 3] + a[3 + r] * b[c * 3 + 1] + a[6 + r] * b[c * 3 + 2]); return m; };
  const rx = a => { const c = Math.cos(a), s = Math.sin(a); return [1, 0, 0, 0, c, s, 0, -s, c]; }, rz = a => { const c = Math.cos(a), s = Math.sin(a); return [c, s, 0, -s, c, 0, 0, 0, 1]; }, ry = a => { const c = Math.cos(a), s = Math.sin(a); return [c, 0, -s, 0, 1, 0, s, 0, c]; };

  /** Draws on one canvas. draw(style, seconds, intro 0-1, dive 0-1) or door(style, open 0-1, seconds). Null when this PC can't. */
  const STILL = new Float32Array(24);
  function painter(canvas, art) {
    const gl = canvas.getContext("webgl", { alpha: true, premultipliedAlpha: true, antialias: true, depth: true, powerPreference: "high-performance", preserveDrawingBuffer: false });
    if (!gl) return null;
    const programs = {}, shapes = {}, names = ["a", "b"];
    const SRC = { hole: [QUAD, HOLE], record: [QUAD, RECORD], sky: [QUAD, SKY], tower: [TOWER_V, TOWER_F], ring: [RING_V, RING_F], dust: [DUST_V, DUST_F], cover: [COVER_V, COVER_F], door: [QUAD, DOOR] };
    const MAKE = { quad: () => ({ a: [2, [-1, -1, 3, -1, -1, 3]] }), towers, torus, dust, covers };
    let picture = null;
    const program = name => {
      if (programs[name]) return programs[name];
      const p = gl.createProgram();
      SRC[name].forEach((src, i) => { const s = gl.createShader(i ? gl.FRAGMENT_SHADER : gl.VERTEX_SHADER); gl.shaderSource(s, src); gl.compileShader(s); gl.attachShader(p, s); });
      names.forEach((n, i) => gl.bindAttribLocation(p, i, n)); gl.linkProgram(p);
      if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(name + ": " + (gl.getProgramInfoLog(p) || "") + gl.getAttachedShaders(p).map(s => gl.getShaderInfoLog(s) || "").join(" "));
      const at = {}; for (let i = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS) - 1; i >= 0; i--) { const n = gl.getActiveUniform(p, i).name.replace("[0]", ""); at[n] = gl.getUniformLocation(p, n); }
      return programs[name] = { p, at };
    };
    const shape = name => {
      if (shapes[name]) return shapes[name];
      const parts = MAKE[name](), s = shapes[name] = { n: 0 };
      for (const k in parts) { const [size, list] = parts[k], buf = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, buf); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(list), gl.STATIC_DRAW); s[k] = { size, buf }; s.n = list.length / size; }
      return s;
    };
    const use = (name, what, values, mode) => {
      const { p, at } = program(name), s = shape(what); gl.useProgram(p);
      names.forEach((n, i) => { if (s[n]) { gl.enableVertexAttribArray(i); gl.bindBuffer(gl.ARRAY_BUFFER, s[n].buf); gl.vertexAttribPointer(i, s[n].size, gl.FLOAT, false, 0, 0); } else gl.disableVertexAttribArray(i); });
      for (const k in values) if (at[k]) { const v = values[k]; if (k === "kind" || k === "art") gl.uniform1i(at[k], v); else if (typeof v === "number") gl.uniform1f(at[k], v); else if (v.length === 24) gl.uniform1fv(at[k], v); else if (v.length === 9) gl.uniformMatrix3fv(at[k], false, v); else gl["uniform" + v.length + "fv"](at[k], v); }
      gl.drawArrays(mode === undefined ? gl.TRIANGLES : mode, 0, s.n);
    };
    const paper = () => {
      if (picture) return;
      picture = gl.createTexture(); const put = from => { gl.bindTexture(gl.TEXTURE_2D, picture); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, from); gl.generateMipmap(gl.TEXTURE_2D); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR); };
      put(madeUp());
      if (art) { const i = new Image(); i.onload = () => { const c = document.createElement("canvas"); c.width = c.height = 1024; c.getContext("2d").drawImage(i, 0, 0, 1024, 1024); if (!gl.isContextLost()) put(c); }; i.src = art; }
    };
    const start = () => { gl.viewport(0, 0, canvas.width, canvas.height); gl.disable(gl.BLEND); gl.disable(gl.DEPTH_TEST); gl.clearColor(.008, .008, .009, 1); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT); };
    const SCENES = {
      hole(b) {
        const e = out(b.k), up = mix(1.25, .20, e) + Math.sin(b.t * .4) * (.03 + b.live * .16), round = b.t * .22 - 1.2 * (1 - e), far = mix(mix(30, 13.5, e), 1.15, Math.pow(b.d, 1.6)) * (1 - b.bass * .07);
        const eye = [Math.cos(round) * Math.cos(up) * far, Math.sin(up) * far, Math.sin(round) * Math.cos(up) * far];
        use("hole", "quad", { ...b, k: both(b.k * 1.6), eye, cam: look(eye, [0, 0, 0], .28 * e) });
      },
      record(b) {
        const e = out(b.k * 1.18), lie = times(rz(-.22 * e + (1 - e) * 2.5), times(rx((1 - e) * 11), ry(0))), drop = (1 - e) * 2.4, near = Math.pow(b.d, 1.7);
        const eye = [mix(.0, 0, near), mix(1.75, .10, near) - drop, mix(-2.35, -.012, near) - (1 - e) * 1.2], n = lie.slice(3, 6);
        use("record", "quad", { ...b, k: both(b.k * 2), eye: near > 0 ? eye.map((x, i) => mix(x, n[i] * .06, near)) : eye, cam: look(eye, [0, mix(.0, -.2, near), 0], 0), lie });
      },
      covers(b) {
        paper(); gl.bindTexture(gl.TEXTURE_2D, picture);
        const run = b.t * 5.2 - 9 * Math.pow(1 - out(b.k), 2) + 30 * Math.pow(b.d, 2.4), eye = [Math.sin(b.t * .7) * .35 * (1 - b.d), Math.cos(b.t * .55) * .25 * (1 - b.d), 0], cam = look(eye, [0, 0, 14], Math.sin(b.t * .5) * .16 + (1 - out(b.k)) * .9);
        use("sky", "quad", { ...b, k: both(b.k * 1.5), eye, cam, sun: [0, 0, 44], big: (.115 + 1.5 * Math.pow(b.d, 3)) * (1 + b.bass * .5), low: [0, 0, 0] });
        gl.enable(gl.DEPTH_TEST); use("cover", "covers", { ...b, eye, cam, run, art: 0 });
      },
      city(b) {
        const e = out(b.k), z = b.t * 3.4 + 26 * Math.pow(b.d, 2.2), eye = [Math.sin(b.t * .45) * .7 * (1 - b.d), mix(mix(8.5, 2.5, e), 3.1, b.d), z], cam = look(eye, [0, mix(mix(1.5, 3.0, e), 5.4, b.d), z + 12], Math.sin(b.t * .45) * .06 + (1 - e) * .25);
        use("sky", "quad", { ...b, k: both(b.k * 1.5), eye, cam, sun: [0, eye[1] + 9.5, z + 60], big: (.125 + 1.7 * Math.pow(b.d, 3)) * (1 + b.bass * .13), low: [.34, .12, .09] });
        gl.enable(gl.DEPTH_TEST); use("tower", "towers", { ...b, eye, cam });
      },
      stars(b) {
        const a = b.t * .16 - .5 * (1 - out(b.k)), far = mix(8, 4.0, out(b.k)) - b.d * 1.2, eye = [Math.sin(a) * far * .35, .5 * (1 - b.d), -far], cam = look(eye, [0, 0, 0], 0);
        gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE); use("dust", "dust", { ...b, eye, cam, dots: Math.max(5, Math.min(canvas.width, canvas.height * 1.8) * .0145) }, gl.POINTS); gl.disable(gl.BLEND);
      },
      rings(b) {
        const e = out(b.k * 1.02), far = mix(mix(10, 4.7, e), .4, Math.pow(b.d, 1.6)), a = b.t * .12, eye = [Math.sin(a) * far * .3, far * .12, -far], cam = look(eye, [0, 0, 0], 0), quick = both(b.k * 1.4);
        use("sky", "quad", { ...b, k: quick, eye, cam, sun: [0, 0, 0], big: Math.asin(Math.min(1, .82 / Math.max(.83, Math.hypot(...eye)))), low: [0, 0, 0] });
        gl.enable(gl.DEPTH_TEST);
        for (let i = 0; i < 5; i++) {
          const go = (1 - e) * (5 + i * 2.1), band = b.live ? b.spec[2 + i * 4] : 0, sway = .20 * Math.sin(b.t * .8 + i * .9) + band * .5 * (i % 2 ? 1 : -1), pose = times(rz(-.30 + go * .8 + sway * .5), times(rx(.32 + go + sway), ry(b.t)));
          use("ring", "torus", { ...b, k: quick, eye, cam, pose, wide: 1.28 + i * .25 + band * .12, fat: .030 + (i % 2) * .016 + band * .02, hot: Math.max(i === 0 ? .75 : 0, band * 1.1 - .25) });
        }
      }
    };
    return {
      gl, canvas,
      /** `m`: the music, as { bass, middle, high, live: 1, spec: 24 numbers }, for visual.js. Without it nothing beats. */
      draw(style, t, k, d, m) { start(); (SCENES[style] || SCENES.hole)({ bass: 0, middle: 0, high: 0, live: 0, spec: STILL, ...m, t, k, d, res: [canvas.width, canvas.height] }); },
      art(from) { paper(); gl.bindTexture(gl.TEXTURE_2D, picture); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, from); gl.generateMipmap(gl.TEXTURE_2D); },
      door(style, o, t) { gl.viewport(0, 0, canvas.width, canvas.height); gl.disable(gl.BLEND); gl.disable(gl.DEPTH_TEST); use("door", "quad", { res: [canvas.width, canvas.height], o, t, kind: Math.max(0, ["hole", "record", "covers", "city", "stars", "rings"].indexOf(style)) }); },
      ready(style) { ({ hole: ["hole"], record: ["record"], covers: ["sky", "cover"], city: ["sky", "tower"], stars: ["dust"], rings: ["sky", "ring"] }[style] || []).forEach(program); },
      done() { const x = gl.getExtension("WEBGL_lose_context"); if (x) x.loseContext(); }
    };
  }

  // ==== Playing one ==============================================================================================
  const CSS = `.launch { position: fixed; inset: 0; z-index: 2147483000; overflow: hidden; background: #050506; color: #fff; cursor: default; user-select: none; -webkit-user-select: none; }
    .launch.open { background: none; pointer-events: none; }
    .launch canvas { position: absolute; inset: 0; width: 100%; height: 100%; display: block; }
    .launch-word { position: absolute; left: 0; right: 0; bottom: 11%; text-align: center; font: 650 clamp(30px, 5.2vmin, 64px)/1.1 Figtree, "Segoe UI Variable Display", "Segoe UI", system-ui, sans-serif; letter-spacing: -.02em; perspective: 700px; text-shadow: 0 2px 26px rgba(0, 0, 0, .75); }
    .launch-word i { display: inline-block; font-style: normal; transform-origin: 50% 100%; animation: launch-letter .95s calc(.75s + var(--n) * 55ms) cubic-bezier(.2, 1.2, .3, 1) backwards; }
    @keyframes launch-letter { from { opacity: 0; transform: translateZ(-420px) rotateX(-105deg) translateY(.5em); } }
    .launch-word.go { transition: opacity .32s, transform .5s cubic-bezier(.5, 0, .9, .4); opacity: 0; transform: scale(1.5); }
    .launch-say { position: absolute; left: 0; right: 0; bottom: 6.5%; text-align: center; font: 400 15px/1.4 Figtree, "Segoe UI Variable", "Segoe UI", system-ui, sans-serif; color: #b9b5b0; opacity: 0; transition: opacity .5s; }
    .launch-say.on { opacity: 1; }
    .launch-logo { position: absolute; inset: 0; display: grid; place-content: center; animation: launch-in .7s ease-out both; }
    .launch-logo svg, .launch-logo img { width: min(168px, 30vmin); height: auto; display: block; }
    @keyframes launch-in { from { opacity: 0; transform: scale(.94); } }
    .launch.simple .launch-word { bottom: calc(50% - min(168px, 30vmin) / 2 - 84px); } .launch.simple .launch-word i { animation: none; }
    .launch.simple .launch-word { animation: launch-in .7s .15s ease-out both; } .launch.simple.leave > * { transition: opacity .28s; opacity: 0; }
    .launch.fade { transition: opacity .45s; opacity: 0; pointer-events: none; }
    @media (prefers-reduced-motion: reduce) { .launch-logo, .launch.simple .launch-word { animation-name: launch-still; } @keyframes launch-still { from { opacity: 0; } } }`;
  const LOGO = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" aria-hidden="true"><defs><linearGradient id="l-hot" x1="0" x2="1"><stop offset="0" stop-color="#FF7A1A" stop-opacity="0"/><stop offset=".14" stop-color="#FF8A2B"/><stop offset=".4" stop-color="#FFF3DC"/><stop offset=".62" stop-color="#FFDDA3"/><stop offset=".86" stop-color="#FF8128"/><stop offset="1" stop-color="#FF7A1A" stop-opacity="0"/></linearGradient><radialGradient id="l-glow"><stop offset=".45" stop-color="#FF7A1A" stop-opacity=".55"/><stop offset="1" stop-color="#FF7A1A" stop-opacity="0"/></radialGradient><clipPath id="l-front"><rect x="-320" y="0" width="640" height="300"/></clipPath></defs><g transform="translate(256 256) rotate(-17)"><circle r="210" fill="url(#l-glow)"/><g fill="none" stroke="url(#l-hot)"><ellipse rx="224" ry="58" stroke-width="4"/><ellipse rx="205" ry="50" stroke-width="9"/><ellipse rx="179" ry="40" stroke-width="8"/></g><circle r="119" fill="#060607" stroke="#FFD9A6" stroke-width="15"/><g fill="none" stroke="url(#l-hot)" clip-path="url(#l-front)"><ellipse rx="224" ry="58" stroke-width="4"/><ellipse rx="205" ry="50" stroke-width="9"/><ellipse rx="179" ry="40" stroke-width="8"/></g></g></svg>`;
  const dress = () => { if (!document.getElementById("launch-css")) { const s = document.createElement("style"); s.id = "launch-css"; s.textContent = CSS; (document.head || document.documentElement).append(s); } };
  const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  /** Which one it really is: a surprise is drawn, and a name from another version is the first one. */
  function choose(id) {
    if (id === "surprise") {
      let last = ""; try { last = localStorage.getItem("launch-last") || ""; } catch (e) { /* fine */ }
      const rest = DEEP.filter(x => x !== last); id = rest[Math.floor(Math.random() * rest.length)];
      try { localStorage.setItem("launch-last", id); } catch (e) { /* fine */ }
    }
    if (!STYLES.some(s => s.id === id)) id = "hole";
    return id !== "off" && calm() ? "simple" : id;
  }

  /** Play one over the whole page. o: { style, art, from: "start" or "black", open: whether the app opens out of it at the end, skip }.
      Gives { style, finish(): the end may come; a promise for when it's black, over: a promise for when all of it is done, say(words), stop() }. */
  function play(o) {
    dress();
    const style = o.style, box = document.createElement("div"), deep = DEEP.includes(style); box.className = "launch" + (deep ? "" : " simple"); box.setAttribute("aria-hidden", "true");
    const canvas = document.createElement("canvas"), word = document.createElement("div"), say = document.createElement("p"); word.className = "launch-word"; say.className = "launch-say"; say.style.margin = 0;
    [..."Nightsung"].forEach((c, n) => { const i = document.createElement("i"); i.textContent = c; i.style.setProperty("--n", n); word.append(i); });
    let paint = null, frame = 0, wanted = false, over = false, leave = 0, opened = 0, black, all, size = 1, slow = 0, last = 0, began = 0;
    const isBlack = new Promise(r => { black = r; }), isOver = new Promise(r => { all = r; });
    const end = () => { if (over) return; over = true; cancelAnimationFrame(frame); removeEventListener("resize", fit); removeEventListener("keydown", skip, true); box.remove(); if (paint) paint.done(); black(); all(); };
    const fit = () => { const px = innerWidth * innerHeight, k = Math.min(devicePixelRatio || 1, Math.sqrt(2.1e6 / px)) * size; canvas.width = Math.max(2, Math.round(innerWidth * k)); canvas.height = Math.max(2, Math.round(innerHeight * k)); };
    const skip = ev => { if (ev && ev.type === "keydown" && ["Shift", "Control", "Alt", "Meta"].includes(ev.key)) return; if (ev && box.isConnected) { ev.preventDefault(); ev.stopPropagation(); } began -= 6000; if (o.skip) o.skip(); };
    if (deep) {
      try { paint = painter(canvas, o.art); if (paint && o.from !== "black") paint.ready(style); } catch (e) { console.warn(e); paint = null; }
      if (paint) { box.append(canvas); canvas.addEventListener("webglcontextlost", () => { if (!over) { paint = null; end(); } }); } else { box.classList.add("simple"); }
    }
    if (o.from !== "black") { if (!paint) { const l = document.createElement("div"); l.className = "launch-logo"; l.innerHTML = LOGO; box.append(l); } box.append(word, say); }
    (o.into || document.body || document.documentElement).append(box); addEventListener("resize", fit); fit();
    if (o.from !== "black") { box.addEventListener("click", skip); addEventListener("keydown", skip, true); }
    const intro = paint ? INTRO : 1.0, dive = paint ? DIVE : .3;
    const tick = now => {
      if (over) return;
      frame = requestAnimationFrame(tick); if (!began) began = now;
      const gap = now - last; last = now;                                                  // a slower PC gets a smaller drawing, so it stays smooth
      if (paint && gap > 26 && gap < 400) { if (++slow > 5 && size > .4) { size *= .75; slow = 0; fit(); } } else if (slow > 0) slow -= .5;
      const t = (now - began) / 1000;
      if (o.from !== "black" && !opened) {
        if (!leave && wanted && t >= intro) { leave = now; word.classList.add("go"); say.classList.remove("on"); if (!paint) box.classList.add("leave"); }
        const d = leave ? (now - leave) / 1000 / dive : 0, shown = Math.min(t, 6000 / 1000 + t % 1000);
        if (paint) paint.draw(style, shown, clamp(t / intro, 0, 1), clamp(d, 0, 1));
        if (d < 1) return;
        black(); opened = now;
        if (!o.open) { cancelAnimationFrame(frame); return; }                               // it stays black: another page goes on from here
      } else if (o.from === "black" && !opened) { if (paint) paint.door(style, 0, 0); black(); if (!wanted) return; opened = now; }
      word.hidden = say.hidden = true; box.classList.add("open");
      if (!paint) { box.classList.remove("open"); box.classList.add("fade"); if (now - opened > 450) end(); return; }
      const w = (now - opened) / 1000 / OPEN; paint.door(style, both(clamp(w, 0, 1)), (now - opened) / 1000); if (w >= 1) end();
    };
    frame = requestAnimationFrame(tick);
    return { style, box, finish() { wanted = true; return isBlack; }, over: isOver, say(words) { say.textContent = words; say.classList.add("on"); }, stop: end };
  }

  window.Launch = { STYLES, DEEP, choose, play, painter, INTRO };
})();
