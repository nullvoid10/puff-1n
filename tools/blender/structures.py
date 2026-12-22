"""Builds the rocket-base kit from bevelled parts, bakes AO in Cycles, writes public/models/structures.{glb,json}.
Blender --background --python tools/blender/structures.py -- [--only rocket,gate] [--out path.glb]
Authored Z-up, front = -Y (glTF +Z)."""
import sys, os, math, json, time
sys.path.insert(0, os.path.dirname(__file__))
import bpy, bmesh, numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
import wk
from wk import sstep

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
opt = lambda k, d=None: argv[argv.index(k) + 1] if k in argv else d
V = Vector
MATS = ['white_paint', 'red_steel', 'concrete', 'rust', 'dark_metal', 'orange_paint', 'glass', 'light_glow']
W, RS, C, RU, D, O, GL, LG = MATS
pi = math.pi


class B:
    """Mesh accumulator with a transform stack."""
    def __init__(s, seed=1):
        s.v, s.f, s.m = [], [], []
        s.M = Matrix()
        s.r = np.random.default_rng(seed)
        s.st = []

    def push(s, M):
        s.st.append(s.M.copy())
        s.M = s.M @ M
        return s

    def pop(s):
        s.M = s.st.pop()

    def add(s, vs, fs, mat):
        o = len(s.v)
        s.v += [s.M @ V(p) for p in vs]
        s.f += [[i + o for i in f] for f in fs]
        s.m += [MATS.index(mat)] * len(fs) if isinstance(mat, str) else [MATS.index(x) for x in mat]

    def box(s, c, size, mat, bev=.06, rot=None):
        hx, hy, hz = (x / 2 for x in size)
        b = min(bev, hx * .9, hy * .9, hz * .9)
        vs, ix = [], {}
        S = (-1, 1)
        if bev <= 0:
            for x in S:
                for y in S:
                    for z in S:
                        ix[x, y, z] = len(vs)
                        vs.append((x * hx, y * hy, z * hz))
            q = lambda *k: [ix[i] for i in k]
            fs = [q((1, -1, -1), (1, 1, -1), (1, 1, 1), (1, -1, 1)), q((-1, 1, -1), (-1, -1, -1), (-1, -1, 1), (-1, 1, 1)),
                  q((1, 1, -1), (-1, 1, -1), (-1, 1, 1), (1, 1, 1)), q((-1, -1, -1), (1, -1, -1), (1, -1, 1), (-1, -1, 1)),
                  q((-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)), q((-1, 1, -1), (1, 1, -1), (1, -1, -1), (-1, -1, -1))]
        else:
            h = (hx, hy, hz)
            for x in S:
                for y in S:
                    for z in S:
                        for a in range(3):
                            p = [x * (hx - b), y * (hy - b), z * (hz - b)]
                            p[a] = (x, y, z)[a] * h[a]
                            ix[x, y, z, a] = len(vs)
                            vs.append(p)
            fs = []
            for a in range(3):
                u, w = (a + 1) % 3, (a + 2) % 3
                for sg in S:
                    f = []
                    for du, dw in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                        k = [0, 0, 0]
                        k[a], k[u], k[w] = sg, du, dw
                        f.append(ix[(*k, a)])
                    fs.append(f if sg > 0 else f[::-1])
                for du in S:  # edges parallel to a
                    for dw in S:
                        k0, k1 = [0, 0, 0], [0, 0, 0]
                        k0[a], k0[u], k0[w] = -1, du, dw
                        k1[a], k1[u], k1[w] = 1, du, dw
                        f = [ix[(*k0, u)], ix[(*k1, u)], ix[(*k1, w)], ix[(*k0, w)]]
                        fs.append(f[::-1] if du * dw > 0 else f)
            for x in S:
                for y in S:
                    for z in S:
                        f = [ix[x, y, z, 0], ix[x, y, z, 1], ix[x, y, z, 2]]
                        fs.append(f if x * y * z > 0 else f[::-1])
        T = Matrix.Translation(V(c)) @ (rot.to_4x4() if rot else Matrix())
        s.add([T @ V(p) for p in vs], fs, mat)

    def sweep(s, a, b, prof, mat, up=(0, 0, 1), caps=True):
        """Extrude the CCW 2-D profile (side, up) from a to b."""
        a, b = V(a), V(b)
        d = (b - a).normalized()
        up = V(up)
        if abs(d.dot(up)) > .98:
            up = V((0, 1, 0)) if abs(d.y) < .9 else V((1, 0, 0))
        x = d.cross(up).normalized()
        y = x.cross(d)
        n = len(prof)
        vs = [a + x * p[0] + y * p[1] for p in prof] + [b + x * p[0] + y * p[1] for p in prof]
        fs = [[i, i + n, (i + 1) % n + n, (i + 1) % n] for i in range(n)]
        if caps:
            fs += [list(range(n)), list(range(2 * n - 1, n - 1, -1))]
        s.add(vs, fs, mat)

    def beam(s, a, b, w, h, mat, kind='box', up=(0, 0, 1), caps=True, t=.18):
        w2, h2 = w / 2, h / 2
        if kind == 'box':
            p = [(-w2, -h2), (w2, -h2), (w2, h2), (-w2, h2)]
        elif kind == 'oct':
            c = min(w, h) * .22
            p = [(-w2 + c, -h2), (w2 - c, -h2), (w2, -h2 + c), (w2, h2 - c), (w2 - c, h2), (-w2 + c, h2), (-w2, h2 - c), (-w2, -h2 + c)]
        elif kind == 'H':
            tf, tw = h * t, w * t * .6
            p = [(-w2, -h2), (w2, -h2), (w2, -h2 + tf), (tw, -h2 + tf), (tw, h2 - tf), (w2, h2 - tf), (w2, h2), (-w2, h2), (-w2, h2 - tf), (-tw, h2 - tf), (-tw, -h2 + tf), (-w2, -h2 + tf)]
        else:  # L
            k = t * w
            p = [(-w2, -h2), (w2, -h2), (w2, -h2 + k), (-w2 + k, -h2 + k), (-w2 + k, h2), (-w2, h2)]
        s.sweep(a, b, p, mat, up, caps)

    def tube(s, pts, r, mat, n=8, caps=True, closed=False):
        pts = [V(p) for p in pts]
        N = len(pts)
        vs, fs = [], []
        x = None
        for i, p in enumerate(pts):
            if closed:
                d = (pts[(i + 1) % N] - pts[i - 1]).normalized()
            else:
                d = ((pts[min(i + 1, N - 1)] - p).normalized() + (p - pts[max(i - 1, 0)]).normalized()).normalized()
            if x is None:
                x = d.orthogonal().normalized()
            x = (x - d * x.dot(d)).normalized()
            y = d.cross(x)
            k = 1.0
            if 0 < i < N - 1 and not closed:
                k = min(1.5, 1 / max(.5, d.dot((pts[i + 1] - p).normalized())))
            rr = (r[i] if isinstance(r, (list, tuple)) else r)
            vs += [p + (x * math.cos(q * 2 * pi / n) + y * math.sin(q * 2 * pi / n)) * rr * (1 + (k - 1) * .5) for q in range(n)]
        for i in range(N if closed else N - 1):
            j = (i + 1) % N
            fs += [[i * n + q, i * n + (q + 1) % n, j * n + (q + 1) % n, j * n + q] for q in range(n)]
        if caps and not closed:
            fs += [list(range(n))[::-1], [(N - 1) * n + q for q in range(n)]]
        s.add(vs, fs, mat)

    def lathe(s, prof, mat, n=24, a0=0, a1=2 * pi, skip=None):
        """prof: [(r, z[, mat_of_segment_above])]; outward normals for upward profiles."""
        full = abs(a1 - a0 - 2 * pi) < 1e-6
        cols = n if full else n + 1
        vs = [(p[0] * math.cos(a0 + (a1 - a0) * i / n), p[0] * math.sin(a0 + (a1 - a0) * i / n), p[1]) for p in prof for i in range(cols)]
        fs, ms = [], []
        for j in range(len(prof) - 1):
            m = prof[j][2] if len(prof[j]) > 2 else mat
            for i in range(n):
                if skip and skip(j, i):
                    continue
                i2 = (i + 1) % cols
                f = [j * cols + i, j * cols + i2, (j + 1) * cols + i2, (j + 1) * cols + i]
                if prof[j][0] < 1e-5:
                    f = [f[0], f[2], f[3]]
                elif prof[j + 1][0] < 1e-5:
                    f = f[:3]
                fs.append(f)
                ms.append(m)
        s.add(vs, fs, ms)

    def prism(s, poly, d, mat, M=None, bev=0):
        """2-D polygon (x,z CCW seen from the front) extruded from y=0 to y=d; front faces -Y. bev chamfers the front rim."""
        n = len(poly)
        if M:
            s.push(M)
        if bev:
            ins = []
            for i in range(n):
                p, a, b = V(poly[i]), V(poly[i - 1]), V(poly[(i + 1) % n])
                e0, e1 = (p - a).normalized(), (b - p).normalized()
                n0, n1 = V((-e0.y, e0.x)), V((-e1.y, e1.x))
                k = (n0 + n1)
                k = k / max(.35, k.length_squared / 2)
                ins.append(p + k * bev)
            vs = [(p[0], 0, p[1]) for p in ins] + [(p[0], bev, p[1]) for p in poly] + [(p[0], d, p[1]) for p in poly]
            fs = [list(range(n))] + [[i + n, (i + 1) % n + n, (i + 1) % n, i] for i in range(n)] + [[i + 2 * n, (i + 1) % n + 2 * n, (i + 1) % n + n, i + n] for i in range(n)] + [list(range(3 * n - 1, 2 * n - 1, -1))]
        else:
            vs = [(p[0], 0, p[1]) for p in poly] + [(p[0], d, p[1]) for p in poly]
            fs = [list(range(n))] + [[i + n, (i + 1) % n + n, (i + 1) % n, i] for i in range(n)] + [list(range(2 * n - 1, n - 1, -1))]
        s.add(vs, fs, mat)
        if M:
            s.pop()

    def ring(s, r0, r1, a0, a1, d, mat, n=24, M=None, bev=0):
        """Flat arc band in the xz plane, extruded along +y."""
        if M:
            s.push(M)
        for i in range(n):
            t0, t1 = a0 + (a1 - a0) * i / n, a0 + (a1 - a0) * (i + 1) / n
            P = lambda r, t, y: (r * math.cos(t), y, r * math.sin(t))
            b = bev
            vs = [P(r0 + b, t0, 0), P(r1 - b, t0, 0), P(r1 - b, t1, 0), P(r0 + b, t1, 0), P(r0, t0, b), P(r1, t0, b), P(r1, t1, b), P(r0, t1, b),
                  P(r0, t0, d), P(r1, t0, d), P(r1, t1, d), P(r0, t1, d)]
            fs = [[0, 1, 2, 3], [5, 9, 10, 6], [8, 4, 7, 11], [9, 8, 11, 10]]
            if b:
                fs += [[1, 5, 6, 2], [4, 0, 3, 7]]
            if abs(a1 - a0) < 2 * pi - 1e-4:
                if i == 0:
                    fs.append([0, 4, 8, 9, 5, 1] if b else [4, 8, 9, 5])
                if i == n - 1:
                    fs.append([3, 2, 6, 10, 11, 7] if b else [7, 6, 10, 11])
            s.add(vs, fs, mat)
        if M:
            s.pop()

    def jag(s, w, h, bite=.3, corner=None, step=.6):
        """Rect outline (0..w, 0..h) with one rusted-away corner."""
        c = int(s.r.integers(4)) if corner is None else corner
        bx, bz = w * bite * s.r.uniform(.6, 1.4), h * bite * s.r.uniform(.6, 1.4)
        n = max(3, int((bx + bz) / step / 1.6))
        pts = []
        for i in range(n + 1):
            t = i / n
            k = 1 if i in (0, n) else s.r.uniform(.55, 1.35)
            pts.append((bx * (1 - t) * k if i < n else 0, bz * t * k if i > 0 else 0))
        # corner 0 = bottom-left, outline CCW in (x,z)
        base = [(bx, 0), (w, 0), (w, h), (0, h)] + pts[::-1][:-1]
        if c in (1, 2):
            base = [(w - x, z) for x, z in base][::-1]
        if c in (2, 3):
            base = [(x, h - z) for x, z in base][::-1]
        return base

    def patch(s, r, th, z, w, h, mat, off=.035, n=11):
        """Jagged rust blister wrapped on a cylinder of radius r (callable r(z) allowed)."""
        rr = r if callable(r) else (lambda _: r)
        P = lambda a, zz: ((rr(zz) + off) * math.cos(a), (rr(zz) + off) * math.sin(a), zz)
        R0 = rr(z)
        ring_ = []
        for i in range(n):
            t = 2 * pi * i / n
            k = s.r.uniform(.55, 1.15)
            ring_.append((th + math.cos(t) * w / 2 * k / R0, z + math.sin(t) * h / 2 * k))
        mid = [(th + (a - th) * .5, z + (q - z) * .5) for a, q in ring_]
        vs = [P(th, z)] + [P(*p) for p in mid] + [P(*p) for p in ring_]
        fs = [[0, i + 1, (i + 1) % n + 1] for i in range(n)] + [[i + 1, i + 1 + n, (i + 1) % n + 1 + n, (i + 1) % n + 1] for i in range(n)]
        s.add(vs, fs, mat)

    def bolts(s, pts, d, r, mat, axis='-y'):
        R = {'-y': Matrix.Rotation(pi / 2, 4, 'X'), 'z': Matrix(), 'x': Matrix.Rotation(pi / 2, 4, 'Y'), '-x': Matrix.Rotation(-pi / 2, 4, 'Y'), 'y': Matrix.Rotation(-pi / 2, 4, 'X')}[axis]
        for p in pts:
            s.push(Matrix.Translation(V(p)) @ R)
            s.lathe([(r, 0), (r * .85, d), (0, d)], mat, 6)
            s.pop()

    def rail(s, a, b, h=1.1, step=2.2, mat=O, r=.05, miss=.0):
        a, b = V(a), V(b)
        L = (b - a).length
        n = max(1, round(L / step))
        for i in range(n + 1):
            p = a.lerp(b, i / n)
            if s.r.random() > miss:
                s.beam(p, p + V((0, 0, h)), r * 1.6, r * 1.6, mat, caps=False)
        for k in (.55, 1.0):
            for i in range(n):
                if s.r.random() < miss:
                    continue
                p, q = a.lerp(b, i / n), a.lerp(b, (i + 1) / n)
                sg = V((0, 0, -s.r.uniform(.1, .5) * h)) if s.r.random() < miss else V()
                s.beam(p + V((0, 0, h * k)), q + V((0, 0, h * k)) + sg, r * 1.6, r * 1.6, mat, caps=False)

    def rebar(s, p, d, n=5, L=1.4, spread=.8, r=.045):
        d = V(d).normalized()
        for _ in range(n):
            o = V(s.r.uniform(-1, 1, 3)) * spread
            o -= d * o.dot(d)
            q = V(p) + o
            k = V(s.r.uniform(-1, 1, 3)) * .45
            l = L * s.r.uniform(.5, 1.2)
            s.tube([q - d * .3, q + d * l * .5, q + (d + k) * l], r, RU, 4, caps=False)


T = lambda x, y, z: Matrix.Translation((x, y, z))
RX = lambda a: Matrix.Rotation(a, 4, 'X')
RY = lambda a: Matrix.Rotation(a, 4, 'Y')
RZ = lambda a: Matrix.Rotation(a, 4, 'Z')


def bell(b, r, h, mat=D, n=16):
    b.lathe([(r, 0), (r * .86, h * .25), (r * .66, h * .55), (r * .42, h * .85), (r * .30, h)], mat, n)
    b.lathe([(r * .24, h), (r * .36, h * .85), (r * .60, h * .55), (r * .80, h * .25), (r * .94, 0), (r, 0)], RU, n)
    for k in (.0, .3, .6):
        rr = r * (1 - k * .62)
        b.lathe([(rr, h * k), (rr + .10, h * k + .03), (rr + .08, h * k + .16), (rr - .03, h * k + .19)], D, n)


# ------------------------------------------------------------------ launch complex
def rocket():
    b = B(3)
    R = 4.3
    prof = [(3.1, 5.0, D), (4.3, 6.4, W), (R, 9, O), (R, 11.5, W), (R, 16, W), (R, 21, W), (R, 26, RS), (R, 29.5, W), (R, 35, W), (R, 40, RS), (R, 44, W), (R, 47.5, W),
            (3.75, 49.5, W), (3.75, 53, RS), (3.75, 55, W), (3.62, 57.5, W), (3.25, 60, W), (2.62, 62.4, RS), (1.85, 64.6, RS), (1.0, 66.6, RS), (.38, 68, D), (.12, 68.6, D), (.07, 71.5, D), (0, 71.6)]
    b.lathe(prof, W, 36)
    b.lathe([(0, 5.0), (3.1, 5.0)], D, 36)

    def rad(z):
        return float(np.interp(z, [p[1] for p in prof], [p[0] for p in prof]))
    for z in (6.6, 9, 11.5, 21, 26, 29.5, 40, 44, 47.5, 49.6, 53, 55):  # hoop ribs
        r = rad(z)
        b.lathe([(r - .02, z - .2), (r + .13, z - .13), (r + .13, z + .13), (r - .02, z + .2)], RS if z in (9, 11.5, 26, 29.5, 40, 44, 53, 55) else W, 36)
    for z0, z1, n in ((26.3, 29.2, 36), (44.3, 47.2, 24), (49.9, 52.7, 24)):  # stringers
        for i in range(n):
            a = 2 * pi * (i + .5) / n
            r = min(rad(z0), rad(z1)) + .03
            b.push(RZ(a))
            b.box((r, 0, (z0 + z1) / 2), (.16, .14, z1 - z0), RS if z0 < 27 else W, 0)
            b.pop()
    for a, z0, z1 in ((2.45, 7, 46), (4.35, 12, 39), (.55, 30, 47)):  # cable raceways
        b.push(RZ(a))
        b.box((R + .12, 0, (z0 + z1) / 2), (.36, .7, z1 - z0), W, .1)
        for z in np.arange(z0 + 1, z1, 4.2):
            b.box((R + .2, 0, z), (.34, .95, .3), D, .05)
        b.pop()
    # hatch + portholes, just right of the front fin
    b.push(RZ(-pi / 2 + .33))
    b.box((R - .02, 0, 34), (.5, 2.6, 3.9), D, .25)
    b.box((R + .16, 0, 34), (.36, 2.1, 3.3), O, .3)
    b.push(T(R + .32, 0, 34.7) @ RY(pi / 2))
    b.lathe([(.62, 0), (.62, .16), (.42, .16), (.40, .06)], D, 14)
    b.lathe([(.42, .07), (0, .1)], GL, 14)
    b.pop()
    b.box((R + .42, .6, 33.3), (.18, .16, .8), D, .04)
    for z in np.arange(12.5, 31.5, .8):  # service ladder below the hatch
        b.box((R + .28, 0, z), (.07, .8, .07), D, 0)
    for y in (-.42, .42):
        b.box((R + .28, y, 22), (.08, .08, 20), D, 0)
    for z in (52, 57.6):
        for a in (-.45, 0, .45):
            b.push(RZ(a) @ T(rad(z) - .05, 0, z) @ RY(pi / 2))
            b.lathe([(.55, 0), (.55, .22), (.36, .22), (.34, .1)], D, 12)
            b.lathe([(.36, .11), (0, .16)], GL, 12)
            b.pop()
    b.pop()
    # engines
    bell_z = 1.2
    b.push(T(0, 0, bell_z)); bell(b, 1.75, 4.2, n=18); b.pop()
    for k in range(3):
        b.push(RZ(k * 2 * pi / 3 + pi / 6 + pi / 3) @ T(2.55, 0, 2.2)); bell(b, .85, 3.0, n=12); b.pop()
    for k in range(3):
        a = -pi / 2 + (k + .5) * 2 * pi / 3
        # side boosters
        b.push(RZ(a) @ T(R + 2.25, 0, 0))
        q = 2.0
        b.lathe([(1.3, 3.4, D), (q, 4.4, W), (q, 7, O), (q, 8.6, W), (q, 15, W), (q, 21, RS), (q, 23, W), (q, 26, W), (1.86, 28, RS), (1.45, 30, RS), (.85, 31.8, RS), (.3, 33, D), (0, 33.4)], W, 20)
        b.lathe([(0, 3.4), (1.3, 3.4)], D, 20)
        for z in (4.6, 7, 8.6, 15, 21, 23, 26):
            b.lathe([(q - .02, z - .14), (q + .1, z - .09), (q + .1, z + .09), (q - .02, z + .14)], W if z == 15 else RS, 20)
        b.push(T(0, 0, .9)); bell(b, 1.2, 2.8, n=14); b.pop()
        for z in (9.5, 24.5):
            for y in (-.9, .9):
                b.beam((-1.5, y, z), (-2.9, y * 1.5, z + 1.4), .32, .32, D, 'oct', caps=False)
            b.box((-2.2, 0, z), (1.5, 1.0, .8), D, .12)
        # booster fin
        b.push(T(q - .1, .14, 0) @ Matrix.Identity(4))
        b.prism([(0, 3.8), (2.4, 1.0), (2.9, 1.0), (2.9, 4.6), (0, 10.5)], .28, RS, bev=.05)
        b.pop()
        b.pop()
        # stabiliser legs between boosters: these carry the rocket
        b.push(RZ(a + pi / 3) @ T(R - .15, .22, 0))
        b.prism([(0, 5.6), (3.6, .35), (4.4, .35), (4.4, 5.4), (0, 15)], .44, W, bev=.07)
        b.prism([(3.45, .3), (4.55, .3), (4.55, 6.0), (3.45, 7.4)], .56, RS, T(0, -.06, 0), bev=.05)
        b.box((4.0, .22, .18), (1.7, 1.5, .36), D, .08)
        b.pop()
    # rust: blisters, a torn-open bay and a hanging skin panel
    for _ in range(34):
        z = b.r.uniform(8, 60)
        r = rad(z)
        a = b.r.uniform(0, 2 * pi)
        if abs((a + pi / 2 + pi) % (2 * pi) - pi) < .45 and 30 < z < 38:
            continue
        b.patch(rad, a, z, b.r.uniform(.7, 2.4), b.r.uniform(.7, 3.2), RU if b.r.random() < .8 else D, .03 + _ * .0008)
    for a, z, w, h in ((-1.05, 18, 3.6, 4.6), (-2.3, 38, 3.0, 3.4), (.4, 24, 3.4, 3)):
        b.patch(rad, a, z, w, h, RU, .075, 15)
        b.patch(rad, a, z, w * .74, h * .74, D, .11, 13)
        for k in range(4):
            b.push(RZ(a - .28 + k * .19) @ T(R + .10, 0, z))
            b.box((0, 0, 0), (.14, .13, h * .62), RU, 0)
            b.pop()
        b.push(RZ(a + .1) @ T(R + .25, 0, z - h * .52) @ RY(.55) @ RX(.2) @ RZ(pi / 2))
        b.prism([(x - .8, y - 1.0) for x, y in b.jag(1.6, 2.0, .3)], .07, W)
        b.pop()
    return b, dict(empties={'rocket_nozzles': (0, 0, bell_z)}, r_body=R)


def truss_arm(b, L, w, h, mat, n, r=.22, miss=0.0, deck=True):
    """Box truss along +X from the origin."""
    c = [(-w / 2, 0), (w / 2, 0), (w / 2, h), (-w / 2, h)]
    for y, z in c:
        b.beam((0, y, z), (L, y, z), r, r, mat, 'oct')
    for i in range(n):
        x0, x1 = L * i / n, L * (i + 1) / n
        for y in (-w / 2, w / 2):
            if b.r.random() >= miss:
                b.beam((x0, y, 0 if i % 2 else h), (x1, y, h if i % 2 else 0), r * .7, r * .7, mat, caps=False)
            b.beam((x1, y, 0), (x1, y, h), r * .7, r * .7, mat, caps=False)
        for z in (0, h):
            b.beam((x1, -w / 2, z), (x1, w / 2, z), r * .7, r * .7, mat, caps=False)
            if b.r.random() >= miss:
                b.beam((x0, -w / 2, z), (x1, w / 2, z), r * .55, r * .55, mat, caps=False)
        if deck and b.r.random() >= miss:
            b.box(((x0 + x1) / 2, 0, r * .5 + .05), (L / n - .08, w * .82, .08), D, 0)


def gantry(b, H, hw, lv, miss, arms, crane, seed_panels=.35, stairs=True):
    n = round(H / lv)
    cw = .95
    b.box((0, 0, 1.0), (hw * 2 + 5, hw * 2 + 5, 2.0), C, .25)
    b.box((0, 0, 2.3), (hw * 2 + 3, hw * 2 + 3, .7), C, .15)
    zb = 2.6
    taper = lambda z: hw * (1.12 - .16 * min(1, z / H))
    cs = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    P = lambda k, z: V((cs[k % 4][0] * taper(z), cs[k % 4][1] * taper(z), z))
    for i in range(n):
        z0, z1 = zb + i * lv, zb + (i + 1) * lv
        for k in range(4):
            b.beam(P(k, z0), P(k, z1), cw, cw, RS, 'H', up=(0, 1, 0), caps=(i == n - 1))
            c = P(k, z1)
            b.box(c, (cw * 1.35, cw * 1.35, 1.0), RS, .08)
            if i == 0:
                b.box(P(k, zb + .25), (2.0, 2.0, .5), D, .08)
        for k in range(4):
            a0, a1, c0, c1 = P(k, z0), P(k + 1, z0), P(k, z1), P(k + 1, z1)
            out = V((0, -1, 0)) if k == 0 else V((1, 0, 0)) if k == 1 else V((0, 1, 0)) if k == 2 else V((-1, 0, 0))
            b.beam(c0, c1, .5, .72, RS, 'H', caps=False)
            m0, m1 = (a0 + a1) / 2, (c0 + c1) / 2
            style = (i + k) % 3
            br = lambda p, q, w=.34: b.beam(p, q, w, w, RS if b.r.random() < .85 else RU, 'L' if w < .3 else 'box', up=out, caps=False) if b.r.random() >= miss else None
            if style == 0:
                br(a0, c1); br(a1 + out * .2, c0 + out * .2)
                b.box((a0 + a1 + c0 + c1) / 4 + out * .1, (1.1 if abs(out.y) else .3, .3 if abs(out.y) else 1.1, 1.1), RS, .05)
            else:
                br(a0, m1); br(a1, m1)
                q0, q1 = a0.lerp(c0, .5), a1.lerp(c1, .5)
                br(q0, a0.lerp(m1, .5), .24); br(q1, a1.lerp(m1, .5), .24)
                br(a0.lerp(m1, .5), a1.lerp(m1, .5), .24)
                b.box(m1 - V((0, 0, .5)) + out * .05, (1.3 if abs(out.y) else .4, .4 if abs(out.y) else 1.3, 1.0), RS, .05)
            # torn cladding
            if b.r.random() < seed_panels:
                rot = {0: 0, 1: pi / 2, 2: pi, 3: -pi / 2}[k]
                t0, t1 = b.r.choice([(0, .5), (.5, 1), (0, 1)], p=[.35, .35, .3])
                wd = 2 * taper(z0) - 1.0
                b.push(RZ(rot) @ T(-wd / 2 + wd * t0, -taper(z0) - .42, z0 + .4) @ RX(b.r.uniform(-.02, .05)) @ RY(b.r.choice([0, 0, .06, -.05])))
                cols = max(1, int((t1 - t0) * wd / 2.4))
                pw = (t1 - t0) * wd / cols
                mt = W if b.r.random() < .72 else O
                for c in range(cols):
                    if b.r.random() < .16:
                        continue
                    ph = (lv - .9) * (1 if b.r.random() < .6 else b.r.uniform(.45, .85))
                    b.prism([(x + c * pw, y) for x, y in b.jag(pw - .05, ph, b.r.uniform(.12, .5))], .08, mt)
                    for q in (.3, .7):
                        b.box(((c + q) * pw, -.03, ph * .5), (.12, .07, ph * .86), mt, 0)
                    for z in (.9, ph - .9):
                        b.box(((c + .5) * pw, .13, z), (pw * .9, .12, .2), RU, 0)
                b.pop()
        # floor: plates round an open core, some missing or sagging
        t = taper(z1) - .3
        for (x0, x1, y0, y1) in ((-t, t, -t, -t * .35), (-t, t, t * .35, t), (-t, -t * .35, -t * .35, t * .35), (t * .35, t, -t * .35, t * .35)):
            if x1 - x0 > t * 1.5:
                yb = y0 if y0 > 0 else y1
                b.beam((x0, yb, z1 + .1), (x1, yb, z1 + .1), .26, .4, RS, 'box', caps=False)
            else:
                xb = x1 if x0 < 0 else x0
                b.beam((xb, y0, z1 + .06), (xb, y1, z1 + .06), .22, .3, RS, 'box', caps=False)
            m = max(1, round((x1 - x0) / 2.8))
            for q in range(m):
                if b.r.random() < miss * 1.1 + .06:
                    continue
                xa, wx = x0 + (x1 - x0) * q / m, (x1 - x0) / m - .05
                if b.r.random() < .3 + miss:
                    pl = b.jag(wx, y1 - y0, b.r.uniform(.2, .5))
                    b.push(T(xa, y0, z1 + .42) @ RX(pi / 2 + b.r.uniform(-.03, .1)) @ Matrix.Diagonal((1, 1, -1, 1)))
                    b.prism(pl[::-1], .1, D)
                    b.pop()
                else:
                    b.box((xa + wx / 2, (y0 + y1) / 2, z1 + .42), (wx, y1 - y0 - .05, .1), D, 0)
        for k in range(4):
            a, c = P(k, z1 + .42), P(k + 1, z1 + .42)
            if b.r.random() > .22 + miss:
                b.rail(a, c, miss=.08 + miss * .6, step=2.6, mat=O if i % 3 else RU)
        # zigzag stairs inside the core
        if stairs and b.r.random() >= miss * .8:
            sg = 1 if i % 2 else -1
            y = -t * .18 * sg
            xa, xb = -t * .62 * sg, t * .62 * sg
            zs, ze = z0 + .45, z1 + .45
            for dy in (-.55, .55):
                b.beam((xa, y + dy, zs), (xb, y + dy, ze), .1, .34, RS, 'box', caps=False)
                b.beam((xa, y + dy, zs + 1.1), (xb, y + dy, ze + 1.1), .07, .07, O, 'box', caps=False)
            ns = 14
            for q in range(ns):
                f = (q + .5) / ns
                b.box((xa + (xb - xa) * f, y, zs + (ze - zs) * f), (abs(xb - xa) / ns * .9, 1.05, .07), D, 0)
    top = zb + n * lv
    # risers and cable trays
    for x, y, r, m in ((-.55, 1, .42, W), (-.25, 1, .28, O), (.05, 1, .28, W), (1, -.45, .34, W), (1, -.15, .22, RU)):
        hgt = top - b.r.uniform(2, H * .25)
        pts = [(x * taper(z) * (1 if abs(x) < 1 else 1) + (.75 if x == 1 else 0), y * taper(z) + (.75 if y == 1 else 0), z) for z in (0.6, H * .33, H * .66, hgt)]
        e = V(pts[-1])
        d = V((0, -1.6, 0)) if y == 1 else V((-1.6, 0, 0))
        pts += [e + V((0, 0, .5)) + d * .3, e + V((0, 0, .7)) + d]
        b.tube(pts, r, m, 8)
        for z in np.arange(zb + 2, hgt, lv):
            b.push(T(x * taper(z) + (.75 if x == 1 else 0), y * taper(z) + (.75 if y == 1 else 0), z))
            b.lathe([(r, -.18), (r + .14, -.14), (r + .14, .14), (r, .18)], D, 8)
            b.pop()
    for (z, L, sag) in arms:
        b.push(T(taper(z), 0, z) @ RY(sag))
        b.box((.2, 0, 1.2), (1.2, 4.2, 4.0), D, .15)
        truss_arm(b, L, 2.8, 2.6, RS, max(3, round(L / 2.4)), .26, miss * .6)
        b.box((L + .4, 0, 1.3), (1.5, 3.6, 3.4), W, .2)
        b.box((L + 1.2, 0, 1.3), (.5, 2.6, 2.4), O, .15)
        b.beam((L * .72, 0, 2.7), (0, 0, 7.0), .2, .2, D, 'box', caps=False)
        for y in (-1.0, .2, .9):  # umbilicals
            q = [(L * t, y, .1 - 2.6 * math.sin(pi * t) * (1 + .35 * y)) for t in np.linspace(.05, .98, 8)]
            b.tube(q, .13, D if y < .5 else O, 6, caps=False)
        b.pop()
    if crane:
        b.push(T(0, 0, top + .4))
        b.box((0, 0, .5), (hw * 1.5, hw * 1.5, .9), D, .12)
        b.lathe([(1.7, .9), (1.7, 2.6), (2.2, 2.7), (2.2, 3.3), (0, 3.3)], W, 14)
        for x in (-1.3, 1.3):
            for y in (-1.3, 1.3):
                b.beam((x, y, 3.2), (x * .3, y * .3, 11), .3, .3, RS, 'oct', caps=False)
        b.box((0, 0, 11), (1.2, 1.2, .8), D, .1)
        b.push(T(0, 0, 3.4) @ RZ(.18))
        truss_arm(b, 21, 2.2, 2.4, RS, 9, .24, .06)
        b.push(RZ(pi)); truss_arm(b, 9, 2.2, 2.0, RS, 4, .24, 0); b.box((8, 0, -.6), (3, 3, 2.6), C, .2); b.pop()
        for x, zz in ((20, 2.4), (11, 2.4), (-8.5, 2.0)):
            b.beam((x, 0, zz), (0, 0, 7.6), .09, .09, D, caps=False)
        b.box((2.8, -2.0, .8), (2.4, 1.8, 2.4), W, .15)
        b.box((3.5, -2.0, 1.1), (1.2, 1.5, 1.1), GL, .05)
        b.box((17, 0, -.3), (1.4, 1.6, .6), D, .08)
        for y in (-.3, .3):
            b.beam((17, y, -.4), (17, y * .4, -11), .06, .06, D, caps=False)
        b.box((17, 0, -11.4), (.8, .6, 1.2), O, .12)
        b.tube([(17, 0, -12), (17, 0, -12.6), (17.45, 0, -13), (17.3, 0, -13.6), (16.8, 0, -13.5)], .13, D, 6)
        b.pop()
        b.beam((-2, 2, .5), (-2, 2, 13), .2, .2, RS, caps=False)
        b.box((-2, 2, 13.1), (.5, .5, .5), LG, .1)
        b.pop()
    return top


def gantry_a():
    b = B(8)
    top = gantry(b, 66, 5.6, 6.6, .06, [(27, 11, .02), (41, 11, -.02), (54, 9, .10)], True, .48)
    # lift shaft with cabin on the back
    for x in (-1.6, 1.6):
        for y in (0, 2.6):
            b.beam((x, 7.4 + y, 2), (x, 6.6 + y, top - 5), .28, .28, RS, 'box', caps=False)
    for z in np.arange(5, top - 5, 3.3):
        b.box((0, 10.0 - .8 * z / 66, z), (3.4, .2, .22), RS, 0)
        for x in (-1.6, 1.6):
            b.box((x, 8.7 - .8 * z / 66, z), (.2, 2.6, .22), RS, 0)
    b.box((0, 8.4, 22), (2.7, 2.1, 3.0), O, .15)
    return b, dict(arm_tips=[[18, 27], [18, 41], [16, 54]])


def gantry_b():
    b = B(21)
    gantry(b, 52, 4.8, 6.5, .24, [(28, 8, .5)], False, .28)
    # collapse: progressive bend over +X with a twist above the break
    z0 = 27.0
    for i, p in enumerate(b.v):
        if p.z > z0:
            t = min(1.0, (p.z - z0) / 9.0)
            ang = .82 * t * t * (3 - 2 * t)
            R = RZ(.30 * t) @ RY(ang)
            c = V((3.4 * t, 0, z0))
            q = V((p.x, p.y, p.z - z0))
            b.v[i] = c + (R @ q)
            b.v[i].z -= 1.0 * t
    for i in range(16):  # wreckage at the foot
        a, r = b.r.uniform(-.9, .9), b.r.uniform(8.5, 16)
        c = V((math.cos(a) * r, math.sin(a) * r, .5))
        d = V((b.r.uniform(-1, 1), b.r.uniform(-1, 1), b.r.uniform(-.05, .45))).normalized() * b.r.uniform(1.5, 4)
        b.beam(c - d + V((0, 0, max(0, d.z))), c + d + V((0, 0, max(0, d.z))), .5, .6, RS if i % 3 else RU, 'H')
    for i in range(6):
        b.push(T(b.r.uniform(8, 15), b.r.uniform(-7, 7), .7) @ RZ(b.r.uniform(0, 6)) @ RX(b.r.uniform(.9, 1.5)))
        b.prism(b.jag(2.4, 3.2, .4), .09, W)
        b.pop()
    return b, {}


def broken_top(b, w, h, drop, n=9, side=None):
    """Wall outline with crumbled upper edge."""
    pts = [(0, 0), (w, 0)]
    lv = 0
    for i in range(n + 1):
        x = w * (1 - i / n)
        t = x / w if side != 'l' else 1 - x / w
        k = drop * (t ** 1.6 if side else 1) * b.r.uniform(.45, 1.3)
        x += 0 if i in (0, n) else b.r.uniform(-.3, .3)
        if i and b.r.random() < .65:  # blocks break in steps
            pts.append((x + .12, h - lv))
        pts.append((x, h - k))
        lv = k
    return pts


def blast_door(b, w, h):
    b.box((0, .1, h / 2 + .3), (w + 2.2, 1.3, h + 1.9), C, .2)
    b.box((0, -.42, h / 2 + .1), (w + .5, .5, h + .3), D, .12)
    for sx in (-1, 1):
        b.box((sx * w / 4, -.72, h / 2 + .1), (w / 2 - .12, .4, h - .1), W if sx < 0 else RS, .1)
        for z in (h * .2, h * .5, h * .8):
            b.box((sx * w / 4, -.98, z), (w / 2 - .5, .26, .42), D, .06)
        for x in (.12, .38):
            b.box((sx * w * x, -1.0, h / 2), (.3, .22, h - .5), D, .05)
        b.push(T(sx * .55, -1.1, h * .48) @ RX(pi / 2))
        b.lathe([(.42, 0), (.42, .16), (.3, .16), (.3, 0)], O, 10)
        b.pop()
    for i in range(int((w + 1.4) / 1.0)):  # hazard lintel
        x = -(w + 1.4) / 2 + i * 1.0
        b.prism([(x, 0), (x + .5, 0), (x + 1.0, .8), (x + .5, .8)], .12, O if i % 2 == 0 else D, T(0, -.66, h + .35))


def blockhouse():
    b = B(31)
    X, Hh, dep = 70.0, 25.0, 15.0
    f = -dep / 2
    b.box((0, 0, .7), (X + 5, dep + 6, 1.4), C, .3)
    bays = 7
    bw = X / bays
    for i in range(bays):  # front wall bays; the last ones are crumbled
        x = -X / 2 + i * bw
        if i < 5:
            poly = [(0, 0), (bw, 0), (bw, Hh), (0, Hh)]
        else:
            poly = broken_top(b, bw, Hh if i == 5 else Hh - 5.5, 6.5 if i == 5 else 9, 9, 'r')
        b.prism(poly, 1.6, C, T(x, f + 1.0, 1.2))
        # recessed formwork panels, proud ribs
        if i not in (2, 3, 4):
            top = Hh - 3 if i < 5 else Hh - (13 if i == 5 else 17)
            for z in np.arange(2.2, top, 4.6):
                if i == 1 and z < 8:
                    continue
                b.box((x + bw / 2, f + .9, z + 2.2), (bw - 3.0, .5, 4.0), C, .14)
    for i in range(bays + 1):  # battered buttresses
        x = -X / 2 + i * bw
        h = [Hh + 1.2] * 6 + [Hh - 5, 11]
        h = h[i]
        if i in (3, 4):
            continue
        b.push(T(x + .9, f - 1.0, 1.2) @ RZ(pi / 2))
        b.prism([(-1.0, 0), (2.4, 0), (2.4, h), (.9, h), (.1, h - 1.6)], 1.8, C)
        b.pop()
        b.box((x, f + .2, h + 1.3), (2.3, 2.6, .5), C, .1)
        if i >= 6:
            b.rebar((x, f + .4, h + 1.5), (0, 0, 1), 7, 2.0, .8)
        for z in (4, 9.5, 15):
            if z < h - 3:
                b.bolts([(x + sx, f - 1.0 + .0, z) for sx in (-.5, .5)], .12, .12, RU)
    # cornice / walkway
    b.box((-bw, f + .6, Hh + 1.2 - .5), (bw * 5 + 1, 3.0, 1.0), C, .15)
    b.box((-bw, f - .3, Hh + 1.2 - 1.5), (bw * 5 + .6, 1.6, .8), C, .15)
    b.rail((-X / 2, f - .7, Hh + 1.7), (X / 2 - 2 * bw, f - .7, Hh + 1.7), 1.2, 2.5, O, miss=.14)
    # emblem: half-sun arch relief
    M = T(0, f - .35, 6.2)
    b.prism([(-14.2, -5.0), (14.2, -5.0), (14.2, 1.5)] + [(14.2 * math.cos(t), 1.5 + 14.2 * math.sin(t)) for t in np.linspace(.12, pi - .12, 24)] + [(-14.2, 1.5)], 1.4, W, M, bev=.18)
    M2 = T(0, f - .95, 7.4)
    segs = 9
    for i in range(segs):  # segmented outer band, two segments fallen off
        a0, a1 = pi * i / segs + .012, pi * (i + 1) / segs - .012
        if i in (6,):
            b.ring(9.4, 12.2, a0, a0 + (a1 - a0) * .45, .75, O, 2, M2, .12)
            continue
        b.ring(9.4, 12.2, a0, a1, .75, O, 4, M2, .12)
    b.ring(7.2, 8.4, 0, pi, .70, RS, 26, M2, .1)
    b.ring(0.01, 4.2, 0, pi, .62, O, 18, M2, .1)
    b.box((0, f - .55, 6.75), (25.0, .8, .8), O, .12)
    b.box((0, f - .55, 5.5), (25.0, .8, .5), RS, .1)
    for k in range(5):
        a = pi * (k + .5) / 5
        b.push(M2 @ RY(-a) @ T(5.75, .3, 0)); b.box((0, 0, 0), (1.9, .55, .55), O, .08); b.pop()
    b.bolts([(math.cos(a) * 13.3, f - .35, 7.7 + math.sin(a) * 13.3) for a in np.linspace(.15, pi - .15, 17)], .2, .22, RU)
    # blast doors, side doors
    b.push(T(-20, f - .1, 1.4)); blast_door(b, 6.0, 7.6); b.pop()
    b.push(T(20, f - .1, 1.4)); blast_door(b, 5.5, 7.0); b.pop()
    # body, roof and back wall
    b.box((-bw, 1.6, (Hh + 1) / 2 + .8), (bw * 5 - .6, dep - 3.2, Hh - 1.2), C, .2)
    b.box((bw * 2.7, 2.4, 7), (bw * 1.8, dep - 5, 12.5), C, .2)
    for z, x0 in ((14.5, 15.3), (20.5, 15.3)):  # exposed floors in the collapsed end
        b.push(T(x0, f + 2.4, z) @ RX(pi / 2) @ Matrix.Diagonal((1, 1, -1, 1)))
        b.prism(b.jag(bw * (1.5 if z < 15 else .8), dep - 4, .5, 1)[::-1], .7, C)
        b.pop()
        for q in range(4):
            b.rebar((x0 + bw * (1.0 if z < 15 else .55), f + 3 + q * 2.2, z + .3), (1, 0, -.2), 3, 1.8, .4)
    for x, z in ((19, 13), (25, 13), (19, 19)):
        b.beam((x, f + 3.0, z - 11 if z < 15 else z - 6), (x, f + 3.0, z + 1.4), 1.1, 1.1, C, 'oct')
    # rooftop plant
    b.box((-22, 1, Hh + 3.4), (11, 8, 5), C, .2)
    b.box((-22, 1, Hh + 6.1), (12, 9, .6), C, .12)
    for x in (-26, -22, -18):
        b.box((x, -3.05, Hh + 3.8), (2.6, .35, 1.7), D, .08)
        b.box((x, -3.2, Hh + 3.8), (2.2, .2, 1.3), GL, .04)
    for x in (-9, -4.5, 0):
        b.push(T(x, 2.5, Hh + .7))
        b.lathe([(1.4, 0), (1.4, 3.2), (1.9, 3.4), (1.9, 4.0), (1.2, 4.6), (0, 4.6)], W if x else RU, 14)
        b.pop()
    b.box((8.5, 2.5, Hh + 1.9), (5, 5, 2.6), D, .15)
    for q in range(5):
        b.box((8.5, -.05, Hh + 1.0 + q * .45), (4.4, .2, .16), W, 0)
    b.tube([(-14, 3, Hh + .6), (-14, 3, Hh + 14)], [.28, .1], RS, 6)
    for z in (6, 9, 12):
        b.box((-14, 3, Hh + z), (3.4 - z * .18, .12, .12), RS, 0)
    b.box((-14, 3, Hh + 14.2), (.45, .45, .45), LG, .08)
    # pipes along the front and over the wall
    for z, r, m in ((20.6, .5, W), (21.9, .32, O), (22.8, .22, RU)):
        b.tube([(-X / 2 - 1.8, f + 4, z), (-X / 2 - 1.8, f - 1.9, z), (xe := -15.5 - (z - 20.6) * .8, f - 1.9, z), (xe, f - 1.9, z + 4.6 - (z - 20.6)), (xe, f + 3, z + 4.6 - (z - 20.6) + 1.3)], r, m, 8)
        for x in np.arange(-X / 2 + 2, -16, 4.8):
            b.push(T(x, f - 1.9, z) @ RY(pi / 2)); b.lathe([(r, -.2), (r + .13, -.15), (r + .13, .15), (r, .2)], D, 8); b.pop()
    for x in np.arange(-X / 2 + 4, -16, 6):
        b.box((x, f - 1.0, 21.4), (.3, 2.4, 3.6), RS, .05)
    b.tube([(16.6, f - .6, 1.4), (16.6, f - .6, 18), (16.6, f + 1.6, 19.6)], .45, W, 8)
    # slit windows, lamps
    for x in (-30, -20):
        for z in (13.6, 18.2):
            b.box((x, f + .45, z), (3.4, .7, 1.2), D, .1)
            b.box((x, f + .1, z), (2.8, .3, .7), GL, .04)
    for x in (-20, 20):
        b.box((x, f - 1.2, 12.4 if x < 0 else 11), (1.6, .8, .4), D, .06)
        b.box((x, f - 1.25, 12.15 if x < 0 else 10.75), (1.2, .5, .2), LG, 0)
    # annex + ramp + rubble
    b.box((-X / 2 - 6.5, 1.5, 6), (13, 12, 12), C, .25)
    b.box((-X / 2 - 6.5, 1.5, 12.4), (14, 13, .9), C, .15)
    b.push(T(-X / 2 - 6.5, -4.5, 1.2)); blast_door(b, 4.5, 5.0); b.pop()
    for i in range(26):
        s_ = b.r.uniform(.6, 2.6)
        b.box((b.r.uniform(22, 40), f + b.r.uniform(-6, 1), s_ * .3 + .1), (s_ * 1.3, s_, s_ * .7), C, .12 * s_, Matrix.Rotation(b.r.uniform(-.6, .6), 3, 'X') @ Matrix.Rotation(b.r.uniform(0, 3), 3, 'Z'))
    return b, dict(emblem=wk.g((0, f - .95, 7.4)), emblem_radius=12.2)


def gate():
    b = B(41)
    depth = 9.0
    hw = 11.0

    ZC, AX, TOP, CH = 13.6, 17.0, 26.5, 5.5
    TS = sorted([*np.linspace(0, pi, 13)] + [q for c in ((AX, TOP - CH), (AX - CH, TOP)) for q in (math.atan2(c[1] - ZC, c[0]), pi - math.atan2(c[1] - ZC, c[0]))])

    def inner(r_add=0.0, n=0):
        """Opening outline from the right foot over the crown to the left foot."""
        a, z0, rise = hw + r_add, 13.6, 7.6 + r_add
        return [(a, 0)] + [(a * math.cos(t), z0 + rise * math.sin(t)) for t in (np.linspace(0, pi, n) if n else TS)] + [(-a, 0)]

    def portal(ro, z0, d, mat, y, r_in=0.0, bev=.15):
        i_ = inner(r_in)
        i_[0], i_[-1] = (i_[0][0], z0), (i_[-1][0], z0)
        b.push(T(0, y, 0))
        out = ro
        # quads between inner and matching outer points
        n = len(i_)
        for k in range(n - 1):
            a0, a1, c0, c1 = i_[k], i_[k + 1], out[k], out[k + 1]
            b.prism([a0, c0, c1, a1], d, mat, None)
        b.pop()
    N = 14

    def outer(ax, top, ch):
        """Chamfered block outline with as many points as inner()."""
        o = [(ax, 0)]
        for t in TS:
            c, s = math.cos(t), math.sin(t)
            zc = 13.6
            k = 1e9
            if abs(c) > 1e-6:
                k = min(k, ax / abs(c))
            if s > 1e-6:
                k = min(k, (top - zc) / s)
                k = min(k, (ax + (top - zc) - ch) / (abs(c) + s))
            o.append((c * k, zc + s * k))
        return o + [(-ax, 0)]
    o1 = outer(AX, TOP, CH)
    o1[0], o1[-1] = (17.0, -14), (-17.0, -14)
    portal(o1, -14, depth, C, -depth / 2)
    # layered front/back mouldings
    for sy in (-1, 1):
        b.push(Matrix() if sy < 0 else RZ(pi))
        y = -depth / 2
        o2 = [(x * 1.0, z) for x, z in inner(2.1)]
        portal(o2, 0.0, .9, W, y - .85, .25)
        portal(outer(14.6, 24.6, 5.0), 0.0, .7, C, y - .45, .1)
        for x, z0, z1 in ((8.2, 21.4, 26.9), (10.2, 19.9, 26.9), (12.2, 17.5, 26.0)):  # pilaster fins
            for sx in (-1, 1):
                b.box((sx * x, y - .5, (z0 + z1) / 2), (.75, 1.5, z1 - z0), C, .15)
        # orange chevron voussoirs
        a_, b__ = inner(.55, 25), inner(1.75, 25)
        for k in range(1, 25):
            if k % 2 == 0:
                continue
            if (k, sy) in ((7, -1), (17, 1)):
                continue
            b.prism([a_[k], b__[k], b__[k + 1], a_[k + 1]], .3, O, T(0, y - 1.1, 0), bev=.05)
        for sx in (-1, 1):
            for i in range(6):  # hazard stripes on the jambs
                z = .5 + i * 2.1
                p = [(11.5, z), (12.8, z + .75), (12.8, z + 1.8), (11.5, z + 1.05)]
                b.prism(p if sx > 0 else [(-q, w) for q, w in p][::-1], .3, O if i != 3 or sx > 0 else RU, T(0, y - 1.1, 0), bev=.05)
            # slid-open hangar leaves
            b.push(T(sx * 16.6, y - 1.55, 0))
            ww, hh = 6.6, 15.4
            for c in range(11):  # horizontal corrugated boards
                z = .5 + c * hh / 11
                h_ = hh / 11 - .07
                pl = b.jag(ww - .3, h_, .5 if c in (0, 1) else .28) if b.r.random() < .3 or c == 0 else [(0, 0), (ww - .3, 0), (ww - .3, h_), (0, h_)]
                if (c, sx * sy) in ((4, 1), (8, -1)):
                    pl = b.jag(ww - .3, h_, .8, 1)
                b.prism([(x - ww / 2 + .15, q + z) for x, q in pl], .22, O if c in (1, 2) else W, T(0, -.10 * (c % 2), 0) @ RX(-.02), bev=.07)
            for x in (-ww / 2, 0, ww / 2):
                b.box((x, -.1, hh / 2 + .5), (.42, .62, hh + .3), RS, .08)
            for x in (-1.65, 1.65):
                b.box((x, -.2, 11.8), (2.1, .4, 1.3), D, .12)
                b.box((x, -.34, 11.8), (1.7, .2, .9), GL, .04)
            for z in (.6, 5.4, 9.6, 15.6):
                b.box((0, -.12, z), (ww + .2, .56, .42), RS, .07)
            for i in range(6):
                b.prism([(-3 + i, 3.45), (-2.5 + i, 3.45), (-2.0 + i, 4.5), (-2.5 + i, 4.5)], .1, D if i % 2 else O, T(0, -.3, 0))
            b.bolts([(x, -.46, z) for z in (.6, 5.4, 9.6, 15.6) for x in (-2.8, -1.4, 0, 1.4, 2.8)], .1, .13, D)
            b.pop()
            b.box((sx * 16.4, y - 1.5, 16.6), (8.6, 1.5, .8), D, .1)
            for q in (-2.2, 2.2):
                b.box((sx * 16.4 + q, y - 1.6, 16.1), (.6, .5, .9), RU, .06)
            # buttress towers
            b.box((sx * 18.6, y + 1.8, 4), (3.4, 4.2, 36), C, .35)
            b.box((sx * 18.6, y + 1.8, 22.4), (4.2, 5.0, 1.0), C, .2)
            b.box((sx * 18.6, y + 1.8, 23.8), (2.4, 3.2, 1.8), W, .2)
            b.box((sx * 18.6, y - .1, 23.8), (1.6, .8, .9), LG, .08)
            b.lathe([(0, 0), (0, 0)], C, 3) if 0 else None
        # crown block: beacon housing + relief sun
        b.box((0, y - .5, 24.0), (13.5, 2.0, 3.6), C, .3)
        b.ring(1.6, 2.5, 0, pi, .5, O, 12, T(0, y - 1.85, 23.0), .08)
        b.ring(.01, 1.0, 0, pi, .45, RS, 8, T(0, y - 1.8, 23.0), .06)
        b.box((0, y - 1.7, 22.75), (6.4, .5, .4), O, .06)
        for x in (-5, -3.6, 3.6, 5):
            b.box((x, y - 1.6, 24), (.9, .6, 1.6), LG if abs(x) > 4 else D, .08)
        b.pop()
    # inner ribs and pipes under the vault
    for y in (-3, 0, 3):
        i0, i1 = inner(-.32), inner(.1)
        for k in range(len(i0) - 1):
            b.prism([i0[k], i1[k], i1[k + 1], i0[k + 1]], .6, RS, T(0, y - .3, 0))
    for sx in (-1, 1):
        b.tube([(sx * 10.35, -4.6, 9.5), (sx * 10.35, 4.6, 9.5)], .2, W, 8)
        b.tube([(sx * 10.35, -4.6, 8.9), (sx * 10.35, 4.6, 8.9)], .13, O, 6)
    # roof: broken parapet, plant, mast, catwalk
    for i in range(6):
        for sy in (-1, 1):
            if (i, sy) in ((4, -1), (1, 1)):
                b.rebar((-9.4 + i * 3.6, sy * 4.0, 26.4), (0, 0, 1), 5, 1.4, .6)
                continue
            b.box((-9.0 + i * 3.6, sy * 4.0, 27.1), (3.3, .8, 1.3), C, .12)
    b.box((-3, 0, 27.6), (6, 4, 2.4), D, .2)
    b.push(T(4.5, 0, 26.4)); b.lathe([(1.5, 0), (1.5, 2.6), (1.9, 2.8), (1.9, 3.3), (0, 3.7)], W, 14); b.pop()
    b.tube([(9, 1, 26), (9, 1, 36)], [.22, .08], RS, 6)
    for z in (30, 32, 34):
        b.box((9, 1, z), (2.6 - (z - 30) * .3, .1, .1), RS, 0)
    b.box((9, 1, 36.2), (.4, .4, .4), LG, .08)
    b.rebar((17, -3, 21.6), (.3, 0, 1), 6, 1.6, .8)
    return b, dict(clear=dict(width=20, height=16, crown=round(13.6 + 7.6 - .32, 2)), legs_to=-14)


def pad():
    b = B(51)
    R, tw = 23.0, 4.6
    n = 26
    a = math.acos(tw / R)
    for sx in (0, 1):  # two halves either side of the trench (trench runs along Y / glTF Z)
        b.push(RZ(pi * sx))
        arc = [(R * math.cos(t), R * math.sin(t)) for t in np.linspace(-a, a, n)]
        arc2 = [(x * .985, y * .985) for x, y in arc]
        m = len(arc)
        xs = [tw, 8.6, 13.5, 18.5]
        # deck as radial-ish strips for AO resolution
        k = lambda p, f: (tw + (p[0] - tw) * f, p[1], 0)
        for f0, f1 in ((0, .3), (.3, .62), (.62, .86), (.86, 1)):
            vs = [k(p, f0) for p in arc2] + [k(p, f1) for p in arc2]
            b.add(vs, [[i, i + m, i + 1 + m, i + 1] for i in range(m - 1) if True], C)
        vs = [(*p, 0) for p in arc2] + [(*p, -.35) for p in arc] + [(*p, -3.0) for p in arc] + [(p[0] * .9, p[1] * .9, -3.6) for p in arc]
        b.add(vs, [[i + q * m + m, i + 1 + q * m + m, i + 1 + q * m, i + q * m] for q in range(3) for i in range(m - 1)], C)
        # trench walls
        yy = np.linspace(-R * math.sin(a), R * math.sin(a), 9)
        vs = [(tw, y, 0) for y in yy] + [(tw, y, -7) for y in yy]
        b.add(vs, [[i, i + 1, i + 10, i + 9] for i in range(8)], C)
        for y in (-18, -12, -6, 6, 12, 18):
            b.box((tw - .15, y, -3.6), (.7, 1.0, 6.4), D, .1)
        b.box((tw + .5, -16, .02), (.7, 11, .24), O, .05)
        b.box((tw + .5, 16, .02), (.7, 11, .24), O, .05)
        for t in np.linspace(-a + .12, a - .12, 12):  # rim plates + lamps
            b.push(RZ(t)); b.box((R - .35, 0, -.1), (1.1, 2.6, .5), O if int(t * 10) % 2 else W, .08)
            if int(round(t * 10)) % 3 == 0:
                b.box((R - .3, 0, .28), (.5, .5, .4), LG, .06)
            b.pop()
        for t in (-.95, -.3, .35, 1.0):  # piers
            b.beam((17 * math.cos(t), 17 * math.sin(t), -14), (17 * math.cos(t), 17 * math.sin(t), -3), 3.2, 3.2, C, 'oct', caps=False)
        b.pop()
    # deflector + trench floor
    b.box((0, 0, -7.2), (tw * 2 + 1.5, 44, .6), C, .1)
    b.push(T(-tw, 0, -7) @ RZ(pi / 2) @ T(0, -tw * 2, 0))
    b.prism([(-7, 0), (7, 0), (3.6, 1.0), (1.2, 2.8), (0, 5.0), (-1.2, 2.8), (-3.6, 1.0)], tw * 2, D)
    b.pop()
    # flush launch table ring bridging the trench, with hold-down shoes
    b.lathe([(5.6, -1.3), (9.2, -1.3), (9.2, .02), (5.6, .02), (5.6, -1.3)], D, 32)
    b.lathe([(6.2, .02), (6.2, .06), (8.6, .06), (8.6, .02)][::-1], RU, 32)
    for k in range(3):
        b.push(RZ(-pi / 2 + (k + .5) * 2 * pi / 3 + pi / 3)); b.box((8.3, 0, .0), (2.6, 2.4, .14), O, .05); b.pop()
    for r_, w_ in ((14.0, .5), (19.5, .35)):  # painted guide rings
        for sx in (0, 1):
            aa = math.acos(min(1, (tw + .8) / r_))
            b.push(RZ(pi * sx) @ RX(-pi / 2) @ T(0, -.02, 0) @ Matrix.Diagonal((1, 1, -1, 1)))
            for i in range(9):
                t0, t1 = -aa + 2 * aa * i / 9, -aa + 2 * aa * (i + .82) / 9
                P = lambda r, t: (r * math.cos(t), 0, r * math.sin(t))
                q = [P(r_, t0), P(r_ + w_, t0), P(r_ + w_, (t0 + t1) / 2), P(r_ + w_, t1), P(r_, t1), P(r_, (t0 + t1) / 2)]
                if b.r.random() < .85:
                    b.add(q, [[5, 4, 3, 2, 1, 0]], O)
            b.pop()
    for i in range(7):
        b.push(RZ(b.r.uniform(0, 6.28)) @ T(b.r.uniform(11, 20), 0, 0))
        s_ = b.r.uniform(.4, 1.0); b.box((0, 0, s_ * .2), (s_ * 1.4, s_, s_ * .6), C, .1); b.pop()
    return b, dict(trench=dict(width=9.2, depth=7, axis='z'), radius=R)


# ------------------------------------------------------------------ props
def turbine_tower():
    b = B(61)
    H = 60
    r = lambda z: 2.1 - .95 * z / H
    b.lathe([(5, -2), (5, .5), (4.6, .9), (2.9, .9)], C, 20)
    zz = [.9, 6, 12, 20, 28, 36, 44, 50, 54, 58.6]
    b.lathe([(r(z), z, RS if z in (50,) else W) for z in zz], W, 20)
    for z in (.9, 20, 36, 50, 54):
        b.lathe([(r(z), z - .16), (r(z) + .14, z - .1), (r(z) + .14, z + .1), (r(z), z + .16)], RS if z >= 50 else D, 20)
    b.bolts([(math.cos(a) * 3.6, math.sin(a) * 3.6, .9) for a in np.linspace(0, 2 * pi, 12, endpoint=False)], .25, .16, RU, 'z')
    b.box((0, -2.05, 2.5), (1.5, .5, 2.8), D, .15)
    b.box((0, -2.2, 2.45), (1.1, .4, 2.3), O, .1)
    for z in np.arange(4.5, 57, .9):
        b.box((0, r(z) + .22, z), (.55, .06, .06), D, 0)
    for x in (-.3, .3):
        b.beam((x, r(4) + .22, 4), (x, r(57) + .22, 57), .06, .06, D, caps=False)
    for _ in range(14):
        z = b.r.uniform(2, 56)
        b.patch(r, b.r.uniform(0, 6.28), z, b.r.uniform(.5, 1.5), b.r.uniform(1, 4.5), RU)
    b.push(T(0, 0, 60.3))
    b.box((0, 1.1, 0), (3.0, 7.4, 3.0), W, .55)
    b.box((0, 4.9, .1), (2.3, .5, 2.2), D, .3)
    b.box((0, 1.6, 1.6), (1.6, 2.6, .5), D, .12)
    b.prism([(-1.5, -1.4), (1.5, -1.4), (1.5, -.6), (-1.5, -.6)], .1, O, T(0, -2.75, 0)) if 0 else None
    b.box((0, 2.2, 0), (3.08, .9, 3.08), RS, .5)
    b.push(RX(pi / 2)); b.lathe([(1.35, 2.5), (1.25, 3.0), (.8, 3.05), (.8, 3.7)], D, 16); b.pop()
    b.tube([(.6, 3.4, 1.4), (.6, 3.4, 3.4)], .06, D, 5)
    b.box((.6, 3.4, 3.5), (.3, .3, .3), LG, .05)
    b.pop()
    return b, dict(hub=wk.g((0, -4.0, 60.3)), rotor_axis='z')


def turbine_rotor():
    b = B(62)
    b.push(RX(pi / 2))
    b.lathe([(0, -.35), (1.2, -.35), (1.4, .1, W), (1.4, .9, RS), (1.15, 1.6, RS), (.65, 2.15, RS), (0, 2.4)], D, 18)
    b.pop()
    st = [(1.0, .55, .55, 0), (2.6, .60, .55, .1), (4.8, 1.25, .36, .42), (8, 1.15, .26, .30), (13, .86, .18, .17), (18.5, .60, .12, .08), (22.6, .36, .07, .03), (24, .12, .03, 0)]
    for k in range(3):
        b.push(RY(2 * pi * k / 3))
        n = 10
        vs = []
        for z, c, t, tw in st:
            for i in range(n):
                a = 2 * pi * i / n
                x = math.cos(a) * c + (0 if z < 3 else c * .45)
                y = math.sin(a) * t * (1 if z < 3 else (.55 + .45 * -math.cos(a)))
                q = tw + .06
                vs.append((x * math.cos(q) - y * math.sin(q), x * math.sin(q) + y * math.cos(q) - .5, z))
        ms = []
        fs = []
        for j in range(len(st) - 1):
            for i in range(n):
                fs.append([j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i])
                ms.append(RS if j == 5 or j == 0 else W)
        fs.append([(len(st) - 1) * n + i for i in range(n)])
        ms.append(RS)
        b.add(vs, fs, ms)
        b.push(T(0, -.5, 0)); b.lathe([(.62, 1.1), (.8, 1.15), (.8, 1.55), (.62, 1.6)], D, 12); b.pop()
        b.pop()
    return b, {}


def frame_ruin(b, nx, ny, nf, sx, sy, sz, steel=False, keep=.8):
    cw = .9 if not steel else .55
    kind, mt = ('oct', C) if not steel else ('H', RS)
    ht = {}
    for i in range(nx + 1):
        for j in range(ny + 1):
            full = nf - (0 if b.r.random() < keep - .2 * (i / max(nx, 1)) else int(b.r.integers(1, nf + 1)))
            ht[i, j] = full
            x, y = (i - nx / 2) * sx, (j - ny / 2) * sy
            top = full * sz + (b.r.uniform(.6, 2.6) if full < nf else .6)
            b.beam((x, y, -1.5), (x, y, max(1.2, top)), cw, cw, mt, kind, up=(0, 1, 0))
            if not steel:
                b.rebar((x, y, max(1.2, top)), (0, 0, 1), 4, 1.3, cw * .32, .04)
            b.box((x, y, .2), (cw * 2, cw * 2, .7), C, .12)
    for f in range(1, nf + 1):
        for i in range(nx + 1):
            for j in range(ny + 1):
                x, y, z = (i - nx / 2) * sx, (j - ny / 2) * sy, f * sz
                for di, dj in ((1, 0), (0, 1)):
                    i2, j2 = i + di, j + dj
                    if i2 > nx or j2 > ny:
                        continue
                    a = ht[i, j] >= f
                    c = ht[i2, j2] >= f
                    p, q = V((x, y, z)), V((x + di * sx, y + dj * sy, z))
                    bw, bh = (.7, 1.0) if not steel else (.4, .6)
                    if a and c:
                        b.beam(p, q, bw, bh, mt, 'oct' if not steel else 'H', caps=False)
                        if steel and b.r.random() < .6:
                            b.beam(p - V((0, 0, sz)), q, .22, .22, RS, 'L', caps=False)
                    elif a or c:  # snapped beam, sagging stub
                        if not a:
                            p, q = q, p
                        e = p.lerp(q, b.r.uniform(.3, .6)) + V((0, 0, -b.r.uniform(.1, 1.2)))
                        b.beam(p, e, bw, bh, mt, 'oct' if not steel else 'H')
                        b.rebar(e, e - p, 4, 1.2, .3, .04)
        for i in range(nx):
            for j in range(ny):
                if all(ht[i + a, j + c] >= f for a in (0, 1) for c in (0, 1)) and b.r.random() < .75:
                    b.push(T((i - nx / 2) * sx, (j - ny / 2) * sy, f * sz + .75) @ RX(pi / 2) @ Matrix.Diagonal((1, 1, -1, 1)))
                    b.prism((b.jag(sx, sy, b.r.uniform(.2, .55)) if b.r.random() < .75 else [(0, 0), (sx, 0), (sx, sy), (0, sy)])[::-1], .35 if not steel else .14, C if not steel else D)
                    b.pop()
    return ht


def rubble(b, n, r0, r1, smax_=2.0):
    for _ in range(n):
        s_ = b.r.uniform(.4, smax_)
        a, q = b.r.uniform(0, 6.28), b.r.uniform(r0, r1)
        b.box((math.cos(a) * q, math.sin(a) * q, s_ * .22), (s_ * 1.3, s_, s_ * .65), C, .1 * s_, Matrix.Rotation(b.r.uniform(-.5, .5), 3, 'X') @ Matrix.Rotation(b.r.uniform(0, 3), 3, 'Z'))


def ruin_a():
    b = B(73)
    frame_ruin(b, 3, 2, 3, 6.0, 5.5, 5.6)
    for i, bay in enumerate((0, 1, 2)):  # infill walls with window holes
        x = -9 + bay * 6 + .5
        if bay == 1:
            b.prism([(0, 0), (5, 0), (5, 1.4), (0, 1.4)], .4, C, T(x, -5.7, 0))
            continue
        b.prism(broken_top(b, 5, 4.6, 1.4 if bay else .1, 7, 'r' if bay else None), .4, C, T(x, -5.7, 0))
        b.box((x + 2.5, -5.75, 2.4), (2.2, .5, 1.6), D, .1)
    b.box((-6, 5.5, 8), (5, .4, 4.4), W, .06)
    b.tube([(-9.6, -6.2, 0), (-9.6, -6.2, 13), (-7, -6.2, 14.4)], .3, O, 8)
    rubble(b, 14, 5, 12)
    return b, {}


def ruin_b():
    b = B(82)
    frame_ruin(b, 2, 2, 4, 5.2, 5.2, 5.4, True, .86)
    b.push(T(0, 0, 22.4))
    b.lathe([(0, 0), (2.4, .6, RU), (3.2, 1.8, W), (3.2, 4.2, RS), (3.2, 5.2, W), (3.2, 7, W), (2.2, 8.2, W), (0, 8.9)], W, 18)
    for z in (1.8, 4.2, 5.2, 7):
        b.lathe([(3.2, z - .12), (3.32, z - .08), (3.32, z + .08), (3.2, z + .12)], D, 18)
    for _ in range(5):
        b.patch(3.2, b.r.uniform(0, 6.28), b.r.uniform(2.6, 6), 1.8, 1.8, RU)
    b.pop()
    for s_ in (-1, 1):
        b.beam((-5.2, s_ * 2.0, 22.0), (5.2, s_ * 2.0, 22.0), .4, .7, RS, 'H')
    b.rail((-5.2, -5.4, 11.6), (5.2, -5.4, 11.6), miss=.25)
    for q in range(3):
        b.push(T(-5 + q * 2.6, -5.5, 5.8)); b.prism(b.jag(2.5, 5, .4), .08, W if q != 1 else O); b.pop()
    b.tube([(5.8, 0, 0), (5.8, 0, 20), (3.4, 0, 22.4)], .26, W, 8)
    rubble(b, 8, 5, 9, 1.4)
    return b, {}


def ruin_c():
    b = B(93)
    b.box((0, 0, .3), (26, 6.5, 1.2), C, .2)
    for i in range(4):  # arcade: arches cut as polygons
        x = -12.5 + i * 6.25
        h = [11.5, 12.2, 9.6, 6.6][i]
        t = np.linspace(0, pi, 9)
        arch = [(3.125 + 2.1 * math.cos(a), 4.4 + 2.1 * math.sin(a)) for a in t]
        top = broken_top(b, 6.25, h, 1.2 if i < 2 else 3.4, 7, 'r')[2:]
        if h - 3 < 7:
            b.prism([(0, 0), (1.05, 0), (1.05, 4.4), (1.6, 6.0), (.7, 6.6), (0, 6.2)], 1.4, C, T(x, -.7, .8))
            b.rebar((x + 1, 0, 6.8), (1, 0, .4), 6, 1.8, .4)
            continue
        b.prism([(0, 0), (1.02, 0)] + arch[::-1] + [(5.22, 0), (6.25, 0)] + top, 1.4, C, T(x, -.7, .8))
        b.ring(2.1, 2.7, 0, pi, .3, O if i != 1 else RS, 12, T(x + 3.125, -.95, 5.2), .06)
        b.box((x, -.1, 5), (1.3, 2.4, 9.4 if i < 2 else 7), C, .18)
    b.box((-6.2, -.2, 12.6), (12.0, 2.6, .8), C, .15)
    b.beam((-3, .8, 11.6), (9, 4.5, 1.2), .6, .7, RS, 'H')
    b.tube([(-12, -1.3, 9.2), (-1, -1.3, 9.2), (3.5, -1.3, 8.0), (4.5, -1.6, 5.6)], .28, W, 8)
    for x in (-10.5, -6.2, -2):
        b.box((x, -1.0, 9.2), (.3, .9, .9), RU, .05)
    rubble(b, 16, 3, 12, 1.8)
    return b, {}


def dish():
    b = B(103)
    b.lathe([(5.2, -1.5), (5.2, .8), (4.8, 1.1), (3.0, 1.1), (2.6, 6.0), (3.1, 6.6), (3.1, 7.2), (0, 7.2)], C, 16)
    b.lathe([(2.75, 7.2), (2.75, 8.0), (2.3, 8.3), (0, 8.3)], D, 16)
    b.box((0, -2.75, 2.6), (1.4, .6, 2.6), O, .12)
    for sx in (-1, 1):
        b.push(T(sx * 2.5 + .35, 0, 8) @ RZ(pi / 2))
        b.prism([(-2.0, 0), (2.0, 0), (1.1, 5.2), (.5, 5.9), (-.5, 5.9), (-1.1, 5.2)], .7, RS, bev=.08)
        b.pop()
        b.push(T(sx * 2.9, 0, 12.6) @ RY(pi / 2)); b.lathe([(1.0, -.6), (1.0, .6), (0, .6)] if sx > 0 else [(0, -.6), (1.0, -.6), (1.0, .6)], D, 12); b.pop()
    b.push(T(0, 0, 12.6) @ RX(math.radians(50)))
    b.box((0, 0, -.2), (4.6, 2.2, 1.8), D, .2)
    b.lathe([(2.0, .4), (2.4, 1.6), (0, 1.6)], RS, 14)
    f = lambda r: 1.7 + r * r / 26
    rs = [0.8, 2.8, 5.0, 7.2, 9.0]
    n = 24
    miss = {(3, 4), (3, 5), (2, 4), (3, 15), (1, 9), (3, 16), (3, 20)}
    for j in range(4):
        for i in range(n):
            if (j, i) in miss:
                continue
            a0, a1 = 2 * pi * (i + .02) / n, 2 * pi * (i + .98) / n
            r0, r1 = rs[j] + .02, rs[j + 1] - .02
            P = lambda r, a, o: (r * math.cos(a), r * math.sin(a), f(r) + o)
            vs = [P(r0, a0, 0), P(r1, a0, 0), P(r1, a1, 0), P(r0, a1, 0), P(r0, a0, -.1), P(r1, a0, -.1), P(r1, a1, -.1), P(r0, a1, -.1)]
            b.add(vs, [[0, 1, 2, 3], [7, 6, 5, 4], [5, 6, 2, 1], [4, 5, 1, 0], [6, 7, 3, 2]], RS if j == 3 and i % 6 < 1 else W)
    for i in range(12):  # back ribs
        a = 2 * pi * i / 12
        p = [(r * math.cos(a), r * math.sin(a), f(r) - .3) for r in (1.6, 4, 6.5, 8.9)]
        for u, v_ in zip(p, p[1:]):
            b.beam(u, v_, .16, .45, RS, 'box', caps=False)
        b.beam((1.9 * math.cos(a), 1.9 * math.sin(a), .5), p[2], .16, .16, RS, caps=False)
    for r in (5, 8.9):
        b.tube([(r * math.cos(t), r * math.sin(t), f(r) - .25) for t in np.linspace(0, 2 * pi, 24, endpoint=False)], .12, RS, 5, closed=True)
    for k in range(3):
        a = 2 * pi * k / 3 + pi / 2
        b.beam((6.6 * math.cos(a), 6.6 * math.sin(a), f(6.6)), (.4 * math.cos(a), .4 * math.sin(a), 9.6), .18, .18, D, caps=False)
    b.push(T(0, 0, 8.6)); b.lathe([(0, 0), (.9, .2), (.7, 1.3), (.4, 1.7), (0, 1.7)], O, 12); b.pop()
    b.pop()
    return b, {}


def tank():
    b = B(113)
    R, cz = 6.6, 11.2
    prof = []
    for i in range(15):
        t = -pi / 2 + pi * i / 14
        prof.append((max(0, R * math.cos(t)), cz + R * math.sin(t), RS if i in (6, 7) else W))
    b.lathe(prof, W, 28)
    rad = lambda z: math.sqrt(max(.01, R * R - (z - cz) ** 2))
    for z in (cz - 4.2, cz, cz + 4.2):
        r = rad(z)
        b.lathe([(r - .05, z - .16), (r + .12, z - .1), (r + .12, z + .1), (r - .05, z + .16)], D, 28)
    n = 8
    for k in range(n):
        a, a2 = 2 * pi * k / n, 2 * pi * (k + 1) / n
        p, q = V((math.cos(a) * 6.5, math.sin(a) * 6.5, 0)), V((math.cos(a2) * 6.5, math.sin(a2) * 6.5, 0))
        b.box(p + V((0, 0, .1)), (1.7, 1.7, 1.2), C, .15)
        b.tube([p + V((0, 0, .5)), p + V((0, 0, cz + .6))], .38, W if k % 3 else RU, 8)
        if k not in (2, 5):
            b.beam(p + V((0, 0, 1.2)), q + V((0, 0, 7.6)), .16, .16, RS, caps=False)
            b.beam(q + V((0, 0, 1.2)), p + V((0, 0, 7.6)), .16, .16, RS, caps=False)
        b.beam(p + V((0, 0, 7.8)), q + V((0, 0, 7.8)), .28, .34, RS, caps=False)
        o = 1.22
        u, w = p * o + V((0, 0, cz + .1)), q * o + V((0, 0, cz + .1))
        pi_, qi = p * 1.0 + V((0, 0, cz + .1)), q * 1.0 + V((0, 0, cz + .1))
        if k != 5:
            b.add([pi_, u, w, qi, *(x - V((0, 0, .14)) for x in (pi_, u, w, qi))], [[0, 1, 2, 3], [7, 6, 5, 4], [5, 6, 2, 1], [4, 5, 1, 0], [6, 7, 3, 2]], D)
            b.rail(u, w, 1.1, 2.4, O, miss=.1)
    b.push(T(0, 0, cz + R - .1)); b.lathe([(1.3, -.2), (1.3, .6), (1.6, .7), (1.6, 1.0), (0, 1.0)], D, 14); b.pop()
    b.rail((-1.6, -1.6, cz + R - .5), (1.6, -1.6, cz + R - .5), 1.5, 1.6, O)
    b.tube([(0, 0, cz + R + .8), (0, 0, cz + R + 1.9), (0, -2.4, cz + R + 1.9), (0, -7.6, cz + 3), (0, -8.4, cz - 1), (0, -8.4, .3)], .32, W, 8)
    b.tube([(0, 0, cz - R + .1), (0, 0, 1.8), (0, 5, 1.0), (0, 10, 1.0)], .45, RU, 8)
    for _ in range(12):
        z = b.r.uniform(cz - 4, cz + 4.6)
        b.patch(rad, b.r.uniform(0, 6.28), z, b.r.uniform(.8, 2.6), b.r.uniform(.8, 2.6), RU, .06)
    return b, {}


def pylon_shaft():
    b = B(1)
    for sx in (-1, 1):
        x = sx * 4.6
        w, d, c, g_ = 1.15, 1.35, .28, .22
        p = [(-w + c, -d), (-.45, -d), (-.32, -d + g_), (.32, -d + g_), (.45, -d), (w - c, -d), (w, -d + c), (w, d - c), (w - c, d), (.45, d), (.32, d - g_), (-.32, d - g_), (-.45, d), (-w + c, d), (-w, d - c), (-w, -d + c)]
        b.sweep((x, 0, 0), (x, 0, 1), [(q[0], q[1]) for q in p], C, up=(0, 1, 0), caps=False)
    return b, dict(note='open ends, y 0..1, tile/scale in y; legs at x=+-4.6')


def pylon_brace():
    b = B(2)
    b.box((0, 0, 0), (7.4, 1.7, 1.5), C, .2)
    for sx in (-1, 1):
        b.box((sx * 4.6, 0, 0), (2.75, 3.1, 1.1), C, .2)
        b.box((sx * 4.6, -1.62, 0), (1.3, .16, .6), RU, .04)
    b.rebar((1.2, -.5, -.75), (0, 0, -1), 4, .6, .5, .035)
    return b, dict(note='optional H cross-bar for tall pylons, centred on y=0')


def pylon_cap():
    b = B(3)
    y0 = -1.75
    b.prism([(-5.9, -3.0), (5.9, -3.0), (8, -1.55), (8, -.55), (-8, -.55), (-8, -1.55)], 3.5, C, T(0, y0, 0), bev=.18)
    b.box((0, 0, -.42), (16.2, 3.9, .34), C, .08)
    for x in (-6, -2, 2, 6):  # bearings that carry the deck
        b.box((x, 0, -.13), (1.5, 1.6, .26), D, .05)
        b.bolts([(x + dx, dy, -.25) for dx in (-.95, .95) for dy in (-.55, .55)], .14, .09, RU, 'z')
    for sx in (-1, 1):
        b.box((sx * 4.6, 0, -3.1), (2.9, 3.2, .5), C, .12)
        b.box((sx * 7.95, 0, -1.05), (.3, 2.6, .8), RS, .06)
        for y in (-1.79, 1.79):
            b.box((sx * 4.6, y, -1.75), (2.2, .16, 1.2), RU, .04)
    b.tube([(-7.4, -2.0, -1.0), (7.4, -2.0, -1.0)], .14, W, 6)
    return b, dict(note='top y=0, legs meet it at y=-3.35')


def rail_post():
    b = B(1)
    b.box((0, 0, .04), (.34, .30, .08), D, .02)
    b.beam((0, 0, .06), (0, 0, 1.0), .16, .2, W, 'oct', caps=False)
    b.box((0, 0, 1.03), (.22, .26, .12), O, .03)
    b.box((-.1, 0, .62), (.08, .3, .22), RU, 0)
    b.box((-.1, 0, .92), (.08, .3, .14), RU, 0)
    return b, dict(rail_heights=[.62, .92])


def lamp():
    b = B(2)
    b.lathe([(.42, 0), (.42, .25), (.24, .4), (.2, .5)], C, 10)
    pts = [(0, 0, .3), (.03, 0, 2), (-.06, 0, 4), (.05, 0, 5.6), (.35, 0, 6.5), (1.0, 0, 7.0), (1.8, 0, 7.02)]
    b.tube(pts, [.17, .15, .13, .12, .11, .1, .09], W, 10)
    b.lathe([(.18, 1.2), (.24, 1.22), (.24, 1.5), (.17, 1.52)], O, 10)
    b.box((.2, 0, 1.0), (.16, .26, .5), D, .03)
    b.push(T(2.15, 0, 6.95) @ RY(.16))
    b.box((0, 0, .06), (1.15, .5, .18), D, .06)
    b.box((0, 0, .17), (.8, .34, .12), O, .04)
    b.box((0, 0, -.05), (.92, .36, .06), LG, 0)
    b.pop()
    return b, dict(light=wk.g((2.15, 0, 6.85)))


def crate():
    b = B(3)
    s_ = .8
    b.box((0, 0, s_), (1.4, 1.4, 1.4), O, .05)
    for a in (-1, 1):
        for c in (-1, 1):
            b.box((a * .7, c * .7, s_), (.22, .22, 1.24), D, .04)
            b.box((0, a * .7, s_ + c * .7), (1.24, .22, .22), D, .04)
            b.box((a * .7, 0, s_ + c * .7), (.22, 1.24, .22), D, .04)
            for e in (-1, 1):
                b.box((a * .67, c * .67, s_ + e * .67), (.30, .30, .30), RS, .07)
    for k in range(4):  # diagonal straps, puffin-orange hazard plate
        b.push(T(0, 0, s_) @ RZ(k * pi / 2))
        b.beam((-.58, -.74, -.58), (.58, -.74, .58), .16, .08, W, 'box', up=(0, 1, 0), caps=False)
        b.box((0, -.77, 0), (.5, .1, .5), D, .03, Matrix.Rotation(pi / 4, 3, 'Y'))
        b.box((0, -.82, 0), (.22, .06, .22), LG, .02, Matrix.Rotation(pi / 4, 3, 'Y'))
        b.pop()
    b.box((0, 0, 1.54), (.7, .7, .08), W, .03)
    b.tube([(-.25, 0, 1.55), (-.25, 0, 1.7), (.25, 0, 1.7), (.25, 0, 1.55)], .04, D, 6)
    return b, {}


def spring_pad():
    b = B(4)
    b.lathe([(1.5, 0, D), (1.5, .14, D), (1.38, .24, D), (1.26, .24, D), (1.22, .16, D), (1.0, .16)], D, 28)
    for k in range(8):
        b.push(RZ(2 * pi * k / 8)); b.box((1.36, 0, .2), (.3, .42, .2), O, .05); b.pop()
    for j in range(3):  # squashed coil
        z = .22 + j * .13
        b.tube([(math.cos(t) * .92, math.sin(t) * .92, z + t / (2 * pi) * .11) for t in np.linspace(0, 2 * pi, 18, endpoint=False)], .055, RU, 6, closed=True)
    b.lathe([(.98, .58, RS), (1.24, .62, RS), (1.28, .70, RS), (1.24, .80, LG), (1.06, .84, O), (1.0, .82, O), (.7, .88, O), (.42, .90, W), (.40, .94, W), (0, .97)], O, 28)
    b.lathe([(0, .58), (.98, .58)], D, 28)
    for k in range(3):  # upward chevrons
        b.push(RZ(2 * pi * k / 3 + pi / 2) @ T(.72, 0, .885))
        b.prism([(-.16, -.22), (.0, -.22), (.16, 0), (.0, .22), (-.16, .22), (0, 0)], .05, W, RX(-pi / 2) @ T(0, -.03, 0)) if 0 else b.box((0, 0, 0), (.12, .34, .05), W, .015)
        b.pop()
    return b, dict(top=.97)


def boost_pad_frame():
    b = B(5)
    for sx in (-1, 1):
        b.beam((sx * 1.86, -2.5, .055), (sx * 1.86, 2.5, .055), .28, .11, D, 'oct')
        b.box((sx * 1.70, 0, .05), (.05, 4.5, .08), LG, 0)
        for y in (-2.36, 2.36):
            b.box((sx * 1.86, y, .06), (.36, .36, .12), O, .03)
        b.bolts([(sx * 1.88, y, .11) for y in (-1.6, -.55, .55, 1.6)], .01, .06, RU, 'z')
    for sy in (-1, 1):
        b.beam((-1.7, sy * 2.38, .05), (1.7, sy * 2.38, .05), .24, .10, D, 'oct')
    b.box((0, 0, .008), (3.5, 4.6, .016), D, 0)
    return b, dict(surface=dict(width=3.35, length=4.5, y=.03))


def ring_gate():
    b = B(6)
    r, cz, d = 9.0, 4.5, 2.4
    N = 48
    ap = 11.6
    b.push(T(0, 0, cz))

    def hexr(t, a):
        q = (t % (pi / 3)) - pi / 6
        return a / math.cos(q)
    # nut body: bore, chamfered faces, hex flats (flat side down)
    ts = [2 * pi * i / N for i in range(N)]
    # sections: (radius fn, y)
    secs = [(lambda t: r, d / 2 - .35, O), (lambda t: r + .35, d / 2, O), (lambda t: r + .95, d / 2, D), (lambda t: r + 1.0, d / 2 - .16, LG), (lambda t: r + 1.4, d / 2 - .16, D), (lambda t: r + 1.45, d / 2, O), (lambda t: min(hexr(t, ap) - .3, ap + .7), d / 2, O), (lambda t: hexr(t, ap), d / 2 - .55, O)]
    rows = [(f, y, m) for f, y, m in secs] + [(f, -y, None) for f, y, m in secs[::-1]]
    mats = [m for _, _, m in secs[:-1]] + [O] + [m for _, _, m in secs[:-1]][::-1] + [O]
    vs = [(f(t) * math.cos(t), -y, f(t) * math.sin(t)) for f, y, _ in rows for t in ts]
    fs, ms = [], []
    R_ = len(rows)
    for j in range(R_):
        k = (j + 1) % R_
        for i in range(N):
            i2 = (i + 1) % N
            fs.append([j * N + i, k * N + i, k * N + i2, j * N + i2])
            ms.append(mats[j])
    b.add(vs, fs, ms)
    for k in range(6):  # corner clamps, flat bars
        b.push(RY(-(k * pi / 3)))
        b.box((13.0, 0, 0), (1.5, d + .5, 1.9), D, .2)
        b.box((13.35, 0, 0), (1.1, d - .5, .7), LG, .12)
        for sy in (-1, 1):
            b.push(RY(-pi / 6)); b.box((11.15, sy * (d / 2 + .02), 0), (.5, .24, 3.4), RS, .07); b.pop()
        b.pop()
    b.pop()
    return b, dict(center=[0, cz, 0], inner_radius=r, deck_half_width_clear=7.79)


def drone():
    b = B(7)
    b.push(T(0, 0, .8))
    b.lathe([(0, -.40, D), (.30, -.38, D), (.46, -.27, RU), (.56, -.10, O), (.58, .02, O), (.55, .14, D), (.56, .17, D), (.52, .22, RU), (.42, .34, RU), (.22, .43, D), (.2, .47, D), (0, .49)], RU, 22)
    for k in range(10):
        a = 2 * pi * k / 10 + .3
        b.push(RZ(a) @ T(.545, 0, .155) @ RY(pi / 2)); b.lathe([(.035, 0), (.03, .04), (0, .045)], W, 6); b.pop()
    # one big grumpy eye
    b.push(T(0, -.44, .0) @ RX(pi / 2))
    b.lathe([(.30, -.05), (.31, .10), (.25, .15), (.21, .08)], D, 16)
    b.lathe([(.22, .07), (.17, .12), (0, .15)], LG, 16)
    b.lathe([(.075, .145), (.05, .165), (0, .17)], D, 10)
    b.pop()
    for sx in (-1, 1):  # brows meeting in a scowl, cheek bolts, underbite
        b.box((sx * .17, -.62, .17), (.40, .17, .12), RS, .035, Matrix.Rotation(sx * -.42, 3, 'Y'))
        b.box((sx * .10, -.60, -.23), (.07, .07, .10), W, .02)
    b.box((0, -.53, -.29), (.46, .20, .09), D, .03)
    # shell plates and a bent antenna
    b.box((0, .28, .33), (.34, .30, .08), W, .03, Matrix.Rotation(-.6, 3, 'X'))
    b.tube([(.08, .05, .46), (.10, .06, .62), (.18, .08, .72), (.17, .08, .84)], .018, D, 5)
    b.push(T(.17, .08, .87)); b.lathe([(0, -.05), (.045, 0), (0, .05)], O, 8); b.pop()
    props = {}
    for sx, nm in ((-1, 'drone_propR'), (1, 'drone_propL')):
        # facing +Z in glTF: the drone's own left is +X
        b.tube([(sx * .48, .04, .05), (sx * .62, .05, .16), (sx * .76, .05, .16)], .055, D, 8)
        c = (sx * .98, .05, .16)
        b.push(T(*c))
        b.lathe([(.27, -.07), (.31, -.08), (.31, .08), (.27, .07), (.27, -.07)], O if sx > 0 else W, 18)
        b.box((0, 0, -.055), (.56, .05, .03), D, 0)
        b.box((0, 0, -.055), (.05, .56, .03), D, 0)
        b.pop()
        props[nm] = (c[0], c[1], c[2] + .85)
        # crab claws, tucked and ready
        b.tube([(sx * .34, -.30, -.26), (sx * .56, -.46, -.36), (sx * .52, -.68, -.40)], [.06, .05, .055], RU, 7)
        b.push(T(sx * .50, -.70, -.40) @ RZ(sx * .28))
        for s2, L in ((1, .30), (-1, .24)):
            b.prism([(0, 0), (.12 * 1, -.02), (L * .75, .06), (L, .0), (L * .8, .15), (.1, .16)] if s2 > 0 else [(0, -.02), (.1, -.13), (L * .8, -.13), (L, -.02), (L * .7, -.04), (.12, -.03)],
                    .10, RS if s2 > 0 else D, RZ(-pi / 2) @ T(0, -.05, 0), bev=.015)
        b.pop()
        for k in range(2):  # dangling legs
            y = .02 + k * .24
            b.tube([(sx * .34, y, -.30), (sx * .50, y + .03, -.42), (sx * .44, y + .06, -.62)], [.04, .035, .015], D, 6)
    b.pop()
    return b, dict(children=props, propeller_axis='y')


def prop():
    b = B(8)
    b.lathe([(.05, -.03), (.055, .03), (0, .06)], D, 8)
    for k in range(3):
        b.push(RZ(2 * pi * k / 3))
        vs = [(.04, -.03, -.012), (.24, -.05, -.02), (.25, .02, .014), (.04, .03, .02)]
        vs += [(x, y, z - .012) for x, y, z in vs]
        b.add(vs, [[0, 1, 2, 3], [7, 6, 5, 4], [0, 4, 5, 1], [1, 5, 6, 2], [2, 6, 7, 3], [3, 7, 4, 0]], W)
        b.pop()
    return b, {}


ASSETS = [rocket, gantry_a, gantry_b, blockhouse, gate, pad, turbine_tower, turbine_rotor, ruin_a, ruin_b, ruin_c, dish, tank,
          pylon_shaft, pylon_brace, pylon_cap, rail_post, lamp, crate, spring_pad, boost_pad_frame, ring_gate, drone]
SUB = dict(rocket=4.5, blockhouse=4.2, gate=4.0, pad=4.5, gantry_a=0, gantry_b=0, turbine_tower=0, ruin_c=3.5, ruin_a=3.5, pylon_cap=2.2)
SMALL = dict(gantry_a=3.6, gantry_b=3.6, ruin_b=4.5, crate=.5, spring_pad=.5, drone=.35, rail_post=.5, lamp=1.0, boost_pad_frame=.3, turbine_rotor=2.0, pylon_shaft=1.2, pylon_cap=2.0, pylon_brace=1.5, drone_propL=.2, drone_propR=.2, ring_gate=2.0)
FLOAT = {'turbine_rotor', 'drone', 'pylon_shaft', 'pylon_brace', 'pylon_cap', 'drone_propL', 'drone_propR', 'gate', 'pad', 'ring_gate'}
VINES = dict(gantry_a=180, gantry_b=130, blockhouse=200, gate=150, rocket=20, ruin_a=45, ruin_b=40, ruin_c=45, dish=20, tank=24, pylon_cap=22, pad=30, turbine_tower=8, lamp=4, ring_gate=20)


def nz(p, f, k=0.):
    """cheap smooth pseudo-noise in [-1,1]"""
    x, y, z = p[:, 0] * f, p[:, 1] * f, p[:, 2] * f
    return (np.sin(x * 1.3 + 2.1 * np.sin(y * .7 + k) + k) * np.sin(y * 1.1 + 1.7 * np.sin(z * .8 + k)) + np.sin(z * 1.7 + 1.3 * np.sin(x * 1.9 + k)) * .6) / 1.6


def finish(name, b):
    sc = bpy.context.scene
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in b.v], [], b.f)
    used = sorted(set(b.m))
    for u in used:
        me.materials.append(wk.mat(MATS[u]))
    me.polygons.foreach_set('material_index', [used.index(m) for m in b.m])
    me.validate()
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.dissolve_degenerate(bm, dist=1e-4, edges=bm.edges)
    if SUB.get(name):
        L = SUB[name]
        for _ in range(4):
            es = [e for e in bm.edges if e.calc_length() > L and len(e.link_faces) == 2 and max(f.calc_area() for f in e.link_faces) > L * L * .55]
            if not es:
                break
            bmesh.ops.subdivide_edges(bm, edges=es, cuts=1, use_grid_fill=True)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    sc.collection.objects.link(ob)
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.shade_smooth_by_angle(angle=math.radians(34))
    for m in list(ob.modifiers):
        ob.modifiers.remove(m)
    # ---- AO: one tiny probe triangle per face corner, slightly inset, baked by Cycles with the asset as occluder
    nl = len(me.loops)
    vi = np.empty(nl, np.int32); me.loops.foreach_get('vertex_index', vi)
    co = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    cn = np.empty(nl * 3, np.float32); me.corner_normals.foreach_get('vector', cn); cn = cn.reshape(-1, 3)
    npoly = len(me.polygons)
    ce = np.empty(npoly * 3, np.float32); me.polygons.foreach_get('center', ce); ce = ce.reshape(-1, 3)
    fnm = np.empty(npoly * 3, np.float32); me.polygons.foreach_get('normal', fnm); fnm = fnm.reshape(-1, 3)
    tot = np.empty(npoly, np.int32); me.polygons.foreach_get('loop_total', tot)
    fi = np.repeat(np.arange(npoly), tot)
    dist = SMALL.get(name, 7.0)
    p = co[vi]
    d = ce[fi] - p
    dl = np.linalg.norm(d, axis=1, keepdims=True) + 1e-9
    # near probe keeps contact shadows; the far one rescues corners buried inside a neighbouring part
    lift = fnm[fi] * .0025 * dist
    pf = p + d * .42 + lift
    p = p + d / dl * np.minimum(dl * .3, .05 * dist) + lift
    e = .0004 * dist
    a = np.cross(cn, np.where(np.abs(cn[:, 2:3]) < .9, [[0, 0, 1.]], [[1., 0, 0]]))
    a /= np.linalg.norm(a, axis=1, keepdims=True)
    c = np.cross(cn, a)
    tri_ = lambda q: np.stack([q + a * e, q + (-a * .5 + c * .87) * e, q + (-a * .5 - c * .87) * e], 1).reshape(-1, 3)
    pv = np.concatenate([tri_(p), tri_(pf)])
    nl2 = nl * 2
    pm = bpy.data.meshes.new('probe')
    pm.vertices.add(nl2 * 3); pm.vertices.foreach_set('co', pv.astype(np.float32).ravel())
    pm.loops.add(nl2 * 3); pm.loops.foreach_set('vertex_index', np.arange(nl2 * 3))
    pm.polygons.add(nl2); pm.polygons.foreach_set('loop_start', np.arange(nl2) * 3)
    pm.update()
    pm.materials.append(wk.mat('concrete'))
    wk.set_color(pm, np.ones((nl2 * 3, 3)))
    po = bpy.data.objects.new('probe', pm)
    sc.collection.objects.link(po)
    gnd = None
    if name not in FLOAT:
        bpy.ops.mesh.primitive_plane_add(size=600, location=(0, 0, 0))
        gnd = bpy.context.object
    sc.world.light_settings.distance = dist
    sc.cycles.samples = 48
    bpy.ops.object.select_all(action='DESELECT')
    po.select_set(True)
    bpy.context.view_layer.objects.active = po
    bpy.ops.object.bake(type='AO', target='VERTEX_COLORS')
    buf = np.empty(nl2 * 12, np.float32)
    pm.color_attributes['Color'].data.foreach_get('color', buf)
    ao = buf.reshape(nl2, 3, 4)[:, :, 0].mean(1)
    near, far_ = ao[:nl], ao[nl:]
    buried = 1 - sstep(.03, .22, near)
    ao = np.maximum(near, far_ * .55) * (1 - buried) + far_ * .92 * buried
    bpy.data.objects.remove(po); bpy.data.meshes.remove(pm)
    if gnd:
        bpy.data.objects.remove(gnd)
    # ---- masks
    bvh = BVHTree.FromObject(ob, bpy.context.evaluated_depsgraph_get())
    under = np.zeros(nl)
    lim = dist * .45
    up = V((0, 0, 1))
    P0 = p + cn * .02 * dist
    for i in np.where(np.abs(cn[:, 2]) < .6)[0]:
        h = bvh.ray_cast(V(P0[i]), up, lim)
        if h[0] is not None:
            under[i] = 1 - h[3] / lim * .7
    sc_ = 7.0 / dist
    vert = np.abs(cn[:, 2]) < .5
    st = np.clip(nz(p * [1, 1, .12], 1.6 * sc_, .7) * .5 + .35, 0, 1)
    G = np.clip(under * .5 + (1 - ao) * .35 + st * .5 * vert + np.where(cn[:, 2] < -.5, .25, 0), 0, 1)
    A = np.clip((ao - .06) / .88, 0, 1) ** 1.15
    B_ = sstep(.35, .85, cn[:, 2]) * (.45 + .55 * np.clip(nz(p, .5 * sc_, 2.) + .5, 0, 1)) + (1 - ao) * .45 * (cn[:, 2] > -.3) * np.clip(nz(p, .35 * sc_, 5.) + .6, 0, 1)
    B_ = np.clip(B_, 0, 1)
    if name in ('drone', 'drone_propL', 'drone_propR', 'crate', 'spring_pad', 'boost_pad_frame', 'ring_gate'):
        B_ *= .25
        G = G * .45
    if name.startswith('gantry') or name == 'ruin_b':
        G = G * .62
    if name == 'pad':
        B_ *= .6
    col = np.stack([A, G, B_], 1)
    # weld corners that share position + normal so the exporter does not split them
    key = np.concatenate([vi[:, None], np.round(cn * 20).astype(int)], 1)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.ravel()
    cnt = np.bincount(inv)
    col = np.stack([(np.bincount(inv, col[:, k]) / cnt)[inv] for k in range(3)], 1)
    wk.set_color(me, col, 'CORNER')
    wk.box_uv(me)
    ob.hide_render = True
    tri = int((tot - 2).sum())
    info = dict(tris=tri, min=[round(float(x), 3) for x in (co[:, 0].min(), co[:, 2].min(), -co[:, 1].max())], max=[round(float(x), 3) for x in (co[:, 0].max(), co[:, 2].max(), -co[:, 1].min())])
    if name in VINES:
        info['vines'] = vines(ob, bvh, VINES[name], b.r)
    print(f'{name:18s} tris {tri:6d}  verts {len(co)}  ao {ao.mean():.2f}  G {G.mean():.2f}  B {B_.mean():.2f}  vines {len(info.get("vines", []))}', flush=True)
    return ob, info


def vines(ob, bvh, want, r):
    """Points on horizontal outer lips: [x,y,z,nx,ny,nz], n = outward direction of the face the vine hangs over."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    cand, w = [], []
    for e in bm.edges:
        if len(e.link_faces) != 2:
            continue
        L = e.calc_length()
        d = (e.verts[1].co - e.verts[0].co) / max(L, 1e-6)
        if L < .5 or abs(d.z) > .3:
            continue
        n = [f.normal for f in e.link_faces]
        i = 0 if n[0].z > n[1].z else 1
        if n[i].z > .55 and n[1 - i].z < .75 and n[1 - i].z > -.3 and V((n[1 - i].x, n[1 - i].y)).length > .5:
            q = V((n[1 - i].x, n[1 - i].y, 0)).normalized()
            cand.append((e.verts[0].co.copy(), e.verts[1].co.copy(), q))
            w.append(min(L, 6))
    bm.free()
    if not cand:
        return []
    w = np.array(w) / sum(w)
    out = []
    size = max(ob.dimensions)
    md = min(1.6, size * .06)
    for t in range(want * 40):
        if len(out) >= want:
            break
        a, b_, n = cand[r.choice(len(cand), p=w)]
        p = a.lerp(b_, r.uniform(.05, .95))
        if p.z < 1.5 and size > 12 and ob.name not in FLOAT:
            continue
        if bvh.ray_cast(p + n * .18 + V((0, 0, .1)), V((0, 0, -1)), 1.6)[0] is not None:
            continue
        if any((p - o[0]).length < md for o in out):
            continue
        out.append((p, n))
    return [wk.g(p, 2) + wk.g(n, 2) for p, n in out]


if __name__ == '__main__':
    wk.reset()
    only = opt('--only')
    only = only.split(',') if only else None
    objs, js = [], {}
    for fn in ASSETS:
        nm = fn.__name__
        if only and nm not in only:
            continue
        b, ex = fn()
        ob, info = finish(nm, b)
        for en, pos in ex.pop('empties', {}).items():
            em = bpy.data.objects.new(en, None)
            em.location = pos
            em.parent = ob
            bpy.context.scene.collection.objects.link(em)
            info[en] = wk.g(pos)
        for cn_, pos in ex.pop('children', {}).items():
            c, ci = finish(cn_, prop()[0])
            c.parent = ob
            c.location = pos
            info['tris'] += ci['tris']
            info[cn_] = wk.g(pos)
        info.update(ex)
        objs.append(ob)
        js[nm] = info
    for o in bpy.data.objects:
        o.hide_render = False
    out = opt('--out', os.path.join(wk.MODELS, 'structures.glb'))
    wk.export(out, objs)
    json.dump(dict(schema=dict(vines='[x,y,z,nx,ny,nz] glTF space, n = outward horizontal', min='bounds', max='bounds'), nodes=js), open(out.replace('.glb', '.json'), 'w'), separators=(',', ':'))
    print('TOTAL TRIS', sum(i['tris'] for i in js.values()))
