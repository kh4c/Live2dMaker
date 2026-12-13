---
name: live2d-tune
description: >-
  Adjust individual Live2D rig parts, offsets, scale, pivots, Z-order, parallax,
  5-channel jelly-eye physics, bouncy mouth physics, 4-segment
  hair sway, halo float, procedural expression toggles, or apply a JSON tuning
  patch copied from the Visual Part Editor.
---

# Live2D Part, Physics & Expression Tuning Skill

Use this skill whenever the user asks in chat to tune how their Live2D model looks or moves, or pastes a Tuning Patch JSON from the built-in Visual Part Editor.

## 1. Rig & Physics Tuning Commands (`engine/tune_rig.py`)
- **5-Channel Jelly Eyes (`眼眶 / 睫毛 / 瞳孔 / 高光+待机 / 瞳缩放`):**
  ```powershell
  python engine/tune_rig.py projects/<slug> `
    --set jelly_eyes.jelly_strength=1.4 `
    --set jelly_eyes.socket_bounce=1.25 `
    --set jelly_eyes.lash_flutter=1.35 `
    --set jelly_eyes.highlight_bounce=2.4 `
    --set jelly_eyes.highlight_idle_amp=2.1 `
    --set jelly_eyes.pupil_blink_gain=0.12
  ```
- **Bouncy Secondary Mouth Physics (`嘴高 / 嘴宽`) & VBridger Shaping:**
  ```powershell
  python engine/tune_rig.py projects/<slug> `
    --set mouth.height_bounce=0.30 `
    --set mouth.width_bounce=0.24 `
    --set mouth.cheek_puff_px=12.0
  ```
- **Multi-Axis 4-Segment Hair Physics & Bangs Shadow (`侧发 / 后发x / 前发y / 头发阴影`):**
  ```powershell
  python engine/tune_rig.py projects/<slug> `
    --set hair_physics.side_hair_sway=62 `
    --set hair_physics.back_hair_sway=76 `
    --set hair_physics.bangs_pitch_bounce=16 `
    --set hair_physics.wind_strength=0.50 `
    --set visuals.bangs_shadow_opacity=0.90
  ```
- **Floating Halo (`头顶光环`) Physics:**
  ```powershell
  python engine/tune_rig.py projects/<slug> --set halo.float_amp=10.0 --set halo.float_period=3.4 --set halo.glow_pulse=0.22
  ```
- **Per-Part Offsets, Scale, Pivot, Z-Order, Parallax, Visibility:**
  ```powershell
  python engine/tune_rig.py projects/<slug> --part eye_l_iris --offset 2,-1 --scale 1.04,1.04
  python engine/tune_rig.py projects/<slug> --part brow_l --z 82
  ```
- **Default Expression Toggle State:**
  ```powershell
  python engine/tune_rig.py projects/<slug> --expr expr_blush=true --expr expr_halo=true
  ```

## 2. Applying a Patch from the Built-In Visual Part Editor
Save the pasted JSON to `projects/<slug>/rig/user_patch.json` and run:
```powershell
python engine/tune_rig.py projects/<slug> --apply-patch projects/<slug>/rig/user_patch.json
```

## 3. Refresh & Validate Preview After Tuning
```powershell
python engine/build_preview.py projects/<slug> --out "<Artifact Directory Path>/<slug>_live2d_studio.html"
python engine/validate_outputs.py projects/<slug> "<Artifact Directory Path>/<slug>_live2d_studio.html"
```
