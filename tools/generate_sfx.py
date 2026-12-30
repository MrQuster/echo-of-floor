#!/usr/bin/env python3
"""
Procedural Horror SFX Synthesizer for «Эхо Этажа» (Echo of Floor).
Generates 13 eerie 16-bit 44.1kHz mono PCM WAV files in Assets/Audio/SFX/.
Uses numpy + standard library (wave, struct) only.
"""

import os
import wave
import struct
import numpy as np

SR = 44100
OUT_DIR = "/home/honey/EchoOfFloor/Assets/Audio/SFX"
RNG = np.random.default_rng(42079)


def t_vec(duration: float) -> np.ndarray:
    return np.linspace(0.0, duration, int(SR * duration), endpoint=False, dtype=np.float64)


def normalize(sig: np.ndarray, peak: float = 0.87) -> np.ndarray:
    mx = np.max(np.abs(sig))
    if mx > 1e-9:
        sig = sig * (peak / mx)
    return sig


def soft_clip(sig: np.ndarray, drive: float = 1.6) -> np.ndarray:
    return np.tanh(sig * drive) / np.tanh(drive)


def simple_lowpass(sig: np.ndarray, cutoff_hz: float) -> np.ndarray:
    """One-pole low-pass filter using FFT brickwall with smooth cosine rolloff for speed & cleanliness."""
    n = len(sig)
    freqs = np.fft.rfftfreq(n, 1.0 / SR)
    spec = np.fft.rfft(sig)
    bw = max(cutoff_hz * 0.35, 40.0)
    resp = np.clip(1.0 - (freqs - cutoff_hz) / bw, 0.0, 1.0)
    resp = resp * resp * (3.0 - 2.0 * resp)
    return np.fft.irfft(spec * resp, n=n)


def bandpass(sig: np.ndarray, low_hz: float, high_hz: float) -> np.ndarray:
    n = len(sig)
    freqs = np.fft.rfftfreq(n, 1.0 / SR)
    spec = np.fft.rfft(sig)
    hi_bw = max(high_hz * 0.25, 40.0)
    lo_bw = max(low_hz * 0.35, 25.0)
    lp = np.clip(1.0 - (freqs - high_hz) / hi_bw, 0.0, 1.0)
    hp = np.clip((freqs - low_hz) / lo_bw, 0.0, 1.0)
    resp = lp * hp
    resp = resp * resp * (3.0 - 2.0 * resp)
    return np.fft.irfft(spec * resp, n=n)


def cavern_reverb(sig: np.ndarray, wet: float = 0.38, decay: float = 0.52) -> np.ndarray:
    """Multi-tap diffused bunker echo tail."""
    delays_ms = [37, 61, 97, 149, 211, 293, 389]
    gains = [decay ** (i * 0.55 + 0.6) for i in range(len(delays_ms))]
    pad = int(SR * 0.75)
    out = np.pad(sig, (0, pad))
    rev = np.zeros_like(out)
    for d_ms, g in zip(delays_ms, gains):
        d = int(SR * d_ms / 1000.0)
        if d < len(out):
            delayed = np.zeros_like(out)
            delayed[d:] = out[:-d]
            rev += delayed * g
    rev = simple_lowpass(rev, 3200.0)
    return out * (1.0 - wet * 0.45) + rev * wet


def write_wav(filename: str, sig: np.ndarray) -> float:
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, filename)
    sig = normalize(np.nan_to_num(sig), 0.88)
    pcm = np.clip(sig * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(struct.pack(f"<{len(pcm)}h", *pcm.tolist()))
    return len(pcm) / SR


def synth_sonar_ping():
    # Deep metallic submarine/acoustic ping with decaying harmonic shimmer & cavern tail
    t = t_vec(2.4)
    freq_sweep = 980.0 - 45.0 * (1.0 - np.exp(-t * 4.5))
    phase = 2.0 * np.pi * np.cumsum(freq_sweep) / SR
    core = np.sin(phase) * np.exp(-t * 2.15)
    sub = np.sin(2.0 * np.pi * 245.0 * t) * np.exp(-t * 3.2) * 0.45
    harm1 = np.sin(2.0 * np.pi * 1962.0 * t + 0.3) * np.exp(-t * 4.4) * 0.32
    harm2 = np.sin(2.0 * np.pi * 2948.0 * t) * np.exp(-t * 6.5) * 0.16
    click = bandpass(RNG.normal(0, 1, len(t)), 900, 4200) * np.exp(-t * 95.0) * 0.45
    attack = 1.0 - np.exp(-t * 420.0)
    raw = (core + sub + harm1 + harm2 + click) * attack
    return cavern_reverb(raw, wet=0.48, decay=0.58)


def synth_footstep_concrete():
    t = t_vec(0.28)
    thud = np.sin(2.0 * np.pi * (92.0 * np.exp(-t * 14.0) + 42.0) * t) * np.exp(-t * 26.0)
    grit = bandpass(RNG.normal(0, 1, len(t)), 420, 2600) * np.exp(-t * 38.0) * 0.55
    heel = bandpass(RNG.normal(0, 1, len(t)), 140, 680) * np.exp(-t * 22.0) * 0.65
    return cavern_reverb((thud * 0.95 + grit + heel) * (1.0 - np.exp(-t * 500.0)), wet=0.18, decay=0.32)


def synth_footstep_water():
    t = t_vec(0.46)
    noise = RNG.normal(0, 1, len(t))
    splash1 = bandpass(noise, 650, 4200) * np.exp(-t * 13.5) * (1.0 - np.exp(-t * 120.0))
    splash2 = bandpass(RNG.normal(0, 1, len(t)), 1400, 6500) * np.exp(-((t - 0.065) ** 2) / 0.0028) * 0.72
    plop = np.sin(2.0 * np.pi * (160.0 + 210.0 * t) * t) * np.exp(-t * 24.0) * 0.52
    droplets = np.sin(2.0 * np.pi * (780.0 + 620.0 * np.sin(t * 95.0)) * t) * np.exp(-((t - 0.14) ** 2) / 0.004) * 0.18
    return cavern_reverb(splash1 + splash2 + plop + droplets, wet=0.28, decay=0.40)


def synth_footstep_grate():
    t = t_vec(0.42)
    modes = [(312.0, 16.0, 0.75), (684.0, 20.0, 0.55), (1245.0, 24.0, 0.42), (1890.0, 32.0, 0.25), (2610.0, 42.0, 0.18)]
    ring = sum(a * np.sin(2.0 * np.pi * f * t) * np.exp(-t * d) for f, d, a in modes)
    clank = bandpass(RNG.normal(0, 1, len(t)), 800, 5200) * np.exp(-t * 58.0) * 0.65
    hollow = np.sin(2.0 * np.pi * 128.0 * t) * np.exp(-t * 18.0) * 0.6
    return cavern_reverb((ring + clank + hollow) * (1.0 - np.exp(-t * 600.0)), wet=0.30, decay=0.45)


def synth_nut_clink():
    # Double bounce hexagonal steel nut ringing on concrete
    t = t_vec(0.62)
    out = np.zeros_like(t)
    impacts = [(0.0, 1.0, 1.0), (0.145, 0.54, 1.07), (0.245, 0.24, 1.13)]
    freqs = [2840.0, 4390.0, 6120.0, 7850.0]
    for onset, amp, pitch in impacts:
        dt = t - onset
        mask = dt >= 0
        d = np.where(mask, dt, 0.0)
        hit = np.zeros_like(t)
        for idx, f in enumerate(freqs):
            hit += np.sin(2.0 * np.pi * f * pitch * d) * np.exp(-d * (19.0 + idx * 9.0)) * (0.65 / (idx + 1))
        trans = bandpass(RNG.normal(0, 1, len(t)), 2200, 8800) * np.exp(-d * 180.0) * 0.45
        out += np.where(mask, (hit + trans) * amp, 0.0)
    return cavern_reverb(out, wet=0.35, decay=0.48)


def synth_breaker_pull():
    t = t_vec(1.15)
    # Heavy mechanical lever clunk
    clunk = np.sin(2.0 * np.pi * (145.0 * np.exp(-t * 18.0) + 55.0) * t) * np.exp(-t * 24.0) * 1.1
    metal_snap = bandpass(RNG.normal(0, 1, len(t)), 900, 4600) * np.exp(-t * 70.0) * 0.9
    # Second spring latch snap at 0.14s
    d2 = np.maximum(0.0, t - 0.14)
    latch = np.where(t >= 0.14, np.sin(2.0 * np.pi * 420.0 * d2) * np.exp(-d2 * 45.0) * 0.65 + bandpass(RNG.normal(0, 1, len(t)), 1500, 6000) * np.exp(-d2 * 90.0) * 0.55, 0.0)
    # Electrical relay hum kick-in
    d3 = np.maximum(0.0, t - 0.18)
    hum_env = np.where(t >= 0.18, (1.0 - np.exp(-d3 * 16.0)) * np.exp(-d3 * 1.8), 0.0)
    hum = (0.55 * np.sin(2.0 * np.pi * 100.0 * t) + 0.32 * np.sin(2.0 * np.pi * 200.0 * t) + 0.18 * np.sin(2.0 * np.pi * 300.0 * t)) * hum_env
    buzz = bandpass(RNG.normal(0, 1, len(t)), 1200, 5800) * np.exp(-((t - 0.21) ** 2) / 0.0025) * 0.42
    return cavern_reverb(soft_clip(clunk + metal_snap + latch + hum + buzz, 1.4), wet=0.30, decay=0.45)


def synth_power_surge_alarm():
    t = t_vec(3.4)
    # Deep industrial bunker klaxon + dissonant brass chord + rising power sweep
    sweep = 65.0 + 185.0 * (t / 3.4) ** 1.4
    sweep_sig = np.sin(2.0 * np.pi * np.cumsum(sweep) / SR) * np.minimum(1.0, t * 2.5) * np.exp(-t * 0.35) * 0.42
    horn_lfo = 0.5 + 0.5 * np.sin(2.0 * np.pi * 1.4 * t - np.pi * 0.5)
    horn = (
        np.sin(2.0 * np.pi * 164.8 * t)
        + 0.72 * np.sin(2.0 * np.pi * 233.1 * t)
        + 0.55 * np.sin(2.0 * np.pi * 311.1 * t)
        + 0.35 * np.sin(2.0 * np.pi * 493.9 * t)
    )
    horn = soft_clip(horn * 0.42, 2.2) * (0.28 + 0.72 * horn_lfo)
    env = np.minimum(1.0, t * 5.0) * np.clip((3.4 - t) / 0.65, 0.0, 1.0)
    return cavern_reverb((horn + sweep_sig) * env, wet=0.42, decay=0.55)


def synth_locker_creak():
    t = t_vec(0.95)
    # Slow rusty metallic hinge groan (FM + stick-slip pulses)
    rate = 26.0 + 18.0 * np.sin(2.0 * np.pi * 1.35 * t) + 12.0 * t
    mod = np.sin(2.0 * np.pi * np.cumsum(rate) / SR)
    carrier_f = 285.0 + 115.0 * np.sin(2.0 * np.pi * 0.9 * t) + 45.0 * mod
    groan = np.sin(2.0 * np.pi * np.cumsum(carrier_f) / SR)
    groan = bandpass(soft_clip(groan, 2.4), 320, 2100)
    env = np.sin(np.pi * np.clip(t / 0.76, 0.0, 1.0)) ** 0.7
    # Soft door latch clink near end
    d = np.maximum(0.0, t - 0.74)
    latch = np.where(t >= 0.74, (np.sin(2.0 * np.pi * 540.0 * d) + 0.4 * np.sin(2.0 * np.pi * 1120.0 * d)) * np.exp(-d * 48.0) * 0.6, 0.0)
    return cavern_reverb(groan * env * 0.75 + latch, wet=0.30, decay=0.42)


def synth_elevator_bell():
    t = t_vec(2.3)
    # Haunting slightly detuned freight elevator brass bell
    partials = [(662.0, 1.4, 0.85), (667.5, 1.7, 0.35), (1328.0, 2.4, 0.45), (1992.0, 3.6, 0.28), (2710.0, 5.2, 0.16)]
    bell = sum(a * np.sin(2.0 * np.pi * f * t) * np.exp(-t * d) for f, d, a in partials)
    ping = bandpass(RNG.normal(0, 1, len(t)), 2000, 6500) * np.exp(-t * 140.0) * 0.32
    return cavern_reverb((bell + ping) * (1.0 - np.exp(-t * 600.0)), wet=0.52, decay=0.60)


def synth_elevator_doors():
    t = t_vec(2.2)
    # Heavy hydraulic rumble + steel scraping slide + end stop thud
    rumble = simple_lowpass(RNG.normal(0, 1, len(t)), 160.0) * 1.4
    motor = (np.sin(2.0 * np.pi * 58.0 * t) + 0.45 * np.sin(2.0 * np.pi * 116.0 * t)) * 0.38
    scrape = bandpass(RNG.normal(0, 1, len(t)), 580, 2400) * (0.55 + 0.35 * np.sin(2.0 * np.pi * 5.2 * t)) * 0.42
    env = np.minimum(1.0, t / 0.2) * np.clip((2.05 - t) / 0.35, 0.0, 1.0)
    d = np.maximum(0.0, t - 1.78)
    clunk = np.where(t >= 1.78, np.sin(2.0 * np.pi * 78.0 * d) * np.exp(-d * 18.0) * 0.95 + bandpass(RNG.normal(0, 1, len(t)), 400, 1800) * np.exp(-d * 35.0) * 0.55, 0.0)
    return cavern_reverb((rumble + motor + scrape) * env + clunk, wet=0.35, decay=0.46)


def synth_monster_stomp():
    t = t_vec(0.56)
    # Deep sub-bass organic heavy footfall + unsettling chitin/bone click
    sub = np.sin(2.0 * np.pi * (82.0 * np.exp(-t * 11.0) + 28.0) * t) * np.exp(-t * 10.5) * 1.25
    thump = simple_lowpass(RNG.normal(0, 1, len(t)), 240.0) * np.exp(-t * 18.0) * 0.9
    click = bandpass(RNG.normal(0, 1, len(t)), 1600, 4800) * np.exp(-((t - 0.035) ** 2) / 0.00045) * 0.55
    return cavern_reverb(soft_clip(sub + thump + click, 1.7), wet=0.38, decay=0.48)


def synth_monster_screech():
    t = t_vec(1.75)
    # Terrifying multi-oscillator distorted acoustic-dish shriek + guttural sub roar
    f1 = 520.0 + 1350.0 * np.exp(-t * 2.4) + 190.0 * np.sin(2.0 * np.pi * 17.5 * t)
    f2 = 640.0 + 980.0 * np.exp(-t * 1.8) - 140.0 * np.sin(2.0 * np.pi * 23.0 * t)
    f3 = 1850.0 + 1150.0 * np.sin(2.0 * np.pi * 8.2 * t)
    shriek = (
        np.sin(2.0 * np.pi * np.cumsum(f1) / SR) * 0.55
        + np.sin(2.0 * np.pi * np.cumsum(f2) / SR) * 0.45
        + np.sin(2.0 * np.pi * np.cumsum(f3) / SR) * 0.28
    )
    rasp = bandpass(RNG.normal(0, 1, len(t)), 1100, 6200) * 0.65
    roar = simple_lowpass(np.sin(2.0 * np.pi * 72.0 * t) + 0.6 * np.sin(2.0 * np.pi * 103.0 * t), 280.0) * 0.72
    env = np.minimum(1.0, t / 0.06) * np.exp(-t * 1.15) * np.clip((1.75 - t) / 0.25, 0.0, 1.0)
    distorted = soft_clip((shriek + rasp + roar) * 1.15, 2.8)
    return cavern_reverb(distorted * env, wet=0.45, decay=0.56)


def synth_ambient_drone():
    # 8.0s seamlessly loopable dark bunker sub-drone + metallic groan + distant drips
    dur = 8.0
    t = t_vec(dur)
    # Integer cycles in 8.0s guarantee mathematically seamless looping
    sub = (
        0.55 * np.sin(2.0 * np.pi * 38.0 * t)
        + 0.36 * np.sin(2.0 * np.pi * 57.0 * t + 0.8)
        + 0.22 * np.sin(2.0 * np.pi * 76.0 * t + 2.1)
    )
    air = simple_lowpass(RNG.normal(0, 1, len(t)), 190.0) * 0.28
    # Slow breathing hull resonance
    breath = 0.62 + 0.38 * np.sin(2.0 * np.pi * (2.0 / dur) * t)
    groan = np.sin(2.0 * np.pi * (96.0 + 3.0 * np.sin(2.0 * np.pi * (1.0 / dur) * t)) * t) * 0.14
    # Two distant haunting water drips inside cavern
    drips = np.zeros_like(t)
    for onset, base_f in [(2.1, 1280.0), (5.7, 1520.0)]:
        d = t - onset
        m = (d >= 0.0) & (d < 0.28)
        dd = np.where(m, d, 0.0)
        drip_f = base_f + 420.0 * (1.0 - np.exp(-dd * 22.0))
        drips += np.where(m, np.sin(2.0 * np.pi * drip_f * dd) * np.exp(-dd * 26.0) * 0.16, 0.0)

    raw = (sub + air) * breath + groan + drips
    # Crossfade wrap tail into head so loop boundary is completely click-free
    fade_len = int(SR * 0.5)
    head = raw[:fade_len]
    tail = raw[-fade_len:]
    alpha = np.linspace(0.0, 1.0, fade_len)
    result = raw[:-fade_len].copy()
    result[:fade_len] = tail * (1.0 - alpha) + head * alpha
    return result


def synth_monster_breath_loop():
    # 4.8s seamless wet raspy guttural breathing + unsettling throat rattle loop
    dur = 4.8
    t = t_vec(dur)
    cyc = 2.0 * np.pi * (2.0 / dur) * t  # 2 breaths per loop
    inhale = np.clip(np.sin(cyc), 0.0, 1.0) ** 1.4
    exhale = np.clip(-np.sin(cyc), 0.0, 1.0) ** 1.15
    noise_in = bandpass(RNG.normal(0, 1, len(t)), 280, 1650) * inhale * 0.55
    noise_out = bandpass(RNG.normal(0, 1, len(t)), 140, 1100) * exhale * 0.72
    rattle_mod = 0.5 + 0.5 * np.sin(2.0 * np.pi * 24.0 * t + 1.5 * np.sin(2.0 * np.pi * 5.0 * t))
    rattle = simple_lowpass(np.sin(2.0 * np.pi * 64.0 * t) * rattle_mod, 240.0) * (inhale * 0.38 + exhale * 0.55)
    raw = soft_clip(noise_in + noise_out + rattle, 1.65)
    fade_len = int(SR * 0.35)
    head = raw[:fade_len]
    tail = raw[-fade_len:]
    alpha = np.linspace(0.0, 1.0, fade_len)
    out = raw[:-fade_len].copy()
    out[:fade_len] = tail * (1.0 - alpha) + head * alpha
    return out


def synth_monster_echolocate_click():
    # Rapid eerie organic bone-clicking echolocation burst
    t = t_vec(1.15)
    out = np.zeros_like(t)
    onsets = [0.02, 0.085, 0.145, 0.22, 0.31, 0.38, 0.44, 0.56, 0.65, 0.78]
    for idx, onset in enumerate(onsets):
        dt = np.maximum(0.0, t - onset)
        mask = t >= onset
        f = 1850.0 + (idx % 3) * 520.0
        click = np.sin(2.0 * np.pi * f * dt) * np.exp(-dt * 190.0) * 0.85
        snap = bandpass(RNG.normal(0, 1, len(t)), 1200, 6800) * np.exp(-dt * 260.0) * 0.65
        amp = 0.95 - idx * 0.055
        out += np.where(mask, (click + snap) * amp, 0.0)
    return cavern_reverb(soft_clip(out, 1.8), wet=0.45, decay=0.52)


def synth_monster_claw_scrape():
    # Harsh chitinous claw scraping slowly across wet concrete & steel
    t = t_vec(1.25)
    f1 = 1480.0 + 420.0 * np.sin(2.0 * np.pi * 2.1 * t) + 180.0 * np.sin(2.0 * np.pi * 19.0 * t)
    f2 = 2290.0 - 310.0 * t + 140.0 * np.sin(2.0 * np.pi * 13.0 * t)
    tone = (np.sin(2.0 * np.pi * np.cumsum(f1) / SR) * 0.4 + np.sin(2.0 * np.pi * np.cumsum(f2) / SR) * 0.35)
    grit = bandpass(RNG.normal(0, 1, len(t)), 1600, 7400) * 0.78
    env = np.sin(np.pi * np.clip(t / 1.15, 0.0, 1.0)) ** 0.65
    return cavern_reverb(soft_clip((tone + grit) * env, 2.2), wet=0.38, decay=0.48)


def synth_monster_attack_slash():
    # Explosive double-claw swipe + wet tear crunch + sub-bass impact
    t = t_vec(0.88)
    whoosh1 = bandpass(RNG.normal(0, 1, len(t)), 420, 4800) * np.exp(-((t - 0.07) ** 2) / 0.0022) * 1.1
    whoosh2 = bandpass(RNG.normal(0, 1, len(t)), 680, 5600) * np.exp(-((t - 0.21) ** 2) / 0.0028) * 0.95
    sub1 = np.sin(2.0 * np.pi * (120.0 * np.exp(-t * 14.0) + 34.0) * t) * np.exp(-t * 11.0) * 1.3
    d2 = np.maximum(0.0, t - 0.19)
    crunch = np.where(t >= 0.19, bandpass(RNG.normal(0, 1, len(t)), 850, 5200) * np.exp(-d2 * 28.0) * 0.95, 0.0)
    return cavern_reverb(soft_clip(whoosh1 + whoosh2 + sub1 + crunch, 2.4), wet=0.34, decay=0.46)


SYNTHS = [
    ("sonar_ping.wav", synth_sonar_ping),
    ("footstep_concrete.wav", synth_footstep_concrete),
    ("footstep_water.wav", synth_footstep_water),
    ("footstep_grate.wav", synth_footstep_grate),
    ("nut_clink.wav", synth_nut_clink),
    ("breaker_pull.wav", synth_breaker_pull),
    ("power_surge_alarm.wav", synth_power_surge_alarm),
    ("locker_creak.wav", synth_locker_creak),
    ("elevator_bell.wav", synth_elevator_bell),
    ("elevator_doors.wav", synth_elevator_doors),
    ("monster_stomp.wav", synth_monster_stomp),
    ("monster_screech.wav", synth_monster_screech),
    ("monster_breath_loop.wav", synth_monster_breath_loop),
    ("monster_echolocate_click.wav", synth_monster_echolocate_click),
    ("monster_claw_scrape.wav", synth_monster_claw_scrape),
    ("monster_attack_slash.wav", synth_monster_attack_slash),
    ("ambient_drone.wav", synth_ambient_drone),
]


def main():
    print(f"Synthesizing {len(SYNTHS)} procedural horror SFX to {OUT_DIR} ...")
    for name, fn in SYNTHS:
        sig = fn()
        dur = write_wav(name, sig)
        print(f"  [OK] {name:<26} {dur:.2f}s  ({len(sig)} samples)")
    print("Done.")


if __name__ == "__main__":
    main()
