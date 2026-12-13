/* ============================================================================
 * Live2dMaker — Unified Camera Face-Tracking Bridge (window.Live2DCameraBridge)
 *
 * Tracking priority:
 *   1. Local Studio Server (MediaPipe Tasks 478-landmark + 52 ARKit blendshapes,
 *      legacy MediaPipe FaceMesh, or offline OpenCV Haar fallback) via CORS REST/SSE
 *      at same-origin (when LOCAL_SERVER_MODE=true) or http://127.0.0.1:<port>.
 *   2. Browser navigator.mediaDevices.getUserMedia with upgraded client-side
 *      tracker: native FaceDetector API (when available) + lighting-adaptive
 *      density-peak face tracker with eye-pair roll, per-eye blink contrast,
 *      auto-calibrated mouth openness, neutral calibration, and canvas debug HUD.
 *   3. Honest, actionable guidance when embedded iframe sandbox / Permissions-Policy
 *      blocks webcam access (exact copyable launch command + localhost retry).
 * ============================================================================ */

(function (global) {
  "use strict";

  const INJECTED_PROJECT_SLUG = "__PROJECT_SLUG__";
  const DEFAULT_PROJECT_DIR =
    INJECTED_PROJECT_SLUG && !INJECTED_PROJECT_SLUG.startsWith("__")
      ? INJECTED_PROJECT_SLUG
      : "projects/aris_blue_archive";
  const DEFAULT_PORT = 8765;

  function clamp(v, lo, hi) {
    return v < lo ? lo : v > hi ? hi : v;
  }

  function lerp(a, b, t) {
    return a + (b - a) * t;
  }

  const VALID_VOWELS = ["A", "I", "U", "E", "O"];

  function normalizeActiveVowel(v) {
    if (typeof v !== "string") return "";
    const up = v.trim().toUpperCase();
    return VALID_VOWELS.indexOf(up) >= 0 ? up : "";
  }

  function pickActiveVowel(vA, vI, vU, vE, vO, minThresh) {
    const thr = typeof minThresh === "number" ? minThresh : 0.18;
    const vals = [vA, vI, vU, vE, vO];
    let bestIdx = -1;
    let bestVal = thr;
    for (let i = 0; i < 5; i++) {
      const x = Number(vals[i]);
      if (Number.isFinite(x) && x >= bestVal) {
        bestVal = x;
        bestIdx = i;
      }
    }
    return bestIdx >= 0 ? VALID_VOWELS[bestIdx] : "";
  }

  function classifyVowelsFromFeatures(feat) {
    const f = feat || {};
    const openAmt = clamp(Number(f.openAmt || 0), 0, 1);
    const widthAmt = clamp(Number(f.widthAmt !== undefined ? f.widthAmt : 0.5), 0, 1);
    const aspect = clamp(Number(f.aspect !== undefined ? f.aspect : 0.2), 0, 1.4);
    const pucker = clamp(Number(f.pucker || 0), 0, 1);
    const funnel = clamp(Number(f.funnel || 0), 0, 1);
    const stretch = clamp(Number(f.stretch || 0), 0, 1);

    const openGate = clamp((openAmt - 0.06) / 0.10, 0, 1);
    const uGate = clamp((Math.max(openAmt, pucker * 0.32) - 0.06) / 0.10, 0, 1);

    // A (あ): large vertical open + medium-wide width, low pucker/funnel
    const noRoundA = clamp(1 - funnel * 0.85 - pucker * 0.95, 0.05, 1);
    const noWideE = clamp(
      1 - Math.max(0, stretch - 0.45) * 0.75 * clamp(1 - (openAmt - 0.65) * 2.0, 0, 1),
      0.25,
      1
    );
    const aspectA = 0.70 + 0.30 * Math.exp(-Math.pow((aspect - 0.50) / 0.25, 2));
    const rawA =
      openGate *
      clamp((openAmt - 0.28) / 0.44, 0, 1) *
      (1 - 0.55 * clamp((0.36 - widthAmt) / 0.26, 0, 1)) *
      noRoundA *
      noWideE *
      aspectA;

    // I (い): wide stretched corners + moderate-low opening + flat aspect
    const wideI = clamp(0.55 * stretch + 0.45 * clamp((widthAmt - 0.48) / 0.38, 0, 1), 0, 1);
    const openI = clamp(openAmt / 0.18, 0, 1) * clamp(1 - (openAmt - 0.36) / 0.34, 0, 1);
    const flatI = clamp(1 - (aspect - 0.16) / 0.24, 0.15, 1);
    const noRoundI = clamp(1 - pucker * 1.1 - funnel * 0.9, 0, 1);
    const rawI = openGate * wideI * openI * flatI * noRoundI * 1.25;

    // U (う): tight small pucker + narrow width + small-medium opening
    const narrowU = clamp(0.62 * pucker + 0.38 * clamp((0.40 - widthAmt) / 0.28, 0, 1), 0, 1);
    const openU = clamp(1 - (openAmt - 0.42) / 0.38, 0.05, 1);
    const notOU = clamp(
      1 - Math.max(0, funnel - pucker * 0.75) * clamp((openAmt - 0.35) / 0.30, 0, 1),
      0.15,
      1
    );
    const notWideU = clamp(1 - stretch * 1.1, 0, 1);
    const rawU = uGate * narrowU * openU * notOU * notWideU * 1.25;

    // E (え): medium-large open + wide stretch + medium aspect
    const openE = Math.exp(-Math.pow((openAmt - 0.54) / 0.26, 2)) * clamp((openAmt - 0.24) / 0.18, 0, 1);
    const wideE = clamp(0.50 * stretch + 0.50 * clamp((widthAmt - 0.48) / 0.36, 0, 1), 0, 1);
    const aspectE = 0.65 + 0.35 * Math.exp(-Math.pow((aspect - 0.32) / 0.16, 2));
    const noRoundE = clamp(1 - pucker * 1.1 - funnel * 0.95, 0, 1);
    const rawE = openGate * openE * wideE * aspectE * noRoundE * 1.35;

    // O (お): tall rounded funnel + medium-high open + narrow width
    const openO = clamp((openAmt - 0.26) / 0.34, 0, 1);
    const narrowWO = clamp((0.46 - widthAmt) / 0.24, 0, 1);
    const tallAspectO = clamp((aspect - 0.40) / 0.34, 0, 1);
    const roundO = clamp(0.55 * funnel + 0.25 * narrowWO + 0.20 * tallAspectO, 0, 1);
    const notWideO = clamp(1 - stretch * 1.05, 0, 1);
    const notUO = clamp(
      1 - Math.max(0, pucker - funnel * 0.9) * clamp((0.48 - openAmt) / 0.30, 0, 1),
      0.2,
      1
    );
    const rawO = openGate * openO * roundO * notWideO * notUO * 1.35;

    const raws = [rawA, rawI, rawU, rawE, rawO];
    const maxS = Math.max(rawA, rawI, rawU, rawE, rawO);
    let vals;
    let activeVowel = "";
    if (maxS < 0.14) {
      vals = raws.map((s) => clamp(s, 0, 1));
    } else {
      const peak = Math.min(1, maxS);
      vals = raws.map((s) => clamp(peak * Math.pow(s / maxS, 1.45), 0, 1));
      activeVowel = pickActiveVowel(vals[0], vals[1], vals[2], vals[3], vals[4], 0.18);
    }

    return {
      vowelA: vals[0],
      vowelI: vals[1],
      vowelU: vals[2],
      vowelE: vals[3],
      vowelO: vals[4],
      activeVowel,
    };
  }

  function classifyVowelsFromMouth(mouthOpen, mouthForm, mouthPucker, smile) {
    const openAmt = clamp(Number(mouthOpen || 0), 0, 1);
    const form = clamp(Number(mouthForm || 0), -1, 1);
    const pucker = clamp(Number(mouthPucker || 0), 0, 1);
    const sm = clamp(Number(smile || 0), 0, 1);
    const widthAmt = clamp(0.5 + form * 0.42 - pucker * 0.38, 0, 1);
    const stretch = clamp(Math.max(sm, (form - 0.15) * 1.15), 0, 1);
    const funnel = clamp((openAmt > 0.42 ? 1 : openAmt / 0.42) * clamp((0.42 - widthAmt) / 0.28, 0, 1), 0, 1);
    const aspect = clamp((openAmt * 0.72) / Math.max(0.45 + widthAmt * 0.85, 0.35), 0, 1.2);
    return classifyVowelsFromFeatures({ openAmt, widthAmt, aspect, pucker, funnel, stretch });
  }

  function isSameOriginLocalhost() {
    try {
      const proto = global.location && global.location.protocol;
      const host = global.location && global.location.hostname;
      return (
        (proto === "http:" || proto === "https:") &&
        (host === "127.0.0.1" || host === "localhost")
      );
    } catch (_) {
      return false;
    }
  }

  function isInIframe() {
    try {
      return global.self !== global.top;
    } catch (_) {
      return true;
    }
  }

  function isCameraDisallowedByPolicy() {
    try {
      const pp = global.document && (global.document.permissionsPolicy || global.document.featurePolicy);
      if (pp && typeof pp.allowsFeature === "function") {
        return pp.allowsFeature("camera") === false;
      }
    } catch (_) {}
    return false;
  }

  function fetchWithTimeout(url, options, timeoutMs) {
    const ctrl = typeof AbortController !== "undefined" ? new AbortController() : null;
    const opts = Object.assign({}, options || {});
    if (ctrl) opts.signal = ctrl.signal;
    const timer = ctrl ? setTimeout(() => ctrl.abort(), timeoutMs) : null;
    return fetch(url, opts).finally(() => {
      if (timer) clearTimeout(timer);
    });
  }

  function prettyBackendName(backend, source) {
    if (backend === "mediapipe_tasks") return "MediaPipe 478";
    if (backend === "mediapipe_browser") return "Web MediaPipe 478";
    if (backend === "mediapipe_solutions") return "MediaPipe 468";
    if (backend === "opencv_haar") return "OpenCV Haar";
    if (backend === "browser_facedetector" || source === "browser_facedetector") return "Browser Face AI";
    if (backend === "browser_adaptive" || source === "browser_adaptive") return "Webcam Tracker";
    return "Camera Track";
  }

  // Casiez et al. One-Euro adaptive filter: rock-steady when still, zero-lag on rapid motion
  class OneEuroFilter {
    constructor(minCutoff, beta, dCutoff) {
      this.minCutoff = minCutoff || 1.2;
      this.beta = beta || 0.06;
      this.dCutoff = dCutoff || 1.0;
      this._xPrev = null;
      this._dxPrev = 0;
      this._tPrev = null;
    }
    static _alpha(cutoff, dt) {
      const tau = 1.0 / (2.0 * Math.PI * Math.max(cutoff, 1e-4));
      return 1.0 / (1.0 + tau / Math.max(dt, 1e-4));
    }
    reset() {
      this._xPrev = null;
      this._dxPrev = 0;
      this._tPrev = null;
    }
    filter(x, tSec, smoothScale) {
      if (!Number.isFinite(x)) return this._xPrev !== null ? this._xPrev : 0;
      if (this._xPrev === null || this._tPrev === null) {
        this._xPrev = x;
        this._dxPrev = 0;
        this._tPrev = tSec;
        return x;
      }
      const dt = clamp(tSec - this._tPrev, 0.001, 0.25);
      this._tPrev = tSec;
      const dx = (x - this._xPrev) / dt;
      const aD = OneEuroFilter._alpha(this.dCutoff, dt);
      const dxHat = aD * dx + (1.0 - aD) * this._dxPrev;
      this._dxPrev = dxHat;
      // smoothScale in [0.35..2.4]: higher smooth => lower minCutoff & lower beta
      const sc = smoothScale || 1.0;
      const cutoff = (this.minCutoff / sc) + (this.beta / Math.sqrt(sc)) * Math.abs(dxHat);
      const a = OneEuroFilter._alpha(cutoff, dt);
      const xHat = a * x + (1.0 - a) * this._xPrev;
      this._xPrev = xHat;
      return xHat;
    }
  }

  function createFilterBank() {
    // VTube Studio-grade snappy One-Euro defaults: steady at rest, <25ms lag on rapid turns/speech!
    return {
      angleX: new OneEuroFilter(3.2, 0.35),
      angleY: new OneEuroFilter(3.2, 0.35),
      angleZ: new OneEuroFilter(2.8, 0.28),
      bodyX: new OneEuroFilter(2.2, 0.18),
      bodyY: new OneEuroFilter(2.2, 0.18),
      bodyZ: new OneEuroFilter(2.0, 0.16),
      eyeL: new OneEuroFilter(8.0, 1.25),
      eyeR: new OneEuroFilter(8.0, 1.25),
      gazeX: new OneEuroFilter(4.5, 0.55),
      gazeY: new OneEuroFilter(4.5, 0.55),
      mouthOpen: new OneEuroFilter(9.0, 1.60),
      mouthForm: new OneEuroFilter(6.5, 1.05),
      mouthX: new OneEuroFilter(6.0, 0.90),
      mouthPucker: new OneEuroFilter(6.5, 1.00),
      cheekPuff: new OneEuroFilter(5.5, 0.85),
      smile: new OneEuroFilter(5.5, 0.80),
      browY: new OneEuroFilter(4.2, 0.45),
      vowelA: new OneEuroFilter(7.0, 1.20),
      vowelI: new OneEuroFilter(7.0, 1.20),
      vowelU: new OneEuroFilter(7.0, 1.20),
      vowelE: new OneEuroFilter(7.0, 1.20),
      vowelO: new OneEuroFilter(7.0, 1.20),
    };
  }

  class Live2DCameraBridgeImpl {
    constructor() {
      this._opts = {};
      this._projectDir = DEFAULT_PROJECT_DIR;
      this._port = DEFAULT_PORT;
      this._serverBase = "";
      this._es = null;
      this._stream = null;
      this._videoEl = null;
      this._ownedVideo = false;
      this._overlayCanvas = null;
      this._overlayCtx = null;
      this._drawVideo = false;
      this._procCanvas = null;
      this._procCtx = null;
      this._rafId = null;
      this._active = false;
      this._usingServer = false;
      this._faceDetector = null;
      this._faceDetectorFailed = false;
      this._fdBusy = false;
      this._fdLatest = null;
      this._fdLastTs = 0;

      // Browser-native MediaPipe FaceLandmarker (478 landmarks + 52 ARKit blendshapes)
      this._mpLandmarker = null;
      this._mpLoading = false;
      this._mpFailed = false;
      this._mpLastVideoTime = -1;
      this._mpLastDetectMs = 0;

      // Official VTube Studio Public Plugin WebSocket API (ws://127.0.0.1:8001)
      this._vtsWs = null;
      this._vtsConnected = false;
      this._vtsAuth = false;
      this._vtsPollTimer = null;
      this._vtsPending = false;
      this._vtsPort = 8001;
      this._vtsBaseline = null;
      this._vtsStatusText = "Disconnected";

      // Server PiP live preview loop
      this._pipTimer = null;
      this._pipBusy = false;
      this._pipImg = null;

      // VTube Studio Community-Preferred Live VTuber Tracking Defaults:
      // - Head smoothing 18% (VTS 15–25 range), Mouth/Eye smoothing 8% (VTS 5–12 range)
      // - Restrained Body Movement 75% (prevents off-frame drift when shifting in chair)
      // - Blink threshold 18% + Blink Link ON (crisp closures, independent winks preserved)
      // - Safe Expression Hotkey Modifier: "ctrl" (Ctrl+1..8, never accidental bare 1..8)
      this._defaultSettings = {
        sensitivity: 1.20,       // global head gain shortcut (syncs headSensX/Y/Z)
        headSensX: 1.20,         // 0.20 .. 2.40 Head Yaw X gain
        headSensY: 1.20,         // 0.20 .. 2.40 Head Pitch Y gain
        headSensZ: 1.12,         // 0.20 .. 2.40 Head Roll Z gain
        invertX: false,          // Invert Head Yaw X
        invertY: false,          // Invert Head Pitch Y
        invertZ: false,          // Invert Head Roll Z
        bodyLeanGain: 0.75,      // 0.00 .. 2.00 VTS restrained upper-body movement config
        eyeGazeGain: 1.15,       // 0.00 .. 2.20 Eye pupil gaze range
        eyeLockCamera: false,    // VTS-style subtle eye contact lock to viewer
        blinkSensitivity: 1.05,  // 0.50 .. 2.00 Blink closure responsiveness
        blinkThreshold: 0.18,    // 0.00 .. 0.55 Below this eye openness snaps closed cleanly
        eyeSmileLink: 0.70,      // 0.00 .. 1.50 Happy eye-squint from smile
        browGain: 1.20,          // 0.00 .. 2.20 Eyebrow vertical range
        mouthMode: "vowels",     // "vowels" (A/I/U/E/O) | "classic" (pure VTS Open+Smile)
        mouthGain: 1.35,         // 0.40 .. 2.40 Mouth open & vowel gain
        mouthThreshold: 0.05,    // 0.00 .. 0.25 Noise floor keeping closed lips cleanly shut
        mouthSmoothing: 0.08,    // 0.00 (instant) .. 1.00 VTS 5-12% snappy lip-sync
        mouthSmileGain: 1.20,    // 0.00 .. 2.20 Mouth smile/form gain
        vbridgerGain: 1.05,      // 0.00 .. 2.00 CheekPuff / MouthX / Pucker gain
        smoothing: 0.18,         // 0.00 (instant) .. 1.00 VTS 15-25% head smoothing sweet spot
        deadzone: 0.015,         // 0.00 .. 0.15 micro-jitter deadzone
        blinkLink: true,         // harmonize double-blinks while keeping winks
        mirror: true,            // natural selfie mirror
        bodyLean: true,          // drive upper body sway from 3D face position
        idleOnFaceLost: true,    // gently relax to neutral when face leaves camera
        streamerWindOff: true,   // VTS community default: Wind = 0 in Streamer Mode
        exprHotkeyMod: "ctrl",   // "ctrl" (Ctrl+1..8) | "ctrl+shift" | "alt"
        vtsPort: 8001,           // VTube Studio Public Plugin API port
      };
      this._settings = Object.assign({}, this._defaultSettings);
      this._lastFrame = null;
      this._outFilters = createFilterBank();

      // Browser tracker temporal state & calibration
      this._trk = this._freshTrackerState();
      this._lastStatusEmit = 0;
      this._status = this._makeStatus("idle", {
        badgeText: "Camera Off",
        message: "Camera tracking is idle.",
      });
    }

    getSettings() {
      return Object.assign({}, this._settings);
    }

    setSettings(patch) {
      if (!patch || typeof patch !== "object") return this.getSettings();
      const s = this._settings;
      if (Number.isFinite(patch.sensitivity)) {
        s.sensitivity = clamp(Number(patch.sensitivity), 0.2, 2.2);
        if (!Number.isFinite(patch.headSensX)) s.headSensX = s.sensitivity;
        if (!Number.isFinite(patch.headSensY)) s.headSensY = s.sensitivity;
        if (!Number.isFinite(patch.headSensZ)) s.headSensZ = clamp(s.sensitivity * 0.96, 0.2, 2.2);
      }
      if (Number.isFinite(patch.headSensX)) s.headSensX = clamp(Number(patch.headSensX), 0.2, 2.4);
      if (Number.isFinite(patch.headSensY)) s.headSensY = clamp(Number(patch.headSensY), 0.2, 2.4);
      if (Number.isFinite(patch.headSensZ)) s.headSensZ = clamp(Number(patch.headSensZ), 0.2, 2.4);
      if (typeof patch.invertX === "boolean") s.invertX = patch.invertX;
      if (typeof patch.invertY === "boolean") s.invertY = patch.invertY;
      if (typeof patch.invertZ === "boolean") s.invertZ = patch.invertZ;
      if (Number.isFinite(patch.bodyLeanGain)) s.bodyLeanGain = clamp(Number(patch.bodyLeanGain), 0.0, 2.0);
      if (Number.isFinite(patch.eyeGazeGain)) s.eyeGazeGain = clamp(Number(patch.eyeGazeGain), 0.0, 2.2);
      if (typeof patch.eyeLockCamera === "boolean") s.eyeLockCamera = patch.eyeLockCamera;
      if (Number.isFinite(patch.blinkSensitivity)) s.blinkSensitivity = clamp(Number(patch.blinkSensitivity), 0.5, 2.0);
      if (Number.isFinite(patch.blinkThreshold)) s.blinkThreshold = clamp(Number(patch.blinkThreshold), 0.0, 0.55);
      if (Number.isFinite(patch.eyeSmileLink)) s.eyeSmileLink = clamp(Number(patch.eyeSmileLink), 0.0, 1.5);
      if (Number.isFinite(patch.browGain)) s.browGain = clamp(Number(patch.browGain), 0.0, 2.2);
      if (patch.mouthMode === "vowels" || patch.mouthMode === "classic") s.mouthMode = patch.mouthMode;
      if (Number.isFinite(patch.mouthGain)) s.mouthGain = clamp(Number(patch.mouthGain), 0.4, 2.4);
      if (Number.isFinite(patch.mouthThreshold)) s.mouthThreshold = clamp(Number(patch.mouthThreshold), 0.0, 0.25);
      if (Number.isFinite(patch.mouthSmoothing)) s.mouthSmoothing = clamp(Number(patch.mouthSmoothing), 0.0, 1.0);
      if (Number.isFinite(patch.mouthSmileGain)) s.mouthSmileGain = clamp(Number(patch.mouthSmileGain), 0.0, 2.2);
      if (Number.isFinite(patch.vbridgerGain)) s.vbridgerGain = clamp(Number(patch.vbridgerGain), 0.0, 2.0);
      if (Number.isFinite(patch.smoothing)) s.smoothing = clamp(Number(patch.smoothing), 0.0, 1.0);
      if (Number.isFinite(patch.deadzone)) s.deadzone = clamp(Number(patch.deadzone), 0.0, 0.15);
      if (typeof patch.blinkLink === "boolean") s.blinkLink = patch.blinkLink;
      if (typeof patch.mirror === "boolean") s.mirror = patch.mirror;
      if (typeof patch.bodyLean === "boolean") s.bodyLean = patch.bodyLean;
      if (typeof patch.idleOnFaceLost === "boolean") s.idleOnFaceLost = patch.idleOnFaceLost;
      if (typeof patch.streamerWindOff === "boolean") s.streamerWindOff = patch.streamerWindOff;
      if (patch.exprHotkeyMod === "ctrl" || patch.exprHotkeyMod === "ctrl+shift" || patch.exprHotkeyMod === "alt") {
        s.exprHotkeyMod = patch.exprHotkeyMod;
      }
      if (Number.isFinite(patch.vtsPort)) s.vtsPort = clamp(Math.round(Number(patch.vtsPort)), 1024, 65535);
      return this.getSettings();
    }

    getLastFrame() {
      return this._lastFrame ? Object.assign({}, this._lastFrame) : null;
    }

    resetSettings() {
      this._settings = Object.assign({}, this._defaultSettings);
      return this.getSettings();
    }

    _resetOutFilters() {
      for (const k of Object.keys(this._outFilters)) {
        this._outFilters[k].reset();
      }
    }

    _freshTrackerState() {
      return {
        box: null, // { cx, cy, w, h }
        lostFrames: 0,
        baseline: null, // { cx, cy, roll, eyeL, eyeR, mouthC, w, samples }
        calibrateRequested: false,
        smooth: {
          angleX: 0,
          angleY: 0,
          angleZ: 0,
          eyeL: 1,
          eyeR: 1,
          mouthOpen: 0,
          mouthPucker: 0,
          smile: 0.15,
          gazeX: 0,
          gazeY: 0,
          vowelA: 0,
          vowelI: 0,
          vowelU: 0,
          vowelE: 0,
          vowelO: 0,
          activeVowel: "",
        },
        eyePos: null, // { lx, ly, rx, ry, openL, openR }
        fpsFrames: 0,
        fpsT0: performance.now(),
        fps: 0,
      };
    }

    getLaunchCommand(projectDir, port) {
      const proj = projectDir || this._projectDir || DEFAULT_PROJECT_DIR;
      const p = port || this._port || DEFAULT_PORT;
      return `python engine/studio_server.py ${proj} --port ${p}`;
    }

    _resolveServerBase(opts) {
      const o = opts || this._opts || {};
      const port = Number(o.port || this._port || DEFAULT_PORT);
      if (typeof o.serverUrl === "string" && o.serverUrl.length > 0) {
        return o.serverUrl.replace(/\/+$/, "");
      }
      if ((typeof global.LOCAL_SERVER_MODE !== "undefined" && global.LOCAL_SERVER_MODE) || isSameOriginLocalhost()) {
        return "";
      }
      return `http://127.0.0.1:${port}`;
    }

    _buildGuidance(reasonCode, extraDetail) {
      const port = this._port || DEFAULT_PORT;
      const cmd = this.getLaunchCommand(this._projectDir, port);
      const serverUrl = `http://127.0.0.1:${port}`;
      const iframeBlocked = isInIframe() || isCameraDisallowedByPolicy();

      if (reasonCode === "iframe_permissions_policy") {
        return {
          title: "Webcam blocked by preview frame",
          detail:
            extraDetail ||
            "Embedded preview frames block browser camera access. Start the local MediaPipe Studio server below, then click Connect Local Server (or open the local URL in Chrome/Edge).",
          command: cmd,
          serverUrl,
          canRetryServer: true,
          canRetryBrowser: false,
        };
      }
      if (reasonCode === "permission_denied") {
        return {
          title: "Camera permission denied",
          detail:
            extraDetail ||
            "Allow webcam access for this page in your browser settings and retry, or run the local MediaPipe Studio server.",
          command: cmd,
          serverUrl,
          canRetryServer: true,
          canRetryBrowser: true,
        };
      }
      if (reasonCode === "no_webcam") {
        return {
          title: "No webcam detected",
          detail:
            extraDetail ||
            "No available webcam was found, or another application is using it. Connect a camera or close other camera apps, then retry.",
          command: cmd,
          serverUrl,
          canRetryServer: true,
          canRetryBrowser: !iframeBlocked,
        };
      }
      if (reasonCode === "insecure_context") {
        return {
          title: "Browser requires localhost or HTTPS",
          detail:
            extraDetail ||
            "Browsers block webcam access on file:// pages. Run the local Studio server below and open http://127.0.0.1:" +
              port +
              " in Chrome/Edge.",
          command: cmd,
          serverUrl,
          canRetryServer: true,
          canRetryBrowser: false,
        };
      }
      if (reasonCode === "server_unreachable") {
        return {
          title: "Local Studio server not running",
          detail:
            extraDetail ||
            "Run the command below in your terminal, then click Connect Local Server — or open " +
              serverUrl +
              " directly in Chrome/Edge if this preview sandbox blocks localhost.",
          command: cmd,
          serverUrl,
          canRetryServer: true,
          canRetryBrowser: !iframeBlocked,
        };
      }
      return {
        title: "Camera tracking unavailable",
        detail:
          extraDetail ||
          "Start the local MediaPipe Studio server below for full 478-landmark tracking and open " +
            serverUrl +
            " in Chrome/Edge.",
        command: cmd,
        serverUrl,
        canRetryServer: true,
        canRetryBrowser: !iframeBlocked,
      };
    }

    _makeStatus(state, patch) {
      const reasonCode = (patch && patch.reasonCode) || null;
      const base = {
        state,
        active: state === "connecting" || state === "tracking" || state === "searching",
        detected: state === "tracking",
        source: "none",
        backend: "none",
        badgeText: "Camera Off",
        fps: 0,
        hasVideo: false,
        hasBlink: false,
        calibrated: false,
        activeVowel: "",
        reasonCode,
        message: "",
        guidance: this._buildGuidance(reasonCode, patch && patch.guidanceDetail),
      };
      const merged = Object.assign(base, patch || {});
      delete merged.guidanceDetail;
      return merged;
    }

    _setStatus(state, patch, forceEmit) {
      const prev = this._status;
      const next = this._makeStatus(state, patch);
      this._status = next;
      const now = performance.now();
      const importantChange =
        forceEmit ||
        !prev ||
        prev.state !== next.state ||
        prev.detected !== next.detected ||
        prev.source !== next.source ||
        prev.backend !== next.backend ||
        prev.reasonCode !== next.reasonCode ||
        prev.calibrated !== next.calibrated ||
        prev.activeVowel !== next.activeVowel ||
        prev.hasVideo !== next.hasVideo;

      if (importantChange || now - this._lastStatusEmit >= 500) {
        this._lastStatusEmit = now;
        if (this._opts && typeof this._opts.onStatus === "function") {
          try {
            this._opts.onStatus(this.getStatus());
          } catch (_) {}
        }
      }
      return this.getStatus();
    }

    getStatus() {
      return Object.assign({}, this._status, {
        guidance: Object.assign({}, this._status.guidance),
      });
    }

    async checkLocalServer(serverUrl) {
      const base =
        typeof serverUrl === "string"
          ? serverUrl.replace(/\/+$/, "")
          : this._resolveServerBase(this._opts);
      const url = `${base}/api/camera/status`;
      try {
        const resp = await fetchWithTimeout(url, { method: "GET", mode: "cors" }, 750);
        if (!resp.ok) {
          return { reachable: false, status: null, baseUrl: base, error: `HTTP ${resp.status}` };
        }
        const data = await resp.json();
        return { reachable: true, status: data, baseUrl: base };
      } catch (err) {
        return {
          reachable: false,
          status: null,
          baseUrl: base,
          error: (err && err.name) || "NetworkError",
        };
      }
    }

    async stop() {
      this.disconnectVTubeStudio({ silent: true });
      const wasServer = this._usingServer;
      const base = this._serverBase;
      this._active = false;
      this._usingServer = false;

      if (this._rafId !== null) {
        cancelAnimationFrame(this._rafId);
        this._rafId = null;
      }
      if (this._bgTrackTimer !== null && this._bgTrackTimer !== undefined) {
        clearInterval(this._bgTrackTimer);
        this._bgTrackTimer = null;
      }
      this._stopServerPipLoop();
      this._resetOutFilters();
      if (this._es) {
        try {
          this._es.close();
        } catch (_) {}
        this._es = null;
      }
      if (this._vtsConnected) {
        this._vtsBaseline = null;
        this._resetOutFilters();
        this._setStatus(
          this._status.state,
          Object.assign({}, this._status, { calibrated: false, message: "Recalibrating VTube Studio neutral pose..." }),
          true
        );
        return true;
      }

      if (this._stream) {
        try {
          this._stream.getTracks().forEach((t) => t.stop());
        } catch (_) {}
        this._stream = null;
      }
      if (this._videoEl) {
        try {
          this._videoEl.pause();
          this._videoEl.srcObject = null;
        } catch (_) {}
        if (this._ownedVideo && this._videoEl.parentNode) {
          this._videoEl.parentNode.removeChild(this._videoEl);
        }
      }
      this._ownedVideo = false;
      if (this._overlayCtx && this._overlayCanvas) {
        this._overlayCtx.clearRect(0, 0, this._overlayCanvas.width, this._overlayCanvas.height);
      }

      if (wasServer) {
        try {
          await fetchWithTimeout(`${base}/api/camera/stop`, { method: "POST", mode: "cors" }, 600);
        } catch (_) {}
      }

      this._setStatus(
        "idle",
        {
          badgeText: "Camera Off",
          message: "Camera tracking stopped.",
        },
        true
      );
    }

    async calibrate() {
      if (this._usingServer) {
        try {
          const resp = await fetchWithTimeout(
            `${this._serverBase}/api/camera/calibrate`,
            { method: "POST", mode: "cors" },
            1000
          );
          if (resp.ok) {
            this._setStatus(
              this._status.state,
              Object.assign({}, this._status, { calibrated: true, message: "Neutral pose recalibrated." }),
              true
            );
            return true;
          }
        } catch (_) {}
        return false;
      }

      if (this._vtsConnected) {
        this._vtsBaseline = null;
        this._resetOutFilters();
        this._setStatus(
          this._status.state,
          Object.assign({}, this._status, { calibrated: false, message: "Recalibrating VTube Studio neutral pose..." }),
          true
        );
        return true;
      }

      if (this._stream) {
        this._trk.baseline = null;
        this._trk.mpBaseline = null;
        this._trk.calibrateRequested = true;
        this._resetOutFilters();
        this._setStatus(
          this._status.state,
          Object.assign({}, this._status, { calibrated: false, message: "Recalibrating neutral pose..." }),
          true
        );
        return true;
      }
      return false;
    }

    async connectLocalServer(extraOpts) {
      const merged = Object.assign({}, this._opts || {}, extraOpts || {}, {
        preferServer: true,
        serverOnly: true,
      });
      return this.start(merged);
    }

    // -------------------------------------------------------------------------
    // Official VTube Studio Public Plugin WebSocket API (ws://127.0.0.1:8001)
    // Lets streamers using VTube Studio (webcam or iPhone ARKit!) drive this
    // 4K HTML model directly with VTS's live tracking parameters.
    // -------------------------------------------------------------------------

    isVtsConnected() {
      return !!(this._vtsConnected && this._vtsAuth);
    }

    getVtsStatus() {
      return {
        connected: this._vtsConnected,
        authenticated: this._vtsAuth,
        port: this._vtsPort,
        text: this._vtsStatusText,
      };
    }

    disconnectVTubeStudio(opts) {
      const silent = !!(opts && opts.silent);
      if (this._vtsPollTimer) {
        clearInterval(this._vtsPollTimer);
        this._vtsPollTimer = null;
      }
      this._vtsPending = false;
      this._vtsConnected = false;
      this._vtsAuth = false;
      this._vtsBaseline = null;
      if (this._vtsWs) {
        try { this._vtsWs.close(); } catch (_) {}
        this._vtsWs = null;
      }
      this._vtsStatusText = "Disconnected";
      if (!silent) {
        this._setStatus("idle", { badgeText: "VTS Disconnected", message: "Disconnected from VTube Studio." }, true);
      }
    }

    connectVTubeStudio(options) {
      const o = options || {};
      if (o.onFrame || o.onStatus) {
        this._opts = Object.assign({}, this._opts || {}, o);
      }
      const port = clamp(Math.round(Number(o.port || this._settings.vtsPort || 8001)), 1024, 65535);
      this._settings.vtsPort = port;
      this._vtsPort = port;

      // Stop webcam/server cleanly before opening VTS WebSocket stream
      return this.stop().then(() => new Promise((resolve) => {
        if (typeof WebSocket === "undefined") {
          this._vtsStatusText = "WebSocket unavailable";
          resolve({ ok: false, error: "WebSocket unavailable in this browser" });
          return;
        }
        const tokenKey = `l2d_vts_api_token_v1_${port}`;
        let cachedToken = "";
        try { cachedToken = localStorage.getItem(tokenKey) || ""; } catch (_) {}

        let settled = false;
        const finish = (res) => {
          if (!settled) { settled = true; resolve(res); }
        };

        this._active = true;
        this._vtsStatusText = `Connecting ws://127.0.0.1:${port}...`;
        this._setStatus("connecting", {
          source: "vtube_studio",
          backend: "vtube_studio",
          badgeText: "VTube Studio • Connecting",
          message: `Connecting to VTube Studio API on port ${port}...`,
        }, true);

        let ws = null;
        try {
          ws = new WebSocket(`ws://127.0.0.1:${port}`);
        } catch (err) {
          this._vtsStatusText = `Connect failed: ${err.message || err}`;
          finish({ ok: false, error: this._vtsStatusText });
          return;
        }
        this._vtsWs = ws;
        let msgSeq = 1;
        const sendVts = (messageType, data) => {
          if (!ws || ws.readyState !== 1) return;
          ws.send(JSON.stringify({
            apiName: "VTubeStudioPublicAPI",
            apiVersion: "1.0",
            requestID: `l2d_${msgSeq++}`,
            messageType,
            data: data || {},
          }));
        };

        const startPolling = () => {
          this._vtsAuth = true;
          this._vtsStatusText = `Live (ws://127.0.0.1:${port})`;
          this._setStatus("tracking", {
            source: "vtube_studio",
            backend: "vtube_studio",
            badgeText: "VTube Studio API",
            fps: 60,
            hasVideo: false,
            hasBlink: true,
            calibrated: false,
            message: `Connected to VTube Studio (port ${port}) — streaming live face tracking!`,
          }, true);
          finish({ ok: true, port });
          if (this._vtsPollTimer) clearInterval(this._vtsPollTimer);
          this._vtsPollTimer = setInterval(() => {
            if (!this._vtsConnected || !this._vtsAuth || this._vtsPending) return;
            this._vtsPending = true;
            sendVts("InputParameterListRequest", {});
          }, 18);
        };

        ws.onopen = () => {
          if (this._vtsWs !== ws) return;
          this._vtsConnected = true;
          this._vtsStatusText = cachedToken ? "Authenticating..." : "Click Allow in VTube Studio...";
          if (cachedToken) {
            sendVts("AuthenticationRequest", {
              pluginName: "Live2dMaker Studio",
              pluginDeveloper: "Live2dMaker",
              authenticationToken: cachedToken,
            });
          } else {
            this._setStatus("connecting", {
              source: "vtube_studio",
              backend: "vtube_studio",
              badgeText: "VTS • Click Allow",
              message: "Click 'Allow' in the VTube Studio plugin permission popup.",
            }, true);
            sendVts("AuthenticationTokenRequest", {
              pluginName: "Live2dMaker Studio",
              pluginDeveloper: "Live2dMaker",
            });
          }
        };

        ws.onmessage = (ev) => {
          if (this._vtsWs !== ws) return;
          let msg = null;
          try { msg = JSON.parse(ev.data); } catch (_) { return; }
          if (!msg || !msg.messageType) return;

          if (msg.messageType === "AuthenticationTokenResponse") {
            const tok = msg.data && msg.data.authenticationToken;
            if (tok) {
              cachedToken = tok;
              try { localStorage.setItem(tokenKey, tok); } catch (_) {}
              sendVts("AuthenticationRequest", {
                pluginName: "Live2dMaker Studio",
                pluginDeveloper: "Live2dMaker",
                authenticationToken: tok,
              });
            } else {
              this._vtsStatusText = "Permission denied in VTube Studio";
              this.disconnectVTubeStudio({ silent: true });
              finish({ ok: false, error: this._vtsStatusText });
            }
          } else if (msg.messageType === "AuthenticationResponse") {
            if (msg.data && msg.data.authenticated) {
              startPolling();
            } else if (cachedToken) {
              // Stale cached token -> request fresh token once
              cachedToken = "";
              try { localStorage.removeItem(tokenKey); } catch (_) {}
              sendVts("AuthenticationTokenRequest", {
                pluginName: "Live2dMaker Studio",
                pluginDeveloper: "Live2dMaker",
              });
            } else {
              this._vtsStatusText = (msg.data && msg.data.reason) || "VTS Auth failed";
              this.disconnectVTubeStudio({ silent: true });
              finish({ ok: false, error: this._vtsStatusText });
            }
          } else if (msg.messageType === "InputParameterListResponse") {
            this._vtsPending = false;
            const list = (msg.data && msg.data.defaultParameters) || [];
            const custom = (msg.data && msg.data.customParameters) || [];
            const pmap = {};
            for (const item of list) if (item && item.name) pmap[item.name] = Number(item.value);
            for (const item of custom) if (item && item.name) pmap[item.name] = Number(item.value);

            const faceFound = pmap.FaceFound !== undefined ? (pmap.FaceFound > 0.5) : true;
            const rawX = Number.isFinite(pmap.FaceAngleX) ? pmap.FaceAngleX : 0;
            const rawY = Number.isFinite(pmap.FaceAngleY) ? pmap.FaceAngleY : 0;
            const rawZ = Number.isFinite(pmap.FaceAngleZ) ? pmap.FaceAngleZ : 0;
            const posX = Number.isFinite(pmap.FacePositionX) ? pmap.FacePositionX : 0;
            const posY = Number.isFinite(pmap.FacePositionY) ? pmap.FacePositionY : 0;

            if (faceFound && !this._vtsBaseline) {
              this._vtsBaseline = { x: rawX, y: rawY, z: rawZ, px: posX, py: posY };
            }
            const b = this._vtsBaseline || { x: 0, y: 0, z: 0, px: 0, py: 0 };
            const ax = clamp(rawX - b.x, -30, 30);
            const ay = clamp(rawY - b.y, -30, 30);
            const az = clamp(rawZ - b.z, -30, 30);
            const eyeL = Number.isFinite(pmap.EyeOpenLeft) ? clamp(pmap.EyeOpenLeft, 0, 1.15) : 1.0;
            const eyeR = Number.isFinite(pmap.EyeOpenRight) ? clamp(pmap.EyeOpenRight, 0, 1.15) : 1.0;
            const gX = Number.isFinite(pmap.EyeRightX) ? pmap.EyeRightX : (Number.isFinite(pmap.EyeLeftX) ? pmap.EyeLeftX : 0);
            const gY = Number.isFinite(pmap.EyeRightY) ? pmap.EyeRightY : (Number.isFinite(pmap.EyeLeftY) ? pmap.EyeLeftY : 0);
            const mOpen = Number.isFinite(pmap.MouthOpen) ? clamp(pmap.MouthOpen, 0, 1) : 0;
            const mSmile = Number.isFinite(pmap.MouthSmile) ? clamp(pmap.MouthSmile, 0, 1) : 0.2;
            const browY = Number.isFinite(pmap.Brows) ? clamp((pmap.Brows - 0.5) * 2.0, -1, 1) : 0;
            const mX = Number.isFinite(pmap.MouthX) ? clamp(pmap.MouthX, -1, 1) : 0;
            const cPuff = Number.isFinite(pmap.CheekPuff) ? clamp(pmap.CheekPuff, 0, 1) : 0;
            const mPuck = Number.isFinite(pmap.MouthPucker) ? clamp(pmap.MouthPucker, 0, 1) : 0;
            const hasV = Number.isFinite(pmap.VoiceA) || Number.isFinite(pmap.VoiceI) || Number.isFinite(pmap.VoiceU);
            const frame = {
              detected: faceFound,
              source: "vtube_studio",
              backend: "vtube_studio",
              angleX: ax,
              angleY: ay,
              angleZ: az,
              bodyX: clamp((posX - b.px) * 1.1 + ax * 0.25, -10, 10),
              bodyY: clamp((posY - b.py) * 0.9 + ay * 0.16, -10, 10),
              bodyZ: clamp(az * 0.28, -10, 10),
              eyeL,
              eyeR,
              smile: mSmile,
              gazeX: clamp(gX, -1, 1),
              gazeY: clamp(gY, -1, 1),
              mouthOpen: mOpen,
              mouthForm: clamp(mSmile * 2.0 - 0.5, -1, 1),
              mouthX: mX,
              mouthPucker: mPuck,
              cheekPuff: cPuff,
              browY,
              hasBlink: true,
              hasVideo: false,
              calibrated: !!this._vtsBaseline,
              fps: 60,
            };
            if (hasV) {
              frame.vowelA = clamp(pmap.VoiceA || 0, 0, 1);
              frame.vowelI = clamp(pmap.VoiceI || 0, 0, 1);
              frame.vowelU = clamp(pmap.VoiceU || 0, 0, 1);
              frame.vowelE = clamp(pmap.VoiceE || 0, 0, 1);
              frame.vowelO = clamp(pmap.VoiceO || 0, 0, 1);
            }
            if (typeof this._opts.onFrame === "function") {
              this._opts.onFrame(frame);
            }
          } else if (msg.messageType === "APIError") {
            this._vtsPending = false;
            const errMsg = (msg.data && msg.data.message) || "VTube Studio API error";
            if (!this._vtsAuth) {
              this._vtsStatusText = errMsg;
              this.disconnectVTubeStudio({ silent: true });
              finish({ ok: false, error: errMsg });
            }
          }
        };

        ws.onerror = () => {
          if (this._vtsWs !== ws) return;
          this._vtsStatusText = `Could not connect to VTube Studio on port ${port} (enable Plugin API in VTS Settings)`;
          this.disconnectVTubeStudio({ silent: true });
          this._setStatus("error", {
            source: "vtube_studio",
            badgeText: "VTS Offline",
            message: this._vtsStatusText,
          }, true);
          finish({ ok: false, error: this._vtsStatusText });
        };

        ws.onclose = () => {
          if (this._vtsWs === ws) {
            this.disconnectVTubeStudio({ silent: true });
          }
          finish({ ok: false, error: this._vtsStatusText || "VTS closed" });
        };
      }));
    }

    async start(options) {
      await this.stop();
      this._opts = Object.assign({}, options || {});
      if (this._opts.projectDir) this._projectDir = this._opts.projectDir;
      if (this._opts.port) this._port = Number(this._opts.port);
      this._serverBase = this._resolveServerBase(this._opts);
      this._drawVideo = !!this._opts.drawVideo;
      this._overlayCanvas = this._opts.overlayCanvas || null;
      this._overlayCtx = this._overlayCanvas ? this._overlayCanvas.getContext("2d") : null;
      this._active = true;

      const preferServer = this._opts.preferServer !== false;
      const serverOnly = !!this._opts.serverOnly;

      this._setStatus(
        "connecting",
        {
          badgeText: "Connecting...",
          message: serverOnly
            ? "Connecting to local Live2D Studio server..."
            : "Checking local MediaPipe server and webcam...",
        },
        true
      );

      // Step 1: Probe & start Local Studio Server (MediaPipe Tasks / OpenCV)
      if (preferServer || serverOnly) {
        const probe = await this.checkLocalServer(this._serverBase);
        if (!this._active) return this.getStatus();

        if (probe.reachable) {
          const started = await this._startServerStream();
          if (started) return this.getStatus();
          // If server is reachable but reported a hard error (e.g. no_webcam), stop here with exact reason
          if (this._status.state === "no_camera" || this._status.state === "error") {
            return this.getStatus();
          }
        } else if (serverOnly) {
          this._active = false;
          return this._setStatus(
            "blocked",
            {
              badgeText: "Server Offline",
              reasonCode: "server_unreachable",
              message: `Could not reach local Studio server at ${this._serverBase || "this origin"}.`,
            },
            true
          );
        }
      }

      if (!this._active) return this.getStatus();

      // Step 2: Browser getUserMedia fallback with upgraded client-side tracker
      return this._startBrowserCamera();
    }

    async _startServerStream() {
      const base = this._serverBase;
      let startData = null;
      try {
        const resp = await fetchWithTimeout(
          `${base}/api/camera/start`,
          { method: "POST", mode: "cors" },
          4000
        );
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        startData = await resp.json();
      } catch (err) {
        this._active = false;
        this._setStatus(
          "error",
          {
            badgeText: "Server Error",
            reasonCode: "server_error",
            message: `Local server failed to start camera (${(err && err.message) || "error"}).`,
          },
          true
        );
        return false;
      }

      if (!this._active) return false;

      if (!startData.running && !startData.starting) {
        this._active = false;
        const isNoCam = startData.error_code === "no_webcam";
        this._setStatus(
          isNoCam ? "no_camera" : "error",
          {
            source: "server",
            backend: startData.backend || "none",
            badgeText: isNoCam ? "No Webcam" : "Tracker Error",
            reasonCode: startData.error_code || "server_error",
            message: startData.error || "Local camera server could not open webcam.",
            guidanceDetail: startData.error || undefined,
          },
          true
        );
        return false;
      }

      this._usingServer = true;
      const backend = startData.backend || "mediapipe_tasks";
      const badge = prettyBackendName(backend, "server");
      this._startServerPipLoop(base);
      this._setStatus(
        "searching",
        {
          source: "server",
          backend,
          badgeText: `${badge} • Searching`,
          hasVideo: true,
          hasBlink: true,
          calibrated: !!startData.calibrated,
          message: `Connected to local ${badge} tracker. Look at the camera...`,
        },
        true
      );

      const es = new EventSource(`${base}/api/camera/stream`);
      this._es = es;

      es.onmessage = (ev) => {
        if (!this._active || this._es !== es) return;
        let d = null;
        try {
          d = JSON.parse(ev.data);
        } catch (_) {
          return;
        }

        if (d.error && d.running === false) {
          const isNoCam = d.error_code === "no_webcam";
          es.close();
          this._es = null;
          this._active = false;
          this._usingServer = false;
          this._setStatus(
            isNoCam ? "no_camera" : "error",
            {
              source: "server",
              backend: d.backend || backend,
              badgeText: isNoCam ? "No Webcam" : "Tracker Error",
              reasonCode: d.error_code || "server_error",
              message: d.error,
              guidanceDetail: d.error,
            },
            true
          );
          return;
        }

        const curBackend = d.backend || backend;
        const curBadge = prettyBackendName(curBackend, "server");
        const detected = !!d.detected;
        const fps = Number(d.fps || 0);
        const hasBlink = d.hasBlink !== false;

        let vowelA = 0;
        let vowelI = 0;
        let vowelU = 0;
        let vowelE = 0;
        let vowelO = 0;
        let activeVowel = "";
        if (detected) {
          const hasExplicitVowels =
            d.vowelA !== undefined ||
            d.vowelI !== undefined ||
            d.vowelU !== undefined ||
            d.vowelE !== undefined ||
            d.vowelO !== undefined;
          if (hasExplicitVowels) {
            vowelA = clamp(Number(d.vowelA || 0), 0, 1);
            vowelI = clamp(Number(d.vowelI || 0), 0, 1);
            vowelU = clamp(Number(d.vowelU || 0), 0, 1);
            vowelE = clamp(Number(d.vowelE || 0), 0, 1);
            vowelO = clamp(Number(d.vowelO || 0), 0, 1);
            activeVowel =
              normalizeActiveVowel(d.activeVowel) ||
              pickActiveVowel(vowelA, vowelI, vowelU, vowelE, vowelO, 0.18);
          } else {
            const derived = classifyVowelsFromMouth(
              Number(d.mouthOpen || 0),
              Number(d.mouthForm || 0),
              Number(d.mouthPucker || 0),
              Number(d.smile || 0)
            );
            vowelA = derived.vowelA;
            vowelI = derived.vowelI;
            vowelU = derived.vowelU;
            vowelE = derived.vowelE;
            vowelO = derived.vowelO;
            activeVowel = derived.activeVowel;
          }
        }

        this._setStatus(detected ? "tracking" : "searching", {
          source: "server",
          backend: curBackend,
          badgeText: detected ? curBadge : `${curBadge} • Searching`,
          fps,
          hasVideo: true,
          hasBlink,
          calibrated: !!d.calibrated,
          activeVowel,
          message: detected
            ? `Live tracking via local ${curBadge} server.`
            : "Waiting for face in camera view...",
        });

        if (typeof this._opts.onFrame === "function") {
          this._opts.onFrame({
            detected,
            source: "server",
            backend: curBackend,
            angleX: Number(d.angleX || 0),
            angleY: Number(d.angleY || 0),
            angleZ: Number(d.angleZ || 0),
            bodyX: d.bodyX !== undefined ? Number(d.bodyX) : undefined,
            bodyY: d.bodyY !== undefined ? Number(d.bodyY) : undefined,
            bodyZ: d.bodyZ !== undefined ? Number(d.bodyZ) : undefined,
            eyeL: d.eyeL !== undefined ? Number(d.eyeL) : 1.0,
            eyeR: d.eyeR !== undefined ? Number(d.eyeR) : 1.0,
            smile: Number(d.smile || 0),
            gazeX: Number(d.gazeX || 0),
            gazeY: Number(d.gazeY || 0),
            mouthOpen: Number(d.mouthOpen || 0),
            mouthForm: Number(d.mouthForm || 0),
            mouthX: Number(d.mouthX || 0),
            mouthPucker: Number(d.mouthPucker || 0),
            cheekPuff: Number(d.cheekPuff || 0),
            browY: Number(d.browY || 0),
            vowelA: Number(vowelA.toFixed(3)),
            vowelI: Number(vowelI.toFixed(3)),
            vowelU: Number(vowelU.toFixed(3)),
            vowelE: Number(vowelE.toFixed(3)),
            vowelO: Number(vowelO.toFixed(3)),
            activeVowel,
            fps,
            calibrated: !!d.calibrated,
            hasBlink,
            hasVideo: true,
          });
        }
      };

      es.onerror = () => {
        if (!this._active || this._es !== es) return;
        es.close();
        this._es = null;
        this._active = false;
        this._usingServer = false;
        this._setStatus(
          "error",
          {
            source: "server",
            backend,
            badgeText: "Disconnected",
            reasonCode: "server_unreachable",
            message: "Lost connection to local Studio tracking server.",
          },
          true
        );
      };

      return true;
    }

    async _startBrowserCamera() {
      const inFrame = isInIframe();
      const policyBlocked = isCameraDisallowedByPolicy();

      if (policyBlocked) {
        this._active = false;
        return this._setStatus(
          "blocked",
          {
            badgeText: "Camera Blocked",
            reasonCode: "iframe_permissions_policy",
            message: "This preview frame blocks webcam access via Permissions-Policy.",
          },
          true
        );
      }

      if (!global.navigator || !global.navigator.mediaDevices || !global.navigator.mediaDevices.getUserMedia) {
        this._active = false;
        const reason = !global.isSecureContext
          ? "insecure_context"
          : inFrame
          ? "iframe_permissions_policy"
          : "no_webcam";
        return this._setStatus(
          "blocked",
          {
            badgeText: "Camera Blocked",
            reasonCode: reason,
            message: inFrame
              ? "Webcam API is unavailable inside this embedded preview iframe."
              : "Browser getUserMedia API is unavailable in this context.",
          },
          true
        );
      }

      let stream = null;
      try {
        stream = await global.navigator.mediaDevices.getUserMedia({
          video: { width: { ideal: 320 }, height: { ideal: 240 }, frameRate: { ideal: 30, max: 30 }, facingMode: "user" },
          audio: false,
        });
      } catch (err) {
        this._active = false;
        const errName = (err && err.name) || "Error";
        const errMsg = (err && err.message) || "";
        let reasonCode = "permission_denied";
        let state = "blocked";
        let badgeText = "Camera Blocked";
        let message = `Browser camera unavailable (${errName}).`;

        if (errName === "NotFoundError" || errName === "DevicesNotFoundError") {
          reasonCode = "no_webcam";
          state = "no_camera";
          badgeText = "No Webcam";
          message = "No webcam device found on this system.";
        } else if (errName === "NotReadableError" || errName === "TrackStartError") {
          reasonCode = "no_webcam";
          state = "no_camera";
          badgeText = "Camera Busy";
          message = "Webcam is already in use by another application.";
        } else if (
          inFrame &&
          (errName === "NotAllowedError" ||
            errName === "SecurityError" ||
            /permissions policy|feature policy|sandbox|disallowed/i.test(errMsg))
        ) {
          reasonCode = "iframe_permissions_policy";
          state = "blocked";
          badgeText = "Camera Blocked";
          message = "Embedded preview iframe blocks direct webcam access.";
        } else if (errName === "NotAllowedError" || errName === "PermissionDeniedError") {
          reasonCode = "permission_denied";
          state = "blocked";
          badgeText = "Permission Denied";
          message = "Camera permission was denied in the browser.";
        }

        return this._setStatus(
          state,
          {
            badgeText,
            reasonCode,
            message,
          },
          true
        );
      }

      if (!this._active) {
        stream.getTracks().forEach((t) => t.stop());
        return this.getStatus();
      }

      this._stream = stream;
      if (this._opts.videoEl) {
        this._videoEl = this._opts.videoEl;
        this._ownedVideo = false;
      } else {
        const v = global.document.createElement("video");
        v.muted = true;
        v.playsInline = true;
        v.autoplay = true;
        v.style.display = "none";
        global.document.body.appendChild(v);
        this._videoEl = v;
        this._ownedVideo = true;
      }

      this._videoEl.srcObject = stream;
      try {
        await this._videoEl.play();
      } catch (_) {}

      if (!this._procCanvas) {
        this._procCanvas = global.document.createElement("canvas");
        this._procCanvas.width = 160;
        this._procCanvas.height = 120;
        this._procCtx = this._procCanvas.getContext("2d", { willReadFrequently: true });
      }

      // Initialize native Chrome/Edge FaceDetector API if supported
      if (!this._faceDetector && !this._faceDetectorFailed && typeof global.FaceDetector === "function") {
        try {
          this._faceDetector = new global.FaceDetector({ fastMode: true, maxDetectedFaces: 1 });
        } catch (_) {
          this._faceDetectorFailed = true;
          this._faceDetector = null;
        }
      }

      this._trk = this._freshTrackerState();
      this._fdLatest = null;
      this._fdBusy = false;

      const initSource = this._faceDetector ? "browser_facedetector" : "browser_adaptive";
      const initBadge = prettyBackendName(initSource, initSource);
      this._setStatus(
        "searching",
        {
          source: initSource,
          backend: initSource,
          badgeText: `${initBadge} • Searching`,
          hasVideo: true,
          hasBlink: true,
          calibrated: false,
          message: "Webcam active. Center your face for automatic calibration.",
        },
        true
      );

      // Kick off non-blocking browser-native MediaPipe 478-landmark + 52 ARKit blendshape loader
      this._initBrowserMediaPipeAsync();

      const loop = () => {
        if (!this._active || !this._stream) return;
        this._processBrowserFrame();
        this._rafId = requestAnimationFrame(loop);
      };
      this._rafId = requestAnimationFrame(loop);
      // In Desktop .exe host mode, keep 30Hz webcam tracking alive even when window is minimized behind a game!
      if (global.__L2D_DESKTOP_HOST__) {
        if (this._bgTrackTimer) clearInterval(this._bgTrackTimer);
        this._bgTrackTimer = setInterval(() => {
          if (!this._active || !this._stream) {
            clearInterval(this._bgTrackTimer);
            this._bgTrackTimer = null;
            return;
          }
          if (typeof document !== "undefined" && document.hidden) {
            this._processBrowserFrame();
          }
        }, 33);
      }
      return this.getStatus();
    }

    _startServerPipLoop(base) {
      this._stopServerPipLoop();
      if (!this._overlayCanvas || !this._overlayCtx) return;
      if (!this._pipImg) this._pipImg = new Image();
      this._pipImg.crossOrigin = "anonymous";
      const tick = () => {
        if (!this._active || !this._usingServer || !this._overlayCanvas || !this._overlayCtx) return;
        if (!this._pipBusy && this._overlayCanvas.offsetParent !== null) {
          this._pipBusy = true;
          const img = this._pipImg;
          img.onload = () => {
            this._pipBusy = false;
            if (!this._active || !this._usingServer || !this._overlayCtx) return;
            this._overlayCtx.clearRect(0, 0, this._overlayCanvas.width, this._overlayCanvas.height);
            this._overlayCtx.drawImage(img, 0, 0, this._overlayCanvas.width, this._overlayCanvas.height);
          };
          img.onerror = () => { this._pipBusy = false; };
          img.src = `${base}/api/camera/frame?t=${Date.now()}`;
        }
        this._pipTimer = setTimeout(tick, 90);
      };
      this._pipTimer = setTimeout(tick, 180);
    }

    _stopServerPipLoop() {
      if (this._pipTimer) {
        clearTimeout(this._pipTimer);
        this._pipTimer = null;
      }
      this._pipBusy = false;
    }

    async _initBrowserMediaPipeAsync() {
      if (this._mpLandmarker || this._mpLoading || this._mpFailed) return;
      this._mpLoading = true;
      try {
        const visionMod = await import("https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/vision_bundle.mjs");
        if (!this._active || !this._stream) { this._mpLoading = false; return; }
        const FilesetResolver = visionMod.FilesetResolver;
        const FaceLandmarker = visionMod.FaceLandmarker;
        if (!FilesetResolver || !FaceLandmarker) throw new Error("MediaPipe Tasks exports missing");
        const fileset = await FilesetResolver.forVisionTasks(
          "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/wasm"
        );
        if (!this._active || !this._stream) { this._mpLoading = false; return; }
        const modelUrl = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task";
        const createWithDelegate = async (delegate) => FaceLandmarker.createFromOptions(fileset, {
          baseOptions: { modelAssetPath: modelUrl, delegate },
          runningMode: "VIDEO",
          numFaces: 1,
          minFaceDetectionConfidence: 0.45,
          minFacePresenceConfidence: 0.45,
          minTrackingConfidence: 0.45,
          outputFaceBlendshapes: true,
          outputFacialTransformationMatrixes: true,
        });
        let lmkr = null;
        // CRITICAL: On Windows ANGLE/D3D11 (even RTX 4080!), MediaPipe Web WASM "GPU" delegate
        // stalls the GPU pipeline via synchronous gl.readPixels (~143ms/frame!), whereas XNNPACK
        // SIMD "CPU" delegate runs all 478 landmarks + 52 ARKit blendshapes in ~6.3ms (22x faster!)
        // with ZERO GPU conflict against WebGL2 Live2D & OBS Studio!
        try { lmkr = await createWithDelegate("CPU"); } catch (_) { lmkr = await createWithDelegate("GPU"); }
        if (!this._active || !this._stream) {
          try { lmkr.close(); } catch (_) {}
          this._mpLoading = false;
          return;
        }
        this._mpLandmarker = lmkr;
        this._mpLastVideoTime = -1;
        this._mpLastDetectMs = 0;
        this._trk.mpBaseline = null;
        this._resetOutFilters();
      } catch (_) {
        this._mpFailed = true;
      } finally {
        this._mpLoading = false;
      }
    }

    _processBrowserMediaPipeFrame(video, now) {
      if (!this._mpLandmarker || video.readyState < 2) return false;
      if (typeof document !== "undefined" && document.hidden && !global.__L2D_DESKTOP_HOST__) return true;
      if (video.currentTime === this._mpLastVideoTime) return true;
      // Cap browser MediaPipe inference to ~30Hz so high-refresh monitors + OBS stay silky smooth & low-CPU!
      if (this._mpLastDetectMs && (now - this._mpLastDetectMs) < 33) return true;
      this._mpLastVideoTime = video.currentTime;
      this._mpLastDetectMs = now;

      let res = null;
      try {
        res = this._mpLandmarker.detectForVideo(video, Math.round(now));
      } catch (_) {
        return false;
      }

      // FPS counter
      this._trk.fpsFrames++;
      if (now - this._trk.fpsT0 >= 500) {
        this._trk.fps = (this._trk.fpsFrames * 1000) / Math.max(1, now - this._trk.fpsT0);
        this._trk.fpsFrames = 0;
        this._trk.fpsT0 = now;
      }
      const fps = Math.round(this._trk.fps || 30);

      if (!res || !res.faceLandmarks || res.faceLandmarks.length === 0) {
        this._trk.lostFrames++;
        if (this._trk.lostFrames > 14) {
          this._drawMediaPipeOverlay(null, null, false);
          this._setStatus("searching", {
            source: "mediapipe_browser",
            backend: "mediapipe_browser",
            badgeText: "Web MediaPipe 478 • Searching",
            fps,
            hasVideo: true,
            hasBlink: true,
            calibrated: !!this._trk.mpBaseline,
            activeVowel: "",
            message: "Searching for face — look toward the camera.",
          });
        }
        return true;
      }

      this._trk.lostFrames = 0;
      const lm = res.faceLandmarks[0];
      const bsMap = {};
      if (res.faceBlendshapes && res.faceBlendshapes[0] && res.faceBlendshapes[0].categories) {
        for (const c of res.faceBlendshapes[0].categories) bsMap[c.categoryName] = c.score;
      }

      const dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
      const nose = lm[1];
      const lCheek = lm[234], rCheek = lm[454];
      const forehead = lm[10], chin = lm[152];
      const lOuter = lm[33], lInner = lm[133];
      const rInner = lm[362], rOuter = lm[263];
      const lTop = lm[159], lBot = lm[145];
      const rTop = lm[386], rBot = lm[374];
      const mTop = lm[13], mBot = lm[14], mLeft = lm[61], mRight = lm[291];
      const faceW = Math.max(dist(lCheek, rCheek), 1e-4);
      const faceH = Math.max(dist(forehead, chin), 1e-4);
      const midX = 0.5 * (lCheek.x + rCheek.x);
      const midY = 0.5 * (forehead.y + chin.y);

      // Video is unmirrored raw webcam -> negate X for natural mirror (then user mirror toggle applies in applyFrameToParams)
      let yaw = clamp(((midX - nose.x) / (faceW * 0.28)) * 30.0, -32, 32);
      let pitch = clamp(((midY - nose.y) / (faceH * 0.22)) * 28.0, -28, 28);
      let roll = clamp((Math.atan2(rOuter.y - lOuter.y, rOuter.x - lOuter.x) * 180) / Math.PI * 1.25, -30, 30);

      if (res.facialTransformationMatrixes && res.facialTransformationMatrixes[0] && res.facialTransformationMatrixes[0].data) {
        const m = res.facialTransformationMatrixes[0].data;
        // Column-major 4x4 matrix from MediaPipe Web
        const r00 = m[0], r10 = m[1], r20 = m[2], r21 = m[6], r22 = m[10];
        const sy = Math.hypot(r00, r10);
        if (sy > 1e-5) {
          const mPitch = Math.atan2(r21, r22) * (180 / Math.PI);
          const mYaw = Math.atan2(-r20, sy) * (180 / Math.PI);
          const mRoll = Math.atan2(r10, r00) * (180 / Math.PI);
          yaw = clamp(0.78 * clamp(mYaw * 1.15, -32, 32) + 0.22 * yaw, -32, 32);
          pitch = clamp(0.78 * clamp(-mPitch * 1.15, -28, 28) + 0.22 * pitch, -28, 28);
          roll = clamp(0.65 * clamp(-mRoll * 1.15, -30, 30) + 0.35 * roll, -30, 30);
        }
      }

      // Eyes (ARKit blendshapes + pitch-compensated EAR)
      const pitchBoost = Math.max(0, -pitch / 30) * 0.032;
      const earL = dist(lTop, lBot) / Math.max(dist(lOuter, lInner), 1e-4);
      const earR = dist(rTop, rBot) / Math.max(dist(rOuter, rInner), 1e-4);
      let eyeL = clamp(((earL + pitchBoost) - 0.145) / 0.175, 0, 1.15);
      let eyeR = clamp(((earR + pitchBoost) - 0.145) / 0.175, 0, 1.15);
      if (bsMap.eyeBlinkLeft !== undefined) {
        // Mirrored selfie: anatomical Left eye is viewer-right (avatar eyeR), Right eye is viewer-left (avatar eyeL)
        eyeL = clamp(0.76 * (1.0 - (bsMap.eyeBlinkRight || 0) * 1.25 + (bsMap.eyeWideRight || 0) * 0.20) + 0.24 * eyeL, 0, 1.15);
        eyeR = clamp(0.76 * (1.0 - (bsMap.eyeBlinkLeft || 0) * 1.25 + (bsMap.eyeWideLeft || 0) * 0.20) + 0.24 * eyeR, 0, 1.15);
      }

      // Mouth & 52 ARKit VBridger vowels — calibrated for natural conversational speech!
      // Inner-lip distance lipH/faceH spans ~0.007 (closed) .. 0.088 (normal wide "AH"),
      // and MediaPipe jawOpen spans ~0.035 (closed) .. 0.48 (normal wide speech).
      const lipH = dist(mTop, mBot);
      const lipW = Math.max(dist(mLeft, mRight), 1e-4);
      const lipAspect = lipH / lipW;
      const mouthW = lipW / faceW;
      const lipRatio = lipH / faceH;
      const bsJaw = bsMap.jawOpen || 0;
      const bsClose = bsMap.mouthClose || 0;
      // Only let mouthClose suppress jawOpen when inner lips are actually near-touching!
      const closeSuppress = lipRatio < 0.014 ? bsClose * 0.55 : bsClose * 0.15;
      const jawOpenNorm = clamp((bsJaw - closeSuppress - 0.030) / 0.44, 0, 1);
      const lmOpenNorm = clamp((lipRatio - 0.008) / 0.082, 0, 1);
      const fusedOpen = clamp(Math.max(jawOpenNorm * 0.92 + lmOpenNorm * 0.18, lmOpenNorm * 0.92), 0, 1);
      // Natural VTuber speech response curve: gentle boost on normal conversation without yawning
      const rawMouthOpen = fusedOpen > 0.01 ? clamp(Math.pow(fusedOpen, 0.76), 0, 1) : 0;

      const bsSmile = 0.5 * ((bsMap.mouthSmileLeft || 0) + (bsMap.mouthSmileRight || 0));
      const bsStretch = 0.5 * ((bsMap.mouthStretchLeft || 0) + (bsMap.mouthStretchRight || 0));
      const bsFrown = 0.5 * ((bsMap.mouthFrownLeft || 0) + (bsMap.mouthFrownRight || 0));
      const bsFunnel = clamp((bsMap.mouthFunnel || 0) * 1.35, 0, 1);
      const bsPucker = clamp((bsMap.mouthPucker || 0) * 1.35, 0, 1);
      const cheekPuff = clamp((bsMap.cheekPuff || 0) * 1.45, 0, 1);
      const mouthX = clamp(((bsMap.mouthRight || 0) - (bsMap.mouthLeft || 0)) * 1.55, -1, 1);

      const browUp = (bsMap.browInnerUp || 0) * 0.65 + 0.25 * ((bsMap.browOuterUpLeft || 0) + (bsMap.browOuterUpRight || 0));
      const browDn = 0.5 * ((bsMap.browDownLeft || 0) + (bsMap.browDownRight || 0));
      const rawBrowY = clamp((browUp - browDn) * 1.55, -1, 1);

      // Gaze from iris landmarks + eyeLook blendshapes
      let gazeX = yaw / 30;
      let gazeY = pitch / 30;
      if (lm.length > 474) {
        const li = lm[468], ri = lm[473];
        const lcx = 0.5 * (lOuter.x + lInner.x), lcy = 0.5 * (lTop.y + lBot.y);
        const rcx = 0.5 * (rOuter.x + rInner.x), rcy = 0.5 * (rTop.y + rBot.y);
        const gxl = (lcx - li.x) / Math.max(dist(lOuter, lInner) * 0.25, 1e-4);
        const gxr = (rcx - ri.x) / Math.max(dist(rOuter, rInner) * 0.25, 1e-4);
        const gyl = (lcy - li.y) / Math.max(dist(lOuter, lInner) * 0.18, 1e-4);
        const gyr = (rcy - ri.y) / Math.max(dist(rOuter, rInner) * 0.18, 1e-4);
        gazeX = clamp(0.5 * (gxl + gxr), -1, 1);
        gazeY = clamp(0.5 * (gyl + gyr), -1, 1);
      }
      const lookX = 0.5 * (((bsMap.eyeLookOutRight || 0) - (bsMap.eyeLookInRight || 0)) + ((bsMap.eyeLookInLeft || 0) - (bsMap.eyeLookOutLeft || 0)));
      const lookY = 0.5 * (((bsMap.eyeLookUpLeft || 0) + (bsMap.eyeLookUpRight || 0)) - ((bsMap.eyeLookDownLeft || 0) + (bsMap.eyeLookDownRight || 0)));
      if (Math.abs(lookX) > 0.02 || Math.abs(lookY) > 0.02) {
        gazeX = clamp(0.6 * lookX * 1.45 + 0.4 * gazeX, -1, 1);
        gazeY = clamp(0.6 * lookY * 1.45 + 0.4 * gazeY, -1, 1);
      }

      // 10-frame multi-channel neutral calibration (includes streamer's own resting mouth width & smile!)
      const headPosX = clamp((0.5 - midX) * 2.0, -1, 1);
      const headPosY = clamp((0.5 - midY) * 2.0, -1, 1);
      if (!this._trk.mpBaseline || this._trk.calibrateRequested) {
        this._trk.mpBaseline = {
          yaw, pitch, roll, browY: rawBrowY,
          mouthOpen: Math.min(rawMouthOpen, 0.08),
          mouthW, smile: Math.min(bsSmile, 0.25),
          headPosX, headPosY, samples: 1,
        };
        this._trk.calibrateRequested = false;
      } else if (this._trk.mpBaseline.samples < 10) {
        const b = this._trk.mpBaseline;
        const w = 1 / (b.samples + 1);
        b.yaw = lerp(b.yaw, yaw, w);
        b.pitch = lerp(b.pitch, pitch, w);
        b.roll = lerp(b.roll, roll, w);
        b.browY = lerp(b.browY, rawBrowY, w);
        b.mouthOpen = Math.min(b.mouthOpen, rawMouthOpen);
        b.mouthW = lerp(b.mouthW, mouthW, w);
        b.smile = Math.min(b.smile, bsSmile);
        b.headPosX = lerp(b.headPosX, headPosX, w);
        b.headPosY = lerp(b.headPosY, headPosY, w);
        b.samples++;
      }

      const b = this._trk.mpBaseline;
      const calX = clamp(yaw - b.yaw, -32, 32);
      const calY = clamp(pitch - b.pitch, -28, 28);
      const calZ = clamp(roll - b.roll, -30, 30);
      const calBrow = clamp(rawBrowY - b.browY * 0.65, -1, 1);
      const calOpen = rawMouthOpen > 0.025
        ? clamp((rawMouthOpen - b.mouthOpen * 0.65) / Math.max(1 - b.mouthOpen * 0.65, 0.72), 0, 1)
        : 0;
      // Smile & width computed RELATIVE to streamer's own calibrated resting mouth (zero resting frown!)
      const relW = (mouthW - (b.mouthW || 0.31)) / 0.11;
      const relSmile = clamp((bsSmile - (b.smile || 0) * 0.5) * 1.45, 0, 1);
      const smile = clamp(Math.max(relSmile, clamp(relW * 0.75, 0, 1)), 0, 1);
      const mouthForm = clamp(0.10 + (relSmile - bsFrown * 1.25) * 1.15 + clamp(relW, -0.8, 0.8) * 0.28, -1, 1);
      const mouthPucker = clamp(Math.max(bsPucker, clamp(-relW * 0.65, 0, 1) * 0.55), 0, 1);

      // Clean mouthOpen-gated vowel classification using anatomical openness (keeps I vs E & U vs O razor-sharp!)
      const lmVOpen = clamp((lipRatio - 0.012) / 0.145, 0, 1);
      const vOpenAnat = clamp(0.65 * clamp(bsJaw - closeSuppress * 0.5, 0, 1) + 0.35 * lmVOpen, 0, 1);
      const vWidth = clamp(0.50 + relW * 0.45 + (Math.max(bsStretch, relSmile) - Math.max(bsPucker, bsFunnel * 0.7)) * 0.30, 0, 1);
      const vowels = calOpen > 0.06
        ? classifyVowelsFromFeatures({
            openAmt: vOpenAnat,
            widthAmt: vWidth,
            aspect: lipAspect,
            pucker: bsPucker,
            funnel: bsFunnel,
            stretch: clamp(Math.max(bsStretch * 1.30, relSmile * 1.10), 0, 1),
          })
        : { vowelA: 0, vowelI: 0, vowelU: 0, vowelE: 0, vowelO: 0, activeVowel: "" };
      const bodyX = clamp((headPosX - b.headPosX) * 14.0 + calX * 0.24, -10, 10);
      const bodyY = clamp((headPosY - b.headPosY) * 10.0 + calY * 0.15, -10, 10);
      const bodyZ = clamp(calZ * 0.26 - (headPosX - b.headPosX) * 6.0, -10, 10);

      this._drawMediaPipeOverlay(lm, { eyeL, eyeR, mouthOpen: calOpen, activeVowel: vowels.activeVowel }, true);

      this._setStatus("tracking", {
        source: "mediapipe_browser",
        backend: "mediapipe_browser",
        badgeText: "Web MediaPipe 478",
        fps,
        hasVideo: true,
        hasBlink: true,
        calibrated: b.samples >= 1,
        activeVowel: vowels.activeVowel,
        message: "Live 478-landmark + 52 ARKit blendshape tracking in browser.",
      });

      if (typeof this._opts.onFrame === "function") {
        this._opts.onFrame({
          detected: true,
          source: "mediapipe_browser",
          backend: "mediapipe_browser",
          angleX: Number(calX.toFixed(2)),
          angleY: Number(calY.toFixed(2)),
          angleZ: Number(calZ.toFixed(2)),
          bodyX: Number(bodyX.toFixed(2)),
          bodyY: Number(bodyY.toFixed(2)),
          bodyZ: Number(bodyZ.toFixed(2)),
          eyeL: Number(eyeL.toFixed(3)),
          eyeR: Number(eyeR.toFixed(3)),
          smile: Number(smile.toFixed(3)),
          gazeX: Number(gazeX.toFixed(3)),
          gazeY: Number(gazeY.toFixed(3)),
          mouthOpen: Number(calOpen.toFixed(3)),
          mouthForm: Number(mouthForm.toFixed(3)),
          mouthX: Number(mouthX.toFixed(3)),
          mouthPucker: Number(mouthPucker.toFixed(3)),
          cheekPuff: Number(cheekPuff.toFixed(3)),
          browY: Number(calBrow.toFixed(3)),
          vowelA: Number(vowels.vowelA.toFixed(3)),
          vowelI: Number(vowels.vowelI.toFixed(3)),
          vowelU: Number(vowels.vowelU.toFixed(3)),
          vowelE: Number(vowels.vowelE.toFixed(3)),
          vowelO: Number(vowels.vowelO.toFixed(3)),
          activeVowel: vowels.activeVowel,
          fps,
          calibrated: b.samples >= 1,
          hasBlink: true,
          hasVideo: true,
        });
      }
      return true;
    }

    _drawMediaPipeOverlay(lm, dbg, detected) {
      if (!this._overlayCanvas || !this._overlayCtx) return;
      if (this._overlayCanvas.offsetParent === null) return;
      const octx = this._overlayCtx;
      const ow = this._overlayCanvas.width || 176;
      const oh = this._overlayCanvas.height || 132;
      octx.clearRect(0, 0, ow, oh);
      if (!detected || !lm) return;

      // Mirror X to match scale-x-[-1] self-view <video>
      const px = (i) => (1.0 - lm[i].x) * ow;
      const py = (i) => lm[i].y * oh;

      octx.save();
      // Face oval ring
      const oval = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148, 176, 149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109];
      octx.strokeStyle = "rgba(52, 211, 153, 0.72)";
      octx.lineWidth = 1.1;
      octx.beginPath();
      for (let i = 0; i < oval.length; i++) {
        const x = px(oval[i]), y = py(oval[i]);
        if (i === 0) octx.moveTo(x, y); else octx.lineTo(x, y);
      }
      octx.closePath();
      octx.stroke();

      // Iris dots & mouth lip points
      if (lm.length > 474) {
        for (const [idx, openV] of [[473, dbg.eyeL], [468, dbg.eyeR]]) {
          octx.fillStyle = openV > 0.35 ? "#38bdf8" : "#fb7185";
          octx.beginPath();
          octx.arc(px(idx), py(idx), 2.6, 0, Math.PI * 2);
          octx.fill();
        }
      }
      const lips = [61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291, 375, 321, 405, 314, 17, 84, 181, 91, 146];
      octx.strokeStyle = "rgba(244, 114, 182, 0.88)";
      octx.lineWidth = 1.2;
      octx.beginPath();
      for (let i = 0; i < lips.length; i++) {
        const x = px(lips[i]), y = py(lips[i]);
        if (i === 0) octx.moveTo(x, y); else octx.lineTo(x, y);
      }
      octx.closePath();
      octx.stroke();

      if (dbg && dbg.activeVowel) {
        octx.font = "700 11px ui-monospace, monospace";
        octx.fillStyle = "#f9a8d4";
        octx.fillText(dbg.activeVowel, px(291) + 5, py(291) + 4);
      }
      octx.restore();
    }

    _triggerFaceDetectorAsync(cw, ch) {
      if (!this._faceDetector || this._faceDetectorFailed || this._fdBusy) return;
      const now = performance.now();
      if (now - this._fdLastTs < 45) return; // ~22 Hz FaceDetector updates, interpolated smoothly at 60Hz
      this._fdBusy = true;
      this._fdLastTs = now;
      this._faceDetector
        .detect(this._procCanvas)
        .then((faces) => {
          this._fdBusy = false;
          if (!this._active) return;
          if (faces && faces.length > 0) {
            const f = faces[0];
            const bb = f.boundingBox;
            if (bb && bb.width > 16 && bb.height > 16) {
              let leftEye = null;
              let rightEye = null;
              let mouthPt = null;
              if (Array.isArray(f.landmarks)) {
                const eyes = [];
                for (const lm of f.landmarks) {
                  if (lm.type === "eye" && lm.locations && lm.locations.length) {
                    const pt = lm.locations[0];
                    eyes.push({ x: pt.x, y: pt.y });
                  } else if (lm.type === "mouth" && lm.locations && lm.locations.length) {
                    mouthPt = { x: lm.locations[0].x, y: lm.locations[0].y };
                  }
                }
                if (eyes.length >= 2) {
                  eyes.sort((a, b) => a.x - b.x);
                  leftEye = eyes[0];
                  rightEye = eyes[eyes.length - 1];
                }
              }
              this._fdLatest = {
                ts: performance.now(),
                cx: clamp(bb.x + bb.width * 0.5, 10, cw - 10),
                cy: clamp(bb.y + bb.height * 0.5, 10, ch - 10),
                w: clamp(bb.width, 24, cw * 0.85),
                h: clamp(bb.height, 28, ch * 0.90),
                leftEye,
                rightEye,
                mouthPt,
              };
            }
          }
        })
        .catch(() => {
          this._fdBusy = false;
          this._faceDetectorFailed = true;
          this._faceDetector = null;
        });
    }

    _locateFaceAdaptive(imgData, cw, ch) {
      // Lighting-adaptive face-tone + center/continuity-weighted integral peak finder
      // Immune to stray warm walls/hands because it maximizes compact head-window density!
      const prev = this._trk.box;
      const priorX = prev ? prev.cx : cw * 0.5;
      const priorY = prev ? prev.cy : ch * 0.46;

      // 1. Compute average scene luma to adapt threshold for dark/bright rooms
      let sceneLuma = 0;
      let sceneN = 0;
      for (let y = 8; y < ch - 8; y += 6) {
        for (let x = 8; x < cw - 8; x += 6) {
          const i = (y * cw + x) * 4;
          sceneLuma += 0.299 * imgData[i] + 0.587 * imgData[i + 1] + 0.114 * imgData[i + 2];
          sceneN++;
        }
      }
      const meanScene = sceneN > 0 ? sceneLuma / sceneN : 110;
      const minLuma = clamp(meanScene * 0.34, 28, 68);

      // 2. Build downsampled 40x30 face-skin probability + edge grid (4x4 cells)
      const gw = 40;
      const gh = 30;
      const grid = new Float32Array(gw * gh);
      let totalScore = 0;

      for (let gy = 1; gy < gh - 1; gy++) {
        const py = gy * 4 + 2;
        for (let gx = 2; gx < gw - 2; gx++) {
          const px = gx * 4 + 2;
          const idx = (py * cw + px) * 4;
          const r = imgData[idx];
          const g = imgData[idx + 1];
          const b = imgData[idx + 2];
          const luma = 0.299 * r + 0.587 * g + 0.114 * b;
          if (luma < minLuma) continue;

          const cb = 128 - 0.168736 * r - 0.331264 * g + 0.5 * b;
          const cr = 128 + 0.5 * r - 0.418688 * g - 0.081312 * b;
          // Broadened soft Gaussian skin likelihood in YCbCr (covers warm/cool light & diverse tones)
          const dCb = (cb - 103.0) / 24.0;
          const dCr = (cr - 152.0) / 22.0;
          const skinDist2 = dCb * dCb + dCr * dCr;
          if (skinDist2 > 2.6) continue;

          let w = Math.exp(-skinDist2 * 0.85);
          // Slight redness-over-blue guard (rejects bright cyan/blue monitor backgrounds)
          if (r + 12 < b) w *= 0.2;

          // Center / temporal continuity prior
          const dxp = (px - priorX) / (cw * 0.42);
          const dyp = (py - priorY) / (ch * 0.42);
          const prior = prev
            ? 0.45 + 0.55 * Math.exp(-(dxp * dxp + dyp * dyp) * 1.3)
            : 0.40 + 0.60 * Math.exp(-(dxp * dxp + dyp * dyp) * 0.9);
          const s = w * prior;
          grid[gy * gw + gx] = s;
          totalScore += s;
        }
      }

      if (totalScore < 8.5) return null;

      // 3. Sliding compact head window over 40x30 grid to find strongest face peak (rejects background patches)
      const scales = [
        [9, 12],  // ~36x48 px face (far)
        [13, 16], // ~52x64 px face (medium)
        [17, 21], // ~68x84 px face (close)
      ];
      let bestScore = -1;
      let bestRect = null;

      for (let si = 0; si < scales.length; si++) {
        const rw = scales[si][0];
        const rh = scales[si][1];
        const area = rw * rh;
        for (let gy = 1; gy <= gh - rh - 1; gy += 2) {
          for (let gx = 2; gx <= gw - rw - 2; gx += 2) {
            let sum = 0;
            for (let y = gy; y < gy + rh; y++) {
              const row = y * gw;
              for (let x = gx; x < gx + rw; x++) {
                sum += grid[row + x];
              }
            }
            const density = sum / area;
            // Reward high fill density inside window + balanced scale preference
            const score = sum * (0.45 + density * 1.15);
            if (score > bestScore && density > 0.16) {
              bestScore = score;
              bestRect = { gx, gy, rw, rh };
            }
          }
        }
      }

      if (!bestRect) return null;

      // 4. Refine weighted centroid inside the winning face window
      let wx = 0;
      let wy = 0;
      let ws = 0;
      for (let y = bestRect.gy; y < bestRect.gy + bestRect.rh; y++) {
        for (let x = bestRect.gx; x < bestRect.gx + bestRect.rw; x++) {
          const v = grid[y * gw + x];
          if (v > 0.05) {
            wx += (x * 4 + 2) * v;
            wy += (y * 4 + 2) * v;
            ws += v;
          }
        }
      }
      if (ws < 4.0) return null;

      return {
        cx: wx / ws,
        cy: wy / ws,
        w: bestRect.rw * 4,
        h: bestRect.rh * 4,
      };
    }

    _processBrowserFrame() {
      const video = this._videoEl;
      if (!video || video.readyState < 2) return;
      const now = performance.now();

      // Prefer Browser-Native MediaPipe 478-landmark + 52 ARKit Blendshapes once initialized!
      if (this._mpLandmarker && this._processBrowserMediaPipeFrame(video, now)) {
        return;
      }

      const cw = 160;
      const ch = 120;
      const ctx = this._procCtx;

      ctx.save();
      ctx.scale(-1, 1);
      ctx.drawImage(video, -cw, 0, cw, ch);
      ctx.restore();

      const imgData = ctx.getImageData(0, 0, cw, ch).data;

      // Kick async FaceDetector if available
      if (this._faceDetector) this._triggerFaceDetectorAsync(cw, ch);

      let rawBox = null;
      let usedFaceDetector = false;

      if (this._fdLatest && now - this._fdLatest.ts < 350) {
        rawBox = this._fdLatest;
        usedFaceDetector = true;
      } else {
        rawBox = this._locateFaceAdaptive(imgData, cw, ch);
      }

      // FPS counter
      this._trk.fpsFrames++;
      if (now - this._trk.fpsT0 >= 500) {
        this._trk.fps = (this._trk.fpsFrames * 1000) / Math.max(1, now - this._trk.fpsT0);
        this._trk.fpsFrames = 0;
        this._trk.fpsT0 = now;
      }

      const sourceName = usedFaceDetector ? "browser_facedetector" : "browser_adaptive";
      const badge = prettyBackendName(sourceName, sourceName);

      if (!rawBox) {
        this._trk.lostFrames++;
        if (this._trk.lostFrames > 18) {
          this._trk.box = null;
          this._drawOverlay(cw, ch, null, null, false);
          this._setStatus("searching", {
            source: sourceName,
            backend: sourceName,
            badgeText: `${badge} • Searching`,
            fps: Math.round(this._trk.fps),
            hasVideo: true,
            hasBlink: true,
            calibrated: !!this._trk.baseline,
            activeVowel: "",
            message: "Searching for face — ensure good front lighting.",
          });
          if (typeof this._opts.onFrame === "function") {
            this._opts.onFrame({
              detected: false,
              source: sourceName,
              backend: sourceName,
              angleX: 0,
              angleY: 0,
              angleZ: 0,
              eyeL: 1,
              eyeR: 1,
              smile: 0,
              gazeX: 0,
              gazeY: 0,
              mouthOpen: 0,
              mouthForm: 0,
              mouthX: 0,
              mouthPucker: 0,
              cheekPuff: 0,
              browY: 0,
              vowelA: 0,
              vowelI: 0,
              vowelU: 0,
              vowelE: 0,
              vowelO: 0,
              activeVowel: "",
              fps: Math.round(this._trk.fps),
              calibrated: !!this._trk.baseline,
              hasBlink: true,
              hasVideo: true,
            });
          }
        }
        return;
      }

      this._trk.lostFrames = 0;

      // Adaptive EMA box smoothing (fast when moving, steady when still)
      if (!this._trk.box) {
        this._trk.box = { cx: rawBox.cx, cy: rawBox.cy, w: rawBox.w, h: rawBox.h };
      } else {
        const move = Math.hypot(rawBox.cx - this._trk.box.cx, rawBox.cy - this._trk.box.cy);
        const posAlpha = clamp(0.28 + move * 0.035, 0.28, 0.68);
        this._trk.box.cx = lerp(this._trk.box.cx, rawBox.cx, posAlpha);
        this._trk.box.cy = lerp(this._trk.box.cy, rawBox.cy, posAlpha);
        this._trk.box.w = lerp(this._trk.box.w, rawBox.w, 0.16);
        this._trk.box.h = lerp(this._trk.box.h, rawBox.h, 0.16);
      }

      const box = this._trk.box;
      const fx0 = Math.max(0, Math.round(box.cx - box.w * 0.5));
      const fy0 = Math.max(0, Math.round(box.cy - box.h * 0.5));
      const fw = Math.max(24, box.w);
      const fh = Math.max(28, box.h);

      // Measure cheek reference luminance, L/R eye dark valleys (for roll + blinks), and mouth cavity contrast
      const lumaAt = (x, y) => {
        const ix = clamp(x | 0, 0, cw - 1);
        const iy = clamp(y | 0, 0, ch - 1);
        const i = (iy * cw + ix) * 4;
        return 0.299 * imgData[i] + 0.587 * imgData[i + 1] + 0.114 * imgData[i + 2];
      };

      // Mid-cheek / nose-bridge reference brightness
      let cheekSum = 0;
      let cheekN = 0;
      const chY0 = Math.max(0, Math.round(fy0 + fh * 0.44));
      const chY1 = Math.min(ch - 1, Math.round(fy0 + fh * 0.58));
      const chX0 = Math.max(0, Math.round(fx0 + fw * 0.20));
      const chX1 = Math.min(cw - 1, Math.round(fx0 + fw * 0.80));
      for (let y = chY0; y <= chY1; y += 2) {
        for (let x = chX0; x <= chX1; x += 2) {
          cheekSum += lumaAt(x, y);
          cheekN++;
        }
      }
      const cheekRef = cheekN > 0 ? cheekSum / cheekN : 135;

      // Left & Right eye-band dark-valley centroids + contrast
      const measureEyeBand = (xStartFrac, xEndFrac, hintPt) => {
        const ex0 = Math.max(0, Math.round(fx0 + fw * xStartFrac));
        const ex1 = Math.min(cw - 1, Math.round(fx0 + fw * xEndFrac));
        const ey0 = Math.max(0, Math.round(fy0 + fh * 0.23));
        const ey1 = Math.min(ch - 1, Math.round(fy0 + fh * 0.44));
        let darkW = 0;
        let wx = 0;
        let wy = 0;
        let minL = 255;
        let sumL = 0;
        let cnt = 0;
        for (let y = ey0; y <= ey1; y++) {
          for (let x = ex0; x <= ex1; x++) {
            const L = lumaAt(x, y);
            sumL += L;
            cnt++;
            if (L < minL) minL = L;
            const d = Math.max(0, cheekRef - L - 6);
            if (d > 0) {
              const dw = d * d;
              darkW += dw;
              wx += x * dw;
              wy += y * dw;
            }
          }
        }
        const avgL = cnt > 0 ? sumL / cnt : cheekRef;
        // Blend mean contrast & darkest iris core contrast
        const contrast = clamp(
          ((cheekRef - avgL) * 0.55 + (cheekRef - minL) * 0.45) / Math.max(cheekRef, 36),
          0,
          1
        );
        const cx = hintPt ? hintPt.x : darkW > 1 ? wx / darkW : (ex0 + ex1) * 0.5;
        const cy = hintPt ? hintPt.y : darkW > 1 ? wy / darkW : (ey0 + ey1) * 0.5;
        return { cx, cy, contrast };
      };

      const eyeLBand = measureEyeBand(0.16, 0.46, usedFaceDetector ? rawBox.leftEye : null);
      const eyeRBand = measureEyeBand(0.54, 0.84, usedFaceDetector ? rawBox.rightEye : null);

      let rawRoll = 0;
      const eyeDx = eyeRBand.cx - eyeLBand.cx;
      if (eyeDx > fw * 0.20) {
        rawRoll = clamp((-Math.atan2(eyeRBand.cy - eyeLBand.cy, eyeDx) * 180) / Math.PI * 1.25, -28, 28);
      }

      // Mouth ROI dark cavity contrast, aperture height/width ratio & horizontal lip stretch (A/I/U/E/O)
      const my0 = Math.max(0, Math.round(fy0 + fh * 0.65));
      const my1 = Math.min(ch - 1, Math.round(fy0 + fh * 0.90));
      const mx0 = Math.max(0, Math.round(fx0 + fw * 0.24));
      const mx1 = Math.min(cw - 1, Math.round(fx0 + fw * 0.76));
      let mSum = 0;
      let mCnt = 0;
      let mDarkSpanMin = mx1;
      let mDarkSpanMax = mx0;
      let mDarkYMin = my1;
      let mDarkYMax = my0;
      let mDarkPts = 0;
      let mLipSpanMin = mx1;
      let mLipSpanMax = mx0;
      let mLipPts = 0;
      const darkDeltaThr = Math.max(16, cheekRef * 0.16);
      const lipDeltaThr = Math.max(9, cheekRef * 0.095);
      for (let y = my0; y <= my1; y++) {
        for (let x = mx0; x <= mx1; x++) {
          const L = lumaAt(x, y);
          mSum += L;
          mCnt++;
          const diff = cheekRef - L;
          if (diff > lipDeltaThr) {
            if (x < mLipSpanMin) mLipSpanMin = x;
            if (x > mLipSpanMax) mLipSpanMax = x;
            mLipPts++;
          }
          if (diff > darkDeltaThr) {
            if (x < mDarkSpanMin) mDarkSpanMin = x;
            if (x > mDarkSpanMax) mDarkSpanMax = x;
            if (y < mDarkYMin) mDarkYMin = y;
            if (y > mDarkYMax) mDarkYMax = y;
            mDarkPts++;
          }
        }
      }
      const mouthAvg = mCnt > 0 ? mSum / mCnt : cheekRef;
      const mouthContrast = clamp((cheekRef - mouthAvg) / Math.max(cheekRef, 36), 0, 1);
      const mouthRoiW = Math.max(1, mx1 - mx0 + 1);
      const mouthRoiH = Math.max(1, my1 - my0 + 1);
      const mouthWpx = mDarkPts > 3 ? Math.max(1, mDarkSpanMax - mDarkSpanMin + 1) : 0;
      const mouthHpx = mDarkPts > 3 ? Math.max(1, mDarkYMax - mDarkYMin + 1) : 0;
      const mouthSpan = mDarkPts > 3 ? clamp(mouthWpx / Math.max(mouthRoiW, 8), 0, 1) : 0;
      const lipStretchSpan =
        mLipPts > 4 ? clamp((mLipSpanMax - mLipSpanMin + 1) / Math.max(mouthRoiW, 8), 0, 1) : mouthSpan;
      const mouthHNorm = mDarkPts > 3 ? clamp(mouthHpx / mouthRoiH, 0, 1) : 0;
      const mouthAspect = mDarkPts > 3 ? clamp(mouthHpx / Math.max(mouthWpx, 1), 0, 1.3) : 0.15;
      const mouthDarkFill = mCnt > 0 ? mDarkPts / mCnt : 0;

      // Auto-calibrate or apply neutral calibration baseline
      if (!this._trk.baseline || this._trk.calibrateRequested) {
        this._trk.baseline = {
          cx: box.cx,
          cy: box.cy,
          roll: rawRoll,
          eyeL: Math.max(0.14, eyeLBand.contrast),
          eyeR: Math.max(0.14, eyeRBand.contrast),
          mouthC: mouthContrast,
          samples: 1,
        };
        this._trk.calibrateRequested = false;
      } else {
        const b = this._trk.baseline;
        if (b.samples < 12) {
          b.cx = lerp(b.cx, box.cx, 0.25);
          b.cy = lerp(b.cy, box.cy, 0.25);
          b.roll = lerp(b.roll, rawRoll, 0.25);
          b.eyeL = lerp(b.eyeL, Math.max(0.14, eyeLBand.contrast), 0.25);
          b.eyeR = lerp(b.eyeR, Math.max(0.14, eyeRBand.contrast), 0.25);
          b.mouthC = lerp(b.mouthC, Math.min(b.mouthC, mouthContrast), 0.30);
          b.samples++;
        } else {
          // Very gentle drift adaptation for closed-mouth & open-eye reference
          b.mouthC = lerp(b.mouthC, Math.min(b.mouthC, mouthContrast), 0.015);
          if (eyeLBand.contrast > b.eyeL * 0.85) b.eyeL = lerp(b.eyeL, eyeLBand.contrast, 0.015);
          if (eyeRBand.contrast > b.eyeR * 0.85) b.eyeR = lerp(b.eyeR, eyeRBand.contrast, 0.015);
        }
      }

      const b = this._trk.baseline;
      const nx = clamp((box.cx - b.cx) / (cw * 0.21), -1, 1);
      const ny = clamp((b.cy - box.cy) / (ch * 0.19), -1, 1);
      const targetX = nx * 28.0;
      const targetY = ny * 22.0;
      const targetZ = clamp((rawRoll - b.roll) * 0.72 - nx * 6.5, -28, 28);

      // Blink ratios relative to calibrated open-eye contrast
      const ratioL = eyeLBand.contrast / Math.max(b.eyeL, 0.12);
      const ratioR = eyeRBand.contrast / Math.max(b.eyeR, 0.12);
      const rawEyeL = clamp((ratioL - 0.56) / 0.36, 0, 1.05);
      const rawEyeR = clamp((ratioR - 0.56) / 0.36, 0, 1.05);

      const contrastOpen = clamp((mouthContrast - b.mouthC - 0.032) * 4.6, 0, 1);
      const cavityOpen =
        clamp((mouthHNorm - 0.10) / 0.50, 0, 1) * clamp((mouthDarkFill - 0.012) / 0.055, 0, 1);
      const rawMouthOpen = clamp(Math.max(contrastOpen, cavityOpen), 0, 1);
      const rawSmile = clamp((Math.max(mouthSpan, lipStretchSpan) - 0.44) * 1.85, 0, 1);

      // Browser-mode A / I / U / E / O vowel classification from aperture aspect + lip stretch
      const effMouthW = Math.max(mouthSpan, lipStretchSpan * 0.92);
      const bWidth = clamp(Math.max(clamp((effMouthW - 0.16) / 0.56, 0, 1), rawSmile * 0.85), 0, 1);
      const bPucker =
        mDarkPts > 3
          ? clamp((0.36 - mouthSpan) / 0.20, 0, 1) * clamp(1 - (rawMouthOpen - 0.42) / 0.35, 0.15, 1)
          : 0;
      const bFunnel =
        mDarkPts > 3
          ? clamp((0.42 - mouthSpan) / 0.22, 0, 1) * clamp((mouthAspect - 0.52) / 0.32, 0, 1)
          : 0;
      const bStretch = clamp(Math.max(rawSmile * 0.80, (effMouthW - 0.52) / 0.22), 0, 1);
      const rawVowels = classifyVowelsFromFeatures({
        openAmt: rawMouthOpen,
        widthAmt: bWidth,
        aspect: mouthAspect,
        pucker: bPucker,
        funnel: bFunnel,
        stretch: bStretch,
      });

      const sm = this._trk.smooth;
      sm.angleX = lerp(sm.angleX, targetX, 0.36);
      sm.angleY = lerp(sm.angleY, targetY, 0.36);
      sm.angleZ = lerp(sm.angleZ, targetZ, 0.30);
      sm.eyeL = lerp(sm.eyeL, rawEyeL, 0.55);
      sm.eyeR = lerp(sm.eyeR, rawEyeR, 0.55);
      sm.mouthOpen = lerp(sm.mouthOpen, rawMouthOpen, 0.45);
      sm.mouthPucker = lerp(sm.mouthPucker, bPucker, 0.35);
      sm.smile = lerp(sm.smile, rawSmile, 0.24);
      sm.gazeX = lerp(sm.gazeX, clamp(nx * 1.08, -1, 1), 0.38);
      sm.gazeY = lerp(sm.gazeY, clamp(ny * 0.92, -1, 1), 0.38);
      sm.vowelA = lerp(sm.vowelA, rawVowels.vowelA, 0.44);
      sm.vowelI = lerp(sm.vowelI, rawVowels.vowelI, 0.44);
      sm.vowelU = lerp(sm.vowelU, rawVowels.vowelU, 0.44);
      sm.vowelE = lerp(sm.vowelE, rawVowels.vowelE, 0.44);
      sm.vowelO = lerp(sm.vowelO, rawVowels.vowelO, 0.44);
      sm.activeVowel = pickActiveVowel(sm.vowelA, sm.vowelI, sm.vowelU, sm.vowelE, sm.vowelO, 0.18);

      const eyeDebug = {
        lx: eyeLBand.cx,
        ly: eyeLBand.cy,
        rx: eyeRBand.cx,
        ry: eyeRBand.cy,
        openL: sm.eyeL,
        openR: sm.eyeR,
        mouthOpen: sm.mouthOpen,
        activeVowel: sm.activeVowel,
      };
      this._drawOverlay(cw, ch, box, eyeDebug, true);

      const fps = Math.round(this._trk.fps || 30);
      this._setStatus("tracking", {
        source: sourceName,
        backend: sourceName,
        badgeText: badge,
        fps,
        hasVideo: true,
        hasBlink: true,
        calibrated: b.samples >= 1,
        activeVowel: sm.activeVowel,
        message: `Tracking live via ${badge}.`,
      });

      if (typeof this._opts.onFrame === "function") {
        this._opts.onFrame({
          detected: true,
          source: sourceName,
          backend: sourceName,
          angleX: Number(sm.angleX.toFixed(2)),
          angleY: Number(sm.angleY.toFixed(2)),
          angleZ: Number(sm.angleZ.toFixed(2)),
          eyeL: Number(sm.eyeL.toFixed(3)),
          eyeR: Number(sm.eyeR.toFixed(3)),
          smile: Number(sm.smile.toFixed(3)),
          gazeX: Number(sm.gazeX.toFixed(3)),
          gazeY: Number(sm.gazeY.toFixed(3)),
          mouthOpen: Number(sm.mouthOpen.toFixed(3)),
          mouthForm: Number(clamp(sm.smile * 1.15 - 0.1, -1, 1).toFixed(3)),
          mouthX: 0,
          mouthPucker: Number(sm.mouthPucker.toFixed(3)),
          cheekPuff: 0,
          browY: Number(clamp(ny * 0.35, -1, 1).toFixed(3)),
          vowelA: Number(sm.vowelA.toFixed(3)),
          vowelI: Number(sm.vowelI.toFixed(3)),
          vowelU: Number(sm.vowelU.toFixed(3)),
          vowelE: Number(sm.vowelE.toFixed(3)),
          vowelO: Number(sm.vowelO.toFixed(3)),
          activeVowel: sm.activeVowel,
          fps,
          calibrated: b.samples >= 1,
          hasBlink: true,
          hasVideo: true,
        });
      }
    }

    _drawOverlay(cw, ch, box, eyeDebug, detected) {
      if (!this._overlayCanvas || !this._overlayCtx) return;
      const octx = this._overlayCtx;
      const ow = this._overlayCanvas.width || cw;
      const oh = this._overlayCanvas.height || ch;
      const sx = ow / cw;
      const sy = oh / ch;

      octx.clearRect(0, 0, ow, oh);
      if (this._drawVideo && this._procCanvas) {
        octx.drawImage(this._procCanvas, 0, 0, ow, oh);
      }

      if (!detected || !box) {
        // Subtle searching reticle in center
        octx.save();
        octx.strokeStyle = "rgba(251, 191, 36, 0.75)";
        octx.lineWidth = 1.5;
        octx.setLineDash([4, 4]);
        octx.strokeRect(ow * 0.25, oh * 0.18, ow * 0.5, oh * 0.64);
        octx.restore();
        return;
      }

      const x0 = (box.cx - box.w * 0.5) * sx;
      const y0 = (box.cy - box.h * 0.5) * sy;
      const bw = box.w * sx;
      const bh = box.h * sy;
      const corner = Math.max(6, Math.min(bw, bh) * 0.2);

      octx.save();
      // Crisp emerald corner brackets around tracked face
      octx.strokeStyle = "rgba(52, 211, 153, 0.92)";
      octx.lineWidth = 1.8;
      octx.beginPath();
      // Top-left
      octx.moveTo(x0, y0 + corner);
      octx.lineTo(x0, y0);
      octx.lineTo(x0 + corner, y0);
      // Top-right
      octx.moveTo(x0 + bw - corner, y0);
      octx.lineTo(x0 + bw, y0);
      octx.lineTo(x0 + bw, y0 + corner);
      // Bottom-left
      octx.moveTo(x0, y0 + bh - corner);
      octx.lineTo(x0, y0 + bh);
      octx.lineTo(x0 + corner, y0 + bh);
      // Bottom-right
      octx.moveTo(x0 + bw - corner, y0 + bh);
      octx.lineTo(x0 + bw, y0 + bh);
      octx.lineTo(x0 + bw, y0 + bh - corner);
      octx.stroke();

      if (eyeDebug) {
        const lx = eyeDebug.lx * sx;
        const ly = eyeDebug.ly * sy;
        const rx = eyeDebug.rx * sx;
        const ry = eyeDebug.ry * sy;

        // Eye roll line
        octx.strokeStyle = "rgba(56, 189, 248, 0.55)";
        octx.lineWidth = 1;
        octx.beginPath();
        octx.moveTo(lx, ly);
        octx.lineTo(rx, ry);
        octx.stroke();

        // Eye dots (cyan open, coral blink)
        for (const [ex, ey, op] of [
          [lx, ly, eyeDebug.openL],
          [rx, ry, eyeDebug.openR],
        ]) {
          octx.fillStyle = op > 0.35 ? "#38bdf8" : "#fb7185";
          octx.beginPath();
          octx.arc(ex, ey, 2.5, 0, Math.PI * 2);
          octx.fill();
        }

        // Mouth activity bar + active vowel indicator along bottom of face box
        const mBarW = bw * 0.42;
        const mBarX = x0 + (bw - mBarW) * 0.5;
        const mBarY = y0 + bh * 0.80;
        octx.fillStyle = "rgba(15, 23, 42, 0.65)";
        octx.fillRect(mBarX, mBarY, mBarW, 3.5);
        octx.fillStyle = "#f472b6";
        octx.fillRect(mBarX, mBarY, mBarW * clamp(eyeDebug.mouthOpen, 0.08, 1), 3.5);
        if (eyeDebug.activeVowel) {
          octx.font = "700 10px monospace";
          octx.fillStyle = "#f9a8d4";
          octx.fillText(eyeDebug.activeVowel, mBarX + mBarW + 4, mBarY + 4);
        }
      }

      octx.restore();
    }

    classifyVowels(metrics) {
      if (!metrics || typeof metrics !== "object") {
        return { vowelA: 0, vowelI: 0, vowelU: 0, vowelE: 0, vowelO: 0, activeVowel: "" };
      }
      if (metrics.openAmt !== undefined || metrics.aspect !== undefined || metrics.funnel !== undefined) {
        return classifyVowelsFromFeatures(metrics);
      }
      return classifyVowelsFromMouth(
        metrics.mouthOpen,
        metrics.mouthForm,
        metrics.mouthPucker,
        metrics.smile
      );
    }

    getActiveVowel() {
      return (this._status && this._status.activeVowel) || "";
    }

    applyFrameToParams(frame, targetParams) {
      if (!frame || !targetParams) return;
      const st = this._settings;
      if (!frame.detected) {
        if (this._status) this._status.activeVowel = "";
        // VTube Studio-style graceful return to neutral idle when streamer steps off camera
        if (st.idleOnFaceLost) {
          const relax = 0.08;
          targetParams.ParamAngleX = lerp(targetParams.ParamAngleX || 0, 0, relax);
          targetParams.ParamAngleY = lerp(targetParams.ParamAngleY || 0, 0, relax);
          targetParams.ParamAngleZ = lerp(targetParams.ParamAngleZ || 0, 0, relax);
          targetParams.ParamBodyAngleX = lerp(targetParams.ParamBodyAngleX || 0, 0, relax);
          targetParams.ParamBodyAngleY = lerp(targetParams.ParamBodyAngleY || 0, 0, relax);
          targetParams.ParamBodyAngleZ = lerp(targetParams.ParamBodyAngleZ || 0, 0, relax);
          targetParams.ParamEyeBallX = lerp(targetParams.ParamEyeBallX || 0, 0, relax);
          targetParams.ParamEyeBallY = lerp(targetParams.ParamEyeBallY || 0, 0, relax);
          targetParams.ParamMouthOpenY = lerp(targetParams.ParamMouthOpenY || 0, 0, 0.16);
          targetParams.ParamBrowLY = lerp(targetParams.ParamBrowLY || 0, 0, relax);
          targetParams.ParamBrowRY = lerp(targetParams.ParamBrowRY || 0, 0, relax);
        }
        return;
      }
      const sensX = Number.isFinite(st.headSensX) ? st.headSensX : (st.sensitivity || 1.20);
      const sensY = Number.isFinite(st.headSensY) ? st.headSensY : (st.sensitivity || 1.20);
      const sensZ = Number.isFinite(st.headSensZ) ? st.headSensZ : (st.sensitivity || 1.12);
      const invX = st.invertX ? -1.0 : 1.0;
      const invY = st.invertY ? -1.0 : 1.0;
      const invZ = st.invertZ ? -1.0 : 1.0;
      const bodyGain = Number.isFinite(st.bodyLeanGain) ? st.bodyLeanGain : 0.75;
      const gazeGain = Number.isFinite(st.eyeGazeGain) ? st.eyeGazeGain : 1.15;
      const blinkSens = Number.isFinite(st.blinkSensitivity) ? st.blinkSensitivity : 1.05;
      const blinkThr = Number.isFinite(st.blinkThreshold) ? st.blinkThreshold : 0.18;
      const eyeSmileLink = Number.isFinite(st.eyeSmileLink) ? st.eyeSmileLink : 0.70;
      const browGain = Number.isFinite(st.browGain) ? st.browGain : 1.20;
      const mGain = Number.isFinite(st.mouthGain) ? st.mouthGain : 1.35;
      const mThr = Number.isFinite(st.mouthThreshold) ? st.mouthThreshold : 0.05;
      const mSmileGain = Number.isFinite(st.mouthSmileGain) ? st.mouthSmileGain : 1.20;
      const vbGain = Number.isFinite(st.vbridgerGain) ? st.vbridgerGain : 1.05;
      const classicMouth = st.mouthMode === "classic";
      const dz = Number.isFinite(st.deadzone) ? st.deadzone : 0.015;
      const applyDz = (val, range) => {
        const d = dz * range;
        if (Math.abs(val) <= d) return 0;
        return Math.sign(val) * ((Math.abs(val) - d) / Math.max(1e-4, 1 - dz));
      };

      const mir = st.mirror ? 1.0 : -1.0;
      // Snappy VTube Studio smoothing curve: 0.0 => 0.25 (ultra-instant), 0.18 => 0.54 (VTS default), 1.0 => 1.85 (silky)
      const headSm = 0.25 + clamp(st.smoothing ?? 0.18, 0, 1) * 1.60;
      const mouthSm = 0.22 + clamp(st.mouthSmoothing ?? 0.08, 0, 1) * 1.55;
      const tSec = performance.now() * 0.001;
      const F = this._outFilters;

      if (Number.isFinite(frame.angleX)) {
        const ax = clamp(F.angleX.filter(applyDz(frame.angleX, 30) * sensX * mir * invX, tSec, headSm), -30, 30);
        targetParams.ParamAngleX = ax;
        const bxRaw = st.bodyLean
          ? (Number.isFinite(frame.bodyX) ? frame.bodyX * mir * invX * bodyGain : ax * 0.28 * bodyGain)
          : ax * 0.14 * bodyGain;
        targetParams.ParamBodyAngleX = clamp(F.bodyX.filter(bxRaw, tSec, headSm), -10, 10);
      }
      if (Number.isFinite(frame.angleY)) {
        const ay = clamp(F.angleY.filter(applyDz(frame.angleY, 30) * sensY * invY, tSec, headSm), -30, 30);
        targetParams.ParamAngleY = ay;
        const byRaw = st.bodyLean
          ? (Number.isFinite(frame.bodyY) ? frame.bodyY * invY * bodyGain : ay * 0.16 * bodyGain)
          : ay * 0.09 * bodyGain;
        targetParams.ParamBodyAngleY = clamp(F.bodyY.filter(byRaw, tSec, headSm), -10, 10);
      }
      if (Number.isFinite(frame.angleZ)) {
        const az = clamp(F.angleZ.filter(applyDz(frame.angleZ, 30) * sensZ * mir * invZ, tSec, headSm), -30, 30);
        targetParams.ParamAngleZ = az;
        const bzRaw = st.bodyLean
          ? (Number.isFinite(frame.bodyZ) ? frame.bodyZ * mir * invZ * bodyGain : az * 0.25 * bodyGain)
          : az * 0.12 * bodyGain;
        targetParams.ParamBodyAngleZ = clamp(F.bodyZ.filter(bzRaw, tSec, headSm), -10, 10);
      }
      if (frame.hasBlink) {
        const shapeBlink = (v) => {
          const closed = clamp((1.0 - clamp(v, 0, 1.15)) * blinkSens, 0, 1.15);
          const open = clamp(1.0 - closed, 0, 1.15);
          if (open <= blinkThr) return 0.0;
          return clamp((open - blinkThr) / Math.max(0.25, 1.0 - blinkThr), 0, 1.15);
        };
        let eL = shapeBlink(Number.isFinite(frame.eyeL) ? frame.eyeL : 1.0);
        let eR = shapeBlink(Number.isFinite(frame.eyeR) ? frame.eyeR : 1.0);
        if (!st.mirror) { const tmp = eL; eL = eR; eR = tmp; }
        // Smart VTube Studio Eye-Wink Link: sync close double-blinks, keep intentional winks (>=0.22 diff) independent!
        if (st.blinkLink && Math.abs(eL - eR) < 0.22) {
          const avgE = 0.5 * (eL + eR);
          eL = lerp(eL, avgE, 0.72);
          eR = lerp(eR, avgE, 0.72);
        }
        targetParams.ParamEyeLOpen = clamp(F.eyeL.filter(eL, tSec, mouthSm), 0, 1.15);
        targetParams.ParamEyeROpen = clamp(F.eyeR.filter(eR, tSec, mouthSm), 0, 1.15);
      }
      if (Number.isFinite(frame.smile)) {
        const smV = clamp(F.smile.filter(frame.smile * eyeSmileLink, tSec, mouthSm), 0, 1);
        targetParams.ParamEyeLSmile = smV;
        targetParams.ParamEyeRSmile = smV;
      }
      if (st.eyeLockCamera) {
        // VTube Studio eye-contact lock: subtle counter-gaze so avatar keeps looking into the viewer's eyes!
        const lkX = clamp(-(targetParams.ParamAngleX || 0) / 38.0, -0.75, 0.75);
        const lkY = clamp(-(targetParams.ParamAngleY || 0) / 42.0, -0.65, 0.65);
        targetParams.ParamEyeBallX = F.gazeX.filter(lkX, tSec, headSm);
        targetParams.ParamEyeBallY = F.gazeY.filter(lkY, tSec, headSm);
      } else {
        if (Number.isFinite(frame.gazeX)) {
          targetParams.ParamEyeBallX = clamp(F.gazeX.filter(applyDz(frame.gazeX, 1) * gazeGain * mir * invX, tSec, headSm), -1, 1);
        }
        if (Number.isFinite(frame.gazeY)) {
          targetParams.ParamEyeBallY = clamp(F.gazeY.filter(applyDz(frame.gazeY, 1) * gazeGain * invY, tSec, headSm), -1, 1);
        }
      }

      let shapedMouthOpen = 0;
      if (Number.isFinite(frame.mouthOpen)) {
        const rawM = clamp(frame.mouthOpen, 0, 1);
        const gated = rawM <= mThr ? 0 : clamp((rawM - mThr) / Math.max(0.25, 1.0 - mThr), 0, 1);
        shapedMouthOpen = clamp(F.mouthOpen.filter(gated * mGain, tSec, mouthSm), 0, 1);
        targetParams.ParamMouthOpenY = shapedMouthOpen;
      }
      if (Number.isFinite(frame.mouthForm)) {
        targetParams.ParamMouthForm = clamp(F.mouthForm.filter(frame.mouthForm * mSmileGain, tSec, mouthSm), -1, 1);
      }
      if (Number.isFinite(frame.mouthX) && targetParams.MouthX !== undefined) {
        targetParams.MouthX = clamp(F.mouthX.filter(frame.mouthX * mir * vbGain, tSec, mouthSm), -1, 1);
      }
      if (Number.isFinite(frame.mouthPucker) && targetParams.MouthPucker !== undefined) {
        targetParams.MouthPucker = clamp(F.mouthPucker.filter(frame.mouthPucker * vbGain, tSec, mouthSm), 0, 1);
      }
      if (Number.isFinite(frame.cheekPuff) && targetParams.CheekPuff !== undefined) {
        targetParams.CheekPuff = clamp(F.cheekPuff.filter(frame.cheekPuff * vbGain, tSec, mouthSm), 0, 1);
      }
      if (Number.isFinite(frame.browY)) {
        const by = clamp(F.browY.filter(applyDz(frame.browY, 1) * browGain, tSec, headSm), -1, 1);
        targetParams.ParamBrowLY = by;
        targetParams.ParamBrowRY = by;
      }

      // Map A / I / U / E / O vowel weights (gated cleanly by shapedMouthOpen; bypassed in VTS Classic mode!)
      const hasExplicitVowels =
        Number.isFinite(frame.vowelA) ||
        Number.isFinite(frame.vowelI) ||
        Number.isFinite(frame.vowelU) ||
        Number.isFinite(frame.vowelE) ||
        Number.isFinite(frame.vowelO);

      let vA = 0, vI = 0, vU = 0, vE = 0, vO = 0;
      let activeVowel = "";
      const vowelGate = classicMouth ? 0.0 : clamp((shapedMouthOpen - 0.05) / 0.14, 0, 1);

      if (vowelGate > 0.01 && hasExplicitVowels) {
        vA = clamp(F.vowelA.filter((Number.isFinite(frame.vowelA) ? frame.vowelA : 0) * mGain * vowelGate, tSec, mouthSm), 0, 1);
        vI = clamp(F.vowelI.filter((Number.isFinite(frame.vowelI) ? frame.vowelI : 0) * mGain * vowelGate, tSec, mouthSm), 0, 1);
        vU = clamp(F.vowelU.filter((Number.isFinite(frame.vowelU) ? frame.vowelU : 0) * mGain * vowelGate, tSec, mouthSm), 0, 1);
        vE = clamp(F.vowelE.filter((Number.isFinite(frame.vowelE) ? frame.vowelE : 0) * mGain * vowelGate, tSec, mouthSm), 0, 1);
        vO = clamp(F.vowelO.filter((Number.isFinite(frame.vowelO) ? frame.vowelO : 0) * mGain * vowelGate, tSec, mouthSm), 0, 1);
        activeVowel = pickActiveVowel(vA, vI, vU, vE, vO, 0.18) || normalizeActiveVowel(frame.activeVowel);
      } else if (vowelGate > 0.01 && Number.isFinite(frame.mouthOpen)) {
        const derived = classifyVowelsFromMouth(
          shapedMouthOpen,
          frame.mouthForm,
          frame.mouthPucker,
          frame.smile
        );
        vA = clamp(F.vowelA.filter(derived.vowelA * vowelGate, tSec, mouthSm), 0, 1);
        vI = clamp(F.vowelI.filter(derived.vowelI * vowelGate, tSec, mouthSm), 0, 1);
        vU = clamp(F.vowelU.filter(derived.vowelU * vowelGate, tSec, mouthSm), 0, 1);
        vE = clamp(F.vowelE.filter(derived.vowelE * vowelGate, tSec, mouthSm), 0, 1);
        vO = clamp(F.vowelO.filter(derived.vowelO * vowelGate, tSec, mouthSm), 0, 1);
        activeVowel = pickActiveVowel(vA, vI, vU, vE, vO, 0.18) || normalizeActiveVowel(frame.activeVowel);
      }
      targetParams.ParamVowelA = vA;
      targetParams.ParamVowelI = vI;
      targetParams.ParamVowelU = vU;
      targetParams.ParamVowelE = vE;
      targetParams.ParamVowelO = vO;

      this._lastFrame = {
        angleX: targetParams.ParamAngleX || 0,
        angleY: targetParams.ParamAngleY || 0,
        angleZ: targetParams.ParamAngleZ || 0,
        eyeL: targetParams.ParamEyeLOpen ?? 1,
        eyeR: targetParams.ParamEyeROpen ?? 1,
        mouthOpen: targetParams.ParamMouthOpenY || 0,
        mouthForm: targetParams.ParamMouthForm || 0,
        fps: frame.fps || 0,
        activeVowel,
        source: frame.source || "",
      };

      if (this._status) {
        this._status.activeVowel = activeVowel;
      }
      return activeVowel;
    }
  }

  global.Live2DCameraBridge = new Live2DCameraBridgeImpl();
})(typeof window !== "undefined" ? window : globalThis);
