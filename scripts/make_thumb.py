#!/usr/bin/env python3
"""
make_thumb.py - 1080x1920 vertical poster thumbnail in the approved Pilot #1 style.

Usage:
  python3 scripts/make_thumb.py --episode episodes/ep03-ice-age --bg out/thumb_bg_raw.jpg \
      --part 3 --line1 "TRAPPED IN THE" --line2 "ICE AGE" --line3 "SABER-TOOTHS"
Paths for --bg and --out are relative to the episode folder.
"""
import argparse, os
from PIL import Image, ImageDraw, ImageFont, ImageFilter

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_ANTON = os.path.join(REPO_ROOT, "assets", "fonts", "Anton-Regular.ttf")
FONT_BARLOW = os.path.join(REPO_ROOT, "assets", "fonts", "BarlowCondensed-ExtraBold.ttf")
FN_SPRITE = os.path.join(REPO_ROOT, "assets", "fn_sprites", "fn_pointing_closed.png")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", required=True)
    ap.add_argument("--bg", default="out/thumb_bg_raw.jpg")
    ap.add_argument("--part", required=True, type=int)
    ap.add_argument("--line1", required=True)
    ap.add_argument("--line2", required=True)
    ap.add_argument("--line3", default="")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    EP = os.path.abspath(a.episode)
    slug = os.path.basename(EP)
    out = os.path.join(EP, a.out or f"out/{slug}_thumb.jpg")

    bg = Image.open(os.path.join(EP, a.bg)).convert("RGBA")
    g = bg.convert("L")
    rows = [y for y in range(bg.height) if max(g.crop((0, y, bg.width, y + 1)).getdata()) > 18]
    if rows and (rows[0] > 0 or rows[-1] < bg.height - 1):
        bg = bg.crop((0, rows[0], bg.width, rows[-1] + 1))  # drop letterbox bars if present
    scale = 1920 / bg.height
    bg = bg.resize((max(1, int(bg.width * scale)), 1920), Image.Resampling.LANCZOS)
    if bg.width < 1080:
        bg = bg.resize((1080, int(bg.height * 1080 / bg.width)), Image.Resampling.LANCZOS)
    x0 = max(0, (bg.width - 1080) // 2)
    y0 = max(0, (bg.height - 1920) // 2)
    bg = bg.crop((x0, y0, x0 + 1080, y0 + 1920))

    grad = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    for y in range(620):
        gd.line([(0, y), (1080, y)], fill=(3, 10, 18, int(200 * (1.0 - y / 620.0) ** 1.4)))
    for y in range(1320, 1920):
        gd.line([(0, y), (1080, y)], fill=(3, 10, 18, int(215 * ((y - 1320) / 600.0) ** 1.2)))
    bg.alpha_composite(grad)

    fn = Image.open(FN_SPRITE).convert("RGBA").resize((640, 640), Image.Resampling.LANCZOS)
    glow = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([210, 1210, 870, 1870], fill=(0, 229, 255, 75))
    bg.alpha_composite(glow.filter(ImageFilter.GaussianBlur(radius=55)))
    bg.alpha_composite(fn, (220, 1265))

    draw = ImageDraw.Draw(bg)
    f_badge = ImageFont.truetype(FONT_BARLOW, 46)
    f_title = ImageFont.truetype(FONT_ANTON, 124)
    f_sub = ImageFont.truetype(FONT_ANTON, 134)
    draw.rounded_rectangle([280, 114, 800, 188], radius=34, fill=(4, 18, 30, 220), outline=(0, 229, 255, 255), width=4)
    draw.text((540, 152), f"POV SURVIVAL \u2022 PART {a.part}", font=f_badge, fill=(0, 229, 255, 255), anchor="mm")

    def stroked(y, text, font, fill):
        if not text:
            return
        # auto-fit long titles inside the 960 px safe width
        size = font.size
        while draw.textbbox((0, 0), text, font=font, stroke_width=12)[2] > 960 and size > 60:
            size -= 4
            font = ImageFont.truetype(FONT_ANTON, size)
        draw.text((540, y + 8), text, font=font, fill=(0, 0, 0, 210), anchor="mt", stroke_width=16, stroke_fill=(0, 0, 0, 220))
        draw.text((540, y), text, font=font, fill=fill, anchor="mt", stroke_width=12, stroke_fill=(6, 14, 22, 255))

    stroked(215, a.line1.upper(), f_title, (255, 255, 255, 255))
    stroked(350, a.line2.upper(), f_sub, (0, 229, 255, 255))
    stroked(490, a.line3.upper(), f_sub, (255, 255, 255, 255))
    for (bx, by, dx, dy) in [(48, 48, 60, 60), (1032, 48, -60, 60), (48, 1872, 60, -60), (1032, 1872, -60, -60)]:
        draw.line([(bx, by), (bx + dx, by)], fill=(0, 229, 255, 200), width=5)
        draw.line([(bx, by), (bx, by + dy)], fill=(0, 229, 255, 200), width=5)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    bg.convert("RGB").save(out, quality=94)
    print("THUMBNAIL SAVED:", out)


if __name__ == "__main__":
    main()
