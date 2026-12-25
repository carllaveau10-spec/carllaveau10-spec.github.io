/* Finds the beat in any song: mono samples in, orb map out. Runs in a worker for songs added by the player. */
const HOP = 256, N = 1024, BANDS = 24;
function onsets(x, sr) {
  const nf = Math.max(0, Math.floor((x.length - N) / HOP)), win = new Float32Array(N), rev = new Uint16Array(N), cs = new Float32Array(N / 2), sn = new Float32Array(N / 2);
  for (let i = 0; i < N; i++) { win[i] = .5 - .5 * Math.cos(2 * Math.PI * i / N); let r = 0; for (let b = 0; b < 10; b++) if (i >> b & 1) r |= 512 >> b; rev[i] = r; }
  for (let i = 0; i < N / 2; i++) { cs[i] = Math.cos(2 * Math.PI * i / N); sn[i] = -Math.sin(2 * Math.PI * i / N); }
  const edge = [], lo = 40, hi = Math.min(10000, sr / 2 * .95); for (let b = 0; b <= BANDS; b++) edge.push(Math.max(b + 1, Math.round(lo * Math.pow(hi / lo, b / BANDS) * N / sr))); for (let b = 1; b <= BANDS; b++) edge[b] = Math.max(edge[b], edge[b - 1] + 1);
  const re = new Float32Array(N), im = new Float32Array(N), flux = new Float32Array(nf), low = new Float32Array(nf), rms = new Float32Array(nf); let prev = new Float32Array(BANDS), cur = new Float32Array(BANDS), prev2 = new Float32Array(BANDS);
  for (let f = 0; f < nf; f++) {
    const o = f * HOP; let e = 0; for (let i = 0; i < N; i++) { const v = x[o + i]; e += v * v; re[rev[i]] = v * win[i]; } im.fill(0); rms[f] = Math.sqrt(e / N);
    for (let L = 2; L <= N; L <<= 1) { const h = L >> 1, st = N / L; for (let i = 0; i < N; i += L) for (let k = 0; k < h; k++) { const a = i + k, b = a + h, c = cs[k * st], s = sn[k * st], tr = re[b] * c - im[b] * s, ti = re[b] * s + im[b] * c; re[b] = re[a] - tr; im[b] = im[a] - ti; re[a] += tr; im[a] += ti; } }
    let fl = 0, l = 0; for (let b = 0; b < BANDS; b++) { let p = 0; for (let k = edge[b]; k < edge[b + 1]; k++) p += re[k] * re[k] + im[k] * im[k]; cur[b] = Math.log(1 + 20 * Math.sqrt(p / (edge[b + 1] - edge[b]))); const d = cur[b] - Math.min(prev[b], 1e9, Math.max(prev[b], prev2[b])); if (d > 0) { fl += d; if (b < 7) l += d; } }
    flux[f] = f > 1 ? fl : 0; low[f] = f > 1 ? l : 0; const t = prev2; prev2 = prev; prev = cur; cur = t;
  }
  return { flux, low, rms, nf, fps: sr / HOP };
}
/* take away the local average so quiet and loud parts count alike */
function level(a, r) { const n = a.length, o = new Float32Array(n), c = new Float64Array(n + 1), c2 = new Float64Array(n + 1); for (let i = 0; i < n; i++) { c[i + 1] = c[i] + a[i]; c2[i + 1] = c2[i] + a[i] * a[i]; }
  let g = c2[n] / Math.max(1, n); for (let i = 0; i < n; i++) { const l = Math.max(0, i - r), h = Math.min(n, i + r + 1), m = (c[h] - c[l]) / (h - l), v = (c2[h] - c2[l]) / (h - l) - m * m; o[i] = Math.max(0, a[i] - m) / Math.sqrt(v + g * .02 + 1e-9); } return o; }
function tempo(e, fps) {
  const n = e.length, max = Math.ceil(fps * 60 / 40) * 4, ac = new Float32Array(max + 2); for (let l = 1; l <= max && l < n; l++) { let s = 0; for (let i = l; i < n; i++) s += e[i] * e[i - l]; ac[l] = s / (n - l); }
  const at = l => { const i = Math.floor(l), k = l - i; return i + 1 <= max ? ac[i] * (1 - k) + ac[i + 1] * k : 0; }; const pk = l => Math.max(at(l - 1), at(l), at(l + 1));
  let best = 0, bpm = 120; for (let b = 70; b <= 185; b += .25) { const l = fps * 60 / b; const s = (pk(l) + .7 * pk(l * 2) + .9 * pk(l * 4) + .5 * pk(l / 2) - .55 * pk(l * 2 / 3) - .35 * pk(l * 4 / 3)) * Math.exp(-.5 * Math.pow(Math.log2(b / 125) / .75, 2)); if (s > best) { best = s; bpm = b; } }
  let l = fps * 60 / bpm, bs = 0, bl = l; for (let k = l * .985; k <= l * 1.015; k += .01) { const s = at(k) + at(k * 2) + at(k * 4); if (s > bs) { bs = s; bl = k; } } return bl; /* frames per beat */
}
function track(e, per) {
  const n = e.length, D = new Float32Array(n), B = new Int32Array(n), lo = Math.round(per * .55), hi = Math.round(per * 1.9), W = new Float32Array(hi + 1); for (let l = lo; l <= hi; l++) W[l] = -90 * Math.pow(Math.log2(l / per), 2);
  const s = new Float32Array(n); for (let i = 1; i < n - 1; i++) s[i] = e[i - 1] * .5 + e[i] + e[i + 1] * .5;
  for (let i = 0; i < n; i++) { let b = 0, bi = -1; for (let l = lo; l <= hi && l <= i; l++) { const v = D[i - l] + W[l]; if (v > b) { b = v; bi = i - l; } } D[i] = s[i] + b; B[i] = bi; }
  let i = n - 1; for (let k = Math.max(0, n - Math.round(per * 1.5)); k < n; k++) if (D[k] > D[i]) i = k; const out = []; while (i >= 0) { out.push(i); i = B[i]; } return out.reverse();
}
export function mapSong(x, sr) {
  let pk = 0, gn = 1; for (let i = 0; i < x.length; i += 7) pk = Math.max(pk, Math.abs(x[i])); if (pk < .003) throw Error('silent'); if (pk < .9) { x = x.slice(); const g = gn = .95 / pk; for (let i = 0; i < x.length; i++) x[i] *= g; }
  const { flux, low, rms, nf, fps } = onsets(x, sr), r = Math.round(fps * 2.5), ef = level(flux, r), el = level(low, r), e = new Float32Array(nf); for (let i = 0; i < nf; i++) e[i] = ef[i] + .6 * el[i];
  const per = tempo(e, fps), bf = track(e, per), sec = f => (f * HOP + N * .62) / sr, near = (a, f, w = 3) => { let m = 0; for (let i = Math.max(0, Math.round(f) - w); i <= Math.min(nf - 1, Math.round(f) + w); i++) m = Math.max(m, a[i]); return m; };
  const loud = Array.from(rms).filter((_, i) => i % 8 === 0).sort((a, b) => a - b), ref = loud[Math.floor(loud.length * .7)] || 1, lv = bf.map(f => { let s = 0, c = 0; for (let i = Math.max(0, f - (per | 0) * 2); i < Math.min(nf, f + (per | 0) * 2); i += 4) { s += rms[i]; c++; } return s / Math.max(1, c) / ref; });
  const bpm = 60 * fps / per, fast = bpm > 138, ph = [0, 0, 0, 0]; bf.forEach((f, i) => ph[i % 4] += near(el, f) * Math.min(1, lv[i])); const p2 = ph[0] + ph[2] >= ph[1] + ph[3] ? 0 : 1; let down = ph.indexOf(Math.max(...ph));
  const all = Array.from(ef).filter(v => v > .3).sort((a, b) => a - b), strong = all[Math.floor(all.length * .72)] || 1, orbs = [];
  bf.forEach((f, i) => { if (lv[i] < .16) return; const q = lv[i] < .5, main = fast ? i % 2 === p2 : !q || i % 2 === p2; if (main) orbs.push([sec(f), 0]); else if (near(e, f) > strong * .6) orbs.push([sec(f), 1]);
    if (i + 1 < bf.length && !q && 60 / bpm > .4) { const h = (f + bf[i + 1]) / 2; if (near(ef, h) > strong) orbs.push([sec(h), 1]); } });
  const drops = []; for (let i = 8; i < bf.length - 4; i++) { const a = (lv[i - 8] + lv[i - 6] + lv[i - 4] + lv[i - 3]) / 4, b = (lv[i + 2] + lv[i + 3]) / 2; if (b > .8 && b > a * 1.45 && (!drops.length || i - drops[drops.length - 1].i > 24)) { let k = i; if ((i - down) % 4) k = i + (4 - (((i - down) % 4) + 4) % 4) % 4; drops.push({ i, t: sec(bf[Math.min(k, bf.length - 1)]) }); } }
  const R = v => Math.round(v * 1000) / 1000; if (orbs.length < 12) throw Error('nobeat');
  return { gain: Math.round(Math.min(1.5, Math.max(.3, .17 * gn / ref)) * 100) / 100, bpm: Math.round(bpm), beats: bf.map(f => R(sec(f))), orbs: orbs.map(o => [R(o[0]), o[1]]), drops: drops.map(d => R(d.t)), dur: R(x.length / sr) };
}
if (typeof WorkerGlobalScope !== 'undefined' && self instanceof WorkerGlobalScope) self.onmessage = e => { try { self.postMessage({ map: mapSong(e.data.x, e.data.sr) }); } catch (r) { self.postMessage({ error: r.message }); } };
