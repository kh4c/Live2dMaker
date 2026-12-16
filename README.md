<div align="center">

# Live2dMaker

**Antigravity + Nano Banana 3 4K Live2D VTuber Pipeline — From 1 Single Image to a Ready-to-Stream VTuber Setup**

![Antigravity + Nano Banana 3](https://img.shields.io/badge/Pipeline-Antigravity_%2B_Nano_Banana_3-3672FF?style=flat-square)
![WebGL2 60fps](https://img.shields.io/badge/Runtime-WebGL2_60fps-172352?style=flat-square)
![Zero-Admin Desktop App](https://img.shields.io/badge/Windows-.NET_9_Zero--Admin_.exe-3CE6FF?style=flat-square&labelColor=172352)
![4 Languages](https://img.shields.io/badge/UI-EN_%7C_JA_%7C_ZH_%7C_KO-FF6BA9?style=flat-square)
![MIT License](https://img.shields.io/badge/License-MIT-1E3A9E?style=flat-square)

<br />

<a href="https://github.com/kh4c/Live2dMaker/releases/download/v1.0-showcase/Live2dMaker_Workflow_Showcase_1080p60.mp4">
  <img src="docs/media/workflow_showcase_preview.webp" alt="Live2dMaker End-to-End Workflow Showcase Preview" width="840" />
</a>

<br />

**[Watch / Download Full 1080p60 Showcase Video with Beat-Synced Audio (37.4 MiB)](https://github.com/kh4c/Live2dMaker/releases/download/v1.0-showcase/Live2dMaker_Workflow_Showcase_1080p60.mp4)** · **[Release Page (`v1.0-showcase`)](https://github.com/kh4c/Live2dMaker/releases/tag/v1.0-showcase)** · **[Try a Free Finished Model on BOOTH.pm (0 JPY)](https://ipo42.booth.pm/items/9366591)** · **[FAQ](#faq)**

</div>

---

## What Is Live2dMaker?

**Live2dMaker** is an open-source (MIT), chat-driven **4K Live2D VTuber creation pipeline** built specifically around **Antigravity** (agent skills + live browser web preview) and **Nano Banana 3** (built-in image generation & surgical 4K chroma layer peeling). Drop in a single character illustration (or start from a text idea/sketch), and the pipeline walks you through automated 4K part extraction, auto-rigging, live chat/browser part editing and physics tuning, beat-synced showcase video rendering, and color-matched OBS streaming HUD generation — with **zero external image-generation API keys required**.

> [!IMPORTANT]
> **Pipeline Focus, Interactive Workflow & Honest Format Disclosure (No `.moc3` Support)**
> - **Not a "1-Click and Done" Pipeline:** Live2dMaker is an **interactive, human-in-the-loop studio workflow**, not a fire-and-forget 1-click generator. Getting clean 4K Live2D quality requires checking in at each stage — verifying the A-pose and hands, inspecting isolated layers, asking the AI in chat to run targeted **"surgeon" passes** on messy parts (hair, eyes, mouth, collar), testing movement in the live web preview, and occasionally cleaning up tiny stray pixels with the built-in brush/eraser or Procreate/CSP.
> - **Built for Antigravity + Nano Banana 3:** This workflow is designed to run directly inside **Antigravity** using its built-in **Nano Banana 3** image generator (`~10–20` image generations per full 4K model for A-pose standardization, chroma layer peeling, and part repairs; or `~6–10` when paired with the optional local CUDA GPU `see-through` V3 backend) alongside Antigravity's live web preview for interactive part & physics editing via chat.
> - **No `.moc3` Export (Important):** Sadly, Live2dMaker **does not export proprietary Live2D `.moc3` binaries**, so exported folders cannot be loaded directly into VTube Studio as a `.moc3` rig without first rigging the exported PSD in Live2D Cubism Editor.
> - **How You Stream & Edit Instead:** Every model runs immediately out of the box on Live2dMaker's **built-in offline 4K WebGL2 Studio (`_Studio.html`)** and **Zero-Admin Windows `.exe`** (with local ~6ms MediaPipe webcam tracking, 1-drag true-alpha OBS browser source, and global hotkeys), and also exports a **clean 4K 29-layer `.psd`** (Procreate / Clip Studio Paint / Photoshop / Live2D Cubism Editor compatible) plus standard Cubism JSON metadata (`.model3.json`, `.physics3.json`, `expressions/*.exp3.json`, `_idle.motion3.json`).

```mermaid
flowchart LR
    A["01 Single Image"] --> B["02 4K Layers & Auto-Rig"]
    B --> C["03 4K Studio Editor & .exe"]
    C --> D["04 16:9 & 9:16 Showcase Videos"]
    C --> E["05 Color-Matched OBS HUD Parts"]
    E --> F["06 Live Stream Vibe Check & OBS"]
```

<details>
<summary><strong>View 16-Frame Full Pipeline Storyboard (Click to Expand)</strong></summary>
<br />
<img src="docs/media/workflow_storyboard.jpg" alt="Live2dMaker 16-Frame Workflow Storyboard" width="100%" />
</details>

---

## Built-In 4K Studio Editor & OBS Remote Deck UI

Every generated model ships with a self-contained offline 4K WebGL2 Studio (`_Studio.html`) and an optional Zero-Admin `.NET 9` Windows desktop `.exe` — no external server or admin install required.

| Light-Mode 4K Layer Painter (`Inspect & Paint`) | Live 5-Channel Eye & 6-Node Cubism Pendulum Tuner |
| :---: | :---: |
| <img src="docs/media/ui_studio_paint.jpg" alt="Live2dMaker Light-Mode 4K Layer Paint UI" width="100%" /> | <img src="docs/media/ui_studio_physics.jpg" alt="Live2dMaker Live Physics and Cubism Pendulum Tuner UI" width="100%" /> |
| Edit all 29 4K RGBA parts live with docked palette, `L<->R` mirror symmetry, brush `Stabilize` & `StreamLine`, and 1-click `.HTML` save | Tune 5-channel jelly eyes, 6-node multi-segment hair pendulums, mouth bounce, color grading & back-hair parallax in real time |

<details>
<summary><strong>View Zero-Admin Desktop OBS &amp; Global Hotkeys Remote Deck (Click to Expand)</strong></summary>
<br />
<div align="center">
  <img src="docs/media/ui_remote_deck.jpg" alt="Live2dMaker OBS and Desktop Stage Remote Deck" width="760" />
</div>
<p align="center"><em>1-Drag True-Alpha OBS Browser Source (<code>http://127.0.0.1:49210/obs</code>), 0px borderless <code>Stay Under</code> desktop popup, and IME-safe Windows Global Hotkeys (<code>Ctrl+1..=</code>).</em></p>
</details>

---

## 12 Built-In Expressions, 3/4 Head Turns & Analytical SDF Vowels

Every rigged model automatically receives **12 curated `.exp3.json` expressions**, exact **3×3 head-turn perspective (`Yaw ±30° × Pitch ±25°`)**, and **infinite-resolution WebGL2 analytical SDF `A / I / U / E / O` lip-sync**:

<div align="center">
  <img src="docs/media/showcase_expressions_vowels.jpg" alt="12 Built-In Expressions, 3/4 Head Turns and Analytical SDF Vowels" width="100%" />
</div>

---

## Rigged 4K Character Examples (DeepSeekMaid & GPT Persona)

Full-body 4K Live2D rigs built end-to-end with Live2dMaker — preserving full feet, flowing multi-layer hair, wings, horns, and tails across 3/4 head turns and all 12 built-in expressions.

> **Want to test a finished output yourself?** You can download the complete **DeepSeekMaid** 4K pack (`.exe` + offline 4K `_Studio.html` + 4K 29-layer `.psd` + 4-language PDF guide) for **free (0 JPY, optional donation only)** on BOOTH.pm: **[Download DeepSeekMaid Free Pack on BOOTH](https://ipo42.booth.pm/items/9366591)**

<div align="center">
  <img src="docs/media/showcase_more_models.jpg" alt="DeepSeekMaid and Celestial Dragon (GPT Persona) 4K Live2D Examples" width="100%" />
  <br /><br />
  <img src="docs/media/showcase_dragon_expressions.jpg" alt="Celestial Dragon (GPT Persona) 3/4 Head Turns and Built-In Expressions" width="100%" />
</div>

---

## Color-Matched OBS Streaming Layouts & Live Stream Vibe Check

From the character's extracted color palette, Live2dMaker generates **4 switchable open-canvas streaming themes** (`Pop Atelier`, `Midnight Abyss`, `Pastel Ribbon Cafe`, `Comic Manga Zine` × 6 broadcast scenes = 36 verified 1080p PNGs) plus an interactive **Live Stream Vibe Check Simulator** to preview the model, HUD, stinger wipe, chat, and Japanese TTS lip-sync together before going live:

| 4 Color-Matched OBS Stream Themes (Starting / Chat / 16:9 Game) | Interactive Live Stream Vibe Check Simulator |
| :---: | :---: |
| <img src="docs/media/showcase_stream_themes.jpg" alt="Four Switchable Color-Matched OBS Stream Themes" width="100%" /> | <img src="docs/media/showcase_stream_vibe.jpg" alt="Live Stream Vibe Check Simulator with WebGL2 Live2D and Arcade Game" width="100%" /> |

---

## End-to-End 5-Stage Pipeline

| Stage | What Live2dMaker Generates | Key Capabilities |
| :--- | :--- | :--- |
| **01. Single Image -> 4K Live2D Rig** | 29 clean 4K RGBA parts, `8192×4096` atlas, WebGL2 deformer mesh & rig JSON | Mandatory A-pose & 5-finger anatomy gate; zero-GPU Nano Banana 3 chroma peels (**Path A**) or optional local CUDA `see-through` V3 hybrid (**Path B**); 6-Hero-Part isolated QA audit, zero-halo defringing, 360-degree round irises, 5-channel jelly eyes, 3×3 head-turn face warp, analytical SDF `A/I/U/E/O` mouth, 4-segment hair physics, and 12 built-in `.exp3.json` expressions. |
| **02. Built-In 4K Studio & Zero-Admin `.exe`** | Offline 4K `_Studio.html`, single-file `.NET 9` Windows `.exe`, 4K layered `.psd` | Live browser layer painter (`Stabilize`, `StreamLine`, `L<->R` mirror, docked palette), live physics/color/parallax tuner, `1600%` macro zoom + Alignment Ruler, `6ms` CPU XNNPACK MediaPipe 468-landmark + VBridger webcam tracking, 4-language UI (`EN / JA / ZH / KO`), 1-Drag True-Alpha OBS source, `Stay Under` transparent desktop popup, and IME-safe global hotkeys (`Ctrl+1..=`). |
| **03. Auto Showcase Videos (`16:9` & `9:16`)** | Beat-synced `1080p60` landscape & `1080x1920` vertical H.264/AAC MP4s | Deterministic 60fps Playwright + FFmpeg compositor locked to exact BPM & 22-band FFT kick maps, animated Ben-Day halftones, kinetic pop-logo lettering, multi-expression cycling, and social-ready `< 48 MiB` mastering. |
| **04. Character-Themed Streaming HUD Pack** | Modular transparent OBS HUD parts + 4 switchable themes × 6 scenes (36 PNGs) | Extracts the character's canonical color palette to generate welded multi-color pop-logo titles, lace trim, animated progress bars, alert banner frames, chat box frames, and verified true-alpha `16:9` gaming cutouts across 4 themes (e.g., *Pop Atelier*, *Midnight Abyss*, *Pastel Cafe*, *Manga Zine*). |
| **05. Interactive Live Stream Vibe Check** | Full-stage interactive browser stream simulator | Combines the live 60fps WebGL2 model, generated 4-theme HUD, halftone stinger transitions, interactive viewer chat/alerts, Japanese TTS / Gemini 3.8 Flash TTS FFT lip-sync, and a playable `16:9` arcade mini-game to test the complete streamer look before going live in OBS. |

---

## Core Technical Standards

- **Zero External Image-Gen Keys:** Uses Antigravity's built-in `image-generator` subagent (Nano Banana 3) for A-pose standardization, palette-aware chroma peeling (`#00E040` / `#1E6BFF` / `#FF00CC`), surgical layer repair, and on-demand props/overlays.
- **4K Pro-VTuber Motion Engine:**
  - **5-Channel Jelly Eyes:** Socket settle, lash flutter, elastic iris bounce, 3-stage cascading highlight bounce + 4s idle shimmer loop, pupil pulse, and harmonious 3/4 oval foreshortening.
  - **Exact 3×3 Face Warp & WebGL2 Analytical SDF Mouth:** Crisp `A/I/U/E/O` lip-sync at any zoom level with palette-sampled lip ink, teeth, tongue, optional fang, and 9-pose jawline tilt.
  - **Clean Expressions (12 Standard `.exp3.json`):** `Happy (^ ^)` (clean closed arches with eyeballs & lower lashes completely hidden), `Sad`, `Wide-Eyed` (`0.42×` shrunk irises + live slider), `Half-Closed`, 7 built-in FX toggles (`Blush`, `Gloom`, `Dark Eyes`, `No Highlights`, `Blank Eyes`, `Lean Forward`, `Mini Chibi`), plus optional toggleable headwear/halo.
- **Zero-Lag Streaming Performance:** Browser MediaPipe defaults to `CPU` (`XNNPACK SIMD`, ~6.3ms vs 143ms GPU readback stalls), with 60/72 FPS + 30 FPS Eco pacing, zero `backdrop-filter: blur()` over WebGL2, and lazy painter hydration in OBS/Streamer mode.
- **Honest Format Disclosure:** Exports standard 4K layered `.psd` (Procreate / Clip Studio / Live2D Cubism Editor compatible with zero re-rigging), Cubism/VTube Studio JSON metadata (`.model3.json`, `.physics3.json`, `expressions/*.exp3.json`, `_idle.motion3.json`, `.vtube.json`), offline 4K `_Studio.html`, and the Zero-Admin Windows `.exe`. No proprietary `.moc3` binary is bundled.

---

## Repository Map

```text
Live2dMaker/
├── AGENTS.md                                 # Always-on Antigravity rules, quality gates & cold-start protocol
├── README.md                                 # Project overview, showcase media, setup & CLI cheat sheet
├── requirements.txt                          # Python dependencies
├── docs/media/                               # Compact README showcase preview WebP & 16-frame storyboard
├── .agents/skills/                           # Progressive-disclosure Antigravity workflow skills
│   ├── live2d-maker/SKILL.md                 # End-to-end 4K creation workflow + 4 user approval checkpoints
│   ├── live2d-forge/SKILL.md                 # 4K standardization, Nano Banana peels, hybrid see-through V3 & surgery
│   ├── live2d-qa-polish/
│   │   ├── SKILL.md                          # 8 visual quality gates & 5-pass QA matrix
│   │   └── references/defect_catalog.md      # Root-cause -> fix playbook (Sections A-R)
│   ├── live2d-tune/SKILL.md                  # Conversational & Visual Editor rig/physics tuning
│   ├── live2d-express/SKILL.md               # On-demand expression overlays & props (.exp3.json)
│   ├── live2d-preview-export/SKILL.md        # 4K Studio, .exe builder, webcam/VTS, OBS & iPad PSD round-trip
│   ├── frontend-design/SKILL.md              # Model-harmonized UI, gallery & thumbnail visual design craft
│   ├── motion-graphics-video/SKILL.md        # Beat-synced 1080p60 & 9:16 halftone anime showcase videos
│   └── booth-launch-publish/SKILL.md         # 2-tier Free/Paid packaging, 1:1 halftone galleries & launch runbook
├── engine/
│   ├── extract_layers.py                     # Path A: 4K palette-aware chroma extraction & hair segmentation
│   ├── run_seethrough.py                     # Path B: Local CUDA GPU see-through V3 runner (native 1280 Stage-2)
│   ├── seethrough_to_layers.py               # Path B -> 4K Live2D layer converter & polisher
│   ├── defringe_layers.py / face_part_polisher.py  # Zero-halo defringing, chin cleanup & 360 round irises
│   ├── hair_structure.py                     # Character-structured hair overlap & >=99.6% hair-tip recovery
│   ├── default_templates.py / face_mouth_template.py # Palette-adaptive 4K fallbacks, 3x3 face warp & SDF mouth
│   ├── templates/                            # Anchor proportions, 3x3 face warp & vowel calibration JSONs
│   ├── auto_rig.py                           # 8192x4096 RGBA atlas packer & 4K Live2D rig generator
│   ├── build_preview.py                      # Self-contained offline 4K WebGL2 Studio HTML builder (--max-dim 8192)
│   ├── build_tailwind_css.py                 # Offline static Tailwind CSS compiler (zero CDN dependencies)
│   ├── build_desktop_exe.py                  # Zero-Admin .NET 9 single-file Windows .exe builder + OBS bridge
│   ├── preview_template.html                 # WebGL2 runtime, SDF mouth, Alignment Ruler & 4-lang Studio UI
│   ├── studio_i18n.js                        # 4-language runtime localization (EN / JA / ZH / KO)
│   ├── cubism_pendulum.js                    # Multi-chain inertial hair/eye/mouth pendulum solver
│   ├── part_painter.js                       # Browser Part Painter with L<->R mirror & Stabilize/StreamLine
│   ├── camera_bridge.js / studio_server.py   # MediaPipe 468 + VBridger camera bridge & local direct-save server
│   ├── tune_rig.py / add_expression.py       # Rig tuning patch applier & custom expression/prop wirer
│   ├── export_bundle.py / validate_outputs.py # Layered 4K PSD, Cubism/VTS/OBS exporter & automated validator
│   ├── build_stream_showcase_tool.py         # Interactive 4-theme VTuber stream layout & Vibe Check simulator
│   ├── generate_stream_voices.py             # Japanese streamer voice clips (Google TTS / Gemini 3.8 Flash TTS)
│   ├── capture_workflow_reel_assets.py       # Deterministic 30fps rig/assembly/HUD/Vibe Check asset capturer
│   └── render_workflow_showcase_video.py     # Beat-synced 1080p60 workflow motion-graphics compositor
├── projects/                                 # Local character projects (git-ignored)
└── third_party/                              # Optional local CUDA repos (git-ignored, e.g. see-through)
```

---

## Setup

### 1. Core Python Environment (Required)
```powershell
pip install -r requirements.txt
```

### 2. Optional Webcam Tracking, Motion Video Rendering & Automated Visual QA
```powershell
pip install mediapipe playwright
playwright install chromium
# Ensure ffmpeg / ffprobe are available on PATH for 1080p60 showcase rendering
```

### 3. Optional Local CUDA GPU Hybrid `see-through` V3 Backend
If you have an NVIDIA CUDA GPU and want Path B neural layer decomposition:
```powershell
git clone https://github.com/shitagaki-lab/see-through third_party/see-through
# Install PyTorch CUDA + third_party/see-through requirements per its README
```

---

## Quick CLI Cheat Sheet

> **Using Antigravity:** Just describe the character you want or drop an image in chat. Because `AGENTS.md` and `.agents/skills/` live at the repo root, any fresh session automatically discovers the full workflow, approval checkpoints, and visual quality gates.

```powershell
# 1a. Path A (Zero-GPU Nano Banana surgical peels) -> 4K layers
python engine/extract_layers.py projects/<slug>

# 1b. Path B (Optional CUDA GPU see-through V3) -> 4K Live2D layers
python engine/run_seethrough.py projects/<slug>/standardized/master_no_halo_4k.png --out-dir projects/<slug>/seethrough --resolution 1280
python engine/seethrough_to_layers.py projects/<slug>

# 2. Auto-rig & pack 8192x4096 atlas (character name is POSITIONAL — never pass --name)
python engine/auto_rig.py projects/<slug> "<CharacterName>"

# 3. Build full-fidelity offline 4K WebGL2 Studio HTML
python engine/build_preview.py projects/<slug> --max-dim 8192

# 4. Build Zero-Admin Windows Desktop .exe (requires .NET 9 SDK)
python engine/build_desktop_exe.py projects/<slug>

# 5. Purge stale .exp3.json (if expressions changed), export 4K PSD + Cubism/VTS + Web/OBS & validate
Remove-Item -Path "projects\<slug>\export\*_cubism_bundle\expressions\*.exp3.json" -ErrorAction SilentlyContinue
python engine/export_bundle.py projects/<slug>
python engine/validate_outputs.py projects/<slug>

# 6. Optional: Launch local 60fps webcam tracking + direct browser-paint layer-save server
python engine/studio_server.py projects/<slug> --port 8765
```

---

## Editing Parts on iPad (Zero Re-Rigging)

1. Open `projects/<slug>/export/<Name>_live2d_layers.psd` in **Procreate**, **Clip Studio Paint**, or **Photoshop**.
2. Repaint or refine any layer while keeping the **canvas size** and **layer names** unchanged (do not merge separate rig parts).
3. Unpack the edited `.psd` back into `projects/<slug>/layers/` (or overwrite individual `layers/*.png` keeping exact dimensions) and re-run `auto_rig.py`, `build_preview.py --max-dim 8192`, and `export_bundle.py`. No re-rigging required.

---

## FAQ

### How is the hair, eye, and mouth layer split done — is it one-shot?
No, it is not one-shot. After the initial separation, the workflow uses targeted **"surgeon" passes** on each major part (`front bangs`, `side locks`, `solid back hair`, `eyes`, `mouth`, `headwear`). A "surgeon" pass isolates just one messy layer, feeds Nano Banana 3 the standardized 4K base portrait so it re-extracts only that clean part on a flat chroma background (filling in occluded roots or strands behind other layers), and then auto-aligns and defringes it back into the rig. You audit each isolated part and test it live in the web preview, tell the AI in chat which exact piece needs fixing, and clean up any remaining stray pixels with the preview's built-in brush/eraser.

### How do you keep lighting and edges consistent across 10–20 passes without seams when the hair moves?
Every pass references the exact same standardized 4K front-facing base portrait on a flat chroma green/blue background, followed by gated `phaseCorrelate` pixel alignment, inward-ink edge defringing, and nearest-opaque RGB edge-bleeding (eliminating pale outlines on dark/OBS backgrounds). The main factor is the interactive **"surgeon" audit loop**: move the head and hair around in the live WebGL2 preview, spot any specific piece with a seam or lighting shift, and tell the AI in chat to re-extract and blend just that part until it sits cleanly.

### How many Nano Banana 3 generations does a full 4K model use?
Usually **~10–20 Nano Banana 3 image generations** per full 4K model (covering A-pose standardization, initial chroma peels, and targeted surgeon repairs), or **~6–10** when paired with the optional local CUDA GPU `see-through` V3 backend.

### Does Live2dMaker export `.moc3` files for VTube Studio?
Sadly no — Live2dMaker does not export proprietary Live2D `.moc3` binaries. Every model runs immediately out of the box in the bundled offline 4K WebGL2 Studio (`_Studio.html`) and Zero-Admin Windows `.exe` (with ~6ms local MediaPipe webcam tracking, 1-drag true-alpha OBS browser source, and global hotkeys). It also exports a clean 4K 29-layer `.psd` and standard Cubism JSON metadata if you want to import and finish a `.moc3` rig inside Live2D Cubism Editor.

### Do you plan to add ComfyUI support?
Not planned right now. The pipeline is specifically built around Antigravity's interactive chat + live web preview loop so you can inspect parts moving in real time and ask the AI to do targeted surgeon fixes with Nano Banana 3. All extraction scripts, rig code, and the WebGL2 viewer are MIT-licensed if anyone wants to wrap them into ComfyUI nodes.

### Can I test a finished model without installing anything?
Yes — you can download the complete **DeepSeekMaid** 4K pack (`.exe` + offline 4K `_Studio.html` + 4K 29-layer `.psd` + 4-language PDF guide) for **free (0 JPY, optional donation only)** on **[BOOTH.pm](https://ipo42.booth.pm/items/9366591)**.
