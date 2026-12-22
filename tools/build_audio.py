"""Masters public/audio from CC0 sources. Run through tools/build-audio.sh.

Loops are mp3 with PAD seconds of wrapped audio on both ends, so any region of
length (loopEnd-loopStart) inside the file is seamless even if a browser keeps
or trims the mp3 encoder delay.
"""
import json, os, subprocess, sys, urllib.request, urllib.parse, zipfile, glob
import numpy as np, soundfile as sf
from scipy import signal

SR, PAD = 44100, 0.12
RAW, OUT = 'raw/audio/', 'public/audio/'
F, K, M = RAW + 'fsd50k/', RAW + 'kenney/', RAW + 'music/'
CC0 = 'CC0 1.0'
rng = np.random.default_rng(7)

# ---------------------------------------------------------------- sources
def ia(item, name): return f'https://archive.org/download/{item}/' + urllib.parse.quote(name)
KZIP = 'https://raw.githubusercontent.com/mge372585-png/kenney-audio-packs/HEAD/kenney_%s.zip'
KPACK = {'dig': ('digital-audio', 'Digital Audio', 'https://kenney.nl/assets/digital-audio'),
         'imp': ('impact-sounds', 'Impact Sounds', 'https://kenney.nl/assets/impact-sounds'),
         'ui': ('interface-sounds', 'Interface Sounds', 'https://kenney.nl/assets/interface-sounds'),
         'sci': ('kenney-sci-fi-sounds-for-godot', 'Sci-Fi Sounds', 'https://kenney.nl/assets/sci-fi-sounds'),
         'jin': ('musicjingles', 'Music Jingles', 'https://archive.org/details/kenney_musicjingles')}
KURL = {'dig': KZIP % 'digital-audio', 'imp': KZIP % 'impact-sounds', 'ui': KZIP % 'interface-sounds',
        'sci': 'https://codeload.github.com/Boyquotes/kenney-sci-fi-sounds-for-godot/zip/HEAD',
        'jin': 'https://archive.org/download/kenney_musicjingles/kenney_musicjingles.zip'}
MUS = {
 'surfing': ('Komiku-Poupis_incredible_adventures', 'Komiku-PoupisIncredibleAdventures-05Surfing.flac', 'Surfing (Poupi\'s incredible adventures !)'),
 'penguin': ('Komiku-HeliceAwesomeDanceAdventure', 'Komiku - Helice Awesome Dance Adventure !! - 27 To be a penguin and be chased by a penguin eater.flac', 'To be a penguin and be chased by a penguin eater (Helice Awesome Dance Adventure !!)'),
 'win': ('Komikuitstimeforadventure', 'Komiku_-_11_-_Trop_la_win.mp3', 'Trop la win (It\'s time for adventure)')}
used = []       # sources touched while building the current file

def get(url, path):
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        print('download', url); urllib.request.urlretrieve(url, path + '.part'); os.replace(path + '.part', path)
    return path
def read(path, a=0, b=None):
    p = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-f', 'f32le', '-ac', '2', '-ar', str(SR), '-'], capture_output=True, check=True).stdout
    y = np.frombuffer(p, np.float32).reshape(-1, 2).astype(float)
    return y[int(a * SR): None if b is None else int(b * SR)]
def fsd(i, a=0, b=None):
    i = str(i); t, u, s = SRC[i]
    get(f'https://huggingface.co/datasets/Fhrozen/FSD50k/resolve/main/clips/{s}/{i}.wav', F + i + '.wav')
    used.append(('fsd', i)); return norm(read(F + i + '.wav', a, b).mean(1))
def ken(pack, name, a=0, b=None):
    d = K + KPACK[pack][0]
    if not os.path.isdir(d):
        zipfile.ZipFile(get(KURL[pack], K + pack + '.zip')).extractall(d)
    p = sorted(glob.glob(f'{d}/**/{name}.ogg', recursive=True))[0]
    used.append(('ken', pack, name)); return trim(norm(read(p, a, b).mean(1)))
def skid():
    p = get('https://raw.githubusercontent.com/KenneyNL/Starter-Kit-Racing/HEAD/audio/skid.ogg', K + 'starter_racing_skid.ogg')
    used.append(('skid',)); return norm(read(p).mean(1))
def mus(k):
    item, name, _ = MUS[k]; used.append(('mus', k))
    return read(get(ia(item, name), M + k + os.path.splitext(name)[1]))
def synth(): used.append(('synth',))

# ---------------------------------------------------------------- dsp
db = lambda x: 10 ** (x / 20)
def norm(y, p=1.0): return y * (p / (np.abs(y).max() + 1e-9))
def trim(y, th=-38, pre=.0008):
    m = np.abs(y); i = np.argmax(m > m.max() * db(th)); return y[max(0, i - int(pre * SR)):]
def cut(y, d, fo=.03):
    y = y[:int(d * SR)].copy(); n = min(len(y), int(fo * SR)); y[-n:] *= np.cos(np.linspace(0, np.pi / 2, n)) ** 2; return y
def fin(y, d): y = y.copy(); n = min(len(y), int(d * SR)); y[:n] *= np.sin(np.linspace(0, np.pi / 2, n)) ** 2; return y
def rate(y, r):
    """Tape-style varispeed. r: constant, or a list of (time_out, rate) points."""
    if np.isscalar(r): pos = np.arange(0, len(y) - 1, r)
    else:
        t, v = zip(*r); n = int(t[-1] * SR); pos = np.cumsum(np.interp(np.arange(n) / SR, t, v)); pos = pos[pos < len(y) - 1]
    if np.max(r if np.isscalar(r) else [p[1] for p in r]) > 1.2:
        mx = r if np.isscalar(r) else max(p[1] for p in r); y = lp(y, min(20000, 21000 / mx))
    return np.interp(pos, np.arange(len(y)), y)
def _f(y, kind, f, o=2): return signal.sosfilt(signal.butter(o, f, kind, fs=SR, output='sos'), y, axis=0)
def hp(y, f, o=2): return _f(y, 'highpass', f, o)
def lp(y, f, o=2): return _f(y, 'lowpass', min(f, 21500), o)
def bp(y, a, b, o=2): return lp(hp(y, a, o), b, o)
def dec(y, tau): return y * np.exp(-np.arange(len(y)) / (tau * SR))
def env(y, pts): t, v = zip(*pts); return y * np.interp(np.arange(len(y)) / SR, t, v)
def sat(y, g=2): return np.tanh(y * g) / np.tanh(g)
def mix(*layers):
    """layers: (signal, gain_db, start_seconds)"""
    n = max(len(y) + int(t * SR) for y, g, t in layers); o = np.zeros(n)
    for y, g, t in layers: i = int(t * SR); o[i:i + len(y)] += y * db(g)
    return o
def verb(y, wet=-14, d=.5, tail=.35, lpf=7000):
    n = int(d * SR); ir = lp(np.random.default_rng(3).standard_normal(n), lpf) * np.exp(-np.arange(n) / (n / 6)); ir[:int(.012 * SR)] = 0
    y = np.concatenate([y, np.zeros(int(tail * SR))]); w = signal.fftconvolve(y, ir)[:len(y)]
    return y + norm(w) * np.abs(y).max() * db(wet)
def grains(seg, dur, g=.35):
    """Stationary texture of any length from a short noisy segment."""
    n, L = int(dur * SR), min(int(g * SR), len(seg) - 1); o = np.zeros(n + L); w = np.sin(np.linspace(0, np.pi, L)); h = L // 4
    for i in range(0, n, h): s = rng.integers(0, len(seg) - L); o[i:i + L] += seg[s:s + L] * w
    return norm(o[:n])
def chain(parts, x=2.0):
    o = parts[0]; n = int(x * SR); r = np.linspace(0, np.pi / 2, n)
    for p in parts[1:]: o = np.concatenate([o[:-n], o[-n:] * np.cos(r) + p[:n] * np.sin(r), p[n:]])
    return o
def level(y, w=1.5, amt=.6):
    e = np.sqrt(signal.fftconvolve(y ** 2, np.ones(int(w * SR)) / (w * SR), 'same').clip(1e-9)); return y * (e / e.max()).clip(.05) ** -amt
def loop(y, L, x=.5, search=0):
    """Bake a crossfade so y wraps. With search, L is tuned for phase-aligned tonal loops."""
    X = int(x * SR); n = int(L * SR); m = y if y.ndim == 1 else y.mean(1); c = 0
    if search:
        S = int(search * SR); a = m[:X]; best = (-2, n)
        for k in range(n - S, min(n + S, len(m) - X), 2):
            b = m[k:k + X]; r = a @ b / np.sqrt((a @ a) * (b @ b) + 1e-12)
            if r > best[0]: best = (r, k)
        c, n = max(0, best[0]), best[1]
    assert len(m) >= n + X, (len(m) / SR, n / SR, x)
    t = np.linspace(0, 1, X); fi, fo = np.sin(t * np.pi / 2), np.cos(t * np.pi / 2); g = 1 / np.sqrt(1 + 2 * c * fi * fo)
    if y.ndim > 1: fi, fo, g = fi[:, None], fo[:, None], g[:, None]
    o = y[:n].copy(); o[:X] = (y[:X] * fi + y[n:n + X] * fo) * g; return o
def rot(y, s, x=.6): return np.roll(loop(y, len(y) / SR - x - .001, x), int(s * SR))   # click-free rotation
def rms(y): return y * (.1 / np.sqrt((y ** 2).mean()))
def st(l, r): n = min(len(l), len(r)); return np.stack([l[:n], r[:n]], 1)
def pan(y, p): a = (p + 1) * np.pi / 4; return np.stack([y * np.cos(a), y * np.sin(a)], 1)

def voice(syl, tone=1.0):
    """Robot-puffin voice: additive oscillator through two gliding vowel formants, plus a pet-squeak layer that follows the pitch.
    syl: (t, dur, f0_start, f0_mid, f0_end, vowel_a, vowel_b)"""
    synth(); V = {'u': (420, 1000), 'o': (560, 1100), 'a': (980, 1650), 'e': (620, 2300), 'i': (400, 2900)}
    sq = fsd(365517, 2.15, 2.75); o = np.zeros(int((max(s[0] + s[1] for s in syl) + .05) * SR))
    for t, d, a, m, b, v1, v2 in syl:
        n = int(d * SR); x = np.linspace(0, 1, n); f = np.exp(np.interp(x, [0, .5, 1], np.log([a, m, b]))) * (1 + .012 * np.sin(2 * np.pi * 27 * x * d))
        ph = 2 * np.pi * np.cumsum(f) / SR; F1 = np.interp(x, [0, 1], [V[v1][0], V[v2][0]]); F2 = np.interp(x, [0, 1], [V[v1][1], V[v2][1]]); y = np.zeros(n)
        for h in range(1, 16):
            q = h * f; A = (np.exp(-((q - F1) / 260) ** 2) + .7 * np.exp(-((q - F2) / 420) ** 2) + .05) / h ** .35; y += A * np.sin(h * ph) * (q < 16000)
        y = norm(y) * (1 + .25 * np.sin(2 * np.pi * 55 * x * d)) / 1.25
        s = rate(sq, [(0, f[0] / 1500), (d / 2, f[n // 2] / 1500), (d, f[-1] / 1500)]); s = hp(s, 900); y[:len(s)] += .22 * s[:n]
        y *= np.minimum(1, np.minimum(x * d / .006, (1 - x) * d / .035)); i = int(t * SR); o[i:i + n] += y
    return verb(sat(o, 1.6), -22, .18, .12)

# ---------------------------------------------------------------- designs
D = {}
def one(gain, group='sfx', notes='', tgt=-14): return lambda fn: D.__setitem__(fn.__name__, (fn, False, gain, group, notes, tgt))
def lp_(gain, group='sfx', notes='', tgt=-20, br=112): return lambda fn: D.__setitem__(fn.__name__, (fn, True, gain, group, notes, tgt, br))

def seam(y):   # tiny DC-ramp so the last sample meets the first one
    n = int(.003 * SR); y = y.copy(); y[-n:] += (y[0] - y[-1]) * (np.linspace(0, 1, n) ** 2)[:, None]; return y
@lp_(.55, 'music', '165 BPM, 68 bars, bright surf/chiptune-rock. First 12 s is a drum intro.', -15, 176)
def music(): return seam(mus('surfing'))
@lp_(.5, 'music', '140 BPM, 50 bars, D major, dense and driving throughout.', -15, 176)
def music_alt(): return seam(mus('penguin'))

@lp_(.35, 'amb', 'Bright surf, stereo.', -22)
def amb_ocean():
    a, b, c = (level(hp(fsd(i), 70)) for i in (222638, 425074, 425073)); a, b, c = (rms(v) for v in (a, b, c))
    return loop(st(chain([a, b, c]), chain([rot(b, 9), c, a])), 46, 3)
@lp_(.3, 'amb', 'Grass breeze with distant gulls, stereo.', -24, 176)
def amb_wind_birds():
    def wind(o): w = hp(fsd(192766), 320, 4); w = lp(level(norm(w), 1, .8), 7000); return rot(chain([w, rot(w, 7), w], 2), o, 1)
    y = norm(st(wind(0), wind(5))) * .35
    def put(s, t, p, g, l): s = pan(verb(lp(hp(s, 700), l), -9, 1.2, .9), p); i = int(t * SR); y[i:i + len(s)] += s[:len(y) - i] * db(g)
    g1, g2, g3 = fsd(166703, 1.08, 5), cut(fsd(331685, 3.62, 4.36), .74, .08), fsd(331685, 7.6, 11)
    g1, g3 = (cut(fin(g, .15), len(g) / SR, .5) for g in (g1, g3))
    put(g1, 3, -.6, -17, 4500); put(g2, 9.5, .5, -13, 5000); put(rate(g2, .9), 10.3, .6, -15, 5000); put(g3, 14, .7, -22, 5000)
    put(rate(g1, .92), 21, .3, -19, 4000); put(rate(g2, 1.08), 28, -.4, -14, 5000); put(rate(g3, .9), 31, -.8, -23, 4500)
    return loop(y, 37, 2.5)
@lp_(.5, 'sfx', 'Fade gain and playbackRate (0.8-1.4) with speed.')
def wind_speed():
    a = hp(fsd(425044, 1.3, 4.45), 140); b = hp(fsd(240333), 2500)
    def ch(o): return mix((grains(a, 9, .9), 0, 0), (norm(hp(grains(a, 9, .9), 900)), -7, 0), (rot(b, o * 2)[:9 * SR], -17, 0))
    return loop(hp(st(ch(0), ch(2.3)), 90), 7.5, 1.2)
@lp_(.4, 'sfx', 'Tonal (~140 Hz harmonics) with tread clatter; pitch 0.6-2.0.')
def motor_loop():
    m = ken('sci', 'engine_circular_002'); t = ken('sci', 'engine_circular_000'); d = fsd(386179); n = int(4.9 * SR)
    y = mix((sat(hp(m, 90), 2)[:n], 0, 0), (bp(t, 500, 6000)[:n], -9, 0), (norm(hp(d, 300))[:n], -9, 0), (norm(rate(hp(m, 200), 2))[:n], -14, 0)); return loop(y[:n], 4.0, .5, .3)
@lp_(.5, 'sfx', 'Plasma jet; layer over motor_loop.')
def boost_loop():
    a = fsd(387924, 2, 18); e = ken('sci', 'space_engine_large_003'); t = fsd(386384, .2, .9); p = ken('sci', 'space_engine_003'); d = 7
    y = mix((hp(rate(a, 1.5), 70)[:d * SR], 0, 0), (grains(e, d, .8), -5, 0), (hp(grains(t, d, .4), 500), -6, 0), (hp(grains(rate(p, 3), d, .5), 400), -13, 0)); return loop(sat(y / 1.6, 1.6), 5.5, 1)
@lp_(.4, 'sfx', 'Rail grind: steel grinding, brushing and spark crackle.')
def grind_loop():
    g = fsd(386136, .9, 2.9); b = fsd(386138, 1, 11); s = hp(fsd(396240, 1.6, 4.4), 1800); r = fsd(386097, .05, .9); d = 7
    y = mix((lp(grains(g, d, .5), 9000), 0, 0), (hp(b, 200)[:d * SR], -2, 0), (sat(grains(s, d, .7), 2), -8, 0), (lp(grains(r, d, .3), 7000), -7, 0)); return loop(hp(y, 180), 5.5, .8)
@lp_(.4, 'sfx', 'Rubber/metal skid.')
def drift_loop():
    s = skid(); c = fsd(340606, .35, 1.55); r = fsd(340510, .3, .65); d = 5
    y = mix((chain([s, s], .6)[:d * SR], 0, 0), (lp(grains(rate(c, .7), d, .4), 8000), -4, 0), (lp(grains(rate(r, .5), d, .3), 3500), -8, 0)); return loop(y, 4, .8)
@lp_(.4, 'amb', 'Positional; mono.')
def waterfall_loop(): return loop(mix((fsd(348818, 2.5, 26), 0, 0), (norm(lp(rate(fsd(348818, 6, 26), .5), 900)), -4, 0))[:22 * SR], 12, 2)
@lp_(.35, 'sfx', 'Small rotor hum for enemy drones; mono, positional.')
def drone_hum():
    a = ken('sci', 'space_engine_small_002'); b = ken('sci', 'space_engine_003'); r = fsd(332438); n = int(3 * SR)
    y = mix((norm(hp(rate(a, 1.6), 120))[:n], 0, 0), (norm(hp(rate(b, 1.5), 150))[:n], -8, 0), (norm(hp(rate(r, 3), 200))[:n], -6, 0)); return loop(env(y, [(0, 1)]), 2.2, .4, .25)

def _nut(f):
    g = fsd(348917); click = dec(hp(fsd(393911), 3500), .02); y = trim(g); r = f / 2348.
    return cut(mix((dec(rate(y, r), .22), 0, 0), (dec(rate(y, r * 1.5), .1), -11, .018), (dec(rate(y, r * .5), .16), -9, 0), (click, -13, 0)), .6, .25)
for _i, _hz in enumerate((1480., 1661.2, 1975.5, 2217.5, 2489.), 1):
    D[f'nut_{_i:02d}'] = ((lambda h: lambda: _nut(h))(_hz), False, .4, 'sfx', f'{_hz:.0f} Hz; B major pentatonic step {_i} (matches music key estimate).', -17)

@one(.45)
def jump(): return cut(mix((rate(ken('dig', 'phaseJump3'), 1.05), -2, 0), (dec(ken('imp', 'impactSoft_medium_001'), .06), -4, 0), (rate(trim(fsd(60007)), 1.3), -5, .01)), .42, .15)
@one(.45)
def doublejump(): return cut(mix((rate(ken('dig', 'phaseJump3'), 1.5), -2, 0), (rate(ken('dig', 'phaseJump3'), 2.1), -7, .07), (dec(hp(trim(fsd(401609)), 500), .12), -4, 0)), .45, .15)
@one(.3, tgt=-18)
def homing_lock(): t = cut(ken('dig', 'tone1'), .09, .02); return cut(mix((rate(t, 1.8), 0, 0), (rate(t, 2.4), 0, .055), (dec(glk(2960), .04), -8, .055)), .16, .06)
@one(.5)
def homing_dash(): return cut(mix((rate(trim(fsd(402204), -14), 1.7), 0, 0), (rate(ken('dig', 'phaserUp4'), 1.4), -7, 0), (dec(trim(fsd(401609)), .12), -5, 0), (rate(trim(fsd(60007)), .9), -4, 0)), .5, .25)
@one(.6)
def hit_enemy(): return verb(cut(mix((dec(sat(ken('sci', 'explosion_crunch_002'), 2.5), .2), 0, 0), (ken('imp', 'impactMetal_heavy_002'), -1, 0), (ken('imp', 'impactPlate_heavy_001'), -5, .015), (dec(hp(fsd(396240, 1.6, 2.4), 2000), .16), -5, .03), (rate(ken('dig', 'zap2'), 1.6), -13, 0)), .75, .4), -20, .3, .15)
@one(.7)
def boost_start():
    synth(); n = int(.7 * SR); t = np.arange(n) / SR; sub = np.sin(2 * np.pi * np.cumsum(42 + 70 * np.exp(-t / .07)) / SR) * np.exp(-t / .22)
    j = fsd(276291, 8, 11); w = rate(trim(fsd(402238), -16), 1.2)
    return cut(sat(mix((sub, 0, 0), (trim(fsd(386379)), -4, 0), (trim(fsd(401609)), -2, 0), (env(hp(j, 120), [(0, .2), (.12, 1), (.5, .7), (1.5, 0)]), -3, 0), (w, -5, .02), (rate(ken('dig', 'phaserUp5'), .8), -14, .02)), 1.5), 1.5, .6)
@one(.4)
def boost_empty():
    p = dec(lp(trim(fsd(401609)), 2500), .05); return cut(mix((p, 0, 0), (rate(p, 1.15), -4, .11), (rate(p, 1.3), -9, .2), (rate(ken('dig', 'lowDown'), 1.3), -6, .02), (ken('ui', 'switch_002'), -8, 0)), .5, .15)
@one(.55)
def boost_pad(): return cut(mix((rate(ken('dig', 'phaserUp7'), [(0, .9), (.45, 1.9)]), -2, 0), (rate(ken('sci', 'door_open_002'), 1.1), -12, 0), (rate(trim(fsd(402204), -14), [(0, .9), (.6, 2.2)]), -1, 0), (dec(ken('sci', 'low_frequency_explosion_001', .05), .15), -4, 0)), .75, .3)
@one(.55)
def spring():
    c = trim(fsd(413761)); n = 900; t = np.linspace(0, .75, n); wob = 1.25 + .9 * t + .34 * np.exp(-t / .3) * np.sin(2 * np.pi * (15 - 6 * t) * t)
    b = rate(c, list(zip(t, wob))); r = trim(fsd(82801, .7, 2), -20)
    return verb(cut(mix((sat(dec(b, .28), 3), 0, 0), (norm(hp(rate(r, 1.6), 80)), -5, 0), (ken('imp', 'impactTin_medium_001'), -6, 0), (dec(ken('imp', 'impactBell_heavy_001'), .15), -9, 0)), .8, .3), -20, .25, .1)
@one(.4, tgt=-17)
def land_soft(): return cut(mix((ken('imp', 'impactSoft_medium_002'), 0, 0), (ken('imp', 'footstep_concrete_001'), -5, 0), (ken('imp', 'impactPlate_light_001'), -11, .004)), .3, .1)
@one(.65)
def land_hard(): return cut(mix((ken('imp', 'impactPunch_heavy_001'), 0, 0), (ken('imp', 'impactSoft_heavy_001'), 0, 0), (ken('imp', 'impactPlate_heavy_002'), -5, .004), (dec(ken('sci', 'low_frequency_explosion_001', .05), .2), -2, 0), (dec(trim(fsd(183453)), .1), -10, .02)), .7, .3)
@one(.55)
def rail_on(): return cut(mix((ken('imp', 'impactMetal_heavy_001'), 0, 0), (dec(ken('imp', 'impactBell_heavy_003'), .25), -6, 0), (env(fsd(386097, .05, .9), [(0, .6), (.15, 1), (.55, 0)]), -4, .02), (dec(hp(fsd(396240, 1.6, 2.6), 2500), .2), -8, .02)), .7, .3)
@one(.5)
def rail_switch(): return cut(mix((rate(trim(fsd(60007)), 1.1), -1, 0), (rate(ken('imp', 'impactPlate_medium_002'), 1.2), -4, 0), (rate(ken('imp', 'impactMetal_medium_001'), 1.25), -1, .13), (dec(hp(fsd(386097, .05, .9), 1500), .08), -8, .14)), .5, .2)
@one(.55)
def crate_break():
    c = fsd(183453); k = trim(c[int(.98 * SR):]); d = fsd(400653, 5.8, 7)
    return cut(mix((ken('imp', 'impactPlank_medium_002'), 0, 0), (ken('imp', 'impactWood_heavy_001'), -1, 0), (trim(c), -1, .006), (k, -3, .05), (norm(d), -5, .08), (rate(ken('imp', 'impactPlank_medium_000'), 1.2), -7, .13), (rate(ken('imp', 'impactWood_light_002'), .9), -9, .24)), .9, .35)
def _trick(r, j):
    return cut(mix((rate(trim(fsd(402204), -14), 1.4 * r), -3, 0), (rate(ken('jin', j), r), -1, .03), (rate(ken('dig', 'phaserUp6'), 1.3 * r), -13, 0)), .95, .4)
for _i, (_r, _j) in enumerate(((1., 'jingles_STEEL08'), (1.122, 'jingles_STEEL06'), (1.26, 'jingles_STEEL10')), 1):
    D[f'trick_{_i:02d}'] = ((lambda r, j: lambda: _trick(r, j))(_r, _j), False, .45, 'sfx', f'Combo level {_i}.', -15)
def glk(f): return trim(rate(trim(fsd(348917)), f / 2348.))
@one(.55)
def checkpoint(): return verb(cut(mix(*[(dec(glk(f), .45), -3, .09 * i) for i, f in enumerate((987.8, 1244.5, 1480, 1975.5))], (rate(ken('ui', 'confirmation_002'), 1), -8, 0), (dec(hp(trim(fsd(402204), -14), 1500), .3), -13, .1)), 1.3, .5), -14, .7, .4)
@one(.6)
def lose_nuts():
    s = trim(fsd(395824), -18); p = hp(fsd(363089, 2, 3.5), 600); r = fsd(434333, 11, 12.6); n = _nut(1975)
    return cut(mix((s, 0, 0), (env(p, [(0, .9), (.4, .5), (1.4, 0)]), -8, 0), (norm(r), -5, .12), (n, -8, 0), (rate(n, .84), -10, .09), (rate(n, 1.12), -12, .19), (rate(n, .75), -13, .33), (rate(n, 1.3), -16, .5), (ken('imp', 'impactMetal_light_002'), -6, .3)), 1.6, .6)
@one(.6)
def hurt(): return cut(mix((ken('imp', 'impactPunch_heavy_003'), 0, 0), (ken('imp', 'impactMetal_medium_003'), -4, 0), (rate(ken('dig', 'phaserDown3'), .8), -5, .01), (dec(hp(fsd(396240, 1.6, 2.4), 2000), .1), -8, .02)), .6, .25)
@one(.6)
def splash(): return cut(mix((trim(fsd(320330, 2.2, 5.9), -10), 0, 0), (rate(trim(fsd(9508), -20), .8), -3, 0), (dec(ken('sci', 'low_frequency_explosion_000', .1), .25), -5, 0)), 2.4, 1.2)
@one(.5)
def respawn():
    f = ken('sci', 'force_field_000')[::-1]; return verb(cut(mix((env(rate(f, [(0, 1), (.8, 2)]), [(0, .6), (.1, 1), (.5, 1)]), -5, 0), (rate(ken('dig', 'phaserUp3'), .9), -8, 0), *[(dec(glk(q), .3), -4, .3 + .07 * i) for i, q in enumerate((740, 987.8, 1480, 1975.5))]), 1.1, .4), -13, .6, .4)
def _beep(f, d):
    t = trim(fsd(413761)); y = rate(t, f / 277.); return cut(mix((sat(y, 3), 0, 0), (dec(glk(f * 2), .2), -5, 0), (dec(hp(rate(ken('dig', 'tone1'), 1), 300), .03), -14, 0)), d, d * .5)
@one(.5)
def count_beep(): return _beep(740, .28)
@one(.6)
def count_go(): return cut(mix((_beep(1480, .9), 0, 0), (_beep(987.8, .9), -5, 0), (_beep(1864.7, .9), -9, 0)), .9, .5)
@one(.75, notes='Short brass-style victory stinger.')
def goal_fanfare():
    y = trim(norm(mus('win').mean(1)), -22); return cut(mix((y, 0, 0), (hp(y, 2500), 3, 0)), 4.2, 1)
@one(.8, notes='Ignition, long roar, fade-out.')
def rocket_launch():
    j = fsd(276291, 3.5, 15); f = fsd(387924, .5, 19.5); e = fsd(430977); c = fsd(396240, 1.6, 4.4); d = 10.5; n = int(d * SR)
    k = lp(np.abs(lp(rng.standard_normal(n), 14)), 25); k = .45 + .55 * norm(k)
    y = mix((e, -3, 0), (trim(fsd(386380)), -8, 0), (env(level(rate(f, 1.3), 1, .5)[:n], [(0, .35), (1.2, 1), (7, .9), (d, .1)]), 0, 0),
            (env(level(rate(j, .95)[:n], 1.5, .4), [(0, .1), (2, .9), (6.5, 1), (d, .2)]), -1, 0), (env(hp(grains(c, d, .5), 900) * k, [(0, .2), (1.5, 1), (6, .6), (d, 0)]), -11, 0))
    return cut(sat(hp(y, 28) / 1.5, 1.6), d, 3)
@one(.25, 'sfx', tgt=-20)
def ui_move(): return cut(mix((ken('ui', 'select_001'), 0, 0), (dec(glk(1480), .03), -8, 0)), .1, .05)
@one(.35, 'sfx', tgt=-18)
def ui_select(): return cut(mix((ken('ui', 'confirmation_001'), 0, 0), (dec(glk(1975.5), .12), -10, .03)), .5, .2)

@one(.5, 'voice')
def chirp_happy(): return voice([(0, .1, 620, 820, 980, 'u', 'i'), (.12, .1, 780, 1000, 1180, 'u', 'i'), (.25, .2, 980, 1500, 1320, 'a', 'i')])
@one(.55, 'voice')
def chirp_wow(): return voice([(0, .62, 460, 1150, 520, 'u', 'a'), (.6, .16, 520, 470, 430, 'a', 'u')])
@one(.55, 'voice')
def chirp_ouch(): return voice([(0, .16, 1350, 1500, 1050, 'a', 'a'), (.17, .26, 1000, 700, 420, 'a', 'u')])
@one(.55, 'voice')
def chirp_go(): return voice([(0, .09, 700, 700, 740, 'e', 'e'), (.12, .34, 760, 1250, 1400, 'o', 'o')])
@one(.35, 'voice')
def chirp_idle_01(): return voice([(0, .12, 640, 760, 700, 'o', 'e'), (.2, .09, 700, 820, 900, 'u', 'i'), (.36, .22, 820, 700, 600, 'e', 'u')])
@one(.35, 'voice')
def chirp_idle_02(): return voice([(0, .28, 560, 620, 900, 'u', 'i'), (.36, .07, 1050, 1100, 1050, 'i', 'i'), (.46, .07, 1050, 1100, 1180, 'i', 'i')])
@one(.35, 'amb', 'Single two-tone call; vary playbackRate 0.9-1.1.', -17)
def gull_01(): g = cut(hp(fsd(331685, 3.62, 4.36), 900, 4), .74, .08); return verb(cut(g, .74, .08), -16, .9, .6, 5000)
@one(.35, 'amb', 'Longer descending laugh-call.', -17)
def gull_02(): return verb(cut(trim(hp(fsd(166703, 1.1, 3.4), 750, 4), -20), 2.2, .5), -16, .9, .6, 5000)

# ---------------------------------------------------------------- output
def lufs(path):
    e = subprocess.run(['ffmpeg', '-nostats', '-i', path, '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True).stderr
    mom = [float(l.split(' M:')[1].split()[0]) for l in e.splitlines() if ' M:' in l]; tail = e[e.rindex('Summary'):]
    g = lambda k: float(tail.split(k)[1].split()[0]); return g('I:'), max(mom or [-99]), g('Peak:')
def kpow(y):
    """Loudest 400 ms (or whole) K-weighted level in LUFS; works on very short one-shots."""
    y = y if y.ndim > 1 else y[:, None]; y = np.pad(y, ((0, max(0, int(.4 * SR) - len(y))), (0, 0)))
    b = signal.sosfilt([[1.53512485958697, -2.69169618940638, 1.19839281085285, 1, -1.69065929318241, .73248077421585], [1, -2, 1, 1, -1.99004745483398, .99007225036621]], y, axis=0)
    p = (b ** 2).sum(1); c = np.cumsum(np.concatenate([[0], p])); n = int(.4 * SR); w = (c[n:] - c[:-n]) / n; return -.691 + 10 * np.log10(w.max() + 1e-12), -.691 + 10 * np.log10(p.mean() + 1e-12)
def limit(y, c=db(-1.5)):
    """Look-ahead peak limiter (3 ms)."""
    m = np.abs(y) if y.ndim == 1 else np.abs(y).max(1)
    if m.max() <= c: return y
    from scipy.ndimage import minimum_filter1d, uniform_filter1d
    n = int(.003 * SR); g = uniform_filter1d(minimum_filter1d(np.minimum(1, c / (m + 1e-9)), 2 * n + 1), n); return y * (g if y.ndim == 1 else g[:, None])
def master(y, tgt, is_loop):
    y = y - y.mean(0) if is_loop else hp(np.pad(y, (0, 64)), 25)
    if not is_loop: y = trim(y); y[:22] *= np.linspace(0, 1, 22)
    k = kpow(y)[1 if is_loop else 0]; y = y * db(tgt - k)
    if is_loop:  # limiter must see the wrap too
        w = int(.05 * SR); return limit(np.concatenate([y[-w:], y, y[:w]]))[w:-w]
    return limit(y)
def save(name, y, br):
    p = OUT + name + '.mp3'; a = y if y.ndim > 1 else y[:, None]
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(SR), '-ac', str(a.shape[1]), '-i', '-', '-map_metadata', '-1', '-c:a', 'libmp3lame', '-b:a', f'{br}k', p], input=a.astype(np.float32).tobytes(), check=True); return p

def main():
    os.makedirs(OUT, exist_ok=True); global SRC
    SRC = json.load(open('tools/audio-sources.json'))
    mf = json.load(open(OUT + 'manifest.json')) if os.path.exists(OUT + 'manifest.json') else {}
    cr = json.load(open(RAW + 'credits.json')) if os.path.exists(RAW + 'credits.json') else {}
    for name in sys.argv[1:] or D:
        fn, lo, gain, group, notes, tgt, *br = D[name]; used.clear(); y = master(fn(), tgt, lo); L = len(y) / SR
        e = {'file': name + '.mp3', 'loop': lo}
        if lo: P = int(PAD * SR); y = np.concatenate([y[-P:], y, y[:P]]); e.update(loopStart=round(P / SR, 6), loopEnd=round(P / SR + L, 6))
        save(name, y, br[0] if lo else 128); e.update(gain=gain, group=group, duration=round(L, 3))
        if notes: e['notes'] = notes
        mf[name] = e; cr[name] = [list(u) for u in dict.fromkeys(used)]; print(name, round(L, 2), flush=True)
    mf = {k: mf[k] for k in D if k in mf}; json.dump(mf, open(OUT + 'manifest.json', 'w'), indent=1); json.dump(cr, open(RAW + 'credits.json', 'w'))
    credits(cr)

def credits(cr):
    def line(u):
        if u[0] == 'fsd': t, a, _ = SRC[u[1]]; return f'"{t}" by {a}, https://freesound.org/s/{u[1]}/'
        if u[0] == 'ken': _, t, url = KPACK[u[1]]; return f'Kenney "{t}" ({u[2]}.ogg), {url}'
        if u[0] == 'mus': i, n, t = MUS[u[1]]; return f'"{t}" by Komiku, https://archive.org/details/{i}'
        if u[0] == 'skid': return 'skid.ogg by Landeplage, in KenneyNL Starter-Kit-Racing, https://github.com/KenneyNL/Starter-Kit-Racing'
        return 'plus an original synthesised layer (tools/build_audio.py), no third-party rights'
    o = ['# Audio credits', '', 'Every third-party recording used is **CC0 1.0** (https://creativecommons.org/publicdomain/zero/1.0/). Attribution is not required; it is given as thanks. All files were edited (trimmed, layered, pitched, EQed, limited) by `tools/build-audio.sh`.', '',
         '## Where the files and licences came from', '',
         '- **Freesound clips**: downloaded from FSD50K, the dataset published by the Freesound team (https://zenodo.org/records/4060432), via the per-clip mirror https://huggingface.co/datasets/Fhrozen/FSD50k. The CC0 licence, title and author of each clip come from the official FSD50K metadata. The individual Freesound pages were not opened, because the site\'s robots.txt excludes this kind of client, so licences were checked in the dataset metadata only. FSD50K: E. Fonseca, X. Favory, J. Pons, F. Font, X. Serra.',
         '- **Kenney packs**: licence text checked in each pack or repository (CC0). Kenney.nl refused scripted access, so copies came from https://github.com/mge372585-png/kenney-audio-packs, https://github.com/Boyquotes/kenney-sci-fi-sounds-for-godot and https://archive.org/details/kenney_musicjingles.',
         '- **Komiku**: CC0 stated in the archive.org item metadata.', '', '## Per file', '', '| File | Sources | Licence |', '|---|---|---|']
    for n in D:
        if n in cr: o.append(f'| {n}.mp3 | ' + '<br>'.join(line(u).replace('|', '/') for u in cr[n]) + f' | {CC0} |')
    open('docs/credits-audio.md', 'w').write('\n'.join(o) + '\n')
if __name__ == '__main__': main()
