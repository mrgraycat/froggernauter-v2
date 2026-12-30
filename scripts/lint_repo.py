#!/usr/bin/env python3
"""
lint_repo.py - CI checks for mrgraycat/froggernauter-v2.
- py_compile every scripts/*.py
- every episodes/*/storyboard.json parses and has the required fields; referenced files exist
- every episode folder has SOURCING.md
- no tracked file over 40 MB (GitHub warns at 50 MB, rejects at 100 MB)
- no committed RGBA frame dumps, scratch folders, or __pycache__
"""
import glob, json, os, py_compile, subprocess, sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(REPO_ROOT)
errors = []

for p in sorted(glob.glob("scripts/*.py")):
    try:
        py_compile.compile(p, doraise=True, cfile=os.path.join("/tmp", os.path.basename(p) + "c"))
    except py_compile.PyCompileError as e:
        errors.append(f"py_compile failed: {p}: {e}")
print(f"py_compile checked {len(glob.glob('scripts/*.py'))} scripts")

REQUIRED = ["episode_id", "title", "series", "part", "fps", "width", "height", "vo_timeline",
            "standalone_vo", "main_body_vo", "loop_bridge_vo", "output_mp4", "chapter_manifest", "shots"]
SHOT_REQUIRED = ["clip", "clip_start", "dur"]

for ep in sorted(glob.glob("episodes/*/")):
    ep = ep.rstrip("/")
    if not os.path.exists(os.path.join(ep, "SOURCING.md")):
        errors.append(f"{ep}: missing SOURCING.md (science sourcing must come before the script)")
    sb_path = os.path.join(ep, "storyboard.json")
    if not os.path.exists(sb_path):
        errors.append(f"{ep}: missing storyboard.json")
        continue
    try:
        sb = json.load(open(sb_path))
    except Exception as e:
        errors.append(f"{sb_path}: invalid JSON: {e}")
        continue
    for k in REQUIRED:
        if k not in sb:
            errors.append(f"{sb_path}: missing required field '{k}'")
    if (sb.get("width"), sb.get("height"), sb.get("fps")) != (1080, 1920, 30):
        errors.append(f"{sb_path}: must be 1080x1920 at 30 fps")
    for i, s in enumerate(sb.get("shots", [])):
        for k in SHOT_REQUIRED:
            if k not in s:
                errors.append(f"{sb_path}: shot {i} missing '{k}'")
        d = float(s.get("dur", 0))
        if not (0.5 <= d <= 6.5):
            errors.append(f"{sb_path}: shot {i} duration {d}s outside 0.5-6.5 s")
    for k in ("vo_timeline", "standalone_vo", "main_body_vo", "loop_bridge_vo"):
        v = sb.get(k)
        if v and not os.path.exists(v if os.path.isabs(v) else os.path.join(ep, v)):
            errors.append(f"{sb_path}: {k} -> {v} not found")
    for i, s in enumerate(sb.get("shots", [])):
        v = s.get("clip", "")
        if v and not os.path.exists(v if os.path.isabs(v) else os.path.join(ep, v)):
            errors.append(f"{sb_path}: shot {i} clip {v} not found")
    tl_p = sb.get("vo_timeline")
    tl_p = tl_p if (tl_p and os.path.isabs(tl_p)) else os.path.join(ep, tl_p or "")
    if tl_p and os.path.exists(tl_p):
        tl = json.load(open(tl_p))
        segs = [l.get("segment") for l in tl.get("lines", [])]
        if segs.count("loop_bridge") != 1 or (segs and segs[-1] != "loop_bridge"):
            errors.append(f"{tl_p}: needs exactly one loop_bridge line and it must be last")
        for l in tl.get("lines", []):
            if l.get("pose") not in ("talking", "pointing", "shocked", "deadpan"):
                errors.append(f"{tl_p}: line {l.get('name')} has unknown pose {l.get('pose')}")
    print(f"checked {ep}")

tracked = subprocess.run(["git", "ls-files"], capture_output=True, text=True).stdout.split("\n")
for f in tracked:
    if not f or not os.path.exists(f):
        continue
    mb = os.path.getsize(f) / 1e6
    if mb > 40:
        errors.append(f"{f}: {mb:.1f} MB exceeds the 40 MB repo file cap")
    if "__pycache__" in f or f.endswith(".pyc"):
        errors.append(f"{f}: committed Python cache")
    if f.startswith("work/") or "/fncam-work/" in f or "/music-work/" in f:
        errors.append(f"{f}: scratch/build output must not be committed")
    parts = f.split("/")
    if len(parts) >= 3 and parts[0] == "work":
        errors.append(f"{f}: build folder committed")

if errors:
    print("\nLINT FAILED:")
    for e in errors:
        print(" -", e)
    sys.exit(1)
print("LINT OK")
