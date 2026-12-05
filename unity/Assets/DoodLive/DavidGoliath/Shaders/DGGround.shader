// Ground of the David & Goliath page: the Valley of Elah, warm cream limestone with soft patches of grass (CONTRACT
// §14.4, replaces the sand of §12.4; docs/david-goliath/INTEGRATION.md §4). One quad over the whole A4 page, just above
// the paper, under the scene set and the actors. Only the D&G stage uses it; the angel flow never sees this shader.
//
// UV0 = design page coordinates (x = viewer's right, z toward the viewer, art-width units), set by DGDirector.
//   mask (L8, page frame, ground-mask.png): 0 = ground, 128 = art rect (scan colour where painted), 255 = hole (the pool)
//   stone = _StoneColor * (1 + 0.06 n2 + 0.03 n1) * (1 - 0.035 seam)   seam = limestone slab joints (Voronoi, 0.11)
//   grass = _GrassColor * (1 + 0.08 n1);  g = 0.70 smoothstep(0.18, 0.55, n3 + 0.30 n1);  ground = lerp(stone, grass, g)
//   art   : paper = smoothstep(.60, .86, min(scan.rgb)); albedo = lerp(scan, ground, paper)  (painted ground keeps crayon)
// Parameters: design.json desert.ground.params (make_design.py ground_rgb is the same formula in numpy).
// Lit like DGPaperLit (main light + shadows + SH ambient * _AmbTint), receives the actors' and the set's shadows.
Shader "DoodLive/DGGround"
{
    Properties
    {
        _BaseMap ("Scanned art rect (same texture as DGPaperLit)", 2D) = "white" {}
        _MaskMap ("Ground mask (L8, page frame)", 2D) = "black" {}
        _StoneColor ("Limestone", Color) = (0.914, 0.867, 0.749, 1)
        _GrassColor ("Grass", Color) = (0.612, 0.769, 0.416, 1)
        _AmbTint ("Ambient tint", Color) = (1, 1, 1, 1)
        _Smoothness ("Smoothness", Range(0, 1)) = 0.05
    }
    SubShader
    {
        Tags { "RenderType" = "TransparentCutout" "RenderPipeline" = "UniversalPipeline" "Queue" = "AlphaTest" }

        Pass
        {
            Name "ForwardLit"
            Tags { "LightMode" = "UniversalForward" }
            Cull Back

            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE
            #pragma multi_compile_fragment _ _SHADOWS_SOFT
            #pragma multi_compile _ _ADDITIONAL_LIGHTS

            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"

            TEXTURE2D(_BaseMap); SAMPLER(sampler_BaseMap);
            TEXTURE2D(_MaskMap); SAMPLER(sampler_MaskMap);
            CBUFFER_START(UnityPerMaterial)
                float4 _BaseMap_ST;
                float4 _MaskMap_ST;
                half4 _StoneColor;
                half4 _GrassColor;
                half4 _AmbTint;
                half _Smoothness;
            CBUFFER_END

            struct Attributes { float4 positionOS : POSITION; float3 normalOS : NORMAL; float2 uv : TEXCOORD0; };
            struct Varyings
            {
                float4 positionCS : SV_POSITION;
                float2 page : TEXCOORD0;          // design (x, z)
                float3 positionWS : TEXCOORD1;
                float3 normalWS : TEXCOORD2;
            };

            Varyings vert(Attributes v)
            {
                Varyings o;
                VertexPositionInputs p = GetVertexPositionInputs(v.positionOS.xyz);
                o.positionCS = p.positionCS;
                o.positionWS = p.positionWS;
                o.normalWS = TransformObjectToWorldNormal(v.normalOS);
                o.page = v.uv;
                return o;
            }

            // smooth value noise in [-1, 1], period-1 lattice
            float hash21(float2 p) { p = frac(p * float2(123.34, 456.21)); p += dot(p, p + 45.32); return frac(p.x * p.y); }
            float2 hash22(float2 p) { float3 a = frac(p.xyx * float3(123.34, 234.34, 345.65)); a += dot(a, a + 34.45); return frac(float2(a.x * a.y, a.y * a.z)); }
            float vnoise(float2 p)
            {
                float2 i = floor(p), f = frac(p);
                float2 u = f * f * (3.0 - 2.0 * f);
                float a = hash21(i), b = hash21(i + float2(1, 0)), c = hash21(i + float2(0, 1)), d = hash21(i + float2(1, 1));
                return lerp(lerp(a, b, u.x), lerp(c, d, u.x), u.y) * 2.0 - 1.0;
            }
            // distance to the nearest and second-nearest jittered cell point (limestone slab joints)
            float2 voronoi(float2 p)
            {
                float2 i = floor(p), f = frac(p);
                float f1 = 9.0, f2 = 9.0;
                [unroll] for (int y = -1; y <= 1; y++)
                [unroll] for (int x = -1; x <= 1; x++)
                {
                    float2 g = float2(x, y);
                    float2 o = 0.5 + 0.9 * (hash22(i + g) - 0.5);
                    float dd = length(g + o - f);
                    f2 = dd < f1 ? f1 : min(f2, dd);
                    f1 = min(f1, dd);
                }
                return float2(f1, f2);
            }

            half4 frag(Varyings i) : SV_Target
            {
                float x = i.page.x, z = i.page.y, d = -z;
                // page px: X = 620 + 1000 x, Y = 1510 + 1000 z on the 1240 x 1754 sheet (v up)
                float2 muv = float2((620.0 + 1000.0 * x) / 1240.0, 1.0 - (1510.0 + 1000.0 * z) / 1754.0);
                half m = SAMPLE_TEXTURE2D(_MaskMap, sampler_MaskMap, muv).r * 255.0h;
                clip(191.0h - m);                                   // 255 = pool hole: the paper (or demo page) shows

                float n1 = vnoise(float2(x, d) / 0.05);
                float n2 = vnoise(float2(x / 0.30 + 7.3, d / 0.30));
                float n3 = vnoise(float2(x / 0.14 + 3.1, d / 0.14 + 1.7));
                float2 F = voronoi(float2(x, d) / 0.11);
                float e = F.y - F.x;
                float aa = fwidth(e);
                float seam = (1.0 - smoothstep(0.015, 0.07 + aa, e)) * saturate(1.5 - aa * 8.0);   // fades where it would alias
                half3 stone = _StoneColor.rgb * (half)((1.0 + 0.06 * n2 + 0.03 * n1) * (1.0 - 0.035 * seam));
                half g = (half)(0.70 * smoothstep(0.18, 0.55, n3 + 0.30 * n1));
                half3 grass = _GrassColor.rgb * (half)(1.0 + 0.08 * n1);
                half3 ground = lerp(stone, grass, g);

                half3 albedo = ground;
                if (m >= 64.0h)
                {
                    half3 scan = SAMPLE_TEXTURE2D(_BaseMap, sampler_BaseMap, float2(x + 0.5, d / 1.227)).rgb;
                    half paper = smoothstep(0.60h, 0.86h, min(scan.r, min(scan.g, scan.b)));
                    albedo = lerp(scan, ground, paper);
                }

                float3 n = normalize(i.normalWS);
                InputData input = (InputData)0;
                input.positionWS = i.positionWS;
                input.positionCS = i.positionCS;
                input.normalWS = n;
                input.viewDirectionWS = GetWorldSpaceNormalizeViewDir(i.positionWS);
                input.shadowCoord = TransformWorldToShadowCoord(i.positionWS);
                input.bakedGI = SampleSH(n) * _AmbTint.rgb;
                input.normalizedScreenSpaceUV = GetNormalizedScreenSpaceUV(i.positionCS);
                input.shadowMask = half4(1, 1, 1, 1);

                SurfaceData s = (SurfaceData)0;
                s.albedo = albedo;
                s.metallic = 0;
                s.smoothness = _Smoothness;
                s.occlusion = 1;
                s.alpha = 1;
                return UniversalFragmentPBR(input, s);
            }
            ENDHLSL
        }
    }
    FallBack "Hidden/Universal Render Pipeline/FallbackError"
}
