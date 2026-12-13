"""Build DeepSeekMaid (深海クジラメイド) Interactive Live Stream Feel Showcase & Motion-Graphics Simulator.

Combines:
  1. Real 60fps 4K WebGL2 Live2D Model (embedded live via same-origin transparent DeepSeekMaid_Studio.html iframe
     with smooth syllable-driven A/I/U/E/O SDF lip-sync, natural chat glances, 5-channel jelly eyes, and live
     expression choreography — plus automatic high-res sprite fallback if opened offline via file://).
  2. All 4 Open-Canvas Stream Layout Variants (Pop Atelier, Midnight Abyss, Pastel Ribbon Cafe, Comic Manga Zine)
     with welded 4-layer multi-color Japanese VTuber pop-logo lettering and zero box clutter.
  3. High-Juice Motion Graphics Engine (144 BPM beat-pulse, 60fps Animated Halftone Whale Stinger Transition,
     spring-physics Superchat/Follower alert ribbons, 12fps comic sparkle bursts, floating viewer reactions,
     and live bilingual broadcast subtitles).
  4. Live 60fps Animated Arcade Mini-Game ("ABYSSAL DODGE DX") inside Scene 4's exact 1408x792 16:9 cutout,
     choreographed with DeepSeekMaid's Wide-Eyed panic -> Clutch Dodge -> Happy victory reaction!
  5. Interactive Viewer Chat & Director Bar + Curated Auto-Showcase Broadcast Reel + Real 144 BPM BGM + WebAudio SFX.

Zero Unicode emojis anywhere (enforced by assertion).
"""
from __future__ import annotations

import base64
import io
import json
import re
from pathlib import Path
from PIL import Image

ASSETS_DIR = Path(r"C:\Users\user\.gemini\antigravity\brain\02d1950f-db7c-41fe-8ae3-0c5a72aeea19\scratch\booth_assets")
OUT_DIR = Path(r"projects/deepseek_whale_maid/export/DeepSeekMaid_Stream_Layout")
ART_DIR = Path(r"C:\Users\user\.gemini\antigravity\brain\02d1950f-db7c-41fe-8ae3-0c5a72aeea19")
OUT_DIR.mkdir(parents=True, exist_ok=True)
VOICES_MANIFEST_PATH = OUT_DIR / "voices" / "voices_manifest.json"
VOICES_MANIFEST_JSON = VOICES_MANIFEST_PATH.read_text(encoding="utf-8") if VOICES_MANIFEST_PATH.exists() else "{}"

EMOJI_RE = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0E\uFE0F\u200D\u2B50\u2B55\u231A-\u23FA]")


def to_webp_uri(path: Path, max_h: int = 1040, quality: int = 90) -> str:
    im = Image.open(path).convert("RGBA")
    bbox = im.getbbox()
    if bbox:
        im = im.crop(bbox)
    if im.height > max_h:
        nw = max(1, int(round(im.width * (max_h / im.height))))
        im = im.resize((nw, max_h), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="WEBP", quality=quality, method=4)
    return "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


print("[1/2] Encoding compact DeepSeekMaid WebP fallback & peeking chibi sprites...")
URI_FULL  = to_webp_uri(ASSETS_DIR / "full_body.png", max_h=1020)
URI_BUST  = to_webp_uri(ASSETS_DIR / "hero_bust.png", max_h=960)
URI_HAPPY = to_webp_uri(ASSETS_DIR / "expr_01_happy.png", max_h=920)
URI_WIDE  = to_webp_uri(ASSETS_DIR / "expr_03_wide_eyed.png", max_h=920)
URI_BLUSH = to_webp_uri(ASSETS_DIR / "expr_05_blush.png", max_h=920)
URI_CHIBI = to_webp_uri(ASSETS_DIR / "expr_11_chibi.png", max_h=640)

SVG_WHALE = """<svg viewBox="0 0 120 72" fill="none" xmlns="http://www.w3.org/2000/svg">
  <path d="M16 44C16 24 34 12 58 12C82 12 96 24 98 40C102 38 109 32 114 26C113 36 109 44 103 48C110 51 115 56 117 62C108 61 101 57 96 52C88 60 74 64 56 64C30 64 16 56 16 44Z" fill="#3672FF" stroke="#172352" stroke-width="5" stroke-linejoin="round"/>
  <path d="M22 49C32 56 54 58 76 54C71 61 62 64 50 64C33 64 23 58 22 49Z" fill="#E0F2FF"/>
  <circle cx="38" cy="36" r="5" fill="#172352"/>
  <circle cx="36.5" cy="34.5" r="1.8" fill="#FFFFFF"/>
  <ellipse cx="48" cy="43" rx="5.5" ry="3" fill="#FF85BC" opacity="0.72"/>
  <path d="M56 12C56 5 51 3 47 5" stroke="#3CE6FF" stroke-width="4.5" stroke-linecap="round"/>
  <path d="M60 12C61 4 67 3 70 6" stroke="#3CE6FF" stroke-width="4.5" stroke-linecap="round"/>
  <circle cx="43" cy="8" r="2.6" fill="#3CE6FF"/>
  <circle cx="74" cy="9" r="2.6" fill="#3CE6FF"/>
</svg>"""

SVG_SPARKLE = """<svg viewBox="0 0 48 48" fill="none" xmlns="http://www.w3.org/2000/svg">
  <polygon points="24,2 30,18 46,24 30,30 24,46 18,30 2,24 18,18" fill="currentColor" stroke="#172352" stroke-width="3.2" stroke-linejoin="round"/>
</svg>"""

SVG_TEACUP = """<svg viewBox="0 0 120 100" fill="none" xmlns="http://www.w3.org/2000/svg">
  <path d="M42 22C39 14 46 10 43 3" stroke="#96F2FF" stroke-width="4.5" stroke-linecap="round"/>
  <path d="M58 18C55 10 62 7 59 1" stroke="#3CE6FF" stroke-width="4.5" stroke-linecap="round"/>
  <path d="M74 22C71 14 78 10 75 3" stroke="#96F2FF" stroke-width="4.5" stroke-linecap="round"/>
  <path d="M88 42H98C105 42 110 48 110 55C110 62 105 68 98 68H85" stroke="#172352" stroke-width="6" stroke-linecap="round"/>
  <path d="M88 42H98C105 42 110 48 110 55C110 62 105 68 98 68H85" stroke="#FAFDFF" stroke-width="2.5" stroke-linecap="round"/>
  <path d="M22 36H90L84 72C82 81 74 86 64 86H48C38 86 30 81 28 72L22 36Z" fill="#FAFDFF" stroke="#172352" stroke-width="5" stroke-linejoin="round"/>
  <path d="M28 52H84" stroke="#3CE6FF" stroke-width="5"/>
  <circle cx="56" cy="65" r="7" fill="#3672FF" stroke="#172352" stroke-width="3"/>
  <ellipse cx="56" cy="88" rx="46" ry="8" fill="#E0F2FF" stroke="#172352" stroke-width="4.5"/>
</svg>"""

SVG_MUSIC = """<svg viewBox="0 0 36 36" fill="none" xmlns="http://www.w3.org/2000/svg">
  <path d="M14 26V10L29 7V23" stroke="currentColor" stroke-width="3.6" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M14 15L29 12" stroke="#3CE6FF" stroke-width="3.2" stroke-linecap="round"/>
  <ellipse cx="10.5" cy="26.5" rx="4.5" ry="3.5" fill="#3672FF" stroke="currentColor" stroke-width="2.8"/>
  <ellipse cx="25.5" cy="23.5" rx="4.5" ry="3.5" fill="#3CE6FF" stroke="currentColor" stroke-width="2.8"/>
</svg>"""

SVG_HEART = """<svg viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg">
  <path d="M16 27S4 19.6 4 11.4C4 7.5 7 4.5 10.6 4.5C13 4.5 15 5.9 16 7.8C17 5.9 19 4.5 21.4 4.5C25 4.5 28 7.5 28 11.4C28 19.6 16 27 16 27Z" fill="currentColor" stroke="#172352" stroke-width="2.6" stroke-linejoin="round"/>
</svg>"""

SVG_MIC = """<svg viewBox="0 0 28 28" fill="none" xmlns="http://www.w3.org/2000/svg">
  <rect x="9" y="4" width="10" height="14" rx="5" fill="#3CE6FF" stroke="currentColor" stroke-width="2.4"/>
  <path d="M6 13C6 17.4 9.6 21 14 21C18.4 21 22 17.4 22 13" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/>
  <path d="M14 21V25M10 25H18" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/>
</svg>"""


def render_pop_title_svg(
    glyphs: list[tuple[str, float, float, float, float, str]],
    width: int,
    height: int,
    font_family: str,
    dark_mode: bool = False,
    accents: list[tuple[float, float, float, str]] | None = None,
) -> str:
    prefix = "pop-d" if dark_mode else "pop-l"
    sh_w = 30 if dark_mode else 28
    rim_w = 27 if dark_mode else 26
    ink_w = 16 if dark_mode else 15

    def make_layer(extra_cls: str, use_char_cls: bool = False, dx: float = 0.0, dy: float = 0.0, sw: int = 0) -> str:
        items = []
        for ch, cx, cy, fsz, rot, ccls in glyphs:
            tx = cx + dx
            ty = cy + dy
            cls = ccls if use_char_cls else extra_cls
            sw_attr = f' stroke-width="{sw}" stroke-linejoin="round" paint-order="stroke fill"' if sw > 0 else ""
            items.append(
                f'<text class="{cls}" x="{tx:.1f}" y="{ty:.1f}" '
                f'transform="rotate({rot:.1f} {tx:.1f} {ty - fsz * 0.34:.1f})" '
                f'font-family="{font_family}" font-size="{fsz:.0f}" font-weight="900" '
                f'text-anchor="middle"{sw_attr}>{ch}</text>'
            )
        return "\n      ".join(items)

    accent_svg = ""
    if accents:
        parts = []
        for ax, ay, ar, acls in accents:
            pts = (
                f"{ax:.1f},{ay - ar:.1f} {ax + ar * 0.28:.1f},{ay - ar * 0.28:.1f} "
                f"{ax + ar:.1f},{ay:.1f} {ax + ar * 0.28:.1f},{ay + ar * 0.28:.1f} "
                f"{ax:.1f},{ay + ar:.1f} {ax - ar * 0.28:.1f},{ay + ar * 0.28:.1f} "
                f"{ax - ar:.1f},{ay:.1f} {ax - ar * 0.28:.1f},{ay - ar * 0.28:.1f}"
            )
            parts.append(f'<polygon class="{acls}" points="{pts}" stroke-width="2.6" stroke-linejoin="round"/>')
        accent_svg = "\n    <g>\n      " + "\n      ".join(parts) + "\n    </g>"

    return (
        f'<svg class="pop-logo-svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" style="overflow:visible;">\n'
        f'  <g transform="rotate(-1.3 {width * 0.46:.1f} {height * 0.52:.1f})">\n'
        f'    <g>\n      {make_layer(f"{prefix}-shadow", dx=8, dy=10, sw=sh_w)}\n    </g>\n'
        f'    <g>\n      {make_layer(f"{prefix}-rim", sw=rim_w)}\n    </g>\n'
        f'    <g>\n      {make_layer(f"{prefix}-ink", sw=ink_w)}\n    </g>\n'
        f'    <g>\n      {make_layer("", use_char_cls=True, sw=0)}\n    </g>{accent_svg}\n'
        f'  </g>\n'
        f'</svg>'
    )


JP_POP_FONT = "'Dela Gothic One','M PLUS Rounded 1c','Yu Gothic UI',sans-serif"
EN_POP_FONT = "'Fredoka','M PLUS Rounded 1c',sans-serif"

SVG_TITLE_STARTING = render_pop_title_svg(
    [
        ("も",  58, 114, 98, -5.0, "pop-c1"), ("う", 150, 118, 84,  3.5, "pop-c2"),
        ("す", 238, 112, 90, -3.5, "pop-c3"), ("ぐ", 328, 117, 88,  4.0, "pop-c1"),
        ("は", 422, 110, 100, -4.5, "pop-c4"), ("じ", 514, 118, 84,  3.5, "pop-c2"),
        ("ま", 602, 112, 92, -3.5, "pop-c1"), ("る", 690, 117, 86,  4.0, "pop-c3"),
        ("よ", 784, 111, 98,  6.0, "pop-c2"),
    ],
    width=865, height=152, font_family=JP_POP_FONT, dark_mode=False,
    accents=[(108, 28, 13, "pop-acc-cyan"), (472, 22, 15, "pop-acc-blush"), (836, 36, 14, "pop-acc-cyan")],
)

SVG_TITLE_LOADING = render_pop_title_svg(
    [
        ("L",  60, 122, 128, -6.0, "pop-dc2"), ("O", 148, 127, 116,  4.0, "pop-dc1"),
        ("A", 242, 121, 124, -3.5, "pop-dc3"), ("D", 336, 126, 118,  3.5, "pop-dc1"),
        ("I", 404, 119, 126, -5.0, "pop-dc4"), ("N", 476, 126, 118,  3.5, "pop-dc2"),
        ("G", 574, 121, 128, -4.0, "pop-dc1"), (".", 642, 128, 112,  0.0, "pop-dc2"),
        (".", 682, 122, 112,  0.0, "pop-dc1"), (".", 722, 116, 112,  0.0, "pop-dc4"),
    ],
    width=770, height=156, font_family=EN_POP_FONT, dark_mode=True,
    accents=[(194, 24, 13, "pop-acc-cyan"), (434, 18, 14, "pop-acc-blush"), (618, 28, 13, "pop-acc-white")],
)

SVG_TITLE_BRB = render_pop_title_svg(
    [
        ("ち",  56, 110, 96, -5.0, "pop-dc1"), ("ょ", 132, 118, 72,  4.5, "pop-dc2"),
        ("っ", 200, 118, 70, -4.5, "pop-dc4"), ("と", 278, 111, 88,  3.5, "pop-dc1"),
        ("ま", 372, 108, 96, -4.5, "pop-dc2"), ("っ", 452, 118, 70,  4.5, "pop-dc1"),
        ("て", 530, 112, 88, -3.5, "pop-dc3"), ("ね", 626, 108, 98,  5.5, "pop-dc1"),
    ],
    width=715, height=148, font_family=JP_POP_FONT, dark_mode=True,
    accents=[(164, 26, 12, "pop-acc-cyan"), (418, 22, 14, "pop-acc-blush"), (684, 34, 13, "pop-acc-cyan")],
)

SVG_TITLE_ENDING = render_pop_title_svg(
    [
        ("き",  58, 114, 98, -5.0, "pop-c1"), ("ょ", 136, 122, 72,  4.5, "pop-c3"),
        ("う", 214, 116, 86, -3.5, "pop-c2"), ("も", 304, 112, 90,  4.0, "pop-c1"),
        ("あ", 400, 109, 100, -5.0, "pop-c4"), ("り", 492, 117, 84,  3.5, "pop-c2"),
        ("が", 580, 112, 92, -3.5, "pop-c1"), ("と", 668, 117, 86,  4.0, "pop-c3"),
        ("う", 760, 111, 96,  5.5, "pop-c2"),
    ],
    width=845, height=152, font_family=JP_POP_FONT, dark_mode=False,
    accents=[(172, 26, 13, "pop-acc-cyan"), (448, 20, 15, "pop-acc-blush"), (812, 34, 14, "pop-acc-cyan")],
)

HTML = f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>DeepSeekMaid — Live Stream Feel Simulator &amp; Motion Graphics Showcase</title>
<link rel="preconnect" href="https://fonts.googleapis.com" />
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
<link href="https://fonts.googleapis.com/css2?family=Dela+Gothic+One&family=Fredoka:wght@600;700&family=M+PLUS+Rounded+1c:wght@700;800;900&display=swap" rel="stylesheet" />
<style>
  :root {{
    --ink: #172352;
    --navy: #22357E;
    --deep: #2342A8;
    --blue: #3672FF;
    --peri: #85B4FF;
    --cyan: #3CE6FF;
    --aqua: #96F2FF;
    --sky: #E0F2FF;
    --ivory: #FAFDFF;
    --white: #FFFFFF;
    --blush: #FF6BA9;
    --game-bg: #1E3894;
    --game-dot: #3CE6FF;
    --game-dot-op: 0.22;
    --pop-c1: #3672FF; --pop-c2: #FFFFFF; --pop-c3: #3CE6FF; --pop-c4: #FF78B4;
    --pop-l-ink: #172352; --pop-l-rim: #FFFFFF; --pop-l-shadow: #22357E;
    --pop-dc1: #FFFFFF; --pop-dc2: #3CE6FF; --pop-dc3: #85B8FF; --pop-dc4: #FF85BC;
    --pop-d-ink: #172352; --pop-d-rim: #FFFFFF; --pop-d-shadow: #0F1A45;
    --font-jp: 'M PLUS Rounded 1c', 'Hiragino Maru Gothic ProN', 'Yu Gothic UI', 'Meiryo', sans-serif;
    --font-pop: 'Dela Gothic One', 'M PLUS Rounded 1c', 'Yu Gothic UI', sans-serif;
    --font-en: 'Fredoka', 'M PLUS Rounded 1c', 'Arial Rounded MT Bold', 'Segoe UI', sans-serif;
  }}

  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 100%; height: 100%; overflow: hidden;
    font-family: var(--font-jp); color: var(--ink);
    background: #090f26; user-select: none;
  }}

  /* =========================================================
     SLIM CINEMA BROADCAST CHROME (Stage fills >82% viewport)
     ========================================================= */
  .sim-shell {{
    width: 100vw; height: 100vh;
    display: flex; flex-direction: column;
    background: radial-gradient(circle at 20% 0%, #172760 0%, #090f26 70%);
  }}

  .top-bar {{
    flex: 0 0 auto; min-height: 48px;
    background: rgba(250, 253, 255, 0.97);
    border-bottom: 3px solid var(--ink);
    display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap;
    padding: 5px 12px; gap: 7px; z-index: 200;
  }}
  .brand-row {{ display: flex; align-items: center; gap: 8px; flex-shrink: 0; }}
  .brand-whale {{ width: 32px; height: 20px; display: flex; align-items: center; }}
  .brand-name {{ font-weight: 900; font-size: 13.5px; color: var(--ink); line-height: 1.1; }}
  .brand-status {{
    font-family: var(--font-en); font-weight: 700; font-size: 10.5px; color: var(--blue);
    display: inline-flex; align-items: center; gap: 5px;
  }}
  .status-dot {{
    width: 7px; height: 7px; border-radius: 50%; background: #22C55E; display: inline-block;
  }}
  .status-dot.loading {{ background: #3672FF; animation: pulseLive 1s infinite; }}

  .pill-group {{
    display: flex; align-items: center; gap: 3px; flex-wrap: wrap;
    background: #E8F3FF; padding: 3px; border-radius: 10px;
    border: 2px solid var(--ink);
  }}
  .seg-btn {{
    font-family: var(--font-jp); font-weight: 800; font-size: 11px;
    padding: 4px 8px; border-radius: 7px; border: 1.5px solid transparent;
    background: transparent; color: var(--navy); cursor: pointer; white-space: nowrap;
    display: inline-flex; align-items: center; gap: 4px;
  }}
  .seg-btn:hover {{ background: rgba(255,255,255,0.85); }}
  .seg-btn.active {{
    background: var(--blue); color: var(--white); border-color: var(--ink);
    box-shadow: 0 2px 0 var(--ink);
  }}
  .seg-btn.theme-active {{
    background: var(--ink); color: var(--white); border-color: var(--ink);
  }}
  .swatch {{ width: 8px; height: 8px; border-radius: 50%; border: 1.5px solid rgba(255,255,255,0.85); display: inline-block; }}

  .ctrl-pill {{
    font-family: var(--font-jp); font-weight: 800; font-size: 11px;
    padding: 4px 10px; border-radius: 8px;
    border: 2px solid var(--ink); background: var(--white); color: var(--ink);
    cursor: pointer; box-shadow: 0 2px 0 var(--ink);
    display: inline-flex; align-items: center; gap: 5px; white-space: nowrap;
  }}
  .ctrl-pill:active {{ transform: translateY(1px); box-shadow: 0 1px 0 var(--ink); }}
  .ctrl-pill.on {{ background: var(--cyan); color: var(--ink); }}
  .ctrl-pill.blush {{ background: #FFE6F1; border-color: var(--ink); color: var(--ink); }}
  .ctrl-pill.blush:hover {{ background: #FFD0E6; }}
  .ctrl-pill.primary {{ background: var(--blue); color: var(--white); }}

  /* Bottom Interactive Viewer & Director Dock */
  .bottom-bar {{
    flex: 0 0 auto; min-height: 52px;
    background: rgba(13, 21, 51, 0.96);
    border-top: 2.5px solid rgba(60, 230, 255, 0.45);
    display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap;
    padding: 6px 12px; gap: 8px; z-index: 200;
  }}
  .viewer-chat-form {{
    display: flex; align-items: center; gap: 6px; flex: 1; min-width: 240px; max-width: 440px;
  }}
  .viewer-chat-input {{
    flex: 1; height: 34px; padding: 0 12px; border-radius: 9px;
    border: 2px solid rgba(60, 230, 255, 0.65); background: rgba(250, 253, 255, 0.96);
    font-family: var(--font-jp); font-weight: 700; font-size: 12.5px; color: var(--ink);
    outline: none; user-select: text;
  }}
  .viewer-chat-input:focus {{ border-color: var(--cyan); box-shadow: 0 0 0 3px rgba(60,230,255,0.28); }}
  .action-row {{ display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }}
  .reel-status-chip {{
    font-family: var(--font-en); font-weight: 700; font-size: 11px; color: var(--aqua);
    padding: 4px 10px; border-radius: 999px; border: 1.5px solid rgba(60,230,255,0.45);
    background: rgba(35, 66, 168, 0.45); white-space: nowrap;
  }}

  /* =========================================================
     1920x1080 SCALED BROADCAST STAGE
     ========================================================= */
  .stage-wrap {{
    flex: 1; display: flex; align-items: center; justify-content: center;
    padding: 10px 14px; overflow: hidden; position: relative;
  }}
  .stage-frame {{
    width: 1920px; height: 1080px; min-width: 1920px; min-height: 1080px;
    flex-shrink: 0; position: relative; overflow: hidden;
    transform-origin: center center;
    box-shadow: 0 24px 65px rgba(0, 0, 0, 0.62);
    border-radius: 8px; background: var(--ivory);
  }}
  .scene {{
    position: absolute; inset: 0; width: 1920px; height: 1080px;
    display: none; overflow: hidden;
  }}
  .scene.active {{ display: block; }}

  /* =========================================================
     REAL PERSISTENT 4K WEBGL2 LIVE2D ACTOR LAYER + FALLBACK
     (Closer, Bigger Authentic VTuber Streamer Framing!)
     ========================================================= */
  #liveActorSlot {{
    position: absolute; z-index: 25; pointer-events: none;
    overflow: visible;
    transition: opacity 0.25s ease;
  }}
  #liveActorSlot.hidden-actor {{ opacity: 0; pointer-events: none; }}
  #liveActorSlot.pos-waiting  {{ right: -30px; bottom: -10px; width: 860px;  height: 1090px; }}
  #liveActorSlot.pos-chatting {{ left: 155px;  bottom: -44px; width: 1180px; height: 1140px; }}
  #liveActorSlot.pos-gaming   {{ right: -44px; bottom: -42px; width: 615px;  height: 640px; }}
  #liveActorSlot.pos-brb      {{ right: -38px; bottom: -32px; width: 860px;  height: 1080px; }}
  #liveActorSlot.pos-ending   {{ right: -38px; bottom: -32px; width: 860px;  height: 1080px; }}

  /* Compact Voice & Gemini TTS Settings Popover */
  .voice-drawer {{
    position: fixed; top: 56px; right: 14px; width: 356px; z-index: 320;
    background: var(--ivory); border: 3px solid var(--ink); border-radius: 16px;
    box-shadow: 6px 6px 0 var(--ink); padding: 14px;
    display: none; flex-direction: column; gap: 10px;
  }}
  .voice-drawer.open {{ display: flex; }}
  .voice-drawer h4 {{
    font-size: 13px; font-weight: 900; color: var(--ink);
    border-bottom: 2px dashed var(--peri); padding-bottom: 6px;
    display: flex; align-items: center; justify-content: space-between;
  }}
  .v-row {{ display: flex; flex-direction: column; gap: 4px; }}
  .v-row label {{ font-size: 11px; font-weight: 800; color: var(--deep); }}
  .v-row input, .v-row select {{
    font-family: var(--font-jp); font-weight: 700; font-size: 12.5px;
    padding: 6px 9px; border: 2px solid var(--ink); border-radius: 8px;
    background: var(--white); color: var(--ink); user-select: text;
  }}
  .v-inline {{ display: flex; align-items: center; gap: 6px; }}
  .v-hint {{ font-size: 11px; font-weight: 700; color: var(--navy); line-height: 1.38; opacity: 0.88; }}

  #liveActorFrame {{
    width: 100%; height: 100%; border: none; background: transparent;
    display: block; opacity: 0; transition: opacity 0.35s ease;
    filter: drop-shadow(10px 10px 0 rgba(23, 35, 82, 0.22));
  }}
  #liveActorFrame.ready {{ opacity: 1; }}
  #fallbackSprite {{
    position: absolute; inset: 0; width: 100%; height: 100%;
    object-fit: contain; object-position: bottom center;
    filter: drop-shadow(10px 10px 0 rgba(23, 35, 82, 0.24));
    transition: opacity 0.35s ease, transform 0.22s cubic-bezier(0.22, 1.35, 0.36, 1);
  }}
  #fallbackSprite.hidden {{ opacity: 0; }}

  /* =========================================================
     HIGH-JUICE MOTION GRAPHICS LAYER (STINGER + PARTICLES + BURSTS)
     ========================================================= */
  #mgCanvas {{
    position: absolute; inset: 0; width: 1920px; height: 1080px;
    z-index: 90; pointer-events: none;
  }}

  /* Kinetic Spring-Pop Superchat / Follower Halftone Alert Ribbon (Left sky lane — zero overlap on close-up headdress!) */
  .alert-ribbon {{
    position: absolute; left: 325px; top: 158px; z-index: 68; max-width: 520px;
    transform: translate(-50%, -180px) scale(0.85) rotate(-1.6deg);
    opacity: 0; pointer-events: none;
    display: flex; align-items: center; gap: 15px;
    padding: 12px 24px 12px 16px;
    background: linear-gradient(100deg, #172352 0%, #2342A8 56%, #3672FF 100%);
    border: 4px solid var(--white);
    border-radius: 26px;
    box-shadow: 0 0 0 3.5px var(--ink), 8px 8px 0 rgba(23, 35, 82, 0.48);
    color: var(--white);
    transition: transform 0.48s cubic-bezier(0.22, 1.42, 0.36, 1), opacity 0.26s ease;
    overflow: hidden;
  }}
  .alert-ribbon::before {{
    content: ""; position: absolute; inset: 0; pointer-events: none;
    background-image: radial-gradient(circle, rgba(60,230,255,0.22) 2.2px, transparent 2.4px);
    background-size: 16px 16px;
  }}
  .alert-ribbon.show {{
    transform: translate(-50%, 0) scale(1) rotate(-1.2deg);
    opacity: 1;
  }}
  .alert-icon {{
    position: relative; z-index: 2; width: 54px; height: 54px; flex-shrink: 0;
    border-radius: 50%; background: var(--white); border: 3.5px solid var(--ink);
    display: flex; align-items: center; justify-content: center; color: var(--blush);
    animation: sparklePop 1.2s ease-in-out infinite;
  }}
  .alert-copy {{ position: relative; z-index: 2; display: flex; flex-direction: column; gap: 2px; }}
  .alert-kicker {{
    font-family: var(--font-en); font-weight: 700; font-size: 16px; letter-spacing: 2px;
    color: var(--cyan);
  }}
  .alert-main {{ font-weight: 900; font-size: 24px; line-height: 1.15; text-shadow: 2px 2px 0 var(--ink); }}
  .alert-msg {{ font-weight: 800; font-size: 16px; color: var(--sky); max-width: 380px; line-height: 1.3; }}

  /* Live On-Stream Broadcast Subtitle Dock (Sticker-Outlined Japanese + EN, ZERO heavy box!) */
  .subtitle-dock {{
    position: absolute; left: 48px; bottom: 178px; max-width: 1180px; z-index: 62;
    pointer-events: none; opacity: 0; transform: translateY(18px) scale(0.95);
    transition: opacity 0.22s ease, transform 0.32s cubic-bezier(0.22, 1.38, 0.36, 1);
    display: flex; flex-direction: column; align-items: flex-start; gap: 6px;
  }}
  .subtitle-dock.pos-center {{ left: 50%; bottom: 68px; transform: translate(-50%, 18px) scale(0.95); align-items: center; text-align: center; }}
  .subtitle-dock.pos-gaming {{ left: 60px; bottom: 268px; max-width: 1120px; }}
  .subtitle-dock.show {{ opacity: 1; transform: translateY(0) scale(1); }}
  .subtitle-dock.pos-center.show {{ opacity: 1; transform: translate(-50%, 0) scale(1); }}

  .sub-speaker {{
    display: inline-flex; align-items: center; gap: 8px;
    background: var(--ink); color: var(--cyan);
    padding: 4px 14px; border-radius: 999px; border: 2.5px solid var(--white);
    font-weight: 900; font-size: 15px; letter-spacing: 0.8px;
    box-shadow: 3px 3px 0 rgba(23,35,82,0.45);
  }}
  .sub-jp {{
    font-weight: 900; font-size: 33px; line-height: 1.22; color: var(--white);
    -webkit-text-stroke: 7.5px var(--ink); paint-order: stroke fill;
    filter: drop-shadow(0 5px 0 rgba(23, 35, 82, 0.55));
  }}
  .sub-en {{
    font-family: var(--font-en); font-weight: 700; font-size: 20px; color: var(--aqua);
    background: rgba(23, 35, 82, 0.82); padding: 4px 16px; border-radius: 999px;
    border: 2px solid rgba(60, 230, 255, 0.55);
  }}

  /* Live Mic Activity Pill (top-center subtle indicator when DeepSeekMaid speaks) */
  .mic-live-badge {{
    position: absolute; left: 48px; top: 108px; z-index: 55; pointer-events: none;
    display: inline-flex; align-items: center; gap: 9px;
    opacity: 0; transform: translateY(-6px); transition: opacity 0.2s, transform 0.2s;
    font-family: var(--font-en); font-weight: 700; font-size: 15px; color: var(--white);
    background: rgba(23, 35, 82, 0.84); border: 2.5px solid var(--cyan); border-radius: 999px;
    padding: 5px 14px;
  }}
  .mic-live-badge.speaking {{ opacity: 1; transform: translateY(0); }}
  .mic-vu {{ width: 64px; height: 9px; border-radius: 999px; background: rgba(255,255,255,0.2); overflow: hidden; }}
  .mic-vu-fill {{ height: 100%; width: 20%; background: linear-gradient(90deg, #3CE6FF, #FF6BA9); transition: width 0.06s linear; }}

  /* Subtle one-click audio unlock prompt (only shown if browser blocks autoplay before user click) */
  .audio-unlock-pill {{
    position: absolute; left: 50%; top: 62px; transform: translateX(-50%); z-index: 95;
    display: none; align-items: center; gap: 10px; cursor: pointer;
    background: var(--ink); color: var(--white); border: 3.5px solid var(--cyan);
    border-radius: 999px; padding: 10px 24px;
    font-family: var(--font-jp); font-weight: 900; font-size: 20px;
    box-shadow: 0 8px 28px rgba(10, 18, 52, 0.55);
  }}
  .audio-unlock-pill.show {{ display: inline-flex; }}

  /* =========================================================
     SHARED SIGNATURE HALFTONE, SUNBURST, LACE & BUBBLES
     ========================================================= */
  .halftone-light {{
    background-image: radial-gradient(circle, rgba(54,114,255,0.16) 2.6px, transparent 2.8px);
    background-size: 22px 22px; animation: driftHalftone 18s linear infinite;
  }}
  .halftone-cobalt {{
    background-image: radial-gradient(circle, rgba(23,35,82,0.20) 3.2px, transparent 3.4px);
    background-size: 20px 20px; animation: driftHalftoneRev 20s linear infinite;
  }}
  .halftone-cyan {{
    background-image: radial-gradient(circle, rgba(60,230,255,0.20) 2.8px, transparent 3px);
    background-size: 24px 24px; animation: driftHalftone 22s linear infinite;
  }}
  @keyframes driftHalftone {{ from {{ background-position: 0 0; }} to {{ background-position: 110px 110px; }} }}
  @keyframes driftHalftoneRev {{ from {{ background-position: 0 0; }} to {{ background-position: -100px 100px; }} }}

  .sunburst-spin {{
    position: absolute; width: 2400px; height: 2400px;
    background: repeating-conic-gradient(from 0deg, rgba(255,255,255,0.11) 0deg 10deg, transparent 10deg 20deg);
    animation: spinSlow 46s linear infinite; pointer-events: none;
  }}
  @keyframes spinSlow {{ from {{ transform: rotate(0deg); }} to {{ transform: rotate(360deg); }} }}

  .lace-bar-top {{
    position: absolute; left: 0; right: 0; top: 0; height: 44px; z-index: 35; pointer-events: none;
    background: radial-gradient(circle at 22px 22px, var(--ivory) 19px, var(--ink) 19.6px, var(--ink) 22.8px, transparent 23.4px) 0 0 / 44px 44px repeat-x;
  }}
  .lace-bar-top::before {{
    content: ""; position: absolute; left: 0; right: 0; top: 0; height: 22px;
    background: var(--ivory); border-top: 6px solid var(--blue); border-bottom: 2px dashed rgba(54,114,255,0.40);
  }}
  .lace-bar-bottom {{
    position: absolute; left: 0; right: 0; bottom: 0; height: 44px; z-index: 35; pointer-events: none;
    background: radial-gradient(circle at 22px 22px, var(--ivory) 19px, var(--ink) 19.6px, var(--ink) 22.8px, transparent 23.4px) 0 0 / 44px 44px repeat-x;
  }}
  .lace-bar-bottom::after {{
    content: ""; position: absolute; left: 0; right: 0; bottom: 0; height: 22px;
    background: var(--ivory); border-bottom: 6px solid var(--blue); border-top: 2px dashed rgba(54,114,255,0.40);
  }}

  .bubble-layer {{ position: absolute; inset: 0; pointer-events: none; overflow: hidden; z-index: 12; }}
  .bubble {{
    position: absolute; border-radius: 50%; border: 2.5px solid rgba(255,255,255,0.82);
    background: radial-gradient(circle at 30% 28%, rgba(255,255,255,0.72) 0%, rgba(150,242,255,0.20) 55%, rgba(54,114,255,0.06) 100%);
    animation: riseBubble var(--dur, 11s) ease-in-out infinite; animation-delay: var(--del, 0s); bottom: -80px;
  }}
  @keyframes riseBubble {{
    0%   {{ transform: translate(0, 0) scale(0.85); opacity: 0; }}
    12%  {{ opacity: 0.82; }}
    50%  {{ transform: translate(20px, -560px) scale(1.0); opacity: 0.72; }}
    88%  {{ opacity: 0.60; }}
    100% {{ transform: translate(-14px, -1180px) scale(1.1); opacity: 0; }}
  }}
  .sparkle-el {{ position: absolute; pointer-events: none; z-index: 28; animation: sparklePop 2.8s ease-in-out infinite; }}
  @keyframes sparklePop {{ 0%, 100% {{ transform: scale(0.92) rotate(0deg); }} 50% {{ transform: scale(1.12) rotate(12deg); }} }}
  .live-dot {{
    width: 13px; height: 13px; border-radius: 50%; display: inline-block; flex-shrink: 0;
    background: var(--blush); border: 2px solid var(--white); animation: pulseLive 1.4s ease-in-out infinite;
  }}
  @keyframes pulseLive {{ 0%, 100% {{ transform: scale(1); opacity: 1; }} 50% {{ transform: scale(1.28); opacity: 0.70; }} }}

  .eq-bars {{ display: inline-flex; align-items: flex-end; gap: 4px; height: 22px; }}
  .eq-bars span {{ width: 4.5px; border-radius: 3px; background: var(--blue); animation: eqBounce 0.42s ease-in-out infinite alternate; }}
  .eq-bars.light span {{ background: var(--cyan); }}
  .eq-bars span:nth-child(1) {{ height: 9px; animation-delay: 0.0s; }}
  .eq-bars span:nth-child(2) {{ height: 20px; animation-delay: 0.1s; background: var(--cyan); }}
  .eq-bars span:nth-child(3) {{ height: 14px; animation-delay: 0.2s; }}
  .eq-bars span:nth-child(4) {{ height: 22px; animation-delay: 0.06s; background: var(--cyan); }}
  .eq-bars span:nth-child(5) {{ height: 11px; animation-delay: 0.16s; }}
  @keyframes eqBounce {{ from {{ transform: scaleY(0.35); transform-origin: bottom; }} to {{ transform: scaleY(1.0); transform-origin: bottom; }} }}

  .ticker-ribbon {{
    position: absolute; left: 0; right: 0; bottom: 0; height: 48px; z-index: 40;
    background: var(--ink); color: var(--white); border-top: 3.5px solid var(--cyan);
    display: flex; align-items: center; overflow: hidden;
  }}
  .ticker-track {{
    display: flex; white-space: nowrap; gap: 48px;
    font-weight: 900; font-size: 19px; letter-spacing: 1.5px; animation: marqueeScroll 24s linear infinite;
  }}
  .ticker-dot {{ color: var(--cyan); }}
  @keyframes marqueeScroll {{ from {{ transform: translateX(0); }} to {{ transform: translateX(-50%); }} }}

  /* =========================================================
     ALL 6 OPEN-CANVAS SCENES
     ========================================================= */
  #scene-waiting, #scene-ending {{ background: var(--ivory); }}
  .wait-left-bg {{ position: absolute; inset: 0; background: linear-gradient(180deg, #FAFDFF 0%, #E6F3FF 100%); }}
  .wait-right-panel, .end-right-panel {{
    position: absolute; top: 0; right: 0; bottom: 0; width: 830px;
    background: linear-gradient(155deg, #3672FF 0%, #2342A8 100%);
    clip-path: polygon(96px 0, 100% 0, 100% 100%, 0 100%); overflow: hidden; z-index: 5;
  }}
  .wait-divider-line {{
    position: absolute; top: -20px; bottom: -20px; right: 732px; width: 12px;
    background: var(--cyan); border-left: 3.5px solid var(--ink); border-right: 3.5px solid var(--ink);
    transform: skewX(-5deg); z-index: 15;
  }}
  .wait-open-stack {{
    position: absolute; left: 90px; top: 118px; width: 930px; z-index: 22;
    display: flex; flex-direction: column; gap: 20px;
  }}
  .open-eyebrow {{ display: inline-flex; align-items: center; gap: 14px; font-weight: 900; font-size: 23px; color: var(--navy); letter-spacing: 1px; }}
  .open-sub-slash {{
    display: inline-flex; align-items: center; gap: 14px; align-self: flex-start; margin-top: -8px;
    font-family: var(--font-en); font-weight: 700; font-size: 38px; letter-spacing: 4px;
    color: var(--ink); border-bottom: 7px solid var(--cyan); padding-bottom: 4px;
  }}
  .wait-clock-open {{ margin-top: 18px; display: flex; flex-direction: column; gap: 14px; }}
  .wait-clock-row {{ display: flex; align-items: center; gap: 30px; }}
  .wait-clock-digits {{
    font-family: var(--font-en); font-weight: 700; font-size: 152px; line-height: 0.9;
    color: var(--ink); letter-spacing: 5px; text-shadow: 7px 7px 0 var(--aqua);
    transition: transform 0.14s cubic-bezier(0.22, 1.5, 0.36, 1);
  }}
  .wait-clock-digits.tick-pop {{ transform: scale(1.07); }}
  .wait-clock-caption {{ display: flex; flex-direction: column; gap: 6px; }}
  .wait-clock-lbl {{ display: inline-flex; align-items: center; gap: 10px; font-weight: 900; font-size: 23px; color: var(--blue); }}
  .wait-clock-sub {{ font-family: var(--font-en); font-weight: 700; font-size: 18px; color: var(--navy); letter-spacing: 2px; opacity: 0.78; }}
  .wait-topic-open {{
    font-weight: 900; font-size: 30px; color: var(--ink); line-height: 1.3;
    border-left: 7px solid var(--blue); padding-left: 16px; margin-top: 4px; max-width: 820px;
  }}
  .whale-track {{
    width: 800px; height: 24px; border-radius: 999px; background: rgba(54,114,255,0.16);
    border: 3.5px solid var(--ink); position: relative; margin-top: 14px;
  }}
  .whale-fill {{
    height: 100%; width: 64%; border-radius: 999px;
    background: repeating-linear-gradient(-55deg, #3672FF 0px, #3672FF 14px, #3CE6FF 14px, #3CE6FF 28px);
    background-size: 40px 40px; animation: candySlide 1.3s linear infinite; transition: width 0.35s ease;
  }}
  @keyframes candySlide {{ from {{ background-position: 0 0; }} to {{ background-position: 40px 0; }} }}
  .whale-rider {{
    position: absolute; top: -32px; left: 64%; transform: translateX(-50%); width: 86px; height: 52px;
    animation: whaleSwim 1.8s ease-in-out infinite; transition: left 0.35s ease;
  }}
  @keyframes whaleSwim {{ 0%, 100% {{ transform: translateX(-50%) translateY(0) rotate(-3deg); }} 50% {{ transform: translateX(-50%) translateY(-6px) rotate(4deg); }} }}
  .wait-meta-open {{
    margin-top: 24px; width: 800px; border-top: 2.5px dashed rgba(35,66,168,0.35); padding-top: 20px;
    display: flex; align-items: center; justify-content: space-between; gap: 24px;
  }}
  .open-bgm {{ display: inline-flex; align-items: center; gap: 12px; font-weight: 900; font-size: 21px; color: var(--ink); }}
  .open-handle {{ font-family: var(--font-en); font-weight: 700; font-size: 25px; color: var(--blue); }}
  .poster-watermark {{ position: absolute; left: 48px; bottom: 54px; width: 420px; opacity: 0.08; pointer-events: none; z-index: 3; transform: rotate(-6deg); }}

  /* Scene 2: Loading */
  #scene-loading {{ background: radial-gradient(circle at 50% 45%, #3672FF 0%, #2342A8 62%, #172352 100%); }}
  .load-open-center {{ position: absolute; inset: 0; z-index: 24; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 14px; padding-top: 24px; }}
  .load-hero-row {{ display: flex; align-items: center; gap: 30px; }}
  .load-whale-orbit {{ width: 154px; height: 94px; animation: whaleBobCenter 1.8s ease-in-out infinite; filter: drop-shadow(6px 6px 0 rgba(23,35,82,0.38)); }}
  @keyframes whaleBobCenter {{ 0%, 100% {{ transform: translateY(-5px) rotate(-5deg); }} 50% {{ transform: translateY(8px) rotate(5deg); }} }}
  .load-jp-open {{ font-weight: 900; font-size: 32px; color: var(--white); letter-spacing: 3px; text-shadow: 0 4px 0 var(--ink); }}
  .load-bar-stage {{ position: relative; width: 960px; margin-top: 86px; }}
  .load-chibi-peek {{ position: absolute; right: 16px; bottom: 26px; width: 204px; z-index: 1; pointer-events: none; animation: chibiPeek 2.4s ease-in-out infinite; filter: drop-shadow(8px 6px 0 rgba(23,35,82,0.38)); }}
  @keyframes chibiPeek {{ 0%, 100% {{ transform: translateY(0) rotate(-2deg); }} 50% {{ transform: translateY(-9px) rotate(2deg); }} }}
  .load-bar-open {{ position: relative; z-index: 3; width: 960px; height: 34px; border-radius: 999px; background: #172352; border: 4.5px solid var(--white); padding: 4px; box-shadow: 0 9px 0 rgba(23,35,82,0.42); }}
  .load-bar-fill {{ height: 100%; border-radius: 999px; width: 76%; background: repeating-linear-gradient(-55deg, #3CE6FF 0px, #3CE6FF 18px, #FAFDFF 18px, #FAFDFF 36px); background-size: 51px 51px; animation: candySlide 1.0s linear infinite; transition: width 0.16s linear; }}
  .load-sub-row {{ width: 960px; display: flex; align-items: center; justify-content: space-between; margin-top: 8px; color: var(--sky); font-weight: 800; font-size: 23px; text-shadow: 0 2px 0 var(--ink); }}
  .load-pct-open {{ font-family: var(--font-en); font-weight: 700; font-size: 40px; color: var(--cyan); text-shadow: 3px 3px 0 var(--ink); }}

  /* Scene 3: Just Chatting */
  #scene-chatting {{ background: linear-gradient(170deg, #EEF7FF 0%, #D7EEFF 52%, #BADFFF 100%); }}
  .chat-ocean-waves {{ position: absolute; left: 0; right: 0; bottom: 0; height: 220px; z-index: 4; pointer-events: none; }}
  .chat-right-wash {{ position: absolute; right: 0; top: 0; bottom: 0; width: 640px; z-index: 10; pointer-events: none; background: linear-gradient(90deg, rgba(250,253,255,0) 0%, rgba(250,253,255,0.62) 22%, rgba(250,253,255,0.80) 100%); }}
  .chat-topbar-open {{ position: absolute; left: 52px; top: 62px; z-index: 30; display: flex; align-items: center; gap: 18px; }}
  .chat-live-open {{ display: inline-flex; align-items: center; gap: 10px; font-weight: 900; font-size: 26px; color: var(--ink); letter-spacing: 1px; text-shadow: -2px -2px 0 #FAFDFF, 2px -2px 0 #FAFDFF, -2px 2px 0 #FAFDFF, 2px 2px 0 #FAFDFF; }}
  .chat-sep-slash {{ color: var(--blue); font-weight: 900; font-size: 24px; }}
  .chat-clock-open {{ font-family: var(--font-en); font-weight: 700; font-size: 24px; color: var(--deep); text-shadow: -2px -2px 0 #FAFDFF, 2px -2px 0 #FAFDFF, -2px 2px 0 #FAFDFF, 2px 2px 0 #FAFDFF; }}
  .viewer-count-pill {{
    display: inline-flex; align-items: center; gap: 7px; font-family: var(--font-en); font-weight: 700; font-size: 19px;
    color: var(--white); background: var(--ink); padding: 3px 13px; border-radius: 999px;
  }}
  .chat-topic-open {{
    position: absolute; left: 50px; bottom: 42px; max-width: 530px; z-index: 32;
    border-left: 7px solid var(--blue); padding-left: 16px; display: flex; flex-direction: column; gap: 4px;
    text-shadow: -2px -2px 0 #FAFDFF, 2px -2px 0 #FAFDFF, -2px 2px 0 #FAFDFF, 2px 2px 0 #FAFDFF, 0 4px 10px rgba(250,253,255,0.92);
  }}
  .chat-topic-eyebrow {{ font-family: var(--font-en); font-weight: 700; font-size: 14px; color: var(--blue); letter-spacing: 1.5px; }}
  .chat-topic-line {{ font-weight: 900; font-size: 24px; color: var(--ink); line-height: 1.25; }}
  .chat-bgm-subtle {{ display: inline-flex; align-items: center; gap: 10px; margin-top: 4px; font-weight: 800; font-size: 16px; color: var(--navy); }}

  .chat-rail {{
    position: absolute; right: 44px; top: 64px; bottom: 42px; width: 540px; z-index: 30;
    display: flex; flex-direction: column; background: transparent;
    border-left: 3px dashed rgba(54,114,255,0.28); padding-left: 22px; overflow: visible;
  }}
  .chat-rail-hdr {{
    height: 58px; flex: 0 0 58px; background: linear-gradient(90deg, #2342A8 0%, #3672FF 100%);
    border-radius: 16px 16px 0 0; border-top: 4px solid var(--ink); border-left: 3px solid var(--ink); border-right: 3px solid var(--ink);
    padding: 0 22px; display: flex; align-items: center; justify-content: space-between;
    color: var(--white); font-weight: 900; font-size: 21px;
  }}
  .chat-lace-strip {{
    height: 15px; flex: 0 0 15px;
    background: radial-gradient(circle at 14px 3px, var(--ivory) 10px, var(--ink) 10.5px, var(--ink) 12.8px, transparent 13.4px) 0 0 / 28px 15px repeat-x;
  }}
  .chat-feed {{
    flex: 1; padding: 20px 10px 12px 6px;
    display: flex; flex-direction: column; justify-content: flex-end; gap: 18px; overflow: hidden;
  }}
  .chat-line {{
    display: flex; flex-direction: column; gap: 2px;
    animation: msgSpring 0.36s cubic-bezier(0.22, 1.4, 0.36, 1);
  }}
  @keyframes msgSpring {{
    0%   {{ transform: translateY(22px) scale(0.94); opacity: 0; }}
    65%  {{ transform: translateY(-3px) scale(1.02); opacity: 1; }}
    100% {{ transform: translateY(0) scale(1); opacity: 1; }}
  }}
  .chat-line.super {{
    background: rgba(60, 230, 255, 0.26); border-left: 5px solid var(--blue);
    border-radius: 0 14px 14px 0; padding: 10px 14px;
  }}
  .chat-line.you {{
    background: rgba(255, 107, 169, 0.16); border-left: 5px solid var(--blush);
    border-radius: 0 14px 14px 0; padding: 8px 12px;
  }}
  .chat-author {{ display: inline-flex; align-items: center; gap: 7px; font-size: 15px; font-weight: 900; color: var(--blue); }}
  .chat-badge-tag {{ font-family: var(--font-en); font-size: 11px; font-weight: 700; background: var(--ink); color: var(--cyan); padding: 1px 8px; border-radius: 999px; }}
  .chat-badge-tag.you {{ background: var(--blush); color: var(--white); }}
  .chat-text {{ font-size: 19px; font-weight: 800; color: var(--ink); line-height: 1.38; }}

  /* Scene 4: Gaming + Live 60fps ABYSSAL DODGE DX Canvas inside exact 1408x792 Cutout! */
  #scene-gaming {{ background: transparent; }}
  .game-surround-svg {{ position: absolute; inset: 0; width: 1920px; height: 1080px; pointer-events: none; z-index: 4; }}
  #gameSimCanvas {{
    position: absolute; left: 36px; top: 36px; width: 1408px; height: 792px; z-index: 2;
    border-radius: 14px; display: block; background: #0c173d;
  }}
  .game-bezel {{
    position: absolute; left: 32px; top: 32px; width: 1416px; height: 800px; z-index: 20;
    border: 5px solid var(--ink); border-radius: 18px;
    box-shadow: 0 0 0 3.5px var(--cyan) inset, 8px 8px 0 rgba(23,35,82,0.55); pointer-events: none;
  }}
  .game-chat-open {{ position: absolute; right: 32px; top: 34px; width: 416px; height: 430px; z-index: 24; display: flex; flex-direction: column; }}
  .game-chat-hdr {{
    display: flex; align-items: center; justify-content: space-between; padding-bottom: 10px;
    border-bottom: 3px solid var(--cyan); color: var(--white); font-weight: 900; font-size: 21px; letter-spacing: 1px;
  }}
  .game-chat-feed {{ flex: 1; padding-top: 14px; display: flex; flex-direction: column; justify-content: flex-end; gap: 14px; overflow: hidden; }}
  .game-chat-feed .chat-author {{ color: var(--cyan); font-size: 15px; }}
  .game-chat-feed .chat-text {{ color: var(--white); font-size: 18px; font-weight: 800; line-height: 1.35; text-shadow: 0 2px 0 rgba(23,35,82,0.72); }}
  .game-chat-feed .chat-line.super {{ background: rgba(60,230,255,0.22); border-left: 4.5px solid var(--cyan); padding: 9px 13px; }}
  .game-footer-open {{
    position: absolute; left: 40px; bottom: 38px; width: 1320px; height: 172px; z-index: 24;
    display: flex; align-items: center; justify-content: space-between; gap: 28px; color: var(--white);
  }}
  .game-footer-left {{ display: flex; flex-direction: column; gap: 8px; }}
  .game-footer-kicker {{ display: inline-flex; align-items: center; gap: 12px; font-weight: 900; font-size: 18px; color: var(--aqua); letter-spacing: 1px; }}
  .game-title-open {{ font-weight: 900; font-size: 40px; color: var(--white); line-height: 1.1; text-shadow: 4px 4px 0 var(--ink); }}
  .game-footer-right {{ display: flex; flex-direction: column; align-items: flex-end; gap: 10px; }}
  .game-bgm-open {{ display: inline-flex; align-items: center; gap: 12px; font-weight: 800; font-size: 19px; color: var(--sky); }}
  .game-meta-open {{ font-family: var(--font-en); font-weight: 700; font-size: 21px; color: var(--cyan); }}

  /* Scene 5: BRB */
  #scene-brb {{ background: linear-gradient(160deg, #172352 0%, #22357E 48%, #2E5CD6 100%); }}
  .brb-waves {{ position: absolute; left: 0; right: 0; bottom: 0; height: 260px; z-index: 6; pointer-events: none; }}
  .brb-open-left {{ position: absolute; left: 108px; top: 195px; width: 1020px; z-index: 22; display: flex; flex-direction: column; gap: 20px; }}
  .brb-eyebrow {{ display: inline-flex; align-items: center; gap: 14px; font-weight: 900; font-size: 24px; color: var(--aqua); letter-spacing: 1.5px; }}
  .brb-hero-row {{ display: flex; align-items: center; gap: 28px; }}
  .brb-teacup-free {{ width: 138px; flex-shrink: 0; filter: drop-shadow(6px 6px 0 rgba(23,35,82,0.5)); animation: whaleBobCenter 3.2s ease-in-out infinite; }}
  .brb-en-slash {{ font-family: var(--font-en); font-weight: 700; font-size: 40px; letter-spacing: 5px; color: var(--cyan); text-shadow: 4px 4px 0 var(--ink); border-bottom: 6px solid rgba(60,230,255,0.55); align-self: flex-start; padding-bottom: 4px; }}
  .brb-sub-open {{ margin-top: 12px; font-weight: 800; font-size: 28px; color: var(--sky); text-shadow: 0 2px 0 var(--ink); }}
  .brb-bgm-open {{ margin-top: 16px; width: 740px; border-top: 2.5px dashed rgba(150,242,255,0.35); padding-top: 18px; display: flex; align-items: center; gap: 14px; font-weight: 800; font-size: 21px; color: var(--aqua); text-shadow: 0 2px 0 var(--ink); }}

  /* Scene 6: Ending */
  .end-open-left {{ position: absolute; left: 92px; top: 126px; width: 960px; z-index: 22; display: flex; flex-direction: column; gap: 20px; }}
  .end-en-slash {{ display: inline-flex; align-items: center; gap: 14px; align-self: flex-start; font-family: var(--font-en); font-weight: 700; font-size: 36px; letter-spacing: 4px; color: var(--blue); border-bottom: 7px solid var(--cyan); padding-bottom: 4px; }}
  .end-msg-open {{ font-size: 28px; font-weight: 900; color: var(--ink); margin-top: 6px; }}
  .end-info-list {{ margin-top: 26px; width: 780px; border-top: 2.5px dashed rgba(35,66,168,0.35); padding-top: 26px; display: flex; flex-direction: column; gap: 22px; }}
  .end-info-row {{ display: flex; align-items: baseline; gap: 26px; }}
  .end-info-k {{ width: 210px; flex-shrink: 0; font-family: var(--font-en); font-weight: 700; font-size: 20px; color: var(--blue); letter-spacing: 1.4px; }}
  .end-info-v {{ font-weight: 900; font-size: 30px; color: var(--ink); }}

  /* =========================================================
     MULTI-COLOR POP-LOGO CLASSES & 4-VARIANT THEME ENGINE
     ========================================================= */
  .pop-l-shadow {{ fill: var(--pop-l-shadow); stroke: var(--pop-l-shadow); }}
  .pop-l-rim    {{ fill: var(--pop-l-rim);    stroke: var(--pop-l-rim); }}
  .pop-l-ink    {{ fill: var(--pop-l-ink);    stroke: var(--pop-l-ink); }}
  .pop-d-shadow {{ fill: var(--pop-d-shadow); stroke: var(--pop-d-shadow); }}
  .pop-d-rim    {{ fill: var(--pop-d-rim);    stroke: var(--pop-d-rim); }}
  .pop-d-ink    {{ fill: var(--pop-d-ink);    stroke: var(--pop-d-ink); }}
  .pop-c1  {{ fill: var(--pop-c1); }}  .pop-c2  {{ fill: var(--pop-c2); }}
  .pop-c3  {{ fill: var(--pop-c3); }}  .pop-c4  {{ fill: var(--pop-c4); }}
  .pop-dc1 {{ fill: var(--pop-dc1); }} .pop-dc2 {{ fill: var(--pop-dc2); }}
  .pop-dc3 {{ fill: var(--pop-dc3); }} .pop-dc4 {{ fill: var(--pop-dc4); }}
  .pop-acc-cyan  {{ fill: var(--cyan);  stroke: var(--ink); }}
  .pop-acc-blush {{ fill: var(--blush); stroke: var(--ink); }}
  .pop-acc-white {{ fill: #FFFFFF;      stroke: var(--ink); }}

  .theme-only-midnight, .theme-only-pastel, .theme-only-manga {{ display: none; pointer-events: none; }}
  body[data-theme="midnight"] .theme-only-midnight {{ display: block; }}
  body[data-theme="pastel"]   .theme-only-pastel   {{ display: block; }}
  body[data-theme="manga"]    .theme-only-manga    {{ display: block; }}

  .tategaki-rail {{ position: absolute; left: 26px; top: 82px; bottom: 72px; z-index: 16; writing-mode: vertical-rl; text-orientation: upright; font-weight: 900; font-size: 20px; letter-spacing: 8px; color: rgba(150,242,255,0.34); border-right: 1.5px solid rgba(60,230,255,0.28); padding-right: 10px; }}
  .sonar-rings {{ position: absolute; right: 70px; top: 150px; width: 690px; height: 690px; z-index: 8; border-radius: 50%; border: 2px solid rgba(60,230,255,0.28); box-shadow: 0 0 0 65px rgba(60,230,255,0.03), 0 0 0 67px rgba(60,230,255,0.16), 0 0 0 155px rgba(60,230,255,0.02), 0 0 0 157px rgba(150,242,255,0.10), inset 0 0 80px rgba(60,230,255,0.14); }}
  .sonar-rings-center {{ position: absolute; left: 50%; top: 50%; width: 760px; height: 760px; margin: -380px 0 0 -380px; z-index: 6; border-radius: 50%; border: 2.5px dashed rgba(60,230,255,0.30); box-shadow: 0 0 0 120px rgba(60,230,255,0.02), 0 0 0 122px rgba(150,242,255,0.16); animation: spinSlow 55s linear infinite; }}
  .pastel-cloud-divider {{ position: absolute; top: 0; bottom: 0; right: 705px; width: 150px; z-index: 16; }}
  .pastel-gingham {{ position: absolute; inset: 0; z-index: 1; opacity: 0.36; background-image: linear-gradient(90deg, rgba(145,190,255,0.22) 50%, transparent 50%), linear-gradient(rgba(145,190,255,0.22) 50%, transparent 50%); background-size: 44px 44px; }}
  .manga-speedlines {{ position: absolute; left: 50%; top: 50%; width: 2500px; height: 2500px; margin: -1250px 0 0 -1250px; z-index: 4; background: repeating-conic-gradient(from 0deg, rgba(54,114,255,0.12) 0deg 1.4deg, transparent 1.4deg 6.5deg, rgba(60,230,255,0.14) 6.5deg 7.4deg, transparent 7.4deg 14deg); mask-image: radial-gradient(circle, transparent 24%, black 58%); -webkit-mask-image: radial-gradient(circle, transparent 24%, black 58%); animation: spinSlow 60s linear infinite; }}
  .manga-mega-type {{ position: absolute; left: 48px; bottom: 64px; z-index: 6; font-family: var(--font-en); font-weight: 700; font-size: 185px; line-height: 0.85; letter-spacing: 8px; color: transparent; -webkit-text-stroke: 3.5px rgba(36,91,255,0.18); transform: rotate(-3deg); white-space: nowrap; }}
  .manga-sfx-tag {{ position: absolute; z-index: 26; font-family: var(--font-pop); font-size: 30px; font-weight: 900; letter-spacing: 2px; color: #FFFFFF; background: #FF549F; padding: 5px 18px; border: 4px solid #0E173B; box-shadow: 5px 5px 0 #0E173B; transform: rotate(-7deg); }}
  .manga-sfx-tag.cyan {{ background: #00DCFF; color: #0E173B; transform: rotate(5deg); }}
  .manga-crop-ticks {{ position: absolute; left: 22px; top: 22px; width: 1436px; height: 820px; z-index: 22; background: linear-gradient(#00DCFF,#00DCFF) 0 0/34px 5px no-repeat, linear-gradient(#00DCFF,#00DCFF) 0 0/5px 34px no-repeat, linear-gradient(#00DCFF,#00DCFF) 100% 0/34px 5px no-repeat, linear-gradient(#00DCFF,#00DCFF) 100% 0/5px 34px no-repeat, linear-gradient(#00DCFF,#00DCFF) 0 100%/34px 5px no-repeat, linear-gradient(#00DCFF,#00DCFF) 0 100%/5px 34px no-repeat, linear-gradient(#00DCFF,#00DCFF) 100% 100%/34px 5px no-repeat, linear-gradient(#00DCFF,#00DCFF) 100% 100%/5px 34px no-repeat; }}

  /* Midnight Abyss Theme */
  body[data-theme="midnight"] {{
    --game-bg: #0A1333; --game-dot: #3CE6FF; --game-dot-op: 0.24;
    --pop-c1: #3CE6FF; --pop-c2: #FAFDFF; --pop-c3: #7EB3FF; --pop-c4: #FF85BC;
    --pop-l-ink: #070E28; --pop-l-rim: #3CE6FF; --pop-l-shadow: #04081A;
    --pop-d-ink: #070E28; --pop-d-rim: #3CE6FF; --pop-d-shadow: #04081A;
  }}
  body[data-theme="midnight"] .stage-frame {{ background: #080E26; }}
  body[data-theme="midnight"] #scene-waiting, body[data-theme="midnight"] #scene-ending {{ background: radial-gradient(circle at 24% 32%, #172E73 0%, #0C1740 56%, #070D24 100%); }}
  body[data-theme="midnight"] .wait-left-bg {{ background-color: transparent; }}
  body[data-theme="midnight"] .halftone-light {{ background-image: radial-gradient(circle, rgba(60,230,255,0.20) 2.2px, transparent 2.4px); background-size: 24px 24px; }}
  body[data-theme="midnight"] .wait-right-panel, body[data-theme="midnight"] .end-right-panel {{ background: linear-gradient(155deg, #132A73 0%, #0A1642 60%, #060C24 100%); }}
  body[data-theme="midnight"] .sunburst-spin {{ opacity: 0.35; }}
  body[data-theme="midnight"] .wait-divider-line {{ background: #3CE6FF; border-color: #080E26; box-shadow: 0 0 24px rgba(60,230,255,0.65); }}
  body[data-theme="midnight"] .lace-bar-top, body[data-theme="midnight"] .lace-bar-bottom {{ background: radial-gradient(circle at 22px 22px, #122154 19px, #3CE6FF 19.6px, #3CE6FF 22px, transparent 22.8px) 0 0 / 44px 44px repeat-x; }}
  body[data-theme="midnight"] .lace-bar-top::before, body[data-theme="midnight"] .lace-bar-bottom::after {{ background: #122154; border-color: #3CE6FF; }}
  body[data-theme="midnight"] .wait-open-stack, body[data-theme="midnight"] .end-open-left {{ left: 108px; }}
  body[data-theme="midnight"] .open-eyebrow {{ color: var(--aqua); }}
  body[data-theme="midnight"] .open-sub-slash {{ color: var(--white); border-bottom-color: var(--cyan); }}
  body[data-theme="midnight"] .wait-clock-digits {{ color: var(--white); text-shadow: 0 0 26px rgba(60,230,255,0.55), 5px 5px 0 #1B3B96; }}
  body[data-theme="midnight"] .wait-clock-lbl, body[data-theme="midnight"] .open-handle, body[data-theme="midnight"] .end-info-k {{ color: var(--cyan); }}
  body[data-theme="midnight"] .wait-clock-sub {{ color: var(--peri); }}
  body[data-theme="midnight"] .wait-topic-open {{ color: var(--ivory); border-left-color: var(--cyan); }}
  body[data-theme="midnight"] .whale-track {{ background: rgba(60,230,255,0.12); border-color: var(--cyan); }}
  body[data-theme="midnight"] .open-bgm, body[data-theme="midnight"] .end-msg-open, body[data-theme="midnight"] .end-info-v {{ color: var(--white); }}
  body[data-theme="midnight"] .open-bgm svg {{ color: var(--cyan); }}
  body[data-theme="midnight"] .end-en-slash {{ color: var(--cyan); }}
  body[data-theme="midnight"] #scene-loading {{ background: radial-gradient(circle at 50% 45%, #162E78 0%, #0B153B 58%, #05091C 100%); }}
  body[data-theme="midnight"] #scene-chatting {{ background: radial-gradient(circle at 38% 36%, #172E78 0%, #0C1742 58%, #070E28 100%); }}
  body[data-theme="midnight"] .chat-right-wash {{ background: linear-gradient(90deg, rgba(7,14,40,0) 0%, rgba(7,14,40,0.58) 22%, rgba(7,14,40,0.78) 100%); }}
  body[data-theme="midnight"] .chat-live-open, body[data-theme="midnight"] .chat-clock-open {{ color: var(--white); text-shadow: 0 2px 10px rgba(6,12,36,0.9); }}
  body[data-theme="midnight"] .chat-topbar-open [data-bind="handle"] {{ color: var(--cyan) !important; }}
  body[data-theme="midnight"] .chat-topic-open {{ border-left-color: var(--cyan); text-shadow: 0 2px 12px rgba(6,12,36,0.95); }}
  body[data-theme="midnight"] .chat-topic-eyebrow {{ color: var(--cyan); }}
  body[data-theme="midnight"] .chat-topic-line {{ color: var(--white); }}
  body[data-theme="midnight"] .chat-bgm-subtle {{ color: var(--aqua); }}
  body[data-theme="midnight"] .chat-rail {{ border-left-color: rgba(60,230,255,0.35); }}
  body[data-theme="midnight"] .chat-rail-hdr {{ background: linear-gradient(90deg, #102466 0%, #1F45B5 100%); border-color: var(--cyan); }}
  body[data-theme="midnight"] .chat-lace-strip {{ background: radial-gradient(circle at 14px 3px, #122461 10px, #3CE6FF 10.5px, #3CE6FF 12.6px, transparent 13.4px) 0 0 / 28px 15px repeat-x; }}
  body[data-theme="midnight"] .chat-feed .chat-author {{ color: var(--cyan); }}
  body[data-theme="midnight"] .chat-feed .chat-text {{ color: var(--white); }}
  body[data-theme="midnight"] .chat-feed .chat-line.super {{ background: rgba(60,230,255,0.16); border-left-color: var(--cyan); }}
  body[data-theme="midnight"] .chat-feed .chat-line.super .chat-author {{ color: var(--white) !important; }}
  body[data-theme="midnight"] .game-bezel {{ border-color: #3CE6FF; box-shadow: 0 0 26px rgba(60,230,255,0.40), 0 0 0 3px #0A1333 inset; }}
  body[data-theme="midnight"] #scene-brb {{ background: radial-gradient(circle at 30% 35%, #162B70 0%, #0A1438 62%, #050A1F 100%); }}

  /* Pastel Ribbon Cafe Theme */
  body[data-theme="pastel"] {{
    --ink: #2B3B73; --navy: #3D5299; --deep: #4A66BD; --blue: #5B8FFF; --cyan: #67E8FF; --aqua: #B8F4FF;
    --game-bg: #E3F1FF; --game-dot: #6CA4FF; --game-dot-op: 0.28;
    --pop-c1: #6CA4FF; --pop-c2: #FFFDFB; --pop-c3: #7AEBFF; --pop-c4: #FF9EC7;
    --pop-l-ink: #2B3B73; --pop-l-rim: #FFFFFF; --pop-l-shadow: #B5CEFC;
    --pop-dc1: #FFFDFB; --pop-dc2: #FFD6E8; --pop-dc3: #B8F4FF; --pop-dc4: #FF9EC7;
    --pop-d-ink: #2B3B73; --pop-d-rim: #FFFFFF; --pop-d-shadow: #3D5299;
  }}
  body[data-theme="pastel"] .stage-frame {{ background: #FFFDFB; }}
  body[data-theme="pastel"] .wait-left-bg {{ background: linear-gradient(175deg, #FFFDFB 0%, #F2F8FF 58%, #FFF2F7 100%); }}
  body[data-theme="pastel"] .wait-right-panel, body[data-theme="pastel"] .end-right-panel {{ background: linear-gradient(180deg, #86B8FF 0%, #6396F8 55%, #99C2FF 100%); clip-path: none; width: 716px; }}
  body[data-theme="pastel"] .wait-divider-line {{ display: none; }}
  body[data-theme="pastel"] .lace-bar-top, body[data-theme="pastel"] .lace-bar-bottom {{ background: radial-gradient(circle at 22px 22px, #FFFDFB 19px, #FF9EC7 19.6px, #FF9EC7 22.6px, transparent 23.4px) 0 0 / 44px 44px repeat-x; }}
  body[data-theme="pastel"] .lace-bar-top::before, body[data-theme="pastel"] .lace-bar-bottom::after {{ background: #FFFDFB; border-color: #FF9EC7; }}
  body[data-theme="pastel"] .open-sub-slash, body[data-theme="pastel"] .end-en-slash {{ border-bottom-color: #FF9EC7; }}
  body[data-theme="pastel"] .wait-clock-digits {{ color: #3D5299; text-shadow: 7px 7px 0 #FFD6E8; }}
  body[data-theme="pastel"] .wait-topic-open, body[data-theme="pastel"] .chat-topic-open {{ border-left-color: #FF8FC0; }}
  body[data-theme="pastel"] .whale-fill {{ background: repeating-linear-gradient(-55deg, #6EA5FF 0px, #6EA5FF 14px, #FFB2D4 14px, #FFB2D4 28px); background-size: 40px 40px; }}
  body[data-theme="pastel"] .ticker-ribbon {{ background: #3D5299; border-top-color: #FF9EC7; }}
  body[data-theme="pastel"] #scene-loading {{ background: radial-gradient(circle at 50% 45%, #8EC0FF 0%, #689BFF 58%, #5284EB 100%); }}
  body[data-theme="pastel"] #scene-chatting {{ background: linear-gradient(168deg, #FFFDFB 0%, #EDF6FF 55%, #FFEFF6 100%); }}
  body[data-theme="pastel"] .chat-rail-hdr {{ background: linear-gradient(90deg, #6CA4FF 0%, #FF9EC7 100%); border-color: #3D5299; }}
  body[data-theme="pastel"] .chat-lace-strip {{ background: radial-gradient(circle at 14px 3px, #FFFDFB 10px, #FF9EC7 10.5px, #FF9EC7 12.8px, transparent 13.4px) 0 0 / 28px 15px repeat-x; }}
  body[data-theme="pastel"] .game-bezel {{ border-color: #3D5299; box-shadow: 0 0 0 4px #FF9EC7 inset, 8px 8px 0 rgba(91,143,255,0.26); }}
  body[data-theme="pastel"] .game-chat-hdr {{ color: #2B3B73; border-bottom-color: #FF8FC0; }}
  body[data-theme="pastel"] .game-chat-feed .chat-author {{ color: #4A66BD; }}
  body[data-theme="pastel"] .game-chat-feed .chat-text {{ color: #2B3B73; text-shadow: none; }}
  body[data-theme="pastel"] .game-chat-feed .chat-line.super {{ background: rgba(255,158,199,0.28); border-left-color: #FF8FC0; }}
  body[data-theme="pastel"] .game-chat-feed .chat-line.super .chat-author {{ color: #2B3B73 !important; }}
  body[data-theme="pastel"] .game-footer-open, body[data-theme="pastel"] .game-bgm-open {{ color: #2B3B73; }}
  body[data-theme="pastel"] .game-footer-kicker {{ color: #4A66BD; }}
  body[data-theme="pastel"] .game-title-open {{ color: #2B3B73; text-shadow: 4px 4px 0 #FFFFFF; }}
  body[data-theme="pastel"] .game-meta-open {{ color: #5B8FFF; }}
  body[data-theme="pastel"] #scene-brb {{ background: linear-gradient(160deg, #5F8EF0 0%, #86B6FF 55%, #C9DDFF 100%); }}

  /* Comic Manga Zine Theme */
  body[data-theme="manga"] {{
    --ink: #0E173B; --blue: #245BFF; --cyan: #00DCFF;
    --game-bg: #111D4A; --game-dot: #00DCFF; --game-dot-op: 0.28;
    --pop-c1: #245BFF; --pop-c2: #FFFFFF; --pop-c3: #00DCFF; --pop-c4: #FF549F;
    --pop-l-ink: #0E173B; --pop-l-rim: #FFFFFF; --pop-l-shadow: #0E173B;
    --pop-dc1: #FFFFFF; --pop-dc2: #00DCFF; --pop-dc3: #6DA0FF; --pop-dc4: #FF549F;
    --pop-d-ink: #0E173B; --pop-d-rim: #FFFFFF; --pop-d-shadow: #070C24;
  }}
  body[data-theme="manga"] .stage-frame {{ background: #FFFFFF; }}
  body[data-theme="manga"] .halftone-light {{ background-image: radial-gradient(circle, rgba(14,23,59,0.16) 3.1px, transparent 3.3px); background-size: 18px 18px; }}
  body[data-theme="manga"] .wait-right-panel, body[data-theme="manga"] .end-right-panel {{ background: linear-gradient(155deg, #245BFF 0%, #1433A6 100%); clip-path: polygon(135px 0, 100% 0, 100% 100%, 0 100%); width: 860px; }}
  body[data-theme="manga"] .wait-divider-line {{ background: #FF549F; width: 16px; right: 745px; border-left: 4px solid #0E173B; border-right: 4px solid #0E173B; transform: skewX(-7deg); }}
  body[data-theme="manga"] .lace-bar-top, body[data-theme="manga"] .lace-bar-bottom {{ height: 16px; background: repeating-linear-gradient(-45deg, #0E173B 0px, #0E173B 14px, #00DCFF 14px, #00DCFF 28px); border-bottom: 3.5px solid #0E173B; }}
  body[data-theme="manga"] .lace-bar-top::before, body[data-theme="manga"] .lace-bar-bottom::after {{ display: none; }}
  body[data-theme="manga"] .open-sub-slash {{ background: #0E173B; color: #00DCFF; padding: 4px 18px; border-bottom: none; transform: skewX(-8deg); box-shadow: 5px 5px 0 #FF549F; }}
  body[data-theme="manga"] .wait-topic-open, body[data-theme="manga"] .chat-topic-open {{ border-left: 9px solid #FF549F; }}
  body[data-theme="manga"] .poster-watermark {{ display: none; }}
  body[data-theme="manga"] .chat-rail {{ border-left: 4px solid #0E173B; }}
  body[data-theme="manga"] .chat-rail-hdr {{ background: #0E173B; border-radius: 0; border: 4px solid #0E173B; box-shadow: 6px 6px 0 #00DCFF; transform: skewX(-4deg); }}
  body[data-theme="manga"] .chat-lace-strip {{ display: none; }}
  body[data-theme="manga"] #scene-chatting .chat-line.super {{ background: #E2FAFF; border-left: 7px solid #FF549F; border-radius: 0; box-shadow: 4px 4px 0 #0E173B; }}
  body[data-theme="manga"] #scene-gaming .chat-line.super {{ background: rgba(0,220,255,0.22); border-left: 6px solid #FF549F; border-radius: 0; box-shadow: 4px 4px 0 #0E173B; }}
  body[data-theme="manga"] .game-bezel {{ border: 5px solid #0E173B; border-radius: 4px; box-shadow: 0 0 0 4px #00DCFF inset, 10px 10px 0 #FF549F; }}
  body[data-theme="manga"] .game-chat-hdr {{ border-bottom: 4px solid #FF549F; }}
  body[data-theme="manga"] .brb-en-slash {{ background: #00DCFF; color: #0E173B; text-shadow: none; border-bottom: none; padding: 4px 18px; transform: skewX(-8deg); box-shadow: 5px 5px 0 #FF549F; }}
  body[data-theme="manga"] .end-en-slash {{ background: #0E173B; color: #FFFFFF; padding: 4px 18px; border-bottom: none; transform: skewX(-8deg); box-shadow: 5px 5px 0 #00DCFF; }}
</style>
</head>
<body data-theme="atelier">
<div class="sim-shell">
  <!-- TOP BROADCAST SWITCHER BAR -->
  <div class="top-bar">
    <div class="brand-row">
      <div class="brand-whale">{SVG_WHALE}</div>
      <div>
        <div class="brand-name">深海クジラメイド Live Stream Simulator</div>
        <div class="brand-status"><span class="status-dot loading" id="actorDot"></span><span id="actorStatusTxt">Connecting Real 4K Live2D Rig...</span></div>
      </div>
    </div>

    <div class="pill-group" id="sceneTabs">
      <button class="seg-btn active" data-scene="waiting">1. 待機</button>
      <button class="seg-btn" data-scene="loading">2. 読込</button>
      <button class="seg-btn" data-scene="chatting">3. 雑談</button>
      <button class="seg-btn" data-scene="gaming">4. ゲーム</button>
      <button class="seg-btn" data-scene="brb">5. 離席</button>
      <button class="seg-btn" data-scene="ending">6. 終了</button>
    </div>

    <div class="pill-group" id="themeTabs">
      <button class="seg-btn theme-active" data-theme="atelier"><span class="swatch" style="background:#3672FF;"></span>Pop Atelier</button>
      <button class="seg-btn" data-theme="midnight"><span class="swatch" style="background:#0B153B; border-color:#3CE6FF;"></span>Midnight</button>
      <button class="seg-btn" data-theme="pastel"><span class="swatch" style="background:#FF9EC7;"></span>Pastel</button>
      <button class="seg-btn" data-theme="manga"><span class="swatch" style="background:#00DCFF; border-color:#0E173B;"></span>Manga</button>
    </div>

    <div style="display:flex; align-items:center; gap:6px;">
      <button class="ctrl-pill on" id="btnVoice">Voice: ON</button>
      <button class="ctrl-pill" id="btnVoiceCfg">Gemini TTS</button>
      <button class="ctrl-pill" id="btnBgm">BGM: OFF</button>
    </div>
  </div>

  <!-- VOICE & GEMINI 3.8 FLASH TTS SETTINGS POPOVER -->
  <div class="voice-drawer" id="voiceDrawer">
    <h4><span>Streamer Voice &amp; Gemini 3.8 TTS</span><button class="ctrl-pill" id="btnCloseVoice" style="padding:2px 8px;font-size:10px;">Close</button></h4>
    <div class="v-row">
      <label>TTS Engine</label>
      <select id="selTtsEngine">
        <option value="auto">Auto (Gemini 3.8 Flash TTS if Key Set -> Built-In JP Voice Clips)</option>
        <option value="gemini">Gemini 3.8 Flash TTS (Interactions API + Style Direction)</option>
        <option value="baked">Built-In Japanese Streamer Clips (Zero-Key Instant)</option>
      </select>
    </div>
    <div class="v-inline">
      <div class="v-row" style="flex:1;">
        <label>Spoken Language</label>
        <select id="selSpeakLang">
          <option value="ja">日本語 (JP VTuber)</option>
          <option value="en">English (EN VTuber)</option>
        </select>
      </div>
      <div class="v-row" style="flex:1;">
        <label>Gemini 3.8 Voice</label>
        <select id="selGeminiVoice">
          <option value="Leda">Leda (Youthful Bright)</option>
          <option value="Aoede">Aoede (Breezy Warm)</option>
          <option value="Zephyr">Zephyr (Cheerful Genki)</option>
          <option value="Kore">Kore (Clear Natural)</option>
        </select>
      </div>
    </div>
    <div class="v-row">
      <label>Gemini API Key (Stored locally in your browser only)</label>
      <input id="inpGeminiKey" type="password" placeholder="AIza... (optional — unlocks Gemini 3.8 Flash TTS + Gemini 4 Chat)" autocomplete="off" />
    </div>
    <div class="v-inline">
      <label style="display:inline-flex;align-items:center;gap:6px;font-size:11.5px;font-weight:800;color:var(--ink);cursor:pointer;">
        <input id="chkGeminiBrain" type="checkbox" checked />
        <span>Also use Gemini 4 Hydrogen for live Japanese AI replies in chat</span>
      </label>
    </div>
    <div class="v-inline">
      <button class="ctrl-pill primary" id="btnTestVoice" style="flex:1;justify-content:center;">Test Japanese Voice</button>
      <button class="ctrl-pill" id="btnClearKey">Clear Key</button>
    </div>
    <div class="v-hint" id="voiceEngineHint">Ready: Real Japanese streamer voice clips + WebAudio FFT Lip-Sync active! Paste a Gemini key anytime to upgrade to live Gemini 3.8 Flash TTS.</div>
  </div>

  <!-- 1920x1080 BROADCAST MONITOR STAGE -->
  <div class="stage-wrap" id="stageWrap">
    <div class="stage-frame" id="stageFrame">

      <!-- SCENE 1: STARTING SOON -->
      <section class="scene active" id="scene-waiting">
        <div class="wait-left-bg halftone-light"></div>
        <div class="theme-only-pastel pastel-gingham"></div>
        <div class="theme-only-manga manga-speedlines"></div>
        <div class="theme-only-manga manga-mega-type">STARTING</div>
        <div class="theme-only-midnight tategaki-rail">深海クジラメイド 待機中</div>
        <div class="poster-watermark">{SVG_WHALE}</div>
        <div class="wait-right-panel">
          <div class="sunburst-spin" style="left:-720px; top:-660px;"></div>
          <div class="halftone-cobalt" style="position:absolute; inset:0;"></div>
          <div class="theme-only-midnight sonar-rings"></div>
        </div>
        <svg class="theme-only-pastel pastel-cloud-divider" viewBox="0 0 150 1080" preserveAspectRatio="none">
          <defs><linearGradient id="pwg1" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#86B8FF"/><stop offset="55%" stop-color="#6396F8"/><stop offset="100%" stop-color="#99C2FF"/></linearGradient></defs>
          <path d="M150,0 L70,0 Q18,90 74,180 Q130,270 72,360 Q14,450 74,540 Q132,630 72,720 Q16,810 74,900 Q126,990 70,1080 L150,1080 Z" fill="url(#pwg1)"/>
          <path d="M70,0 Q18,90 74,180 Q130,270 72,360 Q14,450 74,540 Q132,630 72,720 Q16,810 74,900 Q126,990 70,1080" fill="none" stroke="#FFFDFB" stroke-width="14"/>
          <path d="M70,0 Q18,90 74,180 Q130,270 72,360 Q14,450 74,540 Q132,630 72,720 Q16,810 74,900 Q126,990 70,1080" fill="none" stroke="#FF9EC7" stroke-width="5" stroke-dasharray="12 10"/>
        </svg>
        <div class="theme-only-manga manga-sfx-tag" style="left:820px; top:96px;">ワクワク!</div>
        <div class="wait-divider-line"></div>
        <div class="lace-bar-top"></div>
        <div class="bubble-layer" data-bubbles="14"></div>
        <div class="sparkle-el" style="left:62px; top:76px; width:34px; color:#3CE6FF;">{SVG_SPARKLE}</div>
        <div class="sparkle-el" style="right:64px; top:112px; width:42px; color:#3CE6FF; animation-delay:1.1s;">{SVG_SPARKLE}</div>

        <div class="wait-open-stack">
          <div class="open-eyebrow">
            <div style="width:52px; height:32px;">{SVG_WHALE}</div>
            <span>深海クジラメイド · DeepSeekMaid</span>
          </div>
          {SVG_TITLE_STARTING}
          <div class="open-sub-slash">STARTING SOON</div>
          <div class="wait-clock-open">
            <div class="wait-clock-row">
              <div class="wait-clock-digits" id="waitCountdown">00:05</div>
              <div class="wait-clock-caption">
                <div class="wait-clock-lbl"><span class="live-dot"></span><span>配信開始まであと</span></div>
                <div class="wait-clock-sub">COUNTDOWN TO LIVE</div>
              </div>
            </div>
            <div class="wait-topic-open">新作Live2Dモデルお披露目 &amp; まったり雑談</div>
            <div class="whale-track">
              <div class="whale-fill" id="whaleFill"></div>
              <div class="whale-rider" id="whaleRider">{SVG_WHALE}</div>
            </div>
          </div>
          <div class="wait-meta-open">
            <div class="open-bgm">
              <div style="width:30px; height:30px;">{SVG_MUSIC}</div>
              <span>Abyssal Tea Party (144 BPM)</span>
              <div class="eq-bars"><span></span><span></span><span></span><span></span><span></span></div>
            </div>
            <div class="open-handle">@DeepSeekMaid</div>
          </div>
        </div>
        <div class="ticker-ribbon"><div class="ticker-track">
          <span>DEEPSEEK MAID LIVE <span class="ticker-dot">◆</span> 深海クジラメイド 配信待機中 <span class="ticker-dot">◆</span> お茶とお菓子を用意してお待ちください <span class="ticker-dot">◆</span> WELCOME TO THE ABYSSAL MAID CAFE <span class="ticker-dot">◆</span></span>
          <span>DEEPSEEK MAID LIVE <span class="ticker-dot">◆</span> 深海クジラメイド 配信待機中 <span class="ticker-dot">◆</span> お茶とお菓子を用意してお待ちください <span class="ticker-dot">◆</span> WELCOME TO THE ABYSSAL MAID CAFE <span class="ticker-dot">◆</span></span>
        </div></div>
      </section>

      <!-- SCENE 2: LOADING -->
      <section class="scene" id="scene-loading">
        <div class="sunburst-spin" style="left:-240px; top:-660px;"></div>
        <div class="theme-only-midnight sonar-rings-center"></div>
        <div class="theme-only-manga manga-speedlines"></div>
        <div class="theme-only-manga manga-sfx-tag cyan" style="left:170px; top:190px;">ロード中!</div>
        <div class="halftone-cobalt" style="position:absolute; inset:0;"></div>
        <div class="lace-bar-top"></div>
        <div class="lace-bar-bottom"></div>
        <div class="bubble-layer" data-bubbles="18"></div>
        <div class="load-open-center">
          <div class="load-hero-row">
            <div class="load-whale-orbit">{SVG_WHALE}</div>
            {SVG_TITLE_LOADING}
          </div>
          <div class="load-jp-open">ただいま読み込み中...</div>
          <div class="load-bar-stage">
            <img class="load-chibi-peek" src="{URI_CHIBI}" alt="DeepSeekMaid Chibi" />
            <div class="load-bar-open"><div class="load-bar-fill" id="loadBarFill"></div></div>
          </div>
          <div class="load-sub-row">
            <span id="loadTipText">深海のお茶を淹れています… // Brewing abyssal tea...</span>
            <span class="load-pct-open" id="loadPct">76%</span>
          </div>
        </div>
      </section>

      <!-- SCENE 3: JUST CHATTING (LIVE VIEWER INTERACTION) -->
      <section class="scene" id="scene-chatting">
        <div class="halftone-light" style="position:absolute; inset:0;"></div>
        <div class="theme-only-pastel pastel-gingham"></div>
        <div class="theme-only-manga manga-mega-type" style="left:44px; top:140px; bottom:auto; font-size:150px;">ON AIR</div>
        <div class="theme-only-midnight tategaki-rail" style="top:138px; bottom:210px;">深海雑談ラジオ</div>
        <div class="chat-right-wash"></div>
        <div class="bubble-layer" data-bubbles="12"></div>
        <svg class="chat-ocean-waves" viewBox="0 0 1920 220" preserveAspectRatio="none">
          <path d="M0 108 Q240 46 480 102 T960 98 T1440 106 T1920 88 L1920 220 L0 220 Z" fill="#85B4FF" opacity="0.42"/>
          <path d="M0 146 Q300 92 600 144 T1200 138 T1800 150 L1920 138 L1920 220 L0 220 Z" fill="#3672FF" opacity="0.24"/>
        </svg>
        <div class="lace-bar-top"></div>

        <div class="chat-topbar-open">
          <div class="chat-live-open"><span class="live-dot"></span><span>LIVE</span><span class="chat-sep-slash">//</span><span>雑談</span></div>
          <span class="viewer-count-pill"><span style="width:8px;height:8px;border-radius:50%;background:#3CE6FF;"></span><span id="viewerCount">1,284</span></span>
          <span class="chat-clock-open" id="liveClock">21:45</span>
          <span class="chat-clock-open" style="color:var(--blue);" data-bind="handle">@DeepSeekMaid</span>
        </div>

        <div class="chat-topic-open">
          <div class="chat-topic-eyebrow">TODAY'S TOPIC // 今日のテーマ</div>
          <div class="chat-topic-line">新作Live2Dモデルお披露目 &amp; まったり雑談</div>
          <div class="chat-bgm-subtle">
            <div style="width:22px; height:22px;">{SVG_MUSIC}</div>
            <span>Abyssal Tea Party (144 BPM)</span>
            <div class="eq-bars" style="height:16px;"><span></span><span></span><span></span><span></span><span></span></div>
          </div>
        </div>

        <div class="chat-rail">
          <div class="chat-rail-hdr">
            <div style="display:flex; align-items:center; gap:11px;"><div style="width:42px; height:26px;">{SVG_WHALE}</div><span>コメント欄</span></div>
            <span style="font-family:var(--font-en); font-size:15px; color:var(--aqua); letter-spacing:1.5px;">LIVE CHAT</span>
          </div>
          <div class="chat-lace-strip"></div>
          <div class="chat-feed" id="chatFeedMain"></div>
        </div>
      </section>

      <!-- SCENE 4: GAMING + LIVE 60FPS ABYSSAL DODGE DX GAMEPLAY -->
      <section class="scene" id="scene-gaming">
        <canvas id="gameSimCanvas" width="1408" height="792"></canvas>
        <svg class="game-surround-svg" viewBox="0 0 1920 1080" xmlns="http://www.w3.org/2000/svg">
          <defs>
            <pattern id="gameHalftonePat" width="22" height="22" patternUnits="userSpaceOnUse">
              <rect width="22" height="22" style="fill:var(--game-bg);"/>
              <circle cx="11" cy="11" r="2.8" style="fill:var(--game-dot); opacity:var(--game-dot-op);"/>
            </pattern>
            <mask id="gameCutoutMask">
              <rect x="0" y="0" width="1920" height="1080" fill="#FFFFFF"/>
              <rect x="36" y="36" width="1408" height="792" rx="14" fill="#000000"/>
            </mask>
          </defs>
          <rect x="0" y="0" width="1920" height="1080" fill="url(#gameHalftonePat)" mask="url(#gameCutoutMask)"/>
        </svg>
        <div class="theme-only-manga manga-crop-ticks"></div>
        <div class="game-bezel"></div>

        <div class="game-chat-open">
          <div class="game-chat-hdr">
            <div style="display:flex; align-items:center; gap:10px;"><div style="width:38px; height:24px;">{SVG_WHALE}</div><span>コメント</span></div>
            <span style="font-family:var(--font-en); font-size:14px; color:var(--aqua);">LIVE CHAT</span>
          </div>
          <div class="game-chat-feed" id="chatFeedGame"></div>
        </div>

        <div class="game-footer-open">
          <div class="game-footer-left">
            <div class="game-footer-kicker">
              <span class="live-dot"></span><span>NOW PLAYING // ゲーム配信</span><span style="opacity:0.5;">|</span><span id="gameClock">21:45</span>
            </div>
            <div class="game-title-open">ABYSSAL DODGE DX // 深海ボス戦</div>
          </div>
          <div class="game-footer-right">
            <div class="game-bgm-open">
              <div style="width:24px; height:24px;">{SVG_MUSIC}</div>
              <span>Abyssal Tea Party (144 BPM)</span>
              <div class="eq-bars light" style="height:18px;"><span></span><span></span><span></span><span></span><span></span></div>
            </div>
            <div class="game-meta-open">@DeepSeekMaid · #深海クジラメイド</div>
          </div>
        </div>
      </section>

      <!-- SCENE 5: BE RIGHT BACK -->
      <section class="scene" id="scene-brb">
        <div class="halftone-cyan" style="position:absolute; inset:0;"></div>
        <div class="theme-only-midnight tategaki-rail">深海お茶会 離席中</div>
        <div class="theme-only-manga manga-speedlines"></div>
        <div class="theme-only-manga manga-sfx-tag" style="left:820px; top:146px;">ひとやすみ!</div>
        <div class="bubble-layer" data-bubbles="16"></div>
        <svg class="brb-waves" viewBox="0 0 1920 260" preserveAspectRatio="none">
          <path d="M0 110 Q320 40 640 108 T1280 100 T1920 112 L1920 260 L0 260 Z" fill="#3CE6FF" opacity="0.22"/>
          <path d="M0 165 Q260 112 520 164 T1040 160 T1560 168 L1920 150 L1920 260 L0 260 Z" fill="#FAFDFF" opacity="0.14"/>
        </svg>
        <div class="lace-bar-top"></div>
        <div class="brb-open-left">
          <div class="brb-eyebrow"><div style="width:48px; height:30px;">{SVG_WHALE}</div><span>深海ティータイム // TEA BREAK</span></div>
          <div class="brb-hero-row"><div class="brb-teacup-free">{SVG_TEACUP}</div>{SVG_TITLE_BRB}</div>
          <div class="brb-en-slash">BE RIGHT BACK</div>
          <div class="brb-sub-open">ただいま離席中です · 深海のお茶をおかわり中</div>
          <div class="brb-bgm-open"><div style="width:26px; height:26px;">{SVG_MUSIC}</div><span>Abyssal Tea Party (144 BPM)</span><div class="eq-bars light"><span></span><span></span><span></span><span></span><span></span></div></div>
        </div>
        <div class="ticker-ribbon"><div class="ticker-track">
          <span>BE RIGHT BACK <span class="ticker-dot">◆</span> ちょっとまってね！深海のお茶をおかわり中 <span class="ticker-dot">◆</span> すぐに戻ります <span class="ticker-dot">◆</span> DEEPSEEK MAID TEA BREAK <span class="ticker-dot">◆</span></span>
          <span>BE RIGHT BACK <span class="ticker-dot">◆</span> ちょっとまってね！深海のお茶をおかわり中 <span class="ticker-dot">◆</span> すぐに戻ります <span class="ticker-dot">◆</span> DEEPSEEK MAID TEA BREAK <span class="ticker-dot">◆</span></span>
        </div></div>
      </section>

      <!-- SCENE 6: STREAM ENDING -->
      <section class="scene" id="scene-ending">
        <div class="wait-left-bg halftone-light"></div>
        <div class="theme-only-pastel pastel-gingham"></div>
        <div class="theme-only-manga manga-speedlines"></div>
        <div class="theme-only-manga manga-mega-type">THANK YOU</div>
        <div class="theme-only-midnight tategaki-rail">きょうもありがとう</div>
        <div class="poster-watermark">{SVG_WHALE}</div>
        <div class="end-right-panel">
          <div class="sunburst-spin" style="left:-720px; top:-660px;"></div>
          <div class="halftone-cobalt" style="position:absolute; inset:0;"></div>
          <div class="theme-only-midnight sonar-rings"></div>
        </div>
        <svg class="theme-only-pastel pastel-cloud-divider" viewBox="0 0 150 1080" preserveAspectRatio="none">
          <defs><linearGradient id="pwg2" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#86B8FF"/><stop offset="55%" stop-color="#6396F8"/><stop offset="100%" stop-color="#99C2FF"/></linearGradient></defs>
          <path d="M150,0 L70,0 Q18,90 74,180 Q130,270 72,360 Q14,450 74,540 Q132,630 72,720 Q16,810 74,900 Q126,990 70,1080 L150,1080 Z" fill="url(#pwg2)"/>
          <path d="M70,0 Q18,90 74,180 Q130,270 72,360 Q14,450 74,540 Q132,630 72,720 Q16,810 74,900 Q126,990 70,1080" fill="none" stroke="#FFFDFB" stroke-width="14"/>
          <path d="M70,0 Q18,90 74,180 Q130,270 72,360 Q14,450 74,540 Q132,630 72,720 Q16,810 74,900 Q126,990 70,1080" fill="none" stroke="#FF9EC7" stroke-width="5" stroke-dasharray="12 10"/>
        </svg>
        <div class="theme-only-manga manga-sfx-tag cyan" style="left:790px; top:96px;">おつクジラ!</div>
        <div class="wait-divider-line"></div>
        <div class="lace-bar-top"></div>
        <div class="bubble-layer" data-bubbles="15"></div>
        <div class="end-open-left">
          <div class="open-eyebrow"><div style="width:52px; height:32px;">{SVG_WHALE}</div><span>配信終了 · STREAM ENDED</span></div>
          {SVG_TITLE_ENDING}
          <div class="end-en-slash"><div style="width:28px; color:#FF6BA9;">{SVG_HEART}</div><span>THANKS FOR WATCHING</span></div>
          <div class="end-msg-open">おつクジラ！高評価・チャンネル登録よろしくね！</div>
          <div class="end-info-list">
            <div class="end-info-row"><div class="end-info-k">X / TWITTER</div><div class="end-info-v">@DeepSeekMaid</div></div>
            <div class="end-info-row"><div class="end-info-k">NEXT STREAM</div><div class="end-info-v">あした 21:00 JST〜</div></div>
            <div class="end-info-row"><div class="end-info-k">STREAM TAG</div><div class="end-info-v">#深海クジラメイド</div></div>
          </div>
        </div>
        <div class="ticker-ribbon"><div class="ticker-track">
          <span>THANKS FOR WATCHING <span class="ticker-dot">◆</span> きょうも遊びにきてくれてありがとう！ <span class="ticker-dot">◆</span> おつクジラ！また次の配信で会おうね <span class="ticker-dot">◆</span> SEE YOU NEXT STREAM <span class="ticker-dot">◆</span></span>
          <span>THANKS FOR WATCHING <span class="ticker-dot">◆</span> きょうも遊びにきてくれてありがとう！ <span class="ticker-dot">◆</span> おつクジラ！また次の配信で会おうね <span class="ticker-dot">◆</span> SEE YOU NEXT STREAM <span class="ticker-dot">◆</span></span>
        </div></div>
      </section>

      <!-- REAL PERSISTENT 4K WEBGL2 DEEPSEEKMAID ACTOR LAYER (Drives live rig across scenes!) -->
      <div id="liveActorSlot" class="pos-waiting">
        <img id="fallbackSprite" src="{URI_FULL}" alt="DeepSeekMaid Live2D" />
        <iframe id="liveActorFrame" src="DeepSeekMaid_Studio.html?streamer=1&obs=1&bg=transparent&frame=full&lang=en" allowtransparency="true" title="DeepSeekMaid Real WebGL2 Live2D"></iframe>
      </div>

      <!-- LIVE MIC LIP-SYNC INDICATOR -->
      <div class="mic-live-badge" id="micLiveBadge">
        <div style="width:18px; height:18px;">{SVG_MIC}</div>
        <span>VOICE</span>
        <div class="mic-vu"><div class="mic-vu-fill" id="micVuFill"></div></div>
      </div>

      <!-- ONE-CLICK AUDIO UNLOCK PROMPT (Hidden as soon as audio plays!) -->
      <button class="audio-unlock-pill" id="audioUnlockPill" type="button">
        <span class="live-dot"></span><span>Click to Hear DeepSeekMaid Speaking Japanese</span>
      </button>

      <!-- SPRING-POP HALFTONE SUPERCHAT / FOLLOWER ALERT RIBBON -->
      <div class="alert-ribbon" id="alertRibbon">
        <div class="alert-icon"><div style="width:30px; height:30px;">{SVG_HEART}</div></div>
        <div class="alert-copy">
          <div class="alert-kicker" id="alertKicker">SUPERCHAT · ¥1,000</div>
          <div class="alert-main" id="alertMain">WhaleLover</div>
          <div class="alert-msg" id="alertMsg">新レイアウトお披露目おめでとう！配信楽しみにしてたよ！</div>
        </div>
      </div>

      <!-- LIVE BROADCAST SPEECH SUBTITLE CAPTION -->
      <div class="subtitle-dock" id="subtitleDock">
        <div class="sub-speaker"><span>深海クジラメイド</span><span style="opacity:0.6;">//</span><span id="subMood">HAPPY</span></div>
        <div class="sub-jp" id="subJp">みんなこんクジラ〜！</div>
        <div class="sub-en" id="subEn">Hey everyone, welcome to the stream!</div>
      </div>

      <!-- 60FPS MOTION GRAPHICS OVERLAY (HALFTONE WHALE STINGER + BURSTS + FLOATING REACTIONS) -->
      <canvas id="mgCanvas" width="1920" height="1080"></canvas>
    </div>
  </div>

  <!-- BOTTOM INTERACTIVE VIEWER & DIRECTOR DOCK -->
  <div class="bottom-bar">
    <div style="display:flex; align-items:center; gap:7px;">
      <button class="ctrl-pill on" id="btnAutoReel">Auto Showcase: ON</button>
      <span class="reel-status-chip" id="reelChip">ACT 1/4 · Countdown</span>
    </div>

    <form class="viewer-chat-form" id="viewerChatForm">
      <input class="viewer-chat-input" id="viewerChatInput" type="text" placeholder="Chat with DeepSeekMaid... (e.g. かわいい! / nice dodge! / chibi)" autocomplete="off" />
      <button class="ctrl-pill primary" type="submit">Send</button>
    </form>

    <div class="action-row">
      <button class="ctrl-pill blush" id="btnTrigSuper">Superchat ¥1,000</button>
      <button class="ctrl-pill" id="btnTrigQA">Ask Question</button>
      <button class="ctrl-pill" id="btnTrigDodge">Boss Dodge!</button>
      <button class="ctrl-pill" id="btnTrigChibi">Chibi Pop!</button>
      <button class="ctrl-pill" id="btnTrigStinger">Stinger Wipe</button>
    </div>
  </div>
</div>

<audio id="bgmAudio" src="bgm_loop.mp3" loop preload="auto"></audio>
<audio id="voiceAudio" preload="auto"></audio>

<script>
(() => {{
  const SPRITES = {{
    full: "{URI_FULL}",
    bust: "{URI_BUST}",
    happy: "{URI_HAPPY}",
    wide: "{URI_WIDE}",
    blush: "{URI_BLUSH}",
    chibi: "{URI_CHIBI}",
  }};

  const stageFrame = document.getElementById("stageFrame");
  const stageWrap  = document.getElementById("stageWrap");
  const actorSlot  = document.getElementById("liveActorSlot");
  const actorFrame = document.getElementById("liveActorFrame");
  const fbSprite   = document.getElementById("fallbackSprite");
  const actorDot   = document.getElementById("actorDot");
  const actorTxt   = document.getElementById("actorStatusTxt");
  const bgmAudio   = document.getElementById("bgmAudio");
  const voiceAudio = document.getElementById("voiceAudio");

  let currentScene = "waiting";
  let currentTheme = "atelier";
  let voiceEnabled = true;
  let bgmEnabled   = false;
  let autoReel     = true;
  let liveActor    = null;
  let viewerCount  = 1284;

  // Populate ambient bubbles
  document.querySelectorAll(".bubble-layer").forEach((layer, idx) => {{
    const count = parseInt(layer.dataset.bubbles || "14", 10);
    for (let i = 0; i < count; i++) {{
      const b = document.createElement("div");
      b.className = "bubble";
      const seed = (i * 73 + idx * 31) % 100;
      const size = 16 + (seed % 34);
      b.style.width = size + "px"; b.style.height = size + "px";
      b.style.left = (((i + 0.5) / count) * 96 + ((seed % 7) - 3)).toFixed(1) + "%";
      const dur = 8.5 + (seed % 7);
      b.style.setProperty("--dur", dur.toFixed(1) + "s");
      b.style.setProperty("--del", (-((seed / 100) * dur)).toFixed(1) + "s");
      layer.appendChild(b);
    }}
  }});

  function fitStage() {{
    const availW = Math.max(320, stageWrap.clientWidth - 24);
    const availH = Math.max(180, stageWrap.clientHeight - 20);
    const sc = Math.min(availW / 1920, availH / 1080);
    stageFrame.style.transform = `scale(${{sc.toFixed(5)}})`;
  }}
  window.addEventListener("resize", fitStage);
  fitStage();

  // =========================================================
  // NATURAL STREAMER TTS ENGINE (GEMINI 2.5 FLASH TTS + REAL AUDIO FFT LIP-SYNC + BROWSER NEURAL FALLBACK)
  // ZERO GOOFY SOUND EFFECTS!
  // =========================================================
  const voiceState = {{
    engine: localStorage.getItem("dsm_tts_engine") || "auto",
    lang: localStorage.getItem("dsm_tts_lang") || "ja",
    geminiVoice: localStorage.getItem("dsm_gemini_voice") || "Leda",
    geminiKey: localStorage.getItem("dsm_gemini_key") || "",
    useGeminiBrain: localStorage.getItem("dsm_gemini_brain") !== "0",
    audioCtx: null,
    analyser: null,
    freqBins: null,
    audioSourceBound: false,
    usingLiveFft: false,
    fftOpen: 0,
    fftVowels: {{ a: 0, i: 0, u: 0, e: 0, o: 0 }},
    cache: new Map(),
    preManifest: {VOICES_MANIFEST_JSON},
    pendingReplay: null,
    speakSeq: 0,
  }};
  const audioUnlockPill = document.getElementById("audioUnlockPill");
  function unlockVoiceOnGesture() {{
    ensureVoiceAnalyser();
    if (audioUnlockPill.classList.contains("show")) {{
      audioUnlockPill.classList.remove("show");
      if (voiceState.pendingReplay) {{
        const p = voiceState.pendingReplay;
        voiceState.pendingReplay = null;
        speakLine(p.jp, p.en, p.mood, p.look, p.durMs, p.clipId);
      }}
    }}
  }}
  window.addEventListener("pointerdown", unlockVoiceOnGesture, {{ passive: true }});
  audioUnlockPill.addEventListener("click", unlockVoiceOnGesture);

  const selEngine = document.getElementById("selTtsEngine");
  const selLang   = document.getElementById("selSpeakLang");
  const selGVoice = document.getElementById("selGeminiVoice");
  const inpGKey   = document.getElementById("inpGeminiKey");
  const chkGBrain = document.getElementById("chkGeminiBrain");
  const voiceHint = document.getElementById("voiceEngineHint");
  const voiceDrawer = document.getElementById("voiceDrawer");

  selEngine.value = voiceState.engine;
  selLang.value   = voiceState.lang;
  selGVoice.value = voiceState.geminiVoice;
  inpGKey.value   = voiceState.geminiKey;
  chkGBrain.checked = voiceState.useGeminiBrain;

  function updateVoiceHint() {{
    const hasKey = !!voiceState.geminiKey.trim();
    const useGem = hasKey && (voiceState.engine === "auto" || voiceState.engine === "gemini");
    document.getElementById("btnVoiceCfg").classList.toggle("on", useGem);
    document.getElementById("btnVoiceCfg").textContent = useGem ? `Gemini 3.8 (${{voiceState.geminiVoice}})` : "Gemini TTS";
    if (useGem) {{
      voiceHint.textContent = `Active: Gemini 3.8 Flash TTS (${{voiceState.geminiVoice}}) + Real-Time WebAudio FFT Lip-Sync.`;
    }} else if (voiceState.engine === "gemini" && !hasKey) {{
      voiceHint.textContent = "Paste a Gemini API key above to unlock Gemini 3.8 Flash TTS, or keep Auto for built-in Japanese voice clips.";
    }} else {{
      const nClips = Object.keys(voiceState.preManifest || {{}}).length;
      voiceHint.textContent = `Active: ${{nClips}} Built-In Japanese Streamer Clips + Real-Time WebAudio FFT Lip-Sync. Paste a Gemini key anytime to upgrade to live Gemini 3.8 Flash TTS.`;
    }}
  }}
  updateVoiceHint();

  selEngine.addEventListener("change", () => {{ voiceState.engine = selEngine.value; localStorage.setItem("dsm_tts_engine", voiceState.engine); updateVoiceHint(); }});
  selLang.addEventListener("change", () => {{ voiceState.lang = selLang.value; localStorage.setItem("dsm_tts_lang", voiceState.lang); updateVoiceHint(); }});
  selGVoice.addEventListener("change", () => {{ voiceState.geminiVoice = selGVoice.value; localStorage.setItem("dsm_gemini_voice", voiceState.geminiVoice); voiceState.cache.clear(); updateVoiceHint(); }});
  inpGKey.addEventListener("input", () => {{ voiceState.geminiKey = inpGKey.value.trim(); localStorage.setItem("dsm_gemini_key", voiceState.geminiKey); updateVoiceHint(); }});
  chkGBrain.addEventListener("change", () => {{ voiceState.useGeminiBrain = chkGBrain.checked; localStorage.setItem("dsm_gemini_brain", voiceState.useGeminiBrain ? "1" : "0"); }});
  document.getElementById("btnClearKey").addEventListener("click", () => {{ voiceState.geminiKey = ""; inpGKey.value = ""; localStorage.removeItem("dsm_gemini_key"); updateVoiceHint(); }});
  document.getElementById("btnVoiceCfg").addEventListener("click", () => voiceDrawer.classList.toggle("open"));
  document.getElementById("btnCloseVoice").addEventListener("click", () => voiceDrawer.classList.remove("open"));
  document.getElementById("btnVoice").addEventListener("click", (e) => {{
    voiceEnabled = !voiceEnabled;
    e.currentTarget.classList.toggle("on", voiceEnabled);
    e.currentTarget.textContent = voiceEnabled ? "Voice: ON" : "Voice: OFF";
    if (!voiceEnabled) stopAllVoice();
  }});
  document.getElementById("btnBgm").addEventListener("click", (e) => {{
    bgmEnabled = !bgmEnabled;
    e.currentTarget.classList.toggle("on", bgmEnabled);
    e.currentTarget.textContent = bgmEnabled ? "BGM: ON" : "BGM: OFF";
    bgmAudio.volume = brain.speaking ? 0.08 : 0.20;
    if (bgmEnabled) {{ bgmAudio.play().catch(() => {{}}); }} else {{ bgmAudio.pause(); }}
  }});

  function ensureVoiceAnalyser() {{
    try {{
      if (!voiceState.audioCtx) {{
        voiceState.audioCtx = new (window.AudioContext || window.webkitAudioContext)();
      }}
      if (voiceState.audioCtx.state === "suspended") voiceState.audioCtx.resume();
      if (!voiceState.audioSourceBound) {{
        const src = voiceState.audioCtx.createMediaElementSource(voiceAudio);
        const an = voiceState.audioCtx.createAnalyser();
        an.fftSize = 512;
        an.smoothingTimeConstant = 0.55;
        src.connect(an);
        an.connect(voiceState.audioCtx.destination);
        voiceState.analyser = an;
        voiceState.freqBins = new Uint8Array(an.frequencyBinCount);
        voiceState.audioSourceBound = true;
      }}
    }} catch (_) {{}}
  }}

  function pcm16Base64ToWavUrl(b64, sampleRate = 24000) {{
    const bin = atob(b64);
    const n = bin.length;
    const buf = new ArrayBuffer(44 + n);
    const dv = new DataView(buf);
    const writeStr = (off, s) => {{ for (let i = 0; i < s.length; i++) dv.setUint8(off + i, s.charCodeAt(i)); }};
    writeStr(0, "RIFF"); dv.setUint32(4, 36 + n, true); writeStr(8, "WAVE");
    writeStr(12, "fmt "); dv.setUint32(16, 16, true); dv.setUint16(20, 1, true);
    dv.setUint16(22, 1, true); dv.setUint32(24, sampleRate, true);
    dv.setUint32(28, sampleRate * 2, true); dv.setUint16(32, 2, true); dv.setUint16(34, 16, true);
    writeStr(36, "data"); dv.setUint32(40, n, true);
    const out = new Uint8Array(buf, 44);
    for (let i = 0; i < n; i++) out[i] = bin.charCodeAt(i);
    return URL.createObjectURL(new Blob([buf], {{ type: "audio/wav" }}));
  }}

  async function fetchGeminiTtsUrl(text, mood) {{
    const key = voiceState.geminiKey.trim();
    if (!key) return null;
    const cacheKey = `${{voiceState.geminiVoice}}|${{mood}}|${{text}}`;
    if (voiceState.cache.has(cacheKey)) return voiceState.cache.get(cacheKey);

    const moodHint = {{
      happy: "cheerful, bright, warm smile, lively Japanese VTuber maid talking to viewers",
      happy_blush: "flustered, super happy, giggling warmly, Japanese VTuber thanking for a Superchat",
      wide: "suddenly startled, high-energy gaming panic reacting to a boss attack",
      chibi: "extra playful, bubbly, cute teasing anime chibi voice",
      cozy: "soft, gentle, soothing late-night Japanese radio tone",
    }}[mood] || "friendly, natural, conversational Japanese anime VTuber streamer";

    // Official current Gemini 3.8 Flash TTS via Interactions API (returns complete RIFF WAV)
    const resp = await fetch("https://generativelanguage.googleapis.com/v1beta/interactions", {{
      method: "POST",
      headers: {{ "Content-Type": "application/json", "x-goog-api-key": key }},
      body: JSON.stringify({{
        model: "gemini-3.8-flash-tts",
        input: [{{
          type: "user_input",
          content: [{{
            type: "text",
            text: text,
            annotations: [{{ type: "speech_metadata", style: moodHint }}],
          }}],
        }}],
        response_format: {{ type: "audio" }},
        generation_config: {{
          speech_config: [{{ voice: voiceState.geminiVoice }}],
        }},
      }}),
    }});
    if (!resp.ok) throw new Error(`Gemini 3.8 TTS HTTP ${{resp.status}}`);
    const data = await resp.json();
    let b64 = null;
    for (const step of [...(data.steps || [])].reverse()) {{
      if (step.type === "model_output") {{
        for (const c of [...(step.content || [])].reverse()) {{
          if (c.type === "audio" && c.data) {{ b64 = c.data; break; }}
        }}
      }}
      if (b64) break;
    }}
    if (!b64) throw new Error("Gemini 3.8 TTS returned no audio block");
    const bin = atob(b64);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    const wavUrl = URL.createObjectURL(new Blob([bytes], {{ type: "audio/wav" }}));
    voiceState.cache.set(cacheKey, wavUrl);
    return wavUrl;
  }}

  async function askGeminiStreamerReply(userMsg) {{
    const key = voiceState.geminiKey.trim();
    if (!key || !voiceState.useGeminiBrain) return null;
    try {{
      const sys = `You are DeepSeekMaid (深海クジラメイド), a cheerful, cozy, affectionate Japanese anime whale-maid VTuber live streaming right now. Reply naturally in conversational Japanese (1 short sentence, under 42 Japanese chars) to the viewer's chat message. Return strict JSON: {{"jp":"natural Japanese streamer line","en":"natural short English subtitle","mood":"happy|happy_blush|wide|chibi|cozy"}}. No emojis.`;
      const resp = await fetch("https://generativelanguage.googleapis.com/v1beta/interactions", {{
        method: "POST",
        headers: {{ "Content-Type": "application/json", "x-goog-api-key": key }},
        body: JSON.stringify({{
          model: "gemini-4-hydrogen",
          input: `${{sys}}\nViewer message: ${{userMsg}}`,
          response_format: {{ type: "text", mime_type: "application/json" }},
          store: false,
        }}),
      }});
      if (!resp.ok) return null;
      const data = await resp.json();
      let raw = "";
      for (const step of (data.steps || [])) {{
        if (step.type === "model_output") {{
          for (const c of (step.content || [])) {{
            if (c.type === "text" && c.text) raw += c.text;
          }}
        }}
      }}
      const parsed = JSON.parse(raw);
      if (parsed?.jp && parsed?.en) return parsed;
    }} catch (_) {{}}
    return null;
  }}

  function pickBrowserVoice(langCode) {{
    if (!("speechSynthesis" in window)) return null;
    const voices = window.speechSynthesis.getVoices() || [];
    if (!voices.length) return null;
    const want = langCode === "ja" ? "ja" : "en";
    const prefs = want === "ja"
      ? ["Nanami", "Google 日本語", "Haruka", "Ayumi", "Kyoko", "ja-JP", "ja"]
      : ["Ava", "Jenny", "Ana", "Google US English", "Aria", "Zira", "en-US", "en"];
    for (const p of prefs) {{
      const hit = voices.find(v => (v.name + " " + v.lang).toLowerCase().includes(p.toLowerCase()));
      if (hit) return hit;
    }}
    return voices.find(v => (v.lang || "").toLowerCase().startsWith(want)) || voices[0];
  }}
  if ("speechSynthesis" in window) {{
    window.speechSynthesis.onvoiceschanged = () => pickBrowserVoice(voiceState.lang);
  }}

  function stopAllVoice() {{
    voiceState.speakSeq++;
    voiceState.usingLiveFft = false;
    try {{ voiceAudio.pause(); voiceAudio.currentTime = 0; }} catch (_) {{}}
    try {{ if ("speechSynthesis" in window) window.speechSynthesis.cancel(); }} catch (_) {{}}
    if (bgmEnabled) bgmAudio.volume = 0.20;
  }}

  function sampleVoiceFft() {{
    if (!voiceState.usingLiveFft || !voiceState.analyser || voiceAudio.paused) return false;
    voiceState.analyser.getByteFrequencyData(voiceState.freqBins);
    const bins = voiceState.freqBins;
    const sr = voiceState.audioCtx ? voiceState.audioCtx.sampleRate : 48000;
    const hzPerBin = sr / 512;
    const bandAvg = (lo, hi) => {{
      const a = Math.max(1, Math.floor(lo / hzPerBin));
      const b = Math.min(bins.length - 1, Math.ceil(hi / hzPerBin));
      let s = 0, c = 0;
      for (let i = a; i <= b; i++) {{ s += bins[i]; c++; }}
      return c ? (s / c) / 255 : 0;
    }};
    const low  = bandAvg(220, 750);   // A / O / U body
    const mid  = bandAvg(750, 1650);  // A / E openness
    const high = bandAvg(1650, 3600); // I / E crisp brightness
    const rms  = Math.min(1.0, (low * 0.45 + mid * 0.40 + high * 0.25) * 3.1);
    const gated = rms < 0.08 ? 0 : Math.min(1.0, (rms - 0.06) * 1.25);
    voiceState.fftOpen += (gated - voiceState.fftOpen) * 0.42;
    const tot = low + mid + high + 0.001;
    const lr = low / tot, mr = mid / tot, hr = high / tot;
    voiceState.fftVowels.a = voiceState.fftOpen * Math.min(1, mr * 1.8);
    voiceState.fftVowels.o = voiceState.fftOpen * Math.min(1, lr * 1.5);
    voiceState.fftVowels.i = voiceState.fftOpen * Math.min(1, hr * 1.9);
    voiceState.fftVowels.e = voiceState.fftOpen * Math.min(1, (mr + hr) * 0.9);
    voiceState.fftVowels.u = voiceState.fftOpen * Math.min(1, lr * 0.85);
    return true;
  }}

  document.getElementById("btnTestVoice").addEventListener("click", () => {{
    speakLine(
      "あ、テストテスト〜！声ちゃんと聞こえてるかな？今日も楽しくおしゃべりしようね！",
      "Mic check, mic check! Can everyone hear me clearly? Let's have a fun stream today!",
      "happy", "front", 4200, "greeting"
    );
  }});

  // =========================================================
  // SAME-ORIGIN REAL 4K WEBGL2 LIVE2D BRIDGE
  // =========================================================
  function connectLiveActor() {{
    let tries = 0;
    const timer = setInterval(() => {{
      tries++;
      try {{
        const cw = actorFrame.contentWindow;
        if (!cw) return;
        const ok = cw.eval(`typeof TARGET_P !== "undefined" && typeof EXPR_TARGET !== "undefined" && typeof RIG !== "undefined" && typeof snapStageToPoint === "function"`);
        if (ok) {{
          clearInterval(timer);
          cw.eval(`(() => {{
            const st = document.createElement("style");
            st.textContent = "html,body{{background:transparent!important;overflow:hidden!important;}} #obsToast,.toast,#streamerDock,#obsQuickCard,#btnShowControls,#obsRemoteDeck,.obs-toast{{display:none!important;opacity:0!important;pointer-events:none!important;}}";
            document.head.appendChild(st);
            if (typeof applyStageBackdrop === "function") applyStageBackdrop("studio-transparent", false);
            mode = "manual";
            const cb = document.getElementById("chkAutoBlink"); if (cb) cb.checked = true;
            const br = document.getElementById("chkAutoBreath"); if (br) br.checked = true;

            window.__LIVE_ACTOR__ = {{
              setPose(pose) {{
                for (const [k, v] of Object.entries(pose)) {{
                  if (k in TARGET_P) TARGET_P[k] = v;
                }}
              }},
              setExprs(map) {{
                for (const ex of (RIG.expressions || [])) {{
                  const want = Object.prototype.hasOwnProperty.call(map, ex.id) ? !!map[ex.id] : !!ex.default;
                  EXPR_TARGET[ex.id] = want;
                }}
              }},
              setFrame(preset) {{
                try {{ window.dispatchEvent(new Event("resize")); }} catch (_) {{}}
                const doSnap = () => {{
                  const lm = RIG.landmarks || {{}};
                  const head = lm.head || {{}};
                  const cx = (head.center && head.center[0]) || (CANVAS_W * 0.5);
                  const cy = (head.center && head.center[1]) || (CANVAS_H * 0.18);
                  if (preset === "full") {{
                    snapStageToPoint(cx, cy + CANVAS_H * 0.27, 1.32);
                  }} else if (preset === "chat_bust") {{
                    snapStageToPoint(cx, cy + CANVAS_H * 0.068, 2.34);
                  }} else if (preset === "game_corner") {{
                    snapStageToPoint(cx, cy + CANVAS_H * 0.056, 2.68);
                  }} else if (preset === "portrait") {{
                    snapStageToPoint(cx, cy + CANVAS_H * 0.082, 2.25);
                  }} else if (preset === "chibi") {{
                    snapStageToPoint(CANVAS_W * 0.5, CANVAS_H * 0.56, 2.05);
                  }}
                }};
                doSnap();
                requestAnimationFrame(doSnap);
                setTimeout(doSnap, 120);
              }}
            }};
          }})();`);
          liveActor = cw.__LIVE_ACTOR__;
          actorFrame.classList.add("ready");
          fbSprite.classList.add("hidden");
          actorDot.classList.remove("loading");
          actorTxt.textContent = "Real 4K WebGL2 Live2D Connected (60fps)";
          applySceneActorLayout(currentScene);
        }}
      }} catch (err) {{
        if (tries > 20) {{
          clearInterval(timer);
          actorDot.classList.remove("loading");
          actorTxt.textContent = "Animated Sprite Mode (Serve via HTTP for Live WebGL2)";
        }}
      }}
      if (tries > 90) clearInterval(timer);
    }}, 130);
  }}
  actorFrame.addEventListener("load", connectLiveActor);
  setTimeout(connectLiveActor, 400);

  function applySceneActorLayout(scene) {{
    actorSlot.className = "";
    if (scene === "loading") {{
      actorSlot.classList.add("hidden-actor");
      return;
    }}
    actorSlot.classList.add("pos-" + scene);
    const frameMap = {{
      waiting: "full",
      chatting: "chat_bust",
      gaming: "game_corner",
      brb: "portrait",
      ending: "portrait",
    }};
    const sprMap = {{
      waiting: SPRITES.full,
      chatting: SPRITES.bust,
      gaming: SPRITES.bust,
      brb: SPRITES.blush,
      ending: SPRITES.happy,
    }};
    fbSprite.src = sprMap[scene] || SPRITES.bust;
    if (liveActor) {{
      liveActor.setFrame(frameMap[scene] || "chat_bust");
      if (scene === "brb") setMoodExpr("blush", 99999);
      else if (scene === "ending") setMoodExpr("happy", 99999);
      else setMoodExpr("neutral", 0);
    }}
  }}

  // =========================================================
  // VTUBER BEHAVIORAL ACTING BRAIN (A/I/U/E/O LIP-SYNC + GAZE + MOODS)
  // =========================================================
  const brain = {{
    lookX: 0, lookY: 0, targetLookX: 0, targetLookY: 0,
    bodyTilt: 0, targetBodyTilt: 0,
    speaking: false, speakStart: 0, speakDur: 0, speakTokens: [],
    exprUntil: 0, activeMood: "neutral",
    glanceUntil: 0,
    nodImpulse: 0,
  }};

  const VOWEL_MAP = {{
    a: /[あかさたなはまやらわがざだばぱぁゃアカサタナハマヤラワガザダバパaA]/,
    i: /[いきしちにひみりぎじぢびぴぃイキシチニヒミリギジヂビピiIyY]/,
    u: /[うくすつぬふむゆるぐずづぶぷぅゅウクスツヌフムユルグズヅブプuUwW]/,
    e: /[えけせてねへめれげぜでべぺぇエケセテネヘメレゲゼデベペeE]/,
    o: /[おこそとのほもよろをごぞどぼぽぉょオコソトノホモヨロヲゴゾドボポoO]/,
  }};
  function tokenizeVowels(text) {{
    const out = [];
    for (const ch of text) {{
      if (/[、。・！!？?〜~\\s]/.test(ch)) {{ out.push("_"); continue; }}
      let v = "a";
      for (const [k, re] of Object.entries(VOWEL_MAP)) {{ if (re.test(ch)) {{ v = k; break; }} }}
      out.push(v);
    }}
    return out.length ? out : ["a", "i", "u", "e", "o"];
  }}

  function setMoodExpr(mood, holdMs = 3400) {{
    brain.activeMood = mood;
    brain.exprUntil = holdMs > 0 ? performance.now() + holdMs : 0;
    const ex = {{ expr_headband: true }};
    if (mood === "happy")      {{ ex.expr_happy = true; }}
    else if (mood === "blush") {{ ex.expr_blush = true; }}
    else if (mood === "happy_blush") {{ ex.expr_happy = true; ex.expr_blush = true; }}
    else if (mood === "wide")  {{ ex.expr_wide = true; ex.expr_lean = true; }}
    else if (mood === "chibi") {{ ex.expr_chibi = true; ex.expr_happy = true; }}
    else if (mood === "cozy")  {{ ex.expr_half = true; ex.expr_blush = true; }}
    if (liveActor) {{
      liveActor.setExprs(ex);
      if (mood === "chibi") liveActor.setFrame("chibi");
      else if (currentScene === "chatting") liveActor.setFrame("chat_bust");
    }}
    // Fallback sprite mirror
    if (!liveActor) {{
      if (mood === "happy" || mood === "happy_blush") fbSprite.src = SPRITES.happy;
      else if (mood === "blush" || mood === "cozy") fbSprite.src = SPRITES.blush;
      else if (mood === "wide") fbSprite.src = SPRITES.wide;
      else if (mood === "chibi") fbSprite.src = SPRITES.chibi;
      else fbSprite.src = currentScene === "waiting" ? SPRITES.full : SPRITES.bust;
      fbSprite.style.transform = "scale(1.04) translateY(-8px)";
      setTimeout(() => fbSprite.style.transform = "", 240);
    }}
  }}

  function glanceAt(dir = "chat", ms = 1800) {{
    brain.glanceUntil = performance.now() + ms;
    if (dir === "chat") {{ brain.targetLookX = 16; brain.targetLookY = -3; brain.targetBodyTilt = 5; }}
    else if (dir === "game") {{ brain.targetLookX = -18; brain.targetLookY = 4; brain.targetBodyTilt = -6; }}
    else {{ brain.targetLookX = 0; brain.targetLookY = 2; brain.targetBodyTilt = 0; }}
  }}

  const subDock = document.getElementById("subtitleDock");
  const subJp   = document.getElementById("subJp");
  const subEn   = document.getElementById("subEn");
  const subMood = document.getElementById("subMood");
  const micBadge = document.getElementById("micLiveBadge");
  const micVuFill = document.getElementById("micVuFill");
  let subHideTimer = null;

  function speakLine(jp, en, mood = "happy", look = "front", durMs = 3800, clipId = null) {{
    stopAllVoice();
    const mySeq = voiceState.speakSeq;
    const spokenText = voiceState.lang === "en" ? en : jp;

    brain.speaking = true;
    brain.speakStart = performance.now();
    brain.speakDur = durMs;
    brain.speakTokens = tokenizeVowels(spokenText);
    brain.nodImpulse = 1.0;
    if (mood) setMoodExpr(mood, durMs + 1400);
    glanceAt(look, durMs + 600);
    if (bgmEnabled) bgmAudio.volume = 0.08;

    subDock.className = "subtitle-dock";
    if (currentScene === "gaming") subDock.classList.add("pos-gaming");
    else if (currentScene === "waiting" || currentScene === "ending") subDock.classList.add("pos-center");
    subJp.textContent = "「" + jp + "」";
    subEn.textContent = en;
    subMood.textContent = (mood || "TALK").toUpperCase().replace("_", " + ");
    subDock.classList.add("show");
    micBadge.classList.add("speaking");

    const finishSpeaking = () => {{
      if (mySeq !== voiceState.speakSeq) return;
      brain.speaking = false;
      voiceState.usingLiveFft = false;
      subDock.classList.remove("show");
      micBadge.classList.remove("speaking");
      if (bgmEnabled) bgmAudio.volume = 0.20;
    }};

    clearTimeout(subHideTimer);
    subHideTimer = setTimeout(finishSpeaking, durMs + 600);

    if (!voiceEnabled) return;

    const playAudioUrl = (url) => {{
      if (mySeq !== voiceState.speakSeq) return;
      ensureVoiceAnalyser();
      voiceAudio.src = url;
      voiceAudio.onloadedmetadata = () => {{
        if (mySeq !== voiceState.speakSeq) return;
        const realMs = Math.max(1200, Math.round((voiceAudio.duration || 4.5) * 1000));
        brain.speakDur = realMs;
        clearTimeout(subHideTimer);
        subHideTimer = setTimeout(finishSpeaking, realMs + 350);
      }};
      voiceAudio.onended = finishSpeaking;
      voiceAudio.onerror = () => {{ voiceState.usingLiveFft = false; }};
      voiceState.usingLiveFft = true;
      const playPromise = voiceAudio.play();
      if (playPromise && typeof playPromise.then === "function") {{
        playPromise.then(() => {{
          audioUnlockPill.classList.remove("show");
        }}).catch(() => {{
          voiceState.usingLiveFft = false;
          voiceState.pendingReplay = {{ jp, en, mood, look, durMs, clipId }};
          audioUnlockPill.classList.add("show");
        }});
      }}
    }};

    const playBrowserTts = () => {{
      if (mySeq !== voiceState.speakSeq || !("speechSynthesis" in window)) return;
      // Only fall back to Browser SpeechSynthesis if an actual matching language voice exists (never speak JP with English Zira!)
      const v = pickBrowserVoice(voiceState.lang);
      if (voiceState.lang === "ja" && (!v || !(v.lang || "").toLowerCase().startsWith("ja"))) return;
      try {{
        const u = new SpeechSynthesisUtterance(spokenText);
        if (v) u.voice = v;
        u.lang = voiceState.lang === "ja" ? "ja-JP" : "en-US";
        u.rate = voiceState.lang === "ja" ? 1.06 : 1.03;
        u.pitch = 1.14;
        u.onboundary = () => {{
          if (mySeq === voiceState.speakSeq) brain.nodImpulse = Math.max(brain.nodImpulse, 0.35);
        }};
        u.onend = () => setTimeout(finishSpeaking, 220);
        clearTimeout(subHideTimer);
        subHideTimer = setTimeout(finishSpeaking, Math.max(durMs + 2200, 7400));
        window.speechSynthesis.speak(u);
      }} catch (_) {{}}
    }};

    const wantGemini = !!voiceState.geminiKey.trim() && (voiceState.engine === "auto" || voiceState.engine === "gemini");
    const bakedEntry = clipId && voiceState.preManifest?.[clipId];
    if (wantGemini) {{
      fetchGeminiTtsUrl(spokenText, mood)
        .then(url => {{ if (url) playAudioUrl(url); else if (bakedEntry?.file) playAudioUrl(bakedEntry.file); else playBrowserTts(); }})
        .catch(() => {{ if (bakedEntry?.file) playAudioUrl(bakedEntry.file); else playBrowserTts(); }});
    }} else if (bakedEntry?.file && voiceState.lang === "ja") {{
      playAudioUrl(bakedEntry.file);
    }} else if (voiceState.lang === "ja" && voiceState.preManifest?.reply_general?.file) {{
      playAudioUrl(voiceState.preManifest.reply_general.file);
    }} else {{
      playBrowserTts();
    }}
  }}

  // =========================================================
  // LIVE INTERACTIVE CHAT & ALERT ENGINE
  // =========================================================
  const chatMain = document.getElementById("chatFeedMain");
  const chatGame = document.getElementById("chatFeedGame");
  const alertRibbon = document.getElementById("alertRibbon");
  let alertTimer = null;

  function pushChat(author, text, opts = {{}}) {{
    const makeEl = () => {{
      const d = document.createElement("div");
      d.className = "chat-line" + (opts.super ? " super" : "") + (opts.you ? " you" : "");
      const badge = opts.badge
        ? `<span class="chat-badge-tag ${{opts.you ? "you" : ""}}">${{opts.badge}}</span>`
        : "";
      const heart = opts.super ? `<span style="width:16px;height:16px;color:#FF6BA9;display:inline-block;">{SVG_HEART}</span>` : "";
      const amt = opts.amount ? ` · ${{opts.amount}}` : "";
      d.innerHTML = `<div class="chat-author">${{heart}}${{badge}}<span>${{author}}${{amt}}</span></div><div class="chat-text"></div>`;
      d.querySelector(".chat-text").textContent = text;
      return d;
    }};
    [chatMain, chatGame].forEach((feed, i) => {{
      feed.appendChild(makeEl());
      const maxN = i === 0 ? 7 : 4;
      while (feed.children.length > maxN) feed.removeChild(feed.firstChild);
    }});
    if (!brain.speaking && (currentScene === "chatting" || currentScene === "gaming")) {{
      glanceAt("chat", 1100);
    }}
  }}

  function showAlert(kicker, author, msg) {{
    document.getElementById("alertKicker").textContent = kicker;
    document.getElementById("alertMain").textContent = author;
    document.getElementById("alertMsg").textContent = msg;
    alertRibbon.classList.add("show");
    spawnFloatingReactions(16, "superchat");
    spawnComicBurst(960, 145, "#3CE6FF", "#FF6BA9");
    clearTimeout(alertTimer);
    alertTimer = setTimeout(() => alertRibbon.classList.remove("show"), 4200);
  }}

  // Seed initial lively chat lines cleanly
  [
    ["深海ペンギン", "こんクジラ！配信待ってたよ〜！！", {{ badge: "MOD", silent: true }}],
    ["AquaSoda_JP", "レースとハーフトーンの抜け感が最高すぎる…！", {{ silent: true }}],
    ["BlueStar_VT", "The live jelly eyes + open layout look so clean!!", {{ silent: true }}],
    ["しらすメイド推し", "おめめぷるぷるで一生見てられる〜", {{ silent: true }}],
  ].forEach(([a, t, o]) => pushChat(a, t, o));

  // Ambient organic viewer chatter pool
  const AMBIENT_CHAT = [
    ["Kujira_Fan99", "The scalloped maid lace trim fits her so well!"],
    ["深海お茶会メンバー", "枠がすっきりしててめちゃくちゃ見やすい！"],
    ["AquaSoda_JP", "まばたきするたび瞳がぷるぷる動いてるのかわいいｗ"],
    ["StarGazer_EN", "Love how she actually glances over at chat!!"],
    ["深海ペンギン", "コメント全部ちゃんと読んでくれてありがとう〜", {{ badge: "MOD" }}],
    ["ミントティー推し", "深海メイド喫茶いきたすぎる…"],
    ["OceanPulse", "Wait the halftone stinger wipe is SO clean!!"],
  ];
  let ambientIdx = 0;
  setInterval(() => {{
    if (currentScene === "chatting" || currentScene === "gaming") {{
      const [a, t, o] = AMBIENT_CHAT[ambientIdx % AMBIENT_CHAT.length];
      ambientIdx++;
      pushChat(a, t, o || {{}});
      viewerCount += Math.floor(Math.random() * 7) - 2;
      document.getElementById("viewerCount").textContent = viewerCount.toLocaleString();
    }}
  }}, 3600);

  // =========================================================
  // 60FPS HIGH-JUICE MOTION GRAPHICS CANVAS (STINGER + BURSTS + REACTIONS)
  // =========================================================
  const mgCanvas = document.getElementById("mgCanvas");
  const mgCtx    = mgCanvas.getContext("2d");
  const THEME_STINGER = {{
    atelier:  {{ c1: "#172352", c2: "#3672FF", c3: "#3CE6FF", accent: "#FF6BA9", text: "#FFFFFF" }},
    midnight: {{ c1: "#050A1F", c2: "#132A73", c3: "#3CE6FF", accent: "#FF85BC", text: "#FAFDFF" }},
    pastel:   {{ c1: "#3D5299", c2: "#73A9FF", c3: "#FF9EC7", accent: "#FFFDFB", text: "#FFFDFB" }},
    manga:    {{ c1: "#0E173B", c2: "#245BFF", c3: "#00DCFF", accent: "#FF549F", text: "#FFFFFF" }},
  }};

  const stinger = {{ active: false, start: 0, dur: 940, swapped: false, onMid: null }};
  const floaters = [];
  const bursts   = [];

  function playStinger(onMidpoint) {{
    if (stinger.active) {{ if (onMidpoint) onMidpoint(); return; }}
    stinger.active = true;
    stinger.start = performance.now();
    stinger.swapped = false;
    stinger.onMid = onMidpoint;
  }}

  function spawnFloatingReactions(count = 10, kind = "heart") {{
    const palette = currentTheme === "pastel" ? ["#FF8FC0", "#6CA4FF", "#7AEBFF"] : ["#3CE6FF", "#FF6BA9", "#FFFFFF", "#85B4FF"];
    const baseX = currentScene === "gaming" ? 1360 : (currentScene === "chatting" ? 1140 : 1020);
    const spanX = currentScene === "gaming" ? 150 : 175;
    for (let i = 0; i < count; i++) {{
      floaters.push({{
        x: baseX + Math.random() * spanX,
        y: 960 + Math.random() * 110,
        vx: (Math.random() - 0.5) * 32,
        vy: -(160 + Math.random() * 170),
        size: 16 + Math.random() * 18,
        rot: (Math.random() - 0.5) * 0.6,
        phase: Math.random() * Math.PI * 2,
        life: 0, maxLife: 2.2 + Math.random() * 1.1,
        color: palette[i % palette.length],
        shape: (i % 3 === 0) ? "star" : "heart",
      }});
    }}
  }}

  function spawnComicBurst(x, y, c1 = "#3CE6FF", c2 = "#FF6BA9") {{
    bursts.push({{ x, y, life: 0, maxLife: 0.55, c1, c2 }});
  }}

  function drawStar(ctx, x, y, r, color, stroke = "#172352") {{
    ctx.beginPath();
    for (let i = 0; i < 8; i++) {{
      const ang = (i * Math.PI) / 4;
      const rad = i % 2 === 0 ? r : r * 0.34;
      const px = x + Math.cos(ang) * rad, py = y + Math.sin(ang) * rad;
      if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
    }}
    ctx.closePath(); ctx.fillStyle = color; ctx.fill();
    ctx.lineWidth = 2.4; ctx.strokeStyle = stroke; ctx.stroke();
  }}

  function drawHeart(ctx, x, y, r, color) {{
    ctx.save(); ctx.translate(x, y); ctx.scale(r / 16, r / 16);
    ctx.beginPath();
    ctx.moveTo(0, 11);
    ctx.bezierCurveTo(-14, 2, -16, -10, -7, -11);
    ctx.bezierCurveTo(-2, -11, 0, -6, 0, -5);
    ctx.bezierCurveTo(0, -6, 2, -11, 7, -11);
    ctx.bezierCurveTo(16, -10, 14, 2, 0, 11);
    ctx.closePath(); ctx.fillStyle = color; ctx.fill();
    ctx.lineWidth = 2.4; ctx.strokeStyle = "#172352"; ctx.stroke();
    ctx.restore();
  }}

  function drawVectorWhale(ctx, x, y, sc, rot = 0) {{
    ctx.save(); ctx.translate(x, y); ctx.rotate(rot); ctx.scale(sc, sc);
    ctx.beginPath();
    ctx.moveTo(-44, 8);
    ctx.bezierCurveTo(-44, -18, -20, -30, 8, -30);
    ctx.bezierCurveTo(36, -30, 50, -16, 52, 2);
    ctx.lineTo(68, -14); ctx.quadraticCurveTo(66, 2, 58, 10);
    ctx.quadraticCurveTo(68, 16, 72, 24); ctx.quadraticCurveTo(58, 22, 48, 14);
    ctx.bezierCurveTo(38, 26, 20, 30, 0, 30);
    ctx.bezierCurveTo(-28, 30, -44, 22, -44, 8);
    ctx.closePath();
    ctx.fillStyle = "#3672FF"; ctx.fill();
    ctx.lineWidth = 5; ctx.strokeStyle = "#172352"; ctx.lineJoin = "round"; ctx.stroke();
    // Belly
    ctx.beginPath(); ctx.ellipse(-4, 20, 26, 9, 0, 0, Math.PI); ctx.fillStyle = "#E0F2FF"; ctx.fill();
    // Eye + blush
    ctx.beginPath(); ctx.arc(-20, -2, 5.5, 0, Math.PI * 2); ctx.fillStyle = "#172352"; ctx.fill();
    ctx.beginPath(); ctx.arc(-22, -4, 2.1, 0, Math.PI * 2); ctx.fillStyle = "#FFFFFF"; ctx.fill();
    ctx.beginPath(); ctx.ellipse(-10, 7, 6.5, 3.2, 0, 0, Math.PI * 2); ctx.fillStyle = "rgba(255,133,188,0.8)"; ctx.fill();
    // Aqua water spout
    ctx.strokeStyle = "#3CE6FF"; ctx.lineWidth = 4.5; ctx.lineCap = "round";
    ctx.beginPath(); ctx.moveTo(4, -30); ctx.quadraticCurveTo(2, -44, -10, -42); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(8, -30); ctx.quadraticCurveTo(10, -44, 22, -42); ctx.stroke();
    ctx.restore();
  }}

  function renderMotionGraphics(now, dt) {{
    mgCtx.clearRect(0, 0, 1920, 1080);

    // 1. Floating viewer reaction particles (hearts & stars)
    for (let i = floaters.length - 1; i >= 0; i--) {{
      const p = floaters[i];
      p.life += dt;
      if (p.life >= p.maxLife) {{ floaters.splice(i, 1); continue; }}
      const u = p.life / p.maxLife;
      p.x += (p.vx + Math.sin(p.life * 5 + p.phase) * 35) * dt;
      p.y += p.vy * dt;
      const alpha = u < 0.15 ? u / 0.15 : (u > 0.72 ? (1 - u) / 0.28 : 1);
      const pop = u < 0.18 ? 0.5 + 0.65 * Math.sin((u / 0.18) * Math.PI * 0.65) : 1.0;
      mgCtx.save(); mgCtx.globalAlpha = Math.max(0, Math.min(1, alpha));
      if (p.shape === "star") drawStar(mgCtx, p.x, p.y, p.size * pop, p.color);
      else drawHeart(mgCtx, p.x, p.y, p.size * pop, p.color);
      mgCtx.restore();
    }}

    // 2. 12fps-stepped Comic Impact Bursts
    for (let i = bursts.length - 1; i >= 0; i--) {{
      const b = bursts[i];
      b.life += dt;
      if (b.life >= b.maxLife) {{ bursts.splice(i, 1); continue; }}
      const u = Math.floor((b.life / b.maxLife) * 8) / 8; // crisp anime 12fps posterize!
      mgCtx.save(); mgCtx.translate(b.x, b.y);
      mgCtx.globalAlpha = 1 - u;
      for (let k = 0; k < 12; k++) {{
        const a = (k / 12) * Math.PI * 2 + u * 0.4;
        const r1 = 36 + u * 110, r2 = r1 + 42 * (1 - u * 0.5);
        mgCtx.strokeStyle = k % 2 === 0 ? b.c1 : b.c2;
        mgCtx.lineWidth = 6 * (1 - u * 0.5); mgCtx.lineCap = "round";
        mgCtx.beginPath();
        mgCtx.moveTo(Math.cos(a) * r1, Math.sin(a) * r1);
        mgCtx.lineTo(Math.cos(a) * r2, Math.sin(a) * r2);
        mgCtx.stroke();
      }}
      mgCtx.restore();
    }}

    // 3. 60FPS ANIMATED HALFTONE WHALE STINGER TRANSITION
    if (stinger.active) {{
      const u = Math.min(1, (now - stinger.start) / stinger.dur);
      if (u >= 0.47 && !stinger.swapped) {{
        stinger.swapped = true;
        if (stinger.onMid) stinger.onMid();
      }}
      if (u >= 1) {{ stinger.active = false; return; }}
      const pal = THEME_STINGER[currentTheme] || THEME_STINGER.atelier;
      const easeInOut = t => t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;

      // 3 staggered diagonal halftone swipe bands
      [
        {{ col: pal.c3, d: 0.00 }},
        {{ col: pal.c2, d: 0.05 }},
        {{ col: pal.c1, d: 0.10 }},
      ].forEach((band, idx) => {{
        const bu = Math.max(0, Math.min(1, (u - band.d) / (1 - band.d * 1.4)));
        // Sweep right-to-left across 1920+400 slant
        const headX = bu < 0.5
          ? 2260 - easeInOut(bu * 2) * 2600
          : -340;
        const tailX = bu < 0.5
          ? 2460
          : 2460 - easeInOut((bu - 0.5) * 2) * 2860;
        if (tailX <= headX) return;
        mgCtx.save();
        mgCtx.beginPath();
        mgCtx.moveTo(headX + 260, 0);
        mgCtx.lineTo(tailX + 260, 0);
        mgCtx.lineTo(tailX, 1080);
        mgCtx.lineTo(headX, 1080);
        mgCtx.closePath();
        mgCtx.fillStyle = band.col;
        mgCtx.fill();

        // Signature Ben-Day Halftone Dots inside middle/dark bands!
        if (idx === 1 || idx === 2) {{
          mgCtx.clip();
          mgCtx.fillStyle = idx === 2 ? "rgba(60, 230, 255, 0.22)" : "rgba(255, 255, 255, 0.20)";
          const sp = 42;
          const rDot = 6 + 6 * Math.sin(bu * Math.PI);
          for (let gx = -40; gx < 1980; gx += sp) {{
            for (let gy = -40; gy < 1120; gy += sp) {{
              mgCtx.beginPath();
              mgCtx.arc(gx + ((gy / sp) % 2) * 20, gy, rDot, 0, Math.PI * 2);
              mgCtx.fill();
            }}
          }}
        }}
        mgCtx.restore();
      }});

      // Peak-cover spring emblem: Soaring Vector Whale + Multi-Color DEEPSEEK MAID Crest!
      if (u > 0.22 && u < 0.78) {{
        const lu = (u - 0.22) / 0.56;
        const spring = lu < 0.35
          ? (lu / 0.35) * 1.15
          : (lu < 0.52 ? 1.15 - ((lu - 0.35) / 0.17) * 0.15 : (lu > 0.78 ? 1 - (lu - 0.78) / 0.22 : 1));
        const sc = Math.max(0.01, spring);
        mgCtx.save();
        mgCtx.translate(960, 520);
        mgCtx.scale(sc, sc);
        mgCtx.rotate(-0.04);

        // Radial speedline burst behind emblem (12fps anime feel!)
        const stepAng = Math.floor(u * 24) * 0.14;
        mgCtx.strokeStyle = "rgba(60,230,255,0.45)";
        mgCtx.lineWidth = 7;
        for (let s = 0; s < 14; s++) {{
          const a = (s / 14) * Math.PI * 2 + stepAng;
          mgCtx.beginPath();
          mgCtx.moveTo(Math.cos(a) * 190, Math.sin(a) * 190);
          mgCtx.lineTo(Math.cos(a) * 440, Math.sin(a) * 440);
          mgCtx.stroke();
        }}

        drawVectorWhale(mgCtx, 0, -90, 2.35, -0.06 + Math.sin(lu * Math.PI * 2) * 0.08);
        mgCtx.font = "900 84px 'Fredoka','M PLUS Rounded 1c',sans-serif";
        mgCtx.textAlign = "center"; mgCtx.lineJoin = "round";
        mgCtx.lineWidth = 22; mgCtx.strokeStyle = "#172352";
        mgCtx.strokeText("DEEPSEEK MAID", 0, 96);
        mgCtx.lineWidth = 10; mgCtx.strokeStyle = "#FFFFFF";
        mgCtx.strokeText("DEEPSEEK MAID", 0, 96);
        mgCtx.fillStyle = pal.c3;
        mgCtx.fillText("DEEPSEEK MAID", 0, 96);

        mgCtx.font = "900 32px 'M PLUS Rounded 1c',sans-serif";
        mgCtx.lineWidth = 9; mgCtx.strokeStyle = "#172352";
        mgCtx.strokeText("深海クジラメイド · LIVE STREAM", 0, 148);
        mgCtx.fillStyle = "#FFFFFF";
        mgCtx.fillText("深海クジラメイド · LIVE STREAM", 0, 148);

        drawStar(mgCtx, -360, -40, 28, pal.accent);
        drawStar(mgCtx,  375,  30, 24, "#FFFFFF");
        mgCtx.restore();
      }}

      // Crisp 1-frame translucent cyan impact flash right on scene swap!
      if (u >= 0.45 && u <= 0.51) {{
        mgCtx.fillStyle = "rgba(150, 242, 255, 0.34)";
        mgCtx.fillRect(0, 0, 1920, 1080);
      }}
    }}
  }}

  // =========================================================
  // LIVE 60FPS ANIME ARCADE GAME INSIDE SCENE 4's 1408x792 CUTOUT
  // =========================================================
  const gCanvas = document.getElementById("gameSimCanvas");
  const gCtx    = gCanvas.getContext("2d");
  const game = {{
    t: 0, score: 48200, combo: 18, bossHp: 0.64,
    px: 290, py: 420, targetPy: 420,
    trail: [], pearls: [], bullets: [],
    bossAlert: 0, dodgeBanner: 0, flash: 0,
  }};
  for (let i = 0; i < 9; i++) {{
    game.pearls.push({{ x: 400 + i * 130, y: 180 + (i * 97) % 440, r: 12 }});
  }}

  function triggerGameBossDodge() {{
    game.bossAlert = 1.1; // 1.1s laser warning -> clutch dash!
    setTimeout(() => {{
      game.targetPy = game.py > 390 ? 220 : 580;
      game.dodgeBanner = 1.65;
      game.flash = 1.0;
      game.score += 1500;
      game.combo += 5;
      game.bossHp = Math.max(0.12, game.bossHp - 0.14);
      spawnComicBurst(720, 420, "#3CE6FF", "#FF6BA9");
      spawnFloatingReactions(12, "dodge");
    }}, 900);
  }}

  function renderGameSim(dt) {{
    if (currentScene !== "gaming") return;
    game.t += dt;
    const W = 1408, H = 792;

    // Deep-sea anime arcade gradient
    const bg = gCtx.createLinearGradient(0, 0, 0, H);
    bg.addColorStop(0, "#0A1845"); bg.addColorStop(0.55, "#153282"); bg.addColorStop(1, "#091334");
    gCtx.fillStyle = bg; gCtx.fillRect(0, 0, W, H);

    // Light shafts + parallax seabed mountains
    gCtx.save();
    for (let i = 0; i < 4; i++) {{
      const sx = ((i * 390 - game.t * 36) % (W + 300) + W + 300) % (W + 300) - 150;
      gCtx.fillStyle = "rgba(60, 230, 255, 0.055)";
      gCtx.beginPath(); gCtx.moveTo(sx, 0); gCtx.lineTo(sx + 130, 0); gCtx.lineTo(sx - 60, H); gCtx.lineTo(sx - 190, H); gCtx.closePath(); gCtx.fill();
    }}
    gCtx.fillStyle = "#0C1E59";
    gCtx.beginPath(); gCtx.moveTo(0, H);
    for (let x = 0; x <= W; x += 64) {{
      gCtx.lineTo(x, H - 110 - Math.sin((x + game.t * 140) * 0.008) * 38 - Math.cos((x + game.t * 90) * 0.017) * 20);
    }}
    gCtx.lineTo(W, H); gCtx.closePath(); gCtx.fill();
    gCtx.restore();

    // Smooth auto-pilot whale spirit player weaving
    if (game.bossAlert <= 0) {{
      game.targetPy = 396 + Math.sin(game.t * 1.9) * 165 + Math.cos(game.t * 3.1) * 45;
    }}
    game.py += (game.targetPy - game.py) * Math.min(1, dt * 8.5);
    game.trail.push({{ x: game.px, y: game.py }});
    if (game.trail.length > 18) game.trail.shift();

    // Glowing cyan ribbon trail
    for (let i = 1; i < game.trail.length; i++) {{
      const u = i / game.trail.length;
      gCtx.strokeStyle = `rgba(60, 230, 255, ${{(u * 0.65).toFixed(2)}})`;
      gCtx.lineWidth = u * 18; gCtx.lineCap = "round";
      gCtx.beginPath();
      gCtx.moveTo(game.trail[i - 1].x - (game.trail.length - i) * 11, game.trail[i - 1].y);
      gCtx.lineTo(game.trail[i].x - (game.trail.length - i - 1) * 11, game.trail[i].y);
      gCtx.stroke();
    }}

    // Collectible aqua pearls
    game.pearls.forEach(p => {{
      p.x -= 270 * dt;
      if (p.x < -30) {{ p.x = W + 40; p.y = 140 + Math.random() * 500; }}
      const dist = Math.hypot(p.x - game.px, p.y - game.py);
      if (dist < 46) {{ p.x = W + 60; game.score += 100; game.combo++; }}
      gCtx.beginPath(); gCtx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
      gCtx.fillStyle = "#96F2FF"; gCtx.fill();
      gCtx.lineWidth = 3; gCtx.strokeStyle = "#3672FF"; gCtx.stroke();
    }});

    // Abyssal Jellyfish Boss on right
    const bx = 1140, by = 380 + Math.sin(game.t * 2.1) * 90;
    gCtx.save(); gCtx.translate(bx, by);
    // Boss glow
    const bglow = gCtx.createRadialGradient(0, 0, 10, 0, 0, 140);
    bglow.addColorStop(0, "rgba(255, 107, 169, 0.42)"); bglow.addColorStop(1, "rgba(255,107,169,0)");
    gCtx.fillStyle = bglow; gCtx.beginPath(); gCtx.arc(0, 0, 140, 0, Math.PI * 2); gCtx.fill();
    // Tentacles
    gCtx.strokeStyle = "#FF7AB8"; gCtx.lineWidth = 8; gCtx.lineCap = "round";
    for (let k = -2; k <= 2; k++) {{
      gCtx.beginPath(); gCtx.moveTo(k * 20, 26);
      gCtx.quadraticCurveTo(k * 28 + Math.sin(game.t * 6 + k) * 20, 88, k * 24 - Math.cos(game.t * 5 + k) * 18, 138);
      gCtx.stroke();
    }}
    // Dome
    gCtx.beginPath(); gCtx.arc(0, 20, 74, Math.PI, 0); gCtx.closePath();
    gCtx.fillStyle = "#2E4CC7"; gCtx.fill();
    gCtx.lineWidth = 5; gCtx.strokeStyle = "#FF6BA9"; gCtx.stroke();
    // Boss Eyes
    gCtx.fillStyle = "#3CE6FF";
    gCtx.beginPath(); gCtx.arc(-22, -4, 9, 0, Math.PI * 2); gCtx.arc(22, -4, 9, 0, Math.PI * 2); gCtx.fill();
    gCtx.restore();

    // Boss wave orbs
    if (Math.random() < dt * 3.8) {{
      game.bullets.push({{ x: bx - 70, y: by + (Math.random() - 0.5) * 80, vx: -420 - Math.random() * 140, vy: (Math.random() - 0.5) * 90 }});
    }}
    for (let i = game.bullets.length - 1; i >= 0; i--) {{
      const bl = game.bullets[i];
      bl.x += bl.vx * dt; bl.y += bl.vy * dt;
      if (bl.x < -40) {{ game.bullets.splice(i, 1); continue; }}
      gCtx.beginPath(); gCtx.arc(bl.x, bl.y, 13, 0, Math.PI * 2);
      gCtx.fillStyle = "#FF6BA9"; gCtx.fill();
      gCtx.lineWidth = 3.5; gCtx.strokeStyle = "#FFFFFF"; gCtx.stroke();
    }}

    // Boss Danger Laser Telegraph!
    if (game.bossAlert > 0) {{
      game.bossAlert -= dt;
      const ly = game.py;
      gCtx.save();
      gCtx.fillStyle = `rgba(255, 84, 159, ${{(0.18 + 0.14 * Math.sin(game.t * 36)).toFixed(2)}})`;
      gCtx.fillRect(0, ly - 54, bx - 40, 108);
      gCtx.strokeStyle = "#FF6BA9"; gCtx.lineWidth = 4; gCtx.setLineDash([24, 14]);
      gCtx.beginPath(); gCtx.moveTo(0, ly); gCtx.lineTo(bx - 40, ly); gCtx.stroke();
      gCtx.font = "900 32px 'Fredoka',sans-serif"; gCtx.fillStyle = "#FFFFFF";
      gCtx.fillText("WARNING // ABYSSAL BEAM!", 480, ly - 64);
      gCtx.restore();
    }}

    // Draw player cute glowing whale spirit!
    drawVectorWhale(gCtx, game.px, game.py, 0.74, (game.targetPy - game.py) * 0.0025);

    // CLUTCH DODGE Comic Pop Banner!
    if (game.dodgeBanner > 0) {{
      game.dodgeBanner -= dt;
      const u = Math.min(1, (1.65 - game.dodgeBanner) / 0.22);
      const sc = 0.6 + 0.52 * Math.sin(u * Math.PI * 0.62);
      gCtx.save(); gCtx.translate(640, 260); gCtx.scale(sc, sc); gCtx.rotate(-0.07);
      gCtx.font = "900 72px 'Fredoka','M PLUS Rounded 1c',sans-serif";
      gCtx.textAlign = "center"; gCtx.lineJoin = "round";
      gCtx.lineWidth = 18; gCtx.strokeStyle = "#172352"; gCtx.strokeText("CLUTCH DODGE! +1500", 0, 0);
      gCtx.lineWidth = 8;  gCtx.strokeStyle = "#FFFFFF"; gCtx.strokeText("CLUTCH DODGE! +1500", 0, 0);
      gCtx.fillStyle = "#3CE6FF"; gCtx.fillText("CLUTCH DODGE! +1500", 0, 0);
      gCtx.restore();
    }}

    if (game.flash > 0) {{
      game.flash = Math.max(0, game.flash - dt * 5);
      gCtx.fillStyle = `rgba(150, 242, 255, ${{(game.flash * 0.35).toFixed(2)}})`;
      gCtx.fillRect(0, 0, W, H);
    }}

    // Crisp minimal arcade HUD
    gCtx.fillStyle = "rgba(11, 20, 56, 0.72)"; gCtx.fillRect(24, 20, 410, 44);
    gCtx.strokeStyle = "#3CE6FF"; gCtx.lineWidth = 2.5; gCtx.strokeRect(24, 20, 410, 44);
    gCtx.font = "700 21px 'Fredoka',sans-serif"; gCtx.fillStyle = "#96F2FF";
    gCtx.fillText(`SCORE ${{String(game.score).padStart(6, "0")}}   COMBO x${{game.combo}}`, 42, 49);

    // Boss HP bar
    gCtx.fillStyle = "rgba(11, 20, 56, 0.76)"; gCtx.fillRect(W - 430, 24, 400, 24);
    gCtx.fillStyle = "#FF6BA9"; gCtx.fillRect(W - 426, 28, Math.round(392 * game.bossHp), 16);
    gCtx.strokeStyle = "#FFFFFF"; gCtx.lineWidth = 2.5; gCtx.strokeRect(W - 430, 24, 400, 24);
    gCtx.font = "700 15px 'Fredoka',sans-serif"; gCtx.fillStyle = "#FFFFFF";
    gCtx.fillText("ABYSSAL KRAKEN · STAGE 03", W - 430, 70);
  }}

  // =========================================================
  // 60FPS MAIN LOOP (DRIVES REAL LIVE2D + GAME + MOTION GRAPHICS)
  // =========================================================
  let lastT = performance.now();
  function mainLoop(now) {{
    const dt = Math.min(0.05, (now - lastT) / 1000);
    lastT = now;
    const t = now * 0.001;

    // 144 BPM beat pulse (synced to BGM if playing!)
    const musicT = (bgmEnabled && !bgmAudio.paused) ? bgmAudio.currentTime : t;
    const beatPhase = (musicT * 144 / 60) % 1;
    const beatKick = Math.exp(-beatPhase * 7.5);

    // Drive real 4K WebGL2 Live2D Actor smoothly at 60fps
    if (brain.exprUntil > 0 && now > brain.exprUntil) {{
      brain.exprUntil = 0;
      if (currentScene !== "brb" && currentScene !== "ending") setMoodExpr("neutral", 0);
    }}
    if (now > brain.glanceUntil) {{
      if (currentScene === "gaming") {{
        brain.targetLookX = -15 + Math.sin(t * 1.2) * 3;
        brain.targetLookY = 3 + Math.sin(t * 0.9) * 2;
        brain.targetBodyTilt = -4;
      }} else {{
        brain.targetLookX = Math.sin(t * 0.65) * 7 + Math.sin(t * 1.45) * 3;
        brain.targetLookY = Math.sin(t * 0.85) * 4;
        brain.targetBodyTilt = Math.sin(t * 0.55) * 3.5;
      }}
    }}
    brain.lookX += (brain.targetLookX - brain.lookX) * Math.min(1, dt * 6.5);
    brain.lookY += (brain.targetLookY - brain.lookY) * Math.min(1, dt * 6.5);
    brain.bodyTilt += (brain.targetBodyTilt - brain.bodyTilt) * Math.min(1, dt * 5.0);
    brain.nodImpulse *= Math.exp(-dt * 4.5);

    // Real-time Audio FFT Lip-Sync (when Gemini TTS / WAV audio is playing) or Syllable Vowel Sync
    let mOpen = 0.0, mForm = 0.25;
    const vw = {{ ParamVowelA: 0, ParamVowelI: 0, ParamVowelU: 0, ParamVowelE: 0, ParamVowelO: 0 }};
    if (brain.speaking) {{
      mForm = (brain.activeMood.includes("happy") || brain.activeMood === "blush") ? 0.65 : 0.34;
      if (sampleVoiceFft()) {{
        mOpen = voiceState.fftOpen;
        vw.ParamVowelA = voiceState.fftVowels.a;
        vw.ParamVowelI = voiceState.fftVowels.i;
        vw.ParamVowelU = voiceState.fftVowels.u;
        vw.ParamVowelE = voiceState.fftVowels.e;
        vw.ParamVowelO = voiceState.fftVowels.o;
      }} else {{
        const u = Math.min(1, (now - brain.speakStart) / Math.max(200, brain.speakDur));
        const idx = Math.min(brain.speakTokens.length - 1, Math.floor(u * brain.speakTokens.length));
        const tok = brain.speakTokens[idx];
        const sylPhase = (u * brain.speakTokens.length) % 1;
        if (tok !== "_") {{
          const env = Math.sin(sylPhase * Math.PI);
          mOpen = Math.min(1.0, 0.20 + 0.78 * env);
          if (tok === "a") vw.ParamVowelA = mOpen;
          else if (tok === "i") vw.ParamVowelI = mOpen;
          else if (tok === "u") vw.ParamVowelU = mOpen;
          else if (tok === "e") vw.ParamVowelE = mOpen;
          else if (tok === "o") vw.ParamVowelO = mOpen;
        }}
      }}
      micVuFill.style.width = Math.round(12 + mOpen * 86) + "%";
    }}

    if (liveActor && currentScene !== "loading") {{
      const speakNod = brain.speaking ? Math.sin(t * 9.5) * 3.2 : 0;
      const headZ = Math.sin(t * 1.1) * 4.2 + (brain.activeMood.includes("happy") ? Math.sin(t * 4.2) * 5.5 : 0) + beatKick * 1.4;
      liveActor.setPose({{
        ParamAngleX: brain.lookX,
        ParamAngleY: brain.lookY + speakNod - brain.nodImpulse * 7.5 + beatKick * 1.6,
        ParamAngleZ: headZ,
        ParamBodyAngleX: brain.bodyTilt + brain.lookX * 0.22,
        ParamBodyAngleY: Math.sin(t * 0.8) * 1.8 + beatKick * 0.9,
        ParamBodyAngleZ: headZ * 0.35,
        ParamEyeBallX: Math.max(-1, Math.min(1, brain.lookX / 20)),
        ParamEyeBallY: Math.max(-1, Math.min(1, brain.lookY / 18)),
        ParamBrowLY: brain.speaking ? 0.25 : 0.05,
        ParamBrowRY: brain.speaking ? 0.25 : 0.05,
        ParamMouthOpenY: mOpen,
        ParamMouthForm: mForm,
        ...vw,
      }});
    }}

    renderGameSim(dt);
    renderMotionGraphics(now, dt);
    requestAnimationFrame(mainLoop);
  }}
  requestAnimationFrame(mainLoop);

  // =========================================================
  // SCENE & THEME SWITCHING (WITH HALFTONE WHALE STINGER!)
  // =========================================================
  function switchSceneNow(name) {{
    currentScene = name;
    alertRibbon.classList.remove("show");
    subDock.classList.remove("show");
    document.querySelectorAll(".scene").forEach(el => el.classList.toggle("active", el.id === "scene-" + name));
    document.querySelectorAll("#sceneTabs .seg-btn").forEach(btn => btn.classList.toggle("active", btn.dataset.scene === name));
    applySceneActorLayout(name);
  }}
  function goScene(name, withStinger = true) {{
    if (name === currentScene) return;
    if (withStinger) playStinger(() => switchSceneNow(name));
    else switchSceneNow(name);
  }}
  function switchTheme(themeName) {{
    currentTheme = themeName;
    document.body.dataset.theme = themeName;
    document.querySelectorAll("#themeTabs .seg-btn").forEach(b => b.classList.toggle("theme-active", b.dataset.theme === themeName));
  }}

  document.querySelectorAll("#sceneTabs .seg-btn").forEach(btn => btn.addEventListener("click", () => {{
    stopAutoReel("Manual Scene");
    goScene(btn.dataset.scene, true);
  }}));
  document.querySelectorAll("#themeTabs .seg-btn").forEach(btn => btn.addEventListener("click", () => {{
    switchTheme(btn.dataset.theme);
    spawnComicBurst(960, 540, "#3CE6FF", "#FF6BA9");
  }}));

  // =========================================================
  // INTERACTIVE VIEWER & DIRECTOR EVENTS
  // =========================================================
  function triggerSuperchatEvent(user = "WhaleLover", amount = "¥1,000", msg = "新レイアウトお披露目おめでとう！めっちゃ可愛い！！") {{
    const run = () => {{
      pushChat(user, msg, {{ super: true, amount }});
      showAlert(`SUPERCHAT · ${{amount}}`, user, msg);
      setTimeout(() => {{
        speakLine(`あ！${{user}}さん、スパチャありがとう〜！えへへ、めっちゃうれしいよ〜！`, `Oh! ${{user}}, thank you so much for the ${{amount}} Superchat! Hehe, I'm so happy!`, "happy_blush", "chat", 4600, "superchat");
      }}, 300);
    }};
    if (currentScene !== "chatting" && currentScene !== "gaming") {{
      playStinger(() => {{ switchSceneNow("chatting"); setTimeout(run, 420); }});
    }} else run();
  }}

  const QA_BANK = [
    ["AquaSoda_JP", "今日の配信レイアウト、一番のお気に入りポイントは？", "えっとね、上のメイドレースと、すっきりしたハーフトーンの抜け感がお気に入りだよ〜！", "Hmm, my favorite part is the maid lace trim and airy halftone feel!", "qa_1"],
    ["BlueStar_VT", "How do your eyes look so lively while you talk?", "ふふ、まばたきするたびに瞳とハイライトがぷるぷる揺れるの！ぜひアップで見てね〜", "Hehe, every blink makes my eyes and highlights bounce—look closely!", "qa_2"],
    ["ミントティー推し", "深海メイド喫茶のおすすめメニューは？", "クラゲゼリーパフェと、あったかい深海ブルーティーが絶品だよ〜！", "Definitely the Jellyfish Parfait and warm Deep-Sea Blue Tea!", "qa_3"],
  ];
  let qaIdx = 0;
  function triggerQAEvent() {{
    const [u, q, ajp, aen, cid] = QA_BANK[qaIdx % QA_BANK.length];
    qaIdx++;
    const run = () => {{
      pushChat(u, q, {{ badge: "Q&A" }});
      glanceAt("chat", 1100);
      setTimeout(() => speakLine(ajp, aen, "happy", "front", 4500, cid), 550);
    }};
    if (currentScene !== "chatting") playStinger(() => {{ switchSceneNow("chatting"); setTimeout(run, 420); }});
    else run();
  }}

  function triggerBossDodgeEvent() {{
    const run = () => {{
      speakLine("ちょっと待って！？ボスの特大レーザー来る！？わわっ、よけるよ！", "Wait a second?! Huge boss laser incoming?! Whoa, dodging right now!", "wide", "game", 5300, "boss_panic");
      setTimeout(() => triggerGameBossDodge(), 2300);
      setTimeout(() => {{
        pushChat("深海ペンギン", "ナイス回避！！うますぎる！！", {{ badge: "MOD" }});
        pushChat("BlueStar_VT", "THAT CLUTCH DODGE WAS INSANE!!");
        pushChat("AquaSoda_JP", "ボス戦がんばれー！！", {{ super: true, amount: "¥500" }});
        speakLine("ふぅ〜！あぶなかった〜！今の回避、めっちゃカッコよくなかった！？", "Phew...! Close call! That clutch dodge was pretty sick, right?!", "happy_blush", "chat", 5900, "boss_dodge");
      }}, 5550);
    }};
    if (currentScene !== "gaming") playStinger(() => {{ switchSceneNow("gaming"); setTimeout(run, 450); }});
    else run();
  }}

  function triggerChibiEvent() {{
    const run = () => {{
      setMoodExpr("chibi", 4600);
      spawnComicBurst(800, 560, "#3CE6FF", "#FF6BA9");
      pushChat("しらすメイド推し", "ちっちゃくなったｗｗかわいすぎる！！");
      speakLine("じゃーん！ミニクジラメイドに変身しちゃった〜！ちっちゃくてもおしゃべりできるよ？", "Ta-da! Mini Whale Maid mode! Even tiny, I can still hang out with everyone!", "chibi", "front", 4400, "chibi");
    }};
    if (currentScene !== "chatting") playStinger(() => {{ switchSceneNow("chatting"); setTimeout(run, 420); }});
    else run();
  }}

  // Live viewer chat form -> Gemini AI Streamer Brain (when key set) OR natural keyword reaction!
  document.getElementById("viewerChatForm").addEventListener("submit", (e) => {{
    e.preventDefault();
    const inp = document.getElementById("viewerChatInput");
    const txt = inp.value.trim();
    if (!txt) return;
    inp.value = "";
    stopAutoReel("Live Viewer Chat");
    const handleReply = async () => {{
      pushChat("You", txt, {{ you: true, badge: "YOU" }});
      glanceAt("chat", 1400);
      const ai = await askGeminiStreamerReply(txt);
      if (ai) {{
        if (ai.mood === "happy_blush") spawnFloatingReactions(12, "heart");
        speakLine(ai.jp, ai.en, ai.mood || "happy", "front", 4200);
        return;
      }}
      const low = txt.toLowerCase();
      setTimeout(() => {{
        if (/かわいい|可愛い|cute|kawaii|love|好き|すき/.test(low)) {{
          spawnFloatingReactions(12, "heart");
          speakLine("えへへ、そんなストレートに褒められたら照れちゃうよ〜！ありがとう！", "Hehe, complimenting me like that makes me blush! Thank you so much!", "happy_blush", "front", 4200, "reply_cute");
        }} else if (/nice|gg|すご|神|dodge|win|うまい|ナイス/.test(low)) {{
          spawnComicBurst(860, 420, "#3CE6FF", "#FFFFFF");
          speakLine("やった〜！みんなが応援してくれたおかげでバッチリ決まったよ！", "Yay! Nailed it thanks to everyone cheering me on!", "happy", "front", 4000, "reply_nice");
        }} else if (/びっくり|驚|wow|omg|what|shock|wide/.test(low)) {{
          speakLine("えっ！？なになに、急にびっくりさせないでよ〜！", "Huh?! Wait, don't startle me out of nowhere!", "wide", "chat", 3600, "reply_shock");
        }} else if (/chibi|ちび|ミニ|mini|small|小さ/.test(low)) {{
          triggerChibiEvent();
        }} else if (/お茶|tea|眠|sleep|cozy|tired|休/.test(low)) {{
          speakLine("わかる、ちょっと一息つきたいよね。あったかい深海ティー淹れてあげるね。", "Totally get it—let me brew some warm deep-sea tea so you can relax.", "cozy", "front", 4400, "reply_cozy");
        }} else {{
          speakLine("コメントありがとう〜！しっかり全部読んでるよ、今日あったこと何でも話してね！", "Thanks for chatting! I'm reading every message—tell me about your day!", "happy", "chat", 4200, "reply_general");
        }}
      }}, 360);
    }};
    if (currentScene !== "chatting" && currentScene !== "gaming") {{
      playStinger(() => {{ switchSceneNow("chatting"); setTimeout(handleReply, 420); }});
    }} else handleReply();
  }});

  document.getElementById("btnTrigSuper").addEventListener("click", () => {{ stopAutoReel("Interactive"); triggerSuperchatEvent(); }});
  document.getElementById("btnTrigQA").addEventListener("click", () => {{ stopAutoReel("Interactive"); triggerQAEvent(); }});
  document.getElementById("btnTrigDodge").addEventListener("click", () => {{ stopAutoReel("Interactive"); triggerBossDodgeEvent(); }});
  document.getElementById("btnTrigChibi").addEventListener("click", () => {{ stopAutoReel("Interactive"); triggerChibiEvent(); }});
  document.getElementById("btnTrigStinger").addEventListener("click", () => playStinger(null));

  // =========================================================
  // CURATED AUTO-SHOWCASE BROADCAST REEL (Shows the full live feel!)
  // =========================================================
  const btnAuto = document.getElementById("btnAutoReel");
  const reelChip = document.getElementById("reelChip");
  let reelTimers = [];

  function clearReelTimers() {{ reelTimers.forEach(clearTimeout); reelTimers = []; }}
  function stopAutoReel(label = "Interactive") {{
    if (!autoReel) {{ reelChip.textContent = label; return; }}
    autoReel = false;
    clearReelTimers();
    btnAuto.classList.remove("on");
    btnAuto.textContent = "Auto Showcase: OFF";
    reelChip.textContent = label;
  }}

  function setWaitTimerDisplay(sec) {{
    const el = document.getElementById("waitCountdown");
    const fill = document.getElementById("whaleFill");
    const rider = document.getElementById("whaleRider");
    el.textContent = sec <= 0 ? "LIVE!" : `00:0${{sec}}`;
    el.classList.add("tick-pop");
    setTimeout(() => el.classList.remove("tick-pop"), 180);
    const pct = Math.min(96, 100 - sec * 14);
    fill.style.width = pct + "%"; rider.style.left = pct + "%";
  }}

  function startAutoReel() {{
    clearReelTimers();
    autoReel = true;
    btnAuto.classList.add("on");
    btnAuto.textContent = "Auto Showcase: ON";

    const at = (ms, fn) => reelTimers.push(setTimeout(() => {{ if (autoReel) fn(); }}, ms));

    // ACT 1: Starting Soon Countdown (0s - 4.2s)
    switchSceneNow("waiting");
    reelChip.textContent = "ACT 1/4 · Countdown";
    setWaitTimerDisplay(3);
    at(1000, () => setWaitTimerDisplay(2));
    at(2000, () => setWaitTimerDisplay(1));
    at(3000, () => {{ setWaitTimerDisplay(0); spawnComicBurst(460, 480, "#3CE6FF", "#FF6BA9"); }});

    // ACT 2: Halftone Whale Stinger -> Just Chatting Natural Japanese Greeting + Superchat! (4.0s - 26.8s)
    at(3900, () => {{
      reelChip.textContent = "ACT 2/4 · Just Chatting";
      goScene("chatting", true);
    }});
    at(5000, () => {{
      speakLine("あ、みんなこんクジラ〜！待っててくれてありがとう！声ちゃんと聞こえてる？", "Hey everyone! Thanks for waiting—can you hear my voice clearly?", "happy", "front", 6800, "greeting");
      spawnFloatingReactions(8, "heart");
    }});
    at(12700, () => {{
      reelChip.textContent = "ACT 2/4 · Superchat!";
      triggerSuperchatEvent("WhaleLover", "¥1,000", "新レイアウトお披露目おめでとう！レースと瞳が最高！！");
    }});
    at(20400, () => {{
      pushChat("AquaSoda_JP", "次は深海ゲーム配信いくの！？楽しみ！");
      speakLine("よしっ、そろそろ深海ボス戦リベンジしよっか！見守っててね〜！", "Alright, time for our Abyssal Boss rematch! Cheer me on!", "happy", "chat", 5700, "to_gaming");
    }});

    // ACT 3: Halftone Whale Stinger -> Gaming Live 60fps Gameplay + Clutch Boss Dodge! (26.8s - 41.5s)
    at(26800, () => {{
      reelChip.textContent = "ACT 3/4 · Live Gaming";
      goScene("gaming", true);
    }});
    at(28600, () => {{
      reelChip.textContent = "ACT 3/4 · Boss Dodge!";
      triggerBossDodgeEvent();
    }});

    // ACT 4: Halftone Whale Stinger -> Stream Ending Wave Goodbye -> Seamless Loop! (41.5s - 52.0s)
    at(41500, () => {{
      reelChip.textContent = "ACT 4/4 · Stream Ending";
      goScene("ending", true);
    }});
    at(42500, () => {{
      speakLine("きょうも最後まで見てくれてありがとう！また明日の夜九時に会おうね、おつクジラ〜！", "Thanks for hanging out till the end today! See you tomorrow at 9 PM!", "happy_blush", "front", 7900, "ending");
      spawnFloatingReactions(14, "heart");
    }});
    at(52000, () => startAutoReel());
  }}

  btnAuto.addEventListener("click", () => {{
    if (autoReel) stopAutoReel("Manual Director");
    else startAutoReel();
  }});

  // Clock & Loading progress loop
  function updateClock() {{
    const d = new Date();
    const t = `${{String(d.getHours()).padStart(2, "0")}}:${{String(d.getMinutes()).padStart(2, "0")}}`;
    document.getElementById("liveClock").textContent = t;
    document.getElementById("gameClock").textContent = t;
  }}
  updateClock(); setInterval(updateClock, 15000);
  let lp = 32;
  setInterval(() => {{
    lp = (lp + 3) % 100;
    const v = 16 + Math.round(80 * (0.5 - 0.5 * Math.cos((lp / 100) * Math.PI * 2)));
    document.getElementById("loadPct").textContent = v + "%";
    document.getElementById("loadBarFill").style.width = v + "%";
  }}, 140);

  // Expose director hook for automated visual QA screenshots
  window.__SIM_QA__ = {{
    stopAutoReel, goScene, switchSceneNow, switchTheme,
    triggerSuperchatEvent, triggerBossDodgeEvent, triggerChibiEvent, playStinger,
    isLiveActorReady: () => !!liveActor,
    getState: () => ({{ scene: currentScene, theme: currentTheme, liveActor: !!liveActor, autoReel }}),
  }};

  // Start the live showcase automatically!
  const q = new URLSearchParams(location.search);
  if (q.get("theme")) switchTheme(q.get("theme"));
  if (q.get("auto") === "0") {{
    stopAutoReel("Manual Director");
    switchSceneNow(q.get("scene") || "chatting");
  }} else {{
    startAutoReel();
  }}
}})();
</script>
</body>
</html>
"""

bad_emojis = EMOJI_RE.findall(HTML)
assert not bad_emojis, f"Found disallowed Unicode emojis in Showcase Tool HTML: {bad_emojis}"

out_html = OUT_DIR / "DeepSeekMaid_Stream_Showcase.html"
out_html.write_text(HTML, encoding="utf-8")
art_html = ART_DIR / "deepseek_stream_showcase_tool.html"
art_html.write_text(HTML, encoding="utf-8")
print(f"[2/2] Wrote Live Stream Feel Showcase Simulator -> {out_html} ({out_html.stat().st_size / 1024:.1f} KB)")
