/* ============================================================================
 * Live2dMaker — Live2D Cubism v3 Multi-Vertex Pendulum Solver & Settings UI
 *
 * Implements the Live2dMaker multi-node Cubism v3 pendulum architecture:
 *   - 2-stage physics-smoothed head driver (角度 X* / Y* / Z*)
 *   - 2..8 chained rigid-rod vertices per pendulum with Cubism parameters:
 *       Mobility (Shaking Influence), Delay (Reaction Time),
 *       Acceleration, Radius (Length), Input Weights (X / Angle / Reflect),
 *       Normalization (±18 pos, ±55 deg angle), and optional buffer v1 skip.
 *   - Live swinging <canvas> pendulum visualizer + interactive controls inside
 *     the Studio "Jelly & Hair" tab.
 * ============================================================================ */

(function (global) {
  "use strict";

  function clampVal(v, lo, hi) {
    return Math.max(lo, Math.min(hi, v));
  }

  function cloneJson(obj) {
    return JSON.parse(JSON.stringify(obj));
  }

  // Live2dMaker Cubism v3 multi-node pendulum default chains
  const STANDARD_PENDULUM_DEFAULTS = {
    side_hair_l: {
      name: "Side Hair L (侧发左)",
      role: "side_hair_l",
      axis: "x",
      skip_v1_buffer: true,
      output_indices: [2, 3, 4, 5],
      output_scale: 1.0,
      norm_pos: 15.0,
      norm_angle: 55.0,
      inputs: [
        { id: "ParamAngleX", weight: 44.0, type: "X", reflect: false },
        { id: "ParamAngleY", weight: 0.0, type: "Angle", reflect: false },
        { id: "ParamAngleZ", weight: 34.0, type: "Angle", reflect: false },
      ],
      vertices: [
        { mobility: 1.00, delay: 0.70, acceleration: 1.00, radius: 9.0 },
        { mobility: 0.92, delay: 0.68, acceleration: 1.02, radius: 10.0 },
        { mobility: 0.90, delay: 0.68, acceleration: 1.02, radius: 8.0 },
        { mobility: 0.89, delay: 0.70, acceleration: 1.02, radius: 8.0 },
        { mobility: 0.87, delay: 0.70, acceleration: 1.02, radius: 8.0 },
        { mobility: 0.85, delay: 0.72, acceleration: 1.02, radius: 8.0 },
      ],
    },
    side_hair_r: {
      name: "Side Hair R (侧发右)",
      role: "side_hair_r",
      axis: "x",
      skip_v1_buffer: true,
      output_indices: [2, 3, 4, 5],
      output_scale: 1.0,
      norm_pos: 15.0,
      norm_angle: 55.0,
      inputs: [
        { id: "ParamAngleX", weight: 44.0, type: "X", reflect: true },
        { id: "ParamAngleY", weight: 0.0, type: "Angle", reflect: true },
        { id: "ParamAngleZ", weight: 34.0, type: "Angle", reflect: true },
      ],
      vertices: [
        { mobility: 1.00, delay: 0.70, acceleration: 1.00, radius: 9.0 },
        { mobility: 0.92, delay: 0.68, acceleration: 1.02, radius: 10.0 },
        { mobility: 0.90, delay: 0.68, acceleration: 1.02, radius: 8.0 },
        { mobility: 0.89, delay: 0.70, acceleration: 1.02, radius: 8.0 },
        { mobility: 0.87, delay: 0.70, acceleration: 1.02, radius: 8.0 },
        { mobility: 0.85, delay: 0.72, acceleration: 1.02, radius: 8.0 },
      ],
    },
    bangs_x: {
      name: "Front Bangs X (前发x)",
      role: "bangs_x",
      axis: "x",
      skip_v1_buffer: true,
      output_indices: [2, 3, 4],
      output_scale: 1.05,
      norm_pos: 14.0,
      norm_angle: 55.0,
      inputs: [
        { id: "ParamAngleX", weight: 48.0, type: "X", reflect: false },
        { id: "ParamAngleY", weight: 0.0, type: "Angle", reflect: false },
        { id: "ParamAngleZ", weight: 30.0, type: "Angle", reflect: false },
      ],
      vertices: [
        { mobility: 1.00, delay: 0.58, acceleration: 1.25, radius: 7.5 },
        { mobility: 0.89, delay: 0.58, acceleration: 1.24, radius: 7.5 },
        { mobility: 0.86, delay: 0.60, acceleration: 1.22, radius: 7.0 },
        { mobility: 0.84, delay: 0.62, acceleration: 1.20, radius: 6.5 },
        { mobility: 0.82, delay: 0.64, acceleration: 1.18, radius: 6.0 },
      ],
    },
    bangs_y: {
      name: "Front Bangs Y (前发y)",
      role: "bangs",
      axis: "y",
      skip_v1_buffer: true,
      output_indices: [2, 3, 4],
      output_scale: 1.15,
      norm_pos: 14.0,
      norm_angle: 55.0,
      inputs: [
        { id: "ParamAngleX", weight: 0.0, type: "Angle", reflect: false },
        { id: "ParamAngleY", weight: 38.0, type: "X", reflect: false },
        { id: "ParamAngleZ", weight: 0.0, type: "Angle", reflect: false },
      ],
      vertices: [
        { mobility: 1.00, delay: 0.62, acceleration: 1.18, radius: 8.5 },
        { mobility: 0.90, delay: 0.62, acceleration: 1.16, radius: 9.0 },
        { mobility: 0.87, delay: 0.64, acceleration: 1.15, radius: 7.5 },
        { mobility: 0.86, delay: 0.66, acceleration: 1.14, radius: 7.5 },
        { mobility: 0.84, delay: 0.68, acceleration: 1.12, radius: 7.0 },
        { mobility: 0.82, delay: 0.70, acceleration: 1.10, radius: 7.0 },
      ],
    },
    back_hair_l: {
      name: "Back Hair L (后发左)",
      role: "back_hair_l",
      axis: "x",
      skip_v1_buffer: true,
      output_indices: [2, 3, 4, 5],
      output_scale: 1.20,
      norm_pos: 15.0,
      norm_angle: 55.0,
      inputs: [
        { id: "ParamAngleX", weight: 42.0, type: "X", reflect: false },
        { id: "ParamAngleY", weight: 0.0, type: "Angle", reflect: false },
        { id: "ParamAngleZ", weight: 34.0, type: "Angle", reflect: false },
      ],
      vertices: [
        { mobility: 1.00, delay: 0.72, acceleration: 1.00, radius: 9.0 },
        { mobility: 0.92, delay: 0.72, acceleration: 1.00, radius: 10.0 },
        { mobility: 0.90, delay: 0.74, acceleration: 1.00, radius: 9.0 },
        { mobility: 0.88, delay: 0.75, acceleration: 1.00, radius: 9.0 },
        { mobility: 0.86, delay: 0.75, acceleration: 1.00, radius: 8.0 },
        { mobility: 0.84, delay: 0.76, acceleration: 1.00, radius: 8.0 },
      ],
    },
    back_hair_r: {
      name: "Back Hair R (后发右)",
      role: "back_hair_r",
      axis: "x",
      skip_v1_buffer: true,
      output_indices: [2, 3, 4, 5],
      output_scale: 1.20,
      norm_pos: 15.0,
      norm_angle: 55.0,
      inputs: [
        { id: "ParamAngleX", weight: 42.0, type: "X", reflect: true },
        { id: "ParamAngleY", weight: 0.0, type: "Angle", reflect: true },
        { id: "ParamAngleZ", weight: 34.0, type: "Angle", reflect: true },
      ],
      vertices: [
        { mobility: 1.00, delay: 0.72, acceleration: 1.00, radius: 9.0 },
        { mobility: 0.92, delay: 0.72, acceleration: 1.00, radius: 10.0 },
        { mobility: 0.90, delay: 0.74, acceleration: 1.00, radius: 9.0 },
        { mobility: 0.88, delay: 0.75, acceleration: 1.00, radius: 9.0 },
        { mobility: 0.86, delay: 0.75, acceleration: 1.00, radius: 8.0 },
        { mobility: 0.84, delay: 0.76, acceleration: 1.00, radius: 8.0 },
      ],
    },
    back_hair_x: {
      name: "Back Hair X (后发x)",
      role: "back_hair",
      axis: "x",
      skip_v1_buffer: true,
      output_indices: [2, 3, 5],
      output_scale: 1.25,
      norm_pos: 15.0,
      norm_angle: 55.0,
      inputs: [
        { id: "ParamAngleX", weight: 42.0, type: "X", reflect: false },
        { id: "ParamAngleY", weight: 0.0, type: "Angle", reflect: false },
        { id: "ParamAngleZ", weight: 32.0, type: "Angle", reflect: false },
      ],
      vertices: [
        { mobility: 1.00, delay: 0.70, acceleration: 1.00, radius: 9.0 },
        { mobility: 0.92, delay: 0.70, acceleration: 1.00, radius: 10.0 },
        { mobility: 0.90, delay: 0.70, acceleration: 1.00, radius: 8.0 },
        { mobility: 0.89, delay: 0.70, acceleration: 1.00, radius: 8.0 },
        { mobility: 0.87, delay: 0.70, acceleration: 1.00, radius: 8.0 },
        { mobility: 0.85, delay: 0.70, acceleration: 1.00, radius: 8.0 },
      ],
    },
    global_x: {
      name: "Global Hair X (整体x)",
      role: "global",
      axis: "x",
      skip_v1_buffer: false,
      output_indices: [1],
      output_scale: 1.0,
      norm_pos: 12.0,
      norm_angle: 55.0,
      inputs: [
        { id: "ParamAngleX", weight: 58.0, type: "X", reflect: false },
        { id: "ParamAngleY", weight: 0.0, type: "Angle", reflect: false },
        { id: "ParamAngleZ", weight: 45.0, type: "Angle", reflect: false },
      ],
      vertices: [
        { mobility: 1.00, delay: 0.68, acceleration: 1.15, radius: 9.0 },
        { mobility: 0.89, delay: 0.74, acceleration: 1.10, radius: 10.0 },
        { mobility: 0.86, delay: 0.80, acceleration: 0.96, radius: 6.0 },
      ],
    },
    global_y: {
      name: "Global Hair Y (整体y)",
      role: "global",
      axis: "y",
      skip_v1_buffer: false,
      output_indices: [1, 2],
      output_scale: 1.0,
      norm_pos: 18.0,
      norm_angle: 55.0,
      inputs: [
        { id: "ParamAngleY", weight: 50.0, type: "X", reflect: false },
      ],
      vertices: [
        { mobility: 1.00, delay: 0.70, acceleration: 1.00, radius: 9.0 },
        { mobility: 0.93, delay: 0.90, acceleration: 0.80, radius: 9.0 },
        { mobility: 0.90, delay: 0.95, acceleration: 0.60, radius: 5.0 },
      ],
    },
  };

  // Cubism-inspired presets users can switch with 1 click
  const PENDULUM_PRESETS = {
    standard_vtuber: {
      label: "Standard VTuber",
      desc: "6-node silky VTuber hair with v1 buffer & slow global inertia",
      apply(chains) {
        const fresh = cloneJson(STANDARD_PENDULUM_DEFAULTS);
        for (const k of Object.keys(fresh)) chains[k] = fresh[k];
      },
    },
    silky_light: {
      label: "Silky Light",
      desc: "Fast, airy reaction with delicate flutter",
      apply(chains) {
        const fresh = cloneJson(STANDARD_PENDULUM_DEFAULTS);
        for (const [k, ch] of Object.entries(fresh)) {
          ch.output_scale = k.startsWith("global") ? 1.0 : 1.15;
          for (let i = 1; i < ch.vertices.length; i++) {
            ch.vertices[i].mobility = clampVal(ch.vertices[i].mobility + 0.03, 0.5, 0.98);
            ch.vertices[i].delay = k.startsWith("global") ? 0.82 : 0.56;
            ch.vertices[i].acceleration = k.startsWith("global") ? 0.95 : 1.28;
            ch.vertices[i].radius = Math.max(4.5, ch.vertices[i].radius * 0.82);
          }
          chains[k] = ch;
        }
      },
    },
    heavy_long: {
      label: "Heavy Long",
      desc: "Deep sweeping arcs for waist-length straight hair (great for Aris / Maid)",
      apply(chains) {
        const fresh = cloneJson(STANDARD_PENDULUM_DEFAULTS);
        for (const [k, ch] of Object.entries(fresh)) {
          ch.output_scale = k === "back_hair_x" ? 1.45 : (k.startsWith("side_") ? 1.18 : ch.output_scale);
          for (let i = 1; i < ch.vertices.length; i++) {
            ch.vertices[i].mobility = clampVal(ch.vertices[i].mobility - 0.02, 0.5, 0.96);
            ch.vertices[i].delay = k.startsWith("global") ? 0.95 : 0.84;
            ch.vertices[i].acceleration = k.startsWith("global") ? 0.65 : 0.86;
            ch.vertices[i].radius = ch.vertices[i].radius * 1.25;
          }
          chains[k] = ch;
        }
      },
    },
    bouncy_anime: {
      label: "Bouncy Anime",
      desc: "Energetic overshoot and playful bounce",
      apply(chains) {
        const fresh = cloneJson(STANDARD_PENDULUM_DEFAULTS);
        for (const [k, ch] of Object.entries(fresh)) {
          ch.output_scale = k.startsWith("global") ? 1.15 : 1.38;
          for (let i = 1; i < ch.vertices.length; i++) {
            ch.vertices[i].mobility = clampVal(ch.vertices[i].mobility + 0.05, 0.6, 0.99);
            ch.vertices[i].delay = k.startsWith("global") ? 0.78 : 0.62;
            ch.vertices[i].acceleration = k.startsWith("global") ? 1.05 : 1.42;
          }
          chains[k] = ch;
        }
      },
    },
  };

  function ensurePendulumConfig(rig) {
    if (!rig.tuning) rig.tuning = {};
    if (!rig.tuning.hair_pendulums || Object.keys(rig.tuning.hair_pendulums).length === 0) {
      rig.tuning.hair_pendulums = cloneJson(STANDARD_PENDULUM_DEFAULTS);
    } else {
      // Fill any missing canonical chain keys cleanly
      for (const [k, def] of Object.entries(STANDARD_PENDULUM_DEFAULTS)) {
        if (!rig.tuning.hair_pendulums[k]) {
          rig.tuning.hair_pendulums[k] = cloneJson(def);
        }
      }
    }
    return rig.tuning.hair_pendulums;
  }

  class CubismPendulumSolver {
    constructor(rig) {
      this.rig = rig;
      this.chainsConfig = ensurePendulumConfig(rig);
      this.runtime = new Map();
      // 2-stage smoothed head drivers (角度 X* / Y* / Z*)
      this.smoothHead = { x: 0, vx: 0, y: 0, vy: 0, z: 0, vz: 0 };
      this._syncAllRuntime();
    }

    _syncChainRuntime(key, spec) {
      const n = Math.max(2, spec.vertices.length);
      const existing = this.runtime.get(key);
      if (existing && existing.particles.length === n) {
        return existing;
      }
      const particles = [];
      let yAcc = 0;
      for (let i = 0; i < n; i++) {
        const rad = Number(spec.vertices[i].radius) || 8.0;
        if (i > 0) yAcc += rad;
        particles.push({
          x: 0,
          y: yAcc,
          lastX: 0,
          lastY: yAcc,
          vx: 0,
          vy: 0,
          angle: 0, // relative deflection radians from vertical / parent link
        });
      }
      const st = { particles, outputs: [], totalPos: 0, totalAngleRad: 0 };
      this.runtime.set(key, st);
      return st;
    }

    _syncAllRuntime() {
      for (const [key, spec] of Object.entries(this.chainsConfig)) {
        this._syncChainRuntime(key, spec);
      }
    }

    reset() {
      this.runtime.clear();
      this._syncAllRuntime();
    }

    _getParamNorm(P, id) {
      const v = Number(P[id] || 0);
      if (id === "ParamAngleX") return clampVal(this.smoothHead.x / 30.0, -1.5, 1.5);
      if (id === "ParamAngleY") return clampVal(this.smoothHead.y / 30.0, -1.5, 1.5);
      if (id === "ParamAngleZ") return clampVal(this.smoothHead.z / 30.0, -1.5, 1.5);
      if (id.startsWith("ParamBodyAngle")) return clampVal(v / 10.0, -1.5, 1.5);
      return clampVal(v, -1.5, 1.5);
    }

    step(dt, timeSec, P) {
      const tHair = this.rig.tuning.hair_physics || { enabled: true, wind_strength: 0.35 };
      const tHead = this.rig.tuning.head_25d || {};
      const smK = Number(tHead.smooth_stiffness || 78.0);
      const smD = Number(tHead.smooth_damping || 13.5);

      // Fixed 60Hz substeps for Cubism-identical numerical stability
      const substeps = dt > 0.022 ? 2 : 1;
      const h = clampVal(dt / substeps, 0.004, 0.022);

      const windVal = tHair.enabled
        ? Number(tHair.wind_strength || 0) *
          (Math.sin(timeSec * 1.65) * 0.62 + Math.sin(timeSec * 3.05 + 1.1) * 0.38)
        : 0;

      for (let stepIdx = 0; stepIdx < substeps; stepIdx++) {
        // 1. Update 2-stage smoothed head drivers (角度 X* / Y* / Z*)
        const rawX = Number(P.ParamAngleX || 0);
        const rawY = Number(P.ParamAngleY || 0);
        const rawZ = Number(P.ParamAngleZ || 0);
        for (const [k, vk, raw] of [["x", "vx", rawX], ["y", "vy", rawY], ["z", "vz", rawZ]]) {
          const acc = (raw - this.smoothHead[k]) * smK - this.smoothHead[vk] * smD;
          this.smoothHead[vk] += acc * h;
          this.smoothHead[k] += this.smoothHead[vk] * h;
        }

        // 2. Step every Cubism multi-vertex pendulum chain
        for (const [key, spec] of Object.entries(this.chainsConfig)) {
          const st = this._syncChainRuntime(key, spec);
          const pts = st.particles;
          const verts = spec.vertices;
          const normPos = Math.max(1.0, Number(spec.norm_pos || 18.0));
          const normAngleDeg = Math.max(5.0, Number(spec.norm_angle || 55.0));

          if (!tHair.enabled) {
            let yAcc = 0;
            for (let i = 0; i < pts.length; i++) {
              const r = Number(verts[i].radius) || 8.0;
              if (i > 0) yAcc += r;
              pts[i].x = 0;
              pts[i].y = yAcc;
              pts[i].vx = 0;
              pts[i].vy = 0;
              pts[i].angle = 0;
            }
            st.outputs = (spec.output_indices || []).map(() => 0);
            continue;
          }

          // Compute Cubism Input Translation (Type === "X") & Angle (Type === "Angle")
          let totalPos = 0.0;
          let totalAngleDeg = 0.0;
          for (const inp of spec.inputs || []) {
            const w = Number(inp.weight || 0) * 0.01;
            if (Math.abs(w) < 1e-5) continue;
            let val = this._getParamNorm(P, inp.id);
            if (inp.reflect) val = -val;
            if (inp.type === "X") {
              totalPos += val * normPos * w;
            } else {
              totalAngleDeg += val * normAngleDeg * w;
            }
          }

          // Effective gravity rotated by input angle + gentle wind lateral force
          const angRad = (totalAngleDeg * Math.PI) / 180.0;
          st.totalPos = totalPos;
          st.totalAngleRad = angRad;

          // Root anchor v[0] moves with input X translation
          pts[0].lastX = pts[0].x;
          pts[0].lastY = pts[0].y;
          pts[0].x = totalPos;
          pts[0].y = 0;

          // Gravity vector in Cubism particle space (downward is +Y in chain coordinates)
          const gx = Math.sin(angRad) + windVal * (spec.axis === "y" ? 0.12 : 0.42);
          const gy = Math.cos(angRad);
          const gLen = Math.hypot(gx, gy) || 1.0;
          const dirX = gx / gLen;
          const dirY = gy / gLen;

          // Integrate hanging pendulum vertices v[1..N-1] (Live2D Cubism Physics algorithm)
          for (let i = 1; i < pts.length; i++) {
            const p = pts[i];
            const prev = pts[i - 1];
            const cfg = verts[i];
            const radius = Math.max(1.5, Number(cfg.radius) || 8.0);
            const mobility = clampVal(Number(cfg.mobility ?? 0.9), 0.05, 0.995);
            const delay = clampVal(Number(cfg.delay ?? 0.7), 0.15, 1.0);
            const accel = clampVal(Number(cfg.acceleration ?? 1.0), 0.15, 2.5);

            p.lastX = p.x;
            p.lastY = p.y;

            // Cubism delay scales effective response speed; acceleration scales restoring gravity pull
            const delayTime = Math.max(0.012, h / delay);
            const forceMag = 145.0 * accel;
            const fx = dirX * forceMag;
            const fy = dirY * forceMag;

            // Predict unconstrained next position
            let nx = p.x + p.vx * h + fx * delayTime * h;
            let ny = p.y + p.vy * h + fy * delayTime * h;

            // Enforce rigid pendulum rod length (radius) + smooth anti-inversion cone (<= 72 deg)
            // so violent high-speed flicks NEVER flip a hair bob upside-down or snap to ±90 deg!
            let dx = nx - prev.x;
            let dy = ny - prev.y;
            let dist = Math.hypot(dx, dy);
            if (dist < 1e-5) {
              dx = dirX;
              dy = dirY;
              dist = 1.0;
            }
            let ux = dx / dist;
            let uy = dy / dist;
            if (uy < 0.30) {
              uy = 0.30;
              ux = Math.sign(ux || dirX || 1) * Math.sqrt(Math.max(0.0, 1.0 - uy * uy));
            }
            nx = prev.x + ux * radius;
            ny = prev.y + uy * radius;

            // Derive velocity with Cubism air resistance + smooth aerodynamic fast-motion drag
            const rawVx = (nx - p.lastX) / h;
            const rawVy = (ny - p.lastY) / h;
            const speed = Math.hypot(rawVx, rawVy);
            const airDamp = Math.pow(mobility, h * 60.0) / (1.0 + speed * 0.0024);
            p.vx = clampVal(rawVx * airDamp, -320, 320);
            p.vy = clampVal(rawVy * airDamp, -320, 320);
            p.x = nx;
            p.y = ny;

            // Relative segment angle wrt vertical (normalized to [-1, +1] by normAngleDeg)
            const segAng = Math.atan2(p.x - prev.x, Math.max(0.05, p.y - prev.y));
            p.angle = segAng;
          }

          // Compute normalized Cubism output values with silky tanh soft-saturation (zero fast-motion hard clip!)
          const outIndices = spec.output_indices || [];
          const outScale = Number(spec.output_scale ?? 1.0);
          const normRad = (normAngleDeg * Math.PI) / 180.0;
          const outs = [];
          for (const vi of outIndices) {
            if (vi >= 1 && vi < pts.length) {
              const parentAng = vi > 1 ? pts[vi - 1].angle : 0;
              const rel = pts[vi].angle - parentAng * 0.35;
              const rawOut = (rel / Math.max(0.25, normRad)) * outScale * 1.38;
              outs.push(1.35 * Math.tanh(rawOut / 1.35));
            } else {
              outs.push(0);
            }
          }
          st.outputs = outs;
        }
      }
    }

    /** Sample smooth interpolated sway along normalized strand position t in [0, 1]. */
    sampleChain(chainKey, t) {
      const st = this.runtime.get(chainKey);
      if (!st || !st.outputs || st.outputs.length === 0) return 0;
      const outs = st.outputs;
      const clampedT = clampVal(t, 0, 1);
      if (outs.length === 1) return outs[0] * Math.pow(clampedT, 1.35);
      // Smooth piecewise cubic-weighted blend from root (0) across all output segments to tip (1)
      const scaled = clampedT * outs.length;
      const idx = Math.min(outs.length - 1, Math.floor(scaled));
      const frac = scaled - idx;
      const a0 = idx === 0 ? 0 : outs[idx - 1];
      const a1 = outs[idx];
      const smoothFrac = frac * frac * (3 - 2 * frac);
      return (a0 + (a1 - a0) * smoothFrac) * Math.pow(clampedT, 0.72);
    }

    getGlobalX() {
      const st = this.runtime.get("global_x");
      return st && st.outputs.length ? st.outputs[0] : 0;
    }

    getGlobalY() {
      const st = this.runtime.get("global_y");
      return st && st.outputs.length ? st.outputs[0] : 0;
    }

    getChainState(chainKey) {
      return this.runtime.get(chainKey);
    }
  }

  // ---------------------------------------------------------------------------
  // Cubism-Style Pendulum Settings UI Panel + Live Swinging Pendulum Visualizer
  // ---------------------------------------------------------------------------
  function mountCubismPendulumPanel(containerEl, rig, solver, onMutated) {
    if (!containerEl) return { drawVisualizer() {} };

    const chains = solver.chainsConfig;
    const chainKeys = Object.keys(chains);
    let activeKey = chainKeys[0] || "side_hair_l";

    containerEl.innerHTML = `
      <div class="p-2.5 rounded-xl bg-[var(--background)] border border-[var(--border)] space-y-2.5 text-xs">
        <div class="flex items-center justify-between gap-2">
          <div class="font-semibold flex items-center gap-1.5">
            <span>Cubism Pendulum Settings</span>
            <span class="px-1.5 py-0.5 rounded text-[10px] font-mono bg-[var(--secondary)] text-[var(--muted-foreground)]">Live2dMaker</span>
          </div>
          <select id="pendPresetSel" class="bg-[var(--card)] border border-[var(--border)] rounded-md px-1.5 py-0.5 text-[11px]" title="Apply Hair Pendulum Preset">
            <option value="">Presets...</option>
            ${Object.entries(PENDULUM_PRESETS)
              .map(([k, p]) => `<option value="${k}">${p.label}</option>`)
              .join("")}
          </select>
        </div>

        <div class="flex items-center gap-2">
          <select id="pendChainSel" class="flex-1 bg-[var(--card)] border border-[var(--border)] rounded-md px-2 py-1 text-xs font-medium">
            ${chainKeys.map((k) => `<option value="${k}">${chains[k].name || k}</option>`).join("")}
          </select>
          <label class="flex items-center gap-1 text-[11px] text-[var(--muted-foreground)] whitespace-nowrap cursor-pointer" title="Skip v1 as lag buffer joint for smooth hair inertia">
            <input id="pendSkipV1" type="checkbox" class="accent-[var(--primary)]" />
            v1 Buffer
          </label>
        </div>

        <!-- Live Cubism Pendulum Visualizer -->
        <div class="relative rounded-lg border border-[var(--border)] bg-[var(--card)] overflow-hidden">
          <canvas id="pendVisCanvas" width="320" height="118" class="w-full h-[118px] block"></canvas>
          <div id="pendVisBadge" class="absolute top-1.5 left-2 text-[10px] font-mono text-[var(--muted-foreground)] pointer-events-none"></div>
          <div class="absolute bottom-1 right-2 text-[10px] text-[var(--muted-foreground)] pointer-events-none">
            <span style="color:#60a5fa">●</span> Active &nbsp; <span style="color:#94a3b8">○</span> v1 Buffer
          </div>
        </div>

        <!-- Cubism Chain Sliders -->
        <div class="grid grid-cols-2 gap-x-3 gap-y-2">
          <label class="flex flex-col gap-0.5">
            <span class="flex justify-between text-[var(--muted-foreground)]">Segments <b id="pValSeg" class="font-mono text-[var(--foreground)]">6</b></span>
            <input id="pInpSeg" type="range" min="2" max="7" step="1" class="accent-[var(--primary)]" />
          </label>
          <label class="flex flex-col gap-0.5">
            <span class="flex justify-between text-[var(--muted-foreground)]">Length (Radius) <b id="pValRad" class="font-mono text-[var(--foreground)]">8.0</b></span>
            <input id="pInpRad" type="range" min="4" max="20" step="0.5" class="accent-[var(--primary)]" />
          </label>
          <label class="flex flex-col gap-0.5">
            <span class="flex justify-between text-[var(--muted-foreground)]">Mobility <b id="pValMob" class="font-mono text-[var(--foreground)]">0.90</b></span>
            <input id="pInpMob" type="range" min="0.50" max="0.99" step="0.01" class="accent-[var(--primary)]" />
          </label>
          <label class="flex flex-col gap-0.5">
            <span class="flex justify-between text-[var(--muted-foreground)]">Delay <b id="pValDel" class="font-mono text-[var(--foreground)]">0.70</b></span>
            <input id="pInpDel" type="range" min="0.30" max="1.00" step="0.02" class="accent-[var(--primary)]" />
          </label>
          <label class="flex flex-col gap-0.5">
            <span class="flex justify-between text-[var(--muted-foreground)]">Acceleration <b id="pValAcc" class="font-mono text-[var(--foreground)]">1.00</b></span>
            <input id="pInpAcc" type="range" min="0.40" max="1.80" step="0.02" class="accent-[var(--primary)]" />
          </label>
          <label class="flex flex-col gap-0.5">
            <span class="flex justify-between text-[var(--muted-foreground)]">Output Scale <b id="pValOut" class="font-mono text-[var(--foreground)]">1.00</b></span>
            <input id="pInpOut" type="range" min="0.20" max="2.40" step="0.05" class="accent-[var(--primary)]" />
          </label>
        </div>

        <!-- Input Weights Row (Angle X / Y / Z) -->
        <div class="pt-1.5 border-t border-[var(--border)] grid grid-cols-3 gap-2">
          <label class="flex flex-col gap-0.5">
            <span class="flex justify-between text-[11px] text-[var(--muted-foreground)]">In X <b id="pValInX" class="font-mono text-[var(--foreground)]">30</b></span>
            <input id="pInpInX" type="range" min="0" max="100" step="5" class="accent-[var(--primary)]" />
          </label>
          <label class="flex flex-col gap-0.5">
            <span class="flex justify-between text-[11px] text-[var(--muted-foreground)]">In Y <b id="pValInY" class="font-mono text-[var(--foreground)]">30</b></span>
            <input id="pInpInY" type="range" min="0" max="100" step="5" class="accent-[var(--primary)]" />
          </label>
          <label class="flex flex-col gap-0.5">
            <span class="flex justify-between text-[11px] text-[var(--muted-foreground)]">In Z <b id="pValInZ" class="font-mono text-[var(--foreground)]">30</b></span>
            <input id="pInpInZ" type="range" min="0" max="100" step="5" class="accent-[var(--primary)]" />
          </label>
        </div>
      </div>
    `;

    const elChain = containerEl.querySelector("#pendChainSel");
    const elPreset = containerEl.querySelector("#pendPresetSel");
    const elSkipV1 = containerEl.querySelector("#pendSkipV1");
    const visCanvas = containerEl.querySelector("#pendVisCanvas");
    const visCtx = visCanvas.getContext("2d");
    const visBadge = containerEl.querySelector("#pendVisBadge");

    const q = (id) => containerEl.querySelector(id);

    function getInputWeight(ch, paramId) {
      const found = (ch.inputs || []).find((x) => x.id === paramId);
      return found ? Number(found.weight || 0) : 0;
    }

    function setInputWeight(ch, paramId, val) {
      if (!ch.inputs) ch.inputs = [];
      let found = ch.inputs.find((x) => x.id === paramId);
      if (!found) {
        found = { id: paramId, weight: val, type: "Angle", reflect: false };
        ch.inputs.push(found);
      } else {
        found.weight = val;
      }
    }

    function rebuildOutputIndices(ch) {
      const n = ch.vertices.length;
      const start = ch.skip_v1_buffer && n > 2 ? 2 : 1;
      const arr = [];
      for (let i = start; i < n; i++) arr.push(i);
      ch.output_indices = arr;
    }

    function syncControls() {
      const ch = chains[activeKey];
      if (!ch) return;
      const verts = ch.vertices;
      const sample = verts[Math.min(2, verts.length - 1)] || verts[0];
      const avgRad =
        verts.slice(1).reduce((s, v) => s + Number(v.radius || 8), 0) / Math.max(1, verts.length - 1);

      elChain.value = activeKey;
      elSkipV1.checked = !!ch.skip_v1_buffer;

      q("#pInpSeg").value = verts.length;
      q("#pValSeg").textContent = String(verts.length);
      q("#pInpRad").value = avgRad.toFixed(1);
      q("#pValRad").textContent = avgRad.toFixed(1);
      q("#pInpMob").value = Number(sample.mobility).toFixed(2);
      q("#pValMob").textContent = Number(sample.mobility).toFixed(2);
      q("#pInpDel").value = Number(sample.delay).toFixed(2);
      q("#pValDel").textContent = Number(sample.delay).toFixed(2);
      q("#pInpAcc").value = Number(sample.acceleration).toFixed(2);
      q("#pValAcc").textContent = Number(sample.acceleration).toFixed(2);
      q("#pInpOut").value = Number(ch.output_scale ?? 1.0).toFixed(2);
      q("#pValOut").textContent = Number(ch.output_scale ?? 1.0).toFixed(2);

      const wx = getInputWeight(ch, "ParamAngleX");
      const wy = getInputWeight(ch, "ParamAngleY");
      const wz = getInputWeight(ch, "ParamAngleZ");
      q("#pInpInX").value = wx;
      q("#pValInX").textContent = String(Math.round(wx));
      q("#pInpInY").value = wy;
      q("#pValInY").textContent = String(Math.round(wy));
      q("#pInpInZ").value = wz;
      q("#pValInZ").textContent = String(Math.round(wz));
    }

    elChain.addEventListener("change", () => {
      activeKey = elChain.value;
      syncControls();
    });

    elPreset.addEventListener("change", () => {
      const pk = elPreset.value;
      if (pk && PENDULUM_PRESETS[pk]) {
        PENDULUM_PRESETS[pk].apply(chains);
        solver.reset();
        syncControls();
        if (onMutated) onMutated();
      }
      elPreset.value = "";
    });

    elSkipV1.addEventListener("change", () => {
      const ch = chains[activeKey];
      ch.skip_v1_buffer = elSkipV1.checked;
      rebuildOutputIndices(ch);
      if (onMutated) onMutated();
    });

    q("#pInpSeg").addEventListener("input", (e) => {
      const ch = chains[activeKey];
      const n = parseInt(e.target.value, 10);
      while (ch.vertices.length < n) {
        const last = cloneJson(ch.vertices[ch.vertices.length - 1]);
        last.mobility = Number(clampVal(last.mobility - 0.02, 0.5, 0.99).toFixed(2));
        ch.vertices.push(last);
      }
      if (ch.vertices.length > n) ch.vertices.length = n;
      rebuildOutputIndices(ch);
      solver.reset();
      syncControls();
      if (onMutated) onMutated();
    });

    q("#pInpRad").addEventListener("input", (e) => {
      const ch = chains[activeKey];
      const r = parseFloat(e.target.value);
      for (let i = 1; i < ch.vertices.length; i++) {
        ch.vertices[i].radius = i === 1 ? Number((r * 1.15).toFixed(1)) : Number(r.toFixed(1));
      }
      q("#pValRad").textContent = r.toFixed(1);
      if (onMutated) onMutated();
    });

    q("#pInpMob").addEventListener("input", (e) => {
      const ch = chains[activeKey];
      const m = parseFloat(e.target.value);
      for (let i = 1; i < ch.vertices.length; i++) {
        ch.vertices[i].mobility = Number(clampVal(m - (i - 1) * 0.015, 0.2, 0.995).toFixed(3));
      }
      q("#pValMob").textContent = m.toFixed(2);
      if (onMutated) onMutated();
    });

    q("#pInpDel").addEventListener("input", (e) => {
      const ch = chains[activeKey];
      const d = parseFloat(e.target.value);
      for (let i = 1; i < ch.vertices.length; i++) {
        ch.vertices[i].delay = Number(d.toFixed(2));
      }
      q("#pValDel").textContent = d.toFixed(2);
      if (onMutated) onMutated();
    });

    q("#pInpAcc").addEventListener("input", (e) => {
      const ch = chains[activeKey];
      const a = parseFloat(e.target.value);
      for (let i = 1; i < ch.vertices.length; i++) {
        ch.vertices[i].acceleration = Number(a.toFixed(2));
      }
      q("#pValAcc").textContent = a.toFixed(2);
      if (onMutated) onMutated();
    });

    q("#pInpOut").addEventListener("input", (e) => {
      const ch = chains[activeKey];
      ch.output_scale = parseFloat(e.target.value);
      q("#pValOut").textContent = ch.output_scale.toFixed(2);
      if (onMutated) onMutated();
    });

    for (const [inpId, valId, paramId] of [
      ["#pInpInX", "#pValInX", "ParamAngleX"],
      ["#pInpInY", "#pValInY", "ParamAngleY"],
      ["#pInpInZ", "#pValInZ", "ParamAngleZ"],
    ]) {
      q(inpId).addEventListener("input", (e) => {
        const ch = chains[activeKey];
        const v = parseFloat(e.target.value);
        setInputWeight(ch, paramId, v);
        q(valId).textContent = String(Math.round(v));
        if (onMutated) onMutated();
      });
    }

    syncControls();

    function drawVisualizer() {
      const ch = chains[activeKey];
      const st = solver.getChainState(activeKey);
      if (!ch || !st || !visCtx) return;

      const w = visCanvas.width;
      const h = visCanvas.height;
      visCtx.clearRect(0, 0, w, h);

      const isLight = document.documentElement.classList.contains("light");
      const gridCol = isLight ? "rgba(15,23,42,0.08)" : "rgba(226,232,240,0.08)";
      const rodCol = isLight ? "rgba(37,99,235,0.65)" : "rgba(96,165,250,0.75)";
      const anchorCol = isLight ? "#0f172a" : "#f8fafc";
      const activeCol = "#3b82f6";
      const bufCol = "#94a3b8";

      // Subtle reference grid + plumb line
      visCtx.strokeStyle = gridCol;
      visCtx.lineWidth = 1;
      visCtx.beginPath();
      visCtx.moveTo(w * 0.5, 10);
      visCtx.lineTo(w * 0.5, h - 10);
      visCtx.moveTo(20, 18);
      visCtx.lineTo(w - 20, 18);
      visCtx.stroke();

      const pts = st.particles;
      let totalLen = 0;
      for (let i = 1; i < ch.vertices.length; i++) totalLen += Number(ch.vertices[i].radius || 8);
      const scale = Math.min(2.2, (h - 34) / Math.max(18, totalLen));
      const ox = w * 0.5;
      const oy = 18;

      const outSet = new Set(ch.output_indices || []);

      // Draw pendulum chain rods
      visCtx.strokeStyle = rodCol;
      visCtx.lineWidth = 2.2;
      visCtx.beginPath();
      for (let i = 0; i < pts.length; i++) {
        const sx = ox + pts[i].x * scale;
        const sy = oy + pts[i].y * scale;
        if (i === 0) visCtx.moveTo(sx, sy);
        else visCtx.lineTo(sx, sy);
      }
      visCtx.stroke();

      // Draw vertices (v0 anchor, v1 buffer, v2..vN active outputs)
      for (let i = 0; i < pts.length; i++) {
        const sx = ox + pts[i].x * scale;
        const sy = oy + pts[i].y * scale;
        const isOut = outSet.has(i);
        visCtx.beginPath();
        visCtx.arc(sx, sy, i === 0 ? 4.2 : isOut ? 4.6 : 3.5, 0, Math.PI * 2);
        if (i === 0) {
          visCtx.fillStyle = anchorCol;
          visCtx.fill();
        } else if (isOut) {
          visCtx.fillStyle = activeCol;
          visCtx.fill();
          visCtx.strokeStyle = "#ffffff";
          visCtx.lineWidth = 1.2;
          visCtx.stroke();
        } else {
          visCtx.fillStyle = isLight ? "#ffffff" : "#1e293b";
          visCtx.fill();
          visCtx.strokeStyle = bufCol;
          visCtx.lineWidth = 1.6;
          visCtx.stroke();
        }
      }

      const tipDeg = pts.length > 1 ? ((pts[pts.length - 1].angle * 180) / Math.PI).toFixed(1) : "0.0";
      visBadge.textContent = `${pts.length} nodes • tip ${tipDeg}° • ±${ch.norm_angle || 55}°`;
    }

    return { drawVisualizer, syncControls };
  }

  global.Live2dCubismPendulum = {
    STANDARD_PENDULUM_DEFAULTS,
    PENDULUM_PRESETS,
    ensurePendulumConfig,
    CubismPendulumSolver,
    mountCubismPendulumPanel,
  };
})(typeof window !== "undefined" ? window : globalThis);
