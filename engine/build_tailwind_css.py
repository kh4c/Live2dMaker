"""Compile a zero-runtime, 100% offline static Tailwind CSS bundle for Live2dMaker Studio.

Replaces the external Tailwind Play CDN runtime JS (<script src="...tailwindcss.min.js">)
which previously ran a live DOM MutationObserver + JIT CSS compiler at boot (~13% CPU spike)
and broke offline usage.

Usage:
  python engine/build_tailwind_css.py
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

ENGINE_DIR = Path(__file__).resolve().parent
OUT_CSS = ENGINE_DIR / "studio_tailwind.min.css"


def build_static_tailwind() -> Path:
    npx = shutil.which("npx.cmd") or shutil.which("npx")
    if not npx:
        raise RuntimeError("Node.js / npx not found on PATH — cannot compile static Tailwind CSS.")

    with tempfile.TemporaryDirectory(prefix="l2d_tw_") as td:
        tmp = Path(td)
        in_css = tmp / "input.css"
        in_css.write_text(
            "@tailwind base;\n@tailwind components;\n@tailwind utilities;\n",
            encoding="utf-8",
        )
        cfg_js = tmp / "tailwind.config.js"
        content_files = [
            (ENGINE_DIR / name).as_posix()
            for name in (
                "preview_template.html",
                "camera_bridge.js",
                "part_painter.js",
                "studio_exporter.js",
                "studio_i18n.js",
            )
            if (ENGINE_DIR / name).exists()
        ]
        cfg_js.write_text(
            "module.exports = {\n"
            f"  content: {content_files!r},\n"
            "  theme: { extend: {} },\n"
            "  plugins: [],\n"
            "};\n",
            encoding="utf-8",
        )

        cmd = [
            npx,
            "--yes",
            "tailwindcss@3.4.17",
            "-c",
            str(cfg_js),
            "-i",
            str(in_css),
            "-o",
            str(OUT_CSS),
            "--minify",
        ]
        print("[tailwind] Compiling static offline CSS ->", OUT_CSS.name)
        subprocess.run(cmd, check=True)

    size_kb = OUT_CSS.stat().st_size / 1024.0
    print(f"[tailwind] SUCCESS -> {OUT_CSS} ({size_kb:.1f} KB minified static CSS)")
    return OUT_CSS


if __name__ == "__main__":
    build_static_tailwind()
