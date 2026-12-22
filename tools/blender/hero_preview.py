"""Preview renders.  blender -b --factory-startup --python tools/blender/hero_preview.py -- [--src glb|direct] [--views front,side,...] [--size 1100] [--spp 64] [--out shots/hero]"""
import bpy, json, math, os, sys
from mathutils import Matrix, Vector
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')); A = sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
arg = lambda n, d: type(d)(A[A.index(n)+1]) if n in A else d
src = arg('--src', 'glb'); out = os.path.join(ROOT, arg('--out', 'shots/hero')); os.makedirs(out, exist_ok=True); size = arg('--size', 1100)
if src == 'glb': bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=ROOT+'/public/models/hero.glb')
else: bpy.ops.wm.open_mainfile(filepath=ROOT+'/raw/hero/hero_direct.blend')
sc = bpy.context.scene; D = bpy.data.objects
if src == 'glb':
    def tree(o, d=0):
        l = o.matrix_local.to_translation(); print('  '*d+o.name, o.type, [round(x, 3) for x in (l.x, l.z, -l.y)], (sum(len(p.vertices)-2 for p in o.data.polygons), [m.name for m in o.data.materials]) if o.type == 'MESH' else '')
        for c in sorted(o.children, key=lambda c: c.name): tree(c, d+1)
    for o in D:
        if not o.parent: tree(o)
# lugs instanced along the belt JSON (glTF y,z -> blender z,-y)
J = json.load(open(ROOT+'/public/models/hero_belt.json')); lug = D['lug']; n = len(J['points'])
for t in ('treadL', 'treadR'):
    for i in range(J['lugCount']):
        f = i/J['lugCount']*n; k = int(f); a = f-k; g = lambda K: [J[K][k][q]*(1-a)+J[K][(k+1) % n][q]*a for q in (0, 1)]
        p, nn, tt = g('points'), g('normals'), g('tangents'); X = Vector((1, 0, 0)); Z = Vector((0, -nn[1], nn[0])).normalized(); Y = -Vector((0, -tt[1], tt[0])).normalized()
        o = bpy.data.objects.new('L', lug.data); sc.collection.objects.link(o); o.parent = D[t]
        M = Matrix((X, Y, Z)).transposed().to_4x4(); M.translation = (0, -p[1], p[0]); o.matrix_local = M
lug.hide_render = True
# reference-like eyes on the eye patches
for nme, s in (('eyeL', 1), ('eyeR', -1)):
    o = D[nme]; m = bpy.data.materials.new('pv_'+nme); m.use_nodes = True; t = m.node_tree; t.nodes.clear(); N = t.nodes.new; L = t.links.new
    uv = N('ShaderNodeUVMap'); sx = N('ShaderNodeSeparateXYZ'); L(uv.outputs[0], sx.inputs[0])
    def M_(op, a, b=0., c=0.):
        x = N('ShaderNodeMath'); x.operation = op
        for i, v in enumerate((a, b, c)):
            if isinstance(v, (int, float)): x.inputs[i].default_value = v
            else: L(v, x.inputs[i])
        return x.outputs[0]
    W, H = .30, .53; x = M_('MULTIPLY', M_('SUBTRACT', sx.outputs[0], .5), W*s); y = M_('MULTIPLY', M_('SUBTRACT', sx.outputs[1], .5), H)     # x>0 = outer side
    r = .066; hh = .150-r; qx = M_('MAXIMUM', M_('SUBTRACT', M_('ABSOLUTE', x), .070-r), 0.); qy = M_('MAXIMUM', M_('SUBTRACT', M_('ABSOLUTE', y), hh), 0.)
    d = M_('SUBTRACT', M_('SQRT', M_('ADD', M_('MULTIPLY', qx, qx), M_('MULTIPLY', qy, qy))), r)
    cutl = M_('SUBTRACT', y, M_('ADD', M_('MULTIPLY', x, .50), .098)); bar = M_('MAXIMUM', d, cutl)
    lid = M_('MAXIMUM', M_('SUBTRACT', M_('ABSOLUTE', M_('SUBTRACT', cutl, .013)), .0055), M_('SUBTRACT', M_('ABSOLUTE', x), .094))
    e = M_('MINIMUM', bar, lid); core = M_('SUBTRACT', 1., M_('SMOOTHSTEP', e, 0, 1)) if False else M_('LESS_THAN', e, 0.); gl = M_('MULTIPLY', M_('EXPONENT', M_('MULTIPLY', M_('MAXIMUM', e, 0.), -75.)), .16)
    em = N('ShaderNodeEmission'); em.inputs[0].default_value = (.02, .80, .55, 1); L(M_('ADD', M_('MULTIPLY', core, 1.15), gl), em.inputs[1]); tr = N('ShaderNodeBsdfTransparent'); ad = N('ShaderNodeAddShader'); mo = N('ShaderNodeOutputMaterial')
    mx = N('ShaderNodeMixShader'); L(core, mx.inputs[0]); L(tr.outputs[0], ad.inputs[0]); L(em.outputs[0], ad.inputs[1]); L(ad.outputs[0], mx.inputs[1]); L(em.outputs[0], mx.inputs[2]); L(mx.outputs[0], mo.inputs[0])
    o.data = o.data.copy(); o.data.materials.clear(); o.data.materials.append(m)
for k, s in (('bulb', 2.2), ('boost_glow', 3.)):
    if k in bpy.data.materials: bpy.data.materials[k].node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value = s
# stage: sky, sun, deck
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True; t = w.node_tree; e = t.nodes.new('ShaderNodeTexEnvironment'); e.image = bpy.data.images.load(ROOT+'/raw/hero/sky.hdr'); mp = t.nodes.new('ShaderNodeMapping'); tc = t.nodes.new('ShaderNodeTexCoord')
t.links.new(tc.outputs['Generated'], mp.inputs[0]); t.links.new(mp.outputs[0], e.inputs[0]); t.links.new(e.outputs[0], t.nodes['Background'].inputs[0]); t.nodes['Background'].inputs[1].default_value = .75
me = bpy.data.meshes.new('g'); S = 60; me.from_pydata([(-S, -S, 0), (S, -S, 0), (S, S, 0), (-S, S, 0)], [], [(0, 1, 2, 3)]); g = bpy.data.objects.new('g', me); sc.collection.objects.link(g)
gm = bpy.data.materials.new('gm'); gm.use_nodes = True; b = gm.node_tree.nodes['Principled BSDF']; b.inputs['Base Color'].default_value = (.20, .185, .175, 1); b.inputs['Roughness'].default_value = .55; me.materials.append(gm)
su = bpy.data.lights.new('s', 'SUN'); su.energy = 4.2; su.angle = .01; su.color = (1, .90, .74); so = bpy.data.objects.new('s', su); sc.collection.objects.link(so)
sc.render.engine = 'CYCLES'; pr = bpy.context.preferences
if 'cycles' not in pr.addons: bpy.ops.preferences.addon_enable(module='cycles')
p = pr.addons['cycles'].preferences; p.compute_device_type = 'METAL'; p.get_devices()
for d in p.devices: d.use = d.type == 'METAL'
sc.cycles.device = 'GPU'; sc.cycles.samples = arg('--spp', 64); sc.cycles.use_denoising = True; sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Medium High Contrast'; sc.view_settings.exposure = .05
sc.render.image_settings.file_format = 'PNG'
cam = bpy.data.objects.new('c', bpy.data.cameras.new('c')); sc.collection.objects.link(cam); sc.camera = cam
def az(a, e, d, t): a, e = math.radians(a), math.radians(e); return Vector((math.sin(a)*math.cos(e), -math.cos(a)*math.cos(e), math.sin(e)))*d+Vector(t)
#        azimuth, elev, dist, target, lens, sun azimuth, aspect
V = {'front34': (-39, 9, 5.4, (-.12, 0, 1.22), 44, 25, 1.35), 'front': (0, 4, 6.5, (0, 0, 1.22), 62, 35, 1.25), 'side': (-90, 5, 6.6, (0, 0, 1.22), 62, -50, 1.2), 'back': (180, 17, 6.6, (0, 0, 1.20), 60, 215, 1.25),
     'chase': (188, 16, 8.0, (0, 0, 1.55), 50, 60, 1.6), 'back34': (142, 12, 6.4, (0, 0, 1.2), 62, 95, 1.25), 'face': (-24, 6, 4.2, (0, -.3, 1.45), 75, 20, 1.3), 'tread': (-68, 6, 4.0, (-.95, 0, .55), 80, -30, 1.3), 'low': (-30, -2, 6., (0, 0, 1.0), 62, -60, 1.25), 'backclose': (176, 8, 3.6, (0, .5, 1.35), 60, 215, 1.3)}
for v in arg('--views', 'front34,side,back,face').split(','):
    a, el, d, tg, lens, sa, asp = V[v]; cam.location = az(a, el, d, tg); cam.rotation_euler = (Vector(tg)-cam.location).to_track_quat('-Z', 'Y').to_euler(); cam.data.lens = lens
    so.rotation_euler = az(sa, 36, 1, (0, 0, 0)).to_track_quat('Z', 'Y').to_euler(); mp.inputs['Rotation'].default_value = (0, 0, math.radians(100+sa))
    sc.render.resolution_x = int(size); sc.render.resolution_y = int(size/asp); sc.render.filepath = f'{out}/{v}.png'; bpy.ops.render.render(write_still=True)
