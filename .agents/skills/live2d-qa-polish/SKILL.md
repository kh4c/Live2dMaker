---
name: live2d-qa-polish
description: >-
  Visual QA, edge-halo defringing, round-iris verification, hair-tip diff audit,
  solid back-hair surgery, collar/neck opening check, full-body feet check, clean
  closed Happy (^ ^) eyes, 3x3 face warp & SDF mouth audit,
  extreme-angle/fast-motion hair physics, and Studio UI polishing playbook for
  Live2dMaker (4K VTuber Standard). Use after auto-rigging any new
  Live2D model or whenever visual, anatomy, expression, or Studio UI issues appear.
---

# Live2D Visual QA & Polishing Playbook (4K Standard)

A battle-tested verification protocol and troubleshooting index distilled from building and polishing Live2dMaker models under the **4K VTuber Rigging Standard** (Nano Banana peels and hybrid `see-through` V3). Run this checklist before signing off on any model, and open [references/defect_catalog.md](./references/defect_catalog.md) for deep root-cause and fix procedures.

---

## 0. Eight Permanent Non-Negotiable Quality Rules

Never sign off on a model that breaks any of these 8 hard-won rules:

1. **Zero White Outlines / Pale Halos Across ALL Outlined Layers (`engine/defringe_layers.py` + `engine/face_part_polisher.py`):** Run `defringe_layers.py` across `body`, `hair`, `ears`, `neck`, `accessories`, `face_base` chin/jaw, `nose`, and `eye_l/r_lash_upper/lower`, verify on **BOTH dark checkerboard AND skin**, keep 6–8px `alpha == 0` RGB edge-bleed in `auto_rig.py` + `exact=True` WebP in `build_preview.py`, and **never** apply blind unsharp filters or neural upscalers over segmented RGBA layers.
2. **Truly Round Eyeballs / Full Irises (`reconstruct_round_iris` or Native 4K Iris Peel):** Never accept flat-topped or flat-bottomed boxy irises (such as raw `see-through` `HR:irides`); reconstruct full smooth round/oval eyeballs so blinks, eye-widening, and gaze-down never clip.
3. **Mandatory 6-Hero-Part Dark-Checkerboard Audit (`>8%` Hair Blur Gate), 5-Finger Hand & Top-Knot Check, and Hair Tip Diff (`≥ 99.6%`):** NEVER skip inspecting every isolated part on a dark checkerboard (`layers/contact_sheet_audit.png` + `layers/front_hair_zoom_audit.png`) BEFORE rigging! Flag and surgically repair:
   - **Front Bangs / Side Locks / Back Hair:** Any blurry/translucent layer (`>8%` semi-transparent pixels, hard horizontal cuts, short side-lock roots, or floating lower scraps) → regenerate cleanly via **Nano Banana 3** on flat chroma + gated `phaseCorrelate` (`resp ≥ 0.15`, `<4%` AA fringe, `20×24` back-hair mesh, calm `45%` default `back_hair_parallax`).
   - **Brows, Eyelid Creases & Ears:** Move any double-eyelid crease mistakenly split onto `brow_l/r.png` back onto `eye_l/r_lash_upper.png`; mirror the spotless ear across `head_cx` if one ear root streaks.
   - **Top-of-Head Knots / Horns / Accessories & Back-Hair Crown:** Confirm Stage-2 head crops did NOT slice top knots, hairpins, or horns (restore cleanly from 4K source!) and confirm `back_hair_veil` crown tucks cleanly behind `bangs_center`.
   - **5-Finger Hand Anatomy Gate:** Zoom into BOTH hands on the standardized A-pose and `body.png` to confirm exact **5 clean fingers per hand** before rigging.
   - **Hair Tip Diff:** Always diff `union(segmented_hair)` against original hair (`hair_tip_diff_audit.png`) to **`≥ 99.6%` coverage**.
4. **Character-Specific Hair Overlap Order (`11-lock` OR Clean `simple_3tier`):** Never let `side_hair_l/r` steal overlapping front bangs (`bangs_over_side` keeps front bangs cleanly in front of extended-root `side_hair_l/r`); use cohesive `simple_3tier` (Red front bangs / Blue extended side locks / Purple unified back hair) when slicing bangs into 5 sub-locks risks seams.
5. **Collar / Interior Back-Neck Opening Surgery:** Always inspect `body.png` (`z=25`) vs `neck.png` (`z=20`) at 500%+ zoom and carve out any opaque interior back-collar wall along the front V-neckline ink line (backing up original to `peels/orig_collar_backup/`) so the neck rises cleanly *out* of the collar.
6. **DeepSeekMaid Golden Facial Ratios, 3×3 Warp Anchor Audit & WebGL2 Analytical SDF Mouth:** Lock facial landmarks to DeepSeekMaid golden ratios (`nose t_y = 0.282`, `landmarks["mouth_kit"] t_y = 0.614–0.623`, `Eye ΔY ≤ 1px`, `Nose/Mouth ΔX ≤ 2px`), verify 3/4 face warp & A/I/U/E/O vowels via 50%-opacity overlay audit against the anchor rig if anything feels off, and use the WebGL2 analytical SDF mouth (`engine/face_mouth_template.py`).
7. **Clean Closed `^ ^` Happy Eyes, Curated 12-Expression Set (`Wide-Eyed` Included) & Auto Test Hygiene:** Default to **12 expressions** (`Happy`, `Sad`, **`Wide-Eyed (瞪大眼)`** with `0.42×` shrunk irises & live iris-scale slider, `Half-Closed` + 7 built-in FX toggles + optional headwear/halo — NO `Angry` or `Pout`). Verify `happyEyeHide` hides **100%** of sclera, iris, highlight, and lower lash during `Happy (^ ^)` at Front & 3/4 Yaw, keep `Auto Test` free of `CheekPuff` / deep negative `ParamMouthForm < -0.10`, and purge stale `expressions/*.exp3.json` before export.
8. **Full-Body Feet Preservation & Palette-Adaptive 4K Templates:** For full-body source art, extend canvas height strictly downward (e.g. `3072×4992`, keeping `RES_SCALE = W / 864.0`) so feet/shoes show cleanly at `50%` zoom-out. Use `engine/default_templates.py` whenever extracted face parts are noisy or incomplete.

---

## 1. Mandatory 5-Pass Visual QA Matrix

Never approve a rig from a single neutral (`0°`) screenshot. Always render diagnostic contact sheets into `<Artifact Directory Path>/scratch/<slug>_qa/` (never inside `projects/<slug>/layers/`) and visually inspect every sheet with `read_file`:

1. **Pass 1 — Isolated Per-Part Dark-Checkerboard, Edge-Halo, Collar, Back-Hair & Stacked-Anchor Audit:**
   - Render and inspect `layers/contact_sheet_audit.png` (all isolated parts on dark checkerboard with semi-transparent `%` metric), `layers/front_hair_zoom_audit.png` (`bangs_center` + `side_hair_l/r`), `layers/recomposed_check.png`, `layers/landmarks_debug.png`, and `layers/hair_tip_diff_audit.png` (`≥ 99.6%` coverage).
   - **Front-Hair, Brow, Ear & Crown Gate:** Verify `bangs_center.png` has `<5%` semi-transparent pixels and zero floating lower scraps (if raw `see-through` bangs are blurry/`>8%`, surgically repair with Nano Banana 3!), `brow_l/r` carry zero double-eyelid creases, `ear_l/r` are clean/symmetrical, and `back_hair_veil` crown tucks cleanly behind `bangs_center`.
   - **Zero-Halo Check:** Zoom into `face_base` chin/jaw, `nose`, and `eye_l/r_lash_upper/lower` on dark checkerboard AND skin.
   - **Round Eyeball Check:** Verify smooth round/oval top & bottom curves with continuous dark limbal rings on `eye_l/r_iris`.
   - **Collar/Neck 500% Check:** Verify `neck.png` rises cleanly *out of* `body.png`'s front neckline with zero opaque back-collar wall covering the neck.
   - **Back-Hair Alpha Crispness:** Verify `back_hair_veil.png` has `<3%` semi-transparent edge pixels (zero 20% blurry alpha clouds or vertical split cracks).
   - **Overlay Reference Audit (when tuning face/eyes/mouth):** Stack neutral + 3/4 + A/I/U/E/O renders at 50% opacity over the anchor rig to verify silhouette & vowel parity.
2. **Pass 2 — Extreme Static Angles, Full-Body Zoom-Out & Auto Test:**
   - Capture zoomed head/neck frames across `Neutral`, `Yaw ±30°`, `Pitch ±25°`, `Roll ±24°`, corners `(+30°,+20°)` & `(-30°,-20°)`, `EyeOpen = 0 / 0.5 / 1.0 / 1.2`, `Gaze Down (-0.8)`, and **Headwear OFF** (if toggleable).
   - Verify round 3D skull & occiput (no flat side-view back hair, no conehead headband squish), balanced 3/4 eye ovals, calm collar-locked neck, and smooth downward head nod.
   - Capture **`50%` full-body zoom-out** (if full-body art) confirming legs & shoes are completely uncropped, and run **Auto Test** verifying zero pout/cheek-puff poses.
3. **Pass 3 — Fast-Motion Bangs & Hair Whip Stress Test (235% Zoom + Telemetry):**
   - Drive instant snaps (`-30° → +30° → -30°` Yaw whips, `(+30°,-24°) → (-30°,+24°)` double reversals, `-25° ↔ +25°` Pitch snaps, `#actShake`), capturing peak-velocity frames (`65–95ms` post-impulse).
   - Verify `pendulumSolver` `globX` / `bangs_x` stay softly bounded (`|val| ≤ 1.35`), settle cleanly to `0` at steady yaw, and sweep in smooth coherent arcs with zero bald temple flashes or broken-knee shear.
4. **Pass 4 — Vowels & Curated 12-Expression Macro Strip:**
   - Capture analytical SDF **`A / I / U / E / O`** shapes (compact anime sizing, crisp thin ink strokes, proper 3/4 tilt).
   - Capture **Macro `Happy (^ ^)` at Front & `Yaw -24°`** confirming **ZERO** sclera sliver, iris bleed, highlight dot, or lower-eyelash shadow under the curved arches!
   - Capture **`Sad`**, **`Wide-Eyed (瞪大眼)`** (shrunk `0.42×` irises & raised brows), **`Half-Closed`**, and the 7 built-in FX toggles (`Blush`, `Gloom`, `Dark Eyes`, `No Highlights`, `Blank Eyes`, `Lean Forward`, `Mini/Chibi`), confirming **exact 12 expressions** (NO `Angry`, NO `Pout`).
5. **Pass 5 — Studio UI, 1600% Macro Zoom (`Eye 850%`), Alignment Ruler, Part Editor & Procreate PSD Check:**
   - Capture full Studio at `860×820` (Antigravity side pane) and `1360×880` / `1440×900` (desktop), verifying auto Dark (dark models) vs Light (light models) `frontend-design` theme and default Light preview stage backdrop.
   - Click **`Ruler` (`#btnRuler`)** at `100%`, **`Face` (`340%`)**, and **`Eye` (`850%`) / `1600%`** macro zoom (plus **`Static`** dead-front freeze mode) to confirm live symmetry readout (`Eye ΔY ≤ 1.0px`, `Tilt ≤ 0.25°`, balanced `L/R` distance, `Nose/Mouth ΔX ≤ 2px`), graduated pixel rulers, and crisp 4K bangs/lashes.
   - Verify **`0` console/page/WebGL errors**, **non-empty initial Part Filmstrip** (all parts show immediately on load without typing in Find Part!), **eyeballs (`eye_l/r_iris`) selectable in Part Editor**, transparent RGBA Procreate/Cubism 5.3 `.psd` export (`8BIM` headers intact), and `Inspect & Paint` tools (`Paint`, `Erase`, `Smudge`, `Halftone`, `Liquify`, `Transform`, `Alpha Lock`, `Stab/Stream`).

---

## 2. Quick Defect Lookup → [references/defect_catalog.md](./references/defect_catalog.md)

Read the matching section in [references/defect_catalog.md](./references/defect_catalog.md) whenever you hit one of these symptoms:

| Symptom | Reference Section | Key Tool / Fix |
| :--- | :--- | :--- |
| Blurry layers, small atlas, clipped tall `see-through` hat | **Sec. A** | 4K pre-seg + native `1280` Stage-2 + `--max-dim 8192` |
| White outlines / pale halos on mouth, chin, nose, lashes | **Sec. B** | `engine/face_part_polisher.py` (`defringe_dark_outline_rgba`, `clean_face_base_chin_edge`) |
| Flat-topped / boxy irises clipping on blink or gaze down | **Sec. C** | `reconstruct_round_iris` / `generate_round_iris_template` |
| Chopped or missing pointed hair tips | **Sec. D** | `engine/hair_structure.py` (`recover_missing_hair_tips` ≥ 99.6%) |
| `side_hair` stealing bangs, sliced ponytails, crown slivers | **Sec. E** | `analyze_hair_structure` (`bangs_over_side`, `ponytail_twintails`) |
| Noisy/patchy extracted nose, highlights, sclera, or mouth | **Sec. F** | `engine/default_templates.py` (`--use-templates`) |
| Neck detaching from collar or peeking past jaw | **Sec. G** | Neck art extension + body-locked lower neck |
| Ears detaching or eyelash corners separating | **Sec. H** | Inner cheek `earAttachX` lock + unified sclera/lash curve |
| Front hair melon-lump, side crush, or split highlights | **Sec. I** | Shared 3D ellipsoid skull dome + root-locked crown |
| Weird fast-motion bangs (broken knee, bald slits, stuck overshoot) | **Sec. J** | Sealed feathered corridors + inertial `X` pendulum + cantilever arc |
| Iris clipping into open inner eye corner on extreme gaze | **Sec. K** | Proportional `gaze_range` + `tanh` gaze clamp |
| Oversized vowels (especially `I`) or neon/harsh blush | **Sec. L** | Compact `I` scale + premultiplied sakura-peach blush |
| Stacked side-pane UI, contrast bugs, painter ergonomics, iframe webcam | **Sec. M** | Side-by-side layout, brush `Stab/Stream`, `studio_server.py` |
| Flat 3/4 eyes/mouth, weak downward nod, conehead headband, flat occiput | **Sec. N** | Overlay reference audit, 3×3 warp, SDF mouth, 3D sphere rotation, Nano Banana 3 + `resp >= 0.15` |
| Blurry/translucent split back hair or too much back-hair parallax | **Sec. O** | Nano Banana 3 unified 4K `back_hair_veil.png` + `20×24` mesh + `45%` parallax slider |
| Neck hidden *behind* the clothes collar | **Sec. P** | Collar Opening Surgery on `body.png` along front neckline ink line (500% QA) |
| Eyeball/lower-lash leak on `Happy (^ ^)`, unwanted Pout/Angry, Auto Test pouting | **Sec. Q** | `happyEyeHide` fade + 11-expression default + purge stale `.exp3.json` + clean `Auto Test` |
| Feet cropped on full-body model at 50% zoom-out | **Sec. R** | Extend canvas downward (`3072×4992`, keeping `RES_SCALE = W / 864.0`) + C1 hem blend |
| Trap "looks front-facing" reference (tiny face, tilt, asymmetric pose) | **Sec. S** | Mandatory `deepseek_apose_anchor.jpg` Step-0 regeneration + flip-symmetry gate |
| Blurry front bangs, short side-lock roots, flat irises, sliced knots/horns | **Sec. T** | Standard 6-Hero-Part Nano Banana 3 Chroma Surgical Kit + gated `phaseCorrelate` |
| 4-finger / malformed AI hands or broken top-of-head knot/hairpin | **Sec. U** | Pre-rig 5-finger hand zoom gate + chroma-green hand/knot surgery & L↔R mirror |
| Lineart got worse/plastic after running sharpener or neural upscaler | **Sec. V** | Roll back from `peels/orig_*_backup/` — never run blind post-sharpeners on RGBA layers! |
| White rims on body/hair, Procreate black PSD, empty part list, missing eyeballs | **Sec. W** | `engine/defringe_layers.py`, `8BIM` RGBA PSD, alpha-aware Part Editor & initial filmstrip |

---

## 3. CLI & Rebuild Checklist (Avoid Stale Exports!)

```powershell
# 1. Purge stale removed expressions BEFORE re-exporting!
Remove-Item -Path "projects\<slug>\export\*_cubism_bundle\expressions\*.exp3.json" -ErrorAction SilentlyContinue

# 2. Auto-rig (character name is POSITIONAL — never pass --name!)
python engine/auto_rig.py projects/<slug> "<CharacterName>"

# 3. Rebuild BOTH workspace preview & user artifact at full 8192 atlas fidelity + exports + validation
python engine/build_preview.py projects/<slug> --max-dim 8192 --out projects/<slug>/rig/preview_studio.html
python engine/build_preview.py projects/<slug> --max-dim 8192 --out "<Artifact Directory Path>/<slug>_live2d_studio.html"
python engine/export_bundle.py projects/<slug>
python engine/validate_outputs.py projects/<slug> "<Artifact Directory Path>/<slug>_live2d_studio.html"

# 4. Syntax check whenever editing engine JS
node --check engine/cubism_pendulum.js
node --check engine/part_painter.js
node --check engine/camera_bridge.js
```
