"""
Live2dMaker — Celestial Crystal Atelier 1080p60 Anime Motion-Graphics Video Renderer.

A distinct, luminous editorial anime PV template (frosted glassmorphism, 1px silver
hairline architecture, rotating hexagonal knot geometry, crystal prism bokeh, expanding
diamond-curtain wipes, and beat-locked Flow Music / Lyria BGM integration) designed
for pastel / celestial VTuber models such as ChatGPT Persona.

Zero emojis, 100% deterministic frame derivation (0..1799 @ 60fps = 30.000s),
exact 144 BPM beat sync (25.000 frames/beat, 100.000 frames/bar).
"""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import re
import subprocess
import threading
import time
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

WIDTH = 1920
HEIGHT = 1080
FPS = 60
DEFAULT_TOTAL_FRAMES = 1800  # Overridden automatically by --audio-map (e.g. 2000f = 33.33s = 20 exact bars)

EMOJI_RE = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0E\uFE0F\u200D\u2B50\u2B55\u231A-\u23FA]")

COMPOSER_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<title>Live2dMaker Celestial Crystal Atelier Showcase</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body {
    width: 1920px;
    height: 1080px;
    overflow: hidden;
    background: #1A1238;
    font-family: "Segoe UI", "Yu Gothic", "Microsoft YaHei", "Malgun Gothic", sans-serif;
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

  const W = 1920, H = 1080, FPS = 60;
  const CFG = /*__CELESTIAL_CFG__*/ {};
  const TOTAL_FRAMES = Number(CFG.totalFrames || 1800);
  const BPM = Number(CFG.bpm || 144);
  const BEAT_F = (FPS * 60.0) / BPM;  // 25.002 frames/beat @ 143.99 BPM
  const PAL = CFG.palette || {};
  let AUDIO_MAP = null;

  // Celestial Silver-Lavender Editorial Palette (zero clashing accents)
  const PAPER      = PAL.paper      || "#FAF7FF";
  const MIST       = PAL.mist       || "#EDE6FF";
  const LAVENDER   = PAL.lavender   || "#D6C4FF";
  const ORCHID     = PAL.orchid     || "#A689F0";
  const VIOLET     = PAL.violet     || "#6E52C9";
  const PLUM       = PAL.plum       || "#3C287D";
  const DEEP       = PAL.deep       || "#1B123A";
  const INK        = PAL.ink        || "#221846";
  const MUTED      = PAL.muted      || "#5E528A";
  const BLUSH      = PAL.blush      || "#F29BC6";
  const WHITE      = "#FFFFFF";

  const TITLE_EN   = CFG.titleEn    || "ChatGPT Persona";
  const TITLE_JP   = CFG.titleJp    || "白銀ドラゴン娘";
  const SUB_JP     = CFG.subJp      || "4K 全身 Live2D VTuberモデル";
  const LIVE_TITLE = CFG.liveTitle  || "LIVE // ChatGPT Persona Debut Stream";
  const LAYER_CNT  = CFG.layerCount || 30;
  const HW_LABEL   = CFG.headwearLabel || "Dragon Horns";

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
  // Deterministic Easing, Spring Physics & Exact Beat Pulse
  // =========================================================================
  function clamp(v, lo, hi) { return v < lo ? lo : v > hi ? hi : v; }
  function easeOutCubic(t) { t = clamp(t, 0, 1); return 1 - Math.pow(1 - t, 3); }
  function easeOutQuint(t) { t = clamp(t, 0, 1); return 1 - Math.pow(1 - t, 5); }
  function spring(lf, stiffness = 230, damping = 14.5, mass = 0.52) {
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
    if (AUDIO_MAP && AUDIO_MAP.bands && AUDIO_MAP.bands[frame]) {
      return AUDIO_MAP.bands[frame][idx] ?? 0.2;
    }
    return 0.25 + 0.65 * Math.abs(Math.sin(frame * 0.14 + idx * 0.65));
  }
  function getClipFrame(arr, lf, totalDur) {
    if (!arr || !arr.length) return null;
    const u = clamp(lf / Math.max(1, totalDur - 1), 0, 1);
    return arr[Math.min(arr.length - 1, Math.floor(u * (arr.length - 0.001)))];
  }

  // =========================================================================
  // Signature Animated Ben-Day Halftone Matrix + Celestial Crystal Primitives
  // =========================================================================
  function drawHalftoneMatrix(frame, color, spacing = 30, maxR = 7.2, alpha = 0.22, driftX = 0.85, driftY = 0.55, maskFn = null) {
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

  function drawAtelierLightBg(frame, tintA = PAPER, tintB = MIST) {
    const g = ctx.createLinearGradient(0, 0, W, H);
    g.addColorStop(0, tintA);
    g.addColorStop(0.55, tintB);
    g.addColorStop(1, "#E5DBFF");
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, W, H);

    // Subtle luminous pearl radial glow
    const rad = ctx.createRadialGradient(W * 0.68, H * 0.48, 60, W * 0.68, H * 0.48, 920);
    rad.addColorStop(0, "rgba(255,255,255,0.88)");
    rad.addColorStop(0.55, "rgba(214,196,255,0.22)");
    rad.addColorStop(1, "rgba(110,82,201,0.0)");
    ctx.fillStyle = rad;
    ctx.fillRect(0, 0, W, H);

    // Architectural 1px silver hairlines & fine dot intersections
    ctx.save();
    ctx.strokeStyle = "rgba(110, 82, 201, 0.09)";
    ctx.lineWidth = 1;
    for (let x = 120; x < W; x += 120) {
      ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke();
    }
    for (let y = 120; y < H; y += 120) {
      ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke();
    }
    ctx.restore();

    // Signature drifting Ben-Day halftone gradient wash across corners & edges!
    drawHalftoneMatrix(frame, ORCHID, 28, 6.2, 0.26, 0.75, 0.45, (x, y) => {
      const dx = (x - W * 0.50) / (W * 0.55);
      const dy = (y - H * 0.50) / (H * 0.55);
      return clamp(0.28 + 0.72 * Math.sqrt(dx * dx + dy * dy), 0, 1);
    });
  }

  function drawAtelierDarkBg(frame, colA = DEEP, colB = "#2C1E5E") {
    const g = ctx.createLinearGradient(0, 0, W, H);
    g.addColorStop(0, colA);
    g.addColorStop(0.55, colB);
    g.addColorStop(1, "#3B287D");
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, W, H);

    const kick = beatKick(frame, 6.5);
    const rad = ctx.createRadialGradient(W * 0.36, H * 0.50, 40, W * 0.36, H * 0.50, 780 + kick * 80);
    rad.addColorStop(0, "rgba(182, 152, 255, 0.32)");
    rad.addColorStop(0.6, "rgba(110, 82, 201, 0.12)");
    rad.addColorStop(1, "rgba(27, 18, 58, 0.0)");
    ctx.fillStyle = rad;
    ctx.fillRect(0, 0, W, H);

    ctx.save();
    ctx.strokeStyle = "rgba(214, 196, 255, 0.07)";
    ctx.lineWidth = 1;
    for (let x = 120; x < W; x += 120) {
      ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke();
    }
    for (let y = 120; y < H; y += 120) {
      ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke();
    }
    ctx.restore();

    // Signature beat-pulsing crystal Ben-Day halftone across deep amethyst stage!
    drawHalftoneMatrix(frame, LAVENDER, 30, 6.8, 0.20, -0.80, 0.50, (x, y) => {
      const dx = (x - W * 0.5) / (W * 0.58);
      const dy = (y - H * 0.5) / (H * 0.58);
      return clamp(0.32 + 0.68 * Math.sqrt(dx * dx + dy * dy), 0, 1);
    });
  }

  function drawSacredHexRing(cx, cy, radius, frame, darkMode = false) {
    const kick = beatKick(frame, 7.5);
    const r = radius * (1.0 + kick * 0.028);
    const rot = frame * 0.0045;
    ctx.save();
    ctx.translate(cx, cy);

    // Outer dotted orbit circle
    ctx.save();
    ctx.rotate(rot);
    ctx.strokeStyle = darkMode ? "rgba(214, 196, 255, 0.34)" : "rgba(110, 82, 201, 0.25)";
    ctx.lineWidth = 1.6;
    ctx.setLineDash([7, 10]);
    ctx.beginPath(); ctx.arc(0, 0, r * 1.12, 0, Math.PI * 2); ctx.stroke();
    ctx.setLineDash([]);
    ctx.restore();

    // Two interlocking rotated hexagons (echoing the ChatGPT knot geometry!)
    for (let k = 0; k < 2; k++) {
      ctx.save();
      ctx.rotate(rot * (k === 0 ? 1 : -1.35) + k * (Math.PI / 6));
      ctx.strokeStyle = darkMode
        ? (k === 0 ? "rgba(255,255,255,0.28)" : "rgba(166,137,240,0.42)")
        : (k === 0 ? "rgba(110,82,201,0.28)" : "rgba(166,137,240,0.44)");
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

    // Crisp inner circle + 4 cardinal diamond ticks
    ctx.strokeStyle = darkMode ? "rgba(255,255,255,0.20)" : "rgba(110,82,201,0.18)";
    ctx.lineWidth = 1.2;
    ctx.beginPath(); ctx.arc(0, 0, r * 0.72, 0, Math.PI * 2); ctx.stroke();

    for (let i = 0; i < 4; i++) {
      const a = rot * 1.6 + (i * Math.PI) / 2;
      const dx = Math.cos(a) * r * 1.12;
      const dy = Math.sin(a) * r * 1.12;
      drawDiamond(dx, dy, 8 + kick * 3, darkMode ? WHITE : VIOLET, darkMode ? ORCHID : WHITE);
    }
    ctx.restore();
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

  function drawFloatingPrisms(frame, darkMode = false) {
    const kick = beatKick(frame, 8.0);
    const items = [
      [110, 140, 22, 0.015], [1810, 150, 26, -0.014], [95, 920, 18, 0.018],
      [1825, 890, 22, -0.016], [890, 110, 16, 0.02], [1040, 960, 18, -0.02],
      [620, 955, 14, 0.022], [1480, 130, 15, -0.019],
    ];
    items.forEach(([bx, by, sz, spd], idx) => {
      const x = bx + Math.sin(frame * spd + idx * 1.9) * 18;
      const y = by + Math.cos(frame * spd * 1.2 + idx * 1.3) * 16;
      const col = darkMode ? (idx % 2 === 0 ? WHITE : LAVENDER) : (idx % 2 === 0 ? VIOLET : ORCHID);
      if (idx % 3 === 0) {
        drawPrismSparkle(x, y, sz * (1 + kick * 0.22), frame * spd * 2.2, col, darkMode ? 0.72 : 0.45);
      } else {
        drawDiamond(x, y, sz * 0.55 * (1 + kick * 0.18), col);
      }
    });
  }

  function drawGlassCard(x, y, w, h, opts = {}) {
    const r = opts.r ?? 22;
    const dark = !!opts.dark;
    const fill = opts.fill || (dark ? "rgba(28, 19, 62, 0.76)" : "rgba(255, 255, 255, 0.84)");
    const border = opts.border || (dark ? "rgba(214, 196, 255, 0.34)" : "rgba(110, 82, 201, 0.24)");
    ctx.save();
    // Crisp soft elevation shadow (no heavy blur stall)
    roundRectPath(x + 6, y + 8, w, h, r);
    ctx.fillStyle = dark ? "rgba(10, 6, 28, 0.42)" : "rgba(72, 50, 140, 0.10)";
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
    const padX = opts.padX || 24;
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

    const fill = opts.bg || WHITE;
    const fg = opts.fg || INK;
    const border = opts.border || "rgba(110, 82, 201, 0.35)";
    roundRectPath(-bw * 0.5 + 3, -bh * 0.5 + 5, bw, bh, bh * 0.5);
    ctx.fillStyle = "rgba(34, 24, 70, 0.14)";
    ctx.fill();

    roundRectPath(-bw * 0.5, -bh * 0.5, bw, bh, bh * 0.5);
    ctx.fillStyle = fill;
    ctx.fill();
    ctx.lineWidth = 2;
    ctx.strokeStyle = border;
    ctx.stroke();

    ctx.fillStyle = fg;
    ctx.font = font;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(text, 0, 1);
    ctx.restore();
    return bw;
  }

  function drawEditorialTitle(text, x, y, opts = {}) {
    const size = opts.size || 96;
    const color = opts.color || INK;
    const scale = opts.scale ?? 1.0;
    if (scale <= 0.02) return;
    ctx.save();
    ctx.translate(x, y);
    ctx.scale(scale, scale);
    ctx.font = `${opts.weight || 700} ${size}px ${opts.serif ? FONT_SERIF : FONT_SANS}`;
    ctx.textAlign = opts.align || "left";
    ctx.textBaseline = "alphabetic";
    if (opts.shadow) {
      ctx.fillStyle = opts.shadow;
      ctx.fillText(text, 4, 5);
    }
    ctx.fillStyle = color;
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

  function drawFrameBorderAndMeta(frame, sceneTag, darkMode = false) {
    // Crisp 1px editorial gallery frame + bottom beat progress rail
    ctx.save();
    ctx.strokeStyle = darkMode ? "rgba(214, 196, 255, 0.22)" : "rgba(110, 82, 201, 0.18)";
    ctx.lineWidth = 1.5;
    ctx.strokeRect(24, 24, W - 48, H - 48);

    // Top-left subtle model wordmark + top-right scene tag
    ctx.font = `600 16px ${FONT_SANS}`;
    ctx.fillStyle = darkMode ? "rgba(232, 220, 255, 0.72)" : "rgba(60, 40, 125, 0.68)";
    ctx.textAlign = "left";
    ctx.textBaseline = "top";
    ctx.fillText(`${TITLE_EN}  /  ${TITLE_JP}`, 46, 38);

    ctx.textAlign = "right";
    ctx.fillText(sceneTag, W - 46, 38);

    // Bottom beat-pulse progress line
    const prog = frame / (TOTAL_FRAMES - 1);
    const kick = beatKick(frame, 8.0);
    ctx.fillStyle = darkMode ? "rgba(255,255,255,0.14)" : "rgba(110,82,201,0.14)";
    ctx.fillRect(46, H - 36, W - 92, 4);
    ctx.fillStyle = darkMode ? LAVENDER : VIOLET;
    ctx.fillRect(46, H - 36, (W - 92) * prog, 4);
    drawDiamond(46 + (W - 92) * prog, H - 34, 6 + kick * 3, darkMode ? WHITE : VIOLET, darkMode ? ORCHID : WHITE);
    ctx.restore();
  }

  function drawDiamondWipe(prog, col = VIOLET) {
    // Signature Hybrid Halftone-Dot + Crystal Diamond curtain transition synced to exact bar cuts!
    ctx.save();
    const cols = 14, rows = 8;
    const cw = W / cols, ch = H / rows;
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        const delay = (c / cols) * 0.44 + (r / rows) * 0.14;
        const p = clamp((prog - delay) / 0.42, 0, 1);
        const tri = p < 0.5 ? (p * 2.0) : ((1.0 - p) * 2.0);
        const sz = tri * Math.max(cw, ch) * 0.90;
        if (sz <= 1.5) continue;
        const cx = (c + 0.5) * cw, cy = (r + 0.5) * ch;
        ctx.fillStyle = (c + r) % 2 === 0 ? col : ORCHID;
        if ((c + r) % 3 === 0) {
          ctx.beginPath();
          ctx.arc(cx, cy, sz * 0.78, 0, Math.PI * 2);
          ctx.fill();
        } else {
          ctx.beginPath();
          ctx.moveTo(cx, cy - sz); ctx.lineTo(cx + sz, cy);
          ctx.lineTo(cx, cy + sz); ctx.lineTo(cx - sz, cy);
          ctx.closePath();
          ctx.fill();
        }
      }
    }
    ctx.restore();
  }

  function drawSoftFlash(lf) {
    if (lf < 0 || lf > 6) return;
    ctx.save();
    ctx.fillStyle = `rgba(255, 255, 255, ${(1 - lf / 6) * 0.55})`;
    ctx.fillRect(0, 0, W, H);
    ctx.restore();
  }

  // =========================================================================
  // 8 Choreographed Scenes — Celestial Crystal Atelier (0..1799 @ 60fps)
  // =========================================================================

  // SCENE 1 (0..199): HERO FULL-BODY REVEAL
  function renderScene1(f) {
    const lf = f;
    const kick = beatKick(f);
    drawAtelierLightBg(f);

    // Soft royal amethyst diagonal right showcase alcove + signature Ben-Day halftone inside!
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(1010, 0); ctx.lineTo(W, 0); ctx.lineTo(W, H); ctx.lineTo(885, H); ctx.closePath();
    const g = ctx.createLinearGradient(960, 0, W, H);
    g.addColorStop(0, VIOLET);
    g.addColorStop(0.55, "#5A3FB3");
    g.addColorStop(1, PLUM);
    ctx.fillStyle = g;
    ctx.fill();
    ctx.save();
    ctx.clip();
    drawHalftoneMatrix(f, LAVENDER, 28, 7.6, 0.24, 1.0, 0.65, (x) => clamp((x - 910) / 520, 0.25, 1.0));
    ctx.restore();
    ctx.strokeStyle = WHITE;
    ctx.lineWidth = 4;
    ctx.stroke();
    ctx.restore();

    drawSacredHexRing(1385, 535, 360, f, true);
    drawFloatingPrisms(f, false);

    // Bouncy spring hero entrance locked to beat 1
    const ent = spring(lf, 240, 12.5, 0.46);
    const charImg = getClipFrame(ASSETS.clip_hero, lf, 200);
    const bob = Math.sin((f / BEAT_F) * Math.PI) * 10 - kick * 12;
    drawCharLayer(charImg, 1385, 565 + (1 - ent) * 320 + bob, (0.98 + kick * 0.025) * clamp(ent, 0.01, 1.2), Math.sin(f * 0.045) * 1.4, true);

    // Editorial left-column composition
    const s1 = spring(lf - 4, 240, 14, 0.48);
    const s2 = spring(lf - 14, 240, 13, 0.48);
    const s3 = spring(lf - 24, 240, 14, 0.48);
    const s4 = spring(lf - 38, 250, 13, 0.46);

    drawGlassPill("4K LIVE2D VTUBER MODEL", 96, 175, { bg: VIOLET, fg: WHITE, border: PLUM, fontSize: 22, scale: s1 });
    drawEditorialTitle(TITLE_JP, 92, 336, { size: 102, color: INK, weight: 800, serif: false, shadow: "rgba(166,137,240,0.35)", scale: s2 });
    drawEditorialTitle(TITLE_EN, 96, 424, { size: 54, color: VIOLET, weight: 700, serif: true, scale: s2 });

    // Fine editorial rule
    ctx.save();
    ctx.fillStyle = ORCHID;
    ctx.fillRect(96, 462, 540 * easeOutCubic(lf / 28), 3);
    ctx.restore();

    ctx.save();
    ctx.globalAlpha = clamp(s3, 0, 1);
    ctx.fillStyle = MUTED;
    ctx.font = `700 28px ${FONT_JP}`;
    ctx.fillText(SUB_JP, 96, 520);
    ctx.restore();

    // Clean glass feature chips (no heavy comic clutter)
    drawGlassCard(96, 578, 720, 290, { r: 24 });
    const rows = [
      ["Windows .exe + 4K .html + 30-Layer .psd", "Zero Admin · Ready in 60s"],
      ["1-Drag True-Alpha OBS + 0px Stay-Under Popup", "No Chroma Key · 0% GPU Pause"],
      ["6ms CPU Webcam + VTS Port 8001 + 13 Expressions", "Global Hotkeys Ctrl+1..="],
    ];
    rows.forEach(([main, sub], idx) => {
      const rp = clamp(spring(lf - 42 - idx * 10, 240, 14, 0.48), 0, 1);
      const ry = 626 + idx * 84;
      ctx.save();
      ctx.globalAlpha = rp;
      drawDiamond(134, ry + 8, 9, idx === 1 ? VIOLET : ORCHID);
      ctx.fillStyle = INK;
      ctx.font = `800 24px ${FONT_SANS}`;
      ctx.fillText(main, 164, ry + 6);
      ctx.fillStyle = MUTED;
      ctx.font = `600 18px ${FONT_SANS}`;
      ctx.fillText(sub, 164, ry + 34);
      ctx.restore();
    });

    drawFrameBorderAndMeta(f, "01 / REVEAL", false);
    drawSoftFlash(lf);
  }

  // SCENE 2 (200..399): 5-CHANNEL CRYSTAL JELLY EYES MACRO
  function renderScene2(f) {
    const lf = f - 200;
    const kick = beatKick(f);
    drawAtelierDarkBg(f);
    drawSacredHexRing(600, 540, 390, f, true);
    drawFloatingPrisms(f, true);

    // Circular crystal aperture framing macro eyes
    const zoomIn = spring(lf, 220, 13, 0.5);
    const charImg = getClipFrame(ASSETS.clip_eyes, lf, 200);
    ctx.save();
    ctx.beginPath();
    ctx.arc(600, 540, 352 * clamp(zoomIn, 0.05, 1.05), 0, Math.PI * 2);
    ctx.fillStyle = PAPER;
    ctx.fill();
    ctx.save();
    ctx.clip();
    drawCharLayer(charImg, 600, 565, (0.98 + kick * 0.024) * clamp(zoomIn, 0.1, 1.15), Math.sin(lf * 0.04) * 1.2);
    ctx.restore();
    ctx.lineWidth = 6;
    ctx.strokeStyle = LAVENDER;
    ctx.stroke();
    ctx.lineWidth = 2;
    ctx.strokeStyle = WHITE;
    ctx.beginPath(); ctx.arc(600, 540, 366 * clamp(zoomIn, 0.05, 1.05), 0, Math.PI * 2); ctx.stroke();
    ctx.restore();

    // Right side glass editorial callouts
    const p1 = spring(lf - 8, 240, 14, 0.48);
    drawGlassPill("EYE PHYSICS / ぷるぷる5層瞳", 1070, 185, { bg: VIOLET, fg: WHITE, border: LAVENDER, fontSize: 22, scale: p1 });
    drawEditorialTitle("5-Channel", 1070, 326, { size: 84, color: WHITE, weight: 700, serif: true, scale: p1 });
    drawEditorialTitle("Jelly Eyes", 1070, 412, { size: 84, color: LAVENDER, weight: 800, serif: false, scale: p1 });

    const specs = [
      ["01", "Elastic Iris & Pupil Pulse", "追従バウンス＋呼吸連動の瞳ズーム"],
      ["02", "Lash Flutter & Socket Settle", "まつ毛の繊細な揺れ＆眼窩連動"],
      ["03", "3-Stage Highlight Shimmer", "4秒周期のきらきらハイライト物理"],
    ];
    specs.forEach(([num, en, jp], idx) => {
      const sp = clamp(spring(lf - 24 - idx * 14, 240, 14, 0.48), 0, 1);
      const cy = 482 + idx * 136;
      const sx = 1070 + (1 - sp) * 60;
      ctx.save();
      ctx.globalAlpha = sp;
      drawGlassCard(sx, cy, 740, 112, { dark: true, r: 20 });
      drawGlassPill(num, sx + 22, cy + 28, { bg: ORCHID, fg: DEEP, border: WHITE, fontSize: 22, padX: 16, padY: 8 });
      ctx.fillStyle = WHITE;
      ctx.font = `800 27px ${FONT_SANS}`;
      ctx.fillText(en, sx + 114, cy + 48);
      ctx.fillStyle = LAVENDER;
      ctx.font = `600 20px ${FONT_JP}`;
      ctx.fillText(jp, sx + 114, cy + 84);
      ctx.restore();
    });

    drawFrameBorderAndMeta(f, "02 / JELLY EYES", true);
    drawSoftFlash(lf);
  }

  // SCENE 3 (400..599): LIVE A-I-U-E-O LIP-SYNC & 3D HAIR PHYSICS
  function renderScene3(f) {
    const lf = f - 400;
    const kick = beatKick(f);
    drawAtelierLightBg(f, "#FBF9FF", "#EAE2FF");
    drawSacredHexRing(1335, 540, 385, f, false);
    drawFloatingPrisms(f, false);

    const charImg = getClipFrame(ASSETS.clip_lipsync, lf, 200);
    const enter = spring(lf, 220, 13, 0.48);
    drawCharLayer(charImg, 1335, 565 - kick * 8, (1.03 + kick * 0.02) * clamp(enter, 0.1, 1.1), 0, true);

    const p1 = spring(lf - 6, 240, 14, 0.48);
    drawGlassPill("ANALYTICAL WEBGL2 SDF MOUTH", 96, 168, { bg: VIOLET, fg: WHITE, border: PLUM, fontSize: 21, scale: p1 });
    drawEditorialTitle("A·I·U·E·O", 92, 310, { size: 96, color: INK, weight: 800, serif: false, scale: p1 });
    drawEditorialTitle("Lip-Sync & Hair", 96, 392, { size: 60, color: VIOLET, weight: 700, serif: true, scale: p1 });

    // Beat-locked active vowel display (cycles every 40f matching clip_lipsync)
    const activeIdx = Math.min(4, Math.floor(lf / 40));
    const vowels = [["A", "あ"], ["I", "い"], ["U", "う"], ["E", "え"], ["O", "お"]];
    vowels.forEach(([en, jp], idx) => {
      const isAct = idx === activeIdx;
      const sc = spring(lf - 14 - idx * 5, 250, 13, 0.45) * (isAct ? 1.12 + kick * 0.05 : 0.96);
      const cx = 158 + idx * 146;
      const cy = 532;
      ctx.save();
      ctx.translate(cx, cy);
      ctx.scale(clamp(sc, 0.01, 1.3), clamp(sc, 0.01, 1.3));
      ctx.beginPath(); ctx.arc(0, 0, 56, 0, Math.PI * 2);
      ctx.fillStyle = isAct ? VIOLET : WHITE;
      ctx.fill();
      ctx.lineWidth = isAct ? 4 : 2;
      ctx.strokeStyle = isAct ? LAVENDER : "rgba(110,82,201,0.35)";
      ctx.stroke();
      ctx.fillStyle = isAct ? WHITE : INK;
      ctx.font = `800 42px ${FONT_SANS}`;
      ctx.textAlign = "center"; ctx.textBaseline = "middle";
      ctx.fillText(en, 0, -8);
      ctx.fillStyle = isAct ? LAVENDER : MUTED;
      ctx.font = `700 20px ${FONT_JP}`;
      ctx.fillText(jp, 0, 26);
      ctx.restore();
    });

    // Clean tracking & physics cards
    drawGlassCard(96, 650, 740, 240, { r: 22 });
    const lines = [
      ["6ms CPU Webcam + VTube Studio Port 8001", "軽量Webカメラ＆iPhone FaceID対応"],
      ["Silky Multi-Segment Hair & Ear Physics", "前髪・横髪・後ろ髪・エルフ耳の滑らか揺れ"],
      ["Toggleable Dragon Horns & Knot Hairpin", "ドラゴン角＆盤扣髪飾りワンクリック着脱"],
    ];
    lines.forEach(([en, jp], i) => {
      const lp = clamp(spring(lf - 26 - i * 10, 240, 14, 0.48), 0, 1);
      const y = 696 + i * 70;
      ctx.save();
      ctx.globalAlpha = lp;
      drawDiamond(132, y + 4, 8, i === 1 ? VIOLET : ORCHID);
      ctx.fillStyle = INK; ctx.font = `800 23px ${FONT_SANS}`; ctx.fillText(en, 160, y + 2);
      ctx.fillStyle = MUTED; ctx.font = `600 18px ${FONT_JP}`; ctx.fillText(jp, 160, y + 28);
      ctx.restore();
    });

    drawFrameBorderAndMeta(f, "03 / LIP-SYNC & PHYSICS", false);
    drawSoftFlash(lf);
  }

  // SCENE 4 (600..899): 6 RAPID-FIRE EXPRESSIONS (50f = 2 beats each!)
  function renderScene4(f) {
    const lf = f - 600;
    const seg = Math.min(5, Math.floor(lf / 50));
    const segF = lf % 50;
    const kick = beatKick(f, 8.0);
    const cards = [
      { key: "Ctrl + 1", title: "Happy (^ ^)", jp: "笑顔・にっこり", dark: false, bgA: "#FAF7FF", bgB: "#E6DCFF" },
      { key: "Ctrl + 3", title: "Wide-Eyed",   jp: "びっくり・見開き", dark: true,  bgA: "#2E1E66", bgB: "#6E52C9" },
      { key: "Ctrl + 5", title: "Blush",       jp: "照れ・ほっぺ染め", dark: false, bgA: "#FFF8FC", bgB: "#F6E2FF" },
      { key: "Ctrl + 4", title: "Half-Closed", jp: "ジト目・半目",     dark: true,  bgA: "#221846", bgB: "#4C3799" },
      { key: "Ctrl + 6", title: "Gloom",       jp: "青ざめ・ガーン",   dark: true,  bgA: "#160F33", bgB: "#33226E" },
      { key: "Ctrl + -", title: "Mini Chibi",  jp: "ミニ化・ちびモード", dark: false, bgA: "#F8F4FF", bgB: "#DFD1FF" },
    ];
    const c = cards[seg];
    if (c.dark) drawAtelierDarkBg(f, c.bgA, c.bgB);
    else drawAtelierLightBg(f, c.bgA, c.bgB);

    const isRight = (seg % 2 === 0);
    const charX = isRight ? 1280 : 640;
    const textX = isRight ? 130 : 1070;

    drawSacredHexRing(charX, 540, 355, f, c.dark);
    drawHalftoneMatrix(f, c.dark ? WHITE : VIOLET, 26, 7.2, c.dark ? 0.16 : 0.18, isRight ? 1.1 : -1.1, 0.7);
    drawFloatingPrisms(f, c.dark);

    const charImg = getClipFrame(ASSETS.clip_exprs, lf, 300);
    const pop = spring(segF, 270, 12, 0.42);
    drawCharLayer(charImg, charX, 555 + (1 - pop) * 70 - kick * 10, (1.03 + kick * 0.025) * clamp(pop, 0.2, 1.18), 0, true);

    // Top centered label
    drawGlassPill("13 EXPRESSIONS · GLOBAL IN-GAME HOTKEYS (Ctrl+1..=)", W * 0.5, 76, {
      align: "center", bg: c.dark ? "rgba(255,255,255,0.14)" : WHITE,
      fg: c.dark ? WHITE : INK, border: c.dark ? LAVENDER : ORCHID, fontSize: 21, padX: 28, padY: 10,
    });

    // Expression callout card
    const tp = spring(segF - 2, 260, 13, 0.44);
    drawGlassCard(textX, 310, 700, 390, { dark: c.dark, r: 28 });
    drawGlassPill(`[ ${c.key} ]`, textX + 42, 354, {
      bg: c.dark ? LAVENDER : VIOLET, fg: c.dark ? DEEP : WHITE,
      border: WHITE, fontSize: 28, font: `800 28px ${FONT_MONO}`, scale: tp,
    });
    drawEditorialTitle(c.title, textX + 44, 514, {
      size: 86, color: c.dark ? WHITE : INK, weight: 800, serif: false, scale: tp,
    });
    ctx.save();
    ctx.globalAlpha = clamp(tp, 0, 1);
    ctx.fillStyle = c.dark ? LAVENDER : VIOLET;
    ctx.font = `700 34px ${FONT_JP}`;
    ctx.fillText(c.jp, textX + 46, 580);
    ctx.fillStyle = c.dark ? "rgba(232,220,255,0.72)" : MUTED;
    ctx.font = `600 20px ${FONT_SANS}`;
    ctx.fillText("Works inside fullscreen games & OBS · Switchable Ctrl / Alt", textX + 46, 646);
    ctx.restore();

    // 6 clean crystal diamond pips at bottom
    for (let i = 0; i < 6; i++) {
      const px = W * 0.5 - 125 + i * 50;
      const act = i === seg;
      drawDiamond(px, 976, act ? 14 : 9, act ? (c.dark ? WHITE : VIOLET) : (c.dark ? "rgba(255,255,255,0.28)" : "rgba(110,82,201,0.25)"));
    }

    drawFrameBorderAndMeta(f, `04 / EXPRESSION ${seg + 1}/6`, c.dark);
    drawSoftFlash(segF);
  }

  // SCENE 5 (900..1099): LIGHT ATELIER 4K PAINT STUDIO
  function renderScene5(f) {
    const lf = f - 900;
    const kick = beatKick(f);
    drawAtelierLightBg(f, "#FFFFFF", "#EFE9FF");
    drawFloatingPrisms(f, false);

    const uiImg = getClipFrame(ASSETS.clip_paint_ui, lf, 200);
    const ent = spring(lf, 220, 13.5, 0.5);

    // Crisp framed Light Mode Studio viewport on left
    const fx = 72, fy = 128, fw = 1230, fh = 815;
    ctx.save();
    ctx.translate(fx + fw * 0.5, fy + fh * 0.5);
    const sc = clamp(ent, 0.2, 1.04) * (1 + kick * 0.008);
    ctx.scale(sc, sc);
    // Clean gallery window frame
    roundRectPath(-fw * 0.5 + 10, -fh * 0.5 + 14, fw, fh, 22);
    ctx.fillStyle = "rgba(58, 38, 120, 0.14)"; ctx.fill();
    roundRectPath(-fw * 0.5, -fh * 0.5, fw, fh, 22);
    ctx.fillStyle = WHITE; ctx.fill();
    ctx.save();
    roundRectPath(-fw * 0.5 + 6, -fh * 0.5 + 6, fw - 12, fh - 12, 18);
    ctx.clip();
    if (uiImg) ctx.drawImage(uiImg, -fw * 0.5 + 6, -fh * 0.5 + 6, fw - 12, fh - 12);
    ctx.restore();
    roundRectPath(-fw * 0.5, -fh * 0.5, fw, fh, 22);
    ctx.lineWidth = 3; ctx.strokeStyle = VIOLET; ctx.stroke();
    ctx.restore();

    // Right editorial copy column
    const p1 = spring(lf - 10, 240, 14, 0.48);
    drawGlassPill("BUILT-IN LIGHT MODE EDITOR", 1352, 152, { bg: VIOLET, fg: WHITE, border: PLUM, fontSize: 20, scale: p1 });
    drawEditorialTitle("Live 4K", 1352, 286, { size: 78, color: INK, weight: 800, serif: false, scale: p1 });
    drawEditorialTitle("Layer Paint", 1352, 366, { size: 68, color: VIOLET, weight: 700, serif: true, scale: p1 });

    const perks = [
      ["Paint All " + LAYER_CNT + " Parts Live", "全" + LAYER_CNT + "パーツ直接ペイント"],
      ["Halftone, Airbrush & Alpha Lock", "網点・透明保護・左右対称"],
      ["Live Bright / Contrast / Saturate", "色調補正＆後ろ髪視差調整"],
      ["1-Click Save Updated .HTML", "編集結果を単体HTML保存"],
    ];
    perks.forEach(([en, jp], idx) => {
      const pp = clamp(spring(lf - 22 - idx * 11, 240, 14, 0.48), 0, 1);
      const py = 424 + idx * 124;
      ctx.save();
      ctx.globalAlpha = pp;
      drawGlassCard(1352 + (1 - pp) * 40, py, 502, 102, { r: 18 });
      drawDiamond(1382 + (1 - pp) * 40, py + 42, 8, idx % 2 === 0 ? VIOLET : ORCHID);
      ctx.fillStyle = INK; ctx.font = `800 22px ${FONT_SANS}`;
      ctx.fillText(en, 1406 + (1 - pp) * 40, py + 44);
      ctx.fillStyle = MUTED; ctx.font = `600 18px ${FONT_JP}`;
      ctx.fillText(jp, 1406 + (1 - pp) * 40, py + 76);
      ctx.restore();
    });

    drawFrameBorderAndMeta(f, "05 / LIGHT ATELIER PAINT", false);
    drawSoftFlash(lf);
  }

  // SCENE 6 (1100..1299): 4-STEP ZERO-ADMIN .EXE & OBS WORKFLOW (50f each)
  function renderScene6(f) {
    const lf = f - 1100;
    const step = Math.min(3, Math.floor(lf / 50));
    const stepF = lf % 50;
    const kick = beatKick(f);
    drawAtelierDarkBg(f, "#181036", "#2E2068");
    drawFloatingPrisms(f, true);

    const headers = [
      "STEP 1 / 0px Transparent Stay-Under Popup",
      "STEP 2 / 1-Drag True-Alpha OBS (No Chroma Key)",
      "STEP 3 / 6ms CPU Webcam + VTS Port 8001 / FaceID",
      "STEP 4 / 12 Global In-Game Hotkeys + 0% GPU Pause",
    ];
    const footers = [
      "Scroll wheel resizes with zero crop · Stays under games & OBS by default",
      "Drag the green button into OBS -> instant 1280x720 alpha Browser Source",
      "Works out of the box with PC webcam or VTube Studio iPhone FaceID",
      "Trigger expressions inside fullscreen games while main preview rests at 0% GPU",
    ];

    drawGlassPill(headers[step], W * 0.5, 68, {
      align: "center", bg: VIOLET, fg: WHITE, border: LAVENDER, fontSize: 26, padX: 34, padY: 12,
    });

    const stPop = spring(stepF, 240, 14, 0.46);
    if (step === 0) {
      // Simulated desktop window + live transparent 0px popup resizing smoothly
      drawGlassCard(100, 165, 1080, 740, { dark: true, r: 22 });
      ctx.fillStyle = "rgba(255,255,255,0.08)";
      roundRectPath(120, 185, 1040, 44, 12); ctx.fill();
      ctx.fillStyle = LAVENDER; ctx.font = `700 18px ${FONT_SANS}`;
      ctx.fillText("ACTIVE GAME / BROWSER WINDOW (STAYS ABOVE POPUP BY DEFAULT)", 148, 213);

      // Animated equalizer bars representing game/app window
      for (let b = 0; b < 6; b++) {
        const bh = 120 + Math.abs(Math.sin(f * 0.08 + b * 0.9)) * 220;
        ctx.fillStyle = b % 2 === 0 ? "rgba(166,137,240,0.40)" : "rgba(214,196,255,0.32)";
        roundRectPath(220 + b * 145, 760 - bh, 88, bh, 14); ctx.fill();
      }

      // Live transparent popup on right smoothly scroll-resizing
      const pulseSc = 0.86 + 0.16 * Math.sin((stepF / 50) * Math.PI);
      const charImg = getClipFrame(ASSETS.clip_obs_live, lf, 200);
      drawSacredHexRing(1425, 535, 290 * pulseSc, f, true);
      drawCharLayer(charImg, 1425, 545, 0.84 * pulseSc * clamp(stPop, 0.2, 1.1), 0, true);
      drawGlassPill("SCROLL WHEEL: ZERO-CROP RESIZE", 1425, 182, {
        align: "center", bg: WHITE, fg: INK, border: ORCHID, fontSize: 20, scale: stPop,
      });
    } else if (step === 1) {
      const ui0 = ASSETS.clip_streamer_ui[0];
      drawGlassCard(88, 175, 920, 720, { dark: true, r: 22 });
      if (ui0) {
        ctx.save(); roundRectPath(100, 187, 896, 696, 16); ctx.clip();
        ctx.drawImage(ui0, 100, 187, 896, 696); ctx.restore();
      }
      drawGlassCard(1080, 175, 748, 720, { dark: true, r: 22 });
      drawSacredHexRing(1454, 535, 260, f, true);
      const charImg = getClipFrame(ASSETS.clip_obs_live, lf, 200);
      drawCharLayer(charImg, 1454, 545 - kick * 6, 0.82, 0, true);
      drawGlassPill("1-DRAG -> TRUE ALPHA", 1044, 510, {
        align: "center", bg: LAVENDER, fg: DEEP, border: WHITE, fontSize: 22, scale: stPop * (1 + kick * 0.04),
      });
    } else if (step === 2) {
      const ui2 = ASSETS.clip_streamer_ui[2] || ASSETS.clip_streamer_ui[3];
      drawGlassCard(210, 165, 1500, 755, { dark: true, r: 22 });
      if (ui2) {
        ctx.save(); roundRectPath(222, 177, 1476, 731, 16); ctx.clip();
        ctx.drawImage(ui2, 222, 177, 1476, 731); ctx.restore();
      }
    } else {
      const ui4 = ASSETS.clip_streamer_ui[4] || ASSETS.clip_streamer_ui[0];
      drawGlassCard(100, 175, 960, 725, { dark: true, r: 22 });
      if (ui4) {
        ctx.save(); roundRectPath(112, 187, 936, 701, 16); ctx.clip();
        ctx.drawImage(ui4, 112, 187, 936, 701); ctx.restore();
      }
      const charImg = getClipFrame(ASSETS.clip_obs_live, lf, 200);
      drawSacredHexRing(1475, 535, 285, f, true);
      drawCharLayer(charImg, 1475, 550 - kick * 8, 0.88, 0, true);
    }

    drawGlassPill(footers[step], W * 0.5, 956, {
      align: "center", bg: "rgba(255,255,255,0.12)", fg: WHITE, border: "rgba(214,196,255,0.38)", fontSize: 21, padX: 28, padY: 10,
    });

    drawFrameBorderAndMeta(f, `06 / WORKFLOW ${step + 1}/4`, true);
    drawSoftFlash(stepF);
  }

  // SCENE 7 (1300..1599, 3 full musical bars): LIVE OBS DEBUT STREAM DESK WITH REAL 22-BAND FFT EQUALIZER!
  function renderScene7(f) {
    const lf = f - 1300;
    const dur = TOTAL_FRAMES >= 2000 ? 300 : 200;
    const kick = beatKick(f);
    drawAtelierDarkBg(f, "#170F34", "#31216E");
    drawFloatingPrisms(f, true);

    // Top live header bar
    drawGlassCard(64, 62, W - 128, 66, { dark: true, r: 16 });
    ctx.fillStyle = "#F43F5E";
    ctx.beginPath(); ctx.arc(102, 95, 9, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = WHITE; ctx.font = `800 22px ${FONT_SANS}`; ctx.textBaseline = "middle";
    ctx.fillText("LIVE  //  OBS STUDIO · 1920x1080 60 FPS", 124, 96);
    const viewers = 1420 + Math.floor(lf * 1.5);
    ctx.textAlign = "right"; ctx.fillStyle = LAVENDER;
    ctx.fillText(`${viewers.toLocaleString()} WATCHING`, W - 92, 96);
    ctx.textAlign = "left"; ctx.textBaseline = "alphabetic";

    // Left glass stream canvas with REAL 22-band Flow Music FFT visualizer + halftone dots!
    drawGlassCard(64, 152, 1140, 620, { dark: true, r: 24 });
    ctx.save();
    roundRectPath(74, 162, 1120, 600, 18);
    const sg = ctx.createLinearGradient(74, 162, 1194, 762);
    sg.addColorStop(0, "#3D2885");
    sg.addColorStop(0.55, "#6E52C9");
    sg.addColorStop(1, "#B297F5");
    ctx.fillStyle = sg; ctx.fill();
    ctx.clip();
    drawHalftoneMatrix(f, WHITE, 26, 6.0, 0.18, 1.2, -0.5);
    for (let b = 0; b < 22; b++) {
      const energy = audioBand(f, b);
      const bh = 36 + energy * 295 * (0.85 + kick * 0.25);
      ctx.fillStyle = b % 2 === 0 ? "rgba(255,255,255,0.82)" : "rgba(214,196,255,0.68)";
      roundRectPath(122 + b * 47, 736 - bh, 30, bh, 10); ctx.fill();
    }
    drawGlassPill(LIVE_TITLE, 114, 214, { bg: WHITE, fg: INK, border: LAVENDER, fontSize: 30, padX: 28 });
    drawGlassPill("1-DRAG TRUE-ALPHA OBS · ZERO CHROMA KEY", 114, 296, { bg: DEEP, fg: LAVENDER, border: ORCHID, fontSize: 22, padX: 24 });
    ctx.restore();

    // Multilingual viewer chat glass panel
    drawGlassCard(64, 796, 1140, 214, { dark: true, r: 20 });
    const chats = [
      { u: "MochiVT",  c: LAVENDER, msg: "The pastel lavender hair shading and crystal eyes look unreal!!" },
      { u: "ゆきみ",   c: WHITE,    msg: "白銀ドラゴン娘かわいすぎる！！OBS透過もめちゃ綺麗！" },
      { u: "小鲸鱼",   c: BLUSH,    msg: "角和盘扣发饰可以一键开关太方便了，口型也好自然！" },
      { u: "하늘별",   c: ORCHID,   msg: "VTube Studio 연동이랑 4K 페인트까지 바로 되네요 최고!!" },
    ];
    chats.forEach((ch, idx) => {
      const cp = clamp(spring(lf - 14 - idx * 14, 240, 14, 0.48), 0, 1);
      const cy = 842 + idx * 45;
      ctx.save(); ctx.globalAlpha = cp;
      ctx.fillStyle = ch.c; ctx.font = `800 22px ${FONT_JP}`;
      ctx.fillText(ch.u + ":", 96, cy);
      const uw = ctx.measureText(ch.u + ": ").width;
      ctx.fillStyle = "rgba(255,255,255,0.92)"; ctx.font = `600 22px ${FONT_JP}`;
      ctx.fillText(ch.msg, 102 + uw, cy);
      ctx.restore();
    });

    // Transparent live ChatGPT Persona foreground dancing to real audio RMS!
    drawSacredHexRing(1535, 585, 310, f, true);
    const charImg = getClipFrame(ASSETS.clip_obs_live, lf, dur);
    drawCharLayer(charImg, 1535, 620 - kick * 12, 0.96 + audioRms(f) * 0.03, Math.sin(lf * 0.05) * 1.2, true);

    drawFrameBorderAndMeta(f, "07 / LIVE OBS DEBUT", true);
    drawSoftFlash(lf);
  }

  // SCENE 8 (1600..1999 in 20-bar mode, or 1500..1799 in 18-bar mode): 4 LANGUAGES + 4K PSD -> PEAK CLIMAX FINALE!
  function renderScene8(f) {
    const startF = TOTAL_FRAMES >= 2000 ? 1600 : 1500;
    const totalDur = TOTAL_FRAMES - startF;
    const splitF = TOTAL_FRAMES >= 2000 ? 200 : 100;
    const lf = f - startF;
    const isFinale = lf >= splitF;
    const finF = lf - splitF;
    const kick = beatKick(f);

    drawAtelierLightBg(f, "#FCF9FF", "#ECE4FF");
    // Right royal amethyst backdrop curtain with signature Ben-Day halftone!
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(1060, 0); ctx.lineTo(W, 0); ctx.lineTo(W, H); ctx.lineTo(955, H); ctx.closePath();
    const g = ctx.createLinearGradient(1040, 0, W, H);
    g.addColorStop(0, VIOLET); g.addColorStop(1, DEEP);
    ctx.fillStyle = g; ctx.fill();
    ctx.save();
    ctx.clip();
    drawHalftoneMatrix(f, LAVENDER, 28, 7.8, 0.25, -0.9, 0.65);
    ctx.restore();
    ctx.strokeStyle = WHITE; ctx.lineWidth = 4; ctx.stroke();
    ctx.restore();

    drawSacredHexRing(1425, 545, 365, f, true);
    drawFloatingPrisms(f, false);

    const charImg = getClipFrame(ASSETS.clip_finale, lf, totalDur);
    drawCharLayer(charImg, 1425, 575 - kick * 12, 0.98 + kick * 0.028, Math.sin(lf * 0.05) * 1.3, true);

    if (!isFinale) {
      const p1 = spring(lf - 4, 240, 14, 0.46);
      drawGlassPill("GLOBAL READY", 96, 138, { bg: VIOLET, fg: WHITE, border: PLUM, fontSize: 21, scale: p1 });
      drawEditorialTitle("4 Languages & 4K PSD", 92, 260, { size: 70, color: INK, weight: 800, serif: false, scale: p1 });

      const langs = ["ENGLISH", "日本語", "中文", "한국어"];
      langs.forEach((l, i) => {
        const sp = spring(lf - 12 - i * 6, 250, 13, 0.45);
        drawGlassPill(l, 96 + i * 206, 304, {
          bg: i % 2 === 0 ? WHITE : VIOLET, fg: i % 2 === 0 ? INK : WHITE,
          border: ORCHID, fontSize: 28, padX: 28, padY: 12, scale: sp,
        });
      });

      drawGlassPill(`4K ${LAYER_CNT}-LAYER .PSD INCLUDED (Procreate / CSP / Cubism Self-Rig)`, 96, 404, {
        bg: DEEP, fg: LAVENDER, border: ORCHID, fontSize: 22, padX: 24, scale: spring(lf - 28, 240, 14, 0.48),
      });

      const parts = [
        { key: "bangs_center",   label: "Bangs" },
        { key: "eye_l_iris",     label: "Jelly Iris" },
        { key: "extra_headband", label: HW_LABEL },
        { key: "body",           label: "4K Outfit" },
      ];
      parts.forEach((pt, idx) => {
        const im = ASSETS.psd_thumbs[pt.key];
        const cp = spring(lf - 34 - idx * 6, 250, 13, 0.45);
        if (!im || cp <= 0.02) return;
        const cx = 192 + idx * 206;
        const cy = 690 - (idx % 2) * 16 - kick * 6;
        ctx.save();
        ctx.translate(cx, cy);
        ctx.scale(cp, cp);
        drawGlassCard(-86, -118, 172, 236, { r: 20 });
        const sc = Math.min(144 / im.width, 162 / im.height);
        ctx.drawImage(im, -im.width * sc * 0.5, -im.height * sc * 0.5 - 14, im.width * sc, im.height * sc);
        ctx.fillStyle = INK;
        ctx.font = `800 18px ${FONT_SANS}`;
        ctx.textAlign = "center";
        ctx.fillText(pt.label, 0, 96);
        ctx.restore();
      });
    } else {
      const p1 = spring(finF, 240, 13, 0.44);
      const p2 = spring(finF - 8, 240, 13, 0.44);
      const p3 = spring(finF - 18, 240, 14, 0.46);
      const p4 = spring(finF - 28, 240, 13, 0.46);

      drawGlassPill("FREE 4K PSD + FULL READY-TO-STREAM PACK", 96, 164, {
        bg: VIOLET, fg: WHITE, border: PLUM, fontSize: 22, scale: p1,
      });
      drawEditorialTitle(TITLE_JP, 92, 326, { size: 102, color: INK, weight: 800, serif: false, shadow: "rgba(166,137,240,0.35)", scale: p1 });
      drawEditorialTitle(TITLE_EN, 96, 418, { size: 58, color: VIOLET, weight: 700, serif: true, scale: p2 });

      drawGlassCard(96, 476, 800, 265, { r: 24 });
      ctx.save();
      ctx.globalAlpha = clamp(p3, 0, 1);
      ctx.fillStyle = INK; ctx.font = `800 25px ${FONT_SANS}`;
      ctx.fillText(`Windows .exe (Zero Admin) + 4K .html + ${LAYER_CNT}-Layer .psd`, 132, 536);
      ctx.fillStyle = MUTED; ctx.font = `700 22px ${FONT_JP}`;
      ctx.fillText("1ドラッグ透過OBS · VTS 8001連携 · 内蔵4Kペイント · 4言語図解PDF", 132, 582);

      // Explicit honest No-.moc3 notice bar
      roundRectPath(132, 616, 728, 86, 14);
      ctx.fillStyle = MIST; ctx.fill();
      ctx.strokeStyle = ORCHID; ctx.lineWidth = 2; ctx.stroke();
      ctx.fillStyle = PLUM; ctx.font = `800 22px ${FONT_JP}`;
      ctx.fillText("※ NO .MOC3 (.moc3なし) — Standalone .exe / .html Runtime", 156, 654);
      ctx.fillStyle = MUTED; ctx.font = `600 18px ${FONT_JP}`;
      ctx.fillText("Includes 4K 30-layer PSD for personal Live2D Cubism rigging", 156, 684);
      ctx.restore();

      drawGlassPill("AVAILABLE NOW ON BOOTH  ·  EN / 日本語 / 中文 / 한국어", 96, 788, {
        bg: DEEP, fg: WHITE, border: ORCHID, fontSize: 24, padX: 30, padY: 16, scale: p4 * (1 + kick * 0.03),
      });
      drawSoftFlash(finF);
    }

    drawFrameBorderAndMeta(f, isFinale ? "08 / BOOTH RELEASE" : "08 / 4K PSD & LANGUAGES", false);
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
        const prog = (dt + 9) / 18.0;
        drawDiamondWipe(prog, cf % 400 === 0 ? VIOLET : PLUM);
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
    html_out = COMPOSER_HTML.replace("/*__CELESTIAL_CFG__*/ {}", cfg_json, 1)
    hits = EMOJI_RE.findall(html_out)
    assert not hits, f"Emoji detected in video compositor HTML: {hits[:5]}"
    (clips_dir / "composer_celestial.html").write_text(html_out, encoding="utf-8")
    handler = functools.partial(_QuietHandler, directory=str(clips_dir))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, port


def prepare_trimmed_bgm(bgm_in: Path, out_wav: Path, start_sec: float = 0.0, duration_sec: float = 30.0) -> Path:
    """Slice and master any Flow Music WAV/MP3/M4A cleanly to 30.00s 48kHz stereo WAV with smooth tail fade."""
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    fade_out_start = max(0.0, duration_sec - 0.65)
    cmd = [
        "ffmpeg", "-y", "-loglevel", "warning",
        "-ss", f"{start_sec:.3f}",
        "-i", str(bgm_in),
        "-t", f"{duration_sec:.3f}",
        "-af", f"loudnorm=I=-14:TP=-1.5:LRA=11,afade=t=in:st=0:d=0.04,afade=t=out:st={fade_out_start:.3f}:d=0.65",
        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
        str(out_wav),
    ]
    subprocess.run(cmd, check=True)
    return out_wav


def render_celestial_video(
    clips_dir: Path,
    bgm_in: Path,
    out_mp4: Path,
    storyboard_png: Path | None = None,
    cfg: dict | None = None,
    bgm_start: float = 0.0,
    audio_map_json: Path | None = None,
) -> Path:
    import shutil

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

    trimmed_wav = out_mp4.with_suffix(".bgm_synced.wav")
    if bgm_start == 0.0 and bgm_in.suffix.lower() == ".wav" and audio_map_json is not None:
        shutil.copy2(bgm_in, trimmed_wav)
    else:
        prepare_trimmed_bgm(bgm_in, trimmed_wav, start_sec=bgm_start, duration_sec=total_frames / FPS)

    srv, port = _start_asset_server(clips_dir, run_cfg)
    t0 = time.time()
    ffmpeg_log_path = out_mp4.with_suffix(".ffmpeg.log")
    ffmpeg_cmd = [
        "ffmpeg", "-y", "-loglevel", "warning",
        "-f", "image2pipe", "-vcodec", "mjpeg", "-framerate", str(FPS), "-i", "-",
        "-i", str(trimmed_wav),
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
            page.goto(f"http://127.0.0.1:{port}/composer_celestial.html", wait_until="domcontentloaded")
            loaded = page.evaluate("() => window.__preloadAll()")
            print(f"[celestial] Preloaded {loaded['loaded']} assets (real_audio_sync={loaded['hasAudio']}, frames={total_frames}) in {time.time() - t0:.1f}s", flush=True)

            for frame in range(total_frames):
                page.evaluate("(f) => window.__renderShowcaseFrame(f)", frame)
                jpg_bytes = page.screenshot(type="jpeg", quality=93)
                proc.stdin.write(jpg_bytes)
                if frame in qa_sample_frames:
                    qa_images.append((frame, jpg_bytes))
                if (frame + 1) % 300 == 0 or frame == total_frames - 1:
                    print(f"[celestial] {frame + 1}/{total_frames} frames ({(frame + 1) / total_frames * 100:.0f}%, {time.time() - t0:.1f}s)", flush=True)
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
        trimmed_wav.unlink(missing_ok=True)
        if ret != 0:
            raise RuntimeError(f"FFmpeg failed (code {ret}):\n{err_txt[-2000:]}")

    print(f"[celestial] Rendered 1080p60 -> {out_mp4} ({out_mp4.stat().st_size / (1024*1024):.2f} MB in {time.time() - t0:.1f}s)", flush=True)

    if storyboard_png and qa_images:
        import io
        cols, rows = 4, 4
        tw, th = 480, 270
        grid = Image.new("RGB", (cols * tw, rows * th), (27, 18, 58))
        for idx, (_, raw) in enumerate(sorted(qa_images)[: cols * rows]):
            im = Image.open(io.BytesIO(raw)).resize((tw, th), Image.Resampling.LANCZOS)
            grid.paste(im, ((idx % cols) * tw, (idx // cols) * th))
        storyboard_png.parent.mkdir(parents=True, exist_ok=True)
        grid.save(storyboard_png, quality=92)
        print(f"[celestial] Saved 4x4 storyboard QA grid -> {storyboard_png}")

    return out_mp4


def main() -> None:
    ap = argparse.ArgumentParser(description="Render 1080p60 Celestial Crystal Atelier Anime Showcase Video")
    ap.add_argument("--clips", required=True, help="Directory generated by engine/capture_showcase_clips.py")
    ap.add_argument("--bgm", required=True, help="Input WAV/MP3/M4A BGM (e.g. Google Flow Music download)")
    ap.add_argument("--bgm-start", type=float, default=0.0, help="Start offset in seconds into the BGM track")
    ap.add_argument("--audio-map", default=None, help="Optional audio_reactive.json for real beat/FFT sync and frame length")
    ap.add_argument("--bpm", type=float, default=144.0, help="Track BPM for beat-pulse synchronization")
    ap.add_argument("--out", required=True, help="Output 1080p60 H.264/AAC MP4 path")
    ap.add_argument("--storyboard", default=None, help="Optional 4x4 storyboard QA PNG path")
    ap.add_argument("--title-en", default="ChatGPT Persona", help="English model display title")
    ap.add_argument("--title-jp", default="白銀ドラゴン娘", help="Japanese model display title")
    ap.add_argument("--sub-jp", default="4K 全身 Live2D VTuberモデル", help="Japanese subtitle")
    ap.add_argument("--live-title", default=None, help="Simulated OBS stream headline")
    ap.add_argument("--layer-count", type=int, default=30, help="PSD layer count")
    ap.add_argument("--headwear-label", default="Dragon Horns", help="PSD card 3 label")
    ap.add_argument("--palette-json", default=None, help="Optional JSON palette override")
    args = ap.parse_args()

    pal = json.loads(Path(args.palette_json).read_text(encoding="utf-8")) if args.palette_json else {}
    cfg = {
        "bpm": args.bpm,
        "titleEn": args.title_en,
        "titleJp": args.title_jp,
        "subJp": args.sub_jp,
        "liveTitle": args.live_title or f"LIVE // {args.title_en} Debut Stream",
        "layerCount": args.layer_count,
        "headwearLabel": args.headwear_label,
        "palette": pal,
    }
    render_celestial_video(
        clips_dir=Path(args.clips).resolve(),
        bgm_in=Path(args.bgm).resolve(),
        out_mp4=Path(args.out).resolve(),
        storyboard_png=Path(args.storyboard).resolve() if args.storyboard else None,
        cfg=cfg,
        bgm_start=args.bgm_start,
        audio_map_json=Path(args.audio_map).resolve() if args.audio_map else None,
    )


if __name__ == "__main__":
    main()
