Shader "EchoOfFloor/ObservationGlass"
{
    SubShader
    {
        Tags { "RenderPipeline"="UniversalPipeline" "Queue"="Transparent" "RenderType"="Transparent" }
        Pass
        {
            Blend SrcAlpha OneMinusSrcAlpha
            ZWrite Off
            Cull Back
            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            #pragma target 3.5
            #pragma multi_compile _ _FORWARD_PLUS
            #pragma multi_compile_fragment _ _REFLECTION_PROBE_BOX_PROJECTION
            #pragma multi_compile_fragment _ _REFLECTION_PROBE_BLENDING
            #pragma multi_compile_fog
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
            #include "AcousticFront.hlsl"

            float4 _SonarOrigins[8], _SonarParams[8];
            int _SonarCount;
            struct Pixel
            {
                float4 positionCS:SV_POSITION;
                float3 positionWS:TEXCOORD0;
                half3 normalWS:TEXCOORD1;
                float fog:TEXCOORD2;
            };
            Pixel Vert(float3 positionOS:POSITION, float3 normalOS:NORMAL)
            {
                Pixel o;
                o.positionWS = TransformObjectToWorld(positionOS);
                o.positionCS = TransformWorldToHClip(o.positionWS);
                o.normalWS = TransformObjectToWorldNormal(normalOS);
                o.fog = ComputeFogFactor(o.positionCS.z);
                return o;
            }
            half4 Frag(Pixel i):SV_Target
            {
                half3 n = normalize(i.normalWS);
                half3 v = GetWorldSpaceNormalizeViewDir(i.positionWS);
                half rim = pow(1 - saturate(dot(n,v)), 4);
                half3 probe = GlossyEnvironmentReflection(reflect(-v,n), i.positionWS, 0.18h, 1.0h,
                    GetNormalizedScreenSpaceUV(i.positionCS));
                half3 tint = half3(0.03,0.082,0.095) + probe * (0.48 + rim);
                float opacity = 0.16 + 0.52 * rim;
                float pixel = length(fwidth(i.positionWS));
                [loop] for (int j = 0; j < min(8,_SonarCount); j++)
                {
                    float4 origin = _SonarOrigins[j];
                    float4 wave = _SonarParams[j];
                    float dist = distance(i.positionWS, origin.xyz);
                    float2 front = PressureFront(origin.w - dist, wave.z, pixel);
                    float power = (front.x + front.y) * wave.y * (1 - smoothstep(0.58 * wave.x, wave.x, dist));
                    tint += GetWaveColor(wave.w) * power;
                    opacity += 0.56 * power;
                }
                return half4(MixFog(tint, i.fog), saturate(opacity));
            }
            ENDHLSL
        }
    }
}
