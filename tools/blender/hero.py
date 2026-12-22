"""PUFF-1N hero builder.  Re-runnable:
  /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python tools/blender/hero.py -- [--res 2048] [--samples 32] [--nobake]
Builds geometry, authors procedural materials on CC0 textures (raw/hero), bakes atlases with Cycles,
writes public/models/hero.glb, public/models/hero_belt.json, public/textures/scarf_*.jpg.
Blender space: Z up, hero faces -Y, hero's left = +X.  (glTF: Y up, faces +Z.)
"""
import bpy, bmesh, math, json, os, sys, time
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
RAW = os.path.join(ROOT, 'raw/hero')
ARGV = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
def arg(name, d):
    return type(d)(ARGV[ARGV.index(name) + 1]) if name in ARGV else d
RES = arg('--res', 2048)
SAMPLES = arg('--samples', 48)
NOBAKE = '--nobake' in ARGV
BAKEDIR = os.path.join(RAW, 'baked'); os.makedirs(BAKEDIR, exist_ok=True)
T0 = time.time()
def log(*a): print(f'[hero {time.time()-T0:6.1f}s]', *a, flush=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
col = scene.collection
rng = np.random.default_rng(7)

# ------------------------------------------------------------------ dimensions
C = np.array([0, 0, 1.25])             # body centre
AX = np.array([.975, .95, .95])        # body semi axes
R = .95
HUB = np.array([.985, 0, .50])          # left tread hub
ARCH_R, ARCH_X = .115, .62             # wheel arch radius, depth plane
SHOULDER = (99, 9)

# ------------------------------------------------------------------ sphere-space helpers
def ae(az, el):
    a, e = np.radians(az), np.radians(el)
    return np.stack([np.sin(a)*np.cos(e), -np.cos(a)*np.cos(e), np.sin(e)], -1)
def unit(v): return v / np.linalg.norm(v, axis=-1, keepdims=True)
def nrm(d): return unit(d / AX)
def surf(d, h=0.0):
    """unit dir -> local body position (relative to body centre), h metres off the paint"""
    d = np.asarray(d, float)
    h = np.asarray(h, float)
    return d*AX + nrm(d)*(h[..., None] if h.ndim else h)
def basis(d):
    n = nrm(np.asarray(d, float)); up = np.array([0, 0, 1.]) if abs(n[2]) < .98 else np.array([0, 1., 0])
    r = unit(np.cross(up, n)); return r, np.cross(n, r), n      # right (as seen from outside), up, normal

def spline(pts, closed=False, corners=(), n=20):
    """centripetal-ish Catmull-Rom through (az,el) points, on the sphere, with sharp corners"""
    P = ae(np.array([p[0] for p in pts], float), np.array([p[1] for p in pts], float))
    N = len(P); out = []
    segs = N if closed else N-1
    cs = set(corners)
    for i in range(segs):
        p1, p2 = P[i], P[(i+1) % N]
        p0 = P[(i-1) % N] if (closed or i > 0) else 2*p1-p2
        p3 = P[(i+2) % N] if (closed or i+2 < N) else 2*p2-p1
        if i in cs: p0 = 2*p1-p2
        if (i+1) % N in cs: p3 = 2*p2-p1
        l0, l1, l2 = [max(np.linalg.norm(a-b)**.5, 1e-5) for a, b in ((p1, p0), (p2, p1), (p3, p2))]
        m1 = (p1-p0)/l0 - (p2-p0)/(l0+l1) + (p2-p1)/l1
        m2 = (p2-p1)/l1 - (p3-p1)/(l1+l2) + (p3-p2)/l2
        m1, m2 = m1*l1, m2*l1
        t = np.linspace(0, 1, n, endpoint=False)[:, None]
        out.append((2*t**3-3*t**2+1)*p1 + (t**3-2*t**2+t)*m1 + (-2*t**3+3*t**2)*p2 + (t**3-t**2)*m2)
    if not closed: out.append(P[-1:])
    return unit(np.concatenate(out))

def dist(d, S, chunk=400000):
    d = d.reshape(-1, 3).astype(np.float32); S = S.astype(np.float32); o = np.empty(len(d), np.float32)
    for i in range(0, len(d), chunk):
        m = (d[i:i+chunk] @ S.T).max(1); o[i:i+chunk] = np.sqrt(np.maximum(2-2*m, 0))
    return o*R

class Region:
    def __init__(s, pts, corners=(), centre=None, mirror=True, n=16):
        s.S = spline(pts, True, corners, n); s.mirror = mirror
        c = unit(s.S.mean(0)) if centre is None else ae(*centre)
        s.c = c; s.r, s.u, _ = basis(c); s.r = unit(np.cross([0, 0, 1.], c)) if abs(c[2]) < .98 else s.r
        s.u = np.cross(c, s.r); s.poly = s.proj(s.S)
        # dense samples for the distance
        t = np.linspace(0, 1, 6, endpoint=False)[:, None, None]
        s.D = unit((s.S*(1-t) + np.roll(s.S, -1, 0)*t).reshape(-1, 3))
    def proj(s, d):
        z = np.clip(d @ s.c, -1, 1); a = np.arccos(z); k = a/np.maximum(np.sqrt(1-z*z), 1e-6)
        return np.stack([(d @ s.r)*k, (d @ s.u)*k], -1)
    def sd(s, d):
        d = np.asarray(d, float).reshape(-1, 3)
        if s.mirror: d = d*[1, 1, 1]; d[:, 0] = np.abs(d[:, 0])
        q = s.proj(d); ins = np.zeros(len(d), bool)
        A, B = s.poly, np.roll(s.poly, -1, 0)
        for (x0, y0), (x1, y1) in zip(A, B):
            if y0 == y1: continue
            c = (y0 > q[:, 1]) != (y1 > q[:, 1]); ins ^= c & (q[:, 0] < (x1-x0)*(q[:, 1]-y0)/(y1-y0)+x0)
        D = dist(d, s.D); return np.where(ins, -D, D)

def sym(half):
    """half outline from top centre to bottom centre (az>=0) -> closed symmetric"""
    return half + [(-a, e) for a, e in half[::-1] if a != 0]

# ------------------------------------------------------------------ design curves (az from front, el), +X half
VISOR = Region(sym([(0, 26.5), (9, 27.6), (20, 32), (33, 35.8), (47, 34), (58, 26.5), (63, 15), (59.5, 3), (47, -5), (32, -7.6), (15, -5.5), (0, -4)]),
               centre=(0, 14), mirror=False)
SLOT = Region([(106, 66), (94, 52), (86.5, 38), (82.5, 27), (91, 35), (100, 48), (112, 62)], corners=(0, 3), n=16)
RED = Region([(-20, 20), (40, 20), (62, 1.5), (72, 12), (81, 23.5), (86, 36), (94, 52), (108, 64), (130, 57), (152, 43), (170, 32.5), (180, 30),
              (186, 45), (200, 80), (340, 80)], corners=(0, 1, 2, 11, 12), centre=(60, 60))
PETAL = Region([(29, 66), (47, 58), (61, 45), (67.5, 30), (68, 14), (50, 12), (9.5, 12), (9, 28), (13.5, 40), (21, 54)], corners=(0, 4, 5, 6))
TAIL = Region([(105, 3), (116, -11), (136, -27), (158, -36), (184, -38), (184, -48), (158, -47), (134, -39.5), (116, -27), (102, -10)], corners=(0, 4, 5, 9))
TS = 1.10                              # tread scale
circ = [(0.0, .255*TS, .150*TS), (.385*TS, -.262*TS, .128*TS), (-.385*TS, -.262*TS, .128*TS)]   # (y,z,r) hub-local belt centre-line circles
def tri_sd(y, z):
    """signed distance to the triangle through the three belt circles (radius lerped)"""
    V = np.array([c[:2] for c in circ]); D = np.full(y.shape, 9.); ins = np.ones(y.shape, bool)
    for k in range(3):
        a, b = V[k], V[(k+1) % 3]; e = b-a; t = np.clip(((y-a[0])*e[0]+(z-a[1])*e[1])/(e@e), 0, 1); r = circ[k][2]*(1-t)+circ[(k+1) % 3][2]*t
        D = np.minimum(D, np.hypot(y-a[0]-t*e[0], z-a[1]-t*e[1])-r); ins &= ((y-a[0])*e[1]-(z-a[1])*e[0]) > 0
    return np.where(ins, -.2, D)
def arch_f(d):
    p = d*AX+C; q = tri_sd(p[:, 1]-HUB[1], p[:, 2]-HUB[2])-ARCH_R-.075; w = ARCH_X-np.abs(p[:, 0]); k = .05
    m = np.maximum(q, w); h = np.maximum(k-np.abs(q-w), 0)/k
    return m+h*h*k*.25
SEAMS = [  # (points, mirrored)
    ([(47, -6), (51, -22), (51, -42), (44, -62), (20, -76)], 1), ([(51, -25), (60, -22), (72, -17)], 1), ([(61, 3), (66, -8), (71, -17)], 1),
    ([(0, -43), (25, -43), (50, -40)], 1), ([(0, 60), (14, 62), (29, 66)], 1), ([(29, 66), (60, 76), (120, 76), (180, 70)], 1),
    ([(110, 63), (118, 44), (117, 24)], 1), ([(117, 12), (135, 9.5), (158, 8), (180, 7.5)], 1), ([(180, -48), (180, -88)], 0),
    ([(140, 50), (138, 28), (136, 9.5)], 1), ([(150, -45), (152, -60), (165, -78)], 1), ([(90, 62), (74, 52), (61, 45)], 1),
]
SEAM_S = [spline(p, n=300) for p, m in SEAMS]
RIVETS = []
def rivets_along(S, off, step=.19, start=.06):
    L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(S, axis=0), axis=1))]*R
    for l in np.arange(start, L[-1]-.03, step):
        i = min(np.searchsorted(L, l), len(S)-2); t = unit(S[i+1]-S[i]); n = unit(np.cross(S[i], t))
        RIVETS.append(unit(S[i]+n*off/R))
for S_, (p, m), o in zip(SEAM_S, SEAMS, [.034, -.034, .034, -.034, .03, -.034, .034, -.034, .034, .034, .034, -.034]): rivets_along(S_, o)
for reg, o in ((RED, .034), (PETAL, .034), (TAIL, .034)):
    c = np.roll(reg.S, 0, 0); inn = -1
    rivets_along(np.concatenate([c, c[:1]]), .034 if reg.sd(unit(c[40:41]+np.cross(c[40], unit(c[41]-c[40]))*.03)[None][0])[0] < 0 else -.034, .21)
def clean_rivets():
    P = np.array(RIVETS); P = P[P[:, 0] > .02]
    ok = (VISOR.sd(P) > .095) & (SLOT.sd(P) > .045) & (arch_f(P) > .06) & (dist(P, ae(*SHOULDER)[None]) > .30)
    ok &= (np.abs(RED.sd(P)) > .022) & (np.abs(PETAL.sd(P)) > .022) & (np.abs(TAIL.sd(P)) > .022)
    ok &= np.min([dist(P, s) for s in SEAM_S], 0) > .02
    for b, q in (((164, -14), .235), ((180, -14), .12), ((139, -4), .15)): ok &= dist(P, ae(*b)[None]) > q
    ok &= (P[:, 2] < .97) & (P[:, 0] > .05)
    out = []
    for p in P[ok]:
        if all(np.linalg.norm(p-q) > .085 for q in out): out.append(p)
    return np.array(out)
RIV = clean_rivets()
log('rivets', len(RIV)*2)

# stencil glyphs on tangent plane at the back, in metres; u to the right as seen from behind
def stencil_sd(d):
    r, u, n = basis(ae(180, 18.5)); q = d.reshape(-1, 3); x = (q @ r)*R/np.maximum(q @ n, .2); y = (q @ u)*R/np.maximum(q @ n, .2)
    x = np.where(q @ n < .5, 9, x)
    x = x-y*.12                                         # slight italic
    def box(cx, cy, w, h): return np.maximum(np.abs(x-cx)-w/2, np.abs(y-cy)-h/2)
    H = .235; p_, q_ = x+.156, y-.066; one = np.minimum(box(-.112, 0, .056, H), np.maximum.reduce([np.abs(-p_*.64+q_*.77)-.022, x+.10, -(x+.196), y-H/2]))
    a = np.minimum(box(.018, 0, .052, H), box(.182, 0, .052, H))
    dia = np.maximum(np.abs((x-.10)*.82+y*.57)-.028, box(.10, 0, .216, H))
    g = np.minimum(np.minimum(one, a), dia)
    br = np.minimum(np.abs(y-.012)-.007, 9)              # stencil bridges
    g = np.maximum(g, -np.where(x < -.02, br, np.minimum(np.abs(y+.03*np.sign(x-.1))-.007, 9)))
    bar = np.maximum(np.abs(y+.15)-.008, np.abs(x-.02)-.20)
    return np.minimum(g, bar)

# ------------------------------------------------------------------ mesh helpers
SRC = {}   # source materials by key (assigned later)
def smat(k):
    if k not in SRC: SRC[k] = bpy.data.materials.new('src_'+k)
    return SRC[k]
def new_obj(name, me, parent=None, loc=(0, 0, 0)):
    o = bpy.data.objects.new(name, me); col.objects.link(o); o.location = loc
    if parent: o.parent = parent
    return o
def select(objs, active=None):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs: o.select_set(True)
    bpy.context.view_layer.objects.active = active or objs[0]
def finish(me, angle=35):
    me.shade_smooth(); me.set_sharp_from_angle(angle=math.radians(angle)); me.update()

def grid(P, mat='dark', cu=False, cv=False, uvscale=1., cap0=False, cap1=False, flip=False, name='g', angle=35, uv=None):
    """P[nu][nv][3] -> smooth quad mesh with metre UVs. cu/cv: closed in u/v. mat may be callable(i,j)->key"""
    P = np.asarray(P, float); nu, nv = P.shape[:2]
    bm = bmesh.new(); V = [[bm.verts.new(P[i, j]) for j in range(nv)] for i in range(nu)]
    A = np.concatenate([P, P[:1]]) if cu else P; B = np.concatenate([P, P[:, :1]], 1) if cv else P
    Lu = np.concatenate([np.zeros((1, A.shape[1])), np.cumsum(np.linalg.norm(np.diff(A, axis=0), axis=2), 0)]).mean(1)
    Lv = np.concatenate([np.zeros((B.shape[0], 1)), np.cumsum(np.linalg.norm(np.diff(B, axis=1), axis=2), 1)], 1).mean(0)
    uvl = bm.loops.layers.uv.new('UV'); keys = []; NI = nu if cu else nu-1; nch = max(int(math.ceil(Lu[-1]*uvscale/1.25)), 1) if uv is None else 1
    def key(k):
        if k not in keys: keys.append(k)
        return keys.index(k)
    for i in range(nu if cu else nu-1):
        for j in range(nv if cv else nv-1):
            ids = [(i, j), (i+1, j), (i+1, j+1), (i, j+1)]
            if flip: ids = ids[::-1]
            vs = [V[a % nu][b % nv] for a, b in ids]
            if len(set(vs)) < 4: continue
            f = bm.faces.new(vs); f.material_index = key(mat(i, j) if callable(mat) else mat)
            for l, (a, b) in zip(f.loops, ids):
                ch = i*nch//NI; l[uvl].uv = (Lu[a]*uvscale-ch*1.25, Lv[b]*uvscale+ch*(Lv[-1]*uvscale+.05)) if uv is None else uv(a, b)
    for on, i0 in ((cap0, 0), (cap1, nu-1)):
        if on:
            vs = V[i0] if (i0 == 0) == flip else V[i0][::-1]
            f = bm.faces.new(vs); f.material_index = key(mat(max(i0-1, 0), 0) if callable(mat) else mat)
            c = P[i0].mean(0); a = P[i0][0]-c; ex = a/np.linalg.norm(a); nn = np.cross(a, P[i0][nv//4]-c); ey = np.cross(unit(nn), ex)
            for l in f.loops:
                q = np.array(l.vert.co)-c; l[uvl].uv = (q@ex*uvscale-1-i0, q@ey*uvscale-1)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for k in keys: me.materials.append(smat(k))
    finish(me, angle); return me

def lathe(profile, seg=32, mat='steel', frame=None, origin=(0, 0, 0), shape=lambda a: 1., **kw):
    """profile [(axial, radius[, mat])], frame = (e1,e2,axis)"""
    e1, e2, ax = frame if frame is not None else (np.array([0, 1., 0]), np.array([0, 0, 1.]), np.array([1., 0, 0]))
    t = np.linspace(0, 2*np.pi, seg, endpoint=False); o = np.array(origin, float)
    P = np.array([[o+ax*p[0]+(e1*math.cos(a)+e2*math.sin(a))*max(p[1], 1e-4)*shape(a) for p in profile] for a in t])
    mats = [p[2] if len(p) > 2 else mat for p in profile]
    return grid(P, mat=lambda i, j: mats[j], cu=True, **kw)

def prism(poly, x0, x1, mat='red', bevel=.008, segs=2, side=None, frame=None, origin=(0, 0, 0)):
    """extrude polygon (y,z) along x, bevelled"""
    e1, e2, ax = frame if frame is not None else (np.array([0, 1., 0]), np.array([0, 0, 1.]), np.array([1., 0, 0]))
    o = np.array(origin, float); bm = bmesh.new()
    a = [bm.verts.new(o+e1*p[0]+e2*p[1]+ax*x0) for p in poly]; b = [bm.verts.new(o+e1*p[0]+e2*p[1]+ax*x1) for p in poly]
    bm.faces.new(a[::-1]); bm.faces.new(b); n = len(a)
    for i in range(n): bm.faces.new((a[i], a[(i+1) % n], b[(i+1) % n], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if bevel: 
        es = [e for e in bm.edges if len(e.link_faces) == 2 and e.calc_face_angle(0) > .5]
        bmesh.ops.bevel(bm, geom=es, offset=bevel, segments=segs, profile=.6, affect='EDGES', clamp_overlap=True)
    bm.loops.layers.uv.new('UV')
    me = bpy.data.meshes.new('prism'); bm.to_mesh(me); bm.free(); me.materials.append(smat(mat)); finish(me, 40)
    smart_uv(me); wn(me); return me
def box(c, s, mat='steel', bevel=.006, frame=None, segs=2):
    p = [(-s[1]/2, -s[2]/2), (s[1]/2, -s[2]/2), (s[1]/2, s[2]/2), (-s[1]/2, s[2]/2)]
    return prism(p, -s[0]/2, s[0]/2, mat, bevel, segs, frame=frame, origin=c)

def wn(me):
    o = new_obj('tmp', me); select([o]); m = o.modifiers.new('w', 'WEIGHTED_NORMAL'); m.keep_sharp = True; m.weight = 100
    bpy.ops.object.modifier_apply(modifier='w'); bpy.data.objects.remove(o)
def smart_uv(me):
    o = new_obj('tmp', me); select([o]); bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(50), island_margin=.01, area_weight=0, correct_aspect=False, scale_to_bounds=False)
    bpy.ops.object.mode_set(mode='OBJECT'); bpy.data.objects.remove(o); metre_uv(me)
def metre_uv(me):
    uv = np.empty(len(me.loops)*2, np.float32); me.uv_layers[0].data.foreach_get('uv', uv); uv = uv.reshape(-1, 2)
    me.calc_loop_triangles(); T = np.array([t.loops for t in me.loop_triangles]); A3 = sum(t.area for t in me.loop_triangles)
    a, b, c = uv[T[:, 0]], uv[T[:, 1]], uv[T[:, 2]]; A2 = np.abs((b[:, 0]-a[:, 0])*(c[:, 1]-a[:, 1])-(b[:, 1]-a[:, 1])*(c[:, 0]-a[:, 0])).sum()/2
    me.uv_layers[0].data.foreach_set('uv', (uv*math.sqrt(A3/max(A2, 1e-12))).ravel())
def scale_uv(me, k):
    for l in me.uv_layers[0].data: l.uv = l.uv*k
    return me

_off = [0]
def join(meshes, name, parent=None, loc=(0, 0, 0), sub=(0, 0, 0)):
    """join meshes into object `name`; `sub` is subtracted from the vertices (pivot)"""
    obs = []
    for m in meshes:
        _off[0] += 7
        for l in m.uv_layers[0].data: l.uv.x += _off[0]
        m.uv_layers[0].name = 'UV'; obs.append(new_obj('j', m))
    select(obs); bpy.ops.object.join() if len(obs) > 1 else None
    o = bpy.context.view_layer.objects.active; o.name = name; o.data.name = name
    o.data.transform(Matrix.Translation(-Vector(sub))); o.location = loc
    if parent: o.parent = parent
    return o
def empty(name, parent=None, loc=(0, 0, 0)):
    o = new_obj(name, None, parent, loc); o.empty_display_size = .1; return o
def mirror_mesh(me, name):
    m = me.copy(); m.name = name; m.transform(Matrix.Scale(-1, 4, (1, 0, 0))); m.flip_normals(); return m

# ------------------------------------------------------------------ body shell
def cut(bm, f, delete=True, snap=.28):
    lay = bm.verts.layers.float.new('f'); vs = list(bm.verts); P = np.array([v.co for v in vs]); v = f(P); el = np.mean([e.calc_length() for e in bm.edges])
    near = np.abs(v) < snap*el*R*.9
    for _ in range(3):                                   # slide near verts onto the iso line
        Q = P[near]
        if not len(Q): break
        e = 1e-3; g = np.stack([(f(unit(Q+np.eye(3)[k]*e))-f(unit(Q-np.eye(3)[k]*e)))/(2*e) for k in range(3)], -1)
        g -= Q*(g*Q).sum(1, keepdims=True); gg = np.maximum((g*g).sum(1, keepdims=True), .05)
        st = v[near][:, None]*g/gg; ln = np.linalg.norm(st, axis=1, keepdims=True); st *= np.minimum(1, .5*el/np.maximum(ln, 1e-9))
        P[near] = unit(Q-st); v[near] = f(P[near])
    v[near & (np.abs(v) < 2e-3)] = 0
    for a, p in zip(vs, P): a.co = p
    for a, x in zip(vs, v): a[lay] = x
    es = [e for e in bm.edges if e.verts[0][lay]*e.verts[1][lay] < 0]
    A = np.array([e.verts[0].co for e in es]).reshape(-1, 3); B = np.array([e.verts[1].co for e in es]).reshape(-1, 3)
    va = np.array([e.verts[0][lay] for e in es]); lo, hi = np.zeros(len(es)), np.ones(len(es))
    for _ in range(14):
        m = (lo+hi)/2; fm = f(unit(A+(B-A)*m[:, None])) if len(es) else m; s = fm*va > 0; lo = np.where(s, m, lo); hi = np.where(s, hi, m)
    for e, t in zip(es, (lo+hi)/2):
        nv = bmesh.utils.edge_split(e, e.verts[0], float(t))[1]; nv.co = nv.co.normalized(); nv[lay] = 0
    for fc in list(bm.faces):
        z = [x for x in fc.verts if x[lay] == 0]
        if len(z) == 2 and not bm.edges.get(z) and len(fc.verts) > 3: bmesh.utils.face_split(fc, z[0], z[1])
    if delete:
        kill = [fc for fc in bm.faces if sum(x[lay] for x in fc.verts) < 0]
        bmesh.ops.delete(bm, geom=kill, context='FACES')
    bmesh.ops.triangulate(bm, faces=[f_ for f_ in bm.faces if len(f_.verts) > 4])
    bm.verts.layers.float.remove(bm.verts.layers.float['f'])

def ordered(bm, f, n, smooth=2, close=True):
    """boundary loop where |f|~0 (x>0 side), resampled to n evenly spaced sphere points"""
    es = [e for e in bm.edges if e.is_boundary]; P = {v for e in es for v in e.verts}
    vl = list(P); fv = f(np.array([v.co for v in vl])); ok = {v for v, x in zip(vl, fv) if abs(x) < 4e-3 and v.co.x > 0}
    nb = {v: [e.other_vert(v) for e in v.link_edges if e.is_boundary and e.other_vert(v) in ok] for v in ok}
    s = next(iter(ok)); path = [s]; prev = None; cur = s
    while True:
        nx = [q for q in nb[cur] if q is not prev]
        if not nx or nx[0] is s: break
        prev, cur = cur, nx[0]; path.append(cur)
        if len(path) > 5000: break
    P = np.array([v.co for v in path]); return resample(P, n, smooth)
def resample(P, n, smooth=0):
    Q = np.concatenate([P, P[:1]]); L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(Q, axis=0), axis=1))]
    s = np.linspace(0, L[-1], n, endpoint=False); O = np.stack([np.interp(s, L, Q[:, k]) for k in range(3)], -1)
    for _ in range(smooth): O = (np.roll(O, 1, 0)+2*O+np.roll(O, -1, 0))/4
    return O
def ccw(S):
    """orient loop counter-clockwise seen from outside"""
    c = unit(S.mean(0)); return S if (np.cross(S-c, np.roll(S, -1, 0)-c) @ c).sum() > 0 else S[::-1]
def sweep(S, prof, mat, **kw):
    """sweep profile [(t outward metres, h height[, mat])] along closed sphere loop S (ccw)"""
    S = ccw(S); T = unit(np.roll(S, -1, 0)-np.roll(S, 1, 0)); O = unit(np.cross(T, S))     # outward in tangent plane
    P = np.stack([surf(unit(S+O*p[0]/R), p[1]) for p in prof], 1); mats = [p[2] if len(p) > 2 else mat for p in prof]
    return grid(P, mat=lambda i, j: mats[j], cu=True, **kw)
def mirrored(me): return mirror_mesh(me, me.name+'_m')

BODY = []           # meshes joined into `body`
def both(me): BODY.append(me); BODY.append(mirrored(me))

def build_shell():
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1); F0 = [[np.array(v.co) for v in f.verts] for f in bm.faces]; bm.free()
    bm = bmesh.new(); NF_ = 23
    for a, b, c in F0:
        rows = [[bm.verts.new(unit(a*(NF_-i-j)+b*i+c*j)) for j in range(NF_-i+1)] for i in range(NF_+1)]
        for i in range(NF_):
            for j in range(NF_-i):
                bm.faces.new((rows[i][j], rows[i+1][j], rows[i][j+1]))
                if j < NF_-i-1: bm.faces.new((rows[i+1][j], rows[i+1][j+1], rows[i][j+1]))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    for v in bm.verts: v.co = Matrix.Rotation(.31, 3, 'X') @ v.co
    sock = lambda d: dist(d*np.sign(d[:, :1]+1e-9)*[1, 0, 0]+d*[0, 1, 1], ae(*SHOULDER)[None])-.2
    cut(bm, lambda d: VISOR.sd(d)-.022); cut(bm, arch_f); cut(bm, lambda d: SLOT.sd(d)); cut(bm, sock)
    arch, slot = ordered(bm, arch_f, 96, 3), ordered(bm, lambda d: SLOT.sd(d), 60, 0)
    cut(bm, lambda d: d[:, 1]*R, delete=False)
    log('shell tris', sum(len(f.verts)-2 for f in bm.faces))
    # UV: two Lambert equal-area discs (front/back)
    uvl = bm.loops.layers.uv.new('UV')
    for f in bm.faces:
        back = f.calc_center_median().y > 0
        for l in f.loops:
            x, y, z = l.vert.co; s = 1 if back else -1; k = math.sqrt(2/(1+max(s*y, 0)))*R
            l[uvl].uv = (-s*x*k+(2.8 if back else 0), z*k)
    S = np.array([v.co for v in bm.verts]); W = surf(S)
    for v, p in zip(bm.verts, W): v.co = p
    bm.verts.index_update(); me = bpy.data.meshes.new('shell'); bm.to_mesh(me); bm.free()
    me.materials.append(smat('shell')); me.shade_smooth(); me.normals_split_custom_set_from_vertices(nrm(S)); BODY.append(me)
    return arch, slot

def polar(S, ctr, hfun, rings, mat, **kw):
    """fill closed loop S towards sphere dir ctr; h = hfun(s) with s 0 at the edge, 1 centre"""
    S = ccw(S); rows = []
    for k in range(rings+1):
        s = 1-(1-k/rings)**1.0; s = min(s, .985); rows.append(surf(unit(S*(1-s)+ctr*s), hfun(s)))
    P = np.stack(rows, 1); me = grid(P, mat=mat, cu=True, **kw)
    bm = bmesh.new(); bm.from_mesh(me)                   # close the tiny pole
    es = [e for e in bm.edges if e.is_boundary and (e.verts[0].co-Vector(surf(ctr, hfun(1.)))).length < .06]
    if es:
        f = bmesh.ops.contextual_create(bm, geom=es)['faces']
        for q in f: q.smooth = True
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bmesh.ops.triangulate(bm, faces=[q for q in bm.faces if len(q.verts) > 4])
    bm.to_mesh(me); bm.free(); return me

arch, slot = build_shell()

# visor rim (thick raised cream) + black gasket
vs = resample(VISOR.S, 120, 2)
BODY.append(sweep(vs, [(-.018, -.02, 'gasket'), (-.016, .018, 'gasket'), (-.006, .023, 'gasket'), (-.004, .032, 'rim'), (.001, .041, 'rim'), (.010, .046, 'rim'), (.026, .045, 'rim'),
                       (.043, .037, 'rim'), (.055, .022, 'rim'), (.060, .008, 'rim'), (.0615, -.012, 'rim')], 'rim', angle=60))
# visor glass
VC = ae(0, 13)
vh = lambda s: .012+.040*(1-(1-s)**2)
visor_me = polar(resample(VISOR.S, 88, 2), VC, vh, 9, 'visor', name='visor', angle=80)
# wheel arches: painted lip, dark wall and floor
lip = sweep(arch, [(-.012, -.03), (-.014, .006), (-.004, .017), (.010, .016), (.020, .006), (.024, -.008)], 'cream', angle=70); both(lip)
def arch_inner():
    P0 = surf(ccw(arch), -.004); T = unit(np.roll(P0, -1, 0)-np.roll(P0, 1, 0)); Q = P0.copy(); Q[:, 0] = np.minimum(P0[:, 0], ARCH_X)
    c = Q.mean(0); rows = [P0, P0*.5+Q*.5, Q]+[Q*(1-s)+c*s for s in (.33, .66, .97)]
    return scale_uv(grid(np.stack(rows, 1), 'dark', cu=True, angle=40), .4)
both(arch_inner())
both(lathe([(ARCH_X-.02, .16), (ARCH_X+.02, .155), (ARCH_X+.035, .14), (ARCH_X+.035, .105), (ARCH_X+.005, .095), (ARCH_X-.02, .09)], 28, 'steel', origin=(0, 0, HUB[2]-C[2]), uvscale=.6))
# crescent intake slots
both(sweep(slot, [(-.010, -.03), (-.010, .008), (-.002, .018), (.010, .018), (.020, .006), (.023, -.008)], 'red', angle=70))
both(scale_uv(sweep(slot, [(-.075, -.07), (-.04, -.075), (.006, -.07), (.004, .0)], 'dark', angle=30), .5))
both(scale_uv(grid(np.stack([surf(unit(ccw(slot)*(1-s)+unit(slot.mean(0))*s), -.068) for s in (0, .5, .96)], 1), 'dark', cu=True), .4))
# shoulder sockets
sd_ = ae(*SHOULDER); sr, su, sn = basis(sd_); SP = surf(sd_)
both(lathe([(-.03, .262), (.004, .256), (.028, .247), (.043, .232), (.046, .214), (.040, .196), (.024, .186), (.0, .183), (-.05, .178, 'dark'), (-.085, .15, 'dark'), (-.10, .10, 'dark'), (-.10, .01, 'dark')],
           40, 'red', frame=(sr, su, sn), origin=SP, angle=50))
# antenna boot
top = ae(180, 86); tr, tu, tn = basis(top); TP = surf(top)
BODY.append(lathe([(-.01, .085), (.012, .080), (.020, .068), (.022, .055), (.040, .050), (.048, .040), (.050, .028), (.052, .01)], 28, 'steel', frame=(tr, tu, tn), origin=TP, angle=40))

# boost nozzles
NOZ = ae(164, -14); np_ = surf(NOZ); nax = unit(np.array([.05, 1, -.05])); ne1 = unit(np.cross([0, 0, 1.], nax)); ne2 = np.cross(nax, ne1)
NF = (ne1, ne2, nax); base = np_-nax*.10
def squircle(a, w=1.16, h=.80, n=3.4): return (abs(math.cos(a)/w)**n+abs(math.sin(a)/h)**n)**(-1/n)
both(lathe([(.02, .205), (.085, .200), (.105, .188), (.110, .170), (.125, .158), (.165, .155), (.170, .163), (.185, .163), (.190, .155), (.225, .160), (.285, .178), (.300, .176), (.303, .168),
            (.296, .158, 'dark'), (.24, .138, 'dark'), (.18, .125, 'dark'), (.15, .10, 'dark'), (.15, .0005, 'dark')], 36, 'steel', frame=NF, origin=base, angle=32, shape=squircle))
def torus(r, w, y, k=6): return [(y+w*math.sin(a), r+w*math.cos(a)) for a in np.linspace(0, 2*np.pi, k+1)]
both(lathe(torus(.139, .0115, .238), 36, 'glow', frame=NF, origin=base, shape=squircle))
for k in (-1, 0, 1):                                             # turning vanes across the throat
    both(box(base+nax*.215+ne2*k*.056, (.060, .30*(1. if k == 0 else .94), .011), 'steel', .003, frame=NF, segs=1))
er, eu, en = basis(ae(180, -14)); EF = (er, eu, en); EP = surf(ae(180, -14))
def stadium(w, h, k=12): return [(sx*(w-h)+h*math.cos(a+q), h*math.sin(a+q)) for sx, a in ((1, -np.pi/2), (-1, np.pi/2)) for q in np.linspace(0, np.pi, k)]
BODY.append(prism(stadium(.530, .205), -.17, .018, 'dark', .014, 2, frame=EF, origin=EP))
for sx in (-1, 0, 1): BODY.append(box(EP+er*sx*.030+en*.035, (.05, .014, .27), 'steel', .004, frame=EF, segs=1))
BOOST = base+nax*.31
# vent
vr, vu, vn = basis(ae(139, -4)); _q = math.radians(-14); vr, vu = vr*math.cos(_q)+vu*math.sin(_q), vu*math.cos(_q)-vr*math.sin(_q); VP = surf(ae(139, -4)); VF = (vr, vu, vn)
both(scale_uv(prism([(-.095, -.07), (.095, -.07), (.095, .07), (-.095, .07)], -.03, .004, 'dark', 0, frame=VF, origin=VP), .5))
def rrect(w, h, r, k=5): return [(sx*(w-r)+r*math.cos(a+q), sy*(h-r)+r*math.sin(a+q)) for sx, sy, a in ((1, 1, 0), (-1, 1, np.pi/2), (-1, -1, np.pi), (1, -1, 1.5*np.pi)) for q in np.linspace(0, np.pi/2, k)]
fr = [np.array(rrect(.120-o, .092-o, max(.035-o, .008))) for o in (0, .003, .010, .028, .034, .034)]
hh = [-.03, .014, .021, .021, .014, -.01]
both(grid(np.stack([VP+f[:, :1]*vr+f[:, 1:]*vu+h*vn for f, h in zip(fr, hh)], 1), 'steel', cu=True, angle=35))
for k in range(4):
    z = -.049+k*.033; a = math.radians(38); e2 = vu*math.cos(a)+vn*math.sin(a); e3 = np.cross(vr, e2)
    both(box(VP+vu*z+vn*.004, (.007, .176, .034), 'steel', .002, frame=(vr, e2, e3), segs=1))

hero = empty('hero')
body = join(BODY, 'body', hero, C); log('body joined', len(body.data.polygons))
visor = join([visor_me], 'visor', body)

# ------------------------------------------------------------------ eyes
vb = BVHTree.FromPolygons([v.co for v in visor.data.vertices], [p.vertices[:] for p in visor.data.polygons])
EYE_W, EYE_H = .30, .53
def eye(name, az, el=14.2):
    r, u, n = basis(ae(az, el)); r = unit(r-0*n); nu, nv = 9, 15; V = []; loc = None
    c = np.array(vb.ray_cast(Vector((0, 0, 0)), Vector(ae(az, el)))[0])
    P = np.zeros((nu, nv, 3))
    for i in range(nu):
        for j in range(nv):
            p = c+r*(i/(nu-1)-.5)*EYE_W+u*(j/(nv-1)-.5)*EYE_H; d = Vector(p).normalized()
            q, nn, _, _ = vb.ray_cast(Vector((0, 0, 0)), d)
            q = np.array(q) if q is not None else surf(np.array(d), .012)
            P[i, j] = q+np.array(d)*.010
    c = P[nu//2, nv//2].copy()
    me = grid(P-c, 'eye', uv=lambda a, b: (a/(nu-1), b/(nv-1)), name=name, angle=80); o = new_obj(name, me, body, c); return o
eyeL, eyeR = eye('eyeL', 18.5), eye('eyeR', -18.5)

# ------------------------------------------------------------------ beak
def beak():
    nu, nv = 25, 11; U = np.linspace(-1, 1, nu); W, zc = .335, -.075
    ztop = lambda u: zc+.150*(np.cos(np.pi*np.abs(u)**1.05)+1)/2
    zbot = lambda u: zc-.375*(1-np.abs(u)**1.12)
    zk = np.array([-.455, -.36, -.25, -.12, 0, .06, .085]); yk = np.array([1.015, 1.088, 1.118, 1.10, 1.045, 1.010, .990])
    edge = .948
    def pt(u, s, w=W, zb=zbot, ky=1., dy=0):
        z = ztop(u)*(1-s)+zb(u)*s; zr = ztop(0)*(1-s)+zb(0)*s
        f = (1-abs(u))**.97; y = edge*(1-f)+(np.interp(zr, zk, yk)*ky+dy)*f
        return np.array([u*w, -y, z])
    P = np.array([[pt(u, s) for s in np.linspace(0, 1, nv)] for u in U])
    # roll the lower edge round and run a dark underside back into the body
    lo = P[:, -1]; e1 = lo+[0, .010, -.006]; e2 = lo+[0, .028, .0]; e3 = lo.copy(); e3[:, 1] = lo[:, 1]*.55-.36; e3[:, 2] = lo[:, 2]*.45-.05
    hi = P[:, 0]; h1 = hi+[0, .012, -.004]; h2 = hi+[0, .09, -.03]
    P = np.concatenate([h2[:, None], h1[:, None], P, e1[:, None], e2[:, None], e3[:, None]], 1)
    me = grid(P, mat=lambda i, j: 'red' if j < nv+2 else 'mouth', name='beakTop', angle=28)
    # crisp but bevelled ridge
    bm = bmesh.new(); bm.from_mesh(me); es = [e for e in bm.edges if all(abs(v.co.x) < 1e-5 for v in e.verts) and all(v.co.y < -.9 for v in e.verts)]
    bmesh.ops.bevel(bm, geom=es, offset=.007, segments=2, profile=.5, affect='EDGES'); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(me); bm.free(); finish(me, 28); wn(me)
    smart_uv(me)
    w2 = W*.86; zb2 = lambda u: zc-.03-.395*(1-np.abs(u)**1.25)
    Q = np.array([[pt(u, s, w2, zb2, .955) for s in np.linspace(.45, 1, 7)] for u in U])
    lo = Q[:, -1]; b1 = lo+[0, .012, -.006]; b2 = lo.copy(); b2[:, 1] = lo[:, 1]*.7-.2; b2[:, 2] += .03
    lid = Q[:, 0].copy(); lid[:, 1] = -.80
    Q = np.concatenate([lid[:, None], Q, b1[:, None], b2[:, None]], 1)
    m2 = grid(Q, mat=lambda i, j: 'mouth' if j < 1 else 'red2', name='beakBottom', angle=28)
    bm = bmesh.new(); bm.from_mesh(m2); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(m2); bm.free(); finish(m2, 28); smart_uv(m2)
    ht, hb = (0, -.90, .02), (0, -.82, -.16)
    return join([me], 'beakTop', body, ht, ht), join([m2], 'beakBottom', body, hb, hb)
beakT, beakB = beak()

# ------------------------------------------------------------------ antenna chain
def antenna():
    NS, RIB = 4, 5; Lseg = .108; K = 40; tot = NS*Lseg
    s = np.linspace(0, tot, NS*K+1); ang = np.radians(-2+86*(s/tot)**1.25); ds = s[1]
    y = np.r_[0, np.cumsum(np.sin((ang[1:]+ang[:-1])/2))*ds]; z = np.r_[0, np.cumsum(np.cos((ang[1:]+ang[:-1])/2))*ds]
    path = np.stack([0*s, y, z], -1)+TP+tn*.045; obs = []; par = body; pp = np.zeros(3)
    for k in range(NS):
        i0 = k*K; idx = np.arange(max(i0-4, 0), i0+K+1, 2); c = path[idx]; piv = path[i0]
        t = np.stack([0*idx, np.sin(ang[idx]), np.cos(ang[idx])], -1); n = np.stack([0*idx, np.cos(ang[idx]), -np.sin(ang[idx])], -1)
        ph = (idx-i0)/K*RIB; tp = 1-.16*(s[idx]/tot); rad = (.0195+.0105*np.clip(np.sin(ph*2*np.pi)*1.6+.35, 0, 1))*tp
        if k: rad[:2] *= .8
        a = np.linspace(0, 2*np.pi, 14, endpoint=False)
        P = np.array([[c[i]+(np.array([1., 0, 0])*math.cos(q)+n[i]*math.sin(q))*rad[i] for i in range(len(idx))] for q in a])
        ms = [grid(P, 'rubber', cu=True, angle=50, flip=False)]
        if k == NS-1:
            e = path[-1]; tt, nn = t[-1], n[-1]
            ms.append(lathe([(-.022, .02), (-.02, .032), (0, .036), (.012, .05), (.03, .054), (.036, .048), (.038, .02)], 20, 'copper', frame=(np.array([1., 0, 0]), nn, tt) if np.cross([1., 0, 0], nn)@tt > 0 else (nn, np.array([1., 0, 0]), tt), origin=e, angle=35))
        o = join(ms, f'ant{k}', par, piv-pp, piv); obs.append(o); par, pp = o, piv
    e = path[-1]; tt = np.array([0, math.sin(ang[-1]), math.cos(ang[-1])]); r = .108; bc = e+tt*(r+.012)
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=28, v_segments=18, radius=r, calc_uvs=True); me = bpy.data.meshes.new('bulb'); bm.to_mesh(me); bm.free()
    me.materials.append(smat('bulb')); me.shade_smooth(); b = new_obj('bulb', me, par, e-pp); me.transform(Matrix.Translation(Vector(bc-e))); obs.append(b)
    return obs
ANT = antenna()

# ------------------------------------------------------------------ arms
def arm():
    ax = unit(np.array([1, .17, .11])); pitch = math.radians(38)
    up0 = unit(np.array([0, 0, 1.])-ax*ax[2]); fw = np.cross(up0, ax)               # fw ~ +Y/-Y horizontal
    ch = up0*math.cos(pitch)+fw*math.sin(pitch) if fw[1] > 0 else up0*math.cos(pitch)-fw*math.sin(pitch)     # chord: upper edge leans back
    th = np.cross(ax, ch); F = (ch, th, ax); o = np.zeros(3); ms = []
    # ball + link
    ms.append(lathe([(-.112*math.cos(a), .112*math.sin(a)) for a in np.linspace(.0, math.pi*.93, 15)], 28, 'steel', frame=F, origin=o, angle=60))
    ms.append(lathe([(.085, .06), (.095, .078), (.112, .080), (.118, .068), (.225, .066), (.232, .076), (.262, .076), (.268, .06), (.30, .06)], 24, 'steel', frame=F, origin=o, angle=32))
    # elbow pin (big screw head front and back)
    for s in (1, -1):
        f2 = (ch, ax*-s, th*s) if np.cross(ch, ax*-s)@(th*s) > 0 else (ax*-s, ch, th*s)
        ms.append(lathe([(.03, .046), (.074, .046), (.080, .041), (.080, .024), (.074, .021), (.074, .001)], 18, 'copper', frame=f2, origin=ax*.172, angle=32))
    # flipper
    n = 20; m = 22; t = np.linspace(0, 1, n); L0, L1 = .235, .955
    wid = np.interp(t, [0, .06, .2, .42, .6, .78, .9, .97, 1], [.112, .138, .176, .190, .170, .120, .070, .028, .003]); thk = np.interp(t, [0, .06, .25, .5, .75, .92, 1], [.078, .088, .092, .078, .050, .024, .003])
    for q in (wid, thk):
        for _ in range(2): q[1:-1] = (q[:-2]+2*q[1:-1]+q[2:])/4
    P = np.zeros((m, n, 3)); a = np.linspace(0, 2*np.pi, m, endpoint=False)
    for i, q in enumerate(a):
        cx, cy = math.cos(q), math.sin(q)
        px, py = cx, np.sign(cy)*abs(cy)**1.45               # soft lens with a visible facet line
        bend = -.085*t**2
        P[i] = (ax*(L0+(L1-L0)*t)[:, None]) + ch*(px*wid+bend+.02*np.sin(t*np.pi))[:, None] + th*(py*thk)[:, None]
    cuff = [ax*(L0+dx)+P[:, 0]*0+(P[:, 0]-ax*L0)*k for dx, k in ((.05, .60), (.02, .72), (-.004, .82), (-.010, .92))]
    P = np.concatenate([np.stack(cuff, 1), P], 1)
    ms.append(grid(P, mat=lambda i, j: 'dark' if j < 2 else 'flipper', cu=True, angle=45))
    # small under-fairing like the reference
    ms.append(prism([(-.045, -.03), (.045, -.03), (.03, .03), (-.03, .03)], .0, .16, 'steel', .008, frame=(ch, th, ax) , origin=ax*.27-ch*.10))
    return ms, ax
arm_ms, ARM_AX = arm(); ARM_P = SP+sn*.012
armL = join(arm_ms, 'armL', body, ARM_P)
armR = new_obj('armR', mirror_mesh(armL.data, 'armR'), body, ARM_P*[-1, 1, 1])

# ------------------------------------------------------------------ treads
BT, LUG_H = .038, .074
def hull(n=160):
    """tangent hull of the three circles, starts at the bottom centre; ground run goes towards +Y (backwards)"""
    pts = []; order = [circ[1], circ[0], circ[2]]                                    # rear bottom -> top -> front bottom (Blender +Y is back)
    for k in range(3):
        a, b = order[k], order[(k+1) % 3]; p = order[k-1]
        def out(c0, c1):
            d = np.array(c1[:2])-np.array(c0[:2]); D = np.linalg.norm(d); u = d/D; nrm_ = np.array([u[1], -u[0]]); s = (c0[2]-c1[2])/D
            return nrm_*math.sqrt(1-s*s)+u*s
        n0, n1 = out(p, a), out(a, b); a0, a1 = math.atan2(n0[1], n0[0]), math.atan2(n1[1], n1[0])
        while a1 < a0: a1 += 2*math.pi
        for q in np.linspace(a0, a1, 40): pts.append((a[0]+a[2]*math.cos(q), a[1]+a[2]*math.sin(q)))
    P = np.array(pts); st = np.array([[0, P[0][1]]]); P = np.concatenate([st, P, st]); L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    s = np.linspace(0, L[-1], n+1); return np.stack([np.interp(s, L, P[:, 0]), np.interp(s, L, P[:, 1])], -1), L[-1]
LOOP, LLEN = hull(96); NLUG = 22; PITCH = LLEN/NLUG
gz = HUB[2]+LOOP[:, 1].min()-LUG_H
log('belt length', LLEN, 'ground error', gz); HUB[2] -= gz
def belt():
    P = LOOP[:-1]; n = len(P); T = unit(np.roll(P, -1, 0)-np.roll(P, 1, 0)); N = np.stack([T[:, 1], -T[:, 0]], -1)
    w, h, r = .240, BT/2, .012
    sec = [(-w, -h+r*.3), (-w, h-r*.6), (-w+r, h), (-.075, h), (.075, h), (w-r, h), (w, h-r*.6), (w, -h+r*.3), (w-r, -h), (.03, -h), (.022, -h-.016), (-.022, -h-.016), (-.03, -h), (-w+r, -h)]
    Q = np.array([[(x, *(P[i]+N[i]*o)) for x, o in sec] for i in range(n)]); 
    lv = np.r_[0, np.cumsum(np.linalg.norm(np.diff(np.array(sec+sec[:1]), axis=0), axis=1))]; lv /= lv[-1]
    return grid(Q, 'belt', cu=True, cv=True, flip=True, uv=lambda a, b: (a/n, lv[b]), name='belt', angle=50)
def lugmesh():
    ms = []
    for s in (-1, 1):
        x0, x1 = (-.268, -.006) if s < 0 else (.006, .268); L = PITCH*.80; oy = s*PITCH*.25
        # shingled plank: thicker at the leading edge
        sec = [(-L/2+.006, .004), (L/2-.004, .004), (L/2, LUG_H*.74), (L/2-.012, LUG_H*.84), (-L/2+.022, LUG_H), (-L/2, LUG_H*.94)]
        m = prism(sec, x0, x1, 'lug', .008, 1, frame=(np.array([0, -1., 0]), np.array([0, 0, 1.]), np.array([-1., 0, 0])))
        m.transform(Matrix.Translation((0, oy, 0))); ms.append(m)
        ms.append(prism([(-L*.30, -.014), (L*.30, -.014), (L*.30, .040), (-L*.30, .040)], *sorted((s*.236, s*.264)), 'lug', 0, 1))
        ms[-1].transform(Matrix.Translation((0, oy, 0)))
    return ms
def wheel():
    """detail on both outer faces is not affordable: outer (+x) face detailed, inner simple; the right tread uses a mirrored copy"""
    ms = []; r = .1095*TS
    prof = [(.050, .03), (.050, r*.93), (.056, r), (.094, r), (.099, r*.92), (.150, r*.92), (.155, r), (.188, r), (.196, r*.94), (.198, r*.80), (.180, r*.74), (.176, r*.50), (.198, r*.44), (.214, r*.38), (.217, r*.31), (.217, .0005)]
    ms.append(lathe(prof, 28, 'copper', angle=28))
    for k in range(5):
        q = k*2*math.pi/5; y, z = r*.625*math.cos(q), r*.625*math.sin(q)
        ms.append(lathe([(.176, .012), (.188, .0115), (.189, .0005)], 6, 'steel', origin=(0, y, z), angle=25))
    ms.append(lathe([(.21, .024), (.227, .0225), (.229, .0005)], 6, 'steel', angle=25))
    ms.append(scale_uv(lathe([(-.196, .0005), (-.196, r*.35), (-.180, r*.45), (-.180, r*.78), (-.196, r*.84), (-.190, r), (-.056, r), (-.050, r*.9), (-.050, .03)], 20, 'copper', angle=28), .6))
    ms.append(scale_uv(lathe([(-.05, .035), (.05, .035)], 10, 'steel'), .5))
    return ms
WH = [(0.0, .255*TS)]+[(y*TS, -.262*TS) for y in (-.375, 0, .375)]
def frame():
    ms = []
    zt, zb = .115, -.128
    poly = [(-.058, zt+.022), (.058, zt+.022), (.088, zt-.01), (.165, -.035), (.225, -.088), (.385, -.108), (.412, -.122), (.412, -.139), (-.412, -.139), (-.412, -.122), (-.385, -.108), (-.225, -.088), (-.165, -.035), (-.088, zt-.01)]; poly = [(a*TS, b*TS) for a, b in poly]
    for s in (1, -1): ms.append(prism(poly, *sorted((s*.158, s*.190)), 'plate' if s > 0 else 'dark', .007, 2))
    for y, z in ((0, .098), (-.115, -.035), (.115, -.035), (-.30, -.112+-.0), (.30, -.112)):
        y, z = y*TS, z*TS
        ms.append(lathe([(.188, .020), (.199, .0195), (.202, .015), (.202, .0005)], 6, 'steel', origin=(0, y, z), angle=25))
        ms.append(scale_uv(lathe([(-.17, .016), (.17, .016)], 10, 'steel', origin=(0, y, z)), .5))
    # inset panel ridge on the plate
    ip = [(-.045, .055), (.045, .055), (.13, -.098), (-.13, -.098)]; ip = [(a*TS, b*TS) for a, b in ip]
    ms.append(prism(ip, .186, .197, 'plate', .005, 2)); ms.append(lathe([(.195, .034), (.206, .033), (.210, .027), (.210, .016), (.204, .013), (.204, .0005)], 20, 'steel', origin=(0, 0, -.045), angle=30))
    # core: dark triangular spine holding the axles + ribbed hub boot towards the body
    core = [(-.05, .30), (.05, .30), (.42, -.24), (.40, -.29), (-.40, -.29), (-.42, -.24)]; core = [(a*TS, b*TS) for a, b in core]
    ms.append(scale_uv(prism(core, -.040, .040, 'dark', .008, 1), .6))
    bx = HUB[0]-ARCH_X
    ms.append(lathe([(-bx-.02, .085), (-bx+.03, .088), (-bx+.045, .070), (-bx+.06, .086), (-bx+.075, .086), (-bx+.09, .070), (-bx+.105, .084), (-bx+.12, .084), (-bx+.135, .064), (-.03, .060)], 22, 'dark', uvscale=.7, angle=40))
    return ms
FRAME, WHEEL, LUGM = frame(), wheel(), lugmesh()
treadL = empty('treadL', hero, HUB); treadR = empty('treadR', hero, HUB*[-1, 1, 1])
tl_frame = join(FRAME, 'treadL_frame', treadL)
wl0 = join(WHEEL, 'treadL_wheel0', treadL, (0, *WH[0]))
wheelsL = [wl0]+[new_obj(f'treadL_wheel{k}', wl0.data, treadL, (0, *WH[k])) for k in (1, 2, 3)]
tl_belt = new_obj('treadL_belt', belt(), treadL)
new_obj('treadR_frame', mirror_mesh(tl_frame.data, 'treadR_frame'), treadR)
wr_me = mirror_mesh(wl0.data, 'treadR_wheel')
for k in range(4): new_obj(f'treadR_wheel{k}', wr_me, treadR, (0, *WH[k]))
new_obj('treadR_belt', tl_belt.data, treadR)
lug = join(LUGM, 'lug')

# ------------------------------------------------------------------ scarf collar + knot
def scarf_knot():
    ms = []; n = 52; key = spline([(-103, 57), (-122, 59), (-150, 56), (-172, 52), (-188, 52), (-210, 56), (-238, 59), (-257, 57)], n=30)
    L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(key, axis=0), axis=1))]; s = np.linspace(0, L[-1], n); S = unit(np.stack([np.interp(s, L, key[:, k]) for k in range(3)], -1))
    T = unit(np.gradient(S, axis=0)); O = unit(np.cross(S, T)); m = 20; P = np.zeros((n, m, 3)); u = s/L[-1]
    pin = 1-.42*np.exp(-((u-.5)/.075)**2)-.45*np.exp(-(u/.05)**2)-.45*np.exp(-((1-u)/.05)**2)
    for j in range(m):
        q = 2*math.pi*j/m; cx, cy = math.cos(q), math.sin(q); cx = np.sign(cx)*abs(cx)**.8; cy = np.sign(cy)*abs(cy)**.8
        fold = .017*np.sin(cx*7.5+u*5+np.sin(u*17)*.5)*(cy > 0)*abs(cy)**.5
        w = (.092+.003*np.sin(u*29))*pin; h = .044+.012*(1-pin)
        dive = -.075*(np.exp(-(u/.035)**2)+np.exp(-((1-u)/.035)**2))
        tw = .010*np.sin(u*17+cx*2)
        P[:, j] = surf(unit(S+O*((cx*w+tw*.5)/R)[:, None]), .026+dive+cy*h+fold)
    uvf = lambda a, b: (.04+.5*abs(((s[a % n]*R*1.2+.25) % 2)-1), (.06+.88*b/m))
    ms.append(grid(P, 'scarf', cv=True, flip=False, angle=80, uv=uvf))
    # knot: pleated wrap over the centre, plus the root of the two tails
    kd = ae(180, 52); r, up, nn = basis(kd); K0 = surf(kd, .062); nu, nv = 30, 15; P = np.zeros((nu, nv, 3))
    for i in range(nu):
        a = 2*math.pi*i/nu
        for j in range(nv):
            b = -math.pi/2+math.pi*j/(nv-1); cb, sb = math.cos(b), math.sin(b)
            ple = 1+.075*math.sin(5*a+2.2*sb)*cb+.05*math.sin(3*sb*3+a)
            x = sb*.088; yy = math.cos(a)*cb**.55*.112*ple; zz = math.sin(a)*cb**.55*.082*ple
            P[i, j] = K0+r*(x+yy*.22)+up*yy+nn*zz
    ms.append(grid(P, 'scarf', cu=True, angle=80, uv=lambda a, b: (.06+.35*a/nu, .1+.35*b/(nv-1))))
    for sx, tilt in ((-1, .50), (1, .28)):
        nu, nv = 10, 16; P = np.zeros((nu, nv, 3))
        for i in range(nu):
            t = i/(nu-1); c = K0+r*sx*(.018+.085*t*math.sin(tilt)*1.6)+up*(-.05-.13*t)+nn*(.012+.085*t+.03*math.sin(t*3)); w = .034+.046*t**.8; h = .024-.010*t
            for j in range(nv):
                q = 2*math.pi*j/nv; P[i, j] = c+r*math.cos(q)*w+(nn*.8+up*.6)*(math.sin(q)*h+.012*math.sin(3*q+sx+t*2)*t+.012*math.cos(math.cos(q)*6)*t)
        ms.append(grid(P, 'scarf', cv=True, cap1=False, angle=80, uv=lambda a, b, nu=nu, nv=nv: (.10+.20*a/nu, .1+.35*b/nv)))
        # close the tail root end softly
        end = P[-1]; c = end.mean(0); ring = np.stack([end, c+(end-c)*.5, c+(end-c)*.02], 1)
        ms.append(grid(ring, 'scarf', cu=True, angle=80, uv=lambda a, b, nv=nv: (.30+.05*b, .1+.35*a/nv)))
    piv = surf(kd); o = join(ms, 'scarfKnot', body, piv, piv)
    bm = bmesh.new(); bm.from_mesh(o.data); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(o.data); bm.free(); o.data.shade_smooth()
    for l in o.data.uv_layers[0].data: l.uv.x %= 7
    empty('scarfAnchor', body, K0+nn*.07-up*.10); return o
scarf = scarf_knot()
empty('boostL', body, BOOST); empty('boostR', body, BOOST*[-1, 1, 1])

# ------------------------------------------------------------------ belt json (glTF tread-local space: y up, z forward)
os.makedirs(ROOT+'/public/models', exist_ok=True); os.makedirs(ROOT+'/public/textures', exist_ok=True)
_T = unit(np.roll(LOOP[:-1], -1, 0)-np.roll(LOOP[:-1], 1, 0)); _rl = lambda A: [[round(float(z), 5), round(float(-y), 5)] for y, z in A]
json.dump(dict(space="glTF tread-local (origin = node treadL/treadR): [y up, z forward]. Same loop for both treads. Closed; point i sits at arc length i/len(points)*arcLength and at belt UV.x = i/len(points).",
     direction="Increasing s runs backwards (-z) along the ground, so driving forward = increasing s offset.",
     lugFrame="Lug node local axes: +X across the belt, +Y = outward normal, +Z = tangent (increasing s). Its origin sits on the belt centre-line. Instance lugCount lugs at s = i*lugPitch + offset.",
     arcLength=round(LLEN, 5), beltThickness=BT, lugCount=NLUG, lugPitch=round(PITCH, 5), lugHeight=LUG_H, wheelRadius=round(.1095*TS, 4),
     points=_rl(LOOP[:-1]), tangents=_rl(_T), normals=_rl(np.stack([_T[:, 1], -_T[:, 0]], -1))), open(ROOT+'/public/models/hero_belt.json', 'w'))

def tris(o): return sum(len(p.vertices)-2 for p in o.data.polygons) if o.type == 'MESH' else 0
tot = 0
for o in bpy.data.objects:
    if o.type == 'MESH': log(f'{o.name:16s} {tris(o):6d}'); tot += tris(o)
log('TOTAL tris', tot)

exec(compile(open(os.path.join(os.path.dirname(__file__), 'hero_bake.py')).read(), 'hero_bake.py', 'exec'))
