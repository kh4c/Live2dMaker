"""
Live2dMaker — Palette-Adaptive 4K Parametric Anime Part Templates.

Generates zero-white-halo, straight-alpha edge-bled, sub-pixel analytically anti-aliased
4K (3072x4096) RGBA layers matched to any character's sampled palette:
  - `sample_character_palette`: extracts 13 harmonious character colors from existing layers
  - `generate_sclera_template`: almond / smug / round sclera with upper-lid shadow & lash tuck
  - `generate_round_iris_template`: genuinely round smooth jewel anime iris/eyeball
  - `generate_highlight_template`: crisp `twin_dot`, `star_crescent`, or `soft_orb` eye highlights
  - `generate_mouth_open_template`: zero-halo open anime mouth (outline, cavity, teeth, tongue)
  - `generate_mouth_closed_template`: zero-halo tapered `cat_smile`, `gentle_smile`, or `neutral`
  - `generate_nose_template`: crisp tiny `anime_tick`, `dot`, or `shadow_wedge` (zero grey cloud)
  - `generate_face_base_template`: smooth anime head/jaw silhouette with blush & dark-brown outline

All generators compute exact pixel-unit Signed Distance Fields (SDFs) inside a tight padded ROI
before placing onto a full `(H, W, 4)` uint8 RGBA canvas. Straight-alpha RGB is assigned
analytically across the outer anti-aliasing fringe and Voronoi edge-bled into adjacent transparent
pixels so ZERO white or black halo appears on dark checkerboards, light backgrounds, skin, or
WebGL2 bilinear texture sampling.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Mapping, Sequence

import cv2
import numpy as np


# ---------------------------------------------------------------------------
# Color & Straight-Alpha Helpers
# ---------------------------------------------------------------------------

DEFAULT_PALETTE: dict[str, tuple[int, int, int]] = {
    "skin": (255, 244, 238),
    "blush": (255, 206, 202),
    "chin_outline": (54, 34, 32),
    "lash_ink": (44, 24, 18),
    "iris_dark": (54, 32, 24),
    "iris_mid": (196, 140, 102),
    "iris_light": (252, 232, 174),
    "pupil": (118, 58, 38),
    "sclera_shadow": (231, 229, 238),
    "lip_ink": (116, 58, 56),
    "mouth_cavity": (210, 114, 110),
    "tongue": (252, 172, 164),
    "teeth": (253, 248, 246),
}


def _to_rgb_tuple(col: Any, fallback: tuple[int, int, int]) -> tuple[int, int, int]:
    """Normalize an RGB/RGBA sequence, numpy array, or hex string into an (R, G, B) int tuple."""
    if col is None:
        return fallback
    if isinstance(col, str):
        s = col.strip().lstrip("#")
        if len(s) == 6:
            return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
        return fallback
    arr = np.asarray(col, dtype=np.float32).ravel()
    if arr.size < 3:
        return fallback
    return (
        int(np.clip(round(float(arr[0])), 0, 255)),
        int(np.clip(round(float(arr[1])), 0, 255)),
        int(np.clip(round(float(arr[2])), 0, 255)),
    )


def _pal_rgb(palette: Mapping[str, Any] | None, key: str) -> np.ndarray:
    """Fetch a float32 (3,) RGB color from a palette dict with safe fallback."""
    fb = DEFAULT_PALETTE[key]
    if palette is None:
        return np.array(fb, dtype=np.float32)
    return np.array(_to_rgb_tuple(palette.get(key), fb), dtype=np.float32)


def _lum(rgb: np.ndarray) -> np.ndarray:
    """Perceptual Rec.601 luminance for (..., 3) float32 RGB."""
    return 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]


def _smoothstep(edge0: float | np.ndarray, edge1: float | np.ndarray, x: np.ndarray) -> np.ndarray:
    """Vectorized C1 cubic Hermite smoothstep."""
    denom = np.where(np.abs(edge1 - edge0) < 1e-6, 1e-6, edge1 - edge0)
    t = np.clip((x - edge0) / denom, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _aa_cov(sdf: np.ndarray, aa_px: float = 1.25) -> np.ndarray:
    """Convert pixel-unit signed distance (negative=inside) to crisp analytical coverage [0, 1]."""
    half = max(0.5 * aa_px, 0.25)
    return 1.0 - _smoothstep(-half, half, sdf)


def _lerp_rgb(a: np.ndarray, b: np.ndarray, w: np.ndarray) -> np.ndarray:
    """Linearly interpolate (..., 3) colors `a` -> `b` by scalar/2D weight `w` in [0, 1]."""
    ww = np.clip(w, 0.0, 1.0)
    if ww.ndim == 2:
        ww = ww[:, :, None]
    return a * (1.0 - ww) + b * ww


def bleed_straight_alpha_rgb(rgba: np.ndarray, bleed_px: int = 8) -> np.ndarray:
    """
    Propagate nearest visible RGB into adjacent transparent (`alpha == 0`) pixels up to `bleed_px`
    via exact Euclidean Voronoi distance transform. Prevents WebGL2 bilinear filtering and
    Lanczos downscaling from pulling in black (0,0,0) or white (255,255,255) across edges.
    """
    out = rgba.copy()
    a = out[:, :, 3]
    fg = a >= 8
    if not np.any(fg) or np.all(fg):
        return out
    bg_u8 = (~fg).astype(np.uint8)
    dist, labels = cv2.distanceTransformWithLabels(
        bg_u8, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL
    )
    fg_ys, fg_xs = np.where(fg)
    # OpenCV assigns 1-based labels in raster order of zero pixels (foreground pixels)
    zero_band = (a == 0) & (dist <= float(bleed_px))
    if np.any(zero_band):
        lbl = np.clip(labels[zero_band] - 1, 0, len(fg_ys) - 1)
        out[zero_band, :3] = out[fg_ys[lbl], fg_xs[lbl], :3]
    far_bg = (a == 0) & (dist > float(bleed_px))
    if np.any(far_bg):
        out[far_bg, :3] = 0
    return out


def _finalize_roi_to_canvas(
    H: int,
    W: int,
    y0: int,
    y1: int,
    x0: int,
    x1: int,
    rgb_f: np.ndarray,
    alpha_f: np.ndarray,
    bleed_px: int = 8,
) -> np.ndarray:
    """Pack float32 straight-alpha ROI RGB & alpha into a full `(H, W, 4)` uint8 RGBA canvas."""
    roi = np.zeros((y1 - y0, x1 - x0, 4), dtype=np.uint8)
    roi[:, :, :3] = np.clip(np.rint(rgb_f), 0, 255).astype(np.uint8)
    roi[:, :, 3] = np.clip(np.rint(np.clip(alpha_f, 0.0, 1.0) * 255.0), 0, 255).astype(np.uint8)
    roi = bleed_straight_alpha_rgb(roi, bleed_px=bleed_px)
    canvas = np.zeros((H, W, 4), dtype=np.uint8)
    canvas[y0:y1, x0:x1] = roi
    return canvas


def _largest_opaque_component(rgba: np.ndarray, thresh: int = 160) -> np.ndarray:
    """Return a boolean mask of the largest connected component with `alpha > thresh`."""
    if rgba is None or rgba.ndim != 3 or rgba.shape[2] < 4:
        return np.zeros((1, 1), dtype=bool)
    bin_m = (rgba[:, :, 3] > thresh).astype(np.uint8)
    if not np.any(bin_m):
        return np.zeros(rgba.shape[:2], dtype=bool)
    num, lbl, stats, _ = cv2.connectedComponentsWithStats(bin_m, connectivity=8)
    if num <= 1:
        return bin_m > 0
    best = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    return lbl == best


# ---------------------------------------------------------------------------
# Analytical SDF & Smooth Bezier Geometry Primitives
# ---------------------------------------------------------------------------

def _sd_ellipse_px(dx: np.ndarray, dy: np.ndarray, rx: float, ry: float) -> np.ndarray:
    """
    Pixel-accurate Euclidean signed distance approximation to an axis-aligned ellipse
    (Inigo Quilez first-order gradient normalization). Negative inside, positive outside.
    """
    rx = max(float(rx), 1e-3)
    ry = max(float(ry), 1e-3)
    nx = dx / rx
    ny = dy / ry
    k0 = np.sqrt(nx * nx + ny * ny)
    gx = dx / (rx * rx)
    gy = dy / (ry * ry)
    k1 = np.sqrt(gx * gx + gy * gy)
    # Near exact center (k0 -> 0), clamp cleanly to -min(rx, ry)
    return np.where(k1 > 1e-6, k0 * (k0 - 1.0) / np.maximum(k1, 1e-6), -min(rx, ry))


def _eval_cubic_bezier_chain(
    segments: Sequence[tuple[tuple[float, float], tuple[float, float], tuple[float, float], tuple[float, float]]],
    steps_per_seg: int = 24,
    closed: bool = True,
) -> np.ndarray:
    """Evaluate a sequence of cubic Bezier segments into an `(N, 2)` float32 polyline."""
    pts = []
    n_seg = len(segments)
    for i, (p0, p1, p2, p3) in enumerate(segments):
        include_end = (not closed) and (i == n_seg - 1)
        t = np.linspace(0.0, 1.0, steps_per_seg + (1 if include_end else 0), endpoint=include_end, dtype=np.float32)
        u = 1.0 - t
        b0 = (u * u * u)[:, None]
        b1 = (3.0 * u * u * t)[:, None]
        b2 = (3.0 * u * t * t)[:, None]
        b3 = (t * t * t)[:, None]
        c = (
            b0 * np.array(p0, dtype=np.float32)
            + b1 * np.array(p1, dtype=np.float32)
            + b2 * np.array(p2, dtype=np.float32)
            + b3 * np.array(p3, dtype=np.float32)
        )
        pts.append(c)
    return np.vstack(pts).astype(np.float32)


def _point_in_poly_exact(px: np.ndarray, py: np.ndarray, poly: np.ndarray) -> np.ndarray:
    """Exact float32 Jordan ray-casting inside test for 1D arrays `(M,)` against closed `(N, 2)` poly."""
    vx0 = poly[:, 0][None, :]
    vy0 = poly[:, 1][None, :]
    poly_next = np.roll(poly, -1, axis=0)
    vx1 = poly_next[:, 0][None, :]
    vy1 = poly_next[:, 1][None, :]

    px_c = px[:, None]
    py_c = py[:, None]
    cond = (vy0 > py_c) != (vy1 > py_c)
    denom = np.where(cond, vy1 - vy0, 1.0)
    x_int = vx0 + (py_c - vy0) * (vx1 - vx0) / denom
    crossings = cond & (px_c < x_int)
    return (np.sum(crossings, axis=1) & 1) == 1


def _polyline_min_dist_and_t(
    px: np.ndarray, py: np.ndarray, poly: np.ndarray, closed: bool = False
) -> tuple[np.ndarray, np.ndarray]:
    """
    Exact Euclidean distance and normalized arc parameter `t in [0, 1]` from 1D query points
    `(px, py)` to polyline `poly` of shape `(N, 2)`. Chunked for low peak RAM on 4K ROIs.
    """
    a = poly if closed else poly[:-1]
    b = np.roll(poly, -1, axis=0) if closed else poly[1:]
    ab = b - a
    seg_len = np.sqrt(np.sum(ab * ab, axis=1))
    cum_len = np.concatenate([[0.0], np.cumsum(seg_len[:-1])])
    total_len = max(float(np.sum(seg_len)), 1e-6)
    ab_len2 = np.maximum(np.sum(ab * ab, axis=1), 1e-8)

    m = px.shape[0]
    min_d2 = np.full(m, np.inf, dtype=np.float32)
    best_t = np.zeros(m, dtype=np.float32)

    chunk = 8192
    for start in range(0, m, chunk):
        end = min(m, start + chunk)
        qx = px[start:end, None]
        qy = py[start:end, None]
        apx = qx - a[None, :, 0]
        apy = qy - a[None, :, 1]
        proj = np.clip((apx * ab[None, :, 0] + apy * ab[None, :, 1]) / ab_len2[None, :], 0.0, 1.0)
        dx = apx - proj * ab[None, :, 0]
        dy = apy - proj * ab[None, :, 1]
        d2 = dx * dx + dy * dy
        idx = np.argmin(d2, axis=1)
        row_i = np.arange(end - start)
        min_d2[start:end] = d2[row_i, idx]
        arc = cum_len[idx] + proj[row_i, idx] * seg_len[idx]
        best_t[start:end] = arc / total_len

    return np.sqrt(np.maximum(min_d2, 0.0)), best_t


def _closed_poly_sdf_roi(
    rh: int, rw: int, poly_local: np.ndarray, band_px: int = 24
) -> np.ndarray:
    """
    Fast, exact sub-pixel Euclidean signed distance field on a `(rh, rw)` ROI grid for a
    closed float32 polygon `poly_local`. Uses narrow-band exact polyline distance + exact
    float32 ray-casting sign, giving float32 precision within `±band_px` of the contour.
    """
    pts_i = np.rint(poly_local).astype(np.int32).reshape(-1, 1, 2)
    rough_mask = np.zeros((rh, rw), dtype=np.uint8)
    cv2.fillPoly(rough_mask, [pts_i], 1)

    k = max(3, int(band_px) * 2 + 1)
    kern = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
    dil = cv2.dilate(rough_mask, kern, iterations=1)
    ero = cv2.erode(rough_mask, kern, iterations=1)
    band = (dil > 0) & (ero == 0)

    sdf = np.where(rough_mask > 0, -float(band_px), float(band_px)).astype(np.float32)
    bys, bxs = np.where(band)
    if len(bxs) > 0:
        px = bxs.astype(np.float32)
        py = bys.astype(np.float32)
        dist, _ = _polyline_min_dist_and_t(px, py, poly_local, closed=True)
        inside = _point_in_poly_exact(px, py, poly_local)
        sdf[bys, bxs] = np.where(inside, -dist, dist)
    return sdf


# ---------------------------------------------------------------------------
# 1. Palette Sampling
# ---------------------------------------------------------------------------

def sample_character_palette(
    master_rgba: np.ndarray | None,
    face_rgba: np.ndarray | None,
    iris_rgba: np.ndarray | None,
    lash_rgba: np.ndarray | None,
    mouth_open_rgba: np.ndarray | None = None,
    *,
    sclera_rgba: np.ndarray | None = None,
) -> dict[str, tuple[int, int, int]]:
    """
    Sample a complete 13-color palette matched to an anime character's existing RGBA layers.
    Works seamlessly on both full-canvas 4K `(4096, 3072, 4)` arrays and tight cropped PNGs,
    including two-eye `iris_rgba` or `face_rgba` with baked forehead hair shadows.

    Returns dict with `(R, G, B)` int tuples for:
      `skin`, `blush`, `chin_outline`, `lash_ink`, `iris_dark`, `iris_mid`, `iris_light`,
      `pupil`, `sclera_shadow`, `lip_ink`, `mouth_cavity`, `tongue`, `teeth`.
    """
    pal: dict[str, tuple[int, int, int]] = dict(DEFAULT_PALETTE)

    # --- A. Skin, Blush, Chin Outline from face_rgba ---
    skin_f = np.array(DEFAULT_PALETTE["skin"], dtype=np.float32)
    blush_f = np.array(DEFAULT_PALETTE["blush"], dtype=np.float32)
    chin_f = np.array(DEFAULT_PALETTE["chin_outline"], dtype=np.float32)
    has_face = face_rgba is not None and face_rgba.ndim == 3 and np.sum(face_rgba[:, :, 3] > 180) > 100

    if has_face:
        f_comp = _largest_opaque_component(face_rgba, thresh=180)
        fys, fxs = np.where(f_comp)
        y0, y1 = int(fys.min()), int(fys.max())
        x0, x1 = int(fxs.min()), int(fxs.max())
        fh = max(1, y1 - y0)
        fw = max(1, x1 - x0)
        fcx = 0.5 * (x0 + x1)

        # Slice tight face ROI for fast indexing
        f_sub = face_rgba[y0 : y1 + 1, x0 : x1 + 1, :3].astype(np.float32)
        m_sub = f_comp[y0 : y1 + 1, x0 : x1 + 1]
        yy, xx = np.mgrid[0 : f_sub.shape[0], 0 : f_sub.shape[1]]
        cx_l = fcx - x0

        # Lit skin: lower-center cheek/chin region (avoids baked forehead bangs shadow & cheek blush!)
        lc = (
            m_sub
            & (yy >= 0.52 * fh)
            & (yy <= 0.90 * fh)
            & (np.abs(xx - cx_l) <= 0.28 * fw)
        )
        skin_px = f_sub[lc] if np.sum(lc) >= 50 else f_sub[m_sub]
        skin_l = _lum(skin_px)
        lo_p, hi_p = np.percentile(skin_l, [50, 92])
        bright_skin = skin_px[(skin_l >= lo_p) & (skin_l <= hi_p)]
        skin_f = np.median(bright_skin if len(bright_skin) >= 20 else skin_px, axis=0)
        pal["skin"] = _to_rgb_tuple(skin_f, DEFAULT_PALETTE["skin"])

        # Blush: bilateral cheek zones, highest redness score (R - 0.5*(G+B))
        skin_lum = float(_lum(skin_f))
        skin_red = float(skin_f[0] - 0.5 * (skin_f[1] + skin_f[2]))
        cheek = (
            m_sub
            & (yy >= 0.50 * fh)
            & (yy <= 0.80 * fh)
            & (np.abs(xx - cx_l) >= 0.14 * fw)
            & (np.abs(xx - cx_l) <= 0.43 * fw)
        )
        if np.sum(cheek) >= 40:
            ch_px = f_sub[cheek]
            ch_lum = _lum(ch_px)
            ch_ok = ch_px[ch_lum > skin_lum - 65.0]
            if len(ch_ok) >= 20:
                red = ch_ok[:, 0] - 0.5 * (ch_ok[:, 1] + ch_ok[:, 2])
                top_blush = ch_ok[red >= np.percentile(red, 85)]
                cand_blush = np.median(top_blush, axis=0)
                cand_red = float(cand_blush[0] - 0.5 * (cand_blush[1] + cand_blush[2]))
                if cand_red >= skin_red + 8.0:
                    blush_f = cand_blush
                else:
                    blush_f = np.array(
                        [min(255.0, skin_f[0] + 6.0), skin_f[1] * 0.86, skin_f[2] * 0.85],
                        dtype=np.float32,
                    )
        else:
            blush_f = np.array(
                [min(255.0, skin_f[0] + 6.0), skin_f[1] * 0.86, skin_f[2] * 0.85],
                dtype=np.float32,
            )
        pal["blush"] = _to_rgb_tuple(blush_f, DEFAULT_PALETTE["blush"])

        # Chin / jawline outline: darkest border pixels along lower 55% of face silhouette
        er_k = max(5, int(round(fw * 0.024)) | 1)
        eroded = cv2.erode(m_sub.astype(np.uint8), np.ones((er_k, er_k), np.uint8)) > 0
        border = m_sub & (~eroded) & (yy >= 0.46 * fh)
        if np.sum(border) >= 20:
            b_px = f_sub[border]
            b_lum = _lum(b_px)
            dark_b = b_px[b_lum <= np.percentile(b_lum, 16)]
            cand_chin = np.median(dark_b, axis=0)
            if float(_lum(cand_chin)) < skin_lum - 65.0:
                chin_f = cand_chin
                pal["chin_outline"] = _to_rgb_tuple(chin_f, DEFAULT_PALETTE["chin_outline"])

    # --- B. Lash Ink from lash_rgba ---
    lash_f = np.array(DEFAULT_PALETTE["lash_ink"], dtype=np.float32)
    if lash_rgba is not None and lash_rgba.ndim == 3 and np.sum(lash_rgba[:, :, 3] > 140) > 20:
        l_px = lash_rgba[lash_rgba[:, :, 3] > 140, :3].astype(np.float32)
        l_lum = _lum(l_px)
        lash_f = np.median(l_px[l_lum <= np.percentile(l_lum, 35)], axis=0)
        pal["lash_ink"] = _to_rgb_tuple(lash_f, DEFAULT_PALETTE["lash_ink"])
        # If chin outline wasn't found on face_rgba, warm lash_ink slightly for jawline
        if has_face and pal["chin_outline"] == DEFAULT_PALETTE["chin_outline"]:
            chin_f = np.clip(lash_f * 0.82 + np.array([22.0, 12.0, 12.0], dtype=np.float32), 0, 255)
            pal["chin_outline"] = _to_rgb_tuple(chin_f, DEFAULT_PALETTE["chin_outline"])

    # --- C. Iris Dark, Mid, Light, Pupil from iris_rgba (largest single eye component!) ---
    if iris_rgba is not None and iris_rgba.ndim == 3 and np.sum(iris_rgba[:, :, 3] > 160) > 40:
        i_comp = _largest_opaque_component(iris_rgba, thresh=160)
        iys, ixs = np.where(i_comp)
        iy0, iy1 = int(iys.min()), int(iys.max())
        ix0, ix1 = int(ixs.min()), int(ixs.max())
        ih = max(1, iy1 - iy0)
        iw = max(1, ix1 - ix0)

        i_sub_u8 = iris_rgba[iy0 : iy1 + 1, ix0 : ix1 + 1, :3]
        i_sub = i_sub_u8.astype(np.float32)
        i_hsv = cv2.cvtColor(i_sub_u8, cv2.COLOR_RGB2HSV).astype(np.float32)
        im_sub = i_comp[iy0 : iy1 + 1, ix0 : ix1 + 1]
        iyy, ixx = np.mgrid[0 : i_sub.shape[0], 0 : i_sub.shape[1]]
        icx_l = 0.5 * iw
        icy_l = 0.5 * ih

        # Outer limbal ring -> iris_dark
        rim_k = max(3, int(round(min(iw, ih) * 0.11)) | 1)
        i_ero = cv2.erode(im_sub.astype(np.uint8), np.ones((rim_k, rim_k), np.uint8)) > 0
        i_rim = im_sub & (~i_ero)
        rim_px = i_sub[i_rim] if np.sum(i_rim) >= 15 else i_sub[im_sub]
        rim_lum = _lum(rim_px)
        iris_dark_f = np.median(rim_px[rim_lum <= np.percentile(rim_lum, 28)], axis=0)

        # Central oval -> pupil
        pup_ell = (((ixx - icx_l) / max(0.18 * iw, 2.0)) ** 2 + ((iyy - icy_l) / max(0.25 * ih, 2.0)) ** 2) <= 1.0
        pup_m = im_sub & pup_ell
        if np.sum(pup_m) >= 12:
            p_px = i_sub[pup_m]
            p_lum = _lum(p_px)
            pupil_f = np.median(p_px[p_lum <= np.percentile(p_lum, 35)], axis=0)
        else:
            pupil_f = iris_dark_f * 0.90

        # Iris interior (exclude limbal ring, central pupil, and pure-white specular glints)
        not_glint = ~((i_hsv[:, :, 1] < 28.0) & (i_hsv[:, :, 2] > 245.0))
        i_body = i_ero & (~pup_ell) & not_glint
        if np.sum(i_body) < 25:
            i_body = im_sub & (~pup_ell)

        i_up = i_body & (iyy <= icy_l + 0.04 * ih)
        i_lo = i_body & (iyy >= icy_l - 0.02 * ih)
        iris_mid_f = np.median(i_sub[i_up], axis=0) if np.sum(i_up) >= 12 else np.median(i_sub[i_body], axis=0)
        if np.sum(i_lo) >= 12:
            lo_px = i_sub[i_lo]
            lo_lum = _lum(lo_px)
            iris_light_f = np.median(lo_px[lo_lum >= np.percentile(lo_lum, 62)], axis=0)
        else:
            all_b = i_sub[i_body]
            all_l = _lum(all_b)
            iris_light_f = np.median(all_b[all_l >= np.percentile(all_l, 75)], axis=0)

        # Enforce clean monotonic brightness hierarchy: iris_dark < iris_mid < iris_light
        if float(_lum(iris_mid_f)) <= float(_lum(iris_dark_f)) + 15.0:
            iris_dark_f = np.clip(iris_mid_f * 0.42, 0, 255)
        if float(_lum(iris_light_f)) <= float(_lum(iris_mid_f)) + 18.0:
            iris_light_f = np.clip(iris_mid_f * 1.28 + 22.0, 0, 255)

        pal["iris_dark"] = _to_rgb_tuple(iris_dark_f, DEFAULT_PALETTE["iris_dark"])
        pal["iris_mid"] = _to_rgb_tuple(iris_mid_f, DEFAULT_PALETTE["iris_mid"])
        pal["iris_light"] = _to_rgb_tuple(iris_light_f, DEFAULT_PALETTE["iris_light"])
        pal["pupil"] = _to_rgb_tuple(pupil_f, DEFAULT_PALETTE["pupil"])

    # --- D. Sclera Shadow (sampled if sclera_rgba passed, else harmonized cool-lavender) ---
    if sclera_rgba is not None and sclera_rgba.ndim == 3 and np.sum(sclera_rgba[:, :, 3] > 160) > 40:
        s_comp = _largest_opaque_component(sclera_rgba, thresh=160)
        sys_s, _ = np.where(s_comp)
        sy0, sy1 = int(sys_s.min()), int(sys_s.max())
        sh = max(1, sy1 - sy0)
        s_yy = np.arange(sclera_rgba.shape[0])[:, None]
        top_s = s_comp & (s_yy <= sy0 + 0.34 * sh)
        if np.sum(top_s) >= 20:
            s_px = sclera_rgba[top_s, :3].astype(np.float32)
            s_lum = _lum(s_px)
            valid = s_px[(s_lum > 185.0) & (s_lum < 248.0)]
            if len(valid) >= 15:
                pal["sclera_shadow"] = _to_rgb_tuple(
                    np.median(valid, axis=0), DEFAULT_PALETTE["sclera_shadow"]
                )
    else:
        # Subtle lavender-cool shadow harmonized lightly with character skin tone
        base_sh = np.array([227.0, 226.0, 236.0], dtype=np.float32)
        pal["sclera_shadow"] = _to_rgb_tuple(
            base_sh * 0.88 + skin_f * 0.12, DEFAULT_PALETTE["sclera_shadow"]
        )

    # --- E. Lip Ink, Mouth Cavity, Tongue, Teeth from mouth_open_rgba (or derived) ---
    has_mouth = (
        mouth_open_rgba is not None
        and mouth_open_rgba.ndim == 3
        and np.sum(mouth_open_rgba[:, :, 3] > 160) >= 60
    )
    if has_mouth:
        m_comp = _largest_opaque_component(mouth_open_rgba, thresh=160)
        mys, mxs = np.where(m_comp)
        my0, my1 = int(mys.min()), int(mys.max())
        mx0, mx1 = int(mxs.min()), int(mxs.max())
        mh = max(1, my1 - my0)
        mw = max(1, mx1 - mx0)

        mo_u8 = mouth_open_rgba[my0 : my1 + 1, mx0 : mx1 + 1, :3]
        mo_f = mo_u8.astype(np.float32)
        mo_hsv = cv2.cvtColor(mo_u8, cv2.COLOR_RGB2HSV).astype(np.float32)
        mm_sub = m_comp[my0 : my1 + 1, mx0 : mx1 + 1]
        myy, _ = np.mgrid[0 : mo_f.shape[0], 0 : mo_f.shape[1]]

        # Lip ink: darkest 12% of outer perimeter ring
        mk = max(3, int(round(min(mw, mh) * 0.08)) | 1)
        m_ero = cv2.erode(mm_sub.astype(np.uint8), np.ones((mk, mk), np.uint8)) > 0
        m_rim = mm_sub & (~m_ero)
        rim_m_px = mo_f[m_rim] if np.sum(m_rim) >= 15 else mo_f[mm_sub]
        rim_m_lum = _lum(rim_m_px)
        lip_f = np.median(rim_m_px[rim_m_lum <= np.percentile(rim_m_lum, 18)], axis=0)
        if float(_lum(lip_f)) > 148.0:
            lip_f = np.clip(chin_f * 0.55 + np.array([90.0, 44.0, 44.0], dtype=np.float32) * 0.45, 0, 255)
        pal["lip_ink"] = _to_rgb_tuple(lip_f, DEFAULT_PALETTE["lip_ink"])

        # Teeth: bright low-saturation strip in upper 32%
        teeth_m = mm_sub & (myy <= 0.32 * mh) & (mo_hsv[:, :, 1] < 65.0) & (mo_hsv[:, :, 2] > 205.0)
        if np.sum(teeth_m) >= 10:
            pal["teeth"] = _to_rgb_tuple(np.median(mo_f[teeth_m], axis=0), DEFAULT_PALETTE["teeth"])

        # Upper mouth cavity: deeper coral-pink band below teeth & above tongue
        cav_m = (
            m_ero
            & (myy >= 0.14 * mh)
            & (myy <= 0.50 * mh)
            & (mo_hsv[:, :, 1] > 40.0)
            & (mo_hsv[:, :, 2] > 95.0)
            & (mo_hsv[:, :, 2] < 238.0)
        )
        cav_f = np.array(DEFAULT_PALETTE["mouth_cavity"], dtype=np.float32)
        if np.sum(cav_m) >= 15:
            c_px = mo_f[cav_m]
            c_lum = _lum(c_px)
            cav_f = np.median(c_px[c_lum <= np.percentile(c_lum, 45)], axis=0)

        # Lower tongue: brighter warm pink in lower half
        tong_m = (
            m_ero
            & (myy >= 0.46 * mh)
            & (myy <= 0.90 * mh)
            & (mo_hsv[:, :, 1] > 32.0)
            & (mo_hsv[:, :, 2] > 155.0)
        )
        tong_f = np.array(DEFAULT_PALETTE["tongue"], dtype=np.float32)
        if np.sum(tong_m) >= 15:
            tong_f = np.median(mo_f[tong_m], axis=0)

        # Guarantee clean visual separation between deeper cavity and lighter tongue
        if float(_lum(tong_f)) < float(_lum(cav_f)) + 16.0:
            cav_f = np.clip(cav_f * 0.85, 0, 255)
            tong_f = np.clip(tong_f * 1.08 + np.array([14.0, 10.0, 10.0], dtype=np.float32), 0, 255)

        pal["mouth_cavity"] = _to_rgb_tuple(cav_f, DEFAULT_PALETTE["mouth_cavity"])
        pal["tongue"] = _to_rgb_tuple(tong_f, DEFAULT_PALETTE["tongue"])
    else:
        # Derive harmonious mouth colors from chin_outline & blush
        lip_f = np.clip(chin_f * 0.48 + np.array([150.0, 74.0, 72.0], dtype=np.float32) * 0.52, 0, 255)
        pal["lip_ink"] = _to_rgb_tuple(lip_f, DEFAULT_PALETTE["lip_ink"])
        cav_f = np.clip(blush_f * 0.35 + np.array([196.0, 96.0, 96.0], dtype=np.float32) * 0.65, 0, 255)
        pal["mouth_cavity"] = _to_rgb_tuple(cav_f, DEFAULT_PALETTE["mouth_cavity"])
        tong_f = np.clip(blush_f * 0.45 + np.array([252.0, 162.0, 156.0], dtype=np.float32) * 0.55, 0, 255)
        pal["tongue"] = _to_rgb_tuple(tong_f, DEFAULT_PALETTE["tongue"])
        teeth_f = np.clip(skin_f * 0.25 + np.array([253.0, 250.0, 250.0], dtype=np.float32) * 0.75, 0, 255)
        pal["teeth"] = _to_rgb_tuple(teeth_f, DEFAULT_PALETTE["teeth"])

    return pal


# ---------------------------------------------------------------------------
# 2. Sclera Template
# ---------------------------------------------------------------------------

def generate_sclera_template(
    H: int,
    W: int,
    center: Sequence[float],
    half_w: float,
    half_h: float,
    style: str = "anime_smug",
    shadow_rgb: Any = None,
    s: float = 3.556,
) -> np.ndarray:
    """
    Generate a crisp zero-halo anime sclera layer with soft upper-lid cast shadow and a subtle
    upward tuck behind the upper eyelash so blinks never reveal a white gap.

    Styles:
      - `"anime_smug"` (default): wide half-lidded almond with gently arched flat-ish top
      - `"almond"`: classic expressive curved anime almond
      - `"round"`: fuller rounded doe-eyed anime sclera
    """
    cx, cy = float(center[0]), float(center[1])
    hw = max(float(half_w), 6.0)
    hh = max(float(half_h), 4.0)

    if isinstance(shadow_rgb, Mapping):
        sh_col = _pal_rgb(shadow_rgb, "sclera_shadow")
    else:
        sh_col = np.array(_to_rgb_tuple(shadow_rgb, DEFAULT_PALETTE["sclera_shadow"]), dtype=np.float32)

    # Subtle upward tuck behind upper lash so blinking seals 100% cleanly
    tuck_px = min(3.2 * float(s), 0.24 * hh)
    pad = int(math.ceil(max(16.0, 6.0 * s + tuck_px)))
    x0 = max(0, int(math.floor(cx - hw - pad)))
    x1 = min(W, int(math.ceil(cx + hw + pad)))
    y0 = max(0, int(math.floor(cy - hh - tuck_px - pad)))
    y1 = min(H, int(math.ceil(cy + hh + pad)))
    if x1 <= x0 or y1 <= y0:
        return np.zeros((H, W, 4), dtype=np.uint8)

    rh, rw = y1 - y0, x1 - x0
    cx_l, cy_l = cx - x0, cy - y0
    tk = tuck_px / hh  # Normalized upward tuck fraction

    st = (style or "anime_smug").lower()
    if st in ("almond", "classic_almond"):
        norm_segs = [
            ((-1.00, 0.02), (-0.72, -0.78 - tk * 0.7), (-0.32, -1.00 - tk), (0.00, -1.00 - tk)),
            ((0.00, -1.00 - tk), (0.32, -1.00 - tk), (0.72, -0.78 - tk * 0.7), (1.00, 0.02)),
            ((1.00, 0.02), (0.78, 0.72), (0.36, 0.98), (0.00, 1.00)),
            ((0.00, 1.00), (-0.36, 0.98), (-0.78, 0.72), (-1.00, 0.02)),
        ]
        shadow_band_y = -0.34
    elif st in ("round", "cute_round", "doe"):
        norm_segs = [
            ((-0.98, -0.06), (-0.94, -0.80 - tk * 0.6), (-0.48, -1.02 - tk), (0.00, -1.02 - tk)),
            ((0.00, -1.02 - tk), (0.48, -1.02 - tk), (0.94, -0.80 - tk * 0.6), (0.98, -0.06)),
            ((0.98, -0.06), (0.98, 0.68), (0.56, 1.00), (0.00, 1.00)),
            ((0.00, 1.00), (-0.56, 1.00), (-0.98, 0.68), (-0.98, -0.06)),
        ]
        shadow_band_y = -0.38
    else:  # "anime_smug"
        norm_segs = [
            ((-0.98, -0.30 - tk * 0.25), (-0.74, -0.84 - tk * 0.85), (-0.34, -0.96 - tk), (0.00, -0.96 - tk)),
            ((0.00, -0.96 - tk), (0.34, -0.96 - tk), (0.74, -0.84 - tk * 0.85), (0.98, -0.30 - tk * 0.25)),
            ((0.98, -0.30 - tk * 0.25), (1.02, 0.18), (0.74, 0.88), (0.30, 0.97)),
            ((0.30, 0.97), (0.10, 1.00), (-0.10, 1.00), (-0.30, 0.97)),
            ((-0.30, 0.97), (-0.74, 0.88), (-1.02, 0.18), (-0.98, -0.30 - tk * 0.25)),
        ]
        shadow_band_y = -0.18

    scaled_segs = [
        (
            (cx_l + p0[0] * hw, cy_l + p0[1] * hh),
            (cx_l + p1[0] * hw, cy_l + p1[1] * hh),
            (cx_l + p2[0] * hw, cy_l + p2[1] * hh),
            (cx_l + p3[0] * hw, cy_l + p3[1] * hh),
        )
        for p0, p1, p2, p3 in norm_segs
    ]
    poly = _eval_cubic_bezier_chain(scaled_segs, steps_per_seg=24, closed=True)
    sdf = _closed_poly_sdf_roi(rh, rw, poly, band_px=max(12, int(round(4.5 * s))))

    yy, xx = np.mgrid[0:rh, 0:rw].astype(np.float32)
    nx = (xx - cx_l) / hw
    ny = (yy - cy_l) / hh

    # Pure luminous sclera white + curved anime upper-lid cast shadow + tucked shadow strip
    white_col = np.array([254.0, 254.0, 255.0], dtype=np.float32)
    tuck_col = np.clip(sh_col * 0.955, 0, 255)

    # Curved shadow boundary following upper lid arch
    arch_y = shadow_band_y + 0.22 * (nx * nx)
    # Crisp-soft cel transition for upper lid shadow
    sh_w = 1.0 - _smoothstep(arch_y - 0.10, arch_y + 0.16, ny)
    # Deeper shadow inside tucked strip behind upper lash
    tuck_arch = -0.78 + 0.28 * (nx * nx)
    tuck_w = 1.0 - _smoothstep(tuck_arch - 0.10, tuck_arch + 0.10, ny)

    # Subtle ambient shading right at outer/inner corners for 3D eyeball roundness
    corner_sh = np.clip((nx * nx - 0.62) / 0.38, 0.0, 1.0) * 0.22

    rgb = _lerp_rgb(white_col[None, None, :], sh_col[None, None, :], np.clip(sh_w + corner_sh * (1.0 - sh_w), 0.0, 1.0))
    rgb = _lerp_rgb(rgb, tuck_col[None, None, :], tuck_w * 0.72)

    alpha = _aa_cov(sdf, aa_px=max(1.25, 0.42 * s))
    return _finalize_roi_to_canvas(H, W, y0, y1, x0, x1, rgb, alpha, bleed_px=8)


# ---------------------------------------------------------------------------
# 3. Round Jewel Anime Iris Template
# ---------------------------------------------------------------------------

def generate_round_iris_template(
    H: int,
    W: int,
    center: Sequence[float],
    rx: float,
    ry: float,
    palette: Mapping[str, Any] | None,
    style: str = "jewel_anime",
) -> np.ndarray:
    """
    Generate a genuinely ROUND smooth anime eyeball/iris with dark limbal ring, rich
    top-to-bottom radial/vertical shading, central oval pupil, and crisp luminous bottom
    crescent glow. Works standalone OR as a clean round backing behind half-lidded irises!

    Styles:
      - `"jewel_anime"` (default): classic vertical oval jewel pupil + rich amber/gem layers
      - `"cat_slit"`: sleeker narrow vertical oval pupil for smug/feline anime characters
      - `"soft_round"`: larger soft round cute pupil
    """
    cx, cy = float(center[0]), float(center[1])
    rx = max(float(rx), 6.0)
    ry = max(float(ry), 6.0)
    r_min = min(rx, ry)

    c_dark = _pal_rgb(palette, "iris_dark")
    c_mid = _pal_rgb(palette, "iris_mid")
    c_light = _pal_rgb(palette, "iris_light")
    c_pupil = _pal_rgb(palette, "pupil")

    pad = int(math.ceil(max(14.0, r_min * 0.22)))
    x0 = max(0, int(math.floor(cx - rx - pad)))
    x1 = min(W, int(math.ceil(cx + rx + pad)))
    y0 = max(0, int(math.floor(cy - ry - pad)))
    y1 = min(H, int(math.ceil(cy + ry + pad)))
    if x1 <= x0 or y1 <= y0:
        return np.zeros((H, W, 4), dtype=np.uint8)

    rh, rw = y1 - y0, x1 - x0
    cx_l, cy_l = cx - x0, cy - y0
    yy, xx = np.mgrid[0:rh, 0:rw].astype(np.float32)
    dx = xx - cx_l
    dy = yy - cy_l
    nx = dx / rx
    ny = dy / ry
    rad = np.sqrt(nx * nx + ny * ny)
    ang = np.arctan2(ny, nx)

    sdf_outer = _sd_ellipse_px(dx, dy, rx, ry)
    aa = max(1.25, r_min * 0.025)

    # 1. Base rich top-to-bottom + radial iris color gradient
    # Upper-to-lower anime horizon transition (warm shaded top ~38% -> luminous lower ~62%)
    horizon = _smoothstep(-0.24, 0.16, ny + 0.08 * (nx * nx))
    upper_depth = _smoothstep(-0.90, -0.10, ny)
    upper_col = _lerp_rgb(
        (c_dark * 0.34 + c_mid * 0.66)[None, None, :],
        c_mid[None, None, :],
        upper_depth,
    )
    lower_glow = np.clip(c_light * 1.03 + 4.0, 0, 255)
    rgb = _lerp_rgb(upper_col, lower_glow[None, None, :], horizon)

    # Subtle radial jewel depth: gently richer near mid-ring and soft outer darkening
    outer_vign = _smoothstep(0.58, 0.94, rad)
    rgb = _lerp_rgb(rgb, (c_mid * 0.76 + c_dark * 0.24)[None, None, :], outer_vign * 0.28)

    # Subtle radial jewel facets in mid-ring (clean & refined, never noisy)
    st = (style or "jewel_anime").lower()
    if st in ("jewel_anime", "cat_slit"):
        ring_mask = _smoothstep(0.28, 0.48, rad) * (1.0 - _smoothstep(0.72, 0.90, rad))
        rays = 0.5 + 0.5 * np.cos(ang * 14.0 + 0.4)
        facet_col = np.clip(c_light * 1.07 + 10.0, 0, 255)
        rgb = _lerp_rgb(rgb, facet_col[None, None, :], ring_mask * rays * 0.10 * horizon)

    # 2. Crisp luminous bottom crescent glow (signature jewel anime reflection!)
    # Crescent = inside inner circle (rad < 0.80) minus slightly raised inner circle
    cresc_outer = _sd_ellipse_px(dx, dy - 0.04 * ry, rx * 0.81, ry * 0.80)
    cresc_cut = _sd_ellipse_px(dx, dy + 0.19 * ry, rx * 0.72, ry * 0.70)
    cresc_sdf = np.maximum(cresc_outer, -cresc_cut)
    cresc_mask = _aa_cov(cresc_sdf, aa_px=max(2.5, r_min * 0.08)) * _smoothstep(0.05, 0.35, ny)
    cresc_col = np.clip(c_light * 0.72 + np.array([255.0, 254.0, 246.0], dtype=np.float32) * 0.28, 0, 255)
    rgb = _lerp_rgb(rgb, cresc_col[None, None, :], cresc_mask * 0.82)

    # 3. Soft upper eyelid cast shadow curved across top ~26% of iris
    lid_curve = -0.40 + 0.16 * (nx * nx)
    lid_sh = 1.0 - _smoothstep(lid_curve - 0.16, lid_curve + 0.22, ny)
    lid_col = c_dark * 0.48 + c_mid * 0.52
    rgb = _lerp_rgb(rgb, lid_col[None, None, :], lid_sh * 0.28)

    # 4. Expressive central pupil oval (with subtle halo & jewel inner glint)
    if st == "cat_slit":
        prx, pry = 0.185 * rx, 0.365 * ry
        p_cy = cy_l - 0.01 * ry
    elif st == "soft_round":
        prx, pry = 0.295 * rx, 0.315 * ry
        p_cy = cy_l - 0.02 * ry
    else:  # "jewel_anime"
        prx, pry = 0.225 * rx, 0.345 * ry
        p_cy = cy_l - 0.02 * ry

    sdf_pupil = _sd_ellipse_px(dx, yy - p_cy, prx, pry)
    # Soft outer pupil ring halo
    pup_halo = np.exp(-np.maximum(sdf_pupil, 0.0) ** 2 / max((0.12 * r_min) ** 2, 1.0))
    rgb = _lerp_rgb(rgb, (c_pupil * 0.55 + c_mid * 0.45)[None, None, :], pup_halo * 0.28)

    # Pupil body: darker outer rim + subtle luminous inner vertical core (like Nozomi's jewel pupil!)
    pup_cov = _aa_cov(sdf_pupil, aa_px=max(1.4, r_min * 0.032))
    pup_core_sdf = _sd_ellipse_px(dx, yy - p_cy, prx * 0.52, pry * 0.64)
    pup_core_w = _aa_cov(pup_core_sdf, aa_px=max(2.2, r_min * 0.08))
    pup_rim_col = np.clip(c_pupil * 0.82, 0, 255)
    pup_inner_col = np.clip(c_pupil * 1.24 + c_mid * 0.14, 0, 255)
    pup_rgb = _lerp_rgb(pup_rim_col[None, None, :], pup_inner_col[None, None, :], pup_core_w * 0.55)
    rgb = _lerp_rgb(rgb, pup_rgb, pup_cov)

    # 5. Crisp dark limbal ring at outer edge (ZERO white halo guarantee!)
    # Slightly thicker at sides/top (~12.5% radius), slightly trimmer at bottom (~9% radius)
    rim_w = r_min * (0.125 - 0.032 * _smoothstep(0.20, 0.95, ny))
    rim_w = np.maximum(rim_w, 3.0)
    limbal_inner_rgb = c_dark
    limbal_outer_rgb = np.clip(c_dark * 0.78, 0, 255)

    # Smooth transition from interior iris -> dark limbal ring strictly INSIDE outer boundary
    t_limbal = _smoothstep(-rim_w - max(1.2, r_min * 0.035), -rim_w + max(0.8, r_min * 0.018), sdf_outer)
    t_outer_dark = _smoothstep(-rim_w * 0.55, -1.2, sdf_outer)
    limbal_rgb = _lerp_rgb(limbal_inner_rgb[None, None, :], limbal_outer_rgb[None, None, :], t_outer_dark)
    rgb = _lerp_rgb(rgb, limbal_rgb, t_limbal)

    # Everywhere across outer AA fringe (sdf_outer in [-aa, +aa]) and outside, t_limbal == 1.0 -> pure dark limbal RGB!
    alpha = _aa_cov(sdf_outer, aa_px=aa)
    return _finalize_roi_to_canvas(H, W, y0, y1, x0, x1, rgb, alpha, bleed_px=8)


# ---------------------------------------------------------------------------
# 4. Eye Specular Highlight Template
# ---------------------------------------------------------------------------

def generate_highlight_template(
    H: int,
    W: int,
    center: Sequence[float],
    rx: float,
    ry: float,
    style: str = "twin_dot",
) -> np.ndarray:
    """
    Generate crisp zero-halo specular eye highlights for 5-channel jelly eyes.

    Styles:
      - `"twin_dot"` (default): crisp tilted upper-left oval glint + small lower-right jewel dot
      - `"star_crescent"`: crisp 4-pointed diamond star + lower-right crescent moon + starlight pinprick
      - `"soft_orb"`: soft glossy translucent anime specular orbs
    """
    cx, cy = float(center[0]), float(center[1])
    rx = max(float(rx), 6.0)
    ry = max(float(ry), 6.0)
    r_min = min(rx, ry)

    pad = int(math.ceil(max(12.0, r_min * 0.25)))
    x0 = max(0, int(math.floor(cx - rx - pad)))
    x1 = min(W, int(math.ceil(cx + rx + pad)))
    y0 = max(0, int(math.floor(cy - ry - pad)))
    y1 = min(H, int(math.ceil(cy + ry + pad)))
    if x1 <= x0 or y1 <= y0:
        return np.zeros((H, W, 4), dtype=np.uint8)

    rh, rw = y1 - y0, x1 - x0
    cx_l, cy_l = cx - x0, cy - y0
    yy, xx = np.mgrid[0:rh, 0:rw].astype(np.float32)

    st = (style or "twin_dot").lower()
    aa = max(1.3, r_min * 0.032)

    if st == "star_crescent":
        # Upper-left 4-point concave diamond star (exact astroid/superellipse p=0.58)
        sx, sy = cx_l - 0.30 * rx, cy_l - 0.24 * ry
        sr = max(0.24 * r_min, 4.0)
        dx1 = (xx - sx) / sr
        dy1 = (yy - sy) / sr
        # Slight artistic tilt (-8 deg)
        ct, st_a = math.cos(-0.14), math.sin(-0.14)
        rx1 = dx1 * ct - dy1 * st_a
        ry1 = dx1 * st_a + dy1 * ct
        p = 0.56
        f_star = np.power(np.abs(rx1) + 1e-6, p) + np.power(np.abs(ry1) + 1e-6, p) - 1.0
        # Approximate pixel distance via gradient magnitude
        gx = p * np.power(np.abs(rx1) + 1e-4, p - 1.0) / sr
        gy = p * np.power(np.abs(ry1) + 1e-4, p - 1.0) / sr
        sdf_star = f_star / np.maximum(np.sqrt(gx * gx + gy * gy), 1e-4)
        a_star = _aa_cov(sdf_star, aa_px=aa * 1.15) * 0.97

        # Lower-right crescent moon (outer circle minus offset inner circle)
        mx, my = cx_l + 0.27 * rx, cy_l + 0.20 * ry
        mr = max(0.175 * r_min, 3.2)
        d_m_out = np.sqrt((xx - mx) ** 2 + (yy - my) ** 2) - mr
        d_m_in = np.sqrt((xx - (mx - 0.44 * mr)) ** 2 + (yy - (my - 0.34 * mr)) ** 2) - mr * 0.86
        sdf_moon = np.maximum(d_m_out, -d_m_in)
        a_moon = _aa_cov(sdf_moon, aa_px=aa * 1.05) * 0.96

        # Tiny upper-right starlight pinprick
        px2, py2 = cx_l + 0.30 * rx, cy_l - 0.26 * ry
        pr2 = max(0.055 * r_min, 1.5)
        a_pin = _aa_cov(np.sqrt((xx - px2) ** 2 + (yy - py2) ** 2) - pr2, aa_px=aa) * 0.78

        alpha = np.clip(np.maximum.reduce([a_star, a_moon, a_pin]), 0.0, 1.0)
    elif st == "soft_orb":
        # Glossy soft translucent upper-left orb + smaller lower-right orb
        gx1, gy1 = cx_l - 0.30 * rx, cy_l - 0.24 * ry
        ct, st_a = math.cos(-0.28), math.sin(-0.28)
        u1 = (xx - gx1) * ct - (yy - gy1) * st_a
        v1 = (xx - gx1) * st_a + (yy - gy1) * ct
        r1 = np.sqrt((u1 / max(0.22 * rx, 3.0)) ** 2 + (v1 / max(0.17 * ry, 3.0)) ** 2)
        a1 = (1.0 - _smoothstep(0.32, 1.05, r1)) * 0.92

        gx2, gy2 = cx_l + 0.28 * rx, cy_l + 0.24 * ry
        r2 = np.sqrt((xx - gx2) ** 2 + (yy - gy2) ** 2) / max(0.115 * r_min, 2.5)
        a2 = (1.0 - _smoothstep(0.25, 1.05, r2)) * 0.76

        alpha = np.clip(np.maximum(a1, a2), 0.0, 1.0)
    else:  # "twin_dot"
        # Crisp slightly tilted upper-left specular oval
        gx1, gy1 = cx_l - 0.32 * rx, cy_l - 0.26 * ry
        ct, st_a = math.cos(-0.30), math.sin(-0.30)
        u1 = (xx - gx1) * ct - (yy - gy1) * st_a
        v1 = (xx - gx1) * st_a + (yy - gy1) * ct
        sdf1 = _sd_ellipse_px(u1, v1, max(0.185 * rx, 3.0), max(0.135 * ry, 2.5))
        a1 = _aa_cov(sdf1, aa_px=aa * 1.25) * 0.96

        # Crisp smaller lower-right jewel dot
        gx2, gy2 = cx_l + 0.29 * rx, cy_l + 0.25 * ry
        sdf2 = _sd_ellipse_px(xx - gx2, yy - gy2, max(0.092 * r_min, 2.0), max(0.092 * r_min, 2.0))
        a2 = _aa_cov(sdf2, aa_px=aa * 1.2) * 0.86

        alpha = np.clip(np.maximum(a1, a2), 0.0, 1.0)

    # Pure white straight-alpha RGB across the entire highlight ROI (zero dark fringe!)
    rgb = np.full((rh, rw, 3), 255.0, dtype=np.float32)
    return _finalize_roi_to_canvas(H, W, y0, y1, x0, x1, rgb, alpha, bleed_px=8)


# ---------------------------------------------------------------------------
# 5. Open Mouth Template (Zero-Halo Straight-Alpha!)
# ---------------------------------------------------------------------------

def generate_mouth_open_template(
    H: int,
    W: int,
    center: Sequence[float],
    width: float,
    height: float,
    palette: Mapping[str, Any] | None,
    style: str = "cheerful_anime",
) -> np.ndarray:
    """
    Generate a razor-clean, zero-white-halo anime open mouth with:
      - Tapered dark-rose/brown lip outline (100% pure `lip_ink` across outer AA fringe -> ZERO halo!)
      - Rich coral-pink mouth cavity with subtle upper depth shading
      - Crisp soft-white curved upper tooth strip tucked behind upper lip
      - Lighter warm-pink rounded tongue

    Styles:
      - `"cheerful_anime"` (default): classic cheerful anime D/cup open mouth
      - `"cat_open"`: adorable `:3` open mouth with gentle upper-lip center dip
      - `"round_o"`: cute oval surprised / vowel-O mouth
      - `"happy_wide"`: wide ecstatic laughing anime mouth
    """
    cx, cy = float(center[0]), float(center[1])
    mw = max(float(width), 16.0)
    mh = max(float(height), 12.0)

    c_lip = _pal_rgb(palette, "lip_ink")
    c_cav = _pal_rgb(palette, "mouth_cavity")
    c_tong = _pal_rgb(palette, "tongue")
    c_teeth = _pal_rgb(palette, "teeth")

    pad = int(math.ceil(max(18.0, 0.20 * max(mw, mh))))
    x0 = max(0, int(math.floor(cx - 0.55 * mw - pad)))
    x1 = min(W, int(math.ceil(cx + 0.55 * mw + pad)))
    y0 = max(0, int(math.floor(cy - 0.55 * mh - pad)))
    y1 = min(H, int(math.ceil(cy + 0.55 * mh + pad)))
    if x1 <= x0 or y1 <= y0:
        return np.zeros((H, W, 4), dtype=np.uint8)

    rh, rw = y1 - y0, x1 - x0
    cx_l, cy_l = cx - x0, cy - y0

    st = (style or "cheerful_anime").lower()
    if st == "cat_open":
        norm_segs = [
            ((-0.47, -0.24), (-0.36, -0.44), (-0.16, -0.44), (0.00, -0.30)),
            ((0.00, -0.30), (0.16, -0.44), (0.36, -0.44), (0.47, -0.24)),
            ((0.47, -0.24), (0.52, -0.10), (0.44, 0.22), (0.28, 0.40)),
            ((0.28, 0.40), (0.14, 0.51), (-0.14, 0.51), (-0.28, 0.40)),
            ((-0.28, 0.40), (-0.44, 0.22), (-0.52, -0.10), (-0.47, -0.24)),
        ]
        teeth_bot_y = -0.24
        tongue_top_y = -0.09
    elif st == "round_o":
        norm_segs = [
            ((-0.42, -0.04), (-0.42, -0.34), (-0.22, -0.49), (0.00, -0.49)),
            ((0.00, -0.49), (0.22, -0.49), (0.42, -0.34), (0.42, -0.04)),
            ((0.42, -0.04), (0.42, 0.28), (0.24, 0.49), (0.00, 0.49)),
            ((0.00, 0.49), (-0.24, 0.49), (-0.42, 0.28), (-0.42, -0.04)),
        ]
        teeth_bot_y = -0.34
        tongue_top_y = 0.04
    elif st == "happy_wide":
        norm_segs = [
            ((-0.50, -0.30), (-0.32, -0.44), (-0.14, -0.47), (0.00, -0.47)),
            ((0.00, -0.47), (0.14, -0.47), (0.32, -0.44), (0.50, -0.30)),
            ((0.50, -0.30), (0.54, -0.14), (0.48, 0.20), (0.32, 0.39)),
            ((0.32, 0.39), (0.18, 0.51), (-0.18, 0.51), (-0.32, 0.39)),
            ((-0.32, 0.39), (-0.48, 0.20), (-0.54, -0.14), (-0.50, -0.30)),
        ]
        teeth_bot_y = -0.23
        tongue_top_y = -0.10
    else:  # "cheerful_anime"
        norm_segs = [
            ((-0.47, -0.25), (-0.35, -0.44), (-0.18, -0.49), (0.00, -0.49)),
            ((0.00, -0.49), (0.18, -0.49), (0.35, -0.44), (0.47, -0.25)),
            ((0.47, -0.25), (0.52, -0.11), (0.45, 0.19), (0.29, 0.38)),
            ((0.29, 0.38), (0.15, 0.50), (-0.15, 0.50), (-0.29, 0.38)),
            ((-0.29, 0.38), (-0.45, 0.19), (-0.52, -0.11), (-0.47, -0.25)),
        ]
        teeth_bot_y = -0.28
        tongue_top_y = -0.13

    scaled_segs = [
        (
            (cx_l + p0[0] * mw, cy_l + p0[1] * mh),
            (cx_l + p1[0] * mw, cy_l + p1[1] * mh),
            (cx_l + p2[0] * mw, cy_l + p2[1] * mh),
            (cx_l + p3[0] * mw, cy_l + p3[1] * mh),
        )
        for p0, p1, p2, p3 in norm_segs
    ]
    poly = _eval_cubic_bezier_chain(scaled_segs, steps_per_seg=24, closed=True)
    sdf_outer = _closed_poly_sdf_roi(rh, rw, poly, band_px=max(14, int(round(0.14 * max(mw, mh)))))

    yy, xx = np.mgrid[0:rh, 0:rw].astype(np.float32)
    nx = (xx - cx_l) / (0.5 * mw)   # approx [-1, +1]
    ny = (yy - cy_l) / (0.5 * mh)   # approx [-1, +1]

    # 1. Base mouth cavity with subtle upper-corner & under-tooth depth shadow
    cav_deep = np.clip(c_cav * 0.84, 0, 255)
    cav_depth_w = (1.0 - _smoothstep(-0.85, 0.10, ny)) * 0.55 + np.clip((nx * nx - 0.55) / 0.45, 0.0, 1.0) * 0.35
    rgb = _lerp_rgb(c_cav[None, None, :], cav_deep[None, None, :], np.clip(cav_depth_w, 0.0, 0.72))

    # 2. Lower warm-pink tongue dome
    # Smooth upward-arching dome peaking near center-mid
    t_curve_y = tongue_top_y * 2.0 + 0.58 * (nx * nx)
    # Softly indented anime tongue crease optional/minimal: clean smooth dome
    d_tongue = (t_curve_y - ny) * (0.5 * mh)  # negative inside tongue (below curve)
    tong_cov = _aa_cov(d_tongue, aa_px=max(1.8, 0.025 * mh))
    tong_hi = np.clip(c_tong * 1.04 + np.array([4.0, 4.0, 4.0], dtype=np.float32), 0, 255)
    tong_sh = np.clip(c_tong * 0.93, 0, 255)
    tong_grad = _smoothstep(-0.1, 0.85, ny)
    tong_col = _lerp_rgb(tong_hi[None, None, :], tong_sh[None, None, :], tong_grad * 0.45)
    rgb = _lerp_rgb(rgb, tong_col, tong_cov)

    # 3. Crisp curved upper tooth strip (tucked cleanly inside upper lip, narrowing at corners)
    # Bottom edge of upper teeth follows a gentle smile curve (with subtle `:3` dip on cat_open)
    teeth_curve_y = teeth_bot_y * 2.0 - 0.34 * (nx * nx)
    if st == "cat_open":
        teeth_curve_y = teeth_curve_y + 0.16 * np.exp(-((nx / 0.28) ** 2))
    d_teeth_y = (ny - teeth_curve_y) * (0.5 * mh)  # negative above teeth bottom edge
    # Keep teeth cleanly recessed inside horizontal corners so coral corners show naturally
    d_teeth_x = (np.abs(nx) - 0.78) * (0.5 * mw)
    d_teeth = np.maximum(d_teeth_y, d_teeth_x)
    teeth_cov = _aa_cov(d_teeth, aa_px=max(1.4, 0.020 * mh))
    # Subtle soft shadow along very bottom 2px of teeth strip
    teeth_rim_sh = _smoothstep(-0.08 * mh, 0.0, d_teeth_y) * 0.14
    teeth_col = _lerp_rgb(c_teeth[None, None, :], (c_teeth * 0.88 + c_cav * 0.12)[None, None, :], teeth_rim_sh)
    rgb = _lerp_rgb(rgb, teeth_col, teeth_cov)

    # 4. Crisp tapered dark lip outline (100% pure `c_lip` across outer AA fringe -> ZERO white halo!)
    # Delicate modern anime line weight: sleek upper/corners (~3.0% width), fine lower center (~1.9% width)
    is_lower_center = _smoothstep(0.15, 0.92, ny) * (1.0 - _smoothstep(0.15, 0.85, np.abs(nx)))
    is_corner = _smoothstep(0.58, 0.96, np.abs(nx)) * (1.0 - _smoothstep(-0.10, 0.55, ny))
    outline_w = mw * (0.029 - 0.011 * is_lower_center + 0.012 * is_corner)
    outline_w = np.maximum(outline_w, 2.5)

    aa = max(1.20, 0.009 * mw)
    # Inner edge of lip outline transitions strictly inside the mouth (sdf_outer <= -outline_w)
    t_outline = _smoothstep(-outline_w - aa * 0.9, -outline_w + aa * 0.7, sdf_outer)
    # Slightly richer deeper lip ink at the outermost pixel rim & corners
    lip_dark = np.clip(c_lip * 0.84, 0, 255)
    lip_col = _lerp_rgb(c_lip[None, None, :], lip_dark[None, None, :], np.clip(is_corner * 0.65 + _smoothstep(-outline_w * 0.4, 0.0, sdf_outer) * 0.25, 0.0, 1.0))
    rgb = _lerp_rgb(rgb, lip_col, t_outline)

    # Outer silhouette alpha: everywhere sdf_outer >= -1.5, t_outline == 1.0 -> 100% pure dark lip ink!
    alpha = _aa_cov(sdf_outer, aa_px=aa)
    return _finalize_roi_to_canvas(H, W, y0, y1, x0, x1, rgb, alpha, bleed_px=8)


# ---------------------------------------------------------------------------
# 6. Closed Mouth Template (Zero-Halo Tapered Anime Ink Curve!)
# ---------------------------------------------------------------------------

def generate_mouth_closed_template(
    H: int,
    W: int,
    center: Sequence[float],
    width: float,
    palette: Mapping[str, Any] | None,
    style: str = "cat_smile",
) -> np.ndarray:
    """
    Generate a razor-sharp, tapered, zero-white-halo anime closed-mouth curve.
    RGB is 100% pure `lip_ink` throughout the stroke and AA fringe -> ZERO white halo!

    Styles:
      - `"cat_smile"` (default): refined anime `:3` cat-smile curve with upturned tapered tips
      - `"gentle_smile"`: classic smooth anime smile arc with delicate center thinning & fine tips
      - `"neutral"`: serene straight-subtle closed anime lip line
    """
    cx, cy = float(center[0]), float(center[1])
    mw = max(float(width), 16.0)

    c_lip = _pal_rgb(palette, "lip_ink")

    pad = int(math.ceil(max(18.0, 0.26 * mw)))
    x0 = max(0, int(math.floor(cx - 0.56 * mw - pad)))
    x1 = min(W, int(math.ceil(cx + 0.56 * mw + pad)))
    y0 = max(0, int(math.floor(cy - 0.28 * mw - pad)))
    y1 = min(H, int(math.ceil(cy + 0.28 * mw + pad)))
    if x1 <= x0 or y1 <= y0:
        return np.zeros((H, W, 4), dtype=np.uint8)

    rh, rw = y1 - y0, x1 - x0
    cx_l, cy_l = cx - x0, cy - y0

    st = (style or "cat_smile").lower()
    if st == "gentle_smile":
        norm_segs = [
            ((-0.50, -0.090), (-0.32, 0.035), (-0.14, 0.075), (0.00, 0.078)),
            ((0.00, 0.078), (0.14, 0.075), (0.32, 0.035), (0.50, -0.090)),
        ]
        base_hw = max(1.5, 0.017 * mw)
    elif st == "neutral":
        norm_segs = [
            ((-0.46, -0.018), (-0.28, 0.014), (-0.12, 0.022), (0.00, 0.022)),
            ((0.00, 0.022), (0.12, 0.022), (0.28, 0.014), (0.46, -0.018)),
        ]
        base_hw = max(1.4, 0.016 * mw)
    else:  # "cat_smile"
        norm_segs = [
            ((-0.50, -0.088), (-0.38, 0.055), (-0.16, 0.090), (0.00, -0.018)),
            ((0.00, -0.018), (0.16, 0.090), (0.38, 0.055), (0.50, -0.088)),
        ]
        base_hw = max(1.5, 0.018 * mw)

    scaled_segs = [
        (
            (cx_l + p0[0] * mw, cy_l + p0[1] * mw),
            (cx_l + p1[0] * mw, cy_l + p1[1] * mw),
            (cx_l + p2[0] * mw, cy_l + p2[1] * mw),
            (cx_l + p3[0] * mw, cy_l + p3[1] * mw),
        )
        for p0, p1, p2, p3 in norm_segs
    ]
    poly = _eval_cubic_bezier_chain(scaled_segs, steps_per_seg=48, closed=False)

    yy, xx = np.mgrid[0:rh, 0:rw].astype(np.float32)
    dist_flat, t_flat = _polyline_min_dist_and_t(xx.ravel(), yy.ravel(), poly, closed=False)
    dist = dist_flat.reshape(rh, rw)
    t = t_flat.reshape(rh, rw)

    # Smooth anime ink-pen pressure profile: crisp needle tips + gentle center elegance
    end_taper = np.power(np.maximum(np.sin(np.clip(t, 0.0, 1.0) * math.pi), 0.0), 0.62)
    if st == "gentle_smile":
        # Classic Blue Archive delicate center lightness (stays continuous & crisp!)
        center_dip = 1.0 - 0.36 * np.exp(-((t - 0.5) / 0.14) ** 2)
    elif st == "cat_smile":
        # Subtle delicate lightness right at the `:3` center peak
        center_dip = 1.0 - 0.24 * np.exp(-((t - 0.5) / 0.09) ** 2)
    else:
        center_dip = 1.0 - 0.15 * np.exp(-((t - 0.5) / 0.18) ** 2)

    hw = base_hw * end_taper * center_dip
    sdf = dist - hw
    aa = max(1.25, 0.009 * mw)
    alpha = _aa_cov(sdf, aa_px=aa)

    # Pure lip_ink with subtle deeper core (ZERO pale/white contamination!)
    core_w = _aa_cov(dist - hw * 0.55, aa_px=max(1.2, base_hw * 0.6))
    lip_core = np.clip(c_lip * 0.78, 0, 255)
    rgb = _lerp_rgb(c_lip[None, None, :], lip_core[None, None, :], core_w * 0.65)
    return _finalize_roi_to_canvas(H, W, y0, y1, x0, x1, rgb, alpha, bleed_px=8)


# ---------------------------------------------------------------------------
# 7. Crisp Anime Nose Template (Zero Blurry Grey Cloud!)
# ---------------------------------------------------------------------------

def generate_nose_template(
    H: int,
    W: int,
    center: Sequence[float],
    palette: Mapping[str, Any] | None,
    s: float = 3.556,
    style: str = "anime_tick",
    *,
    highlight: bool = True,
) -> np.ndarray:
    """
    Generate a crisp, delicate anime nose (zero blurry grey cloud, zero white halo).

    Styles:
      - `"anime_tick"` (default): crisp petite curved anime nose tick + optional subtle highlight dot
      - `"dot"`: minimalist cute anime teardrop nose dot
      - `"shadow_wedge"`: clean cel-shaded tiny nose shadow wedge with crisp edge tick
    """
    cx, cy = float(center[0]), float(center[1])
    s = max(float(s), 0.5)

    c_chin = _pal_rgb(palette, "chin_outline")
    c_lip = _pal_rgb(palette, "lip_ink")
    c_blush = _pal_rgb(palette, "blush")
    c_skin = _pal_rgb(palette, "skin")

    # Warm soft anime nose ink (rich warm-brown, softer than pure black lash ink)
    c_nose_ink = np.clip(c_chin * 0.42 + c_lip * 0.42 + c_blush * 0.16, 0, 255)
    c_nose_shadow = np.clip(c_blush * 0.65 + c_skin * 0.25 + c_lip * 0.10, 0, 255)
    c_hl = np.clip(c_skin * 0.25 + np.array([255.0, 253.0, 252.0], dtype=np.float32) * 0.75, 0, 255)

    pad = int(math.ceil(max(16.0, 9.5 * s)))
    x0 = max(0, int(math.floor(cx - pad)))
    x1 = min(W, int(math.ceil(cx + pad)))
    y0 = max(0, int(math.floor(cy - pad)))
    y1 = min(H, int(math.ceil(cy + pad)))
    if x1 <= x0 or y1 <= y0:
        return np.zeros((H, W, 4), dtype=np.uint8)

    rh, rw = y1 - y0, x1 - x0
    cx_l, cy_l = cx - x0, cy - y0
    yy, xx = np.mgrid[0:rh, 0:rw].astype(np.float32)

    st = (style or "anime_tick").lower()
    aa = max(1.15, 0.35 * s)

    if st == "dot":
        # Cute crisp petite teardrop dot
        dx = xx - cx_l
        dy = yy - cy_l
        # Slightly fuller near bottom, gently tapered at top
        rx_d = 1.05 * s * (0.85 + 0.20 * _smoothstep(-1.5 * s, 1.5 * s, dy))
        ry_d = 1.75 * s
        sdf = _sd_ellipse_px(dx, dy, 1.10 * s, ry_d) + (rx_d - 1.10 * s) * 0.2
        alpha = _aa_cov(sdf, aa_px=aa) * 0.90
        rgb = np.broadcast_to(c_nose_ink[None, None, :], (rh, rw, 3)).copy()
        return _finalize_roi_to_canvas(H, W, y0, y1, x0, x1, rgb, alpha, bleed_px=8)

    if st == "shadow_wedge":
        # Clean cel-shaded tiny triangular shadow wedge on viewer-left + crisp right ink tick
        pts = [
            (
                (cx_l + 0.3 * s, cy_l - 3.2 * s),
                (cx_l - 0.6 * s, cy_l - 1.2 * s),
                (cx_l - 2.3 * s, cy_l + 1.0 * s),
                (cx_l - 1.5 * s, cy_l + 2.4 * s),
            ),
            (
                (cx_l - 1.5 * s, cy_l + 2.4 * s),
                (cx_l - 0.7 * s, cy_l + 3.2 * s),
                (cx_l + 0.3 * s, cy_l + 2.8 * s),
                (cx_l + 0.6 * s, cy_l + 1.8 * s),
            ),
            (
                (cx_l + 0.6 * s, cy_l + 1.8 * s),
                (cx_l + 0.8 * s, cy_l + 0.2 * s),
                (cx_l + 0.6 * s, cy_l - 1.8 * s),
                (cx_l + 0.3 * s, cy_l - 3.2 * s),
            ),
        ]
        poly = _eval_cubic_bezier_chain(pts, steps_per_seg=18, closed=True)
        sdf_w = _closed_poly_sdf_roi(rh, rw, poly, band_px=max(8, int(round(3.5 * s))))
        a_wedge = _aa_cov(sdf_w, aa_px=aa * 1.15) * 0.78

        # Delicate crisp shadow tick along lower-right edge
        tick_seg = [
            (
                (cx_l + 0.35 * s, cy_l - 1.8 * s),
                (cx_l + 0.55 * s, cy_l + 0.0 * s),
                (cx_l + 0.45 * s, cy_l + 1.6 * s),
                (cx_l - 0.20 * s, cy_l + 2.6 * s),
            )
        ]
        t_poly = _eval_cubic_bezier_chain(tick_seg, steps_per_seg=24, closed=False)
        d_t, u_t = _polyline_min_dist_and_t(xx.ravel(), yy.ravel(), t_poly, closed=False)
        d_t = d_t.reshape(rh, rw)
        u_t = u_t.reshape(rh, rw)
        hw_t = 0.62 * s * np.power(np.maximum(np.sin(np.clip(u_t, 0.0, 1.0) * math.pi), 0.0), 0.65)
        a_tick = _aa_cov(d_t - hw_t, aa_px=aa) * 0.90

        # Straight-alpha Porter-Duff over: tick over wedge
        out_a = a_tick + a_wedge * (1.0 - a_tick)
        # Everywhere outside wedge, assign nearest pure color (never black/white!)
        w_tick = np.where(out_a > 1e-4, a_tick / np.maximum(out_a, 1e-4), (a_tick >= a_wedge).astype(np.float32))
        rgb = _lerp_rgb(c_nose_shadow[None, None, :], c_nose_ink[None, None, :], w_tick)
        return _finalize_roi_to_canvas(H, W, y0, y1, x0, x1, rgb, out_a, bleed_px=8)

    # Default: "anime_tick" — crisp petite curved vertical tick + optional tiny specular bridge dot
    tick_seg = [
        (
            (cx_l + 0.35 * s, cy_l - 2.9 * s),
            (cx_l - 0.25 * s, cy_l - 0.9 * s),
            (cx_l - 0.35 * s, cy_l + 1.1 * s),
            (cx_l + 0.30 * s, cy_l + 2.9 * s),
        )
    ]
    poly = _eval_cubic_bezier_chain(tick_seg, steps_per_seg=28, closed=False)
    dist_f, t_f = _polyline_min_dist_and_t(xx.ravel(), yy.ravel(), poly, closed=False)
    dist = dist_f.reshape(rh, rw)
    t = t_f.reshape(rh, rw)

    # Tapered anime ink tick: sleek refined pen stroke, fine tips at both ends
    taper = np.power(np.maximum(np.sin(np.clip(t, 0.0, 1.0) * math.pi), 0.0), 0.68) * (0.78 + 0.34 * _smoothstep(0.18, 0.72, t))
    hw = 0.50 * s * taper
    a_tick = _aa_cov(dist - hw, aa_px=aa) * 0.90

    if highlight:
        # Optional subtle crisp highlight dot beside upper-left of nose tick
        hx = cx_l - 1.25 * s
        hy = cy_l - 1.05 * s
        sdf_hl = _sd_ellipse_px(xx - hx, yy - hy, 0.50 * s, 0.95 * s)
        a_hl = _aa_cov(sdf_hl, aa_px=aa * 1.15) * 0.48
        out_a = np.clip(a_tick + a_hl * (1.0 - a_tick), 0.0, 1.0)
        # Strict straight-alpha RGB partitioning (tick region = nose_ink, highlight region = c_hl)
        is_hl = (a_hl > a_tick) & (a_hl > 0.01)
        w_hl = np.where(out_a > 1e-4, (a_hl * (1.0 - a_tick)) / np.maximum(out_a, 1e-4), is_hl.astype(np.float32))
        rgb = _lerp_rgb(c_nose_ink[None, None, :], c_hl[None, None, :], w_hl)
    else:
        out_a = a_tick
        rgb = np.broadcast_to(c_nose_ink[None, None, :], (rh, rw, 3)).copy()

    return _finalize_roi_to_canvas(H, W, y0, y1, x0, x1, rgb, out_a, bleed_px=8)


# ---------------------------------------------------------------------------
# 8. Face Base Template (Smooth Anime Head/Jaw + Blush + Zero-Halo Outline!)
# ---------------------------------------------------------------------------

def generate_face_base_template(
    H: int,
    W: int,
    head_cx: float,
    top_y: float,
    chin_y: float,
    half_w: float,
    palette: Mapping[str, Any] | None,
    s: float = 3.556,
) -> np.ndarray:
    """
    Generate a clean, smooth anime head/jaw `face_base` silhouette with bright lit skin,
    soft airbrushed bilateral cheek blush, and a crisp dark-brown jawline outline with
    ZERO exterior white/pale-skin halo!
    """
    cx = float(head_cx)
    ty = float(top_y)
    cy_chin = float(chin_y)
    hw = max(float(half_w), 24.0)
    fh = max(cy_chin - ty, 32.0)
    s = max(float(s), 0.5)

    c_skin = _pal_rgb(palette, "skin")
    c_blush = _pal_rgb(palette, "blush")
    c_outline = _pal_rgb(palette, "chin_outline")

    pad = int(math.ceil(max(24.0, 10.0 * s)))
    x0 = max(0, int(math.floor(cx - hw * 1.06 - pad)))
    x1 = min(W, int(math.ceil(cx + hw * 1.06 + pad)))
    y0 = max(0, int(math.floor(ty - pad)))
    y1 = min(H, int(math.ceil(cy_chin + pad)))
    if x1 <= x0 or y1 <= y0:
        return np.zeros((H, W, 4), dtype=np.uint8)

    rh, rw = y1 - y0, x1 - x0
    cx_l = cx - x0
    ty_l = ty - y0

    # C1-smooth anime head silhouette (rounded cranium -> soft cheeks -> graceful cute V-chin)
    right_half = [
        ((0.00, 0.000), (0.56, 0.000), (1.03, 0.195), (1.00, 0.470)),
        ((1.00, 0.470), (0.985, 0.640), (0.880, 0.775), (0.685, 0.858)),
        ((0.685, 0.858), (0.445, 0.955), (0.092, 1.000), (0.00, 1.000)),
    ]
    # Exact mirror for left half (from chin back up to top apex)
    left_half = [
        (
            (-p3[0], p3[1]),
            (-p2[0], p2[1]),
            (-p1[0], p1[1]),
            (-p0[0], p0[1]),
        )
        for (p0, p1, p2, p3) in reversed(right_half)
    ]
    norm_segs = right_half + left_half
    scaled_segs = [
        (
            (cx_l + p0[0] * hw, ty_l + p0[1] * fh),
            (cx_l + p1[0] * hw, ty_l + p1[1] * fh),
            (cx_l + p2[0] * hw, ty_l + p2[1] * fh),
            (cx_l + p3[0] * hw, ty_l + p3[1] * fh),
        )
        for p0, p1, p2, p3 in norm_segs
    ]
    poly = _eval_cubic_bezier_chain(scaled_segs, steps_per_seg=32, closed=True)
    band = max(16, int(round(5.5 * s)))
    sdf_outer = _closed_poly_sdf_roi(rh, rw, poly, band_px=band)

    yy, xx = np.mgrid[0:rh, 0:rw].astype(np.float32)
    nx = (xx - cx_l) / hw        # [-1, +1]
    ny = (yy - ty_l) / fh        # [0, 1]

    # 1. Luminous base skin with ultra-subtle soft dimensional cheek/edge warmth
    warm_edge = np.clip(c_skin * 0.96 + c_blush * 0.04, 0, 255)
    # Soft warm lift near upper cranium rim (very gentle, never looks muddy!)
    rim_warm = np.clip((nx * nx - 0.65) / 0.35, 0.0, 1.0) * 0.25 + (1.0 - _smoothstep(0.0, 0.24, ny)) * 0.22
    rgb = _lerp_rgb(c_skin[None, None, :], warm_edge[None, None, :], np.clip(rim_warm, 0.0, 0.35))

    # 2. Soft airbrushed bilateral cheek blush (never harsh!)
    blush_cx_off = 0.54 * hw
    blush_cy = ty_l + 0.675 * fh
    blush_rx = 0.27 * hw
    blush_ry = 0.095 * fh
    d_bl = ((xx - (cx_l - blush_cx_off)) / blush_rx) ** 2 + ((yy - blush_cy) / blush_ry) ** 2
    d_br = ((xx - (cx_l + blush_cx_off)) / blush_rx) ** 2 + ((yy - blush_cy) / blush_ry) ** 2
    blush_w = (np.exp(-1.50 * d_bl) + np.exp(-1.50 * d_br)) * 0.78
    rgb = _lerp_rgb(rgb, c_blush[None, None, :], np.clip(blush_w, 0.0, 0.80))

    # 3. Crisp dark-brown jawline & head outline (100% pure `c_outline` on outer AA -> ZERO white halo!)
    # Full crisp anime line weight on cheeks/jawline (ny >= 0.45), sleek lighter line behind hair on cranium
    jaw_zone = _smoothstep(0.36, 0.56, ny)
    chin_tip_slim = 1.0 - 0.16 * _smoothstep(0.92, 1.00, ny) * (1.0 - _smoothstep(0.0, 0.28, np.abs(nx)))
    outline_w = s * (1.15 + 0.85 * jaw_zone) * chin_tip_slim
    outline_w = np.maximum(outline_w, 2.4)

    aa = max(1.25, 0.36 * s)
    # Soften upper cranium outline slightly toward warm brown while keeping lower jawline rich & crisp
    cranium_out_col = np.clip(c_outline * 0.72 + c_skin * 0.28, 0, 255)
    perim_col = _lerp_rgb(cranium_out_col[None, None, :], c_outline[None, None, :], jaw_zone)

    # Inner transition strictly inside boundary so ALL pixels at sdf_outer >= -1.2 carry 100% outline RGB!
    t_outline = _smoothstep(-outline_w - aa * 0.85, -outline_w + aa * 0.75, sdf_outer)
    rgb = _lerp_rgb(rgb, perim_col, t_outline)

    alpha = _aa_cov(sdf_outer, aa_px=aa)
    return _finalize_roi_to_canvas(H, W, y0, y1, x0, x1, rgb, alpha, bleed_px=8)


# ---------------------------------------------------------------------------
# Self-Test & Visual Showcase CLI
# ---------------------------------------------------------------------------

def _alpha_over(bg_rgb: np.ndarray, fg_rgba: np.ndarray) -> np.ndarray:
    """Composite straight-alpha `fg_rgba` (uint8) over `bg_rgb` (uint8)."""
    a = fg_rgba[:, :, 3:4].astype(np.float32) / 255.0
    out = fg_rgba[:, :, :3].astype(np.float32) * a + bg_rgb.astype(np.float32) * (1.0 - a)
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)


def _make_checker(h: int, w: int, tile: int = 16, dark: bool = True) -> np.ndarray:
    yy, xx = np.mgrid[0:h, 0:w]
    g = ((yy // tile) + (xx // tile)) % 2
    bg = np.zeros((h, w, 3), dtype=np.uint8)
    if dark:
        bg[g == 0] = (38, 42, 52)
        bg[g == 1] = (52, 57, 70)
    else:
        bg[g == 0] = (232, 235, 242)
        bg[g == 1] = (248, 250, 255)
    return bg


def _verify_zero_halo(name: str, rgba: np.ndarray, max_edge_lum: float | None = None) -> str:
    """Quantitative audit of straight-alpha AA fringe luminance & edge-bleed integrity."""
    a = rgba[:, :, 3]
    fg = a > 180
    assert rgba.ndim == 3 and rgba.shape[2] == 4 and rgba.dtype == np.uint8, f"{name}: bad format"
    assert np.any(fg), f"{name}: empty output"
    fringe = (a >= 12) & (a <= 190)
    f_lum_max = float(np.percentile(_lum(rgba[fringe, :3].astype(np.float32)), 95)) if np.any(fringe) else 0.0
    if max_edge_lum is not None:
        assert f_lum_max <= max_edge_lum, (
            f"{name}: white/pale halo detected! p95 fringe lum={f_lum_max:.1f} > {max_edge_lum}"
        )
    # Check 1-px transparent bleed collar is non-zero (properly edge-bled!)
    dil = cv2.dilate((a > 128).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    collar = dil & (a == 0)
    collar_ok = True
    if np.any(collar):
        collar_max = int(rgba[collar, :3].max())
        collar_ok = collar_max > 0
    return f"{name:28s} fg_px={int(fg.sum()):7d}  fringe_p95_lum={f_lum_max:5.1f}  bleed_ok={collar_ok}"


def run_nozomi_showcase(project_dir: str, out_png: str) -> dict[str, tuple[int, int, int]]:
    """
    Self-test: sample Nozomi's palette, render every 4K template & style variant, run numeric
    zero-halo audits, and save a dark-checkerboard + assembled-face showcase PNG.
    """
    import json
    import time
    from PIL import Image, ImageDraw

    proj = Path(project_dir)
    layers_dir = proj / "layers"
    with open(layers_dir / "landmarks.json", "r", encoding="utf-8") as f:
        lm = json.load(f)

    W, H = lm["canvas_size"]
    s = float(lm.get("resolution_scale", W / 864.0))

    # Load existing Nozomi layers for palette sampling & before/after visual comparison
    master_p = proj / "standardized" / "master_no_halo_4k.png"
    master_rgba = np.array(Image.open(master_p).convert("RGBA")) if master_p.exists() else None
    face_rgba = np.array(Image.open(layers_dir / "face_base.png").convert("RGBA"))
    iris_rgba = np.array(Image.open(layers_dir / "eye_l_iris.png").convert("RGBA"))
    sclera_rgba = np.array(Image.open(layers_dir / "eye_l_sclera.png").convert("RGBA"))
    lash_rgba = np.array(Image.open(layers_dir / "eye_l_lash_upper.png").convert("RGBA"))
    mo_raw_rgba = np.array(Image.open(layers_dir / "mouth_open.png").convert("RGBA"))
    mc_raw_rgba = np.array(Image.open(layers_dir / "mouth_closed.png").convert("RGBA"))
    nose_raw_rgba = np.array(Image.open(layers_dir / "nose.png").convert("RGBA"))

    t0 = time.perf_counter()
    pal = sample_character_palette(
        master_rgba, face_rgba, iris_rgba, lash_rgba, mo_raw_rgba, sclera_rgba=sclera_rgba
    )
    print(f"Sampled Nozomi palette in {(time.perf_counter() - t0) * 1000:.1f} ms:")
    for k, v in pal.items():
        print(f"  {k:15s}: {v}")

    # Extract 4K landmark geometry
    el = lm["eyes"]["l"]
    er = lm["eyes"]["r"]
    head = lm["head"]
    head_cx = float(head["center"][0])
    top_y = float(head["top_y"])
    chin_y = float(head["chin_y"])
    half_w = float(head["half_w"])
    ic_l = el["iris_center"]
    ic_r = er["iris_center"]
    ir_r = float(el["iris_radius"])
    sc_l = el["sclera_center"]
    sc_r = er["sclera_center"]
    sc_hw = float(el["sclera_half_w"])
    sc_hh = float(el["sclera_half_h"])
    nose_c = lm["nose"]
    mc_c = lm["mouth_closed_center"]
    mo_c = lm["mouth_open_center"]
    mo_w, mo_h = lm["mouth_open_size"]

    # Generate all 4K templates + style variants
    t1 = time.perf_counter()
    gen_face = generate_face_base_template(H, W, head_cx, top_y, chin_y, half_w, pal, s=s)
    gen_scl_smug = generate_sclera_template(H, W, sc_l, sc_hw, sc_hh, style="anime_smug", shadow_rgb=pal["sclera_shadow"], s=s)
    gen_scl_smug_r = generate_sclera_template(H, W, sc_r, sc_hw, sc_hh, style="anime_smug", shadow_rgb=pal["sclera_shadow"], s=s)
    gen_scl_almond = generate_sclera_template(H, W, sc_l, sc_hw, sc_hh * 1.12, style="almond", shadow_rgb=pal["sclera_shadow"], s=s)
    gen_scl_round = generate_sclera_template(H, W, sc_l, sc_hw * 0.92, sc_hh * 1.35, style="round", shadow_rgb=pal["sclera_shadow"], s=s)

    gen_iris_jewel = generate_round_iris_template(H, W, ic_l, ir_r * 1.06, ir_r * 1.12, pal, style="jewel_anime")
    gen_iris_jewel_r = generate_round_iris_template(H, W, ic_r, ir_r * 1.06, ir_r * 1.12, pal, style="jewel_anime")
    gen_iris_cat = generate_round_iris_template(H, W, ic_l, ir_r * 1.06, ir_r * 1.12, pal, style="cat_slit")
    gen_iris_soft = generate_round_iris_template(H, W, ic_l, ir_r * 1.06, ir_r * 1.12, pal, style="soft_round")

    gen_hl_twin = generate_highlight_template(H, W, ic_l, ir_r * 1.06, ir_r * 1.12, style="twin_dot")
    gen_hl_twin_r = generate_highlight_template(H, W, ic_r, ir_r * 1.06, ir_r * 1.12, style="twin_dot")
    gen_hl_star = generate_highlight_template(H, W, ic_l, ir_r * 1.06, ir_r * 1.12, style="star_crescent")
    gen_hl_orb = generate_highlight_template(H, W, ic_l, ir_r * 1.06, ir_r * 1.12, style="soft_orb")

    gen_mo_cheer = generate_mouth_open_template(H, W, mo_c, mo_w, mo_h, pal, style="cheerful_anime")
    gen_mo_cat = generate_mouth_open_template(H, W, mo_c, mo_w, mo_h, pal, style="cat_open")
    gen_mo_o = generate_mouth_open_template(H, W, mo_c, mo_w * 0.85, mo_h * 0.95, pal, style="round_o")

    gen_mc_cat = generate_mouth_closed_template(H, W, mc_c, mo_w * 1.02, pal, style="cat_smile")
    gen_mc_gentle = generate_mouth_closed_template(H, W, mc_c, mo_w * 1.02, pal, style="gentle_smile")
    gen_mc_neutral = generate_mouth_closed_template(H, W, mc_c, mo_w * 0.90, pal, style="neutral")

    gen_nose_tick = generate_nose_template(H, W, nose_c, pal, s=s, style="anime_tick")
    gen_nose_tick_nohl = generate_nose_template(H, W, nose_c, pal, s=s, style="anime_tick", highlight=False)
    gen_nose_dot = generate_nose_template(H, W, nose_c, pal, s=s, style="dot")
    gen_nose_wedge = generate_nose_template(H, W, nose_c, pal, s=s, style="shadow_wedge")
    print(f"Generated 23 full 4K (3072x4096) templates in {(time.perf_counter() - t1) * 1000:.1f} ms")

    # Quantitative zero-halo checks on dark-outlined parts
    print("Quantitative Zero-Halo & Straight-Alpha Audit:")
    checks = [
        ("face_base (chin)", gen_face[int(chin_y - 180) : int(chin_y + 20), int(head_cx - 260) : int(head_cx + 260)], 110.0),
        ("sclera (anime_smug)", gen_scl_smug, None),
        ("iris (jewel_anime)", gen_iris_jewel, 120.0),
        ("iris (cat_slit)", gen_iris_cat, 120.0),
        ("highlight (twin_dot)", gen_hl_twin, None),
        ("highlight (star_crescent)", gen_hl_star, None),
        ("mouth_open (cheerful)", gen_mo_cheer, 130.0),
        ("mouth_open (cat_open)", gen_mo_cat, 130.0),
        ("mouth_closed (cat_smile)", gen_mc_cat, 130.0),
        ("mouth_closed (gentle)", gen_mc_gentle, 130.0),
        ("nose (tick, no_hl)", gen_nose_tick_nohl, 160.0),
        ("nose (tick + hl)", gen_nose_tick, None),
        ("nose (dot)", gen_nose_dot, 160.0),
    ]
    for label, arr, lum_cap in checks:
        print(" ", _verify_zero_halo(label, arr, max_edge_lum=lum_cap))

    # Helper to composite iris + highlight for preview cells
    def _eye_combo(iris_arr, hl_arr):
        ys, xs = np.where(iris_arr[:, :, 3] > 3)
        y0_, y1_, x0_, x1_ = max(0, ys.min() - 6), ys.max() + 7, max(0, xs.min() - 6), xs.max() + 7
        ir_c = iris_arr[y0_:y1_, x0_:x1_]
        hl_c = hl_arr[y0_:y1_, x0_:x1_]
        # Straight alpha over on RGBA
        ai = ir_c[:, :, 3:4].astype(np.float32) / 255.0
        ah = hl_c[:, :, 3:4].astype(np.float32) / 255.0
        ao = ah + ai * (1.0 - ah)
        rgb_o = (hl_c[:, :, :3].astype(np.float32) * ah + ir_c[:, :, :3].astype(np.float32) * ai * (1.0 - ah)) / np.maximum(ao, 1e-4)
        out = np.dstack([np.clip(rgb_o, 0, 255).astype(np.uint8), np.clip(ao * 255.0, 0, 255).astype(np.uint8)])
        return out

    # Build 2 full-face assembled previews (Closed cat_smile & Open cheerful_anime)
    fx0 = max(0, int(head_cx - half_w * 1.18))
    fx1 = min(W, int(head_cx + half_w * 1.18))
    fy0 = max(0, int(top_y - 40))
    fy1 = min(H, int(chin_y + 45))

    def _assemble_face(mouth_layer, hl_l, hl_r):
        sub_h, sub_w = fy1 - fy0, fx1 - fx0
        bg = _make_checker(sub_h, sub_w, tile=24, dark=True)
        bg = _alpha_over(bg, gen_face[fy0:fy1, fx0:fx1])
        # Sclera -> Clipped Iris & Highlight
        for scl_a, ir_a, hl_a in (
            (gen_scl_smug, gen_iris_jewel, hl_l),
            (gen_scl_smug_r, gen_iris_jewel_r, hl_r),
        ):
            sc_s = scl_a[fy0:fy1, fx0:fx1]
            bg = _alpha_over(bg, sc_s)
            clip_m = sc_s[:, :, 3].astype(np.float32) / 255.0
            ir_s = ir_a[fy0:fy1, fx0:fx1].copy()
            ir_s[:, :, 3] = np.clip(ir_s[:, :, 3].astype(np.float32) * clip_m, 0, 255).astype(np.uint8)
            bg = _alpha_over(bg, ir_s)
            hl_s = hl_a[fy0:fy1, fx0:fx1].copy()
            hl_s[:, :, 3] = np.clip(hl_s[:, :, 3].astype(np.float32) * clip_m, 0, 255).astype(np.uint8)
            bg = _alpha_over(bg, hl_s)
        bg = _alpha_over(bg, gen_nose_tick[fy0:fy1, fx0:fx1])
        bg = _alpha_over(bg, mouth_layer[fy0:fy1, fx0:fx1])
        return bg

    asm_closed = _assemble_face(gen_mc_cat, gen_hl_twin, gen_hl_twin_r)
    asm_open = _assemble_face(gen_mo_cheer, gen_hl_star, generate_highlight_template(H, W, ic_r, ir_r * 1.06, ir_r * 1.12, style="star_crescent"))

    # Chin close-up crop on dark checker to inspect zero white fringe at 1:1 4K
    chin_crop = gen_face[int(chin_y - 120) : int(chin_y + 24), int(head_cx - 160) : int(head_cx + 160)]

    # Render showcase grid (6 cols x 4 rows = 24 cells)
    items: list[tuple[str, np.ndarray, bool]] = [
        ("face_base (4K template)", gen_face, True),
        ("face_base chin 1:1 (dark)", chin_crop, True),
        ("sclera: anime_smug", gen_scl_smug, True),
        ("sclera: almond", gen_scl_almond, True),
        ("sclera: round", gen_scl_round, True),
        ("RAW Nozomi iris (boxy)", iris_rgba, True),
        ("iris: jewel_anime", gen_iris_jewel, True),
        ("iris: cat_slit", gen_iris_cat, True),
        ("iris: soft_round", gen_iris_soft, True),
        ("hl: twin_dot + iris", _eye_combo(gen_iris_jewel, gen_hl_twin), True),
        ("hl: star_crescent + iris", _eye_combo(gen_iris_jewel, gen_hl_star), True),
        ("hl: soft_orb + iris", _eye_combo(gen_iris_jewel, gen_hl_orb), True),
        ("RAW Nozomi mouth_open", mo_raw_rgba, True),
        ("mouth_open: cheerful", gen_mo_cheer, True),
        ("mouth_open: cat_open", gen_mo_cat, True),
        ("mouth_open: round_o", gen_mo_o, True),
        ("mouth_open (light bg)", gen_mo_cheer, False),
        ("RAW Nozomi mouth_closed", mc_raw_rgba, True),
        ("mouth_closed: cat_smile", gen_mc_cat, True),
        ("mouth_closed: gentle", gen_mc_gentle, True),
        ("mouth_closed: neutral", gen_mc_neutral, True),
        ("RAW Nozomi nose (blurry)", nose_raw_rgba, True),
        ("nose: anime_tick", gen_nose_tick, True),
        ("nose: shadow_wedge", gen_nose_wedge, True),
    ]

    cols = 6
    rows = 4
    cell = 270
    header_h = 54
    bottom_h = 390
    sheet_w = cols * cell
    sheet_h = header_h + rows * cell + bottom_h
    sheet = Image.new("RGB", (sheet_w, sheet_h), (24, 27, 34))
    draw = ImageDraw.Draw(sheet)

    # Top title + sampled palette swatches bar
    draw.text((16, 16), "Live2dMaker Default 4K Part Templates (Nozomi Palette - Zero-Halo Audit)", fill=(238, 242, 248))
    sx = 560
    for k, rgb_t in pal.items():
        draw.rectangle([sx, 10, sx + 74, 30], fill=rgb_t, outline=(120, 128, 144))
        draw.text((sx + 2, 33), k[:9], fill=(195, 204, 218))
        sx += 80

    for idx, (label, arr, dark_bg) in enumerate(items):
        r, c = idx // cols, idx % cols
        ox, oy = c * cell, header_h + r * cell
        ch_bg = _make_checker(cell - 26, cell, tile=14, dark=dark_bg)
        sheet.paste(Image.fromarray(ch_bg), (ox, oy))

        ys, xs = np.where(arr[:, :, 3] > 3)
        if len(xs) > 0:
            crop = arr[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
            # Composite at full resolution onto matching checkerboard before downscaling
            # (or Pillow LANCZOS RGBA) so visual inspection faithfully reflects zero halo!
            ch_full = _make_checker(crop.shape[0] + 16, crop.shape[1] + 16, tile=max(6, crop.shape[1] // 14), dark=dark_bg)
            canvas_c = np.zeros((crop.shape[0] + 16, crop.shape[1] + 16, 4), dtype=np.uint8)
            canvas_c[8 : 8 + crop.shape[0], 8 : 8 + crop.shape[1]] = crop
            comp_c = Image.fromarray(_alpha_over(ch_full, canvas_c))
            pw, ph = comp_c.size
            sc_c = min((cell - 16) / max(pw, 1), (cell - 40) / max(ph, 1))
            nw, nh = max(1, int(round(pw * sc_c))), max(1, int(round(ph * sc_c)))
            part_res = comp_c.resize((nw, nh), Image.Resampling.LANCZOS)
            sheet.paste(part_res, (ox + (cell - nw) // 2, oy + (cell - 26 - nh) // 2))

        draw.rectangle([ox, oy + cell - 26, ox + cell, oy + cell], fill=(20, 23, 30))
        tag_col = (255, 165, 120) if label.startswith("RAW") else (225, 236, 248)
        draw.text((ox + 8, oy + cell - 20), label, fill=tag_col)

    # Bottom banner: Assembled 4K Template Faces (Closed Smile & Open Cheerful + Star-Crescent Highlights)
    by = header_h + rows * cell + 12
    for b_idx, (b_label, img_rgb) in enumerate([
        ("Assembled 4K Templates: cat_smile + twin_dot + anime_tick", asm_closed),
        ("Assembled 4K Templates: mouth_open + star_crescent + anime_tick", asm_open),
    ]):
        im_b = Image.fromarray(img_rgb)
        sc_b = (bottom_h - 46) / max(im_b.height, 1)
        nw, nh = int(round(im_b.width * sc_b)), int(round(im_b.height * sc_b))
        im_b = im_b.resize((nw, nh), Image.Resampling.LANCZOS)
        bx = 160 + b_idx * (sheet_w // 2 - 40)
        sheet.paste(im_b, (bx, by))
        draw.text((bx, by + nh + 6), b_label, fill=(180, 235, 210))

    out_path = Path(out_png)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path)
    print(f"Saved showcase PNG -> {out_path}")
    return pal


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Test & render 4K palette-adaptive default Live2D part templates")
    ap.add_argument("project_dir", nargs="?", default="projects/nozomi_blue_archive")
    ap.add_argument(
        "--out",
        default="default_templates_showcase.png",
        help="Output path for dark-checkerboard showcase PNG",
    )
    args = ap.parse_args()
    run_nozomi_showcase(args.project_dir, args.out)
