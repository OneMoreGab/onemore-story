"""Saul Sees the Light! (story pack `saul`): skeletal animation of saul, ananias, barnabas (printed) and judas, priest,
tallguard, shortguard, peter (fixed paint) — the clip list of docs/saul/CONTRACT.md §4 / ANIMATION.md (76 actions),
rebuilt 2026-12-04 on David's body (the old file animated the Miracles "friend" lathe bodies).

The David way: the eight are David's body (pipeline/sa_characters.py), so their motion is made with David & Goliath's
animation machinery. This script runs `pipeline/nt_animate.py` (The First Christmas, which runs dg_animate.py) in its
own namespace with literal patches applied in memory (asserted; neither file is edited): channels in design axes,
two-bone IK legs with heel / ball / toe contact, the gait, one key per frame, and nt's shared base / idle / talk /
cheer / wave_hi / kneel / seated. Methods borrowed (re-written here, not imported, their files run Blender on import):
jb_animate.py's cross-legged sit, crouch, duck and merge; fu_animate.py's amazed; pl_animate.py's extras loading.
Translations scale with each character's k (rig.H / 0.30). The five fixed-paint figures are appended from the extras
build ($SA_WORK/chars/extras_model/characters.blend, `pipeline/sa_characters.py extras`).

Stage numbers the pair / basket clips are fitted to (art-width units, story.py): hug 0.10, arm_round 0.10 beside,
hands_on / pour 0.08, the tall guard 0.14 ahead of the led Saul, the basket 0.08 behind Saul's S11 mark, its floor
0.17 above the ground at the window, the rope tops at the window (rig-local (-0.065, 0.235, -0.08)).
The basket (bone `basket`, a child of the root) is placed by the clip; its four rope segments (bones rope1..4) are laid
along rim -> window in bake_clip and scaled to the rope length, so the ropes stretch as the basket goes down.

    python3 pipeline/sa_animate.py build      # actions + assets/saul/anim/<cast>.glb + anim/clips.json
    python3 pipeline/sa_animate.py probe      # $SA_WORK/anim/probe.png: key poses of every clip (workbench renders)
    SA_PROBE_CLIPS=saul_hug,peter_hug python3 pipeline/sa_animate.py probe
"""
import json, math, os, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
NT_ANIM = os.path.join(HERE, "nt_animate.py")
SA_WORK_ROOT = os.environ.get("SA_WORK", "/tmp/saul_work")
EXTRAS_BLEND = os.path.join(SA_WORK_ROOT, "chars", "extras_model", "characters.blend")
SA_CHARS = ("saul", "ananias", "barnabas", "judas", "priest", "tallguard", "shortguard", "peter")
SA_EXTRAS = ("judas", "priest", "tallguard", "shortguard", "peter")
SA_K = {"ananias": 1.08, "saul": 1.22, "barnabas": 1.25, "judas": 1.15, "priest": 1.17, "tallguard": 1.22,
        "shortguard": 0.99, "peter": 1.24}               # = sa_characters.SA_K
SA_H = {ch: round(0.30 * k, 4) for ch, k in SA_K.items()}


def SA_ANIM_CONST():
    global SID, NT, NT_WORK, NT_CHARS, NT_H
    SID = "saul"
    NT = os.path.join(ROOT, "assets", SID)
    NT_WORK = os.path.join(SA_WORK_ROOT, "anim")
    NT_CHARS, NT_H = SA_CHARS, SA_H


def SA_CLI():
    if __name__ != "__main__":
        return
    m = sys.argv[1] if len(sys.argv) > 1 else "build"
    os.makedirs(NT_WORK, exist_ok=True)
    if not os.path.exists(EXTRAS_BLEND):
        sys.exit(f"missing {EXTRAS_BLEND}: run `python3 pipeline/sa_characters.py extras` first")
    if m in ("build", "all"):
        run_blender("build")
    if m in ("probe", "all"):
        os.environ.setdefault("NT_PROBE_COLS", "9")
        run_blender("probe"); compose_probe()


NT_PATCHES = [
    ('NT_H = {"mary": 0.279, "joseph": 0.312, "shepherd": 0.300, "magus": 0.309, "baby": 0.148}\n',
     'NT_H = {"mary": 0.279, "joseph": 0.312, "shepherd": 0.300, "magus": 0.309, "baby": 0.148}\nSA_ANIM_CONST()\n', 1),
    ("'DG = os.path.join(ROOT, \"assets/david-goliath\")', 'DG = NT'", "'DG = os.path.join(ROOT, \"assets/david-goliath\")', 'DG = NT'", 1),
    ('if not IN_BLENDER:\n    if __name__ == "__main__":', 'if not IN_BLENDER:\n    SA_CLI()\n    if False:', 1),
    ('keep = [ln for ln in p.stdout.splitlines() if ln.startswith(("DG_", "NT_",',
     'keep = [ln for ln in p.stdout.splitlines() if ln.startswith(("DG_", "NT_", "SA_",', 1),
    ('{"build": mode_build, "probe": mode_probe}[argv_[0] if argv_ else "build"]()', 'pass', 1),
]


def patched_nt_source():
    src = open(NT_ANIM, encoding="utf-8").read()
    for old, new, n in NT_PATCHES:
        got = src.count(old)
        assert got and (n is None or got == n), f"nt_animate.py changed: {old[:70]!r} found {got}x (expected {n})"
        src = src.replace(old, new)
    return src


__file__ = os.path.abspath(__file__)          # nt's run_blender re-runs THIS file inside Blender
exec(compile(patched_nt_source(), NT_ANIM, "exec"), globals())   # outside Blender this dispatches and exits
# ---------------------------------------------------------------------------- from here on: Blender only
CLIPS[:] = []                                           # nativity's registrations are not ours
FISTS = {}


def open_scene():
    """characters.blend (the three printed) + the five extras appended from the extras build"""
    bpy.ops.wm.open_mainfile(filepath=BLEND)
    sc = bpy.context.scene
    sc.render.fps = FPS
    with bpy.data.libraries.load(EXTRAS_BLEND, link=False) as (src, dst):
        dst.objects = [n for n in src.objects if n.split("_", 1)[0] in SA_EXTRAS]
    for o in dst.objects:
        sc.collection.objects.link(o)
    bpy.context.view_layer.update()
    rigs = {ch: Rig(ch, bpy.data.objects[f"{ch}_rig"]) for ch in CHARS}
    return sc, rigs


# =============================================================================================== helpers
def merge(a, b, t):
    """channel dicts a -> b at t (numbers and vectors lerp; others switch at 0.5): jb_animate.merge"""
    c = {}
    for k_ in set(a) | set(b):
        va, vb = a.get(k_), b.get(k_)
        if isinstance(va, (int, float)) or isinstance(vb, (int, float)):
            c[k_] = lerp(va if va is not None else 0.0, vb if vb is not None else 0.0, t)
        elif hasattr(va, "lerp") and hasattr(vb, "lerp"):
            c[k_] = va.lerp(vb, t)
        elif va is None or vb is None:
            c[k_] = va if vb is None else vb
        else:
            c[k_] = vb if t > 0.5 else va
    return c


def cl01(t):
    return min(1.0, max(0.0, t))


def bump(f, a, b):
    """0 -> 1 -> 0 over frames a..b (a half sine)"""
    return math.sin(math.pi * cl01((f - a) / max(1e-6, b - a))) if a < f < b else 0.0


def ramp(f, a, b):
    return smooth(cl01((f - a) / max(1e-6, b - a)))


def syll(f, N, rate=4.0):
    """a talking jaw: syllable pulses"""
    return 5 + 4 * max(0.0, math.sin(2 * math.pi * f / N * rate)) * abs(math.sin(2 * math.pi * f / N * 1.3 + 0.4))


def steps(rig, c, f, N, v, duty=0.58, lift=0.016, heel=14, toeoff=28, lift_shape=1.0):
    """a gait whose stance speed is v (art units / s): L = v * duty * N / FPS (the stride in final units)"""
    L = v * duty * N / FPS
    g = gait(rig, f, N, L=L, lift=lift * s_(rig), duty=duty, heel=heel, toeoff=toeoff, lift_shape=lift_shape)
    legs_ik_channels(c, g)
    FOOT_FWD.update({sd: (g["leg" + sd][0].z - rig.head["foot" + sd].z) / max(1e-6, L / 2) for sd in "LR"})
    return 2 * math.pi * f / N


FOOT_FWD = {"L": 0.0, "R": 0.0}   # 2026-12-08: arms follow the OPPOSITE foot (the old sine swing walked same-side, 顺拐)


def counter_arm(c, side, base, amp):
    """the arm on `side` swings forward while the opposite foot is forward (set by the last steps() call)"""
    c[f"upperArm{side}.bend"] = base + amp * FOOT_FWD["R" if side == "L" else "L"]


SPEEDS = {}                                             # action -> naturalSpeed (clips.json): in-place locomotion


def mkw(ch, name, N, fn, v, notes=""):
    SPEEDS[f"{ch}_{name}"] = v
    mk(ch, name, N, True, fn, markers={"contactL": 0, "contactR": N // 2}, notes=notes)


SIT_H = 0.036                 # hips joint above the base when sitting cross-legged (x k): jb_animate


def cross_legs(rig, c, h=SIT_H, floor=0.0):
    """sitting cross-legged on the ground (or a mat `floor` high): hips down, ankles crossed in front, knees out"""
    s = s_(rig)
    hy = rig.head["hips"].y
    c["hips.ty"] = c.get("hips.ty", 0.0) + (h * s + floor - hy)
    c["hips.tz"] = c.get("hips.tz", 0.0) - 0.004 * s
    for side in "LR":
        sx = 1 if side == "L" else -1
        c[f"ik.leg{side}"] = V(-sx * 0.014 * s, 0.011 * s + floor, (0.044 if side == "L" else 0.036) * s)
        c[f"pole.leg{side}"] = V(sx * 1.0, -0.15, 0.55)
        c[f"foot{side}.pitch"] = 10
    c["spine.rx"] = c.get("spine.rx", 0.0) + 6


def knees_up(rig, c, lean_back=8):
    """sitting on the ground, both knees up together, feet flat in front (sit_look_up after the fall). Both legs alike:
    with one knee up and one leg out the robe and cloak hems, weighted to both thighs, tore into strips between them
    (A53 recording 2026-12-04, LESSONS L66)"""
    s = s_(rig)
    hy = rig.head["hips"].y
    c["hips.ty"] = c.get("hips.ty", 0.0) + (0.032 * s - hy)
    c["hips.tz"] = c.get("hips.tz", 0.0) - 0.022 * s
    for side in "LR":
        sx = 1 if side == "L" else -1
        b = rig.head["foot" + side]
        c[f"ik.leg{side}"] = V(b.x + sx * 0.004 * s, planted_ankle_y(rig, side, 0), 0.042 * s)
        c[f"pole.leg{side}"] = V(0.12 * sx, 1.0, 0.8)
        c[f"foot{side}.pitch"] = 0
    c["hips.rx"] = c.get("hips.rx", 0.0) - lean_back; c["spine.rx"] = c.get("spine.rx", 0.0) + 6


def crouch(rig, c, w=1.0):
    """a deep squat, feet planted, back rounded, head down (jb_animate)"""
    s = s_(rig)
    tr(c, "hips.ty", -0.072 * w, rig); tr(c, "hips.tz", -0.020 * w, rig)
    stand_feet(rig, c, spread=0.006 * s * w, fwdL=0.006 * s * w, fwdR=0.006 * s * w)
    for side in "LR":
        c[f"pole.leg{side}"] = V(0.3 * (1 if side == "L" else -1), 0.0, 1.0)
    c["spine.rx"] = c.get("spine.rx", 0.0) + 26 * w; c["chest.rx"] = c.get("chest.rx", 0.0) + 8 * w
    c["neck.rx"] = 10 * w; c["head.rx"] = 12 * w


def hands_folded(rig, c, dy=0.004, dz=0.040, w=1.0):
    s = s_(rig)
    arms_ik(c, "L", V(0.004 * s, dy * s, dz * s), V(0.6, -1.0, -0.3), w=w)
    arms_ik(c, "R", V(-0.004 * s, dy * s, dz * s), V(-0.6, -1.0, -0.3), w=w)
    open_hand(c, "L", curl=34, tips=44, thumb=10); open_hand(c, "R", curl=34, tips=44, thumb=10)


# =============================================================================================== shared clips
def walk_v(v, N=32, duty=0.58):
    def fn(rig, f, N_):
        c = base(rig, f, N_)
        ph = steps(rig, c, f, N_, v, duty=duty)
        tr(c, "hips.ty", -0.004 + 0.004 * math.cos(2 * ph), rig)
        c["hips.ry"] = 6 * math.sin(ph); c["chest.ry"] = -9 * math.sin(ph - 0.3); c["head.ry"] = 4 * math.sin(ph - 0.5)
        c["hips.rz"] = 3 * math.cos(ph); c["chest.rz"] = -2 * math.cos(ph - 0.4)
        c["spine.rx"] = 4; c["head.rx"] = -3 + 1.5 * math.cos(2 * ph - 0.6)
        counter_arm(c, "L", 4, 22); c["forearmL.bend"] = 22 + 10 * max(0.0, FOOT_FWD["R"])
        counter_arm(c, "R", 6, 22); c["forearmR.bend"] = 24 + 10 * max(0.0, FOOT_FWD["L"])
        hands(c, rig, curl=26 + 6 * math.sin(ph - 1.2), tips=30, thumb=6)
        return c
    return fn


def listen(rig, f, N):
    """standing listening: hands loosely together low, nodding now and then, weight shifting, smiling"""
    c = idle(rig, f, N)
    s = s_(rig)
    arms_ik(c, "L", V(0.006 * s, -0.060 * s, 0.034 * s), V(0.7, -1.0, -0.3))
    arms_ik(c, "R", V(-0.006 * s, -0.062 * s, 0.034 * s), V(-0.7, -1.0, -0.3))
    open_hand(c, "L", curl=30, tips=40, thumb=8); open_hand(c, "R", curl=30, tips=40, thumb=8)
    nod = K([(0, 0), (30, 0), (38, 1), (46, 0), (60, 0), (66, 1), (74, 0), (96, 0)], f, N, True)
    c["head.rx"] = c.get("head.rx", 0.0) + 8 * nod; c["head.rz"] = 4 * wave(f, N, 1, 0.2)
    return c


def laugh(rig, f, N):
    """a big belly laugh: head back, shoulders and belly bouncing, the right hand slaps the thigh twice per loop"""
    c = base(rig, f, N)
    s = s_(rig)
    ph = 2 * math.pi * f / N
    bb = abs(math.sin(ph * 4))
    slap = K([(0, 0), (8, 1), (12, 0), (24, 0), (32, 1), (36, 0), (48, 0)], f, N, True)
    c["spine.rx"] = -6 - 2 * bb; c["chest.rx"] = -3; c["neck.rx"] = -6; c["head.rx"] = -14 - 4 * bb
    c["shoulderL.raise"] = 4 * bb; c["shoulderR.raise"] = 4 * bb
    tr(c, "hips.ty", -0.002 * bb, rig)
    arms_ik(c, "L", V(0.020 * s, -0.040 * s, 0.050 * s), V(0.9, -1.0, -0.2))
    open_hand(c, "L", curl=20, tips=24, thumb=8)
    arms_ik(c, "R", V(-0.050 * s, lerp(-0.040, -0.080, slap) * s, lerp(0.040, 0.034, slap) * s), V(-1.0, -0.6, -0.3))
    open_hand(c, "R", curl=10, tips=10, thumb=4)
    c["jaw.rx"] = 9 + 3 * bb
    stand_feet(rig, c, spread=0.004 * s, liftR=0.006 * s * slap)
    return c


def amazed(rig, f, N):
    """looks round for the voice (left ... right), mouth open, hands half raised and open (fu_animate.amazed)"""
    c = base(rig, f, N)
    s = s_(rig)
    turn = math.sin(2 * math.pi * f / N)
    c["chest.ry"] = 10 * turn; c["neck.ry"] = 8 * turn; c["head.ry"] = 16 * math.sin(2 * math.pi * f / N - 0.4)
    c["head.rx"] = -8 + 3 * wave(f, N, 2); c["spine.rx"] = -3
    for side in "LR":
        sx = 1 if side == "L" else -1
        arms_ik(c, side, V(sx * 0.058 * s, -0.020 * s, 0.040 * s), V(sx * 1.0, -1.0, -0.2))
        open_hand(c, side, curl=8, tips=8, thumb=0)
        c[f"hand{side}.bend"] = -12
    c["jaw.rx"] = 7
    stand_feet(rig, c, spread=0.003 * s)
    return c


def duck(rig, f, N):
    """one-shot (holds): crouches fast, both arms over the head, then peeps out between them at `peep` (30)"""
    c = base(rig, f, N)
    s = s_(rig)
    t = smooth(f / 8)
    crouch(rig, c, t)
    p = ramp(f, 26, 36)
    for side in "LR":
        sx = 1 if side == "L" else -1
        arms_ik(c, side, V(sx * lerp(0.014, 0.024, p) * s, 0.098 * s, lerp(0.014, 0.020, p) * s), V(sx * 1.0, 0.2, 0.4), w=t)
        open_hand(c, side, curl=lerp(18, 12, t), tips=14, thumb=4)
    c["head.rx"] = lerp(12 * t, -6, p); c["head.ry"] = 12 * p
    c["jaw.rx"] = 4 * t
    return c


def puff(rig, f, N):
    """bent over, hands on the knees, panting: two heaving breaths per loop, head up"""
    c = base(rig, f, N, breath_cycles=2)
    s = s_(rig)
    br = 0.5 + 0.5 * math.sin(2 * math.pi * f / N * 2)
    tr(c, "hips.ty", -0.010, rig); tr(c, "hips.tz", -0.010, rig)
    c["hips.rx"] = 14; c["spine.rx"] = 18 + 3 * br; c["chest.rx"] = 6 - 3 * br; c["neck.rx"] = -14; c["head.rx"] = -10
    for side in "LR":
        sx = 1 if side == "L" else -1
        arms_ik(c, side, V(sx * 0.022 * s, 0.070 * s, 0.038 * s), V(sx * 1.0, -0.4, 0.2), space="root")
        open_hand(c, side, curl=24, tips=30, thumb=8)
    c["shoulderL.raise"] = 5 * br; c["shoulderR.raise"] = 5 * br
    c["jaw.rx"] = 6 + 4 * br
    stand_feet(rig, c, spread=0.008 * s)
    for side in "LR":
        c[f"pole.leg{side}"] = V(0.2 * (1 if side == "L" else -1), 0.0, 1.0)
    return c


def walk_puff(v, N):
    def fn(rig, f, N_):
        """a tired trot carrying the bags (fists at the chest on the straps), short quick steps, leaning forward"""
        c = base(rig, f, N_)
        s = s_(rig)
        ph = steps(rig, c, f, N_, v, duty=0.52, lift=0.012, heel=8, toeoff=22)
        tr(c, "hips.ty", -0.006 + 0.004 * math.cos(2 * ph), rig)
        c["spine.rx"] = 12; c["chest.rx"] = 3; c["neck.rx"] = -6 + 4 * math.cos(2 * ph); c["head.rx"] = -6
        c["hips.ry"] = 5 * math.sin(ph); c["chest.ry"] = -6 * math.sin(ph)
        for side in "LR":
            sx = 1 if side == "L" else -1
            arms_ik(c, side, V(sx * 0.022 * s, (0.006 + 0.003 * math.cos(2 * ph)) * s, 0.030 * s), V(sx * 1.0, -1.0, -0.2))
            fist_like(c, side)
        c["jaw.rx"] = 5 + 3 * abs(math.sin(ph))
        return c
    return fn


def fist_like(c, side, amt=1.0):
    open_hand(c, side, curl=80 * amt, tips=90 * amt, thumb=30 * amt)


def wave_shy(rig, f, N):
    """a shy wave: the right hand at shoulder height waving from the wrist, head tilted, the left hand behind"""
    c = base(rig, f, N)
    s = s_(rig)
    w = math.sin(2 * math.pi * f / N * 3)
    arms_ik(c, "R", V(-0.040 * s, 0.024 * s, 0.040 * s), V(-1.0, -1.0, -0.2))
    open_hand(c, "R", curl=4, tips=4, thumb=4)
    c["handR.bend"] = 0; c["handR.raise"] = 22 * w
    arms_ik(c, "L", V(0.022 * s, -0.050 * s, -0.040 * s), V(1.0, -0.6, 0.4))
    open_hand(c, "L", curl=30, tips=40, thumb=8)
    c["head.rz"] = 8; c["head.rx"] = 4; c["chest.ry"] = 4 * wave(f, N, 1)
    stand_feet(rig, c, spread=0.002 * s)
    return c


def wave_big(rig, f, N):
    """a big two-arm wave over the head, rocking side to side, beaming (Peter)"""
    c = base(rig, f, N)
    s = s_(rig)
    w = math.sin(2 * math.pi * f / N)
    for side in "LR":
        sx = 1 if side == "L" else -1
        c[f"upperArm{side}.raise"] = 118 + 8 * w * sx; c[f"upperArm{side}.bend"] = 10
        c[f"forearm{side}.bend"] = 20 + 14 * (0.5 + 0.5 * w * sx); c[f"hand{side}.bend"] = -10
        open_hand(c, side, curl=4, tips=4, thumb=4)
    c["hips.rz"] = 3 * w; c["chest.rz"] = -4 * w; c["head.rz"] = 5 * w
    tr(c, "hips.tx", 0.004 * w, rig)
    c["jaw.rx"] = 7
    stand_feet(rig, c, spread=0.006 * s)
    return c


def bounce_cheer(rig, f, N):
    """bouncing on the spot (feet planted), the right hand waving high, the left fist pumping"""
    c = base(rig, f, N)
    s = s_(rig)
    b = abs(math.sin(2 * math.pi * f / N))
    tr(c, "hips.ty", -0.006 * (1 - b), rig)
    c["upperArmR.raise"] = 120 + 6 * math.sin(4 * math.pi * f / N); c["upperArmR.bend"] = 14; c["forearmR.bend"] = 18
    open_hand(c, "R", curl=4, tips=4, thumb=4)
    arms_ik(c, "L", V(0.040 * s, (0.040 + 0.030 * b) * s, 0.040 * s), V(1.0, -1.0, -0.2))
    fist_like(c, "L")
    c["head.rx"] = -6; c["jaw.rx"] = 8
    stand_feet(rig, c, spread=0.004 * s)
    return c


# =============================================================================================== saul
def saul_march(rig, f, N):
    """a stiff, stomping angry march: flat-footed stamps, knees lifted, chin up, chest out, fists swinging hard"""
    c = base(rig, f, N)
    s = s_(rig)
    ph = steps(rig, c, f, N, 0.11, duty=0.55, lift=0.030, heel=4, toeoff=10, lift_shape=0.7)
    jolt = max(0.0, math.cos(2 * ph)) ** 6
    tr(c, "hips.ty", -0.006 * jolt, rig)
    c["chest.rx"] = -6; c["spine.rx"] = -2; c["head.rx"] = -8 + 3 * jolt
    c["hips.ry"] = 4 * math.sin(ph); c["chest.ry"] = -5 * math.sin(ph)
    counter_arm(c, "L", 4, 34); c["forearmL.bend"] = 30
    counter_arm(c, "R", 6, 34); c["forearmR.bend"] = 30
    fist_like(c, "L"); fist_like(c, "R")
    return c


def saul_angry_talk(rig, f, N):
    """talks hot-headed: the right hand points at the listener jabbing on the stressed syllables, the left fist at
    the chest, head jutting; one stamp of the right foot per loop (`stamp` 42)"""
    c = base(rig, f, N)
    s = s_(rig)
    jab = K([(0, 0), (6, 1), (12, 0.2), (20, 1), (28, 0.2), (36, 1), (46, 0.2), (60, 1), (72, 0)], f, N, True)
    arms_ik(c, "R", V(-0.020 * s, (0.040 + 0.004 * jab) * s, (0.070 + 0.014 * jab) * s), V(-1.0, -0.6, -0.3))
    open_hand(c, "R", curl=50, tips=60, thumb=30)
    c["fingersR.curl"] = 4; c["fingerTipsR.curl"] = 4            # the pointing hand
    arms_ik(c, "L", V(0.012 * s, 0.010 * s, 0.044 * s), V(1.0, -1.0, -0.3))
    fist_like(c, "L")
    c["spine.rx"] = 6 + 3 * jab; c["neck.rx"] = 6; c["head.rx"] = -2 - 3 * jab; c["head.ry"] = 6 * wave(f, N, 2)
    st = bump(f, 40, 46)
    c["jaw.rx"] = syll(f, N, 5)
    stand_feet(rig, c, spread=0.006 * s, liftR=0.016 * s * bump(f, 34, 42))
    tr(c, "hips.ty", -0.003 * st, rig)
    return c


TAKE_GRAB = 10


def saul_take_letters(rig, f, N):
    """leans in and takes the scroll from the priest's hand at `grab` (10: the timeline shows saul/letters), holds it
    high and proud at `up` (32), then brings it down and tucks it into his belt at `tuck` (58); holds"""
    c = base(rig, f, N)
    s = s_(rig)
    reach = bump(f, 0, 20) if f < 10 else 1 - ramp(f, 10, 20)
    up = ramp(f, 18, 32) * (1 - ramp(f, 44, 58))
    tuck = ramp(f, 46, 60)
    tgt = V(-0.010, 0.040 + 0.030 * reach, 0.090 + 0.040 * reach)
    tgt = tgt.lerp(V(-0.040, 0.150, 0.040), up)
    tgt = tgt.lerp(V(-0.032, -0.038, 0.040), tuck)
    arms_ik(c, "R", V(tgt.x * s, tgt.y * s, tgt.z * s), V(-1.0, -0.6 + 0.8 * up, -0.3))
    open_hand(c, "R", curl=lerp(10, 60, ramp(f, 6, 12)), tips=lerp(10, 70, ramp(f, 6, 12)), thumb=20)
    c["spine.rx"] = 12 * reach - 4 * up; c["chest.rx"] = -6 * up; c["head.rx"] = 4 * reach - 10 * up + 6 * tuck
    c["head.ry"] = -8 * up
    stand_feet(rig, c, spread=0.004 * s, fwdR=0.016 * s * reach)
    return c


def saul_fall_down(rig, f, N):
    """the light hits: the left arm flies up to shield his eyes (`shield` 6), his knees give and he sits down hard
    (`bump` 21, a small rebound), the right hand slaps down behind him; ends as sit_look_up frame 0"""
    a = idle(rig, 0, 60)
    b = saul_sit_look_up(rig, 0, 90)
    t = smooth(cl01((f - 6) / 15)) if f < 21 else 1.0
    c = merge(a, b, t)
    reb = 0.006 * bump(f, 21, 30)
    tr(c, "hips.ty", reb, rig)
    sh = ramp(f, 0, 6)
    c["upperArmL.raise"] = lerp(c["upperArmL.raise"], 110, sh * (1 - ramp(f, 24, 40)) + 0.0)
    c["head.rx"] = c.get("head.rx", 0.0) + 8 * sh * (1 - t)
    c["spine.rx"] = c.get("spine.rx", 0.0) + 14 * bump(f, 8, 26)
    return c


def saul_sit_look_up(rig, f, N):
    """seated cross-legged in the road, leaning back on the right hand, the left hand shading his eyes,
    looking up into the light; small trembling breaths"""
    c = base(rig, f, N, breath_cycles=3)
    s = s_(rig)
    cross_legs(rig, c)                          # cross-legged like sit_pray: a long robe cannot follow one knee up and
    c["hips.rx"] = c.get("hips.rx", 0.0) - 8    # one leg out (it tore) nor two knees up (bare shins poked out)
    tr(c, "hips.tz", -0.006, rig)
    b = wave(f, N, 3)
    arms_ik(c, "R", V(-0.052 * s, 0.006 * s, -0.052 * s), V(-1.0, 0.0, 0.5), space="root")
    open_hand(c, "R", curl=10, tips=10, thumb=10)
    c["handR.bend"] = 40
    arms_ik(c, "L", V(0.012 * s, (0.088 + 0.002 * b) * s, 0.052 * s), V(1.0, 0.2, -0.2))   # the hand over the brows
    open_hand(c, "L", curl=8, tips=8, thumb=4); c["handL.bend"] = -10; c["forearmL.twist"] = -70
    c["spine.rx"] = c.get("spine.rx", 0.0) - 10; c["neck.rx"] = -10; c["head.rx"] = -20 + 1.5 * b
    c["jaw.rx"] = 4
    return c


def saul_get_up_blind(rig, f, N):
    """from sit_look_up: lowers the shading hand, leans forward, pushes up on the right hand (`push` 10) and gets to
    his feet (`up` 34), both hands reaching out in front, head turning, searching"""
    a = saul_sit_look_up(rig, 0, 90)
    b = saul_walk_blind_pose(rig, 0, 48)
    t = smooth(cl01((f - 8) / 28))
    c = merge(a, b, t)
    lean = bump(f, 4, 40)
    c["spine.rx"] = c.get("spine.rx", 0.0) + 24 * lean
    c["head.ry"] = 10 * math.sin(2 * math.pi * f / 40) * t
    return c


def saul_walk_blind_pose(rig, f, N):
    c = base(rig, f, N)
    s = s_(rig)
    for side in "LR":
        sx = 1 if side == "L" else -1
        arms_ik(c, side, V(sx * 0.040 * s, 0.020 * s, 0.070 * s), V(sx * 1.0, -1.0, -0.2))
        open_hand(c, side, curl=10, tips=10, thumb=6)
    c["head.rx"] = -4; c["spine.rx"] = 2
    stand_feet(rig, c, spread=0.004 * s)
    return c


LEAD_D = 0.14                                          # the tall guard this far ahead of Saul on the same line
HOLD = V(-0.004, 0.200, 0.080)                         # the joined hands in Saul's root space (final units)


def saul_walk_blind(rig, f, N):
    """slow careful steps (flat feet, small lift), led by the hand: the right hand forward in the tall guard's left
    (the guard LEAD_D ahead on the same line, same speed), the left hand out a little, head turning, searching"""
    c = base(rig, f, N)
    s = s_(rig)
    ph = steps(rig, c, f, N, 0.05, duty=0.66, lift=0.008, heel=4, toeoff=10)
    tr(c, "hips.ty", -0.004 + 0.002 * math.cos(2 * ph), rig)
    arms_ik(c, "R", HOLD + V(0, 0.002 * math.cos(2 * ph), 0), V(-1.0, -0.8, -0.2), space="root")
    open_hand(c, "R", curl=40, tips=50, thumb=20)
    arms_ik(c, "L", V(0.050 * s, 0.010 * s, 0.060 * s), V(1.0, -1.0, -0.2))
    open_hand(c, "L", curl=12, tips=12, thumb=6)
    c["head.ry"] = 14 * math.sin(2 * math.pi * f / N * 0.5); c["head.rx"] = -4; c["spine.rx"] = 2
    c["hips.ry"] = 3 * math.sin(ph)
    return c


def tallguard_lead_hand(rig, f, N):
    """walks slowly forward (the same gait speed as saul_walk_blind), the left arm reaching back to hold Saul's right
    hand: Saul LEAD_D behind on the same line; the chest turned a little to his left, glancing back over his shoulder"""
    c = base(rig, f, N)
    s = s_(rig)
    ph = steps(rig, c, f, N, 0.05, duty=0.66, lift=0.010, heel=6, toeoff=14)
    tr(c, "hips.ty", -0.003 + 0.002 * math.cos(2 * ph), rig)
    p = HOLD + V(0, 0.002 * math.cos(2 * ph), -LEAD_D)
    arms_ik(c, "L", p, V(1.0, -0.6, 0.4), space="root")
    open_hand(c, "L", curl=40, tips=50, thumb=20)
    counter_arm(c, "R", 6, 18); c["forearmR.bend"] = 24
    c["chest.ry"] = 14; c["neck.ry"] = 8; c["head.ry"] = 20 + 16 * max(0.0, math.sin(2 * math.pi * f / N * 0.5))
    return c


def saul_sit_pray_pose(rig, f, N):
    c = base(rig, f, N)
    cross_legs(rig, c, floor=0.0065)
    b = wave(f, N, 1)
    hands_folded(rig, c, dy=0.006, dz=0.036)
    c["spine.rx"] += 8 + 1.5 * b; c["neck.rx"] = 8; c["head.rx"] = 16 + 2 * b
    return c


def saul_sit_pray(rig, f, N):
    """seated cross-legged on the mat (top 0.0065), hands folded at the chest, head bowed, eyes closed, slow
    breathing; at `shake` (96) a small gentle head shake (Judas offers bread)"""
    c = saul_sit_pray_pose(rig, f, N)
    c["head.ry"] = 9 * math.sin(2 * math.pi * (f - 96) / 12) * bump(f, 94, 118)
    return c


def saul_see_again(rig, f, N):
    """seated cross-legged (Ananias's hands on his head): blinks, rubs his eyes with both hands (`rub` 6), the eyes open
    wide (`open` 20), both hands open out with joy (`joy` 32); the head lifts only a little; holds"""
    c = saul_sit_pray_pose(rig, 0, 120)
    s = s_(rig)
    rub = ramp(f, 2, 8) * (1 - ramp(f, 18, 24))
    joy = ramp(f, 26, 36)
    rr = 0.003 * math.sin(2 * math.pi * f / 6) * rub
    for side in "LR":
        sx = 1 if side == "L" else -1
        eyes = V(sx * (0.010 + rr) * s, 0.064 * s, 0.040 * s)
        rest = V(sx * 0.004 * s, 0.006 * s, 0.036 * s)
        out = V(sx * 0.064 * s, 0.020 * s, 0.050 * s)
        t = rest.lerp(eyes, rub).lerp(out, joy)
        arms_ik(c, side, t, V(sx * 1.0, -1.0, -0.3))
        open_hand(c, side, curl=lerp(34, 6, max(rub, joy)), tips=lerp(44, 6, max(rub, joy)), thumb=4)
        c[f"hand{side}.bend"] = -16 * joy
    c["head.rx"] = lerp(16, 4, ramp(f, 16, 28)); c["neck.rx"] = lerp(8, 2, ramp(f, 16, 28))
    c["spine.rx"] = c["spine.rx"] - 6 * joy
    c["jaw.rx"] = 6 * joy
    return c


def saul_kneel(rig, f, N):
    """on both knees, upright, head bowed, hands folded at the chest, eyes closed (S09, the jug above him)"""
    c = kneel(rig, f, N)
    hands_folded(rig, c, dy=0.004, dz=0.036)
    return c


def saul_eat_bread(rig, f, N):
    """from kneel to sitting back on the heels: takes the loaf from Judas (front-left) at `take` (6), a big happy bite
    at `bite` (36), chews, then laughs (`laugh` 64), the left hand on his belly; holds sitting on the heels"""
    c = kneel(rig, f, N)
    s = s_(rig)
    sitb = ramp(f, 4, 24)
    tr(c, "hips.ty", -0.018 * sitb, rig); tr(c, "hips.tz", -0.008 * sitb, rig)
    take = ramp(f, 0, 6); bite = ramp(f, 20, 34) * (1 - ramp(f, 40, 52)); lau = ramp(f, 60, 70)
    p = V(0.020, 0.030, 0.090).lerp(V(-0.010, 0.010, 0.060), ramp(f, 6, 18))
    p = p.lerp(V(-0.004, 0.056, 0.040), bite)
    p = p.lerp(V(-0.030, 0.000, 0.060), lau)
    arms_ik(c, "R", V(p.x * s, p.y * s, p.z * s), V(-1.0, -1.0, -0.3))
    open_hand(c, "R", curl=20, tips=20, thumb=10)
    c["handR.bend"] = -20 * bite
    arms_ik(c, "L", V(0.014 * s, lerp(-0.010, -0.030, lau) * s, 0.040 * s), V(1.0, -1.0, -0.3))
    open_hand(c, "L", curl=14, tips=16, thumb=6)
    c["spine.rx"] = lerp(6, 0, sitb) - 8 * lau; c["head.rx"] = lerp(14, 0, ramp(f, 0, 10)) + 4 * bite - 12 * lau
    c["neck.rx"] = lerp(8, 0, ramp(f, 0, 10))
    ch = ramp(f, 36, 40) * (1 - ramp(f, 58, 62))
    c["jaw.rx"] = 8 * bump(f, 30, 38) + 4 * abs(math.sin(2 * math.pi * f / 8)) * ch + 8 * lau
    c["shoulderL.raise"] = 3 * lau * abs(math.sin(2 * math.pi * f / 10)); c["shoulderR.raise"] = c["shoulderL.raise"]
    return c


def saul_preach(rig, f, N):
    """on the top step: arms opening wide to everyone (palms up), turning to the left and right listeners, then the
    left hand to his heart, warm and strong; jaw in a syllable rhythm"""
    c = base(rig, f, N)
    s = s_(rig)
    turn = math.sin(2 * math.pi * f / N)
    heart = bump(f, 70, 112)
    op = 0.5 + 0.5 * math.sin(2 * math.pi * f / N * 2)
    arms_ik(c, "R", V(-(0.050 + 0.020 * op) * s, (0.000 + 0.012 * op) * s, 0.060 * s), V(-1.0, -1.0, -0.2))
    open_hand(c, "R", curl=8, tips=8, thumb=4); c["handR.bend"] = -10; c["forearmR.twist"] = 30
    lt = V((0.050 + 0.020 * op) * s, (0.000 + 0.012 * op) * s, 0.060 * s).lerp(V(0.006 * s, 0.006 * s, 0.036 * s), heart)
    arms_ik(c, "L", lt, V(1.0, -1.0, -0.2))
    open_hand(c, "L", curl=8 + 14 * heart, tips=8 + 14 * heart, thumb=4); c["forearmL.twist"] = -30 * (1 - heart)
    c["chest.ry"] = 14 * turn; c["neck.ry"] = 6 * turn; c["head.ry"] = 10 * turn; c["head.rx"] = -4
    c["jaw.rx"] = syll(f, N, 6)
    stand_feet(rig, c, spread=0.005 * s)
    return c


def saul_tiptoe(rig, f, N):
    """big careful tiptoe steps on the balls of the feet, knees high, the right arm out for balance, a finger of the
    left hand to the lips, glancing about"""
    c = base(rig, f, N)
    s = s_(rig)
    ph = steps(rig, c, f, N, 0.06, duty=0.55, lift=0.028, heel=-30, toeoff=40, lift_shape=0.6)
    for side in "LR":
        c[f"foot{side}.pitch"] = max(c.get(f"foot{side}.pitch", 0.0), 24)
    tr(c, "hips.ty", 0.006 + 0.004 * math.cos(2 * ph), rig)
    c["spine.rx"] = 8; c["head.ry"] = 18 * math.sin(2 * math.pi * f / N * 0.5); c["head.rx"] = 2
    arms_ik(c, "R", V(-0.070 * s, 0.020 * s, 0.020 * s), V(-1.0, -0.4, -0.3))
    open_hand(c, "R", curl=6, tips=6, thumb=4)
    arms_ik(c, "L", V(0.006 * s, 0.050 * s, 0.040 * s), V(1.0, -1.0, -0.2))
    open_hand(c, "L", curl=60, tips=70, thumb=30); c["fingersL.curl"] = 0; c["fingerTipsL.curl"] = 0
    return c


HUG_D = 0.10


def hug(rig, f, N):
    """a warm two-armed hug with the partner HUG_D in front, facing (Saul's arms over Peter's shoulders, Peter's round
    Saul's back), hips back and chests leaning in, heads past each other, a small sway in phase"""
    c = base(rig, f, N)
    s = s_(rig)
    sw = math.sin(2 * math.pi * f / N)
    tr(c, "hips.tz", -0.010, rig)
    c["spine.rx"] = 10; c["chest.rx"] = 6; c["hips.rz"] = 2 * sw; c["chest.rz"] = -3 * sw
    over = rig.ch == "saul"
    y = 0.262 if over else 0.205
    for side in "LR":
        sx = 1 if side == "L" else -1
        arms_ik(c, side, V(sx * 0.040, y, HUG_D + 0.018), V(sx * 1.0, -0.2 if over else -0.8, 0.2), space="root")
        open_hand(c, side, curl=24, tips=30, thumb=8)
    c["head.ry"] = 24 if over else -24; c["head.rz"] = 6 * sw; c["head.rx"] = 6
    c["jaw.rx"] = 6
    stand_feet(rig, c, spread=0.004 * s)
    return c


# ---- the basket (S11)
BZ = -0.080                  # basket centre in Saul's root space (his S11 mark is 0.08 in front of where it hangs)
WAIT_F = 0.170               # basket bone head (its floor) above the base while it hangs at the window
BASKET_IN = 0.0040           # the inner floor above the bone head (David space x k)
ROPE_TOP = V(-0.065, 0.235, BZ)


def basket_seat(rig, c, floor, sway=0.0, rz=0.0, rx=0.0):
    """sitting on the basket's floor (bone head at `floor`), knees up, feet flat in front, facing the viewer, hands on
    the front rim; the basket bone placed by channels, the rope tops at the window"""
    s = s_(rig)
    c["basket.tx"] = sway; c["basket.ty"] = floor; c["basket.tz"] = BZ
    c["basket.rz"] = rz; c["basket.rx"] = rx
    rt = rig.head["ropeTop"]
    c["ropeTop.tx"] = ROPE_TOP.x - rt.x; c["ropeTop.ty"] = ROPE_TOP.y - rt.y; c["ropeTop.tz"] = ROPE_TOP.z - rt.z
    inner = floor + BASKET_IN * s
    hy = rig.head["hips"].y
    c["hips.ty"] = c.get("hips.ty", 0.0) + (inner + 0.030 * s - hy)
    c["hips.tz"] = c.get("hips.tz", 0.0) + BZ - 0.026 * s
    c["hips.tx"] = c.get("hips.tx", 0.0) + sway
    for side in "LR":                             # on his toes (heels up): the feet stay inside the 0.11 basket
        sx = 1 if side == "L" else -1
        b = rig.head["foot" + side]
        c[f"ik.leg{side}"] = V(b.x + sx * 0.006 * s + sway, inner + planted_ankle_y(rig, side, 38), BZ - 0.006 * s)
        c[f"pole.leg{side}"] = V(0.25 * sx, 1.0, 0.5)
        c[f"foot{side}.pitch"] = 38
    c["spine.rx"] = c.get("spine.rx", 0.0) + 10; c["chest.rx"] = c.get("chest.rx", 0.0) + 4
    for side in "LR":
        sx = 1 if side == "L" else -1
        arms_ik(c, side, V(sx * 0.024 * s + sway, floor + 0.062 * s, BZ + 0.040 * s), V(sx * 0.6, -0.8, 0.6), space="root")
        open_hand(c, side, curl=60, tips=70, thumb=20)


def saul_basket_wait(rig, f, N):
    """sitting in the basket hanging at the window (floor 0.17 above the base, 0.08 behind his root), holding the front
    rim, peeking down left and right; the basket sways a little on its ropes"""
    c = base(rig, f, N, breath_cycles=2)
    sw = wave(f, N, 1)
    basket_seat(rig, c, WAIT_F, sway=0.0015 * sw, rz=1.4 * sw)
    look = [(0, -18), (20, -18), (36, 22), (60, 22), (76, -18), (90, -18)]
    c["head.ry"] = 0.6 * K(look, f, N, True); c["neck.rx"] = 10; c["head.rx"] = 14
    return c


BD_LAND = 168
BD_DROPS = 6


def basket_floor(f):
    """basket_down: from WAIT_F to 0 in six jerky drops (hand over hand above), a short rope bounce after each, the
    last drop touching down at BD_LAND"""
    step = WAIT_F / BD_DROPS
    y = WAIT_F
    for i in range(BD_DROPS):
        s0 = 8 + 30 * i
        e0 = BD_LAND if i == BD_DROPS - 1 else s0 + 10
        if f >= e0:
            y -= step
            if i < BD_DROPS - 1 and f < e0 + 8:
                y -= 0.0025 * math.sin(math.pi * min(1.0, (f - e0) / 8))
        elif f > s0:
            y -= step * smooth((f - s0) / (e0 - s0))
    return max(0.0, y)


def saul_basket_down(rig, f, N):
    """the descent: the basket floor goes from 0.17 to the ground in six jerky drops (one every 1.0 s), a little bounce
    and swing after each, touching down softly at `land` (168), a bump; Saul holds the rim, looks down, up at the
    window, down again; the ropes stretch (ropeTop stays at the window)"""
    c = base(rig, f, N, breath_cycles=3)
    y = basket_floor(f)
    jolt = sum(bump(f, 18 + 30 * i, 30 + 30 * i) for i in range(BD_DROPS - 1))
    sw = 0.6 * math.sin(2 * math.pi * f / 40) * min(1.0, jolt)
    land = bump(f, BD_LAND, BD_LAND + 10)
    basket_seat(rig, c, y, sway=0.0012 * sw, rz=1.6 * sw + 0.4 * wave(f, 90, 1), rx=1.5 * land)
    c["spine.rx"] += 5 * land + 2 * jolt
    lk = K([(0, 0), (40, 0), (60, 1), (100, 1), (120, 0), (180, 0)], f)
    c["neck.rx"] = 8 - 18 * lk; c["head.rx"] = 14 - 26 * lk + 4 * land
    c["head.ry"] = 10 * math.sin(2 * math.pi * f / 70) * (1 - lk)
    c["shoulderL.raise"] = 4 * min(1.0, jolt); c["shoulderR.raise"] = 4 * min(1.0, jolt)
    return c


def saul_basket_out(rig, f, N):
    """from basket_down's landing: stands up in the basket (`stand` 10) and climbs out over the FRONT rim toward the
    viewer, the left foot (`stepL` 21) then the right (`stepR` 30), ending standing on his root; waves up at the window
    behind him (`wave` 32), a finger of the left hand to his lips; holds (the timeline shrinks the basket away)"""
    s = s_(rig)
    a = base(rig, f, N)
    basket_seat(rig, a, 0.0)
    b = base(rig, f, N)
    b["basket.tz"] = BZ; rt = rig.head["ropeTop"]
    b["ropeTop.tx"] = ROPE_TOP.x - rt.x; b["ropeTop.ty"] = ROPE_TOP.y - rt.y; b["ropeTop.tz"] = ROPE_TOP.z - rt.z
    stand_feet(rig, b, spread=0.004 * s)
    up = ramp(f, 0, 10)
    c = merge(a, b, up)
    inner = BASKET_IN * s
    for side, sx, a0, a1 in (("L", 1, 12, 22), ("R", -1, 21, 31)):
        bf = rig.head["foot" + side]
        z0 = BZ + 0.004
        y0 = inner + planted_ankle_y(rig, side, 0.0)
        lift = 0.090 * s / 1.22 * bump(f, a0, a1)
        if f <= a0:
            seat = a[f"ik.leg{side}"]
            stand = V(bf.x + 0.004 * sx, y0, z0)
            c[f"ik.leg{side}"] = seat.lerp(stand, up)
            c[f"foot{side}.pitch"] = 38 * (1 - up)
        else:
            t = ramp(f, a0, a1)
            c[f"ik.leg{side}"] = V(bf.x + 0.004 * sx, lerp(y0, planted_ankle_y(rig, side, 0.0), t) + lift, lerp(z0, bf.z, t))
            c[f"foot{side}.pitch"] = -14 * bump(f, a0, a1)
        c[f"pole.leg{side}"] = V(0.25 * sx, 1.0, 0.5).lerp(V(0.25 * sx, 0.5 * bump(f, a0, a1), 1.0), up)
    hz = lerp(BZ - 0.026 * s, BZ, up)
    hz = lerp(hz, BZ * 0.45, ramp(f, 12, 22)); hz = lerp(hz, 0.0, ramp(f, 22, 32))
    hy0 = a["hips.ty"]; hy1 = inner * (1 - ramp(f, 18, 30))
    c["hips.ty"] = lerp(hy0, hy1, up) - 0.010 * s * bump(f, 12, 32)
    c["hips.tz"] = hz
    c["hips.tx"] = 0.010 * bump(f, 12, 22) - 0.010 * bump(f, 21, 31)
    c["spine.rx"] = lerp(10, 0, up) + 10 * bump(f, 10, 32)
    w = ramp(f, 30, 36)
    c["upperArmR.raise"] = lerp(c.get("upperArmR.raise", -42), 120, w); c["upperArmR.bend"] = lerp(c.get("upperArmR.bend", 0), -10, w)
    c["forearmR.bend"] = lerp(c.get("forearmR.bend", 16), 20, w)
    if w > 0:
        c.pop("ik.armR", None)
        c["handR.raise"] = 20 * math.sin(2 * math.pi * f / 8) * w
        open_hand(c, "R", curl=4, tips=4, thumb=4)
        arms_ik(c, "L", V(0.006 * s, 0.050 * s, 0.040 * s), V(1.0, -1.0, -0.2), w=w)
        open_hand(c, "L", curl=60, tips=70, thumb=30); c["fingersL.curl"] = 0; c["fingerTipsL.curl"] = 0
    c["head.rx"] = -20 * w; c["head.ry"] = 30 * w; c["chest.ry"] = 18 * w
    return c


# =============================================================================================== ananias
def ananias_kneel_pray(rig, f, N):
    c = kneel(rig, f, N)
    hands_folded(rig, c, dy=0.006, dz=0.036)
    return c


def ananias_kneel_look_up(rig, f, N):
    """kneeling, looks up into the light, both hands open palms up in front, rapt, a slow sway"""
    c = kneel(rig, f, N)
    s = s_(rig)
    sw = wave(f, N, 1)
    for side in "LR":
        sx = 1 if side == "L" else -1
        arms_ik(c, side, V(sx * 0.040 * s, 0.010 * s, 0.056 * s), V(sx * 1.0, -1.0, -0.2))
        open_hand(c, side, curl=8, tips=8, thumb=4); c[f"forearm{side}.twist"] = -40 * sx; c[f"hand{side}.bend"] = -14
    c["spine.rx"] = -2 + 2 * sw; c["neck.rx"] = -10; c["head.rx"] = -22 + 2 * sw; c["head.rz"] = 3 * sw
    c["jaw.rx"] = 4
    return c


def ananias_startle(rig, f, N):
    """from kneel_look_up: jumps up to his feet in alarm (`jump` 6, a little hop, `land` 16), hands up by his face,
    palms out, knees knocking, mouth open; holds"""
    a = ananias_kneel_look_up(rig, 0, 96)
    b = base(rig, f, N)
    s = s_(rig)
    stand_feet(rig, b, spread=0.002 * s)
    for side in "LR":
        sx = 1 if side == "L" else -1
        arms_ik(b, side, V(sx * 0.040 * s, 0.060 * s, 0.034 * s), V(sx * 1.0, -1.0, -0.4))
        open_hand(b, side, curl=0, tips=0, thumb=-6); b[f"hand{side}.bend"] = -30
    b["head.rx"] = -6; b["spine.rx"] = -6; b["jaw.rx"] = 9
    t = smooth(cl01((f - 2) / 10))
    c = merge(a, b, t)
    tr(c, "hips.ty", 0.012 * bump(f, 6, 16), rig)
    knock = math.sin(2 * math.pi * f / 6) * ramp(f, 16, 20)
    for side in "LR":
        c[f"pole.leg{side}"] = V(-0.4 * (1 if side == "L" else -1) * (0.5 + 0.5 * knock), 0.0, 1.0)
    return c


def ananias_nervous(rig, f, N):
    """wringing his hands at his belly, knees knocking, quick glances left and right, a big gulp (`gulp` 40)"""
    c = base(rig, f, N)
    s = s_(rig)
    wr = math.sin(2 * math.pi * f / N * 4)
    arms_ik(c, "L", V((0.004 + 0.004 * wr) * s, -0.024 * s, 0.040 * s), V(0.8, -1.0, -0.2))
    arms_ik(c, "R", V((-0.004 + 0.004 * wr) * s, -0.028 * s, 0.040 * s), V(-0.8, -1.0, -0.2))
    open_hand(c, "L", curl=40 + 20 * wr, tips=50, thumb=10); open_hand(c, "R", curl=40 - 20 * wr, tips=50, thumb=10)
    look = K([(0, 0), (8, -22), (18, -22), (24, 22), (34, 22), (40, 0), (60, 0)], f, N, True)
    c["head.ry"] = look; c["shoulderL.raise"] = 6; c["shoulderR.raise"] = 6
    g = bump(f, 38, 48)
    c["neck.rx"] = 6 * g; c["head.rx"] = -4 + 6 * g
    stand_feet(rig, c, spread=0.002 * s)
    kn = math.sin(2 * math.pi * f / N * 6)
    for side in "LR":
        c[f"pole.leg{side}"] = V(-0.25 * (1 if side == "L" else -1) * (0.5 + 0.5 * kn), 0.0, 1.0)
    tr(c, "hips.ty", -0.003, rig)
    return c


def ananias_tiptoe(rig, f, N):
    """nervous little tiptoe steps on the balls of the feet, shoulders up, both hands up at the chest wringing"""
    c = base(rig, f, N)
    s = s_(rig)
    ph = steps(rig, c, f, N, 0.06, duty=0.55, lift=0.020, heel=-30, toeoff=40, lift_shape=0.6)
    for side in "LR":
        c[f"foot{side}.pitch"] = max(c.get(f"foot{side}.pitch", 0.0), 24)
    tr(c, "hips.ty", 0.006 + 0.003 * math.cos(2 * ph), rig)
    wr = math.sin(2 * math.pi * f / N * 3)
    arms_ik(c, "L", V(0.006 * s, (0.014 + 0.004 * wr) * s, 0.040 * s), V(0.8, -1.0, -0.2))
    arms_ik(c, "R", V(-0.006 * s, (0.012 - 0.004 * wr) * s, 0.040 * s), V(-0.8, -1.0, -0.2))
    open_hand(c, "L", curl=40, tips=50, thumb=10); open_hand(c, "R", curl=40, tips=50, thumb=10)
    c["shoulderL.raise"] = 7; c["shoulderR.raise"] = 7; c["spine.rx"] = 8
    c["head.ry"] = 18 * math.sin(2 * math.pi * f / N * 0.5)
    return c


def ananias_knock(rig, f, N):
    """a timid knock with the left hand on the door post front-left of him: three small taps from `knock` (6), then
    steps back a little and wrings his hands; holds"""
    c = base(rig, f, N)
    s = s_(rig)
    taps = sum(bump(f, 6 + 5 * i, 10 + 5 * i) for i in range(3))
    back = ramp(f, 22, 30)
    p = V(0.070 * s, 0.050 * s, (0.060 + 0.010 * taps) * s).lerp(V(0.004 * s, -0.024 * s, 0.040 * s), back)
    arms_ik(c, "L", p, V(1.0, -0.8, -0.2))
    fist_like(c, "L", 1 - back)
    arms_ik(c, "R", V(-0.006 * s, -0.026 * s, 0.040 * s), V(-0.8, -1.0, -0.2))
    open_hand(c, "R", curl=40, tips=50, thumb=10)
    c["head.ry"] = 16 * (1 - back); c["spine.rx"] = 4 * (1 - back); c["shoulderL.raise"] = 5; c["shoulderR.raise"] = 5
    stand_feet(rig, c, spread=0.002 * s, fwdL=0.010 * s * (1 - back), fwdR=-0.010 * s * back)
    return c


SAUL_HEAD_SIT = 0.212        # the top of seated (sit_pray) Saul's head above his base (final), mat included


def ananias_hands_on(rig, f, N):
    """stands beside the seated Saul (0.08 away, facing him) and rests both hands gently on Saul's head, leaning a
    little, slow breathing"""
    c = base(rig, f, N)
    s = s_(rig)
    b = wave(f, N, 1)
    for side in "LR":
        sx = 1 if side == "L" else -1
        arms_ik(c, side, V(sx * 0.016, SAUL_HEAD_SIT + 0.002 * b, 0.078), V(sx * 1.0, 0.2, 0.2), space="root")
        open_hand(c, side, curl=16, tips=18, thumb=6); c[f"hand{side}.bend"] = 28
    c["spine.rx"] = 18 + 1.5 * b; c["chest.rx"] = 8; c["head.rx"] = 12; c["neck.rx"] = 4
    tr(c, "hips.tz", -0.026, rig)                     # stands back from Saul's crossed knees (the mark is 0.08 away)
    stand_feet(rig, c, spread=0.004 * s, fwdL=-0.026 * s, fwdR=-0.026 * s)
    return c


POUR_N = 72


def ananias_pour(rig, f, N):
    """beside the kneeling Saul (0.08 away, facing him): lifts the jug (it hangs from his right hand by the handle) over
    Saul's head (`lift` 6), rising on tiptoe, tips it to pour (`pour` 18 ... `stop` 60), lowers it; holds"""
    c = base(rig, f, N)
    s = s_(rig)
    up = ramp(f, 4, 16) * (1 - ramp(f, 60, 70))
    tip = ramp(f, 16, 24) * (1 - ramp(f, 56, 62))
    p = V(-0.050, 0.150, 0.020).lerp(V(-0.010, 0.330, 0.060), up)
    arms_ik(c, "R", p, V(-1.0, -0.4, -0.2), space="root")
    open_hand(c, "R", curl=50, tips=60, thumb=20)
    c["handR.bend"] = 40 * tip; c["forearmR.twist"] = 40 * tip
    arms_ik(c, "L", V(0.040 * s, -0.012 * s, 0.050 * s), V(1.0, -1.0, -0.2))
    open_hand(c, "L", curl=8, tips=8, thumb=4); c["forearmL.twist"] = -30
    c["head.rx"] = 10 * up; c["spine.rx"] = 4 * up
    toe = 22 * up
    stand_feet(rig, c, spread=0.003 * s, pitchL=toe, pitchR=toe)
    tr(c, "hips.ty", 0.010 * up, rig)
    return c


# =============================================================================================== barnabas, judas, priest
def barnabas_arm_round(rig, f, N):
    """an arm round the shoulders of the person beside him: Saul 0.1 to his RIGHT (his -X), both facing the same way:
    the right forearm across behind Saul's neck, the hand on Saul's far shoulder; the left hand open in front"""
    c = base(rig, f, N)
    s = s_(rig)
    sw = math.sin(2 * math.pi * f / N)
    arms_ik(c, "R", V(-0.128 + 0.002 * sw, 0.262, -0.010), V(-0.2, 1.0, -0.6), space="root")
    open_hand(c, "R", curl=30, tips=40, thumb=10); c["handR.bend"] = 20
    arms_ik(c, "L", V(0.040 * s, 0.010 * s, 0.070 * s), V(1.0, -1.0, -0.2))
    open_hand(c, "L", curl=8, tips=8, thumb=4); c["forearmL.twist"] = -40
    c["chest.rz"] = 4; c["hips.rz"] = 2 * sw; c["head.rz"] = 4 + 3 * sw; c["head.ry"] = -8
    c["jaw.rx"] = 3
    stand_feet(rig, c, spread=0.006 * s)
    return c


def judas_offer_bread(rig, f, N):
    """holds the loaf out on his right palm, the left hand under it, a hopeful little bow per loop (`bow` 20)"""
    c = base(rig, f, N)
    s = s_(rig)
    bow = bump(f, 12, 32)
    arms_ik(c, "R", V(-0.012 * s, (0.010 - 0.006 * bow) * s, (0.078 + 0.008 * bow) * s), V(-1.0, -1.0, -0.2))
    open_hand(c, "R", curl=14, tips=14, thumb=6); c["forearmR.twist"] = 60; c["handR.bend"] = -10
    arms_ik(c, "L", V(0.004 * s, (-0.002 - 0.006 * bow) * s, (0.072 + 0.008 * bow) * s), V(1.0, -1.0, -0.2))
    open_hand(c, "L", curl=14, tips=14, thumb=6); c["forearmL.twist"] = -60
    c["spine.rx"] = 6 + 12 * bow; c["head.rx"] = 4 + 6 * bow
    stand_feet(rig, c, spread=0.004 * s)
    return c


def priest_idle(rig, f, N):
    """stands calmly on the porch, hands folded in his sleeves at the chest, slow breathing, a slow look round"""
    c = base(rig, f, N)
    s = s_(rig)
    hands_folded(rig, c, dy=0.010, dz=0.034)
    c["head.ry"] = 14 * math.sin(2 * math.pi * f / N); c["head.rx"] = 2
    stand_feet(rig, c, spread=0.003 * s)
    return c


def priest_give_letters(rig, f, N):
    """holds out the rolled scroll toward Saul at the foot of the steps (his right fist reads as holding it until
    Saul's saul/letters appears): the arm out by `out` (18), lets go at `give` (30) and opens the hand: "Go."; holds"""
    c = priest_idle(rig, 0, 150)
    s = s_(rig)
    out = ramp(f, 0, 18)
    arms_ik(c, "R", V(-0.020 * s, (0.010 - 0.030 * out) * s, (0.034 + 0.060 * out) * s), V(-1.0, -1.0, -0.2))
    g = ramp(f, 28, 34)
    open_hand(c, "R", curl=lerp(60, 8, g), tips=lerp(70, 8, g), thumb=lerp(30, 4, g))
    c["forearmR.twist"] = 40 * g
    c["spine.rx"] = 8 * out; c["head.rx"] = 8 * out; c["jaw.rx"] = 5 * bump(f, 28, 36)
    return c


# =============================================================================================== the guards, peter
def tallguard_shrug(rig, f, N):
    """a big shrug at the short guard: shoulders up, palms up and out (`shrug` 14), head tilted, mouth pulled; holds"""
    c = base(rig, f, N)
    s = s_(rig)
    t = ramp(f, 4, 14)
    for side in "LR":
        sx = 1 if side == "L" else -1
        arms_ik(c, side, V(sx * 0.064 * s, -0.010 * s, 0.040 * s), V(sx * 1.0, -1.0, 0.2), w=t)
        open_hand(c, side, curl=8, tips=8, thumb=4); c[f"forearm{side}.twist"] = -60 * sx * t
    c["shoulderL.raise"] = 12 * t; c["shoulderR.raise"] = 12 * t
    c["head.rz"] = 12 * t; c["head.ry"] = 10 * t
    stand_feet(rig, c, spread=0.003 * s)
    return c


def tallguard_scratch_head(rig, f, N):
    """scratching his cap with the right hand (quick little scratches), head tilted, the left hand on his hip"""
    c = base(rig, f, N)
    s = s_(rig)
    sc = math.sin(2 * math.pi * f / N * 8)
    arms_ik(c, "R", V(-0.020 * s, (0.094 + 0.004 * sc) * s, 0.004 * s), V(-1.0, 0.4, 0.2))
    open_hand(c, "R", curl=40 + 20 * sc, tips=60, thumb=10)
    arms_ik(c, "L", V(0.040 * s, -0.060 * s, 0.006 * s), V(1.0, 0.2, -0.6))
    fist_like(c, "L")
    c["head.rz"] = -10; c["head.rx"] = 6; tr(c, "hips.tx", 0.004, rig); c["hips.rz"] = -3
    stand_feet(rig, c, spread=0.004 * s)
    return c


def tallguard_lantern_peer(rig, f, N):
    """holds the lantern up high in his right hand (it hangs from the fist), peers down the road, turning his head
    slowly left and right, leaning forward a little, the left hand on his hip"""
    c = base(rig, f, N)
    s = s_(rig)
    t = math.sin(2 * math.pi * f / N)
    arms_ik(c, "R", V(-0.040 * s, 0.100 * s, 0.050 * s), V(-1.0, -0.6, -0.2))
    open_hand(c, "R", curl=60, tips=70, thumb=24)
    arms_ik(c, "L", V(0.040 * s, -0.060 * s, 0.006 * s), V(1.0, 0.2, -0.6))
    fist_like(c, "L")
    c["spine.rx"] = 8; c["neck.rx"] = -4; c["head.ry"] = 22 * t; c["chest.ry"] = 6 * t
    stand_feet(rig, c, spread=0.004 * s, fwdR=0.010 * s)
    return c


def shortguard_boast(rig, f, N):
    """chest out, thumbs at the chest by his sash, chin up, rocking on his heels, a puffed little nod"""
    c = base(rig, f, N)
    s = s_(rig)
    r = math.sin(2 * math.pi * f / N)
    for side in "LR":
        sx = 1 if side == "L" else -1
        arms_ik(c, side, V(sx * 0.024 * s, 0.006 * s, 0.040 * s), V(sx * 1.0, -0.4, -0.4))
        fist_like(c, side)
    c["chest.rx"] = -8; c["head.rx"] = -10 + 4 * max(0.0, r); c["spine.rx"] = -4
    tr(c, "hips.tz", -0.003 * r, rig)
    stand_feet(rig, c, spread=0.006 * s, pitchL=-8 * max(0.0, r), pitchR=-8 * max(0.0, r))
    return c


def shortguard_doze(rig, f, N):
    """falls asleep standing: the head sinks slowly forward and jerks up (`jerk1` 52, `jerk2` 118), a small sway, arms
    hanging, mouth a little open breathing"""
    c = base(rig, f, N)
    s = s_(rig)
    sink = ramp(f, 0, 50) * (1 - ramp(f, 52, 56)) + ramp(f, 62, 116) * (1 - ramp(f, 118, 120))
    c["neck.rx"] = 18 * sink; c["head.rx"] = 22 * sink; c["spine.rx"] = 4 * sink
    c["hips.rz"] = 2 * math.sin(2 * math.pi * f / N); c["chest.rz"] = -2 * math.sin(2 * math.pi * f / N)
    c["upperArmL.raise"] = -46; c["upperArmR.raise"] = -46
    c["jaw.rx"] = 3 + 2 * wave(f, N, 2)
    stand_feet(rig, c, spread=0.004 * s)
    return c


def peter_peek_afraid(rig, f, N):
    """leans out to look (`peek` 10), then shrinks back (`back` 26): weight back, a nervous little foot lift,
    shoulders up, leaning away, hands up palms out at the chest; his face stays turned to Saul; holds"""
    c = base(rig, f, N)
    s = s_(rig)
    pk = ramp(f, 0, 10) * (1 - ramp(f, 22, 30))
    bk = ramp(f, 24, 32)
    tr(c, "hips.tz", 0.010 * pk - 0.012 * bk, rig)
    c["spine.rx"] = 14 * pk - 10 * bk; c["head.rx"] = -4 * pk
    for side in "LR":
        sx = 1 if side == "L" else -1
        arms_ik(c, side, V(sx * 0.030 * s, 0.040 * s, 0.040 * s), V(sx * 1.0, -1.0, -0.4), w=bk)
        open_hand(c, side, curl=4, tips=4, thumb=-4); c[f"hand{side}.bend"] = -30 * bk
    c["shoulderL.raise"] = 8 * bk; c["shoulderR.raise"] = 8 * bk
    stand_feet(rig, c, spread=0.004 * s, fwdL=0.010 * s * pk - 0.014 * s * bk, liftR=0.010 * s * bump(f, 26, 34))
    c["jaw.rx"] = 4 * bk
    return c


# =============================================================================================== registrations
PLAIN = ("saul", "ananias", "barnabas", "judas", "tallguard", "shortguard", "peter")
for ch in PLAIN:
    mk(ch, "idle", 60, True, idle, notes="breathing, weight shift, looks around (nt)")
    mk(ch, "wave", 30, True, {"tallguard": wave_shy, "peter": wave_big}.get(ch, wave_hi),
       notes={"tallguard": "a shy wave from the wrist", "peter": "a big two-arm wave"}.get(ch, "waves to the viewer (nt)"))
for ch in ("saul", "ananias", "barnabas", "tallguard", "shortguard"):
    mkw(ch, "walk", 32, walk_v(0.09), 0.09, notes="David's walk at 0.09 / s (the staged speed)")
for ch in ("saul", "ananias", "barnabas", "shortguard"):
    mk(ch, "talk", 36, True, talk, notes="talking, one hand opening (nt)")
mk("saul", "cheer", 30, True, cheer, notes="both arms up, little bounces (nt)")
mk("ananias", "cheer", 40, True, bounce_cheer, notes="bouncing on the spot, right hand high, left fist pumping")
for ch in ("ananias", "judas", "tallguard", "shortguard"):
    mk(ch, "listen", 96, True, listen, notes="hands loosely together low, nodding now and then")
for ch in ("barnabas", "judas"):
    mk(ch, "laugh", 48, True, laugh, markers={"slap1": 8, "slap2": 32}, notes="a big belly laugh, slapping the thigh")
for ch in ("tallguard", "shortguard"):
    mk(ch, "amazed", 90, True, amazed, notes="looks round for the voice, mouth open, hands half raised")
    mk(ch, "duck", 45, False, duck, markers={"duck": 8, "peep": 30}, notes="crouches, arms over the head, peeps; holds")
    mk(ch, "puff", 60, True, puff, markers={"breath1": 10, "breath2": 40}, notes="bent over, hands on the knees, panting")
mkw("tallguard", "walk_puff", 24, walk_puff(0.085, 24), 0.085, notes="a tired trot carrying the bags")
mkw("shortguard", "walk_puff", 20, walk_puff(0.085, 20), 0.085, notes="a tired trot carrying the bags")
mkw("saul", "march", 30, saul_march, 0.11, notes="a stiff, stomping angry march")
mk("saul", "angry_talk", 72, True, saul_angry_talk, markers={"stamp": 42}, notes="hot-headed pointing talk, a stamp")
mk("saul", "take_letters", 72, False, saul_take_letters, markers={"grab": TAKE_GRAB, "up": 32, "tuck": 58},
   notes="takes the scroll at `grab`, holds it high, tucks it; holds")
mk("saul", "sit_look_up", 90, True, saul_sit_look_up, notes="seated in the road, shading his eyes, looking up")
mk("saul", "fall_down", 42, False, saul_fall_down, markers={"shield": 6, "bump": 21},
   notes="shields his eyes, sits down hard; ends as sit_look_up")
mk("saul", "get_up_blind", 48, False, saul_get_up_blind, markers={"push": 10, "up": 34},
   notes="from sit_look_up to standing, hands out, searching")
mkw("saul", "walk_blind", 48, saul_walk_blind, 0.05, notes="slow careful steps, led by the right hand")
mk("saul", "sit_pray", 120, True, saul_sit_pray, markers={"shake": 96}, notes="cross-legged on the mat, praying")
mk("saul", "see_again", 48, False, saul_see_again, markers={"rub": 6, "open": 20, "joy": 32},
   notes="rubs his eyes, they open, hands open with joy; holds")
mk("saul", "kneel", 120, True, saul_kneel, notes="on both knees, hands folded, head bowed")
mk("saul", "eat_bread", 90, False, saul_eat_bread, markers={"take": 6, "bite": 36, "laugh": 64},
   notes="takes the bread, a big bite, chews, laughs; holds sitting on the heels")
mk("saul", "preach", 120, True, saul_preach, notes="on the top step, arms open to everyone, a hand to his heart")
mk("saul", "basket_wait", 90, True, saul_basket_wait, notes="sitting in the basket at the window, peeking down")
mk("saul", "basket_down", 180, False, saul_basket_down,
   markers={"drop1": 8, "drop2": 38, "drop3": 68, "drop4": 98, "drop5": 128, "drop6": 158, "land": BD_LAND},
   notes="the descent in six jerky drops, touching down at `land`")
mk("saul", "basket_out", 42, False, saul_basket_out, markers={"stand": 10, "stepL": 21, "stepR": 30, "wave": 32},
   notes="climbs out over the front rim, waves up at the window; holds")
mkw("saul", "tiptoe", 48, saul_tiptoe, 0.06, notes="big careful tiptoe steps, finger to the lips")
mkw("ananias", "tiptoe", 36, ananias_tiptoe, 0.06, notes="nervous little tiptoe steps, hands wringing")
for ch in ("saul", "peter"):
    mk(ch, "hug", 60, True, hug, notes="a warm two-armed hug with the partner 0.10 in front")
mk("ananias", "kneel_pray", 120, True, ananias_kneel_pray, notes="kneels, hands folded, head bowed")
mk("ananias", "kneel_look_up", 96, True, ananias_kneel_look_up, notes="kneeling, looking up into the light, palms up")
mk("ananias", "startle", 30, False, ananias_startle, markers={"jump": 6, "land": 16},
   notes="jumps up to his feet in alarm, hands up; holds")
mk("ananias", "nervous", 60, True, ananias_nervous, markers={"gulp": 40}, notes="wringing his hands, a big gulp")
mk("ananias", "knock", 30, False, ananias_knock, markers={"knock": 6}, notes="three timid taps on the door post")
mk("ananias", "hands_on", 90, True, ananias_hands_on, notes="both hands gently on the seated Saul's head (0.08)")
mk("ananias", "pour", POUR_N, False, ananias_pour, markers={"lift": 6, "pour": 18, "stop": 60},
   notes="lifts the jug over the kneeling Saul's head on tiptoe and pours")
mk("barnabas", "arm_round", 90, True, barnabas_arm_round, notes="an arm round Saul's shoulders (0.10 to his right)")
mk("judas", "offer_bread", 60, True, judas_offer_bread, markers={"bow": 20}, notes="holds out the loaf, a hopeful bow")
mk("priest", "idle", 150, True, priest_idle, notes="hands folded at the chest, a slow look round")
mk("priest", "give_letters", 36, False, priest_give_letters, markers={"out": 18, "give": 30},
   notes="holds out the scroll, lets go at `give`; holds")
mk("tallguard", "shrug", 36, False, tallguard_shrug, markers={"shrug": 14}, notes="a big shrug; holds")
mkw("tallguard", "lead_hand", 48, tallguard_lead_hand, 0.05, notes="leads Saul by the left hand, 0.14 ahead")
mk("tallguard", "scratch_head", 72, True, tallguard_scratch_head, notes="scratches his cap, puzzled")
mk("tallguard", "lantern_peer", 120, True, tallguard_lantern_peer, notes="lantern held high, peering down the road")
mk("shortguard", "boast", 72, True, shortguard_boast, notes="chest out, thumbs by the sash, rocking on his heels")
mk("shortguard", "doze", 120, True, shortguard_doze, markers={"jerk1": 52, "jerk2": 118},
   notes="falls asleep standing, the head sinks and jerks up")
mk("peter", "peek_afraid", 45, False, peter_peek_afraid, markers={"peek": 10, "back": 26},
   notes="leans out to look, then shrinks back afraid; holds")


def contract_clips():
    want = {}
    for c_ in json.load(open(os.path.join(NT, "timeline.json")))["acting"]:
        want.setdefault(c_["who"], set()).add(c_["clip"])
    return {ch: sorted(want.get(ch, ())) for ch in CHARS}


# =============================================================================================== bake: the ropes
ROPE_LEN_D = 0.035           # one rope segment's mesh length, David space (sa_characters.prop_basket)


def bake_clip(rig, clip_):
    """dg's bake + Saul's rope segments laid along rim -> window (scaled to the rope length) on every frame"""
    N = clip_.N
    res = []
    ropes = rig.ch == "saul" and "rope1" in rig.names
    for f in range(N + 1):
        chs, basis, M = evaluate_primary(rig, clip_, f)
        if ropes:
            rim = to_d(rig.carried(M, "rope1").translation)
            top = rig.pos(M, "ropeTop")
            d = top - rim; dist = max(d.length, 1e-5); dn = d / dist
            seg = ROPE_LEN_D * s_(rig)
            sc = max(0.02, min(1.4, dist / (4 * seg)))
            Rw = frame_from(dn, V(0, 0, 1) if abs(dn.z) < 0.9 else V(1, 0, 0))
            for i in range(4):
                n = f"rope{i + 1}"
                p = rim + d * (i / 4.0)
                Cm = rig.carried(M, n)
                basis[n][1] = Vector(Cm.inverted() @ to_bl(p))        # head on p (in the carried frame)
                basis[n][2] = sc                                      # stretched to the rope length
                rig.set_world_rot(basis, M, n, Rw)                    # local +y along rim -> window (+ fk)
        res.append((basis, M))
    return res


_mode_build_nt = mode_build


def mode_build():
    _mode_build_nt()
    meta_p = os.path.join(ANIM, "clips.json")
    meta = json.load(open(meta_p))
    for cl in meta["clips"]:
        cl.pop("naturalSpeed", None)
        if cl["action"] in SPEEDS:
            cl["naturalSpeed"] = SPEEDS[cl["action"]]
    meta["note"] = ("pipeline/sa_animate.py (David's body, 2026-12-04): naturalSpeed = the in-place gait's stance speed "
                    "(art units / s), the staged speeds of the old clips kept")
    json.dump(meta, open(meta_p, "w"), indent=1)
    print("SA_BUILD_OK", len(meta["clips"]))


def mode_probe():
    """nt_animate's probe with the hand props hidden except in the clips that use them"""
    sc, rigs = open_scene()
    d = os.path.join(NT_WORK, "probe"); os.makedirs(d, exist_ok=True)
    sc.render.engine = 'BLENDER_WORKBENCH'; sc.render.resolution_x = sc.render.resolution_y = int(os.environ.get("NT_PROBE_RES", "240"))
    only = os.environ.get("SA_PROBE_CLIPS")
    sh = sc.display.shading; sh.light = 'STUDIO'; sh.color_type = 'SINGLE'; sh.show_cavity = True
    cam = bpy.data.objects.new("PCam", bpy.data.cameras.new("PCam")); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.lens = 50
    names = []
    use = {"saul_take_letters": ("letters",), "saul_eat_bread": ("bread",), "ananias_pour": ("jug",),
           "judas_offer_bread": ("bread",), "tallguard_lantern_peer": ("lantern",),
           "saul_basket_wait": ("basket", "rope1", "rope2", "rope3", "rope4"),
           "saul_basket_down": ("basket", "rope1", "rope2", "rope3", "rope4"),
           "saul_basket_out": ("basket", "rope1", "rope2", "rope3", "rope4")}
    props = ("letters", "bread", "basket", "rope1", "rope2", "rope3", "rope4", "jug", "lantern")
    for rig in rigs.values():
        rig.obj.location = (0, 0, 0)
    for cl in CLIPS:
        if only and cl.action not in only.split(","):
            continue
        rig = rigs[cl.ch]
        keep = use.get(cl.action, ())
        for o in sc.objects:
            if o.type == 'MESH':
                pp = o.name.split("_", 1)[-1]
                o.hide_render = not o.name.startswith(cl.ch + "_") or (pp in props and pp not in keep)
        frames = bake_clip(rig, cl)
        fr_list = [int(x) for x in os.environ.get("SA_PROBE_FRAMES", "").split(",") if x] or [0, cl.N // 2, cl.N]
        for fr in sorted({min(cl.N, max(0, x)) for x in fr_list}):
            apply_basis(rig, frames[fr][0]); bpy.context.view_layer.update()
            H = rig.H
            tgt = Vector((0, 0, H * 0.45))
            dist = H * 3.0 * float(os.environ.get("NT_PROBE_DIST", "1"))
            a = math.radians(float(os.environ.get("NT_PROBE_YAW", "30")))
            cam.location = tgt + Vector((math.sin(a) * dist, -math.cos(a) * dist, H * 0.35))
            cam.rotation_euler = (tgt - cam.location).to_track_quat('-Z', 'Y').to_euler()
            n = f"{cl.action}_{fr}.png"
            sc.render.filepath = os.path.join(d, n); bpy.ops.render.render(write_still=True); names.append(n)
        reset_pose(rig)
    json.dump(names, open(os.path.join(d, "probe.json"), "w"))
    print("NT_PROBE_OK", len(names))


argv_ = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
{"build": mode_build, "probe": mode_probe}[argv_[0] if argv_ else "build"]()
