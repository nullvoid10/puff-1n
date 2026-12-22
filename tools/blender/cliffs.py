"""Sculpts the sea-cliff kit as signed-distance volumes, bakes AO in Cycles, writes public/models/cliffs.{glb,json}.
Blender --background --python tools/blender/cliffs.py -- [--only stack_a,mesa_a] [--out path.glb]
Shape hierarchy: lobes (big) > buttress cells (medium) > fractured, chiselled columns split by strata (small) > noise."""
import sys, os, time, math, json
sys.path.insert(0, os.path.dirname(__file__))
import bpy, numpy as np
import openvdb as vdb
from mathutils import Vector, kdtree
from mathutils.bvhtree import BVHTree
import wk
from wk import noise, blur, smin, smax, sstep

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
opt = lambda k, d=None: argv[argv.index(k) + 1] if k in argv else d

# lobes: x, y, radius, top height. s = column spacing, S = buttress spacing, h = voxel, wf = waterfall azimuths (deg)
SPEC = {
    'stack_a': dict(seed=11, lobes=[(0, 0, 15, 62), (13, -7, 9, 40), (-12, 8, 8, 27)], s=4.7, S=11, h=.3, tris=20000, wf=[200]),
    'stack_b': dict(seed=22, lobes=[(0, 0, 11, 47), (9, 6, 7, 21)], s=4.2, S=10, h=.27, tris=16000, wf=[]),
    'stack_c': dict(seed=33, lobes=[(-4, 0, 19, 40), (14, 9, 12, 29), (14, -13, 9, 18)], s=5.0, S=12, h=.33, tris=20000, wf=[185]),
    'stack_d': dict(seed=44, lobes=[(0, 0, 13, 79), (-10, -8, 9, 55), (10, -9, 8, 33), (3, 13, 7, 22)], s=4.6, S=11, h=.33, tris=21000, wf=[250]),
    'stack_e': dict(seed=55, lobes=[(0, 0, 10, 35), (-10, 3, 6.5, 16)], s=3.8, S=9, h=.25, tris=13000, wf=[]),
    'mesa_a': dict(seed=66, lobes=[(0, 0, 50, 34), (38, 14, 32, 30), (-36, -20, 30, 24), (10, 44, 22, 17), (-52, 22, 15, 38)], s=5.4, S=16, h=.5, tris=22000, wf=[20, 140, 255, 310]),
    'mesa_b': dict(seed=77, lobes=[(0, 0, 40, 42), (30, -22, 26, 33), (-28, 22, 27, 27), (-34, -20, 18, 16)], s=5.0, S=15, h=.45, tris=22000, wf=[75, 230, 345]),
    'mesa_c': dict(seed=88, lobes=[(-34, 0, 42, 27), (30, 10, 44, 32), (74, -8, 24, 22), (0, -38, 24, 19), (-72, 18, 20, 36)], s=5.6, S=17, h=.52, tris=22000, wf=[80, 185, 285]),
    'arch_a': dict(seed=99, lobes=[(-34, 0, 17, 60), (34, 2, 16, 66), (0, 0, 15, 63), (-16, 1, 15, 62), (17, 0, 15, 65), (-46, 9, 9, 28), (47, -8, 9, 36)],
                   s=4.0, S=10, h=.38, tris=22000, wf=[], arch=(23.5, 45.5)),
    'rock_a': dict(seed=101, lobes=[(0, 0, 5.2, 6.5), (4.5, 2, 3.2, 3.2)], s=2.6, S=5, h=.14, tris=2400, wf=[], small=1),
    'rock_b': dict(seed=102, lobes=[(0, 0, 3.6, 3.6), (-3, 1.6, 2.4, 1.8)], s=2.0, S=4, h=.11, tris=1800, wf=[], small=1),
    'rock_c': dict(seed=103, lobes=[(-4, 0, 3.4, 2.2), (2, 1, 4.4, 3.2), (7, -1, 2.4, 1.4)], s=2.3, S=5, h=.13, tris=2200, wf=[], small=1),
    'rock_d': dict(seed=104, lobes=[(0, 0, 3.3, 9.0), (2.6, -1.8, 2.6, 5.0)], s=2.1, S=4, h=.13, tris=2200, wf=[], small=1),
    'far_a': dict(seed=111, lobes=[(0, 0, 60, 52), (56, 12, 42, 38), (-54, -8, 40, 30), (-86, 6, 24, 20), (20, -30, 34, 66)], s=13, S=30, h=1.25, tris=3000, wf=[], far=1),
    'far_b': dict(seed=112, lobes=[(-40, 0, 46, 34), (30, 0, 50, 44), (84, 8, 26, 24), (-88, -6, 22, 42)], s=13, S=30, h=1.25, tris=3000, wf=[], far=1),
}


def layout(sp):
    r = np.random.default_rng(sp['seed'])
    L = np.array(sp['lobes'], float)
    ph = r.uniform(0, 6.28, (len(L), 4))
    s = sp['s']

    def sd2(x, y):
        out = None
        for (cx, cy, R, H), p in zip(L, ph):
            dx, dy = x - cx, y - cy
            a = np.arctan2(dy, dx)
            rr = R * (1 + .10 * np.sin(2 * a + p[0]) + .09 * np.sin(3 * a + p[1]) + .06 * np.sin(5 * a + p[2]) + .035 * np.sin(9 * a + p[3]))
            d = np.hypot(dx, dy) - rr
            out = d if out is None else smin(out, d, s * .8)
        return out

    big = sp['S'] * 2.2
    pw = r.uniform(0, 6.28, 6)

    def top2(x, y):
        num = den = 0
        for (cx, cy, R, H), p in zip(L, ph):
            w = np.exp(-(np.hypot(x - cx, y - cy) - R) / (s * .22 + R * .02))
            w = np.clip(w, 1e-12, 1e9)
            num = num + w * H
            den = den + w
        t = num / den
        und = np.sin(x / big + pw[0]) * np.sin(y / big * 1.2 + pw[1]) + .5 * np.sin(x / big * 2.3 + pw[2] + y / big) + .4 * np.sin(y / big * 2.9 + pw[3])
        return t + und * (.045 * L[:, 3].max())
    return sd2, top2, r


def sculpt(name, sp):
    t0 = time.time()
    sd2, top2, r = layout(sp)
    s, S, h = sp['s'], sp['S'], sp['h']
    small, far, arch = sp.get('small'), sp.get('far'), sp.get('arch')
    L = np.array(sp['lobes'], float)
    zb = -12.0 if not small else -5.0
    pad = s * 1.7 + 2 * h
    x0, y0 = (L[:, 0] - L[:, 2] * 1.25).min() - pad, (L[:, 1] - L[:, 2] * 1.25).min() - pad
    x1, y1 = (L[:, 0] + L[:, 2] * 1.25).max() + pad, (L[:, 1] + L[:, 2] * 1.25).max() + pad
    ztop = L[:, 3].max() * 1.13 + 4 * h + s * .5
    xs, ys, zs = (np.arange(a, b, h, dtype=np.float32) for a, b in ((x0, x1), (y0, y1), (zb - 2 * h, ztop)))
    shp = (len(xs), len(ys), len(zs))
    ext = [n * h for n in shp]
    XX, YY = np.meshgrid(xs, ys, indexing='ij')
    D = sd2(XX, YY).astype(np.float32)
    T = top2(XX, YY).astype(np.float32)
    Z = zs[None, None, :]
    print(name, shp, round(np.prod(shp) / 1e6, 1), 'Mvox', flush=True)
    flare = .10 if not small else .25

    def arch_z(x):
        w, a = arch
        q = np.clip(np.abs(x) / w, 0, 1)
        return a * (1 - q ** 3.0) ** (1 / 3.0)

    # interior core
    f = np.maximum(D[:, :, None] + s * .8 + np.clip(Z, 0, None) * .04, Z - (T[:, :, None] - s * .35)).astype(np.float32)
    if arch:
        az = arch_z(XX) + 2.0
        ins = np.where(np.abs(XX) < arch[0] + 1.2, 1, 0)
        cut = np.where(ins[:, :, None] == 1, az[:, :, None] - Z, -99)
        f = np.maximum(f, cut)

    def block(planes, c, rad, k, zmin, zmax):
        i0, i1 = np.searchsorted(xs, [c[0] - rad, c[0] + rad])
        j0, j1 = np.searchsorted(ys, [c[1] - rad, c[1] + rad])
        k0, k1 = np.searchsorted(zs, [zmin - 2 * h, zmax + 2 * h])
        if i1 <= i0 or j1 <= j0 or k1 <= k0:
            return
        x, y, z = xs[i0:i1, None, None], ys[None, j0:j1, None], zs[None, None, k0:k1]
        d = None
        for n, o in planes:
            v = (n[0] * x + n[1] * y - float(np.dot(n, o)) + n[2] * z)
            d = np.broadcast_to(v, (i1 - i0, j1 - j0, k1 - k0)) if d is None else smax(d, v, k)
        sub = f[i0:i1, j0:j1, k0:k1]
        np.minimum(sub, d.astype(np.float32), out=sub)

    # fractured columns
    def pts(sp_, j):
        gx, gy = np.meshgrid(np.arange(x0 - sp_, x1 + sp_, sp_), np.arange(y0 - sp_, y1 + sp_, sp_ * .87), indexing='ij')
        gx = gx + (np.arange(gx.shape[1]) % 2) * sp_ * .5
        return np.stack([gx.ravel(), gy.ravel()], 1) + r.uniform(-j, j, (gx.size, 2)) * sp_
    P, B = pts(s, .36), pts(S, .34)
    # thin the lattice so column widths vary a lot (slabs next to slivers)
    keep_ = np.ones(len(P), bool)
    for i in r.permutation(len(P))[:int(len(P) * .42)]:
        dn = np.hypot(*(P - P[i]).T)
        if keep_[(dn < 1.5 * s) & (dn > 0)].mean() > .75:
            keep_[i] = False
    P = P[keep_]
    sdP = sd2(P[:, 0], P[:, 1])
    tpP = top2(P[:, 0], P[:, 1])
    bi = np.argmin(((P[:, None] - B[None]) ** 2).sum(2), 1)
    e = .5
    grad = np.stack([sd2(P[:, 0] + e, P[:, 1]) - sd2(P[:, 0] - e, P[:, 1]), sd2(P[:, 0], P[:, 1] + e) - sd2(P[:, 0], P[:, 1] - e)], 1)
    grad /= np.linalg.norm(grad, axis=1, keepdims=True) + 1e-6
    Hmax = L[:, 3].max()
    # bedding planes, gently dipping
    zl, z = [zb - 1], (1.5 if not small else .3)
    while z < Hmax * 1.2:
        zl.append(z)
        z += r.uniform(.8, 2.1) * s * (1.0 if not far else .8)
    zl.append(Hmax * 1.5)
    dip = r.uniform(-.05, .05, 2)
    nl = len(zl) - 1
    bigO = r.uniform(-1, 1, (len(B), nl)) * S * .07
    for l in range(1, nl):  # strata of one buttress tend to stay aligned
        k_ = r.random(len(B)) < .5
        bigO[k_, l] = bigO[k_, l - 1]
    bigG = r.uniform(.4, 1, len(B))
    bigdrop = np.where(r.random(len(B)) < (.55 if name.startswith('mesa') else .4), r.uniform(.10, .62 if name.startswith('mesa') else .48, len(B)), 0)
    # each buttress shares three big facets so its columns read as one fractured mass
    mem = (sdP < 0) & (sdP > -1.05 * s)
    edgeP = P - grad * sdP[:, None]
    facets = {}
    for b_ in np.unique(bi[mem]):
        m_ = mem & (bi == b_)
        nb_ = grad[m_].mean(0)
        nb_ /= np.linalg.norm(nb_) + 1e-6
        a0 = math.atan2(nb_[1], nb_[0]) + r.uniform(-.22, .22)
        facets[b_] = []
        for da in (-.72, 0, .72):
            aa = a0 + da + r.uniform(-.12, .12)
            n_ = np.array([math.cos(aa), math.sin(aa)])
            facets[b_].append((n_, float(np.percentile(edgeP[m_] @ n_, 78 if da else 70)), r.uniform(-.05, .09)))
    falls = []
    for wa in sp['wf']:
        best = None
        for da in np.radians(np.arange(-56, 57, 4)):
            dd = np.array([math.cos(math.radians(wa) + da), math.sin(math.radians(wa) + da)])
            rr = np.arange(2, 150, h)
            rr = rr[np.where(sd2(dd[0] * rr, dd[1] * rr) < -.35 * s)[0].max()]
            q = dd * rr
            g_ = np.array([sd2(q[0] + 2, q[1]) - sd2(q[0] - 2, q[1]), sd2(q[0], q[1] + 2) - sd2(q[0], q[1] - 2)])
            g_ /= np.linalg.norm(g_)
            tt = np.arange(1.3 * s, 45, 1.0)
            blocked = any((sd2(q[0] + g_[0] * tt - g_[1] * o_, q[1] + g_[1] * tt + g_[0] * o_) < .5 * s).any() for o_ in (-.7 * s, 0, .7 * s))
            sc_ = float(top2(*q)) - abs(da) * 5 - 100 * blocked - 200 * any(np.hypot(*(q - fl_[0])) < 5 * s for fl_ in falls)
            if best is None or sc_ > best[0]:
                best = (sc_, q)
        q = best[1]
        gx = np.array([sd2(q[0] + 2, q[1]) - sd2(q[0] - 2, q[1]), sd2(q[0], q[1] + 2) - sd2(q[0], q[1] - 2)])
        falls.append((q, gx / np.linalg.norm(gx), r.uniform(1.0, 1.4) * s, float(top2(*q)) - .45 * s))
    nb = 0
    bigL = r.uniform(-.05, .05, (len(B), 2))
    tilt = lambda i, j: math.sin(min(i, j) * 12.9898 + max(i, j) * 78.233) * .09 * (1 if i < j else -1)
    for i in np.where((sdP < 0) & (sdP > -2.1 * s))[0]:
        p, outer = P[i], bool(mem[i])
        o2 = grad[i]
        dist = np.hypot(*(P - p).T)
        nbrs = [j for j in np.where(dist < 3.0 * s)[0] if j != i]
        top = tpP[i] + r.uniform(-.28, .22) * s
        if outer:
            top -= bigdrop[bi[i]] * tpP[i] + (r.uniform(0, .22) * tpP[i] if r.random() < .3 else 0)
        notch = 0
        for (tp, dr, w, lip) in falls:
            la, ra = abs(-(p[0] - tp[0]) * dr[1] + (p[1] - tp[1]) * dr[0]), (p - tp) @ dr
            if la < w * .5 + .25 * s and ra > -2.2 * s:
                notch, top = .55 * s, min(top, lip) if ra < -.3 * s else lip - r.uniform(0, .25) * s
                top = min(top, lip)
        base = zb - 1
        if arch and abs(p[0]) < arch[0] + .2 * s:
            base = arch_z(p[0]) + r.uniform(-.1, .5) * s
        lean = bigL[bi[i]]
        for l in range(nl):
            a, b = zl[l], min(zl[l + 1], top)
            a = max(a, base)
            if b - a < .12 * s:
                continue
            if l + 1 < nl and top - zl[l + 1] < .3 * s:
                b = top
            zm = (a + b) / 2
            if outer and l > 0 and not arch and not notch and r.random() < .07:
                continue  # fallen-out block: alcove
            off = .10 * s + flare * max(0, 1 - zm / max(top, 1)) * min(tpP[i], 45) * .55 + bigO[bi[i], l]
            if not outer:
                off *= .5
            off -= notch * (1 + .35 * math.sin(l * 2.1 + i))
            q = np.array([*(p + o2 * off + lean * (zm - top * .5) * .5), zm])
            pl = []
            if outer:
                rec = (r.uniform(-.05, .05) - (r.uniform(.12, .34) if r.random() < .28 else 0)) * s
                for n_, dd_, tz in facets[bi[i]]:
                    n3_ = np.array([n_[0], n_[1], tz + r.uniform(-.03, .03)])
                    n3_ /= np.linalg.norm(n3_)
                    dd2 = dd_ + off + rec
                    pl.append((n3_, np.array([n_[0] * dd2, n_[1] * dd2, zm])))
            for j in nbrs:
                if outer and sdP[j] > .15 * s:
                    continue
                n = P[j] - p
                m = np.linalg.norm(n)
                n = n / m
                gap = (-.004 if bi[j] == bi[i] else .035 * bigG[bi[i]] * S / s * .45) * s
                nn = np.array([n[0], n[1], tilt(i, j)])
                nn /= np.linalg.norm(nn)
                c_ = p + lean * (zm - top * .5) * .5 + n * (m / 2 - gap)
                pl.append((nn, np.array([c_[0], c_[1], zm])))
            tn = np.array([-dip[0] + r.uniform(-.14, .14), -dip[1] + r.uniform(-.14, .14), 1.])
            tn /= np.linalg.norm(tn)
            pl.append((tn, np.array([q[0], q[1], b])))
            pl.append((-np.array([-dip[0], -dip[1], 1.]) / math.sqrt(1 + dip @ dip), np.array([q[0], q[1], a - .25 * s])))
            if outer:  # chisel cuts
                for _ in range(2):
                    ang = r.uniform(-1.1, 1.1)
                    c, sn = math.cos(ang), math.sin(ang)
                    n = np.array([o2[0] * c - o2[1] * sn, o2[0] * sn + o2[1] * c, r.uniform(-.75 if a > 6 and not small else -.12, .9)])
                    n /= np.linalg.norm(n)
                    sup = .5 * s * math.hypot(n[0], n[1]) + (b - a) * .5 * abs(n[2])
                    pl.append((n, q + n * sup * r.uniform(.80, 1.05)))
            block(pl, q, 2.3 * s, .05 * s, a - .3 * s, b + .4 * s)
            nb += 1
    # talus / broken blocks at the foot
    if not far:
        ring = np.where((sdP > -.5 * s) & (sdP < 1.5 * s))[0]
        for i in ring:
            if r.random() > (.42 if not small else .3):
                continue
            if arch and abs(P[i][0]) < 19.5:
                continue
            rad = r.uniform(.28, .72) * s * r.uniform(.6, 1.1)
            c = np.array([*(P[i] + r.uniform(-.3, .3, 2) * s), r.uniform(-1.2, .9) * (s / 4 if not small else .3)])
            pl = []
            for _ in range(11):
                n = r.normal(size=3)
                n /= np.linalg.norm(n)
                pl.append((n, c + n * rad * r.uniform(.75, 1)))
            block(pl, c, rad * 1.7, .12 * rad, c[2] - rad * 1.7, c[2] + rad * 1.7)
            block([((np.array([math.cos(t), math.sin(t), .28]) / 1.038), c + np.array([math.cos(t), math.sin(t), 0]) * rad * .8) for t in np.arange(6) * 1.047] + [(np.array([0, 0, 1.]), c)],
                  c, rad * 4, .1 * rad, zb - 1, c[2])

    # waterfall chute: columns there are already recessed; only clear stray rock, cut the stream bed, add a sill
    for (tp, dr, w, lip) in falls:
        rad = (XX - tp[0]) * dr[0] + (YY - tp[1]) * dr[1]
        lat = -(XX - tp[0]) * dr[1] + (YY - tp[1]) * dr[0]
        wob = noise(shp[:2], (ext[0] / (.7 * s), ext[1] / (.7 * s)), sp['seed'] + 7) * .14 * s
        side = np.abs(lat) + wob - (w * .5 + np.clip(rad, 0, None) * .15)
        chute = smax(side, -(rad + wob - .35 * s), .3 * s)
        f = smax(f, -np.maximum(chute[:, :, None], -4 - Z), .2 * s).astype(np.float32)
        bed = smax(np.abs(lat) + wob - w * .42, -(rad + 3.2 * s), .3 * s)
        bed3 = smax(bed[:, :, None], (lip - .05 * np.clip(rad, -20, 0)[:, :, None]) - Z, .3 * s)
        f = smax(f, -bed3, .22 * s).astype(np.float32)
        sill = np.maximum(np.maximum(np.abs(lat) - w * .62, np.maximum(rad + wob, -rad - 4 * s))[:, :, None], np.maximum(Z - lip, lip - 1.1 * s - Z))
        f = np.minimum(f, sill.astype(np.float32))

    # displacement: flutes, strata lips, chips
    q = s / 4 * (1 if not small else .8)
    if not far:
        amp = sstep(-4, -.5, Z) * .85 + .15
        fl = noise(shp, (ext[0] / (.42 * s), ext[1] / (.42 * s), ext[2] / (4.5 * s)), sp['seed'] + 1)
        f += (np.abs(fl) - .35) * .34 * q * -amp
        del fl
        dipz = (dip[0] * XX + dip[1] * YY)
        warp = noise(shp[:2], (ext[0] / (2.2 * s), ext[1] / (2.2 * s)), sp['seed'] + 2) * .5 * s + dipz
        band = np.random.default_rng(sp['seed'] + 3).uniform(-1, 1, 4096).astype(np.float32)
        zz = (Z - warp[:, :, None]) / (.36 * s) + 300
        ii = zz.astype(np.int32)
        fr = zz - ii
        bd = band[ii] + (band[ii + 1] - band[ii]) * sstep(.55, .95, fr)
        md = noise(shp, (ext[0] / (2.5 * s), ext[1] / (2.5 * s), ext[2] / (2 * s)), sp['seed'] + 4)
        f += bd * .24 * q * (.55 + .45 * md) * amp
        del zz, ii, fr, bd, md
        fl = noise(shp, (ext[0] / (.95 * s), ext[1] / (.95 * s), ext[2] / (3.2 * s)), sp['seed'] + 21)
        f += (.15 * s * sstep(.11, 0, np.abs(fl)) * amp).astype(np.float32)  # hairline fractures
        del fl
        f += noise(shp, [e_ / (.8 * s) for e_ in ext], sp['seed'] + 5) * .10 * q * amp
        f += noise(shp, [e_ / (.27 * s) for e_ in ext], sp['seed'] + 6) * .16 * q * amp

    # grass mantle over the caps, slumping over the edge
    solid = f < 0
    anyv = solid.any(2)
    H = np.where(anyv, zs[shp[2] - 1 - np.argmax(solid[:, :, ::-1], 2)], zb).astype(np.float32)
    del solid
    sg = .42 * s / h
    grass = np.zeros(shp, np.float32)
    turf = grass
    if not small or name in ('rock_a', 'rock_d'):
        M = ((H > T - ((.95 if name.startswith('mesa') or small else 1.7) * s)) & (D < 0)).astype(np.float32)
        if small:
            M *= (H > L[0, 3] * .6)
        gT = np.hypot(*np.gradient(T, h))
        M *= (gT < 1.3) | bool(far)
        Mb = blur(M, sg)
        n2 = noise(shp[:2], (ext[0] / (1.1 * s), ext[1] / (1.1 * s)), sp['seed'] + 8)
        n3 = noise(shp[:2], (ext[0] / (.45 * s), ext[1] / (.45 * s)), sp['seed'] + 9)
        Hs = blur(H * M, sg * 1.3) / np.maximum(blur(M, sg * 1.3), 1e-3)
        M2 = blur((np.abs(blur(H, sg) - H) > 1.1 * s).astype(np.float32), sg * .5)
        D2 = 1.6 * s * np.clip(M2 - .25, 0, 1) + (.5 - Mb) * .42 * s * 3.2 - ((.52 if name.startswith('mesa') or small else .85) + .24 * n2 + .20 * n3) * s
        edge = sstep(-.45 * s, .25 * s, D2)
        tk = (.36 + .12 * n2) * s * (1 if not small else .7)
        up = Hs + tk - edge * .35 * s
        drip = (.5 + (2.4 if name.startswith("mesa") else 1.1) * np.clip(n3 * .6 + n2 * .6, 0, 1) ** 1.2) * s
        rag = noise(shp, [e_ / (.3 * s) for e_ in ext], sp['seed'] + 10)
        up3, dn3 = up[:, :, None], (Hs - drip)[:, :, None]
        mant = smax(smax(Z - up3, dn3 - Z, .3 * s), D2[:, :, None], .42 * s) + rag * .07 * s
        mant = smax(mant, f - (.46 if name.startswith('mesa') or far else .24) * s, .15 * s)  # turf clings to the rock, no free-hanging curtains
        if not small:
            mant = np.maximum(mant, 5 - Z)
        for (tp, dr, w, lip) in falls:  # keep the stream open
            rad = (XX - tp[0]) * dr[0] + (YY - tp[1]) * dr[1]
            lat = -(XX - tp[0]) * dr[1] + (YY - tp[1]) * dr[0]
            ch = smax(np.abs(lat) - w * .46, -(rad + 3.0 * s), .3 * s)
            mant = np.maximum(mant, -ch[:, :, None])
        # thin turf on ledges = rock shifted upwards
        dz = max(1, int(round(.19 * s / h)))
        led = np.empty_like(f)
        led[:, :, dz:] = f[:, :, :-dz]
        led[:, :, :dz] = 9
        led = led + (rag * .05 + .075) * s + (sstep(2.2 * s, 1.3 * s, Z) * 3) + np.clip(-md2(shp, ext, s, sp), 0, 1) * .5 * s
        if small:
            led += 9
        grass = np.clip((f - mant) / (.10 * s) * .5 + .5, 0, 1).astype(np.float32)
        turf = np.clip((f - led) / (.10 * s) * .5 + .5, 0, 1).astype(np.float32)
        f = smin(f, mant.astype(np.float32), .16 * s)
        f = np.minimum(f, led).astype(np.float32)
        del mant, led, rag

    # sea erosion: undercut notch + submerged skirt
    u = (.40 if not small else .2) * min(1.6, s * .36)
    wn = noise(shp[:2], (ext[0] / (1.5 * s), ext[1] / (1.5 * s)), sp['seed'] + 12)[:, :, None]
    zz = Z - wn * .7 * (1 if not small else .3)
    zs_ = 1 if not small else .3
    if not far:  # wave-cut platform the wall stands on
        pn = noise(shp[:2], (ext[0] / (.9 * s), ext[1] / (.9 * s)), sp['seed'] + 31)
        pd = D - (.30 + .55 * wn[:, :, 0] + .45 * pn) * s
        if arch:
            pd = np.maximum(pd, 19.5 + pn * 1.2 - np.abs(XX))
        plat = smax(pd[:, :, None] + np.clip(-Z, 0, None) * -.25, Z - (.1 + .9 * pn[:, :, None] + .5 * wn) * zs_, .12 * s)
    if not far:
        f += u * (np.exp(-((zz - 1.3 * zs_) / (1.5 * zs_)) ** 2) * (.75 + .5 * wn)) - u * .7 * sstep(-.6 * zs_, -3.5 * zs_, Z)
    for (tp, dr, w, lip) in falls:  # hard guarantee of clear air in front of the lip
        rad = (XX - tp[0]) * dr[0] + (YY - tp[1]) * dr[1]
        lat = -(XX - tp[0]) * dr[1] + (YY - tp[1]) * dr[0]
        cl = smax(smax(np.abs(lat) - w * .52, .22 * s - rad, .15 * s), rad - 6 * s, .2 * s)
        f = smax(f, -np.maximum(cl[:, :, None], 1.5 - Z), .12 * s).astype(np.float32)
    if not far:
        f = np.minimum(f, plat)
    f = np.maximum(f, zb - Z).astype(np.float32)

    # mesh
    np.clip(f, -4 * h, 4 * h, out=f)
    grid = vdb.FloatGrid(4 * h)
    grid.copyFromArray(f, tolerance=0.0)
    grid.transform = vdb.createLinearTransform(voxelSize=h)
    v, quads = grid.convertToQuads(isovalue=0.0)
    ijk = np.clip(np.rint(v / h).astype(int), 0, np.array(shp) - 1)
    gr = grass[ijk[:, 0], ijk[:, 1], ijk[:, 2]]
    tf = turf[ijk[:, 0], ijk[:, 1], ijk[:, 2]]
    v = v + np.array([x0, y0, zs[0]], np.float32)
    quads = quads.astype(np.int64)[:, ::-1]
    # keep the largest shells only
    lab = np.arange(len(v))
    while True:
        m = lab[quads].min(1)
        new = lab.copy()
        for c in range(4):
            np.minimum.at(new, quads[:, c], m)
        new = new[new]
        if (new == lab).all():
            break
        lab = new
    cnt = np.bincount(lab, minlength=len(v))
    keep = cnt[lab] > (.02 * len(v))
    # drop internal cavities (negative signed volume)
    for root in np.where(cnt > .02 * len(v))[0]:
        qf = quads[lab[quads[:, 0]] == root]
        a_, b_, c_, d_ = (v[qf[:, k]] for k in range(4))
        vol = np.einsum('ij,ij->i', a_, np.cross(b_, c_)).sum() + np.einsum('ij,ij->i', a_, np.cross(c_, d_)).sum()
        if vol < 0 and cnt[root] < cnt.max():
            keep[lab == root] = False
    # open bottom
    kq = keep[quads[:, 0]] & ~((v[quads][:, :, 2] < zb + .6 * h).all(1))
    quads = quads[kq]
    used = np.unique(quads)
    re = np.full(len(v), -1)
    re[used] = np.arange(len(used))
    v, gr, tf, quads = v[used], gr[used], tf[used], re[quads]
    a_, b_, c_ = v[quads[:, 0]], v[quads[:, 1]], v[quads[:, 2]]
    d_ = v[quads[:, 3]]
    vol = np.einsum('ij,ij->i', a_, np.cross(b_, c_)).sum() + np.einsum('ij,ij->i', a_, np.cross(c_, d_)).sum()
    if vol < 0:
        quads = quads[:, ::-1]
    print(f'  {nb} blocks, hi verts {len(v)}, {time.time() - t0:.1f}s', flush=True)
    return v, quads, gr, tf, falls, sd2, top2


def md2(shp, ext, s, sp):
    """2D patchiness of ledge turf (positive = turf)."""
    return (noise(shp[:2], (ext[0] / (1.7 * s), ext[1] / (1.7 * s)), sp['seed'] + 13) + .25)[:, :, None]


def build(name, sp):
    v, quads, gr, tf, falls, sd2, top2 = sculpt(name, sp)
    s, small, far = sp['s'], sp.get('small'), sp.get('far')
    me = bpy.data.meshes.new(name + '_hi')
    me.from_pydata(v.tolist(), [], quads.tolist())
    me.validate()
    me.shade_smooth()
    hi = bpy.data.objects.new(name + '_hi', me)
    bpy.context.scene.collection.objects.link(hi)
    # --- Cycles AO on the high-poly
    sc = bpy.context.scene
    wk.set_color(me, np.ones((len(v), 3)))
    if not me.materials:
        me.materials.append(wk.mat('cliff'))
    sc.world.light_settings.distance = 8.0 if not small else 2.0
    if far:
        sc.world.light_settings.distance = 20
    sc.cycles.samples = 48
    bpy.ops.object.select_all(action='DESELECT')
    hi.select_set(True)
    bpy.context.view_layer.objects.active = hi
    sc.render.bake.target = 'VERTEX_COLORS'
    bpy.ops.object.bake(type='AO', target='VERTEX_COLORS')
    buf = np.empty(len(v) * 4, np.float32)
    me.color_attributes['Color'].data.foreach_get('color', buf)
    ao = buf.reshape(-1, 4)[:, 0]
    print('  AO raw', ao.min(), ao.mean(), ao.max(), flush=True)
    nrm = np.empty(len(v) * 3, np.float32)
    me.vertex_normals.foreach_get('vector', nrm)
    nrm = nrm.reshape(-1, 3)
    gr = np.maximum(gr, tf * sstep(.25, .6, nrm[:, 2]))
    # --- decimate
    lo = hi.copy()
    lo.data = me.copy()
    lo.name = name
    lo.data.name = name
    sc.collection.objects.link(lo)
    vg = lo.vertex_groups.new(name='w')
    deep = np.where(v[:, 2] < -2.5)[0]
    vg.add(np.arange(len(v)).tolist(), 1.0, 'REPLACE')
    vg.add(np.where((gr > .9) & (nrm[:, 2] > .9))[0].tolist(), .5, 'REPLACE')
    vg.add(deep.tolist(), .25, 'REPLACE')
    md = lo.modifiers.new('d', 'DECIMATE')
    md.ratio = sp['tris'] / (2 * len(quads))
    md.use_collapse_triangulate = True
    md.vertex_group = 'w'
    md.vertex_group_factor = 1.0
    bpy.context.view_layer.objects.active = lo
    bpy.ops.object.modifier_apply(modifier='d')
    lm = lo.data
    lo.vertex_groups.clear()
    # --- transfer AO, masks, normals from the high-poly (area filtered)
    n = len(lm.vertices)
    co = np.empty(n * 3, np.float32)
    lm.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3)
    ln = np.empty(n * 3, np.float32)
    lm.vertex_normals.foreach_get('vector', ln)
    ln = ln.reshape(-1, 3)
    kd = kdtree.KDTree(len(v))
    for i, p in enumerate(v):
        kd.insert(p, i)
    kd.balance()
    K = 14
    idx = np.zeros((n, K), int)
    ds = np.zeros((n, K))
    for i, p in enumerate(co):
        for k, (_, j, d) in enumerate(kd.find_n(p, K)):
            idx[i, k], ds[i, k] = j, d
    w = np.exp(-(ds / (1.6 * sp['h'])) ** 2) + 1e-4
    w *= np.clip(np.einsum('ikj,ij->ik', nrm[idx], ln), .02, 1)
    w /= w.sum(1, keepdims=True)
    A = (ao[idx] * w).sum(1)
    G = (gr[idx] * w).sum(1)
    N = (nrm[idx] * w[:, :, None]).sum(1)
    N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-9
    A = np.clip((A - .08) / .86, 0, 1) ** 1.25
    zf = 1 if not small else .35
    G = sstep(.15, .6, G) * sstep(1.0 * zf, 4 * zf, co[:, 2]) * np.where(N[:, 2] < -.35, 0, 1)
    rg = np.random.default_rng(sp['seed'] + 40)
    hashn = np.sin(co[:, 0] * 1.3 / s * 4 + 3 * np.sin(co[:, 1] * .9 / s * 4)) * np.sin(co[:, 1] * 1.7 / s * 4 + 1.3)
    wet = 1 - sstep(1.2 * zf, 4.6 * zf, co[:, 2] + hashn * .9 * zf)
    ang = np.arctan2(co[:, 1], co[:, 0])
    peri = ang * max(l[2] for l in sp['lobes'])
    st = sum(np.sin(peri * f_ / s * 2.2 + p_ + .15 * co[:, 2] * .2) for f_, p_ in zip((1, 1.73, 2.9), rg.uniform(0, 6, 3))) / 3
    streak = sstep(.18, .6, st) * (1 - G) * sstep(.75, .3, N[:, 2]) * .75
    for tp, dr, wd, lip in falls:
        rad = (co[:, 0] - tp[0]) * dr[0] + (co[:, 1] - tp[1]) * dr[1]
        lat = np.abs(-(co[:, 0] - tp[0]) * dr[1] + (co[:, 1] - tp[1]) * dr[0])
        near = sstep(wd * .95, wd * .5, lat) * sstep(-4 * s, -1 * s, rad)
        streak = np.maximum(streak, near)
        G = G * (1 - sstep(wd * .62, wd * .42, lat) * sstep(-3.4 * s, -2.4 * s, rad))
    W = np.clip(np.maximum(wet, streak), 0, 1)
    wk.set_color(lm, np.stack([A, G, W], 1))
    lm.materials.clear()
    lm.materials.append(wk.mat('cliff'))
    lm.shade_smooth()
    bpy.ops.object.select_all(action='DESELECT')
    lo.select_set(True)
    bpy.context.view_layer.objects.active = lo
    bpy.ops.object.shade_smooth_by_angle(angle=math.radians(sp.get('smooth', 44)))
    # rock keeps chiselled edges, turf gets the soft high-poly normals
    nl = len(lm.loops)
    cn = np.empty(nl * 3, np.float32)
    lm.corner_normals.foreach_get('vector', cn)
    cn = cn.reshape(-1, 3)
    lv = np.empty(nl, np.int32)
    lm.loops.foreach_get('vertex_index', lv)
    k_ = (sstep(.3, .8, G) * .9)[lv][:, None]
    cn = cn * (1 - k_) + N[lv] * k_
    cn /= np.linalg.norm(cn, axis=1, keepdims=True) + 1e-9
    lm.normals_split_custom_set(cn.tolist())
    wk.box_uv(lm, 4)
    # --- JSON
    tri = len(lm.polygons)
    info = dict(radius=round(float(np.hypot(co[:, 0], co[:, 1]).max()), 2), height=round(float(co[:, 2].max()), 2), tris=tri)
    bvh = BVHTree.FromObject(lo, bpy.context.evaluated_depsgraph_get())
    if not small and not far:
        L = np.array(sp['lobes'])
        want = 150 if name.startswith('mesa') else 60
        got = []
        lim = L[:, 2].max() + 60
        md_ = 2.2 * s / 3.2 if not name.startswith('mesa') else 4.2
        for _ in range(60000):
            if len(got) >= want:
                break
            l = L[rg.integers(len(L))]
            a, rr = rg.uniform(0, 6.283), l[2] * math.sqrt(rg.uniform(0, 1.3))
            x, y = l[0] + math.cos(a) * rr, l[1] + math.sin(a) * rr
            d = float(sd2(x, y))
            if d > .3 * s or rg.random() > math.exp(min(0, d) * -1 / (-2.2 * s) if d < 0 else 0) * .9 + .1:
                continue
            hit, hn, fi, _ = bvh.ray_cast(Vector((x, y, 200)), Vector((0, 0, -1)))
            if hit is None or hn.z < .72:
                continue
            vs = lm.polygons[fi].vertices
            if min(G[k] for k in vs) < .55:
                continue
            if any((hit - Vector(o[0])).length < md_ for o in got):
                continue
            if any(abs(-(x - tp[0]) * dr[1] + (y - tp[1]) * dr[0]) < wd * .75 and (x - tp[0]) * dr[0] + (y - tp[1]) * dr[1] > -3.5 * s for tp, dr, wd, _ in falls):
                continue
            got.append((tuple(hit), tuple(hn), float(np.clip(rg.beta(2, 2) + .1 * (-d / s > 1.5), 0, 1))))
        info['anchors'] = [wk.g(a, 2) + wk.g(b, 2) + [round(c, 2)] for a, b, c in got]
        wfs = []
        for tp, dr, wd, lip in falls:
            hit = bvh.ray_cast(Vector((tp[0] - dr[0] * .7 * s, tp[1] - dr[1] * .7 * s, 200)), Vector((0, 0, -1)))[0]
            zt = hit.z if hit else lip
            # push the sheet out until it is clear of the wall all the way down
            clear = .22 * s
            lat = np.abs(-(co[:, 0] - tp[0]) * dr[1] + (co[:, 1] - tp[1]) * dr[0])
            rad = (co[:, 0] - tp[0]) * dr[0] + (co[:, 1] - tp[1]) * dr[1]
            sel = (lat < wd * .4) & (co[:, 2] > 3) & (co[:, 2] < zt - .5) & (rad < 2.5 * s)
            if sel.any():
                clear = max(clear, float(np.percentile(rad[sel], 99)))
            wfs.append(dict(top=wk.g((tp[0] + dr[0] * (clear + .3), tp[1] + dr[1] * (clear + .3), zt + .15), 2),
                            dir=[round(float(dr[0]), 3), round(float(-dr[1]), 3)], width=round(float(wd), 2), bottomY=0))
        info['waterfalls'] = wfs
    lo.hide_render = True  # must not occlude the next bake
    bpy.data.objects.remove(hi)
    bpy.data.meshes.remove(me)
    print(f'  -> {name} tris {tri} r {info["radius"]} h {info["height"]} anchors {len(info.get("anchors", []))} falls {info.get("waterfalls")}', flush=True)
    return lo, info


if __name__ == '__main__':
    wk.reset()
    only = opt('--only')
    names = only.split(',') if only else list(SPEC)
    objs, js = [], {}
    for n in names:
        o, i = build(n, SPEC[n])
        objs.append(o)
        js[n] = i
    out = opt('--out', os.path.join(wk.MODELS, 'cliffs.glb'))
    for o in objs:
        o.hide_render = False
    wk.export(out, objs)
    json.dump(dict(schema=dict(anchors='[x,y,z,nx,ny,nz,scale0..1] glTF space', waterfalls='top xyz, dir [x,z] outward, width m, bottomY'), nodes=js),
              open(out.replace('.glb', '.json'), 'w'), separators=(',', ':'))
    print('TOTAL TRIS', sum(i['tris'] for i in js.values()))
