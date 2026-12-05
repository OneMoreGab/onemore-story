#!/usr/bin/env python3
"""David & Goliath art bible generator (Design role), redraw 2026-10-27.

Look: realistic-proportion cartoon (Pixar-like). Believable anatomy and head-to-body ratios, defined planes (jaw,
cheekbones, brow ridge, nose, collarbones, elbows, knees, ankles), real hands (four fingers + thumb), clothing with
thickness, hems and folds. NOT joined balloons. Plus a paper desert set (dunes, rocks, brook, five stones, two camps).

One parametric description drives everything this role delivers, so the numbers the Blender / Desert / Sheet roles
read and the pictures people look at cannot disagree:

  assets/david-goliath/design.json               proportions, bones (incl. finger bones), props, palette, sheet rects,
                                                 desert layout (CONTRACT §11)
  docs/david-goliath/design/*.svg + *.png        turnarounds (front / side / back), expressions, palette, line-up,
                                                 desert plan, AR mock, A4 sheet mocks, face decals, scan simulation

Checks (exit non-zero on failure): figures inside the art rectangle, David-Goliath gap, no colouring slivers,
decorative lines never cut a region, palette survives the app's line-erase, desert pieces clear of the character
drawings and of the flat stage, desert inside the art rectangle (except the brook strip), heights within caps.

Units: art-width units (1.0 = width of the sheet's art rectangle), Y up, ground y = 0, +X = viewer's right, +Z toward
the viewer. A character's L side is +X (it faces the viewer). Run:  python3 make_design.py [--quick]
Needs: shapely, numpy, Pillow, Google Chrome (headless, for SVG -> PNG).
"""
import json, math, os, subprocess, sys
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape
from shapely.geometry import Point, LineString, Polygon, box, MultiPolygon
from shapely.ops import unary_union, polylabel
from shapely import affinity

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
OUT_JSON = os.path.join(ROOT, "assets", "david-goliath", "design.json")
TIMELINE = os.path.join(ROOT, "assets", "david-goliath", "timeline.json")
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
QUICK = "--quick" in sys.argv

# ---------------------------------------------------------------------------------------------- sheet
PAGE = (1240, 1754)                       # A4 @ 150 dpi
ART = (120, 283, 1000, 1227)              # same art rect as the angel sheet -> capture code unchanged
MARKERS = [(62, 225), (1178, 225), (1178, 1568), (62, 1568)]
MARKER_SIZE = 64
PX = ART[2]                               # page px per art-width unit (1000)
ART_H = ART[3] / ART[2]                   # 1.227 art units tall
ART_BOTTOM_PX = ART[1] + ART[3]           # 1510: page row of y = 0 / z = 0
LINE_OUTER = 0.0045                       # 4.5 px silhouette / region border (erased by the app: <= 8 texels)
LINE_DETAIL = 0.0030                      # 3 px decorative interior lines (folds, fingers, scales)
LINE_FACE = 0.0022                        # 2.2 px printed face lines (for the child; the model wears decals)
MARGIN_MIN = 0.030                        # figure to art-rect edge (sides, top)
SHEET_Y = 0.015                           # figures stand 15 px above the art-rect bottom edge (closed outline under feet)
BOTTOM_MIN = 0.012
GAP_MIN = 0.040                           # David to Goliath, anywhere
REGION_MIN_D = 0.012                      # target: smallest colourable piece, inscribed circle diameter (12 px ~ 2 mm)
SLIVER_D = 0.006                          # anything visible below this is a defect
DESERT_CLEAR = 0.030                      # desert print to character print, minimum distance
INK = "#262019"
ARM_DEG = 45.0                            # rest A-pose, arms 45 deg below horizontal (§11; was 40, D2)

# palette: crayon tokens from DESIGN-DIRECTION where they fit, earth tones otherwise
PALETTE = {
    "david": {                                                     # 2026-12-05: black-haired East Asian youth (design 定稿)
        "skin":    ("#E8B58C", "皮肤", "skin"),
        "hair":    ("#4A2A14", "黑发", "black hair"),               # darkest brown that is not ink (chroma 54, L54)
        "tunic":   ("#4BA3E3", "外衣", "tunic"),                    # crayon sky
        "belt":    ("#E0453A", "腰带", "sash"),                     # red sash, wrapped twice
        "bag":     ("#C68B4E", "牧人袋", "shepherd bag"),           # 17:40
        "sandals": ("#A8693A", "凉鞋", "sandals"),
        "sling":   ("#D9A066", "机弦", "sling"),                    # 17:40
        "stone":   ("#B9B4AA", "石子", "stone"),
    },
    "goliath": {                                                   # 2026-12-05 (2nd pass): sheet hues, still mid-tone (L54)
        "skin":       ("#D29468", "皮肤", "skin"),
        "beard":      ("#9A7656", "胡子和头发", "beard and hair"),    # grey-brown
        "helmet":     ("#AEB3B8", "铁盔", "iron helmet"),            # steel grey (darker grey reads as ink)
        "crest":      ("#A8322A", "盔缨", "helmet crest"),           # dark red horsehair
        "armour":     ("#8B5A35", "皮甲", "leather cuirass"),        # dark-medium leather
        "belt":       ("#7A4A2A", "腰带和斜带", "belt and strap"),
        "bracers":    ("#86552F", "护臂", "leather bracers"),
        "kilt":       ("#94603A", "皮条裙", "leather strips"),
        "trousers":   ("#5E6E8E", "裤子", "trousers"),               # dark slate (neutral dark grey reads as ink)
        "greaves":    ("#AEB3B8", "护胫", "iron greaves"),           # 17:6
        "feet":       ("#7A4E33", "靴", "boots"),
        "cloak":      ("#8E7558", "斗篷", "wool cloak"),              # taupe-brown
        "spearShaft": ("#8A5A35", "枪杆", "spear shaft"),            # 17:7
        "spearHead":  ("#BFC7CF", "铁枪头", "iron spear head"),      # 17:7
        "shield":     ("#9C6E42", "盾牌", "shield"),
        "shieldRim":  ("#B88A45", "盾边", "shield rim"),
        "shieldBoss": ("#D6A64A", "盾心", "shield boss"),
    },
    "desert": {                                                    # 2026-12-05: Valley of Elah, rocky and grassy (§14)
        "rock":       ("#E3CB98", "石灰岩", "limestone"),
        "grass":      ("#8DC45A", "草", "grass"),
        "flower":     ("#FFD54A", "小花", "flowers"),
        "mountain":   ("#B6A6DE", "远山", "far mountains"),
        "hillIsrael": ("#A9D46B", "以色列山坡", "Israel hill"),
        "hillPhil":   ("#C9D86A", "非利士山坡", "Philistine hill"),
        "armyIsrael": ("#6E9BEF", "以色列军队", "Israel army"),
        "armyPhil":   ("#E0685E", "非利士军队", "Philistine army"),
        "tentPhil":   ("#E07B5A", "非利士帐篷", "Philistine tents"),
        "tentDoor":   ("#7A4E2D", "帐篷门", "tent door"),
        "flagIsrael": ("#2F62D6", "以色列旗", "Israel banner"),
        "flagPhil":   ("#C0392B", "非利士旗", "Philistine banner"),
        "water":      ("#4CC3D6", "瀑布和水潭", "waterfall and pool"),
        "pebbles":    ("#C9C3B6", "五块石子", "five smooth stones"),
    },
}
SHADE_TO = "#4A2C1E"


def ink_safe(hx):
    """The app treats a pixel as ink when max(rgb) < 175 and max-min < 45 (web/vision.js eraseLines)."""
    r, g, b = (int(hx[i:i + 2], 16) for i in (1, 3, 5))
    return not (max(r, g, b) < 175 and max(r, g, b) - min(r, g, b) < 45)


def mix(a, b, t):
    ca = [int(a[i:i + 2], 16) for i in (1, 3, 5)]; cb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02X}" for x, y in zip(ca, cb))


# ---------------------------------------------------------------------------------------------- geometry helpers
def cr(pts, closed=True, n=8):
    """Catmull-Rom spline through pts (smooth organic outlines instead of ellipses and capsules)."""
    P = list(pts)
    P = ([P[-1]] + P + [P[0], P[1]]) if closed else ([P[0]] + P + [P[-1]])
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for k in range(n):
            t = k / n; t2 = t * t; t3 = t2 * t
            out.append(tuple(0.5 * (2 * p1[j] + (-p0[j] + p2[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t2
                                    + (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t3) for j in (0, 1)))
    if not closed: out.append(P[-2])
    return out


def blob(pts, n=8):
    return Polygon(cr(pts, True, n)).buffer(0)


def mirror_blob(half, n=8):
    """half: points on the +X side from top-centre clockwise to bottom-centre; mirrored into a closed outline."""
    pts = half + [(-x, y) for x, y in reversed(half[1:-1])]
    return blob(pts, n)


def tube(ax, n=6, cap=0.6):
    """Limb from an axis polyline [(x, y, wl, wr)]: wl/wr = half-widths left/right of the travel direction."""
    L, R = [], []
    m = len(ax)
    for i, (x, y, wl, wr) in enumerate(ax):
        a = ax[max(i - 1, 0)]; b = ax[min(i + 1, m - 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]; l = math.hypot(dx, dy) or 1
        dx, dy = dx / l, dy / l
        L.append((x - dy * wl, y + dx * wl)); R.append((x + dy * wr, y - dx * wr))
        if i == 0: d0 = (dx, dy)
        if i == m - 1: d1 = (dx, dy)
    x0, y0, a0, b0 = ax[0]; x1, y1, a1, b1 = ax[-1]
    e0 = (x0 - d0[0] * cap * (a0 + b0) / 2, y0 - d0[1] * cap * (a0 + b0) / 2)
    e1 = (x1 + d1[0] * cap * (a1 + b1) / 2, y1 + d1[1] * cap * (a1 + b1) / 2)
    return blob(L + [e1] + list(reversed(R)) + [e0], n)


def along(S, d, t, off=0.0):
    """point at distance t along direction d from S, offset `off` along the left normal of d."""
    return (S[0] + d[0] * t - d[1] * off, S[1] + d[1] * t + d[0] * off)


def ell(cx, cy, rx, ry, rot=0):
    g = affinity.scale(Point(0, 0).buffer(1, 48), rx, ry)
    if rot: g = affinity.rotate(g, rot, origin=(0, 0))
    return affinity.translate(g, cx, cy)


def rrect(cx, cy, w, h, r):
    return box(cx - w / 2 + r, cy - h / 2 + r, cx + w / 2 - r, cy + h / 2 - r).buffer(r, 16)


def arc(cx, cy, r, a0, a1, n=24, ry=None):
    ry = r if ry is None else ry
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def mx(pts):
    return [(-x, y) for x, y in pts]


def polys(g):
    if g is None or g.is_empty: return []
    if isinstance(g, Polygon): return [g]
    return [p for p in getattr(g, "geoms", []) if isinstance(p, Polygon) and not p.is_empty]


class Fig:
    """A figure = ordered list of filled shapes (back to front) + decorative strokes + printed face lines."""
    def __init__(self):
        self.shapes = []      # (region, geom, tag)
        self.decor = []       # (LineString, width, parent_geom or None)
        self.face = []        # printed face strokes (LineString, width) - for the child, erased by the app
        self.ink = []         # filled ink geoms (pupils etc., concept art only)
        self.paint = []       # (geom, colour) drawn last (concept art / decals only, never printed)
        self.hidden = []      # dashed outlines

    def s(self, region, geom, tag=""):
        self.shapes.append((region, geom, tag)); return geom

    def d(self, pts, w=LINE_DETAIL, parent=None, smooth=True):
        p = cr(pts, False, 6) if smooth and len(pts) > 2 else pts
        l = LineString(p)
        if parent is not None:                  # keep both ends inside the region: a decorative line never splits it
            l = l.intersection(parent.buffer(-0.0045))
            ls = [g for g in ([l] if isinstance(l, LineString) else getattr(l, "geoms", [])) if isinstance(g, LineString) and g.length > 0.002]
            if not ls: return
            l = max(ls, key=lambda g: g.length)
        self.decor.append((l, w, parent))

    def fl(self, pts, w=LINE_FACE, smooth=True):
        p = cr(pts, False, 6) if smooth and len(pts) > 2 else pts
        self.face.append((LineString(p), w))

    def xform(self, fn):
        f = Fig()
        f.shapes = [(r, fn(g), t) for r, g, t in self.shapes]
        f.decor = [(fn(l), w, fn(p) if p is not None else None) for l, w, p in self.decor]
        f.face = [(fn(l), w) for l, w in self.face]
        f.ink = [fn(g) for g in self.ink]; f.hidden = [fn(g) for g in self.hidden]
        f.paint = [(fn(g), c) for g, c in self.paint]
        return f

    def translate(self, dx, dy=0):
        return self.xform(lambda g: affinity.translate(g, dx, dy))

    def mirrored(self):
        return self.xform(lambda g: affinity.scale(g, -1, 1, origin=(0, 0)))

    def silhouette(self):
        return unary_union([g for _, g, _ in self.shapes])


# ---------------------------------------------------------------------------------------------- David
# 2026-12-05 redesign (Hours 附件/onestoryalive-设计图/2026-12-05/david-定稿-6.5头身-C凉鞋.png): a young man of ~18,
# HEROIC 6.5 heads (head = total height / 6.5), broad shoulders, lean limbs, big hands, total height still 0.300.
#
# How the change is carried (one source, every role consistent): the 2026-10-27 build was sculpted (2D figure here,
# 3D cages in pipeline/dg_build.py) against the 5.55-head skeleton D0. That sculpt is kept as is and RETARGETED to the
# new skeleton D by linear blend skinning: every bone gets an affine map sculpt bone -> new bone (rotation + scale
# along the bone = length ratio, perpendicular scales RETARGET_PERP), and every point moves by its skin weights. The
# head bone scales uniformly (0.871), so the head is smaller and the face keeps its shape. dg_build.py applies the
# same maps to the 3D meshes (design.json characters.david.sculpt), this script to the 2D figure (print decor, face
# lines, region boxes, mocks).
D0 = dict(height=0.300, hairTop=0.3073, skullTop=0.294, chin=0.241, headHalfW=0.0198,
          eyeY=0.2672, browY=0.2722, noseY=0.2556, mouthY=0.2497, earY=(0.2575, 0.2705),
          neckBase=0.228, shoulder=(0.031, 0.220), upperArm=0.053, forearm=0.043, hand=0.031,
          chestY=0.205, waistY=0.178, hip=(0.016, 0.153), crotch=0.138, knee=(0.0185, 0.083), ankle=(0.018, 0.016),
          footLen=0.044, tunicHemY=0.096, beltY=(0.171, 0.182), sheetY=SHEET_Y)
D0["headsTall"] = round(D0["skullTop"] / (D0["skullTop"] - D0["chin"]), 2)
# second pass (coordinator, same night): the hair must stand 0.010-0.014 above the skull with the hair top at 0.300,
# so the cranium is 0.044 (chin 0.245, skull 0.289) instead of 0.0462: 6.8 skull-heads, 5.45 heads counting the hair
HEAD_H = 0.0440
HEAD_K = HEAD_H / (D0["skullTop"] - D0["chin"])                # 0.830: head bone scale, sculpt -> new
HEAD_KX, HEAD_KZ = 0.90, 0.87                                  # a little wider and deeper: rounder, friendlier face


def _head_map(y, hb0=D0["chin"] + 0.25 * (D0["skullTop"] - D0["chin"]), hb1=0.2450 + 0.25 * HEAD_H):
    return round(hb1 + (y - hb0) * HEAD_K, 4)


D = dict(height=0.300, hairTop=0.300, skullTop=_head_map(0.294), chin=_head_map(0.241), headHalfW=round(0.0198 * HEAD_KX, 4),
         eyeY=_head_map(0.2672), browY=_head_map(0.2722), noseY=_head_map(0.2556), mouthY=_head_map(0.2497),
         earY=(_head_map(0.2575), _head_map(0.2705)),
         neckBase=0.2360, shoulder=(0.034, 0.2280), upperArm=0.053, forearm=0.044, hand=0.034,
         chestY=0.2125, waistY=0.1870, hip=(0.0165, 0.1600), crotch=0.1450, knee=(0.0190, 0.0880), ankle=(0.018, 0.016),
         footLen=0.044, tunicHemY=None, beltY=None, sheetY=SHEET_Y)
D["headsTall"] = round(D["height"] / (D["skullTop"] - D["chin"]), 2)          # 6.5 (total height / head height)
D["headsTallSkull"] = round(D["skullTop"] / (D["skullTop"] - D["chin"]), 2)
# perpendicular scales per bone (in-plane normal, depth): broad chest and shoulders, lean legs, big hands
RETARGET_PERP = {"head": (HEAD_KX, HEAD_KZ), "jaw": (HEAD_KX, HEAD_KZ), "neck": (1.25, 1.15),
                 "chest": (1.30, 1.18), "spine": (1.14, 1.08), "hips": (1.00, 1.00),
                 "shoulderL": (1.08, 1.06), "shoulderR": (1.08, 1.06), "upperArmL": (1.85, 1.70), "upperArmR": (1.85, 1.70),
                 "forearmL": (1.62, 1.50), "forearmR": (1.62, 1.50),
                 "handL": (1.15, 1.15), "handR": (1.15, 1.15), "fingersL": (1.15, 1.15), "fingersR": (1.15, 1.15),
                 "fingerTipsL": (1.15, 1.15), "fingerTipsR": (1.15, 1.15), "thumbL": (1.15, 1.15), "thumbR": (1.15, 1.15),
                 "thighL": (1.42, 1.30), "thighR": (1.42, 1.30), "shinL": (1.55, 1.62), "shinR": (1.55, 1.62),
                 "slingCord1": (1.08, 1.08), "slingCord2": (1.08, 1.08), "slingPouch": (1.08, 1.08), "stone": (1.08, 1.08)}


def arm_axis(P, sd, deg=ARM_DEG):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    d = (sd * c, -s)
    S = (sd * P["shoulder"][0], P["shoulder"][1])
    E = along(S, d, P["upperArm"]); W = along(E, d, P["forearm"]); H = along(W, d, P["hand"])
    return S, E, W, H, d


def david_head_shapes(f, back=False):
    """Back hair, ears, head (jaw, cheekbones), front hair. Front view (back=True: seen from behind, unmirrored).
    2026-12-05: black side-part comb-over (part on HIS right = viewer's left), one smooth top volume swept to his
    left into a rounded wave, short sides and back. Sculpt coordinates (D0); build_david() retargets them."""
    # outer silhouette of the hair (front view): fuller on the viewer's right (the sweep), close on the part side
    hair_out = blob([(-0.0070, 0.3050), (0.0050, 0.3073), (0.0170, 0.3050), (0.0250, 0.2975), (0.0280, 0.2870),
                     (0.0246, 0.2770), (0.0222, 0.2700), (0.0214, 0.2600), (0.0185, 0.2560), (0.0, 0.2540),
                     (-0.0185, 0.2560), (-0.0212, 0.2600), (-0.0216, 0.2700), (-0.0220, 0.2790), (-0.0200, 0.2880),
                     (-0.0160, 0.2990)])
    if back:                                   # from behind: hair covers the whole head down to the nape (short fade)
        f.s("skin", box(-0.0085, 0.236, 0.0085, 0.256), "neck")
        for sx in (-1, 1):
            f.s("skin", ell(sx * 0.0215, 0.2640, 0.0041, 0.0074, sx * 8), "ear")
        nape = mirror_blob([(0, 0.2585), (0.0120, 0.2570), (0.0185, 0.2560), (0.0195, 0.2525), (0.0110, 0.2505), (0, 0.2500)])
        hb = f.s("hair", unary_union([affinity.scale(hair_out, -1, 1, origin=(0, 0)), nape]), "hair")
        f.d([(0.0090, 0.2990), (0.0020, 0.2930), (-0.0080, 0.2900), (-0.0170, 0.2860)], LINE_DETAIL, hb)   # crown sweep
        f.d([(-0.0150, 0.2700), (-0.0060, 0.2685), (0.0060, 0.2685), (0.0150, 0.2700)], LINE_DETAIL * 0.8, hb)  # fade line
        return
    for sx in (-1, 1):
        ear = ell(sx * 0.0215, 0.2640, 0.0041, 0.0074, sx * 8)
        f.s("skin", ear, "ear")
        f.d([(sx * 0.0205, 0.2685), (sx * 0.0222, 0.2660), (sx * 0.0215, 0.2610)], LINE_DETAIL, None)
    head = mirror_blob([(0, D0["skullTop"]), (0.0120, 0.2925), (0.0182, 0.2868), (0.0196, 0.2780), (0.0199, 0.2690),
                        (0.0193, 0.2620), (0.0170, 0.2545), (0.0122, 0.2462), (0.0058, 0.2418), (0, D0["chin"])])
    f.s("skin", head, "face")
    # hairline: short side on the part side (viewer's left), the swept wave comes down over his left temple
    hairline = [(-0.0225, 0.2640), (-0.0205, 0.2720), (-0.0185, 0.2800), (-0.0130, 0.2852), (-0.0050, 0.2866),
                (0.0040, 0.2858), (0.0120, 0.2828), (0.0178, 0.2785), (0.0205, 0.2725), (0.0225, 0.2640)]
    below = Polygon(cr(hairline, False, 6) + [(0.03, 0.2640), (0.03, 0.20), (-0.03, 0.20), (-0.03, 0.2640)]).buffer(0)
    front_hair = hair_out.intersection(box(-0.0232, 0.256, 0.0262, 1)).difference(below)
    hg = f.s("hair", front_hair, "hair")
    f.d([(-0.0118, 0.2868), (-0.0110, 0.2950), (-0.0080, 0.3030)], LINE_DETAIL, hg)                        # the parting
    f.d([(-0.0060, 0.3005), (0.0060, 0.3015), (0.0170, 0.2975), (0.0235, 0.2890)], LINE_DETAIL * 0.8, hg)   # sweep
    f.d([(-0.0030, 0.2935), (0.0080, 0.2945), (0.0170, 0.2900), (0.0215, 0.2830)], LINE_DETAIL * 0.8, hg)


def david_face_print(f):
    """Thin printed face for the child (the app's line-erase removes it; the model wears decals, §11).
    2026-12-05: big friendly cartoon eyes (decal ~1.5x the 2026-10-27 eyes), mole beside the nostril on his right."""
    for sx in (-1, 1):
        f.fl([(sx * 0.0035, 0.2728), (sx * 0.0088, 0.2752), (sx * 0.0142, 0.2738)], LINE_FACE * 1.4)       # brows
        f.fl([(sx * 0.0032, 0.2672), (sx * 0.0085, 0.2712), (sx * 0.0138, 0.2678)])                        # upper lid
        f.fl([(sx * 0.0040, 0.2652), (sx * 0.0085, 0.2626), (sx * 0.0130, 0.2655)], LINE_FACE * 0.7)      # lower lid
        f.ink.append(Point(sx * 0.0085, 0.2664).buffer(0.0019))                                          # iris
    f.ink.append(Point(-0.0046, 0.2568).buffer(0.0006))                                                  # mole
    f.fl([(0.0016, 0.2640), (0.0022, 0.2595), (0.0032, 0.2568), (0.0016, 0.2556)], LINE_FACE * 0.8)       # nose side
    f.fl([(-0.0030, 0.2560), (-0.0012, 0.2553), (0.0012, 0.2553), (0.0030, 0.2560)], LINE_FACE * 0.8)
    f.fl([(-0.0060, 0.2505), (-0.0020, 0.2490), (0.0020, 0.2490), (0.0060, 0.2505)], LINE_FACE * 1.1)     # smile
    f.fl([(-0.0022, 0.2474), (0.0022, 0.2474)], LINE_FACE * 0.7)                                           # lower lip


def david_hand_open(f, W, d, sd, region="skin"):
    """Relaxed open hand, fingers together, thumb in front (palm faces the thigh in A-pose)."""
    h = D0["hand"]
    o = sd                                      # left normal of d points up-out for sd=+1, down-in for sd=-1
    palm = tube([(*along(W, d, -0.002), 0.0046, 0.0044), (*along(W, d, 0.007), 0.0062, 0.0058),
                 (*along(W, d, 0.016), 0.0064, 0.0058), (*along(W, d, 0.024), 0.0055, 0.0050),
                 (*along(W, d, h - 0.001), 0.0040, 0.0036)], cap=0.7)
    thumb = tube([(*along(W, d, 0.003, o * 0.0045), 0.0026, 0.0026), (*along(W, d, 0.011, o * 0.0078), 0.0024, 0.0024),
                  (*along(W, d, 0.018, o * 0.0084), 0.0020, 0.0020)], cap=0.8)
    g = f.s(region, unary_union([palm, thumb]), "hand")
    for k in (-0.0030, 0.0002, 0.0032):          # finger separations: from the tip notch inward (one end only)
        f.d([along(W, d, h + 0.0005, k), along(W, d, h - 0.008, k * 1.05)], LINE_DETAIL * 0.8, g, smooth=False)
    f.d([along(W, d, 0.0155, -o * 0.0040), along(W, d, 0.0160, o * 0.0010)], LINE_DETAIL * 0.7, g, smooth=False)  # knuckles
    return g


def fist(f, C, d, sd, size, region="skin", tag="fist"):
    """Closed fist around a grip, knuckles toward the viewer. size = fist length along d."""
    w = size * 0.86
    pts = [along(C, d, -size * 0.50, 0), along(C, d, -size * 0.35, w * 0.52), along(C, d, size * 0.15, w * 0.56),
           along(C, d, size * 0.48, w * 0.40), along(C, d, size * 0.55, 0), along(C, d, size * 0.45, -w * 0.45),
           along(C, d, size * 0.05, -w * 0.55), along(C, d, -size * 0.40, -w * 0.48)]
    g = f.s(region, blob(pts), tag)
    for k in (-0.22, 0.02, 0.26):               # finger rows wrapped around the grip
        f.d([along(C, d, size * k, -w * 0.36), along(C, d, size * (k + 0.03), w * 0.02), along(C, d, size * k, w * 0.30)],
            LINE_DETAIL * 0.8, g)
    f.d([along(C, d, -size * 0.30, sd * w * 0.36), along(C, d, size * 0.20, sd * w * 0.28)], LINE_DETAIL * 0.8, g)  # thumb
    return g


def build_david_sculpt(back=False):
    """The 2026-10-27 sculpt (skeleton D0); build_david() retargets it to the new skeleton D."""
    f = Fig(); P = D0
    # legs (skin) with knees, calves, ankles
    for sd in (-1, 1):
        o, i = 1, 1
        hx, hy = sd * P["hip"][0], P["hip"][1]; kx, ky = sd * P["knee"][0], P["knee"][1]; ax_, ay = sd * P["ankle"][0], P["ankle"][1]
        def w(out, inn): return (out, inn) if sd > 0 else (inn, out)   # tube goes down: left normal = +X
        ax = [(hx, hy, *w(0.0165, 0.0115)), (sd * 0.0180, 0.122, *w(0.0135, 0.0098)), (sd * 0.0185, 0.098, *w(0.0105, 0.0085)),
              (kx, ky, *w(0.0088, 0.0078)), (sd * 0.0190, 0.068, *w(0.0094, 0.0086)), (sd * 0.0188, 0.055, *w(0.0092, 0.0077)),
              (sd * 0.0183, 0.036, *w(0.0068, 0.0058)), (ax_, ay + 0.002, *w(0.0053, 0.0050))]
        leg = f.s("skin", tube(ax), "leg")
        f.d([(kx - 0.0040, ky + 0.0010), (kx, ky - 0.0022), (kx + 0.0040, ky + 0.0010)], LINE_DETAIL * 0.8, leg)   # knee cap
        f.d([(sd * 0.0270, 0.0700), (sd * 0.0262, 0.0560)], LINE_DETAIL * 0.7, leg, smooth=False)                  # calf
    for sd in (-1, 1):                          # feet in sandals, toes toward the viewer
        fx = sd * 0.0192
        foot = mirror_blob([(0, 0.0170), (0.0050, 0.0168), (0.0072, 0.0120), (0.0088, 0.0050), (0.0092, 0.0010), (0, -0.0004)])
        foot = affinity.translate(affinity.rotate(foot, -sd * 6, origin=(0, 0.01)), fx, 0)
        f.s("skin", foot, "foot")
        sole = foot.intersection(box(-1, -1, 1, 0.0074)).union(
            LineString([(fx - 0.0072, 0.0118), (fx + 0.0072, 0.0118)]).buffer(0.0021).intersection(foot))
        f.s("sandals", sole, "sandal")
        for k in (-0.0045, -0.0015, 0.0015, 0.0045):
            f.d([(fx + k, 0.0072), (fx + k * 1.05, 0.0044)], LINE_DETAIL * 0.7, foot, smooth=False)          # toes
    # neck + trapezius
    f.s("skin", mirror_blob([(0, 0.2470), (0.0085, 0.2465), (0.0090, 0.2370), (0.0120, 0.2300), (0.0220, 0.2268),
                             (0.0200, 0.2250), (0, 0.2240)]), "neck")
    arms = {sd: arm_axis(P, sd) for sd in (-1, 1)}
    # arms: deltoid, biceps, elbow, forearm, wrist (skin)
    for sd, (S, E, W, H, d) in arms.items():
        o = 1 if sd > 0 else -1               # left normal of d: up-out for +X arm, down-in for -X arm
        def ww(out, inn): return (out, inn) if sd > 0 else (inn, out)
        ax = [(*along(S, d, -0.004), *ww(0.0090, 0.0068)), (*along(S, d, 0.008), *ww(0.0098, 0.0076)),
              (*along(S, d, 0.026), *ww(0.0074, 0.0084)), (*along(S, d, 0.046), *ww(0.0064, 0.0066)),
              (*E, *ww(0.0060, 0.0062)), (*along(E, d, 0.010), *ww(0.0074, 0.0068)), (*along(E, d, 0.026), *ww(0.0058, 0.0054)),
              (*W, *ww(0.0047, 0.0045))]
        arm = f.s("skin", tube(ax), "arm")
        f.d([along(E, d, -0.003, o * 0.0035), along(E, d, 0.001, o * 0.0010), along(E, d, 0.0045, o * 0.0030)],
            LINE_DETAIL * 0.7, arm)                                                                              # elbow
    # tunic: knee-length, belted, with hem thickness and folds
    tunic = mirror_blob([(0, 0.2280), (0.0080, 0.2312), (0.0170, 0.2300), (0.0280, 0.2262), (0.0335, 0.2210),
                         (0.0312, 0.2040), (0.0310, 0.1920), (0.0283, 0.1790), (0.0300, 0.1680), (0.0336, 0.1400),
                         (0.0362, 0.1150), (0.0384, 0.0975), (0.0280, 0.0950), (0.0100, 0.0942), (0, 0.0940)])
    if back:
        tunic = mirror_blob([(0, 0.2335), (0.0080, 0.2330), (0.0170, 0.2305), (0.0280, 0.2262), (0.0335, 0.2210),
                             (0.0312, 0.2040), (0.0310, 0.1920), (0.0283, 0.1790), (0.0300, 0.1680), (0.0336, 0.1400),
                             (0.0362, 0.1150), (0.0384, 0.0975), (0.0280, 0.0950), (0.0100, 0.0942), (0, 0.0940)])
    tg = f.s("tunic", tunic, "tunic")
    f.d([(-0.0370, 0.1010), (-0.0200, 0.0990), (0.0, 0.0985), (0.0200, 0.0990), (0.0370, 0.1010)], LINE_DETAIL * 0.8, None)  # hem
    for x0, x1, y0 in ((-0.016, -0.022, 0.166), (-0.004, -0.006, 0.164), (0.010, 0.013, 0.165), (0.022, 0.030, 0.160)):
        f.d([(x0, y0), ((x0 + x1) / 2 + 0.001, (y0 + 0.104) / 2), (x1, 0.104)], LINE_DETAIL * 0.8, tg)         # skirt folds
    if not back:
        f.d([(-0.0075, 0.2290), (-0.0030, 0.2235), (0.0030, 0.2235), (0.0075, 0.2290)], LINE_DETAIL, tg)        # neckline
        f.d([(-0.0140, 0.2120), (-0.0060, 0.2060), (0.0010, 0.1950)], LINE_DETAIL * 0.7, tg)                     # chest fold
    else:
        f.d([(-0.0010, 0.2280), (0.0, 0.2100), (0.0010, 0.1880)], LINE_DETAIL * 0.7, tg)                         # back seam
    # short sleeves with a hem
    for sd, (S, E, W, H, d) in arms.items():
        o = 1 if sd > 0 else -1
        def ww(out, inn): return (out, inn) if sd > 0 else (inn, out)
        sl = f.s("tunic", tube([(*along(S, d, -0.006), *ww(0.0098, 0.0080)), (*along(S, d, 0.010), *ww(0.0100, 0.0082)),
                                (*along(S, d, 0.023), *ww(0.0090, 0.0088))], cap=0.15), "sleeve")
        f.d([along(S, d, 0.019, o * 0.0080), along(S, d, 0.0205, 0), along(S, d, 0.019, -o * 0.0078)], LINE_DETAIL * 0.8, sl)
    # hands: right (−X) closes on the sling cords, left (+X) open
    S, E, W, H, d = arms[-1]
    fc = along(W, d, 0.0115)
    rf = fist(f, fc, d, -1, 0.0215)
    S2, E2, W2, H2, d2 = arms[1]
    david_hand_open(f, W2, d2, 1)
    # sash belt with a knot and hanging ends at his left hip
    belt = tunic.intersection(box(-1, P["beltY"][0], 1, P["beltY"][1]))
    bg = f.s("belt", belt, "sash")
    knot = f.s("belt", unary_union([ell(0.0130, 0.1770, 0.0062, 0.0054),        # 2026-12-05: knot nearer the front, ends long
                                    tube([(0.0098, 0.1720, 0.0050, 0.0050), (0.0093, 0.1580, 0.0056, 0.0056), (0.0094, 0.1400, 0.0054, 0.0054)], cap=0.4),
                                    tube([(0.0190, 0.1720, 0.0048, 0.0048), (0.0235, 0.1620, 0.0052, 0.0052), (0.0266, 0.1490, 0.0050, 0.0050)], cap=0.4)]),
               "sashKnot")
    f.d([(-0.026, 0.1765), (-0.010, 0.1772), (0.010, 0.1760)], LINE_DETAIL * 0.7, bg)
    # shepherd's bag: strap from right shoulder to the left hip, bag at the front of the left hip
    strap = LineString(cr([(-0.0240, 0.2285), (-0.0080, 0.2100), (0.0140, 0.1890), (0.0215, 0.1740), (0.0262, 0.1520)], False, 6)).buffer(0.0054, cap_style=2)
    f.s("bag", strap.intersection(tunic.buffer(0.0015)), "strap")
    if not back:
        bag = mirror_blob([(0, 0.0130), (0.0100, 0.0122), (0.0128, 0.0050), (0.0122, -0.0060), (0.0080, -0.0105), (0, -0.0112)])
        bag = affinity.translate(bag, 0.0365, 0.1450)            # 2026-12-05: hangs at the side of the left hip
        bgg = f.s("bag", bag, "bag")
        f.d(cr([(0.0250, 0.1510), (0.0305, 0.1460), (0.0365, 0.1445), (0.0425, 0.1460), (0.0480, 0.1510)], False, 6), LINE_DETAIL, bgg, smooth=False)
        f.d([(0.0365, 0.1445), (0.0365, 0.1405)], LINE_DETAIL * 0.8, bgg, smooth=False)            # toggle
    # sling: two cords from the fist to the pouch (one colourable band), pouch, stone
    cx, cy = fc[0], fc[1] - 0.0080
    cords = Polygon([(cx - 0.0020, cy), (cx + 0.0020, cy), (cx + 0.0068, 0.0840), (cx - 0.0068, 0.0840)]).buffer(0.0008)
    f.s("sling", cords, "slingCords")
    f.d([(cx, cy - 0.003), (cx, 0.0870)], LINE_DETAIL * 0.6, cords, smooth=False)
    pouch = mirror_blob([(0, 0.0090), (0.0080, 0.0085), (0.0120, 0.0020), (0.0100, -0.0050), (0.0050, -0.0080), (0, -0.0085)])
    f.s("sling", affinity.translate(pouch, cx, 0.0770), "slingPouch")
    f.s("stone", ell(cx, 0.0780, 0.0058, 0.0050), "stone")
    david_head_shapes(f, back)
    if not back:
        david_face_print(f)
    return f, arms, fc


# ---------------------------------------------------------------------------------------------- David retarget (2026-12-05)
DAVID_FISTS = {-1: True, 1: False}
DAVID_HEAD_DEPTH = 0.046


def david_extra(fc):
    cx_, cy_ = fc
    return {"slingCord1": ((cx_, cy_ - 0.008), (cx_, 0.110), "handR", 0, 0),
            "slingCord2": ((cx_, 0.110), (cx_, 0.0855), "slingCord1", 0, 0),
            "slingPouch": ((cx_, 0.0855), (cx_, 0.0685), "slingCord2", 0, 0),
            "stone": ((cx_, 0.0780), (cx_, 0.0980), "root", 0.004, 0.004)}


def bone_frame(h, t):
    """Orthonormal frame (a along the bone, n = a x z', z' = depth axis made perpendicular); a as column 0."""
    import numpy as np
    a = np.asarray(t, float) - np.asarray(h, float); L = float(np.linalg.norm(a))
    a = a / L
    ref = np.array([0.0, 0.0, 1.0]) if abs(a[2]) < 0.9 else np.array([0.0, 1.0, 0.0])
    z = ref - a * a.dot(ref); z /= np.linalg.norm(z)
    n = np.cross(a, z)
    return np.stack([a, n, z], 1), L


def retarget_maps(B0, B1, perp):
    """bone -> (h0, A, h1) with p' = h1 + A (p - h0): the sculpt bone's frame mapped onto the new bone's frame, scaled
    along the bone by the length ratio and across it by perp[bone] (default 1, 1). Same math as dg_build.retarget."""
    import numpy as np
    out = {}
    for b in B1:
        h0, t0 = np.array(B0[b]["head"], float), np.array(B0[b]["tail"], float)
        h1, t1 = np.array(B1[b]["head"], float), np.array(B1[b]["tail"], float)
        R0, L0 = bone_frame(h0, t0); R1, L1 = bone_frame(h1, t1)
        kn, kz = perp.get(b, (1.0, 1.0))
        A = R1 @ np.diag([L1 / L0, kn, kz]) @ R0.T
        out[b] = (h0, A, h1)
    return out


_RT = {}


def david_rig():
    """(sculpt bones, new bones, maps) for David, computed once."""
    if _RT:
        return _RT["B0"], _RT["B1"], _RT["maps"]
    import numpy as np
    f0, arms0, fc0 = build_david_sculpt()
    B0 = bones_for(D0, arms0, DAVID_FISTS, david_extra(fc0), DAVID_HEAD_DEPTH)
    arms1 = {sd: arm_axis(D, sd) for sd in (-1, 1)}
    core = bones_for(D, arms1, DAVID_FISTS, {}, DAVID_HEAD_DEPTH * HEAD_K)
    m = retarget_maps(B0, core, RETARGET_PERP)
    h0, A, h1 = m["handR"]

    def mh(xy, z=0.0):
        q = h1 + A @ (np.array([xy[0], xy[1], z]) - h0); return (float(q[0]), float(q[1])), float(q[2])
    ex1 = {}
    for n, (hd_, tl, par, z0, z1) in david_extra(fc0).items():
        (a, za), (b, zb) = mh(hd_, z0), mh(tl, z1)
        ex1[n] = (a, b, par, za, zb)
    B1 = bones_for(D, arms1, DAVID_FISTS, ex1, DAVID_HEAD_DEPTH * HEAD_K)
    _RT.update(B0=B0, B1=B1, maps=retarget_maps(B0, B1, RETARGET_PERP), fc0=fc0, fc1=mh(fc0)[0])
    return _RT["B0"], _RT["B1"], _RT["maps"]


def david_warp_xy(x, y):
    """2D linear-blend skinning of a sculpt point (z = 0) to the new skeleton; weights by distance to the bones."""
    import numpy as np
    B0, B1, maps = david_rig()
    p = np.array([x, y, 0.0])
    ws, qs = [], []
    for b, (h0, A, h1) in maps.items():
        if b in ("root", "jaw"):
            continue
        a, c = np.array(B0[b]["head"][:2]), np.array(B0[b]["tail"][:2])
        ab = c - a; L2 = float(ab.dot(ab))
        t = 0.0 if L2 < 1e-10 else min(1.0, max(0.0, float((p[:2] - a).dot(ab)) / L2))
        d = float(np.linalg.norm(p[:2] - (a + ab * t)))
        ws.append(1.0 / (d + 0.0015) ** 4); qs.append(h1 + A @ (p - h0))
    ws = np.array(ws) / sum(ws)
    q = (np.array(qs) * ws[:, None]).sum(0)
    return float(q[0]), float(q[1])


def david_warp(g):
    from shapely.ops import transform
    return transform(lambda xs, ys, zs=None: tuple(zip(*[david_warp_xy(a, b) for a, b in zip(
        (xs if hasattr(xs, "__iter__") else [xs]), (ys if hasattr(ys, "__iter__") else [ys]))])), g)


def build_david(back=False):
    """David on the new skeleton: the sculpt figure retargeted (david_warp). Returns (figure, arms, fist centre)."""
    f0, _, _ = build_david_sculpt(back)
    david_rig()
    f = f0.xform(david_warp)
    dec = []                                    # the head shrank: keep decorative lines 4.5 px inside their region again
    for l, w, parent in f.decor:
        if parent is not None:
            c = l.intersection(parent.buffer(-0.0045))
            ls = [g for g in ([c] if isinstance(c, LineString) else getattr(c, "geoms", [])) if isinstance(g, LineString) and g.length > 0.002]
            if not ls:
                continue
            l = max(ls, key=lambda g: g.length)
        dec.append((l, w, parent))
    f.decor = dec
    return f, {sd: arm_axis(D, sd) for sd in (-1, 1)}, _RT["fc1"]


# ---------------------------------------------------------------------------------------------- Goliath
# A giant warrior from Gath, 7.4 heads (skull), massive shoulders and chest. Total 0.80 to the top of the crest.
G = dict(height=0.800, crestTop=0.800, helmetTop=0.768, skullTop=0.746, chin=0.645, headHalfW=0.040,
         eyeY=0.699, browY=0.707, noseY=0.683, mouthY=0.667, earY=(0.680, 0.708),
         neckBase=0.628, shoulder=(0.092, 0.603), upperArm=0.138, forearm=0.112, hand=0.082,
         chestY=0.540, waistY=0.452, hip=(0.050, 0.380), crotch=0.350, knee=(0.054, 0.209), ankle=(0.052, 0.040),
         footLen=0.112, kiltHemY=0.285, armourHemY=0.430, beltY=(0.436, 0.470), sheetY=SHEET_Y,
         shieldR=0.066, spearX=None)
G["headsTall"] = round(G["skullTop"] / (G["skullTop"] - G["chin"]), 2)


def goliath_face_print(f):
    for sx in (-1, 1):
        f.fl([(sx * 0.0060, 0.7060), (sx * 0.0170, 0.7095), (sx * 0.0290, 0.7075)], LINE_FACE * 2.0)     # heavy brows
        f.fl([(sx * 0.0080, 0.6995), (sx * 0.0160, 0.7020), (sx * 0.0245, 0.6995)], LINE_FACE * 1.1)
        f.fl([(sx * 0.0095, 0.6975), (sx * 0.0165, 0.6962), (sx * 0.0230, 0.6978)], LINE_FACE * 0.8)
        f.ink.append(Point(sx * 0.0165, 0.6990).buffer(0.0030))
    f.fl([(0.0040, 0.6990), (0.0058, 0.6900), (0.0085, 0.6840), (0.0060, 0.6815)], LINE_FACE * 1.1)          # broad nose
    f.fl([(-0.0060, 0.6815), (-0.0030, 0.6800), (0.0030, 0.6800), (0.0060, 0.6815)], LINE_FACE)
    f.fl([(-0.0110, 0.6655), (-0.0040, 0.6640), (0.0040, 0.6640), (0.0110, 0.6655)], LINE_FACE * 1.4)       # frown line


def goliath_head_shapes(f, back=False, face=True):
    """2026-12-05 (Hours 设计图 goliath-三视图-v3): dark iron bowl helmet with cheek guards and a neck guard, a tall
    dark-red horsehair crest running FRONT-TO-BACK (seen from the front: a tall narrow plume), long grey-brown beard
    and moustache, a few wisps of hair below the helmet. Numbers match pipeline/dg_build.py build_helmet / build_beard."""
    P = G
    crest = mirror_blob([(0, 0.8000), (0.0120, 0.7990), (0.0178, 0.7930), (0.0180, 0.7800), (0.0165, 0.7640), (0, 0.7600)])
    cg = f.s("crest", crest, "crest")
    for k in (-0.008, 0.0, 0.008):
        f.d([(k, 0.7660), (k * 1.1, 0.7950)], LINE_DETAIL, cg, smooth=False)
    guard = mirror_blob([(0, 0.7300), (0.0420, 0.7280), (0.0490, 0.7100), (0.0540, 0.6880), (0.0510, 0.6780), (0, 0.6780)])
    if back:
        f.s("skin", mirror_blob([(0, 0.6900), (0.0280, 0.6880), (0.0300, 0.6400), (0.0450, 0.6280), (0.0700, 0.6250),
                                 (0.0680, 0.6180), (0, 0.6150)]), "neck")
        f.s("beard", mirror_blob([(0, 0.6790), (0.0380, 0.6770), (0.0420, 0.6560), (0.0300, 0.6420), (0, 0.6400)]), "hairBack")
        for sx in (-1, 1):
            f.s("skin", ell(sx * 0.0420, 0.6930, 0.0060, 0.0120, sx * 6), "ear")
        gg = f.s("helmet", unary_union([guard, mirror_blob([(0, 0.7700), (0.0300, 0.7660), (0.0450, 0.7480), (0.0480, 0.7250), (0, 0.7200)])]), "helmetBack")
        f.d([(-0.046, 0.7120), (-0.020, 0.7080), (0.020, 0.7080), (0.046, 0.7120)], LINE_DETAIL, gg)
        return
    f.s("helmet", guard.difference(box(-0.040, 0, 0.040, 1)), "_neckGuard")
    for sx in (-1, 1):                          # wisps of hair below the helmet, behind the cheek guards
        f.s("beard", blob([(sx * 0.0420, 0.7080), (sx * 0.0500, 0.7060), (sx * 0.0540, 0.6850), (sx * 0.0500, 0.6650),
                           (sx * 0.0440, 0.6700), (sx * 0.0410, 0.6900)]), "hairWisps")
        ear = f.s("skin", ell(sx * 0.0420, 0.6930, 0.0060, 0.0120, sx * 6), "ear")
    head = mirror_blob([(0, 0.7460), (0.0240, 0.7430), (0.0360, 0.7320), (0.0395, 0.7150), (0.0405, 0.6990),
                        (0.0398, 0.6860), (0.0378, 0.6720), (0.0330, 0.6600), (0.0230, 0.6500), (0.0110, 0.6455), (0, 0.6450)])
    hg = f.s("skin", head, "face")
    # long beard: covers jaw and chin and hangs onto the chest; moustache over the mouth
    beard = mirror_blob([(0, 0.6720), (0.0120, 0.6735), (0.0260, 0.6790), (0.0360, 0.6840), (0.0395, 0.6740),
                         (0.0385, 0.6520), (0.0320, 0.6250), (0.0220, 0.6050), (0.0100, 0.5960), (0, 0.5950)])
    mouth_hole = mirror_blob([(0, 0.6690), (0.0090, 0.6680), (0.0110, 0.6640), (0.0070, 0.6605), (0, 0.6600)])
    bg = f.s("beard", beard.difference(mouth_hole), "beard")
    for k in (-0.022, -0.011, 0.0, 0.011, 0.022):
        f.d([(k, 0.6520), (k * 1.04, 0.6300), (k * 0.85, 0.6080)], LINE_DETAIL * 0.8, bg)                    # beard locks
    must = mirror_blob([(0, 0.6760), (0.0080, 0.6775), (0.0180, 0.6735), (0.0260, 0.6640), (0.0200, 0.6650),
                        (0.0100, 0.6690), (0, 0.6700)])
    f.s("beard", must, "moustache")
    # iron bowl helmet: brow band, ridge, cheek guards down the sides of the face
    dome = mirror_blob([(0, 0.7680), (0.0250, 0.7650), (0.0400, 0.7540), (0.0465, 0.7370), (0.0478, 0.7200),
                        (0.0440, 0.7140), (0, 0.7130)])
    dg = f.s("helmet", dome, "helmetDome")
    f.d([(-0.0472, 0.7240), (-0.020, 0.7255), (0.020, 0.7255), (0.0472, 0.7240)], LINE_DETAIL, dg)
    for sx in (-1, 1):
        cgd = f.s("helmet", blob([(sx * 0.0290, 0.7150), (sx * 0.0470, 0.7160), (sx * 0.0480, 0.6950), (sx * 0.0440, 0.6740),
                                  (sx * 0.0360, 0.6700), (sx * 0.0300, 0.6800), (sx * 0.0285, 0.7000)]), "cheekGuard")
        f.d([(sx * 0.0340, 0.7080), (sx * 0.0410, 0.7080), (sx * 0.0400, 0.6820)], LINE_DETAIL * 0.8, cgd)
    if face:
        goliath_face_print(f)


def build_goliath(back=False):
    """2026-12-05 costume: leather cuirass with a diagonal strap and shoulder guards, wide belt, leather strips
    (pteruges) over dark trousers, long bracers, dark greaves, heavy boots, long wool cloak at the back."""
    f = Fig(); P = G
    arms = {sd: arm_axis(P, sd) for sd in (-1, 1)}
    # cloak first (behind everything in the front view; on top in the back view)
    cloak = mirror_blob([(0, 0.6450), (0.0850, 0.6330), (0.1150, 0.6050), (0.1220, 0.5200), (0.1240, 0.4400),
                         (0.1320, 0.3600), (0.1400, 0.2800), (0.1500, 0.1700), (0.1100, 0.1520), (0, 0.1480)])
    if not back:
        f.s("cloak", cloak, "cloak")
    # spear (behind the right fist) first so the fist overlaps it
    S, E, W, H, d = arms[-1]
    grip = along(W, d, 0.030)
    sx = grip[0]; P["spearX"] = round(sx, 4)
    shaft = f.s("spearShaft", box(sx - 0.0095, 0.030, sx + 0.0095, 0.836), "spearShaft")
    f.d([(sx + 0.0030, 0.090), (sx + 0.0035, 0.300)], LINE_DETAIL * 0.7, shaft, smooth=False)               # wood grain
    f.d([(sx - 0.0030, 0.520), (sx - 0.0030, 0.760)], LINE_DETAIL * 0.7, shaft, smooth=False)
    f.s("spearShaft", rrect(sx, 0.840, 0.0260, 0.0160, 0.004), "spearCollar")
    head = blob([(sx, 0.9550), (sx + 0.0120, 0.9300), (sx + 0.0200, 0.8950), (sx + 0.0140, 0.8620), (sx + 0.0050, 0.8480),
                 (sx - 0.0050, 0.8480), (sx - 0.0140, 0.8620), (sx - 0.0200, 0.8950), (sx - 0.0120, 0.9300)])
    hgx = f.s("spearHead", head, "spearHead")
    f.d([(sx, 0.8600), (sx, 0.9400)], LINE_DETAIL, hgx, smooth=False)                                      # mid-rib
    f.s("spearHead", blob([(sx - 0.0085, 0.0310), (sx + 0.0085, 0.0310), (sx + 0.0040, 0.0120), (sx, 0.0030), (sx - 0.0040, 0.0120)]), "spearButt")
    # legs in dark trousers, knees, then greaves; heavy boots
    for sd in (-1, 1):
        def w(out, inn): return (out, inn) if sd > 0 else (inn, out)
        hx = sd * P["hip"][0]; kx, ky = sd * P["knee"][0], P["knee"][1]
        ax = [(hx, 0.330, *w(0.0400, 0.0300)), (sd * 0.0530, 0.280, *w(0.0360, 0.0275)), (sd * 0.0545, 0.240, *w(0.0300, 0.0240)),
              (kx, ky, *w(0.0245, 0.0215)), (sd * 0.0550, 0.170, *w(0.0275, 0.0235)), (sd * 0.0545, 0.130, *w(0.0255, 0.0205)),
              (sd * 0.0530, 0.080, *w(0.0190, 0.0160)), (sd * 0.0520, 0.050, *w(0.0160, 0.0145))]
        leg = f.s("trousers", tube(ax), "leg")
        f.d([(sd * 0.050, 0.278), (sd * 0.054, 0.236)], LINE_DETAIL * 0.8, leg, smooth=False)                  # trouser fold
    for sd in (-1, 1):
        bx = sd * 0.0545
        boot = mirror_blob([(0, 0.0640), (0.0185, 0.0630), (0.0215, 0.0400), (0.0270, 0.0150), (0.0280, 0.0030), (0, -0.0010)])
        boot = affinity.translate(affinity.rotate(boot, -sd * 5, origin=(0, 0.02)), bx, 0)
        bt = f.s("feet", boot, "boot")
        f.d([(bx - 0.012, 0.030), (bx, 0.026), (bx + 0.012, 0.030)], LINE_DETAIL * 0.8, bt)                    # toe cap
    for sd in (-1, 1):                          # dark metal greaves from the knee to the ankle, shin ridge
        gx = sd * 0.0545
        gv = mirror_blob([(0, 0.2050), (0.0210, 0.2010), (0.0295, 0.1700), (0.0270, 0.1250), (0.0200, 0.0800),
                          (0.0175, 0.0560), (0, 0.0530)])
        gv = affinity.translate(gv, gx, 0)
        gg = f.s("greaves", gv, "greave")
        f.d([(gx, 0.1880), (gx + sd * 0.002, 0.1300), (gx, 0.0650)], LINE_DETAIL, gg)
    # pteruges: leather strips hanging from the belt over the trousers
    kilt = mirror_blob([(0, 0.4400), (0.0860, 0.4400), (0.0920, 0.3900), (0.0990, 0.3350), (0.1030, 0.2880),
                        (0.0700, 0.2850), (0.0300, 0.2850), (0, 0.2850)])
    kg = f.s("kilt", kilt, "pteruges")
    for x0 in (-0.080, -0.053, -0.0185, 0.0185, 0.053, 0.080):
        f.d([(x0 * 0.96, 0.425), (x0 * 1.0, 0.360), (x0 * 1.06, 0.292)], LINE_DETAIL * 0.9, kg)
    # arms: massive deltoids, biceps, elbows, forearms (skin), long leather bracers
    for sd, (S, E, W, H, d) in arms.items():
        o = 1 if sd > 0 else -1
        def ww(out, inn): return (out, inn) if sd > 0 else (inn, out)
        ax = [(*along(S, d, -0.012), *ww(0.0290, 0.0230)), (*along(S, d, 0.020), *ww(0.0300, 0.0255)),
              (*along(S, d, 0.065), *ww(0.0250, 0.0275)), (*along(S, d, 0.115), *ww(0.0200, 0.0215)),
              (*E, *ww(0.0190, 0.0195)), (*along(E, d, 0.030), *ww(0.0230, 0.0215)), (*along(E, d, 0.070), *ww(0.0180, 0.0165)),
              (*W, *ww(0.0150, 0.0140))]
        arm = f.s("skin", tube(ax), "arm")
        f.d([along(S, d, 0.050, -o * 0.012), along(S, d, 0.085, -o * 0.016)], LINE_DETAIL * 0.8, arm, smooth=False)       # biceps
        br = f.s("bracers", tube([(*along(E, d, 0.012), *ww(0.0225, 0.0210)), (*along(E, d, 0.045), *ww(0.0235, 0.0220)),
                                  (*along(E, d, 0.080), *ww(0.0195, 0.0182)), (*along(W, d, 0.002), *ww(0.0168, 0.0160))], cap=0.1), "bracer")
        for t in (0.030, 0.060, 0.090):
            f.d([along(E, d, t, o * 0.014), along(E, d, t + 0.003, -o * 0.013)], LINE_DETAIL * 0.7, br, smooth=False)
    # neck + trapezius
    f.s("skin", mirror_blob([(0, 0.6700), (0.0270, 0.6690), (0.0300, 0.6450), (0.0450, 0.6340), (0.0760, 0.6250),
                             (0.0700, 0.6150), (0, 0.6100)]), "neck")
    # leather cuirass, sleeveless, to the hips under the belt
    coat = mirror_blob([(0, 0.6300 if not back else 0.6420), (0.0300, 0.6380), (0.0600, 0.6330), (0.0850, 0.6230), (0.0980, 0.6000),
                        (0.1000, 0.5600), (0.0975, 0.5250), (0.0890, 0.4900), (0.0830, 0.4500), (0.0850, 0.4300), (0, 0.4300)])
    if not back:
        coat = coat.difference(mirror_blob([(0, 0.6420), (0.0240, 0.6400), (0.0180, 0.6200), (0, 0.6120)]))  # neck opening
    ag = f.s("armour", coat, "cuirass")
    if not back:
        for sxx in (-1, 1):                     # pectoral edge, ab line
            f.d([(sxx * 0.012, 0.552), (sxx * 0.045, 0.545), (sxx * 0.075, 0.560)], LINE_DETAIL * 0.9, ag)
        f.d([(0, 0.590), (0, 0.475)], LINE_DETAIL * 0.8, ag, smooth=False)
    # shoulder guards: three overlapping plates over each deltoid
    for sd, (S, E, W, H, d) in arms.items():
        def ww(out, inn): return (out, inn) if sd > 0 else (inn, out)
        o = 1 if sd > 0 else -1
        sg = f.s("armour", tube([(*along(S, d, -0.022), *ww(0.0360, 0.0280)), (*along(S, d, 0.010), *ww(0.0370, 0.0300)),
                                 (*along(S, d, 0.040), *ww(0.0340, 0.0300))], cap=0.25), "shoulderGuard")
        for t in (-0.004, 0.020):
            f.d([along(S, d, t, o * 0.034), along(S, d, t + 0.006, 0), along(S, d, t, -o * 0.026)], LINE_DETAIL, sg)
    # diagonal strap: his right shoulder (viewer's left) to his left hip
    strap = LineString(cr([(-0.0700, 0.6260), (-0.0300, 0.5800), (0.0200, 0.5200), (0.0700, 0.4600)], False, 6)).buffer(0.0100, cap_style=2)
    f.s("belt", strap.intersection(coat.buffer(0.002)), "strap")
    # wide belt with a buckle plate
    belt = coat.buffer(0.004).intersection(box(-1, P["beltY"][0], 1, P["beltY"][1]))
    blt = f.s("belt", belt, "belt")
    if not back:
        f.d([(-0.011, P["beltY"][0] + 0.006), (-0.011, P["beltY"][1] - 0.006), (0.011, P["beltY"][1] - 0.006),
             (0.011, P["beltY"][0] + 0.006), (-0.011, P["beltY"][0] + 0.006)], LINE_DETAIL, blt, smooth=False)
    # fists: right around the spear, left behind the shield grip
    fist(f, grip, d, -1, 0.046)
    S2, E2, W2, H2, d2 = arms[1]
    lgrip = along(W2, d2, 0.030)
    fist(f, lgrip, d2, 1, 0.046)
    if not back:
        sc = along(W2, d2, 0.006)
        f.s("shieldRim", Point(sc).buffer(P["shieldR"], 64), "shieldRim")
        f.s("shield", Point(sc).buffer(P["shieldR"] - 0.0110, 64), "shield")
        f.d(arc(*sc, P["shieldR"] - 0.026, 0, 360, 48), LINE_DETAIL, None, smooth=False)                    # embossed ring
        f.s("shieldBoss", Point(sc).buffer(0.0170, 48), "shieldBoss")
    else:
        sc = along(W2, d2, 0.006)
        f.s("shieldRim", Point(sc).buffer(P["shieldR"], 64), "shieldRim")
        f.s("shield", Point(sc).buffer(P["shieldR"] - 0.0060, 64), "shieldInside")
        f.s("belt", box(sc[0] - 0.050, sc[1] - 0.007, sc[0] + 0.050, sc[1] + 0.007).intersection(Point(sc).buffer(P["shieldR"] - 0.008)), "shieldStrap")
        fist(f, lgrip, d2, 1, 0.046)
        cb = f.s("cloak", cloak.union(mirror_blob([(0, 0.6600), (0.0700, 0.6450), (0.0900, 0.6300), (0, 0.6300)])), "cloak")
        for k in (-0.06, -0.02, 0.02, 0.06):
            f.d([(k * 0.6, 0.600), (k * 0.9, 0.400), (k, 0.180)], LINE_DETAIL * 0.8, cb)                     # wool folds
    G["shieldCentre"] = [round(sc[0], 4), round(sc[1], 4)]
    goliath_head_shapes(f, back)
    return f, arms, grip, lgrip


# ---------------------------------------------------------------------------------------------- side views
def side_david():
    """Profile from the character's right (camera at -X), +Z to the image right."""
    f = Fig()
    # far leg + near leg (thigh, knee forward, calf back)
    for dz, reg in ((0.0035, "skin"), (0.0, "skin")):
        ax = [(dz + 0.000, 0.150, 0.0110, 0.0120), (dz + 0.002, 0.118, 0.0090, 0.0098), (dz + 0.0035, 0.083, 0.0068, 0.0072),
              (dz + 0.0005, 0.060, 0.0058, 0.0095), (dz - 0.0005, 0.036, 0.0050, 0.0060), (dz - 0.001, 0.018, 0.0045, 0.0045)]
        f.s(reg, tube(ax), "leg")
        foot = blob([(dz - 0.0060, 0.0170), (dz + 0.0040, 0.0170), (dz + 0.0200, 0.0080), (dz + 0.0330, 0.0040),
                     (dz + 0.0345, 0.0005), (dz - 0.0080, 0.0000), (dz - 0.0100, 0.0060)])
        f.s("skin", foot, "foot")
        f.s("sandals", foot.intersection(box(-1, -1, 1, 0.0045)).union(
            LineString([(dz + 0.004, 0.0135), (dz + 0.016, 0.0095)]).buffer(0.0020).intersection(foot)), "sandal")
    f.s("bag", blob([(0.0050, 0.1640), (0.0170, 0.1660), (0.0200, 0.1530), (0.0160, 0.1420), (0.0050, 0.1410)]), "bag (far hip)")
    f.s("skin", blob([(-0.0060, 0.2480), (0.0070, 0.2460), (0.0090, 0.2300), (-0.0080, 0.2270)]), "neck")
    tunic = blob([(-0.0100, 0.2300), (0.0080, 0.2300), (0.0135, 0.2170), (0.0140, 0.2000), (0.0120, 0.1790), (0.0140, 0.1650),
                  (0.0190, 0.1300), (0.0235, 0.0970), (0.0000, 0.0940), (-0.0220, 0.0970), (-0.0180, 0.1300),
                  (-0.0120, 0.1650), (-0.0100, 0.1800), (-0.0135, 0.2050), (-0.0130, 0.2200)])
    tg = f.s("tunic", tunic, "tunic")
    f.s("belt", tunic.intersection(box(-1, D0["beltY"][0], 1, D0["beltY"][1])), "sash")
    f.d([(0.008, 0.166), (0.012, 0.130), (0.016, 0.104)], LINE_DETAIL * 0.8, tg)
    f.d([(-0.006, 0.166), (-0.010, 0.130), (-0.014, 0.104)], LINE_DETAIL * 0.8, tg)
    # arm hangs (45 deg out of this plane): seen vertical, slight forward bend at the elbow
    arm = tube([(0.0, 0.222, 0.0075, 0.0075), (0.0005, 0.200, 0.0062, 0.0066), (0.0015, 0.1825, 0.0052, 0.0052),
                (0.0035, 0.1650, 0.0058, 0.0055), (0.0050, 0.1520, 0.0040, 0.0038)])
    f.s("skin", arm, "arm")
    f.s("tunic", tube([(0.0, 0.226, 0.0090, 0.0090), (0.0004, 0.2045, 0.0082, 0.0082)], cap=0.15), "sleeve")
    fist(f, (0.0060, 0.1420), (0.15, -0.99), -1, 0.0185)
    f.s("sling", Polygon([(0.0040, 0.1340), (0.0080, 0.1340), (0.0110, 0.0840), (0.0010, 0.0840)]).buffer(0.0008), "slingCords")
    f.s("sling", ell(0.0060, 0.0770, 0.0060, 0.0090), "slingPouch")
    # head: profile with brow ridge, nose, lips, chin, jaw angle, skull
    head = blob([(0.0, 0.2945), (0.0120, 0.2920), (0.0190, 0.2850), (0.0212, 0.2770), (0.0208, 0.2725), (0.0196, 0.2690),
                 (0.0215, 0.2620), (0.0242, 0.2575), (0.0215, 0.2552), (0.0218, 0.2525), (0.0208, 0.2500), (0.0212, 0.2470),
                 (0.0196, 0.2430), (0.0150, 0.2410), (0.0060, 0.2440), (0.0005, 0.2500), (-0.0050, 0.2560),
                 (-0.0170, 0.2620), (-0.0235, 0.2740), (-0.0215, 0.2860), (-0.0130, 0.2925)])
    f.s("skin", head, "head")
    hair = blob([(-0.0050, 0.3005), (0.0110, 0.2990), (0.0200, 0.2905), (0.0215, 0.2830), (0.0150, 0.2840), (0.0080, 0.2790),
                 (0.0040, 0.2700), (0.0015, 0.2610), (-0.0040, 0.2620), (-0.0090, 0.2580), (-0.0200, 0.2560), (-0.0265, 0.2660),
                 (-0.0275, 0.2800), (-0.0220, 0.2930)])
    f.s("hair", hair, "hair")
    f.s("skin", ell(-0.0020, 0.2640, 0.0040, 0.0065, -8), "ear")
    f.fl([(0.0125, 0.2735), (0.0170, 0.2750), (0.0200, 0.2735)], LINE_FACE * 1.3)
    f.ink.append(ell(0.0170, 0.2675, 0.0012, 0.0016))
    f.fl([(0.0130, 0.2690), (0.0170, 0.2700), (0.0195, 0.2685)])
    f.fl([(0.0205, 0.2495), (0.0180, 0.2497)], LINE_FACE)
    return f


def side_goliath():
    f = Fig()
    # spear on the near side, in front of the arm line
    sx = 0.010
    f.s("spearShaft", box(sx - 0.0095, 0.030, sx + 0.0095, 0.836), "spearShaft")
    f.s("spearShaft", rrect(sx, 0.840, 0.0260, 0.0160, 0.004), "spearCollar")
    f.s("spearHead", blob([(sx, 0.9550), (sx + 0.0050, 0.9000), (sx + 0.0040, 0.8550), (sx - 0.0040, 0.8550), (sx - 0.0050, 0.9000)]), "spearHead (edge-on)")
    for dz in (0.006, 0.0):
        ax = [(dz, 0.330, 0.0330, 0.0360), (dz + 0.004, 0.270, 0.0300, 0.0300), (dz + 0.008, 0.209, 0.0230, 0.0215),
              (dz + 0.002, 0.150, 0.0200, 0.0300), (dz - 0.002, 0.090, 0.0160, 0.0180), (dz - 0.003, 0.050, 0.0150, 0.0150)]
        f.s("skin", tube(ax), "leg")
        f.s("feet", blob([(dz - 0.0200, 0.0620), (dz + 0.0130, 0.0620), (dz + 0.0200, 0.0350), (dz + 0.0700, 0.0180),
                          (dz + 0.0880, 0.0100), (dz + 0.0880, 0.0000), (dz - 0.0260, 0.0000), (dz - 0.0270, 0.0250)]), "boot")
        f.s("greaves", blob([(dz + 0.0300, 0.1980), (dz + 0.0340, 0.1500), (dz + 0.0250, 0.0700), (dz + 0.0180, 0.0550),
                             (dz - 0.0100, 0.0560), (dz - 0.0060, 0.1200), (dz + 0.0050, 0.1950)]), "greave (front shell)")
    f.s("kilt", blob([(-0.0650, 0.4000), (0.0700, 0.4000), (0.0820, 0.3300), (0.0920, 0.2640), (0.0, 0.2600),
                      (-0.0880, 0.2640), (-0.0780, 0.3300)]), "kilt")
    f.s("skin", blob([(-0.0280, 0.6750), (0.0250, 0.6700), (0.0300, 0.6300), (-0.0380, 0.6250)]), "neck")
    coat = blob([(-0.0480, 0.6380), (0.0300, 0.6380), (0.0600, 0.6150), (0.0780, 0.5600), (0.0800, 0.5100), (0.0700, 0.4600),
                 (0.0700, 0.4100), (0.0820, 0.3650), (0.0000, 0.3600), (-0.0800, 0.3650), (-0.0700, 0.4200),
                 (-0.0680, 0.4800), (-0.0750, 0.5500), (-0.0700, 0.6100)])
    ag = f.s("armour", coat, "armourCoat")
    for row, y in enumerate([0.598, 0.574, 0.550, 0.526, 0.502, 0.478, 0.418, 0.394, 0.372]):
        off = 0.0 if row % 2 == 0 else 0.0105
        for i in range(-6, 7):
            a = arc(i * 0.021 + off, y + 0.006, 0.0095, 200, 340, 10, ry=0.0085)
            if all(coat.buffer(-0.008).contains(Point(p)) for p in a):
                f.d(a, LINE_DETAIL * 0.8, ag, smooth=False)
    f.s("belt", coat.intersection(box(-1, G["beltY"][0], 1, G["beltY"][1])), "belt")
    arm = tube([(0.0, 0.610, 0.0300, 0.0300), (0.002, 0.560, 0.0270, 0.0260), (0.005, 0.5054, 0.0200, 0.0200),
                (0.009, 0.470, 0.0230, 0.0215), (0.011, 0.4262, 0.0160, 0.0150)])
    f.s("skin", arm, "arm")
    f.s("bracers", tube([(0.008, 0.474, 0.0220, 0.0205), (0.011, 0.430, 0.0165, 0.0155)], cap=0.1), "bracer")
    f.s("armour", tube([(0.0, 0.628, 0.0330, 0.0330), (0.001, 0.570, 0.0320, 0.0320)], cap=0.12), "scaleSleeve")
    fist(f, (sx, 0.4040), (0.0, -1.0), -1, 0.046)
    f.hidden.append(box(-0.012, 0.37, 0.004, 0.52))                    # shield on the far side, hidden
    head = blob([(0.0, 0.7460), (0.0260, 0.7420), (0.0380, 0.7300), (0.0420, 0.7130), (0.0440, 0.7060), (0.0410, 0.6990),
                 (0.0450, 0.6900), (0.0505, 0.6830), (0.0460, 0.6790), (0.0440, 0.6700), (0.0420, 0.6600), (0.0360, 0.6480),
                 (0.0200, 0.6450), (0.0050, 0.6550), (-0.0050, 0.6700), (-0.0280, 0.6850), (-0.0440, 0.7050),
                 (-0.0420, 0.7300), (-0.0250, 0.7430)])
    f.s("skin", head, "head")
    f.s("beard", blob([(0.0380, 0.6780), (0.0470, 0.6720), (0.0460, 0.6500), (0.0400, 0.6330), (0.0250, 0.6220),
                       (0.0050, 0.6300), (-0.0020, 0.6550), (0.0000, 0.6780), (0.0150, 0.6800), (0.0300, 0.6740)]), "beard")
    f.s("skin", ell(-0.0030, 0.6930, 0.0070, 0.0120, -8), "ear")
    f.s("helmet", blob([(-0.0050, 0.7680), (0.0250, 0.7650), (0.0420, 0.7500), (0.0480, 0.7240), (0.0440, 0.7150),
                        (0.0, 0.7150), (-0.0300, 0.7100), (-0.0550, 0.6900), (-0.0600, 0.6820), (-0.0520, 0.7150),
                        (-0.0450, 0.7450), (-0.0280, 0.7620)]), "helmet + neck guard")
    f.s("crest", blob([(-0.0700, 0.7700), (-0.0450, 0.7920), (0.0000, 0.8000), (0.0300, 0.7930), (0.0350, 0.7720),
                       (0.0000, 0.7640), (-0.0400, 0.7600)]), "crest (seen side-on)")
    f.fl([(0.0280, 0.7085), (0.0360, 0.7100), (0.0420, 0.7070)], LINE_FACE * 2)
    f.ink.append(ell(0.0355, 0.6995, 0.0022, 0.0030))
    return f


# ---------------------------------------------------------------------------------------------- SVG
def path_d(g, T):
    out = []
    for p in polys(g):
        for ring in [p.exterior] + list(p.interiors):
            pts = [T(x, y) for x, y in ring.coords]
            out.append("M" + " L".join(f"{a:.2f},{b:.2f}" for a, b in pts) + " Z")
    return " ".join(out)


def line_d(l, T):
    return "M" + " L".join(f"{a:.2f},{b:.2f}" for a, b in (T(x, y) for x, y in l.coords))


def fig_svg(f, T, s, colours=None, outline=LINE_OUTER, detail=True, shade=0.0, face=True, ink=True, lw=1.0):
    """colours=None -> line art (white fills). s = px per unit. shade > 0 adds a soft form shadow (concept art only)."""
    out = []
    s0 = s
    outline = outline * lw
    for region, g, tag in f.shapes:
        fill = "#ffffff" if colours is None else colours[region][0]
        out.append(f'<path d="{path_d(g, T)}" fill="{fill}" fill-rule="evenodd" stroke="{INK}" '
                   f'stroke-width="{outline * s:.2f}" stroke-linejoin="round"/>')
        if shade and colours is not None:
            k = shade
            lit = affinity.translate(g, -k, k)
            sh = g.difference(lit)
            if not sh.is_empty:
                out.append(f'<path d="{path_d(sh, T)}" fill="{mix(fill, SHADE_TO, 0.30)}" fill-opacity="0.75" stroke="none"/>')
            hl = g.difference(affinity.translate(g, k * 0.6, -k * 0.6))
            if not hl.is_empty:
                out.append(f'<path d="{path_d(hl, T)}" fill="#ffffff" fill-opacity="0.22" stroke="none"/>')
            out.append(f'<path d="{path_d(g, T)}" fill="none" stroke="{INK}" stroke-width="{outline * s:.2f}" stroke-linejoin="round"/>')
    if detail:
        for l, w, _ in f.decor:
            out.append(f'<path d="{line_d(l, T)}" fill="none" stroke="{INK}" stroke-width="{w * s * lw:.2f}" stroke-linecap="round" stroke-linejoin="round"/>')
    if face:
        for l, w in f.face:
            out.append(f'<path d="{line_d(l, T)}" fill="none" stroke="{INK}" stroke-width="{w * s * max(lw, 0.6):.2f}" stroke-linecap="round" stroke-linejoin="round"/>')
    if ink:
        for g in f.ink:
            out.append(f'<path d="{path_d(g, T)}" fill="{INK}"/>')
    for g, c in f.paint:
        out.append(f'<path d="{path_d(g, T)}" fill="{c}"/>')
    for g in f.hidden:
        out.append(f'<path d="{path_d(g, T)}" fill="none" stroke="{INK}" stroke-width="{0.003 * s:.2f}" stroke-dasharray="{0.008 * s:.1f} {0.006 * s:.1f}"/>')
    return "\n".join(out)


def svg_doc(w, h, body, bg="#FBF5E6"):
    bgr = f'<rect width="{w}" height="{h}" fill="{bg}"/>\n' if bg else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">\n{bgr}'
            '<style>text{font-family:"Hiragino Sans GB","PingFang SC","Helvetica Neue",sans-serif;fill:#2B2118}'
            '.kai{font-family:"Kaiti SC","STKaiti",serif}.small{font-size:20px;fill:#6B5B4A}</style>\n'
            f'{body}\n</svg>\n')


def write_svg_png(name, w, h, body, bg="#FBF5E6", transparent=False):
    svg = os.path.join(HERE, name + ".svg"); png = os.path.join(HERE, name + ".png")
    doc = svg_doc(w, h, body, None if transparent else bg)
    ET.fromstring(doc)                       # fail loudly on malformed SVG (Chrome would render an error box)
    open(svg, "w").write(doc)
    if os.path.exists(png): os.remove(png)
    args = [CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
            f"--window-size={w},{h}", f"--screenshot={png}"]
    if transparent: args.append("--default-background-color=00000000")
    subprocess.run(args + ["file://" + svg], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return png


def mapper(ox, oy, s):
    return lambda x, y: (ox + x * s, oy - y * s)


def text(x, y, t, size=24, anchor="middle", cls="", weight="normal", fill=None):
    f = f' fill="{fill}"' if fill else ""
    return f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" font-weight="{weight}" class="{cls}"{f}>{escape(str(t))}</text>'


# ---------------------------------------------------------------------------------------------- turnarounds
def render_turnaround(name, front, side, back, char, title, sub, s, shade):
    """front line art | front demo colour | side | back. Back is drawn as seen from behind (mirrored)."""
    backm = back.mirrored()
    views = [(front, "正面 · 线稿 front line art", None), (front, "正面 · 示范上色 front", PALETTE[char]),
             (side, "侧面 · 朝右 side (faces +Z →)", PALETTE[char]), (backm, "背面 back", PALETTE[char])]
    bounds = [v[0].silhouette().bounds for v in views]
    y1 = max(b[3] for b in bounds)
    pad = 60; H = y1 * s
    widths = [(b[2] - b[0]) * s for b in bounds]
    W = int(pad * (len(views) + 1) + sum(widths)) + 40; Ht = int(H + 190)
    base = Ht - 64
    body = [text(pad, 50, title, 36, "start", weight="bold"), text(pad, 84, sub, 21, "start", "small")]
    x = pad
    for (f, label, col), b, w in zip(views, bounds, widths):
        T = mapper(x - b[0] * s, base, s)
        body.append(fig_svg(f, T, s, col, shade=shade if col else 0.0, lw=min(1.0, 1150 / s)))
        body.append(text(x + w / 2, base + 42, label, 20, "middle", "small"))
        x += w + pad
    body.append(f'<line x1="{pad / 2}" y1="{base}" x2="{W - pad / 2}" y2="{base}" stroke="#6B5B4A" stroke-width="2"/>')
    P = D if char == "david" else G
    hu = P["skullTop"] - P["chin"]
    rx = W - 30
    for i in range(int(P["skullTop"] / hu) + 2):
        yy = base - min(i * hu, P["skullTop"]) * s
        body.append(f'<line x1="{rx - 16}" y1="{yy:.1f}" x2="{rx}" y2="{yy:.1f}" stroke="#E8553D" stroke-width="2"/>')
    body.append(f'<line x1="{rx - 8}" y1="{base}" x2="{rx - 8}" y2="{base - P["skullTop"] * s:.1f}" stroke="#E8553D" stroke-width="2"/>')
    body.append(text(rx - 20, base - P["skullTop"] * s - 10, f'{P["headsTall"]} 头', 18, "end", fill="#E8553D"))
    write_svg_png(name, W, Ht, "\n".join(body))


# ---------------------------------------------------------------------------------------------- faces (decals, §11)
# The face is modelled (brow ridge, nose, cheekbones, lips volume, chin, ears). Eyes, brows and mouth are UV1 decals,
# one transparent PNG per expression, so clipExpression keeps working and the app's line-erase cannot wipe them.
FACE_DECAL = {"david": {"rect": [-0.0175, 0.2425, 0.0175, 0.2775], "px": 512},
              "goliath": {"rect": [-0.0340, 0.6550, 0.0340, 0.7230], "px": 512}}
CLIP_EXPR = {"david": {"idle": "brave", "walk": "brave", "talk": "talk", "kneel_pick": "brave", "sling_windup": "brave",
                       "sling_release": "wow", "run": "brave", "victory": "victory", "pray": "pray"},
             "goliath": {"idle": "grumpy", "walk": "grumpy", "talk": "grumpy", "taunt": "taunt", "laugh": "laugh",
                         "roar": "roar", "charge": "roar", "hit_react": "dizzy", "fall": "dizzy", "down": "down"}}
EXPRS = {"david": ["brave", "kind", "talk", "pray", "victory", "wow"],
         "goliath": ["grumpy", "taunt", "laugh", "roar", "dizzy", "down"]}
MOUTH_IN = "#7A2622"; TONGUE = "#D9675C"; IRIS = {"david": "#5A3A22", "goliath": "#4A3524"}
BROW = {"david": "#241A15", "goliath": "#3A2416"}            # 2026-12-05: black-haired David, dark bold brows


def face_decal(char, expr):
    """Paint layers (geom, colour) for one expression, character-local coordinates."""
    if char == "david":                         # 2026-12-05: big friendly cartoon eyes (~1.5x), drawn in sculpt units
        ex, ey, erx, ery = 0.0086, 0.2660, 0.0055, 0.0045; by, bth, bx0, bx1 = 0.2726, 0.0015, 0.0036, 0.0145
        my, mw = 0.2499, 0.0058; ir = 0.0034
    else:
        ex, ey, erx, ery = 0.0165, 0.6995, 0.0072, 0.0038; by, bth, bx0, bx1 = 0.7065, 0.0026, 0.0055, 0.0300
        my, mw = 0.6650, 0.0105; ir = 0.0031
    L = []
    lid = ery * 0.45 if char != "david" else 0.0011     # David's big eyes: lids ~30 px, not a heavy black ring

    def eye(sx, mode):
        cx = sx * ex
        if mode in ("open", "wide"):
            k = 1.35 if mode == "wide" else 1.0
            white = ell(cx, ey, erx, ery * k)
            L.append((white.buffer(lid * 0.5), INK)); L.append((white, "#FFFFFF"))
            L.append((Point(cx, ey - ery * 0.05).buffer(ir * (0.75 if mode == "wide" else 1.0)).intersection(white), IRIS[char]))
            L.append((Point(cx, ey - ery * 0.05).buffer(ir * (0.36 if mode == "wide" else 0.5)), INK))
            L.append((Point(cx + ir * 0.35, ey + ir * 0.35).buffer(ir * 0.28), "#FFFFFF"))
            if char == "david":                 # second, smaller catch-light (lower left of the pupil)
                L.append((Point(cx - ir * 0.40, ey - ir * 0.38).buffer(ir * 0.13), "#FFFFFF"))
            L.append((LineString(cr(arc(cx, ey, erx * 1.05, 165, 15, 10, ry=ery * k * 1.05), False, 3)).buffer(lid * 0.9), INK))
        elif mode == "closed":
            L.append((LineString(arc(cx, ey + ery * 0.2, erx, 200, 340, 12, ry=ery * 0.8)).buffer(lid), INK))
        elif mode == "happy":
            L.append((LineString(arc(cx, ey - ery * 0.6, erx, 20, 160, 12, ry=ery * 1.3)).buffer(lid * 1.1), INK))
        elif mode == "swirl":
            pts = [(cx + erx * 0.12 * t * math.cos(t * 0.55), ey + erx * 0.12 * t * math.sin(t * 0.55)) for t in range(0, 9)]
            pts = [(cx + (x - cx) * 1.0, ey + (y - ey) * 0.9) for x, y in pts]
            L.append((LineString(cr(pts, False, 4)).buffer(lid * 0.8), INK))

    def brow(sx, yi, yo, th=bth):
        L.append((tube([(sx * bx0, by + yi, th * 0.55, th * 0.55), (sx * (bx0 + bx1) / 2, by + (yi + yo) / 2 + th * 0.4, th * 0.6, th * 0.6),
                        (sx * bx1, by + yo, th * 0.35, th * 0.35)], cap=0.6), BROW[char]))

    def mouth_line(pts, th):
        L.append((LineString(cr(pts, False, 6)).buffer(th), INK))

    def mouth_open(g, tongue=True):
        L.append((g.buffer(lid * 0.6), INK)); L.append((g, MOUTH_IN))
        if tongue:
            b = g.bounds
            L.append((ell((b[0] + b[2]) / 2, b[1] + (b[3] - b[1]) * 0.2, (b[2] - b[0]) * 0.3, (b[3] - b[1]) * 0.28).intersection(g), TONGUE))

    u = ery                                     # unit for brow offsets
    th = lid * 0.75
    if char == "david":
        u = 0.0025                              # brow offsets as before the bigger eyes
        L.append((Point(-0.0046, 0.2568).buffer(0.0009), "#4A2E22"))      # mole beside the nostril on his right
        if expr == "brave":                     # 2nd pass: friendly-brave (design 定稿): level brows, warm smile
            for sx in (-1, 1): eye(sx, "open"); brow(sx, 0.1 * u, 0.4 * u)
            mouth_line([(-mw * 1.05, my + 0.0010), (-mw * 0.45, my - 0.0006), (mw * 0.45, my - 0.0006), (mw * 1.05, my + 0.0012)], th)
        elif expr == "kind":
            for sx in (-1, 1): eye(sx, "open"); brow(sx, 0.5 * u, 0.0)
            mouth_line([(-mw, my + 0.0008), (-mw * 0.4, my - 0.0006), (mw * 0.4, my - 0.0006), (mw, my + 0.0008)], th)
        elif expr == "talk":
            for sx in (-1, 1): eye(sx, "open"); brow(sx, 0.2 * u, 0.2 * u)
            mouth_open(ell(0, my - 0.0012, mw * 0.65, 0.0020))
        elif expr == "pray":
            for sx in (-1, 1): eye(sx, "closed"); brow(sx, 0.6 * u, 0.0)
            mouth_line([(-mw * 0.6, my), (0, my - 0.0004), (mw * 0.6, my)], th * 0.9)
        elif expr == "victory":
            for sx in (-1, 1): eye(sx, "happy"); brow(sx, 0.9 * u, 0.5 * u)
            mouth_open(Polygon(arc(0, my + 0.0006, mw * 1.05, 180, 360, 16, ry=0.0034)))
        elif expr == "wow":
            for sx in (-1, 1): eye(sx, "wide"); brow(sx, 1.4 * u, 1.0 * u)
            mouth_open(ell(0, my - 0.0012, 0.0024, 0.0028), tongue=False)
    else:
        if expr == "grumpy":
            for sx in (-1, 1): eye(sx, "open"); brow(sx, -1.0 * u, 0.4 * u, bth * 1.15)
            mouth_line([(-mw, my - 0.0020), (-mw * 0.4, my + 0.0002), (mw * 0.4, my + 0.0002), (mw, my - 0.0020)], th * 1.2)
        elif expr == "taunt":
            eye(-1, "happy"); eye(1, "open"); brow(-1, -0.8 * u, 0.0); brow(1, 0.9 * u, 1.2 * u)
            m = affinity.translate(affinity.rotate(Polygon(arc(0, 0, mw * 1.05, 180, 360, 16, ry=0.0050)), 10, origin=(0, 0)), 0.0015, my + 0.0010)
            mouth_open(m)
        elif expr == "laugh":
            for sx in (-1, 1): eye(sx, "happy"); brow(sx, 0.7 * u, 0.5 * u)
            mouth_open(Polygon(arc(0, my + 0.0012, mw * 1.2, 180, 360, 16, ry=0.0090)))
        elif expr == "roar":
            for sx in (-1, 1): eye(sx, "wide"); brow(sx, -1.5 * u, 0.6 * u, bth * 1.35)
            mouth_open(ell(0, my - 0.0030, mw * 0.85, 0.0070))
        elif expr == "dizzy":
            for sx in (-1, 1): eye(sx, "swirl"); brow(sx, 0.6 * u, 0.2 * u)
            mouth_line([(-mw, my), (-mw * 0.4, my + 0.0016), (mw * 0.2, my - 0.0012), (mw, my + 0.0010)], th)
        elif expr == "down":
            for sx in (-1, 1): eye(sx, "closed"); brow(sx, 1.0 * u, -0.4 * u)
            mouth_open(ell(0, my - 0.0018, 0.0034, 0.0036), tongue=False)
    return L


def render_face_decals():
    os.makedirs(os.path.join(HERE, "faces"), exist_ok=True)
    for fn in os.listdir(os.path.join(HERE, "faces")):
        os.remove(os.path.join(HERE, "faces", fn))
    out = {}
    for char in ("david", "goliath"):
        x0, y0, x1, y1 = FACE_DECAL[char]["rect"]; n = FACE_DECAL[char]["px"]; s = n / (x1 - x0)
        T = mapper(-x0 * s, y1 * s, s)
        files = {}
        for ex in EXPRS[char]:
            body = "\n".join(f'<path d="{path_d(g, T)}" fill="{c}"/>' for g, c in face_decal(char, ex))
            name = f"faces/{char}_{ex}"
            write_svg_png(name, n, n, body, transparent=True)
            files[ex] = f"docs/david-goliath/design/{name}.png"
        rect = FACE_DECAL[char]["rect"]
        if char == "david":                     # drawn in sculpt units; the head bone scales it onto the new head
            rect = [round(rect[0] * HEAD_KX, 4), _head_map(rect[1]), round(rect[2] * HEAD_KX, 4), _head_map(rect[3])]
        out[char] = {"rectLocal": rect, "px": n, "files": files, "clipExpression": CLIP_EXPR[char],
                     "default": EXPRS[char][0],
                     "layers": "eye whites, irises, pupils, highlights, lids, brows, mouth (closed line or open with interior); "
                               "NOT nose/ears/cheeks/lips volume (modelled)"}
    return out


def head_fig(char):
    f = Fig()
    if char == "david":
        f.s("skin", mirror_blob([(0, 0.2470), (0.0085, 0.2465), (0.0090, 0.2370), (0.0120, 0.2300), (0.0220, 0.2268),
                                 (0.0200, 0.2250), (0, 0.2240)]), "neck")
        f.s("tunic", mirror_blob([(0, 0.2280), (0.0080, 0.2312), (0.0170, 0.2300), (0.0280, 0.2262), (0.0300, 0.2200), (0, 0.2180)]), "tunic")
        david_head_shapes(f)
        f.d([(0.0016, 0.2655), (0.0022, 0.2600), (0.0032, 0.2568), (0.0016, 0.2556)], LINE_FACE * 0.8)        # nose (modelled)
        f.d([(-0.0030, 0.2560), (-0.0012, 0.2553), (0.0012, 0.2553), (0.0030, 0.2560)], LINE_FACE * 0.8)
    else:
        f.s("skin", mirror_blob([(0, 0.6700), (0.0270, 0.6690), (0.0300, 0.6450), (0.0450, 0.6340), (0.0760, 0.6250),
                                 (0.0700, 0.6150), (0, 0.6100)]), "neck")
        f.s("armour", mirror_blob([(0, 0.6300), (0.0300, 0.6380), (0.0700, 0.6320), (0.0900, 0.6200), (0.0900, 0.6000), (0, 0.6000)]), "armour")
        goliath_head_shapes(f, face=False)
        f.d([(0.0040, 0.6990), (0.0058, 0.6900), (0.0085, 0.6840), (0.0060, 0.6815)], LINE_FACE * 1.1)
        f.d([(-0.0060, 0.6815), (-0.0030, 0.6800), (0.0030, 0.6800), (0.0060, 0.6815)], LINE_FACE)
    return f


def render_expressions():
    labels = {"brave": "勇敢 brave（默认）", "kind": "温和 kind", "talk": "说话 talk", "pray": "祷告 pray", "victory": "得胜 victory",
              "wow": "惊讶 wow", "grumpy": "凶 grumpy（默认）", "taunt": "嘲笑 taunt", "laugh": "大笑 laugh", "roar": "吼 roar",
              "dizzy": "晕 dizzy", "down": "倒下 down"}
    cell = 300; W = cell * 6 + 80; Hh = 2 * (cell + 70) + 120
    body = [text(40, 50, "表情 Expressions — 鼻子/耳朵/颧骨/嘴唇体积是建模；眼睛、眉毛、嘴是 UV1 贴花（每个动作一个表情）", 26, "start", weight="bold")]
    for row, char in enumerate(("david", "goliath")):
        cyu, s = (0.270, 4300) if char == "david" else (0.708, 2050)
        for i, ex in enumerate(EXPRS[char]):
            f = head_fig(char)
            f.paint = face_decal(char, ex)
            if char == "goliath" and ex == "dizzy":
                for dx, dy in ((-0.052, 0.752), (0.054, 0.756), (-0.060, 0.728)):
                    st = Polygon([(dx + 0.009 * math.cos(math.radians(90 + 144 * j)), dy + 0.009 * math.sin(math.radians(90 + 144 * j))) for j in range(5)])
                    f.paint.append((st.convex_hull, "#FFC93C"))
            ox = 40 + i * cell + cell / 2; oy = 110 + row * (cell + 70) + cell / 2
            T = mapper(ox, oy + cyu * s, s)
            body.append(f'<clipPath id="c{row}{i}"><rect x="{ox - cell / 2 + 8}" y="{oy - cell / 2}" width="{cell - 16}" height="{cell}" rx="18"/></clipPath>')
            body.append(f'<rect x="{ox - cell / 2 + 8}" y="{oy - cell / 2}" width="{cell - 16}" height="{cell}" rx="18" fill="#ffffff" stroke="#E4D3AE" stroke-width="3"/>')
            body.append(f'<g clip-path="url(#c{row}{i})">' + fig_svg(f, T, s, PALETTE[char], shade=0.0012 if char == "david" else 0.0025, lw=0.35 if char == "david" else 0.7) + '</g>')
            body.append(text(ox, oy + cell / 2 + 36, labels[ex], 22))
    write_svg_png("expressions", W, Hh, "\n".join(body))


# ---------------------------------------------------------------------------------------------- desert set (§12, §14)
# CONTRACT §14 (2026-12-05 Valley of Elah rebuild; supersedes the sand desert of §12 where they differ). The set is a
# sunlit ROCKY GRASSY valley: pale limestone ledges and rounded boulders, grass tufts with a few flowers, two grassy camp
# hills with the armies (Israel left, blue banners; Philistines right, red banners and red tents), lavender mountains far
# away, and at the front left a little waterfall dropping over a limestone ledge into a clear pool with the five stones.
# Two kinds of piece, as §12:
#   FRONT pieces (upright scenery) are drawn on the sheet as SIDE VIEWS, like the characters, and wear the scan by FRONT
#   projection:  u = x / scale + sheetX + 0.5,  v = (y / scale + sheetY) / artHeightUnits, for a 3D point (x, y, z)
#   (page x, height), whatever its z. A GROUP of pieces shares one mapping, so overlaps in the drawing are overlaps in 3D:
#     far panorama  scale 2.5, sheetY 1.000 (drawn small at the top, built 2.5x across the back of the page)
#     midground     scale 1, sheetY = the group's front foot (each group stands on its own drawing)
#     waterfall     scale 0.5, sheetX 0.640, sheetY 0.365: the ledge stands at the FRONT LEFT beside the pool, where
#                   David's drawing fills the sheet, so its drawing sits in the free left column (twice the size)
#   GROUND pieces (the pool and the five stones) stay top-down below the art rect, as §11.9.
# Each 3D vertex samples the part of its OWN piece's drawing that stays visible on the print (desert.print order).
# 3D coordinates here: x (page x), y (height), d = -z (distance behind the art rect's bottom edge, = sheet ys).
PANO = {"scale": 2.5, "sheetX": 0.0, "sheetY": 1.000}
PANO_DEPTH = {"front": 0.98, "crestFrom": 1.25, "crestTo": 1.40, "back": 1.476}     # footprint of the panorama
HILL_DEPTH = {"front": 0.98, "crestFrom": 1.32, "crestTo": 1.40, "back": 1.44}
MOUNT_DEPTH = {"front": 1.405, "crestFrom": 1.445, "crestTo": 1.46, "back": 1.476}
TENT = {"w": 0.090, "h": 0.100, "skirt": 0.014, "depth": [1.300, 1.390], "doorW": 0.040, "doorH": 0.052}
BANNER = {"pole": 0.190, "poleD": 1.345, "clothW": 0.100, "clothH": 0.085}
ARMY = {"depth": [1.292, 1.318], "pitch": 0.044, "skirt": 0.012, "spear": 0.050, "bevel": 0.004}
FALL_UV = {"scale": 0.5, "sheetX": 0.640, "sheetY": 0.365}
FRONT_ZONE_EXEMPT = ("fallLedge", "fallGrass", "waterfall")   # front-left corner, left of David's stage band (x < -0.43)
EDGE_MIN_PX = 6.0 / 25.4 * 150            # 6 mm at 150 dpi: lowest / outermost ink (markers excepted)
STONES_SHEET = [(-0.4292, -0.100), (-0.4173, -0.122), (-0.4056, -0.143), (-0.3955, -0.164), (-0.4125, -0.152)]   # §12.5, fixed


def sil_from_top(pts, n=10):
    """(n = 1: straight segments)
    Front silhouette from a list of top points (x, y), first and last on the ground (y = 0).
    Returns (polygon, (xs, ys) top curve sampled densely and sorted by x)."""
    curve = cr(pts, False, n) if n > 1 else list(pts)
    curve = [(x, max(0.0, y)) for x, y in curve]
    poly = Polygon(curve + [(pts[-1][0], 0.0), (pts[0][0], 0.0)]).buffer(0)
    xs = [p[0] for p in curve]; ys = [p[1] for p in curve]
    o = sorted(range(len(xs)), key=lambda i: xs[i])
    return poly, ([xs[i] for i in o], [ys[i] for i in o])


def top_at(top, x):
    xs, ys = top
    if x <= xs[0] or x >= xs[-1]: return 0.0
    for i in range(1, len(xs)):
        if xs[i] >= x:
            t = (x - xs[i - 1]) / max(1e-9, xs[i] - xs[i - 1]); return ys[i - 1] + (ys[i] - ys[i - 1]) * t
    return 0.0


def top_of(poly, n=48):
    """upper envelope (xs, ys) of a polygon"""
    x0, _, x1, y1 = poly.bounds
    xs, ys = [], []
    for k in range(n + 1):
        x = x0 + (x1 - x0) * k / n
        x = min(max(x, x0 + 1e-6), x1 - 1e-6)
        hit = poly.intersection(LineString([(x, -1), (x, y1 + 1)]))
        ys.append(hit.bounds[3] if not hit.is_empty else 0.0); xs.append(x)
    return xs, ys


def to_sheet(g, uvm):
    """3D front geometry (x, y) -> sheet (x, ys) for one front-UV mapping."""
    s = uvm["scale"]
    return affinity.translate(affinity.scale(g, 1 / s, 1 / s, origin=(0, 0)), uvm["sheetX"], uvm["sheetY"])


def rounded(pts, r, ground=True):
    """limestone block outline: polygon with soft rounded corners; with ground=True the bottom stays flat on y = 0"""
    g = Polygon(pts).buffer(0).buffer(-r, 4).buffer(r, 4)
    return g.intersection(box(-9, 0, 9, 9)) if ground else g


def cap_band(poly, t):
    """the grassy top of a block: the part of its outline within t below its upper envelope"""
    xs, ys = top_of(poly, 40)
    up = list(zip(xs, [y + 0.02 for y in ys])); dn = list(zip(xs, [y - t for y in ys]))
    return poly.intersection(Polygon(up + dn[::-1]).buffer(0))


def tuft(cx, base, w, h, nb=4, lean=0.0, seed=0):
    """chunky grass tuft (3D x, y): a low clump and nb pointed blades fanning out. Returns (union, blades, clump)."""
    import random
    rr = random.Random(seed)
    clump = ell(cx, base + h * 0.14, w * 0.42, h * 0.20).intersection(box(-9, base, 9, 9))
    blades = []
    for k in range(nb):
        t = (k + 0.5) / nb - 0.5                                   # -0.5 .. 0.5 across the tuft
        bx = cx + t * w * 0.62; bw = w * (0.30 if abs(t) < 0.3 else 0.26)
        tip = (cx + t * w * 1.05 + lean * h, base + h * (1.0 - 0.28 * abs(t) * 2) * rr.uniform(0.92, 1.0))
        mid = ((bx + tip[0]) / 2, base + (tip[1] - base) * 0.55)
        pts = [(bx - bw / 2, base), (mid[0] - bw * 0.30, mid[1]), tip, (mid[0] + bw * 0.30, mid[1]), (bx + bw / 2, base)]
        blades.append(Polygon(pts).buffer(0))
    return unary_union(blades + [clump]), blades, clump


def flower(cx, cy, r):
    """five round petals around a centre (one colourable region)"""
    return unary_union([Point(cx + r * 0.55 * math.cos(a), cy + r * 0.55 * math.sin(a)).buffer(r * 0.48, 8)
                        for a in [math.pi / 2 + 2 * math.pi * k / 5 for k in range(5)]] + [Point(cx, cy).buffer(r * 0.45, 8)])


def build_desert():
    """Returns (fig in sheet coords, pieces). Each piece keeps its 3D description (Desert role) and its print."""
    import numpy as np, zlib
    f = Fig(); pieces = []

    def front_piece(pid, kind, region, sil, top, uvm, depth, group, parts=None, decor=(), **kw):
        g = to_sheet(sil, uvm)
        pc = dict(id=pid, kind=kind, region=region, mapping="front", frontUV=dict(uvm), sil3d=sil, top=top,
                  depth=dict(depth), geom=g, heightMax=round(max(top[1]) if top else sil.bounds[3], 4), parts={}, group=group, **kw)
        gs = f.s(region, g, pid)
        for preg, pg3 in (parts or {}).items():
            pg3 = pg3.intersection(sil)
            if pg3.is_empty: continue
            pc["parts"][preg] = pg3
            f.s(preg, to_sheet(pg3, uvm), pid)
        for line, w in decor:
            f.d([(x / uvm["scale"] + uvm["sheetX"], y / uvm["scale"] + uvm["sheetY"]) for x, y in line], w, gs)
        pieces.append(pc)
        return pc

    def field(pid, kind, region, pts, uvm, depth, group, smooth=8, **kw):
        sil, top = sil_from_top(pts, smooth)
        return front_piece(pid, kind, region, sil, top, uvm, depth, group, **kw)

    # ================= far panorama (scale 2.5): mountains, two grassy camp hills, the armies, Philistine tents, banners
    P = PANO
    mtop = cr([(-0.590, 0.360), (-0.500, 0.405), (-0.400, 0.385), (-0.270, 0.412), (-0.170, 0.365), (-0.060, 0.455),
               (0.030, 0.405), (0.120, 0.430), (0.220, 0.372), (0.330, 0.410), (0.450, 0.352), (0.530, 0.372), (0.590, 0.330)], False, 5)
    msil = Polygon([(-0.590, 0.0)] + mtop + [(0.590, 0.0)]).buffer(0)
    field_m = front_piece("mountains", "mountain", "mountain", msil, ([p[0] for p in mtop], [p[1] for p in mtop]), P, MOUNT_DEPTH,
                          "pano", decor=[([(-0.10, 0.40), (-0.06, 0.43), (-0.02, 0.41)], LINE_DETAIL),
                                         ([(0.27, 0.36), (0.33, 0.39), (0.37, 0.375)], LINE_DETAIL)],
                          note="lavender mountains far away; only their tops and the valley gap show over the hills")
    hi_pts = [(-0.590, 0.0), (-0.588, 0.090), (-0.575, 0.170), (-0.545, 0.225), (-0.490, 0.258), (-0.420, 0.270), (-0.340, 0.262),
              (-0.270, 0.272), (-0.200, 0.268), (-0.150, 0.250), (-0.110, 0.205), (-0.075, 0.140), (-0.045, 0.075), (-0.020, 0.022), (-0.008, 0.0)]
    hp_pts = [(-0.008, 0.0), (0.010, 0.045), (0.035, 0.120), (0.065, 0.200), (0.100, 0.258), (0.150, 0.290), (0.220, 0.300),
              (0.300, 0.294), (0.380, 0.305), (0.450, 0.312), (0.520, 0.306), (0.556, 0.282), (0.578, 0.205), (0.588, 0.100), (0.590, 0.0)]
    hI = field("hillIsrael", "hill", "hillIsrael", hi_pts, P, HILL_DEPTH, "pano", camp="Israel (left, behind David)",
               decor=[([(-0.52, 0.17), (-0.44, 0.195), (-0.36, 0.19)], LINE_DETAIL), ([(-0.30, 0.10), (-0.22, 0.12), (-0.15, 0.11)], LINE_DETAIL)])
    hP = field("hillPhil", "hill", "hillPhil", hp_pts, P, HILL_DEPTH, "pano", camp="Philistines (right, behind Goliath)",
               decor=[([(0.12, 0.17), (0.20, 0.20), (0.28, 0.195)], LINE_DETAIL), ([(0.36, 0.11), (0.44, 0.13), (0.52, 0.12)], LINE_DETAIL)])
    A = ARMY
    for camp, hill, reg, xs_, side in (("Israel", hI, "armyIsrael", [-0.505 + k * A["pitch"] for k in range(8)], 1),
                                       ("Phil", hP, "armyPhil", [0.100 + k * A["pitch"] for k in range(7)], -1)):
        shapes, soldiers, spears = [], [], []
        for cx in xs_:
            y0 = round(top_at(hill["top"], cx), 4)
            body = rrect(cx, y0 + 0.024, 0.030, 0.048 + 2 * A["skirt"], 0.008).intersection(box(-9, y0 - A["skirt"], 9, 9))
            head = Point(cx, y0 + 0.066).buffer(0.0125, 12)
            shield = ell(cx + side * 0.011, y0 + 0.030, 0.0135, 0.0165)
            shapes += [body, head, shield]
            sx = cx - side * 0.0165
            spears.append([round(sx, 4), round(y0 + 0.030, 4), round(y0 + 0.030 + A["spear"] + 0.050, 4)])
            soldiers.append({"x": round(cx, 4), "base": y0, "shieldSide": "+x" if side > 0 else "-x"})
        band = Polygon([(x, top_at(hill["top"], x) + 0.040) for x in np.linspace(xs_[0], xs_[-1], 12)] +
                       [(x, top_at(hill["top"], x) - A["skirt"]) for x in np.linspace(xs_[-1], xs_[0], 12)]).buffer(0)
        sil = unary_union(shapes + [band]).buffer(0.002, 4).buffer(-0.002, 4).simplify(0.0008)
        dec = [([(c["x"] + side * 0.011 - 0.006, c["base"] + 0.030), (c["x"] + side * 0.011 + 0.006, c["base"] + 0.030)], LINE_DETAIL)
               for c in soldiers]
        front_piece(f"army{camp}", "army", reg, sil, top_of(sil, 60), P,
                    {"front": A["depth"][0], "crestFrom": A["depth"][0], "crestTo": A["depth"][1], "back": A["depth"][1]}, "pano",
                    decor=dec, onHill=hill["id"], army={"soldiers": soldiers, "spears": spears, "bevel": A["bevel"],
                                                        "spearUV": "constant: Goliath's printed spear shaft (wood)",
                                                        "note": "one chunky cut-out per army: helmets, bodies and round shields fused"})
        pieces[-1]["heightMax"] = round(max(s_[2] for s_ in spears), 4)
        for sx, sy0, sy1 in spears:                               # printed spears: thin lines above the soldiers
            f.d([(sx / P["scale"], (sy1 - 0.050) / P["scale"] + P["sheetY"]), (sx / P["scale"], sy1 / P["scale"] + P["sheetY"])],
                LINE_DETAIL, None, smooth=False)
    T = TENT
    for k, cx in enumerate((0.445, 0.505)):
        w, th, sk = T["w"], T["h"], T["skirt"]
        base = round(min(top_at(hP["top"], cx + dx) for dx in (-w / 4, 0, w / 4)), 4)
        sag = 0.006
        tpts = [(cx - w / 2, base - sk), (cx + w / 2, base - sk), (cx + w / 2, base), (cx + w / 4 + sag * 0.3, base + th / 2 - sag),
                (cx, base + th), (cx - w / 4 - sag * 0.3, base + th / 2 - sag), (cx - w / 2, base)]
        tri = Polygon(tpts).buffer(0)
        door = Polygon([(cx - T["doorW"] / 2, base), (cx + T["doorW"] / 2, base), (cx, base + T["doorH"])])
        pid = f"tentPhil{k + 1}"
        g = to_sheet(tri, P)
        gs = f.s("tentPhil", g, pid)
        f.s("tentDoor", to_sheet(door, P), pid)
        pieces.append(dict(id=pid, kind="tent", region="tentPhil", mapping="front", frontUV=dict(P), sil3d=tri, group="pano",
                           top=([cx - w / 2, cx, cx + w / 2], [base, base + th, base]), geom=g, heightMax=round(base + th, 4),
                           parts={"tentDoor": door}, onHill="hillPhil",
                           tent={"centreX": cx, "baseY": base, "width": w, "height": th, "skirt": sk,
                                 "zGable": -T["depth"][0], "zBack": -T["depth"][1], "ridge": "along z (gable faces +Z)",
                                 "door": {"width": T["doorW"], "height": T["doorH"], "recess": 0.010}},
                           depth={"front": T["depth"][0], "crestFrom": T["depth"][0], "crestTo": T["depth"][1], "back": T["depth"][1]}))
    B = BANNER
    for pid, hill, reg, px, flip in (("bannerIsrael", hI, "flagIsrael", -0.540, 1), ("bannerIsrael2", hI, "flagIsrael", -0.351, 1),
                                     ("bannerPhil", hP, "flagPhil", 0.075, -1), ("bannerPhil2", hP, "flagPhil", 0.395, -1)):
        base = round(top_at(hill["top"], px), 4)
        ty = base + B["pole"]
        cw, ch = B["clothW"], B["clothH"]
        cloth = blob([(px + flip * 0.004, ty - 0.002), (px + flip * cw, ty - 0.008), (px + flip * cw * 0.74, ty - ch * 0.5),
                      (px + flip * cw, ty - ch + 0.004), (px + flip * 0.004, ty - ch)], 6)
        g = to_sheet(cloth, P)
        f.s(reg, g, pid)
        f.d([(px / P["scale"], base / P["scale"] + P["sheetY"]), (px / P["scale"], (ty + 0.006) / P["scale"] + P["sheetY"])],
            LINE_DETAIL, None, smooth=False)
        pieces.append(dict(id=pid, kind="banner", region=reg, mapping="front", frontUV=dict(P), sil3d=cloth,
                           group="pano", top=None, geom=g, heightMax=round(ty + 0.006, 4), parts={}, onHill=hill["id"],
                           banner={"poleBase3D": [px, base, -B["poleD"]], "poleHeight": B["pole"], "poleDiameter": 0.006,
                                   "cloth": f"{cw} x {ch}, swallow tail, flies toward {'+X' if flip > 0 else '-X'}",
                                   "poleUV": "constant: Goliath's printed spear shaft (wood), as §11.9"},
                           depth={"front": B["poleD"], "crestFrom": B["poleD"], "crestTo": B["poleD"], "back": B["poleD"]}))

    # ================= rock groups: limestone blocks with grassy tops, rounded boulders, grass tufts and tiny flowers
    def rock_group(gid, uvm, blocks, tufts=(), flowers=(), cracks=()):
        """blocks: (pts, front, back, bevel, dome, base, region); pts = 3D outline (x, y). Ledge pieces get a grassy
        top band (part 'grass') on every block whose top shows; tufts + flowers form the group's grass piece."""
        sils, b3, parts = [], [], []
        order = sorted(range(len(blocks)), key=lambda k: -blocks[k][1])            # back blocks print first
        for k in order:
            pts, d0, d1, bev, dome, base, reg = blocks[k]
            poly = max(polys(rounded(pts, min(0.012, bev * 1.3), ground=base <= 1e-6)), key=lambda q: q.area)
            sils.append(poly)
            vis = poly.difference(unary_union([rounded(q[0], 0.001, q[5] <= 1e-6) for j, q in enumerate(blocks) if q[1] < d0]))
            capg = cap_band(poly, 0.018).intersection(vis) if reg == "rock" and dome < 0.5 else None
            b3.append({"ring": [[round(x, 4), round(y, 4)] for x, y in ring(poly, 4, 0.0004)], "front": d0, "back": d1,
                       "bevel": bev, "dome": dome, "base": base, "region": reg, "grassTop": bool(capg and not capg.is_empty)})
            parts.append((reg, poly, capg))
        sil = unary_union(sils)
        d0s = [b[1] for b in blocks]; d1s = [b[2] for b in blocks]
        pc = dict(id=gid, kind="ledge", region="rock", mapping="front", frontUV=dict(uvm), sil3d=sil, top=top_of(sil, 60),
                  depth={"front": min(d0s), "crestFrom": min(d0s) + 0.01, "crestTo": max(d1s) - 0.01, "back": max(d1s)},
                  geom=to_sheet(sil, uvm), heightMax=round(sil.bounds[3], 4), parts={}, group=gid if uvm["scale"] == 1 else "fall",
                  blocks=b3, note="limestone ledge: bevelled blocks (grassy tops) and rounded boulders")
        gl = []
        for reg, poly, capg in parts:
            gs = f.s(reg, to_sheet(poly, uvm), gid); gl.append(gs)
            if capg is not None and not capg.is_empty:
                for cp in polys(capg):
                    if inscribed_d(to_sheet(cp, uvm)) >= 0.010: f.s("grass", to_sheet(cp, uvm), gid)
        for line in cracks:
            sl = [(x / uvm["scale"] + uvm["sheetX"], y / uvm["scale"] + uvm["sheetY"]) for x, y in line]
            par = max(gl, key=lambda g: g.buffer(0).intersection(LineString(sl)).length)
            f.d(sl, LINE_DETAIL, par)
        pieces.append(pc)
        if tufts:
            tg, t3 = [], []
            for k, (cx, base, w, h, d, lean) in enumerate(tufts):
                u, blades, clump = tuft(cx, base, w, h, 4, lean, seed=zlib.crc32(gid.encode()) % 997 + k)
                tg.append(u)
                t3.append({"d": d, "base": base, "lean": round(lean, 3),
                           "blades": [[[round(x, 4), round(y, 4)] for x, y in ring(b, 4, 0.0003)] for b in blades],
                           "clump": [[round(x, 4), round(y, 4)] for x, y in ring(clump, 4, 0.0004)]})
            fl3 = []
            gsil = unary_union(tg)
            for cx, cy, r, d in flowers:
                fl3.append({"centre": [cx, cy], "r": r, "d": d})
            gpc = dict(id=gid + "Grass" if uvm["scale"] == 1 else "fallGrass", kind="grass", region="grass", mapping="front",
                       frontUV=dict(uvm), sil3d=unary_union([gsil] + [flower(cx, cy, r) for cx, cy, r, _ in flowers]),
                       top=None, depth={"front": min(t[4] for t in tufts) - 0.006, "crestFrom": 0, "crestTo": 0,
                                        "back": max(t[4] for t in tufts) + 0.006},
                       geom=None, heightMax=round(max([gsil.bounds[3]] + [cy + r for _, cy, r, _ in flowers]), 4),
                       parts={}, group=pc["group"], tufts=t3, flowers=fl3,
                       note="chunky grass tufts (4 blades and a clump each) and tiny five-petal flowers")
            gpc["geom"] = to_sheet(gpc["sil3d"], uvm)
            gpc["depth"]["crestFrom"] = gpc["depth"]["front"]; gpc["depth"]["crestTo"] = gpc["depth"]["back"]
            for g in tg: f.s("grass", to_sheet(g, uvm), gpc["id"])
            for cx, cy, r, d in flowers:
                fg = to_sheet(flower(cx, cy, r), uvm)
                f.s("flower", fg, gpc["id"])
            pieces.append(gpc)
        return pc

    def B3(x0, x1, top, base=0.0, sink=0.012):
        """block outline from its top points (left to right); the bottom reaches below its seat (hidden)"""
        return [(x0, base - (0.03 if base <= 0 else sink))] + list(top) + [(x1, base - (0.03 if base <= 0 else sink))]

    def BOULDER(cx, cy, rx, ry, base=0.0, k=0):
        pts = [(cx + rx * math.cos(a) * (1 + 0.06 * math.sin(3 * a + k)), cy + ry * math.sin(a) * (1 + 0.05 * math.cos(2 * a + k)))
               for a in np.linspace(0, 2 * math.pi, 14, endpoint=False)]
        return [(x, max(y, base - 0.03)) for x, y in pts]

    # --- the waterfall ledge (front left, scale 0.5 drawing in the left column)
    F = FALL_UV
    rock_group("fallLedge", F,
               [(B3(-0.556, -0.434, [(-0.556, 0.044), (-0.530, 0.050), (-0.500, 0.048), (-0.474, 0.047), (-0.446, 0.047),
                                     (-0.434, 0.040)]), -0.006, 0.078, 0.005, 0.0, 0.0, "rock"),
                (B3(-0.552, -0.486, [(-0.552, 0.072), (-0.535, 0.082), (-0.505, 0.080), (-0.486, 0.068)], base=0.048), 0.024, 0.078,
                 0.006, 0.0, 0.048, "rock")],
               tufts=[(-0.528, 0.080, 0.030, 0.020, 0.030, 0.0), (-0.537, 0.0, 0.034, 0.026, -0.012, -0.10),
                      (-0.437, 0.046, 0.010, 0.016, 0.006, 0.10)],
               flowers=[(-0.521, 0.094, 0.0055, 0.028), (-0.546, 0.017, 0.0055, -0.016)],
               cracks=[[(-0.545, 0.022), (-0.518, 0.026), (-0.490, 0.020)], [(-0.540, 0.062), (-0.515, 0.066)]])
    wf = Polygon([(-0.4745, 0.047), (-0.4455, 0.047), (-0.4425, 0.0), (-0.4775, 0.0)])
    gw = f.s("water", to_sheet(wf, F), "fallLedge")          # printed as part of the ledge: the face behind the falling
                                                              # water wears the child's blue
    for xx in (-0.468, -0.460, -0.452):
        f.d([(xx / F["scale"] + F["sheetX"], 0.040 / F["scale"] + F["sheetY"]), ((xx - 0.001) / F["scale"] + F["sheetX"], 0.010 / F["scale"] + F["sheetY"])],
            LINE_DETAIL, gw, smooth=False)
    pieces.append(dict(id="waterfall", kind="fall", region="water", mapping="flow", frontUV=dict(F), sil3d=wf, top=None,
                       group="fall", geom=to_sheet(wf, F), heightMax=0.050, parts={},
                       depth={"front": -0.030, "crestFrom": -0.030, "crestTo": 0.070, "back": 0.070},
                       fall={"x": [-0.4745, -0.4455], "lip": [0.047, -0.008], "pool": [0.004, -0.030], "source": 0.070,
                             "foam3D": [-0.460, 0.004, 0.028], "foamScale": 0.30,
                             "uv": "flow: u 0..1 across, v = distance along the flow (art units) x 10, growing downstream; "
                                   "material dg_waterfall (scrolling streaks); the printed band is the child's guide only"},
                       note="the stream runs over the ledge top and drops over the lip into the pool"))
    # --- behind David (left): two stepped ledges with boulders
    rock_group("ledgeL1", {"scale": 1.0, "sheetX": 0.0, "sheetY": 0.600},
               [(B3(-0.470, -0.330, [(-0.470, 0.088), (-0.440, 0.095), (-0.400, 0.092), (-0.360, 0.096), (-0.330, 0.086)]), 0.600, 0.780, 0.008, 0.0, 0.0, "rock"),
                (B3(-0.462, -0.372, [(-0.462, 0.150), (-0.440, 0.160), (-0.410, 0.158), (-0.385, 0.150), (-0.372, 0.135)], base=0.088), 0.640, 0.780, 0.009, 0.0, 0.088, "rock"),
                (BOULDER(-0.291, 0.040, 0.046, 0.044), 0.605, 0.690, 0.016, 1.0, 0.0, "rock")],
               tufts=[(-0.352, 0.0, 0.040, 0.044, 0.594, 0.05), (-0.247, 0.0, 0.030, 0.034, 0.598, 0.10), (-0.420, 0.158, 0.030, 0.022, 0.690, 0.0)],
               flowers=[(-0.360, 0.040, 0.0085, 0.590), (-0.414, 0.172, 0.0075, 0.686)],
               cracks=[[(-0.455, 0.050), (-0.420, 0.056), (-0.385, 0.048)], [(-0.450, 0.120), (-0.415, 0.125)], [(-0.305, 0.058), (-0.288, 0.040)]])
    rock_group("ledgeL2", {"scale": 1.0, "sheetX": 0.0, "sheetY": 0.800},
               [(B3(-0.470, -0.300, [(-0.470, 0.118), (-0.430, 0.128), (-0.380, 0.122), (-0.330, 0.126), (-0.300, 0.112)]), 0.800, 0.980, 0.009, 0.0, 0.0, "rock"),
                (BOULDER(-0.414, 0.150, 0.054, 0.062, base=0.115, k=1), 0.845, 0.975, 0.020, 1.0, 0.115, "rock"),
                (BOULDER(-0.283, 0.034, 0.033, 0.036, k=2), 0.805, 0.870, 0.014, 1.0, 0.0, "rock")],
               tufts=[(-0.330, 0.124, 0.032, 0.030, 0.880, 0.0), (-0.392, 0.0, 0.040, 0.040, 0.794, -0.05)],
               flowers=[(-0.330, 0.150, 0.0085, 0.876), (-0.398, 0.034, 0.0085, 0.790)],
               cracks=[[(-0.455, 0.070), (-0.410, 0.078), (-0.360, 0.068)], [(-0.440, 0.030), (-0.400, 0.034)]])
    # --- behind Goliath (right): a ledge with a boulder, the valley wall
    rock_group("ledgeR", {"scale": 1.0, "sheetX": 0.0, "sheetY": 0.720},
               [(B3(0.300, 0.470, [(0.300, 0.105), (0.340, 0.122), (0.390, 0.118), (0.440, 0.128), (0.470, 0.118)]), 0.720, 0.950, 0.008, 0.0, 0.0, "rock"),
                (B3(0.352, 0.466, [(0.352, 0.172), (0.380, 0.190), (0.420, 0.186), (0.466, 0.176)], base=0.120), 0.780, 0.950, 0.009, 0.0, 0.120, "rock"),
                (BOULDER(0.272, 0.036, 0.040, 0.038, k=3), 0.725, 0.800, 0.016, 1.0, 0.0, "rock")],
               tufts=[(0.322, 0.110, 0.030, 0.028, 0.760, 0.0), (0.312, 0.0, 0.034, 0.034, 0.716, 0.08)],
               flowers=[(0.318, 0.133, 0.0085, 0.756)],
               cracks=[[(0.330, 0.060), (0.380, 0.066), (0.430, 0.058)], [(0.385, 0.150), (0.430, 0.155)]])
    # --- valley floor between the actors, and the two small boulders right of Goliath's feet (front zone: low)
    rock_group("rocksM", {"scale": 1.0, "sheetX": 0.0, "sheetY": 0.740},
               [(BOULDER(-0.058, 0.032, 0.047, 0.040, k=4), 0.740, 0.800, 0.014, 1.0, 0.0, "rock"),
                (BOULDER(0.026, 0.018, 0.020, 0.022, k=5), 0.755, 0.790, 0.010, 1.0, 0.0, "rock")],
               tufts=[(-0.006, 0.0, 0.026, 0.028, 0.736, 0.0)], flowers=[])
    rock_group("rockFR1", {"scale": 1.0, "sheetX": 0.0, "sheetY": 0.060},
               [(BOULDER(0.442, 0.022, 0.028, 0.030, k=6), 0.060, 0.130, 0.012, 1.0, 0.0, "rock")],
               tufts=[(0.414, 0.0, 0.020, 0.024, 0.056, -0.08)], flowers=[])
    rock_group("rockFR2", {"scale": 1.0, "sheetX": 0.0, "sheetY": 0.160},
               [(BOULDER(0.444, 0.013, 0.022, 0.022, k=7), 0.160, 0.210, 0.010, 1.0, 0.0, "rock")])

    # ================= ground (top-down, §11.9 rule): the pool and the five smooth stones, >= 6 mm from the page edge
    pool = blob([(-0.500, -0.014), (-0.455, -0.010), (-0.412, -0.022), (-0.384, -0.058), (-0.372, -0.108), (-0.374, -0.158),
                 (-0.396, -0.190), (-0.432, -0.200), (-0.468, -0.194), (-0.490, -0.165), (-0.498, -0.120), (-0.497, -0.065)], 6)
    pool = pool.intersection(box(-0.501, -0.204, 0.5, -0.008))
    wg = f.s("water", pool, "brook")
    for (x, y) in ((-0.470, -0.050), (-0.450, -0.165), (-0.395, -0.075)):
        f.d([(x - 0.008, y), (x, y - 0.004), (x + 0.009, y)], LINE_DETAIL * 0.9, wg)
    for k, (sx_, sy_) in enumerate(STONES_SHEET):
        f.s("pebbles", ell(sx_, sy_, 0.0068, 0.0056, 15 * k), "fiveStones")
    pieces.append(dict(id="brook", kind="water", region="water", mapping="none", geom=pool, heightMax=0.004, group="brook",
                       note="the POOL under the waterfall (node keeps the old name 'brook'): clear water film over the printed "
                            "pool; the ground has a HOLE here (ground.mask 255) so the real paper (the child's colour) shows "
                            "through; a low limestone rim and rim boulders (constant UV) around it; outside the scanned art rectangle"))
    pieces.append(dict(id="fiveStones", kind="stones", region="pebbles", mapping="constant",
                       geom=unary_union([ell(x, y, 0.0068, 0.0056) for x, y in STONES_SHEET]), heightMax=0.008, group="brook",
                       stonesSheet=[[x, y] for x, y in STONES_SHEET],
                       note="five smooth stones (1 Sam 17:40) in the pool; constant UV = desert.stoneUV"))
    return f, pieces


def stage_band(sheetx):
    """Flat stage: every acting position and walk path, buffered by the actor's footprint. Sheet coords (ys = -z)."""
    tl = json.load(open(TIMELINE))
    R = {"david": 0.075, "goliath": 0.170}
    pos = {"david": (sheetx["david"], 0.0), "goliath": (sheetx["goliath"], 0.0)}
    geoms = [Point(pos[c][0], -pos[c][1]).buffer(R[c]) for c in pos]
    pts = []
    for a in sorted(tl["acting"], key=lambda a: a["t"]):
        if "to" in a:
            c = a["who"]; x0, z0 = pos[c]; x1, z1 = a["to"]
            geoms.append(LineString([(x0, -z0), (x1, -z1)]).buffer(R[c]))
            pos[c] = (x1, z1); pts.append((a["t"], c, x1, z1))
    return unary_union(geoms), pts


def footprint(pc):
    """3D ground footprint of a raised piece, in sheet coords (x, ys = -z)."""
    if pc.get("mapping") not in ("front", "flow"): return pc["geom"]
    x0, _, x1, _ = pc["sil3d"].bounds
    d = pc["depth"]
    if pc["kind"] == "banner":
        bx = pc["banner"]["poleBase3D"][0]; return Point(bx, d["front"]).buffer(0.006)
    return box(x0, d["front"], x1, d["back"])


def heightfield(pieces, X, Dd):
    """Page heightfield H[d, x] and owner index (-1 = flat ground) from the front pieces' 3D description.
    Front slope: smoothstep from the front foot to the crest; plateau; steep back slope (hidden from the viewer)."""
    import numpy as np
    H = np.zeros((len(Dd), len(X)), np.float32); OWN = np.full(H.shape, -1, np.int16)
    xx, dd = np.meshgrid(X, Dd)
    for k, pc in enumerate(pieces):
        if pc.get("mapping") != "front" or pc["kind"] == "banner": continue
        d = pc["depth"]
        if pc["kind"] == "ledge":                       # each block: its own outline and depth band, steep walls
            h = np.zeros_like(H)
            for b in pc["blocks"]:
                bp = Polygon(b["ring"]); bt = top_of(bp, 40)
                topx = np.interp(xx, bt[0], bt[1], left=0, right=0)
                e = np.minimum(dd - b["front"], b["back"] - dd)
                h = np.maximum(h, topx * np.clip(e / max(0.004, b["bevel"]), 0, 1) ** 0.5)
        elif pc["kind"] == "tent":
            t = pc["tent"]; cx, w = t["centreX"], t["width"]
            a = np.clip(1 - np.abs(xx - cx) / (w / 2), 0, 1)
            inside = (np.abs(xx - cx) <= w / 2) & (dd >= d["front"]) & (dd <= d["back"])
            h = np.where(inside, t["baseY"] - t["skirt"] + t["skirt"] + t["height"] * a, 0)
        else:
            tp = pc["top"] if pc.get("top") else top_of(pc["sil3d"], 40)
            topx = np.interp(xx, tp[0], tp[1], left=0, right=0)
            if pc["kind"] in ("rock", "army", "grass"):
                e = np.minimum(dd - d["front"], d["back"] - dd)
                prof = np.clip(e / 0.012, 0, 1) ** 0.5
            else:
                t1 = np.clip((dd - d["front"]) / max(1e-6, d["crestFrom"] - d["front"]), 0, 1)
                rise = t1 * t1 * (3 - 2 * t1)
                t2 = np.clip((dd - d["crestTo"]) / max(1e-6, d["back"] - d["crestTo"]), 0, 1)
                fall = 1 - t2 * t2
                prof = np.where(dd < d["crestFrom"], rise, np.where(dd > d["crestTo"], fall, 1.0))
                prof = np.where((dd < d["front"]) | (dd > d["back"]), 0, prof)
            h = topx * prof
        m = h > H + 1e-6
        H = np.where(m, h, H); OWN = np.where(m, k, OWN)
    return H, OWN


# ---------------------------------------------------------------------------------------------- checks
def visible_pieces(f):
    res = []; n = len(f.shapes)
    for i, (region, g, tag) in enumerate(f.shapes):
        above = unary_union([h for _, h, _ in f.shapes[i + 1:]]) if i + 1 < n else None
        v = g.difference(above) if above is not None and not above.is_empty else g
        for p in polys(v):
            if p.area > 1e-9: res.append((region, tag, p))
    return res


def inscribed_d(p):
    c = polylabel(p, tolerance=0.0002)
    return 2 * p.exterior.distance(c) if p.contains(c) else 0.0


def check(name, fig, report):
    pieces = visible_pieces(fig)
    small = []
    for region, tag, p in pieces:
        if p.buffer(-LINE_OUTER / 2).is_empty: continue      # buried under the outline ink: not a colourable cell
        d = inscribed_d(p)
        if d < REGION_MIN_D: small.append((round(d * PX, 1), region, tag, round(p.area * PX * PX)))
    small.sort()
    slivers = [s for s in small if s[0] < SLIVER_D * PX]
    tiny = [s for s in small if s[0] >= SLIVER_D * PX]
    cutting = 0                                  # a decorative line cuts a region only if BOTH ends touch its edge
    for l, w, parent in fig.decor:
        if parent is None: continue
        ends = [parent.exterior.distance(Point(pt)) < 0.004 for pt in (l.coords[0], l.coords[-1])]
        if all(ends): cutting += 1
    report[name] = {"pieces": len(pieces), "slivers(<6px)": slivers, "small(6-12px)": tiny, "decorCuttingRegion": cutting}
    return slivers, cutting


# ---------------------------------------------------------------------------------------------- bones
def bones_for(P, arms, fists, extra, head_depth):
    b = {}
    def put(n, h, t, parent, z0=0.0, z1=0.0):
        b[n] = {"head": [round(h[0], 4), round(h[1], 4), round(z0, 4)], "tail": [round(t[0], 4), round(t[1], 4), round(z1, 4)], "parent": parent}
    hipY = P["hip"][1]; headH = P["skullTop"] - P["chin"]
    put("root", (0, 0), (0, P["height"] * 0.1), None)
    put("hips", (0, hipY), (0, P["waistY"]), "root")
    put("spine", (0, P["waistY"]), (0, P["chestY"]), "hips")
    put("chest", (0, P["chestY"]), (0, P["neckBase"]), "spine")
    hb = P["chin"] + headH * 0.25
    put("neck", (0, P["neckBase"]), (0, hb), "chest")
    put("head", (0, hb), (0, P["skullTop"]), "neck")
    put("jaw", (0, P["earY"][0] - headH * 0.02), (0, P["chin"] + headH * 0.03), "head", -head_depth * 0.05, head_depth * 0.40)
    for sd, suf in ((1, "L"), (-1, "R")):
        S, E, W, H, d = arms[sd]
        hl = P["hand"]
        put("shoulder" + suf, (sd * P["shoulder"][0] * 0.22, P["neckBase"] - headH * 0.05), S, "chest")
        put("upperArm" + suf, S, E, "shoulder" + suf)
        put("forearm" + suf, E, W, "upperArm" + suf)
        K = along(W, d, hl * 0.45)
        put("hand" + suf, W, K, "forearm" + suf)
        thumb0 = along(W, d, hl * 0.12)
        if fists.get(sd):                       # curled at rest: fingers wrap the grip, tips point back (-Z) under it
            put("fingers" + suf, K, along(K, d, hl * 0.22), "hand" + suf, 0.0, -hl * 0.06)
            put("fingerTips" + suf, along(K, d, hl * 0.22), along(K, d, hl * 0.18), "fingers" + suf, -hl * 0.06, -hl * 0.22)
            put("thumb" + suf, thumb0, along(K, d, hl * 0.10), "hand" + suf, hl * 0.12, hl * 0.18)
        else:                                   # open, fingers together and straight
            put("fingers" + suf, K, along(K, d, hl * 0.30), "hand" + suf)
            put("fingerTips" + suf, along(K, d, hl * 0.30), along(K, d, hl * 0.55), "fingers" + suf)
            put("thumb" + suf, thumb0, along(W, d, hl * 0.55), "hand" + suf, hl * 0.12, hl * 0.30)
        x = sd * P["hip"][0]; kx, ky = sd * P["knee"][0], P["knee"][1]; axx, ay = sd * P["ankle"][0], P["ankle"][1]
        put("thigh" + suf, (x, hipY), (kx, ky), "hips")
        put("shin" + suf, (kx, ky), (axx, ay), "thigh" + suf)
        put("foot" + suf, (axx, ay), (axx, ay * 0.25), "shin" + suf, 0.0, P["footLen"] * 0.62)
        put("toe" + suf, (axx, ay * 0.25), (axx, ay * 0.2), "foot" + suf, P["footLen"] * 0.62, P["footLen"] * 0.92)
    for n, (h, t, parent, z0, z1) in extra.items():
        put(n, h, t, parent, z0, z1)
    return b


def sheet_bones(bones, sx, sy=SHEET_Y):
    return {n: dict(v, head=[round(v["head"][0] + sx, 4), round(v["head"][1] + sy, 4)] + v["head"][2:],
                    tail=[round(v["tail"][0] + sx, 4), round(v["tail"][1] + sy, 4)] + v["tail"][2:]) for n, v in bones.items()}


def bbox(g):
    x0, y0, x1, y1 = g.bounds
    return [round(x0, 4), round(y0, 4), round(x1, 4), round(y1, 4)]


def to_page_rect(b):
    x0, y0, x1, y1 = b
    X0 = ART[0] + (x0 + 0.5) * PX; X1 = ART[0] + (x1 + 0.5) * PX
    Y0 = ART_BOTTOM_PX - y1 * PX; Y1 = ART_BOTTOM_PX - y0 * PX
    return [round(X0), round(Y0), round(X1 - X0), round(Y1 - Y0)]


def ring(p, nd=4, tol=0.0008):
    return [[round(x, nd), round(y, nd)] for x, y in p.simplify(tol).exterior.coords]


def coords(g, nd=4):
    """largest polygon only (kept for single-part geometry)"""
    return ring(max(polys(g), key=lambda q: q.area), nd)


def coords_all(g, nd=4, tol=0.0008):
    """EVERY polygon of g, largest first (QA T12: the stage band has two parts)"""
    return [ring(p, nd, tol) for p in sorted(polys(g), key=lambda q: -q.area)]


# ---------------------------------------------------------------------------------------------- sheet / lineup / palette
SHEET_T = mapper(ART[0] + 0.5 * PX, ART_BOTTOM_PX, PX)


def sheet_header(design, W, Hh):
    body = []
    for cx, cy in MARKERS:
        body.append(f'<rect x="{cx - MARKER_SIZE / 2}" y="{cy - MARKER_SIZE / 2}" width="{MARKER_SIZE}" height="{MARKER_SIZE}" fill="#000"/>')
    t = design["sheet"]["title"]; n = len(t["hanzi"]); bx, gp = t["box"], t["gap"]
    x0 = (W - (n * bx + (n - 1) * gp)) / 2; top = t["cy"] - bx / 2
    for i, (ch, py) in enumerate(zip(t["hanzi"], t["pinyin"].split())):
        x = x0 + i * (bx + gp)
        body.append(f'<rect x="{x}" y="{top}" width="{bx}" height="{bx}" fill="none" stroke="#CD3C3C" stroke-width="3"/>')
        body.append(f'<line x1="{x}" y1="{top + bx / 2}" x2="{x + bx}" y2="{top + bx / 2}" stroke="#CD3C3C" stroke-width="1" stroke-dasharray="6 6"/>')
        body.append(f'<line x1="{x + bx / 2}" y1="{top}" x2="{x + bx / 2}" y2="{top + bx}" stroke="#CD3C3C" stroke-width="1" stroke-dasharray="6 6"/>')
        body.append(text(x + bx / 2, top + bx * 0.80, ch, int(bx * 0.78), cls="kai", fill="#1E1E1E"))
        body.append(text(x + bx / 2, top - 9, py, 20, cls="kai", fill="#464646"))
    ey = top + bx + 36
    body.append(text(W / 2, ey, t["english"], 32, weight="bold"))
    body.append(text(W / 2, ey + 30, t["label"], 18, fill="#787878"))
    f1, f2 = design["sheet"]["footer"]["lines"]; fx, fy, fw, fh = design["sheet"]["footer"]["rect"]
    body.append(text(fx + fw / 2, fy + 48, f1, 24, fill="#787878"))
    body.append(text(fx + fw / 2, fy + 83, f2, 20, fill="#9A9A9A"))
    return body


def render_sheet(davS, golS, desert, design, name, colours, annotate=False, stage=None, pieces=None, acting=None):
    W, Hh = PAGE
    body = sheet_header(design, W, Hh)
    pal = lambda c: PALETTE[c] if colours else None
    body.append(fig_svg(desert, SHEET_T, PX, pal("desert")))
    body.append(fig_svg(davS, SHEET_T, PX, pal("david")))
    body.append(fig_svg(golS, SHEET_T, PX, pal("goliath")))
    if annotate:
        A = "#1F8FD6"; Rr = "#E8553D"; Gg = "#3FB36B"
        body.append(f'<rect x="{ART[0]}" y="{ART[1]}" width="{ART[2]}" height="{ART[3]}" fill="none" stroke="{A}" stroke-width="3" stroke-dasharray="14 8"/>')
        body.append(text(ART[0] + 8, ART[1] + 24, f"art rect {list(ART)} = scanned texture · 1.0 × {ART_H:.3f}", 19, "start", fill=A))
        body.append(f'<path d="{path_d(stage, SHEET_T)}" fill="{Rr}" fill-opacity="0.13" stroke="{Rr}" stroke-width="2" stroke-dasharray="8 5"/>')
        body.append(text(ART[0] + 560, ART_BOTTOM_PX + 120, "FLAT STAGE (nothing above 0.010)", 18, fill=Rr, weight="bold"))
        for t, c, x, z in acting:
            X, Y = SHEET_T(x, -z)
            body.append(f'<circle cx="{X:.1f}" cy="{Y:.1f}" r="6" fill="{Rr}"/>')
            body.append(text(X + 8, Y - 6, f"{t:g}s", 14, "start", fill=Rr))
        Pu = "#7A5BC7"
        for pc in pieces:                       # 3D ground footprints of the raised pieces (dashed)
            if pc.get("mapping") == "front" and pc["kind"] not in ("tent", "banner") and pc["group"] != "pano":
                body.append(f'<path d="{path_d(footprint(pc), SHEET_T)}" fill="none" stroke="{Pu}" stroke-width="1.6" stroke-dasharray="4 4"/>')
        body.append(f'<path d="{path_d(box(-0.59, PANO_DEPTH["front"], 0.59, PANO_DEPTH["back"]), SHEET_T)}" fill="{Pu}" fill-opacity="0.06" '
                    f'stroke="{Pu}" stroke-width="1.6" stroke-dasharray="4 4"/>')
        X_, Y_ = SHEET_T(0.33, 1.45)
        body.append(text(X_, Y_, "3D footprint of the far panorama (z -0.98..-1.475)", 14, fill=Pu))
        pb = box(-0.236, 1.0, 0.236, ART_H - 0.02)
        body.append(f'<path d="{path_d(pb, SHEET_T)}" fill="none" stroke="{Gg}" stroke-width="2"/>')
        body.append(text(ART[0] + 500, ART[1] - 6, "far panorama drawing (FRONT, scale 2.5, sheetY 1.000) - stands 3D at z -0.98...-1.475", 15, fill=Gg))
        for pc in pieces:
            if pc["kind"] in ("tent", "banner", "army", "grass", "fall") or pc["id"] in ("hillIsrael", "hillPhil", "mountains"): continue
            b = pc["geom"].bounds; X, Y = SHEET_T((b[0] + b[2]) / 2, b[1])
            if pc["group"] == "brook": X, Y = SHEET_T(b[2] + 0.075, (b[1] + b[3]) / 2 - (0.03 if pc["kind"] == "stones" else -0.05))
            lab = f'{pc["id"]} h{pc["heightMax"]:.2f}' + (f' z{-pc["depth"]["front"]:+.2f}..{-pc["depth"]["back"]:+.2f}' if pc.get("mapping") == "front" else "")
            body.append(f'<text x="{X:.1f}" y="{Y + 16:.1f}" font-size="13" text-anchor="middle" fill="#0B5A8C" font-weight="bold" '
                        f'stroke="#FFFFFF" stroke-width="4" paint-order="stroke">{escape(lab)}</text>')
        for pid, (lx, ly) in (("hillIsrael", (-0.14, 1.205)), ("hillPhil", (0.14, 1.205))):
            pc = [q for q in pieces if q["id"] == pid][0]
            X, Y = SHEET_T(lx, ly)
            body.append(f'<text x="{X:.1f}" y="{Y:.1f}" font-size="13" text-anchor="middle" fill="#0B5A8C" font-weight="bold" '
                        f'stroke="#FFFFFF" stroke-width="4" paint-order="stroke">{pid} h{pc["heightMax"]:.2f} (3D)</text>')
        for nm, r in design["sheet"]["figureRectsPx"].items():
            body.append(f'<rect x="{r[0]}" y="{r[1]}" width="{r[2]}" height="{r[3]}" fill="none" stroke="{Gg}" stroke-width="2"/>')
            body.append(text(r[0] + r[2] / 2, r[1] - 8, f"{nm} drawing (UV0 front projection)", 16, fill=Gg))
        bx = design["desert"]["brookStripPx"]
        body.append(f'<rect x="{bx[0]}" y="{bx[1]}" width="{bx[2]}" height="{bx[3]}" fill="none" stroke="#7A5BC7" stroke-width="2" stroke-dasharray="5 4"/>')
        body.append(text(bx[0] + bx[2] + 6, bx[1] + 28, "brook strip (outside the scan)", 14, "start", fill="#7A5BC7"))
        for z, lab in ((-1.0, "z = −1.0"), (-0.35, "z = −0.35")):
            Y = ART_BOTTOM_PX - (-z) * PX
            body.append(f'<line x1="{ART[0] - 30}" y1="{Y}" x2="{ART[0]}" y2="{Y}" stroke="{A}" stroke-width="2"/>')
            body.append(text(ART[0] - 34, Y + 5, lab, 14, "end", fill=A))
        for nm, sx in (("david", D["sheetX"]), ("goliath", G["sheetX"])):
            X = ART[0] + (sx + 0.5) * PX
            body.append(text(X, ART_BOTTOM_PX + 22, f"x={sx:+.3f}", 16, fill=A))
    write_svg_png(name, W, Hh, "\n".join(body), bg="#FFFFFF")


def render_chars_only(davS, golS):
    W, Hh = PAGE
    body = [fig_svg(davS, SHEET_T, PX, PALETTE["david"]), fig_svg(golS, SHEET_T, PX, PALETTE["goliath"])]
    return write_svg_png("_chars-only", W, Hh, "\n".join(body), transparent=True)


def render_lineup(davS, golS):
    s = 820; W = 1040; Hh = 900; base = 830; ox = W / 2 - 0.06 * s
    T = mapper(ox, base, s)
    body = [text(40, 48, "比例 Scale — 大卫 0.30（5.5 头身）· 歌利亚 0.80（7.4 头身）· 约 2.7 倍", 24, "start", weight="bold")]
    for f, c in ((davS, "david"), (golS, "goliath")):
        body.append(fig_svg(f.translate(0, -SHEET_Y), T, s, PALETTE[c], shade=0.004 if c == "david" else 0.006, lw=0.9))
    body.append(f'<line x1="20" y1="{base}" x2="{W - 20}" y2="{base}" stroke="#6B5B4A" stroke-width="3"/>')
    for hgt, lab in ((0.30, "0.30"), (0.80, "0.80")):
        y = base - hgt * s
        body.append(f'<line x1="40" y1="{y}" x2="{W - 40}" y2="{y}" stroke="#E8553D" stroke-width="2" stroke-dasharray="10 8"/>')
        body.append(text(W - 44, y - 8, lab, 22, "end", fill="#E8553D"))
    for P, sx in ((D, D["sheetX"]), (G, G["sheetX"])):
        hu = P["skullTop"] - P["chin"]; X = ox + (sx + (0.14 if P is D else 0.40)) * s
        for i in range(int(P["skullTop"] / hu) + 1):
            y = base - i * hu * s
            body.append(f'<line x1="{X - 8}" y1="{y:.1f}" x2="{X + 8}" y2="{y:.1f}" stroke="#1F8FD6" stroke-width="2"/>')
        body.append(f'<line x1="{X}" y1="{base}" x2="{X}" y2="{base - P["skullTop"] * s:.1f}" stroke="#1F8FD6" stroke-width="2"/>')
    write_svg_png("lineup-scale", W, Hh, "\n".join(body))


def render_palette():
    rows = [(c, r, v) for c in PALETTE for r, v in PALETTE[c].items()]
    W = 1640; rowh = 50; per = (len(rows) + 2) // 3; Hh = 110 + rowh * per
    body = [text(40, 56, "示范调色板 Demo palette — 每个区域一种蜡笔色（都通过 App 的去线规则）", 28, "start", weight="bold")]
    who = {"david": "大卫", "goliath": "歌利亚", "desert": "以拉谷"}
    for i, (c, r, (hx, zh, en)) in enumerate(rows):
        col, rr = i // per, i % per
        x = 40 + col * 540; y = 86 + rr * rowh
        body.append(f'<rect x="{x}" y="{y}" width="74" height="38" rx="8" fill="{hx}" stroke="{INK}" stroke-width="3"/>')
        body.append(text(x + 88, y + 26, f"{who[c]} · {zh} {en}  {hx}", 18, "start"))
    write_svg_png("palette", W, Hh, "\n".join(body))


# ---------------------------------------------------------------------------------------------- ground + AR mock (§12)
GROUND = {"stone": "#E9DDBF", "grass": "#9CC46A", "finePeriod": 0.05, "fineContrast": 0.03, "patchPeriod": 0.30,
          "patchContrast": 0.06, "slabPeriod": 0.11, "slabJitter": 0.9, "seamWidth": [0.015, 0.07], "seamDark": 0.035,
          "grassPeriod": 0.14, "grassEdge": [0.18, 0.55], "grassBreakup": 0.30, "grassAmt": 0.70, "grassTone": 0.08,
          "paperLo": 0.60, "paperHi": 0.86, "maskDilate": 0.008}
WORK = os.environ.get("DG_WORK", "/tmp/dg_work")


def page_xd(Wp, Hp):
    import numpy as np
    jj, ii = np.meshgrid(np.arange(Wp) + 0.5, np.arange(Hp) + 0.5)
    return (jj - (ART[0] + 0.5 * PX)) / PX, (ART_BOTTOM_PX - ii) / PX          # x, d (= ys = -z)


def value_noise(x, y, seed):
    """smooth value noise in [-1, 1] (period 1 lattice), the same idea the shader may take from a noise texture"""
    import numpy as np
    rng = np.random.default_rng(seed); lat = rng.uniform(-1, 1, (64, 64)).astype(np.float32)
    xi = np.floor(x).astype(int); yi = np.floor(y).astype(int); fx = x - xi; fy = y - yi
    fx = fx * fx * (3 - 2 * fx); fy = fy * fy * (3 - 2 * fy)
    g = lambda a, b: lat[(b) % 64, (a) % 64]
    return (g(xi, yi) * (1 - fx) * (1 - fy) + g(xi + 1, yi) * fx * (1 - fy) + g(xi, yi + 1) * (1 - fx) * fy + g(xi + 1, yi + 1) * fx * fy)


def voronoi_f1f2(x, y, seed, jitter):
    """distances to the nearest and second-nearest jittered cell point (period-1 cells, 64 x 64 hashed lattice)"""
    import numpy as np
    lat = np.random.default_rng(seed).uniform(0, 1, (64, 64, 2)).astype(np.float32)
    xi, yi = np.floor(x).astype(int), np.floor(y).astype(int)
    f1 = np.full(x.shape, 9.0, np.float32); f2 = np.full(x.shape, 9.0, np.float32)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            cx, cy = xi + dx, yi + dy
            o = lat[cy % 64, cx % 64]
            px = cx + 0.5 + jitter * (o[..., 0] - 0.5); py = cy + 0.5 + jitter * (o[..., 1] - 0.5)
            dd = np.hypot(px - x, py - y)
            f2 = np.where(dd < f1, f1, np.minimum(f2, dd)); f1 = np.minimum(f1, dd)
    return f1, f2


def ground_rgb(x, d):
    """The valley ground of §14.4 (page units): warm cream limestone slabs with soft patches of grass."""
    import numpy as np
    G = GROUND
    hexc = lambda h: np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], np.float32)
    n1 = value_noise(x / G["finePeriod"], d / G["finePeriod"], 11)
    n2 = value_noise(x / G["patchPeriod"] + 7.3, d / G["patchPeriod"], 12)
    n3 = value_noise(x / G["grassPeriod"] + 3.1, d / G["grassPeriod"] + 1.7, 13)
    f1, f2 = voronoi_f1f2(x / G["slabPeriod"], d / G["slabPeriod"], 14, G["slabJitter"])
    lo, hi = G["seamWidth"]; t = np.clip((f2 - f1 - lo) / (hi - lo), 0, 1); seam = 1 - t * t * (3 - 2 * t)
    stone = hexc(G["stone"])[None, None] * ((1 + G["patchContrast"] * n2 + G["fineContrast"] * n1) * (1 - G["seamDark"] * seam))[..., None]
    lo, hi = G["grassEdge"]; t = np.clip((n3 + G["grassBreakup"] * n1 - lo) / (hi - lo), 0, 1)
    g = (t * t * (3 - 2 * t) * G["grassAmt"])[..., None]
    grass = hexc(G["grass"])[None, None] * (1 + G["grassTone"] * n1)[..., None]
    return np.clip(stone * (1 - g) + grass * g, 0, 255)


def erase_lines(rgb, markers=True):
    """the app's line-erase, roughly (fills ink from its non-ink neighbours) at page resolution"""
    import numpy as np
    a = rgb.astype(np.float32); h, w, _ = a.shape
    mx_, mn = a.max(2), a.min(2); ink = (mx_ < 175) & (mx_ - mn < 45)
    ink = ink | np.roll(ink, 1, 0) | np.roll(ink, -1, 0) | np.roll(ink, 1, 1) | np.roll(ink, -1, 1)
    known = ~ink; out = a.copy()
    for _ in range(8):
        acc = np.zeros_like(out); cnt = np.zeros((h, w, 1), np.float32)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)):
            acc += np.roll(np.roll(out * known[..., None], dy, 0), dx, 1); cnt += np.roll(np.roll(known, dy, 0), dx, 1)[..., None]
        fill = (~known) & (cnt[..., 0] > 0)
        out[fill] = acc[fill] / cnt[fill]; known = known | fill
    return out


def ground_mask(chars, pieces):
    """page-size L image: 0 = sand (procedural), 128 = scan colour where painted else sand, 255 = hole (real paper shows)."""
    from PIL import Image, ImageDraw
    W, Hh = PAGE
    m = Image.new("L", (W, Hh), 0); dr = ImageDraw.Draw(m)
    dr.rectangle([ART[0], ART[1], ART[0] + ART[2] - 1, ART[1] + ART[3] - 1], fill=128)
    sand = [chars.buffer(GROUND["maskDilate"])]
    for pc in pieces:
        if pc.get("mapping") in ("front", "flow"):
            sand.append(pc["geom"].buffer(GROUND["maskDilate"]))
    sand = unary_union(sand).intersection(box(-0.5, 0, 0.5, ART_H))
    for p in polys(sand):
        dr.polygon([SHEET_T(x, y) for x, y in p.exterior.coords], fill=0)
        for r in p.interiors: dr.polygon([SHEET_T(x, y) for x, y in r.coords], fill=128)
    hole = [pc for pc in pieces if pc["id"] == "brook"][0]["geom"].buffer(-0.002)
    for p in polys(hole):
        dr.polygon([SHEET_T(x, y) for x, y in p.exterior.coords], fill=255)
    m.save(os.path.join(HERE, "ground-mask.png"))
    return m, sand, hole


def render_ar_mock(pieces, mask, stage_pos, shots):
    """Bakes the ground + scanned-page images, writes the page heightfield, and has Blender render real 3D views
    (the character GLBs in rest pose on their marks, the desert volumes from design.json, front / top-down UV rules)."""
    import numpy as np
    from PIL import Image
    os.makedirs(WORK, exist_ok=True)
    demo = np.asarray(Image.open(os.path.join(HERE, "sheet-mock-demo-colour.png")).convert("RGB")).astype(np.float32)
    Hp, Wp, _ = demo.shape
    er = erase_lines(demo)
    x, d = page_xd(Wp, Hp)
    sand = ground_rgb(x, d)
    M = np.asarray(mask)
    lo, hi = GROUND["paperLo"], GROUND["paperHi"]
    t = np.clip((er.min(2) / 255 - lo) / (hi - lo), 0, 1); paper = (t * t * (3 - 2 * t))[..., None]
    ground = np.where((M == 128)[..., None], er * (1 - paper) + sand * paper, sand)
    ground = np.where((M == 255)[..., None], demo, ground)
    for (sx_, sy_) in [pc for pc in pieces if pc["id"] == "fiveStones"][0]["stonesSheet"]:   # the 3D stones (constant UV)
        X, Y = SHEET_T(sx_, sy_); r = 0.0068 * PX
        yy, xx = np.ogrid[:Hp, :Wp]; st = ((xx - X) / r) ** 2 + ((yy - Y) / (0.8 * r)) ** 2 < 1
        ground[st] = (201, 195, 182)
    Image.fromarray(ground.astype(np.uint8)).save(os.path.join(WORK, "ar_ground.png"))
    Image.fromarray(ground.astype(np.uint8)).resize((Wp // 2, Hp // 2), Image.LANCZOS).save(os.path.join(HERE, "ground-sand-demo.png"))
    sandF = np.array([int(PALETTE["desert"]["rock"][0][i:i + 2], 16) for i in (1, 3, 5)], np.float32)
    Image.fromarray((er * (1 - paper) + sandF * paper).astype(np.uint8)).save(os.path.join(WORK, "ar_front.png"))
    Image.fromarray(er.astype(np.uint8)).save(os.path.join(WORK, "ar_chars.png"))
    STEP = 0.0025
    X = np.arange(-0.62, 0.62 + 1e-9, STEP).astype(np.float32); Dd = np.arange(-0.244, 1.510 + 1e-9, STEP).astype(np.float32)
    H, OWN = heightfield(pieces, X, Dd)
    for (sx_, sy_) in [pc for pc in pieces if pc["id"] == "fiveStones"][0]["stonesSheet"]:
        xx, dd = np.meshgrid(X, Dd); r2 = ((xx - sx_) / 0.0068) ** 2 + ((dd - sy_) / 0.0056) ** 2
        H = np.maximum(H, np.where(r2 < 1, 0.008 * np.sqrt(np.clip(1 - r2, 0, 1)), 0)).astype(np.float32)
    maps = np.array([[pc["frontUV"]["scale"], pc["frontUV"]["sheetX"], pc["frontUV"]["sheetY"]] if pc.get("mapping") == "front"
                     else [1, 0, 0] for pc in pieces], np.float32)
    np.savez_compressed(os.path.join(WORK, "ar_mock_grid.npz"), X=X, D=Dd, H=H, OWN=OWN, MAPS=maps)
    banners = []
    for pc in pieces:
        if pc["kind"] == "banner":
            b = pc["banner"]
            banners.append({"cloth": [list(p) for p in pc["sil3d"].exterior.coords], "pole": b["poleBase3D"] + [b["poleHeight"]],
                            "map": pc["frontUV"]})
    scene = {"page": [Wp, Hp], "art": list(ART), "px": PX, "artBottomPx": ART_BOTTOM_PX, "banners": banners,
             "models": {c: os.path.join(ROOT, "assets", "david-goliath", "model", f"{c}.glb") for c in ("david", "goliath")},
             "stage": stage_pos, "shots": shots, "work": WORK, "out": HERE}
    json.dump(scene, open(os.path.join(WORK, "ar_mock_scene.json"), "w"))
    exe = os.environ.get("BLENDER", "blender")
    log = os.path.join(WORK, "ar_mock_blender.log")
    try:
        with open(log, "w") as lf:
            r = subprocess.run([exe, "-b", "--factory-startup", "--python", os.path.join(HERE, "ar_mock_blender.py"), "--",
                                os.path.join(WORK, "ar_mock_scene.json")], stdout=lf, stderr=subprocess.STDOUT, timeout=900)
        ok = r.returncode == 0 and "AR_MOCK_OK" in open(log).read()
    except (OSError, subprocess.TimeoutExpired) as e:
        ok = False; print("AR mock: Blender not run:", e)
    if not ok: print(f"WARN: AR mock render failed, see {log}")
    return ok


# ---------------------------------------------------------------------------------------------- scan simulation
def scan_sim():
    """Port of web/vision.js eraseLines(radius 4) on the demo sheet's art rect at 1024^2: what the models wear."""
    import numpy as np
    from PIL import Image
    sheet = Image.open(os.path.join(HERE, "sheet-mock-demo-colour.png")).convert("RGB")
    art = sheet.crop((ART[0], ART[1], ART[0] + ART[2], ART[1] + ART[3])).resize((1024, 1024), Image.LANCZOS)
    a = np.asarray(art).astype(np.int32); Hh, W, _ = a.shape
    mx_, mn = a.max(2), a.min(2); ink = (mx_ < 175) & (mx_ - mn < 45)
    best = np.full((Hh, W), -1); out = a.copy()
    pad = 4; ap = np.pad(a, ((pad, pad), (pad, pad), (0, 0)), constant_values=0)
    ip = np.pad(ink, pad, constant_values=True); sp = ap.sum(2)
    for r in range(1, 5):
        for dx, dy in ((r, 0), (-r, 0), (0, r), (0, -r), (r, r), (-r, -r), (r, -r), (-r, r)):
            sl = (slice(pad + dy, pad + dy + Hh), slice(pad + dx, pad + dx + W))
            cand = (~ip[sl]) & (sp[sl] > best) & ink
            best = np.where(cand, sp[sl], best)
            out[cand] = ap[sl][cand]
    left = ink & (best < 0)
    clean = Image.fromarray(out.astype(np.uint8))
    both = Image.new("RGB", (2048 + 30, 1024), "#FBF5E6"); both.paste(art, (0, 0)); both.paste(clean, (1054, 0))
    both.save(os.path.join(HERE, "scan-sim-texture.png"))
    return {"inkPixelsBefore": int(ink.sum()), "inkPixelsKept": int(left.sum()),
            "keptFraction": round(float(left.sum()) / max(1, int(ink.sum())), 3)}


# ---------------------------------------------------------------------------------------------- main
HEIGHT_CAP = {"mountain": 0.50, "hill": 0.40, "army": 0.46, "tent": 0.50, "banner": 0.53, "ledge": 0.26, "grass": 0.20,
              "fall": 0.06, "rocksM": 0.10, "rocksMGrass": 0.06, "rockFR1": 0.06, "rockFR1Grass": 0.06, "rockFR2": 0.06,
              "fallLedge": 0.10, "fallGrass": 0.10, "water": 0.004, "stones": 0.008}
FRONT_ZONE_D = 0.30          # 3D footprints reaching closer than z = -0.30 stand beside / in front of the actors ...
FRONT_ZONE_CAP = 0.06        # ... and stay this low
GROUP_GAP = 0.012            # printed drawings with different UV mappings never share a texel
PLACE_MARGIN = 0.0305


def main():
    report = {}; fails = []
    dav, darms, dfist = build_david(); davB, _, _ = build_david(back=True)
    D["tunicHemY"] = round(david_warp_xy(0.030, D0["tunicHemY"])[1], 4)
    D["beltY"] = (round(david_warp_xy(0.0, D0["beltY"][0])[1], 4), round(david_warp_xy(0.0, D0["beltY"][1])[1], 4))
    gol, garms, ggrip, glgrip = build_goliath(); golB, *_ = build_goliath(back=True)
    # sheet placement: David at the left margin, Goliath at the right margin
    dx0, _, dx1, _ = dav.silhouette().bounds; gx0, _, gx1, _ = gol.silhouette().bounds
    D["sheetX"] = round(-0.5 + PLACE_MARGIN - dx0, 3); G["sheetX"] = round(0.5 - PLACE_MARGIN - gx1, 3)
    davS = dav.translate(D["sheetX"], SHEET_Y); golS = gol.translate(G["sheetX"], SHEET_Y)
    D["bboxSheet"] = bbox(davS.silhouette()); G["bboxSheet"] = bbox(golS.silhouette())

    # ---- character checks
    for nm, f in (("david", davS), ("goliath", golS)):
        x0, y0, x1, y1 = f.silhouette().bounds
        m = min(x0 + 0.5, 0.5 - x1, ART_H - y1)
        report[nm + ".bounds"] = bbox(f.silhouette()); report[nm + ".marginToArtEdge"] = round(m, 4)
        if m < MARGIN_MIN - 1e-4: fails.append(f"{nm}: margin {m:.4f} < {MARGIN_MIN}")
        if y0 < BOTTOM_MIN: fails.append(f"{nm}: bottom margin {y0:.4f} < {BOTTOM_MIN}")
    gap = davS.silhouette().distance(golS.silhouette()); report["gapDavidGoliath"] = round(gap, 4)
    if gap < GAP_MIN: fails.append(f"gap {gap:.3f} < {GAP_MIN}")
    for nm, f in (("david", davS), ("goliath", golS)):
        sl, cut = check(nm, f, report)
        if sl: fails.append(f"{nm}: {len(sl)} sliver(s): {sl[:4]}")
        if cut: fails.append(f"{nm}: {cut} decorative line(s) cut a region")
    pal_bad = [(c, r, v[0]) for c in PALETTE for r, v in PALETTE[c].items() if not ink_safe(v[0])]
    if pal_bad: fails.append(f"palette colours read as ink by the app: {pal_bad}")
    report["paletteInkSafe"] = not pal_bad

    # ---- desert checks
    desert, pieces = build_desert()
    stage, acting = stage_band({"david": D["sheetX"], "goliath": G["sheetX"]})
    chars = unary_union([davS.silhouette(), golS.silhouette()])
    art = box(-0.5, 0.0, 0.5, ART_H)
    mk = unary_union([box((cx - 620) / PX - 0.032 - 0.02, (ART_BOTTOM_PX - cy) / PX - 0.032 - 0.02,
                          (cx - 620) / PX + 0.032 + 0.02, (ART_BOTTOM_PX - cy) / PX + 0.032 + 0.02) for cx, cy in MARKERS])
    dchk = {}
    inner = art.buffer(-0.020)
    paper3d = box(-0.596, -0.220, 0.596, 1.486)
    for pc in pieces:
        g = pc["geom"]; r = {}
        r["clearToCharacters"] = round(g.distance(chars), 4)
        if r["clearToCharacters"] < DESERT_CLEAR: fails.append(f"desert {pc['id']}: {r['clearToCharacters']:.3f} from a character drawing")
        if pc["group"] != "brook" and not inner.contains(g): fails.append(f"desert {pc['id']}: drawing not inside the art rect (inset 0.020)")
        if g.intersects(mk): fails.append(f"desert {pc['id']}: too close to a marker")
        fp = footprint(pc); r["footprintSheet"] = bbox(fp)
        if pc["heightMax"] > HEIGHT_CAP["water"] + 1e-9 and pc["group"] != "brook" and fp.intersects(stage):
            fails.append(f"desert {pc['id']}: raised 3D footprint on the flat stage")
        if not paper3d.contains(fp): fails.append(f"desert {pc['id']}: 3D footprint off the paper")
        cap = HEIGHT_CAP[pc["id"]] if pc["id"] in HEIGHT_CAP else HEIGHT_CAP[pc["kind"]]
        if pc["heightMax"] > cap + 1e-9: fails.append(f"desert {pc['id']}: height {pc['heightMax']} > cap {cap}")
        if pc["group"] != "brook" and pc["id"] not in FRONT_ZONE_EXEMPT and fp.bounds[1] < FRONT_ZONE_D and pc["heightMax"] > FRONT_ZONE_CAP + 1e-9:
            fails.append(f"desert {pc['id']}: {pc['heightMax']} tall in front of / beside the actors (cap {FRONT_ZONE_CAP})")
        dchk[pc["id"]] = r
    groups = {}
    for pc in pieces:
        groups.setdefault(pc["group"], []).append(pc["geom"])
    gk = sorted(groups); gg = {k: unary_union(v) for k, v in groups.items()}
    for i in range(len(gk)):
        for j in range(i + 1, len(gk)):
            dd_ = gg[gk[i]].distance(gg[gk[j]])
            if dd_ < GROUP_GAP: fails.append(f"desert drawings {gk[i]} / {gk[j]} only {dd_:.3f} apart (different UV mappings need {GROUP_GAP})")
    ink = unary_union([g for _, g, _ in desert.shapes]).buffer(LINE_OUTER / 2)
    x0, y0, x1, y1 = ink.bounds
    edge = {"leftPx": round(ART[0] + (x0 + 0.5) * PX, 1), "rightPx": round(PAGE[0] - (ART[0] + (x1 + 0.5) * PX), 1),
            "topPx": round(ART_BOTTOM_PX - y1 * PX, 1), "bottomPx": round(PAGE[1] - (ART_BOTTOM_PX - y0 * PX), 1)}
    report["desertInkToPageEdgePx"] = edge
    if min(edge.values()) < EDGE_MIN_PX: fails.append(f"desert ink closer than 6 mm ({EDGE_MIN_PX:.1f} px) to a page edge: {edge}")
    br = [pc for pc in pieces if pc["id"] == "brook"][0]["geom"]
    for k, (x_, y_) in enumerate([pc for pc in pieces if pc["id"] == "fiveStones"][0]["stonesSheet"]):
        if not br.buffer(-0.004).contains(Point(x_, y_)): fails.append(f"stone{k + 1} not inside the brook")
    report["desert"] = dchk
    sl, cut = check("desertPrint", desert, report)
    if sl: fails.append(f"desert print: {len(sl)} sliver(s): {sl[:4]}")
    if cut: fails.append(f"desert print: {cut} decorative line(s) cut a region")

    # ---- bones
    hd = {"david": 0.046, "goliath": 0.092}
    dB0, dB, _ = david_rig()                      # sculpt skeleton (2026-10-27) and the new 6.5-head skeleton
    cx_, stone_y = dB["stone"]["head"][0], dB["stone"]["head"][1]
    sc = G["shieldCentre"]
    g_extra = {"spear": (ggrip, (ggrip[0], 0.955), "handR", 0, 0),
               "shield": (tuple(sc), tuple(sc), "handL", 0.010, 0.060),
               "helmet": ((0, 0.713), (0, 0.800), "head", 0, 0),
               # 2026-12-05: the lower cloak hangs on this hinge (child of hips, at the back of the belt); the
               # animation swings it back so the legs never cut through it (pipeline/dg_animate.py cloak_clear)
               "cloak": ((0, 0.400), (0, 0.150), "hips", -0.075, -0.135)}
    gB = bones_for(G, garms, {-1: True, 1: True}, g_extra, hd["goliath"])

    def region_info(fig, char):
        regs = {}
        for region, g, tag in fig.shapes:
            r = regs.setdefault(region, {"parts": [], "geoms": []})
            if tag and not tag.startswith("_") and tag not in r["parts"]: r["parts"].append(tag)
            r["geoms"].append(g)
        return {k: {"hex": PALETTE[char][k][0], "zh": PALETTE[char][k][1], "en": PALETTE[char][k][2], "parts": r["parts"],
                    "bboxSheet": bbox(unary_union(r["geoms"]))} for k, r in regs.items()}

    def flat_props(P, keys):
        out = {}
        for k in keys:
            v = P[k]; out[k] = list(v) if isinstance(v, tuple) else v
        out["shoulderX"], out["shoulderY"] = P["shoulder"]; out["hipX"], out["hipY"] = P["hip"]
        out["kneeY"] = P["knee"][1]; out["ankleY"] = P["ankle"][1]
        hh = P["skullTop"] - P["chin"]; out["headH"] = round(hh, 4)
        out["faceC"] = [0, round(P["chin"] + hh * 0.5, 4)]; out["faceR"] = [P["headHalfW"], round(hh * 0.5, 4)]
        out["headTop"] = P["height"]
        return out

    common = ("height", "skullTop", "chin", "headHalfW", "eyeY", "browY", "noseY", "mouthY", "earY", "neckBase", "shoulder",
              "upperArm", "forearm", "hand", "chestY", "waistY", "hip", "crotch", "knee", "ankle", "footLen")
    stone_sheet = [round(cx_ + D["sheetX"], 4), round(stone_y + SHEET_Y, 4)]
    stone_uv = [round(stone_sheet[0] + 0.5, 4), round(stone_sheet[1] / ART_H, 4)]
    def piece_json(pc):
        out = {"id": pc["id"], "kind": pc["kind"], "region": pc["region"], "mapping": pc["mapping"], "group": pc["group"],
               "heightMax": pc["heightMax"], "bboxSheet": bbox(pc["geom"]), "footprintSheet": bbox(footprint(pc))}
        gp = polys(pc["geom"])
        out["geomSheet"] = coords_all(pc["geom"]) if len(gp) > 1 else [coords(pc["geom"])]
        if pc["mapping"] in ("front", "flow"):
            out["frontUV"] = pc["frontUV"]
            out["silhouette3D"] = coords(pc["sil3d"]) if len(polys(pc["sil3d"])) > 1 else ring(pc["sil3d"], 4, 0.0004)
            if len(polys(pc["sil3d"])) > 1: out["silhouettes3D"] = coords_all(pc["sil3d"], 4, 0.0004)
            if pc.get("top"): out["topProfile3D"] = [[round(x, 4), round(y, 4)] for x, y in zip(*pc["top"])][::2] if len(pc["top"][0]) > 6 else [[round(x, 4), round(y, 4)] for x, y in zip(*pc["top"])]
            d = pc["depth"]
            out["depthZ"] = {"front": round(-d["front"], 4), "crestFrom": round(-d["crestFrom"], 4), "crestTo": round(-d["crestTo"], 4),
                             "back": round(-d["back"], 4)}
            out["parts3D"] = {k: coords(v) for k, v in pc["parts"].items() if not v.is_empty}
        for k in ("tent", "banner", "army", "blocks", "tufts", "flowers", "fall", "onHill", "camp", "note", "stonesSheet"):
            if k in pc: out[k] = pc[k]
        return out

    desert_json = {
        "contract": "CONTRACT §14 (Valley of Elah rebuild 2026-12-05: rocky grassy valley, waterfall and pool); §12 rules where §14 is silent",
        "sceneVersion": 4,
        "uvRule": {"front": "u = x / scale + sheetX + 0.5, v = (y / scale + sheetY) / artHeightUnits, for a 3D vertex (x, y, z) "
                            "(x = page x, y = height); z is ignored. Characters are the case scale = 1 (character-local x).",
                   "pageTopDown": "u = x + 0.5, v = -z / artHeightUnits (ground pieces, §11.9)",
                   "constant": "one UV for the whole piece", "none": "no texture (water film)",
                   "flow": "waterfall strip: u 0..1 across the strip, v = distance along the flow x 10 (scrolling shader); no scan",
                   "visible": "every front vertex samples the part of its OWN piece's drawing that stays visible on the print "
                              "(desert.print order), inset 0.004"},
        "layers": {"pano": "far panorama: mountains, hillIsrael, hillPhil, armyIsrael, armyPhil, tentPhil1-2, bannerIsrael(2), "
                           "bannerPhil(2); one mapping scale 2.5, sheetX 0, sheetY 1.000; drawn at sheet x -0.236..0.236, ys 1.000..1.2; "
                           "stands at z -0.98..-1.476 across x -0.59..0.59",
                   "midground": "groups ledgeL1 ledgeL2 ledgeR rocksM rockFR1 rockFR2 (ledge = limestone blocks + boulders, "
                                "<id>Grass = tufts + flowers); scale 1, sheetX 0, sheetY = the group's front foot: each group "
                                "stands on its own drawing",
                   "fall": "fallLedge + fallGrass + waterfall at the FRONT LEFT (x -0.556..-0.432, z -0.078..+0.03), drawn in the "
                           "left column at scale 0.5 (sheetX 0.640, sheetY 0.365); exempt from the front-zone cap (stands left "
                           "of David's stage band; the cameras see it from the right or behind David in S06)",
                   "ground": "brook = the pool (hole in the ground, water film, limestone rim) and fiveStones (constant UV), top-down"},
        "depthProfile": "ledges: every block of blocks[] is its outline extruded from front to back with a rounded bevel (dome: "
                        "boulders bulge forward); grass: tufts[] blades are flat prisms at their own d, leaning back; "
                        "mountains and hills: h(x, z) = top(x) * p(z); p rises with smoothstep from depthZ.front to depthZ.crestFrom, "
                        "stays 1 to crestTo, then falls as 1 - t^2 to back (back slope steeper than 35 deg: hidden from the "
                        "viewer). rocks: p = sqrt(clamp(min(z - back, front - z) / 0.012, 0, 1)). tents: A-frame, ridge along z, "
                        "gable at depthZ.front faces +Z. The front orthographic silhouette of the 3D equals silhouette3D.",
        "heightCap": HEIGHT_CAP, "frontZone": {"zBeyond": -FRONT_ZONE_D, "cap": FRONT_ZONE_CAP,
                                               "rule": "a raised footprint reaching z > -0.30 stays <= 0.06 (actors stay visible)",
                                               "exempt": list(FRONT_ZONE_EXEMPT)},
        "stageBand": {"polygonsSheet": coords_all(stage, 3), "rule": "no desert geometry higher than 0.010 inside ANY part; every "
                      "acting.to position and walk path from timeline.json buffered by David 0.075 / Goliath 0.170",
                      "note": "all parts (QA T12): David's and Goliath's; polygonSheet (largest part only) is removed"},
        "clearanceToCharacters": DESERT_CLEAR, "groupGap": GROUP_GAP,
        "brookStripPx": to_page_rect(bbox([pc for pc in pieces if pc["id"] == "brook"][0]["geom"].buffer(0.004))),
        "stoneUV": stone_uv,
        "pieces": [piece_json(pc) for pc in pieces],
        "print": {"note": "what the Sheet role prints, in draw order (later covers earlier); sheet coords (x, ys); outline 4.5 px "
                          "around every shape, decor lines at their width",
                  "shapes": [{"region": r, "piece": t, "rings": coords_all(g, 4, 0.0005)} for r, g, t in desert.shapes],
                  "decor": [{"widthPx": round(w * PX, 1), "points": [[round(x, 4), round(y, 4)] for x, y in l.coords]} for l, w, _ in desert.decor]},
        "ground": {"rule": "§14.4 (limestone and grass; replaces the sand of §12.4)", "maskPng": "docs/david-goliath/design/ground-mask.png",
                   "maskValues": {"0": "ground (stone + grass)", "128": "scan colour where painted, else ground", "255": "hole: render nothing (real paper shows: the pool)"},
                   "maskFrame": "page pixels 1240 x 1754 (= design.json sheet.page), whole sheet; outside the art rect only 0 or 255",
                   "params": GROUND, "demo": "docs/david-goliath/design/ground-sand-demo.png (half size; historic file name)"},
        "budget": {"maxTris": 15000, "note": "2026-12-05 rebuild: back to 15,000 (bevelled blocks and low hills are cheaper than the dunes)"},
        "camera": "phone eye about (-0.08, 0.95, +1.15) looking at (-0.08, 0.05, -0.50), 55 deg vertical FOV (DGPreview phone view)",
    }
    design = {
        "version": 3,
        "generatedBy": "docs/david-goliath/design/make_design.py",
        "style": "realistic-proportion cartoon (Pixar-like); CONTRACT §11",
        "units": "art-width units (1.0 = art rectangle width); Y up; ground y=0; +X viewer's right; +Z toward viewer",
        "uv": "characters: u = x + sheetX + 0.5, v = (y + sheetY) / artHeightUnits (front projection, rest pose); desert: see desert.uvRule",
        "artHeightUnits": round(ART_H, 5),
        "restPose": {"armDegBelowHorizontal": ARM_DEG, "facing": "+Z",
                     "hands": {"david": {"R": "fist round the sling cords", "L": "open, fingers together, thumb forward"},
                               "goliath": {"R": "fist round the spear shaft (knuckles toward +Z)", "L": "fist on the shield grip, behind the shield"}},
                     "contractNote": "§11 supersedes D2 (40 deg): 45 deg so both realistic-length arms fit"},
        "lines": {"outerPx": LINE_OUTER * PX, "detailPx": LINE_DETAIL * PX, "facePx": LINE_FACE * PX,
                  "note": "all printed lines <= 8 px are removed by the app's line-erase; faces come from decals"},
        "modelling": {
            "method": "one continuous box-modelled cage per body (skin), clothing as separate shells with thickness (Solidify) and hems, "
                      "Subdivision Surface level 1 APPLIED before export; props are separate rigid meshes (one bone each)",
            "trisMax": {"david": 20000, "goliath": 20000, "desert": 15000},
            "cageQuadsTarget": {"david": 2200, "goliath": 2600},
            "fingerBones": ["fingersL", "fingerTipsL", "thumbL", "fingersR", "fingerTipsR", "thumbR"],
            "face": "modelled: brow ridge, nose, nostrils, cheekbones, lips volume, chin, ears, shallow eye sockets; decals (UV1): eyes, brows, mouth",
        },
        "characters": {
            "david": {"height": D["height"], "sheetX": D["sheetX"], "sheetY": SHEET_Y, "headsTall": D["headsTall"],
                      "proportions": flat_props(D, common) | {"tunicHemY": D["tunicHemY"], "beltY": list(D["beltY"])},
                      "depth": {"head": 0.046, "noseTipZ": 0.0235, "chinZ": 0.019, "chest": [-0.013, 0.014], "waist": [-0.010, 0.012],
                                "tunicHem": [-0.022, 0.0235], "upperArm": 0.014, "forearm": 0.012, "thigh": 0.022, "calf": [-0.0095, 0.0060],
                                "foot": [-0.010, 0.034], "hairBackZ": -0.0275, "bag": [0.000, 0.016]},
                      "bonesLocal": dB, "bonesSheet": sheet_bones(dB, D["sheetX"]),
                      "sculpt": {"note": "2026-12-05: the meshes (pipeline/dg_build.py) and the 2D figure are sculpted on "
                                         "this 2026-10-27 skeleton (5.55 heads) and retargeted to bonesLocal by linear blend "
                                         "skinning: per bone p' = newHead + R1 diag(newLen/oldLen, perp[0], perp[1]) R0^T (p - oldHead), "
                                         "frame = (bone axis a, a x z', z' = depth axis made perpendicular; y axis when a ~ z)",
                                 "bonesLocal": dB0, "perp": {k: [round(a, 4), round(b, 4)] for k, (a, b) in RETARGET_PERP.items()},
                                 "proportions": flat_props(D0, common) | {"tunicHemY": D0["tunicHemY"], "beltY": list(D0["beltY"])},
                                 "headScale": round(HEAD_K, 4)},
                      "props": {"sling": {"cordLength": round(dB["slingCord1"]["head"][1] - dB["slingPouch"]["head"][1], 4), "cordBandWidth": [0.004, 0.0136], "pouch": [0.024, 0.018, 0.010],
                                          "note": "two cords as one colourable band, from the bottom of the right fist; pouch below"},
                                "stone": {"diameter": 0.011, "restCentre": stone_sheet + [0.004], "note": "smooth stone in the pouch (17:40)"},
                                "bag": {"size": [0.026, 0.024, 0.016], "centreLocal": [0.030, 0.153, 0.016], "strap": "right shoulder -> front of left hip, 0.0048 wide", "follows": "hips"}},
                      "regions": region_info(davS, "david"), "defaultExpression": "brave"},
            "goliath": {"height": G["height"], "sheetX": G["sheetX"], "sheetY": SHEET_Y, "headsTall": G["headsTall"],
                        "proportions": flat_props(G, common) | {"kiltHemY": G["kiltHemY"], "armourHemY": G["armourHemY"], "beltY": list(G["beltY"]),
                                                                "helmetTop": G["helmetTop"], "crestTop": G["crestTop"]},
                        "depth": {"head": 0.092, "noseTipZ": 0.051, "beardZ": [0.020, 0.047], "chest": [-0.075, 0.080], "waist": [-0.068, 0.070],
                                  "kiltHem": [-0.088, 0.092], "upperArm": 0.052, "forearm": 0.044, "thigh": 0.066, "calf": [-0.030, 0.030],
                                  "foot": [-0.027, 0.088], "helmet": [-0.060, 0.048]},
                        "bonesLocal": gB, "bonesSheet": sheet_bones(gB, G["sheetX"]),
                        "props": {"spear": {"length": round(0.955 - 0.003, 3), "shaftDiameter": 0.019, "head": {"length": 0.107, "width": 0.040},
                                            "collar": [0.026, 0.016], "butt": "bronze spike 0.028", "restX": round(ggrip[0] + G["sheetX"], 4),
                                            "y": [round(0.003 + SHEET_Y, 4), round(0.955 + SHEET_Y, 4)], "note": "vertical in the right fist; grip = fist centre"},
                                  "shield": {"diameter": round(2 * G["shieldR"], 3), "rim": 0.011, "bossDiameter": 0.034, "thickness": 0.010, "dish": 0.008,
                                             "centreSheet": [round(sc[0] + G["sheetX"], 4), round(sc[1] + SHEET_Y, 4), 0.035],
                                             "note": "round bronze shield on the left fist/forearm, face toward +Z; fist hidden behind it"},
                                  "helmet": {"dome": [0.096, 0.055], "rimBand": 0.0105, "neckGuard": "flares to x ±0.053 down to y 0.680",
                                             "cheekGuards": "x ±0.029..0.048, y 0.670..0.716", "noFaceGuard": True,
                                             "crest": "front-to-back fan along the centre line (2026-12-05), 0.036 thick, top 0.800"},
                                  "cloak": {"from": "shoulders", "hemY": 0.150, "follows": "chest, spine, hips (rigid-ish)",
                                            "note": "long rough wool cloak at the back, front edges visible beside the torso and legs"}},
                        "regions": region_info(golS, "goliath"), "defaultExpression": "grumpy"},
        },
        "palette": {c: {r: v[0] for r, v in PALETTE[c].items()} for c in PALETTE},
        "sheet": {
            "page": list(PAGE), "dpi": 150, "art": list(ART), "markers": MARKERS, "markerSize": MARKER_SIZE,
            "titleBand": [120, 10, 1000, 262],
            "title": {"hanzi": "大卫与歌利亚", "pinyin": "dà wèi yǔ gē lì yà", "english": "David & Goliath", "box": 76, "gap": 12, "cy": 100,
                      "label": "DoodLive · 涂上颜色，再用手机扫一扫"},
            "footer": {"rect": [300, 1604, 820, 110], "lines": ["四个黑方块要完整拍进画面 · 不要涂到黑方块上", "撒母耳记上 17 章 · 1 Samuel 17"],
                       "note": "right of the brook (centre x = page 710); line 1 centre y = rect y + 40, line 2 = y + 76 "
                               "(make_dg_sheet.py); lowest glyph >= 6 mm from the page bottom"},
            "figureRectsPx": {"david": to_page_rect(D["bboxSheet"]), "goliath": to_page_rect(G["bboxSheet"])},
            "decorSuggestion": None,
            "decorNote": "sun and clouds are gone: the desert (design.json desert) fills the sheet instead",
            "edgeRule": "all ink except the four markers (fixed by the template) >= 6 mm (35.4 px) from every page edge; title cy 100 "
                        "puts the pinyin >= 6 mm from the top",
        },
        "desert": desert_json,
        "checks": report,
    }
    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)

    # ---- pictures
    render_turnaround("turnaround-david", dav, side_david(), davB, "david", "大卫 David",
                      f"手游品质卡通 · {D['headsTall']} 头身（头高 = 身高 / 6.5）· 高 0.30 · 侧分黑发 · C 款凉鞋", 2600, 0.0022)
    render_turnaround("turnaround-goliath", gol, side_goliath(), golB, "goliath", "歌利亚 Goliath",
                      f"手游品质卡通 · {G['headsTall']} 头身 · 高 0.80（含盔缨）· 皮甲、斗篷、铁盔纵向盔缨、护胫、圆盾、长枪", 1000, 0.0055)
    render_lineup(davS, golS)
    render_palette()
    render_sheet(davS, golS, desert, design, "sheet-mock-lineart", colours=False)
    render_sheet(davS, golS, desert, design, "sheet-mock-demo-colour", colours=True)
    render_sheet(davS, golS, desert, design, "sheet-layout-annotated", colours=False, annotate=True, stage=stage, pieces=pieces, acting=acting)
    render_chars_only(davS, golS)
    mask, _, _ = ground_mask(chars, pieces)
    shots = [{"name": "ar-mock-desert.png", "eye": [-0.08, 0.95, 1.15], "target": [-0.08, 0.05, -0.50], "vfov": 55, "res": [720, 1280]},
             {"name": "ar-mock-desert-right.png", "eye": [0.30, 0.90, 1.10], "target": [0.10, 0.08, -0.55], "vfov": 55, "res": [720, 1280]},
             {"name": "ar-mock-desert-low.png", "eye": [0.15, 0.30, 0.95], "target": [-0.05, 0.18, -0.30], "vfov": 45, "res": [1280, 720]}]
    report["arMock"] = render_ar_mock(pieces, mask, {"david": [-0.30, 0.10, 35], "goliath": [0.22, -0.25, -35]}, shots)
    if not QUICK:
        render_expressions()
        design["faceDecals"] = render_face_decals()
        report["scanSim"] = scan_sim()
    else:
        old = json.load(open(OUT_JSON)) if os.path.exists(OUT_JSON) else {}
        if "faceDecals" in old: design["faceDecals"] = old["faceDecals"]
    os.remove(os.path.join(HERE, "_chars-only.png")); os.remove(os.path.join(HERE, "_chars-only.svg"))
    design["checks"] = report
    json.dump(design, open(OUT_JSON, "w"), indent=1, ensure_ascii=False)
    print(json.dumps({k: v for k, v in report.items() if k != "desert"}, indent=1, ensure_ascii=False))
    if fails:
        print("FAIL:\n  " + "\n  ".join(fails)); sys.exit(1)
    print("PASS: all design checks")


if __name__ == "__main__":
    main()
