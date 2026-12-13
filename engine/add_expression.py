"""
Live2dMaker - On-Demand Expression Overlay & Prop Attachment Helper (`live2d-express` skill).

Takes a chroma-keyed or transparent PNG overlay/prop (e.g., star eyes, heart eyes, tears,
microphone, game console, cat ears), chroma-keys & crops it cleanly into `layers/`,
registers it inside `layers/extras_manifest.json` with a `.exp3.json` toggle definition,
and automatically re-runs `auto_rig.py` so it appears immediately in the Live2D Studio
and exports cleanly as a Cubism `.exp3.json`.
"""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from auto_rig import build_rig
from extract_layers import align_to_reference, chroma_key_rgba, sample_bg_color, upscale_rgba_crisp_anime


def add_expression_overlay(
    project_dir: str,
    image_path: str,
    expr_id: str,
    label: str,
    exp3_filename: str,
    z_order: int = 86,
    group: str = "Accessories",
    role: str = "extra_overlay",
    clip_by: str | None = None,
    head_follow: float = 1.0,
    parallax: tuple[float, float] = (0.98, 0.82),
    hide_highlights: bool = False,
    align_to_master: bool = True,
    default_on: bool = False,
):
    proj = Path(project_dir)
    layer_dir = proj / "layers"
    std_dir = proj / "standardized"
    master = np.array(Image.open(std_dir / "master_upper.png").convert("RGB"))
    mH, mW = master.shape[:2]

    # Honor 2x upscaled canvas_size from layers_manifest.json when present!
    manifest_path = layer_dir / "layers_manifest.json"
    W, H = mW, mH
    if manifest_path.exists():
        mdata = json.loads(manifest_path.read_text(encoding="utf-8"))
        cs = mdata.get("canvas_size")
        if cs and len(cs) == 2:
            W, H = int(cs[0]), int(cs[1])

    src_im = Image.open(image_path)
    if src_im.mode == "RGBA":
        rgba = np.array(src_im)
        if (rgba.shape[0], rgba.shape[1]) != (H, W):
            rgba = cv2.resize(rgba, (W, H), interpolation=cv2.INTER_LANCZOS4)
    else:
        rgb = np.array(src_im.convert("RGB"))
        if (rgb.shape[0], rgb.shape[1]) != (mH, mW):
            rgb = cv2.resize(rgb, (mW, mH), interpolation=cv2.INTER_LANCZOS4)
        bg_rgb, key_mode = sample_bg_color(rgb)
        if align_to_master:
            rgb, shift = align_to_reference(rgb, master)
            print(f"Aligned overlay '{expr_id}' to master: shift={shift}")
        rgba_1x = chroma_key_rgba(rgb, bg_rgb, key_mode)
        if (H, W) != (mH, mW):
            rgba = upscale_rgba_crisp_anime(rgba_1x, scale=float(H) / float(mH), preserve_glow=False)
            if (rgba.shape[0], rgba.shape[1]) != (H, W):
                rgba = cv2.resize(rgba, (W, H), interpolation=cv2.INTER_LANCZOS4)
        else:
            rgba = rgba_1x

    ys, xs = np.where(rgba[:, :, 3] > 6)
    if len(xs) == 0:
        raise RuntimeError(f"Overlay image '{image_path}' produced empty alpha mask!")
    pad = 4
    bx0 = max(0, int(np.min(xs)) - pad)
    by0 = max(0, int(np.min(ys)) - pad)
    bx1 = min(W, int(np.max(xs)) + pad + 1)
    by1 = min(H, int(np.max(ys)) + pad + 1)
    cropped = rgba[by0:by1, bx0:bx1]

    part_id = f"extra_{expr_id}"
    part_file = f"{part_id}.png"
    Image.fromarray(cropped, mode="RGBA").save(layer_dir / part_file)

    extras_path = layer_dir / "extras_manifest.json"
    if extras_path.exists():
        ext = json.loads(extras_path.read_text(encoding="utf-8"))
    else:
        ext = {"layers": [], "expressions": []}

    # Replace existing entry with same id if re-generating
    ext["layers"] = [x for x in ext["layers"] if x["id"] != part_id]
    ext["expressions"] = [x for x in ext["expressions"] if x["id"] != f"expr_{expr_id}"]

    ext["layers"].append({
        "id": part_id,
        "name": label,
        "file": part_file,
        "group": group,
        "role": role,
        "z": z_order,
        "bbox": [bx0, by0, bx1, by1],
        "size": [bx1 - bx0, by1 - by0],
        "grid": [8, 8] if role == "head_accessory" else [6, 6],
        "clip_by": clip_by,
        "head_follow": head_follow,
        "parallax": list(parallax),
        "visible": True,
        "opacity": 1.0,
        "toggle_expr": f"expr_{expr_id}",
    })

    param_id = f"ParamExtra_{expr_id}"
    exp3_params = [{"Id": param_id, "Value": 1.0, "Blend": "Add"}]
    if hide_highlights:
        exp3_params.append({"Id": "ParamExprNoHighlight", "Value": 1.0, "Blend": "Add"})

    ext["expressions"].append({
        "id": f"expr_{expr_id}",
        "label": label,
        "file": exp3_filename if exp3_filename.endswith(".exp3.json") else f"{exp3_filename}.exp3.json",
        "param_id": param_id,
        "default": default_on,
        "kind": "overlay",
        "target_parts": [part_id],
        "hide_highlights": hide_highlights,
        "exp3_params": exp3_params,
    })

    extras_path.write_text(json.dumps(ext, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Registered extra overlay '{part_id}' + expression 'expr_{expr_id}' ({exp3_filename})")

    # Preserve existing character name if rig_config exists
    rig_path = proj / "rig" / "rig_config.json"
    cname = None
    if rig_path.exists():
        cname = json.loads(rig_path.read_text(encoding="utf-8")).get("name")
    build_rig(str(proj), cname)


def main():
    ap = argparse.ArgumentParser(description="Attach an expression overlay or prop to a Live2dMaker rig")
    ap.add_argument("project_dir")
    ap.add_argument("--image", required=True, help="Path to chroma-keyed or transparent overlay PNG/JPG")
    ap.add_argument("--id", required=True, help="Short ASCII slug (e.g. star_eyes, mic, console)")
    ap.add_argument("--label", required=True, help="Display label (e.g. 'Star Eyes (星星眼)')")
    ap.add_argument("--exp3", required=True, help="Output .exp3.json filename (e.g. '星星眼.exp3.json')")
    ap.add_argument("--z", type=int, default=86, help="Z-order (e.g. 53 for eye overlays, 88 for handheld props)")
    ap.add_argument("--group", default="Accessories", help="Layer group (Eyes, Accessories, Props)")
    ap.add_argument("--role", default="extra_overlay", help="Deform role (extra_overlay, head_accessory)")
    ap.add_argument("--clip-by", default=None, help="Optional stencil mask layer id (e.g. face_base)")
    ap.add_argument("--head-follow", type=float, default=1.0, help="1.0 attaches to head, 0.0 attaches to body")
    ap.add_argument("--parallax", default="0.98,0.82", help="px,py head parallax")
    ap.add_argument("--hide-highlights", action="store_true", help="Suppress eye highlights when active")
    ap.add_argument("--no-align", action="store_true", help="Skip ECC alignment against master")
    ap.add_argument("--default-on", action="store_true", help="Enable by default")
    args = ap.parse_args()

    px, py = [float(x) for x in args.parallax.split(",")]
    add_expression_overlay(
        args.project_dir,
        args.image,
        args.id,
        args.label,
        args.exp3,
        z_order=args.z,
        group=args.group,
        role=args.role,
        clip_by=args.clip_by,
        head_follow=args.head_follow,
        parallax=(px, py),
        hide_highlights=args.hide_highlights,
        align_to_master=not args.no_align,
        default_on=args.default_on,
    )


if __name__ == "__main__":
    main()
