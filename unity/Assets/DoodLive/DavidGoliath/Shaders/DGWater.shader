// The pool under the waterfall in the David & Goliath set (desert.glb node `brook`, material dg_water; CONTRACT §14.5):
// a thin, clear turquoise film over the printed pool, so the child's colour on the real paper (or the demo page) shows
// through. No texture and no UV: gentle crossing ripples, soft caustic lines and rings spreading from the foot of the
// waterfall (_RingCentre, object space, set by DGSetup from the node `waterfallFoam`) come from object-space position and
// time; shine from the main light. URP, mobile.
Shader "DoodLive/DGWater"
{
    Properties
    {
        _Tint ("Water tint (alpha = film opacity)", Color) = (0.30, 0.80, 0.85, 0.30)
        _Deep ("Deeper turquoise toward the middle", Color) = (0.10, 0.62, 0.72, 1)
        _Shine ("Ripple shine", Range(0, 1)) = 0.55
        _Scale ("Ripple scale (per art width)", Float) = 90
        _Speed ("Ripple speed", Float) = 1.0
        _RingCentre ("Rings: centre (object xz) in xy, ring spacing in z", Vector) = (0, 0, 0.018, 0)
        _Caustic ("Caustic lines", Range(0, 1)) = 0.35
    }
    SubShader
    {
        Tags { "RenderType" = "Transparent" "RenderPipeline" = "UniversalPipeline" "Queue" = "Transparent" }
        Pass
        {
            Name "ForwardLit"
            Tags { "LightMode" = "UniversalForward" }
            Blend SrcAlpha OneMinusSrcAlpha
            ZWrite Off
            Cull Back

            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"

            CBUFFER_START(UnityPerMaterial)
                half4 _Tint;
                half4 _Deep;
                half _Shine;
                float _Scale, _Speed;
                float4 _RingCentre;
                half _Caustic;
            CBUFFER_END

            struct Attributes { float4 positionOS : POSITION; float3 normalOS : NORMAL; };
            struct Varyings { float4 positionCS : SV_POSITION; float3 positionWS : TEXCOORD0; float2 p : TEXCOORD1; float3 normalWS : TEXCOORD2; };

            Varyings vert(Attributes v)
            {
                Varyings o;
                VertexPositionInputs p = GetVertexPositionInputs(v.positionOS.xyz);
                o.positionCS = p.positionCS; o.positionWS = p.positionWS;
                o.normalWS = TransformObjectToWorldNormal(v.normalOS);
                o.p = v.positionOS.xz;   // object space = page units, so the ripple size follows the page in AR and demo
                return o;
            }

            half4 frag(Varyings i) : SV_Target
            {
                float t = _Time.y * _Speed;
                float2 q = i.p * _Scale;
                // two slow crossing wave trains -> soft moving highlight bands
                float w = sin(q.y * 1.0 + q.x * 0.35 - t * 1.6) * 0.5 + sin(q.y * 0.6 - q.x * 0.8 + t * 1.1) * 0.5;
                half band = smoothstep(0.62h, 0.97h, (half)w);
                // rings spreading from the foot of the waterfall, fading with distance
                float r = length(i.p - _RingCentre.xy);
                float ring = sin(6.2831853 * (r / max(1e-4, _RingCentre.z) - t * 0.9));
                half rings = (half)(smoothstep(0.80, 1.0, ring) * saturate(1.0 - r / 0.09));
                // caustics: the bright net of light on a pool floor (two warped sine grids)
                float2 c = q * 0.55 + float2(sin(q.y * 0.31 + t * 0.7), cos(q.x * 0.27 - t * 0.6)) * 1.3;
                half caus = (half)pow(saturate(1.0 - abs(sin(c.x) * sin(c.y))), 6.0);
                Light L = GetMainLight();
                float3 n = normalize(i.normalWS + float3(0.22 * cos(q.x + t), 0, 0.22 * sin(q.y - t)));
                float3 vdir = GetWorldSpaceNormalizeViewDir(i.positionWS);
                half spec = pow(saturate(dot(n, normalize(L.direction + vdir))), 48.0h);
                half3 col = lerp(_Tint.rgb, _Deep.rgb, 0.35h) * (0.65h + 0.35h * L.color);
                col += (band * 0.35h + rings * 0.55h + caus * _Caustic + spec) * _Shine * L.color;
                half a = saturate(_Tint.a + band * 0.18h * _Shine + rings * 0.35h + caus * _Caustic * 0.4h + spec * _Shine);
                return half4(col, a);
            }
            ENDHLSL
        }
    }
    FallBack Off
}
