// Draws a linear texture onto a plain (non-sRGB) backbuffer, encoding to sRGB on the way (iOS colour fix, LESSONS L67;
// used by Scripts/Platform/IosDisplayFix.cs through Graphics.DrawTexture in OnGUI). Opaque, no blending.
Shader "Hidden/DoodLive/EncodeBlit"
{
    Properties { _MainTex ("Texture", 2D) = "white" {} }
    SubShader
    {
        Cull Off ZWrite Off ZTest Always Blend Off
        Pass
        {
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "UnityCG.cginc"
            sampler2D _MainTex;
            struct v2f { float4 pos : SV_POSITION; float2 uv : TEXCOORD0; };
            v2f vert(appdata_img v) { v2f o; o.pos = UnityObjectToClipPos(v.vertex); o.uv = v.texcoord; return o; }
            float3 Encode(float3 c)
            {
                c = saturate(c);
                return c <= 0.0031308 ? c * 12.92 : 1.055 * pow(c, 1.0 / 2.4) - 0.055;
            }
            float4 frag(v2f i) : SV_Target { float4 t = tex2D(_MainTex, i.uv); return float4(Encode(t.rgb), 1); }
            ENDCG
        }
    }
}
