#!/usr/bin/env python3
"""
FroggerNauter v2 Reusable Assembly Engine (assemble_short.py)
- 100% JSON-storyboard driven, all-video fast-cut 1080x1920 30 fps renderer
- Sleek glowing cyan/white HUD (live depth meter with auto-fit sizing, species callout badge, verified source chip, scrolling ruler)
- Fluidly animated Solid Black Visor Spaceman FroggerNauter (4 reusable RGBA video loops: talking, pointing, shocked, deadpan)
  with 6-frame cross-dissolves, translucent glass helmet, soft ambient drop shadow, underwater cyan lighting integration,
  bottom-left glowing cyan FN-CAM monitor, voice-reactive lean, and boom-SFX recoil micro-shake
- Bold high-contrast rolling captions with electric cyan active-word highlight (safe zone clear of helmet)
- Modular main_body + loop_bridge architecture + chapter_manifest.json for 10+ min YouTube compilations
"""
import argparse, glob, json, math, os, subprocess, sys
import numpy as np
import soundfile as sf
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

# Repo-relative layout (froggernauter-v2 handoff): fonts are vendored in assets/fonts/.
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_DIR = os.path.join(REPO_ROOT, "assets", "fonts")
FONT_CAPTION  = os.path.join(FONT_DIR, "Anton-Regular.ttf")
FONT_HUD_BOLD = os.path.join(FONT_DIR, "BarlowCondensed-ExtraBold.ttf")
FONT_HUD_MED  = os.path.join(FONT_DIR, "BarlowCondensed-SemiBold.ttf")
FONT_MONO     = os.path.join(FONT_DIR, "DejaVuSansMono-Bold.ttf")
DEFAULT_ANIM_DIR = os.path.join(REPO_ROOT, "work", "fn_anim")


def resolve_sb_paths(sb: dict, storyboard_path: str) -> dict:
    """Resolve storyboard paths. Relative paths are relative to the storyboard's own folder
    (anim_dir is relative to the repo root). Absolute paths are kept as-is."""
    base = os.path.dirname(os.path.abspath(storyboard_path))
    def rp(v, root=base):
        if not v or os.path.isabs(v):
            return v
        return os.path.normpath(os.path.join(root, v))
    for k in ("vo_timeline", "standalone_vo", "main_body_vo", "loop_bridge_vo",
              "output_mp4", "chapter_manifest", "sprites_dir"):
        if k in sb:
            sb[k] = rp(sb[k])
    if "anim_dir" in sb:
        sb["anim_dir"] = rp(sb["anim_dir"], REPO_ROOT)
    for shot in sb.get("shots", []):
        if "clip" in shot:
            shot["clip"] = rp(shot["clip"])
    return sb

CYAN = (0, 229, 255)
CYAN_BRIGHT = (110, 245, 255)
WHITE = (255, 255, 255)
DARK_BG = (5, 14, 24)


def synthesize_sfx_bed(total_s: float, shots: list, sr: int = 44100, include_drone: bool = True) -> np.ndarray:
    """Create atmospheric deep-ocean ambient drone + punchy transition SFX (sonar, sub-boom, whoosh)."""
    n = int(math.ceil(total_s * sr))
    t = np.arange(n, dtype=np.float32) / sr

    rng = np.random.default_rng(42)
    noise = rng.standard_normal(n).astype(np.float32)
    k = 180
    kernel = np.ones(k, dtype=np.float32) / k
    rumble = np.convolve(noise, kernel, mode="same")
    rumble /= (np.max(np.abs(rumble)) + 1e-6)
    drone = 0.045 * rumble + 0.022 * np.sin(2 * np.pi * 46.0 * t) * (0.7 + 0.3 * np.sin(2 * np.pi * 0.18 * t))
    drone += 0.014 * np.sin(2 * np.pi * 69.0 * t)
    bed = drone.astype(np.float32) if include_drone else np.zeros(n, dtype=np.float32)

    cur = 0.0
    for s in shots:
        sfx = s.get("sfx", "")
        idx0 = int(cur * sr)
        if idx0 >= n:
            break
        if sfx == "boom":
            L = min(int(0.85 * sr), n - idx0)
            tt = np.arange(L, dtype=np.float32) / sr
            freq = 95.0 * np.exp(-tt * 3.8) + 34.0
            phase = 2 * np.pi * np.cumsum(freq) / sr
            env = np.exp(-tt * 4.5) * np.minimum(1.0, tt / 0.012)
            bed[idx0:idx0+L] += 0.22 * np.sin(phase) * env
        elif sfx == "sonar":
            L = min(int(1.1 * sr), n - idx0)
            tt = np.arange(L, dtype=np.float32) / sr
            env = np.exp(-tt * 3.8) * np.minimum(1.0, tt / 0.008)
            ping = np.sin(2 * np.pi * 1180.0 * tt) + 0.35 * np.sin(2 * np.pi * 2360.0 * tt)
            bed[idx0:idx0+L] += 0.075 * ping * env
        elif sfx == "whoosh":
            L = min(int(0.45 * sr), n - idx0)
            tt = np.arange(L, dtype=np.float32) / sr
            env = np.sin(np.pi * tt / (L / sr)) ** 1.5
            wn = rng.standard_normal(L).astype(np.float32)
            wk = np.ones(24, dtype=np.float32) / 24.0
            wn = np.convolve(wn, wk, mode="same")
            wn /= (np.max(np.abs(wn)) + 1e-6)
            bed[idx0:idx0+L] += 0.095 * wn * env
        cur += float(s["dur"])

    f_len = int(0.03 * sr)
    if n > f_len * 2:
        bed[:f_len] *= np.linspace(0.0, 1.0, f_len, dtype=np.float32)
        bed[-f_len:] *= np.linspace(1.0, 0.0, f_len, dtype=np.float32)
    return bed


def _fit_audio(x: np.ndarray, n: int) -> np.ndarray:
    if len(x) < n:
        pads = [(0, n - len(x))] + [(0, 0)] * (x.ndim - 1)
        return np.pad(x, pads)
    return x[:n]


def _rms(x: np.ndarray) -> float:
    if x.size == 0:
        return 0.0
    return float(np.sqrt(np.mean(np.square(x, dtype=np.float64))))


def _music_eq(x: np.ndarray, sr: int) -> np.ndarray:
    """Periodic mastering EQ with a gentle notch carved out for narration."""
    n = len(x)
    f = np.fft.rfftfreq(n, 1.0 / sr)
    ff = np.maximum(f, 1.0)
    hp = 1.0 / np.sqrt(1.0 + (38.0 / ff) ** 8)
    lp = 1.0 / np.sqrt(1.0 + (ff / 5200.0) ** 6)
    # Broad ~-6.5 dB pocket across the main speech-presence band (1.5-3.5 kHz).
    z = np.log2(ff / math.sqrt(1500.0 * 3500.0))
    pocket = 10.0 ** ((-6.5 * np.exp(-0.5 * (z / 0.62) ** 4)) / 20.0)
    mud = 10.0 ** ((-1.5 * np.exp(-0.5 * (np.log2(ff / 330.0) / 0.45) ** 2)) / 20.0)
    h = (hp * lp * pocket * mud).astype(np.float32)
    out = np.empty_like(x, dtype=np.float32)
    for c in range(x.shape[1]):
        out[:, c] = np.fft.irfft(np.fft.rfft(x[:, c]) * h, n=n).astype(np.float32)
    return out


def synthesize_cinematic_music(total_s: float, shots: list, sr: int = 44100) -> np.ndarray:
    """Original, fully synthesized stereo D-minor thriller score. No sampled or third-party audio.

    The tempo is fitted to an integer number of bars, and every note, reverb tail and
    reveal is rendered circularly, making the result a continuous loop at any duration.
    """
    from scipy import signal

    n = int(round(float(total_s) * sr))
    if n <= 0:
        raise ValueError("Music duration must be positive")
    duration = n / sr
    rng = np.random.default_rng(2026)

    target_bar = 240.0 / 90.0
    bars = max(1, int(round(duration / target_bar)))
    # Prefer complete four-chord progressions, two bars per chord when long enough.
    preferred = 8 if bars >= 8 else 4
    if bars >= 4:
        cycles = max(1, int(round(bars / preferred)))
        options = []
        for cyc in range(max(1, cycles - 2), cycles + 3):
            for per_chord in (1, 2):
                candidate = cyc * 4 * per_chord
                bpm_c = candidate * 240.0 / duration
                if 88.0 <= bpm_c <= 92.0:
                    penalty = abs(bpm_c - 90.0) + (0 if per_chord == (2 if bars >= 8 else 1) else 4)
                    options.append((penalty, candidate, per_chord))
        if options:
            _, bars, chord_bars = min(options)
        else:
            chord_bars = 2 if bars >= 8 else 1
    else:
        chord_bars = 1

    beat = duration / (bars * 4.0)
    bar = beat * 4.0
    n_chords = int(math.ceil(bars / chord_bars))
    chord_s = duration / n_chords
    if bars % chord_bars == 0:
        chord_s = bar * chord_bars

    def hz(m):
        return 440.0 * 2.0 ** ((m - 69.0) / 12.0)

    def filt(x, cutoff, kind="lowpass", order=2):
        cutoff = np.asarray(cutoff, dtype=np.float64)
        cutoff = np.minimum(cutoff, sr * 0.45)
        sos = signal.butter(order, cutoff if cutoff.ndim else float(cutoff), btype=kind, fs=sr, output="sos")
        return signal.sosfilt(sos, x, axis=0).astype(np.float32)

    def tt_of(seconds):
        return np.arange(max(1, int(round(seconds * sr))), dtype=np.float32) / sr

    def place(buf, x, start_s, gain=1.0, pan=0.0):
        """Add a mono or stereo event, wrapping tails around the loop seam."""
        x = np.asarray(x, dtype=np.float32)
        if x.ndim == 1:
            angle = (float(np.clip(pan, -1, 1)) + 1.0) * np.pi / 4.0
            x = np.stack([x * np.cos(angle), x * np.sin(angle)], axis=1).astype(np.float32)
        start = int(round(start_s * sr)) % n
        pos = 0
        while pos < len(x):
            take = min(len(x) - pos, n - start)
            buf[start:start + take] += gain * x[pos:pos + take]
            pos += take
            start = 0

    def fade_edges(x, attack=0.005, release=0.02):
        a = min(len(x) // 2, max(1, int(attack * sr)))
        r = min(len(x) // 2, max(1, int(release * sr)))
        x[:a] *= np.linspace(0.0, 1.0, a, dtype=np.float32)
        x[-r:] *= np.linspace(1.0, 0.0, r, dtype=np.float32)
        return x

    def analog(freq, tt, phase=0.0, bright=1.0):
        return signal.sawtooth(2.0 * np.pi * freq * tt + phase).astype(np.float32) * bright

    # Dm -> Bbmaj7 -> Csus2 -> A7/D, with smooth shared voice leading.
    chords = [
        {"name": "Dm",     "bass": 38, "notes": [50, 53, 57, 62, 65], "motif": [74, 77, 76]},
        {"name": "Bbmaj7", "bass": 34, "notes": [50, 53, 57, 58, 65], "motif": [74, 69, 72]},
        {"name": "Csus2",  "bass": 36, "notes": [50, 55, 60, 62, 67], "motif": [72, 74, 79]},
        {"name": "A7/D",   "bass": 38, "notes": [52, 55, 57, 61, 64], "motif": [76, 73, 70]},
    ]

    bass = np.zeros((n, 2), dtype=np.float32)
    pads = np.zeros((n, 2), dtype=np.float32)
    strings = np.zeros((n, 2), dtype=np.float32)
    plucks = np.zeros((n, 2), dtype=np.float32)
    drums = np.zeros((n, 2), dtype=np.float32)
    drama = np.zeros((n, 2), dtype=np.float32)

    def chord_at(time_s):
        idx = int(math.floor((time_s + 1e-7) / chord_s)) % n_chords
        return chords[idx % 4]

    # --- Lush pads, bowed strings and sustained low brass ---
    for ci in range(n_chords):
        ch = chords[ci % 4]
        overlap = min(1.15, chord_s * 0.45)
        length = chord_s + overlap
        tt = tt_of(length)
        env = np.ones(len(tt), dtype=np.float32)
        ol = min(len(tt) // 2, max(1, int(round(overlap * sr))))
        ramp = np.sin(np.linspace(0, np.pi / 2, ol, dtype=np.float32))
        env[:ol] = ramp
        env[-ol:] = ramp[::-1]
        start = ci * chord_s - overlap / 2.0

        pad = np.zeros((len(tt), 2), dtype=np.float32)
        bow = np.zeros((len(tt), 2), dtype=np.float32)
        for ni, note in enumerate(ch["notes"]):
            f = hz(note)
            for voice, cents in enumerate((-11.0, 0.0, 11.0)):
                fv = f * 2.0 ** (cents / 1200.0)
                phase = float(rng.uniform(0, 2 * np.pi))
                w = analog(fv, tt, phase)
                pan = (-0.82, 0.0, 0.82)[voice]
                if ni % 2:
                    pan = -pan
                angle = (pan + 1) * np.pi / 4
                pad[:, 0] += w * np.cos(angle) / 8.0
                pad[:, 1] += w * np.sin(angle) / 8.0

            # Separate upper string ensemble with gentle vibrato (upper three voices).
            if ni >= 1:
                fstr = hz(note + 12)
                vib_rate = float(rng.uniform(4.6, 5.6))
                vib_phase = float(rng.uniform(0, 2 * np.pi))
                phase_wave = 2 * np.pi * fstr * tt + (fstr * 0.0028 / vib_rate) * np.sin(2 * np.pi * vib_rate * tt + vib_phase)
                s1 = signal.sawtooth(phase_wave + float(rng.uniform(0, 2*np.pi))).astype(np.float32)
                s2 = signal.sawtooth(phase_wave * (1.0 + 0.0021) + float(rng.uniform(0, 2*np.pi))).astype(np.float32)
                bow[:, 0] += (0.8 * s1 + 0.3 * s2) / 6.0
                bow[:, 1] += (0.3 * s1 + 0.8 * s2) / 6.0

        dark = filt(pad, 520.0, order=2)
        bright = filt(pad, 1450.0, order=2)
        u = tt / max(length, 1e-6)
        sweep = (0.5 - 0.5 * np.cos(2 * np.pi * u + 0.7 * ci)) ** 1.3
        # Keep filter sweep continuous at chord boundaries by using the chord position.
        sweep = np.sin(np.pi * u) ** 2
        pad = dark + (bright - dark) * (0.18 + 0.82 * sweep[:, None])

        # Low brass: slower bloom and warm odd/even harmonics.
        brass = np.zeros(len(tt), dtype=np.float32)
        for note in (ch["bass"] + 12, ch["notes"][0], ch["notes"][2]):
            f = hz(note)
            brass += analog(f, tt, float(rng.uniform(0, 6.28))) / 3.0
            brass += analog(f * 1.003, tt, float(rng.uniform(0, 6.28))) / 3.0
        brass_dark = filt(brass, 300.0)
        brass_open = filt(brass, 1050.0)
        bloom = np.sin(np.pi * u) ** 1.5
        brass = brass_dark + (brass_open - brass_dark) * bloom * 0.75
        pad += np.stack([brass * 0.46, brass * 0.46], axis=1) * (0.35 + 0.65 * bloom[:, None])

        place(pads, pad * env[:, None], start)
        bow = filt(bow, [220.0, 1800.0], kind="bandpass", order=2)
        trem = 0.88 + 0.12 * np.sin(2 * np.pi * (5.0 / beat / 5.0) * tt)
        place(strings, bow * (env * trem)[:, None], start)

    # --- Driving eighth-note analog bass and heartbeat ---
    accents = [1.0, 0.48, 0.72, 0.52, 0.92, 0.48, 0.76, 0.60]
    pulse_len = min(0.42, beat * 0.60)
    for step in range(bars * 8):
        st = step * beat / 2.0
        ch = chord_at(st)
        pos = step % 8
        root = ch["bass"]
        # Mainly upper-octave roots keep the pulse audible on small phone speakers.
        offset = [0, 12, 12, 0, 0, 12, 7, 12][pos]
        f = hz(root + offset)
        tt = tt_of(pulse_len)
        env = (1.0 - np.exp(-tt / 0.006)) * np.exp(-tt / 0.145)
        tone = np.zeros(len(tt), dtype=np.float32)
        for h in range(1, 11):
            if f * h > 1800:
                break
            # Higher harmonics decay faster, like an analog low-pass filter closing.
            weight = (1.0 / h) * np.exp(-h * f / 650.0)
            tone += weight * np.exp(-tt * (h - 1) * 1.8) * np.sin(2 * np.pi * f * h * tt)
        sub = np.sin(2 * np.pi * hz(root) * tt)
        # Add a dedicated octave harmonic around 110-220 Hz.
        body_f = hz(root + 12)
        body = np.sin(2 * np.pi * body_f * tt) + 0.38 * np.sin(2 * np.pi * body_f * 2 * tt)
        pulse = (0.85 * tone + 0.30 * sub + 0.32 * body) * env
        pulse = np.tanh(1.5 * pulse).astype(np.float32)
        fade_edges(pulse, 0.003, 0.035)
        pan = -0.10 if step % 2 == 0 else 0.10
        place(bass, pulse, st, gain=accents[pos], pan=pan)

    for b in range(bars * 4):
        st = b * beat
        within = b % 4
        hits = []
        if within == 0:
            hits = [(0.0, 1.0), (beat * 0.5, 0.62)]
        elif within == 2:
            hits = [(0.0, 0.85), (beat * 0.5, 0.52)]
        for delay, vel in hits:
            tt = tt_of(0.36)
            freq = 52.0 + 70.0 * np.exp(-tt / 0.035)
            ph = 2 * np.pi * np.cumsum(freq) / sr
            thump = (np.sin(ph) + 0.55 * np.sin(2 * ph) + 0.22 * np.sin(3 * ph))
            thump *= (1 - np.exp(-tt / 0.004)) * np.exp(-tt / 0.105)
            thump = fade_edges(thump.astype(np.float32), 0.002, 0.04)
            place(drums, thump, st + delay, gain=vel)

        # Soft cinematic tom fill at the end of every other bar.
        if b % 8 == 7:
            for j, tf in enumerate((146.83, 110.0)):
                tt = tt_of(0.48)
                ph = 2 * np.pi * np.cumsum(tf * (1 + 0.35 * np.exp(-tt / 0.06))) / sr
                noise = filt(rng.standard_normal(len(tt)).astype(np.float32), [100, 900], "bandpass")
                tom = (np.sin(ph) + 0.30 * np.sin(2 * ph) + 0.35 * noise) * np.exp(-tt / 0.16)
                tom = fade_edges(tom.astype(np.float32), 0.004, 0.05)
                place(drums, tom, st + j * beat * 0.5, gain=0.40, pan=-0.45 if j == 0 else 0.45)

        # Muted low wooden tick gives forward motion without harsh high-frequency hats.
        tt = tt_of(0.065)
        tick_noise = rng.standard_normal(len(tt)).astype(np.float32)
        tick = filt(tick_noise, [450.0, 1250.0], "bandpass") * np.exp(-tt / 0.014)
        tick = fade_edges(tick.astype(np.float32), 0.002, 0.012)
        place(drums, tick, st + beat * 0.5, gain=0.20, pan=0.48 if b % 2 else -0.48)

    # --- Sparse felt-piano / muted pluck motif ---
    def piano(note, length=2.2):
        tt = tt_of(length)
        f = hz(note)
        tone = np.zeros(len(tt), dtype=np.float32)
        for h, amp in ((1, 1.0), (2, 0.30), (3, 0.105), (4, 0.045), (5, 0.018)):
            fh = f * h * math.sqrt(1.0 + 0.00012 * h * h)
            if fh < sr * 0.45:
                tone += amp * np.sin(2 * np.pi * fh * tt) * np.exp(-tt / (0.72 / (1 + 0.65 * (h - 1))))
        hammer = filt(rng.standard_normal(len(tt)).astype(np.float32), [350, 1200], "bandpass")
        tone += 0.035 * hammer * np.exp(-tt / 0.012)
        tone *= 1.0 - np.exp(-tt / 0.007)
        return fade_edges(tone.astype(np.float32), 0.003, 0.15)

    cache = {}
    for ci in range(n_chords):
        ch = chords[ci % 4]
        cycle = ci // 4
        motif = ch["motif"]
        offsets = [0.5, 2.0, 3.5] if cycle % 2 == 0 else [1.0, 2.5, 5.0]
        notes = list(motif)
        if cycle % 3 == 2:
            notes = [motif[0], motif[2], motif[1]]
        count = 3 if chord_bars >= 2 else 2
        if ci % 4 == 3:
            count = 2
        for j in range(count):
            local = offsets[j] * beat
            if local >= chord_s:
                continue
            note = notes[j]
            if note not in cache:
                cache[note] = piano(note)
            tone = cache[note]
            st = ci * chord_s + local
            pan = (-0.48, 0.35, -0.15)[j]
            vel = (1.0, 0.78, 0.86)[j]
            place(plucks, tone, st, gain=vel, pan=pan)
            # Quiet stereo dotted-eighth echoes.
            place(plucks, tone, st + beat * 0.75, gain=vel * 0.22, pan=-pan)
            place(plucks, tone, st + beat * 1.50, gain=vel * 0.10, pan=pan)

    # --- Risers and harmonic swells into storyboard booms ---
    reveal_times = cinematic_reveal_times(shots, duration)
    previous = -10.0
    for hit in reveal_times:
        gap = hit - previous if previous >= 0 else hit
        previous = hit
        riser_len = min(1.85, duration * 0.25, max(0.65, gap * 0.65))
        wrap_open = hit <= 1e-6
        if wrap_open:
            riser_len = min(1.55, duration * 0.15)
            hit_for_riser = duration
        else:
            hit_for_riser = hit
        tt = tt_of(riser_len)
        u = tt / riser_len
        rise = u ** 2.35
        # Smoothly stop just at the impact so the existing boom remains punchy.
        end_fade = np.clip((riser_len - tt) / 0.025, 0, 1)
        rise *= end_fade
        stereo_noise = rng.standard_normal((len(tt), 2)).astype(np.float32)
        low = filt(stereo_noise, [180, 750], "bandpass")
        high = filt(stereo_noise, [650, 3200], "bandpass")
        sweep_noise = low * (1 - 0.45 * u[:, None]) + high * u[:, None] * 0.85
        sweep_phase = 2 * np.pi * np.cumsum(146.83 * 2.0 ** (u * 1.0)) / sr
        tonal = (np.sin(sweep_phase) + 0.45 * np.sin(2 * sweep_phase) + 0.25 * np.sin(3.0 * sweep_phase * 1.003))
        riser = sweep_noise * 0.85 + np.stack([tonal, tonal], axis=1) * 0.30
        scale = 0.45 if wrap_open else 1.0
        place(drama, riser * rise[:, None], hit_for_riser - riser_len, gain=scale)

        ch = chord_at(hit)
        tt2 = tt_of(1.75)
        swell = (1 - np.exp(-tt2 / 0.045)) * np.exp(-tt2 / 0.58)
        swell = fade_edges(swell.astype(np.float32), 0.005, 0.20)
        bloom = np.zeros((len(tt2), 2), dtype=np.float32)
        for j, note in enumerate([ch["bass"] + 12] + ch["notes"][:4]):
            f = hz(note)
            for c in range(2):
                fv = f * (0.9975 if c == 0 else 1.0025)
                bloom[:, c] += analog(fv, tt2, float(rng.uniform(0, 6.28))) / 5.0
        bloom = filt(bloom, [75, 1250], "bandpass")
        place(drama, np.tanh(bloom * 1.4) * swell[:, None], hit, gain=0.62 * scale)

    # --- Stereo algorithmic hall, circular so reverb tails cross the loop seam ---
    def reverb(x, seconds=2.7, seed=11):
        rr = np.random.default_rng(seed)
        length = min(n, int(seconds * sr))
        tt = np.arange(length, dtype=np.float32) / sr
        wet = np.zeros_like(x)
        pre = int(0.023 * sr)
        for c in range(2):
            ir = rr.standard_normal(length).astype(np.float32)
            ir = filt(ir, [160, 2600], "bandpass")
            ir *= np.exp(-tt * 6.9 / seconds)
            ir *= np.minimum(1.0, tt / 0.018)
            ir = np.roll(ir, pre)
            if pre:
                ir[:min(pre, length)] = 0
            ir /= math.sqrt(float(np.sum(ir.astype(np.float64) ** 2))) + 1e-9
            spec = np.fft.rfft(x[:, c]) * np.fft.rfft(ir, n=n)
            wet[:, c] = np.fft.irfft(spec, n=n).astype(np.float32)
        return wet

    def unit(x):
        r = _rms(x)
        return x / r if r > 1e-10 else x

    bass = unit(bass)
    pads = unit(pads)
    strings = unit(strings)
    plucks = unit(plucks)
    drums = unit(drums)
    drama = unit(drama)

    pad_bus = 0.90 * pads + 0.40 * strings
    wet = reverb(0.72 * pad_bus + 0.85 * plucks + 0.22 * drama + 0.12 * drums)
    wet = unit(wet)

    mix = (
        0.78 * bass
        + 1.00 * pad_bus / max(_rms(pad_bus), 1e-9)
        + 0.36 * drums
        + 0.43 * plucks
        + 0.43 * drama
        + 0.43 * wet
    ).astype(np.float32)

    # Gradual cinematic build, returning to the opening intensity at the loop seam.
    control_n = min(n, max(2, int(math.ceil(duration * 100)) + 1))
    ct = np.linspace(0, duration, control_n, endpoint=False)
    arc = np.interp(ct / duration,
                    [0.0, 0.15, 0.32, 0.50, 0.67, 0.86, 0.94, 1.0],
                    [0.88, 0.91, 0.95, 0.98, 1.04, 1.08, 0.98, 0.88]).astype(np.float32)
    arc = np.concatenate([arc, arc[:1]])
    mix *= np.interp(np.arange(n) / sr, np.append(ct, duration), arc).astype(np.float32)[:, None]

    mix = _music_eq(mix, sr)

    # Gentle slow leveling prevents harmonic changes from making sections disappear.
    hop = max(1, int(sr * 0.05))
    nblocks = int(math.ceil(n / hop))
    padded = np.pad(mix, ((0, nblocks * hop - n), (0, 0)), mode="wrap")
    power = np.mean(padded.reshape(nblocks, hop, 2).astype(np.float64) ** 2, axis=(1, 2))
    width = max(1, int(round(1.6 / 0.05)))
    kernel = np.hanning(width + 2)[1:-1]
    kernel /= kernel.sum()
    if width < nblocks:
        ext = np.concatenate([power[-width:], power, power[:width]])
        smooth = np.convolve(ext, kernel, mode="same")[width:width+nblocks]
    else:
        smooth = np.full_like(power, np.mean(power))
    level = np.sqrt(smooth + 1e-12)
    target = math.sqrt(float(np.mean(power)) + 1e-12)
    leveling = np.clip((target / level) ** 0.55, 0.72, 1.38).astype(np.float32)
    centers = (np.arange(nblocks) + 0.5) * hop
    xp = np.concatenate([[centers[-1] - n], centers, [centers[0] + n]])
    fp = np.concatenate([[leveling[-1]], leveling, [leveling[0]]])
    mix *= np.interp(np.arange(n), xp, fp).astype(np.float32)[:, None]

    r = _rms(mix)
    if r > 0:
        mix *= 0.1 / r
    return mix.astype(np.float32)


def cinematic_reveal_times(shots: list, duration: float) -> list:
    times = []
    cur = 0.0
    for s in shots:
        if cur >= duration:
            break
        if s.get("sfx") == "boom":
            times.append(cur)
        cur += float(s["dur"])
    return times


def cinematic_ducking_gain(vo: np.ndarray, shots: list, sr: int = 44100, loop: bool = True):
    """Return music gain curve and speech mask from a smoothed RMS voice envelope."""
    n = len(vo)
    mono = vo if vo.ndim == 1 else np.mean(vo, axis=1)
    hop = max(1, int(round(sr * 0.005)))
    blocks = int(math.ceil(n / hop))
    padded = np.pad(mono, (0, blocks * hop - n))
    rms = np.sqrt(np.mean(padded.reshape(blocks, hop).astype(np.float64) ** 2, axis=1))
    dt = hop / sr

    active = rms[rms > 1e-5]
    if len(active):
        reference = float(np.percentile(active, 75))
    else:
        reference = 0.0

    if reference > 1e-6:
        # Detect speech from the RMS envelope, then smooth the ducking control itself.
        # Smoothing the control prevents short natural pauses from staying suppressed.
        from scipy import ndimage
        ref_db = 20 * math.log10(reference + 1e-9)
        window_power = ndimage.uniform_filter1d(rms ** 2, size=3, mode="wrap" if loop else "nearest")
        level_db = 10 * np.log10(np.maximum(window_power, 0.0) + 1e-18)
        presence = np.clip((level_db - (ref_db - 19.0)) / 9.0, 0.0, 1.0)
        presence = presence * presence * (3.0 - 2.0 * presence)

        # Look ahead 40 ms so the music is already down when a word begins.
        look = max(1, int(round(0.040 / dt)))
        if look < blocks:
            detector = np.concatenate([presence[look:], presence[:look] if loop else np.zeros(look)])
        else:
            detector = presence.copy()
        attack = 1.0 - math.exp(-dt / 0.040)
        release = 1.0 - math.exp(-dt / 0.220)
        activity = np.empty(blocks, dtype=np.float64)
        state = float(detector[0])
        passes = 2 if loop else 1
        for _ in range(passes):
            for i, value in enumerate(detector.tolist()):
                coeff = attack if value > state else release
                state += coeff * (value - state)
                activity[i] = state
        speech = rms > reference * 10 ** (-20.0 / 20.0)
    else:
        activity = np.zeros(blocks, dtype=np.float64)
        speech = np.zeros(blocks, dtype=bool)

    lift_db = 4.5 * (1.0 - activity)
    centers = (np.arange(blocks, dtype=np.float64) + 0.5) * hop / sr
    duration = n / sr
    reveal = np.zeros(blocks, dtype=np.float64)
    for hit in cinematic_reveal_times(shots, duration):
        delta = centers - hit
        if loop:
            delta = (delta + duration / 2.0) % duration - duration / 2.0
        rise = np.clip((delta + 0.85) / 0.85, 0, 1)
        rise = rise * rise * (3 - 2 * rise)
        fall = np.exp(-np.maximum(delta, 0) / 0.65)
        shape = np.where(delta < 0, rise, fall)
        if hit <= 1e-6:
            shape *= 0.45
        reveal = np.maximum(reveal, shape)

    # Reveals lift the score, while remaining safely underneath the narration.
    lift_db = np.maximum(lift_db, 4.5 * reveal)
    gain_blocks = 10.0 ** (lift_db / 20.0)
    samples = np.arange(n, dtype=np.float64) / sr
    gain = np.interp(samples, centers, gain_blocks).astype(np.float32)
    speech_full = np.repeat(speech, hop)[:n]
    return gain, speech_full


def _limit_mix(x: np.ndarray, sr: int, ceiling: float) -> np.ndarray:
    """Smooth linked-stereo lookahead limiter; no hard clipping."""
    from scipy import ndimage

    peak = np.max(np.abs(x), axis=1)
    if float(np.max(peak, initial=0.0)) <= ceiling:
        return x
    required = np.minimum(1.0, ceiling / np.maximum(peak, 1e-12)).astype(np.float32)
    window = max(3, int(round(sr * 0.006)) | 1)
    # The wider minimum window guarantees the averaged gain never exceeds required gain.
    minimum = ndimage.minimum_filter1d(required, size=window * 2 - 1, mode="wrap")
    smooth = ndimage.uniform_filter1d(minimum, size=window, mode="wrap")
    smooth = np.minimum(smooth, required)
    return x * smooth[:, None]


def mix_final_audio(vo_wav: str, sfx_bed: np.ndarray, out_wav: str, sr: int = 44100,
                    music: np.ndarray = None, shots: list = None, loop: bool = True,
                    return_stems: bool = False):
    """Mix Butcher VO with original storyboard SFX and the ducked cinematic score."""
    vo, v_sr = sf.read(vo_wav, dtype="float32")
    if v_sr != sr:
        raise RuntimeError(f"Expected {sr} Hz VO, got {v_sr}")
    n = len(vo)
    sfx_bed = _fit_audio(sfx_bed, n)

    if music is None:
        mix = vo + sfx_bed * 0.55
        peak = float(np.max(np.abs(mix)))
        if peak > 0.89:
            mix = mix * (0.89 / peak)
        stereo = np.stack([mix, mix], axis=1) if mix.ndim == 1 else mix
        sf.write(out_wav, stereo, sr, subtype="PCM_16")
        return

    music = np.asarray(music, dtype=np.float32)
    if music.ndim == 1:
        music = np.stack([music, music], axis=1)
    music_n = len(music)
    if music_n == 0:
        raise ValueError("Music array is empty")

    voice = np.stack([vo, vo], axis=1) if vo.ndim == 1 else vo[:, :2].copy()
    effects = np.stack([sfx_bed, sfx_bed], axis=1) * 0.55 if sfx_bed.ndim == 1 else sfx_bed * 0.55

    duck, speech = cinematic_ducking_gain(vo, shots or [], sr=sr, loop=loop)
    if music_n < n:
        # Continue periodically through any fractional tail after the final video frame.
        music = music[np.arange(n) % music_n]
    else:
        music = music[:n]
    score = music * duck[:, None]
    if not loop:
        fade = min(n // 2, int(0.35 * sr))
        if fade > 0:
            score[:min(fade, int(0.08*sr))] *= np.linspace(0, 1, min(fade, int(0.08*sr)), dtype=np.float32)[:, None]
            score[-fade:] *= np.linspace(1, 0, fade, dtype=np.float32)[:, None]

    calibration = speech if np.count_nonzero(speech) > sr * 0.1 else np.ones(n, dtype=bool)
    voice_rms = _rms(voice[calibration])
    score_rms = _rms(score[calibration])
    if voice_rms <= 1e-8:
        voice_rms = 0.15
    if score_rms > 1e-10:
        score *= (voice_rms / score_rms) * 10 ** (-17.2 / 20.0)

    combined = (voice + effects + score).astype(np.float32)
    target_db = -15.75
    ceiling = 10 ** (-1.6 / 20.0)
    gain = 1.0
    mastered = combined
    for _ in range(10):
        mastered = _limit_mix(combined * gain, sr, ceiling)
        current = 20 * math.log10(_rms(mastered) + 1e-12)
        error = target_db - current
        if abs(error) < 0.015:
            break
        gain *= 10 ** (error / 20.0)

    if not np.all(np.isfinite(mastered)):
        raise RuntimeError("Non-finite samples in cinematic audio mix")
    sf.write(out_wav, mastered, sr, subtype="PCM_16")
    if return_stems:
        return {"voice": voice * gain, "sfx": effects * gain, "music": score * gain,
                "gain": gain, "speech": speech, "duck": duck}


def decode_shot_frames(clip_path: str, start_s: float, n_frames: int, fps: int, w: int, h: int):
    """Decode n_frames RGB frames at w x h from a video clip via ffmpeg pipe."""
    cmd = [
        "ffmpeg", "-v", "error",
        "-ss", f"{start_s:.3f}",
        "-stream_loop", "-1",
        "-i", clip_path,
        "-vf", f"fps={fps},scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}",
        "-frames:v", str(n_frames),
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-"
    ]
    proc = subprocess.run(cmd, capture_output=True, check=True)
    raw = proc.stdout
    frame_bytes = w * h * 3
    got = len(raw) // frame_bytes
    frames = []
    for i in range(got):
        arr = np.frombuffer(raw[i*frame_bytes:(i+1)*frame_bytes], dtype=np.uint8).reshape((h, w, 3))
        frames.append(arr)
    while len(frames) < n_frames and frames:
        frames.append(frames[-1])
    return frames


def build_caption_chunks(lines: list):
    """Split each VO line into snappy 3-4 word rolling caption chunks timed proportionally by word length."""
    chunks = []
    for ln in lines:
        words = ln["text"].split()
        if not words:
            continue
        t0, t1 = float(ln["start_s"]), float(ln["end_s"])
        dur = max(0.2, t1 - t0)
        weights = [max(2, len(w.strip(".,?!'"))) for w in words]
        tot_w = sum(weights)
        w_times = []
        acc = t0
        for w, wt in zip(words, weights):
            wd = dur * (wt / tot_w)
            w_times.append((w, acc, acc + wd))
            acc += wd
        i = 0
        while i < len(w_times):
            rem = len(w_times) - i
            step = 4 if rem == 4 else min(3, rem)
            grp = w_times[i:i+step]
            chunks.append({
                "start": grp[0][1],
                "end": grp[-1][2],
                "words": grp
            })
            i += step
    return chunks


def make_vignette(w: int, h: int) -> Image.Image:
    """Pre-render sleek cinematic top/bottom dark vignette."""
    vig = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(vig)
    for y in range(360):
        a = int(175 * (1.0 - y / 360.0) ** 1.6)
        d.line([(0, y), (w, y)], fill=(3, 10, 18, a))
    for y in range(h - 680, h):
        a = int(195 * ((y - (h - 680)) / 680.0) ** 1.4)
        d.line([(0, y), (w, y)], fill=(3, 10, 18, a))
    return vig


def load_anim_loops(anim_dir: str, size: int = 344) -> dict:
    """
    Pre-load all 4 fluid animated RGBA loops (talking, pointing, shocked, deadpan) with:
    - Subtle cool underwater cyan ambient tint so FroggerNauter shares the ocean scene's lighting
    - Original solid torso alpha; the FN-CAM monitor clips the waist cleanly
    - Pre-rendered soft ambient drop shadow per frame for real depth (zero cutout look)
    """
    loops = {}
    for action in ("talking", "pointing", "shocked", "deadpan"):
        files = sorted(glob.glob(os.path.join(anim_dir, action, "frame_*.png")))
        if not files:
            raise RuntimeError(f"Missing animated frames for action '{action}' in {anim_dir}")
        action_frames = []
        for fp in files:
            im = Image.open(fp).convert("RGBA")
            if im.size != (size, size):
                im = im.resize((size, size), Image.Resampling.LANCZOS)
            arr = np.array(im, dtype=np.float32)
            # Subtle cool underwater ambient lighting integration (~8% cyan-teal shift on highlights/mids)
            R, G, B, A = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2], arr[:, :, 3]
            R = R * 0.93 + 0.0 * 0.07
            G = np.minimum(255.0, G * 0.98 + 195.0 * 0.04)
            B = np.minimum(255.0, B * 1.00 + 230.0 * 0.065)
            graded = Image.fromarray(
                np.stack([
                    np.clip(R, 0, 255).astype(np.uint8),
                    np.clip(G, 0, 255).astype(np.uint8),
                    np.clip(B, 0, 255).astype(np.uint8),
                    np.clip(A, 0, 255).astype(np.uint8),
                ], axis=-1),
                mode="RGBA",
            )
            action_frames.append(graded)
        loops[action] = action_frames
        print(f"Loaded anim loop '{action}': {len(action_frames)} frames ({size}x{size})")
    return loops


def ping_pong_idx(step: int, length: int) -> int:
    """Smooth cyclic ping-pong index (0, 1, ..., L-1, L-2, ..., 1, 0) with zero jump-cuts."""
    if length <= 1:
        return 0
    period = 2 * (length - 1)
    m = step % period
    return m if m < length else (period - m)


FN_CAM_X, FN_CAM_Y = 40, 1295
FN_CAM_W, FN_CAM_H = 390, 395
FN_CAM_CYAN = (34, 211, 238)  # #22D3EE
FN_CAM_RADIUS = 22


def build_fn_cam() -> dict:
    """Precompute the static layers of the bottom-left FN-CAM comms monitor."""
    w, h, ss, pad = FN_CAM_W, FN_CAM_H, 4, 24

    def rounded(inset=0.0):
        m = Image.new("L", (w * ss, h * ss), 0)
        ImageDraw.Draw(m).rounded_rectangle(
            [inset * ss, inset * ss, (w - inset) * ss - 1, (h - inset) * ss - 1],
            radius=(FN_CAM_RADIUS - inset) * ss, fill=255,
        )
        return m.resize((w, h), Image.Resampling.LANCZOS)

    outer_mask = rounded()
    inner_mask = rounded(2.5)
    backdrop = Image.new("RGBA", (w, h), (5, 16, 26, 175))
    backdrop.putalpha(outer_mask.point(lambda v: int(round(v * 175 / 255))))

    # Faint CRT scanlines (~12%) and soft inner vignette across the camera feed.
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx - (w - 1) / 2) / ((w - 1) / 2)
    ny = (yy - (h - 1) / 2) / ((h - 1) / 2)
    dist = np.sqrt((nx ** 2 + ny ** 2) / 2.0)
    vig = np.clip((dist - 0.25) / 0.75, 0.0, 1.0) ** 1.6 * 0.30
    scan = np.where((yy.astype(int) % 4) == 0, 0.12, 0.0)
    alpha = (1.0 - (1.0 - vig) * (1.0 - scan)) * (np.asarray(inner_mask, dtype=np.float32) / 255.0)
    effects = Image.new("RGBA", (w, h), (0, 6, 12, 255))
    effects.putalpha(Image.fromarray(np.clip(alpha * 255, 0, 255).astype(np.uint8)))

    ring_arr = np.clip(
        np.asarray(outer_mask, dtype=np.int16) - np.asarray(inner_mask, dtype=np.int16), 0, 255
    ).astype(np.uint8)
    ring = Image.fromarray(ring_arr)
    border = Image.new("RGBA", (w, h), (*FN_CAM_CYAN, 0))
    border.putalpha(ring)

    accents = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    ad = ImageDraw.Draw(accents)
    m, length = 9, 11
    for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
        pts = [(m, m + length), (m, m + 3), (m + 3, m), (m + length, m)]
        pts = [(x if sx == 1 else w - 1 - x, y if sy == 1 else h - 1 - y) for x, y in pts]
        ad.line([(int(x * ss), int(y * ss)) for x, y in pts], fill=(*CYAN_BRIGHT, 230),
                width=int(1.5 * ss), joint="curve")
    ad.line([(23 * ss, 47 * ss), ((w - 24) * ss, 47 * ss)], fill=(*FN_CAM_CYAN, 60), width=ss)
    accents = accents.resize((w, h), Image.Resampling.LANCZOS)
    border.alpha_composite(accents)

    glow_mask = Image.new("L", (w + 2 * pad, h + 2 * pad), 0)
    glow_mask.paste(ring, (pad, pad))
    glow_mask = glow_mask.filter(ImageFilter.GaussianBlur(radius=6))
    glow_a = np.minimum(255, np.asarray(glow_mask, dtype=np.float32) * 1.45)
    glow_a[pad:pad+h, pad:pad+w] *= 1.0 - np.asarray(outer_mask, dtype=np.float32) / 255.0
    glow = Image.new("RGBA", glow_mask.size, (*FN_CAM_CYAN, 0))
    glow.putalpha(Image.fromarray(glow_a.astype(np.uint8)))

    return {
        "backdrop": backdrop, "effects": effects, "border": border,
        "inner_mask": inner_mask, "glow": glow, "pad": pad,
        "font": ImageFont.truetype(FONT_MONO, 18),
    }


def place_clipped(canvas: Image.Image, im: Image.Image, x: int, y: int):
    """Alpha-composite onto a local canvas, clipping safely at every edge."""
    left, top = max(0, -x), max(0, -y)
    right, bottom = min(im.width, canvas.width - x), min(im.height, canvas.height - y)
    if right > left and bottom > top:
        canvas.alpha_composite(im.crop((left, top, right, bottom)), (x + left, y + top))


def fn_cam_host_geometry(host_size: int, rms_v: float, t: float, recoil_x: int, recoil_y: int):
    sc = 1.0 + 0.028 * rms_v
    n = int(round(host_size * sc))
    lean_x = int(round(rms_v * (1.5 + math.sin(t * 2.4) * 1.5)))
    x = (FN_CAM_W - n) // 2 + lean_x + recoil_x
    # Small downward overscan keeps the solid lower torso flush during recoil.
    bottom = FN_CAM_H - 2 + 5 + int(round(recoil_y * 0.5))
    return n, x, bottom - n


def composite_fn_cam(frame, host_im, cam, t, rms_v, recoil_x=0, recoil_y=0, host_size=344):
    w, h = FN_CAM_W, FN_CAM_H
    panel = cam["backdrop"].copy()
    n, x, y = fn_cam_host_geometry(host_size, rms_v, t, recoil_x, recoil_y)
    host = host_im if host_im.size == (n, n) else host_im.resize((n, n), Image.Resampling.BILINEAR)

    host_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    shadow_a = host.getchannel("A").filter(ImageFilter.GaussianBlur(radius=6)).point(lambda p: int(p * 0.40))
    shadow = Image.new("RGBA", host.size, (0, 10, 20, 255))
    shadow.putalpha(shadow_a)
    place_clipped(host_layer, shadow, x + 4, y + 3)
    place_clipped(host_layer, host, x, y)

    host_layer.putalpha(ImageChops.multiply(host_layer.getchannel("A"), cam["inner_mask"]))
    panel.alpha_composite(host_layer)
    panel.alpha_composite(cam["effects"])

    d = ImageDraw.Draw(panel)
    pulse_v = 0.5 + 0.5 * math.sin(t * 3.2)
    dot_col = (int(190 + 55 * pulse_v), int(65 + 20 * pulse_v), int(78 + 15 * pulse_v), 255)
    d.ellipse([23, 23, 33, 33], fill=dot_col)
    d.text((43, 28), "FN-CAM", font=cam["font"], fill=(*CYAN_BRIGHT, 255), anchor="lm")
    panel.alpha_composite(cam["border"])

    pad = cam["pad"]
    frame.alpha_composite(cam["glow"], (FN_CAM_X - pad, FN_CAM_Y - pad))
    frame.alpha_composite(panel, (FN_CAM_X, FN_CAM_Y))


def render_video(sb: dict, mode: str = "standalone", samples=None):
    with open(sb["vo_timeline"]) as fh:
        tl = json.load(fh)

    fps = int(sb["fps"])
    W, H = int(sb["width"]), int(sb["height"])
    lines = tl["lines"]
    if mode == "chapter":
        lines = [l for l in lines if l["segment"] == "body"]
        total_s = float(tl["body_duration_s"])
        vo_path = sb["main_body_vo"]
        out_mp4 = sb["output_mp4"].replace(".mp4", "_chapter.mp4")
    else:
        total_s = float(tl["total_duration_s"])
        vo_path = sb["standalone_vo"]
        out_mp4 = sb["output_mp4"]

    n_frames = int(round(total_s * fps))
    frame_rms = tl["frame_rms"][:n_frames]
    if len(frame_rms) < n_frames:
        frame_rms += [0.0] * (n_frames - len(frame_rms))

    # Smooth RMS envelope for subtle voice-reactive forward lean
    rms_arr = np.array(frame_rms, dtype=np.float32)
    rms_norm = np.clip(rms_arr / max(0.05, float(np.percentile(rms_arr, 90))), 0.0, 1.0)
    smooth_rms = np.zeros_like(rms_norm)
    cur_r = 0.0
    for i in range(len(rms_norm)):
        cur_r = cur_r * 0.78 + float(rms_norm[i]) * 0.22
        smooth_rms[i] = cur_r

    # Mix final audio (VO + original cinematic score + storyboard SFX)
    mix_wav = out_mp4.replace(".mp4", "_mix.wav")
    bed = synthesize_sfx_bed(total_s, sb["shots"], sr=44100, include_drone=False)
    music = synthesize_cinematic_music(n_frames / float(fps), sb["shots"], sr=44100)
    mix_final_audio(vo_path, bed, mix_wav, sr=44100, music=music, shots=sb["shots"],
                    loop=(mode == "standalone"))

    # Build shot schedule mapped to exact frame indices
    shot_plan = []
    f_cursor = 0
    for s_idx, s in enumerate(sb["shots"]):
        s_frames = int(round(float(s["dur"]) * fps))
        if s_idx == len(sb["shots"]) - 1 or f_cursor + s_frames >= n_frames:
            s_frames = max(1, n_frames - f_cursor)
        shot_plan.append((f_cursor, f_cursor + s_frames, s))
        f_cursor += s_frames
        if f_cursor >= n_frames:
            break

    # Pre-load assets & fonts
    vignette = make_vignette(W, H)
    anim_dir = sb.get("anim_dir") or DEFAULT_ANIM_DIR
    HOST_SIZE = 344
    fn_cam = build_fn_cam()
    anim_loops = load_anim_loops(anim_dir, size=HOST_SIZE)
    caption_chunks = build_caption_chunks(lines)

    f_cap = ImageFont.truetype(FONT_CAPTION, 76)
    f_depth_34 = ImageFont.truetype(FONT_MONO, 34)
    f_depth_29 = ImageFont.truetype(FONT_MONO, 29)
    f_era = ImageFont.truetype(FONT_HUD_BOLD, 28)
    f_badge = ImageFont.truetype(FONT_HUD_BOLD, 34)
    f_src = ImageFont.truetype(FONT_HUD_MED, 24)

    rng = np.random.default_rng(7)
    particles = [(rng.uniform(30, W-30), rng.uniform(0, H), rng.uniform(2, 5.5), rng.uniform(18, 52), rng.uniform(0, 6.28)) for _ in range(28)]

    os.makedirs(os.path.dirname(out_mp4), exist_ok=True)
    enc_cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
        "-i", mix_wav,
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-preset", "medium", "-crf", str(sb.get("crf", 18)), "-pix_fmt", "yuv420p",
        *(["-maxrate", str(sb["maxrate"]), "-bufsize", str(sb.get("bufsize", sb["maxrate"]))] if sb.get("maxrate") else []),
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
        "-movflags", "+faststart", "-shortest",
        out_mp4
    ]
    enc = subprocess.Popen(enc_cmd, stdin=subprocess.PIPE) if samples is None else None

    # Track action transitions for smooth 6-frame cross-dissolve
    CROSSFADE_FRAMES = 6
    cur_action = None
    prev_action = None
    action_start_frame = 0
    prev_action_start_frame = 0
    last_badge = ""
    badge_change_frame = -100

    for (f0, f1, s) in shot_plan:
        s_len = f1 - f0
        raw_frames = decode_shot_frames(s["clip"], float(s["clip_start"]), s_len, fps, W, H)
        z0, z1 = float(s.get("zoom0", 1.0)), float(s.get("zoom1", 1.06))
        shake_amp = float(s.get("shake", 0.0))

        # Optional standalone-only visual return to the opening shot.
        loop_cfg = s.get("loop_end") if mode == "standalone" else None
        loop_start_g = n_frames
        loop_frames = []
        if loop_cfg:
            loop_start_g = max(f0, n_frames - int(round(float(loop_cfg.get("duration", 3.0)) * fps)))
            loop_count = n_frames - loop_start_g
            opening = sb["shots"][0]
            source_count = min(loop_count, int(round(float(loop_cfg.get("source_duration", 1.5)) * fps)) + 1)
            loop_frames = decode_shot_frames(opening["clip"], float(opening["clip_start"]), source_count, fps, W, H)

        is_boom_shot = (s.get("sfx") == "boom")

        for local_i in range(s_len):
            g_f = f0 + local_i
            t = g_f / fps
            u = local_i / max(1, s_len - 1)

            # 1. Base real moving video frame + smooth punch-zoom + impact micro-shake
            base_im = Image.fromarray(raw_frames[local_i], mode="RGB")
            zoom = z0 + (z1 - z0) * u
            if zoom > 1.001 or shake_amp > 0.1:
                cw = int(W / zoom)
                ch = int(H / zoom)
                cx = W // 2
                cy = H // 2
                if shake_amp > 0.1 and local_i < 12:
                    decay = (1.0 - local_i / 12.0) ** 2
                    cx += int(math.sin(local_i * 2.7) * shake_amp * decay)
                    cy += int(math.cos(local_i * 3.3) * shake_amp * decay)
                x0 = max(0, min(W - cw, cx - cw // 2))
                y0 = max(0, min(H - ch, cy - ch // 2))
                base_im = base_im.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.Resampling.BILINEAR)

            if loop_cfg and g_f >= loop_start_g and loop_frames:
                # Gently drift back through the opening swamp footage and meet its exact first frame.
                k = g_f - loop_start_g
                loop_u = k / max(1, loop_count - 1)
                remaining = 1.0 - loop_u
                eased = remaining  # Keep the swamp footage moving through the final frame.
                li = int(round(eased * (len(loop_frames) - 1)))
                loop_im = Image.fromarray(loop_frames[li], mode="RGB")
                # Return zoom to the opening framing, with no shake at the seam.
                lz = 1.0 + (float(opening.get("zoom0", 1.0)) - 1.0)
                lz += 0.06 * eased
                if lz > 1.001:
                    cw, ch = int(W / lz), int(H / lz)
                    x0, y0 = max(0, W // 2 - cw // 2), max(0, H // 2 - ch // 2)
                    loop_im = loop_im.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.Resampling.BILINEAR)
                fade_frames = max(1, int(round(float(loop_cfg.get("crossfade", 0.75)) * fps)))
                alpha = min(1.0, k / float(fade_frames))
                alpha = alpha * alpha * (3.0 - 2.0 * alpha)
                base_im = Image.blend(base_im, loop_im, alpha)

            frame = base_im.convert("RGBA")
            frame.alpha_composite(vignette)

            # Find active VO line metadata
            cur_ln = lines[-1]
            for ln in lines:
                if float(ln["start_s"]) - 0.05 <= t <= float(ln["end_s"]) + 0.16:
                    cur_ln = ln
                    break

            action = cur_ln["pose"]
            if action not in anim_loops:
                action = "talking"
            if action != cur_action:
                prev_action = cur_action
                prev_action_start_frame = action_start_frame
                cur_action = action
                action_start_frame = g_f

            badge = cur_ln["badge"]
            if badge != last_badge:
                last_badge = badge
                badge_change_frame = g_f

            ln_u = max(0.0, min(1.0, (t - float(cur_ln["start_s"])) / max(0.1, float(cur_ln["duration_s"]))))
            depth_ft = int(round(cur_ln["depth_start"] + (cur_ln["depth_end"] - cur_ln["depth_start"]) * ln_u))

            # 2. Subtle floating underwater cyan particles
            ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(ov)
            for px, py0, pr, pspd, pph in particles:
                py = (py0 - t * pspd) % H
                px_w = px + math.sin(t * 1.4 + pph) * 14.0
                d.ellipse([px_w - pr, py - pr, px_w + pr, py + pr], fill=(0, 229, 255, 42))

            # 3. Sleek Glowing Cyan/White HUD (Top Safe Zone y=118..226)
            # Top-Left: Live Depth Meter Pill (widened to 404px with auto-fit font so 4-5 digit depths NEVER overflow!)
            hud_x0, hud_y0, hud_x1, hud_y1 = 40, 118, 444, 226
            d.rounded_rectangle([hud_x0, hud_y0, hud_x1, hud_y1], radius=20, fill=(*DARK_BG, 195), outline=(*CYAN, 235), width=3)
            pulse = int(140 + 115 * (0.5 + 0.5 * math.sin(t * 7.5)))
            d.ellipse([hud_x0 + 20, hud_y0 + 26, hud_x0 + 36, hud_y0 + 42], fill=(*CYAN, pulse))
            # Meter label/unit are storyboard-configurable; defaults keep Pilot #1 exactly as approved.
            _m_pre = str(sb.get("meter_prefix", "DEPTH")).strip()
            _m_suf = str(sb.get("meter_suffix", "FT")).strip()
            _m_comma = bool(sb.get("meter_thousands_comma", True))
            _m_val = f"{depth_ft:,}" if _m_comma else f"{depth_ft}"
            depth_txt = " ".join(x for x in (_m_pre, _m_val, _m_suf) if x)
            depth_x = hud_x0 + 48
            max_depth_w = (hud_x1 - 20) - depth_x
            bb_d = d.textbbox((0, 0), depth_txt, font=f_depth_34)
            f_d_use = f_depth_34 if (bb_d[2] - bb_d[0]) <= max_depth_w else f_depth_29
            d.text((depth_x, hud_y0 + 21), depth_txt, font=f_d_use, fill=(*WHITE, 255))
            d.text((hud_x0 + 22, hud_y0 + 70), cur_ln["era"], font=f_era, fill=(*CYAN_BRIGHT, 255))

            # Top-Right: Animated Threat/Species Callout Badge + Source Chip (20px clean gap from left pill)
            b_age = (g_f - badge_change_frame) / fps
            pop_y = int(max(0.0, 1.0 - b_age * 5.0) * -18)
            bx0, by0, bx1, by1 = 464, 118 + pop_y, 1040, 226 + pop_y
            d.rounded_rectangle([bx0, by0, bx1, by1], radius=20, fill=(*DARK_BG, 195), outline=(*CYAN, 235), width=3)
            d.text(((bx0 + bx1) // 2, by0 + 38), badge, font=f_badge, fill=(*WHITE, 255), anchor="mm")
            src_txt = f"SOURCE: {cur_ln['source']}" if cur_ln["source"] else str(sb.get("default_chip", "POV SURVIVAL • PART 1"))
            d.text(((bx0 + bx1) // 2, by0 + 82), src_txt, font=f_src, fill=(*CYAN_BRIGHT, 230), anchor="mm")

            # Right-edge sleek scrolling vertical depth ruler
            rx = W - 26
            d.line([(rx, 310), (rx, 920)], fill=(*CYAN, 90), width=2)
            scroll_off = int((depth_ft * 0.45) % 40)
            for ty in range(320, 910, 40):
                yy = ty - scroll_off
                if 310 <= yy <= 920:
                    d.line([(rx - 14, yy), (rx, yy)], fill=(*CYAN, 160), width=2)

            # 4. Bold High-Contrast Rolling Captions (cap_y=1115, completely clear of FroggerNauter's helmet!)
            active_chunk = None
            for ch in caption_chunks:
                if ch["start"] - 0.04 <= t <= ch["end"] + 0.06:
                    active_chunk = ch
                    break
            if active_chunk:
                words_grp = active_chunk["words"]
                space_w = 18
                word_boxes = []
                tot_w = 0
                for (w_txt, ws, we) in words_grp:
                    up = w_txt.upper()
                    bb = d.textbbox((0, 0), up, font=f_cap)
                    ww = bb[2] - bb[0]
                    word_boxes.append((up, ws, we, ww))
                    tot_w += ww + space_w
                tot_w -= space_w

                cap_y = 1115
                # Caption fit guard: shrink the caption font only when a row would exceed the safe width.
                # Rows that already fit (every Pilot #1 row) render exactly as before.
                CAP_SAFE_W = 1000
                if tot_w <= 940:
                    row_sets = [word_boxes]
                else:
                    _mid = (len(word_boxes) + 1) // 2
                    row_sets = [word_boxes[:_mid], word_boxes[_mid:]]
                widest_row = max(sum(x[3] for x in rs) + space_w * (len(rs) - 1) for rs in row_sets)
                f_cap_use = f_cap
                if widest_row > CAP_SAFE_W:
                    fit_size = max(40, int(76 * CAP_SAFE_W / widest_row))
                    f_cap_use = ImageFont.truetype(FONT_CAPTION, fit_size)
                    word_boxes = []
                    tot_w = 0
                    for (up, ws, we, ww) in [x for rs in row_sets for x in rs]:
                        bb = d.textbbox((0, 0), up, font=f_cap_use)
                        nw = bb[2] - bb[0]
                        word_boxes.append((up, ws, we, nw))
                        tot_w += nw + space_w
                    tot_w -= space_w
                if tot_w <= 940:
                    cur_x = (W - tot_w) // 2
                    for (up, ws, we, ww) in word_boxes:
                        is_active = (ws - 0.03 <= t <= we + 0.05)
                        col = (*CYAN_BRIGHT, 255) if is_active else (*WHITE, 255)
                        dy_pop = -8 if is_active else 0
                        d.text((cur_x, cap_y + dy_pop + 5), up, font=f_cap_use, fill=(0, 0, 0, 210), stroke_width=10, stroke_fill=(0, 0, 0, 220))
                        d.text((cur_x, cap_y + dy_pop), up, font=f_cap_use, fill=col, stroke_width=8, stroke_fill=(5, 14, 24, 255))
                        cur_x += ww + space_w
                else:
                    mid = (len(word_boxes) + 1) // 2
                    for row_i, row_words in enumerate([word_boxes[:mid], word_boxes[mid:]]):
                        rw = sum(x[3] for x in row_words) + space_w * (len(row_words) - 1)
                        cur_x = (W - rw) // 2
                        ry = cap_y - 34 + row_i * 86
                        for (up, ws, we, ww) in row_words:
                            is_active = (ws - 0.03 <= t <= we + 0.05)
                            col = (*CYAN_BRIGHT, 255) if is_active else (*WHITE, 255)
                            dy_pop = -6 if is_active else 0
                            d.text((cur_x, ry + dy_pop + 5), up, font=f_cap_use, fill=(0, 0, 0, 210), stroke_width=10, stroke_fill=(0, 0, 0, 220))
                            d.text((cur_x, ry + dy_pop), up, font=f_cap_use, fill=col, stroke_width=8, stroke_fill=(5, 14, 24, 255))
                            cur_x += ww + space_w

            frame.alpha_composite(ov)

            # 5. Fluidly Animated Spaceman FroggerNauter (inside the bottom-left FN-CAM comms monitor)
            cur_frames = anim_loops[cur_action]
            cur_idx = ping_pong_idx(g_f - action_start_frame, len(cur_frames))
            host_im = cur_frames[cur_idx]

            # Smooth 6-frame cross-dissolve when switching actions
            age_frames = g_f - action_start_frame
            if prev_action is not None and age_frames < CROSSFADE_FRAMES:
                prev_frames = anim_loops[prev_action]
                prev_idx = ping_pong_idx(g_f - prev_action_start_frame, len(prev_frames))
                blend_a = (age_frames + 1) / float(CROSSFADE_FRAMES + 1)
                host_im = Image.blend(prev_frames[prev_idx], host_im, blend_a)

            # Voice-reactive scale/lean and boom-SFX recoil micro-shake inside FN-CAM
            rms_v = float(smooth_rms[g_f])
            recoil_x, recoil_y = 0, 0
            if is_boom_shot and g_f > 0 and local_i < 10:
                r_dec = (1.0 - local_i / 10.0) ** 2
                recoil_x = int(round(math.sin(local_i * 3.1) * 9.0 * r_dec))
                recoil_y = int(round(math.cos(local_i * 2.5) * 7.0 * r_dec))

            composite_fn_cam(frame, host_im, fn_cam, t, rms_v, recoil_x, recoil_y, HOST_SIZE)

            # Subtle 4-frame flash transition on big monster reveal booms (not frame 0 so loop seam is seamless)
            if local_i == 0 and g_f > 0 and is_boom_shot:
                flash = Image.new("RGBA", (W, H), (0, 229, 255, 38))
                frame.alpha_composite(flash)

            if samples is not None:
                if g_f in samples:
                    frame.convert('RGB').save(samples[g_f])
            else:
                enc.stdin.write(frame.convert('RGB').tobytes())

    if samples is not None:
        return
    enc.stdin.close()
    ret = enc.wait()
    if ret != 0:
        raise RuntimeError(f"ffmpeg encoder failed with exit code {ret}")

    if mode == "standalone":
        manifest = {
            "episode_id": sb["episode_id"],
            "title": sb["title"],
            "series": sb["series"],
            "part": sb["part"],
            "standalone_mp4": out_mp4,
            "standalone_duration_s": round(total_s, 3),
            "chapter_body_duration_s": round(float(tl["body_duration_s"]), 3),
            "loop_bridge_duration_s": round(float(tl["loop_bridge_duration_s"]), 3),
            "main_body_vo": sb["main_body_vo"],
            "loop_bridge_vo": sb["loop_bridge_vo"],
            "storyboard_json": os.path.abspath(sb.get("_storyboard_path", "")),
            "host_mode": "fluid_animated_loops_v2_fn_cam",
            "compilation_notes": "Run assemble_short.py --mode chapter to render the clean loop-free chapter for 10+ min YouTube compilations."
        }
        # Store repo-relative paths so the manifest stays portable across machines.
        for k in ("standalone_mp4", "main_body_vo", "loop_bridge_vo", "storyboard_json"):
            v = manifest.get(k)
            if v and os.path.isabs(v):
                try:
                    manifest[k] = os.path.relpath(v, REPO_ROOT)
                except ValueError:
                    pass
        with open(sb["chapter_manifest"], "w") as fh:
            json.dump(manifest, fh, indent=2)
    print(f"RENDER COMPLETE [{mode}]: {out_mp4} ({total_s:.2f}s, {n_frames} frames)")


def main():
    ap = argparse.ArgumentParser(description="FroggerNauter v2 Reusable Short Assembly Engine")
    ap.add_argument("--storyboard", required=True, help="Path to episode storyboard.json")
    ap.add_argument("--mode", choices=["standalone", "chapter"], default="standalone")
    ap.add_argument("--crf", type=int, default=None,
                    help="Override storyboard 'crf' (default 18 = approved master quality; use 20-21 to keep review MP4s under 35-40 MB)")
    args = ap.parse_args()
    with open(args.storyboard) as fh:
        sb = json.load(fh)
    sb["_storyboard_path"] = args.storyboard
    resolve_sb_paths(sb, args.storyboard)
    if args.crf is not None:
        sb["crf"] = args.crf
    render_video(sb, mode=args.mode)


if __name__ == "__main__":
    main()
