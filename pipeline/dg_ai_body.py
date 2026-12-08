"""Swap a character's procedural body for an image-to-3D mesh (trial, 2026-12-07).

Called from dg_build.build_character when DG_AI_DIR is set and holds <ch>.glb. Everything downstream (one-sided UVs,
sheet ID render, line art, animation, Unity) keeps working because the new body carries the same things the old one
did: the rig's vertex groups, the per-face dg_piece / dg_region attributes, UVMap (page projection) and decal UVs.

How:
 1. import the mesh, turn it to face the viewer (design +Z = Blender -Y), scale it to the old body's height, place it
    on the old body, decimate to the triangle budget;
 2. pose the old rig (upper arms, forearms, thighs, in the frontal plane) so the old body overlaps the new mesh best;
 3. copy weights (barycentric) and piece / region (nearest face) from the posed old body to the new mesh;
 4. undo that pose on the new mesh with inverse linear-blend skinning, so it sits in the rig's rest pose and every
    existing animation still applies;
 5. keep the old parts the picture does not show (David's sling), drop rigid props the new mesh already contains
    (Goliath's helmet: its faces take the helmet bone, so the helmet still flies off in the fall).
Licence note: the Hunyuan3D-2.1 output used for the trial is under Tencent's licence (non-commercial / territory
limits) — trial only, not for a store build. See Hours 60-领域/JARVIS/主机-JARVIS.md.
"""
import math
import os
import bpy
import bmesh
from mathutils import Vector, Matrix, Quaternion
from mathutils.bvhtree import BVHTree

KEEP_PARTS = {"david": {"slingCords", "slingPouch"}, "goliath": set()}
COVERED_PROPS = {"david": set(), "goliath": {"helmetDome", "helmetGuard", "cheekGuardL", "cheekGuardR", "crest"}}
DECAL_PARTS = {"face", "beard", "moustache"}
DRAPES = {"cloak", "mantle", "shawl", "stole", "scarf", "cape", "sash"}
FIT = [("upperArmL", 40, 4), ("forearmL", 30, 5), ("upperArmR", 40, 4), ("forearmR", 30, 5),
       ("thighL", 12, 3), ("thighR", 12, 3)]
TRI_BUDGET = int(os.environ.get("DG_TRI_BUDGET", "20000"))   # 2026-12-07: phone budget raised via env


def _log(ch, msg):
    print(f"[{ch}] ai-body: {msg}", flush=True)


def _tris(o):
    return sum(len(p.vertices) - 2 for p in o.data.polygons)


def _source(G, ch, rig, bodyo, covered):
    """Old body + covered props in world rest coordinates: verts, weights, tris, tri -> (piece, region)."""
    verts, wts, tris, tri_key = [], [], [], []
    for o in [bodyo] + covered:
        me = o.data; M = o.matrix_world
        pid = [0] * len(me.polygons); rid = [0] * len(me.polygons)
        me.attributes["dg_piece"].data.foreach_get("value", pid)
        me.attributes["dg_region"].data.foreach_get("value", rid)
        names = {g.index: g.name for g in o.vertex_groups}
        base = len(verts)
        for v in me.vertices:
            verts.append(M @ v.co)
            if o is bodyo:
                w = {names[g.group]: g.weight for g in v.groups if g.weight > 1e-5} or {"root": 1.0}
            else:
                w = {o.parent_bone: 1.0}
            wts.append(w)
        keep = KEEP_PARTS.get(ch, set())
        for p in me.polygons:
            if o is bodyo and pid[p.index] and G["PIECE_TABLE"][pid[p.index] - 1][1] in keep:
                continue                                   # the sling is not in the picture: never a source
            vs = list(p.vertices)
            for k in range(1, len(vs) - 1):
                tris.append((base + vs[0], base + vs[k], base + vs[k + 1]))
                tri_key.append((pid[p.index], rid[p.index]))
    return verts, wts, tris, tri_key


def _skin_mats(rig):
    return {pb.name: pb.matrix @ pb.bone.matrix_local.inverted() for pb in rig.pose.bones}


def _blend(S, w):
    m = Matrix(((0, 0, 0, 0), (0, 0, 0, 0), (0, 0, 0, 0), (0, 0, 0, 0)))
    tot = 0.0
    for b, x in w.items():
        if b in S:
            m = m + S[b] * x; tot += x
    if tot < 1e-6:
        return Matrix.Identity(4)
    return m * (1.0 / tot)


def _posed(rig, verts, wts, idx=None):
    Mw = rig.matrix_world; Mi = Mw.inverted(); S = _skin_mats(rig)
    ids = range(len(verts)) if idx is None else idx
    return [Mw @ (_blend(S, wts[i]) @ (Mi @ verts[i])) for i in ids]


def _rot_bone_world_y(rig, name, deg):
    """Rotate a pose bone about the world Y axis (the viewing axis: arm up/down in the front view)."""
    pb = rig.pose.bones[name]; pb.rotation_mode = 'QUATERNION'
    pb.rotation_quaternion = Quaternion()
    bpy.context.view_layer.update()
    Mw3 = (rig.matrix_world @ pb.matrix).to_3x3().normalized()
    R = Matrix.Rotation(math.radians(deg), 3, 'Y')
    pb.rotation_quaternion = (Mw3.inverted() @ R @ Mw3).to_quaternion()
    bpy.context.view_layer.update()


def _import(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    new_names = [o.name for o in new]
    meshes = [o for o in new if o.type == 'MESH']
    for o in new:
        o.select_set(o in meshes)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    ai = bpy.context.view_layer.objects.active
    bpy.ops.object.parent_clear(type='CLEAR_KEEP_TRANSFORM')
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for n in new_names:
        o = bpy.data.objects.get(n)
        if o is not None and o != ai:
            bpy.data.objects.remove(o, do_unlink=True)
    ai.name = "ai_body"
    return ai


def _face_viewer(ch, ai):
    """Four yaw candidates; the front is the one that is wider than deep and whose feet point toward -Y."""
    me = ai.data
    best = None
    for yaw in (0, 90, 180, 270):
        R = Matrix.Rotation(math.radians(yaw), 3, 'Z')
        P = [R @ v.co for v in me.vertices]
        xs = [p.x for p in P]; ys = [p.y for p in P]; zs = [p.z for p in P]
        zmin, zmax = min(zs), max(zs); h = zmax - zmin
        w = max(xs) - min(xs); d = max(ys) - min(ys)
        cy = sum(ys) / len(ys)
        foot = [p.y for p in P if p.z < zmin + 0.04 * h]
        fy = (sum(foot) / len(foot) - cy) / h if foot else 0.0
        score = (w > d, -fy)
        _log(ch, f"yaw {yaw}: width {w:.3f} depth {d:.3f} feet {fy:+.3f}")
        if best is None or score > best[0]:
            best = (score, yaw)
    R = Matrix.Rotation(math.radians(best[1]), 4, 'Z')
    me.transform(R); me.update()
    _log(ch, f"facing: yaw {best[1]}")


def _place(ch, ai, verts):
    zs = [v.z for v in verts]; xs = [v.x for v in verts]; ys = [v.y for v in verts]
    oh = max(zs) - min(zs)
    me = ai.data
    P = [v.co for v in me.vertices]
    az = [p.z for p in P]; ax = [p.x for p in P]; ay = [p.y for p in P]
    s = oh / (max(az) - min(az))
    t = Vector(((max(xs) + min(xs)) / 2 - s * (max(ax) + min(ax)) / 2,
                (max(ys) + min(ys)) / 2 - s * (max(ay) + min(ay)) / 2,
                min(zs) - s * min(az)))
    me.transform(Matrix.Translation(t) @ Matrix.Scale(s, 4)); me.update()
    _log(ch, f"scale {s:.4f} -> height {oh:.4f}")


def _decimate(ch, ai, target):
    n = _tris(ai)
    if n > target:
        m = ai.modifiers.new("dec", 'DECIMATE'); m.ratio = target / n; m.use_collapse_triangulate = True
        bpy.context.view_layer.objects.active = ai
        bpy.ops.object.modifier_apply(modifier=m.name)
    bm = bmesh.new(); bm.from_mesh(ai.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ai.data); bm.free()
    for p in ai.data.polygons:
        p.use_smooth = True
    _log(ch, f"triangles {n} -> {_tris(ai)} (target {target})")


def _fit_pose(ch, rig, verts, wts, ai_bvh):
    """Coordinate search, one bone at a time, on the vertices that bone (and its children) mostly drive."""
    chain = {"upperArmL": ("upperArmL", "forearmL", "handL"), "forearmL": ("forearmL", "handL"),
             "upperArmR": ("upperArmR", "forearmR", "handR"), "forearmR": ("forearmR", "handR"),
             "thighL": ("thighL", "shinL", "footL", "toeL"), "thighR": ("thighR", "shinR", "footR", "toeR")}
    fingers = ("fingersL", "fingerTipsL", "thumbL", "fingersR", "fingerTipsR", "thumbR")
    result = {}
    for name, rng, step in FIT:
        side = name[-1]; is_arm = name.startswith(("upperArm", "forearm"))
        bones = set(chain[name]) | ({f for f in fingers if f.endswith(side)} if is_arm else set())
        idx = [i for i, w in enumerate(wts) if sum(x for b, x in w.items() if b in bones) > 0.5]
        if len(idx) > 1500:
            idx = idx[::len(idx) // 1500 + 1]

        def cost(deg):
            _rot_bone_world_y(rig, name, deg)
            P = _posed(rig, verts, wts, idx)
            d = 0.0
            for p in P:
                hit = ai_bvh.find_nearest(p)
                d += (hit[3] if hit[0] is not None else 1.0)
            return d / max(1, len(P))
        c0 = cost(0.0)
        best = (c0, 0.0)
        for k in range(-rng, rng + 1, step):
            c = cost(float(k))
            if c < best[0]:
                best = (c, float(k))
        fine = best[1]
        for k in (fine - step * 0.5, fine + step * 0.5):
            c = cost(k)
            if c < best[0]:
                best = (c, k)
        _rot_bone_world_y(rig, name, best[1])
        result[name] = best[1]
        _log(ch, f"fit {name}: {best[1]:+.1f} deg, mean gap {c0 * 1000:.2f} -> {best[0] * 1000:.2f} mm-units")
    return result


def swap(ch, rig, bodyo, props, path, G):
    sheetX = G["DESIGN"]["characters"][ch]["sheetX"]; sheetY = G["DESIGN"]["characters"][ch].get("sheetY", 0.0)
    to_design = G["to_design"]; INSET = G["INSET"]; ART_H = G["ART_H"]
    dec = G["DESIGN"]["faceDecals"][ch]["rectLocal"]
    PIECE = G["PIECE_TABLE"]
    bpy.context.view_layer.update()
    covered = [o for o in props if o.name.split("_", 1)[1] in COVERED_PROPS.get(ch, set())]
    kept_props = [o for o in props if o not in covered]
    verts, wts, tris, tri_key = _source(G, ch, rig, bodyo, covered)

    ai = _import(path)
    _face_viewer(ch, ai)
    _place(ch, ai, [verts[i] for t in tris for i in t])
    keep_tris = 0
    pid = [0] * len(bodyo.data.polygons)
    bodyo.data.attributes["dg_piece"].data.foreach_get("value", pid)
    keep_faces = [p.index for p in bodyo.data.polygons if pid[p.index] and PIECE[pid[p.index] - 1][1] in KEEP_PARTS.get(ch, set())]
    keep_tris = sum(len(bodyo.data.polygons[i].vertices) - 2 for i in keep_faces)
    prop_tris = sum(_tris(o) for o in kept_props)
    _decimate(ch, ai, int(os.environ.get(f"DG_TRI_BUDGET_{ch}", TRI_BUDGET)) - keep_tris - prop_tris - 50)

    me = ai.data
    ai_bvh = BVHTree.FromPolygons([v.co.copy() for v in me.vertices], [list(p.vertices) for p in me.polygons])
    pose = _fit_pose(ch, rig, verts, wts, ai_bvh)

    # ---- transfer from the posed old body
    P = _posed(rig, verts, wts)
    src = BVHTree.FromPolygons(P, tris)
    new_w = []
    rest_src = []                                      # rest-pose point on the OLD body -> page UV (no white patches)
    miss = 0
    for v in me.vertices:
        loc, nrm, ti, dist = src.find_nearest(v.co)
        if ti is None:
            new_w.append({"root": 1.0}); rest_src.append(None); miss += 1; continue
        a, b, c = (P[i] for i in tris[ti])
        # barycentric weights of loc in triangle abc
        v0, v1, v2 = b - a, c - a, loc - a
        d00, d01, d11 = v0.dot(v0), v0.dot(v1), v1.dot(v1)
        d20, d21 = v2.dot(v0), v2.dot(v1)
        den = d00 * d11 - d01 * d01 or 1e-12
        bv = (d11 * d20 - d01 * d21) / den; bw = (d00 * d21 - d01 * d20) / den; bu = 1 - bv - bw
        ra, rb, rc = (verts[i] for i in tris[ti])
        rest_src.append((ra * bu + rb * bv + rc * bw, (rb - ra).cross(rc - ra).normalized()))
        w = {}
        for i, f in zip(tris[ti], (bu, bv, bw)):
            f = max(0.0, f)
            for bn, x in wts[i].items():
                w[bn] = w.get(bn, 0.0) + x * f
        top = sorted(w.items(), key=lambda kv: -kv[1])[:4]
        s = sum(x for _, x in top) or 1.0
        new_w.append({bn: x / s for bn, x in top})
    face_key = []
    for p in me.polygons:
        loc, nrm, ti, dist = src.find_nearest(p.center)
        face_key.append(tri_key[ti] if ti is not None else (0, 0))

    # ---- clean-up (2026-12-07 v2): majority-vote regions, smooth weights, cloak follows the body not the arms
    nbr_f = [set() for _ in me.polygons]
    ek = {}
    for p in me.polygons:
        for e in p.edge_keys:
            ek.setdefault(e, []).append(p.index)
    for fs in ek.values():
        for f in fs:
            nbr_f[f].update(x for x in fs if x != f)
    for _ in range(4):
        nk = []
        for f, k in enumerate(face_key):
            cnt = {}
            for x in nbr_f[f]:
                cnt[face_key[x]] = cnt.get(face_key[x], 0) + 1
            best = max(cnt.items(), key=lambda kv: kv[1]) if cnt else (k, 0)
            nk.append(best[0] if best[1] >= 2 else k)
        face_key = nk
    nbr_v = [set() for _ in me.vertices]
    for e in me.edges:
        a_, b_ = e.vertices; nbr_v[a_].add(b_); nbr_v[b_].add(a_)
    for _ in range(3):
        sm = []
        for i, w in enumerate(new_w):
            acc = dict((bn, x * 2.0) for bn, x in w.items()); tot = 2.0
            for j in nbr_v[i]:
                for bn, x in new_w[j].items():
                    acc[bn] = acc.get(bn, 0.0) + x
                tot += 1.0
            top = sorted(((bn, x / tot) for bn, x in acc.items()), key=lambda kv: -kv[1])[:4]
            t = sum(x for _, x in top) or 1.0
            sm.append({bn: x / t for bn, x in top})
        new_w = sm
    RT = G["REGION_TABLE"]
    cloak_v = set()
    for p, (pc, rg) in zip(me.polygons, face_key):
        if rg and RT[rg - 1].split(".", 1)[-1] in DRAPES:   # 2026-12-08: any garment hanging off the shoulders
            cloak_v.update(p.vertices)
    BODY = {"root", "hips", "spine", "chest", "neck", "cloak"}
    for i in cloak_v:
        w = {bn: x for bn, x in new_w[i].items() if bn in BODY}
        t = sum(w.values())
        new_w[i] = {bn: x / t for bn, x in w.items()} if t > 1e-6 else {"cloak" if "cloak" in rig.data.bones else "chest": 1.0}
    _log(ch, f"clean-up: {len(cloak_v)} cloak verts pinned to the body")

    # ---- inverse skinning back to the rest pose
    Mw = rig.matrix_world; Mi = Mw.inverted(); S = _skin_mats(rig)
    for v, w in zip(me.vertices, new_w):
        v.co = Mw @ (_blend(S, w).inverted() @ (Mi @ v.co))
    me.update()
    for pb in rig.pose.bones:
        pb.rotation_quaternion = Quaternion(); pb.rotation_euler = (0, 0, 0)
    bpy.context.view_layer.update()

    # ---- attributes, groups, UVs (same formulas as build_character)
    a1 = me.attributes.new("dg_piece", 'INT', 'FACE'); a1.data.foreach_set("value", [k[0] for k in face_key])
    a2 = me.attributes.new("dg_region", 'INT', 'FACE'); a2.data.foreach_set("value", [k[1] for k in face_key])
    for i, w in enumerate(new_w):
        for bn, x in w.items():
            g = ai.vertex_groups.get(bn) or ai.vertex_groups.new(name=bn)
            g.add([i], x, 'REPLACE')
    ai.parent = rig; ai.matrix_parent_inverse = Matrix.Identity(4)
    me.transform(Matrix.Translation((-sheetX, 0, -sheetY))); me.update()
    bpy.context.view_layer.update()
    ai.matrix_world = Matrix.Translation((sheetX, 0, sheetY))
    bpy.context.view_layer.update()
    uv0 = me.uv_layers.get("UVMap") or me.uv_layers.new(name="UVMap")
    for L in list(me.uv_layers):
        if L.name not in ("UVMap",):
            me.uv_layers.remove(L)
    uv0 = me.uv_layers["UVMap"]; uv1 = me.uv_layers.new(name="decal")
    me.calc_normals_split() if hasattr(me, "calc_normals_split") else None
    vco = [to_design(v.co) for v in me.vertices]; vn = [to_design(v.normal) for v in me.vertices]
    uvs, dus = [], []
    off = Vector((sheetX, 0, sheetY))
    for p, n, rs in zip(vco, vn, rest_src):
        if rs is not None:                             # colour comes from the page where the OLD body was drawn
            q = to_design(rs[0] - off); m = to_design(rs[1])
            uvs.append((q.x + sheetX + 0.5 - m.x * INSET, (q.y + sheetY - m.y * INSET) / ART_H))
        else:
            uvs.append((p.x + sheetX + 0.5 - n.x * INSET, (p.y + sheetY - n.y * INSET) / ART_H))
        du = (p.x - dec[0]) / (dec[2] - dec[0]); dv = (p.y - dec[1]) / (dec[3] - dec[1])
        if p.z < 0.0 or n.z < 0.3:
            if abs(dv - 0.5) > 0.45:
                dv = 4.0 if dv > 0.5 else -3.0
            else:
                du = 4.0 if du > 0.5 else -3.0
        dus.append((du, dv))
    for poly, (pc, rg) in zip(me.polygons, face_key):
        dec_ok = pc and PIECE[pc - 1][1] in DECAL_PARTS
        for li in poly.loop_indices:
            vi = me.loops[li].vertex_index
            uv0.data[li].uv = uvs[vi]
            uv1.data[li].uv = dus[vi] if dec_ok else (-1.0, -1.0)
    me.uv_layers.active = uv0
    for L in me.uv_layers:
        L.active_render = (L.name == "UVMap")
    me.materials.clear()

    # ---- old body: keep only the parts the picture does not show, then join
    bm = bmesh.new(); bm.from_mesh(bodyo.data)
    keep = set(keep_faces)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.index not in keep], context='FACES')
    bm.to_mesh(bodyo.data); bm.free(); bodyo.data.update()
    name = bodyo.name
    bpy.ops.object.select_all(action='DESELECT')
    for m in list(bodyo.modifiers):
        bodyo.modifiers.remove(m)
    if len(bodyo.data.polygons):
        ai.select_set(True); bodyo.select_set(True)
        bpy.context.view_layer.objects.active = bodyo
        bpy.ops.object.join()
        newo = bodyo
    else:
        bpy.data.objects.remove(bodyo, do_unlink=True)
        newo = ai
    newo.name = name; newo.data.name = name
    bpy.context.view_layer.objects.active = newo; newo.select_set(True)
    bpy.ops.object.vertex_group_limit_total(group_select_mode='ALL', limit=4)
    bpy.ops.object.vertex_group_normalize_all(group_select_mode='ALL', lock_active=False)
    am = newo.modifiers.new("Armature", 'ARMATURE'); am.object = rig
    for o in covered:
        bpy.data.objects.remove(o, do_unlink=True)
    regions = sorted({G["REGION_TABLE"][r - 1] for _, r in face_key if r})
    _log(ch, f"done: body {_tris(newo)} tris (+props {prop_tris}), {miss} unmatched verts, pose {pose}, "
             f"regions {len(regions)}: {', '.join(x.split('.')[1] for x in regions)}")
    return newo, kept_props
