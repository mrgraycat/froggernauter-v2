#!/usr/bin/env python3
"""
make_qa_stills.py - Stills-first QA sheets for a FroggerNauter v2 episode.

Usage:
  python3 scripts/make_qa_stills.py --episode episodes/ep03-ice-age [--video path/to/review.mp4] [--chapter]

Writes into <episode>/qa/:
  contact_sheet.jpg   12 evenly spaced frames across the standalone cut (check motion, framing, FN-CAM)
  loop_seam.jpg       last frame | first frame side by side + amplified difference (seamless loop check)
  hud_max_width.jpg   the frame(s) where HUD text is longest (max-digit meter, longest badge/source/era,
                      longest caption) - verify zero overflow, clipping, or overlap with FN-CAM
  qa_report.json      durations, decode check, loudness (volumedetect), file size, longest HUD strings
"""
import argparse, json, os, re, subprocess, sys
from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageStat

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LABEL_FONT = os.path.join(REPO_ROOT, "assets", "fonts", "BarlowCondensed-ExtraBold.ttf")
MAX_MB = 40.0


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def probe_duration(path):
    r = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path])
    return float(r.stdout.strip())


def grab(path, t, out):
    r = run(["ffmpeg", "-y", "-v", "error", "-ss", f"{max(0.0, t):.3f}", "-i", path, "-frames:v", "1", out])
    if r.returncode != 0 or not os.path.exists(out):
        # fall back to the last decodable frame (e.g. when t is past the end)
        run(["ffmpeg", "-y", "-v", "error", "-sseof", "-0.1", "-i", path, "-frames:v", "1", out])
    return Image.open(out).convert("RGB")


def label(im, text, size=34):
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype(LABEL_FONT, size)
    bb = d.textbbox((0, 0), text, font=f)
    d.rectangle([0, 0, bb[2] + 20, bb[3] + 16], fill=(0, 0, 0))
    d.text((10, 6), text, font=f, fill=(110, 245, 255))
    return im


def fmt_meter(v, prefix, suffix, comma):
    n = int(round(float(v)))
    num = f"{n:,}" if comma else str(n)
    return f"{prefix} {num} {suffix}".strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", required=True)
    ap.add_argument("--video", default=None)
    ap.add_argument("--chapter", action="store_true", help="QA the chapter render instead of the standalone")
    ap.add_argument('--preflight', action='store_true')
    a = ap.parse_args()
    EP = os.path.abspath(a.episode)
    slug = os.path.basename(EP)
    sb_path = os.path.join(EP, "storyboard.json")
    sb = json.load(open(sb_path))
    tl = json.load(open(os.path.join(EP, sb["vo_timeline"])))
    video = a.video or os.path.join(EP, sb["output_mp4"])
    if a.chapter and not a.video:
        video = video.replace(".mp4", "_chapter.mp4")
    if not a.preflight and not os.path.exists(video):
        sys.exit(f"Missing video: {video}")
    qa = os.path.join(EP, "qa")
    os.makedirs(qa, exist_ok=True)
    tmp = os.path.join(REPO_ROOT, "work", "qa_tmp", slug)
    os.makedirs(tmp, exist_ok=True)
    if a.preflight:
        from assemble_short import render_video, resolve_sb_paths, build_caption_chunks, FONT_CAPTION
        dur = round(tl['total_duration_s'] * 30) / 30
        samples = {}
        def sample(t):
            i = min(round(dur * 30)-1, round(t*30))
            return samples.setdefault(i, os.path.join(tmp, f'{i}.png'))
        for i in range(12):
            sample((i + .5)*dur/12)
        sample(0)
        sample(dur-1/30)
        for line in tl['lines']:
            for frac in (.08, .5, .92):
                sample(line['start_s'] + frac*(line['end_s']-line['start_s']))
        font = ImageFont.truetype(FONT_CAPTION, 76)
        widest = max(build_caption_chunks(tl['lines']), key=lambda c: font.getlength(' '.join(w[0] for w in c['words']).upper()))
        sample((widest['start']+widest['end'])/2)
        resolved = json.loads(json.dumps(sb))
        resolve_sb_paths(resolved, sb_path)
        render_video(resolved, samples=samples)
        def get_frame(path, t, out):
            return Image.open(sample(t)).convert('RGB')
    else:
        dur = probe_duration(video)
        get_frame = grab
    report = {"episode": slug, "video": os.path.relpath(video, REPO_ROOT), "duration_s": round(dur, 3)}

    # 1. Contact sheet: 12 frames, 4 columns x 3 rows
    cols, rows, cw = 4, 3, 360
    ch = 640
    sheet = Image.new("RGB", (cols * cw, rows * ch), (5, 14, 24))
    n = cols * rows
    for i in range(n):
        t = (i + 0.5) * dur / n
        fr = get_frame(video, t, os.path.join(tmp, f"cs_{i}.jpg")).resize((cw, ch), Image.LANCZOS)
        label(fr, f"{t:.1f}s", 30)
        sheet.paste(fr, ((i % cols) * cw, (i // cols) * ch))
    sheet.save(os.path.join(qa, "contact_sheet.jpg"), quality=90)

    # 2. Loop seam: last vs first frame
    last = get_frame(video, dur - 1.0 / 30.0, os.path.join(tmp, "last.jpg"))
    first = get_frame(video, 0.0, os.path.join(tmp, "first.jpg"))
    diff = ImageChops.difference(last, first)
    stat = ImageStat.Stat(diff)
    mean_diff = sum(stat.mean) / 3.0
    amp = diff.point(lambda p: min(255, p * 4))
    w, h = 540, 960
    seam = Image.new("RGB", (3 * w, h), (5, 14, 24))
    for i, (im, txt) in enumerate([(last, f"LAST FRAME ({dur - 1/30:.2f}s)"), (first, "FIRST FRAME (0.00s)"),
                                   (amp, f"DIFF x4  mean={mean_diff:.2f}")]):
        im = im.resize((w, h), Image.LANCZOS)
        label(im, txt, 32)
        seam.paste(im, (i * w, 0))
    seam.save(os.path.join(qa, "loop_seam.jpg"), quality=90)
    report["loop_seam_mean_abs_diff"] = round(mean_diff, 3)
    report["loop_seam_note"] = ("standalone should end on the same visual as it opens" if not a.chapter
                                else "chapter mode has no loop bridge; seam check is informational")

    # 3. HUD max-width check: find lines with the longest HUD strings
    prefix = str(sb.get("meter_prefix", "DEPTH")).strip()
    suffix = str(sb.get("meter_suffix", "FT")).strip()
    comma = bool(sb.get("meter_thousands_comma", True))
    lines = tl["lines"] if not a.chapter else [l for l in tl["lines"] if l["segment"] == "body"]
    cands = {}
    def meter_len(l):
        return max(len(fmt_meter(l.get("depth_start", 0), prefix, suffix, comma)),
                   len(fmt_meter(l.get("depth_end", 0), prefix, suffix, comma)))
    # rank by meter string length, then by the numeric value (so 4-digit depths like 3,600 beat 1,117)
    cands["longest_meter"] = max(lines, key=lambda l: (meter_len(l), max(float(l.get("depth_start", 0)), float(l.get("depth_end", 0)))))
    cands["longest_badge"] = max(lines, key=lambda l: len(l.get("badge", "")))
    cands["longest_source"] = max(lines, key=lambda l: len(l.get("source", "")))
    cands["longest_era"] = max(lines, key=lambda l: len(l.get("era", "")))
    cands["longest_caption_line"] = max(lines, key=lambda l: len(l.get("text", "")))
    picks, seen = [], set()
    for k, l in cands.items():
        key = l["name"]
        if key in seen:
            for p in picks:
                if p[1]["name"] == key:
                    p[0].append(k)
            continue
        seen.add(key)
        picks.append([[k], l])
    if a.preflight:
        picks.append([['widest chunk'], dict(name='chunk', start_s=widest['start'], end_s=widest['end'])])
    pw, ph = 540, 960
    hud = Image.new("RGB", (len(picks) * pw, ph), (5, 14, 24))
    longest = {}
    for i, (keys, l) in enumerate(picks):
        if "longest_meter" in keys:
            # sample where the meter is at its largest value within the line
            frac = 0.92 if float(l.get("depth_end", 0)) >= float(l.get("depth_start", 0)) else 0.08
        else:
            frac = 0.5
        t = float(l["start_s"]) + frac * (float(l["end_s"]) - float(l["start_s"]))
        fr = get_frame(video, t, os.path.join(tmp, f"hud_{i}.jpg")).resize((pw, ph), Image.LANCZOS)
        label(fr, f"{'+'.join(keys)} @ {t:.1f}s", 28)
        hud.paste(fr, (i * pw, 0))
    for k, l in cands.items():
        longest[k] = {
            "line": l["name"],
            "meter": [fmt_meter(l.get("depth_start", 0), prefix, suffix, comma), fmt_meter(l.get("depth_end", 0), prefix, suffix, comma)],
            "badge": l.get("badge", ""), "source": l.get("source", ""), "era": l.get("era", ""), "text": l.get("text", ""),
        }
    hud.save(os.path.join(qa, "hud_max_width.jpg"), quality=92)
    report["longest_hud_strings"] = longest

    if a.preflight:
        return
    # 4. Decode, loudness, size
    dec = run(["ffmpeg", "-v", "error", "-i", video, "-f", "null", "-"])
    report["decode"] = "DECODE_OK" if dec.returncode == 0 and not dec.stderr.strip() else "DECODE_ERRORS"
    if dec.stderr.strip():
        report["decode_errors"] = dec.stderr.strip()[-2000:]
    vol = run(["ffmpeg", "-hide_banner", "-i", video, "-af", "volumedetect", "-vn", "-f", "null", "-"]).stderr
    m = re.search(r"mean_volume:\s*(-?[\d.]+) dB", vol)
    x = re.search(r"max_volume:\s*(-?[\d.]+) dB", vol)
    report["mean_volume_db"] = float(m.group(1)) if m else None
    report["max_volume_db"] = float(x.group(1)) if x else None
    size_mb = os.path.getsize(video) / 1e6
    report["size_mb"] = round(size_mb, 2)
    checks = {
        "decode_ok": report["decode"] == "DECODE_OK",
        "size_under_40mb": size_mb < MAX_MB,
        "mean_in_-15.5_to_-16.0": report["mean_volume_db"] is not None and -16.05 <= report["mean_volume_db"] <= -15.45,
        "peak_at_or_below_-1.0": report["max_volume_db"] is not None and report["max_volume_db"] <= -1.0,
    }
    if not a.chapter:
        checks["standalone_62_to_70s"] = 62.0 <= dur <= 70.5
    report["checks"] = checks
    report["all_auto_checks_pass"] = all(checks.values())
    with open(os.path.join(qa, "qa_report.json"), "w") as fh:
        json.dump(report, fh, indent=2)
    print(json.dumps(report, indent=2))
    print("QA STILLS:", ", ".join(os.path.join(qa, f) for f in ("contact_sheet.jpg", "loop_seam.jpg", "hud_max_width.jpg")))
    if not report["all_auto_checks_pass"]:
        print("QA AUTO-CHECK FAILED:", [k for k, v in checks.items() if not v])
        sys.exit(2)


if __name__ == "__main__":
    main()
