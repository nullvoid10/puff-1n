# part of foliage.py (exec'd): meshes, export, previews. glTF space: Y up, +Z front.
CAPS = dict(ivy_patch=260, ivy_mound=380, vine_a=320, vine_b=320, vine_c=320, wisteria_a=240, wisteria_b=240, bush_a=420, bush_b=420, tree_a=1600, tree_b=1600, palmfern=220,
            grass_tuft=60, grass_flower_mix=90, poppy=180, poppy_bud=60, daisy=70, pinkflower=110, petal=4, leaf=4)
V3 = lambda *a: np.array(a, float)
def nz(v): return v / (np.linalg.norm(v) + 1e-9)
def uvc(cell, u, v): x, y, w, h = CELLS[cell]; return (x + u * w) / A, 1 - (y + (1 - v) * h) / A
HULLS = {}
def hull(cell, k):
    """k-gon hugging the cell's alpha, in cell uv"""
    if (cell, k) in HULLS: return HULLS[cell, k]
    a = load(TEX + 'foliage_color.webp')[..., 3]; x, y, w, h = CELLS[cell]; m = a[A - y - h:A - y, x:x + w] > .4; ys, xs = np.nonzero(m); P = []
    for r in np.unique(ys): q = xs[ys == r]; P += [(q.min(), r), (q.max() + 1, r), (q.min(), r + 1), (q.max() + 1, r + 1)]
    P = sorted(set((float(i) / w, float(j) / h) for i, j in P)); cr = lambda o, a, b: (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    def half(it):
        o = []
        for p in it:
            while len(o) > 1 and cr(o[-2], o[-1], p) <= 0: o.pop()
            o.append(p)
        return o[:-1]
    H = [np.array(p) for p in half(P) + half(P[::-1])]
    while len(H) > k:
        best = None; n = len(H)
        for i in range(n):                                  # drop edge i..i+1, extend neighbours to their intersection
            p0, p1, p2, p3 = H[i - 1], H[i], H[(i + 1) % n], H[(i + 2) % n]; d1 = p1 - p0; d2 = p2 - p3; den = d1[0] * d2[1] - d1[1] * d2[0]
            if abs(den) < 1e-9: continue
            t = ((p3 - p0)[0] * d2[1] - (p3 - p0)[1] * d2[0]) / den; q = p0 + d1 * t
            if t < 1 or not (-.002 <= q[0] <= 1.002 and -.002 <= q[1] <= 1.002): continue
            ar = abs((p2 - p1)[0] * (q - p1)[1] - (p2 - p1)[1] * (q - p1)[0])
            if best is None or ar < best[0]: best = (ar, i, q)
        if best is None:                                    # no legal merge: drop the vertex that cuts least
            i = min(range(n), key=lambda i: abs((H[i] - H[i - 1])[0] * (H[(i + 1) % n] - H[i - 1])[1] - (H[i] - H[i - 1])[1] * (H[(i + 1) % n] - H[i - 1])[0])); H.pop(i); continue
        _, i, q = best; j = (i + 1) % n; H[i] = q; H.pop(j)
    HULLS[cell, k] = np.array(H); return HULLS[cell, k]

class P:
    """piece builder; each vert: position, normal, uv, colour(ao, sway, phase, 1)"""
    def __init__(s, seed, lod): s.v = []; s.n = []; s.uv = []; s.c = []; s.f = []; s.lod = lod; s.rng = random.Random(seed)
    def add(s, p, n, uv, ao=1, sw=0, ph=0): s.v.append(np.array(p, float)); s.n.append(nz(np.array(n, float))); s.uv.append(uv); s.c.append((min(max(ao, 0), 1), min(max(sw, 0), 1), ph, 1)); return len(s.v) - 1
    def tri(s, a, b, c, fix=True):
        g = np.cross(s.v[b] - s.v[a], s.v[c] - s.v[a])
        if fix and g @ (s.n[a] + s.n[b] + s.n[c]) < 0: b, c = c, b
        s.f.append((a, b, c))
    def card(s, cell, c, face, up, size, shade, k=6, dome=.16, anchor=(.5, .5), flip=None, k1=4):
        """hull card. size = metres per cell height. shade(p, cardnormal, r01)->(normal, ao, sway)"""
        n = nz(np.array(face, float)); u = np.array(up, float); r = nz(np.cross(u, n)); u = np.cross(n, r); asp = CELLS[cell][2] / CELLS[cell][3]
        if flip if flip is not None else s.rng.random() < .5: r = -r
        H = hull(cell, k if s.lod == 0 else k1); ph = s.rng.random(); cen = H.mean(0); ids = []
        def vert(q, z):
            d = q - np.array(anchor); p = np.array(c) + r * d[0] * asp * size + u * d[1] * size + n * z * size; N, ao, sw = shade(p, n, 0); return s.add(p, N, uvc(cell, *q), ao, sw, ph)
        if s.lod == 0:
            m = vert(cen, dome); ids = [vert(q, -dome * .35) for q in H]
            for i in range(len(ids)): s.tri(m, ids[i], ids[(i + 1) % len(ids)])
        else:
            ids = [vert(q, 0) for q in H]
            for i in range(1, len(ids) - 1): s.tri(ids[0], ids[i], ids[i + 1])
    def ribbon(s, path, cell, side, nrm, width, v0, vlen, shade, fold=.0, u0=0., u1=1., ph=None, wrap=False, taper=lambda t: 1.):
        """strip along path. cell v runs from v0 downward by vlen in total (1 = cell height); wraps at the cell edge for tiling cells"""
        ph = s.rng.random() if ph is None else ph; n = len(path) - 1; prev = None
        us = (0., .5, 1.) if fold else (0., 1.)
        def row(i, v):
            t = i / n; sd = side(t) if callable(side) else side; nn = nrm(t) if callable(nrm) else nrm; out = []
            for a in us:
                b = (a - .5) * taper(t); p = path[i] + sd * b * width + nn * (abs(a - .5) * -2 + .5) * fold * width; N, ao, sw = shade(p, nn, t)
                out.append(s.add(p, nz(N + sd * (a - .5) * .9), uvc(cell, u0 + (u1 - u0) * (.5 + b), v), ao, sw, ph))
            return out
        for i in range(n):
            va = v0 - vlen * i / n; vb = v0 - vlen * (i + 1) / n
            if wrap: k = math.floor(vb + 1e-6); va -= k; vb -= k                       # segments never straddle the edge (caller aligns)
            A0 = row(i, va) if wrap or prev is None else prev; B0 = row(i + 1, vb); prev = B0
            for j in range(len(us) - 1): s.tri(A0[j], A0[j + 1], B0[j + 1]); s.tri(A0[j], B0[j + 1], B0[j])
    def tube(s, path, rad, sides, shade, cell='bark', vscale=.5):
        rows = []; v = 0.
        for i, p in enumerate(path):
            d = nz(path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]); a = nz(np.cross(d, V3(.31, .1, .95))); b = np.cross(d, a); row = []
            if i: v += 1
            for k in range(sides + 1):
                th = 2 * math.pi * k / sides; e = a * math.cos(th) + b * math.sin(th); N, ao, sw = shade(p + e * rad[i], e, i / (len(path) - 1)); uu = 1 - abs(1 - 2 * k / sides)
                row.append(s.add(p + e * rad[i], e, uvc(cell, .03 + .94 * uu, .02 + .96 * (v % 2 if v % 2 <= 1 else 2 - v % 2)), ao, sw, 0))
            rows.append(row)
        for r, q in zip(rows[:-1], rows[1:]):
            for k in range(sides): s.tri(r[k], r[k + 1], q[k + 1]); s.tri(r[k], q[k + 1], q[k])
    def disc(s, cell, c, n, rad, k, cup, ao=1, sw=1, ph=0, inner=.25, spin=0):
        """flower head: fan cupped by `cup`"""
        n = nz(n); a = nz(np.cross(n, V3(.2, .1, .97))); b = np.cross(n, a); m = s.add(c, n, uvc(cell, .5, .5), ao * .85, sw, ph); ids = []
        for i in range(k):
            t = 2 * math.pi * (i + .5) / k + spin; e = a * math.cos(t) + b * math.sin(t); q = 1 / math.cos(math.pi / k); uv = np.clip([.5 + .5 * q * math.cos(t), .5 + .5 * q * math.sin(t)], .01, .99)
            ids.append(s.add(c + e * rad * q + n * cup * rad, n * 1.0 + e * (.5 if cup <= 0 else -.35), uvc(cell, *uv), ao, sw, ph))
        for i in range(k): s.tri(m, ids[i], ids[(i + 1) % k])

def lerp(a, b, t): return a + (b - a) * t
S1 = lambda a, b, x: float(sstep(a, b, x))
def fib(n, seed=0):
    for i in range(n): y = 1 - 2 * (i + .5) / n; r = math.sqrt(1 - y * y); a = i * 2.39996 + seed; yield V3(r * math.cos(a), y, r * math.sin(a))
def jit(rng, a): return V3(rng.uniform(-a, a), rng.uniform(-a, a), rng.uniform(-a, a))

# ------------------------------------------------------------------ pieces
def ivy_patch(p):
    g = p.rng; N = 43; K = N if p.lod == 0 else 32
    def shade(q, n, _): h = q[1]; r = math.hypot(q[0], q[2]) / .8; return nz(V3(q[0] * .55, .9, q[2] * .55) + n * .45), .46 + .54 * S1(-.02, .24, h + .06 * r), .15 + .6 * S1(0, .35, h) 
    for i in range(K):
        f = (i + .5) / K; a = i * 2.39996; r = .60 * math.sqrt(f); c = V3(r * math.cos(a) * 1.06, 0, r * math.sin(a) * .9); h = .20 * (1 - f ** 1.4) + g.uniform(-.03, .05); c[1] = .055 + max(0, h)
        out = nz(V3(math.cos(a), 0, math.sin(a))); face = V3(0, 1, 0) + out * (.15 + .4 * f) + jit(g, .32)
        cell = 'ivy_c' if (f > .55 and i % 2) else ('ivy_a', 'ivy_b')[i % 2]
        p.card(cell, c, face, out + jit(g, .5), g.uniform(.44, .60) * (1.15 if p.lod else 1), shade, dome=-.10)
def ivy_mound(p):
    g = p.rng; N = 63; K = N if p.lod == 0 else 47
    def prof(t):                                            # arc from the top (z=-.75) over the edge and down
        if t < .5: return V3(0, .10 + .22 * math.sin(math.pi * min(t / .5, 1) * .8 + .2), -.75 + 1.7 * t), nz(V3(0, 1, .3 * t / .5))
        if t < .66: a = (t - .5) / .16 * math.pi / 2; return V3(0, -.02 + .2 * math.cos(a), .10 + .20 * math.sin(a)), nz(V3(0, math.cos(a), math.sin(a)))
        s = (t - .66) / .34; return V3(0, -.02 - .74 * s, .30 - .13 * s), nz(V3(0, .15, 1))
    def shade(q, n, _):
        d = nz(V3(q[0] * .35, .55 if q[2] < .15 else .25, .25 if q[2] < .1 else .9)); dep = S1(-.12, .22, q[1]) if q[2] < .1 else S1(.02, .36, q[2]); return nz(d + n * .5), .46 + .54 * dep, .1 + .75 * S1(-.1, -1., q[1]) + .2 * S1(.1, .4, q[1])
    for i in range(K):
        t = ((i * .61803) % 1); t = t * 1.25 if t < .4 else .5 + (t - .4) / .6 * .5; c, n = prof(t); w = 1.0 * (math.sqrt(max(0, 1 - ((t - .42) / .72) ** 2))); x = (((i * .7549) % 1) * 2 - 1) * w * .82; c[0] = x; c += n * g.uniform(-.06, .07); c[1] -= .10 * abs(x) * (t < .55)
        down = t > .58; cell = 'ivy_c' if down and i % 3 == 0 else ('ivy_a', 'ivy_b')[i % 2]; up = V3(x * .4, -1, .1) if down else V3(x, 0, .6 - 1.2 * (t < .2))
        p.card(cell, c, n + jit(g, .34) + V3(x * .35, 0, 0), up + jit(g, .45), g.uniform(.54, .72) * (1 - .1 * S1(.8, 1, t)) * (1.25 if p.lod else 1), shade, dome=-.11 if i % 3 else .10)
def vine(p, L, sides, ncards):
    g = p.rng; seg = .7; H = 2.8 
    def strand(x0, z0, ln, wd, cell, cross, v0, amp):
        n = max(2, round(ln / seg)); a0 = g.uniform(0, 6); tw = g.uniform(-.5, .5)
        if p.lod: n = max(1, round(n / 2)); n += n % 2 * 0
        sg = ln / n; pts = []
        for i in range(n + 1): t = i / n; y = -t * ln; k = min(1, t * 2.5); pts.append(V3(x0 + amp * k * math.sin(y * 1.1 + a0), y, z0 + amp * .7 * k * math.sin(y * .8 + a0 * 2) + .05))
        vl = n * (.25 if not p.lod else .5)
        for c in range(2 if cross and not p.lod else 1):
            sdir = lambda t, c=c: nz(V3(math.cos(tw * t * 2 + c * 1.45), 0, math.sin(tw * t * 2 + c * 1.45))); nd = lambda t, c=c: nz(np.cross(sdir(t), V3(0, 1, 0)) * (1 if c else 1))
            def sh(q, nn, t): f = nn if nn[2] > -.2 else -nn; return nz(f * .7 + V3(q[0] - x0, .25, .75)), lerp(.62, 1, S1(0, .25, t)) * (.8 if c else 1), (-q[1] / L) ** 1.2
            tp = lambda t: (1 - .55 * S1(.6, 1, t)) * (.3 if t == 0 else 1)
            p.ribbon(pts, cell, sdir, nd, wd, 1 - v0, vl, sh, .16 if c == 0 and not p.lod else 0, wrap=True, taper=tp)
        return pts
    paths = []
    for (x0, z0, ln, wd, cell, cross, v0) in sides: paths.append(strand(x0, z0, ln, wd, cell, cross, v0, .09))
    K = ncards if not p.lod else round(ncards * .6)
    for i in range(K):                                      # bushy clumps, denser at the top, one at every strand tip
        if i < len(paths): pt = paths[i][-1] + V3(0, -.03, 0); s = .56; up = V3(0, -1, 0); cell = 'ivy_c'
        else: q = g.choice(paths[:2] if L > 3.5 else paths); t = g.random() ** 1.45 * .94; k = t * (len(q) - 1); j = int(k); pt = lerp(q[j], q[min(j + 1, len(q) - 1)], k - j); s = lerp(.72, .46, t) * g.uniform(.85, 1.15); up = V3(g.uniform(-.5, .5), -1, 0); cell = g.choice(('ivy_a', 'ivy_b', 'ivy_c')) 
        out = nz(V3(g.uniform(-1, 1), g.uniform(-.1, .5), g.uniform(.25, 1))); pt = pt + out * .09
        pt[1] = min(pt[1], -s * g.uniform(.36, .72))
        def sh(q, n, _): return nz(n * .6 + V3(q[0] * .5, .3, .7)), .62 + .38 * S1(0, .28, q[2]), (max(0, -q[1]) / L) ** 1.2
        p.card(cell, pt, out, up, s, sh, k=6, dome=.17)
def vine_a(p): vine(p, 3, [(0, 0, 2.74, .62, 'vine_a', 1, 0), (.24, .03, 2.0, .56, 'vine_b', 0, .25), (-.24, .0, 1.4, .56, 'vine_a', 0, .5)], 30)
def vine_b(p): vine(p, 5, [(0, 0, 4.74, .66, 'vine_b', 1, 0), (.28, .04, 3.5, .60, 'vine_a', 0, .5), (-.27, .0, 2.1, .60, 'vine_b', 0, .25), (.05, .12, 1.4, .6, 'vine_a', 0, 0)], 36)
def vine_c(p): vine(p, 8, [(0, 0, 7.74, .70, 'vine_a', 1, 0), (.32, .03, 5.6, .64, 'vine_b', 0, .25), (-.30, .02, 3.6, .64, 'vine_a', 0, .5), (.06, .12, 2.1, .62, 'vine_b', 0, 0)], 31)

def raceme_geo(p, top, ln, cell, sw0, L, dirz):
    """two crossed tapered strips"""
    g = p.rng; asp = CELLS[cell][2] / CELLS[cell][3]; w = ln * asp; yaw = g.uniform(-.5, .5); lean = V3(g.uniform(-.10, .10), 0, g.uniform(-.02, .12)); ph = g.random(); n = (3 if cell != 'wist_c' else 1) if not p.lod else 1
    for c in range(2 if not p.lod else 1):
        sd = V3(math.cos(yaw + c * 1.5), 0, math.sin(yaw + c * 1.5)); nn = nz(np.cross(sd, V3(0, 1, 0))); nn = nn if nn[2] > 0 else -nn; pts = [top + V3(0, -1, 0) * ln * t + lean * ln * t * t for t in np.linspace(0, 1, n + 1)]
        def sh(q, m, t): return nz(m + V3(0, .15, .35)), lerp(.6, 1, S1(0, .5, t)), sw0 + (1 - sw0) * t
        p.ribbon(pts, cell, sd, nn, w, 1, 1, sh, 0, ph=ph, taper=(lambda t: lerp(1, .42, t ** 1.5)) if cell != 'wist_c' else lambda t: 1.)
def wisteria_a(p):
    g = p.rng; R = [(-.30, -.22, .06, .95), (-.02, -.30, .20, 1.25), (.30, -.20, .08, 1.0), (.14, -.12, .30, .85), (-.17, -.55, .16, 1.22), (.44, -.38, .0, .8), (-.46, -.14, .02, .72), (.12, -.75, .10, 1.02)]
    for i, (x, y, z, l) in enumerate(R[:8 if not p.lod else 7]): raceme_geo(p, V3(x, y, z), l, ('wist_a', 'wist_b')[i % 2], .3, 1.8, 1)
    leaves_w(p, 15 if not p.lod else 11, lambda t: V3(g.uniform(-.48, .48), -.10 - .28 * g.random() ** 1.5, g.uniform(-.02, .22)), 1.8)
    if p.lod == 0: p.tube([V3(-.4, -.08, 0), V3(0, -.03, .05), V3(.4, -.1, 0)], [.022, .03, .02], 3, lambda q, e, t: (e, .5, .1))
def leaves_w(p, n, pos, L):
    g = p.rng
    for i in range(n):
        c = pos(i / n); out = nz(V3(c[0] * 1.6 + g.uniform(-.5, .5), g.uniform(.0, .7), g.uniform(.4, 1)))
        def sh(q, m, _): return nz(m * .6 + V3(q[0] * .7, .45, .6)), .5 + .5 * S1(-.02, .34, q[2]), .12 + .8 * max(0, -q[1]) / L
        if i % 3 == 0: p.card('wleaf', c + V3(0, .02, .05), out, V3(nz(c)[0] * 1.2 + g.uniform(-.4, .4), -1, .1), .62, sh, k=6, dome=.07, anchor=(.5, .1))
        else: p.card(('ivy_b', 'tree_b')[i % 2], c, out, V3(g.uniform(-1, 1), -1, 0), g.uniform(.42, .56), sh, dome=.18)
def wisteria_b(p):
    g = p.rng; path = [V3(.10 * math.sin(t * 5), -2.05 * t, .03 + .05 * math.sin(t * 7)) for t in np.linspace(0, 1, 4 if not p.lod else 3)]
    p.ribbon(path, 'vine_b', V3(1, 0, 0), V3(0, 0, 1), .5, 1, .75 if not p.lod else 1., lambda q, m, t: (nz(m + V3(0, .3, 0)), .7 + .2 * t, .7 * t), .12 if not p.lod else 0, wrap=not p.lod)
    R = [(-.24, -.25, .10, 1.0), (.22, -.32, .13, 1.1), (.0, -.62, .20, 1.15), (.30, -.92, .06, 1.0), (-.27, -.95, .10, 1.1), (.08, -1.35, .16, 1.2), (-.20, -1.62, .08, 1.1), (.20, -1.72, .06, 1.05), (.0, -1.90, .08, 1.10)]
    for i, (x, y, z, l) in enumerate(R[:9 if not p.lod else 8]): raceme_geo(p, V3(x, y, z), l, ('wist_a', 'wist_b')[i % 2], .15 + .25 * -y, 3, 1)
    leaves_w(p, 17 if not p.lod else 12, lambda t: V3(g.uniform(-.32, .32), -.10 - 1.95 * t ** 1.25, g.uniform(.0, .2)), 3)

def canopy(p, blobs, n, cells, size, sway, ybase, lodkeep=.74, flat_=.9):
    """cards on the outer shell of overlapping blobs, normals from blob + whole canopy"""
    g = p.rng; C = sum(V3(*b[:3]) * b[3] ** 2 for b in blobs) / sum(b[3] ** 2 for b in blobs); top = max(b[1] + b[3] for b in blobs); bot = min(b[1] - b[3] for b in blobs); tot = sum(b[3] ** 2 for b in blobs); made = []
    cand = []
    for bi, (x, y, z, r) in enumerate(blobs):
        c = V3(x, y, z)
        for d in fib(max(8, int(6000 * r * r / tot)), bi):
            q = c + d * r * V3(1, flat_, 1)
            if d[1] < -.55 or q[1] < ybase: continue
            dep = min([(np.linalg.norm((q - V3(*b[:3])) / V3(1, flat_, 1)) / b[3]) for j, b in enumerate(blobs) if j != bi] or [9])
            if dep < .86: continue
            cand.append((q, d, bi))
    # farthest-point style thinning for an even shell
    K = n if p.lod == 0 else round(n * lodkeep); Q = np.array([c[0] for c in cand]); pick = [g.randrange(len(Q))]; D = np.linalg.norm(Q - Q[pick[0]], axis=1)
    while len(pick) < min(n, len(Q)): i = int(np.argmax(D)); pick.append(i); D = np.minimum(D, np.linalg.norm(Q - Q[i], axis=1))
    for j, i in enumerate(pick[:K]):
        q, d, bi = cand[i]; x, y, z, r = blobs[bi]; b = V3(x, y, z); fluff = j % 5 in (1, 3)
        s = size * lerp(.75, 1.05, r / max(b_[3] for b_ in blobs)) * g.uniform(.85, 1.15) * (1 if p.lod == 0 else 1.26)
        def sh(v, nn, _):
            e = (v - b) / r; o = np.linalg.norm(e); e = e / (o + 1e-6); w = nz((v - C) * V3(1, 1.2, 1)); hgt = (v[1] - bot) / (top - bot)
            ao = lerp(.36, 1, S1(.45, 1.0, o)) * lerp(.60, 1, S1(-.9, .45, e[1])) * lerp(.7, 1, S1(0, .55, hgt)); return nz(e * .75 + w * .35 + nn * .22 + V3(0, .12, 0)), ao, sway * (.35 + .65 * S1(.6, 1.15, o)) * (.4 + .6 * hgt)
        if fluff: face = nz(np.cross(d, jit(g, 1) + V3(0, .3, 0))) + d * .45; p.card(cells[j % len(cells)], b + (q - b) * 1.0, face, d, s * .95, sh, dome=-.14)
        else: p.card(cells[j % len(cells)], b + (q - b) * .93, d + jit(g, .42) + V3(0, .12, 0), jit(g, 1), s, sh, dome=-.24)
def bush_a(p): canopy(p, [(0, .62, 0, .72), (.58, .42, .22, .55), (-.56, .40, .12, .56), (.1, .42, .58, .54), (-.12, .45, -.56, .55), (.2, 1.0, -.05, .52)], 70, ('bush_a', 'tree_a', 'bush_b'), .92, .6, .06)
def bush_b(p): canopy(p, [(0, .50, 0, .62), (.68, .42, .05, .54), (-.66, .48, .1, .58), (.3, .78, .15, .52), (-.34, .84, -.12, .54), (.1, .38, .56, .46), (0, .40, -.53, .47)], 70, ('bush_b', 'tree_b', 'bush_b'), .86, .6, .06)
def smooth(path, rad, n):
    P0 = np.array(path); t = np.linspace(0, len(path) - 1, 41); X = np.stack([np.interp(t, range(len(path)), P0[:, i]) for i in range(3)] + [np.interp(t, range(len(path)), rad)], 1)
    for _ in range(30): X[1:-1] = X[1:-1] * .5 + .25 * (X[:-2] + X[2:])
    X[1:4, 3] = np.maximum(X[1:4, 3], X[0, 3] * np.array([.88, .80, .74])); X = X[np.linspace(0, 40, n).round().astype(int)]; return [x[:3] for x in X], [x[3] for x in X]
def tree(p, trunk, rad, blobs, ncards, size, cells, sides):
    L1 = p.lod; ts = lambda q, e, t: (e, lerp(.95, .45, S1(.35, 1, t)), .12 * t * t); path = [V3(*q) for q in trunk]; rad0 = rad
    if not L1: path, rad = smooth(path, rad, 8)
    if L1: path = [path[0], path[len(path) // 2], path[-1]]; rad = [rad[0], rad[len(rad) // 2], rad[-1]]
    p.tube(path, rad, sides if not L1 else 4, ts); T = [V3(*q) for q in trunk]
    for i, b in enumerate(blobs[:7 if not L1 else 3]):
        c = V3(*b[:3]); k = 1 + i % 2 if len(T) > 3 else 1; a = lerp(T[-2 - (i % 2)], T[-1], .4 if i % 3 else .8); m = lerp(a, c, .5) + V3(0, -.12 * np.linalg.norm(c - a), 0); r = rad[-1] * .95
        p.tube([a, m, c] if not L1 else [a, c], [r, r * .62, r * .25] if not L1 else [r, r * .3], 4 if not L1 else 3, lambda q, e, t: (e, lerp(.6, .3, t), .1 + .2 * t))
    canopy(p, blobs, ncards, cells, size, .8, 0, .67, .82)
def tree_a(p):
    tree(p, [(0, -.15, 0), (.10, .7, .03), (.32, 1.6, .05), (.42, 2.6, -.05), (.25, 3.6, -.08), (.12, 4.5, 0)], [.46, .30, .25, .22, .19, .15],
         [(.1, 6.4, 0, 1.75), (1.9, 5.35, .5, 1.45), (-1.75, 5.5, .35, 1.5), (.5, 5.2, 1.65, 1.35), (-.35, 5.3, -1.6, 1.4), (1.15, 4.3, -1.15, 1.05), (-1.95, 4.1, -.6, 1.0), (2.75, 4.35, -.2, .95), (-1.0, 4.35, 1.6, 1.0), (.9, 7.0, .5, 1.1)], 230, 1.58, ('tree_a', 'tree_b', 'tree_a'), 7)
def tree_b(p):                                             # taller, leaning, wind-shaped layered pads
    tree(p, [(0, -.15, 0), (-.15, 1.2, 0), (.05, 2.8, .08), (.55, 4.4, .1), (.85, 6.0, 0), (.8, 7.3, 0)], [.52, .34, .29, .25, .20, .15],
         [(1.0, 9.0, 0, 1.75), (2.6, 7.9, .4, 1.5), (-.7, 8.0, .4, 1.5), (1.1, 7.7, 1.6, 1.35), (.8, 7.8, -1.55, 1.4), (3.3, 6.5, -.5, 1.1), (-1.6, 6.3, -.3, 1.2), (-.6, 5.4, 1.1, .95), (2.0, 5.8, 1.3, .95), (1.6, 9.7, -.4, 1.1)], 230, 1.66, ('tree_b', 'tree_a', 'tree_b'), 7)

def palmfern(p):
    g = p.rng; N = 13 if not p.lod else 9
    for i in range(N):
        inner = i >= N * .62; a = i * 2.39996 + g.uniform(-.2, .2); d = V3(math.cos(a), 0, math.sin(a)); ln = g.uniform(1.15, 1.35) * (.88 if inner else 1); e0 = 1.32 if inner else g.uniform(.85, 1.1); n = 4 if not p.lod else 3; pts = [V3(0, .02, 0) + d * .05]; e = e0
        for j in range(n): t = (j + .5) / n; e = e0 - (1.25 if inner else 1.55) * t ** 1.3; pts.append(pts[-1] + (d * math.cos(e) + V3(0, math.sin(e), 0)) * ln / n)
        sd = nz(np.cross(d, V3(0, 1, 0)))
        def nd(t): e = e0 - 1.4 * t ** 1.3; return nz(-d * math.sin(e) + V3(0, math.cos(e), 0))
        p.ribbon(pts, 'fern', sd, nd, .40, 0, -1, lambda q, m, t: (nz(m + V3(0, .5, 0) + d * .35), lerp(.32, 1, S1(0, .5, t)), t ** 1.3), .20 if not p.lod else 0, taper=lambda t: 1.0 if t < .7 else 1 - .62 * (t - .7) / .3)
def gshade(w): return lambda q, m, t: (nz(V3(q[0] * .5, .85, q[2] * .5) + m * .35), lerp(.32, 1, S1(0, .75, t)), t ** 1.5 * w)
def tuft_cards(p, n, H, r, segs=2):
    g = p.rng
    for i in range(n):
        a = math.pi * i / n + g.uniform(-.2, .2); sd = V3(math.cos(a), 0, math.sin(a)); nn = V3(-sd[2], 0, sd[0]); off = nn * r * (.5 if i % 2 else -.5) * .7; h = H * g.uniform(.86, 1.0); bend = nn * (.16 if i % 2 else -.16) * h
        pts = [off + V3(0, h * t, 0) + bend * t * t for t in np.linspace(0, 1, segs + 1)]; p.ribbon(pts, 'tuft', sd, nn, .62, 0, -1, gshade(1), 0, taper=lambda t: 1 if t else .72)
def blades(p, n, H, r, w=.034):
    g = p.rng
    for i in range(n):
        a = i * 2.39996 + g.uniform(-.3, .3); d = V3(math.cos(a), 0, math.sin(a)); b = d * r * g.uniform(.15, .8); h = H * g.uniform(.7, 1.05); ln = g.uniform(.25, .55) * h; sd = nz(np.cross(d, V3(0, 1, 0)) + d * g.uniform(-.6, .6)); cell = f'blade{i % 3}'; ph = g.random(); ids = []
        for t, k in ((0, .8), (.5, 1), (1, 0)):
            q = b + V3(0, h * (t - .12 * t * t), 0) + d * ln * t ** 1.8; N, ao, sw = gshade(1)(q, V3(0, 1, 0), t)
            for sg in ((-1, 1) if k else (0,)): ids.append(p.add(q + sd * sg * w * k * .5, nz(N + sd * sg * .3), uvc(cell, .5 + sg * .5 * k, t), ao, sw, ph))
        p.tri(ids[0], ids[1], ids[3]); p.tri(ids[0], ids[3], ids[2]); p.tri(ids[2], ids[3], ids[4])
def grass_tuft(p):
    if p.lod: tuft_cards(p, 4, .72, .24, 2)
    else: tuft_cards(p, 6, .72, .26, 2); blades(p, 12, .66, .26)
def bloom(p, cell, base, tip, face, rad, k, cup, w=.012, bend=.014):
    ph = p.rng.random(); H = max(tip[1], .1); st = lambda q, m, t: (nz(m + V3(0, .5, 0)), lerp(.4, .95, t), (q[1] / H) ** 1.4 * .9)
    mid = lerp(base, tip, .5) + V3(bend, 0, -bend * .5); pts = [base, mid, tip] if p.lod == 0 else [base, tip]
    p.ribbon(pts, 'stem', V3(.8, 0, .6), V3(-.6, 0, .8), w, 0, -1, st, 0, .1, .9, ph=ph)
    if p.lod == 0: p.disc(cell, tip, face, rad, k, cup, 1, .9, ph, spin=p.rng.random())
    else:
        n = nz(face); a = nz(np.cross(n, V3(.2, .1, .97))); b = np.cross(n, a); ids = [p.add(tip + a * x * rad + b * y * rad, n, uvc(cell, .5 + .5 * x, .5 + .5 * y), 1, .9, ph) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]; p.tri(*ids[:3]); p.tri(ids[0], ids[2], ids[3])
def grass_flower_mix(p):
    g = p.rng
    if p.lod: tuft_cards(p, 3, .52, .22, 2)
    else: tuft_cards(p, 5, .54, .24, 2); blades(p, 5, .5, .24)
    F = [('daisy', -.14, .50, .10, .062), ('butter', .15, .46, .05, .05), ('daisy2', .05, .58, -.10, .066), ('butter', -.05, .40, .18, .046), ('daisy', .22, .38, -.12, .056)]
    for i, (c, x, y, z, r) in enumerate(F[:5 if not p.lod else 3]): bloom(p, c, V3(x * .3, 0, z * .3), V3(x, y, z), V3(x * 1.2, .75, z + .5), r, 7, .12)
def daisy(p):
    F = [('daisy2', 0, .34, .02, .062), ('daisy', -.10, .27, .06, .054), ('daisy2', .11, .24, -.03, .050), ('daisy', .03, .19, .12, .045)]
    for c, x, y, z, r in (F if not p.lod else F[:4]): bloom(p, c, V3(x * .25, 0, z * .25), V3(x, y, z), V3(x * 2, .7, z + .45), r, 8, .14)
    lowleaves(p, 5 if not p.lod else 3, .18, 'poppyleaf')
def lowleaves(p, n, ln, cell, y=.0):
    g = p.rng
    for i in range(n):
        a = i * 2.39996 + .5; d = V3(math.cos(a), 0, math.sin(a)); l = ln * g.uniform(.8, 1.15); sd = nz(np.cross(d, V3(0, 1, 0))); q = V3(0, y, 0)
        pts = [q, q + d * l * .5 + V3(0, l * .42, 0), q + d * l + V3(0, l * .38, 0)] if not p.lod else [q, q + d * l + V3(0, l * .5, 0)]
        p.ribbon(pts, cell, sd, nz(V3(0, 1, 0) - d * .3), l * .66, 0, -1, lambda z, m, t: (nz(m + V3(0, .4, 0) + d * .3), lerp(.35, .95, t), .25 * t), 0)
def pinkflower(p):
    F = [(0, .30, .02, .075), (-.15, .25, .09, .07), (.16, .23, .06, .072), (.05, .20, .19, .066), (-.08, .24, -.14, .068), (.17, .17, -.13, .06)]
    for i, (x, y, z, r) in enumerate(F[:6 if not p.lod else 5]): bloom(p, 'pink', V3(x * .4, 0, z * .4), V3(x, y, z), V3(x * 2.2, .8, z * 1.6 + .3), r, 6, .22, .010, .02)
    g = p.rng
    def sh(q, m, _): return nz(V3(q[0], .5, q[2]) + m * .3), .6 + .4 * S1(0, .12, q[1]), .3 * S1(0, .2, q[1])
    for i in range(6 if not p.lod else 4): a = i * 2.4; d = V3(math.cos(a), 0, math.sin(a)); p.card('bush_b', d * .10 + V3(0, .07, 0), V3(0, .9, .25) + d * .5, d, .27, sh, k=6, dome=.15)
def petal_geo(p, base, az, R, H, wid, open_, ph, rows=3, cols=3, sw=1.):
    """cupped petal: rises then flares, wraps round the axis, crimped lip"""
    d = V3(math.cos(az), 0, math.sin(az)); sd = V3(-d[2], 0, d[0]); g = p.rng; f1 = g.uniform(0, 6); grid = []
    for j in range(rows + 1):
        t = j / rows; hw = .36 + .64 * math.sin(min(t / .72, 1) * math.pi / 2); r = R * (.06 + .94 * t ** (.75 if open_ > .5 else 1.05)); y = H * (t ** 1.25) - open_ * H * .55 * max(0, t - .6) ** 1.5 * 3; row = []
        for i in range(cols + 1):
            s = i / cols * 2 - 1; ang = s * wid * (1.38 - .38 * min(1, t * 1.5)); cup = 1 - .10 * s * s; rr = r * cup; crimp = .085 * R * math.sin(s * 4.2 + f1) * t ** 2
            q = base + d * rr * math.cos(ang) + sd * rr * math.sin(ang) * 1.05 + V3(0, y + crimp + .10 * H * s * s * t, 0); row.append((q, .5 + .5 * s * hw, t))
        grid.append(row)
    ids = []
    for j in range(rows + 1):
        r = []
        for i in range(cols + 1):
            q, u, t = grid[j][i]; a = grid[min(j + 1, rows)][i][0] - grid[max(j - 1, 0)][i][0]; b = grid[max(j, 1)][min(i + 1, cols)][0] - grid[max(j, 1)][max(i - 1, 0)][0]; n = nz(np.cross(b, a)); n = n if n[1] > 0 or n @ d < 0 else -n
            r.append(p.add(q, n, uvc('petal', u, .015 + .97 * t), lerp(.45, 1, S1(0, .6, t)), sw, ph))
        ids.append(r)
    for j in range(rows):
        for i in range(cols): a, b, c, d_ = ids[j][i], ids[j][i + 1], ids[j + 1][i + 1], ids[j + 1][i]; p.tri(a, b, c); p.tri(a, c, d_)
def poppy(p):
    top = V3(.035, .53, .05); ax = nz(V3(.10, 1, .42)); ph = .37                      # bloom leans to +Z
    pts = [V3(0, 0, 0), V3(-.012, .2, -.005), V3(-.002, .38, .0), top] if not p.lod else [V3(0, 0, 0), top]
    st = lambda q, e, t: (e, lerp(.4, .9, t), t ** 1.4 * .95)
    if not p.lod: p.tube(pts, [.0075, .006, .0055, .006], 3, st, 'stem')
    else: p.ribbon(pts, 'stem', V3(1, 0, 0), V3(0, 0, 1), .014, 0, -1, lambda q, m, t: (m, lerp(.4, .9, t), t ** 1.4 * .95), 0, .1, .9, ph=ph)
    b0 = len(p.v); O = V3(0, 0, 0); R = .135
    if not p.lod:
        for i in range(3): petal_geo(p, O, i * 2.0944 + .5, R * 1.12, .085, 1.12, .62, ph, 3, 4)
        for i in range(2): petal_geo(p, O + V3(0, .006, 0), i * math.pi + 1.57, R * .98, .105, 1.10, .42, ph, 3, 4)
        p.disc('centre', V3(0, .030, 0), V3(0, 1, 0), .034, 6, -.25, .85, 1, ph)
    else:
        for i in range(4): petal_geo(p, O + V3(0, .004 * i, 0), i * math.pi / 2 + .3, R, .09, 1.0, .6, ph, 1, 2)
        ids = [p.add(V3(.034 * x, .035, .034 * z), V3(0, 1, 0), uvc('centre', .5 + .5 * x, .5 + .5 * z), .9, 1, ph) for x, z in ((-1, -1), (1, -1), (1, 1), (-1, 1))]; p.tri(*ids[:3]); p.tri(ids[0], ids[2], ids[3])
    r = nz(np.cross(ax, V3(0, 0, 1))); M = np.stack([r, ax, np.cross(r, ax)], 1)
    for i in range(b0, len(p.v)): p.v[i] = top + M @ p.v[i]; p.n[i] = M @ p.n[i]
    lowleaves(p, 6 if not p.lod else 4, .24, 'poppyleaf')
def poppy_bud(p):
    ph = .6; pts = [V3(0, 0, 0), V3(.0, .22, 0), V3(.015, .40, .01), V3(.055, .455, .03), V3(.085, .42, .045)] if not p.lod else [V3(0, 0, 0), V3(.02, .42, .01), V3(.085, .42, .045)]
    p.ribbon(pts, 'stem', V3(.45, 0, -.9), V3(.9, 0, .45), .013, 0, -1, lambda q, m, t: (m, lerp(.4, .95, t), t ** 1.4), 0, .1, .9, ph=ph)
    if not p.lod: p.ribbon(pts, 'stem', V3(.9, 0, .45), V3(-.45, 0, .9), .013, 0, -1, lambda q, m, t: (m, lerp(.4, .95, t), t ** 1.4), 0, .1, .9, ph=ph)
    top = pts[-1] + V3(0, .02, 0)
    for k in range(3 if not p.lod else 1):
        a = k * math.pi / 3; sd = V3(math.cos(a), 0, math.sin(a)); nn = V3(-sd[2], 0, sd[0]); p.ribbon([top + V3(.02 * t, -.085 * t, .01 * t) for t in np.linspace(0, 1, 3 if not p.lod else 2)], 'bud', sd, nn, .075, 0, -1, lambda q, m, t: (nz(m + V3(0, .3, .5)), .8 + .2 * t, 1), 0, ph=ph)
    lowleaves(p, 5 if not p.lod else 2, .21, 'poppyleaf')
def quad4(p, cell, H, prof, bend):
    ids = [p.add(V3((u - .5) * H * CELLS[cell][2] / CELLS[cell][3], v * H - H / 2, bend * H * ((2 * v - 1) ** 2 - .5)), V3((u - .5) * .6, .1 * (2 * v - 1), 1), uvc(cell, u, v), 1, 1, 0) for u, v in prof]
    for t in ((0, 1, 2), (0, 2, 3), (3, 2, 4), (3, 4, 5)): p.tri(*[ids[i] for i in t])
def petal(p): quad4(p, 'petal', .09, [(.30, .01), (.70, .01), (1, .62), (0, .62), (.86, .99), (.14, .99)], .18)
def leaf(p): quad4(p, 'leaf', .16, [(.22, .02), (.78, .02), (1, .48), (0, .48), (.62, .99), (.38, .99)], .12)
def lod1_quad(p, cell, H, prof):
    ids = [p.add(V3((u - .5) * H, v * H - H / 2, 0), V3(0, 0, 1), uvc(cell, u, v), 1, 1, 0) for u, v in prof]; p.tri(ids[0], ids[1], ids[2]); p.tri(ids[0], ids[2], ids[3])

ORDER = [ivy_patch, ivy_mound, vine_a, vine_b, vine_c, wisteria_a, wisteria_b, bush_a, bush_b, tree_a, tree_b, palmfern, grass_tuft, grass_flower_mix, poppy, poppy_bud, daisy, pinkflower, petal, leaf]
B2G = lambda v: np.stack([v[:, 0], -v[:, 2], v[:, 1]], 1)            # glTF -> Blender
def build_meshes():
    bpy.ops.wm.read_factory_settings(use_empty=True); mat = bpy.data.materials.new('foliage'); mat.use_backface_culling = False; print(f"{'piece':18}{'LOD0':>6}{'LOD1':>6}  size (x,y,z)")
    for si, fn in enumerate(ORDER):
        rep = []
        for lod in (0, 1):
            p = P(100 + si * 7, lod)
            if lod and fn in (petal, leaf): lod1_quad(p, fn.__name__, .09 if fn is petal else .16, [(0, .01), (1, .01), (1, .99), (0, .99)])
            else: fn(p)
            name = fn.__name__ + ('_lod1' if lod else ''); me = bpy.data.meshes.new(name); v = B2G(np.array(p.v)); n = B2G(np.array(p.n)); me.from_pydata(v.tolist(), [], p.f); assert len(me.polygons) == len(p.f)
            li = np.empty(len(me.loops), int); me.loops.foreach_get('vertex_index', li); uv = me.uv_layers.new(name='UVMap'); uv.data.foreach_set('uv', np.array(p.uv, np.float32)[li].ravel())
            ca = me.color_attributes.new('Color', 'FLOAT_COLOR', 'POINT'); ca.data.foreach_set('color', np.array(p.c, np.float32).ravel()); me.color_attributes.active_color = ca; me.color_attributes.render_color_index = 0
            me.shade_smooth(); me.normals_split_custom_set_from_vertices(n.tolist()); me.materials.append(mat); ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob); rep.append(len(p.f))
            if lod == 0: bb = np.ptp(np.array(p.v), axis=0); lo = np.array(p.v).min(0); hi = np.array(p.v).max(0)
        print(f"{fn.__name__:18}{rep[0]:6}{rep[1]:6}  {bb.round(2)} y[{lo[1]:.2f},{hi[1]:.2f}]", '' if rep[0] <= CAPS[fn.__name__] else 'OVER CAP')
    os.makedirs(os.path.dirname(GLB), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=GLB, export_format='GLB', export_yup=True, export_normals=True, export_texcoords=True, export_vertex_color='ACTIVE', export_all_vertex_colors=False, export_active_vertex_color_when_no_material=True, export_animations=False, export_cameras=False, export_lights=False)
    check_glb()
def check_glb():
    import json, struct
    b = open(GLB, 'rb').read(); n = struct.unpack('<I', b[12:16])[0]; j = json.loads(b[20:20 + n]); bin_ = b[28 + n:]; T = {5126: np.float32, 5123: np.uint16, 5121: np.uint8}; C = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}
    def acc(i): a = j['accessors'][i]; bv = j['bufferViews'][a['bufferView']]; d = np.frombuffer(bin_, T[a['componentType']], a['count'] * C[a['type']], bv.get('byteOffset', 0) + a.get('byteOffset', 0)).reshape(-1, C[a['type']]); return d / (np.iinfo(d.dtype).max if a.get('normalized') else 1), a
    print('GLB', len(b) // 1024, 'KB; nodes', len(j['nodes']), 'materials', [m['name'] for m in j['materials']], 'transforms', any('rotation' in q or 'scale' in q or 'translation' in q for q in j['nodes']))
    for nd in j['nodes']:
        pr = j['meshes'][nd['mesh']]['primitives']; at = pr[0]['attributes']
        if nd['name'] in ('ivy_patch', 'tree_a', 'poppy'):
            c, a = acc(at['COLOR_0']); N, _ = acc(at['NORMAL']); print(' ', nd['name'], sorted(at), 'COLOR_0', a['type'], a['componentType'], 'min', c.min(0).round(2), 'max', c.max(0).round(2), 'meanN', N.mean(0).round(2))
        assert 'COLOR_0' in at and 'NORMAL' in at and len(pr) == 1

# ------------------------------------------------------------------ previews (always from the re-imported GLB)
SUN = nz(V3(.62, .62, -.80))          # glTF: ahead-right, elev ~32 deg, camera looks to -Z => backlit
def pmat():
    m = bpy.data.materials.new('pv'); m.use_nodes = True; nt = m.node_tree; N = nt.nodes; lk = nt.links.new; N.clear(); g = lambda t: N.new('ShaderNode' + t)
    def tex(n, cs): t = g('TexImage'); t.image = bpy.data.images.load(TEX + n + '.webp', check_existing=True); t.image.colorspace_settings.name = cs; t.image.alpha_mode = 'CHANNEL_PACKED'; return t
    c = tex('foliage_color', 'sRGB'); nn = tex('foliage_normal', 'Non-Color'); d = tex('foliage_rough_trans', 'Non-Color'); vc = g('VertexColor'); vc.layer_name = VC; sp = g('SeparateColor'); lk(vc.outputs[0], sp.inputs[0])
    sd = g('SeparateColor'); lk(d.outputs[0], sd.inputs[0]); nm = g('NormalMap'); lk(nn.outputs[0], nm.inputs[1]); nm.inputs[0].default_value = .8
    oi = g('ObjectInfo'); mr = g('MapRange'); lk(oi.outputs['Random'], mr.inputs[0]); mr.inputs[3].default_value = .85; mr.inputs[4].default_value = 1.18; ml = g('Math'); ml.operation = 'MULTIPLY'; lk(sp.outputs[0], ml.inputs[0]); lk(mr.outputs[0], ml.inputs[1])
    mu = g('VectorMath'); mu.operation = 'SCALE'; lk(c.outputs[0], mu.inputs[0]); lk(ml.outputs[0], mu.inputs['Scale'])
    pr = g('BsdfPrincipled'); lk(mu.outputs[0], pr.inputs['Base Color']); lk(sd.outputs[0], pr.inputs['Roughness']); lk(nm.outputs[0], pr.inputs['Normal']); pr.inputs['Specular IOR Level'].default_value = .0
    tl = g('BsdfTranslucent'); hs = g('VectorMath'); hs.operation = 'MULTIPLY'; lk(mu.outputs[0], hs.inputs[0]); hs.inputs[1].default_value = (1.5, 1.35, .8); lk(hs.outputs[0], tl.inputs[0]); lk(nm.outputs[0], tl.inputs[1])
    mt = g('Math'); mt.operation = 'MULTIPLY'; lk(sd.outputs[1], mt.inputs[0]); mt.inputs[1].default_value = .7; m1 = g('MixShader'); lk(mt.outputs[0], m1.inputs[0]); lk(pr.outputs[0], m1.inputs[1]); lk(tl.outputs[0], m1.inputs[2])
    th = g('Math'); th.operation = 'GREATER_THAN'; th.inputs[1].default_value = .5; lk(c.outputs[1], th.inputs[0]); m2 = g('MixShader'); lk(th.outputs[0], m2.inputs[0]); lk(g('BsdfTransparent').outputs[0], m2.inputs[1]); lk(m1.outputs[0], m2.inputs[2]); o = g('OutputMaterial'); lk(m2.outputs[0], o.inputs[0]); return m
VC = 'Color'
def scene_setup(w, h, spp, sunv=None, sky=((.03, .16, .80), (.35, .62, 1.0)), strength=1.8, sun=11):
    global VC
    bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=GLB); L = {o.name: o.data for o in bpy.data.objects if o.type == 'MESH'}
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)
    VC = L['ivy_patch'].color_attributes[0].name; m = pmat()
    for me in L.values(): me.materials.clear(); me.materials.append(m)
    sc = bpy.context.scene; setup_cycles(sc, spp); sc.cycles.use_denoising = True; sc.cycles.transparent_max_bounces = 32; sc.render.resolution_x = w; sc.render.resolution_y = h; sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Punchy'; sc.view_settings.exposure = .75
    s = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN')); s.data.energy = sun; s.data.color = (1, .90, .74); s.data.angle = .02; d = B2G((SUN if sunv is None else sunv)[None])[0]; s.rotation_euler = Vector(d).to_track_quat('Z', 'Y').to_euler(); sc.collection.objects.link(s)
    wd = bpy.data.worlds.new('w'); sc.world = wd; wd.use_nodes = True; N = wd.node_tree.nodes; lk = wd.node_tree.links.new; tc = N.new('ShaderNodeTexCoord'); sx = N.new('ShaderNodeSeparateXYZ'); lk(tc.outputs['Generated'], sx.inputs[0]); cr = N.new('ShaderNodeValToRGB'); lk(sx.outputs[2], cr.inputs[0])
    cr.color_ramp.elements[0].color = (*sky[1], 1); cr.color_ramp.elements[1].color = (*sky[0], 1); cr.color_ramp.elements[1].position = .5; lk(cr.outputs[0], N['Background'].inputs[0]); N['Background'].inputs[1].default_value = strength
    return sc, L
def inst(me, pos, yaw=0, s=1., M=None):
    o = bpy.data.objects.new(me.name, me); bpy.context.scene.collection.objects.link(o); from mathutils import Matrix
    R = np.eye(3) if M is None else M; c, q = math.cos(yaw), math.sin(yaw); Y = np.array([[c, 0, q], [0, 1, 0], [-q, 0, c]]); X = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float)
    Q = X @ (R @ Y) @ X.T * s; T = X @ np.array(pos, float); m4 = np.eye(4); m4[:3, :3] = Q; m4[:3, 3] = T; o.matrix_world = Matrix(m4.tolist()); return o
def camera(pos, tgt, lens=35, ortho=None):
    sc = bpy.context.scene; cam = bpy.data.objects.new('c', bpy.data.cameras.new('c')); sc.collection.objects.link(cam); sc.camera = cam; p, t = [Vector(B2G(np.array([q], float))[0]) for q in (pos, tgt)]; cam.location = p; cam.rotation_euler = (t - p).to_track_quat('-Z', 'Y').to_euler(); cam.data.lens = lens; cam.data.clip_end = 2000
    if ortho: cam.data.type = 'ORTHO'; cam.data.ortho_scale = ortho
    return cam
def plain(name, col, rough=.8, noise=None):
    m = bpy.data.materials.new(name); m.use_nodes = True; N = m.node_tree.nodes; b = N['Principled BSDF']; b.inputs['Base Color'].default_value = (*col, 1); b.inputs['Roughness'].default_value = rough
    if noise:
        lk = m.node_tree.links.new; n = N.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value = noise[0]; n.inputs['Detail'].default_value = 10; tc = N.new('ShaderNodeTexCoord'); lk(tc.outputs['Object'], n.inputs[0]); cr = N.new('ShaderNodeValToRGB'); lk(n.outputs[0], cr.inputs[0]); cr.color_ramp.elements[0].position = noise[2]; cr.color_ramp.elements[1].position = noise[3]; cr.color_ramp.elements[0].color = (*noise[1], 1); cr.color_ramp.elements[1].color = (*col, 1); lk(cr.outputs[0], b.inputs['Base Color'])
    return m
def grid(w, d, n, f, mat, off=(0, 0)):
    xs = np.linspace(-w / 2, w / 2, n) + off[0]; zs = np.linspace(-d / 2, d / 2, n) + off[1]; v = np.array([(x, f(x, z), z) for z in zs for x in xs]); F = [(j * n + i, j * n + i + 1, j * n + n + i + 1, j * n + n + i) for j in range(n - 1) for i in range(n - 1)]
    me = bpy.data.meshes.new('g'); me.from_pydata(B2G(v).tolist(), [], F); me.materials.append(mat); me.shade_smooth(); o = bpy.data.objects.new('g', me); bpy.context.scene.collection.objects.link(o); return o
def box(c, s, mat, rotz=0):
    v = np.array([(x, y, z) for x in (-.5, .5) for y in (-.5, .5) for z in (-.5, .5)]) * np.array(s); ca, sa = math.cos(rotz), math.sin(rotz); v = v @ np.array([[ca, sa, 0], [-sa, ca, 0], [0, 0, 1]]) + np.array(c)
    me = bpy.data.meshes.new('b'); me.from_pydata(B2G(v).tolist(), [], [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]); me.materials.append(mat); o = bpy.data.objects.new('b', me); bpy.context.scene.collection.objects.link(o)
    bv = o.modifiers.new('b', 'BEVEL'); bv.width = .04; bv.segments = 3; return o
def shot(name): bpy.context.scene.render.filepath = SHOTS + name + '.png'; render(); print('shot', name, flush=True)
def label(t, x, y, s, mat): c = bpy.data.curves.new('t', 'FONT'); c.body = t; c.size = s; c.align_x = 'CENTER'; c.materials.append(mat); o = bpy.data.objects.new('t', c); o.location = (x, -2, y); o.rotation_euler = (math.pi / 2, 0, 0); bpy.context.scene.collection.objects.link(o)
def preview():
    names = [f.__name__ for f in ORDER]
    for lod in ('', '_lod1'):
        sc, L = scene_setup(2000, 1400, 48, nz(V3(.6, .75, .55)), ((.32, .42, .55), (.45, .52, .6)), .9, 5); dark = plain('t', (.02, .02, .02)); box((0, 0, -6), (60, 60, .1), plain('bg', (.30, .33, .36)))
        for i, n in enumerate(names):
            me = L[n + lod]; co = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3); lo, hi = co.min(0), co.max(0); ext = max(hi[0] - lo[0], (hi[2] - lo[2]), .01); s = 1.72 / ext; cx = (i % 5 - 2) * 2.1; cy = (1.5 - i // 5) * 2.1; c = (lo + hi) / 2
            o = inst(me, (cx - c[0] * s, cy + .06 - c[2] * s, 0), 0, s)
            if n in ('ivy_patch', 'grass_tuft', 'grass_flower_mix', 'poppy', 'daisy', 'pinkflower', 'palmfern', 'poppy_bud', 'bush_a', 'bush_b', 'ivy_mound'):
                bpy.data.objects.remove(o); a = .95 if n == 'ivy_patch' else .35; M = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]]); cg = M @ np.array([c[0], c[2], -c[1]]); inst(me, (cx - cg[0] * s, cy + .06 - cg[1] * s, 0), 0, s, M)
            label(f'{n}{lod}  {len(me.polygons)} tris  {ext:.2f} m', cx, cy - 1.0, .085, dark)
        camera((0, 0, 20), (0, 0, 0), ortho=12.4); shot('sheet' + (lod or '_lod0'))
def closeups():
    sc, L = scene_setup(1800, 1100, 96); G = plain('g', (.10, .20, .03)); grid(60, 60, 2, lambda x, z: 0, G); inst(L['tree_a'], (-5, 0, -2)); inst(L['tree_b'], (3, 0, -6)); inst(L['bush_a'], (-1, 0, 2)); inst(L['bush_b'], (2.4, 0, 2.5), 1); inst(L['palmfern'], (5, 0, 3))
    inst(L['tree_a_lod1'], (10, 0, -2)); camera((2, 2.2, 15), (2, 4.2, 0), 30); shot('trees')
def hero():
    sc, L = scene_setup(1500, 1000, 128); grid(30, 30, 2, lambda x, z: 0, plain('gnd', (.10, .17, .03))); g = random.Random(2)
    for i in range(700): x, z = g.uniform(-3, 3), g.uniform(-5, .75); k = 'grass_tuft' if g.random() < .8 else 'grass_flower_mix'; inst(L[k], (x, -.02, z), g.uniform(0, 6), g.uniform(.6, .9))
    for k, x, z, s, a in (('poppy', -.28, .75, 1.2, .3), ('poppy', .22, .62, 1.1, -.5), ('poppy_bud', -.02, .72, 1.25, .8), ('daisy', .52, .78, 1.3, 0), ('pinkflower', -.68, .72, 1.5, 0), ('poppy', .75, .1, 1.3, .2)): inst(L[k], (x, .05, z), a, s)
    camera((0, .92, 1.75), (0, .55, .3), 32); shot('hero_flowers')
def beauty():
    g = random.Random(4); sc, L = scene_setup(1920, 1080, 128)
    gr = lambda x, z: .25 * math.sin(x * .5) * math.cos(z * .4) - .05 * z * 0 - .9 * S1(1.5, 6, x - z * .25)
    grid(50, 40, 80, gr, plain('gnd', (.10, .17, .03)), (-2, 0)); grid(600, 600, 2, lambda x, z: -6, plain('sea', (.01, .22, .25), .15))
    con = plain('con', (.74, .71, .64), .75, (1.1, (.42, .20, .09), .36, .47))
    # beam crossing the frame, plus pillars
    box((2, 4.15, -5), (26, 1.1, 1.6), con); box((-5, 1, -5), (1.3, 6, 1.3), con); box((6.3, -.5, -5), (1.3, 9, 1.3), con); top = 4.7; zf = -4.2
    for i in range(20): x = -9 + i * 1.08 + g.uniform(-.3, .3); inst(L['ivy_mound'], (x, top - .02, zf - .22), g.uniform(-.15, .15), g.uniform(.8, 1.15)) if g.random() < .72 else inst(L['ivy_patch'], (x, top, -5), g.uniform(0, 6), 1)
    for i in range(24): x = -9.5 + i * .85 + g.uniform(-.3, .3); k = g.choice(('vine_a', 'vine_a', 'vine_b')); inst(L[k], (x, top - .3, zf + .12), g.uniform(-.4, .4), g.uniform(.6, .95)) if g.random() < .62 else None
    for x, k, s in ((-1.7, 'wisteria_b', 1.0), (-.8, 'wisteria_a', 1.15), (.0, 'wisteria_a', 1.0), (3.9, 'wisteria_b', .95), (4.7, 'wisteria_a', 1.1), (-7.2, 'wisteria_a', 1.1), (9, 'wisteria_a', 1.1)): inst(L[k], (x, top - .25, zf + .30), g.uniform(-.3, .3), s)
    RX = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]]).T.astype(float)
    for i in range(14): inst(L['ivy_patch'], (-5 + g.uniform(-.4, .4), 3.5 - i * .27, -4.33), g.uniform(0, 6), g.uniform(.55, .8), np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float))
    for k, x, z, s, y in (('tree_a', -9.5, -11, 1, 0), ('tree_b', 1.5, -17, .95, -.8), ('tree_a', 12, -15, .9, -1), ('bush_a', -7, -3, 1, 0), ('bush_b', -3.6, -3.6, .85, 0), ('palmfern', 1.6, -2.6, .9, None), ('palmfern', -2.7, -1.2, .7, None)): inst(L[k], (x, gr(x, z) if y is None else y + gr(x, z), z), g.uniform(0, 6), s)
    for i in range(3600):
        x = g.uniform(-11, 7); z = g.uniform(-6, 6.6); d = math.hypot(x - .2, z - 7.4)
        if d < .75: continue
        y = gr(x, z) - .02; r = g.random(); far = d > 7
        k = 'grass_tuft' if r < .80 else 'grass_flower_mix' if r < .89 else 'daisy' if r < .915 else 'pinkflower' if r < .94 else 'poppy' if r < .985 else 'poppy_bud'
        inst(L[k + ('_lod1' if far else '')], (x, y, z), g.uniform(0, 6.28) if k != 'poppy' else g.uniform(-1.2, 1.2), g.uniform(.75, 1.2) * (.75 if 'grass' in k and d < 2.2 else 1))
    for x, z, s, a in ((-.75, 5.7, 1.25, .3), (-.25, 6.05, 1.05, -.3), (-1.25, 5.3, 1.2, .8), (1.15, 5.6, 1.2, -.5), (.75, 5.2, 1.1, .2)): inst(L['poppy'], (x, gr(x, z), z), a, s)
    camera((.2, 1.12, 7.5), (-.1, 1.95, -5), 28); shot('beauty')
