"""Validate exported PSD, rig JSON, and compiled preview HTML JS syntax."""

import json
import re
import subprocess
import sys
from pathlib import Path
from PIL import Image


def validate(project_dir: str, html_path: str | None = None):
    proj = Path(project_dir)
    rig = json.loads((proj / "rig" / "rig_config.json").read_text(encoding="utf-8"))
    name = rig["name"]

    psd_path = proj / "export" / f"{name}_live2d_layers.psd"
    psd = Image.open(psd_path)
    print(f"PSD OK: {psd.format} {psd.size} {psd.mode} ({psd_path.stat().st_size / 1024:.1f} KB)")

    target_html = Path(html_path) if html_path else (proj / "rig" / "preview_studio.html")
    html = target_html.read_text(encoding="utf-8")
    for token in (
        "__RIG_JSON__",
        "__ATLAS_DATA_URI__",
        "__LOCAL_SERVER_MODE__",
        "/*__CUBISM_PENDULUM_JS__*/",
        "/*__CAMERA_BRIDGE_JS__*/",
        "__CAMERA_BRIDGE_JS__",
        "/*__PART_PAINTER_JS__*/",
        "__PART_PAINTER_JS__",
        "__PROJECT_SLUG__",
    ):
        assert token not in html, f"Unreplaced placeholder {token} in {target_html}"

    m = re.search(r'<script id="rig-data" type="application/json">(.*?)</script>', html, re.S)
    assert m, "Missing rig-data JSON script tag"
    parsed = json.loads(m.group(1))
    print(f"HTML Rig JSON OK: {parsed['name']}, {len(parsed['parts'])} parts")

    inline_scripts: list[tuple[int, str, str]] = []
    for idx, sm in enumerate(re.finditer(r"<script([^>]*)>(.*?)</script>", html, re.S | re.I)):
        attrs = sm.group(1) or ""
        body = sm.group(2) or ""
        if re.search(r"\bsrc\s*=", attrs, re.I):
            continue
        type_m = re.search(r'\btype\s*=\s*["\']([^"\']+)["\']', attrs, re.I)
        script_type = type_m.group(1).strip().lower() if type_m else ""
        if script_type and script_type not in ("text/javascript", "application/javascript", "module"):
            continue
        ext = ".mjs" if script_type == "module" else ".js"
        inline_scripts.append((idx, ext, body))

    assert inline_scripts, "Missing inline JS script tag"
    total_bytes = 0
    for block_num, (_tag_idx, ext, body) in enumerate(inline_scripts, start=1):
        tmp_js = proj / "rig" / f"_syntax_check_{block_num}{ext}"
        tmp_js.write_text(body, encoding="utf-8")
        try:
            res = subprocess.run(["node", "--check", str(tmp_js)], capture_output=True, text=True)
            if res.returncode != 0:
                print(f"JS SYNTAX ERROR in inline <script> block #{block_num}:\n", res.stderr)
                sys.exit(1)
            total_bytes += len(body)
        finally:
            tmp_js.unlink(missing_ok=True)
    print(f"Preview JS syntax OK: {len(inline_scripts)} inline script block(s) ({total_bytes} bytes)")


if __name__ == "__main__":
    pdir = sys.argv[1] if len(sys.argv) > 1 else "projects/aris_blue_archive"
    hp = sys.argv[2] if len(sys.argv) > 2 else None
    validate(pdir, hp)
