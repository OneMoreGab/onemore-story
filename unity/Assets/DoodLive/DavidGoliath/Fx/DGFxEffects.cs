// The David & Goliath effects (docs/david-goliath/FX.md has the table): the eleven original timeline ids plus
// ground_shake and waterfall_foam (2026-12-05 soft-cartoon redesign, Hours 附件/onestoryalive-设计图/2026-12-05/特效设计-12种.png).
// Each effect is a pure function of (time, anchor, camera, seed) -> sprites/ribbons, so pausing, frame drops and
// replays never change the look. Sizes and speeds are art-width units (David 0.30 tall, Goliath 0.80).
// Child-friendly rules: no red "blood" colours on impacts, no strobe (one soft flash at most), nothing covers
// David's face during his line in S07 (faith_glow stays behind / beside him).
using System.Collections.Generic;
using UnityEngine;
using static DoodLive.DavidGoliath.FxMath;

namespace DoodLive.DavidGoliath
{
    public abstract class FxDef
    {
        public abstract string Id { get; }
        public abstract float DefaultDur { get; }
        /// <summary>True: 'anchor' follows the bone every frame. False: the effect stays where it started.</summary>
        public virtual bool Follow => true;
        /// <summary>Camera shake (art units) and screen flash (0..1) requested when the effect starts.</summary>
        public virtual float ShakeAmp => 0f;
        public virtual float ShakeDur => 0f;
        public virtual float Flash => 0f;
        public abstract void Emit(FxCtx c, FxBatch b);

        static readonly Color Ink = DesignTokens.Ink, InkSoft = DesignTokens.InkSoft;
        protected static Color Paper => DesignTokens.Paper;
        protected static Color PaperDeep => DesignTokens.PaperDeep;
        protected static Color Sun => DesignTokens.Sun;
        protected static Color Gold => DesignTokens.Gold;
        protected static Color Orange => DesignTokens.Orange;
        protected static Color Sky => DesignTokens.Sky;
        protected static Color SoftInk => InkSoft;
        protected static Color InkC => Ink;
        protected static readonly Color White = Color.white;
        protected static readonly Color Stone = new Color32(0xB9, 0xB4, 0xAA, 255);   // design.json david.stone

        protected static readonly Color[] Crayons =
        {
            DesignTokens.Red, DesignTokens.Orange, DesignTokens.Sun, DesignTokens.Leaf,
            DesignTokens.Sky, DesignTokens.Pink, DesignTokens.Grape,
        };
    }

    public static class FxLibrary
    {
        static Dictionary<string, FxDef> map;

        public static IReadOnlyDictionary<string, FxDef> All
        {
            get
            {
                if (map == null)
                {
                    map = new Dictionary<string, FxDef>();
                    foreach (var d in new FxDef[]
                             {
                                 new DustPuff(), new MemoryLionBear(), new BrookRipple(), new FaithGlow(), new SlingTrail(),
                                 new StoneTrail(), new HitFlash(), new DizzyStars(), new DustBurst(), new Confetti(), new GoldenRays(),
                                 new GroundShake(), new WaterfallFoam(),   // added 2026-12-05 (design sheet 特效设计-12种)
                             })
                        map[d.Id] = d;
                    // Story packs, added after D&G so an existing id is never replaced. GENERATED from each pack's
                    // assets/<id>/manifest.json "fx" by tools/story/merge_packs.py: do not edit between the markers.
                    // story-fx:start
                    foreach (var d in GabrielFx.Defs) if (!map.ContainsKey(d.Id)) map[d.Id] = d;   // Gabriel (StoryFxGabriel.cs)
                    foreach (var d in EstherFx.Defs) if (!map.ContainsKey(d.Id)) map[d.Id] = d;   // Esther (pack #2, StoryFxEsther.cs)
                    foreach (var d in RuthFx.Defs) if (!map.ContainsKey(d.Id)) map[d.Id] = d;   // Ruth (pack #3, StoryFxRuth.cs)
                    foreach (var d in DanielFx.Defs) if (!map.ContainsKey(d.Id)) map[d.Id] = d;   // Daniel (pack #4, StoryFxDaniel.cs)
                    foreach (var d in ExodusFx.Defs) if (!map.ContainsKey(d.Id)) map[d.Id] = d;   // Exodus (StoryFxExodus.cs)
                    foreach (var d in ProdigalFx.Defs) if (!map.ContainsKey(d.Id)) map[d.Id] = d;   // Prodigal (pack #6, StoryFxProdigal.cs)
                    foreach (var d in JonahFx.Defs) if (!map.ContainsKey(d.Id)) map[d.Id] = d;   // Jonah (StoryFxJonah.cs)
                    foreach (var d in new FxDef[] { new StoryFxAlias("plant_grow", "sparkle") }) if (!map.ContainsKey(d.Id)) map[d.Id] = d;   // jonah: aliases
                    foreach (var d in JosephFx.Defs) if (!map.ContainsKey(d.Id)) map[d.Id] = d;   // Joseph (StoryFxJoseph.cs)
                    foreach (var d in MiraclesFx.Defs) if (!map.ContainsKey(d.Id)) map[d.Id] = d;   // Real Miracles (StoryFxMiracles.cs)
                    foreach (var d in new FxDef[] { new StoryFxAlias("wave_splash", "splash") }) if (!map.ContainsKey(d.Id)) map[d.Id] = d;   // miracles: aliases
                    foreach (var d in LastSupperFx.Defs) if (!map.ContainsKey(d.Id)) map[d.Id] = d;   // The King Who Serves (StoryFxLastSupper.cs: palm_toss, doves_fly, water_pour; CONTRACT §8)
                    foreach (var d in RisenFx.Defs) if (!map.ContainsKey(d.Id)) map[d.Id] = d;   // He Is Risen! (StoryFxRisen.cs: tomb_glow, butterflies; CONTRACT §8)
                    foreach (var d in SaulFx.Defs) if (!map.ContainsKey(d.Id)) map[d.Id] = d;   // Saul Sees the Light! (StoryFxSaul.cs: road_light, scales_fall; CONTRACT §8)
                    foreach (var d in new FxDef[] { new StoryFxAlias("fish_splash", "splash"), new StoryFxAlias("beach_fire", "brazier_fire") }) if (!map.ContainsKey(d.Id)) map[d.Id] = d;   // peter: aliases
                    foreach (var d in new FxDef[] { new StoryFxAlias("lord_descends", "descend_light"), new StoryFxAlias("words_mixed", "dizzy_stars"), new StoryFxAlias("kiln_fire", "brazier_fire"), new StoryFxAlias("tar_bubbles", "bubbles") }) if (!map.ContainsKey(d.Id)) map[d.Id] = d;   // babel: aliases
                    foreach (var d in ElijahFx.Defs) if (!map.ContainsKey(d.Id)) map[d.Id] = d;   // Elijah (StoryFxElijah.cs: altar_fire, steam_puff; CONTRACT §8)
                    foreach (var d in new FxDef[] { new StoryFxAlias("fire_from_heaven", "descend_light"), new StoryFxAlias("altar_flash", "hit_flash") }) if (!map.ContainsKey(d.Id)) map[d.Id] = d;   // elijah: aliases
                    // story-fx:end
                }
                return map;
            }
        }

        public static FxDef Get(string id) => id != null && All.TryGetValue(id, out var d) ? d : null;
    }

    /// <summary>Soft-cartoon palette of the 2026-12-05 redesign (design sheet 特效设计-12种, sRGB).</summary>
    static class Toon
    {
        public static readonly Color Cream = new Color(0.99f, 0.92f, 0.76f), Sand = new Color(0.86f, 0.75f, 0.57f),
            SandDeep = new Color(0.70f, 0.56f, 0.38f), Pebble = new Color(0.60f, 0.44f, 0.30f),
            Turq = new Color(0.24f, 0.80f, 0.86f), TurqDeep = new Color(0.10f, 0.60f, 0.74f),
            Gold = new Color(1.00f, 0.74f, 0.20f), WarmWhite = new Color(1.00f, 0.97f, 0.86f), Sun = new Color(1.00f, 0.88f, 0.45f);
        public static readonly Color[] Confetti =
        {
            new Color(0.96f, 0.45f, 0.62f), new Color(0.22f, 0.76f, 0.72f), new Color(1.00f, 0.83f, 0.26f),
            new Color(0.55f, 0.82f, 0.32f), new Color(0.62f, 0.46f, 0.92f), new Color(0.32f, 0.62f, 0.96f),
            new Color(1.00f, 0.60f, 0.32f),
        };

        /// <summary>Rotation that points a camera-facing sprite's +y (a drop's tip) against its velocity.</summary>
        public static float Trailing(FxCtx c, Vector3 v)
        {
            float vx = Vector3.Dot(v, c.camRight), vy = Vector3.Dot(v, c.camUp);
            return vx * vx + vy * vy < 1e-8f ? 0f : Mathf.Atan2(vx, -vy);
        }

        /// <summary>Soft pebbles that hop once and settle (ground shake, giant's fall).</summary>
        public static void Pebbles(FxCtx c, FxBatch b, Vector3 g, int n, float spread, float size, float fade, int salt)
        {
            for (int i = 0; i < n; i++)
            {
                float t = c.t - 0.03f * FxRand.H(c.seed, i, salt);
                if (t <= 0) continue;
                float ang = Tau * (i + FxRand.H(c.seed, i, salt + 1)) / n;
                Vector3 p0 = g + Flat(ang, spread * Mathf.Lerp(0.2f, 0.6f, FxRand.H(c.seed, i, salt + 2)));
                float vh = Mathf.Lerp(0.10f, 0.22f, FxRand.H(c.seed, i, salt + 3)) * spread / 0.25f;
                float vy = Mathf.Lerp(0.35f, 0.6f, FxRand.H(c.seed, i, salt + 4));
                const float grav = 3.0f;
                float tLand = 2 * vy / grav, y, hd;
                if (t < tLand) { y = vy * t - 0.5f * grav * t * t; hd = vh * t; }
                else
                {
                    float t2 = t - tLand, vy2 = vy * 0.35f, tLand2 = 2 * vy2 / grav;
                    y = t2 < tLand2 ? vy2 * t2 - 0.5f * grav * t2 * t2 : 0f;
                    hd = vh * tLand + vh * 0.5f * Mathf.Min(t2, tLand2);
                }
                float sz = size * Mathf.Lerp(0.7f, 1.3f, FxRand.H(c.seed, i, salt + 5));
                Color col = Color.Lerp(Pebble, SandDeep, FxRand.H(c.seed, i, salt + 6));
                b.Sprite(p0 + Flat(ang, hd) + Vector3.up * (y + sz * 0.4f), sz, sz * 0.8f, A(col, fade), DGFxPaint.PebbleSoft,
                         ang + t * 5f, false, FxFace.Camera);
            }
        }
    }

    // ------------------------------------------------------------------ S01: Goliath's footsteps (DUST PUFF)
    public sealed class DustPuff : FxDef
    {
        public override string Id => "dust_puff";
        public override float DefaultDur => 0.6f;
        public override bool Follow => false;            // dust stays where the foot landed
        public override float ShakeAmp => 0.004f;
        public override float ShakeDur => 0.25f;

        public override void Emit(FxCtx c, FxBatch b)
        {
            Vector3 g = FxCtx.Ground(c.start, 0.004f);
            // soft cream clouds that roll out low along the ground, small ones first, big ones last
            const int n = 7;
            for (int i = 0; i < n; i++)
            {
                float delay = 0.07f * FxRand.H(c.seed, i, 0);
                float life = c.dur * Mathf.Lerp(0.8f, 1f, FxRand.H(c.seed, i, 1)) - delay;
                float a = (c.t - delay) / Mathf.Max(0.05f, life);
                if (a <= 0 || a >= 1) continue;
                float e = OutCubic(a);
                float ang = Tau * (i + 0.35f * FxRand.H(c.seed, i, 2)) / n;
                float size = Mathf.Lerp(0.04f, 0.11f, e) * Mathf.Lerp(0.75f, 1.25f, FxRand.H(c.seed, i, 3));
                Vector3 p = g + Flat(ang, 0.015f + Mathf.Lerp(0.05f, 0.10f, FxRand.H(c.seed, i, 4)) * e)
                              + Vector3.up * (size * 0.38f + 0.02f * e * FxRand.H(c.seed, i, 5));
                Color col = Color.Lerp(Toon.Cream, Toon.Sand, 0.35f * FxRand.H(c.seed, i, 6));
                b.Sprite(p, size, A(col, 0.95f * (1 - Smooth(0.55f, 1f, a)) * Sat(a * 10)), DGFxPaint.Cloud,
                         0.25f * FxRand.Signed(c.seed, i, 7));
            }
            // a few grains of sand kicked up
            for (int i = 0; i < 6; i++)
            {
                float ang = Tau * (i + FxRand.H(c.seed, i, 8)) / 6f;
                Vector3 v0 = Flat(ang, Mathf.Lerp(0.12f, 0.2f, FxRand.H(c.seed, i, 9))) + Vector3.up * Mathf.Lerp(0.25f, 0.4f, FxRand.H(c.seed, i, 10));
                Vector3 p = Ballistic(g, v0, 1.8f, 0f, c.t);
                if (p.y < 0.004f) continue;
                b.Sprite(p, 0.009f, A(Toon.SandDeep, 1 - c.N), DGFxPaint.PebbleSoft, i);
            }
        }
    }

    // ------------------------------------------------------------------ S01 / S08 / S10: GROUND SHAKE (added 2026-12-05)
    /// <summary>Dust swirl rings, a shock ring and bouncing pebbles where Goliath's foot (or body) hits the ground.
    /// The timeline duration sizes it: 0.8 s = a step, 1.6 s = the giant landing (twice as wide, more pebbles).</summary>
    public sealed class GroundShake : FxDef
    {
        public override string Id => "ground_shake";
        public override float DefaultDur => 0.8f;
        public override bool Follow => false;
        public override float ShakeAmp => 0.006f;
        public override float ShakeDur => 0.3f;

        public override void Emit(FxCtx c, FxBatch b)
        {
            float s = Mathf.Clamp(c.dur / 0.8f, 1f, 2.2f);
            Vector3 g = FxCtx.Ground(c.start, 0.0035f);
            float k = c.N;
            // pressed-down sand under the foot
            b.Sprite(g, 0.09f * s, A(Toon.SandDeep, 0.35f * (1 - Smooth(0.5f, 1f, k))), DGFxPaint.SoftDot, 0, false, FxFace.Ground);
            // two swirl rings turning outward
            b.Sprite(g + Vector3.up * 0.001f, (0.08f + 0.20f * OutCubic(k)) * s, A(Toon.Sand, 0.9f * (1 - Smooth(0.45f, 1f, k))),
                     DGFxPaint.Swirl, 0.6f + 1.2f * k, false, FxFace.Ground);
            b.Sprite(g + Vector3.up * 0.0015f, (0.05f + 0.30f * OutCubic(k * 1.1f)) * s, A(Toon.SandDeep, 0.6f * (1 - k)),
                     DGFxPaint.Swirl, 2.4f - 0.9f * k, false, FxFace.Ground);
            // the shock ring
            float rk = Sat(k * 1.6f);
            b.Sprite(g + Vector3.up * 0.002f, (0.06f + 0.34f * OutCubic(rk)) * s, A(Toon.Cream, 0.8f * (1 - rk)), DGFxPaint.SoftRing, 0, false, FxFace.Ground);
            // little dust clouds on the ring
            int nc = s > 1.5f ? 8 : 4;
            for (int i = 0; i < nc; i++)
            {
                float ang = Tau * (i + 0.5f * FxRand.H(c.seed, i, 20)) / nc;
                float e = OutCubic(k);
                float size = (0.025f + 0.035f * e) * Mathf.Sqrt(s);
                Vector3 p = g + Flat(ang, (0.04f + 0.11f * e) * s) + Vector3.up * size * 0.4f;
                b.Sprite(p, size, A(Toon.Cream, 0.85f * (1 - Smooth(0.5f, 1f, k)) * Sat(k * 12)), DGFxPaint.Cloud, 0.3f * FxRand.Signed(c.seed, i, 21));
            }
            Toon.Pebbles(c, b, g, s > 1.5f ? 12 : 7, 0.12f * s, 0.016f * Mathf.Sqrt(s), 1 - Smooth(0.75f, 1f, k), 30);
        }
    }

    // ------------------------------------------------------------------ S05: David remembers the lion and the bear (MEMORY BUBBLE)
    public sealed class MemoryLionBear : FxDef
    {
        public override string Id => "memory_lion_bear";
        public override float DefaultDur => 3.8f;

        // the lion_roar / bear_growl sfx come 0.2 s and 1.6 s after the effect starts
        const float LionAt = 0.2f, BearAt = 1.6f;

        public override void Emit(FxCtx c, FxBatch b)
        {
            float t = c.t;
            float outK = 1 - InCubic((t - (c.dur - 0.45f)) / 0.45f);   // shrink away over the last 0.45 s
            if (outK <= 0) return;
            Vector3 head = c.anchor;
            // beside his head on the screen-left, a little above it (S05): a close shot keeps it in frame and the
            // face stays clear (bubble bottom ~0.015 above the head bone, inner edge ~0.04 from his hair)
            Vector3 centre = head + Vector3.up * 0.09f - c.camRight * 0.19f;
            Vector3 toCam = (c.camPos - centre).normalized;

            // three glossy gold bubbles leading up from his head
            for (int i = 0; i < 3; i++)
            {
                float pop = OutBack((t - 0.04f - 0.07f * i) / 0.18f) * outK;
                Vector3 p = Vector3.Lerp(head + Vector3.up * 0.05f - c.camRight * 0.035f, centre - Vector3.up * 0.04f + c.camRight * 0.12f, (i + 0.5f) / 3f);
                p += c.camUp * (0.003f * Mathf.Sin(t * 3f + i));
                b.Sprite(p, (0.018f + 0.01f * i) * pop, Color.white, DGFxPaint.GoldBall);
            }
            float bp = OutBack((t - 0.18f) / 0.3f) * outK;
            // the bear arrives with a little happy bounce of the whole bubble
            float bump = 1f + 0.05f * Mathf.Sin(Mathf.Clamp01((t - BearAt) / 0.35f) * Mathf.PI);
            float w = 0.30f * bp * bump, h = 0.15f * bp * bump;
            b.Sprite(centre - toCam * 0.004f, w * 1.25f, h * 1.45f, A(Toon.Sun, 0.35f * bp), DGFxPaint.SoftDot, 0, true, FxFace.Camera);   // warm glow
            b.Sprite(centre, w, h, Color.white, DGFxPaint.BubbleGold, 0, false, FxFace.Camera);
            if (DGFxPaint.HasPicture)
            {   // the sepia memory (S05 storyboard picture) develops when the lion roars
                float dev = Smooth(LionAt - 0.05f, LionAt + 0.5f, t);
                b.Sprite(centre + toCam * 0.002f, w, h, A(Color.white, dev), DGFxPaint.MemoryPic, 0, false, FxFace.Camera);
            }
            else
            {   // fallback without the picture: the drawn friendly lion and bear faces
                Animal(b, c, centre - c.camRight * 0.075f + toCam * 0.002f, t - LionAt, outK, DGFxPaint.Lion);
                Animal(b, c, centre + c.camRight * 0.075f + toCam * 0.002f, t - BearAt, outK, DGFxPaint.Bear);
            }
            // twinkles along the gold rim
            for (int i = 0; i < 6; i++)
            {
                float ang = Tau * (i + 0.3f * FxRand.H(c.seed, i, 0)) / 6f + 0.2f;
                float tw = Mathf.Sin(t * 4f + i * 1.7f); if (tw <= 0) continue;
                Vector3 p = centre + toCam * 0.004f + c.camRight * (Mathf.Cos(ang) * w * 0.47f) + c.camUp * (Mathf.Sin(ang) * h * 0.44f);
                b.Sprite(p, 0.03f * tw * bp, A(Toon.WarmWhite, tw), DGFxPaint.Sparkle, 0, true);
            }
        }

        static void Animal(FxBatch b, FxCtx c, Vector3 p, float t, float outK, int cell)
        {
            if (t <= 0) return;
            float pop = OutBack(t / 0.25f) * outK;
            float wig = 0.18f * Mathf.Sin(t * 26f) * (1 - Sat(t / 0.6f));
            float bounce = 0.006f * Mathf.Sin(t * 13f) * (1 - Sat(t / 0.6f));
            b.Sprite(p + c.camUp * bounce, 0.095f * pop, Color.white, cell, wig);
        }
    }

    // ------------------------------------------------------------------ S06: five smooth stones from the brook (WATER RIPPLE)
    public sealed class BrookRipple : FxDef
    {
        public override string Id => "brook_ripple";
        public override float DefaultDur => 2.4f;
        public override bool Follow => false;

        // ring starts relative to Play: splash at 0, then the five stone_clack sfx (+0.6 .. +2.2) minus a lead
        static readonly float[] Rings = { 0f, 0.55f, 0.95f, 1.35f, 1.75f };

        public override void Emit(FxCtx c, FxBatch b)
        {
            Vector3 g = FxCtx.Ground(c.start, 0.003f) + c.ToCamFlat(c.start) * 0.01f;
            float env = Env(c.t, c.dur, 0.25f, 0.5f);
            // a turquoise pool so the rings read as water on any ground
            b.Sprite(g, 0.30f, 0.22f, A(Toon.Turq, 0.55f * env), DGFxPaint.SoftDot, 0.3f, false, FxFace.Ground);
            for (int i = 0; i < Rings.Length; i++)
            {
                float a = (c.t - Rings[i]) / 1.0f;
                if (a <= 0 || a >= 1) continue;
                Vector3 p = g + new Vector3(FxRand.Signed(c.seed, i, 0), 0, FxRand.Signed(c.seed, i, 1)) * 0.012f;
                float size = 0.03f + 0.22f * OutCubic(a);
                b.Sprite(p + Vector3.up * 0.001f, size, A(Toon.Turq, 0.95f * (1 - a) * env), DGFxPaint.SoftRing, i * 1.3f, false, FxFace.Ground);
                b.Sprite(p + Vector3.up * 0.0015f, size * 0.86f, A(Color.white, 0.85f * (1 - a) * env), DGFxPaint.SoftRing, i * 1.3f, false, FxFace.Ground);
                // a small crown of drops each time a stone comes out
                for (int j = 0; j < 3; j++)
                {
                    float tj = c.t - Rings[i];
                    if (tj >= 0.45f) break;
                    float ang = Tau * (j + FxRand.H(c.seed, i * 7 + j, 3)) / 3f;
                    Vector3 v0 = Flat(ang, 0.05f) + Vector3.up * Mathf.Lerp(0.22f, 0.3f, FxRand.H(c.seed, i * 7 + j, 4));
                    Vector3 q = Ballistic(p, v0, 1.6f, 0f, tj);
                    if (q.y < 0.003f) continue;
                    Vector3 v = v0 + Vector3.down * (1.6f * tj);
                    b.Sprite(q, 0.012f, 0.016f, A(Color.white, env), DGFxPaint.Drop, Toon.Trailing(c, v), false, FxFace.Camera);
                }
            }
            // the first splash: a central spout and droplets flying out
            for (int i = 0; i < 10; i++)
            {
                float a = c.t / 0.6f;
                if (a >= 1) break;
                float ang = Tau * (i + FxRand.H(c.seed, i, 2)) / 10f;
                Vector3 v0 = Flat(ang, Mathf.Lerp(0.07f, 0.15f, FxRand.H(c.seed, i, 3))) + Vector3.up * Mathf.Lerp(0.28f, 0.42f, FxRand.H(c.seed, i, 4));
                Vector3 p = Ballistic(g, v0, 1.6f, 0f, c.t);
                if (p.y < 0.003f) continue;
                Vector3 v = v0 + Vector3.down * (1.6f * c.t);
                float sz = Mathf.Lerp(0.014f, 0.022f, FxRand.H(c.seed, i, 5));
                b.Sprite(p, sz * 0.8f, sz, Color.white, DGFxPaint.Drop, Toon.Trailing(c, v), false, FxFace.Camera);
            }
        }
    }

    // ------------------------------------------------------------------ WATERFALL FOAM (added 2026-12-05; placed at a transform)
    /// <summary>White chunky foam, spray drops, mist and pool rings at the foot of a waterfall. Loops seamlessly for any
    /// duration, so a scene can run it for the whole shot: DGFx.Play("waterfall_foam", waterfallFootMarker, seconds).
    /// The marker sits where the falling water meets the pool; scale the marker to scale the foam (1 = 0.3 art wide).</summary>
    public sealed class WaterfallFoam : FxDef
    {
        public override string Id => "waterfall_foam";
        public override float DefaultDur => 8f;

        public override void Emit(FxCtx c, FxBatch b)
        {
            float sc = c.scale;
            float env = Env(c.t, c.dur, 0.5f, 0.6f);
            Vector3 g = FxCtx.Ground(c.anchor, c.anchor.y + 0.003f);
            // pool and rings spreading from the foam
            b.Sprite(g, 0.40f * sc, 0.26f * sc, A(Toon.Turq, 0.55f * env), DGFxPaint.SoftDot, 0, false, FxFace.Ground);
            for (int i = 0; i < 3; i++)
            {
                float ph = Frac(c.t / 1.8f + i / 3f);
                b.Sprite(g + Vector3.up * 0.001f, (0.10f + 0.26f * ph) * sc, A(Color.white, 0.6f * (1 - ph) * env), DGFxPaint.SoftRing, i, false, FxFace.Ground);
            }
            // mist behind the foam
            for (int i = 0; i < 4; i++)
            {
                float ph = Frac(c.t / 2.2f + i / 4f);
                Vector3 p = g + Flat(Tau * i / 4f + 0.5f, 0.05f * sc) + Vector3.up * (0.04f + 0.12f * ph) * sc;
                b.Sprite(p, (0.14f + 0.08f * ph) * sc, A(Color.white, 0.3f * Mathf.Sin(Mathf.PI * ph) * env), DGFxPaint.SoftDot);
            }
            // chunky churning foam
            const int nf = 11;
            for (int i = 0; i < nf; i++)
            {
                float ang = Tau * (i + 0.4f * FxRand.H(c.seed, i, 0)) / nf;
                float rad = Mathf.Lerp(0.02f, 0.11f, FxRand.H(c.seed, i, 1)) * sc;
                float wob = Mathf.Sin(c.t * Mathf.Lerp(3f, 5f, FxRand.H(c.seed, i, 2)) + i * 1.9f);
                float size = Mathf.Lerp(0.06f, 0.10f, FxRand.H(c.seed, i, 3)) * sc * (0.9f + 0.1f * wob);
                Vector3 p = g + Flat(ang, rad) * 1.4f + Vector3.up * (size * 0.35f + 0.008f * sc * wob);
                b.Sprite(p, size, A(Color.white, env), DGFxPaint.Foam, 0.15f * wob);
            }
            // spray drops arcing out
            const int nd = 14;
            for (int i = 0; i < nd; i++)
            {
                const float life = 0.75f;
                float ph = Frac(c.t / life + i / (float)nd + 0.13f * FxRand.H(c.seed, i, 4));
                float tt = ph * life;
                float ang = Tau * FxRand.H(c.seed, i, 5);
                Vector3 v0 = (Flat(ang, Mathf.Lerp(0.10f, 0.20f, FxRand.H(c.seed, i, 6))) + Vector3.up * Mathf.Lerp(0.30f, 0.45f, FxRand.H(c.seed, i, 7))) * sc;
                Vector3 p = Ballistic(g + Vector3.up * 0.05f * sc, v0, 1.6f * sc, 0f, tt);
                Vector3 v = v0 + Vector3.down * (1.6f * sc * tt);
                float sz = 0.018f * sc;
                b.Sprite(p, sz * 0.8f, sz, A(Color.white, (1 - ph * ph) * env), DGFxPaint.Drop, Toon.Trailing(c, v), false, FxFace.Camera);
            }
        }

        static float Frac(float x) => x - Mathf.Floor(x);
    }

    // ------------------------------------------------------------------ S07: "in the name of the LORD" (FAITH GLOW)
    public sealed class FaithGlow : FxDef
    {
        public override string Id => "faith_glow";
        public override float DefaultDur => 5.6f;

        public override void Emit(FxCtx c, FxBatch b)
        {
            float env = Env(c.t, c.dur, 0.8f, 1.0f);
            float breathe = 0.85f + 0.15f * Mathf.Sin(c.t * Tau * 0.7f);
            Vector3 chest = c.anchor;
            Vector3 g = FxCtx.Ground(chest, 0.004f);
            Vector3 toCam = c.ToCamFlat(chest);
            // warm pool and two light rings at his feet
            b.Sprite(g, 0.30f, A(Toon.Gold, 0.65f * env * breathe), DGFxPaint.SoftDot, 0, false, FxFace.Ground);
            b.Sprite(g + Vector3.up * 0.001f, 0.21f * (0.97f + 0.03f * breathe), A(Toon.Gold, 0.9f * env), DGFxPaint.SoftRing, 0, false, FxFace.Ground);
            b.Sprite(g + Vector3.up * 0.0015f, 0.21f * (0.97f + 0.03f * breathe), A(Toon.WarmWhite, 0.55f * env), DGFxPaint.SoftRing, 0, true, FxFace.Ground);
            float ph = c.t / 1.6f - Mathf.Floor(c.t / 1.6f);
            b.Sprite(g + Vector3.up * 0.002f, 0.10f + 0.20f * ph, A(Toon.Sun, 0.7f * (1 - ph) * env), DGFxPaint.SoftRing, 0, false, FxFace.Ground);
            // soft sun glow BEHIND him (pushed away from the camera; the depth test hides it where his body is)
            Vector3 away = (chest - c.camPos).normalized;
            b.Sprite(chest + away * 0.07f + Vector3.up * 0.02f, 0.40f, A(Toon.Sun, 0.40f * env * breathe), DGFxPaint.SoftDot, 0, false);
            b.Sprite(chest + away * 0.07f + Vector3.up * 0.02f, 0.30f, A(Toon.WarmWhite, 0.30f * env * breathe), DGFxPaint.SoftDot, 0, true);
            // the aura: soft light columns rising from the ground around him. Columns on the camera side stop
            // below his chest, so the light never covers his face.
            const int nb = 10;
            for (int i = 0; i < nb; i++)
            {
                float ang = Tau * (i + 0.3f * FxRand.H(c.seed, i, 10)) / nb + 0.15f * Mathf.Sin(c.t * 0.5f);
                Vector3 dir = Flat(ang, 1f);
                float front = Vector3.Dot(dir, toCam);
                float rad = Mathf.Lerp(0.07f, 0.10f, FxRand.H(c.seed, i, 11));
                float top = front > 0.3f ? 0.12f : Mathf.Lerp(0.30f, 0.44f, FxRand.H(c.seed, i, 12));
                float pulse = 0.6f + 0.4f * Mathf.Sin(c.t * Mathf.Lerp(2f, 3.2f, FxRand.H(c.seed, i, 13)) + i);
                float al = env * pulse * (front > 0.3f ? 0.55f : 1f);
                Vector3 bot = g + dir * rad;
                var r = b.Ribbon(DGFxPaint.Beam, false);
                r.Add(bot + Vector3.up * top, 0.055f, A(Toon.Gold, 0f));
                r.Add(bot + Vector3.up * (top * 0.55f), 0.06f, A(Toon.Gold, 0.6f * al));
                r.Add(bot, 0.065f, A(Toon.Gold, 0.75f * al));
                var w = b.Ribbon(DGFxPaint.Beam, true);
                w.Add(bot + Vector3.up * top, 0.03f, A(Toon.WarmWhite, 0f));
                w.Add(bot + Vector3.up * (top * 0.5f), 0.03f, A(Toon.WarmWhite, 0.35f * al));
                w.Add(bot, 0.035f, A(Toon.WarmWhite, 0.45f * al));
            }
            // floating motes rising around him, kept off his face
            const int n = 18;
            for (int i = 0; i < n; i++)
            {
                float period = Mathf.Lerp(1.4f, 2.0f, FxRand.H(c.seed, i, 0));
                float p = c.t / period + FxRand.H(c.seed, i, 1);
                float a = p - Mathf.Floor(p);
                float ang = Tau * (i + 0.5f * FxRand.H(c.seed, i, 2)) / n + 0.4f * a;
                float rad = Mathf.Lerp(0.08f, 0.13f, FxRand.H(c.seed, i, 3));
                Vector3 offset = Flat(ang, rad);
                float y = Mathf.Lerp(0.01f, 0.40f, a);
                float front = Vector3.Dot(offset / rad, toCam);
                float faceGuard = (y > 0.15f && front > 0.45f) ? 0.1f : 1f;
                float al = Mathf.Sin(Mathf.PI * a) * env * faceGuard;
                Vector3 pos = g + offset + Vector3.up * y;
                b.Sprite(pos, 0.026f, A(Toon.Gold, 0.8f * al), DGFxPaint.SoftDot, 0, false);
                b.Sprite(pos, 0.022f * Mathf.Sin(Mathf.PI * a) + 0.006f, A(Toon.WarmWhite, al), DGFxPaint.Sparkle, a * 2f, true);
            }
        }
    }

    // ------------------------------------------------------------------ S08: the sling spins (SLING TRAIL)
    public sealed class SlingTrail : FxDef
    {
        public override string Id => "sling_trail";
        public override float DefaultDur => 2.4f;

        public override void Emit(FxCtx c, FxBatch b)
        {
            float env = Env(c.t, c.dur, 0.15f, 0.3f);
            const float span = 0.42f;                   // ~ 300 degrees of the 0.5 s windup loop: a glowing ring
            const int pts = 28;
            var glow = b.Ribbon(DGFxPaint.Beam, false);
            var core = b.Ribbon(DGFxPaint.Beam, false);
            var light = b.Ribbon(DGFxPaint.Beam, true);
            for (int k = 0; k < pts; k++)
            {
                float f = k / (float)(pts - 1);            // 0 = pouch now, 1 = oldest
                float ts = c.t - f * span;
                if (ts < 0 && k > 0) break;
                Vector3 p = c.track.Sample(ts);
                float fade = env * Mathf.Pow(1 - f, 1.3f);
                glow.Add(p, Mathf.Lerp(0.06f, 0.025f, f), A(Toon.Gold, 0.75f * fade));
                core.Add(p, Mathf.Lerp(0.016f, 0.005f, f), A(Toon.WarmWhite, 0.95f * fade));
                light.Add(p, Mathf.Lerp(0.03f, 0.01f, f), A(Toon.WarmWhite, 0.6f * fade));
            }
            // little sparkles dropped along the circle
            for (int j = 0; j < 60; j++)
            {
                float born = j * 0.04f;
                float age = c.t - born;
                if (born > c.t) break;
                if (age >= 0.4f) continue;
                float a = age / 0.4f;
                Vector3 p = c.track.Sample(born) + Vector3.down * (0.025f * a * a);
                b.Sprite(p, 0.02f * (1 - a), A(j % 2 == 0 ? Toon.WarmWhite : Toon.Sun, env * (1 - a)), DGFxPaint.Sparkle, j, true);
            }
        }
    }

    // ------------------------------------------------------------------ S09: the stone flies (STONE STREAK)
    public sealed class StoneTrail : FxDef
    {
        public override string Id => "stone_trail";
        public override float DefaultDur => 0.5f;

        public override void Emit(FxCtx c, FxBatch b)
        {
            float env = Env(c.t, c.dur, 0.03f, 0.12f);
            const float span = 0.2f;
            const int pts = 16;
            var tail = b.Ribbon(DGFxPaint.Beam, false);
            var core = b.Ribbon(DGFxPaint.Beam, false);
            var light = b.Ribbon(DGFxPaint.Beam, true);
            for (int k = 0; k < pts; k++)
            {
                float f = k / (float)(pts - 1);
                float ts = c.t - f * span;
                if (ts < 0 && k > 0) break;
                Vector3 p = c.track.Sample(ts);
                float fade = env * (1 - f);
                tail.Add(p, Mathf.Lerp(0.06f, 0.006f, f), A(Toon.Gold, 0.65f * fade));
                core.Add(p, Mathf.Lerp(0.02f, 0.002f, f), A(Toon.WarmWhite, 0.95f * fade));
                light.Add(p, Mathf.Lerp(0.035f, 0.004f, f), A(Toon.WarmWhite, 0.7f * fade));
            }
            // comet head glow around the stone
            float fl = 0.9f + 0.1f * Mathf.Sin(c.t * 40f);
            b.Sprite(c.anchor, 0.09f * fl, A(Toon.Sun, 0.55f * env), DGFxPaint.SoftDot, 0, false);
            b.Sprite(c.anchor, 0.07f * fl, A(Toon.WarmWhite, 0.8f * env), DGFxPaint.SoftDot, 0, true);
            // sparkles shed behind it
            for (int j = 0; j < 24; j++)
            {
                float born = j * 0.022f;
                float age = c.t - born;
                if (born > c.t) break;
                if (age >= 0.3f) continue;
                float a = age / 0.3f;
                Vector3 p = c.track.Sample(born) + c.camUp * (0.02f * FxRand.Signed(c.seed, j, 0)) + Vector3.down * (0.02f * a);
                b.Sprite(p, 0.022f * (1 - a), A(j % 3 == 0 ? Toon.Sun : Toon.WarmWhite, env * (1 - a)), DGFxPaint.Sparkle, j, true);
            }
        }
    }

    // ------------------------------------------------------------------ S09: the stone hits the forehead (HIT FLASH)
    public sealed class HitFlash : FxDef
    {
        public override string Id => "hit_flash";
        public override float DefaultDur => 0.4f;
        public override float ShakeAmp => 0.012f;
        public override float ShakeDur => 0.35f;
        public override float Flash => 0.35f;   // one soft flash, not a strobe

        public override void Emit(FxCtx c, FxBatch b)
        {
            float k = c.N;
            Vector3 p = c.anchor + (c.camPos - c.anchor).normalized * 0.05f;   // in front of the forehead
            float fade = 1 - Smooth(0.5f, 1f, k);
            // white shock-wave ring
            float rk = OutCubic(Sat(k * 1.3f));
            b.Sprite(p, 0.08f + 0.40f * rk, A(Toon.WarmWhite, 0.9f * (1 - Sat(k * 1.3f))), DGFxPaint.SoftRing, 0, false);
            b.Sprite(p, 0.08f + 0.40f * rk, A(Color.white, 0.5f * (1 - Sat(k * 1.3f))), DGFxPaint.SoftRing, 0, true);
            // long white light needles
            for (int i = 0; i < 10; i++)
            {
                float ang = Tau * i / 10f + 0.15f;
                Vector3 dir = c.camRight * Mathf.Cos(ang) + c.camUp * Mathf.Sin(ang);
                float len = (i % 2 == 0 ? 0.20f : 0.13f) * OutCubic(Sat(k * 3f));
                float r0 = 0.04f + 0.06f * k;
                var l = b.Ribbon(DGFxPaint.Beam, true);
                l.Add(p + dir * r0, 0.02f, A(Color.white, fade));
                l.Add(p + dir * (r0 + len), 0.004f, A(Color.white, 0f));
                var la = b.Ribbon(DGFxPaint.Beam, false);
                la.Add(p + dir * r0, 0.014f, A(Toon.WarmWhite, 0.8f * fade));
                la.Add(p + dir * (r0 + len), 0.003f, A(Toon.WarmWhite, 0f));
            }
            // the big cartoon starburst pops with overshoot
            float s = 0.22f * OutBack(c.t / 0.1f) * (1 - 0.15f * k);
            b.Sprite(p, s, A(Color.white, fade), DGFxPaint.Burst, 0.2f - 0.4f * k);
            b.Sprite(p, 0.16f * (1 - 0.5f * k), A(Color.white, 0.9f * (1 - k)), DGFxPaint.SoftDot, 0, true);   // hot core
            // sparks flying out
            for (int i = 0; i < 8; i++)
            {
                float ang = Tau * (i + FxRand.H(c.seed, i, 0)) / 8f;
                Vector3 dir = c.camRight * Mathf.Cos(ang) + c.camUp * Mathf.Sin(ang);
                float d = 0.05f + Mathf.Lerp(0.14f, 0.22f, FxRand.H(c.seed, i, 1)) * OutCubic(k);
                b.Sprite(p + dir * d, 0.035f * (1 - k), A(i % 2 == 0 ? Toon.Sun : Toon.WarmWhite, 1 - k), DGFxPaint.Sparkle, i, true);
            }
        }
    }

    // ------------------------------------------------------------------ S09 / S10: DIZZY STARS
    public sealed class DizzyStars : FxDef
    {
        public override string Id => "dizzy_stars";
        public override float DefaultDur => 1.0f;

        public override void Emit(FxCtx c, FxBatch b)
        {
            float pop = OutBack(c.t / 0.18f) * (1 - Smooth(c.dur - 0.3f, c.dur, c.t));
            if (pop <= 0) return;
            Vector3 centre = c.anchor + Vector3.up * 0.07f;
            const float R = 0.10f, rev = 1.0f;
            // 6 slots on the ring: 4 smiling stars and 2 little birds
            for (int i = 0; i < 6; i++)
            {
                float ang = Tau * i / 6f + c.t * Tau * rev;
                Vector3 p = centre + Flat(ang, R) + Vector3.up * (0.01f * Mathf.Sin(ang * 2f + c.t * 4f));
                // a short gold swoosh behind each one
                var sw = b.Ribbon(DGFxPaint.Beam, false);
                for (int k = 0; k < 6; k++)
                {
                    float a2 = ang - 0.09f * k;
                    sw.Add(centre + Flat(a2, R) + Vector3.up * (0.01f * Mathf.Sin(a2 * 2f + c.t * 4f)), 0.012f * (1 - k / 6f),
                           A(Toon.Sun, 0.7f * pop * (1 - k / 5f)));
                }
                if (i == 1 || i == 4)
                {   // bird: flaps, faces the way it flies on screen
                    Vector3 vel = Flat(ang + Mathf.PI * 0.5f, 1f);
                    float dir = Vector3.Dot(vel, c.camRight) >= 0 ? 1f : -1f;
                    int cell = ((int)(c.t * 10f) + i) % 2 == 0 ? DGFxPaint.Bird : DGFxPaint.BirdFlap;
                    b.Sprite(p, 0.06f * pop * dir, 0.06f * pop, Color.white, cell, 0, false, FxFace.Camera);
                }
                else
                    b.Sprite(p, 0.055f * pop, Color.white, DGFxPaint.StarToon, 0.3f * Mathf.Sin(c.t * 5f + i));
            }
        }
    }

    // ------------------------------------------------------------------ S10: the giant lands on the ground
    public sealed class DustBurst : FxDef
    {
        public override string Id => "dust_burst";
        public override float DefaultDur => 1.6f;
        public override bool Follow => false;
        public override float ShakeAmp => 0.03f;
        public override float ShakeDur => 0.9f;

        public override void Emit(FxCtx c, FxBatch b)
        {
            // Goliath falls toward +Z (STORYBOARD conventions), so his body lies from about hips-0.3 to hips+0.35 in Z.
            Vector3 g = FxCtx.Ground(c.start, 0.005f);
            float k = c.N;
            b.Sprite(g, 0.10f + 0.5f * OutCubic(k), A(Toon.Sand, 0.7f * (1 - k)), DGFxPaint.Swirl, 0.4f + k, false, FxFace.Ground);
            b.Sprite(g + new Vector3(0, 0.001f, 0.3f), 0.08f + 0.4f * OutCubic(k * 1.2f), A(Toon.Cream, 0.7f * (1 - k)), DGFxPaint.SoftRing, 1.7f, false, FxFace.Ground);

            const int n = 34;
            for (int i = 0; i < n; i++)
            {
                float delay = 0.25f * FxRand.H(c.seed, i, 0) * FxRand.H(c.seed, i, 9);
                float life = c.dur * Mathf.Lerp(0.6f, 1f, FxRand.H(c.seed, i, 1));
                float a = (c.t - delay) / life;
                if (a <= 0 || a >= 1) continue;
                float along = Mathf.Lerp(-0.3f, 0.35f, FxRand.H(c.seed, i, 2));
                float side = FxRand.Signed(c.seed, i, 3);
                Vector3 basePos = g + new Vector3(side * 0.06f, 0, along);
                Vector3 outDir = new Vector3(side, 0, 0.35f * FxRand.Signed(c.seed, i, 4)).normalized;
                float e = OutCubic(a);
                float size = Mathf.Lerp(0.05f, 0.13f, e) * Mathf.Lerp(0.75f, 1.25f, FxRand.H(c.seed, i, 7));
                Vector3 p = basePos + outDir * (Mathf.Lerp(0.08f, 0.2f, FxRand.H(c.seed, i, 5)) * e)
                          + Vector3.up * (size * 0.35f + 0.05f * e * FxRand.H(c.seed, i, 6));
                Color col = Color.Lerp(Toon.Cream, Toon.Sand, 0.4f * FxRand.H(c.seed, i, 8));
                b.Sprite(p, size, A(col, 0.95f * Mathf.Pow(1 - a, 1.3f) * Sat(a * 10)), DGFxPaint.Cloud, 0.3f * FxRand.Signed(c.seed, i, 10));
            }
            Toon.Pebbles(c, b, g + new Vector3(0, 0, 0.05f), 10, 0.3f, 0.018f, 1 - Smooth(0.7f, 1f, k), 40);
        }
    }

    // ------------------------------------------------------------------ S11: victory CONFETTI
    public sealed class Confetti : FxDef
    {
        public override string Id => "confetti";
        public override float DefaultDur => 3.0f;
        public override bool Follow => false;

        public override void Emit(FxCtx c, FxBatch b)
        {
            float fade = 1 - Smooth(c.dur - 0.6f, c.dur, c.t);
            Vector3 o = c.start;
            // 1) a small pop of paper from above his head
            for (int i = 0; i < 18; i++)
            {
                float t = c.t - 0.1f * FxRand.H(c.seed, i, 0);
                if (t <= 0) continue;
                Vector3 v0 = Flat(Tau * FxRand.H(c.seed, i, 1), Mathf.Lerp(0.1f, 0.4f, FxRand.H(c.seed, i, 2))) + Vector3.up * Mathf.Lerp(0.6f, 1.0f, FxRand.H(c.seed, i, 3));
                Piece(c, b, i, Ballistic(o + Vector3.up * 0.05f, v0, 0.9f, 3.2f, t), t, fade);
            }
            // 2) soft paper drifting down all around him
            for (int i = 18; i < 72; i++)
            {
                float t = c.t - 1.0f * FxRand.H(c.seed, i, 0);
                if (t <= 0) continue;
                Vector3 p0 = FxCtx.Ground(o, 0) + Flat(Tau * FxRand.H(c.seed, i, 1), Mathf.Lerp(0.04f, 0.38f, FxRand.H(c.seed, i, 2)))
                           + Vector3.up * Mathf.Lerp(0.40f, 0.70f, FxRand.H(c.seed, i, 3));
                float fall = Mathf.Lerp(0.17f, 0.27f, FxRand.H(c.seed, i, 4));
                Piece(c, b, i, p0 + Vector3.down * (fall * t), t, fade * Sat(t * 4));
            }
        }

        static void Piece(FxCtx c, FxBatch b, int i, Vector3 p, float t, float fade)
        {
            float ph = FxRand.H(c.seed, i, 5) * Tau;
            p += new Vector3(Mathf.Sin(t * 4.5f + ph), 0, Mathf.Cos(t * 3.7f + ph)) * 0.015f * Sat(t * 2);
            bool landed = p.y <= 0.004f;
            if (landed) p.y = 0.004f;
            float flip = landed ? 1f : 0.5f + 0.5f * Mathf.Abs(Mathf.Cos(t * 6f + ph));
            Color col = Toon.Confetti[i % Toon.Confetti.Length];
            bool curl = i % 3 == 0;
            float w = curl ? 0.034f : 0.032f, h = curl ? 0.034f : 0.019f;
            b.Sprite(p, w, h * flip, A(col, fade * Sat(t * 12)), curl ? DGFxPaint.PaperCurl : DGFxPaint.PaperRect,
                     landed ? ph : ph + t * 3f, false, landed ? FxFace.Ground : FxFace.Camera);
        }
    }

    // ------------------------------------------------------------------ S11: GOLDEN RAYS while David prays
    public sealed class GoldenRays : FxDef
    {
        public override string Id => "golden_rays";
        public override float DefaultDur => 4.0f;

        public override void Emit(FxCtx c, FxBatch b)
        {
            float env = Env(c.t, c.dur, 0.7f, 0.9f);
            Vector3 g = FxCtx.Ground(c.anchor, 0.005f);
            Vector3 toCam = c.ToCamFlat(g);
            Vector3 side = Vector3.Cross(Vector3.up, toCam).normalized;
            Vector3 sky = g + Vector3.up * 1.0f - toCam * 0.25f;   // light comes from above and slightly behind him
            // pool of light on the ground and a bright source at the top
            b.Sprite(g, 0.30f, A(Toon.Gold, 0.5f * env), DGFxPaint.SoftDot, 0, false, FxFace.Ground);
            b.Sprite(g + Vector3.up * 0.001f, 0.24f, A(Toon.Sun, 0.5f * env), DGFxPaint.SoftRing, 0, false, FxFace.Ground);
            b.Sprite(sky, 0.5f, A(Toon.WarmWhite, 0.55f * env), DGFxPaint.SoftDot, 0, true);

            const int n = 7;
            for (int i = 0; i < n; i++)
            {
                float f = (i - (n - 1) * 0.5f) / ((n - 1) * 0.5f);   // -1..1
                Vector3 top = sky + side * (0.10f * f);
                Vector3 bottom = g + side * (0.20f * f) + toCam * (0.03f * Mathf.Abs(f));
                float pulse = 0.65f + 0.35f * Mathf.Sin(Tau * (0.35f * c.t + 0.37f * i));
                float wTop = i % 2 == 0 ? 0.08f : 0.05f, wBot = i % 2 == 0 ? 0.17f : 0.11f;   // broad, widening toward the ground
                var r = b.Ribbon(DGFxPaint.Beam, false);
                r.Add(top, wTop, A(Toon.Sun, 0.0f));
                r.Add(Vector3.Lerp(top, bottom, 0.35f), Mathf.Lerp(wTop, wBot, 0.35f), A(Toon.Sun, 0.45f * env * pulse));
                r.Add(bottom, wBot, A(Toon.Gold, 0.5f * env * pulse));
                var l = b.Ribbon(DGFxPaint.Beam, true);
                l.Add(top, wTop * 0.6f, A(Toon.WarmWhite, 0.0f));
                l.Add(Vector3.Lerp(top, bottom, 0.4f), Mathf.Lerp(wTop, wBot, 0.4f) * 0.6f, A(Toon.WarmWhite, 0.3f * env * pulse));
                l.Add(bottom, wBot * 0.6f, A(Toon.WarmWhite, 0.25f * env * pulse));
            }
            // motes drifting down inside the rays
            for (int i = 0; i < 22; i++)
            {
                float period = Mathf.Lerp(2.0f, 3.0f, FxRand.H(c.seed, i, 0));
                float ph = c.t / period + FxRand.H(c.seed, i, 1);
                float a = ph - Mathf.Floor(ph);
                float f = FxRand.Signed(c.seed, i, 2);
                Vector3 top = sky + side * (0.10f * f), bottom = g + side * (0.20f * f);
                Vector3 p = Vector3.Lerp(top, bottom, Mathf.Lerp(0.3f, 1f, a)) + toCam * (0.04f * FxRand.Signed(c.seed, i, 3));
                float al = Mathf.Sin(Mathf.PI * a) * env;
                b.Sprite(p, 0.022f, A(Toon.Gold, 0.7f * al), DGFxPaint.SoftDot, 0, false);
                b.Sprite(p, 0.02f, A(Toon.WarmWhite, al), DGFxPaint.Sparkle, a * 3f, true);
            }
        }
    }
}
