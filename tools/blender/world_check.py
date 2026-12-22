"""Sanity checks on the exported world GLBs: COLOR_0, tri counts, arch/gate clearance, waterfall clear air, degenerate + coplanar faces."""
import sys, os, json, struct
sys.path.insert(0, os.path.dirname(__file__))
import bpy, numpy as np
from mathutils import Vector as V
from mathutils.bvhtree import BVHTree
import wk
for f in ('cliffs', 'structures'):
    d = open(f'{wk.MODELS}/{f}.glb', 'rb').read()
    n = struct.unpack('<I', d[12:16])[0]
    g = json.loads(d[20:20 + n])
    prims = [p for m in g['meshes'] for p in m['primitives']]
    acc = g['accessors']
    print(f, 'KB', len(d) // 1024, 'prims', len(prims), 'COLOR_0', all('COLOR_0' in p['attributes'] for p in prims), {(acc[p['attributes']['COLOR_0']]['componentType'], acc[p['attributes']['COLOR_0']]['type']) for p in prims},
          'UV', all('TEXCOORD_0' in p['attributes'] for p in prims), 'verts', sum(acc[p['attributes']['POSITION']]['count'] for p in prims), 'tris', sum(acc[p['indices']]['count'] // 3 for p in prims),
          'images', len(g.get('images', [])), 'mats', [m['name'] for m in g['materials']], 'extra attrs', {a for p in prims for a in p['attributes']})
    print('  nodes', [x['name'] for x in g['nodes']])
    wk.reset()
    bpy.ops.import_scene.gltf(filepath=f'{wk.MODELS}/{f}.glb')
    dg = bpy.context.evaluated_depsgraph_get()
    js = json.load(open(f'{wk.MODELS}/{f}.json'))['nodes']
    b = lambda t: V((t[0], -t[2], t[1]))
    for o in [o for o in bpy.data.objects if o.type == 'MESH']:
        t = BVHTree.FromObject(o, dg)
        if f == 'cliffs':
            me = o.data
            print('  ', o.name, 'imported verts', len(me.vertices), 'unique pos', len({tuple(round(c, 3) for c in v.co) for v in me.vertices}), 'pos+nrm', len({(*(round(c, 3) for c in v.co), *(round(c, 1) for c in n.vector)) for v, n in zip(me.vertices, me.vertex_normals)}))
        for w in js.get(o.name, {}).get('waterfalls', []) or []:
            p, dr = b(w['top']), V((w['dir'][0], -w['dir'][1], 0))
            la = V((-dr.y, dr.x, 0))
            r = []
            for k in (-.4, -.2, 0, .2, .4):
                h = t.ray_cast(p + la * k * w['width'] + dr * .3 + V((0, 0, .3)), V((0, 0, -1)))
                r.append(None if h[0] is None else round(h[0].z, 1))
            lip = t.ray_cast(p - dr * 2.5 + V((0, 0, 5)), V((0, 0, -1)))[0]
            print('  fall', o.name, 'top', w['top'][1], 'lands at', r, 'bed behind lip', lip and round(lip.z, 1))
        if o.name in ('arch_a', 'gate'):
            hw, H = (17, 34) if o.name == 'arch_a' else (10, 16)
            bad = 0
            for x in np.linspace(-hw, hw, 41):
                for z in np.linspace(.6 if o.name == 'arch_a' else .05, H, 41):
                    if t.ray_cast(V((x, 80, z)), V((0, -1, 0)))[0] is not None:
                        bad += 1
            print('  clearance', o.name, 'blocked samples', bad, '/ 1681')
        if f == 'structures':
            me = o.data
            C = np.empty(len(me.polygons) * 3); me.polygons.foreach_get('center', C); C = C.reshape(-1, 3)
            A = np.empty(len(me.polygons)); me.polygons.foreach_get('area', A)
            hit = []
            for i in np.where(A > .02)[0]:
                p = me.polygons[i]
                q = V(C[i])
                for co, no, j, ds in t.find_nearest_range(q, .004):
                    if j != i and no.dot(p.normal) > .999 and A[j] > .02 and me.polygons[j].material_index != p.material_index:
                        hit.append(tuple(round(c, 1) for c in q))
                        break
            if hit:
                print('  coplanar overlaps (different material)', o.name, len(hit), hit[:4])
