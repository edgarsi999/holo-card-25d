"""Zero-fringe 4x AI upscaling for 5-layer 2.5D card assets using Real-ESRGAN Vulkan.

Key detail:
  Standard AI upscalers mix transparent black (0,0,0,0) into RGB edges, creating dark halos.
  This script performs exact Euclidean Distance Transform color bleeding on transparent pixels
  BEFORE running Real-ESRGAN, then upscales alpha separately (AI edge-preserving for crisp
  silhouettes, smooth cubic for soft glow/smoke in layer4).
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


def bleed_rgb_from_alpha(rgba: np.ndarray, alpha_thresh: int = 20) -> np.ndarray:
    """Fill transparent pixels with nearest opaque pixel RGB to eliminate dark fringes."""
    rgb = rgba[:, :, :3].copy()
    alpha = rgba[:, :, 3]
    valid = (alpha >= alpha_thresh).astype(np.uint8)
    if valid.all() or not valid.any():
        return rgb
    inv = (1 - valid).astype(np.uint8)
    _, labels = cv2.distanceTransformWithLabels(inv, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    ys, xs = np.where(inv == 0)
    lut = np.stack([ys, xs], axis=1)
    bad_y, bad_x = np.where(inv > 0)
    nearest = labels[bad_y, bad_x] - 1
    rgb[bad_y, bad_x] = rgb[lut[nearest, 0], lut[nearest, 1]]
    return rgb


def find_realesrgan_exe(explicit: str | None = None) -> str:
    if explicit and os.path.exists(explicit):
        return explicit
    for name in ("realesrgan-ncnn-vulkan", "realesrgan-ncnn-vulkan.exe"):
        found = shutil.which(name)
        if found:
            return found
        local = Path("tools/realesrgan") / name
        if local.exists():
            return str(local)
    raise FileNotFoundError(
        "Could not find `realesrgan-ncnn-vulkan`.\n"
        "Download the official portable zip from:\n"
        "  https://github.com/xinntao/Real-ESRGAN/releases (realesrgan-ncnn-vulkan)\n"
        "and extract it into ./tools/realesrgan/ or pass --exe <path>."
    )


def run_esrgan(exe: str, in_path: Path, out_path: Path, model: str, scale: int = 4):
    cmd = [exe, "-i", str(in_path), "-o", str(out_path), "-n", model, "-s", str(scale), "-f", "png"]
    t0 = time.time()
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not out_path.exists():
        raise RuntimeError(f"Real-ESRGAN failed ({model}):\n{res.stderr}\n{res.stdout}")
    print(f"  [{model}] {in_path.name} -> {out_path.name} ({time.time() - t0:.1f}s)", flush=True)


def upscale_rgba_layer(exe: str, work: Path, src_path: Path, rgb_model: str, alpha_mode: str) -> np.ndarray:
    src = np.array(Image.open(src_path).convert("RGBA"))
    thresh = 12 if alpha_mode == "cubic" else 20
    rgb_pad = bleed_rgb_from_alpha(src, alpha_thresh=thresh)
    alpha = src[:, :, 3]

    rgb_in = work / f"{src_path.stem}_rgb_in.png"
    rgb_out = work / f"{src_path.stem}_rgb_4x.png"
    Image.fromarray(rgb_pad, "RGB").save(rgb_in)
    run_esrgan(exe, rgb_in, rgb_out, model=rgb_model, scale=4)
    rgb_4x = np.array(Image.open(rgb_out).convert("RGB"))

    h4, w4 = rgb_4x.shape[:2]
    if alpha_mode == "esrgan":
        a_in = work / f"{src_path.stem}_a_in.png"
        a_out = work / f"{src_path.stem}_a_4x.png"
        Image.fromarray(np.stack([alpha, alpha, alpha], axis=2), "RGB").save(a_in)
        run_esrgan(exe, a_in, a_out, model="realesrgan-x4plus", scale=4)
        a_4x = np.array(Image.open(a_out).convert("L"))
    else:
        a_4x = cv2.resize(alpha, (w4, h4), interpolation=cv2.INTER_CUBIC)

    return np.dstack([rgb_4x, a_4x])


def upscale_directory(in_dir: str | Path, out_dir: str | Path | None = None,
                      exe: str | None = None, model: str = "realesrgan-x4plus-anime"):
    in_p = Path(in_dir)
    out_p = Path(out_dir) if out_dir else in_p / "hd_layers"
    web_p = out_p / "web"
    out_p.mkdir(parents=True, exist_ok=True)
    web_p.mkdir(parents=True, exist_ok=True)

    exe_path = find_realesrgan_exe(exe)
    t0 = time.time()

    l1_src = in_p / "layer1.png" if (in_p / "layer1.png").exists() else in_p / "layer1.jpg"
    if not l1_src.exists():
        raise FileNotFoundError(f"Missing layer1.jpg / layer1.png in {in_p}")

    with tempfile.TemporaryDirectory(prefix="holo_upscale_") as tmp:
        work = Path(tmp)
        print("1/5 Upscaling layer1 (far background)...")
        l1_out = work / "layer1_4x.png"
        run_esrgan(exe_path, l1_src, l1_out, model=model, scale=4)
        l1_im = Image.open(l1_out).convert("RGB")
        l1_im.save(out_p / "layer1.png", compress_level=4)
        w2, h2 = l1_im.width // 2, l1_im.height // 2
        l1_im.resize((w2, h2), Image.Resampling.LANCZOS).save(web_p / "layer1.jpg", quality=95, subsampling=0)

        specs = [
            ("layer2.png", "esrgan", "2/5 Upscaling layer2 (midground)..."),
            ("layer3.png", "esrgan", "3/5 Upscaling layer3 (hero subject)..."),
            ("layer4.png", "cubic",  "4/5 Upscaling layer4 (foreground glow/fx)..."),
            ("layer5.png", "esrgan", "5/5 Upscaling layer5 (card frame & typography)..."),
        ]
        for fname, a_mode, msg in specs:
            src_f = in_p / fname
            if not src_f.exists():
                raise FileNotFoundError(f"Missing {fname} in {in_p}")
            print(msg)
            rgba_4x = upscale_rgba_layer(exe_path, work, src_f, rgb_model=model, alpha_mode=a_mode)
            im4 = Image.fromarray(rgba_4x, "RGBA")
            im4.save(out_p / fname, compress_level=4)
            im4.resize((w2, h2), Image.Resampling.LANCZOS).save(web_p / fname, optimize=True)

    print(f"Done! 4x masters saved to {out_p} and 2x web layers saved to {web_p} in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Zero-fringe 4x AI upscaling for 5-layer 2.5D cards")
    parser.add_argument("--input", required=True, help="Directory containing layer1..layer5")
    parser.add_argument("--output", default=None, help="Output hd_layers directory (default: <input>/hd_layers)")
    parser.add_argument("--exe", default=None, help="Path to realesrgan-ncnn-vulkan executable")
    parser.add_argument("--model", default="realesrgan-x4plus-anime", help="Real-ESRGAN model name")
    args = parser.parse_args()
    upscale_directory(args.input, args.output, args.exe, args.model)
