# part 2 of hero.py (exec'd in its namespace): source materials, tiling textures, baking, export
# ------------------------------------------------------------------ design masks (equirect, float)
MW, MH = (4096, 2048)
def float_image(name, arr):
    h, w = arr.shape[:2]; im = bpy.data.images.new(name, w, h, alpha=True, float_buffer=True, is_data=True)
    a = np.ones((h, w, 4), np.float32); a[..., :arr.shape[2]] = arr; im.pixels.foreach_set(a.ravel()); im.update(); im.pack(); return im
def masks():
    import hashlib
    key = hashlib.md5(repr([VISOR.S.sum(), SLOT.S.sum(), RED.S.sum(), PETAL.S.sum(), TAIL.S.sum(), RIV.sum(), sum(s.sum() for s in SEAM_S), ARCH_R, MW, 'v5', repr(circ), open(os.path.join(os.path.dirname(__file__), 'hero.py')).read().split('def stencil_sd')[1].split('# ----')[0]]).encode()).hexdigest()[:10]
    fn = f'{BAKEDIR}/masks_{key}.npz'
    if os.path.exists(fn): z = np.load(fn); return z['a'], z['b']
    u = ((np.arange(MW)+.5)/MW-.5)*360; v = ((np.arange(MH)+.5)/MH-.5)*180
    A, E = np.meshgrid(u, v); D = ae(A, E).reshape(-1, 3); H = D.copy(); H[:, 0] = np.abs(H[:, 0])
    red, pet, tail = RED.sd(H), PETAL.sd(H), TAIL.sd(H)
    sock = dist(H, ae(*SHOULDER)[None])
    r = np.minimum(np.maximum(red, -pet), tail)
    seam = np.min([dist(H if m else D, s) for s, (p, m) in zip(SEAM_S, SEAMS)], 0)
    seam = np.where(red < -.004, np.where(pet < 0, 9, seam), seam)*1. if False else seam
    seam = np.where((pet < -.006) , np.minimum(np.abs(pet), 9), seam)            # keep the white wedge clean
    seam = np.minimum.reduce([seam, np.abs(red), np.abs(tail), np.where(red < .01, np.abs(pet), 9)])
    riv = dist(H, RIV)
    near = np.minimum.reduce([np.abs(arch_f(H)), np.abs(sock-.25), np.maximum(SLOT.sd(H), 0), np.maximum(VISOR.sd(H)-.06, .0)+.012])
    st = stencil_sd(D)
    a = np.stack([r, seam, riv], -1).reshape(MH, MW, 3).astype(np.float32); b = np.stack([st, near, sock], -1).reshape(MH, MW, 3).astype(np.float32)
    np.savez(fn, a=a, b=b); return a, b
_a, _b = masks(); IMG_A, IMG_B = float_image('maskA', _a), float_image('maskB', _b); log('masks')

# ------------------------------------------------------------------ node helper
_imgs = {}
def load(path, cs='sRGB'):
    k = (path, cs)
    if k not in _imgs:
        im = bpy.data.images.load(os.path.join(RAW, path), check_existing=False); im.colorspace_settings.name = cs; _imgs[k] = im
    return _imgs[k]
class NB:
    def __init__(s, mat): mat.use_nodes = True; s.t = mat.node_tree; s.t.nodes.clear(); s.co = None
    def n(s, ty, ins=None, **kw):
        x = s.t.nodes.new(ty)
        for k, v in kw.items(): setattr(x, k, v)
        for k, v in (ins or {}).items(): s.link(x.inputs[k], v)
        return x
    def link(s, sock, v):
        if v is None: return
        if isinstance(v, bpy.types.NodeSocket): s.t.links.new(v, sock)
        elif isinstance(v, (tuple, list)): sock.default_value = tuple(v)+(1,)*(len(sock.default_value)-len(v))
        else:
            try: sock.default_value = v
            except TypeError: sock.default_value = (v,)*len(sock.default_value)
    def m(s, op, a, b=None, c=None, clamp=False):
        x = s.n('ShaderNodeMath', operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b, c)): s.link(x.inputs[i], v)
        return x.outputs[0]
    def add(s, *v):
        r = v[0]
        for q in v[1:]: r = s.m('ADD', r, q)
        return r
    def mul(s, *v):
        r = v[0]
        for q in v[1:]: r = s.m('MULTIPLY', r, q)
        return r
    def mx(s, a, b): return s.m('MAXIMUM', a, b)
    def ss(s, e0, e1, x, lo=0., hi=1.):
        """smoothstep that also accepts e0 > e1"""
        if e0 > e1: e0, e1, lo, hi = e1, e0, hi, lo
        q = s.n('ShaderNodeMapRange', {'Value': x, 'From Min': e0, 'From Max': e1, 'To Min': lo, 'To Max': hi}, interpolation_type='SMOOTHSTEP'); return q.outputs[0]
    def mix(s, f, a, b, mode='MIX'):
        x = s.n('ShaderNodeMix', data_type='RGBA', blend_type=mode); s.link(x.inputs[0], f); s.link(x.inputs[6], a); s.link(x.inputs[7], b); return x.outputs[2]
    def obj(s):
        if s.co is None: s.co = s.n('ShaderNodeTexCoord').outputs['Object']
        return s.co
    def scaled(s, sc, off=(0, 0, 0), rot=(0, 0, 0)):
        return s.n('ShaderNodeMapping', {'Vector': s.obj(), 'Scale': sc if isinstance(sc, tuple) else (sc,)*3, 'Location': off, 'Rotation': rot}).outputs[0]
    def tex(s, path, sc, cs='Non-Color', off=(0, 0, 0), rot=(0, 0, 0)):
        x = s.n('ShaderNodeTexImage', {'Vector': s.scaled(sc, off, rot)}, projection='BOX', projection_blend=.25); x.image = load(path, cs); return x.outputs[0]
    def noise(s, sc, detail=6, rough=.6, off=(0, 0, 0), dist=0.):
        return s.n('ShaderNodeTexNoise', {'Vector': s.scaled(sc, off), 'Scale': 1., 'Detail': detail, 'Roughness': rough, 'Distortion': dist}).outputs[0]
    def sep(s, c): return s.n('ShaderNodeSeparateColor', {'Color': c}).outputs
    def xyz(s): return s.n('ShaderNodeSeparateXYZ', {'Vector': s.obj()}).outputs
    def edge(s, r=.010, k=1.):
        """convex/concave edge mask from the bevel node"""
        b = s.n('ShaderNodeBevel', {'Radius': r}, samples=10).outputs[0]; g = s.n('ShaderNodeNewGeometry').outputs['Normal']
        d = s.n('ShaderNodeVectorMath', {0: b, 1: g}, operation='DOT_PRODUCT').outputs['Value']; return s.ss(.004, .12, s.m('SUBTRACT', 1., d), 0, k)
    def ao(s, d=.12, inside=False):
        return s.n('ShaderNodeAmbientOcclusion', {'Distance': d}, samples=12, inside=inside).outputs['AO']
    def bump(s, h, k=1., normal=None): return s.n('ShaderNodeBump', {'Height': h, 'Distance': 1., 'Strength': k, 'Normal': normal}).outputs[0]
    def equirect(s, im):
        x = s.n('ShaderNodeTexImage', {'Vector': s.eq()}); x.image = im; x.interpolation = 'Cubic' if False else 'Linear'; x.extension = 'REPEAT'; return s.sep(x.outputs[0])
    def eq(s):
        if hasattr(s, '_eq'): return s._eq
        v = s.n('ShaderNodeVectorMath', {0: s.obj(), 1: tuple(AX)}, operation='DIVIDE').outputs[0]; v = s.n('ShaderNodeVectorMath', {0: v}, operation='NORMALIZE').outputs[0]
        x, y, z = s.n('ShaderNodeSeparateXYZ', {'Vector': v}).outputs
        U = s.add(s.m('DIVIDE', s.m('ARCTAN2', x, s.mul(y, -1.)), 2*math.pi), .5); V = s.add(s.m('DIVIDE', s.m('ARCSINE', z), math.pi), .5)
        s._eq = s.n('ShaderNodeCombineXYZ', {'X': U, 'Y': V}).outputs[0]; return s._eq
OUT = {}
def done(nb, key, color, rough, metal, normal=None, ao_dist=.35):
    OUT[key] = dict(nb=nb, color=color, rough=rough, metal=metal, normal=normal, ao=ao_dist)

CREAM = (.80, .725, .60); REDOR = (.64, .027, .006); PRIMER = (.40, .33, .27)
def rust_col(nb, sc=2.2):
    a = nb.tex('ph_rust_coarse_01/Diffuse.jpg', sc, 'sRGB'); b = nb.tex('Rust004/Rust004_2K-JPG_Color.jpg', sc*.9, 'sRGB')
    return nb.mix(1., nb.mix(nb.ss(.4, .6, nb.noise(7.)), a, b), (1.75, 1.02, .60), 'MULTIPLY')
def paint(nb, key, base, wear, height=0., dark=None, metalmask=None, rough0=.17, edgewear=.30, scale=1., grime=.55, speck=0.):
    """enamel on primer on steel.  wear: 0..1 field; height: metres"""
    real = nb.sep(nb.tex('PaintedMetal004/PaintedMetal004_2K-JPG_Opacity.jpg', 1.25*scale, rot=(.4, .2, .7)))[0]
    n1 = nb.noise(17.*scale, 9, .66, dist=.25); n2 = nb.noise(55.*scale, 6, .6, (3, 1, 7)); big = nb.noise(2.6*scale, 3, .5, (9, 2, 4))
    field = nb.add(nb.mul(n1, .62), nb.mul(n2, .20), nb.mul(real, .16), nb.mul(big, .22))
    if edgewear: wear = nb.add(wear, nb.mul(nb.edge(.007, 1.), edgewear))
    f = nb.add(field, wear)
    prim = nb.ss(.930, .945, f); rust = nb.ss(.962, .982, f)
    # tiny rust pits
    sp = nb.sep(nb.tex('ph_rusty_metal_02/Diffuse.jpg', 1.05*scale, 'Non-Color')); sat = nb.m('SUBTRACT', sp[0], sp[2])
    pit = nb.mul(nb.ss(.34, .46, nb.add(sat, nb.mul(nb.m('SUBTRACT', wear, .10), .55), -.12)), nb.ss(.50, .62, nb.add(n1, nb.mul(big, .3), nb.mul(wear, .25), -.08)), speck) if speck else 0.
    rust = nb.mx(rust, pit) if speck else rust
    scr = nb.sep(nb.tex('Scratches002/Scratches002_2K-JPG_Opacity.jpg', 1.5*scale))[0]; scr2 = nb.sep(nb.tex('Scratches004/Scratches004_2K-JPG_Opacity.jpg', 1.1*scale))[0]
    aoN = nb.ao(.07); dirt = nb.mul(nb.ss(.95, .30, aoN), grime)
    var = nb.ss(.25, .75, nb.noise(3.2, 4, .5, (5, 5, 5)), .93, 1.04)
    c = nb.mix(1., base, nb.n('ShaderNodeCombineColor', {0: var, 1: var, 2: var}).outputs[0], 'MULTIPLY')
    c = nb.mix(nb.mul(nb.ss(.35, .9, scr), .16), c, (.75, .68, .60))
    stain = nb.mul(nb.ss(.52, .78, nb.noise((14., 14., 2.2), 5, .55)), nb.ss(.10, .55, wear), .38)
    c = nb.mix(stain, c, (.36, .19, .09))
    c = nb.mix(dirt, c, (.115, .070, .045))
    c = nb.mix(prim, c, PRIMER); rc = rust_col(nb); c = nb.mix(rust, c, rc)
    if dark is not None: c = nb.mix(dark, c, (.022, .016, .013))
    ro = nb.add(rough0, nb.mul(nb.ss(.3, .7, nb.noise(6., 5, .6)), .05), nb.mul(scr, .12), nb.mul(scr2, .05), nb.mul(dirt, .35), nb.mul(stain, .5))
    ro = nb.mix(prim, ro, .55); ro = nb.mix(rust, ro, .82); me = nb.mul(rust, 0.12)
    if metalmask is not None:
        c = nb.mix(metalmask, c, nb.mix(nb.ss(.35, .75, n1), (.40, .36, .32), (.17, .13, .10))); ro = nb.mix(metalmask, ro, .38); me = nb.m('MAXIMUM', me, metalmask)
    h = nb.add(nb.mul(prim, -.0007), nb.mul(rust, -.0006), nb.mul(rust, n2, .0012), nb.mul(scr, -.00010), height)
    done(nb, key, c, ro, me, nb.bump(h))

# --- body shell with the painted design
nb = NB(smat('shell')); A = nb.equirect(IMG_A); B = nb.equirect(IMG_B); Z = nb.xyz()[2]
red = nb.ss(.0014, -.0014, A[0]); st = nb.ss(.0013, -.0013, B[0])
base = nb.mix(red, CREAM, REDOR)
wst = nb.mul(st, nb.ss(.70, .62, nb.noise(26., 7, .7))); base = nb.mix(wst, base, (.030, .034, .040))
low = nb.ss(-.10, -.80, Z); w = nb.add(.035, nb.mul(low, .105), nb.mul(nb.ss(.10, .0, B[1]), nb.ss(.35, -.35, Z, .035, .15)), nb.mul(nb.ss(.045, .0, A[1]), nb.ss(.2, -.4, Z, .035, .085)), nb.mul(nb.ss(.05, .012, A[2]), .045))
groove = nb.ss(.0058, .0022, A[1]); rv = nb.ss(.0150, .0135, A[2]); ring = nb.mul(nb.ss(.0215, .0165, A[2]), nb.m('SUBTRACT', 1., rv))
dome = nb.m('SQRT', nb.mx(nb.m('SUBTRACT', 1., nb.m('POWER', nb.m('DIVIDE', A[2], .0155), 2.)), 0.))
slotline = nb.mul(rv, nb.ss(.0032, .0016, nb.m('ABSOLUTE', nb.m('SUBTRACT', A[2], .0065))))
hgt = nb.add(nb.mul(groove, -.0034), nb.mul(dome, .0048), nb.mul(ring, -.0018), nb.mul(slotline, -.0012))
soft = nb.mul(nb.ss(.020, .003, A[1]), .30)
paint(nb, 'shell', base, w, hgt, dark=nb.mx(nb.mul(groove, .88), nb.mul(ring, .75)), metalmask=nb.mul(rv, .9), edgewear=0., speck=1.)
OUT['shell']['color'] = nb.mix(nb.mul(soft, nb.noise(12.)), OUT['shell']['color'], (.12, .07, .04))

def simple_paint(key, color, wear, **kw): paint(NB(smat(key)), key, color, wear, **kw)
nb = NB(smat('cream')); Z = nb.xyz()[2]; paint(nb, 'cream', CREAM, nb.add(.035, nb.mul(nb.ss(0., -.7, Z), .16)), edgewear=.05, grime=.2, speck=0.)
nb = NB(smat('rim')); A = nb.equirect(IMG_A); X = nb.xyz(); q = nb.mul(nb.ss(.0014, -.0014, A[0]), nb.ss(.36, .35, nb.m('ABSOLUTE', X[0]))); paint(nb, 'rim', nb.mix(q, CREAM, REDOR), .035, edgewear=.05, grime=.12)
nb = NB(smat('red')); paint(nb, 'red', REDOR, .055, edgewear=.13, grime=.3)
simple_paint('red2', (.44, .017, .005), .06, edgewear=.12)
simple_paint('plate', REDOR, .10, edgewear=.17, grime=.7, speck=.6)
nb = NB(smat('flipper')); d = nb.n('ShaderNodeVectorMath', {0: nb.obj(), 1: tuple(ARM_AX)}, operation='DOT_PRODUCT').outputs['Value']
x, y, z = nb.xyz(); q = nb.add(d, nb.mul(z, -.42), -.660); tip = nb.ss(-.0012, .0012, q); g = nb.ss(.0050, .0020, nb.m('ABSOLUTE', q)); g2 = nb.ss(.0045, .0018, nb.m('ABSOLUTE', nb.add(d, nb.mul(z, .10), -.335)))
g = nb.mx(g, g2); paint(nb, 'flipper', nb.mix(tip, CREAM, REDOR), .085, nb.mul(g, -.003), dark=nb.mul(g, .85), edgewear=.10, speck=.75, scale=1.25)

def metal(key, tint, rough, sc=2.5, src='Metal009/Metal009_2K-JPG', wear=(.45, .42, .40), dirtc=(.035, .025, .02), dirt=.8, edgek=.6, rustk=.0):
    nb = NB(smat(key)); t = nb.tex(src+'_Color.jpg', sc, 'sRGB'); r = nb.sep(nb.tex(src+'_Roughness.jpg', sc))[0]
    c = nb.mix(1., nb.mix(1., t, (1.6, 1.6, 1.6) if 'Metal009' in src else (1., 1., 1.), 'MULTIPLY'), tint, 'MULTIPLY'); n1 = nb.noise(14., 8, .65); scr = nb.sep(nb.tex('Scratches002/Scratches002_2K-JPG_Opacity.jpg', 2.4))[0]
    e = nb.mul(nb.edge(.006, 1.), nb.ss(.30, .55, n1), edgek); c = nb.mix(e, c, wear)
    d = nb.mx(nb.mul(nb.ss(.92, .35, nb.ao(.06)), dirt), nb.mul(nb.ss(.52, .72, n1), dirt*.45)); c = nb.mix(d, c, dirtc)
    ru = nb.mul(nb.ss(.60, .68, nb.noise(9., 9, .7, (4, 4, 1))), rustk) if rustk else 0.
    if rustk: c = nb.mix(ru, c, rust_col(nb, 3.))
    ro = nb.add(rough, nb.mul(r, .22), nb.mul(d, .35), nb.mul(e, -.10), nb.mul(scr, .12)); me = nb.m('SUBTRACT', 1., nb.mul(d, .55))
    if rustk: ro = nb.mix(ru, ro, .85); me = nb.mix(ru, me, .1)
    done(nb, key, c, ro, me, nb.bump(nb.add(nb.mul(scr, -.00015), nb.mul(n1, .0005), nb.mul(r, .0002))))
metal('steel', (.34, .33, .34), .20, wear=(.62, .58, .54), rustk=.5)
metal('dark', (.060, .057, .060), .42, wear=(.20, .18, .17), dirt=.6, edgek=.5, rustk=.18)
metal('copper', (1.32, 1.08, 2.0), .16, sc=3., src='Metal035/Metal035_2K-JPG', wear=(.98, .66, .48), dirtc=(.085, .032, .018), dirt=.80, edgek=.85)
def rubber(key, tint, edgek, dust):
    nb = NB(smat(key)); t = nb.tex('Rubber004/Rubber004_2K-JPG_Color.jpg', 3., 'sRGB'); r = nb.sep(nb.tex('Rubber004/Rubber004_2K-JPG_Roughness.jpg', 3.))[0]
    n1 = nb.noise((14., 26., 26.) if key == 'lug' else 22., 8, .66); n2 = nb.noise(30., 6, .6); e = nb.edge(.012, 1.)
    c = nb.mix(1., nb.mix(1., t, (1.9, 1.55, 1.30), 'MULTIPLY'), tint, 'MULTIPLY')
    c = nb.mix(nb.mul(nb.ss(.42, .75, n1), dust), c, (.150, .108, .078)); c = nb.mix(nb.mul(e, nb.ss(.35, .6, n2), edgek), c, (.235, .175, .125))
    c = nb.mix(nb.mul(nb.ss(.85, .35, nb.ao(.05)), .7), c, (.010, .008, .007))
    done(nb, key, c, nb.add(.50, nb.mul(r, .22), nb.mul(e, .08), nb.mul(n1, .10)), 0., nb.bump(nb.add(nb.mul(n1, .0030 if key == 'lug' else .0008), nb.mul(n2, .0010))))
rubber('rubber', (.55, .55, .58), .35, .25); rubber('lug', (.42, .39, .38), .60, .26)
nb = NB(smat('gasket')); done(nb, 'gasket', (.012, .012, .013), .45, 0.); nb = NB(smat('mouth')); done(nb, 'mouth', (.05, .010, .008), .6, 0.)

# ------------------------------------------------------------------ tiling textures: scarf cloth and belt rubber (from real scans)
def px(path, cs='Non-Color', size=None):
    im = bpy.data.images.load(os.path.join(RAW, path)); im.colorspace_settings.name = 'Non-Color'
    if size: im.scale(*size)
    a = np.empty(im.size[0]*im.size[1]*4, np.float32); im.pixels.foreach_get(a); a = a.reshape(im.size[1], im.size[0], 4)[..., :3].copy(); bpy.data.images.remove(im); return a
def save(arr, path, q=92):
    h, w = arr.shape[:2]; im = bpy.data.images.new('sv', w, h, alpha=False); im.colorspace_settings.name = 'Non-Color'
    if arr.ndim == 2: arr = np.repeat(arr[..., None], 3, 2)
    a = np.ones((h, w, 4), np.float32); a[..., :3] = np.clip(arr, 0, 1); im.pixels.foreach_set(a.ravel())
    im.filepath_raw = path; im.file_format = 'JPEG' if path.endswith('jpg') else 'PNG'; scene.render.image_settings.quality = q; im.save(quality=q) if path.endswith('jpg') else im.save(); bpy.data.images.remove(im)
def sst(a, b, x): t = np.clip((x-a)/(b-a), 0, 1); return t*t*(3-2*t)
def nz(h, w, f, seed=0):
    r = np.random.default_rng(seed); o = np.zeros((h, w))
    for k in range(4):
        gx, gy = max(int(f[0]*2**k), 1), max(int(f[1]*2**k), 1); g = r.random((gy, gx)); x = np.arange(w)/w*gx; y = np.arange(h)/h*gy; xi, yi = x.astype(int), y.astype(int); fx, fy = sst(0, 1, x-xi), sst(0, 1, y-yi)
        a = g[yi % gy][:, xi % gx]; b = g[yi % gy][:, (xi+1) % gx]; c = g[(yi+1) % gy][:, xi % gx]; d = g[(yi+1) % gy][:, (xi+1) % gx]
        o += ((a*(1-fx)+b*fx)*(1-fy)[:, None]+(c*(1-fx)+d*fx)*fy[:, None])/2**k
    return o/1.875
def scarf_textures():
    W, H = 1024, 512; crop = lambda a: a[:1024, :2048]       # fleece at 2x density, 2:1
    ds = lambda a: a.reshape(H, 2, W, 2, 3).mean((1, 3))
    dif, nor, rgh, hgt = [ds(crop(px(f'ph_knitted_fleece/{k}.jpg'))) for k in ('Diffuse', 'nor_gl', 'Rough', 'Displacement')]
    lum = dif.mean(2); lum = lum/lum.mean(); h_ = hgt.mean(2); h_ = (h_-h_.mean())/h_.std(); lum = np.clip(1+(lum-1)*1.1+h_*.05, .35, 1.7)
    u, v = np.meshgrid((np.arange(W)+.5)/W, (np.arange(H)+.5)/H); wob = (nz(H, W, (6, 90), 3)-.5)*.010
    lin = lambda c: np.array(c, float)
    teal, tealD, cream = lin((.020, .43, .41)), lin((.010, .28, .30)), lin((.84, .80, .69))         # sRGB-encoded values
    c = teal*(1-.45*nz(H, W, (5, 3), 1)[..., None]*1.)+tealD*.45*nz(H, W, (5, 3), 1)[..., None]
    band = sst(-.004, .004, .040-np.abs(u+wob-.885)); thin = sst(-.004, .004, .006-np.abs(u+wob-.825)); band = np.maximum(band, thin)
    # three-leaf sprout, stem towards the free end so it reads upright when the scarf streams/hangs
    X, Y = (u-.66)*2, v-.5; em = np.zeros((H, W))
    def leaf(cx, cy, ang, L, wd):
        x, y = X-cx, Y-cy; a = x*math.cos(ang)+y*math.sin(ang); b = -x*math.sin(ang)+y*math.cos(ang); t = np.clip(a/L, 0, 1); w_ = wd*np.sin(np.pi*t**.80)**.85
        vein = np.abs(b)-.0045*(1-t); return np.minimum(sst(-.004, .004, w_-np.abs(b))*(a > 0)*(a < L), 1-sst(.004, -.002, vein)*(t < .72))
    for ang, L, wd in ((math.pi, .215, .050), (math.pi*.60, .19, .050), (math.pi*1.40, .19, .050)): em = np.maximum(em, leaf(.015, 0, ang, L, wd))
    em = np.maximum(em, sst(-.004, .004, .0085-np.abs(Y-.012*np.sin(X*16)))*(X > 0)*(X < .115)); em *= .80+.20*np.clip(lum, 0, 1.2)
    c = c*(1-band[..., None])+cream*band[..., None]; c = c*(1-em[..., None])+lin((.93, .91, .84))*em[..., None]; c *= lum[..., None]
    # frayed ends / edges: loose lighter threads and dark gaps
    fr = sst(.955, .995, u+(nz(H, W, (3, 120), 8)-.5)*.05); thr = np.sin(v*2*np.pi*64+nz(H, W, (9, 20), 9)*9); c *= (1-fr*.55*(thr > .25))[..., None]; c += (fr*(thr < -.2)*.10)[..., None]
    ed = sst(.030, .0, np.minimum(v, 1-v)+(nz(H, W, (120, 3), 5)-.5)*.022); c *= (1-.35*ed)[..., None]; c += (ed*(nz(H, W, (260, 14), 6) > .56)*.12)[..., None]
    save(c, ROOT+'/public/textures/scarf_color.jpg', 93)
    N = nor*2-1; hh = band*1.2+em*1.6-ed*1.5-(thr > .25)*fr*2; gy, gx = np.gradient(hh); N[..., 0] = N[..., 0]*1.3-gx*.7; N[..., 1] = N[..., 1]*1.3-gy*.7; N /= np.linalg.norm(N, axis=2, keepdims=True)
    save(N*.5+.5, ROOT+'/public/textures/scarf_normal.jpg', 93); save(np.clip(rgh.mean(2)*.35+.60-em*.06, 0, 1), ROOT+'/public/textures/scarf_rough.jpg', 90)
def belt_textures():
    W, H = 1024, 512; a = [px(f'Rubber004/Rubber004_2K-JPG_{k}.jpg') for k in ('Color', 'NormalGL', 'Roughness')]
    f = [x[:2048:1].reshape(1024, 2, 1024, 2, 3).mean((1, 3))[:512] for x in a]                    # tiles in u, v seam sits under the guide
    u, v = np.meshgrid((np.arange(W)+.5)/W, (np.arange(H)+.5)/H); n = nz(H, W, (24, 20), 2)
    c = f[0]*np.array([1.05, .92, .84])*(.8+.5*n[..., None]); wearb = sst(.55, .75, n)*.35; c = c*(1-wearb[..., None])+np.array([.36, .30, .25])*wearb[..., None]
    rib = sst(-.2, .6, np.cos(u*2*np.pi*88)); outer = ((v < .46)).astype(float); c *= (1-.35*(1-rib)*(1-outer))[..., None]
    N = f[1]*2-1; gx = np.gradient(rib, axis=1)*(1-outer)*6; N[..., 0] -= gx; N /= np.linalg.norm(N, axis=2, keepdims=True)
    save(c, BAKEDIR+'/belt_color.jpg'); save(N*.5+.5, BAKEDIR+'/belt_normal.jpg'); ro = np.clip(f[2].mean(2)*.3+.52+wearb*.3, 0, 1); save(np.stack([np.ones_like(ro)*(.55+.45*outer), ro, 0*ro], -1), BAKEDIR+'/belt_orm.jpg')
scarf_textures(); belt_textures(); log('tiling textures')

# ------------------------------------------------------------------ simple (unbaked) materials
def principled(name, color, rough, metal=0., emis=None, strength=1., coat=0.):
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes['Principled BSDF']; b.inputs['Base Color'].default_value = (*color, 1); b.inputs['Roughness'].default_value = rough; b.inputs['Metallic'].default_value = metal
    if emis: b.inputs['Emission Color'].default_value = (*emis, 1); b.inputs['Emission Strength'].default_value = strength
    return m
def texmat(name, colr, orm, nor, ao=True, coat=0.):
    m = bpy.data.materials.new(name); m.use_nodes = True; t = m.node_tree; b = t.nodes['Principled BSDF']
    def im(x, cs):
        n = t.nodes.new('ShaderNodeTexImage')
        if isinstance(x, str): x = bpy.data.images.load(x)
        x.colorspace_settings.name = cs; n.image = x; return n
    t.links.new(im(colr, 'sRGB').outputs[0], b.inputs['Base Color']); s = t.nodes.new('ShaderNodeSeparateColor'); t.links.new(im(orm, 'Non-Color').outputs[0], s.inputs[0])
    t.links.new(s.outputs[1], b.inputs['Roughness'])
    if ao is None: b.inputs['Metallic'].default_value = 0
    else: t.links.new(s.outputs[2], b.inputs['Metallic'])
    n = t.nodes.new('ShaderNodeNormalMap'); t.links.new(im(nor, 'Non-Color').outputs[0], n.inputs['Color']); t.links.new(n.outputs[0], b.inputs['Normal'])
    if ao:
        g = bpy.data.node_groups.get('glTF Material Output')
        if not g: g = bpy.data.node_groups.new('glTF Material Output', 'ShaderNodeTree'); g.interface.new_socket('Occlusion', in_out='INPUT', socket_type='NodeSocketFloat')
        q = t.nodes.new('ShaderNodeGroup'); q.node_tree = g; t.links.new(s.outputs[0], q.inputs['Occlusion'])
    return m
FINAL = {'visor': principled('visor', (.004, .005, .008), .05), 'eye': principled('eye', (.02, .3, .27), .3, 0, (.10, 1., .82), 1.),
         'bulb': principled('bulb', (1., .30, .02), .25, 0, (1., .27, .012), 1.), 'glow': principled('boost_glow', (.05, .5, .5), .3, 0, (.06, .95, 1.), 1.),
         'belt': texmat('hero_belt', BAKEDIR+'/belt_color.jpg', BAKEDIR+'/belt_orm.jpg', BAKEDIR+'/belt_normal.jpg'),
         'scarf': texmat('scarf', ROOT+'/public/textures/scarf_color.jpg', ROOT+'/public/textures/scarf_rough.jpg', ROOT+'/public/textures/scarf_normal.jpg', ao=None)}
def plug(key, mode):
    """wire a source material for a bake pass or for a direct (unbaked) preview"""
    o = OUT[key]; nb = o['nb']; t = nb.t
    for n in [n for n in t.nodes if n.get('tmp')]: t.nodes.remove(n)
    def T(ty, ins=None, **k): n = nb.n(ty, ins, **k); n['tmp'] = 1; return n
    mo = T('ShaderNodeOutputMaterial')
    if mode in ('normal', 'preview'):
        s = T('ShaderNodeBsdfPrincipled', {'Base Color': o['color'], 'Roughness': o['rough'], 'Metallic': o['metal'], 'Normal': o['normal']}).outputs[0]
    elif mode == 'color': s = T('ShaderNodeEmission', {'Color': o['color']}).outputs[0]
    elif mode == 'orm':
        a = T('ShaderNodeAmbientOcclusion', {'Distance': o['ao']}, samples=24).outputs['AO']; s = T('ShaderNodeEmission', {'Color': T('ShaderNodeCombineColor', {0: a, 1: o['rough'], 2: o['metal']}).outputs[0]}).outputs[0]
    else: s = T('ShaderNodeEmission', {'Color': (1, 1, 1)}).outputs[0]
    t.links.new(s, mo.inputs[0])
def swap(objs, table):
    for me in {o.data for o in objs if o.type == 'MESH'}:
        ks = [m.name.replace('src_', '') if m else '' for m in me.materials]
        new = [table.get(k, me.materials[i]) for i, k in enumerate(ks)]; uniq = []
        for m in new:
            if m not in uniq: uniq.append(m)
        idx = np.zeros(len(me.polygons), np.int32); me.polygons.foreach_get('material_index', idx); rm = np.array([uniq.index(m) for m in new], np.int32); idx = rm[idx]
        me.materials.clear()
        for m in uniq: me.materials.append(m)
        me.polygons.foreach_set('material_index', idx); me.update()
MESHES = [o for o in bpy.data.objects if o.type == 'MESH']

# ------------------------------------------------------------------ atlas packing
D_ = bpy.data.objects
ATLAS = {'hero_body': [D_['body'], D_['beakTop'], D_['beakBottom']], 'hero_metal': [D_['treadL_frame'], D_['treadL_wheel0'], D_['armL'], D_['lug'], *[D_[f'ant{k}'] for k in range(4)]]}
PRIO = {'treadL_frame': .8, 'treadL_wheel0': 1.15, 'armL': 1.25, 'lug': 1.2, 'beakTop': 1.25, 'beakBottom': .7, 'ant0': .9, 'ant1': .9, 'ant2': .9, 'ant3': .9}
def pack(objs):
    ex = []
    for o in objs:
        scale_uv(o.data, PRIO.get(o.name, 1.))
        ks = [m.name for m in o.data.materials]
        # glow / non-atlas faces do not take atlas space: park them (they keep dummy uvs)
        bad = {i for i, k in enumerate(ks) if k == 'src_glow'}
        if bad:
            uvd = o.data.uv_layers[0].data
            for p in o.data.polygons:
                p.select = p.material_index not in bad
    sq = bpy.data.images.get('square') or bpy.data.images.new('square', 8, 8)              # the packer reads the aspect of the active image node
    for m in {m for o in objs for m in o.data.materials}:
        m.use_nodes = True; n = m.node_tree.nodes.new('ShaderNodeTexImage'); n.image = sq; n['tmp'] = 1; m.node_tree.nodes.active = n
    select(objs); bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.reveal(); bpy.context.tool_settings.use_uv_select_sync = False
    bpy.ops.mesh.select_all(action='SELECT')
    for o in objs:
        bm = bmesh.from_edit_mesh(o.data); gl = [i for i, m in enumerate(o.data.materials) if m.name == 'src_glow']
        for f in bm.faces: 
            if f.material_index in gl: f.select_set(False)
        bmesh.update_edit_mesh(o.data)
    bpy.ops.uv.select_all(action='SELECT')
    bpy.ops.uv.pack_islands(rotate=True, rotate_method='ANY', scale=True, margin_method='FRACTION', margin=.0022, shape_method='CONCAVE', merge_overlap=False)
    bpy.ops.object.mode_set(mode='OBJECT')
    for o in objs:                                             # glow faces: small dummy uvs
        gl = [i for i, m in enumerate(o.data.materials) if m.name == 'src_glow']
        for p in o.data.polygons:
            if p.material_index in gl:
                for l in p.loop_indices: o.data.uv_layers[0].data[l].uv = (.5, .5)
    a = sum(t.area for o in objs for t in [])  # noqa
    cov = 0
    for o in objs:
        me = o.data; uv = np.empty(len(me.loops)*2, np.float32); me.uv_layers[0].data.foreach_get('uv', uv); uv = uv.reshape(-1, 2); me.calc_loop_triangles(); T = np.array([t.loops for t in me.loop_triangles])
        a, b, c = uv[T[:, 0]], uv[T[:, 1]], uv[T[:, 2]]; cov += np.abs((b[:, 0]-a[:, 0])*(c[:, 1]-a[:, 1])-(b[:, 1]-a[:, 1])*(c[:, 0]-a[:, 0])).sum()/2
        log(o.name, 'uv range', uv.min(0), uv.max(0))
    log('atlas coverage', round(cov, 3))
for k, v in ATLAS.items(): pack(v)

prefs = bpy.context.preferences.addons['cycles'].preferences if 'cycles' in bpy.context.preferences.addons else None
if prefs is None: bpy.ops.preferences.addon_enable(module='cycles'); prefs = bpy.context.preferences.addons['cycles'].preferences
prefs.compute_device_type = 'METAL'; prefs.get_devices()
for d in prefs.devices: d.use = d.type == 'METAL'
scene.render.engine = 'CYCLES'; scene.cycles.device = 'GPU'
log('devices', [(d.name, d.use) for d in prefs.devices])

if NOBAKE:
    for k in OUT: plug(k, 'preview')
    swap(MESHES, FINAL); bpy.ops.wm.save_as_mainfile(filepath=RAW+'/hero_direct.blend'); log('saved hero_direct.blend'); sys.exit(0)

# ------------------------------------------------------------------ baking
def dilate(a, cov, it=24):
    a = a.copy(); m = cov.copy()
    for _ in range(it):
        s = np.zeros_like(a); w = np.zeros(m.shape, np.float32)
        for ax, sh in ((0, 1), (0, -1), (1, 1), (1, -1)): mm = np.roll(m, sh, ax); s += np.roll(a, sh, ax)*mm[..., None]; w += mm
        f = (~m) & (w > 0); a[f] = s[f]/w[f][:, None]; m |= f
    return a, m
def bake_atlas(name, objs):
    res = {}; vis = {o: o.hide_render for o in bpy.data.objects}; keep = set(objs) | ({D_['visor']} if name == 'hero_body' else set())
    keys = {m.name[4:] for o in objs for m in o.data.materials if m.name[4:] in OUT}
    for mode, smp in (('cov', 1), ('color', SAMPLES), ('orm', SAMPLES), ('normal', max(SAMPLES//2, 8))):
        im = bpy.data.images.new(f'{name}_{mode}', RES, RES, alpha=False, float_buffer=True, is_data=True)
        for k in keys:
            plug(k, mode); t = SRC[k].node_tree; n = t.nodes.new('ShaderNodeTexImage'); n['tmp'] = 1; n.image = im; t.nodes.active = n; n.select = True
        if name == 'hero_body':
            t = SRC['glow'].node_tree if SRC['glow'].use_nodes else None
            NB(SRC['glow']); t = SRC['glow'].node_tree; n = t.nodes.new('ShaderNodeTexImage'); n.image = bpy.data.images.get('junk') or bpy.data.images.new('junk', 8, 8); t.nodes.active = n
        scene.cycles.samples = smp; scene.cycles.use_denoising = False
        for o in objs:
            for q in bpy.data.objects: q.hide_render = q not in keep if name == 'hero_body' else q is not o
            select([o]); scene.render.bake.use_clear = False
            bpy.ops.object.bake(type='NORMAL' if mode == 'normal' else 'EMIT', margin=0, use_clear=False, target='IMAGE_TEXTURES')
        a = np.empty(RES*RES*4, np.float32); im.pixels.foreach_get(a); res[mode] = a.reshape(RES, RES, 4)[..., :3].copy(); log('baked', name, mode)
    for o, h in vis.items(): o.hide_render = h
    cov = res['cov'][..., 0] > .5; out = {}
    log('texel coverage', cov.mean())
    for mode, bg in (('color', .2), ('orm', .5), ('normal', .5)):
        a, m = dilate(res[mode], cov); a[~m] = (.5, .5, 1) if mode == 'normal' else a[cov].mean(0)
        if mode == 'color': a = np.clip(a, 0, 1); a = np.where(a <= .0031308, a*12.92, 1.055*a**(1/2.4)-.055)
        if mode == 'normal': bad = np.linalg.norm(a*2-1, axis=2) < .5; a[bad] = (.5, .5, 1); log('bad normals', bad.sum())
        save(a, f'{BAKEDIR}/{name}_{mode}.jpg', 91 if mode != 'normal' else 92); out[mode] = f'{BAKEDIR}/{name}_{mode}.jpg'
    return out
for name, objs in ATLAS.items():
    p = bake_atlas(name, objs); m = texmat(name, p['color'], p['orm'], p['normal'])
    for o in objs:
        for md in o.data.materials: pass
    for k in {m_.name[4:] for o in objs for m_ in o.data.materials} & set(OUT): FINAL.setdefault((name, k), m)
    ATLAS[name] = (objs, m)
bpy.ops.wm.save_as_mainfile(filepath=RAW+'/hero_src.blend')
# mirrored copies take the baked uvs of their left twin
for a, b in (('armL', 'armR'), ('treadL_frame', 'treadR_frame')):
    old = D_[b].data; D_[b].data = mirror_mesh(D_[a].data, b); bpy.data.meshes.remove(old)
wr_me = mirror_mesh(D_['treadL_wheel0'].data, 'treadR_wheel')
for k in range(4): D_[f'treadR_wheel{k}'].data = wr_me
body_objs = ATLAS['hero_body'][0]
def table(m): return {**{k: v for k, v in FINAL.items() if isinstance(k, str)}, **{k: m for k in OUT}}
swap(body_objs, table(ATLAS['hero_body'][1])); rest = [o for o in MESHES if o not in body_objs]; swap(rest, table(ATLAS['hero_metal'][1]))
D_['lug']['helper'] = 1; D_['lug']['note'] = 'hide; instance along hero_belt.json'
for o in bpy.data.objects: o.hide_render = False
for o in bpy.data.objects: o.select_set(True)
bpy.ops.export_scene.gltf(filepath=ROOT+'/public/models/hero.glb', export_format='GLB', export_yup=True, export_apply=False, export_image_format='AUTO', export_jpeg_quality=92, export_extras=True, export_animations=False, export_cameras=False, export_lights=False, export_normals=True, export_tangents=False, export_materials='EXPORT', export_skins=False, export_morph=False)
log('exported', os.path.getsize(ROOT+'/public/models/hero.glb')/1e6, 'MB')
