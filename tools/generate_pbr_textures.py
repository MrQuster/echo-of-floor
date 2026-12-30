#!/usr/bin/env python3
"""
Procedural seamless 512x512 PBR texture set generator for Echo of Floor: Protocol B4.
Generates for each material:
  - <Name>_BaseMap.png  (sRGB Albedo)
  - <Name>_BumpMap.png  (Linear tangent-space Sobel normal map)
  - <Name>_MaskMap.png  (Linear RGBA: R=Metallic, G=AO, B=Height, A=Smoothness)
"""

import os
import numpy as np
from PIL import Image

OUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Assets", "Textures", "PBR")
SIZE = 512


def tileable_fbm(size, octaves=(4, 8, 16, 32, 64), seed=42):
    rng = np.random.default_rng(seed)
    acc = np.zeros((size, size), dtype=np.float32)
    amp = 1.0
    total = 0.0
    for freq in octaves:
        grid = rng.random((freq, freq), dtype=np.float32)
        # Upsample cleanly with periodic wrap via bilinear interpolation
        y = np.linspace(0, freq, size, endpoint=False)
        x = np.linspace(0, freq, size, endpoint=False)
        y0 = np.floor(y).astype(np.int32) % freq
        x0 = np.floor(x).astype(np.int32) % freq
        y1 = (y0 + 1) % freq
        x1 = (x0 + 1) % freq
        fy = (y - np.floor(y)).astype(np.float32)
        fx = (x - np.floor(x)).astype(np.float32)
        # Smoothstep interpolation
        fy = fy * fy * (3.0 - 2.0 * fy)
        fx = fx * fx * (3.0 - 2.0 * fx)
        g00 = grid[np.ix_(y0, x0)]
        g10 = grid[np.ix_(y0, x1)]
        g01 = grid[np.ix_(y1, x0)]
        g11 = grid[np.ix_(y1, x1)]
        layer = (g00 * (1 - fx)[None, :] + g10 * fx[None, :]) * (1 - fy)[:, None] + \
                (g01 * (1 - fx)[None, :] + g11 * fx[None, :]) * fy[:, None]
        acc += layer * amp
        total += amp
        amp *= 0.5
    acc /= max(total, 1e-6)
    return np.clip(acc, 0.0, 1.0)


def height_to_normal(height, strength=4.0):
    # Periodic Sobel gradients
    h = height.astype(np.float32)
    l = np.roll(h, 1, axis=1)
    r = np.roll(h, -1, axis=1)
    u = np.roll(h, 1, axis=0)
    d = np.roll(h, -1, axis=0)
    tl = np.roll(u, 1, axis=1)
    tr = np.roll(u, -1, axis=1)
    bl = np.roll(d, 1, axis=1)
    br = np.roll(d, -1, axis=1)

    dx = ((tr + 2.0 * r + br) - (tl + 2.0 * l + bl)) * strength
    dy = ((bl + 2.0 * d + br) - (tl + 2.0 * u + tr)) * strength
    nx = -dx
    ny = dy
    nz = np.ones_like(h)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    nx *= inv_len
    ny *= inv_len
    nz *= inv_len
    rgb = np.stack([nx * 0.5 + 0.5, ny * 0.5 + 0.5, nz * 0.5 + 0.5], axis=-1)
    return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)


def save_set(name, base_rgb, height, metallic, ao, smoothness, normal_strength=4.5):
    base_u8 = np.clip(base_rgb * 255.0, 0, 255).astype(np.uint8)
    norm_u8 = height_to_normal(height, strength=normal_strength)
    mask = np.stack([metallic, ao, height, smoothness], axis=-1)
    mask_u8 = np.clip(mask * 255.0, 0, 255).astype(np.uint8)

    Image.fromarray(base_u8, mode="RGB").save(os.path.join(OUT_DIR, f"{name}_BaseMap.png"))
    Image.fromarray(norm_u8, mode="RGB").save(os.path.join(OUT_DIR, f"{name}_BumpMap.png"))
    Image.fromarray(mask_u8, mode="RGBA").save(os.path.join(OUT_DIR, f"{name}_MaskMap.png"))
    print(f"[PBR] Generated {name} (BaseMap + BumpMap + MaskMap)")


def make_concrete_wall():
    n1 = tileable_fbm(SIZE, (4, 8, 16, 32, 64), seed=101)
    n2 = tileable_fbm(SIZE, (8, 16, 32, 64, 128), seed=102)
    yy, xx = np.mgrid[0:SIZE, 0:SIZE].astype(np.float32) / SIZE

    # Formwork panel seams (2x2 concrete slabs)
    seam_x = np.minimum(np.abs(np.mod(xx * 2.0, 1.0)), 1.0 - np.abs(np.mod(xx * 2.0, 1.0)))
    seam_y = np.minimum(np.abs(np.mod(yy * 2.0, 1.0)), 1.0 - np.abs(np.mod(yy * 2.0, 1.0)))
    seam = np.clip(np.minimum(seam_x, seam_y) / 0.012, 0.0, 1.0)

    # Vertical water stain streaks
    streak = tileable_fbm(SIZE, (4, 16, 32), seed=103)
    damp = np.clip((1.0 - yy) * 0.45 + streak * 0.55 - 0.35, 0.0, 1.0)

    height = np.clip(0.55 * n1 + 0.30 * n2 + 0.15, 0.0, 1.0) * (0.45 + 0.55 * seam)
    # Dark cold Soviet concrete
    c_dry = np.array([0.23, 0.25, 0.27], dtype=np.float32)
    c_wet = np.array([0.11, 0.13, 0.15], dtype=np.float32)
    base = c_dry[None, None, :] * (0.72 + 0.48 * n1[:, :, None])
    base = base * (1.0 - 0.45 * damp[:, :, None]) + c_wet[None, None, :] * (0.45 * damp[:, :, None])
    base *= (0.58 + 0.42 * seam[:, :, None])

    metallic = np.zeros((SIZE, SIZE), dtype=np.float32)
    ao = np.clip(0.55 + 0.45 * seam - 0.18 * (1.0 - n2), 0.2, 1.0)
    smooth = np.clip(0.14 + 0.32 * damp + 0.10 * n2, 0.05, 0.72)
    save_set("ConcreteWall", base, height, metallic, ao, smooth, normal_strength=5.0)


def make_concrete_floor():
    n1 = tileable_fbm(SIZE, (4, 8, 16, 32, 64), seed=201)
    n2 = tileable_fbm(SIZE, (16, 32, 64, 128), seed=202)
    puddle_n = tileable_fbm(SIZE, (4, 8, 16), seed=203)
    yy, xx = np.mgrid[0:SIZE, 0:SIZE].astype(np.float32) / SIZE

    # Expansion joint grid (2x2 tiles)
    gx = np.minimum(np.mod(xx * 2.0, 1.0), 1.0 - np.mod(xx * 2.0, 1.0))
    gy = np.minimum(np.mod(yy * 2.0, 1.0), 1.0 - np.mod(yy * 2.0, 1.0))
    joint = np.clip(np.minimum(gx, gy) / 0.008, 0.0, 1.0)

    # Damp glossy floor patches for strong reflection contrast
    wet = np.clip((puddle_n - 0.48) * 5.0, 0.0, 1.0)
    height = (0.50 * n1 + 0.50 * n2) * (0.35 + 0.65 * joint) * (1.0 - 0.35 * wet) + 0.18 * wet

    base = np.array([0.19, 0.21, 0.23], dtype=np.float32)[None, None, :] * (0.72 + 0.52 * n1[:, :, None])
    base *= (1.0 - 0.52 * wet[:, :, None])
    base *= (0.50 + 0.50 * joint[:, :, None])

    metallic = wet * 0.08
    ao = np.clip(0.50 + 0.50 * joint - 0.15 * (1.0 - n1), 0.15, 1.0)
    smooth = np.clip(0.18 + 0.68 * wet + 0.10 * n2, 0.1, 0.94)
    save_set("ConcreteFloor", base, height, metallic, ao, smooth, normal_strength=4.5)


def make_industrial_metal():
    n1 = tileable_fbm(SIZE, (4, 8, 16, 32), seed=301)
    n2 = tileable_fbm(SIZE, (8, 32, 64, 128), seed=302)
    yy, xx = np.mgrid[0:SIZE, 0:SIZE].astype(np.float32) / SIZE

    # Brushed horizontal grain
    brush = tileable_fbm(SIZE, (4, 64, 128), seed=303)
    brush_h = np.roll(brush, 1, axis=1) * 0.3 + brush * 0.4 + np.roll(brush, -1, axis=1) * 0.3

    # Panel border & corner rivets
    px = np.minimum(np.mod(xx * 2.0, 1.0), 1.0 - np.mod(xx * 2.0, 1.0))
    py = np.minimum(np.mod(yy * 2.0, 1.0), 1.0 - np.mod(yy * 2.0, 1.0))
    seam = np.clip(np.minimum(px, py) / 0.010, 0.0, 1.0)

    rx = np.abs(np.mod(xx * 8.0, 1.0) - 0.5)
    ry = np.abs(np.mod(yy * 8.0, 1.0) - 0.5)
    near_edge = (px < 0.06) | (py < 0.06)
    rivet = np.where(near_edge, np.clip(1.0 - np.sqrt(rx * rx + ry * ry) / 0.16, 0.0, 1.0), 0.0)

    wear = np.clip((n1 - 0.58) * 3.8 + (1.0 - seam) * 0.5, 0.0, 1.0)
    height = np.clip(0.45 + 0.12 * brush_h + 0.10 * n2 + 0.35 * rivet - 0.35 * (1.0 - seam), 0.0, 1.0)

    c_paint = np.array([0.18, 0.21, 0.24], dtype=np.float32)
    c_steel = np.array([0.46, 0.49, 0.53], dtype=np.float32)
    base = c_paint[None, None, :] * (1.0 - wear[:, :, None]) + c_steel[None, None, :] * wear[:, :, None]
    base *= (0.78 + 0.32 * brush_h[:, :, None]) * (0.65 + 0.35 * seam[:, :, None])

    metallic = np.clip(0.72 + 0.25 * wear + 0.15 * rivet, 0.5, 0.98)
    ao = np.clip(0.55 + 0.45 * seam + 0.15 * rivet - 0.15 * (1.0 - n2), 0.2, 1.0)
    smooth = np.clip(0.38 + 0.42 * wear + 0.15 * brush_h, 0.2, 0.88)
    save_set("IndustrialMetal", base, height, metallic, ao, smooth, normal_strength=5.2)


def make_rusty_pipe():
    n1 = tileable_fbm(SIZE, (4, 8, 16, 32, 64), seed=401)
    n2 = tileable_fbm(SIZE, (16, 32, 64, 128), seed=402)
    rust = np.clip((n1 * 0.7 + n2 * 0.3 - 0.38) * 3.2, 0.0, 1.0)

    height = np.clip(0.55 + 0.28 * n2 - 0.25 * rust, 0.0, 1.0)
    c_iron = np.array([0.24, 0.26, 0.28], dtype=np.float32)
    c_rust = np.array([0.44, 0.19, 0.09], dtype=np.float32)
    base = c_iron[None, None, :] * (1.0 - rust[:, :, None]) + c_rust[None, None, :] * rust[:, :, None]
    base *= (0.75 + 0.42 * n2[:, :, None])

    metallic = np.clip(0.88 * (1.0 - rust) + 0.12 * rust, 0.05, 0.95)
    ao = np.clip(0.65 + 0.35 * height, 0.25, 1.0)
    smooth = np.clip(0.62 * (1.0 - rust) + 0.16 * rust, 0.08, 0.78)
    save_set("RustyPipe", base, height, metallic, ao, smooth, normal_strength=6.0)


def make_acoustic_foam():
    yy, xx = np.mgrid[0:SIZE, 0:SIZE].astype(np.float32) / SIZE
    n = tileable_fbm(SIZE, (16, 32, 64, 128), seed=501)

    # 8x8 anechoic foam wedges / pyramids
    fx = np.abs(np.mod(xx * 8.0, 1.0) - 0.5) * 2.0
    fy = np.abs(np.mod(yy * 8.0, 1.0) - 0.5) * 2.0
    pyr = np.clip(1.0 - np.maximum(fx, fy), 0.0, 1.0)
    height = np.clip(pyr * 0.85 + n * 0.15, 0.0, 1.0)

    base = np.array([0.11, 0.12, 0.14], dtype=np.float32)[None, None, :] * (0.62 + 0.55 * pyr[:, :, None])
    base *= (0.85 + 0.25 * n[:, :, None])
    metallic = np.zeros((SIZE, SIZE), dtype=np.float32)
    ao = np.clip(0.22 + 0.78 * pyr, 0.18, 1.0)
    smooth = np.clip(0.06 + 0.08 * n, 0.04, 0.18)
    save_set("AcousticFoam", base, height, metallic, ao, smooth, normal_strength=7.5)


def make_grate_metal():
    yy, xx = np.mgrid[0:SIZE, 0:SIZE].astype(np.float32) / SIZE
    n = tileable_fbm(SIZE, (8, 16, 32, 64), seed=601)

    # Crossed industrial steel grate bars
    bx = np.minimum(np.mod(xx * 12.0, 1.0), 1.0 - np.mod(xx * 12.0, 1.0))
    by = np.minimum(np.mod(yy * 6.0, 1.0), 1.0 - np.mod(yy * 6.0, 1.0))
    bar = np.clip((0.18 - np.minimum(bx, by)) * 18.0, 0.0, 1.0)

    height = np.clip(bar * 0.82 + n * 0.18 * bar, 0.0, 1.0)
    c_bar = np.array([0.36, 0.38, 0.40], dtype=np.float32)
    c_gap = np.array([0.04, 0.045, 0.05], dtype=np.float32)
    base = c_gap[None, None, :] * (1.0 - bar[:, :, None]) + c_bar[None, None, :] * bar[:, :, None]
    base *= (0.78 + 0.35 * n[:, :, None])

    metallic = bar * 0.90
    ao = np.clip(0.18 + 0.82 * bar, 0.15, 1.0)
    smooth = np.clip(0.12 + 0.56 * bar + 0.12 * n * bar, 0.08, 0.82)
    save_set("GrateMetal", base, height, metallic, ao, smooth, normal_strength=6.5)


def make_warning_stripe():
    yy, xx = np.mgrid[0:SIZE, 0:SIZE].astype(np.float32) / SIZE
    n = tileable_fbm(SIZE, (8, 16, 32, 64), seed=701)

    stripe = np.sin((xx + yy) * 2.0 * np.pi * 6.0)
    is_yellow = np.clip(stripe * 8.0 + 0.5, 0.0, 1.0)
    scuff = np.clip((n - 0.56) * 3.0, 0.0, 1.0)

    c_y = np.array([0.78, 0.58, 0.10], dtype=np.float32)
    c_b = np.array([0.08, 0.085, 0.095], dtype=np.float32)
    base = c_b[None, None, :] * (1.0 - is_yellow[:, :, None]) + c_y[None, None, :] * is_yellow[:, :, None]
    base = base * (1.0 - 0.45 * scuff[:, :, None]) + np.array([0.28, 0.28, 0.30])[None, None, :] * (0.45 * scuff[:, :, None])

    height = np.clip(0.50 + 0.20 * n - 0.12 * scuff, 0.0, 1.0)
    metallic = scuff * 0.22
    ao = np.clip(0.75 + 0.25 * n, 0.45, 1.0)
    smooth = np.clip(0.32 + 0.25 * n - 0.12 * scuff, 0.12, 0.65)
    save_set("WarningStripe", base, height, metallic, ao, smooth, normal_strength=3.5)


def make_stalker_skin():
    n1 = tileable_fbm(SIZE, (4, 8, 16, 32, 64), seed=801)
    n2 = tileable_fbm(SIZE, (16, 32, 64, 128), seed=802)
    vein = np.abs(tileable_fbm(SIZE, (6, 12, 24, 48), seed=803) - 0.5)
    veins = np.clip(1.0 - vein * 12.0, 0.0, 1.0)

    height = np.clip(0.50 * n1 + 0.35 * n2 + 0.30 * veins, 0.0, 1.0)
    c_ash = np.array([0.42, 0.40, 0.41], dtype=np.float32)
    c_vein = np.array([0.32, 0.09, 0.11], dtype=np.float32)
    base = c_ash[None, None, :] * (0.72 + 0.48 * n1[:, :, None])
    base = base * (1.0 - 0.65 * veins[:, :, None]) + c_vein[None, None, :] * (0.65 * veins[:, :, None])

    metallic = np.zeros((SIZE, SIZE), dtype=np.float32)
    ao = np.clip(0.52 + 0.48 * n1 - 0.18 * veins, 0.25, 1.0)
    # Wet clammy horror creature skin for eerie specular highlights
    smooth = np.clip(0.45 + 0.35 * veins + 0.18 * n2, 0.28, 0.88)
    save_set("StalkerSkin", base, height, metallic, ao, smooth, normal_strength=6.0)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    make_concrete_wall()
    make_concrete_floor()
    make_industrial_metal()
    make_rusty_pipe()
    make_acoustic_foam()
    make_grate_metal()
    make_warning_stripe()
    make_stalker_skin()
    count = len([f for f in os.listdir(OUT_DIR) if f.endswith(".png")])
    print(f"[OK] Total PBR PNG textures generated in {OUT_DIR}: {count}")


if __name__ == "__main__":
    main()
