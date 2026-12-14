# holo-card-25d — 2.5D Parallax Holographic Card Studio

> **[中文保姆级教程](README.md)** · Turn 5 layered images into a **2K 60fps 2.5D holographic trading card video**, **44.1kHz synchronized foley audio**, and a **zero-install interactive web showcase**.

<p align="center">
  <img src="assets/demo_preview.gif" alt="2.5D Parallax Holo Card Demo" width="300" />
</p>

## Why This Exists

Most AI-generated 2.5D cards look great in a small preview, then fall apart when exported to 60fps video: tiny card text blurs, transparent cutouts pick up dark halos, holographic foil looks blocky, and the clip is dead silent.

`holo-card-25d` fixes all four in one lean pipeline:
* **Zero-fringe 4x AI upscaling**: Runs exact Euclidean distance-transform color bleeding on transparent borders *before* `Real-ESRGAN`, then upscales RGB and Alpha cleanly (`768×1024 → 3072×4096`).
* **Pure-downsampling 2x ROI SSAA renderer**: Premultiplied-alpha compositing across all 5 layers, 5-layer extruded metallic gold edge, full-resolution anisotropic micro-groove foil + text-box glare protection, luminance-only micro-sharpening, and proper BT.709 H.264 output (`1080p` / `2K` / `4K` @ 60fps).
* **One-click Colab sound design**: Includes a ready-to-run Colab notebook (`MMAudio large_44k_v2`) that generates 3 lossless 24-bit/44.1kHz foley takes on a free T4 or L4 GPU, then muxes back locally with `-c:v copy` (zero video re-encoding).
* **Zero-install Web Studio**: Double-click [web/index.html](web/index.html) to test mouse/gyroscope tilt or record a 10-second 9:16 vertical clip straight from your browser.

---

## Option 1: Zero-Install Browser Mode (30 Seconds)

1. Download this repo and open **[web/index.html](web/index.html)** in Chrome or Edge.
2. Click **Import 5 layers** and select `layer1`–`layer5` (try `examples/demo_layers/` first).
3. Click **Record 10s Vertical Video** — it smoothly tilts in a seamless figure-8 loop and downloads the clip automatically.

---

## Option 2: Full 2K 60fps + Synchronized Audio Pipeline (5 Minutes)

### Prerequisites
* Python 3.10+
* FFmpeg (`winget install Gyan.FFmpeg` on Windows / `brew install ffmpeg` on macOS)
* Install dependencies:
  ```bash
  pip install -r requirements.txt
  ```

### 1. Generate the copyright-free 5-layer demo (or use your own)
```bash
python holo_card.py demo
```
Your folder should contain 5 aligned layers:
* `layer1.jpg` — Far sky / background (RGB)
* `layer2.png` — Midground terrain (transparent PNG)
* `layer3.png` — Main subject / character (transparent PNG; casts dynamic parallax shadow)
* `layer4.png` — Foreground FX / slash / sparks (transparent PNG)
* `layer5.png` — Card frame & typography (transparent PNG; silhouette auto-detected)

### 2. Zero-fringe 4x AI Upscale (Recommended)
Download the portable [`realesrgan-ncnn-vulkan`](https://github.com/xinntao/Real-ESRGAN/releases) binary into `tools/realesrgan/`, then run:
```bash
python holo_card.py upscale --input examples/demo_layers
```

### 3. Render 2K 60fps Seamless Loop MP4
```bash
python holo_card.py render --input examples/demo_layers --preset 2k --out out/card-2k.mp4
```
Presets: `720p`, `1080p`, `2k` (`1440×2560`), `4k` (`2160×3840`). If `hd_layers/` exists inside your input folder, it is picked up automatically.

### 4. Add 44.1kHz Synchronized Sound on Google Colab (Optional)

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/edgarsi999/holo-card-25d/blob/main/colab/mmaudio_sound_studio.ipynb)

1. Click **Open in Colab** above to launch **[colab/mmaudio_sound_studio.ipynb](colab/mmaudio_sound_studio.ipynb)** directly and choose a **T4 (free)** or **L4** GPU.
2. Run Cells 1–5 to generate 3 lossless `.flac` foley takes, download the zip, and **disconnect & delete the runtime immediately**.
3. Mux your favorite track locally with zero video quality loss (`-c:v copy` + `-14 LUFS` loudness norm + seamless loop crossfade):
   ```bash
   python holo_card.py mux --video out/card-2k.mp4 --audio card_01_cinematic_foil.flac --out out/card-2k-audio.mp4
   ```

### 5. Export Looping GIF (For GitHub READMEs Only)
> **Tip for X / Twitter**: Always upload the **MP4**, not a GIF. X auto-loops short MP4s natively with 60fps true color and audio, whereas GIFs are capped at 256 colors / 15 MB / no sound and cause heavy banding on holographic gradients.

```bash
python holo_card.py gif --video out/card-2k.mp4 --out assets/demo_preview.gif
```

## License

MIT License.
