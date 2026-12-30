#!/usr/bin/env python3
"""
Extract 30fps transparent RGBA frame loops from magenta-backdrop animated FroggerNauter videos.
- Uses OpenCV if available, else PIL + NumPy (zero scipy dependency)
- Border-connected chroma key removes 100% of exterior magenta with smooth anti-aliased edges + despill
- Interior glass helmet dome magenta is converted into true translucent cool-cyan glass (ocean shows through!)
- Warm coral/red tongue inside mouth is 100% preserved
- Generates QA contact sheet composited over an actual dark prehistoric ocean frame
"""
import os, subprocess, glob
from collections import deque
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

try:
    import cv2
    HAS_CV2 = True
except ImportError:
    HAS_CV2 = False

import argparse
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_ap = argparse.ArgumentParser(description="Extract 30 fps RGBA FroggerNauter loops from the magenta-screen raw MP4s.")
_ap.add_argument("--raw-dir", default=os.path.join(REPO_ROOT, "assets", "fn_anim_raw"),
                 help="Folder with talking/pointing/shocked/deadpan.mp4 (magenta backdrop)")
_ap.add_argument("--out-dir", default=os.path.join(REPO_ROOT, "work", "fn_anim"),
                 help="Gitignored build folder that receives <action>/frame_XXXX.png + anim_qa_sheet.jpg")
_ap.add_argument("--bg-clip", default=os.path.join(REPO_ROOT, "episodes", "ep01-prehistoric-ocean", "clips", "clip01_abyss_drop.mp4"),
                 help="Clip used only as the QA contact-sheet backdrop (falls back to a dark gradient if missing)")
_ARGS = _ap.parse_args() if __name__ == "__main__" else _ap.parse_args([])
BASE = _ARGS.out_dir
RAW_DIR = _ARGS.raw_dir
BG_CLIP = _ARGS.bg_clip

CLIPS = {
    "talking":  {"start": 0.15, "dur": 4.85},
    "pointing": {"start": 0.85, "dur": 4.15},
    "shocked":  {"start": 0.90, "dur": 4.10},
    "deadpan":  {"start": 0.85, "dur": 4.15},
}

def border_connected(mask_bool: np.ndarray) -> np.ndarray:
    H, W = mask_bool.shape
    if HAS_CV2:
        n_labels, labels = cv2.connectedComponents(mask_bool.astype(np.uint8), connectivity=4)
        border_labels = set()
        border_labels.update(np.unique(labels[0, :]))
        border_labels.update(np.unique(labels[-1, :]))
        border_labels.update(np.unique(labels[:, 0]))
        border_labels.update(np.unique(labels[:, -1]))
        border_labels.discard(0)
        return np.isin(labels, list(border_labels))
    # Pure PIL floodfill fallback (fast C implementation via ImageDraw.floodfill!)
    im = Image.fromarray((mask_bool.astype(np.uint8) * 255), mode="L")
    # Pad by 1px white border so a single floodfill from (0,0) catches all 4 borders!
    padded = Image.new("L", (W + 2, H + 2), 255)
    padded.paste(im, (1, 1))
    ImageDraw.floodfill(padded, (0, 0), 128)
    arr = np.array(padded)[1:-1, 1:-1]
    return arr == 128

def dilate(mask_bool: np.ndarray, iterations: int = 1) -> np.ndarray:
    if HAS_CV2:
        k = np.ones((3, 3), np.uint8)
        return cv2.dilate(mask_bool.astype(np.uint8), k, iterations=iterations) > 0
    im = Image.fromarray((mask_bool.astype(np.uint8) * 255), mode="L")
    for _ in range(iterations):
        im = im.filter(ImageFilter.MaxFilter(3))
    return np.array(im) > 127

def erode(mask_bool: np.ndarray, iterations: int = 1) -> np.ndarray:
    if HAS_CV2:
        k = np.ones((3, 3), np.uint8)
        return cv2.erode(mask_bool.astype(np.uint8), k, iterations=iterations) > 0
    im = Image.fromarray((mask_bool.astype(np.uint8) * 255), mode="L")
    for _ in range(iterations):
        im = im.filter(ImageFilter.MinFilter(3))
    return np.array(im) > 127

def gblur(arr_f32: np.ndarray, radius: float = 1.2) -> np.ndarray:
    if HAS_CV2:
        return cv2.GaussianBlur(arr_f32, (0, 0), sigmaX=radius)
    im = Image.fromarray(np.clip(arr_f32 * 255.0, 0, 255).astype(np.uint8), mode="L")
    im = im.filter(ImageFilter.GaussianBlur(radius=radius))
    return np.array(im, dtype=np.float32) / 255.0

def key_frame(rgb: np.ndarray, bg_rgb: np.ndarray) -> np.ndarray:
    H, W, _ = rgb.shape
    f = rgb.astype(np.float32)
    R, G, B = f[:, :, 0], f[:, :, 1], f[:, :, 2]
    r0, g0, b0 = float(bg_rgb[0]), float(bg_rgb[1]), float(bg_rgb[2])

    # Magenta excess metric
    mag = np.minimum(R, B) - G
    dist = np.sqrt((R - r0) ** 2 + (G - g0) ** 2 + (B - b0) ** 2)

    # 1. Exterior background: border-connected flood fill of magenta pixels
    bg_seed_mask = ((mag > 28.0) & (R > 125.0) & (B > 90.0)) | (dist < 52.0)
    ext_bg = border_connected(bg_seed_mask)

    alpha = np.where(ext_bg, 0.0, 1.0).astype(np.float32)

    # Soft anti-aliased edge zone (3px band bordering ext_bg)
    ext_dil = dilate(ext_bg, iterations=3)
    edge_band = ext_dil & (~ext_bg)
    edge_spill = np.clip((mag - 6.0) / 48.0, 0.0, 1.0)
    alpha = np.where(edge_band, np.minimum(alpha, 1.0 - edge_spill * 0.92), alpha)

    # 2. Interior clear glass helmet dome translucency (upper 56% of frame)
    yy = np.arange(H, dtype=np.float32)[:, None]
    in_upper = yy < (0.56 * H)
    glass_cand = (~ext_bg) & in_upper & (mag > 26.0) & (R > 130.0) & (B > 105.0) & ((R - B) < 105.0)
    # Morphological opening to drop tiny noise
    glass_cand = dilate(erode(glass_cand, iterations=1), iterations=1)
    glass_mask = gblur(glass_cand.astype(np.float32), radius=1.2)

    a_glass = np.clip((G - g0 + 18.0) / max(1.0, (255.0 - g0)), 0.16, 0.80)
    spec = np.clip((G - g0 - 15.0) / max(1.0, (230.0 - g0)), 0.0, 1.0)
    glass_R = 195.0 + 60.0 * spec
    glass_G = 235.0 + 20.0 * spec
    glass_B = 250.0 + 5.0 * spec

    out_R = R * (1.0 - glass_mask) + glass_R * glass_mask
    out_G = G * (1.0 - glass_mask) + glass_G * glass_mask
    out_B = B * (1.0 - glass_mask) + glass_B * glass_mask
    alpha = alpha * (1.0 - glass_mask) + a_glass * glass_mask

    # 3. Magenta edge despill on exterior rim & glass border
    rim = dilate(ext_bg | glass_cand, iterations=2) & (~ext_bg)
    rem_mag = np.maximum(0.0, np.minimum(out_R, out_B) - out_G)
    despill = np.where(rim & (rem_mag > 4.0) & ((out_R - out_B) < 95.0), rem_mag, 0.0)
    out_R = np.clip(out_R - despill * 0.85, 0.0, 255.0)
    out_B = np.clip(out_B - despill * 0.85, 0.0, 255.0)

    fringe = dilate(ext_bg, iterations=1) & (~ext_bg) & (rem_mag > 10.0)
    out_R = np.where(fringe, out_R * 0.72, out_R)
    out_G = np.where(fringe, out_G * 0.85, out_G)
    out_B = np.where(fringe, out_B * 0.78, out_B)

    alpha = np.clip(alpha, 0.0, 1.0)
    rgba = np.stack([
        np.clip(out_R, 0, 255).astype(np.uint8),
        np.clip(out_G, 0, 255).astype(np.uint8),
        np.clip(out_B, 0, 255).astype(np.uint8),
        np.clip(alpha * 255.0, 0, 255).astype(np.uint8),
    ], axis=-1)
    return rgba


def process_all():
    print("HAS_CV2:", HAS_CV2)
    for name, cfg in CLIPS.items():
        mp4 = f"{RAW_DIR}/{name}.mp4"
        tmp_dir = os.path.join(BASE, "_tmp", f"fn_frames_{name}")
        out_dir = f"{BASE}/{name}"
        os.makedirs(tmp_dir, exist_ok=True)
        os.makedirs(out_dir, exist_ok=True)
        for f in glob.glob(f"{tmp_dir}/*.png") + glob.glob(f"{out_dir}/*.png"):
            os.remove(f)

        subprocess.run([
            "ffmpeg", "-y", "-v", "error",
            "-ss", str(cfg["start"]), "-t", str(cfg["dur"]),
            "-i", mp4, "-vf", "fps=30",
            f"{tmp_dir}/raw_%04d.png"
        ], check=True)

        raw_files = sorted(glob.glob(f"{tmp_dir}/raw_*.png"))
        f0 = np.array(Image.open(raw_files[0]).convert("RGB"))
        corners = np.concatenate([
            f0[:16, :16].reshape(-1, 3),
            f0[:16, -16:].reshape(-1, 3),
            f0[-16:, :16].reshape(-1, 3),
            f0[-16:, -16:].reshape(-1, 3),
        ], axis=0)
        bg_rgb = np.median(corners, axis=0)
        print(f"{name}: {len(raw_files)} frames, measured backdrop RGB={bg_rgb.astype(int).tolist()}")

        for i, rf in enumerate(raw_files):
            rgb = np.array(Image.open(rf).convert("RGB"))
            rgba = key_frame(rgb, bg_rgb)
            im = Image.fromarray(rgba, mode="RGBA").resize((540, 540), Image.LANCZOS)
            im.save(f"{out_dir}/frame_{i:04d}.png", compress_level=1)

    ocean_tmp = os.path.join(BASE, "_qa_bg.png")
    if os.path.exists(BG_CLIP):
        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-ss", "1.5",
            "-i", BG_CLIP,
            "-frames:v", "1", ocean_tmp
        ], check=True)
        ocean_bg = Image.open(ocean_tmp).convert("RGBA")
    else:
        ocean_bg = Image.new("RGBA", (540, 540), (6, 22, 36, 255))
    ow, oh = ocean_bg.size
    side = min(ow, oh)
    ocean_sq = ocean_bg.crop(((ow - side) // 2, (oh - side) // 2, (ow + side) // 2, (oh + side) // 2)).resize((270, 270), Image.LANCZOS)

    names = ["talking", "pointing", "shocked", "deadpan"]
    cell = 270
    cols = 5
    sheet = Image.new("RGB", (cell * cols, cell * len(names)), (8, 18, 28))
    draw = ImageDraw.Draw(sheet)

    for r, name in enumerate(names):
        frames = sorted(glob.glob(f"{BASE}/{name}/frame_*.png"))
        idxs = [int(i * (len(frames) - 1) / (cols - 1)) for i in range(cols)]
        for c, idx in enumerate(idxs):
            bg = ocean_sq.copy()
            fg = Image.open(frames[idx]).convert("RGBA").resize((cell, cell), Image.LANCZOS)
            sh_a = fg.split()[3].point(lambda p: int(p * 0.45))
            shadow = Image.new("RGBA", (cell, cell), (0, 8, 16, 255))
            shadow.putalpha(sh_a)
            bg.alpha_composite(shadow, (6, 8))
            bg.alpha_composite(fg, (0, 0))
            sheet.paste(bg.convert("RGB"), (c * cell, r * cell))
            draw.rectangle([c * cell, r * cell, c * cell + 135, r * cell + 22], fill=(0, 0, 0))
            draw.text((c * cell + 5, r * cell + 4), f"{name} #{idx}", fill=(110, 245, 255))

    qa_out = f"{BASE}/anim_qa_sheet.jpg"
    sheet.save(qa_out, quality=92)
    print("Saved QA sheet:", qa_out)

if __name__ == "__main__":
    process_all()
