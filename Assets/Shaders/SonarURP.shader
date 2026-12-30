Shader "EchoOfFloor/SonarURP"
{
    Properties
    {
        _Dampness ("Surface dampness", Range(0,1)) = 0
        _BaseColor ("Base Color Tint", Color) = (0.28, 0.30, 0.34, 1)
        _BaseMap ("Albedo (RGB)", 2D) = "white" {}
        _BumpMap ("Normal Map", 2D) = "bump" {}
        _BumpScale ("Normal Scale", Range(0.0, 2.5)) = 1.0
        _MaskMap ("Mask (R=Metal G=AO B=Height A=Smooth)", 2D) = "white" {}
        _Metallic ("Metallic", Range(0.0, 1.0)) = 0.0
        _Smoothness ("Smoothness", Range(0.0, 1.0)) = 0.35
        _OcclusionStrength ("Occlusion Strength", Range(0.0, 1.0)) = 1.0
        _EnvReflectionIntensity ("Reflection Probe Strength", Range(0.0, 2.0)) = 1.0
        _ScanlineScale ("World Grid Scale", Range(0.25, 8.0)) = 2.0
        _GridIntensity ("Grid Intensity", Range(0.0, 2.0)) = 0.65
        _EdgeIntensity ("Edge Fresnel Intensity", Range(0.0, 3.0)) = 1.35
        _LeadingGlow ("Leading Ring Glow", Range(0.5, 5.0)) = 2.4
        _CloseRimRadius ("Player Close Rim Radius", Range(0.3, 4.0)) = 1.5
        _CloseRimStrength ("Player Close Rim Strength", Range(0.0, 1.0)) = 0.32
        _CloseRimColor ("Player Close Rim Color", Color) = (0.14, 0.48, 0.66, 1)
        _EmissiveHint ("Emissive Hint Color", Color) = (0.0, 0.0, 0.0, 1)
        _EmissiveStrength ("Emissive Hint Strength", Range(0.0, 4.0)) = 0.0
    }

    SubShader
    {
        Tags
        {
            "RenderType" = "Opaque"
            "RenderPipeline" = "UniversalPipeline"
            "Queue" = "Geometry"
            "IgnoreProjector" = "True"
        }

        Pass
        {
            Name "SonarPBRForward"
            Tags { "LightMode" = "UniversalForward" }

            ZWrite On
            Cull Back

            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            #pragma target 3.5

            // URP 14 PBR lights, soft shadows & box-projected reflection probes
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE _MAIN_LIGHT_SHADOWS_SCREEN
            #pragma multi_compile _ _ADDITIONAL_LIGHTS_VERTEX _ADDITIONAL_LIGHTS
            #pragma multi_compile_fragment _ _ADDITIONAL_LIGHT_SHADOWS
            #pragma multi_compile_fragment _ _SHADOWS_SOFT
            #pragma multi_compile_fragment _ _REFLECTION_PROBE_BLENDING
            #pragma multi_compile_fragment _ _REFLECTION_PROBE_BOX_PROJECTION
            #pragma multi_compile _ _FORWARD_PLUS
            #pragma multi_compile_fog
            #pragma multi_compile_instancing

            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"

            #define MAX_SONAR_WAVES 8

            TEXTURE2D(_BaseMap);  SAMPLER(sampler_BaseMap);
            TEXTURE2D(_BumpMap);  SAMPLER(sampler_BumpMap);
            TEXTURE2D(_MaskMap);  SAMPLER(sampler_MaskMap);

            CBUFFER_START(UnityPerMaterial)
                float _Dampness;
                half4 _BaseColor;
                float4 _BaseMap_ST;
                float _BumpScale;
                float _Metallic;
                float _Smoothness;
                float _OcclusionStrength;
                float _EnvReflectionIntensity;
                float _ScanlineScale;
                float _GridIntensity;
                float _EdgeIntensity;
                float _LeadingGlow;
                float _CloseRimRadius;
                float _CloseRimStrength;
                half4 _CloseRimColor;
                half4 _EmissiveHint;
                float _EmissiveStrength;
            CBUFFER_END

            // Global acoustic wave state updated every frame by SonarWaveManager.cs
            float4 _SonarOrigins[MAX_SONAR_WAVES]; // xyz = world origin, w = current radius
            float4 _SonarParams[MAX_SONAR_WAVES];  // x = maxRadius, y = intensity (0..1), z = waveWidth, w = type (0=Cyan,1=Amber,2=Crimson,3=Gold)
            int _SonarCount;
            float3 _PlayerPos;

            struct Attributes
            {
                float4 positionOS : POSITION;
                float3 normalOS   : NORMAL;
                float4 tangentOS  : TANGENT;
                float2 uv         : TEXCOORD0;
                UNITY_VERTEX_INPUT_INSTANCE_ID
            };

            struct Varyings
            {
                float4 positionCS : SV_POSITION;
                float3 positionWS : TEXCOORD0;
                half3  normalWS   : TEXCOORD1;
                half4  tangentWS  : TEXCOORD2;
                float2 uv         : TEXCOORD3;
                float  fogFactor  : TEXCOORD4;
                UNITY_VERTEX_INPUT_INSTANCE_ID
                UNITY_VERTEX_OUTPUT_STEREO
            };

            #include "AcousticFront.hlsl"

            float ComputeTriplanarGrid(float3 worldPos, float3 worldNormal, float scale)
            {
                float3 blend = abs(worldNormal);
                blend = pow(blend + 1e-4, 4.0);
                blend /= (blend.x + blend.y + blend.z + 1e-4);

                float3 scaled = worldPos * scale;
                float3 lineDist = abs(frac(scaled - 0.5) - 0.5) / max(fwidth(scaled), 0.002);

                float gridXY = 1.0 - saturate(min(lineDist.x, lineDist.y) - 0.15);
                float gridXZ = 1.0 - saturate(min(lineDist.x, lineDist.z) - 0.15);
                float gridYZ = 1.0 - saturate(min(lineDist.y, lineDist.z) - 0.15);

                float grid = gridYZ * blend.x + gridXZ * blend.y + gridXY * blend.z;
                float scan = 1.0 - smoothstep(0.0, 0.14, abs(frac(worldPos.y * 6.0) - 0.5));
                return saturate(grid * 0.88 + scan * 0.28);
            }

            Varyings Vert(Attributes input)
            {
                Varyings output;
                UNITY_SETUP_INSTANCE_ID(input);
                UNITY_TRANSFER_INSTANCE_ID(input, output);
                UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO(output);

                VertexPositionInputs posInputs = GetVertexPositionInputs(input.positionOS.xyz);
                VertexNormalInputs normInputs = GetVertexNormalInputs(input.normalOS, input.tangentOS);

                real sign = input.tangentOS.w * GetOddNegativeScale();
                output.positionCS = posInputs.positionCS;
                output.positionWS = posInputs.positionWS;
                output.normalWS = normInputs.normalWS;
                output.tangentWS = half4(normInputs.tangentWS, sign);
                output.uv = TRANSFORM_TEX(input.uv, _BaseMap);
                output.fogFactor = ComputeFogFactor(posInputs.positionCS.z);
                return output;
            }

            half4 Frag(Varyings input) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(input);
                UNITY_SETUP_STEREO_EYE_INDEX_POST_VERTEX(input);

                // Sample PBR maps
                half4 baseSample = SAMPLE_TEXTURE2D(_BaseMap, sampler_BaseMap, input.uv);
                half3 albedo = baseSample.rgb * _BaseColor.rgb;
                half4 maskSample = SAMPLE_TEXTURE2D(_MaskMap, sampler_MaskMap, input.uv);
                half metallic = saturate(_Metallic * (0.42h + maskSample.r * 0.72h));
                half occlusion = lerp(1.0h, maskSample.g, _OcclusionStrength);
                half smoothness = saturate(maskSample.a * max(_Smoothness, 0.15) * 1.45);

                // Broad mineral stains break up repeated tile detail. Damp patches
                // darken porous floors and flatten only the small normal detail.
                float2 stainUV = input.positionWS.xz * 0.147 + input.positionWS.y * float2(0.04, 0.12);
                half mineral = SAMPLE_TEXTURE2D(_MaskMap, sampler_MaskMap, stainUV).b;
                half damp = _Dampness * smoothstep(0.34, 0.64, mineral * 0.72 + maskSample.b * 0.28);
                albedo *= 1.0h - 0.33h * damp;
                smoothness = lerp(smoothness, 0.83h, damp);
                half3 normalTS = UnpackNormalScale(SAMPLE_TEXTURE2D(_BumpMap, sampler_BumpMap, input.uv), _BumpScale * (1.0h - 0.68h * damp));
                half sgn = input.tangentWS.w;
                half3 bitangentWS = sgn * cross(input.normalWS.xyz, input.tangentWS.xyz);
                half3x3 tbn = half3x3(input.tangentWS.xyz, bitangentWS, input.normalWS.xyz);
                half3 normalWS = normalize(mul(normalTS, tbn));
                half3 viewDirWS = normalize(GetWorldSpaceViewDir(input.positionWS));

                // Evaluate full URP PBR lighting: Point/Spot emergency lights, soft shadows & Reflection Probes
                InputData inputData = (InputData)0;
                inputData.positionWS = input.positionWS;
                inputData.normalWS = normalWS;
                inputData.viewDirectionWS = viewDirWS;
                inputData.shadowCoord = TransformWorldToShadowCoord(input.positionWS);
                inputData.fogCoord = input.fogFactor;
                inputData.bakedGI = SampleSH(normalWS) * _EnvReflectionIntensity;
                inputData.normalizedScreenSpaceUV = GetNormalizedScreenSpaceUV(input.positionCS);
                inputData.shadowMask = half4(1, 1, 1, 1);

                SurfaceData surfaceData = (SurfaceData)0;
                surfaceData.albedo = albedo;
                surfaceData.metallic = metallic;
                surfaceData.specular = half3(0, 0, 0);
                surfaceData.smoothness = smoothness;
                surfaceData.normalTS = normalTS;
                surfaceData.occlusion = occlusion;
                surfaceData.emission = _EmissiveHint.rgb * _EmissiveStrength;
                surfaceData.alpha = 1.0h;

                half4 pbrColor = UniversalFragmentPBR(inputData, surfaceData);
                float3 finalColor = pbrColor.rgb;

                // Subtle close-range ambient Fresnel edge around _PlayerPos
                float ndotv = saturate(dot(normalWS, viewDirWS));
                float fresnel = pow(1.0 - ndotv, 2.35);
                float playerDist = distance(input.positionWS, _PlayerPos);
                float closeAtten = 1.0 - smoothstep(0.15, _CloseRimRadius, playerDist);
                closeAtten *= closeAtten;
                float closeFill = closeAtten * (0.045 + fresnel * 0.95) * _CloseRimStrength;
                finalColor += _CloseRimColor.rgb * closeFill;

                // Multi-wave acoustic sonar highlight modulated by PBR normal/albedo detail
                float gridPattern = ComputeTriplanarGrid(input.positionWS, input.normalWS, _ScanlineScale);
                float bevel = saturate(length(fwidth(input.normalWS)) * 2.4);
                float normalEdge = saturate(fresnel + bevel + 0.09 * (1.0 - abs(normalWS.y)));
                float detailBoost = lerp(0.75, 1.35, saturate(maskSample.b * 0.6 + occlusion * 0.4));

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

                    float3 delta = input.positionWS - originRadius.xyz;
                    float outerBound = currentRadius + waveWidth * 0.45;
                    float distSq = dot(delta, delta);
                    if (distSq > outerBound * outerBound)
                        continue;

                    float trailWidth = waveWidth * 3.8;
                    float innerBound = max(0.0, currentRadius - trailWidth);
                    if (distSq < innerBound * innerBound)
                        continue;

                    float dist = sqrt(distSq);
                    float behindFront = currentRadius - dist;

                    float3 waveCol = GetWaveColor(params.w);
                    float2 front = PressureFront(behindFront, waveWidth, footprint);
                    float trail = smoothstep(0, waveWidth * 0.21, behindFront)
                                * (1.0 - smoothstep(0, trailWidth, behindFront));
                    float weight = intensity * (1.0 - smoothstep(maxRadius * 0.58, maxRadius, dist));
                    float incidence = abs(dot(normalWS, delta / max(0.001, dist)));
                    float ring = (front.x + front.y) * _LeadingGlow * (0.55 + 0.45 * incidence);
                    float detail = trail * (0.059 + gridPattern * _GridIntensity
                                         + normalEdge * _EdgeIntensity) * detailBoost;
                    float3 edgeColor = lerp(waveCol, 1.0.xxx, front.x * 0.27);
                    finalColor += (edgeColor * ring + waveCol * detail * (0.48 + albedo)) * weight;
                }

                finalColor = MixFog(finalColor, input.fogFactor);
                return half4(finalColor, 1.0);
            }
            ENDHLSL
        }

        Pass
        {
            Name "ShadowCaster"
            Tags { "LightMode" = "ShadowCaster" }

            ZWrite On
            ZTest LEqual
            ColorMask 0
            Cull Back

            HLSLPROGRAM
            #pragma vertex ShadowPassVertex
            #pragma fragment ShadowPassFragment
            #pragma target 3.5
            #pragma multi_compile_instancing
            #pragma multi_compile_vertex _ _CASTING_PUNCTUAL_LIGHT_SHADOW

            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.core/ShaderLibrary/CommonMaterial.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Shadows.hlsl"

            float3 _LightDirection;
            float3 _LightPosition;

            struct Attributes
            {
                float4 positionOS : POSITION;
                float3 normalOS   : NORMAL;
                UNITY_VERTEX_INPUT_INSTANCE_ID
            };

            struct Varyings
            {
                float4 positionCS : SV_POSITION;
                UNITY_VERTEX_INPUT_INSTANCE_ID
                UNITY_VERTEX_OUTPUT_STEREO
            };

            float4 GetShadowPositionHClip(Attributes input)
            {
                float3 positionWS = TransformObjectToWorld(input.positionOS.xyz);
                float3 normalWS = TransformObjectToWorldNormal(input.normalOS);

                #if _CASTING_PUNCTUAL_LIGHT_SHADOW
                    float3 lightDirectionWS = normalize(_LightPosition - positionWS);
                #else
                    float3 lightDirectionWS = _LightDirection;
                #endif

                float4 positionCS = TransformWorldToHClip(ApplyShadowBias(positionWS, normalWS, lightDirectionWS));

                #if UNITY_REVERSED_Z
                    positionCS.z = min(positionCS.z, UNITY_NEAR_CLIP_VALUE);
                #else
                    positionCS.z = max(positionCS.z, UNITY_NEAR_CLIP_VALUE);
                #endif

                return positionCS;
            }

            Varyings ShadowPassVertex(Attributes input)
            {
                Varyings output;
                UNITY_SETUP_INSTANCE_ID(input);
                UNITY_TRANSFER_INSTANCE_ID(input, output);
                UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO(output);
                output.positionCS = GetShadowPositionHClip(input);
                return output;
            }

            half4 ShadowPassFragment(Varyings input) : SV_Target
            {
                return 0;
            }
            ENDHLSL
        }

        Pass
        {
            Name "DepthOnly"
            Tags { "LightMode" = "DepthOnly" }

            ZWrite On
            ColorMask R
            Cull Back

            HLSLPROGRAM
            #pragma vertex DepthOnlyVertex
            #pragma fragment DepthOnlyFragment
            #pragma target 3.5
            #pragma multi_compile_instancing

            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"

            struct Attributes
            {
                float4 positionOS : POSITION;
                UNITY_VERTEX_INPUT_INSTANCE_ID
            };

            struct Varyings
            {
                float4 positionCS : SV_POSITION;
                UNITY_VERTEX_INPUT_INSTANCE_ID
                UNITY_VERTEX_OUTPUT_STEREO
            };

            Varyings DepthOnlyVertex(Attributes input)
            {
                Varyings output;
                UNITY_SETUP_INSTANCE_ID(input);
                UNITY_TRANSFER_INSTANCE_ID(input, output);
                UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO(output);
                output.positionCS = TransformObjectToHClip(input.positionOS.xyz);
                return output;
            }

            half4 DepthOnlyFragment(Varyings input) : SV_Target
            {
                return 0;
            }
            ENDHLSL
        }
    }

    FallBack "Universal Render Pipeline/Lit"
}
