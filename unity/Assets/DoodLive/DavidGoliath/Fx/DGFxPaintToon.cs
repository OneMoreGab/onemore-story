// Soft-cartoon cells of the effects atlas (2026-12-05 redesign, design sheet Hours 附件/onestoryalive-设计图/2026-12-05/
// 特效设计-12种.png). No crayon grain and no pencil outline: rounded shapes with soft shading, the look of the storyboard
// frames. Pure C# like DGFxPaint.cs. "Tintable" cells are painted white/grey so the vertex colour gives the hue; the
// others carry their own colours (vertex colour white).
using System;

namespace DoodLive.DavidGoliath
{
    public static partial class DGFxPaint
    {
        /// <summary>True once the runtime has composited the S05 memory picture into the MemoryPic cell.</summary>
        public static bool HasPicture;

        static float SMin(float a, float b, float k)
        {
            float h = Math.Max(k - Math.Abs(a - b), 0f) / k;
            return Math.Min(a, b) - h * h * k * 0.25f;
        }
        static float Clamp01(float v) => v < 0 ? 0 : v > 1 ? 1 : v;
        static float[] Mix(float[] a, float[] b, float t)
        {
            t = Clamp01(t);
            return new[] { a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t };
        }
        static float[] Grey(float v) => new[] { v, v, v };

        static readonly float[] GoldRim = Hex(0xFFC83D), GoldLight = Hex(0xFFE9A0), Cream = Hex(0xFFF6DF),
                                Turq = Hex(0x3CC8D8), TurqDeep = Hex(0x1593AE), TurqLight = Hex(0xA8EEF4),
                                StarYel = Hex(0xFFD43B), StarLight = Hex(0xFFF08A), StarEdge = Hex(0xF2A21C),
                                BirdBlue = Hex(0x3D8FE0), BirdDeep = Hex(0x2563B8), Belly = Hex(0xFFD36B),
                                Beak = Hex(0xF7922A), Dark = Hex(0x2B2118), Cheek = Hex(0xFF9AA8),
                                FoamShade = Hex(0xBFE2F2), HotWhite = Hex(0xFFFDF2), BurstOrange = Hex(0xFF9F1C);

        /// <summary>Puffy cloud (dust / foam): smooth union of round lobes with a flat-ish bottom.</summary>
        static float CloudSdf(float x, float y, out float lobeLight)
        {
            float[] cx = { -0.50f, 0.50f, -0.16f, 0.26f, 0.00f, -0.70f, 0.72f };
            float[] cy = { -0.22f, -0.24f, 0.18f, 0.12f, -0.30f, -0.38f, -0.40f };
            float[] cr = { 0.34f, 0.33f, 0.46f, 0.40f, 0.40f, 0.22f, 0.20f };
            float d = 9f; lobeLight = 0f;
            for (int k = 0; k < cx.Length; k++)
            {
                float dk = Circle(x, y, cx[k], cy[k], cr[k]);
                d = k == 0 ? dk : SMin(d, dk, 0.12f);
                // each lobe is lit from the top-left: brightness falls off from a point up-left of its centre
                float hl = 1f - Clamp01(Len(x - (cx[k] - 0.35f * cr[k]), y - (cy[k] + 0.45f * cr[k])) / (1.3f * cr[k]));
                if (dk < 0.02f) lobeLight = Math.Max(lobeLight, hl);
            }
            return Math.Max(d, -(y + 0.62f));   // cut the bottom flat
        }

        /// <summary>Memory thought cloud, cell space x in [-2, 2], y in [-1, 1].</summary>
        static float GoldBubbleSdf(float x, float y)
        {
            float d = EllipseSdf(x, y, 1.40f, 0.54f);
            const int lobes = 12;
            for (int k = 0; k < lobes; k++)
            {
                double a = k * Math.PI * 2 / lobes + 0.15;
                float lx = 1.36f * (float)Math.Cos(a), ly = 0.50f * (float)Math.Sin(a);
                d = SMin(d, Circle(x, y, lx, ly, k % 2 == 0 ? 0.36f : 0.31f), 0.08f);
            }
            return d;
        }

        static void PaintToon(float[] px, int i, int id, float x, float y, float aa, int gx, int gy)
        {
            float r = Len(x, y);
            switch (id)
            {
                case BubbleGold:
                {   // cream thought cloud with a glowing warm-gold rim and a soft outer glow (S05)
                    float d = GoldBubbleSdf(x, y);
                    if (d > 0) Over(px, i, GoldRim, 0.55f * (float)Math.Exp(-d / 0.06f) * Smooth(0.25f, 0.12f, d));
                    float inside = Fill(d, aa);
                    float rim = Smooth(-0.16f, -0.01f, d);
                    Over(px, i, Mix(Cream, GoldLight, rim * 0.6f), inside * 0.96f);
                    Over(px, i, GoldRim, inside * Smooth(-0.07f, -0.015f, d) * 0.9f);
                    Over(px, i, HotWhite, inside * Line(d + 0.035f, 0.012f, aa) * 0.8f);   // bright inner line
                    break;
                }
                case MemoryPic: break;   // filled at runtime from Resources/DGFx/memory_s05 (CompositePicture)
                case Cloud:
                {   // tintable soft cloud: white lit lobes, grey-ish underside, soft edge
                    float d = CloudSdf(x, y, out float hl);
                    float shade = 0.88f + 0.12f * hl - 0.07f * Smooth(-0.1f, -0.6f, y);
                    float a = Fill(d, aa * 2.5f);
                    Over(px, i, Grey(Clamp01(shade)), a);
                    Over(px, i, Grey(0.86f), a * Line(d + 0.02f, 0.02f, aa * 2) * 0.5f);   // faint edge so lobes read
                    break;
                }
                case Burst:
                {   // cartoon starburst: 12 sharp spikes, long and short, white-hot centre, orange tips, soft halo
                    double ang = Math.Atan2(y, x) + Math.PI;
                    const int N = 12;
                    double f = ang * N / (2 * Math.PI);
                    int idx = (int)Math.Floor(f + 0.5);
                    float tri = 1f - (float)Math.Abs(f - Math.Round(f)) * 2f;             // 1 at a spike, 0 between
                    float outer = idx % 2 == 0 ? 0.94f : 0.66f;
                    float rad = 0.38f + (outer - 0.38f) * (float)Math.Pow(tri, 1.8);
                    float d = r - rad;
                    Over(px, i, StarYel, 0.35f * (float)Math.Exp(-Math.Max(0, d) / 0.08f) * Smooth(0.99f, 0.85f, r));   // halo
                    float fill = Fill(d, aa);
                    float[] col = Mix(HotWhite, StarYel, Smooth(0.08f, 0.42f, r));
                    col = Mix(col, BurstOrange, Smooth(0.45f, 0.9f, r) * 0.85f);
                    Over(px, i, col, fill);
                    Over(px, i, StarEdge, fill * Line(d, 0.025f, aa) * 0.8f);
                    break;
                }
                case SoftRing:
                {   // tintable soft ring with a crisp inner edge (shock waves, water rings, light rings)
                    float band = (float)Math.Exp(-Math.Pow((r - 0.74) / 0.085, 2));
                    float edge = Line(r - 0.70f, 0.018f, aa * 1.5f) * 0.6f;
                    Over(px, i, Grey(1f), Math.Min(1f, band * 0.9f + edge) * Smooth(1f, 0.92f, r));
                    break;
                }
                case Beam:
                {   // ribbon strip: x = along (-1 head .. +1 tail), y = across. Soft body + bright core, faint streaks
                    float across = 0.55f * (float)Math.Exp(-y * y * 3.5f) + 0.45f * (float)Math.Exp(-y * y * 28f);
                    float along = Smooth(-1f, -0.85f, x) * Smooth(1f, 0.7f, x);
                    float streak = 0.88f + 0.12f * Value(gx * 0.012f, gy * 0.25f, 21);
                    Over(px, i, Grey(1f), Clamp01(across * along * streak) * Smooth(1f, 0.92f, Math.Abs(y)));
                    break;
                }
                case Foam:
                {   // chunky white foam: cloud lobes, white tops, pale blue shadows
                    float d = CloudSdf(x * 0.95f, y * 1.05f + 0.04f, out float hl);
                    float a = Fill(d, aa * 2f);
                    float[] col = Mix(FoamShade, HotWhite, Clamp01(0.25f + hl * 0.9f + 0.25f * y));
                    Over(px, i, col, a);
                    // a few bubbles inside the foam
                    for (int k = 0; k < 5; k++)
                    {
                        float bx = -0.5f + 0.25f * k, by = -0.15f + 0.18f * (float)Math.Sin(k * 2.1f);
                        Over(px, i, FoamShade, a * Line(Circle(x, y, bx, by, 0.09f), 0.012f, aa) * 0.6f);
                    }
                    break;
                }
                case StarToon:
                {   // smiling yellow cartoon star
                    float d = Star5(x, y + 0.05f, 0.88f, 0.52f);
                    float fill = Fill(d, aa);
                    Over(px, i, Mix(StarYel, StarLight, Smooth(-0.3f, 0.5f, y - 0.4f * x)), fill);
                    Over(px, i, StarEdge, Line(d, 0.045f, aa));
                    for (int s = -1; s <= 1; s += 2)
                    {
                        Over(px, i, Dark, Fill(Ellipse(x, y, 0.15f * s, 0.02f, 0.055f, 0.08f), aa));
                        Over(px, i, Cheek, Fill(Circle(x, y, 0.27f * s, -0.12f, 0.07f), aa) * 0.55f);
                    }
                    float sm = Circle(x, y, 0, -0.08f, 0.11f);
                    if (y < -0.08f) Over(px, i, Dark, Line(sm, 0.025f, aa));
                    break;
                }
                case Bird:
                case BirdFlap:
                {   // small blue bird, side view facing +x; Bird = wing up, BirdFlap = wing down
                    float tail = Box(Rot(x + 0.62f, y - 0.02f, 0.35f, out float ty), ty, 0.22f, 0.08f, 0.06f);
                    float body = Ellipse(x, y, -0.05f, -0.05f, 0.52f, 0.36f);
                    float head = Circle(x, y, 0.38f, 0.18f, 0.27f);
                    float shape = SMin(SMin(body, head, 0.12f), tail, 0.06f);
                    Over(px, i, BirdBlue, Fill(shape, aa));
                    Over(px, i, Belly, Fill(Math.Max(Ellipse(x, y, 0.12f, -0.18f, 0.36f, 0.2f), shape), aa));
                    // beak
                    float beak = Math.Max(Math.Abs(y - 0.13f) - (0.85f - x) * 0.35f, 0.62f - x);
                    Over(px, i, Beak, Fill(Math.Max(beak, x - 0.86f), aa));
                    Over(px, i, Dark, Fill(Circle(x, y, 0.45f, 0.24f, 0.065f), aa));
                    Over(px, i, Grey(1f), Fill(Circle(x, y, 0.47f, 0.27f, 0.022f), aa));
                    Over(px, i, Cheek, Fill(Circle(x, y, 0.40f, 0.08f, 0.06f), aa) * 0.6f);
                    // wing
                    float wy = id == Bird ? 0.35f : -0.32f;
                    float wing = Ellipse(Rot(x + 0.12f, y - wy * 0.5f, id == Bird ? -0.9f : 0.6f, out float wy2), wy2, 0, 0, 0.36f, 0.15f);
                    Over(px, i, BirdDeep, Fill(wing, aa));
                    break;
                }
                case Drop:
                {   // turquoise teardrop, tip up (+y), white highlight
                    const float ca = 0.877f, sa = 0.48f;   // cone half-angle ~28.7 deg, tangent to the circle
                    float circ = Circle(x, y, 0, -0.22f, 0.5f);
                    float cone = Math.Max(Math.Abs(x) * ca + (y - 0.82f) * sa, -(y + 0.22f));
                    float d = Math.Min(circ, cone);
                    float fill = Fill(d, aa);
                    Over(px, i, Mix(TurqLight, Turq, Smooth(-0.5f, 0.0f, -d) * 0.5f + Smooth(0.2f, -0.6f, y) * 0.5f), fill);
                    Over(px, i, TurqDeep, fill * Line(d, 0.04f, aa) * 0.7f);
                    Over(px, i, Grey(1f), Fill(Ellipse(x, y, -0.17f, -0.05f, 0.09f, 0.16f), aa) * 0.9f);
                    break;
                }
                case GoldBall:
                {   // glossy small gold bubble (the memory bubble's trail)
                    float d = r - 0.62f;
                    if (d > 0) Over(px, i, GoldRim, 0.5f * (float)Math.Exp(-d / 0.12f) * Smooth(1f, 0.85f, r));
                    float fill = Fill(d, aa);
                    Over(px, i, Mix(GoldLight, GoldRim, Smooth(0.1f, 0.62f, Len(x + 0.15f, y - 0.18f))), fill);
                    Over(px, i, Grey(1f), Fill(Ellipse(x, y, -0.2f, 0.25f, 0.16f, 0.1f), aa) * 0.85f);
                    break;
                }
                case PebbleSoft:
                {   // tintable rounded pebble, lit from the top
                    float d = Ellipse(x, y, 0, 0, 0.82f, 0.6f);
                    float shade = 0.62f + 0.38f * Smooth(-0.5f, 0.55f, y - 0.3f * x);
                    Over(px, i, Grey(shade), Fill(d, aa * 1.5f));
                    break;
                }
                case PaperRect:
                {   // tintable soft paper confetti with a gentle fold shading
                    float d = Box(x, y, 0.80f, 0.46f, 0.14f);
                    float shade = 0.82f + 0.18f * Smooth(-0.8f, 0.6f, x * 0.7f + y);
                    Over(px, i, Grey(shade), Fill(d, aa * 1.5f));
                    break;
                }
                case PaperCurl:
                {   // tintable curled ribbon confetti (a "C")
                    double a = Math.Atan2(y, x);
                    float ring = Math.Abs(r - 0.52f) - 0.15f;
                    float cut = (float)Math.Cos(a + 0.6) - 0.45f;           // open the ring on one side
                    float d = Math.Max(ring, cut);
                    float shade = 0.72f + 0.28f * Smooth(0.37f, 0.67f, r);
                    Over(px, i, Grey(shade), Fill(d, aa * 1.5f));
                    break;
                }
                case Swirl:
                {   // tintable dust swirl: three broken arcs, thicker in the middle of each arc (ground shake)
                    double a = Math.Atan2(y, x);
                    float acc = 0f;
                    float[] rr = { 0.42f, 0.62f, 0.84f };
                    for (int k = 0; k < 3; k++)
                    {
                        double ph = a + k * 2.1;
                        float seg = (float)(0.5 + 0.5 * Math.Sin(ph * 2));          // two arcs per ring
                        float w = 0.035f + 0.03f * seg;
                        acc = Math.Max(acc, Line(r - rr[k], w, aa * 2f) * Smooth(0.15f, 0.6f, seg));
                    }
                    Over(px, i, Grey(1f), acc * 0.9f);
                    break;
                }
            }
        }

        /// <summary>Near-true distance to an ellipse (gradient-normalised; DGFxPaint.Ellipse underestimates along the long axis).</summary>
        static float EllipseSdf(float x, float y, float rx, float ry)
        {
            float k0 = Len(x / rx, y / ry), k1 = Len(x / (rx * rx), y / (ry * ry));
            return k1 < 1e-6f ? -Math.Min(rx, ry) : k0 * (k0 - 1f) / k1;
        }

        static float Rot(float x, float y, float ang, out float ry)
        {
            float c = (float)Math.Cos(ang), s = (float)Math.Sin(ang);
            ry = -s * x + c * y;
            return c * x + s * y;
        }

        /// <summary>Composite the memory picture (RGBA32 bytes, bottom row first, w x h) into the MemoryPic cell,
        /// masked to the inside of the memory bubble with a soft creamy edge.</summary>
        public static void CompositePicture(float[] px, byte[] rgba, int w, int h)
        {
            int[] c = Cells[MemoryPic];
            int cx0 = c[0], cy0 = c[1], cw = c[2], ch = c[3];
            float half = ch * 0.5f;
            for (int y = 2; y < ch - 2; y++)
            for (int x = 2; x < cw - 2; x++)
            {
                float u = (x + 0.5f - cw * 0.5f) / half, v = (y + 0.5f - half) / half;
                float d = GoldBubbleSdf(u, v);
                float a = Smooth(-0.05f, -0.12f, d);                 // inside the gold rim
                if (a <= 0) continue;
                // bilinear sample of the source picture
                // the picture fills the cloud's bounding box (x -1.75..1.75, y -0.87..0.87), not the whole cell
                float sx = (u + 1.75f) / 3.5f * w - 0.5f, sy = (v + 0.87f) / 1.74f * h - 0.5f;
                int x0 = Math.Max(0, Math.Min(w - 1, (int)Math.Floor(sx))), y0 = Math.Max(0, Math.Min(h - 1, (int)Math.Floor(sy)));
                int x1 = Math.Min(w - 1, x0 + 1), y1 = Math.Min(h - 1, y0 + 1);
                float fx = Clamp01(sx - x0), fy = Clamp01(sy - y0);
                var rgb = new float[3];
                for (int k = 0; k < 3; k++)
                {
                    float p00 = rgba[(y0 * w + x0) * 4 + k], p10 = rgba[(y0 * w + x1) * 4 + k];
                    float p01 = rgba[(y1 * w + x0) * 4 + k], p11 = rgba[(y1 * w + x1) * 4 + k];
                    rgb[k] = ((p00 * (1 - fx) + p10 * fx) * (1 - fy) + (p01 * (1 - fx) + p11 * fx) * fy) / 255f;
                }
                rgb = Mix(rgb, Cream, Smooth(-0.20f, -0.06f, d) * 0.6f);   // dreamy cream vignette toward the rim
                int i = ((cy0 + y) * Size + cx0 + x) * 4;
                Over(px, i, rgb, a);
            }
            HasPicture = true;
        }
    }
}
