---
name: live2d-maker
description: >-
  End-to-end "Live2D Maker for Dummies" 4K chat workflow inside Antigravity using
  the Live2dMaker 4K VTuber Standard (with Nano Banana surgical peels or
  optional local CUDA GPU hybrid `see-through` V3). Use when the user wants to turn
  a text idea, sketch, reference, or finished character drawing into an interactive
  rigged 4K upper-body Live2D model with 5-channel jelly eyes, bouncy mouth,
  4-segment character-structured hair physics, floating halo/accessories, and
  expression toggles.
---

# Live2D Maker — 4K End-to-End VTuber Workflow

Guide the user through turning **any** input (text idea, reference, or finished art) into a live, rigged, exportable **4K (`3072×4096`)** upper-body Live2D model using Antigravity's native `image-generator` (Nano Banana) + `engine/` (and optionally the local CUDA GPU hybrid **`see-through` V3** backend).

## Prerequisites Check
Verify Python has `PIL`, `numpy`, `cv2`, and `scipy` (plus `mediapipe` for optional local 468-landmark camera tracking, and CUDA PyTorch + `third_party/see-through` if using the optional `see-through` V3 backend). Create:
`projects/<slug>/{input,standardized,peels,layers,rig,export}` (plus `seethrough/` when using Path B).

## Interactive Stage-by-Stage UX & Mandatory Human Checkpoints (NEVER Auto-Proceed!)
**This is NOT a "1-click and done" pipeline** — it is an **interactive, human-in-the-loop studio workflow** where high quality comes from inspecting each stage together, running targeted **"surgeon"** passes on messy layers (hair, eyes, mouth, collar), testing motion in the live web preview, and optionally touching up stray pixels with the built-in painter. **NEVER run multiple stages blindly or burn Nano Banana 3 quota without checking in.** At every checkpoint below:
1. Show the visual audit image(s) first (linked clearly in chat) with a short 2–3 line plain-English summary (avoid jargon walls).
2. Call `ask_question` with concise multiple-choice actions (putting the recommended next step first with `(Recommended)`) so the user can proceed with one click, request a targeted **"surgeon" fix** on a specific part, or stop once they have what they need.
3. Wait for the user's answer before running the next stage. Never auto-build commercial BOOTH packs, showcase videos, or OBS stream layouts unless the user explicitly selects them at **Checkpoint 0** or **Checkpoint 4**.

### Checkpoint 0 — Kickoff & Scope Picker *(BEFORE generating any image)*
After inspecting the user's input (text idea, sketch, or finished drawing) and checking whether local CUDA `see-through` V3 is installed, call `ask_question` to lock in:
- **Framing:** `Upper-body VTuber bust (Recommended, fastest)` / `Full-body (preserve shoes & feet when zoomed out)`
- **Layer Extraction Backend:** `Nano Banana 3 chroma peels — Zero GPU (Recommended)` *(or mark Hybrid CUDA `see-through` V3 `(Recommended)` if detected locally)* / `Hybrid local CUDA see-through V3 + Nano Banana surgeon`
- **Target Output Scope:** `4K Interactive Studio + 4K Layered PSD (Recommended)` / `Full Streamer Pack (Studio + Windows .exe + OBS Stream Layouts)` / `Commercial Launch Pack (Studio + .exe + Showcase Videos + BOOTH Gallery)`

### Checkpoint 1 — Standardized A-Pose Anchor, Proportions & 5-Finger Gate *(STOP before 4K upscale & layer extraction)*
- Show the DeepSeekMaid-anchored symmetrical A-pose side-by-side against `engine/templates/deepseek_apose_anchor.jpg`, the horizontal-flip symmetry overlay, and 2x zoomed crops of BOTH hands verifying 5 clean anatomical fingers per hand.
- Call `ask_question`:
  - `Looks great — upscale to 4K and extract layers (Recommended)`
  - `Regenerate A-pose (tweak hair, eyes, outfit, or hands)`
  - `Add or change a toggleable accessory/prop first (hat, veil, horns, halo, ears)`

### Checkpoint 2 — Isolated 4K Layer Audit & Targeted "Surgeon" Picker *(STOP before `auto_rig.py`)*
- Show `layers/contact_sheet_audit.png` (isolated on dark checkerboard), `layers/front_hair_zoom_audit.png`, `layers/recomposed_check.png`, collar/neck opening zoom, and `layers/hair_tip_diff_audit.png` (`>= 99.6%`).
- Call `ask_question` (`is_multi_select: true`) so the user can approve or point directly to any part that needs a targeted **"surgeon" pass** (isolating that one broken piece on a flat chroma background using the 4K base image, re-extracting hidden strands/roots, auto-aligning, and defringing):
  - `All parts look clean — run 4K Auto-Rig & build live Studio preview (Recommended)`
  - `Run Surgeon on Front Bangs / Side Locks`
  - `Run Surgeon on Solid Back Hair`
  - `Run Surgeon on Eyes / Lashes / Brows or Mouth`
  - `Run Surgeon on Collar / Neck / Headwear / Accessories`

### Checkpoint 3 — Live 4K Interactive Studio Review & Polish Menu *(STOP before final packaging or add-ons)*
- Show the 5-pass QA contact sheet (Front, 3/4 Left/Right, `Happy (^ ^)`, `Wide-Eyed`, `50%` full-body feet, `Alignment Ruler`) AND provide the live browser Studio link (`http://127.0.0.1:8765/`) so the user can move the head/hair around, spot any seam in motion, hand-paint stray pixels, or adjust `Color & Depth`.
- Call `ask_question`:
  - `Looks great — bake edits and export final 4K Studio + PSD (Recommended)`
  - `I want to hand-paint layers or tune Color & Depth in the browser Studio first`
  - `Run Surgeon fix on a part that looks off while moving`
  - `Tune physics, face warp, or part offsets in chat`
  - `Add custom expression overlays or props (star/heart eyes, tears, mic, console)`
- Always bake any edited `layers/*.png` and `Color & Depth` (`tuning.visuals`) before final exports.

### Checkpoint 4 — Optional Add-Ons & Publishing Gate *(STOP before videos, stream layouts, or any upload)*
- Once the rigged 4K model is signed off, call `ask_question` (`is_multi_select: true`) to ask what (if anything) the user wants next:
  - `Done for now — keep my 4K Studio & PSD (Recommended)`
  - `Build Zero-Admin Windows .exe + 4-Language PDF User Guide`
  - `Generate 4-Theme Color-Matched OBS Stream Layouts & Live Vibe Check`
  - `Render 16:9 & 9:16 Beat-Synced Halftone Showcase Videos`
  - `Prepare 2-Tier BOOTH.pm Gallery & Launch Pack`
- Before any online publishing (YouTube / BOOTH / X / Instagram), show verified ZIPs, PDF QA grid, gallery slides, copy, and video storyboards, and wait for explicit final confirmation.

## Step-by-Step Pipeline

### Step 1 — Mandatory DeepSeekMaid Anchor Standardization, Flip-Symmetry & 5-Finger Gate (4K Target) -> [CHECKPOINT 1]
Follow **`live2d-forge`**:
- **NEVER skip DeepSeekMaid-anchored standardization!** Even if an uploaded drawing *appears* front-facing ("trap front-facing image"), always pass **`engine/templates/deepseek_apose_anchor.jpg` as Image 1 (STRICT VTuber proportion ~5.2–5.8 heads tall, large expressive head `half_w ≈ 7.0–7.8% W`, big open jewel eyes `sclera_half_h ≥ 35px` at 4K, `eye_tilt ≤ 0.5°`, 100% symmetrical A-pose, crisp 2.5D VTuber cel-shading)** + the user's art as **Image 2 (design, outfit, palette)** to `image-generator` (Nano Banana 3).
- **Mandatory Pre-Upscale Gates:** Visually verify side-by-side parity against `deepseek_apose_anchor.jpg`, run a **horizontal-flip symmetry check**, and **zoom into BOTH hands to confirm 5 clean anatomical fingers per hand** BEFORE upscaling!
- **Blue/cyan/navy/lavender-themed character** → use flat solid **Chroma Green `#00E040`** for surgical peels!
- **Green/olive/warm-themed character** → use flat solid **Chroma Blue `#1E6BFF`** for surgical peels!
- Upscale the verified symmetrical A-pose to **4K (`3072×4096` upper-body, or `3072×4608` / `3072×4992` for full-body art so feet/shoes stay visible when zoomed out while keeping `RES_SCALE = W / 864.0`)** before segmentation. **NEVER run blind unsharp filters or neural upscalers (`RealESRGAN`) over already-segmented RGBA layers.**

### Step 2 — 4K Layer Extraction (Path A: Nano Banana Peels OR Path B: Hybrid `see-through` V3) -> [CHECKPOINT 2]
Follow **`live2d-forge`**:
- **Path A — Nano Banana Surgical Peels (Zero-GPU Default):**
  1. Create a `1000×1000` zoomed `standardized/face_crop.png` + `crop_meta.json`.
  2. Run the 7 parallel surgical `image-generator` peels on the chosen chroma background (plus an 8th peel `peels/halo.png` whenever the character has a floating halo or crown accessory).
  3. Run 4K extraction (`--target-height 4096` default → `3072×4096`):
     ```powershell
     python engine/extract_layers.py projects/<slug>
     ```
- **Path B — Optional Hybrid `see-through` V3 Backend (Local CUDA GPU):**
  1. Upscale the clean portrait to **4K RGBA (`3072×4096`)** (with any floating halo separated to `peels/halo_4k.png`) so Stage 2 crops the head at high resolution.
  2. Run `see-through` V3 locally preserving **native `1280×1280` Stage-2 head layers**:
     ```powershell
     python engine/run_seethrough.py projects/<slug>/standardized/master_no_halo_4k.png --out-dir projects/<slug>/seethrough --resolution 1280
     ```
  3. Pair with pixel-locked `peels/face_mouth_open.png` (from `face_crop.png`) for A/I/U/E/O vowels, then convert & polish into 4K Live2D layers (unclips tall headwear, brightens cap-occluded crown hair, runs `engine/face_part_polisher.py`, `engine/hair_structure.py`, and optional `engine/default_templates.py`):
     ```powershell
     python engine/seethrough_to_layers.py projects/<slug>
     ```
     *(Add `--use-templates` when extracted eyes/mouth/nose/face need crisp palette-adaptive 4K template replacement.)*
- **Mandatory Isolated Pre-Rig Audit & 6-Hero-Part Surgical Gate (Both Paths):** Render an isolated dark-checkerboard contact sheet (`layers/contact_sheet_audit.png`) + front-hair zoom audit (`layers/front_hair_zoom_audit.png`) alongside `layers/recomposed_check.png`, `layers/landmarks_debug.png`, and `layers/hair_tip_diff_audit.png`, and inspect via `read_file`. Never rig until every permanent check passes:
  1. **6-Hero-Part Surgical Gate** (repair noisy raw extractions via Nano Banana 3 on flat chroma + gated `phaseCorrelate` `resp >= 0.15`): **(1) Front Bangs** (`<5%` semi-transparent pixels, zero cuts/scraps), **(2) Extended-Root Side Locks** (tucked behind bangs), **(3) Unified Solid Back Hair** (`<2%` AA, crown tucked behind bangs), **(4) Truly Round 360° Irises** (`eye_l/r_iris`), **(5) Clean Lashes/Eyelid Crease/Brows** (move any double-eyelid crease off `brow_l/r` back to `eye_l/r_lash_upper`), and **(6) Unbroken Top-of-Head Knots/Horns/Headwear** (zero Stage-2 top slicing).
  2. **Zero White Outlines / Pale Halos Across ALL Outlined Layers:** Run `python engine/defringe_layers.py projects/<slug>` across `body`, `back_hair_veil`, `bangs_center`, `side_hair_l/r`, `ear_l/r`, `face_base`, `neck`, lashes, brows, mouth, and accessories.
  3. **Golden Facial Ratios & Symmetry:** Anchor `nose t_y ≈ 0.282`, `landmarks["mouth_kit"] t_y ≈ 0.614–0.623`, `Nose/Mouth ΔX ≤ 2px`, and mirror clean ear if one root streaks.
  4. **`≥ 99.6%` Hair-Tip Coverage & Clean Overlap Order** (`11-lock` OR clean `simple_3tier`: front bangs over extended-root `side_hair_l/r` over unified solid `back_hair_veil`).
  5. **Collar/Neck Opening Carved Cleanly** on `body.png` at 500% zoom so `neck.png` rises out of the clothes (back up original to `peels/orig_collar_backup/`).
  6. **Full-Body Feet Preserved** (when source is full-body) & clean face parts via `engine/face_mouth_template.py` / `engine/default_templates.py`.

### Step 3 — 4K Auto-Rigging (`8192×4096` Atlas Standard)
Pack a crisp power-of-two RGBA atlas `rig/texture_00.png` (up to **`8192×4096`** / `8192×8192`, with 6–8px nearest-opaque edge-bleed, **`20×24`** mesh on unified `back_hair_veil`, and calm **`45%` default `back_hair_parallax`**) and generate `rig/rig_config.json` (exact 3×3 face warp, 5-channel jelly eyes, WebGL2 analytical SDF A/I/U/E/O mouth, unified 3D spherical head/occiput rotation, optional floating `halo`, and **12 standard `.exp3.json` expressions**: `Happy (^ ^)`, `Sad`, `Wide-Eyed (瞪大眼)` tiny-iris shock, `Half-Closed` + 7 built-in FX toggles + optional headwear/halo — NO `Angry`/`Pout`):
```powershell
python engine/auto_rig.py projects/<slug> "<CharacterName>"
```
*(If `see-through` extracted toggleable tall headwear like `peels/extra_headwear_4k.png`, wire it cleanly via `engine/add_expression.py`.)*

### Step 4 — Live Interactive WebGL2 Preview, Visual QA & Polishing -> [CHECKPOINT 3]
1. Follow **`live2d-preview-export`** to register, build (`--max-dim 8192`), and validate `<Artifact Directory Path>/<slug>_live2d_studio.html`.
2. Before presenting the model as finished, run **`live2d-qa-polish`** (5-pass visual QA matrix using **Alignment Ruler `#btnRuler`**, **`Static`** freeze mode, and **`Face (340%)` / `Eye (850%)` / `1600%` Macro Zoom** covering dark-checkerboard zero-halo audit, collar opening, solid back hair, round-iris blink/gaze, `≥ 99.6%` hair-tip diff, extreme angles + `50%` full-body feet zoom-out + **Auto Test**, fast-motion whips, SDF A/I/U/E/O vowels + **Macro `Happy (^ ^)` zero-eye-leak check**, and `Wide-Eyed` iris shrink).
3. Present the verified interactive Studio artifact to the user.

### Step 5 — Iterate, iPad Round-Trip & Custom Expressions
- Tune parts, offsets, or physics via chat or Visual Editor patch → load **`live2d-tune`**.
- Debug or polish any halo, boxy-iris, hair-tip, back-hair, collar, seam, happy-eye, or fast-motion issue → load **`live2d-qa-polish`**.
- Add custom overlays or props (star eyes, heart eyes, tears, microphone, game console, toggleable hats/caps) → load **`live2d-express`**.
- Export layered `.psd` (standard Photoshop `8BIM` + `lyid`, supports **zero-re-rig iPad Procreate/CSP round-tripping**) and Cubism/VTS bundle (`.physics3.json`, 4s `_idle.motion3.json`, 12 `expressions/*.exp3.json`, `.vtube.json`) → load **`live2d-preview-export`**.

### Step 6 — Commercial BOOTH Release Package (5 Script-Free Files & Honest No-`.moc3`) -> [CHECKPOINT 4]
Follow **`live2d-preview-export`** Section 3.4:
1. Build the standalone customer 4K Studio HTML (zero-lag `CPU` MediaPipe delegate, offline static Tailwind CSS, lazy `PartPainter`, 60/72 FPS + `30 FPS Eco`, 4 languages `EN/JA/ZH/KO`, 1-Click `Go Live (OBS)` transparent `Stay Under` popup, and 1-Drag `window.obsstudio` auto-alpha + VTS Bridge) and the Zero-Admin single-file `.NET 9` `.exe`:
   ```powershell
   python engine/build_preview.py projects/<slug> --max-dim 8192 --customer-release --embed-moc3 none --out "projects/<slug>/export/<Name>_BOOTH_Release/<Name>_Studio.html"
   python engine/validate_outputs.py projects/<slug> "projects/<slug>/export/<Name>_BOOTH_Release/<Name>_Studio.html"
   python engine/build_desktop_exe.py projects/<slug> <Name> --studio-html "projects/<slug>/export/<Name>_BOOTH_Release/<Name>_Studio.html" --out "projects/<slug>/export/<Name>_BOOTH_Release/<Name>.exe"
   ```
2. Generate the 6-page 4-language illustrated PDF User Guide (bold `NO .MOC3` notice on Page 1, `.exe` 1-Drag True-Alpha OBS + visual Browser Chroma Key diagram on Page 2, VTS defaults, live 12-expression sheet, Light Mode Paint/PSD, FAQ & Terms of Use) and visually inspect `pdf_pages_qa_grid.png`:
   ```powershell
   python engine/build_user_guide_pdf.py --project projects/<slug> --studio-html "projects/<slug>/export/<Name>_BOOTH_Release/<Name>_Studio.html" --out "projects/<slug>/export/<Name>_BOOTH_Release/<Name>_User_Guide_EN_JA_ZH_KO.pdf"
   ```
3. Pack **ONLY 5 clean, 100% script-free top-level files** into `<Name>_BOOTH_Release.zip` (**NEVER** include `.bat`, `.ps1`, `.command`, `desktop.ini`, or nested duplicate folders): `<Name>.exe`, `<Name>_Studio.html`, `<Name>_live2d_layers.psd`, `<Name>_User_Guide_EN_JA_ZH_KO.pdf`, and `README_EN_JA_ZH_KO.txt`.

### Step 7 — Model-Themed 1080p60 Halftone Genki Showcase Video (BOOTH PV / Trailer)
Follow **`motion-graphics-video`** end-to-end:
1. **Synthesize 144 BPM Copyright-Free Genki BGM + Beat-Locked SFX (`25 frames/beat`, exact `30.00s`):**
   ```powershell
   python engine/generate_genki_bgm.py --out "<scratch>/bgm_genki_144bpm.wav"
   ```
2. **Capture Deterministic 60Hz Transparent WebGL2 Clips + Split-Stage Paint & OBS UI Shots** (inspect key frames via `read_file` before encoding, including `expr_chibi` framing):
   ```powershell
   python engine/capture_showcase_clips.py --studio "projects/<slug>/export/<Name>_BOOTH_Release/<Name>_Studio.html" --out "<scratch>/clips"
   ```
3. **Render 1080p60 Model-Matched Halftone Motion-Graphics Master MP4** (strictly matched to the character's own palette, with **100% honest package disclosure — never claim `"Cubism"` or `.bat` when no `.moc3` is bundled; display `※ NO .MOC3 (.moc3なし)` clearly on the finale card!**):
   ```powershell
   python engine/render_showcase_video.py --clips "<scratch>/clips" --bgm "<scratch>/bgm_genki_144bpm.wav" --out "projects/<slug>/export/<Name>_BOOTH_Showcase/<Name>_Showcase_1080p60.mp4" --storyboard "<scratch>/storyboard_grid.png"
   ```
4. **Verify Technical & Visual QA:** Confirm `1920×1080`, `60 fps`, `yuv420p` (`tv` range), `30.0s`, `48 kHz` stereo AAC via `ffprobe`, and visually inspect `storyboard_grid.png` via `read_file`.
