---
name: live2d-preview-export
description: >-
  Build and open the 4K (8192x4096) Live2dMaker interactive WebGL2 Live2D
  preview studio inside Antigravity (with Auto Test pose cycling, Color & Back-Hair
  Parallax Adjust, and Procreate-style brush Stabilize/StreamLine), launch the
  optional local MediaPipe 468-landmark + VBridger webcam server, export layered
  PSD, Cubism/VTube Studio bundles (11 .exp3.json + physics3 + 4s idle motion3),
  Web/OBS builds, or round-trip iPad Procreate/CSP edits without re-rigging.
---

# Live2D Preview, Webcam Tracking, Export & iPad Round-Trip Skill

## 1. Open Interactive 4K Live2D Studio Inside Antigravity
1. Register the standalone HTML artifact via `write_file` at `<Artifact Directory Path>/<slug>_live2d_studio.html` with `ArtifactMetadata: { UserFacing: true, RequestFeedback: false, Summary: "..." }`.
2. Compile the self-contained WebGL2 Studio + full **8K (`--max-dim 8192`)** WebP atlas payload and validate:
   ```powershell
   python engine/build_preview.py projects/<slug> --max-dim 8192 --out "<Artifact Directory Path>/<slug>_live2d_studio.html"
   python engine/build_preview.py projects/<slug> --max-dim 8192
   python engine/validate_outputs.py projects/<slug> "<Artifact Directory Path>/<slug>_live2d_studio.html"
   ```
3. Link the artifact cleanly in chat (always standalone side-pane — the full Studio exceeds the 450px inline embed cap).

### Built-In Studio Capabilities
- **500% Macro Zoom (`50%–500%`) & 1-Click `Face` Preset (`#btnZoomFace`):** Cursor-anchored mouse-wheel zoom up to **`500%`** (plus `- / 100% / Face (340%) / +` HUD pills and Zoom slider) with generous stage panning (`±1.4`) to inspect 4K front bangs, eyelashes, irises, mouth, and shoes pixel-by-pixel.
- **Alignment Ruler & Live Symmetry Checker (`#btnRuler`):** Toggles a CAD-style WebGL-locked overlay with cyan centerline, symmetric `±X` mirror guides (`Eye / Face / 450 / 900px`), non-overlapping horizontal guides (`Brow / Eyes / Nose / Mouth / Chin / Feet`), top & left graduated 4K pixel rulers (auto-scaling down to `50px` ticks at macro zoom), a live symmetry diagnostics HUD (`Eye ΔY`, `Tilt °`, `L/R` eye distance, `Nose ΔX`, `Mouth ΔX`), and a live pointer crosshair with an opposite-side cyan mirror circle (`○`) for instant L↔R inspection.
- **Cubism-Style `Auto Test` Mode (`#modeAutoTest` / `#actAutoTest`):** Smoothly cycles 3/4 turns, pitches, tilts, hair whips, happy smile, curious tilt, AEIOU speech, blinks, and random poses (kept free of pout/cheek-puff distortions) for rapid QA and showcase.
- **Color & Parallax Adjust (Under Live Stage):** Live premultiplied-safe **Bright**, **Contrast**, **Saturate**, and **Back Hair Parallax (`0%–150%`, default `45%`)** sliders synced with the **Jelly & Hair** tab.
- **Pro Face Tracking & VTube Studio Parity (`engine/studio_server.py` + `engine/camera_bridge.js`):**
  - **VTS Community Defaults:** Head smoothing `18%` (`0.18`), Mouth/Eye smoothing `8%` (`0.08`), Restrained Body Lean `75%` (`0.75`), Blink Threshold `18%` + Blink Link ON (harmonizes double-blinks while preserving winks), Mouth Open Gain `135%` + Close Threshold `5%`, Calm Idle Wind in Streamer Mode (`Wind = 0`), plus 1-click **Snappy (VTS) / Balanced / Silky** feel presets, live real-time parameter meters (`X/Y/Z/Eyes/Mouth/Smile/Vowel/FPS`), **`A·I·U·E·O` vs `VTS Classic`** mouth mode toggle, `Invert X/Y/Z`, and `Eye Contact Lock`.
  - **Anti-Double-Lag, Zero-Lag Browser Engine & Mouth Invariants:**
    - **MediaPipe Web Delegate MUST default to `"CPU"` (`XNNPACK SIMD`), NOT `"GPU"`:** On Windows ANGLE/D3D11 (even on RTX 4080!), MediaPipe Web WASM `"GPU"` causes synchronous `gl.readPixels()` stalls (`~143ms/frame` = `6.9 FPS`), whereas `"CPU"` runs all 478 landmarks + 52 ARKit blendshapes in **`~6.3ms/frame` (`22.5× faster`!)** with zero WebGL2/OBS GPU contention (`320×240` capture, capped to ~30Hz, skip 2D overlay when PiP hidden).
    - **Zero 144Hz/240Hz DOM Layout Thrashing & Lazy `PartPainter`:** Pace `tick()` to 60/72 FPS (`minFrameMs = 13.2ms`, plus `30 FPS Eco` toggle at `29.0ms`), sleep cleanly when `document.hidden || paintExpanded || obsPopupPausesMain`, never mutate hidden `sliderRefs` DOM inputs or call `glCanvas.getBoundingClientRect()` / `octx.clearRect()` inside `renderFrame()` when ruler/edit is off, never place `backdrop-filter: blur()` over 60fps WebGL2, cap Streamer/OBS WebGL2 backbuffer to `1920px` max side on HiDPI displays, and lazily hydrate `PartPainter` buffers on demand (drawing thumbnails, `renderModelHeaderAvatar`, swatches, and onion-skin directly from `atlasImg`; defer `initPartPainter()` completely in Streamer/OBS mode).
    - **Tracking Smoothness & Calibration:** Server pre-filters stay fast (`4.2` head / `10–12` eyes-mouth), `tick()` & `stepPhysics()` bypass slow lerps and the 220ms head spring during `mode === "camera"` (`<35ms` step response), `preferServer: !CUSTOMER_RELEASE_MODE`, anatomical `v_open` stays strictly separate from boosted display `mouth_open`, and live SDF vowel height scales continuously by tracked `rawOpenY`. Always run `python engine/studio_server.py --self-test` after tracking edits, and benchmark real browser webcam CPU% using `--use-fake-device-for-media-stream`.
  - **Official VTube Studio Public Plugin WebSocket Bridge (`ws://127.0.0.1:8001`):** Streams live VTS webcam or iPhone FaceID tracking into our 4K model (never reverse-engineer VTS binaries).
- **Zero-Chrome / Any-Browser OBS Streaming, Transparent `Stay Under` Popups & 4-Language UI (`engine/studio_i18n.js`):**
  - **Way 1 — 1-Click `Go Live (OBS)` (Works in Desktop `.exe`, Firefox, Safari, Edge, Chrome & Brave):** Releases main-tab camera, **pauses the main tab's WebGL2 loop (`obsPopupPausesMain = true` -> `0%` GPU/CPU)**, opens a clean popup stage defaulting to **Transparent (`Alpha`)** + **`Stay Under`** (`TopMost = false` on `.exe`) with zero-crop proportional scroll-to-resize (`WM_MOUSEWHEEL` on `.exe`, `window.resizeTo` + `ResizeObserver` refit on `.html`, `Ctrl+Wheel` zoom inside) and a dark right-click menu (`Alpha/Green/Blue/Dark`, `Full/Bust/Face`, `Always on Top` / `Fullscreen`), and turns the paused main tab into an **OBS Live Remote Deck**.
  - **Way 2 — 1-Drag True-Alpha OBS:** In Desktop `.exe`, dragging the green OBS link button straight onto OBS adds a true-alpha `http://127.0.0.1:49210/obs` Browser Source (zero Chroma Key, webcam runs inside the `.exe`). Dragging `<Name>_Studio.html` directly onto OBS also auto-detects `window.obsstudio` for true alpha + auto-VTS (`ws://127.0.0.1:8001`).
  - **Explicit OBS Chroma Key Click-Path Rule (When Using Browser Window Capture):** Beginners look inside `Window Capture Properties` and cannot find Chroma Key. Always instruct explicitly across UI, PDF, and README: **`Sources (+) -> Window Capture -> select '<Name> — OBS Stage' -> OK -> Right-click Window Capture in Sources -> Filters (NOT Properties!) -> bottom Effect Filters (+) -> Chroma Key -> OK`** (with `#00FF00` matching OBS's default Green automatically).
  - Full-viewport **Streamer Mode (`F`)** with auto-hiding dock, **OBS Clean Hide (`H`)**, `Full / Bust / Face`, `Alpha / Green (#00FF00) / Blue / Dark / Light`, offline **Mic Voice Lip-Sync**, and collapsible **OBS URL Builder**.
  - **Offline Static Tailwind CSS (Zero CDN Boot Lag):** Always recompile `engine/studio_tailwind.min.css` via `python engine/build_tailwind_css.py` after editing Tailwind classes in `engine/preview_template.html` so `.html` and `.exe` run 100% offline with zero runtime CDN overhead.
  - **Strict Zero-Emoji Gate:** Verify zero Unicode emojis/pictographs (`[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0E\uFE0F\u200D\u2B50\u2B55\u231A-\u23FA]`) across `preview_template.html`, `studio_i18n.js`, `desktop_app/*.cs`, PDF, and README; use inline SVGs and plain marks (`○` / `×` / `■`).
  - **Safe Expression Hotkeys:** Bare `1–8` NEVER triggers expressions; expressions bind to **`Ctrl + Digit1..8`** (and `9/0/-/=`) via physical `ev.code` (IME-safe across EN/JA/ZH/KO) with unified mutually exclusive mood toggling and a **`Ctrl` / `Ctrl+Shift` / `Alt`** modifier selector in Track Setup.
  - **4-Language UI (`EN / 日本語 / 中文 / 한국어`):** Auto-detects browser language, supports `?lang=en|ja|zh|ko`, live-switches via header & Streamer Dock selectors, translates all 12 expression buttons + modals + Track Setup, and persists per model.
- **Zero-Server Persistence & Multi-Format Export (`engine/studio_exporter.js`):**
  - Auto-persists hand-painted PNG layers in **IndexedDB** (no 5 MB `localStorage` cutoff), supports fast local server save (`~37ms` with `Access-Control-Allow-Private-Network: true`), and provides zero-server **`Save Updated .HTML`** (`__PRISTINE_HTML_PARTS` + `baked_revision` cache precedence) alongside **Layered 4K RGBA `.PSD`** (standard Photoshop `8BIM` `0x03ED` ResolutionInfo + `0x0421` VersionInfo + `lyid` Layer IDs — verified opening cleanly in **Live2D Cubism 5.3**, Procreate, Photoshop, and CSP!), **Live2D `.ZIP`**, posed `.PNG`/`.WEBP`/`.JPG`, and `.JSON`.

## 2. Full Webcam Face Tracking & Direct Layer Saving
For full 60fps local MediaPipe 468-landmark + VBridger webcam tracking and direct **Save Painted Layers to Project** from `Inspect & Paint`:
```powershell
python engine/studio_server.py projects/<slug> --port 8765
```
Open `http://127.0.0.1:8765` in Chrome/Edge and click **Camera** (or click **Save Painted Layers to Project** to write brushed layers straight to `layers/` and rebuild the atlas).

### Post-Browser-Edit Sync & `Color & Depth` Bake Protocol (Never Skip!)
When the user edits layers or `Color & Depth` sliders in `http://127.0.0.1:8765`:
1. **Check Disk Timestamps on `projects/<slug>/layers/*.png`:** Confirm every latest painted layer saved to disk (including re-saves made after pausing/resuming a browser session) before re-packing.
2. **Bake `Color & Depth` into `rig/rig_config.json`:** `brightness`, `contrast`, `saturation`, and `back_hair_parallax` are stored in browser `localStorage` or downloaded `*_workspace.json`, NOT written automatically by `/api/save_layer`. Read the user's final values and bake them directly into `projects/<slug>/rig/rig_config.json -> tuning.visuals` before running `build_preview.py`, `export_bundle.py`, `build_desktop_exe.py`, `build_user_guide_pdf.py`, or capture scripts.
3. **Multi-Character Export Integrity:** Never hardcode DeepSeekMaid's `29` layers, `3072x4992` height, or `expr_headband` toggle — `build_user_guide_pdf.py` auto-reads `canvas_size`, `part_count`, and all `default: true` accessories (`expr_horns`, `expr_hairpin`, `expr_headband`).

## 3. Multi-Format Export (`engine/export_bundle.py`)
> [!NOTE]
> Whenever expressions are removed from a rig, purge stale `.exp3.json` files *before* re-exporting so old expressions do not linger in the Cubism bundle:
> ```powershell
> Remove-Item -Path "projects\<slug>\export\*_cubism_bundle\expressions\*.exp3.json" -ErrorAction SilentlyContinue
> python engine/export_bundle.py projects/<slug>
> ```

Exports under `projects/<slug>/export/`:
1. **`<Name>_live2d_layers.psd`**: 4K grouped RGBA Photoshop PSD (`3072×4096` upper-body or `3072×4992` full-body, including `bangs_shadow`, optional `halo`, and custom overlays) ready for Cubism Editor, Photoshop, Clip Studio Paint, or Procreate.
2. **`<Name>_cubism_bundle/`**:
   - `<Name>.8192/texture_00.png` (power-of-two 4K atlas up to `8192×4096`)
   - `<Name>.model3.json` (wired to all expressions + 4s idle motion)
   - `<Name>.physics3.json` (full 2-stage head smooth, 5-ch jelly eyes, bouncy mouth height/width, 4-segment hair chains, bangs pitch, optional halo)
   - `<Name>_idle.motion3.json` (4.0s breathing + `高光待机` highlight shimmer loop)
   - `expressions/*.exp3.json` (**12 standard expressions**: `开心` Happy `^ ^`, `难过` Sad, `瞪大眼` Wide-Eyed tiny-iris shock, `半睁眼` Half-Closed, `脸红` Blush, `脸黑` Gloom, `黑眼` Dark Eyes, `高光消失` No Highlights, `白眼` Blank Eyes, `前倾` Lean Forward, `变小` Mini/Chibi, plus optional headwear/halo & custom overlays)
   - `<Name>.cdi3.json` and `<Name>.vtube.json` (VBridger bindings & expression hotkeys)
3. **`<Name>_web_vtuber/`**: Standalone Web / OBS Browser Source VTuber package (`index.html`, `rig_config.json`, `texture_00.png` — click `OBS` in Studio for transparent background).
4. **BOOTH / Customer Commercial Release Package (`<Name>_BOOTH_Release.zip` — Zero-Admin `.exe` + Offline 4K `.html`):**
   - Recompile static offline CSS (if HTML utility classes changed) and build standalone customer HTML (direct browser MediaPipe CPU XNNPACK, zero dev-server prompts, `--embed-moc3 none`):
     ```powershell
     python engine/build_tailwind_css.py
     python engine/build_preview.py projects/<slug> --max-dim 8192 --customer-release --embed-moc3 none --out "projects/<slug>/export/<Name>_BOOTH_Release/<Name>_Studio.html"
     python engine/validate_outputs.py projects/<slug> "projects/<slug>/export/<Name>_BOOTH_Release/<Name>_Studio.html"
     ```
   - Build the Zero-Admin single-file `.NET 9` WebView2 Desktop App (`asInvoker` + ComCtl32 v6 manifest, `0 NativeBinary` embedded `WebView2Loader.dll`, `icacls /setintegritylevel Medium` post-build, Win32 `GetTokenInformation(TokenIntegrityLevel)` Low-IL webcam warning card, 1-Drag True-Alpha OBS `http://127.0.0.1:49210/obs`, `0px` Transparent `Stay Under` DirectComposition popup, Global Hotkeys `Ctrl+1..=`):
     ```powershell
     python engine/build_desktop_exe.py projects/<slug> <Name> `
       --studio-html "projects/<slug>/export/<Name>_BOOTH_Release/<Name>_Studio.html" `
       --out "projects/<slug>/export/<Name>_BOOTH_Release/<Name>.exe"
     ```
     *(Always test the `.exe` extracted into a normal folder like `C:\Users\user\Downloads\`, never inside a Low-IL workspace folder.)*
   - Generate the 6-page 4-language illustrated PDF User Guide (honest bold `NO .MOC3` notice on Page 1, `.exe` 1-Drag True-Alpha OBS + Browser Chroma Key click-path on Page 2, VTS defaults, 12-expression sheet, Light Mode Paint/PSD, FAQ & Terms of Use):
     ```powershell
     python engine/build_user_guide_pdf.py --project projects/<slug> --studio-html "projects/<slug>/export/<Name>_BOOTH_Release/<Name>_Studio.html" --out "projects/<slug>/export/<Name>_BOOTH_Release/<Name>_User_Guide_EN_JA_ZH_KO.pdf"
     ```
   - Package **5 clean, script-free top-level files** (`<Name>.exe`, `<Name>_Studio.html`, 4K `<Name>_live2d_layers.psd`, `<Name>_User_Guide_EN_JA_ZH_KO.pdf`, and 4-language `README_EN_JA_ZH_KO.txt` — NEVER include `.bat`, `.ps1`, or `.command` scripts, `desktop.ini`, or nested subfolders) and verify `0` Unicode emojis across all deliverables.
   - **Honest No-`.moc3` Disclosure:** Always state clearly in PDF Page 1, README, BOOTH listing, and showcase video that the pack contains the **standalone `.exe` + offline 4K `.html` Studio + 4K layered `.psd`** and **does NOT include a `.moc3` file**.
   - For 2-tier BOOTH packaging (Free PSD + Paid Full Pack), stylized halftone 1:1 gallery images, showcase videos, and YouTube -> BOOTH -> X publishing, pair **`.agents/skills/booth-launch-publish/SKILL.md`**, **`.agents/skills/frontend-design/SKILL.md`**, and **`.agents/skills/motion-graphics-video/SKILL.md`**.

## 4. Zero-Re-Rig iPad / Procreate / Clip Studio Round-Trip
Users can freely refine artwork on an iPad **without reconfiguring or re-rigging** the model:
- **Via PSD (Recommended):** Edit `export/<Name>_live2d_layers.psd` keeping the exact canvas size (e.g. `3072×4992`) and layer names (do not merge rig parts). Unpack updated layers back into `layers/` (updating expanded `bbox` values in `layers_manifest.json`) and re-run `auto_rig.py` + `build_preview.py --max-dim 8192` + `export_bundle.py`.
- **Via Individual PNGs:** Edit any `layers/<part>.png` with transparent background keeping the exact same pixel dimensions, overwrite in `layers/`, and re-run `auto_rig.py` + `build_preview.py --max-dim 8192` + `export_bundle.py`.
- *(Only physically relocating the eyes, brows, or mouth to a different face position requires re-adjusting landmarks.)*
