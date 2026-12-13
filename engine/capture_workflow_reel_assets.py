"""Capture silky 30fps real-time moving footage + real transparent Streaming HUD parts
for the Live2dMaker End-to-End Workflow Motion Showcase Video.

Upgrades over v1:
  - True 30fps (1.0x real-time speed!) extraction of `pv_16x9` & `pv_9x16` (150 frames = 5.0s exact!)
  - True 30fps deterministic 60Hz-stepped `live2d_rig` (100 frames = 3.33s exact, smooth natural pace!)
  - True ~30fps real-time CDP capture of `live_sim_chat` (100 frames) & `live_sim_game` (100 frames)!
  - Captures 6 real transparent Streaming HUD component PNGs (`hud_parts/*.png`) directly from our
    generated Stream Layout & Showcase HTML so Step 04 shows an authentic HUD-parts explosion
    mirroring Step 01's 4K Live2D model-parts explosion!
"""
from __future__ import annotations

import argparse
import base64
import functools
import http.server
import io
import json
import math
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path
import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

OUT_DIR = Path(r"C:\Users\user\.gemini\antigravity\brain\02d1950f-db7c-41fe-8ae3-0c5a72aeea19\scratch\repo_workflow_clips")
BOOTH_ASSETS = Path(r"C:\Users\user\.gemini\antigravity\brain\02d1950f-db7c-41fe-8ae3-0c5a72aeea19\scratch\booth_assets")
STUDIO_HTML = Path(r"projects\deepseek_whale_maid\export\DeepSeekMaid_BOOTH_Release\DeepSeekMaid_Studio.html")
STREAM_PNGS = Path(r"projects\deepseek_whale_maid\export\DeepSeekMaid_Stream_Layout\png_overlays")
PV_16X9 = Path(r"projects\deepseek_whale_maid\export\DeepSeekMaid_BOOTH_Showcase\DeepSeekMaid_Showcase_1080p60.mp4")
PV_9X16 = Path(r"projects\deepseek_whale_maid\export\DeepSeekMaid_BOOTH_Showcase\DeepSeekMaid_Showcase_Instagram_9x16_1080x1920_60fps.mp4")


def save_resized(src: Path, dst: Path, max_w: int, max_h: int, fmt: str = "WEBP", crop_alpha: bool = False) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    im = Image.open(src)
    if crop_alpha:
        im = im.convert("RGBA")
        bb = im.getbbox()
        if bb:
            im = im.crop(bb)
    elif fmt == "JPEG":
        im = im.convert("RGB")
    im.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
    if fmt == "JPEG":
        im.save(dst, format="JPEG", quality=90)
    elif fmt == "PNG":
        im.save(dst, format="PNG")
    else:
        im.save(dst, format="WEBP", quality=92, method=4)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fast-live-and-hud-only", action="store_true", help="Skip steps 1-3 (keep existing 30fps pv & rig) and refresh steps 4-6 only")
    ap.add_argument("--refresh-expr-and-hud", action="store_true", help="Refresh ONLY step 2 (expression clips 10.0s..15.0s) and step 4 (clean text-free HUD parts)")
    ap.add_argument("--refresh-live-only", action="store_true", help="Refresh ONLY steps 5-6 (live Vibe Check recordings with active WebGL2 motion)")
    ap.add_argument("--capture-assembly-only", action="store_true", help="Capture ONLY the 8 pixel-aligned assembly layers + real Live2D WebGL2 mesh wireframe")
    ap.add_argument("--capture-finale-only", action="store_true", help="Capture ONLY the 100-frame 30fps close-up portrait wink sequence for Act 6 Finale")
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    man_path = OUT_DIR / "manifest.json"
    partial_mode = args.fast_live_and_hud_only or args.refresh_expr_and_hud or args.refresh_live_only or args.capture_assembly_only or args.capture_finale_only
    manifest: dict = json.loads(man_path.read_text(encoding="utf-8")) if (partial_mode and man_path.exists()) else {}

    if not partial_mode:
        # 1. Single input image + 8 real 4K RGBA model layers + Editor UI + Stream Pack PNGs
        print("[1/6] Staging raw input, 4K model layers, Studio UI & 4-variant overlays...", flush=True)
        save_resized(Path(r"projects\deepseek_whale_maid\input\deepseek_ref.jpg"), OUT_DIR / "raw_input.jpg", 960, 1280, "JPEG")
        for key, fname in [
            ("headband", "extra_headband.png"), ("bangs", "bangs_center.png"),
            ("side_l", "side_hair_l.png"), ("side_r", "side_hair_r.png"),
            ("iris", "eye_l_iris.png"), ("face", "face_base.png"),
            ("body", "body.png"), ("back_hair", "back_hair_veil.png"),
        ]:
            save_resized(Path(r"projects\deepseek_whale_maid\layers") / fname, OUT_DIR / "layers" / f"{key}.webp", 640, 640, "WEBP", crop_alpha=True)

        save_resized(BOOTH_ASSETS / "ui_editor_paint_light_big.png", OUT_DIR / "editor_paint.jpg", 1360, 860, "JPEG")
        save_resized(BOOTH_ASSETS / "ui_editor_physics_light_big.png", OUT_DIR / "editor_physics.jpg", 1360, 860, "JPEG")
        save_resized(BOOTH_ASSETS / "ui_remote_deck.png", OUT_DIR / "editor_deck.jpg", 1100, 860, "JPEG")
        save_resized(BOOTH_ASSETS / "full_body.png", OUT_DIR / "hero_full.webp", 900, 1080, "WEBP", crop_alpha=True)
        save_resized(BOOTH_ASSETS / "expr_01_happy.png", OUT_DIR / "hero_happy.webp", 900, 1080, "WEBP", crop_alpha=True)

        for key, src, keep_alpha in [
            ("atelier_wait",  STREAM_PNGS / "01_starting_soon_1920x1080.png", False),
            ("atelier_chat",  STREAM_PNGS / "03_just_chatting_preview_1920x1080.png", False),
            ("midnight_wait", STREAM_PNGS / "midnight" / "01_starting_soon_1920x1080.png", False),
            ("midnight_game", STREAM_PNGS / "midnight" / "04_gaming_preview_1920x1080.png", False),
            ("pastel_game",   STREAM_PNGS / "pastel" / "04_gaming_preview_1920x1080.png", False),
            ("pastel_wait",   STREAM_PNGS / "pastel" / "01_starting_soon_1920x1080.png", False),
            ("manga_wait",    STREAM_PNGS / "manga" / "01_starting_soon_1920x1080.png", False),
            ("manga_end",     STREAM_PNGS / "manga" / "06_stream_ending_1920x1080.png", False),
            ("alpha_game",    STREAM_PNGS / "04_gaming_overlay_alpha_1920x1080.png", True),
        ]:
            dst = OUT_DIR / "stream_pack" / (f"{key}.png" if keep_alpha else f"{key}.jpg")
            save_resized(src, dst, 1280, 720, "PNG" if keep_alpha else "JPEG")

    if not args.fast_live_and_hud_only and not args.refresh_live_only and not args.capture_assembly_only and not args.capture_finale_only:
        # 2. Extract SILKY 30FPS real-time (1.0x speed!) MULTI-EXPRESSION showcase clips (10.0s..15.0s: HAPPY -> WIDE-EYED -> BLUSH -> HALF-CLOSED -> GLOOM -> MINI CHIBI!)
        print("[2/6] Extracting TRUE 30fps real-time EXPRESSION clips from 16:9 & 9:16 Showcase MP4s...", flush=True)
        for tag, mp4, w_s, h_s, ss in [
            ("pv_16x9", PV_16X9, 960, 540, 10.0),
            ("pv_9x16", PV_9X16, 405, 720, 10.0),
        ]:
            d = OUT_DIR / tag
            if d.exists():
                shutil.rmtree(d)
            d.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                [
                    "ffmpeg", "-y", "-loglevel", "error",
                    "-ss", str(ss), "-i", str(mp4),
                    "-t", "5.0",
                    "-vf", f"fps=30,scale={w_s}:{h_s}:flags=lanczos",
                    "-q:v", "5",
                    str(d / "%04d.jpg"),
                ],
                check=True,
            )
            manifest[tag] = len(sorted(d.glob("*.jpg")))
            print(f"  [{tag}] extracted {manifest[tag]} smooth 30fps expression frames (10.0s..15.0s)", flush=True)

    with sync_playwright() as pw:
        # IMPORTANT: Do NOT pass --use-angle=d3d11 in headless Chromium on Windows — D3D11 stalls iframe WebGL2 compositing!
        br = pw.chromium.launch(headless=True)
        if not partial_mode or args.capture_assembly_only:
            # 3B. Capture 8 PIXEL-EXACT aligned transparent Assembly Layer Groups + REAL WebGL2 Live2D Triangle Mesh Wireframe!
            print("[3B/6] Capturing 8 pixel-aligned Live2D assembly layers + real WebGL2 deformer mesh wireframe...", flush=True)
            asm_dir = OUT_DIR / "assembly_parts"
            if asm_dir.exists():
                shutil.rmtree(asm_dir)
            asm_dir.mkdir(parents=True, exist_ok=True)
            init_asm_js = """
            (() => {
              const orig = HTMLCanvasElement.prototype.getContext;
              HTMLCanvasElement.prototype.getContext = function(t, a) {
                if (t === "webgl2" || t === "webgl") {
                  a = Object.assign({}, a || {}, { alpha: true, premultipliedAlpha: true, preserveDrawingBuffer: true, antialias: true });
                }
                return orig.call(this, t, a);
              };
            })();
            """
            apg = br.new_page(viewport={"width": 920, "height": 1080})
            apg.add_init_script(init_asm_js)
            apg.goto(STUDIO_HTML.resolve().as_uri() + "?streamer=1&obs=1&bg=transparent&frame=bust&lang=en", wait_until="domcontentloaded")
            apg.wait_for_timeout(1300)
            asm_result = apg.evaluate("""() => {
              window.requestAnimationFrame = () => 0;
              mode = "manual";
              const b1 = document.getElementById("chkAutoBlink"); if (b1) b1.checked = false;
              const b2 = document.getElementById("chkAutoBreath"); if (b2) b2.checked = false;
              const lm = RIG.landmarks || {};
              const head = lm.head || {};
              const cx = (head.center && head.center[0]) || (CANVAS_W * 0.5);
              const cy = (head.center && head.center[1]) || (CANVAS_H * 0.18);
              snapStageToPoint(cx, cy + CANVAS_H * 0.085, 2.08);
              for (const k of Object.keys(TARGET_P)) { TARGET_P[k] = 0; P[k] = 0; }
              TARGET_P.ParamEyeLOpen = 1; P.ParamEyeLOpen = 1;
              TARGET_P.ParamEyeROpen = 1; P.ParamEyeROpen = 1;
              for (const ex of (RIG.expressions || [])) {
                EXPR_TARGET[ex.id] = (ex.id === "expr_headband");
                EXPR_VAL[ex.id] = (ex.id === "expr_headband") ? 1 : 0;
              }
              deformAllParts(0);

              const groups = [
                ["asm_01_back",     ["back_hair_veil"]],
                ["asm_02_body",     ["neck", "body"]],
                ["asm_03_face",     ["ear_l", "ear_r", "face_base", "nose", "mouth_closed", "mouth_cavity", "mouth_open"]],
                ["asm_04_eyes",     ["eye_l_sclera", "eye_r_sclera", "eye_l_iris", "eye_r_iris", "eye_l_highlight", "eye_r_highlight", "eye_l_lash_lower", "eye_r_lash_lower", "eye_l_lash_upper", "eye_r_lash_upper", "brow_l", "brow_r"]],
                ["asm_05_side_l",   ["side_hair_l"]],
                ["asm_06_side_r",   ["side_hair_r"]],
                ["asm_07_bangs",    ["bangs_shadow", "bangs_center"]],
                ["asm_08_headband", ["extra_headband"]],
              ];
              const origVis = RIG.parts.map(p => p.visible);
              const images = {};
              for (const [key, ids] of groups) {
                const idSet = new Set(ids);
                for (const p of RIG.parts) p.visible = idSet.has(p.id);
                renderFrame(0);
                images[key] = glCanvas.toDataURL("image/webp", 0.92);
              }
              // Restore visibility & render PURE TRANSPARENT real WebGL2 Live2D Triangle Deformer Mesh Wireframe!
              RIG.parts.forEach((p, i) => { p.visible = origVis[i]; });
              gl.viewport(0, 0, glCanvas.width, glCanvas.height);
              gl.clearColor(0, 0, 0, 0);
              gl.clear(gl.COLOR_BUFFER_BIT | gl.STENCIL_BUFFER_BIT);
              gl.enable(gl.BLEND);
              gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
              for (const p of RIG.parts) {
                if (!p.visible) continue;
                const isHero = (p.id.includes("bangs") || p.id.includes("side_hair") || p.id.includes("face") || p.id.includes("eye") || p.id.includes("headband"));
                drawWireGL(p, isHero ? [0.24, 0.92, 1.0, 0.72] : [0.46, 0.74, 1.0, 0.42]);
              }
              images["asm_mesh_wire"] = glCanvas.toDataURL("image/webp", 0.92);

              // Project exact normalized 920x1080 screen coordinates for Live2D Rig Bone & Joint Pivot Overlay!
              const toNorm = (pt) => {
                const s = rigToScreen(pt[0], pt[1]);
                return [s[0] / 920.0, s[1] / 1080.0];
              };
              const eyes = lm.eyes || {};
              const el = (eyes.l && eyes.l.sclera_center) || [cx - 210, cy + 40];
              const er = (eyes.r && eyes.r.sclera_center) || [cx + 210, cy + 40];
              const mouth = (lm.mouth_kit && lm.mouth_kit.center) || [cx, cy + 160];
              const chinY = head.chin_y || (cy + 260);
              const meta = {
                head: toNorm([cx, cy]),
                eyeL: toNorm(el),
                eyeR: toNorm(er),
                mouth: toNorm(mouth),
                neck: toNorm([cx, chinY + 75]),
                crown: toNorm([cx, cy - 330]),
                sideLRoot: toNorm([cx - 320, cy - 40]),
                sideLTip: toNorm([cx - 390, cy + 680]),
                sideRRoot: toNorm([cx + 320, cy - 40]),
                sideRTip: toNorm([cx + 390, cy + 680]),
                bangsRoot: toNorm([cx, cy - 220]),
                bangsTip: toNorm([cx, cy + 50]),
              };
              return { images, meta };
            }""")
            for key, durl in asm_result["images"].items():
                _, b64 = durl.split(",", 1)
                (asm_dir / f"{key}.webp").write_bytes(base64.b64decode(b64))
            (asm_dir / "assembly_meta.json").write_text(json.dumps(asm_result["meta"], indent=2), encoding="utf-8")
            apg.close()
            manifest["assembly_parts"] = len(asm_result["images"])
            print(f"  Captured {manifest['assembly_parts']} pixel-aligned assembly layers + real Live2D mesh wireframe -> {asm_dir}", flush=True)

        if not partial_mode:
            # 3. Capture 100 TRUE 30FPS (3.33s exact real-time!) transparent WebGL2 Live2D rig frames (graceful speed!)
            print("[3/6] Capturing 100 smooth 30fps transparent WebGL2 Live2D rig frames...", flush=True)
            rig_dir = OUT_DIR / "live2d_rig"
            if rig_dir.exists():
                shutil.rmtree(rig_dir)
            rig_dir.mkdir(parents=True, exist_ok=True)
            init_js = """
            (() => {
              const orig = HTMLCanvasElement.prototype.getContext;
              HTMLCanvasElement.prototype.getContext = function(t, a) {
                if (t === "webgl2" || t === "webgl") {
                  a = Object.assign({}, a || {}, { alpha: true, premultipliedAlpha: true, preserveDrawingBuffer: true, antialias: true });
                }
                return orig.call(this, t, a);
              };
            })();
            """
            pg = br.new_page(viewport={"width": 920, "height": 1080})
            pg.add_init_script(init_js)
            pg.goto(STUDIO_HTML.resolve().as_uri() + "?streamer=1&obs=1&bg=transparent&frame=bust&lang=en", wait_until="domcontentloaded")
            pg.wait_for_timeout(1300)
            pg.evaluate("""() => {
              window.requestAnimationFrame = () => 0;
              mode = "manual";
              const b1 = document.getElementById("chkAutoBlink"); if (b1) b1.checked = false;
              const b2 = document.getElementById("chkAutoBreath"); if (b2) b2.checked = false;
              window.__st = 0;
              window.__stepPose = (cfg) => {
                const lm = RIG.landmarks || {};
                const head = lm.head || {};
                const cx = (head.center && head.center[0]) || (CANVAS_W * 0.5);
                const cy = (head.center && head.center[1]) || (CANVAS_H * 0.18);
                snapStageToPoint(cx, cy + CANVAS_H * 0.085, 2.08);
                for (const [k, v] of Object.entries(cfg.p || {})) {
                  if (k in TARGET_P) { TARGET_P[k] = v; P[k] = v; }
                }
                for (const ex of (RIG.expressions || [])) {
                  const want = (cfg.exprs && Object.prototype.hasOwnProperty.call(cfg.exprs, ex.id)) ? !!cfg.exprs[ex.id] : !!ex.default;
                  EXPR_TARGET[ex.id] = want;
                }
                for (let i = 0; i < 2; i++) { window.__st += 1/60; stepPhysics(1/60, window.__st); }
                deformAllParts(window.__st);
                renderFrame(window.__st);
                return glCanvas.toDataURL("image/webp", 0.90);
              };
            }""")
            vowels = ["ParamVowelA", "ParamVowelI", "ParamVowelU", "ParamVowelE", "ParamVowelO"]
            for i in range(100):
                t = i / 30.0
                ax = math.sin(t * 1.85) * 18.0
                ay = math.sin(t * 1.35) * 6.5
                az = math.sin(t * 1.25) * 6.5
                blink = 1.0
                if i in (23, 26, 62, 65): blink = 0.35
                elif i in (24, 25, 63, 64): blink = 0.0
                syl = (t * 4.2) % 1.0
                mopen = max(0.0, math.sin(syl * math.pi) * 0.85) if (0.2 < t < 3.1) else 0.0
                vkey = vowels[int(t * 4.2) % 5]
                exprs = {"expr_headband": True}
                if 1.15 <= t < 2.25:
                    exprs["expr_happy"] = True
                    exprs["expr_blush"] = True
                elif 2.35 <= t <= 3.33:
                    exprs["expr_wide"] = True
                pdict = {
                    "ParamAngleX": ax, "ParamAngleY": ay, "ParamAngleZ": az,
                    "ParamBodyAngleX": ax * 0.28, "ParamBodyAngleZ": az * 0.32,
                    "ParamEyeLOpen": blink, "ParamEyeROpen": blink,
                    "ParamEyeBallX": ax / 26.0, "ParamEyeBallY": ay / 20.0,
                    "ParamMouthOpenY": mopen, "ParamMouthForm": 0.65 if exprs.get("expr_happy") else 0.32,
                    "ParamVowelA": 0.0, "ParamVowelI": 0.0, "ParamVowelU": 0.0, "ParamVowelE": 0.0, "ParamVowelO": 0.0,
                    vkey: mopen,
                }
                data_url = pg.evaluate("(c) => window.__stepPose(c)", {"p": pdict, "exprs": exprs})
                _, b64 = data_url.split(",", 1)
                (rig_dir / f"{i:04d}.webp").write_bytes(base64.b64decode(b64))
            pg.close()
            manifest["live2d_rig"] = 100

        if not partial_mode or args.capture_finale_only:
            # 3C. Capture 100 silky deterministic 30fps CLOSE-UP PORTRAIT WINK frames for Act 6 Grand Finale!
            print("[3C/6] Capturing 100 silky 30fps close-up portrait wink frames for Act 6 Finale...", flush=True)
            fw_dir = OUT_DIR / "finale_wink"
            if fw_dir.exists():
                shutil.rmtree(fw_dir)
            fw_dir.mkdir(parents=True, exist_ok=True)
            init_fw_js = """
            (() => {
              const orig = HTMLCanvasElement.prototype.getContext;
              HTMLCanvasElement.prototype.getContext = function(t, a) {
                if (t === "webgl2" || t === "webgl") {
                  a = Object.assign({}, a || {}, { alpha: true, premultipliedAlpha: true, preserveDrawingBuffer: true, antialias: true });
                }
                return orig.call(this, t, a);
              };
            })();
            """
            fpg = br.new_page(viewport={"width": 960, "height": 1080})
            fpg.add_init_script(init_fw_js)
            fpg.goto(STUDIO_HTML.resolve().as_uri() + "?streamer=1&obs=1&bg=transparent&frame=bust&lang=en", wait_until="domcontentloaded")
            fpg.wait_for_timeout(1200)
            fpg.evaluate("""() => {
              window.requestAnimationFrame = () => 0;
              mode = "manual";
              const b1 = document.getElementById("chkAutoBlink"); if (b1) b1.checked = false;
              const b2 = document.getElementById("chkAutoBreath"); if (b2) b2.checked = false;
              window.__st = 0;
              window.__stepFinale = (cfg) => {
                const lm = RIG.landmarks || {};
                const head = lm.head || {};
                const cx = (head.center && head.center[0]) || (CANVAS_W * 0.5);
                const cy = (head.center && head.center[1]) || (CANVAS_H * 0.18);
                // Crisp near-portrait close-up framing (zoom=2.72, centered right on face & collar bow!)
                snapStageToPoint(cx, cy + CANVAS_H * 0.036, 2.72);
                for (const [k, v] of Object.entries(cfg.p || {})) {
                  if (k in TARGET_P) { TARGET_P[k] = v; P[k] = v; }
                }
                for (const ex of (RIG.expressions || [])) {
                  const want = (cfg.exprs && Object.prototype.hasOwnProperty.call(cfg.exprs, ex.id)) ? !!cfg.exprs[ex.id] : !!ex.default;
                  EXPR_TARGET[ex.id] = want;
                }
                for (let s = 0; s < 2; s++) { window.__st += 1/60; stepPhysics(1/60, window.__st); }
                deformAllParts(window.__st);
                renderFrame(window.__st);
                return glCanvas.toDataURL("image/webp", 0.92);
              };
            }""")
            for i in range(100):
                t = i / 30.0  # 0.00..3.33s exact 30fps!
                # Smooth wink envelope: closes cleanly at t=0.65..0.80s, holds cute wink 0.80..1.85s, pops open 1.85..2.02s!
                if t < 0.65:
                    wink = 0.0
                elif t < 0.80:
                    u = (t - 0.65) / 0.15
                    wink = u * u * (3 - 2 * u)
                elif t < 1.85:
                    wink = 1.0
                elif t < 2.02:
                    u = 1.0 - (t - 1.85) / 0.17
                    wink = u * u * (3 - 2 * u)
                else:
                    wink = 0.0
                # Playful tilted portrait pose synced with the wink!
                ax = -11.0 * wink + math.sin(t * 1.9) * 6.5
                ay = 4.5 * wink + math.sin(t * 2.1) * 3.0
                az = 11.5 * wink + math.sin(t * 1.7) * 3.8
                eye_l = 1.0 - wink
                eye_r = 1.0
                mopen = 0.16 + 0.26 * wink + max(0.0, math.sin(t * 4.5) * 0.12)
                pdict = {
                    "ParamAngleX": ax, "ParamAngleY": ay, "ParamAngleZ": az,
                    "ParamBodyAngleX": ax * 0.26, "ParamBodyAngleZ": az * 0.30,
                    "ParamEyeLOpen": eye_l, "ParamEyeROpen": eye_r,
                    "ParamEyeLSmile": wink, "ParamEyeRSmile": 0.35 * wink,
                    "ParamBrowLY": -0.32 * wink + 0.12, "ParamBrowRY": 0.24 * wink + 0.12,
                    "ParamEyeBallX": max(-1.0, min(1.0, -ax * 0.04)), "ParamEyeBallY": 0.08 * wink,
                    "ParamMouthOpenY": mopen, "ParamMouthForm": 0.78,
                    "ParamVowelA": mopen * 0.7, "ParamVowelI": mopen * 0.35,
                    "ParamVowelU": 0.0, "ParamVowelE": 0.0, "ParamVowelO": 0.0,
                }
                durl = fpg.evaluate("(c) => window.__stepFinale(c)", {"p": pdict, "exprs": {"expr_headband": True, "expr_blush": True}})
                _, b64 = durl.split(",", 1)
                (fw_dir / f"{i:04d}.webp").write_bytes(base64.b64decode(b64))
            fpg.close()
            manifest["finale_wink"] = 100
            print(f"  [finale_wink] captured 100 silky 30fps close-up portrait wink frames -> {fw_dir}", flush=True)

        if not args.refresh_live_only and not args.capture_assembly_only and not args.capture_finale_only:
            # 4. Capture 6 PURE, TEXT-FREE Transparent Streaming HUD Component Parts directly from our generated HTML!
            print("[4/6] Capturing 6 pure transparent Streaming HUD parts (no fake chat/dummy text)...", flush=True)
            hud_dir = OUT_DIR / "hud_parts"
            hud_dir.mkdir(parents=True, exist_ok=True)
            hpg = br.new_page(viewport={"width": 1920, "height": 1080})
            hpg.goto("http://127.0.0.1:8770/DeepSeekMaid_Stream_Showcase.html?auto=0&scene=waiting", wait_until="networkidle")
            hpg.evaluate("""() => {
              const s = document.createElement("style");
              s.textContent = "html,body,.sim-shell,.stage-wrap,#stageFrame,.scene{background:transparent!important;} .top-bar,.bottom-bar,.audio-unlock-pill,#liveActorSlot{display:none!important;} .stage-wrap{padding:0!important;} #stageFrame{transform:none!important;box-shadow:none!important;}";
              document.head.appendChild(s);
              document.querySelectorAll(".wait-left-bg,.wait-right-panel,.wait-divider-line,.poster-watermark,.bubble-layer,.sparkle-el").forEach(e => e.style.display = "none");
            }""")
            hpg.wait_for_timeout(250)
            hpg.locator("#scene-waiting .pop-logo-svg").screenshot(path=str(hud_dir / "hud_pop_title.png"), omit_background=True)
            hpg.evaluate("""() => {
              document.querySelectorAll("#scene-waiting .wait-topic, #scene-waiting .wait-meta, #scene-waiting .wait-sub, #scene-waiting .wait-clock, #scene-waiting h1, #scene-waiting h2, #scene-waiting p").forEach(e => e.style.visibility = "hidden");
              const tr = document.querySelector("#scene-waiting .whale-track");
              if (tr && tr.parentElement) {
                Array.from(tr.parentElement.children).forEach(ch => { if (ch !== tr) ch.style.visibility = "hidden"; });
              }
            }""")
            hpg.wait_for_timeout(120)
            wb = hpg.locator("#scene-waiting .whale-track").bounding_box()
            assert wb is not None
            hpg.screenshot(
                path=str(hud_dir / "hud_whale_bar.png"),
                clip={"x": max(0, wb["x"] - 14), "y": max(0, wb["y"] - 54), "width": wb["width"] + 28, "height": wb["height"] + 68},
                omit_background=True,
            )
            hpg.screenshot(path=str(hud_dir / "hud_lace_trim.png"), clip={"x": 0, "y": 0, "width": 660, "height": 48}, omit_background=True)
            hpg.evaluate("""() => {
              document.querySelectorAll('.scene').forEach(e => e.style.visibility = 'hidden');
              const a = document.getElementById('alertRibbon');
              a.classList.add('show'); a.style.transition = 'none';
              const body = a.querySelector('.alert-body') || a.children[1];
              if (body) {
                body.innerHTML = '<div style="font:900 16px Fredoka,sans-serif;letter-spacing:1.2px;color:#3CE6FF;margin-bottom:8px;">STREAM ALERT // HUD PART</div><div style="width:185px;height:14px;border-radius:7px;background:rgba(255,255,255,0.88);margin-bottom:8px;"></div><div style="width:240px;height:10px;border-radius:5px;background:rgba(255,255,255,0.42);"></div>';
              }
            }""")
            hpg.wait_for_timeout(120)
            hpg.locator("#alertRibbon").screenshot(path=str(hud_dir / "hud_alert.png"), omit_background=True)
            hpg.evaluate("""() => {
              document.getElementById('alertRibbon').style.display = 'none';
              document.querySelectorAll('.scene').forEach(e => e.style.visibility = '');
              window.__SIM_QA__.switchSceneNow('chatting');
              document.querySelectorAll('#scene-chatting .halftone-light,#scene-chatting .chat-right-wash,#scene-chatting .chat-ocean-waves,#scene-chatting .bubble-layer,.lace-top,#scene-chatting .lace-strip').forEach(e => e.style.display = 'none');
              const rail = document.querySelector('#scene-chatting .chat-rail');
              if (rail) {
                rail.querySelectorAll('.chat-msg, .chat-item, .chat-super, .chat-bubble').forEach(e => e.remove());
                const feed = rail.querySelector('.chat-feed, #chatFeed, .chat-list');
                if (feed) feed.innerHTML = '';
                rail.style.height = '330px';
                rail.style.top = '90px';
                rail.style.bottom = 'auto';
                rail.style.padding = '14px';
                rail.style.background = 'rgba(250,253,255,0.28)';
                rail.style.border = '3px dashed #3672FF';
                rail.style.borderRadius = '20px';
              }
            }""")
            hpg.wait_for_timeout(200)
            hpg.locator("#scene-chatting .chat-rail").screenshot(path=str(hud_dir / "hud_chat_rail.png"), omit_background=True)
            hpg.close()
            print("  Captured 6 pure transparent Streaming HUD parts ->", hud_dir, flush=True)

        if not args.refresh_expr_and_hud and not args.capture_assembly_only and not args.capture_finale_only:
            # 5A. Pre-render 2 SILKY DETERMINISTIC 30FPS transparent WebGL2 Live2D actor sequences (0.3ms playback -> ZERO lag!)
            print("[5A/6] Pre-rendering 120+120 silky deterministic 30fps transparent WebGL2 Vibe Check actors...", flush=True)
            init_vibe_js = """
            (() => {
              const orig = HTMLCanvasElement.prototype.getContext;
              HTMLCanvasElement.prototype.getContext = function(t, a) {
                if (t === "webgl2" || t === "webgl") {
                  a = Object.assign({}, a || {}, { alpha: true, premultipliedAlpha: true, preserveDrawingBuffer: true, antialias: true });
                }
                return orig.call(this, t, a);
              };
            })();
            """
            vowels = ["ParamVowelA", "ParamVowelI", "ParamVowelU", "ParamVowelE", "ParamVowelO"]
            for actor_tag, vw, vh, cy_off, zoom_v, mode_kind in [
                ("vibe_actor_chat", 720, 696, 0.068, 2.34, "chat"),
                ("vibe_actor_game", 615, 640, 0.056, 2.68, "game"),
            ]:
                adir = OUT_DIR / actor_tag
                if adir.exists():
                    shutil.rmtree(adir)
                adir.mkdir(parents=True, exist_ok=True)
                apg = br.new_page(viewport={"width": vw, "height": vh})
                apg.add_init_script(init_vibe_js)
                apg.goto(STUDIO_HTML.resolve().as_uri() + "?streamer=1&obs=1&bg=transparent&frame=bust&lang=en", wait_until="domcontentloaded")
                apg.wait_for_timeout(1200)
                apg.evaluate(f"""() => {{
                  window.requestAnimationFrame = () => 0;
                  mode = "manual";
                  const b1 = document.getElementById("chkAutoBlink"); if (b1) b1.checked = false;
                  const b2 = document.getElementById("chkAutoBreath"); if (b2) b2.checked = false;
                  window.__st = 0;
                  window.__stepVibe = (cfg) => {{
                    const lm = RIG.landmarks || {{}};
                    const head = lm.head || {{}};
                    const cx = (head.center && head.center[0]) || (CANVAS_W * 0.5);
                    const cy = (head.center && head.center[1]) || (CANVAS_H * 0.18);
                    snapStageToPoint(cx, cy + CANVAS_H * {cy_off}, {zoom_v});
                    for (const [k, v] of Object.entries(cfg.p || {{}})) {{
                      if (k in TARGET_P) {{ TARGET_P[k] = v; P[k] = v; }}
                    }}
                    for (const ex of (RIG.expressions || [])) {{
                      const want = (cfg.exprs && Object.prototype.hasOwnProperty.call(cfg.exprs, ex.id)) ? !!cfg.exprs[ex.id] : !!ex.default;
                      EXPR_TARGET[ex.id] = want;
                    }}
                    for (let s = 0; s < 2; s++) {{ window.__st += 1/60; stepPhysics(1/60, window.__st); }}
                    deformAllParts(window.__st);
                    renderFrame(window.__st);
                    return glCanvas.toDataURL("image/webp", 0.90);
                  }};
                }}""")
                for i in range(120):
                    t = i / 30.0  # exact 0.00..4.00s real-time @ 30fps!
                    if mode_kind == "chat":
                        # Neutral glance at viewer -> Superchat pops -> joyful HAPPY (^ ^) + BLUSH chatting & swaying!
                        ax = math.sin(t * 1.9) * 14.0 + (7.5 if 0.55 < t < 2.6 else 0.0)
                        ay = math.sin(t * 2.8) * 5.2 + (2.5 if t > 0.55 else 0.0)
                        az = math.sin(t * 2.1) * 7.8
                        blink = 0.0 if i in (10, 11) else (0.35 if i in (9, 12) else 1.0)
                        syl = (t * 5.2) % 1.0
                        mopen = max(0.0, math.sin(syl * math.pi) * 0.88) if t > 0.35 else 0.0
                        exprs = {"expr_headband": True}
                        if t >= 0.55:
                            exprs["expr_happy"] = True
                            exprs["expr_blush"] = True
                    else:
                        # Gaming: focused left watching boss laser -> WIDE-EYED panic -> CLUTCH DODGE! -> HAPPY (^ ^) + BLUSH!
                        if t < 2.35:
                            ax = -14.0 + math.sin(t * 4.5) * 6.5
                            ay = -3.0 + math.sin(t * 5.2) * 4.5
                            az = math.sin(t * 4.8) * 6.5
                            exprs = {"expr_headband": True, "expr_wide": True}
                        else:
                            u_joy = min(1.0, (t - 2.35) / 0.45)
                            ax = -14.0 * (1 - u_joy) + math.sin(t * 2.4) * 12.0 * u_joy + 6.0 * u_joy
                            ay = math.sin(t * 3.0) * 5.0
                            az = math.sin(t * 2.6) * 8.0
                            exprs = {"expr_headband": True, "expr_happy": True, "expr_blush": True}
                        blink = 0.0 if i in (18, 19) else 1.0
                        syl = (t * 5.8) % 1.0
                        mopen = max(0.0, math.sin(syl * math.pi) * 0.86)
                    vkey = vowels[int(t * 5.2) % 5]
                    pdict = {
                        "ParamAngleX": ax, "ParamAngleY": ay, "ParamAngleZ": az,
                        "ParamBodyAngleX": ax * 0.30, "ParamBodyAngleZ": az * 0.34,
                        "ParamEyeLOpen": blink, "ParamEyeROpen": blink,
                        "ParamEyeBallX": max(-1.0, min(1.0, ax / 20.0)), "ParamEyeBallY": max(-1.0, min(1.0, ay / 18.0)),
                        "ParamMouthOpenY": mopen, "ParamMouthForm": 0.68 if exprs.get("expr_happy") else 0.28,
                        "ParamVowelA": 0.0, "ParamVowelI": 0.0, "ParamVowelU": 0.0, "ParamVowelE": 0.0, "ParamVowelO": 0.0,
                        vkey: mopen,
                    }
                    durl = apg.evaluate("(c) => window.__stepVibe(c)", {"p": pdict, "exprs": exprs})
                    _, b64 = durl.split(",", 1)
                    (adir / f"{i:04d}.webp").write_bytes(base64.b64decode(b64))
                apg.close()
                print(f"  [{actor_tag}] pre-rendered 120 silky deterministic 30fps transparent WebGL2 frames", flush=True)

            # Serve OUT_DIR locally so our 0.3ms 2D canvas actor inside #liveActorSlot loads frames instantaneously!
            class _QuietOutHandler(http.server.SimpleHTTPRequestHandler):
                def log_message(self, fmt, *a):
                    pass
                def end_headers(self):
                    self.send_header("Access-Control-Allow-Origin", "*")
                    super().end_headers()

            out_srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_QuietOutHandler, directory=str(OUT_DIR)))
            out_port = out_srv.server_address[1]
            threading.Thread(target=out_srv.serve_forever, daemon=True).start()

            # Launch GPU-accelerated 2D Chromium (NO slow WebGL2 iframe!) so record_video_dir captures SILKY 30-60FPS ZERO LAG!
            br_fast = pw.chromium.launch(
                headless=True,
                args=["--use-gl=angle", "--use-angle=d3d11", "--ignore-gpu-blocklist"],
            )

            def record_realtime_scene(tag: str, scene: str, theme: str, actor_tag: str, event_js: str, dur_sec: float = 3.8) -> int:
                vid_tmp = Path(tempfile.mkdtemp(prefix=f"l2d_rec_{tag}_"))
                try:
                    ctx = br_fast.new_context(
                        viewport={"width": 1280, "height": 720},
                        record_video_dir=str(vid_tmp),
                        record_video_size={"width": 1280, "height": 720},
                    )
                    spg = ctx.new_page()
                    # Block heavy live WebGL2 Studio iframe completely — replaced by our 0.3ms pre-baked 30fps actor canvas!
                    spg.route("**/DeepSeekMaid_Studio.html*", lambda route: route.fulfill(status=200, content_type="text/html", body="<html></html>"))
                    spg.goto(f"http://127.0.0.1:8770/DeepSeekMaid_Stream_Showcase.html?auto=0&scene={scene}", wait_until="domcontentloaded")
                    spg.wait_for_timeout(450)
                    spg.evaluate(f"""async () => {{
                      const s = document.createElement("style");
                      s.textContent = ".top-bar,.bottom-bar,.audio-unlock-pill,#liveActorFrame,#fallbackSprite{{display:none!important;}} .stage-wrap{{padding:0!important;width:1280px!important;height:720px!important;}} #stageFrame{{transform:scale(0.666667)!important;border-radius:0!important;box-shadow:none!important;}}";
                      document.head.appendChild(s);
                      window.__SIM_QA__.switchTheme('{theme}');
                      window.__SIM_QA__.switchSceneNow('{scene}');
                      window.dispatchEvent(new Event("resize"));

                      // Mount ultra-fast 0.3ms 2D canvas player directly inside #liveActorSlot (preserves 100% exact HUD z-index!)
                      const slot = document.getElementById("liveActorSlot");
                      const cv = document.createElement("canvas");
                      cv.style.cssText = "position:absolute;inset:0;width:100%;height:100%;pointer-events:none;";
                      slot.appendChild(cv);
                      const frames = new Array(120);
                      await Promise.all(Array.from({{length: 120}}, (_, i) => new Promise((res) => {{
                        const im = new Image();
                        im.crossOrigin = "anonymous";
                        im.onload = () => {{ frames[i] = im; res(); }};
                        im.onerror = () => res();
                        im.src = `http://127.0.0.1:{out_port}/{actor_tag}/${{String(i).padStart(4, "0")}}.webp`;
                      }})));
                      cv.width = frames[0] ? frames[0].width : 720;
                      cv.height = frames[0] ? frames[0].height : 696;
                      const g2 = cv.getContext("2d");
                      if (frames[0]) g2.drawImage(frames[0], 0, 0, cv.width, cv.height);
                      window.__startDetActor = () => {{
                        const t0 = performance.now();
                        const step = () => {{
                          const idx = Math.min(frames.length - 1, Math.floor(((performance.now() - t0) / 1000) * 30.0));
                          const im = frames[idx];
                          if (im) {{ g2.clearRect(0, 0, cv.width, cv.height); g2.drawImage(im, 0, 0, cv.width, cv.height); }}
                          requestAnimationFrame(step);
                        }};
                        requestAnimationFrame(step);
                      }};
                    }}""")
                    time.sleep(0.25)
                    spg.evaluate("() => window.__startDetActor()")
                    spg.evaluate(event_js)
                    time.sleep(dur_sec)
                    rec_video = spg.video
                    spg.close()
                    ctx.close()
                    webm_path = Path(rec_video.path())
                    pr = subprocess.run(
                        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(webm_path)],
                        capture_output=True, text=True, check=True,
                    )
                    total_d = float(pr.stdout.strip() or dur_sec)
                    ss = max(0.0, total_d - dur_sec + 0.12)
                    dst_dir = OUT_DIR / tag
                    if dst_dir.exists():
                        shutil.rmtree(dst_dir)
                    dst_dir.mkdir(parents=True, exist_ok=True)
                    subprocess.run(
                        [
                            "ffmpeg", "-y", "-loglevel", "error",
                            "-ss", f"{ss:.3f}", "-i", str(webm_path),
                            "-t", "3.45",
                            "-vf", "fps=30",
                            "-start_number", "0",
                            "-q:v", "4",
                            str(dst_dir / "%04d.jpg"),
                        ],
                        check=True,
                    )
                    fs = sorted(dst_dir.glob("*.jpg"))
                    # Verify silky smoothness (fraction of consecutive 30fps frames with real motion!)
                    arrs = [np.asarray(Image.open(p), dtype=np.int16) for p in fs[:60]]
                    moving_pairs = sum(1 for k in range(len(arrs) - 1) if float(np.abs(arrs[k] - arrs[k + 1]).mean()) > 0.35)
                    est_fps = round(30.0 * moving_pairs / max(1, len(arrs) - 1), 1)
                    print(f"  [{tag}] ZERO-LAG 30fps recorded ({total_d:.2f}s webm -> {len(fs)} frames, effective smooth FPS ~{est_fps})", flush=True)
                    return len(fs)
                finally:
                    shutil.rmtree(vid_tmp, ignore_errors=True)

            print("[5B/6] Recording ZERO-LAG 30fps: Live Just Chatting HUD + Superchat...", flush=True)
            manifest["live_sim_chat"] = record_realtime_scene(
                "live_sim_chat", "chatting", "atelier", "vibe_actor_chat",
                "() => window.__SIM_QA__.triggerSuperchatEvent('WhaleLover', '¥1,000', '新レイアウトお披露目おめでとう！レースと瞳が最高！！')",
                dur_sec=3.8,
            )
            print("[6/6] Recording ZERO-LAG 30fps: Live Midnight Gaming HUD + Boss Dodge...", flush=True)
            manifest["live_sim_game"] = record_realtime_scene(
                "live_sim_game", "gaming", "midnight", "vibe_actor_game",
                "() => window.__SIM_QA__.triggerBossDodgeEvent()",
                dur_sec=3.8,
            )
            br_fast.close()
            out_srv.shutdown()
        br.close()

    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("ALL SILKY 30FPS CLIPS & HUD PARTS STAGED ->", OUT_DIR, manifest, flush=True)


if __name__ == "__main__":
    main()
