#ifndef ECHO_ACOUSTIC_FRONT_INCLUDED
#define ECHO_ACOUSTIC_FRONT_INCLUDED

// Thin leading pressure front followed by a weaker, separated reflection.
// Squaring explicitly keeps negative distances well-defined on GL and Vulkan.
float EchoBell(float x) { return exp2(-1.45 * x * x); }
float2 PressureFront(float behind, float width, float pixelWidth)
{
    float core = max(0.032 * width, 0.022);
    float resolved = max(core, 0.65 * pixelWidth);
    float crest = EchoBell(behind / resolved) * (core / resolved);
    float echo = EchoBell((behind - width * 0.31) / (resolved * 1.7));
    float skirt = EchoBell(behind / (width * 0.16));
    return float2(crest, skirt * 0.26 + echo * 0.28);
}

float3 GetWaveColor(float type)
{
    if (type < 0.5) return float3(0.035, 0.68, 0.94);
    if (type < 1.5) return float3(1.00, 0.38, 0.045);
    if (type < 2.5) return float3(0.95, 0.028, 0.045);
    return float3(1.00, 0.70, 0.15);
}
#endif
