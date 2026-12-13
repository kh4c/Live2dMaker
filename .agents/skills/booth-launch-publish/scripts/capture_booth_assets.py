"""Capture transparent 4K WebGL2 renders, Light Mode UI, and bbox-accurate isolated PSD tiles for BOOTH.pm.

Usage:
  python .agents/skills/booth-launch-publish/scripts/capture_booth_assets.py \
    --project projects/deepseek_whale_maid \
    --studio projects/deepseek_whale_maid/export/DeepSeekMaid_BOOTH_Release/DeepSeekMaid_Studio.html \
    --out scratch/booth_assets
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright


def set_pose_and_step(page, params: dict, exprs: dict | None = None, steps: int = 42) -> None:
    """Apply pose + expressions and advance physics with 2-arg stepPhysics(dt, timeSec)."""
    page.evaluate(
        """([params, exprs, steps]) => {
          mode = "manual";
          if (typeof RIG !== "undefined" && Array.isArray(RIG.expressions)) {
            for (const ex of RIG.expressions) {
              const on = (exprs && Object.prototype.hasOwnProperty.call(exprs, ex.id))
                ? !!exprs[ex.id]
                : !!ex.default;
              EXPR_TARGET[ex.id] = on;
              EXPR_VAL[ex.id] = on ? 1.0 : 0.0;
            }
          }
          const defaults = {
            ParamAngleX: 0, ParamAngleY: 0, ParamAngleZ: 0,
            ParamBodyAngleX: 0, ParamBodyAngleY: 0, ParamBodyAngleZ: 0,
            ParamEyeLOpen: 1, ParamEyeROpen: 1,
            ParamEyeLSmile: 0, ParamEyeRSmile: 0,
            ParamEyeBallX: 0, ParamEyeBallY: 0,
            ParamBrowLY: 0, ParamBrowRY: 0,
            ParamMouthOpenY: 0, ParamMouthForm: 0.15,
            ParamVowelA: 0, ParamVowelI: 0, ParamVowelU: 0, ParamVowelE: 0, ParamVowelO: 0,
            MouthX: 0, MouthPucker: 0, CheekPuff: 0,
            ParamBreath: 0.5,
          };
          const merged = Object.assign({}, defaults, params || {});
          for (const [k, v] of Object.entries(merged)) {
            TARGET_P[k] = v;
            P[k] = v;
          }
          if (typeof stepPhysics === "function") {
            let t = 2.0;
            for (let i = 0; i < steps; i++) {
              t += 1.0 / 60.0;
              stepPhysics(1.0 / 60.0, t);
            }
          }
          if (typeof renderFrame === "function") renderFrame();
        }""",
        [params, exprs or {}, steps],
    )


def snap_canvas_transparent(page, dst: Path) -> None:
    page.wait_for_timeout(80)
    page.locator("#glCanvas").screenshot(path=str(dst), omit_background=True)


def prepare_clean_stage_page(browser, studio_html: Path, w: int, h: int):
    page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=1.0)
    page.goto(studio_html.as_uri() + "?streamer=1&obs=1&bg=transparent&lang=en", wait_until="domcontentloaded")
    page.wait_for_function(
        "() => !!window.__studioSettings && typeof renderFrame === 'function' && atlasReady",
        timeout=25000,
    )
    page.wait_for_timeout(700)
    page.add_style_tag(
        content="""
      html, body, #stageWrap, #glCanvas {
        background: transparent !important;
        background-image: none !important;
      }
      #streamerDock, #toastHost, #obsQuickStepsCard, #cameraGuidanceCard, #camPipWrap,
      .studio-header, #workspacePanel, #htmlPopupMenu {
        display: none !important;
        opacity: 0 !important;
      }
    """
    )
    page.evaluate(
        """() => {
      applyStageBackdrop("studio-transparent", false);
      setStreamerMode(true, { silent: true, obsLock: true, frame: "bust" });
      if (typeof _canvasSizeDirty !== "undefined") _canvasSizeDirty = true;
      resizeCanvases();
    }"""
    )
    page.wait_for_timeout(200)
    return page


def build_isolated_psd_tiles(
    rig_json: Path,
    layers_dir: Path,
    out_dir: Path,
    headwear_layer: str = "extra_headband",
) -> None:
    """Composite isolated PSD layer groups at their exact 4K rig_config bbox positions."""
    tile_dir = out_dir / "psd_tiles"
    tile_dir.mkdir(parents=True, exist_ok=True)

    rc = json.loads(rig_json.read_text(encoding="utf-8"))
    cw = int(rc.get("canvas_size", [3072, 4992])[0])
    ch = int(rc.get("canvas_size", [3072, 4992])[1])
    parts_by_id = {p["id"]: p for p in rc.get("parts", [])}

    def crop_rgba(img: Image.Image, pad: int = 36, max_dim: int = 580) -> Image.Image:
        bbox = img.getbbox()
        if not bbox:
            return img.resize((max_dim, max_dim), Image.Resampling.LANCZOS)
        x0 = max(0, bbox[0] - pad)
        y0 = max(0, bbox[1] - pad)
        x1 = min(img.width, bbox[2] + pad)
        y1 = min(img.height, bbox[3] + pad)
        c = img.crop((x0, y0, x1, y1))
        scale = min(max_dim / max(1, c.width), max_dim / max(1, c.height))
        nw = max(1, int(round(c.width * scale)))
        nh = max(1, int(round(c.height * scale)))
        return c.resize((nw, nh), Image.Resampling.LANCZOS)

    def composite_layers(names: list[str], out_name: str, pad: int = 36, max_dim: int = 580) -> None:
        canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        placed = 0
        for n in names:
            p = layers_dir / f"{n}.png"
            if not p.exists():
                continue
            im = Image.open(p).convert("RGBA")
            if im.width == cw and im.height == ch:
                canvas.alpha_composite(im)
            else:
                meta = parts_by_id.get(n)
                if meta and isinstance(meta.get("bbox"), list) and len(meta["bbox"]) == 4:
                    bx0, by0, bx1, by1 = [int(round(v)) for v in meta["bbox"]]
                    tw, th = max(1, bx1 - bx0), max(1, by1 - by0)
                    if im.width != tw or im.height != th:
                        im = im.resize((tw, th), Image.Resampling.LANCZOS)
                    canvas.alpha_composite(im, (bx0, by0))
                else:
                    canvas.alpha_composite(im)
            placed += 1
        if placed > 0:
            crop_rgba(canvas, pad=pad, max_dim=max_dim).save(tile_dir / out_name)

    hw_candidates = [headwear_layer, "extra_headband", "halo", "headband"]
    hw_chosen = next((n for n in hw_candidates if n and (layers_dir / f"{n}.png").exists()), None)
    if hw_chosen:
        composite_layers([hw_chosen], "headband.png", pad=30)
    else:
        composite_layers(["bangs_center"], "headband.png", pad=30)

    composite_layers(["bangs_center"], "bangs.png", pad=30)
    composite_layers(["side_hair_l", "side_hair_r"], "side_hair.png", pad=36)
    composite_layers(
        [
            "eye_l_sclera", "eye_r_sclera",
            "eye_l_iris", "eye_r_iris",
            "eye_l_highlight", "eye_r_highlight",
            "eye_l_lash_lower", "eye_r_lash_lower",
            "eye_l_lash_upper", "eye_r_lash_upper",
            "brow_l", "brow_r",
        ],
        "eyes_brows.png",
        pad=45,
    )
    composite_layers(["ear_l", "ear_r"], "whale_ears.png", pad=45)
    composite_layers(["face_base", "nose", "mouth_lip_upper", "mouth_lip_lower"], "face_base.png", pad=36)
    composite_layers(["neck", "body"], "body_maid.png", pad=50)
    composite_layers(["back_hair_veil"], "back_hair.png", pad=45)
    print(f"[booth-assets] Bbox-accurate isolated PSD tiles saved -> {tile_dir}")


def _resolve_studio_html(project_dir: Path, studio_arg: str | None) -> Path:
    if studio_arg:
        return Path(studio_arg).resolve()
    candidates = sorted((project_dir / "export").glob("*_BOOTH_Release/*_Studio.html"))
    if candidates:
        return candidates[0].resolve()
    candidates = sorted(project_dir.glob("*_Studio.html"))
    if candidates:
        return candidates[0].resolve()
    raise FileNotFoundError(f"Could not locate *_Studio.html under {project_dir}; pass --studio explicitly.")


def capture_assets(
    project_dir: Path,
    studio_html: Path,
    out_dir: Path,
    headwear_expr: str = "expr_headband",
    headwear_layer: str = "extra_headband",
    paint_part: str = "bangs_center",
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    rig_json = project_dir / "rig" / "rig_config.json"
    layers_dir = project_dir / "layers"

    build_isolated_psd_tiles(rig_json, layers_dir, out_dir, headwear_layer=headwear_layer)
    base_expr = {headwear_expr: True} if headwear_expr and headwear_expr.lower() != "none" else {}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        # 1. Static Front Full Body (tall unclipped portrait for BOOTH thumbnail left + banner)
        page = prepare_clean_stage_page(browser, studio_html, 1080, 1760)
        page.evaluate("""() => { frameStreamerView("full"); }""")
        set_pose_and_step(page, {"ParamMouthForm": 0.28}, base_expr, steps=48)
        snap_canvas_transparent(page, out_dir / "full_body_tall.png")
        page.close()
        print("[booth-assets] full_body_tall.png captured (Static Front)")

        # 2. Static Front Big Close-Up Upper Body (for BOOTH thumbnail right + banner + YouTube cover)
        page = prepare_clean_stage_page(browser, studio_html, 1280, 1520)
        page.evaluate(
            """() => {
          const lm = RIG.landmarks || {};
          const head = lm.head || {};
          const hx = (head.center && head.center[0]) || CANVAS_W * 0.5;
          const hy = (head.center && head.center[1]) || CANVAS_H * 0.175;
          snapStageToPoint(hx, hy + 250, 2.55);
        }"""
        )
        set_pose_and_step(page, {"ParamMouthForm": 0.35}, base_expr, steps=48)
        snap_canvas_transparent(page, out_dir / "hero_closeup_upper.png")
        page.close()
        print("[booth-assets] hero_closeup_upper.png captured (Static Front)")

        # 3. Expressive Hero Bust (optional variant)
        page = prepare_clean_stage_page(browser, studio_html, 1140, 1320)
        page.evaluate(
            """() => {
          frameStreamerView("bust");
          viewZoom *= 1.05;
          viewPan.y -= 0.04;
        }"""
        )
        set_pose_and_step(
            page,
            {
                "ParamAngleX": -8, "ParamAngleY": 4, "ParamAngleZ": 5,
                "ParamBodyAngleX": -2.5, "ParamBodyAngleZ": 1.8,
                "ParamEyeBallX": 0.14, "ParamEyeBallY": 0.04,
                "ParamMouthOpenY": 0.10, "ParamMouthForm": 0.55,
                "ParamVowelA": 0.12,
            },
            base_expr,
            steps=54,
        )
        snap_canvas_transparent(page, out_dir / "hero_bust.png")
        page.close()

        # 4. All 12 Standard Expressions (680x680 crisp close portraits)
        def with_hw(d: dict) -> dict:
            out = dict(base_expr)
            out.update(d)
            return out

        expr_specs = [
            ("01_happy",        with_hw({"expr_happy": True}),        {"ParamAngleX": 5, "ParamAngleZ": 5, "ParamMouthOpenY": 0.35, "ParamMouthForm": 0.85, "ParamVowelA": 0.45}),
            ("02_sad",          with_hw({"expr_sad": True}),          {"ParamAngleX": -5, "ParamAngleY": -4, "ParamAngleZ": -5, "ParamMouthForm": -0.5}),
            ("03_wide_eyed",    with_hw({"expr_wide_eyed": True}),    {"ParamAngleX": 0, "ParamAngleY": 3, "ParamMouthOpenY": 0.25, "ParamVowelO": 0.45}),
            ("04_half_eyes",    with_hw({"expr_half_eyes": True}),    {"ParamAngleX": -8, "ParamAngleZ": 3, "ParamEyeBallX": 0.22, "ParamMouthForm": 0.1}),
            ("05_blush",        with_hw({"expr_blush": True}),        {"ParamAngleX": 8, "ParamAngleZ": -4, "ParamEyeBallX": -0.22, "ParamMouthForm": 0.45}),
            ("06_gloom",        with_hw({"expr_gloom": True}),        {"ParamAngleX": -4, "ParamAngleY": -6, "ParamMouthForm": -0.35}),
            ("07_dark_eyes",    with_hw({"expr_dark_eyes": True}),    {"ParamAngleX": 4, "ParamAngleY": -4, "ParamMouthForm": 0.25}),
            ("08_no_highlight", with_hw({"expr_no_highlight": True}), {"ParamAngleX": -3, "ParamAngleY": -3, "ParamMouthForm": -0.15}),
            ("09_blank_eyes",   with_hw({"expr_blank_eyes": True}),   {"ParamAngleX": 0, "ParamAngleZ": -6, "ParamMouthOpenY": 0.30, "ParamVowelO": 0.55}),
            ("10_lean_forward", with_hw({"expr_lean_forward": True}), {"ParamAngleX": 6, "ParamAngleY": 5, "ParamMouthOpenY": 0.16, "ParamMouthForm": 0.55}),
            ("11_chibi",        with_hw({"expr_chibi": True}),        {"ParamAngleX": -6, "ParamAngleZ": 7, "ParamMouthOpenY": 0.25, "ParamMouthForm": 0.65, "ParamVowelA": 0.35}),
            ("12_headband_off", {headwear_expr: False} if headwear_expr and headwear_expr.lower() != "none" else {}, {"ParamAngleX": -7, "ParamAngleY": 3, "ParamAngleZ": 4, "ParamMouthForm": 0.45}),
        ]
        page = prepare_clean_stage_page(browser, studio_html, 680, 680)
        for fname, ex_map, p_map in expr_specs:
            page.evaluate(
                """(fname) => {
              const lm = RIG.landmarks || {};
              const head = lm.head || {};
              const hx = (head.center && head.center[0]) || CANVAS_W * 0.5;
              const hy = (head.center && head.center[1]) || CANVAS_H * 0.175;
              if (fname === "11_chibi") {
                snapStageToPoint(hx, CANVAS_H * 0.61, 2.55);
              } else if (fname === "10_lean_forward") {
                snapStageToPoint(hx, hy + 80, 2.55);
              } else {
                snapStageToPoint(hx, hy + 115, 3.05);
              }
            }""",
                fname,
            )
            set_pose_and_step(page, p_map, ex_map, steps=50)
            snap_canvas_transparent(page, out_dir / f"expr_{fname}.png")
        page.close()
        print("[booth-assets] 12 expression portraits captured")

        # 5. 3/4 Head Angles (Left, Front, Right - 680x740)
        page = prepare_clean_stage_page(browser, studio_html, 680, 740)
        angle_specs = [
            ("angle_left",  {"ParamAngleX": -26, "ParamAngleY": -3, "ParamAngleZ": -7, "ParamBodyAngleX": -7, "ParamEyeBallX": 0.28, "ParamMouthForm": 0.35}),
            ("angle_front", {"ParamAngleX":   0, "ParamAngleY":  2, "ParamAngleZ":  0, "ParamBodyAngleX":  0, "ParamEyeBallX": 0.00, "ParamMouthOpenY": 0.14, "ParamMouthForm": 0.50, "ParamVowelA": 0.2}),
            ("angle_right", {"ParamAngleX":  26, "ParamAngleY":  3, "ParamAngleZ":  7, "ParamBodyAngleX":  7, "ParamEyeBallX": -0.28, "ParamMouthForm": 0.35}),
        ]
        for fname, p_map in angle_specs:
            page.evaluate(
                """() => {
              const lm = RIG.landmarks || {};
              const head = lm.head || {};
              const hx = (head.center && head.center[0]) || CANVAS_W * 0.5;
              const hy = (head.center && head.center[1]) || CANVAS_H * 0.175;
              snapStageToPoint(hx, hy + 145, 2.85);
            }"""
            )
            set_pose_and_step(page, p_map, base_expr, steps=54)
            snap_canvas_transparent(page, out_dir / f"{fname}.png")
        page.close()
        print("[booth-assets] 3 head-angle renders captured")

        # 6. Analytical SDF Vowels A / I / U / E / O (440x380 macro lower-face crops)
        page = prepare_clean_stage_page(browser, studio_html, 440, 380)
        vowel_specs = [
            ("A", {"ParamMouthOpenY": 0.92, "ParamMouthForm": 0.25, "ParamVowelA": 1.0}),
            ("I", {"ParamMouthOpenY": 0.45, "ParamMouthForm": 0.82, "ParamVowelI": 1.0}),
            ("U", {"ParamMouthOpenY": 0.62, "ParamMouthForm": -0.28, "ParamVowelU": 1.0}),
            ("E", {"ParamMouthOpenY": 0.66, "ParamMouthForm": 0.58, "ParamVowelE": 1.0}),
            ("O", {"ParamMouthOpenY": 0.88, "ParamMouthForm": -0.18, "ParamVowelO": 1.0}),
        ]
        for vname, p_map in vowel_specs:
            page.evaluate(
                """() => {
              const lm = RIG.landmarks || {};
              const m = lm.mouth_kit || lm.mouth || {};
              const head = lm.head || {};
              const mx = (m.center && m.center[0]) || (head.center && head.center[0]) || (CANVAS_W * 0.5);
              const my = (m.center && m.center[1]) || ((head.center && head.center[1]) ? head.center[1] + 175 : CANVAS_H * 0.21);
              snapStageToPoint(mx, my - 12, 8.2);
            }"""
            )
            set_pose_and_step(page, p_map, base_expr, steps=40)
            snap_canvas_transparent(page, out_dir / f"vowel_{vname}.png")
        page.close()
        print("[booth-assets] 5 SDF vowel captures complete")

        # 7. Desktop .exe Remote Deck UI screenshot (2x HiDPI crop)
        dpage = browser.new_page(viewport={"width": 1360, "height": 860}, device_scale_factor=2.0)
        dpage.add_init_script("window.__L2D_DESKTOP_HOST__ = true; window.__L2D_DESKTOP_PORT__ = 49210;")
        dpage.goto(studio_html.as_uri() + "?lang=en", wait_until="domcontentloaded")
        dpage.wait_for_function("() => !!window.__studioSettings", timeout=25000)
        dpage.wait_for_timeout(1000)
        dpage.evaluate(
            """() => {
          openObsRemoteDeck(true);
          desktopObsClients = 1;
          desktopObsFeedClients = 1;
          updateDesktopObsBadgeUI();
          syncObsRemoteDeckUI();
        }"""
        )
        dpage.wait_for_timeout(300)
        dpage.locator("#obsRemoteDeck > div").first.screenshot(path=str(out_dir / "ui_remote_deck.png"))
        dpage.close()
        print("[booth-assets] ui_remote_deck.png captured")

        # 8. Light Atelier Studio Inspect & Paint (Slide 5 & Slide 7) + Light Mode Jelly & Hair Physics (Slide 7)
        upage = browser.new_page(viewport={"width": 1440, "height": 860}, device_scale_factor=1.5)
        upage.goto(studio_html.as_uri() + "?lang=en", wait_until="domcontentloaded")
        upage.wait_for_function("() => !!window.__studioSettings && atlasReady", timeout=25000)
        upage.wait_for_timeout(900)
        upage.evaluate(
            """(paintPart) => {
          if (typeof applyCharacterTheme === "function") applyCharacterTheme("light", false);
          if (typeof applyStageBackdrop === "function") applyStageBackdrop("studio-light", false);
          if (typeof openTab === "function") openTab("paint", paintPart);
        }""",
            paint_part,
        )
        upage.wait_for_timeout(650)
        upage.evaluate(
            """(paintPart) => {
          if (typeof applyCharacterTheme === "function") applyCharacterTheme("light", false);
          if (typeof applyStageBackdrop === "function") applyStageBackdrop("studio-light", false);
          if (typeof setPaintExpanded === "function") setPaintExpanded(false);
          const painter = window.__activePartPainter || (typeof partPainter !== "undefined" ? partPainter : null);
          if (painter) {
            if (painter.setBackdrop) painter.setBackdrop("light");
            if (painter.selectPart) painter.selectPart(paintPart, { fit: true });
            if (painter.render) painter.render();
          }
          const lm = RIG.landmarks || {};
          const head = lm.head || {};
          snapStageToPoint(
            (head.center && head.center[0]) || CANVAS_W * 0.5,
            ((head.center && head.center[1]) || CANVAS_H * 0.18) + CANVAS_H * 0.08,
            2.15
          );
          TARGET_P.ParamAngleX = 10; TARGET_P.ParamAngleY = 3;
          P.ParamAngleX = 10; P.ParamAngleY = 3;
          let t = 2.0;
          for (let i = 0; i < 36; i++) {
            t += 1.0 / 60.0;
            stepPhysics(1.0 / 60.0, t);
          }
          renderFrame();
        }""",
            paint_part,
        )
        upage.wait_for_timeout(350)
        upage.screenshot(path=str(out_dir / "ui_paint_light.png"))
        upage.screenshot(path=str(out_dir / "ui_editor_paint_light_big.png"))
        print("[booth-assets] ui_paint_light.png & ui_editor_paint_light_big.png captured")

        # Click Jelly & Hair tab via DOM text match (openTab("jelly") is not a valid ID!)
        upage.evaluate(
            """() => {
          const btns = Array.from(document.querySelectorAll("button"));
          const btn = btns.find(b => /Jelly\\s*&\\s*Hair/i.test(b.textContent || ""));
          if (btn) btn.click();
        }"""
        )
        upage.wait_for_timeout(400)
        upage.screenshot(path=str(out_dir / "ui_editor_physics_light_big.png"))
        upage.close()
        print("[booth-assets] ui_editor_physics_light_big.png captured")

        browser.close()
    print(f"[booth-assets] ALL BOOTH ASSETS CAPTURED -> {out_dir}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Capture transparent Live2D renders, Light UI, and PSD tiles for BOOTH.pm")
    ap.add_argument("--project", required=True, help="Project directory (e.g. projects/deepseek_whale_maid)")
    ap.add_argument("--studio", default=None, help="Path to standalone *_Studio.html (auto-detected if omitted)")
    ap.add_argument("--out", required=True, help="Output directory for captured PNG assets")
    ap.add_argument("--headwear-expr", default="expr_headband", help="Headwear toggle expression ID, or 'none'")
    ap.add_argument("--headwear-layer", default="extra_headband", help="Headwear layer name for PSD tile 1")
    ap.add_argument("--paint-part", default="bangs_center", help="Default part selected in Light Mode Paint UI")
    args = ap.parse_args()

    project_dir = Path(args.project).resolve()
    studio_html = _resolve_studio_html(project_dir, args.studio)
    capture_assets(
        project_dir=project_dir,
        studio_html=studio_html,
        out_dir=Path(args.out).resolve(),
        headwear_expr=args.headwear_expr,
        headwear_layer=args.headwear_layer,
        paint_part=args.paint_part,
    )


if __name__ == "__main__":
    main()
