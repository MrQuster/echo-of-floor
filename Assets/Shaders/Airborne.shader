Shader "EchoOfFloor/Airborne"
{
    SubShader
    {
        Tags { "RenderPipeline"="UniversalPipeline" "Queue"="Transparent+10" "RenderType"="Transparent" }
        Pass
        {
            Blend SrcAlpha One
            ZWrite Off
            Cull Off
            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            struct Vertex { float3 positionOS:POSITION; float2 uv:TEXCOORD0; half4 tint:COLOR; };
            struct Pixel { float4 positionCS:SV_POSITION; float2 uv:TEXCOORD0; half4 tint:COLOR; };
            Pixel Vert(Vertex v)
            {
                Pixel o;
                o.positionCS = TransformObjectToHClip(v.positionOS);
                o.uv = 2 * v.uv - 1;
                o.tint = v.tint;
                return o;
            }
            half4 Frag(Pixel i):SV_Target
            {
                half d = saturate(1 - dot(i.uv,i.uv));
                return half4(i.tint.rgb, i.tint.a * d * d);
            }
            ENDHLSL
        }
    }
}
