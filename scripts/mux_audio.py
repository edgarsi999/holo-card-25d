"""Losslessly mux an audio track (e.g. Colab MMAudio FLAC) into your rendered card MP4.

Uses `-c:v copy` (zero video quality loss) + `-14 LUFS` loudness normalization + seamless loop fade.
"""
from __future__ import annotations

import argparse
import os
import subprocess
from pathlib import Path


def _probe_duration(video_path: str | Path) -> float:
    res = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=duration", "-of", "default=noprint_wrappers=1:nokey=1",
            str(video_path),
        ],
        capture_output=True, text=True, check=True,
    )
    return float(res.stdout.strip())


def mux_audio(video_in: str | Path, audio_in: str | Path, out_mp4: str | Path, gain_db: float = 0.0):
    dur = _probe_duration(video_in)
    fade_out_start = max(0.2, dur - 0.15)
    af_parts = [
        "afade=t=in:st=0:d=0.10",
        f"afade=t=out:st={fade_out_start:.3f}:d=0.15",
        "loudnorm=I=-14:TP=-1.0:LRA=11",
    ]
    if abs(gain_db) > 1e-3:
        af_parts.append(f"volume={gain_db:+.1f}dB")

    out_p = Path(out_mp4)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-loglevel", "warning",
        "-i", str(video_in),
        "-i", str(audio_in),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "copy",
        "-af", ",".join(af_parts),
        "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-ac", "2",
        "-shortest", "-movflags", "+faststart",
        str(out_p),
    ]
    subprocess.run(cmd, check=True)
    print(f"Muxed (lossless video copy): {out_p} ({out_p.stat().st_size / 1024**2:.2f} MB)")


def export_readme_gif(video_in: str | Path, out_gif: str | Path, width: int = 360, fps: int = 20, max_sec: float = 5.0):
    """Export a smooth 2-pass palettegen GIF for GitHub README previews (use MP4 for X/social)."""
    out_p = Path(out_gif)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    vf = (
        f"fps={fps},scale={width}:-1:flags=lanczos,"
        "split[s0][s1];[s0]palettegen=max_colors=256:stats_mode=diff[p];"
        "[s1][p]paletteuse=dither=sierra2_4a:diff_mode=rectangle"
    )
    cmd = [
        "ffmpeg", "-y", "-loglevel", "warning",
        "-t", f"{max_sec:.2f}",
        "-i", str(video_in),
        "-vf", vf,
        "-loop", "0",
        str(out_p),
    ]
    subprocess.run(cmd, check=True)
    print(f"Exported GIF preview: {out_p} ({out_p.stat().st_size / 1024**2:.2f} MB)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Lossless audio muxer for 2.5D holo cards")
    parser.add_argument("--video", required=True)
    parser.add_argument("--audio", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--gain-db", type=float, default=0.0)
    args = parser.parse_args()
    mux_audio(args.video, args.audio, args.out, args.gain_db)
