"""
Live2dMaker — 4-Language Illustrated User Guide PDF Builder (EN / JA / ZH / KO).

Captures fresh real screenshots + 12-expression thumbnail portraits directly from
a character's standalone 4K *_Studio.html, composes a clean 6-page A4 print-ready
HTML manual harmonized to the character's color theme, and exports a crisp vector
text + high-res image PDF via headless Chromium (Playwright `page.pdf`).
"""

from __future__ import annotations

import argparse
import base64
import io
from pathlib import Path
from PIL import Image
from playwright.sync_api import sync_playwright


def _img_file_to_data_uri(path: Path, max_w: int = 1280, quality: int = 86) -> str:
    im = Image.open(path)
    if im.mode == "RGBA":
        if im.width > max_w:
            sc = max_w / float(im.width)
            im = im.resize((max_w, max(1, int(round(im.height * sc)))), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, format="WEBP", quality=quality)
        return "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    im = im.convert("RGB")
    if im.width > max_w:
        sc = max_w / float(im.width)
        im = im.resize((max_w, max(1, int(round(im.height * sc)))), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=quality, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def capture_guide_screenshots(studio_html: Path, assets_dir: Path) -> tuple[dict[str, str], dict]:
    assets_dir.mkdir(parents=True, exist_ok=True)
    uris: dict[str, str] = {}
    rig_meta: dict = {"canvas_w": 3072, "canvas_h": 4992, "part_count": 29, "expressions": []}

    init_js = """(() => {
      const orig = HTMLCanvasElement.prototype.getContext;
      HTMLCanvasElement.prototype.getContext = function(type, attrs) {
        if (type === "webgl2" || type === "webgl") {
          attrs = Object.assign({}, attrs || {}, { alpha: true, premultipliedAlpha: true, preserveDrawingBuffer: true, antialias: true });
        }
        return orig.call(this, type, attrs);
      };
    })();"""

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        # 1. Desktop Studio UI Screenshots (1440x900)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto(studio_html.as_uri() + "?lang=en", wait_until="domcontentloaded")
        page.wait_for_timeout(1400)

        # Shot A: Split-Stage Inspect & Paint UI (explicitly open Paint tab since customer release defaults to Pose!)
        page.evaluate("""() => {
          if (typeof openTab === "function") openTab("paint");
        }""")
        page.wait_for_timeout(450)
        page.evaluate("""() => {
          if (typeof setPaintExpanded === "function") setPaintExpanded(false);
          if (typeof setMode === "function") setMode("static", { silent: true });
          const lm = RIG.landmarks || {};
          const head = lm.head || {};
          snapStageToPoint((head.center && head.center[0]) || CANVAS_W * 0.5, ((head.center && head.center[1]) || CANVAS_H * 0.18) + CANVAS_H * 0.12, 1.85);
          if (typeof P !== "undefined") { P.ParamEyeLOpen = 1.0; P.ParamEyeROpen = 1.0; }
          if (typeof TARGET_P !== "undefined") { TARGET_P.ParamEyeLOpen = 1.0; TARGET_P.ParamEyeROpen = 1.0; }
        }""")
        page.wait_for_timeout(350)
        p_paint = assets_dir / "shot_paint_ui.png"
        page.screenshot(path=str(p_paint))
        uris["paint_ui"] = _img_file_to_data_uri(p_paint, max_w=1320, quality=86)

        # Shot B: Real Desktop .exe 2-Path OBS & Popup Remote Deck!
        dpage = browser.new_page(viewport={"width": 1360, "height": 860})
        dpage.add_init_script("window.__L2D_DESKTOP_HOST__ = true; window.__L2D_DESKTOP_PORT__ = 49210;")
        dpage.goto(studio_html.as_uri() + "?lang=en", wait_until="domcontentloaded")
        dpage.wait_for_timeout(1200)
        dpage.evaluate("""() => {
          if (typeof openObsRemoteDeck === "function") openObsRemoteDeck(true);
          obsPopupPausesMain = true;
          desktopObsFeedClients = 1;
          desktopBorderlessOpen = false;
          if (typeof updateDesktopObsBadgeUI === "function") updateDesktopObsBadgeUI();
        }""")
        dpage.wait_for_timeout(300)
        p_desk = assets_dir / "shot_desktop_obs_deck.png"
        # Crop tightly around the centered OBS Remote Deck modal so buttons & 1-drag handle are crystal-clear!
        deck_card = dpage.locator("#obsRemoteDeck > div").first
        if deck_card.count() > 0:
            deck_card.screenshot(path=str(p_desk))
        else:
            dpage.screenshot(path=str(p_desk))
        uris["desktop_obs_deck"] = _img_file_to_data_uri(p_desk, max_w=1100, quality=90)
        dpage.close()

        # Shot C: Track Setup Drawer with Live Meters
        page.evaluate("""() => {
          window.__studioStreamer.setMode(true, { silent: true, frame: "bust" });
          applyStageBackdrop("studio-dark", false);
          window.__studioStreamer.showObsCard(false);
          window.__studioStreamer.toggleObsGuide(false);
          window.__studioStreamer.toggleVtsDrawer(true);
          const mb = document.getElementById("mTrkMouthBar");
          const mv = document.getElementById("mTrkMouthVal");
          const ml = document.getElementById("mTrkVowel");
          if (mb) mb.style.width = "68%";
          if (mv) mv.textContent = "0.68";
          if (ml) ml.textContent = "A";
        }""")
        page.wait_for_timeout(300)
        p_trk = assets_dir / "shot_track_setup.png"
        page.screenshot(path=str(p_trk))
        uris["track_setup"] = _img_file_to_data_uri(p_trk, max_w=1280, quality=86)
        page.close()

        # 2. Cover Transparent Full-Body Hero + 12 Expression Thumbnails (WebGL2 Transparent!)
        tpage = browser.new_page(viewport={"width": 640, "height": 760})
        tpage.add_init_script(init_js)
        tpage.goto(studio_html.as_uri() + "?streamer=1&obs=1&bg=transparent&frame=full&lang=en", wait_until="domcontentloaded")
        tpage.wait_for_timeout(1300)

        rig_meta = tpage.evaluate("""() => ({
          canvas_w: (RIG.canvas_size && RIG.canvas_size[0]) || 3072,
          canvas_h: (RIG.canvas_size && RIG.canvas_size[1]) || 4992,
          part_count: Array.isArray(RIG.parts) ? RIG.parts.length : 29,
          expressions: (RIG.expressions || []).map(e => ({ id: e.id, label: e.label || e.id, def: !!e.default })),
        })""")

        tpage.evaluate("""() => {
          window.requestAnimationFrame = () => 0;
          mode = "manual";
          window.__renderExprThumb = (exprId, isFull) => {
            if (isFull) {
              resetStageView(false);
            } else if (exprId === "expr_chibi") {
              snapStageToPoint(CANVAS_W * 0.5, CANVAS_H * 0.62, 1.58);
            } else {
              const lm = RIG.landmarks || {};
              const head = lm.head || {};
              const cx = (head.center && head.center[0]) || CANVAS_W * 0.5;
              const cy = (head.center && head.center[1]) || CANVAS_H * 0.18;
              snapStageToPoint(cx, cy + CANVAS_H * 0.035, 3.15);
            }
            for (const ex of (RIG.expressions || [])) {
              let want = !!ex.default;
              if (exprId && ex.id === exprId) want = !ex.default;
              EXPR_TARGET[ex.id] = want;
              EXPR_VAL[ex.id] = want ? 1.0 : 0.0;
            }
            TARGET_P.ParamAngleX = P.ParamAngleX = exprId === "expr_lean_forward" ? 6 : 0;
            TARGET_P.ParamAngleY = P.ParamAngleY = exprId === "expr_gloom" ? -10 : 0;
            TARGET_P.ParamAngleZ = P.ParamAngleZ = exprId === "expr_happy" ? 5 : 0;
            TARGET_P.ParamEyeLOpen = P.ParamEyeLOpen = 1.0;
            TARGET_P.ParamEyeROpen = P.ParamEyeROpen = 1.0;
            TARGET_P.ParamMouthOpenY = P.ParamMouthOpenY = (exprId === "expr_wide_eyed" ? 0.32 : 0.0);
            TARGET_P.ParamMouthForm = P.ParamMouthForm = (exprId === "expr_sad" || exprId === "expr_gloom") ? -0.65 : 0.45;
            for (let i = 0; i < 6; i++) stepPhysics(1/60, 2.0 + i * 0.016);
            deformAllParts(2.1);
            renderFrame(2.1);
            return glCanvas.toDataURL("image/png");
          };
        }""")

        # Full-body transparent cover portrait
        hero_uri = tpage.evaluate("() => window.__renderExprThumb(null, true)")
        hero_p = assets_dir / "hero_full.png"
        hero_p.write_bytes(base64.b64decode(hero_uri.split(",", 1)[1]))
        uris["hero_full"] = _img_file_to_data_uri(hero_p, max_w=640, quality=92)

        # 12 Expression macro thumbnails (auto-select 12th toggleable accessory from RIG!)
        avail_ids = [e["id"] for e in rig_meta.get("expressions", [])]
        slot12 = next(
            (eid for eid in ("expr_headband", "expr_horns", "expr_halo", "expr_hairpin") if eid in avail_ids),
            avail_ids[11] if len(avail_ids) >= 12 else "expr_headband",
        )
        rig_meta["slot12"] = slot12
        expr_ids = [
            "expr_happy", "expr_sad", "expr_wide_eyed", "expr_half_eyes",
            "expr_blush", "expr_gloom", "expr_dark_eyes", "expr_no_highlight",
            "expr_blank_eyes", "expr_lean_forward", "expr_chibi", slot12,
        ]
        for eid in expr_ids:
            euri = tpage.evaluate("(id) => window.__renderExprThumb(id, false)", eid)
            ep = assets_dir / f"thumb_{eid}.png"
            ep.write_bytes(base64.b64decode(euri.split(",", 1)[1]))
            uris[eid] = _img_file_to_data_uri(ep, max_w=320, quality=90)

        tpage.close()
        browser.close()

    print(f"[guide] Captured {len(uris)} fresh screenshots & expression thumbnails -> {assets_dir}")
    return uris, rig_meta


def build_guide_html(model_name: str, uris: dict[str, str], rig_meta: dict | None = None) -> str:
    rm = rig_meta or {}
    part_count = int(rm.get("part_count", 29))
    canvas_w = int(rm.get("canvas_w", 3072))
    canvas_h = int(rm.get("canvas_h", 4992))
    slot12 = rm.get("slot12", "expr_headband")
    slot12_labels = {
        "expr_headband": ("Headband (On/Off)",     "カチューシャ", "女仆发箍", "머리띠"),
        "expr_horns":    ("Dragon Horns (On/Off)", "ドラゴン角",   "龙角开关", "드래곤 뿔"),
        "expr_halo":     ("Halo (On/Off)",         "ヘイロー",     "头顶光环", "헤일로"),
        "expr_hairpin":  ("Hairpin (On/Off)",      "髪飾り",       "发饰开关", "머리핀"),
    }
    s12_en, s12_ja, s12_zh, s12_ko = slot12_labels.get(slot12, ("Accessory (On/Off)", "アクセサリー", "饰品开关", "액세서리"))

    expr_meta = [
        ("expr_happy",       "Ctrl+1", "Happy (^ ^)",   "笑顔 (^ ^)",       "开心 (^ ^)",     "행복 (^ ^)"),
        ("expr_sad",         "Ctrl+2", "Sad",           "悲しみ",           "难过",           "슬픔"),
        ("expr_wide_eyed",   "Ctrl+3", "Wide-Eyed",     "びっくり",         "瞪大眼",         "놀람"),
        ("expr_half_eyes",   "Ctrl+4", "Half-Closed",   "ジト目",           "半睁眼",         "반눈"),
        ("expr_blush",       "Ctrl+5", "Blush",         "照れ",             "脸红",           "홍조"),
        ("expr_gloom",       "Ctrl+6", "Gloom",         "ガーン",           "脸黑",           "암울"),
        ("expr_dark_eyes",   "Ctrl+7", "Dark Eyes",     "闇堕ち目",         "黑眼",           "다크아이"),
        ("expr_no_highlight","Ctrl+8", "No Highlights", "ハイライトOFF",    "高光消失",       "하이라이트OFF"),
        ("expr_blank_eyes",  "Ctrl+9", "Blank Eyes",    "白目",             "白眼",           "흰자"),
        ("expr_lean_forward","Ctrl+0", "Lean Forward",  "前傾",             "前倾",           "앞으로 기울기"),
        ("expr_chibi",       "Ctrl+-", "Mini / Chibi",  "ミニ化",           "变小",           "미니 / 치비"),
        (slot12,             "Ctrl+=", s12_en,          s12_ja,             s12_zh,           s12_ko),
    ]

    expr_cards_html = []
    for eid, hk, en, ja, zh, ko in expr_meta:
        src = uris.get(eid, "")
        expr_cards_html.append(f"""
        <div class="expr-card">
          <div class="expr-img-wrap">
            <span class="hk-badge">{hk}</span>
            <img src="{src}" alt="{en}" />
          </div>
          <div class="expr-names">
            <div class="en-main">{en}</div>
            <div class="cjk-sub">{ja} · {zh} · {ko}</div>
          </div>
        </div>""")
    expr_grid = "\n".join(expr_cards_html)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<title>{model_name} — 4-Language Illustrated User Guide (EN / 日本語 / 中文 / 한국어)</title>
<style>
  @page {{
    size: A4 portrait;
    margin: 0;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    font-family: "Segoe UI", "Yu Gothic", "Microsoft YaHei", "Malgun Gothic", sans-serif;
    color: #131c42;
    background: #eef5ff;
    -webkit-print-color-adjust: exact !important;
    print-color-adjust: exact !important;
  }}
  .page {{
    width: 210mm;
    height: 297mm;
    position: relative;
    overflow: hidden;
    background: #f9fcff;
    page-break-after: always;
    display: flex;
    flex-direction: column;
    padding: 13mm 14mm 12mm 14mm;
  }}
  .page:last-child {{ page-break-after: auto; }}
  .halftone-bg {{
    position: absolute;
    inset: 0;
    background-image: radial-gradient(rgba(43, 98, 246, 0.11) 1.6px, transparent 1.6px);
    background-size: 13px 13px;
    pointer-events: none;
    z-index: 0;
  }}
  .page > *:not(.halftone-bg) {{ position: relative; z-index: 1; }}

  /* Top Running Header */
  .page-header {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding-bottom: 7px;
    margin-bottom: 10px;
    border-bottom: 2.5px solid #131c42;
  }}
  .step-tag {{
    display: inline-block;
    background: #2b62f6;
    color: #ffffff;
    font-weight: 800;
    font-size: 10px;
    letter-spacing: 0.06em;
    padding: 3px 10px;
    border-radius: 6px;
    border: 2px solid #131c42;
    box-shadow: 2.5px 2.5px 0 #131c42;
    margin-right: 8px;
    vertical-align: middle;
  }}
  .page-title {{
    font-size: 16px;
    font-weight: 900;
    color: #131c42;
    vertical-align: middle;
  }}
  .page-sub {{
    font-size: 9.5px;
    color: #36508f;
    font-weight: 700;
    margin-top: 2px;
  }}
  .page-num {{
    font-size: 10px;
    font-weight: 800;
    color: #131c42;
    background: #ffd452;
    padding: 3px 9px;
    border-radius: 99px;
    border: 2px solid #131c42;
  }}

  /* Cover Page */
  .cover-banner {{
    background: linear-gradient(135deg, #16255e 0%, #2b62f6 58%, #38deff 100%);
    border: 3px solid #131c42;
    border-radius: 16px;
    box-shadow: 7px 7px 0 #131c42;
    padding: 16px 20px;
    color: #ffffff;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
    min-height: 112mm;
    position: relative;
    overflow: hidden;
  }}
  .cover-left {{ flex: 1.15; z-index: 2; }}
  .cover-pill {{
    display: inline-block;
    background: #ffd452;
    color: #131c42;
    font-size: 10px;
    font-weight: 900;
    padding: 4px 11px;
    border-radius: 99px;
    border: 2px solid #131c42;
    box-shadow: 3px 3px 0 #131c42;
    margin-bottom: 10px;
  }}
  .cover-h1 {{
    font-size: 32px;
    line-height: 1.05;
    font-weight: 900;
    letter-spacing: -0.02em;
    text-shadow: 3px 3px 0 #131c42;
    margin-bottom: 8px;
  }}
  .cover-langs {{
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin: 10px 0 12px 0;
  }}
  .lang-chip {{
    font-size: 10px;
    font-weight: 800;
    padding: 3px 9px;
    border-radius: 7px;
    border: 2px solid #131c42;
    background: #ffffff;
    color: #131c42;
    box-shadow: 2px 2px 0 #131c42;
  }}
  .cover-desc {{
    font-size: 10.5px;
    line-height: 1.5;
    color: #eef7ff;
    background: rgba(12, 20, 52, 0.45);
    border: 1.5px solid rgba(255,255,255,0.28);
    border-radius: 10px;
    padding: 8px 11px;
  }}
  .cover-hero {{
    flex: 0.85;
    display: flex;
    justify-content: center;
    align-items: center;
    z-index: 2;
  }}
  .cover-hero img {{
    height: 104mm;
    width: auto;
    filter: drop-shadow(6px 6px 0 rgba(19, 28, 66, 0.55));
  }}

  /* Cards & Grids */
  .section-box {{
    background: #ffffff;
    border: 2.5px solid #131c42;
    border-radius: 12px;
    box-shadow: 4px 4px 0 #131c42;
    padding: 10px 12px;
    margin-top: 10px;
  }}
  .section-title {{
    font-size: 11.5px;
    font-weight: 900;
    color: #1d3a8a;
    margin-bottom: 7px;
    display: flex;
    align-items: center;
    gap: 6px;
  }}
  .sec-mark {{
    display: inline-block;
    width: 7px;
    height: 7px;
    background: #2b62f6;
    border: 1.5px solid #131c42;
    transform: rotate(45deg);
    flex-shrink: 0;
  }}
  .tos-ok {{
    display: inline-block;
    font-size: 7.5px;
    font-weight: 900;
    background: #d1fae5;
    color: #065f46;
    border: 1.5px solid #065f46;
    border-radius: 4px;
    padding: 0 4px;
    margin-right: 3px;
  }}
  .tos-ng {{
    display: inline-block;
    font-size: 7.5px;
    font-weight: 900;
    background: #ffe4e6;
    color: #9f1239;
    border: 1.5px solid #9f1239;
    border-radius: 4px;
    padding: 0 4px;
    margin-right: 3px;
  }}
  .grid-2 {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 9px;
  }}
  .lang-card {{
    background: #f5f9ff;
    border: 2px solid #131c42;
    border-radius: 10px;
    padding: 8px 10px;
    font-size: 9.2px;
    line-height: 1.48;
  }}
  .lang-badge {{
    display: inline-block;
    font-size: 8.8px;
    font-weight: 900;
    padding: 1.5px 7px;
    border-radius: 5px;
    border: 1.5px solid #131c42;
    margin-bottom: 4px;
  }}
  .lb-en {{ background: #38deff; color: #131c42; }}
  .lb-ja {{ background: #2b62f6; color: #ffffff; }}
  .lb-zh {{ background: #ffd452; color: #131c42; }}
  .lb-ko {{ background: #1d2b6b; color: #38deff; }}

  .lang-card ol, .lang-card ul {{ padding-left: 14px; }}
  .lang-card li {{ margin-bottom: 2.5px; }}
  .kbd {{
    display: inline-block;
    font-family: Consolas, monospace;
    font-size: 8.5px;
    font-weight: 800;
    background: #131c42;
    color: #ffd452;
    padding: 0.5px 5px;
    border-radius: 4px;
  }}

  /* Annotated Screenshot Frames */
  .shot-frame {{
    border: 2.5px solid #131c42;
    border-radius: 11px;
    overflow: hidden;
    background: #0e1633;
    box-shadow: 4px 4px 0 #131c42;
  }}
  .shot-img-wrap {{
    position: relative;
    overflow: hidden;
    background: #0e1633;
  }}
  .shot-img-wrap img {{
    width: 100%;
    height: auto;
    display: block;
  }}
  .pin {{
    position: absolute;
    width: 21px;
    height: 21px;
    border-radius: 50%;
    background: #ffd452;
    color: #131c42;
    border: 2px solid #131c42;
    font-size: 11px;
    font-weight: 900;
    display: flex;
    align-items: center;
    justify-content: center;
    box-shadow: 2px 2px 0 #131c42;
    transform: translate(-50%, -50%);
  }}
  .pin-cyan {{ background: #38deff; }}
  .shot-caption {{
    background: #131c42;
    color: #f0f6ff;
    font-size: 8.6px;
    font-weight: 700;
    padding: 4px 8px;
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }}
  .shot-caption b {{ color: #ffd452; }}

  /* File Table */
  table.files {{
    width: 100%;
    border-collapse: collapse;
    font-size: 9.2px;
  }}
  table.files th, table.files td {{
    border: 1.5px solid #131c42;
    padding: 5px 7px;
    text-align: left;
    vertical-align: top;
  }}
  table.files th {{
    background: #1d2b6b;
    color: #ffffff;
    font-weight: 800;
  }}
  table.files tr:nth-child(even) td {{ background: #f2f7ff; }}
  .notice-bar {{
    background: #fff6d6;
    border: 2px solid #131c42;
    border-radius: 9px;
    padding: 7px 10px;
    font-size: 8.9px;
    line-height: 1.42;
    margin-top: 8px;
  }}

  /* 12-Expression Grid */
  .expr-grid {{
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 8px;
    margin-top: 6px;
  }}
  .expr-card {{
    background: #ffffff;
    border: 2px solid #131c42;
    border-radius: 10px;
    box-shadow: 3px 3px 0 #131c42;
    overflow: hidden;
  }}
  .expr-img-wrap {{
    position: relative;
    background: linear-gradient(180deg, #dff1ff 0%, #f4f9ff 100%);
    height: 45mm;
    display: flex;
    align-items: center;
    justify-content: center;
    overflow: hidden;
  }}
  .expr-img-wrap img {{
    height: 100%;
    width: auto;
    object-fit: contain;
  }}
  .hk-badge {{
    position: absolute;
    top: 5px;
    left: 5px;
    background: #131c42;
    color: #ffd452;
    font-family: Consolas, monospace;
    font-size: 8.5px;
    font-weight: 900;
    padding: 2px 6px;
    border-radius: 5px;
    border: 1.5px solid #38deff;
  }}
  .expr-names {{
    padding: 5px 6px;
    border-top: 2px solid #131c42;
    background: #ffffff;
    text-align: center;
  }}
  .en-main {{ font-size: 9.5px; font-weight: 900; color: #131c42; }}
  .cjk-sub {{ font-size: 7.3px; color: #36508f; font-weight: 700; margin-top: 1px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}

  .footer-bar {{
    margin-top: auto;
    padding-top: 6px;
    border-top: 1.5px solid #bfd4f7;
    display: flex;
    justify-content: space-between;
    font-size: 8.2px;
    color: #4b659e;
    font-weight: 700;
  }}
</style>
</head>
<body>

<!-- ====================================================================== -->
<!-- PAGE 1: COVER + PACKAGE CONTENTS + QUICK INDEX                         -->
<!-- ====================================================================== -->
<section class="page">
  <div class="halftone-bg"></div>

  <div class="cover-banner">
    <div class="cover-left">
      <div class="cover-pill">4K LIVE2D STUDIO + LAYERED .PSD MANUAL</div>
      <div class="cover-h1">{model_name}<br/>USER GUIDE</div>
      <div class="cover-langs">
        <span class="lang-chip">EN · English</span>
        <span class="lang-chip">日本語</span>
        <span class="lang-chip">中文</span>
        <span class="lang-chip">한국어</span>
      </div>
      <div class="cover-desc">
        <b>EN:</b> Includes zero-Admin <b>Windows Desktop App (<code>.exe</code>)</b> — <b>1-Drag True-Alpha OBS Streaming</b> (0px bar, no Chroma Key, direct webcam &amp; VTube Studio FaceID link, global game hotkeys!) + macOS/web 4K <code>.html</code> &amp; {part_count}-layer <code>.psd</code>!<br/>
        <b>日本語:</b> 管理者権限不要の <b>Windows専用アプリ（<code>.exe</code>）同梱！</b>OBSへ<b>1ドラッグ</b>するだけで完全透過・枠無し・カメラ＆VTube Studio連携・ゲーム中グローバルホットキー対応！Mac用<code>.html</code>＆4K <code>.psd</code>収録。<br/>
        <b>中文:</b> 内置免管理员 <b>Windows 独立客户端（<code>.exe</code>）</b>——<b>1 步拖拽进 OBS</b> 真透明免绿幕、0 边框、直连摄像头与 VTube Studio 面捕、游戏内全局快捷键切表情！另附跨平台 4K <code>.html</code> 与 {part_count} 层 <code>.psd</code>。<br/>
        <b>한국어:</b> 관리자 권한 불필요 <b>Windows 전용 앱(<code>.exe</code>) 포함!</b> OBS로 <b>1드래그</b>만 하면 완전 투명·상단바 0px·웹캠 및 VTube Studio 연동·게임 중 전역 단축키 지원! Mac용 <code>.html</code> 및 4K <code>.psd</code> 동봉.
      </div>
    </div>
    <div class="cover-hero">
      <img src="{uris['hero_full']}" alt="{model_name}" />
    </div>
  </div>

  <div class="section-box">
    <div class="section-title"><span class="sec-mark"></span>PACKAGE CONTENTS / 同梱ファイル / 包含文件 / 포함 파일</div>
    <table class="files">
      <thead>
        <tr>
          <th style="width: 31%;">File Name</th>
          <th>EN / 日本語 / 中文 / 한국어</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td><b>{model_name}.exe</b><br/><span style="font-size:8px; color:#2b62f6; font-weight:800;">Windows 10/11 Recommended<br/>Zero Admin Rights Needed</span></td>
          <td>
            <b>EN:</b> Single-file Desktop App (<b>zero Admin rights</b>, 1-Drag true-alpha OBS <code>http://127.0.0.1:49210/obs</code>, optional 0px transparent popup, auto webcam &amp; VTS FaceID, global hotkeys <code>Ctrl+1–=</code>).<br/>
            <b>JA:</b> Windows単体アプリ（<b>管理者権限不要</b>・1ドラッグ完全透過OBS・0px透過ポップアップ・カメラ＆VTS連携・グローバルキー<code>Ctrl+1–=</code>）。<br/>
            <b>ZH:</b> Windows 独立客户端（<b>免管理员</b>・1步拖拽真透明 OBS・0边框透明弹窗・摄像头与 VTS 面捕・全局快捷键 <code>Ctrl+1–=</code>）。<br/>
            <b>KO:</b> Windows 단독 앱 (<b>관리자 권한 불필요</b>·1드래그 완전투명 OBS·0px 투명 팝업·웹캠/VTS 연동·전역 단축키 <code>Ctrl+1–=</code>).
          </td>
        </tr>
        <tr>
          <td><b>{model_name}_Studio.html</b></td>
          <td>
            <b>EN:</b> 100% offline 4K Web Studio (macOS / Linux / any browser fallback &amp; 4K Paint Editor).<br/>
            <b>JA:</b> 完全オフライン4Kウェブ版（Mac / Linux / 全ブラウザ＆4Kペイント対応）。 · <b>ZH:</b> 离线 4K 网页版（支持 Mac / Linux / 任意浏览器与 4K 涂装）。 · <b>KO:</b> 100% 오프라인 4K 웹 스튜디오 (Mac / Linux / 브라우저 및 4K 페인트 지원).
          </td>
        </tr>
        <tr>
          <td><b>{model_name}_live2d_layers.psd</b></td>
          <td>
            <b>EN:</b> 4K ({canvas_w}×{canvas_h}) {part_count}-layer RGBA PSD — cleanly separated for Procreate, Clip Studio Paint, Photoshop, or commissioning a rigger.<br/>
            <b>JA:</b> 4K {part_count}パーツ分け済みRGBA PSD（Procreate / クリスタ / Photoshop / モデリング依頼対応）。<br/>
            <b>ZH:</b> 4K {part_count}层分离透明 PSD（兼容 Procreate / CSP / Photoshop，也可直接交付模型师绑定）。<br/>
            <b>KO:</b> 4K {part_count}파츠 분리 RGBA PSD (Procreate / 클립스튜디오 / 포토샵 및 리깅 의뢰 호환).
          </td>
        </tr>
        <tr>
          <td><b>{model_name}_User_Guide_EN_JA_ZH_KO.pdf</b></td>
          <td>
            <b>EN / JA / ZH / KO:</b> This illustrated 4-language setup &amp; streaming manual + 12-expression visual sheet + Terms of Use.
          </td>
        </tr>
        <tr>
          <td><b>README_EN_JA_ZH_KO.txt</b></td>
          <td>
            <b>EN / JA / ZH / KO:</b> Plain-text quick reference &amp; OBS parameter cheat sheet.
          </td>
        </tr>
      </tbody>
    </table>

    <div class="notice-bar">
      <b>IMPORTANT / ご注意 / 诚实说明 / 중요 안내 (NO .MOC3):</b>
      This package includes the <b>Windows Desktop App (<code>.exe</code>)</b> + <b>Standalone 4K Studio (<code>.html</code>)</b> + <b>4K {part_count}-layer <code>.psd</code></b>. A compiled Live2D Cubism <b><code>.moc3</code> is NOT included</b> (no Cubism needed to stream in OBS!).<br/>
      本パックはWindowsアプリ（<code>.exe</code>）＋単体4Kスタジオ（<code>.html</code>）＋{part_count}層<code>.psd</code>収録（<b><code>.moc3</code>無し</b>）。 / 本包包含 Windows 客户端（<code>.exe</code>）+ 4K 网页版（<code>.html</code>）+ {part_count} 层 <code>.psd</code>（<b>不含 <code>.moc3</code></b>）。 / 본 패키지는 Windows 앱(<code>.exe</code>) + 4K <code>.html</code> + {part_count}파츠 <code>.psd</code> 구성입니다 (<b><code>.moc3</code> 미포함</b>).
    </div>
  </div>

  <div class="section-box" style="margin-top:8px;">
    <div class="section-title"><span class="sec-mark"></span>GUIDE MAP / 目次 / 目录 / 목차</div>
    <div class="grid-2" style="font-size:9px; line-height:1.45;">
      <div><b>Page 2:</b> Windows <code>.exe</code> Quick Start (1-Drag OBS &amp; 0px Transparent Popup · Zero Admin)<br/><b>Page 3:</b> Webcam Tracking, VTube Studio (iPhone FaceID) &amp; Mouth Tuning</div>
      <div><b>Page 4:</b> All 12 Expressions &amp; Global In-Game Hotkeys (<code>Ctrl+1–=</code>)<br/><b>Page 5–6:</b> Built-in 4K Paint Editor, 4K PSD, Troubleshooting FAQ &amp; License</div>
    </div>
  </div>

  <div class="footer-bar">
    <span>{model_name} · 4K Live2D VTuber Package</span>
    <span>Page 1 / 6</span>
  </div>
</section>

<!-- ====================================================================== -->
<!-- PAGE 2: STEP 1 & 2 — LAUNCH .EXE & 1-DRAG STREAM WITH OBS              -->
<!-- ====================================================================== -->
<section class="page">
  <div class="halftone-bg"></div>
  <div class="page-header">
    <div>
      <span class="step-tag">STEP 1 &amp; 2</span>
      <span class="page-title">60-Second OBS Streaming Guide (1-Drag True Alpha!)</span>
      <div class="page-sub">60秒OBS透過配信ステップガイド · 60秒零门槛 OBS 拖拽推流教程 · 60초 OBS 1드래그 투명 방송 가이드</div>
    </div>
    <span class="page-num">Page 2 / 6</span>
  </div>

  <div class="grid-2">
    <div class="shot-frame">
      <div class="shot-img-wrap" style="background:#0c101c;">
        <img src="{uris['desktop_obs_deck']}" alt="Desktop App 2-Path OBS & Popup Remote Deck" />
        <span class="pin" style="left:92.5%; top:13.5%;">1</span>
        <span class="pin pin-cyan" style="left:92.5%; top:46%;">2</span>
        <span class="pin" style="left:92.5%; top:63.5%;">3</span>
        <span class="pin pin-cyan" style="left:60%; top:69.2%;">4</span>
      </div>
      <div class="shot-caption">
        <span><b>①</b> Path 1: 1-Drag OBS &amp; Copy Link</span>
        <span><b>②</b> Path 2: 0px Popup &amp; Layer</span>
        <span><b>③</b> Cam / VTS Link &amp; Popup BG</span>
        <span><b>④</b> 12 Live Expressions (Ctrl+1–=)</span>
      </div>
    </div>
    <div class="shot-frame" style="background:#0f172a; display:flex; flex-direction:column; justify-content:space-between;">
      <div style="padding:7px 9px; color:#f1f5f9; font-size:8.05px; line-height:1.36; flex:1; display:flex; flex-direction:column; justify-content:center; gap:4.5px;">
        <div style="font-weight:900; color:#38deff; font-size:9.2px; letter-spacing:0.2px;">WINDOWS .EXE QUICK START (NO ADMIN · NO CHROMA KEY)</div>
        <div style="background:#1e293b; border:1.5px solid #fbbf24; border-radius:6px; padding:4.5px 6.5px;">
          <b style="color:#fde68a;">LAUNCH · Extract &amp; Open (Standard User — Zero Admin):</b><br/>
          Unzip to <b>Downloads</b> or <b>Desktop</b> → double-click <b>{model_name}.exe</b> → click <b>Go Live (OBS)</b>. <i>(1st time SmartScreen: <b>More info → Run anyway</b>.)</i>
        </div>
        <div style="background:#0c2d23; border:1.5px solid #10b981; border-radius:6px; padding:4.5px 6.5px;">
          <b style="color:#6ee7b7;">PATH A · OBS Studio (Recommended · True Alpha, Zero Chroma Key):</b><br/>
          <b>Drag the green button ① onto OBS</b> → auto-creates <code>1280×720</code> True-Alpha Browser Source (0px bar, works while minimized/gaming; close popup after connecting to save GPU). <i>Admin OBS?</i> Click <b>Copy OBS Link</b> → OBS <b>Sources (+) → Browser → OK</b> → paste <code>http://127.0.0.1:49210/obs</code> (<code>1280×720</code>).
        </div>
        <div style="background:#172554; border:1.5px solid #38bdf8; border-radius:6px; padding:4.5px 6.5px;">
          <b style="color:#7dd3fc;">PATH B · 0px Transparent Desktop Popup (Optional · Buddy / Discord):</b><br/>
          Toggle via <b>Open 0px Popup ②</b> — stays <b>under</b> active apps by default (never blocks games/OBS). <b>Mouse wheel</b> = zero-crop resize (<code>Ctrl+Wheel</code> = close-up). Right-click for <b>Stay Under / Bottom / On Top</b>, <b>Click-Through</b>, or <b>Green Screen</b>. <i>(Note: OBS Window Capture turns transparent popups black — use Path A, or switch Popup BG to <b>Green</b>.)</i>
        </div>
        <div style="background:#2e1065; border:1.5px solid #a78bfa; border-radius:6px; padding:4.5px 6.5px;">
          <b style="color:#ddd6fe;">VTS FACEID &amp; GLOBAL IN-GAME HOTKEYS:</b><br/>
          Click <b>VTS Link ③</b> (VTS API Port <code>8001</code> → <b>Allow</b> once) for iPhone FaceID. Press <b>Ctrl+1–=</b> ④ to switch all 12 expressions even inside fullscreen games.
        </div>
      </div>
      <div class="shot-caption">
        <span><b>KEY:</b> True Alpha 1-Drag OBS · Optional 0px Stay-Under Popup · 0% GPU Auto-Pause</span>
      </div>
    </div>
  </div>

  <div class="section-box" style="margin-top:8px; padding:8px 10px;">
    <div class="section-title" style="margin-bottom:5px;"><span class="sec-mark"></span>STEP-BY-STEP IN YOUR LANGUAGE / 4言語クイック手順 / 四语步骤 / 4개국어 요약</div>
    <div class="grid-2" style="gap:7px;">
      <div class="lang-card" style="font-size:8.35px; line-height:1.38; padding:6px 8px;">
        <span class="lang-badge lb-en">ENGLISH</span>
        <ol>
          <li><b>Path A · OBS (Recommended · Zero Admin):</b> Unzip → open <b>{model_name}.exe</b> <i>(1st SmartScreen: More info → Run anyway)</i> → click <b>Go Live (OBS)</b> → <b>drag green button ① onto OBS</b> for True Alpha! <i>(Admin OBS: <b>Copy OBS Link</b> → <b>Sources + → Browser → 1280×720</b>; close popup to save GPU.)</i></li>
          <li><b>Path B · 0px Transparent Popup ②:</b> Stays <b>under</b> apps by default; <b>scroll wheel</b> = zero-crop resize (<code>Ctrl+Scroll</code> close-up); right-click for Layer / Click-Through / Green. <i>(OBS Window Capture turns transparent popups black — use Path A or switch Popup BG to <b>Green</b>.)</i></li>
          <li><b>VTS / macOS Browser:</b> VTS API (<code>8001</code>) → <b>VTS Link ③</b> → <b>Allow</b> once. Browser (<code>.html</code>): <b>Go Live (OBS)</b> → OBS Window Capture → <b>Right-click Window Capture in Sources → Filters (NOT Properties!) → Effect Filters (+) → Chroma Key</b>.</li>
        </ol>
      </div>
      <div class="lang-card" style="font-size:8.35px; line-height:1.38; padding:6px 8px;">
        <span class="lang-badge lb-ja">日本語</span>
        <ol>
          <li><b>方法 A · OBS推奨（管理者不要）:</b> 解凍→<b>{model_name}.exe</b><i>（初回SmartScreen: 詳細情報→実行）</i>→<b>OBS即配信</b>→<b>緑ボタン ① をOBSへドラッグ</b>で完全透過！<i>（管理者OBSは<b>OBSリンクをコピー</b>→ソース＋→ブラウザ→<code>1280×720</code>。接続後はポップアップを閉じて省電力！）</i></li>
          <li><b>方法 B · 0px透過ポップアップ ②:</b> 標準で「<b>背面に回る</b>」ためゲームを邪魔しません！<b>ホイール</b>＝見切れ無しリサイズ（<code>Ctrl+ホイール</code>＝アップ）、右クリックで重ね順/クリック透過/緑幕切替。<i>（※OBSウィンドウキャプチャは透過窓が黒くなるため方法Aか緑幕を使用）</i></li>
          <li><b>VTS / Macブラウザ版:</b> VTS API(<code>8001</code>)ON→<b>VTS連携 ③</b>→許可。<code>.html</code>版は<b>OBS即配信</b>→OBSウィンドウキャプチャ→<b>ソース一覧で右クリック→フィルタ（プロパティ外！）→エフェクトフィルタ(＋)→クロマキー</b>。</li>
        </ol>
      </div>
      <div class="lang-card" style="font-size:8.35px; line-height:1.38; padding:6px 8px;">
        <span class="lang-badge lb-zh">中文</span>
        <ol>
          <li><b>方式 A · OBS 推流（推荐・免管理员）:</b> 解压→打开 <b>{model_name}.exe</b><i>（首次 SmartScreen：更多信息→仍要运行）</i>→点 <b>一键推流OBS</b>→<b>按住绿按钮 ① 拖进 OBS</b> 即真透明！<i>（管理员 OBS：<b>复制 OBS 链接</b>→来源+→浏览器→<code>1280×720</code>；连上后可关弹窗省显卡。）</i></li>
          <li><b>方式 B · 0 边框透明弹窗 ②:</b> 默认「<b>不遮挡窗口</b>」不挡游戏；<b>滚轮</b>＝无裁切缩放（<code>Ctrl+滚轮</code>特写）；右键切层级/鼠标穿透/绿幕。<i>（注意：OBS 窗口采集会把透明弹窗压黑，请用方式 A 或切绿幕！）</i></li>
          <li><b>VTS / Mac 网页版:</b> VTS 开 API(<code>8001</code>)→点 <b>VTS联动 ③</b>→允许。网页版(<code>.html</code>)：点 <b>一键推流OBS</b>→OBS 窗口采集→<b>来源列表右键窗口采集→滤镜（不在属性里！）→效果滤镜(+)→色度键</b>。</li>
        </ol>
      </div>
      <div class="lang-card" style="font-size:8.35px; line-height:1.38; padding:6px 8px;">
        <span class="lang-badge lb-ko">한국어</span>
        <ol>
          <li><b>방법 A · OBS 권장（관리자 불필요）:</b> 압축 해제→<b>{model_name}.exe</b><i>（첫 SmartScreen: 추가 정보→실행）</i>→<b>원클릭 OBS</b>→<b>초록 버튼 ① 을 OBS로 드래그</b>해 완전 투명! <i>（관리자 OBS: <b>OBS 링크 복사</b>→소스+→브라우저→<code>1280×720</code>, 연결 후 팝업 닫아 GPU 절약.）</i></li>
          <li><b>방법 B · 0px 투명 팝업 ②:</b> 기본값「<b>뒤로 유지</b>」로 게임 방해 없음! <b>마우스 휠</b>＝잘림 없는 크기 조절(<code>Ctrl+휠</code> 클로즈업), 우클릭으로 창 순서/클릭 통과/그린 전환. <i>（OBS 윈도우 캡처는 투명 팝업이 검게 나오므로 방법 A 또는 그린 사용!）</i></li>
          <li><b>VTS / Mac 브라우저:</b> VTS API(<code>8001</code>) 켜기→<b>VTS 연동 ③</b>→허용. <code>.html</code>은 <b>원클릭 OBS</b>→OBS 윈도우 캡처→<b>소스에서 우클릭→필터(속성 아님!)→효과 필터(+)→크로마키</b>.</li>
        </ol>
      </div>
    </div>
  </div>

  <div class="footer-bar">
    <span>Zero-Lag Note: Once OBS connects, the app auto-pauses its preview (0% GPU) and becomes your live Expression Remote Deck!</span>
    <span>Page 2 / 6</span>
  </div>
</section>

<!-- ====================================================================== -->
<!-- PAGE 3: STEP 3 — FACE TRACKING & VTUBE STUDIO DEFAULTS                 -->
<!-- ====================================================================== -->
<section class="page">
  <div class="halftone-bg"></div>
  <div class="page-header">
    <div>
      <span class="step-tag">STEP 3</span>
      <span class="page-title">Face Tracking, Mouth Modes &amp; VTS Settings</span>
      <div class="page-sub">顔トラッキング＆口パク詳細設定 · 面捕与口型校准设置 · 페이셜 트래킹 및 입 설정</div>
    </div>
    <span class="page-num">Page 3 / 6</span>
  </div>

  <div class="shot-frame">
    <div class="shot-img-wrap" style="max-height: 108mm;">
      <img src="{uris['track_setup']}" alt="Track Setup Drawer" style="max-height: 108mm; object-fit: cover; object-position: center 62%;" />
      <span class="pin" style="left:62%; top:27.5%;">1</span>
      <span class="pin pin-cyan" style="left:51%; top:39.5%;">2</span>
      <span class="pin" style="left:78.5%; top:46.5%;">3</span>
      <span class="pin pin-cyan" style="left:78.5%; top:54%;">4</span>
      <span class="pin" style="left:38.5%; top:88%;">5</span>
    </div>
    <div class="shot-caption">
      <span><b>①</b> Feel Presets (Snappy VTS / Balanced / Silky) + Recalibrate</span>
      <span><b>②</b> Live Telemetry Meters</span>
      <span><b>③</b> VTS Bridge (Port 8001)</span>
      <span><b>④</b> A·I·U·E·O vs VTS Classic Mouth</span>
      <span><b>⑤</b> Hotkey Modifier (Ctrl / Alt / Ctrl+Shift)</span>
    </div>
  </div>

  <div class="section-box">
    <div class="section-title"><span class="sec-mark"></span>PRE-TUNED TO VTUBE STUDIO COMMUNITY DEFAULTS (READY OUT OF THE BOX)</div>
    <div class="grid-2">
      <div class="lang-card" style="font-size:8.7px; line-height:1.42;">
        <span class="lang-badge lb-en">ENGLISH</span>
        <ul>
          <li><b>VTS Defaults &amp; Recalibrate ①:</b> Pre-tuned to VTS standards (<code>18%</code> head, <code>8%</code> mouth/eye, <code>75%</code> lean, <code>18%</code> blink, <code>Wind=0</code>). Look straight &amp; click <b>Recalibrate ①</b> anytime.</li>
          <li><b>VTube Studio / iPhone FaceID ③:</b> Enable VTS Plugin API (Port <code>8001</code>) in VTS → click <b>Connect VTS ③</b> (or <b>VTS Link</b>) → click <b>Allow</b> once in VTS!</li>
          <li><b>Mouth Modes ④:</b> Toggle <b>A·I·U·E·O</b> (anime vowels) vs <b>VTS Classic</b> (Open + Smile). Pair <b>Cam + Mic</b> for super crisp talking!</li>
          <li><b>Hotkeys ⑤ &amp; Language:</b> Switch <code>Ctrl / Alt / Ctrl+Shift</code> at ⑤, and switch <b>EN / 日本語 / 中文 / 한국어</b> in the header anytime.</li>
        </ul>
      </div>
      <div class="lang-card" style="font-size:8.7px; line-height:1.42;">
        <span class="lang-badge lb-ja">日本語</span>
        <ul>
          <li><b>VTS推奨設定＆補正 ①:</b> 頭<code>18%</code>・口目<code>8%</code>・体<code>75%</code>・瞬き<code>18%</code>・風<code>0</code>を標準適用済。正面を見て<b>キャリブレーション ①</b>で基準調整！</li>
          <li><b>VTube Studio / iPhone FaceID ③:</b> VTS設定でプラグインAPI（<code>8001</code>）をON → <b>VTS接続 ③</b> → VTS側で「許可」を押すだけ！</li>
          <li><b>口モード切替 ④:</b> 母音連動の<b>あいうえお</b>と<b>VTS標準</b>を1クリック切替。<b>カメラ＋マイク</b>併用でさらに滑らか！</li>
          <li><b>ホットキー ⑤＆4言語:</b> ⑤で<code>Ctrl / Alt / Ctrl+Shift</code>変更可。右上で <b>EN / 日本語 / 中文 / 한국어</b> を即時切替。</li>
        </ul>
      </div>
      <div class="lang-card" style="font-size:8.7px; line-height:1.42;">
        <span class="lang-badge lb-zh">中文</span>
        <ul>
          <li><b>VTS 社区默认手感＆校准 ①:</b> 预调头部<code>18%</code>、嘴眼<code>8%</code>、身体<code>75%</code>、闭眼<code>18%</code>、微风<code>0</code>。平视镜头点<b>重新校准 ①</b>即可归零！</li>
          <li><b>VTube Studio / iPhone 面捕 ③:</b> 在 VTS 开启插件 API（端口 <code>8001</code>）→ 点<b>连接 VTS ③</b> → 在 VTS 点一次「允许」直连！</li>
          <li><b>双口型模式 ④:</b> 随时切换 <b>A·I·U·E·O口型</b> 与 <b>VTS经典</b>，可叠加 <b>摄像头 + 麦克风</b> 获得极跟手口型！</li>
          <li><b>快捷键 ⑤＆四语切换:</b> 在 ⑤ 可切 <code>Ctrl / Alt / Ctrl+Shift</code>；右上角下拉菜单随时切 <b>EN / 日本語 / 中文 / 한국어</b>。</li>
        </ul>
      </div>
      <div class="lang-card" style="font-size:8.7px; line-height:1.42;">
        <span class="lang-badge lb-ko">한국어</span>
        <ul>
          <li><b>VTS 추천 기본값＆보정 ①:</b> 머리<code>18%</code>·입/눈<code>8%</code>·몸<code>75%</code>·깜빡임<code>18%</code>·바람<code>0</code> 기본 적용! 정면을 보고 <b>기준점 보정 ①</b> 클릭.</li>
          <li><b>VTube Studio / iPhone FaceID ③:</b> VTS에서 플러그인 API(<code>8001</code>) 켜기 → <b>VTS 연결 ③</b> → VTS에서「허용」한 번만 클릭!</li>
          <li><b>입 트래킹 모드 ④:</b> <b>A·I·U·E·O</b> 모음 모드와 <b>VTS 클래식</b> 1클릭 전환. <b>카메라 + 마이크</b> 동시 사용 시 더욱 선명!</li>
          <li><b>단축키 ⑤＆4개국어:</b> ⑤에서 <code>Ctrl / Alt / Ctrl+Shift</code> 변경, 우측 상단에서 <b>EN / 日本語 / 中文 / 한국어</b> 즉시 전환.</li>
        </ul>
      </div>
    </div>
  </div>

  <div class="footer-bar">
    <span>Tip: Enable Eye Contact Lock to keep looking gently at viewers even when turning toward a second monitor</span>
    <span>Page 3 / 6</span>
  </div>
</section>

<!-- ====================================================================== -->
<!-- PAGE 4: STEP 4 — ALL 12 EXPRESSIONS VISUAL HOTKEY CHEAT SHEET          -->
<!-- ====================================================================== -->
<section class="page">
  <div class="halftone-bg"></div>
  <div class="page-header">
    <div>
      <span class="step-tag">STEP 4</span>
      <span class="page-title">12 Expressions &amp; Global Hotkeys (Ctrl + 1–=)</span>
      <div class="page-sub">全12種表情＆グローバルホットキー一覧 · 12种内置表情全局快捷键速查 · 12가지 표정 및 전역 단축키 가이드</div>
    </div>
    <span class="page-num">Page 4 / 6</span>
  </div>

  <div class="expr-grid">
    {expr_grid}
  </div>

  <div class="notice-bar" style="margin-top: 10px;">
    <b>GLOBAL IN-GAME HOTKEYS &amp; SAFE TIP / ゲーム中グローバルキー＆誤爆防止 / 游戏内全局快捷键 / 게임 중 전역 단축키 팁:</b><br/>
    • <b>EN:</b> In <b>{model_name}.exe</b>, <span class="kbd">Ctrl+1</span>–<span class="kbd">Ctrl+=</span> are <b>true Windows Global Hotkeys</b> — trigger all 12 expressions even inside fullscreen games &amp; OBS! Bare <code>1–=</code> never misfires. In a multi-tab browser (<code>.html</code>), switch to <b><code>Alt+1–=</code></b> in <i>Track Setup</i>.<br/>
    • <b>日本語:</b> <b>{model_name}.exe</b>では <span class="kbd">Ctrl+1</span>〜<span class="kbd">Ctrl+=</span> が<b>グローバルホットキー</b>対応！フルスクリーンゲーム中やOBS操作中も全12表情を切替可能（数字単押し無効）。ブラウザ版はトラッキング設定で<b><code>Alt+1–=</code></b>に変更可！<br/>
    • <b>中文:</b> 在 <b>{model_name}.exe</b> 中，<span class="kbd">Ctrl+1</span>~<span class="kbd">Ctrl+=</span> 为<b>系统级全局快捷键</b>，全屏打游戏或切回 OBS 时也能随时触发全 12 种表情（单独按数字不误触）。网页版可在「面捕设置」改用 <b><code>Alt+1–=</code></b>！<br/>
    • <b>한국어:</b> <b>{model_name}.exe</b>에서는 <span class="kbd">Ctrl+1</span>~<span class="kbd">Ctrl+=</span>가 <b>전역 단축키</b>로 작동해 전체화면 게임 및 OBS 중에도 12가지 표정을 즉시 전환합니다 (숫자 단독 입력 차단). 웹 버전은 트래킹 설정에서 <b><code>Alt+1–=</code></b>로 변경 가능!
  </div>

  <div class="footer-bar">
    <span>Core moods (Happy / Sad / Wide-Eyed) switch automatically; FX &amp; accessory layers stack freely!</span>
    <span>Page 4 / 6</span>
  </div>
</section>

<!-- ====================================================================== -->
<!-- PAGE 5: STEP 5 — PAINT, RECOLOR & ZERO-SERVER SAVE + 4K PSD            -->
<!-- ====================================================================== -->
<section class="page">
  <div class="halftone-bg"></div>
  <div class="page-header">
    <div>
      <span class="step-tag">STEP 5</span>
      <span class="page-title">Customize, Paint &amp; Save (Zero Server!) + 4K PSD</span>
      <div class="page-sub">4K直接ペイント＆保存・PSD活用 · 部件涂装保存与 4K PSD 编辑 · 4K 파츠 페인트·저장 및 PSD</div>
    </div>
    <span class="page-num">Page 5 / 6</span>
  </div>

  <div class="shot-frame">
    <div class="shot-img-wrap" style="max-height: 108mm;">
      <img src="{uris['paint_ui']}" alt="Studio Inspect and Paint UI" />
      <span class="pin" style="left:8%; top:24%;">1</span>
      <span class="pin pin-cyan" style="left:55%; top:21%;">2</span>
      <span class="pin" style="left:62%; top:29%;">3</span>
      <span class="pin pin-cyan" style="left:20%; top:92.8%;">4</span>
      <span class="pin" style="left:82.5%; top:8.5%;">5</span>
    </div>
    <div class="shot-caption">
      <span><b>①</b> Live 4K Stage (Wheel zoom up to 1600% + Static mode)</span>
      <span><b>②</b> {part_count}-Part Visual Filmstrip</span>
      <span><b>③</b> Paint / Smudge / Halftone / Liquify / Alpha Lock / L↔R Mirror</span>
      <span><b>④</b> Color Grade &amp; Back-Hair Parallax</span>
      <span><b>⑤</b> Export → Save Updated .HTML / 4K .PSD</span>
    </div>
  </div>

  <div class="section-box">
    <div class="section-title"><span class="sec-mark"></span>HOW TO CUSTOMIZE COLORS, PAINT PARTS &amp; SAVE PERMANENTLY</div>
    <div class="grid-2">
      <div class="lang-card" style="font-size:8.7px; line-height:1.42;">
        <span class="lang-badge lb-en">ENGLISH</span>
        <ol>
          <li><b>Pick any part ②</b> (or <span class="kbd">Shift+Click</span> on the Live Stage ①) and paint using <b>Brush (B)</b>, <b>Smudge (S)</b>, <b>Halftone</b>, <b>Liquify (L)</b>, <b>Alpha Lock (A)</b>, or <b>L↔R Mirror (M)</b> ③.</li>
          <li><b>Adjust Brightness, Contrast, Saturation &amp; Back-Hair Parallax ④</b> live under the stage.</li>
          <li><b>Auto-Save &amp; Portable Export ⑤:</b> <code>{model_name}.exe</code> auto-saves painted edits &amp; live-syncs them to OBS/Popup! Click <b>Export → Save Updated .HTML ⑤</b> anytime to export a portable standalone copy.</li>
          <li><b>iPad / Rigging PSD:</b> Open <code>{model_name}_live2d_layers.psd</code> in Procreate, Clip Studio Paint, Photoshop, or send to a Live2D rigger.</li>
        </ol>
      </div>
      <div class="lang-card" style="font-size:8.7px; line-height:1.42;">
        <span class="lang-badge lb-ja">日本語</span>
        <ol>
          <li><b>パーツ選択 ②</b>（またはライブ画面 ① を <span class="kbd">Shift+クリック</span>）して、<b>ブラシ(B) / 指先(S) / ハーフトーン / ゆがみ(L) / 透明保護(A) / 左右対称(M)</b> ③ で直接お絵描き可能！</li>
          <li>左下の <b>色調補正＆後ろ髪視差 ④</b> で明るさ・彩度をリアルタイム調整。</li>
          <li><b>自動保存＆単体書き出し ⑤:</b> <code>.exe</code>では加筆内容を自動保存しOBS・ポップアップへ即時反映！<b>書き出し → 編集済み .HTML を保存 ⑤</b> で持ち運び用コピーも保存可能。</li>
          <li><b>4K PSD編集:</b> <code>.psd</code> は Procreate / クリスタ / Photoshop で編集でき、モデリング依頼にもそのまま使えます。</li>
        </ol>
      </div>
      <div class="lang-card" style="font-size:8.7px; line-height:1.42;">
        <span class="lang-badge lb-zh">中文</span>
        <ol>
          <li><b>选择任意部件 ②</b>（或在预览区 ① 按 <span class="kbd">Shift+点击</span>），用 <b>画笔(B) / 涂抹(S) / 网点 / 液化(L) / 锁定透明(A) / 左右镜像(M)</b> ③ 自由二次创作！</li>
          <li>左下角 <b>色温/对比/饱和度与后发视差 ④</b> 实时调色。</li>
          <li><b>自动保存与独立导出 ⑤:</b> <code>.exe</code> 客户端会自动保存涂装并实时同步到 OBS/弹窗！随时点击 <b>导出 → 保存修改后的 .HTML ⑤</b> 也可导出便携独立版。</li>
          <li><b>4K 分层 PSD:</b> 包内 {part_count} 层透明 PSD 可直接导入 iPad Procreate / CSP / PS 编辑，或交给模型师绑定。</li>
        </ol>
      </div>
      <div class="lang-card" style="font-size:8.7px; line-height:1.42;">
        <span class="lang-badge lb-ko">한국어</span>
        <ol>
          <li><b>파츠 선택 ②</b> (또는 모델 화면 ① <span class="kbd">Shift+클릭</span>) 후 <b>브러시(B) / 스머지(S) / 하프톤 / 픽셀 유동화(L) / 알파 잠금(A) / 좌우 대칭(M)</b> ③ 으로 자유롭게 리터칭!</li>
          <li>좌측 하단 <b>색감 보정 및 뒷머리 시차 ④</b> 로 실시간 톤 조절.</li>
          <li><b>자동 저장 및 복사본 내보내기 ⑤:</b> <code>.exe</code>는 페인트 편집을 자동 저장해 OBS/팝업에 즉시 반영합니다! <b>내보내기 → 수정된 .HTML 저장 ⑤</b> 로 휴대용 복사본도 저장 가능.</li>
          <li><b>4K PSD 활용:</b> {part_count}파츠 투명 PSD를 Procreate / 클립스튜디오 / 포토샵에서 편집하거나 리거에게 바로 전달할 수 있습니다.</li>
        </ol>
      </div>
    </div>
  </div>

  <div class="footer-bar">
    <span>Paint shortcuts: Scroll = Brush Size · Ctrl+Scroll = Zoom (up to 2400%) · Hold [\\] = Peek Before/After · Ctrl+Z = Undo</span>
    <span>Page 5 / 6</span>
  </div>
</section>

<!-- ====================================================================== -->
<!-- PAGE 6: TROUBLESHOOTING FAQ & TERMS OF USE (4 LANGUAGES)               -->
<!-- ====================================================================== -->
<section class="page">
  <div class="halftone-bg"></div>
  <div class="page-header">
    <div>
      <span class="step-tag">FAQ &amp; TOS</span>
      <span class="page-title">Troubleshooting &amp; Terms of Use</span>
      <div class="page-sub">よくある質問＆利用規約 · 常见问题与使用条款 · 자주 묻는 질문 및 이용약관</div>
    </div>
    <span class="page-num">Page 6 / 6</span>
  </div>

  <div class="section-box" style="margin-top: 2px; padding: 8px 10px;">
    <div class="section-title" style="margin-bottom: 5px;"><span class="sec-mark"></span>QUICK TROUBLESHOOTING / トラブル解決 / 常见问题 / 문제 해결</div>
    <div class="grid-2" style="gap: 7px;">
      <div class="lang-card" style="font-size:8.2px; line-height:1.36; padding:6px 8px;">
        <span class="lang-badge lb-en">ENGLISH</span>
        <ul>
          <li><b>Needs Admin rights?</b> <b>NO!</b> Runs strictly as a standard user (zero UAC). Unzip to <b>Downloads</b> or <b>Desktop</b> first.</li>
          <li><b>SmartScreen popup?</b> Normal for unsigned indie BOOTH apps — click <b>More info → Run anyway</b> once (or open <code>.html</code>).</li>
          <li><b>Drag into OBS didn't drop?</b> OBS is running as Admin → click <b>Copy OBS Link</b> → OBS <b>Sources (+) → Browser → Paste → 1280×720 → OK</b>.</li>
          <li><b>OBS Window Capture shows black background?</b> Windows flattens transparent popups to black — use <b>1-Drag OBS Browser Source</b> for true alpha, OR right-click popup → <b>Green Screen (#00FF00)</b> + OBS <b>Right-click Window Capture → Filters (NOT Properties!) → Effect Filters (+) → Chroma Key</b>.</li>
          <li><b>Zero-crop resize &amp; Click-Through?</b> Scroll <b>mouse wheel</b> on popup = zero-crop resize (<code>Ctrl+Wheel</code> close-up). Default <b>Stay Under</b> never blocks games; click <b>Disable Click-Through</b> anytime in the Remote Deck.</li>
          <li><b>VTube Studio / iPhone FaceID?</b> Enable VTS API (<code>8001</code>) → click <b>VTS Link</b> → click <b>Allow</b> once in VTS.</li>
        </ul>
      </div>
      <div class="lang-card" style="font-size:8.2px; line-height:1.36; padding:6px 8px;">
        <span class="lang-badge lb-ja">日本語</span>
        <ul>
          <li><b>管理者権限が必要？</b> <b>不要です！</b>通常ユーザー権限で動作します。ZIPを「ダウンロード」等へ解凍して起動してください。</li>
          <li><b>初回SmartScreen表示時は？</b> 個人制作BOOTHアプリの仕様です。「詳細情報」→「実行」で起動できます（ブラウザ版<code>.html</code>同梱済）。</li>
          <li><b>OBSへドラッグできない時は？</b> OBS管理者実行時は <b>OBSリンクをコピー</b> → ソース「＋」→ ブラウザ → 貼付（<code>1280×720</code>）→ OK。</li>
          <li><b>OBSウィンドウキャプチャで背景が黒くなる？</b> Windows仕様で透過窓が黒くなります。完全透過は<b>1ドラッグOBSブラウザソース</b>を使用するか、ポップアップを<b>緑幕(#00FF00)</b>へ切替 → OBS<b>右クリック → フィルタ（プロパティ外！）→ クロマキー</b>。</li>
          <li><b>見切れ無し拡大＆クリック透過解除？</b> ポップアップ上で<b>ホイール回転</b>＝見切れ無しリサイズ（<code>Ctrl+ホイール</code>＝アップ）。標準「<b>背面に回る</b>」でゲームを邪魔せず、リモコンの「<b>クリック透過を解除</b>」でいつでも解除可能。</li>
          <li><b>VTube Studio / iPhone FaceID併用は？</b> VTS API(<code>8001</code>)ON →「VTS連携」→ VTS側で「許可」を押すだけ。</li>
        </ul>
      </div>
      <div class="lang-card" style="font-size:8.2px; line-height:1.36; padding:6px 8px;">
        <span class="lang-badge lb-zh">中文</span>
        <ul>
          <li><b>需要管理员权限吗？</b> <b>完全不需要！</b>标准用户运行、绝不弹 UAC。请先解压到「下载」或「桌面」再打开。</li>
          <li><b>首次弹出 SmartScreen？</b> 独立创作者 BOOTH 软件无企业签名属正常提示，点「更多信息」→「仍要运行」即可。</li>
          <li><b>拖进 OBS 没反应？</b> OBS 以管理员运行时跨权拖拽会被拦截，点 <b>复制 OBS 链接</b> → OBS 来源+ → 浏览器 → 粘贴（<code>1280×720</code>）→ 确定。</li>
          <li><b>OBS 窗口采集变黑底？</b> Windows 窗口采集会把透明窗压成黑底！请用<b>1步拖拽 OBS 浏览器源</b>真透明，或右键弹窗切<b>绿幕(#00FF00)</b> → OBS <b>来源右键 → 滤镜（不在属性里！）→ 色度键</b>。</li>
          <li><b>无裁切缩放与解除鼠标穿透？</b> 弹窗上滚<b>鼠标滚轮</b>＝无裁切缩放（<code>Ctrl+滚轮</code>拉近特写）；默认「<b>不遮挡窗口</b>」不挡游戏；随时可在遥控面板点「<b>关闭鼠标穿透</b>」解锁。</li>
          <li><b>想用 VTube Studio / iPhone 面捕？</b> 在 VTS 开插件 API(<code>8001</code>) → 点「VTS联动」→ 在 VTS 点一次「允许」。</li>
        </ul>
      </div>
      <div class="lang-card" style="font-size:8.2px; line-height:1.36; padding:6px 8px;">
        <span class="lang-badge lb-ko">한국어</span>
        <ul>
          <li><b>관리자 권한이 필요한가요?</b> <b>아니요!</b> 일반 사용자 권한으로 실행됩니다. ZIP을「다운로드」나「바탕화면」에 먼저 풀어주세요.</li>
          <li><b>최초 실행 시 SmartScreen 안내?</b> 개인 제작 BOOTH 앱 정상 안내입니다.「추가 정보」→「실행」을 누르세요 (<code>.html</code> 동봉).</li>
          <li><b>OBS로 드래그가 안 되나요?</b> OBS가 관리자 실행 중일 때 발생합니다. <b>OBS 링크 복사</b> → 소스(+) → 브라우저 → 붙여넣기(<code>1280×720</code>) → 확인.</li>
          <li><b>OBS 윈도우 캡처 시 배경이 검게 나와요?</b> Windows가 투명 팝업을 검게 출력합니다. 완전 투명은 <b>1드래그 OBS 브라우저 소스</b>를 사용하거나 팝업 우클릭 → <b>그린(#00FF00)</b> → OBS <b>소스 우클릭 → 필터(속성 아님!) → 크로마키</b>.</li>
          <li><b>잘림 없는 크기 조절 &amp; 클릭 통과 해제?</b> 팝업에서 <b>마우스 휠</b>＝잘림 없는 크기 조절(<code>Ctrl+휠</code> 클로즈업). 기본값「<b>뒤로 유지</b>」로 게임 방해 없으며, 리모컨의「<b>클릭 통과 해제</b>」로 언제든 해제 가능.</li>
          <li><b>VTube Studio / iPhone FaceID 연동?</b> VTS API(<code>8001</code>) 켜기 →「VTS 연동」→ VTS에서「허용」한 번만 클릭.</li>
        </ul>
      </div>
    </div>
  </div>

  <div class="section-box" style="margin-top: 8px; padding: 8px 10px;">
    <div class="section-title" style="margin-bottom: 5px;"><span class="sec-mark"></span>TERMS OF USE / 利用規約 / 使用条款 / 이용약관</div>
    <div class="grid-2" style="gap: 7px;">
      <div class="lang-card" style="font-size:8.3px; line-height:1.38; padding:6px 8px;">
        <span class="lang-badge lb-en">ENGLISH</span>
        <p><span class="tos-ok">OK</span><b>Allowed:</b> Commercial &amp; non-commercial streaming (YouTube, Twitch, Bilibili, TikTok, Kick), monetization &amp; SuperChats, video content, recoloring/editing in Studio or Procreate/CSP, commissioning a Live2D rigger to rig the included <code>.psd</code>.</p>
        <p style="margin-top:3px;"><span class="tos-ng">NG</span><b>Prohibited:</b> Reselling, redistributing, or sharing the raw .exe/HTML/PSD files; claiming original artwork authorship; using assets for AI dataset training or hate/illegal content.</p>
      </div>
      <div class="lang-card" style="font-size:8.3px; line-height:1.38; padding:6px 8px;">
        <span class="lang-badge lb-ja">日本語</span>
        <p><span class="tos-ok">OK</span><b>許可事項:</b> 個人・収益化配信（YouTube / Twitch / TikTok等）、動画投稿・サムネイル制作、色変え・加筆改変、同梱の<code>.psd</code>をモデラー様へ依頼してLive2Dモデリングすること。</p>
        <p style="margin-top:3px;"><span class="tos-ng">NG</span><b>禁止事項:</b> 本データ（.exe/HTML/PSD）の再配布・転売・共有、自作発言、AI学習素材としての利用、公序良俗に反する利用。</p>
      </div>
      <div class="lang-card" style="font-size:8.3px; line-height:1.38; padding:6px 8px;">
        <span class="lang-badge lb-zh">中文</span>
        <p><span class="tos-ok">OK</span><b>允许:</b> 个人及商业盈利直播（B站 / 抖音 / YouTube / Twitch 等）、视频制作与封面宣传、在工作室或绘画软件中改色与二创、委托模型师使用包内 <code>.psd</code> 绑定制作 Live2D。</p>
        <p style="margin-top:3px;"><span class="tos-ng">NG</span><b>禁止:</b> 二次倒卖、分享或重新分发原文件（.exe/HTML/PSD）、声称原画为本人创作、用于 AI 模型训练或违法违规用途。</p>
      </div>
      <div class="lang-card" style="font-size:8.3px; line-height:1.38; padding:6px 8px;">
        <span class="lang-badge lb-ko">한국어</span>
        <p><span class="tos-ok">OK</span><b>허용:</b> 개인 및 수익화 방송(유튜브 / 치지직 / 트위치 / 틱톡 등), 영상·썸네일 제작, 색상 변경 및 파츠 리터칭, 포함된 <code>.psd</code>로 리거에게 Live2D 리깅 의뢰.</p>
        <p style="margin-top:3px;"><span class="tos-ng">NG</span><b>금지:</b> 원본 파일(.exe/HTML/PSD) 재판매·재배포·공유, 원작자 사칭, AI 학습 데이터셋 사용 및 불법·혐오 목적 사용.</p>
      </div>
    </div>
  </div>

  <div class="footer-bar">
    <span>Thank you for supporting {model_name} · ご購入ありがとうございます · 感谢支持 · 감사합니다</span>
    <span>Page 6 / 6</span>
  </div>
</section>

</body>
</html>
"""


def build_user_guide_pdf(studio_html: Path, model_name: str, out_pdf: Path, work_dir: Path) -> Path:
    work_dir.mkdir(parents=True, exist_ok=True)
    uris, rig_meta = capture_guide_screenshots(studio_html, work_dir / "shots")
    html = build_guide_html(model_name, uris, rig_meta=rig_meta)
    html_path = work_dir / "user_guide.html"
    html_path.write_text(html, encoding="utf-8")

    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1240, "height": 1754})
        page.goto(html_path.as_uri(), wait_until="networkidle")
        page.wait_for_timeout(400)
        page.pdf(
            path=str(out_pdf),
            format="A4",
            print_background=True,
            margin={"top": "0mm", "right": "0mm", "bottom": "0mm", "left": "0mm"},
            prefer_css_page_size=True,
        )
        # Also render a 6-page visual QA contact sheet directly from the exact rendered HTML pages!
        page_shots = []
        pages = page.locator("section.page")
        cnt = pages.count()
        for idx in range(cnt):
            shot_p = work_dir / f"pdf_page_{idx + 1}.png"
            pages.nth(idx).screenshot(path=str(shot_p))
            page_shots.append(shot_p)
        browser.close()

    # Build 3x2 visual QA grid of all 6 pages
    if page_shots:
        cols, rows = 3, 2
        tw, th = 420, 594
        grid = Image.new("RGB", (cols * tw, rows * th), (19, 28, 66))
        for idx, sp in enumerate(page_shots[: cols * rows]):
            im = Image.open(sp).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
            grid.paste(im, ((idx % cols) * tw, (idx // cols) * th))
        qa_grid = work_dir / "pdf_pages_qa_grid.png"
        grid.save(qa_grid, quality=92)
        print(f"[guide] Saved 6-page visual QA sheet -> {qa_grid}")

    print(f"Built 4-language illustrated PDF ({out_pdf.stat().st_size / (1024*1024):.2f} MB, {len(page_shots)} pages) -> {out_pdf}")
    return out_pdf


def main() -> None:
    ap = argparse.ArgumentParser(description="Build 4-language illustrated PDF user guide for any Live2dMaker model")
    ap.add_argument("--studio", default="projects/deepseek_whale_maid/export/DeepSeekMaid_BOOTH_Release/DeepSeekMaid_Studio.html")
    ap.add_argument("--name", default="DeepSeekMaid")
    ap.add_argument("--out", default="projects/deepseek_whale_maid/export/DeepSeekMaid_BOOTH_Release/DeepSeekMaid_User_Guide_EN_JA_ZH_KO.pdf")
    ap.add_argument("--work", default="projects/deepseek_whale_maid/export/_guide_qa")
    args = ap.parse_args()
    build_user_guide_pdf(Path(args.studio).resolve(), args.name, Path(args.out), Path(args.work))


if __name__ == "__main__":
    main()
