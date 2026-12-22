"""Objective checks on public/audio: uv run --with numpy --with scipy --with soundfile python tools/verify_audio.py"""
import json, sys, os, numpy as np; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_audio as B
m = json.load(open(B.OUT + 'manifest.json')); bad = 0; tot = 0
miss = set(B.D) ^ set(m); print('missing/extra:', miss or 'none')
print(f"{'name':15} {'dur':>6} {'LUFS-I':>6} {'Mmax':>6} {'effM':>6} {'TP':>5} {'onset':>6} {'gap':>5}  seam(step/p99.9 step, corr of wrap, rms step dB)")
for n, e in m.items():
    p = B.OUT + e['file']; tot += os.path.getsize(p); y = B.read(p); mono = y.mean(1); i, _, tp = B.lufs(p); M, _ = B.kpow(y); f = []
    fr = 441; r = np.sqrt((mono[:len(mono) // fr * fr].reshape(-1, fr) ** 2).mean(1)); q = r < 10 ** (-55 / 20); g = c = 0
    for v in q[:len(q) if e['loop'] else 0]: c = c + 1 if v else 0; g = max(g, c)
    a = np.abs(mono); on = np.argmax(a > a.max() * .05) / B.SR * 1000; s = ''
    if e['loop']:
        A, Z = int(round(e['loopStart'] * B.SR)), int(round(e['loopEnd'] * B.SR)); st = np.abs(np.diff(y, axis=0)).max(1); j = np.abs(y[Z - 1] - y[A]).max()
        w = 2000; u, v = mono[A - w:A + w], mono[Z - w:Z + w]; co = np.corrcoef(u, v)[0, 1]; W = 4410; rr = 20 * np.log10(np.sqrt((mono[Z - W:Z] ** 2).mean()) / np.sqrt((mono[A:A + W] ** 2).mean()))
        s = f'{j / np.percentile(st, 99.9):.2f} {co:.3f} {rr:+.1f}'; f += ['SEAM'] * int(j > np.percentile(st, 99.9) * 1.5 or co < .9) + ['SHORTPAD'] * int(len(y) < Z) + ['GAP'] * int(g > 30)
    else: f += ['LATE'] * int(on > 5)
    f += ['CLIP'] * int(tp > 0); bad += bool(f)
    print(f"{n:15} {e['duration']:6.2f} {i:6.1f} {M:6.1f} {M + 20 * np.log10(e['gain']):6.1f} {tp:5.1f} {'' if e['loop'] else f'{on:.1f}ms':>6} {g * 10:4d}ms {s} {' '.join(f)}")
print('total MB', round(tot / 1e6, 2), 'flagged', bad)
