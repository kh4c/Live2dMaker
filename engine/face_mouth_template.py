"""
Live2dMaker Palette-Adapted 4K Face & Analytic-SDF / 5-Layer Mouth Template.

Uses the normalized 184-vertex face silhouette and 3x3 (Yaw x Pitch) deformation template
(engine/templates/standard_face_mouth_warp.json) and the measured analytic SDF mouth vowel
spec (engine/templates/standard_mouth_vowels.json), re-rendered at native 4K resolution in
ANY target character's own sampled skin, blush, ink, and mouth palette:

  - face_base       (Z=40): Crisp smooth anime face silhouette in character's skin + blush + zero-halo warm mauve-ink jawline (with subtle cute chin proportion alignment)
  - mouth_cavity    (Z=58): Smooth rounded anime A-cavity coral-pink gradient (also hosts the WebGL2 Analytic SDF mouth quad!)
  - mouth_tongue    (Z=59): Soft pastel pink dome tongue (clipped to mouth_cavity for PSD/Cubism export)
  - mouth_teeth     (Z=60): Crisp creamy-white anime upper teeth bar + optional subtle cute fang (clipped to mouth_cavity)
  - mouth_lip_lower (Z=61): Delicate thin warm rose-mauve lower lip curve hugging exact lower rim of mouth_cavity
  - mouth_lip_upper (Z=62): Continuous soft warm rose-brown upper lip curve wrapping smoothly around upper rim & corners (ZERO flat mustache bar!)
  - mouth_closed          : Gently curved `◡` closed smile (for PSD/legacy fallback fidelity)
  - mouth_open            : Full composited 4K `A` mouth (for PSD/legacy fallback fidelity)
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw

ENGINE_DIR = Path(__file__).resolve().parent
WARP_TEMPLATE_PATH = ENGINE_DIR / "templates" / "standard_face_mouth_warp.json"
VOWELS_TEMPLATE_PATH = ENGINE_DIR / "templates" / "standard_mouth_vowels.json"


def load_face_warp_template() -> dict[str, Any]:
    if not WARP_TEMPLATE_PATH.exists():
        raise FileNotFoundError(
            f"Missing 3x3 face warp template: {WARP_TEMPLATE_PATH}"
        )
    return json.loads(WARP_TEMPLATE_PATH.read_text(encoding="utf-8"))


def load_mouth_vowels_template() -> dict[str, Any]:
    if not VOWELS_TEMPLATE_PATH.exists():
        raise FileNotFoundError(
            f"Missing mouth vowel template: {VOWELS_TEMPLATE_PATH}"
        )
    return json.loads(VOWELS_TEMPLATE_PATH.read_text(encoding="utf-8"))


def _bleed_rgb(rgba: np.ndarray, radius: int = 8) -> np.ndarray:
    """Straight-alpha RGB bleed into transparent pixels so WebGL bilinear sampling never gets dark/white fringes."""
    out = rgba.copy()
    alpha = out[:, :, 3]
    fg = alpha > 16
    if not np.any(fg) or np.all(fg):
        return out
    rgb = out[:, :, :3].astype(np.float32)
    mask = fg.astype(np.float32)
    for _ in range(radius):
        k = np.ones((3, 3), dtype=np.float32)
        num = cv2.filter2D(rgb * mask[:, :, None], -1, k)
        den = cv2.filter2D(mask, -1, k)
        fill = (mask < 0.5) & (den > 1e-4)
        if not np.any(fill):
            break
        rgb[fill] = num[fill] / den[fill, None]
        mask[fill] = 1.0
    out[:, :, :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    return out


def refine_head_chin_landmark(
    landmarks: dict[str, Any],
    target_eye_chin_ratio: float = 0.980,
    min_trim_frac: float = 0.030,
    max_trim_frac: float = 0.058,
) -> float:
    """
    Subtly refine chin_y (~3.5-5.8% shorter face height when eye->chin / eye_sep exceeds the standard
    cute 0.964 proportion) while staying faithful to the target character's face.
    Idempotent: records landmarks['head']['chin_y_orig'] on first run so repeated calls never double-trim.
    Returns the refined chin_y.
    """
    head = landmarks.get("head", {})
    top_y = float(head.get("top_y", 484.0))
    orig_chin_y = float(head.get("chin_y_orig", head.get("chin_y", 1106.0)))
    head["chin_y_orig"] = round(orig_chin_y, 2)

    eyes = landmarks.get("eyes", {})
    if "l" in eyes and "r" in eyes:
        el = eyes["l"].get("iris_center") or eyes["l"].get("sclera_center")
        er = eyes["r"].get("iris_center") or eyes["r"].get("sclera_center")
        if el and er:
            eye_y = 0.5 * (float(el[1]) + float(er[1]))
            eye_sep = max(20.0, abs(float(er[0]) - float(el[0])))
            cur_ratio = (orig_chin_y - eye_y) / eye_sep
            if cur_ratio > target_eye_chin_ratio + 0.015:
                desired_chin = eye_y + target_eye_chin_ratio * eye_sep
                face_h = max(40.0, orig_chin_y - top_y)
                trim_px = orig_chin_y - desired_chin
                trim_px = max(face_h * min_trim_frac, min(face_h * max_trim_frac, trim_px))
                new_chin_y = round(orig_chin_y - trim_px, 2)
                head["chin_y"] = new_chin_y
                if "center" in head and len(head["center"]) >= 2:
                    head["center"] = [head["center"][0], round(0.5 * (top_y + new_chin_y), 2)]
                return new_chin_y

    head["chin_y"] = round(orig_chin_y, 2)
    return orig_chin_y


def sample_face_mouth_palette(
    orig_face_rgba: np.ndarray,
    orig_mouth_open_rgba: np.ndarray | None,
    landmarks: dict[str, Any],
    orig_mouth_closed_rgba: np.ndarray | None = None,
    face_bbox: tuple[int, int, int, int] | None = None,
    has_fang: bool = True,
) -> dict[str, Any]:
    """
    Sample authentic skin base, soft blush, warm mauve-brown jawline ink, soft warm rose-brown lip ink,
    luminous coral-pink cavity gradient, soft pastel-pink tongue, and crisp creamy-white teeth from
    the character's original face & mouth art (supports both full-canvas and cropped face PNGs).
    """
    H, W = orig_face_rgba.shape[:2]
    fa = orig_face_rgba[:, :, 3]
    frgb = orig_face_rgba[:, :, :3]

    canvas_w, canvas_h = landmarks.get("canvas_size", [W, H])
    is_cropped = (W != int(canvas_w)) or (H != int(canvas_h))

    if is_cropped:
        if face_bbox is not None:
            ox, oy = float(face_bbox[0]), float(face_bbox[1])
        else:
            ys_f, xs_f = np.where(fa > 128)
            hc_full = landmarks["head"]["center"]
            top_full = float(landmarks["head"]["top_y"])
            ox = float(hc_full[0]) - (0.5 * (float(xs_f.min()) + float(xs_f.max())) if len(xs_f) else W * 0.5)
            oy = top_full - (float(ys_f.min()) if len(ys_f) else 0.0)
    else:
        ox, oy = 0.0, 0.0

    hc = [float(landmarks["head"]["center"][0]) - ox, float(landmarks["head"]["center"][1]) - oy]
    top_y_l = float(landmarks["head"]["top_y"]) - oy
    chin_y_l = float(landmarks["head"].get("chin_y_orig", landmarks["head"]["chin_y"])) - oy
    hw = max(40.0, float(landmarks["head"]["half_w"]))
    hh = max(50.0, 0.5 * (chin_y_l - top_y_l))

    yy, xx = np.ogrid[:H, :W]
    core_mask = (
        (fa > 220)
        & (np.abs(xx - hc[0]) < hw * 0.55)
        & (yy > hc[1] - hh * 0.30)
        & (yy < hc[1] + hh * 0.72)
    )
    if np.sum(core_mask) < 50:
        core_mask = fa > 200

    skin_px = frgb[core_mask].astype(np.float32)
    lum = 0.299 * skin_px[:, 0] + 0.587 * skin_px[:, 1] + 0.114 * skin_px[:, 2]
    hi_band = skin_px[(lum >= np.percentile(lum, 55)) & (lum <= np.percentile(lum, 92))]
    skin_base = np.median(hi_band, axis=0) if len(hi_band) > 10 else np.array([254.0, 240.0, 238.0])
    skin_base = np.clip(skin_base, [225, 200, 192], [255, 248, 246])

    # Soft rosy cheek blush beneath eyes
    blush_color = np.array([252.0, 198.0, 202.0])
    if "eyes" in landmarks and "l" in landmarks["eyes"] and "r" in landmarks["eyes"]:
        el = [float(landmarks["eyes"]["l"]["sclera_center"][0]) - ox, float(landmarks["eyes"]["l"]["sclera_center"][1]) - oy]
        er = [float(landmarks["eyes"]["r"]["sclera_center"][0]) - ox, float(landmarks["eyes"]["r"]["sclera_center"][1]) - oy]
        sh = float(landmarks["eyes"]["l"].get("sclera_half_h", 40.0))
        cheek_m = (
            (fa > 200)
            & (
                (((xx - el[0]) ** 2 + (yy - (el[1] + sh * 1.45)) ** 2) < (sh * 1.15) ** 2)
                | (((xx - er[0]) ** 2 + (yy - (er[1] + sh * 1.45)) ** 2) < (sh * 1.15) ** 2)
            )
        )
        if np.sum(cheek_m) > 40:
            cpx = frgb[cheek_m].astype(np.float32)
            rosy = cpx[:, 0] - cpx[:, 1]
            top_rosy = cpx[rosy >= np.percentile(rosy, 70)]
            if len(top_rosy) > 10:
                sampled_blush = np.median(top_rosy, axis=0)
                blush_color = 0.62 * sampled_blush + 0.38 * np.array([252.0, 194.0, 198.0])

    # Warm delicate mauve-brown anime jawline ink (avoid harsh charcoal/black!)
    chin_band = (fa > 100) & (yy > chin_y_l - hh * 0.25)
    ink_rgb = np.array([110.0, 76.0, 86.0])
    if np.sum(chin_band) > 30:
        cpx = frgb[chin_band].astype(np.float32)
        clum = 0.299 * cpx[:, 0] + 0.587 * cpx[:, 1] + 0.114 * cpx[:, 2]
        dark_px = cpx[clum <= np.percentile(clum, 10)]
        if len(dark_px) > 10:
            med_dark = np.median(dark_px, axis=0)
            if float(np.mean(med_dark)) < 185.0:
                # Blend softly toward warm anime mauve-brown so jawline is refined & warm, never muddy gray
                warm_ref = np.array([112.0, 78.0, 88.0])
                ink_rgb = np.clip(0.55 * med_dark + 0.45 * warm_ref, [84, 58, 68], [134, 94, 104])

    # Mouth interior coral-pink gradient & bright pastel-pink tongue sampled from character art
    cavity_top = np.array([208.0, 108.0, 122.0])
    cavity_bot = np.array([244.0, 158.0, 170.0])
    tongue_rgb = np.array([255.0, 193.0, 200.0])
    sampled_lip_ink = None

    if orig_mouth_open_rgba is not None and np.sum(orig_mouth_open_rgba[:, :, 3] > 180) > 60:
        ma = orig_mouth_open_rgba[:, :, 3] > 180
        mrgb = orig_mouth_open_rgba[:, :, :3][ma].astype(np.float32)
        mlum = 0.299 * mrgb[:, 0] + 0.587 * mrgb[:, 1] + 0.114 * mrgb[:, 2]

        # Sample dark outline hue from bottom 16% luminance of orig_mouth_open
        dark_edge = mrgb[mlum <= np.percentile(mlum, 16)]
        if len(dark_edge) > 10:
            sampled_lip_ink = np.median(dark_edge, axis=0)

        # Exclude pure white teeth (lum > 240) and dark outline (lum < 95)
        mid = mrgb[(mlum >= 95) & (mlum <= 240)]
        if len(mid) > 30:
            ml2 = 0.299 * mid[:, 0] + 0.587 * mid[:, 1] + 0.114 * mid[:, 2]
            dark_cav = mid[ml2 <= np.percentile(ml2, 28)]
            bright_t = mid[ml2 >= np.percentile(ml2, 70)]
            if len(dark_cav) > 10:
                # Keep warm bright coral-rose anime mouth tone (~#D47282 -> #F5A4B0)
                cavity_top = 0.42 * np.median(dark_cav, axis=0) + 0.58 * np.array([216.0, 118.0, 134.0])
            if len(bright_t) > 10:
                tongue_rgb = 0.65 * np.median(bright_t, axis=0) + 0.35 * np.array([255.0, 193.0, 200.0])
            cavity_bot = 0.34 * cavity_top + 0.66 * tongue_rgb

    if orig_mouth_closed_rgba is not None and np.sum(orig_mouth_closed_rgba[:, :, 3] > 90) > 15:
        mca = orig_mouth_closed_rgba[:, :, 3] > 90
        mcrgb = orig_mouth_closed_rgba[:, :, :3][mca].astype(np.float32)
        mclum = 0.299 * mcrgb[:, 0] + 0.587 * mcrgb[:, 1] + 0.114 * mcrgb[:, 2]
        closed_dark = mcrgb[mclum <= np.percentile(mclum, 25)]
        if len(closed_dark) > 8:
            c_ink = np.median(closed_dark, axis=0)
            sampled_lip_ink = c_ink if sampled_lip_ink is None else (0.55 * sampled_lip_ink + 0.45 * c_ink)

    # Warm delicate rose-brown anime mouth outline ink (NEVER black/charcoal!)
    jf_lip_ref = np.array([142.0, 82.0, 92.0])
    if sampled_lip_ink is not None:
        lip_ink = 0.42 * sampled_lip_ink + 0.58 * jf_lip_ref
    else:
        lip_ink = 0.38 * ink_rgb + 0.62 * jf_lip_ref
    lip_ink = np.clip(lip_ink, [106, 62, 72], [160, 98, 106])
    lip_ink_lower = np.clip(0.58 * lip_ink + 0.42 * cavity_bot, [136, 86, 96], [206, 140, 150])
    tongue_hi = np.minimum(255.0, tongue_rgb + np.array([10.0, 22.0, 24.0]))

    return {
        "skin_base": tuple(int(round(v)) for v in skin_base),
        "blush": tuple(int(round(v)) for v in blush_color),
        "ink": tuple(int(round(v)) for v in ink_rgb),
        "lip_ink": tuple(int(round(v)) for v in lip_ink),
        "lip_ink_lower": tuple(int(round(v)) for v in lip_ink_lower),
        "cavity_top": tuple(int(round(v)) for v in cavity_top),
        "cavity_bot": tuple(int(round(v)) for v in cavity_bot),
        "tongue": tuple(int(round(v)) for v in tongue_rgb),
        "tongue_hi": tuple(int(round(v)) for v in tongue_hi),
        "teeth": (255, 250, 251),
        "teeth_shadow": (236, 214, 220),
        "has_fang": bool(has_fang),
    }


def generate_standard_face_base(
    canvas_size: tuple[int, int],
    landmarks: dict[str, Any],
    palette: dict[str, Any],
    warp_tpl: dict[str, Any],
    res_scale: float = 3.556,
    refine_chin: bool = True,
    target_eye_chin_ratio: float = 0.980,
) -> np.ndarray:
    """
    Generate a crisp 4K anime silhouette face_base painted in the character's own skin,
    soft cheek blush, subtle chin glow, and delicate zero-halo warm mauve-ink lower jawline outline.
    When refine_chin=True, subtly aligns chin_y to the standard cute eye->chin proportion
    (and syncs landmarks['head']['chin_y'] & center so 3x3 head warp stays locked to the silhouette).
    """
    W, H = canvas_size
    if refine_chin:
        refine_head_chin_landmark(landmarks, target_eye_chin_ratio=target_eye_chin_ratio)

    hc = landmarks["head"]["center"]
    cx = float(hc[0])
    top_y = float(landmarks["head"]["top_y"])
    chin_y = float(landmarks["head"]["chin_y"])
    cy = 0.5 * (top_y + chin_y)
    hw = float(landmarks["head"]["half_w"])
    hh = 0.5 * (chin_y - top_y)

    # Render locally at 2x supersampling for razor-crisp anime anti-aliased jawline!
    pad = int(round(48 * res_scale))
    bx0 = max(0, int(math.floor(cx - hw)) - pad)
    by0 = max(0, int(math.floor(top_y)) - pad)
    bx1 = min(W, int(math.ceil(cx + hw)) + pad)
    by1 = min(H, int(math.ceil(chin_y)) + pad)
    bw, bh = bx1 - bx0, by1 - by0

    ss = 2
    sw, sh = bw * ss, bh * ss

    # Map the 184-vertex normalized face silhouette polygon to local 2x coords
    sil_norm = warp_tpl["silhouette_polygon_norm"]
    poly_pts = [
        (
            (cx + pt[0] * hw - bx0) * ss,
            (cy + pt[1] * hh - by0) * ss,
        )
        for pt in sil_norm
    ]

    # 1. Crisp filled face mask
    mask_im = Image.new("L", (sw, sh), 0)
    mdr = ImageDraw.Draw(mask_im)
    mdr.polygon(poly_pts, fill=255)
    mask_f = np.array(mask_im, dtype=np.float32) / 255.0

    # 2. Smooth porcelain skin + subtle chin glow + soft rosy cheek blush
    skin = np.zeros((sh, sw, 3), dtype=np.float32)
    skin[:, :, 0] = palette["skin_base"][0]
    skin[:, :, 1] = palette["skin_base"][1]
    skin[:, :, 2] = palette["skin_base"][2]

    yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
    fx = ((xx / ss + bx0) - cx) / max(hw, 1.0)
    fy = ((yy / ss + by0) - cy) / max(hh, 1.0)

    r_edge = np.clip(np.sqrt((fx * 0.96) ** 2 + (fy * 0.88) ** 2), 0.0, 1.2)
    edge_shade = np.clip((r_edge - 0.68) / 0.34, 0.0, 1.0) ** 1.6
    shade_col = np.array(palette["skin_base"], dtype=np.float32) * np.array([0.965, 0.935, 0.945])
    skin = skin * (1.0 - edge_shade[:, :, None] * 0.44) + shade_col[None, None, :] * (edge_shade[:, :, None] * 0.44)

    # Subtle luminous lower-chin glow
    chin_glow = np.exp(-((fx / 0.56) ** 2 + ((fy - 0.80) / 0.22) ** 2))
    glow_col = np.minimum(255.0, np.array(palette["skin_base"], dtype=np.float32) + np.array([4.0, 4.0, 5.0]))
    skin = skin * (1.0 - chin_glow[:, :, None] * 0.34) + glow_col[None, None, :] * (chin_glow[:, :, None] * 0.34)

    # Soft natural anime cheek blush right below the eyes
    if "eyes" in landmarks and "l" in landmarks["eyes"] and "r" in landmarks["eyes"]:
        el = landmarks["eyes"]["l"]["sclera_center"]
        er = landmarks["eyes"]["r"]["sclera_center"]
        esh = float(landmarks["eyes"]["l"].get("sclera_half_h", 40.0))
        esw = float(landmarks["eyes"]["l"].get("sclera_half_w", 52.0))
        blush_col = np.array(palette["blush"], dtype=np.float32)
        for ex_c, ey_c in [(el[0], el[1] + esh * 1.38), (er[0], er[1] + esh * 1.38)]:
            lx = (xx / ss + bx0 - ex_c) / max(esw * 1.32, 20.0)
            ly = (yy / ss + by0 - ey_c) / max(esh * 0.78, 16.0)
            g = np.exp(-(lx * lx + ly * ly) * 1.45) * 0.34
            skin = skin * (1.0 - g[:, :, None]) + blush_col[None, None, :] * g[:, :, None]

    # 3. Clean zero-halo warm mauve-ink anime jawline & chin outline
    line_im = Image.new("L", (sw, sh), 0)
    ldr = ImageDraw.Draw(line_im)
    line_w = max(2, int(round(1.75 * res_scale * ss * 0.66)))
    ldr.line(poly_pts + [poly_pts[0]], fill=255, width=line_w, joint="curve")
    line_f = np.array(line_im, dtype=np.float32) / 255.0
    # Fade outline cleanly on upper forehead (covered by bangs), crisp & continuous along cheeks and chin
    jaw_weight = np.clip((fy + 0.12) / 0.52, 0.14, 1.0)
    line_a = line_f * jaw_weight * 0.90

    ink = np.array(palette["ink"], dtype=np.float32)
    out_a = np.clip(mask_f + line_a * (1.0 - mask_f), 0.0, 1.0)
    rgb_pre = (skin * mask_f[:, :, None]) * (1.0 - line_a[:, :, None]) + ink[None, None, :] * line_a[:, :, None]
    out_rgb = rgb_pre / np.maximum(out_a[:, :, None], 1e-4)

    # Zero-white-halo guarantee on outer semi-transparent jawline AA pixels:
    # Along cheeks & chin (fy > -0.10), ensure outer semi-transparent pixels carry pure clean ink RGB!
    outer_jaw_aa = (fy > -0.10) & (out_a > 0.01) & (out_a < 0.92) & (line_f > 0.05)
    if np.any(outer_jaw_aa):
        w_ink = np.clip((0.92 - out_a[outer_jaw_aa]) / 0.72, 0.0, 1.0) * jaw_weight[outer_jaw_aa]
        out_rgb[outer_jaw_aa] = (
            out_rgb[outer_jaw_aa] * (1.0 - w_ink[:, None])
            + ink[None, :] * w_ink[:, None]
        )

    rgba_ss = np.dstack([
        np.clip(out_rgb, 0, 255).astype(np.uint8),
        np.clip(out_a * 255.0, 0, 255).astype(np.uint8),
    ])
    rgba_crop = cv2.resize(rgba_ss, (bw, bh), interpolation=cv2.INTER_AREA)

    # Second zero-halo check after 2x->1x downsample along lower jaw semi-transparent border
    crop_a = rgba_crop[:, :, 3]
    crop_fy = ((np.arange(bh, dtype=np.float32) + by0) - cy) / max(hh, 1.0)
    semi_jaw = (crop_fy[:, None] > -0.05) & (crop_a > 8) & (crop_a < 215)
    if np.any(semi_jaw):
        # Clamp semi-transparent jaw fringe away from pale white skin toward warm mauve ink
        cur_c = rgba_crop[:, :, :3][semi_jaw].astype(np.float32)
        cur_lum = 0.299 * cur_c[:, 0] + 0.587 * cur_c[:, 1] + 0.114 * cur_c[:, 2]
        pale = cur_lum > 140.0
        if np.any(pale):
            idx_y, idx_x = np.where(semi_jaw)
            py_idx, px_idx = idx_y[pale], idx_x[pale]
            blend_t = np.clip((215.0 - crop_a[py_idx, px_idx].astype(np.float32)) / 180.0, 0.25, 1.0)
            rgba_crop[py_idx, px_idx, :3] = np.clip(
                cur_c[pale] * (1.0 - blend_t[:, None]) + ink[None, :] * blend_t[:, None],
                0,
                255,
            ).astype(np.uint8)

    rgba_crop = _bleed_rgb(rgba_crop, radius=8)

    full = np.zeros((H, W, 4), dtype=np.uint8)
    full[by0:by1, bx0:bx1] = rgba_crop
    return full


def _eval_open_sdf_grid(
    px: np.ndarray,
    py: np.ndarray,
    W_m: float,
    h_up: float,
    h_dn: float,
    curve: float,
    y_off: float,
    corner_exp: float,
    bean_taper: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Evaluate exact isotropic open-mouth SDF (matching preview_template.html uShaderMode==4).
    Returns (sd, vn, qy) in isotropic mHw units.
    """
    rx = max(W_m, 0.05)
    ry = max(0.5 * (h_up + h_dn), 0.03)
    y_mid = y_off + 0.5 * (h_dn - h_up)
    e = float(np.clip(corner_exp, 1.85, 2.75))

    def field(x_arr: np.ndarray, y_arr: np.ndarray) -> np.ndarray:
        u = np.clip(x_arr / rx, -1.5, 1.5)
        qy_ = (y_arr - y_mid) + curve * (u * u - 0.36)
        ny_ = np.clip(qy_ / ry, -1.3, 1.3)
        t_w = np.clip((ny_ + 0.20) / 1.15, 0.0, 1.0)
        sw_w = t_w * t_w * (3.0 - 2.0 * t_w)
        w_mod = 1.0 - bean_taper * sw_w * 0.22
        t_d = np.clip((0.15 - ny_) / 1.00, 0.0, 1.0)
        sw_d = t_d * t_d * (3.0 - 2.0 * t_d)
        dome = bean_taper * 0.07 * np.exp(-u * u * 3.0) * sw_d * ry
        qx = np.maximum(np.abs(x_arr) / np.maximum(rx * w_mod, 0.04), 1e-5)
        qya = np.maximum(np.abs(qy_ + dome) / ry, 1e-5)
        return np.power(np.power(qx, e) + np.power(qya, e), 1.0 / e) - 1.0

    eps = 0.0025
    f0 = field(px, py)
    gx = (field(px + eps, py) - field(px - eps, py)) / (2.0 * eps)
    gy = (field(px, py + eps) - field(px, py - eps)) / (2.0 * eps)
    sd = f0 / np.maximum(np.hypot(gx, gy), 1e-4)

    u = np.clip(px / rx, -1.3, 1.3)
    qy = (py - y_mid) + curve * (u * u - 0.36)
    vn = np.clip((qy + ry) / max(2.0 * ry, 0.05), 0.0, 1.0)
    return sd, vn, qy


def generate_standard_mouth_kit(
    canvas_size: tuple[int, int],
    landmarks: dict[str, Any],
    palette: dict[str, Any],
    res_scale: float = 3.556,
    has_fang: bool = True,
    vowels_tpl: dict[str, Any] | None = None,
) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
    """
    Generate the upgraded 4K Mouth Kit (PSD/Cubism export fidelity + WebGL2 SDF metadata):
      - mouth_cavity    (Z=58): Smooth rounded anime A-cavity coral-pink gradient
      - mouth_tongue    (Z=59): Soft pastel-pink dome tongue (clipped to mouth_cavity)
      - mouth_teeth     (Z=60): Clean creamy-white upper teeth bar + optional dainty fang (clipped to mouth_cavity)
      - mouth_lip_lower (Z=61): Delicate thin warm-rose lower rim hugging exact rounded lower bowl
      - mouth_lip_upper (Z=62): Continuous soft warm rose-brown upper rim hugging upper arch & rounded corners (NO flat mustache!)
      - mouth_closed          : Gently curved `◡` closed smile (zero halo, clean PSD/fallback export)
      - mouth_open            : Full composited 4K `A` mouth (zero halo, clean PSD/fallback export)
    Exports landmarks['mouth_kit']['palette'] for automatic WebGL2 SDF shader coloring.
    Returns (layers_dict_full_4k, mouth_kit_landmarks).
    """
    if vowels_tpl is None:
        vowels_tpl = load_mouth_vowels_template()

    ref_m = vowels_tpl.get("reference_metrics", {})
    vow = vowels_tpl.get("vowels", {})
    spec_a = vow.get("A", {
        "half_w": 1.00, "h_up": 0.36, "h_dn": 0.68, "curve": 0.05,
        "corner_exp": 2.08, "bean_taper": 0.28, "teeth_frac": 0.18,
        "teeth_vis": 0.78, "tongue_vis": 0.96, "y_off": 0.01,
    })
    spec_cls = vow.get("closed", {
        "half_w": 0.95, "curve": 0.18, "y_off": -0.02,
    })
    stroke_w = float(vowels_tpl.get("outline_thickness", 0.065))

    W, H = canvas_size
    mc_orig = landmarks.get("mouth_closed_center_orig", landmarks["mouth_closed_center"])
    landmarks["mouth_closed_center_orig"] = [round(float(mc_orig[0]), 2), round(float(mc_orig[1]), 2)]
    cx = float(mc_orig[0])

    # Place resting mouth centerline cleanly in the anime sweet-spot (~45.5% from nose to chin)
    nose_y = float(landmarks["nose"][1])
    chin_y = float(landmarks["head"]["chin_y"])
    ideal_cy = nose_y + 0.455 * (chin_y - nose_y)
    cy = 0.35 * float(mc_orig[1]) + 0.65 * ideal_cy

    # Exact petite anime mouth scale (~0.108 * face_hw -> ~25.92px half-width at 4K for hw=240!)
    hw = float(landmarks["head"]["half_w"])
    hw_ratio = float(ref_m.get("mouth_half_w_over_face_hw", 0.108))
    m_hw = max(6.4 * res_scale, min(hw * hw_ratio, 8.8 * res_scale))
    h_up_a = float(spec_a["h_up"])
    h_dn_a = float(spec_a["h_dn"])
    m_open_h = m_hw * (h_up_a + h_dn_a)

    # Local 2x supersampled box generous enough for clean bleed & continuous curved lips
    pad_x = int(round(14 * res_scale))
    pad_y = int(round(12 * res_scale))
    bx0 = max(0, int(math.floor(cx - m_hw * 1.55)) - pad_x)
    bx1 = min(W, int(math.ceil(cx + m_hw * 1.55)) + pad_x)
    by0 = max(0, int(math.floor(cy - m_hw * 1.15)) - pad_y)
    by1 = min(H, int(math.ceil(cy + m_hw * 1.35)) + pad_y)
    bw, bh = bx1 - bx0, by1 - by0
    ss = 2
    sw, sh = bw * ss, bh * ss

    yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
    # Isotropic mHw local coordinates matching preview_template.html uShaderMode==4
    pm_x = ((xx / ss + bx0) - cx) / max(m_hw, 1.0)
    pm_y = ((yy / ss + by0) - cy) / max(m_hw, 1.0)
    aa = 1.15 / max(m_hw * ss, 1.0)

    sd, vn, qy = _eval_open_sdf_grid(
        pm_x,
        pm_y,
        W_m=float(spec_a["half_w"]),
        h_up=h_up_a,
        h_dn=h_dn_a,
        curve=float(spec_a["curve"]),
        y_off=float(spec_a["y_off"]),
        corner_exp=float(spec_a["corner_exp"]),
        bean_taper=float(spec_a["bean_taper"]),
    )

    c_top = np.array(palette["cavity_top"], dtype=np.float32)
    c_bot = np.array(palette["cavity_bot"], dtype=np.float32)
    t_col_base = np.array(palette["tongue"], dtype=np.float32)
    t_hi_base = np.array(palette.get("tongue_hi", np.minimum(255.0, t_col_base + np.array([10.0, 22.0, 24.0]))), dtype=np.float32)
    teeth_c = np.array(palette["teeth"], dtype=np.float32)
    teeth_sh = np.array(palette.get("teeth_shadow", (236, 214, 220)), dtype=np.float32)
    ink_u = np.array(palette["lip_ink"], dtype=np.float32)
    ink_l = np.array(palette.get("lip_ink_lower", 0.60 * ink_u + 0.40 * c_bot), dtype=np.float32)

    ry = 0.5 * (h_up_a + h_dn_a)
    un = np.clip(pm_x / max(float(spec_a["half_w"]), 0.05), -1.3, 1.3)

    def _pack_full(rgb_ss: np.ndarray, a_ss: np.ndarray) -> np.ndarray:
        rgba_ss = np.dstack([
            np.clip(rgb_ss, 0, 255).astype(np.uint8),
            np.clip(a_ss * 255.0, 0, 255).astype(np.uint8),
        ])
        crop = _bleed_rgb(cv2.resize(rgba_ss, (bw, bh), interpolation=cv2.INTER_AREA), radius=6)
        full = np.zeros((H, W, 4), dtype=np.uint8)
        full[by0:by1, bx0:bx1] = crop
        return full

    # =========================================================================
    # 1. mouth_cavity: Smooth rounded coral-pink A cavity
    # =========================================================================
    cav_a = np.clip((-sd + aa) / (2.0 * aa), 0.0, 1.0)
    top_sh = np.clip((0.46 - vn) / 0.46, 0.0, 1.0)
    top_sh = top_sh * top_sh * (3.0 - 2.0 * top_sh)
    depth_w = np.clip(top_sh * 0.84, 0.0, 1.0)
    cav_rgb = c_bot[None, None, :] * (1.0 - depth_w[:, :, None]) + c_top[None, None, :] * depth_w[:, :, None]
    edge_sh = np.clip((np.abs(un) - 0.68) / 0.34, 0.0, 1.0)
    edge_sh = edge_sh * edge_sh * (3.0 - 2.0 * edge_sh) * 0.22
    cav_rgb = cav_rgb * (1.0 - edge_sh[:, :, None]) + (c_top * 0.92)[None, None, :] * edge_sh[:, :, None]
    mouth_cavity = _pack_full(cav_rgb, cav_a)

    # =========================================================================
    # 2. mouth_tongue: Soft pastel-pink rounded dome tongue
    # =========================================================================
    tx = pm_x / max(float(spec_a["half_w"]) * 0.88, 0.08)
    dome_dip = 0.07 * np.exp(-tx * tx * 5.0)
    ty = (qy - (ry * 0.72 + dome_dip * ry)) / max(ry * 0.88, 0.06)
    d_tongue = np.hypot(tx, ty) - 1.0
    t_a_raw = np.clip((0.14 - d_tongue) / 0.28, 0.0, 1.0)
    t_a_raw = t_a_raw * t_a_raw * (3.0 - 2.0 * t_a_raw)
    # Clip cleanly inside extended cavity envelope for crisp PSD composition
    tongue_a = t_a_raw * np.clip((0.12 - sd) / 0.16, 0.0, 1.0)
    t_hl = np.exp(-((tx * 1.1) ** 2 + ((ty + 0.42) * 1.6) ** 2) * 1.8) * 0.45
    tongue_rgb = t_col_base[None, None, :] * (1.0 - t_hl[:, :, None]) + t_hi_base[None, None, :] * t_hl[:, :, None]
    mouth_tongue = _pack_full(tongue_rgb, tongue_a)

    # =========================================================================
    # 3. mouth_teeth: Clean creamy-white upper teeth bar + optional dainty fang
    # =========================================================================
    teeth_frac = float(spec_a.get("teeth_frac", 0.18))
    teeth_h = 2.0 * ry * teeth_frac
    teeth_bot_y = -ry + teeth_h - 0.12 * ry * (un * un)
    if has_fang:
        fang_drop = 0.15 * ry * np.exp(-(((un - 0.42) / 0.12) ** 2))
        teeth_bot_y = teeth_bot_y + fang_drop
    d_teeth = qy - teeth_bot_y
    teeth_a = (
        np.clip((aa * 1.4 - d_teeth) / (2.8 * aa), 0.0, 1.0)
        * np.clip((0.10 - sd) / 0.14, 0.0, 1.0)
        * np.clip((0.96 - np.abs(un)) / 0.10, 0.0, 1.0)
    )
    bot_sh = np.clip((d_teeth + 0.18 * ry) / max(0.18 * ry, 0.02), 0.0, 1.0) * 0.24
    teeth_rgb = teeth_c[None, None, :] * (1.0 - bot_sh[:, :, None]) + teeth_sh[None, None, :] * bot_sh[:, :, None]
    mouth_teeth = _pack_full(teeth_rgb, teeth_a)

    # =========================================================================
    # 4. mouth_lip_upper & mouth_lip_lower: Continuous curved anime lip outline
    #    Wrapping smoothly around the cavity opening (NO disconnected flat mustache bar!)
    # =========================================================================
    vn_w = np.clip((vn - 0.20) / 0.65, 0.0, 1.0)
    vn_w = vn_w * vn_w * (3.0 - 2.0 * vn_w)
    lip_weight = 1.14 * (1.0 - vn_w) + 0.72 * vn_w
    stroke_in = stroke_w * 0.58 * lip_weight
    stroke_out = stroke_w * 0.78 * lip_weight
    outer_m = np.clip((stroke_out + aa - sd) / (2.0 * aa), 0.0, 1.0)
    inner_m = np.clip((-stroke_in + aa - sd) / (2.0 * aa), 0.0, 1.0)
    full_ring = np.clip(outer_m - inner_m, 0.0, 1.0)

    # Partition continuous ring smoothly into upper arch (wraps around corners!) and lower bowl
    split_u = np.clip((0.64 - vn) / 0.24, 0.0, 1.0)
    split_u = split_u * split_u * (3.0 - 2.0 * split_u)
    split_l = 1.0 - split_u

    lip_u_a = full_ring * split_u * 0.94
    lip_l_a = full_ring * split_l * 0.78
    lip_u_rgb = np.broadcast_to(ink_u[None, None, :], (sh, sw, 3)).copy()
    lip_l_rgb = np.broadcast_to(ink_l[None, None, :], (sh, sw, 3)).copy()
    mouth_lip_upper = _pack_full(lip_u_rgb, lip_u_a)
    mouth_lip_lower = _pack_full(lip_l_rgb, lip_l_a)

    # =========================================================================
    # 5. mouth_closed (`◡` gently curved closed smile) & mouth_open (composited A)
    #    for PSD / legacy fallback 100% fidelity!
    # =========================================================================
    w_cls = float(spec_cls.get("half_w", 0.95))
    crv_cls = float(spec_cls.get("curve", 0.18))
    yoff_cls = float(spec_cls.get("y_off", -0.02))
    u_cls = np.clip(pm_x / max(w_cls, 0.05), -1.0, 1.0)
    y_cls_curve = yoff_cls - crv_cls * (u_cls * u_cls - 0.45)
    dydx_cls = -2.0 * crv_cls * u_cls / max(w_cls, 0.05)
    dx_out_cls = np.maximum(np.abs(pm_x) - w_cls, 0.0)
    dy_cls = pm_y - y_cls_curve
    d_cls = np.where(np.abs(pm_x) <= w_cls, np.abs(dy_cls) / np.sqrt(1.0 + dydx_cls * dydx_cls), np.hypot(dx_out_cls, dy_cls))
    taper_u = np.clip((np.abs(u_cls) - 0.32) / 0.68, 0.0, 1.0)
    taper_u = taper_u * taper_u * (3.0 - 2.0 * taper_u)
    cls_half_w = stroke_w * (0.74 * (1.0 - taper_u) + 0.26 * taper_u)
    cls_a = np.clip((cls_half_w + aa - d_cls) / (2.0 * aa), 0.0, 1.0) * 0.92
    mouth_closed = _pack_full(lip_u_rgb, cls_a)

    # Full composited A mouth_open (cavity + tongue + teeth + continuous outline)
    comp_rgb = cav_rgb.copy()
    t_blend = t_a_raw * 0.92
    comp_rgb = comp_rgb * (1.0 - t_blend[:, :, None]) + tongue_rgb * t_blend[:, :, None]
    th_blend = np.clip((aa * 1.4 - d_teeth) / (2.8 * aa), 0.0, 1.0) * float(spec_a.get("teeth_vis", 0.78))
    comp_rgb = comp_rgb * (1.0 - th_blend[:, :, None]) + teeth_rgb * th_blend[:, :, None]
    rim_col = ink_u[None, None, :] * split_u[:, :, None] + ink_l[None, None, :] * split_l[:, :, None]
    rim_str = 0.95 * split_u + 0.80 * split_l
    comp_rgb = comp_rgb * (1.0 - (full_ring * rim_str)[:, :, None]) + rim_col * (full_ring * rim_str)[:, :, None]
    comp_a = np.maximum(cav_a, outer_m * rim_str)
    mouth_open = _pack_full(comp_rgb, comp_a)

    # Compute exact cavity bounds in 4K canvas coords
    cav_y0 = int(round(cy + (float(spec_a["y_off"]) - h_up_a) * m_hw))
    cav_y1 = int(round(cy + (float(spec_a["y_off"]) + h_dn_a) * m_hw))
    corner_v = round(h_up_a / max(h_up_a + h_dn_a, 1e-4), 3)
    lo_lip_y = round(cy + (float(spec_a["y_off"]) + h_dn_a) * m_hw, 2)

    mouth_palette_export = {
        "skin_base": [int(v) for v in palette["skin_base"]],
        "lip_ink": [int(v) for v in palette["lip_ink"]],
        "lip_ink_lower": [int(v) for v in palette["lip_ink_lower"]],
        "cavity_top": [int(v) for v in palette["cavity_top"]],
        "cavity_bot": [int(v) for v in palette["cavity_bot"]],
        "tongue": [int(v) for v in palette["tongue"]],
        "tongue_hi": [int(v) for v in palette["tongue_hi"]],
        "teeth": [int(v) for v in palette["teeth"]],
        "teeth_shadow": [int(v) for v in palette["teeth_shadow"]],
        "has_fang": bool(has_fang),
    }

    mouth_meta = {
        "mode": "standard_layered",
        "sdf_enabled": True,
        "vowels_template": "standard_mouth_vowels.json",
        "center": [round(cx, 2), round(cy, 2)],
        "face_hw": round(hw, 2),
        "half_w": round(m_hw, 2),
        "open_h": round(m_open_h, 2),
        "cavity_y_range": [cav_y0, cav_y1],
        "cavity_corner_v": corner_v,
        "lower_lip_rest_y": lo_lip_y,
        "has_fang": bool(has_fang),
        "palette": mouth_palette_export,
    }

    return {
        "mouth_cavity": mouth_cavity,
        "mouth_tongue": mouth_tongue,
        "mouth_teeth": mouth_teeth,
        "mouth_lip_lower": mouth_lip_lower,
        "mouth_lip_upper": mouth_lip_upper,
        "mouth_closed": mouth_closed,
        "mouth_open": mouth_open,
    }, mouth_meta
