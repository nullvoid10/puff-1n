"""Shared helpers for the world kit (cliffs.py, structures.py, world_preview.py)."""
import bpy, os, math, json
import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
MODELS = os.path.join(ROOT, 'public', 'models')
RAW = os.path.join(ROOT, 'raw', 'world')
SHOTS = os.path.join(ROOT, 'shots', 'world')


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    p = bpy.context.preferences.addons['cycles'].preferences
    try:
        p.compute_device_type = 'METAL'
        p.get_devices()
        for d in p.devices:
            d.use = (d.type == 'METAL')
        sc.cycles.device = 'GPU'
    except Exception as e:
        print('CPU fallback', e)
    w = bpy.data.worlds.new('W')
    sc.world = w
    return sc


def g(v, n=3):
    """Blender xyz -> glTF xyz, rounded."""
    return [round(float(v[0]), n), round(float(v[2]), n), round(float(-v[1]), n)]


def mat(name):
    return bpy.data.materials.get(name) or bpy.data.materials.new(name)


def set_color(me, rgb, domain='POINT'):
    """Linear RGB float (n,3) into the active FLOAT_COLOR attribute 'Color'."""
    while me.color_attributes:
        me.color_attributes.remove(me.color_attributes[0])
    a = me.color_attributes.new('Color', 'FLOAT_COLOR', domain)
    buf = np.ones((len(rgb), 4), np.float32)
    buf[:, :3] = np.clip(rgb, 0, 1)
    a.data.foreach_set('color', buf.ravel())
    me.color_attributes.active_color = a
    me.color_attributes.render_color_index = 0


def box_uv(me, smooth=0):
    """UVs in metres, projected on the dominant axis of each face."""
    nl = len(me.loops)
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3)
    vi = np.empty(nl, np.int32)
    me.loops.foreach_get('vertex_index', vi)
    npoly = len(me.polygons)
    no = np.empty(npoly * 3, np.float32)
    me.polygons.foreach_get('normal', no)
    no = no.reshape(-1, 3)
    tot = np.empty(npoly, np.int32)
    me.polygons.foreach_get('loop_total', tot)
    fl = np.repeat(np.arange(npoly), tot)
    vote = no.copy()
    for _ in range(smooth):  # larger projection islands = fewer split vertices
        vs = np.stack([np.bincount(vi, vote[fl, k], len(co)) for k in range(3)], 1)
        vs /= np.linalg.norm(vs, axis=1, keepdims=True) + 1e-9
        vote = np.stack([np.bincount(fl, vs[vi, k], npoly) for k in range(3)], 1) / 3 + no * .35
    ax = np.argmax(np.abs(vote), 1)[fl]
    sg = np.where(vote[fl, ax] < 0, -1.0, 1.0)
    p = co[vi]
    u = np.where(ax == 0, p[:, 1] * sg, np.where(ax == 1, -p[:, 0] * sg, p[:, 0]))
    v = np.where(ax == 2, p[:, 1] * sg, p[:, 2])
    uvl = me.uv_layers.get('UVMap') or me.uv_layers.new(name='UVMap')
    uvl.data.foreach_set('uv', np.stack([u, v], 1).astype(np.float32).ravel())


def export(path, objs):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
        for c in o.children_recursive:
            c.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.export_scene.gltf(
        filepath=path, export_format='GLB', use_selection=True, export_yup=True,
        export_apply=False, export_normals=True, export_texcoords=True, export_tangents=False,
        export_materials='EXPORT', export_vertex_color='ACTIVE', export_image_format='NONE',
        export_cameras=False, export_lights=False, export_animations=False,
        export_all_vertex_colors=False, export_active_vertex_color_when_no_material=True)
    print('EXPORTED', path, os.path.getsize(path) // 1024, 'KB')


# ---------------------------------------------------------------- numpy noise
def _axis(n, cells, rng_off):
    t = np.linspace(0, cells, n, dtype=np.float32) + rng_off
    i = np.floor(t).astype(np.int32)
    f = t - i
    return i, f * f * (3 - 2 * f)


def noise(shape, cells, seed):
    """Smooth value noise in [-1,1] on a dense grid; `cells` = lattice cells per axis."""
    r = np.random.default_rng(seed)
    cells = [max(1.0, float(c)) for c in cells]
    lat = r.uniform(-1, 1, [int(c) + 3 for c in cells]).astype(np.float32)
    out = lat
    for ax in range(len(shape)):
        i, f = _axis(shape[ax], cells[ax], r.uniform(0, 0.99))
        sh = [1] * len(shape)
        sh[ax] = shape[ax]
        f = f.reshape(sh)
        a = np.take(out, i, ax)
        out = a + (np.take(out, i + 1, ax) - a) * f
    return out


def blur(a, s, axes=None):
    """Three box passes ~ gaussian of sigma `s` samples."""
    axes = range(a.ndim) if axes is None else axes
    r = max(1, int(round(s)))
    for ax in axes:
        for _ in range(2):
            pad = [(0, 0)] * a.ndim
            pad[ax] = (r + 1, r)
            c = np.cumsum(np.pad(a, pad, mode='edge'), axis=ax, dtype=np.float64)
            n = a.shape[ax]
            hi = np.take(c, np.arange(2 * r + 1, 2 * r + 1 + n), ax)
            lo = np.take(c, np.arange(0, n), ax)
            a = ((hi - lo) / (2 * r + 1)).astype(np.float32)
    return a


def smin(a, b, k):
    h = np.maximum(k - np.abs(a - b), 0) / k
    return np.minimum(a, b) - h * h * k * 0.25


def smax(a, b, k):
    return -smin(-a, -b, k)


def sstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)
