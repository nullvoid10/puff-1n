"""Foliage kit builder (CC0 sources -> atlas -> GLB -> preview renders).
  bash tools/blender/foliage_fetch.sh
  Blender --background --python tools/blender/foliage.py -- [atlas] [mesh] [preview] [beauty]   (default: all)
Meshes are authored in glTF space (Y up, +Z front) and converted on export."""
import bpy, sys, os, math, subprocess, random
import numpy as np
from mathutils import Vector
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '../..'))
RAW = ROOT + '/raw/foliage/'; TEX = ROOT + '/public/textures/'; WORK = RAW + '_work/'
GLB = ROOT + '/public/models/foliage.glb'; SHOTS = ROOT + '/shots/foliage/'
for d in (WORK, SHOTS, TEX): os.makedirs(d, exist_ok=True)
args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
if not args: args = ['atlas', 'mesh', 'preview', 'beauty']
A = 2048
# atlas cells: x, y (from top), w, h in px
CELLS = dict(
    ivy_a=(0, 0, 512, 512), ivy_b=(512, 0, 512, 512), tree_a=(1024, 0, 512, 512), tree_b=(1536, 0, 512, 512),
    bush_a=(0, 512, 512, 512), tuft=(512, 512, 512, 512), petal=(1024, 512, 384, 384), poppyleaf=(1408, 512, 256, 384),
    fern=(1664, 512, 192, 768), wleaf=(1856, 512, 192, 512), centre=(1024, 896, 128, 128), bud=(1152, 896, 128, 128),
    butter=(1280, 896, 128, 128), stem=(1408, 896, 64, 128),
    vine_a=(0, 1024, 256, 1024), vine_b=(256, 1024, 256, 1024), wist_a=(512, 1024, 256, 768), wist_b=(768, 1024, 256, 768),
    wist_c=(512, 1792, 256, 256), leaf=(768, 1792, 256, 256), bark=(1024, 1024, 256, 512),
    blade0=(1280, 1024, 64, 512), blade1=(1344, 1024, 64, 512), blade2=(1408, 1024, 64, 512),
    daisy=(1472, 1024, 192, 256), pink=(1472, 1280, 256, 256), daisy2=(1728, 1280, 256, 256),
    ivy_c=(1024, 1536, 512, 512), bush_b=(1536, 1536, 512, 512))
WRAPV = ('vine_a', 'vine_b', 'bark')

# ------------------------------------------------------------------ image helpers
def load(path, cs='Non-Color'):
    im = bpy.data.images.load(path, check_existing=True); im.colorspace_settings.name = cs
    w, h = im.size; a = np.empty(w * h * 4, np.float32); im.pixels.foreach_get(a)
    return a.reshape(h, w, 4)          # bottom-up rows, v = row
def s2l(x): return np.where(x <= .04045, x / 12.92, ((np.maximum(x, 0) + .055) / 1.055) ** 2.4)
def l2s(x): x = np.clip(x, 0, 1); return np.where(x <= .0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - .055)
def lum(c): return c[..., 0] * .2126 + c[..., 1] * .7152 + c[..., 2] * .0722
def sstep(a, b, x): t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
def bilinear(img, x, y):
    h, w = img.shape[:2]; x = np.clip(x, 0, w - 1.001); y = np.clip(y, 0, h - 1.001)
    i = x.astype(int); j = y.astype(int); fx = (x - i)[..., None]; fy = (y - j)[..., None]
    return (img[j, i] * (1 - fx) + img[j, i + 1] * fx) * (1 - fy) + (img[j + 1, i] * (1 - fx) + img[j + 1, i + 1] * fx) * fy
def pushpull(rgb, a):
    """fill rgb where alpha=0 from surrounding opaque texels (mip pyramid)"""
    h, w = a.shape
    if min(h, w) < 2: return rgb / np.maximum(a, 1e-6)[..., None]      # rgb is premultiplied
    p = rgb[:h // 2 * 2, :w // 2 * 2]; q = a[:h // 2 * 2, :w // 2 * 2]
    d = lambda z: (z[0::2, 0::2] + z[1::2, 0::2] + z[0::2, 1::2] + z[1::2, 1::2]) / 4
    lo = pushpull(d(p), d(q))
    H, W = lo.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]; up = bilinear(lo, xx / 2 - .25, yy / 2 - .25) if min(H, W) > 1 else lo[np.minimum(yy // 2, H - 1), np.minimum(xx // 2, W - 1)]
    t = np.clip(a * 1.0, 0, 1)[..., None]
    own = rgb / np.maximum(a, 1e-6)[..., None]
    k = sstep(.0, .5, t); return own * k + up * (1 - k)
def components(alpha, minfrac=.0008):
    s = alpha.shape[1] // 512; m = alpha[::s, ::s] > .5; lab = np.zeros(m.shape, int); out = []
    H, W = m.shape
    for y0, x0 in zip(*np.nonzero(m)):
        if lab[y0, x0]: continue
        k = len(out) + 1; st = [(y0, x0)]; lab[y0, x0] = k; pts = []
        while st:
            y, x = st.pop(); pts.append((y, x))
            for yy, xx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= yy < H and 0 <= xx < W and m[yy, xx] and not lab[yy, xx]: lab[yy, xx] = k; st.append((yy, xx))
        out.append(np.array(pts))
    return [p for p in out if len(p) > minfrac * m.size], m.shape

# ------------------------------------------------------------------ grading: detail of the real leaf, sunny palette
G = dict(ivy=((.035, .110, .005), (.170, .365, .018), (.44, .64, .06)), tree=((.030, .100, .005), (.150, .345, .018), (.42, .62, .06)),
         bush=((.025, .085, .008), (.115, .285, .028), (.34, .55, .08)), grass=((.040, .120, .008), (.170, .380, .026), (.42, .65, .08)),
         fern=((.025, .100, .006), (.125, .330, .022), (.36, .60, .07)), wleaf=((.04, .12, .01), (.19, .37, .035), (.42, .60, .10)))
def grade(rgb, a, pal, contrast=1.0, keep=.25):
    c = s2l(rgb); L = lum(c); m = (L * a).sum() / a.sum(); d = (L / m) ** contrast
    lo, mid, hi = [np.array(x, np.float32) for x in G[pal]]
    t = np.clip(d, 0, 2.2)[..., None]
    col = np.where(t < 1, lo + (mid - lo) * t, mid + (hi - mid) * np.clip(t - 1, 0, 1) ** .9)
    # drop brown spots: only keep original chroma where green dominates
    green = np.clip((c[..., 1] - c[..., 0]) / np.maximum(c[..., 1], 1e-4) * 4, 0, 1)[..., None]
    return col * (1 - keep * green) + c * (lum(np.array(mid)) / m) * keep * green
SHEETS = {}
def sheet(name, rgb, alpha, nrm=None, rough=.5, trans=.7):
    """rgb linear"""
    rgb = pushpull(rgb * alpha[..., None], alpha); h, w = alpha.shape
    im = bpy.data.images.new('S_' + name, w, h, alpha=True, float_buffer=True); im.colorspace_settings.name = 'Linear Rec.709'
    im.alpha_mode = 'CHANNEL_PACKED'
    im.pixels.foreach_set(np.dstack([rgb, alpha]).astype(np.float32).ravel()); im.update(); im.pack()
    SHEETS[name] = dict(img=im, nrm=nrm, rough=rough, trans=trans, a=alpha, verts=[], faces=[], uvs=[], tints=[])

def acg(s, m): return f'{RAW}{s}/{s}_2K-PNG_{m}.png'
def phf(s, m): return f'{RAW}ph_{s}/{s}_{m}_2k.png'
LEAVES = {}
def leafset(s, pal, tip='U', rough=.45, trans=.75, keep=.25, contrast=1., skip=lambda cx, cy: False):
    c = load(acg(s, 'Color'))[..., :3]; al = load(acg(s, 'Opacity'))[..., 0]
    sheet(s, grade(c, al, pal, contrast, keep), al, acg(s, 'NormalGL'), rough, trans)
    comp, (H, W) = components(al); L = []
    for p in comp:
        y0, x0 = p.min(0); y1, x1 = p.max(0) + 1; cx = (x0 + x1) / 2 / W; cy = (y0 + y1) / 2 / H
        if skip(cx, cy): continue
        L.append((s, x0 / W, y0 / H, x1 / W, y1 / H, tip, al.shape[1] / al.shape[0]))
    LEAVES[s] = L; print(s, len(L), 'leaves')

def orient(right, up):
    r = np.array(right, float); u = np.array(up, float); r /= np.linalg.norm(r); u -= r * (u @ r); u /= np.linalg.norm(u); return r, u, np.cross(r, u)
def rot(axis, ang):
    a = np.array(axis, float); a /= np.linalg.norm(a); K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + math.sin(ang) * K + (1 - math.cos(ang)) * K @ K
def put(lf, pos, R, size, tint=(1, 1, 1), curl=.15, fold=.12, nu=4, nv=6, wscale=1., tintbase=None):
    """leaf: base at pos, R columns = right, along, normal"""
    s, x0, y0, x1, y1, tip, asp = lf; S = SHEETS[s]
    lw = (x1 - x0) * asp; lh = (y1 - y0)
    if tip == 'R': lw, lh = lh, lw
    w = size * lw / lh * wscale; b = len(S['verts'])
    for j in range(nv + 1):
        v = j / nv
        for i in range(nu + 1):
            u = i / nu; X = (u - .5) * w; Z = abs(u - .5) * 2 * fold * w - curl * size * v * v
            S['verts'].append(np.array(pos) + R @ np.array([X, v * size * (1 - .3 * abs(curl) * v), Z]))
            if tip == 'R': uv = (x0 + v * (x1 - x0), y1 - u * (y1 - y0))
            else: uv = (x0 + u * (x1 - x0), y0 + v * (y1 - y0))
            S['uvs'].append(uv); t = np.array(tint, float)
            if tintbase is not None: t = np.array(tintbase) * (1 - v) + t * v
            S['tints'].append((*t, 1))
    n = nu + 1
    for j in range(nv):
        for i in range(nu): a = b + j * n + i; S['faces'].append((a, a + 1, a + 1 + n, a + n))
def flat(heading, tilt=0, roll=0):
    """leaf lying in the card plane pointing to heading (0=+Y, ccw), tip raised by tilt"""
    return rot((0, 0, 1), heading) @ rot((1, 0, 0), tilt) @ rot((0, 1, 0), roll)
def tint(rng, v=.18, warm=.12):
    k = 1 + rng.uniform(-v, v); w = rng.uniform(-warm, warm); return (k * (1 + w), k, k * (1 - w))
def stem_curve(pts, r0, r1, col=(1, 1, 1)):
    S = SHEETS['stemtex']; n = 6
    for k, (p, q) in enumerate(zip(pts[:-1], pts[1:])):
        p = np.array(p, float); q = np.array(q, float); d = q - p; side = np.array([-d[1], d[0], 0]); side /= np.linalg.norm(side) + 1e-9
        ra = r0 + (r1 - r0) * k / (len(pts) - 1); rb = r0 + (r1 - r0) * (k + 1) / (len(pts) - 1); b = len(S['verts'])
        for P, r in ((p, ra), (q, rb)):
            for i in range(n + 1):
                a = math.pi * i / n; S['verts'].append(P - side * math.cos(a) * r + np.array([0, 0, math.sin(a) * r])); S['uvs'].append((.02 + .96 * i / n, .1 if P is p else .9)); S['tints'].append((*col, 1))
        for i in range(n): S['faces'].append((b + i, b + i + 1, b + n + 2 + i, b + n + 1 + i))

def build_atlas():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    leafset('LeafSet029', 'ivy', 'R', .42, .72, contrast=1.3, skip=lambda x, y: y < .33 and x > .33)
    leafset('LeafSet023', 'ivy', 'R', .42, .72, contrast=1.2)
    leafset('LeafSet017', 'ivy', 'U', .42, .6, keep=.1, contrast=.8, skip=lambda x, y: (y < .33) or (x > .5 and y > .66))
    leafset('LeafSet014', 'tree', 'U', .5, .7, contrast=1.3)
    leafset('LeafSet024', 'tree', 'U', .48, .65, contrast=1.3, skip=lambda x, y: y < .33)
    leafset('LeafSet002', 'bush', 'U', .5, .6, contrast=.8, skip=lambda x, y: x < .33 and y > .5)
    leafset('LeafSet026', 'bush', 'R', .6, .6)
    # daisies / yellow and pink flowers: light grade, keep photographic colour
    c = s2l(load(acg('FlowerSet001', 'Color'))[..., :3]); al = load(acg('FlowerSet001', 'Opacity'))[..., 0]
    yel = np.clip((c[..., 0] - c[..., 2]) / np.maximum(c[..., 0], .01) * 1.6 - .3, 0, 1)[..., None]
    sheet('daisy', c ** .85 * 1.12 * (1 - yel) + yel * np.stack([c[..., 0] * 1.5, c[..., 1] * 1.15, c[..., 2] * .4], -1), al, acg('FlowerSet001', 'NormalGL'), .6, .55)
    comp, (H, W) = components(al); LEAVES['daisy'] = [('daisy', *(p.min(0)[::-1] / [W, H]), *((p.max(0) + 1)[::-1] / [W, H]), 'U', 1) for p in comp]
    def disc(name, asset, amap, cx, cy, r, f, trans, rough=.55, inner=1.):
        c = s2l(load(phf(asset, 'diff'))[..., :3]); al = load(phf(asset, amap))[..., 0]; n = c.shape[0]; cy = 1 - cy
        x0, x1, y0, y1 = [int(v * n) for v in (cx - r, cx + r, cy - r, cy + r)]
        yy, xx = np.mgrid[-1:1:(y1 - y0) * 1j, -1:1:(x1 - x0) * 1j]; rr = np.hypot(xx, yy)
        sheet(name, f(c[y0:y1, x0:x1], rr), al[y0:y1, x0:x1] * (rr < inner), None, rough, trans); LEAVES[name] = [(name, 0, 0, 1, 1, 'U', 1)]
    disc('butter', 'celandine_01', 'alpha', .352, .797, .066, lambda c, r: c * np.array([1.35, 1.05, .15]), .6)
    def pinkf(c, r):
        eye = sstep(.16, .08, r)[..., None]; L = (lum(c) / .22)[..., None]
        return (np.array([.80, .05, .27]) * (1 - .35 * sstep(.75, .2, r)[..., None]) * L ** 1.3 + .15 * c) * (1 - eye) + eye * np.array([.9, .62, .08]) * (.6 + .6 * L)
    disc('pink', 'periwinkle_plant', 'opacity', .405, .362, .125, pinkf, .8)
    disc('centre', 'flower_gazania', 'alpha', .189, .823, .066, lambda c, r: c * np.array([.9, .8, .6]) * (.55 + .5 * r[..., None]) + np.array([.10, .16, .02]) * sstep(.33, .1, r)[..., None], .15, .7, .97)
    # fern frond
    c = load(phf('fern_02', 'diff'))[..., :3]; al = load(phf('fern_02', 'alpha'))[..., 0]; al[:, :int(.33 * 2048)] = 0; al[:, int(.475 * 2048):] = 0
    sheet('fern', grade(c, al, 'fern', 1.15, .1), al, phf('fern_02', 'nor_gl'), .5, .75)
    ys, xs = np.nonzero(al > .5); LEAVES['fern'] = [('fern', xs.min() / 2048, ys.min() / 2048, xs.max() / 2048, ys.max() / 2048, 'U', 1)]
    # grass blades: straighten each real blade by its row extents
    c = load(acg('Foliage001', 'Color'))[..., :3]; al = load(acg('Foliage001', 'Opacity'))[..., 0]; g = grade(c, al, 'grass', 1.0, .15)
    comp, (H, W) = components(al); comp = sorted([p for p in comp if np.ptp(p[:, 0]) > .5 * H], key=lambda p: p[:, 1].mean()); LEAVES['blade'] = []
    for k, i in enumerate([1, 3, 7]):
        p = comp[i]; s = al.shape[0] // H; y0, y1 = p[:, 0].min(), p[:, 0].max(); img = np.zeros((1024, 64, 3), np.float32); aa = np.zeros((1024, 64), np.float32); ex = []
        for y in range(y0, y1 + 1): q = p[p[:, 0] == y, 1]; ex.append((q.min() * s, (q.max() + 1) * s))
        ex = np.array(ex, float); sm = lambda z: np.convolve(np.pad(z, 12, 'edge'), np.ones(25) / 25, 'valid'); ex = np.stack([sm(ex[:, 0]), sm(ex[:, 1])], 1); t = np.linspace(0, len(ex) - 1, 1024); l = np.interp(t, range(len(ex)), ex[:, 0]); r = np.interp(t, range(len(ex)), ex[:, 1]); wmax = np.percentile(r - l, 90)
        u = np.linspace(-1, 1, 64); m = (l + r) / 2; hw = (r - l) / 2; X = m[:, None] + u[None] * hw[:, None] * .82
        img = bilinear(g, X, (y0 * s + t * s)[:, None] * np.ones_like(X))
        # smooth taper so blades always end in a point
        v = np.linspace(0, 1, 1024)[:, None]; aa = (np.abs(u[None]) < np.minimum(1, (1 - v) ** .55 * 1.6 + .02))
        sheet(f'blade{k}', img, aa.astype(np.float32), None, .45, .8); LEAVES['blade'].append((f'blade{k}', 0, 0, 1, 1, 'U', 1 / 16))
    sheet('stemtex', g[600:700, 0:64] * 0 + np.array([.12, .26, .03]), np.ones((100, 64), np.float32), None, .55, .3)
    # broad petal: real periwinkle petal rectified, then regraded
    P = s2l(load(phf('periwinkle_plant', 'diff'))[..., :3])[::-1]; Pa = load(phf('periwinkle_plant', 'opacity'))[::-1][..., 0]
    rows = np.arange(805, 970); ext = []
    for y in rows: q = np.nonzero(Pa[y, 735:958] > .5)[0]; ext.append((q.min() + 735 + 7, q.max() + 735 - 7))
    ext = np.array(ext, float); N = 512; t = np.linspace(0, len(rows) - 1, N); l = np.interp(t, range(len(rows)), ext[:, 0]); r = np.interp(t, range(len(rows)), ext[:, 1])
    u = np.linspace(0, 1, N); det = lum(bilinear(P, l[:, None] + (r - l)[:, None] * u[None], (rows[0] + t)[:, None] * np.ones((1, N)))); det /= det.mean(1, keepdims=True)
    U = np.linspace(-1, 1, N)[None] * np.ones((N, 1)); V = np.linspace(0, 1, N)[:, None] * np.ones((1, N))
    fan = U / (.35 + .65 * V); st = sum(np.interp(fan, np.linspace(-1.2, 1.2, n), np.random.default_rng(n).uniform(-1, 1, n)) for n in (40, 90, 170)) / 3
    det = np.clip(1 + (det - 1) * 1.1 + st * .24 * (1 - .4 * V), .4, 1.8)
    def petal(name, base, mid, tipc, edge, blotch, trans, wob, wbase):
        hw = wbase + (1 - wbase) * np.sin(np.clip(V / .72, 0, 1) * math.pi / 2) ** 1.1; top = .965 - wob * (.5 + .5 * np.sin(U * 9 + 1.0)) * .6 - wob * .4 * (.5 + .5 * np.sin(U * 21)) - .30 * np.abs(U) ** 3.2
        al = ((np.abs(U) < hw * .97) & (V < top)).astype(np.float32)
        b, m, tc, e = [np.array(x) for x in (base, mid, tipc, edge)]; q = V[..., None]
        col = (b * (1 - q) ** 2 + m * 2 * q * (1 - q) + tc * q * q) * det[..., None]
        ed = sstep(.10, .0, top - V)[..., None]; col = col * (1 - ed * .6) + e * ed * .6
        if blotch: k = (sstep(.30, .10, V + .025 * st + .10 * U * U))[..., None]; col = col * (1 - k) + np.array([.018, .006, .016]) * k
        sheet(name, col, al, None, .5, trans); LEAVES[name] = [(name, 0, 0, 1, 1, 'U', 1)]
    petal('ppetal', (.60, .015, .003), (.88, .055, .004), (1.0, .19, .010), (1., .40, .05), True, .9, .06, .34)
    petal('wpetal', (.86, .72, .58), (.66, .33, .80), (.50, .14, .64), (.74, .40, .90), False, .8, .0, .4)
    # bark
    c = s2l(load(acg('Bark012', 'Color'))[..., :3])[:1024, :512]; L = lum(c); L = L / L.mean()
    bk = np.array([.20, .135, .085]) * (L[..., None] ** 1.5) * .9 + c * .12
    im = np.ones(bk.shape[:2], np.float32); sheet('bark', bk, im, None, .9, 0.); LEAVES['bark'] = [('bark', 0, 0, 1, 1, 'U', .5)]
    nb = load(acg('Bark012', 'NormalGL'))[:1024, :512].copy(); ni = bpy.data.images.new('nb', 512, 1024, float_buffer=True); ni.colorspace_settings.name = 'Non-Color'; ni.pixels.foreach_set(nb.ravel()); ni.pack(); SHEETS['bark']['nrm'] = ni

    # ---- layouts. every cell is its own island; 1 unit = 256 px
    org = {}
    for i, (k, (x, y, w, h)) in enumerate(CELLS.items()): org[k] = np.array([i * 20., 0, 0]), w / 256, h / 256
    IVY = LEAVES['LeafSet029']; HEART = LEAVES['LeafSet023']; OLD = LEAVES['LeafSet017']; HB = LEAVES['LeafSet014']; BE = LEAVES['LeafSet024']; BOX = LEAVES['LeafSet002']
    def rosette(cell, picks, n, smin, smax, seed, rad=.98, flower=None, sq=1., lift=.25, light=1.):
        o, w, h = org[cell]; rng = random.Random(seed); C = o + [w / 2, h / 2, 0]
        for i in range(n):
            f = 1 - (i + .5) / n                                   # outer leaves first (lowest)
            a = i * 2.39996 + rng.uniform(-.4, .4); size = rng.uniform(smin, smax) * (1 - .18 * (1 - f))
            wob = .86 + .14 * math.sin(3 * a + seed) ; tipr = rad * wob * (f ** .55)
            r = max(0, tipr - size * .85); head = a - math.pi / 2 + rng.uniform(-.45, .45)
            p = C + [r * math.cos(a), r * math.sin(a) * sq, .12 + (1 - f) * .55]
            v = .66 + .58 * (1 - f); t = np.array(tint(rng)) * v * light
            put(rng.choice(picks), p, flat(head, rng.uniform(-.1, .1) + lift * (1 - f), rng.uniform(-.45, .45)), size, t, curl=rng.uniform(.05, .3), fold=rng.uniform(.03, .2))
    rosette('ivy_a', IVY * 2 + HEART * 2 + OLD, 32, .52, .76, 3)
    rosette('ivy_b', IVY + HEART * 3, 30, .50, .78, 8, light=1.12)
    def cluster(cell, picks, seed, arms, per, smin, smax, light=1., rag=.22):
        """ragged spray of small branches seen from the tip: airy outline, dark inside, bright on top"""
        o, w, h = org[cell]; rng = random.Random(seed); C = o + [w / 2, h / 2, 0]
        for a in range(arms):
            lay = a / arms; th = a * 2.39996 + rng.uniform(-.3, .3); R = (.97 - .55 * lay ** 1.5) * (1 - rag * rng.random()); z = .1 + .7 * lay; bend = rng.uniform(-.35, .35)
            pt = lambda t: C + [R * t * math.cos(th + bend * t), R * t * math.sin(th + bend * t), z + .10 * t]; stem_curve([pt(k / 5 * .85) for k in range(6)], .014, .006, (1.1, .7, .6))
            for i in range(per):
                t = (i + .8) / per; s = rng.uniform(smin, smax) * (1 - .15 * t); hd = th + bend * t - math.pi / 2; last = i == per - 1; hd += 0 if last else (1 if i % 2 else -1) * rng.uniform(.55, 1.15)
                p = pt(max(0, min(t, 1) - s * (.85 if last else .45) / R)) + [0, 0, .02 + .05 * rng.random()]; v = light * (.60 + .42 * lay + .28 * t * (1 - lay * .5))
                e = p[:2] - C[:2] + s * np.array([-math.sin(hd), math.cos(hd)]); k = min(1, .96 / max(np.hypot(*e), .01)); put(rng.choice(picks), p * [1, 1, 1], flat(hd, rng.uniform(-.15, .35), rng.uniform(-.6, .6)), s * k, np.array(tint(rng)) * v, curl=rng.uniform(.05, .35), fold=rng.uniform(.05, .22))
    cluster('tree_a', BE + HB, 5, 15, 6, .30, .44); cluster('tree_b', HB * 2 + BE, 12, 13, 6, .32, .46, 1.12)
    cluster('bush_a', BOX, 21, 17, 3, .46, .62, 1.12); cluster('bush_b', HB + BOX, 26, 14, 5, .34, .50, 1.2)
    def sprig(cell, path, picks, n, smin, smax, seed, rs=.022, wrap=False, dens=None, spread=(.7, 1.3), shrink=.35):
        o, w, h = org[cell]; rng = random.Random(seed); pts = [o + np.array([*path(k / 24), .0]) for k in range(25)]; stem_curve(pts, rs, rs if wrap else rs * .4, (1.1, .75, .7))
        for i in range(n):
            t = (i + rng.uniform(-.3, .3)) / n
            if dens and rng.random() > dens(t): continue
            t = min(max(t, 0), 1); p = o + np.array([*path(t), 0]); q = o + np.array([*path(min(t + .02, 1)), 0]); d = q - p; base = math.atan2(d[1], d[0]) - math.pi / 2 if abs(d).sum() > 1e-6 else math.pi * (cell != 'x')
            s = rng.uniform(smin, smax) * (1 if wrap else 1 - shrink * t); side = 1 if i % 2 else -1
            R = flat(base + side * rng.uniform(*spread), rng.uniform(-.1, .3), rng.uniform(-.5, .5)); T = np.array(tint(rng)) * (1.0 if wrap else .9 + .3 * t); z = rng.uniform(.05, .45); lf = rng.choice(picks); cu = rng.uniform(.05, .35)
            for dy in ((-h, 0, h) if wrap else (0,)): put(lf, p + [0, dy, z], R, s, T, curl=cu)
    sprig('ivy_c', lambda t: (1 + .16 * math.sin(t * 5), .08 + 1.55 * t), IVY + HEART * 2, 23, .46, .70, 4)
    o = org['ivy_c'][0]; put(IVY[2], o + [.9, 1.5, .3], flat(.2), .42, (1.2, 1.15, 1))
    # hanging strands: leaves point downwards, tile in V
    for c, sd, P in (('vine_a', 31, IVY + HEART * 2), ('vine_b', 37, IVY + HEART * 4)):
        sprig(c, lambda t: (.5 + .05 * math.sin(t * 2 * math.pi) + .025 * math.sin(t * 6 * math.pi + sd), 4 - 4 * t), P, 52, .26, .50, sd, .014, True, dens=lambda t: .94, spread=(.25, 1.35))
    # wisteria racemes
    WP = LEAVES['wpetal'][0]
    def raceme(cell, n, R0, seed, topgap=.12):
        """loose spiral of pea florets: pale open banner petal + two darker wing petals, buds at the tip"""
        o, w, h = org[cell]; rng = random.Random(seed); L = h - topgap - .10; stem_curve([o + [w / 2, h - .01 - k / 10 * (h - .2), 0] for k in range(11)], .016, .007, (1.2, 1, 1))
        for i in range(n):
            t = (i + rng.uniform(-.4, .4)) / n; t = min(max(t, 0), 1) ** .88; th = i * 2.39996 + rng.uniform(-.3, .3); d = np.array([math.cos(th), 0, math.sin(th)])
            r = R0 * min(1, .6 + t * 3) * (1 - t) ** .6 * rng.uniform(.7, 1.12) + .02; y = h - topgap - .07 - t * L; s = (.235 * (1 - t) ** .45 + .07) * rng.uniform(.85, 1.15)
            p = o + [w / 2 + d[0] * r * .8, y, d[2] * r * .8]; dep = .5 + .5 * sstep(-.7, .6, d[2]); v = rng.uniform(.82, 1.18) * dep
            face = np.array([d[0] * .9 + rng.uniform(-.35, .35), rng.uniform(-.35, .25), max(.25, d[2]) + .25]); roll = -d[0] * .9 + rng.uniform(-.35, .35)
            rr, uu, nn = orient(np.cross((0, 1, 0), face), (0, 1, 0)); M = np.stack([rr, uu, nn], 1) @ rot((0, 0, 1), roll)
            c1 = np.array([1.12 - .45 * t, 1.0 - .6 * t, 1.05 - .22 * t]) * v; c2 = np.array([.68, .36, .74]) * v
            stem_curve([o + [w / 2, y + .04, .01], p], .007, .005, (1.6, .8, 2.))
            if t < .74:
                put(WP, p, M @ rot((1, 0, 0), .25), s, c1, curl=.45, fold=-.18, nu=4, nv=4, tintbase=c1 * [1.15, 1.2, .8])
                for sg in (-1, 1): put(WP, p + nn * .025, M @ rot((0, 0, 1), math.pi + sg * .30) @ rot((1, 0, 0), .35), s * .78, c2 * rng.uniform(.85, 1.2), curl=.35, fold=-.25, nu=3, nv=3, wscale=.62)
            else: put(WP, p, M @ rot((0, 0, 1), math.pi + rng.uniform(-.5, .5)), s * 1.1, c2 * [1.05, 1.0, 1.05], curl=.3, fold=-.5, nu=3, nv=3, wscale=.62)
    raceme('wist_a', 92, .40, 1); raceme('wist_b', 78, .34, 7); raceme('wist_c', 30, .36, 9)
    # wisteria leaf: pinnate
    o, w, h = org['wleaf']; stem_curve([o + [w / 2 + .03 * math.sin(k * .5), .02 + k * .17, 0] for k in range(11)], .013, .005, (1.2, 1, 1)); rng = random.Random(5)
    for i in range(6):
        y = .3 + i * .235
        for sg in (-1, 1): put(rng.choice(HB + BE), o + [w / 2, y, .02 + .02 * i], flat(-sg * 1.05, rng.uniform(0, .2), rng.uniform(-.3, .3)), .46 - .022 * i, np.array(tint(rng)) * 1.35, wscale=.62)
    put(HB[0], o + [w / 2, 1.62, .1], flat(0), .36, (1.4, 1.35, 1.1), wscale=.7)
    o, w, h = org['fern']; put(LEAVES['fern'][0], o + [w / 2, .03, 0], np.eye(3), h - .06, curl=0, fold=.05, nv=10, wscale=1.12)
    # blades + tuft
    for k in range(3): o, w, h = org[f'blade{k}']; put(LEAVES['blade'][k], o + [w / 2, 0, 0], np.eye(3), h - .03, (1.2, 1.12, 1), curl=0, fold=.15, nv=8, wscale=1.75, tintbase=(.65, .62, .6))
    o, w, h = org['tuft']; rng = random.Random(14)
    for i in range(38):
        f = i / 37; k = rng.randrange(3); x = 1 + rng.uniform(-.55, .55); L = rng.uniform(1.0, 1.95) * (1 if i > 10 else .85); lean = (x - 1) * .55 + rng.uniform(-.28, .28); bend = lean * .9 + rng.uniform(-.25, .25)
        S = SHEETS[f'blade{k}']; b = len(S['verts']); wd = rng.uniform(.035, .058); p = np.array([x, 0.]); ang = lean; T = np.array(tint(rng, .2, .12)); z = f * .5; n = 12
        for j in range(n + 1):
            v = j / n; nrm = np.array([math.cos(ang), -math.sin(ang)])
            for sg in (-1, 1): q = p + nrm * sg * wd; S['verts'].append(o + [min(max(q[0], .04), 1.96), min(q[1], 1.97), z]); S['uvs'].append((.5 + sg * .5, v)); S['tints'].append((*(T * (.55 + .7 * v)), 1))
            ang = lean + bend * v * v; p = p + np.array([math.sin(ang), math.cos(ang)]) * L / n
        for j in range(n): a = b + 2 * j; S['faces'].append((a, a + 1, a + 3, a + 2))
    def one(cell, lf, sc=.97, T=(1, 1, 1), **k): o, w, h = org[cell]; s = min(w, h) * sc; put(lf, o + [w / 2, h / 2 - s / 2, 0], np.eye(3), s, T, curl=0, fold=0, **k)
    one('daisy', LEAVES['daisy'][1]); one('daisy2', LEAVES['daisy'][4]); one('pink', LEAVES['pink'][0]); one('butter', LEAVES['butter'][0]); one('centre', LEAVES['centre'][0]); one('petal', LEAVES['ppetal'][0], .97, nu=2, nv=2)
    # poppy leaf: feathery sprig of serrated leaves
    o, w, h = org['poppyleaf']; SL = LEAVES['LeafSet026']; put(SL[0], o + [.5, .02, .1], flat(0), 1.44, (1.15, 1.1, 1.1), curl=.0, wscale=1.0)
    for i, (y, sg, s) in enumerate([(.25, 1, .55), (.32, -1, .58), (.6, 1, .52), (.68, -1, .5)]): put(SL[i + 1], o + [.5, y, .02], flat(-sg * .85), s, np.array([1, 1, 1.05]) * (.9 + .06 * i), wscale=.95)
    # poppy bud (hairy green capsule with an orange slit), and stem
    o, w, h = org['bud']
    for a, T in ((-.35, (.9, .95, 1)), (.35, (1, 1.05, 1)), (0, (1.2, 1.2, 1.1))): put(HB[1], o + [.25 + a * .2, .015, .1 + (.1 if a == 0 else 0)], flat(-a * .3), .44, T, curl=.05, fold=-.3, wscale=.85)
    put(LEAVES['ppetal'][0], o + [.25, .27, .05], flat(0), .22, (1, 1, 1), wscale=.7)
    o, w, h = org['stem']; stem_curve([o + [w / 2, y, 0] for y in (-.05, .55)], .13, .13, (1.25, 1.15, 1))
    o, w, h = org['leaf']; put(IVY[1], o + [.5, .03, 0], np.eye(3), .94, (1.1, 1.1, 1), curl=0, fold=.1)
    o, w, h = org['bark']; put(LEAVES['bark'][0], o + [.5, 0, 0], np.eye(3), 2, curl=0, fold=0, nu=1, nv=1)

    # ---- build blender meshes + materials
    mats = []
    for k, S in SHEETS.items():
        if not S['verts']: continue
        me = bpy.data.meshes.new(k); me.from_pydata([tuple(v) for v in S['verts']], [], S['faces']); uv = me.uv_layers.new(); li = np.empty(len(me.loops), int); me.loops.foreach_get('vertex_index', li)
        uv.data.foreach_set('uv', np.array(S['uvs'], np.float32)[li].ravel()); ca = me.color_attributes.new('tint', 'FLOAT_COLOR', 'POINT'); ca.data.foreach_set('color', np.array(S['tints'], np.float32).ravel()); me.shade_smooth()
        ob = bpy.data.objects.new(k, me); bpy.context.scene.collection.objects.link(ob)
        m = bpy.data.materials.new(k); m.use_nodes = True; nt = m.node_tree; N = nt.nodes; N.clear(); lk = nt.links.new
        out = N.new('ShaderNodeOutputMaterial'); mix = N.new('ShaderNodeMixShader'); tr = N.new('ShaderNodeBsdfTransparent'); tx = N.new('ShaderNodeTexImage'); tx.image = S['img']; tx.extension = 'EXTEND'
        th = N.new('ShaderNodeMath'); th.operation = 'GREATER_THAN'; th.inputs[1].default_value = .5; lk(tx.outputs['Alpha'], th.inputs[0]); lk(th.outputs[0], mix.inputs[0]); lk(tr.outputs[0], mix.inputs[1]); lk(mix.outputs[0], out.inputs[0])
        vc = N.new('ShaderNodeVertexColor'); vc.layer_name = 'tint'; mu = N.new('ShaderNodeVectorMath'); mu.operation = 'MULTIPLY'; lk(tx.outputs[0], mu.inputs[0]); lk(vc.outputs[0], mu.inputs[1])
        df = N.new('ShaderNodeBsdfDiffuse'); lk(mu.outputs[0], df.inputs[0])
        ge = N.new('ShaderNodeNewGeometry'); nsrc = ge.outputs['Normal']
        if S['nrm']:
            nx = N.new('ShaderNodeTexImage'); nx.image = S['nrm'] if not isinstance(S['nrm'], str) else bpy.data.images.load(S['nrm'], check_existing=True); nx.image.colorspace_settings.name = 'Non-Color'
            nm = N.new('ShaderNodeNormalMap'); nm.inputs[0].default_value = 1.3; lk(nx.outputs[0], nm.inputs[1]); nsrc = nm.outputs[0]
        ma = N.new('ShaderNodeVectorMath'); ma.operation = 'MULTIPLY_ADD'; ma.inputs[1].default_value = ma.inputs[2].default_value = (.5, .5, .5); lk(nsrc, ma.inputs[0]); en = N.new('ShaderNodeEmission'); lk(ma.outputs[0], en.inputs[0])
        # data: rough varies inversely with luminance detail; veins (bright) pass less light
        bw = N.new('ShaderNodeRGBToBW'); lk(tx.outputs[0], bw.inputs[0]); mr = N.new('ShaderNodeMapRange'); lk(bw.outputs[0], mr.inputs[0]); mr.inputs[1].default_value = .05; mr.inputs[2].default_value = .5; mr.inputs[3].default_value = S['rough'] + .1; mr.inputs[4].default_value = S['rough'] - .1
        cb = N.new('ShaderNodeCombineXYZ'); lk(mr.outputs[0], cb.inputs[0]); cb.inputs[1].default_value = S['trans']; ed = N.new('ShaderNodeEmission'); lk(cb.outputs[0], ed.inputs[0])
        me.materials.append(m); mats.append((nt, mix, (df, en, ed)))
    sc = bpy.context.scene; setup_cycles(sc, 96); sc.render.film_transparent = True; sc.cycles.transparent_max_bounces = 64; sc.cycles.use_denoising = False
    wd = bpy.data.worlds.new('w'); sc.world = wd; wd.use_nodes = True; bg = wd.node_tree.nodes['Background']; bg.inputs[0].default_value = (1, 1, 1, 1)
    cam = bpy.data.objects.new('c', bpy.data.cameras.new('c')); sc.collection.objects.link(cam); sc.camera = cam; cam.data.type = 'ORTHO'
    sc.render.image_settings.file_format = 'OPEN_EXR'; sc.render.image_settings.color_depth = '32'; sc.render.image_settings.color_mode = 'RGBA'
    final = [np.zeros((A, A, 4), np.float32) for _ in range(3)]
    for ps in range(3):
        for nt, mix, sh in mats: nt.links.new(sh[ps].outputs[0], mix.inputs[2])
        sc.cycles.samples = 96 if ps == 0 else 24
        for k, (x, y, w, h) in CELLS.items():
            o, W, H = org[k]; cam.location = (o[0] + W / 2, H / 2, 10); cam.data.ortho_scale = max(W, H); sc.render.resolution_x = w * 2; sc.render.resolution_y = h * 2
            f = f'{WORK}{k}_{ps}.exr'; sc.render.filepath = f; render()
            im = bpy.data.images.load(f); im.reload(); a = np.empty(w * h * 16, np.float32); im.pixels.foreach_get(a); bpy.data.images.remove(im)
            a = a.reshape(h * 2, w * 2, 4); a = (a[0::2, 0::2] + a[1::2, 0::2] + a[0::2, 1::2] + a[1::2, 1::2]) / 4
            if k not in ('bark',):
                m = np.ones((h, w), np.float32); m[:, :4] = m[:, -4:] = 0
                if k not in WRAPV and not k.startswith(('blade', 'stem', 'tuft')): m[:4] = m[-4:] = 0
                a *= m[..., None]
            rgb = pushpull(a[..., :3], a[..., 3]); Y = A - y - h; al = a[..., 3]
            final[ps][Y:Y + h, x:x + w] = np.dstack([rgb, al])
        print('pass', ps, 'done', flush=True)
    col, nr, dt = final
    al = np.clip((col[..., 3] - .5) * 1.25 + .56, 0, 1); al[col[..., 3] < .02] = 0
    c = col[..., :3]; L = lum(c)[..., None]; c = np.clip(L + (c - L) * 1.06, 0, 1)
    n = nr[..., :3] * 2 - 1; n[..., 2] = np.maximum(n[..., 2], .25); n /= np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-5)
    empty = np.ones((A, A), bool)
    for x, y, w, h in CELLS.values(): empty[A - y - h:A - y, x:x + w] = False
    n[empty] = (0, 0, 1)
    d = np.zeros((A, A, 3), np.float32); d[..., 0] = np.clip(dt[..., 0], .2, 1); d[..., 1] = np.clip(dt[..., 1], 0, 1)
    save(np.dstack([l2s(c), al]), 'foliage_color', True, 92); save(np.dstack([n * .5 + .5, al * 0 + 1]), 'foliage_normal', False, 92); save(np.dstack([d, al * 0 + 1]), 'foliage_rough_trans', False, 88)
def save(a, name, alpha, q):
    im = bpy.data.images.new(name, A, A, alpha=True); im.colorspace_settings.name = 'Non-Color'; im.alpha_mode = 'CHANNEL_PACKED'; im.pixels.foreach_set(a.astype(np.float32).ravel()); p = WORK + name + '.png'; im.filepath_raw = p; im.file_format = 'PNG'; im.save()
    subprocess.run(['cwebp', '-quiet', '-q', str(q), '-m', '6', '-sharp_yuv'] + (['-exact', '-alpha_q', '100'] if alpha else ['-noalpha']) + [p, '-o', TEX + name + '.webp'], check=True)
def render():
    """render still; fall back to CPU if the GPU is out of memory"""
    try: bpy.ops.render.render(write_still=True)
    except RuntimeError as e: print('GPU render failed, using CPU:', str(e)[:80], flush=True); bpy.context.scene.cycles.device = 'CPU'; bpy.ops.render.render(write_still=True)
def setup_cycles(sc, spp):
    sc.render.engine = 'CYCLES'; p = bpy.context.preferences.addons['cycles'].preferences
    try:
        p.compute_device_type = 'METAL'; p.get_devices()
        for d in p.devices: d.use = True
        sc.cycles.device = 'GPU'
    except Exception as e: print('cpu', e)
    sc.cycles.samples = spp; sc.render.use_persistent_data = True

exec(open(os.path.join(ROOT, 'tools/blender/foliage_mesh.py')).read())
if 'atlas' in args: build_atlas()
if 'mesh' in args: build_meshes()
if 'preview' in args: preview()
if 'close' in args or 'preview' in args: closeups()
if 'beauty' in args: beauty(); hero()
