"""
Live2dMaker - Universal Face Part Polisher (4K VTuber Standard).

Eliminates common segmentation & anti-aliasing artifacts on See-Through / peeled
Live2D face kits (both full-canvas 4K 3072x4096 RGBA arrays and tight ROI crops):
  1. `defringe_dark_outline_rgba`: removes pale skin / white halos on dark-outlined
     face parts (`mouth_open`, `mouth_closed`, `eye_*_lash_upper`, `eye_*_lash_lower`,
     `nose`) via nearest-dark-ink distance transform + optical-density-preserving
     rematting on thin lineart strokes, without shrinking crisp strokes or touching
     bright interior fills (e.g. teeth / tongue).
  2. `clean_face_base_chin_edge`: removes leaked pale outer fringe along the lower
     jaw / chin / cheek outline of `face_base` (below `eye_y - 40*s`) using
     topological dark-jawline barrier separation + dark jaw ink pull into the outer
     AA rim, while leaving inner face skin and soft cheek blush 100% untouched.
  3. `reconstruct_round_iris`: turns half-lidded, flat-topped, flat-bottomed irises
     into genuinely smooth circular/oval Live2D eyeballs (`ry ~= rx * 1.02..1.08`)
     with preserved authentic pupil & interior, seamlessly completed upper/lower
     iris arcs, continuous curved outer limbal ring, and zero white halo.
  4. `polish_seethrough_face_kit`: convenience orchestrator that polishes the full
     face layer kit and returns `(polished_layers, metrics)`.
"""

from __future__ import annotations

import math
from typing import Any, Optional

import cv2
import numpy as np
from scipy.ndimage import distance_transform_edt, gaussian_filter1d
from scipy.optimize import least_squares


# ---------------------------------------------------------------------------
# Internal Helpers
# ---------------------------------------------------------------------------

def _rgb_luminance(rgb: np.ndarray) -> np.ndarray:
    """Compute Rec.601 luminance on float32 RGB array (..., 3)."""
    return 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]


def _alpha_bbox(alpha: np.ndarray, thresh: int = 1, pad: int = 16) -> Optional[tuple[int, int, int, int]]:
    """Return tight padded ROI `(y0, y1, x0, x1)` around `alpha >= thresh`, or None if empty."""
    ys, xs = np.where(alpha >= thresh)
    if len(xs) == 0:
        return None
    h, w = alpha.shape[:2]
    y0 = max(0, int(ys.min()) - pad)
    y1 = min(h, int(ys.max()) + pad + 1)
    x0 = max(0, int(xs.min()) - pad)
    x1 = min(w, int(xs.max()) + pad + 1)
    return y0, y1, x0, x1


def _estimate_dark_ink_rgb(
    rgb_f: np.ndarray,
    alpha_f: np.ndarray,
    dark_ink_rgb: Optional[Any] = None,
    edge_band_px: int = 5,
) -> np.ndarray:
    """
    Estimate canonical dark outline ink RGB from the darkest opaque pixels in the
    outer boundary band (so bright interior fills like pink tongue / white teeth on
    `mouth_open` never bias the dark outline ink color), or use explicit override.
    """
    if dark_ink_rgb is not None:
        return np.clip(np.asarray(dark_ink_rgb, dtype=np.float32).reshape(3), 0.0, 255.0)

    lum = _rgb_luminance(rgb_f)
    fg_bin = (alpha_f >= 0.08).astype(np.uint8)
    dist_out = cv2.distanceTransform(fg_bin, cv2.DIST_L2, 5)
    rim_mask = dist_out <= float(max(edge_band_px + 4, 10))

    # Prefer opaque dark outline pixels strictly in the outer boundary band first
    for use_rim in (True, False):
        for a_thr in (0.72, 0.45, 0.15, 0.02):
            mask = (alpha_f >= a_thr) & (rim_mask if use_rim else True)
            if int(mask.sum()) >= 12:
                px = rgb_f[mask]
                pl = lum[mask]
                p02 = float(np.percentile(pl, 2))
                p18 = float(np.percentile(pl, 18))
                sel = (pl >= p02) & (pl <= max(p18, p02 + 5.0))
                if not np.any(sel):
                    sel = pl <= p18
                return np.median(px[sel], axis=0).astype(np.float32)

    return np.array([58.0, 36.0, 34.0], dtype=np.float32)


def _measure_pale_rim_stats(rgba: np.ndarray, ink_lum: float, edge_band_px: int = 5) -> dict[str, float]:
    """Measure pale semi-transparent rim pixel count & luminance for QA metrics."""
    a = rgba[:, :, 3]
    bbox = _alpha_bbox(a, thresh=1, pad=edge_band_px + 4)
    if bbox is None:
        return {"pale_semi_px": 0, "semi_px": 0, "p90_semi_lum": 0.0, "med_semi_lum": 0.0}
    y0, y1, x0, x1 = bbox
    sub = rgba[y0:y1, x0:x1]
    sa = sub[:, :, 3]
    srgb = sub[:, :, :3].astype(np.float32)
    slum = _rgb_luminance(srgb)
    semi = (sa > 3) & (sa < 235)
    pale_thr = min(max(ink_lum + 38.0, 95.0), 185.0)
    pale_semi = semi & (slum > pale_thr)
    return {
        "pale_semi_px": int(pale_semi.sum()),
        "semi_px": int(semi.sum()),
        "p90_semi_lum": round(float(np.percentile(slum[semi], 90)), 2) if np.any(semi) else 0.0,
        "med_semi_lum": round(float(np.median(slum[semi])), 2) if np.any(semi) else 0.0,
    }


def _mask_circularity(bin_mask: np.ndarray) -> float:
    """Compute isoperimetric circularity `4 * pi * Area / Perimeter^2` (1.0 for perfect circle)."""
    m = (bin_mask > 0).astype(np.uint8)
    contours, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not contours:
        return 0.0
    c = max(contours, key=cv2.contourArea)
    area = float(cv2.contourArea(c))
    peri = float(cv2.arcLength(c, True))
    if peri <= 1e-4 or area <= 1.0:
        return 0.0
    return float(min(1.0, 4.0 * math.pi * area / (peri * peri)))


def _smooth_1d_valid(values: np.ndarray, valid: np.ndarray, sigma: float = 4.0) -> np.ndarray:
    """Interpolate across gaps and Gaussian-smooth a 1D (N, C) or (N,) array using validity mask."""
    n = len(valid)
    idx = np.arange(n, dtype=np.float32)
    v_idx = idx[valid]
    if len(v_idx) == 0:
        return values.copy()

    if values.ndim == 1:
        interp = np.interp(idx, v_idx, values[valid].astype(np.float32))
        return gaussian_filter1d(interp, sigma=sigma, mode="nearest").astype(np.float32)

    out = np.zeros_like(values, dtype=np.float32)
    for ch in range(values.shape[1]):
        interp = np.interp(idx, v_idx, values[valid, ch].astype(np.float32))
        out[:, ch] = gaussian_filter1d(interp, sigma=sigma, mode="nearest")
    return out


# ---------------------------------------------------------------------------
# 1. Dark-Outline Defringing (Mouths, Eyelashes, Nose, Limbal Rings)
# ---------------------------------------------------------------------------

def defringe_dark_outline_rgba(
    rgba: np.ndarray,
    dark_ink_rgb: Optional[Any] = None,
    edge_band_px: int = 5,
    alpha_trim: float = 0.04,
    strength: float = 1.0,
) -> np.ndarray:
    """
    Eliminate bright white / pale-skin halos on dark-outlined RGBA layers
    (`mouth_open`, `mouth_closed`, `eye_*_lash_upper`, `eye_*_lash_lower`, `nose`).

    How it works:
      1. Extracts a tight ROI so 4K (3072x4096) canvases run in milliseconds.
      2. Samples each pixel's canonical dark ink color from its nearest opaque dark
         interior pixel via Euclidean distance transform (`distance_transform_edt`),
         anchored/clamped with `dark_ink_rgb` when provided.
      3. Replaces pale RGB on semi-transparent outer AA rims (`0 < alpha < 0.92`)
         without eroding or shrinking crisp dark strokes.
      4. Classifies connected components into thin dark lineart strokes (e.g.
         `mouth_closed`, `nose`, eyelid crease) vs filled shapes with bright
         interiors (`mouth_open` tongue/teeth):
           - On thin lineart strokes where extraction inflated pale skin-blended AA
             pixels to high alpha (up to 255), replaces RGB with local dark ink AND
             scales alpha to preserve exact optical density on skin (zero halo on
             dark checkerboards, zero stroke bloating on skin!).
           - On filled shapes (`mouth_open`), protects bright interior fills
             (white teeth, pink tongue) 100% untouched while also cleaning any 1-2px
             exterior skin-contaminated border pixels strictly outside the dark outline.
      5. Smoothly trims faint sub-`alpha_trim` haze and cleans RGB on transparent pixels.

    Args:
        rgba: `(H, W, 4)` uint8 RGBA image (full canvas or cropped ROI).
        dark_ink_rgb: Optional `(R, G, B)` canonical dark ink override / upper anchor.
        edge_band_px: Width in pixels of the outer edge band considered for rim cleanup.
        alpha_trim: Normalized alpha threshold (`0..1`) below which faint dust is trimmed.
        strength: Effect blend factor in `[0.0, 1.0]`.

    Returns:
        Polished `(H, W, 4)` uint8 RGBA copy of the same shape.
    """
    if rgba.ndim != 3 or rgba.shape[2] != 4:
        raise ValueError(f"Expected (H, W, 4) RGBA array, got {rgba.shape}")

    out = rgba.copy()
    strength = float(np.clip(strength, 0.0, 1.0))
    if strength <= 0.0:
        return out

    edge_band_px = max(2, int(round(edge_band_px)))
    pad = max(edge_band_px * 2 + 8, 18)
    bbox = _alpha_bbox(rgba[:, :, 3], thresh=1, pad=pad)
    if bbox is None:
        return out

    y0, y1, x0, x1 = bbox
    roi = rgba[y0:y1, x0:x1]
    roi_rgb = roi[:, :, :3].astype(np.float32)
    roi_a = roi[:, :, 3].astype(np.float32) / 255.0
    lum = _rgb_luminance(roi_rgb)

    ink_rgb = _estimate_dark_ink_rgb(roi_rgb, roi_a, dark_ink_rgb=dark_ink_rgb, edge_band_px=edge_band_px)
    ink_lum = float(_rgb_luminance(ink_rgb))

    # 1. Build canonical local dark-ink color field via nearest opaque dark pixel
    #    Keep cap tight (`ink_lum + 24`) so pale skin-blended borders never pollute dark_core!
    dark_lum_cap = ink_lum + 24.0
    dark_core = (roi_a >= 0.72) & (lum <= dark_lum_cap)
    if int(dark_core.sum()) < 10:
        dark_core = (roi_a >= 0.45) & (lum <= ink_lum + 32.0)
    if int(dark_core.sum()) < 6:
        dark_core = (roi_a >= 0.15) & (lum <= float(np.percentile(lum[roi_a >= 0.10], 20)) + 6.0) if np.any(roi_a >= 0.10) else np.zeros_like(dark_core)

    # 2. Classify each connected component: thin dark lineart vs filled bright-interior shape
    fg_thr = max(float(alpha_trim), 0.04)
    fg_bin = (roi_a >= fg_thr).astype(np.uint8)
    dist_out = cv2.distanceTransform(fg_bin, cv2.DIST_L2, 5)
    num_c, lbl, _, _ = cv2.connectedComponentsWithStats(fg_bin, connectivity=8)

    is_thin_comp = np.zeros(roi_a.shape, dtype=bool)
    is_filled_comp = np.zeros(roi_a.shape, dtype=bool)
    deep_thr = max(float(edge_band_px) * 1.35, 6.5)

    for cid in range(1, num_c):
        cmask = lbl == cid
        max_d = float(dist_out[cmask].max())
        deep_core = cmask & (dist_out > deep_thr) & (roi_a >= 0.90)
        deep_n = int(deep_core.sum())
        has_bright_fill = (
            max_d > max(float(edge_band_px) * 1.6, 8.0)
            and deep_n >= 120
            and float(np.median(lum[deep_core])) > ink_lum + 38.0
        )
        if has_bright_fill:
            is_filled_comp |= cmask
        else:
            is_thin_comp |= cmask
            # If a distinct thin component (e.g. a warm brown eyelid crease floating above
            # a pitch-black main eyelash) has no pixels dark enough for global dark_core,
            # seed dark_core from THAT component's own darkest pixels so it keeps its
            # authentic warm hue instead of inheriting black ink from a distant lash!
            if int(cmask.sum()) >= 20 and int((dark_core & cmask).sum()) < 5:
                c_opaq = cmask & (roi_a >= 0.65)
                if int(c_opaq.sum()) < 6:
                    c_opaq = cmask & (roi_a >= 0.30)
                if int(c_opaq.sum()) >= 4:
                    c_lums = lum[c_opaq]
                    c_p10 = float(np.percentile(c_lums, 10))
                    if c_p10 <= 95.0:
                        dark_core |= (c_opaq & (lum <= min(c_p10 + 12.0, 82.0)))

    # Recompute local dark-ink color field using the component-aware dark_core
    if np.any(dark_core):
        dist_to_dark, (iy, ix) = distance_transform_edt(~dark_core, return_indices=True)
        local_ink_rgb = roi_rgb[iy, ix].astype(np.float32)
        local_ink_rgb = cv2.GaussianBlur(local_ink_rgb, (3, 3), 0)
        far_w = np.clip((dist_to_dark - float(edge_band_px * 2.0)) / max(float(edge_band_px * 2.0), 4.0), 0.0, 0.85)
        local_ink_rgb = local_ink_rgb * (1.0 - far_w[:, :, None]) + ink_rgb[None, None, :] * far_w[:, :, None]
        if dark_ink_rgb is not None:
            loc_l = _rgb_luminance(local_ink_rgb)
            over = np.clip((loc_l - (ink_lum + 14.0)) / 24.0, 0.0, 1.0)[:, :, None]
            local_ink_rgb = local_ink_rgb * (1.0 - over) + ink_rgb[None, None, :] * over
    else:
        dist_to_dark = np.zeros_like(roi_a)
        iy = np.broadcast_to(np.arange(roi.shape[0])[:, None], roi_a.shape)
        ix = np.broadcast_to(np.arange(roi.shape[1])[None, :], roi_a.shape)
        local_ink_rgb = np.broadcast_to(ink_rgb[None, None, :], roi_rgb.shape).copy()

    local_ink_lum = _rgb_luminance(local_ink_rgb)

    # Expand component tags slightly so sub-fg_thr AA fringes inherit their parent class
    thin_zone = cv2.dilate(is_thin_comp.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
    filled_zone = (cv2.dilate(is_filled_comp.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0) & (~thin_zone)

    out_rgb = roi_rgb.copy()
    out_a = roi_a.copy()

    # 3. Defringe semi-transparent outer AA rim (`0 < alpha < 0.94`) on ALL components:
    #    100% replacement for alpha <= 0.84, smoothly feathering to 0 at alpha = 0.94!
    in_edge_band = (dist_out <= float(edge_band_px) + 2.5) | thin_zone
    semi_rim = (roi_a > 0.0) & (roi_a < 0.94) & in_edge_band
    if np.any(semi_rim):
        a_rim_w = np.clip((0.94 - roi_a) / 0.10, 0.0, 1.0)
        lum_excess = np.maximum(0.0, lum - (local_ink_lum + 4.0))
        pale_w = np.clip(lum_excess / 16.0, 0.0, 1.0)
        rep_w = np.where(semi_rim, np.clip(a_rim_w * pale_w * strength, 0.0, 1.0), 0.0)
        out_rgb = out_rgb * (1.0 - rep_w[:, :, None]) + local_ink_rgb * rep_w[:, :, None]

    # 4. On filled shapes (e.g. `mouth_open`): also clean 1-3px exterior skin-bleed pixels
    #    at high alpha (`alpha >= 0.92`) that sit strictly OUTSIDE the dark outline!
    if np.any(is_filled_comp):
        nearest_dark_dist = dist_out[iy, ix]
        # Geometrically outside the dark outline: moving toward dark_core moves INWARD
        outside_dark_outline = (
            is_filled_comp
            & (roi_a >= 0.88)
            & (dist_out <= min(3.8, float(edge_band_px) * 0.75))
            & (nearest_dark_dist > dist_out + 0.2)
            & (dist_to_dark <= float(edge_band_px) + 2.0)
        )
        if np.any(outside_dark_outline):
            ext_excess = np.maximum(0.0, lum - (local_ink_lum + 8.0))
            ext_pale = np.clip(ext_excess / 20.0, 0.0, 1.0)
            ext_dist_w = np.clip((3.8 - dist_out) / 1.8, 0.0, 1.0)
            ext_w = np.where(outside_dark_outline, ext_pale * ext_dist_w * strength, 0.0)
            out_rgb = out_rgb * (1.0 - ext_w[:, :, None]) + local_ink_rgb * ext_w[:, :, None]

        # Handle bottom-center soft-outline lip rim on filled mouths where outermost 1-2.5px
        # picked up pale face skin brighter than the adjacent opaque interior right behind it
        very_outer = is_filled_comp & (roi_a >= 0.84) & (dist_out <= 2.8) & (~outside_dark_outline)
        if np.any(very_outer):
            inner_mask = is_filled_comp & (dist_out >= 3.5) & (dist_out <= 8.0)
            if np.any(inner_mask):
                _, (ny_i, nx_i) = distance_transform_edt(~inner_mask, return_indices=True)
                inner_rgb = roi_rgb[ny_i, nx_i]
                inner_lum = _rgb_luminance(inner_rgb)
                skin_bleed = very_outer & (lum > inner_lum + 5.0) & (lum > local_ink_lum + 30.0)
                if np.any(skin_bleed):
                    target_edge = inner_rgb * 0.45 + local_ink_rgb * 0.55
                    sb_w = np.where(
                        skin_bleed,
                        np.clip((lum - inner_lum - 2.0) / 16.0, 0.0, 1.0) * np.clip((3.0 - dist_out) / 1.8, 0.0, 1.0) * strength,
                        0.0,
                    )
                    out_rgb = out_rgb * (1.0 - sb_w[:, :, None]) + target_edge * sb_w[:, :, None]

    # 5. On thin dark lineart strokes (`mouth_closed`, `nose`, eyelid crease, lashes):
    #    re-matte skin-contaminated pixels (including alpha=255 halo rings!) with
    #    optical-density-preserving alpha so dark checkerboards show ZERO white halo
    #    and skin composites stay razor-sharp without stroke bloating!
    if np.any(thin_zone):
        nz_thin = thin_zone & (roi_a > 0.02)
        if np.any(nz_thin):
            l_bg = float(np.clip(np.percentile(lum[nz_thin], 98) + 18.0, 242.0, 255.0))
            thin_excess = lum - (local_ink_lum + 8.0)
            p_thin = np.where(
                nz_thin & (thin_excess > 0.0),
                np.clip(thin_excess / 18.0, 0.0, 1.0) * strength,
                0.0,
            )
            if np.any(p_thin > 0.0):
                out_rgb = out_rgb * (1.0 - p_thin[:, :, None]) + local_ink_rgb * p_thin[:, :, None]
                opt_density = np.clip((l_bg - lum) / np.maximum(l_bg - local_ink_lum, 45.0), 0.0, 1.0)
                opt_density = np.power(opt_density, 1.08)
                a_rematted = roi_a * opt_density
                out_a = out_a * (1.0 - p_thin) + a_rematted * p_thin

    # 6. Trim microscopic noise dust smoothly below `alpha_trim`
    if alpha_trim > 0.0:
        trim_hi = min(alpha_trim * 1.85, 0.25)
        ramp = np.clip((out_a - alpha_trim) / max(trim_hi - alpha_trim, 1e-4), 0.0, 1.0)
        out_a = np.where(out_a < alpha_trim, 0.0, np.where(out_a < trim_hi, out_a * ramp, out_a))

    # Clean RGB on zero-alpha pixels (zero out completely transparent pixels)
    zero_m = out_a <= (0.5 / 255.0)
    out_rgb[zero_m] = 0.0
    out_a[zero_m] = 0.0

    out[y0:y1, x0:x1, :3] = np.clip(np.round(out_rgb), 0, 255).astype(np.uint8)
    out[y0:y1, x0:x1, 3] = np.clip(np.round(out_a * 255.0), 0, 255).astype(np.uint8)
    return out


# ---------------------------------------------------------------------------
# 2. Face Base Chin / Jawline White-Halo Cleanup
# ---------------------------------------------------------------------------

def clean_face_base_chin_edge(
    face_rgba: np.ndarray,
    chin_y: float,
    eye_y: float,
    s: float = 3.556,
) -> np.ndarray:
    """
    Eliminate the white / pale-beige outer halo strictly along the lower jaw,
    chin, and cheek contour of `face_base` (below `eye_y - 40*s`).

    Uses the face's own dark jawline contour as a topological barrier:
      - Everything inside the face (skin, soft cheek blush, nose/eye zone) is
        strictly preserved 100% untouched.
      - Any leaked pale/white pixels outside the dark jawline (such as neck/bg
        bleed under the chin V) are pulled cleanly to the nearest warm-brown jaw
        lineart color within a crisp ~2px outer AA feather and faded cleanly to
        zero beyond the AA rim.
      - Faint sub-0.08 white mist pixels below `eye_y - 40*s` are cleanly trimmed.

    Works seamlessly on both full-canvas `(4096, 3072, 4)` arrays and cropped
    `face_base.png` ROIs.

    Args:
        face_rgba: `(H, W, 4)` uint8 RGBA face layer.
        chin_y: Chin Y coordinate (full-canvas or local matching `face_rgba`).
        eye_y: Eye center Y coordinate (same coordinate frame as `chin_y`).
        s: Resolution scale relative to 864px base width (`3.556` for 3072x4096 4K).

    Returns:
        Polished `(H, W, 4)` uint8 RGBA copy of `face_rgba`.
    """
    if face_rgba.ndim != 3 or face_rgba.shape[2] != 4:
        raise ValueError(f"Expected (H, W, 4) RGBA array, got {face_rgba.shape}")

    out = face_rgba.copy()
    H_full, W_full = face_rgba.shape[:2]
    bbox = _alpha_bbox(face_rgba[:, :, 3], thresh=1, pad=max(20, int(round(6.0 * s))))
    if bbox is None:
        return out

    y0, y1, x0, x1 = bbox
    roi = face_rgba[y0:y1, x0:x1]
    rh, rw = roi.shape[:2]
    roi_rgb = roi[:, :, :3].astype(np.float32)
    roi_a = roi[:, :, 3].astype(np.float32) / 255.0
    lum = _rgb_luminance(roi_rgb)

    # Resolve local coordinates gracefully even if full-canvas chin_y/eye_y were passed with a cropped PNG
    ys_opaque = np.where(face_rgba[:, :, 3] > 120)[0]
    y_max_full = float(ys_opaque.max()) if len(ys_opaque) > 0 else float(y1 - 1)
    if chin_y > H_full + 24.0:
        y_offset = float(chin_y) - y_max_full
        eye_y_l = (float(eye_y) - y_offset) - y0
    else:
        eye_y_l = float(eye_y) - y0

    y_start = eye_y_l - 40.0 * float(s)
    yy = np.arange(rh, dtype=np.float32)[:, None]
    feather = max(6.0, 2.2 * float(s))
    y_zone = np.clip((yy - (y_start - feather * 0.5)) / feather, 0.0, 1.0)
    y_zone_2d = np.broadcast_to(y_zone, (rh, rw))

    # 1. Measure distance inward from transparency & sample lower-face skin luminance
    rim_px = max(12.0, 4.8 * float(s))
    fg_bin = (roi_a >= 0.08).astype(np.uint8)
    dist_out = cv2.distanceTransform(fg_bin, cv2.DIST_L2, 5)

    skin_core = (y_zone_2d > 0.5) & (dist_out > rim_px) & (roi_a >= 0.90)
    if int(skin_core.sum()) < 100:
        skin_core = (dist_out > rim_px * 0.6) & (roi_a >= 0.85)
    skin_lum = float(np.median(lum[skin_core])) if np.any(skin_core) else 242.0

    # 2. Identify the true opaque dark warm-brown jaw/chin outline strictly in the outer perimeter band.
    #    Measure true jaw ink luminance first so grey/beige leaked halo pixels (lum=105..155)
    #    NEVER get misclassified as dark jawline!
    cand_dark = (y_zone_2d > 0.05) & (dist_out <= rim_px) & (roi_a >= 0.85) & (lum < skin_lum - 55.0)
    if int(cand_dark.sum()) < 20:
        # No dark jaw outline present (lineless art style): only trim faint sub-0.08 mist
        out_a = roi_a.copy()
        mist = (y_zone_2d > 0.2) & (out_a < 0.08)
        out_a[mist] = 0.0
        out[y0:y1, x0:x1, 3] = np.clip(np.round(out_a * 255.0), 0, 255).astype(np.uint8)
        return out

    jaw_ink_lum = float(np.percentile(lum[cand_dark], 22))
    dark_thr = min(jaw_ink_lum + 50.0, skin_lum - 85.0, 96.0)
    dark_jaw = (y_zone_2d > 0.05) & (dist_out <= rim_px) & (roi_a >= 0.72) & (lum <= dark_thr)
    if int(dark_jaw.sum()) < 20:
        dark_jaw = cand_dark

    # Canonical crisp dark jaw ink samples for nearest-color pull
    dark_jaw_core = dark_jaw & (roi_a >= 0.85) & (lum <= min(jaw_ink_lum + 32.0, 82.0))
    if int(dark_jaw_core.sum()) < 20:
        dark_jaw_core = dark_jaw

    _, (dj_y, dj_x) = distance_transform_edt(~dark_jaw_core, return_indices=True)
    nearest_jaw_rgb = cv2.GaussianBlur(roi_rgb[dj_y, dj_x].astype(np.float32), (3, 3), 0)
    nearest_jaw_lum = _rgb_luminance(nearest_jaw_rgb)

    # Subpixel-smooth Euclidean distance from dark jawline + nearest dark_jaw index
    dist_to_dj, (any_dj_y, any_dj_x) = distance_transform_edt(~dark_jaw, return_indices=True)
    dist_to_dj = dist_to_dj.astype(np.float32)
    dist_to_dj_smooth = cv2.GaussianBlur(dist_to_dj, (3, 3), 0.75)

    # 3. Exact Euclidean outside-vs-inside separation (NO flood-fill leaks, ZERO inner skin damage!):
    #    A pixel is strictly OUTSIDE the dark jawline iff it is closer to the transparent outside
    #    than its nearest dark jawline pixel (`dist_out < dist_out[nearest_dj]`)!
    #    Moving inward from dark_jaw into cheek skin/blush ALWAYS strictly increases `dist_out`,
    #    so 0 pixels on the inner edge of the jawline or cheek blush can EVER be touched!
    dist_out_fine = cv2.distanceTransform((roi_a >= 0.03).astype(np.uint8), cv2.DIST_L2, 5)
    nearest_dj_dist_out = dist_out_fine[any_dj_y, any_dj_x]

    exterior = (
        (y_zone_2d > 0.0)
        & (roi_a > 0.0)
        & (~dark_jaw)
        & (dist_out_fine + 0.15 < nearest_dj_dist_out)
        & (dist_to_dj <= rim_px)
    )
    # Also catch isolated stray dust/mist floating completely outside the face (dist_out_fine == 0)
    stray_mist = (y_zone_2d > 0.0) & (roi_a > 0.0) & (roi_a < 0.08) & (dist_out_fine <= 1.5) & (~dark_jaw)
    exterior = exterior | stray_mist

    out_rgb = roi_rgb.copy()
    out_a = roi_a.copy()

    # 4. Clean leaked exterior pale halo (e.g. 7px beige chin shadow sticking out past chin line!)
    #    Smoothstep falloff preserves genuine clean cheek subpixel AA 100% untouched
    #    while smoothly extinguishing wide leaked beige chin blobs beyond ~2.5px!
    aa_w = max(2.2, 0.70 * float(s))  # ~2.49px silky AA feather at 4K
    if np.any(exterior):
        # Pull warm-brown jaw lineart color cleanly into the entire exterior AA rim
        ext_rgb_w = y_zone_2d * exterior.astype(np.float32)
        out_rgb = out_rgb * (1.0 - ext_rgb_w[:, :, None]) + nearest_jaw_rgb * ext_rgb_w[:, :, None]

        # Smoothstep alpha ceiling beyond dark jaw line: preserves clean 1-2px cheek AA untouched,
        # attenuates wide leaked chin halos (`dist = 2..7px`) smoothly to zero!
        t_ext = np.clip((dist_to_dj_smooth - 0.85) / max(aa_w, 1.0), 0.0, 1.0)
        max_ext_a = 1.0 - t_ext * t_ext * (3.0 - 2.0 * t_ext)
        capped_a = np.minimum(roi_a, max_ext_a)
        capped_a = np.where(dist_to_dj_smooth > aa_w + 1.2, 0.0, capped_a)
        out_a = np.where(exterior, roi_a * (1.0 - y_zone_2d) + capped_a * y_zone_2d, out_a)

    # 5. Also pull dark jaw ink into any pale semi-transparent outer AA pixels of dark_jaw itself
    outer_aa = (
        (y_zone_2d > 0.0)
        & (out_a > 0.0)
        & (out_a < 0.94)
        & (exterior | (dark_jaw & (dist_out_fine <= nearest_dj_dist_out + 0.5)))
        & (dist_out <= rim_px)
    )
    if np.any(outer_aa):
        aa_excess = np.maximum(0.0, _rgb_luminance(out_rgb) - (nearest_jaw_lum + 6.0))
        aa_w_blend = np.where(outer_aa, np.clip(aa_excess / 18.0, 0.0, 1.0) * y_zone_2d, 0.0)
        out_rgb = out_rgb * (1.0 - aa_w_blend[:, :, None]) + nearest_jaw_rgb * aa_w_blend[:, :, None]

    # 6. Tighten faint sub-0.08 white mist strictly beyond the clean 1.8px jaw AA feather
    mist_zone = (y_zone_2d > 0.15) & exterior & (dist_to_dj_smooth > 1.8) & (out_a > 0.0) & (out_a < 0.09)
    if np.any(mist_zone):
        mist_ramp = np.clip((out_a - 0.06) / 0.03, 0.0, 1.0)
        new_mist_a = np.where(out_a < 0.06, 0.0, out_a * mist_ramp)
        out_a = np.where(mist_zone, out_a * (1.0 - y_zone_2d) + new_mist_a * y_zone_2d, out_a)

    # Clean RGB on zero-alpha pixels
    zero_m = out_a <= (0.5 / 255.0)
    out_rgb[zero_m] = 0.0
    out_a[zero_m] = 0.0

    out[y0:y1, x0:x1, :3] = np.clip(np.round(out_rgb), 0, 255).astype(np.uint8)
    out[y0:y1, x0:x1, 3] = np.clip(np.round(out_a * 255.0), 0, 255).astype(np.uint8)
    return out


# ---------------------------------------------------------------------------
# 3. Round / Smooth-Oval Live2D Eyeball / Iris Reconstruction
# ---------------------------------------------------------------------------

def reconstruct_round_iris(
    iris_rgba: np.ndarray,
    center_xy: Optional[tuple[float, float]] = None,
    s: float = 3.556,
) -> tuple[np.ndarray, dict[str, Any]]:
    """
    Transform a half-lidded, flat-topped, flat-bottomed extracted iris into a
    genuinely round / smooth-oval full Live2D eyeball (`ry ~= rx * 1.02..1.08`).

    Algorithm:
      1. Extracts a generous working ROI around the iris (handles both full-canvas
         4K layers and cropped iris PNGs without clipping).
      2. Fits a smooth ellipse `(cx, cy, rx, ry)` directly to the authentic curved
         left & right flanks (excluding flat eyelid cuts), keeping `ry/rx in [1.02, 1.08]`.
      3. Preserves 100% of the authentic original iris & pupil inside the valid
         interior core while identifying old flat-cut top/bottom seams.
      4. Smoothly extrapolates & shades the hidden upper arc (matching the upper
         shaded iris tone with subtle natural top-shadow gradient) AND hidden lower
         arc (preserving luminous lower iris glow) across columns with zero streaks.
      5. Samples the iris's own dark outer limbal ring thickness & top/bottom colors
         from the authentic flanks and paints a continuous curved outer limbal ring
         along the completed upper & lower arcs.
      6. Clips to an exact uniform-2px-AA smooth elliptical mask (`dist <= 1.0`) and
         defringes the circular outer limbal ring for zero white halo.

    Args:
        iris_rgba: `(H, W, 4)` uint8 RGBA iris layer (full canvas or cropped ROI).
        center_xy: Optional `(cx, cy)` hint in `iris_rgba` pixel coordinates.
        s: Resolution scale (`3.556` for 3072x4096 4K).

    Returns:
        `(polished_iris_rgba, info_dict)` where `polished_iris_rgba` has the same
        shape as `iris_rgba` and `info_dict` contains fitted ellipse geometry and
        before/after roundness & halo metrics.
    """
    if iris_rgba.ndim != 3 or iris_rgba.shape[2] != 4:
        raise ValueError(f"Expected (H, W, 4) RGBA array, got {iris_rgba.shape}")

    out = iris_rgba.copy()
    H_full, W_full = iris_rgba.shape[:2]

    ys_nz, xs_nz = np.where(iris_rgba[:, :, 3] > 20)
    if len(xs_nz) < 30:
        return out, {"status": "empty"}

    raw_w = int(xs_nz.max() - xs_nz.min() + 1)
    raw_h = int(ys_nz.max() - ys_nz.min() + 1)
    pad = max(int(round(max(raw_w, raw_h) * 0.75)), int(round(20.0 * s)), 36)
    y0 = max(0, int(ys_nz.min()) - pad)
    y1 = min(H_full, int(ys_nz.max()) + pad + 1)
    x0 = max(0, int(xs_nz.min()) - pad)
    x1 = min(W_full, int(xs_nz.max()) + pad + 1)

    roi = iris_rgba[y0:y1, x0:x1].copy()
    rh, rw = roi.shape[:2]
    roi_rgb = roi[:, :, :3].astype(np.float32)
    roi_a = roi[:, :, 3].astype(np.float32) / 255.0
    lum = _rgb_luminance(roi_rgb)

    # 1. Isolate main iris component & measure original geometry
    fg_raw = (roi_a > 0.50).astype(np.uint8)
    num_c, lbl, stats, _ = cv2.connectedComponentsWithStats(fg_raw, connectivity=8)
    if num_c <= 1:
        return out, {"status": "empty"}
    main_id = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    fg = (lbl == main_id).astype(np.uint8)
    orig_circ = _mask_circularity(fg)

    fys, fxs = np.where(fg > 0)
    iy_min, iy_max = int(fys.min()), int(fys.max())
    ix_min, ix_max = int(fxs.min()), int(fxs.max())
    orig_bh = iy_max - iy_min + 1
    orig_bw = ix_max - ix_min + 1

    # Measure row-by-row horizontal spans on the clean mid-band
    row_spans = []
    for y in range(iy_min, iy_max + 1):
        rxs = np.where(fg[y] > 0)[0]
        if len(rxs) >= 10:
            row_spans.append((y, float(rxs[0]), float(rxs[-1]), float(rxs[-1] - rxs[0] + 1)))
    if len(row_spans) < 8:
        return out, {"status": "too_small"}

    max_w = max(r[3] for r in row_spans)
    rx0 = 0.5 * max_w
    wide_rows = [r for r in row_spans if r[3] >= max_w * 0.94]
    cx_init = float(np.mean([0.5 * (r[1] + r[2]) for r in wide_rows]))
    cy_wide = float(np.mean([r[0] for r in wide_rows]))

    # Optional pupil-center hint (often slightly below cy_wide and near true vertical center)
    dist_fg = cv2.distanceTransform(fg, cv2.DIST_L2, 5)
    interior_m = dist_fg > max(rx0 * 0.22, 5.0)
    pupil_cy = cy_wide
    if np.any(interior_m):
        p_thr = min(float(np.percentile(lum[interior_m], 20)) + 15.0, 125.0)
        p_cand = interior_m & (lum < p_thr)
        if int(p_cand.sum()) >= 20:
            pys = np.where(p_cand)[0]
            pupil_cy = float(np.mean(pys))

    # Use provided center_xy as gentle initial guess if in-bounds
    if center_xy is not None:
        hint_cx = float(center_xy[0]) - x0
        hint_cy = float(center_xy[1]) - y0
        if abs(hint_cx - cx_init) < rx0 * 0.35:
            cx_init = 0.65 * cx_init + 0.35 * hint_cx
        if abs(hint_cy - cy_wide) < rx0 * 0.45:
            cy_init = 0.5 * (0.5 * (cy_wide + pupil_cy) + hint_cy)
        else:
            cy_init = 0.5 * (cy_wide + pupil_cy)
    else:
        cy_init = 0.5 * (cy_wide + pupil_cy)

    # 2. Fit smooth oval `(cx, cy, rx, ry)` strictly to the authentic curved left/right flanks
    #    Skip top 23% (slanted upper eyelid cut) and bottom 10% (flat lower eyelid cut)
    y_flank_lo = iy_min + int(round(orig_bh * 0.23))
    y_flank_hi = iy_max - int(round(orig_bh * 0.10))
    flank_pts = []
    for y, xl, xr, w_r in row_spans:
        if y_flank_lo <= y <= y_flank_hi and w_r >= max_w * 0.52:
            flank_pts.append((xl, float(y)))
            flank_pts.append((xr, float(y)))
    flank_pts_arr = np.array(flank_pts, dtype=np.float64)

    if len(flank_pts_arr) >= 12:
        rx_lo, rx_hi = rx0 * 0.94, rx0 * 1.05
        cy_lo, cy_hi = max(iy_min - rx0 * 0.25, 2.0), min(iy_max, rh - 3.0)
        # Keep ry/rx strictly in the smooth-oval sweet spot [1.02, 1.08]
        ry_init = rx0 * 1.05

        def _ell_residuals(p: np.ndarray) -> np.ndarray:
            cx_p, cy_p, rx_p, ratio_p = p
            ry_p = rx_p * ratio_p
            d = np.sqrt(((flank_pts_arr[:, 0] - cx_p) / rx_p) ** 2 + ((flank_pts_arr[:, 1] - cy_p) / ry_p) ** 2) - 1.0
            # Mild priors keeping aspect ratio smooth (~1.05) and center near natural pupil/flank midpoint
            p_ratio = (ratio_p - 1.05) * 0.35
            p_cy = ((cy_p - cy_init) / max(rx0, 1.0)) * 0.12
            return np.concatenate([d, np.array([p_ratio, p_cy])])

        sol = least_squares(
            _ell_residuals,
            x0=np.array([cx_init, cy_init, rx0, 1.05], dtype=np.float64),
            bounds=(
                [cx_init - rx0 * 0.12, cy_lo, rx_lo, 1.02],
                [cx_init + rx0 * 0.12, cy_hi, rx_hi, 1.08],
            ),
        )
        cx, cy, rx, aspect_r = [float(v) for v in sol.x]
        # Nudge rx by +0.5px so the oval hugs authentic flanks without shaving 1px off sides
        rx = rx + 0.5
        ry = rx * aspect_r
    else:
        cx, cy = cx_init, cy_init
        rx = rx0 + 0.5
        ry = rx * 1.05

    # Tight-crop guard: if caller passed a tightly cropped PNG lacking vertical headroom,
    # keep the smooth oval cleanly inside `[2.5, rh - 2.5]` without shifting the pupil!
    max_ry_fit = min(cy - 2.5, (rh - 2.5) - cy)
    if max_ry_fit < ry and max_ry_fit >= rx * 0.96:
        ry = float(max_ry_fit)
        # Keep aspect ratio gently round even inside tight crops
        if ry < rx * 1.02:
            rx = min(rx, ry / 1.02)

    # 3. Build elliptical coordinate grid & exact Euclidean pixel distance to ellipse boundary
    yy, xx = np.mgrid[0:rh, 0:rw].astype(np.float32)
    dx = xx - cx
    dy = yy - cy
    r_ell = np.sqrt((dx / max(rx, 1.0)) ** 2 + (dy / max(ry, 1.0)) ** 2)
    # Gradient magnitude of r_ell on the ellipse: exact local pixel-per-radius conversion
    grad_r = np.sqrt((dx / max(rx * rx, 1.0)) ** 2 + (dy / max(ry * ry, 1.0)) ** 2)
    signed_dist_px = np.where(
        r_ell > 1e-4,
        (1.0 - r_ell) / np.maximum(grad_r / np.maximum(r_ell, 1e-4), 1e-6),
        min(rx, ry),
    )

    # 4. Sample authentic outer limbal ring thickness & upper/lower ink colors from mid flanks
    flank_band = (np.abs(dy) <= ry * 0.38) & (r_ell >= 0.78) & (r_ell <= 1.01) & (roi_a >= 0.85)
    inner_ref = (r_ell <= 0.72) & (roi_a >= 0.90)
    iris_inner_lum = float(np.percentile(lum[inner_ref], 65)) if np.any(inner_ref) else 190.0

    # Measure dark limbal ring color on upper flanks vs lower flanks (use p25 for rich symmetrical ink)
    outer_flank = flank_band & (r_ell >= 0.87)
    if int(outer_flank.sum()) >= 15:
        fl_lums = lum[outer_flank]
        fl_dark_thr = min(float(np.percentile(fl_lums, 28)) + 8.0, iris_inner_lum - 50.0)
        limbal_dark_px = outer_flank & (lum <= fl_dark_thr)
        if not np.any(limbal_dark_px):
            limbal_dark_px = outer_flank & (lum <= float(np.percentile(fl_lums, 25)))
        limbal_rgb = np.median(roi_rgb[limbal_dark_px], axis=0).astype(np.float32)
    else:
        limbal_rgb = np.array([45.0, 26.0, 18.0], dtype=np.float32)

    # Separate upper vs lower flank limbal tint for authentic anime shading
    up_flank_dark = (dy < 0.0) & (dy >= -ry * 0.45) & (r_ell >= 0.87) & (roi_a >= 0.85) & (lum <= float(_rgb_luminance(limbal_rgb)) + 20.0)
    dn_flank_dark = (dy > 0.0) & (dy <= ry * 0.55) & (r_ell >= 0.87) & (roi_a >= 0.85) & (lum <= float(_rgb_luminance(limbal_rgb)) + 32.0)
    limbal_rgb_top = np.median(roi_rgb[up_flank_dark], axis=0).astype(np.float32) if int(up_flank_dark.sum()) >= 12 else limbal_rgb * 0.88
    limbal_rgb_bot = np.median(roi_rgb[dn_flank_dark], axis=0).astype(np.float32) if int(dn_flank_dark.sum()) >= 12 else np.clip(limbal_rgb * 1.15 + 5.0, 0, 255)
    limbal_lum = float(_rgb_luminance(limbal_rgb))

    # Measure limbal ring width in pixels from left/right radial profiles
    limbal_widths = []
    ring_lum_cut = limbal_lum + (iris_inner_lum - limbal_lum) * 0.42
    for y_row in range(max(0, int(cy - ry * 0.25)), min(rh, int(cy + ry * 0.25) + 1), 2):
        rxs = np.where(fg[y_row] > 0)[0]
        if len(rxs) < int(rx * 1.4):
            continue
        # Scan inward from left & right edges
        for start_x, step in ((int(rxs[0]), 1), (int(rxs[-1]), -1)):
            w_cnt = 0
            for k in range(int(rx * 0.28)):
                xk = start_x + step * k
                if 0 <= xk < rw and lum[y_row, xk] < ring_lum_cut:
                    w_cnt += 1
                elif w_cnt >= 2:
                    break
            if 2 <= w_cnt <= int(rx * 0.25):
                limbal_widths.append(float(w_cnt))
    limbal_px = float(np.clip(np.median(limbal_widths), max(3.5, 1.0 * s), rx * 0.16)) if limbal_widths else max(5.5, 1.6 * s)
    limbal_frac = limbal_px / max(rx, 1.0)

    # 5. Distinguish 100% authentic interior vs old flat-cut top/bottom seams
    orig_dist_in = cv2.distanceTransform((roi_a >= 0.72).astype(np.uint8), cv2.DIST_L2, 5)
    cut_strip_px = max(5.0, limbal_px * 1.15)
    # Any original boundary pixel located well INSIDE the target smooth oval (r_ell < 0.96)
    # on the upper or lower caps is a flat eyelid cut that must be smoothed & extended!
    # Also gently smooth out thick dark corner wedges where the slanted upper lid met the flanks.
    in_upper_cap = (dy < -ry * 0.18) & (r_ell < 0.96)
    in_upper_corner_wedge = (dy < -ry * 0.34) & (r_ell > 0.78) & (lum < limbal_lum + 38.0)
    in_lower_cap = (dy > ry * 0.35) & (r_ell < 0.96)
    old_cut_seam = ((orig_dist_in < cut_strip_px) & (in_upper_cap | in_lower_cap)) | in_upper_corner_wedge
    # Authentic preserved core: interior + authentic left/right curved flanks
    valid_orig = (roi_a >= 0.85) & (r_ell <= 1.02) & (~old_cut_seam)
    # Clean interior body pixels (excluding outer dark limbal ring) for color extrapolation
    clean_body = valid_orig & (r_ell < 1.0 - limbal_frac * 1.15) & (lum > limbal_lum + 22.0)

    # 6. Synthesize seamless column-continuous fill for hidden UPPER dome & hidden LOWER arc
    x_ell_lo = max(0, int(math.floor(cx - rx - 3)))
    x_ell_hi = min(rw - 1, int(math.ceil(cx + rx + 3)))
    nx_cols = x_ell_hi - x_ell_lo + 1

    top_y_arr = np.full(nx_cols, cy - ry * 0.25, dtype=np.float32)
    top_col_arr = np.zeros((nx_cols, 3), dtype=np.float32)
    top_valid = np.zeros(nx_cols, dtype=bool)

    bot_y_arr = np.full(nx_cols, cy + ry * 0.40, dtype=np.float32)
    bot_col_arr = np.zeros((nx_cols, 3), dtype=np.float32)
    bot_valid = np.zeros(nx_cols, dtype=bool)

    sample_win = max(6, int(round(ry * 0.14)))
    for ci, x in enumerate(range(x_ell_lo, x_ell_hi + 1)):
        # Upper clean iris samples (above cy, strictly excluding pupil & dark flanks)
        ys_u = np.where(clean_body[:, x] & (yy[:, 0] < cy - ry * 0.08))[0]
        if len(ys_u) >= 3:
            y_t = int(ys_u.min())
            y_band = ys_u[ys_u <= y_t + sample_win]
            # Exclude dark pupil pixels if a narrow column touches the pupil top
            col_px = roi_rgb[y_band, x]
            col_l = _rgb_luminance(col_px)
            bright_keep = col_l >= float(np.percentile(col_l, 35))
            top_y_arr[ci] = float(y_t)
            top_col_arr[ci] = np.median(col_px[bright_keep], axis=0)
            top_valid[ci] = True

        # Lower clean luminous iris samples (below cy, strictly excluding pupil & dark flanks)
        ys_b = np.where(clean_body[:, x] & (yy[:, 0] > cy + ry * 0.12))[0]
        if len(ys_b) >= 3:
            y_b = int(ys_b.max())
            y_band = ys_b[ys_b >= y_b - sample_win]
            col_px = roi_rgb[y_band, x]
            col_l = _rgb_luminance(col_px)
            bright_keep = col_l >= float(np.percentile(col_l, 45))
            bot_y_arr[ci] = float(y_b)
            bot_col_arr[ci] = np.median(col_px[bright_keep], axis=0)
            bot_valid[ci] = True

    smooth_sig = max(3.0, rx * 0.085)
    top_col_smooth = _smooth_1d_valid(top_col_arr, top_valid, sigma=smooth_sig)
    top_y_smooth = _smooth_1d_valid(top_y_arr, top_valid, sigma=max(2.0, rx * 0.05))
    bot_col_smooth = _smooth_1d_valid(bot_col_arr, bot_valid, sigma=smooth_sig)
    bot_y_smooth = _smooth_1d_valid(bot_y_arr, bot_valid, sigma=max(2.0, rx * 0.05))

    # Build full 2D synthesized fill field across the ROI
    synth_rgb = roi_rgb.copy()
    xs_idx = np.clip(np.arange(rw) - x_ell_lo, 0, nx_cols - 1)
    top_col_2d = top_col_smooth[xs_idx][None, :, :]  # (1, rw, 3)
    top_y_2d = top_y_smooth[xs_idx][None, :]         # (1, rw)
    bot_col_2d = bot_col_smooth[xs_idx][None, :, :]
    bot_y_2d = bot_y_smooth[xs_idx][None, :]

    # Upper dome fill: matches upper iris tone + gentle anime top-lid shadow darkening toward top pole
    dy_up = np.maximum(0.0, top_y_2d - yy)
    top_shade = 1.0 - 0.18 * np.clip(dy_up / max(ry * 0.45, 1.0), 0.0, 1.0)
    # Slight radial darkening near the outer dome curve for rich depth
    rad_shade_up = 1.0 - 0.10 * np.clip((r_ell - 0.65) / 0.35, 0.0, 1.0)
    upper_fill_rgb = np.clip(top_col_2d * (top_shade * rad_shade_up)[:, :, None], 0.0, 255.0)

    # Lower arc fill: preserves bright luminous lower iris glow cleanly right down to lower limbal ring
    dy_dn = np.maximum(0.0, yy - bot_y_2d)
    bot_glow = 1.0 - 0.04 * np.clip(dy_dn / max(ry * 0.30, 1.0), 0.0, 1.0)
    lower_fill_rgb = np.clip(bot_col_2d * bot_glow[:, :, None], 0.0, 255.0)

    # Combine upper and lower synthesized fields smoothly around cy
    up_dn_t = np.clip((yy - (cy - ry * 0.10)) / max(ry * 0.25, 1.0), 0.0, 1.0)[:, :, None]
    synth_rgb = upper_fill_rgb * (1.0 - up_dn_t) + lower_fill_rgb * up_dn_t

    # 7. Feather authentic original artwork seamlessly into synthesized upper/lower arcs
    #    Deep inside valid_orig (including 100% of pupil & authentic left/right flanks): orig_w = 1.0!
    valid_dist = cv2.distanceTransform(valid_orig.astype(np.uint8), cv2.DIST_L2, 5)
    feather_px = max(5.0, rx * 0.11)
    orig_w = np.clip(valid_dist / feather_px, 0.0, 1.0)
    # Preserve authentic left & right curved flanks right up to r_ell=1.0 without feathering away their real limbal ring!
    authentic_flanks = (np.abs(dy) <= ry * 0.38) & (roi_a >= 0.80) & (r_ell <= 1.02)
    orig_w = np.where(authentic_flanks, np.maximum(orig_w, np.clip(roi_a, 0.0, 1.0)), orig_w)
    # Smooth orig_w slightly so blend transition is 100% invisible
    orig_w = cv2.GaussianBlur(orig_w.astype(np.float32), (5, 5), 0)
    # Never let old flat-cut outside pixels (where orig roi_a was 0) leak black into the extension!
    orig_w = orig_w * np.clip((roi_a - 0.55) / 0.35, 0.0, 1.0)

    comp_rgb = roi_rgb * orig_w[:, :, None] + synth_rgb * (1.0 - orig_w[:, :, None])

    # 8. Paint continuous curved dark outer limbal ring along the smooth oval perimeter!
    #    Top arc uses slightly richer limbal width (1.08x) and darker top ink;
    #    Bottom arc uses clean sleek anime lower limbal width (0.76x) and warm lower ink!
    theta_y = np.clip(dy / max(ry, 1.0), -1.0, 1.0)  # -1 at top pole, +1 at bottom pole
    ring_scale = np.where(
        theta_y < 0.0,
        1.0 + 0.12 * (-theta_y),
        1.0 - 0.24 * theta_y,
    )
    local_ring_px = limbal_px * ring_scale
    # Inner soft transition width (~2.5px at 4K) matching authentic anime iris edge softness
    ring_soft_px = max(2.2, limbal_px * 0.42)
    # Full strength at signed_dist_px <= local_ring_px - ring_soft_px, smoothly fading inward
    ring_profile = np.clip((local_ring_px - signed_dist_px) / max(ring_soft_px, 1.0), 0.0, 1.0)
    # Smoothstep curve for organic hand-painted falloff
    ring_profile = ring_profile * ring_profile * (3.0 - 2.0 * ring_profile)

    # Interpolate limbal ring ink color smoothly from top pole to bottom pole
    t_ring_col = np.clip((theta_y + 0.5) / 1.1, 0.0, 1.0)[:, :, None]
    ring_col_2d = limbal_rgb_top[None, None, :] * (1.0 - t_ring_col) + limbal_rgb_bot[None, None, :] * t_ring_col

    # Apply the continuous limbal ring cleanly:
    #   - Full strength on completed top/bottom arcs (where orig_w < 1) and outer 3.5px rim everywhere
    #   - Gentle darkening-only reinforcement along flanks so authentic flanks stay 100% crisp & seamless
    need_ring_w = np.maximum(
        1.0 - orig_w,
        np.clip((3.5 - signed_dist_px) / 2.5, 0.0, 1.0),
    )
    # Also ensure smooth continuous lower & upper limbal ring right across old flat corners
    cap_zone = np.clip((np.abs(theta_y) - 0.32) / 0.25, 0.0, 1.0)
    need_ring_w = np.maximum(need_ring_w, cap_zone * 0.96)
    ring_alpha = np.clip(ring_profile * need_ring_w, 0.0, 1.0)

    # Darken/blend smoothly toward limbal ink (never brighten an even darker authentic flank pixel!)
    blended_ring = comp_rgb * (1.0 - ring_alpha[:, :, None]) + ring_col_2d * ring_alpha[:, :, None]
    comp_lum = _rgb_luminance(comp_rgb)
    ring_lum_2d = _rgb_luminance(ring_col_2d)
    # On outer AA rim (signed_dist_px <= 2.5), always force ring color so ZERO pale/white halo survives
    force_outer = signed_dist_px <= 2.5
    comp_rgb = np.where(
        (force_outer | (comp_lum > ring_lum_2d))[:, :, None],
        blended_ring,
        comp_rgb,
    )

    # 9. Crisp smooth elliptical alpha mask (uniform 2.0px AA edge along the entire oval!)
    aa_px = max(1.8, 0.56 * float(s))
    target_a = np.clip((signed_dist_px + aa_px * 0.5) / aa_px, 0.0, 1.0)

    # Zero RGB on fully transparent pixels outside the smooth oval
    zero_m = target_a <= (0.5 / 255.0)
    comp_rgb[zero_m] = 0.0
    target_a[zero_m] = 0.0

    new_roi = np.dstack([
        np.clip(np.round(comp_rgb), 0, 255).astype(np.uint8),
        np.clip(np.round(target_a * 255.0), 0, 255).astype(np.uint8),
    ])

    # 10. Final defringe pass on outer circular limbal ring -> guarantees ZERO white halo!
    new_roi = defringe_dark_outline_rgba(
        new_roi,
        dark_ink_rgb=limbal_rgb_bot,
        edge_band_px=max(4, int(round(1.2 * s))),
        alpha_trim=0.03,
        strength=1.0,
    )

    out[y0:y1, x0:x1] = new_roi

    # Measure post-reconstruction roundness & geometry metrics
    new_fg = (new_roi[:, :, 3] > 128).astype(np.uint8)
    new_circ = _mask_circularity(new_fg)
    nys, nxs = np.where(new_fg > 0)
    new_y_min, new_y_max = int(nys.min()), int(nys.max())
    new_x_min, new_x_max = int(nxs.min()), int(nxs.max())
    pale_before = _measure_pale_rim_stats(roi, limbal_lum)
    pale_after = _measure_pale_rim_stats(new_roi, limbal_lum)

    info = {
        "status": "ok",
        "center": [round(float(cx + x0), 2), round(float(cy + y0), 2)],
        "rx": round(float(rx), 2),
        "ry": round(float(ry), 2),
        "iris_radius": round(float(0.5 * (rx + ry)), 2),
        "aspect_ratio": round(float(ry / max(rx, 1.0)), 3),
        "orig_size": [int(orig_bw), int(orig_bh)],
        "new_size": [int(new_x_max - new_x_min + 1), int(new_y_max - new_y_min + 1)],
        "top_extended_px": round(float(iy_min - new_y_min), 1),
        "bottom_extended_px": round(float(new_y_max - iy_max), 1),
        "circularity_before": round(float(orig_circ), 4),
        "circularity_after": round(float(new_circ), 4),
        "limbal_width_px": round(float(limbal_px), 2),
        "limbal_rgb": [round(float(c), 1) for c in limbal_rgb],
        "pale_rim_before": pale_before["pale_semi_px"],
        "pale_rim_after": pale_after["pale_semi_px"],
    }
    return out, info


# ---------------------------------------------------------------------------
# 4. Convenience Face Kit Orchestrator
# ---------------------------------------------------------------------------

def polish_seethrough_face_kit(
    layers_dict: dict[str, np.ndarray],
    landmarks: Optional[dict[str, Any]] = None,
    s: float = 3.556,
) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
    """
    Polish all face-kit layers in a See-Through -> 4K Live2D layer dictionary:
      - `face_base`: `clean_face_base_chin_edge` (removes lower jaw/chin white halo, preserves blush)
      - `mouth_open`, `mouth_closed`, `nose`: `defringe_dark_outline_rgba`
      - `eye_l_lash_upper`, `eye_r_lash_upper`, `eye_l_lash_lower`, `eye_r_lash_lower`:
        `defringe_dark_outline_rgba`
      - `eye_l_iris`, `eye_r_iris`: `reconstruct_round_iris` (smooth round/oval full eyeballs)

    Non-face layers in `layers_dict` are passed through untouched. Input arrays are
    never mutated in place.

    Args:
        layers_dict: Mapping `{layer_name: (H, W, 4) uint8 RGBA array}`.
        landmarks: Optional landmarks dict matching `landmarks.json` schema
            (`head.chin_y`, `eyes.l/r.iris_center`) or flat keys (`chin_y`, `eye_y`).
        s: Resolution scale (`3.556` for 3072x4096 4K).

    Returns:
        `(polished_layers_dict, metrics_dict)`.
    """
    lm = landmarks or {}
    polished = dict(layers_dict)
    metrics: dict[str, Any] = {"resolution_scale": round(float(s), 3), "layers": {}}

    # Resolve key vertical landmarks (`chin_y`, `eye_y`) and eye centers
    eye_centers: dict[str, Optional[tuple[float, float]]] = {"l": None, "r": None}
    eyes_lm = lm.get("eyes", {}) if isinstance(lm.get("eyes"), dict) else {}
    for side in ("l", "r"):
        e_side = eyes_lm.get(side, {}) if isinstance(eyes_lm.get(side), dict) else {}
        ic = e_side.get("iris_center")
        if ic is not None and len(ic) >= 2:
            eye_centers[side] = (float(ic[0]), float(ic[1]))

    if "eye_y" in lm:
        eye_y = float(lm["eye_y"])
    elif eye_centers["l"] is not None and eye_centers["r"] is not None:
        eye_y = 0.5 * (eye_centers["l"][1] + eye_centers["r"][1])
    elif eye_centers["l"] is not None:
        eye_y = eye_centers["l"][1]
    elif eye_centers["r"] is not None:
        eye_y = eye_centers["r"][1]
    else:
        # Infer eye_y from face_base height if landmarks omitted
        fb_ref = layers_dict.get("face_base")
        if fb_ref is not None and np.any(fb_ref[:, :, 3] > 120):
            fys = np.where(fb_ref[:, :, 3] > 120)[0]
            eye_y = float(fys.min()) + float(fys.max() - fys.min()) * 0.58
        else:
            eye_y = 0.0

    head_lm = lm.get("head", {}) if isinstance(lm.get("head"), dict) else {}
    if "chin_y" in head_lm:
        chin_y = float(head_lm["chin_y"])
    elif "chin_y" in lm:
        chin_y = float(lm["chin_y"])
    else:
        fb_ref = layers_dict.get("face_base")
        if fb_ref is not None and np.any(fb_ref[:, :, 3] > 120):
            chin_y = float(np.where(fb_ref[:, :, 3] > 120)[0].max())
        else:
            chin_y = eye_y + 90.0 * float(s)

    edge_band = max(4, int(round(1.5 * float(s))))  # ~5px at 4K

    # 1. Clean `face_base` chin / jaw outline
    if "face_base" in layers_dict and layers_dict["face_base"] is not None:
        fb_in = layers_dict["face_base"]
        y_jaw_cut = max(0, int(round(eye_y - 40.0 * float(s))))
        before_s = _measure_pale_rim_stats(fb_in[y_jaw_cut:], ink_lum=45.0, edge_band_px=edge_band)
        fb_out = clean_face_base_chin_edge(fb_in, chin_y=chin_y, eye_y=eye_y, s=s)
        after_s = _measure_pale_rim_stats(fb_out[y_jaw_cut:], ink_lum=45.0, edge_band_px=edge_band)
        polished["face_base"] = fb_out
        metrics["layers"]["face_base"] = {
            "op": "clean_face_base_chin_edge",
            "before": before_s,
            "after": after_s,
            "changed_px": int(np.any(fb_in != fb_out, axis=2).sum()),
        }

    # 2. Defringe dark-outlined facial features (`mouth_open`, `mouth_closed`, `nose`, lashes)
    dark_parts = (
        ("mouth_open", edge_band, 0.04, 1.0),
        ("mouth_closed", edge_band, 0.04, 1.0),
        ("nose", max(4, edge_band), 0.05, 1.0),
        ("eye_l_lash_upper", edge_band, 0.04, 1.0),
        ("eye_r_lash_upper", edge_band, 0.04, 1.0),
        ("eye_l_lash_lower", edge_band, 0.04, 1.0),
        ("eye_r_lash_lower", edge_band, 0.04, 1.0),
    )
    for name, eb, a_trim, strg in dark_parts:
        if name not in layers_dict or layers_dict[name] is None:
            continue
        arr_in = layers_dict[name]
        # Estimate canonical ink lum for accurate before/after QA stats
        bbox = _alpha_bbox(arr_in[:, :, 3], thresh=1, pad=8)
        ink_lum_est = 60.0
        if bbox is not None:
            y0, y1, x0, x1 = bbox
            sub = arr_in[y0:y1, x0:x1]
            ink_est = _estimate_dark_ink_rgb(
                sub[:, :, :3].astype(np.float32),
                sub[:, :, 3].astype(np.float32) / 255.0,
                edge_band_px=eb,
            )
            ink_lum_est = float(_rgb_luminance(ink_est))
        before_s = _measure_pale_rim_stats(arr_in, ink_lum=ink_lum_est, edge_band_px=eb)
        arr_out = defringe_dark_outline_rgba(
            arr_in,
            dark_ink_rgb=None,
            edge_band_px=eb,
            alpha_trim=a_trim,
            strength=strg,
        )
        after_s = _measure_pale_rim_stats(arr_out, ink_lum=ink_lum_est, edge_band_px=eb)
        polished[name] = arr_out
        metrics["layers"][name] = {
            "op": "defringe_dark_outline_rgba",
            "ink_lum_est": round(ink_lum_est, 1),
            "before": before_s,
            "after": after_s,
            "changed_px": int(np.any(arr_in != arr_out, axis=2).sum()),
        }

    # 3. Reconstruct round / smooth-oval irises (`eye_l_iris`, `eye_r_iris`)
    for side in ("l", "r"):
        name = f"eye_{side}_iris"
        if name not in layers_dict or layers_dict[name] is None:
            continue
        ir_out, ir_info = reconstruct_round_iris(
            layers_dict[name],
            center_xy=eye_centers[side],
            s=s,
        )
        polished[name] = ir_out
        metrics["layers"][name] = {"op": "reconstruct_round_iris", **ir_info}

    return polished, metrics


# ---------------------------------------------------------------------------
# 4. Halo-Free 4K Anime Lineart Sharpening & Ink Restoration
# ---------------------------------------------------------------------------

def sharpen_anime_lineart_rgba(
    rgba: np.ndarray,
    strength: float = 1.0,
    radius_px: float = 2.0,
    dark_boost: float = 1.55,
    bright_boost: float = 0.22,
    ink_thin: float = 0.28,
    tighten_alpha: bool = False,
    defringe_ink: bool = False,
) -> np.ndarray:
    """
    Anime4K-inspired halo-free 4K lineart & detail restoration for RGBA Live2D layers.

    Unlike naive unsharp masking (which creates milky bright halos next to dark lines),
    this operates strictly in CIELAB luminance space with:
      1. Edge-preserving bilateral smooth on flat skin/cloth fills (zero noise boost).
      2. Asymmetric luminance sharpening: strong crisp boost on dark lineart/detail
         valleys (`detail < 0`), tightly clamped subtle lift on highlights (`detail > 0`,
         capped to avoid bright ringing halos along ink borders).
      3. Optional gentle morphological dark-line core tightening (`ink_thin`) that
         contracts fuzzy upscaled gray line shoulders cleanly into crisp 4K anime ink.
      4. Optional outer alpha S-curve tightening + dark-ink edge defringing for soft
         upscaled contour layers (never enable `tighten_alpha` on soft shadows/highlights).
    """
    if rgba.ndim != 3 or rgba.shape[2] != 4:
        raise ValueError(f"Expected (H, W, 4) RGBA array, got {rgba.shape}")

    out = rgba.copy()
    a_u8 = out[:, :, 3]
    fg_mask = a_u8 > 4
    if not np.any(fg_mask):
        return out

    rgb_u8 = out[:, :, :3].copy()
    # Fill transparent background via nearest-fg bleed before filtering so outer ink never rings against black!
    if np.any(~fg_mask):
        dist_bg, idx_bg = cv2.distanceTransformWithLabels(
            (~fg_mask).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL
        )
        # Fast morphological dilation bleed (6 iterations covers radius_px*3 cleanly)
        bleed = rgb_u8.copy()
        valid = fg_mask.copy()
        k3 = np.ones((3, 3), np.uint8)
        for _ in range(max(4, int(round(radius_px * 3)))):
            dil = cv2.dilate(bleed, k3)
            dil_v = cv2.dilate(valid.astype(np.uint8), k3) > 0
            fill = dil_v & (~valid)
            if not np.any(fill):
                break
            bleed[fill] = dil[fill]
            valid[fill] = True
        work_rgb = bleed
    else:
        work_rgb = rgb_u8

    # Convert to CIELAB so hue & saturation stay 100% pure (zero color fringing!)
    lab = cv2.cvtColor(work_rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    L_orig = lab[:, :, 0]

    # 1. Edge-preserving smooth base to suppress upscaler blotches without blurring lines
    L_u8 = np.clip(np.round(L_orig), 0, 255).astype(np.uint8)
    L_clean = cv2.bilateralFilter(L_u8, d=5, sigmaColor=16, sigmaSpace=2.5).astype(np.float32)

    # 2. Multi-scale Gaussian detail extraction (fine 1.1px + medium radius_px)
    sig_fine = max(0.8, radius_px * 0.55)
    sig_med = max(1.4, radius_px)
    blur_fine = cv2.GaussianBlur(L_clean, (0, 0), sig_fine)
    blur_med = cv2.GaussianBlur(L_clean, (0, 0), sig_med)
    detail = 0.55 * (L_clean - blur_fine) + 0.45 * (L_clean - blur_med)

    # Asymmetric halo-free gain: crisp dark ink valleys, strictly capped bright side!
    dark_delta = np.minimum(0.0, detail) * (dark_boost * strength)
    bright_delta = np.clip(np.maximum(0.0, detail) * (bright_boost * strength), 0.0, 9.0 * strength)
    L_new = L_clean + dark_delta + bright_delta

    # 3. Gentle dark-line shoulder contraction (pulls soft upscaled gray fringes toward crisp ink core!)
    if ink_thin > 0.01:
        k_el = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        L_min = cv2.erode(L_new, k_el)
        L_max = cv2.dilate(L_new, k_el)
        local_span = L_max - L_min
        # Only pull pixels sitting on mid-slope of high-contrast dark lines (not flat fills!)
        line_zone = np.clip((local_span - 24.0) / 48.0, 0.0, 1.0)
        mid_slope = (L_new - L_min) / np.maximum(local_span, 1.0)
        # Push bright-side shoulders (>0.55) slightly brighter (thins blurry outer glow) and dark core (<0.42) crisper dark!
        thin_shift = np.where(
            mid_slope < 0.42,
            -(0.42 - mid_slope) * local_span * (0.45 * ink_thin * strength),
            np.where(
                mid_slope > 0.58,
                np.minimum((mid_slope - 0.58) * local_span * (0.55 * ink_thin * strength), 12.0),
                0.0,
            ),
        )
        L_new = L_new + thin_shift * line_zone

    lab[:, :, 0] = np.clip(L_new, 0.0, 255.0)
    sharp_rgb = cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_LAB2RGB)
    out[:, :, :3] = np.where(fg_mask[:, :, None], sharp_rgb, out[:, :, :3])

    if tighten_alpha:
        af = out[:, :, 3].astype(np.float32) / 255.0
        # Crisp S-curve preserving smooth 1.5px AA while removing wide 5px upscaled alpha blur
        af = np.clip((af - 0.10) / 0.78, 0.0, 1.0)
        out[:, :, 3] = np.clip(np.round(af * 255.0), 0, 255).astype(np.uint8)

    if defringe_ink:
        out = defringe_dark_outline_rgba(out, dark_ink_rgb=None, edge_band_px=3, alpha_trim=0.03, strength=0.80)

    return out
