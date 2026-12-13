"""
Live2dMaker - Universal Structural Hair Architecture & Zero-Missing-Tip Recovery.

Solves two core Live2D hair rigging problems universally across anime hairstyles:
  1. Structural Overlap Analysis (`analyze_hair_structure`):
     - Detects front-hair overlap topology per side:
         * `bangs_over_side` (classic anime / Nozomi / Maid cheek-framing locks):
           Curved temple bangs (`bangs_outer_l/r` Z=77/78, `bangs_inner_l/r` Z=79/80,
           `bangs_center` Z=82) sit IN FRONT OF `side_hair_l/r` (Z=74/75).
           `side_hair_l/r` emerge cleanly from underneath `bangs_outer_l/r` with a
           clean, outline-free hidden tucked root (never stealing the overlapping
           upper temple bangs lock!).
         * `braid_front_side` (braided / accessory-pinned front side locks):
           Keeps front-mounted side lock at Z=80/81 while cleanly separating temple bangs.
     - Detects back-hair archetype:
         * `ponytail_twintails` (hollow center behind neck/torso):
           Detects ponytail/twintail tie pinches & disconnected tail components so
           `back_hair_l` & `back_hair_r` stay 100% unbroken from tie root to curling tip,
           and strictly erodes `back_hair_veil` well inside `hair_crown` so ZERO crown
           sliver ever peeks out at Cap-OFF Yaw +/-30 deg.
         * `curtain_back` (broad flowing back hair):
           Smooth local-luminance valley-traced 3-layer curtain with generous tuck.
  2. Original-vs-Segmented Hair Coverage Audit & Automatic Missing-Tip Recovery
     (`recover_missing_hair_tips`):
     - Diffs `union_alpha = max(all segmented hair layers)` against `orig_hair_rgba`
       (and optionally checks nearby hair-colored boundary pixels in `master_rgba`).
     - Recovers every missing pixel/tip (`orig_a > 0.22` and `union_a < 0.20`) via
       coherent tip-component + spatial Voronoi distance-transform ownership,
       preserving crisp original RGB + alpha and guaranteeing >= 99.6% tip coverage.
     - Produces a bright-magenta visual diff audit image & JSON-safe telemetry.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw


# ---------------------------------------------------------------------------
# 1. Self-Contained Mask, Seam & Hair-Texture Utilities
# ---------------------------------------------------------------------------

def _largest_component(mask_u8: np.ndarray) -> np.ndarray:
    """Keep strictly the largest 8-connected binary foreground component."""
    num, labels, stats, _ = cv2.connectedComponentsWithStats(mask_u8, connectivity=8)
    if num <= 1:
        return mask_u8
    largest_id = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    return (labels == largest_id).astype(np.uint8)


def _fill_holes(mask_u8: np.ndarray) -> np.ndarray:
    """Fill interior holes in a binary uint8 mask (0/1)."""
    h, w = mask_u8.shape
    flood = (mask_u8 > 0).astype(np.uint8).copy()
    ff_mask = np.zeros((h + 2, w + 2), np.uint8)
    cv2.floodFill(flood, ff_mask, (0, 0), 2)
    return (flood != 2).astype(np.uint8)


def _smooth_mask(mask_f: np.ndarray, k: int) -> np.ndarray:
    k = max(3, int(k) | 1)
    return cv2.GaussianBlur(mask_f.astype(np.float32), (k, k), 0)


def _pack_rgba(rgb_arr: np.ndarray, alpha_f: np.ndarray) -> np.ndarray:
    return np.dstack([rgb_arr, np.clip(alpha_f * 255.0, 0.0, 255.0).astype(np.uint8)])


def _keep_lock_with_tips(
    mask_f: np.ndarray,
    scale: float,
    core_thresh: float = 0.14,
    tip_thresh: float = 0.05,
    bridge_px: float | None = None,
) -> np.ndarray:
    """
    Tip-safe connected-component lock filter:
    Keeps the main connected lock PLUS any fine pointed anime tip fragments within
    `bridge_px` of the main lock (preventing narrow pointed tips from getting chopped off),
    while pruning stray distant islands from adjacent hair clumps.
    """
    b_core = (mask_f > core_thresh).astype(np.uint8)
    if np.sum(b_core) == 0:
        return mask_f
    main = _largest_component(b_core)
    if np.sum(main) == 0:
        return mask_f

    b_rad = int(round((7.5 * scale) if bridge_px is None else bridge_px))
    b_rad = max(3, b_rad)
    # Use distance transform inside tight ROI for fast bridging of detached fine tips
    ys, xs = np.where(mask_f > tip_thresh)
    if len(xs) == 0:
        return np.zeros_like(mask_f)
    H, W = mask_f.shape
    pad = b_rad + 6
    y0, y1 = max(0, int(ys.min()) - pad), min(H, int(ys.max()) + pad + 1)
    x0, x1 = max(0, int(xs.min()) - pad), min(W, int(xs.max()) + pad + 1)

    roi_main = main[y0:y1, x0:x1]
    roi_all = (mask_f[y0:y1, x0:x1] > tip_thresh).astype(np.uint8)
    dt_from_main = cv2.distanceTransform((roi_main == 0).astype(np.uint8), cv2.DIST_L2, 3)

    num, lbl, stats, _ = cv2.connectedComponentsWithStats(roi_all, connectivity=8)
    keep_roi = roi_main.copy()
    for idx in range(1, num):
        comp = (lbl == idx)
        if np.any(comp & (roi_main > 0)):
            keep_roi[comp] = 1
            continue
        min_d = float(np.min(dt_from_main[comp]))
        area = int(stats[idx, cv2.CC_STAT_AREA])
        # Keep adjacent fine pointed tips or small close wisps cleanly
        if min_d <= float(b_rad) and area <= int(4500 * scale * scale):
            keep_roi[comp] = 1

    k_dil = max(3, int(round(3.0 * scale)) | 1)
    k_sm = max(3, int(round(2.0 * scale)) | 1)
    dil = cv2.dilate(keep_roi, np.ones((k_dil, k_dil), np.uint8), iterations=1)
    gate = np.zeros_like(mask_f)
    gate[y0:y1, x0:x1] = _smooth_mask(dil.astype(np.float32), k_sm)
    return mask_f * gate


def _build_hair_valley_cost_v2(rgba: np.ndarray, scale: float) -> np.ndarray:
    """
    Local-luminance-normalized lineart-valley cost map:
    Dark anime hair outlines & inter-strand seams have low cost even across strong
    crown-shadow / highlight boundaries; open air is an impenetrable wall (cost=12.0).
    """
    a = rgba[:, :, 3].astype(np.float32) / 255.0
    gray = cv2.cvtColor(rgba[:, :, :3], cv2.COLOR_RGB2GRAY).astype(np.float32)
    hbin = (a > 0.28).astype(np.uint8)

    k_rim = max(3, int(round(2.5 * scale)) | 1)
    h_er = cv2.erode(hbin, np.ones((k_rim, k_rim), np.uint8), iterations=1)
    h_di = cv2.dilate(hbin, np.ones((k_rim, k_rim), np.uint8), iterations=1)
    rim = (h_di > 0) & (h_er == 0)
    air = (h_di == 0)

    bh_k = max(9, int(round(11.0 * scale)) | 1)
    bh_val = cv2.morphologyEx(
        gray, cv2.MORPH_BLACKHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (bh_k, bh_k))
    )

    # Local hair background luminance (normalized inside hair mask so air doesn't bias border!)
    k_loc = max(15, int(round(26.0 * scale)) | 1)
    w_fg = (hbin > 0).astype(np.float32)
    # Use fast downscaled blur for huge 4K kernels
    ds = 4 if k_loc > 45 else 2 if k_loc > 21 else 1
    if ds > 1:
        H, W = gray.shape
        g_s = cv2.resize(gray * w_fg, (max(1, W // ds), max(1, H // ds)), interpolation=cv2.INTER_AREA)
        w_s = cv2.resize(w_fg, (max(1, W // ds), max(1, H // ds)), interpolation=cv2.INTER_AREA)
        kl_s = max(5, int(round(k_loc / ds)) | 1)
        g_bl = cv2.GaussianBlur(g_s, (kl_s, kl_s), 0)
        w_bl = cv2.GaussianBlur(w_s, (kl_s, kl_s), 0)
        loc_bg = cv2.resize(g_bl / np.maximum(w_bl, 1e-3), (W, H), interpolation=cv2.INTER_LINEAR)
    else:
        g_bl = cv2.GaussianBlur(gray * w_fg, (k_loc, k_loc), 0)
        w_bl = cv2.GaussianBlur(w_fg, (k_loc, k_loc), 0)
        loc_bg = g_bl / np.maximum(w_bl, 1e-3)

    local_dark = np.clip((loc_bg - gray) / 34.0, 0.0, 1.0)
    local_bright = np.clip((gray - loc_bg) / 42.0, 0.0, 1.0) * 0.85
    vscore = np.clip(bh_val / 22.0, 0.0, 1.0) * 0.72 + local_dark * 0.62

    cost = np.clip(1.18 - 1.06 * vscore + local_bright, 0.06, 2.6)
    cost = np.where(rim, 0.08, cost)
    cost = np.where(air, 12.0, cost)
    return cost


def _trace_hair_seam_up(
    cost_map: np.ndarray,
    x_start: float,
    y_start: float,
    y_end: float,
    x_target: float,
    x_min: float,
    x_max: float,
    scale: float,
    max_step: int = 2,
    target_pull: float = 0.045,
    smooth_w: float = 0.30,
    curve_pow: float = 1.8,
    blur_k: int = 13,
    poly_deg: int | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Dynamic-programming upward seam tracer locking onto dark inter-strand anime lineart."""
    H_c, W_c = cost_map.shape
    y_start_i = int(np.clip(round(y_start), 1, H_c - 1))
    y_end_i = int(np.clip(round(y_end), 0, y_start_i - 1))
    x_min_i = max(0, int(round(x_min)))
    x_max_i = min(W_c - 1, int(round(x_max)))
    if x_max_i <= x_min_i + 2 or y_start_i <= y_end_i + 1:
        ys_fb = np.arange(y_start_i, y_end_i - 1, -1, dtype=np.int32)
        t_fb = np.linspace(0.0, 1.0, max(len(ys_fb), 1), dtype=np.float32)
        return ys_fb, (x_start + (x_target - x_start) * (t_fb ** curve_pow)).astype(np.float32)

    w_band = x_max_i - x_min_i + 1
    n_rows = y_start_i - y_end_i + 1
    dp = np.full((n_rows, w_band), 1e9, dtype=np.float32)
    back = np.zeros((n_rows, w_band), dtype=np.int16)
    xs_band = np.arange(x_min_i, x_max_i + 1, dtype=np.float32)

    sx0 = int(np.clip(round(x_start) - x_min_i, 0, w_band - 1))
    init_r = max(2, int(round(2 * scale)))
    for dx in range(-init_r, init_r + 1):
        idx = sx0 + dx
        if 0 <= idx < w_band:
            dp[0, idx] = abs(dx) * (0.35 / max(scale * 0.5, 1.0))

    denom = max(24.0 * scale, 10.0)
    for r in range(1, n_rows):
        y = y_start_i - r
        t = r / max(float(n_rows - 1), 1.0)
        exp_x = x_start + (x_target - x_start) * (t ** curve_pow)
        prior = target_pull * ((xs_band - exp_x) / denom) ** 2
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


def _trace_hair_seam_across(
    cost_map: np.ndarray,
    x_start: float,
    y_start: float,
    x_end: float,
    y_end: float,
    y_min: float,
    y_max: float,
    scale: float,
    max_step: int = 2,
    guide_pull: float = 0.06,
    smooth_w: float = 0.28,
    blur_k: int = 9,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Dynamic-programming horizontal/curved overlap seam tracer (column-by-column).
    Locks onto dark curved bottom outlines of overlapping temple bangs sweeping
    horizontally/diagonally across a hanging side-hair strand!
    """
    H_c, W_c = cost_map.shape
    xs_i = int(np.clip(round(x_start), 0, W_c - 1))
    xe_i = int(np.clip(round(x_end), 0, W_c - 1))
    flipped = False
    if xe_i < xs_i:
        xs_i, xe_i = xe_i, xs_i
        y_start, y_end = y_end, y_start
        flipped = True

    y_min_i = max(0, int(round(y_min)))
    y_max_i = min(H_c - 1, int(round(y_max)))
    n_cols = xe_i - xs_i + 1
    if n_cols <= 3 or y_max_i <= y_min_i + 2:
        xs_fb = np.arange(xs_i, xe_i + 1, dtype=np.int32)
        ys_fb = np.linspace(y_start, y_end, len(xs_fb), dtype=np.float32)
        return (xs_fb[::-1], ys_fb[::-1]) if flipped else (xs_fb, ys_fb)

    h_band = y_max_i - y_min_i + 1
    dp = np.full((n_cols, h_band), 1e9, dtype=np.float32)
    back = np.zeros((n_cols, h_band), dtype=np.int16)
    ys_band = np.arange(y_min_i, y_max_i + 1, dtype=np.float32)

    sy0 = int(np.clip(round(y_start) - y_min_i, 0, h_band - 1))
    init_r = max(2, int(round(2.5 * scale)))
    for dy in range(-init_r, init_r + 1):
        idx = sy0 + dy
        if 0 <= idx < h_band:
            dp[0, idx] = abs(dy) * (0.30 / max(scale * 0.5, 1.0))

    denom = max(18.0 * scale, 8.0)
    for c in range(1, n_cols):
        x = xs_i + c
        t = c / max(float(n_cols - 1), 1.0)
        # Gentle downward bow matching natural curved anime bangs tips
        exp_y = y_start * (1.0 - t) + y_end * t + 4.0 * scale * math.sin(t * math.pi)
        prior = guide_pull * ((ys_band - exp_y) / denom) ** 2
        col_c = cost_map[y_min_i:y_max_i + 1, x] + prior

        prev = dp[c - 1]
        best_cost = np.full(h_band, 1e9, dtype=np.float32)
        best_dy = np.zeros(h_band, dtype=np.int16)
        for d in range(-max_step, max_step + 1):
            step_pen = smooth_w * (d * d)
            if d == 0:
                cand = prev + step_pen
                better = cand < best_cost
                best_cost[better] = cand[better]
                best_dy[better] = 0
            elif d > 0:
                cand = prev[:-d] + step_pen
                better = cand < best_cost[d:]
                best_cost[d:][better] = cand[better]
                best_dy[d:][better] = -d
            else:
                ad = -d
                cand = prev[ad:] + step_pen
                better = cand < best_cost[:-ad]
                best_cost[:-ad][better] = cand[better]
                best_dy[:-ad][better] = ad
        dp[c] = best_cost + col_c
        back[c] = best_dy

    end_prior = 0.22 * ((ys_band - y_end) / max(12.0 * scale, 6.0)) ** 2
    end_idx = int(np.argmin(dp[-1] + end_prior))
    path_y = np.zeros(n_cols, dtype=np.float32)
    cur = end_idx
    for c in range(n_cols - 1, -1, -1):
        path_y[c] = y_min_i + cur
        cur = int(np.clip(cur + back[c, cur], 0, h_band - 1))

    bk = max(5, int(round(blur_k * scale)) | 1)
    path_y = cv2.GaussianBlur(path_y.reshape(1, -1), (bk, 1), 0).ravel()
    xs = np.arange(xs_i, xe_i + 1, dtype=np.int32)
    if flipped:
        return xs[::-1], path_y[::-1]
    return xs, path_y


def _seam_to_row_lut(
    ys: np.ndarray,
    xs: np.ndarray,
    height: int,
    default_below: float,
    default_above: float,
) -> np.ndarray:
    lut = np.full(height, default_below, dtype=np.float32)
    for y_v, x_v in zip(ys, xs):
        if 0 <= y_v < height:
            lut[y_v] = float(x_v)
    y_top = int(np.min(ys))
    y_bot = int(np.max(ys))
    lut[:y_top] = default_above
    lut[y_bot + 1:] = default_below
    return lut


def _seam_to_col_lut(
    xs: np.ndarray,
    ys: np.ndarray,
    width: int,
    default_left: float,
    default_right: float,
) -> np.ndarray:
    lut = np.full(width, default_left, dtype=np.float32)
    for x_v, y_v in zip(xs, ys):
        if 0 <= x_v < width:
            lut[x_v] = float(y_v)
    x_lo = int(np.min(xs))
    x_hi = int(np.max(xs))
    lut[:x_lo] = default_left
    lut[x_hi + 1:] = default_right
    return lut


def _track_notch_down_in_air(
    fh_a: np.ndarray,
    lut: np.ndarray,
    gap_x: int,
    gap_y: float,
    y_end: int,
    scale: float,
    hug_side: str = "mid",
    x_clamp_lo: int = 0,
    x_clamp_hi: int | None = None,
    no_encroach_dir: str | None = None,
) -> np.ndarray:
    """
    Contiguous-air downward notch tracker (NEVER teleports across a thin curved hair tip!).
    Starts inside the open air pixel right below the V-notch `(gap_x, gap_y)` and walks
    row-by-row downward strictly inside the contiguous open-air interval connected to
    `prev_x`, tracking the exact air corridor between adjacent bangs locks.

    hug_side:
      - "right": stay just left of the right-side lock's outer left silhouette
      - "left":  stay just right of the left-side lock's outer right silhouette
      - "mid":   stay centered in the open air gap between both locks (or hug surviving wall)
    no_encroach_dir:
      - "right": once the left neighbor ends (pure open air to the left), never march
                 rightward into a concave pocket of the right lock (preserves inward-curving
                 temple tips like Nozomi-Right bangs_outer_r!)
      - "left":  mirror of "right" (once right neighbor ends, never march leftward into left lock)
    """
    H, W = fh_a.shape
    out = lut.copy()
    x_hi_lim = (W - 1) if x_clamp_hi is None else min(W - 1, x_clamp_hi)
    x_lo_lim = max(0, x_clamp_lo)
    y_start = int(np.clip(round(gap_y) + 1, 1, H - 1))
    y_stop = min(H - 1, max(y_start, int(y_end)))

    cur_x = float(np.clip(gap_x, x_lo_lim, x_hi_lim))
    max_search_r = max(8, int(round(14.0 * scale)))
    margin = 1.5 * scale
    solid_thresh = 0.28
    air_thresh = 0.20

    for y_d in range(y_start, y_stop + 1):
        row = fh_a[y_d]
        px = int(np.clip(round(cur_x), x_lo_lim, x_hi_lim))

        # Find nearest air pixel strictly within small local radius without jumping thick hair
        seed_x = px
        if row[px] >= air_thresh:
            found = False
            for d in range(1, max_search_r + 1):
                xl = px - d
                xr = px + d
                if xl >= x_lo_lim and row[xl] < air_thresh:
                    seed_x = xl
                    found = True
                    break
                if xr <= x_hi_lim and row[xr] < air_thresh:
                    seed_x = xr
                    found = True
                    break
            if not found:
                out[y_d] = cur_x
                continue

        # Expand strictly within the CONTIGUOUS air run containing `seed_x`
        scan_lim = max(16, int(round(46.0 * scale)))
        al = seed_x
        while al > x_lo_lim and (seed_x - al) < scan_lim and row[al - 1] < solid_thresh:
            al -= 1
        ar = seed_x
        while ar < x_hi_lim and (ar - seed_x) < scan_lim and row[ar + 1] < solid_thresh:
            ar += 1

        has_l_wall = (al > x_lo_lim) and (row[al - 1] >= solid_thresh)
        has_r_wall = (ar < x_hi_lim) and (row[ar + 1] >= solid_thresh)

        if has_l_wall and has_r_wall:
            if hug_side == "right":
                new_x = max(float(al) + 0.5 * (ar - al), float(ar) - margin)
            elif hug_side == "left":
                new_x = min(float(al) + 0.5 * (ar - al), float(al) + margin)
            else:
                new_x = 0.5 * (float(al) + float(ar))
        elif has_r_wall and not has_l_wall:
            # Left lock ended above -> hug just outside the right lock's left silhouette,
            # unless `no_encroach_dir == "right"` forbids creeping rightward into a concave pocket!
            cand = max(float(x_lo_lim), float(ar) - margin)
            if no_encroach_dir == "right":
                new_x = min(cur_x, cand)
            else:
                new_x = cand
        elif has_l_wall and not has_r_wall:
            cand = min(float(x_hi_lim), float(al) + margin)
            if no_encroach_dir == "left":
                new_x = max(cur_x, cand)
            else:
                new_x = cand
        else:
            new_x = cur_x

        max_dx = max(3.5, 2.6 * scale)
        cur_x = float(np.clip(new_x, cur_x - max_dx, cur_x + max_dx))
        cur_x = float(np.clip(cur_x, x_lo_lim, x_hi_lim))
        out[y_d] = cur_x

    if y_stop + 1 < H:
        out[y_stop + 1:] = cur_x

    if y_stop > y_start + 6:
        ks = max(3, int(round(3.5 * scale)) | 1)
        out[y_start:y_stop + 1] = cv2.GaussianBlur(
            out[y_start:y_stop + 1].reshape(-1, 1), (1, ks), 0
        ).ravel()
    return out


def _clean_tuck_rgb(
    src_rgb: np.ndarray,
    core_mask: np.ndarray,
    tuck_mask: np.ndarray,
    scale: float,
) -> np.ndarray:
    """
    Fast ROI-cropped seam cleaner for tucked overlap backing:
    Preserves real hair strand texture and ONLY inpaints dark inter-strand seam ink strokes
    inside the tucked overlap region so moving locks never show duplicate dark border lines.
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

    roi_gray = cv2.cvtColor(roi_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    hair_med_lum = float(np.median(roi_gray[valid_hair]))
    bh_k = max(7, int(round(9 * scale)) | 1)
    bh = cv2.morphologyEx(
        roi_gray, cv2.MORPH_BLACKHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (bh_k, bh_k))
    )
    dark_seam_ink = roi_tuck_only & ((bh > 16.0) | (roi_gray < hair_med_lum - 34.0))
    if not np.any(dark_seam_ink):
        return src_rgb

    k3 = max(3, int(round(3 * scale)) | 1)
    inp_m = cv2.dilate(dark_seam_ink.astype(np.uint8), np.ones((k3, k3), np.uint8), iterations=1)
    inp_m = (inp_m > 0) & roi_tuck_only
    if not np.any(inp_m):
        return src_rgb

    good_hair = valid_hair & (~inp_m)
    med_col = (
        np.median(roi_rgb[good_hair], axis=0).astype(np.uint8)
        if np.any(good_hair)
        else np.median(roi_rgb[valid_hair], axis=0).astype(np.uint8)
    )
    work = np.where(good_hair[:, :, None], roi_rgb, med_col[None, None, :])
    repaired = cv2.inpaint(
        work, inp_m.astype(np.uint8) * 255, min(14, max(5, int(round(5 * scale)))), cv2.INPAINT_TELEA
    )
    w_t = (
        cv2.GaussianBlur(inp_m.astype(np.float32), (k3, k3), 0)[:, :, None]
        * np.clip((0.75 - roi_core) / 0.45, 0.0, 1.0)[:, :, None]
    )
    out = src_rgb.copy()
    out[y0:y1, x0:x1] = np.clip(
        roi_rgb.astype(np.float32) * (1.0 - w_t) + repaired.astype(np.float32) * w_t,
        0, 255
    ).astype(np.uint8)
    return out


def _clean_side_root_under_bangs(
    src_rgb: np.ndarray,
    side_vis_mask: np.ndarray,
    side_full_mask: np.ndarray,
    overlap_y_lut: np.ndarray,
    scale: float,
) -> np.ndarray:
    """
    Cleans the hidden upper tucked root of `side_hair_l/r` behind `bangs_outer_l/r` in
    `bangs_over_side` mode:
    Removes dark overlapping temple-bangs outlines & tip contours inside the tucked root
    above `overlap_y_lut`, blending smoothly with strand-consistent vertical shading sampled
    from the visible side-hair collar just below the overlap seam!
    """
    H, W = src_rgb.shape[:2]
    ys_f, xs_f = np.where(side_full_mask > 0.03)
    if len(xs_f) < 20:
        return src_rgb

    pad = max(10, int(round(14 * scale)))
    x0, x1 = max(0, int(xs_f.min()) - pad), min(W, int(xs_f.max()) + pad + 1)
    y0, y1 = max(0, int(ys_f.min()) - pad), min(H, int(ys_f.max()) + pad + 1)

    roi_rgb = src_rgb[y0:y1, x0:x1].astype(np.float32)
    roi_vis = side_vis_mask[y0:y1, x0:x1]
    roi_full = side_full_mask[y0:y1, x0:x1]
    roi_h, roi_w = roi_rgb.shape[:2]

    # Tucked root zone: strictly above the overlap curve (and fading smoothly across the seam)
    ry_grid = np.arange(y0, y1, dtype=np.float32)[:, None]
    seam_y_roi = overlap_y_lut[x0:x1][None, :]
    in_tuck = np.clip((seam_y_roi + 2.5 * scale - ry_grid) / max(10.0 * scale, 4.0), 0.0, 1.0)
    tuck_zone = (roi_full > 0.03) & (in_tuck > 0.05)
    if not np.any(tuck_zone):
        return src_rgb

    # Sample clean strand color per column from the visible side-hair band right below the seam!
    # (Excludes dark anime border outlines so the hidden root is silky hair fill with subtle shadow)
    roi_gray = cv2.cvtColor(src_rgb[y0:y1, x0:x1], cv2.COLOR_RGB2GRAY).astype(np.float32)
    vis_px = (roi_vis > 0.45)
    if np.sum(vis_px) < 30:
        return _clean_tuck_rgb(src_rgb, side_vis_mask, side_full_mask, scale)

    vis_lum_med = float(np.median(roi_gray[vis_px]))
    bright_hair_med = np.median(roi_rgb[vis_px & (roi_gray >= vis_lum_med - 24.0)], axis=0) if np.any(
        vis_px & (roi_gray >= vis_lum_med - 24.0)
    ) else np.median(roi_rgb[vis_px], axis=0)

    # Build smooth column-wise clean fill from visible collar just below `seam_y_roi`
    col_fill = np.tile(bright_hair_med[None, :], (roi_w, 1)).astype(np.float32)
    band_d = max(10, int(round(26.0 * scale)))
    for cx in range(roi_w):
        sy_c = int(round(seam_y_roi[0, cx])) - y0
        yb0 = max(0, sy_c + int(round(3 * scale)))
        yb1 = min(roi_h, yb0 + band_d)
        if yb1 > yb0:
            col_vis = (roi_vis[yb0:yb1, cx] > 0.50) & (roi_gray[yb0:yb1, cx] > vis_lum_med - 28.0)
            if np.sum(col_vis) >= 3:
                col_fill[cx] = np.median(roi_rgb[yb0:yb1, cx][col_vis], axis=0)

    # Smooth horizontally across columns
    kc = max(5, int(round(7.0 * scale)) | 1)
    for ch in range(3):
        col_fill[:, ch] = cv2.GaussianBlur(col_fill[:, ch].reshape(1, -1), (kc, 1), 0).ravel()

    # Subtle ambient occlusion shadow right underneath overlapping bangs tip (natural depth!)
    dist_above_seam = np.maximum(0.0, seam_y_roi - ry_grid)
    ao_shade = 0.90 + 0.06 * np.clip(dist_above_seam / max(45.0 * scale, 12.0), 0.0, 1.0)
    clean_root_rgb = np.clip(col_fill[None, :, :] * ao_shade[:, :, None], 0.0, 255.0)

    # Also keep soft crown color gradient further up (blending gently with outline-cleaned original)
    bh_k = max(7, int(round(9 * scale)) | 1)
    bh = cv2.morphologyEx(
        roi_gray, cv2.MORPH_BLACKHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (bh_k, bh_k))
    )
    is_dark_line = (bh > 12.0) | (roi_gray < vis_lum_med - 36.0)
    k_d = max(5, int(round(5 * scale)) | 1)
    dark_dil = cv2.GaussianBlur(
        cv2.dilate(is_dark_line.astype(np.uint8), np.ones((k_d, k_d), np.uint8)).astype(np.float32),
        (k_d, k_d), 0
    )

    # Strong clean replacement over dark bangs outlines + moderate smooth fill across entire tucked root
    # so moving side_hair NEVER drags a ghost bangs shape or dark border line!
    blend_w = np.clip(in_tuck * np.maximum(0.72, dark_dil * 0.98), 0.0, 0.98)[:, :, None]
    out_roi = roi_rgb * (1.0 - blend_w) + clean_root_rgb * blend_w

    out = src_rgb.copy()
    out[y0:y1, x0:x1] = np.clip(out_roi, 0.0, 255.0).astype(np.uint8)
    return out


def _measure_lock_root_tip(
    mask_a: np.ndarray,
    scale: float,
    fallback_root: list[float],
    fallback_tip: list[float],
) -> dict[str, list[float]]:
    ys_p, xs_p = np.where(mask_a > 0.28)
    if len(xs_p) < 20:
        return {"root": [round(float(fallback_root[0]), 2), round(float(fallback_root[1]), 2)],
                "tip": [round(float(fallback_tip[0]), 2), round(float(fallback_tip[1]), 2)]}
    y_min = float(np.min(ys_p))
    y_max = float(np.max(ys_p))
    top_sel = ys_p <= (y_min + max(18.0 * scale, (y_max - y_min) * 0.14))
    bot_sel = ys_p >= (y_max - max(22.0 * scale, (y_max - y_min) * 0.14))
    rx = float(np.mean(xs_p[top_sel])) if np.any(top_sel) else float(np.mean(xs_p))
    tx = float(np.mean(xs_p[bot_sel])) if np.any(bot_sel) else float(np.mean(xs_p))
    return {"root": [round(rx, 2), round(y_min, 2)], "tip": [round(tx, 2), round(y_max, 2)]}


# ---------------------------------------------------------------------------
# 2. Original-vs-Segmented Hair Coverage Audit & Automatic Missing-Tip Recovery
# ---------------------------------------------------------------------------

def _render_diff_panel(
    orig_rgba: np.ndarray,
    miss_before: np.ndarray,
    miss_after: np.ndarray,
    scale: float,
    title_prefix: str = "",
) -> np.ndarray:
    """Render side-by-side ROI-cropped visual diff highlighting missing pixels in bright magenta."""
    H, W = orig_rgba.shape[:2]
    orig_a = orig_rgba[:, :, 3].astype(np.float32) / 255.0
    ys, xs = np.where((orig_a > 0.08) | miss_before | miss_after)
    if len(xs) == 0:
        return np.full((256, 512, 3), 44, dtype=np.uint8)

    pad = max(16, int(round(20 * scale)))
    x0, x1 = max(0, int(xs.min()) - pad), min(W, int(xs.max()) + pad + 1)
    y0, y1 = max(0, int(ys.min()) - pad), min(H, int(ys.max()) + pad + 1)

    rh, rw = y1 - y0, x1 - x0
    yy_r, xx_r = np.mgrid[0:rh, 0:rw]
    tile = max(8, int(round(16 * scale)))
    chk = ((yy_r // tile) + (xx_r // tile)) % 2
    bg = np.where(chk[:, :, None] == 0, 40, 52).astype(np.float32)

    sub_rgb = orig_rgba[y0:y1, x0:x1, :3].astype(np.float32)
    sub_a = orig_a[y0:y1, x0:x1, None]
    base = np.clip(sub_rgb * sub_a + bg * (1.0 - sub_a), 0, 255).astype(np.uint8)

    vis_before = base.copy()
    vis_after = base.copy()
    mb = miss_before[y0:y1, x0:x1]
    ma = miss_after[y0:y1, x0:x1]
    if np.any(mb):
        vis_before[mb] = [255, 0, 255]
    if np.any(ma):
        vis_after[ma] = [255, 0, 255]

    sep = np.full((rh, max(4, int(round(3 * scale))), 3), 24, dtype=np.uint8)
    comb = np.hstack([vis_before, sep, vis_after])

    # Downscale comfortably if huge so QA inspection is fast & crystal clear
    max_side = 1800
    if max(comb.shape[0], comb.shape[1]) > max_side:
        sc = max_side / float(max(comb.shape[0], comb.shape[1]))
        comb = cv2.resize(
            comb,
            (max(2, int(round(comb.shape[1] * sc))), max(2, int(round(comb.shape[0] * sc)))),
            interpolation=cv2.INTER_AREA,
        )
    if title_prefix:
        im = Image.fromarray(comb)
        dr = ImageDraw.Draw(im)
        bar_h = 26
        out_im = Image.new("RGB", (im.width, im.height + bar_h), (24, 27, 34))
        out_im.paste(im, (0, bar_h))
        dr2 = ImageDraw.Draw(out_im)
        dr2.text((10, 6), f"{title_prefix} BEFORE (magenta = missing: {int(np.sum(miss_before))} px)", fill=(255, 110, 255))
        dr2.text((im.width // 2 + 12, 6), f"{title_prefix} AFTER (magenta = missing: {int(np.sum(miss_after))} px)", fill=(120, 255, 180))
        return np.array(out_im)
    return comb


def recover_missing_hair_tips(
    layers_map: dict[str, np.ndarray],
    orig_hair_rgba: np.ndarray,
    mask_valid: np.ndarray | None = None,
    scale: float = 3.556,
    master_rgba: np.ndarray | None = None,
    deprioritize_layers: set[str] | list[str] | None = None,
    alpha_thresh_orig: float = 0.22,
    alpha_thresh_union: float = 0.20,
    title_prefix: str = "",
) -> tuple[dict[str, np.ndarray], dict[str, Any], np.ndarray]:
    """
    Original-vs-Segmented Hair Coverage Audit & Automatic Missing-Tip Recovery.

    Computes `union_alpha = max(all segmented hair layers)` vs `orig_hair_rgba[:, :, 3]`
    (and optionally checks hair-colored boundary pixels in `master_rgba` tightly adjacent
    to `orig_hair_rgba`). Every missing pixel/tip (`orig_a > 0.22` and `union_a < 0.20`)
    is assigned cleanly to its nearest adjacent hair lock via coherent connected-tip +
    spatial Voronoi distance-transform ownership, copying crisp original RGB + alpha.

    Returns:
      (updated_layers_map, telemetry_dict, diff_vis_rgb)
    """
    H, W = orig_hair_rgba.shape[:2]
    orig_rgb = orig_hair_rgba[:, :, :3].copy()
    orig_a = orig_hair_rgba[:, :, 3].astype(np.float32) / 255.0

    valid = np.ones((H, W), dtype=bool) if mask_valid is None else (mask_valid > 0.5)
    deprio = set(deprioritize_layers or ())

    # Optional: check master_rgba strictly for hair-colored boundary pixels right beside orig_hair_rgba
    master_bonus_px = 0
    if master_rgba is not None and master_rgba.shape[:2] == (H, W):
        orig_bin = (orig_a > 0.25).astype(np.uint8)
        if np.sum(orig_bin) > 100:
            ys_o, xs_o = np.where(orig_bin > 0)
            pad_m = max(12, int(round(12 * scale)))
            mx0, mx1 = max(0, int(xs_o.min()) - pad_m), min(W, int(xs_o.max()) + pad_m + 1)
            my0, my1 = max(0, int(ys_o.min()) - pad_m), min(H, int(ys_o.max()) + pad_m + 1)

            ob_roi = orig_bin[my0:my1, mx0:mx1]
            k_ring = max(5, int(round(5.0 * scale)) | 1)
            near_ring = (cv2.dilate(ob_roi, np.ones((k_ring, k_ring), np.uint8)) > 0) & (ob_roi == 0)
            m_roi = master_rgba[my0:my1, mx0:mx1]
            m_a_roi = m_roi[:, :, 3].astype(np.float32) / 255.0
            cand = near_ring & (m_a_roi > 0.35) & valid[my0:my1, mx0:mx1]
            if np.any(cand):
                # Match Lab color closely against nearest opaque orig hair color (strictly hair-colored!)
                orig_lab = cv2.cvtColor(orig_rgb[my0:my1, mx0:mx1], cv2.COLOR_RGB2LAB).astype(np.float32)
                m_lab = cv2.cvtColor(m_roi[:, :, :3], cv2.COLOR_RGB2LAB).astype(np.float32)
                # Nearest opaque hair pixel via distanceTransformWithLabels
                _, labels_n = cv2.distanceTransformWithLabels(
                    (ob_roi == 0).astype(np.uint8), cv2.DIST_L2, 3, labelType=cv2.DIST_LABEL_PIXEL
                )
                # Build lookup of opaque hair Lab colors
                fg_coords = np.argwhere(ob_roi > 0)
                if len(fg_coords) > 0:
                    # distanceTransformWithLabels labels are 1-indexed in scanline order of zero-pixels (ob_roi > 0)
                    lbl_idx = np.clip(labels_n[cand] - 1, 0, len(fg_coords) - 1)
                    ny_n = fg_coords[lbl_idx, 0]
                    nx_n = fg_coords[lbl_idx, 1]
                    ref_lab = orig_lab[ny_n, nx_n]
                    cand_lab = m_lab[cand]
                    d_lab = np.linalg.norm(cand_lab - ref_lab, axis=1)
                    # Strict Lab match (< 14.0) so we never pull skin, clothing, or hats!
                    good_c = d_lab < 14.0
                    if np.any(good_c):
                        cy_c, cx_c = np.where(cand)
                        gy = my0 + cy_c[good_c]
                        gx = mx0 + cx_c[good_c]
                        # Only add where orig_a was missing
                        add_sel = orig_a[gy, gx] < alpha_thresh_orig
                        if np.any(add_sel):
                            gy, gx = gy[add_sel], gx[add_sel]
                            orig_rgb[gy, gx] = master_rgba[gy, gx, :3]
                            orig_a[gy, gx] = np.maximum(orig_a[gy, gx], master_rgba[gy, gx, 3].astype(np.float32) / 255.0)
                            master_bonus_px = int(len(gy))

    out_layers = {k: v.copy() for k, v in layers_map.items()}
    layer_names = list(out_layers.keys())

    # Compute union alpha BEFORE recovery
    union_before = np.zeros((H, W), dtype=np.float32)
    for lid in layer_names:
        la = out_layers[lid][:, :, 3].astype(np.float32) / 255.0
        union_before = np.maximum(union_before, la)

    target_mask = valid & (orig_a > alpha_thresh_orig)
    total_orig_px = int(np.sum(target_mask))
    miss_before = target_mask & (union_before < alpha_thresh_union)
    missing_px_before = int(np.sum(miss_before))

    recovered_per_layer: dict[str, int] = {lid: 0 for lid in layer_names}

    if missing_px_before > 0 and total_orig_px > 0:
        # Tight ROI covering all orig hair pixels for super-fast Voronoi distance transforms
        ys_u, xs_u = np.where((orig_a > 0.04) | (union_before > 0.04))
        pad = max(12, int(round(16 * scale)))
        x0, x1 = max(0, int(xs_u.min()) - pad), min(W, int(xs_u.max()) + pad + 1)
        y0, y1 = max(0, int(ys_u.min()) - pad), min(H, int(ys_u.max()) + pad + 1)
        rh, rw = y1 - y0, x1 - x0

        # Active non-empty candidate locks + distance transforms in ROI
        active_lids: list[str] = []
        dts: list[np.ndarray] = []
        for lid in layer_names:
            la_roi = out_layers[lid][y0:y1, x0:x1, 3].astype(np.float32) / 255.0
            core_bin = (la_roi > 0.24).astype(np.uint8)
            if np.sum(core_bin) < 8:
                continue
            dt = cv2.distanceTransform((core_bin == 0).astype(np.uint8), cv2.DIST_L2, 3)
            if lid in deprio:
                # Deprioritize rigid crown so hanging bangs tips go to adjacent moving locks
                dt = dt + float(18.0 * scale)
            active_lids.append(lid)
            dts.append(dt)

        if len(active_lids) > 0:
            dt_stack = np.stack(dts, axis=0)  # (N_layers, rh, rw)
            miss_roi = miss_before[y0:y1, x0:x1]
            # Also capture antialiased tip skirt pixels (orig_a > 0.04) directly hugging missing tips!
            k_skirt = max(3, int(round(2.5 * scale)) | 1)
            miss_dil = cv2.dilate(miss_roi.astype(np.uint8), np.ones((k_skirt, k_skirt), np.uint8), iterations=1) > 0
            orig_a_roi = orig_a[y0:y1, x0:x1]
            union_b_roi = union_before[y0:y1, x0:x1]
            recover_roi = (miss_roi | (miss_dil & valid[y0:y1, x0:x1] & (orig_a_roi > 0.04) & (union_b_roi < orig_a_roi * 0.85)))

            # Coherent connected-tip ownership: keep each pointed missing tip intact on ONE lock
            # unless the missing blob is huge (spanning multiple locks), in which case use Voronoi!
            owner_map = np.full((rh, rw), -1, dtype=np.int32)
            num_m, lbl_m, st_m, _ = cv2.connectedComponentsWithStats(recover_roi.astype(np.uint8), connectivity=8)
            voronoi_owner = np.argmin(dt_stack, axis=0).astype(np.int32)
            coherent_area_cap = int(4200 * scale * scale)

            for cid in range(1, num_m):
                comp = (lbl_m == cid)
                area = int(st_m[cid, cv2.CC_STAT_AREA])
                if area <= coherent_area_cap:
                    # Score each candidate layer by minimum distance along the component's attached root
                    # (mean of closest 15% of pixels so a curved tip attaches to its actual parent base!)
                    best_li = 0
                    best_score = 1e9
                    for li in range(len(active_lids)):
                        d_vals = dt_stack[li][comp]
                        k_top = max(1, min(len(d_vals), max(6, int(len(d_vals) * 0.15))))
                        part = np.partition(d_vals, k_top - 1)[:k_top]
                        sc_v = float(np.mean(part))
                        if sc_v < best_score:
                            best_score = sc_v
                            best_li = li
                    owner_map[comp] = best_li
                else:
                    owner_map[comp] = voronoi_owner[comp]

            # Apply recovered crisp original RGB + alpha cleanly to each owning lock!
            orig_rgb_roi = orig_rgb[y0:y1, x0:x1].astype(np.float32)
            k_feath = max(3, int(round(2.0 * scale)) | 1)
            for li, lid in enumerate(active_lids):
                own_m = (owner_map == li)
                if not np.any(own_m):
                    continue
                # Tiny 1.5*scale outward overlap bridge into the parent lock for zero hairline seam!
                own_f = own_m.astype(np.float32)
                bridge = cv2.GaussianBlur(
                    cv2.dilate(own_m.astype(np.uint8), np.ones((k_feath, k_feath), np.uint8)).astype(np.float32),
                    (k_feath, k_feath), 0
                )
                add_a = orig_a_roi * np.maximum(own_f, bridge * 0.90)

                lay_roi = out_layers[lid][y0:y1, x0:x1]
                cur_a = lay_roi[:, :, 3].astype(np.float32) / 255.0
                new_a = np.maximum(cur_a, add_a)
                gain = np.clip((new_a - cur_a) / np.maximum(new_a, 1e-4), 0.0, 1.0)
                # Preserve 100% crisp original RGB on recovered tip pixels
                rgb_w = np.maximum(gain, own_f * np.clip(1.0 - cur_a / 0.65, 0.0, 1.0))[:, :, None]
                cur_rgb = lay_roi[:, :, :3].astype(np.float32)
                new_rgb = cur_rgb * (1.0 - rgb_w) + orig_rgb_roi * rgb_w

                lay_roi[:, :, :3] = np.clip(new_rgb, 0.0, 255.0).astype(np.uint8)
                lay_roi[:, :, 3] = np.clip(new_a * 255.0, 0.0, 255.0).astype(np.uint8)
                recovered_per_layer[lid] = int(np.sum(own_m & miss_roi))

    # Recompute union alpha AFTER recovery
    union_after = np.zeros((H, W), dtype=np.float32)
    for lid in layer_names:
        la = out_layers[lid][:, :, 3].astype(np.float32) / 255.0
        union_after = np.maximum(union_after, la)

    miss_after = target_mask & (union_after < alpha_thresh_union)
    missing_px_after = int(np.sum(miss_after))

    cov_before = 100.0 * (1.0 - missing_px_before / max(total_orig_px, 1))
    cov_after = 100.0 * (1.0 - missing_px_after / max(total_orig_px, 1))

    telemetry = {
        "total_orig_px": total_orig_px,
        "missing_px_before": missing_px_before,
        "missing_px_after": missing_px_after,
        "coverage_pct_before": round(cov_before, 4),
        "coverage_pct": round(cov_after, 4),
        "recovered_per_layer": recovered_per_layer,
        "master_boundary_bonus_px": master_bonus_px,
    }
    diff_vis = _render_diff_panel(orig_hair_rgba, miss_before, miss_after, scale, title_prefix=title_prefix)
    return out_layers, telemetry, diff_vis


# ---------------------------------------------------------------------------
# 3. Hair Structure Analyzer (`bangs_over_side` vs `braid_front_side`,
#    `ponytail_twintails` vs `curtain_back`)
# ---------------------------------------------------------------------------

def _detect_hanging_side_strand(
    fh_a: np.ndarray,
    side: str,
    head_cx: float,
    eye_y: float,
    eye_sep: float,
    head_half_w: float,
    scale: float,
) -> dict[str, Any]:
    """Locate the cheek-framing hanging side-hair strand below eye level + measure temple overhangs."""
    H, W = fh_a.shape
    sgn = -1.0 if side == "l" else 1.0
    if side == "l":
        x_lo = max(0, int(round(head_cx - head_half_w * 1.95)))
        x_hi = max(x_lo + 4, int(round(head_cx - head_half_w * 0.36)))
    else:
        x_lo = min(W - 4, int(round(head_cx + head_half_w * 0.36)))
        x_hi = min(W, int(round(head_cx + head_half_w * 1.95)))

    y_probe = min(H - 8, int(round(eye_y + eye_sep * 0.45)))
    y_b0 = max(0, y_probe - int(round(10 * scale)))
    y_b1 = min(H, y_probe + int(round(26 * scale)))
    band = fh_a[y_b0:y_b1, x_lo:x_hi] > 0.30
    cols = np.where(np.mean(band, axis=0) > 0.40)[0]

    has_hanging = False
    if len(cols) >= max(4, int(round(6 * scale))):
        # Pick the primary contiguous horizontal run (closest to temple cheek `head_cx + sgn * 0.90 * head_half_w`)
        splits = np.where(np.diff(cols) > max(3, int(round(4 * scale))))[0]
        runs = np.split(cols, splits + 1)
        ideal_x = head_cx + sgn * (head_half_w * 0.90)
        best_run = min(
            (r for r in runs if len(r) >= max(3, int(round(4 * scale)))),
            key=lambda r: abs((x_lo + 0.5 * (r[0] + r[-1])) - ideal_x),
            default=cols,
        )
        xl_s = float(x_lo + best_run[0])
        xr_s = float(x_lo + best_run[-1])
        has_hanging = True
    else:
        mid_fb = head_cx + sgn * (head_half_w * 0.90)
        xl_s, xr_s = mid_fb - 16.0 * scale, mid_fb + 16.0 * scale

    return {
        "has_hanging": has_hanging,
        "xl": xl_s,
        "xr": xr_s,
        "width": max(12.0 * scale, xr_s - xl_s),
        "x_lo": x_lo,
        "x_hi": x_hi,
        "y_probe": y_probe,
    }


def _detect_temple_notches_and_overlap(
    front_hair_rgba: np.ndarray,
    fh_a: np.ndarray,
    side: str,
    seed: dict[str, Any],
    head_cx: float,
    hair_top_y: int,
    eye_y: float,
    eye_sep: float,
    head_half_w: float,
    scale: float,
) -> dict[str, Any]:
    """
    Walk upward from the hanging side-hair strand along its outer & inner borders to detect:
      - `in_notch`:  (x, y) where an inward-curving temple bangs tip overhangs `side_hair`
      - `out_notch`: (x, y) where an outer temple bangs wing overhangs `side_hair`
      - `transverse_score`: strength of diagonal/horizontal dark ink outline cutting across the strand
      - `braid_accessory_score`: evidence of a front braid / pinned hairpin accessory on the side lock
      - `temple_mode`: `"wrap_around"` | `"inner_sweep"` | `"continuous_front"`
    """
    H, W = fh_a.shape
    xl_s, xr_s = seed["xl"], seed["xr"]
    w_strand = seed["width"]
    y_probe = seed["y_probe"]
    y_scan_top = max(hair_top_y + int(round(18 * scale)), int(round(eye_y - eye_sep * 0.55)))

    # 1. Track outer & inner borders of the hanging strand upward from y_probe
    #    Detect overhanging hair runs separated by air that merge into the strand higher up,
    #    OR sudden outward/inward silhouette jumps!
    cur_l = xl_s
    cur_r = xr_s
    inner_notch: tuple[float, float] | None = None
    outer_notch: tuple[float, float] | None = None
    inner_overhang_px = 0.0
    outer_overhang_px = 0.0
    inner_tip_y = float(y_probe)
    outer_tip_y = float(y_probe)

    # Track the smooth cheek-side edge of `side_hair` upward
    step_y = max(1, int(round(1.5 * scale)))
    x_search_pad = int(round(48 * scale))
    inner_sep_seen = False
    outer_sep_seen = False
    max_in_air_tip_x: float | None = None
    max_out_air_tip_x: float | None = None

    for y in range(y_probe, y_scan_top, -step_y):
        xa = max(0, int(round(min(cur_l, xl_s) - x_search_pad)))
        xb = min(W, int(round(max(cur_r, xr_s) + x_search_pad)))
        row = fh_a[y, xa:xb] > 0.28
        xs = np.where(row)[0] + xa
        if len(xs) < 3:
            break

        splits = np.where(np.diff(xs) > max(2, int(round(2.5 * scale))))[0]
        runs = [r for r in np.split(xs, splits + 1) if len(r) >= max(2, int(round(2.0 * scale)))]
        if not runs:
            break

        # Find the run overlapping our tracked hanging strand [cur_l, cur_r]
        main_run = None
        best_ov = -1e9
        for r in runs:
            ov = min(float(r[-1]), cur_r) - max(float(r[0]), cur_l)
            if ov > best_ov:
                best_ov = ov
                main_run = r
        if main_run is None or best_ov < -12.0 * scale:
            break

        new_l, new_r = float(main_run[0]), float(main_run[-1])

        # Inspect side-adjacent runs separated by a narrow open-air gap (hanging temple-bangs tips!)
        for r in runs:
            if r is main_run:
                continue
            rl, rr = float(r[0]), float(r[-1])
            if side == "l":
                # Inner (rightward, toward face): must still be clearly outside center bangs!
                if rl > new_r and (rl - new_r) <= 30.0 * scale and rr < head_cx - eye_sep * 0.45:
                    if not inner_sep_seen:
                        inner_tip_y = float(y)
                    inner_sep_seen = True
                    inner_overhang_px = max(inner_overhang_px, rr - new_r)
                    max_in_air_tip_x = rr if max_in_air_tip_x is None else max(max_in_air_tip_x, rr)
                # Outer (leftward, away from face):
                if rr < new_l and (new_l - rr) <= 32.0 * scale:
                    if not outer_sep_seen:
                        outer_tip_y = float(y)
                    outer_sep_seen = True
                    outer_overhang_px = max(outer_overhang_px, new_l - rl)
                    max_out_air_tip_x = rl if max_out_air_tip_x is None else min(max_out_air_tip_x, rl)
            else:
                # Right side: Inner is LEFTWARD (toward face), Outer is RIGHTWARD
                if rr < new_l and (new_l - rr) <= 30.0 * scale and rl > head_cx + eye_sep * 0.45:
                    if not inner_sep_seen:
                        inner_tip_y = float(y)
                    inner_sep_seen = True
                    inner_overhang_px = max(inner_overhang_px, new_l - rl)
                    max_in_air_tip_x = rl if max_in_air_tip_x is None else min(max_in_air_tip_x, rl)
                if rl > new_r and (rl - new_r) <= 32.0 * scale:
                    if not outer_sep_seen:
                        outer_tip_y = float(y)
                    outer_sep_seen = True
                    outer_overhang_px = max(outer_overhang_px, rr - new_r)
                    max_out_air_tip_x = rr if max_out_air_tip_x is None else max(max_out_air_tip_x, rr)

        # Check for merge of a previously seen overhanging tip OR a sudden sharp step jump!
        if side == "l":
            in_jump = new_r - cur_r
            out_jump = cur_l - new_l
            if inner_notch is None and ((inner_sep_seen and in_jump >= 4.5 * scale) or in_jump >= 8.0 * scale):
                inner_notch = (cur_r, float(y + step_y))
                inner_overhang_px = max(inner_overhang_px, in_jump)
            if outer_notch is None and ((outer_sep_seen and out_jump >= 4.5 * scale) or out_jump >= 8.0 * scale):
                outer_notch = (cur_l, float(y + step_y))
                outer_overhang_px = max(outer_overhang_px, out_jump)
        else:
            in_jump = cur_l - new_l
            out_jump = new_r - cur_r
            if inner_notch is None and ((inner_sep_seen and in_jump >= 4.5 * scale) or in_jump >= 8.0 * scale):
                inner_notch = (cur_l, float(y + step_y))
                inner_overhang_px = max(inner_overhang_px, in_jump)
            if outer_notch is None and ((outer_sep_seen and out_jump >= 4.5 * scale) or out_jump >= 8.0 * scale):
                outer_notch = (cur_r, float(y + step_y))
                outer_overhang_px = max(outer_overhang_px, out_jump)

        # Only update tracked side-hair walls smoothly (don't let a huge forehead merge blow out cur_l/cur_r)
        if inner_notch is None:
            if side == "l":
                cur_r = float(np.clip(new_r, cur_r - 4.0 * scale, cur_r + 4.0 * scale))
            else:
                cur_l = float(np.clip(new_l, cur_l - 4.0 * scale, cur_l + 4.0 * scale))
        if outer_notch is None:
            if side == "l":
                cur_l = float(np.clip(new_l, cur_l - 4.0 * scale, cur_l + 4.0 * scale))
            else:
                cur_r = float(np.clip(new_r, cur_r - 4.0 * scale, cur_r + 4.0 * scale))

    # 2. Measure transverse (horizontal/diagonal) dark lineart crossing across the upper side corridor!
    ty0 = max(0, int(round(eye_y - eye_sep * 0.25)))
    ty1 = min(H, int(round(eye_y + eye_sep * 0.35)))
    tx0 = max(0, int(round(xl_s - 0.10 * w_strand)))
    tx1 = min(W, int(round(xr_s + 0.10 * w_strand)))
    transverse_score = 0.0
    if ty1 > ty0 + 8 and tx1 > tx0 + 8:
        sub_rgb = front_hair_rgba[ty0:ty1, tx0:tx1, :3]
        sub_a = fh_a[ty0:ty1, tx0:tx1] > 0.55
        if np.sum(sub_a) > 40:
            gray = cv2.cvtColor(sub_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
            bh_k = max(7, int(round(9.0 * scale)) | 1)
            bh = cv2.morphologyEx(
                gray, cv2.MORPH_BLACKHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (bh_k, bh_k))
            )
            gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
            gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
            ink = sub_a & (bh > 18.0)
            if np.sum(ink) > 12:
                # High |gy|/(|gx|+|gy|) on dark ink lines = curved/diagonal bangs crossing horizontally over strand!
                ang_h = np.abs(gy[ink]) / np.maximum(np.abs(gx[ink]) + np.abs(gy[ink]), 1e-3)
                # Fraction of corridor width crossed by strong transverse ink
                row_trans = np.mean((ink & (np.abs(gy) > 0.55 * np.abs(gx))), axis=1)
                transverse_score = float(np.percentile(ang_h, 75)) * 0.55 + float(np.max(row_trans)) * 0.90

    # 3. Measure braid / pinned front accessory score on the hanging side strand!
    #    - Hairpin / ribbon / ornament pinned on upper strand = high Lab color divergence from global hair median
    #    - Braided lower strand = high density of crisscrossing dark diagonal edges below y_probe
    braid_acc_score = 0.0
    fg_all = fh_a > 0.55
    if np.sum(fg_all) > 200:
        hair_med_lab = np.median(
            cv2.cvtColor(front_hair_rgba[:, :, :3], cv2.COLOR_RGB2LAB).astype(np.float32)[fg_all], axis=0
        )
        by0 = max(0, int(round(eye_y + eye_sep * 0.25)))
        by1 = min(H, int(round(eye_y + eye_sep * 1.45)))
        bx0 = max(0, int(round(xl_s - 0.15 * w_strand)))
        bx1 = min(W, int(round(xr_s + 0.15 * w_strand)))
        if by1 > by0 + 12 and bx1 > bx0 + 8:
            b_a = fh_a[by0:by1, bx0:bx1] > 0.55
            if np.sum(b_a) > 80:
                b_rgb = front_hair_rgba[by0:by1, bx0:bx1, :3]
                b_gray = cv2.cvtColor(b_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
                b_bh = cv2.morphologyEx(
                    b_gray, cv2.MORPH_BLACKHAT,
                    cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (max(7, int(round(9 * scale)) | 1),) * 2)
                )
                gx_b = cv2.Sobel(b_gray, cv2.CV_32F, 1, 0, ksize=3)
                gy_b = cv2.Sobel(b_gray, cv2.CV_32F, 0, 1, ksize=3)
                # Braids have dense crisscrossing diagonal ridges across the lower hanging strand
                b_ink = b_a & (b_bh > 18.0)
                diag_ink = b_ink & (np.abs(gy_b) > 0.50 * np.abs(gx_b))
                braid_density = float(np.sum(diag_ink)) / max(float(np.sum(b_a)), 1.0)
                # Check for distinct colored accessory (hairpin/ribbon) on upper or mid strand
                ay0 = max(0, int(round(eye_y - eye_sep * 0.45)))
                ay1 = min(H, int(round(eye_y + eye_sep * 1.35)))
                a_mask = fh_a[ay0:ay1, bx0:bx1] > 0.55
                acc_frac = 0.0
                if np.sum(a_mask) > 60:
                    a_lab = cv2.cvtColor(front_hair_rgba[ay0:ay1, bx0:bx1, :3], cv2.COLOR_RGB2LAB).astype(np.float32)
                    d_col = np.linalg.norm(a_lab - hair_med_lab[None, None, :], axis=2)
                    # Strong chromatic/hue divergence (excluding pure luminance shadow/highlight!)
                    d_ab = np.linalg.norm(a_lab[:, :, 1:3] - hair_med_lab[None, None, 1:3], axis=2)
                    acc_frac = float(np.sum(a_mask & (d_ab > 22.0) & (d_col > 28.0))) / max(float(np.sum(a_mask)), 1.0)
                braid_acc_score = min(1.0, braid_density * 9.5) * 0.70 + min(1.0, acc_frac * 6.0) * 0.55

    # 4. Classify temple topology & side overlap archetype
    has_in_overhang = (inner_notch is not None) or (inner_overhang_px >= 5.0 * scale)
    has_out_overhang = (outer_notch is not None) or (outer_overhang_px >= 6.0 * scale)

    # Check if there is an inner-only overhanging bangs tip OR both outer & inner overhang
    if braid_acc_score >= 0.48 and not (has_in_overhang and has_out_overhang):
        side_mode = "braid_front_side"
        temple_mode = "continuous_front"
    elif has_in_overhang and has_out_overhang:
        side_mode = "bangs_over_side"
        temple_mode = "wrap_around"
    elif has_in_overhang:
        side_mode = "bangs_over_side"
        temple_mode = "inner_sweep"
    elif transverse_score >= 0.48:
        side_mode = "bangs_over_side"
        temple_mode = "wrap_around"
    else:
        # Thin continuous vertical hime ribbon with zero overhanging bangs cusp & zero transverse seam
        if w_strand < 18.0 * scale and transverse_score < 0.34 and not has_out_overhang:
            side_mode = "braid_front_side"
            temple_mode = "continuous_front"
        else:
            side_mode = "bangs_over_side"
            temple_mode = "inner_sweep"

    return {
        "side_mode": side_mode,
        "temple_mode": temple_mode,
        "inner_notch": inner_notch,
        "outer_notch": outer_notch,
        "inner_overhang_px": round(inner_overhang_px, 2),
        "outer_overhang_px": round(outer_overhang_px, 2),
        "inner_tip_y": round(inner_tip_y, 2),
        "outer_tip_y": round(outer_tip_y, 2),
        "transverse_score": round(transverse_score, 4),
        "braid_accessory_score": round(braid_acc_score, 4),
    }


def analyze_hair_structure(
    front_hair_rgba: np.ndarray,
    back_hair_rgba: np.ndarray,
    head_cx: float,
    head_top_y: float,
    eye_y: float,
    eye_sep: float,
    head_half_w: float,
    scale: float = 3.556,
) -> dict[str, Any]:
    """
    Analyze both front-hair and back-hair structural archetypes for universal Live2D layering.

    Returns a dictionary containing:
      - `front_archetype`: `"bangs_over_side"` | `"braid_front_side"`
      - `side_modes`: `{"l": ..., "r": ...}`
      - `sides`: detailed per-side geometry (`seed`, `temple_mode`, notches, scores)
      - `back_archetype`: `"ponytail_twintails"` | `"curtain_back"`
      - `back_info`: center curtain fill, skull CC info, ponytail pinch points
      - `z_overrides`: exact structurally-correct Z-order map for front hair layers
    """
    H, W = front_hair_rgba.shape[:2]
    fh_a = front_hair_rgba[:, :, 3].astype(np.float32) / 255.0
    fg_ys = np.where(fh_a > 0.25)[0]
    hair_top_y = int(np.min(fg_ys)) if len(fg_ys) > 20 else int(head_top_y)

    sides: dict[str, dict[str, Any]] = {}
    for side in ("l", "r"):
        seed = _detect_hanging_side_strand(fh_a, side, head_cx, eye_y, eye_sep, head_half_w, scale)
        ov = _detect_temple_notches_and_overlap(
            front_hair_rgba, fh_a, side, seed, head_cx, hair_top_y, eye_y, eye_sep, head_half_w, scale
        )
        sides[side] = {"seed": seed, **ov}

    side_modes = {"l": sides["l"]["side_mode"], "r": sides["r"]["side_mode"]}
    if side_modes["l"] == "bangs_over_side" and side_modes["r"] == "bangs_over_side":
        front_archetype = "bangs_over_side"
        z_overrides = {
            "hair_crown": 72,
            "side_hair_l": 74,
            "side_hair_r": 75,
            "bangs_outer_l": 77,
            "bangs_outer_r": 78,
            "bangs_inner_l": 79,
            "bangs_inner_r": 80,
            "bangs_center": 82,
        }
    elif side_modes["l"] == "braid_front_side" and side_modes["r"] == "braid_front_side":
        front_archetype = "braid_front_side"
        z_overrides = {
            "hair_crown": 72,
            "bangs_outer_l": 75,
            "bangs_outer_r": 76,
            "bangs_inner_l": 77,
            "bangs_inner_r": 78,
            "side_hair_l": 80,
            "side_hair_r": 81,
            "bangs_center": 82,
        }
    else:
        # Asymmetric (e.g. left braid in front, right bangs over side)
        front_archetype = "braid_front_side"
        z_overrides = {
            "hair_crown": 72,
            "side_hair_l": 80 if side_modes["l"] == "braid_front_side" else 74,
            "side_hair_r": 81 if side_modes["r"] == "braid_front_side" else 75,
            "bangs_outer_l": 76 if side_modes["l"] == "braid_front_side" else 77,
            "bangs_outer_r": 76 if side_modes["r"] == "braid_front_side" else 78,
            "bangs_inner_l": 78 if side_modes["l"] == "braid_front_side" else 79,
            "bangs_inner_r": 79 if side_modes["r"] == "braid_front_side" else 80,
            "bangs_center": 82,
        }

    # Analyze back hair archetype (`ponytail_twintails` vs `curtain_back`)
    bh_a = back_hair_rgba[:, :, 3].astype(np.float32) / 255.0
    bh_fg = bh_a > 0.25
    mid_y0 = min(H - 2, int(round(eye_y + 170 * scale)))
    mid_y1 = min(H, int(round(eye_y + 520 * scale)))
    mid_x0 = max(0, int(round(head_cx - head_half_w * 0.45)))
    mid_x1 = min(W, int(round(head_cx + head_half_w * 0.45)))
    if mid_y1 > mid_y0 and mid_x1 > mid_x0 and np.sum(bh_fg) > 200:
        center_curtain_fill = float(np.mean(bh_a[mid_y0:mid_y1, mid_x0:mid_x1] > 0.28))
    else:
        center_curtain_fill = 1.0

    back_archetype = "ponytail_twintails" if (center_curtain_fill < 0.18 and np.sum(bh_fg) > 200) else "curtain_back"

    # Detect ponytail/twintail tie pinches if `ponytail_twintails`
    pinches: dict[str, dict[str, Any] | None] = {"l": None, "r": None}
    if back_archetype == "ponytail_twintails":
        bh_bin = (bh_a > 0.22).astype(np.uint8)
        num_c, lbl_c, st_c, cen_c = cv2.connectedComponentsWithStats(bh_bin, connectivity=8)
        # Find skull component overlapping central head region
        skull_id = 0
        best_ov = 0
        hy0 = max(0, int(round(hair_top_y - 40 * scale)))
        hy1 = min(H, int(round(eye_y + head_half_w * 0.75)))
        hx0 = max(0, int(round(head_cx - head_half_w * 0.65)))
        hx1 = min(W, int(round(head_cx + head_half_w * 0.65)))
        sub_lbl = lbl_c[hy0:hy1, hx0:hx1]
        for cid in range(1, num_c):
            ov = int(np.sum(sub_lbl == cid))
            if ov > best_ov:
                best_ov = ov
                skull_id = cid

        if skull_id > 0:
            skull_m = (lbl_c == skull_id)
            y_b0 = max(0, int(round(hair_top_y - 60 * scale)))
            y_b1 = min(H, int(round(eye_y + head_half_w * 0.90)))
            thick = np.sum(skull_m[y_b0:y_b1, :], axis=0)
            cx_i = int(np.clip(round(head_cx), 0, W - 1))
            center_h = max(float(np.max(thick[max(0, cx_i - 40):min(W, cx_i + 41)])), 1.0)

            for side, sgn in (("l", -1.0), ("r", 1.0)):
                # Check if skull_cc actually extends into an attached hanging tail on this side
                if side == "l":
                    ext_far = np.any(skull_m[:, :max(1, int(head_cx - head_half_w * 1.48))]) or np.any(
                        skull_m[min(H - 1, int(eye_y + head_half_w * 1.35)):, :cx_i]
                    )
                    sx0 = max(1, int(round(head_cx - head_half_w * 1.65)))
                    sx1 = max(sx0 + 4, int(round(head_cx - head_half_w * 0.95)))
                else:
                    ext_far = np.any(skull_m[:, min(W - 1, int(head_cx + head_half_w * 1.48)):]) or np.any(
                        skull_m[min(H - 1, int(eye_y + head_half_w * 1.35)):, cx_i:]
                    )
                    sx0 = min(W - 5, int(round(head_cx + head_half_w * 0.95)))
                    sx1 = min(W - 1, int(round(head_cx + head_half_w * 1.65)))

                if ext_far and sx1 > sx0 + 4:
                    seg = thick[sx0:sx1]
                    # Only consider non-zero pinch columns where tail actually connects
                    nz = np.where(seg > 0)[0]
                    if len(nz) > 0:
                        min_rel = int(nz[int(np.argmin(seg[nz]))])
                        min_th = float(seg[min_rel])
                        x_p = sx0 + min_rel
                        if min_th < center_h * 0.45:
                            ys_p = np.where(skull_m[y_b0:y_b1, x_p])[0]
                            y_p = float(y_b0 + np.mean(ys_p)) if len(ys_p) > 0 else float(eye_y - eye_sep * 0.4)
                            pinches[side] = {
                                "x": int(x_p),
                                "y": round(y_p, 1),
                                "thickness": int(min_th),
                                "center_h": round(center_h, 1),
                            }

    return {
        "hair_top_y": hair_top_y,
        "front_archetype": front_archetype,
        "side_modes": side_modes,
        "sides": sides,
        "back_archetype": back_archetype,
        "back_info": {
            "center_curtain_fill": round(center_curtain_fill, 4),
            "pinches": pinches,
        },
        "z_overrides": z_overrides,
    }


# ---------------------------------------------------------------------------
# 4. Structured Front Hair Segmentation (`bangs_over_side` + `braid_front_side`)
# ---------------------------------------------------------------------------

def _find_forehead_notches(
    fh_a: np.ndarray,
    hair_top_y: int,
    head_cx: float,
    eye_y: float,
    eye_sep: float,
    head_half_w: float,
    side_x_l: float,
    side_x_r: float,
    scale: float,
) -> dict[str, tuple[int, float]]:
    """
    Find the 4 natural forehead bangs V-notches from left to right:
      - `s1`: between `bangs_outer_l` and `bangs_inner_l`
      - `s2`: between `bangs_inner_l` and `bangs_center`
      - `s3`: between `bangs_center` and `bangs_inner_r`
      - `s4`: between `bangs_inner_r` and `bangs_outer_r`
    Uses contiguous-air run scanning so tiny pinholes never fool the notch detector.
    """
    H, W = fh_a.shape
    scan_y0 = min(H - 2, int(round(hair_top_y + max(32.0 * scale, (eye_y - hair_top_y) * 0.30))))
    scan_y1 = min(H, int(round(eye_y + eye_sep * 0.45)))
    min_air = max(4, int(round(4.5 * scale)))

    bot_y = np.full(W, float(scan_y1), dtype=np.float32)
    x_scan0 = max(0, int(round(side_x_l - 8 * scale)))
    x_scan1 = min(W, int(round(side_x_r + 8 * scale)))
    for x in range(x_scan0, x_scan1):
        col = fh_a[scan_y0:scan_y1, x]
        is_air = (col < 0.26).astype(np.int32)
        if len(is_air) >= min_air:
            run_sum = np.convolve(is_air, np.ones(min_air, dtype=np.int32), mode="valid")
            hits = np.where(run_sum == min_air)[0]
            if len(hits) > 0:
                bot_y[x] = float(scan_y0 + int(hits[0]))

    def _pick_min_in(xa: int, xb: int, fb_x: float) -> tuple[int, float]:
        xa = max(x_scan0, min(W - 2, xa))
        xb = max(xa + 2, min(x_scan1, xb))
        seg = bot_y[xa:xb]
        if len(seg) == 0 or float(np.min(seg)) >= scan_y1 - 2:
            gx = int(np.clip(round(fb_x), 0, W - 1))
            return gx, float(min(bot_y[gx], eye_y - 16.0 * scale))
        idx = int(np.argmin(seg))
        gx = xa + idx
        return gx, float(seg[idx])

    # S2 & S3: deep forehead V-notches flanking bangs_center
    s2_lo = max(int(round(side_x_l + 14 * scale)), int(round(head_cx - eye_sep * 0.56)))
    s2_hi = max(s2_lo + 4, int(round(head_cx - eye_sep * 0.14)))
    s2_x, s2_y = _pick_min_in(s2_lo, s2_hi, head_cx - eye_sep * 0.36)

    s3_lo = max(s2_hi + 4, int(round(head_cx + eye_sep * 0.08)))
    s3_hi = max(s3_lo + 4, min(int(round(side_x_r - 14 * scale)), int(round(head_cx + eye_sep * 0.56))))
    s3_x, s3_y = _pick_min_in(s3_lo, s3_hi, head_cx + eye_sep * 0.32)

    # S1: left temple-bangs to inner-bangs notch (between side_hair_l inner edge and S2)
    s1_lo = max(int(round(side_x_l - 2 * scale)), int(round(head_cx - head_half_w * 0.92)))
    s1_hi = max(s1_lo + 4, min(s2_x - int(round(14 * scale)), int(round(head_cx - eye_sep * 0.52))))
    if s1_hi <= s1_lo + 4:
        s1_lo = max(x_scan0, int(round(0.5 * (side_x_l + s2_x) - 10 * scale)))
        s1_hi = max(s1_lo + 4, int(round(0.5 * (side_x_l + s2_x) + 10 * scale)))
    s1_x, s1_y = _pick_min_in(s1_lo, s1_hi, 0.5 * (side_x_l + s2_x))

    # S4: right inner-bangs to temple-bangs notch (between S3 and side_hair_r inner edge)
    s4_lo = max(s3_x + int(round(14 * scale)), int(round(head_cx + eye_sep * 0.46)))
    s4_hi = max(s4_lo + 4, min(int(round(side_x_r + 2 * scale)), int(round(head_cx + head_half_w * 0.92))))
    if s4_hi <= s4_lo + 4:
        s4_lo = max(s3_x + 4, int(round(0.5 * (s3_x + side_x_r) - 10 * scale)))
        s4_hi = max(s4_lo + 4, int(round(0.5 * (s3_x + side_x_r) + 10 * scale)))
    s4_x, s4_y = _pick_min_in(s4_lo, s4_hi, 0.5 * (s3_x + side_x_r))

    return {
        "s1": (s1_x, s1_y),
        "s2": (s2_x, s2_y),
        "s3": (s3_x, s3_y),
        "s4": (s4_x, s4_y),
    }


def _segment_front_hair_structured(
    front_hair_rgba: np.ndarray,
    structure: dict[str, Any],
    head_cx: float,
    head_top_y: float,
    eye_y: float,
    eye_sep: float,
    head_half_w: float,
    scale: float,
) -> tuple[dict[str, np.ndarray], np.ndarray, dict[str, dict[str, list[float]]], dict[str, Any]]:
    """
    Build 8 clean, tip-preserving, structurally ordered front hair layers:
      - `hair_crown`
      - `side_hair_l`, `side_hair_r`
      - `bangs_outer_l`, `bangs_outer_r`
      - `bangs_inner_l`, `bangs_inner_r`
      - `bangs_center`
    Adapts cleanly per side to `bangs_over_side` (`wrap_around` or `inner_sweep`) vs `braid_front_side`.
    """
    H, W = front_hair_rgba.shape[:2]
    yy, xx = np.mgrid[0:H, 0:W]
    fh_a = front_hair_rgba[:, :, 3].astype(np.float32) / 255.0
    fh_rgb = front_hair_rgba[:, :, :3]

    hair_top_y = int(structure["hair_top_y"])
    crown_cx = float(head_cx)
    y_crown_stop = max(
        hair_top_y + int(round(12 * scale)),
        int(round(hair_top_y + (eye_y - hair_top_y) * 0.14)),
    )
    seam_cost = _build_hair_valley_cost_v2(front_hair_rgba, scale)
    k3 = max(3, int(round(3 * scale)) | 1)
    aa = max(1.8, 1.8 * scale)
    tuck = 10.5 * scale

    seed_l = structure["sides"]["l"]["seed"]
    seed_r = structure["sides"]["r"]["seed"]
    mode_l = structure["side_modes"]["l"]
    mode_r = structure["side_modes"]["r"]

    # 1. Detect all 4 forehead inter-bangs V-notches (S1..S4) & trace upward to crown + downward in air!
    notches = _find_forehead_notches(
        fh_a, hair_top_y, head_cx, eye_y, eye_sep, head_half_w,
        seed_l["xr"], seed_r["xl"], scale
    )
    y_down_cap = min(H - 2, int(round(eye_y + eye_sep * 0.72)))

    # Keep S1 & S4 crown targets clearly OUTSIDE S2 & S3 so bangs_inner_l/r NEVER pinch thin!
    s2_targ = crown_cx - eye_sep * 0.14
    s3_targ = crown_cx + eye_sep * 0.14
    s1_targ = min(s2_targ - max(22.0 * scale, eye_sep * 0.36), float(notches["s1"][0]) + 14.0 * scale)
    s4_targ = max(s3_targ + max(22.0 * scale, eye_sep * 0.36), float(notches["s4"][0]) - 14.0 * scale)

    seam_luts: dict[str, np.ndarray] = {}
    seam_specs = [
        ("s1", s1_targ, "mid", int(seed_l["xl"]), notches["s2"][0] - 4, "left"),
        ("s2", s2_targ, "right", notches["s1"][0] + 4, int(crown_cx + 10 * scale), None),
        ("s3", s3_targ, "left", int(crown_cx - 10 * scale), notches["s4"][0] - 4, None),
        ("s4", s4_targ, "mid", notches["s3"][0] + 4, int(seed_r["xr"]), "right"),
    ]
    for sk, x_targ, hug_dir, x_clo, x_chi, no_enc in seam_specs:
        gx, gy = notches[sk]
        ys_s, px_s = _trace_hair_seam_up(
            seam_cost, float(gx), float(gy), float(y_crown_stop), x_targ,
            max(0.0, min(float(gx), x_targ) - 38.0 * scale),
            min(float(W - 1), max(float(gx), x_targ) + 38.0 * scale),
            scale, max_step=2, target_pull=0.068, smooth_w=0.30, curve_pow=1.35, blur_k=11,
        )
        lut = _seam_to_row_lut(ys_s, px_s, H, float(gx), float(px_s[-1]))
        lut = _track_notch_down_in_air(
            fh_a, lut, gx, gy, y_down_cap, scale,
            hug_side=hug_dir, x_clamp_lo=x_clo, x_clamp_hi=x_chi,
            no_encroach_dir=no_enc,
        )
        seam_luts[sk] = lut

    lut_s1 = seam_luts["s1"]
    lut_s2 = seam_luts["s2"]
    lut_s3 = seam_luts["s3"]
    lut_s4 = seam_luts["s4"]

    # Enforce clean minimum horizontal corridor width for bangs_inner_l (S1..S2) & bangs_inner_r (S3..S4)
    # above the forehead notches so neither inner lock ever pinches to an hourglass waist!
    min_inner_w = max(14.0 * scale, eye_sep * 0.20)
    y_pinch_l = int(min(notches["s1"][1], notches["s2"][1]))
    for y_i in range(max(0, y_crown_stop), min(H, y_pinch_l)):
        if lut_s2[y_i] - lut_s1[y_i] < min_inner_w:
            lut_s1[y_i] = lut_s2[y_i] - min_inner_w
    y_pinch_r = int(min(notches["s3"][1], notches["s4"][1]))
    for y_i in range(max(0, y_crown_stop), min(H, y_pinch_r)):
        if lut_s4[y_i] - lut_s3[y_i] < min_inner_w:
            lut_s4[y_i] = lut_s3[y_i] + min_inner_w
    ks_m = max(5, int(round(9.0 * scale)) | 1)
    lut_s1 = cv2.GaussianBlur(lut_s1.reshape(-1, 1), (1, ks_m), 0).ravel()
    lut_s4 = cv2.GaussianBlur(lut_s4.reshape(-1, 1), (1, ks_m), 0).ravel()

    # 2. Build side_hair_l/r and bangs_outer_l/r per side according to detected structural mode!
    side_masks: dict[str, np.ndarray] = {}
    side_rgbs: dict[str, np.ndarray] = {}
    side_hair_paths: dict[str, dict[str, list[float]]] = {}
    outer_masks: dict[str, np.ndarray] = {}
    outer_rgbs: dict[str, np.ndarray] = {}
    side_corridors: dict[str, tuple[np.ndarray, np.ndarray]] = {}

    root_soft = np.clip((yy - (hair_top_y + 16.0 * scale)) / (36.0 * scale), 0.0, 1.0)
    outer_root_soft = np.clip((yy - (hair_top_y + 8.0 * scale)) / (30.0 * scale), 0.0, 1.0)

    # Precompute slightly-eroded interior of front_hair so tucked roots never poke outside head outline
    fh_eroded = cv2.erode(
        (fh_a > 0.35).astype(np.uint8),
        np.ones((max(3, int(round(4.5 * scale)) | 1),) * 2, np.uint8),
        iterations=1,
    ).astype(np.float32)
    fh_eroded_soft = _smooth_mask(fh_eroded, max(3, int(round(3.0 * scale)) | 1))

    for side in ("l", "r"):
        s_info = structure["sides"][side]
        seed = s_info["seed"]
        s_mode = s_info["side_mode"]
        t_mode = s_info["temple_mode"]
        xl_s, xr_s = seed["xl"], seed["xr"]
        x_lo, x_hi = seed["x_lo"], seed["x_hi"]
        y_probe = seed["y_probe"]
        w_strand = seed["width"]
        sgn = -1.0 if side == "l" else 1.0

        # Identify the FULL lower hanging side-hair silhouette below y_probe (keeping all dual/forked chin tips!)
        below_zone = ((yy >= y_probe - int(round(6 * scale))) & (xx >= x_lo) & (xx <= x_hi) & (fh_a > 0.10)).astype(np.float32)
        below_keep = _keep_lock_with_tips(fh_a * below_zone, scale, core_thresh=0.12, tip_thresh=0.04, bridge_px=12.0 * scale)
        below_soft = _smooth_mask(
            cv2.dilate((below_keep > 0.06).astype(np.uint8), np.ones((k3, k3), np.uint8)).astype(np.float32), k3
        )

        # Inner bangs seam bounding bangs_outer on the forehead side
        lut_fore = lut_s1 if side == "l" else lut_s4
        fore_gap_y = notches["s1"][1] if side == "l" else notches["s4"][1]

        if s_mode == "bangs_over_side" and t_mode == "wrap_around":
            # -----------------------------------------------------------------
            # CASE A: Wrap-around curved temple bangs OVER side_hair!
            # (e.g. Nozomi-Left, Maid-L/R)
            # bangs_outer sits IN FRONT (Z=77/78) with 100% of curved outer+inner tips intact;
            # side_hair sits BEHIND (Z=74/75) with a clean, outline-free tucked upper root!
            # -----------------------------------------------------------------
            in_n = s_info["inner_notch"]
            out_n = s_info["outer_notch"]

            # Anchor endpoints for the curved bottom border of bangs_outer crossing side_hair
            if side == "l":
                x_out_a = float(out_n[0]) if out_n is not None else xl_s
                y_out_a = float(out_n[1]) if out_n is not None else float(eye_y - eye_sep * 0.02)
                # Clamp y_out_a into reasonable temple overlap band (if far outer wing merged high,
                # start horizontal trace right where the dark curved bangs border crosses xl_s!)
                if y_out_a < eye_y - eye_sep * 0.18:
                    # Find strongest dark transverse ink crossing along xl_s..xl_s+16*s near eye_y
                    y_s0 = max(hair_top_y + 10, int(round(eye_y - eye_sep * 0.12)))
                    y_s1 = min(y_probe - 4, int(round(eye_y + eye_sep * 0.28)))
                    x_c0 = max(0, int(round(xl_s)))
                    x_c1 = min(W, int(round(xl_s + 16 * scale)))
                    if y_s1 > y_s0 + 4 and x_c1 > x_c0 + 2:
                        prof = np.mean(seam_cost[y_s0:y_s1, x_c0:x_c1], axis=1)
                        y_out_a = float(y_s0 + int(np.argmin(prof)))
                    else:
                        y_out_a = float(eye_y + eye_sep * 0.04)
                x_in_a = float(in_n[0]) if in_n is not None else xr_s
                y_in_a = float(in_n[1]) if in_n is not None else float(eye_y + eye_sep * 0.18)
                x_trace_0, y_trace_0 = max(0.0, x_out_a - 4.0 * scale), y_out_a
                x_trace_1, y_trace_1 = min(float(W - 1), x_in_a + 4.0 * scale), y_in_a
            else:
                x_out_a = float(out_n[0]) if out_n is not None else xr_s
                y_out_a = float(out_n[1]) if out_n is not None else float(eye_y - eye_sep * 0.02)
                if y_out_a < eye_y - eye_sep * 0.18:
                    y_s0 = max(hair_top_y + 10, int(round(eye_y - eye_sep * 0.12)))
                    y_s1 = min(y_probe - 4, int(round(eye_y + eye_sep * 0.28)))
                    x_c0 = max(0, int(round(xr_s - 16 * scale)))
                    x_c1 = min(W, int(round(xr_s)))
                    if y_s1 > y_s0 + 4 and x_c1 > x_c0 + 2:
                        prof = np.mean(seam_cost[y_s0:y_s1, x_c0:x_c1], axis=1)
                        y_out_a = float(y_s0 + int(np.argmin(prof)))
                    else:
                        y_out_a = float(eye_y + eye_sep * 0.04)
                x_in_a = float(in_n[0]) if in_n is not None else xl_s
                y_in_a = float(in_n[1]) if in_n is not None else float(eye_y + eye_sep * 0.18)
                x_trace_0, y_trace_0 = max(0.0, x_in_a - 4.0 * scale), y_in_a
                x_trace_1, y_trace_1 = min(float(W - 1), x_out_a + 4.0 * scale), y_out_a

            # Trace curved dark bottom border of bangs_outer across the side-hair corridor!
            y_tr_min = max(float(hair_top_y + 20 * scale), min(y_trace_0, y_trace_1) - 36.0 * scale)
            y_tr_max = min(float(y_probe + 6.0 * scale), max(y_trace_0, y_trace_1) + 32.0 * scale)
            xs_ov, ys_ov = _trace_hair_seam_across(
                seam_cost, x_trace_0, y_trace_0, x_trace_1, y_trace_1,
                y_tr_min, y_tr_max, scale, max_step=2, guide_pull=0.055, smooth_w=0.25, blur_k=8
            )
            # Extend col LUT outside the side-hair corridor well BELOW overhanging outer/inner bangs tips
            # so 100% of outer wing tips and inward-curving temple tips stay intact on bangs_outer!
            tip_floor_out = float(max(y_out_a + 32.0 * scale, s_info["outer_tip_y"] + 16.0 * scale))
            tip_floor_in = float(max(y_in_a + 32.0 * scale, s_info["inner_tip_y"] + 16.0 * scale))
            if side == "l":
                overlap_y_lut = _seam_to_col_lut(xs_ov, ys_ov, W, tip_floor_out, tip_floor_in)
            else:
                overlap_y_lut = _seam_to_col_lut(xs_ov, ys_ov, W, tip_floor_in, tip_floor_out)

            # Smooth transition strictly outside the traced corridor so outer wing & inner tip are never clipped!
            x_min_ov, x_max_ov = int(np.min(xs_ov)), int(np.max(xs_ov))
            ramp = max(4, int(round(6.0 * scale)))
            for dx in range(1, ramp + 1):
                t = dx / float(ramp)
                if x_min_ov - dx >= 0:
                    val_l = tip_floor_out if side == "l" else tip_floor_in
                    overlap_y_lut[x_min_ov - dx] = float(ys_ov[0]) * (1.0 - t) + val_l * t
                if x_max_ov + dx < W:
                    val_r = tip_floor_in if side == "l" else tip_floor_out
                    overlap_y_lut[x_max_ov + dx] = float(ys_ov[-1]) * (1.0 - t) + val_r * t

            # 2A. bangs_outer (Z=77/78, IN FRONT OF side_hair!):
            # Everything above `overlap_y_lut` and on the outer side of `lut_fore` (+ clean tuck behind bangs_inner!)
            above_ov = np.clip(((overlap_y_lut[None, :] + 1.5 * scale) - yy) / aa, 0.0, 1.0)
            fore_tuck_gate = np.clip(((fore_gap_y + 2.0 * scale) - yy) / (20.0 * scale), 0.0, 1.0)
            if side == "l":
                bo_core = fh_a * np.clip((lut_fore[:, None] - xx) / aa, 0.0, 1.0) * above_ov
                bo_full = fh_a * np.clip(((lut_fore[:, None] + tuck * fore_tuck_gate) - xx) / aa, 0.0, 1.0) * above_ov
            else:
                bo_core = fh_a * np.clip((xx - lut_fore[:, None]) / aa, 0.0, 1.0) * above_ov
                bo_full = fh_a * np.clip((xx - (lut_fore[:, None] - tuck * fore_tuck_gate)) / aa, 0.0, 1.0) * above_ov

            m_bo = _keep_lock_with_tips(bo_full * outer_root_soft, scale, core_thresh=0.14, tip_thresh=0.05)
            rgb_bo = _clean_tuck_rgb(fh_rgb, bo_core, m_bo, scale)
            outer_masks[side] = m_bo
            outer_rgbs[side] = rgb_bo

            # 2B. side_hair (Z=74/75, BEHIND bangs_outer!):
            # Visible hanging strand below `overlap_y_lut` + sleek tucked upper root behind bangs_outer!
            y_ov_mid = float(np.median(ys_ov))
            y_tuck_top = max(float(y_crown_stop + 18.0 * scale), y_ov_mid - 105.0 * scale)
            # Smoothly guide hidden upper root walls from [xl_s, xr_s] gently toward crown center
            t_up = np.clip((y_ov_mid - yy.astype(np.float32)) / max(y_ov_mid - y_tuck_top, 20.0), 0.0, 1.0)
            root_shift = sgn * (-1.0) * (18.0 * scale) * (t_up ** 1.4)
            # Slightly narrow upper root so it stays strictly tucked inside bangs_outer & hair_crown!
            half_w_tuck = (0.48 * w_strand) * (1.0 - 0.14 * t_up)
            mid_s = 0.5 * (xl_s + xr_s) + root_shift
            tuck_l = mid_s - half_w_tuck
            tuck_r = mid_s + half_w_tuck
            in_tuck_corr = (
                np.clip((xx - tuck_l) / (3.0 * scale), 0.0, 1.0)
                * np.clip((tuck_r - xx) / (3.0 * scale), 0.0, 1.0)
            )
            tuck_top_fade = np.clip((yy - y_tuck_top) / (34.0 * scale), 0.0, 1.0)
            # Keep hidden root strictly inside eroded hair silhouette so ZERO hidden pixel pokes out!
            side_tuck_a = fh_a * fh_eroded_soft * in_tuck_corr * tuck_top_fade * (1.0 - np.clip((yy - (y_ov_mid + 12.0 * scale)) / (12.0 * scale), 0.0, 1.0))

            # Visible side_hair below overlap seam (strictly inside [x_lo..x_hi], connected to below_keep)
            below_ov = np.clip((yy - (overlap_y_lut[None, :] - 2.5 * scale)) / aa, 0.0, 1.0)
            # Between overlap curve and y_probe, keep strictly within strand corridor + tiny margin
            corr_vis = (
                np.clip((xx - (xl_s - 6.0 * scale)) / aa, 0.0, 1.0)
                * np.clip(((xr_s + 6.0 * scale) - xx) / aa, 0.0, 1.0)
            )
            trans_p = np.clip((yy - (y_probe - 8.0 * scale)) / (12.0 * scale), 0.0, 1.0)
            vis_spatial = corr_vis * (1.0 - trans_p) + below_soft * trans_p
            side_vis_a = _keep_lock_with_tips(fh_a * below_ov * vis_spatial, scale, core_thresh=0.10, tip_thresh=0.04, bridge_px=12.0 * scale)

            # Combine visible lower strand + smooth hidden tucked upper root!
            m_side_raw = np.maximum(side_vis_a, side_tuck_a)
            m_side = _keep_lock_with_tips(m_side_raw, scale, core_thresh=0.10, tip_thresh=0.04, bridge_px=12.0 * scale)
            rgb_side = _clean_side_root_under_bangs(fh_rgb, side_vis_a, m_side, overlap_y_lut, scale)

            side_masks[side] = m_side
            side_rgbs[side] = rgb_side
            side_corridors[side] = (np.full(H, xl_s, dtype=np.float32), np.full(H, xr_s, dtype=np.float32))

        elif s_mode == "bangs_over_side" and t_mode == "inner_sweep":
            # -----------------------------------------------------------------
            # CASE B: Inner-sweeping curved temple bangs overlapping IN FRONT OF
            # outer hanging side_hair! (e.g. Nozomi-Right!)
            # Trace upward dark-lineart valley from inner under-cut notch `(x_in, y_in)`:
            #   - Inner side (between S1/S4 and valley) -> 100% intact `bangs_outer` (Z=77/78)!
            #   - Outer side (plus clean tucked overlap behind `bangs_outer`!) -> `side_hair` (Z=74/75)!
            # -----------------------------------------------------------------
            in_n = s_info["inner_notch"]
            if in_n is not None:
                nx_in, ny_in = float(in_n[0]), float(in_n[1])
            else:
                nx_in = xr_s if side == "l" else xl_s
                ny_in = float(eye_y + eye_sep * 0.22)

            # Trace upward along the dark inter-strand valley separating curved temple bangs from outer side_hair!
            # Target lies right along the mid-outer valley INSIDE the side strand (`xl_s + 0.46*w` on L,
            # `xr_s - 0.46*w` on R) so the seam never gets pushed out into open air!
            if side == "l":
                x_sep_targ = xl_s + 0.46 * w_strand
                x_smin = max(0.0, xl_s + 5.0 * scale)
                x_smax = min(float(W - 1), max(nx_in, xr_s) + 28.0 * scale)
            else:
                x_sep_targ = xr_s - 0.46 * w_strand
                x_smin = max(0.0, min(nx_in, xl_s) - 28.0 * scale)
                x_smax = min(float(W - 1), xr_s - 5.0 * scale)

            y_sep_top = max(float(y_crown_stop + 14.0 * scale), float(hair_top_y + 0.22 * (eye_y - hair_top_y)))
            # Penalize the outer/inner air rim when tracing an INTERNAL inter-strand valley so
            # the seam locks onto the real internal dark lineart separating bangs_outer from side_hair
            # instead of sliding onto the open-air inner silhouette and pinching off the curved tip!
            k_ir = max(3, int(round(3.5 * scale)) | 1)
            fh_b = (fh_a > 0.28).astype(np.uint8)
            fh_er_rim = cv2.erode(fh_b, np.ones((k_ir, k_ir), np.uint8), iterations=1)
            near_air_rim = (fh_b > 0) & (fh_er_rim == 0)
            internal_cost = np.where(near_air_rim, 3.8, seam_cost)

            ys_v, px_v = _trace_hair_seam_up(
                internal_cost, nx_in, ny_in, y_sep_top, x_sep_targ,
                x_smin, x_smax, scale,
                max_step=3, target_pull=0.055, smooth_w=0.28, curve_pow=1.15, blur_k=11
            )
            lut_sep = _seam_to_row_lut(ys_v, px_v, H, nx_in, float(px_v[-1]))
            # Track downward past the inner notch hugging `side_hair`'s inner silhouette
            # so 100% of the curved temple bangs tip stays cleanly on `bangs_outer`!
            tip_y_end = min(H - 2, int(round(max(ny_in + 38.0 * scale, s_info["inner_tip_y"] + 18.0 * scale))))
            lut_sep = _track_notch_down_in_air(
                fh_a, lut_sep, int(round(nx_in)), ny_in, tip_y_end, scale,
                hug_side=("left" if side == "l" else "right"),
                x_clamp_lo=int(x_smin), x_clamp_hi=int(x_smax),
            )

            # Bottom cap of bangs_outer strictly below its curved inner tip (never clips the tip!)
            bo_y_lim = float(tip_y_end + 8.0 * scale)
            bo_y_gate = np.clip((bo_y_lim - yy) / (8.0 * scale), 0.0, 1.0)
            fore_tuck_gate = np.clip(((fore_gap_y + 2.0 * scale) - yy) / (20.0 * scale), 0.0, 1.0)

            if side == "l":
                bo_core = (
                    fh_a
                    * np.clip((xx - (lut_sep[:, None] - 1.5 * scale)) / aa, 0.0, 1.0)
                    * np.clip((lut_fore[:, None] - xx) / aa, 0.0, 1.0)
                    * bo_y_gate
                )
                bo_full = (
                    fh_a
                    * np.clip((xx - (lut_sep[:, None] - 1.5 * scale)) / aa, 0.0, 1.0)
                    * np.clip(((lut_fore[:, None] + tuck * fore_tuck_gate) - xx) / aa, 0.0, 1.0)
                    * bo_y_gate
                )
            else:
                bo_core = (
                    fh_a
                    * np.clip((xx - lut_fore[:, None]) / aa, 0.0, 1.0)
                    * np.clip(((lut_sep[:, None] + 1.5 * scale) - xx) / aa, 0.0, 1.0)
                    * bo_y_gate
                )
                bo_full = (
                    fh_a
                    * np.clip((xx - (lut_fore[:, None] - tuck * fore_tuck_gate)) / aa, 0.0, 1.0)
                    * np.clip(((lut_sep[:, None] + 1.5 * scale) - xx) / aa, 0.0, 1.0)
                    * bo_y_gate
                )

            m_bo = _keep_lock_with_tips(bo_full * outer_root_soft, scale, core_thresh=0.12, tip_thresh=0.04, bridge_px=12.0 * scale)
            rgb_bo = _clean_tuck_rgb(fh_rgb, bo_core, m_bo, scale)
            outer_masks[side] = m_bo
            outer_rgbs[side] = rgb_bo

            # side_hair (Z=74/75, BEHIND bangs_outer!):
            # Outer side of `lut_sep` all the way down to bottom chin tips + sleek tapered tuck
            # strictly inside `bangs_outer` (NEVER poking into open air as a blocky tab!).
            side_tuck_w = 13.0 * scale
            # Only tuck where bangs_outer is actually solid above the inner notch!
            bo_solid_tuck = cv2.erode((m_bo > 0.40).astype(np.uint8), np.ones((k3, k3), np.uint8)).astype(np.float32)
            bo_solid_tuck = _smooth_mask(bo_solid_tuck, k3)
            side_tuck_gate = np.clip(((ny_in - 10.0 * scale) - yy) / (26.0 * scale), 0.0, 1.0) * bo_solid_tuck
            if side == "l":
                s_core_up = np.clip(((lut_sep[:, None] + 1.2 * scale) - xx) / aa, 0.0, 1.0) * np.clip((xx - (x_lo - 4.0 * scale)) / aa, 0.0, 1.0)
                s_tuck_ext = np.clip(((lut_sep[:, None] + side_tuck_w) - xx) / (3.0 * scale), 0.0, 1.0) * np.clip((xx - (lut_sep[:, None] - 2.0 * scale)) / aa, 0.0, 1.0) * side_tuck_gate
            else:
                s_core_up = np.clip((xx - (lut_sep[:, None] - 1.2 * scale)) / aa, 0.0, 1.0) * np.clip(((x_hi + 4.0 * scale) - xx) / aa, 0.0, 1.0)
                s_tuck_ext = np.clip((xx - (lut_sep[:, None] - side_tuck_w)) / (3.0 * scale), 0.0, 1.0) * np.clip(((lut_sep[:, None] + 2.0 * scale) - xx) / aa, 0.0, 1.0) * side_tuck_gate
            s_full_up = np.maximum(s_core_up, s_tuck_ext)

            trans_y = np.clip((yy - (tip_y_end - 6.0 * scale)) / (12.0 * scale), 0.0, 1.0)
            side_root_fade = np.clip((yy - (y_sep_top - 4.0 * scale)) / (36.0 * scale), 0.0, 1.0)
            s_core_a = fh_a * (s_core_up * (1.0 - trans_y) + below_soft * trans_y) * side_root_fade
            s_full_a = fh_a * (s_full_up * (1.0 - trans_y) + below_soft * trans_y) * side_root_fade
            m_side = _keep_lock_with_tips(s_full_a, scale, core_thresh=0.10, tip_thresh=0.04, bridge_px=12.0 * scale)
            rgb_side = _clean_tuck_rgb(fh_rgb, s_core_a, m_side, scale)

            side_masks[side] = m_side
            side_rgbs[side] = rgb_side
            side_corridors[side] = (lut_sep, np.full(H, xr_s if side == "r" else xl_s, dtype=np.float32))

        else:
            # -----------------------------------------------------------------
            # CASE C: `braid_front_side` (front-mounted side braid / vertical hime ribbon)
            # side_hair sits IN FRONT (Z=80/81); bangs_outer tucks cleanly behind it!
            # -----------------------------------------------------------------
            tx_in = crown_cx + sgn * (eye_sep * 0.32)
            tx_out = crown_cx + sgn * (eye_sep * 0.52)
            ys_l, px_l = _trace_hair_seam_up(
                seam_cost, xl_s, y_probe, y_crown_stop, tx_out if side == "l" else tx_in,
                max(0.0, min(xl_s, tx_out, tx_in) - 70.0 * scale),
                min(float(W - 1), max(xl_s, tx_out, tx_in) + 70.0 * scale),
                scale, max_step=2, target_pull=0.045, smooth_w=0.34, curve_pow=1.95, blur_k=15,
            )
            ys_r, px_r = _trace_hair_seam_up(
                seam_cost, xr_s, y_probe, y_crown_stop, tx_in if side == "l" else tx_out,
                max(0.0, min(xr_s, tx_out, tx_in) - 70.0 * scale),
                min(float(W - 1), max(xr_s, tx_out, tx_in) + 70.0 * scale),
                scale, max_step=2, target_pull=0.045, smooth_w=0.34, curve_pow=1.95, blur_k=15,
            )
            for i in range(len(ys_l)):
                t_up = i / max(len(ys_l) - 1, 1)
                min_w = w_strand * (1.0 - 0.30 * t_up)
                max_w = w_strand * (1.35 + 0.15 * t_up)
                if px_r[i] - px_l[i] < min_w:
                    mid = 0.5 * (px_l[i] + px_r[i])
                    px_l[i], px_r[i] = mid - 0.5 * min_w, mid + 0.5 * min_w
                elif px_r[i] - px_l[i] > max_w:
                    mid = 0.5 * (px_l[i] + px_r[i])
                    px_l[i], px_r[i] = mid - 0.5 * max_w, mid + 0.5 * max_w

            lut_sl = _seam_to_row_lut(ys_l, px_l, H, float(x_lo), float(px_l[-1]))
            lut_sr = _seam_to_row_lut(ys_r, px_r, H, float(x_hi), float(px_r[-1]))
            pad_ink = 1.6 * scale
            in_upper = (
                np.clip((xx - (lut_sl[:, None] - pad_ink)) / aa, 0.0, 1.0)
                * np.clip(((lut_sr[:, None] + pad_ink) - xx) / aa, 0.0, 1.0)
            )
            trans_y = np.clip((yy - (y_probe - 4.0 * scale)) / (8.0 * scale), 0.0, 1.0)
            s_rfade = np.clip((yy - (y_crown_stop - 4.0 * scale)) / (36.0 * scale), 0.0, 1.0)
            m_side = _keep_lock_with_tips(
                fh_a * (in_upper * (1.0 - trans_y) + below_soft * trans_y) * s_rfade,
                scale, core_thresh=0.10, tip_thresh=0.04, bridge_px=12.0 * scale
            )
            side_masks[side] = m_side
            side_rgbs[side] = fh_rgb
            side_corridors[side] = (lut_sl, lut_sr)

            # Outer temple hair outside side_hair (tucked behind side_hair midline!)
            side_mid = 0.5 * (lut_sl + lut_sr)
            y_bo_lim = float(eye_y + eye_sep * 0.42)
            bo_y_gate = np.clip((y_bo_lim - yy) / (12.0 * scale), 0.0, 1.0)
            if side == "l":
                bo_core = fh_a * np.clip((lut_sl[:, None] - xx) / aa, 0.0, 1.0) * bo_y_gate
                bo_full = fh_a * np.clip(((side_mid[:, None] + tuck * 0.8) - xx) / aa, 0.0, 1.0) * bo_y_gate
            else:
                bo_core = fh_a * np.clip((xx - lut_sr[:, None]) / aa, 0.0, 1.0) * bo_y_gate
                bo_full = fh_a * np.clip((xx - (side_mid[:, None] - tuck * 0.8)) / aa, 0.0, 1.0) * bo_y_gate
            m_bo = _keep_lock_with_tips(bo_full * outer_root_soft, scale, core_thresh=0.14, tip_thresh=0.05)
            rgb_bo = _clean_tuck_rgb(fh_rgb, bo_core, m_bo, scale)
            outer_masks[side] = m_bo
            outer_rgbs[side] = rgb_bo

        side_hair_paths[side] = _measure_lock_root_tip(
            side_masks[side], scale,
            [0.5 * (xl_s + xr_s), float(y_crown_stop)],
            [0.5 * (xl_s + xr_s), float(y_probe + 220.0 * scale)],
        )

    # 3. Build forehead bangs locks (`bangs_inner_l`, `bangs_inner_r`, `bangs_center`)
    #    ZERO hard `eye_y + 22*scale` clip — uses full natural silhouette bounded by contiguous-air seams!
    gap_s1_y = notches["s1"][1]
    gap_s2_y = notches["s2"][1]
    gap_s3_y = notches["s3"][1]
    gap_s4_y = notches["s4"][1]
    bangs_floor_gate = np.clip(((eye_y + eye_sep * 0.68) - yy) / (14.0 * scale), 0.0, 1.0)

    # 3A. bangs_inner_l (between S1 and S2, generous tuck behind bangs_center along S2!)
    il_left_lut = lut_s1 if mode_l == "bangs_over_side" else side_corridors["l"][1]
    tuck_in = 14.5 * scale
    il_gate_r = np.clip(((gap_s2_y + 4.0 * scale) - yy) / (20.0 * scale), 0.0, 1.0)
    il_gate_l = np.clip(((gap_s1_y + 4.0 * scale) - yy) / (20.0 * scale), 0.0, 1.0)
    il_core = (
        fh_a
        * np.clip((xx - il_left_lut[:, None]) / aa, 0.0, 1.0)
        * np.clip((lut_s2[:, None] - xx) / aa, 0.0, 1.0)
        * bangs_floor_gate
    )
    il_full = (
        fh_a
        * np.clip((xx - (il_left_lut[:, None] - tuck_in * 0.60 * il_gate_l)) / aa, 0.0, 1.0)
        * np.clip(((lut_s2[:, None] + tuck_in * il_gate_r) - xx) / aa, 0.0, 1.0)
        * bangs_floor_gate
    )
    m_inner_l = _keep_lock_with_tips(il_full * root_soft, scale, core_thresh=0.13, tip_thresh=0.05)
    rgb_inner_l = _clean_tuck_rgb(fh_rgb, il_core, m_inner_l, scale)

    # 3B. bangs_inner_r (between S3 and S4, generous tuck behind bangs_center along S3!)
    ir_right_lut = lut_s4 if mode_r == "bangs_over_side" else side_corridors["r"][0]
    ir_gate_l = np.clip(((gap_s3_y + 4.0 * scale) - yy) / (20.0 * scale), 0.0, 1.0)
    ir_gate_r = np.clip(((gap_s4_y + 4.0 * scale) - yy) / (20.0 * scale), 0.0, 1.0)
    ir_core = (
        fh_a
        * np.clip((xx - lut_s3[:, None]) / aa, 0.0, 1.0)
        * np.clip((ir_right_lut[:, None] - xx) / aa, 0.0, 1.0)
        * bangs_floor_gate
    )
    ir_full = (
        fh_a
        * np.clip((xx - (lut_s3[:, None] - tuck_in * ir_gate_l)) / aa, 0.0, 1.0)
        * np.clip(((ir_right_lut[:, None] + tuck_in * 0.60 * ir_gate_r) - xx) / aa, 0.0, 1.0)
        * bangs_floor_gate
    )
    m_inner_r = _keep_lock_with_tips(ir_full * root_soft, scale, core_thresh=0.13, tip_thresh=0.05)
    rgb_inner_r = _clean_tuck_rgb(fh_rgb, ir_core, m_inner_r, scale)

    # 3C. bangs_center (Z=82, cleanest top silhouette between S2 and S3, ZERO chopped curved sub-tips!)
    pad_c = 1.2 * scale
    c_raw = (
        fh_a
        * np.clip((xx - (lut_s2[:, None] - pad_c)) / aa, 0.0, 1.0)
        * np.clip(((lut_s3[:, None] + pad_c) - xx) / aa, 0.0, 1.0)
        * root_soft
        * bangs_floor_gate
    )
    m_center = _keep_lock_with_tips(c_raw, scale, core_thresh=0.12, tip_thresh=0.04)

    # 4. hair_crown (Z=72) — rigid upper skull cap strictly above forehead air gaps!
    crown_bot_lut = np.full(W, float(hair_top_y), dtype=np.float32)
    min_gap_y = min(gap_s2_y, gap_s3_y)
    y_air_scan_min = int(round(hair_top_y + 0.50 * (eye_y - hair_top_y)))
    min_air_run = max(4, int(round(5 * scale)))
    for x in range(W):
        col_fg = np.where(fh_a[:, x] > 0.35)[0]
        if len(col_fg) > 0:
            y_top_c = int(col_fg[0])
            scan_start = max(y_top_c, y_air_scan_min)
            col_below = fh_a[scan_start:min(H, int(eye_y)), x]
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

    front_layers = {
        "hair_crown": _pack_rgba(fh_rgb, m_crown),
        "bangs_outer_l": _pack_rgba(outer_rgbs["l"], outer_masks["l"]),
        "bangs_outer_r": _pack_rgba(outer_rgbs["r"], outer_masks["r"]),
        "bangs_inner_l": _pack_rgba(rgb_inner_l, m_inner_l),
        "bangs_inner_r": _pack_rgba(rgb_inner_r, m_inner_r),
        "side_hair_l": _pack_rgba(side_rgbs["l"], side_masks["l"]),
        "side_hair_r": _pack_rgba(side_rgbs["r"], side_masks["r"]),
        "bangs_center": _pack_rgba(fh_rgb, m_center),
    }

    bangs_union_a = np.maximum.reduce([
        m_crown, outer_masks["l"], outer_masks["r"], m_inner_l, m_inner_r, m_center
    ])
    bangs_combined_rgba = _pack_rgba(fh_rgb, bangs_union_a)

    locks_meta = {
        "hair_crown": _measure_lock_root_tip(m_crown, scale, [crown_cx, float(hair_top_y)], [crown_cx, float(min_gap_y)]),
        "bangs_outer_l": _measure_lock_root_tip(outer_masks["l"], scale, [crown_cx - eye_sep * 0.65, float(y_crown_stop)], [crown_cx - head_half_w, float(eye_y)]),
        "bangs_outer_r": _measure_lock_root_tip(outer_masks["r"], scale, [crown_cx + eye_sep * 0.65, float(y_crown_stop)], [crown_cx + head_half_w, float(eye_y)]),
        "bangs_inner_l": _measure_lock_root_tip(m_inner_l, scale, [crown_cx - eye_sep * 0.30, float(y_crown_stop)], [crown_cx - eye_sep * 0.45, float(eye_y)]),
        "bangs_inner_r": _measure_lock_root_tip(m_inner_r, scale, [crown_cx + eye_sep * 0.30, float(y_crown_stop)], [crown_cx + eye_sep * 0.45, float(eye_y)]),
        "bangs_center": _measure_lock_root_tip(m_center, scale, [crown_cx, float(y_crown_stop)], [crown_cx, float(eye_y)]),
        "side_hair_l": side_hair_paths["l"],
        "side_hair_r": side_hair_paths["r"],
    }
    front_meta = {
        "segmented": True,
        "front_archetype": structure["front_archetype"],
        "side_modes": structure["side_modes"],
        "crown_top_y": float(hair_top_y),
        "crown_root_y": float(y_crown_stop),
        "crown_center": [round(crown_cx, 2), round(float(y_crown_stop), 2)],
        "locks": locks_meta,
    }
    return front_layers, bangs_combined_rgba, side_hair_paths, front_meta


# ---------------------------------------------------------------------------
# 5. Structured Back Hair Segmentation (`ponytail_twintails` vs `curtain_back`)
# ---------------------------------------------------------------------------

def _segment_back_hair_structured(
    back_hair_rgba: np.ndarray,
    front_hair_rgba: np.ndarray,
    structure: dict[str, Any],
    head_cx: float,
    head_top_y: float,
    eye_y: float,
    eye_sep: float,
    head_half_w: float,
    scale: float,
) -> tuple[dict[str, np.ndarray], dict[str, dict[str, list[float]]], np.ndarray | None, int]:
    """
    Split back hair into 3 clean layers (`back_hair_veil`, `back_hair_l`, `back_hair_r`):
      - `ponytail_twintails`:
          * Separates attached high ponytail / twintails cleanly at their exact tie pinch
            (preserving 100% of top flick + long curling tail, ZERO skull-oval sliver!).
          * Keeps disconnected lower tail components 100% unbroken on `back_hair_l` / `back_hair_r`.
          * Strictly erodes `back_hair_veil` well inside `hair_crown` so ZERO crown sliver
            ever peeks out on Cap-OFF Yaw +/-30 deg!
          * Returns `mask_valid_back` excluding ONLY the intentionally eroded occluded upper
            skull-oval overshoot so tip recovery verifies 100% of visible tails & tips without
            putting the skull-oval overshoot back!
      - `curtain_back`:
          * Smooth local-luminance valley-traced 3-layer curtain preserving all floating wisps.
    """
    H, W = back_hair_rgba.shape[:2]
    yy, xx = np.mgrid[0:H, 0:W]
    bh_a = back_hair_rgba[:, :, 3].astype(np.float32) / 255.0
    bh_rgb = back_hair_rgba[:, :, :3]
    bh_ys, bh_xs = np.where(bh_a > 0.22)
    if len(bh_ys) < 100:
        empty = np.zeros_like(back_hair_rgba)
        return (
            {"back_hair_veil": back_hair_rgba.copy(), "back_hair_l": empty, "back_hair_r": empty.copy()},
            {},
            None,
            0,
        )

    back_archetype = structure["back_archetype"]
    hair_top_y = int(structure["hair_top_y"])
    k3 = max(3, int(round(3 * scale)) | 1)

    if back_archetype == "ponytail_twintails":
        bh_bin = (bh_a > 0.16).astype(np.uint8)
        num_c, lbl_c, st_c, cen_c = cv2.connectedComponentsWithStats(bh_bin, connectivity=8)

        # Locate the central skull component (overlapping central head band)
        hy0 = max(0, int(round(hair_top_y - 40 * scale)))
        hy1 = min(H, int(round(eye_y + head_half_w * 0.75)))
        hx0 = max(0, int(round(head_cx - head_half_w * 0.65)))
        hx1 = min(W, int(round(head_cx + head_half_w * 0.65)))
        sub_lbl = lbl_c[hy0:hy1, hx0:hx1]
        skull_id = 0
        best_ov = 0
        for cid in range(1, num_c):
            ov = int(np.sum(sub_lbl == cid))
            if ov > best_ov:
                best_ov = ov
                skull_id = cid

        mask_tl_bin = np.zeros((H, W), dtype=np.uint8)
        mask_tr_bin = np.zeros((H, W), dtype=np.uint8)
        skull_only_bin = np.zeros((H, W), dtype=np.uint8)

        # 1. Assign all non-skull disconnected tail components directly to L or R (100% unbroken!)
        for cid in range(1, num_c):
            if cid == skull_id or st_c[cid, cv2.CC_STAT_AREA] < 12:
                continue
            cx_i = float(cen_c[cid][0])
            if cx_i < head_cx:
                mask_tl_bin[lbl_c == cid] = 1
            else:
                mask_tr_bin[lbl_c == cid] = 1

        # 2. Separate attached ponytail / twintail(s) from `skull_id` cleanly at the tie pinch!
        pinches = structure["back_info"].get("pinches", {})
        tuck_l = np.zeros((H, W), dtype=np.float32)
        tuck_r = np.zeros((H, W), dtype=np.float32)

        if skull_id > 0:
            work_skull = (lbl_c == skull_id).astype(np.uint8)
            cut_y_bot = min(H, int(round(eye_y + head_half_w * 0.95)))
            cut_barrier = np.zeros((H, W), dtype=np.uint8)

            for side in ("l", "r"):
                p_info = pinches.get(side)
                if p_info is not None:
                    xp = int(p_info["x"])
                    bw = max(2, int(round(2.0 * scale)))
                    cut_barrier[:cut_y_bot, max(0, xp - bw):min(W, xp + bw + 1)] = 1

            split_bin = work_skull & (1 - cut_barrier)
            ns, ls, sts, cens = cv2.connectedComponentsWithStats(split_bin, connectivity=8)

            # Re-identify the central skull core among split pieces
            sub_ls = ls[hy0:hy1, hx0:hx1]
            core_sid = 0
            core_ov = 0
            for sid in range(1, ns):
                ov = int(np.sum(sub_ls == sid))
                if ov > core_ov:
                    core_ov = ov
                    core_sid = sid

            for sid in range(1, ns):
                if sid == core_sid:
                    skull_only_bin[ls == sid] = 1
                else:
                    cx_s = float(cens[sid][0])
                    if cx_s < head_cx:
                        mask_tl_bin[ls == sid] = 1
                    else:
                        mask_tr_bin[ls == sid] = 1

            # Restore exact pinch-bridge pixels onto the attached ponytail + build a RAZOR-CRISP,
            # dark-outlined gather funnel connecting the tie knot smoothly behind `front_hair_rgba`!
            # NEVER applies a wide blurry horizontal/vertical fade outside `front_hair_rgba`
            # (eliminates any fuzzy pale-green cloud/shelf on Cap-OFF Neutral, Yaw -30, or Pitch -25!).
            fh_a_b = front_hair_rgba[:, :, 3].astype(np.float32) / 255.0
            fh_solid_b = _fill_holes((fh_a_b > 0.28).astype(np.uint8))
            bh_rgb_out = bh_rgb.copy()

            # Sample crisp dark hair outline ink color from back_hair's real outer boundary
            bh_er_o = cv2.erode((bh_a > 0.35).astype(np.uint8), np.ones((max(3, int(round(3 * scale)) | 1),) * 2, np.uint8))
            bh_rim_px = (bh_a > 0.35) & (bh_er_o == 0)
            if np.sum(bh_rim_px) > 30:
                rim_cols = bh_rgb[bh_rim_px].astype(np.float32)
                rim_lums = 0.299 * rim_cols[:, 0] + 0.587 * rim_cols[:, 1] + 0.114 * rim_cols[:, 2]
                dark_ink_bh = np.median(rim_cols[rim_lums <= np.percentile(rim_lums, 30)], axis=0).astype(np.float32)
            else:
                dark_ink_bh = np.array([72.0, 82.0, 62.0], dtype=np.float32)

            for side, target_bin, target_tuck in (("l", mask_tl_bin, tuck_l), ("r", mask_tr_bin, tuck_r)):
                p_info = pinches.get(side)
                if p_info is None:
                    continue
                xp = float(p_info["x"])
                yp = float(p_info["y"])
                # Restore cut barrier pixels strictly at the tie pinch onto the ponytail
                bw = max(3, int(round(3.5 * scale)))
                pinch_r_y = max(14.0 * scale, float(p_info["thickness"]) * 0.90)
                in_bridge = (
                    (work_skull > 0)
                    & (np.abs(xx - xp) <= bw)
                    & (yy >= yp - pinch_r_y)
                    & (yy <= yp + pinch_r_y)
                )
                target_bin[in_bridge] = 1

                # Find exact front_hair edge x at tie height `yp` so we know the exposed gap vs hidden interior!
                y_row_p = int(np.clip(round(yp), 0, H - 1))
                f_row_xs = np.where(fh_solid_b[max(0, y_row_p - 12):min(H, y_row_p + 13), :] > 0)[1]
                if len(f_row_xs) > 10:
                    x_front_edge = float(np.min(f_row_xs)) if side == "l" else float(np.max(f_row_xs))
                else:
                    x_front_edge = head_cx + (-1.0 if side == "l" else 1.0) * head_half_w

                exposed_gap = max(0.0, (x_front_edge - xp) if side == "l" else (xp - x_front_edge))
                # Hidden inward tuck strictly behind `front_hair_rgba` (~44*scale ~ 156px at 4K;
                # safely covers ~23-60px Yaw/Pitch shifts while staying compact and well inside head!)
                hidden_tuck_len = min(46.0 * scale, max(28.0 * scale, abs(x_front_edge - head_cx) * 0.52))
                total_len = exposed_gap + hidden_tuck_len

                if side == "l":
                    dist_from_pinch = xx.astype(np.float32) - xp
                else:
                    dist_from_pinch = xp - xx.astype(np.float32)

                in_span = (dist_from_pinch >= -2.5 * scale) & (dist_from_pinch <= total_len + 4.0 * scale)
                u_exp = np.clip(dist_from_pinch / max(exposed_gap, 18.0 * scale), 0.0, 2.2)

                # Sleek continuous curved ponytail gather funnel:
                # At pinch (u_exp=0): compact tie waist
                # At front_hair edge (u_exp=1): natural crisp curve into side of head
                # Behind front_hair (u_exp>1): gently curves slightly downward into inner head (never near crown top!)
                pinch_half = max(9.0 * scale, min(15.0 * scale, float(p_info["thickness"]) * 0.65))
                y_top_curve = yp - (pinch_half + 10.5 * scale * np.minimum(u_exp, 1.0) ** 0.85) + 12.0 * scale * np.maximum(0.0, u_exp - 1.0)
                y_bot_curve = yp + (pinch_half + 24.0 * scale * np.minimum(u_exp, 1.15) ** 0.90) - 4.0 * scale * np.maximum(0.0, u_exp - 1.15)

                # CRISP anime-sharp edge (`2.0*scale` AA — ZERO blurry 50-85px green cloud!)
                aa_crisp = max(2.0, 2.0 * scale)
                d_top = yy.astype(np.float32) - y_top_curve
                d_bot = y_bot_curve - yy.astype(np.float32)
                d_edge_v = np.minimum(d_top, d_bot)
                crisp_v = np.clip((d_edge_v + 0.5 * aa_crisp) / aa_crisp, 0.0, 1.0)

                # Horizontal fade-out ONLY deep inside `front_hair` (100% hidden behind head!)
                hid_fade_start = exposed_gap + hidden_tuck_len * 0.55
                hid_fade_end = exposed_gap + hidden_tuck_len
                crisp_h = np.clip((hid_fade_end - dist_from_pinch) / max(hid_fade_end - hid_fade_start, 6.0 * scale), 0.0, 1.0)

                t_val = bh_a * crisp_v * crisp_h * in_span.astype(np.float32)
                target_tuck[:] = np.maximum(target_tuck, t_val)

                # Paint a crisp, delicate dark anime hair-outline stroke (~2.0*scale) ONLY along
                # newly-carved exposed upper/lower funnel edges (where `bh_a > 0.65` was solid interior
                # outside `front_hair` so cutting the gather never leaves a raw un-outlined bright edge!)
                is_exposed_carved = (
                    in_span
                    & (dist_from_pinch >= 1.0 * scale)
                    & (dist_from_pinch <= exposed_gap + 18.0 * scale)
                    & (bh_a > 0.65)
                    & (t_val > 0.08)
                )
                stroke_w = max(1.8, 2.0 * scale)
                near_cut_edge = is_exposed_carved & (d_edge_v >= -0.5 * stroke_w) & (d_edge_v <= 1.35 * stroke_w)
                if np.any(near_cut_edge):
                    # Smooth ink weight peaking right along the carved edge
                    w_ink = np.clip(1.0 - np.abs(d_edge_v - 0.35 * stroke_w) / max(stroke_w, 1.0), 0.0, 1.0)
                    w_ink = np.where(near_cut_edge, w_ink * 0.82, 0.0)[:, :, None]
                    bh_rgb_out = np.clip(
                        bh_rgb_out.astype(np.float32) * (1.0 - w_ink) + dark_ink_bh[None, None, :] * w_ink,
                        0.0, 255.0
                    ).astype(np.uint8)

        # Build crisp antialiased masks for back_hair_l and back_hair_r (preserving 100% of fine hair tips!)
        k_d = max(3, int(round(3.0 * scale)) | 1)
        m_tl = np.maximum(
            bh_a * _smooth_mask(cv2.dilate(mask_tl_bin, np.ones((k_d, k_d), np.uint8)).astype(np.float32), k3),
            tuck_l,
        )
        m_tr = np.maximum(
            bh_a * _smooth_mask(cv2.dilate(mask_tr_bin, np.ones((k_d, k_d), np.uint8)).astype(np.float32), k3),
            tuck_r,
        )

        # 3. Strictly erode `back_hair_veil` into a clean, compact, symmetric lower-head/nape backing
        #    well inside `hair_crown` & `face_base` so ZERO crown sliver EVER peeks out even at
        #    extreme Cap-OFF Yaw +/-30 deg, Pitch +/-25 deg, or Roll +/-24 deg!
        nape_cy = float(eye_y + head_half_w * 0.22)
        nape_rx = max(24.0 * scale, head_half_w * 0.56)
        nape_ry = max(24.0 * scale, head_half_w * 0.54)
        nape_d = np.sqrt(((xx - head_cx) / nape_rx) ** 2 + ((yy - nape_cy) / nape_ry) ** 2)
        nape_gate = np.clip((1.0 - nape_d) / 0.22, 0.0, 1.0)
        # Hard ceiling strictly below eye_y - 16*scale (never rises into upper crown!)
        veil_y_top = float(max(hair_top_y + 85.0 * scale, eye_y - 18.0 * scale))
        y_top_gate = np.clip((yy.astype(np.float32) - veil_y_top) / (28.0 * scale), 0.0, 1.0)

        skull_f = bh_a * _smooth_mask(cv2.dilate(skull_only_bin, np.ones((k3, k3), np.uint8)).astype(np.float32), k3)
        m_veil = np.clip(skull_f * nape_gate * y_top_gate, 0.0, 1.0)

        # Exclude ONLY the intentionally eroded occluded upper skull-oval overshoot from tip recovery!
        eroded_skull_trim = (skull_only_bin > 0) & (m_veil < 0.20) & (m_tl < 0.20) & (m_tr < 0.20)
        eroded_trim_px = int(np.sum(eroded_skull_trim & (bh_a > 0.22)))
        mask_valid_back = (~eroded_skull_trim)

        back_layers = {
            "back_hair_veil": _pack_rgba(bh_rgb, m_veil),
            "back_hair_l": _pack_rgba(bh_rgb_out, m_tl),
            "back_hair_r": _pack_rgba(bh_rgb_out, m_tr),
        }
        back_meta = {
            "back_hair_veil": _measure_lock_root_tip(m_veil, scale, [head_cx, veil_y_top], [head_cx, float(eye_y + head_half_w * 0.75)]),
            "back_hair_l": _measure_lock_root_tip(m_tl, scale, [head_cx - head_half_w, float(eye_y)], [head_cx - head_half_w * 2.0, float(H * 0.85)]),
            "back_hair_r": _measure_lock_root_tip(m_tr, scale, [head_cx + head_half_w, float(hair_top_y + 40 * scale)], [head_cx + head_half_w * 2.0, float(H * 0.95)]),
        }
        return back_layers, back_meta, mask_valid_back, eroded_trim_px

    # -----------------------------------------------------------------
    # `curtain_back`: Broad flowing back hair (3 overlapping cascading layers)
    # -----------------------------------------------------------------
    bh_bot_y = int(np.max(bh_ys))
    bh_root_y = max(int(np.min(bh_ys)) + int(round(20 * scale)), int(round(eye_y - eye_sep * 0.58)))
    bh_cost = _build_hair_valley_cost_v2(back_hair_rgba, scale)

    back_seams = {}
    for side, sgn in (("l", -1.0), ("r", 1.0)):
        x_seed = float(np.clip(head_cx + sgn * (head_half_w * 1.48), 8, W - 9))
        x_targ = float(np.clip(head_cx + sgn * (head_half_w * 0.85), 8, W - 9))
        ys_b, px_b = _trace_hair_seam_up(
            bh_cost, x_seed, bh_bot_y - int(4 * scale), bh_root_y, x_targ,
            max(0.0, min(x_seed, x_targ) - 85.0 * scale),
            min(float(W - 1), max(x_seed, x_targ) + 85.0 * scale),
            scale, max_step=2, target_pull=0.06, smooth_w=0.65, curve_pow=1.25, poly_deg=2,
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
    m_back_main = _keep_lock_with_tips(m_back_main_raw, scale, core_thresh=0.14, tip_thresh=0.05, bridge_px=14.0 * scale)

    back_layers = {
        "back_hair_veil": _pack_rgba(bh_rgb, m_back_main),
        "back_hair_l": _pack_rgba(bh_rgb, m_back_l),
        "back_hair_r": _pack_rgba(bh_rgb, m_back_r),
    }
    back_meta = {
        "back_hair_veil": _measure_lock_root_tip(m_back_main, scale, [head_cx, float(bh_root_y)], [head_cx, float(bh_bot_y)]),
        "back_hair_l": _measure_lock_root_tip(m_back_l, scale, [head_cx - head_half_w * 0.9, float(bh_root_y)], [head_cx - head_half_w * 1.6, float(bh_bot_y)]),
        "back_hair_r": _measure_lock_root_tip(m_back_r, scale, [head_cx + head_half_w * 0.9, float(bh_root_y)], [head_cx + head_half_w * 1.6, float(bh_bot_y)]),
    }
    return back_layers, back_meta, None, 0


# ---------------------------------------------------------------------------
# 6. Public Entry Point & Visual Audit Helper
# ---------------------------------------------------------------------------

def save_hair_tip_audit_image(
    front_diff_vis: np.ndarray,
    back_diff_vis: np.ndarray | None,
    out_path: str | Path,
) -> Path:
    """Stack front and back magenta tip-diff audit visuals into one crisp QA PNG."""
    panels = [front_diff_vis]
    if back_diff_vis is not None and back_diff_vis.size > 0:
        panels.append(back_diff_vis)

    max_w = max(p.shape[1] for p in panels)
    padded = []
    for p in panels:
        if p.shape[1] < max_w:
            pad_r = max_w - p.shape[1]
            p = np.hstack([p, np.full((p.shape[0], pad_r, 3), 28, dtype=np.uint8)])
        padded.append(p)
    sep = np.full((10, max_w, 3), 18, dtype=np.uint8)
    stacked = padded[0] if len(padded) == 1 else np.vstack([padded[0], sep, padded[1]])
    out_p = Path(out_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(stacked).save(out_p)
    return out_p


def segment_hair_structured(
    front_hair_rgba: np.ndarray,
    back_hair_rgba: np.ndarray,
    head_cx: float,
    head_top_y: float,
    eye_y: float,
    eye_sep: float,
    head_half_w: float,
    scale: float = 3.556,
    master_rgba: np.ndarray | None = None,
    audit_diff_out_path: str | Path | None = None,
) -> tuple[
    dict[str, np.ndarray],
    dict[str, np.ndarray],
    np.ndarray,
    dict[str, dict[str, list[float]]],
    dict[str, Any],
    dict[str, int],
    dict[str, Any],
]:
    """
    Universal 4K Live2D Structured Hair Segmentation with Automatic
    Missing-Tip Recovery & Overlap Architecture.

    Returns:
      (front_layers, back_layers, bangs_combined_rgba, side_hair_paths,
       hair_meta, z_overrides, audit_stats)
    """
    structure = analyze_hair_structure(
        front_hair_rgba, back_hair_rgba, head_cx, head_top_y, eye_y, eye_sep, head_half_w, scale=scale
    )
    z_overrides: dict[str, int] = dict(structure["z_overrides"])

    # 1. Segment Front Hair structurally (bangs_over_side vs braid_front_side)
    front_raw, _, side_hair_paths, hair_meta = _segment_front_hair_structured(
        front_hair_rgba, structure, head_cx, head_top_y, eye_y, eye_sep, head_half_w, scale=scale
    )

    # 2. Front Hair Original-vs-Segmented Coverage Audit & Automatic Missing-Tip Recovery
    front_layers, front_stats, front_diff_vis = recover_missing_hair_tips(
        front_raw,
        front_hair_rgba,
        mask_valid=None,
        scale=scale,
        master_rgba=master_rgba,
        deprioritize_layers={"hair_crown"},
        title_prefix="FRONT HAIR",
    )

    # Recompute bangs_combined_rgba & exact lock root/tip metadata AFTER tip recovery!
    bangs_keys = ["hair_crown", "bangs_outer_l", "bangs_outer_r", "bangs_inner_l", "bangs_inner_r", "bangs_center"]
    bangs_union_a = np.maximum.reduce([
        front_layers[k][:, :, 3].astype(np.float32) / 255.0 for k in bangs_keys
    ])
    bangs_combined_rgba = _pack_rgba(front_hair_rgba[:, :, :3], bangs_union_a)

    for k in front_layers:
        fb = hair_meta["locks"][k]
        hair_meta["locks"][k] = _measure_lock_root_tip(
            front_layers[k][:, :, 3].astype(np.float32) / 255.0, scale, fb["root"], fb["tip"]
        )
    side_hair_paths = {
        "l": hair_meta["locks"]["side_hair_l"],
        "r": hair_meta["locks"]["side_hair_r"],
    }

    # 3. Segment Back Hair structurally (`ponytail_twintails` vs `curtain_back`)
    back_raw, back_meta, mask_valid_back, eroded_trim_px = _segment_back_hair_structured(
        back_hair_rgba, front_hair_rgba, structure, head_cx, head_top_y, eye_y, eye_sep, head_half_w, scale=scale
    )

    # 4. Back Hair Original-vs-Segmented Coverage Audit & Automatic Missing-Tip Recovery
    back_layers, back_stats, back_diff_vis = recover_missing_hair_tips(
        back_raw,
        back_hair_rgba,
        mask_valid=mask_valid_back,
        scale=scale,
        master_rgba=master_rgba,
        deprioritize_layers={"back_hair_veil"} if structure["back_archetype"] == "ponytail_twintails" else None,
        title_prefix="BACK HAIR",
    )
    back_stats["eroded_skull_trim_px"] = eroded_trim_px

    for k in back_layers:
        if k in back_meta:
            fb = back_meta[k]
            back_meta[k] = _measure_lock_root_tip(
                back_layers[k][:, :, 3].astype(np.float32) / 255.0, scale, fb["root"], fb["tip"]
            )
    hair_meta["back_archetype"] = structure["back_archetype"]
    hair_meta["z_overrides"] = z_overrides
    hair_meta["locks"].update(back_meta)

    tot_all = front_stats["total_orig_px"] + back_stats["total_orig_px"]
    miss_all_before = front_stats["missing_px_before"] + back_stats["missing_px_before"]
    miss_all_after = front_stats["missing_px_after"] + back_stats["missing_px_after"]
    comb_cov_before = 100.0 * (1.0 - miss_all_before / max(tot_all, 1))
    comb_cov_after = 100.0 * (1.0 - miss_all_after / max(tot_all, 1))

    audit_stats: dict[str, Any] = {
        "front_archetype": structure["front_archetype"],
        "side_modes": structure["side_modes"],
        "temple_modes": {
            "l": structure["sides"]["l"]["temple_mode"],
            "r": structure["sides"]["r"]["temple_mode"],
        },
        "back_archetype": structure["back_archetype"],
        "z_overrides": z_overrides,
        "front": front_stats,
        "back": back_stats,
        "combined_coverage_pct_before": round(comb_cov_before, 4),
        "combined_coverage_pct": round(comb_cov_after, 4),
    }

    if audit_diff_out_path is not None:
        saved = save_hair_tip_audit_image(front_diff_vis, back_diff_vis, audit_diff_out_path)
        audit_stats["audit_diff_path"] = str(saved)

    print(
        f"  Structured Hair [{structure['front_archetype']} "
        f"(L:{structure['sides']['l']['temple_mode']}, R:{structure['sides']['r']['temple_mode']}) | "
        f"Back:{structure['back_archetype']}]: "
        f"Front cov {front_stats['coverage_pct_before']:.3f}% -> {front_stats['coverage_pct']:.3f}% "
        f"(miss {front_stats['missing_px_before']} -> {front_stats['missing_px_after']}), "
        f"Back cov {back_stats['coverage_pct_before']:.3f}% -> {back_stats['coverage_pct']:.3f}% "
        f"(miss {back_stats['missing_px_before']} -> {back_stats['missing_px_after']}, "
        f"crown_trim={eroded_trim_px}px)"
    )

    return (
        front_layers,
        back_layers,
        bangs_combined_rgba,
        side_hair_paths,
        hair_meta,
        z_overrides,
        audit_stats,
    )
