/* Trilomo Lumo studio - live relight preview (WebGL)
   The same maths as the After Effects rig (buildRig in TrilomoLumo.jsx): the 7 relight passes of the drawing on screen,
   lit by the light read from the video under the mascot (same 8 x 5 probe as the "Raw Light" expression). */
(function () {
  'use strict';
  const PASSES_C = ['C_original', 'C_albedo', 'C_line'];
  const PASSES_G = ['G_ao', 'G_normal', 'G_normal_smooth', 'G_gloss'];

  const VS_BG = `attribute vec2 p; varying vec2 uv; void main(){ uv = vec2(p.x*0.5+0.5, 0.5-p.y*0.5); gl_Position = vec4(p,0.,1.); }`;
  const FS_BG = `precision mediump float; varying vec2 uv; uniform sampler2D t; void main(){ gl_FragColor = texture2D(t, uv); }`;
  const VS_M = `attribute vec2 p; uniform mat3 M; uniform vec2 R; varying vec2 uv;
    void main(){ uv = p; vec3 c = M * vec3(p, 1.0); gl_Position = vec4(c.x / R.x * 2.0 - 1.0, 1.0 - c.y / R.y * 2.0, 0.0, 1.0); }`;
  const FS_M = `precision highp float; varying vec2 uv;
    uniform sampler2D tOrig, tAlb, tLine, tAo, tN, tNs, tGl;
    uniform vec3 uL, uH, uLr, uLit, uShd, uHl, uRim, uLine;
    uniform vec2 uCel, uSpec;
    uniform float uSpecOp, uWetB, uWetOp, uRimW, uRimOp, uAoOp, uOrigOp, uOpacity, uFlat;
    float lev(float x, float b, float w){ return clamp((x - b) / max(w - b, 0.0001), 0.0, 1.0); }
    void main(){
      vec4 org = texture2D(tOrig, uv);
      if (uFlat > 0.5) { gl_FragColor = vec4(org.rgb * org.a * uOpacity, org.a * uOpacity); return; }
      vec4 alb = texture2D(tAlb, uv);
      vec4 ln = texture2D(tLine, uv);
      float a = max(alb.a, max(ln.a, org.a * uOrigOp));
      if (a < 0.003) discard;
      vec3 N = texture2D(tN, uv).rgb * 2.0 - 1.0;
      vec3 Ns = texture2D(tNs, uv).rgb * 2.0 - 1.0;
      float ndl = clamp(dot(N, uL), 0.0, 1.0), ndh = clamp(dot(N, uH), 0.0, 1.0), ndr = clamp(dot(Ns, uLr), 0.0, 1.0);
      float cel = lev(ndl, uCel.x, uCel.y);
      vec3 lit = min(alb.rgb * uLit, 1.0), shd = min(alb.rgb * uShd, 1.0);
      vec3 c = mix(shd, lit, cel);
      float ao = texture2D(tAo, uv).r;
      c *= (1.0 - uAoOp + uAoOp * ao);
      float gl = texture2D(tGl, uv).a;
      float sm = lev(ndh, uSpec.x, uSpec.y) * gl * uSpecOp;
      c = 1.0 - (1.0 - c) * (1.0 - uHl * sm);
      float wm = lev(ndh, uWetB, 1.0) * gl * uWetOp;
      c = 1.0 - (1.0 - c) * (1.0 - uHl * wm);
      float rm = lev(ndr, uRimW, uRimW + 0.05) * uRimOp * alb.a;
      c = mix(c, uRim, rm);
      c = mix(c, uLine, ln.a);
      c = mix(c, org.rgb, uOrigOp * org.a);
      float A = a * uOpacity;
      gl_FragColor = vec4(clamp(c, 0.0, 1.0) * A, A);
    }`;

  function compile(gl, vs, fs) {
    const mk = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); return s; };
    const p = gl.createProgram();
    gl.attachShader(p, mk(gl.VERTEX_SHADER, vs)); gl.attachShader(p, mk(gl.FRAGMENT_SHADER, fs)); gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
    const u = {}; const n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS);
    for (let i = 0; i < n; i++) { const inf = gl.getActiveUniform(p, i); u[inf.name] = gl.getUniformLocation(p, inf.name); }
    return { p, u, a: gl.getAttribLocation(p, 'p') };
  }

  const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
  const norm = v => { const l = Math.hypot(v[0], v[1], v[2]) || 1; return [v[0] / l, v[1] / l, v[2] / l]; };
  const nat = (c, a) => { const m = Math.max(c[0], c[1], c[2], 0.000001); return [1 - a + a * c[0] / m, 1 - a + a * c[1] / m, 1 - a + a * c[2] / m]; };

  // ---- 2D layer transform (After Effects): comp = P + Rot(r) * Scale(s) * (x - A)
  function layerMatrix(A, P, S, r) {
    const a = r * Math.PI / 180, c = Math.cos(a), s = Math.sin(a), sx = S[0] / 100, sy = S[1] / 100;
    const m00 = c * sx, m01 = -s * sy, m10 = s * sx, m11 = c * sy;
    return [m00, m01, P[0] - m00 * A[0] - m01 * A[1], m10, m11, P[1] - m10 * A[0] - m11 * A[1]];
  }
  const apply = (M, x, y) => [M[0] * x + M[1] * y + M[2], M[3] * x + M[4] * y + M[5]];

  // ---- the automatic light: the same as the "Raw Light" expression (bright part of the picture, contrast, colours)
  function probeLight(px, W, H) {
    // px: ImageData of the background scaled to 64 x 40 (8 x 5 cells of 8 x 8 px); sample the middle 4 x 4 of each cell
    const NX = 8, NY = 5, cw = px.width / NX, ch = px.height / NY, d = px.data;
    const Ls = []; let sl = 0, n = 0, ar = 0, ag = 0, ab = 0;
    for (let j = 0; j < NY; j++) for (let i = 0; i < NX; i++) {
      let r = 0, g = 0, b = 0, al = 0, k = 0;
      for (let y = Math.floor(j * ch + ch / 4); y < Math.ceil(j * ch + ch * 3 / 4); y++)
        for (let x = Math.floor(i * cw + cw / 4); x < Math.ceil(i * cw + cw * 3 / 4); x++) {
          const o = (y * px.width + x) * 4; r += d[o]; g += d[o + 1]; b += d[o + 2]; al += d[o + 3]; k++;
        }
      r /= k * 255; g /= k * 255; b /= k * 255; al /= k * 255;
      if (al < 0.5) continue;
      const l = 0.299 * r + 0.587 * g + 0.114 * b;
      Ls.push([(i + 0.5) * W / NX, (j + 0.5) * H / NY, l, r, g, b]); sl += l; n++; ar += r; ag += g; ab += b;
    }
    if (n < 8) return null;
    const m = sl / n; ar /= n; ag /= n; ab /= n;
    let mxl = 0; for (const e of Ls) mxl = Math.max(mxl, e[2]);
    const th = m + 0.7 * (mxl - m);
    let sw = 0, sx = 0, sy = 0, kl = 0, kr = 0, kg = 0, kb = 0;
    for (const e of Ls) { let w = Math.max(0, e[2] - th); w = w * w * w + 1e-9; sw += w; sx += w * e[0]; sy += w * e[1]; kl += w * e[2]; kr += w * e[3]; kg += w * e[4]; kb += w * e[5]; }
    sx /= sw; sy /= sw; kl /= sw; kr /= sw; kg /= sw; kb /= sw;
    let dx = (sx - W / 2) / (W / 2), dy = -(sy - H / 2) / (H / 2);
    const con = Math.max(0, kl - m), g = clamp(con * 5, 0, 1);
    dx = clamp(dx * 1.6, -1, 1) * g; dy = clamp(dy * 1.6, -1, 1) * g + 0.4 * (1 - g);
    return { dx, dy, it: clamp(0.18 + 0.8 * m + 1.1 * con, 0.08, 1), key: [kr, kg, kb], amb: [ar, ag, ab] };
  }

  // ---- all the rig numbers (solver layer of the rig) from the sliders + the probe
  function rigUniforms(ctl, raw, Mx, comp, layerW, layerH, rotDeg, scale) {
    const v = (n, d) => (ctl[n] === undefined || ctl[n] === null) ? d : ctl[n];
    const col = (n, d) => { const c = v(n, d); return [c[0], c[1], c[2]]; };
    let mx = clamp(v('Auto <-> Manual %', 0) / 100, 0, 1);
    if (Math.round(v('Light Mode', 1)) === 2) mx = 1;
    const relD = (dx, dy) => {
      const an = -rotDeg * Math.PI / 180, yy = -dy;
      let rx = dx * Math.cos(an) - yy * Math.sin(an), ry = dx * Math.sin(an) + yy * Math.cos(an);
      if (scale[0] < 0) rx = -rx; if (scale[1] < 0) ry = -ry;
      return [clamp(rx, -1, 1), clamp(-ry, -1, 1)];
    };
    const mp = apply(Mx, ...v('Manual Light Position', [150, 0])), cen = apply(Mx, layerW / 2, layerH / 2);
    const m = relD((mp[0] - cen[0]) / (comp.w / 2), -(mp[1] - cen[1]) / (comp.h / 2));
    const mi = v('Manual Intensity %', 80) / 100;
    let a = [m[0], m[1], mi], key = col('Manual Light Color', [1, 0.92, 0.8]), amb = col('Manual Ambient Color', [0.35, 0.38, 0.45]);
    const mk = key.slice(), ma = amb.slice();
    if (raw) { const r = relD(raw.dx, raw.dy); a = [r[0], r[1], raw.it]; key = raw.key; amb = raw.amb; }
    const o = [a[0] + (m[0] - a[0]) * mx, a[1] + (m[1] - a[1]) * mx, a[2] + (mi - a[2]) * mx];
    key = [0, 1, 2].map(i => key[i] + (mk[i] - key[i]) * mx);
    amb = [0, 1, 2].map(i => amb[i] + (ma[i] - amb[i]) * mx);
    const an = v('Light Direction Offset', 0) * Math.PI / 180, ca = Math.cos(an), sa = Math.sin(an);
    const probe = [o[0] * ca + o[1] * sa, -o[0] * sa + o[1] * ca, o[2]];
    const LI = v('Light Intensity %', 100);
    const intensity = clamp(probe[2] * LI / 100, 0.02, 1.6);
    const SM = clamp(v('Scene Match %', 100) / 100, 0, 2);
    const s = 0.299 * amb[0] + 0.587 * amb[1] + 0.114 * amb[2];
    const e0 = clamp(0.35 + s * 1.1 + Math.min(probe[2], 1) * 0.25, 0.4, 1.12), expo = clamp(1 + (e0 - 1) * SM, 0.3, 1.3);
    const L = norm([probe[0], probe[1], v('Light Height %', 55) / 100]);
    const H = norm([L[0], L[1], L[2] + 1]), Lr = norm([L[0], L[1], -0.35]);
    const aN = nat(amb, clamp(v('ADV Shadow Tint %', 45) / 100 * (0.6 + 0.8 * SM), 0, 1));
    let f = v('ADV Shadow Floor %', 42) / 100 + (1 - Math.min(1, intensity)) * 0.3;
    f = 1 - (1 - f) * clamp(v('Shadow Depth %', 100) / 100, 0, 2); f = clamp(f, 0, 1.2) * expo;
    const shd = aN.map(x => x * f);
    const k = nat(key, clamp(v('Light Color Strength %', 50) / 100 * (0.6 + 0.8 * SM), 0, 1)), g = clamp(LI / 100, 0, 3);
    const lit = [0, 1, 2].map(i => clamp(shd[i] + (k[i] * expo - shd[i]) * g, 0, 1.9));
    const kh = nat(key, 1 - v('ADV Highlight White %', 35) / 100), sh = 0.7 * Math.max(0, v('Skin Shine %', 100)) / 100;
    const hl = kh.map(x => Math.min(1, x * sh));
    const rim = nat(key, 0.9).map(x => Math.min(1, x * expo));
    const lc = nat(amb, 0.35), line = [0.085 * lc[0], 0.055 * lc[1], 0.045 * lc[2]];
    const thr = v('ADV Cel Threshold %', 18), soft = v('ADV Cel Softness %', 3.5);
    const it13 = Math.min(1.3, intensity), r = clamp(v('Roughness %', 35) / 100, 0, 1);
    const mn = v('ADV Highlight Size Min %', 0.6) / 100, mxs = v('ADV Highlight Size Max %', 3.2) / 100;
    const t = 1 - (mn + (mxs - mn) * Math.pow(Math.max(0, it13), 1.5)) * (0.4 + 1.7 * r);
    const ss = Math.max(0.0005, v('ADV Highlight Softness %', 0.4) / 100 * (0.3 + 2 * r));
    const rw = v('ADV Rim Width %', 22) / 100;
    return {
      uL: L, uH: H, uLr: Lr, uLit: lit, uShd: shd, uHl: hl, uRim: rim, uLine: line,
      uCel: [(thr - soft) / 100, (thr + Math.max(0.05, soft)) / 100], uSpec: [t - ss, t + ss],
      uSpecOp: 0.95 * Math.min(1, intensity * 1.6) * clamp(v('Skin Shine %', 100) / 100, 0, 1) * (1.25 - 0.7 * r),
      uWetB: 1 - 0.16 * (0.35 + r), uWetOp: clamp(0.6 * clamp(v('Wet Gloss %', 0) / 100, 0, 2) * Math.min(1, intensity * 1.4), 0, 1),
      uRimW: rw, uRimOp: clamp(0.8 * Math.min(1, intensity) * 0.85 * v('Rim Light %', 100) / 100, 0, 1),
      uAoOp: clamp(v('ADV AO Strength %', 100), 0, 100) / 100, uOrigOp: 1 - clamp(v('Relight Amount %', 100), 0, 100) / 100,
      info: { probe, intensity, key, amb, expo }
    };
  }

  class Relight {
    constructor(canvas) {
      this.cv = canvas;
      const gl = canvas.getContext('webgl', { premultipliedAlpha: true, alpha: false, antialias: true, preserveDrawingBuffer: true });
      if (!gl) throw new Error('WebGL is not available');
      this.gl = gl;
      this.bgP = compile(gl, VS_BG, FS_BG);
      this.mP = compile(gl, VS_M, FS_M);
      this.quad = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, this.quad);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
      this.mq = gl.createBuffer();
      this.bgTex = this.tex(); this.tex2 = new Map(); this.maxTex = 140;
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    }
    tex() {
      const gl = this.gl, t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      return t;
    }
    setBackground(src) { const gl = this.gl; gl.bindTexture(gl.TEXTURE_2D, this.bgTex); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, src); }
    texFor(key, img) {             // image -> texture (LRU)
      let e = this.tex2.get(key);
      if (e) { this.tex2.delete(key); this.tex2.set(key, e); return e; }
      const gl = this.gl, t = this.tex();
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
      e = t; this.tex2.set(key, e);
      while (this.tex2.size > this.maxTex) { const k0 = this.tex2.keys().next().value; gl.deleteTexture(this.tex2.get(k0)); this.tex2.delete(k0); }
      return e;
    }
    flush() { for (const t of this.tex2.values()) this.gl.deleteTexture(t); this.tex2.clear(); }
    resize(w, h) { if (this.cv.width !== w || this.cv.height !== h) { this.cv.width = w; this.cv.height = h; } }
    // view: {k: canvas px per comp px}; m: {M (layer->comp affine), w, h}; imgs: {pass name: [key, Image]}; U: uniforms
    draw(view, m, imgs, U, opacity, flat) {
      const gl = this.gl, W = this.cv.width, H = this.cv.height;
      gl.viewport(0, 0, W, H);
      gl.disable(gl.BLEND);
      gl.useProgram(this.bgP.p);
      gl.bindBuffer(gl.ARRAY_BUFFER, this.quad); gl.enableVertexAttribArray(this.bgP.a); gl.vertexAttribPointer(this.bgP.a, 2, gl.FLOAT, false, 0, 0);
      gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, this.bgTex); gl.uniform1i(this.bgP.u.t, 0);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      if (!m || !imgs) return;
      const names = flat ? ['C_original'] : PASSES_C.concat(PASSES_G);
      for (const n of names) if (!imgs[n]) return;
      const P = this.mP; gl.useProgram(P.p);
      gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      gl.bindBuffer(gl.ARRAY_BUFFER, this.mq);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([0, 0, 1, 0, 0, 1, 1, 1]), gl.DYNAMIC_DRAW);
      gl.enableVertexAttribArray(P.a); gl.vertexAttribPointer(P.a, 2, gl.FLOAT, false, 0, 0);
      // uv (0..1) -> layer px -> comp px -> canvas px
      const M = m.M, k = view.k, sw = m.w, sh = m.h;
      gl.uniformMatrix3fv(P.u.M, false, new Float32Array([
        M[0] * sw * k, M[3] * sw * k, 0,
        M[1] * sh * k, M[4] * sh * k, 0,
        (M[2] - (view.ox || 0)) * k, (M[5] - (view.oy || 0)) * k, 1]));
      gl.uniform2f(P.u.R, W, H);
      const slots = { C_original: 'tOrig', C_albedo: 'tAlb', C_line: 'tLine', G_ao: 'tAo', G_normal: 'tN', G_normal_smooth: 'tNs', G_gloss: 'tGl' };
      let unit = 0;
      for (const n of Object.keys(slots)) {
        const im = imgs[n] || imgs.C_original;
        gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, this.texFor(im[0], im[1]));
        gl.uniform1i(P.u[slots[n]], unit); unit++;
      }
      for (const n of ['uL', 'uH', 'uLr', 'uLit', 'uShd', 'uHl', 'uRim', 'uLine']) gl.uniform3fv(P.u[n], U[n]);
      gl.uniform2fv(P.u.uCel, U.uCel); gl.uniform2fv(P.u.uSpec, U.uSpec);
      for (const n of ['uSpecOp', 'uWetB', 'uWetOp', 'uRimW', 'uRimOp', 'uAoOp', 'uOrigOp']) gl.uniform1f(P.u[n], U[n]);
      gl.uniform1f(P.u.uOpacity, opacity); gl.uniform1f(P.u.uFlat, flat ? 1 : 0);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    }
  }
  window.MSRelight = { Relight, probeLight, rigUniforms, layerMatrix, apply, PASSES_C, PASSES_G };
})();
