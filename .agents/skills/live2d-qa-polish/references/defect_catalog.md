# Live2dMaker Defect Catalog (Problem → Root Cause → Proven Fix)

Deep-dive troubleshooting reference for [live2d-qa-polish](../SKILL.md). Consult the matching section whenever a visual, anatomy, physics, expression, or UI defect appears.

---

### A. Blurry Layers, Muddy Face Details, or Clipped `see-through` Headwear
- **Cause:** Segmenting at low resolution, downscaling `see-through` Stage-2 head crops prematurely, packing a small atlas, or letting Stage-2's head crop slice off tall hats/caps.
- **Fix:**
  - **4K Pre-Segmentation Standard:** Always upscale portraits to **4K (`3072×4096` upper-body, or `3072×4992` full-body, `--target-height 4096`)** before segmentation (`extract_layers.py` default), pack power-of-two RGBA atlases up to **`8192×4096`** in `auto_rig.py`, and build full-fidelity Studio previews with `build_preview.py --max-dim 8192` (`webp_q=96`).
  - **Hybrid `see-through` V3 (`engine/run_seethrough.py` + `engine/seethrough_to_layers.py`):** Feed 4K RGBA input so Stage 2 crops the head at high resolution, preserve **native `1280×1280` Stage-2 head layers** before downscaling, unclip tall headwear cleanly from the 4K source (`_unclip_headwear_4k` → `peels/extra_headwear_4k.png`), brighten cap-occluded crown hair for headwear-OFF mode, and pair with pixel-locked `peels/face_mouth_open.png` for A/I/U/E/O vowels.
  - **Nano Banana Path:** Extract eyes/lashes/brows/nose/mouth natively from the `1000×1000` zoomed `standardized/face_crop.png`.

### B. White Outlines / Pale Halos on Mouth, Face Chin/Jaw, Nose, or Eyelashes
- **Cause:** Semi-transparent anti-aliased edge pixels outside dark anime lineart carry pale skin or white background RGB (common on raw `see-through` `HR:face`/`HR:eyelash`/`HR:mouth` and chroma/skin unmixing), creating a bright milky rim on dark checkerboards and against darker collars/necks.
- **Fix (`engine/face_part_polisher.py`):**
  - Run `defringe_dark_outline_rgba(rgba, dark_ink_rgb=None, ...)` on `mouth_open`, `mouth_closed`, `eye_l/r_lash_upper`, `eye_l/r_lash_lower`, and `nose` to replace pale outer AA RGB (`0 < alpha < 0.92`) with each pixel's canonical dark interior ink color without shrinking the stroke.
  - Run `clean_face_base_chin_edge(face_rgba, chin_y, eye_y, s)` to pull dark warm-brown jaw lineart cleanly into the outer AA rim strictly along the bottom chin/jaw/cheek outline while leaving inner cheek blush 100% untouched.
  - Or run the full orchestrator `polish_seethrough_face_kit(layers_dict, landmarks, s)`. Always verify on **both** dark checkerboard AND composited skin.

### C. Flat-Topped / Flat-Bottomed Boxy Irises (Clipping on Blink, Widen, or Gaze Down)
- **Cause:** Raw `see-through` V3 `HR:irides` (or partially lidded peels) only output the visible eye-slit cutout — a flat-topped, flat-bottomed D-shape — instead of a complete round Live2D eyeball.
- **Fix (`engine/face_part_polisher.py` + `engine/default_templates.py`):**
  - Always run `reconstruct_round_iris(iris_rgba, center_xy, s)` to detect the true iris center and `rx`, construct a full smooth round/oval target (`ry ≈ 1.02..1.08 * rx`), preserve 100% of authentic interior artwork, smoothly complete both hidden upper and lower arcs with a continuous dark limbal outline, and defringe the outer edge.
  - If raw iris art is too occluded or noisy, use `generate_round_iris_template(...)` from `engine/default_templates.py` as clean palette-matched backing or full replacement.

### D. Missing / Chopped Pointed Hair Tips
- **Cause:** Blindly trusting segmentation masks, aggressive connected-component pruning (`largest_component` / `_keep_main_hair_component`), or hard bottom cutoffs chop fine tapering anime hair tips.
- **Fix (`engine/hair_structure.py`):**
  - Always run `recover_missing_hair_tips(layers_map, orig_hair_rgba, ...)` to diff `union(segmented_hair)` against the original hair silhouette, assign every missing tip (`orig_a > 0.22` & `union_a < 0.20`) cleanly to its nearest adjacent hair lock via distance-transform ownership (preserving crisp original RGB + alpha), write `layers/hair_tip_diff_audit.png`, and enforce **`≥ 99.6%` coverage**.

### E. Wrong Hair Overlap Order (`side_hair` Stealing Front Bangs, Sliced Ponytails, or Back-Hair Crown Slivers)
- **Cause:** Hard-coding `side_hair_l/r` at higher Z in front of `bangs_outer/inner` slices overlapping temple bangs onto `side_hair_l/r` (dragging ghost bangs when side hair swings), while applying curtain-hair splits breaks high ponytails/twintails and leaves upper `back_hair_veil` slivers peeking on headwear-OFF Yaw turns.
- **Fix (`engine/hair_structure.py` + `engine/auto_rig.py`):**
  - Run `analyze_hair_structure(...)` + `segment_hair_structured(...)` to match each character's real hair anatomy:
    - **`bangs_over_side`** (standard anime cheek locks under temple bangs): emit `z_overrides` placing **`side_hair_l/r` (Z=74, 75) BEHIND `bangs_outer_l/r` (Z=77, 78), `bangs_inner_l/r` (Z=79, 80), and `bangs_center` (Z=82)**, tucking `side_hair`'s hidden upper root cleanly behind the bangs (with front-bangs outline removed) so overlapping front bangs remain 100% intact on top.
    - **`braid_front_side`**: keep front-pinned side braids at front Z only when physically overlapping the temple.
    - **`ponytail_twintails` vs `curtain_back`**: keep high ponytails/twintails unbroken from tie root to curling tip on `back_hair_l/r`, and strictly erode `back_hair_veil` behind `hair_crown` so zero crown sliver peeks during headwear-OFF Yaw turns.
  - Ensure `engine/auto_rig.py` respects per-layer `z` values from `layers_manifest.json`.

### F. Noisy or Incomplete Extracted Face Parts (Use Palette-Adaptive 4K Default Templates)
- **Cause:** Neural decomposition or small face crops occasionally produce blurry grey-cloud noses, patchy mouth cavities, missing specular highlights, jagged sclera, or uneven jaw outlines.
- **Fix (`engine/default_templates.py`):**
  - Sample the character's exact colors via `sample_character_palette(...)` (`skin`, `blush`, `chin_outline`, `lash_ink`, `iris_dark/mid/light`, `pupil`, `sclera_shadow`, `lip_ink`, `mouth_cavity`, `tongue`, `teeth`) and generate clean, analytical-AA, straight-alpha edge-bled (zero-halo) 4K parts via `generate_sclera_template`, `generate_round_iris_template`, `generate_highlight_template`, `generate_mouth_open_template` / `generate_mouth_closed_template`, `generate_nose_template`, and `generate_face_base_template`.
  - Pass `--use-templates` to `engine/seethrough_to_layers.py` (or enable selective fallback for noisy nose/highlights/mouth parts).

### G. Neck Detaching, Clipping Collar, or Peeking Past Jawline
- **Cause:** Cutting the neck tightly at the rest chin/collar boundary, or applying large head-follow shifts to the lower neck.
- **Fix:**
  - **Art extension (`engine/extract_layers.py` / `engine/seethrough_to_layers.py`):** Extend neck pixels upward behind `face_base` (`+110px` base scale with continuous lineart) and downward behind the collar (`+80px` base scale).
  - **Calm grounded motion (`engine/preview_template.html`):** Lock the lower neck pixel-for-pixel to `applyBodyTransform` (`0%` collar drift), allow only subtle upper-neck follow (`~15% X`, `~14% Y`, `~11%` roll) ramping smoothly to `0%` above `neckCollarLockY`, and apply a hidden jaw-tuck horizontal narrow above `chinAnchorY` under extreme yaw/roll.
  - *(If the neck looks hidden behind the back of the collar rather than shifting off it, see **Section P** below!)*

### H. Ears Detaching & Eyelash Corners Separating on Blink/Yaw
- **Cause:** Independent parallax on ears/lashes vs `face_base`/sclera, or blunt unextended lash tips.
- **Fix:**
  - **Ears:** Scale strictly around the inner cheek attachment edge (`earAttachX`) and match `face_base`'s outer cheek contour (`cFx = ±0.94`) with gentle turn-toward expand / turn-away tuck.
  - **Eyelashes:** Extend outer wing tips (`+8px` base scale), inner corner hugs (`+8px` base scale), and fill underside arch notches; lock `eye_*_lash_upper/lower` to their parent sclera's exact horizontal curve, `eyeOpenEff`, `lidMeetingY`, and parallax.

### I. Top Front Hair Ballooning ("Melon Lump"), Side Crush, Double-Skull Rim, or Split Highlights
- **Cause:**
  1. Using `perspX = 1 - fx * hx * 0.14` across the wide hair dome produces `(x - cx) * (-fx * hx) ∝ -x² * hx` — pulling **both** outer hair rims in the same direction (ballooning one side outward while folding the other inward).
  2. Different vertical parallax between `hair_crown` and `back_hair_veil`'s top rim causes vertical accordion squash on look-up and a double skull outline on look-down.
  3. Starting per-lock bangs sway inside the upper crown splits the glossy angel-ring highlight and exposes static `hair_crown` ghosts.
- **Fix (`engine/preview_template.html`):**
  1. Drive `hair_crown`, all bangs locks, `bangs_shadow`, and upper `side_hair_l/r` with one shared **3D Ellipsoid Skull Dome** (`evalBangsHeadShift` using hemisphere depth `nz = sqrt(1 - r²)`), keeping outer rims aligned with `face_base` (`-0.08 * shift_x`) and front dome projecting smoothly ahead of the brows.
  2. Keep bangs locks root-locked (`bendW = 0`) above the temple-curved arch `evalBangsHingeY(x)` across the entire crown & glossy highlight band, and avoid outward `fanFlare` on `bangs_outer_l/r`. Use `softMin` on `side_hair_l/r` temple exit to prevent a C0 elbow kink.
  3. *(For back-hair occiput volume on side turns, follow **Section N & O** — never drag ear-level back hair forward with `evalBangsHeadShift`!)*

### J. Weird Bangs When Moving Fast (Broken-Knee Shear, Opposing Lock Splits, Bald Temple Flashes, Stuck Overshoot)
- **Cause:**
  1. **Bald corridors behind `side_hair_l/r`:** Cutting `bangs_outer` and `bangs_inner` short of the side-lock centerlines leaves ~45px skin gaps that flash when `side_hair_l/r` whips.
  2. **Wrong pendulum physics inputs & no fast-motion saturation:** Driving `bangs_x` from `ParamAngleX` as `type: "Angle"` fights `global_x` inertia and leaves bangs crooked at steady yaw; feeding `ParamAngleY` into `side_hair_l/r` creates huge L/R asymmetry; undamped fast flicks flip pendulum bobs past `90°` and pin `global_x` at `±2.4` for 500ms+.
  3. **Pure horizontal shear (`x += swayX * tipW`):** Skews flat bangs tips into rubber parallelograms with a sharp knee at the hinge, and sampling multiple pendulum vertices along a short bangs lock creates opposing mid-lock S-wiggles on 180° reversals.
- **Fix:**
  1. **Sealed feathered corridors (`engine/extract_layers.py` / `engine/hair_structure.py`):** Overlap `bangs_outer` and `bangs_inner` cleanly across `side_l_mid` / `side_r_mid` using `_clean_tuck_rgb` infill, tapering the corridor bottom softly (`-18 * scale` with `18–26 * scale` feather).
  2. **Symmetric inertial physics + soft saturation (`engine/cubism_pendulum.js`, `engine/auto_rig.py`):** Use `ParamAngleX: type="X"`, `ParamAngleY: weight=0`, `ParamAngleZ: type="Angle"` symmetrically across `bangs_x`, `side_hair_l/r`, `back_hair_l/r`, and `global_x`; enforce aerodynamic velocity drag, a `≤72°` anti-inversion cone, and smooth `1.35 * Math.tanh(raw / 1.35)` soft-saturation.
  3. **Progressive cantilever arc rotation (`engine/preview_template.html`):** Rotate each bangs lock smoothly around its own root pivot `(lockRootX, lockRootY)` with `tanh`-capped max angle (`±9.5°` / `±0.165 rad`) and one coherent per-lock `sampleT` phase, keeping `bangs_shadow` in rotational lockstep.

### K. Extreme Gaze Clipping Into Open Anime Eye Corners
- **Cause:** Large `gaze_range_x` plus jelly-eye physics bounce pushes the iris past `(sclera_w - iris_w) / 2` into the unlined inner corner of the sclera stencil mask.
- **Fix:** Set proportional defaults (`gaze_range_x = 6.5 * s_px`, `gaze_range_y = 5.2 * s_px` in `auto_rig.py`) and softly bound combined `gaze + eyePhys` via `maxGx * Math.tanh(rawGx / maxGx)` (`maxGx ≈ eyeSw * 0.28`) in `preview_template.html`.

### L. Oversized Mouth / Vowels (Especially `I`) & Harsh Blush (`脸红`)
- **Cause:** Over-wide `I` vowel multiplier (`1.38`), full-scale `open_scale_x/y = 1.0`, or non-premultiplied RGB in procedural WebGL2 blush/gloom textures (producing neon/muddy alpha fringes).
- **Fix:** Keep `mouth.open_scale_x = 0.82`, `mouth.open_scale_y = 0.84`, compact anime `I` (`openX: 0.94`, `openY: 0.34`), and always premultiply (`r*a, g*a, b*a, a`) soft sakura-peach Blush (`blush_intensity = 0.45`) and Gloom textures.

### M. Studio UI, Part Painting & Embedded Preview Pitfalls
- **Side-pane stacking (`<1024px`):** Never use Tailwind `lg:` 3-column stacking that pushes `#paintCanvas` off-screen in Antigravity's `~860px` pane. Keep Live Stage (`300–410px`) and `Inspect & Paint` side-by-side down to `680px` with a single-row horizontal Visual Part Filmstrip above `#paintCanvas` and the Active Part Palette docked directly to the bottom edge of `#paintCanvasWrap`.
- **Standalone dark/light contrast:** Always define `:root` dark fallback CSS vars + `@media (prefers-color-scheme: light)` overrides so standalone HTML previews stay readable outside Antigravity while still inheriting Antigravity's host theme vars.
- **Painter ergonomics:** Auto-switch `Eyedropper (I)` back to `Paint (B)` immediately after sampling, auto-enable `paired_lr` symmetry on paired parts (`eye_*`, `brow_*`, `ear_*`, `side_hair_*`, `bangs_inner/outer_*`, `back_hair_l/r`), include Procreate-style **`Stabilize` (35%) & `StreamLine` (30%)** stroke smoothing (`engine/part_painter.js`: weighted window + zoom-aware lazy-string tether + C1 quadratic Bezier fitting), and keep the live partner mirror preview compact.
- **Embedded webcam blocks:** Detect iframe `getUserMedia` blocks cleanly without killing Mouse Follow, and surface the one-click copyable `python engine/studio_server.py projects/<slug> --port 8765` launch card.

### N. 3/4 Head-Turn Eyes, Analytical SDF Mouth, Overlay Reference Audit, Downward Nod & Unified 3D Spherical Head
- **Flat front-facing eyes/mouth or drifted position at 3/4 Yaw (`±30°`):**
  - **Overlay Reference Audit:** Whenever proportions, mouth vertical placement, face silhouette, or A/I/U/E/O vowel shapes feel "off" compared to a pro VTuber rig, stack our live render at 50% opacity on top of the anchor reference across Front, `Yaw ±30°`, `Pitch ±25°`, and `A/I/U/E/O` to pinpoint exact pixel offsets immediately!
  - **Exact 3×3 Face Warp + WebGL2 Analytical SDF Mouth (`engine/face_mouth_template.py`, `engine/templates/standard_face_mouth_warp.json`):**
    - Uses a 555-vertex calibrated face mesh & 9-pose mouth deformer (`13×13` bilinear displacement grid across `Yaw {-30,0,+30} × Pitch {-30,0,+30}`, exact 9-pose mouth `dx, dy, sx, sy, rot_rad`: `sx = 0.735×` at `Yaw ±30°`, `sx = 0.60×` + `rot = ±17°` at 3/4 Look Down, `sy = 0.64×` at Look Down).
    - **CRITICAL JSON KEY & GOLDEN DEEPSEEKMAID FACIAL RATIOS:** Always save `generate_standard_mouth_kit`'s metadata under **`landmarks["mouth_kit"]`** (exact key read by `preview_template.html` — NEVER `mouth_layered`!), and enforce DeepSeekMaid's exact normalized facial anchor ratios (`eye_sep = 1.048 * half_w`, `dy = 0.00px`, `eye->chin = 0.924 * eye_sep`, **`nose t_y = 0.282`**, **`mouth t_y = 0.614–0.623`**) so a low nose landmark never drags the SDF mouth down onto the chin!
    - Render mouths using the **WebGL2 Analytical SDF Mouth** shader (palette-sampled lip ink, cavity gradient, teeth, tongue, optional fang) rather than blurry PNG crossfades so strokes stay razor-sharp across closed smile and all A/I/U/E/O vowels with exact 3/4 jawline tilt.
  - **Whole-Head Downward Nod (`headNodY`):** Apply dedicated whole-head downward nod (`nod_down_y = 19.0 * s_px`, `nod_up_y = 10.0 * s_px`, `shift_y = 25.0 * s_px`, `face_warp_y = 15.0 * s_px`) with smooth upper-neck compression (`+headNodY * 0.52 * upperW`) and ear pitch damping (`0.58`) so looking down visibly drops the entire head toward the collar.
  - **Natural Smile & Color Grading:** Keep `smile_arc_strength = 0.78`, `mouth.smile_curve = 0.72`, `EyeSmile` open-lid softening (`0.14`), and premultiplied-alpha-safe WebGL2 `uBrightness` / `uContrast` / `uSaturation` sliders.
- **Simplified 3-Tier Hair (`simple_3tier` Red/Blue/Purple) + Nano Banana 3 Surgical Part Repair:**
  - When a character has cohesive front bangs framing cheek side locks and lush wavy back hair (where slicing bangs into 5 sub-locks risks seams), use **3-tier hair**: (1) cohesive `bangs_center` (Z=80) IN FRONT OF (2) extended-root `side_hair_l/r` (Z=74/75) tucked underneath, over (3) unified solid `back_hair_veil` (Z=10).
  - Whenever `see-through` V3 produces blurry/clipped eyelashes, missing hair tips, or short side-lock roots, invoke `image-generator` (Nano Banana 3) on a cropped chroma reference (`#00E040` / `#1E6BFF`) to surgically repair just that part (`repaired_front_bangs`, `repaired_side_locks`, `repaired_lashes_brows`), and **always gate `phaseCorrelate` alignment strictly on `resp >= 0.15`** so low-confidence correlations never introduce spurious ~20px shifts.
- **Unified 3D Spherical Head, Balanced 3/4 Eyes & Volumetric Occiput:**
  - **Never pin ear-level back hair or `back_hair_veil`'s occiput to front-forehead `evalBangsHeadShift`:** Only apply `backCrownLock` to genuinely high-mounted ponytail tie knots (`bbox[1] < eye_y - 95 * RES_SCALE`) and a tiny top-apex seal on `back_hair_veil`.
  - **One coherent 3D sphere rotation (`x' = x cos θ + z sin θ`)** across front bangs (`z > 0`), coronal wraparound headbands (`z ≈ +0.34 R → -0.10 R`, `sx ≈ 0.945` — never apply flat hairpin `sx = 0.62..0.72` to wraparound headbands!), ears (`z ≈ -0.10 R`), and negative-Z back hair.
  - **Balanced 3/4 Eye Proportions:** Target `far sx ≈ 0.81, sy ≈ 0.925` and `near sx ≈ 1.00, sy ≈ 1.005` so both eyes remain harmonious anime ovals with a clean cheek margin at `Yaw ±30°` (never bloat near eye `> 1.03` or crush far eye to a skinny slit).

### O. Blurry / Translucent / Split Back Hair & Excessive Back-Hair Parallax
- **Cause:**
  1. Raw `see-through` V3 back-hair extraction often leaves **20–23% muddy semi-transparent alpha clouds** (`0.05 < a < 0.95`) and weak center fill behind the head/body, creating visible vertical cracks when split into `back_hair_veil/l/r` and blurry ghost edges at 3/4 yaw.
  2. Default `100%` back-hair parallax swings long voluminous back hair way too far horizontally during normal head turns.
- **Fix:**
  1. **Nano Banana 3 Unified Back-Hair Surgery:** Back up originals to `projects/<slug>/peels/orig_back_hair_backup/`, surgically regenerate ONE unbroken, solid, razor-sharp 4K `layers/back_hair_veil.png` on flat chroma green/blue (`<2%` crisp AA edge pixels, `0` chroma spill, `0` pale fringe, solid center curtain), and remove redundant split `back_hair_l/r` layers.
  2. **High-Density `20×24` Unified Mesh (`engine/auto_rig.py`):** Automatically assign `[20, 24]` grid density whenever `back_hair_veil` spans `> 50%` canvas width so spherical occiput turns and asymmetric left/right wavy curl physics flow seamlessly with zero split cracks.
  3. **Calm Default Parallax (`45%`) + Live Slider:** Default `hair_physics.back_hair_parallax = 0.45` in `engine/auto_rig.py` and `engine/preview_template.html`, exposed as a two-way synced live **`Back Hair` (`0%–150%`)** slider in **Color & Parallax Adjust** right under the Live Stage and in the **Jelly & Hair** tab.

### P. Neck Hidden *Behind* the Collar (Interior Back-Collar Wall Occlusion)
- **Cause:** Raw `see-through` or body peels keep the *interior back-collar lining* opaque on `body.png` (`z=25`). Because `neck.png` sits at `z=20` behind `body.png`, the back of the collar visually draws *in front of* the neck so the character looks stuck behind their own shirt!
- **Fix (Mandatory Collar Opening Surgery):**
  1. Back up the unedited `layers/body.png` to `projects/<slug>/peels/orig_collar_backup/`.
  2. Inspect the neckline at **500% zoom** and cleanly carve out (set alpha to `0` with smooth 1.5–2px AA feather) the interior back-collar opening strictly *above/inside* the front V-neckline ruffle/collar dark ink border — keeping the front collar lapels, bow, and ruffles 100% intact.
  3. Re-check `neck.png` (`z=20`) composited behind `body.png` (`z=25`) at 500% zoom AND across `Yaw ±30°`, `Pitch ±25°`, `Roll ±18°` so the neck rises naturally *out of* the collar opening with zero seam or back-collar artifact.

### Q. Happy (`^ ^`) Eyeball/Lower-Lash Bleed, Unnatural Pout/Angry & Auto Test Hygiene
- **Cause:**
  1. Scaling `eyeOpenEff` down to `0.06` during `Happy (^ ^)` leaves a thin sliver of white sclera, colored iris, highlight dot, and lower-eyelash shadow peeking beneath the curved `^ ^` upper lashes.
  2. Forced procedural `Angry` and `Pout` cheek-pouch distortions look awkward across diverse anime styles; removing them from `auto_rig.py` alone leaves stale `生气.exp3.json` / `鼓嘴.exp3.json` in existing export directories AND leaves hidden `Auto Test` steps (`Cute Pout & Tilt` setting `CheekPuff = 0.55`, or random `ParamMouthForm = rand(-0.65, 0.55)`) silently triggering pout!
- **Fix:**
  1. **Curated 12-Expression Default (`engine/auto_rig.py`, `engine/preview_template.html`):** Ship **4 universally flattering core emotions** (`Happy (开心)`, `Sad (难过)`, `Wide-Eyed (瞪大眼)`, `Half-Closed (半睁眼)`) + 7 built-in FX toggles + optional headwear/halo = **12 expressions** (NO `expr_angry`, NO `expr_pout`).
  2. **100% Hidden Eyeballs & Lower Lashes on `Happy (^ ^)`:** In `renderFrame`, compute `const happyEyeHide = smoothstep01(((EXPR_VAL.expr_happy || 0) - 0.14) / 0.48);` and multiply `op *= (1.0 - happyEyeHide)` across `eye_l/r_sclera`, `eye_l/r_iris`, `eye_l/r_highlight`, and `eye_l/r_lash_lower` so ONLY the crisp curved `^ ^` dark upper lashes render (verify at Macro Front & `Yaw -24°`!).
  3. **Auto Test & Export Hygiene:** Never set `CheekPuff > 0` or `ParamMouthForm < -0.10` inside `Auto Test` poses (use `"Curious Side Tilt"` + `rand(-0.10, 0.55)`). Always clear stale `export/<Name>_cubism_bundle/expressions/*.exp3.json` before re-running `export_bundle.py` whenever expressions are removed.

### R. Cropped Feet on Full-Body Models When Zoomed Out
- **Cause:** Cropping full-body illustrations down to a fixed `3072×4096` waist-up canvas chops off the lower stockings and shoes when the user zooms out to `50%` in the Studio.
- **Fix:**
  1. When source art is full-body, extend `layers_manifest.json` `canvas_size` **strictly downward** (e.g., `3072×4096` → `3072×4992`).
  2. Because top-left coordinates `(0, 0)` and canvas width `W = 3072` (`RES_SCALE = W / 864.0 = 3.556`) stay **100% unchanged**, every upper-body layer, landmark, eye socket, pivot, and physics offset stays pixel-locked with zero re-rigging!
  3. Seamlessly splice the lower legs/shoes from the full-body source onto `layers/body.png` using a **150px C1 cosine blend** strictly underneath the skirt/lace hem (eliminating horizontal shading seams) and clean chroma/white background removal, then verify at `50%` zoom-out that the entire character from ahoge/headband down to Mary Jane shoes fits cleanly inside the stage while still packing into an `8192×4096` atlas.

---

### S. "Trap Front-Facing" Reference Art (Tiny 8-Head Face, Subtle Tilt, Slit Eyes, Asymmetry)
- **Cause:** Many user illustrations *appear* front-facing at a glance (e.g., original ChatGPT Persona reference), tempting the pipeline to run `see-through` or layer peeling directly on the raw image. In reality, 8-head fashion proportions shrink the head to half the pixel area, narrow slit eyes give tiny blurry irises (`sclera_half_h < 22px`), and subtle 2°–4° head/shoulder tilt breaks Live2D bilateral symmetry.
- **Fix (Mandatory Step 0 Quantitative Gate):**
  1. **NEVER skip `engine/templates/deepseek_apose_anchor.jpg` Step 0 regeneration**, even if the uploaded art looks front-facing! Pass `deepseek_apose_anchor.jpg` as **Image 1** (VTuber proportion, head/eye size, 0.0° level eyes, 100% symmetrical A-pose) and the character art as **Image 2** (identity, hair, outfit, accessories, palette).
  2. Verify quantitative parity BEFORE upscaling to 4K or extracting layers: `~5.2–5.8` heads tall, `head half_w ≈ 7.0–7.8% W`, `eye_sep ≈ 7.4–8.2% W`, `sclera_half_h ≥ 35px` at 4K, `eye_tilt ≤ 0.5°`, and symmetrical shoulders/arms/heels via a horizontal-flip check.
  3. Lock facial landmarks to DeepSeekMaid's golden ratios (`nose t_y = 0.282`, `landmarks["mouth_kit"] t_y = 0.614–0.623`) and verify `Eye ΔY ≤ 1.0px` / `Nose & Mouth ΔX ≤ 2.0px` with the Studio **Alignment Ruler (`#btnRuler`)**.

### T. Standard 6-Hero-Part Surgical Repair Kit (Hair, Eyes, Mouth & Head Accessories)
- **Cause:** Raw neural decomposition (`see-through` V3) reliably drops quality on the same 6 visually critical hero regions (front bangs blur `>8%` semi-transparent, short side-lock roots exposing temple gaps, hazy translucent back hair, boxy flat-topped irises, eyelid creases split onto `brow_l/r`, and Stage-2 cropping slicing top hairpins/knots/horns).
- **Fix (Proactive Standard Surgery Before Rigging):**
  - Always inspect every isolated part on a dark checkerboard (`layers/contact_sheet_audit.png` + `layers/front_hair_zoom_audit.png`), back up originals to `projects/<slug>/peels/orig_*_backup/`, and run targeted Nano Banana 3 Chroma-Green (`#00E040`) / Blue (`#1E6BFF`) surgical repairs (+ `phaseCorrelate` strictly gated on `resp ≥ 0.15`) on all failing hero parts:
    1. **Front Bangs (`bangs_center.png`):** `<5%` semi-transparent pixels, crisp pointed tips, zero floating lower scraps.
    2. **Extended-Root Side Locks (`side_hair_l/r.png`):** Upper roots extended behind `bangs_center` so fast turns never reveal bald slots.
    3. **Unified Solid Back Hair (`back_hair_veil.png`):** `<2%` AA fringe, unbroken solid center curtain, crown dome centered behind `bangs_center`.
    4. **360° Full-Round Crystal Irises (`eye_l/r_iris.png`):** Full smooth circular/oval eyeballs with dark limbal ring (`~95–110px` @ 4K), specular highlights kept separate.
    5. **Lashes, Creases, Brows & Ears:** Composite any double-eyelid crease mistakenly placed on `brow_l/r` cleanly onto `eye_l/r_lash_upper`; mirror the spotless ear across `head_cx` if one root streaks.
    6. **Top-of-Head Knots / Horns / Hairpins:** Audit top edges against the 4K master and surgically restore any sliced knot/horn silhouette unbroken!

### U. 4-Finger / Malformed AI Hands & Sliced Top-of-Head Knots
- **Cause:** AI A-pose standardization occasionally generates 4 or 6 fingers on open hands, and `see-through` Stage-2 head crops frequently clip tall hairpins, knots, or horns above the crown — both easily missed if QA focuses only on the face.
- **Fix:**
  1. **Step 0 & Pass 1 5-Finger Hand Gate:** Always zoom into BOTH hands on the standardized A-pose (before 4K segmentation) AND on `layers/body.png` to confirm exact **5 clean anatomical fingers per hand**.
  2. If a hand has 4/6 fingers, crop a generous Chroma-Green reference (`peels/hand_left_ref_green.png`), surgically regenerate a clean 5-finger hand (`peels/ds_5finger_hand.jpg`), blend cleanly along the wrist/cuff, and mirror symmetrically onto the opposite hand when posed identically.
  3. Inspect the top apex of all headwear/knots/horns at 340%+ zoom against the 4K source; splice or surgically regenerate any broken top knot before `auto_rig.py`.

### V. Destructive Post-Process Lineart Sharpening & Blind Neural Upscaling (Rollback Lesson!)
- **Cause:** When specific extracted parts (such as Stage-1 `see-through` hair or small hands) look slightly soft, running an automated unsharp/lineart sharpener or blind `RealESRGAN_x4plus_anime_6B` over segmented RGBA layers thickens/plasticizes already-clean anime ink lines, introduces blotchy double-edges, and amplifies alpha halos.
- **Fix:**
  - **NEVER apply blind unsharp filters or neural upscalers across segmented RGBA layers!**
  - Always back up pre-edit layers to `projects/<slug>/peels/orig_*_backup/` so any experiment can be rolled back losslessly.
  - Fix blurry parts strictly at the source: **(1)** upscale the standardized A-pose to 4K *before* segmentation, and **(2)** surgically re-peel ONLY the blurry parts via Nano Banana 3 on flat chroma!

### W. Full-Model White Outlines, Procreate Black PSD Background, Part Editor Eyeballs & Empty Initial Filmstrip
- **Cause:**
  1. Defringing only face layers leaves bright white/pale outlines on `body`, `back_hair_veil`, `bangs_center`, `side_hair_l/r`, `ear_l/r`, `neck`, and `accessories` against dark/OBS backdrops; bilinear atlas sampling bleeds `RGB=(255,255,255), A=0` padding into borders, and default WebP discards transparent RGB.
  2. Non-straight alpha or missing Photoshop `8BIM` Image Resources (`0x03ED` ResolutionInfo + `0x0421` VersionInfo) + `lyid` blocks cause black backgrounds in iPad Procreate and silent import failure (`@ 0x00000026`) in Live2D Cubism 5.3.
  3. Bounding-box hit-testing hid small `eye_l/r_iris` layers underneath larger `face_base`/`bangs` bboxes in the Part Editor, and an uninitialized search filter left the Inspect & Paint part filmstrip empty until the user typed in `Find part`.
- **Fix:**
  1. Run **`python engine/defringe_layers.py projects/<slug>`** (directional inward-ink cleaner + chroma despill, backed up to `peels/pre_defringe_backup/`) across **ALL** outlined layers, keep 6–8px nearest-opaque RGB edge-bleed in `auto_rig.py`, and encode WebP atlases with **`exact=True`** in `build_preview.py`.
  2. Keep straight-alpha RGBA + standard `8BIM` `0x03ED`/`0x0421` + `lyid` blocks in both `engine/export_bundle.py` and `engine/studio_exporter.js`.
  3. Verify in Pass 5 Studio QA: **non-empty initial part filmstrip** on load, **alpha-aware Part Editor selection including `eye_l/r_iris`**, **1600% (`Eye 850%`) macro zoom**, **`Static` freeze mode**, and **auto Dark/Light model theme** (`frontend-design`, Light stage default).
