#!/usr/bin/env python3
"""Generate FroggerNauter v2 Butcher-style voiceover lines using Ben's locked ChatterboxTTS reference."""
import argparse, json, os, sys
import numpy as np
import soundfile as sf
import librosa
import torch
from chatterbox.tts import ChatterboxTTS

TARGET_SR = 44100
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF_CLIP = os.path.join(REPO_ROOT, "voice", "ben-barkimedes-ref-clip.wav")

def median_f0(audio, sr):
    try:
        f0, _, _ = librosa.pyin(audio, fmin=70, fmax=400, sr=sr)
        vals = f0[~np.isnan(f0)]
        return float(np.median(vals)) if len(vals) else None
    except Exception:
        return None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("lines_json")
    ap.add_argument("--out", required=True)
    ap.add_argument("--threads", type=int, default=8)
    args = ap.parse_args()

    if not os.path.exists(REF_CLIP):
        sys.exit(f"Missing ref clip: {REF_CLIP}")

    with open(args.lines_json) as fh:
        data = json.load(fh)
    lines = data["lines"] if isinstance(data, dict) else data

    torch.set_num_threads(args.threads)
    model = ChatterboxTTS.from_pretrained(device="cpu")
    os.makedirs(args.out, exist_ok=True)

    report = []
    total_dur = 0.0
    for item in lines:
        seed = int(item.get("seed", 21))
        torch.manual_seed(seed)
        wav = model.generate(
            item["text"],
            audio_prompt_path=REF_CLIP,
            exaggeration=float(item.get("exaggeration", 0.60)),
            cfg_weight=float(item.get("cfg_weight", 0.68)),
            temperature=float(item.get("temperature", 0.68)),
        )
        a = wav.squeeze().detach().cpu().numpy().astype("float32")
        a, _ = librosa.effects.trim(a, top_db=36)
        if model.sr != TARGET_SR:
            a = librosa.resample(a, orig_sr=model.sr, target_sr=TARGET_SR)
        # Tight 35ms edge pad so lines flow with zero dead air
        pad = np.zeros(int(0.035 * TARGET_SR), dtype="float32")
        a = np.concatenate([pad, a, pad])
        out_path = os.path.join(args.out, f"{item['name']}.wav")
        sf.write(out_path, a, TARGET_SR, subtype="PCM_16")
        dur = len(a) / TARGET_SR
        total_dur += dur
        f0 = median_f0(a, TARGET_SR)
        print(f"{item['name']}: {dur:.2f}s | F0={round(f0,1) if f0 else '-'} Hz", flush=True)
        report.append({
            "name": item["name"],
            "text": item["text"],
            "file": out_path,
            "seed": seed,
            "duration_s": round(dur, 3),
            "median_f0_hz": round(f0, 1) if f0 else None,
        })

    print(f"TOTAL RAW VOICE DURATION: {total_dur:.2f}s")
    with open(os.path.join(args.out, "voice_report.json"), "w") as fh:
        json.dump({"total_duration_s": round(total_dur, 3), "lines": report}, fh, indent=2)

if __name__ == "__main__":
    main()
