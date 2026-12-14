"""Generate an original, copyright-free 5-layer 2.5D holo card demo set (768x1024).

Produces:
  - layer1.jpg : Far twilight nebula sky (RGB)
  - layer2.png : Midground crystalline canyon silhouettes (RGBA)
  - layer3.png : Center hero emblem — Astral Prism Crystal (RGBA)
  - layer4.png : Foreground golden energy slash & floating crystal shards (RGBA)
  - layer5.png : Ornate gilded trading-card frame & crisp typography (RGBA)
"""
from __future__ import annotations

import math
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 768, 1024


def _load_font(size: int, bold: bool = False):
    candidates = (
        [
            "C:/Windows/Fonts/segoeuib.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
        ]
        if bold
        else [
            "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
        ]
    )
    for p in candidates:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                pass
    return ImageFont.load_default()


def make_layer1_sky() -> Image.Image:
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    yn = yy / H
    xn = xx / W

    # Sunset cosmic twilight gradient
    r = np.interp(yn, [0.0, 0.35, 0.65, 1.0], [26, 78, 224, 248])
    g = np.interp(yn, [0.0, 0.35, 0.65, 1.0], [18, 36, 102, 174])
    b = np.interp(yn, [0.0, 0.35, 0.65, 1.0], [64, 112, 118, 92])

    # Warm sun halo near center-right
    dist = np.sqrt(((xn - 0.62) * 1.15) ** 2 + ((yn - 0.42) * 1.55) ** 2)
    sun = np.exp(-(dist ** 2) * 7.5)
    r = np.clip(r + sun * 155, 0, 255)
    g = np.clip(g + sun * 125, 0, 255)
    b = np.clip(b + sun * 65, 0, 255)

    img = np.stack([r, g, b], axis=2).astype(np.uint8)
    pil = Image.fromarray(img, "RGB")
    draw = ImageDraw.Draw(pil, "RGBA")

    # Subtle twilight stars
    rng = np.random.default_rng(42)
    for _ in range(95):
        sx = int(rng.uniform(20, W - 20))
        sy = int(rng.uniform(20, H * 0.52))
        rad = float(rng.uniform(1.0, 2.8))
        alpha = int(rng.uniform(90, 220))
        draw.ellipse((sx - rad, sy - rad, sx + rad, sy + rad), fill=(255, 245, 220, alpha))

    return pil


def make_layer2_canyon() -> Image.Image:
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img, "RGBA")

    # Distant violet ridges
    far_poly = [
        (0, 620), (110, 480), (210, 540), (330, 430), (470, 520),
        (590, 415), (700, 490), (W, 455), (W, H), (0, H),
    ]
    draw.polygon(far_poly, fill=(68, 38, 86, 235))

    # Midground warm terracotta cliffs
    left_cliff = [
        (0, 490), (85, 490), (135, 575), (215, 625), (265, 760), (0, 820),
    ]
    right_cliff = [
        (W, 470), (655, 485), (580, 560), (530, 665), (495, 780), (W, 840),
    ]
    draw.polygon(left_cliff, fill=(122, 62, 58, 255))
    draw.polygon(right_cliff, fill=(108, 52, 56, 255))

    # Rim highlights along cliff tops
    draw.line([(0, 492), (85, 492), (135, 577), (215, 627)], fill=(255, 185, 110, 190), width=4)
    draw.line([(W, 472), (655, 487), (580, 562), (530, 667)], fill=(255, 185, 110, 190), width=4)

    # Lower canyon floor shadow
    floor_poly = [(0, 690), (260, 660), (500, 675), (W, 645), (W, H), (0, H)]
    draw.polygon(floor_poly, fill=(44, 24, 48, 255))
    return img


def make_layer3_hero() -> Image.Image:
    """Original faceted astral prism crystal with glowing golden core & floating rings."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    cx, cy = W // 2, 465

    # Soft cyan-violet aura behind crystal
    aura = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ad = ImageDraw.Draw(aura, "RGBA")
    ad.ellipse((cx - 210, cy - 220, cx + 210, cy + 220), fill=(95, 165, 255, 95))
    ad.ellipse((cx - 140, cy - 150, cx + 140, cy + 150), fill=(255, 185, 80, 115))
    aura = aura.filter(ImageFilter.GaussianBlur(28))
    img.alpha_composite(aura)

    draw = ImageDraw.Draw(img, "RGBA")

    # Twin winged prism blades (stylized original crest)
    left_wing = [(cx - 35, cy - 25), (cx - 215, cy - 110), (cx - 165, cy + 15), (cx - 60, cy + 65)]
    right_wing = [(cx + 35, cy - 25), (cx + 215, cy - 110), (cx + 165, cy + 15), (cx + 60, cy + 65)]
    draw.polygon(left_wing, fill=(46, 62, 118, 255), outline=(210, 235, 255, 255), width=4)
    draw.polygon(right_wing, fill=(38, 52, 102, 255), outline=(210, 235, 255, 255), width=4)

    # Secondary lower fins
    draw.polygon([(cx - 48, cy + 45), (cx - 175, cy + 130), (cx - 88, cy + 155), (cx - 28, cy + 95)],
                 fill=(66, 92, 162, 255), outline=(255, 215, 130, 240), width=3)
    draw.polygon([(cx + 48, cy + 45), (cx + 175, cy + 130), (cx + 88, cy + 155), (cx + 28, cy + 95)],
                 fill=(52, 74, 138, 255), outline=(255, 215, 130, 240), width=3)

    # Central faceted diamond body
    top = (cx, cy - 210)
    bot = (cx, cy + 205)
    left = (cx - 125, cy - 10)
    right = (cx + 125, cy - 10)
    mid_u = (cx, cy - 55)
    mid_d = (cx, cy + 65)

    facets = [
        ([top, left, mid_u], (92, 132, 224, 255)),
        ([top, mid_u, right], (142, 194, 255, 255)),
        ([left, mid_d, mid_u], (56, 78, 152, 255)),
        ([right, mid_u, mid_d], (82, 116, 204, 255)),
        ([left, bot, mid_d], (36, 48, 104, 255)),
        ([right, mid_d, bot], (62, 86, 164, 255)),
    ]
    for poly, col in facets:
        draw.polygon(poly, fill=col, outline=(228, 242, 255, 230), width=3)

    # Glowing golden star core
    star = []
    for k in range(8):
        ang = math.radians(k * 45 - 90)
        rad = 64 if k % 2 == 0 else 26
        star.append((cx + math.cos(ang) * rad, cy - 5 + math.sin(ang) * rad))
    draw.polygon(star, fill=(255, 214, 92, 255), outline=(255, 250, 220, 255), width=3)
    draw.ellipse((cx - 22, cy - 27, cx + 22, cy + 17), fill=(255, 252, 230, 255))

    return img


def make_layer4_fx() -> Image.Image:
    """Golden energy slash arc + floating luminous crystal shards."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow, "RGBA")

    # Sweeping crescent slash across the left/bottom of artwork
    pts_outer, pts_inner = [], []
    for i in range(40):
        t = i / 39.0
        ang = math.radians(125 + t * 145)
        r_out = 265 + math.sin(t * math.pi) * 28
        r_in = 265 - math.sin(t * math.pi) * 34
        cx, cy = 365, 455
        pts_outer.append((cx + math.cos(ang) * r_out, cy + math.sin(ang) * r_out))
        pts_inner.append((cx + math.cos(ang) * r_in, cy + math.sin(ang) * r_in))

    slash_poly = pts_outer + list(reversed(pts_inner))
    gd.polygon(slash_poly, fill=(255, 168, 42, 215))
    glow = glow.filter(ImageFilter.GaussianBlur(14))
    img.alpha_composite(glow)

    draw = ImageDraw.Draw(img, "RGBA")
    draw.polygon(slash_poly, fill=(255, 232, 130, 220))
    draw.line(pts_outer[4:-4], fill=(255, 252, 225, 240), width=5)

    # Floating sharp foreground shards & golden sparks
    shards = [
        (135, 345, 22, -25), (618, 290, 26, 32), (165, 615, 20, 18),
        (595, 595, 24, -40), (265, 245, 14, 15), (535, 230, 15, -18),
    ]
    for sx, sy, sz, rot in shards:
        ang = math.radians(rot)
        poly = [
            (sx + math.cos(ang) * sz, sy + math.sin(ang) * sz),
            (sx + math.cos(ang + 2.1) * (sz * 0.55), sy + math.sin(ang + 2.1) * (sz * 0.55)),
            (sx - math.cos(ang) * (sz * 0.9), sy - math.sin(ang) * (sz * 0.9)),
            (sx + math.cos(ang - 2.1) * (sz * 0.55), sy + math.sin(ang - 2.1) * (sz * 0.55)),
        ]
        draw.polygon(poly, fill=(255, 212, 110, 235), outline=(255, 248, 220, 255), width=2)

    return img


def make_layer5_frame() -> Image.Image:
    """Ornate trading card frame (692x954 inside 768x1024) with transparent art window."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img, "RGBA")

    x0, y0, bw, bh = 38, 35, 692, 954
    x1, y1 = x0 + bw, y0 + bh

    # Outer gilded body
    draw.rounded_rectangle((x0, y0, x1, y1), radius=34, fill=(196, 154, 68, 255), outline=(250, 226, 148, 255), width=6)
    draw.rounded_rectangle((x0 + 12, y0 + 12, x1 - 12, y1 - 12), radius=26, fill=(28, 34, 52, 255), outline=(228, 188, 98, 255), width=4)

    # Punch transparent art window so layers 1-4 show through with deep parallax
    art_box = (x0 + 28, y0 + 118, x1 - 28, y0 + 662)
    mask = Image.new("L", (W, H), 255)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle(art_box, radius=14, fill=0)
    r, g, b, a = img.split()
    a = Image.fromarray(np.minimum(np.array(a), np.array(mask)))
    img = Image.merge("RGBA", (r, g, b, a))
    draw = ImageDraw.Draw(img, "RGBA")

    # Inner gold trim around art window
    draw.rounded_rectangle(art_box, radius=14, outline=(245, 212, 124, 255), width=5)

    # Header bar
    draw.rounded_rectangle((x0 + 28, y0 + 28, x1 - 28, y0 + 104), radius=14, fill=(22, 30, 50, 245), outline=(232, 192, 102, 255), width=3)

    # Bottom ability panel
    draw.rounded_rectangle((x0 + 28, y0 + 682, x1 - 28, y1 - 44), radius=16, fill=(22, 30, 50, 245), outline=(232, 192, 102, 255), width=3)

    # Corner diamond accents
    for cx, cy in ((x0 + 18, y0 + 18), (x1 - 18, y0 + 18), (x0 + 18, y1 - 18), (x1 - 18, y1 - 18)):
        draw.polygon([(cx, cy - 11), (cx + 11, cy), (cx, cy + 11), (cx - 11, cy)], fill=(255, 232, 152, 255))

    # Crisp typography
    f_title = _load_font(40, bold=True)
    f_hp = _load_font(34, bold=True)
    f_sub = _load_font(20, bold=False)
    f_move = _load_font(30, bold=True)
    f_desc = _load_font(21, bold=False)
    f_foot = _load_font(17, bold=False)

    draw.text((x0 + 50, y0 + 42), "ASTRAL PRISM", fill=(255, 230, 148, 255), font=f_title)
    draw.text((x1 - 180, y0 + 46), "240 HP", fill=(255, 106, 98, 255), font=f_hp)

    draw.text((x0 + 52, y0 + 706), "Prism Slash", fill=(255, 255, 255, 255), font=f_move)
    draw.text((x1 - 120, y0 + 706), "120", fill=(255, 230, 148, 255), font=f_move)
    draw.text((x0 + 52, y0 + 748), "Tilts across 5 parallax layers with 2x SSAA foil.", fill=(214, 222, 238, 255), font=f_desc)

    draw.line([(x0 + 48, y0 + 794), (x1 - 48, y0 + 794)], fill=(232, 192, 102, 120), width=2)

    draw.text((x0 + 52, y0 + 812), "Starlight Burst", fill=(255, 255, 255, 255), font=f_move)
    draw.text((x1 - 120, y0 + 812), "180", fill=(255, 230, 148, 255), font=f_move)
    draw.text((x0 + 52, y0 + 854), "Original MIT demo card for holo-card-25d.", fill=(214, 222, 238, 255), font=f_desc)

    draw.text((x0 + 50, y1 - 36), "holo-card-25d  |  Demo #001", fill=(238, 212, 145, 255), font=f_foot)
    draw.text((x1 - 210, y1 - 36), "2.5D PARALLAX", fill=(238, 212, 145, 255), font=f_foot)

    return img


def generate_demo_layers(out_dir: str | Path) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    make_layer1_sky().save(out / "layer1.jpg", quality=95, subsampling=0)
    make_layer2_canyon().save(out / "layer2.png")
    make_layer3_hero().save(out / "layer3.png")
    make_layer4_fx().save(out / "layer4.png")
    make_layer5_frame().save(out / "layer5.png")
    print(f"Generated 5 copyright-free demo layers in: {out}")
    return out


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Generate original 5-layer demo card assets")
    parser.add_argument("--out", default="examples/demo_layers")
    args = parser.parse_args()
    generate_demo_layers(args.out)
