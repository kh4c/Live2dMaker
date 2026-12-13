"""
Live2dMaker — 1080p60 High-Juice Halftone Anime Motion-Graphics Video Renderer.

Combines captured transparent 60Hz-stepped Live2D WebGL2 clips, real Studio UI
recordings, separated 4K PSD thumbnails, and a 144 BPM Genki Kawaii-Pop BGM+SFX
track into a beat-locked 1920x1080 @ 60fps H.264/AAC MP4 trailer.

Architecture (Remotion-grade determinism, zero npm bloat):
  - Pure integer-frame state derivation: renderShowcaseFrame(frameIdx) for 0..1799
  - Exact 144 BPM lock: 25.000 frames/beat, 100.000 frames/bar, 1800f = 30.000s
  - High-juice motion graphics: damped springs, squash-and-stretch anticipation,
    beat-pulse micro-kicks, Ben-Day halftone dot matrices, 12fps posterized
    manga speedlines & sparkles, diagonal halftone wipes, kinetic EN+JP pop-up
    callouts, and a live OBS Streaming Desk showcase scene!
"""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import subprocess
import threading
import time
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

WIDTH = 1920
HEIGHT = 1080
FPS = 60
TOTAL_FRAMES = 1800  # 30.000s exact @ 144 BPM (18 bars x 100f/bar)

COMPOSER_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<title>Live2dMaker Genki Anime Showcase Compositor</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body {
    width: 1920px;
    height: 1080px;
    overflow: hidden;
    background: #131a3a;
    font-family: "Bahnschrift", "Century Gothic", "Yu Gothic", "Microsoft YaHei", "Malgun Gothic", sans-serif;
  }
  canvas#stage {
    width: 1920px;
    height: 1080px;
    display: block;
  }
</style>
</head>
<body>
<canvas id="stage" width="1920" height="1080"></canvas>
<script>
(() => {
  "use strict";

  const W = 1920, H = 1080, FPS = 60, TOTAL_FRAMES = 1800;
  const BEAT_F = 25;   // Exact 144 BPM @ 60 fps
  const BAR_F = 100;   // Exact 4 beats/bar
  const CFG = /*__SHOWCASE_CFG__*/ {};
  const PAL = CFG.palette || {};
  const TITLE_TOP = CFG.titleTop || "DEEPSEEK";
  const TITLE_BOTTOM = CFG.titleBottom || "MAID";
  const TITLE_BOTTOM_HERO = CFG.titleBottomHero || (TITLE_BOTTOM + "!");
  const LIVE_TITLE = CFG.liveTitle || `LIVE // ${TITLE_TOP} ${TITLE_BOTTOM} DEBUT STREAM!`;
  const LAYER_COUNT = CFG.layerCount || 29;
  const HEADWEAR_LABEL = CFG.headwearLabel || "Headband";
  // Character-Harmonized Palette (defaults to DeepSeekMaid; override via --palette-json!)
  const INK = PAL.ink || "#121A42";
  const NAVY = PAL.navy || "#1D2B6B";
  const CREAM = PAL.cream || "#F8FBFF";
  const SKY_PALE = PAL.sky_pale || "#D9EEFF";
  const PERIWINKLE = PAL.periwinkle || "#7AA8FF";
  const CYAN = PAL.cyan || "#38DEFF";
  const AQUA_SOFT = PAL.aqua_soft || "#86EEFF";
  const BLUE = PAL.blue || "#2B62F6";
  const BLUE_LIT = PAL.blue_lit || "#4785FF";
  const DEEP_BLUE = PAL.deep_blue || "#1B338A";
  const GOLD = PAL.gold || "#FFD452";
  const BLUSH = PAL.blush || "#FF7EB6";
  const SKY_MID = PAL.sky_mid || "#CBE6FF";
  const PERI_LIT = PAL.peri_lit || "#9EC0FF";
  const CHIBI_A = PAL.chibi_a || "#229BFF";
  const CHIBI_B = PAL.chibi_b || "#59C5FF";
  const DARK_BG = PAL.dark_bg || "#0B112B";
  const DARK_A = PAL.dark_a || "#15234C";
  const DARK_B = PAL.dark_b || "#1E3269";
  const OBS_A = PAL.obs_a || "#1C4ED8";
  const OBS_B = PAL.obs_b || "#2FA8FF";
  const OBS_C = PAL.obs_c || "#6BE5FF";
  const FONT_EN = '"Impact", "Bahnschrift", "Century Gothic", "Arial Black", sans-serif';
  const FONT_UI = '"Bahnschrift", "Yu Gothic", "Microsoft YaHei", "Malgun Gothic", sans-serif';
  const FONT_CJK = '"Yu Gothic", "Microsoft YaHei", "Malgun Gothic", "Bahnschrift", sans-serif';

  const canvas = document.getElementById("stage");
  const ctx = canvas.getContext("2d", { alpha: false });

  // Preloaded assets registry
  const ASSETS = {
    clip_hero: [],
    clip_eyes: [],
    clip_lipsync: [],
    clip_exprs: [],
    clip_obs_live: [],
    clip_finale: [],
    clip_paint_ui: [],
    clip_streamer_ui: [],
    psd_thumbs: {},
  };

  function loadImg(url) {
    return new Promise((resolve, reject) => {
      const im = new Image();
      im.onload = () => resolve(im);
      im.onerror = (e) => reject(new Error("Failed to load " + url));
      im.src = url;
    });
  }

  window.__preloadAll = async () => {
    const manifest = await (await fetch("/manifest.json")).json();
    const tasks = [];
    for (const [name, info] of Object.entries(manifest.clips || {})) {
      const ext = info.alpha ? "webp" : "png";
      ASSETS[name] = new Array(info.frames);
      for (let i = 0; i < info.frames; i++) {
        const idx = i;
        const url = `/${info.dir}/${String(i).padStart(4, "0")}.${ext}`;
        tasks.push(loadImg(url).then(im => { ASSETS[name][idx] = im; }));
      }
    }
    for (const part of (manifest.psd_thumbs || [])) {
      tasks.push(loadImg(`/psd_thumbs/${part}.webp`).then(im => { ASSETS.psd_thumbs[part] = im; }).catch(() => {}));
    }
    await Promise.all(tasks);
    return { loaded: tasks.length };
  };

  // =========================================================================
  // Math, Easing & Genki Spring Physics (Remotion-grade deterministic math)
  // =========================================================================
  function clamp(v, lo, hi) { return v < lo ? lo : v > hi ? hi : v; }
  function lerp(a, b, t) { return a + (b - a) * t; }
  function easeOutCubic(t) { t = clamp(t, 0, 1); return 1 - Math.pow(1 - t, 3); }
  function easeOutBack(t, s = 1.85) {
    t = clamp(t, 0, 1);
    const u = t - 1;
    return 1 + (s + 1) * u * u * u + s * u * u;
  }
  function springPop(localFrame, stiffness = 220, damping = 11.5, mass = 0.48) {
    if (localFrame < 0) return 0;
    const t = localFrame / FPS;
    const w0 = Math.sqrt(stiffness / mass);
    const zeta = damping / (2 * Math.sqrt(stiffness * mass));
    if (zeta < 1) {
      const wd = w0 * Math.sqrt(1 - zeta * zeta);
      return 1 - Math.exp(-zeta * w0 * t) * (Math.cos(wd * t) + (zeta * w0 / wd) * Math.sin(wd * t));
    }
    return 1 - Math.exp(-w0 * t) * (1 + w0 * t);
  }

  function beatKick(frame, decay = 7.5) {
    const bf = (frame % BEAT_F) / BEAT_F;
    return Math.exp(-bf * decay);
  }

  function getClipFrame(clipArr, localFrame60, totalDur60) {
    if (!clipArr || !clipArr.length) return null;
    const u = clamp(localFrame60 / Math.max(1, totalDur60 - 1), 0, 1);
    const idx = Math.min(clipArr.length - 1, Math.floor(u * (clipArr.length - 0.001)));
    return clipArr[idx];
  }

  // =========================================================================
  // Stylized Halftone & Anime Comic Drawing Primitives
  // =========================================================================
  function drawSunburst(cx, cy, rays, rotRad, colA, colB) {
    ctx.fillStyle = colA;
    ctx.fillRect(0, 0, W, H);
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(rotRad);
    ctx.fillStyle = colB;
    const R = 2400;
    const step = (Math.PI * 2) / rays;
    for (let i = 0; i < rays; i += 2) {
      ctx.beginPath();
      ctx.moveTo(0, 0);
      ctx.arc(0, 0, R, i * step, (i + 1) * step);
      ctx.closePath();
      ctx.fill();
    }
    ctx.restore();
  }

  function drawHalftoneGrid(frame, color, spacing = 30, maxR = 7.5, alpha = 0.24, driftX = 0.9, driftY = 0.6, maskFn = null) {
    const kick = beatKick(frame, 8.0);
    const ox = (frame * driftX) % spacing;
    const oy = (frame * driftY) % spacing;
    ctx.save();
    ctx.fillStyle = color;
    ctx.globalAlpha = alpha;
    for (let y = -spacing; y < H + spacing; y += spacing) {
      const rowShift = ((Math.round(y / spacing) % 2) === 0) ? 0 : spacing * 0.5;
      for (let x = -spacing; x < W + spacing; x += spacing) {
        const px = x + ox + rowShift;
        const py = y + oy;
        const m = maskFn ? maskFn(px, py) : 1.0;
        if (m <= 0.04) continue;
        const r = maxR * m * (1.0 + kick * 0.20);
        ctx.beginPath();
        ctx.arc(px, py, r, 0, Math.PI * 2);
        ctx.fill();
      }
    }
    ctx.restore();
  }

  function drawSpeedlines(cx, cy, frame, color = "rgba(255,255,255,0.45)", count = 34, innerR = 390) {
    // Posterize at 12fps (step every 5 frames) for authentic cel-anime motion snap!
    const step12 = Math.floor(frame / 5);
    ctx.save();
    ctx.translate(cx, cy);
    ctx.fillStyle = color;
    for (let i = 0; i < count; i++) {
      const seed = Math.sin((i + 1) * 78.233 + step12 * 19.19) * 43758.5453;
      const frac = seed - Math.floor(seed);
      const ang = (i / count) * Math.PI * 2 + (step12 % 4) * 0.07;
      const r0 = innerR + frac * 170;
      const thick = 0.008 + (frac * 0.018);
      ctx.beginPath();
      ctx.moveTo(Math.cos(ang) * r0, Math.sin(ang) * r0);
      ctx.lineTo(Math.cos(ang - thick) * 1650, Math.sin(ang - thick) * 1650);
      ctx.lineTo(Math.cos(ang + thick) * 1650, Math.sin(ang + thick) * 1650);
      ctx.closePath();
      ctx.fill();
    }
    ctx.restore();
  }

  function drawSparkle4(x, y, size, rot, fillCol, strokeCol = INK) {
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(rot);
    ctx.beginPath();
    const inner = size * 0.24;
    for (let i = 0; i < 8; i++) {
      const a = (i * Math.PI) / 4;
      const r = (i % 2 === 0) ? size : inner;
      const px = Math.cos(a) * r;
      const py = Math.sin(a) * r;
      if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
    }
    ctx.closePath();
    ctx.fillStyle = fillCol;
    ctx.fill();
    ctx.lineWidth = Math.max(2.5, size * 0.11);
    ctx.strokeStyle = strokeCol;
    ctx.stroke();
    ctx.restore();
  }

  function drawFloatingDecor(frame, palette) {
    const step12 = Math.floor(frame / 5);
    const items = [
      { x: 64,   y: 120, s: 28, ph: 0.2, kind: "star" },
      { x: 1845, y: 155, s: 34, ph: 1.4, kind: "star" },
      { x: 75,   y: 945, s: 26, ph: 2.1, kind: "note" },
      { x: 1840, y: 895, s: 30, ph: 3.5, kind: "star" },
      { x: 1855, y: 520, s: 24, ph: 4.2, kind: "note" },
      { x: 690,  y: 995, s: 22, ph: 5.0, kind: "star" },
    ];
    const kick = beatKick(frame, 7.0);
    items.forEach((it, idx) => {
      const bob = Math.sin(frame * 0.08 + it.ph) * 14;
      const col = palette[idx % palette.length];
      if (it.kind === "star") {
        const rot = (step12 * 0.14) * (idx % 2 === 0 ? 1 : -1) + it.ph;
        drawSparkle4(it.x, it.y + bob, it.s * (1 + kick * 0.22), rot, col);
      } else {
        // Pure Canvas2D vector comic diamond badge (zero Unicode pictographs/emojis!)
        ctx.save();
        ctx.translate(it.x, it.y + bob);
        ctx.rotate(Math.sin(step12 * 0.45 + it.ph) * 0.25);
        const sc = 1 + kick * 0.18;
        ctx.scale(sc, sc);
        const r = it.s * 0.92;
        ctx.beginPath();
        ctx.moveTo(0, -r);
        ctx.lineTo(r * 0.72, 0);
        ctx.lineTo(0, r);
        ctx.lineTo(-r * 0.72, 0);
        ctx.closePath();
        ctx.fillStyle = col;
        ctx.fill();
        ctx.lineWidth = Math.max(3, it.s * 0.14);
        ctx.strokeStyle = INK;
        ctx.stroke();
        ctx.restore();
      }
    });
  }

  function drawRoundRect(x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  function drawComicPill(text, x, y, opts = {}) {
    const {
      bg = GOLD, fg = INK, border = INK, fontSize = 34,
      padX = 28, padY = 14, rotDeg = -2, scale = 1, shadowOff = 8,
      font = FONT_CJK, radius = 18, align = "left",
    } = opts;
    if (scale <= 0.01) return;
    ctx.save();
    ctx.font = `900 ${fontSize}px ${font}`;
    const tw = ctx.measureText(text).width;
    const bw = tw + padX * 2;
    const bh = fontSize + padY * 2;
    const drawX = align === "center" ? -bw * 0.5 : (align === "right" ? -bw : 0);
    ctx.translate(x, y);
    ctx.rotate((rotDeg * Math.PI) / 180);
    ctx.scale(scale, scale);

    // Hard anime offset shadow
    drawRoundRect(drawX + shadowOff, -bh * 0.5 + shadowOff, bw, bh, radius);
    ctx.fillStyle = INK;
    ctx.fill();

    // Main pill body
    drawRoundRect(drawX, -bh * 0.5, bw, bh, radius);
    ctx.fillStyle = bg;
    ctx.fill();
    ctx.lineWidth = 5;
    ctx.strokeStyle = border;
    ctx.stroke();

    // Crisp label
    ctx.fillStyle = fg;
    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    ctx.fillText(text, drawX + padX, 2);
    ctx.restore();
  }

  function drawBigComicTitle(text, x, y, opts = {}) {
    const {
      fontSize = 96, fill = CREAM, shadowCol = CYAN, rotDeg = -3,
      scaleX = 1, scaleY = 1, align = "left", font = FONT_EN, strokeW = 16,
    } = opts;
    if (scaleX <= 0.01 || scaleY <= 0.01) return;
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate((rotDeg * Math.PI) / 180);
    ctx.scale(scaleX, scaleY);
    ctx.font = `900 ${fontSize}px ${font}`;
    ctx.textAlign = align;
    ctx.textBaseline = "middle";
    ctx.lineJoin = "round";

    // Colored comic extrusion shadow
    ctx.lineWidth = strokeW;
    ctx.strokeStyle = INK;
    ctx.strokeText(text, 10, 12);
    ctx.fillStyle = shadowCol;
    ctx.fillText(text, 10, 12);

    // Outer ink stroke
    ctx.lineWidth = strokeW;
    ctx.strokeStyle = INK;
    ctx.strokeText(text, 0, 0);

    // Main fill
    ctx.fillStyle = fill;
    ctx.fillText(text, 0, 0);
    ctx.restore();
  }

  function drawCharSticker(img, cx, cy, scale, rotDeg = 0, shadowCol = "rgba(19, 26, 58, 0.34)", whiteRim = false) {
    if (!img || scale <= 0.01) return;
    const dw = img.width * scale;
    const dh = img.height * scale;
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate((rotDeg * Math.PI) / 180);
    if (shadowCol) {
      ctx.save();
      ctx.shadowColor = shadowCol;
      ctx.shadowBlur = 0;
      ctx.shadowOffsetX = 14;
      ctx.shadowOffsetY = 14;
      ctx.drawImage(img, -dw * 0.5, -dh * 0.5, dw, dh);
      ctx.restore();
    }
    if (whiteRim) {
      // Fast crisp comic drop shadow (zero slow Gaussian blur!)
      ctx.save();
      ctx.globalAlpha = 0.25;
      ctx.drawImage(img, -dw * 0.5 - 6, -dh * 0.5 - 4, dw, dh);
      ctx.restore();
    }
    ctx.drawImage(img, -dw * 0.5, -dh * 0.5, dw, dh);
    ctx.restore();
  }

  function drawHalftoneWipe(progress, color = INK) {
    // Diagonal Ben-Day comic wipe transition (progress 0 -> 1 peaks at 0.5!)
    if (progress <= 0 || progress >= 1) return;
    const spacing = 46;
    ctx.save();
    ctx.fillStyle = color;
    for (let y = 0; y <= H + spacing; y += spacing) {
      for (let x = 0; x <= W + spacing; x += spacing) {
        const diag = (x / W) * 0.65 + (y / H) * 0.35; // 0..1
        // Wave sweeps across screen cleanly
        const local = 1.0 - Math.abs((progress * 1.9 - 0.45) - diag) * 2.15;
        if (local <= 0.02) continue;
        const r = clamp(local, 0, 1.15) * spacing * 0.72;
        ctx.beginPath();
        ctx.arc(x, y, r, 0, Math.PI * 2);
        ctx.fill();
      }
    }
    ctx.restore();
  }

  function drawImpactFlash(localF) {
    if (localF < 0 || localF > 5) return;
    const a = (1.0 - localF / 6.0) * 0.62;
    ctx.save();
    ctx.fillStyle = `rgba(255, 255, 255, ${a.toFixed(3)})`;
    ctx.fillRect(0, 0, W, H);
    ctx.restore();
  }

  function drawBottomBeatBar(frame) {
    // Sleek anime rhythm equalizer + progress bar along very bottom 14px
    const prog = frame / TOTAL_FRAMES;
    ctx.save();
    ctx.fillStyle = INK;
    ctx.fillRect(0, H - 14, W, 14);
    const grad = ctx.createLinearGradient(0, 0, W, 0);
    grad.addColorStop(0, BLUE);
    grad.addColorStop(0.55, CYAN);
    grad.addColorStop(1, GOLD);
    ctx.fillStyle = grad;
    ctx.fillRect(0, H - 10, W * prog, 10);
    ctx.restore();
  }

  // =========================================================================
  // 8 Choreographed Genki Scenes — Harmonized to DeepSeekMaid's Ocean-Maid Theme!
  // =========================================================================

  // SCENE 1 (0..199, Bars 0-1): HERO FULL-BODY REVEAL! (Cobalt Sunburst + Lace Ivory + Aqua Halftone + Gold Accent)
  function renderScene1(f) {
    const lf = f;
    const kick = beatKick(f);
    drawSunburst(1270, 560, 24, f * 0.008, BLUE, BLUE_LIT);
    // Crisp ruffled-apron ivory diagonal comic band on left
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(0, 0); ctx.lineTo(950, 0); ctx.lineTo(790, H); ctx.lineTo(0, H); ctx.closePath();
    ctx.fillStyle = CREAM;
    ctx.fill();
    ctx.lineWidth = 10; ctx.strokeStyle = INK; ctx.stroke();
    ctx.restore();
    drawHalftoneGrid(f, CYAN, 32, 7.5, 0.36, 1.0, 0.7, (x) => clamp((x - 740) / 500, 0, 1));
    drawHalftoneGrid(f, PERIWINKLE, 34, 6.0, 0.28, -0.7, 0.5, (x) => clamp((860 - x) / 600, 0, 1));
    drawSpeedlines(1335, 540, f, "rgba(255,255,255,0.34)", 28, 340);

    const drop = springPop(lf, 210, 10.5, 0.45);
    const charImg = getClipFrame(ASSETS.clip_hero, lf, 200);
    const bobY = Math.sin((f / BEAT_F) * Math.PI) * 14 - kick * 16;
    const sc = (0.98 + kick * 0.03) * clamp(drop, 0.01, 1.3);
    drawCharSticker(charImg, 1345, 575 + (1 - drop) * 460 + bobY, sc, Math.sin(f * 0.05) * 1.8, "rgba(18,26,66,0.44)", true);

    const pTop = springPop(lf - 6, 260, 12, 0.45);
    drawComicPill("4K VTUBER LIVE2D MODEL", 86, 185, {
      bg: GOLD, fg: INK, fontSize: 29, rotDeg: -2.5, scale: pTop,
    });

    const pTitle1 = springPop(lf - 22, 250, 11, 0.45);
    drawBigComicTitle(TITLE_TOP, 82, 325, {
      fontSize: 132, fill: BLUE, shadowCol: CYAN, rotDeg: -3, scaleX: pTitle1, scaleY: pTitle1,
    });
    const pTitle2 = springPop(lf - 30, 250, 11, 0.45);
    drawBigComicTitle(TITLE_BOTTOM_HERO, 100, 456, {
      fontSize: 142, fill: CYAN, shadowCol: NAVY, rotDeg: -2, scaleX: pTitle2, scaleY: pTitle2,
    });

    const pSub = springPop(lf - 44, 240, 12, 0.48);
    drawComicPill("WINDOWS .EXE + 4K .HTML + .PSD • 配信即対応!", 86, 602, {
      bg: NAVY, fg: CREAM, fontSize: 26, padX: 24, rotDeg: 1.2, scale: pSub,
    });

    const pChip1 = springPop(lf - 62, 260, 12, 0.42);
    const pChip2 = springPop(lf - 74, 260, 12, 0.42);
    const pChip3 = springPop(lf - 86, 260, 12, 0.42);
    drawComicPill("ZERO ADMIN .EXE!", 86, 718, { bg: GOLD, fg: INK, fontSize: 26, padX: 24, rotDeg: -2, scale: pChip1 });
    drawComicPill("60FPS WEBGL2", 442, 724, { bg: CYAN, fg: INK, fontSize: 26, padX: 22, rotDeg: 2, scale: pChip2 });
    drawComicPill("1-DRAG OBS ALPHA · VTS LINK", 86, 816, { bg: BLUE, fg: CREAM, fontSize: 26, padX: 24, rotDeg: -1, scale: pChip3 });

    drawFloatingDecor(f, [CYAN, GOLD, BLUE, CREAM]);
    drawImpactFlash(lf);
  }

  // SCENE 2 (200..399, Bars 2-3): 5-CHANNEL JELLY EYES MACRO! (Whale-Aqua Sunburst + Deep Cobalt + Gold Star Accents)
  function renderScene2(f) {
    const lf = f - 200;
    const kick = beatKick(f);
    drawSunburst(640, 540, 22, -f * 0.009, DEEP_BLUE, BLUE_LIT);
    ctx.save();
    ctx.beginPath();
    ctx.arc(630, 540, 440 + kick * 26, 0, Math.PI * 2);
    ctx.fillStyle = CREAM;
    ctx.fill();
    ctx.lineWidth = 12; ctx.strokeStyle = INK; ctx.stroke();
    ctx.restore();
    drawHalftoneGrid(f, CYAN, 30, 8.2, 0.36, -1.0, 0.6, (x) => clamp((x - 900) / 700, 0, 1));
    drawSpeedlines(630, 540, f, "rgba(134,238,255,0.42)", 32, 430);

    const charImg = getClipFrame(ASSETS.clip_eyes, lf, 200);
    const pChar = springPop(lf, 230, 11, 0.46);
    ctx.save();
    ctx.beginPath();
    ctx.arc(630, 540, 424 + kick * 18, 0, Math.PI * 2);
    ctx.clip();
    drawCharSticker(charImg, 630, 580, (1.12 + kick * 0.04) * clamp(pChar, 0.01, 1.3), Math.sin(lf * 0.04) * 1.5, null, false);
    ctx.restore();

    const p1 = springPop(lf - 10, 250, 11, 0.45);
    drawBigComicTitle("5-CHANNEL", 1120, 240, { fontSize: 102, fill: CYAN, shadowCol: NAVY, rotDeg: 2, scaleX: p1, scaleY: p1 });
    const p2 = springPop(lf - 20, 250, 11, 0.45);
    drawBigComicTitle("JELLY EYES!", 1120, 355, { fontSize: 106, fill: CREAM, shadowCol: GOLD, rotDeg: -2, scaleX: p2, scaleY: p2 });

    const p3 = springPop(lf - 30, 240, 12, 0.45);
    drawComicPill("ぷるぷる瞳 • 3段ハイライト揺れ", 1125, 485, { bg: GOLD, fg: INK, fontSize: 31, rotDeg: -1.5, scale: p3 });

    const b1 = springPop(lf - 40, 260, 11, 0.42);
    const b2 = springPop(lf - 56, 260, 11, 0.42);
    const b3 = springPop(lf - 72, 260, 11, 0.42);
    drawComicPill("01  ELASTIC IRIS BOUNCE", 1135, 610, { bg: AQUA_SOFT, fg: INK, fontSize: 29, rotDeg: 1.5, scale: b1 });
    drawComicPill("02  LASH FLUTTER + SOCKET", 1135, 715, { bg: CREAM, fg: INK, fontSize: 29, rotDeg: -1.5, scale: b2 });
    drawComicPill("03  4s IDLE SPARKLE SHIMMER", 1135, 820, { bg: NAVY, fg: CYAN, fontSize: 29, rotDeg: 1.2, scale: b3 });

    drawFloatingDecor(f, [CYAN, GOLD, CREAM, AQUA_SOFT]);
    drawImpactFlash(lf);
  }

  // SCENE 3 (400..599, Bars 4-5): A·I·U·E·O LIP-SYNC, 6ms WEBCAM / VTS FACEID & 3D HAIR SWAY!
  function renderScene3(f) {
    const lf = f - 400;
    const kick = beatKick(f);
    ctx.fillStyle = SKY_PALE;
    ctx.fillRect(0, 0, W, H);
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(995, 0); ctx.lineTo(W, 0); ctx.lineTo(W, H); ctx.lineTo(845, H); ctx.closePath();
    ctx.fillStyle = CYAN;
    ctx.fill();
    ctx.lineWidth = 10; ctx.strokeStyle = INK; ctx.stroke();
    ctx.restore();
    drawHalftoneGrid(f, BLUE, 30, 7.2, 0.24, 0.8, -0.8, (x) => clamp((1000 - x) / 700, 0, 1));
    drawHalftoneGrid(f, NAVY, 30, 7.2, 0.22, -0.8, 0.8, (x) => clamp((x - 860) / 700, 0, 1));
    drawSpeedlines(1355, 560, f, "rgba(255,255,255,0.48)", 26, 330);

    const charImg = getClipFrame(ASSETS.clip_lipsync, lf, 200);
    const pC = springPop(lf, 220, 11, 0.48);
    drawCharSticker(charImg, 1365, 575 - kick * 12, (1.02 + kick * 0.03) * clamp(pC, 0.01, 1.3), Math.sin(lf * 0.05) * 1.5, "rgba(18,26,66,0.36)", true);

    const p1 = springPop(lf - 8, 250, 11, 0.45);
    drawBigComicTitle("A·I·U·E·O", 88, 198, { fontSize: 118, fill: BLUE, shadowCol: CYAN, rotDeg: -2.5, scaleX: p1, scaleY: p1 });
    const p2 = springPop(lf - 18, 250, 11, 0.45);
    drawBigComicTitle("LIP-SYNC!", 94, 320, { fontSize: 108, fill: NAVY, shadowCol: GOLD, rotDeg: 1.5, scaleX: p2, scaleY: p2 });

    const vSeq = ["A", "I", "U", "E", "O", "A", "E", "O"];
    const activeV = vSeq[Math.min(vSeq.length - 1, Math.floor(lf / BEAT_F))];
    const vowels = [
      { ch: "A", jp: "あ", col: BLUE, fg: CREAM },
      { ch: "I", jp: "い", col: CYAN, fg: INK },
      { ch: "U", jp: "う", col: NAVY, fg: CYAN },
      { ch: "E", jp: "え", col: GOLD, fg: INK },
      { ch: "O", jp: "お", col: PERIWINKLE, fg: INK },
    ];
    vowels.forEach((v, idx) => {
      const isAct = (v.ch === activeV);
      const bx = 148 + idx * 145;
      const by = 520 + (isAct ? -26 - kick * 16 : Math.sin(f * 0.1 + idx) * 6);
      const bScale = springPop(lf - 14 - idx * 4, 250, 11, 0.42) * (isAct ? (1.28 + kick * 0.15) : 0.92);
      ctx.save();
      ctx.translate(bx, by);
      ctx.scale(bScale, bScale);
      ctx.beginPath();
      ctx.arc(8, 8, 56, 0, Math.PI * 2);
      ctx.fillStyle = INK; ctx.fill();
      ctx.beginPath();
      ctx.arc(0, 0, 56, 0, Math.PI * 2);
      ctx.fillStyle = isAct ? v.col : CREAM;
      ctx.fill();
      ctx.lineWidth = 6; ctx.strokeStyle = INK; ctx.stroke();
      ctx.fillStyle = isAct ? v.fg : INK;
      ctx.font = `900 44px ${FONT_EN}`;
      ctx.textAlign = "center"; ctx.textBaseline = "middle";
      ctx.fillText(v.ch, 0, -9);
      ctx.font = `900 22px ${FONT_CJK}`;
      ctx.fillText(v.jp, 0, 26);
      ctx.restore();
    });

    const p3 = springPop(lf - 30, 240, 12, 0.45);
    const p4 = springPop(lf - 46, 240, 12, 0.45);
    drawComicPill("6ms WEBCAM + VTS / iPHONE FACEID", 88, 692, { bg: CREAM, fg: INK, fontSize: 28, padX: 24, rotDeg: -1.3, scale: p3 });
    drawComicPill("4-SEGMENT HAIR PHYSICS • 3D首振り", 88, 792, { bg: NAVY, fg: CYAN, fontSize: 28, padX: 24, rotDeg: 1.3, scale: p4 });

    drawFloatingDecor(f, [BLUE, GOLD, CREAM, CYAN]);
    drawImpactFlash(lf);
  }

  // SCENE 4 (600..899, Bars 6-8): RAPID-FIRE 12 EXPRESSIONS & GLOBAL IN-GAME HOTKEYS (Ctrl+1..=)
  function renderScene4(f) {
    const lf = f - 600;
    const seg = Math.min(5, Math.floor(lf / 50));
    const segF = lf % 50;
    const kick = beatKick(f, 8.0);
    const cards = [
      { key: "Ctrl + 1", title: "HAPPY (^ ^)", jp: "笑顔・にっこり!", bgA: CYAN,       bgB: AQUA_SOFT, dot: BLUE,       accent: GOLD,  pillBg: NAVY,  pillFg: CREAM },
      { key: "Ctrl + 3", title: "WIDE-EYED!",  jp: "びっくり・瞪大眼!", bgA: BLUE,       bgB: BLUE_LIT,  dot: CYAN,       accent: GOLD,  pillBg: CREAM, pillFg: INK },
      { key: "Ctrl + 5", title: "BLUSH!",      jp: "照れ顔・脸红!", bgA: SKY_PALE,   bgB: SKY_MID,   dot: BLUSH,      accent: BLUSH, pillBg: NAVY,  pillFg: CREAM },
      { key: "Ctrl + 4", title: "HALF-CLOSED", jp: "ジト目・半睁眼", bgA: PERIWINKLE, bgB: PERI_LIT,  dot: NAVY,       accent: CREAM, pillBg: GOLD,  pillFg: INK },
      { key: "Ctrl + 6", title: "GLOOM!!",     jp: "ガーン・脸黑", bgA: NAVY,       bgB: DEEP_BLUE, dot: CYAN,       accent: CYAN,  pillBg: GOLD,  pillFg: INK },
      { key: "Ctrl + -", title: "MINI CHIBI!", jp: "ミニ化・变小!", bgA: CHIBI_A,    bgB: CHIBI_B,   dot: GOLD,       accent: CREAM, pillBg: GOLD,  pillFg: INK },
    ];
    const c = cards[seg];
    drawSunburst(960, 540, 20, (seg % 2 === 0 ? 1 : -1) * f * 0.012, c.bgA, c.bgB);
    drawHalftoneGrid(f, c.dot, 28, 8.0, 0.28, (seg % 2 === 0 ? 1.2 : -1.2), 0.7);
    drawSpeedlines(960, 540, f, "rgba(255,255,255,0.40)", 34, 380);

    const charImg = getClipFrame(ASSETS.clip_exprs, lf, 300);
    const pC = springPop(segF, 290, 12, 0.42);
    const charX = (seg % 2 === 0) ? 1240 : 660;
    const txtX  = (seg % 2 === 0) ? 105  : 1105;
    drawCharSticker(charImg, charX, 575 - kick * 18, (1.08 + kick * 0.04) * clamp(pC, 0.01, 1.3), (seg % 2 === 0 ? -2.5 : 2.5), "rgba(18,26,66,0.42)", true);

    drawComicPill("12 EXPRESSIONS • GLOBAL IN-GAME HOTKEYS (Ctrl+1–=)", 960, 84, {
      bg: INK, fg: CYAN, border: CREAM, fontSize: 26, padX: 26, rotDeg: 0, align: "center", scale: 1 + kick * 0.045,
    });

    const pK = springPop(segF, 300, 11, 0.40);
    drawComicPill(`[ ${c.key} ]`, txtX, 345, {
      bg: CREAM, fg: INK, fontSize: 46, padX: 32, padY: 16, rotDeg: (seg % 2 === 0 ? -4 : 4), scale: pK,
    });

    const pT = springPop(segF - 4, 280, 11, 0.42);
    drawBigComicTitle(c.title, txtX, 505, {
      fontSize: 90, fill: c.accent, shadowCol: INK, rotDeg: (seg % 2 === 0 ? -2.5 : 2.5), scaleX: pT, scaleY: pT,
    });
    const pJ = springPop(segF - 8, 260, 12, 0.42);
    drawComicPill(c.jp, txtX, 635, {
      bg: c.pillBg, fg: c.pillFg, fontSize: 38, rotDeg: (seg % 2 === 0 ? 2 : -2), scale: pJ,
    });

    for (let d = 0; d < 6; d++) {
      const dx = 810 + d * 60;
      const dy = 970;
      ctx.beginPath();
      ctx.arc(dx, dy, d === seg ? 16 : 10, 0, Math.PI * 2);
      ctx.fillStyle = d === seg ? GOLD : "rgba(255,255,255,0.65)";
      ctx.fill();
      ctx.lineWidth = 4; ctx.strokeStyle = INK; ctx.stroke();
    }

    drawFloatingDecor(f, [GOLD, CREAM, CYAN, BLUE]);
    drawImpactFlash(segF);
  }

  // SCENE 5 (900..1099, Bars 9-10): LIVE 4K PAINT EDITOR (Ivory Atelier + Cobalt-Navy Halftone!)
  function renderScene5(f) {
    const lf = f - 900;
    const kick = beatKick(f);
    ctx.fillStyle = CREAM;
    ctx.fillRect(0, 0, W, H);
    drawHalftoneGrid(f, CYAN, 30, 7.5, 0.34, 0.9, 0.6);
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(1300, 0); ctx.lineTo(W, 0); ctx.lineTo(W, H); ctx.lineTo(1055, H); ctx.closePath();
    ctx.fillStyle = NAVY; ctx.fill();
    ctx.lineWidth = 10; ctx.strokeStyle = INK; ctx.stroke();
    ctx.restore();
    drawHalftoneGrid(f, CYAN, 32, 7.0, 0.28, -0.7, 0.9, (x) => clamp((x - 1100) / 500, 0, 1));

    const uiImg = getClipFrame(ASSETS.clip_paint_ui, lf, 200);
    const pWin = springPop(lf, 210, 12, 0.50);
    if (uiImg) {
      const ww = 1130, wh = 706;
      ctx.save();
      ctx.translate(635, 565 - kick * 8);
      ctx.rotate((-1.8 * Math.PI) / 180);
      ctx.scale(pWin, pWin);
      drawRoundRect(-ww * 0.5 + 16, -wh * 0.5 + 16, ww, wh, 22);
      ctx.fillStyle = INK; ctx.fill();
      drawRoundRect(-ww * 0.5, -wh * 0.5, ww, wh, 22);
      ctx.save();
      ctx.clip();
      ctx.drawImage(uiImg, -ww * 0.5, -wh * 0.5, ww, wh);
      ctx.restore();
      drawRoundRect(-ww * 0.5, -wh * 0.5, ww, wh, 22);
      ctx.lineWidth = 8; ctx.strokeStyle = INK; ctx.stroke();
      ctx.restore();
    }

    const p1 = springPop(lf - 10, 250, 11, 0.45);
    drawBigComicTitle("LIVE 4K", 1280, 215, { fontSize: 100, fill: CYAN, shadowCol: BLUE, rotDeg: 2.2, scaleX: p1, scaleY: p1 });
    const p2 = springPop(lf - 20, 250, 11, 0.45);
    drawBigComicTitle("PAINT!", 1280, 332, { fontSize: 112, fill: CREAM, shadowCol: GOLD, rotDeg: -1.5, scaleX: p2, scaleY: p2 });

    drawComicPill("アプリ内で直接ペイント!", 1280, 446, { bg: BLUE, fg: CREAM, fontSize: 30, padX: 24, rotDeg: 1.5, scale: springPop(lf - 32, 240, 12, 0.45) });
    drawComicPill("+ HALFTONE & SMUDGE", 1280, 558, { bg: GOLD, fg: INK, fontSize: 27, padX: 24, rotDeg: -1.5, scale: springPop(lf - 46, 250, 11, 0.42) });
    drawComicPill("+ LIQUIFY & COLOR GRADE", 1280, 652, { bg: AQUA_SOFT, fg: INK, fontSize: 27, padX: 24, rotDeg: 1.5, scale: springPop(lf - 60, 250, 11, 0.42) });
    drawComicPill("+ SAVE UPDATED .HTML", 1280, 746, { bg: CYAN, fg: INK, fontSize: 27, padX: 24, rotDeg: -1.2, scale: springPop(lf - 74, 250, 11, 0.42) });
    drawComicPill("100% OFFLINE · NO SERVER", 1280, 844, { bg: CREAM, fg: INK, fontSize: 25, padX: 22, rotDeg: 1.8, scale: springPop(lf - 88, 250, 11, 0.42) });

    drawFloatingDecor(f, [CYAN, GOLD, BLUE, CREAM]);
    drawImpactFlash(lf);
  }

  // Helper: Draw a subtle dark transparency checkerboard inside a clipped rect
  function drawAlphaChecker(x, y, w, h, cell = 24) {
    ctx.save();
    for (let cy = y; cy < y + h; cy += cell) {
      for (let cx = x; cx < x + w; cx += cell) {
        const alt = ((Math.floor((cx - x) / cell) + Math.floor((cy - y) / cell)) % 2) === 0;
        ctx.fillStyle = alt ? DARK_A : DARK_B;
        ctx.fillRect(cx, cy, cell, cell);
      }
    }
    ctx.restore();
  }

  // SCENE 6 (1100..1299, Bars 11-12): WINDOWS .EXE BORDERLESS POPUP + 1-DRAG OBS + VTS + GLOBAL HOTKEYS!
  function renderScene6(f) {
    const lf = f - 1100;
    const kick = beatKick(f);
    const stepIdx = Math.min(3, Math.floor(lf / 50));
    const stepF = lf % 50;
    const stepMeta = [
      {
        top: "STEP 1  /  WINDOWS .EXE (ZERO ADMIN)",
        bot: "0px BORDERLESS TRANSPARENT POPUP  |  枠なし透過＆ホイール拡大縮小!",
        bg: BLUE, pill: GOLD,
      },
      {
        top: "STEP 2  /  1-DRAG TRUE-ALPHA OBS",
        bot: "1-DRAG OBS BROWSER SOURCE  |  クロマキー不要・完全透過で即配信!",
        bg: DEEP_BLUE, pill: AQUA_SOFT,
      },
      {
        top: "STEP 3  /  6ms WEBCAM + VTS / iPHONE FACEID",
        bot: "6ms WEBCAM + VTS BRIDGE (8001)  |  カメラ即起動＆iPhone FaceID対応!",
        bg: DEEP_BLUE, pill: CYAN,
      },
      {
        top: "STEP 4  /  GLOBAL IN-GAME HOTKEYS",
        bot: "GLOBAL HOTKEYS (Ctrl+1–=) + REMOTE DECK  |  ゲーム中も表情切替OK!",
        bg: NAVY, pill: GOLD,
      },
    ];
    const st = stepMeta[stepIdx];
    drawSunburst(960, 540, 24, f * 0.008, st.bg, INK);
    drawHalftoneGrid(f, st.pill, 30, 7.0, 0.24, 1.0, 0.5);

    const pTop = springPop(stepF, 280, 11, 0.42);
    drawComicPill(st.top, 960, 76, {
      bg: st.pill, fg: INK, fontSize: 30, rotDeg: 0, align: "center", scale: pTop,
    });

    const pStage = springPop(stepF, 240, 13, 0.50);

    if (stepIdx === 0) {
      // STEP 1: True 0px Borderless Transparent Desktop Popup with Animated Zero-Crop Scroll Resize!
      ctx.save();
      ctx.translate(960, 526);
      ctx.scale(pStage, pStage);
      const dw = 1520, dh = 740;
      // Stylized Windows 11 Ocean Desktop Wallpaper Frame
      drawRoundRect(-dw * 0.5 + 14, -dh * 0.5 + 14, dw, dh, 24);
      ctx.fillStyle = "rgba(0,0,0,0.48)"; ctx.fill();
      drawRoundRect(-dw * 0.5, -dh * 0.5, dw, dh, 24);
      ctx.save();
      ctx.clip();
      const dGrad = ctx.createLinearGradient(-dw * 0.5, -dh * 0.5, dw * 0.5, dh * 0.5);
      dGrad.addColorStop(0, DARK_A);
      dGrad.addColorStop(0.55, DEEP_BLUE);
      dGrad.addColorStop(1, BLUE_LIT);
      ctx.fillStyle = dGrad;
      ctx.fillRect(-dw * 0.5, -dh * 0.5, dw, dh);

      // Left Stylized Active App / Game Window (cleanly separated from 0px popup on right!)
      drawRoundRect(-dw * 0.5 + 44, -dh * 0.5 + 48, 690, 560, 16);
      ctx.fillStyle = "rgba(13, 21, 52, 0.90)"; ctx.fill();
      ctx.lineWidth = 4; ctx.strokeStyle = "rgba(122,168,255,0.55)"; ctx.stroke();
      // Window titlebar
      ctx.fillStyle = DARK_B;
      ctx.fillRect(-dw * 0.5 + 44, -dh * 0.5 + 48, 690, 48);
      ctx.fillStyle = CREAM;
      ctx.font = `900 20px ${FONT_UI}`;
      ctx.textAlign = "left"; ctx.textBaseline = "middle";
      ctx.fillText("●  ACTIVE GAME / APP WINDOW  (STAYS ABOVE BY DEFAULT)", -dw * 0.5 + 66, -dh * 0.5 + 72);
      // Stylized game HUD bars inside left window
      for (let g = 0; g < 5; g++) {
        const bx = -dw * 0.5 + 84 + g * 124;
        const bh = 90 + Math.abs(Math.sin(f * 0.12 + g * 0.9)) * 180;
        ctx.fillStyle = [CYAN, BLUE, GOLD, AQUA_SOFT][g % 4];
        drawRoundRect(bx, -dh * 0.5 + 468 - bh, 86, bh, 12);
        ctx.fill();
        ctx.lineWidth = 3; ctx.strokeStyle = INK; ctx.stroke();
      }
      ctx.fillStyle = SKY_PALE;
      ctx.font = `900 23px ${FONT_UI}`;
      ctx.fillText("0px BORDER  ·  TRUE ALPHA  ·  STAY UNDER DEFAULT!", -dw * 0.5 + 72, -dh * 0.5 + 548);

      // Windows 11 Desktop Taskbar Strip at Bottom
      ctx.fillStyle = "rgba(9, 15, 38, 0.92)";
      ctx.fillRect(-dw * 0.5, dh * 0.5 - 56, dw, 56);
      for (let t = 0; t < 5; t++) {
        drawRoundRect(-120 + t * 52, dh * 0.5 - 42, 34, 28, 7);
        ctx.fillStyle = t === 2 ? CYAN : "rgba(134,238,255,0.35)";
        ctx.fill();
      }

      // RIGHT-CENTER: REAL TRANSPARENT DEEPSEEK MAID IN 0px BORDERLESS POPUP WITH LIVE SCROLL-WHEEL RESIZE!
      const wheelPhase = Math.sin((stepF / 50) * Math.PI * 2.0);
      const zoomScale = 0.62 + 0.10 * (0.5 + 0.5 * wheelPhase);
      const charImg = getClipFrame(ASSETS.clip_obs_live, stepF * 2, 100);
      drawCharSticker(charImg, 255, 36 - kick * 8, zoomScale, 0, "rgba(0,0,0,0.35)", false);

      // Crisp corner resize brackets framing the zero-crop popup
      const bx0 = 255 - 220 * (zoomScale / 0.68), by0 = -258 * (zoomScale / 0.68);
      const bw = 440 * (zoomScale / 0.68), bh = 550 * (zoomScale / 0.68);
      ctx.strokeStyle = GOLD;
      ctx.lineWidth = 5;
      ctx.setLineDash([14, 10]);
      drawRoundRect(bx0, by0, bw, bh, 18);
      ctx.stroke();
      ctx.setLineDash([]);

      // Right-click menu preview pill stack on far right
      drawRoundRect(520, -225, 224, 265, 14);
      ctx.fillStyle = "rgba(11, 17, 43, 0.94)"; ctx.fill();
      ctx.lineWidth = 3; ctx.strokeStyle = CYAN; ctx.stroke();
      ctx.fillStyle = GOLD;
      ctx.font = `900 18px ${FONT_UI}`;
      ctx.textAlign = "left";
      ctx.fillText("RIGHT-CLICK MENU", 538, -194);
      const menuItems = ["• Stay Under", "  Pin on Top", "  True Alpha", "  Green Screen", "  Click-Through", "  Wheel: Resize"];
      menuItems.forEach((mi, idx) => {
        ctx.fillStyle = idx === 0 ? CYAN : CREAM;
        ctx.font = `700 19px ${FONT_UI}`;
        ctx.fillText(mi, 538, -156 + idx * 34);
      });

      ctx.restore();
      drawRoundRect(-dw * 0.5, -dh * 0.5, dw, dh, 24);
      ctx.lineWidth = 8; ctx.strokeStyle = CYAN; ctx.stroke();
      ctx.restore();

      drawComicPill("SCROLL WHEEL: ZERO-CROP RESIZE", 1225, 168, {
        bg: GOLD, fg: INK, fontSize: 25, padX: 22, padY: 10, rotDeg: -1.6, align: "center", scale: springPop(stepF - 6, 270, 11, 0.42),
      });
    } else if (stepIdx === 1) {
      // STEP 2: 1-Drag True-Alpha OBS Browser Source (Left: Real Studio UI -> Animated Arrow -> Right: OBS True Alpha!)
      const uiImg = ASSETS.clip_streamer_ui[0] || ASSETS.clip_streamer_ui[3];
      const charImg = getClipFrame(ASSETS.clip_obs_live, 100 + stepF * 2, 200);

      // Left Card: Real Finalized Desktop .exe 2-Path Remote Deck (native aspect ratio!)
      if (uiImg) {
        const fitSc = Math.min(820 / uiImg.width, 620 / uiImg.height);
        const lw = uiImg.width * fitSc, lh = uiImg.height * fitSc;
        ctx.save();
        ctx.translate(485, 540 - kick * 5);
        ctx.scale(pStage, pStage);
        drawRoundRect(-lw * 0.5 + 12, -lh * 0.5 + 12, lw, lh, 20);
        ctx.fillStyle = "rgba(0,0,0,0.50)"; ctx.fill();
        drawRoundRect(-lw * 0.5, -lh * 0.5, lw, lh, 20);
        ctx.save(); ctx.clip();
        ctx.drawImage(uiImg, -lw * 0.5, -lh * 0.5, lw, lh);
        ctx.restore();
        drawRoundRect(-lw * 0.5, -lh * 0.5, lw, lh, 20);
        ctx.lineWidth = 7; ctx.strokeStyle = CREAM; ctx.stroke();
        ctx.restore();
      }

      // Right Card: Live OBS Browser Source with Checkerboard True Alpha!
      ctx.save();
      ctx.translate(1415, 540 - kick * 5);
      ctx.scale(pStage, pStage);
      const rw = 760, rh = 585;
      drawRoundRect(-rw * 0.5 + 12, -rh * 0.5 + 12, rw, rh, 22);
      ctx.fillStyle = "rgba(0,0,0,0.52)"; ctx.fill();
      drawRoundRect(-rw * 0.5, -rh * 0.5, rw, rh, 22);
      ctx.save(); ctx.clip();
      drawAlphaChecker(-rw * 0.5, -rh * 0.5, rw, rh, 28);
      // OBS Source Header Strip
      ctx.fillStyle = DARK_BG;
      ctx.fillRect(-rw * 0.5, -rh * 0.5, rw, 52);
      ctx.fillStyle = CYAN;
      ctx.fillRect(-rw * 0.5, -rh * 0.5 + 52, rw, 3);
      ctx.fillStyle = CREAM;
      ctx.font = `900 21px ${FONT_UI}`;
      ctx.textAlign = "left"; ctx.textBaseline = "middle";
      ctx.fillText("●  OBS BROWSER SOURCE  —  http://127.0.0.1:49210/obs", -rw * 0.5 + 22, -rh * 0.5 + 26);
      // Real Transparent Live2D Character over Checkerboard!
      drawCharSticker(charImg, 0, 62 - kick * 6, 0.68, 0, null, false);
      ctx.restore();
      drawRoundRect(-rw * 0.5, -rh * 0.5, rw, rh, 22);
      ctx.lineWidth = 8; ctx.strokeStyle = CYAN; ctx.stroke();
      ctx.restore();

      // Animated Drag Pill Bridging Left -> Right!
      const dragT = easeOutCubic(clamp((stepF - 4) / 28, 0, 1));
      const dragX = lerp(790, 965, dragT);
      drawComicPill("1-DRAG ►", dragX, 540, {
        bg: GOLD, fg: INK, fontSize: 32, padX: 24, padY: 14, rotDeg: -3, align: "center", scale: springPop(stepF - 4, 290, 11, 0.42),
      });
      drawComicPill("TRUE ALPHA · ZERO CHROMA KEY!", 1415, 198, {
        bg: CYAN, fg: INK, fontSize: 25, padX: 22, padY: 10, rotDeg: 1.2, align: "center", scale: springPop(stepF - 10, 270, 11, 0.42),
      });
      drawComicPill("WORKS WHILE MINIMIZED / GAMING", 1415, 858, {
        bg: NAVY, fg: GOLD, border: CYAN, fontSize: 23, padX: 20, padY: 10, rotDeg: -0.8, align: "center", scale: springPop(stepF - 16, 260, 12, 0.42),
      });
    } else if (stepIdx === 2) {
      // STEP 3: Real Track Setup Drawer (native aspect ratio, HiDPI crisp VTS Port 8001 + 6ms Webcam + Live Meters!)
      const uiImg = ASSETS.clip_streamer_ui[2] || ASSETS.clip_streamer_ui[0];
      if (uiImg) {
        const fitSc = Math.min(1320 / uiImg.width, 645 / uiImg.height);
        const ww = uiImg.width * fitSc, wh = uiImg.height * fitSc;
        const sc = (0.97 + easeOutCubic(stepF / 50) * 0.04) * pStage;
        ctx.save();
        ctx.translate(960, 566 - kick * 6);
        ctx.scale(sc, sc);
        drawRoundRect(-ww * 0.5 + 14, -wh * 0.5 + 14, ww, wh, 22);
        ctx.fillStyle = "rgba(0,0,0,0.55)"; ctx.fill();
        drawRoundRect(-ww * 0.5, -wh * 0.5, ww, wh, 22);
        ctx.save(); ctx.clip();
        ctx.drawImage(uiImg, -ww * 0.5, -wh * 0.5, ww, wh);
        ctx.restore();
        drawRoundRect(-ww * 0.5, -wh * 0.5, ww, wh, 22);
        ctx.lineWidth = 8; ctx.strokeStyle = CYAN; ctx.stroke();
        ctx.restore();
      }
      drawComicPill("6ms CPU WEBCAM", 455, 182, {
        bg: GOLD, fg: INK, fontSize: 25, padX: 22, padY: 10, rotDeg: -2.0, align: "center", scale: springPop(stepF - 6, 270, 11, 0.42),
      });
      drawComicPill("VTS / iPHONE FACEID (PORT 8001)", 1410, 182, {
        bg: CYAN, fg: INK, fontSize: 25, padX: 22, padY: 10, rotDeg: 1.8, align: "center", scale: springPop(stepF - 12, 270, 11, 0.42),
      });
    } else {
      // STEP 4: Real Finalized Desktop Remote Deck with Global In-Game Hotkeys (Ctrl+1–=) & 0% GPU Auto-Pause!
      const uiImg = ASSETS.clip_streamer_ui[4] || ASSETS.clip_streamer_ui[1] || ASSETS.clip_streamer_ui[0];
      if (uiImg) {
        const fitSc = Math.min(1320 / uiImg.width, 645 / uiImg.height);
        const ww = uiImg.width * fitSc, wh = uiImg.height * fitSc;
        const sc = (0.97 + easeOutCubic(stepF / 50) * 0.04) * pStage;
        ctx.save();
        ctx.translate(960, 566 - kick * 6);
        ctx.scale(sc, sc);
        drawRoundRect(-ww * 0.5 + 14, -wh * 0.5 + 14, ww, wh, 22);
        ctx.fillStyle = "rgba(0,0,0,0.55)"; ctx.fill();
        drawRoundRect(-ww * 0.5, -wh * 0.5, ww, wh, 22);
        ctx.save(); ctx.clip();
        ctx.drawImage(uiImg, -ww * 0.5, -wh * 0.5, ww, wh);
        ctx.restore();
        drawRoundRect(-ww * 0.5, -wh * 0.5, ww, wh, 22);
        ctx.lineWidth = 8; ctx.strokeStyle = GOLD; ctx.stroke();
        ctx.restore();
      }
      drawComicPill("[ Ctrl + 1–= ] GLOBAL IN-GAME", 485, 182, {
        bg: GOLD, fg: INK, fontSize: 25, padX: 22, padY: 10, rotDeg: -1.8, align: "center", scale: springPop(stepF - 6, 270, 11, 0.42),
      });
      drawComicPill("0% GPU AUTO-PAUSE DECK", 1425, 182, {
        bg: AQUA_SOFT, fg: INK, fontSize: 25, padX: 22, padY: 10, rotDeg: 1.8, align: "center", scale: springPop(stepF - 12, 270, 11, 0.42),
      });
    }

    const pBot = springPop(stepF - 4, 260, 11, 0.44);
    drawComicPill(st.bot, 960, 978, {
      bg: CREAM, fg: INK, fontSize: 30, padX: 26, rotDeg: -0.6, align: "center", scale: pBot,
    });

    drawImpactFlash(stepF);
  }

  // SCENE 7 (1300..1499, Bars 13-14): LIVE ON OBS STREAMING DESK (DeepSeek Ocean-Theme Broadcast!)
  function renderScene7(f) {
    const lf = f - 1300;
    const kick = beatKick(f);
    const grad = ctx.createLinearGradient(0, 0, W, H);
    grad.addColorStop(0, DARK_BG);
    grad.addColorStop(0.55, NAVY);
    grad.addColorStop(1, DEEP_BLUE);
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, W, H);
    drawHalftoneGrid(f, CYAN, 34, 6.2, 0.22, 0.6, 0.4);

    // Top OBS Studio Status Bar
    ctx.fillStyle = DARK_BG;
    ctx.fillRect(0, 0, W, 74);
    ctx.fillStyle = CYAN;
    ctx.fillRect(0, 74, W, 4);
    ctx.beginPath();
    ctx.arc(54, 37, 13 + kick * 3, 0, Math.PI * 2);
    ctx.fillStyle = "#FF4060"; ctx.fill();
    ctx.fillStyle = CREAM;
    ctx.font = `900 28px ${FONT_UI}`;
    ctx.textAlign = "left"; ctx.textBaseline = "middle";
    ctx.fillText("LIVE  ·  OBS STUDIO  ·  1920×1080  60 FPS", 82, 38);
    const viewers = 1280 + Math.floor(lf * 1.4);
    drawComicPill(`● ${viewers.toLocaleString()} WATCHING`, 1885, 37, {
      bg: BLUE, fg: CREAM, fontSize: 22, padX: 18, padY: 8, rotDeg: 0, align: "right", shadowOff: 4, radius: 12,
    });

    // Left: DeepSeek Ocean-Cobalt Stylized Anime Stream Screen!
    ctx.save();
    drawRoundRect(56, 114, 1180, 680, 24);
    const g2 = ctx.createLinearGradient(56, 114, 1236, 794);
    g2.addColorStop(0, OBS_A);
    g2.addColorStop(0.55, OBS_B);
    g2.addColorStop(1, OBS_C);
    ctx.fillStyle = g2; ctx.fill();
    ctx.save(); ctx.clip();
    drawHalftoneGrid(f, CREAM, 28, 6.5, 0.20, 1.4, -0.6);
    for (let b = 0; b < 22; b++) {
      const bh = 60 + Math.abs(Math.sin(f * 0.14 + b * 0.65)) * 220 * (0.7 + kick * 0.4);
      ctx.fillStyle = [CREAM, CYAN, GOLD, PERIWINKLE][b % 4];
      drawRoundRect(110 + b * 49, 760 - bh, 34, bh, 10);
      ctx.fill();
      ctx.lineWidth = 4; ctx.strokeStyle = INK; ctx.stroke();
    }
    drawComicPill(LIVE_TITLE, 104, 194, {
      bg: GOLD, fg: INK, fontSize: 34, rotDeg: -1.2,
    });
    drawComicPill("1-DRAG TRUE ALPHA OBS • ZERO CHROMA KEY!", 104, 286, {
      bg: CREAM, fg: INK, fontSize: 28, rotDeg: 1.0,
    });
    ctx.restore();
    drawRoundRect(56, 114, 1180, 680, 24);
    ctx.lineWidth = 7; ctx.strokeStyle = CYAN; ctx.stroke();
    ctx.restore();

    // Animated Live Viewer Chat Box (Bottom-Left — crisp BMP glyphs only, zero broken color emojis!)
    ctx.save();
    drawRoundRect(56, 822, 1180, 212, 20);
    ctx.fillStyle = "rgba(11, 17, 43, 0.92)"; ctx.fill();
    ctx.lineWidth = 5; ctx.strokeStyle = "rgba(56,222,255,0.55)"; ctx.stroke();
    const chats = [
      { u: "MochiVT",  c: GOLD,       msg: "OMG the 5-channel jelly eyes are SO smooth!!" },
      { u: "ゆきみ",   c: CYAN,       msg: "透過OBSきれいすぎる！！髪の揺れが神！" },
      { u: "小鲸鱼",   c: AQUA_SOFT,  msg: "口型同步好跟手！Ctrl+1 开心表情太可爱了！" },
      { u: "하늘별",   c: PERIWINKLE, msg: "VTube Studio 브리지 연동 바로 되네요 최고!!" },
    ];
    chats.forEach((ch, idx) => {
      const pop = springPop(lf - idx * 22, 250, 12, 0.45);
      if (pop <= 0.02) return;
      const cy = 858 + idx * 45;
      ctx.save();
      ctx.globalAlpha = clamp(pop, 0, 1);
      ctx.font = `900 24px ${FONT_CJK}`;
      ctx.fillStyle = ch.c;
      ctx.fillText(`${ch.u}:`, 86 + (1 - pop) * 40, cy);
      const uw = ctx.measureText(`${ch.u}: `).width;
      ctx.fillStyle = CREAM;
      ctx.fillText(ch.msg, 86 + uw + (1 - pop) * 40, cy);
      ctx.restore();
    });
    ctx.restore();

    // RIGHT SIDE: REAL TRANSPARENT DEEPSEEK MAID STREAMING LIVE OVER THE OBS CANVAS!
    const charImg = getClipFrame(ASSETS.clip_obs_live, lf, 200);
    const pC = springPop(lf, 210, 12, 0.48);
    drawCharSticker(charImg, 1550, 645 - kick * 10, (1.02 + kick * 0.025) * clamp(pC, 0.01, 1.3), 0, "rgba(0,0,0,0.45)", true);

    if (lf >= 100 && lf <= 165) {
      const hp = springPop(lf - 100, 290, 11, 0.40);
      drawComicPill("[ Ctrl + 1 ]  HAPPY (^ ^)!", 1535, 138, {
        bg: GOLD, fg: INK, fontSize: 30, rotDeg: -2, align: "center", scale: hp,
      });
    } else {
      drawComicPill("6ms WEBCAM / VTS / FACEID", 1535, 138, {
        bg: CYAN, fg: INK, fontSize: 25, rotDeg: 1.5, align: "center", scale: springPop(lf - 15, 250, 12, 0.45),
      });
    }

    drawImpactFlash(lf);
  }

  // SCENE 8 (1500..1799, Bars 15-17): 4 LANGUAGES + 4K 29-LAYER PSD + GRAND FINALE (100% Honest No-.moc3!)
  function renderScene8(f) {
    const lf = f - 1500;
    const kick = beatKick(f);
    const isFinale = lf >= 200;
    const finF = Math.max(0, lf - 200);

    drawSunburst(1340, 540, 26, f * 0.011, isFinale ? BLUE : DEEP_BLUE, isFinale ? BLUE_LIT : BLUE);
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(0, 0); ctx.lineTo(1065, 0); ctx.lineTo(935, H); ctx.lineTo(0, H); ctx.closePath();
    ctx.fillStyle = CREAM; ctx.fill();
    ctx.lineWidth = 10; ctx.strokeStyle = INK; ctx.stroke();
    ctx.restore();
    drawHalftoneGrid(f, CYAN, 28, 7.8, 0.36, 1.1, 0.7, (x) => clamp((x - 890) / 500, 0, 1));
    drawHalftoneGrid(f, PERIWINKLE, 34, 5.8, 0.28, -0.8, 0.5, (x) => clamp((970 - x) / 600, 0, 1));
    drawSpeedlines(1390, 540, f, "rgba(255,255,255,0.42)", 34, 340);

    const charImg = getClipFrame(ASSETS.clip_finale, lf, 300);
    const cScale = (isFinale ? 1.12 : 1.04) + kick * 0.035;
    drawCharSticker(charImg, 1410, 575 - kick * 14, cScale, Math.sin(f * 0.06) * 2.0, "rgba(18,26,66,0.44)", true);

    if (!isFinale) {
      drawBigComicTitle("4 LANGUAGES", 84, 175, {
        fontSize: 102, fill: BLUE, shadowCol: CYAN, rotDeg: -2, scaleX: springPop(lf, 260, 11, 0.45), scaleY: springPop(lf, 260, 11, 0.45),
      });

      const langs = [
        { txt: "ENGLISH", bg: CYAN,       fg: INK,   x: 90,  y: 315, d: 6 },
        { txt: "日本語",  bg: BLUE,       fg: CREAM, x: 368, y: 310, d: 18 },
        { txt: "中文",    bg: GOLD,       fg: INK,   x: 618, y: 318, d: 30 },
        { txt: "한국어",  bg: NAVY,       fg: CYAN,  x: 90,  y: 420, d: 42 },
      ];
      langs.forEach((l, i) => {
        const sp = springPop(lf - l.d, 280, 11, 0.42);
        drawComicPill(l.txt, l.x, l.y, {
          bg: l.bg, fg: l.fg, fontSize: 38, padX: 30, padY: 14, rotDeg: (i % 2 === 0 ? -2.5 : 2.5), scale: sp,
        });
      });

      const psdPop = springPop(lf - 50, 230, 12, 0.48);
      drawComicPill(`4K ${LAYER_COUNT}-LAYER .PSD INCLUDED (Procreate / CSP / Rig-Ready)`, 84, 552, {
        bg: INK, fg: GOLD, border: INK, fontSize: 25, padX: 24, rotDeg: -1, scale: psdPop,
      });

      const parts = [
        { key: "bangs_center",   label: "Bangs" },
        { key: "eye_l_iris",     label: "Jelly Iris" },
        { key: "extra_headband", label: HEADWEAR_LABEL },
        { key: "body",           label: "4K Outfit" },
      ];
      parts.forEach((pt, idx) => {
        const im = ASSETS.psd_thumbs[pt.key];
        const cp = springPop(lf - 56 - idx * 6, 250, 11, 0.44);
        if (!im || cp <= 0.02) return;
        const cx = 182 + idx * 206;
        const cy = 782 - (idx % 2) * 24 - kick * 8;
        ctx.save();
        ctx.translate(cx, cy);
        ctx.rotate(((idx - 1.5) * 4.2 * Math.PI) / 180);
        ctx.scale(cp, cp);
        drawRoundRect(-84 + 8, -112 + 8, 168, 224, 18);
        ctx.fillStyle = INK; ctx.fill();
        drawRoundRect(-84, -112, 168, 224, 18);
        ctx.fillStyle = SKY_PALE; ctx.fill();
        ctx.lineWidth = 5; ctx.strokeStyle = INK; ctx.stroke();
        const sc = Math.min(144 / im.width, 158 / im.height);
        ctx.drawImage(im, -im.width * sc * 0.5, -im.height * sc * 0.5 - 12, im.width * sc, im.height * sc);
        // Clean bottom label ribbon inside card
        ctx.fillStyle = NAVY;
        drawRoundRect(-72, 74, 144, 28, 8);
        ctx.fill();
        ctx.fillStyle = CREAM;
        ctx.font = `900 17px ${FONT_UI}`;
        ctx.textAlign = "center"; ctx.textBaseline = "middle";
        ctx.fillText(pt.label, 0, 88);
        ctx.restore();
      });
    } else {
      const p1 = springPop(finF, 260, 10.5, 0.42);
      const p2 = springPop(finF - 6, 260, 10.5, 0.42);
      const p3 = springPop(finF - 14, 250, 11, 0.44);
      const p4 = springPop(finF - 24, 250, 11, 0.44);

      drawComicPill("ALL-IN-ONE BOOTH VTUBER PACKAGE", 84, 168, {
        bg: GOLD, fg: INK, fontSize: 28, rotDeg: -2, scale: p1,
      });
      drawBigComicTitle(TITLE_TOP, 80, 314, {
        fontSize: 132, fill: BLUE, shadowCol: CYAN, rotDeg: -2.5, scaleX: p1, scaleY: p1,
      });
      drawBigComicTitle(TITLE_BOTTOM, 94, 446, {
        fontSize: 144, fill: CYAN, shadowCol: NAVY, rotDeg: -1.5, scaleX: p2, scaleY: p2,
      });
      drawComicPill(`WINDOWS .EXE (ZERO ADMIN) + 4K .HTML + ${LAYER_COUNT}-LAYER .PSD`, 84, 592, {
        bg: NAVY, fg: CREAM, fontSize: 24, padX: 22, rotDeg: 0.9, scale: p3,
      });
      drawComicPill("※ NO .MOC3 (.moc3なし) · 1-DRAG OBS · VTS LINK", 84, 688, {
        bg: SKY_PALE, fg: INK, fontSize: 24, padX: 22, rotDeg: -0.9, scale: p3,
      });
      drawComicPill("STREAM TODAY! · EN / 日本語 / 中文 / 한국어", 84, 826, {
        bg: GOLD, fg: INK, fontSize: 31, padX: 28, padY: 16, rotDeg: -1.8, scale: p4 * (1 + kick * 0.055),
      });

      for (let k = 0; k < 18; k++) {
        const ang = (k / 18) * Math.PI * 2 + finF * 0.02;
        const rad = 120 + (finF * 11 + k * 75) % 980;
        const sx = 1405 + Math.cos(ang) * rad;
        const sy = 540 + Math.sin(ang) * rad * 0.65;
        drawSparkle4(sx, sy, 18 + (k % 3) * 8, ang * 2, [GOLD, CYAN, CREAM, AQUA_SOFT][k % 4]);
      }
      drawImpactFlash(finF);
    }

    drawFloatingDecor(f, [CYAN, GOLD, BLUE, CREAM]);
    if (!isFinale) drawImpactFlash(lf);
  }

  // =========================================================================
  // Master Deterministic Frame Dispatcher (0 .. 1799)
  // =========================================================================
  const CUT_FRAMES = [200, 400, 600, 900, 1100, 1300, 1500];

  window.__renderShowcaseFrame = (frame) => {
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    if (frame < 200) renderScene1(frame);
    else if (frame < 400) renderScene2(frame);
    else if (frame < 600) renderScene3(frame);
    else if (frame < 900) renderScene4(frame);
    else if (frame < 1100) renderScene5(frame);
    else if (frame < 1300) renderScene6(frame);
    else if (frame < 1500) renderScene7(frame);
    else renderScene8(frame);

    // Diagonal Ben-Day halftone wipes sweeping right across major cuts!
    for (const cf of CUT_FRAMES) {
      const dt = frame - cf;
      if (dt >= -9 && dt <= 9) {
        const prog = (dt + 9) / 18.0;
        drawHalftoneWipe(prog, cf % 400 === 0 ? BLUE : INK);
      }
    }

    drawBottomBeatBar(frame);
    return true;
  };
})();
</script>
</body>
</html>
"""


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def _start_asset_server(clips_dir: Path, showcase_cfg: dict | None = None) -> tuple[http.server.ThreadingHTTPServer, int]:
    cfg_json = json.dumps(showcase_cfg or {}, ensure_ascii=False)
    html_out = COMPOSER_HTML.replace("/*__SHOWCASE_CFG__*/ {}", cfg_json, 1)
    (clips_dir / "composer.html").write_text(html_out, encoding="utf-8")
    handler = functools.partial(_QuietHandler, directory=str(clips_dir))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, port


def render_showcase_video(
    clips_dir: Path,
    bgm_wav: Path,
    out_mp4: Path,
    storyboard_png: Path | None = None,
    showcase_cfg: dict | None = None,
) -> Path:
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    srv, port = _start_asset_server(clips_dir, showcase_cfg=showcase_cfg)
    t0 = time.time()

    # Launch FFmpeg 8.1 receiving 1920x1080 MJPEG frames @ 60fps on stdin + stereo WAV audio!
    # Write stderr to a log file (never PIPE) to prevent OS pipe buffer deadlocks on Windows.
    ffmpeg_log_path = out_mp4.with_suffix(".ffmpeg.log")
    ffmpeg_cmd = [
        "ffmpeg", "-y", "-loglevel", "warning",
        "-f", "image2pipe", "-vcodec", "mjpeg", "-framerate", str(FPS), "-i", "-",
        "-i", str(bgm_wav),
        "-vf", "format=yuv420p",
        "-c:v", "libx264", "-preset", "medium", "-crf", "17",
        "-pix_fmt", "yuv420p", "-color_range", "tv", "-movflags", "+faststart",
        "-c:a", "aac", "-b:a", "320k", "-ar", "48000",
        "-shortest",
        str(out_mp4),
    ]
    ffmpeg_log = open(ffmpeg_log_path, "wb")
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stderr=ffmpeg_log)
    assert proc.stdin is not None

    # 16 key frames (4x4 grid) covering ALL 8 scenes + all 4 steps of Scene 6 for visual QA!
    qa_sample_frames = {
        135, 290, 475, 625,
        675, 725, 875, 1030,
        1125, 1175, 1225, 1275,
        1375, 1425, 1635, 1755,
    }
    qa_images: list[tuple[int, bytes]] = []

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})
            page.goto(f"http://127.0.0.1:{port}/composer.html", wait_until="domcontentloaded")
            loaded = page.evaluate("() => window.__preloadAll()")
            print(f"[render] Preloaded {loaded['loaded']} clip/layer assets in {time.time() - t0:.1f}s", flush=True)

            for frame in range(TOTAL_FRAMES):
                page.evaluate("(f) => window.__renderShowcaseFrame(f)", frame)
                jpg_bytes = page.screenshot(type="jpeg", quality=93)
                proc.stdin.write(jpg_bytes)
                if frame in qa_sample_frames:
                    qa_images.append((frame, jpg_bytes))
                if (frame + 1) % 300 == 0 or frame == TOTAL_FRAMES - 1:
                    elapsed = time.time() - t0
                    print(f"[render] {frame + 1}/{TOTAL_FRAMES} frames ({(frame + 1) / TOTAL_FRAMES * 100:.0f}%, {elapsed:.1f}s)", flush=True)

            browser.close()
    finally:
        try:
            proc.stdin.close()
        except Exception:
            pass
        ret = proc.wait()
        ffmpeg_log.close()
        srv.shutdown()
        err_txt = ffmpeg_log_path.read_text(encoding="utf-8", errors="replace") if ffmpeg_log_path.exists() else ""
        try:
            ffmpeg_log_path.unlink(missing_ok=True)
        except Exception:
            pass
        if ret != 0:
            raise RuntimeError(f"FFmpeg failed (code {ret}):\n{err_txt[-2000:]}")

    print(f"Rendered 1080p60 showcase video -> {out_mp4} ({out_mp4.stat().st_size / (1024*1024):.2f} MB in {time.time() - t0:.1f}s)", flush=True)

    # Build 4x4 (16-frame) Storyboard Visual QA Contact Sheet
    if storyboard_png and qa_images:
        import io
        cols, rows = 4, 4
        tw, th = 480, 270
        grid = Image.new("RGB", (cols * tw, rows * th), (19, 26, 58))
        for idx, (fidx, raw) in enumerate(sorted(qa_images)[: cols * rows]):
            im = Image.open(io.BytesIO(raw)).resize((tw, th), Image.Resampling.LANCZOS)
            grid.paste(im, ((idx % cols) * tw, (idx // cols) * th))
        storyboard_png.parent.mkdir(parents=True, exist_ok=True)
        grid.save(storyboard_png, quality=92)
        print(f"Saved 4x4 storyboard QA sheet -> {storyboard_png}")

    return out_mp4


def main() -> None:
    ap = argparse.ArgumentParser(description="Render 1080p60 Halftone Genki Anime Showcase Video")
    ap.add_argument("--clips", default=r"C:\Users\user\.gemini\antigravity\brain\65cceee5-1bcb-4348-9f57-fd8c5c40e202\scratch\showcase_assets\clips")
    ap.add_argument("--bgm", default=r"C:\Users\user\.gemini\antigravity\brain\65cceee5-1bcb-4348-9f57-fd8c5c40e202\scratch\showcase_assets\bgm_genki_144bpm.wav")
    ap.add_argument("--out", default="projects/deepseek_whale_maid/export/DeepSeekMaid_BOOTH_Showcase/DeepSeekMaid_Showcase_1080p60.mp4")
    ap.add_argument("--storyboard", default=r"C:\Users\user\.gemini\antigravity\brain\65cceee5-1bcb-4348-9f57-fd8c5c40e202\scratch\showcase_qa\storyboard_grid.png")
    ap.add_argument("--title-top", default="DEEPSEEK", help="Primary comic title line 1")
    ap.add_argument("--title-bottom", default="MAID", help="Primary comic title line 2")
    ap.add_argument("--live-title", default=None, help="Simulated OBS stream banner title")
    ap.add_argument("--layer-count", type=int, default=29, help="PSD layer count for end-card pills")
    ap.add_argument("--headwear-label", default="Headband", help="PSD card 3 label")
    ap.add_argument("--palette-json", default=None, help="Optional JSON file overriding character video palette")
    args = ap.parse_args()

    palette = json.loads(Path(args.palette_json).read_text(encoding="utf-8")) if args.palette_json else {}
    showcase_cfg = {
        "titleTop": args.title_top,
        "titleBottom": args.title_bottom,
        "titleBottomHero": f"{args.title_bottom}!",
        "liveTitle": args.live_title or f"LIVE // {args.title_top} {args.title_bottom} DEBUT STREAM!",
        "layerCount": args.layer_count,
        "headwearLabel": args.headwear_label,
        "palette": palette,
    }
    render_showcase_video(Path(args.clips), Path(args.bgm), Path(args.out), Path(args.storyboard), showcase_cfg=showcase_cfg)


if __name__ == "__main__":
    main()
