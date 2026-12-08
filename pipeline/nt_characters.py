"""The First Christmas (story pack `nativity`): characters mary, joseph, shepherd, magus, baby (printed) + gabriel
(pack #0's archangel, rescaled, fixed paint). Contract: docs/nativity/CONTRACT.md §1-§4; notes: docs/nativity/RIG.md.

The David way (owner 2026-11-30, docs/LESSONS.md L51 / L54): every person is David & Goliath's David body
(`pipeline/dg_build.py`: one continuous skin, head + ears, arms with palm, four fingers and a thumb, legs with knees,
calves and feet), NOT the story kit's lathed tube robes. This script runs dg_build.py in its own namespace with literal
patches applied in memory (asserted, so a change upstream fails loudly), the zc_characters.py method; dg_build.py is
not edited. Each character is built at David's size (0.30) with new clothes on that body, then scaled uniformly by k
(cage, bones, decal rectangle, displacement functions) BEFORE UVs, weights and the one-sided UV pass, so the sheet,
the face decal and the back views are all computed on the final model. The baby is the same head on a swaddled
bundle, laid along x in the picture plane (rest pose), so his drawing on the sheet is a lying baby seen from the front;
the clips recline him on the hay.

Run from the repo root:
  python3 pipeline/nt_characters.py design      # assets/nativity/design.json: characters, palette, faceDecals, sheet
  python3 pipeline/nt_characters.py faces       # docs/nativity/design/faces/<ch>_<expr>.png (PIL, 512 px)
  python3 pipeline/nt_characters.py build       # Blender: GLBs, characters.blend, ID render, previews (+ compose)
  python3 pipeline/nt_characters.py compose     # work ID render -> model/id_characters_2x.*, regions_characters.json
  python3 pipeline/nt_characters.py gabriel     # model/gabriel.glb (pack #0, scaled 0.645) + gabriel_paint.png
  python3 pipeline/nt_characters.py all
Work files: $NT_WORK/chars (default /tmp/nativity_work/chars).
"""
import json, math, os, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SID = "nativity"
DG_PATH = os.path.join(HERE, "dg_build.py")
NT_ASSETS = os.environ.get("NT_ASSETS") or os.path.join(ROOT, "assets", SID)   # NT_ASSETS: build into a staging copy
NT_MODEL = os.path.join(NT_ASSETS, "model")
NT_SHEET = os.path.join(NT_ASSETS, "sheet")
NT_WORK = os.path.join(os.environ.get("NT_WORK", "/tmp/nativity_work"), "chars")
NT_DESIGN_JSON = os.path.join(NT_ASSETS, "design.json")
FACE_DIR = os.environ.get("NT_FACES") or os.path.join(ROOT, "docs", SID, "design", "faces")
DG_DESIGN = os.path.join(ROOT, "assets/david-goliath/design.json")
BLENDER = os.environ.get("BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender")

NT_CHARS = ("mary", "joseph", "shepherd", "magus", "baby")
K = {"mary": 0.93, "joseph": 1.04, "shepherd": 1.00, "magus": 1.03, "baby": 0.64}
SLOT = {"mary": (-0.34, 0.015), "joseph": (0.0, 0.015), "shepherd": (0.34, 0.015), "magus": (0.29, 0.385),
        "baby": (-0.29, 0.425)}
PALETTE = {
    "mary": {"skin": "#ECB892", "hair": "#6B4226", "veil": "#4F7FC1", "dress": "#D98A7E", "sash": "#F2DFA6",
             "sandals": "#A8693A"},
    "joseph": {"skin": "#D9A07A", "hair": "#4A3222", "headcloth": "#EADFC8", "band": "#7A5236", "robe": "#8C6A48",
               "belt": "#5E7A4A", "sandals": "#8A5A3B"},
    "shepherd": {"skin": "#C98F66", "hair": "#6A5A4C", "headcloth": "#C9A15A", "band": "#A0503C", "tunic": "#6E8FA6",
                 "vest": "#F1E8D4", "belt": "#7A5236", "sandals": "#8A5A3B", "staff": "#9C7A52"},
    "magus": {"skin": "#A8704C", "hair": "#E9E5DC", "turban": "#7A4FA0", "crown": "#E6B93A", "robe": "#2E7D7A",
              "trim": "#E6B93A", "sandals": "#8A5A3B", "gift": "#E6B93A"},
    "baby": {"skin": "#F2C6A2", "hair": "#4A3222", "swaddle": "#F5F0E2"},
}
REGION_NAMES = {"skin": ("皮肤", "skin"), "hair": ("头发和胡子", "hair and beard"), "veil": ("头巾", "veil"),
                "dress": ("长裙", "dress"), "sash": ("腰带", "sash"), "sandals": ("凉鞋", "sandals"),
                "headcloth": ("头巾", "headcloth"), "band": ("头带", "head band"), "robe": ("长袍", "robe"),
                "belt": ("腰带", "belt"), "tunic": ("外衣", "tunic"), "vest": ("羊皮背心", "sheepskin vest"),
                "staff": ("牧羊杖", "staff"), "turban": ("头巾帽", "turban"), "crown": ("王冠", "crown"),
                "trim": ("金边", "gold trim"), "gift": ("礼物盒", "gift box"), "swaddle": ("包布", "swaddling cloth")}
EXPRESSIONS = {
    "mary": ["smile", "talk", "surprised", "humble", "love"],
    "joseph": ["kind", "talk", "sleep", "smile", "wow"],
    "shepherd": ["smile", "talk", "wow", "joy"],
    "magus": ["kind", "talk", "wonder"],
    "baby": ["sleep", "awake", "coo"],
}
DEFAULT_EXPR = {"mary": "smile", "joseph": "kind", "shepherd": "smile", "magus": "kind", "baby": "sleep"}
CLIP_EXPRESSION = {
    "mary": {"idle": "smile", "walk": "smile", "talk": "talk", "surprised": "surprised", "accept": "humble",
             "kneel": "love", "kneel_talk": "talk"},
    "joseph": {"idle": "kind", "walk": "kind", "talk": "talk", "sleep": "sleep", "wake": "wow", "point": "smile",
               "wave": "smile"},
    "shepherd": {"idle": "smile", "sit": "smile", "cower": "wow", "talk": "talk", "run": "joy", "kneel": "joy",
                 "cheer": "joy"},
    "magus": {"idle": "kind", "walk": "kind", "point": "wonder", "kneel_give": "kind"},
    "baby": {"idle": "sleep", "sleep": "sleep", "wiggle": "awake"},
}
# 2026-12-02 detail pass: folds, veil, locks; other packs run 40-58k (Joseph) and 90k (Gabriel) per actor on the A53
TRIS_MAX = 40000


def rect_of(ch):
    """Face decal rectangle (character-local x0 y0 x1 y1) of the final model: David's, scaled (baby: rotated)."""
    r = [-0.0175, 0.2425, 0.0175, 0.2775]
    k = K[ch]
    if ch != "baby":
        return [round(v * k, 6) for v in r]
    pts = [baby_xf_tuple((x, y, 0.0)) for x in (r[0], r[2]) for y in (r[1], r[3])]
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    return [round(min(xs), 6), round(min(ys), 6), round(max(xs), 6), round(max(ys), 6)]


# the baby: built standing in David space (head 0.229-0.300, bundle 0.075-0.235), then rotated +90 deg about z (head
# toward -x) and moved so the bundle's centre is at x = 0 and its lowest point at y = 0
BABY_ROT = math.radians(90.0)
BABY_SPAN = (0.070, 0.302)       # David-space y range of the bundle + head (before the rotation)
BABY_HALF_DEPTH = 0.0255         # David-space half thickness of the bundle (x), set by build_baby


def baby_xf_tuple(p):
    k = K["baby"]; x, y, z = p
    xr, yr = x * math.cos(BABY_ROT) - y * math.sin(BABY_ROT), x * math.sin(BABY_ROT) + y * math.cos(BABY_ROT)
    cx = -(BABY_SPAN[0] + BABY_SPAN[1]) / 2           # centre of the rotated span along x
    return ((xr - cx) * k, (yr + BABY_HALF_DEPTH) * k, z * k)


def baby_inv_tuple(p):
    k = K["baby"]; x, y, z = p
    cx = -(BABY_SPAN[0] + BABY_SPAN[1]) / 2
    xr, yr = x / k + cx, y / k - BABY_HALF_DEPTH
    c, s = math.cos(-BABY_ROT), math.sin(-BABY_ROT)
    return (xr * c - yr * s, xr * s + yr * c, z / k)


# =============================================================================================== design.json
def dg_design():
    return json.load(open(DG_DESIGN))


def bones_david_space(ch, dg):
    """David's local bones with open hands on both sides (right fingers mirror the left), except where a character
    holds something in a fist (shepherd R: the staff, like David's sling; magus L: the gift's handle)."""
    B = json.loads(json.dumps(dg["characters"]["david"]["bonesLocal"]))
    for n in ("slingCord1", "slingCord2", "slingPouch", "stone"):
        B.pop(n)
    fist_R = ch == "shepherd"; fist_L = ch == "magus"
    if not fist_R:
        for n in ("fingers", "fingerTips", "thumb"):
            L = B[n + "L"]
            B[n + "R"] = {"head": [-L["head"][0], L["head"][1], L["head"][2]], "tail": [-L["tail"][0], L["tail"][1], L["tail"][2]],
                          "parent": L["parent"][:-1] + "R"}
    if fist_L:
        for n in ("fingers", "fingerTips", "thumb"):
            R = dg["characters"]["david"]["bonesLocal"][n + "R"]
            B[n + "L"] = {"head": [-R["head"][0], R["head"][1], R["head"][2]], "tail": [-R["tail"][0], R["tail"][1], R["tail"][2]],
                          "parent": R["parent"][:-1] + "L"}
    if ch == "shepherd":       # the staff runs through the right fist, vertical, foot on the ground
        B["staff"] = {"head": [-0.107, 0.1400, 0.0015], "tail": [-0.107, 0.1700, 0.0015], "parent": "handR"}
    if ch == "magus":          # the gift casket hangs from the left fist by its ring handle
        B["gift"] = {"head": [0.107, 0.1360, 0.0015], "tail": [0.107, 0.1100, 0.0015], "parent": "handL"}
    if ch == "baby":           # swaddled: arms short, hands at the chin; legs inside the bundle
        B["shoulderL"] = {"head": [0.0040, 0.2200, 0.0060], "tail": [0.0120, 0.2140, 0.0110], "parent": "chest"}
        B["upperArmL"] = {"head": [0.0120, 0.2140, 0.0110], "tail": [0.0150, 0.2110, 0.0190], "parent": "shoulderL"}
        B["forearmL"] = {"head": [0.0150, 0.2110, 0.0190], "tail": [0.0150, 0.2180, 0.0260], "parent": "upperArmL"}
        B["handL"] = {"head": [0.0150, 0.2180, 0.0260], "tail": [0.0150, 0.2270, 0.0290], "parent": "forearmL"}
        for n in ("fingers", "fingerTips", "thumb"):
            B.pop(n + "L", None); B.pop(n + "R", None)
        for side, sx in (("R", -1),):
            for n in ("shoulder", "upperArm", "forearm", "hand"):
                L = B[n + "L"]
                B[n + side] = {"head": [sx * L["head"][0], L["head"][1], L["head"][2]], "tail": [sx * L["tail"][0], L["tail"][1], L["tail"][2]],
                               "parent": (L["parent"][:-1] + side) if L["parent"] != "chest" else "chest"}
        B["hips"] = {"head": [0, 0.120, 0.0], "tail": [0, 0.160, 0.0], "parent": "root"}
        B["spine"] = {"head": [0, 0.160, 0.0], "tail": [0, 0.190, 0.0], "parent": "hips"}
        B["chest"] = {"head": [0, 0.190, 0.0], "tail": [0, 0.228, 0.0], "parent": "spine"}
        for side, sx in (("L", 1), ("R", -1)):
            B["thigh" + side] = {"head": [sx * 0.008, 0.120, 0.0], "tail": [sx * 0.008, 0.100, 0.0], "parent": "hips"}
            B["shin" + side] = {"head": [sx * 0.008, 0.100, 0.0], "tail": [sx * 0.008, 0.082, 0.0], "parent": "thigh" + side}
            B["foot" + side] = {"head": [sx * 0.008, 0.082, 0.0], "tail": [sx * 0.008, 0.078, 0.004], "parent": "shin" + side}
            B["toe" + side] = {"head": [sx * 0.008, 0.078, 0.004], "tail": [sx * 0.008, 0.076, 0.007], "parent": "foot" + side}
    return B


def final_point(ch, p):
    if ch == "baby":
        return [round(v, 6) for v in baby_xf_tuple(p)]
    return [round(v * K[ch], 6) for v in p]


def char_entry(ch, dg, final):
    d = json.loads(json.dumps(dg["characters"]["david"]))
    d.pop("bonesSheet", None); d.pop("props", None); d.pop("regions", None)
    B = bones_david_space(ch, dg)
    k = K[ch]
    if final:
        B = {n: {"head": final_point(ch, b["head"]), "tail": final_point(ch, b["tail"]), "parent": b["parent"]}
             for n, b in B.items()}
        if ch == "baby":
            B["root"] = {"head": [0.0, 0.0, 0.0], "tail": [0.0, 0.0, 0.016], "parent": None}
        P = d["proportions"]
        for key in ("height", "skullTop", "chin", "headHalfW", "eyeY", "browY", "noseY", "mouthY", "neckBase", "upperArm",
                    "forearm", "hand", "chestY", "waistY", "crotch", "footLen", "shoulderX", "shoulderY", "hipX",
                    "hipY", "kneeY", "ankleY", "headH", "headTop", "tunicHemY"):
            if key in P:
                P[key] = round(P[key] * k, 6)
        for key in ("earY", "shoulder", "hip", "knee", "ankle", "faceC", "faceR", "beltY"):
            if key in P:
                P[key] = [round(v * k, 6) for v in P[key]]
        d["height"] = round((0.302 - 0.070) * k if ch == "baby" else 0.30 * k, 4)
        d["depth"] = {a: ([round(x * k, 6) for x in v] if isinstance(v, list) else round(v * k, 6)) for a, v in d["depth"].items()}
    d["bonesLocal"] = B
    d["sheetX"], d["sheetY"] = SLOT[ch]
    d["k"] = k
    d["defaultExpression"] = DEFAULT_EXPR[ch]
    d["headsTall"] = None
    return d


def design_doc(final=True):
    dg = dg_design()
    z = json.load(open(os.path.join(ROOT, "assets/zacchaeus/design.json")))
    out = json.load(open(NT_DESIGN_JSON)) if os.path.exists(NT_DESIGN_JSON) else {}
    out.update({
        "version": 1, "generatedBy": "pipeline/nt_characters.py design (characters, palette, faceDecals, sheet, lines); "
                                     "the \"set\" key is written by pipeline/nt_stable.py",
        "artHeightUnits": 1.227, "lines": z["lines"], "units": dg["units"],
        "restPose": {"armDegBelowHorizontal": 45.0, "facing": "+Z", "body": "David & Goliath's David (pipeline/dg_build.py), "
                     "scaled by characters.<id>.k; the baby lies along x (head to -x), face to +Z"},
        "modelling": {"trisMax": {ch: TRIS_MAX for ch in NT_CHARS}, "method": dg["modelling"]["method"]},
        "characters": {ch: char_entry(ch, dg, final) for ch in NT_CHARS},
        "palette": PALETTE,
        "faceDecals": {ch: {"rectLocal": rect_of(ch) if final else [-0.0175, 0.2425, 0.0175, 0.2775], "px": 512,
                            "files": {e: f"docs/{SID}/design/faces/{ch}_{e}.png" for e in EXPRESSIONS[ch]},
                            "clipExpression": CLIP_EXPRESSION[ch], "default": DEFAULT_EXPR[ch]} for ch in NT_CHARS},
    })
    sheet = json.loads(json.dumps(z["sheet"]))
    sheet["title"].update({"hanzi": "耶稣降生", "pinyin": "yē sū jiàng shēng", "english": "The First Christmas",
                           "box": 68, "gap": 76, "cy": 106,
                           "note": "box/gap/cy chosen 2026-12-02 so the title band's NCC against every other sheet "
                                   "is 0.48 (zacchaeus-style 92/20 gave 0.74; tools/make_sheet_signatures.py)"})
    sheet["footer"]["lines"] = ["四个黑方块要完整拍进画面 · 不要涂到黑方块上", "路加福音 2 · 马太福音 2 · Luke 2 · Matthew 2"]
    out["sheet"] = sheet
    return out


def mode_design():
    out = design_doc(True)
    # merge with a concurrent writer of the "set" key: re-read right before writing
    if os.path.exists(NT_DESIGN_JSON):
        cur = json.load(open(NT_DESIGN_JSON))
        if "set" in cur:
            out["set"] = cur["set"]
    os.makedirs(NT_ASSETS, exist_ok=True)
    json.dump(out, open(NT_DESIGN_JSON, "w"), ensure_ascii=False, indent=1)
    print("design.json:", {ch: (out["characters"][ch]["height"], SLOT[ch]) for ch in NT_CHARS})


# =============================================================================================== face decals (PIL)
# 512 px decal over David's face rectangle (x -0.0175..0.0175, y 0.2425..0.2775 in David space; 1 px = 0.068 mm of
# the model). 2026-12-02 detail pass (owner: "眼睛太小"): children's-animation eyes, measured on the phone where a
# figure is ~1/10 of the screen and the decal is ~32 px wide (factor 1/16): eye white 136 x 104 px (was 124 x 68),
# iris r 40 (was 27), lid and brow strokes 18-22 px (were 4-13, i.e. under one phone pixel), a thick mouth.
# Rule: every stroke >= 14 px and every shape >= 24 px across, so it survives the 1/16 mip on the phone (LESSONS L42).
EYE_L, EYE_R, EYE_Y, BROW_Y, MOUTH_Y = 378, 134, 160, 84, 404


def draw_face(ch, ex, path):
    from PIL import Image, ImageDraw, ImageFilter, ImageChops
    S = 4; W = 512 * S
    im = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    ink = (44, 30, 22, 255)
    brow_col = {"mary": (92, 56, 34, 255), "joseph": (58, 38, 26, 255), "shepherd": (84, 68, 54, 255),
                "magus": (236, 232, 222, 255), "baby": (122, 88, 62, 255)}[ch]
    iris = {"mary": (122, 78, 40), "joseph": (92, 58, 32), "shepherd": (104, 74, 42), "magus": (78, 52, 30),
            "baby": (88, 66, 46)}[ch]
    big = 1.10 if ch == "baby" else 1.0
    girl = ch in ("mary", "baby")
    mode = {"sleep": "closed", "humble": "down", "love": "happy", "joy": "happy", "wow": "wide", "surprised": "wide",
            "wonder": "up", "coo": "open", "awake": "open"}.get(ex, "open")

    def P(x, y): return (x * S, y * S)

    def layer():
        return Image.new("RGBA", (W, W), (0, 0, 0, 0))

    def line(d, pts, w, col=ink):
        pts = [P(*p) for p in pts]
        d.line(pts, fill=col, width=int(w * S), joint="curve")
        for p in (pts[0], pts[-1]):
            r = w * S / 2; d.ellipse((p[0] - r, p[1] - r, p[0] + r, p[1] + r), fill=col)

    def taper(d, pts, w0, w1, col=ink):
        """a stroke whose width runs from w0 to w1 (brows, lids, lashes): overlapping discs"""
        acc = []
        for a, b in zip(pts, pts[1:]):
            n = max(2, int(math.hypot(b[0] - a[0], b[1] - a[1]) / 1.5))
            for i in range(n):
                t = i / n; acc.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
        acc.append(pts[-1])
        for i, (x, y) in enumerate(acc):
            r = (w0 + (w1 - w0) * i / max(1, len(acc) - 1)) * S / 2
            d.ellipse((x * S - r, y * S - r, x * S + r, y * S + r), fill=col)

    def arc_pts(cx, cy, rx, ry, a0, a1, n=32):
        return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n)))
                for i in range(n + 1)]

    d = ImageDraw.Draw(im)
    # cheeks first (under everything)
    if girl or ex in ("joy", "love"):
        blush = layer(); bd = ImageDraw.Draw(blush)
        for ex_ in (EYE_L, EYE_R):
            bd.ellipse((*P(ex_ - 50, EYE_Y + 78), *P(ex_ + 50, EYE_Y + 120)), fill=(236, 112, 104, 120))
        im.alpha_composite(blush.filter(ImageFilter.GaussianBlur(9 * S)))
    for ex_, sx in ((EYE_L, 1), (EYE_R, -1)):           # sx = +1: the eye on the decal's right (outer corner to +x)
        rx, ry = 66 * big, (52 if mode != "wide" else 60) * big
        cy = EYE_Y
        if mode in ("open", "wide", "up", "down"):
            # sclera: a soft almond (a superellipse a little flatter at the bottom)
            eye = layer(); ed = ImageDraw.Draw(eye)
            pts = []
            for i in range(72):
                a = 2 * math.pi * i / 72
                c, s = math.cos(a), math.sin(a)
                yy = ry * (s if s < 0 else 0.86 * s)                       # top rounder, bottom flatter
                pts.append(P(ex_ + rx * math.copysign(abs(c) ** 0.85, c), cy + yy))
            ed.polygon(pts, fill=(255, 255, 255, 255))
            mask = eye.split()[3]
            # iris + pupil + two catch-lights, clipped to the sclera
            ir = (40 if mode != "wide" else 34) * big
            dy = {"up": -16, "down": 14}.get(mode, 4); ix = ex_ - sx * 3
            irl = layer(); idr = ImageDraw.Draw(irl)
            dark = tuple(int(v * 0.55) for v in iris)
            idr.ellipse((*P(ix - ir, cy + dy - ir), *P(ix + ir, cy + dy + ir)), fill=(*dark, 255))
            idr.ellipse((*P(ix - ir * 0.84, cy + dy - ir * 0.84), *P(ix + ir * 0.84, cy + dy + ir * 0.84)), fill=(*iris, 255))
            lite = tuple(min(255, int(v * 1.35 + 30)) for v in iris)       # lighter lower half of the iris
            idr.chord((*P(ix - ir * 0.7, cy + dy - ir * 0.2), *P(ix + ir * 0.7, cy + dy + ir * 0.8)), 0, 180, fill=(*lite, 255))
            pr = ir * 0.48
            idr.ellipse((*P(ix - pr, cy + dy - pr), *P(ix + pr, cy + dy + pr)), fill=(20, 14, 12, 255))
            h1 = ir * 0.34; hx, hy = ix + 0.36 * ir, cy + dy - 0.40 * ir
            idr.ellipse((*P(hx - h1, hy - h1), *P(hx + h1, hy + h1)), fill=(255, 255, 255, 255))
            h2 = ir * 0.15; hx, hy = ix - 0.40 * ir, cy + dy + 0.38 * ir
            idr.ellipse((*P(hx - h2, hy - h2), *P(hx + h2, hy + h2)), fill=(255, 255, 255, 235))
            eye.alpha_composite(Image.composite(irl, layer(), ImageChops.multiply(mask, irl.split()[3])))
            if mode == "down":                                            # heavy lid over the top half (humble)
                lid = layer(); ld = ImageDraw.Draw(lid)
                ld.rectangle((*P(ex_ - rx - 4, cy - ry - 4), *P(ex_ + rx + 4, cy - ry * 0.05)), fill=(0, 0, 0, 255))
                eye = Image.composite(layer(), eye, lid.split()[3])
            im.alpha_composite(eye)
            d = ImageDraw.Draw(im)
            # upper lid: a thick dark arc, heaviest at the outer corner, with a flick (+ lashes for the women / baby)
            lid_y = cy - ry * 0.05 if mode == "down" else cy
            top = [(ex_ + rx * math.cos(math.radians(a)), lid_y + (ry if mode != "down" else ry * 0.1) * math.sin(math.radians(a)) * (1.0 if mode != "down" else 1.0) - 2)
                   for a in range(190, 351, 8)]
            if mode == "down":
                top = [(x, lid_y + 2 + 6 * math.sin(math.pi * i / (len(top) - 1))) for i, (x, _) in enumerate(top)]
            if sx < 0:
                top = top[::-1]
            taper(d, top, 12, 22)
            ox, oy = top[-1]
            taper(d, [(ox, oy), (ox + sx * 14, oy - 9)], 18, 8)
            if girl:
                for k_ in range(3):
                    bx = ox - sx * (6 + 16 * k_); by = oy - 6 + 4 * k_
                    if mode == "down":
                        by = oy + 8
                    taper(d, [(bx, by), (bx + sx * 13, by - 19 + 5 * k_)], 9, 4)
            # lower lid: a short soft line under the outer half
            low = [(ex_ + sx * rx * math.cos(math.radians(a)), cy + ry * 0.86 * math.sin(math.radians(a)) + 1) for a in range(60, 12, -8)]
            taper(d, low, 4, 7, (110, 70, 52, 200))
        elif mode == "closed":
            pts = arc_pts(ex_, cy - 6, rx * 0.95, ry * 0.75, 18, 162)
            taper(d, pts if sx > 0 else pts[::-1], 14, 20)
            if girl:
                for k_ in range(3):
                    x0 = ex_ + sx * (14 - 24 * k_)
                    taper(d, [(x0, cy + ry * 0.68), (x0 + sx * 7, cy + ry * 0.68 + 17)], 8, 4)
        elif mode == "happy":
            pts = arc_pts(ex_, cy + 22, rx * 0.88, ry * 1.05, 200, 340)
            taper(d, pts if sx > 0 else pts[::-1], 16, 20)
    # brows
    lift = {"wow": -22, "surprised": -24, "wonder": -18, "humble": 6, "sleep": 10, "love": -6, "joy": -10}.get(ex, 0)
    bw = (15, 20) if girl else ((20, 26) if ch in ("joseph", "magus") else (18, 24))
    for ex_, sx in ((EYE_L, 1), (EYE_R, -1)):
        tilt = -12 if ex == "humble" else 0
        pts = [(ex_ - sx * 58, BROW_Y + lift + 16 + tilt), (ex_ - sx * 18, BROW_Y + lift - 2), (ex_ + sx * 30, BROW_Y + lift - 4),
               (ex_ + sx * 62, BROW_Y + lift + 10 - tilt)]
        taper(d, pts, bw[1], bw[0], brow_col)
    # nose: a soft shadow and a small curve (reads on the 3/4 views; the head has a modelled nose)
    sh = layer(); sd = ImageDraw.Draw(sh)
    sd.ellipse((*P(232, 300), *P(280, 336)), fill=(150, 80, 60, 70))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(7 * S)))
    d = ImageDraw.Draw(im)
    line(d, arc_pts(256, 316, 18, 10, 20, 160, 12), 7, (150, 92, 70, 190))
    # mouth
    mx, my = 256, MOUTH_Y
    lip = (178, 62, 58, 255) if girl else ink
    mouth_dark, tongue = (112, 34, 30, 255), (222, 108, 100, 255)
    mw = 0.82 if girl else 1.0
    if ex == "talk":
        d.ellipse((*P(mx - 50 * mw, my - 24), *P(mx + 50 * mw, my + 34)), fill=mouth_dark, outline=ink, width=9 * S)
        d.ellipse((*P(mx - 30 * mw, my + 8), *P(mx + 30 * mw, my + 28)), fill=tongue)
        d.rectangle((*P(mx - 30 * mw, my - 18), *P(mx + 30 * mw, my - 8)), fill=(250, 246, 240, 255))
    elif ex in ("wow", "surprised", "coo"):
        r = 34 if ex != "coo" else 26
        d.ellipse((*P(mx - r * 0.82, my - r), *P(mx + r * 0.82, my + r)), fill=mouth_dark, outline=ink, width=9 * S)
        d.ellipse((*P(mx - r * 0.45, my + r * 0.2), *P(mx + r * 0.45, my + r * 0.75)), fill=tongue)
    elif ex in ("joy", "love") or (ex == "smile" and girl):
        wd = 74 if ex == "joy" else (58 if ex == "love" else 52)
        hh = 54 if ex == "joy" else (36 if ex == "love" else 30)
        d.chord((*P(mx - wd, my - hh), *P(mx + wd, my + hh)), 0, 180, fill=mouth_dark, outline=ink, width=9 * S)
        d.chord((*P(mx - wd * 0.55, my + hh * 0.25), *P(mx + wd * 0.55, my + hh * 0.95)), 0, 180, fill=tongue)
        if ex == "joy":
            d.rectangle((*P(mx - wd * 0.86, my - 4), *P(mx + wd * 0.86, my + 9)), fill=(250, 246, 240, 255))
        line(d, [(mx - wd, my), (mx + wd, my)], 9, ink)
    elif ex == "sleep":
        line(d, [(mx - 26 * mw, my + 2), (mx, my + 9), (mx + 26 * mw, my + 2)], 18, lip)
    elif ex == "wonder":
        line(d, arc_pts(mx, my - 14, 40, 22, 30, 150), 15, lip)
    else:   # smile (men) / kind / humble / awake
        wdt = {"kind": 66, "smile": 74, "humble": 50, "awake": 46}.get(ex, 64) * mw
        pts = arc_pts(mx, my - 30, wdt, 36, 22, 158)
        taper(d, pts[:len(pts) // 2 + 1], 14, 22, lip); taper(d, pts[len(pts) // 2:], 22, 14, lip)
    im = im.resize((512, 512), Image.LANCZOS)
    if ch == "baby":
        im = im.rotate(90, expand=False)          # the baby's rest pose lies along x, head to -x (CCW 90)
    im.save(path)


def mode_faces():
    os.makedirs(FACE_DIR, exist_ok=True)
    from PIL import Image
    tiles = []
    for ch in NT_CHARS:
        for ex in EXPRESSIONS[ch]:
            p = os.path.join(FACE_DIR, f"{ch}_{ex}.png"); draw_face(ch, ex, p); tiles.append(p)
    W = 6; sheet = Image.new("RGBA", (256 * W, 256 * ((len(tiles) + W - 1) // W)), (226, 186, 150, 255))
    for i, p in enumerate(tiles):
        sheet.alpha_composite(Image.open(p).resize((256, 256)), ((i % W) * 256, (i // W) * 256))
    sheet.convert("RGB").save(os.path.join(FACE_DIR, "overview.png"))
    print("faces:", len(tiles))


# =============================================================================================== compose (python3)
def mode_compose():
    """dg_build's work ID render + build report -> the story kit's model/id_characters_2x.* + regions_characters.json
    (tools/story/make_sheet.py inputs). Same ID colour code (D&G id_2x scheme)."""
    import numpy as np
    from PIL import Image
    src = json.load(open(os.path.join(NT_WORK, "id_2x.json")))
    shutil.copy(os.path.join(NT_WORK, "id_2x.png"), os.path.join(NT_MODEL, "id_characters_2x.png"))
    ids = src["ids"]
    json.dump({"note": "front-ortho ID render of the rest pose at sheet positions (2000 px = art width); background = "
                       "alpha 0; David-body characters (pipeline/nt_characters.py via dg_build.py)",
               "size": src["size"], "ids": ids}, open(os.path.join(NT_MODEL, "id_characters_2x.json"), "w"), indent=1)
    a = np.asarray(Image.open(os.path.join(NT_WORK, "id_2x.png")).convert("RGBA")).astype(int)
    kk = np.rint((a[..., 0] - 16) / 16) + 15 * np.rint((a[..., 1] - 16) / 16) + 225 * np.rint((a[..., 2] - 64) / 64)
    kk = np.where(a[..., 3] > 127, kk, 0).astype(int)
    h, w = kk.shape
    design = json.load(open(NT_DESIGN_JSON))
    chars = {}
    for ch in NT_CHARS:
        regs = {}
        allb = None
        for e in ids:
            if e["char"] != ch:
                continue
            ys, xs = np.nonzero(kk == e["id"])
            if not len(xs):
                continue
            bb = [xs.min() / w - 0.5, (h - 1 - ys.max()) / w, (xs.max() + 1) / w - 0.5, (h - ys.min()) / w]
            r = regs.setdefault(e["region"], {"hex": PALETTE[ch].get(e["region"], "#cccccc"),
                                              "zh": REGION_NAMES.get(e["region"], (e["region"],) * 2)[0],
                                              "en": REGION_NAMES.get(e["region"], (e["region"],) * 2)[1],
                                              "parts": [], "bboxSheet": bb})
            if e["part"] not in r["parts"]:
                r["parts"].append(e["part"])
            r["bboxSheet"] = [min(r["bboxSheet"][0], bb[0]), min(r["bboxSheet"][1], bb[1]), max(r["bboxSheet"][2], bb[2]), max(r["bboxSheet"][3], bb[3])]
            allb = r["bboxSheet"] if allb is None else [min(allb[0], bb[0]), min(allb[1], bb[1]), max(allb[2], bb[2]), max(allb[3], bb[3])]
        for r in regs.values():
            r["bboxSheet"] = [round(v, 4) for v in r["bboxSheet"]]
        chars[ch] = {"height": design["characters"][ch]["height"], "bboxSheet": [round(v, 4) for v in (allb or [0, 0, 0, 0])],
                     "regions": regs}
    json.dump({"version": 1, "generatedBy": "pipeline/nt_characters.py",
               "note": "Per character: colourable regions, the parts that carry them, demo colour, bbox on the sheet "
                       "(art units, y up from the art bottom). The baby is drawn lying (head to -x). gabriel is not "
                       "printed (fixed paint).",
               "sheet": {ch: {"sheetX": SLOT[ch][0], "sheetY": SLOT[ch][1]} for ch in NT_CHARS},
               "sheetSource": "design.json", "artHeightUnits": 1.227, "characters": chars},
              open(os.path.join(NT_MODEL, "regions_characters.json"), "w"), ensure_ascii=False, indent=1)
    for f in os.listdir(NT_WORK):
        if f.startswith("prev_") or f.startswith("pose_"):
            pass
    print("compose:", {ch: sorted(chars[ch]["regions"]) for ch in NT_CHARS})


# =============================================================================================== gabriel (pack #0)
GABRIEL_K = 0.40 / 0.62


def mode_gabriel():
    """Pack #0's archangel for this story: the GLB with its scene root nodes scaled by 0.645 (0.62 -> 0.40; glTF
    skinning follows the scaled parent, the clips are untouched) and a fixed paint texture = pack #0's demo colouring
    with the printed lines erased the way the app erases a scan (tools/audit/linefree.py)."""
    import struct
    src = os.path.join(ROOT, "assets/gabriel/anim/gabriel.glb")
    data = open(src, "rb").read()
    magic, ver, total = struct.unpack_from("<III", data, 0)
    jl, jt = struct.unpack_from("<II", data, 12)
    js = json.loads(data[20:20 + jl])
    rest = data[20 + jl:]
    scene = js["scenes"][js.get("scene", 0)]
    for n in scene["nodes"]:
        node = js["nodes"][n]
        if "matrix" in node:
            raise SystemExit("gabriel root node uses a matrix")
        s = node.get("scale", [1, 1, 1]); node["scale"] = [v * GABRIEL_K for v in s]
        if "translation" in node:
            node["translation"] = [v * GABRIEL_K for v in node["translation"]]
    jb = json.dumps(js, separators=(",", ":")).encode()
    jb += b" " * ((4 - len(jb) % 4) % 4)
    out = struct.pack("<III", magic, ver, 12 + 8 + len(jb) + len(rest)) + struct.pack("<II", len(jb), jt) + jb + rest
    os.makedirs(NT_MODEL, exist_ok=True)
    os.makedirs(os.path.join(NT_ASSETS, "anim"), exist_ok=True)       # a fixed-paint actor needs only anim/<id>.glb
    open(os.path.join(NT_ASSETS, "anim", "gabriel.glb"), "wb").write(out)
    # paint: pack #0's demo colouring through the app's line eraser (Python copy, kept byte-equal to PageWarp.cs)
    tmp = os.path.join(NT_WORK, "gabriel_lf"); os.makedirs(tmp, exist_ok=True)
    r = subprocess.run(["menv", "python", "tools/audit/linefree.py", tmp, "gabriel"], cwd=ROOT, capture_output=True, text=True)
    print(r.stdout[-800:], r.stderr[-800:])
    cand = [os.path.join(dp, f) for dp, _, fs in os.walk(tmp) for f in fs if f.endswith(".png")]
    if not cand:
        raise SystemExit("linefree produced nothing for gabriel")
    shutil.copy(sorted(cand)[0], os.path.join(NT_MODEL, "gabriel_paint.png"))
    os.makedirs(FACE_DIR, exist_ok=True)
    for f in os.listdir(os.path.join(ROOT, "docs/gabriel/design/faces")):
        if f.startswith("gabriel_") and f.endswith(".png"):
            shutil.copy(os.path.join(ROOT, "docs/gabriel/design/faces", f), os.path.join(FACE_DIR, f))
    for f in ("face3d_gabriel.json", "eyes_gabriel.png"):
        p = os.path.join(ROOT, "assets/gabriel/model", f)
        if os.path.exists(p):
            shutil.copy(p, os.path.join(NT_MODEL, f))
    print("gabriel: scaled", round(GABRIEL_K, 4), "paint from", sorted(cand)[0])


# =============================================================================================== Blender part
def run_blender(mode):
    cmd = [BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "--python", os.path.abspath(__file__), "--", mode]
    print("+", " ".join(cmd), flush=True)
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    keep = [ln for ln in p.stdout.splitlines() if ln.startswith(("[", "BUILD_REPORT", "VERIFY", "NT", "Traceback", "  File", "Error")) or "Error" in ln]
    print("\n".join(keep[-120:]))
    if p.returncode != 0 or "Traceback" in p.stdout or "Traceback" in p.stderr:
        print(p.stderr[-5000:]); sys.exit(f"blender {mode} failed")


try:
    import bpy  # noqa: F401
    IN_BLENDER = True
except ImportError:
    IN_BLENDER = False

if not IN_BLENDER:
    if __name__ == "__main__":
        m = sys.argv[1] if len(sys.argv) > 1 else "all"
        os.makedirs(NT_WORK, exist_ok=True)
        if m in ("design", "all"):
            mode_design()
        if m in ("faces", "all"):
            mode_faces()
        if m in ("build", "all"):
            run_blender("build"); mode_compose()
        if m == "compose":
            mode_compose()
        if m in ("verify", "all"):
            run_blender("verify")
        if m in ("gabriel", "all"):
            mode_gabriel()


# =============================================================================================== Blender: dg_build machinery
PATCHES = [   # (old, new, expected count) applied to the dg_build.py source before it runs here
    ('DESIGN = json.load(open(os.path.join(ROOT, "assets/david-goliath/design.json")))', 'DESIGN = NT_DESIGN', 1),
    ('MODEL = os.path.join(ROOT, "assets/david-goliath/model")', 'MODEL = NT_MODEL', 1),
    ('SHEET = os.path.join(ROOT, "assets/david-goliath/sheet")', 'SHEET = NT_SHEET', 1),
    ('WORK = os.environ.get("DG_WORK", "/tmp/dg_work")', 'WORK = NT_WORK', 1),
    ('BLEND = os.path.join(MODEL, "dg_characters.blend")', 'BLEND = os.path.join(MODEL, "characters.blend")', 1),
    ('CHARS = ("david", "goliath")', 'CHARS = NT_CHARS', 1),
    ('    if ch == "david":\n        rows = list(DAVID_HEAD)', '    if ch != "goliath":\n        rows = list(DAVID_HEAD)', 1),
    ('    if C.ch == "david":\n        def cull(p):', '    if C.ch != "goliath":\n        def cull(p):', 1),
    ('C.add("face", cg, decal=True, jaw=True, post=face_post, cull=cull)',
     'C.add("face", cg, decal=True, jaw=True, post=face_post, cull=getattr(C, "head_cull", None) or cull)', 1),
    ('    if C.ch == "david":\n        ey0, ey1 = DESIGN["characters"]["david"]["proportions"]["earY"]',
     '    if C.ch != "goliath":\n        ey0, ey1 = C.P["earY"]', 1),
    ('Lg = D_LEG if C.ch == "david" else G_LEG', 'Lg = getattr(C, "Lg", D_LEG) if C.ch != "goliath" else G_LEG', 3),
    ('    (build_david if ch == "david" else build_goliath)(C)', '    NT_BUILDERS[ch](C)', 1),
    ('            key = (ch, pt["name"], k)', '            key = (ch, pt.get("piece_as", pt["name"]), k)', 1),
    ('            pb = rig.pose.bones[bone]; tgt = rig.matrix_world @ pb.head',
     '            if bone not in rig.pose.bones: continue\n            pb = rig.pose.bones[bone]; tgt = rig.matrix_world @ pb.head', 1),
    ('{"build": mode_build, "uvcheck": mode_uvcheck, "verify": mode_verify}[MODE]()', '', 1),
]


def patched_dg_source():
    src = open(DG_PATH, encoding="utf-8").read()
    for old, new, n in PATCHES:
        got = src.count(old)
        assert got and (n is None or got == n), f"dg_build.py changed: {old[:70]!r} found {got}x (expected {n})"
        src = src.replace(old, new)
    return src


if IN_BLENDER:
    NT_DESIGN = design_doc(final=False)            # David-space working entries (built at David's size)
    NT_FINAL = design_doc(final=True)
    NT_BUILDERS = {}
    exec(compile(patched_dg_source(), DG_PATH, "exec"), globals())
    EXTRA_BONES = {"mary": FINGER_BONES, "joseph": FINGER_BONES, "shepherd": FINGER_BONES + ["staff"],
                   "magus": FINGER_BONES + ["gift"], "baby": []}

    # ------------------------------------------------------------------ transform David space -> final model space
    def nt_fwd(ch):
        if ch == "baby":
            return lambda p: V(*baby_xf_tuple((p.x, p.y, p.z)))
        k = K[ch]
        return lambda p: p * k

    def nt_inv(ch):
        if ch == "baby":
            return lambda p: V(*baby_inv_tuple((p.x, p.y, p.z)))
        k = K[ch]
        return lambda p: p / k

    def nt_nrm_inv(ch):
        if ch != "baby":
            return lambda n: n
        c, s = math.cos(-BABY_ROT), math.sin(-BABY_ROT)
        return lambda n: V(n.x * c - n.y * s, n.x * s + n.y * c, n.z)

    def build_character_parts(ch):
        C = Ctx(ch)
        NT_BUILDERS[ch](C)
        fwd, inv, ninv = nt_fwd(ch), nt_inv(ch), nt_nrm_inv(ch)
        k = K[ch]
        for pt in C.parts:
            cg = pt["cage"]; cg.v = [fwd(v) for v in cg.v]
            if pt.get("post"):
                f0 = pt["post"]
                pt["post"] = (lambda f0: lambda pts, nrm: [fwd(q) for q in f0([inv(p) for p in pts], [ninv(n) for n in nrm])])(f0)
            if pt.get("cull"):
                c0 = pt["cull"]
                pt["cull"] = (lambda c0: lambda p: c0(inv(p)))(c0)
            for key in ("solidify", "solidify_faces"):
                if pt.get(key):
                    pt[key] = pt[key] * k
        DESIGN["characters"][ch] = NT_FINAL["characters"][ch]
        DESIGN["faceDecals"][ch] = NT_FINAL["faceDecals"][ch]
        C.info = DESIGN["characters"][ch]; C.P = C.info["proportions"]; C.B = bones_of(ch); C.S = k
        return C

    _pose_test_orig = pose_test

    def pose_test(rig):
        names = {b.name for b in rig.data.bones}
        if not {"fingersL", "fingersR", "thumbL", "thumbR"} <= names:
            for side in "LR":
                bend(rig, "shin" + side, V(1, 0, 0), 30)
            bend(rig, "spine", V(1, 0, 0), 20)
            return
        _pose_test_orig(rig)

    # ------------------------------------------------------------------ shared clothing helpers (David space)
    T_DAVID = [(0.2305, 0.0098, 0.0088, -0.0102), (0.2287, 0.0172, 0.0108, -0.0122), (0.2262, 0.0278, 0.0126, -0.0132),
               (0.2152, 0.0328, 0.0139, -0.0137), (0.2040, 0.0312, 0.0141, -0.0136), (0.1920, 0.0309, 0.0133, -0.0121),
               (0.1790, 0.0285, 0.0121, -0.0102), (0.1680, 0.0300, 0.0140, -0.0121), (0.1530, 0.0323, 0.0166, -0.0151),
               (0.1390, 0.0346, 0.0190, -0.0180), (0.1170, 0.0392, 0.0218, -0.0204), (0.0975, 0.0424, 0.0234, -0.0220)]

    def garment_rows(hem, flare=1.0, slim=1.0, belly=0.0, chest=1.0):
        """David's tunic rows continued down to `hem` (a long robe flares toward the ankles)."""
        T = [(y, hw * (slim if y < 0.2 else 1.0) * (chest if 0.19 < y < 0.222 else 1.0), zf, zb) for y, hw, zf, zb in T_DAVID]
        ext = [(0.0800, 0.0442, 0.0248, -0.0232), (0.0620, 0.0460, 0.0264, -0.0244), (0.0440, 0.0480, 0.0282, -0.0258),
               (0.0260, 0.0502, 0.0300, -0.0272), (0.0120, 0.0520, 0.0314, -0.0284)]
        rows = [r for r in T if r[0] >= hem - 1e-6]
        if hem < 0.0975:
            for y, hw, zf, zb in ext:
                if y >= hem - 1e-6:
                    t = (0.0975 - y) / 0.0975
                    rows.append((y, hw * (1 + (flare - 1) * t), zf * (1 + (flare - 1) * t), zb * (1 + (flare - 1) * t)))
            if rows[-1][0] > hem + 1e-6:
                y0, hw0, zf0, zb0 = rows[-1]; t = (0.0975 - hem) / 0.0975
                rows.append((hem, hw0 * (1 + 0.04 * flare), zf0 * (1 + 0.04 * flare), zb0 * (1 + 0.04 * flare)))
        if belly:
            rows = [(y, hw + belly * 0.004 * math.exp(-((y - 0.165) / 0.03) ** 2), zf + belly * 0.006 * math.exp(-((y - 0.165) / 0.03) ** 2), zb)
                    for y, hw, zf, zb in rows]
        return rows

    def skirt_fn(C, hemY, amount=0.55, shin=0.0):
        """David's skirt weights (below the hips a share goes to the thighs) + for long robes a share below the knee to
        the shins, so a kneeling robe follows the shins onto the ground instead of sinking through it."""
        hipY = C.P["hipY"]; hipX = C.P["hipX"]; kneeY = C.P["kneeY"]

        def skirt(w, p):
            if p.y >= hipY:
                return w
            tt = min(1.0, (hipY - p.y) / max(1e-6, hipY - hemY)); sL = min(1.0, max(0.0, 0.5 + p.x / (3.0 * hipX)))
            kk = amount * tt
            w = {b: v * (1 - kk) for b, v in w.items()}
            w["thighL"] = w.get("thighL", 0) + kk * sL; w["thighR"] = w.get("thighR", 0) + kk * (1 - sL)
            if shin and p.y < kneeY:
                kt = shin * smoothstep(kneeY, max(hemY, 0.0) + 0.01, p.y)
                w = {b: v * (1 - kt) for b, v in w.items()}
                w["shinL"] = w.get("shinL", 0) + kt * sL; w["shinR"] = w.get("shinR", 0) + kt * (1 - sL)
            return w
        return skirt

    NT_HEMS = {}                                        # char -> [(part, region, y below which a face is flat)]
    NT_CUFFS = {}                                       # char -> [(part, region, centre, axis, radius)] (David space)

    def fold_field(C, rows, hem, folds, belt_lo, seed):
        """Cloth folds of a garment below the belt (2026-12-02 detail pass, owner: "衣服是光滑的筒"): fine gathers
        just under the belt that open into a few deep, irregular flutes toward the hem; the flutes drift a little
        with height so they do not read as a fluted column. Returns f(p) -> displacement (design space), also used
        by parts that sit on the garment (trims, sash) so they follow the same surface. Torso points only."""
        rnd = random.Random(seed)
        lo = [(k, rnd.uniform(0, 2 * math.pi), w) for k, w in ((4, 0.40), (7, 0.62), (9, 0.34), (11, 0.42), (15, 0.16))]
        hi = [(k, rnd.uniform(0, 2 * math.pi), w) for k, w in ((13, 0.55), (17, 0.45))]
        top = belt_lo - 0.001

        def f(p):
            if p.y >= top or folds <= 0:
                return V()
            hw = table(rows, max(min(p.y, rows[0][0]), hem))[0]
            if abs(p.x) > hw + 0.008:                                          # a sleeve or a hand, not the skirt
                return V()
            a = math.atan2(p.x, p.z + 0.0005)
            t = min(1.0, (top - p.y) / max(1e-6, top - hem))
            g = sum(w * math.cos(k * a + ph) for k, ph, w in hi) * (1 - t) ** 2 * smoothstep(0.0, 0.06, t) * 0.30
            l = sum(w * math.cos(k * a + ph + 0.9 * t * (1 if k % 2 else -1)) for k, ph, w in lo) * t ** 1.15
            hn = V(p.x, 0, p.z + 0.0005)
            if hn.length < 1e-9:
                return V()
            return hn.normalized() * folds * (g + l * 0.62)
        return f

    def build_garment(C, name, reg, rows, sleeve_to=0.0225, sleeve_r=(0.0096, 0.0090), cuff=1.0, folds=0.0012,
                      fold_from=0.168, skirt_amount=0.55, sleeves_on=True, N=88, lip_bot=None, shin=0.0, belt_lo=None,
                      seed=1, cuff_band=True, sleeve_folds=0.0009, row_step=0.0045):
        """A garment shell on David's body: torso rows from the neck to the hem, sleeves extruded from the arm ports
        to `sleeve_to` along the arm (0.0225 = David's short sleeve, 0.088 = to the wrist), skirt folds (fold_field),
        a hem with a rolled bead you can see (cloth thickness), a cuff band at each sleeve end, sleeve folds.
        `folds` = flute depth at the hem (David space); fold_from is kept for old calls (the folds start at belt_lo)."""
        B = C.B
        hem = rows[-1][0]
        belt_lo = belt_lo if belt_lo is not None else min(fold_from + 0.004, 0.172)
        wt0 = C.w(["hips", "spine", "chest", ("neck", 0.008), ("shoulderL", 0.012), ("shoulderR", 0.012)])
        sk = skirt_fn(C, hem, skirt_amount, shin)

        def wtorso(p): return sk(wt0(p), p)
        sleeves = {}
        arm_axes = {}
        if sleeves_on:
            for s in "LR":
                S, E = B["upperArm" + s][0], B["forearm" + s][0]; d = (E - S).normalized()
                LU = (E - S).length; W_ = B["hand" + s][0]; LF = (W_ - E).length
                bones = ["chest", "shoulder" + s, "upperArm" + s] + (["forearm" + s] if sleeve_to > LU * 0.9 else [])
                wsl = C.w(bones)
                n = max(5, int(sleeve_to / 0.0055) + 2)
                st = []
                for i in range(n):
                    t = i / (n - 1); sv = sleeve_to * t
                    pos = S + d * sv if sv <= LU else E + (W_ - E).normalized() * (sv - LU)
                    r = lerp(sleeve_r[0], sleeve_r[1], t) * (1 + (cuff - 1) * smoothstep(0.6, 1.0, t))
                    st.append((pos, (r, r, r * 0.97, r * 0.97)))
                sleeves[s] = (st, wsl, (0.88, 0.0004, 0.0035))
                arm_axes[s] = (S, E, W_, LU, st)
        dense = [0.2305, 0.2296, 0.2287, 0.2275, 0.2262] + [0.2262 - (0.2262 - 0.2040) * i / 4 for i in range(1, 5)]
        nlow = max(8, int((0.2040 - hem) / row_step))
        dense += [0.2040 - (0.2040 - hem) * i / nlow for i in range(1, nlow)] + [hem]   # exact: resample_rows drops
        TT = resample_rows(rows, dense)                                                    # a row a hair below the hem
        assert abs(TT[-1][0] - hem) < 1e-9, (C.ch, name, TT[-1][0], hem)
        cg = torso_shell(C, TT, N, (0.2040, 0.2262), math.radians(30), sleeves, wtorso, reg, e=2.5,
                         lip_top=(0.90, -0.0004, 0.0030), lip_bot=None, direct=True)
        # hem: a rolled bead (out, round, back in and up inside) so the edge reads as cloth, not as a cut tube
        last = list(range((len(TT) - 1) * N, len(TT) * N))
        y, hw, zf, zb = TT[-1]
        bead = lip_bot if lip_bot else (1.030, 0.0012, 0.0008)        # (scale out, drop below the hem, roll height)

        def ring_at(yy, sc):
            zc = (zf + zb) / 2; rd = (zf - zb) / 2
            return [V(se(math.sin(2 * math.pi * j / N), 2.5) * hw * sc, yy, zc + se(math.cos(2 * math.pi * j / N), 2.5) * rd * sc)
                    for j in range(N)]
        r1 = cg.ring(ring_at(y - bead[1] * 0.35, bead[0]), wtorso); cg.bridge(last, r1, reg, 0)
        r2 = cg.ring(ring_at(y - bead[1], bead[0] * 0.995), wtorso); cg.bridge(r1, r2, reg, 0)
        r3 = cg.ring(ring_at(y - bead[1] * 0.85, 0.975), wtorso); cg.bridge(r2, r3, reg, 0)
        r4 = cg.ring(ring_at(y + 0.0045, 0.95), wtorso); cg.bridge(r3, r4, reg, 0)
        C.fold = fold_field(C, TT, hem - bead[1], folds, belt_lo, seed)
        NT_HEMS.setdefault(C.ch, []).append((name, reg, hem + 0.0050))    # bead + the band the printed hem line
                                                                          # covers take one clean texel (no white rim)
        fold = C.fold

        def sleeve_disp(p):
            best = None
            for s, (S, E, W_, LU, st) in arm_axes.items():
                for (a_, b_) in ((S, E), (E, W_)):
                    ab = b_ - a_; t = max(0.0, min(1.0, (p - a_).dot(ab) / ab.dot(ab))); q = a_ + ab * t
                    dist = (p - q).length
                    if dist < 0.020 and (best is None or dist < best[0]):
                        sv = (q - S).length if a_ is S else LU + (q - E).length
                        best = (dist, q, sv, ab.normalized())
            if best is None:
                return V()
            dist, q, sv, ax = best
            if sv < 0.012 or sv > sleeve_to:
                return V()
            rv = p - q
            if rv.length < 1e-9:
                return V()
            rn = rv.normalized()
            ref = perp(V(0, 1, 0), ax); ang = math.atan2(rn.dot(ax.cross(ref)), rn.dot(ref))
            env = smoothstep(0.012, 0.022, sv) * smoothstep(sleeve_to, sleeve_to - 0.010, sv)
            w = math.cos(2 * math.pi * sv / 0.0115 + 1.6 * ang) * 0.65 + math.cos(2 * math.pi * sv / 0.0075 - 2.2 * ang) * 0.35
            return rn * sleeve_folds * env * w

        def post(pts, nrm):
            out = []
            for p, n in zip(pts, nrm):
                q = p + fold(p)
                if sleeves_on and abs(p.x) > 0.024:
                    q = q + sleeve_disp(p)
                out.append(q)
            return out
        C.add(name, cg, post=post, subdiv=0)
        if sleeves_on and cuff_band:                    # a soft band round each sleeve end (cloth thickness at the cuff)
            cgc = Cage()
            for s, (S, E, W_, LU, st) in arm_axes.items():
                (pe, re), (pp, _) = st[-1], st[-2]
                dn = (pe - pp).normalized(); c = pe - dn * 0.0016
                a_ = perp(V(0, 0, 1), dn); b_ = dn.cross(a_)
                rr = re[0] * 1.02
                NT_CUFFS.setdefault(C.ch, []).append((name, reg, c, dn, rr))
                pts = [c + a_ * (rr * math.cos(2 * math.pi * j / 28)) + b_ * (rr * math.sin(2 * math.pi * j / 28)) for j in range(28)]
                pts.append(pts[0])
                bones = ["forearm" + s] if sleeve_to > LU * 0.9 else ["upperArm" + s]
                tube_path(cgc, pts, [0.0013] * len(pts), 8, C.w(bones), reg, 1, cap=False)
            C.add(name + "Cuffs", cgc, subdiv=0, piece_as=name)
        return TT

    def belt_band(C, rows, y0, y1, reg, name="belt", off=0.0006, knot=None):
        cg = Cage(); wb = C.w(["hips", "spine"])
        N = 48; angs = [2 * math.pi * j / N for j in range(N)]
        rings = []
        for y, o in ((y0, 0.0002), (y0 + 0.0005, 0.0012), (lerp(y0, y1, 0.5), 0.0015), (y1 - 0.0005, 0.0012), (y1, 0.0002)):
            rings.append(cg.ring([shell_point(rows, y, a, o + off) for a in angs], wb))
        for a, b in zip(rings, rings[1:] + rings[:1]):
            cg.bridge(a, b, reg, 0)
        C.add(name, cg, subdiv=0)
        if knot:                                          # two hanging ends at the given side x
            cg = Cage()
            x0 = knot
            for dx, ln in ((0.0, 0.026), (0.0034, 0.020)):
                pp, nn = [], []
                for i in range(4):
                    y = y0 + 0.002 - ln * i / 3; x = x0 + dx + 0.0012 * i
                    a = math.asin(max(-1, min(1, x / (table(rows, y)[0] + 0.004))))
                    p = shell_point(rows, y, a, 0.0018); pp.append(p); nn.append((p - V(0, y, 0)).normalized())
                strip(cg, pp, nn, [0.0024, 0.0028, 0.0028, 0.0026], 0.0007, wb, reg, 1)
            C.add(name + "Ends", cg)

    def cap_shell(C, name, reg, rim, thick, NU=36, NV=8, post=None, top_extra=0.0010, wfn=None, pc=0, decal=False):
        """A shell over the skull (hair / cap / turban), rows from rim(u) (u = 0 front, 0.25 = +x side) to the crown,
        pushed out by thick(u, y); the rim row is tucked 0.0006 under the skin (David's hair method)."""
        Hd = C.head; L = C.headL
        cg = Cage(); wfn = wfn or C.w(["head"])
        Hc = V(0, 0.270, L["zc"] - 0.001)
        us = [k_ / NU for k_ in range(NU)]
        rows = []
        for j in range(NV + 1):
            row = []
            for u in us:
                ry = rim(u); t = j / NV
                y = lerp(ry, L["top"] + 0.001, t ** 0.85)
                if j == 0:
                    p = Hd.at(u, ry) - Hd.normal(u, ry) * 0.0006
                else:
                    p = Hd.at(u, min(y, L["top"] - 0.0002))
                    p = p + (p - Hc).normalized() * thick(u, y)
                row.append(p)
            rows.append(cg.ring(row, wfn))
        for a, b in zip(rows, rows[1:]):
            cg.bridge(a, b, reg, pc)
        cg.fan(rows[-1], V(0, L["top"] + top_extra + thick(0.5, L["top"]), L["zc"] - 0.002), wfn, reg, pc)
        C.add(name, cg, post=post, decal=decal)
        return cg

    def body_radius(rows, y, d, zc):
        """Distance from (0, y, zc) along the horizontal unit vector d to a garment's target surface (rows as in
        torso_shell, superellipse e = 2.5); 0 above the garment's top row."""
        if y > rows[0][0]:
            return 0.0
        hw, zf, zb = table(rows, max(y, rows[-1][0]))
        zb_ = (zf + zb) / 2; rd = (zf - zb) / 2
        lo, hi = 0.0, 0.2
        for _ in range(30):
            t = (lo + hi) / 2
            x = t * d.x; z = zc + t * d.z - zb_
            if abs(x / hw) ** 2.5 + abs(z / rd) ** 2.5 < 1.0:
                lo = t
            else:
                hi = t
        return lo

    def drape(C, name, reg, u0, u1, rows_body, y_top, y_bot_fn, off_head=0.0040, off_body=0.0020, NU=24, NV=7,
              wfn=None, folds=0.0, seed=5, edge_roll=0.0, solid=0.0012, sag=0.0012, wrap=0.0, off_face=None):
        """An open cloth hanging from the head (veil / headcloth tails), columns u0..u1 around the back (u = 0 is
        the face), rows y_top -> y_bot(u). Rebuilt 2026-12-02 (owner: stiff flaps, no drape): in every column the
        cloth is the outer hull of the head (+off_head) and the shoulders / back (garment + off_body), so it runs
        from the head's widest point straight onto the shoulders like real cloth, sagging a little in between;
        vertical folds open downward from the head; the front edges roll outward (edge_roll) to show the hem."""
        Hd = C.head; L = C.headL
        cg = Cage()
        wh = C.w(["head"]); wc = C.w([("neck", None), ("chest", None)])
        zc = L["zc"]
        rnd = random.Random(seed)
        fl = [(k, rnd.uniform(0, 2 * math.pi), w) for k, w in ((6, 0.40), (10, 0.60), (15, 0.30))]
        cols = []
        for i in range(NU + 1):
            u = lerp(u0, u1, i / NU)
            yb = y_bot_fn(u)
            pts = []                                    # (r, y) supports of this column
            best = None
            for k_ in range(41):
                y = lerp(L["chin"] - 0.004, y_top, k_ / 40)
                q = Hd.at(u % 1.0, y); r = math.hypot(q.x, q.z - zc)
                pts.append((r + off_head, y))
                if best is None or r > best[0]:
                    best = (r, y, q)
            rmax, ywide, qw = best
            dn = V(qw.x, 0, qw.z - zc); dn = dn.normalized() if dn.length > 1e-9 else V(0, 0, -1)
            for k_ in range(41):
                y = lerp(min(rows_body[0][0], ywide - 0.002), yb - 0.004, k_ / 40)
                rb = body_radius(rows_body, y, dn, zc)
                if rb > 0:
                    pts.append((rb + off_body, y))

            def hull_r(y, pts=pts):
                best_ = 0.0
                above = [p for p in pts if p[1] >= y]; below = [p for p in pts if p[1] <= y]
                for ra, ya in above:
                    for rb_, yb_ in below:
                        r = ra if ya == yb_ else rb_ + (ra - rb_) * (y - yb_) / (ya - yb_)
                        best_ = max(best_, r)
                return best_
            cols.append((u, yb, ywide, dn, hull_r))
        idx = []
        for j in range(NV + 1):
            row = []
            for i, (u, yb, ywide, dn, hull_r) in enumerate(cols):
                tj = j / NV
                y = lerp(y_top, yb, tj)
                uu = u % 1.0; uu = uu if uu <= 0.5 else 1 - uu
                oh = lerp(off_face, off_head, smoothstep(0.16, 0.26, uu)) if off_face is not None else off_head
                if y >= ywide:
                    q = Hd.at(u % 1.0, y); dq = V(q.x, 0, q.z - zc)
                    dirn = dq.normalized() if dq.length > 1e-9 else dn
                    r = dq.length + oh
                else:
                    dirn = dn
                    r = hull_r(y) - (off_head - oh)
                    t = (ywide - y) / max(1e-6, ywide - yb)
                    sg = sag(u) if callable(sag) else sag
                    r -= sg * math.sin(math.pi * min(1.0, t * 1.4)) * smoothstep(0.0, 0.12, t)
                    q = Hd.at(u % 1.0, max(y, 0.2215)); floor_ = math.hypot(q.x, q.z - zc) + 0.0016   # never into the neck
                    rb = body_radius(rows_body, y, dirn, zc)
                    if rb > 0:
                        floor_ = max(floor_, rb + off_body)
                    if wrap:                            # the face side of the cloth wraps in under the jaw
                        k_ = wrap * smoothstep(0.28, 0.17, uu) * smoothstep(L["chin"] + 0.008, L["chin"] - 0.002, y)
                        r = lerp(r, floor_ + 0.0014, k_)
                    r = max(r, floor_)
                tf = smoothstep(ywide + 0.004, yb, y)
                r += folds * tf * sum(w * math.cos(k * 2 * math.pi * u + ph) for k, ph, w in fl)
                e = min(i, NU - i)
                if e <= 2:
                    r += edge_roll * (1.0, 0.45, 0.12)[e]
                p = V(dirn.x * r, y, zc + dirn.z * r)
                wt = smoothstep(0.2290, 0.2500, y)
                w = mixw((wh(p), wt), (wc(p), 1 - wt))
                row.append(cg.add(p, (lambda w: (lambda q: w))(w)))
            idx.append(row)
        for j in range(NV):
            for i in range(NU):
                cg.face((idx[j][i], idx[j][i + 1], idx[j + 1][i + 1], idx[j + 1][i]), reg, 0)
        C.add(name, cg, solidify=solid, subdiv=1)
        return cg

    def head_band(C, name, reg, y_front, y_back, off=0.0050, half_w=0.0016, th=0.0012, pc=0):
        Hd = C.head; L = C.headL
        cg = Cage(); wfn = C.w(["head"])
        N = 40; pts, nr = [], []
        Hc = V(0, 0.270, L["zc"] - 0.001)
        for j in range(N):
            u = j / N; uu = u if u <= 0.5 else 1 - u
            y = lerp(y_front, y_back, smoothstep(0.0, 0.5, uu))
            p = Hd.at(u, y); n = (p - Hc).normalized()
            pts.append(p + n * off); nr.append(n)
        tang = [(pts[(i + 1) % N] - pts[i - 1]).normalized() for i in range(N)]
        wdir = [t.cross(n).normalized() for t, n in zip(tang, nr)]
        band_loop(cg, pts, nr, wdir, half_w, th, wfn, reg, pc)
        C.add(name, cg, subdiv=1)

    def beard_shell(C, name, reg, length=0.010, thick_c=0.0042, thick_s=0.0024, moustache=True, umax=0.255):
        """A beard for David's head (Goliath's build_beard method, David landmarks): from the cheeks / under the lower
        lip down past the chin by `length`; locks displaced; + a moustache. Same region as the hair."""
        Hd = C.head; L = C.headL
        chin, mouth, nose, eye = L["chin"], L["mouth"], L["nose"], L["eye"]
        zc = L["zc"]
        cg = Cage(); wfn = C.w(["head"])
        NU, NV = 33, 12                                 # 2026-12-02: was 19 x 10 with no subdivision (one solid block)
        top_tab = [(0.00, mouth - 0.0058), (0.035, mouth - 0.0052), (0.07, mouth - 0.0010), (0.11, nose - 0.0010),
                   (0.16, eye - 0.0070), (0.21, eye - 0.0015), (umax, eye + 0.0010)]
        bot_tab = [(0.00, chin - length), (0.06, chin - length * 0.95), (0.12, chin - length * 0.70),
                   (0.18, chin - length * 0.25 + 0.002), (0.22, mouth - 0.0040), (umax, nose - 0.0020)]
        low = chin - length

        def base(u, y):
            if y >= chin + 0.0016:
                return Hd.at(u, y), Hd.normal(u, y)
            pc_ = Hd.at(u, chin + 0.0016); n = Hd.normal(u, chin + 0.0016)
            t = (chin + 0.0016 - y) / max(1e-6, chin + 0.0016 - (low - 0.001))
            p = V(pc_.x * (1 - 0.55 * t), y, zc + (pc_.z - zc) * (1 - 0.25 * t * t) - 0.0016 * t)
            n = (n + V(0, -0.6 * t, 0)).normalized()
            return p, n

        def thick(u, y, v):
            uu = abs(((u + 0.5) % 1.0) - 0.5)
            t = lerp(thick_c, thick_s, smoothstep(0.05, 0.25, uu))
            t *= smoothstep(0.0, 0.18, v)
            if uu < 0.06 and y > mouth - 0.008:
                t *= 0.35
            return t + 0.0003
        us = [-umax + 2 * umax * i / (NU - 1) for i in range(NU)]
        outer = []
        for j in range(NV + 1):
            v = j / NV; row = []
            for u in us:
                uu = abs(u)
                yt = table(top_tab, uu)[0]; yb = table(bot_tab, uu)[0]
                if uu < 0.20:                             # the lower edge is a row of lock tips, not a straight cut
                    a_ = math.atan2(math.sin(2 * math.pi * u), math.cos(2 * math.pi * u)) * 16 / (2 * math.pi)
                    yb -= 0.0024 * (length / 0.010) ** 0.5 * (0.5 + 0.5 * math.cos(2 * math.pi * a_)) ** 2 * smoothstep(0.20, 0.10, uu)
                y = lerp(yt, yb, v)
                p, n = base(u % 1.0, y)
                row.append(p + n * thick(u % 1.0, y, v) - n * 0.0004 * (1 - smoothstep(0.0, 0.12, v)))
            outer.append(cg.ring(row, wfn))
        for a, b in zip(outer, outer[1:]):
            cg.bridge(a, b, reg, 0, closed=False)

        rl = random.Random(len(name) * 7 + int(length * 1e4))
        lk = [(rl.uniform(-0.5, 0.5), rl.uniform(0.7, 1.3)) for _ in range(40)]

        def locks(pts, nrm):
            """locks you can count: rounded ridges with deep grooves between them (8 across the chin), stronger below
            the chin; the cage's bottom row ends each lock in a point (owner: 胡子是一整块)"""
            out = []
            for p, n in zip(pts, nrm):
                a = math.atan2(p.x, p.z - zc)
                ph = a * 16 / (2 * math.pi)
                i_ = int(math.floor(ph + 0.5)) % 40
                jit, sc = lk[i_]
                c = math.cos(2 * math.pi * (ph + 0.12 * jit))
                ridge = (0.5 + 0.5 * c) ** 1.4 - 0.42
                below = smoothstep(chin + 0.006, chin - 0.004, p.y)
                g = 0.0010 * sc * ridge * (0.35 + 0.65 * below)
                out.append(p + n * g)
            return out
        C.add(name, cg, post=locks, solidify=0.0020, decal=True, jaw=True, subdiv=1)
        if not moustache:
            return
        cg = Cage()
        pts = []
        for i in range(11):
            f = -1 + 2 * i / 10
            x = f * 0.0105
            y = mouth + 0.0040 - 0.0014 * abs(f) - 0.0036 * abs(f) ** 2.2
            u = math.atan2(x, 0.016) / (2 * math.pi)
            p = Hd.at(u % 1.0, y); n = Hd.normal(u % 1.0, y)
            pts.append((p + n * 0.0010, n))
        rings = []
        for i, (p, n) in enumerate(pts):
            f = -1 + 2 * i / 10
            th = 0.0014 * (1 - 0.75 * abs(f) ** 1.6) + 0.0003
            hh = 0.0021 * (1 - 0.6 * abs(f) ** 1.5) + 0.0003
            t = (pts[min(i + 1, 10)][0] - pts[max(i - 1, 0)][0]).normalized()
            up = perp(V(0, 1, 0), t); nn = t.cross(up).normalized()
            if nn.dot(n) < 0:
                nn = -nn
            rings.append(cg.ring([p + up * (hh * math.cos(2 * math.pi * k_ / 8) * 0.5) + nn * (th * math.sin(2 * math.pi * k_ / 8) * 0.5)
                                  for k_ in range(8)], wfn))
        for a, b in zip(rings, rings[1:]):
            cg.bridge(a, b, reg, 1)
        cg.fan(rings[0], pts[0][0] + (pts[0][0] - pts[1][0]) * 0.6, wfn, reg, 1)
        cg.fan(rings[-1], pts[-1][0] + (pts[-1][0] - pts[-2][0]) * 0.6, wfn, reg, 1)
        C.add(name + "Moustache", cg, decal=True, subdiv=0, piece_as=name)

    def tube_path(cg, path, radii, N, wfn, reg, pc=0, cap=True):
        rings = []
        for i, p in enumerate(path):
            t = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
            a = perp(V(0, 0, 1), t); b = t.cross(a)
            rings.append(cg.ring([p + a * (radii[i] * math.cos(2 * math.pi * j / N)) + b * (radii[i] * math.sin(2 * math.pi * j / N))
                                  for j in range(N)], wfn))
        for r1, r2 in zip(rings, rings[1:]):
            cg.bridge(r1, r2, reg, pc)
        if cap:
            cg.fan(rings[0], path[0] - (path[1] - path[0]).normalized() * radii[0] * 0.5, wfn, reg, pc)
            cg.fan(rings[-1], path[-1] + (path[-1] - path[-2]).normalized() * radii[-1] * 0.5, wfn, reg, pc)
        return rings

    def box(cg, c, hx, hy, hz, wfn, reg, pc=0, bevel=0.15):
        """A bevelled box as a quad cage (a squashed cube subdivided once by the build)."""
        pts = []
        for y in (-1, 1):
            ring = []
            for x, z in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                ring.append(c + V(x * hx, y * hy, z * hz))
            pts.append(cg.ring(ring, wfn))
        cg.bridge(pts[0], pts[1], reg, pc)
        cg.face(tuple(reversed(pts[0])), reg, pc); cg.face(tuple(pts[1]), reg, pc)

    def leg_cfg(hide_above, sandal=True):
        Lg = dict(D_LEG); Lg["hideAbove"] = hide_above
        return Lg

    def sandals(C):
        """David's sandals (soles + ankle strap + instep strap), verbatim from build_david."""
        for s in "LR":
            sd = 1 if s == "L" else -1
            cg = Cage(); ws = C.w([("foot" + s, None), ("toe" + s, None), ("shin" + s, 0.006)])
            bot = [leg_point_full(C, s, 0.0014, a) for a in [math.pi / 2 - 2 * math.pi * u for u in front_dense(12, 0.35)]]
            cen = sum(bot, V()) / len(bot)
            rr = []
            for scl, y in ((0.78, 0.0000), (1.07, 0.0001), (1.09, 0.0010), (1.07, 0.0019), (0.80, 0.0021)):
                rr.append(cg.ring([V(cen.x + (p.x - cen.x) * scl, y, cen.z + (p.z - cen.z) * scl) for p in bot], ws))
            for a, b in zip(rr, rr[1:]):
                cg.bridge(a, b, "sandals", 0)
            cg.grid_cap(rr[0], ws, "sandals", 0); cg.grid_cap(rr[-1], ws, "sandals", 0)
            C.add("sandal" + s, cg)
            cg = Cage()
            ank = [leg_point_full(C, s, 0.0175, 2 * math.pi * j / 24, 0.0004) for j in range(24)]
            ac = sum(ank, V()) / len(ank)
            band_loop(cg, ank, [(p - ac).normalized() for p in ank], [V(0, 1, 0)] * len(ank), 0.0011, 0.0006, ws, "sandals", 1)
            loop = instep_loop(C, s, 0.45, 0.0005)
            lc = sum(loop, V()) / len(loop)
            nr = [(p - lc).normalized() for p in loop]
            ax = rot_about(V(0, 0, 1), V(0, 1, 0), math.radians(6.0) * sd)
            band_loop(cg, loop, nr, [ax] * len(loop), 0.0012, 0.0006, ws, "sandals", 1)
            C.add("sandalStraps" + s, cg, subdiv=0)

    def body(C, fists=(), sleeve_hide=None, leg_hide=0.106):
        """David's head, ears, arms (open hands unless listed in fists) and legs."""
        C.head_cull = lambda p: p.y < 0.2290
        build_head(C)
        C.Lg = leg_cfg(leg_hide)
        for s in "LR":
            A = dict(D_ARM)
            A["fist"] = s in fists
            if sleeve_hide:
                A["hideS"] = sleeve_hide
            build_arm(C, s, A)
            build_leg(C, s, C.Lg)

    def smooth_hair(C):
        build_hair(C)
        C.parts[-1]["post"] = None

    # ------------------------------------------------------------------ the five builders
    def strand_hair(C, name="hair", reg="hair", front=0.0048, temple=0.0010, lock=0.30, depth=0.0006, cull_back=True, cover=None):
        """Hair as locks, not a helmet (2026-12-02 detail pass): a centre parting and locks swept from it to both
        sides (grooves follow the angle around the parting point), a little volume at the temples. Used where the
        hair shows under a veil or headcloth; the back of the skull is culled when it is covered."""
        L = C.headL
        Hc = V(0, 0.270, L["zc"] - 0.001)

        def rim(u):
            return hair_rim(u, False)

        def thick(u, y):
            uu = u % 1.0; uu = uu if uu <= 0.5 else 1 - uu
            t = front + temple * smoothstep(0.05, 0.15, uu) * smoothstep(0.32, 0.20, uu)
            if cover:                                   # under a veil / headcloth: thin above its rim
                t = lerp(t, 0.0030, smoothstep(cover(u) - 0.0010, cover(u) + 0.0030, y))
            return t * smoothstep(rim(u) - 0.0005, rim(u) + 0.0035, y) + 0.0008
        py = L["top"] + 0.003

        def post(pts, nrm):
            out = []
            for p, n in zip(pts, nrm):
                rimy = rim(math.atan2(p.x, p.z - L["zc"]) / (2 * math.pi))
                fade = smoothstep(rimy + 0.0004, rimy + 0.0030, p.y)
                phi = math.atan2(abs(p.x), max(1e-6, py - p.y))
                g = (0.5 + 0.5 * math.cos(2 * math.pi * phi / lock)) ** 2 - 0.35
                part = math.exp(-(p.x / 0.0011) ** 2) * smoothstep(0.279, 0.287, p.y) * smoothstep(-0.006, 0.004, p.z - L["zc"])
                out.append(p + n * (depth * g * fade - 0.0010 * part))
            return out
        cap_shell(C, name, reg, rim, thick, NU=72, NV=12, post=post)
        if cull_back:
            C.parts[-1]["cull"] = lambda p: p.z < L["zc"] + 0.002

    def drop_ears(C):
        C.parts = [pt for pt in C.parts if pt["name"] not in ("earL", "earR")]

    def build_mary(C):
        body(C, sleeve_hide=0.074, leg_hide=0.030)
        drop_ears(C)                                    # under the veil (they poked through it at the sides)

        def rim(u):
            uu = u % 1.0; uu = uu if uu <= 0.5 else 1 - uu
            return lerp(0.2895, 0.2560, smoothstep(0.10, 0.30, uu))
        strand_hair(C, cover=rim)
        R = garment_rows(0.018, flare=1.10, slim=0.94, chest=0.97)
        TT = build_garment(C, "dress", "dress", R, sleeve_to=0.084, sleeve_r=(0.0094, 0.0082), cuff=1.12,
                           folds=0.0042, belt_lo=0.171, skirt_amount=0.45, shin=0.55, seed=3)
        belt_band(C, TT, 0.171, 0.180, "sash", name="sash")

        def cap_thick(u, y):                            # a rolled edge framing the face, a flatter crown
            return 0.0064 + 0.0020 * math.exp(-((y - rim(u) - 0.0016) / 0.0024) ** 2) - 0.0012 * smoothstep(0.292, 0.300, y)
        cap_shell(C, "veilCap", "veil", rim, cap_thick, NU=48, NV=8)
        bot = [(0.15, 0.198), (0.20, 0.206), (0.25, 0.221), (0.31, 0.196), (0.40, 0.180), (0.50, 0.176)]
        drape(C, "veil", "veil", 0.150, 0.850, TT, 0.2620,
              lambda u: table(bot, u if u <= 0.5 else 1 - u)[0], off_head=0.0062, off_body=0.0022, NU=40, NV=12,
              folds=0.0014, edge_roll=0.0006, seed=7, wrap=0.85, off_face=0.0034,
              sag=lambda u: table([(0.15, 0.0050), (0.25, 0.0012), (0.50, 0.0045)], u if u <= 0.5 else 1 - u)[0])
        C.parts[-1]["piece_as"] = "veilCap"
        sandals(C)

    def headcloth(C, cloth, band, TT, front=0.2850):
        def rim(u):
            uu = u % 1.0; uu = uu if uu <= 0.5 else 1 - uu
            return lerp(front, 0.2560, smoothstep(0.12, 0.30, uu))
        cap_shell(C, "headcloth", cloth, rim, lambda u, y: 0.0048, NU=36, NV=7)
        drape(C, "headclothTail", cloth, 0.14, 0.86, TT, 0.2640,
              lambda u: lerp(0.2230, 0.1990, smoothstep(0.20, 0.50, u if u <= 0.5 else 1 - u)), off_head=0.0046,
              off_body=0.0026, NU=36, NV=12, folds=0.0012, edge_roll=0.0005, seed=13, wrap=0.85, off_face=0.0024,
              sag=lambda u: table([(0.14, 0.0040), (0.25, 0.0010), (0.50, 0.0035)], u if u <= 0.5 else 1 - u)[0])
        C.parts[-1]["piece_as"] = "headcloth"
        head_band(C, "band", band, front + 0.0042, 0.2700, off=0.0050, half_w=0.0019, th=0.0014)

    def build_joseph(C):
        body(C, sleeve_hide=0.074, leg_hide=0.064)
        drop_ears(C)                                    # under the headcloth (they showed through its sides)
        R = garment_rows(0.052, flare=1.06, chest=1.03)
        TT = build_garment(C, "robe", "robe", R, sleeve_to=0.082, sleeve_r=(0.0098, 0.0088), cuff=1.08, folds=0.0036,
                           belt_lo=0.170, skirt_amount=0.55, shin=0.35, seed=11)
        belt_band(C, TT, 0.170, 0.180, "belt")
        beard_shell(C, "beard", "hair", length=0.0095, thick_c=0.0040, thick_s=0.0026)
        headcloth(C, "headcloth", "band", TT)
        sandals(C)

    def build_shepherd(C):
        body(C, fists=("R",), sleeve_hide=None, leg_hide=0.106)
        drop_ears(C)                                    # under the headcloth
        TT = build_garment(C, "tunic", "tunic", list(T_DAVID), sleeve_to=0.0225, folds=0.0022, belt_lo=0.171,
                           skirt_amount=0.65, seed=17)
        # sheepskin vest: open arm holes, woolly
        V_ = [(y, hw + 0.0024, zf + 0.0024, zb - 0.0024) for y, hw, zf, zb in T_DAVID if y >= 0.142]
        ys = [0.2287, 0.2275, 0.2262] + [0.2262 - (0.2262 - 0.2040) * i / 4 for i in range(1, 5)] + \
             [0.2040 - (0.2040 - 0.142) * i / 8 for i in range(1, 9)]
        VV = resample_rows(V_, ys)
        wv = C.w(["hips", "spine", "chest", ("shoulderL", 0.012), ("shoulderR", 0.012)])
        cg = torso_shell(C, VV, 40, (0.2040, 0.2262), math.radians(34), {}, wv, "vest", e=2.5,
                         lip_bot=(0.96, 0.0002, 0.0030), direct=True)
        rnd = random.Random(11)
        tufts = [(rnd.uniform(0, 2 * math.pi), rnd.uniform(0.145, 0.228), rnd.uniform(0.6, 1.2)) for _ in range(90)]

        def wool(pts, nrm):
            out = []
            for p, n in zip(pts, nrm):
                a = math.atan2(p.x, p.z); g = 0.0
                for ta, ty, s in tufts:
                    da = (a - ta + math.pi) % (2 * math.pi) - math.pi
                    g += s * math.exp(-(da / 0.22) ** 2 - ((p.y - ty) / 0.006) ** 2)
                out.append(p + n * 0.0009 * min(g, 1.4))
            return out
        C.add("vest", cg, post=wool, subdiv=0)
        belt_band(C, TT, 0.171, 0.181, "belt")
        beard_shell(C, "beard", "hair", length=0.0060, thick_c=0.0032, thick_s=0.0022)
        headcloth(C, "headcloth", "band", TT, front=0.2840)
        sandals(C)
        # staff: through the right fist, foot on the ground, a crook at the top bending away from the body
        cg = Cage(); x = -0.107; z = 0.0015
        path = [V(x, 0.0020 + 0.0350 * i, z) for i in range(10)]
        top = path[-1]
        for i in range(1, 8):
            a = math.pi * i / 7
            path.append(top + V(-0.0120 * (1 - math.cos(a)), 0.0120 * math.sin(a), 0))
        tube_path(cg, path, [0.0026] * len(path), 8, None, "staff", 0)
        C.add("staff", cg, rigid="staff", subdiv=1)

    def build_magus(C):
        body(C, fists=("L",), sleeve_hide=0.070, leg_hide=0.030)
        R = garment_rows(0.016, flare=1.12, chest=1.04, belly=0.6)
        TT = build_garment(C, "robe", "robe", R, sleeve_to=0.080, sleeve_r=(0.0100, 0.0118), cuff=1.25,
                           folds=0.0034, belt_lo=0.170, skirt_amount=0.40, shin=0.55, seed=19, cuff_band=False)
        # gold trim: a broad band at the hem and round both cuffs
        cg = Cage(); wsk = C.w(["hips", "spine"])
        hem = TT[-1][0]
        ring = [shell_point(TT, hem + 0.0040, 2 * math.pi * j / 96, 0.0010) for j in range(96)]   # low: covers the hem bead
        ring = [p + C.fold(p) for p in ring]            # the trim follows the robe's folds
        ring.append(ring[0])
        sk_trim = skirt_fn(C, hem, 0.40, 0.55)
        tube_path(cg, ring, [0.0040] * len(ring), 8, lambda p: sk_trim(wsk(p), p), "trim", 0, cap=False)
        C.add("hemTrim", cg, subdiv=0)
        cg = Cage()
        for s in "LR":
            S, E = C.B["upperArm" + s][0], C.B["forearm" + s][0]; LU = (E - S).length
            W_ = C.B["hand" + s][0]; d2 = (W_ - E).normalized(); c = E + d2 * (0.080 - LU - 0.004)
            nrm_ = d2; a = perp(V(0, 0, 1), nrm_); b = nrm_.cross(a)
            pts = [c + a * (0.0136 * math.cos(2 * math.pi * j / 24)) + b * (0.0136 * math.sin(2 * math.pi * j / 24)) for j in range(24)]
            pts.append(pts[0])
            tube_path(cg, pts, [0.0026] * len(pts), 6, C.w(["forearm" + s]), "trim", 1, cap=False)
        C.add("cuffs", cg, subdiv=0, piece_as="hemTrim")
        belt_band(C, TT, 0.170, 0.181, "trim", name="sashGold")
        C.parts[-1]["piece_as"] = "hemTrim"
        beard_shell(C, "beard", "hair", length=0.024, thick_c=0.0050, thick_s=0.0028)
        L = C.headL
        # turban: a big round wrap from the brow up, with wrap folds; a gold crown ring with points on top of it

        def rim(u):
            uu = u % 1.0; uu = uu if uu <= 0.5 else 1 - uu
            return lerp(0.2810, 0.2600, smoothstep(0.10, 0.40, uu))

        def thick(u, y):
            return 0.0068 + 0.0050 * smoothstep(0.280, 0.296, y) - 0.0030 * smoothstep(0.298, 0.304, y)

        def folds(pts, nrm):
            out = []
            for p, n in zip(pts, nrm):
                a = math.atan2(p.x, p.z)
                g = 0.0007 * math.sin(2 * math.pi * ((p.y - 0.27) / 0.0060) + 1.6 * a)
                out.append(p + n * g)
            return out
        cap_shell(C, "turban", "turban", rim, thick, NU=36, NV=9, post=folds, top_extra=0.0)
        cg = Cage(); wfn = C.w(["head"])
        Hc = V(0, 0.270, L["zc"] - 0.001)
        N = 40; y0 = 0.2860
        base, tops = [], []
        for j in range(N):
            u = j / N
            p = C.head.at(u, min(y0, L["top"] - 0.0006)); n = (p - Hc).normalized()
            p = p + n * (thick(u, y0) + 0.0010)
            base.append(p)
            h = 0.0040 + 0.0058 * max(0.0, math.cos(2 * math.pi * u * 8)) ** 3
            tops.append(p + V(0, h, 0) + n * 0.0006)
        r0 = cg.ring(base, wfn); r1 = cg.ring(tops, wfn)
        r0i = cg.ring([p - (p - V(0, p.y, L["zc"])).normalized() * 0.0012 for p in base], wfn)
        r1i = cg.ring([p - (p - V(0, p.y, L["zc"])).normalized() * 0.0012 for p in tops], wfn)
        cg.bridge(r0, r1, "crown", 0); cg.bridge(r1, r1i, "crown", 0); cg.bridge(r1i, r0i, "crown", 0); cg.bridge(r0i, r0, "crown", 0)
        C.add("crown", cg, subdiv=0)
        sandals(C)
        # the gift: a golden casket hanging from the left fist by a ring handle
        cg = Cage(); gx = 0.107
        box(cg, V(gx, 0.0975, 0.0015), 0.0115, 0.0085, 0.0085, None, "gift", 0)
        box(cg, V(gx, 0.1080, 0.0015), 0.0125, 0.0022, 0.0095, None, "gift", 0)
        box(cg, V(gx, 0.1125, 0.0015), 0.0040, 0.0025, 0.0040, None, "gift", 0)
        ring = [V(gx + 0.0042 * math.cos(2 * math.pi * j / 12), 0.1190 + 0.0062 * math.sin(2 * math.pi * j / 12), 0.0015) for j in range(12)]
        ring.append(ring[0])
        tube_path(cg, ring, [0.0010] * len(ring), 6, None, "gift", 0, cap=False)
        C.add("gift", cg, rigid="gift", subdiv=1)

    def build_baby(C):
        C.head_cull = lambda p: p.y < 0.2290
        build_head(C)
        build_hair(C)
        # swaddled bundle: a soft cocoon from the neck down, a diagonal wrap fold, two mitten hands at the chin
        cg = Cage()
        B = C.B

        def wb(p):
            return weigh(p, [("hips", None), ("spine", None), ("chest", None), ("neck", 0.01)], B, 0.012)
        prof = [(0.070, 0.0), (0.074, 0.0110), (0.084, 0.0185), (0.100, 0.0225), (0.130, 0.0250), (0.165, 0.0258),
                (0.200, 0.0255), (0.220, 0.0240), (0.232, 0.0205), (0.2395, 0.0150), (0.2420, 0.0100)]
        rings = []
        N = 20
        for y, r in prof[1:]:
            rings.append(cg.ring([V(se(math.sin(2 * math.pi * j / N), 2.2) * r, y, se(math.cos(2 * math.pi * j / N), 2.2) * r * 0.82 + 0.002)
                                  for j in range(N)], wb))
        for a, b in zip(rings, rings[1:]):
            cg.bridge(a, b, "swaddle", 0)
        cg.fan(rings[0], V(0, 0.068, 0.002), wb, "swaddle", 0)
        cg.fan(rings[-1], V(0, 0.2445, -0.004), wb, "swaddle", 0)

        def fold(pts, nrm):
            out = []
            for p, n in zip(pts, nrm):
                s_ = p.y + 0.45 * p.x
                g = 0.0011 * math.sin(2 * math.pi * s_ / 0.030) * smoothstep(0.085, 0.11, p.y) * smoothstep(0.235, 0.215, p.y)
                out.append(p + n * g)
            return out
        C.add("swaddle", cg, post=fold)
        cg = Cage()
        for s in "LR":
            h0, h1 = B["hand" + s][0], B["hand" + s][1]
            c = (h0 + h1) / 2
            prof_h = [(-0.0050, 0.0), (-0.0040, 0.0030), (-0.0010, 0.0045), (0.0030, 0.0042), (0.0052, 0.0)]
            rr = []
            for dy, r in prof_h[1:-1]:
                rr.append(cg.ring([c + V(r * math.cos(2 * math.pi * j / 10), dy, r * 0.85 * math.sin(2 * math.pi * j / 10)) for j in range(10)],
                                  C.w(["hand" + s])))
            for a, b in zip(rr, rr[1:]):
                cg.bridge(a, b, "skin", 1)
            cg.fan(rr[0], c + V(0, prof_h[0][0], 0), C.w(["hand" + s]), "skin", 1)
            cg.fan(rr[-1], c + V(0, prof_h[-1][0], 0), C.w(["hand" + s]), "skin", 1)
        C.add("hands", cg)

    # ------------------------------------------------------------------ flat parts (the David way, back AND front)
    # Parts that are too narrow on the print to carry the child's crayon through the line eraser (fingers, ears, feet,
    # sandal straps, head cloths beside the face, the staff, bands, the crown) take ONE clean texel of a region: their
    # own if it has clean paint deep inside, else the named fallback (then the region is printed as a detail line of
    # the fallback, regions_characters.json anchoredTo). Texels come from the previous build's ID render: the deepest
    # pixel of the region (farthest from every other region / the background).
    FLAT = {
        "mary": {"armL": "skin", "armR": "skin", "earL": "skin", "earR": "skin", "legL": "skin", "legR": "skin",
                 "sandalL": "sandals", "sandalR": "sandals", "sandalStrapsL": "sandals", "sandalStrapsR": "sandals",
                 "veilCap": "veil", "sash": "sash", "sashEnds": "sash"},
        "joseph": {"armL": "skin", "armR": "skin", "earL": "skin", "earR": "skin", "legL": "skin", "legR": "skin",
                   "sandalL": "sandals", "sandalR": "sandals", "sandalStrapsL": "sandals", "sandalStrapsR": "sandals",
                   "headcloth": "headcloth", "band": "band", "belt": "belt", "beltEnds": "belt"},
        "shepherd": {"armL": "skin", "armR": "skin", "earL": "skin", "earR": "skin", "legL": "skin", "legR": "skin",
                     "sandalL": "sandals", "sandalR": "sandals", "sandalStrapsL": "sandals", "sandalStrapsR": "sandals",
                     "headcloth": "headcloth", "band": "band", "belt": "belt", "beltEnds": "belt", "staff": "staff"},
        "magus": {"armL": "skin", "armR": "skin", "earL": "skin", "earR": "skin", "legL": "skin", "legR": "skin",
                  "sandalL": "sandals", "sandalR": "sandals", "sandalStrapsL": "sandals", "sandalStrapsR": "sandals",
                  "crown": "crown", "hemTrim": "trim", "gift": "gift"},
        "baby": {"earL": "skin", "earR": "skin", "hands": "skin", "face": "skin", "hair": "hair", "swaddle": "swaddle"},
    }
    FALLBACK = {("mary", "sandals"): "sash", ("joseph", "sandals"): "robe", ("joseph", "band"): "belt",
                ("joseph", "belt"): "robe", ("shepherd", "sandals"): "belt", ("shepherd", "band"): "headcloth",
                ("shepherd", "staff"): "headcloth", ("shepherd", "belt"): "headcloth", ("magus", "sandals"): "robe",
                ("magus", "crown"): "gift", ("magus", "trim"): "gift", ("mary", "sash"): "dress",
                ("mary", "veil"): "veil", ("joseph", "headcloth"): "robe", ("shepherd", "headcloth"): "tunic"}
    MIN_DEPTH = 9                       # px at 2x: deeper than half a printed line (2.25 px at 1x) + 2 px of paint
    NT_ANCHORS = {}

    def region_anchors():
        """{(char, region): (uv, depth px at 2x)} from the previous build's model/id_characters_2x.*."""
        import numpy as np
        pj = os.path.join(NT_MODEL, "id_characters_2x.json"); pp = os.path.join(NT_MODEL, "id_characters_2x.png")
        if not (os.path.exists(pj) and os.path.exists(pp)):
            return {}
        ids = json.load(open(pj))["ids"]
        im = bpy.data.images.load(pp); w, h = im.size
        px = np.array(im.pixels[:], dtype=np.float32).reshape(h, w, 4)[::-1]          # row 0 = top
        bpy.data.images.remove(im)
        r, g, b, al = (px[..., i] * 255 for i in range(4))
        kk = np.rint((r - 16) / 16) + 15 * np.rint((g - 16) / 16) + 225 * np.rint((b - 64) / 64)
        kk = np.where(al > 127, kk, 0).astype(int)
        out = {}
        groups = {}
        for e in ids:
            groups.setdefault((e["char"], e["region"]), []).append(e["id"])
        for key, lst in groups.items():
            m = np.isin(kk, lst)
            if not m.any():
                continue
            ys, xs = np.nonzero(m); y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
            cur = m[max(0, y0 - 2):y1 + 2, max(0, x0 - 2):x1 + 2].copy(); oy, ox = max(0, y0 - 2), max(0, x0 - 2)
            depth = 0; last = cur
            while cur.any() and depth < 80:
                last = cur
                pad = np.pad(cur, 1)
                cur = cur & pad[:-2, 1:-1] & pad[2:, 1:-1] & pad[1:-1, :-2] & pad[1:-1, 2:]
                depth += 1
            yy, xx = np.nonzero(last)
            i = len(yy) // 2
            y, x = yy[i] + oy, xx[i] + ox
            out[key] = ((float((x + 0.5) / w), float(1.0 - (y + 0.5) / h)), depth)
        return out

    _build_character_orig = build_character

    def build_character(ch):
        rig, bodyo, props, cq = _build_character_orig(ch)
        if not NT_ANCHORS:
            NT_ANCHORS.update(region_anchors())
        if not NT_ANCHORS:
            print(f"[{ch}] flat parts: no previous ID render yet (run build twice)")
            return rig, bodyo, props, cq
        n = 0; used = {}
        for o in [bodyo] + props:
            me = o.data
            pid = [0] * len(me.polygons); me.attributes["dg_piece"].data.foreach_get("value", pid)
            uv = me.uv_layers["UVMap"].data
            for p in me.polygons:
                c_, part, _k = PIECE_TABLE[pid[p.index] - 1]
                reg = FLAT.get(ch, {}).get(part)
                if not reg:                             # the rolled hem bead: printed on the outline, sample its region
                    for hp, hr, hy in NT_HEMS.get(ch, []):
                        if part == hp and max(me.vertices[v].co.z for v in p.vertices) < hy * K[ch]:
                            reg = hr
                    for cp, cr_, cc, cd, crr in NT_CUFFS.get(ch, []):      # the cuff band and the sleeve's last 4 mm
                        if part != cp or reg:
                            continue
                        ok = True
                        for v in p.vertices:
                            co = me.vertices[v].co; q = V(co.x, co.z, -co.y) / K[ch] - cc
                            ax = q.dot(cd)
                            if not (-0.0045 < ax < 0.0030 and (q - cd * ax).length < crr + 0.0030):
                                ok = False; break
                        if ok:
                            reg = cr_
                if not reg:
                    continue
                a = NT_ANCHORS.get((ch, reg))
                tgt = reg
                for _ in range(4):                       # follow the fallback chain until the texel is deep enough
                    if a is not None and a[1] >= MIN_DEPTH:
                        break
                    nxt = FALLBACK.get((ch, tgt))
                    if not nxt or nxt == tgt:
                        break
                    tgt = nxt; a = NT_ANCHORS.get((ch, tgt))
                if a is None:
                    continue
                for li in p.loop_indices:
                    uv[li].uv = a[0]
                n += 1; used[part] = (reg, tgt, a[1])
        NT_FLAT_REPORT[ch] = used
        print(f"[{ch}] flat parts: {n} faces -> one clean texel; " + ", ".join(f"{k}:{v[0]}->{v[1]}({v[2]})" for k, v in used.items()))
        return rig, bodyo, props, cq

    NT_FLAT_REPORT = {}
    _mode_build_dg = mode_build

    def mode_build():
        _mode_build_dg()
        json.dump({ch: {k: {"region": v[0], "texelOf": v[1], "depthPx2x": v[2]} for k, v in d.items()}
                   for ch, d in NT_FLAT_REPORT.items()}, open(os.path.join(WORK, "flat_parts.json"), "w"), indent=1)

    NT_BUILDERS.update({"mary": build_mary, "joseph": build_joseph, "shepherd": build_shepherd, "magus": build_magus,
                        "baby": build_baby})
    argv_ = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ONLY = os.environ.get("NT_ONLY")
    if ONLY:
        CHARS = tuple(c for c in NT_CHARS if c in ONLY.split(","))
    {"build": mode_build, "uvcheck": mode_uvcheck, "verify": mode_verify}[argv_[0] if argv_ else "build"]()
