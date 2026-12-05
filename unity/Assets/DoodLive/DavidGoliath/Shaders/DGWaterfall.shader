// The little waterfall of the David & Goliath set (desert.glb node `waterfall`, material dg_waterfall; CONTRACT §14.5):
// a ribbon that runs over the ledge top and drops into the pool. UV0 (pipeline/dg_desert.py): u = 0..1 across the
// ribbon, v = distance along the flow x 10, growing downstream. Scrolling white streaks over clear turquoise; fades in
// at the source (v < _FadeIn) and turns to foam just above the pool (object height < _FoamH). The scan is not used.
// URP, unlit with the main light colour, transparent, both sides.
Shader "DoodLive/DGWaterfall"
{
    Properties
    {
        _Water ("Water", Color) = (0.35, 0.82, 0.88, 0.72)
        _Streak ("Streaks", Color) = (0.95, 0.99, 1.0, 1)
        _Speed ("Flow speed (v per second)", Float) = 1.1
        _StreakAmt ("Streak amount", Range(0, 1)) = 0.75
        _FadeIn ("Fade-in length at the source (v)", Float) = 0.25
        _FoamH ("Foam below this height (object units)", Float) = 0.012
    }
    SubShader
    {
        Tags { "RenderType" = "Transparent" "RenderPipeline" = "UniversalPipeline" "Queue" = "Transparent+1" }
        Pass
        {
            Name "ForwardLit"
            Tags { "LightMode" = "UniversalForward" }
            Blend SrcAlpha OneMinusSrcAlpha
            ZWrite Off
            Cull Off

            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"

            CBUFFER_START(UnityPerMaterial)
                half4 _Water;
                half4 _Streak;
                float _Speed;
                half _StreakAmt;
                float _FadeIn, _FoamH;
            CBUFFER_END

            struct Attributes { float4 positionOS : POSITION; float2 uv : TEXCOORD0; };
            struct Varyings { float4 positionCS : SV_POSITION; float2 uv : TEXCOORD0; float h : TEXCOORD1; };

            Varyings vert(Attributes v)
            {
                Varyings o;
                o.positionCS = TransformObjectToHClip(v.positionOS.xyz);
                o.uv = v.uv;
                o.h = v.positionOS.y;
                return o;
            }

            float hash11(float p) { p = frac(p * 0.1031); p *= p + 33.33; p *= p + p; return frac(p); }

            half4 frag(Varyings i) : SV_Target
            {
                float t = _Time.y * _Speed;
                float u = i.uv.x, v = i.uv.y;
                // streaks: 9 lanes across, each with its own speed and dash pattern, scrolling downstream
                float lane = floor(u * 9.0);
                float fu = frac(u * 9.0);
                float sp = 0.8 + 0.5 * hash11(lane + 1.7);
                float dash = frac((v - t * sp) * (1.6 + 1.2 * hash11(lane + 9.1)) + hash11(lane));
                half streak = (half)(smoothstep(0.0, 0.25, dash) * smoothstep(0.75, 0.45, dash) * smoothstep(0.5, 0.15, abs(fu - 0.5)));
                half edge = (half)smoothstep(0.0, 0.12, min(u, 1.0 - u));
                half foam = (half)saturate(1.0 - i.h / max(1e-4, _FoamH));
                Light L = GetMainLight();
                half3 col = lerp(_Water.rgb, _Streak.rgb, saturate(streak * _StreakAmt + foam * 0.8h));
                col *= 0.75h + 0.25h * L.color;
                half a = _Water.a + streak * 0.25h + foam * 0.2h;
                a *= edge * (half)smoothstep(0.0, max(1e-4, _FadeIn), v);
                return half4(col, saturate(a));
            }
            ENDHLSL
        }
    }
    FallBack Off
}
