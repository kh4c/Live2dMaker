"""Render stylized anime halftone BOOTH.pm 1:1 gallery (01..07), 1920x480 banner (00), and 1280x720 YouTube cover (08).

Pair with `.agents/skills/frontend-design/SKILL.md`: always supply a character-harmonized
palette JSON (zero clashing accent colors) and verify every rendered slide with `read_file`.

Usage:
  python .agents/skills/booth-launch-publish/scripts/render_booth_gallery.py \
    --assets scratch/booth_assets \
    --out projects/deepseek_whale_maid/export/DeepSeekMaid_BOOTH_Listing/images \
    --name DeepSeekMaid \
    --jp-title "深海クジラメイド" \
    --jp-sub "ディープシークメイド  Live2Dモデル"
"""
from __future__ import annotations

import argparse
import base64
import json
import math
import re
from pathlib import Path

from playwright.sync_api import sync_playwright

DEFAULT_PALETTE: dict[str, str] = {
    "ink": "#172352",
    "navy": "#22357E",
    "deep_blue": "#2342A8",
    "blue": "#3672FF",
    "periwinkle": "#85B4FF",
    "cyan": "#3CE6FF",
    "aqua_soft": "#96F2FF",
    "sky": "#E0F2FF",
    "cream": "#FAFDFF",
    "accent": "#FFFFFF",
    "blush": "#FF85BC",
}

EMOJI_RE = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0E\uFE0F\u200D\u2B50\u2B55\u231A-\u23FA]")


def data_uri(path: Path) -> str:
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def svg_comic_title(
    text: str,
    w: int,
    h: int,
    size: int,
    fill: str,
    shadow_color: str,
    ink_color: str,
    stroke_w: int = 16,
    align: str = "start",
    tilt: float = -2.2,
    font_family: str | None = None,
) -> str:
    """Chunky pop-anime outlined headline with crisp comic ink stroke and hard offset shadow."""
    x = 18 if align == "start" else (w // 2 if align == "middle" else w - 18)
    y = int(h * 0.76)
    ff = font_family or "Impact, 'Arial Black', 'Bahnschrift', sans-serif"
    return f"""<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" style="overflow:visible; display:block;">
      <g transform="rotate({tilt} {w//2} {h//2})">
        <text x="{x + 7}" y="{y + 8}" text-anchor="{align}"
          font-family="{ff}"
          font-size="{size}" font-weight="900" letter-spacing="2"
          fill="{shadow_color}" stroke="{ink_color}" stroke-width="{stroke_w}"
          stroke-linejoin="round" paint-order="stroke fill">{text}</text>
        <text x="{x}" y="{y}" text-anchor="{align}"
          font-family="{ff}"
          font-size="{size}" font-weight="900" letter-spacing="2"
          fill="{fill}" stroke="{ink_color}" stroke-width="{stroke_w}"
          stroke-linejoin="round" paint-order="stroke fill">{text}</text>
      </g>
    </svg>"""


def sparkle_svg(x: int, y: int, size: int, fill: str, ink_color: str, rot: int = 12) -> str:
    return f"""<svg style="position:absolute; left:{x}px; top:{y}px; z-index:25; pointer-events:none; transform:rotate({rot}deg);"
      width="{size}" height="{size}" viewBox="0 0 60 60">
      <polygon points="30,3 37,23 57,30 37,37 30,57 23,37 3,30 23,23"
        fill="{fill}" stroke="{ink_color}" stroke-width="3.6" stroke-linejoin="round"/>
    </svg>"""


def diamond_svg(x: int, y: int, size: int, fill: str, ink_color: str, rot: int = 8) -> str:
    return f"""<svg style="position:absolute; left:{x}px; top:{y}px; z-index:25; pointer-events:none; transform:rotate({rot}deg);"
      width="{size}" height="{size}" viewBox="0 0 40 40">
      <polygon points="20,4 34,20 20,36 6,20"
        fill="{fill}" stroke="{ink_color}" stroke-width="3.5" stroke-linejoin="round"/>
    </svg>"""


def sunburst_svg(cx: int, cy: int, w: int, h: int, ray_color: str = "rgba(255,255,255,0.13)", n_rays: int = 24) -> str:
    polys = []
    radius = max(w, h) * 1.4
    for i in range(n_rays):
        a0 = (i * 2.0 * math.pi) / n_rays
        a1 = a0 + (math.pi / n_rays) * 0.72
        x1, y1 = cx + math.cos(a0) * radius, cy + math.sin(a0) * radius
        x2, y2 = cx + math.cos(a1) * radius, cy + math.sin(a1) * radius
        polys.append(f'<polygon points="{cx},{cy} {x1:.1f},{y1:.1f} {x2:.1f},{y2:.1f}" fill="{ray_color}"/>')
    return f"""<svg style="position:absolute; inset:0; width:100%; height:100%; pointer-events:none; z-index:1;"
      viewBox="0 0 {w} {h}" preserveAspectRatio="none">{''.join(polys)}</svg>"""


def build_base_css(pal: dict[str, str], stage_filter: str = "brightness(1.03) contrast(0.95) saturate(1.10)") -> str:
    return f"""
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  :root {{
    --ink: {pal['ink']};
    --navy: {pal['navy']};
    --deep-blue: {pal['deep_blue']};
    --blue: {pal['blue']};
    --periwinkle: {pal['periwinkle']};
    --cyan: {pal['cyan']};
    --aqua-soft: {pal['aqua_soft']};
    --sky: {pal['sky']};
    --cream: {pal['cream']};
    --accent: {pal['accent']};
    --blush: {pal['blush']};
  }}
  html, body {{
    width: 1600px;
    height: 1600px;
    overflow: hidden;
    background: var(--ink);
    color: var(--ink);
    font-family: "Bahnschrift", "Yu Gothic", "Segoe UI", sans-serif;
    -webkit-font-smoothing: antialiased;
  }}
  .stage {{
    position: relative;
    width: 1600px;
    height: 1600px;
    overflow: hidden;
    border: 12px solid var(--ink);
    background: var(--cream);
    filter: {stage_filter};
  }}
  .ht-cream {{
    background-color: var(--cream);
    background-image: radial-gradient(color-mix(in srgb, var(--periwinkle) 36%, transparent) 3.4px, transparent 3.8px);
    background-size: 26px 26px;
  }}
  .ht-sky {{
    background-color: var(--sky);
    background-image: radial-gradient(color-mix(in srgb, var(--blue) 22%, transparent) 4.2px, transparent 4.6px);
    background-size: 28px 28px;
  }}
  .ht-blue {{
    background-color: var(--blue);
    background-image: radial-gradient(color-mix(in srgb, var(--ink) 20%, transparent) 5.2px, transparent 5.6px);
    background-size: 32px 32px;
  }}
  .ht-cyan {{
    background-color: var(--cyan);
    background-image: radial-gradient(color-mix(in srgb, var(--deep-blue) 19%, transparent) 4.6px, transparent 5.0px);
    background-size: 30px 30px;
  }}
  .ht-navy {{
    background-color: var(--navy);
    background-image: radial-gradient(color-mix(in srgb, var(--cyan) 22%, transparent) 4.4px, transparent 4.8px);
    background-size: 30px 30px;
  }}
  .checker-bg {{
    background-color: #EDF4FF;
    background-image:
      linear-gradient(45deg, #D8E6FB 25%, transparent 25%),
      linear-gradient(-45deg, #D8E6FB 25%, transparent 25%),
      linear-gradient(45deg, transparent 75%, #D8E6FB 75%),
      linear-gradient(-45deg, transparent 75%, #D8E6FB 75%);
    background-size: 20px 20px;
    background-position: 0 0, 0 10px, 10px -10px, -10px 0px;
  }}
  .pill {{
    display: inline-flex;
    align-items: center;
    gap: 10px;
    padding: 9px 22px;
    border-radius: 999px;
    border: 4px solid var(--ink);
    box-shadow: 6px 6px 0 var(--ink);
    font-weight: 900;
    line-height: 1.15;
    letter-spacing: 0.02em;
  }}
  .pill-accent {{ background: var(--accent); color: var(--ink); }}
  .pill-cyan {{ background: var(--cyan); color: var(--ink); }}
  .pill-blue {{ background: var(--blue); color: #FFFFFF; }}
  .pill-navy {{ background: var(--ink); color: #FFFFFF; }}
  .pill-cream {{ background: var(--cream); color: var(--ink); }}
  .slide-banner {{
    position: relative;
    z-index: 15;
    height: 186px;
    padding: 18px 42px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    border-bottom: 7px solid var(--ink);
  }}
  .banner-sub {{
    margin-top: 4px;
    font-size: 21px;
    font-weight: 800;
  }}
  .bottom-tape {{
    position: relative;
    z-index: 20;
    height: 76px;
    padding: 0 36px;
    border-top: 6px solid var(--ink);
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 19px;
    font-weight: 800;
  }}
"""


def wrap_doc(base_css: str, body_html: str, extra_css: str = "") -> str:
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8" />
<style>{base_css}\n{extra_css}</style>
</head>
<body>
<div class="stage">
  {body_html}
</div>
</body>
</html>"""


class GalleryRenderer:
    def __init__(self, assets: Path, cfg: dict, pal: dict[str, str]):
        self.assets = assets
        self.cfg = cfg
        self.pal = pal
        self.stage_filter = "none" if cfg.get("no_char_filter") else "brightness(1.03) contrast(0.95) saturate(1.10)"
        self.char_filter = "" if cfg.get("no_char_filter") else "brightness(1.05) contrast(0.92) saturate(1.16) "
        self.base_css = build_base_css(pal, stage_filter=self.stage_filter)
        self.ink = pal["ink"]
        self.cyan = pal["cyan"]
        self.blue = pal["blue"]
        self.accent = pal["accent"]
        self.jp_font = "'Yu Gothic', 'Yu Gothic UI', 'MS PGothic', sans-serif"

    def _uri(self, rel: str) -> str:
        return data_uri(self.assets / rel)

    def _title(self, text: str, w: int, h: int, size: int, fill: str, shadow: str,
               stroke_w: int = 16, align: str = "start", tilt: float = -2.0, font_family: str | None = None) -> str:
        return svg_comic_title(text, w, h, size, fill, shadow, self.ink, stroke_w, align, tilt, font_family)

    def slide_01_cover(self) -> str:
        full = self._uri("full_body_tall.png")
        upper = self._uri("hero_closeup_upper.png")
        logo_svg = self._title(self.cfg["jp_title"], 760, 108, 80, "#FFFFFF", self.cyan, 16, "middle", -0.8, self.jp_font)
        sub_svg = self._title(self.cfg["jp_sub"], 760, 56, 33, "#FFFFFF", self.ink, 10, "middle", -0.6, self.jp_font)
        css = f"""
          .s1-wrap {{ position:relative; width:100%; height:100%; display:flex; flex-direction:column; overflow:hidden; }}
          .s1-split {{ position:relative; flex:1; width:100%; overflow:hidden; }}
          .left-panel {{ position:absolute; inset:0; z-index:1; }}
          .right-panel {{ position:absolute; inset:0; clip-path:polygon(46.5% 0%, 100% 0%, 100% 100%, 40.5% 100%); z-index:2; }}
          .slash-line {{ position:absolute; inset:0; z-index:14; pointer-events:none; }}
          .full-char {{
            position:absolute; left:-56px; top:84px; height:1270px; width:auto; z-index:8;
            filter: {self.char_filter}drop-shadow(10px 10px 0 rgba(54, 114, 255, 0.24))
              drop-shadow(-3px 0 0 #FFFFFF) drop-shadow(3px 0 0 #FFFFFF);
          }}
          .right-name-banner {{
            position:absolute; left:754px; right:26px; top:26px; height:224px; z-index:22;
            border:6px solid var(--ink); border-radius:22px; box-shadow:9px 9px 0 var(--ink);
            display:flex; flex-direction:column; align-items:center; justify-content:center;
            padding:10px 18px 16px 18px; overflow:hidden; transform:rotate(-0.8deg);
          }}
          .rnb-stripe {{
            position:absolute; left:0; right:0; bottom:0; height:10px;
            background:linear-gradient(90deg, var(--accent) 0%, var(--accent) 50%, var(--cyan) 50%, var(--cyan) 100%);
            border-top:3px solid var(--ink);
          }}
          .upper-char {{
            position:absolute; right:-206px; top:258px; height:1540px; width:auto; z-index:9;
            filter: {self.char_filter}drop-shadow(-14px 12px 0 rgba(23, 35, 82, 0.30))
              drop-shadow(0 0 18px rgba(60, 230, 255, 0.25));
          }}
          .bottom-bar {{
            position:relative; z-index:24; height:126px; flex-shrink:0; background:var(--ink);
            border-top:8px solid var(--ink); padding:14px 28px;
            display:grid; grid-template-columns:1fr 1fr; gap:22px; align-items:center;
          }}
          .opt-btn {{
            display:flex; align-items:center; gap:16px; padding:12px 22px;
            border:4px solid var(--ink); border-radius:16px; box-shadow:6px 6px 0 var(--blue);
          }}
          .opt-btn.free {{ background:var(--cyan); color:var(--ink); }}
          .opt-btn.paid {{ background:var(--accent); color:var(--ink); }}
          .o-chip {{
            flex-shrink:0; min-width:110px; text-align:center; padding:7px 14px; border-radius:10px;
            background:var(--ink); color:#FFFFFF; font-family:'Yu Gothic','Yu Gothic UI',sans-serif;
            font-size:25px; font-weight:900; letter-spacing:0.06em;
          }}
          .o-txt {{ font-size:27px; font-weight:900; line-height:1.12; }}
          .o-txt .jp {{ display:block; font-size:16.5px; font-weight:800; opacity:0.88; margin-top:2px; }}
        """
        is_free_don = self.cfg.get("pricing_mode") == "free_donation"
        tip_price = self.cfg.get("tip_price", 500)
        if is_free_don:
            bottom_bar_html = f"""
          <div class="bottom-bar">
            <div class="opt-btn free">
              <div class="o-chip">完全無料</div>
              <div class="o-txt">配信用モデルフルセット (¥0)
                <span class="jp">専用アプリ＋オフライン版＋4K PSD＋図解PDF</span>
              </div>
            </div>
            <div class="opt-btn paid" style="box-shadow: 6px 6px 0 var(--cyan);">
              <div class="o-chip" style="background:var(--blue);">応援投げ銭</div>
              <div class="o-txt">任意サポート版 (¥{tip_price})
                <span class="jp">無料版と同一内容・制作応援用（BOOST対応）</span>
              </div>
            </div>
          </div>"""
        else:
            bottom_bar_html = """
          <div class="bottom-bar">
            <div class="opt-btn free">
              <div class="o-chip">無料版</div>
              <div class="o-txt">パーツ分け済みPSD
                <span class="jp">クリスタ・Procreate・自作リグ対応</span>
              </div>
            </div>
            <div class="opt-btn paid" style="box-shadow: 6px 6px 0 var(--cyan);">
              <div class="o-chip" style="background:var(--blue);">完全版</div>
              <div class="o-txt">配信用モデルフルセット
                <span class="jp">専用アプリ＋オフライン版＋PSD＋図解PDF</span>
              </div>
            </div>
          </div>"""
        body = f"""
        <div class="s1-wrap">
          <div class="s1-split">
            <div class="left-panel ht-cream">
              {sunburst_svg(330, 700, 1576, 1450, "rgba(122,168,255,0.12)", 22)}
              <img class="full-char" src="{full}" alt="{self.cfg['name']} Full Body" />
            </div>
            <div class="right-panel ht-blue">
              {sunburst_svg(1140, 820, 1576, 1450, "rgba(255,255,255,0.13)", 26)}
              <img class="upper-char" src="{upper}" alt="{self.cfg['name']} Close-Up Upper Body" />
            </div>
            <svg class="slash-line" viewBox="0 0 1576 1450" preserveAspectRatio="none">
              <line x1="733" y1="0" x2="638" y2="1450" stroke="{self.ink}" stroke-width="14" />
              <line x1="744" y1="0" x2="649" y2="1450" stroke="{self.cyan}" stroke-width="5" />
            </svg>
            <div class="right-name-banner ht-navy">
              {sunburst_svg(400, 110, 800, 224, "rgba(60,230,255,0.14)", 18)}
              <div style="position:relative; z-index:5; margin-top:-2px;">{logo_svg}</div>
              <div style="position:relative; z-index:5; margin-top:4px;">{sub_svg}</div>
              <div class="rnb-stripe"></div>
            </div>
            {sparkle_svg(52, 54, 52, "#FFFFFF", self.ink, -14)}
            {sparkle_svg(582, 86, 50, self.cyan, self.ink, 10)}
            {sparkle_svg(1476, 304, 54, "#FFFFFF", self.ink, -12)}
            {sparkle_svg(48, 1340, 48, "#FFFFFF", self.ink, 18)}
            {sparkle_svg(1488, 1335, 50, self.pal['cream'], self.ink, 8)}
            {diamond_svg(616, 480, 32, "#FFFFFF", self.ink, 14)}
            {diamond_svg(1504, 960, 34, self.cyan, self.ink, -10)}
          </div>
          {bottom_bar_html}
        </div>
        """
        return wrap_doc(self.base_css, body, css)

    def slide_00_shop_banner(self) -> str:
        full = self._uri("full_body_tall.png")
        upper = self._uri("hero_closeup_upper.png")
        logo_svg = self._title(self.cfg["jp_title"], 1060, 148, 114, "#FFFFFF", self.cyan, 19, "middle", -1.2, self.jp_font)
        sub_svg = self._title(self.cfg["jp_sub"], 1060, 66, 44, "#FFFFFF", self.ink, 11, "middle", -0.8, self.jp_font)
        return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8" />
<style>{self.base_css}
  html, body {{ width: 1920px; height: 480px; }}
  .b-stage {{
    position:relative; width:1920px; height:480px; overflow:hidden;
    border:10px solid var(--ink); filter:{self.stage_filter};
  }}
  .b-left {{ position:absolute; inset:0; z-index:1; }}
  .b-mid {{ position:absolute; inset:0; z-index:2; clip-path:polygon(22% 0%, 79% 0%, 74% 100%, 17% 100%); }}
  .b-right {{ position:absolute; inset:0; z-index:3; clip-path:polygon(79% 0%, 100% 0%, 100% 100%, 74% 100%); }}
  .b-slashes {{ position:absolute; inset:0; z-index:12; pointer-events:none; }}
  .b-full {{ position:absolute; left:52px; top:12px; height:590px; width:auto; z-index:8;
    filter:{self.char_filter}drop-shadow(8px 8px 0 rgba(54,114,255,0.25)); }}
  .b-upper {{ position:absolute; right:-45px; top:-18px; height:690px; width:auto; z-index:9;
    filter:{self.char_filter}drop-shadow(-10px 8px 0 rgba(23,35,82,0.30)); }}
  .b-center {{ position:absolute; inset:0; z-index:15; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:14px; }}
</style>
</head>
<body>
<div class="b-stage">
  <div class="b-left ht-cream">
    {sunburst_svg(220, 240, 1900, 460, "rgba(122,168,255,0.16)", 18)}
    <img class="b-full" src="{full}" alt="{self.cfg['name']} Full" />
  </div>
  <div class="b-mid ht-navy">{sunburst_svg(950, 230, 1900, 460, "rgba(60,230,255,0.14)", 24)}</div>
  <div class="b-right ht-blue">
    {sunburst_svg(1660, 240, 1900, 460, "rgba(255,255,255,0.16)", 20)}
    <img class="b-upper" src="{upper}" alt="{self.cfg['name']} Close-Up" />
  </div>
  <svg class="b-slashes" viewBox="0 0 1900 460" preserveAspectRatio="none">
    <line x1="418" y1="0" x2="323" y2="460" stroke="{self.ink}" stroke-width="14" />
    <line x1="428" y1="0" x2="333" y2="460" stroke="#FFFFFF" stroke-width="5" />
    <line x1="1501" y1="0" x2="1406" y2="460" stroke="{self.ink}" stroke-width="14" />
    <line x1="1491" y1="0" x2="1396" y2="460" stroke="{self.cyan}" stroke-width="5" />
  </svg>
  {sparkle_svg(456, 44, 54, "#FFFFFF", self.ink, -14)}
  {sparkle_svg(1364, 340, 56, self.cyan, self.ink, 12)}
  {diamond_svg(1386, 66, 34, "#FFFFFF", self.ink, 14)}
  {diamond_svg(440, 360, 32, self.cyan, self.ink, -10)}
  <div class="b-center">{logo_svg}{sub_svg}</div>
</div>
</body>
</html>"""

    def slide_02_tiers(self) -> str:
        name = self.cfg["name"]
        lc = self.cfg["layer_count"]
        cs = self.cfg["canvas_label"]
        t_headband = self._uri("psd_tiles/headband.png")
        t_bangs = self._uri("psd_tiles/bangs.png")
        t_eyes = self._uri("psd_tiles/eyes_brows.png")
        t_body = self._uri("psd_tiles/body_maid.png")
        is_free_don = self.cfg.get("pricing_mode") == "free_donation"
        tip_price = self.cfg.get("tip_price", 500)
        title_svg = self._title("FREE + SUPPORT TIP" if is_free_don else "2 BUY OPTIONS", 840 if is_free_don else 760, 108, 82 if is_free_don else 86, "#FFFFFF", self.cyan, 16, "start", -1.5)
        grid_cols = "1.18fr 0.96fr" if is_free_don else "0.96fr 1.18fr"
        css = f"""
          .s2-wrap {{ width:100%; height:100%; display:flex; flex-direction:column; }}
          .s2-main {{ flex:1; padding:34px 38px 26px 38px; display:grid; grid-template-columns:{grid_cols}; gap:32px; position:relative; }}
          .opt-card {{ border:6px solid var(--ink); border-radius:26px; box-shadow:11px 11px 0 var(--ink); padding:28px 28px 24px 28px; display:flex; flex-direction:column; position:relative; overflow:hidden; }}
          .opt-card.free {{ background:var(--cream); }}
          .opt-card.paid {{ background:var(--navy); color:#FFFFFF; }}
          .opt-head {{ display:flex; align-items:center; justify-content:space-between; padding-bottom:18px; border-bottom:4px solid var(--ink); }}
          .opt-card.paid .opt-head {{ border-bottom-color:rgba(56, 222, 255, 0.35); }}
          .opt-h2 {{ margin-top:18px; font-size:34px; font-weight:900; line-height:1.16; }}
          .opt-jp {{ margin-top:6px; font-size:19px; font-weight:800; color:var(--blue); }}
          .opt-card.paid .opt-jp {{ color:var(--cyan); }}
          .polaroids {{ margin-top:22px; display:grid; grid-template-columns:repeat(4, 1fr); gap:12px; padding:16px 14px; border:4px solid var(--ink); border-radius:18px; background:var(--sky); }}
          .pol {{ background:#FFFFFF; border:3.5px solid var(--ink); border-radius:12px; box-shadow:4px 4px 0 var(--ink); padding:8px 6px 6px 6px; display:flex; flex-direction:column; align-items:center; }}
          .pol:nth-child(odd) {{ transform:rotate(-2.5deg); }}
          .pol:nth-child(even) {{ transform:rotate(2.2deg); }}
          .pol img {{ width:100%; height:96px; object-fit:contain; }}
          .pol span {{ margin-top:6px; width:100%; text-align:center; padding:3px 4px; border-radius:6px; background:var(--ink); color:#FFFFFF; font-size:12.5px; font-weight:800; }}
          .items {{ margin-top:22px; display:flex; flex-direction:column; gap:16px; }}
          .item-box {{ padding:18px 20px; border:3.5px solid var(--ink); border-radius:16px; background:#EEF6FF; box-shadow:5px 5px 0 rgba(18, 26, 66, 0.16); }}
          .opt-card.paid .item-box {{ background:rgba(18, 26, 66, 0.62); border-color:var(--cyan); box-shadow:5px 5px 0 rgba(0, 0, 0, 0.38); }}
          .item-box .fn {{ font-family:Consolas, "Bahnschrift", monospace; font-size:21px; font-weight:900; color:var(--ink); }}
          .opt-card.paid .item-box .fn {{ color:var(--accent); }}
          .item-box .fd {{ margin-top:6px; font-size:17.5px; line-height:1.46; font-weight:700; color:#2C3A63; }}
          .opt-card.paid .item-box .fd {{ color:#E2EEFF; }}
          .spec-chips {{ margin-top:18px; display:flex; flex-wrap:wrap; gap:10px; }}
          .spec-chip {{ padding:8px 14px; border-radius:999px; border:3px solid var(--ink); background:var(--accent); color:var(--ink); font-size:15.5px; font-weight:900; box-shadow:4px 4px 0 var(--ink); }}
          .spec-chip.cyan {{ background:var(--cyan); }}
          .who-box {{ margin-top:auto; padding:16px 18px; border-radius:14px; background:var(--sky); border:3.5px solid var(--ink); font-size:16.5px; font-weight:800; line-height:1.48; }}
          .opt-card.paid .who-box {{ background:var(--blue); border-color:var(--accent); color:#FFFFFF; }}
          .warn-tape {{ z-index:20; padding:18px 38px; background:#FFFFFF; border-top:6px solid var(--ink); display:flex; align-items:center; gap:20px; }}
          .warn-tape .wt-pill {{ flex-shrink:0; padding:8px 18px; border-radius:999px; background:var(--blue); color:#FFFFFF; font-family:Impact, sans-serif; font-size:22px; letter-spacing:0.05em; }}
          .warn-tape .wt-txt {{ font-size:18px; font-weight:900; line-height:1.38; color:var(--ink); }}
        """
        if is_free_don:
            banner_sub = f"全5ファイル完全無料(¥0)で配布中！制作を応援いただける方向けに任意投げ銭版(¥{tip_price})もあります"
            banner_pill = "100% FREE · TIP OPTIONAL"
            cards_body = f"""
            <div class="opt-card paid">
              <div class="opt-head">
                <div class="pill pill-cyan" style="font-size:24px;">OPTION 1 · FREE (¥0)</div>
                <span style="font-size:20px; font-weight:900; color:var(--accent);">完全無料フルセット</span>
              </div>
              <div class="opt-h2">Full Ready-to-Stream Pack + 4K PSD</div>
              <div class="opt-jp">届いて60秒でOBS配信できる完全パッケージ（全5ファイル・無料）</div>
              <div class="items">
                <div class="item-box">
                  <div class="fn">1. {name}.exe (Windows 10/11)</div>
                  <div class="fd">1-Drag True-Alpha OBS feed (NO Chroma Key), 0px Transparent Desktop Popup, 6ms CPU Webcam, VTS Port 8001 / iPhone FaceID, 12 Global Hotkeys (Ctrl+1..=).</div>
                </div>
                <div class="item-box">
                  <div class="fn">2. {name}_Studio.html (Offline 4K)</div>
                  <div class="fd">100% offline 4K WebGL2 Studio (Windows / macOS / Linux) + built-in Light Mode 4K Layer Paint &amp; Save Updated .HTML.</div>
                </div>
                <div class="item-box">
                  <div class="fn">3. {name}_live2d_layers.psd</div>
                  <div class="fd">4K ({cs} px) {lc}-layer separated RGBA PSD ready for Clip Studio Paint, Photoshop, Procreate &amp; personal Cubism self-rigging.</div>
                </div>
                <div class="item-box">
                  <div class="fn">4. User_Guide_EN_JA_ZH_KO.pdf + README</div>
                  <div class="fd">6-page illustrated 4-language OBS &amp; VTS streaming guide + quick-start cheat sheet.</div>
                </div>
              </div>
              <div class="spec-chips">
                <span class="spec-chip cyan">100% FREE (¥0)</span>
                <span class="spec-chip">WINDOWS .EXE</span>
                <span class="spec-chip cyan">NO CHROMA KEY OBS</span>
                <span class="spec-chip">4 LANGUAGES</span>
              </div>
              <div class="who-box">
                EVERYTHING INCLUDED AT ¥0: Stream on YouTube / Twitch / OBS immediately with Webcam or iPhone FaceID, or customize all {lc} 4K PSD layers freely.
              </div>
            </div>
            <div class="opt-card free">
              <div class="opt-head">
                <div class="pill pill-blue" style="font-size:23px;">OPTION 2 · TIP (¥{tip_price})</div>
                <span style="font-size:20px; font-weight:900; color:var(--blue);">任意・制作応援版</span>
              </div>
              <div class="opt-h2">Voluntary Support Tip</div>
              <div class="opt-jp">無料版と完全に同一内容（制作応援・投げ銭用）</div>
              <div class="polaroids">
                <div class="pol"><img src="{t_headband}" alt="Accessory" /><span>{self.cfg['headwear_en']}</span></div>
                <div class="pol"><img src="{t_bangs}" alt="Bangs" /><span>Bangs</span></div>
                <div class="pol"><img src="{t_eyes}" alt="Eyes" /><span>Eyes</span></div>
                <div class="pol"><img src="{t_body}" alt="Outfit" /><span>4K Outfit</span></div>
              </div>
              <div class="items">
                <div class="item-box">
                  <div class="fn">100% Identical Contents</div>
                  <div class="fd">Contains the exact same 5-file Full Pack ZIP as the Free ¥0 edition (nothing locked behind a paywall).</div>
                </div>
                <div class="item-box">
                  <div class="fn">Support Future Free Models</div>
                  <div class="fd">100% optional tip (¥{tip_price} + BOOTH BOOST) if you enjoy this model and want to help fund more 4K VTuber releases!</div>
                </div>
                <div class="item-box">
                  <div class="fn">Also Includes 4K {lc}-Layer PSD</div>
                  <div class="fd">Clean defringed RGBA parts ({cs} px) compatible with Clip Studio Paint, Photoshop, Procreate, and Live2D Cubism Editor.</div>
                </div>
              </div>
              <div class="spec-chips">
                <span class="spec-chip cyan">SAME 5 FILES</span>
                <span class="spec-chip">BOOTH BOOST OK</span>
                <span class="spec-chip cyan">{lc} RGBA LAYERS</span>
              </div>
              <div class="who-box">
                NOT REQUIRED TO DOWNLOAD: Grab the Free ¥0 pack first — tip only if you love using her!<br/>
                ※無料版と同じデータです。気に入っていただけた場合の任意応援としてご利用ください。
              </div>
            </div>
            """
        else:
            banner_sub = "同一BOOTHページ内のバリエーションから選べます（無料PSD版 / 配信フルセット完全版）"
            banner_pill = "SAME POST · 2 TIERS"
            cards_body = f"""
            <div class="opt-card free">
              <div class="opt-head">
                <div class="pill pill-cyan" style="font-size:24px;">OPTION 1 · FREE (¥0)</div>
                <span style="font-size:20px; font-weight:900; color:var(--blue);">無料ダウンロード</span>
              </div>
              <div class="opt-h2">4K {lc}-Layer PSD Only</div>
              <div class="opt-jp">パーツ分け済み 4K PSDデータ単体</div>
              <div class="polaroids">
                <div class="pol"><img src="{t_headband}" alt="Accessory" /><span>{self.cfg['headwear_en']}</span></div>
                <div class="pol"><img src="{t_bangs}" alt="Bangs" /><span>Bangs</span></div>
                <div class="pol"><img src="{t_eyes}" alt="Eyes" /><span>Eyes</span></div>
                <div class="pol"><img src="{t_body}" alt="Outfit" /><span>4K Outfit</span></div>
              </div>
              <div class="items">
                <div class="item-box">
                  <div class="fn">{name}_live2d_layers.psd</div>
                  <div class="fd">4K ({cs} px) · {lc} clean defringed RGBA parts: bangs, side locks, solid back hair, ears, full round eyes, mouth kit, outfit &amp; accessories.</div>
                </div>
                <div class="item-box">
                  <div class="fn">README_FREE_PSD_EN_JA_ZH_KO.txt</div>
                  <div class="fd">Full layer guide &amp; usage terms in EN / 日本語 / 中文 / 한국어.</div>
                </div>
                <div class="item-box">
                  <div class="fn">Compatible Editors</div>
                  <div class="fd">Clip Studio Paint, Adobe Photoshop, Procreate, Krita, and Live2D Cubism Editor (personal self-rigging OK).</div>
                </div>
              </div>
              <div class="spec-chips">
                <span class="spec-chip cyan">{cs} (4K)</span>
                <span class="spec-chip">{lc} RGBA LAYERS</span>
                <span class="spec-chip cyan">ZERO WHITE HALOS</span>
              </div>
              <div class="who-box">
                BEST FOR: Clip Studio Paint / Photoshop / Procreate custom edits &amp; personal Live2D Cubism self-rigging.<br/>
                クリスタ・Procreate加筆や、Live2D Cubism自作モデリング練習に。
              </div>
            </div>
            <div class="opt-card paid">
              <div class="opt-head">
                <div class="pill pill-accent" style="font-size:24px;">OPTION 2 · PAID PACK</div>
                <span style="font-size:20px; font-weight:900; color:var(--accent);">完全版フルセット</span>
              </div>
              <div class="opt-h2">Ready-to-Stream Model + App + PSD</div>
              <div class="opt-jp">届いて60秒でOBS配信できる完全パッケージ（全5ファイル）</div>
              <div class="items">
                <div class="item-box">
                  <div class="fn">1. {name}.exe (Windows 10/11)</div>
                  <div class="fd">1-Drag True-Alpha OBS feed (NO Chroma Key), 0px Transparent Desktop Popup, 6ms CPU Webcam, VTS Port 8001 / iPhone FaceID, 12 Global Hotkeys (Ctrl+1..=).</div>
                </div>
                <div class="item-box">
                  <div class="fn">2. {name}_Studio.html (Offline 4K)</div>
                  <div class="fd">100% offline 4K WebGL2 Studio (Windows / macOS / Linux) + built-in 4K Layer Paint &amp; Save Updated .HTML.</div>
                </div>
                <div class="item-box">
                  <div class="fn">3. {name}_live2d_layers.psd</div>
                  <div class="fd">Same 4K ({cs} px) {lc}-layer RGBA PSD included for custom repainting &amp; Procreate/CSP edits.</div>
                </div>
                <div class="item-box">
                  <div class="fn">4. User_Guide_EN_JA_ZH_KO.pdf + README</div>
                  <div class="fd">6-page illustrated 4-language OBS &amp; VTS streaming guide + quick-start cheat sheet.</div>
                </div>
              </div>
              <div class="spec-chips">
                <span class="spec-chip">WINDOWS .EXE</span>
                <span class="spec-chip cyan">NO CHROMA KEY OBS</span>
                <span class="spec-chip">12 GLOBAL HOTKEYS</span>
                <span class="spec-chip cyan">4 LANGUAGES</span>
              </div>
              <div class="who-box">
                BEST FOR: Instant YouTube / Twitch / OBS streaming with Webcam or iPhone FaceID — zero Cubism setup needed.
              </div>
            </div>
            """
        body = f"""
        <div class="s2-wrap ht-sky">
          <div class="slide-banner ht-navy">
            <div>
              {title_svg}
              <div class="banner-sub" style="color:#E2F2FF; margin-left:14px;">{banner_sub}</div>
            </div>
            <div class="pill pill-cyan" style="font-size:21px; transform:rotate(2deg);">{banner_pill}</div>
          </div>
          {sparkle_svg(1484, 152, 54, "#FFFFFF", self.ink, 14)}
          {diamond_svg(26, 200, 34, self.cyan, self.ink, -12)}
          <div class="s2-main">
            {cards_body}
          </div>
          <div class="warn-tape">
            <div class="wt-pill">IMPORTANT</div>
            <div class="wt-txt">
              Standalone Windows .exe &amp; Offline 4K .html Runtime — Live2D Cubism .moc3 / .cmo3 files are NOT included.<br/>
              ※専用アプリ(.exe)・オフラインWeb版(.html)で動作します。Cubism用 .moc3 は同梱されません（付属4K PSDから自作リグ可能です）。
            </div>
          </div>
        </div>
        """
        return wrap_doc(self.base_css, body, css)

    def slide_03_expressions(self) -> str:
        items = [
            ("01_happy",        "Ctrl+1", "Happy (^ ^)",  "笑顔",          "ht-sky"),
            ("02_sad",          "Ctrl+2", "Sad",          "悲しみ",        "ht-cream"),
            ("03_wide_eyed",    "Ctrl+3", "Wide-Eyed",    "驚き・見開き",  "ht-cyan"),
            ("04_half_eyes",    "Ctrl+4", "Half-Closed",  "ジト目",        "ht-sky"),
            ("05_blush",        "Ctrl+5", "Blush",        "照れ",          "ht-cream"),
            ("06_gloom",        "Ctrl+6", "Gloom",        "青ざめ",        "ht-sky"),
            ("07_dark_eyes",    "Ctrl+7", "Dark Eyes",    "闇目",          "ht-cyan"),
            ("08_no_highlight", "Ctrl+8", "No Highlight", "ハイライト消",  "ht-cream"),
            ("09_blank_eyes",   "Ctrl+9", "Blank Eyes",   "白目",          "ht-sky"),
            ("10_lean_forward", "Ctrl+0", "Lean Forward", "前傾",          "ht-cyan"),
            ("11_chibi",        "Ctrl+-", "Chibi Mode",   "ミニ化",        "ht-cream"),
            ("12_headband_off", "Ctrl+=", f"{self.cfg['headwear_en']} OFF", f"{self.cfg['headwear_jp']}切", "ht-sky"),
        ]
        cards_html = []
        for idx, (fname, hk, en_lbl, jp_lbl, bg_cls) in enumerate(items):
            img = self._uri(f"expr_{fname}.png")
            hk_bg = "#FFFFFF" if idx % 2 == 0 else self.cyan
            cards_html.append(f"""
              <div class="ex-panel">
                <div class="ex-img {bg_cls}">
                  <img src="{img}" alt="{en_lbl}" />
                  <span class="ex-hk" style="background:{hk_bg};">{hk}</span>
                </div>
                <div class="ex-bar"><span class="en">{en_lbl}</span><span class="jp">{jp_lbl}</span></div>
              </div>
            """)
        title_svg = self._title("12 EXPRESSIONS", 840, 108, 88, "#FFFFFF", self.cyan, 16, "start", -1.5)
        css = f"""
          .s3-wrap {{ width:100%; height:100%; display:flex; flex-direction:column; }}
          .s3-grid {{ flex:1; padding:26px 34px 24px 34px; display:grid; grid-template-columns:repeat(4, 1fr); grid-template-rows:repeat(3, 1fr); gap:20px; }}
          .ex-panel {{ border:4.5px solid var(--ink); border-radius:18px; box-shadow:7px 7px 0 var(--ink); background:var(--ink); overflow:hidden; display:flex; flex-direction:column; }}
          .ex-img {{ position:relative; flex:1; overflow:hidden; }}
          .ex-img img {{ width:100%; height:100%; object-fit:cover; object-position:center 42%; filter:{self.char_filter or 'none'}; }}
          .ex-hk {{ position:absolute; top:10px; right:10px; padding:4px 12px; border-radius:999px; border:3px solid var(--ink); box-shadow:3px 3px 0 var(--ink); color:var(--ink); font-family:Consolas, "Bahnschrift", monospace; font-size:15px; font-weight:900; }}
          .ex-bar {{ padding:10px 14px; background:var(--ink); color:#FFFFFF; display:flex; align-items:baseline; justify-content:space-between; border-top:4px solid var(--ink); }}
          .ex-bar .en {{ font-size:18.5px; font-weight:900; }}
          .ex-bar .jp {{ font-size:15.5px; font-weight:800; color:var(--cyan); }}
        """
        body = f"""
        <div class="s3-wrap ht-cream">
          <div class="slide-banner ht-blue">
            {sunburst_svg(280, 90, 1576, 186, "rgba(255,255,255,0.12)", 18)}
            <div style="position:relative; z-index:4;">
              {title_svg}
              <div class="banner-sub" style="color:#EBF4FF; margin-left:14px;">全12種の表情・演出差分（フルスクリーンゲーム中も効くグローバルキー対応）</div>
            </div>
            <div class="pill pill-accent" style="position:relative; z-index:4; font-size:21px; transform:rotate(2deg);">HOTKEYS: Ctrl+1..=</div>
          </div>
          {sparkle_svg(1485, 160, 50, "#FFFFFF", self.ink, 14)}
          <div class="s3-grid">{''.join(cards_html)}</div>
          <div class="bottom-tape ht-navy" style="color:#E4F2FF;">
            <span>SWITCH MODIFIER ANYTIME: <strong style="color:var(--accent);">Ctrl / Alt / Ctrl+Shift</strong></span>
            <span style="color:var(--cyan);">1-CLICK REMOTE DECK · {'100% FREE FULL PACK' if self.cfg.get('pricing_mode') == 'free_donation' else 'PAID COMPLETE PACK'}</span>
          </div>
        </div>
        """
        return wrap_doc(self.base_css, body, css)

    def slide_04_physics_angles(self) -> str:
        a_l = self._uri("angle_left.png")
        a_f = self._uri("angle_front.png")
        a_r = self._uri("angle_right.png")
        vowels = [("A", "あ"), ("I", "い"), ("U", "う"), ("E", "え"), ("O", "お")]
        v_html = "".join(f"""
          <div class="v-card">
            <div class="v-bub{' active' if v == 'O' else ''}">
              <span class="vl">{v}</span><span class="vj">{jp}</span>
            </div>
            <div class="v-photo"><img src="{self._uri(f'vowel_{v}.png')}" alt="Vowel {v}" /></div>
          </div>
        """ for v, jp in vowels)
        t1 = self._title("3/4 HEAD TRACKING", 860, 96, 78, "#FFFFFF", self.cyan, 15, "start", -1.4)
        t2 = self._title("A·I·U·E·O LIP-SYNC", 860, 96, 80, self.blue, self.cyan, 15, "start", -1.4)
        css = f"""
          .s4-wrap {{ width:100%; height:100%; display:flex; flex-direction:column; }}
          .top-band {{ position:relative; height:760px; padding:26px 40px 30px 40px; border-bottom:8px solid var(--ink); display:flex; flex-direction:column; overflow:hidden; }}
          .top-hdr {{ position:relative; z-index:5; display:flex; align-items:center; justify-content:space-between; }}
          .angles-grid {{ position:relative; z-index:5; margin-top:18px; flex:1; display:grid; grid-template-columns:repeat(3, 1fr); gap:26px; }}
          .ang-box {{ border:5px solid var(--ink); border-radius:22px; box-shadow:9px 9px 0 var(--ink); overflow:hidden; display:flex; flex-direction:column; background:var(--cream); }}
          .ang-box:nth-child(1) {{ transform:rotate(-1.2deg); }}
          .ang-box:nth-child(3) {{ transform:rotate(1.2deg); }}
          .ang-img {{ flex:1; overflow:hidden; }}
          .ang-img img {{ width:100%; height:100%; object-fit:cover; object-position:center 40%; filter:{self.char_filter or 'none'}; }}
          .ang-foot {{ padding:12px 16px; background:var(--ink); color:#FFFFFF; display:flex; justify-content:space-between; align-items:center; font-size:20px; font-weight:900; }}
          .ang-foot span:last-child {{ color:var(--cyan); font-size:17px; }}
          .bot-band {{ position:relative; flex:1; padding:24px 40px 26px 40px; display:flex; flex-direction:column; justify-content:space-between; }}
          .bot-hdr {{ display:flex; align-items:center; justify-content:space-between; }}
          .vowel-strip {{ margin-top:14px; display:grid; grid-template-columns:repeat(5, 1fr); gap:18px; }}
          .v-card {{ display:flex; flex-direction:column; align-items:center; gap:12px; }}
          .v-bub {{ width:104px; height:104px; border-radius:50%; border:5px solid var(--ink); box-shadow:6px 6px 0 var(--ink); background:#FFFFFF; display:flex; flex-direction:column; align-items:center; justify-content:center; line-height:1; }}
          .v-bub.active {{ background:var(--periwinkle); transform:scale(1.08); }}
          .v-bub .vl {{ font-family:Impact, "Arial Black", sans-serif; font-size:46px; color:var(--ink); }}
          .v-bub .vj {{ margin-top:2px; font-size:18px; font-weight:900; color:var(--ink); }}
          .v-photo {{ width:100%; height:248px; border:4.5px solid var(--ink); border-radius:18px; box-shadow:7px 7px 0 var(--ink); overflow:hidden; background:#FFFFFF; }}
          .v-photo img {{ width:100%; height:100%; object-fit:cover; object-position:center 50%; filter:{self.char_filter or 'none'}; }}
          .phys-pills {{ margin-top:18px; display:grid; grid-template-columns:repeat(2, 1fr); gap:14px; }}
          .pp {{ padding:14px 20px; border:4px solid var(--ink); border-radius:16px; box-shadow:6px 6px 0 var(--ink); background:var(--ink); color:#FFFFFF; display:flex; align-items:center; justify-content:space-between; font-size:19px; font-weight:900; }}
          .pp.alt {{ background:#FFFFFF; color:var(--ink); }}
          .pp .jp {{ color:var(--cyan); font-size:16.5px; }}
          .pp.alt .jp {{ color:var(--blue); }}
        """
        body = f"""
        <div class="s4-wrap">
          <div class="top-band ht-blue">
            {sunburst_svg(788, 380, 1576, 760, "rgba(255,255,255,0.13)", 24)}
            {sparkle_svg(1020, 34, 52, "#FFFFFF", self.ink, 14)}
            <div class="top-hdr">
              {t1}
              <div class="pill pill-cyan" style="font-size:21px; transform:rotate(1.8deg);">3D首振り・視線・髪揺れ</div>
            </div>
            <div class="angles-grid">
              <div class="ang-box"><div class="ang-img ht-cyan"><img src="{a_l}" alt="Left 3/4" /></div><div class="ang-foot"><span>LEFT 3/4</span><span>左向き (-26°)</span></div></div>
              <div class="ang-box"><div class="ang-img ht-cream"><img src="{a_f}" alt="Front" /></div><div class="ang-foot"><span>FRONT</span><span>正面 (0°)</span></div></div>
              <div class="ang-box"><div class="ang-img ht-cyan"><img src="{a_r}" alt="Right 3/4" /></div><div class="ang-foot"><span>RIGHT 3/4</span><span>右向き (+26°)</span></div></div>
            </div>
          </div>
          <div class="bot-band ht-sky">
            {sparkle_svg(954, 34, 46, "#FFFFFF", self.ink, -12)}
            {diamond_svg(1018, 56, 30, self.cyan, self.ink, 12)}
            <div class="bot-hdr">
              {t2}
              <div class="pill pill-navy" style="font-size:20px;">母音リップシンク（カメラ＆マイク対応）</div>
            </div>
            <div class="vowel-strip">{v_html}</div>
            <div class="phys-pills">
              <div class="pp"><span>5-CHANNEL JELLY EYES</span><span class="jp">ぷるぷる5層瞳物理</span></div>
              <div class="pp alt"><span>HAIR &amp; EAR PHYSICS</span><span class="jp">前髪・横髪・後ろ髪・耳揺れ</span></div>
              <div class="pp alt"><span>TOGGLEABLE {self.cfg['headwear_en'].upper()}</span><span class="jp">{self.cfg['headwear_jp']}着脱 (Ctrl+=)</span></div>
              <div class="pp"><span>6ms CPU WEBCAM + VTS 8001</span><span class="jp">軽量カメラ＆iPhone面捕</span></div>
            </div>
          </div>
        </div>
        """
        return wrap_doc(self.base_css, body, css)

    def slide_05_streaming_and_paint(self) -> str:
        deck = self._uri("ui_remote_deck.png")
        paint = self._uri("ui_paint_light.png")
        t_obs = self._title("1-DRAG OBS", 620, 96, 82, "#FFFFFF", self.cyan, 15, "start", -2.0)
        t_pnt = self._title("LIVE 4K PAINT", 620, 96, 80, self.blue, self.cyan, 15, "start", -1.8)
        css = """
          .s5-wrap { width:100%; height:100%; display:flex; flex-direction:column; }
          .band-top { position:relative; height:790px; padding:36px 40px; border-bottom:8px solid var(--ink); display:grid; grid-template-columns:1.18fr 0.88fr; gap:32px; align-items:center; overflow:hidden; }
          .band-bot { position:relative; flex:1; padding:34px 40px; display:grid; grid-template-columns:0.84fr 1.24fr; gap:30px; align-items:center; overflow:hidden; }
          .bezel { position:relative; z-index:6; border:7px solid var(--ink); border-radius:24px; box-shadow:12px 12px 0 rgba(10, 15, 40, 0.72); overflow:hidden; background:#0C101C; }
          .bezel.obs-shot { transform:rotate(-1.3deg); }
          .bezel.paint-shot { transform:rotate(1.2deg); box-shadow:12px 12px 0 var(--ink); background:#FFFFFF; }
          .bezel img { width:100%; height:auto; max-height:670px; object-fit:contain; display:block; }
          .copy-col { position:relative; z-index:8; display:flex; flex-direction:column; gap:16px; }
          .copy-sub { font-size:21px; font-weight:900; color:var(--accent); margin-left:10px; }
          .band-bot .copy-sub { color:var(--blue); }
          .step-chip { padding:16px 20px; border:4px solid var(--ink); border-radius:18px; box-shadow:7px 7px 0 var(--ink); background:var(--cream); color:var(--ink); }
          .band-top .step-chip { box-shadow:7px 7px 0 #090E26; }
          .step-chip.accent { background:var(--accent); }
          .step-chip.cyan { background:var(--cyan); }
          .step-chip.navy { background:var(--ink); color:#FFFFFF; }
          .step-chip .st { font-size:21px; font-weight:900; line-height:1.2; }
          .step-chip .sd { margin-top:5px; font-size:16px; font-weight:700; line-height:1.38; opacity:0.90; }
          .lang-row { display:flex; flex-wrap:wrap; gap:10px; margin-top:4px; }
          .lang-row .pill { font-size:18px; padding:7px 16px; }
        """
        body = f"""
        <div class="s5-wrap">
          <div class="band-top ht-navy">
            {sparkle_svg(1474, 46, 56, "#FFFFFF", self.ink, 14)}
            {sparkle_svg(44, 690, 48, self.cyan, self.ink, -10)}
            {diamond_svg(920, 52, 34, self.cyan, self.ink, 16)}
            <div class="bezel obs-shot"><img src="{deck}" alt="Desktop OBS Remote Deck" /></div>
            <div class="copy-col">
              {t_obs}
              <div class="copy-sub">クロマキー不要・枠0pxの完全透過配信（.exe）</div>
              <div class="step-chip accent">
                <div class="st">1. STANDALONE WINDOWS .EXE</div>
                <div class="sd">Double-click to launch. Built-in 6ms CPU Webcam + VTS Port 8001 / iPhone FaceID.</div>
              </div>
              <div class="step-chip cyan">
                <div class="st">2. 1-DRAG TRUE-ALPHA OBS</div>
                <div class="sd">Drag the green button into OBS for an instant 1280x720 alpha Browser Source.</div>
              </div>
              <div class="step-chip">
                <div class="st">3. 0px TRANSPARENT POPUP</div>
                <div class="sd">Stays under games by default; scroll wheel resizes cleanly with zero crop.</div>
              </div>
            </div>
          </div>
          <div class="band-bot ht-cream">
            {sparkle_svg(42, 46, 52, self.cyan, self.ink, -14)}
            {sparkle_svg(1480, 680, 52, "#FFFFFF", self.ink, 12)}
            <div class="copy-col">
              {t_pnt}
              <div class="copy-sub">内蔵4Kペイント＆カスタム .HTML 保存</div>
              <div class="step-chip navy">
                <div class="st">EDIT ALL {self.cfg['layer_count']} LAYERS LIVE</div>
                <div class="sd">Repaint blush, eye colors, hair tips, or accessories with Alpha Lock &amp; Stabilizer.</div>
              </div>
              <div class="step-chip">
                <div class="st">1-CLICK SAVE UPDATED .HTML</div>
                <div class="sd">Export your repainted offline Studio immediately, or round-trip Procreate / CSP PSD edits.</div>
              </div>
              <div class="lang-row">
                <span class="pill pill-cyan">ENGLISH</span>
                <span class="pill pill-blue">日本語</span>
                <span class="pill pill-accent">中文</span>
                <span class="pill pill-navy">한국어</span>
              </div>
            </div>
            <div class="bezel paint-shot"><img src="{paint}" alt="Light Atelier Paint UI" /></div>
          </div>
        </div>
        """
        return wrap_doc(self.base_css, body, css)

    def slide_06_psd_and_terms(self) -> str:
        tiles = [
            ("headband.png",   self.cfg["headwear_en"], self.cfg["headwear_jp"]),
            ("bangs.png",      "Front Bangs",           "前髪"),
            ("side_hair.png",  "Side Locks L/R",        "横髪"),
            ("eyes_brows.png", "Eyes & Lashes",         "目・眉"),
            ("whale_ears.png", self.cfg["ear_en"],      self.cfg["ear_jp"]),
            ("face_base.png",  "Face & Mouth",          "顔ベース"),
            ("body_maid.png",  "Full Outfit",           "全身衣装"),
            ("back_hair.png",  "Solid Back Hair",       "後ろ髪"),
        ]
        cards = []
        for i, (fn, en, jp) in enumerate(tiles):
            rot = -1.6 if i % 2 == 0 else 1.5
            cards.append(f"""
              <div class="psd-card" style="transform:rotate({rot}deg);">
                <div class="psd-img checker-bg"><img src="{self._uri('psd_tiles/' + fn)}" alt="{en}" /></div>
                <div class="psd-cap"><span>{en}</span><span>{jp}</span></div>
              </div>
            """)
        title_svg = self._title("FREE 4K PSD", 680, 96, 84, "#FFFFFF", self.ink, 16, "start", -1.8)
        css = """
          .s6-wrap { width:100%; height:100%; display:flex; flex-direction:column; }
          .psd-top { position:relative; height:860px; padding:24px 38px 26px 38px; border-bottom:8px solid var(--ink); display:flex; flex-direction:column; overflow:hidden; }
          .psd-hdr { position:relative; z-index:6; display:flex; align-items:center; justify-content:space-between; flex-shrink:0; }
          .psd-grid { position:relative; z-index:6; margin-top:16px; flex:1; min-height:0; display:grid; grid-template-columns:repeat(4, 1fr); grid-template-rows:repeat(2, minmax(0, 1fr)); gap:20px; }
          .psd-card { min-height:0; border:4.5px solid var(--ink); border-radius:18px; box-shadow:7px 7px 0 var(--ink); background:#FFFFFF; overflow:hidden; display:flex; flex-direction:column; }
          .psd-img { flex:1; min-height:0; display:flex; align-items:center; justify-content:center; padding:12px; overflow:hidden; }
          .psd-img img { max-width:100%; max-height:100%; width:auto; height:auto; object-fit:contain; }
          .psd-cap { flex-shrink:0; padding:9px 13px; background:var(--ink); color:#FFFFFF; display:flex; justify-content:space-between; font-size:16px; font-weight:900; }
          .psd-cap span:last-child { color:var(--accent); font-size:14.5px; }
          .terms-bot { position:relative; flex:1; padding:26px 38px 28px 38px; display:grid; grid-template-columns:1fr 1fr; gap:28px; }
          .t-box { border:5px solid var(--ink); border-radius:22px; box-shadow:9px 9px 0 var(--ink); background:#FFFFFF; overflow:hidden; display:flex; flex-direction:column; }
          .t-head { padding:16px 24px; border-bottom:5px solid var(--ink); display:flex; align-items:center; gap:14px; }
          .t-box.ok .t-head { background:#22C55E; color:var(--ink); }
          .t-box.ng .t-head { background:#F43F5E; color:#FFFFFF; }
          .t-sym { width:44px; height:44px; border-radius:50%; border:4px solid var(--ink); background:#FFFFFF; color:var(--ink); display:flex; align-items:center; justify-content:center; font-size:28px; font-weight:900; }
          .t-head h2 { font-size:28px; font-weight:900; }
          .t-ul { flex:1; padding:20px 26px; list-style:none; display:flex; flex-direction:column; justify-content:space-between; gap:12px; }
          .t-ul li { font-size:17.5px; font-weight:900; line-height:1.35; color:var(--ink); padding-left:18px; position:relative; }
          .t-ul li::before { content:""; position:absolute; left:0; top:7px; width:9px; height:9px; background:var(--blue); transform:rotate(45deg); }
          .t-box.ng .t-ul li::before { background:#E11D48; }
          .t-ul .jp { display:block; margin-top:2px; font-size:15px; font-weight:700; color:#3D4E78; }
        """
        body = f"""
        <div class="s6-wrap">
          <div class="psd-top ht-cyan">
            {sunburst_svg(788, 420, 1576, 860, "rgba(255,255,255,0.16)", 24)}
            {sparkle_svg(660, 32, 50, "#FFFFFF", self.ink, 14)}
            {diamond_svg(730, 56, 30, "#FFFFFF", self.ink, -10)}
            <div class="psd-hdr">
              {title_svg}
              <div style="display:flex; gap:14px; align-items:center;">
                <div class="pill pill-accent" style="font-size:21px; transform:rotate(-1.5deg);">{self.cfg['layer_count']} CLEAN LAYERS</div>
                <div class="pill pill-navy" style="font-size:20px; transform:rotate(1.5deg);">{self.cfg['canvas_label']} · {'100% FREE PACK' if self.cfg.get('pricing_mode') == 'free_donation' else 'FREE + PAID'}</div>
              </div>
            </div>
            <div class="psd-grid">{''.join(cards)}</div>
          </div>
          <div class="terms-bot ht-cream">
            <div class="t-box ok">
              <div class="t-head"><div class="t-sym">○</div><h2>PERMITTED / 許可事項 (OK)</h2></div>
              <ul class="t-ul">
                <li>Monetized Streaming &amp; Videos (YouTube, Twitch, TikTok, Bilibili)<span class="jp">収益化配信（スパチャ・メンバーシップ等）・動画投稿・切り抜きOK</span></li>
                <li>SNS Icons, Thumbnails, Banners &amp; Stream Overlays<span class="jp">SNSアイコン・配信サムネイル・画面加工利用OK</span></li>
                <li>Custom Repainting, Color Edits &amp; Personal Cubism Self-Rigging<span class="jp">色変え・衣装加筆・付属PSDを使ったご自身用Live2DモデリングOK</span></li>
                <li>Credit Optional (Always Appreciated)<span class="jp">クレジット表記任意（記載していただけると励みになります）</span></li>
              </ul>
            </div>
            <div class="t-box ng">
              <div class="t-head"><div class="t-sym">×</div><h2>PROHIBITED / 禁止事項 (NG)</h2></div>
              <ul class="t-ul">
                <li>Redistribution, Resale, or Sharing Files ({'Free &amp; Support Editions' if self.cfg.get('pricing_mode') == 'free_donation' else 'Even the Free PSD'})<span class="jp">{'無料版・応援版を問わず' if self.cfg.get('pricing_mode') == 'free_donation' else '無料版・有料版を問わず'}データ本体の再配布・転売・共有は禁止</span></li>
                <li>Claiming Original Authorship or Selling Modified Derivatives<span class="jp">自作発言・改変データや自作リグの二次販売・配布は禁止</span></li>
                <li>AI Dataset Training, NFT Minting, Political / Hate Speech Use<span class="jp">AI学習素材への登録・NFT化・公序良俗に反する利用は禁止</span></li>
                <li>Non-Exclusive Model (Multiple Creators May Use It)<span class="jp">※汎用モデルのため複数の方が利用可能です（著作権は譲渡されません）</span></li>
              </ul>
            </div>
          </div>
        </div>
        """
        return wrap_doc(self.base_css, body, css)

    def slide_07_light_editor(self) -> str:
        paint_big = self._uri("ui_editor_paint_light_big.png")
        phys_big = self._uri("ui_editor_physics_light_big.png")
        title_svg = self._title("LIGHT STUDIO EDITOR", 960, 102, 82, "#FFFFFF", self.cyan, 16, "start", -1.3)
        css = """
          .s7-wrap { width:100%; height:100%; display:flex; flex-direction:column; }
          .s7-body { flex:1; padding:26px 36px; display:flex; flex-direction:column; gap:22px; overflow:hidden; }
          .hero-editor-frame { position:relative; z-index:6; border:6px solid var(--ink); border-radius:22px; box-shadow:10px 10px 0 var(--ink); background:#FFFFFF; overflow:hidden; }
          .hero-editor-frame img { width:100%; height:auto; max-height:785px; object-fit:contain; display:block; }
          .bottom-row { flex:1; min-height:0; display:grid; grid-template-columns:1.15fr 0.95fr; gap:24px; align-items:stretch; }
          .sub-editor-frame { position:relative; border:5px solid var(--ink); border-radius:20px; box-shadow:8px 8px 0 var(--ink); background:#FFFFFF; overflow:hidden; display:flex; align-items:center; justify-content:center; }
          .sub-editor-frame img { width:100%; height:100%; object-fit:cover; object-position:top center; display:block; }
          .sub-tag { position:absolute; bottom:12px; left:12px; padding:5px 14px; border-radius:999px; border:3px solid var(--ink); background:#FFFFFF; color:var(--ink); font-size:15px; font-weight:900; box-shadow:4px 4px 0 var(--ink); }
          .feat-col { display:flex; flex-direction:column; justify-content:space-between; gap:14px; }
          .feat-card { flex:1; padding:16px 20px; border:4.5px solid var(--ink); border-radius:18px; box-shadow:7px 7px 0 var(--ink); background:#FFFFFF; display:flex; flex-direction:column; justify-content:center; }
          .feat-card.aqua { background:var(--cyan); }
          .feat-card.navy { background:var(--navy); color:#FFFFFF; }
          .feat-card .ft { font-size:21px; font-weight:900; line-height:1.2; }
          .feat-card .fd { margin-top:5px; font-size:15.5px; font-weight:700; line-height:1.38; color:#2A3A68; }
          .feat-card.navy .fd { color:#DCEBFF; }
          .feat-card.aqua .fd { color:var(--ink); }
        """
        body = f"""
        <div class="s7-wrap ht-sky">
          <div class="slide-banner ht-blue">
            {sunburst_svg(280, 90, 1576, 186, "rgba(255,255,255,0.14)", 20)}
            <div style="position:relative; z-index:4;">
              {title_svg}
              <div class="banner-sub" style="color:#EBF5FF; margin-left:14px;">内蔵ライトモード4Kエディター（{self.cfg['layer_count']}パーツ直接ペイント・物理調整・色調補正）</div>
            </div>
            <div class="pill pill-cream" style="position:relative; z-index:4; font-size:20px; transform:rotate(1.8deg);">LIGHT THEME · NO INSTALL</div>
          </div>
          {sparkle_svg(1484, 156, 48, "#FFFFFF", self.ink, 14)}
          {diamond_svg(24, 204, 30, self.cyan, self.ink, -12)}
          <div class="s7-body">
            <div class="hero-editor-frame"><img src="{paint_big}" alt="Light Mode Inspect and Paint Editor" /></div>
            <div class="bottom-row">
              <div class="sub-editor-frame">
                <img src="{phys_big}" alt="Light Mode Jelly and Hair Physics Editor" />
                <span class="sub-tag">JELLY EYES &amp; HAIR PHYSICS TUNER</span>
              </div>
              <div class="feat-col">
                <div class="feat-card">
                  <div class="ft">1. Paint All {self.cfg['layer_count']} Parts Live / 全{self.cfg['layer_count']}パーツ直接加筆</div>
                  <div class="fd">Round, Airbrush, Ink &amp; Halftone brushes with Alpha Lock, Mirror Symmetry &amp; live 3D preview.</div>
                </div>
                <div class="feat-card aqua">
                  <div class="ft">2. Tune Physics &amp; Color / 物理＆色調リアルタイム調整</div>
                  <div class="fd">Customize jelly-eye bounce, hair sway, brightness, contrast &amp; saturation right in Light Mode.</div>
                </div>
                <div class="feat-card navy">
                  <div class="ft">3. 1-Click Save Updated .HTML / そのまま保存</div>
                  <div class="fd">Export your customized offline Studio or round-trip Procreate / CSP PSD edits with zero re-rigging.</div>
                </div>
              </div>
            </div>
          </div>
        </div>
        """
        return wrap_doc(self.base_css, body, css)

    def slide_08_youtube_cover(self) -> str:
        """Clean 1280x720 YouTube A/B Variant A thumbnail (no price, zero shoe overlap)."""
        full = self._uri("full_body_tall.png")
        upper = self._uri("hero_closeup_upper.png")
        logo_svg = self._title(self.cfg["jp_title"], 680, 108, 76, "#FFFFFF", self.cyan, 15, "middle", -1.0, self.jp_font)
        sub_svg = self._title(self.cfg["jp_sub"], 680, 52, 30, "#FFFFFF", self.ink, 10, "middle", -0.6, self.jp_font)
        return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8" />
<style>{self.base_css}
  html, body {{ width:1280px; height:720px; }}
  .yt-stage {{
    position:relative; width:1280px; height:720px; overflow:hidden;
    border:10px solid var(--ink); filter:{self.stage_filter};
  }}
  .yt-left {{ position:absolute; inset:0; z-index:1; }}
  .yt-right {{ position:absolute; inset:0; z-index:2; clip-path:polygon(38% 0%, 100% 0%, 100% 100%, 31% 100%); }}
  .yt-slash {{ position:absolute; inset:0; z-index:12; pointer-events:none; }}
  .yt-full {{ position:absolute; left:10px; top:16px; height:676px; width:auto; z-index:8;
    filter:{self.char_filter}drop-shadow(8px 8px 0 rgba(54,114,255,0.24)); }}
  .yt-upper {{ position:absolute; right:-48px; top:188px; height:830px; width:auto; z-index:9;
    filter:{self.char_filter}drop-shadow(-10px 8px 0 rgba(23,35,82,0.30)); }}
  .yt-banner {{
    position:absolute; left:520px; right:26px; top:22px; height:172px; z-index:20;
    border:5px solid var(--ink); border-radius:18px; box-shadow:8px 8px 0 var(--ink);
    display:flex; flex-direction:column; align-items:center; justify-content:center; padding:8px 16px;
  }}
  .yt-pills {{
    position:absolute; left:492px; bottom:28px; z-index:22; display:flex; gap:12px;
  }}
  .yt-pills .pill {{ font-size:20px; padding:8px 18px; }}
</style>
</head>
<body>
<div class="yt-stage">
  <div class="yt-left ht-cream">
    {sunburst_svg(210, 360, 1260, 700, "rgba(122,168,255,0.14)", 20)}
    <img class="yt-full" src="{full}" alt="{self.cfg['name']} Full" />
  </div>
  <div class="yt-right ht-blue">
    {sunburst_svg(920, 400, 1260, 700, "rgba(255,255,255,0.14)", 24)}
    <img class="yt-upper" src="{upper}" alt="{self.cfg['name']} Close-Up" />
  </div>
  <svg class="yt-slash" viewBox="0 0 1260 700" preserveAspectRatio="none">
    <line x1="479" y1="0" x2="391" y2="700" stroke="{self.ink}" stroke-width="12" />
    <line x1="488" y1="0" x2="400" y2="700" stroke="{self.cyan}" stroke-width="4.5" />
  </svg>
  <div class="yt-banner ht-navy">
    {sunburst_svg(350, 86, 700, 172, "rgba(60,230,255,0.14)", 16)}
    <div style="position:relative; z-index:5;">{logo_svg}</div>
    <div style="position:relative; z-index:5; margin-top:2px;">{sub_svg}</div>
  </div>
  <div class="yt-pills">
    <span class="pill pill-cyan">{'完全無料配布' if self.cfg.get('pricing_mode') == 'free_donation' else '無料PSDあり'}</span>
    <span class="pill pill-accent">OBS即配信</span>
  </div>
  {sparkle_svg(38, 34, 42, "#FFFFFF", self.ink, -14)}
  {sparkle_svg(1204, 214, 44, self.cyan, self.ink, 12)}
</div>
</body>
</html>"""


def main() -> None:
    ap = argparse.ArgumentParser(description="Render stylized anime halftone BOOTH 1:1 gallery + banner + YouTube cover")
    ap.add_argument("--assets", required=True, help="Directory generated by capture_booth_assets.py")
    ap.add_argument("--out", required=True, help="Output directory for rendered PNG slides")
    ap.add_argument("--name", default="DeepSeekMaid", help="Model ASCII name used in filenames")
    ap.add_argument("--jp-title", default="深海クジラメイド", help="Japanese display title for cover & banner")
    ap.add_argument("--jp-sub", default="ディープシークメイド  Live2Dモデル", help="Japanese subtitle")
    ap.add_argument("--headwear-en", default="Maid Headband", help="English label for toggleable headwear")
    ap.add_argument("--headwear-jp", default="カチューシャ", help="Japanese label for toggleable headwear")
    ap.add_argument("--ear-en", default="Whale Ears L/R", help="English label for ears PSD tile")
    ap.add_argument("--ear-jp", default="クジラ耳", help="Japanese label for ears PSD tile")
    ap.add_argument("--layer-count", type=int, default=29, help="Total RGBA layer count in 4K PSD")
    ap.add_argument("--canvas-label", default="3072 x 4992", help="Canvas resolution text")
    ap.add_argument("--palette-json", default=None, help="Optional JSON file overriding palette hex colors")
    ap.add_argument("--no-char-filter", action="store_true", help="Disable extra CSS brightness/contrast/saturation lift (when model already bakes color grade)")
    ap.add_argument("--pricing-mode", choices=["two_tier", "free_donation"], default="two_tier", help="two_tier (Free PSD + Paid Pack) or free_donation (100% Free Full Pack + Voluntary Support Tip)")
    ap.add_argument("--tip-price", type=int, default=500, help="Suggested optional donation amount in JPY for free_donation mode")
    ap.add_argument("--skip-youtube-cover", action="store_true", help="Skip 08_youtube_thumbnail_1280x720.png")
    args = ap.parse_args()

    pal = dict(DEFAULT_PALETTE)
    if args.palette_json:
        pal.update(json.loads(Path(args.palette_json).read_text(encoding="utf-8")))

    cfg = {
        "name": args.name,
        "jp_title": args.jp_title,
        "jp_sub": args.jp_sub,
        "headwear_en": args.headwear_en,
        "headwear_jp": args.headwear_jp,
        "ear_en": args.ear_en,
        "ear_jp": args.ear_jp,
        "layer_count": args.layer_count,
        "canvas_label": args.canvas_label,
        "no_char_filter": args.no_char_filter,
        "pricing_mode": args.pricing_mode,
        "tip_price": args.tip_price,
    }

    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    renderer = GalleryRenderer(Path(args.assets).resolve(), cfg, pal)

    slides = [
        ("01_thumbnail_cover.png",               renderer.slide_01_cover),
        ("02_tier_comparison_whats_included.png", renderer.slide_02_tiers),
        ("03_expressions_12_showcase.png",       renderer.slide_03_expressions),
        ("04_head_angles_and_physics.png",       renderer.slide_04_physics_angles),
        ("05_streaming_obs_and_paint.png",       renderer.slide_05_streaming_and_paint),
        ("06_free_psd_layers_and_terms.png",     renderer.slide_06_psd_and_terms),
        ("07_light_mode_editor_showcase.png",    renderer.slide_07_light_editor),
    ]

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1600, "height": 1600}, device_scale_factor=1.0)
        for fname, fn in slides:
            html = fn()
            hits = EMOJI_RE.findall(html)
            assert not hits, f"Emoji found in {fname}: {hits[:5]}"
            page.set_content(html, wait_until="load")
            page.wait_for_timeout(150)
            out_path = out_dir / fname
            page.screenshot(path=str(out_path))
            print(f"[booth-gallery] Rendered {fname} ({out_path.stat().st_size / 1024:.1f} KB)")
        page.close()

        bpage = browser.new_page(viewport={"width": 1920, "height": 480}, device_scale_factor=1.0)
        bhtml = renderer.slide_00_shop_banner()
        assert not EMOJI_RE.findall(bhtml), "Emoji found in shop banner!"
        bpage.set_content(bhtml, wait_until="load")
        bpage.wait_for_timeout(150)
        bpath = out_dir / "00_model_name_banner_1920x480.png"
        bpage.screenshot(path=str(bpath))
        print(f"[booth-gallery] Rendered {bpath.name} ({bpath.stat().st_size / 1024:.1f} KB)")
        bpage.close()

        if not args.skip_youtube_cover:
            ypage = browser.new_page(viewport={"width": 1280, "height": 720}, device_scale_factor=1.0)
            yhtml = renderer.slide_08_youtube_cover()
            assert not EMOJI_RE.findall(yhtml), "Emoji found in YouTube cover!"
            ypage.set_content(yhtml, wait_until="load")
            ypage.wait_for_timeout(150)
            ypath = out_dir / "08_youtube_thumbnail_1280x720.png"
            ypage.screenshot(path=str(ypath))
            print(f"[booth-gallery] Rendered {ypath.name} ({ypath.stat().st_size / 1024:.1f} KB)")
            ypage.close()

        browser.close()
    print(f"[booth-gallery] ALL HALFTONE BOOTH ASSETS RENDERED (ZERO EMOJIS) -> {out_dir}")


if __name__ == "__main__":
    main()
