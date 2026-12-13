---
name: live2d-forge
description: >-
  Standardize character art to the 4K (3072x4096) Live2dMaker standard and extract
  clean 4K Live2D layers via palette-aware Nano Banana (image-generator)
  surgical peeling on chroma-green (#00E040) / chroma-blue (#1E6BFF) OR the optional
  local CUDA GPU hybrid `see-through` V3 backend, with automated face defringing,
  round-iris reconstruction, character-specific hair structuring, hair-tip recovery,
  and palette-adaptive 4K default part templates.
---

# Live2D Asset Forge — 4K Standardization, Surgical Peeling & Hybrid `see-through` V3

## Resolution & Mandatory DeepSeekMaid VTuber Anchor Standardization (4K Default)
- **MANDATORY Step 0 — Regenerate Anchored to `engine/templates/deepseek_apose_anchor.jpg` + Quantitative Symmetry & 5-Finger Gate (NEVER Skip!):** Even if a user's uploaded reference *looks* front-facing ("trap front-facing image"), subtle head tilt, narrow slit eyes, or tall 8-head fashion proportions yield tiny blurry faces (`~2.5×` fewer eye/face pixels!). ALWAYS invoke `image-generator` (Nano Banana 3) passing **`engine/templates/deepseek_apose_anchor.jpg` as Image 1 (STRICT VTuber proportion, head-size, big open jewel eye size, 0.0° dead-level symmetrical A-pose, generous white margins, and crisp 2.5D VTuber art-style anchor)** + the user's character reference as **Image 2 (character identity, hair, outfit, accessories, palette)**. BEFORE upscaling to 4K or running `see-through` / surgical peels, enforce ALL 3 Step-0 checks:
  1. **Quantitative VTuber Proportion Parity:** `~5.2–5.8` heads tall, `eye_sep ≈ 7.4–8.2% W`, `head half_w ≈ 7.0–7.8% W`, big open jewel eyes (`sclera_half_h ≥ 35px` at 4K), `eye_tilt ≤ 0.5°`.
  2. **Horizontal-Flip Symmetry Check:** Overlay flipped silhouette/face to verify level eyes, shoulders, hips, and heels (zero subtle 3/4 lean!).
  3. **5-Finger Hand & Anatomy Check:** Zoom into **BOTH hands** on the standardized A-pose and confirm **exact 5 clean anatomical fingers per hand** — if an AI generation produces 4 or 6 fingers, run targeted Chroma-Green hand surgery immediately (and mirror cleanly if symmetrical) BEFORE segmentation!
- **NEVER Run Destructive Post-Process Sharpeners or Blind Neural Upscalers Over Segmented Layers:** Always upscale standardized A-pose art to **4K (`3072×4096` for 3:4 upper-body portraits, `--target-height 4096`) *before* segmentation** so lineart, eyes, lashes, and pointed hair tips stay razor-sharp. Never apply unsharp masks or blind `RealESRGAN` passes over already-clean RGBA layers (they thicken/plasticize anime ink and amplify halos — fix blurry parts strictly via targeted Nano Banana 3 chroma surgical re-peels!).
- **Full-Body Preservation (NEVER Crop Feet):** Whenever the source character art is full-body, keep/extend `canvas_size` **strictly downward** (e.g., `3072×4608` or `3072×4992`, keeping `RES_SCALE = W / 864.0`) so feet & shoes render cleanly when zoomed out to `50%`.
- Downstream packing in `engine/auto_rig.py` supports up to **`8192×4096` (and `8192×8192`)** power-of-two RGBA atlases (even full-body `3072×4608` / `3072×4992` fits cleanly inside `8192×4096`!).

---

## Standard 6-Hero-Part Surgical Kit (Proactive Quality Gate for Every Model)

Raw neural decomposition (`see-through` V3) and initial peels consistently degrade the same **6 hero regions**. Rather than waiting for visual defects to appear in the final rig, proactively inspect these 6 parts isolated on a dark checkerboard (`layers/contact_sheet_audit.png`) and repair any defect with **pixel-locked Nano Banana 3 Chroma-Green (`#00E040`) / Chroma-Blue (`#1E6BFF`) surgery** (+ gated `phaseCorrelate` with `resp ≥ 0.15`, always backing up originals to `peels/orig_*_backup/`):

1. **Front Bangs (`bangs_center.png`):** Must have `<5%` semi-transparent pixels (`15 < a < 235`), zero blurry Stage-1 clouds, zero hard horizontal cuts, and zero floating disconnected lower scraps.
2. **Extended-Root Side Locks (`side_hair_l/r.png`):** Extend upper roots smoothly upward so they tuck cleanly *behind* `bangs_center` (never exposing bald temple gaps on fast head turns).
3. **Unified Solid Back Hair (`back_hair_veil.png`):** Must be ONE unbroken solid 4K layer (`<2%` AA edge pixels, solid behind neck/torso, centered crown tucked behind `bangs_center`, `20×24` mesh, calm `45%` default `back_hair_parallax`).
4. **360° Full-Round Crystal Irises (`eye_l/r_iris.png`):** Complete smooth round/oval eyeballs (`~95–110px` diameter at 4K) with continuous dark limbal rings (never flat-topped or half-lidded slices; specular dots on separate `eye_l/r_highlight`).
5. **Lashes, Eyelid Creases, Brows & Ears (`eye_l/r_lash_*`, `brow_l/r`, `ear_l/r`):** Move any double-eyelid crease mistakenly split onto `brow_l/r` back onto `eye_l/r_lash_upper`; mirror the spotless ear across `head_cx` if one ear root streaks.
6. **Unbroken Top-of-Head Accessories (`horns`, `hairpin`, `knot`, `headband`):** `see-through` Stage-2 head crops frequently slice off top knots, horns, or hairpins — always compare against the 4K source and surgically restore unbroken silhouettes!

### Mandatory Golden Facial Ratios & All-Layer White-Halo Defringing
- **DeepSeekMaid Golden Facial Anchor Ratios:** Verify/lock facial geometry (`eye_sep ≈ 1.048 * half_w`, `eye ΔY = 0.0px`, `eye→chin ≈ 0.924 * eye_sep`, **`nose t_y = 0.282`**, **`landmarks["mouth_kit"] t_y = 0.614–0.623`**, `Nose/Mouth ΔX ≤ 2px`) and always save SDF mouth metadata under `landmarks["mouth_kit"]` (never `mouth_layered`).
- **All-Layer White-Halo Cleaner (`engine/defringe_layers.py`):** Run `python engine/defringe_layers.py projects/<slug>` across **ALL** outlined layers (`body`, `hair`, `ears`, `neck`, `face_base`, `lashes`, `brows`, `accessories`, backing up to `peels/pre_defringe_backup/`) before packing so dark/OBS backgrounds show zero white outlines.

---

## Path A: Palette-Aware Nano Banana Surgical Peeling (Zero-GPU Default)

### Critical Operational Rules
1. **Palette-Aware Chroma Background Selection (NEVER white or "transparent"):**
   - `image-generator` outputs `.jpg` files into `<Artifact Directory Path>` (opaque RGB).
   - Pick the chroma background **opposite** to the character's palette — `extract_layers.py` auto-detects the key channel from the image corners and applies channel-exact despill:
     - **Chroma Green (`#00E040`)**: Default for **blue, cyan, navy, or purple-themed characters** (e.g., cyan halos, blue anime eyes, navy uniforms, dark midnight-blue hair) — zero spill on blue/cyan glow!
     - **Chroma Blue (`#1E6BFF`)**: Default for **green, olive, emerald, or warm/neutral characters** (e.g., olive maid dress, green ribbons).
     - **Chroma Magenta (`#FF00CC`)**: Fallback ONLY if the character features BOTH bright green and bright blue.
2. **Copy every generated `.jpg` immediately** from `<Artifact Directory Path>` into `projects/<slug>/standardized/` or `projects/<slug>/peels/` as `.png`.
3. **Pixel-Locked Surgical Peels:** Every peel MUST edit directly from `master_upper.png` or `face_crop.png` with strict instruction: *"Keep exact dimensions, aspect ratio, framing, scale, pose, and flat uniform `<CHROMA_HEX>` background — do NOT zoom, crop, or shift!"*

### Phase 1: Standardize `master_upper.png`
- Symmetrical front-facing upper-body portrait (from comfortable margin above top of hair/halo down to waist/hips).
- Straight-on neutral expression (eyes open looking straight ahead, gentle closed mouth, relaxed arms clear of torso/face).
- Flat uniform chosen chroma background (`#00E040` or `#1E6BFF`), zero gradients, zero drop shadows.

### Phase 2: Zoomed Face Crop (`1000×1000`)
Crop a square box tightly framing the head, bangs, face, ears, and collar (excluding high floating halos above the crown so eyes/mouth maximize pixel resolution!), upscale to `1000×1000` (`standardized/face_crop.png`), and save `standardized/crop_meta.json`:
```json
{ "master_size": [W, H], "face_crop_box": [x0, y0, x1, y1], "face_crop_size": [1000, 1000] }
```
Verify `face_crop.png` via `read_file`.

### Phase 3: Surgical Peels (7 Core + Optional 8th `halo.png`)
Launch in parallel on the SAME chroma key color as `master_upper.png`:

| Target (`peels/`) | Reference Input | Keep / Remove / Inpaint |
| :--- | :--- | :--- |
| `bald_head.png` | `master_upper.png` | Remove ALL hair, bangs, side strands, back hair, headwear, and any floating halo. Paint clean bald oval forehead/head + symmetrical ears + clean shoulders/collar. Keep eyes, brows, nose, mouth, body identical. |
| `body_neck.png` | `master_upper.png` | Remove head, face, all front/back hair, headwear, and halo. Keep torso/uniform/arms and smoothly extend the skin neck upward as a rounded cylinder behind where the chin sat. |
| `back_hair_veil.png` | `master_upper.png` | Remove head, face, front bangs, side strands, neck, body, arms, and any floating halo. Keep ONLY the long flowing back hair (and back veil if any), smoothly filled continuously behind where head & body sat. |
| `front_hair.png` | `master_upper.png` | Remove face, ears, neck, body, back hair, and any floating halo. Keep ONLY front bangs, top crown hair, and long cheek-framing front side hair strands (empty chroma cutout where face was). |
| `face_blank.png` | `face_crop.png` | Keep everything identical except remove both eyes (lashes, lids, sclera, irises), eyebrows, and mouth — fill smoothly with matching face skin & cheek blush. |
| `face_irises.png` | `face_crop.png` | Keep everything identical except remove upper/lower eyelashes and eyelid creases, revealing clean white sclera and FULL complete round irises (with pupils and specular highlights) at exact eye positions. |
| `face_mouth_open.png` | `face_crop.png` | Keep everything identical except open the neutral closed mouth into a cute natural medium-wide anime "Ah" talking mouth showing dark inner cavity, subtle white upper teeth edge, and soft pink tongue. |
| `halo.png` *(optional)* | `master_upper.png` | Remove the ENTIRE character (head, hair, face, body, uniform) leaving ONLY the floating geometric halo / head accessory cleanly intact at its exact pixel position on the flat chroma background. |

### Phase 4: 4K Extract & Visual QA
```powershell
python engine/extract_layers.py projects/<slug>
```
`extract_layers.py` defaults to **`--target-height 4096`** (`3072×4096` for 3:4 portraits), segments front & back hair into **11 overlapping hair layers** (`hair_crown`, `bangs_outer_l/r`, `bangs_inner_l/r`, `bangs_center`, crown-rooted `side_hair_l/r`, and 3-layer `back_hair_veil` + `back_hair_l/r`), synthesizes clipped `bangs_shadow` (`头发阴影`), extracts `halo` if `peels/halo.png` exists, and writes `contact_sheet.png`, `recomposed_check.png`, and `landmarks_debug.png`.

---

## Path B: Optional Hybrid `see-through` V3 Backend (Local CUDA GPU)

When a local CUDA GPU and `third_party/see-through` (`shitagaki-lab/see-through` V3 LayerDiff 3D + Marigold anime depth) are installed, you can replace the 7 body/head surgical peels with high-res neural layer decomposition paired with a single open-mouth peel:

1. **Pre-Segmentation 4K RGBA Input:** Upscale the clean chroma-keyed character portrait to **4K RGBA (`3072×4096`)** *before* running `see-through` so Stage 2 crops the head at full resolution. If the character has a floating halo, separate it cleanly into `peels/halo_4k.png` and feed the halo-free 4K RGBA (`standardized/master_no_halo_4k.png`) to `see-through`.
2. **Run Local `see-through` V3 (`engine/run_seethrough.py`):**
   ```powershell
   python engine/run_seethrough.py projects/<slug>/standardized/master_no_halo_4k.png --out-dir projects/<slug>/seethrough --resolution 1280
   ```
   Preserves **native `1280×1280` Stage-2 cropped head layers** (`headwear`, `face`, `irides`, `eyebrow`, `eyewhite`, `eyelash`, `ears`, `earwear`, `nose`, `mouth`) *before* any downscaling, alongside Stage-1 body/hair layers and `seethrough_contact_sheet.png`. (Pass `--group-offload` on lower-VRAM GPUs.)
3. **Pair with Pixel-Locked `peels/face_mouth_open.png`:** Generate `peels/face_mouth_open.png` from `standardized/face_crop.png` using Nano Banana (same rule as Path A) so live A/I/U/E/O vowels have authentic open-mouth art.
4. **Convert & Polish into 4K Live2D Layers (`engine/seethrough_to_layers.py`):**
   ```powershell
   python engine/seethrough_to_layers.py projects/<slug>
   ```
   Automatically handles:
   - **Tall headwear unclipping & cap-occluded crown brightening:** Stitches tall hats/caps clipped by Stage 2's head crop back from the 4K source into `peels/extra_headwear_4k.png` (for toggleable headwear via `engine/add_expression.py`) and brightens cap-shadowed crown hair for clean headwear-OFF mode.
   - **Zero-halo face defringing & round-iris completion (`engine/face_part_polisher.py`):** Eliminates white/pale-skin fringes on `mouth_open`, `mouth_closed`, `face_base` bottom chin/jaw, `nose`, and `eye_l/r_lash_upper/lower`, and reconstructs genuinely round/oval full eyeballs (`reconstruct_round_iris`) from flat/half-lidded raw `see-through` irises.
   - **Character-specific hair structuring (`11-lock` OR clean `simple_3tier`) & tip recovery (`engine/hair_structure.py`):** Analyzes actual hair overlap (`bangs_over_side` places `side_hair_l/r` BEHIND overlapping bangs with a tucked root; detects `ponytail_twintails` vs `curtain_back`), diffs `union(segmented_hair)` against original hair to **`≥ 99.6%` coverage**, and writes `layers/hair_tip_diff_audit.png`. When cohesive bangs frame cheek side locks + lush wavy back hair (and 5-lock slicing risks seams), use clean **`simple_3tier`** (Red cohesive `bangs_center` Z=80 → Blue extended-root `side_hair_l/r` Z=74/75 → Purple unified solid `back_hair_veil` Z=10 with `20×24` mesh).
   - **Targeted Nano Banana 3 Surgical Part Repair (Whenever `see-through` Outputs Blurry/Split/Clipped Parts):** Do NOT accept muddy 20% semi-transparent `see-through` back-hair clouds, clipped lashes, or short side-lock roots. Back up originals to `peels/orig_*_backup/`, invoke `image-generator` on a flat chroma-keyed crop (`#00E040` / `#1E6BFF`) to surgically regenerate crisp 4K replacements (especially ONE unbroken solid `layers/back_hair_veil.png` with `<2%` AA edge pixels, extended-root `side_hair_l/r`, or crisp lashes), and **always gate `phaseCorrelate` alignment strictly on `resp >= 0.15`** so low-confidence correlations never introduce ~20px shifts.
   - **Mandatory Collar / Interior Back-Neck Opening Surgery:** Inspect `layers/body.png` (`z=25`) vs `layers/neck.png` (`z=20`) at 500% zoom — whenever `body.png` retains an opaque interior back-collar wall behind the neck, back up to `peels/orig_collar_backup/` and carve out the interior opening along the front V-neckline ink line so `neck.png` rises cleanly *out of* the clothes.
   - **Exact 3×3 Face Warp, Analytical SDF Mouth & Palette-Adaptive 4K Templates (`engine/face_mouth_template.py`, `engine/default_templates.py`):** Use `face_mouth_template.py` for exact 3/4 head-turn face deformation + crisp WebGL2 analytical SDF A/I/U/E/O mouths, and pass `--use-templates` whenever raw extracted face parts are noisy or incomplete.

---

## Mandatory Post-Extraction Visual QA Gate (Both Paths)
Before running `auto_rig.py`, inspect **`layers/contact_sheet.png`**, **`layers/recomposed_check.png`**, **`layers/landmarks_debug.png`**, and (when present) **`layers/hair_tip_diff_audit.png`** with `read_file` and enforce all quality gates from **`live2d-qa-polish`**:
1. **Zero white outlines / pale halos** on `mouth_open`, `mouth_closed`, `face_base` chin/jaw, and `eye_l/r_lash_upper/lower` (check both dark checkerboard and skin).
2. **Genuinely round full irises** (`eye_l/r_iris`) — never flat-topped or flat-bottomed boxy slices.
3. **`≥ 99.6%` hair-tip coverage & solid unified back hair** (`<3%` semi-transparent edge pixels on `back_hair_veil.png`; surgically repair blurry `see-through` back hair with Nano Banana 3).
4. **Accurate character-specific hair Z-order** — overlapping front bangs stay intact in front of extended-root `side_hair_l/r`, and high ponytails/twintails stay unbroken.
5. **Collar/Neck opening carved cleanly** on `body.png` so `neck.png` never appears stuck behind the back of the collar (check at 500% zoom).
6. **Full-body feet preserved** (if full-body art) & **clean noise-free face parts** via `engine/default_templates.py` / `engine/face_mouth_template.py`.
