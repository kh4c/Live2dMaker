"""
Live2dMaker - 4K VTuber Standard Auto-Rigger & Atlas Packer.

Reads `layers/layers_manifest.json`, `layers/landmarks.json`, and optional
`layers/extras_manifest.json` (on-demand expression overlays & props added by
the `live2d-express` skill), packs a power-of-two RGBA atlas `rig/texture_00.png`,
and builds `rig/rig_config.json` conforming to the Live2dMaker 4K VTuber Spec:
  - 5-Channel Jelly Eyes per eye (眼眶, 睫毛, 瞳孔, 高光 + 4s 高光待机, 瞳缩放)
  - Bouncy Secondary Mouth Physics (嘴高, 嘴宽) + VBridger mouth shaping
  - Multi-Axis 4-Segment Hair Chains (侧发左/右, 后发x, 前发y) + Clipped Bangs Shadow
  - 2-Stage Physics-Smoothed Head & Upper Body follow-through
  - Built-in Procedural Expressions (.exp3.json ready) + Optional Floating Halo
"""

import colorsys
import json
import sys
from pathlib import Path

from PIL import Image


# ---------------------------------------------------------------------------
# 1. MaxRects Texture Atlas Packer (Power-of-Two RGBA Atlas up to 4096x4096)
# ---------------------------------------------------------------------------

def _pack_maxrects(items: list[tuple[str, Image.Image, int, int]],
                   atlas_w: int, atlas_h: int, pad: int) -> dict | None:
    """Best-Short-Side-Fit MaxRects 2D bin packer with >= `pad` px transparent margin."""
    # Reserve outer `pad` border; each placed item claims (w + pad, h + pad) so every pair
    # of neighboring sprites has >= `pad` px separation (zero mipmap/bilinear bleed!).
    free_rects = [(pad, pad, atlas_w - pad, atlas_h - pad)]
    placements = {}

    for lid, _im, w, h in items:
        rw, rh = w + pad, h + pad
        best_idx = -1
        best_score = None
        for i, (fx, fy, fw, fh) in enumerate(free_rects):
            if rw <= fw and rh <= fh:
                leftover_h = abs(fw - rw)
                leftover_v = abs(fh - rh)
                short_side = min(leftover_h, leftover_v)
                long_side = max(leftover_h, leftover_v)
                score = (short_side, long_side, fy, fx)
                if best_score is None or score < best_score:
                    best_score = score
                    best_idx = i
        if best_idx < 0:
            return None

        px, py, _, _ = free_rects[best_idx]
        placements[lid] = (px, py, w, h)
        px1, py1 = px + rw, py + rh

        # Split all free rects overlapping [px, py, px1, py1]
        new_free = []
        for fx, fy, fw, fh in free_rects:
            fx1, fy1 = fx + fw, fy + fh
            if px >= fx1 or px1 <= fx or py >= fy1 or py1 <= fy:
                new_free.append((fx, fy, fw, fh))
                continue
            if py > fy:
                new_free.append((fx, fy, fw, py - fy))
            if py1 < fy1:
                new_free.append((fx, py1, fw, fy1 - py1))
            if px > fx:
                new_free.append((fx, fy, px - fx, fh))
            if px1 < fx1:
                new_free.append((px1, fy, fx1 - px1, fh))

        # Prune any rect fully contained within another free rect
        pruned = []
        for i, a in enumerate(new_free):
            ax0, ay0, aw, ah = a
            ax1, ay1 = ax0 + aw, ay0 + ah
            if aw <= 0 or ah <= 0:
                continue
            contained = False
            for j, b in enumerate(new_free):
                if i == j:
                    continue
                bx0, by0, bw, bh = b
                if ax0 >= bx0 and ay0 >= by0 and ax1 <= bx0 + bw and ay1 <= by0 + bh:
                    contained = True
                    break
            if not contained:
                pruned.append(a)
        free_rects = pruned

    return placements


def pack_atlas(layer_dir: Path, layers_meta: list[dict], pad: int = 8) -> tuple[Image.Image, dict]:
    try:
        import numpy as np
        from defringe_layers import bleed_transparent_rgb
    except Exception:
        np = None
        bleed_transparent_rgb = None

    items = []
    for info in layers_meta:
        im = Image.open(layer_dir / info["file"]).convert("RGBA")
        if bleed_transparent_rgb is not None and np is not None:
            im = Image.fromarray(bleed_transparent_rgb(np.array(im), bleed_px=6), mode="RGBA")
        items.append((info["id"], im, im.width, im.height))

    items.sort(key=lambda x: (-max(x[2], x[3]), -(x[2] * x[3])))

    candidates = (
        (1024, 1024),
        (2048, 1024),
        (2048, 2048),
        (4096, 2048),
        (4096, 4096),
        (8192, 4096),
        (8192, 8192),
    )
    for atlas_w, atlas_h in candidates:
        placements = _pack_maxrects(items, atlas_w, atlas_h, pad)
        if placements is not None:
            atlas = Image.new("RGBA", (atlas_w, atlas_h), (0, 0, 0, 0))
            uv_map = {}
            for lid, im, w, h in items:
                px, py, pw, ph = placements[lid]
                atlas.paste(im, (px, py))
                uv_map[lid] = {
                    "atlas_rect": [px, py, pw, ph],
                    "uv": [
                        px / atlas_w,
                        py / atlas_h,
                        (px + pw) / atlas_w,
                        (py + ph) / atlas_h,
                    ],
                }
            return atlas, {"atlas_size": [atlas_w, atlas_h], "uv_map": uv_map}

    raise RuntimeError("Layers exceed 8192x8192 atlas capacity")


# ---------------------------------------------------------------------------
# 2. Live2dMaker Canonical Layer Presets
# ---------------------------------------------------------------------------

LAYER_PRESETS = {
    # id: (group, cols, rows, clip_by, head_follow, parallax_x, parallax_y, role)
    "back_hair_veil":   ("Hair",        12, 18, None,           0.45, -0.52, -0.32, "back_hair"),
    "back_hair_l":      ("Hair",         8, 18, None,           0.52, -0.62, -0.36, "back_hair_l"),
    "back_hair_r":      ("Hair",         8, 18, None,           0.52, -0.62, -0.36, "back_hair_r"),
    "neck":             ("Body",         8, 14, None,           0.18,  0.16,  0.12, "neck"),
    "body":             ("Body",        10, 12, None,           0.00,  0.00,  0.00, "body"),
    "ear_l":            ("Head",         4,  6, None,           1.00, -0.18, -0.06, "ear_l"),
    "ear_r":            ("Head",         4,  6, None,           1.00, -0.18, -0.06, "ear_r"),
    "face_base":        ("Head",        14, 14, None,           1.00,  0.35,  0.42, "face"),
    "bangs_shadow":     ("Hair",        10,  8, "face_base",    1.00,  0.96,  0.86, "bangs_shadow"),
    "eye_l_sclera":     ("Eyes",        10,  6, None,           1.00,  0.90,  0.94, "eye_l_sclera"),
    "eye_r_sclera":     ("Eyes",        10,  6, None,           1.00,  0.90,  0.94, "eye_r_sclera"),
    "eye_l_iris":       ("Eyes",         8,  8, "eye_l_sclera", 1.00,  0.90,  0.94, "eye_l_iris"),
    "eye_r_iris":       ("Eyes",         8,  8, "eye_r_sclera", 1.00,  0.90,  0.94, "eye_r_iris"),
    "eye_l_highlight":  ("Eyes",         4,  4, "eye_l_sclera", 1.00,  0.92,  0.95, "eye_l_highlight"),
    "eye_r_highlight":  ("Eyes",         4,  4, "eye_r_sclera", 1.00,  0.92,  0.95, "eye_r_highlight"),
    "eye_l_lash_lower": ("Eyes",        10,  4, None,           1.00,  0.90,  0.94, "eye_l_lash_lower"),
    "eye_r_lash_lower": ("Eyes",        10,  4, None,           1.00,  0.90,  0.94, "eye_r_lash_lower"),
    "eye_l_lash_upper": ("Eyes",        12,  5, None,           1.00,  0.90,  0.94, "eye_l_lash_upper"),
    "eye_r_lash_upper": ("Eyes",        12,  5, None,           1.00,  0.90,  0.94, "eye_r_lash_upper"),
    "mouth_open":       ("Mouth",       10,  8, None,           1.00,  0.85,  0.98, "mouth_open"),
    "mouth_closed":     ("Mouth",       10,  4, None,           1.00,  0.85,  0.98, "mouth_closed"),
    "mouth_cavity":     ("Mouth",       12,  8, None,           1.00,  0.85,  0.98, "mouth_cavity"),
    "mouth_tongue":     ("Mouth",       10,  6, "mouth_cavity", 1.00,  0.85,  0.98, "mouth_tongue"),
    "mouth_teeth":      ("Mouth",       10,  4, "mouth_cavity", 1.00,  0.85,  0.98, "mouth_teeth"),
    "mouth_lip_lower":  ("Mouth",       12,  3, None,           1.00,  0.85,  0.98, "mouth_lip_lower"),
    "mouth_lip_upper":  ("Mouth",       12,  3, None,           1.00,  0.85,  0.98, "mouth_lip_upper"),
    "nose":             ("Head",         4,  4, None,           1.00,  1.16,  1.12, "nose"),
    "hair_crown":       ("Hair",        12,  8, None,           1.00,  0.88,  0.76, "hair_crown"),
    "bangs_outer_l":    ("Hair",         8, 12, None,           1.00,  1.04,  0.82, "bangs_outer_l"),
    "bangs_outer_r":    ("Hair",         8, 12, None,           1.00,  1.04,  0.82, "bangs_outer_r"),
    "bangs_inner_l":    ("Hair",         8, 12, None,           1.00,  1.15,  0.90, "bangs_inner_l"),
    "bangs_inner_r":    ("Hair",         8, 12, None,           1.00,  1.15,  0.90, "bangs_inner_r"),
    "side_hair_l":      ("Hair",         6, 22, None,           1.00,  1.10,  0.72, "side_hair_l"),
    "side_hair_r":      ("Hair",         6, 22, None,           1.00,  1.10,  0.72, "side_hair_r"),
    "bangs_center":     ("Hair",         8, 14, None,           1.00,  1.24,  0.96, "bangs_center"),
    "bangs_front_veil": ("Hair",        12, 12, None,           1.00,  1.18,  0.92, "bangs"),
    "brow_l":           ("Eyes",         8,  3, None,           1.00,  0.90,  0.96, "brow_l"),
    "brow_r":           ("Eyes",         8,  3, None,           1.00,  0.90,  0.96, "brow_r"),
    "halo":             ("Accessories",  8,  6, None,           1.00,  0.82,  0.78, "halo"),
}


def default_pivot_for_part(lid: str, bbox: list[int], lm: dict) -> list[float]:
    x0, y0, x1, y1 = bbox
    cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
    if lid == "body":
        return lm["body"]["pivot"]
    if lid == "neck":
        return lm["neck"]["pivot"]
    if lid == "face_base":
        return lm["head"]["pivot"]
    if lid == "ear_l":
        if "ears" in lm and "l" in lm["ears"]:
            return lm["ears"]["l"]["pivot"]
        return [float(x1), cy]
    if lid == "ear_r":
        if "ears" in lm and "r" in lm["ears"]:
            return lm["ears"]["r"]["pivot"]
        return [float(x0), cy]
    hair_locks = lm.get("hair", {}).get("locks", {})
    if lid in hair_locks and "root" in hair_locks[lid]:
        return hair_locks[lid]["root"]
    if lid in ("back_hair_veil", "back_hair_l", "back_hair_r"):
        return lm["back_hair_pivot"]
    if lid in ("hair_crown", "bangs_front_veil", "bangs_shadow", "bangs_center",
               "bangs_inner_l", "bangs_inner_r", "bangs_outer_l", "bangs_outer_r"):
        return lm["bangs_pivot"]
    if lid == "side_hair_l":
        return lm["side_hair"]["l"]["root"]
    if lid == "side_hair_r":
        return lm["side_hair"]["r"]["root"]
    if lid == "halo" and "halo" in lm:
        return lm["halo"]["center"]
    if lid.startswith("eye_l_"):
        return lm["eyes"]["l"]["sclera_center"] if "sclera" in lid or "lash" in lid else lm["eyes"]["l"]["iris_center"]
    if lid.startswith("eye_r_"):
        return lm["eyes"]["r"]["sclera_center"] if "sclera" in lid or "lash" in lid else lm["eyes"]["r"]["iris_center"]
    if lid == "brow_l":
        return lm["eyes"]["l"]["brow_center"]
    if lid == "brow_r":
        return lm["eyes"]["r"]["brow_center"]
    if lid == "nose":
        return lm["nose"]
    if lid.startswith("mouth_"):
        if "mouth_kit" in lm and "center" in lm["mouth_kit"]:
            return lm["mouth_kit"]["center"]
        return lm["mouth_closed_center"]
    return [cx, cy]


def build_default_expressions(has_halo: bool) -> list[dict]:
    """Built-in core emotions + special FX toggles (.exp3.json ready)."""
    exprs = [
        # Core Everyday VTuber Emotions (mutually exclusive mood group, except Half-Closed Eyes which stacks!)
        {
            "id": "expr_happy",
            "label": "Happy (开心)",
            "file": "开心.exp3.json",
            "param_id": "ParamExprHappy",
            "default": False,
            "kind": "emotion",
            "group": "emotion",
            "exp3_params": [
                {"Id": "ParamEyeLSmile", "Value": 1.0, "Blend": "Add"},
                {"Id": "ParamEyeRSmile", "Value": 1.0, "Blend": "Add"},
                {"Id": "ParamMouthForm", "Value": 0.85, "Blend": "Add"},
                {"Id": "ParamMouthOpenY", "Value": 0.52, "Blend": "Add"},
                {"Id": "ParamBrowLY", "Value": 0.45, "Blend": "Add"},
                {"Id": "ParamBrowRY", "Value": 0.45, "Blend": "Add"},
            ],
        },
        {
            "id": "expr_sad",
            "label": "Sad (难过)",
            "file": "难过.exp3.json",
            "param_id": "ParamExprSad",
            "default": False,
            "kind": "emotion",
            "group": "emotion",
            "exp3_params": [
                {"Id": "ParamBrowLY", "Value": 0.28, "Blend": "Add"},
                {"Id": "ParamBrowRY", "Value": 0.28, "Blend": "Add"},
                {"Id": "ParamMouthForm", "Value": -0.78, "Blend": "Add"},
            ],
        },
        {
            "id": "expr_wide_eyed",
            "label": "Wide-Eyed (瞪大眼)",
            "file": "瞪大眼.exp3.json",
            "param_id": "ParamExprWideEyed",
            "default": False,
            "kind": "emotion",
            "group": "emotion",
            "exp3_params": [
                {"Id": "ParamEyeLOpen", "Value": 1.25, "Blend": "Overwrite"},
                {"Id": "ParamEyeROpen", "Value": 1.25, "Blend": "Overwrite"},
                {"Id": "ParamBrowLY", "Value": 0.85, "Blend": "Add"},
                {"Id": "ParamBrowRY", "Value": 0.85, "Blend": "Add"},
                {"Id": "ParamIrisScale", "Value": -0.58, "Blend": "Add"},
                {"Id": "ParamExprWideEyed", "Value": 1.0, "Blend": "Add"},
            ],
        },
        {
            "id": "expr_half_eyes",
            "label": "Half-Closed (半睁眼)",
            "file": "半睁眼.exp3.json",
            "param_id": "ParamExprHalfEyes",
            "default": False,
            "kind": "emotion",
            "exp3_params": [
                {"Id": "ParamEyeLOpen", "Value": 0.45, "Blend": "Multiply"},
                {"Id": "ParamEyeROpen", "Value": 0.45, "Blend": "Multiply"},
            ],
        },
        # Built-In Procedural FX Toggles
        {
            "id": "expr_blush",
            "label": "Blush (脸红)",
            "file": "脸红.exp3.json",
            "param_id": "ParamExprBlush",
            "default": False,
            "kind": "procedural",
            "exp3_params": [{"Id": "ParamExprBlush", "Value": 1.0, "Blend": "Add"}],
        },
        {
            "id": "expr_gloom",
            "label": "Gloom (脸黑)",
            "file": "脸黑.exp3.json",
            "param_id": "ParamExprGloom",
            "default": False,
            "kind": "procedural",
            "exp3_params": [
                {"Id": "ParamExprGloom", "Value": 1.0, "Blend": "Add"},
                {"Id": "ParamExprNoHighlight", "Value": 1.0, "Blend": "Add"},
            ],
        },
        {
            "id": "expr_dark_eyes",
            "label": "Dark Eyes (黑眼)",
            "file": "黑眼.exp3.json",
            "param_id": "ParamExprDarkEyes",
            "default": False,
            "kind": "procedural",
            "exp3_params": [{"Id": "ParamExprDarkEyes", "Value": 1.0, "Blend": "Add"}],
        },
        {
            "id": "expr_no_highlight",
            "label": "No Highlights (高光消失)",
            "file": "高光消失.exp3.json",
            "param_id": "ParamExprNoHighlight",
            "default": False,
            "kind": "procedural",
            "exp3_params": [{"Id": "ParamExprNoHighlight", "Value": 1.0, "Blend": "Add"}],
        },
        {
            "id": "expr_blank_eyes",
            "label": "Blank Eyes (白眼)",
            "file": "白眼.exp3.json",
            "param_id": "ParamExprBlankEyes",
            "default": False,
            "kind": "procedural",
            "exp3_params": [{"Id": "ParamExprBlankEyes", "Value": 1.0, "Blend": "Add"}],
        },
        {
            "id": "expr_lean_forward",
            "label": "Lean Forward (前倾)",
            "file": "前倾.exp3.json",
            "param_id": "ParamPositionZ",
            "default": False,
            "kind": "procedural",
            "exp3_params": [{"Id": "ParamPositionZ", "Value": -1.0, "Blend": "Add"}],
        },
        {
            "id": "expr_chibi",
            "label": "Mini / Chibi (变小)",
            "file": "变小.exp3.json",
            "param_id": "ParamExprChibi",
            "default": False,
            "kind": "procedural",
            "exp3_params": [{"Id": "ParamExprChibi", "Value": 1.0, "Blend": "Add"}],
        },
    ]
    if has_halo:
        exprs.append({
            "id": "expr_halo",
            "label": "Halo (头顶光环)",
            "file": "头顶光环.exp3.json",
            "param_id": "ParamAccessoryHalo",
            "default": True,
            "kind": "accessory",
            "target_parts": ["halo"],
            "exp3_params": [{"Id": "ParamAccessoryHalo", "Value": 1.0, "Blend": "Add"}],
        })
    return exprs


def _hsl_hex(h_deg: float, s_pct: float, l_pct: float) -> str:
    h = (h_deg % 360.0) / 360.0
    s = max(0.0, min(1.0, s_pct / 100.0))
    l = max(0.0, min(1.0, l_pct / 100.0))
    r, g, b = colorsys.hls_to_rgb(h, l, s)
    return f"#{int(round(r * 255)):02x}{int(round(g * 255)):02x}{int(round(b * 255)):02x}"


def _sample_dominant_hue(layer_dir: Path, candidates: list[str], min_sat: float = 0.22) -> tuple[float, float, float] | None:
    """Return weighted dominant (hue_deg, sat_01, val_01) from opaque saturated pixels."""
    try:
        import numpy as np
    except Exception:
        return None
    bins = np.zeros(72, dtype=np.float64)  # 5-degree hue bins
    sat_sum = np.zeros(72, dtype=np.float64)
    val_sum = np.zeros(72, dtype=np.float64)
    for fn in candidates:
        p = layer_dir / fn
        if not p.exists():
            continue
        im = Image.open(p).convert("RGBA")
        if max(im.size) > 384:
            im.thumbnail((384, 384), Image.Resampling.BILINEAR)
        arr = np.array(im, dtype=np.float32)
        a = arr[:, :, 3]
        rgb = arr[:, :, :3] / 255.0
        mx = rgb.max(axis=2)
        mn = rgb.min(axis=2)
        df = mx - mn
        sat = np.where(mx > 1e-4, df / np.maximum(mx, 1e-4), 0.0)
        mask = (a > 190.0) & (sat >= min_sat) & (mx >= 0.22) & (mx <= 0.96)
        if not np.any(mask):
            continue
        r, g, b = rgb[mask, 0], rgb[mask, 1], rgb[mask, 2]
        m = mx[mask]
        d = df[mask]
        s = sat[mask]
        hue = np.zeros_like(m)
        is_r = (m == r) & (d > 1e-5)
        is_g = (m == g) & (~is_r) & (d > 1e-5)
        is_b = (~is_r) & (~is_g) & (d > 1e-5)
        hue[is_r] = ((g[is_r] - b[is_r]) / d[is_r]) % 6.0
        hue[is_g] = ((b[is_g] - r[is_g]) / d[is_g]) + 2.0
        hue[is_b] = ((r[is_b] - g[is_b]) / d[is_b]) + 4.0
        hue_deg = (hue * 60.0) % 360.0
        b_idx = np.clip((hue_deg // 5.0).astype(np.int32), 0, 71)
        weights = (s ** 1.6) * (0.4 + 0.6 * m)
        np.add.at(bins, b_idx, weights)
        np.add.at(sat_sum, b_idx, weights * s)
        np.add.at(val_sum, b_idx, weights * m)
    if bins.sum() <= 1e-6:
        return None
    # Circular 3-bin smooth to pick stable peak hue
    smooth = np.roll(bins, -1) * 0.25 + bins * 0.5 + np.roll(bins, 1) * 0.25
    best = int(np.argmax(smooth))
    w_tot = max(bins[best], 1e-6)
    return (best * 5.0 + 2.5, float(sat_sum[best] / w_tot), float(val_sum[best] / w_tot))


def _measure_model_brightness(layer_dir: Path, candidates: list[str]) -> tuple[float, float]:
    """Measure opaque pixel (mean_lum_0_255, dark_fraction_0_1) across body & hair to auto-pick Light vs Dark theme."""
    try:
        import numpy as np
    except Exception:
        return (180.0, 0.20)
    lums = []
    for fn in candidates:
        p = layer_dir / fn
        if not p.exists():
            continue
        im = Image.open(p).convert("RGBA")
        if max(im.size) > 384:
            im.thumbnail((384, 384), Image.Resampling.BILINEAR)
        arr = np.array(im, dtype=np.float32)
        a = arr[:, :, 3]
        mask = a > 180.0
        if not np.any(mask):
            continue
        rgb = arr[mask, :3]
        lum = 0.299 * rgb[:, 0] + 0.587 * rgb[:, 1] + 0.114 * rgb[:, 2]
        lums.append(lum)
    if not lums:
        return (180.0, 0.20)
    all_lum = np.concatenate(lums)
    mean_lum = float(np.mean(all_lum))
    dark_frac = float(np.mean(all_lum < 128.0))
    return (mean_lum, dark_frac)


def extract_character_theme(proj_dir: Path, layer_dir: Path, layers_meta: list[dict], character_name: str) -> dict:
    """Derive a stylized Light/Dark Cel-Atelier UI theme directly from the character's palette & luminance."""
    files_by_id = {info["id"]: info["file"] for info in layers_meta}

    iris_hsv = _sample_dominant_hue(
        layer_dir,
        [files_by_id[k] for k in ("eye_l_iris", "eye_r_iris") if k in files_by_id],
        min_sat=0.22,
    )
    hair_vivid_hsv = _sample_dominant_hue(
        layer_dir,
        [files_by_id[k] for k in ("back_hair_veil", "bangs_center", "side_hair_l", "body") if k in files_by_id],
        min_sat=0.30,
    )
    hair_soft_hsv = _sample_dominant_hue(
        layer_dir,
        [files_by_id[k] for k in ("back_hair_veil", "bangs_center", "side_hair_l", "body") if k in files_by_id],
        min_sat=0.10,
    )

    # Auto Light vs Dark default from actual model pixel luminance:
    # Dark-toned models (e.g. DeepSeekMaid's midnight navy dress & deep cobalt hair) -> Dark theme;
    # Light-toned models (e.g. ChatGPT Persona's snowy porcelain white dress & hair) -> Light theme!
    mean_lum, dark_frac = _measure_model_brightness(
        layer_dir,
        [files_by_id[k] for k in ("body", "back_hair_veil", "bangs_center", "side_hair_l", "side_hair_r") if k in files_by_id],
    )
    auto_mode = "dark" if (mean_lum < 168.0 or dark_frac >= 0.30) else "light"

    # Vivid colored hair/outfit (e.g. sapphire whale hair) defines the character's primary theme;
    # white/silver/black-haired characters (e.g. ChatGPT Persona) use their jewel iris hue!
    if hair_vivid_hsv and hair_vivid_hsv[1] >= 0.36:
        h1, s1 = hair_vivid_hsv[0], hair_vivid_hsv[1] * 100.0
        h2 = iris_hsv[0] if iris_hsv else ((h1 + 20.0) % 360.0)
    elif iris_hsv:
        h1, s1 = iris_hsv[0], iris_hsv[1] * 100.0
        h2 = hair_soft_hsv[0] if hair_soft_hsv else ((h1 + 22.0) % 360.0)
    elif hair_soft_hsv:
        h1, s1 = hair_soft_hsv[0], hair_soft_hsv[1] * 100.0
        h2 = (h1 + 22.0) % 360.0
    else:
        h1, s1, h2 = 258.0, 68.0, 280.0
    # Keep accent hue harmoniously close if hair hue is too far/muddy
    dh = ((h2 - h1 + 540.0) % 360.0) - 180.0
    if abs(dh) > 55.0:
        h2 = (h1 + (26.0 if dh >= 0 else -26.0)) % 360.0

    # Theme label grounded in the character's actual palette & light/dark tone
    if 248 <= h1 <= 298:
        palette_name = "Porcelain Amethyst" if auto_mode == "light" else "Obsidian Amethyst"
    elif 195 <= h1 < 248:
        palette_name = "Glacier Sapphire" if auto_mode == "light" else "Abyssal Sapphire"
    elif 140 <= h1 < 195:
        palette_name = "Celadon Mint" if auto_mode == "light" else "Deep Emerald"
    elif h1 > 298 or h1 < 18:
        palette_name = "Blossom Quartz" if auto_mode == "light" else "Crimson Velvet"
    elif 18 <= h1 < 58:
        palette_name = "Ivory Amber" if auto_mode == "light" else "Gilded Obsidian"
    else:
        palette_name = "Botanical Ivory" if auto_mode == "light" else "Midnight Moss"

    sat_primary = max(64.0, min(86.0, s1 * 1.15))
    light_l = 42.0 if (45.0 <= h1 <= 165.0) else 50.0
    dark_l = 60.0 if (195.0 <= h1 <= 250.0) else 65.0

    theme = {
        "name": palette_name,
        "hue": round(h1, 1),
        "accent_hue": round(h2, 1),
        "model_mean_lum": round(mean_lum, 1),
        "model_dark_frac": round(dark_frac, 3),
        "default_mode": auto_mode,
        "subtitle": f"{palette_name} atelier for mouse and keyboard editing",
        "swatches": [
            _hsl_hex(h1, sat_primary, light_l if auto_mode == "light" else dark_l),
            _hsl_hex(h2, max(62.0, min(88.0, sat_primary)), 62.0),
            _hsl_hex(h1, 46.0, 93.0) if auto_mode == "light" else _hsl_hex(h1, 44.0, 14.0),
            _hsl_hex(h1, 34.0, 16.0) if auto_mode == "light" else _hsl_hex(h2, 82.0, 74.0),
        ],
        "light": {
            "background": _hsl_hex(h1, 38.0, 97.2),
            "foreground": _hsl_hex(h1, 38.0, 13.0),
            "card": "#ffffff",
            "card_foreground": _hsl_hex(h1, 38.0, 13.0),
            "primary": _hsl_hex(h1, sat_primary, light_l),
            "primary_hover": _hsl_hex(h1, min(92.0, sat_primary + 4.0), max(34.0, light_l - 7.0)),
            "primary_foreground": "#ffffff",
            "secondary": _hsl_hex(h1, 56.0, 93.0),
            "secondary_foreground": _hsl_hex(h1, 48.0, 24.0),
            "muted": _hsl_hex(h1, 30.0, 94.5),
            "muted_foreground": _hsl_hex(h1, 18.0, 42.0),
            "accent": _hsl_hex(h2, max(64.0, min(88.0, sat_primary)), 60.0),
            "border": _hsl_hex(h1, 32.0, 82.0),
            "ink_frame": _hsl_hex(h1, 44.0, 18.0),
            "shadow_hard": _hsl_hex(h1, 38.0, 22.0),
            "ring": _hsl_hex(h1, sat_primary, light_l),
            "header_tint": _hsl_hex(h1, 56.0, 95.5),
            "stage_dark_top": _hsl_hex(h1, 38.0, 21.0),
            "stage_dark_bot": _hsl_hex(h2, 36.0, 11.0),
            "paint_pasteboard": _hsl_hex(h1, 32.0, 91.0),
        },
        "dark": {
            "background": _hsl_hex(h1, 44.0, 6.8),
            "foreground": _hsl_hex(h1, 34.0, 95.5),
            "card": _hsl_hex(h1, 38.0, 11.2),
            "card_foreground": _hsl_hex(h1, 34.0, 95.5),
            "primary": _hsl_hex(h1, max(76.0, min(94.0, sat_primary + 10.0)), dark_l),
            "primary_hover": _hsl_hex(h1, max(80.0, min(96.0, sat_primary + 12.0)), min(76.0, dark_l + 8.0)),
            "primary_foreground": "#ffffff",
            "secondary": _hsl_hex(h1, 40.0, 18.0),
            "secondary_foreground": _hsl_hex(h1, 60.0, 88.0),
            "muted": _hsl_hex(h1, 34.0, 14.5),
            "muted_foreground": _hsl_hex(h1, 24.0, 68.0),
            "accent": _hsl_hex(h2, 86.0, 68.0),
            "border": _hsl_hex(h1, 38.0, 26.0),
            "ink_frame": _hsl_hex(h1, 72.0, 56.0),
            "shadow_hard": _hsl_hex(h1, 62.0, 3.0),
            "ring": _hsl_hex(h1, max(76.0, min(94.0, sat_primary + 10.0)), dark_l),
            "header_tint": _hsl_hex(h1, 42.0, 13.5),
            "stage_dark_top": _hsl_hex(h1, 44.0, 14.5),
            "stage_dark_bot": _hsl_hex(h2, 42.0, 5.5),
            "paint_pasteboard": _hsl_hex(h1, 44.0, 8.2),
        },
    }

    # Optional per-project theme override JSON
    override_path = proj_dir / "theme_override.json"
    if override_path.exists():
        try:
            ov = json.loads(override_path.read_text(encoding="utf-8"))
            for k, v in ov.items():
                if isinstance(v, dict) and isinstance(theme.get(k), dict):
                    theme[k].update(v)
                else:
                    theme[k] = v
        except Exception as exc:
            print(f"WARNING: Failed to read theme_override.json: {exc}")

    return theme


def build_rig(project_dir: str, character_name: str | None = None) -> dict:
    proj = Path(project_dir)
    layer_dir = proj / "layers"
    rig_dir = proj / "rig"
    rig_dir.mkdir(parents=True, exist_ok=True)

    with open(layer_dir / "layers_manifest.json", "r", encoding="utf-8") as f:
        manifest = json.load(f)
    with open(layer_dir / "landmarks.json", "r", encoding="utf-8") as f:
        lm = json.load(f)

    # Merge optional custom overlays/props from `layers/extras_manifest.json` (live2d-express skill)
    extras_path = layer_dir / "extras_manifest.json"
    extras_layers = []
    extras_exprs = []
    if extras_path.exists():
        ext_data = json.loads(extras_path.read_text(encoding="utf-8"))
        extras_layers = ext_data.get("layers", [])
        extras_exprs = ext_data.get("expressions", [])

    all_layers_meta = list(manifest["layers"]) + extras_layers

    W, H = manifest["canvas_size"]
    res_scale = round(W / 864.0, 3)
    s_px = W / 864.0
    atlas_pad = max(8, int(round(6 * s_px)))

    print(f"Packing 4K Live2D RGBA texture atlas (canvas={W}x{H}, resolution_scale={res_scale}, pad={atlas_pad}px)...")
    atlas_img, pack_info = pack_atlas(layer_dir, all_layers_meta, pad=atlas_pad)
    atlas_path = rig_dir / "texture_00.png"
    atlas_img.save(atlas_path)
    print(f"Packed atlas: {pack_info['atlas_size'][0]}x{pack_info['atlas_size'][1]} -> {atlas_path}")

    has_halo = any(info["id"] == "halo" for info in all_layers_meta)
    parts = []

    for info in all_layers_meta:
        lid = info["id"]
        if lid in LAYER_PRESETS:
            group, cols, rows, clip_by, head_follow, px, py, role = LAYER_PRESETS[lid]
        else:
            group = info.get("group", "Accessories")
            cols, rows = info.get("grid", [6, 6])
            clip_by = info.get("clip_by", None)
            head_follow = info.get("head_follow", 1.0)
            px, py = info.get("parallax", [0.95, 0.80])
            role = info.get("role", "extra_overlay")

        bbox = info["bbox"]
        # Full-width unified back_hair_veil (no split wings) gets a silky high-density 20x24 mesh
        # so spherical occiput turns and asymmetric left/right wavy curl expansion deform seamlessly!
        if lid == "back_hair_veil" and (bbox[2] - bbox[0]) > W * 0.50:
            cols, rows = max(cols, 20), max(rows, 24)
        uv_info = pack_info["uv_map"][lid]
        pivot = info.get("pivot") or default_pivot_for_part(lid, bbox, lm)

        default_op = 0.90 if lid in ("brow_l", "brow_r") else 1.0
        part_obj = {
            "id": lid,
            "name": info.get("name") or lid.replace("_", " ").title(),
            "group": group,
            "role": role,
            "z": info["z"],
            "visible": info.get("visible", True),
            "opacity": info.get("opacity", default_op),
            "bbox": bbox,
            "atlas_rect": uv_info["atlas_rect"],
            "uv": uv_info["uv"],
            "grid": [cols, rows],
            "clip_by": clip_by,
            "pivot": [round(pivot[0], 2), round(pivot[1], 2)],
            "offset": [0.0, 0.0],
            "scale": [1.0, 1.0],
            "rotation": 0.0,
            "head_follow": head_follow,
            "parallax": [px, py],
        }
        if info.get("toggle_expr") or info.get("expression_id"):
            part_obj["toggle_expr"] = info.get("toggle_expr") or info.get("expression_id")
        elif lid == "halo":
            part_obj["toggle_expr"] = "expr_halo"
        parts.append(part_obj)

    parts.sort(key=lambda p: p["z"])

    expressions = build_default_expressions(has_halo) + extras_exprs

    # Embed compact exact 3x3 Face & Mouth Warp Template (supports per-archetype templates such as cool_maid_face_mouth_warp.json)
    face_mouth_warp = None
    warp_tpl_name = lm.get("warp_template") or "standard_face_mouth_warp.json"
    warp_tpl_path = Path(__file__).resolve().parent / "templates" / warp_tpl_name
    if not warp_tpl_path.exists():
        warp_tpl_path = Path(__file__).resolve().parent / "templates" / "standard_face_mouth_warp.json"
    if warp_tpl_path.exists():
        try:
            _wt = json.loads(warp_tpl_path.read_text(encoding="utf-8"))
            face_mouth_warp = {
                "grid_size": _wt["grid_size"],
                "grid_range": _wt["grid_range"],
                "nose_yaw30_dx_hw": _wt["nose_yaw30_dx_hw"],
                "face_grid_3x3": _wt["face_grid_3x3"],
                "mouth_3x3": _wt["mouth_3x3"],
                "eye_l_3x3": _wt.get("eye_l_3x3"),
                "eye_r_3x3": _wt.get("eye_r_3x3"),
                "nose_3x3": _wt.get("nose_3x3"),
            }
            for _bk in ("bangs_scale_x", "bangs_scale_y_down", "bangs_scale_y_up"):
                if _bk in _wt:
                    face_mouth_warp[_bk] = _wt[_bk]
        except Exception as _exc:
            print(f"WARNING: Could not load {warp_tpl_path.name}: {_exc}")

    # Embed Analytic SDF Mouth Vowel Spec if available
    mouth_vowels = None
    mouth_tpl_path = Path(__file__).resolve().parent / "templates" / "standard_mouth_vowels.json"
    if mouth_tpl_path.exists():
        try:
            mouth_vowels = json.loads(mouth_tpl_path.read_text(encoding="utf-8"))
        except Exception as _exc:
            print(f"WARNING: Could not load standard_mouth_vowels.json: {_exc}")

    char_theme = extract_character_theme(proj, layer_dir, all_layers_meta, character_name or proj.name)

    rig_config = {
        "schema_version": "2.0-live2dmaker-4k",
        "standard": "Live2dMaker 4K VTuber Spec",
        "name": character_name or proj.name,
        "theme": char_theme,
        "canvas_size": [W, H],
        "resolution_scale": res_scale,
        "atlas_file": "texture_00.png",
        "atlas_size": pack_info["atlas_size"],
        "landmarks": lm,
        "face_mouth_warp": face_mouth_warp,
        "mouth_vowels": mouth_vowels,
        "expressions": expressions,
        "tuning": {
            "head_25d": {
                "shift_x": round(26.0 * s_px, 2),
                "shift_y": round(25.0 * s_px, 2),
                "nod_down_y": round(19.0 * s_px, 2),
                "nod_up_y": round(10.0 * s_px, 2),
                "tilt_deg": 14.0,
                "face_warp_x": round(14.5 * s_px, 2),
                "face_warp_y": round(15.0 * s_px, 2),
                "eye_perspective": 0.24,
                "smooth_stiffness": 78.0,
                "smooth_damping": 13.5,
            },
            "jelly_eyes": {
                "enabled": True,
                "gaze_range_x": round(6.5 * s_px, 2),
                "gaze_range_y": round(5.2 * s_px, 2),
                "jelly_strength": 1.15,
                # Ch 1: Eye socket settle (眼眶)
                "socket_bounce": 1.0,
                "socket_stiffness": 135.0,
                "socket_damping": 10.5,
                # Ch 2: Upper eyelash flutter (睫毛)
                "lash_flutter": 1.15,
                "lash_stiffness": 118.0,
                "lash_damping": 7.8,
                # Ch 3: Iris / pupil elastic bounce (瞳孔)
                "iris_stiffness": 152.0,
                "iris_damping": 8.6,
                "iris_squash_amount": 0.20,
                # Ch 4: Cascading highlight bounce + 4s idle shimmer (高光 + 高光待机)
                "highlight_stiffness": 110.0,
                "highlight_damping": 5.8,
                "highlight_bounce": 1.95,
                "highlight_idle_amp": round(1.65 * s_px, 2),
                "highlight_idle_period": 4.0,
                # Ch 5: Pupil scale pulse (瞳缩放: blink + breath + brow)
                "pupil_scale_pulse": 0.085,
                "pupil_breath_gain": 0.032,
                "pupil_brow_gain": 0.055,
                "pupil_blink_gain": 0.095,
                "wide_eyed_iris_scale": 0.42,
                "blink_line_ratio": 0.60,
                "smile_arc_strength": 0.78,
                "auto_blink": True,
            },
            "mouth": {
                "open_scale_y": 0.82,
                "open_scale_x": 0.80,
                "open_y_offset": round(3.5 * s_px, 2),
                "closed_y_offset": round(1.8 * s_px, 2),
                "smile_curve": 0.72,
                "jaw_drop_px": round(5.2 * s_px, 2),
                "closed_fade_end": 0.15,
                # Bouncy Secondary Mouth Physics (嘴高 / 嘴宽)
                "height_bounce": 0.22,
                "height_stiffness": 125.0,
                "height_damping": 8.2,
                "width_bounce": 0.18,
                "width_stiffness": 118.0,
                "width_damping": 8.0,
                # VBridger shaping ranges
                "mouth_x_range": round(11.0 * s_px, 2),
                "pucker_narrow": 0.34,
                "cheek_puff_px": round(9.5 * s_px, 2),
            },
            "hair_physics": {
                "enabled": True,
                "wind_strength": 0.38,
                # Bangs horizontal + vertical pitch bounce (前发y)
                "bangs_sway": round(16.0 * s_px, 2),
                "bangs_pitch_bounce": round(13.5 * s_px, 2),
                "bangs_stiffness": 92.0,
                "bangs_damping": 7.2,
                # 4-segment Side Hair Chains (侧发左/右)
                "side_hair_sway": round(50.0 * s_px, 2),
                "side_hair_stiffness": 62.0,
                "side_hair_damping": 5.4,
                # 4-segment Back Hair Sweep (后发x) & 3D Parallax Intensity
                "back_hair_sway": round(62.0 * s_px, 2),
                "back_hair_stiffness": 44.0,
                "back_hair_damping": 4.6,
                "back_hair_parallax": 0.45,
            },
            # Cubism v3 Multi-Vertex Pendulum Chains (symmetric inertial fast-motion tuned)
            "hair_pendulums": {
                "side_hair_l": {
                    "name": "Side Hair L (侧发左)",
                    "role": "side_hair_l",
                    "axis": "x",
                    "skip_v1_buffer": True,
                    "output_indices": [2, 3, 4, 5],
                    "output_scale": 1.0,
                    "norm_pos": 15.0,
                    "norm_angle": 55.0,
                    "inputs": [
                        {"id": "ParamAngleX", "weight": 44.0, "type": "X", "reflect": False},
                        {"id": "ParamAngleY", "weight": 0.0, "type": "Angle", "reflect": False},
                        {"id": "ParamAngleZ", "weight": 34.0, "type": "Angle", "reflect": False},
                    ],
                    "vertices": [
                        {"mobility": 1.00, "delay": 0.70, "acceleration": 1.00, "radius": 9.0},
                        {"mobility": 0.92, "delay": 0.68, "acceleration": 1.02, "radius": 10.0},
                        {"mobility": 0.90, "delay": 0.68, "acceleration": 1.02, "radius": 8.0},
                        {"mobility": 0.89, "delay": 0.70, "acceleration": 1.02, "radius": 8.0},
                        {"mobility": 0.87, "delay": 0.70, "acceleration": 1.02, "radius": 8.0},
                        {"mobility": 0.85, "delay": 0.72, "acceleration": 1.02, "radius": 8.0},
                    ],
                },
                "side_hair_r": {
                    "name": "Side Hair R (侧发右)",
                    "role": "side_hair_r",
                    "axis": "x",
                    "skip_v1_buffer": True,
                    "output_indices": [2, 3, 4, 5],
                    "output_scale": 1.0,
                    "norm_pos": 15.0,
                    "norm_angle": 55.0,
                    "inputs": [
                        {"id": "ParamAngleX", "weight": 44.0, "type": "X", "reflect": True},
                        {"id": "ParamAngleY", "weight": 0.0, "type": "Angle", "reflect": True},
                        {"id": "ParamAngleZ", "weight": 34.0, "type": "Angle", "reflect": True},
                    ],
                    "vertices": [
                        {"mobility": 1.00, "delay": 0.70, "acceleration": 1.00, "radius": 9.0},
                        {"mobility": 0.92, "delay": 0.68, "acceleration": 1.02, "radius": 10.0},
                        {"mobility": 0.90, "delay": 0.68, "acceleration": 1.02, "radius": 8.0},
                        {"mobility": 0.89, "delay": 0.70, "acceleration": 1.02, "radius": 8.0},
                        {"mobility": 0.87, "delay": 0.70, "acceleration": 1.02, "radius": 8.0},
                        {"mobility": 0.85, "delay": 0.72, "acceleration": 1.02, "radius": 8.0},
                    ],
                },
                "bangs_x": {
                    "name": "Front Bangs X (前发x)",
                    "role": "bangs_x",
                    "axis": "x",
                    "skip_v1_buffer": True,
                    "output_indices": [2, 3, 4],
                    "output_scale": 1.05,
                    "norm_pos": 14.0,
                    "norm_angle": 55.0,
                    "inputs": [
                        {"id": "ParamAngleX", "weight": 48.0, "type": "X", "reflect": False},
                        {"id": "ParamAngleY", "weight": 0.0, "type": "Angle", "reflect": False},
                        {"id": "ParamAngleZ", "weight": 30.0, "type": "Angle", "reflect": False},
                    ],
                    "vertices": [
                        {"mobility": 1.00, "delay": 0.58, "acceleration": 1.25, "radius": 7.5},
                        {"mobility": 0.89, "delay": 0.58, "acceleration": 1.24, "radius": 7.5},
                        {"mobility": 0.86, "delay": 0.60, "acceleration": 1.22, "radius": 7.0},
                        {"mobility": 0.84, "delay": 0.62, "acceleration": 1.20, "radius": 6.5},
                        {"mobility": 0.82, "delay": 0.64, "acceleration": 1.18, "radius": 6.0},
                    ],
                },
                "bangs_y": {
                    "name": "Front Bangs Y (前发y)",
                    "role": "bangs",
                    "axis": "y",
                    "skip_v1_buffer": True,
                    "output_indices": [2, 3, 4],
                    "output_scale": 1.15,
                    "norm_pos": 14.0,
                    "norm_angle": 55.0,
                    "inputs": [
                        {"id": "ParamAngleX", "weight": 0.0, "type": "Angle", "reflect": False},
                        {"id": "ParamAngleY", "weight": 38.0, "type": "X", "reflect": False},
                        {"id": "ParamAngleZ", "weight": 0.0, "type": "Angle", "reflect": False},
                    ],
                    "vertices": [
                        {"mobility": 1.00, "delay": 0.62, "acceleration": 1.18, "radius": 8.5},
                        {"mobility": 0.90, "delay": 0.62, "acceleration": 1.16, "radius": 9.0},
                        {"mobility": 0.87, "delay": 0.64, "acceleration": 1.15, "radius": 7.5},
                        {"mobility": 0.86, "delay": 0.66, "acceleration": 1.14, "radius": 7.5},
                        {"mobility": 0.84, "delay": 0.68, "acceleration": 1.12, "radius": 7.0},
                        {"mobility": 0.82, "delay": 0.70, "acceleration": 1.10, "radius": 7.0},
                    ],
                },
                "back_hair_l": {
                    "name": "Back Hair L (后发左)",
                    "role": "back_hair_l",
                    "axis": "x",
                    "skip_v1_buffer": True,
                    "output_indices": [2, 3, 4, 5],
                    "output_scale": 1.20,
                    "norm_pos": 15.0,
                    "norm_angle": 55.0,
                    "inputs": [
                        {"id": "ParamAngleX", "weight": 42.0, "type": "X", "reflect": False},
                        {"id": "ParamAngleY", "weight": 0.0, "type": "Angle", "reflect": False},
                        {"id": "ParamAngleZ", "weight": 34.0, "type": "Angle", "reflect": False},
                    ],
                    "vertices": [
                        {"mobility": 1.00, "delay": 0.72, "acceleration": 1.00, "radius": 9.0},
                        {"mobility": 0.92, "delay": 0.72, "acceleration": 1.00, "radius": 10.0},
                        {"mobility": 0.90, "delay": 0.74, "acceleration": 1.00, "radius": 9.0},
                        {"mobility": 0.88, "delay": 0.75, "acceleration": 1.00, "radius": 9.0},
                        {"mobility": 0.86, "delay": 0.75, "acceleration": 1.00, "radius": 8.0},
                        {"mobility": 0.84, "delay": 0.76, "acceleration": 1.00, "radius": 8.0},
                    ],
                },
                "back_hair_r": {
                    "name": "Back Hair R (后发右)",
                    "role": "back_hair_r",
                    "axis": "x",
                    "skip_v1_buffer": True,
                    "output_indices": [2, 3, 4, 5],
                    "output_scale": 1.20,
                    "norm_pos": 15.0,
                    "norm_angle": 55.0,
                    "inputs": [
                        {"id": "ParamAngleX", "weight": 42.0, "type": "X", "reflect": True},
                        {"id": "ParamAngleY", "weight": 0.0, "type": "Angle", "reflect": True},
                        {"id": "ParamAngleZ", "weight": 34.0, "type": "Angle", "reflect": True},
                    ],
                    "vertices": [
                        {"mobility": 1.00, "delay": 0.72, "acceleration": 1.00, "radius": 9.0},
                        {"mobility": 0.92, "delay": 0.72, "acceleration": 1.00, "radius": 10.0},
                        {"mobility": 0.90, "delay": 0.74, "acceleration": 1.00, "radius": 9.0},
                        {"mobility": 0.88, "delay": 0.75, "acceleration": 1.00, "radius": 9.0},
                        {"mobility": 0.86, "delay": 0.75, "acceleration": 1.00, "radius": 8.0},
                        {"mobility": 0.84, "delay": 0.76, "acceleration": 1.00, "radius": 8.0},
                    ],
                },
                "back_hair_x": {
                    "name": "Back Hair X (后发x)",
                    "role": "back_hair",
                    "axis": "x",
                    "skip_v1_buffer": True,
                    "output_indices": [2, 3, 5],
                    "output_scale": 1.25,
                    "norm_pos": 15.0,
                    "norm_angle": 55.0,
                    "inputs": [
                        {"id": "ParamAngleX", "weight": 42.0, "type": "X", "reflect": False},
                        {"id": "ParamAngleY", "weight": 0.0, "type": "Angle", "reflect": False},
                        {"id": "ParamAngleZ", "weight": 32.0, "type": "Angle", "reflect": False},
                    ],
                    "vertices": [
                        {"mobility": 1.00, "delay": 0.70, "acceleration": 1.00, "radius": 9.0},
                        {"mobility": 0.92, "delay": 0.70, "acceleration": 1.00, "radius": 10.0},
                        {"mobility": 0.90, "delay": 0.70, "acceleration": 1.00, "radius": 8.0},
                        {"mobility": 0.89, "delay": 0.70, "acceleration": 1.00, "radius": 8.0},
                        {"mobility": 0.87, "delay": 0.70, "acceleration": 1.00, "radius": 8.0},
                        {"mobility": 0.85, "delay": 0.70, "acceleration": 1.00, "radius": 8.0},
                    ],
                },
                "global_x": {
                    "name": "Global Hair X (整体x)",
                    "role": "global",
                    "axis": "x",
                    "skip_v1_buffer": False,
                    "output_indices": [1],
                    "output_scale": 1.0,
                    "norm_pos": 12.0,
                    "norm_angle": 55.0,
                    "inputs": [
                        {"id": "ParamAngleX", "weight": 58.0, "type": "X", "reflect": False},
                        {"id": "ParamAngleY", "weight": 0.0, "type": "Angle", "reflect": False},
                        {"id": "ParamAngleZ", "weight": 45.0, "type": "Angle", "reflect": False},
                    ],
                    "vertices": [
                        {"mobility": 1.00, "delay": 0.68, "acceleration": 1.15, "radius": 9.0},
                        {"mobility": 0.89, "delay": 0.74, "acceleration": 1.10, "radius": 10.0},
                        {"mobility": 0.86, "delay": 0.80, "acceleration": 0.96, "radius": 6.0},
                    ],
                },
                "global_y": {
                    "name": "Global Hair Y (整体y)",
                    "role": "global",
                    "axis": "y",
                    "skip_v1_buffer": False,
                    "output_indices": [1, 2],
                    "output_scale": 1.0,
                    "norm_pos": 18.0,
                    "norm_angle": 55.0,
                    "inputs": [
                        {"id": "ParamAngleY", "weight": 50.0, "type": "X", "reflect": False},
                    ],
                    "vertices": [
                        {"mobility": 1.00, "delay": 0.70, "acceleration": 1.00, "radius": 9.0},
                        {"mobility": 0.93, "delay": 0.90, "acceleration": 0.80, "radius": 9.0},
                        {"mobility": 0.90, "delay": 0.95, "acceleration": 0.60, "radius": 5.0},
                    ],
                },
            },
            "halo": {
                "float_amp": round(7.5 * s_px, 2),
                "float_period": 3.8,
                "sway_amp": round(4.0 * s_px, 2),
                "tilt_follow": 0.65,
                "glow_pulse": 0.14,
            },
            "body": {
                "breath_amplitude": round(8.5 * s_px, 2),
                "breath_speed": 0.25,  # 4.0s breath loop matching idle motion3
                "body_sway_x": round(18.5 * s_px, 2),
                "body_tilt_deg": 4.8,
                "follow_stiffness": 46.0,
                "follow_damping": 8.8,
            },
            "visuals": {
                "bangs_eye_opacity": 1.0,
                "bangs_shadow_opacity": 0.85,
                "blush_intensity": 0.45,
                "gloom_intensity": 0.78,
                "brightness": 0.0,
                "contrast": 1.0,
                "saturation": 1.0,
            },
        },
        "parameters": [
            {"id": "ParamAngleX", "name": "Head Angle X (角度X)", "min": -30, "max": 30, "default": 0},
            {"id": "ParamAngleY", "name": "Head Angle Y (角度Y)", "min": -30, "max": 30, "default": 0},
            {"id": "ParamAngleZ", "name": "Head Tilt Z (角度Z)", "min": -30, "max": 30, "default": 0},
            {"id": "ParamEyeLOpen", "name": "Eye L Open (左眼开闭)", "min": 0, "max": 1.25, "default": 1.0},
            {"id": "ParamEyeROpen", "name": "Eye R Open (右眼开闭)", "min": 0, "max": 1.25, "default": 1.0},
            {"id": "ParamEyeLSmile", "name": "Eye L Smile (左眼笑)", "min": 0, "max": 1.0, "default": 0.0},
            {"id": "ParamEyeRSmile", "name": "Eye R Smile (右眼笑)", "min": 0, "max": 1.0, "default": 0.0},
            {"id": "ParamEyeBallX", "name": "Eyeball X (眼球X)", "min": -1, "max": 1, "default": 0},
            {"id": "ParamEyeBallY", "name": "Eyeball Y (眼球Y)", "min": -1, "max": 1, "default": 0},
            {"id": "ParamBrowLY", "name": "Brow L Height (左眉上下)", "min": -1, "max": 1, "default": 0},
            {"id": "ParamBrowRY", "name": "Brow R Height (右眉上下)", "min": -1, "max": 1, "default": 0},
            {"id": "ParamMouthOpenY", "name": "Mouth Open (张嘴)", "min": 0, "max": 1, "default": 0},
            {"id": "ParamMouthForm", "name": "Mouth Form (嘴型笑/瘪)", "min": -1, "max": 1, "default": 0.15},
            {"id": "MouthX", "name": "VBridger Mouth X (歪嘴)", "min": -1, "max": 1, "default": 0},
            {"id": "MouthPucker", "name": "VBridger Pucker (嘟嘴)", "min": 0, "max": 1, "default": 0},
            {"id": "CheekPuff", "name": "VBridger Cheek Puff (鼓腮)", "min": 0, "max": 1, "default": 0},
            {"id": "ParamVowelA", "name": "Vowel A (あ)", "min": 0, "max": 1, "default": 0.0},
            {"id": "ParamVowelI", "name": "Vowel I (い)", "min": 0, "max": 1, "default": 0.0},
            {"id": "ParamVowelU", "name": "Vowel U (う)", "min": 0, "max": 1, "default": 0.0},
            {"id": "ParamVowelE", "name": "Vowel E (え)", "min": 0, "max": 1, "default": 0.0},
            {"id": "ParamVowelO", "name": "Vowel O (お)", "min": 0, "max": 1, "default": 0.0},
            {"id": "ParamBodyAngleX", "name": "Body Angle X (身体X)", "min": -10, "max": 10, "default": 0},
            {"id": "ParamBodyAngleY", "name": "Body Angle Y (身体Y)", "min": -10, "max": 10, "default": 0},
            {"id": "ParamBodyAngleZ", "name": "Body Tilt Z (身体Z)", "min": -10, "max": 10, "default": 0},
            {"id": "ParamBreath", "name": "Breath (呼吸)", "min": 0, "max": 1, "default": 0.5},
        ],
        "parts": parts,
    }

    rig_path = rig_dir / "rig_config.json"
    with open(rig_path, "w", encoding="utf-8") as f:
        json.dump(rig_config, f, indent=2, ensure_ascii=False)
    print(f"SUCCESS: Generated 4K Live2D rig ({len(parts)} parts, {len(expressions)} expressions) -> {rig_path}")
    return rig_config


if __name__ == "__main__":
    default_proj = str(Path(__file__).resolve().parent.parent / "projects" / "maid_poc")
    target = sys.argv[1] if len(sys.argv) > 1 else default_proj
    cname = sys.argv[2] if len(sys.argv) > 2 else Path(target).name
    build_rig(target, cname)
