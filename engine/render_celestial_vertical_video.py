"""
Live2dMaker — 9:16 Vertical (1080x1920 @ 60fps) Celestial Crystal Atelier + Halftone Reels Renderer.

Built natively for Instagram Reels, YouTube Shorts, and TikTok with explicit safe-zone
margins (top >= 150px clear of camera/status bar; bottom >= 260px clear of captions;
right margin clear of Reels like/comment stack), real Flow Music beat & 22-band FFT sync,
signature animated Ben-Day halftones, frosted glassmorphism, and rotating hexagonal knot rings.

Zero emojis, 100% deterministic frame rendering.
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
<title>Live2dMaker Vertical 9:16 Celestial Halftone Reels</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body {
    width: 1080px;
    height: 1920px;
    overflow: hidden;
    background: #1A1238;
    font-family: "Segoe UI", "Yu Gothic", "Microsoft YaHei", "Malgun Gothic", sans-serif;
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
  const CFG = /*__VERT_CFG__*/ {};
  const TOTAL_FRAMES = Number(CFG.totalFrames || 2000);
  const BPM = Number(CFG.bpm || 143.99);
  const BEAT_F = (FPS * 60.0) / BPM;
  const PAL = CFG.palette || {};
  let AUDIO_MAP = null;

  // Celestial Silver-Lavender Palette (zero clashing yellow)
  const PAPER    = PAL.paper    || "#FAF7FF";
  const MIST     = PAL.mist     || "#EDE6FF";
  const LAVENDER = PAL.lavender || "#D6C4FF";
  const ORCHID   = PAL.orchid   || "#A689F0";
  const VIOLET   = PAL.violet   || "#6E52C9";
  const PLUM     = PAL.plum     || "#3C287D";
  const DEEP     = PAL.deep     || "#1B123A";
  const INK      = PAL.ink      || "#221846";
  const MUTED    = PAL.muted    || "#5E528A";
  const BLUSH    = PAL.blush    || "#F29BC6";
  const WHITE    = "#FFFFFF";

  const TITLE_EN   = CFG.titleEn       || "ChatGPT Persona";
  const TITLE_JP   = CFG.titleJp       || "白銀ドラゴン娘";
  const SUB_JP     = CFG.subJp         || "Live2Dモデル";
  const LIVE_TITLE = CFG.liveTitle     || "LIVE // ChatGPT Persona";
  const LAYER_CNT  = CFG.layerCount    || 30;
  const HW_LABEL   = CFG.headwearLabel || "Dragon Horns";
  const FAKE_CREST = CFG.crestStyle    || "celestial_knot";
  const LOGO_PATH  = CFG.logoPath ? new Path2D(CFG.logoPath) : null;
  const LOGO_COLOR = CFG.logoColor     || "#1D1736";

  const FONT_SERIF = '"Georgia", "Yu Mincho", "Hiragino Mincho ProN", serif';
  const FONT_SANS  = '"Segoe UI", "Bahnschrift", "Yu Gothic", "Microsoft YaHei", "Malgun Gothic", sans-serif';
  const FONT_JP    = '"Yu Gothic", "Yu Gothic UI", "Microsoft YaHei", "Malgun Gothic", sans-serif';
  const FONT_MONO  = '"Consolas", "Bahnschrift", monospace';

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
  function easeOutCubic(t) { t = clamp(t, 0, 1); return 1 - Math.pow(1 - t, 3); }
  function spring(lf, stiffness = 235, damping = 14, mass = 0.50) {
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
  function beatKick(frame, decay = 7.2) {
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
  // Signature Ben-Day Halftone + Celestial Crystal Vertical Primitives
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

  function drawHalftoneMatrix(frame, color, spacing = 30, maxR = 7.0, alpha = 0.24, driftX = 0.75, driftY = 0.55, maskFn = null) {
    const kick = beatKick(frame, 7.5);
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
        if (m <= 0.05) continue;
        const r = maxR * m * (0.94 + kick * 0.28);
        ctx.beginPath();
        ctx.arc(px, py, r, 0, Math.PI * 2);
        ctx.fill();
      }
    }
    ctx.restore();
  }

  function drawLightBg(frame, tintA = PAPER, tintB = MIST) {
    const g = ctx.createLinearGradient(0, 0, W, H);
    g.addColorStop(0, tintA);
    g.addColorStop(0.55, tintB);
    g.addColorStop(1, "#E3D8FF");
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, W, H);

    ctx.save();
    ctx.strokeStyle = "rgba(110, 82, 201, 0.08)";
    ctx.lineWidth = 1;
    for (let x = 90; x < W; x += 90) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke(); }
    for (let y = 90; y < H; y += 90) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke(); }
    ctx.restore();

    drawHalftoneMatrix(frame, ORCHID, 28, 6.4, 0.25, 0.70, 0.50, (x, y) => {
      const dx = (x - W * 0.5) / (W * 0.62);
      const dy = (y - H * 0.5) / (H * 0.55);
      return clamp(0.26 + 0.74 * Math.sqrt(dx * dx + dy * dy), 0, 1);
    });
  }

  function drawDarkBg(frame, colA = DEEP, colB = "#2E1F63") {
    const g = ctx.createLinearGradient(0, 0, W, H);
    g.addColorStop(0, colA);
    g.addColorStop(0.52, colB);
    g.addColorStop(1, "#3E2984");
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, W, H);

    const kick = beatKick(frame, 6.5);
    const rad = ctx.createRadialGradient(W * 0.5, H * 0.48, 40, W * 0.5, H * 0.48, 620 + kick * 65);
    rad.addColorStop(0, "rgba(182, 152, 255, 0.34)");
    rad.addColorStop(0.6, "rgba(110, 82, 201, 0.12)");
    rad.addColorStop(1, "rgba(27, 18, 58, 0.0)");
    ctx.fillStyle = rad;
    ctx.fillRect(0, 0, W, H);

    drawHalftoneMatrix(frame, LAVENDER, 28, 6.6, 0.21, -0.75, 0.50, (x, y) => {
      const dx = (x - W * 0.5) / (W * 0.65);
      const dy = (y - H * 0.48) / (H * 0.58);
      return clamp(0.30 + 0.70 * Math.sqrt(dx * dx + dy * dy), 0, 1);
    });
  }

  function drawDiamond(x, y, s, fill, stroke = null) {
    ctx.save();
    ctx.translate(x, y);
    ctx.beginPath();
    ctx.moveTo(0, -s); ctx.lineTo(s * 0.72, 0); ctx.lineTo(0, s); ctx.lineTo(-s * 0.72, 0);
    ctx.closePath();
    ctx.fillStyle = fill;
    ctx.fill();
    if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = 1.6; ctx.stroke(); }
    ctx.restore();
  }

  function drawPrismSparkle(x, y, size, rot, fill, alpha = 0.85) {
    ctx.save();
    ctx.globalAlpha = alpha;
    ctx.translate(x, y);
    ctx.rotate(rot);
    ctx.beginPath();
    const inner = size * 0.18;
    for (let i = 0; i < 8; i++) {
      const a = (i * Math.PI) / 4;
      const r = i % 2 === 0 ? size : inner;
      const px = Math.cos(a) * r, py = Math.sin(a) * r;
      if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
    }
    ctx.closePath();
    ctx.fillStyle = fill;
    ctx.fill();
    ctx.restore();
  }

  function drawFakeGptCrestBadge(cx, cy, size, frame, scale = 1.0) {
    if (FAKE_CREST === "none" || scale <= 0.02) return;
    const kick = beatKick(frame, 7.6);
    ctx.save();
    ctx.translate(cx, cy);
    ctx.scale(scale * (1 + kick * 0.035), scale * (1 + kick * 0.035));
    const half = size * 0.5;
    const rad = size * 0.28;

    // Frosted celestial crystal medallion card
    roundRectPath(-half + 5, -half + 7, size, size, rad);
    ctx.fillStyle = "rgba(44, 28, 102, 0.22)"; ctx.fill();
    roundRectPath(-half, -half, size, size, rad);
    ctx.fillStyle = WHITE; ctx.fill();
    ctx.lineWidth = 3.5; ctx.strokeStyle = VIOLET; ctx.stroke();
    roundRectPath(-half + 6, -half + 6, size - 12, size - 12, rad - 5);
    ctx.lineWidth = 1.6; ctx.strokeStyle = LAVENDER; ctx.stroke();

    if (LOGO_PATH && FAKE_CREST === "openai") {
      // Crisp 24x24 vector OpenAI/ChatGPT blossom (evenodd fill-rule)
      const iconSc = (size * 0.68) / 24.0;
      ctx.save();
      ctx.rotate(frame * 0.008);
      ctx.translate(-12 * iconSc, -12 * iconSc);
      ctx.scale(iconSc, iconSc);
      ctx.fillStyle = LOGO_COLOR;
      ctx.fill(LOGO_PATH, "evenodd");
      ctx.restore();
      ctx.restore();
      return;
    }

    // Original 6-petal faceted celestial crystal-knot vortex (playful AI-knot homage, 100% original geometry)
    ctx.save();
    ctx.rotate(frame * 0.012);
    const R = size * 0.34;
    const grad = ctx.createLinearGradient(-R, -R, R, R);
    grad.addColorStop(0, "#8B6CE8");
    grad.addColorStop(0.55, "#6E52C9");
    grad.addColorStop(1, "#432D94");

    // 6 interlocking swept crystal-petal chevrons orbiting a hollow hex-prism center
    for (let i = 0; i < 6; i++) {
      ctx.save();
      ctx.rotate((i * Math.PI) / 3);
      ctx.beginPath();
      ctx.moveTo(0, -R * 0.34);
      ctx.quadraticCurveTo(R * 0.56, -R * 0.88, R * 0.90, -R * 0.26);
      ctx.lineTo(R * 0.58, R * 0.14);
      ctx.quadraticCurveTo(R * 0.38, -R * 0.36, 0, -R * 0.14);
      ctx.closePath();
      ctx.fillStyle = i % 2 === 0 ? grad : ORCHID;
      ctx.fill();
      ctx.lineWidth = 1.8;
      ctx.strokeStyle = WHITE;
      ctx.stroke();
      ctx.restore();
    }

    // Crisp faceted hexagon center with 4-point celestial star spark
    ctx.beginPath();
    for (let i = 0; i < 6; i++) {
      const a = (i * Math.PI) / 3 + Math.PI / 6;
      const px = Math.cos(a) * R * 0.34;
      const py = Math.sin(a) * R * 0.34;
      if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
    }
    ctx.closePath();
    ctx.fillStyle = WHITE;
    ctx.fill();
    ctx.lineWidth = 2.0;
    ctx.strokeStyle = PLUM;
    ctx.stroke();

    drawPrismSparkle(0, 0, R * 0.24, -frame * 0.025, VIOLET, 0.95);
    ctx.restore();
    ctx.restore();
  }

  function drawHeroBrandLockup(yMid, frame, scale = 1.0) {
    if (scale <= 0.02) return;
    const hasBadge = FAKE_CREST !== "none";
    const badgeSz = hasBadge ? 98 : 0;
    const gap = hasBadge ? 22 : 0;
    const fontSize = 68;
    ctx.save();
    ctx.font = `800 ${fontSize}px ${FONT_SERIF}`;
    const textW = ctx.measureText(TITLE_EN).width;
    ctx.restore();
    const totalW = badgeSz + gap + textW;
    const startX = (W - totalW) * 0.5;
    const kick = beatKick(frame, 7.6);
    if (hasBadge) {
      drawFakeGptCrestBadge(startX + badgeSz * 0.5, yMid - 4 - kick * 3, badgeSz, frame, scale);
    }
    const textCx = startX + badgeSz + gap + textW * 0.5;
    drawTitle(TITLE_EN, textCx, yMid + fontSize * 0.33, {
      size: fontSize, color: INK, weight: 800, serif: true,
      shadow: "rgba(166,137,240,0.40)", scale,
    });
  }

  function drawSacredHexRing(cx, cy, radius, frame, darkMode = false) {
    const kick = beatKick(frame, 7.5);
    const r = radius * (1.0 + kick * 0.028);
    const rot = frame * 0.0045;
    ctx.save();
    ctx.translate(cx, cy);

    ctx.save();
    ctx.rotate(rot);
    ctx.strokeStyle = darkMode ? "rgba(214, 196, 255, 0.36)" : "rgba(110, 82, 201, 0.28)";
    ctx.lineWidth = 1.6;
    ctx.setLineDash([7, 10]);
    ctx.beginPath(); ctx.arc(0, 0, r * 1.12, 0, Math.PI * 2); ctx.stroke();
    ctx.setLineDash([]);
    ctx.restore();

    for (let k = 0; k < 2; k++) {
      ctx.save();
      ctx.rotate(rot * (k === 0 ? 1 : -1.35) + k * (Math.PI / 6));
      ctx.strokeStyle = darkMode
        ? (k === 0 ? "rgba(255,255,255,0.30)" : "rgba(166,137,240,0.46)")
        : (k === 0 ? "rgba(110,82,201,0.30)" : "rgba(166,137,240,0.46)");
      ctx.lineWidth = k === 0 ? 2 : 1.5;
      ctx.beginPath();
      for (let i = 0; i < 6; i++) {
        const a = (i * Math.PI) / 3;
        const px = Math.cos(a) * r * (k === 0 ? 1.0 : 0.86);
        const py = Math.sin(a) * r * (k === 0 ? 1.0 : 0.86);
        if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
      }
      ctx.closePath();
      ctx.stroke();
      ctx.restore();
    }

    for (let i = 0; i < 4; i++) {
      const a = rot * 1.6 + (i * Math.PI) / 2;
      drawDiamond(Math.cos(a) * r * 1.12, Math.sin(a) * r * 1.12, 8 + kick * 3, darkMode ? WHITE : VIOLET, darkMode ? ORCHID : WHITE);
    }
    ctx.restore();
  }

  function drawFloatingPrisms(frame, darkMode = false) {
    const kick = beatKick(frame, 8.0);
    const items = [
      [88, 220, 22, 0.015], [990, 230, 24, -0.014], [74, 1520, 20, 0.018],
      [995, 1480, 20, -0.016], [92, 880, 16, 0.02], [980, 920, 18, -0.02],
    ];
    items.forEach(([bx, by, sz, spd], idx) => {
      const x = bx + Math.sin(frame * spd + idx * 1.9) * 14;
      const y = by + Math.cos(frame * spd * 1.2 + idx * 1.3) * 16;
      const col = darkMode ? (idx % 2 === 0 ? WHITE : LAVENDER) : (idx % 2 === 0 ? VIOLET : ORCHID);
      if (idx % 2 === 0) drawPrismSparkle(x, y, sz * (1 + kick * 0.22), frame * spd * 2.2, col, darkMode ? 0.72 : 0.45);
      else drawDiamond(x, y, sz * 0.55 * (1 + kick * 0.18), col);
    });
  }

  function drawGlassCard(x, y, w, h, opts = {}) {
    const r = opts.r ?? 24;
    const dark = !!opts.dark;
    const fill = opts.fill || (dark ? "rgba(28, 19, 62, 0.80)" : "rgba(255, 255, 255, 0.88)");
    const border = opts.border || (dark ? "rgba(214, 196, 255, 0.36)" : "rgba(110, 82, 201, 0.26)");
    ctx.save();
    roundRectPath(x + 6, y + 8, w, h, r);
    ctx.fillStyle = dark ? "rgba(10, 6, 28, 0.44)" : "rgba(72, 50, 140, 0.11)";
    ctx.fill();
    roundRectPath(x, y, w, h, r);
    ctx.fillStyle = fill;
    ctx.fill();
    ctx.lineWidth = opts.lineWidth || 2;
    ctx.strokeStyle = border;
    ctx.stroke();
    ctx.restore();
  }

  function drawGlassPill(text, x, y, opts = {}) {
    const fontSize = opts.fontSize || 24;
    const padX = opts.padX || 26;
    const padY = opts.padY || 12;
    const scale = opts.scale ?? 1.0;
    if (scale <= 0.02) return 0;
    const font = opts.font || `700 ${fontSize}px ${FONT_SANS}`;
    ctx.save();
    ctx.font = font;
    const tw = ctx.measureText(text).width;
    const bw = tw + padX * 2;
    const bh = fontSize + padY * 2;
    const ax = opts.align === "center" ? x : (opts.align === "right" ? x - bw * 0.5 : x + bw * 0.5);
    const ay = y + bh * 0.5;
    ctx.translate(ax, ay);
    ctx.scale(scale, scale);

    roundRectPath(-bw * 0.5 + 3, -bh * 0.5 + 5, bw, bh, bh * 0.5);
    ctx.fillStyle = "rgba(34, 24, 70, 0.16)";
    ctx.fill();
    roundRectPath(-bw * 0.5, -bh * 0.5, bw, bh, bh * 0.5);
    ctx.fillStyle = opts.bg || WHITE;
    ctx.fill();
    ctx.lineWidth = 2;
    ctx.strokeStyle = opts.border || "rgba(110, 82, 201, 0.36)";
    ctx.stroke();

    ctx.fillStyle = opts.fg || INK;
    ctx.font = font;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(text, 0, 1);
    ctx.restore();
    return bw;
  }

  function drawTitle(text, x, y, opts = {}) {
    const scale = opts.scale ?? 1.0;
    if (scale <= 0.02) return;
    ctx.save();
    ctx.translate(x, y);
    ctx.scale(scale, scale);
    ctx.font = `${opts.weight || 800} ${opts.size || 84}px ${opts.serif ? FONT_SERIF : FONT_SANS}`;
    ctx.textAlign = opts.align || "center";
    ctx.textBaseline = "alphabetic";
    if (opts.shadow) {
      ctx.fillStyle = opts.shadow;
      ctx.fillText(text, 4, 5);
    }
    ctx.fillStyle = opts.color || INK;
    ctx.fillText(text, 0, 0);
    ctx.restore();
  }

  function drawCharLayer(im, cx, cy, scale = 1.0, rotDeg = 0, softGlow = false) {
    if (!im) return;
    const dw = im.width * scale;
    const dh = im.height * scale;
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate((rotDeg * Math.PI) / 180);
    if (softGlow) {
      const g = ctx.createRadialGradient(0, 0, 40, 0, 0, Math.max(dw, dh) * 0.45);
      g.addColorStop(0, "rgba(255, 255, 255, 0.45)");
      g.addColorStop(1, "rgba(214, 196, 255, 0.0)");
      ctx.fillStyle = g;
      ctx.beginPath(); ctx.arc(0, 0, Math.max(dw, dh) * 0.45, 0, Math.PI * 2); ctx.fill();
    }
    ctx.drawImage(im, -dw * 0.5, -dh * 0.5, dw, dh);
    ctx.restore();
  }

  function drawReelsChrome(frame, sceneTag, darkMode = false) {
    // Clean gallery hairline + safe-zone top tag & top progress bar (keeps Reels bottom caption zone unobstructed!)
    ctx.save();
    ctx.strokeStyle = darkMode ? "rgba(214, 196, 255, 0.22)" : "rgba(110, 82, 201, 0.18)";
    ctx.lineWidth = 1.5;
    ctx.strokeRect(24, 24, W - 48, H - 48);

    const prog = frame / (TOTAL_FRAMES - 1);
    const kick = beatKick(frame, 8.0);
    ctx.fillStyle = darkMode ? "rgba(255,255,255,0.14)" : "rgba(110,82,201,0.14)";
    ctx.fillRect(54, 108, W - 108, 4);
    ctx.fillStyle = darkMode ? LAVENDER : VIOLET;
    ctx.fillRect(54, 108, (W - 108) * prog, 4);
    drawDiamond(54 + (W - 108) * prog, 110, 6 + kick * 2.5, darkMode ? WHITE : VIOLET, darkMode ? ORCHID : WHITE);

    ctx.font = `700 18px ${FONT_SANS}`;
    ctx.fillStyle = darkMode ? "rgba(232, 220, 255, 0.78)" : "rgba(60, 40, 125, 0.72)";
    ctx.textAlign = "left";
    ctx.fillText(`${TITLE_EN}  /  ${TITLE_JP}`, 54, 92);
    ctx.textAlign = "right";
    ctx.fillText(sceneTag, W - 54, 92);
    ctx.restore();
  }

  function drawHalftoneDiamondWipe(prog, col = VIOLET) {
    ctx.save();
    const cols = 8, rows = 14;
    const cw = W / cols, ch = H / rows;
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        const delay = (r / rows) * 0.44 + (c / cols) * 0.14;
        const p = clamp((prog - delay) / 0.42, 0, 1);
        const tri = p < 0.5 ? (p * 2.0) : ((1.0 - p) * 2.0);
        const sz = tri * Math.max(cw, ch) * 0.90;
        if (sz <= 1.5) continue;
        const cx = (c + 0.5) * cw, cy = (r + 0.5) * ch;
        ctx.fillStyle = (c + r) % 2 === 0 ? col : ORCHID;
        if ((c + r) % 3 === 0) {
          ctx.beginPath(); ctx.arc(cx, cy, sz * 0.78, 0, Math.PI * 2); ctx.fill();
        } else {
          ctx.beginPath();
          ctx.moveTo(cx, cy - sz); ctx.lineTo(cx + sz, cy);
          ctx.lineTo(cx, cy + sz); ctx.lineTo(cx - sz, cy);
          ctx.closePath(); ctx.fill();
        }
      }
    }
    ctx.restore();
  }

  function drawSoftFlash(lf) {
    if (lf < 0 || lf > 6) return;
    ctx.save();
    ctx.fillStyle = `rgba(255, 255, 255, ${(1 - lf / 6) * 0.52})`;
    ctx.fillRect(0, 0, W, H);
    ctx.restore();
  }

  // =========================================================================
  // 8 Vertical 9:16 Scenes (Reels Safe-Zone Aware: top >= 145px, bottom <= 1650px)
  // =========================================================================

  // SCENE 1 (0..199): HERO FULL-BODY REVEAL (Vertical Portrait Showcase!)
  function renderScene1(f) {
    const lf = f;
    const kick = beatKick(f);
    drawLightBg(f);

    // Lower royal amethyst diagonal halftone stage behind full-body dragon maiden!
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(0, 620); ctx.lineTo(W, 495); ctx.lineTo(W, H); ctx.lineTo(0, H); ctx.closePath();
    const g = ctx.createLinearGradient(0, 520, W, H);
    g.addColorStop(0, VIOLET); g.addColorStop(0.55, "#5A3FB3"); g.addColorStop(1, DEEP);
    ctx.fillStyle = g; ctx.fill();
    ctx.save(); ctx.clip();
    drawHalftoneMatrix(f, LAVENDER, 28, 7.6, 0.24, 0.9, 0.65);
    ctx.restore();
    ctx.strokeStyle = WHITE; ctx.lineWidth = 4; ctx.stroke();
    ctx.restore();

    drawSacredHexRing(W * 0.5, 1020, 390, f, true);
    drawFloatingPrisms(f, false);

    // Top editorial header (safely inside Reels top safe zone y=150..460)
    const s1 = spring(lf - 4, 240, 14, 0.46);
    const s2 = spring(lf - 12, 240, 13, 0.46);
    const s2b = spring(lf - 18, 240, 13.5, 0.46);
    drawGlassPill("4K LIVE2D VTUBER MODEL", W * 0.5, 154, { align: "center", bg: VIOLET, fg: WHITE, border: PLUM, fontSize: 22, scale: s1 });
    drawHeroBrandLockup(272, f, s2);
    drawGlassPill(`${TITLE_JP}  ·  ${SUB_JP}`, W * 0.5, 356, { align: "center", bg: PLUM, fg: WHITE, border: LAVENDER, fontSize: 27, padX: 30, padY: 11, scale: s2b });

    // Tall majestic full-body character centered in vertical frame!
    const ent = spring(lf, 240, 12.5, 0.46);
    const charImg = getClipFrame(ASSETS.clip_hero, lf, 200);
    const bob = Math.sin((f / BEAT_F) * Math.PI) * 10 - kick * 12;
    drawCharLayer(charImg, W * 0.5, 1045 + (1 - ent) * 280 + bob, (1.02 + kick * 0.025) * clamp(ent, 0.05, 1.18), Math.sin(f * 0.045) * 1.2, true);

    // Compact safe-zone bottom feature strip (above y=1650 Reels caption zone!)
    const s3 = spring(lf - 30, 240, 14, 0.48);
    drawGlassCard(64, 1510, W - 128, 128, { dark: true, r: 22 });
    ctx.save(); ctx.globalAlpha = clamp(s3, 0, 1); ctx.textAlign = "center";
    ctx.fillStyle = WHITE; ctx.font = `800 25px ${FONT_SANS}`;
    ctx.fillText("Windows .exe + 4K .html + 30-Layer .psd", W * 0.5, 1564);
    ctx.fillStyle = LAVENDER; ctx.font = `700 21px ${FONT_JP}`;
    ctx.fillText("1ドラッグ透過OBS · 6ms軽量カメラ · 全13表情", W * 0.5, 1608);
    ctx.restore();

    drawReelsChrome(f, "01 / REVEAL", false);
    drawSoftFlash(lf);
  }

  // SCENE 2 (200..399): 5-CHANNEL CRYSTAL JELLY EYES MACRO
  function renderScene2(f) {
    const lf = f - 200;
    const kick = beatKick(f);
    drawDarkBg(f);
    drawSacredHexRing(W * 0.5, 690, 395, f, true);
    drawFloatingPrisms(f, true);

    const p1 = spring(lf - 6, 240, 14, 0.48);
    drawGlassPill("EYE PHYSICS / ぷるぷる5層瞳", W * 0.5, 158, { align: "center", bg: VIOLET, fg: WHITE, border: LAVENDER, fontSize: 22, scale: p1 });
    drawTitle("5-Channel Jelly Eyes", W * 0.5, 294, { size: 74, color: WHITE, weight: 800, scale: p1 });

    // Large crystal circular macro eye aperture
    const z = spring(lf, 220, 13, 0.5);
    const charImg = getClipFrame(ASSETS.clip_eyes, lf, 200);
    ctx.save();
    ctx.beginPath(); ctx.arc(W * 0.5, 690, 355 * clamp(z, 0.05, 1.05), 0, Math.PI * 2);
    ctx.fillStyle = PAPER; ctx.fill();
    ctx.save(); ctx.clip();
    drawCharLayer(charImg, W * 0.5, 718, (1.02 + kick * 0.025) * clamp(z, 0.1, 1.15), Math.sin(lf * 0.04) * 1.1);
    ctx.restore();
    ctx.lineWidth = 6; ctx.strokeStyle = LAVENDER; ctx.stroke();
    ctx.lineWidth = 2; ctx.strokeStyle = WHITE;
    ctx.beginPath(); ctx.arc(W * 0.5, 690, 370 * clamp(z, 0.05, 1.05), 0, Math.PI * 2); ctx.stroke();
    ctx.restore();

    // 3 stacked glass spec cards cleanly inside safe zone (y=1140..1620)
    const specs = [
      ["01", "Elastic Iris & Pupil Pulse", "追従バウンス＋呼吸連動の瞳ズーム"],
      ["02", "Lash Flutter & Socket Settle", "まつ毛の繊細な揺れ＆眼窩連動"],
      ["03", "3-Stage Highlight Shimmer", "4秒周期のきらきらハイライト物理"],
    ];
    specs.forEach(([num, en, jp], idx) => {
      const sp = clamp(spring(lf - 20 - idx * 12, 240, 14, 0.48), 0, 1);
      const cy = 1130 + idx * 158;
      ctx.save(); ctx.globalAlpha = sp;
      drawGlassCard(76, cy + (1 - sp) * 35, W - 152, 132, { dark: true, r: 22 });
      drawGlassPill(num, 108, cy + 38 + (1 - sp) * 35, { bg: ORCHID, fg: DEEP, border: WHITE, fontSize: 24, padX: 18, padY: 10 });
      ctx.fillStyle = WHITE; ctx.font = `800 30px ${FONT_SANS}`;
      ctx.fillText(en, 212, cy + 56 + (1 - sp) * 35);
      ctx.fillStyle = LAVENDER; ctx.font = `600 22px ${FONT_JP}`;
      ctx.fillText(jp, 212, cy + 98 + (1 - sp) * 35);
      ctx.restore();
    });

    drawReelsChrome(f, "02 / JELLY EYES", true);
    drawSoftFlash(lf);
  }

  // SCENE 3 (400..599): LIVE A-I-U-E-O LIP-SYNC & HAIR PHYSICS
  function renderScene3(f) {
    const lf = f - 400;
    const kick = beatKick(f);
    drawLightBg(f, "#FBF9FF", "#EAE2FF");
    drawSacredHexRing(W * 0.5, 980, 410, f, false);
    drawFloatingPrisms(f, false);

    const p1 = spring(lf - 6, 240, 14, 0.48);
    drawGlassPill("ANALYTICAL WEBGL2 SDF MOUTH", W * 0.5, 158, { align: "center", bg: VIOLET, fg: WHITE, border: PLUM, fontSize: 21, scale: p1 });
    drawTitle("A·I·U·E·O Lip-Sync", W * 0.5, 290, { size: 78, color: INK, weight: 800, scale: p1 });

    // Beat-locked 5 vowel orbs across top middle
    const activeIdx = Math.min(4, Math.floor(lf / 40));
    const vowels = [["A", "あ"], ["I", "い"], ["U", "う"], ["E", "え"], ["O", "お"]];
    vowels.forEach(([en, jp], idx) => {
      const isAct = idx === activeIdx;
      const sc = spring(lf - 10 - idx * 5, 250, 13, 0.45) * (isAct ? 1.14 + kick * 0.05 : 0.94);
      const cx = 164 + idx * 188;
      const cy = 398;
      ctx.save(); ctx.translate(cx, cy);
      ctx.scale(clamp(sc, 0.01, 1.3), clamp(sc, 0.01, 1.3));
      ctx.beginPath(); ctx.arc(0, 0, 62, 0, Math.PI * 2);
      ctx.fillStyle = isAct ? VIOLET : WHITE; ctx.fill();
      ctx.lineWidth = isAct ? 4 : 2.5; ctx.strokeStyle = isAct ? LAVENDER : "rgba(110,82,201,0.35)"; ctx.stroke();
      ctx.fillStyle = isAct ? WHITE : INK; ctx.font = `800 44px ${FONT_SANS}`;
      ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.fillText(en, 0, -10);
      ctx.fillStyle = isAct ? LAVENDER : MUTED; ctx.font = `700 22px ${FONT_JP}`; ctx.fillText(jp, 0, 26);
      ctx.restore();
    });

    const charImg = getClipFrame(ASSETS.clip_lipsync, lf, 200);
    const enter = spring(lf, 220, 13, 0.48);
    drawCharLayer(charImg, W * 0.5, 1020 - kick * 8, (1.14 + kick * 0.025) * clamp(enter, 0.1, 1.15), 0, true);

    drawGlassCard(68, 1470, W - 136, 165, { r: 24 });
    ctx.save(); ctx.textAlign = "center";
    ctx.fillStyle = INK; ctx.font = `800 27px ${FONT_SANS}`;
    ctx.fillText("6ms Webcam + VTS 8001 + Silky Hair Physics", W * 0.5, 1532);
    ctx.fillStyle = MUTED; ctx.font = `700 22px ${FONT_JP}`;
    ctx.fillText("前髪・横髪・後ろ髪・エルフ耳揺れ＆ドラゴン角着脱対応", W * 0.5, 1584);
    ctx.restore();

    drawReelsChrome(f, "03 / LIP-SYNC & HAIR", false);
    drawSoftFlash(lf);
  }

  // SCENE 4 (600..899): 6 RAPID-FIRE EXPRESSIONS (50f = 2 beats each!)
  function renderScene4(f) {
    const lf = f - 600;
    const seg = Math.min(5, Math.floor(lf / 50));
    const segF = lf % 50;
    const kick = beatKick(f, 8.0);
    const cards = [
      { key: "Ctrl + 1", title: "Happy (^ ^)", jp: "笑顔・にっこり",    dark: false, bgA: "#FAF7FF", bgB: "#E6DCFF" },
      { key: "Ctrl + 3", title: "Wide-Eyed",   jp: "びっくり・見開き",  dark: true,  bgA: "#2E1E66", bgB: "#6E52C9" },
      { key: "Ctrl + 5", title: "Blush",       jp: "照れ・ほっぺ染め",  dark: false, bgA: "#FFF8FC", bgB: "#F6E2FF" },
      { key: "Ctrl + 4", title: "Half-Closed", jp: "ジト目・半目",      dark: true,  bgA: "#221846", bgB: "#4C3799" },
      { key: "Ctrl + 6", title: "Gloom",       jp: "青ざめ・ガーン",    dark: true,  bgA: "#160F33", bgB: "#33226E" },
      { key: "Ctrl + -", title: "Mini Chibi",  jp: "ミニ化・ちびモード", dark: false, bgA: "#F8F4FF", bgB: "#DFD1FF" },
    ];
    const c = cards[seg];
    if (c.dark) drawDarkBg(f, c.bgA, c.bgB);
    else drawLightBg(f, c.bgA, c.bgB);

    drawSacredHexRing(W * 0.5, 920, 410, f, c.dark);
    drawHalftoneMatrix(f, c.dark ? WHITE : VIOLET, 26, 7.2, c.dark ? 0.16 : 0.18, seg % 2 === 0 ? 1.1 : -1.1, 0.7);
    drawFloatingPrisms(f, c.dark);

    drawGlassPill("13 EXPRESSIONS · GLOBAL HOTKEYS", W * 0.5, 152, {
      align: "center", bg: c.dark ? "rgba(255,255,255,0.14)" : WHITE,
      fg: c.dark ? WHITE : INK, border: c.dark ? LAVENDER : ORCHID, fontSize: 22, padX: 28, padY: 11,
    });

    const charImg = getClipFrame(ASSETS.clip_exprs, lf, 300);
    const pop = spring(segF, 270, 12, 0.42);
    drawCharLayer(charImg, W * 0.5, 890 + (1 - pop) * 70 - kick * 10, (1.14 + kick * 0.025) * clamp(pop, 0.2, 1.18), 0, true);

    // Floating expression glass card cleanly inside safe zone (y=1310..1580)
    const tp = spring(segF - 2, 260, 13, 0.44);
    drawGlassCard(76, 1310, W - 152, 260, { dark: c.dark, r: 28 });
    drawGlassPill(`[ ${c.key} ]`, W * 0.5, 1344, {
      align: "center", bg: c.dark ? LAVENDER : VIOLET, fg: c.dark ? DEEP : WHITE,
      border: WHITE, fontSize: 26, font: `800 26px ${FONT_MONO}`, scale: tp,
    });
    drawTitle(c.title, W * 0.5, 1480, { size: 78, color: c.dark ? WHITE : INK, weight: 800, scale: tp });
    ctx.save(); ctx.globalAlpha = clamp(tp, 0, 1); ctx.textAlign = "center";
    ctx.fillStyle = c.dark ? LAVENDER : VIOLET; ctx.font = `700 32px ${FONT_JP}`;
    ctx.fillText(c.jp, W * 0.5, 1536);
    ctx.restore();

    for (let i = 0; i < 6; i++) {
      const px = W * 0.5 - 125 + i * 50;
      const act = i === seg;
      drawDiamond(px, 1624, act ? 14 : 9, act ? (c.dark ? WHITE : VIOLET) : (c.dark ? "rgba(255,255,255,0.28)" : "rgba(110,82,201,0.25)"));
    }

    drawReelsChrome(f, `04 / EXPRESSION ${seg + 1}/6`, c.dark);
    drawSoftFlash(segF);
  }

  // SCENE 5 (900..1099): LIGHT ATELIER 4K PAINT STUDIO
  function renderScene5(f) {
    const lf = f - 900;
    const kick = beatKick(f);
    drawLightBg(f, "#FFFFFF", "#EFE9FF");
    drawFloatingPrisms(f, false);

    const p1 = spring(lf - 6, 240, 14, 0.48);
    drawGlassPill("BUILT-IN LIGHT MODE EDITOR", W * 0.5, 158, { align: "center", bg: VIOLET, fg: WHITE, border: PLUM, fontSize: 22, scale: p1 });
    drawTitle("Live 4K Layer Paint", W * 0.5, 294, { size: 76, color: INK, weight: 800, scale: p1 });

    // Clean crisp 16:10 Light Mode Paint screenshot centered large
    const uiImg = getClipFrame(ASSETS.clip_paint_ui, lf, 200);
    const ent = spring(lf, 220, 13.5, 0.5);
    const fw = 968, fh = 605, fx = (W - fw) * 0.5, fy = 355;
    ctx.save();
    ctx.translate(fx + fw * 0.5, fy + fh * 0.5);
    const sc = clamp(ent, 0.2, 1.04) * (1 + kick * 0.008);
    ctx.scale(sc, sc);
    roundRectPath(-fw * 0.5 + 8, -fh * 0.5 + 12, fw, fh, 22);
    ctx.fillStyle = "rgba(58, 38, 120, 0.14)"; ctx.fill();
    roundRectPath(-fw * 0.5, -fh * 0.5, fw, fh, 22);
    ctx.fillStyle = WHITE; ctx.fill();
    ctx.save();
    roundRectPath(-fw * 0.5 + 6, -fh * 0.5 + 6, fw - 12, fh - 12, 18); ctx.clip();
    if (uiImg) ctx.drawImage(uiImg, -fw * 0.5 + 6, -fh * 0.5 + 6, fw - 12, fh - 12);
    ctx.restore();
    roundRectPath(-fw * 0.5, -fh * 0.5, fw, fh, 22);
    ctx.lineWidth = 3; ctx.strokeStyle = VIOLET; ctx.stroke();
    ctx.restore();

    // 4 stacked feature cards cleanly in safe zone (y=1020..1620)
    const perks = [
      ["Paint All " + LAYER_CNT + " Parts Live", "全" + LAYER_CNT + "パーツ直接ペイント＆左右対称"],
      ["Halftone, Airbrush & Alpha Lock", "網点ブラシ・透明保護・色調補正"],
      ["1-Click Save Updated .HTML", "編集結果をそのままオフラインHTML保存"],
    ];
    perks.forEach(([en, jp], idx) => {
      const pp = clamp(spring(lf - 18 - idx * 10, 240, 14, 0.48), 0, 1);
      const py = 1020 + idx * 172;
      ctx.save(); ctx.globalAlpha = pp;
      drawGlassCard(68, py + (1 - pp) * 32, W - 136, 144, { r: 22 });
      drawDiamond(114, py + 58 + (1 - pp) * 32, 10, idx % 2 === 0 ? VIOLET : ORCHID);
      ctx.fillStyle = INK; ctx.font = `800 30px ${FONT_SANS}`;
      ctx.fillText(en, 150, py + 62 + (1 - pp) * 32);
      ctx.fillStyle = MUTED; ctx.font = `600 22px ${FONT_JP}`;
      ctx.fillText(jp, 150, py + 106 + (1 - pp) * 32);
      ctx.restore();
    });

    drawReelsChrome(f, "05 / LIGHT ATELIER PAINT", false);
    drawSoftFlash(lf);
  }

  // SCENE 6 (1100..1299): 4-STEP ZERO-ADMIN .EXE & OBS WORKFLOW (50f each)
  function renderScene6(f) {
    const lf = f - 1100;
    const step = Math.min(3, Math.floor(lf / 50));
    const stepF = lf % 50;
    const kick = beatKick(f);
    drawDarkBg(f, "#181036", "#2E2068");
    drawFloatingPrisms(f, true);

    const titles = [
      "0px Transparent Popup",
      "1-Drag True-Alpha OBS",
      "6ms Cam + VTS FaceID",
      "Global In-Game Hotkeys",
    ];
    const subs = [
      "Stays under games · Scroll wheel resizes with zero crop",
      "Drag green button into OBS · No Chroma Key needed",
      "Built-in CPU Webcam + VTube Studio Port 8001",
      "Ctrl+1..= works inside fullscreen games · 0% GPU pause",
    ];

    drawGlassPill(`STEP ${step + 1} / 4  ·  WINDOWS .EXE (ZERO ADMIN)`, W * 0.5, 156, {
      align: "center", bg: VIOLET, fg: WHITE, border: LAVENDER, fontSize: 22, padX: 28,
    });
    drawTitle(titles[step], W * 0.5, 294, { size: 70, color: WHITE, weight: 800 });

    const stPop = spring(stepF, 240, 14, 0.46);
    if (step === 0) {
      const pulseSc = 0.88 + 0.16 * Math.sin((stepF / 50) * Math.PI);
      drawSacredHexRing(W * 0.5, 890, 360 * pulseSc, f, true);
      const charImg = getClipFrame(ASSETS.clip_obs_live, lf, 200);
      drawCharLayer(charImg, W * 0.5, 910, 1.02 * pulseSc * clamp(stPop, 0.2, 1.1), 0, true);
      drawGlassPill("SCROLL WHEEL: ZERO-CROP RESIZE", W * 0.5, 360, {
        align: "center", bg: WHITE, fg: INK, border: ORCHID, fontSize: 22, scale: stPop,
      });
    } else {
      const uiShot = step === 1 ? ASSETS.clip_streamer_ui[0]
                   : step === 2 ? (ASSETS.clip_streamer_ui[2] || ASSETS.clip_streamer_ui[3])
                   : (ASSETS.clip_streamer_ui[4] || ASSETS.clip_streamer_ui[0]);
      drawGlassCard(56, 360, W - 112, 620, { dark: true, r: 24 });
      if (uiShot) {
        const sc = Math.min((W - 140) / uiShot.width, 592 / uiShot.height);
        const dw = uiShot.width * sc, dh = uiShot.height * sc;
        ctx.save();
        roundRectPath((W - dw) * 0.5, 360 + (620 - dh) * 0.5, dw, dh, 16); ctx.clip();
        ctx.drawImage(uiShot, (W - dw) * 0.5, 360 + (620 - dh) * 0.5, dw, dh);
        ctx.restore();
      }
      const charImg = getClipFrame(ASSETS.clip_obs_live, lf, 200);
      drawSacredHexRing(W * 0.5, 1265, 220, f, true);
      drawCharLayer(charImg, W * 0.5, 1295 - kick * 8, 0.66, 0, true);
    }

    drawGlassCard(64, 1500, W - 128, 120, { dark: true, r: 22 });
    ctx.save(); ctx.textAlign = "center"; ctx.fillStyle = LAVENDER; ctx.font = `700 24px ${FONT_SANS}`;
    ctx.fillText(subs[step], W * 0.5, 1568);
    ctx.restore();

    drawReelsChrome(f, `06 / WORKFLOW ${step + 1}/4`, true);
    drawSoftFlash(stepF);
  }

  // SCENE 7 (1300..1599, 3 full bars): LIVE OBS DEBUT STREAM WITH REAL 22-BAND FFT!
  function renderScene7(f) {
    const lf = f - 1300;
    const dur = TOTAL_FRAMES >= 2000 ? 300 : 200;
    const kick = beatKick(f);
    drawDarkBg(f, "#170F34", "#31216E");
    drawFloatingPrisms(f, true);

    // Top live stream bar
    drawGlassCard(56, 148, W - 112, 66, { dark: true, r: 16 });
    ctx.fillStyle = "#F43F5E";
    ctx.beginPath(); ctx.arc(92, 181, 9, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = WHITE; ctx.font = `800 22px ${FONT_SANS}`; ctx.textBaseline = "middle";
    ctx.fillText("LIVE  //  OBS TRUE ALPHA", 114, 182);
    const viewers = 1420 + Math.floor(lf * 1.5);
    ctx.textAlign = "right"; ctx.fillStyle = LAVENDER;
    ctx.fillText(`${viewers.toLocaleString()} WATCHING`, W - 82, 182);
    ctx.textAlign = "left"; ctx.textBaseline = "alphabetic";

    // Upper stream canvas with REAL 22-band Flow Music FFT visualizer + halftone
    drawGlassCard(56, 236, W - 112, 410, { dark: true, r: 24 });
    ctx.save();
    roundRectPath(66, 246, W - 132, 390, 18);
    const sg = ctx.createLinearGradient(66, 246, W - 66, 636);
    sg.addColorStop(0, "#3D2885"); sg.addColorStop(0.55, "#6E52C9"); sg.addColorStop(1, "#B297F5");
    ctx.fillStyle = sg; ctx.fill();
    ctx.clip();
    drawHalftoneMatrix(f, WHITE, 24, 5.5, 0.18, 1.1, -0.5);
    for (let b = 0; b < 22; b++) {
      const energy = audioBand(f, b);
      const bh = 26 + energy * 205 * (0.85 + kick * 0.25);
      ctx.fillStyle = b % 2 === 0 ? "rgba(255,255,255,0.82)" : "rgba(214,196,255,0.68)";
      roundRectPath(86 + b * 41, 616 - bh, 26, bh, 8); ctx.fill();
    }
    drawGlassPill(LIVE_TITLE, 94, 276, { bg: WHITE, fg: INK, border: LAVENDER, fontSize: 24, padX: 22 });
    ctx.restore();

    // Live transparent ChatGPT Persona large in center!
    drawSacredHexRing(W * 0.5, 1020, 360, f, true);
    const charImg = getClipFrame(ASSETS.clip_obs_live, lf, dur);
    drawCharLayer(charImg, W * 0.5, 1055 - kick * 12, 1.04 + audioRms(f) * 0.03, Math.sin(lf * 0.05) * 1.1, true);

    // Compact multilingual live chat above Reels bottom safe zone (y=1390..1625)
    drawGlassCard(56, 1390, W - 112, 235, { dark: true, r: 22 });
    const chats = [
      { u: "MochiVT", c: LAVENDER, msg: "Pastel hair shading & crystal eyes are unreal!!" },
      { u: "ゆきみ",  c: WHITE,    msg: "白銀ドラゴン娘かわいすぎる！！OBS透過も綺麗！" },
      { u: "小鲸鱼",  c: BLUSH,    msg: "角和盘扣发饰一键开关太方便，口型超自然！" },
      { u: "하늘별",  c: ORCHID,   msg: "VTS 연동이랑 4K 페인트까지 바로 되네요 최고!" },
    ];
    chats.forEach((ch, idx) => {
      const cp = clamp(spring(lf - 14 - idx * 14, 240, 14, 0.48), 0, 1);
      const cy = 1442 + idx * 50;
      ctx.save(); ctx.globalAlpha = cp;
      ctx.fillStyle = ch.c; ctx.font = `800 22px ${FONT_JP}`; ctx.fillText(ch.u + ":", 84, cy);
      const uw = ctx.measureText(ch.u + ": ").width;
      ctx.fillStyle = "rgba(255,255,255,0.92)"; ctx.font = `600 22px ${FONT_JP}`;
      ctx.fillText(ch.msg, 90 + uw, cy);
      ctx.restore();
    });

    drawReelsChrome(f, "07 / LIVE OBS DEBUT", true);
    drawSoftFlash(lf);
  }

  // SCENE 8 (1600..1999): 4 LANGUAGES + 30-LAYER 4K PSD -> GRAND FINALE WINK!
  function renderScene8(f) {
    const startF = TOTAL_FRAMES >= 2000 ? 1600 : 1500;
    const totalDur = TOTAL_FRAMES - startF;
    const splitF = TOTAL_FRAMES >= 2000 ? 200 : 100;
    const lf = f - startF;
    const isFinale = lf >= splitF;
    const finF = lf - splitF;
    const kick = beatKick(f);

    drawLightBg(f, "#FCF9FF", "#ECE4FF");
    // Lower royal amethyst halftone backdrop behind finale character!
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(0, 740); ctx.lineTo(W, 630); ctx.lineTo(W, H); ctx.lineTo(0, H); ctx.closePath();
    const g = ctx.createLinearGradient(0, 680, W, H);
    g.addColorStop(0, VIOLET); g.addColorStop(1, DEEP);
    ctx.fillStyle = g; ctx.fill();
    ctx.save(); ctx.clip();
    drawHalftoneMatrix(f, LAVENDER, 28, 7.6, 0.25, -0.85, 0.6);
    ctx.restore();
    ctx.strokeStyle = WHITE; ctx.lineWidth = 4; ctx.stroke();
    ctx.restore();

    drawFloatingPrisms(f, false);

    if (!isFinale) {
      const p1 = spring(lf - 4, 240, 14, 0.46);
      drawGlassPill("4 LANGUAGES + FREE 4K PSD", W * 0.5, 152, { align: "center", bg: VIOLET, fg: WHITE, border: PLUM, fontSize: 22, scale: p1 });
      drawTitle(`4K ${LAYER_CNT}-Layer PSD`, W * 0.5, 284, { size: 78, color: INK, weight: 800, scale: p1 });

      const langs = ["ENGLISH", "日本語", "中文", "한국어"];
      langs.forEach((l, i) => {
        const sp = spring(lf - 10 - i * 6, 250, 13, 0.45);
        drawGlassPill(l, 154 + i * 256, 326, {
          align: "center", bg: i % 2 === 0 ? WHITE : VIOLET, fg: i % 2 === 0 ? INK : WHITE,
          border: ORCHID, fontSize: 25, padX: 26, padY: 10, scale: sp,
        });
      });

      // 4 crisp crystal PSD polaroids in a clean 2x2 grid over upper/mid canvas
      const parts = [
        { key: "bangs_center",   label: "Bangs" },
        { key: "eye_l_iris",     label: "Jelly Iris" },
        { key: "extra_headband", label: HW_LABEL },
        { key: "body",           label: "4K Outfit" },
      ];
      parts.forEach((pt, idx) => {
        const im = ASSETS.psd_thumbs[pt.key];
        const cp = spring(lf - 20 - idx * 6, 250, 13, 0.45);
        if (!im || cp <= 0.02) return;
        const col = idx % 2, row = Math.floor(idx / 2);
        const cx = 310 + col * 460;
        const cy = 620 + row * 390 - kick * 6;
        ctx.save(); ctx.translate(cx, cy); ctx.scale(cp, cp);
        drawGlassCard(-185, -165, 370, 330, { r: 24 });
        const sc = Math.min(310 / im.width, 235 / im.height);
        ctx.drawImage(im, -im.width * sc * 0.5, -im.height * sc * 0.5 - 18, im.width * sc, im.height * sc);
        ctx.fillStyle = INK; ctx.font = `800 24px ${FONT_SANS}`; ctx.textAlign = "center";
        ctx.fillText(pt.label, 0, 142);
        ctx.restore();
      });

      drawGlassPill("Procreate / Clip Studio Paint / Photoshop / Cubism Self-Rig", W * 0.5, 1475, {
        align: "center", bg: WHITE, fg: INK, border: LAVENDER, fontSize: 22, padX: 26, padY: 14,
      });
    } else {
      const p1 = spring(finF, 240, 13, 0.44);
      const p2 = spring(finF - 8, 240, 13, 0.44);
      const p3 = spring(finF - 18, 240, 14, 0.46);

      drawGlassPill("FREE 4K PSD + FULL MODEL PACK", W * 0.5, 152, { align: "center", bg: VIOLET, fg: WHITE, border: PLUM, fontSize: 22, scale: p1 });
      drawHeroBrandLockup(270, f, p1);
      drawGlassPill(`${TITLE_JP}  ·  ${SUB_JP}`, W * 0.5, 354, { align: "center", bg: PLUM, fg: WHITE, border: LAVENDER, fontSize: 27, padX: 30, padY: 11, scale: p2 });

      drawSacredHexRing(W * 0.5, 955, 375, f, true);
      const charImg = getClipFrame(ASSETS.clip_finale, lf, totalDur);
      drawCharLayer(charImg, W * 0.5, 985 - kick * 12, 0.98 + kick * 0.025, Math.sin(lf * 0.05) * 1.2, true);

      // Honest disclosure safely inside Reels bottom safe zone (y=1370..1635)
      drawGlassCard(64, 1370, W - 128, 250, { r: 24 });
      ctx.save(); ctx.globalAlpha = clamp(p3, 0, 1); ctx.textAlign = "center";
      ctx.fillStyle = INK; ctx.font = `800 26px ${FONT_SANS}`;
      ctx.fillText(`Windows .exe + 4K .html + ${LAYER_CNT}-Layer .psd`, W * 0.5, 1424);
      ctx.fillStyle = MUTED; ctx.font = `700 21px ${FONT_JP}`;
      ctx.fillText("1ドラッグ透過OBS · VTS連携 · 4Kペイント · 4言語PDF", W * 0.5, 1466);

      roundRectPath(100, 1492, W - 200, 56, 12);
      ctx.fillStyle = MIST; ctx.fill(); ctx.strokeStyle = ORCHID; ctx.lineWidth = 2; ctx.stroke();
      ctx.fillStyle = PLUM; ctx.font = `800 21px ${FONT_JP}`;
      ctx.fillText("※ NO .MOC3 (.moc3なし) — Standalone .exe / .html", W * 0.5, 1528);

      ctx.fillStyle = VIOLET; ctx.font = `800 24px ${FONT_SANS}`;
      ctx.fillText("4 LANGUAGES  ·  EN / 日本語 / 中文 / 한국어", W * 0.5, 1594);
      ctx.restore();
      drawSoftFlash(finF);
    }

    drawReelsChrome(f, isFinale ? "08 / FULL MODEL PACK" : "08 / 4K PSD", false);
    if (!isFinale) drawSoftFlash(lf);
  }

  const S8_START = TOTAL_FRAMES >= 2000 ? 1600 : 1500;
  const CUT_FRAMES = [200, 400, 600, 900, 1100, 1300, S8_START];

  window.__renderShowcaseFrame = (frame) => {
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    if (frame < 200) renderScene1(frame);
    else if (frame < 400) renderScene2(frame);
    else if (frame < 600) renderScene3(frame);
    else if (frame < 900) renderScene4(frame);
    else if (frame < 1100) renderScene5(frame);
    else if (frame < 1300) renderScene6(frame);
    else if (frame < S8_START) renderScene7(frame);
    else renderScene8(frame);

    for (const cf of CUT_FRAMES) {
      const dt = frame - cf;
      if (dt >= -9 && dt <= 9) {
        drawHalftoneDiamondWipe((dt + 9) / 18.0, cf % 400 === 0 ? VIOLET : PLUM);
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
    html_out = COMPOSER_HTML.replace("/*__VERT_CFG__*/ {}", cfg_json, 1)
    hits = EMOJI_RE.findall(html_out)
    assert not hits, f"Emoji detected in vertical compositor HTML: {hits[:5]}"
    (clips_dir / "composer_celestial_vertical.html").write_text(html_out, encoding="utf-8")
    handler = functools.partial(_QuietHandler, directory=str(clips_dir))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, port


def render_vertical_video(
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
        run_cfg["bpm"] = float(amap.get("bpm", run_cfg.get("bpm", 143.99)))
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

    s8_start = 1600 if total_frames >= 2000 else 1500
    qa_sample_frames = {
        135, 290, 475, 625,
        675, 725, 875, 1030,
        1125, 1175, 1225, 1275,
        1390, 1520, s8_start + 95, total_frames - 45,
    }
    qa_images: list[tuple[int, bytes]] = []

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})
            page.goto(f"http://127.0.0.1:{port}/composer_celestial_vertical.html", wait_until="domcontentloaded")
            loaded = page.evaluate("() => window.__preloadAll()")
            print(f"[vertical] Preloaded {loaded['loaded']} assets (real_audio_sync={loaded['hasAudio']}, frames={total_frames}) in {time.time() - t0:.1f}s", flush=True)

            for frame in range(total_frames):
                page.evaluate("(f) => window.__renderShowcaseFrame(f)", frame)
                jpg_bytes = page.screenshot(type="jpeg", quality=93)
                proc.stdin.write(jpg_bytes)
                if frame in qa_sample_frames:
                    qa_images.append((frame, jpg_bytes))
                if (frame + 1) % 300 == 0 or frame == total_frames - 1:
                    print(f"[vertical] {frame + 1}/{total_frames} frames ({(frame + 1) / total_frames * 100:.0f}%, {time.time() - t0:.1f}s)", flush=True)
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

    print(f"[vertical] Rendered 9:16 1080x1920@60 -> {out_mp4} ({out_mp4.stat().st_size / (1024*1024):.2f} MB in {time.time() - t0:.1f}s)", flush=True)

    if storyboard_png and qa_images:
        import io
        cols, rows = 8, 2
        tw, th = 270, 480
        grid = Image.new("RGB", (cols * tw, rows * th), (27, 18, 58))
        for idx, (_, raw) in enumerate(sorted(qa_images)[: cols * rows]):
            im = Image.open(io.BytesIO(raw)).resize((tw, th), Image.Resampling.LANCZOS)
            grid.paste(im, ((idx % cols) * tw, (idx // cols) * th))
        storyboard_png.parent.mkdir(parents=True, exist_ok=True)
        grid.save(storyboard_png, quality=92)
        print(f"[vertical] Saved 8x2 vertical storyboard QA grid -> {storyboard_png}")

    return out_mp4


def main() -> None:
    ap = argparse.ArgumentParser(description="Render 9:16 1080x1920@60fps Instagram Reels / Shorts Celestial Halftone Video")
    ap.add_argument("--clips", required=True)
    ap.add_argument("--bgm", required=True)
    ap.add_argument("--audio-map", default=None)
    ap.add_argument("--bpm", type=float, default=143.99)
    ap.add_argument("--out", required=True)
    ap.add_argument("--storyboard", default=None)
    ap.add_argument("--title-en", default="ChatGPT Persona")
    ap.add_argument("--title-jp", default="白銀ドラゴン娘")
    ap.add_argument("--sub-jp", default="Live2Dモデル")
    ap.add_argument("--live-title", default=None)
    ap.add_argument("--layer-count", type=int, default=30)
    ap.add_argument("--headwear-label", default="Dragon Horns")
    ap.add_argument("--crest-style", choices=["none", "celestial_knot", "openai"], default="celestial_knot")
    ap.add_argument("--logo-color", default="#1D1736")
    ap.add_argument("--palette-json", default=None)
    args = ap.parse_args()

    OPENAI_PATH = (
        "M9.205 8.658v-2.26c0-.19.072-.333.238-.428l4.543-2.616c.619-.357 1.356-.523 "
        "2.117-.523 2.854 0 4.662 2.212 4.662 4.566 0 .167 0 .357-.024.547l-4.71-2.759"
        "a.797.797 0 00-.856 0l-5.97 3.473zm10.609 8.8V12.06c0-.333-.143-.57-.429-.737"
        "l-5.97-3.473 1.95-1.118a.433.433 0 01.476 0l4.543 2.617c1.309.76 2.189 2.378 "
        "2.189 3.948 0 1.808-1.07 3.473-2.76 4.163zM7.802 12.703l-1.95-1.142c-.167-.095"
        "-.239-.238-.239-.428V5.899c0-2.545 1.95-4.472 4.591-4.472 1 0 1.927.333 2.712.928"
        "L8.23 5.067c-.285.166-.428.404-.428.737v6.898zM12 15.128l-2.795-1.57v-3.33L12 "
        "8.658l2.795 1.57v3.33L12 15.128zm1.796 7.23c-1 0-1.927-.332-2.712-.927l4.686-2.712"
        "c.285-.166.428-.404.428-.737v-6.898l1.974 1.142c.167.095.238.238.238.428v5.233"
        "c0 2.545-1.974 4.472-4.614 4.472zm-5.637-5.303l-4.544-2.617c-1.308-.761-2.188-2.378"
        "-2.188-3.948A4.482 4.482 0 014.21 6.327v5.423c0 .333.143.571.428.738l5.947 3.449"
        "-1.95 1.118a.432.432 0 01-.476 0zm-.262 3.9c-2.688 0-4.662-2.021-4.662-4.519 0-.19"
        ".024-.38.047-.57l4.686 2.71c.286.167.571.167.856 0l5.97-3.448v2.26c0 .19-.07.333"
        "-.237.428l-4.543 2.616c-.619.357-1.356.523-2.117.523zm5.899 2.83a5.947 5.947 0 00"
        "5.827-4.756C22.287 18.339 24 15.84 24 13.296c0-1.665-.713-3.282-1.998-4.448.119-.5"
        ".19-.999.19-1.498 0-3.401-2.759-5.947-5.946-5.947-.642 0-1.26.095-1.88.31A5.962 "
        "5.962 0 0010.205 0a5.947 5.947 0 00-5.827 4.757C1.713 5.447 0 7.945 0 10.49c0 1.666"
        ".713 3.283 1.998 4.448-.119.5-.19 1-.19 1.499 0 3.401 2.759 5.946 5.946 5.946.642 "
        "0 1.26-.095 1.88-.309a5.96 5.96 0 004.162 1.713z"
    )

    pal = json.loads(Path(args.palette_json).read_text(encoding="utf-8")) if args.palette_json else {}
    cfg = {
        "bpm": args.bpm,
        "titleEn": args.title_en,
        "titleJp": args.title_jp,
        "subJp": args.sub_jp,
        "liveTitle": args.live_title or f"LIVE // {args.title_en}",
        "layerCount": args.layer_count,
        "headwearLabel": args.headwear_label,
        "crestStyle": args.crest_style,
        "logoPath": OPENAI_PATH if args.crest_style == "openai" else "",
        "logoColor": args.logo_color,
        "palette": pal,
    }
    render_vertical_video(
        clips_dir=Path(args.clips).resolve(),
        bgm_wav=Path(args.bgm).resolve(),
        out_mp4=Path(args.out).resolve(),
        storyboard_png=Path(args.storyboard).resolve() if args.storyboard else None,
        cfg=cfg,
        audio_map_json=Path(args.audio_map).resolve() if args.audio_map else None,
    )


if __name__ == "__main__":
    main()
