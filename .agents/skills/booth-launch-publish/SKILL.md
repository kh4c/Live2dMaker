---
name: booth-launch-publish
description: >-
  End-to-end commercial launch workflow for Live2dMaker VTuber models on BOOTH.pm,
  YouTube Studio, and X (Twitter): 2-tier single-post packaging (Free 4K PSD + Paid
  Full Pack), stylized anime halftone 1:1 BOOTH gallery and 16:9 YouTube A/B thumbnails,
  bilingual JP+EN BOOTH/social copy, and human-confirmed multi-platform publishing.
  Use when preparing BOOTH preview images, writing BOOTH/YouTube/X posts, packaging
  Free vs Paid tiers, or publishing a completed model online.
---

# BOOTH.pm, YouTube & X Commercial Launch Skill

This skill packages any finished **Live2dMaker** 4K model into a 2-tier **BOOTH.pm** product (Free 4K PSD + Paid Ready-to-Stream Full Pack), builds a character-harmonized stylized anime halftone gallery + YouTube A/B thumbnails, and guides human-confirmed live publishing across **YouTube -> BOOTH -> X**.

---

## 1. Mandatory Companion Skills & Zero-Emoji Gate

Always pair this skill with both visual-craft skills — never blindly copy another character's palette or design:
1. **Load `.agents/skills/frontend-design/SKILL.md` BEFORE generating gallery slides, banners, or thumbnails.**
   - Extract the halftone palette strictly from the target character's own signature colors (hair, eyes, outfit ink, lace/paper contrast, and metallic/accent color).
   - Remove any clashing accent hue (for example, do not put yellow stars/badges on a sapphire-blue/aqua/white character).
   - Keep headlines restrained, crisp, and legible at small BOOTH grid thumbnail sizes.
2. **Load `.agents/skills/motion-graphics-video/SKILL.md` for the 1080p60 showcase video.**
   - Pass character-specific palette and title overrides to `engine/render_showcase_video.py`.
   - Keep Scene 5 (Inspect & Paint) in **Light Atelier mode** (`applyCharacterTheme("light", false)`).
   - Encode an X-ready `< 48 MiB` `1080p60` MP4 derivative for direct X video upload (see Section 5).
3. **Strict Zero-Emoji Policy (Mandatory Across All Deliverables):**
   - Never include Unicode emojis or pictographs (`[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0E\uFE0F\u200D\u2B50\u2B55\u231A-\u23FA]`) in `.exe`, `.html`, `studio_i18n.js`, PDF, README, gallery images, showcase video, BOOTH description, or X posts.
   - Use crisp inline SVG geometric accents (4-point sparkles, diamonds, diagonal slashes) and plain typographic marks (`○`, `×`, `■`, `※`, `·`).
4. **Third-Party Brand Logo & Trademark Safety Gate:**
   - Before placing third-party brand logos or trademarked names (e.g., OpenAI/ChatGPT blossom, DeepSeek whale) onto paid BOOTH listings, thumbnails, or promos, explicitly flag trademark/takedown risk to the user.
   - Default to original character-matched geometric crests (e.g., `--crest-style celestial_knot`) for commercial BOOTH assets, and only render third-party vector icons (`--crest-style openai`, `--logo-preset deepseek`) when explicitly requested by the user — keeping `"BOOTH"` commercial CTA text off 9:16 vertical social Reels.

---

## 2. Two-Tier Single-Post BOOTH Packaging

Sell both tiers as **2 variations on the SAME BOOTH listing** so free PSD downloaders build traffic and wishlists for the paid pack:

1. **Variation 1 — Free 4K Layered PSD (`0 JPY`):**
   - Archive: `<Name>_Free_PSD_Layers.zip` (top-level files only, no nested subfolder, no `desktop.ini`).
   - Contents:
     - `<Name>_live2d_layers.psd` (4K RGBA grouped PSD verified in Cubism / Procreate / CSP / Photoshop)
     - `README_FREE_PSD_EN_JA_ZH_KO.txt` (4-language layer list, personal self-rigging OK, no redistribution, honest note that Paid Pack adds the ready-to-stream `.exe` + offline `.html`)
2. **Variation 2 — Paid Full Ready-to-Stream Pack (e.g. `500 - 1,000 JPY` honest no-`.moc3` impulse tier):**
   - Archive: `<Name>_BOOTH_Release.zip` (exact **5 top-level files**, zero `.bat`/`.ps1`/`.command` scripts, zero `desktop.ini`, zero nested folders):
     1. `<Name>.exe` (Zero-Admin `.NET 9` single-file Windows app, `0 NativeBinary`, `Medium Mandatory Level`, 1-Drag True-Alpha OBS + 0px Transparent `Stay Under` popup)
     2. `<Name>_Studio.html` (100% offline 4K WebGL2 Studio, static Tailwind CSS, Light Mode 4K Paint + `Save Updated .HTML`)
     3. `<Name>_live2d_layers.psd` (same 4K layered PSD)
     4. `<Name>_User_Guide_EN_JA_ZH_KO.pdf` (6-page 4-language illustrated guide)
     5. `README_EN_JA_ZH_KO.txt` (4-language quick start + terms)
   - **BOOTH File Checkbox Rule:** On Variation 1 check ONLY the Free PSD ZIP. On Variation 2 check ONLY the Paid Full ZIP (leave Free PSD ZIP unchecked on Variation 2 because the Paid ZIP already bundles the PSD).
   - **Honest No-`.moc3` Disclosure:** State clearly across BOOTH description, Slide 2, PDF Page 1, README, and showcase video that Live2D Cubism `.moc3` / `.cmo3` files are **NOT** included.

---

## 3. Stylized Anime Halftone Gallery & Thumbnail System

Create **7 uniform `1600 x 1600` (1:1) BOOTH gallery slides**, **1 wide `1920 x 480` shop banner**, and **2 `1280 x 720` YouTube A/B thumbnails**:

| File | Purpose & Required Composition |
| :--- | :--- |
| `00_model_name_banner_1920x480.png` | Wide shop / header banner with white Japanese model title (no `!`), full body left + close-up right. |
| `01_thumbnail_cover.png` | **BOOTH Primary Cover (1:1):** Left = full-height **Static Front** full body (feet & tail 100% unclipped); Right = big lowered **Static Front** close-up upper body; top-right **Japanese-only crisp white title banner** (NO `!`, NO `4K`/spec clutter, NO hardcoded price); luminous softer-contrast / higher-brightness / higher-saturation lift; compact bottom `無料版 / 完全版` bar. |
| `02_tier_comparison_whats_included.png` | Side-by-side Option 1 Free PSD vs Option 2 Paid Full Pack + bold honest no-`.moc3` banner. |
| `03_expressions_12_showcase.png` | Clean 4x3 portrait grid of all 12 expressions (`Ctrl+1..=`), zero debug HUDs. |
| `04_head_angles_and_physics.png` | Top = Left/Front/Right 3/4 head turns; Bottom = macro `A·I·U·E·O` SDF lip-sync bubbles + physics pills. |
| `05_streaming_obs_and_paint.png` | Top = 2x HiDPI Desktop `.exe` Remote Deck; Bottom = Light Atelier 4K Paint UI + 4-language pills. |
| `06_free_psd_layers_and_terms.png` | Top = 8 `bbox`-accurate isolated 4K PSD layer polaroids on checkerboard; Bottom = `○ OK` / `× NG` usage terms. |
| `07_light_mode_editor_showcase.png` | Full-width **Light Mode** Inspect & Paint Studio + Light Mode Jelly & Hair Physics tuner + 3 feature cards. |
| `08_youtube_thumbnail_1280x720.png` | YouTube A/B Variant A: Clean 16:9 halftone cover with Japanese title, NO hardcoded price, zero shoe overlap. |
| `09_youtube_ab_wide_eyed_1280x720.png` | YouTube A/B Variant B: Exact raw highlight frame extracted from the showcase MP4 (`ffmpeg -ss <sec> -i <mp4> -vf scale=1280:720 -frames:v 1`). |

### Reusable Parameterized Scripts
Run the promoted scripts under `.agents/skills/booth-launch-publish/scripts/` for any character (customizing `--palette-json` per `frontend-design`):

```powershell
# 1. Capture transparent Static Front renders, 12 expressions, angles, vowels, Light Mode UI, and bbox-accurate PSD tiles
python .agents/skills/booth-launch-publish/scripts/capture_booth_assets.py `
  --project projects/<slug> `
  --studio "projects/<slug>/export/<Name>_BOOTH_Release/<Name>_Studio.html" `
  --out "<scratch>/booth_assets"

# 2. Render 00_banner + 01..07 BOOTH 1:1 gallery + 08 YouTube 16:9 thumbnail (zero-emoji asserted)
python .agents/skills/booth-launch-publish/scripts/render_booth_gallery.py `
  --assets "<scratch>/booth_assets" `
  --out "projects/<slug>/export/<Name>_BOOTH_Listing/images" `
  --name "<Name>" `
  --jp-title "<JapaneseDisplayName>" `
  --jp-sub "<JapaneseSubTitle>  Live2Dモデル" `
  --palette-json "<scratch>/character_palette.json"

# 3. Extract YouTube A/B Variant B from the showcase video's best expressive moment (e.g. wide-eyed pop)
ffmpeg -y -ss 11.28 -i "projects/<slug>/export/<Name>_BOOTH_Showcase/<Name>_Showcase_1080p60.mp4" `
  -vf "scale=1280:720" -frames:v 1 -update 1 `
  "projects/<slug>/export/<Name>_BOOTH_Listing/images/09_youtube_ab_highlight_1280x720.png"
```

### Hard-Won Capture & Layout Guardrails (Never Repeat!)
1. **Always pass 2 arguments to `stepPhysics(1.0 / 60.0, t)`:** Calling `stepPhysics(1/60)` without `timeSec` turns hair mesh vertices `NaN` and produces bald character renders.
2. **Composite isolated PSD tiles using `rig_config.json` `bbox`:** `layers/*.png` are cropped per-part images, not full `3072 x 4992` canvases. Paste each layer onto a `canvas_size` RGBA buffer at its exact `bbox` `(x0, y0)` before cropping for Slide 6.
3. **Click the DOM button for Light Mode Physics tab:** `openTab("jelly")` is not a valid tab ID — locate and click the workspace tab button matching `/Jelly\s*&\s*Hair/i`.
4. **Prevent Slide 6 grid row overflow:** Always put `min-height: 0` on flex/grid containers and `grid-template-rows: repeat(2, minmax(0, 1fr))` on the 4x2 PSD polaroid grid.
5. **Baked `tuning.visuals` & Multi-Character Fidelity:** When `rig_config.json` already bakes the user's `Color & Depth` (`brightness`, `contrast`, `saturation`), pass `--no-char-filter` to `render_booth_gallery.py` so CSS color grading is never stacked twice. Preserve all `ex.default === true` accessories (`expr_horns`, `expr_hairpin`, `expr_headband`), center `11_chibi`, and leave generous horizontal framing for wide wings/tails.
6. **Mandatory Visual QA:** Inspect every rendered image (`00` through `09`) with `read_file` before uploading to BOOTH or YouTube.

---

## 4. BOOTH.pm Form Limits & Bilingual Listing Rules

| Field | Hard BOOTH Limit | Standard Practice |
| :--- | :--- | :--- |
| Item Name (`商品名`) | **32 chars max** | Lead with `【無料PSD付】` + Japanese model name (e.g. `【無料PSD付】深海クジラメイド Live2Dモデル` = 29 chars). |
| Variation Name (`バリエーション名`) | **50 chars max** | Clearly distinguish `【無料版】4Kパーツ分け済みPSDデータ単体...` vs `【完全版】配信用Live2Dモデルフルセット...`. |
| Main Description (`商品説明`) | **6,000 chars max** | Exceeding 6,000 chars triggers HTTP 422 on Save Draft. Put the complete Japanese description (`~4,000 - 4,800` chars) in Main Description and move the English description into BOOTH **`+ Section` (`+ 段落`)** blocks! |
| Embedded Widget (`埋め込みコンテンツ`) | `<iframe>` HTML | Bare `youtu.be` / `youtube.com/watch` URLs get stripped by BOOTH! Always insert standard embed HTML: `<iframe width="560" height="315" src="https://www.youtube.com/embed/<VIDEO_ID>" title="<ModelName> Showcase" frameborder="0" allowfullscreen></iframe>`. |
| Proxy Purchase Services (`転送コム等`) | Required radio | Always explicitly select `Accepted` or `Refused` (per user preference) before publishing. |

---

## 5. Multi-Platform Launch Sequence (`YouTube -> BOOTH -> X`)

Always publish in this exact dependency order so every cross-link and embed works live immediately:

### Step 1: YouTube Studio (`Public` First — So BOOTH Embed Plays)
- Browser subagent note: `studio.youtube.com` blocks automated `setInputFiles` and the browser sandbox caps single uploads at `50 MiB`. Open the exact YouTube upload / `A/B 測試` dialog and hand off exact local file paths to the user.
- Keep the video title clean and searchable (e.g., `【無料PSDあり】<JapaneseName> Live2Dモデル「<Name>」紹介動画`).
- Run YouTube's built-in **Thumbnail A/B Test** comparing `08` (clean 16:9 halftone cover, no price) against `09` (exact raw expressive frame from the showcase video).
- Save as Unlisted/Private first, verify title + description + BOOTH placeholder + thumbnails, and ask explicit user confirmation before publishing **Public**.

### Step 2: BOOTH.pm (`Public` Second — So X Link Is Live)
- Upload `01..07` gallery images in order (`01_thumbnail_cover.png` first).
- Fill Title (`<= 32` chars), Category (`3D Models` / `VTuber` / `Live2D`), Tags, Japanese Main Description (`<= 6,000` chars), English `+ Section` blocks, and YouTube `<iframe>` in Embedded Widget.
- Create the 2 variations (`0 JPY` Free PSD vs Paid Full Pack). For Paid ZIPs `> 50 MiB`, open `Add/Edit Files` and hand off the exact local `.zip` path for manual upload. Verify each variation only has its own ZIP checked.
- Select Proxy Purchase Services, save draft, show full checklist to the user, and wait for explicit confirmation before clicking **Publish**.

### Step 3: X / Twitter (`2 Separate Standalone Posts` — Clean Minimal Copy)
- **Login Note:** Inside the embedded browser webview, `Continue with Google` OAuth is blocked on `x.com` — advise the user to sign in with email/username + password.
- **Encode an X-Ready `< 48 MiB` `1080p60` MP4 Derivative** (fits smoothly under the 50 MiB sandbox cap AND plays natively at crisp 60fps on X):
  ```powershell
  ffmpeg -y -i "projects/<slug>/export/<Name>_BOOTH_Showcase/<Name>_Showcase_1080p60.mp4" `
    -c:v libx264 -preset medium -crf 21 -maxrate 9M -bufsize 18M `
    -pix_fmt yuv420p -color_range tv -movflags +faststart `
    -c:a aac -b:a 192k -ar 48000 `
    "projects/<slug>/export/<Name>_BOOTH_Listing/<Name>_Showcase_1080p60_X.mp4"
  ```
- **Posting Format (Always 2 Separate Standalone Posts — NEVER Paste a YouTube Link on X!):**
  - **Post #1 (Product Announcement + 4 Images):** Attach the 4 strongest BOOTH images (e.g. `01_thumbnail_cover.png`, `03_expressions_12_showcase.png`, `04_head_angles_and_physics.png`, `07_light_mode_editor_showcase.png`) + minimal natural Japanese copy + live BOOTH URL.
  - **Post #2 (Native Video Preview):** Upload `<Name>_Showcase_1080p60_X.mp4` directly to X + 1-line natural preview caption + live BOOTH URL.
- **X Copy Tone Rules (Strictly Enforced):**
  - Keep copy **very simple, natural Japanese (2-3 short lines max + clean hashtags)**.
  - NEVER use developer jargon (e.g., never write `管理者不要.exe`, `WebGL2`, `XNNPACK`, or `DirectComposition`).
  - NEVER write sloppy multi-bullet feature dumps or promotional hype clichés.
  - Zero emojis.
- **Optional Step 4 — Instagram Reels / YouTube Shorts / TikTok (`9:16 Vertical`):**
  - Render `<Name>_Showcase_Instagram_9x16_1080x1920_60fps.mp4` natively via `render_halftone_vertical_video.py` or `render_celestial_vertical_video.py` (`< 48 MiB`, Reels safe zones, bilingual EN+JP lockup, **zero `"BOOTH"` CTA text** inside the video).

---

## 6. Mandatory Pre-Publish Confirmation Gate

NEVER click **Publish** on YouTube Studio, **Publish / 公開** on BOOTH.pm, or **Post / ポストする** on X without presenting the exact final drafted text, images/files, pricing, and links to the user and receiving explicit approval in chat.
