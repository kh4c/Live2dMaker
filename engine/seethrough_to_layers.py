"""
Live2dMaker - See-Through V3 -> 4K Live2D Layer Polish & Sub-Segmentation Bridge.

Converts `see-through` V3 outputs (Stage-1 body/hair + native 1280x1280 Stage-2 head layers)
into a complete, polished, 4K (3072x4096) 33+ layer Live2D layer kit:
  - Unclips tall headwear (e.g. conductor caps / hats) cleanly from the 4K source master
  - Brightens/polishes cap-occluded front-hair crown shadow for clean Headwear-OFF mode
  - Splits `front hair` into 8 structured hair locks (hair_crown, bangs_outer/inner/center, side_hair_l/r)
  - Splits `back hair` into 3 cascading layers (back_hair_veil, back_hair_l, back_hair_r)
  - Generates fringe-only procedural `bangs_shadow` clipped to `face_base`
  - Extracts 5-channel Jelly Eyes from native Stage-2 HR layers (sclera, top-completed hole-free iris,
    separate specular highlights, split & wing-extended upper/lower lashes, eyebrows)
  - Unmixes razor-sharp `mouth_closed` & `nose` directly against `HR:face` skin (zero white halo!)
  - Extracts crisp `mouth_open` from pixel-locked `peels/face_mouth_open.png` for A/I/U/E/O vowels
  - Extends `ear_l/r` (merging `HR:ears` + `HR:earwear` earrings) with seamless inward skin tuck
  - Restores any small source details missed by Stage 1 (e.g. thin devil tail) cleanly onto `body`
  - Wires optional independent 4K `halo` and unclipped 4K `extra_headwear` for toggleable accessories
"""

import argparse
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

ENGINE_DIR = Path(__file__).resolve().parent
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

from default_templates import (
    bleed_straight_alpha_rgb,
    generate_face_base_template,
    generate_highlight_template,
    generate_mouth_closed_template,
    generate_mouth_open_template,
    generate_nose_template,
    generate_round_iris_template,
    generate_sclera_template,
    sample_character_palette,
)
from extract_layers import (
    alpha_composite,
    align_to_reference,
    color_diff_lab,
    convex_hull_mask,
    fill_holes,
    generate_bangs_shadow,
    largest_component,
    paint_tapered_curve,
    place_crop_on_canvas,
    smooth_mask,
    unmix_lineart_from_bg,
    upscale_rgba_crisp_anime,
)
from face_part_polisher import (
    clean_face_base_chin_edge,
    defringe_dark_outline_rgba,
    polish_seethrough_face_kit,
    reconstruct_round_iris,
)
from hair_structure import (
    recover_missing_hair_tips,
    segment_hair_structured,
)


def _split_lr_rgba(rgba: np.ndarray, split_x: float) -> tuple[np.ndarray, np.ndarray]:
    """Split a full-canvas bilateral RGBA layer cleanly into viewer-left (L) and viewer-right (R)."""
    h, w = rgba.shape[:2]
    sx = int(round(split_x))
    left = np.zeros_like(rgba)
    right = np.zeros_like(rgba)
    left[:, :sx] = rgba[:, :sx]
    right[:, sx:] = rgba[:, sx:]
    return left, right


def _save_cropped_layer(rgba: np.ndarray, out_path: Path, pad: int = 12) -> tuple[list[int], list[int]]:
    h, w = rgba.shape[:2]
    ys, xs = np.where(rgba[:, :, 3] > 3)
    if len(xs) == 0:
        Image.fromarray(np.zeros((1, 1, 4), dtype=np.uint8), "RGBA").save(out_path)
        return [0, 0, 1, 1], [1, 1]
    bx0 = max(0, int(xs.min()) - pad)
    by0 = max(0, int(ys.min()) - pad)
    bx1 = min(w, int(xs.max()) + pad + 1)
    by1 = min(h, int(ys.max()) + pad + 1)
    crop = bleed_straight_alpha_rgb(rgba[by0:by1, bx0:bx1], bleed_px=6)
    Image.fromarray(crop, "RGBA").save(out_path)
    return [bx0, by0, bx1, by1], [bx1 - bx0, by1 - by0]


def _unclip_headwear_4k(hr_hw: np.ndarray, master_4k: np.ndarray, front_hair_4k: np.ndarray,
                        back_hair_4k: np.ndarray, head_crop_box: list[int],
                        head_cx: float, eye_y: float) -> np.ndarray:
    """
    Restore the top half of tall headwear (hats/conductor caps) clipped by Stage-2's head crop bbox
    by stitching pixels strictly above/overlapping headwear directly from the 4K source master,
    while cleanly removing any stray collar/hair specks at the bottom!
    """
    H, W = master_4k.shape[:2]
    hx1, hy1, hx2, hy2 = head_crop_box
    yy, xx = np.mgrid[0:H, 0:W]

    # 1. Clean stray fragments below eye level out of hr_hw (e.g. stray collar corner)
    hw_clean = hr_hw.copy()
    hw_a = hw_clean[:, :, 3]
    hw_bin = ((hw_a > 24) & (yy < eye_y + 20)).astype(np.uint8)
    num_c, lbl_c, st_c, cen_c = cv2.connectedComponentsWithStats(hw_bin, connectivity=8)
    keep_hw = np.zeros_like(hw_bin)
    if num_c > 1:
        main_i = 1 + int(np.argmax(st_c[1:, cv2.CC_STAT_AREA]))
        keep_hw[lbl_c == main_i] = 1
        # Keep tightly adjacent ornaments/scrunchies within headwear Y-band
        my0 = st_c[main_i, cv2.CC_STAT_TOP]
        my1 = my0 + st_c[main_i, cv2.CC_STAT_HEIGHT]
        mx0 = st_c[main_i, cv2.CC_STAT_LEFT]
        mx1 = mx0 + st_c[main_i, cv2.CC_STAT_WIDTH]
        for idx in range(1, num_c):
            if idx == main_i:
                continue
            area = st_c[idx, cv2.CC_STAT_AREA]
            cx_i, cy_i = cen_c[idx]
            if area >= 600 and (mx0 - 120 <= cx_i <= mx1 + 120) and (my0 - 80 <= cy_i <= my1 + 60):
                keep_hw[lbl_c == idx] = 1
    keep_dil = cv2.dilate(keep_hw, np.ones((7, 7), np.uint8), iterations=1)
    hw_clean[:, :, 3] = np.where(keep_dil > 0, hw_clean[:, :, 3], 0)

    # 2. Check if headwear touches the top edge of head_crop_src_box (clipped!)
    top_band_hits = np.sum(hw_clean[hy1:min(H, hy1 + 18), :, 3] > 60)
    if top_band_hits < 40:
        return hw_clean

    # Measure horizontal span of headwear near the clip edge
    clip_xs = np.where(hw_clean[hy1:min(H, hy1 + 90), :, 3] > 80)[1]
    cap_x0 = max(0, int(clip_xs.min()) - 80) if len(clip_xs) > 10 else max(0, int(head_cx - 600))
    cap_x1 = min(W, int(clip_xs.max()) + 80) if len(clip_xs) > 10 else min(W, int(head_cx + 600))

    # Stitch unclipped top of cap directly from master_4k for y <= hy1 + 60,
    # excluding any tall back-hair ponytail tips sticking up beside the cap!
    m_a = master_4k[:, :, 3] > 18
    bh_a = back_hair_4k[:, :, 3] > 60
    # Sample headwear palette near the clip line vs back-hair palette to avoid stealing ponytail wisps
    bh_px = back_hair_4k[bh_a, :3].astype(np.float32)
    hair_med = np.median(bh_px, axis=0) if len(bh_px) > 50 else np.array([190.0, 225.0, 145.0])
    m_dist_hair = np.linalg.norm(master_4k[:, :, :3].astype(np.float32) - hair_med[None, None, :], axis=2)
    not_ponytail = (~bh_a) | (m_dist_hair > 65.0)

    top_cap_cand = (
        m_a
        & not_ponytail
        & (yy < hy1 + 48)
        & (xx >= cap_x0)
        & (xx <= cap_x1)
    ).astype(np.uint8)
    # Keep connected component(s) that touch the clip seam (hy1 - 25 .. hy1 + 48)
    num_t, lbl_t, st_t, _ = cv2.connectedComponentsWithStats(top_cap_cand, connectivity=8)
    top_keep = np.zeros_like(top_cap_cand)
    for idx in range(1, num_t):
        y_bot_c = st_t[idx, cv2.CC_STAT_TOP] + st_t[idx, cv2.CC_STAT_HEIGHT]
        if st_t[idx, cv2.CC_STAT_AREA] >= 500 and y_bot_c >= hy1 - 15:
            top_keep[lbl_t == idx] = 1
    top_keep = fill_holes(top_keep)

    # Smooth vertical crossfade over 36px at y in [hy1 + 4 .. hy1 + 40] so stitch is 100% invisible!
    blend_y = np.clip((yy.astype(np.float32) - (hy1 + 4.0)) / 36.0, 0.0, 1.0)
    top_soft = cv2.GaussianBlur(top_keep.astype(np.float32), (5, 5), 0)
    top_a = (master_4k[:, :, 3].astype(np.float32) / 255.0) * np.where(top_keep > 0, 1.0, top_soft)

    hw_a_f = hw_clean[:, :, 3].astype(np.float32) / 255.0
    out_rgb = hw_clean[:, :, :3].astype(np.float32)
    m_rgb = master_4k[:, :, :3].astype(np.float32)

    # Above hy1 + 4: 100% master_4k cap; in [hy1+4 .. hy1+40]: smooth crossfade; below: 100% HR headwear!
    use_top = (yy <= hy1 + 40) & (top_a > 0.01)
    w_hr = blend_y * (hw_a_f > 0.05).astype(np.float32)
    comb_a = np.where(use_top, top_a * (1.0 - w_hr) + hw_a_f * w_hr, hw_a_f)
    comb_rgb = np.where(
        use_top[:, :, None],
        m_rgb * (1.0 - w_hr[:, :, None]) + out_rgb * w_hr[:, :, None],
        out_rgb,
    )
    out = np.dstack([
        np.clip(comb_rgb, 0, 255).astype(np.uint8),
        np.clip(comb_a * 255.0, 0, 255).astype(np.uint8),
    ])
    ys_o = np.where(out[:, :, 3] > 20)[0]
    print(f"  Unclipped headwear 4K: y=[{int(ys_o.min())}..{int(ys_o.max())}] (was clipped at y={hy1})")
    return out


def _brighten_cap_shadow_on_hair(front_hair_4k: np.ndarray, headwear_4k: np.ndarray,
                                 eye_y: float) -> np.ndarray:
    """
    `see-through` faithfully inpaints hair under a hat/cap, but often preserves a dark cast
    cap-shadow across the crown. Lift that occluded crown shadow smoothly to match the
    lit lower hair tone so toggling the hat/cap OFF looks like a clean alternate hairstyle!
    """
    fh = front_hair_4k.copy()
    fh_a = fh[:, :, 3].astype(np.float32) / 255.0
    hw_a = headwear_4k[:, :, 3].astype(np.float32) / 255.0
    if np.sum(hw_a > 0.3) < 2000:
        return fh

    H, W = fh.shape[:2]
    yy, _ = np.mgrid[0:H, 0:W]
    fh_rgb = fh[:, :, :3].astype(np.float32)
    fh_hsv = cv2.cvtColor(fh[:, :, :3], cv2.COLOR_RGB2HSV).astype(np.float32)
    fh_val = fh_hsv[:, :, 2]

    # Sample lit hair brightness from unoccluded lower hair (below cap visor & excluding dark outlines)
    lit_zone = (fh_a > 0.85) & (hw_a < 0.05) & (yy > eye_y - 240) & (fh_val > 125)
    occ_zone = (fh_a > 0.45) & (cv2.dilate((hw_a > 0.15).astype(np.uint8), np.ones((25, 25), np.uint8)) > 0) & (fh_val > 95)
    if np.sum(lit_zone) < 500 or np.sum(occ_zone) < 500:
        return fh

    lit_med_rgb = np.median(fh_rgb[lit_zone], axis=0)
    occ_med_rgb = np.median(fh_rgb[occ_zone], axis=0)
    lit_lum = float(0.299 * lit_med_rgb[0] + 0.587 * lit_med_rgb[1] + 0.114 * lit_med_rgb[2])
    occ_lum = float(0.299 * occ_med_rgb[0] + 0.587 * occ_med_rgb[1] + 0.114 * occ_med_rgb[2])

    if lit_lum - occ_lum < 18.0:
        return fh  # No strong dark hat shadow to fix

    # Compute smooth per-channel lift ratio strictly for shadow-filled pixels (protecting dark lineart!)
    ratio = np.clip(lit_med_rgb / np.maximum(occ_med_rgb, 30.0), 0.95, 1.48)
    # Soft spatial mask over occluded crown + smooth transition near cap brim
    hw_dil = cv2.dilate((hw_a > 0.10).astype(np.uint8), np.ones((21, 21), np.uint8)).astype(np.float32)
    hw_soft = cv2.GaussianBlur(hw_dil, (45, 45), 0)
    # Protect dark anime outlines (val < 110) and already-bright highlights (val > lit_lum - 12)
    fh_lum = 0.299 * fh_rgb[:, :, 0] + 0.587 * fh_rgb[:, :, 1] + 0.114 * fh_rgb[:, :, 2]
    is_outline = np.clip((fh_lum - 92.0) / 42.0, 0.0, 1.0)
    needs_lift = np.clip((lit_lum - 8.0 - fh_lum) / max(lit_lum - occ_lum, 18.0), 0.0, 1.0)
    lift_w = np.clip(hw_soft * is_outline * needs_lift * 0.86, 0.0, 0.90)[:, :, None]

    lifted = np.clip(fh_rgb * ratio[None, None, :], 0, 255)
    out_rgb = fh_rgb * (1.0 - lift_w) + lifted * lift_w
    fh[:, :, :3] = np.clip(out_rgb, 0, 255).astype(np.uint8)
    print(f"  Lifted cap-occluded crown hair shadow (occ_lum={occ_lum:.1f} -> lit_lum={lit_lum:.1f}, ratio={ratio.round(2)})")
    return fh


def _extract_polish_eyes_from_seethrough(
    ew_4k: np.ndarray, ir_4k: np.ndarray, el_4k: np.ndarray, eb_4k: np.ndarray,
    face_4k: np.ndarray, head_cx: float, s: float
) -> tuple[dict, dict, dict]:
    """
    Build crisp 5-channel jelly eye layers + landmarks from native Stage-2 HR layers:
      - `eye_l/r_sclera`: clean almond sclera slightly tucked up under upper lash
      - `eye_l/r_iris`: authentic specular-removed iris ready for smooth round-eyeball reconstruction
      - `eye_l/r_highlight`: separated bright specular eye highlights (or flagged for crisp 4K template)
      - `eye_l/r_lash_upper` & `eye_l/r_lash_lower`: split cleanly ready for zero-halo dark-ink defringing
      - `brow_l/r`: clean left/right eyebrows
    """
    H, W = ew_4k.shape[:2]
    yy, xx = np.mgrid[0:H, 0:W]
    ew_l, ew_r = _split_lr_rgba(ew_4k, head_cx)
    ir_l, ir_r = _split_lr_rgba(ir_4k, head_cx)
    el_l, el_r = _split_lr_rgba(el_4k, head_cx)
    eb_l, eb_r = _split_lr_rgba(eb_4k, head_cx)

    layers = {}
    eye_lm = {}
    hl_is_fallback = {}

    for side, ew_s, ir_s, el_s, eb_s in (
        ("l", ew_l, ir_l, el_l, eb_l),
        ("r", ew_r, ir_r, el_r, eb_r),
    ):
        # Measure iris & sclera geometry
        iys, ixs = np.where(ir_s[:, :, 3] > 60)
        sys_w, sxs_w = np.where(ew_s[:, :, 3] > 60)
        if len(ixs) < 20 or len(sxs_w) < 20:
            raise RuntimeError(f"Empty see-through eye layer on side {side}!")

        icx = float(np.mean(ixs))
        icy = float(np.mean(iys))
        irx = float(np.percentile(ixs, 97) - np.percentile(ixs, 3)) * 0.51
        iry = float(np.percentile(iys, 97) - np.percentile(iys, 3)) * 0.51
        ir_rad = max(irx, iry)

        scx = 0.5 * (float(np.percentile(sxs_w, 2)) + float(np.percentile(sxs_w, 98)))
        scy = 0.5 * (float(np.percentile(sys_w, 2)) + float(np.percentile(sys_w, 98)))
        sc_hw = max(float(np.percentile(sxs_w, 98) - np.percentile(sxs_w, 2)) * 0.50, irx * 1.25)
        sc_hh = max(float(np.percentile(sys_w, 98) - np.percentile(sys_w, 2)) * 0.50, iry * 0.58)

        # 1. Crop tight ROI around eye for fast crisp processing
        pad_r = int(round(max(sc_hw, ir_rad) * 2.2))
        x0, x1 = max(0, int(scx - pad_r)), min(W, int(scx + pad_r))
        y0, y1 = max(0, int(scy - pad_r)), min(H, int(scy + pad_r))
        icx_l, icy_l = icx - x0, icy - y0
        scx_l, scy_l = scx - x0, scy - y0

        # 2. Keep pristine raw iris (full smooth round reconstruction runs in face_part_polisher.reconstruct_round_iris!)
        ir_roi = ir_s[y0:y1, x0:x1].copy()

        # 3. Extract Crisp Specular Eye Highlights (bright white/cream specular dots inside iris)
        hsv_ir = cv2.cvtColor(ir_roi[:, :, :3], cv2.COLOR_RGB2HSV).astype(np.float32)
        ir_fg = ir_roi[:, :, 3] > 90
        hl_cand = (ir_fg & (((hsv_ir[:, :, 2] > 235) & (hsv_ir[:, :, 1] < 85)) | ((hsv_ir[:, :, 2] > 248) & (hsv_ir[:, :, 1] < 120)))).astype(np.uint8)
        num_h, lbl_h, st_h, _ = cv2.connectedComponentsWithStats(hl_cand, connectivity=8)
        hl_clean = np.zeros_like(hl_cand)
        max_hl_a = int(math.pi * irx * iry * 0.25)
        for idx in range(1, num_h):
            if 12 <= st_h[idx, cv2.CC_STAT_AREA] <= max_hl_a:
                hl_clean[lbl_h == idx] = 1
        hl_roi = np.zeros_like(ir_roi)
        if np.sum(hl_clean) >= 15:
            hl_dt = cv2.distanceTransform(hl_clean, cv2.DIST_L2, 3)
            hl_a = np.clip(np.maximum(hl_dt / 2.2, smooth_mask(hl_clean.astype(np.float32), 5) * 0.88), 0.0, 1.0)
            hl_roi[:, :, :3] = np.clip(ir_roi[:, :, :3].astype(np.float32) * 1.06 + 8.0, 0, 255).astype(np.uint8)
            hl_roi[:, :, 3] = np.clip(hl_a * 255.0, 0, 255).astype(np.uint8)
            # Inpaint specular highlight cleanly out of iris backing so highlight floats independently!
            inp_m = cv2.dilate(hl_clean, np.ones((7, 7), np.uint8), iterations=1) & ir_fg.astype(np.uint8)
            if np.sum(inp_m) > 10:
                ir_roi[:, :, :3] = cv2.inpaint(ir_roi[:, :, :3], inp_m * 255, 9, cv2.INPAINT_TELEA)
            hl_is_fallback[side] = False
        else:
            # Flag for razor-sharp 4K analytical `generate_highlight_template` centered on the reconstructed round iris
            hl_is_fallback[side] = True

        ir_full = np.zeros_like(ir_s)
        ir_full[y0:y1, x0:x1] = ir_roi
        hl_full = np.zeros_like(ir_s)
        hl_full[y0:y1, x0:x1] = hl_roi

        # 4. Split HR:eyelash cleanly into Upper Lash (+ eyelid crease) vs Lower Lash!
        el_roi = el_s[y0:y1, x0:x1].copy()
        el_a = el_roi[:, :, 3].astype(np.float32) / 255.0
        # Connected components: components whose centroid is below scy_l + sc_hh * 0.35 -> lower lash; above -> upper lash!
        el_bin = (el_a > 0.14).astype(np.uint8)
        num_el, lbl_el, st_el, cen_el = cv2.connectedComponentsWithStats(el_bin, connectivity=8)
        ul_mask = np.zeros_like(el_bin)
        ll_mask = np.zeros_like(el_bin)
        for idx in range(1, num_el):
            if st_el[idx, cv2.CC_STAT_AREA] < 12:
                continue
            cy_c = float(cen_el[idx][1])
            y_top_c = float(st_el[idx, cv2.CC_STAT_TOP])
            if cy_c > scy_l + sc_hh * 0.35 and y_top_c > scy_l + sc_hh * 0.08:
                ll_mask[lbl_el == idx] = 1
            else:
                ul_mask[lbl_el == idx] = 1

        ul_dil = cv2.dilate(ul_mask, np.ones((7, 7), np.uint8), iterations=1)
        ll_dil = cv2.dilate(ll_mask, np.ones((7, 7), np.uint8), iterations=1)
        ul_a = el_a * ul_dil.astype(np.float32)
        ll_a = el_a * ll_dil.astype(np.float32)
        ul_rgb = el_roi[:, :, :3].copy()
        ll_rgb = el_roi[:, :, :3].copy()

        # Sample rich warm-dark lash ink from upper lash for subtle lower-eyelid contour reinforcement
        ul_core = ul_a > 0.55
        if np.any(ul_core):
            px_u = ul_rgb[ul_core].astype(np.float32)
            lum_u = 0.299 * px_u[:, 0] + 0.587 * px_u[:, 1] + 0.114 * px_u[:, 2]
            ink_col = np.median(px_u[lum_u <= np.percentile(lum_u, 35)], axis=0).astype(np.float32)
        else:
            ink_col = np.array([62.0, 38.0, 32.0], dtype=np.float32)

        # Cleanly remove any faint skin halo from lower lash pixels & paint delicate lower contour
        if np.any(ll_a > 0.05):
            ll_lum = 0.299 * ll_rgb[:, :, 0].astype(np.float32) + 0.587 * ll_rgb[:, :, 1].astype(np.float32) + 0.114 * ll_rgb[:, :, 2].astype(np.float32)
            ink_lum = float(0.299 * ink_col[0] + 0.587 * ink_col[1] + 0.114 * ink_col[2])
            pale_w = np.clip((ll_lum - (ink_lum + 30.0)) / 50.0, 0.0, 1.0)[:, :, None]
            ll_rgb = np.clip(ll_rgb.astype(np.float32) * (1.0 - pale_w) + ink_col[None, None, :] * pale_w, 0, 255).astype(np.uint8)

        # Measure upper lash underside & sclera top tuck (prevents white crescent gap during blink!)
        ul_ys, ul_xs = np.where(ul_a > 0.45)
        lash_top_y = float(y0 + np.percentile(ul_ys, 50)) if len(ul_ys) > 10 else (scy - sc_hh * 0.85)
        lash_bot_y = float(np.percentile(sys_w, 98))

        # Subtle upward +4px tuck of sclera top edge behind upper lash so blink is 100% sealed!
        ew_roi = ew_s[y0:y1, x0:x1].copy()
        ew_a = ew_roi[:, :, 3].astype(np.float32) / 255.0
        shift_up_m = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, -3.0 * s]], dtype=np.float32)
        ew_up = cv2.warpAffine(ew_a, shift_up_m, (x1 - x0, y1 - y0), borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        # Only extend upward where upper lash actually covers it!
        under_ul = cv2.dilate((ul_a > 0.35).astype(np.uint8), np.ones((7, 7), np.uint8)).astype(np.float32)
        ew_a_sealed = np.clip(np.maximum(ew_a, ew_up * under_ul), 0.0, 1.0)
        # Fill extended RGB with clean soft sclera shadow tone
        ew_rgb = ew_roi[:, :, :3].astype(np.float32)
        add_sc = (ew_a_sealed > ew_a + 0.05)
        if np.any(add_sc):
            ew_rgb[add_sc] = np.array([232.0, 230.0, 236.0], dtype=np.float32)
        ew_full = np.zeros_like(ew_s)
        ew_full[y0:y1, x0:x1, :3] = np.clip(ew_rgb, 0, 255).astype(np.uint8)
        ew_full[y0:y1, x0:x1, 3] = np.clip(ew_a_sealed * 255.0, 0, 255).astype(np.uint8)

        ul_full = np.zeros_like(el_s)
        ul_full[y0:y1, x0:x1, :3] = ul_rgb
        ul_full[y0:y1, x0:x1, 3] = np.clip(ul_a * 255.0, 0, 255).astype(np.uint8)

        ll_full = np.zeros_like(el_s)
        ll_full[y0:y1, x0:x1, :3] = ll_rgb
        ll_full[y0:y1, x0:x1, 3] = np.clip(ll_a * 255.0, 0, 255).astype(np.uint8)

        bys, bxs = np.where(eb_s[:, :, 3] > 35)
        brow_cx = float(np.mean(bxs)) if len(bxs) > 5 else scx
        brow_cy = float(np.mean(bys)) if len(bys) > 5 else (lash_top_y - sc_hh * 1.4)

        layers[f"eye_{side}_sclera"] = ew_full
        layers[f"eye_{side}_iris"] = ir_full
        layers[f"eye_{side}_highlight"] = hl_full
        layers[f"eye_{side}_lash_upper"] = ul_full
        layers[f"eye_{side}_lash_lower"] = ll_full
        layers[f"brow_{side}"] = eb_s

        eye_lm[side] = {
            "iris_center": [icx, icy],
            "iris_radius": ir_rad,
            "sclera_center": [scx, scy],
            "sclera_half_w": sc_hw,
            "sclera_half_h": sc_hh,
            "lash_top_y": lash_top_y,
            "lash_bot_y": lash_bot_y,
            "brow_center": [brow_cx, brow_cy],
        }

    return layers, eye_lm, hl_is_fallback


def _extract_crisp_mouth_and_nose(
    master_4k: np.ndarray, face_4k: np.ndarray, hr_mouth: np.ndarray, hr_nose: np.ndarray,
    eye_lm: dict, proj: Path, s: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict]:
    """
    Extract razor-sharp zero-halo `mouth_closed`, `nose`, and `mouth_open`:
      - `mouth_closed` & `nose`: unmixed cleanly from `master_4k` against `face_4k` skin
        strictly within the localized regions guided by `see-through`'s `HR:mouth` & `HR:nose`!
      - `mouth_open`: extracted crisply from pixel-locked `peels/face_mouth_open.png` vs `standardized/face_crop.png`!
    """
    H, W = master_4k.shape[:2]
    avg_eye_x = 0.5 * (eye_lm["l"]["iris_center"][0] + eye_lm["r"]["iris_center"][0])
    avg_eye_y = 0.5 * (eye_lm["l"]["iris_center"][1] + eye_lm["r"]["iris_center"][1])
    eye_sep = abs(eye_lm["r"]["iris_center"][0] - eye_lm["l"]["iris_center"][0])

    # 1. Crisp `mouth_closed` unmixed directly from master_4k against face_4k skin (ZERO white halo!)
    mys, mxs = np.where(hr_mouth[:, :, 3] > 40)
    if len(mxs) > 20:
        mcx = float(np.mean(mxs))
        mcy = float(np.mean(mys))
        mx0 = max(0, int(mxs.min()) - int(round(12 * s)))
        mx1 = min(W, int(mxs.max()) + int(round(12 * s)))
        my0 = max(0, int(mys.min()) - int(round(12 * s)))
        my1 = min(H, int(mys.max()) + int(round(12 * s)))
    else:
        mcx, mcy = avg_eye_x, avg_eye_y + eye_sep * 0.52
        mx0, mx1 = int(mcx - eye_sep * 0.30), int(mcx + eye_sep * 0.30)
        my0, my1 = int(mcy - eye_sep * 0.16), int(mcy + eye_sep * 0.16)

    roi_m = master_4k[my0:my1, mx0:mx1, :3]
    roi_f = face_4k[my0:my1, mx0:mx1, :3]
    lum_m = cv2.cvtColor(roi_m, cv2.COLOR_RGB2GRAY).astype(np.float32)
    lum_f = cv2.cvtColor(roi_f, cv2.COLOR_RGB2GRAY).astype(np.float32)
    drop_m = np.maximum(0.0, lum_f - lum_m)
    # Keep strictly inside HR:mouth dilated corridor so chin line can NEVER bleed in!
    hr_m_gate = cv2.dilate((hr_mouth[my0:my1, mx0:mx1, 3] > 20).astype(np.uint8), np.ones((19, 19), np.uint8)).astype(np.float32)
    # Keep ALL smile stroke segments inside HR:mouth gate (handles delicate split-line anime smiles!)
    mc_a_raw = np.clip((drop_m - 8.0) / 52.0, 0.0, 1.0) * hr_m_gate
    mc_cand = (mc_a_raw > 0.14).astype(np.uint8)
    num_mc, lbl_mc, st_mc, _ = cv2.connectedComponentsWithStats(mc_cand, connectivity=8)
    mc_keep = np.zeros_like(mc_cand)
    for idx in range(1, num_mc):
        if st_mc[idx, cv2.CC_STAT_AREA] >= 12:
            mc_keep[lbl_mc == idx] = 1
    if np.sum(mc_keep) == 0:
        mc_keep = largest_component(mc_cand)
    mc_a_phys = mc_a_raw * cv2.dilate(mc_keep, np.ones((7, 7), np.uint8)).astype(np.float32)
    mc_rgb = unmix_lineart_from_bg(roi_m, roi_f, mc_a_phys)
    mc_a = np.clip(np.power(np.clip(mc_a_phys, 0.0, 1.0), 0.78), 0.0, 1.0)
    mouth_closed = np.zeros((H, W, 4), dtype=np.uint8)
    mouth_closed[my0:my1, mx0:mx1, :3] = mc_rgb
    mouth_closed[my0:my1, mx0:mx1, 3] = np.clip(mc_a * 255.0, 0, 255).astype(np.uint8)
    mc_ys, mc_xs = np.where(mouth_closed[:, :, 3] > 40)
    if len(mc_xs) > 10:
        mcx, mcy = float(np.mean(mc_xs)), float(np.mean(mc_ys))

    # 2. Crisp `nose` unmixed cleanly from master_4k against face_4k skin (ZERO blurry grey blob!)
    nys, nxs = np.where(hr_nose[:, :, 3] > 30)
    if len(nxs) > 5:
        ncx, ncy = float(np.mean(nxs)), float(np.mean(nys))
    else:
        ncx, ncy = avg_eye_x, avg_eye_y + (mcy - avg_eye_y) * 0.48
    nrx = int(round(16 * s))
    nry = int(round(18 * s))
    nx0, nx1 = max(0, int(ncx - nrx)), min(W, int(ncx + nrx))
    ny0, ny1 = max(0, int(ncy - nry)), min(H, int(ncy + nry))
    roi_nm = master_4k[ny0:ny1, nx0:nx1, :3]
    roi_nf = face_4k[ny0:ny1, nx0:nx1, :3]
    lum_nm = cv2.cvtColor(roi_nm, cv2.COLOR_RGB2GRAY).astype(np.float32)
    lum_nf = cv2.cvtColor(roi_nf, cv2.COLOR_RGB2GRAY).astype(np.float32)
    drop_n = np.maximum(0.0, lum_nf - lum_nm)
    n_raw = np.clip((drop_n - 8.0) / 42.0, 0.0, 1.0)
    n_bin = largest_component((n_raw > 0.16).astype(np.uint8))
    n_phys = n_raw * cv2.dilate(n_bin, np.ones((7, 7), np.uint8)).astype(np.float32)
    n_rgb = unmix_lineart_from_bg(roi_nm, roi_nf, n_phys)
    n_a = np.clip(np.power(np.clip(n_phys, 0.0, 1.0), 0.78), 0.0, 1.0)
    nose = np.zeros((H, W, 4), dtype=np.uint8)
    nose[ny0:ny1, nx0:nx1, :3] = n_rgb
    nose[ny0:ny1, nx0:nx1, 3] = np.clip(n_a * 255.0, 0, 255).astype(np.uint8)
    n_ys_hi, n_xs_hi = np.where(nose[:, :, 3] > 160)
    if len(n_xs_hi) >= 6:
        ncx, ncy = float(np.mean(n_xs_hi)), float(np.mean(n_ys_hi))
    else:
        n_ys, n_xs = np.where(nose[:, :, 3] > 35)
        if len(n_xs) > 4:
            ncx, ncy = float(np.mean(n_xs)), float(np.mean(n_ys))

    # 3. Crisp `mouth_open` from pixel-locked `peels/face_mouth_open.png` vs `standardized/face_crop.png`!
    mo_path = proj / "peels" / "face_mouth_open.png"
    fc_path = proj / "standardized" / "face_crop.png"
    cm_path = proj / "standardized" / "crop_meta.json"
    mouth_open = np.zeros((H, W, 4), dtype=np.uint8)
    mo_cx, mo_cy = mcx, mcy
    mo_w, mo_h = eye_sep * 0.34, eye_sep * 0.24

    if mo_path.exists() and fc_path.exists() and cm_path.exists():
        fc_im = np.array(Image.open(fc_path).convert("RGB"))
        mo_im = np.array(Image.open(mo_path).convert("RGB"))
        with open(cm_path, "r", encoding="utf-8") as f:
            cm = json.load(f)
        fx0_1, fy0_1, fx1_1, fy1_1 = cm["face_crop_box"]
        mw, mh = cm.get("master_size", [864, int(round(864 * H / W))])
        sx_cm, sy_cm = W / float(mw), H / float(mh)
        cb4 = (int(round(fx0_1 * sx_cm)), int(round(fy0_1 * sy_cm)), int(round(fx1_1 * sx_cm)), int(round(fy1_1 * sy_cm)))

        ch, cw = fc_im.shape[:2]
        stab = np.zeros((ch, cw), dtype=np.uint8)
        stab[:int(ch * 0.30), :] = 1
        stab[int(ch * 0.78):, :] = 1
        mo_im, sh_mo = align_to_reference(mo_im, fc_im, stab, max_shift=16.0)
        print(f"  Aligned face_mouth_open to face_crop: shift={sh_mo}")

        # Place aligned mouth_open directly onto 4K face region via crisp Lanczos4
        bw, bh = cb4[2] - cb4[0], cb4[3] - cb4[1]
        mo_4k_roi = cv2.resize(mo_im, (bw, bh), interpolation=cv2.INTER_LANCZOS4)
        mo_canvas = face_4k[:, :, :3].copy()
        mo_canvas[cb4[1]:cb4[3], cb4[0]:cb4[2]] = mo_4k_roi

        # Segment open mouth cleanly inside tight box around mcx, mcy against face_4k!
        rx0 = max(0, int(mcx - eye_sep * 0.36))
        rx1 = min(W, int(mcx + eye_sep * 0.36))
        ry0 = max(0, int(mcy - eye_sep * 0.22))
        ry1 = min(H, int(mcy + eye_sep * 0.34))
        sub_mo = mo_canvas[ry0:ry1, rx0:rx1]
        sub_fb = face_4k[ry0:ry1, rx0:rx1, :3]
        sub_fa = face_4k[ry0:ry1, rx0:rx1, 3] > 200
        d_mo = color_diff_lab(sub_mo, sub_fb)
        lum_fb = cv2.cvtColor(sub_fb, cv2.COLOR_RGB2GRAY).astype(np.float32)
        lum_mo = cv2.cvtColor(sub_mo, cv2.COLOR_RGB2GRAY).astype(np.float32)
        # Strictly inside cheek skin (exclude dark chin outline!)
        skin_lum_med = float(np.median(lum_fb[sub_fa])) if np.any(sub_fa) else 242.0
        skin_ok = sub_fa & (lum_fb > skin_lum_med - 24.0)
        mo_seed = (skin_ok & ((d_mo > 14.0) | ((lum_fb - lum_mo) > 20.0))).astype(np.uint8)
        mo_bin = fill_holes(largest_component(cv2.morphologyEx(mo_seed, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))))
        mo_dt = cv2.distanceTransform(mo_bin, cv2.DIST_L2, 3)
        mo_a = np.where(mo_bin > 0, np.clip(mo_dt / 2.4, 0.40, 1.0), 0.0)
        outer_ring = (cv2.dilate(mo_bin, np.ones((7, 7), np.uint8)) > 0) & (mo_bin == 0)
        mo_a = np.clip(np.maximum(mo_a, np.where(outer_ring, np.clip((d_mo - 8.0) / 18.0, 0.0, 0.85), 0.0)), 0.0, 1.0)
        # Unmix outer AA rim cleanly against face_4k skin
        mo_rgb = sub_mo.copy()
        fr = (mo_a > 0.02) & (mo_a < 0.96)
        if np.any(fr):
            am = mo_a[fr][:, None]
            unm = (sub_mo[fr].astype(np.float32) - (1.0 - am) * sub_fb[fr].astype(np.float32)) / np.maximum(am, 0.35)
            mo_rgb[fr] = np.clip(unm, 0, 255).astype(np.uint8)
        mouth_open[ry0:ry1, rx0:rx1, :3] = mo_rgb
        mouth_open[ry0:ry1, rx0:rx1, 3] = np.clip(mo_a * 255.0, 0, 255).astype(np.uint8)
        mys_o, mxs_o = np.where(mo_bin > 0)
        if len(mxs_o) > 20:
            mo_cx = rx0 + float(np.mean(mxs_o))
            mo_cy = ry0 + float(np.mean(mys_o))
            mo_w = float(mxs_o.max() - mxs_o.min())
            mo_h = float(mys_o.max() - mys_o.min())

    lm_mn = {
        "nose": [ncx, ncy],
        "mouth_closed_center": [mcx, mcy],
        "mouth_open_center": [mo_cx, mo_cy],
        "mouth_open_size": [mo_w, mo_h],
    }
    return mouth_closed, mouth_open, nose, lm_mn


def _extend_ears_with_tuck(ear_rgba: np.ndarray, earring_rgba: np.ndarray,
                           face_rgba: np.ndarray, head_cx: float, s: float) -> tuple[np.ndarray, np.ndarray, dict]:
    """
    Merge `HR:ears` + `HR:earwear` (earrings!) per side and extend each ear inward behind `face_base`
    with matching face skin (+18*s px inward tuck) so pointed/normal ears never detach at Yaw ±30°!
    """
    H, W = ear_rgba.shape[:2]
    yy, xx = np.mgrid[0:H, 0:W]
    el, er = _split_lr_rgba(ear_rgba, head_cx)
    ewl, ewr = _split_lr_rgba(earring_rgba, head_cx)
    face_rgb = face_rgba[:, :, :3]
    face_a = face_rgba[:, :, 3] > 180

    out_ears = {}
    ear_meta = {}
    tuck_w = int(round(18 * s))

    for side, e_arr, w_arr, in_dir in (("l", el, ewl, 1), ("r", er, ewr, -1)):
        eys, exs = np.where(e_arr[:, :, 3] > 45)
        if len(exs) < 20:
            out_ears[side] = alpha_composite(e_arr, w_arr)
            ear_meta[side] = {"pivot": [head_cx - 260 * s if side == "l" else head_cx + 260 * s, H * 0.35], "y_range": [int(H * 0.32), int(H * 0.38)]}
            continue
        y_top, y_bot = int(eys.min()), int(eys.max())
        x_attach = int(exs.max()) if side == "l" else int(exs.min())
        y_mid = 0.5 * (y_top + y_bot)

        # Build smooth inward skin tab tucked cleanly behind face_base
        tab = np.zeros((H, W, 4), dtype=np.uint8)
        for y_v in range(y_top, y_bot + 1):
            row_xs = np.where(e_arr[y_v, :, 3] > 80)[0]
            if len(row_xs) < 4:
                continue
            x_in = int(row_xs[-1]) if side == "l" else int(row_xs[0])
            # Taper tuck near top/bottom tips
            t_v = (y_v - y_top) / max(float(y_bot - y_top), 1.0)
            local_tuck = int(round(tuck_w * math.sin(np.clip(t_v, 0.0, 1.0) * math.pi) ** 0.45))
            if local_tuck < 4:
                continue
            xa = x_in - 4 if side == "l" else max(0, x_in - local_tuck)
            xb = min(W, x_in + local_tuck) if side == "l" else x_in + 4
            if xb > xa:
                # Sample real ear-root skin color cleanly from adjacent cheek/ear
                sample_x = np.clip(x_in - in_dir * int(round(4 * s)), 0, W - 1)
                col = face_rgb[y_v, np.clip(x_in + in_dir * int(round(6 * s)), 0, W - 1)] if face_a[y_v, np.clip(x_in + in_dir * int(round(6 * s)), 0, W - 1)] else e_arr[y_v, sample_x, :3]
                xs_r = np.arange(xa, xb, dtype=np.float32)
                dist_in = (xs_r - x_in) * in_dir
                fa = np.clip((local_tuck - dist_in) / max(3.5 * s, 4.0), 0.0, 1.0)
                tab[y_v, xa:xb, :3] = col
                tab[y_v, xa:xb, 3] = np.clip(fa * 255.0, 0, 255).astype(np.uint8)

        # Composite order: skin tuck behind ear, then ear, then dangling earring on top!
        merged = alpha_composite(tab, e_arr)
        merged = alpha_composite(merged, w_arr)
        out_ears[side] = merged
        ear_meta[side] = {
            "pivot": [round(float(x_attach), 2), round(float(y_mid), 2)],
            "y_range": [y_top, y_bot],
        }
    return out_ears["l"], out_ears["r"], ear_meta


def _is_noisy_nose(nose_rgba: np.ndarray, s: float) -> tuple[bool, str]:
    """Detect empty or blurry/diffuse grey-cloud extracted noses that benefit from a crisp 4K anime tick."""
    alpha = nose_rgba[:, :, 3]
    nz_px = int(np.sum(alpha > 10))
    if nz_px < 12:
        return True, f"empty ({nz_px} px)"
    opaque_px = int(np.sum(alpha >= 180))
    semi_px = int(np.sum((alpha > 10) & (alpha < 180)))
    semi_ratio = semi_px / max(nz_px, 1)
    mean_a = float(np.mean(alpha[alpha > 10]))
    if opaque_px < 6:
        return True, f"no opaque core (opaque={opaque_px}, semi_ratio={semi_ratio:.2f})"
    if semi_ratio > 0.72 and mean_a < 140.0:
        return True, f"blurry cloud (semi_ratio={semi_ratio:.2f}, mean_a={mean_a:.1f}, opaque={opaque_px}/{nz_px})"
    return False, f"crisp (semi_ratio={semi_ratio:.2f}, mean_a={mean_a:.1f})"


def _parse_template_overrides(use_templates: str | None) -> tuple[bool, set[str]]:
    """
    Parse `--use-templates` mode:
      - `"auto"` (default): automatic crisp template fallback for missing/noisy nose, highlights, mouths
      - `"none"` / `"off"`: disable automatic template fallbacks
      - `"all"`: generate full 4K palette-adaptive templates for face_base, sclera, iris, highlights, mouths, nose
      - comma-separated tags: e.g. `"nose,highlights,mouth_open,iris"`
    Returns `(auto_fallback_enabled, explicit_override_set)`.
    """
    raw = (use_templates or "auto").strip().lower()
    all_parts = {"face_base", "sclera", "iris", "highlights", "mouth_open", "mouth_closed", "nose"}
    if raw in ("auto", ""):
        return True, set()
    if raw in ("none", "off", "false", "0"):
        return False, set()
    if raw in ("all", "true", "1"):
        return True, all_parts
    alias = {
        "face": "face_base",
        "highlight": "highlights",
        "hl": "highlights",
        "mouth": "mouth_open",
        "eyes": "iris",
    }
    chosen = set()
    for tok in raw.split(","):
        t = tok.strip()
        if not t:
            continue
        t = alias.get(t, t)
        if t in all_parts:
            chosen.add(t)
    return True, chosen


def convert_seethrough_project(
    project_dir: str,
    lift_halo_px: int = 58,
    use_templates: str = "auto",
    highlight_style: str = "twin_dot",
    nose_style: str = "anime_tick",
    mouth_open_style: str = "cheerful_anime",
    mouth_closed_style: str = "cat_smile",
    iris_style: str = "jewel_anime",
    sclera_style: str = "anime_smug",
):
    proj = Path(project_dir)
    st_dir = proj / "seethrough"
    out_dir = proj / "layers"
    out_dir.mkdir(parents=True, exist_ok=True)

    with open(st_dir / "seethrough_meta.json", "r", encoding="utf-8") as f:
        meta = json.load(f)

    W, H = meta["src_size"]
    s = W / 864.0
    res = meta["resolution"]
    pad_sz = meta["pad_size"]
    pad_pos = meta["pad_pos"]
    hx1, hy1, hx2, hy2 = meta["head_crop_src_box"]
    work_dir = Path(meta["work_dir"])
    hr_dir = Path(meta["head_hr_dir"])

    print(f"Converting see-through V3 layers -> 4K Live2D layers ({W}x{H}, s={s:.3f}, templates={use_templates})...")
    master_4k = np.array(Image.open(meta["input_image"]).convert("RGBA"))

    s1_cache = {}
    def get_s1(tag: str) -> np.ndarray:
        if tag not in s1_cache:
            p = work_dir / f"{tag}.png"
            if not p.exists():
                s1_cache[tag] = np.zeros((H, W, 4), dtype=np.uint8)
            else:
                sq = np.array(Image.open(p).convert("RGBA"))
                scale_to_sq = res / float(pad_sz[0])
                px0 = int(round(pad_pos[0] * scale_to_sq))
                py0 = int(round(pad_pos[1] * scale_to_sq))
                cw = int(round(W * scale_to_sq))
                ch = int(round(H * scale_to_sq))
                cropped = sq[py0:py0 + ch, px0:px0 + cw]
                if np.sum(cropped[:, :, 3] > 10) < 20:
                    s1_cache[tag] = np.zeros((H, W, 4), dtype=np.uint8)
                else:
                    s1_cache[tag] = upscale_rgba_crisp_anime(cropped, target_size=(W, H), preserve_glow=False)
        return s1_cache[tag]

    hr_cache = {}
    def get_hr(tag: str) -> np.ndarray:
        if tag not in hr_cache:
            p = hr_dir / f"{tag}.png"
            full = np.zeros((H, W, 4), dtype=np.uint8)
            if p.exists():
                im = np.array(Image.open(p).convert("RGBA"))
                if np.sum(im[:, :, 3] > 10) >= 15:
                    bw, bh = hx2 - hx1, hy2 - hy1
                    full[hy1:hy2, hx1:hx2] = upscale_rgba_crisp_anime(im, target_size=(bw, bh), preserve_glow=False)
            hr_cache[tag] = full
        return hr_cache[tag]

    # 1. Load Core Head & Face Parts from Native Stage-2 HR!
    face_4k = get_hr("face")
    ew_4k = get_hr("eyewhite")
    ir_4k = get_hr("irides")
    el_4k = get_hr("eyelash")
    eb_4k = get_hr("eyebrow")
    ears_4k = get_hr("ears")
    earwear_4k = get_hr("earwear")
    hr_nose = get_hr("nose")
    hr_mouth = get_hr("mouth")
    hr_headwear = get_hr("headwear")

    # Estimate head_cx cleanly from HR:face & HR:irides
    f_ys, f_xs = np.where(face_4k[:, :, 3] > 120)
    head_cx = float(np.mean(f_xs))
    head_top_y = float(f_ys.min())
    chin_y = float(f_ys.max())
    head_cy = 0.5 * (head_top_y + chin_y)

    eye_layers, eye_lm, hl_is_fallback = _extract_polish_eyes_from_seethrough(
        ew_4k, ir_4k, el_4k, eb_4k, face_4k, head_cx, s
    )
    head_cx = 0.5 * (eye_lm["l"]["iris_center"][0] + eye_lm["r"]["iris_center"][0])
    eye_y = 0.5 * (eye_lm["l"]["iris_center"][1] + eye_lm["r"]["iris_center"][1])
    eye_sep = abs(eye_lm["r"]["iris_center"][0] - eye_lm["l"]["iris_center"][0])
    fh_row_xs = np.where(face_4k[max(0, int(eye_y - eye_sep * 0.40)), :, 3] > 120)[0]
    head_half_w = 0.5 * float(fh_row_xs[-1] - fh_row_xs[0]) if len(fh_row_xs) > 20 else eye_sep * 0.95

    mouth_closed, mouth_open, nose, lm_mn = _extract_crisp_mouth_and_nose(
        master_4k, face_4k, hr_mouth, hr_nose, eye_lm, proj, s
    )

    # 1b. Universal Face Part Polishing (ZERO white halos + genuinely ROUND smooth-oval irises!)
    face_kit_in = {
        "face_base": face_4k,
        "mouth_open": mouth_open,
        "mouth_closed": mouth_closed,
        "nose": nose,
        "eye_l_lash_upper": eye_layers["eye_l_lash_upper"],
        "eye_r_lash_upper": eye_layers["eye_r_lash_upper"],
        "eye_l_lash_lower": eye_layers["eye_l_lash_lower"],
        "eye_r_lash_lower": eye_layers["eye_r_lash_lower"],
        "eye_l_iris": eye_layers["eye_l_iris"],
        "eye_r_iris": eye_layers["eye_r_iris"],
    }
    polished_face, polish_metrics = polish_seethrough_face_kit(
        face_kit_in,
        landmarks={"head": {"chin_y": chin_y}, "eyes": eye_lm, "eye_y": eye_y},
        s=s,
    )
    face_4k = polished_face["face_base"]
    mouth_open = polished_face["mouth_open"]
    mouth_closed = polished_face["mouth_closed"]
    nose = polished_face["nose"]
    for k in (
        "eye_l_lash_upper", "eye_r_lash_upper",
        "eye_l_lash_lower", "eye_r_lash_lower",
        "eye_l_iris", "eye_r_iris",
    ):
        eye_layers[k] = polished_face[k]

    # Sync eye landmarks with reconstructed smooth-oval eyeball geometry
    for side in ("l", "r"):
        ir_m = polish_metrics.get("layers", {}).get(f"eye_{side}_iris", {})
        if ir_m.get("status") == "ok":
            eye_lm[side]["iris_center"] = [float(ir_m["center"][0]), float(ir_m["center"][1])]
            eye_lm[side]["iris_radius"] = float(ir_m["iris_radius"])
            eye_lm[side]["iris_rx"] = float(ir_m["rx"])
            eye_lm[side]["iris_ry"] = float(ir_m["ry"])
            print(
                f"  Polished round eye_{side}_iris: {ir_m['orig_size']} -> {ir_m['new_size']} "
                f"(aspect={ir_m['aspect_ratio']}, circ {ir_m['circularity_before']:.3f} -> {ir_m['circularity_after']:.3f}, "
                f"pale_rim {ir_m['pale_rim_before']} -> {ir_m['pale_rim_after']})"
            )
    head_cx = 0.5 * (eye_lm["l"]["iris_center"][0] + eye_lm["r"]["iris_center"][0])
    eye_y = 0.5 * (eye_lm["l"]["iris_center"][1] + eye_lm["r"]["iris_center"][1])
    eye_sep = abs(eye_lm["r"]["iris_center"][0] - eye_lm["l"]["iris_center"][0])

    # Log face/mouth/lash zero-halo summary
    for dk in ("face_base", "mouth_open", "mouth_closed", "eye_l_lash_upper", "eye_r_lash_upper", "eye_l_lash_lower", "eye_r_lash_lower"):
        dm = polish_metrics.get("layers", {}).get(dk)
        if dm and "before" in dm and "after" in dm:
            print(
                f"  Defringed {dk:16s}: pale_semi {dm['before']['pale_semi_px']:4d} -> {dm['after']['pale_semi_px']:4d} "
                f"(p90_lum {dm['before']['p90_semi_lum']:5.1f} -> {dm['after']['p90_semi_lum']:5.1f})"
            )

    # 1c. Sample Character Palette & Apply Palette-Adaptive 4K Templates (auto fallback OR explicit --use-templates)
    auto_tpl, tpl_overrides = _parse_template_overrides(use_templates)
    palette = sample_character_palette(
        master_4k,
        face_4k,
        eye_layers["eye_l_iris"],
        eye_layers["eye_l_lash_upper"],
        mouth_open_rgba=mouth_open if int(np.sum(mouth_open[:, :, 3] > 160)) >= 60 else None,
        sclera_rgba=eye_layers["eye_l_sclera"],
    )
    templates_applied: list[str] = []

    if "face_base" in tpl_overrides:
        face_4k = generate_face_base_template(H, W, head_cx, head_top_y, chin_y, head_half_w, palette, s=s)
        templates_applied.append("face_base")

    if "sclera" in tpl_overrides:
        for side in ("l", "r"):
            el_s = eye_lm[side]
            eye_layers[f"eye_{side}_sclera"] = generate_sclera_template(
                H, W, el_s["sclera_center"], el_s["sclera_half_w"], el_s["sclera_half_h"],
                style=sclera_style, shadow_rgb=palette["sclera_shadow"], s=s,
            )
            templates_applied.append(f"eye_{side}_sclera")

    if "iris" in tpl_overrides:
        for side in ("l", "r"):
            el_s = eye_lm[side]
            rx_t = float(el_s.get("iris_rx", el_s["iris_radius"]))
            ry_t = float(el_s.get("iris_ry", el_s["iris_radius"] * 1.05))
            eye_layers[f"eye_{side}_iris"] = generate_round_iris_template(
                H, W, el_s["iris_center"], rx_t, ry_t, palette, style=iris_style,
            )
            templates_applied.append(f"eye_{side}_iris")

    for side in ("l", "r"):
        if ("highlights" in tpl_overrides) or (auto_tpl and hl_is_fallback.get(side, False)):
            el_s = eye_lm[side]
            rx_t = float(el_s.get("iris_rx", el_s["iris_radius"]))
            ry_t = float(el_s.get("iris_ry", el_s["iris_radius"] * 1.05))
            eye_layers[f"eye_{side}_highlight"] = generate_highlight_template(
                H, W, el_s["iris_center"], rx_t, ry_t, style=highlight_style,
            )
            templates_applied.append(f"eye_{side}_highlight({highlight_style})")

    noisy_nose, nose_diag = _is_noisy_nose(nose, s)
    if ("nose" in tpl_overrides) or (auto_tpl and noisy_nose):
        nose = generate_nose_template(H, W, lm_mn["nose"], palette, s=s, style=nose_style)
        templates_applied.append(f"nose({nose_style}: {nose_diag})")

    mo_empty = int(np.sum(mouth_open[:, :, 3] > 120)) < 40
    if ("mouth_open" in tpl_overrides) or (auto_tpl and mo_empty):
        mouth_open = generate_mouth_open_template(
            H, W, lm_mn["mouth_open_center"], lm_mn["mouth_open_size"][0], lm_mn["mouth_open_size"][1],
            palette, style=mouth_open_style,
        )
        templates_applied.append(f"mouth_open({mouth_open_style})")

    mc_empty = int(np.sum(mouth_closed[:, :, 3] > 60)) < 20
    if ("mouth_closed" in tpl_overrides) or (auto_tpl and mc_empty):
        mouth_closed = generate_mouth_closed_template(
            H, W, lm_mn["mouth_closed_center"], lm_mn["mouth_open_size"][0],
            palette, style=mouth_closed_style,
        )
        templates_applied.append(f"mouth_closed({mouth_closed_style})")

    if templates_applied:
        print(f"  Applied 4K palette-adaptive templates: {', '.join(templates_applied)}")

    ear_l_rgba, ear_r_rgba, ear_meta = _extend_ears_with_tuck(ears_4k, earwear_4k, face_4k, head_cx, s)

    # 2. Load Stage-1 Macro Body, Neck, Front Hair, Back Hair!
    front_hair_4k = get_s1("front hair")
    back_hair_4k = get_s1("back hair")
    neck_4k = get_s1("neck")

    # Assemble complete crisp `body` (legwear -> bottomwear -> handwear L/R -> topwear -> neckwear -> objects)
    body_4k = np.zeros((H, W, 4), dtype=np.uint8)
    for btag in ("tail", "wings", "legwear", "footwear", "bottomwear", "handwear", "topwear", "neckwear", "objects"):
        part_b = get_s1(btag)
        if np.any(part_b[:, :, 3] > 10):
            body_4k = alpha_composite(body_4k, part_b)

    # Restore any small lower-body detail missed by Stage 1 (e.g. thin devil tail in master_4k!)
    union_cov = np.maximum.reduce([body_4k[:, :, 3], back_hair_4k[:, :, 3], front_hair_4k[:, :, 3], face_4k[:, :, 3], neck_4k[:, :, 3]])
    yy, xx = np.mgrid[0:H, 0:W]
    missed_tail = (master_4k[:, :, 3] > 35) & (union_cov < 25) & (yy > H * 0.72)
    if np.sum(missed_tail) > 150:
        mt_dil = cv2.dilate(missed_tail.astype(np.uint8), np.ones((11, 11), np.uint8), iterations=1)
        tail_rgba = np.zeros((H, W, 4), dtype=np.uint8)
        tail_rgba[mt_dil > 0] = master_4k[mt_dil > 0]
        body_4k = alpha_composite(tail_rgba, body_4k)  # Place behind legs/shorts!
        print(f"  Restored missed lower-body detail (devil tail) from 4K master: {int(np.sum(missed_tail))} px")

    # Find collar_y cleanly from topwear/body top near head_cx
    col_x = int(round(head_cx))
    b_ys_c = np.where(body_4k[:, max(0, col_x - 30):min(W, col_x + 30), 3] > 120)[0]
    collar_y = float(b_ys_c.min()) if len(b_ys_c) > 10 else (chin_y + 35.0 * s)

    # 3. Unclip 4K Headwear (e.g., Conductor Cap) & Brighten Cap-Shadowed Front Hair Crown!
    has_headwear = np.sum(hr_headwear[:, :, 3] > 40) > 1500
    headwear_4k = None
    if has_headwear:
        headwear_4k = _unclip_headwear_4k(hr_headwear, master_4k, front_hair_4k, back_hair_4k, [hx1, hy1, hx2, hy2], head_cx, eye_y)
        front_hair_4k = _brighten_cap_shadow_on_hair(front_hair_4k, headwear_4k, eye_y)
        # Save clean unclipped 4K headwear peel for add_expression.py!
        hw_peel_path = proj / "peels" / "extra_headwear_4k.png"
        Image.fromarray(headwear_4k, "RGBA").save(hw_peel_path)
        print(f"  Saved unclipped 4K headwear -> {hw_peel_path}")

    # 4. Character-Structured 11-Layer Hair Sub-Segmentation + Missing-Tip Recovery + Diff Audit!
    audit_diff_path = out_dir / "hair_tip_diff_audit.png"
    (
        front_hair_layers,
        back_hair_layers,
        bangs_combined_rgba,
        side_hair_paths,
        hair_meta,
        z_overrides,
        hair_audit,
    ) = segment_hair_structured(
        front_hair_4k,
        back_hair_4k,
        head_cx,
        head_top_y,
        eye_y,
        eye_sep,
        head_half_w,
        scale=s,
        master_rgba=master_4k,
        audit_diff_out_path=audit_diff_path,
    )
    bangs_shadow_rgba = generate_bangs_shadow(bangs_combined_rgba, head_cx, head_top_y, eye_y, head_half_w, scale=s)

    # 5. Optional Floating 4K Halo (lifted cleanly above headwear!)
    halo_path = proj / "peels" / "halo_4k.png"
    halo_4k = None
    if halo_path.exists():
        h_raw = np.array(Image.open(halo_path).convert("RGBA"))
        if lift_halo_px > 0:
            shifted = np.zeros_like(h_raw)
            shifted[:-lift_halo_px, :] = h_raw[lift_halo_px:, :]
            h_raw = shifted
            print(f"  Lifted 4K floating halo upward by {lift_halo_px}px for clean air gap above headwear")
        halo_4k = h_raw

    # Assemble all canonical 4K Live2D layers with character-structural Z-overrides!
    def _z(layer_id: str, default_z: int) -> int:
        return int(z_overrides.get(layer_id, default_z))

    layers_ordered = [
        ("back_hair_veil", _z("back_hair_veil", 10), back_hair_layers["back_hair_veil"]),
        ("back_hair_l", _z("back_hair_l", 12), back_hair_layers["back_hair_l"]),
        ("back_hair_r", _z("back_hair_r", 13), back_hair_layers["back_hair_r"]),
        ("neck", 20, neck_4k),
        ("body", 25, body_4k),
        ("ear_l", 30, ear_l_rgba),
        ("ear_r", 31, ear_r_rgba),
        ("face_base", 40, face_4k),
        ("bangs_shadow", 42, bangs_shadow_rgba),
        ("eye_l_sclera", 45, eye_layers["eye_l_sclera"]),
        ("eye_r_sclera", 46, eye_layers["eye_r_sclera"]),
        ("eye_l_iris", 50, eye_layers["eye_l_iris"]),
        ("eye_r_iris", 51, eye_layers["eye_r_iris"]),
        ("eye_l_highlight", 52, eye_layers["eye_l_highlight"]),
        ("eye_r_highlight", 53, eye_layers["eye_r_highlight"]),
        ("eye_l_lash_lower", 54, eye_layers["eye_l_lash_lower"]),
        ("eye_r_lash_lower", 55, eye_layers["eye_r_lash_lower"]),
        ("eye_l_lash_upper", 56, eye_layers["eye_l_lash_upper"]),
        ("eye_r_lash_upper", 57, eye_layers["eye_r_lash_upper"]),
        ("mouth_open", 58, mouth_open),
        ("mouth_closed", 59, mouth_closed),
        ("nose", 60, nose),
        ("hair_crown", _z("hair_crown", 72), front_hair_layers["hair_crown"]),
        ("bangs_outer_l", _z("bangs_outer_l", 75), front_hair_layers["bangs_outer_l"]),
        ("bangs_outer_r", _z("bangs_outer_r", 76), front_hair_layers["bangs_outer_r"]),
        ("bangs_inner_l", _z("bangs_inner_l", 77), front_hair_layers["bangs_inner_l"]),
        ("bangs_inner_r", _z("bangs_inner_r", 78), front_hair_layers["bangs_inner_r"]),
        ("side_hair_l", _z("side_hair_l", 80), front_hair_layers["side_hair_l"]),
        ("side_hair_r", _z("side_hair_r", 81), front_hair_layers["side_hair_r"]),
        ("bangs_center", _z("bangs_center", 82), front_hair_layers["bangs_center"]),
        ("brow_l", 83, eye_layers["brow_l"]),
        ("brow_r", 84, eye_layers["brow_r"]),
    ]
    if halo_4k is not None:
        layers_ordered.append(("halo", 85, halo_4k))
    layers_ordered.sort(key=lambda item: item[1])

    manifest = {
        "canvas_size": [W, H],
        "resolution_scale": round(s, 3),
        "key_mode": "seethrough_v3",
        "layers": [],
    }
    recomp = np.zeros((H, W, 4), dtype=np.uint8)
    face_a_m = face_4k[:, :, 3:4].astype(np.float32) / 255.0
    scl_l_m = eye_layers["eye_l_sclera"][:, :, 3:4].astype(np.float32) / 255.0
    scl_r_m = eye_layers["eye_r_sclera"][:, :, 3:4].astype(np.float32) / 255.0

    for name, z_order, rgba in layers_ordered:
        bbox, sz = _save_cropped_layer(rgba, out_dir / f"{name}.png", pad=int(round(4 * s)))
        manifest["layers"].append({
            "id": name, "file": f"{name}.png", "z": z_order, "bbox": bbox, "size": sz,
        })
        if name != "mouth_open":
            draw_rgba = rgba
            if name == "bangs_shadow":
                draw_rgba = rgba.copy()
                draw_rgba[:, :, 3] = np.clip(rgba[:, :, 3].astype(np.float32) * face_a_m[:, :, 0], 0, 255).astype(np.uint8)
            elif name in ("eye_l_iris", "eye_l_highlight"):
                draw_rgba = rgba.copy()
                draw_rgba[:, :, 3] = np.clip(rgba[:, :, 3].astype(np.float32) * scl_l_m[:, :, 0], 0, 255).astype(np.uint8)
            elif name in ("eye_r_iris", "eye_r_highlight"):
                draw_rgba = rgba.copy()
                draw_rgba[:, :, 3] = np.clip(rgba[:, :, 3].astype(np.float32) * scl_r_m[:, :, 0], 0, 255).astype(np.uint8)
            recomp = alpha_composite(recomp, draw_rgba)

    # Also render recomposite WITH headwear on top for visual check!
    recomp_with_cap = alpha_composite(recomp, headwear_4k) if headwear_4k is not None else recomp

    lm_master = {
        "canvas_size": [W, H],
        "resolution_scale": round(s, 3),
        "key_mode": "seethrough_v3",
        "eyes": eye_lm,
        "nose": lm_mn["nose"],
        "mouth_closed_center": lm_mn["mouth_closed_center"],
        "mouth_open_center": lm_mn["mouth_open_center"],
        "mouth_open_size": lm_mn["mouth_open_size"],
        "head": {
            "center": [head_cx, head_cy],
            "pivot": [head_cx, chin_y - 6.0 * s],
            "top_y": head_top_y,
            "chin_y": chin_y,
            "half_w": head_half_w,
        },
        "ears": ear_meta,
        "neck": {"pivot": [head_cx, collar_y + 4.0 * s], "collar_y": collar_y},
        "body": {"pivot": [head_cx, float(H * 0.92)], "chest_y": float(collar_y + 115.0 * s)},
        "side_hair": side_hair_paths,
        "hair": hair_meta,
        "hair_audit": hair_audit,
        "palette": {k: list(v) for k, v in palette.items()},
        "templates_applied": templates_applied,
        "face_polish": polish_metrics,
        "bangs_pivot": [head_cx, hair_meta["crown_root_y"]],
        "back_hair_pivot": [head_cx, head_top_y + 60.0 * s],
    }
    if halo_4k is not None:
        hys, hxs = np.where(halo_4k[:, :, 3] > 20)
        if len(hxs) > 10:
            lm_master["halo"] = {
                "center": [float(np.mean(hxs)), float(np.mean(hys))],
                "bbox": [int(hxs.min()), int(hys.min()), int(hxs.max()), int(hys.max())],
            }

    with open(out_dir / "layers_manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    with open(out_dir / "landmarks.json", "w", encoding="utf-8") as f:
        json.dump(lm_master, f, indent=2)

    # Visual QA Images (recomposed_check.png + contact_sheet.png + landmarks_debug.png)
    bg_check = np.zeros((H, W, 3), dtype=np.uint8)
    tile = int(round(24 * s))
    c_grid = ((yy // tile) + (xx // tile)) % 2
    bg_check[c_grid == 0] = [44, 48, 58]
    bg_check[c_grid == 1] = [56, 61, 74]

    def on_checker(rgba_img):
        a = rgba_img[:, :, 3:4].astype(np.float32) / 255.0
        return np.clip(rgba_img[:, :, :3].astype(np.float32) * a + bg_check.astype(np.float32) * (1.0 - a), 0, 255).astype(np.uint8)

    master_with_halo = alpha_composite(master_4k, halo_4k) if halo_4k is not None else master_4k
    trio = np.hstack([on_checker(master_with_halo), on_checker(recomp_with_cap), on_checker(recomp)])
    trio_im = Image.fromarray(trio)
    sc_p = 1800.0 / trio_im.height
    trio_im.resize((int(round(trio_im.width * sc_p)), 1800), Image.Resampling.LANCZOS).save(out_dir / "recomposed_check.png")

    cols = 6
    sheet_items = list(layers_ordered)
    if headwear_4k is not None:
        sheet_items.append(("extra_headwear_4k", 84, headwear_4k))
    rows = math.ceil(len(sheet_items) / cols)
    cell = 280
    sheet = Image.new("RGB", (cols * cell, rows * cell), (36, 40, 48))
    draw = ImageDraw.Draw(sheet)
    for idx, (name, z_order, rgba_arr) in enumerate(sheet_items):
        r, c = idx // cols, idx % cols
        ox, oy = c * cell, r * cell
        for ty in range(0, cell - 24, 16):
            for tx in range(0, cell, 16):
                col = (48, 52, 62) if ((tx // 16 + ty // 16) % 2 == 0) else (60, 65, 78)
                draw.rectangle([ox + tx, oy + ty, ox + min(tx + 16, cell), oy + min(ty + 16, cell - 24)], fill=col)
        ys_i, xs_i = np.where(rgba_arr[:, :, 3] > 3)
        if len(xs_i) > 0:
            crop_im = Image.fromarray(rgba_arr[ys_i.min():ys_i.max() + 1, xs_i.min():xs_i.max() + 1], "RGBA")
            pw, ph = crop_im.size
            sc_c = min((cell - 16) / max(pw, 1), (cell - 38) / max(ph, 1))
            nw, nh = max(1, int(pw * sc_c)), max(1, int(ph * sc_c))
            part_res = crop_im.resize((nw, nh), Image.Resampling.LANCZOS)
            sheet.paste(part_res, (ox + (cell - nw) // 2, oy + (cell - 24 - nh) // 2), part_res)
        draw.rectangle([ox, oy + cell - 24, ox + cell, oy + cell], fill=(24, 27, 34))
        draw.text((ox + 8, oy + cell - 18), f"Z{z_order} {name}", fill=(228, 232, 240))
    sheet.save(out_dir / "contact_sheet.png")

    lm_im = Image.fromarray(on_checker(recomp_with_cap))
    ld = ImageDraw.Draw(lm_im)
    lw2, lw3 = max(2, int(round(2 * s))), max(3, int(round(3 * s)))
    r4, r5, r6, r8 = int(round(4 * s)), int(round(5 * s)), int(round(6 * s)), int(round(8 * s))
    for sk in ("l", "r"):
        e = lm_master["eyes"][sk]
        ic, ir = e["iris_center"], e["iris_radius"]
        ld.ellipse([ic[0] - ir, ic[1] - ir, ic[0] + ir, ic[1] + ir], outline=(0, 255, 180), width=lw2)
        sc = e["sclera_center"]
        ld.rectangle([sc[0] - e["sclera_half_w"], sc[1] - e["sclera_half_h"], sc[0] + e["sclera_half_w"], sc[1] + e["sclera_half_h"]], outline=(255, 220, 0), width=lw2)
        ep = lm_master["ears"][sk]["pivot"]
        ld.ellipse([ep[0] - r5, ep[1] - r5, ep[0] + r5, ep[1] + r5], fill=(255, 165, 0))
    nc = lm_master["nose"]
    ld.ellipse([nc[0] - r4, nc[1] - r4, nc[0] + r4, nc[1] + r4], fill=(255, 80, 180))
    mc = lm_master["mouth_closed_center"]
    ld.ellipse([mc[0] - r6, mc[1] - r6, mc[0] + r6, mc[1] + r6], outline=(255, 90, 90), width=lw2)
    hp = lm_master["head"]["pivot"]
    ld.ellipse([hp[0] - r6, hp[1] - r6, hp[0] + r6, hp[1] + r6], fill=(80, 200, 255))
    npiv = lm_master["neck"]["pivot"]
    ld.ellipse([npiv[0] - r5, npiv[1] - r5, npiv[0] + r5, npiv[1] + r5], fill=(255, 215, 0))
    for sk in ("l", "r"):
        p = lm_master["side_hair"][sk]
        ld.line([tuple(p["root"]), tuple(p["tip"])], fill=(160, 255, 80), width=lw3)
    if "halo" in lm_master:
        hc = lm_master["halo"]["center"]
        ld.ellipse([hc[0] - r8, hc[1] - r8, hc[0] + r8, hc[1] + r8], outline=(0, 230, 255), width=lw3)
    sc_l = 1800.0 / lm_im.height
    lm_im.resize((int(round(lm_im.width * sc_l)), 1800), Image.Resampling.LANCZOS).save(out_dir / "landmarks_debug.png")

    try:
        from defringe_layers import defringe_project
        df_res = defringe_project(proj, only_active=True)
        tot_h = sum(v["ink_halo_px"] for v in df_res.values())
        tot_d = sum(v["despill_px"] for v in df_res.values())
        print(f"  Auto-defringed exterior white halos & chroma spill: ink_halo={tot_h}, despill={tot_d}")
    except Exception as exc:
        print(f"  [warn] auto-defringe skipped: {exc}")

    print(
        f"SUCCESS: Built {len(layers_ordered)} 4K Live2D layers from see-through V3 -> {out_dir} "
        f"(hair_cov={hair_audit['combined_coverage_pct']:.3f}%, diff_audit={audit_diff_path})"
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Convert see-through V3 outputs -> 4K Live2D layers")
    ap.add_argument("project_dir", help="Project folder containing seethrough/seethrough_meta.json")
    ap.add_argument("--lift-halo", type=int, default=58, help="Upward lift (px at 4K) for peels/halo_4k.png")
    ap.add_argument(
        "--use-templates",
        nargs="?",
        const="all",
        default="auto",
        help="Palette-adaptive 4K templates mode: 'auto' (default fallback for noisy nose/highlights/mouth), 'all', 'none', or comma-separated list (face_base,sclera,iris,highlights,mouth_open,mouth_closed,nose)",
    )
    ap.add_argument("--highlight-style", default="twin_dot", choices=["twin_dot", "star_crescent", "soft_orb"])
    ap.add_argument("--nose-style", default="anime_tick", choices=["anime_tick", "dot", "shadow_wedge"])
    ap.add_argument("--mouth-open-style", default="cheerful_anime", choices=["cheerful_anime", "cat_open", "round_o", "happy_wide"])
    ap.add_argument("--mouth-closed-style", default="cat_smile", choices=["cat_smile", "gentle_smile", "neutral"])
    ap.add_argument("--iris-style", default="jewel_anime", choices=["jewel_anime", "cat_slit", "soft_round"])
    ap.add_argument("--sclera-style", default="anime_smug", choices=["anime_smug", "almond", "round"])
    args = ap.parse_args()
    convert_seethrough_project(
        args.project_dir,
        lift_halo_px=args.lift_halo,
        use_templates=args.use_templates,
        highlight_style=args.highlight_style,
        nose_style=args.nose_style,
        mouth_open_style=args.mouth_open_style,
        mouth_closed_style=args.mouth_closed_style,
        iris_style=args.iris_style,
        sclera_style=args.sclera_style,
    )
