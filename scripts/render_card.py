"""2.5D Parallax Holographic Card Renderer (Premultiplied Alpha + 2x ROI SSAA + Full-Res Foil).

Automatically detects 4x upscaled layers in `<input>/hd_layers/` if present, otherwise uses
`<input>/layer1..layer5`. Supports 1080p, 2K (1440x2560), and 4K (2160x3840) vertical 9:16 exports.
"""
from __future__ import annotations

import argparse
import math
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

PRESETS = {
    "720p": (720, 1280),
    "1080p": (1080, 1920),
    "2k": (1440, 2560),
    "4k": (2160, 3840),
}


def build_card_masks(l5_rgba: np.ndarray, crop_box: tuple[int, int, int, int], cw: int, ch: int):
    x0, y0, bw, bh = crop_box
    h, w = l5_rgba.shape[:2]
    l5_bin = (l5_rgba[:, :, 3] > 20).astype(np.uint8)
    contours, _ = cv2.findContours(l5_bin, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    main_cnt = max(contours, key=cv2.contourArea)
    full_mask = np.zeros((h, w), dtype=np.uint8)
    cv2.drawContours(full_mask, [main_cnt], -1, 255, thickness=cv2.FILLED)

    mask_crop = full_mask[y0:y0 + bh, x0:x0 + bw]
    mask_f = cv2.resize(mask_crop, (cw, ch), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
    mask_f = np.clip((mask_f - 0.04) / 0.92, 0.0, 1.0)

    k_erode = max(7, int(round(cw * 0.0085)) | 1)
    eroded = cv2.erode(
        (mask_f > 0.5).astype(np.uint8) * 255,
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k_erode, k_erode)),
    )
    rim_mask = np.clip(mask_f - cv2.GaussianBlur(eroded.astype(np.float32) / 255.0, (7, 7), 1.4), 0.0, 1.0)

    l5_crop = cv2.resize(l5_rgba[y0:y0 + bh, x0:x0 + bw], (cw, ch), interpolation=cv2.INTER_AREA)
    frame_alpha = l5_crop[:, :, 3].astype(np.float32) / 255.0

    # Reduce glare on typical header / text box regions so fine typography stays crisp
    yy, xx = np.mgrid[0:ch, 0:cw].astype(np.float32)
    yn, xn = yy / ch, xx / cw
    in_textbox = ((yn > 0.69) & (yn < 0.94) & (xn > 0.07) & (xn < 0.93)).astype(np.float32)
    in_header = ((yn > 0.03) & (yn < 0.145) & (xn > 0.07) & (xn < 0.93)).astype(np.float32)
    k_blur = max(31, int(round(cw * 0.038)) | 1)
    in_textbox = cv2.GaussianBlur(in_textbox, (k_blur, k_blur), k_blur * 0.28)
    in_header = cv2.GaussianBlur(in_header, (k_blur, k_blur), k_blur * 0.22)
    text_protect = np.clip(in_textbox + 0.65 * in_header, 0.0, 1.0)

    l5_rgb_n = l5_crop[:, :, :3].astype(np.float32) / 255.0
    goldness = np.clip((l5_rgb_n[:, :, 0] * 0.6 + l5_rgb_n[:, :, 1] * 0.4 - l5_rgb_n[:, :, 2] * 0.7) * 2.2, 0.0, 1.0)

    holo_weight = 0.58 + 0.56 * frame_alpha + 0.28 * goldness * frame_alpha
    holo_weight = holo_weight * (1.0 - 0.72 * text_protect) + 0.22 * text_protect
    sparkle_weight = frame_alpha * (0.45 + 0.55 * goldness) * (1.0 - 0.88 * text_protect)
    return mask_f, rim_mask, holo_weight, sparkle_weight


def make_rainbow_lut(n: int = 1024) -> np.ndarray:
    t = np.linspace(0.0, 1.0, n, endpoint=False, dtype=np.float32)
    stops_t = np.array([0.0, 0.16, 0.33, 0.50, 0.67, 0.84, 1.0], dtype=np.float32)
    stops_c = np.array([
        [1.00, 0.18, 0.58],
        [1.00, 0.84, 0.20],
        [0.18, 0.98, 0.68],
        [0.16, 0.78, 1.00],
        [0.60, 0.34, 1.00],
        [1.00, 0.26, 0.46],
        [1.00, 0.18, 0.58],
    ], dtype=np.float32)
    lut = np.zeros((n, 3), dtype=np.float32)
    for c in range(3):
        lut[:, c] = np.interp(t, stops_t, stops_c[:, c])
    return lut


def premultiply_rgba_u8(rgba: np.ndarray) -> np.ndarray:
    out = rgba.astype(np.float32)
    a = out[:, :, 3:4] * (1.0 / 255.0)
    out[:, :, :3] *= a
    return out


def project_corners(cw: float, ch: float, yaw_deg: float, pitch_deg: float, roll_deg: float,
                    cx: float, cy: float, focal: float = 3200.0, z_offset: float = 0.0) -> np.ndarray:
    rx, ry, rz = math.radians(pitch_deg), math.radians(yaw_deg), math.radians(roll_deg)
    cx_r, sx_r = math.cos(rx), math.sin(rx)
    cy_r, sy_r = math.cos(ry), math.sin(ry)
    cz_r, sz_r = math.cos(rz), math.sin(rz)

    Rx = np.array([[1, 0, 0], [0, cx_r, -sx_r], [0, sx_r, cx_r]], dtype=np.float64)
    Ry = np.array([[cy_r, 0, sy_r], [0, 1, 0], [-sy_r, 0, cy_r]], dtype=np.float64)
    Rz = np.array([[cz_r, -sz_r, 0], [sz_r, cz_r, 0], [0, 0, 1]], dtype=np.float64)
    R = Rz @ Rx @ Ry

    hw, hh = cw * 0.5, ch * 0.5
    pts3d = np.array([
        [-hw, -hh, z_offset],
        [ hw, -hh, z_offset],
        [ hw,  hh, z_offset],
        [-hw,  hh, z_offset],
    ], dtype=np.float64)
    rot = pts3d @ R.T
    z = focal - rot[:, 2]
    scale = focal / z
    return np.stack([cx + rot[:, 0] * scale, cy + rot[:, 1] * scale], axis=1).astype(np.float32)


def sample_layer_pm(layer_pm: np.ndarray, cw: int, ch: int, scale: float, dx: float, dy: float,
                    interp: int = cv2.INTER_CUBIC) -> np.ndarray:
    lh, lw = layer_pm.shape[:2]
    M = np.array([
        [scale, 0.0, cw * 0.5 + dx - (lw * 0.5) * scale],
        [0.0, scale, ch * 0.5 + dy - (lh * 0.5) * scale],
    ], dtype=np.float32)
    bv = (0.0, 0.0, 0.0, 0.0) if layer_pm.shape[2] == 4 else (0.0, 0.0, 0.0)
    return cv2.warpAffine(layer_pm, M, (cw, ch), flags=interp, borderMode=cv2.BORDER_CONSTANT, borderValue=bv)


def blend_warped_roi_pm(frame: np.ndarray, src_pm_rgba: np.ndarray, src_corners: np.ndarray,
                        dst_corners: np.ndarray, ssaa: int = 1, rgb_scale: float = 1.0,
                        interp: int = cv2.INTER_CUBIC) -> tuple[int, int, int, int] | None:
    H, W = frame.shape[:2]
    x1 = max(0, int(math.floor(dst_corners[:, 0].min())) - 3)
    y1 = max(0, int(math.floor(dst_corners[:, 1].min())) - 3)
    x2 = min(W, int(math.ceil(dst_corners[:, 0].max())) + 4)
    y2 = min(H, int(math.ceil(dst_corners[:, 1].max())) + 4)
    if x1 >= x2 or y1 >= y2:
        return None
    roi_w, roi_h = x2 - x1, y2 - y1
    local_dst = dst_corners - np.array([[x1, y1]], dtype=np.float32)

    if ssaa > 1:
        M = cv2.getPerspectiveTransform(src_corners, local_dst * ssaa)
        warped_hi = cv2.warpPerspective(
            src_pm_rgba, M, (roi_w * ssaa, roi_h * ssaa),
            flags=interp, borderMode=cv2.BORDER_CONSTANT, borderValue=(0.0, 0.0, 0.0, 0.0),
        )
        warped = cv2.resize(warped_hi, (roi_w, roi_h), interpolation=cv2.INTER_AREA)
    else:
        M = cv2.getPerspectiveTransform(src_corners, local_dst)
        warped = cv2.warpPerspective(
            src_pm_rgba, M, (roi_w, roi_h),
            flags=interp, borderMode=cv2.BORDER_CONSTANT, borderValue=(0.0, 0.0, 0.0, 0.0),
        )

    a = np.clip(warped[:, :, 3:4] * (1.0 / 255.0), 0.0, 1.0)
    pm_rgb = np.clip(warped[:, :, :3], 0.0, 255.0)
    if rgb_scale != 1.0:
        pm_rgb *= rgb_scale

    roi = frame[y1:y2, x1:x2]
    roi *= (1.0 - a)
    roi += pm_rgb
    return x1, y1, x2, y2


def apply_luma_unsharp_roi(frame: np.ndarray, bbox: tuple[int, int, int, int],
                           amount: float = 0.26, sigma: float = 1.05, threshold: float = 2.8):
    x1, y1, x2, y2 = bbox
    roi = frame[y1:y2, x1:x2]
    luma = 0.2126 * roi[:, :, 0] + 0.7152 * roi[:, :, 1] + 0.0722 * roi[:, :, 2]
    blur = cv2.GaussianBlur(luma, (0, 0), sigma)
    detail = luma - blur
    mask = np.clip((np.abs(detail) - threshold) * 0.25, 0.0, 1.0)
    roi += np.clip(detail * (amount * mask), -24.0, 24.0)[..., None]


def _resolve_layer_dir(base_dir: Path) -> tuple[Path, bool]:
    hd_dir = base_dir / "hd_layers"
    if all((hd_dir / f"layer{i}.png").exists() for i in range(1, 6)):
        return hd_dir, True
    return base_dir, False


def _load_layer1(layer_dir: Path) -> np.ndarray:
    for ext in ("png", "jpg", "jpeg", "webp"):
        p = layer_dir / f"layer1.{ext}"
        if p.exists():
            return np.array(Image.open(p).convert("RGB"))
    raise FileNotFoundError(f"Missing layer1.(png|jpg|webp) in {layer_dir}")


class HoloCardRenderer:
    def __init__(self, base_dir: str | Path, width: int = 1440, height: int = 2560,
                 fps: int = 60, duration: float = 10.0, ssaa: int = 2):
        self.W = width
        self.H = height
        self.FPS = fps
        self.DURATION = duration
        self.N_FRAMES = max(1, int(round(fps * duration)))
        self.ssaa = ssaa
        self.res_scale = width / 1080.0

        layer_dir, use_hd = _resolve_layer_dir(Path(base_dir))
        print(f"Loading {'4x HD' if use_hd else 'standard'} layers from {layer_dir} ...", flush=True)
        l1_raw = _load_layer1(layer_dir)
        l2_raw = np.array(Image.open(layer_dir / "layer2.png").convert("RGBA"))
        l3_raw = np.array(Image.open(layer_dir / "layer3.png").convert("RGBA"))
        l4_raw = np.array(Image.open(layer_dir / "layer4.png").convert("RGBA"))
        l5_raw = np.array(Image.open(layer_dir / "layer5.png").convert("RGBA"))

        src_h, src_w = l5_raw.shape[:2]
        l5_bin = (l5_raw[:, :, 3] > 20).astype(np.uint8)
        contours, _ = cv2.findContours(l5_bin, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        bx, by, bw, bh = cv2.boundingRect(max(contours, key=cv2.contourArea))

        self.DISP_CW = int(round(width * 0.77))
        self.DISP_CH = int(round(self.DISP_CW * (bh / bw)))

        ss_ratio = 1.38 if use_hd else 1.25
        self.CW = int(round(self.DISP_CW * ss_ratio))
        self.CH = int(round(self.DISP_CH * ss_ratio))
        self.HW_C, self.HH_C = self.CW // 2, self.CH // 2
        self.comp_scale = self.CW / bw

        work_scale = min(1.0, self.comp_scale * 1.13)
        work_w, work_h = int(round(src_w * work_scale)), int(round(src_h * work_scale))
        interp_pre = cv2.INTER_AREA if work_scale < 1.0 else cv2.INTER_LANCZOS4

        self.layer_to_comp = self.comp_scale / work_scale
        self.cx_off = (src_w * 0.5 - (bx + bw * 0.5)) * self.comp_scale
        self.cy_off = (src_h * 0.5 - (by + bh * 0.5)) * self.comp_scale

        self.l1_pm = cv2.resize(l1_raw, (work_w, work_h), interpolation=interp_pre).astype(np.float32)
        del l1_raw

        def prep_rgba(arr):
            return cv2.resize(premultiply_rgba_u8(arr), (work_w, work_h), interpolation=interp_pre)

        self.l2_pm = prep_rgba(l2_raw); del l2_raw
        self.l3_pm = prep_rgba(l3_raw); del l3_raw
        self.l4_pm = prep_rgba(l4_raw); del l4_raw

        l5_pm_full = premultiply_rgba_u8(l5_raw)
        l5_card_pm = cv2.resize(l5_pm_full[by:by + bh, bx:bx + bw], (self.CW, self.CH), interpolation=cv2.INTER_AREA)
        self.l5_pm_rgb = l5_card_pm[:, :, :3]
        self.l5_inv_a = 1.0 - np.clip(l5_card_pm[:, :, 3:4] * (1.0 / 255.0), 0.0, 1.0)
        del l5_pm_full, l5_card_pm

        self.card_mask, self.rim_mask, holo_weight, sparkle_weight = build_card_masks(
            l5_raw, (bx, by, bw, bh), self.CW, self.CH
        )
        del l5_raw

        self.holo_w_half = cv2.resize(holo_weight, (self.HW_C, self.HH_C), interpolation=cv2.INTER_AREA)
        self.sparkle_w_full = sparkle_weight
        self.rainbow_lut = make_rainbow_lut(1024)

        yy_h, xx_h = np.mgrid[0:self.HH_C, 0:self.HW_C].astype(np.float32)
        self.un_h = (xx_h / self.HW_C) * 2.0 - 1.0
        self.vn_h = (yy_h / self.HH_C) * 2.0 - 1.0
        self.diag_h = self.un_h * 0.72 + self.vn_h * 0.58

        yy_c, xx_c = np.mgrid[0:self.CH, 0:self.CW].astype(np.float32)
        self.un_c = (xx_c / self.CW) * 2.0 - 1.0
        self.vn_c = (yy_c / self.CH) * 2.0 - 1.0
        groove_c = self.un_c * 130.0 - self.vn_c * 95.0
        hatch_u_c = self.un_c * 72.0 + self.vn_c * 72.0
        hatch_v_c = self.un_c * 72.0 - self.vn_c * 72.0
        self.sin_g, self.cos_g = np.sin(groove_c), np.cos(groove_c)
        self.sin_hu, self.cos_hu = np.sin(hatch_u_c), np.cos(hatch_u_c)
        self.sin_hv, self.cos_hv = np.sin(hatch_v_c), np.cos(hatch_v_c)

        yy_s, xx_s = np.mgrid[0:self.H, 0:self.W].astype(np.float32)
        dx_bg = (xx_s - self.W * 0.5) / (680.0 * self.res_scale)
        dy_bg = (yy_s - self.H * 0.5) / (1080.0 * self.res_scale)
        t_bg = np.clip(np.sqrt(dx_bg * dx_bg + dy_bg * dy_bg), 0.0, 1.4) / 1.4
        c_center = np.array([38.0, 25.0, 58.0], dtype=np.float32)
        c_mid = np.array([18.0, 11.0, 30.0], dtype=np.float32)
        c_edge = np.array([7.0, 4.0, 13.0], dtype=np.float32)
        w_mid = np.clip(t_bg * 2.0, 0.0, 1.0)[..., None]
        w_edge = np.clip((t_bg - 0.45) / 0.55, 0.0, 1.0)[..., None]
        self.base_bg = (c_center * (1.0 - w_mid) + c_mid * w_mid) * (1.0 - w_edge) + c_edge * w_edge

        yy_q, xx_q = np.mgrid[0:self.H // 4, 0:self.W // 4].astype(np.float32)
        self.xx_q, self.yy_q = xx_q * 4.0, yy_q * 4.0

        rng = np.random.default_rng(42)
        self.n_embers = 40
        self.emb_x0 = rng.uniform(50 * self.res_scale, self.W - 50 * self.res_scale, self.n_embers)
        self.emb_y0 = rng.uniform(0, self.H, self.n_embers)
        self.emb_size = rng.uniform(2.0, 5.0, self.n_embers) * self.res_scale
        self.emb_phase = rng.uniform(0, 2 * math.pi, self.n_embers)
        self.emb_drift = rng.uniform(18.0, 45.0, self.n_embers) * self.res_scale
        self.emb_cycles = rng.choice([1, 2], size=self.n_embers)
        self.emb_alpha = rng.uniform(0.16, 0.44, self.n_embers)

        self.src_corners = np.array([[0, 0], [self.CW, 0], [self.CW, self.CH], [0, self.CH]], dtype=np.float32)

        gold_slab = np.zeros((self.CH, self.CW, 4), dtype=np.float32)
        gold_grad = np.clip(0.55 + 0.45 * np.sin(self.un_c * 2.4 + self.vn_c * 1.9), 0.0, 1.0)
        gold_slab[:, :, 0] = (152.0 + 98.0 * gold_grad) * self.card_mask
        gold_slab[:, :, 1] = (114.0 + 94.0 * gold_grad) * self.card_mask
        gold_slab[:, :, 2] = (40.0 + 62.0 * gold_grad) * self.card_mask
        gold_slab[:, :, 3] = self.card_mask * 255.0
        self.gold_slab_pm = gold_slab

        self.warm_glow_c = np.array([62.0, 30.0, 14.0], dtype=np.float32)
        self.cool_glow_c = np.array([22.0, 14.0, 54.0], dtype=np.float32)
        self.ember_c = np.array([255.0, 198.0, 110.0], dtype=np.float32)
        self.slash_c = np.array([34.0, 20.0, 4.0], dtype=np.float32)
        self.spec_c = np.array([1.0, 0.97, 0.91], dtype=np.float32)
        self.rim_c = np.array([0.52, 0.42, 0.24], dtype=np.float32)
        self.sh_tint = np.array([18.0, 8.0, 5.0], dtype=np.float32)
        self.px_scale = self.CW / 830.0

    def render_single_frame(self, i: int) -> np.ndarray:
        W, H, CW, CH = self.W, self.H, self.CW, self.CH
        HW_C, HH_C = self.HW_C, self.HH_C
        ps, rs = self.px_scale, self.res_scale
        two_pi = 2.0 * math.pi

        u = i / self.N_FRAMES
        # Seamless figure-8 Lissajous loop (exact start/end continuity)
        tx = math.sin(two_pi * u * 2.0) * 0.94
        ty = math.sin(two_pi * u * 4.0) * 0.64
        roll_deg = math.sin(two_pi * u * 2.0 + math.pi * 0.5) * 1.4
        float_y = math.sin(two_pi * u * 2.0) * 12.0 * rs
        yaw_deg, pitch_deg = tx * 21.5, -ty * 15.5

        s_base = self.layer_to_comp
        comp = sample_layer_pm(self.l1_pm, CW, CH, s_base * 1.12, self.cx_off - tx * 56.0 * ps, self.cy_off - ty * 40.0 * ps)

        c2 = sample_layer_pm(self.l2_pm, CW, CH, s_base * 1.07, self.cx_off - tx * 32.0 * ps, self.cy_off - ty * 23.0 * ps)
        a2 = np.clip(c2[:, :, 3:4] * (1.0 / 255.0), 0.0, 1.0)
        comp *= (1.0 - a2); comp += np.clip(c2[:, :, :3], 0.0, 255.0)

        c3 = sample_layer_pm(self.l3_pm, CW, CH, s_base * 1.02, self.cx_off + tx * 6.0 * ps, self.cy_off + ty * 4.0 * ps)
        a3_raw = np.clip(c3[:, :, 3] * (1.0 / 255.0), 0.0, 1.0)
        a3_half = cv2.resize(a3_raw, (HW_C, HH_C), interpolation=cv2.INTER_AREA)
        M_sh = np.array([[1.0, 0.0, -tx * 10.0 * ps], [0.0, 1.0, (6.0 - ty * 7.0) * ps]], dtype=np.float32)
        k_sh = max(15, int(round(15 * ps)) | 1)
        a3_sh_h = cv2.GaussianBlur(cv2.warpAffine(a3_half, M_sh, (HW_C, HH_C), flags=cv2.INTER_LINEAR), (k_sh, k_sh), 4.0 * ps)
        a3_sh = cv2.resize(a3_sh_h, (CW, CH), interpolation=cv2.INTER_LINEAR)[..., None] * 0.42
        comp *= (1.0 - a3_sh); comp += self.sh_tint * a3_sh

        a3 = a3_raw[..., None]
        comp *= (1.0 - a3); comp += np.clip(c3[:, :, :3], 0.0, 255.0)

        c4 = sample_layer_pm(self.l4_pm, CW, CH, s_base * 1.045, self.cx_off + tx * 24.0 * ps, self.cy_off + ty * 17.0 * ps)
        a4 = np.clip(c4[:, :, 3:4] * (1.0 / 255.0), 0.0, 1.0)
        c4_pm = np.clip(c4[:, :, :3], 0.0, 255.0)
        comp *= (1.0 - a4); comp += c4_pm
        slash_glow = np.clip((c4_pm[:, :, 0] - 165.0 * a4[:, :, 0]) * (1.0 / 85.0), 0.0, 1.0)[..., None] * a4
        comp += slash_glow * (self.slash_c * (0.65 + 0.35 * abs(tx)))
        np.clip(comp, 0.0, 255.0, out=comp)

        comp *= self.l5_inv_a; comp += self.l5_pm_rgb

        # Holographic rainbow foil + full-res micro-grooves
        tilt_energy = min(1.0, math.hypot(tx, ty))
        phase_h = self.diag_h * 0.85 - (tx * 0.72 + ty * 0.48)
        rainbow_h = self.rainbow_lut[(np.floor(phase_h * 1024.0).astype(np.int32)) & 1023]
        shift_d = tx * 0.88 + ty * 0.56
        beam_h = np.clip(
            np.exp(-((self.diag_h - shift_d) ** 2) * (1.0 / 0.24))
            + 0.48 * np.exp(-((self.diag_h + 0.65 - shift_d) ** 2) * (1.0 / 0.16)),
            0.0, 1.0,
        )
        holo_str_h = (0.17 + 0.25 * tilt_energy) * beam_h * self.holo_w_half
        holo_rgb_h = rainbow_h * holo_str_h[..., None]
        holo_add_h = rainbow_h * (holo_str_h * 0.20)[..., None]
        sx, sy = tx * 0.68, ty * 0.62
        spec_h = np.exp(-((self.un_h - sx) ** 2 + (self.vn_h - sy) ** 2) * (1.0 / 0.52)) * (0.18 + 0.14 * tilt_energy)

        holo_rgb = cv2.resize(holo_rgb_h, (CW, CH), interpolation=cv2.INTER_LINEAR)
        holo_add = cv2.resize(holo_add_h, (CW, CH), interpolation=cv2.INTER_LINEAR)
        holo_str = cv2.resize(holo_str_h, (CW, CH), interpolation=cv2.INTER_LINEAR)[..., None]
        spec = cv2.resize(spec_h, (CW, CH), interpolation=cv2.INTER_LINEAR)[..., None]
        beam_full = cv2.resize(beam_h, (CW, CH), interpolation=cv2.INTER_LINEAR)
        rainbow_full = cv2.resize(rainbow_h, (CW, CH), interpolation=cv2.INTER_LINEAR)

        pg, pu, pv = tx * 24.0 + ty * 14.0, tx * 20.0, -ty * 18.0
        groove = 0.5 + 0.5 * (self.sin_g * math.cos(pg) + self.cos_g * math.sin(pg))
        su = self.sin_hu * math.cos(pu) + self.cos_hu * math.sin(pu)
        sv = self.sin_hv * math.cos(pv) + self.cos_hv * math.sin(pv)
        diamond = 0.5 + 0.5 * (su * sv)
        g2 = groove * groove; g4 = g2 * g2
        d2 = diamond * diamond; d6 = d2 * d2 * d2
        spark_full = (d6 * 0.72 + g4 * 0.28) * self.sparkle_w_full * (0.28 + 0.72 * beam_full)

        comp_n = comp * (1.0 / 255.0)
        dodge = np.clip(comp_n / np.maximum(1.0 - holo_rgb * 0.88, 0.19), 0.0, 1.0)
        screen = 1.0 - (1.0 - comp_n) * (1.0 - holo_rgb * 0.80)
        w_hs = holo_str * 0.56
        comp_n = comp_n * (1.0 - w_hs) + (0.48 * dodge + 0.52 * screen) * w_hs
        comp_n += holo_add + rainbow_full * (spark_full * 0.40)[..., None] + spec * self.spec_c * (0.48 + 0.52 * comp_n)
        rim_dir = np.clip(0.5 + 0.5 * (self.un_c * tx + self.vn_c * ty), 0.0, 1.0)
        comp_n += (self.rim_mask * (0.35 + 0.65 * rim_dir))[..., None] * self.rim_c
        np.clip(comp_n, 0.0, 1.0, out=comp_n)

        card_pm_rgba = np.empty((CH, CW, 4), dtype=np.float32)
        card_pm_rgba[:, :, :3] = comp_n * (self.card_mask[..., None] * 255.0)
        card_pm_rgba[:, :, 3] = self.card_mask * 255.0

        # Backdrop + glow + embers
        frame = self.base_bg.copy()
        gx, gy = W * 0.5 - tx * 145.0 * rs, H * 0.5 - 30.0 * rs - ty * 105.0 * rs
        halo_q = np.exp(-(((self.xx_q - gx) / (560.0 * rs)) ** 2 + ((self.yy_q - gy) / (760.0 * rs)) ** 2) * 1.35)[..., None] * self.warm_glow_c
        gx2, gy2 = W * 0.5 + tx * 160.0 * rs, H * 0.5 + 110.0 * rs + ty * 95.0 * rs
        halo_q += np.exp(-(((self.xx_q - gx2) / (580.0 * rs)) ** 2 + ((self.yy_q - gy2) / (760.0 * rs)) ** 2) * 1.45)[..., None] * self.cool_glow_c
        frame += cv2.resize(halo_q, (W, H), interpolation=cv2.INTER_LINEAR)

        for k in range(self.n_embers):
            py = (self.emb_y0[k] - u * H * self.emb_cycles[k]) % H
            px = self.emb_x0[k] + math.sin(two_pi * u * 2.0 + self.emb_phase[k]) * self.emb_drift[k]
            flick = 0.55 + 0.45 * math.sin(two_pi * u * 4.0 + self.emb_phase[k])
            rad = int(math.ceil(self.emb_size[k] * 2.6))
            x1, x2 = max(0, int(px) - rad), min(W, int(px) + rad + 1)
            y1, y2 = max(0, int(py) - rad), min(H, int(py) + rad + 1)
            if x1 < x2 and y1 < y2:
                yy_p, xx_p = np.mgrid[y1:y2, x1:x2].astype(np.float32)
                d2 = ((xx_p - px) ** 2 + (yy_p - py) ** 2) / (self.emb_size[k] ** 2)
                frame[y1:y2, x1:x2] += np.exp(-d2 * 0.85)[..., None] * (self.emb_alpha[k] * flick) * self.ember_c

        card_cx = W * 0.5 + tx * 16.0 * rs
        card_cy = H * 0.5 + float_y + ty * 12.0 * rs
        focal = 2400.0 * rs

        sh_corners = project_corners(
            self.DISP_CW, self.DISP_CH, yaw_deg, pitch_deg, roll_deg,
            card_cx - tx * 55.0 * rs, card_cy + 48.0 * rs - ty * 42.0 * rs,
            focal=focal, z_offset=-18.0 * rs,
        )
        sh_q = cv2.warpPerspective(self.card_mask, cv2.getPerspectiveTransform(self.src_corners, sh_corners * 0.25), (W // 4, H // 4), flags=cv2.INTER_LINEAR)
        k_dsh = max(39, int(round(39 * rs)) | 1)
        sh_q = cv2.GaussianBlur(sh_q, (k_dsh, k_dsh), 13.0 * rs)
        frame *= (1.0 - cv2.resize(sh_q, (W, H), interpolation=cv2.INTER_LINEAR)[..., None] * 0.78)

        for z_off, shade in ((-11.5, 0.38), (-9.0, 0.55), (-6.5, 0.74), (-4.0, 0.90), (-1.8, 1.02)):
            edge_corners = project_corners(self.DISP_CW, self.DISP_CH, yaw_deg, pitch_deg, roll_deg, card_cx, card_cy, focal=focal, z_offset=z_off * rs)
            blend_warped_roi_pm(frame, self.gold_slab_pm, self.src_corners, edge_corners, ssaa=1, rgb_scale=shade, interp=cv2.INTER_LINEAR)

        dst_corners = project_corners(self.DISP_CW, self.DISP_CH, yaw_deg, pitch_deg, roll_deg, card_cx, card_cy, focal=focal, z_offset=0.0)
        card_bbox = blend_warped_roi_pm(frame, card_pm_rgba, self.src_corners, dst_corners, ssaa=self.ssaa, rgb_scale=1.0, interp=cv2.INTER_CUBIC)
        if card_bbox is not None:
            apply_luma_unsharp_roi(frame, card_bbox, amount=0.26, sigma=1.05, threshold=2.8)

        return np.clip(frame, 0.0, 255.0).astype(np.uint8)


def render_video(base_dir: str | Path, out_mp4: str | Path, preset: str = "2k",
                 fps: int = 60, duration: float = 10.0, crf: int = 14, workers: int = 4,
                 ssaa: int = 2):
    width, height = PRESETS[preset]
    out_p = Path(out_mp4)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    renderer = HoloCardRenderer(base_dir, width=width, height=height, fps=fps, duration=duration, ssaa=ssaa)

    level = "5.1" if width >= 1440 else "4.2"
    cmd = [
        "ffmpeg", "-y", "-loglevel", "warning",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{width}x{height}", "-r", str(fps), "-i", "-",
        "-c:v", "libx264", "-profile:v", "high", "-level", level,
        "-preset", "slow", "-crf", str(crf), "-pix_fmt", "yuv420p",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-movflags", "+faststart", str(out_p),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    t0 = time.time()
    n_frames = renderer.N_FRAMES
    print(f"Rendering {n_frames} frames ({width}x{height} @ {fps}fps, CRF {crf}, workers={workers})...", flush=True)

    batch_size = max(workers * 2, 6)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for start in range(0, n_frames, batch_size):
            end = min(n_frames, start + batch_size)
            futs = [pool.submit(renderer.render_single_frame, idx) for idx in range(start, end)]
            for idx, fut in zip(range(start, end), futs):
                proc.stdin.write(fut.result().tobytes())
                if (idx + 1) % max(fps, 30) == 0 or (idx + 1) == n_frames:
                    el = time.time() - t0
                    rate = (idx + 1) / max(el, 1e-6)
                    print(f"  {idx + 1}/{n_frames} frames ({el:.1f}s, {rate:.2f} fps, ETA {(n_frames - idx - 1) / rate:.0f}s)", flush=True)

    proc.stdin.close()
    ret = proc.wait()
    if ret != 0:
        raise RuntimeError(f"ffmpeg exited with code {ret}")
    size_mb = out_p.stat().st_size / (1024 * 1024)
    print(f"Done! {out_p} ({size_mb:.2f} MB) in {time.time() - t0:.1f}s", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Render 2.5D parallax holo card MP4")
    parser.add_argument("--input", required=True, help="Directory with layer1..layer5 (uses hd_layers/ automatically if present)")
    parser.add_argument("--out", default="out/card-2k.mp4")
    parser.add_argument("--preset", choices=list(PRESETS.keys()), default="2k")
    parser.add_argument("--fps", type=int, default=60)
    parser.add_argument("--duration", type=float, default=10.0)
    parser.add_argument("--crf", type=int, default=14)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--ssaa", type=int, default=2, choices=[1, 2])
    args = parser.parse_args()
    render_video(args.input, args.out, args.preset, args.fps, args.duration, args.crf, args.workers, args.ssaa)
