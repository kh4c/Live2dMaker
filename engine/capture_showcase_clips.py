"""
Live2dMaker — Deterministic 60fps-Physics Transparent WebGL2 & UI Clip Capturer.

Drives the standalone 4K *_Studio.html in headless Chromium (Playwright) with
exact beat-locked 144 BPM choreography (30fps captured frames stepped with 60Hz
physics = 2x substeps per frame, zero wall-clock drift) and saves crisp transparent
RGBA WebP sequences + real Studio Paint & Streamer/OBS UI frames for the
halftone anime motion-graphics showcase video.
"""

from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

BPM = 144.0
CAP_FPS = 30.0
BEAT_CAP_FRAMES = CAP_FPS * 60.0 / BPM  # 12.5 frames @ 30fps (= 25 frames @ 60fps)


def _save_data_url(data_url: str, dst: Path) -> None:
    _, b64 = data_url.split(",", 1)
    dst.write_bytes(base64.b64decode(b64))


def _capture_paint_ui_clip(browser, studio_html: Path, out_dir: Path, manifest: dict) -> None:
    """Capture 6 crisp Light-theme Studio Inspect & Paint frames with clean Round Paint Brush + bangs_center."""
    ui_page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1.5)
    ui_page.goto(studio_html.as_uri() + "?lang=en", wait_until="domcontentloaded")
    ui_page.wait_for_timeout(1400)

    paint_dir = out_dir / "clip_paint_ui"
    paint_dir.mkdir(parents=True, exist_ok=True)
    # Switch Studio to bright, crisp Light atelier theme + explicitly open Paint tab (lazy PartPainter!)
    ui_page.evaluate("""() => {
      if (typeof applyCharacterTheme === "function") applyCharacterTheme("light", false);
      if (typeof applyStageBackdrop === "function") applyStageBackdrop("studio-light", false);
      if (typeof openTab === "function") openTab("paint", "bangs_center");
    }""")
    ui_page.wait_for_timeout(650)
    ui_page.evaluate("""() => {
      if (typeof applyCharacterTheme === "function") applyCharacterTheme("light", false);
      if (typeof applyStageBackdrop === "function") applyStageBackdrop("studio-light", false);
      if (typeof setPaintExpanded === "function") setPaintExpanded(false);
      const painter = window.__activePartPainter || (typeof partPainter !== "undefined" ? partPainter : null);
      if (painter) {
        if (painter.setBackdrop) painter.setBackdrop("light");
        if (painter.selectPart) painter.selectPart("bangs_center", { fit: true });
        if (painter.render) painter.render();
      }
      const lm = RIG.landmarks || {};
      const head = lm.head || {};
      snapStageToPoint(
        (head.center && head.center[0]) || CANVAS_W * 0.5,
        ((head.center && head.center[1]) || CANVAS_H * 0.18) + CANVAS_H * 0.12,
        1.85
      );
    }""")
    ui_page.wait_for_timeout(450)
    # Capture progressive gentle color-grade offsets around the model's baked visuals in bright Light theme
    base_vis = ui_page.evaluate("""() => {
      const v = (RIG && RIG.tuning && RIG.tuning.visuals) || {};
      return { b: Number(v.brightness ?? 0.0), c: Number(v.contrast ?? 1.0), s: Number(v.saturation ?? 1.0) };
    }""")
    b0, c0, s0 = base_vis["b"], base_vis["c"], base_vis["s"]
    paint_steps = [
        (b0,        c0,        s0,        0,   0),
        (b0 + 0.02, c0 + 0.04, s0 + 0.06, 12,  4),
        (b0 + 0.04, c0 + 0.08, s0 + 0.10, 20, -4),
        (b0 - 0.02, c0 + 0.05, s0 + 0.05, -16, 6),
        (b0,        c0,        s0,        -8,  2),
        (b0,        c0,        s0,        6,   0),
    ]
    for idx, (br, co, sa, ax, ay) in enumerate(paint_steps):
        ui_page.evaluate("""([br, co, sa, ax, ay]) => {
          if (RIG && RIG.tuning && RIG.tuning.visuals) {
            RIG.tuning.visuals.brightness = br;
            RIG.tuning.visuals.contrast = co;
            RIG.tuning.visuals.saturation = sa;
            if (typeof syncColorGradeUI === "function") syncColorGradeUI();
          }
          TARGET_P.ParamAngleX = ax;
          TARGET_P.ParamAngleY = ay;
        }""", [br, co, sa, ax, ay])
        ui_page.wait_for_timeout(180)
        ui_page.screenshot(path=str(paint_dir / f"{idx:04d}.png"))
    manifest["clips"]["clip_paint_ui"] = {"dir": "clip_paint_ui", "frames": len(paint_steps), "alpha": False, "w": 1440, "h": 900}
    print(f"[capture] clip_paint_ui: {len(paint_steps)} real Light-theme Studio Paint UI frames")
    ui_page.close()


def _capture_streamer_ui_clip(browser, studio_html: Path, out_dir: Path, manifest: dict) -> None:
    """Capture 6 crisp HiDPI finalized Desktop .exe 2-Path Remote Deck & Track Setup UI frames."""
    st_dir = out_dir / "clip_streamer_ui"
    st_dir.mkdir(parents=True, exist_ok=True)

    # Desktop Host Page (HiDPI 2x) for crystal-clear tightly cropped 2-Path Remote Deck cards!
    dpage = browser.new_page(viewport={"width": 1360, "height": 860}, device_scale_factor=2.0)
    dpage.add_init_script("window.__L2D_DESKTOP_HOST__ = true; window.__L2D_DESKTOP_PORT__ = 49210;")
    dpage.goto(studio_html.as_uri() + "?lang=en", wait_until="domcontentloaded")
    dpage.wait_for_timeout(1200)

    # Shot 0: Finalized Desktop .exe 2-Path Remote Deck (EN — 1-Drag True-Alpha OBS + 0px Popup!)
    dpage.evaluate("""() => {
      if (typeof openObsRemoteDeck === "function") openObsRemoteDeck(true);
      const badge = document.getElementById("desktopObsLiveBadge");
      const bDot = document.getElementById("desktopObsBadgeDot");
      const bTxt = document.getElementById("desktopObsBadgeText");
      if (badge) {
        badge.classList.remove("hidden");
        badge.className = "inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/25 text-emerald-200 border border-emerald-400/45";
      }
      if (bDot) bDot.className = "w-1.5 h-1.5 rounded-full bg-emerald-400 shrink-0";
      if (bTxt) bTxt.textContent = "OBS Browser Live (1)";
    }""")
    dpage.wait_for_timeout(280)
    deck_loc = dpage.locator("#obsRemoteDeck > div").first
    if deck_loc.count() > 0:
        deck_loc.screenshot(path=str(st_dir / "0000.png"))
    else:
        dpage.screenshot(path=str(st_dir / "0000.png"))

    # Shot 1: Finalized Desktop .exe Remote Deck in Japanese (4-language showcase!)
    dpage.evaluate("""() => {
      window.__studioStreamer.setLanguage("ja", { silent: true, save: false });
      if (typeof syncObsRemoteDeckUI === "function") syncObsRemoteDeckUI();
    }""")
    dpage.wait_for_timeout(240)
    if deck_loc.count() > 0:
        deck_loc.screenshot(path=str(st_dir / "0001.png"))
    else:
        dpage.screenshot(path=str(st_dir / "0001.png"))

    # Shot 4: Finalized Desktop .exe Remote Deck (EN) with Active Global Hotkey Expressions (Ctrl+1..=)!
    dpage.evaluate("""() => {
      window.__studioStreamer.setLanguage("en", { silent: true, save: false });
      if (typeof EXPR_TARGET !== "undefined") {
        EXPR_TARGET.expr_happy = true;
        EXPR_TARGET.expr_blush = true;
        EXPR_TARGET.expr_headband = true;
      }
      if (typeof syncObsRemoteDeckUI === "function") syncObsRemoteDeckUI();
      const badge = document.getElementById("desktopObsLiveBadge");
      const bDot = document.getElementById("desktopObsBadgeDot");
      const bTxt = document.getElementById("desktopObsBadgeText");
      if (badge) {
        badge.classList.remove("hidden");
        badge.className = "inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/25 text-emerald-200 border border-emerald-400/45";
      }
      if (bDot) bDot.className = "w-1.5 h-1.5 rounded-full bg-emerald-400 shrink-0";
      if (bTxt) bTxt.textContent = "OBS Browser Live (1)";
    }""")
    dpage.wait_for_timeout(240)
    if deck_loc.count() > 0:
        deck_loc.screenshot(path=str(st_dir / "0004.png"))
    else:
        dpage.screenshot(path=str(st_dir / "0004.png"))
    dpage.close()

    ui_page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1.5)
    ui_page.goto(studio_html.as_uri() + "?lang=en", wait_until="domcontentloaded")
    ui_page.wait_for_timeout(1400)

    # Shot 2: Tightly Cropped HiDPI Track Setup Drawer (EN — 6ms Web MediaPipe + VTS Port 8001 + Live Mouth Meter!)
    ui_page.evaluate("""() => {
      window.__studioStreamer.setMode(true, { silent: true, frame: "bust" });
      applyStageBackdrop("studio-dark", false);
      window.__studioStreamer.setLanguage("en", { silent: true, save: false });
      window.__studioStreamer.toggleVtsDrawer(true);
      const mb = document.getElementById("mTrkMouthBar");
      const mv = document.getElementById("mTrkMouthVal");
      const ml = document.getElementById("mTrkVowel");
      const fps = document.getElementById("mTrkFps");
      if (mb) mb.style.width = "78%";
      if (mv) mv.textContent = "0.78";
      if (ml) ml.textContent = "A";
      if (fps) fps.textContent = "60 fps";
    }""")
    ui_page.wait_for_timeout(280)
    trk_loc = ui_page.locator("#vtsTrackingDrawer")
    if trk_loc.count() > 0 and trk_loc.is_visible():
        trk_loc.screenshot(path=str(st_dir / "0002.png"))
    else:
        ui_page.screenshot(path=str(st_dir / "0002.png"))

    # Shot 3: OBS Setup Guide Modal (Browser/macOS fallback reference)
    ui_page.evaluate("""() => {
      window.__studioStreamer.toggleVtsDrawer(false);
      window.__studioStreamer.toggleObsGuide(true);
    }""")
    ui_page.wait_for_timeout(240)
    ui_page.screenshot(path=str(st_dir / "0003.png"))

    # Shot 5: Single-Window Streamer Dock + Chroma Green + OBS Quick Card (fallback reference)
    ui_page.evaluate("""() => {
      window.__studioStreamer.toggleObsGuide(false);
      applyStageBackdrop("studio-green", false);
      window.__studioStreamer.showObsCard(true);
      if (typeof wakeStreamerDock === "function") wakeStreamerDock();
    }""")
    ui_page.wait_for_timeout(240)
    ui_page.screenshot(path=str(st_dir / "0005.png"))

    manifest["clips"]["clip_streamer_ui"] = {"dir": "clip_streamer_ui", "frames": 6, "alpha": False, "w": 1440, "h": 900}
    print("[capture] clip_streamer_ui: 6 real Desktop Remote Deck & Track Setup UI frames")
    ui_page.close()


def capture_all_clips(
    studio_html: Path,
    out_dir: Path,
    only_paint: bool = False,
    only_ui: bool = False,
    layers_dir: Path | None = None,
) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "manifest.json"
    if (only_paint or only_ui) and manifest_path.exists():
        manifest: dict[str, dict] = json.loads(manifest_path.read_text(encoding="utf-8"))
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            _capture_paint_ui_clip(browser, studio_html, out_dir, manifest)
            if only_ui:
                _capture_streamer_ui_clip(browser, studio_html, out_dir, manifest)
            browser.close()
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        print(f"Updated UI clips in manifest -> {manifest_path}")
        return manifest

    manifest = {"cap_fps": CAP_FPS, "bpm": BPM, "clips": {}}

    # Force WebGL2 preserveDrawingBuffer + premultiplied alpha transparency before page loads!
    init_js = """
    (() => {
      const origGetContext = HTMLCanvasElement.prototype.getContext;
      HTMLCanvasElement.prototype.getContext = function(type, attrs) {
        if (type === "webgl2" || type === "webgl") {
          attrs = Object.assign({}, attrs || {}, {
            alpha: true,
            premultipliedAlpha: true,
            preserveDrawingBuffer: true,
            antialias: true,
          });
        }
        return origGetContext.call(this, type, attrs);
      };
    })();
    """

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        # ------------------------------------------------------------------
        # PASS 1: Transparent RGBA Live2D Character Clips (900x1080 stage!)
        # ------------------------------------------------------------------
        page = browser.new_page(viewport={"width": 900, "height": 1080})
        page.add_init_script(init_js)
        page.goto(studio_html.as_uri() + "?streamer=1&obs=1&bg=transparent&frame=full&lang=en", wait_until="domcontentloaded")
        page.wait_for_timeout(1500)

        # Helper injected into page to step WebGL2 physics deterministically at 60Hz (2 substeps/30fps frame)
        page.evaluate("""() => {
          // Freeze rAF loop from mutating our deterministic choreography while we step manually
          window.__origRAF = window.requestAnimationFrame;
          window.requestAnimationFrame = () => 0;
          mode = "manual";
          const chkBlink = document.getElementById("chkAutoBlink");
          if (chkBlink) chkBlink.checked = false;
          const chkBreath = document.getElementById("chkAutoBreath");
          if (chkBreath) chkBreath.checked = false;

          window.__simTime = 0.0;
          window.__setFramePose = (cfg) => {
            if (cfg.framePreset === "full") {
              resetStageView(false);
            } else if (cfg.zoom !== undefined) {
              const lm = RIG.landmarks || {};
              const head = lm.head || {};
              const cx = (head.center && head.center[0]) || (CANVAS_W * 0.5);
              const cy = (head.center && head.center[1]) || (CANVAS_H * 0.18);
              const yOff = (cfg.headYFrac || 0.0) * CANVAS_H;
              snapStageToPoint(cx, cy + yOff, cfg.zoom);
            }
            const pKeys = [
              "ParamAngleX","ParamAngleY","ParamAngleZ",
              "ParamBodyAngleX","ParamBodyAngleY","ParamBodyAngleZ",
              "ParamEyeLOpen","ParamEyeROpen","ParamEyeLSmile","ParamEyeRSmile",
              "ParamEyeBallX","ParamEyeBallY","ParamBrowLY","ParamBrowRY",
              "ParamMouthOpenY","ParamMouthForm","MouthX","MouthPucker","CheekPuff",
              "ParamVowelA","ParamVowelI","ParamVowelU","ParamVowelE","ParamVowelO",
              "ParamBreath"
            ];
            for (const k of pKeys) {
              if (cfg[k] !== undefined) {
                TARGET_P[k] = cfg[k];
                P[k] = cfg[k];
              }
            }
            if (cfg.exprs) {
              for (const ex of (RIG.expressions || [])) {
                const want = Object.prototype.hasOwnProperty.call(cfg.exprs, ex.id)
                  ? !!cfg.exprs[ex.id]
                  : !!ex.default;
                EXPR_TARGET[ex.id] = want;
                if (cfg.snapExpr) EXPR_VAL[ex.id] = want ? 1.0 : 0.0;
              }
            }
            // Step 2x 60Hz substeps for authentic silky 60fps hair & 5-channel jelly-eye physics!
            const steps = cfg.substeps || 2;
            const dt = 1.0 / 60.0;
            for (let i = 0; i < steps; i++) {
              window.__simTime += dt;
              stepPhysics(dt, window.__simTime);
            }
            deformAllParts(window.__simTime);
            renderFrame(window.__simTime);
            return glCanvas.toDataURL("image/webp", 0.94);
          };
        }""")

        def run_transparent_clip(name: str, count: int, pose_fn) -> None:
            cdir = out_dir / name
            cdir.mkdir(parents=True, exist_ok=True)
            for idx in range(count):
                cfg = pose_fn(idx, count)
                url = page.evaluate("(c) => window.__setFramePose(c)", cfg)
                _save_data_url(url, cdir / f"{idx:04d}.webp")
            manifest["clips"][name] = {"dir": name, "frames": count, "alpha": True, "w": 900, "h": 1080}
            print(f"[capture] {name}: {count} transparent WebP frames")

        import math

        def base_neutral():
            return {
                "ParamAngleX": 0.0, "ParamAngleY": 0.0, "ParamAngleZ": 0.0,
                "ParamBodyAngleX": 0.0, "ParamBodyAngleY": 0.0, "ParamBodyAngleZ": 0.0,
                "ParamEyeLOpen": 1.0, "ParamEyeROpen": 1.0,
                "ParamEyeLSmile": 0.0, "ParamEyeRSmile": 0.0,
                "ParamEyeBallX": 0.0, "ParamEyeBallY": 0.0,
                "ParamBrowLY": 0.0, "ParamBrowRY": 0.0,
                "ParamMouthOpenY": 0.0, "ParamMouthForm": 0.35,
                "MouthX": 0.0, "MouthPucker": 0.0, "CheekPuff": 0.0,
                "ParamVowelA": 0.0, "ParamVowelI": 0.0, "ParamVowelU": 0.0,
                "ParamVowelE": 0.0, "ParamVowelO": 0.0,
                "ParamBreath": 0.5,
                "exprs": {"expr_headband": True},
                "snapExpr": False,
            }

        def blink_curve(idx: int, centers: list[int]) -> float:
            v = 1.0
            for c in centers:
                d = abs(idx - c)
                if d <= 1:
                    v = min(v, 0.0)
                elif d == 2:
                    v = min(v, 0.35)
                elif d == 3:
                    v = min(v, 0.78)
            return v

        # 1. CLIP_HERO (Bars 0..1 = 100f @ 30fps): Full-body cheerful genki reveal + head tilt + blink + happy smile!
        def pose_hero(i, n):
            b = i / BEAT_CAP_FRAMES  # beat 0..8
            p = base_neutral()
            p["framePreset"] = "full"
            p["ParamAngleX"] = math.sin(b * math.pi * 0.5) * 18.0
            p["ParamAngleY"] = math.sin(b * math.pi * 1.0) * 8.0 + 3.0
            p["ParamAngleZ"] = math.sin(b * math.pi * 0.5 + 0.5) * 11.0
            p["ParamBodyAngleX"] = math.sin(b * math.pi * 0.5) * 6.5
            p["ParamBodyAngleZ"] = math.sin(b * math.pi * 0.5 + 0.4) * 5.0
            p["ParamBreath"] = 0.5 + 0.5 * math.sin(b * math.pi * 0.5)
            eo = blink_curve(i, [37, 74])
            p["ParamEyeLOpen"] = eo
            p["ParamEyeROpen"] = eo
            p["ParamEyeBallX"] = math.sin(b * math.pi * 0.5) * 0.45
            # Cheerful greeting talk on beats 4..7!
            if 48 <= i <= 88:
                cyc = (i - 48) % 12
                open_v = max(0.0, math.sin((cyc / 12.0) * math.pi)) * 0.72
                p["ParamMouthOpenY"] = open_v
                p["ParamMouthForm"] = 0.65
                p["ParamVowelA"] = open_v * 0.85 if ((i // 12) % 2 == 0) else 0.0
                p["ParamVowelE"] = open_v * 0.75 if ((i // 12) % 2 == 1) else 0.0
            else:
                p["ParamMouthForm"] = 0.55
            p["snapExpr"] = (i == 0)
            p["substeps"] = 6 if i == 0 else 2
            return p

        run_transparent_clip("clip_hero", 100, pose_hero)

        # 2. CLIP_EYES (Bars 2..3 = 100f @ 30fps): Macro Face Zoom showing 5-Channel Jelly Eyes & highlight bounce!
        def pose_eyes(i, n):
            b = i / BEAT_CAP_FRAMES  # beat 0..8
            p = base_neutral()
            p["zoom"] = 4.25
            p["headYFrac"] = -0.005
            p["ParamAngleX"] = math.sin(b * math.pi * 0.5) * 13.0
            p["ParamAngleY"] = math.cos(b * math.pi * 0.5) * 7.5
            p["ParamAngleZ"] = math.sin(b * math.pi * 0.5) * 6.0
            # Snappy gaze jumps every 2 beats so jelly iris & 3-stage highlights visibly bounce!
            if b < 1.8:
                gx, gy = -0.65, 0.15
            elif b < 3.6:
                gx, gy = 0.72, 0.10
            elif b < 5.4:
                gx, gy = 0.0, 0.45
            else:
                gx, gy = 0.0, 0.0
            p["ParamEyeBallX"] = gx
            p["ParamEyeBallY"] = gy
            # Two crisp blinks + cute right-eye wink at end!
            eo = blink_curve(i, [24, 58])
            p["ParamEyeLOpen"] = eo
            p["ParamEyeROpen"] = 0.0 if 78 <= i <= 90 else eo
            p["ParamEyeRSmile"] = 0.85 if 78 <= i <= 90 else 0.15
            p["ParamBrowLY"] = 0.45 if (i % 25) < 10 else 0.10
            p["ParamBrowRY"] = p["ParamBrowLY"]
            p["ParamMouthForm"] = 0.65
            p["ParamMouthOpenY"] = 0.28 if 76 <= i <= 92 else 0.0
            p["snapExpr"] = (i == 0)
            p["substeps"] = 6 if i == 0 else 2
            return p

        run_transparent_clip("clip_eyes", 100, pose_eyes)

        # 3. CLIP_LIPSYNC (Bars 4..5 = 100f @ 30fps): Beat-synced A-I-U-E-O speech + 3D Head Turn & Hair Whip!
        vowel_seq = ["A", "I", "U", "E", "O", "A", "E", "O"]

        def pose_lipsync(i, n):
            b = i / BEAT_CAP_FRAMES  # beat 0..8
            p = base_neutral()
            p["zoom"] = 2.35
            p["headYFrac"] = 0.095
            # Wide dramatic -26 -> +26 3D head turn showing silky 4-segment hair physics & 3/4 mouth!
            p["ParamAngleX"] = math.sin(b * math.pi * 0.5) * 26.0
            p["ParamAngleY"] = math.sin(b * math.pi * 0.75) * 11.0
            p["ParamAngleZ"] = -math.sin(b * math.pi * 0.5) * 12.0
            p["ParamBodyAngleX"] = math.sin(b * math.pi * 0.5) * 7.5
            p["ParamBodyAngleZ"] = -math.sin(b * math.pi * 0.5) * 4.5
            eo = blink_curve(i, [45, 86])
            p["ParamEyeLOpen"] = eo
            p["ParamEyeROpen"] = eo
            # Cycle crisp A / I / U / E / O right on every beat!
            v_idx = min(len(vowel_seq) - 1, int(b))
            v_frac = b - math.floor(b)
            env = math.sin(min(1.0, v_frac / 0.85) * math.pi) if v_frac < 0.85 else 0.0
            active_v = vowel_seq[v_idx]
            p[f"ParamVowel{active_v}"] = round(env * 0.96, 3)
            p["ParamMouthOpenY"] = round(env * (0.92 if active_v in ("A", "O") else 0.65), 3)
            p["ParamMouthForm"] = 0.55 if active_v in ("I", "E") else (0.15 if active_v == "A" else -0.15)
            p["MouthPucker"] = 0.70 if active_v in ("U", "O") else 0.0
            p["ParamBrowLY"] = env * 0.35
            p["ParamBrowRY"] = env * 0.35
            p["snapExpr"] = (i == 0)
            p["substeps"] = 6 if i == 0 else 2
            return p

        run_transparent_clip("clip_lipsync", 100, pose_lipsync)

        # 4. CLIP_EXPRS (Bars 6..8 = 150f @ 30fps): Rapid-fire Ctrl+1..8 Expression Pop Montage (25f = 2 beats each!)
        expr_plan = [
            ("expr_happy",     {"ax": 8,  "ay": 6,  "az": 10, "mo": 0.0,  "mf": 0.9,  "gx": 0.0,  "gy": 0.0}),
            ("expr_wide_eyed", {"ax": -6, "ay": 4,  "az": -7, "mo": 0.38, "mf": -0.3, "gx": 0.15, "gy": 0.15}),
            ("expr_blush",     {"ax": 14, "ay": -8, "az": 12, "mo": 0.18, "mf": 0.65, "gx": -0.45,"gy": 0.15}),
            ("expr_half_eyes", {"ax": -16,"ay": -4, "az": -8, "mo": 0.0,  "mf": 0.55, "gx": 0.55, "gy": -0.1}),
            ("expr_gloom",     {"ax": 0,  "ay": -14,"az": 5,  "mo": 0.12, "mf": -0.65,"gx": 0.0,  "gy": -0.45}),
            ("expr_chibi",     {"ax": 10, "ay": 8,  "az": -11,"mo": 0.55, "mf": 0.85, "gx": 0.0,  "gy": 0.1}),
        ]

        def pose_exprs(i, n):
            seg = min(5, i // 25)
            loc = i % 25
            ex_id, st = expr_plan[seg]
            p = base_neutral()
            if ex_id == "expr_chibi":
                # Mini/Chibi scales down around lower torso — frame centered at y=62% with 1.58x zoom!
                p["zoom"] = 1.58
                p["headYFrac"] = 0.44
            else:
                p["zoom"] = 2.40
                p["headYFrac"] = 0.095
            wiggle = math.sin((loc / 25.0) * math.pi * 2.0)
            p["ParamAngleX"] = st["ax"] + wiggle * 6.0
            p["ParamAngleY"] = st["ay"] + math.sin((loc / 25.0) * math.pi) * 5.0
            p["ParamAngleZ"] = st["az"] + wiggle * 5.0
            p["ParamBodyAngleX"] = st["ax"] * 0.25
            p["ParamEyeBallX"] = st["gx"]
            p["ParamEyeBallY"] = st["gy"]
            p["ParamMouthOpenY"] = st["mo"]
            p["ParamMouthForm"] = st["mf"]
            if ex_id == "expr_chibi":
                p["ParamVowelA"] = 0.65 * abs(math.sin((loc / 12.5) * math.pi))
            p["exprs"] = {"expr_headband": True, ex_id: True}
            if ex_id == "expr_chibi":
                p["exprs"]["expr_happy"] = True
            p["snapExpr"] = (loc == 0)
            p["substeps"] = 6 if loc == 0 else 2
            return p

        run_transparent_clip("clip_exprs", 150, pose_exprs)

        # 5. CLIP_OBS_LIVE (Bars 13..14 = 100f @ 30fps): Cheerful streamer talking & reacting over live OBS scene!
        obs_vowels = ["A", "E", "I", "O", "A", "U", "E", "A"]

        def pose_obs_live(i, n):
            b = i / BEAT_CAP_FRAMES
            p = base_neutral()
            p["zoom"] = 2.20
            p["headYFrac"] = 0.115
            p["ParamAngleX"] = -8.0 + math.sin(b * math.pi * 0.5) * 14.0
            p["ParamAngleY"] = math.sin(b * math.pi * 1.0) * 6.5
            p["ParamAngleZ"] = math.sin(b * math.pi * 0.5 + 0.6) * 8.5
            p["ParamBodyAngleX"] = -2.5 + math.sin(b * math.pi * 0.5) * 4.0
            eo = blink_curve(i, [28, 66])
            p["ParamEyeLOpen"] = eo
            p["ParamEyeROpen"] = eo
            # Happy (^ ^) celebratory pop on beats 4..6!
            if 50 <= i <= 75:
                p["exprs"] = {"expr_headband": True, "expr_happy": True, "expr_blush": True}
                p["ParamAngleZ"] = 10.0 * math.sin(((i - 50) / 25.0) * math.pi)
                p["ParamMouthForm"] = 0.90
            else:
                v = obs_vowels[min(len(obs_vowels) - 1, int(b))]
                vf = b - math.floor(b)
                env = math.sin(min(1.0, vf / 0.80) * math.pi) if vf < 0.80 else 0.0
                p[f"ParamVowel{v}"] = round(env * 0.88, 3)
                p["ParamMouthOpenY"] = round(env * 0.78, 3)
                p["ParamMouthForm"] = 0.45
            p["snapExpr"] = (i == 0)
            p["substeps"] = 6 if i == 0 else 2
            return p

        run_transparent_clip("clip_obs_live", 100, pose_obs_live)

        # 6. CLIP_FINALE (Bars 15..17 = 150f @ 30fps): Sparkling smiles, wave/nod, happy burst & final wink!
        def pose_finale(i, n):
            b = i / BEAT_CAP_FRAMES  # beat 0..12
            p = base_neutral()
            # Smooth gentle push-in over final 3 bars
            p["zoom"] = 2.00 + (i / float(n)) * 0.32
            p["headYFrac"] = 0.125 - (i / float(n)) * 0.025
            p["ParamAngleX"] = math.sin(b * math.pi * 0.4) * 16.0
            p["ParamAngleY"] = math.sin(b * math.pi * 0.8) * 6.5 + 3.0
            p["ParamAngleZ"] = math.sin(b * math.pi * 0.4 + 0.4) * 9.5
            p["ParamBodyAngleX"] = math.sin(b * math.pi * 0.4) * 5.0
            p["ParamMouthForm"] = 0.75
            if 50 <= i <= 92:
                # Joyful Happy (^ ^) + Blush during 4-Languages climax!
                p["exprs"] = {"expr_headband": True, "expr_happy": True, "expr_blush": True}
            elif i >= 115:
                # Signature cute finale wink + radiant :D smile!
                p["exprs"] = {"expr_headband": True, "expr_blush": True}
                p["ParamEyeLOpen"] = 1.0
                p["ParamEyeROpen"] = 0.0
                p["ParamEyeRSmile"] = 1.0
                p["ParamMouthOpenY"] = 0.62
                p["ParamVowelA"] = 0.65
                p["ParamMouthForm"] = 0.92
                p["ParamAngleZ"] = 8.5
            else:
                eo = blink_curve(i, [25, 102])
                p["ParamEyeLOpen"] = eo
                p["ParamEyeROpen"] = eo
                if i < 45:
                    cyc = (i % 12) / 12.0
                    p["ParamMouthOpenY"] = math.sin(cyc * math.pi) * 0.52
                    p["ParamVowelE"] = p["ParamMouthOpenY"] * 0.8
            p["snapExpr"] = (i == 0)
            p["substeps"] = 6 if i == 0 else 2
            return p

        run_transparent_clip("clip_finale", 150, pose_finale)
        page.close()

        # ------------------------------------------------------------------
        # PASS 2: Real Studio UI Clips (Light-Theme Inspect & Paint + Desktop Remote Deck + Track Setup)
        # ------------------------------------------------------------------
        _capture_paint_ui_clip(browser, studio_html, out_dir, manifest)
        _capture_streamer_ui_clip(browser, studio_html, out_dir, manifest)
        browser.close()

    # Save 4 real separated 4K layer preview PNGs (resized cleanly to 340px) for the PSD showcase card!
    from PIL import Image
    if layers_dir is None:
        cand = studio_html.parents[2] / "layers" if len(studio_html.parents) > 2 else Path()
        if cand.exists():
            layers_dir = cand
        elif len(studio_html.parents) > 1 and (studio_html.parents[1] / "layers").exists():
            layers_dir = studio_html.parents[1] / "layers"
        else:
            layers_dir = Path("projects/deepseek_whale_maid/layers")
    psd_dir = out_dir / "psd_thumbs"
    psd_dir.mkdir(parents=True, exist_ok=True)
    psd_parts = ["bangs_center", "eye_l_iris", "extra_headband", "body"]
    saved_psd: list[str] = []
    for part_name in psd_parts:
        src = layers_dir / f"{part_name}.png"
        if not src.exists() and part_name == "extra_headband":
            for alt in ("dragon_horns.png", "headband.png", "halo.png", "knot_hairpin.png", "side_hair_l.png"):
                if (layers_dir / alt).exists():
                    src = layers_dir / alt
                    break
        if src.exists():
            im = Image.open(src).convert("RGBA")
            bbox = im.getbbox()
            if bbox:
                im = im.crop(bbox)
            im.thumbnail((340, 340), Image.Resampling.LANCZOS)
            im.save(psd_dir / f"{part_name}.webp", format="WEBP", quality=92)
            saved_psd.append(part_name)
    manifest["psd_thumbs"] = saved_psd

    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Saved showcase clip manifest -> {out_dir / 'manifest.json'}")
    return manifest


def main() -> None:
    ap = argparse.ArgumentParser(description="Capture 60Hz-stepped Live2D transparent & UI clips for showcase video")
    ap.add_argument("--studio", default="projects/deepseek_whale_maid/export/DeepSeekMaid_BOOTH_Release/DeepSeekMaid_Studio.html")
    ap.add_argument("--layers", default=None, help="Optional project layers directory for PSD thumbnails (auto-detected if omitted)")
    ap.add_argument("--out", default=r"C:\Users\user\.gemini\antigravity\brain\65cceee5-1bcb-4348-9f57-fd8c5c40e202\scratch\showcase_assets\clips")
    ap.add_argument("--only-paint", action="store_true", help="Re-capture only Light-theme clip_paint_ui frames")
    ap.add_argument("--only-ui", action="store_true", help="Re-capture Light-theme clip_paint_ui + clip_streamer_ui frames")
    args = ap.parse_args()
    capture_all_clips(
        Path(args.studio).resolve(),
        Path(args.out),
        only_paint=args.only_paint,
        only_ui=args.only_ui,
        layers_dir=Path(args.layers).resolve() if args.layers else None,
    )


if __name__ == "__main__":
    main()
