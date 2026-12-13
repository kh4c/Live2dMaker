"""Render the 1080p60 Live2dMaker End-to-End Workflow Motion-Graphics Showcase Video (v2).

Pipeline story (20 exact bars @ 145.007 BPM = 1986 frames = 33.10s, 22-band FFT audio-reactive):
  - Bars 0-2:   HOOK — Single Input Image -> Full VTuber Streamer Setup
  - Bars 2-5:   STEP 01 — Single Image -> 4K Layer Peel Explosion -> Real 1.0x 30fps Live2D Rig
  - Bars 5-8:   STEP 02 — Auto-Built 4K Light Studio Paint, Physics Tuner & Desktop Remote Deck
  - Bars 8-11:  STEP 03 — Beat-Synced Motion Showcase Videos (16:9 Showcase + 9:16 Vertical, 1.0x real-time)
  - Bars 11-14: STEP 04 — Streaming HUD Parts Explosion (6 Transparent HUD Parts) -> 4 Color-Matched Themes
  - Bars 14-18: STEP 05 — Auto-Generated Stream HUD + Live2D Ready for OBS (1.0x real-time Chatting -> Stinger -> Gaming)
  - Bars 18-20: GRAND FINALE — Live2dMaker Full 5-Stage Pipeline Lockup

Universal playback: 1920x1080 @ 60fps, yuv420p (tv), +faststart, < 48 MiB, 48kHz stereo AAC, ZERO Unicode emojis.
"""
from __future__ import annotations

import argparse
import functools
import http.server
import io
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

EMOJI_RE = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0E\uFE0F\u200D\u2B50\u2B55\u231A-\u23FA]")

COMPOSER_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<title>Live2dMaker Workflow Motion Showcase Compositor</title>
<link rel="preconnect" href="https://fonts.googleapis.com" />
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
<link href="https://fonts.googleapis.com/css2?family=Dela+Gothic+One&family=Fredoka:wght@600;700&family=M+PLUS+Rounded+1c:wght@700;800;900&display=swap" rel="stylesheet" />
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body { width: 1920px; height: 1080px; overflow: hidden; background: #101940; }
  canvas#stage { width: 1920px; height: 1080px; display: block; }
</style>
</head>
<body>
<canvas id="stage" width="1920" height="1080"></canvas>
<script>
(() => {
  "use strict";
  const W = 1920, H = 1080, FPS = 60;
  const CFG = /*__CFG_JSON__*/ {};
  const AUDIO = /*__AUDIO_JSON__*/ {};
  const BPM = Number(AUDIO.bpm || 145.007);
  const TOTAL_FRAMES = Number(AUDIO.total_frames || 1986);
  const BAR_F = (FPS * 240.0) / BPM;  // ~99.3055 frames/bar
  const BEAT_F = BAR_F / 4.0;         // ~24.826 frames/beat

  // Exact bar-locked scene cuts across 20 bars
  const S0 = 0;
  const S1 = Math.round(2 * BAR_F);       // ~199: Step 1A 4K Layer Extraction Explosion
  const S1_ASM = Math.round(2.65 * BAR_F); // ~263: Step 1B Magnetic Z-Order Assembly + Real Live2D Mesh Wireframe!
  const S1_RIG = Math.round(3.85 * BAR_F); // ~382: Step 1C Seamless Handoff -> Real Live 30fps WebGL2 Rig!
  const S2 = Math.round(5 * BAR_F);       // ~497: Step 2 Studio Editor
  const S3 = Math.round(8 * BAR_F);   // ~794: Step 3 16:9 + 9:16 Showcase Videos (1.0x real-time)
  const S4 = Math.round(11 * BAR_F);  // ~1092: Step 4 Streaming HUD Parts Explosion -> 4 Color-Matched Themes
  const S4_THEMES = Math.round(12.35 * BAR_F); // ~1226: HUD Parts snap into 4 Theme Variants!
  const S5 = Math.round(14 * BAR_F);  // ~1390: Step 5 Auto-Generated Stream HUD + Live2D Ready for OBS
  const S5_GAME = Math.round(16 * BAR_F); // ~1589: Halftone Whale Stinger -> Gaming HUD!
  const S6 = Math.round(18 * BAR_F);  // ~1787: Grand Finale Lockup

  // DeepSeekMaid Canonical Palette (ZERO yellow, ZERO clash!)
  const INK   = "#172352";
  const NAVY  = "#22357E";
  const DEEP  = "#1E3A9E";
  const BLUE  = "#3672FF";
  const PERI  = "#85B4FF";
  const CYAN  = "#3CE6FF";
  const AQUA  = "#96F2FF";
  const SKY   = "#E2F2FF";
  const IVORY = "#FAFDFF";
  const WHITE = "#FFFFFF";
  const BLUSH = "#FF6BA9";

  const FONT_EN = "'Fredoka', 'M PLUS Rounded 1c', 'Arial Rounded MT Bold', sans-serif";
  const FONT_JP = "'M PLUS Rounded 1c', 'Yu Gothic UI', sans-serif";
  const FONT_POP = "'Dela Gothic One', 'M PLUS Rounded 1c', sans-serif";

  const canvas = document.getElementById("stage");
  const ctx = canvas.getContext("2d", { alpha: false });
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = "high";

  // Asset Store
  const IMG = {};
  const SEQ = { live2d_rig: [], finale_wink: [], pv_16x9: [], pv_9x16: [], live_sim_chat: [], live_sim_game: [] };

  function loadImg(url) {
    return new Promise((res) => {
      const im = new Image();
      im.onload = () => res(im);
      im.onerror = () => res(null);
      im.src = url;
    });
  }

  window.__preloadAll = async () => {
    try { if (document.fonts) await document.fonts.ready; } catch (_) {}
    const singles = {
      raw_input: "raw_input.jpg",
      hero_full: "hero_full.webp",
      hero_happy: "hero_happy.webp",
      editor_paint: "editor_paint.jpg",
      editor_physics: "editor_physics.jpg",
      editor_deck: "editor_deck.jpg",
      l_headband: "layers/headband.webp",
      l_bangs: "layers/bangs.webp",
      l_side_l: "layers/side_l.webp",
      l_side_r: "layers/side_r.webp",
      l_iris: "layers/iris.webp",
      l_face: "layers/face.webp",
      l_body: "layers/body.webp",
      l_back_hair: "layers/back_hair.webp",
      sp_atelier_wait: "stream_pack/atelier_wait.jpg",
      sp_atelier_chat: "stream_pack/atelier_chat.jpg",
      sp_midnight_wait: "stream_pack/midnight_wait.jpg",
      sp_midnight_game: "stream_pack/midnight_game.jpg",
      sp_pastel_game: "stream_pack/pastel_game.jpg",
      sp_pastel_wait: "stream_pack/pastel_wait.jpg",
      sp_manga_wait: "stream_pack/manga_wait.jpg",
      sp_manga_end: "stream_pack/manga_end.jpg",
      sp_alpha_game: "stream_pack/alpha_game.png",
      hud_pop_title: "hud_parts/hud_pop_title.png",
      hud_whale_bar: "hud_parts/hud_whale_bar.png",
      hud_lace_trim: "hud_parts/hud_lace_trim.png",
      hud_alert: "hud_parts/hud_alert.png",
      hud_chat_rail: "hud_parts/hud_chat_rail.png",
      asm_01_back: "assembly_parts/asm_01_back.webp",
      asm_02_body: "assembly_parts/asm_02_body.webp",
      asm_03_face: "assembly_parts/asm_03_face.webp",
      asm_04_eyes: "assembly_parts/asm_04_eyes.webp",
      asm_05_side_l: "assembly_parts/asm_05_side_l.webp",
      asm_06_side_r: "assembly_parts/asm_06_side_r.webp",
      asm_07_bangs: "assembly_parts/asm_07_bangs.webp",
      asm_08_headband: "assembly_parts/asm_08_headband.webp",
      asm_mesh_wire: "assembly_parts/asm_mesh_wire.webp",
    };
    const jobs = [];
    for (const [k, u] of Object.entries(singles)) {
      jobs.push(loadImg(u).then(im => { IMG[k] = im; }));
    }
    const man = CFG.manifest || {};
    const loadSeq = (name, ext, startIdx = 0) => {
      const n = man[name] || 0;
      SEQ[name] = new Array(n);
      for (let i = 0; i < n; i++) {
        const idx = startIdx + i;
        const fname = String(idx).padStart(4, "0") + "." + ext;
        jobs.push(loadImg(`${name}/${fname}`).then(im => { SEQ[name][i] = im; }));
      }
    };
    loadSeq("live2d_rig", "webp", 0);
    loadSeq("finale_wink", "webp", 0);
    loadSeq("pv_16x9", "jpg", 1);
    loadSeq("pv_9x16", "jpg", 1);
    loadSeq("live_sim_chat", "jpg", 0);
    loadSeq("live_sim_game", "jpg", 0);
    await Promise.all(jobs);
    // Pre-mask real WebGL2 Live2D triangle wireframe to the character's exact silhouette so zero rectangular corner spill appears!
    if (IMG.asm_mesh_wire && SEQ.live2d_rig && SEQ.live2d_rig[0]) {
      const oc = document.createElement("canvas");
      oc.width = IMG.asm_mesh_wire.width;
      oc.height = IMG.asm_mesh_wire.height;
      const octx = oc.getContext("2d");
      octx.drawImage(IMG.asm_mesh_wire, 0, 0);
      octx.globalCompositeOperation = "destination-in";
      octx.drawImage(SEQ.live2d_rig[0], 0, 0, oc.width, oc.height);
      IMG.asm_mesh_masked = oc;
    }
    return { loaded: jobs.length };
  };

  // =========================================================
  // MOTION GRAPHICS MATH & SIGNATURE HALFTONE HELPERS
  // =========================================================
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const easeOutCubic = t => 1 - Math.pow(1 - clamp(t, 0, 1), 3);
  const easeInOutCubic = t => {
    const x = clamp(t, 0, 1);
    return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
  };
  // Damped spring overshoot (mass=0.45, stiffness=220, damping=11 -> ~1.12x peak)
  function springPop(tFrames, delay = 0) {
    const dt = (tFrames - delay) / FPS;
    if (dt <= 0) return 0;
    const w = 22.0, z = 0.54;
    return 1 - Math.exp(-z * w * dt) * (Math.cos(w * Math.sqrt(1 - z * z) * dt) + (z / Math.sqrt(1 - z * z)) * Math.sin(w * Math.sqrt(1 - z * z) * dt));
  }

  function getAudio(f) {
    const idx = clamp(f, 0, (AUDIO.rms?.length || 1) - 1);
    const beatPhase = (f % BEAT_F) / BEAT_F;
    const kick = (AUDIO.kick && AUDIO.kick[idx] !== undefined) ? AUDIO.kick[idx] : Math.exp(-beatPhase * 7.5);
    const rms = (AUDIO.rms && AUDIO.rms[idx] !== undefined) ? AUDIO.rms[idx] : 0.45;
    const bands = (AUDIO.bands && AUDIO.bands[idx]) ? AUDIO.bands[idx] : new Array(22).fill(0.35);
    return { kick, rms, bands, beatPhase };
  }

  function roundRectPath(x, y, w, h, r) {
    const rr = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + rr, y);
    ctx.arcTo(x + w, y, x + w, y + h, rr);
    ctx.arcTo(x + w, y + h, x, y + h, rr);
    ctx.arcTo(x, y + h, x, y, rr);
    ctx.arcTo(x, y, x + w, y, rr);
    ctx.closePath();
  }

  function drawSunburst(cx, cy, radius, rays, color, f, speed = 0.008) {
    ctx.save();
    ctx.translate(cx, cy);
    // 12fps posterized anime PV spin feel!
    const stepF = Math.floor(f / 5) * 5;
    ctx.rotate(stepF * speed);
    ctx.fillStyle = color;
    const step = (Math.PI * 2) / rays;
    for (let i = 0; i < rays; i++) {
      ctx.beginPath();
      ctx.moveTo(0, 0);
      ctx.arc(0, 0, radius, i * step, i * step + step * 0.46);
      ctx.closePath();
      ctx.fill();
    }
    ctx.restore();
  }

  function drawHalftoneDots(x, y, w, h, spacing, baseR, color, f, kick = 0) {
    ctx.save();
    ctx.beginPath(); ctx.rect(x, y, w, h); ctx.clip();
    ctx.fillStyle = color;
    const drift = (f * 0.7) % spacing;
    const r = baseR * (1 + kick * 0.28);
    for (let gx = x - spacing; gx < x + w + spacing; gx += spacing) {
      let row = 0;
      for (let gy = y - spacing; gy < y + h + spacing; gy += spacing) {
        const ox = (row % 2) * (spacing * 0.5);
        ctx.beginPath();
        ctx.arc(gx + ox + drift, gy + drift, r, 0, Math.PI * 2);
        ctx.fill();
        row++;
      }
    }
    ctx.restore();
  }

  function drawScallopedLaceTop(darkMode = false) {
    ctx.save();
    ctx.fillStyle = darkMode ? "#122154" : IVORY;
    ctx.fillRect(0, 0, W, 18);
    ctx.fillStyle = darkMode ? CYAN : BLUE;
    ctx.fillRect(0, 0, W, 5);
    for (let x = 22; x < W + 44; x += 44) {
      ctx.beginPath();
      ctx.arc(x, 18, 19, 0, Math.PI);
      ctx.fillStyle = darkMode ? "#122154" : IVORY;
      ctx.fill();
      ctx.lineWidth = 3.2;
      ctx.strokeStyle = darkMode ? CYAN : INK;
      ctx.stroke();
    }
    ctx.restore();
  }

  function drawStar(x, y, r, fill, stroke = INK, rot = 0) {
    ctx.save(); ctx.translate(x, y); ctx.rotate(rot);
    ctx.beginPath();
    for (let i = 0; i < 8; i++) {
      const a = (i * Math.PI) / 4;
      const rad = i % 2 === 0 ? r : r * 0.34;
      const px = Math.cos(a) * rad, py = Math.sin(a) * rad;
      if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
    }
    ctx.closePath(); ctx.fillStyle = fill; ctx.fill();
    ctx.lineWidth = 3; ctx.strokeStyle = stroke; ctx.stroke();
    ctx.restore();
  }

  function drawWhale(x, y, sc, rot = 0) {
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
    ctx.fillStyle = BLUE; ctx.fill();
    ctx.lineWidth = 5; ctx.strokeStyle = INK; ctx.lineJoin = "round"; ctx.stroke();
    ctx.beginPath(); ctx.ellipse(-4, 20, 26, 9, 0, 0, Math.PI); ctx.fillStyle = SKY; ctx.fill();
    ctx.beginPath(); ctx.arc(-20, -2, 5.5, 0, Math.PI * 2); ctx.fillStyle = INK; ctx.fill();
    ctx.beginPath(); ctx.arc(-22, -4, 2.1, 0, Math.PI * 2); ctx.fillStyle = WHITE; ctx.fill();
    ctx.beginPath(); ctx.ellipse(-10, 7, 6.5, 3.2, 0, 0, Math.PI * 2); ctx.fillStyle = "rgba(255,133,188,0.85)"; ctx.fill();
    ctx.strokeStyle = CYAN; ctx.lineWidth = 4.5; ctx.lineCap = "round";
    ctx.beginPath(); ctx.moveTo(4, -30); ctx.quadraticCurveTo(2, -44, -10, -42); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(8, -30); ctx.quadraticCurveTo(10, -44, 22, -42); ctx.stroke();
    ctx.restore();
  }

  // Welded Multi-Color VTuber Pop-Logo Lettering (3-Pass Stacked: Shadow -> Outer Rim -> Ink -> Alternating Fills!)
  function drawPopText(text, x, y, size, colors, opts = {}) {
    const rot = opts.rot || -0.025;
    const align = opts.align || "left";
    const font = opts.font || FONT_EN;
    const rimCol = opts.rim || WHITE;
    const inkCol = opts.ink || INK;
    const shCol  = opts.shadow || NAVY;
    const chars = Array.from(text);

    ctx.save();
    ctx.font = `900 ${size}px ${font}`;
    const widths = chars.map(c => (c === " " ? size * 0.34 : ctx.measureText(c).width + size * 0.04));
    const totalW = widths.reduce((a, b) => a + b, 0);
    const startX = align === "center" ? x - totalW / 2 : (align === "right" ? x - totalW : x);

    ctx.translate(startX + totalW / 2, y);
    ctx.rotate(rot);
    ctx.translate(-totalW / 2, 0);
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.lineJoin = "round";

    const positions = [];
    let cur = 0;
    for (let i = 0; i < chars.length; i++) {
      const w = widths[i];
      const tilt = ((i % 2 === 0 ? -1 : 1) * 0.045) + (i === 0 ? -0.03 : 0);
      const dy = (i % 2 === 0 ? -3 : 3);
      positions.push({ ch: chars[i], cx: cur + w / 2, cy: dy, tilt, col: colors[i % colors.length] });
      cur += w;
    }

    const drawPass = (dx, dy, sw, col, useCharCol = false) => {
      for (const p of positions) {
        if (p.ch === " ") continue;
        ctx.save();
        ctx.translate(p.cx + dx, p.cy + dy);
        ctx.rotate(p.tilt);
        if (sw > 0) {
          ctx.lineWidth = sw;
          ctx.strokeStyle = col;
          ctx.strokeText(p.ch, 0, 0);
        }
        ctx.fillStyle = useCharCol ? p.col : col;
        ctx.fillText(p.ch, 0, 0);
        ctx.restore();
      }
    };
    drawPass(7, 9, Math.round(size * 0.25), shCol, false);
    drawPass(0, 0, Math.round(size * 0.24), rimCol, false);
    drawPass(0, 0, Math.round(size * 0.14), inkCol, false);
    drawPass(0, 0, 0, WHITE, true);
    ctx.restore();
  }

  function drawPill(text, x, y, bg, fg, border = INK, size = 24, padX = 22, padY = 10) {
    ctx.save();
    ctx.font = `900 ${size}px ${FONT_EN}`;
    const tw = ctx.measureText(text).width;
    const pw = tw + padX * 2, ph = size + padY * 2;
    // Hard offset comic shadow
    roundRectPath(x + 5, y + 6, pw, ph, ph / 2);
    ctx.fillStyle = INK; ctx.fill();
    roundRectPath(x, y, pw, ph, ph / 2);
    ctx.fillStyle = bg; ctx.fill();
    ctx.lineWidth = 3.5; ctx.strokeStyle = border; ctx.stroke();
    ctx.fillStyle = fg; ctx.textAlign = "left"; ctx.textBaseline = "middle";
    ctx.fillText(text, x + padX, y + ph / 2 + 1);
    ctx.restore();
    return pw;
  }

  function drawFramedImage(im, x, y, w, h, radius = 20, borderCol = INK, accentCol = CYAN, shadowCol = "rgba(23,35,82,0.45)", cover = true) {
    if (!im) return;
    ctx.save();
    roundRectPath(x + 10, y + 11, w, h, radius);
    ctx.fillStyle = shadowCol; ctx.fill();

    roundRectPath(x, y, w, h, radius);
    ctx.save(); ctx.clip();
    const ir = im.width / im.height, br = w / h;
    let dw, dh, dx, dy;
    if (cover ? (ir > br) : (ir < br)) {
      dh = h; dw = h * ir; dx = x + (w - dw) / 2; dy = y;
    } else {
      dw = w; dh = w / ir; dx = x; dy = y + (h - dh) / 2;
    }
    ctx.fillStyle = "#101A42"; ctx.fillRect(x, y, w, h);
    ctx.drawImage(im, dx, dy, dw, dh);
    ctx.restore();

    roundRectPath(x, y, w, h, radius);
    ctx.lineWidth = 6; ctx.strokeStyle = borderCol; ctx.stroke();
    roundRectPath(x + 4, y + 4, w - 8, h - 8, Math.max(4, radius - 4));
    ctx.lineWidth = 3; ctx.strokeStyle = accentCol; ctx.stroke();
    ctx.restore();
  }

  function drawAudioWave(x, y, w, h, bands, colA = CYAN, colB = BLUSH) {
    const n = bands.length || 22;
    const gap = 8;
    const bw = (w - gap * (n - 1)) / n;
    ctx.save();
    for (let i = 0; i < n; i++) {
      const v = clamp(bands[i] || 0.15, 0.08, 1.0);
      const bh = Math.max(10, v * h);
      roundRectPath(x + i * (bw + gap), y + h - bh, bw, bh, 6);
      ctx.fillStyle = i % 3 === 0 ? colB : colA;
      ctx.fill();
      ctx.lineWidth = 2; ctx.strokeStyle = INK; ctx.stroke();
    }
    ctx.restore();
  }

  // Persistent Top-Right 6-Stage Pipeline Progress Breadcrumb (High-contrast capsule cleanly below top lace!)
  const STEPS = ["01 IMAGE", "02 LIVE2D", "03 EDITOR", "04 SHOWCASE", "05 HUD PARTS", "06 VIBE CHECK"];
  function drawPipelineTrack(activeIdx, darkBg = false) {
    ctx.save();
    const y = 62;
    const widths = STEPS.map((label, i) => {
      ctx.font = `900 ${i === activeIdx ? 17 : 15}px ${FONT_EN}`;
      return ctx.measureText(label).width + (i === activeIdx ? 24 : 16);
    });
    const totalW = widths.reduce((a, b) => a + b, 0) + (STEPS.length - 1) * 10 + 20;
    const startX = W - 44 - totalW;

    // Sleek dark-navy unified track capsule (100% readable on both light and dark scenes!)
    roundRectPath(startX, y - 22, totalW, 44, 22);
    ctx.fillStyle = "rgba(18, 30, 74, 0.90)";
    ctx.fill();
    ctx.lineWidth = 2.5;
    ctx.strokeStyle = darkBg ? CYAN : WHITE;
    ctx.stroke();

    let cx = startX + 10;
    for (let i = 0; i < STEPS.length; i++) {
      const active = i === activeIdx;
      const done = i < activeIdx;
      const pw = widths[i];
      const ph = active ? 32 : 28;
      const py = y - ph / 2;
      ctx.font = `900 ${active ? 17 : 15}px ${FONT_EN}`;
      if (active) {
        roundRectPath(cx, py, pw, ph, 16);
        ctx.fillStyle = CYAN; ctx.fill();
        ctx.fillStyle = INK;
      } else {
        roundRectPath(cx, py, pw, ph, 14);
        ctx.fillStyle = done ? "rgba(60,230,255,0.20)" : "rgba(255,255,255,0.08)";
        ctx.fill();
        ctx.fillStyle = done ? AQUA : "rgba(255,255,255,0.62)";
      }
      ctx.textAlign = "center"; ctx.textBaseline = "middle";
      ctx.fillText(STEPS[i], cx + pw / 2, y + 1);
      cx += pw + 10;
    }
    ctx.restore();
  }

  // Beat-Synced Diagonal Halftone Transition Wipe (14 frames across any cut boundary)
  function drawDiagonalHalftoneWipe(f, cutFrame, colA = BLUE, colB = CYAN) {
    const dt = f - cutFrame;
    if (dt < -7 || dt > 9) return;
    const u = (dt + 7) / 16; // 0..1
    const bands = [
      { col: colB, off: 0.00 },
      { col: colA, off: 0.08 },
      { col: INK,  off: 0.16 },
    ];
    for (const b of bands) {
      const bu = clamp((u - b.off) / 0.84, 0, 1);
      const headX = bu < 0.5 ? 2320 - easeInOutCubic(bu * 2) * 2760 : -440;
      const tailX = bu < 0.5 ? 2500 : 2500 - easeInOutCubic((bu - 0.5) * 2) * 2960;
      if (tailX <= headX) continue;
      ctx.save();
      ctx.beginPath();
      ctx.moveTo(headX + 260, 0); ctx.lineTo(tailX + 260, 0);
      ctx.lineTo(tailX, H); ctx.lineTo(headX, H); ctx.closePath();
      ctx.fillStyle = b.col; ctx.fill();
      ctx.clip();
      drawHalftoneDots(0, 0, W, H, 40, 8, "rgba(255,255,255,0.18)", f, 0.5);
      ctx.restore();
    }
    if (dt === 0 || dt === 1) {
      ctx.fillStyle = "rgba(150,242,255,0.34)";
      ctx.fillRect(0, 0, W, H);
    }
  }

  // =========================================================
  // ACT 0 (Bars 0-2): HOOK — 1 SINGLE IMAGE -> FULL VTUBER SETUP
  // =========================================================
  function renderAct0Hook(f, lf, aud) {
    const bg = ctx.createLinearGradient(0, 0, 0, H);
    bg.addColorStop(0, IVORY); bg.addColorStop(1, SKY);
    ctx.fillStyle = bg; ctx.fillRect(0, 0, W, H);
    drawHalftoneDots(0, 0, 1140, H, 24, 2.8, "rgba(54,114,255,0.16)", f, aud.kick);

    // Right Cobalt Sunburst Bay
    ctx.save();
    ctx.beginPath(); ctx.moveTo(1160, 0); ctx.lineTo(W, 0); ctx.lineTo(W, H); ctx.lineTo(1060, H); ctx.closePath();
    const rbg = ctx.createLinearGradient(1100, 0, W, H);
    rbg.addColorStop(0, BLUE); rbg.addColorStop(1, DEEP);
    ctx.fillStyle = rbg; ctx.fill(); ctx.clip();
    drawSunburst(1510, 540, 1200, 22, "rgba(255,255,255,0.12)", f, 0.008);
    drawHalftoneDots(1040, 0, 880, H, 22, 3.2, "rgba(23,35,82,0.22)", f, aud.kick);
    ctx.restore();

    // Diagonal Aqua Slash Divider
    ctx.save();
    ctx.beginPath(); ctx.moveTo(1152, 0); ctx.lineTo(1168, 0); ctx.lineTo(1068, H); ctx.lineTo(1052, H); ctx.closePath();
    ctx.fillStyle = CYAN; ctx.fill(); ctx.lineWidth = 4; ctx.strokeStyle = INK; ctx.stroke();
    ctx.restore();

    drawScallopedLaceTop(false);

    // Left Hero Pop-Logo & Value Prop
    const sc1 = springPop(lf, 0);
    ctx.save();
    ctx.translate(92, 238); ctx.scale(sc1, sc1);
    drawPopText("LIVE2DMAKER", 0, 0, 112, [BLUE, WHITE, CYAN, BLUE, BLUSH, WHITE, BLUE, CYAN, WHITE, BLUE, CYAN], { rot: -0.025 });
    ctx.restore();

    const sc2 = springPop(lf, 10);
    ctx.save(); ctx.translate(96, 345); ctx.scale(sc2, sc2);
    ctx.font = `900 44px ${FONT_EN}`;
    ctx.fillStyle = INK; ctx.textAlign = "left"; ctx.textBaseline = "middle";
    ctx.fillText("1 IMAGE  ->  FULL VTUBER SETUP", 0, 0);
    ctx.fillStyle = CYAN; ctx.fillRect(0, 28, 690, 9);
    ctx.restore();

    const sc3 = springPop(lf, 18);
    ctx.save(); ctx.translate(96, 430); ctx.scale(sc3, sc3);
    ctx.font = `800 30px ${FONT_JP}`;
    ctx.fillStyle = NAVY;
    ctx.fillText("1枚のイラストから、Live2D・エディタ・紹介動画・配信HUDまで全部自動生成", 0, 0);
    ctx.restore();

    // Animated 5-Step Pipeline Chips popping in sequentially on beats!
    const chips = [
      ["01", "SINGLE IMAGE", BLUE],
      ["02", "4K LIVE2D RIG", CYAN],
      ["03", "STUDIO EDITOR", BLUE],
      ["04", "SHOWCASE VIDEO", BLUSH],
      ["05", "STREAMING HUD", BLUE],
    ];
    for (let i = 0; i < chips.length; i++) {
      const cs = springPop(lf, 26 + i * 16);
      if (cs <= 0.01) continue;
      const cx = 96 + (i % 2) * 440;
      const cy = 515 + Math.floor(i / 2) * 110;
      ctx.save(); ctx.translate(cx + 180, cy + 36); ctx.scale(cs, cs); ctx.translate(-180, -36);
      drawPill(`${chips[i][0]}  ${chips[i][1]}`, 0, 0, i === 0 ? INK : WHITE, i === 0 ? CYAN : INK, INK, 26, 26, 16);
      ctx.restore();
    }

    // Right: Single Raw Input Image Card + Animated Cyan Scan Laser!
    const cardSc = springPop(lf, 6);
    ctx.save();
    ctx.translate(1510, 550);
    ctx.scale(cardSc * (1 + aud.kick * 0.02), cardSc * (1 + aud.kick * 0.02));
    ctx.rotate(0.03 * Math.sin(f * 0.04));
    drawFramedImage(IMG.raw_input, -295, -420, 590, 840, 26, INK, WHITE, "rgba(10,18,52,0.55)", false);

    // Animated cyan AI scan laser sweeping down the input image!
    const scanU = ((lf % 120) / 120);
    const scanY = -400 + scanU * 800;
    const sgrad = ctx.createLinearGradient(0, scanY - 60, 0, scanY + 12);
    sgrad.addColorStop(0, "rgba(60,230,255,0)");
    sgrad.addColorStop(1, "rgba(60,230,255,0.45)");
    ctx.fillStyle = sgrad; ctx.fillRect(-288, scanY - 60, 576, 60);
    ctx.fillStyle = CYAN; ctx.fillRect(-292, scanY, 584, 6);

    drawPill("INPUT: 1 IMAGE", -155, -452, BLUSH, WHITE, INK, 26, 24, 10);
    ctx.restore();

    drawStar(1090, 145, 28, CYAN, INK, Math.floor(f / 5) * 0.15);
    drawStar(1830, 140, 32, WHITE, INK, -Math.floor(f / 5) * 0.12);
    drawPipelineTrack(0, false);
  }

  // =========================================================
  // ACT 1 (Bars 2-5): STEP 01 — LAYER PEEL -> MAGNETIC Z-ORDER ASSEMBLY + LIVE2D MESH -> LIVE RIG!
  // =========================================================
  function renderAct1Live2D(f, lf, aud) {
    const isAsmPhase = f >= S1_ASM && f < S1_RIG;
    const isRigPhase = f >= S1_RIG;
    const bg = ctx.createLinearGradient(0, 0, W, H);
    bg.addColorStop(0, "#12215C"); bg.addColorStop(0.55, "#1E3D9E"); bg.addColorStop(1, "#0E1842");
    ctx.fillStyle = bg; ctx.fillRect(0, 0, W, H);
    drawSunburst((isAsmPhase || isRigPhase) ? 1410 : 960, 540, 1400, 24, "rgba(60,230,255,0.09)", f, 0.007);
    drawHalftoneDots(0, 0, W, H, 26, 3.0, "rgba(60,230,255,0.16)", f, aud.kick);
    drawScallopedLaceTop(true);

    if (!isAsmPhase && !isRigPhase) {
      // Stage 1A (Bar 2.00..2.65): Real 4K RGBA Layer Peel Explosion!
      const u = easeOutCubic(lf / Math.max(1, S1_ASM - S1 - 10));
      drawPopText("4K LAYER EXTRACTION", 960, 148, 82, [WHITE, CYAN, PERI, WHITE, BLUSH], { align: "center", rim: INK, ink: INK, shadow: "#060B22" });
      drawPill("29 CLEAN 4K RGBA PARTS · ZERO WHITE HALO", 650, 214, CYAN, INK, WHITE, 24, 24, 10);

      // Center ghost reference shrinking slightly as real layers fan outward!
      ctx.save(); ctx.globalAlpha = 1 - u * 0.55;
      drawFramedImage(IMG.raw_input, 960 - 210, 310, 420, 620, 20, WHITE, CYAN, "rgba(0,0,0,0.4)", false);
      ctx.restore();

      const layers = [
        { k: "l_headband",  lbl: "HEADBAND",   tx: 410,  ty: 330, w: 300, h: 200, rot: -0.09 },
        { k: "l_bangs",     lbl: "FRONT BANGS",tx: 1470, ty: 320, w: 310, h: 240, rot:  0.08 },
        { k: "l_side_l",    lbl: "SIDE HAIR L",tx: 260,  ty: 590, w: 230, h: 320, rot: -0.11 },
        { k: "l_side_r",    lbl: "SIDE HAIR R",tx: 1640, ty: 590, w: 230, h: 320, rot:  0.10 },
        { k: "l_iris",      lbl: "360 IRIS",   tx: 580,  ty: 760, w: 190, h: 190, rot: -0.05 },
        { k: "l_face",      lbl: "CLEAN FACE", tx: 1320, ty: 770, w: 250, h: 240, rot:  0.06 },
        { k: "l_back_hair", lbl: "SOLID BACK", tx: 960,  ty: 830, w: 360, h: 220, rot:  0.00 },
      ];
      for (let i = 0; i < layers.length; i++) {
        const L = layers[i];
        const im = IMG[L.k]; if (!im) continue;
        const sp = springPop(lf, i * 3);
        const cx = 960 + (L.tx - 960) * sp;
        const cy = 580 + (L.ty - 580) * sp;
        ctx.save(); ctx.translate(cx, cy); ctx.rotate(L.rot * sp); ctx.scale(sp, sp);
        roundRectPath(-L.w / 2, -L.h / 2, L.w, L.h, 18);
        ctx.fillStyle = "rgba(250,253,255,0.92)"; ctx.fill();
        ctx.lineWidth = 4; ctx.strokeStyle = CYAN; ctx.stroke();
        const ir = im.width / im.height;
        let dw = L.w - 28, dh = dw / ir;
        if (dh > L.h - 46) { dh = L.h - 46; dw = dh * ir; }
        ctx.drawImage(im, -dw / 2, -dh / 2 - 10, dw, dh);
        ctx.font = `900 18px ${FONT_EN}`; ctx.fillStyle = INK; ctx.textAlign = "center";
        ctx.fillText(L.lbl, 0, L.h / 2 - 16);
        ctx.restore();
      }
      drawPipelineTrack(1, true);
      return;
    }

    if (isAsmPhase) {
      // Stage 1B (Bar 2.65..3.85): MAGNETIC Z-ORDER LAYER ASSEMBLY + REAL WEBGL2 LIVE2D MESH WIREFRAME & PHYSICS BONES!
      const af = f - S1_ASM;
      const asmDur = Math.max(1, S1_RIG - S1_ASM);
      const tSc = springPop(af, 0);
      ctx.save(); ctx.translate(88, 184); ctx.scale(tSc, tSc);
      drawPopText("AUTO-RIG ASSEMBLY", 0, 0, 82, [WHITE, CYAN, PERI, WHITE, BLUSH], { rim: INK, ink: INK, shadow: "#070C24" });
      ctx.restore();

      ctx.font = `900 28px ${FONT_JP}`; ctx.fillStyle = AQUA; ctx.textAlign = "left";
      ctx.fillText("Zオーダー自動組立 · 20×24デフォーマメッシュ · 物理ボーン構築", 92, 254);

      // 8 Real Pixel-Exact Aligned Transparent Assembly Layers snapping in exact back-to-front Z-order!
      const asmLayers = [
        { k: "asm_01_back",     z: "Z-01", lbl: "BACK HAIR",     t0: 0,  ox:   0, oy:  210, rot:  0.00, sc: 0.90, pt: [0.50, 0.56] },
        { k: "asm_02_body",     z: "Z-02", lbl: "NECK & BODY",   t0: 8,  ox:  90, oy:  260, rot:  0.04, sc: 0.92, pt: [0.50, 0.72] },
        { k: "asm_03_face",     z: "Z-03", lbl: "FACE & EARS",   t0: 16, ox: -90, oy: -180, rot: -0.05, sc: 0.88, pt: [0.50, 0.36] },
        { k: "asm_04_eyes",     z: "Z-04", lbl: "5-CH EYES",     t0: 24, ox:   0, oy: -120, rot:  0.00, sc: 1.24, pt: [0.50, 0.35] },
        { k: "asm_05_side_l",   z: "Z-05", lbl: "SIDE LOCK L",   t0: 32, ox:-310, oy:  -40, rot: -0.14, sc: 0.96, pt: [0.34, 0.44] },
        { k: "asm_06_side_r",   z: "Z-06", lbl: "SIDE LOCK R",   t0: 40, ox: 310, oy:  -40, rot:  0.14, sc: 0.96, pt: [0.66, 0.44] },
        { k: "asm_07_bangs",    z: "Z-07", lbl: "FRONT BANGS",   t0: 48, ox:  80, oy: -230, rot:  0.08, sc: 1.06, pt: [0.50, 0.28] },
        { k: "asm_08_headband", z: "Z-08", lbl: "MAID HEADBAND", t0: 56, ox:   0, oy: -250, rot: -0.06, sc: 1.14, pt: [0.50, 0.19] },
      ];

      // Left Live Z-Order Assembly Stack Checklist (lights up beat-by-beat as each layer locks in!)
      const flyDur = 14;
      for (let i = 0; i < asmLayers.length; i++) {
        const L = asmLayers[i];
        const locked = af >= (L.t0 + flyDur - 3);
        const flying = af >= L.t0 && !locked;
        const col = i % 2, row = Math.floor(i / 2);
        const px = 92 + col * 425, py = 304 + row * 94;
        const pop = locked ? (1 + Math.max(0, 1 - (af - (L.t0 + flyDur - 3)) / 10) * 0.08) : 1.0;

        ctx.save();
        ctx.translate(px + 198, py + 34); ctx.scale(pop, pop); ctx.translate(-198, -34);
        roundRectPath(0, 0, 396, 68, 16);
        ctx.fillStyle = locked ? "rgba(250,253,255,0.95)" : (flying ? "rgba(60,230,255,0.28)" : "rgba(12,22,60,0.72)");
        ctx.fill();
        ctx.lineWidth = locked ? 4 : 2.5;
        ctx.strokeStyle = locked ? CYAN : (flying ? BLUSH : "rgba(133,180,255,0.42)");
        ctx.stroke();

        // Z-Order Tag Pill
        roundRectPath(12, 14, 78, 40, 12);
        ctx.fillStyle = locked ? BLUE : (flying ? BLUSH : "rgba(255,255,255,0.12)");
        ctx.fill();
        ctx.font = `900 18px ${FONT_EN}`;
        ctx.fillStyle = WHITE; ctx.textAlign = "center"; ctx.textBaseline = "middle";
        ctx.fillText(L.z, 51, 35);

        ctx.font = `900 22px ${FONT_EN}`;
        ctx.fillStyle = locked ? INK : WHITE; ctx.textAlign = "left";
        ctx.fillText(L.lbl, 106, 35);

        // Live Lock Status Indicator
        ctx.font = `900 16px ${FONT_EN}`; ctx.textAlign = "right";
        ctx.fillStyle = locked ? BLUE : (flying ? AQUA : "rgba(255,255,255,0.40)");
        ctx.fillText(locked ? "LOCKED" : (flying ? "SNAP..." : "WAIT"), 378, 35);
        ctx.restore();
      }

      // Live Assembly & Mesh Progress Bar
      const pct = clamp(af / (asmDur - 12), 0, 1);
      roundRectPath(92, 704, 822, 34, 17);
      ctx.fillStyle = "rgba(10,18,52,0.85)"; ctx.fill();
      ctx.lineWidth = 3; ctx.strokeStyle = CYAN; ctx.stroke();
      const fw = Math.max(24, Math.round(814 * pct));
      roundRectPath(96, 708, fw, 26, 13);
      const pg = ctx.createLinearGradient(96, 0, 910, 0);
      pg.addColorStop(0, BLUE); pg.addColorStop(0.65, CYAN); pg.addColorStop(1, BLUSH);
      ctx.fillStyle = pg; ctx.fill();
      ctx.font = `900 17px ${FONT_EN}`; ctx.fillStyle = WHITE; ctx.textAlign = "right"; ctx.textBaseline = "middle";
      ctx.fillText(`${Math.round(pct * 100)}%`, 900, 722);

      // Kinetic Bottom Status Pill
      const stTxt = af < 66 ? "STACKING 4K RGBA LAYERS IN Z-ORDER..."
        : (af < 104 ? "BINDING REAL LIVE2D MESH & PHYSICS BONES..."
        : "RIG LOCKED!  ACTIVATING 60FPS WEBGL2");
      const stBg = af < 66 ? CYAN : (af < 104 ? BLUSH : CYAN);
      const stFg = af < 66 ? INK : (af < 104 ? WHITE : INK);
      drawPill(stTxt, 92, 780, stBg, stFg, WHITE, 25, 26, 13);

      // RIGHT STAGE (cx=1410, cy=585 — PIXEL-EXACT MATCH TO STAGE 1C LIVE RIG!)
      const dh = 980, dw = dh * (920 / 1080);
      const stageX = 1410 - dw / 2;
      const stageY = 585 - dh / 2 + 20;

      // Holographic Cyan Blueprint Alignment Guides Behind Model
      ctx.save();
      ctx.strokeStyle = "rgba(60,230,255,0.34)"; ctx.lineWidth = 2; ctx.setLineDash([8, 8]);
      ctx.beginPath(); ctx.moveTo(1410, 80); ctx.lineTo(1410, 1040); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(1060, stageY + dh * 0.35); ctx.lineTo(1760, stageY + dh * 0.35); ctx.stroke();
      ctx.setLineDash([]);
      ctx.strokeStyle = "rgba(60,230,255,0.22)"; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.arc(1410, stageY + dh * 0.34, 210 + Math.sin(af * 0.14) * 6, 0, Math.PI * 2); ctx.stroke();
      ctx.restore();

      // Draw all 8 real pixel-exact layers flying in & snapping magnetically!
      for (let i = 0; i < asmLayers.length; i++) {
        const L = asmLayers[i];
        const im = IMG[L.k];
        if (!im || af < L.t0) continue;
        const u = clamp((af - L.t0) / flyDur, 0, 1);
        const e = easeOutCubic(u);
        const inv = 1 - e;
        const curDx = L.ox * inv;
        const curDy = L.oy * inv;
        const curRot = L.rot * inv;
        const curSc = 1 + (L.sc - 1) * inv;
        const px = stageX + L.pt[0] * dw;
        const py = stageY + L.pt[1] * dh;

        ctx.save();
        ctx.globalAlpha = clamp(u * 2.4, 0, 1);
        ctx.translate(px + curDx, py + curDy);
        ctx.rotate(curRot);
        ctx.scale(curSc, curSc);
        ctx.drawImage(im, stageX - px, stageY - py, dw, dh);
        ctx.restore();

        // Expanding Cyan Magnetic Lock-In Ring + Comic Sparkle Flash on Snap Impact!
        const impactF = af - (L.t0 + flyDur - 2);
        if (impactF >= 0 && impactF < 16) {
          const iu = impactF / 16;
          ctx.save();
          ctx.globalAlpha = (1 - iu) * 0.92;
          ctx.strokeStyle = i % 2 === 0 ? CYAN : BLUSH;
          ctx.lineWidth = 5 * (1 - iu) + 1.5;
          ctx.beginPath();
          ctx.arc(px, py, 24 + iu * 115, 0, Math.PI * 2);
          ctx.stroke();
          drawStar(px + 34 * iu, py - 34 * iu, 20 * (1 - iu * 0.5), WHITE, CYAN, iu * 1.4);
          ctx.restore();
        }
      }

      // REAL WebGL2 Live2D Triangular Deformer Mesh Wireframe & Physics Pendulum Bones Laser Sweep (af >= 64)!
      if (af >= 64) {
        const mf = af - 64;
        const scanU = easeInOutCubic(clamp(mf / 36, 0, 1));
        const scanY = stageY + 60 + scanU * (dh - 80);
        const meshAlpha = mf < 44 ? 0.92 : clamp(1 - (mf - 44) / 14, 0.25, 0.92);

        // 1. Real Silhouette-Masked WebGL2 Triangle Deformer Mesh revealed cleanly above the cyan scan beam!
        const meshIm = IMG.asm_mesh_masked || IMG.asm_mesh_wire;
        if (meshIm) {
          ctx.save();
          ctx.beginPath();
          ctx.rect(stageX - 20, stageY - 20, dw + 40, Math.max(0, scanY - stageY + 20));
          ctx.clip();
          ctx.globalAlpha = meshAlpha;
          ctx.drawImage(meshIm, stageX, stageY, dw, dh);
          ctx.restore();
        }

        // 2. Luminous Cyan Laser Scanner Beam sweeping down the rig!
        if (mf < 40) {
          const lg = ctx.createLinearGradient(0, scanY - 70, 0, scanY + 12);
          lg.addColorStop(0, "rgba(60,230,255,0)");
          lg.addColorStop(0.85, "rgba(60,230,255,0.45)");
          lg.addColorStop(1, "rgba(255,255,255,0.95)");
          ctx.fillStyle = lg;
          ctx.fillRect(stageX + 30, scanY - 70, dw - 60, 74);
          ctx.fillStyle = CYAN;
          ctx.fillRect(stageX + 20, scanY, dw - 40, 5);
        }

        // 3. Exact Landmark Rig Pivots & 4-Segment Hair Physics Pendulum Bone Chains!
        const M = CFG.assembly_meta || {};
        const pt = (k, fb) => {
          const v = M[k] || fb;
          return [stageX + v[0] * dw, stageY + v[1] * dh];
        };
        const pHead = pt("head", [0.5, 0.32]);
        const pEyeL = pt("eyeL", [0.44, 0.35]);
        const pEyeR = pt("eyeR", [0.56, 0.35]);
        const pNeck = pt("neck", [0.5, 0.48]);
        const pSL0  = pt("sideLRoot", [0.34, 0.31]), pSL1 = pt("sideLTip", [0.31, 0.61]);
        const pSR0  = pt("sideRRoot", [0.66, 0.31]), pSR1 = pt("sideRTip", [0.69, 0.61]);
        const pBR0  = pt("bangsRoot", [0.50, 0.23]), pBR1 = pt("bangsTip", [0.50, 0.34]);

        const drawBoneChain = (a, b, segs, col, swayPhase) => {
          if (scanY < a[1]) return;
          ctx.save();
          ctx.globalAlpha = meshAlpha;
          const pts = [];
          for (let s = 0; s <= segs; s++) {
            const t = s / segs;
            const sw = Math.sin(mf * 0.22 + swayPhase + s * 0.7) * (t * t * 14);
            pts.push([a[0] + (b[0] - a[0]) * t + sw, a[1] + (b[1] - a[1]) * t]);
          }
          ctx.strokeStyle = col; ctx.lineWidth = 4;
          ctx.beginPath();
          ctx.moveTo(pts[0][0], pts[0][1]);
          for (let s = 1; s < pts.length; s++) ctx.lineTo(pts[s][0], pts[s][1]);
          ctx.stroke();
          for (let s = 0; s < pts.length; s++) {
            ctx.beginPath(); ctx.arc(pts[s][0], pts[s][1], s === 0 ? 7 : 5.5, 0, Math.PI * 2);
            ctx.fillStyle = s === 0 ? WHITE : col; ctx.fill();
            ctx.lineWidth = 2.5; ctx.strokeStyle = INK; ctx.stroke();
          }
          ctx.restore();
        };

        // Hair 4-segment physics pendulums + Head/Neck spine!
        drawBoneChain(pNeck, pHead, 2, WHITE, 0.0);
        drawBoneChain(pBR0, pBR1, 3, CYAN, 0.5);
        drawBoneChain(pSL0, pSL1, 4, CYAN, 1.2);
        drawBoneChain(pSR0, pSR1, 4, CYAN, 2.0);

        // Dual 5-Channel Jelly Eye Lock-On Reticles!
        if (scanY >= pEyeL[1]) {
          for (const ep of [pEyeL, pEyeR]) {
            ctx.save();
            ctx.globalAlpha = meshAlpha;
            ctx.strokeStyle = BLUSH; ctx.lineWidth = 3.5;
            ctx.beginPath(); ctx.arc(ep[0], ep[1], 24 + Math.sin(mf * 0.25) * 2.5, 0, Math.PI * 2); ctx.stroke();
            ctx.fillStyle = WHITE;
            ctx.beginPath(); ctx.arc(ep[0], ep[1], 4.5, 0, Math.PI * 2); ctx.fill();
            ctx.restore();
          }
        }
      }

      drawPipelineTrack(1, true);
      return;
    }

    // Stage 1C (Bar 3.85..5.00): SEAMLESS PIXEL-EXACT HANDOFF -> REAL LIVE 60FPS WEBGL2 RIG ANIMATING!
    const rf = f - S1_RIG;
    if (rf < 4) {
      ctx.fillStyle = `rgba(150,242,255,${0.48 * (1 - rf / 4)})`;
      ctx.fillRect(0, 0, W, H);
    }

    // Left Kinetic Feature Stack
    const tSc = springPop(rf, 0);
    ctx.save(); ctx.translate(88, 196); ctx.scale(tSc, tSc);
    drawPopText("AUTO-RIGGED LIVE2D", 0, 0, 86, [WHITE, CYAN, PERI, WHITE, BLUSH], { rim: INK, ink: INK, shadow: "#070C24" });
    ctx.restore();

    ctx.font = `900 32px ${FONT_JP}`; ctx.fillStyle = AQUA; ctx.textAlign = "left";
    ctx.fillText("5チャンネルぷるぷる瞳 · 4セグメント髪物理 · 12表情", 92, 275);

    const rigSeq = SEQ.live2d_rig;
    // TRUE 1.0x real-time 30fps playback starting seamlessly from exact dead-front frame 0 -> turn -> blink -> lip-sync -> HAPPY (^ ^)!
    const rIdx = clamp(Math.floor(rf / 2), 0, Math.max(0, rigSeq.length - 1));
    const rIm = rigSeq[rIdx];

    // Live Expression Tag synchronized to the exact 30fps captured rig timeline (t = rIdx / 30.0)!
    const exprLabel = rIdx < 34 ? "3D HEAD TURN + A·I·U·E·O LIP-SYNC"
      : (rIdx < 68 ? "EXPRESSION: HAPPY (^ ^) + BLUSH"
      : "EXPRESSION: WIDE-EYED (0.42x IRIS)");

    const cards = [
      ["5-CHANNEL JELLY EYES", "Elastic iris, lash & 3-stage highlight physics"],
      ["ANALYTICAL SDF MOUTH", "Crisp A / I / U / E / O lip-sync at any zoom"],
      ["4-SEGMENT HAIR PHYSICS", "Spherical 3D head turn + solid 4K back veil"],
    ];
    for (let i = 0; i < cards.length; i++) {
      const cs = springPop(rf, 6 + i * 10);
      const cy = 355 + i * 146;
      ctx.save(); ctx.translate(92, cy); ctx.scale(cs, cs);
      ctx.fillStyle = CYAN; ctx.fillRect(0, 8, 9, 96);
      ctx.font = `900 34px ${FONT_EN}`; ctx.fillStyle = WHITE;
      ctx.fillText(cards[i][0], 28, 42);
      ctx.font = `700 24px ${FONT_JP}`; ctx.fillStyle = SKY;
      ctx.fillText(cards[i][1], 28, 84);
      ctx.restore();
    }

    drawPill(exprLabel, 92, 825, rIdx >= 34 ? BLUSH : CYAN, rIdx >= 34 ? WHITE : INK, WHITE, 27, 26, 14);

    // Right: REAL 4K WebGL2 DeepSeekMaid Character (exact same x=1410, y=585, dh=980 as Stage 1B!)
    if (rIm) {
      const bPop = 1 + aud.kick * 0.022;
      ctx.save();
      ctx.translate(1410, 585);
      ctx.scale(bPop, bPop);
      const g = ctx.createRadialGradient(0, -40, 40, 0, -40, 460);
      g.addColorStop(0, "rgba(60,230,255,0.34)"); g.addColorStop(1, "rgba(60,230,255,0)");
      ctx.fillStyle = g; ctx.beginPath(); ctx.arc(0, -40, 460, 0, Math.PI * 2); ctx.fill();
      const dh = 980, dw = dh * (rIm.width / rIm.height);
      ctx.drawImage(rIm, -dw / 2, -dh / 2 + 20, dw, dh);
      ctx.restore();
    }

    drawStar(1055, 220, 26, CYAN, INK, Math.floor(f / 5) * 0.14);
    drawStar(1815, 230, 30, BLUSH, WHITE, -Math.floor(f / 5) * 0.12);
    drawPipelineTrack(1, true);
  }

  // =========================================================
  // ACT 2 (Bars 5-8): STEP 02 — BUILT-IN 4K LIGHT STUDIO EDITOR
  // =========================================================
  function renderAct2Editor(f, lf, aud) {
    // Bright Light Atelier Theme (Mandatory per motion-graphics-video skill!)
    const bg = ctx.createLinearGradient(0, 0, 0, H);
    bg.addColorStop(0, IVORY); bg.addColorStop(1, "#DCEEFF");
    ctx.fillStyle = bg; ctx.fillRect(0, 0, W, H);
    drawHalftoneDots(0, 0, W, H, 22, 2.8, "rgba(54,114,255,0.16)", f, aud.kick);
    drawScallopedLaceTop(false);

    const subDur = (S3 - S2) / 3.0;
    const subIdx = clamp(Math.floor(lf / subDur), 0, 2);
    const subLf = lf - subIdx * subDur;
    const shots = [
      { im: IMG.editor_paint,   tag: "LIGHT-MODE LAYER PAINT",    jp: "ブラウザ上で直接ペイント & 色調補正" },
      { im: IMG.editor_physics, tag: "LIVE PHYSICS & RIG TUNER",  jp: "瞳・髪・口の動きをリアルタイム調整" },
      { im: IMG.editor_deck,    tag: "ZERO-ADMIN .EXE + 1-DRAG OBS", jp: "インストール不要・OBSへワンクリック連携" },
    ];
    const cur = shots[subIdx];

    const hSc = springPop(lf, 0);
    ctx.save(); ctx.translate(76, 134); ctx.scale(hSc, hSc);
    drawPopText("BUILT-IN 4K STUDIO", 0, 0, 78, [BLUE, WHITE, CYAN, BLUE, BLUSH, WHITE], { rot: -0.015 });
    ctx.restore();

    const pSc = springPop(subLf, 0);
    ctx.save(); ctx.translate(76, 200); ctx.scale(pSc, pSc);
    const pw = drawPill(cur.tag, 0, 0, subIdx === 2 ? BLUSH : INK, subIdx === 2 ? WHITE : CYAN, INK, 24, 24, 11);
    ctx.font = `900 28px ${FONT_JP}`; ctx.fillStyle = NAVY; ctx.textAlign = "left";
    ctx.fillText(cur.jp, pw + 26, 29);
    ctx.restore();

    // Main Crisp Framed Real Studio UI Screenshot with subtle Ken Burns glide
    const uiSc = springPop(subLf, 2);
    const zoom = 1.0 + (subLf / subDur) * 0.03;
    ctx.save();
    ctx.translate(700, 635);
    ctx.scale(uiSc, uiSc);
    roundRectPath(-620, -345, 1240, 690, 24);
    ctx.fillStyle = "rgba(23,35,82,0.22)"; ctx.fill();
    ctx.save();
    roundRectPath(-628, -354, 1240, 690, 24);
    ctx.clip();
    if (cur.im) {
      const iw = 1240 * zoom, ih = iw / (cur.im.width / cur.im.height);
      ctx.fillStyle = IVORY; ctx.fillRect(-628, -354, 1240, 690);
      ctx.drawImage(cur.im, -iw / 2, -354 + (690 - ih) / 2, iw, ih);
    }
    ctx.restore();
    roundRectPath(-628, -354, 1240, 690, 24);
    ctx.lineWidth = 6; ctx.strokeStyle = INK; ctx.stroke();
    ctx.restore();

    // Right: Live DeepSeekMaid Reacting Beside the Editor at TRUE 1.0x 30fps real-time speed!
    const rigSeq = SEQ.live2d_rig;
    const rIm = rigSeq[Math.floor(lf / 2) % Math.max(1, rigSeq.length)];
    if (rIm) {
      const dh = 760, dw = dh * (rIm.width / rIm.height);
      ctx.drawImage(rIm, 1620 - dw / 2, 330 + Math.sin(f * 0.08) * 8, dw, dh);
    }
    drawPill("29-LAYER 4K .PSD", 1410, 240, WHITE, INK, INK, 22, 20, 10);
    drawPill("ZERO RE-RIG ROUND-TRIP", 1410, 304, CYAN, INK, INK, 21, 20, 10);

    drawPipelineTrack(2, false);
  }

  // =========================================================
  // ACT 3 (Bars 8-11): STEP 03 — AUTO MOTION SHOWCASE VIDEOS (16:9 + 9:16!)
  // =========================================================
  function renderAct3Video(f, lf, aud) {
    const bg = ctx.createLinearGradient(0, 0, W, H);
    bg.addColorStop(0, "#101B4A"); bg.addColorStop(0.5, "#1F44B8"); bg.addColorStop(1, "#12215C");
    ctx.fillStyle = bg; ctx.fillRect(0, 0, W, H);
    drawSunburst(960, 540, 1400, 26, "rgba(255,255,255,0.09)", f, -0.008);
    drawHalftoneDots(0, 0, W, H, 24, 3.0, "rgba(60,230,255,0.18)", f, aud.kick);
    drawScallopedLaceTop(true);

    const hSc = springPop(lf, 0);
    ctx.save(); ctx.translate(82, 136); ctx.scale(hSc, hSc);
    drawPopText("AUTO SHOWCASE VIDEOS", 0, 0, 82, [WHITE, CYAN, PERI, WHITE, BLUSH], { rim: INK, ink: INK, shadow: "#060B22" });
    ctx.restore();

    ctx.font = `900 28px ${FONT_JP}`; ctx.fillStyle = AQUA; ctx.textAlign = "left";
    ctx.fillText("音楽のビート & 22バンドFFTに完全同期 · 16:9 & 9:16 紹介動画を自動生成", 86, 206);

    // Left: REAL Playing 16:9 Showcase Video at TRUE 1.0x 30fps real-time speed!
    const v16 = SEQ.pv_16x9;
    const im16 = v16[clamp(Math.floor(lf / 2), 0, Math.max(0, v16.length - 1))];
    const sc16 = springPop(lf, 6);
    ctx.save();
    ctx.translate(650, 575); ctx.scale(sc16 * (1 + aud.kick * 0.018), sc16 * (1 + aud.kick * 0.018)); ctx.rotate(-0.018);
    drawFramedImage(im16, -540, -304, 1080, 608, 22, WHITE, CYAN, "rgba(5,10,30,0.65)", true);
    drawPill("16:9  SHOWCASE VIDEO  ·  1080p60", -520, -342, BLUE, WHITE, WHITE, 22, 20, 9);
    ctx.restore();

    // Right: REAL Playing 9:16 Vertical Showcase Video at TRUE 1.0x 30fps real-time speed!
    const v9 = SEQ.pv_9x16;
    const im9 = v9[clamp(Math.floor(lf / 2), 0, Math.max(0, v9.length - 1))];
    const sc9 = springPop(lf, 16);
    ctx.save();
    ctx.translate(1545, 580); ctx.scale(sc9 * (1 + aud.kick * 0.022), sc9 * (1 + aud.kick * 0.022)); ctx.rotate(0.032);
    // Sleek Phone Outer Bezel
    roundRectPath(-214, -372, 428, 744, 42);
    ctx.fillStyle = "#080E26"; ctx.fill();
    ctx.lineWidth = 5; ctx.strokeStyle = CYAN; ctx.stroke();
    drawFramedImage(im9, -196, -348, 392, 696, 30, INK, BLUSH, "rgba(0,0,0,0)", true);
    drawPill("9:16  VERTICAL SHOWCASE", -168, -408, BLUSH, WHITE, WHITE, 22, 20, 9);
    ctx.restore();

    // Bottom Real 22-Band Audio-Reactive FFT Equalizer!
    drawAudioWave(96, 940, 1080, 92, aud.bands, CYAN, BLUSH);

    drawStar(1245, 290, 28, CYAN, WHITE, Math.floor(f / 5) * 0.14);
    drawStar(1820, 240, 26, BLUSH, WHITE, -Math.floor(f / 5) * 0.14);
    drawPipelineTrack(3, true);
  }

  // =========================================================
  // ACT 4 (Bars 11-14): STEP 04 — STREAMING HUD PARTS EXPLOSION -> 4 COLOR-MATCHED THEMES!
  // =========================================================
  function renderAct4StreamPack(f, lf, aud) {
    const isThemes = f >= S4_THEMES;
    const bg = ctx.createLinearGradient(0, 0, 0, H);
    bg.addColorStop(0, IVORY); bg.addColorStop(1, SKY);
    ctx.fillStyle = bg; ctx.fillRect(0, 0, W, H);
    drawHalftoneDots(0, 0, W, H, 22, 2.8, "rgba(54,114,255,0.16)", f, aud.kick);
    drawScallopedLaceTop(false);

    const hSc = springPop(lf, 0);
    ctx.save(); ctx.translate(76, 134); ctx.scale(hSc, hSc);
    drawPopText(
      isThemes ? "4 COLOR-MATCHED THEMES" : "GENERATED STREAM HUD PARTS",
      0, 0, isThemes ? 76 : 72, [BLUE, WHITE, CYAN, BLUE, BLUSH], { rot: -0.015 }
    );
    ctx.restore();

    // Extracted Character Color Palette Swatch Strip!
    const swatches = [
      ["#172352", "INK"], ["#3672FF", "COBALT"], ["#3CE6FF", "AQUA"], ["#FAFDFF", "LACE"], ["#FF6BA9", "BLUSH"]
    ];
    for (let i = 0; i < swatches.length; i++) {
      const sc = springPop(lf, 4 + i * 4);
      const sx = 82 + i * 172, sy = 198;
      ctx.save(); ctx.translate(sx + 70, sy + 24); ctx.scale(sc, sc); ctx.translate(-70, -24);
      roundRectPath(0, 0, 156, 46, 23);
      ctx.fillStyle = WHITE; ctx.fill(); ctx.lineWidth = 3; ctx.strokeStyle = INK; ctx.stroke();
      ctx.beginPath(); ctx.arc(23, 23, 14, 0, Math.PI * 2);
      ctx.fillStyle = swatches[i][0]; ctx.fill(); ctx.lineWidth = 2.5; ctx.strokeStyle = INK; ctx.stroke();
      ctx.font = `900 17px ${FONT_EN}`; ctx.fillStyle = INK; ctx.textAlign = "left"; ctx.textBaseline = "middle";
      ctx.fillText(swatches[i][1], 46, 24);
      ctx.restore();
    }

    if (!isThemes) {
      // Phase 4A: STREAMING HUD PARTS EXPLOSION (pure clean modular HUD parts ONLY — zero fake chat/dummy text!)
      drawPill("FROM MODEL PALETTE -> 6 MODULAR OBS HUD PARTS", 965, 198, INK, CYAN, INK, 20, 20, 10);

      const hudParts = [
        { k: "hud_pop_title", lbl: "POP-LOGO TITLE",     tx: 385,  ty: 430, w: 540, h: 215, rot: -0.04, dark: false },
        { k: "hud_lace_trim", lbl: "MAID LACE TRIM",     tx: 970,  ty: 410, w: 480, h: 175, rot:  0.02, dark: false },
        { k: "hud_alert",     lbl: "ALERT BANNER FRAME", tx: 1545, ty: 430, w: 520, h: 215, rot:  0.04, dark: false },
        { k: "hud_whale_bar", lbl: "WHALE PROGRESS BAR", tx: 395,  ty: 765, w: 550, h: 210, rot: -0.03, dark: false },
        { k: "sp_alpha_game", lbl: "16:9 ALPHA CUTOUT",  tx: 970,  ty: 760, w: 470, h: 280, rot:  0.00, dark: true  },
        { k: "hud_chat_rail", lbl: "CHAT BOX FRAME",     tx: 1555, ty: 760, w: 440, h: 285, rot:  0.03, dark: false },
      ];
      for (let i = 0; i < hudParts.length; i++) {
        const P = hudParts[i];
        const im = IMG[P.k]; if (!im) continue;
        const sp = springPop(lf, 4 + i * 5);
        const cx = 960 + (P.tx - 960) * sp;
        const cy = 600 + (P.ty - 600) * sp;
        ctx.save(); ctx.translate(cx, cy); ctx.rotate(P.rot * sp); ctx.scale(sp, sp);
        // Hard comic offset shadow
        roundRectPath(-P.w / 2 + 8, -P.h / 2 + 9, P.w, P.h, 20);
        ctx.fillStyle = "rgba(23,35,82,0.28)"; ctx.fill();
        // Card surface with subtle alpha-checkerboard proof!
        roundRectPath(-P.w / 2, -P.h / 2, P.w, P.h, 20);
        ctx.save(); ctx.clip();
        const sq = 18;
        for (let ry = -P.h / 2; ry < P.h / 2; ry += sq) {
          for (let rx = -P.w / 2; rx < P.w / 2; rx += sq) {
            const even = (Math.floor((rx + P.w / 2) / sq) + Math.floor((ry + P.h / 2) / sq)) % 2 === 0;
            ctx.fillStyle = P.dark
              ? (even ? "#233261" : "#182347")
              : (even ? "#FFFFFF" : "#EAF3FF");
            ctx.fillRect(rx, ry, sq, sq);
          }
        }
        const padT = 18, padB = 46, padX = 20;
        const availW = P.w - padX * 2, availH = P.h - padT - padB;
        const ir = im.width / im.height;
        let dw = availW, dh = dw / ir;
        if (dh > availH) { dh = availH; dw = dh * ir; }
        ctx.drawImage(im, -dw / 2, -P.h / 2 + padT + (availH - dh) / 2, dw, dh);
        ctx.restore();
        // Crisp ink + cyan border
        roundRectPath(-P.w / 2, -P.h / 2, P.w, P.h, 20);
        ctx.lineWidth = 4.5; ctx.strokeStyle = INK; ctx.stroke();
        // Bottom part label bar
        roundRectPath(-P.w / 2 + 16, P.h / 2 - 40, P.w - 32, 30, 15);
        ctx.fillStyle = P.dark ? CYAN : INK; ctx.fill();
        ctx.font = `900 17px ${FONT_EN}`;
        ctx.fillStyle = P.dark ? INK : WHITE;
        ctx.textAlign = "center"; ctx.textBaseline = "middle";
        ctx.fillText(P.lbl, 0, P.h / 2 - 24);
        ctx.restore();
      }

      ctx.font = `900 30px ${FONT_JP}`; ctx.fillStyle = NAVY; ctx.textAlign = "left";
      ctx.fillText("モデルのカラーから配信HUDパーツ（タイトル・レース・通知枠・コメント枠・透過枠）を自動生成", 86, 1012);
      drawPipelineTrack(4, false);
      return;
    }

    // Phase 4B: Beat-Synced 4-Variant Theme Carousel (Pop Atelier -> Midnight -> Pastel -> Manga!)
    const tLf = f - S4_THEMES;
    if (tLf < 3) {
      ctx.fillStyle = "rgba(150,242,255,0.42)";
      ctx.fillRect(0, 0, W, H);
    }
    const seg = (S5 - S4_THEMES) / 4.0;
    const vIdx = clamp(Math.floor(tLf / seg), 0, 3);
    const vLf = tLf - vIdx * seg;
    const variants = [
      { name: "V1: POP ATELIER",   jp: "ハーフトーン & メイドレース",   a: IMG.sp_atelier_wait,  b: IMG.sp_atelier_chat,  pill: BLUE,  fg: WHITE },
      { name: "V2: MIDNIGHT ABYSS",jp: "深海バイオルミネセンス夜配信", a: IMG.sp_midnight_wait, b: IMG.sp_midnight_game, pill: INK,   fg: CYAN  },
      { name: "V3: PASTEL CAFE",   jp: "ライトモード対応パステル喫茶", a: IMG.sp_pastel_wait,   b: IMG.sp_pastel_game,   pill: BLUSH, fg: WHITE },
      { name: "V4: MANGA ZINE",    jp: "集中線 & コミックポップ",       a: IMG.sp_manga_wait,    b: IMG.sp_manga_end,     pill: CYAN,  fg: INK   },
    ];
    const cur = variants[vIdx];

    const cSc = springPop(vLf, 0);
    ctx.save();
    ctx.translate(585, 620); ctx.scale(cSc, cSc); ctx.rotate(-0.015);
    drawFramedImage(cur.a, -490, -276, 980, 552, 22, INK, CYAN, "rgba(23,35,82,0.38)", true);
    drawPill(cur.name, -470, -314, cur.pill, cur.fg, INK, 26, 24, 10);
    ctx.restore();

    const cSc2 = springPop(vLf, 6);
    ctx.save();
    ctx.translate(1435, 650); ctx.scale(cSc2, cSc2); ctx.rotate(0.02);
    if (vIdx === 3 && IMG.sp_alpha_game) {
      roundRectPath(-390, -220, 780, 440, 20);
      ctx.save(); ctx.clip();
      for (let ry = -220; ry < 220; ry += 24) {
        for (let rx = -390; rx < 390; rx += 24) {
          ctx.fillStyle = (((rx + 390) / 24 + (ry + 220) / 24) % 2 === 0) ? "#273566" : "#1B2447";
          ctx.fillRect(rx, ry, 24, 24);
        }
      }
      ctx.drawImage(IMG.sp_alpha_game, -390, -220, 780, 440);
      ctx.restore();
      roundRectPath(-390, -220, 780, 440, 20);
      ctx.lineWidth = 6; ctx.strokeStyle = INK; ctx.stroke();
      drawPill("TRUE-ALPHA 16:9 OBS CUTOUT", -360, -258, CYAN, INK, INK, 22, 20, 9);
    } else {
      drawFramedImage(cur.b, -390, -220, 780, 440, 20, INK, BLUSH, "rgba(23,35,82,0.34)", true);
      drawPill("4 THEMES · 6 SCENES · 36 OBS PNGS", -360, -258, WHITE, INK, INK, 20, 18, 9);
    }
    ctx.restore();

    ctx.font = `900 32px ${FONT_JP}`; ctx.fillStyle = NAVY; ctx.textAlign = "left";
    ctx.fillText(`テーマ切替: ${cur.jp}  (OBS Browser Source + 1080p透過PNG)`, 92, 1005);

    drawPipelineTrack(4, false);
  }

  // =========================================================
  // ACT 5 (Bars 14-18): STEP 05 — AUTO-GENERATED STREAM HUD + LIVE2D READY FOR OBS!
  // =========================================================
  function renderAct5LiveStream(f, lf, aud) {
    const isGame = f >= S5_GAME;
    const bg = ctx.createLinearGradient(0, 0, W, H);
    bg.addColorStop(0, "#0A1230"); bg.addColorStop(1, "#162A6E");
    ctx.fillStyle = bg; ctx.fillRect(0, 0, W, H);
    drawHalftoneDots(0, 0, W, H, 26, 2.8, "rgba(60,230,255,0.14)", f, aud.kick);

    const seq = isGame ? SEQ.live_sim_game : SEQ.live_sim_chat;
    const localF = isGame ? (f - S5_GAME) : lf;
    // TRUE 1.0x real-time 30fps playback inside 60fps master! (ZERO sped-up / choppy playback!)
    const idx = clamp(Math.floor(localF / 2), 0, Math.max(0, seq.length - 1));
    const im = seq[idx];

    // Huge Crisp Broadcast Monitor Showing REAL Auto-Generated Stream HUD + Live2D in Action!
    const mSc = springPop(localF, 0);
    ctx.save();
    ctx.translate(960, 540);
    ctx.scale(0.96 + 0.04 * mSc, 0.96 + 0.04 * mSc);
    drawFramedImage(im, -790, -444, 1580, 888, 22, CYAN, WHITE, "rgba(0,0,0,0.65)", true);
    ctx.restore();

    // Explicit Top-Left Vibe Check Badge + Clean Bottom Explainer Bar!
    drawPill(
      isGame ? "STREAM VIBE CHECK  //  16:9 GAMING HUD" : "STREAM VIBE CHECK  //  JUST CHATTING HUD",
      116, 36, BLUSH, WHITE, WHITE, 22, 22, 9
    );

    // Bottom Sleek High-Contrast Vibe Check Strip (cleanly below 888px monitor at y=998..1056)
    roundRectPath(170, 998, 1580, 58, 29);
    ctx.fillStyle = "rgba(13, 23, 62, 0.94)"; ctx.fill();
    ctx.lineWidth = 3; ctx.strokeStyle = CYAN; ctx.stroke();
    ctx.font = `900 23px ${FONT_EN}`; ctx.fillStyle = CYAN; ctx.textAlign = "left"; ctx.textBaseline = "middle";
    ctx.fillText("LIVE STREAM VIBE CHECK:", 210, 1028);
    ctx.font = `800 23px ${FONT_JP}`; ctx.fillStyle = WHITE;
    ctx.fillText("生成したLive2Dモデル × 配信HUDを組み合わせた実際の配信イメージ", 556, 1028);

    // Real Halftone Whale Stinger Transition right at Bar 16 (S5_GAME) between Chatting & Gaming!
    const stDt = f - S5_GAME;
    if (stDt >= -16 && stDt <= 18) {
      const u = (stDt + 16) / 34;
      drawDiagonalHalftoneWipe(f, S5_GAME, BLUE, CYAN);
      if (u > 0.24 && u < 0.76) {
        const lu = (u - 0.24) / 0.52;
        const sc = lu < 0.4 ? (lu / 0.4) * 1.15 : (lu > 0.75 ? (1 - lu) / 0.25 : 1.0);
        ctx.save(); ctx.translate(960, 520); ctx.scale(sc, sc);
        drawWhale(0, -70, 2.2, -0.05);
        drawPopText("VIBE CHECK!", 0, 95, 90, [WHITE, CYAN, BLUSH, WHITE], { align: "center", rim: INK, ink: INK, shadow: "#050A1F" });
        ctx.restore();
      }
    }

    drawPipelineTrack(5, true);
  }

  // =========================================================
  // ACT 6 (Bars 18-20): GRAND FINALE — LIVE2DMAKER END-TO-END LOCKUP
  // =========================================================
  function renderAct6Finale(f, lf, aud) {
    const bg = ctx.createLinearGradient(0, 0, 0, H);
    bg.addColorStop(0, IVORY); bg.addColorStop(1, SKY);
    ctx.fillStyle = bg; ctx.fillRect(0, 0, W, H);
    drawHalftoneDots(0, 0, 1220, H, 22, 2.8, "rgba(54,114,255,0.16)", f, aud.kick);

    // Right Cobalt Sunburst Hero Bay
    ctx.save();
    ctx.beginPath(); ctx.moveTo(1220, 0); ctx.lineTo(W, 0); ctx.lineTo(W, H); ctx.lineTo(1110, H); ctx.closePath();
    const rbg = ctx.createLinearGradient(1140, 0, W, H);
    rbg.addColorStop(0, BLUE); rbg.addColorStop(1, DEEP);
    ctx.fillStyle = rbg; ctx.fill(); ctx.clip();
    drawSunburst(1530, 540, 1150, 22, "rgba(255,255,255,0.13)", f, 0.009);
    drawHalftoneDots(1090, 0, 830, H, 22, 3.2, "rgba(23,35,82,0.22)", f, aud.kick);
    ctx.restore();

    ctx.beginPath(); ctx.moveTo(1212, 0); ctx.lineTo(1228, 0); ctx.lineTo(1118, H); ctx.lineTo(1102, H); ctx.closePath();
    ctx.fillStyle = CYAN; ctx.fill(); ctx.lineWidth = 4; ctx.strokeStyle = INK; ctx.stroke();
    drawScallopedLaceTop(false);

    // Big Multi-Color LIVE2DMAKER Hero Lockup
    const tSc = springPop(lf, 0);
    ctx.save(); ctx.translate(86, 200); ctx.scale(tSc, tSc);
    drawPopText("LIVE2DMAKER", 0, 0, 118, [BLUE, WHITE, CYAN, BLUE, BLUSH, WHITE, BLUE, CYAN, WHITE, BLUE, CYAN], { rot: -0.02 });
    ctx.restore();

    const sSc = springPop(lf, 8);
    ctx.save(); ctx.translate(90, 305); ctx.scale(sSc, sSc);
    ctx.font = `900 44px ${FONT_EN}`; ctx.fillStyle = INK; ctx.textAlign = "left";
    ctx.fillText("1 IMAGE  ->  READY-TO-STREAM VTUBER", 0, 0);
    ctx.fillStyle = BLUSH; ctx.fillRect(0, 22, 780, 8);
    ctx.restore();

    ctx.font = `800 28px ${FONT_JP}`; ctx.fillStyle = NAVY;
    ctx.fillText("4K Live2Dリグ · ブラウザペイント · 紹介動画 · 4テーマ配信HUD一式を自動生成", 90, 385);

    // Real 5-Stage Visual Filmstrip Across Bottom Left!
    const strip = [
      { im: IMG.raw_input,         lbl: "01 IMAGE" },
      { im: SEQ.live2d_rig[48],    lbl: "02 LIVE2D" },
      { im: IMG.editor_paint,      lbl: "03 EDITOR" },
      { im: SEQ.pv_16x9[35],       lbl: "04 SHOWCASE" },
      { im: SEQ.live_sim_game[45], lbl: "05 STREAM HUD" },
    ];
    for (let i = 0; i < strip.length; i++) {
      const sc = springPop(lf, 12 + i * 6);
      const sx = 90 + i * 204, sy = 465;
      ctx.save(); ctx.translate(sx + 92, sy + 115); ctx.scale(sc, sc); ctx.translate(-92, -115);
      drawFramedImage(strip[i].im, 0, 0, 184, 210, 16, INK, i === 4 ? BLUSH : CYAN, "rgba(23,35,82,0.28)", true);
      roundRectPath(12, 168, 160, 32, 16);
      ctx.fillStyle = INK; ctx.fill();
      ctx.font = `900 17px ${FONT_EN}`; ctx.fillStyle = CYAN; ctx.textAlign = "center"; ctx.textBaseline = "middle";
      ctx.fillText(strip[i].lbl, 92, 185);
      ctx.restore();
    }

    drawPill("ZERO EXTERNAL API KEYS", 90, 748, INK, CYAN, INK, 24, 24, 12);
    drawPill("4K STUDIO .HTML + .PSD + .EXE", 460, 748, BLUE, WHITE, INK, 24, 24, 12);
    drawPill("AUTO-GENERATED LIVE2D + STREAM HUD  ·  READY FOR OBS", 90, 835, WHITE, INK, INK, 24, 24, 12);

    // Right: LIVE ANIMATED 30FPS CLOSE-UP PORTRAIT WINK DeepSeekMaid Hero!
    const fRig = (SEQ.finale_wink && SEQ.finale_wink.length) ? SEQ.finale_wink : SEQ.live2d_rig;
    const fIdx = clamp(Math.floor(lf / 2), 0, Math.max(0, fRig.length - 1));
    const hIm = fRig[fIdx] || IMG.hero_happy || IMG.hero_full;
    if (hIm) {
      const bSc = springPop(lf, 3) * (1 + aud.kick * 0.022);
      ctx.save(); ctx.translate(1575, 565); ctx.scale(bSc, bSc);
      const dh = 1050, dw = dh * (hIm.width / hIm.height);
      ctx.drawImage(hIm, -dw / 2, -dh / 2 + 12, dw, dh);
      ctx.restore();
    }

    // Playful Anime Wink Sparkle Burst right beside her winking eye (lf ~46..78)!
    if (lf >= 46 && lf <= 78) {
      const wu = (lf - 46) / 32;
      const ws = wu < 0.25 ? (wu / 0.25) : (1 - (wu - 0.25) / 0.75);
      ctx.save();
      ctx.globalAlpha = clamp(ws, 0, 1);
      drawStar(1455 - wu * 28, 430 - wu * 22, 34 * (0.65 + 0.55 * ws), CYAN, WHITE, wu * 1.6);
      drawStar(1505 - wu * 14, 380 - wu * 28, 22 * (0.65 + 0.55 * ws), BLUSH, WHITE, -wu * 2.0);
      ctx.restore();
    }

    drawStar(1140, 150, 30, CYAN, INK, Math.floor(f / 5) * 0.14);
    drawStar(1830, 160, 34, BLUSH, WHITE, -Math.floor(f / 5) * 0.14);
  }

  // =========================================================
  // MASTER DETERMINISTIC FRAME ROUTER (0 .. TOTAL_FRAMES - 1)
  // =========================================================
  window.__renderFrame = (f) => {
    const aud = getAudio(f);
    if (f < S1)      renderAct0Hook(f, f - S0, aud);
    else if (f < S2) renderAct1Live2D(f, f - S1, aud);
    else if (f < S3) renderAct2Editor(f, f - S2, aud);
    else if (f < S4) renderAct3Video(f, f - S3, aud);
    else if (f < S5) renderAct4StreamPack(f, f - S4, aud);
    else if (f < S6) renderAct5LiveStream(f, f - S5, aud);
    else             renderAct6Finale(f, f - S6, aud);

    // Beat-Locked Diagonal Halftone Wipes on Every Major Scene Cut!
    drawDiagonalHalftoneWipe(f, S1, BLUE, CYAN);
    drawDiagonalHalftoneWipe(f, S2, CYAN, BLUSH);
    drawDiagonalHalftoneWipe(f, S3, BLUE, CYAN);
    drawDiagonalHalftoneWipe(f, S4, BLUSH, CYAN);
    drawDiagonalHalftoneWipe(f, S5, BLUE, CYAN);
    drawDiagonalHalftoneWipe(f, S6, CYAN, BLUSH);
  };
})();
</script>
</body>
</html>
"""

bad_emojis = EMOJI_RE.findall(COMPOSER_HTML)
assert not bad_emojis, f"Disallowed Unicode emojis found: {bad_emojis}"


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--clips", type=Path, default=Path(r"C:\Users\user\.gemini\antigravity\brain\02d1950f-db7c-41fe-8ae3-0c5a72aeea19\scratch\repo_workflow_clips"))
    ap.add_argument("--bgm", type=Path, default=Path(r"C:\Users\user\.gemini\antigravity\brain\02d1950f-db7c-41fe-8ae3-0c5a72aeea19\scratch\deepseek_reels\flow_music_synced.wav"))
    ap.add_argument("--audio-map", type=Path, default=Path(r"C:\Users\user\.gemini\antigravity\brain\02d1950f-db7c-41fe-8ae3-0c5a72aeea19\scratch\deepseek_reels\audio_reactive.json"))
    ap.add_argument("--out", type=Path, default=Path(r"projects/deepseek_whale_maid/export/Live2dMaker_Workflow_Showcase_1080p60.mp4"))
    ap.add_argument("--storyboard", type=Path, default=Path(r"C:\Users\user\.gemini\antigravity\brain\02d1950f-db7c-41fe-8ae3-0c5a72aeea19\live2dmaker_workflow_storyboard.png"))
    args = ap.parse_args()

    audio_map = json.loads(args.audio_map.read_text(encoding="utf-8"))
    manifest = json.loads((args.clips / "manifest.json").read_text(encoding="utf-8"))
    asm_meta_p = args.clips / "assembly_parts" / "assembly_meta.json"
    asm_meta = json.loads(asm_meta_p.read_text(encoding="utf-8")) if asm_meta_p.exists() else {}
    total_frames = int(audio_map.get("total_frames", 1986))
    bpm = float(audio_map.get("bpm", 145.007))
    bar_f = (FPS * 240.0) / bpm

    html_out = (
        COMPOSER_HTML
        .replace("/*__CFG_JSON__*/ {}", json.dumps({"manifest": manifest, "assembly_meta": asm_meta}, ensure_ascii=False), 1)
        .replace("/*__AUDIO_JSON__*/ {}", json.dumps(audio_map), 1)
    )
    (args.clips / "workflow_composer.html").write_text(html_out, encoding="utf-8")

    handler = functools.partial(_QuietHandler, directory=str(args.clips))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    args.out.parent.mkdir(parents=True, exist_ok=True)
    log_path = args.out.with_suffix(".ffmpeg.log")
    # Crisp 1080p60 H.264 < 48 MiB (universal yuv420p tv + faststart + 48kHz AAC)
    ffmpeg_cmd = [
        "ffmpeg", "-y", "-loglevel", "warning",
        "-f", "image2pipe", "-vcodec", "mjpeg", "-framerate", str(FPS), "-i", "-",
        "-i", str(args.bgm),
        "-vf", "format=yuv420p",
        "-c:v", "libx264", "-preset", "medium", "-crf", "19",
        "-maxrate", "10M", "-bufsize", "20M",
        "-pix_fmt", "yuv420p", "-color_range", "tv", "-movflags", "+faststart",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-shortest",
        str(args.out),
    ]
    ff_log = open(log_path, "wb")
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stderr=ff_log)
    assert proc.stdin is not None

    # 16 dynamic bar-locked QA frames covering every act, magnetic assembly, real Live2D mesh, HUD parts, Vibe Check & Portrait Wink Finale!
    qa_frames = {
        int(round(b * bar_f)) for b in [
            0.9, 2.35, 3.05, 3.60,
            4.55, 5.5, 6.5, 7.5,
            8.8, 10.1, 11.6, 12.7,
            13.6, 15.0, 16.8, 18.75,
        ]
    }
    qa_imgs: list[tuple[int, bytes]] = []
    t0 = time.time()

    try:
        with sync_playwright() as pw:
            br = pw.chromium.launch(headless=True)
            pg = br.new_page(viewport={"width": WIDTH, "height": HEIGHT})
            pg.goto(f"http://127.0.0.1:{port}/workflow_composer.html", wait_until="networkidle")
            loaded = pg.evaluate("() => window.__preloadAll()")
            print(f"[render] Preloaded {loaded['loaded']} real pipeline assets in {time.time() - t0:.1f}s (BPM={bpm:.3f}, {total_frames}f)", flush=True)

            for f in range(total_frames):
                pg.evaluate("(idx) => window.__renderFrame(idx)", f)
                jpg = pg.screenshot(type="jpeg", quality=92)
                proc.stdin.write(jpg)
                if f in qa_frames:
                    qa_imgs.append((f, jpg))
                if (f + 1) % 300 == 0 or f == total_frames - 1:
                    print(f"[render] {f + 1}/{total_frames} frames ({(f + 1) / total_frames * 100:.0f}%, {time.time() - t0:.1f}s)", flush=True)
            br.close()
    finally:
        try:
            proc.stdin.close()
        except Exception:
            pass
        ret = proc.wait()
        ff_log.close()
        srv.shutdown()
        err_txt = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
        log_path.unlink(missing_ok=True)
        if ret != 0:
            raise RuntimeError(f"FFmpeg failed (code {ret}):\n{err_txt[-2000:]}")

    size_mb = args.out.stat().st_size / (1024 * 1024)
    print(f"RENDER COMPLETE -> {args.out} ({size_mb:.2f} MiB in {time.time() - t0:.1f}s)", flush=True)

    # 4x4 (16-frame) Visual QA Storyboard Grid
    if args.storyboard and qa_imgs:
        tw, th = 480, 270
        grid = Image.new("RGB", (4 * tw, 4 * th), (16, 25, 64))
        for idx, (_, raw) in enumerate(sorted(qa_imgs)[:16]):
            im = Image.open(io.BytesIO(raw)).resize((tw, th), Image.Resampling.LANCZOS)
            grid.paste(im, ((idx % 4) * tw, (idx // 4) * th))
        args.storyboard.parent.mkdir(parents=True, exist_ok=True)
        grid.save(args.storyboard, quality=92)
        print(f"SAVED 4x4 STORYBOARD QA -> {args.storyboard}", flush=True)


if __name__ == "__main__":
    main()
