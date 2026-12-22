"""Preview renders of the exported GLBs (re-imported).  -- file.glb out.png cam=x,y,z look=x,y,z [lens=35] [place=node:x,y,z[:rotY[:scale]];...] [sea=1] [res=1600x900] [ao=1] [fog=1]
All coordinates are glTF (Y up)."""
import sys, os, math
sys.path.insert(0, os.path.dirname(__file__))
import bpy, numpy as np
from mathutils import Vector, Matrix
import wk

argv = sys.argv[sys.argv.index('--') + 1:]
glbs, out = argv[0].split(','), argv[1]
kw = dict(a.split('=', 1) for a in argv[2:])
b = lambda t: Vector((t[0], -t[2], t[1]))
v3 = lambda s: [float(x) for x in s.split(',')]
sc = wk.reset()
for f in glbs:
    bpy.ops.import_scene.gltf(filepath=f)


def tex(nt, nm, scale, noncol=False, vec=None):
    t = nt.nodes.new('ShaderNodeTexImage')
    t.image = bpy.data.images.load(os.path.join(wk.RAW, nm), check_existing=True)
    if noncol:
        t.image.colorspace_settings.name = 'Non-Color'
    t.projection = 'BOX'
    t.projection_blend = .3
    m = nt.nodes.new('ShaderNodeVectorMath')
    m.operation = 'SCALE'
    m.inputs['Scale'].default_value = 1 / scale
    c = nt.nodes.new('ShaderNodeNewGeometry')
    nt.links.new(c.outputs['Position'], m.inputs[0])
    nt.links.new(m.outputs[0], t.inputs[0])
    return t.outputs[0]


class N:
    def __init__(s, m):
        m.use_nodes = True
        s.nt = m.node_tree
        s.nt.nodes.clear()
        s.o = s.nt.nodes.new('ShaderNodeOutputMaterial')
        s.p = s.nt.nodes.new('ShaderNodeBsdfPrincipled')
        s.l(s.p.outputs[0], s.o.inputs[0])
        vc = s.nt.nodes.new('ShaderNodeVertexColor')
        vc.layer_name = 'Color'
        sp = s.nt.nodes.new('ShaderNodeSeparateColor')
        s.l(vc.outputs[0], sp.inputs[0])
        s.R, s.G, s.B = sp.outputs[:3]

    def l(s, a, b):
        s.nt.links.new(a, b)

    def mix(s, a, b_, f, mode='MIX'):
        m = s.nt.nodes.new('ShaderNodeMix')
        m.data_type = 'RGBA'
        m.blend_type = mode
        ins = [m.inputs[0], m.inputs[6], m.inputs[7]]
        for i, x in zip(ins, (f, a, b_)):
            if isinstance(x, (int, float)):
                i.default_value = x if i is ins[0] else (x, x, x, 1)
            elif isinstance(x, tuple):
                i.default_value = (*x, 1)
            else:
                s.l(x, i)
        return m.outputs[2]

    def math(s, op, a, b_=0.0):
        m = s.nt.nodes.new('ShaderNodeMath')
        m.operation = op
        m.use_clamp = True
        for i, x in zip(m.inputs, (a, b_)):
            if isinstance(x, (int, float)):
                i.default_value = x
            else:
                s.l(x, i)
        return m.outputs[0]

    def noise(s, scale):
        n = s.nt.nodes.new('ShaderNodeTexNoise')
        c = s.nt.nodes.new('ShaderNodeNewGeometry')
        s.l(c.outputs['Position'], n.inputs[0])
        n.inputs['Scale'].default_value = scale
        n.inputs['Detail'].default_value = 5
        return n.outputs[0]

    def finish(s, col, rough=.8, nor=None, metal=0.0, st=1.0):
        s.l(s.mix(col, s.mix((.22, .24, .3), (1, 1, 1), s.R), 1.0, 'MULTIPLY'), s.p.inputs['Base Color'])
        s.p.inputs['Roughness'].default_value = rough
        s.p.inputs['Metallic'].default_value = metal
        if nor:
            n = s.nt.nodes.new('ShaderNodeBump')
            n.inputs['Distance'].default_value = st
            n.inputs['Strength'].default_value = .5
            s.l(nor, n.inputs['Height'])
            s.l(n.outputs[0], s.p.inputs['Normal'])


BF = kw.get('bf') == '1'  # paint back faces magenta
CLAY = kw.get('ao') == '1'
for m in bpy.data.materials:
    n = N(m)
    nm = m.name.split('.')[0]
    if CLAY:
        n.finish((.6, .6, .6))
        continue
    if nm == 'cliff':
        rk = tex(n.nt, 'rock_face_03_diff.jpg', 9)
        rk = n.mix(rk, (.36, .33, .30), .35)
        rk = n.mix(rk, (.30, .30, .30), n.B, 'MULTIPLY') if 0 else n.mix(rk, n.mix(rk, (.36, .38, .36), 1.0, 'MULTIPLY'), n.B)
        gr = n.mix(tex(n.nt, 'leafy_grass_diff.jpg', 3.0), (.20, .34, .05), .55)
        gr = n.mix(gr, (.42, .48, .08), n.math('MULTIPLY', n.math('GREATER_THAN', n.noise(.22), .52), .4))
        k = n.math('ADD', n.G, n.math('MULTIPLY', n.math('SUBTRACT', n.noise(1.1), .5), 1.2))
        k = n.math('MULTIPLY', n.math('SUBTRACT', k, .4), 5)
        n.finish(n.mix(rk, gr, k), .85, tex(n.nt, 'rock_face_03_diff.jpg', 9), 0, .5)
        continue
    base = {'white_paint': ('rusty_painted_metal_diff.jpg', 3, (.80, .77, .70), .8, .45, 0), 'red_steel': ('rusty_metal_02_diff.jpg', 2, (.36, .085, .045), .7, .6, .2),
            'concrete': ('concrete_wall_008_diff.jpg', 4, (.56, .53, .46), .28, .9, 0), 'rust': ('rusty_metal_02_diff.jpg', 2, (.30, .12, .05), .45, .85, .3),
            'dark_metal': ('rusty_metal_02_diff.jpg', 2, (.06, .065, .07), .8, .5, .6), 'orange_paint': ('rusty_painted_metal_diff.jpg', 3, (.85, .22, .04), .85, .45, 0)}.get(nm)
    if base:
        c = n.mix(tex(n.nt, base[0], base[1]), base[2], base[3])
        ru = n.mix(tex(n.nt, 'rusty_metal_02_diff.jpg', 2), (.33, .13, .05), .4)
        if nm != 'concrete':
            k = n.math('ADD', n.math('MULTIPLY', n.G, .55), n.math('SUBTRACT', n.noise(.9), .5))
            c = n.mix(c, ru, n.math('MULTIPLY', n.math('SUBTRACT', k, .18), 7))
        else:
            c = n.mix(c, (.20, .17, .13), n.math('MULTIPLY', n.G, n.noise(.8)))
        k = n.math('ADD', n.B, n.math('MULTIPLY', n.math('SUBTRACT', n.noise(1.0), .5), 1.2))
        c = n.mix(c, (.10, .17, .03), n.math('MULTIPLY', n.math('SUBTRACT', k, .55), 5))
        n.finish(c, base[4], tex(n.nt, base[0], base[1]), base[5], .05)
    elif nm == 'glass':
        n.finish((.02, .05, .06), .08, None, 0)
    elif nm == 'light_glow':
        n.p.inputs['Emission Color'].default_value = v if (v := kw.get('glow') and (*v3(kw['glow']), 1)) else (.1, .9, 1, 1)
        n.p.inputs['Emission Strength'].default_value = 5
        n.p.inputs['Base Color'].default_value = (0, 0, 0, 1)

if BF:
    for m in bpy.data.materials:
        nt = m.node_tree
        o = next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL')
        e = nt.nodes.new('ShaderNodeEmission')
        e.inputs[0].default_value = (1, 0, 1, 1)
        x = nt.nodes.new('ShaderNodeMixShader')
        ge = nt.nodes.new('ShaderNodeNewGeometry')
        s0 = o.inputs[0].links[0].from_socket
        nt.links.new(ge.outputs['Backfacing'], x.inputs[0])
        nt.links.new(s0, x.inputs[1])
        nt.links.new(e.outputs[0], x.inputs[2])
        nt.links.new(x.outputs[0], o.inputs[0])

if 'place' in kw:
    roots = {o.name: o for o in sc.objects if o.parent is None}
    for o in roots.values():
        o.location.z -= 5000
    for it in filter(None, kw['place'].split(';')):
        p = it.split(':')
        src = roots[p[0]]
        ry = math.radians(float(p[2])) if len(p) > 2 else 0
        sc_ = Vector([float(q) for q in (p[3].split(',') if ',' in p[3] else [p[3]] * 3)]) if len(p) > 3 else Vector((1, 1, 1))
        M = Matrix.Translation(b(v3(p[1]))) @ Matrix.Rotation(ry, 4, 'Z') @ Matrix.Diagonal((sc_[0], sc_[2], sc_[1], 1))

        def dup(o, par):
            c = o.copy()
            sc.collection.objects.link(c)
            c.parent = par
            if par is None:
                c.matrix_world = M
            for ch in o.children:
                dup(ch, c)
        dup(src, None)

# sun: elevation 32 deg; azimuth given in glTF (deg from +X towards -Z)
az = math.radians(float(kw.get('az', 35)))
el = math.radians(float(kw.get('el', 32)))
d = Vector((math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el)))
s = bpy.data.lights.new('s', 'SUN')
s.energy = 5.5
s.color = (1, .87, .68)
s.angle = .01
so = bpy.data.objects.new('s', s)
so.rotation_euler = d.to_track_quat('Z', 'Y').to_euler()
sc.collection.objects.link(so)
sc.world.use_nodes = True
nt = sc.world.node_tree
nt.nodes.clear()
bg = nt.nodes.new('ShaderNodeBackground')
wo = nt.nodes.new('ShaderNodeOutputWorld')
nt.links.new(bg.outputs[0], wo.inputs[0])
ge = nt.nodes.new('ShaderNodeTexCoord')
se = nt.nodes.new('ShaderNodeSeparateXYZ')
nt.links.new(ge.outputs['Generated'], se.inputs[0])
rp = nt.nodes.new('ShaderNodeValToRGB')
rp.color_ramp.elements[0].color = (.50, .72, .90, 1)
rp.color_ramp.elements[1].color = (.05, .20, .62, 1)
rp.color_ramp.elements[1].position = .6
nt.links.new(se.outputs[2], rp.inputs[0])
nt.links.new(rp.outputs[0], bg.inputs[0])
bg.inputs[1].default_value = 1.0
if kw.get('sea', '1') == '1':
    bpy.ops.mesh.primitive_plane_add(size=6000)
    pm = bpy.data.materials.new('sea')
    n = N(pm)
    n.p.inputs['Base Color'].default_value = (.01, .22, .27, 1)
    n.p.inputs['Roughness'].default_value = .12
    bp = n.nt.nodes.new('ShaderNodeBump')
    bp.inputs['Distance'].default_value = .8
    n.l(n.noise(.25), bp.inputs['Height'])
    n.l(bp.outputs[0], n.p.inputs['Normal'])
    bpy.context.object.data.materials.append(pm)
elif kw.get('sea') == 'floor':
    bpy.ops.mesh.primitive_plane_add(size=3000, location=(0, 0, float(kw.get('floor', -.05))))
    pm = bpy.data.materials.new('fl')
    n = N(pm)
    n.p.inputs['Base Color'].default_value = (.30, .32, .22, 1)
    bpy.context.object.data.materials.append(pm)
cam = bpy.data.cameras.new('c')
cam.lens = float(kw.get('lens', 35))
cam.clip_end = 8000
co = bpy.data.objects.new('c', cam)
e, t = b(v3(kw['cam'])), b(v3(kw['look']))
co.location = e
co.rotation_euler = (e - t).to_track_quat('Z', 'Y').to_euler()
sc.collection.objects.link(co)
sc.camera = co
w, h = kw.get('res', '1600x900').split('x')
sc.render.resolution_x, sc.render.resolution_y = int(w), int(h)
sc.cycles.samples = int(kw.get('spp', 48))
sc.cycles.use_denoising = True
sc.cycles.max_bounces = 4
sc.view_settings.view_transform = 'AgX'
sc.view_settings.look = 'AgX - Medium High Contrast'
sc.view_settings.exposure = float(kw.get('ev', .1))
sc.render.filepath = os.path.join(wk.SHOTS, out)
bpy.ops.render.render(write_still=True)
