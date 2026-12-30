Shader "EchoOfFloor/SonarWaterURP"
{
    Properties
    {
        _BaseColor ("Water Dark Tint", Color) = (0.008, 0.028, 0.048, 0.78)
        _RippleFrequency ("Ripple Frequency", Range(2.0, 20.0)) = 9.0
        _RippleSpeed ("Ripple Speed", Range(0.5, 10.0)) = 4.2
        _SpecularPower ("Specular Power", Range(8.0, 128.0)) = 64.0
        _ReflectionStrength ("Reflection Probe Strength", Range(0.0, 2.0)) = 1.15
        _CloseRimRadius ("Player Close Rim Radius", Range(0.5, 4.0)) = 1.9
        _CloseRimStrength ("Player Close Rim Strength", Range(0.0, 1.0)) = 0.35
    }

    SubShader
    {
        Tags
        {
            "RenderType" = "Transparent"
            "RenderPipeline" = "UniversalPipeline"
            "Queue" = "Transparent"
            "IgnoreProjector" = "True"
        }

        Pass
        {
            Name "SonarWaterForward"
            Tags { "LightMode" = "UniversalForward" }

            Blend SrcAlpha OneMinusSrcAlpha
            ZWrite Off
            Cull Back

            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            #pragma target 3.5

            #pragma multi_compile _ _ADDITIONAL_LIGHTS_VERTEX _ADDITIONAL_LIGHTS
            #pragma multi_compile_fragment _ _REFLECTION_PROBE_BLENDING
            #pragma multi_compile_fragment _ _REFLECTION_PROBE_BOX_PROJECTION
            #pragma multi_compile_fragment _ _ADDITIONAL_LIGHT_SHADOWS
            #pragma multi_compile_fragment _ _SHADOWS_SOFT
            #pragma multi_compile _ _FORWARD_PLUS
            #pragma multi_compile_fog
            #pragma multi_compile_instancing

            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"

            #define MAX_SONAR_WAVES 8

            CBUFFER_START(UnityPerMaterial)
                half4 _BaseColor;
                float _RippleFrequency;
                float _RippleSpeed;
                float _SpecularPower;
                float _ReflectionStrength;
                float _CloseRimRadius;
                float _CloseRimStrength;
            CBUFFER_END

            // Global acoustic wave state updated every frame by SonarWaveManager.cs
            float4 _SonarOrigins[MAX_SONAR_WAVES];
            float4 _SonarParams[MAX_SONAR_WAVES];
            int _SonarCount;
            float3 _PlayerPos;

            struct Attributes
            {
                float4 positionOS : POSITION;
                float3 normalOS   : NORMAL;
                float2 uv         : TEXCOORD0;
                UNITY_VERTEX_INPUT_INSTANCE_ID
            };

            struct Varyings
            {
                float4 positionCS : SV_POSITION;
                float3 positionWS : TEXCOORD0;
                float3 normalWS   : TEXCOORD1;
                float2 uv         : TEXCOORD2;
                float  fogFactor  : TEXCOORD3;
                UNITY_VERTEX_INPUT_INSTANCE_ID
                UNITY_VERTEX_OUTPUT_STEREO
            };

            #include "AcousticFront.hlsl"

            Varyings Vert(Attributes input)
            {
                Varyings output;
                UNITY_SETUP_INSTANCE_ID(input);
                UNITY_TRANSFER_INSTANCE_ID(input, output);
                UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO(output);

                VertexPositionInputs posInputs = GetVertexPositionInputs(input.positionOS.xyz);
                VertexNormalInputs normInputs = GetVertexNormalInputs(input.normalOS);

                output.positionCS = posInputs.positionCS;
                output.positionWS = posInputs.positionWS;
                output.normalWS = normInputs.normalWS;
                output.uv = input.uv;
                output.fogFactor = ComputeFogFactor(posInputs.positionCS.z);
                return output;
            }

            half4 Frag(Varyings input) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(input);
                UNITY_SETUP_STEREO_EYE_INDEX_POST_VERTEX(input);

                float t = _Time.y;
                float2 pXZ = input.positionWS.xz;

                // Animated micro-ripple normal perturbation
                float idleA = sin(pXZ.x * 5.2 + t * 1.4) * cos(pXZ.y * 4.7 - t * 1.1);
                float idleB = cos(pXZ.x * 7.8 - t * 1.9) * sin(pXZ.y * 6.5 + t * 1.3);
                float3 perturbedNormal = normalize(input.normalWS + float3(idleA, 0.0, idleB) * 0.045);

                float3 viewDirWS = normalize(GetWorldSpaceViewDir(input.positionWS));
                float fresnel = pow(1.0 - saturate(dot(perturbedNormal, viewDirWS)), 3.0);

                float edgeDist = min(min(input.uv.x, 1.0 - input.uv.x), min(input.uv.y, 1.0 - input.uv.y));
                float edgeRim = 1.0 - smoothstep(0.0, 0.14, edgeDist);

                float3 finalColor = _BaseColor.rgb;
                float finalAlpha = _BaseColor.a;

                float2 slopes = 0.0;
                // Close-range player proximity shimmer
                float playerDist = distance(input.positionWS, _PlayerPos);
                float closeFade = 1.0 - smoothstep(0.2, _CloseRimRadius, playerDist);
                float playerRipple = 0.5 + 0.5 * sin(playerDist * 14.0 - t * 4.5);
                finalColor += float3(0.10, 0.45, 0.62) * closeFade * (0.25 + fresnel * 0.9 + edgeRim * 0.6) * (0.65 + 0.35 * playerRipple) * _CloseRimStrength;

                float footprint = length(fwidth(input.positionWS));
                int count = clamp(_SonarCount, 0, MAX_SONAR_WAVES);

                [loop]
                for (int i = 0; i < count; i++)
                {
                    float4 originRadius = _SonarOrigins[i];
                    float4 params = _SonarParams[i];

                    float currentRadius = originRadius.w;
                    float maxRadius = max(params.x, 0.01);
                    float intensity = saturate(params.y);
                    float waveWidth = max(params.z, 0.25);

                    if (intensity <= 0.001 || currentRadius <= 0.001)
                        continue;

                    float2 deltaXZ = pXZ - originRadius.xz;
                    float outerBound = currentRadius + waveWidth * 0.45;
                    float distSq = dot(deltaXZ, deltaXZ);
                    if (distSq > outerBound * outerBound)
                        continue;

                    float trailWidth = waveWidth * 4.6;
                    float innerBound = max(0.0, currentRadius - trailWidth);
                    if (distSq < innerBound * innerBound)
                        continue;

                    float dist = sqrt(distSq + (input.positionWS.y - originRadius.y) * (input.positionWS.y - originRadius.y));
                    float2 dirXZ = deltaXZ / max(dist, 0.001);
                    float behindFront = currentRadius - dist;

                    float distFade = 1.0 - smoothstep(maxRadius * 0.55, maxRadius, dist);
                    float weight = intensity * distFade;
                    float3 waveCol = GetWaveColor(params.w);

                    float phase = behindFront * _RippleFrequency - t * _RippleSpeed;
                    float ringWaves = pow(saturate(0.5 + 0.5 * sin(phase)), 4.0);
                    float2 front = PressureFront(behindFront, waveWidth, footprint);
                    float leadRing = front.x + front.y;
                    float trailFade = smoothstep(-0.25, 0.25, behindFront) * (1.0 - saturate(behindFront / trailWidth));

                    slopes += dirXZ * (cos(phase) * trailFade * 0.14 + leadRing * 0.12) * weight;
                    float luminance = leadRing * 1.55 + ringWaves * trailFade * 0.26 + edgeRim * trailFade * 0.25;
                    finalColor += waveCol * luminance * weight;
                    finalAlpha = saturate(finalAlpha + (leadRing * 0.22 + ringWaves * trailFade * 0.14) * weight);
                }

                // Reflect the actual wave normal in both the probe and local light highlights.
                perturbedNormal = normalize(perturbedNormal + float3(slopes.x, 0, slopes.y));
                fresnel = pow(1.0 - saturate(dot(perturbedNormal, viewDirWS)), 4.0);
                InputData inputData = (InputData)0;
                inputData.positionWS = input.positionWS;
                inputData.normalizedScreenSpaceUV = GetNormalizedScreenSpaceUV(input.positionCS);
                half3 reflVec = reflect(-viewDirWS, perturbedNormal);
                half3 envRefl = GlossyEnvironmentReflection(reflVec, input.positionWS, 0.13h, 1.0h,
                                                          inputData.normalizedScreenSpaceUV);
                finalColor += envRefl * (0.07 + fresnel * 0.86) * _ReflectionStrength;
                #ifdef _ADDITIONAL_LIGHTS
                uint pixelLightCount = GetAdditionalLightsCount();
                LIGHT_LOOP_BEGIN(pixelLightCount)
                    Light light = GetAdditionalLight(lightIndex, input.positionWS, half4(1,1,1,1));
                    float3 hVec = SafeNormalize(light.direction + viewDirWS);
                    float spec = pow(saturate(dot(perturbedNormal, hVec)), _SpecularPower);
                    finalColor += light.color * light.distanceAttenuation * light.shadowAttenuation * spec * 0.65;
                LIGHT_LOOP_END
                #endif

                finalColor = MixFog(finalColor, input.fogFactor);
                return half4(finalColor, finalAlpha);
            }
            ENDHLSL
        }
    }

    FallBack "Universal Render Pipeline/Lit"
}
