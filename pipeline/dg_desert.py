"""Blender (headless): the David & Goliath scene set, Valley of Elah rebuild (CONTRACT §14, 2026-12-05)
-> assets/david-goliath/model/desert.glb (file and node names kept from the sand desert of §12 so Unity loads it as before)

Every piece is built from assets/david-goliath/design.json desert.pieces (Design role, scene version 4); the Sheet role
prints desert.print from the same file, so print and 3D cannot drift. Details and formats: docs/david-goliath/DESERT.md.

Coordinates. A piece stands on the page at design/glTF (x, h, z) with z = -d, where d is the sheet height ys above the
art rectangle's bottom edge. In Blender (Z up) we build directly in (X, Y, Z) = (x, d, h); export_yup turns that into
glTF (x, h, -d).

Kinds of piece (§14):
  front   mountains + hills (smooth height fields), armies (bevelled cut-outs + spears), tents, banners, ledges
          (bevelled limestone blocks and domed boulders), grass (chunky blade tufts + five-petal flowers). Their front
          orthographic silhouette equals the drawing. UV0 = front projection u = x / scale + sheetX + 0.5,
          v = (h / scale + sheetY) / artHeightUnits, snapped into the part of the piece's OWN drawing that stays
          visible on the print (inset 0.004), so no vertex wears a neighbour's colour or an erased ink line.
  flow    the waterfall strip: u across 0..1, v = distance along the flow x 10 (a scrolling shader), material dg_waterfall.
  ground  the pool ('brook': water film, no UV; limestone rim and rim boulders with a constant rock texel) and the five
          stones (constant UV), top-down as §11.9.

Modes (run from the repo root):
  blender -b --factory-startup --python pipeline/dg_desert.py -- build     meshes + desert.glb + desert_lines.json + ID render
  blender -b --factory-startup --python pipeline/dg_desert.py -- verify    re-import desert.glb and check it
  blender -b --factory-startup --python pipeline/dg_desert.py -- preview   phone-view renders with the animated characters
  blender -b --factory-startup --python pipeline/dg_desert.py -- all       build, verify, preview
Intermediate renders go to $DG_WORK (default /tmp/dg_work); shipped previews are model/desert_preview_*.png.
"""
import bpy, bmesh, math, os, sys, json, random, zlib
import numpy as np
from mathutils import Vector, Matrix, Quaternion, noise
from mathutils.geometry import delaunay_2d_cdt
from mathutils.kdtree import KDTree

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
MODE = argv[0] if argv else "build"
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DESIGN = json.load(open(os.path.join(ROOT, "assets/david-goliath/design.json")))
DES = DESIGN["desert"]
PIECES = {p["id"]: p for p in DES["pieces"]}
MODEL = os.path.join(ROOT, "assets/david-goliath/model")
ANIM = os.path.join(ROOT, "assets/david-goliath/anim")
GLB = os.path.join(MODEL, "desert.glb")
LINES = os.path.join(MODEL, "desert_lines.json")
WORK = os.environ.get("DG_WORK", "/tmp/dg_work")
os.makedirs(WORK, exist_ok=True)

ART_H = DESIGN["artHeightUnits"]                       # 1.227
INSET = 0.004                                          # UV inset inside the printed outline (4 px of the 1000 px art rect)
PAPER = (-0.596, 0.596, -0.22, 1.486)                  # x min/max, d min/max (D8: page edge minus 0.024)
PAGE_YS_MIN = (DESIGN["sheet"]["art"][1] + DESIGN["sheet"]["art"][3] - DESIGN["sheet"]["page"][1]) / DESIGN["sheet"]["art"][2]
STAGE_CAP = 0.010
SINK = 0.002                                           # zero-height edges sink under the page (no light leak)
MAX_TRIS = DES["budget"]["maxTris"]
CAP = DES["heightCap"]
FRONT_ZONE = DES["frontZone"]
EXEMPT = set(FRONT_ZONE.get("exempt", []))
SPEAR_SHAFT_UV = (-0.160 + 0.5, 0.50 / ART_H)          # Goliath's printed spear shaft (§11.8: sheet x -0.160) = wood
EXPECTED = [p["id"] for p in DES["pieces"]]
FRONT_KINDS = ("mountain", "hill", "army", "tent", "banner", "ledge", "grass")
SHAPES = DES["print"]["shapes"]
def rng(name):
    return random.Random(zlib.crc32(name.encode()))


# ============================================================================================ 2D geometry (numpy)
def poly_np(geom):
    a = np.array(geom, float)
    if np.allclose(a[0], a[-1]):
        a = a[:-1]
    x, y = a[:, 0], a[:, 1]
    if 0.5 * np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y) < 0:   # make counter-clockwise
        a = a[::-1].copy()
    return a


def seg_dist(P, A, B):
    """distance from points P (N,2) to segments A->B (M,2): (dist, segment index, closest point)."""
    P = np.atleast_2d(P)
    AB = B - A; L2 = (AB ** 2).sum(1); L2[L2 == 0] = 1e-12
    out_d = np.empty(len(P)); out_i = np.empty(len(P), int); out_c = np.empty((len(P), 2))
    for s in range(0, len(P), 2048):                  # chunked to keep memory small
        Q = P[s:s + 2048]
        t = np.clip(((Q[:, None, :] - A[None]) * AB[None]).sum(2) / L2[None], 0, 1)
        C = A[None] + t[..., None] * AB[None]
        d = np.linalg.norm(Q[:, None, :] - C, axis=2)
        i = d.argmin(1); r = np.arange(len(Q))
        out_d[s:s + 2048] = d[r, i]; out_i[s:s + 2048] = i; out_c[s:s + 2048] = C[r, i]
    return out_d, out_i, out_c


def poly_dist(P, poly):
    return seg_dist(P, poly, np.roll(poly, -1, axis=0))


def line_dist(P, line):
    return seg_dist(P, line[:-1], line[1:])


def inside(P, poly):
    P = np.atleast_2d(P); x, y = P[:, 0:1], P[:, 1:2]
    ax, ay = poly[:, 0][None], poly[:, 1][None]
    bx, by = np.roll(poly[:, 0], -1)[None], np.roll(poly[:, 1], -1)[None]
    cond = (ay > y) != (by > y)
    xint = ax + (y - ay) * (bx - ax) / np.where(by - ay == 0, 1e-12, by - ay)
    return (np.sum(cond & (x < xint), axis=1) % 2) == 1


def signed_inside_dist(P, poly):
    d, i, c = poly_dist(P, poly)
    return np.where(inside(P, poly), d, -d), i, c


def resample(line, step, closed):
    pts = np.vstack([line, line[:1]]) if closed else line
    out = [pts[0]]
    acc = 0.0
    for a, b in zip(pts[:-1], pts[1:]):
        L = np.linalg.norm(b - a)
        if L < 1e-9:
            continue
        t = step - acc
        while t < L:
            out.append(a + (b - a) * t / L); t += step
        acc = L - (t - step)
    if not closed:
        out.append(pts[-1])
    elif np.linalg.norm(out[-1] - out[0]) < step * 0.4:
        out.pop()
    return np.array(out)


def grid_inside(poly, sx, sy, margin):
    lo, hi = poly.min(0), poly.max(0)
    pts = []
    for j, y in enumerate(np.arange(lo[1] + sy * 0.5, hi[1], sy)):
        off = (j % 2) * sx * 0.5
        for x in np.arange(lo[0] + off + sx * 0.25, hi[0], sx):
            pts.append((x, y))
    P = np.array(pts)
    d, _, _ = signed_inside_dist(P, poly)
    return P[d > margin]


def pole_of_inaccessibility(poly, exclude=None, step=0.002):
    P = grid_inside(poly, step, step, 0.0)
    d, _, _ = poly_dist(P, poly)
    if exclude is not None:
        for line, closed in exclude:
            d2 = (poly_dist(P, line) if closed else line_dist(P, line))[0]
            d = np.minimum(d, d2)
    k = int(d.argmax())
    return P[k], float(d[k])


def smoothstep(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def cdt(boundary, interior, extra_lines=()):
    """constrained Delaunay of a closed boundary + interior points + open constraint polylines -> (verts2d, tris)."""
    verts = [Vector((float(x), float(y))) for x, y in boundary]
    K = len(verts)
    edges = [(i, (i + 1) % K) for i in range(K)]
    for line in extra_lines:
        s = len(verts)
        verts += [Vector((float(x), float(y))) for x, y in line]
        edges += [(s + i, s + i + 1) for i in range(len(line) - 1)]
    verts += [Vector((float(x), float(y))) for x, y in interior]
    vs, es, fs, ov, oe, of = delaunay_2d_cdt(verts, edges, [list(range(K))], 1, 1e-7, True)
    V = np.array([(v.x, v.y) for v in vs])
    T = [tuple(f) for f in fs if len(f) == 3]
    # drop triangles outside the footprint (CDT keeps the convex hull of constraint lines otherwise)
    cen = np.array([V[list(t)].mean(0) for t in T])
    keep = inside(cen, boundary)
    return V, [t for t, k in zip(T, keep) if k]


def adjacency(n, tris):
    nb = [set() for _ in range(n)]
    for a, b, c in tris:
        nb[a] |= {b, c}; nb[b] |= {a, c}; nb[c] |= {a, b}
    return [np.array(sorted(s), int) for s in nb]


def laplace(h, nb, movable, iters, f=0.5):
    h = h.copy()
    idx = np.nonzero(movable)[0]
    for _ in range(iters):
        avg = np.array([h[nb[i]].mean() if len(nb[i]) else h[i] for i in idx])
        h[idx] = h[idx] * (1 - f) + avg * f
    return h


# ============================================================================================ Blender helpers
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def new_obj(name, verts, faces, smooth=True, parent=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(map(float, v)) for v in verts], [], [tuple(f) for f in faces])
    me.validate(); me.update()
    for p in me.polygons:
        p.use_smooth = smooth
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    if parent is not None:
        ob.parent = parent
    return ob


def set_uv(ob, fn):
    """fn(N x 3 vertex coords) -> N x 2 uv; written per loop."""
    me = ob.data
    co = np.array([v.co[:] for v in me.vertices]) if len(me.vertices) else np.zeros((0, 3))
    uv = fn(co)
    lay = me.uv_layers.new(name="UVMap")
    lv = np.array([l.vertex_index for l in me.loops], int)
    lay.data.foreach_set("uv", uv[lv].astype(np.float32).ravel())


def uv_topdown(poly):
    def fn(co):
        P = co[:, :2]
        d, i, _ = signed_inside_dist(P, poly)
        A = poly[i]; B = np.roll(poly, -1, axis=0)[i]
        t = B - A; t /= np.linalg.norm(t, axis=1)[:, None] + 1e-12
        n_in = np.stack([-t[:, 1], t[:, 0]], 1)                 # CCW polygon: left normal points inside
        push = np.maximum(0.0, INSET - d)[:, None]
        Q = P + n_in * push
        return np.stack([Q[:, 0] + 0.5, Q[:, 1] / ART_H], 1)
    return fn


def uv_const(u, v):
    return lambda co: np.tile(np.array([[u, v]]), (len(co), 1))


def tri_count(ob):
    return sum(len(p.vertices) - 2 for p in ob.data.polygons)



# ============================================================================================ front pieces: profiles
def envelope(sil, xs):
    """upper envelope of a closed silhouette polygon (x, y) at xs: max y of the polygon on each vertical line."""
    a = np.array(sil, float)
    if not np.allclose(a[0], a[-1]):
        a = np.vstack([a, a[:1]])
    A, B = a[:-1], a[1:]
    xs = np.asarray(xs, float)
    lo, hi = np.minimum(A[:, 0], B[:, 0]), np.maximum(A[:, 0], B[:, 0])
    dx = np.where(np.abs(B[:, 0] - A[:, 0]) < 1e-12, 1e-12, B[:, 0] - A[:, 0])
    t = (xs[:, None] - A[None, :, 0]) / dx[None]
    y = A[None, :, 1] + t * (B[None, :, 1] - A[None, :, 1])
    vert = np.abs(B[:, 0] - A[:, 0]) < 1e-9                    # vertical edges: their top end
    y = np.where(vert[None], np.maximum(A[:, 1], B[:, 1])[None], y)
    ok = (xs[:, None] >= lo[None] - 1e-9) & (xs[:, None] <= hi[None] + 1e-9)
    return np.where(ok, y, -1.0).max(1).clip(0, None)


def profile_samples(sil, step, extra=()):
    """x samples along the silhouette top, spaced by arc length of (x, top(x)); keeps peaks and the silhouette's
    own top vertices so the front silhouette of the mesh equals silhouette3D."""
    a = np.array(sil, float)
    x0, x1 = a[:, 0].min(), a[:, 0].max()
    xd = np.linspace(x0, x1, max(200, int((x1 - x0) / 0.0004)))
    yd = envelope(sil, xd)
    s = np.concatenate([[0], np.cumsum(np.hypot(np.diff(xd), np.diff(yd)))])
    n = max(3, int(round(s[-1] / step)) + 1)
    xs = list(np.interp(np.linspace(0, s[-1], n), s, xd))
    ev = envelope(sil, a[:, 0])
    xs += [x for (x, y), e in zip(a, ev) if abs(y - e) < 1e-6]        # silhouette vertices on the top
    xs += [float(xd[int(yd.argmax())])] + list(extra)
    xs = np.unique(np.round(np.array(xs), 6))
    keep = [xs[0]]
    for x in xs[1:]:
        if x - keep[-1] > 0.0012 or x == xs[-1]:
            keep.append(x)
    return np.array(keep)


def depth_p(d, D, front_eff=None):
    """§12.1 depth profile p(d) in [0, 1] (d = -z); front_eff may move the front foot per sample."""
    f = D["front"] if front_eff is None else front_eff
    t1 = np.clip((d - f) / np.maximum(1e-6, D["crestFrom"] - f), 0, 1)
    rise = t1 * t1 * (3 - 2 * t1)
    t2 = np.clip((d - D["crestTo"]) / max(1e-6, D["back"] - D["crestTo"]), 0, 1)
    fall = 1 - t2 * t2
    p = np.where(d < D["crestFrom"], rise, np.where(d > D["crestTo"], fall, 1.0))
    return np.where((d < f - 1e-9) | (d > D["back"] + 1e-9), 0.0, p)


def dz(p):
    """design depthZ (z, negative) -> d values (positive, front < back)"""
    z = p["depthZ"]
    return {"front": -z["front"], "crestFrom": -z["crestFrom"], "crestTo": -z["crestTo"], "back": -z["back"]}


def sheet_of(p, x, h):
    """front projection: 3D (x, h) -> sheet (x, ys) of the drawing"""
    m = p["frontUV"]
    return np.stack([np.asarray(x) / m["scale"] + m["sheetX"], np.asarray(h) / m["scale"] + m["sheetY"]], -1)



def mark_sharp_columns(ob, xs_sharp, tol=1e-6):
    me = ob.data
    co = np.array([v.co[:] for v in me.vertices])
    for e in me.edges:
        a, b = co[e.vertices[0]], co[e.vertices[1]]
        if any(abs(a[0] - x) < tol and abs(b[0] - x) < tol for x in xs_sharp):
            e.use_edge_sharp = True


def ripple(x, d, wl, phase):
    th = 2 * math.pi * (d / wl + 0.45 * np.sin(2 * math.pi * x / 0.23 + phase))
    return 0.5 + 0.5 * np.sin(th)


# ============================================================================================ visible-print UV regions
def inside_rings(P, rings):
    """even-odd inside test over an exterior ring and its holes (chunked: big grids stay small in memory)"""
    out = np.zeros(len(P), bool)
    for s in range(0, len(P), 4096):
        Q = P[s:s + 4096]; m = np.zeros(len(Q), bool)
        for r in rings:
            m ^= inside(Q, poly_np(r))
        out[s:s + 4096] = m
    return out


class UVRegion:
    """A region of the printed sheet (sheet coords x, ys) rasterised at RES, eroded by INSET; snap() moves sheet points
    into it (nearest valid texel), inside() tells whether points lie on it (not eroded)."""
    RES = 0.0008

    def __init__(self, include, exclude=(), inset=INSET):
        pts = np.vstack([np.array(r[0]) for r in include])
        lo = pts.min(0) - 0.006; hi = pts.max(0) + 0.006
        self.lo = lo
        self.nx = int(math.ceil((hi[0] - lo[0]) / self.RES)); self.ny = int(math.ceil((hi[1] - lo[1]) / self.RES))
        gx = lo[0] + (np.arange(self.nx) + 0.5) * self.RES; gy = lo[1] + (np.arange(self.ny) + 0.5) * self.RES
        GX, GY = np.meshgrid(gx, gy)
        P = np.stack([GX.ravel(), GY.ravel()], 1)
        m = np.zeros(len(P), bool)
        for rings in include:
            a = np.array(rings[0]); l2, h2 = a.min(0), a.max(0)
            sel = (P[:, 0] >= l2[0]) & (P[:, 0] <= h2[0]) & (P[:, 1] >= l2[1]) & (P[:, 1] <= h2[1])
            m[sel] |= inside_rings(P[sel], rings)
        for rings in exclude:
            a = np.array(rings[0]); l2, h2 = a.min(0), a.max(0)
            sel = m & (P[:, 0] >= l2[0]) & (P[:, 0] <= h2[0]) & (P[:, 1] >= l2[1]) & (P[:, 1] <= h2[1])
            if sel.any():
                m[sel] &= ~inside_rings(P[sel], rings)
        self.mask = m.reshape(self.ny, self.nx)
        er = self.mask.copy()
        for k in range(int(round(inset / self.RES))):                  # alternate cross / square: about a disc
            e2 = er.copy()
            e2[1:, :] &= er[:-1, :]; e2[:-1, :] &= er[1:, :]; e2[:, 1:] &= er[:, :-1]; e2[:, :-1] &= er[:, 1:]
            if k % 2:
                e2[1:, 1:] &= er[:-1, :-1]; e2[:-1, :-1] &= er[1:, 1:]; e2[1:, :-1] &= er[:-1, 1:]; e2[:-1, 1:] &= er[1:, :-1]
            if not e2.any():
                break
            er = e2
        self.er = er
        idx = np.argwhere(er)
        self.kd = KDTree(len(idx))
        for n, (j, i) in enumerate(idx):
            self.kd.insert((lo[0] + (i + 0.5) * self.RES, lo[1] + (j + 0.5) * self.RES, 0.0), n)
        self.kd.balance()
        self.area = int(self.mask.sum())

    def _ij(self, Q):
        i = np.floor((Q[:, 0] - self.lo[0]) / self.RES).astype(int); j = np.floor((Q[:, 1] - self.lo[1]) / self.RES).astype(int)
        ok = (i >= 0) & (i < self.nx) & (j >= 0) & (j < self.ny)
        return i.clip(0, self.nx - 1), j.clip(0, self.ny - 1), ok

    def inside(self, Q, eroded=False):
        i, j, ok = self._ij(Q)
        return ok & (self.er if eroded else self.mask)[j, i]

    def snap(self, Q):
        Q = np.array(Q, float).copy()
        good = self.inside(Q, eroded=True)
        for k in np.nonzero(~good)[0]:
            co, _, _ = self.kd.find((Q[k, 0], Q[k, 1], 0.0))
            Q[k] = (co[0], co[1])
        return Q


def shapes_of(pid, regions=None):
    return [(k, s) for k, s in enumerate(SHAPES) if s["piece"] == pid and (regions is None or s["region"] in regions)]


def visible_region(pid, regions=None, extra_exclude=(), inset=INSET):
    """the part of piece pid's printed drawing that stays visible: its shapes minus every later shape of another piece"""
    own = shapes_of(pid, regions)
    first = min(k for k, _ in own)
    inc = [s["rings"] for _, s in own]
    exc = [SHAPES[k]["rings"] for k in range(first + 1, len(SHAPES)) if SHAPES[k]["piece"] != pid]
    return UVRegion(inc, exc + [[r] for r in extra_exclude], inset)


_REG = {}


INSET_TOP = 0.008          # ledges: their flat tops sample one row next to the outline; keep it clear of the
                           # erased outline band (the app fills ink with the brightest neighbour, often paper white)


def region_of(pid):
    if pid not in _REG:
        _REG[pid] = visible_region(pid, inset=INSET_TOP if PIECES[pid]["kind"] == "ledge" else INSET)
    return _REG[pid]


def uv_vis(p, region=None):
    """UV0 = front projection snapped into the visible part of the piece's own drawing"""
    reg = region or region_of(p["id"])

    def fn(co):
        P = sheet_of(p, co[:, 0], co[:, 2])
        Q = reg.snap(P)
        return np.stack([Q[:, 0] + 0.5, Q[:, 1] / ART_H], 1)
    return fn


def orient_islands(bm):
    """make every connected part face outward: recalc, then flip a part whose signed volume about its own centre is
    negative (recalc_face_normals alone can turn an open or nearly closed shell inside out; Unity culls back faces)"""
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.faces.ensure_lookup_table()
    seen = set()
    for f in bm.faces:
        if f.index in seen:
            continue
        comp, stack = [], [f]; seen.add(f.index)
        while stack:
            g = stack.pop(); comp.append(g)
            for e in g.edges:
                for h in e.link_faces:
                    if h.index not in seen:
                        seen.add(h.index); stack.append(h)
        c = sum((v.co for g in comp for v in g.verts), Vector()) / sum(len(g.verts) for g in comp)
        vol = sum((g.calc_center_median() - c).dot(g.normal) * g.calc_area() for g in comp)
        if vol < 0:
            bmesh.ops.reverse_faces(bm, faces=comp)


def finish(ob, smooth=True, up_is_out=True):
    """recalculate normals outward (per part), set shading"""
    bm = bmesh.new(); bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-7)
    orient_islands(bm)
    bm.to_mesh(ob.data); bm.free()
    for f in ob.data.polygons:
        f.use_smooth = smooth
    return ob



# ============================================================================================ height fields
def build_field(p, parent, *, step, n_rise, n_plateau=2, n_fall=3, round_front=0.0, crest_wobble=0.0, foot_wave=0.0,
                ripple_wl=0.0, ripple_amp=0.0, smooth=True, sharp_peak=False, rock=False):
    """height field h(x, d) = top(x) * p(d) on a curvilinear grid: columns at profile samples, rows following the
    (optionally rounded) front foot, the crest band and the hidden back slope."""
    r = rng(p["id"])
    sil = p["silhouette3D"]; D = dz(p)
    xs = profile_samples(sil, step)
    top = envelope(sil, xs)
    x0, x1 = xs[0], xs[-1]
    walls = []
    if top[0] > 1e-4:
        xs = np.concatenate([[x0 - 1e-5], xs]); top = np.concatenate([[0.0], top]); walls.append(0)
    if top[-1] > 1e-4:
        xs = np.concatenate([xs, [x1 + 1e-5]]); top = np.concatenate([top, [0.0]]); walls.append(len(xs) - 1)
    xm, hw = (x0 + x1) / 2, (x1 - x0) / 2
    e = np.clip(1 - ((xs - xm) / hw) ** 2, 0, 1)
    phase = r.uniform(0, 6.28)
    if rock:
        rise = D["crestFrom"] - D["front"]
        jit = np.array([r.uniform(0, 0.35) for _ in xs]) * rise
        f_eff = D["front"] + jit
        rows_t = [("r", 0.0), ("r", 0.35), ("r", 1.0), ("c", 0.5), ("b", 0.0), ("b", 0.65), ("b", 1.0)]
    else:
        f_eff = D["front"] + round_front * (1 - np.sqrt(e))
        if foot_wave > 0:                                         # spurs and hollows: the front foot meanders
            f_eff = f_eff + foot_wave * (0.5 + 0.5 * np.array([noise.noise(Vector((x * 11.0, 4.7, phase))) for x in xs]))
        f_eff = np.minimum(f_eff, D["crestFrom"] - 0.02)
        rows_t = [("r", t) for t in np.linspace(0, 1, n_rise + 1)]
        rows_t += [("c", t) for t in np.linspace(0, 1, n_plateau + 1)[1:-1]]
        rows_t += [("b", t) for t in np.linspace(0, 1, n_fall + 1)]
    cw = np.array([noise.noise(Vector((x * 7.0, 1.3, phase))) for x in xs]) * crest_wobble
    cf = np.clip(D["crestFrom"] + cw, f_eff + 0.01, D["crestTo"] - 1e-4)
    verts = []
    grid = np.zeros((len(rows_t), len(xs)), int)
    for i, (kind, t) in enumerate(rows_t):
        for j, x in enumerate(xs):
            if kind == "r":
                d = f_eff[j] + t * (cf[j] - f_eff[j])
                t1 = t; pv = t1 * t1 * (3 - 2 * t1)
                if rock:
                    pv = math.sqrt(min(1.0, (d - D["front"]) / 0.012)) if d > D["front"] else 0.0
                    pv = max(pv, 0.0) if t > 0 else 0.0
            elif kind == "c":
                d = cf[j] + t * (D["crestTo"] - cf[j]); pv = 1.0
            else:
                d = D["crestTo"] + t * (D["back"] - D["crestTo"])
                pv = 1 - t * t
                if rock:
                    pv = math.sqrt(min(1.0, (D["back"] - d) / 0.012))
            h = top[j] * pv
            if rock and kind != "b":                                  # flat tilted top: highest at the front brink
                h *= 1.0 - 0.10 * max(0.0, (d - cf[j]) / max(1e-6, D["back"] - cf[j]))
            if ripple_amp > 0 and kind == "r" and 0 < t < 1:
                w = 4 * pv * (1 - pv)
                a = min(ripple_amp, 0.08 * top[j])
                h -= a * w * float(ripple(x, d, ripple_wl, phase))
            if h <= 1e-5 or j in walls:
                h = -SINK
            grid[i, j] = len(verts); verts.append((x, d, h))
    faces = []
    V = np.array(verts)
    for i in range(len(rows_t) - 1):
        for j in range(len(xs) - 1):
            q = (grid[i, j], grid[i, j + 1], grid[i + 1, j + 1], grid[i + 1, j])
            if max(V[k, 2] for k in q) <= 0:
                continue
            a, b, c, dd = q                                           # split along the shorter diagonal
            if np.linalg.norm(V[a] - V[c]) <= np.linalg.norm(V[b] - V[dd]):
                faces += [(a, b, c), (a, c, dd)]
            else:
                faces += [(a, b, dd), (b, c, dd)]
    used = sorted({k for f in faces for k in f})
    remap = {k: n for n, k in enumerate(used)}
    ob = new_obj(p["id"], V[used], [tuple(remap[k] for k in f) for f in faces], smooth=smooth, parent=parent)
    bm = bmesh.new(); bm.from_mesh(ob.data)
    for f in bm.faces:
        f.normal_update()
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    if sum(f.normal.z * f.calc_area() for f in bm.faces) < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    bm.to_mesh(ob.data); bm.free()
    if sharp_peak:
        mark_sharp_columns(ob, [float(xs[int(top.argmax())])])
    return ob, xs, top


# ============================================================================================ mountains and hills
def build_mountain(p, parent):
    ob, xs, top = build_field(p, parent, step=0.045, n_rise=4, n_plateau=1, n_fall=1, round_front=0.0, crest_wobble=0.006)
    set_uv(ob, uv_vis(p))
    return ob, {"kind": "mountain"}


def build_hill(p, parent):
    ob, xs, top = build_field(p, parent, step=0.030, n_rise=9, n_plateau=1, n_fall=2, round_front=0.13,
                              crest_wobble=0.02, foot_wave=0.10)
    set_uv(ob, uv_vis(p))
    return ob, {"kind": "hill"}


# ============================================================================================ bevelled slabs (ledges, boulders, armies)
def offset_ring(R, s):
    """move each vertex of a CCW ring inward by s along its (mitre-limited) inward normal"""
    n = len(R)
    prv = np.roll(R, 1, 0); nxt = np.roll(R, -1, 0)
    t1 = R - prv; t1 /= np.linalg.norm(t1, axis=1)[:, None] + 1e-12
    t2 = nxt - R; t2 /= np.linalg.norm(t2, axis=1)[:, None] + 1e-12
    n1 = np.stack([-t1[:, 1], t1[:, 0]], 1); n2 = np.stack([-t2[:, 1], t2[:, 0]], 1)
    nm = n1 + n2; nm /= np.linalg.norm(nm, axis=1)[:, None] + 1e-12
    cosv = np.clip((nm * n1).sum(1), 0.5, 1.0)
    return R + nm * (s / cosv)[:, None]


def slab_mesh(ring, d0, d1, bev, dome=0.0, nb=2, step=0.010, ground=True, interior=0.0):
    """verts/faces of a bevelled extrusion: outline (x, h) from d0 (front, toward the viewer) to d1. The full outline
    sits at d0 + bev, the front cap (outline inset by bev) at d0; boulders (dome > 0) bulge forward up to dome * bev."""
    R = poly_np(ring)
    R = resample(R, step, True)
    keep = [0]
    for k in range(1, len(R)):
        if np.linalg.norm(R[k] - R[keep[-1]]) > 0.0015:
            keep.append(k)
    R = R[keep]
    on_ground = R[:, 1] <= 1e-4 if ground else np.zeros(len(R), bool)
    verts, faces = [], []
    rings = []
    for j in range(nb + 1):
        phi = (math.pi / 2) * j / nb
        s = bev * (1 - math.cos(phi)); fw = bev * math.sin(phi)
        Q = offset_ring(R, s) if s > 0 else R.copy()
        idx = []
        for k, (x, h) in enumerate(Q):
            hh = -SINK if on_ground[k] else h
            xx = x if not on_ground[k] else Q[k, 0]
            idx.append(len(verts)); verts.append((xx, d0 + bev - fw, hh))
        rings.append(idx)
    back = []
    for k, (x, h) in enumerate(R):
        back.append(len(verts)); verts.append((x, d1, -SINK if on_ground[k] else h))
    n = len(R)
    for k in range(n):
        k2 = (k + 1) % n
        if not (on_ground[k] and on_ground[k2]):
            faces.append((back[k], back[k2], rings[0][k2], rings[0][k]))
            for j in range(nb):
                faces.append((rings[j][k], rings[j][k2], rings[j + 1][k2], rings[j + 1][k]))
    # front cap (with interior points so a boulder can bulge), back cap
    F = np.array([(verts[i][0], verts[i][2]) for i in rings[nb]])
    I = grid_inside(F, interior, interior, interior * 0.6) if interior > 0 else np.zeros((0, 2))
    V2, tris = cdt(F, I)
    if dome > 0 and len(V2):
        dist = poly_dist(V2, F)[0]; dm = max(1e-6, dist.max())
    s0 = len(verts)
    for q, (x, h) in enumerate(V2):
        fwd = dome * bev * math.sqrt(dist[q] / dm) if dome > 0 else 0.0
        verts.append((x, d0 - fwd, h))
    faces += [tuple(s0 + k for k in t) for t in tris]
    Rb = np.column_stack([R[:, 0], np.where(on_ground, -SINK, R[:, 1])])
    V3, tris3 = cdt(Rb, np.zeros((0, 2)))
    s1 = len(verts)
    verts += [(x, d1, h) for x, h in V3]
    faces += [tuple(s1 + k for k in reversed(t)) for t in tris3]
    return verts, faces


def join_parts(name, parts, parent, smooth=True):
    verts, faces = [], []
    for v, f in parts:
        s = len(verts); verts += v; faces += [tuple(s + k for k in q) for q in f]
    ob = new_obj(name, verts, faces, smooth=smooth, parent=parent)
    me = ob.data
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-7)
    orient_islands(bm)
    bm.to_mesh(me); bm.free()
    for f in me.polygons:
        f.use_smooth = smooth
    return ob


def build_ledge(p, parent):
    """limestone ledge: every block a bevelled slab (soft rounded front edges, big flat planes), boulders domed"""
    parts = []
    for b in p["blocks"]:
        boulder = b["dome"] > 0
        parts.append(slab_mesh(b["ring"], b["front"], b["back"], b["bevel"], dome=b["dome"] * 0.6 if boulder else 0.0,
                               nb=3 if boulder else 2, step=0.010 if boulder else 0.012, ground=b["base"] <= 1e-6,
                               interior=0.018 if boulder else 0.0))
    ob = join_parts(p["id"], parts, parent)
    set_uv(ob, uv_vis(p))
    return ob, {"kind": "ledge", "blocks": len(p["blocks"])}


def build_army(p, parent):
    """the army line: one bevelled cut-out (helmets, bodies, shields) on the hill crest + a thin spear per soldier"""
    A = p["army"]; d0, d1 = -p["depthZ"]["front"], -p["depthZ"]["back"]
    v, f = slab_mesh(p["silhouette3D"], d0, d1, A["bevel"], nb=1, step=0.009, ground=False)
    ob = new_obj(p["id"], v, f, smooth=True, parent=parent)
    finish(ob)
    set_uv(ob, uv_vis(p))
    sv, sf = [], []
    for sx, y0, y1 in A["spears"]:
        dm = (d0 + d1) / 2; r = 0.0022
        s = len(sv)
        for z in (y0, y1 - 0.010):
            for a in range(4):
                ang = math.pi / 4 + a * math.pi / 2
                sv.append((sx + r * math.cos(ang), dm + r * math.sin(ang), z))
        for a in range(4):
            sf.append((s + a, s + (a + 1) % 4, s + 4 + (a + 1) % 4, s + 4 + a))
        tip = len(sv); sv.append((sx, dm, y1))
        for a in range(4):
            sf.append((s + 4 + a, s + 4 + (a + 1) % 4, tip))
    # relief: a round helmeted head and a domed round shield per soldier, standing a little proud of the cut-out
    rv, rf = [], []
    for c in A["soldiers"]:
        side = 1 if c["shieldSide"] == "+x" else -1
        for (cx, cy, rx, ry, fz, nu, nv) in ((c["x"], c["base"] + 0.066, 0.0125, 0.0125, 0.010, 7, 3),
                                            (c["x"] + side * 0.011, c["base"] + 0.030, 0.0135, 0.0165, 0.006, 7, 2)):
            s0 = len(rv)
            for i in range(nv + 1):
                th = (math.pi / 2) * i / nv                      # 0 = rim (in the slab), pi/2 = the front pole
                for k in range(nu):
                    a = 2 * math.pi * k / nu
                    rv.append((cx + rx * math.cos(th) * math.cos(a), d0 + 0.002 - fz * math.sin(th), cy + ry * math.cos(th) * math.sin(a)))
            for i in range(nv):
                for k in range(nu):
                    a0 = s0 + i * nu + k; a1 = s0 + i * nu + (k + 1) % nu
                    if i == nv - 1:
                        rf.append((a0, a1, s0 + (i + 1) * nu + (k + 1) % nu))
                    else:
                        rf.append((a0, a1, a1 + nu, a0 + nu))
    rel = new_obj(p["id"] + "_relief", rv, rf, smooth=True, parent=ob)
    finish(rel)
    set_uv(rel, uv_vis(p))
    sp = new_obj(p["id"] + "_spears", sv, sf, smooth=False, parent=ob)
    finish(sp, smooth=False)
    set_uv(sp, uv_const(*SPEAR_SHAFT_UV))
    return ob, {"kind": "army", "soldiers": len(A["soldiers"]), "spears": len(A["spears"])}


# ============================================================================================ grass tufts and flowers
def blade_prism(poly, d, thick, lean_d, base):
    """a flat blade (x, h outline) as a thin prism at depth d, leaning back (d grows with height)"""
    R = poly_np(poly)
    V2, tris = cdt(R, np.zeros((0, 2)))
    verts, faces = [], []
    hmax = max(1e-6, R[:, 1].max() - base)
    def dd(h): return d + lean_d * max(0.0, h - base) / hmax
    for x, h in V2:
        verts.append((x, dd(h), h if h > base + 1e-5 else base - SINK))
    for x, h in V2:
        verts.append((x, dd(h) + thick, h if h > base + 1e-5 else base - SINK))
    n = len(V2)
    faces += [tuple(t) for t in tris] + [tuple(n + k for k in reversed(t)) for t in tris]
    idx = {tuple(np.round(q, 7)): k for k, q in enumerate(V2)}
    rk = [idx.get(tuple(np.round(q, 7))) for q in R]
    for k in range(len(rk)):
        a, b = rk[k], rk[(k + 1) % len(rk)]
        if a is None or b is None:
            continue
        faces.append((a, b, n + b, n + a))
    return verts, faces


def flower_ring(cx, cy, r, n=10):
    pts = []
    for k in range(n):
        a = math.pi / 2 + 2 * math.pi * k / n
        rr = r * (0.98 if k % 2 == 0 else 0.62)
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    return pts


def build_grass(p, parent):
    r = rng(p["id"])
    parts = []
    for t in p["tufts"]:
        nbl = len(t["blades"])
        for k, bl in enumerate(t["blades"]):
            dk = t["d"] + (k - (nbl - 1) / 2) * 0.004 * (1 if k % 2 else -1) + r.uniform(-0.001, 0.001)
            parts.append(blade_prism(bl, dk, 0.0028, 0.010 + 0.006 * r.random(), t["base"]))
        cl = np.array(t["clump"])
        parts.append(slab_mesh(t["clump"], t["d"] - 0.004, t["d"] + 0.008, 0.003, dome=0.8, nb=1, step=0.004,
                               ground=t["base"] <= 1e-6))
    for fl in p.get("flowers", []):
        ring = flower_ring(fl["centre"][0], fl["centre"][1], fl["r"])
        v, f = blade_prism(ring, fl["d"] - 0.002, 0.0022, 0.0, -1.0)
        parts.append((v, f))
    ob = join_parts(p["id"], parts, parent, smooth=False)
    set_uv(ob, uv_vis(p))
    return ob, {"kind": "grass", "tufts": len(p["tufts"]), "flowers": len(p.get("flowers", []))}


# ============================================================================================ waterfall
def build_fall(p, parent):
    """the stream runs back-to-front over the ledge top and drops over the lip into the pool: a ribbon 0.03 wide,
    slightly convex, UV u across 0..1, v = distance along the flow x 10 (dg_waterfall scrolls v)."""
    F = p["fall"]
    xa, xb = F["x"]
    lip_h = F["lip"][0]
    path = [(F["source"], lip_h + 0.0015), (0.040, lip_h + 0.0015), (0.012, lip_h + 0.0015), (-0.003, lip_h + 0.0008),
            (-0.008, lip_h - 0.002), (-0.0115, lip_h - 0.008), (-0.0145, lip_h - 0.016), (-0.0175, lip_h - 0.025),
            (-0.021, lip_h - 0.033), (-0.0245, lip_h - 0.039), (-0.028, F["pool"][0] + 0.0015)]
    seg = [0.0] + list(np.cumsum([math.hypot(a[0] - b[0], a[1] - b[1]) for a, b in zip(path[:-1], path[1:])]))
    nu = 5
    verts, faces, uvs = [], [], []
    for i, ((d, h), s) in enumerate(zip(path, seg)):
        fall = max(0.0, min(1.0, (lip_h - h) / max(1e-6, lip_h - F["pool"][0])))
        w0, w1 = xa - 0.003 * fall, xb + 0.003 * fall
        for j in range(nu):
            u = j / (nu - 1)
            bulge = 0.0012 * math.sin(math.pi * u)
            # on the ledge top the bulge is upward, on the fall it bulges toward the viewer (-d)
            verts.append((w0 + (w1 - w0) * u, d - bulge * fall, h + bulge * (1 - fall)))
            uvs.append((u, s * 10.0))
    for i in range(len(path) - 1):
        for j in range(nu - 1):
            a = i * nu + j
            faces.append((a, a + 1, a + nu + 1, a + nu))
    ob = new_obj("waterfall", verts, faces, smooth=True, parent=parent)
    bm = bmesh.new(); bm.from_mesh(ob.data); bm.faces.ensure_lookup_table()
    up = sum((f.normal.z - f.normal.y) for f in bm.faces)
    if up < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    bm.to_mesh(ob.data); bm.free()
    lay = ob.data.uv_layers.new(name="UVMap")
    lv = np.array([l.vertex_index for l in ob.data.loops], int)
    lay.data.foreach_set("uv", np.array(uvs, np.float32)[lv].ravel())
    foam = bpy.data.objects.new("waterfallFoam", None); bpy.context.scene.collection.objects.link(foam)
    fx, fy, fz = F["foam3D"]                                # design (x, h, z)
    foam.parent = parent; foam.location = (fx, -fz, fy); foam.scale = (F["foamScale"],) * 3
    foam.empty_display_size = 0.02
    return ob, {"kind": "fall", "uv": F["uv"], "foam3D": F["foam3D"], "foamScale": F["foamScale"], "lengthArt": round(seg[-1], 4)}



# ============================================================================================ tents and banners
def hill_top(hill, x):
    return float(envelope(hill["silhouette3D"], [x])[0])


def build_tent(p, parent):
    """A-frame cloth tent: the gable (= silhouette3D, the drawing's triangle) faces +Z toward the viewer, the ridge runs
    back along -Z and sags 0.006 between the poles, a triangular doorway is recessed into the gable. Flat-shaded."""
    T = p["tent"]; hill = PIECES[p["onHill"]]
    a = np.array(p["silhouette3D"][:-1], float)        # x0,low  x0,eave  bend  apex  bend  x1,eave  x1,low
    pts = [tuple(v) for v in a]
    low = min(hill_top(hill, x) for x in np.linspace(a[:, 0].min(), a[:, 0].max(), 12)) - 0.006
    lowY = min(a[:, 1].min(), low)
    ring = [(x, lowY if y <= T["baseY"] - T["skirt"] + 1e-6 else y) for x, y in pts]
    if 0.5 * sum(ring[i][0] * ring[(i + 1) % len(ring)][1] - ring[(i + 1) % len(ring)][0] * ring[i][1] for i in range(len(ring))) < 0:
        ring = ring[::-1]
    door = poly_np(p["parts3D"]["tentDoor"])
    zG, zB = -T["zGable"], -T["zBack"]                 # d of gable and back
    sag = 0.006; base = T["baseY"]; apex = max(y for _, y in ring)
    rings = []
    verts, faces = [], []
    for d, s in ((zG, 0.0), ((zG + zB) / 2, sag), (zB, 0.0)):
        idx = []
        for x, y in ring:
            roof = max(0.0, (y - base) / (apex - base))
            idx.append(len(verts)); verts.append((x, d, y - s * roof))
        rings.append(idx)
    n = len(ring)
    bottom = [k for k in range(n) if ring[k][1] <= lowY + 1e-9 and ring[(k + 1) % n][1] <= lowY + 1e-9]
    for r0, r1 in zip(rings[:-1], rings[1:]):
        for k in range(n):
            if k in bottom:
                continue
            k2 = (k + 1) % n
            faces.append((r0[k], r0[k2], r1[k2], r1[k]))
    back = rings[-1]
    faces.append(tuple(reversed(back)))
    # gable with the door hole (CDT), then the recess
    V2, tris = cdt(np.array(ring), np.zeros((0, 2)), [np.vstack([door, door[:1]])])
    cen = np.array([V2[list(t)].mean(0) for t in tris])
    tris = [t for t, c in zip(tris, ~inside(cen, door)) if c]
    s0 = len(verts)
    verts += [(x, zG, y) for x, y in V2]
    faces += [tuple(s0 + k for k in t) for t in tris]
    rec = T["door"]["recess"]
    dfront = [len(verts) + k for k in range(len(door))]; verts += [(x, zG, y) for x, y in door]
    dback = [len(verts) + k for k in range(len(door))]; verts += [(x, zG + rec, y) for x, y in door]
    for k in range(len(door)):
        k2 = (k + 1) % len(door)
        faces.append((dfront[k], dback[k], dback[k2], dfront[k2]))
    faces.append(tuple(dback))
    ob = new_obj(p["id"], verts, faces, smooth=False, parent=parent)
    me = ob.data; me.validate(); me.update()
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.faces.ensure_lookup_table()
    gable = [f for f in bm.faces if abs(f.calc_center_median().y - zG) < 1e-6 and abs(f.normal.y) > 0.9]
    if gable and sum(f.normal.y for f in gable) > 0:          # the gable must face the viewer (-Y in Blender = +Z glTF)
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    bm.to_mesh(me); bm.free()
    # UV: door recess samples the door drawing; everything else the tent drawing outside the door
    door_rings = [r for _, s in shapes_of(p["id"], ("tentDoor",)) for r in s["rings"]]
    tent_fn = uv_vis(p, visible_region(p["id"], ("tentPhil", "tentIsrael"), extra_exclude=door_rings))
    door_fn = uv_vis(p, visible_region(p["id"], ("tentDoor",)))
    door_sheet = [(x / p["frontUV"]["scale"], y / p["frontUV"]["scale"] + p["frontUV"]["sheetY"]) for x, y in door]
    co = np.array([v.co[:] for v in me.vertices])
    uv_t, uv_d = tent_fn(co), door_fn(co)
    lay = me.uv_layers.new(name="UVMap")
    out = []
    for poly_ in me.polygons:
        c = poly_.center
        is_door = (zG + 1e-5 < c.y <= zG + rec + 1e-5)
        for li in poly_.loop_indices:
            vi = me.loops[li].vertex_index
            out.append(uv_d[vi] if is_door else uv_t[vi])
    lay.data.foreach_set("uv", np.array(out, np.float32).ravel())
    return ob, {"kind": "tent", "gableSheet": sheet_of(p, a[:, 0], a[:, 1]).round(4).tolist(),
                "doorSheet": np.array(door_sheet).round(4).tolist(), "skirtBottom3D": round(lowY, 4)}


def build_banner(p, parent):
    B = p["banner"]; pid = p["id"]
    px, by, pz = B["poleBase3D"]; d = -pz
    ph = B["poleHeight"]; rp = B["poleDiameter"] / 2
    z0 = by - 0.010; ztop = by + ph
    cl = poly_np(p["silhouette3D"])
    side = 1.0 if cl[:, 0].mean() > px else -1.0
    L = float(np.abs(cl[:, 0] - px).max())
    yc = float(cl[:, 1].mean())
    arm = bpy.data.armatures.new(pid + "_arm")
    rig = bpy.data.objects.new(pid, arm); bpy.context.scene.collection.objects.link(rig); rig.parent = parent
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode='EDIT')
    b0 = arm.edit_bones.new(pid + "_bPole"); b0.head = (px, d, z0); b0.tail = (px, d, ztop)
    b1 = arm.edit_bones.new(pid + "_bCloth1"); b1.head = (px, d, yc); b1.tail = (px + side * L / 2, d, yc)
    b2 = arm.edit_bones.new(pid + "_bCloth2"); b2.head = b1.tail; b2.tail = (px + side * L, d, yc)
    b1.parent = b0; b2.parent = b1; b2.use_connect = True
    for b in (b0, b1, b2):
        b.roll = 0.0
    bpy.ops.object.mode_set(mode='OBJECT')
    # pole: hexagonal shaft + knob (knob top = heightMax)
    verts, faces = [], []
    nseg = 6
    for z in (z0, ztop):
        for k in range(nseg):
            a = 2 * math.pi * k / nseg
            verts.append((px + rp * math.cos(a), d + rp * math.sin(a), z))
    for k in range(nseg):
        faces.append((k, (k + 1) % nseg, nseg + (k + 1) % nseg, nseg + k))
    tip = len(verts); verts.append((px, d, ztop + 0.006))
    for k in range(nseg):
        faces.append((nseg + k, nseg + (k + 1) % nseg, tip))
    pole = new_obj(pid + "_pole", verts, faces, smooth=True, parent=rig)
    set_uv(pole, uv_const(*SPEAR_SHAFT_UV))
    # cloth: the drawn swallow-tail outline in the XY plane (front UV), with interior points so the wave bends it
    I = grid_inside(cl, 0.017, 0.015, 0.004)
    V2, tris = cdt(resample(cl, 0.010, True), I)
    cv = [(x, d - 0.0005, y) for x, y in V2]
    m = len(cv)
    cv += [(x, d + 0.0005, y) for x, y in V2]
    cf = [tuple(t) for t in tris] + [tuple(reversed([k + m for k in t])) for t in tris]
    cloth = new_obj(pid + "_cloth", cv, cf, smooth=True, parent=rig)
    bm = bmesh.new(); bm.from_mesh(cloth.data); bm.faces.ensure_lookup_table()
    front = bm.faces[:len(tris)]
    if sum(f.normal.y for f in front) > 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    bm.to_mesh(cloth.data); bm.free()
    set_uv(cloth, uv_vis(p))
    w = [min(1.0, abs(x - px) / L) for x, _, _ in cv]
    for ob in (pole, cloth):
        for name in (pid + "_bPole", pid + "_bCloth1", pid + "_bCloth2"):
            ob.vertex_groups.new(name=name)
    for vi in range(len(pole.data.vertices)):
        pole.vertex_groups[pid + "_bPole"].add([vi], 1.0, 'REPLACE')
    for vi, s in enumerate(w):
        wp = max(0.0, 1 - s / 0.10)
        w1 = max(0.0, 1 - abs(s - 0.35) / 0.45) * (1 - wp)
        w2 = max(0.0, (s - 0.25) / 0.75) * (1 - wp)
        tot = wp + w1 + w2
        for name, val in ((pid + "_bPole", wp), (pid + "_bCloth1", w1), (pid + "_bCloth2", w2)):
            if val > 0:
                cloth.vertex_groups[name].add([vi], val / tot, 'REPLACE')
    for ob in (pole, cloth):
        mod = ob.modifiers.new("Armature", 'ARMATURE'); mod.object = rig
    # wave (loops: frame 1 == frame 49 at 24 fps = 2 s); the cloth swings about the vertical, in and out of the page
    act = bpy.data.actions.new(pid + "Wave")
    rig.animation_data_create(); rig.animation_data.action = act
    up = Vector((0, 0, 1))
    for bn, amp, lag in ((pid + "_bCloth1", 12.0, 0.0), (pid + "_bCloth2", 20.0, 1.1)):
        pb = rig.pose.bones[bn]; pb.rotation_mode = 'QUATERNION'
        axis = (rig.data.bones[bn].matrix_local.to_3x3().inverted() @ up).normalized()
        for f in range(1, 50, 4):
            ang = math.radians(amp) * math.sin(2 * math.pi * (f - 1) / 48 - lag)
            pb.rotation_quaternion = Quaternion(axis, ang)
            pb.keyframe_insert("rotation_quaternion", frame=f)
    return rig, {"kind": "banner", "poleBase3D": [px, by, pz], "poleTop": round(ztop + 0.006, 4),
                 "clothSide": "+x" if side > 0 else "-x"}


# ============================================================================================ pool and stones
def build_pool(p, parent, rock_uv):
    """the pool (node 'brook'): water film at 0.004 over the printed pool (the ground has a hole here), a low limestone
    rim round it and a few rim boulders on the left, outside David's stage band; rim and boulders use one rock texel."""
    poly = poly_np(p["geomSheet"][0])
    B = resample(poly, 0.008, True)
    I = grid_inside(poly, 0.013, 0.013, 0.005)
    V, T = cdt(B, I)
    water = new_obj("brook", np.column_stack([V, np.full(len(V), p["heightMax"])]), T, smooth=True, parent=parent)
    verts, faces = [], []
    prof = [(-0.0040, 0.0), (-0.0016, 0.0046), (0.0008, 0.0058), (0.0034, 0.0032)]   # (inward offset, height)
    pts = resample(poly, 0.0070, True)
    n = len(pts)
    for k, q in enumerate(pts):
        t = pts[(k + 1) % n] - pts[k - 1]; t /= np.linalg.norm(t)
        n_in = np.array([-t[1], t[0]])
        lowfall = q[1] > -0.040 and q[0] < -0.440          # where the waterfall lands the rim dips
        for off, hgt in prof:
            q2 = q + n_in * off
            verts.append((q2[0], q2[1], hgt * (0.45 if lowfall else 1.0)))
    m = len(prof)
    for k in range(n):
        for j in range(m - 1):
            a = k * m + j; b = ((k + 1) % n) * m + j
            faces.append((a, b, b + 1, a + 1))
    rim = new_obj("poolRim", verts, faces, smooth=True, parent=water)
    finish(rim)
    bm = bmesh.new(); bm.from_mesh(rim.data)
    if sum(f.normal.z for f in bm.faces) < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    bm.to_mesh(rim.data); bm.free()
    set_uv(rim, uv_const(*rock_uv))
    r = rng("poolBoulders")
    bverts, bfaces = [], []
    for (x, y, rad, h) in ((-0.512, -0.032, 0.012, 0.022), (-0.509, -0.128, 0.011, 0.018), (-0.505, -0.170, 0.010, 0.016),
                           (-0.482, -0.200, 0.009, 0.012), (-0.515, -0.082, 0.008, 0.013)):
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0)
        for v in bm.verts:
            j = 1 + 0.10 * noise.noise(v.co * 2.1 + Vector((x * 40, y * 40, 0)))
            lz = v.co.z * h * j
            v.co = Vector((x + v.co.x * rad * j, y + v.co.y * rad * 0.85 * j, max(-SINK, lz * 0.9 + h * 0.1)))
        s = len(bverts)
        bverts += [tuple(v.co) for v in bm.verts]; bfaces += [tuple(s + vv.index for vv in f.verts) for f in bm.faces]
        bm.free()
    bo = new_obj("poolBoulders", bverts, bfaces, smooth=True, parent=water)
    finish(bo)
    set_uv(bo, uv_const(*rock_uv))
    return water, {"kind": "water", "footprintSheet": poly.round(4).tolist(), "rim": "poolRim (0.0058 high, dips under the fall)",
                   "rimBoulders": 5}


def build_stones(p, parent):
    r = rng(p["id"])
    root = bpy.data.objects.new("fiveStones", None); bpy.context.scene.collection.objects.link(root); root.parent = parent
    su, sv = DES["stoneUV"]
    for k, (x, y) in enumerate(p["stonesSheet"]):
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=6, radius=1.0)
        rx, ry = 0.0068 * r.uniform(0.92, 1.08), 0.0056 * r.uniform(0.92, 1.08)
        rot = r.uniform(0, math.pi)
        hz = p["heightMax"] - 0.0035
        for v in bm.verts:
            j = 1 + 0.07 * noise.noise(v.co * 1.7 + Vector((k * 3.0, 0, 0)))
            lx, ly, lz = v.co.x * rx * j, v.co.y * ry * j, v.co.z * hz * j
            if lz < 0:
                lz *= 0.6
            v.co = Vector((x + lx * math.cos(rot) - ly * math.sin(rot), y + lx * math.sin(rot) + ly * math.cos(rot), 0.0035 + lz))
        me = bpy.data.meshes.new(f"stone{k + 1}"); bm.to_mesh(me); bm.free()
        for f in me.polygons:
            f.use_smooth = True
        ob = bpy.data.objects.new(f"stone{k + 1}", me); bpy.context.scene.collection.objects.link(ob); ob.parent = root
        set_uv(ob, uv_const(su, sv))
    return root, {"kind": "stones", "stonesSheet": p["stonesSheet"]}


def page_mat():
    m = bpy.data.materials.new("dg_page"); m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF"); b.inputs["Roughness"].default_value = 0.85
    return m


def water_mat(name="dg_water", col=(0.30, 0.78, 0.84, 1), alpha=0.42):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = col
    b.inputs["Alpha"].default_value = alpha
    b.inputs["Roughness"].default_value = 0.08
    try:
        m.surface_render_method = 'BLENDED'
    except Exception:
        m.blend_method = 'BLEND'
    return m


def rock_texel():
    """one clean limestone texel for the pool rim and rim boulders: inside ledgeL1's visible rock (not its grassy top),
    as far as possible from every printed line"""
    reg = visible_region("ledgeL1", regions=("rock",), extra_exclude=[r for _, s in shapes_of("ledgeL1", ("grass",)) for r in s["rings"]],
                         inset=0.012)
    idx = np.argwhere(reg.er)
    P = np.stack([reg.lo[0] + (idx[:, 1] + 0.5) * reg.RES, reg.lo[1] + (idx[:, 0] + 0.5) * reg.RES], 1)[::7]
    lines = [np.array(e["points"]) for e in DES["print"]["decor"]]
    dmin = np.full(len(P), 9.0)
    for L in lines:
        if len(L) > 1:
            dmin = np.minimum(dmin, line_dist(P, L)[0])
    k = int(dmin.argmax()); q = P[k]
    return (float(q[0]) + 0.5, float(q[1]) / ART_H), [round(float(q[0]), 4), round(float(q[1]), 4)], float(dmin[k])


# ============================================================================================ build
def mode_build():
    reset()
    sc = bpy.context.scene
    root = bpy.data.objects.new("desert", None); sc.collection.objects.link(root)
    lines, built = {}, {}
    B = {"mountain": build_mountain, "hill": build_hill, "army": build_army, "tent": build_tent, "banner": build_banner,
         "ledge": build_ledge, "grass": build_grass, "fall": build_fall}
    for pid, p in PIECES.items():
        if p["kind"] in B:
            built[pid], lines[pid] = B[p["kind"]](p, root)
            print("BUILT", pid, flush=True)
    rock_uv, rock_xy, rock_clear = rock_texel()
    built["brook"], lines["brook"] = build_pool(PIECES["brook"], root, rock_uv)
    built["fiveStones"], lines["fiveStones"] = build_stones(PIECES["fiveStones"], root)
    missing = [k for k in EXPECTED if k not in built]
    assert not missing, missing
    for pid, p in PIECES.items():
        if p.get("mapping") in ("front", "flow"):
            lines[pid].update({"mapping": p["mapping"], "frontUV": p["frontUV"], "region": p["region"], "group": p["group"]})
    pm, wm, fm = page_mat(), water_mat(), water_mat("dg_waterfall", (0.75, 0.93, 0.96, 1), 0.80)
    for ob in bpy.data.objects:
        if ob.type == 'MESH':
            ob.data.materials.clear()
            ob.data.materials.append(wm if ob.name == "brook" else fm if ob.name == "waterfall" else pm)
    tris = {ob.name: tri_count(ob) for ob in bpy.data.objects if ob.type == 'MESH'}
    total = sum(tris.values())
    print("DESERT_TRIS", total, json.dumps(tris))
    assert total <= MAX_TRIS, f"over budget: {total} > {MAX_TRIS}"
    bpy.ops.object.select_all(action='DESELECT')
    for ob in [root] + list(root.children_recursive):
        ob.select_set(True)
    bpy.context.view_layer.objects.active = root
    sc.render.fps = 24
    bpy.ops.export_scene.gltf(filepath=GLB, use_selection=True, export_yup=True, export_apply=False,
                              export_skins=True, export_animations=True, export_def_bones=False,
                              export_texcoords=True, export_normals=True, export_materials='EXPORT',
                              export_morph=False, export_anim_single_armature=False)
    groups = {}
    for pid, p in PIECES.items():
        groups.setdefault(p["group"], []).append(tris.get(pid, 0) + sum(v for k, v in tris.items() if k.startswith(pid + "_")))
    meta = {"generatedBy": "pipeline/dg_desert.py", "contract": "CONTRACT §14 (Valley of Elah, 2026-12-05)",
            "units": "art-width units. Front pieces: 3D (x, h, z); sheet = (x / scale + sheetX, h / scale + sheetY). "
                     "Ground pieces: sheet (x, ys), 3D (x, h, -ys).",
            "uv": {"rule": DES["uvRule"], "inset": INSET, "rimUV": list(rock_uv), "rimSheet": rock_xy,
                   "rimClearance": round(rock_clear, 4), "poleUV": list(SPEAR_SHAFT_UV), "stoneUV": DES["stoneUV"]},
            "nodes": {"waterfall": "flow-UV strip, material dg_waterfall", "waterfallFoam": "empty at the foot of the fall "
                      "(scale = DGFx size): DGFx.Play('waterfall_foam', it)", "brook": "pool water film (dg_water)",
                      "poolRim": "child of brook", "poolBoulders": "child of brook"},
            "tris": tris, "trisTotal": total, "trisByGroup": {k: sum(v) for k, v in groups.items()}, "pieces": lines}
    json.dump(meta, open(LINES, "w"), indent=1)
    render_id(built)
    print("BUILD_OK", GLB)


def render_id(built):
    """UV-space ID render in the page frame (1240 x 1754 px, design.json sheet.page): each front piece drawn where its UV0
    samples the scanned page, the pool at its top-down footprint, later print layers on top. Lets the Sheet role check
    print = 3D."""
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_WORKBENCH'
    sc.view_settings.view_transform = 'Standard'; sc.view_settings.look = 'None'
    sc.render.dither_intensity = 0.0; sc.display.render_aa = 'OFF'; sc.render.film_transparent = True
    sh = sc.display.shading; sh.light = 'FLAT'; sh.color_type = 'MATERIAL'
    sh.show_cavity = False; sh.show_shadows = False; sh.show_object_outline = False; sh.show_specular_highlight = False
    for ob in list(bpy.data.objects):
        ob.hide_render = True
    W, Hp = DESIGN["sheet"]["page"]
    art = DESIGN["sheet"]["art"]; px = art[2]
    order = [s["piece"] for s in SHAPES]
    layer = {pid: max(k for k, o in enumerate(order) if o == pid) if pid in order else len(order) for pid in EXPECTED}
    ids = {}
    skip = ("_pole", "_spears")
    for k, pid in enumerate(EXPECTED, start=1):
        col = (16 + (k % 15) * 16, 16 + ((k // 15) % 15) * 16, 64 + (k // 225) * 64)
        ids[pid] = {"id": k, "rgb": col}
        m = bpy.data.materials.new("id_" + pid); m.diffuse_color = (*[(c / 255.0) ** 2.2 for c in col], 1)
        z = 0.001 * layer[pid]
        for ob in [built[pid]] + list(built[pid].children_recursive):
            if ob.type != 'MESH' or ob.name.endswith(skip) or ob.name in ("poolRim", "poolBoulders", "waterfall"):
                continue
            me = ob.data
            if pid == "brook":
                verts = [(v.co.x, v.co.y, z) for v in me.vertices]
                faces = [tuple(p.vertices) for p in me.polygons]
            else:
                uv = np.zeros(len(me.loops) * 2); me.uv_layers[0].data.foreach_get("uv", uv); uv = uv.reshape(-1, 2)
                verts = [(u - 0.5, v * ART_H, z) for u, v in uv]
                faces = [tuple(p.loop_indices) for p in me.polygons]
            flat = new_obj("id_" + ob.name, verts, faces, smooth=False)
            flat.data.materials.append(m)
    cam = bpy.data.objects.new("IDcam", bpy.data.cameras.new("IDcam")); sc.collection.objects.link(cam); sc.camera = cam
    x_c = (W / 2 - art[0]) / px - 0.5
    y_c = (art[1] + art[3] - Hp / 2) / px
    cam.data.type = 'ORTHO'; cam.data.ortho_scale = Hp / px; cam.location = (x_c, y_c, 2.0); cam.rotation_euler = (0, 0, 0)
    cam.data.clip_start = 0.01; cam.data.clip_end = 10
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = W, Hp, 100
    sc.render.filepath = os.path.join(WORK, "desert_id.png"); bpy.ops.render.render(write_still=True)
    json.dump({"image": "desert_id.png", "size": [W, Hp], "pagePx": True, "art": art, "ids": ids,
               "space": "UV0 (page print frame); brook = top-down footprint; poles, spears, pool rim, rim boulders and the "
                        "waterfall strip (flow UV) omitted",
               "decode": "sRGB bytes ~ rgb (Standard view, no AA); 0 alpha = not sampled by the 3D"},
              open(os.path.join(WORK, "desert_id.json"), "w"), indent=1)


# ============================================================================================ verify
def stage_polys():
    return [np.array(pp) for pp in DES["stageBand"]["polygonsSheet"]]


def sil_rings(p):
    return p.get("silhouettes3D") or [p["silhouette3D"]]


def mode_verify():
    reset()
    bpy.ops.import_scene.gltf(filepath=GLB)
    obs = {o.name: o for o in bpy.data.objects}
    rep = {"missing": [k for k in EXPECTED + ["desert", "waterfallFoam"] if k not in obs], "fail": [], "warn": []}
    root = obs.get("desert")
    if root is not None and (root.parent is not None or any(abs(s - 1) > 1e-6 for s in root.scale)):
        rep["fail"].append("root transform")
    stages = stage_polys()
    tris = 0; heights = {}; uv_err = {}; sil_err = {}
    for pid in EXPECTED:
        o = obs.get(pid)
        if o is None:
            continue
        if o.parent is None or o.parent.name != "desert":
            rep["fail"].append(f"{pid} not a child of desert")
        p = PIECES[pid]
        meshes = [m for m in [o] + list(o.children_recursive) if m.type == 'MESH']
        zmax = 0.0; allco = []
        for m in meshes:
            co = np.array([(m.matrix_world @ v.co)[:] for v in m.data.vertices])   # Blender (x, d, h)
            tris += sum(len(q.vertices) - 2 for q in m.data.polygons)
            zmax = max(zmax, co[:, 2].max())
            ylo = PAGE_YS_MIN if p["group"] in ("brook", "fall") else PAPER[2]
            if (co[:, 0].min() < PAPER[0] or co[:, 0].max() > PAPER[1] or co[:, 1].min() < ylo or co[:, 1].max() > PAPER[3]):
                rep["fail"].append(f"{m.name} leaves the paper")
            hi = co[co[:, 2] > STAGE_CAP]
            if len(hi) and any(inside(hi[:, :2], s).any() for s in stages):
                rep["fail"].append(f"{m.name} rises above {STAGE_CAP} inside the stage band")
            near = co[(co[:, 1] < -FRONT_ZONE["zBeyond"]) & (co[:, 2] > STAGE_CAP)]
            if pid not in EXEMPT and len(near) and near[:, 2].max() > FRONT_ZONE["cap"] + 1e-4:
                rep["fail"].append(f"{m.name} rises {near[:, 2].max():.3f} at z > {FRONT_ZONE['zBeyond']}")
            if (p.get("mapping") == "front" and m.data.uv_layers and not m.name.endswith(("_pole", "_spears"))):
                uv = np.zeros(len(m.data.loops) * 2); m.data.uv_layers[0].data.foreach_get("uv", uv); uv = uv.reshape(-1, 2)
                lv = np.array([l.vertex_index for l in m.data.loops])
                co_r = np.array([(m.matrix_world @ v.co)[:] for v in m.data.vertices]) if m.name.endswith("_cloth") else co
                S = sheet_of(p, co_r[lv, 0], co_r[lv, 2])
                exp = np.stack([S[:, 0] + 0.5, S[:, 1] / ART_H], 1)
                q = np.stack([uv[:, 0] - 0.5, uv[:, 1] * ART_H], 1)
                outside = float((~region_of(pid).inside(q)).mean())
                vis = region_of(pid).inside(S, eroded=True)              # projected onto the visible drawing: not moved
                err = np.abs(uv - exp).max(1)[vis] if vis.any() else np.zeros(1)
                uv_err[pid] = {"err99": round(float(np.percentile(err, 99)), 4), "outsideVisibleDrawing": round(outside, 4)}
                if outside > 0.002 or np.percentile(err, 99) > 0.03:
                    rep["fail"].append(f"{m.name} UV: 99% err {np.percentile(err, 99):.4f}, outside its visible drawing {outside:.4f}")
            if p.get("mapping") == "front" and not m.name.endswith(("_pole", "_spears")):
                for poly_ in m.data.polygons:
                    vs = list(poly_.vertices)
                    for a_, b_ in zip(vs, vs[1:] + vs[:1]):
                        A_, B_ = co[a_], co[b_]
                        nn = max(3, int(np.linalg.norm(B_ - A_) / 0.001) + 2)
                        allco.append(A_[None] + np.linspace(0, 1, nn)[:, None] * (B_ - A_)[None])
        heights[pid] = round(float(zmax), 4)
        cap = CAP.get(pid, CAP.get(p["kind"], 1.0))
        if pid == "brook":
            cap = 0.025                                                 # rim boulders (outside the stage band)
        lim = min(cap, p["heightMax"] + 0.0025) if p["kind"] in FRONT_KINDS else cap
        if zmax > lim + 1e-4:
            rep["fail"].append(f"{pid} height {zmax:.4f} > {lim:.4f}")
        if p.get("mapping") == "front" and p["kind"] in ("mountain", "hill", "ledge", "army", "tent") and allco:
            co = np.vstack(allco)
            rings = sil_rings(p)
            xlo = min(min(q[0] for q in r) for r in rings); xhi = max(max(q[0] for q in r) for r in rings)
            xs = np.linspace(xlo + 0.002, xhi - 0.002, 60)
            b = 0.0015
            got = np.array([co[np.abs(co[:, 0] - x) < b, 2].max(initial=0) for x in xs])
            env = np.max([[envelope(r, np.linspace(x - b, x + b, 9)) for x in xs] for r in rings], axis=0)
            e = float(np.max(np.maximum(got - env.max(1), env.min(1) - got).clip(0)))
            sil_err[pid] = round(e, 4)
            if e > 0.012:
                rep["fail"].append(f"{pid} front silhouette off by {e:.4f}")
    anims = [a.name for a in bpy.data.actions]
    for b in [p["id"] for p in DES["pieces"] if p["kind"] == "banner"]:
        if not any(a.startswith(b + "Wave") for a in anims):
            rep["fail"].append(f"missing animation {b}Wave")
    wf = obs.get("waterfall")
    if wf is None or not wf.data.uv_layers:
        rep["fail"].append("waterfall strip missing or without UV")
    rep.update({"tris": tris, "budget": MAX_TRIS, "heights": heights, "uvErr99": uv_err, "silhouetteErr": sil_err,
                "actions": anims,
                "materials": sorted({s.material.name for o in bpy.data.objects if o.type == 'MESH' for s in o.material_slots if s.material})})
    if tris > MAX_TRIS:
        rep["fail"].append("over triangle budget")
    rep["pass"] = not rep["fail"] and not rep["missing"]
    json.dump(rep, open(os.path.join(WORK, "desert_verify.json"), "w"), indent=1)
    print("VERIFY", json.dumps(rep))


# ============================================================================================ preview

def load_rgba(path):
    img = bpy.data.images.load(path); w, h = img.size
    a = np.array(img.pixels[:], np.float32).reshape(h, w, 4)
    bpy.data.images.remove(img)
    return a


def image_from(a, name):
    h, w = a.shape[:2]
    out = bpy.data.images.new(name, w, h, alpha=True)
    out.pixels.foreach_set(a.astype(np.float32).ravel())
    out.filepath_raw = os.path.join(WORK, name + ".png"); out.file_format = 'PNG'; out.save()
    return out


def erase_lines(a, ink=None):
    """the app's line-erase, roughly: printed ink (from the line-art mock when given) filled from its neighbours."""
    h, w = a.shape[:2]
    if ink is None:
        ink = a[..., :3].max(2) < 0.62
    ink = ink | np.roll(ink, 1, 0) | np.roll(ink, -1, 0) | np.roll(ink, 1, 1) | np.roll(ink, -1, 1)
    rgb = a[..., :3].copy(); known = ~ink
    for _ in range(8):
        acc = np.zeros_like(rgb); cnt = np.zeros((h, w, 1), np.float32)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)):
            acc += np.roll(np.roll(rgb * known[..., None], dy, 0), dx, 1)
            cnt += np.roll(np.roll(known, dy, 0), dx, 1)[..., None]
        fill = (~known) & (cnt[..., 0] > 0)
        rgb[fill] = acc[fill] / cnt[fill]
        known = known | fill
    out = a.copy(); out[..., :3] = rgb
    return out


def srgb_to_lin(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def mat_tex(name, img, mapping=None, rough=0.85):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree
    b = nt.nodes.get("Principled BSDF"); b.inputs["Roughness"].default_value = rough
    try:
        b.inputs["Specular IOR Level"].default_value = 0.2
    except KeyError:
        pass
    tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = img; tex.extension = 'EXTEND'; tex.interpolation = 'Linear'
    if mapping:
        uvn = nt.nodes.new("ShaderNodeUVMap"); uvn.uv_map = "UVMap"
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Location"].default_value = (mapping[0], mapping[1], 0)
        mp.inputs["Scale"].default_value = (mapping[2], mapping[3], 1)
        nt.links.new(uvn.outputs[0], mp.inputs[0]); nt.links.new(mp.outputs[0], tex.inputs[0])
    nt.links.new(tex.outputs[0], b.inputs["Base Color"])
    return m


def place_actor(path, x, d, yaw, clip, frame):
    before = set(bpy.data.objects); acts_before = set(bpy.data.actions)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    acts = [a for a in bpy.data.actions if a not in acts_before and clip in a.name.lower()]
    print("ACTOR", os.path.basename(path), [a.name for a in acts])
    for o in new:
        if o.type == 'ARMATURE' and acts:
            o.animation_data_create()
            o.animation_data.action = acts[0]
            try:
                o.animation_data.action_slot = acts[0].slots[0]
            except Exception:
                pass
    for o in [o for o in new if o.parent is None]:
        o.rotation_mode = 'XYZ'; o.rotation_euler.z += math.radians(yaw)
        o.location.x += x; o.location.y += d
    return new


def waterfall_preview_mat():
    """Blender stand-in for dg_waterfall: turquoise sheet with white streaks along v (static frame)"""
    m = bpy.data.materials.new("prev_waterfall"); m.use_nodes = True; nt = m.node_tree
    b = nt.nodes.get("Principled BSDF"); b.inputs["Roughness"].default_value = 0.15
    uvn = nt.nodes.new("ShaderNodeUVMap"); uvn.uv_map = "UVMap"
    sep = nt.nodes.new("ShaderNodeSeparateXYZ"); nt.links.new(uvn.outputs[0], sep.inputs[0])
    wave = nt.nodes.new("ShaderNodeTexNoise"); wave.inputs["Scale"].default_value = 6.0
    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    mu = nt.nodes.new("ShaderNodeMath"); mu.operation = 'MULTIPLY'; mu.inputs[1].default_value = 9.0
    nt.links.new(sep.outputs[0], mu.inputs[0]); nt.links.new(mu.outputs[0], comb.inputs[0])
    md = nt.nodes.new("ShaderNodeMath"); md.operation = 'MULTIPLY'; md.inputs[1].default_value = 0.35
    nt.links.new(sep.outputs[1], md.inputs[0]); nt.links.new(md.outputs[0], comb.inputs[1])
    nt.links.new(comb.outputs[0], wave.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.45; ramp.color_ramp.elements[0].color = (0.18, 0.66, 0.78, 1)
    ramp.color_ramp.elements[1].position = 0.62; ramp.color_ramp.elements[1].color = (0.95, 0.99, 1.0, 1)
    nt.links.new(wave.outputs["Fac"], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], b.inputs["Base Color"])
    try:
        nt.links.new(ramp.outputs[0], b.inputs["Emission Color"]); b.inputs["Emission Strength"].default_value = 0.25
    except KeyError:
        pass
    b.inputs["Alpha"].default_value = 0.85
    try:
        m.surface_render_method = 'BLENDED'
    except Exception:
        m.blend_method = 'BLEND'
    return m


def mode_preview():
    reset()
    sc = bpy.context.scene
    bpy.ops.import_scene.gltf(filepath=GLB)
    desert = [o for o in bpy.data.objects if o.type == 'MESH']
    W, Hp = DESIGN["sheet"]["page"]
    art = DESIGN["sheet"]["art"]
    demo = load_rgba(os.path.join(ROOT, "docs/david-goliath/design/sheet-mock-demo-colour.png"))
    la = os.path.join(ROOT, "docs/david-goliath/design/sheet-mock-lineart.png")
    ink = load_rgba(la)[..., :3].max(2) < 0.6 if os.path.exists(la) else None
    er = erase_lines(demo, ink)
    # scene pieces: DGPaperLit-like albedo = lerp(scan, limestone #E3CB98, paper) (§14.4)
    baseF = np.array([0xE3, 0xCB, 0x98]) / 255.0
    mn = er[..., :3].min(2)
    t = np.clip((mn - 0.60) / 0.26, 0, 1); paper = (t * t * (3 - 2 * t))[..., None]
    front = er.copy(); front[..., :3] = er[..., :3] * (1 - paper) + baseF * paper
    img_front = image_from(front, "prev_front")
    img_chars = image_from(er, "prev_chars")
    # page ground: Design's baked limestone-and-grass ground with the pool hole (half res, page frame)
    img_ground = bpy.data.images.load(os.path.join(ROOT, "docs/david-goliath/design/ground-sand-demo.png"))
    mapping = (art[0] / W, (Hp - art[1] - art[3]) / Hp, art[2] / W, art[3] / Hp)
    m_des = mat_tex("prev_desert", img_front, mapping)
    m_fall = waterfall_preview_mat()
    m_pool = water_mat("prev_pool", (0.30, 0.80, 0.86, 1), 0.38)
    for o in desert:
        o.data.materials.clear()
        o.data.materials.append(m_pool if o.name == "brook" else m_fall if o.name == "waterfall" else m_des)
    px = art[2]
    x0, x1 = -art[0] / px - 0.5, (W - art[0]) / px - 0.5
    y1, y0 = (art[1] + art[3]) / px, (art[1] + art[3] - Hp) / px
    paper_ob = new_obj("paper", [(x0, y0, 0), (x1, y0, 0), (x1, y1, 0), (x0, y1, 0)], [(0, 1, 2, 3)], smooth=False)
    lay = paper_ob.data.uv_layers.new(name="UVMap")
    for li, uv in zip(range(4), [(0, 0), (1, 0), (1, 1), (0, 1)]):
        lay.data[li].uv = uv
    paper_ob.data.materials.append(mat_tex("prev_ground", img_ground, None, rough=0.95))
    tb = new_obj("table", [(-4, -4, -0.002), (4, -4, -0.002), (4, 5, -0.002), (-4, 5, -0.002)], [(0, 1, 2, 3)], smooth=False)
    tm = bpy.data.materials.new("table"); tm.use_nodes = True
    tm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.20, 0.13, 0.08, 1); tb.data.materials.append(tm)
    m_chr = mat_tex("prev_chars", img_chars, mapping, rough=0.7)
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", 'SUN')); sc.collection.objects.link(sun)
    sun.data.energy = 3.2; sun.data.angle = math.radians(3)
    sun.rotation_euler = (math.radians(42), math.radians(-22), math.radians(-30))
    sc.world = bpy.data.worlds.new("w"); sc.world.use_nodes = True
    bg = sc.world.node_tree.nodes["Background"]; bg.inputs[0].default_value = (0.62, 0.78, 0.95, 1); bg.inputs[1].default_value = 0.85
    for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        try:
            sc.render.engine = eng; break
        except TypeError:
            pass
    sc.view_settings.view_transform = 'Standard'
    try:
        sc.eevee.taa_render_samples = 24
    except AttributeError:
        pass
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.sensor_fit = 'VERTICAL'; cam.data.clip_start = 0.01; cam.data.clip_end = 30

    def shoot(name, eye, tgt, vfov, res, out):
        ex, ey, ez = eye; tx, ty, tz = tgt                       # design coords (x, y up, z toward the viewer)
        e = Vector((ex, -ez, ey)); g = Vector((tx, -tz, ty))
        cam.location = e; cam.rotation_euler = (g - e).to_track_quat('-Z', 'Y').to_euler()
        cam.data.angle_y = math.radians(vfov)
        sc.render.resolution_x, sc.render.resolution_y = res
        sc.render.filepath = os.path.join(out, name + ".png"); bpy.ops.render.render(write_still=True)

    def cast(layout):
        for o in [o for o in bpy.data.objects if o.get("dg_actor")]:
            bpy.data.objects.remove(o, do_unlink=True)
        for ch, (x, z, yaw, clip, fr) in layout.items():
            new = place_actor(os.path.join(ANIM, f"{ch}.glb"), x, -z, yaw, clip, fr)
            for o in new:
                o["dg_actor"] = 1
                if o.type == 'MESH':
                    for s in o.material_slots:
                        s.material = m_chr
        sc.frame_set(1)

    phone = ((-0.08, 0.95, 1.15), (-0.08, 0.05, -0.50), 55, (720, 1280))
    cast({"david": (-0.30, 0.10, 35, "idle", 1), "goliath": (0.22, -0.25, -35, "idle", 1)})
    shoot("desert_preview_phone", *phone, MODEL)
    shoot("desert_preview_right", (0.30, 0.90, 1.10), (0.10, 0.08, -0.55), 55, (720, 1280), MODEL)
    shoot("desert_preview_low", (0.15, 0.30, 0.95), (-0.05, 0.18, -0.30), 45, (1280, 720), MODEL)
    shoot("desert_preview_brook", (-0.16, 0.20, 0.42), (-0.46, 0.02, 0.06), 34, (1200, 900), MODEL)
    if os.environ.get("DG_DESERT_CLOSEUPS"):
        shoot("close_pano", (0.0, 0.55, -0.40), (0.0, 0.32, -1.35), 50, (1400, 800), WORK)
        shoot("close_ledgesL", (-0.05, 0.30, 0.10), (-0.36, 0.10, -0.75), 45, (1200, 900), WORK)
        shoot("close_ledgeR", (0.12, 0.30, -0.25), (0.36, 0.08, -0.80), 45, (1200, 900), WORK)
        shoot("close_s06", (-0.32 + 0.46, 0.14, 0.20 + 0.39), (-0.42, 0.04, 0.05), 40, (1280, 720), WORK)
    # the play's opening: both actors on their sheet marks (DGPreview phone_00.5)
    cast({"david": (DESIGN["characters"]["david"]["sheetX"], 0.0, 0, "idle", 1),
          "goliath": (DESIGN["characters"]["goliath"]["sheetX"], 0.0, 0, "idle", 1)})
    shoot("desert_preview_start", *phone, MODEL)
    for o in bpy.data.objects:
        if o.get("dg_actor"):
            o.hide_render = True
    cam.data.type = 'ORTHO'; cam.data.ortho_scale = 1.80
    cam.location = (0.0, 0.64, 3.0); cam.rotation_euler = (0, 0, 0)
    sc.render.resolution_x, sc.render.resolution_y = 1240, 1754
    sc.render.resolution_percentage = 50
    sc.render.filepath = os.path.join(MODEL, "desert_preview_topdown.png"); bpy.ops.render.render(write_still=True)
    print("PREVIEW_OK")


if __name__ == "__main__":
    {"build": mode_build, "verify": mode_verify, "preview": mode_preview}.get(MODE, lambda: None)()
    if MODE == "all":
        mode_build(); mode_verify(); mode_preview()
