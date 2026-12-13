---
name: vtuber-stream-layout
description: >-
  Design and generate open-canvas Japanese Anime Pop-Comic / Kawaii Neo-Brutalist
  Halftone VTuber streaming layouts (4 switchable character-themed variants x 6
  OBS scenes = 36 verified true-alpha 1080p PNGs + browser source HTML) and an
  interactive Live Stream Vibe Check Simulator with real 60fps WebGL2 Live2D
  integration, welded multi-color pop-logo SVG titles, Japanese TTS / Gemini
  3.8 Flash TTS FFT lip-sync, halftone stinger transitions, and playable 16:9
  arcade mini-games. Use when designing VTuber stream overlays, loading/waiting/
  chatting/gaming/BRB/ending screens, OBS HUD assets, or interactive stream
  feel previews.
---

# VTuber Stream Layout & Live Vibe Check Skill

Build cohesive, character-matched VTuber broadcast suites and live interactive stream-feel simulators with zero generic box clutter, verified OBS alpha transparency, and natural Japanese/multilingual TTS lip-sync.

---

## 1. Signature Visual Style — Japanese Anime Pop-Comic / Kawaii Neo-Brutalist Halftone

Pair with `.agents/skills/frontend-design/SKILL.md` and derive every color strictly from the character model's palette (never clash with unrelated neon defaults):
- **Open-Canvas, Zero Box Clutter:** Never trap layouts in heavy multi-card grids. Anchor floating titles, gauges, slim chat rails, and character-motif trims directly to screen edges over subtle animated Ben-Day halftone matrices so the Live2D avatar and gameplay have generous breathing room.
- **Character-Tinted Ink & Hard Sticker Shadows:** Use `3–5px` rounded strokes in deep tinted character ink (never harsh pure `#000000`) with crisp zero-blur offset shadows (`5px 6px 0 <INK>`).
- **Welded 4-Layer Multi-Color Pop-Logo SVG Titles:** Render chunky rounded display lettering (`Dela Gothic One`, `Fredoka`, `M PLUS Rounded 1c 900`) with alternating per-character palette fills, slight alternating tilt (`±2–3°`), and four stacked passes:
  1. Hard dark-ink offset drop shadow
  2. Thick white sticker rim (`paint-order: stroke`)
  3. Deep character-tinted ink outline
  4. Alternating character-color letter fills + crisp gloss highlight
- **Character-Motif Vector Trim (Strict Zero-Emoji Policy):** Never use Unicode emojis anywhere in overlays, chat rails, badges, or simulator controls. Craft bespoke inline SVGs (character mascots, scalloped apron lace, 4-point comic sparkles, candy-striped progress gauges, dashed stitch lines).

---

## 2. 4-Variant x 6-Scene OBS Broadcast Suite Standard

1. **Four Live-Switchable Character Theme Variants:** Always derive 4 cohesive palettes from the character's identity (for example: `Pop Atelier` bright crisp default, `Midnight Abyss` deep night contrast, `Pastel Cafe` warm soft daytime, `Manga Zine` high-contrast monochrome + single signature accent).
2. **Six Essential Broadcast Scenes:**
   - `01 Starting Soon` (animated title lockup, countdown pill, looping BGM hook, wide character showcase frame)
   - `02 Loading` (candy-striped mascot progress bar + animated halftone burst)
   - `03 Just Chatting` (open-canvas close-up avatar zone + lightweight edge-anchored chat rail + topic ribbon)
   - `04 16:9 Gaming` (true-alpha `16:9` gameplay cutout window + corner bust avatar frame + minimal HUD trim)
   - `05 Be Right Back (BRB)` (cozy looping motif + relaxed pause banner)
   - `06 Stream Ending` (thank-you welded pop-logo lockup + social/schedule pill + farewell pose)
3. **Export Deliverables & Mandatory Alpha Proof:**
   - Export **`36` verified `1920x1080` PNG overlays** (`4 variants x 6 scenes` + modular standalone HUD parts) alongside a single-file OBS Browser Source HTML (`?theme=...&scene=...`).
   - Mathematically verify **`alpha == 0`** across the entire `16:9` gameplay cutout interior for all 4 variants and visually inspect an alpha-checkerboard proof sheet before delivery.

---

## 3. Interactive Live Stream Vibe Check Simulator (`engine/build_stream_showcase_tool.py`)

Give the creator an authentic feel for how their Live2D model + streaming HUD behave together on stream before opening OBS:
1. **Close-Up Expressive Streamer Framing:** Embed the model's standalone transparent WebGL2 `*_Studio.html` on the same local origin and frame the model close and engaging per scene:
   - Just Chatting bust: `zoom ≈ 2.34x`
   - 16:9 Gaming corner: `zoom ≈ 2.68x`
   - BRB / Stream Ending: `zoom ≈ 2.25x`
   - Starting Soon hero: `zoom ≈ 1.32x`
2. **Natural Streamer Speech & FFT Lip-Sync (Zero Goofy Synth SFX):**
   - Never use cartoonish bleeps or goofy synth sound effects for stream reactions.
   - Pre-bake natural Japanese streamer voice clips with `engine/generate_stream_voices.py` (Google Japanese TTS + FFmpeg `rubberband` pitch/tempo polish, OR `--provider gemini` using official `gemini-3.8-flash-tts` on `POST /v1beta/interactions`).
   - Embed `VOICES_MANIFEST_JSON` directly inside the simulator HTML (zero external fetch 404s) and drive real-time analytical SDF `A/I/U/E/O` vowel mouth shapes from WebAudio `AnalyserNode` FFT energy.
3. **Interactive Broadcast Controls:**
   - Live 4-theme switcher, 6-scene switcher with **diagonal Ben-Day halftone stinger transitions**, simulated viewer chat / SuperChat / Q&A triggers that fire natural voiced replies + matched Live2D expressions, playable 16:9 arcade mini-game inside the Gaming cutout, and an optional client-side Gemini TTS drawer (`gemini-3.8-flash-tts` + `gemini-4-hydrogen` via `POST /v1beta/interactions`, requiring zero API keys for offline playback).

---

## 4. Quick CLI Workflow

```powershell
# 1. Pre-bake natural Japanese streamer voice clips (offline-playable MP3s + manifest)
python engine/generate_stream_voices.py `
  --out-dir "projects/<slug>/export/<Name>_Stream_Layout/voices"

# Optional: use official Gemini 3.8 Flash TTS (when user provides GEMINI_API_KEY)
python engine/generate_stream_voices.py `
  --provider gemini `
  --out-dir "projects/<slug>/export/<Name>_Stream_Layout/voices"

# 2. Build interactive Live Stream Vibe Check Simulator (embeds voices + connects Studio WebGL2)
python engine/build_stream_showcase_tool.py `
  --layout-dir "projects/<slug>/export/<Name>_Stream_Layout" `
  --studio "projects/<slug>/export/<Release>/<Name>_Studio.html"
```
