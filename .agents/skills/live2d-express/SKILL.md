---
name: live2d-express
description: >-
  Generate on-demand Live2D expression overlays or props (e.g., star eyes 星星眼,
  heart eyes 爱心眼, tears 哭哭, sparkle effects, microphone 麦克风, handheld game
  console 游戏机, animal ears 兽耳) with Nano Banana and wire them into the rig
  as live studio toggles and exported Cubism .exp3.json expression files.
---

# Live2D Express — On-Demand Expression Overlays & Props

Use this skill whenever the user wants to add a custom visual expression overlay or character prop toggle to an existing Live2dMaker project.

## Built-In vs. Custom On-Demand Expressions
- **Already Built-In (no image generation needed):** `Blush (脸红)`, `Gloom (脸黑)`, `Dark Eyes (黑眼)`, `No Highlights (高光消失)`, `Blank Eyes (白眼)`, `Lean Forward (前倾)`, `Mini/Chibi (变小)`, and `Halo (头顶光环)` (if `halo.png` exists).
- **On-Demand Overlays & Props (generated with this skill):**
  - Eye overlays (`--z 53 --group Eyes --hide-highlights`): Star Eyes (`星星眼.exp3.json`), Heart Eyes (`爱心眼.exp3.json`), Swirl/Dizzy Eyes (`眩晕.exp3.json`), Tears (`哭哭.exp3.json`, `--z 58`).
  - Head accessories (`--z 84 --group Accessories --head-follow 1.0`): Animal Ears (`兽耳.exp3.json`), Hairpins (`发夹.exp3.json`), Glasses, Floating ZZZ icon (`ZZZ.exp3.json`).
  - Upper-body / handheld props (`--z 88 --group Accessories --head-follow 0.0`): Handheld Game Console (`游戏机.exp3.json`), Microphone (`麦克风.exp3.json`), Plushie / Sword / Coffee Cup.

## Step-by-Step Workflow

### Step 1 — Generate Pixel-Locked Overlay on Chroma Background
Check `projects/<slug>/layers/layers_manifest.json` for `"key_mode"` (`green` `#00E040` or `blue` `#1E6BFF`).
Invoke `image-generator` referencing `projects/<slug>/standardized/master_upper.png`:
- **CRITICAL PIXEL-LOCK:** Keep the exact same dimensions, framing, and scale as `master_upper.png`, remove the character completely, and draw ONLY the requested overlay/prop placed at its exact aligned position on the flat solid chroma background (`#00E040` or `#1E6BFF`) in the exact same anime linework & cel-shading style!
- Copy the returned `.jpg` from `<Artifact Directory Path>` to `projects/<slug>/peels/extra_<id>.png` and visually inspect via `read_file`.

### Step 2 — Attach Overlay & Register `.exp3.json` Toggle
Run `engine/add_expression.py` (this chroma-keys, crops, appends to `layers/extras_manifest.json`, repacks `rig/texture_00.png`, and updates `rig/rig_config.json`):
```powershell
# Example 1: Star Eyes overlay (suppresses normal highlights when toggled on!)
python engine/add_expression.py projects/<slug> `
  --image projects/<slug>/peels/extra_star_eyes.png `
  --id star_eyes --label "Star Eyes (星星眼)" --exp3 "星星眼.exp3.json" `
  --z 53 --group Eyes --head-follow 1.0 --parallax 0.98,0.82 --hide-highlights --no-align

# Example 2: Handheld Game Console prop (attached to body!)
python engine/add_expression.py projects/<slug> `
  --image projects/<slug>/peels/extra_console.png `
  --id console --label "Game Console (游戏机)" --exp3 "游戏机.exp3.json" `
  --z 88 --group Accessories --head-follow 0.0 --parallax 0.0,0.0 --no-align
```
*(Pass `--no-align` when the character was removed from the chroma canvas so ECC doesn't try to match an empty background against `master_upper.png`.)*

### Step 3 — Rebuild Preview & Re-Export `.exp3.json`
```powershell
python engine/build_preview.py projects/<slug> --out "<Artifact Directory Path>/<slug>_live2d_studio.html"
python engine/export_bundle.py projects/<slug>
python engine/validate_outputs.py projects/<slug> "<Artifact Directory Path>/<slug>_live2d_studio.html"
```
Confirm the new toggle button appears in the studio's **Expressions & Accessories** bar and its `.exp3.json` is written under `export/<Name>_cubism_bundle/expressions/`.
