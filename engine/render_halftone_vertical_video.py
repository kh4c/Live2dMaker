"""
Live2dMaker — 9:16 Vertical (1080x1920 @ 60fps) Pop-Comic Anime Halftone Reels Renderer.

Designed for energetic pop-anime VTuber models like DeepSeekMaid (pure Ocean Sapphire,
Electric Whale-Aqua, Crisp Lace-White, and Deep Whale-Navy — ZERO yellow, ZERO emojis),
with native Instagram Reels / YouTube Shorts / TikTok safe-zone layout, rotating radial
sunbursts, animated Ben-Day halftone matrices, comic speedlines, diagonal halftone wipes,
and real Flow Music beat + 22-band FFT spectrum sync.
"""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

WIDTH = 1080
HEIGHT = 1920
FPS = 60
DEFAULT_TOTAL_FRAMES = 1800

EMOJI_RE = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0E\uFE0F\u200D\u2B50\u2B55\u231A-\u23FA]")

COMPOSER_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<title>Live2dMaker Vertical 9:16 Anime Halftone Reels</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body {
    width: 1080px;
    height: 1920px;
    overflow: hidden;
    background: #172352;
    font-family: "Bahnschrift", "Yu Gothic", "Microsoft YaHei", "Malgun Gothic", sans-serif;
  }
  canvas#stage {
    width: 1080px;
    height: 1920px;
    display: block;
  }
</style>
</head>
<body>
<canvas id="stage" width="1080" height="1920"></canvas>
<script>
(() => {
  "use strict";

  const W = 1080, H = 1920, FPS = 60;
  const CFG = /*__HT_VERT_CFG__*/ {};
  const TOTAL_FRAMES = Number(CFG.totalFrames || 2000);
  const BPM = Number(CFG.bpm || 144.0);
  const BEAT_F = (FPS * 60.0) / BPM;
  const BAR_F = BEAT_F * 4.0;
  const IS_20BAR = TOTAL_FRAMES >= Math.round(19.5 * BAR_F);
  const S1 = 0;
  const S2 = Math.round(2 * BAR_F);
  const S3 = Math.round(4 * BAR_F);
  const S4 = Math.round(6 * BAR_F);
  const S5 = Math.round(9 * BAR_F);
  const S6 = Math.round(11 * BAR_F);
  const S7 = Math.round(13 * BAR_F);
  const S8 = Math.round((IS_20BAR ? 16 : 15) * BAR_F);
  const D1 = S2 - S1, D2 = S3 - S2, D3 = S4 - S3, D4 = S5 - S4;
  const D5 = S6 - S5, D6 = S7 - S6, D7 = S8 - S7, D8 = TOTAL_FRAMES - S8;
  const S8_SPLIT = Math.round((IS_20BAR ? 2 : 1) * BAR_F);
  const PAL = CFG.palette || {};
  let AUDIO_MAP = null;

  // DeepSeekMaid Pure Sapphire / Whale-Aqua / Crisp White / Whale-Navy Palette (ZERO yellow!)
  const INK        = PAL.ink        || "#172352";
  const NAVY       = PAL.navy       || "#22357E";
  const DEEP_BLUE  = PAL.deep_blue  || "#2342A8";
  const BLUE       = PAL.blue       || "#2B62F6";
  const BLUE_LIT   = PAL.blue_lit   || "#4A86FF";
  const PERIWINKLE = PAL.periwinkle || "#85B4FF";
  const CYAN       = PAL.cyan       || "#38DEFF";
  const AQUA_SOFT  = PAL.aqua_soft  || "#96F2FF";
  const SKY        = PAL.sky        || "#E0F2FF";
  const CREAM      = PAL.cream      || "#FAFDFF";
  const WHITE      = "#FFFFFF";
  const BLUSH      = PAL.blush      || "#FF85BC";

  const TITLE_TOP  = CFG.titleTop      || "DEEPSEEK";
  const TITLE_BOT  = CFG.titleBottom   || "MAID";
  const TITLE_EN   = `${TITLE_TOP} ${TITLE_BOT}`.trim();
  const TITLE_JP   = CFG.titleJp       || "深海クジラメイド";
  const SUB_JP     = CFG.subJp         || "Live2Dモデル";
  const LIVE_TITLE = CFG.liveTitle     || "LIVE // DEEPSEEK MAID DEBUT";
  const LAYER_CNT  = CFG.layerCount    || 29;
  const HW_LABEL   = CFG.headwearLabel || "Maid Headband";
  const LOGO_PATH  = CFG.logoPath ? new Path2D(CFG.logoPath) : null;
  const LOGO_COLOR = CFG.logoColor     || "#4D6BFE";

  const FONT_EN  = '"Impact", "Arial Black", "Bahnschrift", sans-serif';
  const FONT_UI  = '"Bahnschrift", "Segoe UI", "Yu Gothic", "Microsoft YaHei", "Malgun Gothic", sans-serif';
  const FONT_JP  = '"Yu Gothic", "Yu Gothic UI", "Microsoft YaHei", "Malgun Gothic", sans-serif';
  const FONT_MON = '"Consolas", "Bahnschrift", monospace';

  const canvas = document.getElementById("stage");
  const ctx = canvas.getContext("2d", { alpha: false });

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
      im.onerror = () => reject(new Error("Failed to load " + url));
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
        tasks.push(loadImg(`/${info.dir}/${String(i).padStart(4, "0")}.${ext}`).then(im => { ASSETS[name][idx] = im; }));
      }
    }
    for (const part of (manifest.psd_thumbs || [])) {
      tasks.push(loadImg(`/psd_thumbs/${part}.webp`).then(im => { ASSETS.psd_thumbs[part] = im; }).catch(() => {}));
    }
    if (CFG.hasAudioMap) {
      tasks.push(fetch("/audio_reactive.json").then(r => r.json()).then(d => { AUDIO_MAP = d; }).catch(() => {}));
    }
    await Promise.all(tasks);
    return { loaded: tasks.length, hasAudio: !!AUDIO_MAP };
  };

  // =========================================================================
  // Deterministic Easing, Spring Physics & Real Audio Beat Sync
  // =========================================================================
  function clamp(v, lo, hi) { return v < lo ? lo : v > hi ? hi : v; }
  function springPop(lf, stiffness = 240, damping = 11.5, mass = 0.46) {
    if (lf < 0) return 0;
    const t = lf / FPS;
    const w0 = Math.sqrt(stiffness / mass);
    const zeta = damping / (2 * Math.sqrt(stiffness * mass));
    if (zeta < 1) {
      const wd = w0 * Math.sqrt(1 - zeta * zeta);
      return 1 - Math.exp(-zeta * w0 * t) * (Math.cos(wd * t) + (zeta * w0 / wd) * Math.sin(wd * t));
    }
    return 1 - Math.exp(-w0 * t) * (1 + w0 * t);
  }
  function beatKick(frame, decay = 7.4) {
    const phase = (frame % BEAT_F) / BEAT_F;
    const gridKick = Math.exp(-phase * decay);
    if (AUDIO_MAP && AUDIO_MAP.kick && AUDIO_MAP.kick[frame] !== undefined) {
      return clamp(gridKick * 0.42 + AUDIO_MAP.kick[frame] * 0.72, 0, 1.15);
    }
    return gridKick;
  }
  function audioRms(frame) {
    if (AUDIO_MAP && AUDIO_MAP.rms && AUDIO_MAP.rms[frame] !== undefined) return AUDIO_MAP.rms[frame];
    return 0.55 + 0.35 * beatKick(frame, 6.0);
  }
  function audioBand(frame, idx) {
    if (AUDIO_MAP && AUDIO_MAP.bands && AUDIO_MAP.bands[frame]) return AUDIO_MAP.bands[frame][idx] ?? 0.2;
    return 0.25 + 0.65 * Math.abs(Math.sin(frame * 0.14 + idx * 0.65));
  }
  function getClipFrame(arr, lf, totalDur) {
    if (!arr || !arr.length) return null;
    const u = clamp(lf / Math.max(1, totalDur - 1), 0, 1);
    return arr[Math.min(arr.length - 1, Math.floor(u * (arr.length - 0.001)))];
  }

  // =========================================================================
  // Stylized Ocean-Anime Pop-Comic Halftone Drawing Primitives (ZERO Yellow!)
  // =========================================================================
  function roundRectPath(x, y, w, h, r) {
    r = Math.min(r, w * 0.5, h * 0.5);
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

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

  function drawHalftoneGrid(frame, color, spacing = 30, maxR = 7.4, alpha = 0.24, driftX = 0.85, driftY = 0.60, maskFn = null) {
    const kick = beatKick(frame, 7.6);
    const ox = ((frame * driftX) % spacing + spacing) % spacing;
    const oy = ((frame * driftY) % spacing + spacing) % spacing;
    ctx.save();
    ctx.fillStyle = color;
    ctx.globalAlpha = alpha;
    for (let y = -spacing; y < H + spacing; y += spacing) {
      const shift = (Math.round(y / spacing) % 2 === 0) ? 0 : spacing * 0.5;
      for (let x = -spacing; x < W + spacing; x += spacing) {
        const px = x + ox + shift;
        const py = y + oy;
        const m = maskFn ? maskFn(px, py) : 1.0;
        if (m <= 0.04) continue;
        const r = maxR * m * (0.95 + kick * 0.28);
        ctx.beginPath();
        ctx.arc(px, py, r, 0, Math.PI * 2);
        ctx.fill();
      }
    }
    ctx.restore();
  }

  function drawSpeedlines(cx, cy, frame, color = "rgba(255,255,255,0.34)", count = 30, innerR = 320) {
    const step12 = Math.floor(frame / 5);
    ctx.save();
    ctx.translate(cx, cy);
    ctx.fillStyle = color;
    for (let i = 0; i < count; i++) {
      const seed = Math.sin((i + 1) * 78.233 + step12 * 19.19) * 43758.5453;
      const frac = seed - Math.floor(seed);
      const ang = (i / count) * Math.PI * 2 + (step12 % 4) * 0.07;
      const r0 = innerR + frac * 150;
      const thick = 0.008 + frac * 0.016;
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
      const px = Math.cos(a) * r, py = Math.sin(a) * r;
      if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
    }
    ctx.closePath();
    ctx.fillStyle = fillCol; ctx.fill();
    ctx.lineWidth = Math.max(2.5, size * 0.11);
    ctx.strokeStyle = strokeCol; ctx.stroke();
    ctx.restore();
  }

  function drawFloatingDecor(frame, cols = [WHITE, CYAN, AQUA_SOFT, BLUE_LIT]) {
    const kick = beatKick(frame, 8.0);
    const pts = [
      [78, 225, 22, 0.018], [995, 250, 26, -0.015], [76, 860, 18, 0.021],
      [992, 910, 22, -0.017], [82, 1500, 24, 0.016], [988, 1480, 20, -0.02],
    ];
    pts.forEach(([bx, by, sz, spd], idx) => {
      const x = bx + Math.sin(frame * spd + idx * 1.7) * 16;
      const y = by + Math.cos(frame * spd * 1.2 + idx * 1.1) * 14;
      drawSparkle4(x, y, sz * (1 + kick * 0.22), frame * spd * 2.2, cols[idx % cols.length]);
    });
  }

  function drawComicCard(x, y, w, h, opts = {}) {
    const r = opts.r ?? 22;
    const fill = opts.bg || WHITE;
    const border = opts.border || INK;
    const off = opts.shadowOff ?? 8;
    ctx.save();
    roundRectPath(x + off, y + off, w, h, r);
    ctx.fillStyle = opts.shadowCol || INK; ctx.fill();
    roundRectPath(x, y, w, h, r);
    ctx.fillStyle = fill; ctx.fill();
    ctx.lineWidth = opts.lineWidth || 5;
    ctx.strokeStyle = border; ctx.stroke();
    ctx.restore();
  }

  function drawComicPill(text, x, y, opts = {}) {
    const fontSize = opts.fontSize || 24;
    const padX = opts.padX || 26;
    const padY = opts.padY || 12;
    const scale = opts.scale ?? 1.0;
    if (scale <= 0.02) return 0;
    const font = opts.font || `900 ${fontSize}px ${FONT_UI}`;
    ctx.save();
    ctx.font = font;
    const tw = ctx.measureText(text).width;
    const bw = tw + padX * 2;
    const bh = fontSize + padY * 2;
    const ax = opts.align === "center" ? x : (opts.align === "right" ? x - bw * 0.5 : x + bw * 0.5);
    const ay = y + bh * 0.5;
    ctx.translate(ax, ay);
    ctx.rotate(((opts.rotDeg || 0) * Math.PI) / 180);
    ctx.scale(scale, scale);

    const off = opts.shadowOff ?? 6;
    roundRectPath(-bw * 0.5 + off, -bh * 0.5 + off, bw, bh, opts.radius || 999);
    ctx.fillStyle = INK; ctx.fill();
    roundRectPath(-bw * 0.5, -bh * 0.5, bw, bh, opts.radius || 999);
    ctx.fillStyle = opts.bg || WHITE; ctx.fill();
    ctx.lineWidth = 4; ctx.strokeStyle = opts.border || INK; ctx.stroke();

    ctx.fillStyle = opts.fg || INK;
    ctx.font = font;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(text, 0, 1);
    ctx.restore();
    return bw;
  }

  function drawBigComicTitle(text, x, y, opts = {}) {
    const scale = opts.scale ?? 1.0;
    if (scale <= 0.02) return;
    const fontSize = opts.fontSize || 92;
    const font = `${opts.weight || 900} ${fontSize}px ${opts.jp ? FONT_JP : FONT_EN}`;
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(((opts.rotDeg || -1.5) * Math.PI) / 180);
    ctx.scale(scale, scale);
    ctx.font = font;
    ctx.textAlign = opts.align || "center";
    ctx.textBaseline = "alphabetic";
    ctx.lineJoin = "round";

    const sw = opts.strokeW || Math.max(11, fontSize * 0.16);
    ctx.lineWidth = sw;
    ctx.strokeStyle = INK;
    ctx.fillStyle = opts.shadowCol || CYAN;
    ctx.strokeText(text, 6, 7);
    ctx.fillText(text, 6, 7);

    ctx.strokeText(text, 0, 0);
    ctx.fillStyle = opts.fill || WHITE;
    ctx.fillText(text, 0, 0);
    ctx.restore();
  }

  function drawLogoBadge(cx, cy, size = 104, scale = 1.0, rotDeg = -3.0) {
    if (!LOGO_PATH || scale <= 0.02) return;
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate((rotDeg * Math.PI) / 180);
    ctx.scale(scale, scale);
    const half = size * 0.5;
    const rad = size * 0.28;
    // Pop-comic hard ink shadow + crisp white rounded medallion
    roundRectPath(-half + 7, -half + 8, size, size, rad);
    ctx.fillStyle = INK; ctx.fill();
    roundRectPath(-half, -half, size, size, rad);
    ctx.fillStyle = WHITE; ctx.fill();
    ctx.lineWidth = 5; ctx.strokeStyle = INK; ctx.stroke();
    // Subtle aqua inner ring
    roundRectPath(-half + 7, -half + 7, size - 14, size - 14, rad - 5);
    ctx.lineWidth = 2.5; ctx.strokeStyle = CYAN; ctx.stroke();
    // Crisp 24x24 vector logo centered inside medallion
    const iconSc = (size * 0.68) / 24.0;
    ctx.save();
    ctx.translate(-12 * iconSc, -12 * iconSc);
    ctx.scale(iconSc, iconSc);
    ctx.fillStyle = LOGO_COLOR;
    ctx.fill(LOGO_PATH);
    ctx.restore();
    ctx.restore();
  }

  function drawHeroBrandLockup(yMid, scale = 1.0, kick = 0, opts = {}) {
    if (scale <= 0.02) return;
    const fontSize = opts.fontSize || 86;
    const badgeSz = LOGO_PATH ? (opts.badgeSize || 104) : 0;
    const gap = LOGO_PATH ? 24 : 0;
    ctx.save();
    ctx.font = `900 ${fontSize}px ${FONT_EN}`;
    const textW = ctx.measureText(TITLE_EN).width;
    ctx.restore();
    const totalW = badgeSz + gap + textW;
    const startX = (W - totalW) * 0.5;
    if (LOGO_PATH) {
      drawLogoBadge(startX + badgeSz * 0.5, yMid - 4 - kick * 4, badgeSz, scale * (1 + kick * 0.04), -3.5 + kick * 2.5);
    }
    const textCx = startX + badgeSz + gap + textW * 0.5;
    drawBigComicTitle(TITLE_EN, textCx, yMid + fontSize * 0.34, {
      fontSize,
      fill: opts.fill || BLUE,
      shadowCol: opts.shadowCol || CYAN,
      rotDeg: opts.rotDeg ?? -1.3,
      scale,
    });
  }

  function drawCharSticker(im, cx, cy, scale = 1.0, rotDeg = 0) {
    if (!im) return;
    const dw = im.width * scale;
    const dh = im.height * scale;
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate((rotDeg * Math.PI) / 180);
    ctx.drawImage(im, -dw * 0.5, -dh * 0.5, dw, dh);
    ctx.restore();
  }

  function drawHalftoneWipe(prog, col = NAVY) {
    ctx.save();
    const cols = 9, rows = 15;
    const cw = W / cols, ch = H / rows;
    ctx.fillStyle = col;
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        const delay = (r / rows) * 0.44 + (c / cols) * 0.14;
        const p = clamp((prog - delay) / 0.42, 0, 1);
        const tri = p < 0.5 ? (p * 2.0) : ((1.0 - p) * 2.0);
        const rad = tri * Math.max(cw, ch) * 0.85;
        if (rad <= 1.5) continue;
        ctx.beginPath();
        ctx.arc((c + 0.5) * cw, (r + 0.5) * ch, rad, 0, Math.PI * 2);
        ctx.fill();
      }
    }
    ctx.restore();
  }

  function drawImpactFlash(lf) {
    if (lf < 0 || lf > 5) return;
    ctx.save();
    ctx.fillStyle = `rgba(255, 255, 255, ${(1 - lf / 5) * 0.55})`;
    ctx.fillRect(0, 0, W, H);
    ctx.restore();
  }

  function drawTopBeatBar(frame) {
    // Clean comic top progress bar (above Reels title safe area; leaves bottom caption zone 100% open!)
    const prog = frame / (TOTAL_FRAMES - 1);
    const kick = beatKick(frame, 8.0);
    ctx.save();
    ctx.strokeStyle = INK; ctx.lineWidth = 10;
    ctx.strokeRect(5, 5, W - 10, H - 10);
    roundRectPath(44, 96, W - 88, 12, 6);
    ctx.fillStyle = INK; ctx.fill();
    roundRectPath(46, 98, Math.max(12, (W - 92) * prog), 8, 4);
    ctx.fillStyle = kick > 0.55 ? WHITE : CYAN; ctx.fill();
    ctx.restore();
  }

  // =========================================================================
  // 8 Vertical 9:16 Scenes (Reels Safe-Zone Aware: top >= 135px, bottom <= 1645px)
  // =========================================================================

  // SCENE 1 (0..199): HERO FULL-BODY REVEAL
  function renderScene1(f) {
    const lf = f;
    const kick = beatKick(f);
    drawSunburst(W * 0.5, 1080, 24, f * 0.008, BLUE, BLUE_LIT);

    // Crisp lace-ivory angled top header band
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(0, 0); ctx.lineTo(W, 0); ctx.lineTo(W, 470); ctx.lineTo(0, 560); ctx.closePath();
    ctx.fillStyle = CREAM; ctx.fill();
    ctx.lineWidth = 9; ctx.strokeStyle = INK; ctx.stroke();
    ctx.restore();

    drawHalftoneGrid(f, PERIWINKLE, 28, 6.2, 0.30, -0.7, 0.45, (x, y) => clamp((560 - y) / 480, 0, 1));
    drawHalftoneGrid(f, CYAN, 30, 7.6, 0.30, 0.9, 0.65, (x, y) => clamp((y - 500) / 700, 0, 1));
    drawSpeedlines(W * 0.5, 1060, f, "rgba(255,255,255,0.28)", 26, 300);

    const p1 = springPop(lf - 4, 260, 11.5, 0.44);
    const p2 = springPop(lf - 12, 250, 11, 0.44);
    const p2b = springPop(lf - 18, 250, 11.5, 0.45);
    drawComicPill("4K VTUBER LIVE2D MODEL", W * 0.5, 132, { align: "center", bg: CYAN, fg: INK, fontSize: 22, rotDeg: -1.4, scale: p1 });
    drawHeroBrandLockup(256, p2, kick, { fontSize: 84, badgeSize: 104, fill: BLUE, shadowCol: CYAN, rotDeg: -1.3 });
    drawComicPill(`${TITLE_JP}  ·  ${SUB_JP}`, W * 0.5, 342, { align: "center", bg: NAVY, fg: WHITE, fontSize: 26, padX: 28, padY: 11, rotDeg: 0.9, scale: p2b });

    // Full-body character centered large in vertical frame
    const drop = springPop(lf, 215, 10.5, 0.45);
    const charImg = getClipFrame(ASSETS.clip_hero, lf, D1);
    const bob = Math.sin((f / BEAT_F) * Math.PI) * 12 - kick * 14;
    drawCharSticker(charImg, W * 0.5, 1045 + (1 - drop) * 320 + bob, (1.03 + kick * 0.028) * clamp(drop, 0.05, 1.25), Math.sin(f * 0.05) * 1.4);

    // Bottom safe-zone feature banner (y=1510..1635)
    const p3 = springPop(lf - 28, 250, 12, 0.46);
    drawComicCard(58, 1506, W - 116, 126, { bg: WHITE, r: 20 });
    ctx.save(); ctx.globalAlpha = clamp(p3, 0, 1); ctx.textAlign = "center";
    ctx.fillStyle = INK; ctx.font = `900 26px ${FONT_UI}`;
    ctx.fillText(`WINDOWS .EXE + 4K .HTML + ${LAYER_CNT}-LAYER .PSD`, W * 0.5, 1558);
    ctx.fillStyle = BLUE; ctx.font = `800 22px ${FONT_JP}`;
    ctx.fillText("1ドラッグ透過OBS · 6ms軽量カメラ · 全12表情", W * 0.5, 1602);
    ctx.restore();

    drawFloatingDecor(f);
    drawTopBeatBar(f);
    drawImpactFlash(lf);
  }

  // SCENE 2 (bars 2..4): 5-CHANNEL JELLY EYES MACRO
  function renderScene2(f) {
    const lf = f - S2;
    const kick = beatKick(f);
    drawSunburst(W * 0.5, 680, 22, -f * 0.009, DEEP_BLUE, BLUE);
    drawHalftoneGrid(f, CYAN, 28, 7.2, 0.28, -0.9, 0.6);
    drawSpeedlines(W * 0.5, 680, f, "rgba(255,255,255,0.28)", 28, 320);

    const p1 = springPop(lf - 6, 250, 11.5, 0.45);
    drawComicPill("5-CHANNEL JELLY EYES", W * 0.5, 138, { align: "center", bg: WHITE, fg: INK, fontSize: 25, rotDeg: -1.5, scale: p1 });
    drawBigComicTitle("JELLY EYES", W * 0.5, 296, { fontSize: 94, fill: CYAN, shadowCol: NAVY, rotDeg: -1.6, scale: p1 });

    // Circular comic lens framing macro eyes
    const z = springPop(lf, 220, 11.5, 0.48);
    const charImg = getClipFrame(ASSETS.clip_eyes, lf, D2);
    ctx.save();
    ctx.beginPath(); ctx.arc(W * 0.5, 690, 355 * clamp(z, 0.05, 1.08), 0, Math.PI * 2);
    ctx.fillStyle = CREAM; ctx.fill();
    ctx.save(); ctx.clip();
    drawCharSticker(charImg, W * 0.5, 725, (1.03 + kick * 0.025) * clamp(z, 0.1, 1.15), Math.sin(lf * 0.04) * 1.2);
    ctx.restore();
    ctx.lineWidth = 10; ctx.strokeStyle = INK; ctx.stroke();
    ctx.lineWidth = 4; ctx.strokeStyle = CYAN;
    ctx.beginPath(); ctx.arc(W * 0.5, 690, 369 * clamp(z, 0.05, 1.08), 0, Math.PI * 2); ctx.stroke();
    ctx.restore();

    const specs = [
      ["01", "ELASTIC IRIS BOUNCE", "追従ぷるぷる瞳バウンス"],
      ["02", "LASH FLUTTER & SOCKET", "まつ毛揺れ＆眼窩連動"],
      ["03", "4s SPARKLE SHIMMER", "3段階ハイライト待機揺れ"],
    ];
    specs.forEach(([num, en, jp], idx) => {
      const sp = clamp(springPop(lf - 18 - idx * 10, 250, 12, 0.46), 0, 1);
      const cy = 1130 + idx * 158;
      ctx.save(); ctx.globalAlpha = sp;
      drawComicCard(68, cy + (1 - sp) * 35, W - 136, 130, { bg: idx === 1 ? CYAN : WHITE, r: 20 });
      drawComicPill(num, 104, cy + 36 + (1 - sp) * 35, { bg: NAVY, fg: WHITE, fontSize: 24, padX: 18, padY: 10, shadowOff: 4 });
      ctx.fillStyle = INK; ctx.font = `900 30px ${FONT_UI}`;
      ctx.fillText(en, 212, cy + 56 + (1 - sp) * 35);
      ctx.fillStyle = idx === 1 ? INK : BLUE; ctx.font = `800 22px ${FONT_JP}`;
      ctx.fillText(jp, 212, cy + 98 + (1 - sp) * 35);
      ctx.restore();
    });

    drawFloatingDecor(f);
    drawTopBeatBar(f);
    drawImpactFlash(lf);
  }

  // SCENE 3 (bars 4..6): A-I-U-E-O LIP-SYNC & HAIR PHYSICS
  function renderScene3(f) {
    const lf = f - S3;
    const kick = beatKick(f);
    drawSunburst(W * 0.5, 980, 24, f * 0.007, SKY, CREAM);
    drawHalftoneGrid(f, BLUE, 28, 6.4, 0.18, 0.85, 0.55);

    const p1 = springPop(lf - 6, 250, 12, 0.46);
    drawComicPill("WEBGL2 ANALYTICAL SDF MOUTH", W * 0.5, 136, { align: "center", bg: NAVY, fg: WHITE, fontSize: 22, scale: p1 });
    drawBigComicTitle("A·I·U·E·O LIP-SYNC", W * 0.5, 294, { fontSize: 78, fill: BLUE, shadowCol: CYAN, rotDeg: -1.4, scale: p1 });

    const activeIdx = Math.min(4, Math.floor((lf / D3) * 5));
    const vowels = [["A", "あ"], ["I", "い"], ["U", "う"], ["E", "え"], ["O", "お"]];
    vowels.forEach(([en, jp], idx) => {
      const isAct = idx === activeIdx;
      const sc = springPop(lf - 10 - idx * 5, 260, 11.5, 0.44) * (isAct ? 1.15 + kick * 0.05 : 0.94);
      const cx = 164 + idx * 188, cy = 404;
      ctx.save(); ctx.translate(cx, cy);
      ctx.scale(clamp(sc, 0.01, 1.3), clamp(sc, 0.01, 1.3));
      ctx.beginPath(); ctx.arc(6, 6, 60, 0, Math.PI * 2); ctx.fillStyle = INK; ctx.fill();
      ctx.beginPath(); ctx.arc(0, 0, 60, 0, Math.PI * 2);
      ctx.fillStyle = isAct ? CYAN : WHITE; ctx.fill();
      ctx.lineWidth = 5; ctx.strokeStyle = INK; ctx.stroke();
      ctx.fillStyle = INK; ctx.font = `900 46px ${FONT_EN}`;
      ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.fillText(en, 0, -10);
      ctx.fillStyle = isAct ? INK : BLUE; ctx.font = `800 22px ${FONT_JP}`; ctx.fillText(jp, 0, 28);
      ctx.restore();
    });

    const charImg = getClipFrame(ASSETS.clip_lipsync, lf, D3);
    const enter = springPop(lf, 225, 11.5, 0.46);
    drawCharSticker(charImg, W * 0.5, 1020 - kick * 8, (1.14 + kick * 0.025) * clamp(enter, 0.1, 1.16), 0);

    drawComicCard(64, 1474, W - 128, 158, { bg: NAVY, r: 22 });
    ctx.save(); ctx.textAlign = "center";
    ctx.fillStyle = WHITE; ctx.font = `900 27px ${FONT_UI}`;
    ctx.fillText("6ms CPU WEBCAM + VTS 8001 + HAIR PHYSICS", W * 0.5, 1532);
    ctx.fillStyle = CYAN; ctx.font = `800 22px ${FONT_JP}`;
    ctx.fillText("前髪・横髪・後ろ髪・クジラ耳揺れ＆カチューシャ着脱", W * 0.5, 1584);
    ctx.restore();

    drawFloatingDecor(f);
    drawTopBeatBar(f);
    drawImpactFlash(lf);
  }

  // SCENE 4 (bars 6..9): 6 RAPID-FIRE EXPRESSIONS (exact 2-beat switches!)
  function renderScene4(f) {
    const lf = f - S4;
    const segDur = D4 / 6.0;
    const seg = Math.min(5, Math.floor(lf / segDur));
    const segF = lf - seg * segDur;
    const kick = beatKick(f, 8.0);
    const cards = [
      { key: "Ctrl + 1", title: "HAPPY (^ ^)", jp: "笑顔・にっこり",    bgA: CYAN,       bgB: AQUA_SOFT, dot: BLUE,  fill: WHITE, sh: NAVY },
      { key: "Ctrl + 3", title: "WIDE-EYED",   jp: "びっくり・見開き",  bgA: BLUE,       bgB: BLUE_LIT,  dot: CYAN,  fill: WHITE, sh: INK },
      { key: "Ctrl + 5", title: "BLUSH",       jp: "照れ顔・ほっぺ",    bgA: SKY,        bgB: CREAM,     dot: BLUSH, fill: BLUE,  sh: CYAN },
      { key: "Ctrl + 4", title: "HALF-CLOSED", jp: "ジト目・半目",      bgA: PERIWINKLE, bgB: SKY,       dot: NAVY,  fill: WHITE, sh: NAVY },
      { key: "Ctrl + 6", title: "GLOOM",       jp: "ガーン・青ざめ",    bgA: NAVY,       bgB: DEEP_BLUE, dot: CYAN,  fill: CYAN,  sh: INK },
      { key: "Ctrl + -", title: "MINI CHIBI",  jp: "ミニ化・ちびモード", bgA: BLUE_LIT,   bgB: CYAN,      dot: WHITE, fill: WHITE, sh: NAVY },
    ];
    const c = cards[seg];
    drawSunburst(W * 0.5, 920, 20, (seg % 2 === 0 ? 1 : -1) * f * 0.012, c.bgA, c.bgB);
    drawHalftoneGrid(f, c.dot, 28, 7.8, 0.26, seg % 2 === 0 ? 1.1 : -1.1, 0.7);
    drawSpeedlines(W * 0.5, 920, f, "rgba(255,255,255,0.34)", 30, 320);

    drawComicPill("12 EXPRESSIONS · GLOBAL HOTKEYS (Ctrl+1..=)", W * 0.5, 138, {
      align: "center", bg: NAVY, fg: WHITE, fontSize: 22, padX: 26,
    });

    const charImg = getClipFrame(ASSETS.clip_exprs, lf, D4);
    const pop = springPop(segF, 270, 11, 0.42);
    drawCharSticker(charImg, W * 0.5, 895 + (1 - pop) * 70 - kick * 10, (1.14 + kick * 0.025) * clamp(pop, 0.2, 1.2), 0);

    const tp = springPop(segF - 2, 260, 11.5, 0.44);
    drawComicCard(68, 1310, W - 136, 260, { bg: seg === 4 ? DEEP_BLUE : WHITE, r: 24 });
    drawComicPill(`[ ${c.key} ]`, W * 0.5, 1344, {
      align: "center", bg: CYAN, fg: INK, fontSize: 26, font: `900 26px ${FONT_MON}`, scale: tp,
    });
    drawBigComicTitle(c.title, W * 0.5, 1482, { fontSize: 78, fill: c.fill, shadowCol: c.sh, rotDeg: -1.5, scale: tp });
    ctx.save(); ctx.globalAlpha = clamp(tp, 0, 1); ctx.textAlign = "center";
    ctx.fillStyle = seg === 4 ? CYAN : BLUE; ctx.font = `900 32px ${FONT_JP}`;
    ctx.fillText(c.jp, W * 0.5, 1538);
    ctx.restore();

    for (let i = 0; i < 6; i++) {
      const px = W * 0.5 - 125 + i * 50;
      const act = i === seg;
      ctx.beginPath(); ctx.arc(px, 1626, act ? 13 : 8, 0, Math.PI * 2);
      ctx.fillStyle = act ? WHITE : NAVY; ctx.fill();
      ctx.lineWidth = 3.5; ctx.strokeStyle = INK; ctx.stroke();
    }

    drawFloatingDecor(f);
    drawTopBeatBar(f);
    drawImpactFlash(segF);
  }

  // SCENE 5 (bars 9..11): LIGHT ATELIER 4K PAINT STUDIO
  function renderScene5(f) {
    const lf = f - S5;
    const kick = beatKick(f);
    drawSunburst(W * 0.5, 640, 22, f * 0.006, CREAM, SKY);
    drawHalftoneGrid(f, PERIWINKLE, 28, 6.2, 0.26, 0.8, 0.5);

    const p1 = springPop(lf - 6, 250, 12, 0.46);
    drawComicPill("LIGHT MODE 4K EDITOR · NO INSTALL", W * 0.5, 138, { align: "center", bg: CYAN, fg: INK, fontSize: 22, scale: p1 });
    drawBigComicTitle("LIVE 4K PAINT", W * 0.5, 294, { fontSize: 82, fill: BLUE, shadowCol: CYAN, rotDeg: -1.4, scale: p1 });

    const uiImg = getClipFrame(ASSETS.clip_paint_ui, lf, D5);
    const ent = springPop(lf, 230, 12, 0.48);
    const fw = 968, fh = 605, fx = (W - fw) * 0.5, fy = 355;
    ctx.save();
    ctx.translate(fx + fw * 0.5, fy + fh * 0.5);
    const sc = clamp(ent, 0.2, 1.04) * (1 + kick * 0.008);
    ctx.scale(sc, sc);
    roundRectPath(-fw * 0.5 + 10, -fh * 0.5 + 12, fw, fh, 22);
    ctx.fillStyle = INK; ctx.fill();
    roundRectPath(-fw * 0.5, -fh * 0.5, fw, fh, 22);
    ctx.fillStyle = WHITE; ctx.fill();
    ctx.save();
    roundRectPath(-fw * 0.5 + 6, -fh * 0.5 + 6, fw - 12, fh - 12, 16); ctx.clip();
    if (uiImg) ctx.drawImage(uiImg, -fw * 0.5 + 6, -fh * 0.5 + 6, fw - 12, fh - 12);
    ctx.restore();
    roundRectPath(-fw * 0.5, -fh * 0.5, fw, fh, 22);
    ctx.lineWidth = 6; ctx.strokeStyle = INK; ctx.stroke();
    ctx.restore();

    const perks = [
      ["EDIT ALL " + LAYER_CNT + " LAYERS LIVE", "全" + LAYER_CNT + "パーツ直接ペイント＆左右対称"],
      ["HALFTONE, AIRBRUSH & ALPHA LOCK", "網点・透明保護・色調補正リアルタイム反映"],
      ["1-CLICK SAVE UPDATED .HTML", "編集結果をそのままオフラインHTML保存"],
    ];
    perks.forEach(([en, jp], idx) => {
      const pp = clamp(springPop(lf - 16 - idx * 10, 250, 12, 0.46), 0, 1);
      const py = 1020 + idx * 172;
      ctx.save(); ctx.globalAlpha = pp;
      drawComicCard(64, py + (1 - pp) * 32, W - 128, 144, { bg: idx === 1 ? CYAN : (idx === 2 ? NAVY : WHITE), r: 20 });
      ctx.fillStyle = idx === 2 ? WHITE : INK; ctx.font = `900 28px ${FONT_UI}`;
      ctx.fillText(en, 102, py + 62 + (1 - pp) * 32);
      ctx.fillStyle = idx === 2 ? CYAN : (idx === 1 ? INK : BLUE); ctx.font = `800 22px ${FONT_JP}`;
      ctx.fillText(jp, 102, py + 106 + (1 - pp) * 32);
      ctx.restore();
    });

    drawFloatingDecor(f);
    drawTopBeatBar(f);
    drawImpactFlash(lf);
  }

  // SCENE 6 (bars 11..13): 4-STEP ZERO-ADMIN .EXE & OBS WORKFLOW
  function renderScene6(f) {
    const lf = f - S6;
    const stepDur = D6 / 4.0;
    const step = Math.min(3, Math.floor(lf / stepDur));
    const stepF = lf - step * stepDur;
    const kick = beatKick(f);
    drawSunburst(W * 0.5, 920, 22, f * 0.006, NAVY, DEEP_BLUE);
    drawHalftoneGrid(f, CYAN, 30, 6.8, 0.22, -0.8, 0.55);

    const titles = [
      "0px TRANSPARENT POPUP",
      "1-DRAG TRUE-ALPHA OBS",
      "6ms CAM + VTS FACEID",
      "GLOBAL IN-GAME HOTKEYS",
    ];
    const subs = [
      "Stays under games · Scroll wheel resizes with zero crop",
      "Drag green button into OBS · No Chroma Key needed",
      "Built-in CPU Webcam + VTube Studio Port 8001",
      "Ctrl+1..= works in fullscreen games · 0% GPU pause",
    ];

    drawComicPill(`STEP ${step + 1} / 4  ·  WINDOWS .EXE (ZERO ADMIN)`, W * 0.5, 138, {
      align: "center", bg: CYAN, fg: INK, fontSize: 22, padX: 26,
    });
    drawBigComicTitle(titles[step], W * 0.5, 294, { fontSize: 66, fill: WHITE, shadowCol: CYAN, rotDeg: -1.2 });

    const stPop = springPop(stepF, 240, 12, 0.45);
    if (step === 0) {
      const pulseSc = 0.88 + 0.16 * Math.sin((stepF / stepDur) * Math.PI);
      const charImg = getClipFrame(ASSETS.clip_obs_live, lf, D6);
      drawCharSticker(charImg, W * 0.5, 920, 1.02 * pulseSc * clamp(stPop, 0.2, 1.15), 0);
      drawComicPill("SCROLL WHEEL: ZERO-CROP RESIZE", W * 0.5, 360, {
        align: "center", bg: WHITE, fg: INK, fontSize: 22, scale: stPop,
      });
    } else {
      const uiShot = step === 1 ? ASSETS.clip_streamer_ui[0]
                   : step === 2 ? (ASSETS.clip_streamer_ui[2] || ASSETS.clip_streamer_ui[3])
                   : (ASSETS.clip_streamer_ui[4] || ASSETS.clip_streamer_ui[0]);
      drawComicCard(54, 358, W - 108, 620, { bg: "#0D1326", r: 22 });
      if (uiShot) {
        const sc = Math.min((W - 132) / uiShot.width, 594 / uiShot.height);
        const dw = uiShot.width * sc, dh = uiShot.height * sc;
        ctx.save();
        roundRectPath((W - dw) * 0.5, 358 + (620 - dh) * 0.5, dw, dh, 14); ctx.clip();
        ctx.drawImage(uiShot, (W - dw) * 0.5, 358 + (620 - dh) * 0.5, dw, dh);
        ctx.restore();
      }
      const charImg = getClipFrame(ASSETS.clip_obs_live, lf, D6);
      drawCharSticker(charImg, W * 0.5, 1295 - kick * 8, 0.68, 0);
    }

    drawComicCard(60, 1500, W - 120, 118, { bg: WHITE, r: 20 });
    ctx.save(); ctx.textAlign = "center"; ctx.fillStyle = INK; ctx.font = `900 24px ${FONT_UI}`;
    ctx.fillText(subs[step], W * 0.5, 1568);
    ctx.restore();

    drawFloatingDecor(f);
    drawTopBeatBar(f);
    drawImpactFlash(stepF);
  }

  // SCENE 7 (bars 13..16): LIVE OBS DEBUT STREAM WITH REAL 22-BAND FFT!
  function renderScene7(f) {
    const lf = f - S7;
    const dur = D7;
    const kick = beatKick(f);
    drawSunburst(W * 0.5, 960, 24, f * 0.005, "#111B42", NAVY);
    drawHalftoneGrid(f, CYAN, 30, 6.4, 0.20, 0.9, -0.5);

    drawComicCard(54, 142, W - 108, 68, { bg: INK, border: CYAN, r: 16, shadowOff: 5 });
    ctx.fillStyle = "#FF4060";
    ctx.beginPath(); ctx.arc(92, 176, 9, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = WHITE; ctx.font = `900 22px ${FONT_UI}`; ctx.textBaseline = "middle";
    ctx.fillText("LIVE  //  OBS TRUE ALPHA", 114, 177);
    const viewers = 1340 + Math.floor(lf * 1.5);
    ctx.textAlign = "right"; ctx.fillStyle = CYAN;
    ctx.fillText(`${viewers.toLocaleString()} WATCHING`, W - 82, 177);
    ctx.textAlign = "left"; ctx.textBaseline = "alphabetic";

    // Upper broadcast frame with REAL 22-band Flow Music FFT visualizer!
    drawComicCard(54, 232, W - 108, 412, { bg: BLUE, border: CYAN, r: 22, shadowOff: 7 });
    ctx.save();
    roundRectPath(62, 240, W - 124, 396, 16);
    const sg = ctx.createLinearGradient(62, 240, W - 62, 636);
    sg.addColorStop(0, "#1C4ED8"); sg.addColorStop(0.55, "#2FA8FF"); sg.addColorStop(1, "#6BE5FF");
    ctx.fillStyle = sg; ctx.fill();
    ctx.clip();
    drawHalftoneGrid(f, WHITE, 24, 5.5, 0.20, 1.1, -0.5);
    for (let b = 0; b < 22; b++) {
      const energy = audioBand(f, b);
      const bh = 26 + energy * 208 * (0.85 + kick * 0.25);
      ctx.fillStyle = b % 2 === 0 ? WHITE : CYAN;
      roundRectPath(86 + b * 41, 616 - bh, 26, bh, 8); ctx.fill();
      ctx.lineWidth = 3; ctx.strokeStyle = INK; ctx.stroke();
    }
    drawComicPill(LIVE_TITLE, 94, 272, { bg: WHITE, fg: INK, fontSize: 23, padX: 20, shadowOff: 4 });
    ctx.restore();

    const charImg = getClipFrame(ASSETS.clip_obs_live, lf, dur);
    drawCharSticker(charImg, W * 0.5, 1055 - kick * 12, 1.04 + audioRms(f) * 0.03, Math.sin(lf * 0.05) * 1.2);

    // Live viewer chat safely above Reels bottom caption zone
    drawComicCard(54, 1390, W - 108, 235, { bg: "rgba(11, 17, 43, 0.94)", border: CYAN, r: 20, shadowOff: 6 });
    const chats = [
      { u: "MochiVT", c: WHITE,  msg: "OMG the 5-channel jelly eyes are SO smooth!!" },
      { u: "ゆきみ",  c: CYAN,   msg: "透過OBSきれいすぎる！！髪の揺れが神！" },
      { u: "小鲸鱼",  c: BLUSH,  msg: "口型同步好丝滑！Ctrl+1 开心表情太可爱了！" },
      { u: "하늘별",  c: AQUA_SOFT, msg: "VTube Studio 브리지 연동 바로 되네요 최고!!" },
    ];
    chats.forEach((ch, idx) => {
      const cp = clamp(springPop(lf - 14 - idx * 14, 250, 12, 0.46), 0, 1);
      const cy = 1442 + idx * 50;
      ctx.save(); ctx.globalAlpha = cp;
      ctx.fillStyle = ch.c; ctx.font = `900 22px ${FONT_JP}`; ctx.fillText(ch.u + ":", 84, cy);
      const uw = ctx.measureText(ch.u + ": ").width;
      ctx.fillStyle = WHITE; ctx.font = `700 22px ${FONT_JP}`;
      ctx.fillText(ch.msg, 90 + uw, cy);
      ctx.restore();
    });

    drawFloatingDecor(f);
    drawTopBeatBar(f);
    drawImpactFlash(lf);
  }

  // SCENE 8 (bars 16..20): 4 LANGUAGES + 4K PSD -> GRAND FINALE WINK!
  function renderScene8(f) {
    const startF = S8;
    const totalDur = D8;
    const splitF = S8_SPLIT;
    const lf = f - startF;
    const isFinale = lf >= splitF;
    const finF = lf - splitF;
    const kick = beatKick(f);

    drawSunburst(W * 0.5, 960, 24, f * 0.010, isFinale ? BLUE : DEEP_BLUE, isFinale ? BLUE_LIT : BLUE);
    drawHalftoneGrid(f, CYAN, 28, 7.6, 0.28, -0.9, 0.6);

    // Crisp angled ivory top header
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(0, 0); ctx.lineTo(W, 0); ctx.lineTo(W, 470); ctx.lineTo(0, 560); ctx.closePath();
    ctx.fillStyle = CREAM; ctx.fill();
    ctx.lineWidth = 9; ctx.strokeStyle = INK; ctx.stroke();
    ctx.restore();

    if (!isFinale) {
      const p1 = springPop(lf - 4, 250, 12, 0.46);
      drawComicPill("4 LANGUAGES + FREE 4K PSD", W * 0.5, 138, { align: "center", bg: CYAN, fg: INK, fontSize: 22, scale: p1 });
      drawBigComicTitle(`4K ${LAYER_CNT}-LAYER PSD`, W * 0.5, 290, { fontSize: 78, fill: BLUE, shadowCol: CYAN, rotDeg: -1.4, scale: p1 });

      const langs = ["ENGLISH", "日本語", "中文", "한국어"];
      langs.forEach((l, i) => {
        const sp = springPop(lf - 10 - i * 6, 260, 11.5, 0.44);
        drawComicPill(l, 154 + i * 256, 336, {
          align: "center", bg: i % 2 === 0 ? WHITE : NAVY, fg: i % 2 === 0 ? INK : WHITE,
          fontSize: 25, padX: 24, padY: 10, scale: sp, shadowOff: 4,
        });
      });

      const parts = [
        { key: "bangs_center",   label: "Bangs" },
        { key: "eye_l_iris",     label: "Jelly Iris" },
        { key: "extra_headband", label: HW_LABEL },
        { key: "body",           label: "4K Outfit" },
      ];
      parts.forEach((pt, idx) => {
        const im = ASSETS.psd_thumbs[pt.key];
        const cp = springPop(lf - 18 - idx * 6, 250, 11.5, 0.44);
        if (!im || cp <= 0.02) return;
        const col = idx % 2, row = Math.floor(idx / 2);
        const cx = 310 + col * 460, cy = 670 + row * 380 - kick * 6;
        ctx.save(); ctx.translate(cx, cy);
        ctx.rotate(((idx % 2 === 0 ? -2.2 : 2.2) * Math.PI) / 180);
        ctx.scale(cp, cp);
        drawComicCard(-180, -160, 360, 320, { bg: SKY, r: 22 });
        const sc = Math.min(300 / im.width, 225 / im.height);
        ctx.drawImage(im, -im.width * sc * 0.5, -im.height * sc * 0.5 - 18, im.width * sc, im.height * sc);
        roundRectPath(-140, 108, 280, 38, 10); ctx.fillStyle = NAVY; ctx.fill();
        ctx.fillStyle = WHITE; ctx.font = `900 22px ${FONT_UI}`; ctx.textAlign = "center";
        ctx.fillText(pt.label, 0, 134);
        ctx.restore();
      });

      drawComicPill("Procreate / Clip Studio Paint / Photoshop / Self-Rig", W * 0.5, 1485, {
        align: "center", bg: WHITE, fg: INK, fontSize: 22, padX: 24, padY: 14,
      });
    } else {
      const p1 = springPop(finF, 260, 11, 0.44);
      const p2 = springPop(finF - 8, 260, 11, 0.44);
      const p3 = springPop(finF - 18, 250, 12, 0.46);

      drawComicPill("FREE 4K PSD + FULL MODEL PACK", W * 0.5, 132, { align: "center", bg: CYAN, fg: INK, fontSize: 22, scale: p1 });
      drawHeroBrandLockup(256, p1, kick, { fontSize: 84, badgeSize: 102, fill: BLUE, shadowCol: CYAN, rotDeg: -1.3 });
      drawComicPill(`${TITLE_JP}  ·  ${SUB_JP}`, W * 0.5, 342, { align: "center", bg: NAVY, fg: WHITE, fontSize: 26, padX: 28, padY: 11, scale: p2 });

      const charImg = getClipFrame(ASSETS.clip_finale, lf, totalDur);
      drawCharSticker(charImg, W * 0.5, 985 - kick * 12, 0.98 + kick * 0.028, Math.sin(lf * 0.05) * 1.4);

      drawComicCard(58, 1370, W - 116, 250, { bg: WHITE, r: 22 });
      ctx.save(); ctx.globalAlpha = clamp(p3, 0, 1); ctx.textAlign = "center";
      ctx.fillStyle = INK; ctx.font = `900 26px ${FONT_UI}`;
      ctx.fillText(`WINDOWS .EXE + 4K .HTML + ${LAYER_CNT}-LAYER .PSD`, W * 0.5, 1424);
      ctx.fillStyle = BLUE; ctx.font = `800 21px ${FONT_JP}`;
      ctx.fillText("1ドラッグ透過OBS · VTS連携 · 4Kペイント · 4言語PDF", W * 0.5, 1466);

      roundRectPath(96, 1492, W - 192, 56, 12);
      ctx.fillStyle = SKY; ctx.fill(); ctx.strokeStyle = INK; ctx.lineWidth = 3.5; ctx.stroke();
      ctx.fillStyle = INK; ctx.font = `900 21px ${FONT_JP}`;
      ctx.fillText("※ NO .MOC3 (.moc3なし) — Standalone .exe / .html", W * 0.5, 1528);

      ctx.fillStyle = NAVY; ctx.font = `900 24px ${FONT_UI}`;
      ctx.fillText("4 LANGUAGES  ·  EN / 日本語 / 中文 / 한국어", W * 0.5, 1594);
      ctx.restore();
      drawImpactFlash(finF);
    }

    drawFloatingDecor(f);
    drawTopBeatBar(f);
    if (!isFinale) drawImpactFlash(lf);
  }

  const CUT_FRAMES = [S2, S3, S4, S5, S6, S7, S8];

  window.__renderShowcaseFrame = (frame) => {
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    if (frame < S2) renderScene1(frame);
    else if (frame < S3) renderScene2(frame);
    else if (frame < S4) renderScene3(frame);
    else if (frame < S5) renderScene4(frame);
    else if (frame < S6) renderScene5(frame);
    else if (frame < S7) renderScene6(frame);
    else if (frame < S8) renderScene7(frame);
    else renderScene8(frame);

    for (let i = 0; i < CUT_FRAMES.length; i++) {
      const cf = CUT_FRAMES[i];
      const dt = frame - cf;
      if (dt >= -9 && dt <= 9) {
        drawHalftoneWipe((dt + 9) / 18.0, i % 2 === 1 ? BLUE : INK);
      }
    }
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


def _start_asset_server(clips_dir: Path, cfg: dict) -> tuple[http.server.ThreadingHTTPServer, int]:
    cfg_json = json.dumps(cfg, ensure_ascii=False)
    html_out = COMPOSER_HTML.replace("/*__HT_VERT_CFG__*/ {}", cfg_json, 1)
    hits = EMOJI_RE.findall(html_out)
    assert not hits, f"Emoji detected in halftone vertical compositor HTML: {hits[:5]}"
    (clips_dir / "composer_halftone_vertical.html").write_text(html_out, encoding="utf-8")
    handler = functools.partial(_QuietHandler, directory=str(clips_dir))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, port


def render_halftone_vertical_video(
    clips_dir: Path,
    bgm_wav: Path,
    out_mp4: Path,
    storyboard_png: Path | None = None,
    cfg: dict | None = None,
    audio_map_json: Path | None = None,
) -> Path:
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    run_cfg = dict(cfg or {})
    total_frames = DEFAULT_TOTAL_FRAMES
    if audio_map_json and audio_map_json.exists():
        amap = json.loads(audio_map_json.read_text(encoding="utf-8"))
        total_frames = int(amap.get("total_frames", DEFAULT_TOTAL_FRAMES))
        run_cfg["totalFrames"] = total_frames
        run_cfg["bpm"] = float(amap.get("bpm", run_cfg.get("bpm", 144.0)))
        run_cfg["hasAudioMap"] = True
        shutil.copy2(audio_map_json, clips_dir / "audio_reactive.json")
    else:
        run_cfg["totalFrames"] = total_frames
        run_cfg["hasAudioMap"] = False

    srv, port = _start_asset_server(clips_dir, run_cfg)
    t0 = time.time()
    ffmpeg_log_path = out_mp4.with_suffix(".ffmpeg.log")
    ffmpeg_cmd = [
        "ffmpeg", "-y", "-loglevel", "warning",
        "-f", "image2pipe", "-vcodec", "mjpeg", "-framerate", str(FPS), "-i", "-",
        "-i", str(bgm_wav),
        "-vf", "format=yuv420p",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-maxrate", "12M", "-bufsize", "24M",
        "-pix_fmt", "yuv420p", "-color_range", "tv", "-movflags", "+faststart",
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000",
        "-shortest",
        str(out_mp4),
    ]
    ffmpeg_log = open(ffmpeg_log_path, "wb")
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stderr=ffmpeg_log)
    assert proc.stdin is not None

    bpm_val = float(run_cfg.get("bpm", 144.0))
    bar_f = (FPS * 240.0) / bpm_val
    is_20bar = total_frames >= round(19.5 * bar_f)
    s2 = round(2 * bar_f); s3 = round(4 * bar_f); s4 = round(6 * bar_f)
    s5 = round(9 * bar_f); s6 = round(11 * bar_f); s7 = round(13 * bar_f)
    s8 = round((16 if is_20bar else 15) * bar_f)
    d4 = s5 - s4; d6 = s7 - s6
    qa_sample_frames = {
        round(s2 * 0.65), round(s2 + (s3 - s2) * 0.45), round(s3 + (s4 - s3) * 0.40),
        round(s4 + d4 * 0.08), round(s4 + d4 * 0.25), round(s4 + d4 * 0.42), round(s4 + d4 * 0.92),
        round(s5 + (s6 - s5) * 0.60),
        round(s6 + d6 * 0.12), round(s6 + d6 * 0.37), round(s6 + d6 * 0.62), round(s6 + d6 * 0.87),
        round(s7 + (s8 - s7) * 0.35), round(s7 + (s8 - s7) * 0.78),
        round(s8 + (bar_f if is_20bar else bar_f * 0.5)), total_frames - 45,
    }
    qa_images: list[tuple[int, bytes]] = []

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})
            page.goto(f"http://127.0.0.1:{port}/composer_halftone_vertical.html", wait_until="domcontentloaded")
            loaded = page.evaluate("() => window.__preloadAll()")
            print(f"[ht-vertical] Preloaded {loaded['loaded']} assets (real_audio_sync={loaded['hasAudio']}, frames={total_frames}) in {time.time() - t0:.1f}s", flush=True)

            for frame in range(total_frames):
                page.evaluate("(f) => window.__renderShowcaseFrame(f)", frame)
                jpg_bytes = page.screenshot(type="jpeg", quality=93)
                proc.stdin.write(jpg_bytes)
                if frame in qa_sample_frames:
                    qa_images.append((frame, jpg_bytes))
                if (frame + 1) % 300 == 0 or frame == total_frames - 1:
                    print(f"[ht-vertical] {frame + 1}/{total_frames} frames ({(frame + 1) / total_frames * 100:.0f}%, {time.time() - t0:.1f}s)", flush=True)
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
        ffmpeg_log_path.unlink(missing_ok=True)
        if ret != 0:
            raise RuntimeError(f"FFmpeg failed (code {ret}):\n{err_txt[-2000:]}")

    print(f"[ht-vertical] Rendered 9:16 1080x1920@60 -> {out_mp4} ({out_mp4.stat().st_size / (1024*1024):.2f} MB in {time.time() - t0:.1f}s)", flush=True)

    if storyboard_png and qa_images:
        import io
        cols, rows = 8, 2
        tw, th = 270, 480
        grid = Image.new("RGB", (cols * tw, rows * th), (23, 35, 82))
        for idx, (_, raw) in enumerate(sorted(qa_images)[: cols * rows]):
            im = Image.open(io.BytesIO(raw)).resize((tw, th), Image.Resampling.LANCZOS)
            grid.paste(im, ((idx % cols) * tw, (idx // cols) * th))
        storyboard_png.parent.mkdir(parents=True, exist_ok=True)
        grid.save(storyboard_png, quality=92)
        print(f"[ht-vertical] Saved 8x2 vertical storyboard QA grid -> {storyboard_png}")

    return out_mp4


def main() -> None:
    ap = argparse.ArgumentParser(description="Render 9:16 1080x1920@60fps Pop-Comic Anime Halftone Reels Video")
    ap.add_argument("--clips", required=True)
    ap.add_argument("--bgm", required=True)
    ap.add_argument("--audio-map", default=None)
    ap.add_argument("--bpm", type=float, default=144.0)
    ap.add_argument("--out", required=True)
    ap.add_argument("--storyboard", default=None)
    ap.add_argument("--title-top", default="DEEPSEEK")
    ap.add_argument("--title-bottom", default="MAID")
    ap.add_argument("--title-jp", default="深海クジラメイド")
    ap.add_argument("--sub-jp", default="Live2Dモデル")
    ap.add_argument("--live-title", default=None)
    ap.add_argument("--layer-count", type=int, default=29)
    ap.add_argument("--headwear-label", default="Maid Headband")
    ap.add_argument("--logo-preset", choices=["none", "deepseek"], default="none")
    ap.add_argument("--logo-color", default="#4D6BFE")
    ap.add_argument("--palette-json", default=None)
    args = ap.parse_args()

    LOGO_PRESETS = {
        "none": "",
        "deepseek": (
            "M23.748 4.482c-.254-.124-.364.113-.512.234-.051.039-.094.09-.137.136"
            "-.372.397-.806.657-1.373.626-.829-.046-1.537.214-2.163.848-.133-.782"
            "-.575-1.248-1.247-1.548-.352-.156-.708-.311-.955-.65-.172-.241-.219-.51"
            "-.305-.774-.055-.16-.11-.323-.293-.35-.2-.031-.278.136-.356.276-.313.572"
            "-.434 1.202-.422 1.84.027 1.436.633 2.58 1.838 3.393.137.093.172.187.129.323"
            "-.082.28-.18.552-.266.833-.055.179-.137.217-.329.14a5.526 5.526 0 01-1.736-1.18"
            "c-.857-.828-1.631-1.742-2.597-2.458a11.365 11.365 0 00-.689-.471c-.985-.957.13-1.743"
            ".388-1.836.27-.098.093-.432-.779-.428-.872.004-1.67.295-2.687.684a3.055 3.055 0 01"
            "-.465.137 9.597 9.597 0 00-2.883-.102c-1.885.21-3.39 1.102-4.497 2.623C.082 8.606"
            "-.231 10.684.152 12.85c.403 2.284 1.569 4.175 3.36 5.653 1.858 1.533 3.997 2.284"
            " 6.438 2.14 1.482-.085 3.133-.284 4.994-1.86.47.234.962.327 1.78.397.63.059 1.236-.03"
            " 1.705-.128.735-.156.684-.837.419-.961-2.155-1.004-1.682-.595-2.113-.926 1.096-1.296"
            " 2.746-2.642 3.392-7.003.05-.347.007-.565 0-.845-.004-.17.035-.237.23-.256a4.173"
            " 4.173 0 001.545-.475c1.396-.763 1.96-2.015 2.093-3.517.02-.23-.004-.467-.247-.588z"
            "M11.581 18c-2.089-1.642-3.102-2.183-3.52-2.16-.392.024-.321.471-.235.763.09.288.207.486"
            ".371.739.114.167.192.416-.113.603-.673.416-1.842-.14-1.897-.167-1.361-.802-2.5-1.86"
            "-3.301-3.307-.774-1.393-1.224-2.887-1.298-4.482-.02-.386.093-.522.477-.592a4.696 4.696"
            " 0 011.529-.039c2.132.312 3.946 1.265 5.468 2.774.868.86 1.525 1.887 2.202 2.891.72 1.066"
            " 1.494 2.082 2.48 2.914.348.292.625.514.891.677-.802.09-2.14.11-3.054-.614zm1-6.44a.306"
            ".306 0 01.415-.287.302.302 0 01.2.288.306.306 0 01-.31.307.303.303 0 01-.304-.308zm3.11"
            " 1.596c-.2.081-.399.151-.59.16a1.245 1.245 0 01-.798-.254c-.274-.23-.47-.358-.552-.758"
            "a1.73 1.73 0 01.016-.588c.07-.327-.008-.537-.239-.727-.187-.156-.426-.199-.688-.199a.559"
            ".559 0 01-.254-.078c-.11-.054-.2-.19-.114-.358.028-.054.16-.186.192-.21.356-.202.767-.136"
            " 1.146.016.352.144.618.408 1.001.782.391.451.462.576.685.914.176.265.336.537.445.848.067"
            ".195-.019.354-.25.452z"
        ),
    }

    pal = json.loads(Path(args.palette_json).read_text(encoding="utf-8")) if args.palette_json else {}
    cfg = {
        "bpm": args.bpm,
        "titleTop": args.title_top,
        "titleBottom": args.title_bottom,
        "titleJp": args.title_jp,
        "subJp": args.sub_jp,
        "liveTitle": args.live_title or f"LIVE // {args.title_top} {args.title_bottom} DEBUT",
        "layerCount": args.layer_count,
        "headwearLabel": args.headwear_label,
        "logoPath": LOGO_PRESETS.get(args.logo_preset, ""),
        "logoColor": args.logo_color,
        "palette": pal,
    }
    render_halftone_vertical_video(
        clips_dir=Path(args.clips).resolve(),
        bgm_wav=Path(args.bgm).resolve(),
        out_mp4=Path(args.out).resolve(),
        storyboard_png=Path(args.storyboard).resolve() if args.storyboard else None,
        cfg=cfg,
        audio_map_json=Path(args.audio_map).resolve() if args.audio_map else None,
    )


if __name__ == "__main__":
    main()
