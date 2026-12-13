"""
Live2dMaker — Copyright-Free 144 BPM Genki Kawaii-Pop BGM & Beat-Synced SFX Synthesizer.

Produces a punchy, joyful, bouncy stereo WAV inspired by cute anime BGM
("The Doodle Song" playful pizzicato bounce x "Sweetie Girl" sparkly kawaii-pop vibe),
locked strictly to 144.0 BPM so that at 60 FPS:
    1 beat = 25.0000 frames (0.416667 s)
    1 bar  = 100.0000 frames (1.666667 s)
   18 bars = 1800 frames (30.000000 s exact!)

Also bakes timeline-aligned anime UI sound effects (bubble pops, halftone whooshes,
sparkle chimes, expression dings) directly into the stereo master.
"""

from __future__ import annotations

import argparse
import math
import wave
from pathlib import Path

import numpy as np
from scipy.signal import butter, lfilter

SR = 48000
BPM = 144.0
BEAT_SEC = 60.0 / BPM          # 0.4166666667 s (exact 25 frames @ 60 fps)
BAR_SEC = BEAT_SEC * 4.0       # 1.6666666667 s (exact 100 frames @ 60 fps)
TOTAL_BARS = 18
TOTAL_SEC = BAR_SEC * TOTAL_BARS  # 30.000000 s exact!
TOTAL_SAMPLES = int(round(TOTAL_SEC * SR))


def midi_to_hz(midi: float) -> float:
    return 440.0 * (2.0 ** ((midi - 69.0) / 12.0))


def _lowpass(x: np.ndarray, cutoff_hz: float, order: int = 2) -> np.ndarray:
    nyq = 0.5 * SR
    wn = min(0.95, max(0.001, cutoff_hz / nyq))
    b, a = butter(order, wn, btype="low")
    return lfilter(b, a, x)


def _highpass(x: np.ndarray, cutoff_hz: float, order: int = 2) -> np.ndarray:
    nyq = 0.5 * SR
    wn = min(0.95, max(0.001, cutoff_hz / nyq))
    b, a = butter(order, wn, btype="high")
    return lfilter(b, a, x)


def _bandpass(x: np.ndarray, lo_hz: float, hi_hz: float, order: int = 2) -> np.ndarray:
    nyq = 0.5 * SR
    lo = min(0.92, max(0.001, lo_hz / nyq))
    hi = min(0.96, max(lo + 0.01, hi_hz / nyq))
    b, a = butter(order, [lo, hi], btype="band")
    return lfilter(b, a, x)


def _add_stereo(buf: np.ndarray, sig: np.ndarray, start_sec: float, gain: float = 1.0, pan: float = 0.0) -> None:
    i0 = int(round(start_sec * SR))
    if i0 >= len(buf) or i0 + len(sig) <= 0:
        return
    s0 = max(0, -i0)
    d0 = max(0, i0)
    n = min(len(sig) - s0, len(buf) - d0)
    if n <= 0:
        return
    ang = (np.clip(pan, -1.0, 1.0) + 1.0) * 0.25 * math.pi
    gl = gain * math.cos(ang)
    gr = gain * math.sin(ang)
    chunk = sig[s0:s0 + n]
    buf[d0:d0 + n, 0] += chunk * gl
    buf[d0:d0 + n, 1] += chunk * gr


# =============================================================================
# Instruments
# =============================================================================

def synth_pizzicato(midi: float, dur: float = 0.26) -> np.ndarray:
    """Playful bouncy pizzicato string pluck ('Doodle Song' feel)."""
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float64) / SR
    f0 = midi_to_hz(midi)
    # Tiny upward-to-pitch pluck transient for cheeky cartoon elasticity
    freq = f0 * (1.0 + 0.016 * np.exp(-t * 95.0))
    phase = 2.0 * math.pi * np.cumsum(freq) / SR
    # Warm triangle + soft fundamental + subtle 2nd/3rd pluck harmonics
    tri = (2.0 / math.pi) * np.arcsin(np.sin(phase))
    wave_sig = 0.55 * np.sin(phase) + 0.34 * tri + 0.14 * np.sin(2.0 * phase) + 0.06 * np.sin(3.0 * phase)
    env = np.minimum(1.0, t / 0.004) * np.exp(-t * 11.5)
    out = _lowpass(wave_sig * env, min(4800.0, f0 * 5.2), order=2)
    return out


def synth_glockenspiel(midi: float, dur: float = 0.52) -> np.ndarray:
    """Sparkly cute glockenspiel / celesta bell ('Sweetie Girl' chime)."""
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float64) / SR
    f0 = midi_to_hz(midi)
    sig = (
        0.65 * np.sin(2.0 * math.pi * f0 * t) * np.exp(-t * 5.5)
        + 0.24 * np.sin(2.0 * math.pi * (f0 * 2.0) * t) * np.exp(-t * 10.5)
        + 0.12 * np.sin(2.0 * math.pi * (f0 * 3.005) * t) * np.exp(-t * 18.0)
        + 0.06 * np.sin(2.0 * math.pi * (f0 * 4.01) * t) * np.exp(-t * 28.0)
    )
    atk = np.minimum(1.0, t / 0.0025)
    return sig * atk


def synth_kawaii_lead(midi: float, dur: float = 0.24, scoop: float = 0.0) -> np.ndarray:
    """Sweet bubbly anime synth / soft chiptune square-bell lead."""
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float64) / SR
    f0 = midi_to_hz(midi)
    # Gentle vibrato + optional cute pitch scoop from below!
    vib = 1.0 + 0.0045 * np.sin(2.0 * math.pi * 6.2 * t) * np.minimum(1.0, t / 0.12)
    scoop_mul = 1.0 - scoop * 0.06 * np.exp(-t * 48.0)
    freq = f0 * vib * scoop_mul
    ph = 2.0 * math.pi * np.cumsum(freq) / SR
    # Smooth 28% pulse via Fourier sum (zero harsh aliasing) + bright sine sparkle
    pulse = np.zeros(n, dtype=np.float64)
    for k in range(1, 8):
        amp = (2.0 / (k * math.pi)) * math.sin(k * math.pi * 0.28)
        pulse += amp * np.sin(k * ph)
    sig = 0.56 * pulse + 0.44 * np.sin(ph) + 0.16 * np.sin(2.0 * ph) * np.exp(-t * 9.0)
    atk = np.minimum(1.0, t / 0.008)
    rel = np.clip((dur - t) / 0.035, 0.0, 1.0)
    env = atk * rel * (0.72 + 0.28 * np.exp(-t * 6.5))
    return _lowpass(sig * env, 5600.0, order=2)


def synth_epiano_chord(midis: list[float], dur: float = 0.42) -> np.ndarray:
    """Warm major-7th / 9th anime pop electric piano stab."""
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float64) / SR
    out = np.zeros(n, dtype=np.float64)
    for m in midis:
        f = midi_to_hz(m)
        tone = (
            0.70 * np.sin(2.0 * math.pi * f * t)
            + 0.22 * np.sin(2.0 * math.pi * 2.0 * f * t) * np.exp(-t * 7.0)
            + 0.08 * np.sin(2.0 * math.pi * 3.0 * f * t) * np.exp(-t * 14.0)
        )
        out += tone
    out /= max(1.0, math.sqrt(len(midis)))
    atk = np.minimum(1.0, t / 0.006)
    rel = np.clip((dur - t) / 0.045, 0.0, 1.0)
    env = atk * rel * np.exp(-t * 2.8)
    return _lowpass(out * env, 3800.0, order=2)


def synth_bouncy_bass(midi: float, dur: float = 0.19) -> np.ndarray:
    """Punchy kawaii future-pop octave synth bass."""
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float64) / SR
    f0 = midi_to_hz(midi)
    ph = 2.0 * math.pi * f0 * t
    saw = np.zeros(n, dtype=np.float64)
    for k in range(1, 7):
        saw += ((-1) ** (k + 1)) * (1.0 / k) * np.sin(k * ph)
    sig = 0.65 * np.sin(ph) + 0.35 * saw
    atk = np.minimum(1.0, t / 0.004)
    rel = np.clip((dur - t) / 0.025, 0.0, 1.0)
    env = atk * rel * (0.65 + 0.35 * np.exp(-t * 14.0))
    return _lowpass(sig * env, 920.0, order=2)


def synth_kick(dur: float = 0.18) -> np.ndarray:
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float64) / SR
    freq = 48.0 + 135.0 * np.exp(-t * 42.0)
    ph = 2.0 * math.pi * np.cumsum(freq) / SR
    body = np.sin(ph) * np.exp(-t * 16.0)
    click = np.sin(2.0 * math.pi * 1600.0 * t) * np.exp(-t * 160.0) * 0.25
    return np.tanh((body + click) * 1.45)


def synth_clap_snare(rng: np.random.Generator, dur: float = 0.17) -> np.ndarray:
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float64) / SR
    noise = rng.standard_normal(n)
    # 3-micro-tap layered handclap burst + snappy pop snare body
    clap_env = (
        np.exp(-np.maximum(0.0, t) * 45.0) * 0.65
        + np.where(t >= 0.010, np.exp(-np.maximum(0.0, t - 0.010) * 42.0), 0.0) * 0.75
        + np.where(t >= 0.021, np.exp(-np.maximum(0.0, t - 0.021) * 24.0), 0.0) * 0.95
    )
    clap = _bandpass(noise, 1050.0, 3800.0, order=2) * clap_env
    snare_body = np.sin(2.0 * math.pi * (210.0 + 70.0 * np.exp(-t * 50.0)) * t) * np.exp(-t * 28.0) * 0.42
    return (clap * 0.72 + snare_body) * np.minimum(1.0, t / 0.0015)


def synth_hihat(rng: np.random.Generator, open_hat: bool = False) -> np.ndarray:
    dur = 0.14 if open_hat else 0.055
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float64) / SR
    noise = rng.standard_normal(n)
    hh = _highpass(noise, 6800.0, order=2)
    env = np.exp(-t * (16.0 if open_hat else 62.0)) * np.minimum(1.0, t / 0.001)
    return hh * env


def synth_tom(freq_hi: float, freq_lo: float, dur: float = 0.16) -> np.ndarray:
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float64) / SR
    freq = freq_lo + (freq_hi - freq_lo) * np.exp(-t * 28.0)
    ph = 2.0 * math.pi * np.cumsum(freq) / SR
    return np.sin(ph) * np.exp(-t * 18.0)


# =============================================================================
# Cute Anime Motion-Graphics SFX
# =============================================================================

def sfx_bubble_pop(pitch_scale: float = 1.0) -> np.ndarray:
    """Cute cartoonish 'pop!' for sticker & text badge entrances."""
    dur = 0.095
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float64) / SR
    freq = (320.0 + 680.0 * (1.0 - np.exp(-t * 55.0))) * pitch_scale
    ph = 2.0 * math.pi * np.cumsum(freq) / SR
    env = np.minimum(1.0, t / 0.003) * np.exp(-t * 36.0)
    return (np.sin(ph) + 0.25 * np.sin(2.0 * ph)) * env


def sfx_whoosh(rng: np.random.Generator, dur: float = 0.24) -> np.ndarray:
    """Crisp anime halftone transition swoosh."""
    n = int(SR * dur)
    t = np.arange(n, dtype=np.float64) / SR
    noise = rng.standard_normal(n)
    # Dual-band sweep feel using crossfaded low + high bandpass filters
    lo = _bandpass(noise, 400.0, 1500.0, order=2)
    hi = _bandpass(noise, 1800.0, 6200.0, order=2)
    u = t / dur
    env = np.sin(math.pi * u) ** 1.6
    return (lo * (1.0 - u) + hi * u) * env


def sfx_sparkle_chime(base_midi: float = 84.0) -> np.ndarray:
    """Ascending sparkly pentatonic chime burst."""
    notes = [0, 2, 5, 7, 9, 12]
    step = 0.036
    total = step * len(notes) + 0.36
    out = np.zeros(int(SR * total), dtype=np.float64)
    for idx, semi in enumerate(notes):
        bell = synth_glockenspiel(base_midi + semi, dur=0.34)
        i0 = int(round(idx * step * SR))
        m = min(len(bell), len(out) - i0)
        out[i0:i0 + m] += bell[:m] * (0.62 + 0.06 * idx)
    return out


# =============================================================================
# Composition (18 Bars @ 144 BPM = 30.000s Exact)
# =============================================================================

CHORD_PROG = [
    # Bar 0..1: Intro Hook (Bbmaj7 -> C7)
    (46, [58, 62, 65, 69]),
    (48, [60, 64, 67, 70]),
    # Bar 2..5: Verse A — Macro Eyes + Lip-Sync (Bbmaj7 -> C7 -> Am7 -> Dm7)
    (46, [58, 62, 65, 69]),
    (48, [60, 64, 67, 70]),
    (45, [57, 60, 64, 67]),
    (50, [62, 65, 69, 72]),
    # Bar 6..9: Expression Montage Chorus (Gm7 -> C9 -> Fmaj7 -> F7)
    (43, [55, 58, 62, 65]),
    (48, [60, 64, 67, 70, 74]),
    (41, [57, 60, 64, 65]),
    (41, [57, 60, 63, 65]),
    # Bar 10..13: Paint + OBS Setup Groove (Bbmaj7 -> C7 -> Am7 -> Dm7)
    (46, [58, 62, 65, 69]),
    (48, [60, 64, 67, 70]),
    (45, [57, 60, 64, 67]),
    (50, [62, 65, 69, 72]),
    # Bar 14..16: Live OBS + 4 Languages Climax (Gm7 -> C9 -> Fmaj7)
    (43, [55, 58, 62, 65]),
    (48, [60, 64, 67, 70, 74]),
    (41, [57, 60, 64, 69]),
    # Bar 17: Grand Finale Tag (C9 -> Fmaj9 resolve!)
    (41, [57, 60, 64, 67, 72]),
]

# Catchy syncopated Genki Melody per bar: list of (beat_offset, midi_note, dur_beats, scoop)
# Key: F Major (F5=77, G5=79, A5=81, Bb5=82, C6=84, D6=86, E6=88, F6=89)
MELODY_BARS = [
    # Bar 0 (Intro bounce)
    [(0.0, 77, 0.45, 0.4), (0.5, 81, 0.45, 0.0), (1.0, 84, 0.45, 0.0), (1.5, 86, 0.5, 0.3), (2.5, 84, 0.45, 0.0), (3.0, 81, 0.45, 0.0), (3.5, 79, 0.45, 0.0)],
    # Bar 1 (Intro pickup -> drop!)
    [(0.0, 79, 0.45, 0.0), (0.5, 82, 0.45, 0.0), (1.0, 84, 0.75, 0.4), (2.0, 86, 0.45, 0.0), (2.5, 84, 0.45, 0.0), (3.0, 82, 0.45, 0.0), (3.5, 81, 0.45, 0.0)],
    # Bar 2 (Macro Eyes hook A)
    [(0.0, 81, 0.5, 0.5), (0.75, 82, 0.45, 0.0), (1.5, 84, 0.5, 0.0), (2.0, 86, 0.7, 0.4), (3.0, 84, 0.45, 0.0), (3.5, 81, 0.45, 0.0)],
    # Bar 3
    [(0.0, 79, 0.5, 0.0), (0.5, 81, 0.5, 0.0), (1.0, 82, 0.75, 0.3), (2.0, 84, 0.45, 0.0), (2.5, 82, 0.45, 0.0), (3.0, 81, 0.45, 0.0), (3.5, 79, 0.45, 0.0)],
    # Bar 4 (Lip-Sync playful staccato!)
    [(0.0, 84, 0.45, 0.5), (0.5, 81, 0.45, 0.0), (1.0, 79, 0.45, 0.0), (1.5, 81, 0.45, 0.0), (2.0, 84, 0.5, 0.0), (2.5, 88, 0.5, 0.4), (3.25, 86, 0.6, 0.0)],
    # Bar 5
    [(0.0, 86, 0.45, 0.0), (0.5, 84, 0.45, 0.0), (1.0, 81, 0.5, 0.0), (1.5, 77, 0.45, 0.0), (2.0, 79, 0.45, 0.0), (2.5, 81, 0.45, 0.0), (3.0, 82, 0.45, 0.0), (3.5, 84, 0.45, 0.3)],
    # Bar 6 (Expression Montage Chorus — bright high melody!)
    [(0.0, 86, 0.55, 0.6), (0.75, 84, 0.4, 0.0), (1.5, 82, 0.5, 0.0), (2.0, 81, 0.5, 0.0), (2.5, 82, 0.45, 0.0), (3.0, 84, 0.45, 0.0), (3.5, 86, 0.45, 0.0)],
    # Bar 7
    [(0.0, 88, 0.55, 0.5), (0.75, 86, 0.4, 0.0), (1.5, 84, 0.5, 0.0), (2.0, 82, 0.45, 0.0), (2.5, 84, 0.45, 0.0), (3.0, 86, 0.45, 0.0), (3.5, 88, 0.45, 0.4)],
    # Bar 8 (Joyful Peak F6!)
    [(0.0, 89, 0.85, 0.6), (1.0, 88, 0.45, 0.0), (1.5, 86, 0.45, 0.0), (2.0, 84, 0.55, 0.0), (2.75, 81, 0.45, 0.0), (3.5, 84, 0.45, 0.0)],
    # Bar 9
    [(0.0, 86, 0.5, 0.4), (0.5, 84, 0.45, 0.0), (1.0, 81, 0.5, 0.0), (1.5, 84, 0.45, 0.0), (2.0, 82, 0.5, 0.0), (2.5, 81, 0.45, 0.0), (3.0, 79, 0.45, 0.0), (3.5, 77, 0.45, 0.0)],
    # Bar 10 (Paint & Halftone bouncy doodle riff!)
    [(0.0, 82, 0.45, 0.5), (0.5, 81, 0.45, 0.0), (1.0, 82, 0.45, 0.0), (1.5, 86, 0.5, 0.4), (2.0, 84, 0.45, 0.0), (2.5, 82, 0.45, 0.0), (3.0, 81, 0.45, 0.0), (3.5, 79, 0.45, 0.0)],
    # Bar 11
    [(0.0, 84, 0.5, 0.4), (0.5, 82, 0.45, 0.0), (1.0, 84, 0.5, 0.0), (1.5, 88, 0.5, 0.4), (2.0, 86, 0.45, 0.0), (2.5, 84, 0.45, 0.0), (3.0, 82, 0.45, 0.0), (3.5, 81, 0.45, 0.0)],
    # Bar 12 (OBS Streamer Showcase — confident upbeat hook!)
    [(0.0, 84, 0.55, 0.5), (0.75, 86, 0.45, 0.0), (1.5, 88, 0.55, 0.4), (2.25, 84, 0.45, 0.0), (3.0, 81, 0.45, 0.0), (3.5, 84, 0.45, 0.0)],
    # Bar 13
    [(0.0, 86, 0.55, 0.4), (0.75, 84, 0.45, 0.0), (1.5, 81, 0.55, 0.0), (2.0, 82, 0.45, 0.0), (2.5, 84, 0.45, 0.0), (3.0, 86, 0.45, 0.0), (3.5, 88, 0.45, 0.4)],
    # Bar 14 (OBS Live Desk & 4-Language Climax!)
    [(0.0, 86, 0.45, 0.5), (0.5, 89, 0.55, 0.4), (1.25, 86, 0.45, 0.0), (2.0, 84, 0.45, 0.0), (2.5, 86, 0.45, 0.0), (3.0, 88, 0.45, 0.0), (3.5, 89, 0.45, 0.4)],
    # Bar 15
    [(0.0, 91, 0.55, 0.5), (0.75, 89, 0.45, 0.0), (1.5, 88, 0.5, 0.0), (2.0, 86, 0.45, 0.0), (2.5, 84, 0.45, 0.0), (3.0, 86, 0.45, 0.0), (3.5, 88, 0.45, 0.4)],
    # Bar 16 (Pre-finale bright lift)
    [(0.0, 89, 0.85, 0.6), (1.0, 86, 0.45, 0.0), (1.5, 84, 0.45, 0.0), (2.0, 81, 0.45, 0.0), (2.5, 84, 0.45, 0.0), (3.0, 86, 0.45, 0.0), (3.5, 88, 0.45, 0.4)],
    # Bar 17 (Grand Finale fanfare resolve!)
    [(0.0, 89, 1.35, 0.6), (1.5, 84, 0.4, 0.0), (2.0, 89, 1.6, 0.5)],
]


def generate_genki_bgm(out_wav: Path, seed: int = 2026) -> Path:
    rng = np.random.default_rng(seed)
    mix = np.zeros((TOTAL_SAMPLES, 2), dtype=np.float64)
    reverb_send = np.zeros((TOTAL_SAMPLES, 2), dtype=np.float64)

    kick_sample = synth_kick()
    clap_sample = synth_clap_snare(rng)
    hh_closed = synth_hihat(rng, False)
    hh_open = synth_hihat(rng, True)
    tom_hi = synth_tom(310.0, 155.0)
    tom_mid = synth_tom(240.0, 118.0)
    tom_lo = synth_tom(185.0, 92.0)

    for bar in range(TOTAL_BARS):
        bar_t = bar * BAR_SEC
        bass_root, chord_notes = CHORD_PROG[bar]
        is_finale = (bar == TOTAL_BARS - 1)
        is_chorus = (6 <= bar <= 9) or (12 <= bar <= 16)

        # 1. Playful Pizzicato Pluck Arpeggios ("The Doodle Song" bounce!)
        if not is_finale:
            pizz_pat = [0, 2, 1, 3, 2, 0, 3, 1]
            for step, cidx in enumerate(pizz_pat):
                note = chord_notes[cidx % len(chord_notes)] + (12 if step in (3, 7) else 0)
                t0 = bar_t + step * 0.5 * BEAT_SEC
                pan = -0.45 if (step % 2 == 0) else 0.45
                sig = synth_pizzicato(note, dur=0.22)
                g = 0.24 if is_chorus else 0.29
                _add_stereo(mix, sig, t0, gain=g, pan=pan)
                _add_stereo(reverb_send, sig, t0, gain=g * 0.28, pan=-pan * 0.5)
        else:
            # Finale sparkling harp/pizzicato run on beat 0..2
            run_notes = [65, 69, 72, 74, 77, 81, 84, 89]
            for idx, m in enumerate(run_notes):
                sig = synth_pizzicato(m, dur=0.35)
                _add_stereo(mix, sig, bar_t + idx * 0.055, gain=0.26, pan=-0.5 + idx * 0.14)
                _add_stereo(reverb_send, sig, bar_t + idx * 0.055, gain=0.14, pan=0.0)

        # 2. Warm Major-7th Electric Piano Chord Stabs
        stab_beats = [0.0, 1.5, 2.5] if not is_finale else [0.0, 2.0]
        for sb in stab_beats:
            dur = (1.6 if is_finale else 0.45) * BEAT_SEC
            sig = synth_epiano_chord(chord_notes, dur=dur)
            _add_stereo(mix, sig, bar_t + sb * BEAT_SEC, gain=0.20, pan=-0.22 if sb == 0.0 else 0.22)

        # 3. Bouncy Octave Synth Bass
        if not is_finale:
            bass_pat = [
                (0.0, 0), (0.5, 12), (1.0, 0), (1.5, 12),
                (2.0, 0), (2.5, 12), (3.0, 7), (3.5, 12),
            ]
            for boff, oct_off in bass_pat:
                sig = synth_bouncy_bass(bass_root + oct_off, dur=0.19)
                g = 0.34 if boff in (0.0, 2.0) else 0.25
                _add_stereo(mix, sig, bar_t + boff * BEAT_SEC, gain=g, pan=0.0)
        else:
            _add_stereo(mix, synth_bouncy_bass(41, dur=0.8), bar_t + 0.0, gain=0.36, pan=0.0)
            _add_stereo(mix, synth_bouncy_bass(53, dur=1.2), bar_t + 2.0 * BEAT_SEC, gain=0.34, pan=0.0)

        # 4. Sparkly Kawaii Lead + Glockenspiel Double
        for boff, midi, d_beats, scoop in MELODY_BARS[bar]:
            t0 = bar_t + boff * BEAT_SEC
            dur_s = max(0.14, d_beats * BEAT_SEC)
            lead = synth_kawaii_lead(midi, dur=dur_s, scoop=scoop)
            glock = synth_glockenspiel(midi + (12 if is_chorus and midi < 85 else 0), dur=dur_s + 0.16)
            _add_stereo(mix, lead, t0, gain=0.29 if is_chorus else 0.24, pan=0.12)
            _add_stereo(mix, glock, t0, gain=0.19, pan=-0.28)
            _add_stereo(reverb_send, lead, t0, gain=0.11, pan=-0.35)
            _add_stereo(reverb_send, glock, t0, gain=0.16, pan=0.35)

        # 5. Crisp Genki Percussion (Kick, Clap/Snare, 16th Hi-Hat Groove, Transition Fills)
        if not is_finale:
            # Four-on-the-floor / energetic J-pop kick
            kick_beats = [0.0, 1.5, 2.0, 3.0] if is_chorus else [0.0, 2.0, 3.5]
            for kb in kick_beats:
                _add_stereo(mix, kick_sample, bar_t + kb * BEAT_SEC, gain=0.52, pan=0.0)
            # Snappy clap/snare on 2 & 4
            for cb in (1.0, 3.0):
                _add_stereo(mix, clap_sample, bar_t + cb * BEAT_SEC, gain=0.38, pan=0.05)
            # 16th hi-hats
            for h16 in range(16):
                t_h = bar_t + h16 * 0.25 * BEAT_SEC
                is_open = (h16 in (6, 14)) and is_chorus
                vel = [0.16, 0.06, 0.13, 0.08][h16 % 4]
                _add_stereo(mix, hh_open if is_open else hh_closed, t_h, gain=vel, pan=-0.18 if h16 % 2 == 0 else 0.22)
            # Energetic tom fills right before major scene drops!
            if bar in (1, 5, 9, 13, 16):
                _add_stereo(mix, tom_hi, bar_t + 3.00 * BEAT_SEC, gain=0.36, pan=-0.35)
                _add_stereo(mix, tom_mid, bar_t + 3.25 * BEAT_SEC, gain=0.38, pan=0.0)
                _add_stereo(mix, tom_lo, bar_t + 3.50 * BEAT_SEC, gain=0.42, pan=0.35)
                _add_stereo(mix, clap_sample, bar_t + 3.75 * BEAT_SEC, gain=0.35, pan=0.0)
        else:
            # Final celebratory double-hit on beats 0 & 2
            _add_stereo(mix, kick_sample, bar_t + 0.0, gain=0.52, pan=0.0)
            _add_stereo(mix, hh_open, bar_t + 0.0, gain=0.22, pan=0.2)
            _add_stereo(mix, kick_sample, bar_t + 2.0 * BEAT_SEC, gain=0.55, pan=0.0)
            _add_stereo(mix, clap_sample, bar_t + 2.0 * BEAT_SEC, gain=0.40, pan=0.0)

    # 6. Beat-Synced Motion-Graphics SFX (locked to exact scene cuts & sticker pops!)
    # Scene Halftone Wipes (lead 0.14s into cut bars: 2, 4, 6, 9, 11, 15, 17)
    whoosh_bars = [2, 4, 6, 9, 11, 15, 17]
    for wb in whoosh_bars:
        _add_stereo(mix, sfx_whoosh(rng, 0.22), wb * BAR_SEC - 0.14, gain=0.30, pan=-0.15 if wb % 2 == 0 else 0.15)

    # Cute Pop! SFX on feature pop-up text stickers & expression switches
    pop_times_beats = [
        1.0, 2.0,                    # Title & subtitle sticker pops
        8.5, 10.0,                   # Jelly Eyes callout pops
        16.5, 18.0, 20.0,            # A-I-U-E-O vowel & hair pops
        24.0, 26.0, 28.0, 30.0, 32.0, 34.0,  # Rapid-fire Ctrl+1..8 expression pops!
        37.0, 40.0,                  # Browser Paint & Halftone pops
        45.0, 48.0, 52.0, 56.0,      # OBS Setup step pops
        60.5, 62.0, 64.0, 66.0,      # 4 Languages EN/JA/ZH/KO pill pops!
    ]
    for idx, bt in enumerate(pop_times_beats):
        pitch = 0.92 + (idx % 5) * 0.08
        _add_stereo(mix, sfx_bubble_pop(pitch), bt * BEAT_SEC, gain=0.24, pan=-0.25 if idx % 2 == 0 else 0.25)

    # Sparkle Chimes on Hero Reveal, Macro Eyes, OBS Live Reveal, and Grand Finale!
    for sc_bar, base_m in [(0, 81), (2, 84), (13, 86), (17, 84)]:
        chime = sfx_sparkle_chime(base_m)
        _add_stereo(mix, chime, sc_bar * BAR_SEC + 0.02, gain=0.22, pan=0.0)
        _add_stereo(reverb_send, chime, sc_bar * BAR_SEC + 0.02, gain=0.14, pan=0.0)

    # 7. Silky Stereo Ping-Pong Delay / Short Room Shimmer on Reverb Bus
    delay_l = int(round(0.375 * BEAT_SEC * SR))  # dotted 16th / 8th shimmer
    delay_r = int(round(0.500 * BEAT_SEC * SR))
    wet = np.zeros_like(mix)
    wet[delay_l:, 0] += reverb_send[:-delay_l, 1] * 0.38
    wet[delay_r:, 1] += reverb_send[:-delay_r, 0] * 0.34
    if delay_l * 2 < TOTAL_SAMPLES:
        wet[delay_l * 2:, 0] += reverb_send[:-delay_l * 2, 0] * 0.16
        wet[delay_l * 2:, 1] += reverb_send[:-delay_l * 2, 1] * 0.14
    mix += wet

    # 8. Clean Mastering Bus (32 Hz HPF, soft-knee warmth limiter, crisp fade-out tail)
    mix[:, 0] = _highpass(mix[:, 0], 32.0, order=2)
    mix[:, 1] = _highpass(mix[:, 1], 32.0, order=2)
    # Soft-clipping warmth limiter
    rms = float(np.sqrt(np.mean(mix ** 2)) + 1e-9)
    target_rms = 0.21
    mix *= min(2.2, target_rms / rms)
    mix = np.tanh(mix * 1.15) / math.tanh(1.15)
    peak = float(np.max(np.abs(mix)) + 1e-9)
    mix *= (0.91 / peak)

    # Clean 12ms fade-in and 220ms fade-out so loop/end never clicks
    fi = int(0.012 * SR)
    fo = int(0.220 * SR)
    mix[:fi] *= np.linspace(0.0, 1.0, fi)[:, None]
    mix[-fo:] *= np.linspace(1.0, 0.0, fo)[:, None]

    pcm = np.clip(np.round(mix * 32767.0), -32767, 32767).astype("<i2")
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())

    print(
        f"Generated 144 BPM Genki Kawaii BGM -> {out_wav} "
        f"({TOTAL_SEC:.2f}s, {TOTAL_BARS} bars, 48kHz stereo, peak={np.max(np.abs(mix)):.3f})"
    )
    return out_wav


def main() -> None:
    ap = argparse.ArgumentParser(description="Synthesize 144 BPM Genki Kawaii-Pop BGM + SFX WAV")
    ap.add_argument(
        "--out",
        default="projects/deepseek_whale_maid/export/DeepSeekMaid_BOOTH_Showcase/bgm_genki_144bpm.wav",
        help="Output stereo WAV path",
    )
    ap.add_argument("--seed", type=int, default=2026)
    args = ap.parse_args()
    generate_genki_bgm(Path(args.out), seed=args.seed)


if __name__ == "__main__":
    main()
