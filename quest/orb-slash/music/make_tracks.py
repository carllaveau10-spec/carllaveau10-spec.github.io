"""Builds the original Orb Slash songs (breakcore, phonk, pop) and their orb maps. python3 make_tracks.py OUTDIR
Needs numpy, scipy, ffmpeg. Every sound is synthesised here; no samples."""
import sys, json, subprocess, numpy as np
from scipy.signal import butter, sosfilt, fftconvolve
SR = 44100; OUT = sys.argv[1] if len(sys.argv) > 1 else '.'
rng = np.random.default_rng(7)
hz = lambda m: 440 * 2 ** ((m - 69) / 12)
T = lambda d: np.arange(int(d * SR)) / SR
def filt(x, kind, f, o=2): return sosfilt(butter(o, np.array(f) / (SR / 2), kind, output='sos'), x, axis=-1)
def saw(f, n, p0=0.):
    f = np.broadcast_to(f, n); dt = f / SR; ph = (p0 + np.cumsum(dt)) % 1; s = 2 * ph - 1
    a = ph < dt; x = ph[a] / dt[a]; s[a] -= 2 * x - x * x - 1
    b = ph > 1 - dt; x = (ph[b] - 1) / dt[b]; s[b] -= x * x + 2 * x + 1
    return s
def square(f, n, p0=0.): return saw(f, n, p0) - saw(f, n, p0 + .5)
def ends(x, a=.004, r=.02):
    n = x.shape[-1]; A = min(int(a * SR), n // 2); R = min(int(r * SR), n // 2); e = np.ones(n)
    e[:A] = np.linspace(0, 1, A); e[n - R:] = np.linspace(1, 0, R); return x * e
def st(x, pan=0.): return np.stack([x * np.cos((pan + 1) * np.pi / 4), x * np.sin((pan + 1) * np.pi / 4)]) * 1.2
class Song:
    def __init__(s, bpm, bars, tail=2.5): s.bpm, s.bars, s.b = bpm, bars, 60 / bpm; s.n = int((bars * 4 * s.b + tail) * SR); s.bus = {}; s.kicks = []
    def add(s, bus, beat, x, g=1., pan=0.):
        B = s.bus.setdefault(bus, np.zeros((2, s.n))); x = st(x, pan) if x.ndim == 1 else x; i = int(round(beat * s.b * SR))
        if i < 0 or i >= s.n: return
        k = min(x.shape[1], s.n - i); B[:, i:i + k] += x[:, :k] * g
    def duck(s, depth=.75, rel=.13):
        g = np.ones(s.n); d = 1 - depth * np.exp(-T(.45) / rel) * np.clip(T(.45) / .004, 0, 1)
        for k in s.kicks:
            i = int(k * s.b * SR); m = min(len(d), s.n - i)
            if m > 0: g[i:i + m] = np.minimum(g[i:i + m], d[:m])
        return g
def verb(x, sec=2.2, dark=5000, pre=.02):
    t = T(sec); ir = rng.standard_normal((2, len(t))) * np.exp(-t * 6.9 / sec); ir = filt(filt(ir, 'low', dark), 'high', 250); ir /= np.sqrt((ir ** 2).sum(1, keepdims=True))
    p = int(pre * SR); y = np.stack([fftconvolve(x[c], ir[c])[:x.shape[1]] for c in (0, 1)]); return np.concatenate([np.zeros((2, p)), y[:, :-p]], 1)
def echo(x, d, fb=.45, n=5):
    y = np.zeros_like(x); D = int(d * SR); s = x
    for i in range(1, n + 1):
        s = filt(s[::-1], 'low', 4500, 1) * fb
        if D * i < x.shape[1]: y[:, D * i:] += s[:, :-D * i]
    return y
def master(x, drive=1.4, rms=.2, air=.5):
    x = x + filt(x, 'high', 3200, 1) * air
    x = filt(x, 'high', 28); x *= rms / np.sqrt((x ** 2).mean()); x = np.tanh(x * drive) / np.tanh(drive); return x * .93 / np.abs(x).max()
# ---- instruments
def kick(p=1., d=.32, f0=48, f1=190, sat=2.): t = T(d); f = f0 * p + f1 * np.exp(-t / .022); x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / (d * .38)); x[:90] += rng.standard_normal(90) * np.linspace(.5, 0, 90); return ends(np.tanh(x * sat), .0008)
def snare(p=1., d=.24, crisp=1.): t = T(d); b = np.sin(2 * np.pi * np.cumsum(190 * p + 90 * np.exp(-t / .012)) / SR) * np.exp(-t / .05); z = filt(rng.standard_normal(len(t)), 'band', [900, 9500]) * np.exp(-t / .075); return ends(np.tanh(1.6 * (b * .9 + z * 1.3 * crisp)), .0005)
def clap(): t = T(.3); z = filt(rng.standard_normal(len(t)), 'band', [900, 6500]); e = sum(np.where(t >= o, np.exp(-np.clip(t - o, 0, 9) / .009), 0) for o in (0, .011, .022)) + np.where(t >= .03, np.exp(-np.clip(t - .03, 0, 9) / .07), 0); return ends(np.tanh(z * e * 2), .0005)
def hat(d=.05): t = T(d * 3); return ends(filt(rng.standard_normal(len(t)), 'high', 7800) * np.exp(-t / d), .0005) * .8
def crash(d=2.2): t = T(d); z = rng.standard_normal((2, len(t))); return filt(z, 'high', 4200) * np.exp(-t / (d * .28)) * .6
def riser(d): t = T(d); z = rng.standard_normal((2, len(t))); k = (t / d) ** 2; return (filt(z, 'band', [500, 2500]) * (1 - k) + filt(z, 'high', 4000) * k) * k * .7
def super_(m, d, det=.18, cut=5200, voices=7):
    n = int(d * SR); y = np.zeros((2, n))
    for i in range(voices):
        o = (i / (voices - 1) - .5) * 2; y += st(saw(hz(m + o * det), n, rng.random()), o * .8)
    return filt(y / voices * 1.9, 'low', cut)
def pluck(m, d=.5, cut=5500, tau=.09, det=.1):
    x = super_(m, d, det, cut, 5); t = T(d)[:x.shape[1]]; return ends(x * np.exp(-t / tau) + filt(x, 'low', 900) * np.exp(-t / (tau * 2.6)) * .8, .002)
def bell(m, d=1.6): t = T(d); f = hz(m); x = np.sin(2 * np.pi * f * t + 1.6 * np.exp(-t / .12) * np.sin(2 * np.pi * f * 3.99 * t)) * np.exp(-t / .45) + .3 * np.sin(2 * np.pi * f * 2 * t) * np.exp(-t / .25); return ends(x, .002, .1)
def cowbell(m, d=.42):
    t = T(d); n = len(t); f = hz(m); x = square(f, n) + .8 * square(f * 1.482, n, .2)
    x = filt(x, 'band', [f * .8, min(f * 5.5, 15000)]); return ends(np.tanh(2.2 * x * (np.exp(-t / .03) * .7 + np.exp(-t / .16) * .55)), .001)
def vox(m, d, vowel='a', scoop=1.5):
    t = T(d); n = len(t); p = m - scoop * np.exp(-t / .035) + .22 * np.sin(2 * np.pi * 5.6 * t) * np.clip((t - .16) / .2, 0, 1); src = saw(hz(p), n) + .6 * saw(hz(p + .09), n, .3) + .05 * rng.standard_normal(n)
    F = dict(a=[(850, 1), (1300, .8), (2900, .45), (3900, .25)], o=[(480, 1), (900, .7), (2700, .25), (3500, .15)], e=[(450, 1), (2100, .8), (2900, .5), (4000, .25)], i=[(330, .9), (2500, .9), (3200, .55), (4200, .3)])[vowel]
    y = sum(filt(src, 'band', [f * .88, f * 1.12], 1) * g for f, g in F); return ends(y * 1.5 + filt(src, 'low', 500) * .12, .012, .05)
def grid(song, plan, beatlen=1):
    """plan: list of (bar0, bar1, main beats, extra beats) within a bar"""
    o = []
    for a, b, M, X in plan:
        for bar in range(a, b): o += [[round((bar * 4 + q) * song.b, 3), 0] for q in M] + [[round((bar * 4 + q) * song.b, 3), 1] for q in X]
    return sorted(o)
def save(name, song, x, orbs, drops, end):
    x = x[:, :int(end * SR)]; f = int(1.2 * SR); x[:, -f:] *= np.linspace(1, 0, f)
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'f32le', '-ar', str(SR), '-ac', '2', '-i', '-', '-b:a', '160k', f'{OUT}/{name}.mp3'], input=x.T.astype('<f4').tobytes(), check=True)
    json.dump(dict(bpm=song.bpm, beats=[round(i * song.b, 3) for i in range(song.bars * 4)], orbs=orbs, drops=[round(d * 4 * song.b, 3) for d in drops], dur=round(end, 2)), open(f'{OUT}/{name}.json', 'w'), separators=(',', ':'))
    print(name, round(end, 1), 's', len(orbs), 'orbs')

def breakcore():
    s = Song(172, 68); st16 = .25
    # one bar of a live-sounding break, then cut into 16ths and rearranged
    def bar_break(v):
        L = int(4 * s.b * SR) + 9000; y = np.zeros(L)
        def put(q, x, g): i = int(q * s.b * SR); k = min(len(x), L - i); y[i:i + k] += x[:k] * g
        for q in ([0, .5, 2.5, 2.75] if v == 0 else [0, .5, 2.25, 2.5]): put(q, kick(1.25, .2, 62, 150, 1.6), .95)
        for q in (1, 3): put(q, snare(1.1, .22), .9)
        for q in (1.75, 2.25, 3.75, .75): put(q, snare(1.25, .12, .8), .25)
        for q in np.arange(0, 4, .5): put(q, hat(.035 if q % 1 else .06), .45)
        if v: put(3.5, hat(.16), .6)
        c = filt(y, 'low', 9500); return np.tanh(np.round(c * 40) / 40 * 1.5)
    br = [bar_break(0), bar_break(1)]; S = int(st16 * s.b * SR)
    def sl(v, i, ln=1, rate=1., rev=False):
        x = br[v][i * S:i * S + int(S * ln * max(1, rate))]
        if rate != 1: x = np.interp(np.arange(0, len(x) - 1, rate), np.arange(len(x)), x)
        if rev: x = x[::-1]
        return ends(x[:int(S * ln)], .0008, .003)
    def chops(bar, wild, g=1.):
        i = 0; r = rng
        while i < 16:
            home = i % 16; q = bar * 4 + i * st16; v = bar % 2; z = r.random()
            if i % 4 == 0 and i < 12 and z < 1 - wild * .35: s.add('drum', q, sl(v, home, 2), g); i += 2
            elif z < wild * .3 and i >= 4:                       # retrigger roll
                n = int(r.choice([4, 6, 8])); src = int(r.choice([4, 0, 12])); up = r.random() < .5
                for k in range(n): s.add('drum', q + k * .5 / n, sl(v, src, 2 / n, 1 + (k * .09 if up else 0)), g * (.6 + .4 * k / n))
                i += 2
            elif z < wild * .42: s.add('drum', q, sl(v, int(r.choice([4, 12])), 1, 1, True), g * .8); i += 1
            elif z < wild * .7: s.add('drum', q, sl(v, int(r.choice([0, 4, 6, 10, 12, 15])), 1, float(r.choice([1, 1, 1.35]))), g); i += 1
            else: s.add('drum', q, sl(v, home), g); i += 1
    prog = [[53, 60, 64, 69], [55, 59, 62, 67], [52, 59, 62, 67], [57, 60, 64, 71]]; prog2 = [[53, 60, 64, 69], [55, 59, 62, 69], [57, 60, 64, 67], [60, 64, 67, 71]]
    mel = [[(0, 76), (1.5, 79), (2, 81), (3, 79)], [(0, 74), (1.5, 76), (2, 79), (3.5, 74)], [(0, 71), (1, 74), (2, 79), (3, 78)], [(0, 76), (1.5, 72), (2.5, 74), (3, 76)],
           [(0, 81), (.5, 84), (1.5, 83), (2.5, 79)], [(0, 79), (1.5, 81), (2, 74), (3, 79)], [(0, 76), (1, 79), (1.5, 81), (3, 84)], [(0, 83), (2, 79), (3, 76)]]
    full = lambda b: 8 <= b < 28 or 40 <= b < 64
    for b in range(68):
        ch = (prog2 if 48 <= b < 64 else prog)[(b // 2) % 4]
        if b % 2 == 0:
            for m in ch: s.add('pad', b * 4, ends(super_(m, 8 * s.b, .13, 2600 if full(b) else 1700, 5), .25 if not full(b) else .03, .15), .34)
        if b < 64 and not (28 <= b < 32):
            for q, m in mel[b % 8]:
                s.add('bell', b * 4 + q, bell(m), .33, .25 * (-1) ** int(q * 2))
                if full(b) and b >= 48: s.add('lead', b * 4 + q, ends(super_(m, .42, .1, 7000, 5), .004, .12), .33)
        if full(b):
            chops(b, .25 if b < 16 else .6 if b < 40 else .85)
            r = ch[0] - 24 if ch[0] > 52 else ch[0] - 12
            for q, d in ((0, 1.4), (1.5, .9), (2.5, 1.4)):
                t = T(d * s.b); w = np.sin(2 * np.pi * hz(r if r > 28 else r + 12) * t); rs = filt(saw(hz(r + 12.12), len(t)) + saw(hz(r + 11.88), len(t), .4), 'low', 520); s.add('bass', b * 4 + q, ends(np.tanh(1.6 * w + .35 * rs), .004, .03), .62)
        elif 4 <= b < 8: chops(b, .15, .35 + .1 * (b - 4))
        elif 32 <= b < 38:
            for q in range(4): s.add('drum', b * 4 + q, sl(0, 0 if q % 2 == 0 else 4, 2), .5)
        elif 38 <= b < 40:
            n = 8 if b == 38 else 16
            for k in range(n): s.add('drum', b * 4 + k * 4 / n, sl(0, 4, 4 / n * 4 / 2 if n == 8 else 1, 1 + .4 * (k / n + (b - 38)) / 2), .4 + .4 * k / n)
    for b in (8, 24, 40, 48, 56): s.add('fx', b * 4, crash(), .5)
    s.add('fx', 36 * 4, riser(16 * s.b), .35); s.add('fx', 6 * 4, riser(8 * s.b), .25)
    B = s.bus; dl = echo(B['bell'], s.b * .75); wet = verb(B['bell'] * .8 + dl * .5 + B['pad'] * .35 + B['lead'] * .5, 2.8, 6500)
    dr = B['drum'] + filt(np.tanh(B['drum'] * 3), 'band', [200, 6000]) * .25
    x = dr * .95 + B['bass'] * .75 + filt(B['pad'], 'high', 180) * .62 + B['bell'] * .75 + dl * .5 + B['lead'] * .5 + wet * .5 + B['fx'] * .5 + verb(B['drum'], .7) * .1
    o = grid(s, [(2, 8, (0, 2), ()), (8, 28, (0, 2), (1, 3)), (28, 38, (0, 2), ()), (38, 40, (0, 2), (1, 3)), (40, 64, (0, 2), (1, 2.5, 3))]); save('breakcore', s, master(x, 1.5), o, [8, 40, 48, 56], 68 * 4 * s.b)

def phonk():
    s = Song(132, 52); riff = [[(0, 78), (.75, 78), (1.5, 76), (2, 73), (2.75, 76), (3.5, 71)], [(0, 73), (.75, 73), (1.5, 71), (2, 69), (3, 71), (3.5, 73)], [(0, 78), (.75, 78), (1.5, 81), (2, 80), (2.75, 76), (3.5, 78)], [(0, 76), (.75, 73), (1.5, 71), (2, 73), (3, 68), (3.5, 69)]]
    alt = [[(0, 85), (.5, 85), (.75, 83), (1.5, 81), (2, 80), (2.5, 81), (3, 78)], [(0, 81), (.75, 80), (1.5, 78), (2.5, 76), (3, 78), (3.5, 80)]]
    roots = [30, 30, 33, 28]; full = lambda b: 8 <= b < 24 or 32 <= b < 48
    def sub(m, d, slide=0): t = T(d); p = m + slide * np.clip((t - d * .45) / .09, 0, 1); x = np.sin(2 * np.pi * np.cumsum(hz(p) + 95 * np.exp(-t / .018)) / SR) * np.exp(-t / (d * .75)); x = np.tanh(5.5 * x); return ends(filt(x, 'low', 3200), .001, .03)
    for b in range(52):
        hot = b >= 40; notes = alt[b % 2] if 16 <= b < 24 and b % 4 > 1 or hot and b % 4 > 1 else riff[b % 4]
        if b < 50:
            for q, m in notes:
                s.add('bell', b * 4 + q, cowbell(m), .5 if full(b) or b >= 4 else .38, .12)
                if hot: s.add('bell', b * 4 + q, cowbell(m - 12), .3, -.2)
        r = roots[b % 4]
        if full(b):
            for q, d, sl_ in ((0, .72, 0), (.75, .7, 0), (1.5, .95, 0), (2.5, .45, 0), (3, .95, 5 if b % 2 else -2)): s.add('sub', b * 4 + q, sub(r + 0, d * s.b, sl_), .75)
            for q in (0, .75, 1.5, 2.5, 3.25) if b % 4 < 3 else (0, .75, 1.5, 2.5, 3, 3.5): s.add('kick', b * 4 + q, kick(1, .24, 50, 210, 3), .95); s.kicks.append(b * 4 + q)
            for q in (1, 3): s.add('clap', b * 4 + q, clap(), .8); s.add('clap', b * 4 + q, snare(1., .2), .45)
            for k in range(16):
                q = k / 4; s.add('hat', b * 4 + q, hat(.022 if k % 4 != 2 else .1), .55 if k % 2 == 0 else .3, .2)
            if b % 2:
                for k in range(6): s.add('hat', b * 4 + 3.5 + k / 12, hat(.018), .3 + .05 * k, -.3)
        elif 4 <= b < 8 or 28 <= b < 32:
            for q in range(4): s.add('kick', b * 4 + q, kick(1, .24, 50, 210, 2), .7); s.kicks.append(b * 4 + q)
            if b % 4 == 3:
                for k in range(16): s.add('clap', b * 4 + k / 4, snare(1 + k / 40, .1), .15 + .035 * k)
        t = T(4 * s.b); dk = sum(ends(filt(saw(hz(r + i + 24.07), len(t), rng.random()) + saw(hz(r + i + 23.93), len(t), rng.random()), 'low', 650), .03, .05) for i in (0, 7, 12)); s.add('pad', b * 4, dk, .16)
        if full(b) and b % 4 == 0: s.add('vox', b * 4, vox(54, .5, 'o', 5), .9); s.add('vox', b * 4 + 1.5, vox(54, .25, 'e', 3), .7)
    for b in (8, 16, 32, 40): s.add('fx', b * 4, crash(), .5)
    s.add('fx', 24, riser(8 * s.b), .3); s.add('fx', 120, riser(8 * s.b), .35)
    # tape-worn intro: riff filtered until the drop
    B = s.bus; bl = B['bell']; i8 = int(32 * s.b * SR); lo = filt(bl, 'low', 1900); f = np.clip(np.arange(s.n) / i8, 0, 1) ** 3; bl = lo * (1 - f) + bl * f
    g = s.duck(.55, .08); wet = verb(bl * .5 + B['vox'] * .8 + B['clap'] * .25, 1.5, 4500)
    x = np.tanh(1.5 * (B['sub'] * .4 * g + B['kick'] * .85)) * .8 + bl * .85 + echo(bl, s.b * .75, .35, 3) * .35 + B['clap'] * .6 + B['hat'] * .28 + B['pad'] * g * .8 + B['vox'] * .4 + wet * .42 + B['fx'] * .5
    o = grid(s, [(1, 8, (0, 2), ()), (8, 24, (0, 1, 2, 3), (1.5, 3.5)), (24, 32, (0, 2), (3,)), (32, 48, (0, 1, 2, 3), (1.5, 2.5, 3.5)), (48, 50, (0, 2), ())]); save('phonk', s, master(x, 1.7, .2, 1.6), o, [8, 16, 32, 40], 51.5 * 4 * s.b)

def pop():
    s = Song(124, 52); A = [[57, 60, 64, 67], [53, 57, 60, 64], [48, 55, 60, 64], [55, 59, 62, 67]]; P = [[50, 57, 60, 65], [52, 55, 59, 64], [53, 57, 60, 67], [55, 59, 62, 65]]
    hook = [[(0, 76, .5, 'a'), (.5, 76, .5, 'e'), (1, 79, .75, 'a'), (1.75, 76, .5, 'o'), (2.5, 74, .5, 'e'), (3, 72, 1, 'a')], [(0, 72, .5, 'a'), (.5, 74, .5, 'e'), (1, 76, 1, 'a'), (2.5, 74, .5, 'o'), (3, 72, .75, 'a')], [(0, 76, .5, 'a'), (.5, 76, .5, 'e'), (1, 79, .75, 'a'), (1.75, 81, .5, 'i'), (2.5, 79, .5, 'e'), (3, 76, 1, 'a')], [(0, 74, .75, 'a'), (.75, 76, .5, 'e'), (1.5, 74, 1.4, 'o'), (3, 71, .5, 'a'), (3.5, 74, .5, 'e')]]
    verse = [[(0, 69, .5, 'o'), (1, 72, .5, 'a'), (1.5, 71, .5, 'e'), (2.5, 69, 1, 'o')], [(.5, 69, .5, 'o'), (1, 72, .5, 'a'), (2, 74, .5, 'e'), (2.5, 72, 1.2, 'a')], [(0, 67, .5, 'o'), (1, 72, .5, 'a'), (1.5, 74, .5, 'e'), (2.5, 76, 1, 'a')], [(.5, 74, .5, 'a'), (1.5, 71, .5, 'e'), (2, 67, 1.4, 'o')]]
    cho = lambda b: 16 <= b < 24 or 36 <= b < 48
    for b in range(52):
        pre = 12 <= b < 16 or 32 <= b < 36; ch = (P if pre else A)[b % 4]; rt = ch[0] - 24 if ch[0] >= 53 else ch[0] - 12
        for q in (0, .75, 1.5, 2.5, 3.25) if not cho(b) else (0, .75, 1.5, 2, 2.75, 3.5):
            for m in ch:
                if cho(b): s.add('stab', b * 4 + q, ends(super_(m + 12, .42 * s.b * 1.6, .16, 8500), .003, .06), .2)
                s.add('pluck', b * 4 + q, pluck(m + 12, .5, 3000 if b < 4 else 5500), .27, .2)
        for m in ch: s.add('pad', b * 4, ends(super_(m, 4 * s.b, .1, 1500, 5), .05, .08), .2)
        if 4 <= b < 50:
            for q in ((0, .5, 1, 1.5, 2, 2.5, 3, 3.5) if cho(b) else (0, .75, 1.5, 2.5)):
                n = int(.42 * s.b * SR); y = np.sin(2 * np.pi * hz(rt) * T(.42 * s.b)[:n]) + .45 * filt(saw(hz(rt + 12), n), 'low', 900); s.add('bass', b * 4 + q, ends(np.tanh(1.4 * y), .004, .03), .55)
        if cho(b) or 8 <= b < 12 or 24 <= b < 32 and b >= 28:
            for q in range(4): s.add('kick', b * 4 + q, kick(1, .3), .95); s.kicks.append(b * 4 + q)
            for q in range(4): s.add('hat', b * 4 + q + .5, hat(.075), .6, .15)
            for k in range(16): s.add('hat', b * 4 + k / 4, hat(.02), .22, -.2)
        if cho(b) or 8 <= b < 14 or 28 <= b < 34:
            for q in (1, 3): s.add('clap', b * 4 + q, clap(), .75); s.add('clap', b * 4 + q, snare(1.1, .16), .3)
        if b in (14, 15, 34, 35):
            n = 8 if b % 2 == 0 else 16
            for k in range(n): s.add('clap', b * 4 + k * 4 / n, snare(1 + (k / n + b % 2) * .3, .12), .22 + .3 * (k / n + b % 2) / 2)
        if 24 <= b < 28: pass
        if cho(b) or 24 <= b < 28: tune = hook[b % 4]
        elif 6 <= b < 12 or 28 <= b < 32: tune = verse[b % 4]
        else: tune = []
        for q, m, d, v in tune:
            s.add('vox', b * 4 + q, vox(m, d * s.b * .95, v), .8)
            if cho(b): s.add('vox', b * 4 + q, vox(m - 12, d * s.b * .95, v), .28, -.4); s.add('vox', b * 4 + q, vox(m + (3 if m % 12 in (4, 9, 11) else 4), d * s.b * .95, v), .22, .45)
            if b >= 40 and cho(b): s.add('lead', b * 4 + q, ends(super_(m + 12, d * s.b * .9, .08, 9000, 5), .004, .08), .2)
    for b in (8, 16, 24, 36, 44): s.add('fx', b * 4, crash(), .45)
    for b, l in ((14, 2), (34, 2)): s.add('fx', b * 4, riser(l * 4 * s.b), .4)
    s.bus.setdefault('lead', np.zeros((2, s.n))); B = s.bus; g = s.duck(.72, .12); v = B['vox']; wet = verb(v * .55 + B['pluck'] * .4 + B['stab'] * .3 + B['clap'] * .15 + B['lead'] * .4, 1.9, 7500)
    x = B['kick'] * .85 + B['bass'] * .62 * g + (filt(B['stab'], 'high', 220) * .95 + B['pad'] * .8 + B['pluck'] * .75 + B['lead'] * .6) * g + v * .95 + echo(v, s.b * .75, .3, 3) * .4 + B['clap'] * .55 + B['hat'] * .26 + wet * .45 * (.4 + .6 * g) + B['fx'] * .4
    o = grid(s, [(1, 8, (0, 2), ()), (8, 14, (0, 1, 2, 3), (2.5,)), (14, 16, (0, 2), (1, 3)), (16, 24, (0, 1, 2, 3), (.5, 2.5)), (24, 28, (0, 2), (1, 3)), (28, 34, (0, 1, 2, 3), (2.5,)), (34, 36, (0, 2), (1, 3)), (36, 48, (0, 1, 2, 3), (.5, 2.5, 3.5)), (48, 50, (0, 2), ())]); save('pop', s, master(x, 1.4, .2, 1.8), o, [16, 36, 44], 51.5 * 4 * s.b)
for f in (breakcore, phonk, pop): f()
