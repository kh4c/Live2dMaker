"""
Live2dMaker - 4K Live2D Layer Extraction Engine.

Features:
  - Smart Palette-Aware Auto Chroma Keying (auto-detects Chroma Green #00E040,
    Chroma Blue #1E6BFF, or Chroma Magenta #FF00CC from corner sampling) with
    physical alpha unmixing and hue-preserving edge despill (zero olive/green fringe)
  - Sub-pixel ECC Alignment Lock (< 0.5 px) across all surgical Nano Banana peels
  - Premultiplied-alpha super-sampled face-kit placement & background-unmixed anime lineart
  - Convex-hull hole-free anime iris + crisp specular highlights + hair-free/iris-free lashes
  - Smooth automatic ear-cheek contour separation with inward ear tuck & ear attachment pivots
  - Pure skin-extended neck + neck-free body collar window (zero ghost outline or shirt bleed)
  - Clean temple-tucked bangs / side-hair split + soft fringe-only `bangs_shadow`
  - Optional independent floating `halo` extraction + clean removal from hair layers
  - Visual contact sheet, recomposition QA check, and landmark debug overlay
"""

import argparse
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw


# ---------------------------------------------------------------------------
# 1. Smart Palette-Aware Chroma Keying & Hue-Preserving Edge Despill
# ---------------------------------------------------------------------------

def sample_bg_color(rgb: np.ndarray) -> tuple[np.ndarray, str]:
    """
    Estimate flat chroma-key background RGB from image corners and auto-classify
    key mode: 'green', 'blue', or 'magenta'.
    """
    h, w = rgb.shape[:2]
    m = max(8, min(h, w) // 40)
    patches = np.concatenate([
        rgb[:m, :m].reshape(-1, 3),
        rgb[:m, -m:].reshape(-1, 3),
        rgb[-m:, :m].reshape(-1, 3),
        rgb[-m:, -m:].reshape(-1, 3),
    ], axis=0)
    bg = np.median(patches, axis=0).astype(np.float32)
    r, g, b = float(bg[0]), float(bg[1]), float(bg[2])

    if g > max(r, b) + 35.0:
        mode = "green"
    elif b > max(r, g) + 35.0:
        mode = "blue"
    elif min(r, b) > g + 35.0:
        mode = "magenta"
    else:
        mode = "green" if g >= b else "blue"
    return bg, mode


def chroma_key_rgba(rgb: np.ndarray, bg_rgb: np.ndarray | None = None,
                    key_mode: str | None = None,
                    low_dist: float = 48.0, high_dist: float = 128.0,
                    min_component_area: int = 45,
                    preserve_glow: bool = False) -> np.ndarray:
    """
    Palette-aware studio chroma-key removal with exact physical color unmixing
    and hue-preserving spill suppression.
    - Eliminates dark olive-green / forest-green halos on warm brown skin outlines
      and dark navy hair wisps under Chroma Green (#00E040)
    - Preserves bright cyan/aqua halos and blue eyes cleanly
    - Full backward compatibility for Chroma Blue (#1E6BFF) and Chroma Magenta (#FF00CC)
    """
    f = rgb.astype(np.float32)
    if bg_rgb is None or key_mode is None:
        bg_rgb, key_mode = sample_bg_color(rgb)

    diff = f - bg_rgb[None, None, :]
    dist = np.linalg.norm(diff, axis=2)

    r, g, b = f[:, :, 0], f[:, :, 1], f[:, :, 2]
    br, bg_c, bb = float(bg_rgb[0]), float(bg_rgb[1]), float(bg_rgb[2])

    if key_mode == "green":
        excess = g - np.maximum(r, b)
        bg_excess = max(bg_c - max(br, bb), 1.0)
    elif key_mode == "magenta":
        excess = np.minimum(r, b) - g
        bg_excess = max(min(br, bb) - bg_c, 1.0)
    else:  # blue
        excess = b - np.maximum(r, g)
        bg_excess = max(bb - max(br, bg_c), 1.0)

    key_ratio = np.clip(excess / bg_excess, 0.0, 1.30)

    # Physical upper-bound alpha from chroma excess + Euclidean distance ramp
    alpha_dist = np.clip((dist - low_dist) / max(high_dist - low_dist, 1.0), 0.0, 1.0)
    if preserve_glow:
        alpha_key = np.clip((0.78 - key_ratio) / 0.66, 0.0, 1.0)
    else:
        alpha_key = np.clip((0.74 - key_ratio) / 0.62, 0.0, 1.0)
    alpha = np.minimum(alpha_dist, alpha_key)

    # Remove tiny isolated background compression specks
    fg_core = (alpha > 0.28).astype(np.uint8)
    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(fg_core, connectivity=8)
    clean_mask = np.zeros_like(fg_core)
    for idx in range(1, num_labels):
        if stats[idx, cv2.CC_STAT_AREA] >= min_component_area:
            clean_mask[labels == idx] = 1
    dilated = cv2.dilate(clean_mask, np.ones((5, 5), np.uint8), iterations=1)
    alpha = alpha * dilated.astype(np.float32)

    # Physical color unmixing on semi-transparent fringe AND chroma-contaminated boundary pixels
    out_rgb = f.copy()
    fringe = (alpha > 0.015) & ((alpha < 0.995) | (key_ratio > 0.025))
    if np.any(fringe):
        a_f = alpha[fringe]
        kr_f = key_ratio[fringe]
        # Background weight is strictly (1 - alpha) on AA fringe, or residual spill ratio on opaque edge
        bg_w = np.where(a_f < 0.96, 1.0 - a_f, np.minimum(kr_f * 0.88, 0.45))
        bg_w = np.clip(bg_w, 0.0, 0.82)[:, None]
        fg_w = np.maximum(1.0 - bg_w, 0.24)
        unmixed = (f[fringe] - bg_w * bg_rgb[None, :]) / fg_w
        out_rgb[fringe] = np.clip(unmixed, 0.0, 255.0)

    # Hue-preserving VFX spill suppression on a 4px edge band (zero olive/teal rims!)
    edge_band = cv2.dilate((alpha < 0.99).astype(np.uint8), np.ones((9, 9), np.uint8), iterations=1) > 0
    spill_pixels = edge_band & (alpha > 0.01)
    if np.any(spill_pixels):
        or_c = out_rgb[:, :, 0]
        og_c = out_rgb[:, :, 1]
        ob_c = out_rgb[:, :, 2]
        if key_mode == "green":
            # Prevent magenta/pink over-subtraction on dark hair/outlines when unmixing bright green!
            min_rb = np.minimum(or_c, ob_c)
            # Only preserve genuine magenta art if the original pixel was ALREADY magenta (G < min(R,B) - 8)
            orig_is_magenta = f[:, :, 1] < (np.minimum(f[:, :, 0], f[:, :, 2]) - 8.0)
            g_floor = np.where(orig_is_magenta, f[:, :, 1], min_rb * 0.96)
            og_c = np.where(spill_pixels & (og_c < g_floor), g_floor, og_c)
            # Preserve high G ONLY on genuine bright cyan/aqua (like Aris's halo),
            # while clamping olive/green spill neutrally on warm brown outlines & dark navy hair
            # (without boosting R/B, which avoids pinkish-magenta edges on dark backgrounds!)
            cyan_w = (
                np.clip((ob_c - or_c - 10.0) / 28.0, 0.0, 1.0)
                * np.clip((ob_c - 100.0) / 45.0, 0.0, 1.0)
            )
            avg_rb = 0.48 * or_c + 0.52 * ob_c
            max_rb = np.maximum(or_c, ob_c)
            g_cap = (1.0 - cyan_w) * avg_rb + cyan_w * max_rb
            og_c = np.where(spill_pixels & (og_c > g_cap), g_cap, og_c)
            out_rgb[:, :, 1] = og_c
        elif key_mode == "blue":
            # Preserve violet/magenta highlights while despilling blue edges cleanly
            violet_w = (
                np.clip((or_c - og_c - 12.0) / 28.0, 0.0, 1.0)
                * np.clip((or_c - 100.0) / 45.0, 0.0, 1.0)
            )
            avg_rg = 0.50 * (or_c + og_c)
            max_rg = np.maximum(or_c, og_c)
            b_cap = (1.0 - violet_w) * avg_rg + violet_w * max_rg
            spill = np.where(spill_pixels & (ob_c > b_cap), ob_c - b_cap, 0.0)
            out_rgb[:, :, 2] = ob_c - spill
            out_rgb[:, :, 0] = np.clip(or_c + spill * 0.18 * (1.0 - violet_w), 0.0, 255.0)
            out_rgb[:, :, 1] = np.clip(og_c + spill * 0.14 * (1.0 - violet_w), 0.0, 255.0)
        elif key_mode == "magenta":
            cap = og_c + 10.0
            m_mask = spill_pixels & (or_c > cap) & (ob_c > cap)
            out_rgb[:, :, 0] = np.where(m_mask, cap, or_c)
            out_rgb[:, :, 2] = np.where(m_mask, cap, ob_c)

    out_rgb = np.where(alpha[:, :, None] > 0.01, out_rgb, 0.0)
    return np.dstack([
        np.clip(out_rgb, 0, 255).astype(np.uint8),
        np.clip(alpha * 255.0, 0, 255).astype(np.uint8),
    ])


# ---------------------------------------------------------------------------
# 2. Subpixel ECC Alignment Lock
# ---------------------------------------------------------------------------

def align_to_reference(target_rgb: np.ndarray, ref_rgb: np.ndarray,
                       mask: np.ndarray | None = None,
                       max_shift: float = 28.0) -> tuple[np.ndarray, tuple[float, float]]:
    th, tw = target_rgb.shape[:2]
    rh, rw = ref_rgb.shape[:2]
    if (th, tw) != (rh, rw):
        target_rgb = cv2.resize(target_rgb, (rw, rh), interpolation=cv2.INTER_LANCZOS4)

    ref_gray = cv2.cvtColor(ref_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    tgt_gray = cv2.cvtColor(target_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0

    scale = 0.5
    rg_s = cv2.resize(ref_gray, (0, 0), fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    tg_s = cv2.resize(tgt_gray, (0, 0), fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    m_s = None
    if mask is not None:
        m_s = cv2.resize(mask.astype(np.uint8), (rg_s.shape[1], rg_s.shape[0]),
                         interpolation=cv2.INTER_NEAREST)

    warp = np.eye(2, 3, dtype=np.float32)
    criteria = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 120, 1e-5)
    try:
        _, warp = cv2.findTransformECC(
            rg_s, tg_s, warp, cv2.MOTION_TRANSLATION, criteria, inputMask=m_s, gaussFiltSize=5
        )
        dx = float(warp[0, 2] / scale)
        dy = float(warp[1, 2] / scale)
        if abs(dx) > max_shift or abs(dy) > max_shift:
            return target_rgb, (0.0, 0.0)
        full_warp = np.array([[1.0, 0.0, dx], [0.0, 1.0, dy]], dtype=np.float32)
        aligned = cv2.warpAffine(
            target_rgb, full_warp, (rw, rh),
            flags=cv2.INTER_LANCZOS4 | cv2.WARP_INVERSE_MAP,
            borderMode=cv2.BORDER_REPLICATE
        )
        return aligned, (dx, dy)
    except cv2.error:
        return target_rgb, (0.0, 0.0)


# ---------------------------------------------------------------------------
# 3. Utility Helpers (Premultiplied Resize, Lineart Unmixing, Masks)
# ---------------------------------------------------------------------------

def smooth_mask(mask_f: np.ndarray, blur_k: int = 3) -> np.ndarray:
    m = np.clip(mask_f.astype(np.float32), 0.0, 1.0)
    if blur_k >= 3:
        m = cv2.GaussianBlur(m, (blur_k, blur_k), 0)
    return np.clip(m, 0.0, 1.0)


def largest_component(bin_mask: np.ndarray) -> np.ndarray:
    num, labels, stats, _ = cv2.connectedComponentsWithStats(bin_mask.astype(np.uint8), connectivity=8)
    if num <= 1:
        return bin_mask.astype(np.uint8)
    best = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    return (labels == best).astype(np.uint8)


def fill_holes(bin_mask: np.ndarray) -> np.ndarray:
    h, w = bin_mask.shape
    flood = bin_mask.copy().astype(np.uint8)
    mask = np.zeros((h + 2, w + 2), np.uint8)
    cv2.floodFill(flood, mask, (0, 0), 255)
    holes = (flood == 0).astype(np.uint8)
    return np.clip(bin_mask.astype(np.uint8) | holes, 0, 1)


def convex_hull_mask(bin_mask: np.ndarray) -> np.ndarray:
    """Fill concave edge notches (e.g. highlight on iris rim) via convex hull."""
    contours, _ = cv2.findContours(bin_mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not contours:
        return bin_mask.astype(np.uint8)
    pts = np.vstack(contours)
    hull = cv2.convexHull(pts)
    out = np.zeros_like(bin_mask, dtype=np.uint8)
    cv2.drawContours(out, [hull], -1, 1, thickness=-1)
    return out


def color_diff_lab(img_a: np.ndarray, img_b: np.ndarray) -> np.ndarray:
    lab_a = cv2.cvtColor(img_a, cv2.COLOR_RGB2LAB).astype(np.float32)
    lab_b = cv2.cvtColor(img_b, cv2.COLOR_RGB2LAB).astype(np.float32)
    return np.linalg.norm(lab_a - lab_b, axis=2)


def unmix_lineart_from_bg(orig_rgb: np.ndarray, bg_rgb: np.ndarray, alpha_f: np.ndarray,
                          fallback_rgb: np.ndarray | None = None) -> np.ndarray:
    """
    Recover pure dark anime lineart color from anti-aliased pixels drawn over skin/background:
        I = alpha * C_line + (1 - alpha) * B  ==>  C_line = (I - (1 - alpha) * B) / alpha
    Prevents pale-skin double-blending washout on closed mouth, eyebrows, nose, and eyelashes.
    """
    orig_f = orig_rgb.astype(np.float32)
    bg_f = bg_rgb.astype(np.float32)
    if bg_f.ndim == 1:
        bg_f = bg_f[None, None, :]
    a = np.clip(alpha_f.astype(np.float32), 0.0, 1.0)

    a3 = a[:, :, None]
    unmixed = (orig_f - (1.0 - a3) * bg_f) / np.maximum(a3, 0.24)
    unmixed = np.clip(unmixed, 0.0, 255.0)

    # Estimate canonical dark ink color from the darkest unmixed core pixels (never skin-washed!)
    if fallback_rgb is None:
        core = a > max(0.40, float(np.percentile(a[a > 0.05], 75)) if np.any(a > 0.05) else 0.45)
        if np.any(core):
            core_px = unmixed[core]
            core_lum = 0.299 * core_px[:, 0] + 0.587 * core_px[:, 1] + 0.114 * core_px[:, 2]
            dark_cut = np.percentile(core_lum, 30)
            dark_px = core_px[core_lum <= dark_cut]
            fallback_rgb = np.median(dark_px, axis=0) if len(dark_px) > 0 else np.median(core_px, axis=0)
        else:
            fallback_rgb = np.array([82.0, 58.0, 58.0], dtype=np.float32)

    # Blend smoothly toward canonical dark ink color on semi-transparent AA tails (a < 0.45)
    tail_w = np.clip((0.46 - a) / 0.36, 0.0, 1.0)[:, :, None]
    out = unmixed * (1.0 - tail_w) + fallback_rgb[None, None, :] * tail_w
    out = np.where(a3 > 0.01, out, 0.0)
    return np.clip(out, 0, 255).astype(np.uint8)


def _pad_rgb_into_transparent(rgba: np.ndarray, alpha_thresh: float = 0.15) -> np.ndarray:
    """
    Fill transparent exterior RGB pixels with nearest opaque foreground edge colors
    via distance transform BEFORE Lanczos4 upscaling.
    Eliminates black-background haloing and chroma-key ringing around anime outlines.
    """
    rgb = rgba[:, :, :3]
    fg = (rgba[:, :, 3].astype(np.float32) / 255.0) > alpha_thresh
    if np.all(fg) or not np.any(fg):
        return rgb.copy()
    # OpenCV distanceTransformWithLabels gives 1-based label per zero pixel;
    # run on inverted mask so non-fg pixels map to nearest fg pixel index.
    inv = (~fg).astype(np.uint8)
    _, labels = cv2.distanceTransformWithLabels(inv, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    fg_ys, fg_xs = np.where(fg)
    # Build LUT: label 1..N corresponds to raster-order zero pixels of `inv` (i.e. `fg` pixels)
    lut = rgb[fg_ys, fg_xs]  # shape (N, 3)
    idx = np.clip(labels - 1, 0, len(lut) - 1)
    padded = lut[idx]
    return np.where(fg[:, :, None], rgb, padded)


def _inpaint_roi(img_rgb: np.ndarray, mask_u8: np.ndarray, radius: int) -> np.ndarray:
    """Fast ROI-cropped cv2.inpaint so 4K canvases complete in milliseconds instead of minutes."""
    ys, xs = np.where(mask_u8 > 0)
    if len(xs) == 0:
        return img_rgb.copy()
    h, w = img_rgb.shape[:2]
    r_eff = max(3, min(int(radius), 22))
    pad = max(24, r_eff * 2)
    x0, x1 = max(0, int(xs.min()) - pad), min(w, int(xs.max()) + pad + 1)
    y0, y1 = max(0, int(ys.min()) - pad), min(h, int(ys.max()) + pad + 1)
    out = img_rgb.copy()
    out[y0:y1, x0:x1] = cv2.inpaint(img_rgb[y0:y1, x0:x1], mask_u8[y0:y1, x0:x1], r_eff, cv2.INPAINT_TELEA)
    return out


def _upscale_rgba_crisp_step(rgba: np.ndarray, w2: int, h2: int,
                             preserve_glow: bool = False, stage: int = 1) -> np.ndarray:
    """Single anime/2.5D-preserving crisp RGBA upscale step (<=2.15x per stage)."""
    padded_rgb = _pad_rgb_into_transparent(rgba, alpha_thresh=0.14 if not preserve_glow else 0.04)
    up_rgb = cv2.resize(padded_rgb, (w2, h2), interpolation=cv2.INTER_LANCZOS4)

    if preserve_glow:
        up_f = up_rgb.astype(np.float32)
        blur = cv2.GaussianBlur(up_f, (0, 0), sigmaX=1.0)
        detail = np.clip(up_f - blur, -16.0, 16.0)
        gain = 0.35 if stage == 1 else 0.22
        crisp_rgb = np.clip(up_f + detail * gain, 0.0, 255.0).astype(np.uint8)
    else:
        # Stage 1 cleans source compression while preserving edges; Stage 2 uses lighter pass to protect 2.5D brushwork!
        sig_c = 20 if stage == 1 else 13
        sig_s = 20 if stage == 1 else 13
        smooth_cel = cv2.bilateralFilter(up_rgb, d=5, sigmaColor=sig_c, sigmaSpace=sig_s).astype(np.float32)
        up_f = up_rgb.astype(np.float32)
        lum = cv2.cvtColor(up_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
        gx = cv2.Sobel(lum, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(lum, cv2.CV_32F, 0, 1, ksize=3)
        grad = np.sqrt(gx * gx + gy * gy)
        edge_w = np.clip((grad - 14.0) / 52.0, 0.0, 1.0)
        edge_w = cv2.dilate(edge_w, np.ones((3, 3), np.uint8), iterations=1)
        edge_w = cv2.GaussianBlur(edge_w, (3, 3), 0)[:, :, None]

        blur = cv2.GaussianBlur(up_f, (0, 0), sigmaX=1.05 if stage == 1 else 0.95)
        detail = up_f - blur
        # Asymmetric clamp: crisp dark lineart deepening without bright ringing halos!
        detail = np.clip(detail, -28.0 if stage == 1 else -20.0, 15.0 if stage == 1 else 11.0)
        sharp_gain = 0.70 if stage == 1 else 0.46
        sharp_edge = np.clip(up_f + detail * sharp_gain, 0.0, 255.0)
        crisp_rgb = np.clip(smooth_cel * (1.0 - edge_w) + sharp_edge * edge_w, 0.0, 255.0).astype(np.uint8)

    a_f = rgba[:, :, 3].astype(np.float32) / 255.0
    a_up = np.clip(cv2.resize(a_f, (w2, h2), interpolation=cv2.INTER_CUBIC), 0.0, 1.0)
    if not preserve_glow:
        slope = 1.22 if stage == 1 else 1.14
        a_sharp = np.clip((a_up - 0.5) * slope + 0.5, 0.0, 1.0)
        a_up = np.where((a_up > 0.015) & (a_up < 0.985), a_sharp, a_up)

    out_rgb = np.where((a_up > 0.004)[:, :, None], crisp_rgb, 0)
    return np.dstack([
        out_rgb.astype(np.uint8),
        np.clip(a_up * 255.0, 0.0, 255.0).astype(np.uint8),
    ])


def upscale_rgba_crisp_anime(rgba: np.ndarray, scale: float = 2.0,
                             preserve_glow: bool = False,
                             target_size: tuple[int, int] | None = None) -> np.ndarray:
    """
    Progressive multi-stage anime & 2.5D-preserving crisp RGBA upscaler (supports 2K & 4K pre-segmentation):
      - When upscaling > 2.15x (e.g. 864x1152 -> 3072x4096 4K), runs 1x -> 2x -> target 4K
        so edges stay razor-sharp without Lanczos overshoot or blurry 3.5x single-jump artifacts.
    """
    h, w = rgba.shape[:2]
    if target_size is not None:
        w2, h2 = int(target_size[0]), int(target_size[1])
    else:
        w2, h2 = int(round(w * float(scale))), int(round(h * float(scale)))

    if w2 == w and h2 == h:
        return rgba.copy()
    if w2 < w and h2 < h:
        a = rgba[:, :, 3:4].astype(np.float32) / 255.0
        pm = np.concatenate([rgba[:, :, :3].astype(np.float32) * a, a * 255.0], axis=2)
        res = cv2.resize(pm, (w2, h2), interpolation=cv2.INTER_AREA)
        ra = np.clip(res[:, :, 3:4] / 255.0, 0.0, 1.0)
        rrgb = np.where(ra > 0.004, res[:, :, :3] / np.maximum(ra, 1e-4), 0.0)
        return np.dstack([np.clip(rrgb, 0, 255).astype(np.uint8), np.clip(ra[:, :, 0] * 255.0, 0, 255).astype(np.uint8)])

    ratio = max(w2 / max(float(w), 1.0), h2 / max(float(h), 1.0))
    if ratio > 2.15:
        mid = _upscale_rgba_crisp_step(rgba, w * 2, h * 2, preserve_glow=preserve_glow, stage=1)
        return _upscale_rgba_crisp_step(mid, w2, h2, preserve_glow=preserve_glow, stage=2)
    return _upscale_rgba_crisp_step(rgba, w2, h2, preserve_glow=preserve_glow, stage=1)


def place_crop_on_canvas(crop_rgba: np.ndarray, canvas_w: int, canvas_h: int,
                         crop_box: tuple[int, int, int, int],
                         thin_stroke_boost: float = 1.0) -> np.ndarray:
    """
    Place high-res face-kit crop onto the master canvas.
    - Exact 1:1 size: zero interpolation loss.
    - Upscaling (e.g. 1000x1000 -> 1564x1565 on 4K 3072x4096 canvas): uses crisp anime RGBA upscaler
      so eyes, lashes, brows, nose, and mouth stay razor-sharp at 4K!
    - Downscaling: premultiplied-alpha INTER_AREA.
    """
    x0, y0, x1, y1 = crop_box
    bw, bh = x1 - x0, y1 - y0
    ch, cw = crop_rgba.shape[:2]

    if (bw, bh) == (cw, ch):
        res_rgb = crop_rgba[:, :, :3].astype(np.float32)
        res_a = crop_rgba[:, :, 3:4].astype(np.float32) / 255.0
        eff_boost = 1.0 + (thin_stroke_boost - 1.0) * 0.35
    elif bw > cw or bh > ch:
        up = upscale_rgba_crisp_anime(crop_rgba, target_size=(bw, bh), preserve_glow=False)
        res_rgb = up[:, :, :3].astype(np.float32)
        res_a = up[:, :, 3:4].astype(np.float32) / 255.0
        eff_boost = 1.0 + (thin_stroke_boost - 1.0) * 0.42
    else:
        src_a = crop_rgba[:, :, 3:4].astype(np.float32) / 255.0
        premul_rgb = crop_rgba[:, :, :3].astype(np.float32) * src_a
        premul = np.concatenate([premul_rgb, src_a * 255.0], axis=2)
        resized = cv2.resize(premul, (bw, bh), interpolation=cv2.INTER_AREA)
        res_a = np.clip(resized[:, :, 3:4] / 255.0, 0.0, 1.0)
        res_rgb = np.where(res_a > 0.004, resized[:, :, :3] / np.maximum(res_a, 1e-4), 0.0)
        eff_boost = thin_stroke_boost

    if eff_boost != 1.0:
        res_a = np.clip(np.power(res_a, 1.0 / eff_boost), 0.0, 1.0)

    out_crop = np.dstack([
        np.clip(res_rgb, 0, 255).astype(np.uint8),
        np.clip(res_a[:, :, 0] * 255.0, 0, 255).astype(np.uint8),
    ])
    canvas = np.zeros((canvas_h, canvas_w, 4), dtype=np.uint8)
    canvas[y0:y1, x0:x1] = out_crop
    return canvas


def alpha_composite(dst_rgba: np.ndarray, src_rgba: np.ndarray) -> np.ndarray:
    sa = src_rgba[:, :, 3:4].astype(np.float32) / 255.0
    da = dst_rgba[:, :, 3:4].astype(np.float32) / 255.0
    out_a = sa + da * (1.0 - sa)
    out_rgb = (
        src_rgba[:, :, :3].astype(np.float32) * sa
        + dst_rgba[:, :, :3].astype(np.float32) * da * (1.0 - sa)
    ) / np.maximum(out_a, 1e-5)
    return np.dstack([
        np.clip(out_rgb, 0, 255).astype(np.uint8),
        np.clip(out_a[:, :, 0] * 255.0, 0, 255).astype(np.uint8),
    ])


def detect_skin_mask(rgb: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    """Universal anime & pale 2.5D porcelain skin classifier (works regardless of white/blue/dark collars)."""
    r = rgb[:, :, 0].astype(np.float32)
    g = rgb[:, :, 1].astype(np.float32)
    b = rgb[:, :, 2].astype(np.float32)
    return (
        (alpha > 0.25)
        & (r > 135.0)
        & (g > 105.0)
        & ((r - b) > 7.5)
        & (r >= g - 3.0)
        & (g >= b - 10.0)
    )


def paint_tapered_curve(alpha_f: np.ndarray, rgb_u8: np.ndarray,
                        pts: np.ndarray, half_widths: np.ndarray,
                        opacities: np.ndarray, color_rgb: np.ndarray,
                        aa_px: float = 0.85,
                        clip_mask: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """
    Analytical sub-pixel SDF renderer for crisp, tapered anime lineart strokes
    (used for extended eyelash wings, lower lash contour, extended neck walls,
    and ear outline continuations). Zero stair-stepping, needle-sharp tips!
    """
    if len(pts) < 2:
        return alpha_f, rgb_u8

    h, w = alpha_f.shape
    pts_f = np.asarray(pts, dtype=np.float32)
    hw_f = np.asarray(half_widths, dtype=np.float32)
    op_f = np.asarray(opacities, dtype=np.float32)
    col_f = np.asarray(color_rgb, dtype=np.float32).reshape(1, 1, 3)

    max_r = float(np.max(hw_f)) + aa_px + 2.0
    x0 = max(0, int(math.floor(float(np.min(pts_f[:, 0])) - max_r)))
    x1 = min(w, int(math.ceil(float(np.max(pts_f[:, 0])) + max_r)) + 1)
    y0 = max(0, int(math.floor(float(np.min(pts_f[:, 1])) - max_r)))
    y1 = min(h, int(math.ceil(float(np.max(pts_f[:, 1])) + max_r)) + 1)
    if x1 <= x0 or y1 <= y0:
        return alpha_f, rgb_u8

    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    cov = np.zeros((y1 - y0, x1 - x0), dtype=np.float32)

    for i in range(len(pts_f) - 1):
        ax, ay = float(pts_f[i, 0]), float(pts_f[i, 1])
        bx, by = float(pts_f[i + 1, 0]), float(pts_f[i + 1, 1])
        abx, aby = bx - ax, by - ay
        ab_len2 = abx * abx + aby * aby
        if ab_len2 < 1e-6:
            t = np.zeros_like(xx)
        else:
            t = np.clip(((xx - ax) * abx + (yy - ay) * aby) / ab_len2, 0.0, 1.0)
        px = ax + abx * t
        py = ay + aby * t
        dist = np.sqrt((xx - px) ** 2 + (yy - py) ** 2)
        r_loc = hw_f[i] * (1.0 - t) + hw_f[i + 1] * t
        op_loc = op_f[i] * (1.0 - t) + op_f[i + 1] * t
        seg_cov = np.clip((r_loc + aa_px * 0.5 - dist) / max(aa_px, 0.25), 0.0, 1.0) * op_loc
        cov = np.maximum(cov, seg_cov)

    if clip_mask is not None:
        cov = cov * clip_mask[y0:y1, x0:x1].astype(np.float32)

    if float(np.max(cov)) <= 1e-4:
        return alpha_f, rgb_u8

    dst_a = alpha_f[y0:y1, x0:x1]
    dst_rgb = rgb_u8[y0:y1, x0:x1].astype(np.float32)

    # Porter-Duff Over in straight alpha so new stroke blends seamlessly with existing art
    out_a = cov + dst_a * (1.0 - cov)
    out_rgb = np.where(
        out_a[:, :, None] > 1e-4,
        (col_f * cov[:, :, None] + dst_rgb * (dst_a * (1.0 - cov))[:, :, None]) / np.maximum(out_a[:, :, None], 1e-4),
        dst_rgb,
    )
    alpha_out = alpha_f.copy()
    rgb_out = rgb_u8.copy()
    alpha_out[y0:y1, x0:x1] = np.clip(out_a, 0.0, 1.0)
    rgb_out[y0:y1, x0:x1] = np.clip(out_rgb, 0, 255).astype(np.uint8)
    return alpha_out, rgb_out


# ---------------------------------------------------------------------------
# 4. Face Kit & Landmark Extraction on High-Res Face Crop
# ---------------------------------------------------------------------------

def extract_face_kit(face_crop: np.ndarray, face_blank: np.ndarray,
                     face_irises: np.ndarray, face_mouth_open: np.ndarray,
                     bald_crop: np.ndarray, bald_crop_alpha: np.ndarray):
    H, W = face_crop.shape[:2]

    stable_mask = np.zeros((H, W), dtype=np.uint8)
    stable_mask[int(H * 0.72):, :] = 1
    stable_mask[:int(H * 0.20), :] = 1

    face_blank, shift_blank = align_to_reference(face_blank, face_crop, stable_mask)
    face_irises, shift_irises = align_to_reference(face_irises, face_crop, stable_mask)
    face_mouth_open, shift_mouth = align_to_reference(face_mouth_open, face_crop, stable_mask)

    # Sub-pixel align bald_crop (and its alpha!) tightly to face_crop in the eye/face zone
    # so we can cleanly recover outer eyelash wings & eyelid creases occluded by side-hair!
    bald_align_mask = np.zeros((H, W), dtype=np.uint8)
    bald_align_mask[int(H * 0.36):int(H * 0.68), int(W * 0.28):int(W * 0.72)] = 1
    bald_crop, shift_bald_fc = align_to_reference(bald_crop, face_crop, bald_align_mask, max_shift=16.0)
    if abs(shift_bald_fc[0]) > 1e-3 or abs(shift_bald_fc[1]) > 1e-3:
        m_warp = np.array([[1.0, 0.0, shift_bald_fc[0]], [0.0, 1.0, shift_bald_fc[1]]], dtype=np.float32)
        bald_crop_alpha = cv2.warpAffine(
            bald_crop_alpha.astype(np.float32), m_warp, (W, H),
            flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
            borderMode=cv2.BORDER_REPLICATE,
        )
    print(f"  Face crop alignments: blank={shift_blank}, irises={shift_irises}, mouth={shift_mouth}, bald={shift_bald_fc}")

    diff_orig_blank = color_diff_lab(face_crop, face_blank)
    diff_iris_blank = color_diff_lab(face_irises, face_blank)
    diff_orig_iris = color_diff_lab(face_crop, face_irises)

    # Safe interior of bald head (strictly excludes cheek/ear outer silhouette outlines!)
    bald_face_interior_full = cv2.erode((bald_crop_alpha > 0.85).astype(np.uint8), np.ones((19, 19), np.uint8)) > 0

    # Estimate canonical skin color/luminance from central cheek zone of face_blank
    fb_lum_all = cv2.cvtColor(face_blank, cv2.COLOR_RGB2GRAY).astype(np.float32)
    cheek_sample = face_blank[int(H * 0.50):int(H * 0.62), int(W * 0.42):int(W * 0.58)]
    skin_rgb_est = np.median(cheek_sample.reshape(-1, 3), axis=0).astype(np.float32)
    skin_lum_est = float(0.299 * skin_rgb_est[0] + 0.587 * skin_rgb_est[1] + 0.114 * skin_rgb_est[2])

    bald_cheek = bald_crop[int(H * 0.50):int(H * 0.62), int(W * 0.42):int(W * 0.58)]
    bald_skin_rgb = np.median(bald_cheek.reshape(-1, 3), axis=0).astype(np.float32)
    bald_skin_lum = float(0.299 * bald_skin_rgb[0] + 0.587 * bald_skin_rgb[1] + 0.114 * bald_skin_rgb[2])

    # Auto-locate vertical eye band using diff_iris_blank in central face X=[0.26..0.74]
    central_iris_energy = np.mean(diff_iris_blank[:, int(W * 0.26):int(W * 0.74)] > 14.0, axis=1)
    search_y0, search_y1 = int(H * 0.28), int(H * 0.68)
    eye_peak_y = search_y0 + int(np.argmax(central_iris_energy[search_y0:search_y1]))
    eye_roi_y0 = max(0, eye_peak_y - int(H * 0.12))
    eye_roi_y1 = min(H, eye_peak_y + int(H * 0.12))

    eye_layers = {}
    eye_landmarks = {}

    for side, x_range in [("L", (int(W * 0.24), int(W * 0.49))),
                          ("R", (int(W * 0.51), int(W * 0.76)))]:
        y0, y1 = eye_roi_y0, eye_roi_y1
        x0, x1 = x_range
        outer_sign = -1.0 if side == "L" else 1.0  # -1 points left (outer L), +1 points right (outer R)

        roi_iris_img = face_irises[y0:y1, x0:x1]
        roi_orig_img = face_crop[y0:y1, x0:x1]
        roi_blank_img = face_blank[y0:y1, x0:x1]
        roi_bald_img = bald_crop[y0:y1, x0:x1]
        roi_bald_int = bald_face_interior_full[y0:y1, x0:x1]
        roi_d_ib = diff_iris_blank[y0:y1, x0:x1]
        roi_d_oi = diff_orig_iris[y0:y1, x0:x1]

        hsv_i = cv2.cvtColor(roi_iris_img, cv2.COLOR_RGB2HSV).astype(np.float32)
        sat = hsv_i[:, :, 1]
        val = hsv_i[:, :, 2]

        lum_o = cv2.cvtColor(roi_orig_img, cv2.COLOR_RGB2GRAY).astype(np.float32)
        lum_i = cv2.cvtColor(roi_iris_img, cv2.COLOR_RGB2GRAY).astype(np.float32)
        lum_b = cv2.cvtColor(roi_blank_img, cv2.COLOR_RGB2GRAY).astype(np.float32)
        lum_bald_eye = cv2.cvtColor(roi_bald_img, cv2.COLOR_RGB2GRAY).astype(np.float32)

        # Hair exclusion mask: pixels covered by bangs/side-hair in face_blank are dark (not skin!)
        is_hair_blank = (lum_b < skin_lum_est - 28.0).astype(np.uint8)
        hair_excl = cv2.dilate(is_hair_blank, np.ones((5, 5), np.uint8), iterations=1) > 0
        not_hair = ~hair_excl

        # Hair-free eye composite: native face_crop on skin, unoccluded bald_crop wherever side-hair hid outer wing!
        use_bald_wing = hair_excl & roi_bald_int
        roi_eye_clean = np.where(use_bald_wing[:, :, None], roi_bald_img, roi_orig_img)
        roi_bg_clean = np.where(use_bald_wing[:, :, None], np.clip(bald_skin_rgb, 0, 255).astype(np.uint8)[None, None, :], roi_blank_img)
        lum_clean = np.where(use_bald_wing, lum_bald_eye, lum_o)
        lum_bg_clean = np.where(use_bald_wing, bald_skin_lum, lum_b)
        d_clean_iris = color_diff_lab(roi_eye_clean, roi_iris_img)
        eye_valid_area = not_hair | use_bald_wing

        # ------------------------------------------------------------------
        # 1. Convex-Hull Hole-Free Full Iris (fixes highlight-bite notch!)
        # ------------------------------------------------------------------
        iris_cand = ((roi_d_ib > 12.0) & not_hair & ((sat > 36.0) | (val < 172.0))).astype(np.uint8)
        iris_cand[:int((y1 - y0) * 0.14), :] = 0
        iris_cand[int((y1 - y0) * 0.88):, :] = 0
        iris_cand = cv2.morphologyEx(iris_cand, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        iris_cand = cv2.morphologyEx(iris_cand, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
        iris_core = fill_holes(largest_component(iris_cand))
        # Convex hull cleanly restores any bright rim highlight that sat on the iris boundary!
        iris_hull = convex_hull_mask(iris_core)

        ys, xs = np.where(iris_hull > 0)
        if len(xs) > 20:
            cx_local = float(np.mean(xs))
            cy_local = float(np.mean(ys))
            rx = float(np.percentile(xs, 97) - np.percentile(xs, 3)) * 0.51
            ry = float(np.percentile(ys, 97) - np.percentile(ys, 3)) * 0.51
            r_iris = max(18.0, (rx + ry) * 0.5)
        else:
            cx_local = (x1 - x0) * 0.5
            cy_local = (y1 - y0) * 0.50
            rx = ry = r_iris = 38.0

        cx_full = x0 + cx_local
        cy_full = y0 + cy_local

        yy, xx = np.mgrid[0:(y1 - y0), 0:(x1 - x0)]
        dist_c = np.sqrt(((xx - cx_local) / max(rx, 1.0)) ** 2 + ((yy - cy_local) / max(ry, 1.0)) ** 2)

        # Combine convex-hull distance field with tight elliptical soft edge (zero rim bite!)
        hull_dist_in = cv2.distanceTransform(iris_hull, cv2.DIST_L2, 3)
        iris_alpha = np.clip(hull_dist_in / 2.2, 0.0, 1.0)
        iris_ell_soft = np.clip((1.03 - dist_c) / 0.09, 0.0, 1.0)
        iris_alpha = np.maximum(iris_alpha, np.clip((0.97 - dist_c) / 0.08, 0.0, 1.0))
        iris_alpha = np.minimum(iris_alpha, np.clip((1.08 - dist_c) / 0.10, 0.0, 1.0))
        iris_alpha = np.minimum(iris_alpha, np.maximum(iris_ell_soft, smooth_mask(iris_hull.astype(np.float32), 3)))

        # ------------------------------------------------------------------
        # 2. Crisp Specular Eye Highlights + Clean Inpainted Iris Behind Them
        # ------------------------------------------------------------------
        hl_cand = (
            (iris_hull > 0)
            & (dist_c < 0.99)
            & (
                ((val > 224.0) & (sat < 72.0))
                | ((val > 240.0) & (sat < 105.0) & (yy < cy_local + ry * 0.35))
            )
        ).astype(np.uint8)
        num_hl, lbl_hl, st_hl, _ = cv2.connectedComponentsWithStats(hl_cand, connectivity=8)
        hl_clean = np.zeros_like(hl_cand)
        max_hl_area = int(math.pi * r_iris * r_iris * 0.22)
        for idx in range(1, num_hl):
            area = st_hl[idx, cv2.CC_STAT_AREA]
            if 6 <= area <= max_hl_area:
                hl_clean[lbl_hl == idx] = 1

        hl_dt = cv2.distanceTransform(hl_clean, cv2.DIST_L2, 3)
        hl_alpha = np.clip(hl_dt / 1.4, 0.0, 1.0)
        hl_edge = smooth_mask(hl_clean.astype(np.float32), 3)
        hl_alpha = np.clip(np.maximum(hl_alpha, hl_edge * 0.85), 0.0, 1.0)

        iris_rgb = roi_iris_img.copy()
        rim_notch = (iris_hull > 0) & (iris_core == 0)
        inpaint_zone = cv2.dilate((hl_clean | rim_notch.astype(np.uint8)), np.ones((5, 5), np.uint8), iterations=1)
        inpaint_zone = inpaint_zone & iris_hull
        if np.sum(inpaint_zone) > 4:
            clean_iris_px = (iris_core > 0) & (inpaint_zone == 0)
            if np.any(clean_iris_px):
                iris_work = iris_rgb.copy()
                ext_mask = (iris_hull == 0).astype(np.uint8)
                med_top_iris = np.median(
                    iris_rgb[clean_iris_px & (yy < cy_local)], axis=0
                ) if np.any(clean_iris_px & (yy < cy_local)) else np.median(iris_rgb[clean_iris_px], axis=0)
                iris_work[ext_mask > 0] = np.clip(med_top_iris, 0, 255).astype(np.uint8)
                inpainted = cv2.inpaint(iris_work, inpaint_zone * 255, 7, cv2.INPAINT_TELEA)
                iris_rgb = np.where((inpaint_zone > 0)[:, :, None], inpainted, iris_rgb)

        iris_full = np.zeros((H, W, 4), dtype=np.uint8)
        iris_full[y0:y1, x0:x1, :3] = iris_rgb
        iris_full[y0:y1, x0:x1, 3] = np.clip(iris_alpha * 255, 0, 255).astype(np.uint8)

        hl_rgb = np.clip(roi_iris_img.astype(np.float32) * 1.08 + 8.0, 0, 255).astype(np.uint8)
        hl_full = np.zeros((H, W, 4), dtype=np.uint8)
        hl_full[y0:y1, x0:x1, :3] = hl_rgb
        hl_full[y0:y1, x0:x1, 3] = np.clip(hl_alpha * 255, 0, 255).astype(np.uint8)

        # ------------------------------------------------------------------
        # 3. Clean Upper Eyelash & Crease + Pro Live2D Tapered Wing Extensions
        #    (Unoccluded outer wings from bald_head, ZERO iris bite, ZERO hair!)
        # ------------------------------------------------------------------
        dark_delta_b = lum_bg_clean - lum_clean
        dark_delta_i = lum_i - lum_clean

        iris_mean_rgb = np.median(roi_iris_img[iris_core > 0], axis=0) if np.any(iris_core > 0) else np.array([80, 120, 180])
        iris_is_cool = (iris_mean_rgb[2] - iris_mean_rgb[0]) > 15.0

        roi_cl_r = roi_eye_clean[:, :, 0].astype(np.float32)
        roi_cl_b = roi_eye_clean[:, :, 2].astype(np.float32)

        # Allow lower reach on the outer corner so the downward-pointing outer wing tip is 100% preserved!
        signed_dx = (xx - cx_local) * outer_sign  # positive on outer eye corner, negative on inner corner
        outer_reach_y = np.where(signed_dx > rx * 0.70, cy_local + ry * 0.48, cy_local + ry * 0.16)
        upper_band = (
            (yy >= cy_local - ry * 1.58)
            & (yy <= outer_reach_y)
            & (np.abs(xx - cx_local) <= rx * 2.55)
            & eye_valid_area
        )

        # Over/near top of iris: detect warm/dark lash cleanly WITHOUT carving a bite where iris top rim is also dark!
        inside_iris = iris_hull > 0
        near_iris = cv2.dilate(iris_hull, np.ones((5, 5), np.uint8), iterations=1) > 0
        warm_lash_hue = (~iris_is_cool) | ((roi_cl_b - roi_cl_r) < 6.0)
        valid_over_iris = (
            near_iris
            & warm_lash_hue
            & (lum_clean < 138.0)
            & (yy <= cy_local - ry * 0.28)
            & (
                ((d_clean_iris > 11.0) & (dark_delta_i > 5.0))
                | ((yy <= cy_local - ry * 0.44) & (lum_clean < 110.0))
            )
        )
        outside_iris_lash = (
            (~near_iris)
            & (dark_delta_b > 20.0)
            & (lum_clean < min(skin_lum_est - 28.0, 195.0))
            & warm_lash_hue
            & ((d_clean_iris > 10.0) | use_bald_wing)
        )
        crease_mask = (
            (~near_iris)
            & (yy >= cy_local - ry * 1.52)
            & (yy <= cy_local - ry * 0.56)
            & (np.abs(xx - cx_local) <= rx * 2.15)
            & (dark_delta_b > 15.0)
            & (lum_clean < skin_lum_est - 16.0)
            & ((d_clean_iris > 8.0) | use_bald_wing)
        )

        ul_valid = upper_band & (valid_over_iris | outside_iris_lash | crease_mask)
        ul_strength = np.where(
            near_iris,
            np.clip((142.0 - lum_clean) / 56.0, 0.0, 1.0) * np.clip((12.0 - (roi_cl_b - roi_cl_r)) / 14.0, 0.0, 1.0),
            np.clip((dark_delta_b - 14.0) / 38.0, 0.0, 1.0),
        )
        ul_score = np.where(ul_valid, ul_strength, 0.0)

        # Keep main lash arch + delicate eyelid crease strictly near the eye
        ul_bin = (ul_score > 0.16).astype(np.uint8)
        num_ul, lbl_ul, st_ul, cen_ul = cv2.connectedComponentsWithStats(ul_bin, connectivity=8)
        ul_keep = np.zeros_like(ul_bin)
        main_arch_mask = np.zeros_like(ul_bin)
        if num_ul > 1:
            main_idx = 1 + int(np.argmax(st_ul[1:, cv2.CC_STAT_AREA]))
            ul_keep[lbl_ul == main_idx] = 1
            main_arch_mask[lbl_ul == main_idx] = 1
            for idx in range(1, num_ul):
                if idx == main_idx:
                    continue
                area = st_ul[idx, cv2.CC_STAT_AREA]
                cx_c, cy_c = cen_ul[idx]
                if area >= 14 and abs(cx_c - cx_local) <= rx * 1.95 and cy_c <= cy_local - ry * 0.35:
                    ul_keep[lbl_ul == idx] = 1
        ul_a_raw = ul_score * cv2.dilate(ul_keep, np.ones((5, 5), np.uint8)).astype(np.float32)
        ul_a_closed = cv2.morphologyEx(ul_a_raw, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
        ul_a_raw = np.maximum(ul_a_raw, ul_a_closed * 0.78)
        ul_bg_for_unmix = np.where(inside_iris[:, :, None], roi_iris_img, roi_bg_clean)
        ul_rgb = unmix_lineart_from_bg(roi_eye_clean, ul_bg_for_unmix, ul_a_raw)
        ul_a = np.clip(np.power(np.clip(ul_a_raw, 0.0, 1.0), 0.80), 0.0, 1.0)

        # Sample canonical rich warm-dark lash ink colors from the main upper lash arch
        arch_core = (main_arch_mask > 0) & (ul_a > 0.50)
        if np.any(arch_core):
            arch_px = ul_rgb[arch_core].astype(np.float32)
            arch_lum = 0.299 * arch_px[:, 0] + 0.587 * arch_px[:, 1] + 0.114 * arch_px[:, 2]
            dark_arch = arch_px[arch_lum <= np.percentile(arch_lum, 30)]
            lash_ink_rgb = np.median(dark_arch, axis=0).astype(np.float32) if len(dark_arch) > 0 else np.median(arch_px, axis=0).astype(np.float32)
            # Warm wing mid-dark ink matches the authentic chocolate-brown outer/inner lash tips!
            mid_arch = arch_px[(arch_lum >= np.percentile(arch_lum, 35)) & (arch_lum <= np.percentile(arch_lum, 68))]
            wing_ink_rgb = np.median(mid_arch, axis=0).astype(np.float32) if len(mid_arch) > 0 else lash_ink_rgb
        else:
            lash_ink_rgb = np.array([54.0, 34.0, 32.0], dtype=np.float32)
            wing_ink_rgb = np.array([86.0, 48.0, 46.0], dtype=np.float32)

        # ------------------------------------------------------------------
        # 4. Tight, True Almond Sclera (Strictly Tucked Behind Upper Lash!)
        # ------------------------------------------------------------------
        arch_ys, arch_xs = np.where((main_arch_mask > 0) & (ul_a > 0.40))
        if len(arch_xs) > 20:
            eye_left_x = float(np.percentile(arch_xs, 4))
            eye_right_x = float(np.percentile(arch_xs, 96))
            mid_arch = (arch_xs >= cx_local - rx * 0.75) & (arch_xs <= cx_local + rx * 0.75)
            if np.any(mid_arch):
                ul_underside_y = float(np.percentile(arch_ys[mid_arch], 88))
                eye_top_y = float(np.percentile(arch_ys[mid_arch], 55))
            else:
                ul_underside_y = float(np.percentile(arch_ys, 75))
                eye_top_y = float(np.percentile(arch_ys, 50))
        else:
            eye_left_x = cx_local - rx * 1.55
            eye_right_x = cx_local + rx * 1.55
            ul_underside_y = cy_local - ry * 0.65
            eye_top_y = cy_local - ry * 0.80

        # Check white sclera pixels directly in face_irises to anchor exact width & bottom
        white_sc = (
            (lum_i > 226.0) & (sat < 22.0) & (roi_d_ib > 5.0)
            & not_hair & (np.abs(yy - cy_local) <= ry * 1.05) & (np.abs(xx - cx_local) <= rx * 2.0)
        ).astype(np.uint8)
        sc_union = largest_component((white_sc | iris_hull).astype(np.uint8))
        sc_ys, sc_xs = np.where(sc_union > 0)
        if len(sc_xs) > 40:
            ws_x0 = float(np.percentile(sc_xs, 2))
            ws_x1 = float(np.percentile(sc_xs, 98))
            sc_cx = 0.5 * (ws_x0 + ws_x1)
            sc_half_w = max((ws_x1 - ws_x0) * 0.49, rx * 1.26)
            eye_bot_y = min(float(np.percentile(sc_ys, 98)), cy_local + ry * 0.96)
        else:
            sc_cx = (eye_left_x + eye_right_x) * 0.5
            sc_half_w = max((eye_right_x - eye_left_x) * 0.42, rx * 1.30)
            eye_bot_y = cy_local + ry * 0.94

        # Tuck sclera top edge 3px BEHIND the opaque upper lash underside (ZERO white crescent gap!)
        sc_top_y = max(ul_underside_y - 3.5, cy_local - ry * 0.96)
        sc_bot_y = eye_bot_y + 0.5
        sc_cy = (sc_top_y + sc_bot_y) * 0.5
        sc_half_h = max((sc_bot_y - sc_top_y) * 0.50, ry * 0.52)

        nx = (xx - sc_cx) / max(sc_half_w, 1.0)
        arch_top = np.power(np.clip(1.0 - nx * nx, 0.0, 1.0), 0.60)
        arch_bot = np.power(np.clip(1.0 - nx * nx, 0.0, 1.0), 0.72)
        top_edge = sc_cy - sc_half_h * (0.94 * arch_top)
        bot_edge = sc_cy + sc_half_h * (0.96 * arch_bot)
        d_top = (yy - top_edge) / 2.2
        d_bot = (bot_edge - yy) / 2.2
        d_x = (1.0 - np.abs(nx)) * (sc_half_w / 2.5)
        sclera_a = smooth_mask(np.clip(np.minimum(np.minimum(d_top, d_bot), d_x), 0.0, 1.0), 3)

        shadow_t = np.clip((yy - top_edge) / max(sc_half_h * 0.55, 6.0), 0.0, 1.0)
        top_col = np.array([220.0, 218.0, 228.0], dtype=np.float32)
        base_col = np.array([253.0, 251.0, 253.0], dtype=np.float32)
        sclera_rgb = top_col[None, None, :] * (1.0 - shadow_t[:, :, None]) + base_col[None, None, :] * shadow_t[:, :, None]

        # ------------------------------------------------------------------
        # 4B. Seamless Pro Live2D Upper Eyelash Arch & Wing Extensions
        #     Traces REAL arch underside & wing tips so extensions merge as ONE hand-drawn stroke!
        # ------------------------------------------------------------------
        # 1) Smoothly bridge any subtle underside pinch inside the real upper lash arch over the iris
        #    Strictly exclude the eyelid crease above (yy >= cy_local - ry * 1.14) and NEVER fill empty skin above the lash!
        arch_solid = (main_arch_mask > 0) & (ul_a > 0.35) & (yy >= cy_local - ry * 1.14)
        col_x_min = max(0, int(cx_local - rx * 1.05))
        col_x_max = min(x1 - x0 - 1, int(cx_local + rx * 1.05))
        col_xs_fit, col_ybot_fit = [], []
        for cx_i in range(col_x_min, col_x_max + 1):
            ys_col = np.where(arch_solid[:, cx_i])[0]
            if len(ys_col) >= 3:
                col_xs_fit.append(float(cx_i))
                col_ybot_fit.append(float(np.max(ys_col)))
        if len(col_xs_fit) >= 12:
            p_bot = np.polyfit(np.array(col_xs_fit, dtype=np.float32), np.array(col_ybot_fit, dtype=np.float32), 2)
            roi_h_loc = ul_a.shape[0]
            for cx_i in range(col_x_min, col_x_max + 1):
                ys_col = np.where(arch_solid[:, cx_i])[0]
                if len(ys_col) < 2:
                    continue
                cur_ybot = float(np.max(ys_col))
                yb_fit = float(np.polyval(p_bot, cx_i))
                # Only fill downward if real underside dipped up (notch/bite) above smooth quadratic arch!
                if yb_fit > cur_ybot + 0.5:
                    y_start = max(0, int(math.floor(cur_ybot - 3.0)))
                    y_end = min(roi_h_loc, int(math.ceil(yb_fit + 1.5)))
                    if y_end > y_start:
                        ys_v = np.arange(y_start, y_end, dtype=np.float32)
                        fill_a = np.clip((yb_fit - ys_v + 0.8) / 1.8, 0.0, 1.0) * 0.94
                        need = fill_a > ul_a[y_start:y_end, cx_i]
                        if np.any(need):
                            old_a = ul_a[y_start:y_end, cx_i]
                            new_a = np.where(need, fill_a, old_a)
                            w_new = np.clip((new_a - old_a) / np.maximum(new_a, 1e-4), 0.0, 1.0)
                            ul_a[y_start:y_end, cx_i] = new_a
                            ul_rgb[y_start:y_end, cx_i] = np.clip(
                                ul_rgb[y_start:y_end, cx_i].astype(np.float32) * (1.0 - w_new[:, None])
                                + lash_ink_rgb[None, :] * w_new[:, None],
                                0, 255
                            ).astype(np.uint8)

        # 2) Seamless Outer Wing Extension (+8px sharp wing tip + +7px lower-outer corner taper)
        #    Anchored directly to the REAL outer-most & bottom-most outer wing pixels in warm wing_ink_rgb!
        out_wing_mask = arch_solid & ((xx - cx_local) * outer_sign > rx * 0.90)
        if np.any(out_wing_mask):
            ow_ys, ow_xs = np.where(out_wing_mask)
            # Sample exact warm dark-brown color right from the real outer wing!
            ow_px = ul_rgb[out_wing_mask].astype(np.float32)
            ow_col = np.median(ow_px, axis=0).astype(np.float32) if len(ow_px) > 5 else wing_ink_rgb

            # Extreme outer wing point -> extend smoothly +8px outward along wing's subtle upward flick!
            ext_idx = int(np.argmin(ow_xs)) if outer_sign < 0 else int(np.argmax(ow_xs))
            ow_tip_x, ow_tip_y = float(ow_xs[ext_idx]), float(ow_ys[ext_idx])
            t_w = np.linspace(0.0, 1.0, 14, dtype=np.float32)
            wx0, wy0 = ow_tip_x - outer_sign * 4.5, ow_tip_y + 0.6
            wx1, wy1 = ow_tip_x + outer_sign * 8.0, ow_tip_y - 0.8
            w_pts = np.column_stack([wx0 + (wx1 - wx0) * t_w, wy0 + (wy1 - wy0) * t_w])
            w_hw = 1.65 * np.power(1.0 - t_w, 1.15) + 0.25
            w_op = 0.92 * np.clip(1.12 - t_w * 0.38, 0.0, 1.0)
            ul_a, ul_rgb = paint_tapered_curve(ul_a, ul_rgb, w_pts, w_hw, w_op, ow_col, aa_px=0.90)

            # Bottom-most point of the outer wing triangle -> extend +7px smoothly downward-inward hugging outer sclera corner!
            bot_idx = int(np.argmax(ow_ys))
            ow_bot_x, ow_bot_y = float(ow_xs[bot_idx]), float(ow_ys[bot_idx])
            t_b = np.linspace(0.0, 1.0, 12, dtype=np.float32)
            bx0, by0 = ow_bot_x, ow_bot_y - 3.5
            bx1, by1 = ow_bot_x - outer_sign * 5.0, ow_bot_y + 6.5
            b_pts = np.column_stack([
                bx0 + (bx1 - bx0) * (t_b ** 1.15),
                by0 + (by1 - by0) * t_b,
            ])
            b_hw = 1.60 * np.power(1.0 - t_b, 1.15) + 0.25
            b_op = 0.88 * np.clip(1.10 - t_b * 0.42, 0.0, 1.0)
            ul_a, ul_rgb = paint_tapered_curve(ul_a, ul_rgb, b_pts, b_hw, b_op, ow_col, aa_px=0.90)

        # 3) Seamless Inner Corner Extension (+8px continuing directly from the REAL inner lash tip!)
        in_sign = -outer_sign
        in_wing_mask = arch_solid & ((xx - cx_local) * in_sign > rx * 0.70)
        if np.any(in_wing_mask):
            iw_ys, iw_xs = np.where(in_wing_mask)
            iw_px = ul_rgb[in_wing_mask].astype(np.float32)
            iw_col = np.median(iw_px, axis=0).astype(np.float32) if len(iw_px) > 5 else wing_ink_rgb
            # Find real inner-most tip (largest x for L eye, smallest x for R eye) and its local downward tangent
            in_extreme_x = float(np.max(iw_xs)) if in_sign > 0 else float(np.min(iw_xs))
            near_in_tip = np.abs(iw_xs - in_extreme_x) <= 6.0
            in_tip_x = in_extreme_x - in_sign * 1.5
            in_tip_y = float(np.percentile(iw_ys[near_in_tip], 65)) if np.any(near_in_tip) else float(np.mean(iw_ys))
            # Measure anchor ~10px back along the real inner arch so curve joins with exact C1 tangent!
            back_band = (np.abs(iw_xs - (in_extreme_x - in_sign * 10.0)) <= 4.0)
            if np.any(back_band):
                in_back_x = float(np.mean(iw_xs[back_band]))
                in_back_y = float(np.percentile(iw_ys[back_band], 60))
            else:
                in_back_x = in_tip_x - in_sign * 9.0
                in_back_y = in_tip_y - 6.0
            # Quadratic Bezier continuing smoothly from back -> real tip -> extended inner corner hug
            p0 = np.array([in_back_x, in_back_y], dtype=np.float32)
            p1 = np.array([in_tip_x + in_sign * 3.0, in_tip_y + 2.5], dtype=np.float32)
            p2 = np.array([in_tip_x + in_sign * 6.5, in_tip_y + 9.0], dtype=np.float32)
            t_in = np.linspace(0.22, 1.0, 16, dtype=np.float32)
            in_pts = ((1.0 - t_in)[:, None] ** 2) * p0 + 2.0 * ((1.0 - t_in) * t_in)[:, None] * p1 + (t_in[:, None] ** 2) * p2
            t_u = (t_in - 0.22) / 0.78
            in_hw = 1.90 * np.power(1.0 - t_u, 1.15) + 0.25
            in_op = 0.90 * np.clip(1.12 - t_u * 0.42, 0.0, 1.0)
            ul_a, ul_rgb = paint_tapered_curve(ul_a, ul_rgb, in_pts, in_hw, in_op, iw_col, aa_px=0.90)

        # ------------------------------------------------------------------
        # 5. Clean & Reinforced Lower Eyelash (Warm-Matched Unbroken Contour + Crisp Accents!)
        # ------------------------------------------------------------------
        iris_excl = cv2.dilate(iris_hull, np.ones((5, 5), np.uint8), iterations=1) > 0
        lower_band = (
            (yy >= cy_local + ry * 0.42)
            & (yy <= cy_local + ry * 1.32)
            & (np.abs(xx - cx_local) <= rx * 1.85)
            & (~iris_excl)
            & eye_valid_area
        )
        not_cool_cyan = (~iris_is_cool) | ((roi_cl_b - roi_cl_r) < 10.0)
        ll_score = np.where(
            lower_band & not_cool_cyan & ((d_clean_iris > 10.0) | use_bald_wing) & (dark_delta_b > 20.0) & (lum_clean < skin_lum_est - 22.0),
            np.clip((dark_delta_b - 18.0) / 36.0, 0.0, 1.0),
            0.0
        )
        ll_bin = (ll_score > 0.16).astype(np.uint8)
        num_ll, lbl_ll, st_ll, _ = cv2.connectedComponentsWithStats(ll_bin, connectivity=8)
        ll_keep = np.zeros_like(ll_bin)
        for idx in range(1, num_ll):
            if st_ll[idx, cv2.CC_STAT_AREA] >= 5:
                ll_keep[lbl_ll == idx] = 1
        ll_a = np.clip(ll_score * cv2.dilate(ll_keep, np.ones((3, 3), np.uint8)).astype(np.float32), 0.0, 1.0)
        ll_a = np.clip(np.power(ll_a, 0.85), 0.0, 1.0)
        ll_rgb = unmix_lineart_from_bg(roi_eye_clean, roi_bg_clean, ll_a, fallback_rgb=wing_ink_rgb)
        # Prevent bright peach/skin-colored blobs in lower lash: lower lashes are always dark/warm ink!
        ll_lum = 0.299 * ll_rgb[:, :, 0].astype(np.float32) + 0.587 * ll_rgb[:, :, 1].astype(np.float32) + 0.114 * ll_rgb[:, :, 2].astype(np.float32)
        wing_lum = float(0.299 * wing_ink_rgb[0] + 0.587 * wing_ink_rgb[1] + 0.114 * wing_ink_rgb[2])
        pale_w = np.clip((ll_lum - (wing_lum + 22.0)) / 42.0, 0.0, 1.0)[:, :, None]
        ll_rgb = np.clip(ll_rgb.astype(np.float32) * (1.0 - pale_w) + wing_ink_rgb[None, None, :] * pale_w, 0, 255).astype(np.uint8)

        # Reinforce delicate warm-brown tapered lower-eyelid contour hugging bot_edge cleanly
        # passing smoothly along the outer lower-lash arc & tapering gently across the bottom rim!
        n_lo = 36
        u_lo = np.linspace(1.06, -0.82, n_lo)  # +1 = outer corner, -1 = inner corner
        lo_x = sc_cx + outer_sign * u_lo * sc_half_w
        lo_arch = np.power(np.clip(1.0 - np.clip(u_lo, -1.0, 1.0) ** 2, 0.0, 1.0), 0.72)
        lo_y = sc_cy + sc_half_h * (0.98 * lo_arch) + 1.8 - np.clip((u_lo - 0.86) * 10.0, 0.0, 4.5)
        outer_t = np.clip((u_lo + 0.82) / 1.88, 0.0, 1.0)
        tip_taper = np.clip((1.10 - u_lo) / 0.18, 0.0, 1.0) * np.clip((u_lo + 0.82) / 0.35, 0.0, 1.0)
        lo_hw = (0.70 + 1.05 * (outer_t ** 1.65)) * tip_taper + 0.25
        lo_op = (0.50 + 0.38 * (outer_t ** 1.35)) * tip_taper
        ll_a, ll_rgb = paint_tapered_curve(
            ll_a, ll_rgb,
            np.column_stack([lo_x, lo_y]),
            lo_hw, lo_op, wing_ink_rgb, aa_px=0.95,
        )

        sclera_full = np.zeros((H, W, 4), dtype=np.uint8)
        sclera_full[y0:y1, x0:x1, :3] = np.clip(sclera_rgb, 0, 255).astype(np.uint8)
        sclera_full[y0:y1, x0:x1, 3] = np.clip(sclera_a * 255, 0, 255).astype(np.uint8)

        ul_full = np.zeros((H, W, 4), dtype=np.uint8)
        ul_full[y0:y1, x0:x1, :3] = ul_rgb
        ul_full[y0:y1, x0:x1, 3] = np.clip(ul_a * 255, 0, 255).astype(np.uint8)

        ll_full = np.zeros((H, W, 4), dtype=np.uint8)
        ll_full[y0:y1, x0:x1, :3] = ll_rgb
        ll_full[y0:y1, x0:x1, 3] = np.clip(ll_a * 255, 0, 255).astype(np.uint8)

        # ------------------------------------------------------------------
        # 6. Crisp Skin-Unmixed Eyebrow from Unoccluded Bald Forehead
        #    (Spans high anime forehead up to 4.6*ry above iris, strictly above eyelid crease!)
        # ------------------------------------------------------------------
        by0 = max(0, int(cy_full - ry * 4.65))
        by1 = max(by0 + 18, int(y0 + eye_top_y - ry * 0.95))
        bx0 = max(0, int(cx_full - rx * 2.40))
        bx1 = min(W, int(cx_full + rx * 2.40))
        roi_bald_b = bald_crop[by0:by1, bx0:bx1]
        # Strictly stay inside bald forehead skin (exclude head outline & chroma background!)
        bald_interior = cv2.erode((bald_crop_alpha[by0:by1, bx0:bx1] > 0.85).astype(np.uint8), np.ones((15, 15), np.uint8)) > 0
        skin_b = np.median(roi_bald_b[bald_interior], axis=0).astype(np.float32) if np.any(bald_interior) else skin_rgb_est
        lum_bald = cv2.cvtColor(roi_bald_b, cv2.COLOR_RGB2GRAY).astype(np.float32)
        skin_lum_b = float(0.299 * skin_b[0] + 0.587 * skin_b[1] + 0.114 * skin_b[2])

        brow_drop = np.where(bald_interior, skin_lum_b - lum_bald, 0.0)
        brow_raw = np.clip((brow_drop - 18.0) / 88.0, 0.0, 1.0)
        b_bin = (brow_raw > 0.14).astype(np.uint8)
        b_keep = largest_component(b_bin)
        brow_a_phys = brow_raw * cv2.dilate(b_keep, np.ones((5, 5), np.uint8)).astype(np.float32)
        brow_rgb = unmix_lineart_from_bg(roi_bald_b, skin_b, brow_a_phys)
        # Preserve crisp dark eyebrow stroke visibility over bangs at 1x canvas scale
        brow_a = np.clip(np.power(np.clip(brow_a_phys, 0.0, 1.0), 0.72), 0.0, 1.0)

        b_ys, b_xs = np.where(brow_a > 0.25)
        brow_cx = bx0 + (float(np.mean(b_xs)) if len(b_xs) > 0 else (bx1 - bx0) * 0.5)
        brow_cy = by0 + (float(np.mean(b_ys)) if len(b_ys) > 0 else (by1 - by0) * 0.5)

        brow_full = np.zeros((H, W, 4), dtype=np.uint8)
        brow_full[by0:by1, bx0:bx1, :3] = brow_rgb
        brow_full[by0:by1, bx0:bx1, 3] = np.clip(brow_a * 255, 0, 255).astype(np.uint8)

        eye_layers[f"eye_{side.lower()}_sclera"] = sclera_full
        eye_layers[f"eye_{side.lower()}_iris"] = iris_full
        eye_layers[f"eye_{side.lower()}_highlight"] = hl_full
        eye_layers[f"eye_{side.lower()}_lash_upper"] = ul_full
        eye_layers[f"eye_{side.lower()}_lash_lower"] = ll_full
        eye_layers[f"brow_{side.lower()}"] = brow_full

        eye_landmarks[side.lower()] = {
            "iris_center": [cx_full, cy_full],
            "iris_radius": r_iris,
            "sclera_center": [x0 + sc_cx, y0 + sc_cy],
            "sclera_half_w": sc_half_w,
            "sclera_half_h": sc_half_h,
            "lash_top_y": y0 + eye_top_y,
            "lash_bot_y": y0 + eye_bot_y,
            "brow_center": [brow_cx, brow_cy],
        }

    # ------------------------------------------------------------------
    # 7. Crisp Mouth Closed & Mouth Open (FIRST locate mouth Y so nose sits accurately between eyes & mouth!)
    # ------------------------------------------------------------------
    avg_eye_x = 0.5 * (eye_landmarks["l"]["iris_center"][0] + eye_landmarks["r"]["iris_center"][0])
    avg_eye_y = 0.5 * (eye_landmarks["l"]["iris_center"][1] + eye_landmarks["r"]["iris_center"][1])
    avg_r = 0.5 * (eye_landmarks["l"]["iris_radius"] + eye_landmarks["r"]["iris_radius"])
    eye_sep_hr = abs(eye_landmarks["r"]["iris_center"][0] - eye_landmarks["l"]["iris_center"][0])

    # Search mouth in dynamic lower-face corridor strictly below eye level
    mx0 = max(0, int(avg_eye_x - eye_sep_hr * 0.45))
    mx1 = min(W, int(avg_eye_x + eye_sep_hr * 0.45))
    my0 = max(0, int(avg_eye_y + eye_sep_hr * 0.36))
    my1 = min(H, int(avg_eye_y + eye_sep_hr * 1.15))

    roi_mc = face_crop[my0:my1, mx0:mx1]
    roi_mo = face_mouth_open[my0:my1, mx0:mx1]
    roi_mb = face_blank[my0:my1, mx0:mx1]

    d_mc = color_diff_lab(roi_mc, roi_mb)
    d_mo = color_diff_lab(roi_mo, roi_mb)
    lum_mc = cv2.cvtColor(roi_mc, cv2.COLOR_RGB2GRAY).astype(np.float32)
    lum_mo = cv2.cvtColor(roi_mo, cv2.COLOR_RGB2GRAY).astype(np.float32)
    lum_mb = cv2.cvtColor(roi_mb, cv2.COLOR_RGB2GRAY).astype(np.float32)

    # Exclude any jaw outline or side hair inside mouth ROI (keep only face_blank bright skin zone)
    mouth_skin_ok = (lum_mb > skin_lum_est - 25.0)
    lum_drop_mc = np.where(mouth_skin_ok, lum_mb - lum_mc, 0.0)
    roi_mid_x = (mx1 - mx0) * 0.5
    myy, mxx = np.mgrid[0:(my1 - my0), 0:(mx1 - mx0)]

    # Extract Mouth Open FIRST so we know the exact mouth anchor (prevents mouth_closed from grabbing the V-chin!)
    lum_drop_mo = lum_mb - lum_mo
    mo_seed = (
        mouth_skin_ok
        & (
            (d_mo > 20.0)
            | ((lum_drop_mo > 24.0) & (d_mo > 12.0))
        )
    ).astype(np.uint8)
    mo_bin = largest_component(mo_seed)
    mo_bin = fill_holes(cv2.morphologyEx(mo_bin, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)))
    # Reject any skin-colored stub hanging outside the dark lower lip contour
    mo_dist_skin = np.linalg.norm(roi_mo.astype(np.float32) - roi_mb.astype(np.float32), axis=2)
    mo_is_pale_skin = (mo_dist_skin < 24.0) & (lum_mo > skin_lum_est - 18.0)
    mo_border_eroded = cv2.erode(mo_bin, np.ones((5, 5), np.uint8))
    mo_bin = np.where((mo_bin > 0) & (mo_border_eroded == 0) & mo_is_pale_skin, 0, mo_bin).astype(np.uint8)
    mo_bin = fill_holes(largest_component(mo_bin))

    mo_dist = cv2.distanceTransform(mo_bin, cv2.DIST_L2, 3)
    mo_a = np.where(mo_bin > 0, np.clip(mo_dist / 1.8, 0.35, 1.0), 0.0)
    mo_outer_ring = (cv2.dilate(mo_bin, np.ones((5, 5), np.uint8)) > 0) & (mo_bin == 0) & (~mo_is_pale_skin)
    mo_soft_edge = np.where(mo_outer_ring, np.clip((d_mo - 10.0) / 22.0, 0.0, 0.85), 0.0)
    mo_a = np.clip(np.maximum(mo_a, mo_soft_edge), 0.0, 1.0)
    # Unmix outer 2px AA rim of mouth_open from face_blank skin (eliminates pale lip halo!)
    mo_rgb = roi_mo.copy()
    mo_fringe = (mo_a > 0.02) & (mo_a < 0.96)
    if np.any(mo_fringe):
        a_m = mo_a[mo_fringe][:, None]
        unm = (roi_mo[mo_fringe].astype(np.float32) - (1.0 - a_m) * roi_mb[mo_fringe].astype(np.float32)) / np.maximum(a_m, 0.35)
        mo_rgb[mo_fringe] = np.clip(unm, 0, 255).astype(np.uint8)

    mo_ys, mo_xs = np.where(mo_bin > 0)
    mo_w = float(np.max(mo_xs) - np.min(mo_xs)) if len(mo_xs) > 0 else 80.0
    mo_h = float(np.max(mo_ys) - np.min(mo_ys)) if len(mo_ys) > 0 else 55.0
    mo_cx_local = float(np.mean(mo_xs)) if len(mo_xs) > 0 else roi_mid_x
    mo_cy_local = float(np.mean(mo_ys)) if len(mo_ys) > 0 else (my1 - my0) * 0.5
    mo_center_x = mx0 + mo_cx_local
    mo_center_y = my0 + mo_cy_local

    mouth_open_full = np.zeros((H, W, 4), dtype=np.uint8)
    mouth_open_full[my0:my1, mx0:mx1, :3] = mo_rgb
    mouth_open_full[my0:my1, mx0:mx1, 3] = np.clip(mo_a * 255, 0, 255).astype(np.uint8)

    # Anchor Mouth Closed tightly to Mouth Open's bbox (ZERO chin-line contamination on petite anime chins!)
    if len(mo_xs) > 30:
        mc_anchor_box = (
            (np.abs(mxx - mo_cx_local) <= max(36.0, mo_w * 1.15))
            & (np.abs(myy - mo_cy_local) <= max(20.0, mo_h * 0.90))
        )
    else:
        mc_anchor_box = np.ones((my1 - my0, mx1 - mx0), dtype=bool)

    # Detect main smile strokes + preserve delicate low-contrast smile center!
    mc_strong = (mouth_skin_ok & mc_anchor_box & ((lum_drop_mc > 16.0) | (d_mc > 12.0))).astype(np.uint8)
    num_mc, lbl_mc, st_mc, cen_mc = cv2.connectedComponentsWithStats(mc_strong, connectivity=8)
    mc_keep = np.zeros_like(mc_strong)
    for idx in range(1, num_mc):
        if st_mc[idx, cv2.CC_STAT_AREA] >= 5 and abs(cen_mc[idx][0] - roi_mid_x) < eye_sep_hr * 0.32:
            mc_keep[lbl_mc == idx] = 1
    if np.sum(mc_keep) == 0:
        mc_keep = largest_component(((lum_drop_mc > 8.0) & mc_anchor_box).astype(np.uint8))

    # Build a tight curve-hugging corridor bridging left & right halves of a split-line smile (zero dust specks!)
    mc_ys, mc_xs = np.where(mc_keep > 0)
    if len(mc_xs) >= 10:
        sm_x0, sm_x1 = max(0, int(np.min(mc_xs)) - 3), min(mx1 - mx0, int(np.max(mc_xs)) + 4)
        poly = np.polyfit(mc_xs.astype(np.float32), mc_ys.astype(np.float32), 2)
        y_fit = np.polyval(poly, mxx.astype(np.float32))
        smile_corridor = ((mxx >= sm_x0) & (mxx <= sm_x1) & (np.abs(myy - y_fit) <= 3.5) & mc_anchor_box).astype(np.uint8)
        mouth_cx = mx0 + float(np.mean(mc_xs))
        mouth_cy = my0 + float(np.mean(mc_ys))
    else:
        smile_corridor = (cv2.dilate(mc_keep, np.ones((5, 5), np.uint8)) > 0) & mc_anchor_box
        smile_corridor = smile_corridor.astype(np.uint8)
        mouth_cx = mo_center_x
        mouth_cy = mo_center_y

    # Crisp luminance-derived alpha (NO Gaussian blur smearing thin 2px strokes!)
    peak_drop = float(np.percentile(lum_drop_mc[mc_keep > 0], 92)) if np.any(mc_keep > 0) else 110.0
    norm_div = max(min(peak_drop * 0.78, 95.0), 42.0)
    mc_a_raw = np.clip((lum_drop_mc - 4.0) / norm_div, 0.0, 1.0)
    # Keep strictly the curve-hugging smile band (wings + delicate center bridge, zero floating dust!)
    mc_region = np.maximum(
        cv2.dilate(mc_keep, np.ones((3, 3), np.uint8)).astype(np.float32),
        smile_corridor.astype(np.float32) * (lum_drop_mc > 6.5).astype(np.float32),
    ) * mc_anchor_box.astype(np.float32)
    mc_a_phys = np.clip(mc_a_raw * mc_region, 0.0, 1.0)
    mc_rgb = unmix_lineart_from_bg(roi_mc, roi_mb, mc_a_phys)
    mc_a = np.clip(np.power(mc_a_phys, 0.76), 0.0, 1.0)

    mouth_closed_full = np.zeros((H, W, 4), dtype=np.uint8)
    mouth_closed_full[my0:my1, mx0:mx1, :3] = mc_rgb
    mouth_closed_full[my0:my1, mx0:mx1, 3] = np.clip(mc_a * 255, 0, 255).astype(np.uint8)

    # ------------------------------------------------------------------
    # 8. Crisp Nose Extraction (dynamically spans eyes -> mouth so it NEVER clips short!)
    # ------------------------------------------------------------------
    nx0 = max(0, int(avg_eye_x - eye_sep_hr * 0.16))
    nx1 = min(W, int(avg_eye_x + eye_sep_hr * 0.16))
    ny0 = max(0, int(avg_eye_y + avg_r * 0.50))
    ny1 = min(H, int(mouth_cy - avg_r * 0.55))
    if ny1 <= ny0 + 10:
        ny1 = min(H, int(avg_eye_y + eye_sep_hr * 0.55))

    roi_nose = face_crop[ny0:ny1, nx0:nx1]
    skin_n = np.median(roi_nose.reshape(-1, 3), axis=0).astype(np.float32)
    lum_n = cv2.cvtColor(roi_nose, cv2.COLOR_RGB2GRAY).astype(np.float32)
    skin_lum_n = float(0.299 * skin_n[0] + 0.587 * skin_n[1] + 0.114 * skin_n[2])

    # Detect crisp anime dark nose tick/shadow (tight threshold prevents faint pink cloud halo!)
    nose_tick = np.clip((skin_lum_n - lum_n - 18.0) / 48.0, 0.0, 1.0)
    nose_white = np.clip((lum_n - skin_lum_n - 14.0) / 18.0, 0.0, 1.0)
    nose_raw = np.maximum(nose_tick, nose_white * 0.55)
    nh, nw = nose_raw.shape
    nyy, nxx = np.mgrid[0:nh, 0:nw]
    # Keep strictly centered near bridge centerline (never grab eye corner or mouth!)
    central_gate = (np.abs(nxx - nw * 0.5) <= max(nw * 0.30, 12.0)) & (nyy >= 4) & (nyy <= nh - 4)
    nose_cand = (nose_raw * central_gate.astype(np.float32))
    nose_bin = largest_component((nose_cand > 0.18).astype(np.uint8))
    nose_a_phys = nose_cand * cv2.dilate(nose_bin, np.ones((3, 3), np.uint8)).astype(np.float32)
    nose_rgb = unmix_lineart_from_bg(roi_nose, skin_n, nose_a_phys)
    nose_a = np.clip(np.power(np.clip(nose_a_phys, 0.0, 1.0), 0.75), 0.0, 1.0)

    ny_idx, nx_idx = np.where(nose_a > 0.20)
    nose_cx = nx0 + (float(np.mean(nx_idx)) if len(nx_idx) > 0 else nw * 0.5)
    nose_cy = ny0 + (float(np.mean(ny_idx)) if len(ny_idx) > 0 else nh * 0.5)

    nose_full = np.zeros((H, W, 4), dtype=np.uint8)
    nose_full[ny0:ny1, nx0:nx1, :3] = nose_rgb
    nose_full[ny0:ny1, nx0:nx1, 3] = np.clip(nose_a * 255, 0, 255).astype(np.uint8)

    # Cleanly inpaint the detected nose tick (and any nose residue left in face_blank!) out of face_blank_no_nose
    face_blank_no_nose = face_blank.copy()
    roi_fb_nose = face_blank_no_nose[ny0:ny1, nx0:nx1]
    lum_fb_n = cv2.cvtColor(roi_fb_nose, cv2.COLOR_RGB2GRAY).astype(np.float32)
    fb_nose_dark = ((skin_lum_n - lum_fb_n) > 10.0) & central_gate
    nose_inpaint_mask = cv2.dilate(
        ((nose_a > 0.10) | fb_nose_dark).astype(np.uint8), np.ones((11, 11), np.uint8)
    )
    if np.sum(nose_inpaint_mask) > 0:
        face_blank_no_nose[ny0:ny1, nx0:nx1] = cv2.inpaint(
            roi_fb_nose, nose_inpaint_mask * 255, 9, cv2.INPAINT_TELEA
        )

    eye_layers["nose"] = nose_full
    eye_layers["mouth_closed"] = mouth_closed_full
    eye_layers["mouth_open"] = mouth_open_full

    landmarks = {
        "eyes": eye_landmarks,
        "nose": [nose_cx, nose_cy],
        "mouth_closed_center": [mouth_cx, mouth_cy],
        "mouth_open_center": [mo_center_x, mo_center_y],
        "mouth_open_size": [mo_w, mo_h],
    }
    return eye_layers, face_blank_no_nose, landmarks


# ---------------------------------------------------------------------------
# 5. Procedural Bangs Shadow Generator (头发阴影 — Fringe-Only, Clipped to face_base!)
# ---------------------------------------------------------------------------

def generate_bangs_shadow(bangs_rgba: np.ndarray, head_cx: float, head_top_y: float,
                          eye_y: float, head_half_w: float, scale: float = 1.0) -> np.ndarray:
    """
    Generate a soft semi-transparent procedural bangs cast shadow (头发阴影)
    strictly below the lower bangs fringe (no boxy skull-cap shadow), intended
    to be stencil-clipped onto `face_base`.
    """
    H, W = bangs_rgba.shape[:2]
    yy, xx = np.mgrid[0:H, 0:W]
    ba = bangs_rgba[:, :, 3].astype(np.float32) / 255.0

    # Shift bangs alpha downward by 10*scale px to cast a soft anime forehead/eye shadow
    shift_m = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 10.0 * scale]], dtype=np.float32)
    shifted = cv2.warpAffine(ba, shift_m, (W, H), borderMode=cv2.BORDER_CONSTANT, borderValue=0)

    # Keep ONLY the shadow band extending below the bangs fringe (not the solid hair cap above forehead!)
    fringe_cast = np.clip(shifted - ba * 0.55, 0.0, 1.0)
    k_blur = int(round(17 * scale)) | 1
    blurred = cv2.GaussianBlur(fringe_cast, (k_blur, k_blur), 0)

    # Fade cleanly across forehead/upper-eye zone
    forehead_start = head_top_y + (eye_y - head_top_y) * 0.25
    zone_y = np.clip((eye_y + 18.0 * scale - yy) / (26.0 * scale), 0.0, 1.0) * np.clip((yy - forehead_start) / (28.0 * scale), 0.0, 1.0)
    zone_x = np.clip((head_half_w * 1.08 - np.abs(xx - head_cx)) / (24.0 * scale), 0.0, 1.0)
    shadow_a = np.clip(blurred * zone_y * zone_x * 0.36, 0.0, 0.28)

    # Soft warm-lavender anime skin shadow tone (#8E748A)
    shadow_rgba = np.zeros((H, W, 4), dtype=np.uint8)
    shadow_rgba[:, :, 0] = 142
    shadow_rgba[:, :, 1] = 116
    shadow_rgba[:, :, 2] = 138
    shadow_rgba[:, :, 3] = np.clip(shadow_a * 255.0, 0, 255).astype(np.uint8)
    return shadow_rgba


# ---------------------------------------------------------------------------
# 5B. Seam-Guided Multi-Lock Hair Segmentation
#     Splits front_hair into 8 overlapping layers (hair_crown, bangs_outer_l/r,
#     bangs_inner_l/r, full-length crown-rooted side_hair_l/r, bangs_center)
#     and back_hair into 3 overlapping layers (back_hair_veil, back_hair_l/r).
# ---------------------------------------------------------------------------

def _build_hair_valley_cost(rgba: np.ndarray, scale: float) -> np.ndarray:
    """Lineart-valley cost map: dark anime hair outlines & strand borders = low cost; open air = impenetrable wall."""
    a = rgba[:, :, 3].astype(np.float32) / 255.0
    gray = cv2.cvtColor(rgba[:, :, :3], cv2.COLOR_RGB2GRAY).astype(np.float32)
    hbin = (a > 0.30).astype(np.uint8)
    k_rim = max(3, int(round(2.5 * scale)) | 1)
    h_er = cv2.erode(hbin, np.ones((k_rim, k_rim), np.uint8), iterations=1)
    h_di = cv2.dilate(hbin, np.ones((k_rim, k_rim), np.uint8), iterations=1)
    rim = (h_di > 0) & (h_er == 0)
    air = (h_di == 0)

    bh_k = max(9, int(round(11 * scale)) | 1)
    bh_val = cv2.morphologyEx(
        gray, cv2.MORPH_BLACKHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (bh_k, bh_k))
    )
    med_lum = float(np.median(gray[hbin > 0])) if np.any(hbin > 0) else 80.0
    darkness = np.clip((med_lum - gray) / max(med_lum * 0.50, 20.0), 0.0, 1.0)
    vscore = np.clip(bh_val / 24.0, 0.0, 1.0) * 0.72 + darkness * 0.55
    bpen = np.clip((gray - med_lum) / 40.0, 0.0, 1.0) * 1.15

    cost = np.clip(1.18 - 1.04 * vscore + bpen, 0.08, 2.6)
    cost = np.where(rim, 0.08, cost)
    cost = np.where(air, 12.0, cost)
    return cost


def _trace_hair_seam_up(cost_map: np.ndarray, x_start: float, y_start: float, y_end: float,
                        x_target: float, x_min: float, x_max: float, scale: float,
                        max_step: int = 2, target_pull: float = 0.045, smooth_w: float = 0.30,
                        curve_pow: float = 1.9, blur_k: int = 13, poly_deg: int | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Dynamic-programming upward seam tracer locking onto dark inter-strand anime lineart."""
    H_c, W_c = cost_map.shape
    y_start_i = int(np.clip(round(y_start), 1, H_c - 1))
    y_end_i = int(np.clip(round(y_end), 0, y_start_i - 1))
    x_min_i = max(0, int(round(x_min)))
    x_max_i = min(W_c - 1, int(round(x_max)))
    if x_max_i <= x_min_i + 2:
        ys_fb = np.arange(y_start_i, y_end_i - 1, -1, dtype=np.int32)
        t_fb = np.linspace(0.0, 1.0, len(ys_fb), dtype=np.float32)
        return ys_fb, (x_start + (x_target - x_start) * (t_fb ** curve_pow)).astype(np.float32)

    w_band = x_max_i - x_min_i + 1
    n_rows = y_start_i - y_end_i + 1
    dp = np.full((n_rows, w_band), 1e9, dtype=np.float32)
    back = np.zeros((n_rows, w_band), dtype=np.int16)
    xs_band = np.arange(x_min_i, x_max_i + 1, dtype=np.float32)

    sx0 = int(np.clip(round(x_start) - x_min_i, 0, w_band - 1))
    for dx in range(-2, 3):
        idx = sx0 + dx
        if 0 <= idx < w_band:
            dp[0, idx] = abs(dx) * 0.40

    for r in range(1, n_rows):
        y = y_start_i - r
        t = r / max(float(n_rows - 1), 1.0)
        exp_x = x_start + (x_target - x_start) * (t ** curve_pow)
        prior = target_pull * ((xs_band - exp_x) / max(24.0 * scale, 10.0)) ** 2
        row_c = cost_map[y, x_min_i:x_max_i + 1] + prior

        prev = dp[r - 1]
        best_cost = np.full(w_band, 1e9, dtype=np.float32)
        best_dx = np.zeros(w_band, dtype=np.int16)
        for d in range(-max_step, max_step + 1):
            step_pen = smooth_w * (d * d)
            if d == 0:
                cand = prev + step_pen
                better = cand < best_cost
                best_cost[better] = cand[better]
                best_dx[better] = 0
            elif d > 0:
                cand = prev[:-d] + step_pen
                better = cand < best_cost[d:]
                best_cost[d:][better] = cand[better]
                best_dx[d:][better] = -d
            else:
                ad = -d
                cand = prev[ad:] + step_pen
                better = cand < best_cost[:-ad]
                best_cost[:-ad][better] = cand[better]
                best_dx[:-ad][better] = ad
        dp[r] = best_cost + row_c
        back[r] = best_dx

    end_prior = 0.08 * ((xs_band - x_target) / max(20.0 * scale, 8.0)) ** 2
    end_idx = int(np.argmin(dp[-1] + end_prior))
    path_x = np.zeros(n_rows, dtype=np.float32)
    cur = end_idx
    for r in range(n_rows - 1, -1, -1):
        path_x[r] = x_min_i + cur
        cur = int(np.clip(cur + back[r, cur], 0, w_band - 1))

    ys = np.arange(y_start_i, y_end_i - 1, -1, dtype=np.int32)
    if poly_deg is not None and n_rows > poly_deg + 4:
        t_norm = np.linspace(0.0, 1.0, n_rows, dtype=np.float32)
        coeffs = np.polyfit(t_norm, path_x, poly_deg)
        path_x = np.polyval(coeffs, t_norm).astype(np.float32)
    else:
        bk = max(5, int(round(blur_k * scale)) | 1)
        path_x = cv2.GaussianBlur(path_x.reshape(-1, 1), (1, bk), 0).ravel()
    return ys, path_x


def _seam_to_row_lut(ys: np.ndarray, xs: np.ndarray, height: int,
                     default_below: float, default_above: float) -> np.ndarray:
    lut = np.full(height, default_below, dtype=np.float32)
    for y_v, x_v in zip(ys, xs):
        if 0 <= y_v < height:
            lut[y_v] = float(x_v)
    y_top = int(np.min(ys))
    y_bot = int(np.max(ys))
    lut[:y_top] = default_above
    lut[y_bot + 1:] = default_below
    return lut


def _keep_main_hair_component(mask_f: np.ndarray, scale: float, thresh: float = 0.14) -> np.ndarray:
    """Keep strictly the main connected hair lock (eliminates stray tip specks from adjacent clumps)."""
    b = (mask_f > thresh).astype(np.uint8)
    main = largest_component(b)
    if np.sum(main) == 0:
        return mask_f
    k_dil = max(3, int(round(3 * scale)) | 1)
    k_sm = max(3, int(round(2 * scale)) | 1)
    dil = cv2.dilate(main, np.ones((k_dil, k_dil), np.uint8), iterations=1)
    return mask_f * smooth_mask(dil.astype(np.float32), k_sm)


def _clean_tuck_rgb(src_rgb: np.ndarray, core_mask: np.ndarray, tuck_mask: np.ndarray, scale: float) -> np.ndarray:
    """
    Fast ROI-cropped seam cleaner for tucked overlap backing:
    Preserves real hair strand texture across wide side-hair corridors (ZERO flat grey/cyan mud!),
    and ONLY inpaints dark inter-strand seam ink strokes inside the tucked overlap so moving locks
    never show duplicate dark border lines.
    """
    tuck_only = (tuck_mask > 0.04) & (core_mask < 0.70)
    if not np.any(tuck_only):
        return src_rgb
    ys_t, xs_t = np.where(tuck_mask > 0.02)
    if len(xs_t) == 0:
        return src_rgb
    H_i, W_i = src_rgb.shape[:2]
    pad = max(12, int(round(18 * scale)))
    x0, x1 = max(0, int(xs_t.min()) - pad), min(W_i, int(xs_t.max()) + pad + 1)
    y0, y1 = max(0, int(ys_t.min()) - pad), min(H_i, int(ys_t.max()) + pad + 1)

    roi_rgb = src_rgb[y0:y1, x0:x1]
    roi_core = core_mask[y0:y1, x0:x1]
    roi_tuck = tuck_mask[y0:y1, x0:x1]
    roi_tuck_only = (roi_tuck > 0.04) & (roi_core < 0.70)
    valid_hair = (roi_tuck > 0.35) | (roi_core > 0.65)
    if np.sum(valid_hair) < 20 or not np.any(roi_tuck_only):
        return src_rgb

    # Detect ONLY dark seam ink / high-contrast inter-strand strokes inside roi_tuck_only
    roi_gray = cv2.cvtColor(roi_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    hair_med_lum = float(np.median(roi_gray[valid_hair]))
    bh_k = max(7, int(round(9 * scale)) | 1)
    bh = cv2.morphologyEx(roi_gray, cv2.MORPH_BLACKHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (bh_k, bh_k)))
    dark_seam_ink = roi_tuck_only & ((bh > 18.0) | (roi_gray < hair_med_lum - 36.0))
    if not np.any(dark_seam_ink):
        return src_rgb

    k3 = max(3, int(round(3 * scale)) | 1)
    inp_m = cv2.dilate(dark_seam_ink.astype(np.uint8), np.ones((k3, k3), np.uint8), iterations=1)
    inp_m = (inp_m > 0) & roi_tuck_only
    if not np.any(inp_m):
        return src_rgb

    med_col = np.median(roi_rgb[valid_hair & (~inp_m)], axis=0).astype(np.uint8) if np.any(valid_hair & (~inp_m)) else np.median(roi_rgb[valid_hair], axis=0).astype(np.uint8)
    work = np.where((valid_hair & (~inp_m))[:, :, None], roi_rgb, med_col[None, None, :])
    repaired = cv2.inpaint(work, inp_m.astype(np.uint8) * 255, min(14, max(5, int(round(5 * scale)))), cv2.INPAINT_TELEA)
    w_t = cv2.GaussianBlur(inp_m.astype(np.float32), (k3, k3), 0)[:, :, None] * np.clip((0.75 - roi_core) / 0.45, 0.0, 1.0)[:, :, None]
    out = src_rgb.copy()
    out[y0:y1, x0:x1] = np.clip(
        roi_rgb.astype(np.float32) * (1.0 - w_t) + repaired.astype(np.float32) * w_t,
        0, 255
    ).astype(np.uint8)
    return out


def _measure_lock_root_tip(mask_a: np.ndarray, scale: float, fallback_root: list[float], fallback_tip: list[float]) -> dict:
    ys_p, xs_p = np.where(mask_a > 0.28)
    if len(xs_p) < 20:
        return {"root": fallback_root, "tip": fallback_tip}
    y_min = float(np.min(ys_p))
    y_max = float(np.max(ys_p))
    top_sel = ys_p <= (y_min + max(18.0 * scale, (y_max - y_min) * 0.14))
    bot_sel = ys_p >= (y_max - max(22.0 * scale, (y_max - y_min) * 0.14))
    rx = float(np.mean(xs_p[top_sel])) if np.any(top_sel) else float(np.mean(xs_p))
    tx = float(np.mean(xs_p[bot_sel])) if np.any(bot_sel) else float(np.mean(xs_p))
    return {"root": [round(rx, 2), round(y_min, 2)], "tip": [round(tx, 2), round(y_max, 2)]}


def segment_front_hair_multilock(front_hair_rgba: np.ndarray, head_cx: float, head_top_y: float,
                                 eye_y: float, eye_sep: float, head_half_w: float,
                                 scale: float = 1.0) -> tuple[dict, np.ndarray, dict, dict]:
    """
    Multi-Lock Front Hair Segmentation (8 overlapping layers):
      - hair_crown (Z=72): rigid upper skull cap behind all moving bangs & side locks
      - bangs_outer_l / bangs_outer_r (Z=75, 76): outer temple bangs with tucked inner backing
      - bangs_inner_l / bangs_inner_r (Z=77, 78): mid-forehead bangs with tucked backing under center & side locks
      - side_hair_l / side_hair_r (Z=80, 81): COMPLETE full-length crown-to-tip cheek-framing locks (zero mid-air chop!)
      - bangs_center (Z=82): iconic central bangs lock with crisp outer ink and feathered crown root
    """
    H, W = front_hair_rgba.shape[:2]
    yy, xx = np.mgrid[0:H, 0:W]
    fh_a = front_hair_rgba[:, :, 3].astype(np.float32) / 255.0
    fh_rgb = front_hair_rgba[:, :, :3]

    fg_ys, fg_xs = np.where(fh_a > 0.25)
    hair_top_y = int(np.min(fg_ys)) if len(fg_ys) > 20 else int(head_top_y)
    crown_cx = float(head_cx)
    y_probe = min(H - 8, int(round(eye_y + eye_sep * 0.42)))
    y_crown_stop = max(hair_top_y + int(round(12 * scale)), int(round(hair_top_y + (eye_y - hair_top_y) * 0.14)))

    seam_cost = _build_hair_valley_cost(front_hair_rgba, scale)
    k3 = max(3, int(round(3 * scale)) | 1)

    # 1. Trace BOTH borders of hanging side_hair_l & side_hair_r ALL THE WAY UP into the crown!
    side_luts = {}
    side_seeds = {}
    for side, x_lo, x_hi in [
        ("l", max(0, int(head_cx - head_half_w * 1.90)), max(4, int(head_cx - head_half_w * 0.42))),
        ("r", min(W - 4, int(head_cx + head_half_w * 0.42)), min(W, int(head_cx + head_half_w * 1.90))),
    ]:
        y_b0 = max(0, y_probe - int(10 * scale))
        y_b1 = min(H, y_probe + int(25 * scale))
        band = (fh_a[y_b0:y_b1, x_lo:x_hi] > 0.30)
        cols = np.where(np.mean(band, axis=0) > 0.42)[0]
        if len(cols) >= max(4, int(round(8 * scale))):
            xl_s = float(x_lo + cols[0])
            xr_s = float(x_lo + cols[-1])
        else:
            # Graceful fallback for characters with shorter cheek locks
            sgn_fb = -1.0 if side == "l" else 1.0
            mid_fb = head_cx + sgn_fb * (head_half_w * 0.88)
            xl_s, xr_s = mid_fb - 16.0 * scale, mid_fb + 16.0 * scale

        w_strand = max(14.0 * scale, xr_s - xl_s)
        sgn = -1.0 if side == "l" else 1.0
        tx_in = crown_cx + sgn * (eye_sep * 0.32)
        tx_out = crown_cx + sgn * (eye_sep * 0.50)

        ys_l, px_l = _trace_hair_seam_up(
            seam_cost, xl_s, y_probe, y_crown_stop, tx_out if side == "l" else tx_in,
            max(0, min(xl_s, tx_out, tx_in) - 70 * scale), min(W - 1, max(xl_s, tx_out, tx_in) + 70 * scale),
            scale, max_step=2, target_pull=0.045, smooth_w=0.34, curve_pow=1.95, blur_k=15
        )
        ys_r, px_r = _trace_hair_seam_up(
            seam_cost, xr_s, y_probe, y_crown_stop, tx_in if side == "l" else tx_out,
            max(0, min(xr_s, tx_out, tx_in) - 70 * scale), min(W - 1, max(xr_s, tx_out, tx_in) + 70 * scale),
            scale, max_step=2, target_pull=0.045, smooth_w=0.34, curve_pow=1.95, blur_k=15
        )
        for i in range(len(ys_l)):
            t_up = i / max(len(ys_l) - 1, 1)
            min_w = w_strand * (1.0 - 0.30 * t_up)
            max_w = w_strand * (1.35 + 0.15 * t_up)
            if px_r[i] - px_l[i] < min_w:
                mid = 0.5 * (px_l[i] + px_r[i])
                px_l[i] = mid - 0.5 * min_w
                px_r[i] = mid + 0.5 * min_w
            elif px_r[i] - px_l[i] > max_w:
                mid = 0.5 * (px_l[i] + px_r[i])
                px_l[i] = mid - 0.5 * max_w
                px_r[i] = mid + 0.5 * max_w

        side_luts[side] = (
            _seam_to_row_lut(ys_l, px_l, H, float(x_lo), float(px_l[-1])),
            _seam_to_row_lut(ys_r, px_r, H, float(x_hi), float(px_r[-1])),
        )
        side_seeds[side] = (xl_s, xr_s, x_lo, x_hi)

    side_masks = {}
    side_hair_paths = {}
    for side in ("l", "r"):
        lut_l, lut_r = side_luts[side]
        xl_s, xr_s, x_lo, x_hi = side_seeds[side]
        pad_ink = 1.6 * scale
        aa_w = 1.6 * scale
        in_upper = (
            np.clip((xx - (lut_l[:, None] - pad_ink)) / aa_w, 0.0, 1.0)
            * np.clip(((lut_r[:, None] + pad_ink) - xx) / aa_w, 0.0, 1.0)
        )
        below_band = ((yy >= y_probe - int(4 * scale)) & (xx >= x_lo) & (xx <= x_hi) & (fh_a > 0.12)).astype(np.uint8)
        below_comp = largest_component(below_band)
        below_soft = smooth_mask(cv2.dilate(below_comp, np.ones((k3, k3), np.uint8)).astype(np.float32), k3)
        trans_y = np.clip((yy - (y_probe - 4.0 * scale)) / (8.0 * scale), 0.0, 1.0)
        spatial_m = in_upper * (1.0 - trans_y) + below_soft * trans_y
        root_fade = np.clip((yy - (y_crown_stop - 4.0 * scale)) / (36.0 * scale), 0.0, 1.0)
        m_side = _keep_main_hair_component(fh_a * spatial_m * root_fade, scale, thresh=0.10)
        side_masks[side] = m_side
        side_hair_paths[side] = _measure_lock_root_tip(
            m_side, scale,
            [0.5 * (xl_s + xr_s), float(y_crown_stop)],
            [0.5 * (xl_s + xr_s), float(y_probe + 260.0 * scale)],
        )

    # 2. Auto-detect forehead V-notches flanking bangs_center and trace upward seams to crown!
    x_bangs_lo = min(W - 2, int(side_seeds["l"][1] + 16 * scale))
    x_bangs_hi = max(x_bangs_lo + 2, int(side_seeds["r"][0] - 16 * scale))
    notch_y = np.full(W, float(eye_y + 40 * scale), dtype=np.float32)
    scan_y0 = min(H - 2, int(hair_top_y + 40 * scale))
    scan_y1 = min(H, int(eye_y + 30 * scale))
    for x in range(x_bangs_lo, x_bangs_hi):
        hits = np.where(fh_a[scan_y0:scan_y1, x] > 0.35)[0]
        if len(hits) > 0:
            notch_y[x] = float(scan_y0 + int(hits[-1]))

    lx0 = max(x_bangs_lo, int(head_cx - eye_sep * 0.56))
    lx1 = max(lx0 + 2, int(head_cx - eye_sep * 0.14))
    gap_l_x = lx0 + int(np.argmin(notch_y[lx0:lx1]))
    gap_l_y = float(notch_y[gap_l_x])

    rx0 = max(lx1 + 2, int(head_cx + eye_sep * 0.08))
    rx1 = max(rx0 + 2, min(x_bangs_hi, int(head_cx + eye_sep * 0.56)))
    gap_r_x = rx0 + int(np.argmin(notch_y[rx0:rx1]))
    gap_r_y = float(notch_y[gap_r_x])

    ys_gl, px_gl = _trace_hair_seam_up(
        seam_cost, gap_l_x, gap_l_y, y_crown_stop, crown_cx - eye_sep * 0.08,
        gap_l_x - 40 * scale, crown_cx + 10 * scale, scale,
        max_step=2, target_pull=0.055, smooth_w=0.24, curve_pow=1.2, blur_k=11
    )
    ys_gr, px_gr = _trace_hair_seam_up(
        seam_cost, gap_r_x, gap_r_y, y_crown_stop, crown_cx + eye_sep * 0.08,
        crown_cx - 10 * scale, gap_r_x + 40 * scale, scale,
        max_step=2, target_pull=0.055, smooth_w=0.24, curve_pow=1.2, blur_k=11
    )

    lut_gl = _seam_to_row_lut(ys_gl, px_gl, H, float(gap_l_x), float(px_gl[-1]))
    lut_gr = _seam_to_row_lut(ys_gr, px_gr, H, float(gap_r_x), float(px_gr[-1]))

    # Track downward cleanly through the open forehead gap so bangs_center never steals inner wisps
    for y_d in range(int(gap_l_y) + 1, min(H, int(eye_y + 50 * scale))):
        prev_x = int(round(lut_gl[y_d - 1]))
        win0, win1 = max(0, prev_x - int(18 * scale)), min(W, prev_x + int(18 * scale))
        air_xs = np.where(fh_a[y_d, win0:win1] < 0.20)[0]
        lut_gl[y_d] = float(win0 + int(air_xs[-1])) if len(air_xs) > 0 else float(prev_x)

    for y_d in range(int(gap_r_y) + 1, min(H, int(eye_y + 50 * scale))):
        prev_x = int(round(lut_gr[y_d - 1]))
        win0, win1 = max(0, prev_x - int(18 * scale)), min(W, prev_x + int(18 * scale))
        air_xs = np.where(fh_a[y_d, win0:win1] < 0.20)[0]
        lut_gr[y_d] = float(win0 + int(air_xs[0])) if len(air_xs) > 0 else float(prev_x)

    lut_sl_l, lut_sl_r = side_luts["l"]
    lut_sr_l, lut_sr_r = side_luts["r"]

    def _adj_bot_y(x_a: int, x_b: int, y_cap: int) -> int:
        xa, xb = max(0, min(x_a, x_b)), min(W, max(x_a, x_b))
        if xb <= xa:
            return int(eye_y)
        ys_h = np.where(np.any(fh_a[:min(H, y_cap), xa:xb] > 0.35, axis=1))[0]
        return int(np.max(ys_h)) if len(ys_h) > 0 else int(eye_y)

    # Probe strictly outside side-hair black outline (8*scale away) for clean symmetric temple bottom cutoff!
    outer_l_junc = _adj_bot_y(int(side_seeds["l"][0] - 24 * scale), int(side_seeds["l"][0] - 8 * scale), int(eye_y + 45 * scale))
    outer_l_bot = _adj_bot_y(int(side_seeds["l"][0] - 62 * scale), int(side_seeds["l"][0] - 8 * scale), int(eye_y + 95 * scale))
    inner_l_bot = _adj_bot_y(int(side_seeds["l"][1] + 5 * scale), int(side_seeds["l"][1] + 38 * scale), int(eye_y + 22 * scale))
    inner_r_bot = _adj_bot_y(int(side_seeds["r"][0] - 38 * scale), int(side_seeds["r"][0] - 5 * scale), int(eye_y + 22 * scale))
    outer_r_junc = _adj_bot_y(int(side_seeds["r"][1] + 8 * scale), int(side_seeds["r"][1] + 24 * scale), int(eye_y + 45 * scale))
    outer_r_bot = _adj_bot_y(int(side_seeds["r"][1] + 8 * scale), int(side_seeds["r"][1] + 62 * scale), int(eye_y + 95 * scale))

    tuck = 10.0 * scale
    aa = 2.0 * scale
    root_soft = np.clip((yy - (hair_top_y + 18.0 * scale)) / (36.0 * scale), 0.0, 1.0)
    outer_root_soft = np.clip((yy - (hair_top_y + 8.0 * scale)) / (32.0 * scale), 0.0, 1.0)

    # Midlines of the side-hair corridors so outer & inner bangs meet + overlap cleanly behind side_hair_l/r
    # -> ZERO bald skin slits flashing through upper temples, and a soft feathered lower taper so even
    #    a 60px fast side-hair whip NEVER reveals a flat horizontal cutout edge!
    side_l_mid = 0.5 * (lut_sl_l + lut_sl_r)
    side_r_mid = 0.5 * (lut_sr_l + lut_sr_r)
    corridor_l_bot = float(min(outer_l_junc, inner_l_bot) - 18.0 * scale)
    corridor_r_bot = float(min(outer_r_junc, inner_r_bot) - 18.0 * scale)

    # 2A. bangs_outer_l (Z=75) — cleanly covers behind side_hair_l midline above corridor_l_bot!
    ol_in_corr = np.clip((xx - (lut_sl_l[:, None] - 5.0 * scale)) / (8.0 * scale), 0.0, 1.0)
    ol_y_lim = (1.0 - ol_in_corr) * float(outer_l_bot + 4.0 * scale) + ol_in_corr * corridor_l_bot
    ol_y_gate_bot = np.clip((ol_y_lim - yy) / (8.0 * scale + 18.0 * scale * ol_in_corr), 0.0, 1.0)
    ol_core = fh_a * np.clip((lut_sl_l[:, None] - xx) / aa, 0.0, 1.0) * ol_y_gate_bot
    ol_tuck_gate = np.clip(((corridor_l_bot - 4.0 * scale) - yy) / (22.0 * scale), 0.0, 1.0)
    ol_right_edge = lut_sl_l[:, None] + (side_l_mid[:, None] - lut_sl_l[:, None] + tuck * 0.85) * ol_tuck_gate
    ol_full = fh_a * np.clip((ol_right_edge - xx) / aa, 0.0, 1.0) * ol_y_gate_bot
    m_outer_l = _keep_main_hair_component(ol_full * outer_root_soft, scale, thresh=0.14)
    rgb_outer_l = _clean_tuck_rgb(fh_rgb, ol_core, m_outer_l, scale)

    # 2B. bangs_outer_r (Z=76) — cleanly covers behind side_hair_r midline above corridor_r_bot!
    or_in_corr = np.clip(((lut_sr_r[:, None] + 5.0 * scale) - xx) / (8.0 * scale), 0.0, 1.0)
    or_y_lim = (1.0 - or_in_corr) * float(outer_r_bot + 4.0 * scale) + or_in_corr * corridor_r_bot
    or_y_gate_bot = np.clip((or_y_lim - yy) / (8.0 * scale + 18.0 * scale * or_in_corr), 0.0, 1.0)
    or_core = fh_a * np.clip((xx - lut_sr_r[:, None]) / aa, 0.0, 1.0) * or_y_gate_bot
    or_tuck_gate = np.clip(((corridor_r_bot - 4.0 * scale) - yy) / (22.0 * scale), 0.0, 1.0)
    or_left_edge = lut_sr_r[:, None] - (lut_sr_r[:, None] - side_r_mid[:, None] + tuck * 0.85) * or_tuck_gate
    or_full = fh_a * np.clip((xx - or_left_edge) / aa, 0.0, 1.0) * or_y_gate_bot
    m_outer_r = _keep_main_hair_component(or_full * outer_root_soft, scale, thresh=0.14)
    rgb_outer_r = _clean_tuck_rgb(fh_rgb, or_core, m_outer_r, scale)

    # 2C. bangs_inner_l (Z=77) — cleanly covers behind side_hair_l midline & behind bangs_center!
    il_in_corr = np.clip(((lut_sl_r[:, None] + 4.0 * scale) - xx) / (8.0 * scale), 0.0, 1.0)
    il_y_lim = (1.0 - il_in_corr) * float(inner_l_bot + 4.0 * scale) + il_in_corr * corridor_l_bot
    il_y_bot = np.clip((il_y_lim - yy) / (8.0 * scale + 18.0 * scale * il_in_corr), 0.0, 1.0)
    il_core = fh_a * np.clip((xx - lut_sl_r[:, None]) / aa, 0.0, 1.0) * np.clip((lut_gl[:, None] - xx) / aa, 0.0, 1.0) * il_y_bot
    il_gate_l = np.clip(((corridor_l_bot - 4.0 * scale) - yy) / (22.0 * scale), 0.0, 1.0)
    il_gate_r = np.clip(((gap_l_y + 1.0 * scale) - yy) / (18.0 * scale), 0.0, 1.0)
    il_left_edge = lut_sl_r[:, None] - (lut_sl_r[:, None] - side_l_mid[:, None] + tuck * 0.85) * il_gate_l
    il_full = (
        fh_a
        * np.clip((xx - il_left_edge) / aa, 0.0, 1.0)
        * np.clip(((lut_gl[:, None] + tuck * il_gate_r) - xx) / aa, 0.0, 1.0)
        * il_y_bot
    )
    m_inner_l = _keep_main_hair_component(il_full * root_soft, scale, thresh=0.14)
    rgb_inner_l = _clean_tuck_rgb(fh_rgb, il_core, m_inner_l, scale)

    # 2D. bangs_inner_r (Z=78) — smooth tucked left flank behind bangs_center + corridor coverage behind side_hair_r!
    ir_in_corr = np.clip((xx - (lut_sr_l[:, None] - 4.0 * scale)) / (8.0 * scale), 0.0, 1.0)
    ir_y_lim = (1.0 - ir_in_corr) * float(inner_r_bot + 6.0 * scale) + ir_in_corr * corridor_r_bot
    ir_y_bot = np.clip((ir_y_lim - yy) / (8.0 * scale + 18.0 * scale * ir_in_corr), 0.0, 1.0)
    ir_core = fh_a * np.clip((xx - lut_gr[:, None]) / aa, 0.0, 1.0) * np.clip((lut_sr_l[:, None] - xx) / aa, 0.0, 1.0) * ir_y_bot
    ir_gate_l = np.clip(((gap_r_y + 2.0 * scale) - yy) / (20.0 * scale), 0.0, 1.0)
    ir_gate_r = np.clip(((corridor_r_bot - 4.0 * scale) - yy) / (22.0 * scale), 0.0, 1.0)
    ir_right_edge = lut_sr_l[:, None] + (side_r_mid[:, None] - lut_sr_l[:, None] + tuck * 0.85) * ir_gate_r
    ir_full = (
        fh_a
        * np.clip((xx - (lut_gr[:, None] - tuck * ir_gate_l)) / aa, 0.0, 1.0)
        * np.clip((ir_right_edge - xx) / aa, 0.0, 1.0)
        * ir_y_bot
    )
    m_inner_r = _keep_main_hair_component(ir_full * root_soft, scale, thresh=0.14)
    rgb_inner_r = _clean_tuck_rgb(fh_rgb, ir_core, m_inner_r, scale)

    # 2E. bangs_center (Z=82) — clean silhouette with zero stray seam sliver
    pad_c = 1.0 * scale
    m_center = _keep_main_hair_component(
        fh_a
        * np.clip((xx - (lut_gl[:, None] - pad_c)) / aa, 0.0, 1.0)
        * np.clip(((lut_gr[:, None] + pad_c) - xx) / aa, 0.0, 1.0)
        * root_soft,
        scale, thresh=0.14
    )

    # 3. hair_crown (Z=72) — rigid upper skull cap strictly >= 8*scale above forehead air gaps!
    crown_bot_lut = np.full(W, float(hair_top_y), dtype=np.float32)
    min_gap_y = min(gap_l_y, gap_r_y)
    y_air_scan_min = int(hair_top_y + 0.52 * (eye_y - hair_top_y))
    min_air_run = max(4, int(round(5 * scale)))
    for x in range(W):
        col_fg = np.where(fh_a[:, x] > 0.35)[0]
        if len(col_fg) > 0:
            y_top_c = int(col_fg[0])
            scan_start = max(y_top_c, y_air_scan_min)
            col_below = fh_a[scan_start:min(H, int(eye_y)), x]
            # Require contiguous transparent run >= min_air_run (ignores tiny ahoge / hairpin pinholes!)
            is_air = (col_below < 0.25).astype(np.int32)
            first_air = int(eye_y)
            if len(is_air) >= min_air_run:
                run_sum = np.convolve(is_air, np.ones(min_air_run, dtype=np.int32), mode="valid")
                hits = np.where(run_sum == min_air_run)[0]
                if len(hits) > 0:
                    first_air = scan_start + int(hits[0])
            dx_norm = abs(x - head_cx) / max(head_half_w * 1.15, 1.0)
            cap_y = (min_gap_y - 2.0 * scale) + (62.0 * scale) * min(dx_norm ** 1.55, 1.2)
            crown_bot_lut[x] = max(float(y_top_c), min(cap_y, float(first_air) - 8.0 * scale))
    k_cr = max(11, int(round(25 * scale)) | 1)
    crown_bot_lut = cv2.GaussianBlur(crown_bot_lut.reshape(1, -1), (k_cr, 1), 0).ravel()
    m_crown = fh_a * np.clip((crown_bot_lut[None, :] - yy) / (22.0 * scale), 0.0, 1.0)

    def _pack_rgba(rgb_arr: np.ndarray, a_f: np.ndarray) -> np.ndarray:
        return np.dstack([rgb_arr, np.clip(a_f * 255.0, 0, 255).astype(np.uint8)])

    front_layers = {
        "hair_crown": _pack_rgba(fh_rgb, m_crown),
        "bangs_outer_l": _pack_rgba(rgb_outer_l, m_outer_l),
        "bangs_outer_r": _pack_rgba(rgb_outer_r, m_outer_r),
        "bangs_inner_l": _pack_rgba(rgb_inner_l, m_inner_l),
        "bangs_inner_r": _pack_rgba(rgb_inner_r, m_inner_r),
        "side_hair_l": _pack_rgba(fh_rgb, side_masks["l"]),
        "side_hair_r": _pack_rgba(fh_rgb, side_masks["r"]),
        "bangs_center": _pack_rgba(fh_rgb, m_center),
    }

    # Combined bangs silhouette (excluding long hanging side locks) for procedural forehead cast shadow!
    bangs_union_a = np.maximum.reduce([m_crown, m_outer_l, m_outer_r, m_inner_l, m_inner_r, m_center])
    bangs_combined_rgba = _pack_rgba(fh_rgb, bangs_union_a)

    hair_locks_meta = {
        "hair_crown": _measure_lock_root_tip(m_crown, scale, [crown_cx, float(hair_top_y)], [crown_cx, float(min_gap_y)]),
        "bangs_outer_l": _measure_lock_root_tip(m_outer_l, scale, [crown_cx - eye_sep * 0.65, float(y_crown_stop)], [crown_cx - head_half_w, float(outer_l_bot)]),
        "bangs_outer_r": _measure_lock_root_tip(m_outer_r, scale, [crown_cx + eye_sep * 0.65, float(y_crown_stop)], [crown_cx + head_half_w, float(outer_r_bot)]),
        "bangs_inner_l": _measure_lock_root_tip(m_inner_l, scale, [crown_cx - eye_sep * 0.28, float(y_crown_stop)], [crown_cx - eye_sep * 0.45, float(inner_l_bot)]),
        "bangs_inner_r": _measure_lock_root_tip(m_inner_r, scale, [crown_cx + eye_sep * 0.28, float(y_crown_stop)], [crown_cx + eye_sep * 0.45, float(inner_r_bot)]),
        "bangs_center": _measure_lock_root_tip(m_center, scale, [crown_cx, float(y_crown_stop)], [crown_cx, float(eye_y - 10 * scale)]),
        "side_hair_l": side_hair_paths["l"],
        "side_hair_r": side_hair_paths["r"],
    }
    hair_meta = {
        "segmented": True,
        "crown_top_y": float(hair_top_y),
        "crown_root_y": float(y_crown_stop),
        "crown_center": [round(crown_cx, 2), round(float(y_crown_stop), 2)],
        "locks": hair_locks_meta,
    }
    print(f"  Segmented front hair: 8 locks (crown_root_y={y_crown_stop}, notches L=({gap_l_x},{gap_l_y:.0f}) R=({gap_r_x},{gap_r_y:.0f}))")
    return front_layers, bangs_combined_rgba, side_hair_paths, hair_meta


def segment_back_hair_multilock(back_hair_rgba: np.ndarray, head_cx: float, eye_y: float,
                                eye_sep: float, head_half_w: float, scale: float = 1.0) -> tuple[dict, dict]:
    """
    3-Layer Back Hair Segmentation:
      - back_hair_veil (Z=10): broad central back-hair curtain with generous soft overlap tucked behind side wings
      - back_hair_l / back_hair_r (Z=12, 13): smooth quadratic valley-traced outer back wings + floating wisps
    """
    H, W = back_hair_rgba.shape[:2]
    yy, xx = np.mgrid[0:H, 0:W]
    bh_a = back_hair_rgba[:, :, 3].astype(np.float32) / 255.0
    bh_rgb = back_hair_rgba[:, :, :3]
    bh_ys, bh_xs = np.where(bh_a > 0.25)
    if len(bh_ys) < 100:
        empty = np.zeros_like(back_hair_rgba)
        return {"back_hair_veil": back_hair_rgba, "back_hair_l": empty, "back_hair_r": empty}, {}

    bh_bot_y = int(np.max(bh_ys))
    bh_root_y = max(int(np.min(bh_ys)) + int(round(20 * scale)), int(round(eye_y - eye_sep * 0.58)))
    bh_cost = _build_hair_valley_cost(back_hair_rgba, scale)
    k3 = max(3, int(round(3 * scale)) | 1)

    back_seams = {}
    for side, sgn in (("l", -1.0), ("r", 1.0)):
        x_seed = float(np.clip(head_cx + sgn * (head_half_w * 1.48), 8, W - 9))
        x_targ = float(np.clip(head_cx + sgn * (head_half_w * 0.85), 8, W - 9))
        ys_b, px_b = _trace_hair_seam_up(
            bh_cost, x_seed, bh_bot_y - int(4 * scale), bh_root_y, x_targ,
            max(0, min(x_seed, x_targ) - 85 * scale), min(W - 1, max(x_seed, x_targ) + 85 * scale),
            scale, max_step=2, target_pull=0.06, smooth_w=0.65, curve_pow=1.25, poly_deg=2
        )
        back_seams[side] = _seam_to_row_lut(ys_b, px_b, H, float(px_b[0]), float(px_b[-1]))

    lut_bhl = back_seams["l"]
    lut_bhr = back_seams["r"]
    bh_tuck_main = 46.0 * scale
    bh_aa = 24.0 * scale
    bh_root_fade = np.clip((yy - (bh_root_y - 10.0 * scale)) / (85.0 * scale), 0.0, 1.0)

    m_back_l = bh_a * np.clip(((lut_bhl[:, None] + 10.0 * scale) - xx) / bh_aa, 0.0, 1.0) * bh_root_fade
    m_back_r = bh_a * np.clip((xx - (lut_bhr[:, None] - 10.0 * scale)) / bh_aa, 0.0, 1.0) * bh_root_fade

    bh_center_spatial = (
        np.clip((xx - (lut_bhl[:, None] - bh_tuck_main)) / bh_aa, 0.0, 1.0)
        * np.clip(((lut_bhr[:, None] + bh_tuck_main) - xx) / bh_aa, 0.0, 1.0)
    )
    m_back_main_raw = bh_a * np.maximum(1.0 - bh_root_fade, bh_center_spatial)
    bm_bin = largest_component((m_back_main_raw > 0.15).astype(np.uint8))
    m_back_main = m_back_main_raw * smooth_mask(cv2.dilate(bm_bin, np.ones((k3, k3), np.uint8)).astype(np.float32), k3)

    def _pack_rgba(a_f: np.ndarray) -> np.ndarray:
        return np.dstack([bh_rgb, np.clip(a_f * 255.0, 0, 255).astype(np.uint8)])

    back_layers = {
        "back_hair_veil": _pack_rgba(m_back_main),
        "back_hair_l": _pack_rgba(m_back_l),
        "back_hair_r": _pack_rgba(m_back_r),
    }
    back_meta = {
        "back_hair_veil": _measure_lock_root_tip(m_back_main, scale, [head_cx, float(bh_root_y)], [head_cx, float(bh_bot_y)]),
        "back_hair_l": _measure_lock_root_tip(m_back_l, scale, [head_cx - head_half_w * 0.9, float(bh_root_y)], [head_cx - head_half_w * 1.6, float(bh_bot_y)]),
        "back_hair_r": _measure_lock_root_tip(m_back_r, scale, [head_cx + head_half_w * 0.9, float(bh_root_y)], [head_cx + head_half_w * 1.6, float(bh_bot_y)]),
    }
    print(f"  Segmented back hair: 3 layers (back_hair_veil + back_hair_l + back_hair_r, root_y={bh_root_y})")
    return back_layers, back_meta


# ---------------------------------------------------------------------------
# 6. Automatic Ear-Cheek Seam Detector & Clean Head/Ear Splitter
# ---------------------------------------------------------------------------

def detect_ear_seam(head_mask_bin: np.ndarray, head_cx: float, eye_y: float,
                    chin_y: float, eye_sep: float, head_half_w: float,
                    scale: float = 1.0) -> dict:
    """
    Trace the bald-head silhouette on left and right sides to find the exact
    upper temple-to-ear notch (y_top) and lower earlobe-to-jaw notch (y_bot),
    then construct a smooth monotonic cheek curve cleanly separating the full
    ear from face_base (zero ear stumps left on cheeks!).
    """
    H, W = head_mask_bin.shape
    cx_i = int(round(head_cx))
    step = max(2, int(round(4 * scale)))
    y_search0 = max(2, int(eye_y - eye_sep * 0.30))
    y_search1 = min(H - step - 1, int(chin_y - eye_sep * 0.14))

    res = {}
    for side in ("l", "r"):
        edges = {}
        for y in range(y_search0, y_search1 + 1):
            row = head_mask_bin[y]
            if side == "l":
                xs = np.where(row[:cx_i] > 0)[0]
                if len(xs) > 0:
                    edges[y] = int(xs[0])
            else:
                xs = np.where(row[cx_i:] > 0)[0]
                if len(xs) > 0:
                    edges[y] = int(cx_i + xs[-1])

        ys_sorted = sorted(edges.keys())
        y_top_fb = int(eye_y - eye_sep * 0.14)
        y_bot_fb = int(eye_y + eye_sep * 0.50)

        y_top = y_top_fb
        y_bot = y_bot_fb

        if len(ys_sorted) > int(20 * scale):
            # Find outward protrusion start (y_top): temple steps outward sharply into top of ear
            top_scan_lo = int(eye_y - eye_sep * 0.24)
            top_scan_hi = int(eye_y + eye_sep * 0.14)
            best_jump_out = 0.0
            for y in range(top_scan_lo, top_scan_hi):
                if y in edges and (y + step) in edges:
                    jump = (edges[y] - edges[y + step]) if side == "l" else (edges[y + step] - edges[y])
                    if jump >= 4.0 * scale and jump > best_jump_out:
                        best_jump_out = jump
                        y_top = y
                        if jump >= 7.0 * scale:
                            break

            # Find inward step after earlobe (y_bot): earlobe steps sharply inward back onto jaw
            bot_scan_lo = max(y_top + int(eye_sep * 0.25), int(eye_y + eye_sep * 0.20))
            bot_scan_hi = min(y_search1 - step, int(chin_y - eye_sep * 0.18))
            best_jump_in = 0.0
            for y in range(bot_scan_lo, bot_scan_hi):
                if y in edges and (y + step) in edges:
                    jump = (edges[y + step] - edges[y]) if side == "l" else (edges[y] - edges[y + step])
                    if jump >= 4.0 * scale and jump > best_jump_in:
                        best_jump_in = jump
                        y_bot = y + int(round(3 * scale))

        x_top = float(edges.get(y_top, head_cx - head_half_w if side == "l" else head_cx + head_half_w))
        x_bot = float(edges.get(y_bot + int(round(2 * scale)), edges.get(y_bot, head_cx - head_half_w * 0.75 if side == "l" else head_cx + head_half_w * 0.75)))

        # Build per-row cheek seam x(y) smoothly connecting (x_top, y_top) -> (x_bot, y_bot)
        seam_x = {}
        span = max(y_bot - y_top, 1)
        pad_y = int(round(4 * scale))
        for y in range(max(0, y_top - pad_y), min(H, y_bot + pad_y + 1)):
            t = np.clip((y - y_top) / float(span), 0.0, 1.0)
            bow = 2.0 * scale * math.sin(t * math.pi)
            xv = x_top * (1.0 - t) + x_bot * t + (-bow if side == "l" else bow)
            seam_x[y] = xv

        y_mid = 0.5 * (y_top + y_bot)
        x_mid = float(seam_x.get(int(round(y_mid)), 0.5 * (x_top + x_bot)))
        res[side] = {
            "y_top": int(y_top),
            "y_bot": int(y_bot),
            "x_top": float(x_top),
            "x_bot": float(x_bot),
            "seam_x": seam_x,
            "pivot": [round(x_mid, 2), round(float(y_mid), 2)],
        }
    return res


# ---------------------------------------------------------------------------
# 7. Full Upper-Body Macro Layer Extraction (Crisp 2x High-Res + Part Extensions)
# ---------------------------------------------------------------------------

def run_extraction(project_dir: str, canvas_scale: float | None = None, target_height: int = 4096):
    proj = Path(project_dir)
    std_dir = proj / "standardized"
    peel_dir = proj / "peels"
    out_dir = proj / "layers"
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"Loading master portrait and peel passes (target_height={target_height}, scale_override={canvas_scale})...")
    master = np.array(Image.open(std_dir / "master_upper.png").convert("RGB"))
    face_crop = np.array(Image.open(std_dir / "face_crop.png").convert("RGB"))
    with open(std_dir / "crop_meta.json", "r", encoding="utf-8") as f:
        crop_meta = json.load(f)
    crop_box_1x = tuple(crop_meta["face_crop_box"])

    bald = np.array(Image.open(peel_dir / "bald_head.png").convert("RGB"))
    body_neck = np.array(Image.open(peel_dir / "body_neck.png").convert("RGB"))
    back_hair_raw = np.array(Image.open(peel_dir / "back_hair_veil.png").convert("RGB"))
    front_hair_raw = np.array(Image.open(peel_dir / "front_hair.png").convert("RGB"))
    face_blank = np.array(Image.open(peel_dir / "face_blank.png").convert("RGB"))
    face_irises = np.array(Image.open(peel_dir / "face_irises.png").convert("RGB"))
    face_mouth_open = np.array(Image.open(peel_dir / "face_mouth_open.png").convert("RGB"))
    halo_path = peel_dir / "halo.png"
    has_halo = halo_path.exists()

    H0, W0 = master.shape[:2]
    bg_rgb, key_mode = sample_bg_color(master)
    print(f"Base master size: {W0}x{H0}, auto chroma key: {key_mode.upper()} {bg_rgb.round(1)}")

    torso_mask = np.zeros((H0, W0), dtype=np.uint8)
    torso_mask[int(H0 * 0.58):, int(W0 * 0.25):int(W0 * 0.75)] = 1
    top_mask = np.zeros((H0, W0), dtype=np.uint8)
    top_mask[int(H0 * 0.10):int(H0 * 0.40), int(W0 * 0.20):int(W0 * 0.80)] = 1

    bald, s_bald = align_to_reference(bald, master, torso_mask)
    body_neck, s_body = align_to_reference(body_neck, master, torso_mask)
    back_hair_raw, s_back = align_to_reference(back_hair_raw, master, top_mask, max_shift=3.0)
    front_hair_raw, s_front = align_to_reference(front_hair_raw, master, top_mask)
    print(f"Macro alignments: bald={s_bald}, body={s_body}, back_hair={s_back}, front_hair={s_front}")

    # Chroma-key cleanly at native peel resolution BEFORE upscaling (zero green/magenta Lanczos ringing!)
    master_rgba_1x = chroma_key_rgba(master, bg_rgb, key_mode)
    bald_rgba_1x = chroma_key_rgba(bald, bg_rgb, key_mode)
    body_neck_rgba_1x = chroma_key_rgba(body_neck, bg_rgb, key_mode)
    back_hair_rgba_1x = chroma_key_rgba(back_hair_raw, bg_rgb, key_mode)
    front_hair_rgba_1x = chroma_key_rgba(front_hair_raw, bg_rgb, key_mode)

    halo_rgba_1x = None
    if has_halo:
        halo_raw = np.array(Image.open(halo_path).convert("RGB"))
        h_bg, h_mode = sample_bg_color(halo_raw)
        halo_mask_align = np.zeros((H0, W0), dtype=np.uint8)
        halo_mask_align[:int(H0 * 0.28), :] = 1
        halo_raw, s_halo = align_to_reference(halo_raw, master, halo_mask_align)
        print(f"Halo alignment: {s_halo} (key: {h_mode})")
        halo_rgba_1x = chroma_key_rgba(
            halo_raw, h_bg, h_mode,
            low_dist=40.0, high_dist=112.0, min_component_area=12, preserve_glow=True
        )

    # Upscale macro RGBA layers progressively to 4K (e.g. 864x1152 -> 3072x4096) BEFORE segmentation!
    if canvas_scale is not None:
        s = max(1.0, float(canvas_scale))
        target_w, target_h = int(round(W0 * s)), int(round(H0 * s))
    elif target_height and target_height > H0:
        s = float(target_height) / float(H0)
        target_h = int(target_height)
        target_w = int(round(W0 * s))
    else:
        s = 1.0
        target_w, target_h = W0, H0

    if target_w > W0 or target_h > H0:
        print(f"Upscaling macro layers {s:.3f}x ({W0}x{H0} -> {target_w}x{target_h}) BEFORE segmentation...")
        master_rgba = upscale_rgba_crisp_anime(master_rgba_1x, target_size=(target_w, target_h), preserve_glow=False)
        bald_rgba = upscale_rgba_crisp_anime(bald_rgba_1x, target_size=(target_w, target_h), preserve_glow=False)
        body_neck_rgba = upscale_rgba_crisp_anime(body_neck_rgba_1x, target_size=(target_w, target_h), preserve_glow=False)
        back_hair_rgba = upscale_rgba_crisp_anime(back_hair_rgba_1x, target_size=(target_w, target_h), preserve_glow=False)
        front_hair_rgba = upscale_rgba_crisp_anime(front_hair_rgba_1x, target_size=(target_w, target_h), preserve_glow=False)
        halo_rgba = upscale_rgba_crisp_anime(halo_rgba_1x, target_size=(target_w, target_h), preserve_glow=True) if halo_rgba_1x is not None else None
    else:
        master_rgba = master_rgba_1x
        bald_rgba = bald_rgba_1x
        body_neck_rgba = body_neck_rgba_1x
        back_hair_rgba = back_hair_rgba_1x
        front_hair_rgba = front_hair_rgba_1x
        halo_rgba = halo_rgba_1x

    H, W = master_rgba.shape[:2]
    crop_box = (
        int(round(crop_box_1x[0] * s)),
        int(round(crop_box_1x[1] * s)),
        int(round(crop_box_1x[2] * s)),
        int(round(crop_box_1x[3] * s)),
    )
    cx0, cy0, cx1, cy1 = crop_box
    print(f"Working canvas: {W}x{H}, face_crop_box={crop_box} (target {cx1-cx0}x{cy1-cy0} vs native face_crop {face_crop.shape[1]}x{face_crop.shape[0]})")

    # Helper for odd morphological kernel sizes scaled cleanly by s
    def _kodd(base_k: int) -> int:
        return max(3, int(round(base_k * s)) | 1)

    bald_roi = bald_rgba[cy0:cy1, cx0:cx1]
    if (bald_roi.shape[1], bald_roi.shape[0]) == (face_crop.shape[1], face_crop.shape[0]):
        bald_crop = bald_roi[:, :, :3].copy()
        bald_crop_alpha = bald_roi[:, :, 3].astype(np.float32) / 255.0
    else:
        bald_crop = cv2.resize(bald_roi[:, :, :3], (face_crop.shape[1], face_crop.shape[0]), interpolation=cv2.INTER_LANCZOS4)
        bald_crop_alpha = cv2.resize(bald_roi[:, :, 3].astype(np.float32) / 255.0, (face_crop.shape[1], face_crop.shape[0]), interpolation=cv2.INTER_LINEAR)

    print("Extracting native high-res Eyes, Lashes (with tapered wings), Brows, Nose, and Mouth layers...")
    face_kit_hr, face_blank_no_nose_hr, face_lm_hr = extract_face_kit(
        face_crop, face_blank, face_irises, face_mouth_open, bald_crop, bald_crop_alpha
    )

    sx = (cx1 - cx0) / float(face_crop.shape[1])
    sy = (cy1 - cy0) / float(face_crop.shape[0])

    def fc_to_master(pt):
        return [cx0 + pt[0] * sx, cy0 + pt[1] * sy]

    lm_master = {
        "canvas_size": [W, H],
        "resolution_scale": round(W / 864.0, 3),
        "key_mode": key_mode,
        "eyes": {},
        "nose": fc_to_master(face_lm_hr["nose"]),
        "mouth_closed_center": fc_to_master(face_lm_hr["mouth_closed_center"]),
        "mouth_open_center": fc_to_master(face_lm_hr["mouth_open_center"]),
        "mouth_open_size": [face_lm_hr["mouth_open_size"][0] * sx,
                            face_lm_hr["mouth_open_size"][1] * sy],
    }
    for side_k in ("l", "r"):
        e = face_lm_hr["eyes"][side_k]
        lm_master["eyes"][side_k] = {
            "iris_center": fc_to_master(e["iris_center"]),
            "iris_radius": e["iris_radius"] * sx,
            "sclera_center": fc_to_master(e["sclera_center"]),
            "sclera_half_w": e["sclera_half_w"] * sx,
            "sclera_half_h": e["sclera_half_h"] * sy,
            "lash_top_y": cy0 + e["lash_top_y"] * sy,
            "lash_bot_y": cy0 + e["lash_bot_y"] * sy,
            "brow_center": fc_to_master(e["brow_center"]),
        }

    head_cx = (lm_master["eyes"]["l"]["iris_center"][0] + lm_master["eyes"]["r"]["iris_center"][0]) * 0.5
    eye_y = (lm_master["eyes"]["l"]["iris_center"][1] + lm_master["eyes"]["r"]["iris_center"][1]) * 0.5
    mouth_y = lm_master["mouth_closed_center"][1]
    eye_sep = abs(lm_master["eyes"]["r"]["iris_center"][0] - lm_master["eyes"]["l"]["iris_center"][0])

    # Choker-proof Exact Chin Y detection on upscaled bald head:
    # Scans downward from chin skin to find the FIRST dip trough (ignores darker chokers/collars below!)
    bald_hi_rgb = bald_rgba[:, :, :3]
    col_x = int(round(head_cx))
    r_chin = max(4, int(round(6 * s)))
    chin_y0 = int(mouth_y + eye_sep * 0.14)
    chin_y1 = int(mouth_y + eye_sep * 0.54)
    col_gray = cv2.cvtColor(bald_hi_rgb[chin_y0:chin_y1, max(0, col_x - r_chin):min(W, col_x + r_chin)], cv2.COLOR_RGB2GRAY)
    prof_chin = np.mean(col_gray, axis=1).astype(np.float32)
    chin_skin_base = float(np.percentile(prof_chin[:max(4, len(prof_chin) // 4)], 80))
    chin_idx = int(np.argmin(prof_chin))
    dip_thresh = chin_skin_base - 18.0
    in_dip = False
    best_i = 0
    best_v = 1e9
    max_dip_span = max(6, int(round(8.0 * s)))
    dip_start_i = 0
    for i, val_i in enumerate(prof_chin):
        if not in_dip:
            if val_i < dip_thresh:
                in_dip = True
                dip_start_i = i
                best_i = i
                best_v = float(val_i)
        else:
            if val_i < best_v:
                best_v = float(val_i)
                best_i = i
            elif (val_i >= best_v + 6.0) or ((i - dip_start_i) >= max_dip_span):
                chin_idx = best_i
                break
    else:
        if in_dip:
            chin_idx = best_i
    chin_y = float(chin_y0 + chin_idx)

    # Accurate Neck Skin & Collar/Choker Neckline Y detection
    bn_a = body_neck_rgba[:, :, 3].astype(np.float32) / 255.0
    bn_rgb = body_neck_rgba[:, :, :3]
    bn_skin = detect_skin_mask(bn_rgb, bn_a)

    r_col = max(6, int(round(10 * s)))
    collar_y0 = int(chin_y + 6 * s)
    collar_y1 = min(H - 1, int(chin_y + eye_sep * 0.92))
    skin_strip = np.mean(bn_skin[collar_y0:collar_y1, max(0, col_x - r_col):min(W, col_x + r_col)], axis=1)
    non_skin_hits = np.where(skin_strip < 0.45)[0]
    collar_y = float(collar_y0 + (int(non_skin_hits[0]) if len(non_skin_hits) > 0 else int(eye_sep * 0.40)))
    print(f"Detected head_cx={head_cx:.1f}, eye_y={eye_y:.1f}, mouth_y={mouth_y:.1f}, chin_y={chin_y:.1f}, collar_y={collar_y:.1f}")

    # ------------------------------------------------------------------
    # 7A. Clean Head + Smooth Extended Ear Separation WITH Outline Continuation
    # ------------------------------------------------------------------
    bald_fg = bald_rgba[:, :, 3] > 24
    yy, xx = np.mgrid[0:H, 0:W]

    head_mask_bin = (bald_fg & (yy <= chin_y + 5 * s) & (np.abs(xx - head_cx) < eye_sep * 1.45)).astype(np.uint8)
    neck_half_w = int(eye_sep * 0.50)
    jaw_xs_list, jaw_ys_list = [], []
    jaw_choker_cap = int(collar_y - 3 * s) if collar_y > chin_y + 5 * s else int(chin_y + 5 * s)
    for x in range(max(0, int(head_cx - neck_half_w)), min(W, int(head_cx + neck_half_w))):
        dx_abs = abs(x - head_cx)
        dx_base = dx_abs / s
        y_expected = chin_y - (0.0045 * (dx_base ** 2) + 0.28 * dx_base) * s
        ys0 = max(int(mouth_y + 8 * s), int(y_expected - 14 * s))
        ys1 = min(int(chin_y + 4 * s), int(y_expected + 11 * s), jaw_choker_cap)
        if ys1 > ys0:
            col_l = 0.299 * bald_hi_rgb[ys0:ys1, x, 0] + 0.587 * bald_hi_rgb[ys0:ys1, x, 1] + 0.114 * bald_hi_rgb[ys0:ys1, x, 2]
            jaw_y = ys0 + int(np.argmin(col_l)) + max(1, int(round(1.1 * s)))
            jaw_xs_list.append(x)
            jaw_ys_list.append(jaw_y)
    # Smooth the traced jawline with a 1D median filter to eliminate pixel notches near chin!
    med_r = max(3, int(round(3 * s)))
    if len(jaw_ys_list) >= med_r * 2 + 1:
        n_j = len(jaw_ys_list)
        jaw_ys_smooth = [int(np.median(jaw_ys_list[max(0, i - med_r):min(n_j, i + med_r + 1)])) for i in range(n_j)]
        for x, jy in zip(jaw_xs_list, jaw_ys_smooth):
            head_mask_bin[jy:, x] = 0
    for x in range(0, W):
        dx_abs = abs(x - head_cx)
        if dx_abs >= neck_half_w:
            y_cut = chin_y - 0.55 * (dx_abs - neck_half_w) - 22.0 * s
            head_mask_bin[max(0, int(y_cut)):, x] = 0
    head_mask_bin = fill_holes(largest_component(head_mask_bin))

    forehead_y = max(0, int(eye_y - eye_sep * 0.45))
    forehead_xs = np.where(head_mask_bin[forehead_y, :] > 0)[0]
    head_half_w = (float(forehead_xs[-1] - forehead_xs[0]) * 0.5) if len(forehead_xs) > 20 else eye_sep * 0.92
    head_top_y = float(np.min(np.where(head_mask_bin > 0)[0]))
    head_cy = (head_top_y + chin_y) * 0.5

    # Trace exact ear-to-cheek seam contour on both sides
    ear_seams = detect_ear_seam(head_mask_bin, head_cx, eye_y, chin_y, eye_sep, head_half_w, scale=s)
    print(f"Ear seams: L y=[{ear_seams['l']['y_top']}..{ear_seams['l']['y_bot']}] pivot={ear_seams['l']['pivot']}, "
          f"R y=[{ear_seams['r']['y_top']}..{ear_seams['r']['y_bot']}] pivot={ear_seams['r']['pivot']}")

    face_oval_bin = head_mask_bin.copy()
    ear_l_mask = np.zeros((H, W), dtype=np.float32)
    ear_r_mask = np.zeros((H, W), dtype=np.float32)
    ear_l_inward_w = np.zeros((H, W), dtype=np.float32)
    ear_r_inward_w = np.zeros((H, W), dtype=np.float32)
    cheek_seam_stroke = np.zeros((H, W), dtype=np.float32)

    # Generous inward ear skin tuck (+44px at 2x >= +36px spec!) anchored to exact ear helix/lobe junctions!
    tuck_px = 22.0 * s
    feather_px = 4.5 * s
    pad_y_seam = int(round(4 * s))
    bald_hi_lum = cv2.cvtColor(bald_hi_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    ear_ink_anchors = {}

    for side, ear_m, in_w in (("l", ear_l_mask, ear_l_inward_w), ("r", ear_r_mask, ear_r_inward_w)):
        es = ear_seams[side]
        y_t, y_b = es["y_top"], es["y_bot"]
        ear_out_dir = -1.0 if side == "l" else 1.0

        # Trace EXACT top of ear helix & bottom of earlobe by probing protruding ear zone 7..14*s OUTSIDE seam!
        # (Temple skin is strictly inside the seam, so only the protruding ear exists at d = -7*s..-14*s!)
        ear_top_ink_y, ear_bot_ink_y = float(y_t), float(y_b)
        ear_top_ink_x, ear_bot_ink_x = float(es["x_top"]), float(es["x_bot"])
        protrude_ys = []
        for y_scan in range(max(0, y_t - int(round(4 * s))), min(H, y_b + int(round(4 * s)))):
            if y_scan not in es["seam_x"]:
                continue
            sx_v = float(es["seam_x"][y_scan])
            xa = int(round(sx_v + ear_out_dir * (6.5 * s)))
            xb = int(round(sx_v + ear_out_dir * (14.0 * s)))
            x_lo_s, x_hi_s = max(0, min(xa, xb)), min(W, max(xa, xb) + 1)
            if x_hi_s > x_lo_s and np.any(head_mask_bin[y_scan, x_lo_s:x_hi_s] > 0):
                protrude_ys.append(y_scan)
        if len(protrude_ys) >= int(10 * s):
            # Ear helix arch peaks around protrude_ys[0], curving gently down into cheek seam (~+3*s lower at seam)
            ear_top_ink_y = float(protrude_ys[0]) + 3.5 * s
            ear_bot_ink_y = float(protrude_ys[-1]) + 1.5 * s
            ear_top_ink_x = float(es["seam_x"].get(int(round(ear_top_ink_y)), es["x_top"]))
            ear_bot_ink_x = float(es["seam_x"].get(int(round(ear_bot_ink_y)), es["x_bot"]))
        ear_ink_anchors[side] = {
            "top": (ear_top_ink_x, ear_top_ink_y),
            "bot": (ear_bot_ink_x, ear_bot_ink_y),
        }

        seam_pts = []
        for y in sorted(es["seam_x"].keys()):
            sx_val = float(es["seam_x"][y])
            if side == "l":
                if y_t <= y <= y_b:
                    face_oval_bin[y, :int(round(sx_val))] = 0
                if (y_t - pad_y_seam) <= y <= (y_b + pad_y_seam):
                    seam_pts.append([int(round(sx_val + 0.5 * s)), y])
                inward_dist = xx[y] - sx_val
            else:
                if y_t <= y <= y_b:
                    face_oval_bin[y, int(round(sx_val)) + 1:] = 0
                if (y_t - pad_y_seam) <= y <= (y_b + pad_y_seam):
                    seam_pts.append([int(round(sx_val - 0.5 * s)), y])
                inward_dist = sx_val - xx[y]

            # Smooth curved upper & lower tuck envelope anchored directly to actual ear helix & earlobe!
            # Outside the ear seam (inward_dist < -2*s): full ear silhouette; crossing into tuck (inward_dist >= -2*s):
            # smoothly hugs the ear helix insertion curve (ZERO flat pale tab above ear!).
            d_eff = np.maximum(0.0, inward_dist + 2.0 * s)
            y_tuck_top = (ear_top_ink_y - 1.5 * s) + 0.16 * d_eff + 0.0014 * (d_eff ** 2) / max(s, 1.0)
            y_tuck_bot = (ear_bot_ink_y + 1.0 * s) - 0.16 * d_eff - 0.0014 * (d_eff ** 2) / max(s, 1.0)
            in_tuck_blend = np.clip((inward_dist + 3.0 * s) / (2.5 * s), 0.0, 1.0)
            vert_tuck = (
                np.clip((y - y_tuck_top) / max(1.6 * s, 1.2), 0.0, 1.0)
                * np.clip((y_tuck_bot - y) / max(1.6 * s, 1.2), 0.0, 1.0)
            )
            vert_outer = (
                np.clip((y - (ear_top_ink_y - 8.0 * s)) / max(2.0 * s, 1.2), 0.0, 1.0)
                * np.clip(((ear_bot_ink_y + 6.0 * s) - y) / max(2.0 * s, 1.2), 0.0, 1.0)
            )
            vert_ramp = vert_outer * (1.0 - in_tuck_blend) + vert_tuck * in_tuck_blend
            tuck_ramp = np.clip((tuck_px - inward_dist) / feather_px, 0.0, 1.0)
            ear_m[y] = np.where(head_mask_bin[y] > 0, tuck_ramp * vert_ramp, 0.0)
            in_w[y] = np.clip((inward_dist + 2.2 * s) / (3.2 * s), 0.0, 1.0)
        if len(seam_pts) >= 2:
            stroke_u8 = np.zeros((H, W), dtype=np.uint8)
            cv2.polylines(
                stroke_u8, [np.array(seam_pts, dtype=np.int32)], False, 255,
                thickness=max(1, int(round(1.1 * s))), lineType=cv2.LINE_AA
            )
            cheek_seam_stroke = np.maximum(cheek_seam_stroke, stroke_u8.astype(np.float32) / 255.0)

    face_oval_bin = fill_holes(largest_component(face_oval_bin))

    # Sample authentic warm-brown jawline outline color right below earlobe
    jaw_sample_y0 = min(H - 5, max(ear_seams["l"]["y_bot"], ear_seams["r"]["y_bot"]) + int(round(6 * s)))
    jaw_sample_y1 = min(H - 1, int(chin_y) - int(round(4 * s)))
    face_edge_ring = (face_oval_bin > 0) & (cv2.erode(face_oval_bin, np.ones((_kodd(3), _kodd(3)), np.uint8)) == 0)
    jaw_edge_px = face_edge_ring & (yy >= jaw_sample_y0) & (yy <= jaw_sample_y1)
    bald_rgb_clean = bald_rgba[:, :, :3].copy()
    if np.any(jaw_edge_px):
        jaw_cols = bald_rgb_clean[jaw_edge_px]
        jaw_lums = 0.299 * jaw_cols[:, 0] + 0.587 * jaw_cols[:, 1] + 0.114 * jaw_cols[:, 2]
        mid_jaw = jaw_cols[(jaw_lums >= np.percentile(jaw_lums, 20)) & (jaw_lums <= np.percentile(jaw_lums, 65))]
        jaw_line_col = np.median(mid_jaw, axis=0).astype(np.float32) if len(mid_jaw) > 0 else np.array([138.0, 108.0, 102.0], dtype=np.float32)
        dark_jaw = jaw_cols[jaw_lums <= np.percentile(jaw_lums, 25)]
        ear_outline_col = np.median(dark_jaw, axis=0).astype(np.float32) if len(dark_jaw) > 0 else (jaw_line_col * 0.65)
    else:
        jaw_line_col = np.array([138.0, 108.0, 102.0], dtype=np.float32)
        ear_outline_col = np.array([86.0, 62.0, 56.0], dtype=np.float32)

    # Featureless Clean Face Base (1:1 native face_blank_no_nose_hr at 2x — zero downscale blur!)
    if (cx1 - cx0, cy1 - cy0) == (face_blank_no_nose_hr.shape[1], face_blank_no_nose_hr.shape[0]):
        face_blank_master = face_blank_no_nose_hr
    else:
        interp_fb = cv2.INTER_AREA if (cx1 - cx0) < face_blank_no_nose_hr.shape[1] else cv2.INTER_LANCZOS4
        face_blank_master = cv2.resize(face_blank_no_nose_hr, (cx1 - cx0, cy1 - cy0), interpolation=interp_fb)
    face_rgb = bald_rgb_clean.copy()

    # Generous central facial-feature replacement zone (covers eyes, inner corners, nose, mouth)
    face_clean_zone = np.zeros((H, W), dtype=np.float32)
    for side_k in ("l", "r"):
        e = lm_master["eyes"][side_k]
        ecx, ecy = e["iris_center"]
        er = e["iris_radius"]
        ell = (((xx - ecx) / (er * 2.75)) ** 2 + ((yy - (ecy + s)) / (er * 1.65)) ** 2)
        face_clean_zone = np.maximum(face_clean_zone, np.clip((1.08 - ell) / 0.26, 0.0, 1.0))
    ncx, ncy = lm_master["nose"]
    mcx, mcy = lm_master["mouth_closed_center"]
    nm_ell = (((xx - head_cx) / (eye_sep * 0.62)) ** 2 + ((yy - (eye_y + mcy) * 0.52) / (eye_sep * 0.72)) ** 2)
    face_clean_zone = np.maximum(face_clean_zone, np.clip((1.08 - nm_ell) / 0.26, 0.0, 1.0))

    fb_canvas = face_rgb.copy()
    fb_canvas[cy0:cy1, cx0:cx1] = face_blank_master
    cheek_patch = fb_canvas[int(eye_y + eye_sep * 0.22):int(eye_y + eye_sep * 0.40),
                            int(head_cx - eye_sep * 0.40):int(head_cx + eye_sep * 0.40)]
    skin_ref = np.median(cheek_patch.reshape(-1, 3), axis=0).astype(np.float32)
    fb_dist_skin = np.linalg.norm(fb_canvas.astype(np.float32) - skin_ref[None, None, :], axis=2)
    fb_is_skin = np.clip((55.0 - fb_dist_skin) / 16.0, 0.0, 1.0)
    blend_w = smooth_mask(face_clean_zone * fb_is_skin, _kodd(7))[:, :, None]
    face_rgb = np.clip(
        face_rgb.astype(np.float32) * (1.0 - blend_w) + fb_canvas.astype(np.float32) * blend_w,
        0, 255
    ).astype(np.uint8)

    # Clean any dark leftover brow/eye/nose remnants on interior of face_base (keeping soft blush untouched!)
    face_lum = cv2.cvtColor(face_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    skin_lum_ref = float(0.299 * skin_ref[0] + 0.587 * skin_ref[1] + 0.114 * skin_ref[2])
    interior_eroded = cv2.erode(face_oval_bin, np.ones((_kodd(15), _kodd(15)), np.uint8))
    dark_remnants = (
        (interior_eroded > 0)
        & (yy >= eye_y - eye_sep * 0.70) & (yy <= mouth_y + 24 * s)
        & ((skin_lum_ref - face_lum) > 14.0)
    ).astype(np.uint8)
    is_blush = (face_rgb[:, :, 0].astype(np.float32) > skin_ref[0] - 12.0) & (face_lum > skin_lum_ref - 22.0)
    dark_remnants[is_blush] = 0
    if np.sum(dark_remnants) > 0:
        dark_remnants = cv2.dilate(dark_remnants, np.ones((_kodd(9), _kodd(9)), np.uint8))
        face_rgb = _inpaint_roi(face_rgb, dark_remnants * 255, max(5, int(round(9 * s))))

    # Clean any dark ear-junction shadow/cartilage pixels strictly within the ear-cut Y range [y_t..y_b]
    ear_y_gate = (
        ((xx < head_cx) & (yy >= ear_seams["l"]["y_top"] + int(s)) & (yy <= ear_seams["l"]["y_bot"] - int(s)))
        | ((xx >= head_cx) & (yy >= ear_seams["r"]["y_top"] + int(s)) & (yy <= ear_seams["r"]["y_bot"] - int(s)))
    )
    seam_band = (cv2.dilate((cheek_seam_stroke > 0.05).astype(np.uint8), np.ones((_kodd(15), _kodd(15)), np.uint8)) > 0) & (face_oval_bin > 0) & ear_y_gate
    face_rgb_no_stroke = face_rgb.copy()
    if np.any(seam_band):
        face_lum_now = cv2.cvtColor(face_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
        seam_dirty = seam_band & (
            (face_lum_now < skin_lum_ref - 6.0)
            | ((face_rgb[:, :, 0].astype(np.float32) - face_rgb[:, :, 1].astype(np.float32)) > 19.0)
        )
        if np.any(seam_dirty):
            clean_skin_interior = (cv2.erode(face_oval_bin, np.ones((_kodd(7), _kodd(7)), np.uint8)) > 0) & (~seam_dirty)
            work_rgb = np.where(clean_skin_interior[:, :, None], face_rgb, skin_ref[None, None, :].astype(np.uint8))
            inpaint_m = (cv2.dilate(seam_dirty.astype(np.uint8), np.ones((_kodd(5), _kodd(5)), np.uint8)) > 0) & (face_oval_bin > 0) & ear_y_gate
            repaired = _inpaint_roi(work_rgb, inpaint_m.astype(np.uint8) * 255, max(5, int(round(9 * s))))
            face_rgb_no_stroke = np.where(inpaint_m[:, :, None], repaired, face_rgb)
            face_rgb = face_rgb_no_stroke.copy()
        st_w = (cheek_seam_stroke * (face_oval_bin > 0).astype(np.float32) * ear_y_gate.astype(np.float32))[:, :, None] * 0.78
        face_rgb = np.clip(
            face_rgb.astype(np.float32) * (1.0 - st_w) + jaw_line_col[None, None, :] * st_w,
            0, 255
        ).astype(np.uint8)

    face_alpha = bald_rgba[:, :, 3].astype(np.float32) / 255.0
    face_oval_soft = smooth_mask(face_oval_bin.astype(np.float32), _kodd(3))
    face_a_final = np.where(
        cv2.dilate((cheek_seam_stroke > 0.05).astype(np.uint8), np.ones((_kodd(7), _kodd(7)), np.uint8)) > 0,
        face_alpha * face_oval_soft,
        face_alpha * face_oval_bin.astype(np.float32),
    )
    face_base_rgba = np.dstack([
        face_rgb,
        np.clip(face_a_final * 255.0, 0, 255).astype(np.uint8)
    ])

    # Build extended ear layers with spotless inward skin tuck + clean tapered upper/lower ear outline continuation!
    ear_skin_fill = np.where((face_oval_bin > 0)[:, :, None], face_rgb_no_stroke, skin_ref[None, None, :].astype(np.uint8))
    ear_rgba_map = {}
    for side, ear_m, in_w in (("l", ear_l_mask, ear_l_inward_w), ("r", ear_r_mask, ear_r_inward_w)):
        es = ear_seams[side]
        inward_dir = 1.0 if side == "l" else -1.0
        e_rgb = np.clip(
            bald_rgb_clean.astype(np.float32) * (1.0 - in_w[:, :, None])
            + ear_skin_fill.astype(np.float32) * in_w[:, :, None],
            0, 255
        ).astype(np.uint8)
        e_a = np.clip(face_alpha * ear_m, 0.0, 1.0)

        # Clean upper & lower ear outline continuations anchored EXACTLY to ear helix & earlobe ink junctions!
        n_ec = 20
        d_vals = np.linspace(-2.0 * s, 16.5 * s, n_ec)
        t_ec = np.linspace(0.0, 1.0, n_ec)
        d_eff = np.maximum(0.0, d_vals + 2.0 * s)
        top_ax, top_ay = ear_ink_anchors[side]["top"]
        bot_ax, bot_ay = ear_ink_anchors[side]["bot"]
        top_x = top_ax + inward_dir * d_vals
        top_y = (top_ay - 0.6 * s) + 0.16 * d_eff + 0.0014 * (d_eff ** 2) / max(s, 1.0)
        bot_x = bot_ax + inward_dir * d_vals
        bot_y = (bot_ay + 0.3 * s) - 0.16 * d_eff - 0.0014 * (d_eff ** 2) / max(s, 1.0)
        ec_hw = (1.00 * s) * (1.0 - 0.65 * t_ec) + 0.20 * s
        ec_op = 0.88 * np.power(np.clip(1.0 - t_ec, 0.0, 1.0), 0.80)

        e_a, e_rgb = paint_tapered_curve(
            e_a, e_rgb, np.column_stack([top_x, top_y]), ec_hw, ec_op, ear_outline_col, aa_px=0.95
        )
        e_a, e_rgb = paint_tapered_curve(
            e_a, e_rgb, np.column_stack([bot_x, bot_y]), ec_hw, ec_op, ear_outline_col, aa_px=0.95
        )
        ear_rgba_map[side] = np.dstack([e_rgb, np.clip(e_a * 255.0, 0, 255).astype(np.uint8)])

    ear_l_rgba = ear_rgba_map["l"]
    ear_r_rgba = ear_rgba_map["r"]

    # ------------------------------------------------------------------
    # 7B. Pro Live2D Extended Neck WITH Continuous Lineart vs Neck-Free Body Split
    #     - Upward +110px (at 2x) behind face_base WITH continuous tapered dark neck outlines!
    #     - Downward +80px (at 2x) & outward clavicle tuck behind body.png (ZERO shirt/collar bleed!)
    # ------------------------------------------------------------------
    # Sample upper_neck_rgb strictly ABOVE collar_y - 2*s (safe even with high lace chokers!)
    un_y0 = max(0, int(chin_y - 60 * s))
    un_y1 = min(H, max(un_y0 + int(round(12 * s)), min(int(chin_y + 12 * s), int(collar_y - 2 * s))))
    un_x0, un_x1 = max(0, int(head_cx - 18 * s)), min(W, int(head_cx + 18 * s))
    un_patch = bn_rgb[un_y0:un_y1, un_x0:un_x1]
    un_mask = bn_skin[un_y0:un_y1, un_x0:un_x1]
    upper_neck_rgb = np.median(un_patch[un_mask], axis=0).astype(np.uint8) if np.any(un_mask) else skin_ref.astype(np.uint8)
    bn_lab = cv2.cvtColor(bn_rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    neck_ref_lab = cv2.cvtColor(upper_neck_rgb.reshape(1, 1, 3), cv2.COLOR_RGB2LAB).astype(np.float32)[0, 0]
    neck_lab_dist = np.linalg.norm(bn_lab - neck_ref_lab[None, None, :], axis=2)

    is_neck_skin = (
        bn_skin
        & (neck_lab_dist < 26.0)
        & (np.abs(xx - head_cx) <= eye_sep * 0.68)
        & (yy <= collar_y + 10 * s)
    )
    neck_skin_bin = fill_holes(largest_component(is_neck_skin.astype(np.uint8)))
    center_ns_ys = np.where(neck_skin_bin[:, max(0, col_x - int(round(8 * s))):min(W, col_x + int(round(8 * s)))] > 0)[0]
    if len(center_ns_ys) > 0:
        collar_y = float(np.max(center_ns_ys))

    # Identify genuine clothing fabric (scaled erosion obliterates thin neck outline cleanly!)
    non_neck_fg = ((bn_a > 0.15) & (neck_skin_bin == 0)).astype(np.uint8)
    clothes_eroded = cv2.erode(non_neck_fg, np.ones((_kodd(5), _kodd(5)), np.uint8), iterations=1)
    num_cl, lbl_cl, st_cl, _ = cv2.connectedComponentsWithStats(clothes_eroded, connectivity=8)
    clothes_core = np.zeros_like(clothes_eroded)
    min_cl_area = int(round(200 * s * s))
    for idx in range(1, num_cl):
        if st_cl[idx, cv2.CC_STAT_AREA] >= min_cl_area:
            clothes_core[lbl_cl == idx] = 1

    body_keep = (cv2.dilate(clothes_core, np.ones((_kodd(7), _kodd(7)), np.uint8), iterations=1) > 0) & (bn_a > 0.04) & (neck_skin_bin == 0)
    body_a_final = bn_a * smooth_mask(body_keep.astype(np.float32), _kodd(3))
    outer_body_ring = cv2.dilate((bn_a < 0.95).astype(np.uint8), np.ones((_kodd(5), _kodd(5)), np.uint8)) > 0
    body_a_final = np.where(outer_body_ring & body_keep, bn_a, body_a_final)
    body_rgba = np.dstack([
        bn_rgb,
        np.clip(body_a_final * 255.0, 0, 255).astype(np.uint8)
    ])

    cl_ys, _ = np.where(clothes_core > 0)
    collar_shoulder_y = int(np.min(cl_ys)) if len(cl_ys) > 0 else int(collar_y - 45 * s)

    clothes_excl = cv2.dilate(clothes_core, np.ones((_kodd(5), _kodd(5)), np.uint8), iterations=1) > 0
    upper_neck_real = (
        (cv2.dilate(neck_skin_bin, np.ones((_kodd(9), _kodd(9)), np.uint8), iterations=1) > 0)
        & (bn_a > 0.05)
        & (yy < collar_shoulder_y + int(round(2 * s)))
        & (~clothes_excl)
    ).astype(np.uint8)

    # Generous downward (+40*s) & outward (+18*s) clavicle tuck computed on fast cropped ROI!
    bn_inside_safe = cv2.erode((bn_a > 0.55).astype(np.uint8), np.ones((_kodd(6), _kodd(6)), np.uint8), iterations=1) > 0
    down_ext_px = int(round(40 * s))
    side_ext_px = int(round(18 * s))
    dk_h = down_ext_px * 2 + 1
    dk_w = side_ext_px * 2 + 1
    down_kernel = np.zeros((dk_h, dk_w), dtype=np.uint8)
    ky, kx = np.mgrid[0:dk_h, 0:dk_w]
    down_ellipse = (
        (ky <= down_ext_px)
        & ((((down_ext_px - ky) / max(float(down_ext_px), 1.0)) ** 2
            + ((kx - side_ext_px) / max(float(side_ext_px), 1.0)) ** 2) <= 1.08)
    )
    down_kernel[down_ellipse] = 1
    ns_ys_all, ns_xs_all = np.where(neck_skin_bin > 0)
    dilated_neck = np.zeros_like(neck_skin_bin)
    if len(ns_xs_all) > 0:
        ry0 = max(0, int(ns_ys_all.min()) - 8)
        ry1 = min(H, int(ns_ys_all.max()) + down_ext_px + 12)
        rx0 = max(0, int(ns_xs_all.min()) - side_ext_px - 12)
        rx1 = min(W, int(ns_xs_all.max()) + side_ext_px + 12)
        dilated_neck[ry0:ry1, rx0:rx1] = cv2.dilate(neck_skin_bin[ry0:ry1, rx0:rx1], down_kernel, iterations=1)
    lower_tuck = (
        (dilated_neck > 0)
        & bn_inside_safe
        & (yy >= collar_shoulder_y)
        & (np.abs(xx - head_cx) <= eye_sep * 0.84)
    ).astype(np.uint8)
    lower_tuck = cv2.morphologyEx(lower_tuck, cv2.MORPH_CLOSE, np.ones((_kodd(15), _kodd(15)), np.uint8)) & bn_inside_safe.astype(np.uint8)
    lower_tuck = cv2.morphologyEx(lower_tuck, cv2.MORPH_OPEN, np.ones((_kodd(7), _kodd(7)), np.uint8))

    neck_extended_bin = fill_holes(largest_component(((upper_neck_real > 0) | (neck_skin_bin > 0) | (lower_tuck > 0)).astype(np.uint8)))

    # Pure skin fill for EVERYTHING inside lower_tuck that is not pure neck_skin_bin (ZERO shirt/collar bleed!)
    neck_skin_pure = (neck_skin_bin > 0) & (neck_lab_dist < 22.0)
    neck_skin_median = np.median(bn_rgb[neck_skin_pure], axis=0).astype(np.uint8) if np.any(neck_skin_pure) else upper_neck_rgb
    low_skin_px = neck_skin_pure & (yy >= collar_shoulder_y)
    lower_skin_col = np.median(bn_rgb[low_skin_px], axis=0).astype(np.uint8) if np.any(low_skin_px) else neck_skin_median

    neck_rgb_clean = bn_rgb.copy()
    need_skin_fill = (neck_extended_bin > 0) & (~neck_skin_pure) & (yy >= collar_shoulder_y - int(round(2 * s)))
    if np.any(need_skin_fill):
        skin_canvas = np.where(neck_skin_pure[:, :, None], bn_rgb, lower_skin_col[None, None, :])
        fill_mask = (
            cv2.dilate(need_skin_fill.astype(np.uint8), np.ones((_kodd(7), _kodd(7)), np.uint8))
            & neck_extended_bin
            & (yy >= collar_shoulder_y - int(round(2 * s))).astype(np.uint8)
        )
        inpainted_neck = _inpaint_roi(skin_canvas, fill_mask * 255, max(9, int(round(13 * s))))
        neck_rgb_clean = np.where(fill_mask[:, :, None] > 0, inpainted_neck, neck_rgb_clean)
    # Guarantee ZERO faint blue/white collar pixel remains on the outer AA rim of lower_tuck!
    lower_tuck_rim = (
        (cv2.dilate(neck_extended_bin, np.ones((_kodd(5), _kodd(5)), np.uint8)) > 0)
        & (~neck_skin_pure)
        & (yy >= collar_shoulder_y - int(round(1 * s)))
    )
    neck_rgb_clean = np.where(lower_tuck_rim[:, :, None], lower_skin_col[None, None, :], neck_rgb_clean)

    neck_ext_soft = smooth_mask(neck_extended_bin.astype(np.float32), _kodd(3))
    neck_a_final = np.where(
        yy < collar_shoulder_y,
        bn_a * neck_ext_soft,
        neck_ext_soft,
    )

    # --- Pro Live2D Upward Neck Extension (+110px at 2x = +55*s) WITH Continuous Tapered Lineart! ---
    bn_lum_all = cv2.cvtColor(bn_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    un_ys_all, _ = np.where(upper_neck_real > 0)
    if len(un_ys_all) > 20:
        y_old_top = int(np.min(un_ys_all))
        # Trace exact dark-outline CENTERLINE on left & right walls of the real neck shaft!
        row_bounds = {}
        for y_r in range(y_old_top, min(H, collar_shoulder_y - int(round(2 * s)))):
            xs_r = np.where((upper_neck_real[y_r] > 0) & (bn_a[y_r] > 0.35))[0]
            if len(xs_r) >= int(16 * s):
                # Refine left/right outline center to darkest ink pixel within 4*s of outer edge!
                r_ink = max(2, int(round(4 * s)))
                lx_raw, rx_raw = int(xs_r[0]), int(xs_r[-1])
                l_win = bn_lum_all[y_r, lx_raw:min(W, lx_raw + r_ink + 1)]
                r_win = bn_lum_all[y_r, max(0, rx_raw - r_ink):rx_raw + 1]
                lx_ink = float(lx_raw + int(np.argmin(l_win))) if len(l_win) > 0 else float(lx_raw)
                rx_ink = float(max(0, rx_raw - r_ink) + int(np.argmin(r_win))) if len(r_win) > 0 else float(rx_raw)
                if rx_ink - lx_ink >= int(14 * s):
                    row_bounds[y_r] = (lx_ink, rx_ink)

        shaft_sample_ys = [y_r for y_r in sorted(row_bounds.keys())
                           if (chin_y - 34 * s) <= y_r <= (collar_shoulder_y - 5 * s)]
        if len(shaft_sample_ys) < 6:
            shaft_sample_ys = sorted(row_bounds.keys())[len(row_bounds) // 3:]

        if len(shaft_sample_ys) >= 4:
            stable_w = float(np.median([row_bounds[y_r][1] - row_bounds[y_r][0] for y_r in shaft_sample_ys]))
            y_shaft_ref = shaft_sample_ys[0]
            for y_r in sorted(row_bounds.keys()):
                if y_r >= y_old_top + int(round(12 * s)) and (row_bounds[y_r][1] - row_bounds[y_r][0]) >= 0.98 * stable_w:
                    y_shaft_ref = y_r
                    break
            # Push y_shaft_ref comfortably below the old rounded dome curve (where walls are 100% straight!)
            # while staying strictly above chin_y so visible neck art is 100% untouched!
            y_shaft_ref = min(y_shaft_ref + int(round(12 * s)), int(chin_y - 16 * s))

            fit_ys = [y_r for y_r in sorted(row_bounds.keys())
                      if y_shaft_ref <= y_r <= min(collar_shoulder_y - int(round(6 * s)), y_shaft_ref + int(round(38 * s)))]
            if len(fit_ys) < 4:
                fit_ys = shaft_sample_ys
            fit_y_arr = np.array(fit_ys, dtype=np.float32)
            fit_xl_arr = np.array([row_bounds[y_r][0] for y_r in fit_ys], dtype=np.float32)
            fit_xr_arr = np.array([row_bounds[y_r][1] for y_r in fit_ys], dtype=np.float32)
            p_l = np.polyfit(fit_y_arr - y_shaft_ref, fit_xl_arr, 1)
            p_r = np.polyfit(fit_y_arr - y_shaft_ref, fit_xr_arr, 1)
            slope_l = float(np.clip(p_l[0], -0.06, 0.06))
            slope_r = float(np.clip(p_r[0], -0.06, 0.06))
            xl_ref = float(p_l[1])
            xr_ref = float(p_r[1])
            half_w_ref = 0.5 * (xr_ref - xl_ref)

            # Sample authentic dark neck outline color directly from the straight neck shaft dark-ink pixels
            shaft_band_m = (upper_neck_real > 0) & (yy >= y_shaft_ref) & (yy <= collar_shoulder_y - int(round(5 * s)))
            shaft_edge_m = shaft_band_m & (cv2.erode(upper_neck_real, np.ones((_kodd(4), _kodd(4)), np.uint8)) == 0)
            if np.any(shaft_edge_m):
                se_px = bn_rgb[shaft_edge_m].astype(np.float32)
                se_lum = 0.299 * se_px[:, 0] + 0.587 * se_px[:, 1] + 0.114 * se_px[:, 2]
                dark_se = se_px[se_lum <= np.percentile(se_lum, 26)]
                neck_outline_rgb = np.median(dark_se, axis=0).astype(np.float32) if len(dark_se) > 0 else np.array([58.0, 38.0, 28.0], dtype=np.float32)
            else:
                neck_outline_rgb = np.array([58.0, 38.0, 28.0], dtype=np.float32)

            # Sample horizontal skin profile RIGHT AT y_shaft_ref (+2..+12*s) for ZERO color step!
            prof_y0 = max(y_shaft_ref + int(round(2 * s)), int(y_old_top + 10 * s))
            prof_y1 = min(collar_shoulder_y - int(round(4 * s)), prof_y0 + int(round(10 * s)))
            n_prof = 64
            skin_prof = np.tile(upper_neck_rgb.astype(np.float32)[None, :], (n_prof, 1))
            if prof_y1 > prof_y0 + 1:
                in_x0 = int(round(xl_ref + 4.5 * s))
                in_x1 = int(round(xr_ref - 4.5 * s))
                if in_x1 > in_x0 + 6:
                    strip = bn_rgb[prof_y0:prof_y1, in_x0:in_x1].astype(np.float32)
                    col_med = np.median(strip, axis=0)
                    skin_prof = cv2.resize(col_med[None, :, :], (n_prof, 1), interpolation=cv2.INTER_LINEAR)[0]

            # Extend upward +110px at 2x (+55px base) high behind face_base!
            ext_up_px = int(round(55.0 * s))
            y_ext_top = max(int(head_top_y + 85.0 * s), y_old_top - ext_up_px)
            ext_span = max(20.0 * s, float(y_shaft_ref - y_ext_top))

            # Construct smooth continuous extended left/right ink centerline coordinates from y_ext_top .. y_shaft_ref
            ext_ys = np.arange(y_ext_top, y_shaft_ref + 1, dtype=np.float32)
            t_up = np.clip((y_shaft_ref - ext_ys) / ext_span, 0.0, 1.0)
            inward_taper = (4.0 * s) * np.power(t_up, 1.8)
            dome_t = np.clip((t_up - 0.85) / 0.15, 0.0, 1.0)
            dome_shrink = (1.0 - np.sqrt(np.clip(1.0 - dome_t * dome_t, 0.0, 1.0))) * (half_w_ref * 0.42)

            xl_curve = xl_ref - slope_l * (y_shaft_ref - ext_ys) + inward_taper + dome_shrink
            xr_curve = xr_ref - slope_r * (y_shaft_ref - ext_ys) - inward_taper - dome_shrink

            # Erase old dome cap strictly above y_shaft_ref inside neck column
            clear_x0 = max(0, int(xl_ref - 20 * s))
            clear_x1 = min(W, int(xr_ref + 20 * s))
            neck_a_final[:y_shaft_ref, clear_x0:clear_x1] = 0.0

            # Paint extended neck skin silhouette row by row with analytical AA
            for idx_y, y_val in enumerate(range(y_ext_top, y_shaft_ref + 1)):
                xl_v = float(xl_curve[idx_y])
                xr_v = float(xr_curve[idx_y])
                row_x = xx[y_val].astype(np.float32)
                d_l = (row_x - (xl_v - 0.2 * s)) / max(1.0 * s, 1.0)
                d_r = ((xr_v + 0.2 * s) - row_x) / max(1.0 * s, 1.0)
                row_a = np.clip(np.minimum(d_l, d_r), 0.0, 1.0)
                if y_val < y_ext_top + int(round(3 * s)):
                    row_a *= np.clip((y_val - y_ext_top + 0.5) / max(2.2 * s, 1.0), 0.0, 1.0)
                u_norm = np.clip((row_x - xl_v) / max(xr_v - xl_v, 1.0), 0.0, 1.0)
                u_idx = np.clip(np.round(u_norm * (n_prof - 1)).astype(np.int32), 0, n_prof - 1)
                row_rgb = skin_prof[u_idx]
                active = row_a > 0.004
                neck_a_final[y_val, active] = row_a[active]
                neck_rgb_clean[y_val, active] = np.clip(row_rgb[active], 0, 255).astype(np.uint8)

            # Generous smooth vertical crossfade over 18*s below y_shaft_ref (ZERO horizontal skin seam!)
            fade_h = int(round(18 * s))
            y_blend_bot = min(collar_shoulder_y - int(round(2 * s)), y_shaft_ref + fade_h)
            for y_val in range(y_shaft_ref, y_blend_bot + 1):
                t_f = (y_val - y_shaft_ref) / max(float(fade_h), 1.0)
                alpha_blend = 0.5 * (1.0 + math.cos(t_f * math.pi))
                row_x = xx[y_val].astype(np.float32)
                inner_band = (row_x >= xl_ref + 3.0 * s) & (row_x <= xr_ref - 3.0 * s) & (neck_a_final[y_val] > 0.5)
                if np.any(inner_band):
                    u_norm = np.clip((row_x[inner_band] - xl_ref) / max(xr_ref - xl_ref, 1.0), 0.0, 1.0)
                    u_idx = np.clip(np.round(u_norm * (n_prof - 1)).astype(np.int32), 0, n_prof - 1)
                    prof_col = skin_prof[u_idx]
                    orig_col = neck_rgb_clean[y_val, inner_band].astype(np.float32)
                    neck_rgb_clean[y_val, inner_band] = np.clip(
                        orig_col * (1.0 - alpha_blend) + prof_col * alpha_blend, 0, 255
                    ).astype(np.uint8)

            # Paint crisp, continuous tapered dark neck outline strokes matching EXACT real ink centerline & thickness!
            overlap_down = int(round(18 * s))
            ys_down = np.arange(y_shaft_ref + overlap_down, y_shaft_ref, -1, dtype=np.float32)
            xl_down = xl_ref + slope_l * (ys_down - y_shaft_ref)
            xr_down = xr_ref + slope_r * (ys_down - y_shaft_ref)

            full_ys = np.concatenate([ys_down, ext_ys[::-1]])
            full_xl = np.concatenate([xl_down, xl_curve[::-1]])
            full_xr = np.concatenate([xr_down, xr_curve[::-1]])

            stride = max(1, int(round(2 * s)))
            pts_l = np.column_stack([full_xl[::stride], full_ys[::stride]])
            pts_r = np.column_stack([full_xr[::stride], full_ys[::stride]])
            t_wall = np.linspace(0.0, 1.0, len(pts_l), dtype=np.float32)
            wall_hw = (1.10 * s) * (1.0 - 0.24 * (t_wall ** 1.4))
            ramp_in = np.clip(t_wall / 0.14, 0.0, 1.0)
            wall_op = 0.94 * ramp_in

            neck_a_final, neck_rgb_clean = paint_tapered_curve(
                neck_a_final, neck_rgb_clean, pts_l, wall_hw, wall_op, neck_outline_rgb, aa_px=0.95
            )
            neck_a_final, neck_rgb_clean = paint_tapered_curve(
                neck_a_final, neck_rgb_clean, pts_r, wall_hw, wall_op, neck_outline_rgb, aa_px=0.95
            )

            # Smooth closed top dome outline cap connecting left & right extended walls
            cap_xs = np.linspace(float(pts_l[-1, 0]), float(pts_r[-1, 0]), 14)
            cap_t = np.linspace(-1.0, 1.0, 14)
            cap_ys = float(y_ext_top) + 1.0 * s - 2.2 * s * np.sqrt(np.clip(1.0 - cap_t * cap_t, 0.0, 1.0))
            cap_hw = np.full(14, 0.86 * s, dtype=np.float32)
            cap_op = np.full(14, 0.80, dtype=np.float32)
            neck_a_final, neck_rgb_clean = paint_tapered_curve(
                neck_a_final, neck_rgb_clean, np.column_stack([cap_xs, cap_ys]), cap_hw, cap_op, neck_outline_rgb, aa_px=0.95
            )

            # Seamlessly continue left/right neck outlines downward-outward along trapezius strictly inside body silhouette!
            # Dense 1px row sampling prevents horizontal comb gaps at 4K, and bn_inside_safe prevents poking outside tight chokers!
            y_col_start = min(H - 1, collar_shoulder_y - int(round(6 * s)))
            c_xl0 = xl_ref + slope_l * (y_col_start - y_shaft_ref)
            c_xr0 = xr_ref + slope_r * (y_col_start - y_shaft_ref)
            n_tr_dense = max(24, int(round(20.0 * s)) + 1)
            t_tr = np.linspace(0.0, 1.0, n_tr_dense, dtype=np.float32)
            tr_y = y_col_start + t_tr * (18.0 * s)
            tr_xl = c_xl0 - (16.0 * s) * (t_tr ** 2.1)
            tr_xr = c_xr0 + (16.0 * s) * (t_tr ** 2.1)
            for yi_t, xl_t, xr_t in zip(tr_y, tr_xl, tr_xr):
                yi_i = int(round(float(yi_t)))
                if 0 <= yi_i < H:
                    fill_l = (xx[yi_i] >= xl_t) & (xx[yi_i] <= c_xl0 + 3.0 * s) & (neck_a_final[yi_i] < 0.95) & bn_inside_safe[yi_i]
                    fill_r = (xx[yi_i] <= xr_t) & (xx[yi_i] >= c_xr0 - 3.0 * s) & (neck_a_final[yi_i] < 0.95) & bn_inside_safe[yi_i]
                    fill_any = fill_l | fill_r
                    if np.any(fill_any):
                        neck_a_final[yi_i, fill_any] = np.maximum(neck_a_final[yi_i, fill_any], 1.0)
                        neck_rgb_clean[yi_i, fill_any] = lower_skin_col
            tr_hw = (1.08 * s) * (1.0 - 0.65 * t_tr)
            tr_op = 0.92 * np.power(1.0 - t_tr, 0.78)
            neck_a_final, neck_rgb_clean = paint_tapered_curve(
                neck_a_final, neck_rgb_clean, np.column_stack([tr_xl, tr_y]), tr_hw, tr_op, neck_outline_rgb, aa_px=0.95, clip_mask=bn_inside_safe
            )
            neck_a_final, neck_rgb_clean = paint_tapered_curve(
                neck_a_final, neck_rgb_clean, np.column_stack([tr_xr, tr_y]), tr_hw, tr_op, neck_outline_rgb, aa_px=0.95, clip_mask=bn_inside_safe
            )
            print(f"  Extended neck upward: y={y_old_top} -> {y_ext_top} (+{y_old_top - y_ext_top}px with continuous lineart), downward +{down_ext_px}px behind collar")

    neck_rgba = np.dstack([
        neck_rgb_clean,
        np.clip(neck_a_final * 255.0, 0, 255).astype(np.uint8)
    ])

    # ------------------------------------------------------------------
    # 7C. Multi-Lock Segmented Front & Back Hair (11 Layers!)
    #     - Full-length crown-rooted side_hair_l / side_hair_r (ZERO mid-air chop!)
    #     - 5 individually segmented bangs locks + rigid hair_crown skull cap
    #     - 3-layer cascading back hair (back_hair_veil + back_hair_l + back_hair_r)
    # ------------------------------------------------------------------
    # If a separate halo was extracted, erase any overlapping halo pixels from front_hair & back_hair!
    if halo_rgba is not None:
        halo_sub = cv2.dilate((halo_rgba[:, :, 3] > 20).astype(np.uint8), np.ones((_kodd(5), _kodd(5)), np.uint8)).astype(np.float32)
        halo_top_gate = (yy < head_top_y + 10 * s).astype(np.float32)
        fh_a_clean = (front_hair_rgba[:, :, 3].astype(np.float32) / 255.0) * (1.0 - halo_sub * halo_top_gate)
        front_hair_rgba = front_hair_rgba.copy()
        front_hair_rgba[:, :, 3] = np.clip(fh_a_clean * 255.0, 0, 255).astype(np.uint8)
        bh_a_clean = (back_hair_rgba[:, :, 3].astype(np.float32) / 255.0) * (1.0 - halo_sub * halo_top_gate)
        back_hair_rgba = back_hair_rgba.copy()
        back_hair_rgba[:, :, 3] = np.clip(bh_a_clean * 255.0, 0, 255).astype(np.uint8)

    front_hair_layers, bangs_combined_rgba, side_hair_paths, hair_meta = segment_front_hair_multilock(
        front_hair_rgba, head_cx, head_top_y, eye_y, eye_sep, head_half_w, scale=s
    )
    back_hair_layers, back_hair_meta = segment_back_hair_multilock(
        back_hair_rgba, head_cx, eye_y, eye_sep, head_half_w, scale=s
    )
    hair_meta["locks"].update(back_hair_meta)

    # Remove legacy monolithic bangs_front_veil.png if present from an older extraction
    legacy_bangs = out_dir / "bangs_front_veil.png"
    if legacy_bangs.exists():
        legacy_bangs.unlink()

    # Procedural Bangs Cast Shadow (头发阴影 — fringe-only, clipped to face_base!)
    bangs_shadow_rgba = generate_bangs_shadow(bangs_combined_rgba, head_cx, head_top_y, eye_y, head_half_w, scale=s)

    # Assemble all canonical 4K Live2D layers in Z-order (33 layers w/ halo!)
    layers_ordered = [
        ("back_hair_veil", 10, back_hair_layers["back_hair_veil"]),
        ("back_hair_l", 12, back_hair_layers["back_hair_l"]),
        ("back_hair_r", 13, back_hair_layers["back_hair_r"]),
        ("neck", 20, neck_rgba),
        ("body", 25, body_rgba),
        ("ear_l", 30, ear_l_rgba),
        ("ear_r", 31, ear_r_rgba),
        ("face_base", 40, face_base_rgba),
        ("bangs_shadow", 42, bangs_shadow_rgba),
        ("eye_l_sclera", 45, place_crop_on_canvas(face_kit_hr["eye_l_sclera"], W, H, crop_box)),
        ("eye_r_sclera", 46, place_crop_on_canvas(face_kit_hr["eye_r_sclera"], W, H, crop_box)),
        ("eye_l_iris", 50, place_crop_on_canvas(face_kit_hr["eye_l_iris"], W, H, crop_box)),
        ("eye_r_iris", 51, place_crop_on_canvas(face_kit_hr["eye_r_iris"], W, H, crop_box)),
        ("eye_l_highlight", 52, place_crop_on_canvas(face_kit_hr["eye_l_highlight"], W, H, crop_box, thin_stroke_boost=1.12)),
        ("eye_r_highlight", 53, place_crop_on_canvas(face_kit_hr["eye_r_highlight"], W, H, crop_box, thin_stroke_boost=1.12)),
        ("eye_l_lash_lower", 54, place_crop_on_canvas(face_kit_hr["eye_l_lash_lower"], W, H, crop_box, thin_stroke_boost=1.10)),
        ("eye_r_lash_lower", 55, place_crop_on_canvas(face_kit_hr["eye_r_lash_lower"], W, H, crop_box, thin_stroke_boost=1.10)),
        ("eye_l_lash_upper", 56, place_crop_on_canvas(face_kit_hr["eye_l_lash_upper"], W, H, crop_box, thin_stroke_boost=1.08)),
        ("eye_r_lash_upper", 57, place_crop_on_canvas(face_kit_hr["eye_r_lash_upper"], W, H, crop_box, thin_stroke_boost=1.08)),
        ("mouth_open", 58, place_crop_on_canvas(face_kit_hr["mouth_open"], W, H, crop_box)),
        ("mouth_closed", 59, place_crop_on_canvas(face_kit_hr["mouth_closed"], W, H, crop_box, thin_stroke_boost=1.24)),
        ("nose", 60, place_crop_on_canvas(face_kit_hr["nose"], W, H, crop_box, thin_stroke_boost=1.28)),
        ("hair_crown", 72, front_hair_layers["hair_crown"]),
        ("bangs_outer_l", 75, front_hair_layers["bangs_outer_l"]),
        ("bangs_outer_r", 76, front_hair_layers["bangs_outer_r"]),
        ("bangs_inner_l", 77, front_hair_layers["bangs_inner_l"]),
        ("bangs_inner_r", 78, front_hair_layers["bangs_inner_r"]),
        ("side_hair_l", 80, front_hair_layers["side_hair_l"]),
        ("side_hair_r", 81, front_hair_layers["side_hair_r"]),
        ("bangs_center", 82, front_hair_layers["bangs_center"]),
        ("brow_l", 83, place_crop_on_canvas(face_kit_hr["brow_l"], W, H, crop_box, thin_stroke_boost=1.26)),
        ("brow_r", 84, place_crop_on_canvas(face_kit_hr["brow_r"], W, H, crop_box, thin_stroke_boost=1.26)),
    ]

    if halo_rgba is not None:
        layers_ordered.append(("halo", 85, halo_rgba))

    manifest = {
        "canvas_size": [W, H],
        "resolution_scale": round(W / 864.0, 3),
        "key_mode": key_mode,
        "layers": [],
    }
    recomp = np.zeros((H, W, 4), dtype=np.uint8)

    layer_map = {n: arr for n, _, arr in layers_ordered}
    face_a_mask = layer_map["face_base"][:, :, 3:4].astype(np.float32) / 255.0
    sclera_l_a = layer_map["eye_l_sclera"][:, :, 3:4].astype(np.float32) / 255.0
    sclera_r_a = layer_map["eye_r_sclera"][:, :, 3:4].astype(np.float32) / 255.0

    for name, z_order, rgba in layers_ordered:
        ys, xs = np.where(rgba[:, :, 3] > 3)
        if len(xs) == 0:
            bbox = [0, 0, 1, 1]
            cropped = np.zeros((1, 1, 4), dtype=np.uint8)
        else:
            pad = int(round(4 * s))
            bx0 = max(0, int(np.min(xs)) - pad)
            by0 = max(0, int(np.min(ys)) - pad)
            bx1 = min(W, int(np.max(xs)) + pad + 1)
            by1 = min(H, int(np.max(ys)) + pad + 1)
            bbox = [bx0, by0, bx1, by1]
            cropped = rgba[by0:by1, bx0:bx1]

        out_path = out_dir / f"{name}.png"
        Image.fromarray(cropped, mode="RGBA").save(out_path)
        manifest["layers"].append({
            "id": name,
            "file": f"{name}.png",
            "z": z_order,
            "bbox": bbox,
            "size": [bbox[2] - bbox[0], bbox[3] - bbox[1]],
        })

        if name != "mouth_open":
            draw_rgba = rgba
            if name == "bangs_shadow":
                draw_rgba = rgba.copy()
                draw_rgba[:, :, 3] = np.clip(rgba[:, :, 3].astype(np.float32) * face_a_mask[:, :, 0], 0, 255).astype(np.uint8)
            elif name in ("eye_l_iris", "eye_l_highlight"):
                draw_rgba = rgba.copy()
                draw_rgba[:, :, 3] = np.clip(rgba[:, :, 3].astype(np.float32) * sclera_l_a[:, :, 0], 0, 255).astype(np.uint8)
            elif name in ("eye_r_iris", "eye_r_highlight"):
                draw_rgba = rgba.copy()
                draw_rgba[:, :, 3] = np.clip(rgba[:, :, 3].astype(np.float32) * sclera_r_a[:, :, 0], 0, 255).astype(np.uint8)
            elif name in ("brow_l", "brow_r"):
                draw_rgba = rgba.copy()
                draw_rgba[:, :, 3] = np.clip(rgba[:, :, 3].astype(np.float32) * 0.90, 0, 255).astype(np.uint8)
            recomp = alpha_composite(recomp, draw_rgba)

    lm_master["head"] = {
        "center": [head_cx, head_cy],
        "pivot": [head_cx, chin_y - 6.0 * s],
        "top_y": head_top_y,
        "chin_y": chin_y,
        "half_w": head_half_w,
    }
    lm_master["ears"] = {
        "l": {"pivot": ear_seams["l"]["pivot"], "y_range": [ear_seams["l"]["y_top"], ear_seams["l"]["y_bot"]]},
        "r": {"pivot": ear_seams["r"]["pivot"], "y_range": [ear_seams["r"]["y_top"], ear_seams["r"]["y_bot"]]},
    }
    lm_master["neck"] = {"pivot": [head_cx, collar_y + 4.0 * s], "collar_y": collar_y}
    lm_master["body"] = {"pivot": [head_cx, float(H * 0.92)], "chest_y": float(collar_y + 115.0 * s)}
    lm_master["side_hair"] = side_hair_paths
    lm_master["hair"] = hair_meta
    lm_master["bangs_pivot"] = [head_cx, hair_meta["crown_root_y"]]
    lm_master["back_hair_pivot"] = [head_cx, head_top_y + 60.0 * s]

    if halo_rgba is not None:
        hys, hxs = np.where(halo_rgba[:, :, 3] > 20)
        if len(hxs) > 10:
            lm_master["halo"] = {
                "center": [float(np.mean(hxs)), float(np.mean(hys))],
                "bbox": [int(np.min(hxs)), int(np.min(hys)), int(np.max(hxs)), int(np.max(hys))],
            }

    with open(out_dir / "layers_manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    with open(out_dir / "landmarks.json", "w", encoding="utf-8") as f:
        json.dump(lm_master, f, indent=2)

    # Visual QA Images
    bg_check = np.zeros((H, W, 3), dtype=np.uint8)
    tile = int(round(24 * s))
    c_grid = ((yy // tile) + (xx // tile)) % 2
    bg_check[c_grid == 0] = [44, 48, 58]
    bg_check[c_grid == 1] = [56, 61, 74]

    def on_checker(rgba_img):
        a = rgba_img[:, :, 3:4].astype(np.float32) / 255.0
        comp = rgba_img[:, :, :3].astype(np.float32) * a + bg_check.astype(np.float32) * (1.0 - a)
        return np.clip(comp, 0, 255).astype(np.uint8)

    recomp_img = Image.fromarray(np.hstack([on_checker(master_rgba), on_checker(recomp)]))
    if recomp_img.height > 2048:
        sc_p = 2048.0 / recomp_img.height
        recomp_img = recomp_img.resize((int(round(recomp_img.width * sc_p)), 2048), Image.Resampling.LANCZOS)
    recomp_img.save(out_dir / "recomposed_check.png")

    cols = 6
    rows = math.ceil(len(layers_ordered) / cols)
    cell = 280 if s >= 2.0 else 220
    sheet = Image.new("RGB", (cols * cell, rows * cell), (36, 40, 48))
    draw = ImageDraw.Draw(sheet)
    for idx, (name, z_order, _) in enumerate(layers_ordered):
        r, c = idx // cols, idx % cols
        ox, oy = c * cell, r * cell
        for ty in range(0, cell - 24, 16):
            for tx in range(0, cell, 16):
                col = (48, 52, 62) if ((tx // 16 + ty // 16) % 2 == 0) else (60, 65, 78)
                draw.rectangle([ox + tx, oy + ty, ox + min(tx + 16, cell), oy + min(ty + 16, cell - 24)], fill=col)
        info = manifest["layers"][idx]
        part_im = Image.open(out_dir / info["file"]).convert("RGBA")
        pw, ph = part_im.size
        sc_cell = min((cell - 16) / max(pw, 1), (cell - 38) / max(ph, 1))
        nw, nh = max(1, int(pw * sc_cell)), max(1, int(ph * sc_cell))
        part_res = part_im.resize((nw, nh), Image.Resampling.LANCZOS)
        sheet.paste(part_res, (ox + (cell - nw) // 2, oy + (cell - 24 - nh) // 2), part_res)
        draw.rectangle([ox, oy + cell - 24, ox + cell, oy + cell], fill=(24, 27, 34))
        draw.text((ox + 8, oy + cell - 18), f"Z{z_order} {name}", fill=(228, 232, 240))
    sheet.save(out_dir / "contact_sheet.png")

    lm_im = Image.fromarray(on_checker(recomp))
    ld = ImageDraw.Draw(lm_im)
    lw2 = max(2, int(round(2 * s)))
    lw3 = max(3, int(round(3 * s)))
    r4, r5, r6, r8 = int(round(4 * s)), int(round(5 * s)), int(round(6 * s)), int(round(8 * s))
    for side_k in ("l", "r"):
        e = lm_master["eyes"][side_k]
        ic, ir = e["iris_center"], e["iris_radius"]
        ld.ellipse([ic[0] - ir, ic[1] - ir, ic[0] + ir, ic[1] + ir], outline=(0, 255, 180), width=lw2)
        sc = e["sclera_center"]
        ld.rectangle([sc[0] - e["sclera_half_w"], sc[1] - e["sclera_half_h"],
                      sc[0] + e["sclera_half_w"], sc[1] + e["sclera_half_h"]], outline=(255, 220, 0), width=lw2)
        ep = lm_master["ears"][side_k]["pivot"]
        ld.ellipse([ep[0] - r5, ep[1] - r5, ep[0] + r5, ep[1] + r5], fill=(255, 165, 0))
    nc = lm_master["nose"]
    ld.ellipse([nc[0] - r4, nc[1] - r4, nc[0] + r4, nc[1] + r4], fill=(255, 80, 180))
    mc = lm_master["mouth_closed_center"]
    ld.ellipse([mc[0] - r6, mc[1] - r6, mc[0] + r6, mc[1] + r6], outline=(255, 90, 90), width=lw2)
    hp = lm_master["head"]["pivot"]
    ld.ellipse([hp[0] - r6, hp[1] - r6, hp[0] + r6, hp[1] + r6], fill=(80, 200, 255))
    npiv = lm_master["neck"]["pivot"]
    ld.ellipse([npiv[0] - r5, npiv[1] - r5, npiv[0] + r5, npiv[1] + r5], fill=(255, 215, 0))
    for side_k in ("l", "r"):
        p = lm_master["side_hair"][side_k]
        ld.line([tuple(p["root"]), tuple(p["tip"])], fill=(160, 255, 80), width=lw3)
    if "halo" in lm_master:
        hc = lm_master["halo"]["center"]
        ld.ellipse([hc[0] - r8, hc[1] - r8, hc[0] + r8, hc[1] + r8], outline=(0, 230, 255), width=lw3)
    if lm_im.height > 2048:
        sc_p = 2048.0 / lm_im.height
        lm_im = lm_im.resize((int(round(lm_im.width * sc_p)), 2048), Image.Resampling.LANCZOS)
    lm_im.save(out_dir / "landmarks_debug.png")

    try:
        from defringe_layers import defringe_project
        df_res = defringe_project(proj, only_active=True)
        tot_h = sum(v["ink_halo_px"] for v in df_res.values())
        tot_d = sum(v["despill_px"] for v in df_res.values())
        print(f"  Auto-defringed exterior white halos & chroma spill: ink_halo={tot_h}, despill={tot_d}")
    except Exception as exc:
        print(f"  [warn] auto-defringe skipped: {exc}")

    print(f"SUCCESS: Extracted {len(layers_ordered)} 4K Live2D layers ({W}x{H}, {key_mode} key) -> {out_dir}")


if __name__ == "__main__":
    default_proj = str(Path(__file__).resolve().parent.parent / "projects" / "maid_poc")
    ap = argparse.ArgumentParser(description="Live2dMaker 4K Layer Extraction Engine")
    ap.add_argument("project_dir", nargs="?", default=default_proj,
                    help="Character project folder")
    ap.add_argument("--target-height", type=int, default=4096,
                    help="Target 4K canvas height before segmentation (default: 4096 -> 3072x4096 for 3:4 portraits)")
    ap.add_argument("--scale", type=float, default=None,
                    help="Optional explicit float upscale factor overriding --target-height (e.g. --scale 2)")
    args = ap.parse_args()
    run_extraction(args.project_dir, canvas_scale=args.scale, target_height=args.target_height)
