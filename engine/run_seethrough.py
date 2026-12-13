"""
Live2dMaker - Shitagaki Lab `see-through` V3 High-Res Integration Runner.

Runs LayerDiff 3D V3 (`layerdifforg/seethroughv0.0.2_layerdiff3d`) and Marigold
anime pseudo-depth (`24yearsold/seethroughv0.0.1_marigold`) locally on CUDA,
while preserving:
  1. Stage-1 full-canvas RGBA layers (`front hair`, `back hair`, `head`, `neck`,
     `neckwear`, `topwear`, `handwear`, `bottomwear`, `legwear`, `footwear`,
     `tail`, `wings`, `objects`) mapped back to the exact input aspect ratio.
  2. Stage-2 NATIVE 1280x1280 cropped head layers (`headwear`, `face`, `irides`,
     `eyebrow`, `eyewhite`, `eyelash`, `eyewear`, `ears`, `earwear`, `nose`,
     `mouth`) saved BEFORE downscaling so 4K rigging keeps razor-sharp head art!
  3. Standard see-through layered PSD + visual contact sheet of all extracted layers.
"""

import argparse
import json
import math
import os
import os.path as osp
import sys
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parent.parent
SEETHROUGH_ROOT = REPO_ROOT / "third_party" / "see-through"
SEETHROUGH_COMMON = SEETHROUGH_ROOT / "common"
if str(SEETHROUGH_COMMON) not in sys.path:
    sys.path.insert(0, str(SEETHROUGH_COMMON))

from modules.layerdiffuse.diffusers_kdiffusion_sdxl import KDiffusionStableDiffusionXLPipeline
from modules.layerdiffuse.layerdiff3d import UNetFrameConditionModel
from modules.layerdiffuse.vae import TransparentVAE
from utils.cv import center_square_pad_resize, smart_resize
from utils.inference_utils import apply_marigold, further_extr
from utils.torch_utils import seed_everything

BODY_TAG_LIST = [
    "front hair", "back hair", "head", "neck", "neckwear",
    "topwear", "handwear", "bottomwear", "legwear", "footwear",
    "tail", "wings", "objects",
]
HEAD_TAG_LIST = [
    "headwear", "face", "irides", "eyebrow", "eyewhite",
    "eyelash", "eyewear", "ears", "earwear", "nose", "mouth",
]


def _crop_head_from_src(img: np.ndarray, xywh: list[int]):
    x, y, w, h = xywh
    ih, iw = img.shape[:2]
    x1, y1, x2, y2 = x, y, x + w, y + h
    if w < iw // 2:
        px = min(iw - x - w, x, w // 5)
        x1 = min(max(x - px, 0), iw)
        x2 = min(max(x + w + px, 0), iw)
    if h < ih // 2:
        py = min(ih - y - h, y, h // 5)
        y2 = min(max(y + h + py, 0), ih)
        y1 = min(max(y - py, 0), ih)
    return img[y1:y2, x1:x2], (int(x1), int(y1), int(x2), int(y2))


def _unpad_square_to_src(sq_rgba: np.ndarray, src_w: int, src_h: int, pad_size: tuple[int, int], pad_pos: tuple[int, int]) -> np.ndarray:
    """Undo center_square_pad_resize to return layer in exact source aspect ratio (at sq_rgba scale)."""
    res = sq_rgba.shape[0]
    sq_dim = float(pad_size[0])
    scale_to_sq = res / sq_dim
    px0 = int(round(pad_pos[0] * scale_to_sq))
    py0 = int(round(pad_pos[1] * scale_to_sq))
    cw = int(round(src_w * scale_to_sq))
    ch = int(round(src_h * scale_to_sq))
    px1 = min(res, px0 + cw)
    py1 = min(res, py0 + ch)
    return sq_rgba[py0:py1, px0:px1]


def save_contact_sheet(layer_files: list[tuple[str, Path]], out_path: Path, cell: int = 280):
    cols = 6
    rows = max(1, math.ceil(len(layer_files) / cols))
    sheet = Image.new("RGB", (cols * cell, rows * cell), (32, 36, 44))
    draw = ImageDraw.Draw(sheet)
    for idx, (label, fpath) in enumerate(layer_files):
        r, c = idx // cols, idx % cols
        ox, oy = c * cell, r * cell
        for ty in range(0, cell - 24, 16):
            for tx in range(0, cell, 16):
                col = (44, 48, 58) if ((tx // 16 + ty // 16) % 2 == 0) else (56, 61, 74)
                draw.rectangle([ox + tx, oy + ty, ox + min(tx + 16, cell), oy + min(ty + 16, cell - 24)], fill=col)
        im = Image.open(fpath).convert("RGBA")
        arr = np.array(im)
        ys, xs = np.where(arr[:, :, 3] > 12)
        if len(xs) > 10:
            im = im.crop((max(0, int(xs.min()) - 4), max(0, int(ys.min()) - 4),
                          min(im.width, int(xs.max()) + 5), min(im.height, int(ys.max()) + 5)))
            pw, ph = im.size
            sc = min((cell - 16) / max(pw, 1), (cell - 38) / max(ph, 1))
            nw, nh = max(1, int(pw * sc)), max(1, int(ph * sc))
            im_r = im.resize((nw, nh), Image.Resampling.LANCZOS)
            sheet.paste(im_r, (ox + (cell - nw) // 2, oy + (cell - 24 - nh) // 2), im_r)
            px_info = f"{pw}x{ph}"
        else:
            px_info = "EMPTY"
        draw.rectangle([ox, oy + cell - 24, ox + cell, oy + cell], fill=(20, 23, 30))
        draw.text((ox + 6, oy + cell - 18), f"{label} ({px_info})", fill=(228, 234, 244))
    sheet.save(out_path)
    print(f"Saved see-through contact sheet -> {out_path}")


def run_seethrough_v3(
    input_image: str,
    out_dir: str,
    resolution: int = 1280,
    resolution_depth: int = 768,
    inference_steps: int = 30,
    seed: int = 42,
    group_offload: bool = False,
    run_depth_psd: bool = True,
    repo_id_layerdiff: str = "layerdifforg/seethroughv0.0.2_layerdiff3d",
    repo_id_depth: str = "24yearsold/seethroughv0.0.1_marigold",
):
    inp_path = Path(input_image).resolve()
    out_root = Path(out_dir).resolve()
    os.chdir(SEETHROUGH_ROOT)
    seed_everything(seed)
    raw_dir = out_root / "raw"
    head_hr_dir = out_root / "head_hr"
    raw_dir.mkdir(parents=True, exist_ok=True)
    head_hr_dir.mkdir(parents=True, exist_ok=True)

    # Save under raw_dir/<stem> so apply_marigold & further_extr find files directly!
    stem = inp_path.stem
    work_dir = raw_dir / stem
    work_dir.mkdir(parents=True, exist_ok=True)

    print(f"[see-through] Loading LayerDiff 3D V3 ({repo_id_layerdiff}) in bf16 on CUDA (group_offload={group_offload})...")
    trans_vae = TransparentVAE.from_pretrained(repo_id_layerdiff, subfolder="trans_vae")
    unet = UNetFrameConditionModel.from_pretrained(repo_id_layerdiff, subfolder="unet")
    pipe = KDiffusionStableDiffusionXLPipeline.from_pretrained(
        repo_id_layerdiff, trans_vae=trans_vae, unet=unet, scheduler=None
    )
    pipe.vae.to(dtype=torch.bfloat16, device="cuda")
    pipe.trans_vae.to(dtype=torch.bfloat16, device="cuda")
    pipe.unet.to(dtype=torch.bfloat16, device="cuda")
    pipe.text_encoder.to(dtype=torch.bfloat16, device="cuda")
    pipe.text_encoder_2.to(dtype=torch.bfloat16, device="cuda")
    if group_offload:
        pipe.enable_group_offload("cuda", num_blocks_per_group=1)
    pipe.cache_tag_embeds()

    input_img = np.array(Image.open(inp_path).convert("RGBA"))
    src_h, src_w = input_img.shape[:2]
    print(f"[see-through] Input RGBA: {src_w}x{src_h}, inference resolution: {resolution}")

    fullpage, pad_size, pad_pos = center_square_pad_resize(input_img, resolution, return_pad_info=True)
    scale = pad_size[0] / float(resolution)
    Image.fromarray(fullpage).save(work_dir / "src_img.png")

    rng = torch.Generator(device=pipe.unet.device).manual_seed(seed)

    print(f"[see-through] Stage 1: Extracting {len(BODY_TAG_LIST)} body & macro hair layers at {resolution}x{resolution}...")
    stage1_out = pipe(
        strength=1.0,
        num_inference_steps=inference_steps,
        batch_size=1,
        generator=rng,
        guidance_scale=1.0,
        prompt=BODY_TAG_LIST,
        negative_prompt="",
        fullpage=fullpage,
        group_index=0,
    )
    stage1_imgs = stage1_out.images
    for rst, tag in zip(stage1_imgs, BODY_TAG_LIST):
        Image.fromarray(rst).save(work_dir / f"{tag}.png")

    head_img = stage1_imgs[2]
    head_mask = (head_img[..., -1] > 15).astype(np.uint8)
    if not np.any(head_mask):
        raise RuntimeError("Stage 1 returned empty head mask!")
    hx0, hy0, hw, hh = cv2.boundingRect(cv2.findNonZero(head_mask))

    hx = max(0, int(hx0 * scale) - pad_pos[0])
    hy = max(0, int(hy0 * scale) - pad_pos[1])
    hx2 = min(src_w, hx + int(hw * scale))
    hy2 = min(src_h, hy + int(hh * scale))
    input_head, (src_hx1, src_hy1, src_hx2, src_hy2) = _crop_head_from_src(input_img, [hx, hy, hx2 - hx, hy2 - hy])
    print(f"[see-through] Stage 2: High-res head crop from 4K source = [{src_hx1},{src_hy1},{src_hx2},{src_hy2}] ({src_hx2-src_hx1}x{src_hy2-src_hy1})")

    hx1_sq = int(src_hx1 / scale + pad_pos[0] / scale)
    hy1_sq = int(src_hy1 / scale + pad_pos[1] / scale)
    ih, iw = input_head.shape[:2]
    input_head_sq, h_pad_size, h_pad_pos = center_square_pad_resize(input_head, resolution, return_pad_info=True)
    Image.fromarray(input_head_sq).save(work_dir / "src_head.png")

    print(f"[see-through] Stage 2: Extracting {len(HEAD_TAG_LIST)} native {resolution}x{resolution} head layers...")
    stage2_out = pipe(
        strength=1.0,
        num_inference_steps=inference_steps,
        batch_size=1,
        generator=rng,
        guidance_scale=1.0,
        prompt=HEAD_TAG_LIST,
        negative_prompt="",
        fullpage=input_head_sq,
        group_index=1,
    )

    canvas = np.zeros((resolution, resolution, 4), dtype=np.uint8)
    py1, py2, px1, px2 = (np.array([h_pad_pos[1], h_pad_pos[1] + ih, h_pad_pos[0], h_pad_pos[0] + iw]) / scale).astype(np.int64)
    scale_size = (int(h_pad_size[0] / scale), int(h_pad_size[1] / scale))

    for rst, tag in zip(stage2_out.images, HEAD_TAG_LIST):
        # 1) Save UN-DOWNSCALED native high-res head layer (cropped out of square pad -> exact head crop aspect!)
        unpadded_hr = _unpad_square_to_src(rst, iw, ih, h_pad_size, h_pad_pos)
        Image.fromarray(unpadded_hr).save(head_hr_dir / f"{tag}.png")

        # 2) Also save standard full-canvas 1280 version for Marigold depth + PSD export!
        rst_down = smart_resize(rst, scale_size)[py1:py2, px1:px2]
        full = canvas.copy()
        h_fit = min(rst_down.shape[0], resolution - hy1_sq)
        w_fit = min(rst_down.shape[1], resolution - hx1_sq)
        full[hy1_sq:hy1_sq + h_fit, hx1_sq:hx1_sq + w_fit] = rst_down[:h_fit, :w_fit]
        Image.fromarray(full).save(work_dir / f"{tag}.png")

    # Free LayerDiff 3D VRAM before Marigold Depth!
    del pipe, trans_vae, unet
    torch.cuda.empty_cache()

    meta = {
        "input_image": str(inp_path),
        "src_size": [src_w, src_h],
        "resolution": resolution,
        "pad_size": [int(pad_size[0]), int(pad_size[1])],
        "pad_pos": [int(pad_pos[0]), int(pad_pos[1])],
        "head_crop_src_box": [src_hx1, src_hy1, src_hx2, src_hy2],
        "head_pad_size": [int(h_pad_size[0]), int(h_pad_size[1])],
        "head_pad_pos": [int(h_pad_pos[0]), int(h_pad_pos[1])],
        "body_tags": BODY_TAG_LIST,
        "head_tags": HEAD_TAG_LIST,
        "work_dir": str(work_dir),
        "head_hr_dir": str(head_hr_dir),
    }
    with open(out_root / "seethrough_meta.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    if run_depth_psd:
        print(f"[see-through] Running Marigold anime depth ({repo_id_depth}) & PSD stratification...")
        apply_marigold(
            str(inp_path), repo_id_depth, save_dir=str(raw_dir),
            seed=seed, resolution=resolution_depth, num_inference_steps=-1,
            group_offload=group_offload,
        )
        further_extr(str(work_dir), rotate=False, save_to_psd=True, tblr_split=True)

    # Render full visual contact sheet of all 24 raw layers (Stage 1 + native HR Stage 2!)
    sheet_items = []
    for tag in BODY_TAG_LIST:
        p = work_dir / f"{tag}.png"
        if p.exists():
            sheet_items.append((f"S1:{tag}", p))
    for tag in HEAD_TAG_LIST:
        p = head_hr_dir / f"{tag}.png"
        if p.exists():
            sheet_items.append((f"HR:{tag}", p))
    save_contact_sheet(sheet_items, out_root / "seethrough_contact_sheet.png")
    print(f"[see-through] SUCCESS! Outputs in {out_root}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Live2dMaker See-Through V3 High-Res Layer Decomposer")
    ap.add_argument("input_image", help="Path to 4K/HD RGBA portrait PNG")
    ap.add_argument("--out-dir", required=True, help="Output folder (e.g. projects/<slug>/seethrough)")
    ap.add_argument("--resolution", type=int, default=1280)
    ap.add_argument("--steps", type=int, default=30)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--group-offload", action="store_true")
    ap.add_argument("--skip-depth", action="store_true")
    args = ap.parse_args()
    run_seethrough_v3(
        args.input_image, args.out_dir,
        resolution=args.resolution, inference_steps=args.steps,
        seed=args.seed, group_offload=args.group_offload,
        run_depth_psd=not args.skip_depth,
    )
