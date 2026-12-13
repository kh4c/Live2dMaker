---
name: motion-graphics-video
description: Create high-juice, beat-synced, halftone-stylized anime motion-graphics showcase videos (1080p60 / 9:16 vertical) for Live2D VTuber models using deterministic frame-stepping (Remotion principles), spring physics, Ben-Day halftone patterns, comic speedlines, kinetic pop-up typography, procedural copyright-free Kawaii/Genki BGM + SFX synthesis, Playwright 60fps live WebGL2 clip capture, and FFmpeg H.264/AAC mastering. Use whenever creating a promo trailer, BOOTH showcase PV, feature reel, or stylized motion-graphics video for any character model.
---

# Motion Graphics Video Skill — High-Juice Genki Anime VTuber Trailers

This skill turns any rigged **Live2dMaker** character studio into a punchy, colorful, beat-synced **1080p @ 60fps** anime promo video (PV) crafted from **multiple real WebGL2 clips** + **comic halftone motion graphics** + **kinetic pop-up feature text** + **copyright-free fast-paced Kawaii/Genki BGM + SFX**.

---

## 1. Core Motion-Graphics Principles (Remotion & Anime PV Craft)

1. **100% Deterministic Frame Derivation (Zero Timer Drift):**
   - Never rely on wall-clock `setInterval`, CSS `transition`, or live screen recording timers for motion graphics.
   - Drive every visual element (camera zoom, slide, rotation, halftone dot pulse, pop-up sticker scale, clip playback frame, transition wipe) strictly from integer `frame` (`0 .. totalFrames - 1`) and `fps` (`60`), identical to Remotion's `useCurrentFrame()`.
2. **Exact Integer BPM-to-Frame Lock:**
   - Choose a fast, upbeat Genki BPM that divides `60 fps × 60 = 3600` cleanly so **every beat and bar lands on an EXACT integer frame with zero audio/video drift**:
     - **`144 BPM`** → **`25.000 frames / beat`**, **`100.000 frames / bar`** (sweet spot for *The Doodle Song* / *Sweetie Girl* bouncy anime energy; `18 bars = 1800 frames = 30.00s`!).
     - **`120 BPM`** → `30 frames / beat`, `120 frames / bar` (lighter slice-of-life bounce).
     - **`150 BPM`** → `24 frames / beat`, `96 frames / bar` (hyper-energetic J-pop / chiptune).
3. **"Juice" & Genki Physics Formula:**
   - **Anticipation (2–3 frames):** Before a banner or character pops in or exits, apply a tiny reverse squash (`scaleX: 1.08, scaleY: 0.90` or `-14px` pullback) before snapping forward.
   - **Spring Overshoot:** Use damped spring physics (`mass: 0.45, stiffness: 220, damping: 11`) so pop-up cards hit `1.12×` peak before settling crisply at `1.00×`.
   - **Beat-Pulse Micro-Kick:** On every downbeat (`frame % framesPerBeat === 0`), apply a decaying exponential kick `Math.exp(-beatPhase * 7.5)` driving subtle `+2.5%` background pulse, halftone dot scale pop, and badge bounce!
   - **1-Frame White/Cyan Impact Flash:** On major scene drops (every 2 or 4 bars), insert a crisp 1–2 frame translucent additive impact flash + radiating manga speedlines.
   - **Posterized Comic Accents over Silky 60fps Character:** Keep the Live2D character animating smoothly at **60 fps**, while optionally stepping rotating sunbursts, comic sparkles, and sticker wiggle at **12 fps (`Math.floor(frame / 5)`)** for authentic hand-animated anime PV texture!

---

## 2. Stylized Halftone & Colorful Anime Visual Toolkit

Build every scene with layered, high-contrast pop-art depth (never flat dark slides or generic templates):
- **Mandatory Model-Matched Color Theme & Signature Halftone (Never Clash!):** Always derive the video's backgrounds, halftone dots, comic/crystal panels, pop-up pills, and OBS broadcast overlays strictly from the character model's signature color palette (e.g., DeepSeekMaid = DeepSeek Cobalt `#2B62F6`, Whale-Aqua Cyan `#38DEFF`, Midnight Navy `#172352`, Apron Lace Ivory `#FAFDFF`, Sky Mist `#E0F2FF` — ZERO yellow; ChatGPT Persona = Silver-Ivory `#FAF7FF`, Soft Lavender `#D6C4FF`, Orchid `#A689F0`, Royal Violet `#6E52C9`, Deep Plum `#1B123A` — ZERO yellow). Even when crafting a brand-new bespoke visual template for a new character (such as `engine/render_celestial_video.py`), ALWAYS retain our **signature animated Ben-Day halftone matrices + beat-synced halftone wipes**. Never slap generic unrelated neon pinks or clash colors over a cohesive character design!
- **Animated Ben-Day Halftone Layers:** SVG/Canvas dot-matrix grids that drift diagonally and pulse subtly on the beat, plus **diagonal halftone dot wipes** between clips!
- **Manga Panel Splits & Speedlines:** Tilted (`-3°` to `+3°`) dynamic panels, radial rotating comic sunburst beams, floating 4-point sparkles, hearts, musical notes, and crisp **EN + JP dual-badge kinetic callouts** (e.g., bold headline `5-CHANNEL JELLY EYES` + stacked neon sub-pill `ぷるぷる瞳・60FPS`).
- **Multi-Clip Storytelling Pacing (30.0s @ 144 BPM = 18 Bars):**
  - **Bars 1–2 (0.00–3.33s):** Hero Reveal — Halftone burst + bouncy full-body drop-in + character title banner.
  - **Bars 3–4 (3.33–6.67s):** Macro Eye & Face Close-Up — 5-channel jelly eyes blinking + highlight sparkle bounce.
  - **Bars 5–6 (6.67–10.00s):** Lip-Sync & 3D Hair Physics — Beat-locked `A·I·U·E·O` speech + 3/4 head turn & silky hair whip.
  - **Bars 7–9 (10.00–15.00s):** Rapid-Fire `Ctrl+1..8` Expressions — 1 expression pop every 2 beats (`0.83s`) with bold background color flips!
  - **Bars 10–11 (15.00–18.33s):** Browser Paint & Customize — Diagonal split panel showing real Studio Paint + Halftone brush / Color Grading.
  - **Bars 12–15 (18.33–25.00s):** Seamless OBS Streaming Demo — Streamer Mode (`Cam / VTS Link / Mic`) → `Alpha / Green` → `OBS Hide (H)` → live simulated OBS Stream Desk showing the character talking cleanly over gameplay/chat with zero background!
  - **Bars 16–17 (25.00–28.33s):** 4 Languages (`EN • 日本語 • 中文 • 한국어`) + 4K Layered PSD card (`Procreate / CSP / Rig-Ready` — **never** write `Cubism` if no `.moc3` is bundled!).
  - **Bar 18 (28.33–30.00s):** Grand Finale Packshot — Character happy wink + bold BOOTH feature card with **explicit honest disclosure (`STANDALONE 4K STUDIO .HTML + 29-LAYER .PSD` / `※ NO .MOC3 (.moc3なし) · ANY BROWSER · 1-CLICK OBS`)**!

---

## 3. Production Pipeline (3 Modular Scripts)

### Step 1: Procedural Copyright-Free Genki BGM + SFX (`engine/generate_genki_bgm.py`)
- Synthesize a **48 kHz 16-bit stereo WAV** locked tightly to **144 BPM** (`30.000s` exact) using `numpy` + `scipy`:
  - **Pizzicato Pluck Strings** (bouncy staccato chord arpeggios — *Doodle Song* playfulness)
  - **Sparkly Glockenspiel / Bell + Kawaii Square-Pulse Lead** (bright J-pop melody with octave jumps & pitch scoops — *Sweetie Girl* genki charm)
  - **Bouncy Octave Sub/Slap Bass** + **Major-7th Electric Piano Chords** (`Bbmaj7 → C7 → Am7 → Dm7 → Gm7 → C9 → Fmaj7`)
  - **Crisp Electronic Drums** (punchy kick, snappy handclap/snare, 16th hi-hats/shakers, energetic tom fills at bars 4, 8, 12, 16)
  - **Timeline-Locked Cartoon SFX** (*pop!* on sticker entrances, *whoosh!* on halftone wipes, *chime!* on expression hits, *fanfare ding!* on end card)
  - Soft-knee master bus limiter targeting `-14 LUFS` stereo polish.
- *Optional override:* Pass `--bgm path/to/custom.mp3` in `render_showcase_video.py` to beat-sync against a user-supplied track instead.

### Step 2: Capture Real 60fps Live WebGL2 Clips (`engine/capture_showcase_clips.py`)
- Launch the model's standalone 4K `*_Studio.html` in headless Chromium (`Playwright`) with `?streamer=1&bg=transparent` (true alpha channel!) and Studio Editor mode.
- Drive deterministic choreography directly via WebGL2 parameter hooks (`ParamAngleX/Y/Z`, `ParamEyeLOpen/ROpen`, `ParamMouthOpenY`, `ParamVowelA..O`, `EXPR_TARGET`, zoom/pan, Paint mode) and capture crisp PNG frame sequences / transparent spritesheets for all 8 clips!

### Step 3: Render 1080p60 Motion Graphics + FFmpeg Master (`engine/render_showcase_video.py`)
- Render an HTML5 Canvas/SVG **1920×1080** motion-graphics stage frame-by-frame (`frame = 0 .. 1799`) inside Chromium (or high-speed PIL/Canvas compositor + Chromium SVG overlays), piping raw RGB24 frames directly into `ffmpeg` stdin:
  ```powershell
  ffmpeg -y -f rawvideo -pix_fmt rgb24 -s 1920x1080 -r 60 -i - -i bgm_genki_144bpm.wav `
    -c:v libx264 -preset medium -crf 17 -pix_fmt yuv420p -movflags +faststart `
    -c:a aac -b:a 320k -ar 48000 -shortest output_1080p60.mp4
  ```
- **Mandatory Visual & Technical QA Gate (Before Delivery):**
  1. Run `ffprobe` to verify exact dimensions (`1920x1080` or `1080x1920`), `60 fps`, `yuv420p` (`tv` range), exact bar-locked duration, and non-silent `48 kHz` stereo AAC audio track.
  2. Extract an **8x2 (16-frame) Storyboard Contact Sheet** (`scratch/<slug>_showcase/storyboard_*.png`) plus 1:1 Scene 1 and Scene 8B PNG check frames (`ffmpeg -y -ss <sec> -i <mp4> -frames:v 1 -update 1 <out.png>`), and visually inspect them via `read_file` to confirm crisp typography, zero overlapping text, clean transparent alpha cutouts, vibrant halftone anime juice, and clean character framing!

---

## 3B. Google Flow Music Real-BGM & Dynamic BPM/FFT Sync

When the user wants real AI-composed music (via Google AI Ultra on `https://www.flowmusic.app`) instead of procedural BGM:
1. **Zero-Intro Beat-1 Prompt Recipe:** Enable `Instrumental` mode and prompt explicitly for instant high energy from `0:00`: *"No intro, instant full-energy catchy hook from 0:00 on beat one, zero slow buildup, upbeat bouncy Sweetie Girl and Doodle Song style kawaii Japanese anime pop instrumental, 144 BPM..."* (tailor instruments/vibe to the character).
2. **Browser Download Handoff Rule:** The embedded browser webview interrupts `blob:` downloads (`failure: "interrupted"`). Share the Flow Music Session URL and Song URL so the user can preview in the browser pane and click `... -> Download -> WAV` in Chrome/Edge into `C:\Users\user\Downloads\`.
3. **Exact BPM, 20-Bar Phrase & 60fps 22-Band FFT Extraction:**
   - Measure true BPM to `0.001` precision via comb filtering on `< 160 Hz` low-band onsets, and scan bar-by-bar RMS, bass punch, and 12-bin chroma self-similarity to locate the cleanest instant-drop **20-bar (`8 + 8 + 4`)** musical phrase (strong beat-1 kick start, energetic lift through bars 12-16, climax on bars 18-20, clean bar-21 phrase resolution).
   - Trim and master via FFmpeg (`afade=t=in:st=0:d=0.006,afade=t=out:st=<dur-0.55>:d=0.55,loudnorm=I=-14:TP=-1.0:LRA=9`, `48 kHz` stereo PCM) and export 60fps `audio_reactive.json` (`bpm`, `total_frames`, `rms`, `kick`, 22-band log-spaced FFT `bands`) to drive real audio-reactive halftone dot pulses, character bounce, and Scene 7 OBS equalizer bars.
4. **Dynamic BPM-Locked Scene Cuts (Never Hardcode `144 BPM` Cuts):**
   - Real Flow Music tracks often settle at `143.99 BPM` or `145.007 BPM`. Compute `BAR_F = (FPS * 240.0) / BPM`, `S1..S8 = Math.round(barIdx * BAR_F)`, `segDur = D4 / 6.0`, `stepDur = D6 / 4.0`, and `qa_sample_frames` dynamically from `bpm` so every cut, expression switch, step transition, and halftone wipe locks sub-frame to real bar downbeats with zero audio time-stretching.

---

## 3C. Multi-Template System & Native 9:16 Vertical Reels (`1080x1920 @ 60fps`)

1. **Production Renderers:**
   - `engine/render_showcase_video.py` — 16:9 Pop-Comic Sunburst + Halftone (`1920x1080 @ 60fps`, parameterized `--palette-json`, `--layer-count`, `--headwear-label`).
   - `engine/render_celestial_video.py` — 16:9 Celestial Crystal Atelier + Animated Ben-Day Halftone (`1920x1080 @ 60fps`, `--audio-map`).
   - `engine/render_halftone_vertical_video.py` — 9:16 Pop-Comic Halftone Reels (`1080x1920 @ 60fps`, dynamic BPM-locked, `--audio-map`, `--logo-preset none|deepseek`).
   - `engine/render_celestial_vertical_video.py` — 9:16 Celestial Crystal Halftone Reels (`1080x1920 @ 60fps`, `--audio-map`, `--crest-style none|celestial_knot|openai`).
2. **Native 9:16 Reels Design Rules (Never Crop 16:9):**
   - Keep file size `< 48 MiB` (`1080x1920`, `60fps`, `yuv420p`, `color_range tv`) so one master uploads natively to Instagram Reels, YouTube Shorts, TikTok, and X.
   - Respect Instagram/Shorts UI safe zones (`top >= 135-150px` clear of top chrome, `bottom <= 1645px` clear of caption/action overlays).
   - Lead Scene 1 and close Scene 8B with a **bilingual English + Japanese hero lockup** (`[Logo/Crest Medallion] + EN Title` + `JP Title · Live2Dモデル`).
   - **Zero `"BOOTH"` CTA in Vertical Social Reels:** Do not render `"ON BOOTH"` or `"AVAILABLE NOW ON BOOTH"` inside 9:16 vertical videos — use neutral `"FREE 4K PSD + FULL MODEL PACK"` and `"4 LANGUAGES · EN / 日本語 / 中文 / 한국어"`.
   - **Canvas2D Multi-Path Vector Logo Rule:** Always pass `"evenodd"` (`ctx.fill(path, "evenodd")`) when drawing hollow multi-path SVGs (such as the OpenAI blossom) so inner loops render cleanly instead of filling solid.
   - **Multi-Character Clip Hygiene (`capture_showcase_clips.py`):** Preserve all `ex.default === true` accessories (`expr_horns`, `expr_hairpin`, `expr_headband`), apply relative `paint_steps` around baked `RIG.tuning.visuals` (never overwrite with hardcoded grading), and ensure all 4 `clips/psd_thumbs/*.webp` thumbnails exist and are listed in `manifest.json` before rendering.

---

## 3D. End-to-End Workflow Reels, True 1.0x Clip Pacing & Zero-Lag Hybrid HUD Capture

1. **True `1.0x` Real-Time Smooth Embedded Clips (Never Speed Up or Drop FPS):**
   - Never extract embedded video clips at low FPS (e.g., `fps=3`) or loop `Page.captureScreenshot` over live web pages (screenshot IPC overhead takes `300–550ms/call`, compressing `17–40s` of wall-clock animation into `3s` = `5–16x` choppy speed-up!).
   - Extract source MP4 segments at true **`30fps`** (`150` frames for `5.0s`), step deterministic WebGL2 rig clips at **`2 x 1/60s = 1/30s`** per frame, and index every 30fps sequence inside a 60fps master strictly at **`Math.floor(localFrame / 2)`** (`1.00x` exact speed!).
2. **Zero-Lag Hybrid WebGL2-in-HUD Capture (Windows Headless Chromium Fix):**
   - In headless Chromium on Windows, `--use-angle=d3d11` freezes WebGL2 `<iframe>` compositing during `record_video_dir`, whereas omitting it falls back to SwiftShader CPU WebGL2 (`~220ms/frame` = `4–5 FPS` lag!).
   - **Canonical Fix (`engine/capture_workflow_reel_assets.py`):** Pre-render deterministic 30fps transparent WebGL2 Live2D actor sequences first, block the heavy live Studio `<iframe>` during HUD recording (`page.route("**/Studio.html*", ...)`), play the pre-rendered frames on a `0.3ms` 2D `<canvas>` mounted directly inside `#liveActorSlot` (preserving exact CSS z-indexing under subtitles/alerts/hearts), and record with GPU-accelerated 2D Chromium (`~25–30` smooth FPS, zero lag).
   - **Mandatory Post-Encode Motion & Smoothness Verification:** Measure pixel motion diffs (`> 10.0`) AND moving consecutive-frame ratio (`~25+` effective smooth FPS) directly on the rendered MP4 for all live-rig/HUD acts before delivery.
3. **Workflow Showcase Storytelling Conventions (`engine/render_workflow_showcase_video.py`):**
   - **Act 1 (3-Beat Auto-Rig Assembly):** (A) 4K Layer Peel Explosion -> (B) Magnetic 8-Layer Z-Order Snap Assembly (`Z-01..Z-08` pixel-aligned via `Studio.html` part visibility + live checklist) followed by a cyan laser scan revealing the **real silhouette-masked WebGL2 triangle deformer mesh (`drawWireGL`)** & exact-landmark (`rigToScreen`) 4-segment hair physics bones -> (C) zero-pixel-jump handoff into the live 30fps WebGL2 rig.
   - **Act 3 (Showcase Video Clips):** Slice the **multi-expression cycling segment** (`HAPPY -> WIDE-EYED -> BLUSH -> HALF-CLOSED -> GLOOM -> MINI CHIBI`) for both `16:9` and `9:16`. Use clean neutral labels (`16:9 SHOWCASE VIDEO`, `9:16 VERTICAL SHOWCASE`) with ZERO `"BOOTH"` / `"YouTube PV"` marketing text unless explicitly building a BOOTH ad.
   - **Act 4 (Pure Text-Free Transparent HUD Parts):** Strip all fake viewer chat messages, usernames, amounts, and dummy stream titles before capturing modular HUD components (`POP-LOGO TITLE`, `LACE TRIM`, `ALERT BANNER FRAME`, `PROGRESS BAR`, `16:9 ALPHA CUTOUT`, `CHAT BOX FRAME`) so only raw reusable UI parts explode over alpha checkerboards before snapping into the 4 themes.
   - **Act 5 & Act 6:** Frame Act 5 cleanly as **`STREAM VIBE CHECK`** (demonstrating generated Live2D + generated HUD together), and close Act 6 with an **animated close-up portrait wink (`zoom=2.72`, `30fps`)** + sparkle burst — never a static PNG.

---

## 4. Hard-Won Production Pitfalls & Mandatory Guardrails

Avoid these 5 battle-tested bugs encountered during real 1080p60 showcase production:

1. **Model-Matched Color Theme Only (Never Clash):**
   - Extract the video's palette strictly from the target character's own colors (hair primary, highlight, deep dress ink, crisp ivory/paper contrast, and outfit metallic/ribbon accent) before rendering. Never reuse generic neon pinks/purples or another character's palette.
2. **Never Hardcode Raw `viewPan` — Use `snapStageToPoint` + Pre-Render Frame Check:**
   - Hardcoding raw `viewPan.y` pushes macro close-ups completely off-screen across different models/aspect ratios. Always frame clips via the Studio's `snapStageToPoint(headCx, headCy + yFrac * CANVAS_H, zoom)` or `resetStageView(false)`, and inspect at least 1 captured frame per clip (`read_file`) *before* starting the 1,800-frame encode.
3. **Special Framing for `expr_chibi` (Mini / Chibi):**
   - `expr_chibi` scales the model down around the lower torso (`y ≈ 62%`), dropping completely below normal bust-zoom viewports. Always capture `expr_chibi` at `snapStageToPoint(CANVAS_W * 0.5, CANVAS_H * 0.62, 1.58)` (or full-body) so the mini character stays centered and prominent.
4. **Windows FFmpeg `stderr=subprocess.PIPE` Deadlock:**
   - Piping 1,800 frames into `ffmpeg` `stdin` while using `stderr=subprocess.PIPE` deadlocks Windows once the 4 KB OS pipe buffer fills (leaving a hung 48-byte MP4). Always redirect `stderr` to a temporary log file (`open(log_path, "wb")`) with `-loglevel warning` and delete the log file after `proc.wait()`.
5. **Render Speed, Universal Playback, Light Mode Paint & Strict Zero-Emoji Typography:**
   - Keep `ctx.shadowBlur = 0` on large 900×1080 character sprites (use crisp hard-offset comic shadows — **4× faster**!).
   - Always pass `-vf format=yuv420p -pix_fmt yuv420p -color_range tv -movflags +faststart` to FFmpeg so MJPEG input never produces full-range `yuvj420p` (which breaks QuickTime, Safari, iOS, and X/Twitter playback).
   - **Strict Zero-Emoji Rule:** NEVER put Unicode emojis or pictographs (`[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0E\uFE0F\u200D\u2B50\u2B55\u231A-\u23FA]`) in Canvas2D text, HTML compositors, or scripts (they also break headless Chromium glyph rendering); draw vector sparkles/shapes in Canvas2D and use clean ASCII/typographic badges (`[ Ctrl + 1 ]`, `·`, `○`, `×`).
   - **Mandatory Light Atelier Theme for Scene 5 (`clip_paint_ui`):** Always capture the Studio Inspect & Paint clip in bright **Light Atelier mode** (`applyCharacterTheme("light", false)` + `applyStageBackdrop("studio-light", false)`) in **side-by-side Split Stage (`setPaintExpanded(false)`)** so both the live animated character and the bright paint canvas read clearly on mobile/social feeds.
   - Pair with **`.agents/skills/frontend-design/SKILL.md`** to craft each new model's palette JSON (`--palette-json`) and comic titles (`--title-top`, `--title-bottom`, `--live-title`) rather than reusing another character's colors.
   - Pop secondary visual elements (like fanned 4K PSD layer cards) early (`lf = 50..75`) so no half-scene looks sparse.
6. **100% Honest Package Claims (Never Mislead BOOTH Buyers):**
   - Never mention `"Cubism"` or `.bat` scripts in showcase video callouts when selling a standalone `.html` + layered `.psd` bundle without `.moc3`. Most Live2D buyers expect `.moc3` unless clearly told otherwise — always put **`※ NO .MOC3 (.moc3なし)`** prominently on the finale card alongside `STANDALONE 4K STUDIO .HTML + 29-LAYER .PSD` and `ANY BROWSER · 1-CLICK OBS`.

---

## 5. Quick CLI Cheat Sheet for Any New Model

```powershell
# 1. Synthesize 144 BPM (25 frames/beat @ 60fps) copyright-free Genki BGM + beat-synced SFX
python engine/generate_genki_bgm.py --out "<scratch>/bgm_genki_144bpm.wav"

# 2. Capture 60Hz-stepped transparent Live2D clips + Light-Theme Split-Stage Paint & Streamer/OBS UI
python engine/capture_showcase_clips.py `
  --studio "projects/<slug>/export/<Release>/<Name>_Studio.html" `
  --layers "projects/<slug>/layers" `
  --out "<scratch>/clips"

# (Mandatory quick sanity check: inspect 1 frame from clip_hero, clip_eyes, clip_exprs/0135, clip_paint_ui via read_file!)

# 3. Render 1080p60 model-themed halftone motion graphics MP4 + 16-frame Storyboard QA grid
#    (Pass --title-top, --title-bottom, --live-title, and --palette-json tailored via frontend-design!)
python engine/render_showcase_video.py `
  --clips "<scratch>/clips" `
  --bgm "<scratch>/bgm_genki_144bpm.wav" `
  --title-top "<TITLE_LINE_1>" `
  --title-bottom "<TITLE_LINE_2>" `
  --live-title "LIVE // <MODEL_NAME> DEBUT STREAM!" `
  --palette-json "<scratch>/video_palette.json" `
  --out "projects/<slug>/export/<Showcase>/<Name>_Showcase_1080p60.mp4" `
  --storyboard "<scratch>/storyboard_grid.png"

# 4. Verify exact 1920x1080, 60fps, yuv420p (tv), 30.0s duration, 48kHz stereo AAC
ffprobe -v error -show_entries format=duration,size -show_entries stream=codec_name,width,height,r_frame_rate,pix_fmt,color_range,sample_rate,channels -of json "projects/<slug>/export/<Showcase>/<Name>_Showcase_1080p60.mp4"

# 5. Optional X (Twitter) Direct-Upload Derivative (< 48 MiB, crisp 1080p60, universal playback)
ffmpeg -y -i "projects/<slug>/export/<Showcase>/<Name>_Showcase_1080p60.mp4" `
  -c:v libx264 -preset medium -crf 21 -maxrate 9M -bufsize 18M `
  -pix_fmt yuv420p -color_range tv -movflags +faststart `
  -c:a aac -b:a 192k -ar 48000 `
  "projects/<slug>/export/<BOOTH_Listing>/<Name>_Showcase_1080p60_X.mp4"

# 6. Bespoke 16:9 Celestial Halftone + Flow Music Beat/FFT Sync (20-bar)
python -u engine/render_celestial_video.py `
  --clips "<scratch>/clips" `
  --bgm "<scratch>/flow_music_33s_synced.wav" `
  --audio-map "<scratch>/audio_reactive.json" `
  --bpm 143.99 --title-en "<Name>" --title-jp "<JapaneseName>" `
  --layer-count 30 --headwear-label "<HeadwearLabel>" `
  --out "projects/<slug>/export/<Showcase>/<Name>_Showcase_1080p60.mp4" `
  --storyboard "<scratch>/storyboard_celestial_halftone_synced.png"

# 7. Native 9:16 Vertical Reels (1080x1920 @ 60fps, < 48 MiB, zero BOOTH CTA)
#    Pop-Comic Halftone theme (DeepSeekMaid style):
python -u engine/render_halftone_vertical_video.py `
  --clips "<scratch>/clips" --bgm "<scratch>/flow_music_33s_synced.wav" --audio-map "<scratch>/audio_reactive.json" `
  --bpm 143.99 --title-top "DEEPSEEK" --title-bottom "MAID" --title-jp "深海クジラメイド" --sub-jp "Live2Dモデル" `
  --logo-preset deepseek --layer-count 29 --headwear-label "Maid Headband" `
  --out "projects/<slug>/export/<Showcase>/<Name>_Showcase_Instagram_9x16_1080x1920_60fps.mp4" `
  --storyboard "<scratch>/storyboard_9x16.png"

#    Celestial Crystal Halftone theme (ChatGPT Persona style):
python -u engine/render_celestial_vertical_video.py `
  --clips "<scratch>/clips" --bgm "<scratch>/flow_music_33s_synced.wav" --audio-map "<scratch>/audio_reactive.json" `
  --bpm 143.99 --title-en "ChatGPT Persona" --title-jp "白銀ドラゴン娘" --sub-jp "Live2Dモデル" `
  --crest-style celestial_knot --layer-count 30 --headwear-label "Dragon Horns" `
  --out "projects/<slug>/export/<Showcase>/<Name>_Showcase_Instagram_9x16_1080x1920_60fps.mp4" `
  --storyboard "<scratch>/storyboard_9x16.png"

# 8. End-to-End Live2dMaker Workflow Reel (3-Beat Rig Assembly + 1.0x Clips + Zero-Lag Stream Vibe Check + Portrait Wink)
python -u engine/capture_workflow_reel_assets.py
python -u engine/render_workflow_showcase_video.py
```
