"""
Live2dMaker - Self-Contained Interactive Studio Preview Builder.

Bundles `rig/rig_config.json` + `rig/texture_00.png` (encoded as high-quality RGBA WebP)
into `engine/preview_template.html` to produce a zero-dependency WebGL2 Live2D preview
and simple visual part editor that works both inside Antigravity and in any browser.
"""

import argparse
import base64
import io
import json
import sys
from pathlib import Path

from PIL import Image


def _safe_script_json(obj) -> str:
    """Serialize JSON safely for inline <script type='application/json'> embedding."""
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/").replace("<!--", "<\\!--")


def _resolve_moc3_path(proj: Path, safe_name: str, embed_moc3: str | None) -> Path | None:
    if embed_moc3:
        low = str(embed_moc3).strip().lower()
        if low in ("none", "off", "false", "0"):
            return None
        if low != "auto":
            p = Path(embed_moc3)
            if p.exists() and p.is_file():
                return p
            raise FileNotFoundError(f"--embed-moc3 file not found: {embed_moc3}")
    # Auto-detect any compiled .moc3 already placed inside this project's cubism bundle or root
    candidates = [
        proj / "export" / f"{safe_name}_cubism_bundle" / f"{safe_name}.moc3",
        proj / "rig" / f"{safe_name}.moc3",
        proj / f"{safe_name}.moc3",
    ]
    for c in candidates:
        if c.exists() and c.is_file() and c.stat().st_size > 128:
            return c
    export_dir = proj / "export"
    if export_dir.exists():
        for m in sorted(export_dir.glob("*_cubism_bundle/*.moc3")):
            if m.is_file() and m.stat().st_size > 128:
                return m
    return None


def build_preview(project_dir: str, out_html: str | None = None,
                  max_atlas_dim: int = 4096, webp_quality: int = 96,
                  local_server_mode: bool = False,
                  embed_moc3: str | None = "auto",
                  customer_release: bool = False) -> Path:
    proj = Path(project_dir)
    rig_dir = proj / "rig"
    rig_path = rig_dir / "rig_config.json"
    atlas_path = rig_dir / "texture_00.png"
    engine_dir = Path(__file__).resolve().parent
    template_path = engine_dir / "preview_template.html"
    pendulum_js_path = engine_dir / "cubism_pendulum.js"
    camera_bridge_js_path = engine_dir / "camera_bridge.js"
    part_painter_js_path = engine_dir / "part_painter.js"
    studio_exporter_js_path = engine_dir / "studio_exporter.js"
    studio_i18n_js_path = engine_dir / "studio_i18n.js"
    studio_tailwind_css_path = engine_dir / "studio_tailwind.min.css"

    try:
        project_slug = proj.resolve().relative_to(engine_dir.parent).as_posix()
    except ValueError:
        project_slug = f"projects/{proj.name}"

    with open(rig_path, "r", encoding="utf-8") as f:
        rig_data = json.load(f)

    # Bake per-model saved editor settings if present inside this model's project folder
    settings_path = proj / "editor_settings.json"
    if settings_path.exists():
        try:
            saved_cfg = json.loads(settings_path.read_text(encoding="utf-8"))
            if isinstance(saved_cfg, dict):
                saved_cfg = {k: v for k, v in saved_cfg.items() if k not in ("painted_layers", "painted_layer_count")}
                rig_data["saved_settings"] = saved_cfg
        except Exception as exc:
            print(f"WARNING: Skipping invalid editor_settings.json: {exc}")

    im = Image.open(atlas_path).convert("RGBA")
    if max(im.size) > max_atlas_dim:
        scale = max_atlas_dim / float(max(im.size))
        im = im.resize((int(round(im.width * scale)), int(round(im.height * scale))),
                       Image.Resampling.LANCZOS)

    # Embed full Cubism / VTube Studio companion configs (+ optional .moc3) so offline browser
    # ZIP exports include .physics3.json, _idle.motion3.json, .vtube.json, and .moc3 with zero server!
    safe_name = str(rig_data.get("name", proj.name)).strip().replace(" ", "_") or "Live2DModel"
    tex_dim = max(im.size)
    tex_dir = f"{safe_name}.{tex_dim}"
    cubism_bundle = dict(rig_data.get("cubism_bundle") or {})
    cubism_bundle["tex_dir"] = tex_dir
    try:
        if str(engine_dir) not in sys.path:
            sys.path.insert(0, str(engine_dir))
        from export_bundle import build_idle_motion3_json, build_physics3_json, build_vtube_json  # noqa: E402
        cubism_bundle["physics3"] = build_physics3_json(rig_data)
        cubism_bundle["idle_motion3"] = build_idle_motion3_json()
        cubism_bundle["vtube"] = build_vtube_json(safe_name, rig_data)
    except Exception as exc:
        print(f"WARNING: Could not attach full cubism_bundle companions: {exc}")

    moc3_path = _resolve_moc3_path(proj, safe_name, embed_moc3)
    if moc3_path is not None:
        moc3_bytes = moc3_path.read_bytes()
        cubism_bundle["moc3_file"] = f"{safe_name}.moc3"
        cubism_bundle["moc3_b64"] = base64.b64encode(moc3_bytes).decode("ascii")
        print(f"Embedded compiled Cubism binary ({len(moc3_bytes)/1024:.1f} KB) -> {moc3_path.name}")
    rig_data["cubism_bundle"] = cubism_bundle

    rig_json = _safe_script_json(rig_data)

    buf = io.BytesIO()
    im.save(buf, format="WEBP", quality=webp_quality, method=4, exact=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    data_uri = f"data:image/webp;base64,{b64}"

    tpl = template_path.read_text(encoding="utf-8")
    pend_js = pendulum_js_path.read_text(encoding="utf-8") if pendulum_js_path.exists() else ""
    cam_js = (
        camera_bridge_js_path.read_text(encoding="utf-8").replace("__PROJECT_SLUG__", project_slug)
        if camera_bridge_js_path.exists()
        else ""
    )
    painter_js = (
        part_painter_js_path.read_text(encoding="utf-8").replace("__PROJECT_SLUG__", project_slug)
        if part_painter_js_path.exists()
        else ""
    )
    exporter_js = (
        studio_exporter_js_path.read_text(encoding="utf-8")
        if studio_exporter_js_path.exists()
        else ""
    )
    i18n_js = (
        studio_i18n_js_path.read_text(encoding="utf-8")
        if studio_i18n_js_path.exists()
        else ""
    )
    tw_css = (
        studio_tailwind_css_path.read_text(encoding="utf-8")
        if studio_tailwind_css_path.exists()
        else ""
    )

    html = (
        tpl.replace("__RIG_JSON__", rig_json)
           .replace("__ATLAS_DATA_URI__", data_uri)
           .replace("__LOCAL_SERVER_MODE__", "true" if local_server_mode else "false")
           .replace("__CUSTOMER_RELEASE_MODE__", "true" if customer_release else "false")
           .replace("/*__CUBISM_PENDULUM_JS__*/", pend_js)
           .replace("/*__STUDIO_TAILWIND_CSS__*/", tw_css)
    )

    if "/*__CAMERA_BRIDGE_JS__*/" in html:
        html = html.replace("/*__CAMERA_BRIDGE_JS__*/", cam_js)
    elif "__CAMERA_BRIDGE_JS__" in html:
        html = html.replace("__CAMERA_BRIDGE_JS__", cam_js)
    elif cam_js:
        # Backward-compatible injection before main inline <script>
        anchor = '<script id="rig-data"'
        if anchor in html:
            html = html.replace(anchor, f"<script>\n{cam_js}\n</script>\n  {anchor}", 1)
        elif "</body>" in html:
            html = html.replace("</body>", f"<script>\n{cam_js}\n</script>\n</body>", 1)

    if "/*__PART_PAINTER_JS__*/" in html:
        html = html.replace("/*__PART_PAINTER_JS__*/", painter_js)
    elif "__PART_PAINTER_JS__" in html:
        html = html.replace("__PART_PAINTER_JS__", painter_js)
    elif painter_js:
        # Backward-compatible injection before main inline <script>
        anchor = '<script id="rig-data"'
        if anchor in html:
            html = html.replace(anchor, f"<script>\n{painter_js}\n</script>\n  {anchor}", 1)
        elif "</body>" in html:
            html = html.replace("</body>", f"<script>\n{painter_js}\n</script>\n</body>", 1)

    if "/*__STUDIO_EXPORTER_JS__*/" in html:
        html = html.replace("/*__STUDIO_EXPORTER_JS__*/", exporter_js)
    elif exporter_js:
        anchor = '<script id="rig-data"'
        if anchor in html:
            html = html.replace(anchor, f"<script>\n{exporter_js}\n</script>\n  {anchor}", 1)
        elif "</body>" in html:
            html = html.replace("</body>", f"<script>\n{exporter_js}\n</script>\n</body>", 1)

    if "/*__STUDIO_I18N_JS__*/" in html:
        html = html.replace("/*__STUDIO_I18N_JS__*/", i18n_js)
    elif i18n_js:
        anchor = '<script id="rig-data"'
        if anchor in html:
            html = html.replace(anchor, f"<script>\n{i18n_js}\n</script>\n  {anchor}", 1)
        elif "</body>" in html:
            html = html.replace("</body>", f"<script>\n{i18n_js}\n</script>\n</body>", 1)

    html = html.replace("__PROJECT_SLUG__", project_slug)

    dst = Path(out_html) if out_html else (rig_dir / "preview_studio.html")
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(html, encoding="utf-8")
    print(f"Built preview studio ({len(html)/1024:.1f} KB, atlas={im.width}x{im.height}, webp_q={webp_quality}) -> {dst}")
    return dst


def main():
    ap = argparse.ArgumentParser(description="Build self-contained WebGL2 Live2D preview HTML")
    ap.add_argument("project_dir", help="Character project folder")
    ap.add_argument("--out", help="Optional output HTML path")
    ap.add_argument("--max-dim", type=int, default=4096, help="Max atlas resolution for preview (default: 4096)")
    ap.add_argument("--webp-quality", type=int, default=96, help="WebP quality 1-100 (default: 96)")
    ap.add_argument("--local-server", action="store_true", help="Enable local server save & MediaPipe stream")
    ap.add_argument("--embed-moc3", default="auto", help="Path to compiled .moc3 to embed for VTS ZIP export ('auto' detects bundle .moc3, 'none' disables)")
    ap.add_argument("--customer-release", action="store_true", help="Clean BOOTH/customer release HTML (hides dev server UI, honest Layers+JSON ZIP label)")
    args = ap.parse_args()
    build_preview(args.project_dir, args.out, args.max_dim, webp_quality=args.webp_quality, local_server_mode=args.local_server, embed_moc3=args.embed_moc3, customer_release=args.customer_release)


if __name__ == "__main__":
    main()
