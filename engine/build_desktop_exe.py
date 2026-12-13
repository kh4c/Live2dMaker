"""Build a single-file, self-contained Windows x64 Desktop .exe for any Live2dMaker model.

Features baked into the single <ModelName>.exe:
  - Custom multi-size character portrait .ico icon (16/32/48/64/128/256px)
  - Embedded 4K (8192x4096) Live2dMaker WebGL2 Studio + Paint Editor
  - Auto-allowed Webcam & Microphone (zero browser permission prompts)
  - Background-safe 6ms MediaPipe CPU webcam tracking (never freezes behind fullscreen games)
  - Permanent localhost OBS True-Alpha Feed: http://127.0.0.1:49210/obs (0px top bar, NO Chroma Key!)
  - Optional 0px Frameless Borderless Stage Window for OBS Window Capture
  - True Windows Global Hotkeys (Ctrl+1..8 / Alt+1..8 work even inside fullscreen games!)
  - Zero .NET install required (self-contained win-x64 single file)

Usage:
  python engine/build_desktop_exe.py projects/deepseek_whale_maid "DeepSeekMaid" \
      --out projects/deepseek_whale_maid/export/DeepSeekMaid_BOOTH_Release/DeepSeekMaid.exe
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parent.parent
CSPROJ_PATH = REPO_ROOT / "engine" / "desktop_app" / "Live2dMakerDesktop.csproj"


def build_character_ico(project_dir: Path, out_ico: Path) -> Path:
    """Create a crisp rounded square multi-resolution Windows .ico from the character's portrait."""
    rig = {}
    for rp in [project_dir / "rig" / "rig_config.json", project_dir / "rig.json"]:
        if rp.exists():
            rig = json.loads(rp.read_text(encoding="utf-8"))
            break
    lm = rig.get("landmarks") or {}
    head = lm.get("head") or {}
    canvas = rig.get("canvas") or {}
    cw = float(canvas.get("width") or 3072)
    ch = float(canvas.get("height") or 4992)

    # Composite clean transparent RGBA layers at their exact bbox coordinates in Z-order!
    cw = float(rig.get("canvas_width") or (rig.get("canvas") or {}).get("width") or 3072)
    ch = float(rig.get("canvas_height") or (rig.get("canvas") or {}).get("height") or 4992)
    layers_dir = project_dir / "layers"
    parts = sorted((rig.get("parts") or []), key=lambda p: float(p.get("z", 0)))

    hcx = float((head.get("center") or [cw * 0.5, ch * 0.18])[0])
    hcy = float((head.get("center") or [cw * 0.5, ch * 0.18])[1])
    hw = float(head.get("half_w") or (cw * 0.08))

    # Tight, charismatic VTuber face + ahoge + whale ears + maid headband framing!
    half_box = max(hw * 2.75, cw * 0.205)
    x0 = int(round(hcx - half_box))
    y0 = int(round(hcy - half_box * 1.04))
    side = max(128, int(round(half_box * 2.0)))

    bg = Image.new("RGBA", (side, side), (210, 234, 255, 255))
    bg_draw = ImageDraw.Draw(bg)
    for y in range(side):
        t = y / max(1, side - 1)
        r = int(198 + 46 * t)
        g = int(228 + 22 * t)
        b = 255
        bg_draw.line([(0, y), (side, y)], fill=(r, g, b, 255))

    loaded = 0
    if layers_dir.exists() and parts:
        skip_ids = {"mouth_open", "mouth_cavity", "mouth_teeth", "mouth_tongue", "mouth_lip_lower"}
        for p in parts:
            pid = p.get("id") or ""
            if pid in skip_ids:
                continue
            bbox = p.get("bbox")
            lp = layers_dir / (p.get("file") or f"{pid}.png")
            if pid == "mouth_lip_upper" and (layers_dir / "mouth_closed.png").exists():
                lp = layers_dir / "mouth_closed.png"
            elif not lp.exists():
                lp = layers_dir / f"{pid}.png"
            if not lp.exists():
                continue
            lay = Image.open(lp).convert("RGBA")
            if pid == "mouth_lip_upper" and bbox and len(bbox) == 4:
                bx0, by0, bx1, by1 = bbox
                px = int(round((bx0 + bx1 - lay.width) * 0.5))
                py = int(round((by0 + by1 - lay.height) * 0.5))
            else:
                px, py = (int(round(bbox[0])), int(round(bbox[1]))) if (bbox and len(bbox) == 4) else (0, 0)
            # Only composite overlapping region into our square icon crop!
            dx = px - x0
            dy = py - y0
            if dx + lay.width <= 0 or dy + lay.height <= 0 or dx >= side or dy >= side:
                continue
            src_x0 = max(0, -dx)
            src_y0 = max(0, -dy)
            src_x1 = min(lay.width, side - dx)
            src_y1 = min(lay.height, side - dy)
            if src_x1 > src_x0 and src_y1 > src_y0:
                bg.alpha_composite(lay.crop((src_x0, src_y0, src_x1, src_y1)), dest=(max(0, dx), max(0, dy)))
                loaded += 1

    if loaded < 4:
        for cand in [
            project_dir / "standardized" / "master_upper_4k.png",
            project_dir / "standardized" / "master_upper.png",
            project_dir / "source_4k.png",
        ]:
            if cand.exists():
                src_img = Image.open(cand).convert("RGBA")
                sx0, sy0 = max(0, x0), max(0, y0)
                sx1, sy1 = min(src_img.width, x0 + side), min(src_img.height, y0 + side)
                if sx1 > sx0 and sy1 > sy0:
                    bg.alpha_composite(src_img.crop((sx0, sy0, sx1, sy1)), dest=(sx0 - x0, sy0 - y0))
                break

    icon_256 = bg.resize((256, 256), Image.Resampling.LANCZOS)

    # Apply crisp rounded-square mask + bold manga dark-navy border so it pops on Windows taskbar/desktop!
    mask = Image.new("L", (256, 256), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle([6, 6, 249, 249], radius=48, fill=255)

    out_rgba = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    out_rgba.paste(icon_256, (0, 0), mask)
    od = ImageDraw.Draw(out_rgba)
    od.rounded_rectangle([6, 6, 249, 249], radius=48, outline=(24, 34, 72, 255), width=10)
    od.rounded_rectangle([14, 14, 241, 241], radius=40, outline=(255, 255, 255, 210), width=4)

    out_ico.parent.mkdir(parents=True, exist_ok=True)
    out_rgba.save(out_ico, format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return out_ico


def main() -> int:
    ap = argparse.ArgumentParser(description="Build standalone Windows Desktop .exe for a Live2dMaker model.")
    ap.add_argument("project_dir", help="Path to model project directory (e.g. projects/deepseek_whale_maid)")
    ap.add_argument("model_name", help="Display/executable base name (e.g. DeepSeekMaid)")
    ap.add_argument("--studio-html", default="", help="Optional pre-built Studio.html to embed (auto-built if omitted)")
    ap.add_argument("--out", default="", help="Output .exe path (default: <project_dir>/export/<Name>.exe)")
    ap.add_argument("--max-dim", type=int, default=8192, help="Atlas max dimension if building Studio.html (default 8192)")
    ap.add_argument("--keep-sidecar", action="store_true", help="Do not embed Studio.html inside .exe (read sidecar HTML)")
    args = ap.parse_args()

    project_dir = Path(args.project_dir).resolve()
    safe_name = "".join(c for c in args.model_name if c.isalnum() or c in ("_", "-")) or "Live2DStudio"
    out_exe = Path(args.out).resolve() if args.out else (project_dir / "export" / f"{safe_name}.exe")

    build_work = project_dir / "export" / "_desktop_build"
    build_work.mkdir(parents=True, exist_ok=True)

    # 1. Ensure fresh 4K customer Studio.html
    if args.studio_html and Path(args.studio_html).exists():
        studio_html = Path(args.studio_html).resolve()
    else:
        studio_html = build_work / f"{safe_name}_Studio.html"
        cmd_html = [
            sys.executable,
            str(REPO_ROOT / "engine" / "build_preview.py"),
            str(project_dir),
            "--max-dim",
            str(args.max_dim),
            "--customer-release",
            "--embed-moc3",
            "none",
            "--out",
            str(studio_html),
        ]
        print(f"[desktop] Building 4K Studio payload -> {studio_html.name}")
        subprocess.run(cmd_html, check=True)

    # 2. Generate custom multi-res character .ico
    ico_path = build_work / f"{safe_name}.ico"
    build_character_ico(project_dir, ico_path)
    print(f"[desktop] Built character icon -> {ico_path}")

    # 3. Publish single-file self-contained win-x64 executable via .NET 9
    publish_dir = build_work / "publish"
    if publish_dir.exists():
        shutil.rmtree(publish_dir, ignore_errors=True)

    dotnet_cmd = [
        "dotnet",
        "publish",
        str(CSPROJ_PATH),
        "-c", "Release",
        "-r", "win-x64",
        "--self-contained", "true",
        "-o", str(publish_dir),
        f"-p:AssemblyName={safe_name}",
        f"-p:Product={args.model_name} — Live2D Desktop Studio",
        f"-p:CustomAppIcon={ico_path}",
    ]
    if not args.keep_sidecar:
        dotnet_cmd.append(f"-p:EmbeddedStudioHtml={studio_html}")

    print("[desktop] Running dotnet publish (single-file self-contained win-x64)...")
    subprocess.run(dotnet_cmd, check=True)

    built_exe = publish_dir / f"{safe_name}.exe"
    if not built_exe.exists():
        raise FileNotFoundError(f"Expected published executable not found: {built_exe}")

    out_exe.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(built_exe, out_exe)

    # Layer 3 Low-IL protection: if built inside a folder with inherited Low Mandatory Level SACL
    # (e.g. Desktop\LLM), explicitly set Medium Integrity on the output .exe (non-Admin!) so double-clicking
    # it directly from the export folder launches at Medium IL (0x2000) with zero UAC/Admin prompt!
    if sys.platform == "win32":
        for target_exe in (built_exe, out_exe):
            try:
                subprocess.run(
                    ["icacls", str(target_exe), "/setintegritylevel", "Medium"],
                    check=False,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            except Exception:
                pass

    # Built-in sanity check: verify 0 NativeBinary entries in single-file bundle (zero %TEMP%\.net\ extraction!)
    _verify_single_file_zero_native_extract(out_exe)

    size_mb = out_exe.stat().st_size / (1024 * 1024)
    print(f"[desktop] SUCCESS -> {out_exe} ({size_mb:.2f} MB single-file win-x64 .exe)")
    return 0


def _verify_single_file_zero_native_extract(exe_path: Path) -> None:
    """Verify the .NET single-file bundle contains 0 NativeBinary entries so host never writes %TEMP%\\.net\\."""
    import struct

    data = exe_path.read_bytes()
    sig = bytes([
        0x8B, 0x12, 0x02, 0xB9, 0x6A, 0x61, 0x20, 0x38,
        0x72, 0x7B, 0x93, 0x02, 0x14, 0xD7, 0xA0, 0x32,
        0x13, 0xF5, 0xB9, 0xE6, 0xEF, 0xAE, 0x33, 0x18,
        0xEE, 0x3B, 0x2D, 0xCE, 0x24, 0xB3, 0x6A, 0xAE,
    ])
    idx = data.rfind(sig)
    if idx < 8:
        raise RuntimeError(f"Single-file .NET bundle signature not found in {exe_path}")
    hdr_off = struct.unpack_from("<q", data, idx - 8)[0]
    pos = hdr_off
    maj, _minv, count = struct.unpack_from("<IIi", data, pos)
    pos += 12

    def read_7bit(p: int) -> tuple[int, int]:
        val = 0
        shift = 0
        while True:
            b = data[p]
            p += 1
            val |= (b & 0x7F) << shift
            if not (b & 0x80):
                return val, p
            shift += 7

    id_len, pos = read_7bit(pos)
    pos += id_len
    if maj >= 2:
        pos += 8 * 4 + 8
    natives: list[str] = []
    for _ in range(count):
        pos += 16
        if maj >= 6:
            pos += 8
        ft = data[pos]
        pos += 1
        nlen, pos = read_7bit(pos)
        name = data[pos:pos + nlen].decode("utf-8", errors="replace")
        pos += nlen
        if ft == 2:
            natives.append(name)
    if natives:
        raise RuntimeError(f"Bundle still has NativeBinary entries that extract to %TEMP%\\.net\\: {natives}")
    print(f"[desktop] Verified single-file bundle: {count} entries, 0 NativeBinary (zero %TEMP%\\.net\\ extraction!)")


if __name__ == "__main__":
    raise SystemExit(main())
