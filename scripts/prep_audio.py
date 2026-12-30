#!/usr/bin/env python3
"""
prep_audio.py - FroggerNauter v2 voice prep (portable version of the approved Pilot #1 prep).

Takes the raw per-line Chatterbox WAVs, tightens silences, concatenates the BODY lines and the
LOOP BRIDGE line separately, applies Ben's locked Butcher polish chain + two-pass linear loudnorm
(-16 LUFS, TP -1.7), and writes audio/vo_timeline.json with per-frame RMS for the voice-reactive lean.

Usage:
  python3 scripts/prep_audio.py --episode episodes/ep03-ice-age

Expects <episode>/line_specs.json:
{
  "lines": [
    {"name": "L01_hook", "file": "voice/L01_hook.wav", "text": "...", "segment": "body",
     "pose": "talking", "depth_start": 0, "depth_end": 45, "era": "SURFACE DROP",
     "badge": "ABYSSAL POV", "source": ""},
    ...
    {"name": "L12_loop_bridge", "file": "voice/L12_loop_bridge.wav", "text": "...",
     "segment": "loop_bridge", "pose": "pointing", ...}
  ]
}
"file" is relative to the episode folder. Exactly ONE line must have segment "loop_bridge" and it must be last.
Never time-stretch (no atempo) and never pitch-shift.
"""
import argparse, json, os, subprocess
import numpy as np
import soundfile as sf
import librosa

SR = 44100


def tighten_silence(path, max_gap_s=0.11, is_last_loop=False):
    a, sr = sf.read(path, dtype="float32")
    if a.ndim > 1:
        a = a.mean(axis=1)
    if sr != SR:
        a = librosa.resample(a, orig_sr=sr, target_sr=SR)
    intervals = librosa.effects.split(a, top_db=32, frame_length=1024, hop_length=256)
    parts = []
    max_gap = int(max_gap_s * SR)
    for idx, (s, e) in enumerate(intervals):
        s0 = max(0, s - int(0.022 * SR))
        e0 = min(len(a), e + int(0.022 * SR))
        if idx > 0:
            prev_e = min(len(a), intervals[idx - 1][1] + int(0.022 * SR))
            gap = s0 - prev_e
            if gap > max_gap:
                parts.append(np.zeros(max_gap, dtype="float32"))
            elif gap > 0:
                parts.append(a[prev_e:s0])
        parts.append(a[s0:e0])
    out = np.concatenate(parts) if parts else a
    if is_last_loop:
        out, _ = librosa.effects.trim(out, top_db=34)
        fade = int(0.012 * SR)
        if len(out) > fade * 2:
            out[-fade:] *= np.linspace(1.0, 0.0, fade, dtype="float32")
    return out


POLISH = "highpass=f=85,equalizer=f=3100:t=q:w=1.1:g=1.8,acompressor=threshold=-20dB:ratio=2:attack=8:release=120:makeup=1.5"


def polish_wav(in_wav, out_wav):
    p1 = subprocess.run([
        "ffmpeg", "-y", "-i", in_wav,
        "-af", f"{POLISH},loudnorm=I=-16:TP=-1.7:LRA=11:print_format=json",
        "-f", "null", "-"
    ], capture_output=True, text=True, check=True)
    jstart = p1.stderr.rfind("{")
    jend = p1.stderr.rfind("}") + 1
    stats = json.loads(p1.stderr[jstart:jend])
    ln = (f"loudnorm=I=-16:TP=-1.7:LRA=11:linear=true:"
          f"measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
          f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:"
          f"offset={stats['target_offset']}")
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-i", in_wav,
        "-af", f"{POLISH},{ln}",
        "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", out_wav
    ], check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", required=True, help="Episode folder, e.g. episodes/ep03-ice-age")
    ap.add_argument("--specs", default="line_specs.json")
    args = ap.parse_args()
    EP = os.path.abspath(args.episode)
    with open(os.path.join(EP, args.specs)) as fh:
        specs = json.load(fh)["lines"]
    bridges = [i for i, l in enumerate(specs) if l["segment"] == "loop_bridge"]
    if bridges != [len(specs) - 1]:
        raise SystemExit("line_specs.json must contain exactly one loop_bridge line, and it must be last")

    os.makedirs(os.path.join(EP, "audio"), exist_ok=True)
    body_parts, bridge_parts, timeline = [], [], []
    cur_t = 0.0
    INTER_GAP = 0.13
    for idx, l in enumerate(specs):
        seg = l["segment"]
        a = tighten_silence(os.path.join(EP, l["file"]), max_gap_s=0.11, is_last_loop=(seg == "loop_bridge"))
        dur = len(a) / SR
        start_t = cur_t
        end_t = start_t + dur
        timeline.append({
            "name": l["name"], "text": l["text"], "segment": seg, "pose": l.get("pose", "talking"),
            "start_s": round(start_t, 4), "end_s": round(end_t, 4), "duration_s": round(dur, 4),
            "depth_start": l.get("depth_start", 0), "depth_end": l.get("depth_end", 0),
            "era": l.get("era", ""), "badge": l.get("badge", ""), "source": l.get("source", ""),
        })
        if seg == "body":
            body_parts.append(a)
            if idx < len(specs) - 1:
                body_parts.append(np.zeros(int(INTER_GAP * SR), dtype="float32"))
                cur_t = end_t + INTER_GAP
            else:
                cur_t = end_t
        else:
            bridge_parts.append(a)
            cur_t = end_t

    body_raw = np.concatenate(body_parts)
    bridge_raw = np.concatenate(bridge_parts)
    full_raw = np.concatenate([body_raw, bridge_raw])
    A = lambda n: os.path.join(EP, "audio", n)
    sf.write(A("main_body_raw.wav"), body_raw, SR, subtype="PCM_16")
    sf.write(A("loop_bridge_raw.wav"), bridge_raw, SR, subtype="PCM_16")
    sf.write(A("standalone_raw.wav"), full_raw, SR, subtype="PCM_16")
    for n in ("main_body", "loop_bridge", "standalone"):
        polish_wav(A(f"{n}_raw.wav"), A(f"{n}_vo.wav"))

    vo_full, _ = sf.read(A("standalone_vo.wav"), dtype="float32")
    total_s = len(vo_full) / SR
    fps = 30
    n_frames = int(np.ceil(total_s * fps))
    hop = int(SR / fps)
    rms_list = []
    for f in range(n_frames):
        seg = vo_full[f * hop:(f + 1) * hop]
        rms_list.append(round(float(np.sqrt(np.mean(seg ** 2))) if len(seg) else 0.0, 5))
    with open(A("vo_timeline.json"), "w") as fh:
        json.dump({
            "total_duration_s": round(total_s, 3),
            "body_duration_s": round(len(body_raw) / SR, 3),
            "loop_bridge_duration_s": round(len(bridge_raw) / SR, 3),
            "fps": fps, "n_frames": n_frames, "lines": timeline, "frame_rms": rms_list,
        }, fh, indent=2)
    print(f"VO READY: total={total_s:.2f}s (body={len(body_raw)/SR:.2f}s + loop_bridge={len(bridge_raw)/SR:.2f}s)")
    if not (62.0 <= total_s <= 70.0):
        print("WARNING: standalone total is outside the 62-70 s target window")


if __name__ == "__main__":
    main()
