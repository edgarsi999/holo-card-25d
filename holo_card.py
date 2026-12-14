#!/usr/bin/env python3
"""holo-card-25d — One-command CLI for 2.5D parallax holographic trading cards.

Quick commands:
  python holo_card.py demo                                   # Generate original 5-layer demo card
  python holo_card.py upscale --input examples/demo_layers   # 4x AI zero-fringe upscale (Real-ESRGAN)
  python holo_card.py render  --input examples/demo_layers   # Render 2K 60fps 2x-SSAA vertical MP4
  python holo_card.py mux     --video out/card.mp4 --audio track.flac --out out/card-audio.mp4
  python holo_card.py gif     --video out/card.mp4 --out assets/demo_preview.gif
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.make_demo_layers import generate_demo_layers
from scripts.mux_audio import export_readme_gif, mux_audio
from scripts.render_card import PRESETS, render_video
from scripts.upscale_layers import upscale_directory


def main():
    parser = argparse.ArgumentParser(
        prog="holo_card.py",
        description="Turn 5 layered images into a 2K 60fps 2.5D parallax holo card video + web showcase.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_demo = sub.add_parser("demo", help="Generate original copyright-free 5-layer demo assets")
    p_demo.add_argument("--out", default="examples/demo_layers")

    p_up = sub.add_parser("upscale", help="Zero-fringe 4x AI upscale via Real-ESRGAN Vulkan")
    p_up.add_argument("--input", default="examples/demo_layers")
    p_up.add_argument("--output", default=None)
    p_up.add_argument("--exe", default=None)
    p_up.add_argument("--model", default="realesrgan-x4plus-anime")

    p_ren = sub.add_parser("render", help="Render 9:16 60fps 2.5D holo card MP4 (2x SSAA)")
    p_ren.add_argument("--input", default="examples/demo_layers")
    p_ren.add_argument("--out", default="out/holo-card-2k.mp4")
    p_ren.add_argument("--preset", choices=list(PRESETS.keys()), default="2k")
    p_ren.add_argument("--fps", type=int, default=60)
    p_ren.add_argument("--duration", type=float, default=10.0)
    p_ren.add_argument("--crf", type=int, default=14)
    p_ren.add_argument("--workers", type=int, default=4)
    p_ren.add_argument("--ssaa", type=int, default=2, choices=[1, 2])

    p_mux = sub.add_parser("mux", help="Losslessly mux FLAC/WAV sound into rendered MP4")
    p_mux.add_argument("--video", required=True)
    p_mux.add_argument("--audio", required=True)
    p_mux.add_argument("--out", required=True)
    p_mux.add_argument("--gain-db", type=float, default=0.0)

    p_gif = sub.add_parser("gif", help="Export palette-optimized looping GIF (for GitHub README)")
    p_gif.add_argument("--video", required=True)
    p_gif.add_argument("--out", default="assets/demo_preview.gif")
    p_gif.add_argument("--width", type=int, default=360)
    p_gif.add_argument("--fps", type=int, default=20)
    p_gif.add_argument("--max-sec", type=float, default=5.0)

    args = parser.parse_args()
    if args.cmd == "demo":
        generate_demo_layers(args.out)
    elif args.cmd == "upscale":
        upscale_directory(args.input, args.output, args.exe, args.model)
    elif args.cmd == "render":
        render_video(args.input, args.out, args.preset, args.fps, args.duration, args.crf, args.workers, args.ssaa)
    elif args.cmd == "mux":
        mux_audio(args.video, args.audio, args.out, args.gain_db)
    elif args.cmd == "gif":
        export_readme_gif(args.video, args.out, args.width, args.fps, args.max_sec)


if __name__ == "__main__":
    main()
