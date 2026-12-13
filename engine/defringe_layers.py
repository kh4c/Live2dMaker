"""Directional Inward-Ink White-Halo & Chroma-Spill Defringer for Live2dMaker (V2).

Fixes all three root causes of white/pale outline artifacts on Live2D anime layers:
    1. Exterior White-Matte & Pale Halos Outside Dark Lineart:
       Computes the Euclidean inward distance field `D(x, y)` from transparent background
       and searches strictly DEEPER interior neighbors (`D(nb) > D(p) + 0.15`) in a 2D
       radius-2.5 disk + inward normal ray. ONLY pixels sitting *outside* dark/pastel-ink
       lineart (`ink_lum < 186`, `alpha >= 135`) that are brighter than that ink recover
       true dark-ink RGB and white-matted alpha `(248 - lum) / (248 - ink_lum)` — turning
       jagged white rims into silky subpixel dark-ink AA while leaving interior white hair,
       white clothes, pale skin, scleras, highlights, and teeth 100% untouched.
    2. Adaptive Teal/Green Chroma-Key Spill on Non-Green Parts:
       Measures each layer's interior `G - 0.5*(R+B)` baseline; on lavender/purple/blue/
       skin parts where interior green balance is low, strips subtle teal/mint spill inside
       tight hair curl gaps and V-notches without touching genuinely green-themed parts.
    3. Transparent-Pixel White-RGB Bleed Elimination (`bleed_transparent_rgb`):
       Replaces hidden `(255, 255, 255, 0)` transparent pixels within 8px of any silhouette
       with the exact nearest opaque edge pixel's RGB (keeping `alpha = 0`), eliminating
       lossy WebP 4:2:0/DCT white ringing, mipmap halos, and straight-alpha bilinear fringes.
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
import cv2
import numpy as np
from PIL import Image


# Layers whose natural edges are bright/glowing/un-outlined — never darken their silhouettes!
# (We STILL bleed/clean their alpha==0 transparent RGB so WebP/mipmaps never ring.)
SKIP_DEFRINGE_IDS = {
    "eye_l_sclera",
    "eye_r_sclera",
    "eye_l_highlight",
    "eye_r_highlight",
    "mouth_teeth",
    "mouth_cavity",
    "mouth_tongue",
    "mouth_lip_upper",
    "mouth_lip_lower",
    "bangs_shadow",
    "halo",
}


def should_skip_defringe(stem: str) -> bool:
    s = stem.lower()
    if s in SKIP_DEFRINGE_IDS:
        return True
    if any(k in s for k in ("sclera", "highlight", "shadow", "halo", "audit", "contact", "recomposite", "master", "debug")):
        return True
    return False


def bleed_transparent_rgb(arr: np.ndarray, bleed_px: int = 8, alpha_src_min: int = 160) -> np.ndarray:
    """Propagate nearest solid-edge RGB into adjacent `alpha == 0` pixels (keeps alpha == 0).

    Prevents lossy WebP DCT ringing, mipmap bleed, and Canvas2D/PSD bilinear white halos
    caused by hidden `(255, 255, 255, 0)` background pixels clinging around dark outlines.
    """
    if arr.ndim != 3 or arr.shape[2] != 4:
        return arr
    out = arr.copy()
    a = out[:, :, 3]
    src_mask = a >= alpha_src_min
    if not np.any(src_mask):
        src_mask = a >= 40
    if not np.any(src_mask):
        out[a == 0, :3] = 0
        return out

    # Zero far-away transparent RGB first so empty atlas background stays clean (0,0,0,0)
    trans = a <= 2
    out[trans, :3] = 0
    out[a == 0, 3] = 0

    # Fast exact nearest-source lookup via OpenCV Voronoi distanceTransformWithLabels
    inv = (~src_mask).astype(np.uint8)
    dist, labels = cv2.distanceTransformWithLabels(inv, cv2.DIST_L2, 3, labelType=cv2.DIST_LABEL_PIXEL)

    # Map each 1-based label id back to its source pixel RGB
    src_ys, src_xs = np.where(src_mask)
    # Note: OpenCV assigns labels 1..N in raster order matching np.where(src_mask)!
    # Build lookup table defensively by indexing labels[src_ys, src_xs]
    max_lbl = int(labels.max())
    if max_lbl <= 0:
        return out
    lut = np.zeros((max_lbl + 1, 3), dtype=np.uint8)
    src_lbls = labels[src_ys, src_xs]
    lut[src_lbls] = out[src_ys, src_xs, :3]

    bleed_mask = trans & (dist > 0) & (dist <= float(bleed_px))
    if np.any(bleed_mask):
        out[bleed_mask, :3] = lut[labels[bleed_mask]]
    return out


def defringe_rgba_array(
    arr: np.ndarray,
    *,
    max_rim_dist: float = 3.2,
    ink_lum_thresh: float = 186.0,
    despill_green: bool = True,
    clean_dust: bool = True,
    bleed_px: int = 8,
) -> tuple[np.ndarray, dict]:
    """Clean exterior white-matte outlines, teal/green chroma spill, and transparent white RGB."""
    if arr.ndim != 3 or arr.shape[2] != 4:
        raise ValueError("Expected HxWx4 RGBA uint8 array")

    h, w = arr.shape[:2]
    out = arr.copy()
    a = arr[:, :, 3].astype(np.float32)
    if (a > 12).sum() == 0:
        out[:, :, :3] = 0
        return out, {"ink_halo_px": 0, "despill_px": 0, "dust_px": 0}

    rgb = arr[:, :, :3].astype(np.float32)
    lum = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]

    # 1. Euclidean distance strictly inward from transparent background + smooth inward normal
    fg_mask = (a > 12).astype(np.uint8)
    dist = cv2.distanceTransform(fg_mask, cv2.DIST_L2, 5)
    dist_s = cv2.GaussianBlur(dist, (5, 5), 1.0)
    gx = cv2.Sobel(dist_s, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(dist_s, cv2.CV_32F, 0, 1, ksize=3)
    gnorm = np.hypot(gx, gy) + 1e-6
    nx = gx / gnorm
    ny = gy / gnorm

    # Measure interior green balance to auto-protect genuinely green-themed characters!
    interior = (dist > 5.0) & (a > 235.0)
    if np.any(interior):
        g_rel_int = rgb[interior, 1] - 0.5 * (rgb[interior, 0] + rgb[interior, 2])
        g_rel_p90 = float(np.percentile(g_rel_int, 90))
    else:
        g_rel_p90 = 0.0
    layer_is_non_green = despill_green and (g_rel_p90 < 8.0)

    # Candidate outer boundary band (strictly within 3.2px of transparent edge, plus 4.5px for green spill)
    cand_dist = 4.2 if layer_is_non_green else max_rim_dist
    cand_mask = (a >= 4.0) & (dist <= cand_dist)
    ys, xs = np.where(cand_mask)
    if len(ys) == 0:
        out = bleed_transparent_rgb(out, bleed_px=bleed_px)
        return out, {"ink_halo_px": 0, "despill_px": 0, "dust_px": 0}

    d_c = dist[ys, xs]
    nx_c = nx[ys, xs]
    ny_c = ny[ys, xs]
    a_c = a[ys, xs]
    rgb_c = rgb[ys, xs]
    lum_c = lum[ys, xs]

    # 2. Strictly-deeper 2D neighborhood disk (r<=2.5) + inward normal ray lookup
    #    Finds dark/pastel-gray anime lineart strictly INWARD from exterior halo pixels,
    #    including sharp wing spikes, corners, and tight hair curl cutouts!
    best_ink_lum = np.full(len(ys), 999.0, dtype=np.float32)
    best_ink_rgb = np.zeros((len(ys), 3), dtype=np.float32)
    has_ink = np.zeros(len(ys), dtype=bool)

    inward_rgb = np.zeros((len(ys), 3), dtype=np.float32)
    inward_lum = np.full(len(ys), 999.0, dtype=np.float32)
    has_inward_opaque = np.zeros(len(ys), dtype=bool)

    # 2A. 2D radius-2.5 stencil (20 offsets) — handles spikes/corners where 1D gradient bends
    offsets = [
        (dx, dy)
        for dy in range(-2, 3)
        for dx in range(-2, 3)
        if (dx != 0 or dy != 0) and (dx * dx + dy * dy <= 6)
    ]
    for dx, dy in offsets:
        sx = np.clip(xs + dx, 0, w - 1)
        sy = np.clip(ys + dy, 0, h - 1)
        d_s = dist[sy, sx]
        a_s = a[sy, sx]
        lum_s = lum[sy, sx]
        strictly_deeper = d_s > (d_c + 0.18)
        is_ink = strictly_deeper & (a_s >= 135.0) & (lum_s < ink_lum_thresh) & (lum_s < best_ink_lum)
        if np.any(is_ink):
            best_ink_lum[is_ink] = lum_s[is_ink]
            best_ink_rgb[is_ink] = rgb[sy[is_ink], sx[is_ink]]
            has_ink[is_ink] = True

    # 2B. Inward ray up to 3.5px deeper (handles thicker 2-3px white fringes & opaque interior color)
    for step in (1.2, 2.2, 3.2):
        sx = np.clip(np.rint(xs + nx_c * step).astype(np.int32), 0, w - 1)
        sy = np.clip(np.rint(ys + ny_c * step).astype(np.int32), 0, h - 1)
        d_s = dist[sy, sx]
        a_s = a[sy, sx]
        lum_s = lum[sy, sx]
        strictly_deeper = d_s > (d_c + 0.25)
        is_ink = strictly_deeper & (a_s >= 135.0) & (lum_s < ink_lum_thresh) & (lum_s < best_ink_lum)
        if np.any(is_ink):
            best_ink_lum[is_ink] = lum_s[is_ink]
            best_ink_rgb[is_ink] = rgb[sy[is_ink], sx[is_ink]]
            has_ink[is_ink] = True

        is_opq = strictly_deeper & (a_s >= 230.0) & (~has_inward_opaque)
        if np.any(is_opq):
            inward_rgb[is_opq] = rgb[sy[is_opq], sx[is_opq]]
            inward_lum[is_opq] = lum_s[is_opq]
            has_inward_opaque[is_opq] = True

    new_rgb = rgb_c.copy()
    new_a = a_c.copy()

    # 3A. Adaptive teal/green chroma despill on non-green layers (fixes curl gaps & V-notches!)
    despill_px = 0
    g_rel = rgb_c[:, 1] - 0.5 * (rgb_c[:, 0] + rgb_c[:, 2])
    g_exc = rgb_c[:, 1] - np.maximum(rgb_c[:, 0], rgb_c[:, 2])
    if layer_is_non_green:
        g_thresh = max(6.0, g_rel_p90 + 9.0)
        teal_mask = (g_rel > g_thresh) | (g_exc > 7.0)
        n_tm = int(teal_mask.sum())
        if n_tm > 0:
            despill_px += n_tm
            # Neutralize green excess toward purple/neutral balance (0.5*(R+B) + subtle baseline)
            target_g = np.clip(0.5 * (new_rgb[teal_mask, 0] + new_rgb[teal_mask, 2]) + min(0.0, g_rel_p90 * 0.5), 0.0, 255.0)
            new_rgb[teal_mask, 1] = np.minimum(new_rgb[teal_mask, 1], target_g)
            # Also subtly nudge overly-cyan R up toward B on dark purple ink edges so dark outlines match!
            r_deficit = (new_rgb[teal_mask, 2] - new_rgb[teal_mask, 0])
            boost_r = np.clip((g_rel[teal_mask] - g_thresh) * 0.45, 0.0, np.maximum(0.0, r_deficit * 0.55))
            new_rgb[teal_mask, 0] = np.clip(new_rgb[teal_mask, 0] + boost_r, 0.0, 255.0)
            # Fade pure chroma semi-transparent wisps
            semi_g = teal_mask & (a_c < 235.0) & (g_rel > g_thresh + 10.0)
            if np.any(semi_g):
                new_a[semi_g] *= (1.0 - np.clip((g_rel[semi_g] - g_thresh - 10.0) / 65.0, 0.0, 0.85))

    # Recompute luminance after green despill
    lum_post = 0.299 * new_rgb[:, 0] + 0.587 * new_rgb[:, 1] + 0.114 * new_rgb[:, 2]

    # 3B. Exterior White/Pale Halo Outside Dark/Pastel Anime Lineart (strictly within max_rim_dist!)
    in_rim = d_c <= max_rim_dist
    chroma_c = np.max(new_rgb, axis=1) - np.min(new_rgb, axis=1)
    # Semi-transparent boundary pixels outside dark/pastel ink are classic matte halos;
    # opaque pixels (alpha >= 242) are ONLY treated as background leaks if they are strictly
    # within 2.0px of transparency, neutral white/gray (chroma < 28 — protects warm skin/pink!),
    # and sitting directly outside strong dark ink (best_ink_lum < 148)!
    semi_halo = in_rim & has_ink & (a_c < 242.0) & (lum_post > best_ink_lum + 18.0) & ((lum_post > 105.0) | (a_c < 220.0))
    opaque_white_leak = (
        (d_c <= 2.0)
        & has_ink
        & (a_c >= 242.0)
        & (best_ink_lum < 148.0)
        & (lum_post > best_ink_lum + 42.0)
        & (lum_post > 165.0)
        & (chroma_c < 28.0)
    )
    halo_ink = semi_halo | opaque_white_leak
    ink_halo_px = int(halo_ink.sum())
    if ink_halo_px > 0:
        hi = halo_ink
        l_p = lum_post[hi]
        l_i = best_ink_lum[hi]

        # Smooth ramp: 0 at +16 lum above ink, 1 at +52 lum above ink
        t = np.clip((l_p - l_i - 16.0) / 36.0, 0.0, 1.0)

        # True white-matte alpha recovery: pure white leak (lum >= 246) -> alpha ~ 0,
        # mid-gray 50% AA pixel -> clean 50% alpha in true dark ink color!
        w_cov = np.clip((246.0 - l_p) / np.maximum(35.0, 246.0 - l_i), 0.0, 1.0)

        # Clean ink target RGB (also despilled if layer is non-green!)
        ink_target = best_ink_rgb[hi].copy()
        if layer_is_non_green:
            ig_rel = ink_target[:, 1] - 0.5 * (ink_target[:, 0] + ink_target[:, 2])
            bad_ig = ig_rel > max(5.0, g_rel_p90 + 8.0)
            if np.any(bad_ig):
                ink_target[bad_ig, 1] = np.clip(0.5 * (ink_target[bad_ig, 0] + ink_target[bad_ig, 2]), 0.0, 255.0)

        new_rgb[hi] = new_rgb[hi] * (1.0 - t[:, None]) + ink_target * t[:, None]
        new_a[hi] = new_a[hi] * ((1.0 - t) + t * w_cov)

    # 3C. Soft Decontamination for Semi-Transparent White-Matted Edges on Non-White Fills (skin/ears/clothes)
    rem_white = (
        in_rim
        & (~halo_ink)
        & has_inward_opaque
        & (a_c <= 228.0)
        & (inward_lum < 216.0)
        & (lum_post > inward_lum + 20.0)
    )
    n_rw = int(rem_white.sum())
    if n_rw > 0:
        despill_px += n_rw
        rw = rem_white
        t_w = np.clip((lum_post[rw] - inward_lum[rw] - 16.0) / 44.0, 0.0, 1.0)
        new_rgb[rw] = new_rgb[rw] * (1.0 - t_w[:, None]) + inward_rgb[rw] * t_w[:, None]
        very_bright = lum_post[rw] > 224.0
        if np.any(very_bright):
            idx_rw = np.where(rw)[0][very_bright]
            w_cov2 = np.clip((248.0 - lum_post[idx_rw]) / np.maximum(34.0, 248.0 - inward_lum[idx_rw]), 0.0, 1.0)
            new_a[idx_rw] = new_a[idx_rw] * ((1.0 - t_w[very_bright]) + t_w[very_bright] * w_cov2)

    zeroed = new_a < 2.0
    new_a[zeroed] = 0.0
    new_rgb[zeroed] = 0.0

    out[ys, xs, :3] = np.clip(np.rint(new_rgb), 0, 255).astype(np.uint8)
    out[ys, xs, 3] = np.clip(np.rint(new_a), 0, 255).astype(np.uint8)

    # 4. Tiny detached pale/faint matte dust removal (<= 14px specks far from main body)
    dust_px = 0
    if clean_dust:
        a_post = out[:, :, 3]
        bin_fg = (a_post > 10).astype(np.uint8)
        num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(bin_fg, connectivity=8)
        if num_labels > 2:
            main_mask = np.zeros_like(bin_fg)
            for lbl in range(1, num_labels):
                if stats[lbl, cv2.CC_STAT_AREA] >= 40:
                    main_mask[labels == lbl] = 1
            if main_mask.any():
                near_main = cv2.dilate(main_mask, np.ones((9, 9), np.uint8), iterations=1) > 0
                for lbl in range(1, num_labels):
                    area = int(stats[lbl, cv2.CC_STAT_AREA])
                    if area <= 14:
                        comp = labels == lbl
                        if not np.any(comp & near_main):
                            mean_a = float(a_post[comp].mean())
                            c_rgb = out[comp, :3].astype(np.float32)
                            mean_lum = float((0.299 * c_rgb[:, 0] + 0.587 * c_rgb[:, 1] + 0.114 * c_rgb[:, 2]).mean())
                            if mean_a < 130.0 or mean_lum > 205.0:
                                out[comp] = 0
                                dust_px += area

    # 5. Propagate clean nearest-opaque border RGB into adjacent alpha==0 padding (zero WebP/mipmap halo!)
    out = bleed_transparent_rgb(out, bleed_px=bleed_px)

    return out, {
        "ink_halo_px": ink_halo_px,
        "despill_px": despill_px,
        "dust_px": dust_px,
    }


def defringe_project(
    project_dir: str | Path,
    *,
    backup_subdir: str = "peels/pre_defringe_backup",
    restore_from_backup: bool = False,
    only_active: bool = True,
    dry_run: bool = False,
) -> dict[str, dict]:
    proj = Path(project_dir)
    layers_dir = proj / "layers"
    if not layers_dir.exists():
        raise FileNotFoundError(f"Layers directory not found: {layers_dir}")

    target_files: list[Path] = []
    if only_active and (layers_dir / "layers_manifest.json").exists():
        manifest = json.loads((layers_dir / "layers_manifest.json").read_text(encoding="utf-8"))
        seen = set()
        for item in manifest.get("layers", []):
            fn = item.get("file")
            if fn and fn not in seen and (layers_dir / fn).exists():
                seen.add(fn)
                target_files.append(layers_dir / fn)
        ov_path = layers_dir / "custom_overlays.json"
        if ov_path.exists():
            ov_data = json.loads(ov_path.read_text(encoding="utf-8"))
            ov_list = ov_data if isinstance(ov_data, list) else ov_data.get("overlays", [])
            for item in ov_list:
                fn = item.get("file")
                if fn and fn not in seen and (layers_dir / fn).exists():
                    seen.add(fn)
                    target_files.append(layers_dir / fn)
    else:
        target_files = sorted(layers_dir.glob("*.png"))

    backup_dir = proj / backup_subdir
    if not dry_run and not backup_dir.exists():
        backup_dir.mkdir(parents=True, exist_ok=True)

    summary: dict[str, dict] = {}
    for path in target_files:
        src_path = (backup_dir / path.name) if (restore_from_backup and (backup_dir / path.name).exists()) else path
        arr = np.array(Image.open(src_path).convert("RGBA"))
        if should_skip_defringe(path.stem):
            # Still bleed transparent RGB cleanly on bright layers (e.g. sclera/highlights) without altering alpha/colors!
            cleaned = bleed_transparent_rgb(arr, bleed_px=8)
            stats = {"ink_halo_px": 0, "despill_px": 0, "dust_px": 0}
        else:
            cleaned, stats = defringe_rgba_array(arr)

        summary[path.name] = stats
        if not dry_run:
            bak_path = backup_dir / path.name
            if not bak_path.exists():
                shutil.copy2(path, bak_path)
            Image.fromarray(cleaned, mode="RGBA").save(path)

    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description="Clean exterior white-outline halos, chroma spill & transparent-white bleed")
    ap.add_argument("project_dir", help="Project directory, e.g. projects/lavender_dragon")
    ap.add_argument("--all-pngs", action="store_true", help="Process all PNGs in layers/, not just active manifest + overlays")
    ap.add_argument("--from-backup", action="store_true", help="Read source images from peels/pre_defringe_backup/ before cleaning")
    ap.add_argument("--dry-run", action="store_true", help="Report halo counts without modifying files")
    args = ap.parse_args()

    res = defringe_project(
        args.project_dir,
        only_active=not args.all_pngs,
        restore_from_backup=args.from_backup,
        dry_run=args.dry_run,
    )
    print(f"{'Layer':<26} {'InkHalo':>8} {'Despill':>8} {'Dust':>6}")
    tot_i = tot_d = tot_u = 0
    for fn, st in sorted(res.items(), key=lambda kv: -(kv[1]["ink_halo_px"] + kv[1]["despill_px"])):
        tot_i += st["ink_halo_px"]
        tot_d += st["despill_px"]
        tot_u += st["dust_px"]
        if st["ink_halo_px"] + st["despill_px"] + st["dust_px"] > 0:
            print(f"{fn:<26} {st['ink_halo_px']:>8} {st['despill_px']:>8} {st['dust_px']:>6}")
    mode_lbl = "DRY-RUN" if args.dry_run else "CLEANED"
    print(f"[{mode_lbl}] Total: ink_halo={tot_i}, despill={tot_d}, dust={tot_u}")


if __name__ == "__main__":
    main()
