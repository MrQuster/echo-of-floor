Shader "EchoOfFloor/LightShaft"
{
    Properties { _Scatter ("Suspended dust", Color) = (0.2,0.4,0.5,0.05) }
    SubShader
    {
        Tags { "RenderPipeline"="UniversalPipeline" "Queue"="Transparent+5" "RenderType"="Transparent" "DisableBatching"="True" }
        Pass
        {
            Cull Front
            ZTest Always
            ZWrite Off
            Blend One One
            ColorMask RGB
            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/DeclareDepthTexture.hlsl"
            CBUFFER_START(UnityPerMaterial)
                half4 _Scatter;
            CBUFFER_END
            struct Pixel { float4 positionCS:SV_POSITION; float3 exitOS:TEXCOORD0; };
            Pixel Vert(float3 pos:POSITION)
            {
                Pixel o;
                o.positionCS = TransformObjectToHClip(pos);
                o.exitOS = pos;
                return o;
            }
            half4 Frag(Pixel i):SV_Target
            {
                // Intersect the view ray with a unit box, then stop at opaque geometry.
                float3 start = TransformWorldToObject(_WorldSpaceCameraPos);
                float3 ray = i.exitOS - start;
                float3 entry = (-0.5 * sign(ray) - start) * sign(ray) / max(abs(ray), 1e-5);
                float t0 = max(0, max(entry.x, max(entry.y, entry.z)));
                float raw = SampleSceneDepth(GetNormalizedScreenSpaceUV(i.positionCS));
                float t1 = min(1, LinearEyeDepth(raw, _ZBufferParams) * i.positionCS.w);
                clip(t1 - t0);
                float dt = (t1 - t0) / 8;
                half density = 0;
                [unroll] for (int j = 0; j < 8; j++)
                {
                    float3 p = start + ray * (t0 + (j + 0.5) * dt);
                    float drop = saturate(0.5 - p.y);
                    float2 uv = p.xz / (float2(0.22,0.065) + float2(0.26,0.40) * drop);
                    float falloff = saturate(1 - dot(uv,uv));
                    density += falloff * falloff * (1 - drop) * (1 - drop);
                }
                float path = length(mul((float3x3)unity_ObjectToWorld, ray)) * dt;
                return half4(_Scatter.rgb * (_Scatter.a * density * path), 0);
            }
            ENDHLSL
        }
    }
}
