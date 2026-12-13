/* ============================================================================
 * Live2dMaker — 2D Part Inspector, Paint/Erase & Symmetry Engine
 * Exposes: window.Live2DPartPainter
 *
 * Features:
 *   - Per-part editable RGBA offscreen buffers + immutable original backups
 *   - Crisp cached RGBA gallery thumbnails (auto-refreshed per modified part)
 *   - Live WebGL2 texture atlas sync (texSubImage2D + premultiplied alpha +
 *     mipmap regeneration), seamlessly handling scaled preview atlases
 *   - 4 Brush Presets: hard, soft (airbrush), ink (tapered lineart), pixel
 *   - Tools: paint, erase (destination-out), restore (linear original blend),
 *     eyedropper (part + onion composite), pan
 *   - 4 Symmetry Modes: off, part_x, canvas_x, paired_lr (atomic cross-part
 *     mirroring across head midline with single paired Undo + dual WebGL sync)
 *   - Onion-skin master-canvas context, backdrops, zoom 0.25x..16x, pixel grid,
 *     dashed symmetry guides & live dual brush cursor rings
 *   - 30-step Undo/Redo stack, auto character palette swatches, PNG/Atlas export
 * ============================================================================ */

(function (global) {
  "use strict";

  const TOOLS = Object.freeze(["paint", "erase", "smudge", "restore", "eyedropper", "transform", "liquify", "pan"]);
  const LIQUIFY_MODES = Object.freeze(["push", "expand", "pinch"]);
  const PRESETS = Object.freeze(["hard", "soft", "ink", "pixel", "halftone"]);
  const SYMMETRY_MODES = Object.freeze(["off", "part_x", "canvas_x", "paired_lr"]);
  const BACKDROPS = Object.freeze(["checker", "dark", "light", "green"]);

  const PRESET_DEFAULTS = Object.freeze({
    hard:     { label: "Hard Round",    defaultHardness: 0.92, spacing: 0.14 },
    soft:     { label: "Soft Airbrush", defaultHardness: 0.12, spacing: 0.16 },
    ink:      { label: "Crisp Ink",     defaultHardness: 0.96, spacing: 0.08 },
    pixel:    { label: "Pixel Square",  defaultHardness: 1.00, spacing: 0.25 },
    halftone: { label: "Halftone Tone", defaultHardness: 0.72, spacing: 0.16 },
  });

  const PAIRED_PARTS = Object.freeze({
    eye_l_sclera: "eye_r_sclera",
    eye_r_sclera: "eye_l_sclera",
    eye_l_iris: "eye_r_iris",
    eye_r_iris: "eye_l_iris",
    eye_l_highlight: "eye_r_highlight",
    eye_r_highlight: "eye_l_highlight",
    eye_l_lash_upper: "eye_r_lash_upper",
    eye_r_lash_upper: "eye_l_lash_upper",
    eye_l_lash_lower: "eye_r_lash_lower",
    eye_r_lash_lower: "eye_l_lash_lower",
    brow_l: "brow_r",
    brow_r: "brow_l",
    ear_l: "ear_r",
    ear_r: "ear_l",
    side_hair_l: "side_hair_r",
    side_hair_r: "side_hair_l",
    bangs_outer_l: "bangs_outer_r",
    bangs_outer_r: "bangs_outer_l",
    bangs_inner_l: "bangs_inner_r",
    bangs_inner_r: "bangs_inner_l",
    back_hair_l: "back_hair_r",
    back_hair_r: "back_hair_l",
  });

  const MAX_HISTORY = 30;
  const MIN_ZOOM = 0.15;
  const MAX_ZOOM = 24.0;
  const DEFAULT_THUMB_DIM = 128;

  // ---------------------------------------------------------------------------
  // Utility Helpers
  // ---------------------------------------------------------------------------

  function clamp(v, lo, hi) {
    return v < lo ? lo : v > hi ? hi : v;
  }

  function normalizeHex(hex) {
    if (typeof hex !== "string") return "#3b82f6";
    let s = hex.trim();
    if (!s.startsWith("#")) s = "#" + s;
    if (/^#[0-9a-fA-F]{3}$/.test(s)) {
      s = "#" + s[1] + s[1] + s[2] + s[2] + s[3] + s[3];
    }
    if (/^#[0-9a-fA-F]{6}$/.test(s)) return s.toLowerCase();
    return "#3b82f6";
  }

  function hexToRgb(hex) {
    const h = normalizeHex(hex);
    return {
      r: parseInt(h.slice(1, 3), 16),
      g: parseInt(h.slice(3, 5), 16),
      b: parseInt(h.slice(5, 7), 16),
    };
  }

  function rgbToHex(r, g, b) {
    const to2 = (n) => clamp(Math.round(n), 0, 255).toString(16).padStart(2, "0");
    return "#" + to2(r) + to2(g) + to2(b);
  }

  function createOffscreenCanvas(w, h) {
    const c = document.createElement("canvas");
    c.width = Math.max(1, Math.round(w));
    c.height = Math.max(1, Math.round(h));
    return c;
  }

  function imageDataEqual(a, b) {
    if (!a || !b || a.width !== b.width || a.height !== b.height) return false;
    const da = a.data;
    const db = b.data;
    if (da.byteLength !== db.byteLength) return false;
    if ((da.byteOffset & 3) === 0 && (db.byteOffset & 3) === 0 && (da.byteLength & 3) === 0) {
      const ua = new Uint32Array(da.buffer, da.byteOffset, da.byteLength >>> 2);
      const ub = new Uint32Array(db.buffer, db.byteOffset, db.byteLength >>> 2);
      for (let i = 0; i < ua.length; i++) {
        if (ua[i] !== ub[i]) return false;
      }
      return true;
    }
    for (let i = 0; i < da.length; i++) {
      if (da[i] !== db[i]) return false;
    }
    return true;
  }

  function cloneImageData(src) {
    return new ImageData(new Uint8ClampedArray(src.data), src.width, src.height);
  }

  function resolvePairedPartId(partId, partMap) {
    if (!partId || !partMap) return null;
    const direct = PAIRED_PARTS[partId];
    if (direct && partMap.has(direct)) return direct;

    // Fallback pattern matching for custom left/right accessories or overlays
    const candidates = [];
    if (/_l$/.test(partId)) candidates.push(partId.replace(/_l$/, "_r"));
    else if (/_r$/.test(partId)) candidates.push(partId.replace(/_r$/, "_l"));
    if (/_l_/.test(partId)) candidates.push(partId.replace(/_l_/, "_r_"));
    else if (/_r_/.test(partId)) candidates.push(partId.replace(/_r_/, "_l_"));
    if (/_left($|_)/.test(partId)) candidates.push(partId.replace(/_left($|_)/, "_right$1"));
    else if (/_right($|_)/.test(partId)) candidates.push(partId.replace(/_right($|_)/, "_left$1"));

    for (const c of candidates) {
      if (c !== partId && partMap.has(c)) return c;
    }
    return null;
  }

  function isEditableElement(el) {
    if (!el) return false;
    const tag = (el.tagName || "").toUpperCase();
    return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || !!el.isContentEditable;
  }

  const _painterBlobUrls = [];
  function triggerBlobUrlDownload(blob, filename) {
    if (!blob || typeof document === "undefined") return false;
    const url = URL.createObjectURL(blob);
    _painterBlobUrls.push(url);
    while (_painterBlobUrls.length > 6) {
      const old = _painterBlobUrls.shift();
      try { URL.revokeObjectURL(old); } catch (_) {}
    }
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.rel = "noopener";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    return true;
  }

  function triggerDownload(dataUrl, filename) {
    if (!dataUrl || typeof document === "undefined") return false;
    // Convert large data URLs to Blob URLs so Chromium's ~2MB data-URL limit NEVER silently drops 4K PNGs!
    try {
      const comma = dataUrl.indexOf(",");
      if (comma > 0 && dataUrl.startsWith("data:")) {
        const mimeMatch = /^data:([^;]+);base64/i.exec(dataUrl.slice(0, comma));
        if (mimeMatch) {
          const bin = atob(dataUrl.slice(comma + 1));
          const bytes = new Uint8Array(bin.length);
          for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
          return triggerBlobUrlDownload(new Blob([bytes], { type: mimeMatch[1] }), filename);
        }
      }
    } catch (_) {}
    const a = document.createElement("a");
    a.href = dataUrl;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    return true;
  }

  // ---------------------------------------------------------------------------
  // Brush Dab Builder (Cached radial brush sprite for crisp high-FPS stamping)
  // ---------------------------------------------------------------------------

  function buildDabCanvas(preset, size, hardness, rgb) {
    const s = Math.max(1, size);
    const dim = Math.max(2, Math.ceil(s) + 2);
    const c = createOffscreenCanvas(dim, dim);
    const ctx = c.getContext("2d");
    const cx = dim * 0.5;
    const cy = dim * 0.5;
    const r = Math.max(0.5, s * 0.5);
    const colPrefix = `rgba(${rgb.r},${rgb.g},${rgb.b},`;

    if (preset === "soft") {
      // Silky Gaussian-like multi-stop radial airbrush falloff
      const inner = clamp(hardness * 0.65, 0, 0.72);
      const grad = ctx.createRadialGradient(cx, cy, 0, cx, cy, r);
      grad.addColorStop(0, colPrefix + "1)");
      if (inner > 0.02) {
        grad.addColorStop(inner, colPrefix + "0.95)");
      }
      const mid1 = inner + (1 - inner) * 0.35;
      const mid2 = inner + (1 - inner) * 0.68;
      grad.addColorStop(mid1, colPrefix + "0.52)");
      grad.addColorStop(mid2, colPrefix + "0.16)");
      grad.addColorStop(1, colPrefix + "0)");
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, dim, dim);
      return c;
    }

    if (preset === "ink") {
      // Ultra-crisp anime ink nib with tight subpixel AA feather
      const featherPx = Math.max(0.45, (1.0 - hardness) * r * 0.65 + 0.45);
      const innerR = Math.max(0, r - featherPx);
      if (r <= 1.1) {
        ctx.fillStyle = colPrefix + "1)";
        ctx.beginPath();
        ctx.arc(cx, cy, r, 0, Math.PI * 2);
        ctx.fill();
      } else {
        const grad = ctx.createRadialGradient(cx, cy, innerR, cx, cy, r);
        grad.addColorStop(0, colPrefix + "1)");
        grad.addColorStop(0.65, colPrefix + "0.85)");
        grad.addColorStop(1, colPrefix + "0)");
        ctx.fillStyle = grad;
        ctx.fillRect(0, 0, dim, dim);
      }
      return c;
    }

    // Default: "hard" round brush with configurable hardness 0..1
    const h = clamp(hardness, 0, 1);
    if (h >= 0.985 || r <= 1.0) {
      ctx.fillStyle = colPrefix + "1)";
      ctx.beginPath();
      ctx.arc(cx, cy, r, 0, Math.PI * 2);
      ctx.fill();
    } else {
      const innerStop = clamp(h * 0.92, 0, 0.95);
      const midStop = innerStop + (1 - innerStop) * 0.55;
      const grad = ctx.createRadialGradient(cx, cy, 0, cx, cy, r);
      grad.addColorStop(0, colPrefix + "1)");
      if (innerStop > 0.01) grad.addColorStop(innerStop, colPrefix + "1)");
      grad.addColorStop(midStop, colPrefix + "0.45)");
      grad.addColorStop(1, colPrefix + "0)");
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, dim, dim);
    }
    return c;
  }

  // ---------------------------------------------------------------------------
  // Main PartPainter Class
  // ---------------------------------------------------------------------------

  class PartPainter {
    constructor(options) {
      const opts = options || {};
      this._rig = opts.rig || { parts: [], canvas_size: [864, 1152], atlas_size: [2048, 2048], landmarks: {} };
      this._canvas = opts.canvas || null;
      this._ctx = this._canvas ? this._canvas.getContext("2d") : null;
      this._gl = opts.gl || null;
      this._atlasTex = opts.atlasTex || null;
      this._atlasImg = opts.atlasImg || null;

      this._onStateChange = typeof opts.onStateChange === "function" ? opts.onStateChange : null;
      this._onPartModified = typeof opts.onPartModified === "function" ? opts.onPartModified : null;
      this._onColorPicked = typeof opts.onColorPicked === "function" ? opts.onColorPicked : null;
      this._onCursorMove = typeof opts.onCursorMove === "function" ? opts.onCursorMove : null;
      this._onReady = typeof opts.onReady === "function" ? opts.onReady : null;

      this._canvasW = (this._rig.canvas_size && this._rig.canvas_size[0]) || 864;
      this._canvasH = (this._rig.canvas_size && this._rig.canvas_size[1]) || 1152;
      this._resScale = (Number.isFinite(this._rig.resolution_scale) && this._rig.resolution_scale > 0)
        ? this._rig.resolution_scale
        : (this._canvasW / 864.0);
      this._maxBrushSize = Math.round(clamp(80 * this._resScale, 80, 240));
      this._atlasW = (this._rig.atlas_size && this._rig.atlas_size[0]) || 2048;
      this._atlasH = (this._rig.atlas_size && this._rig.atlas_size[1]) || 2048;
      this._atlasImgW = this._atlasW;
      this._atlasImgH = this._atlasH;

      this._ready = false;
      this._buffers = new Map(); // partId -> record
      this._partOrder = [];      // ordered partIds matching rig.parts
      this._modifiedSet = new Set();
      this._unsavedSet = new Set();
      this._swatchesCache = null;
      this._partSwatchesCache = new Map();
      this._recentColors = [];

      // Active part & viewport state
      this._initialPartId = opts.initialPartId || null;
      this._activePartId = null;
      this._viewW = 0;
      this._viewH = 0;
      this._dpr = 1;
      this._zoom = 1.0;
      this._panX = 0;
      this._panY = 0;
      this._hasFittedOnce = false;
      this._backdrop = "checker";
      this._onionSkin = opts.onionSkin === true;
      this._onionOpacity = 0.30;
      this._showPixelGrid = true;

      // Tool & brush state
      this._tool = "paint";
      this._preset = "hard";
      this._size = Math.round(clamp(10 * this._resScale, 4, this._maxBrushSize));
      this._hardness = PRESET_DEFAULTS.hard.defaultHardness;
      this._opacity = 1.0;
      this._stabilize = 0.35;  // 0..1 lazy-string & moving-average jitter smoothing
      this._streamline = 0.30; // 0..1 quadratic Bezier spline curve smoothing
      this._alphaLock = false; // Procreate-style Alpha Lock (paint clipped to existing pixel alpha)
      this._compareOriginal = false; // Hold Compare (\) before/after original peek
      this._transform = null;  // Active free-transform session when tool === "transform"
      this._liquifyMode = "push";
      this._liquifyStrength = 0.50;
      this._maxLiquifySize = Math.round(clamp(160 * this._resScale, 160, 480));
      this._liquifySize = Math.round(clamp(44 * this._resScale, 28, this._maxLiquifySize));
      this._liquify = null;
      this._liquifyTimer = null;
      this._liquifyPatchBuf = null;
      this._smudgeStrength = 0.65;
      this._smudge = null;
      this._halftonePitch = Math.round(clamp(4.0 * this._resScale, 6, 22));
      this._halftonePatternCache = new Map();
      this._wheelSizeFlashUntil = 0;
      this._wheelSizeFlashText = "";
      this._wheelSizeFlashTimer = null;
      this._color = "#3b82f6";
      this._symmetry = "off";
      this._autoSwitchedPaired = false;
      this._userDisabledAutoPair = false;
      this._showSymmetryGuide = true;
      this._partnerPreviewCanvas = null;

      // History (30-step undo/redo)
      this._undoStack = [];
      this._redoStack = [];

      // Reusable scratch canvases
      this._uploadScratch = null;
      this._restoreScratch = null;
      this._checkerPatternCache = new Map();
      this._dabCacheKey = "";
      this._dabCacheCanvas = null;

      // Live pointer & interaction state
      this._stroke = null;
      this._panning = null;
      this._cursor = {
        inside: false,
        vx: 0,
        vy: 0,
        partX: 0,
        partY: 0,
      };
      this._spaceHeld = false;
      this._altHeld = false;
      this._pendingGlSyncIds = new Set();
      this._glSyncRaf = 0;
      this._renderRaf = 0;
      this._destroyed = false;

      // Bind event handlers for clean destroy()
      this._boundHandlers = [];
      this._resizeObserver = null;
      this._atlasLoadHandler = null;

      this._bindViewportEvents();

      if (this._atlasImg) {
        if (this._atlasImg.complete && (this._atlasImg.naturalWidth || this._atlasImg.width) > 0) {
          // Defer 1 microtask so callers (`partPainter = Live2DPartPainter.create(...)`) finish assigning
          // their handle BEFORE `onReady` fires — prevents empty part gallery on instant cached decode!
          Promise.resolve().then(() => {
            if (!this._destroyed && !this._ready) {
              this.initFromAtlas(this._atlasImg, this._gl, this._atlasTex);
            }
          });
        } else {
          this._atlasLoadHandler = () => {
            if (!this._destroyed && !this._ready) {
              this.initFromAtlas(this._atlasImg, this._gl, this._atlasTex);
            }
          };
          this._atlasImg.addEventListener("load", this._atlasLoadHandler);
        }
      }
    }

    // -------------------------------------------------------------------------
    // Initialization from Atlas Image
    // -------------------------------------------------------------------------

    initFromAtlas(atlasImg, gl, atlasTex) {
      if (gl !== undefined && gl !== null) this._gl = gl;
      if (atlasTex !== undefined && atlasTex !== null) this._atlasTex = atlasTex;
      if (atlasImg) this._atlasImg = atlasImg;
      if (!this._atlasImg) return false;

      const imgW = this._atlasImg.naturalWidth || this._atlasImg.width || 0;
      const imgH = this._atlasImg.naturalHeight || this._atlasImg.height || 0;
      if (imgW <= 0 || imgH <= 0) return false;

      this._atlasImgW = imgW;
      this._atlasImgH = imgH;
      this._atlasW = (this._rig.atlas_size && this._rig.atlas_size[0]) || imgW;
      this._atlasH = (this._rig.atlas_size && this._rig.atlas_size[1]) || imgH;

      this._buffers = new Map();
      this._rawBufferGet = Map.prototype.get.bind(this._buffers);
      this._buffers.get = (id) => {
        const rec = this._rawBufferGet(id);
        if (rec && !rec._hydrated) this._hydrateBufferRecord(rec);
        return rec;
      };
      this._partOrder = [];
      this._modifiedSet.clear();
      this._unsavedSet.clear();
      this._undoStack = [];
      this._redoStack = [];
      this._swatchesCache = null;
      this._partSwatchesCache = new Map();
      this._recentColors = [];

      const parts = Array.isArray(this._rig.parts) ? this._rig.parts : [];
      const exactAtlasScale = (imgW === this._atlasW && imgH === this._atlasH);

      // Register lightweight part metadata in <1ms (zero eager 4K canvas / ReadPixels stalls on open!)
      // Each part's 4K origCanvas/editCanvas/origImageData is hydrated lazily the instant it is selected/painted.
      for (const part of parts) {
        const w = Math.max(
          1,
          Math.round(part.atlas_rect ? part.atlas_rect[2] : (part.bbox[2] - part.bbox[0]))
        );
        const h = Math.max(
          1,
          Math.round(part.atlas_rect ? part.atlas_rect[3] : (part.bbox[3] - part.bbox[1]))
        );

        let sx, sy, sw, sh;
        if (exactAtlasScale && part.atlas_rect) {
          sx = part.atlas_rect[0];
          sy = part.atlas_rect[1];
          sw = part.atlas_rect[2];
          sh = part.atlas_rect[3];
        } else if (part.uv && part.uv.length === 4) {
          sx = part.uv[0] * imgW;
          sy = part.uv[1] * imgH;
          sw = (part.uv[2] - part.uv[0]) * imgW;
          sh = (part.uv[3] - part.uv[1]) * imgH;
        } else if (part.atlas_rect) {
          const rx = imgW / this._atlasW;
          const ry = imgH / this._atlasH;
          sx = part.atlas_rect[0] * rx;
          sy = part.atlas_rect[1] * ry;
          sw = part.atlas_rect[2] * rx;
          sh = part.atlas_rect[3] * ry;
        } else {
          sx = 0; sy = 0; sw = w; sh = h;
        }

        this._buffers.set(part.id, {
          part,
          width: w,
          height: h,
          sx, sy, sw, sh,
          exactAtlasScale,
          _hydrated: false,
          origCanvas: null,
          origCtx: null,
          origImageData: null,
          editCanvas: null,
          editCtx: null,
          thumbUrl: null,
          thumbDim: 0,
        });
        this._partOrder.push(part.id);
      }

      this._ready = true;

      // Pick default initial active part
      let startId = this._initialPartId;
      if (!startId || !this._buffers.has(startId)) {
        if (this._buffers.has("face_base")) startId = "face_base";
        else if (this._partOrder.length > 0) startId = this._partOrder[0];
        else startId = null;
      }
      this._activePartId = startId;

      // Smart default: auto-enable L↔R mirror when starting on a paired part
      if (this._activePartId && this.getPairedPartId(this._activePartId)) {
        if (this._symmetry === "off" && !this._userDisabledAutoPair) {
          this._symmetry = "paired_lr";
          this._autoSwitchedPaired = true;
        }
      }

      // Pre-extract palette swatches and pick a pleasant initial paint color
      const swatches = this.getCharacterSwatches(10);
      if (swatches.length > 0 && this._color === "#3b82f6") {
        this._color = swatches[0];
      }

      this.resize();
      if (this._viewW > 0 && this._viewH > 0) {
        this.fitToView();
      } else {
        this.render();
      }

      if (this._onReady) {
        try { this._onReady(this); } catch (err) { console.error("PartPainter onReady error:", err); }
      }
      this._emitStateChange();
      return true;
    }

    _hydrateBufferRecord(rec) {
      if (!rec || rec._hydrated) return rec;
      const w = rec.width;
      const h = rec.height;
      const origCanvas = createOffscreenCanvas(w, h);
      const origCtx = origCanvas.getContext("2d", { willReadFrequently: true });
      const editCanvas = createOffscreenCanvas(w, h);
      const editCtx = editCanvas.getContext("2d", { willReadFrequently: true });

      origCtx.clearRect(0, 0, w, h);
      origCtx.imageSmoothingEnabled = !rec.exactAtlasScale;
      if (!rec.exactAtlasScale) origCtx.imageSmoothingQuality = "high";
      if (this._atlasImg && rec.sw > 0 && rec.sh > 0) {
        origCtx.drawImage(this._atlasImg, rec.sx, rec.sy, rec.sw, rec.sh, 0, 0, w, h);
      }

      editCtx.clearRect(0, 0, w, h);
      editCtx.imageSmoothingEnabled = false;
      editCtx.drawImage(origCanvas, 0, 0);

      rec.origCanvas = origCanvas;
      rec.origCtx = origCtx;
      rec.editCanvas = editCanvas;
      rec.editCtx = editCtx;
      rec.origImageData = editCtx.getImageData(0, 0, w, h);
      rec._hydrated = true;
      return rec;
    }

    isReady() {
      return this._ready;
    }

    // -------------------------------------------------------------------------
    // Head Midline & Paired Part Helpers
    // -------------------------------------------------------------------------

    _getHeadCenterX() {
      const lm = this._rig && this._rig.landmarks;
      if (lm && lm.head && Array.isArray(lm.head.center) && Number.isFinite(lm.head.center[0])) {
        return lm.head.center[0];
      }
      return this._canvasW * 0.5;
    }

    getPairedPartId(partId) {
      return resolvePairedPartId(partId, this._buffers);
    }

    getMirroredPartPoint(partId, x, y) {
      const srcRec = this._buffers.get(partId || this._activePartId);
      if (!srcRec) return null;
      const pairId = this.getPairedPartId(srcRec.part.id);
      if (!pairId) return null;
      const dstRec = this._buffers.get(pairId);
      if (!dstRec) return null;
      const aw = Math.max(1, srcRec.width);
      const ah = Math.max(1, srcRec.height);
      const pw = Math.max(1, dstRec.width);
      const ph = Math.max(1, dstRec.height);
      return {
        partId: pairId,
        x: (pw - 1) - x * (pw / aw),
        y: y * (ph / ah),
      };
    }

    getPartnerThumbnail(maxDim = DEFAULT_THUMB_DIM) {
      if (!this._activePartId) return "";
      const pairId = this.getPairedPartId(this._activePartId);
      if (!pairId) return "";
      return this.getPartThumbnail(pairId, maxDim);
    }

    setPartnerPreviewCanvas(canvas) {
      this._partnerPreviewCanvas = canvas || null;
      if (this._partnerPreviewCanvas) {
        this.renderPartnerPreview(this._partnerPreviewCanvas);
      }
    }

    renderPartnerPreview(previewCanvas) {
      const canvas = previewCanvas || this._partnerPreviewCanvas;
      if (!canvas) return false;
      const ctx = canvas.getContext("2d");
      if (!ctx) return false;
      const w = canvas.width || 96;
      const h = canvas.height || 96;

      // Subtle checkerboard background
      const sq = 8;
      for (let y = 0; y < h; y += sq) {
        for (let x = 0; x < w; x += sq) {
          const even = (((x / sq) | 0) + ((y / sq) | 0)) % 2 === 0;
          ctx.fillStyle = even ? "#252b3b" : "#1a1f2d";
          ctx.fillRect(x, y, sq, sq);
        }
      }

      if (!this._ready || !this._activePartId) return false;
      const pairId = this.getPairedPartId(this._activePartId);
      if (!pairId) return false;
      const pairRec = this._buffers.get(pairId);
      if (!pairRec) return false;

      const pad = 6;
      const availW = Math.max(8, w - pad * 2);
      const availH = Math.max(8, h - pad * 2);
      const scale = Math.min(availW / pairRec.width, availH / pairRec.height);
      const dw = Math.max(1, pairRec.width * scale);
      const dh = Math.max(1, pairRec.height * scale);
      const ox = (w - dw) * 0.5;
      const oy = (h - dh) * 0.5;

      ctx.save();
      ctx.imageSmoothingEnabled = scale < 2.0;
      if (ctx.imageSmoothingEnabled) ctx.imageSmoothingQuality = "high";
      ctx.drawImage(pairRec.editCanvas, 0, 0, pairRec.width, pairRec.height, ox, oy, dw, dh);

      // Subtle part frame
      ctx.strokeStyle = this._symmetry === "paired_lr"
        ? "rgba(56, 189, 248, 0.55)"
        : "rgba(148, 163, 184, 0.30)";
      ctx.lineWidth = 1;
      ctx.strokeRect(Math.floor(ox) + 0.5, Math.floor(oy) + 0.5, Math.round(dw), Math.round(dh));

      // Live mirrored brush cursor indicator when paired_lr is active
      if (this._symmetry === "paired_lr" && this._cursor.inside && !this._panning && !this._spaceHeld && this._tool !== "pan" && this._tool !== "eyedropper") {
        const mp = this.getMirroredPartPoint(this._activePartId, this._cursor.partX, this._cursor.partY);
        if (mp) {
          const cx = ox + mp.x * scale;
          const cy = oy + mp.y * scale;
          const rad = Math.max(2.0, this._size * 0.5 * scale);
          if (cx + rad >= 0 && cy + rad >= 0 && cx - rad <= w && cy - rad <= h) {
            ctx.strokeStyle = "rgba(0, 0, 0, 0.72)";
            ctx.lineWidth = 2.2;
            ctx.beginPath();
            ctx.arc(cx, cy, rad, 0, Math.PI * 2);
            ctx.stroke();

            ctx.strokeStyle = this._tool === "erase" ? "#fb7185" : "#38bdf8";
            ctx.lineWidth = 1.25;
            ctx.beginPath();
            ctx.arc(cx, cy, rad, 0, Math.PI * 2);
            ctx.stroke();
          }
        }
      }
      ctx.restore();
      return true;
    }

    // -------------------------------------------------------------------------
    // Part Descriptors, Buffers & Thumbnails
    // -------------------------------------------------------------------------

    getPartThumbnail(partId, maxDim = DEFAULT_THUMB_DIM) {
      const rec = this._rawBufferGet ? this._rawBufferGet(partId) : this._buffers.get(partId);
      if (!rec) return "";
      const targetDim = Math.max(24, Math.min(256, Math.round(maxDim || DEFAULT_THUMB_DIM)));
      if (rec.thumbUrl && rec.thumbDim === targetDim) return rec.thumbUrl;

      const scale = Math.min(targetDim / rec.width, targetDim / rec.height);
      const dw = Math.max(1, Math.round(rec.width * scale));
      const dh = Math.max(1, Math.round(rec.height * scale));
      const c = createOffscreenCanvas(targetDim, targetDim);
      const ctx = c.getContext("2d");
      ctx.clearRect(0, 0, targetDim, targetDim);
      // Keep tiny layers (nose, highlight, lashes) crisp when zoomed up for thumbnail
      ctx.imageSmoothingEnabled = scale < 1.0;
      if (ctx.imageSmoothingEnabled) ctx.imageSmoothingQuality = "high";
      const ox = Math.floor((targetDim - dw) * 0.5);
      const oy = Math.floor((targetDim - dh) * 0.5);
      if (rec._hydrated && rec.editCanvas) {
        ctx.drawImage(rec.editCanvas, 0, 0, rec.width, rec.height, ox, oy, dw, dh);
      } else if (this._atlasImg && rec.sw > 0 && rec.sh > 0) {
        ctx.drawImage(this._atlasImg, rec.sx, rec.sy, rec.sw, rec.sh, ox, oy, dw, dh);
      }

      rec.thumbUrl = c.toDataURL("image/png");
      rec.thumbDim = targetDim;
      return rec.thumbUrl;
    }

    _invalidateThumb(partId) {
      const rec = this._rawBufferGet ? this._rawBufferGet(partId) : this._buffers.get(partId);
      if (rec) {
        rec.thumbUrl = null;
        rec.thumbDim = 0;
      }
      if (this._partSwatchesCache) {
        this._partSwatchesCache.delete(partId);
      }
    }

    getPartInfo(partId) {
      const rec = this._rawBufferGet ? this._rawBufferGet(partId) : this._buffers.get(partId);
      if (!rec) return null;
      const pairedId = this.getPairedPartId(partId);
      const pairedRec = pairedId ? (this._rawBufferGet ? this._rawBufferGet(pairedId) : this._buffers.get(pairedId)) : null;
      return {
        id: rec.part.id,
        name: rec.part.name || rec.part.id,
        group: rec.part.group || "Other",
        role: rec.part.role || rec.part.id,
        z: rec.part.z,
        width: rec.width,
        height: rec.height,
        bbox: rec.part.bbox ? rec.part.bbox.slice() : [0, 0, rec.width, rec.height],
        atlas_rect: rec.part.atlas_rect ? rec.part.atlas_rect.slice() : [0, 0, rec.width, rec.height],
        pairedId,
        pairedName: pairedRec ? (pairedRec.part.name || pairedRec.part.id) : null,
        modified: this._modifiedSet.has(partId),
        unsaved: this._unsavedSet.has(partId),
        thumbnail: this.getPartThumbnail(partId),
      };
    }

    getParts() {
      return this._partOrder.map((id) => this.getPartInfo(id)).filter(Boolean);
    }

    getPartCanvas(partId) {
      const rec = this._buffers.get(partId || this._activePartId);
      return rec ? rec.editCanvas : null;
    }

    getOriginalCanvas(partId) {
      const rec = this._buffers.get(partId || this._activePartId);
      return rec ? rec.origCanvas : null;
    }

    getPixelRGBA(partId, x, y) {
      const rec = this._buffers.get(partId || this._activePartId);
      if (!rec) return [0, 0, 0, 0];
      const ix = Math.floor(x);
      const iy = Math.floor(y);
      if (ix < 0 || iy < 0 || ix >= rec.width || iy >= rec.height) return [0, 0, 0, 0];
      const d = rec.editCtx.getImageData(ix, iy, 1, 1).data;
      return [d[0], d[1], d[2], d[3]];
    }

    getModifiedPartIds() {
      return Array.from(this._modifiedSet);
    }

    getUnsavedPartIds() {
      return Array.from(this._unsavedSet);
    }

    isPartModified(partId) {
      return this._modifiedSet.has(partId);
    }

    markSaved(partIds) {
      if (Array.isArray(partIds)) {
        for (const id of partIds) this._unsavedSet.delete(id);
      } else {
        this._unsavedSet.clear();
      }
      this._emitStateChange();
    }

    _recomputePartModifiedFlag(partId, knownImageData) {
      const rec = this._buffers.get(partId);
      if (!rec) return false;
      const cur = knownImageData || rec.editCtx.getImageData(0, 0, rec.width, rec.height);
      const same = imageDataEqual(cur, rec.origImageData);
      if (same) {
        this._modifiedSet.delete(partId);
        this._unsavedSet.delete(partId);
      } else {
        this._modifiedSet.add(partId);
        this._unsavedSet.add(partId);
      }
      return !same;
    }

    // -------------------------------------------------------------------------
    // Active Part, Tool, Brush, Symmetry & Viewport Setters
    // -------------------------------------------------------------------------

    selectPart(partId, opts) {
      if (!this._buffers.has(partId)) return false;
      if (this._stroke) this._endStroke();
      if (this._smudge) this._endSmudge();
      if (this._liquify) this._endLiquify();
      if (this._transform) this.commitTransform({ keepTool: true });
      const shouldFit = !opts || opts.fit !== false;
      this._activePartId = partId;

      // Smart auto-pair default: opening any paired part (eyes, brows, ears, side hair)
      // immediately mirrors strokes to its opposite partner unless user explicitly turned it off.
      const hasPair = !!this.getPairedPartId(partId);
      if (hasPair) {
        if (this._symmetry === "off" && !this._userDisabledAutoPair) {
          this._symmetry = "paired_lr";
          this._autoSwitchedPaired = true;
        }
      } else if (this._symmetry === "paired_lr" && this._autoSwitchedPaired) {
        this._symmetry = "off";
        this._autoSwitchedPaired = false;
      }

      if (this._tool === "transform") {
        this._initTransformSession();
      }

      if (shouldFit) {
        if (this._viewW > 0 && this._viewH > 0) {
          this.fitToView();
        } else {
          this._hasFittedOnce = false;
        }
      } else {
        this.render();
      }
      this._emitStateChange();
      return true;
    }

    getActivePartId() {
      return this._activePartId;
    }

    setTool(tool) {
      if (!TOOLS.includes(tool)) return;
      if (this._stroke) this._endStroke();
      if (this._smudge) this._endSmudge();
      if (this._liquify) this._endLiquify();
      if (this._tool === "transform" && tool !== "transform" && this._transform) {
        this.commitTransform({ keepTool: true });
      }
      this._tool = tool;
      if (tool === "transform") {
        this._initTransformSession();
      }
      this._updateCanvasCursor();
      this._scheduleRender();
      this._emitStateChange();
    }

    setSmudgeStrength(strength) {
      const v = Number(strength);
      this._smudgeStrength = clamp(Number.isFinite(v) ? v : 0.65, 0.10, 0.96);
      this._scheduleRender();
      this._emitStateChange();
    }

    setHalftonePitch(pitch) {
      const v = Number(pitch);
      this._halftonePitch = Math.round(clamp(Number.isFinite(v) ? v : 14, 4, 36));
      this._halftonePatternCache.clear();
      this._scheduleRender();
      this._emitStateChange();
    }

    setLiquifyMode(mode) {
      if (!LIQUIFY_MODES.includes(mode)) return;
      this._liquifyMode = mode;
      this._scheduleRender();
      this._emitStateChange();
    }

    setLiquifyStrength(strength) {
      const v = Number(strength);
      this._liquifyStrength = clamp(Number.isFinite(v) ? v : 0.50, 0.05, 1.0);
      this._scheduleRender();
      this._emitStateChange();
    }

    setLiquifySize(size) {
      const v = Number(size);
      this._liquifySize = Math.round(clamp(Number.isFinite(v) ? v : 60, 12, this._maxLiquifySize));
      this._scheduleRender();
      this._emitStateChange();
    }

    setAlphaLock(enabled) {
      this._alphaLock = !!enabled;
      this._scheduleRender();
      this._emitStateChange();
    }

    getAlphaLock() {
      return this._alphaLock;
    }

    setCompareOriginal(enabled) {
      const next = !!enabled;
      if (this._compareOriginal === next) return;
      this._compareOriginal = next;
      this._scheduleRender();
      this._emitStateChange();
    }

    getCompareOriginal() {
      return this._compareOriginal;
    }

    setBrushPreset(preset, applyDefaultHardness = true) {
      if (!PRESETS.includes(preset)) return;
      this._preset = preset;
      if (applyDefaultHardness && PRESET_DEFAULTS[preset]) {
        this._hardness = PRESET_DEFAULTS[preset].defaultHardness;
      }
      this._dabCacheKey = "";
      this._scheduleRender();
      this._emitStateChange();
    }

    setBrushSize(size) {
      const v = clamp(Number(size) || 1, 1, this._maxBrushSize);
      this._size = Math.round(v * 2) / 2;
      this._dabCacheKey = "";
      this._scheduleRender();
      this._emitStateChange();
    }

    setBrushHardness(hardness) {
      this._hardness = clamp(Number(hardness), 0, 1);
      if (!Number.isFinite(this._hardness)) this._hardness = 0.9;
      this._dabCacheKey = "";
      this._scheduleRender();
      this._emitStateChange();
    }

    setBrushOpacity(opacity) {
      const v = Number(opacity);
      this._opacity = clamp(Number.isFinite(v) ? v : 1.0, 0.05, 1.0);
      this._scheduleRender();
      this._emitStateChange();
    }

    setBrushStabilize(stabilize) {
      const v = Number(stabilize);
      this._stabilize = clamp(Number.isFinite(v) ? v : 0.35, 0.0, 1.0);
      this._scheduleRender();
      this._emitStateChange();
    }

    setBrushStreamline(streamline) {
      const v = Number(streamline);
      this._streamline = clamp(Number.isFinite(v) ? v : 0.30, 0.0, 1.0);
      this._scheduleRender();
      this._emitStateChange();
    }

    setColor(hex) {
      this._color = normalizeHex(hex);
      this._recordRecentColor(this._color);
      this._dabCacheKey = "";
      this._scheduleRender();
      this._emitStateChange();
    }

    setSymmetry(mode) {
      if (!SYMMETRY_MODES.includes(mode)) return;
      this._symmetry = mode;
      this._autoSwitchedPaired = false;
      if (mode === "paired_lr") {
        this._userDisabledAutoPair = false;
      } else if (mode === "off" && this._activePartId && this.getPairedPartId(this._activePartId)) {
        this._userDisabledAutoPair = true;
      }
      this._scheduleRender();
      this._emitStateChange();
    }

    setShowSymmetryGuide(show) {
      this._showSymmetryGuide = !!show;
      this._scheduleRender();
      this._emitStateChange();
    }

    setBackdrop(mode) {
      if (!BACKDROPS.includes(mode)) return;
      this._backdrop = mode;
      this._scheduleRender();
      this._emitStateChange();
    }

    setOnionSkin(enabled, opacity) {
      this._onionSkin = !!enabled;
      if (opacity !== undefined && opacity !== null) {
        this._onionOpacity = clamp(Number(opacity) || 0, 0, 0.75);
      }
      this._scheduleRender();
      this._emitStateChange();
    }

    setOnionOpacity(opacity) {
      const v = Number(opacity);
      this._onionOpacity = clamp(Number.isFinite(v) ? v : 0.30, 0, 0.75);
      if (this._onionOpacity > 0 && !this._onionSkin) {
        this._onionSkin = true;
      }
      this._scheduleRender();
      this._emitStateChange();
    }

    setShowPixelGrid(enabled) {
      this._showPixelGrid = !!enabled;
      this._scheduleRender();
      this._emitStateChange();
    }

    exportSettings() {
      return {
        tool: ["paint", "erase", "smudge", "restore", "liquify"].includes(this._tool) ? this._tool : "paint",
        preset: this._preset,
        halftonePitch: this._halftonePitch,
        size: this._size,
        hardness: this._hardness,
        opacity: this._opacity,
        stabilize: this._stabilize,
        streamline: this._streamline,
        smudgeStrength: this._smudgeStrength,
        liquifyMode: this._liquifyMode,
        liquifySize: this._liquifySize,
        liquifyStrength: this._liquifyStrength,
        alphaLock: this._alphaLock,
        symmetry: this._symmetry,
        autoPairEnabled: !this._userDisabledAutoPair,
        showSymmetryGuide: this._showSymmetryGuide,
        backdrop: this._backdrop,
        onionSkin: this._onionSkin,
        onionOpacity: this._onionOpacity,
        showPixelGrid: this._showPixelGrid,
        color: this._color,
        recentColors: this.getRecentColors ? this.getRecentColors() : [],
        activePartId: this._activePartId,
      };
    }

    applySettings(cfg, opts) {
      if (!cfg || typeof cfg !== "object") return false;
      const silent = !!(opts && opts.silent);
      if (this._stroke) this._endStroke();
      if (this._smudge) this._endSmudge();
      if (this._liquify) this._endLiquify();
      if (this._transform) this.cancelTransform({ keepTool: true });

      if (typeof cfg.autoPairEnabled === "boolean") {
        this._userDisabledAutoPair = !cfg.autoPairEnabled;
      }
      if (cfg.activePartId && this._buffers.has(cfg.activePartId) && cfg.activePartId !== this._activePartId) {
        this._activePartId = cfg.activePartId;
      }
      if (cfg.tool && ["paint", "erase", "smudge", "restore", "liquify"].includes(cfg.tool)) {
        this._tool = cfg.tool;
      }
      if (cfg.preset && PRESETS.includes(cfg.preset)) {
        this._preset = cfg.preset;
      }
      if (Number.isFinite(Number(cfg.halftonePitch))) {
        this._halftonePitch = Math.round(clamp(Number(cfg.halftonePitch), 4, 36));
        this._halftonePatternCache.clear();
      }
      if (Number.isFinite(Number(cfg.size))) {
        this._size = Math.round(clamp(Number(cfg.size), 1, this._maxBrushSize) * 2) / 2;
      }
      if (Number.isFinite(Number(cfg.hardness))) {
        this._hardness = clamp(Number(cfg.hardness), 0, 1);
      }
      if (Number.isFinite(Number(cfg.opacity))) {
        this._opacity = clamp(Number(cfg.opacity), 0.05, 1.0);
      }
      if (Number.isFinite(Number(cfg.stabilize))) {
        this._stabilize = clamp(Number(cfg.stabilize), 0, 1);
      }
      if (Number.isFinite(Number(cfg.streamline))) {
        this._streamline = clamp(Number(cfg.streamline), 0, 1);
      }
      if (Number.isFinite(Number(cfg.smudgeStrength))) {
        this._smudgeStrength = clamp(Number(cfg.smudgeStrength), 0.10, 0.96);
      }
      if (cfg.liquifyMode && LIQUIFY_MODES.includes(cfg.liquifyMode)) {
        this._liquifyMode = cfg.liquifyMode;
      }
      if (Number.isFinite(Number(cfg.liquifySize))) {
        this._liquifySize = Math.round(clamp(Number(cfg.liquifySize), 12, this._maxLiquifySize));
      }
      if (Number.isFinite(Number(cfg.liquifyStrength))) {
        this._liquifyStrength = clamp(Number(cfg.liquifyStrength), 0.05, 1.0);
      }
      if (typeof cfg.alphaLock === "boolean") {
        this._alphaLock = cfg.alphaLock;
      }
      if (cfg.symmetry && SYMMETRY_MODES.includes(cfg.symmetry)) {
        this._symmetry = cfg.symmetry;
        this._autoSwitchedPaired = false;
      }
      if (typeof cfg.showSymmetryGuide === "boolean") {
        this._showSymmetryGuide = cfg.showSymmetryGuide;
      }
      if (cfg.backdrop && BACKDROPS.includes(cfg.backdrop)) {
        this._backdrop = cfg.backdrop;
      }
      if (typeof cfg.onionSkin === "boolean") {
        this._onionSkin = cfg.onionSkin;
      }
      if (Number.isFinite(Number(cfg.onionOpacity))) {
        this._onionOpacity = clamp(Number(cfg.onionOpacity), 0, 0.75);
      }
      if (typeof cfg.showPixelGrid === "boolean") {
        this._showPixelGrid = cfg.showPixelGrid;
      }
      if (Array.isArray(cfg.recentColors)) {
        this._recentColors = cfg.recentColors
          .filter((c) => typeof c === "string")
          .map((c) => normalizeHex(c))
          .slice(0, 8);
      }
      if (typeof cfg.color === "string") {
        this._color = normalizeHex(cfg.color);
      }
      this._dabCacheKey = "";
      this._updateCanvasCursor();
      if (this._viewW > 0 && this._viewH > 0) {
        this.fitToView();
      } else {
        this._scheduleRender();
      }
      if (!silent) this._emitStateChange();
      return true;
    }

    resetSettingsToDefaults() {
      this._tool = "paint";
      this._preset = "hard";
      this._halftonePitch = Math.round(clamp(4.0 * this._resScale, 6, 22));
      this._halftonePatternCache.clear();
      this._size = Math.round(clamp(10 * this._resScale, 4, this._maxBrushSize));
      this._hardness = PRESET_DEFAULTS.hard.defaultHardness;
      this._opacity = 1.0;
      this._stabilize = 0.35;
      this._streamline = 0.30;
      this._smudgeStrength = 0.65;
      this._liquifyMode = "push";
      this._liquifyStrength = 0.50;
      this._liquifySize = Math.round(clamp(44 * this._resScale, 28, this._maxLiquifySize));
      this._alphaLock = false;
      this._userDisabledAutoPair = false;
      const hasPair = !!(this._activePartId && this.getPairedPartId(this._activePartId));
      this._symmetry = hasPair ? "paired_lr" : "off";
      this._autoSwitchedPaired = hasPair;
      this._showSymmetryGuide = true;
      this._backdrop = "checker";
      this._onionSkin = false;
      this._onionOpacity = 0.30;
      this._showPixelGrid = true;
      this._dabCacheKey = "";
      this._updateCanvasCursor();
      this._scheduleRender();
      this._emitStateChange();
      return true;
    }

    // -------------------------------------------------------------------------
    // Viewport Sizing, Zoom, Pan & Coordinate Conversions
    // -------------------------------------------------------------------------

    resize() {
      if (!this._canvas) return;
      const rect = this._canvas.getBoundingClientRect();
      const cssW = Math.round(rect.width || this._canvas.clientWidth || 0);
      const cssH = Math.round(rect.height || this._canvas.clientHeight || 0);
      if (cssW <= 0 || cssH <= 0) return;

      const dpr = Math.min(global.devicePixelRatio || 1, 2);
      this._viewW = cssW;
      this._viewH = cssH;
      this._dpr = dpr;

      const targetW = Math.round(cssW * dpr);
      const targetH = Math.round(cssH * dpr);
      if (this._canvas.width !== targetW || this._canvas.height !== targetH) {
        this._canvas.width = targetW;
        this._canvas.height = targetH;
      }

      if (!this._hasFittedOnce && this._ready && this._activePartId) {
        this.fitToView();
      } else {
        this.render();
      }
    }

    fitToView(paddingPx = 44) {
      const rec = this._buffers.get(this._activePartId);
      if (!rec) return;
      if (this._viewW <= 0 || this._viewH <= 0) {
        this.resize();
      }
      if (this._viewW <= 0 || this._viewH <= 0) {
        this._hasFittedOnce = false;
        return;
      }
      const pad = Math.max(12, Math.min(paddingPx, Math.min(this._viewW, this._viewH) * 0.22));
      const padTop = Math.min(54, Math.max(38, pad));
      const padBottom = Math.max(14, Math.round(pad * 0.65));
      const availW = Math.max(32, this._viewW - pad * 2);
      const availH = Math.max(32, this._viewH - padTop - padBottom);
      const fitZoom = Math.min(availW / rec.width, availH / rec.height);
      this._zoom = clamp(fitZoom, MIN_ZOOM, MAX_ZOOM);
      this._panX = 0;
      this._panY = Math.round((padTop - padBottom) * 0.5);
      this._hasFittedOnce = true;
      this.render();
      this._emitStateChange();
    }

    resetView() {
      this.fitToView();
    }

    setZoom(newZoom, anchorCssX, anchorCssY) {
      const clamped = clamp(Number(newZoom) || 1.0, MIN_ZOOM, MAX_ZOOM);
      const rec = this._buffers.get(this._activePartId);
      if (rec && Number.isFinite(anchorCssX) && Number.isFinite(anchorCssY) && this._viewW > 0) {
        const before = this._viewportCssToPart(anchorCssX, anchorCssY);
        this._zoom = clamped;
        const afterVx = this._partToViewportCssX(before.x);
        const afterVy = this._partToViewportCssY(before.y);
        this._panX += (anchorCssX - afterVx);
        this._panY += (anchorCssY - afterVy);
      } else {
        this._zoom = clamped;
      }
      this._hasFittedOnce = true;
      this._scheduleRender();
      this._emitStateChange();
    }

    zoomBy(factor, anchorCssX, anchorCssY) {
      this.setZoom(this._zoom * (Number(factor) || 1.0), anchorCssX, anchorCssY);
    }

    getZoom() {
      return this._zoom;
    }

    setPan(x, y) {
      this._panX = Number(x) || 0;
      this._panY = Number(y) || 0;
      this._scheduleRender();
    }

    _partToViewportCssX(px) {
      const rec = this._buffers.get(this._activePartId);
      const pw = rec ? rec.width : 1;
      return this._viewW * 0.5 + this._panX + (px - pw * 0.5) * this._zoom;
    }

    _partToViewportCssY(py) {
      const rec = this._buffers.get(this._activePartId);
      const ph = rec ? rec.height : 1;
      return this._viewH * 0.5 + this._panY + (py - ph * 0.5) * this._zoom;
    }

    _viewportCssToPart(vx, vy) {
      const rec = this._buffers.get(this._activePartId);
      const pw = rec ? rec.width : 1;
      const ph = rec ? rec.height : 1;
      return {
        x: (vx - this._viewW * 0.5 - this._panX) / this._zoom + pw * 0.5,
        y: (vy - this._viewH * 0.5 - this._panY) / this._zoom + ph * 0.5,
      };
    }

    partToViewport(partX, partY) {
      return {
        x: this._partToViewportCssX(partX),
        y: this._partToViewportCssY(partY),
      };
    }

    viewportToPart(clientX, clientY) {
      if (!this._canvas) return { x: 0, y: 0 };
      const rect = this._canvas.getBoundingClientRect();
      return this._viewportCssToPart(clientX - rect.left, clientY - rect.top);
    }

    // -------------------------------------------------------------------------
    // Live WebGL2 Atlas Texture Sync (Premultiplied Alpha + Mipmap)
    // -------------------------------------------------------------------------

    _getUploadScratch(w, h) {
      if (!this._uploadScratch) {
        this._uploadScratch = createOffscreenCanvas(w, h);
      } else if (this._uploadScratch.width !== w || this._uploadScratch.height !== h) {
        this._uploadScratch.width = w;
        this._uploadScratch.height = h;
      }
      return this._uploadScratch;
    }

    syncPartToWebGL(partId, generateMipmap = true) {
      if (!this._gl || !this._atlasTex || !this._ready) return false;
      const rec = this._buffers.get(partId || this._activePartId);
      if (!rec) return false;

      const gl = this._gl;
      const part = rec.part;
      const imgW = this._atlasImgW;
      const imgH = this._atlasImgH;
      const atlasW = this._atlasW;
      const atlasH = this._atlasH;

      const prevActiveTex = gl.getParameter(gl.ACTIVE_TEXTURE);
      gl.activeTexture(gl.TEXTURE0);
      const prevTex = gl.getParameter(gl.TEXTURE_BINDING_2D);
      const prevPremult = gl.getParameter(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL);
      const prevFlipY = gl.getParameter(gl.UNPACK_FLIP_Y_WEBGL);

      gl.bindTexture(gl.TEXTURE_2D, this._atlasTex);
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);

      if (imgW === atlasW && imgH === atlasH && part.atlas_rect) {
        const rx = Math.round(part.atlas_rect[0]);
        const ry = Math.round(part.atlas_rect[1]);
        if (rx >= 0 && ry >= 0 && rx + rec.width <= imgW && ry + rec.height <= imgH) {
          gl.texSubImage2D(gl.TEXTURE_2D, 0, rx, ry, gl.RGBA, gl.UNSIGNED_BYTE, rec.editCanvas);
        }
      } else {
        const u0 = part.uv ? part.uv[0] : (part.atlas_rect[0] / atlasW);
        const v0 = part.uv ? part.uv[1] : (part.atlas_rect[1] / atlasH);
        const u1 = part.uv ? part.uv[2] : ((part.atlas_rect[0] + part.atlas_rect[2]) / atlasW);
        const v1 = part.uv ? part.uv[3] : ((part.atlas_rect[1] + part.atlas_rect[3]) / atlasH);

        const fx0 = u0 * imgW;
        const fy0 = v0 * imgH;
        const fx1 = u1 * imgW;
        const fy1 = v1 * imgH;

        const dx = clamp(Math.floor(fx0), 0, imgW - 1);
        const dy = clamp(Math.floor(fy0), 0, imgH - 1);
        const dx1 = clamp(Math.ceil(fx1), dx + 1, imgW);
        const dy1 = clamp(Math.ceil(fy1), dy + 1, imgH);
        const dw = dx1 - dx;
        const dh = dy1 - dy;

        const scratch = this._getUploadScratch(dw, dh);
        const sctx = scratch.getContext("2d");
        sctx.clearRect(0, 0, dw, dh);
        sctx.imageSmoothingEnabled = true;
        sctx.imageSmoothingQuality = "high";
        sctx.drawImage(
          rec.editCanvas,
          0, 0, rec.width, rec.height,
          fx0 - dx, fy0 - dy, Math.max(0.5, fx1 - fx0), Math.max(0.5, fy1 - fy0)
        );
        gl.texSubImage2D(gl.TEXTURE_2D, 0, dx, dy, gl.RGBA, gl.UNSIGNED_BYTE, scratch);
      }

      if (generateMipmap) {
        gl.generateMipmap(gl.TEXTURE_2D);
      }

      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, prevPremult);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, prevFlipY);
      gl.bindTexture(gl.TEXTURE_2D, prevTex);
      gl.activeTexture(prevActiveTex);
      return true;
    }

    syncAllToWebGL() {
      if (!this._gl || !this._atlasTex || !this._ready) return false;
      for (const id of this._partOrder) {
        this.syncPartToWebGL(id, false);
      }
      const gl = this._gl;
      const prevActiveTex = gl.getParameter(gl.ACTIVE_TEXTURE);
      gl.activeTexture(gl.TEXTURE0);
      const prevTex = gl.getParameter(gl.TEXTURE_BINDING_2D);
      gl.bindTexture(gl.TEXTURE_2D, this._atlasTex);
      gl.generateMipmap(gl.TEXTURE_2D);
      gl.bindTexture(gl.TEXTURE_2D, prevTex);
      gl.activeTexture(prevActiveTex);
      return true;
    }

    _queueGlSync(partIds) {
      if (!this._gl || !this._atlasTex) return;
      for (const id of partIds) this._pendingGlSyncIds.add(id);
      if (this._glSyncRaf) return;
      this._glSyncRaf = requestAnimationFrame(() => {
        this._glSyncRaf = 0;
        this._flushGlSync();
      });
    }

    _flushGlSync() {
      if (this._glSyncRaf) {
        cancelAnimationFrame(this._glSyncRaf);
        this._glSyncRaf = 0;
      }
      if (!this._gl || !this._atlasTex || this._pendingGlSyncIds.size === 0) return;
      const ids = Array.from(this._pendingGlSyncIds);
      this._pendingGlSyncIds.clear();
      for (let i = 0; i < ids.length; i++) {
        this.syncPartToWebGL(ids[i], i === ids.length - 1);
      }
    }

    // -------------------------------------------------------------------------
    // Stroke Engine (Paint / Erase / Restore + 4 Presets + 4 Symmetry Modes)
    // -------------------------------------------------------------------------

    _getCachedDab(preset, size, hardness, colorHex) {
      const qSize = Math.max(1, Math.round(size * 4) / 4);
      const qHard = Math.round(hardness * 100);
      const key = `${preset}|${qSize}|${qHard}|${colorHex}`;
      if (this._dabCacheKey === key && this._dabCacheCanvas) {
        return this._dabCacheCanvas;
      }
      this._dabCacheKey = key;
      this._dabCacheCanvas = buildDabCanvas(preset, qSize, hardness, hexToRgb(colorHex));
      return this._dabCacheCanvas;
    }

    _getRestoreScratch(w, h) {
      if (!this._restoreScratch) {
        this._restoreScratch = createOffscreenCanvas(w, h);
      } else if (this._restoreScratch.width !== w || this._restoreScratch.height !== h) {
        this._restoreScratch.width = w;
        this._restoreScratch.height = h;
      }
      return this._restoreScratch;
    }

    _makeStrokeTarget(partId) {
      const rec = this._buffers.get(partId);
      if (!rec) return null;
      const before = rec.editCtx.getImageData(0, 0, rec.width, rec.height);
      const baseCanvas = createOffscreenCanvas(rec.width, rec.height);
      baseCanvas.getContext("2d").drawImage(rec.editCanvas, 0, 0);
      const maskCanvas = createOffscreenCanvas(rec.width, rec.height);
      const maskCtx = maskCanvas.getContext("2d");
      return {
        partId,
        rec,
        before,
        baseCanvas,
        maskCanvas,
        maskCtx,
        dirty: false,
      };
    }

    _stampMaskDab(target, x, y, effSize, preset, hardness, tool, colorHex, flowAlpha) {
      const mctx = target.maskCtx;
      const w = target.rec.width;
      const h = target.rec.height;
      const r = effSize * 0.5 + 2;
      if (x + r < 0 || y + r < 0 || x - r > w || y - r > h) return false;

      if (preset === "pixel") {
        const s = Math.max(1, Math.round(effSize));
        const px = Math.floor(x - s * 0.5);
        const py = Math.floor(y - s * 0.5);
        mctx.save();
        mctx.globalAlpha = flowAlpha;
        mctx.fillStyle = tool === "paint" ? colorHex : "#ffffff";
        mctx.fillRect(px, py, s, s);
        mctx.restore();
        target.dirty = true;
        return true;
      }

      const dabColor = tool === "paint" ? colorHex : "#ffffff";
      const dab = this._getCachedDab(preset, effSize, hardness, dabColor);
      mctx.save();
      mctx.globalAlpha = flowAlpha;
      mctx.drawImage(dab, x - dab.width * 0.5, y - dab.height * 0.5);
      mctx.restore();
      target.dirty = true;
      return true;
    }

    _stampPixelSymmetryPair(primaryTarget, mirrorTarget, x, y, stroke) {
      const s = Math.max(1, Math.round(stroke.size));
      const px = Math.floor(x - s * 0.5);
      const py = Math.floor(y - s * 0.5);
      const fill = stroke.tool === "paint" ? stroke.color : "#ffffff";

      // Primary pixel square
      if (px + s > 0 && py + s > 0 && px < primaryTarget.rec.width && py < primaryTarget.rec.height) {
        primaryTarget.maskCtx.fillStyle = fill;
        primaryTarget.maskCtx.fillRect(px, py, s, s);
        primaryTarget.dirty = true;
      }

      if (stroke.symmetry === "part_x") {
        const mpx = primaryTarget.rec.width - px - s;
        if (mpx + s > 0 && py + s > 0 && mpx < primaryTarget.rec.width && py < primaryTarget.rec.height) {
          primaryTarget.maskCtx.fillStyle = fill;
          primaryTarget.maskCtx.fillRect(mpx, py, s, s);
          primaryTarget.dirty = true;
        }
      } else if (stroke.symmetry === "canvas_x") {
        const axisLocalX = stroke.headCx - primaryTarget.rec.part.bbox[0];
        const mpx = Math.round(2 * axisLocalX) - px - s;
        if (mpx + s > 0 && py + s > 0 && mpx < primaryTarget.rec.width && py < primaryTarget.rec.height) {
          primaryTarget.maskCtx.fillStyle = fill;
          primaryTarget.maskCtx.fillRect(mpx, py, s, s);
          primaryTarget.dirty = true;
        }
      } else if (stroke.symmetry === "paired_lr" && mirrorTarget) {
        const aw = Math.max(1, primaryTarget.rec.width);
        const ah = Math.max(1, primaryTarget.rec.height);
        const pw = Math.max(1, mirrorTarget.rec.width);
        const ph = Math.max(1, mirrorTarget.rec.height);
        const cx = px + s * 0.5;
        const cy = py + s * 0.5;
        const mcx = pw - cx * (pw / aw);
        const mcy = cy * (ph / ah);
        const mpx = Math.round(mcx - s * 0.5);
        const mpy = Math.round(mcy - s * 0.5);
        if (mpx + s > 0 && mpy + s > 0 && mpx < pw && mpy < ph) {
          mirrorTarget.maskCtx.fillStyle = fill;
          mirrorTarget.maskCtx.fillRect(mpx, mpy, s, s);
          mirrorTarget.dirty = true;
        }
      }
    }

    _stampWithSymmetry(stroke, x, y, effSize) {
      const primary = stroke.primary;
      const mirror = stroke.mirror;

      if (stroke.preset === "pixel") {
        this._stampPixelSymmetryPair(primary, mirror, x, y, stroke);
        return;
      }

      const flow = stroke.preset === "soft"
        ? clamp(0.24 + stroke.hardness * 0.30, 0.24, 0.55)
        : 1.0;

      // Primary dab
      this._stampMaskDab(
        primary, x, y, effSize,
        stroke.preset, stroke.hardness, stroke.tool, stroke.color, flow
      );

      // Mirrored dab
      if (stroke.symmetry === "part_x") {
        const mx = primary.rec.width - x;
        this._stampMaskDab(
          primary, mx, y, effSize,
          stroke.preset, stroke.hardness, stroke.tool, stroke.color, flow
        );
      } else if (stroke.symmetry === "canvas_x") {
        const axisLocalX = stroke.headCx - primary.rec.part.bbox[0];
        const mx = 2 * axisLocalX - x;
        this._stampMaskDab(
          primary, mx, y, effSize,
          stroke.preset, stroke.hardness, stroke.tool, stroke.color, flow
        );
      } else if (stroke.symmetry === "paired_lr" && mirror) {
        const aw = Math.max(1, primary.rec.width);
        const ah = Math.max(1, primary.rec.height);
        const pw = Math.max(1, mirror.rec.width);
        const ph = Math.max(1, mirror.rec.height);
        const mx = (pw - 1) - x * (pw / aw);
        const my = y * (ph / ah);
        this._stampMaskDab(
          mirror, mx, my, effSize,
          stroke.preset, stroke.hardness, stroke.tool, stroke.color, flow
        );
      }
    }

    _getHalftonePattern(ctx, colorHex, pitch, hardness) {
      const p = Math.max(4, Math.round(pitch || 14));
      const dotR = clamp(p * (0.16 + 0.24 * clamp(hardness, 0.15, 1.0)), 1.0, p * 0.44);
      const qR = Math.round(dotR * 10) / 10;
      const key = `${colorHex}|${p}|${qR}`;
      if (this._halftonePatternCache.has(key)) {
        return this._halftonePatternCache.get(key);
      }
      // Authentic 45-degree staggered manga screen-tone tile (seamless across entire part canvas)
      const tile = createOffscreenCanvas(p, p);
      const tctx = tile.getContext("2d");
      tctx.fillStyle = colorHex;
      const drawDot = (dx, dy) => {
        tctx.beginPath();
        tctx.arc(dx, dy, qR, 0, Math.PI * 2);
        tctx.fill();
      };
      drawDot(p * 0.25, p * 0.25);
      drawDot(p * 0.75, p * 0.75);
      // Wrap dots across borders when radius extends past tile edge
      if (qR > p * 0.25) {
        drawDot(p * 0.25 + p, p * 0.25);
        drawDot(p * 0.25, p * 0.25 + p);
        drawDot(p * 0.75 - p, p * 0.75);
        drawDot(p * 0.75, p * 0.75 - p);
      }
      const pat = ctx.createPattern(tile, "repeat");
      if (this._halftonePatternCache.size > 24) this._halftonePatternCache.clear();
      this._halftonePatternCache.set(key, pat);
      return pat;
    }

    _compositeStrokeTarget(target, tool, opacity, alphaLock, preset, color, hardness, halftonePitch) {
      if (!target || !target.dirty) return;
      const rec = target.rec;
      const ctx = rec.editCtx;
      const w = rec.width;
      const h = rec.height;

      // For canvas-locked 45-degree Halftone preset, clip seamless Ben-Day dot screen to stroke mask
      let strokeSource = target.maskCanvas;
      if (preset === "halftone") {
        const scratch = this._getRestoreScratch(w, h);
        const sctx = scratch.getContext("2d");
        sctx.save();
        sctx.globalCompositeOperation = "source-over";
        sctx.globalAlpha = 1.0;
        sctx.clearRect(0, 0, w, h);
        const pat = this._getHalftonePattern(
          sctx,
          tool === "paint" ? (color || this._color) : "#ffffff",
          halftonePitch || this._halftonePitch,
          hardness !== undefined ? hardness : this._hardness
        );
        sctx.fillStyle = pat || (tool === "paint" ? (color || this._color) : "#ffffff");
        sctx.fillRect(0, 0, w, h);
        sctx.globalCompositeOperation = "destination-in";
        sctx.drawImage(target.maskCanvas, 0, 0);
        sctx.restore();
        strokeSource = scratch;
      }

      ctx.save();
      ctx.globalCompositeOperation = "source-over";
      ctx.globalAlpha = 1.0;
      ctx.clearRect(0, 0, w, h);
      ctx.drawImage(target.baseCanvas, 0, 0);

      if (tool === "paint") {
        // Procreate-style Alpha Lock: "source-atop" preserves exact per-pixel alpha silhouette!
        ctx.globalCompositeOperation = alphaLock ? "source-atop" : "source-over";
        ctx.globalAlpha = opacity;
        ctx.drawImage(strokeSource, 0, 0);
      } else if (tool === "erase") {
        ctx.globalCompositeOperation = "destination-out";
        ctx.globalAlpha = opacity;
        ctx.drawImage(strokeSource, 0, 0);
      } else if (tool === "restore") {
        // Exact linear interpolation between baseCanvas and immutable origCanvas:
        //   out = (1 - w) * base + w * orig, handling both opaque & transparent originals!
        ctx.globalCompositeOperation = "destination-out";
        ctx.globalAlpha = opacity;
        ctx.drawImage(strokeSource, 0, 0);

        const scratch = createOffscreenCanvas(w, h);
        const sctx = scratch.getContext("2d");
        sctx.save();
        sctx.globalCompositeOperation = "source-over";
        sctx.globalAlpha = 1.0;
        sctx.drawImage(rec.origCanvas, 0, 0);
        sctx.globalCompositeOperation = "destination-in";
        sctx.globalAlpha = opacity;
        sctx.drawImage(strokeSource, 0, 0);
        sctx.restore();

        ctx.globalCompositeOperation = "lighter";
        ctx.globalAlpha = 1.0;
        ctx.drawImage(scratch, 0, 0);
      }
      ctx.restore();
    }

    _beginStroke(partX, partY, pressure, overrideOpts) {
      if (!this._ready || !this._activePartId) return false;
      const opts = overrideOpts || {};
      const tool = opts.tool || this._tool;
      if (tool !== "paint" && tool !== "erase" && tool !== "restore") return false;

      const preset = opts.preset || this._preset;
      const size = clamp(opts.size !== undefined ? opts.size : this._size, 1, this._maxBrushSize);
      const hardness = clamp(opts.hardness !== undefined ? opts.hardness : this._hardness, 0, 1);
      const opacity = clamp(opts.opacity !== undefined ? opts.opacity : this._opacity, 0.05, 1.0);
      const stabilize = clamp(opts.stabilize !== undefined ? opts.stabilize : this._stabilize, 0.0, 1.0);
      const streamline = clamp(opts.streamline !== undefined ? opts.streamline : this._streamline, 0.0, 1.0);
      const color = normalizeHex(opts.color || this._color);
      const symmetry = opts.symmetry || this._symmetry;
      const alphaLock = opts.alphaLock !== undefined ? !!opts.alphaLock : this._alphaLock;

      const primary = this._makeStrokeTarget(this._activePartId);
      if (!primary) return false;

      let mirror = null;
      if (symmetry === "paired_lr") {
        const pairId = this.getPairedPartId(this._activePartId);
        if (pairId && pairId !== this._activePartId) {
          mirror = this._makeStrokeTarget(pairId);
        }
      }

      const presetMeta = PRESET_DEFAULTS[preset] || PRESET_DEFAULTS.hard;
      const spacing = preset === "pixel"
        ? 0.5
        : Math.max(0.45, size * presetMeta.spacing);

      const stroke = {
        tool,
        preset,
        size,
        hardness,
        opacity,
        stabilize,
        streamline,
        alphaLock,
        color,
        halftonePitch: clamp(opts.halftonePitch !== undefined ? opts.halftonePitch : this._halftonePitch, 4, 36),
        symmetry,
        headCx: this._getHeadCenterX(),
        spacing,
        primary,
        mirror,
        lastX: partX,
        lastY: partY,
        rawX: partX,
        rawY: partY,
        stabX: partX,
        stabY: partY,
        nibX: partX,
        nibY: partY,
        stabBuf: [{ x: partX, y: partY }],
        ctrlX: partX,
        ctrlY: partY,
        midX: partX,
        midY: partY,
        streamHasCtrl: false,
        lastPressure: pressure,
        lastTime: performance.now(),
        remainder: 0,
        totalDist: 0,
        smoothSpeed: 0,
        hasMoved: false,
      };
      this._stroke = stroke;

      const startSize = this._computeEffectiveDabSize(stroke, pressure, 0, false);
      this._stampWithSymmetry(stroke, partX, partY, startSize);
      this._applyLiveStrokeComposite(stroke);
      return true;
    }

    _computeEffectiveDabSize(stroke, pressure, speedPxMs, isDrag) {
      if (stroke.preset !== "ink") return stroke.size;
      if (Number.isFinite(pressure) && pressure > 0 && pressure < 0.999) {
        return clamp(stroke.size * (0.32 + 0.78 * pressure), 1, this._maxBrushSize);
      }
      if (!isDrag) return stroke.size;
      // Smooth velocity-responsive anime ink nib (slower = slightly fuller, faster = crisp taper)
      const velFactor = clamp(1.06 - speedPxMs * 0.24, 0.58, 1.06);
      const entryFactor = clamp(0.70 + (stroke.totalDist / Math.max(4, stroke.size * 0.8)) * 0.30, 0.70, 1.0);
      return Math.max(1, stroke.size * velFactor * entryFactor);
    }

    _stampLinearSegment(stroke, toX, toY, pressure, now) {
      const dx = toX - stroke.lastX;
      const dy = toY - stroke.lastY;
      const dist = Math.hypot(dx, dy);
      if (dist < 0.04) return false;

      const dt = Math.max(1, now - stroke.lastTime);
      const instSpeed = dist / dt;
      stroke.smoothSpeed = stroke.hasMoved
        ? (stroke.smoothSpeed * 0.65 + instSpeed * 0.35)
        : instSpeed;
      stroke.hasMoved = true;

      let traveled = stroke.spacing - stroke.remainder;
      let stamped = false;

      while (traveled <= dist) {
        const t = traveled / dist;
        const sx = stroke.lastX + dx * t;
        const sy = stroke.lastY + dy * t;
        stroke.totalDist += stroke.spacing;
        const effSize = this._computeEffectiveDabSize(stroke, pressure, stroke.smoothSpeed, true);
        this._stampWithSymmetry(stroke, sx, sy, effSize);
        traveled += stroke.spacing;
        stamped = true;
      }

      stroke.remainder = dist - (traveled - stroke.spacing);
      stroke.lastX = toX;
      stroke.lastY = toY;
      stroke.lastTime = now;
      return stamped;
    }

    _stampQuadBezier(stroke, x0, y0, cx, cy, x1, y1, pressure, now) {
      const approxLen = Math.hypot(cx - x0, cy - y0) + Math.hypot(x1 - cx, y1 - cy);
      if (approxLen < 0.05) return false;
      const steps = clamp(Math.ceil(approxLen / Math.max(1.2, stroke.spacing * 1.45)), 2, 24);
      let stamped = false;
      for (let i = 1; i <= steps; i++) {
        const u = i / steps;
        const inv = 1.0 - u;
        const bx = inv * inv * x0 + 2.0 * inv * u * cx + u * u * x1;
        const by = inv * inv * y0 + 2.0 * inv * u * cy + u * u * y1;
        if (this._stampLinearSegment(stroke, bx, by, pressure, now)) {
          stamped = true;
        }
      }
      return stamped;
    }

    _continueStroke(partX, partY, pressure) {
      const stroke = this._stroke;
      if (!stroke) return;

      stroke.rawX = partX;
      stroke.rawY = partY;
      stroke.lastPressure = pressure;

      const now = performance.now();
      let sx = partX;
      let sy = partY;

      // Stage 1: Brush Stabilization (weighted rolling-window average + zoom-aware lazy string!)
      if (stroke.stabilize > 0.005) {
        const s = stroke.stabilize;
        const winMax = Math.round(2 + s * 14);
        stroke.stabBuf.push({ x: partX, y: partY });
        if (stroke.stabBuf.length > winMax) stroke.stabBuf.shift();

        let sumX = 0, sumY = 0, sumW = 0;
        const n = stroke.stabBuf.length;
        for (let i = 0; i < n; i++) {
          const w = i + 1; // linear ramp: recent points lead smoothly while suppressing hand jitter
          sumX += stroke.stabBuf[i].x * w;
          sumY += stroke.stabBuf[i].y * w;
          sumW += w;
        }
        const avgX = sumX / sumW;
        const avgY = sumY / sumW;

        const dAvg = Math.hypot(avgX - stroke.stabX, avgY - stroke.stabY);
        const lazyDeadzone = s * (8.5 / Math.max(0.35, this._zoom || 1.0));
        if (dAvg > lazyDeadzone * 0.28) {
          const pullAlpha = clamp(0.76 - s * 0.62, 0.12, 0.78);
          const effectivePull = dAvg > lazyDeadzone
            ? Math.max(pullAlpha, (dAvg - lazyDeadzone) / dAvg)
            : pullAlpha * (dAvg / Math.max(0.5, lazyDeadzone));
          stroke.stabX += (avgX - stroke.stabX) * clamp(effectivePull, 0.08, 0.88);
          stroke.stabY += (avgY - stroke.stabY) * clamp(effectivePull, 0.08, 0.88);
        }
        sx = stroke.stabX;
        sy = stroke.stabY;
      }

      stroke.nibX = sx;
      stroke.nibY = sy;

      let stamped = false;

      // Stage 2: StreamLine (C1-continuous quadratic midpoint Bezier spline fitting!)
      if (stroke.streamline > 0.005) {
        const sl = stroke.streamline;
        const pull = clamp(1.0 - sl * 0.68, 0.28, 1.0);
        const tx = stroke.ctrlX + (sx - stroke.ctrlX) * pull;
        const ty = stroke.ctrlY + (sy - stroke.ctrlY) * pull;
        if (Math.hypot(tx - stroke.ctrlX, ty - stroke.ctrlY) >= Math.max(0.25, stroke.spacing * 0.35)) {
          if (!stroke.streamHasCtrl) {
            stroke.ctrlX = tx;
            stroke.ctrlY = ty;
            stroke.midX = 0.5 * (stroke.lastX + tx);
            stroke.midY = 0.5 * (stroke.lastY + ty);
            stroke.streamHasCtrl = true;
            stamped = this._stampLinearSegment(stroke, stroke.midX, stroke.midY, pressure, now);
          } else {
            const m1x = 0.5 * (stroke.ctrlX + tx);
            const m1y = 0.5 * (stroke.ctrlY + ty);
            stamped = this._stampQuadBezier(stroke, stroke.midX, stroke.midY, stroke.ctrlX, stroke.ctrlY, m1x, m1y, pressure, now);
            stroke.midX = m1x;
            stroke.midY = m1y;
            stroke.ctrlX = tx;
            stroke.ctrlY = ty;
          }
        }
      } else {
        stamped = this._stampLinearSegment(stroke, sx, sy, pressure, now);
      }

      if (stamped) {
        this._applyLiveStrokeComposite(stroke);
      } else if (stroke.stabilize > 0.005) {
        // Keep lazy-string cursor preview fluid while pulling through deadzone
        this._scheduleRender();
      }
    }

    _applyLiveStrokeComposite(stroke) {
      const syncIds = [];
      if (stroke.primary.dirty) {
        this._compositeStrokeTarget(
          stroke.primary, stroke.tool, stroke.opacity, stroke.alphaLock,
          stroke.preset, stroke.color, stroke.hardness, stroke.halftonePitch
        );
        syncIds.push(stroke.primary.partId);
      }
      if (stroke.mirror && stroke.mirror.dirty) {
        this._compositeStrokeTarget(
          stroke.mirror, stroke.tool, stroke.opacity, stroke.alphaLock,
          stroke.preset, stroke.color, stroke.hardness, stroke.halftonePitch
        );
        syncIds.push(stroke.mirror.partId);
      }
      if (syncIds.length > 0) {
        this._queueGlSync(syncIds);
        this._scheduleRender();
      }
    }

    _endStroke() {
      const stroke = this._stroke;
      if (!stroke) return false;

      // Smooth catch-up tail on pen/mouse lift so Stabilize & StreamLine finish cleanly without cut-off!
      if (stroke.hasMoved || Math.hypot(stroke.rawX - stroke.lastX, stroke.rawY - stroke.lastY) > 0.5) {
        const now = performance.now();
        const endX = stroke.stabilize > 0.005
          ? (stroke.nibX + (stroke.rawX - stroke.nibX) * (0.45 * (1.0 - stroke.stabilize * 0.45)))
          : stroke.nibX;
        const endY = stroke.stabilize > 0.005
          ? (stroke.nibY + (stroke.rawY - stroke.nibY) * (0.45 * (1.0 - stroke.stabilize * 0.45)))
          : stroke.nibY;
        if (stroke.streamline > 0.005 && stroke.streamHasCtrl) {
          this._stampQuadBezier(stroke, stroke.midX, stroke.midY, stroke.ctrlX, stroke.ctrlY, endX, endY, stroke.lastPressure, now);
        } else if (stroke.stabilize > 0.005) {
          this._stampLinearSegment(stroke, endX, endY, stroke.lastPressure, now);
        }
      }

      this._stroke = null;

      // Ensure final composite is applied
      this._applyLiveStrokeComposite(stroke);

      const touchedTargets = [stroke.primary];
      if (stroke.mirror) touchedTargets.push(stroke.mirror);

      const changedEntries = [];
      const changedIds = [];
      const thumbsMap = {};

      for (const target of touchedTargets) {
        if (!target.dirty) continue;
        const rec = target.rec;
        const after = rec.editCtx.getImageData(0, 0, rec.width, rec.height);
        if (!imageDataEqual(target.before, after)) {
          changedEntries.push({
            partId: target.partId,
            before: target.before,
            after,
          });
          changedIds.push(target.partId);
          this._recomputePartModifiedFlag(target.partId, after);
          this._invalidateThumb(target.partId);
          thumbsMap[target.partId] = this.getPartThumbnail(target.partId);
          this._pendingGlSyncIds.add(target.partId);
        }
      }

      // Synchronously flush WebGL2 atlas sync at end of stroke
      this._flushGlSync();

      if (changedEntries.length > 0) {
        this._pushHistory({
          label: stroke.tool,
          parts: changedEntries,
        });
        this.render();
        this._emitPartModified(changedIds, thumbsMap);
        this._emitStateChange();
        return true;
      }

      this.render();
      return false;
    }

    // Programmatic stroke helper (for scripted tools & automated Playwright verification)
    paintStroke(points, opts) {
      if (!this._ready || !Array.isArray(points) || points.length === 0) return false;
      const p0 = points[0];
      if (!this._beginStroke(p0.x, p0.y, p0.pressure, opts)) return false;
      for (let i = 1; i < points.length; i++) {
        const pt = points[i];
        this._continueStroke(pt.x, pt.y, pt.pressure);
      }
      return this._endStroke();
    }

    // -------------------------------------------------------------------------
    // Simple 60fps Liquify Engine (Push / Expand / Pinch + Full L<->R Symmetry)
    //   Premultiplied-alpha bilinear backward mapping inside dirty bounding box
    //   for zero dark-fringe edge artifacts and buttery clay-like deformation!
    // -------------------------------------------------------------------------

    _makeLiquifyTarget(partId) {
      const rec = this._buffers.get(partId);
      if (!rec) return null;
      const before = rec.editCtx.getImageData(0, 0, rec.width, rec.height);
      return {
        partId,
        rec,
        before,
        workData: new Uint8ClampedArray(before.data),
        dirty: false,
      };
    }

    _clearLiquifyTimer() {
      if (this._liquifyTimer !== null) {
        clearInterval(this._liquifyTimer);
        this._liquifyTimer = null;
      }
    }

    _applyLiquifyDabToTarget(target, cx, cy, size, mode, strength, dx, dy) {
      if (!target) return false;
      const rec = target.rec;
      const w = rec.width;
      const h = rec.height;
      const R = Math.max(4, size * 0.5);
      const x0 = Math.max(0, Math.floor(cx - R));
      const y0 = Math.max(0, Math.floor(cy - R));
      const x1 = Math.min(w - 1, Math.ceil(cx + R));
      const y1 = Math.min(h - 1, Math.ceil(cy + R));
      if (x1 < x0 || y1 < y0) return false;

      const bw = x1 - x0 + 1;
      const bh = y1 - y0 + 1;
      const needBytes = bw * bh * 4;
      if (!this._liquifyPatchBuf || this._liquifyPatchBuf.length < needBytes) {
        this._liquifyPatchBuf = new Uint8ClampedArray(needBytes);
      }
      const patch = this._liquifyPatchBuf;
      const src = target.workData;
      const R2 = R * R;
      const invR2 = 1.0 / R2;

      const isPush = mode === "push";
      const isExpand = mode === "expand";
      const pushGain = clamp(strength * 0.86, 0.08, 0.86);
      const radialGain = isExpand ? (strength * 0.24) : (strength * 0.26);
      const pdx = dx * pushGain;
      const pdy = dy * pushGain;

      let movedAny = false;
      for (let py = 0; py < bh; py++) {
        const y = y0 + py;
        const ry = y - cy;
        const ry2 = ry * ry;
        const dstRow = py * bw * 4;
        const srcRow = y * w * 4;
        for (let px = 0; px < bw; px++) {
          const x = x0 + px;
          const rx = x - cx;
          const d2 = rx * rx + ry2;
          const o = dstRow + px * 4;
          if (d2 >= R2) {
            const si = srcRow + x * 4;
            patch[o] = src[si];
            patch[o + 1] = src[si + 1];
            patch[o + 2] = src[si + 2];
            patch[o + 3] = src[si + 3];
            continue;
          }

          const t = 1.0 - d2 * invR2;
          const falloff = t * t;
          let sx, sy;
          if (isPush) {
            sx = x - pdx * falloff;
            sy = y - pdy * falloff;
          } else if (isExpand) {
            const scale = 1.0 - radialGain * falloff;
            sx = cx + rx * scale;
            sy = cy + ry * scale;
          } else {
            // pinch
            const scale = 1.0 + radialGain * falloff;
            sx = cx + rx * scale;
            sy = cy + ry * scale;
          }

          // Premultiplied-alpha bilinear sample (zero dark-gray fringe on anime hair/eyes!)
          const ix = Math.floor(sx);
          const iy = Math.floor(sy);
          const fx = sx - ix;
          const fy = sy - iy;
          const omx = 1.0 - fx;
          const omy = 1.0 - fy;

          const w00 = omx * omy;
          const w10 = fx * omy;
          const w01 = omx * fy;
          const w11 = fx * fy;

          let pmR = 0, pmG = 0, pmB = 0, outA = 0;

          if (iy >= 0 && iy < h) {
            const r0 = iy * w * 4;
            if (ix >= 0 && ix < w) {
              const i00 = r0 + ix * 4;
              const a = src[i00 + 3] * w00;
              if (a > 0) { pmR += src[i00] * a; pmG += src[i00 + 1] * a; pmB += src[i00 + 2] * a; outA += a; }
            }
            const ix1 = ix + 1;
            if (ix1 >= 0 && ix1 < w) {
              const i10 = r0 + ix1 * 4;
              const a = src[i10 + 3] * w10;
              if (a > 0) { pmR += src[i10] * a; pmG += src[i10 + 1] * a; pmB += src[i10 + 2] * a; outA += a; }
            }
          }
          const iy1 = iy + 1;
          if (iy1 >= 0 && iy1 < h) {
            const r1 = iy1 * w * 4;
            if (ix >= 0 && ix < w) {
              const i01 = r1 + ix * 4;
              const a = src[i01 + 3] * w01;
              if (a > 0) { pmR += src[i01] * a; pmG += src[i01 + 1] * a; pmB += src[i01 + 2] * a; outA += a; }
            }
            const ix1 = ix + 1;
            if (ix1 >= 0 && ix1 < w) {
              const i11 = r1 + ix1 * 4;
              const a = src[i11 + 3] * w11;
              if (a > 0) { pmR += src[i11] * a; pmG += src[i11 + 1] * a; pmB += src[i11 + 2] * a; outA += a; }
            }
          }

          if (outA < 0.5) {
            patch[o] = 0;
            patch[o + 1] = 0;
            patch[o + 2] = 0;
            patch[o + 3] = 0;
          } else {
            const invA = 1.0 / outA;
            patch[o] = Math.round(pmR * invA);
            patch[o + 1] = Math.round(pmG * invA);
            patch[o + 2] = Math.round(pmB * invA);
            patch[o + 3] = Math.round(outA);
          }
          movedAny = true;
        }
      }

      if (!movedAny) return false;

      // Copy deformed patch back into target.workData AND upload only the tiny dirty rect to Canvas2D!
      const patchCopy = new Uint8ClampedArray(needBytes);
      for (let py = 0; py < bh; py++) {
        const pOff = py * bw * 4;
        const sOff = ((y0 + py) * w + x0) * 4;
        const rowLen = bw * 4;
        for (let k = 0; k < rowLen; k++) {
          const val = patch[pOff + k];
          src[sOff + k] = val;
          patchCopy[pOff + k] = val;
        }
      }
      rec.editCtx.putImageData(new ImageData(patchCopy, bw, bh), x0, y0);
      target.dirty = true;
      return true;
    }

    _applyLiquifyWithSymmetry(liq, cx, cy, dx, dy) {
      const syncIds = [];
      if (this._applyLiquifyDabToTarget(liq.primary, cx, cy, liq.size, liq.mode, liq.strength, dx, dy)) {
        syncIds.push(liq.primary.partId);
      }

      if (liq.symmetry === "part_x") {
        const mx = liq.primary.rec.width - cx;
        if (this._applyLiquifyDabToTarget(liq.primary, mx, cy, liq.size, liq.mode, liq.strength, -dx, dy)) {
          if (!syncIds.includes(liq.primary.partId)) syncIds.push(liq.primary.partId);
        }
      } else if (liq.symmetry === "canvas_x") {
        const axisLocalX = liq.headCx - liq.primary.rec.part.bbox[0];
        const mx = 2 * axisLocalX - cx;
        if (this._applyLiquifyDabToTarget(liq.primary, mx, cy, liq.size, liq.mode, liq.strength, -dx, dy)) {
          if (!syncIds.includes(liq.primary.partId)) syncIds.push(liq.primary.partId);
        }
      } else if (liq.symmetry === "paired_lr" && liq.mirror) {
        const aw = Math.max(1, liq.primary.rec.width);
        const ah = Math.max(1, liq.primary.rec.height);
        const pw = Math.max(1, liq.mirror.rec.width);
        const ph = Math.max(1, liq.mirror.rec.height);
        const sxR = pw / aw;
        const syR = ph / ah;
        const mcx = (pw - 1) - cx * sxR;
        const mcy = cy * syR;
        const mdx = -dx * sxR;
        const mdy = dy * syR;
        const mSize = liq.size * 0.5 * (sxR + syR);
        if (this._applyLiquifyDabToTarget(liq.mirror, mcx, mcy, mSize, liq.mode, liq.strength, mdx, mdy)) {
          syncIds.push(liq.mirror.partId);
        }
      }

      if (syncIds.length > 0) {
        this._queueGlSync(syncIds);
        this._scheduleRender();
      }
    }

    _beginLiquify(partX, partY, overrideOpts) {
      if (!this._ready || !this._activePartId) return false;
      this._clearLiquifyTimer();
      const opts = overrideOpts || {};
      const mode = LIQUIFY_MODES.includes(opts.mode) ? opts.mode : this._liquifyMode;
      const strength = clamp(opts.strength !== undefined ? Number(opts.strength) : this._liquifyStrength, 0.05, 1.0);
      const size = clamp(opts.size !== undefined ? Number(opts.size) : this._liquifySize, 12, this._maxLiquifySize);
      const symmetry = opts.symmetry || this._symmetry;

      const primary = this._makeLiquifyTarget(this._activePartId);
      if (!primary) return false;

      let mirror = null;
      if (symmetry === "paired_lr") {
        const pairId = this.getPairedPartId(this._activePartId);
        if (pairId && pairId !== this._activePartId) {
          mirror = this._makeLiquifyTarget(pairId);
        }
      }

      const liq = {
        mode,
        strength,
        size,
        symmetry,
        headCx: this._getHeadCenterX(),
        primary,
        mirror,
        lastX: partX,
        lastY: partY,
        curX: partX,
        curY: partY,
        programmatic: !!opts.programmatic,
      };
      this._liquify = liq;

      if (mode === "expand" || mode === "pinch") {
        this._applyLiquifyWithSymmetry(liq, partX, partY, 0, 0);
        if (!liq.programmatic) {
          this._liquifyTimer = setInterval(() => {
            if (!this._liquify || this._destroyed) {
              this._clearLiquifyTimer();
              return;
            }
            this._applyLiquifyWithSymmetry(this._liquify, this._liquify.curX, this._liquify.curY, 0, 0);
          }, 48);
        }
      }
      return true;
    }

    _continueLiquify(partX, partY) {
      const liq = this._liquify;
      if (!liq) return;
      liq.curX = partX;
      liq.curY = partY;
      const dx = partX - liq.lastX;
      const dy = partY - liq.lastY;
      const dist = Math.hypot(dx, dy);
      if (dist < 0.35) return;

      const R = Math.max(4, liq.size * 0.5);
      const maxStep = Math.max(2.0, R * 0.22);
      const steps = clamp(Math.ceil(dist / maxStep), 1, 32);
      const sdx = dx / steps;
      const sdy = dy / steps;

      if (liq.mode === "push") {
        for (let i = 1; i <= steps; i++) {
          const cx = liq.lastX + sdx * i;
          const cy = liq.lastY + sdy * i;
          this._applyLiquifyWithSymmetry(liq, cx, cy, sdx, sdy);
        }
        liq.lastX = partX;
        liq.lastY = partY;
      } else {
        // Expand / Pinch while brushing
        if (dist >= Math.max(3.0, R * 0.24)) {
          this._applyLiquifyWithSymmetry(liq, partX, partY, 0, 0);
          liq.lastX = partX;
          liq.lastY = partY;
        }
      }
    }

    _endLiquify() {
      this._clearLiquifyTimer();
      const liq = this._liquify;
      if (!liq) return false;
      this._liquify = null;

      const touched = [liq.primary];
      if (liq.mirror) touched.push(liq.mirror);

      const changedEntries = [];
      const changedIds = [];
      const thumbsMap = {};

      for (const target of touched) {
        if (!target.dirty) continue;
        const rec = target.rec;
        const after = new ImageData(new Uint8ClampedArray(target.workData), rec.width, rec.height);
        if (!imageDataEqual(target.before, after)) {
          changedEntries.push({
            partId: target.partId,
            before: target.before,
            after,
          });
          changedIds.push(target.partId);
          this._recomputePartModifiedFlag(target.partId, after);
          this._invalidateThumb(target.partId);
          thumbsMap[target.partId] = this.getPartThumbnail(target.partId);
          this._pendingGlSyncIds.add(target.partId);
        }
      }

      this._flushGlSync();

      if (changedEntries.length > 0) {
        this._pushHistory({
          label: `liquify_${liq.mode}`,
          parts: changedEntries,
        });
        this.render();
        this._emitPartModified(changedIds, thumbsMap);
        this._emitStateChange();
        return true;
      }

      this.render();
      return false;
    }

    applyLiquifyStroke(points, opts) {
      if (!this._ready || !Array.isArray(points) || points.length === 0) return false;
      const p0 = points[0];
      const runOpts = Object.assign({}, opts || {}, { programmatic: true });
      if (!this._beginLiquify(p0.x, p0.y, runOpts)) return false;
      for (let i = 1; i < points.length; i++) {
        this._continueLiquify(points[i].x, points[i].y);
      }
      return this._endLiquify();
    }

    // -------------------------------------------------------------------------
    // 60fps Premultiplied-Alpha Smudge / Finger-Blend Engine (Full L<->R Mirror & Alpha Lock)
    // -------------------------------------------------------------------------

    _createSmudgePickup(radius) {
      const R = Math.max(2, Math.round(radius));
      const dim = R * 2 + 1;
      return {
        R,
        dim,
        buf: new Float32Array(dim * dim * 4), // premultiplied R, G, B, A (0..255)
        initialized: false,
      };
    }

    _sampleSmudgePickup(target, pick, cx, cy) {
      if (!target || !pick) return;
      const w = target.rec.width;
      const h = target.rec.height;
      const src = target.workData;
      const R = pick.R;
      const dim = pick.dim;
      const buf = pick.buf;
      const icx = Math.round(cx);
      const icy = Math.round(cy);

      for (let oy = -R; oy <= R; oy++) {
        const sy = clamp(icy + oy, 0, h - 1);
        const sRow = sy * w * 4;
        const pRow = (oy + R) * dim * 4;
        for (let ox = -R; ox <= R; ox++) {
          const sx = clamp(icx + ox, 0, w - 1);
          const si = sRow + sx * 4;
          const pi = pRow + (ox + R) * 4;
          const a = src[si + 3];
          const af = a / 255.0;
          buf[pi]     = src[si] * af;
          buf[pi + 1] = src[si + 1] * af;
          buf[pi + 2] = src[si + 2] * af;
          buf[pi + 3] = a;
        }
      }
      pick.initialized = true;
    }

    _applySmudgeDabToTarget(target, pick, cx, cy, strength, hardness, alphaLock) {
      if (!target || !pick) return false;
      if (!pick.initialized) {
        this._sampleSmudgePickup(target, pick, cx, cy);
        return false;
      }
      const rec = target.rec;
      const w = rec.width;
      const h = rec.height;
      const src = target.workData;
      const R = pick.R;
      const dim = pick.dim;
      const buf = pick.buf;
      const icx = Math.round(cx);
      const icy = Math.round(cy);

      const x0 = Math.max(0, icx - R);
      const y0 = Math.max(0, icy - R);
      const x1 = Math.min(w - 1, icx + R);
      const y1 = Math.min(h - 1, icy + R);
      if (x1 < x0 || y1 < y0) return false;

      const bw = x1 - x0 + 1;
      const bh = y1 - y0 + 1;
      const patch = new Uint8ClampedArray(bw * bh * 4);
      const invR2 = 1.0 / Math.max(1.0, R * R);
      const fallExp = clamp(1.85 - hardness * 1.15, 0.55, 1.85);
      const str = clamp(strength, 0.08, 0.96);
      const keep = clamp(str * 0.84, 0.14, 0.88);
      const recharge = 1.0 - keep;

      let touched = false;
      for (let py = 0; py < bh; py++) {
        const y = y0 + py;
        const oy = y - icy;
        const oy2 = oy * oy;
        const sRow = y * w * 4;
        const dRow = py * bw * 4;
        const pRow = (oy + R) * dim * 4;
        for (let px = 0; px < bw; px++) {
          const x = x0 + px;
          const ox = x - icx;
          const d2 = ox * ox + oy2;
          const si = sRow + x * 4;
          const di = dRow + px * 4;
          const pi = pRow + (ox + R) * 4;

          const dr = src[si];
          const dg = src[si + 1];
          const db = src[si + 2];
          const da = src[si + 3];

          if (d2 >= R * R) {
            patch[di] = dr; patch[di + 1] = dg; patch[di + 2] = db; patch[di + 3] = da;
            continue;
          }

          const radT = 1.0 - d2 * invR2;
          const fall = Math.pow(radT, fallExp);
          const t = fall * str;
          const invT = 1.0 - t;

          const daf = da / 255.0;
          const dpmR = dr * daf;
          const dpmG = dg * daf;
          const dpmB = db * daf;

          const ppmR = buf[pi];
          const ppmG = buf[pi + 1];
          const ppmB = buf[pi + 2];
          const pa   = buf[pi + 3];

          let outR = dr, outG = dg, outB = db, outA = da;
          if (alphaLock) {
            if (da > 0 && pa > 0.5) {
              const pInvA = 255.0 / pa;
              const pr = ppmR * pInvA;
              const pg = ppmG * pInvA;
              const pb = ppmB * pInvA;
              const effT = t * clamp(pa / 255.0, 0, 1);
              const effInv = 1.0 - effT;
              outR = Math.round(clamp(dr * effInv + pr * effT, 0, 255));
              outG = Math.round(clamp(dg * effInv + pg * effT, 0, 255));
              outB = Math.round(clamp(db * effInv + pb * effT, 0, 255));
              outA = da;
            }
          } else {
            const npmR = dpmR * invT + ppmR * t;
            const npmG = dpmG * invT + ppmG * t;
            const npmB = dpmB * invT + ppmB * t;
            const nA   = da * invT + pa * t;
            if (nA < 0.5) {
              outR = 0; outG = 0; outB = 0; outA = 0;
            } else {
              const invA = 255.0 / nA;
              outR = Math.round(clamp(npmR * invA, 0, 255));
              outG = Math.round(clamp(npmG * invA, 0, 255));
              outB = Math.round(clamp(npmB * invA, 0, 255));
              outA = Math.round(clamp(nA, 0, 255));
            }
          }

          src[si] = outR; src[si + 1] = outG; src[si + 2] = outB; src[si + 3] = outA;
          patch[di] = outR; patch[di + 1] = outG; patch[di + 2] = outB; patch[di + 3] = outA;

          // Smoothly recharge pickup buffer with newly blended canvas pixels
          const oaf = outA / 255.0;
          const rch = clamp(recharge * (0.45 + 0.55 * fall), 0.05, 0.92);
          const kp = 1.0 - rch;
          buf[pi]     = ppmR * kp + (outR * oaf) * rch;
          buf[pi + 1] = ppmG * kp + (outG * oaf) * rch;
          buf[pi + 2] = ppmB * kp + (outB * oaf) * rch;
          buf[pi + 3] = pa * kp + outA * rch;
          touched = true;
        }
      }

      if (!touched) return false;
      rec.editCtx.putImageData(new ImageData(patch, bw, bh), x0, y0);
      target.dirty = true;
      return true;
    }

    _beginSmudge(partX, partY, overrideOpts) {
      if (!this._ready || !this._activePartId) return false;
      const opts = overrideOpts || {};
      const primary = this._makeLiquifyTarget(this._activePartId);
      if (!primary) return false;

      const symmetry = opts.symmetry || this._symmetry;
      let mirror = null;
      if (symmetry === "paired_lr") {
        const pairId = this.getPairedPartId(this._activePartId);
        if (pairId && pairId !== this._activePartId) {
          mirror = this._makeLiquifyTarget(pairId);
        }
      }

      const size = clamp(opts.size !== undefined ? opts.size : this._size, 2, this._maxBrushSize);
      const strength = clamp(opts.strength !== undefined ? opts.strength : this._smudgeStrength, 0.10, 0.96);
      const hardness = clamp(opts.hardness !== undefined ? opts.hardness : this._hardness, 0.0, 1.0);
      const alphaLock = opts.alphaLock !== undefined ? !!opts.alphaLock : this._alphaLock;
      const R = Math.max(2, Math.round(size * 0.5));
      const headCx = this._getHeadCenterX();

      const primaryPickup = this._createSmudgePickup(R);
      this._sampleSmudgePickup(primary, primaryPickup, partX, partY);

      let symPickup = null;
      if (symmetry === "part_x") {
        symPickup = this._createSmudgePickup(R);
        this._sampleSmudgePickup(primary, symPickup, primary.rec.width - partX, partY);
      } else if (symmetry === "canvas_x") {
        symPickup = this._createSmudgePickup(R);
        const axisLocalX = headCx - primary.rec.part.bbox[0];
        this._sampleSmudgePickup(primary, symPickup, 2 * axisLocalX - partX, partY);
      }

      let mirrorPickup = null;
      if (symmetry === "paired_lr" && mirror) {
        const aw = Math.max(1, primary.rec.width);
        const ah = Math.max(1, primary.rec.height);
        const pw = Math.max(1, mirror.rec.width);
        const ph = Math.max(1, mirror.rec.height);
        const sxR = pw / aw;
        const syR = ph / ah;
        const mR = Math.max(2, Math.round(R * 0.5 * (sxR + syR)));
        mirrorPickup = this._createSmudgePickup(mR);
        this._sampleSmudgePickup(mirror, mirrorPickup, (pw - 1) - partX * sxR, partY * syR);
      }

      this._smudge = {
        primary,
        mirror,
        primaryPickup,
        symPickup,
        mirrorPickup,
        size,
        R,
        strength,
        hardness,
        alphaLock,
        symmetry,
        headCx,
        lastX: partX,
        lastY: partY,
      };
      return true;
    }

    _continueSmudge(partX, partY) {
      const sm = this._smudge;
      if (!sm) return;
      const dx = partX - sm.lastX;
      const dy = partY - sm.lastY;
      const dist = Math.hypot(dx, dy);
      if (dist < 0.45) return;

      const stepLen = Math.max(1.0, sm.R * 0.22);
      const steps = clamp(Math.ceil(dist / stepLen), 1, 24);
      const syncIds = [];

      for (let i = 1; i <= steps; i++) {
        const t = i / steps;
        const cx = sm.lastX + dx * t;
        const cy = sm.lastY + dy * t;

        if (this._applySmudgeDabToTarget(sm.primary, sm.primaryPickup, cx, cy, sm.strength, sm.hardness, sm.alphaLock)) {
          if (!syncIds.includes(sm.primary.partId)) syncIds.push(sm.primary.partId);
        }

        if (sm.symmetry === "part_x" && sm.symPickup) {
          const mx = sm.primary.rec.width - cx;
          if (this._applySmudgeDabToTarget(sm.primary, sm.symPickup, mx, cy, sm.strength, sm.hardness, sm.alphaLock)) {
            if (!syncIds.includes(sm.primary.partId)) syncIds.push(sm.primary.partId);
          }
        } else if (sm.symmetry === "canvas_x" && sm.symPickup) {
          const axisLocalX = sm.headCx - sm.primary.rec.part.bbox[0];
          const mx = 2 * axisLocalX - cx;
          if (this._applySmudgeDabToTarget(sm.primary, sm.symPickup, mx, cy, sm.strength, sm.hardness, sm.alphaLock)) {
            if (!syncIds.includes(sm.primary.partId)) syncIds.push(sm.primary.partId);
          }
        } else if (sm.symmetry === "paired_lr" && sm.mirror && sm.mirrorPickup) {
          const aw = Math.max(1, sm.primary.rec.width);
          const ah = Math.max(1, sm.primary.rec.height);
          const pw = Math.max(1, sm.mirror.rec.width);
          const ph = Math.max(1, sm.mirror.rec.height);
          const mcx = (pw - 1) - cx * (pw / aw);
          const mcy = cy * (ph / ah);
          if (this._applySmudgeDabToTarget(sm.mirror, sm.mirrorPickup, mcx, mcy, sm.strength, sm.hardness, sm.alphaLock)) {
            if (!syncIds.includes(sm.mirror.partId)) syncIds.push(sm.mirror.partId);
          }
        }
      }

      sm.lastX = partX;
      sm.lastY = partY;

      if (syncIds.length > 0) {
        this._queueGlSync(syncIds);
        this._scheduleRender();
      }
    }

    _endSmudge() {
      const sm = this._smudge;
      if (!sm) return false;
      this._smudge = null;

      const touched = [sm.primary];
      if (sm.mirror) touched.push(sm.mirror);

      const changedEntries = [];
      const changedIds = [];
      const thumbsMap = {};

      for (const target of touched) {
        if (!target.dirty) continue;
        const rec = target.rec;
        const after = new ImageData(new Uint8ClampedArray(target.workData), rec.width, rec.height);
        if (!imageDataEqual(target.before, after)) {
          changedEntries.push({
            partId: target.partId,
            before: target.before,
            after,
          });
          changedIds.push(target.partId);
          this._recomputePartModifiedFlag(target.partId, after);
          this._invalidateThumb(target.partId);
          thumbsMap[target.partId] = this.getPartThumbnail(target.partId);
          this._pendingGlSyncIds.add(target.partId);
        }
      }

      this._flushGlSync();

      if (changedEntries.length > 0) {
        this._pushHistory({
          label: "smudge",
          parts: changedEntries,
        });
        this.render();
        this._emitPartModified(changedIds, thumbsMap);
        this._emitStateChange();
        return true;
      }

      this.render();
      return false;
    }

    applySmudgeStroke(points, opts) {
      if (!this._ready || !Array.isArray(points) || points.length === 0) return false;
      const p0 = points[0];
      if (!this._beginSmudge(p0.x, p0.y, opts)) return false;
      for (let i = 1; i < points.length; i++) {
        this._continueSmudge(points[i].x, points[i].y);
      }
      return this._endSmudge();
    }

    // -------------------------------------------------------------------------
    // Eyedropper (Active Part + Surrounding Onion Composite)
    // -------------------------------------------------------------------------

    sampleColorAt(partX, partY, includeComposite) {
      if (!this._ready || !this._activePartId) return null;
      const activeRec = this._buffers.get(this._activePartId);
      if (!activeRec) return null;
      const useComposite = includeComposite !== undefined ? !!includeComposite : this._onionSkin;

      const ix = Math.floor(partX);
      const iy = Math.floor(partY);
      if (ix >= 0 && iy >= 0 && ix < activeRec.width && iy < activeRec.height) {
        const d = activeRec.editCtx.getImageData(ix, iy, 1, 1).data;
        if (d[3] > 8) {
          const hex = rgbToHex(d[0], d[1], d[2]);
          return { hex, r: d[0], g: d[1], b: d[2], a: d[3] };
        }
      }

      if (useComposite) {
        const masterX = activeRec.part.bbox[0] + partX;
        const masterY = activeRec.part.bbox[1] + partY;
        // Scan top-to-bottom by Z order
        const byZDesc = this._rig.parts.slice().sort((a, b) => (b.z || 0) - (a.z || 0));
        for (const p of byZDesc) {
          if (p.id === this._activePartId || p.visible === false) continue;
          const rec = this._buffers.get(p.id);
          if (!rec) continue;
          const lx = Math.floor(masterX - p.bbox[0]);
          const ly = Math.floor(masterY - p.bbox[1]);
          if (lx >= 0 && ly >= 0 && lx < rec.width && ly < rec.height) {
            const d = rec.editCtx.getImageData(lx, ly, 1, 1).data;
            if (d[3] > 12) {
              const hex = rgbToHex(d[0], d[1], d[2]);
              return { hex, r: d[0], g: d[1], b: d[2], a: d[3] };
            }
          }
        }
      }
      return null;
    }

    _recordRecentColor(hex) {
      const norm = String(hex || "").toLowerCase();
      if (!/^#[0-9a-f]{6}$/.test(norm)) return;
      this._recentColors = [norm, ...this._recentColors.filter((c) => c !== norm)].slice(0, 6);
    }

    getRecentColors() {
      return this._recentColors.slice();
    }

    _pickColorAt(partX, partY, autoSwitchToPaint = false) {
      const sample = this.sampleColorAt(partX, partY, this._onionSkin);
      if (!sample) return null;
      this._color = sample.hex;
      this._recordRecentColor(sample.hex);
      this._dabCacheKey = "";
      let switchedToPaint = false;
      if (autoSwitchToPaint && this._tool === "eyedropper") {
        this._tool = "paint";
        switchedToPaint = true;
        this._updateCanvasCursor();
      }
      if (this._onColorPicked) {
        try {
          this._onColorPicked(sample.hex, {
            r: sample.r, g: sample.g, b: sample.b, a: sample.a,
            switchedToPaint,
          });
        } catch (err) {
          console.error("PartPainter onColorPicked error:", err);
        }
      }
      this._scheduleRender();
      this._emitStateChange();
      return sample;
    }

    // -------------------------------------------------------------------------
    // Interactive Free-Transform Tool (Move / Scale / Rotate / Flip + L<->R Mirror)
    // -------------------------------------------------------------------------

    _computeContentBounds(rec) {
      const w = rec.width;
      const h = rec.height;
      const data = rec.editCtx.getImageData(0, 0, w, h).data;
      let x0 = w, y0 = h, x1 = -1, y1 = -1;
      for (let y = 0; y < h; y++) {
        const row = y * w * 4;
        for (let x = 0; x < w; x++) {
          if (data[row + x * 4 + 3] > 8) {
            if (x < x0) x0 = x;
            if (x > x1) x1 = x;
            if (y < y0) y0 = y;
            if (y > y1) y1 = y;
          }
        }
      }
      if (x1 < x0 || y1 < y0) {
        return { x0: 0, y0: 0, x1: w, y1: h, cx: w * 0.5, cy: h * 0.5, w: Math.max(1, w), h: Math.max(1, h) };
      }
      const bw = Math.max(4, x1 - x0 + 1);
      const bh = Math.max(4, y1 - y0 + 1);
      return { x0, y0, x1: x1 + 1, y1: y1 + 1, cx: x0 + bw * 0.5, cy: y0 + bh * 0.5, w: bw, h: bh };
    }

    _initTransformSession() {
      if (!this._ready || !this._activePartId) {
        this._transform = null;
        return false;
      }
      const rec = this._buffers.get(this._activePartId);
      if (!rec) {
        this._transform = null;
        return false;
      }
      const primaryBefore = rec.editCtx.getImageData(0, 0, rec.width, rec.height);
      const primarySrc = createOffscreenCanvas(rec.width, rec.height);
      primarySrc.getContext("2d").drawImage(rec.editCanvas, 0, 0);
      const bounds = this._computeContentBounds(rec);

      let pairId = null;
      let pairBefore = null;
      let pairSrc = null;
      let pairBounds = null;
      if (this._symmetry === "paired_lr") {
        const pid = this.getPairedPartId(this._activePartId);
        if (pid && pid !== this._activePartId && this._buffers.has(pid)) {
          const prec = this._buffers.get(pid);
          pairId = pid;
          pairBefore = prec.editCtx.getImageData(0, 0, prec.width, prec.height);
          pairSrc = createOffscreenCanvas(prec.width, prec.height);
          pairSrc.getContext("2d").drawImage(prec.editCanvas, 0, 0);
          pairBounds = this._computeContentBounds(prec);
        }
      }

      this._transform = {
        partId: this._activePartId,
        pairId,
        primaryBefore,
        primarySrc,
        pairBefore,
        pairSrc,
        bounds,
        pairBounds,
        tx: 0,
        ty: 0,
        sx: 1.0,
        sy: 1.0,
        rot: 0.0,
        lockAspect: true,
        drag: null,
        hoverHandle: null,
      };
      return true;
    }

    _renderTransformToBuffer(rec, srcCanvas, bounds, tx, ty, sx, sy, rot) {
      const ctx = rec.editCtx;
      ctx.save();
      ctx.globalCompositeOperation = "source-over";
      ctx.globalAlpha = 1.0;
      ctx.clearRect(0, 0, rec.width, rec.height);
      ctx.imageSmoothingEnabled = true;
      ctx.imageSmoothingQuality = "high";
      ctx.translate(bounds.cx + tx, bounds.cy + ty);
      ctx.rotate(rot);
      ctx.scale(sx, sy);
      ctx.translate(-bounds.cx, -bounds.cy);
      ctx.drawImage(srcCanvas, 0, 0);
      ctx.restore();
    }

    _applyTransformPreview() {
      const tf = this._transform;
      if (!tf) return;
      const rec = this._buffers.get(tf.partId);
      if (!rec) return;
      const syncIds = [tf.partId];
      this._renderTransformToBuffer(rec, tf.primarySrc, tf.bounds, tf.tx, tf.ty, tf.sx, tf.sy, tf.rot);

      if (tf.pairId && this._symmetry === "paired_lr") {
        const prec = this._buffers.get(tf.pairId);
        if (prec && tf.pairSrc && tf.pairBounds) {
          const rx = prec.width / Math.max(1, rec.width);
          const ry = prec.height / Math.max(1, rec.height);
          this._renderTransformToBuffer(prec, tf.pairSrc, tf.pairBounds, -tf.tx * rx, tf.ty * ry, tf.sx, tf.sy, -tf.rot);
          syncIds.push(tf.pairId);
        }
      } else if (tf.pairId && tf.pairBefore) {
        const prec = this._buffers.get(tf.pairId);
        if (prec) {
          prec.editCtx.putImageData(tf.pairBefore, 0, 0);
          syncIds.push(tf.pairId);
        }
      }

      this._queueGlSync(syncIds);
      this._scheduleRender();
    }

    _transformLocalToPart(tf, lx, ly) {
      const dx = (lx - tf.bounds.cx) * tf.sx;
      const dy = (ly - tf.bounds.cy) * tf.sy;
      const c = Math.cos(tf.rot);
      const s = Math.sin(tf.rot);
      return {
        x: tf.bounds.cx + tf.tx + dx * c - dy * s,
        y: tf.bounds.cy + tf.ty + dx * s + dy * c,
      };
    }

    _getTransformHandlesViewport(tf) {
      const b = tf.bounds;
      const pts = {
        nw: this._transformLocalToPart(tf, b.x0, b.y0),
        n:  this._transformLocalToPart(tf, b.cx, b.y0),
        ne: this._transformLocalToPart(tf, b.x1, b.y0),
        e:  this._transformLocalToPart(tf, b.x1, b.cy),
        se: this._transformLocalToPart(tf, b.x1, b.y1),
        s:  this._transformLocalToPart(tf, b.cx, b.y1),
        sw: this._transformLocalToPart(tf, b.x0, b.y1),
        w:  this._transformLocalToPart(tf, b.x0, b.cy),
        c:  { x: b.cx + tf.tx, y: b.cy + tf.ty },
      };
      const vp = {};
      for (const k of Object.keys(pts)) {
        vp[k] = {
          x: this._partToViewportCssX(pts[k].x),
          y: this._partToViewportCssY(pts[k].y),
        };
      }
      const upX = Math.sin(tf.rot) * (tf.sy >= 0 ? 1 : -1);
      const upY = -Math.cos(tf.rot) * (tf.sy >= 0 ? 1 : -1);
      vp.rot = { x: vp.n.x + upX * 26, y: vp.n.y + upY * 26 };
      return vp;
    }

    _hitTestTransformHandle(vx, vy) {
      const tf = this._transform;
      if (!tf) return null;
      const vp = this._getTransformHandlesViewport(tf);
      if (Math.hypot(vx - vp.rot.x, vy - vp.rot.y) <= 11) return "rot";
      for (const k of ["nw", "ne", "se", "sw", "n", "e", "s", "w"]) {
        if (Math.hypot(vx - vp[k].x, vy - vp[k].y) <= 10) return k;
      }
      const pt = this._viewportCssToPart(vx, vy);
      const dx = pt.x - (tf.bounds.cx + tf.tx);
      const dy = pt.y - (tf.bounds.cy + tf.ty);
      const c = Math.cos(-tf.rot);
      const s = Math.sin(-tf.rot);
      const rx = dx * c - dy * s;
      const ry = dx * s + dy * c;
      const halfW = Math.max(8, tf.bounds.w * 0.5 * Math.abs(tf.sx));
      const halfH = Math.max(8, tf.bounds.h * 0.5 * Math.abs(tf.sy));
      if (Math.abs(rx) <= halfW + 6 && Math.abs(ry) <= halfH + 6) return "move";
      return null;
    }

    _isTransformChanged(tf) {
      if (!tf) return false;
      return (
        Math.abs(tf.tx) > 0.05 ||
        Math.abs(tf.ty) > 0.05 ||
        Math.abs(tf.sx - 1.0) > 0.002 ||
        Math.abs(tf.sy - 1.0) > 0.002 ||
        Math.abs(tf.rot) > 0.001
      );
    }

    getTransformState() {
      const tf = this._transform;
      if (!tf) return null;
      return {
        active: true,
        tx: Math.round(tf.tx * 10) / 10,
        ty: Math.round(tf.ty * 10) / 10,
        sx: Math.round(tf.sx * 1000) / 1000,
        sy: Math.round(tf.sy * 1000) / 1000,
        rotDeg: Math.round((tf.rot * 180 / Math.PI) * 10) / 10,
        lockAspect: tf.lockAspect,
        dirty: this._isTransformChanged(tf),
        paired: !!(tf.pairId && this._symmetry === "paired_lr"),
      };
    }

    updateTransform(patch) {
      if (!this._transform) {
        if (this._tool !== "transform") this.setTool("transform");
        else this._initTransformSession();
      }
      const tf = this._transform;
      if (!tf || !patch) return false;
      if (Number.isFinite(patch.tx)) tf.tx = clamp(Number(patch.tx), -2000, 2000);
      if (Number.isFinite(patch.ty)) tf.ty = clamp(Number(patch.ty), -2000, 2000);
      if (Number.isFinite(patch.sx)) {
        const sgn = patch.sx < 0 ? -1 : 1;
        tf.sx = sgn * clamp(Math.abs(Number(patch.sx)), 0.08, 4.0);
      }
      if (Number.isFinite(patch.sy)) {
        const sgn = patch.sy < 0 ? -1 : 1;
        tf.sy = sgn * clamp(Math.abs(Number(patch.sy)), 0.08, 4.0);
      }
      if (Number.isFinite(patch.rotDeg)) {
        tf.rot = (Number(patch.rotDeg) * Math.PI) / 180;
      }
      if (typeof patch.lockAspect === "boolean") tf.lockAspect = patch.lockAspect;
      this._applyTransformPreview();
      this._emitStateChange();
      return true;
    }

    nudgeTransform(dx, dy) {
      if (!this._transform) return false;
      this._transform.tx += Number(dx) || 0;
      this._transform.ty += Number(dy) || 0;
      this._applyTransformPreview();
      this._emitStateChange();
      return true;
    }

    flipTransformH() {
      if (!this._transform) return false;
      this._transform.sx = -this._transform.sx;
      this._applyTransformPreview();
      this._emitStateChange();
      return true;
    }

    flipTransformV() {
      if (!this._transform) return false;
      this._transform.sy = -this._transform.sy;
      this._applyTransformPreview();
      this._emitStateChange();
      return true;
    }

    resetTransform() {
      const tf = this._transform;
      if (!tf) return false;
      tf.tx = 0;
      tf.ty = 0;
      tf.sx = 1.0;
      tf.sy = 1.0;
      tf.rot = 0.0;
      this._applyTransformPreview();
      this._emitStateChange();
      return true;
    }

    cancelTransform(opts) {
      const tf = this._transform;
      if (!tf) return false;
      const syncIds = [];
      const rec = this._buffers.get(tf.partId);
      if (rec && tf.primaryBefore) {
        rec.editCtx.putImageData(tf.primaryBefore, 0, 0);
        syncIds.push(tf.partId);
      }
      if (tf.pairId && tf.pairBefore) {
        const prec = this._buffers.get(tf.pairId);
        if (prec) {
          prec.editCtx.putImageData(tf.pairBefore, 0, 0);
          syncIds.push(tf.pairId);
        }
      }
      this._transform = null;
      for (let i = 0; i < syncIds.length; i++) {
        this.syncPartToWebGL(syncIds[i], i === syncIds.length - 1);
      }
      if (!opts || !opts.keepTool) {
        this._tool = "paint";
      } else if (this._tool === "transform") {
        this._initTransformSession();
      }
      this._updateCanvasCursor();
      this.render();
      this._emitStateChange();
      return true;
    }

    commitTransform(opts) {
      const tf = this._transform;
      if (!tf) return false;
      const changed = this._isTransformChanged(tf);
      this._transform = null;

      const changedEntries = [];
      const changedIds = [];
      const thumbsMap = {};

      if (changed) {
        const items = [{ id: tf.partId, before: tf.primaryBefore }];
        if (tf.pairId && tf.pairBefore && this._symmetry === "paired_lr") {
          items.push({ id: tf.pairId, before: tf.pairBefore });
        }
        for (const it of items) {
          const rec = this._buffers.get(it.id);
          if (!rec) continue;
          const after = rec.editCtx.getImageData(0, 0, rec.width, rec.height);
          if (!imageDataEqual(it.before, after)) {
            changedEntries.push({ partId: it.id, before: it.before, after });
            changedIds.push(it.id);
            this._recomputePartModifiedFlag(it.id, after);
            this._invalidateThumb(it.id);
            thumbsMap[it.id] = this.getPartThumbnail(it.id);
            this._pendingGlSyncIds.add(it.id);
          }
        }
        this._flushGlSync();
      }

      if (changedEntries.length > 0) {
        this._pushHistory({ label: "transform", parts: changedEntries });
        this._emitPartModified(changedIds, thumbsMap);
      }

      if (!opts || !opts.keepTool) {
        this._tool = "paint";
      } else if (this._tool === "transform") {
        this._initTransformSession();
      }
      this._updateCanvasCursor();
      this.render();
      this._emitStateChange();
      return changedEntries.length > 0;
    }

    _drawTransformGizmo(ctx) {
      const tf = this._transform;
      if (!tf || this._tool !== "transform") return;
      const vp = this._getTransformHandlesViewport(tf);

      ctx.save();
      ctx.strokeStyle = "rgba(15, 23, 42, 0.72)";
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.moveTo(vp.nw.x, vp.nw.y);
      ctx.lineTo(vp.ne.x, vp.ne.y);
      ctx.lineTo(vp.se.x, vp.se.y);
      ctx.lineTo(vp.sw.x, vp.sw.y);
      ctx.closePath();
      ctx.stroke();

      ctx.strokeStyle = "#38bdf8";
      ctx.lineWidth = 1.5;
      ctx.setLineDash([5, 4]);
      ctx.stroke();
      ctx.setLineDash([]);

      ctx.strokeStyle = "#38bdf8";
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.moveTo(vp.n.x, vp.n.y);
      ctx.lineTo(vp.rot.x, vp.rot.y);
      ctx.stroke();

      ctx.fillStyle = tf.hoverHandle === "rot" || (tf.drag && tf.drag.handle === "rot") ? "#38bdf8" : "#0f172a";
      ctx.strokeStyle = "#38bdf8";
      ctx.lineWidth = 1.8;
      ctx.beginPath();
      ctx.arc(vp.rot.x, vp.rot.y, 6, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();

      ctx.strokeStyle = "rgba(56, 189, 248, 0.9)";
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.moveTo(vp.c.x - 6, vp.c.y); ctx.lineTo(vp.c.x + 6, vp.c.y);
      ctx.moveTo(vp.c.x, vp.c.y - 6); ctx.lineTo(vp.c.x, vp.c.y + 6);
      ctx.stroke();

      for (const k of ["nw", "n", "ne", "e", "se", "s", "sw", "w"]) {
        const pt = vp[k];
        const active = tf.hoverHandle === k || (tf.drag && tf.drag.handle === k);
        const r = k.length === 2 ? 4.8 : 4.0;
        ctx.fillStyle = active ? "#38bdf8" : "#ffffff";
        ctx.strokeStyle = "#0f172a";
        ctx.lineWidth = 1.6;
        ctx.fillRect(pt.x - r, pt.y - r, r * 2, r * 2);
        ctx.strokeRect(pt.x - r, pt.y - r, r * 2, r * 2);
      }

      if (this._isTransformChanged(tf)) {
        const deg = Math.round((tf.rot * 180 / Math.PI) * 10) / 10;
        const lbl = `Δ(${Math.round(tf.tx)},${Math.round(tf.ty)}) · ${Math.round(Math.abs(tf.sx) * 100)}%×${Math.round(Math.abs(tf.sy) * 100)}% · ${deg}°`;
        ctx.font = "600 10px ui-monospace, SFMono-Regular, monospace";
        const tw = ctx.measureText(lbl).width + 12;
        const bx = clamp(vp.c.x - tw * 0.5, 8, this._viewW - tw - 8);
        const by = clamp(Math.min(vp.nw.y, vp.ne.y, vp.rot.y) - 24, 34, this._viewH - 28);
        ctx.fillStyle = "rgba(15, 23, 42, 0.88)";
        ctx.fillRect(bx, by, tw, 18);
        ctx.strokeStyle = "rgba(56, 189, 248, 0.7)";
        ctx.lineWidth = 1;
        ctx.strokeRect(bx + 0.5, by + 0.5, tw - 1, 17);
        ctx.fillStyle = "#e0f2fe";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(lbl, bx + tw * 0.5, by + 9);
      }
      ctx.restore();
    }

    // -------------------------------------------------------------------------
    // Undo / Redo / Revert
    // -------------------------------------------------------------------------

    _pushHistory(entry) {
      this._undoStack.push(entry);
      if (this._undoStack.length > MAX_HISTORY) {
        this._undoStack.shift();
      }
      this._redoStack = [];
    }

    canUndo() {
      return this._undoStack.length > 0;
    }

    canRedo() {
      return this._redoStack.length > 0;
    }

    _restoreEditFromOrigCanvas(rec) {
      rec.editCtx.save();
      rec.editCtx.globalCompositeOperation = "source-over";
      rec.editCtx.globalAlpha = 1.0;
      rec.editCtx.clearRect(0, 0, rec.width, rec.height);
      rec.editCtx.imageSmoothingEnabled = false;
      rec.editCtx.drawImage(rec.origCanvas, 0, 0);
      rec.editCtx.restore();
    }

    _applyHistoryEntry(entry, useAfter) {
      const changedIds = [];
      const thumbsMap = {};
      for (const item of entry.parts) {
        const rec = this._buffers.get(item.partId);
        if (!rec) continue;
        const imgData = useAfter ? item.after : item.before;
        if (imageDataEqual(imgData, rec.origImageData)) {
          // Restore directly from origCanvas to avoid Skia putImageData/getImageData premultiply ±1 drift
          this._restoreEditFromOrigCanvas(rec);
          this._recomputePartModifiedFlag(item.partId, rec.origImageData);
        } else {
          rec.editCtx.putImageData(imgData, 0, 0);
          this._recomputePartModifiedFlag(item.partId, imgData);
        }
        this._invalidateThumb(item.partId);
        thumbsMap[item.partId] = this.getPartThumbnail(item.partId);
        changedIds.push(item.partId);
      }

      if (changedIds.length > 0) {
        for (let i = 0; i < changedIds.length; i++) {
          this.syncPartToWebGL(changedIds[i], i === changedIds.length - 1);
        }
        this.render();
        this._emitPartModified(changedIds, thumbsMap);
      }
      this._emitStateChange();
    }

    undo() {
      if (this._stroke) this._endStroke();
      if (this._smudge) this._endSmudge();
      if (this._liquify) this._endLiquify();
      if (this._transform) {
        if (this._isTransformChanged(this._transform)) {
          this.resetTransform();
          return true;
        }
        this.cancelTransform({ keepTool: true });
      }
      if (this._undoStack.length === 0) return false;
      const entry = this._undoStack.pop();
      this._redoStack.push(entry);
      this._applyHistoryEntry(entry, false);
      return true;
    }

    redo() {
      if (this._stroke) this._endStroke();
      if (this._smudge) this._endSmudge();
      if (this._liquify) this._endLiquify();
      if (this._transform) this.cancelTransform({ keepTool: true });
      if (this._redoStack.length === 0) return false;
      const entry = this._redoStack.pop();
      this._undoStack.push(entry);
      this._applyHistoryEntry(entry, true);
      return true;
    }

    revertPart(partId) {
      if (this._stroke) this._endStroke();
      if (this._smudge) this._endSmudge();
      if (this._liquify) this._endLiquify();
      if (this._transform) this.cancelTransform({ keepTool: true });
      const id = partId || this._activePartId;
      const rec = this._buffers.get(id);
      if (!rec) return false;

      const before = rec.editCtx.getImageData(0, 0, rec.width, rec.height);
      if (imageDataEqual(before, rec.origImageData) && !this._modifiedSet.has(id)) return false;

      const after = cloneImageData(rec.origImageData);
      this._restoreEditFromOrigCanvas(rec);
      this._modifiedSet.delete(id);
      this._unsavedSet.delete(id);
      this._invalidateThumb(id);
      const thumb = this.getPartThumbnail(id);

      this._pushHistory({
        label: "revert_part",
        parts: [{ partId: id, before, after }],
      });

      this.syncPartToWebGL(id, true);
      this.render();
      this._emitPartModified([id], { [id]: thumb });
      this._emitStateChange();
      return true;
    }

    revertAll() {
      if (this._stroke) this._endStroke();
      if (this._smudge) this._endSmudge();
      if (this._liquify) this._endLiquify();
      if (this._transform) this.cancelTransform({ keepTool: true });
      const entries = [];
      const changedIds = [];
      const thumbsMap = {};

      for (const id of this._partOrder) {
        const rec = this._buffers.get(id);
        if (!rec) continue;
        const before = rec.editCtx.getImageData(0, 0, rec.width, rec.height);
        if (imageDataEqual(before, rec.origImageData) && !this._modifiedSet.has(id)) continue;
        const after = cloneImageData(rec.origImageData);
        this._restoreEditFromOrigCanvas(rec);
        this._modifiedSet.delete(id);
        this._unsavedSet.delete(id);
        this._invalidateThumb(id);
        thumbsMap[id] = this.getPartThumbnail(id);
        entries.push({ partId: id, before, after });
        changedIds.push(id);
      }

      if (entries.length === 0) return false;

      this._pushHistory({ label: "revert_all", parts: entries });
      for (let i = 0; i < changedIds.length; i++) {
        this.syncPartToWebGL(changedIds[i], i === changedIds.length - 1);
      }
      this.render();
      this._emitPartModified(changedIds, thumbsMap);
      this._emitStateChange();
      return true;
    }

    // -------------------------------------------------------------------------
    // Auto Character Palette Swatches (~10 well-separated colors)
    // -------------------------------------------------------------------------

    _extractTopBucketColors(partIds, maxColors) {
      const buckets = new Map();
      let tinyCanvas = null, tinyCtx = null;
      for (const id of partIds) {
        const rec = this._rawBufferGet ? this._rawBufferGet(id) : this._buffers.get(id);
        if (!rec) continue;
        let data, pixelCount, step;
        if (rec._hydrated && rec.origImageData) {
          data = rec.origImageData.data;
          pixelCount = rec.width * rec.height;
          step = Math.max(1, Math.floor(pixelCount / 3200));
        } else if (this._atlasImg && rec.sw > 0 && rec.sh > 0) {
          if (!tinyCanvas) {
            tinyCanvas = createOffscreenCanvas(64, 64);
            tinyCtx = tinyCanvas.getContext("2d", { willReadFrequently: true });
          }
          tinyCtx.clearRect(0, 0, 64, 64);
          tinyCtx.drawImage(this._atlasImg, rec.sx, rec.sy, rec.sw, rec.sh, 0, 0, 64, 64);
          data = tinyCtx.getImageData(0, 0, 64, 64).data;
          pixelCount = 64 * 64;
          step = 2;
        } else {
          continue;
        }
        for (let i = 0; i < pixelCount; i += step) {
          const idx = i * 4;
          const a = data[idx + 3];
          if (a < 210) continue;
          const r = data[idx];
          const g = data[idx + 1];
          const b = data[idx + 2];
          const key = ((r >> 4) << 8) | ((g >> 4) << 4) | (b >> 4);
          let entry = buckets.get(key);
          if (!entry) {
            entry = { count: 0, r: 0, g: 0, b: 0 };
            buckets.set(key, entry);
          }
          entry.count++;
          entry.r += r;
          entry.g += g;
          entry.b += b;
        }
      }

      const sorted = Array.from(buckets.values()).sort((a, b) => b.count - a.count);
      const out = [];
      for (const b of sorted) {
        if (out.length >= maxColors) break;
        out.push({
          r: Math.round(b.r / b.count),
          g: Math.round(b.g / b.count),
          b: Math.round(b.b / b.count),
          count: b.count,
        });
      }
      return out;
    }

    getPartSwatches(partId, count = 8) {
      const targetId = partId || this._activePartId;
      const targetCount = clamp(Math.round(count || 8), 3, 16);
      if (!this._ready || !targetId) return [];
      const rec = this._buffers.get(targetId);
      if (!rec) return [];

      const cached = this._partSwatchesCache.get(targetId);
      if (cached && cached.length >= targetCount) {
        return cached.slice(0, targetCount);
      }

      // Extract live colors from editCtx (reflects edits too!) including thin semi-opaque strokes
      const imgData = rec.editCtx.getImageData(0, 0, rec.width, rec.height).data;
      const pixelCount = rec.width * rec.height;
      const step = Math.max(1, Math.floor(pixelCount / 4800));

      const collectBuckets = (alphaMin, quantShift) => {
        const buckets = new Map();
        for (let i = 0; i < pixelCount; i += step) {
          const idx = i * 4;
          const a = imgData[idx + 3];
          if (a < alphaMin) continue;
          const r = imgData[idx];
          const g = imgData[idx + 1];
          const b = imgData[idx + 2];
          const key = ((r >> quantShift) << 10) | ((g >> quantShift) << 5) | (b >> quantShift);
          let entry = buckets.get(key);
          if (!entry) {
            entry = { count: 0, r: 0, g: 0, b: 0 };
            buckets.set(key, entry);
          }
          entry.count++;
          entry.r += r;
          entry.g += g;
          entry.b += b;
        }
        return Array.from(buckets.values())
          .sort((a, b) => b.count - a.count)
          .map((b) => ({
            r: Math.round(b.r / b.count),
            g: Math.round(b.g / b.count),
            b: Math.round(b.b / b.count),
            count: b.count,
          }));
      };

      let candidates = collectBuckets(155, 3);
      if (candidates.length < 4) {
        candidates = collectBuckets(48, 3);
      }

      const colorDist = (c1, c2) => {
        const dr = c1.r - c2.r;
        const dg = c1.g - c2.g;
        const db = c1.b - c2.b;
        return Math.sqrt(dr * dr * 0.30 + dg * dg * 0.59 + db * db * 0.11);
      };

      const picked = [];
      for (const minDist of [30, 20, 13, 7, 3]) {
        for (const cand of candidates) {
          if (picked.length >= targetCount) break;
          if (picked.every((p) => colorDist(p, cand) >= minDist)) {
            picked.push(cand);
          }
        }
        if (picked.length >= targetCount) break;
      }

      // Sort artist-friendly from highlight -> midtone -> dark lineart
      picked.sort((a, b) => {
        const lumA = 0.299 * a.r + 0.587 * a.g + 0.114 * a.b;
        const lumB = 0.299 * b.r + 0.587 * b.g + 0.114 * b.b;
        return lumB - lumA;
      });

      const hexes = picked.map((c) => rgbToHex(c.r, c.g, c.b));
      this._partSwatchesCache.set(targetId, hexes);
      return hexes;
    }

    getCharacterSwatches(count = 10) {
      const targetCount = clamp(Math.round(count || 10), 4, 24);
      if (this._swatchesCache && this._swatchesCache.length >= targetCount) {
        return this._swatchesCache.slice(0, targetCount);
      }
      if (!this._ready) {
        return ["#fce7dc", "#1e293b", "#38bdf8", "#f472b6", "#ffffff", "#334155", "#6366f1", "#fbbf24"];
      }

      // Sample semantically diverse character zones in artist priority order
      const zones = [
        { ids: ["face_base"], take: 3 },
        { ids: ["eye_l_iris", "eye_r_iris"], take: 4 },
        { ids: ["bangs_center", "bangs_inner_l", "hair_crown", "bangs_front_veil", "side_hair_l", "back_hair_veil"], take: 4 },
        { ids: ["eye_l_lash_upper", "brow_l", "mouth_closed"], take: 2 },
        { ids: ["mouth_open"], take: 3 },
        { ids: ["halo"], take: 3 },
        { ids: ["body"], take: 5 },
      ];

      const pool = [];
      for (const z of zones) {
        const existing = z.ids.filter((id) => this._buffers.has(id));
        if (existing.length === 0) continue;
        const colors = this._extractTopBucketColors(existing, z.take);
        for (const c of colors) pool.push(c);
      }

      // Also include any remaining parts if character has non-standard IDs
      if (pool.length < targetCount * 2) {
        const extra = this._extractTopBucketColors(this._partOrder, targetCount * 2);
        for (const c of extra) pool.push(c);
      }

      const picked = [];
      const colorDist = (c1, c2) => {
        const dr = c1.r - c2.r;
        const dg = c1.g - c2.g;
        const db = c1.b - c2.b;
        return Math.sqrt(dr * dr * 0.30 + dg * dg * 0.59 + db * db * 0.11);
      };

      for (const minDist of [34, 22, 12, 0]) {
        for (const cand of pool) {
          if (picked.length >= targetCount) break;
          if (picked.every((p) => colorDist(p, cand) >= minDist)) {
            picked.push(cand);
          }
        }
        if (picked.length >= targetCount) break;
      }

      const hexes = picked.map((c) => rgbToHex(c.r, c.g, c.b));
      this._swatchesCache = hexes;
      return hexes.slice(0, targetCount);
    }

    // -------------------------------------------------------------------------
    // Exports & Server Save Payload
    // -------------------------------------------------------------------------

    exportPartPng(partId) {
      const id = partId || this._activePartId;
      const rec = this._buffers.get(id);
      if (!rec) return null;
      return {
        partId: id,
        filename: `${id}.png`,
        dataUrl: rec.editCanvas.toDataURL("image/png"),
        width: rec.width,
        height: rec.height,
      };
    }

    downloadPartPng(partId) {
      const id = partId || this._activePartId;
      const rec = this._buffers.get(id);
      if (!rec || !rec.editCanvas) return false;
      const filename = `${id}.png`;
      if (typeof rec.editCanvas.toBlob === "function") {
        rec.editCanvas.toBlob((blob) => {
          if (blob) triggerBlobUrlDownload(blob, filename);
        }, "image/png");
        return true;
      }
      const exp = this.exportPartPng(id);
      return exp ? triggerDownload(exp.dataUrl, exp.filename) : false;
    }

    buildAtlasCanvas() {
      if (!this._ready) return null;
      const aw = this._atlasW;
      const ah = this._atlasH;
      const c = createOffscreenCanvas(aw, ah);
      const ctx = c.getContext("2d");
      ctx.clearRect(0, 0, aw, ah);
      ctx.imageSmoothingEnabled = false;

      for (const id of this._partOrder) {
        const rec = this._rawBufferGet ? this._rawBufferGet(id) : this._buffers.get(id);
        if (!rec || !rec.part.atlas_rect) continue;
        const [rx, ry, rw, rh] = rec.part.atlas_rect;
        if (rec._hydrated && rec.editCanvas) {
          ctx.drawImage(rec.editCanvas, 0, 0, rec.width, rec.height, rx, ry, rw, rh);
        } else if (this._atlasImg && rec.sw > 0 && rec.sh > 0) {
          ctx.drawImage(this._atlasImg, rec.sx, rec.sy, rec.sw, rec.sh, rx, ry, rw, rh);
        }
      }
      return c;
    }

    exportAtlasPng() {
      const c = this.buildAtlasCanvas();
      if (!c) return null;
      return {
        filename: (this._rig && this._rig.atlas_file) || "texture_00.png",
        dataUrl: c.toDataURL("image/png"),
        width: c.width,
        height: c.height,
      };
    }

    downloadAtlasPng() {
      const c = this.buildAtlasCanvas();
      if (!c) return false;
      const filename = (this._rig && this._rig.atlas_file) || "texture_00.png";
      if (typeof c.toBlob === "function") {
        c.toBlob((blob) => {
          if (blob) triggerBlobUrlDownload(blob, filename);
        }, "image/png");
        return true;
      }
      const exp = this.exportAtlasPng();
      return exp ? triggerDownload(exp.dataUrl, exp.filename) : false;
    }

    getModifiedLayersPayload(partIds) {
      const ids = Array.isArray(partIds) && partIds.length > 0
        ? partIds
        : this.getModifiedPartIds();
      const layers = [];
      for (const id of ids) {
        const exp = this.exportPartPng(id);
        if (exp) {
          layers.push({
            part_id: exp.partId,
            png_data_url: exp.dataUrl,
          });
        }
      }
      return { layers };
    }

    exportPartBlob(partId) {
      const id = partId || this._activePartId;
      const rec = this._buffers.get(id);
      if (!rec || !rec.editCanvas) return Promise.resolve(null);
      return new Promise((resolve) => {
        if (typeof rec.editCanvas.toBlob === "function") {
          rec.editCanvas.toBlob((blob) => resolve(blob || null), "image/png");
        } else {
          resolve(null);
        }
      });
    }

    exportModifiedLayersMap() {
      const out = {};
      if (!this._ready) return out;
      for (const id of this.getModifiedPartIds()) {
        const rec = this._buffers.get(id);
        if (!rec || !rec.editCanvas) continue;
        out[id] = rec.editCanvas.toDataURL("image/png");
      }
      return out;
    }

    async applyPaintedLayersMap(layersMap, opts) {
      if (!this._ready || !layersMap || typeof layersMap !== "object") {
        return { restoredCount: 0, restoredIds: [] };
      }
      const silent = !!(opts && opts.silent);
      const replaceExisting = !!(opts && opts.replaceExisting);

      if (this._stroke) this._endStroke();
      if (this._smudge) this._endSmudge();
      if (this._liquify) this._endLiquify();
      if (this._transform) this.cancelTransform({ keepTool: true });

      const loadImageFromSource = (src) => new Promise((resolve, reject) => {
        if (!src) return reject(new Error("Empty layer source"));
        const img = new Image();
        let tempUrl = null;
        img.onload = () => {
          if (tempUrl) {
            try { URL.revokeObjectURL(tempUrl); } catch (_) {}
          }
          resolve(img);
        };
        img.onerror = (err) => {
          if (tempUrl) {
            try { URL.revokeObjectURL(tempUrl); } catch (_) {}
          }
          reject(err || new Error("Failed to decode layer image"));
        };
        if (typeof Blob !== "undefined" && src instanceof Blob) {
          tempUrl = URL.createObjectURL(src);
          img.src = tempUrl;
        } else if (typeof src === "string") {
          img.src = src;
        } else {
          reject(new Error("Unsupported layer image source"));
        }
      });

      const touchedIds = [];
      const restoredIds = [];
      const thumbsMap = {};

      // When loading a saved workspace file, restore unmodified parts back to their original first
      if (replaceExisting) {
        for (const id of Array.from(this._modifiedSet)) {
          if (Object.prototype.hasOwnProperty.call(layersMap, id)) continue;
          const rec = this._buffers.get(id);
          if (!rec) continue;
          this._restoreEditFromOrigCanvas(rec);
          this._modifiedSet.delete(id);
          this._unsavedSet.delete(id);
          this._invalidateThumb(id);
          thumbsMap[id] = this.getPartThumbnail(id);
          touchedIds.push(id);
        }
      }

      for (const [partId, src] of Object.entries(layersMap)) {
        const rec = this._buffers.get(partId);
        if (!rec || !src) continue;
        try {
          const img = await loadImageFromSource(src);
          const ctx = rec.editCtx;
          ctx.save();
          ctx.globalCompositeOperation = "source-over";
          ctx.globalAlpha = 1.0;
          ctx.clearRect(0, 0, rec.width, rec.height);
          const exact = (img.naturalWidth || img.width) === rec.width && (img.naturalHeight || img.height) === rec.height;
          ctx.imageSmoothingEnabled = !exact;
          if (!exact) ctx.imageSmoothingQuality = "high";
          ctx.drawImage(img, 0, 0, rec.width, rec.height);
          ctx.restore();

          const after = ctx.getImageData(0, 0, rec.width, rec.height);
          this._recomputePartModifiedFlag(partId, after);
          this._invalidateThumb(partId);
          thumbsMap[partId] = this.getPartThumbnail(partId);
          restoredIds.push(partId);
          if (!touchedIds.includes(partId)) touchedIds.push(partId);
        } catch (err) {
          console.warn(`PartPainter: skipped restoring layer ${partId}:`, err);
        }
      }

      if (touchedIds.length > 0) {
        for (let i = 0; i < touchedIds.length; i++) {
          this.syncPartToWebGL(touchedIds[i], i === touchedIds.length - 1);
        }
        this.render();
        if (!silent) {
          this._emitPartModified(touchedIds, thumbsMap);
          this._emitStateChange();
        }
      }

      return { restoredCount: restoredIds.length, restoredIds, thumbsMap, touchedIds };
    }

    // -------------------------------------------------------------------------
    // Live Brush Dab Preview Helper (for Right Panel Brush Controls)
    // -------------------------------------------------------------------------

    renderBrushPreview(previewCanvas) {
      if (!previewCanvas) return;
      const ctx = previewCanvas.getContext("2d");
      if (!ctx) return;
      const w = previewCanvas.width || 56;
      const h = previewCanvas.height || 56;

      // Subtle checkerboard background
      const sq = 7;
      for (let y = 0; y < h; y += sq) {
        for (let x = 0; x < w; x += sq) {
          const even = (((x / sq) | 0) + ((y / sq) | 0)) % 2 === 0;
          ctx.fillStyle = even ? "#252b3b" : "#1a1f2d";
          ctx.fillRect(x, y, sq, sq);
        }
      }

      const maxDia = Math.min(w, h) - 10;
      const dispSize = clamp(
        4 + (Math.sqrt(this._size) / Math.sqrt(this._maxBrushSize)) * (maxDia - 4),
        3,
        maxDia
      );
      const cx = w * 0.5;
      const cy = h * 0.5;

      if (this._tool === "erase") {
        // Show clean coral-bordered transparent punch preview
        ctx.save();
        ctx.fillStyle = "rgba(244, 63, 94, 0.22)";
        ctx.strokeStyle = "rgba(251, 113, 133, 0.92)";
        ctx.lineWidth = 1.5;
        ctx.setLineDash([3, 2]);
        if (this._preset === "pixel") {
          const s = Math.max(3, Math.round(dispSize));
          ctx.fillRect(cx - s * 0.5, cy - s * 0.5, s, s);
          ctx.strokeRect(cx - s * 0.5 + 0.5, cy - s * 0.5 + 0.5, s - 1, s - 1);
        } else {
          ctx.beginPath();
          ctx.arc(cx, cy, dispSize * 0.5, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();
        }
        ctx.restore();
        return;
      }

      if (this._tool === "smudge") {
        // Show soft cyan-teal blend ring preview for Smudge tool
        ctx.save();
        const r = Math.max(2, dispSize * 0.5);
        const grad = ctx.createRadialGradient(cx, cy, 0, cx, cy, r);
        grad.addColorStop(0, "rgba(34, 211, 238, 0.85)");
        grad.addColorStop(0.65, "rgba(56, 189, 248, 0.35)");
        grad.addColorStop(1, "rgba(34, 211, 238, 0)");
        ctx.fillStyle = grad;
        ctx.beginPath();
        ctx.arc(cx, cy, r, 0, Math.PI * 2);
        ctx.fill();
        ctx.strokeStyle = "rgba(34, 211, 238, 0.92)";
        ctx.lineWidth = 1.4;
        ctx.beginPath();
        ctx.arc(cx, cy, r, 0, Math.PI * 2);
        ctx.stroke();
        ctx.restore();
        return;
      }

      const previewColor = this._tool === "restore" ? "#34d399" : this._color;
      ctx.save();
      ctx.globalAlpha = this._opacity;
      if (this._preset === "pixel") {
        const s = Math.max(3, Math.round(dispSize));
        ctx.fillStyle = previewColor;
        ctx.fillRect(Math.round(cx - s * 0.5), Math.round(cy - s * 0.5), s, s);
      } else if (this._preset === "halftone") {
        const r = Math.max(3, dispSize * 0.5);
        ctx.beginPath();
        ctx.arc(cx, cy, r, 0, Math.PI * 2);
        ctx.clip();
        const miniPitch = clamp(Math.round(this._halftonePitch * 0.55), 5, 11);
        const pat = this._getHalftonePattern(ctx, previewColor, miniPitch, this._hardness);
        ctx.fillStyle = pat || previewColor;
        ctx.fillRect(cx - r, cy - r, r * 2, r * 2);
      } else {
        const dab = buildDabCanvas(this._preset, dispSize, this._hardness, hexToRgb(previewColor));
        ctx.drawImage(dab, cx - dab.width * 0.5, cy - dab.height * 0.5);
      }
      ctx.restore();
    }

    // -------------------------------------------------------------------------
    // Viewport Rendering (Backdrop, Onion-Skin, Active Part, Grid, Guides, Cursors)
    // -------------------------------------------------------------------------

    _getCheckerPattern(ctx, kind) {
      const key = `${kind}`;
      if (this._checkerPatternCache.has(key)) return this._checkerPatternCache.get(key);
      const sq = 10;
      const c = createOffscreenCanvas(sq * 2, sq * 2);
      const pctx = c.getContext("2d");
      let c1, c2;
      if (kind === "light_part") {
        c1 = "#f8fafc"; c2 = "#e2e8f0";
      } else if (kind === "dark_part") {
        c1 = "#1c2231"; c2 = "#151a26";
      } else {
        // High-clarity studio transparency checkerboard bounded inside the active part canvas
        c1 = "#32394a"; c2 = "#252b39";
      }
      pctx.fillStyle = c1;
      pctx.fillRect(0, 0, sq * 2, sq * 2);
      pctx.fillStyle = c2;
      pctx.fillRect(sq, 0, sq, sq);
      pctx.fillRect(0, sq, sq, sq);
      const pat = ctx.createPattern(c, "repeat");
      this._checkerPatternCache.set(key, pat);
      return pat;
    }

    _scheduleRender() {
      if (this._renderRaf || this._destroyed) return;
      this._renderRaf = requestAnimationFrame(() => {
        this._renderRaf = 0;
        this.render();
      });
    }

    render() {
      if (!this._canvas || !this._ctx || this._destroyed) return;
      if (this._viewW <= 0 || this._viewH <= 0) return;

      const ctx = this._ctx;
      const vw = this._viewW;
      const vh = this._viewH;
      const dpr = this._dpr;

      ctx.save();
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      // 1. Outer Studio Pasteboard Mat (theme-matched drafting board outside the isolated part canvas)
      const isLightBackdrop = this._backdrop === "light";
      const rootStyle = (typeof getComputedStyle === "function" && document.documentElement)
        ? getComputedStyle(document.documentElement)
        : null;
      const cssPasteboard = rootStyle ? rootStyle.getPropertyValue("--paint-pasteboard").trim() : "";
      const isLightTheme = document.documentElement && document.documentElement.dataset.themeMode === "light";
      let pasteboardBg = cssPasteboard || (isLightTheme ? "#e5e0f2" : "#0b1122");
      if (isLightBackdrop) {
        pasteboardBg = "#d8dfec";
      } else if (this._backdrop === "dark") {
        pasteboardBg = "#090d17";
      } else if (this._backdrop === "green") {
        pasteboardBg = "#0d1612";
      }
      ctx.fillStyle = pasteboardBg;
      ctx.fillRect(0, 0, vw, vh);

      // Subtle architectural drafting dots on the outer pasteboard mat
      if (this._backdrop === "checker") {
        ctx.save();
        ctx.fillStyle = isLightTheme ? "rgba(45, 32, 92, 0.14)" : "rgba(148, 178, 255, 0.12)";
        const step = 22;
        for (let gy = 11; gy < vh; gy += step) {
          for (let gx = 11; gx < vw; gx += step) {
            ctx.fillRect(gx, gy, 1.5, 1.5);
          }
        }
        ctx.restore();
      }

      if (!this._ready || !this._activePartId) {
        ctx.fillStyle = isLightBackdrop ? "#475569" : "#94a3b8";
        ctx.font = "13px system-ui, -apple-system, sans-serif";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText("Loading Live2D character atlas...", vw * 0.5, vh * 0.5);
        ctx.restore();
        return;
      }

      const activeRec = this._buffers.get(this._activePartId);
      if (!activeRec) {
        ctx.restore();
        return;
      }

      const originX = this._partToViewportCssX(0);
      const originY = this._partToViewportCssY(0);
      const dispW = activeRec.width * this._zoom;
      const dispH = activeRec.height * this._zoom;
      const crispPixels = this._zoom >= 4.0;
      const activeBbox = activeRec.part.bbox;
      const pairedId = this._symmetry === "paired_lr" ? this.getPairedPartId(this._activePartId) : null;

      const rectX = Math.floor(originX);
      const rectY = Math.floor(originY);
      const rectW = Math.max(1, Math.round(dispW));
      const rectH = Math.max(1, Math.round(dispH));
      const visX0 = Math.max(0, rectX);
      const visY0 = Math.max(0, rectY);
      const visX1 = Math.min(vw, rectX + rectW);
      const visY1 = Math.min(vh, rectY + rectH);
      const visW = visX1 - visX0;
      const visH = visY1 - visY0;
      const artboardHasVisibleEdge = (rectX > 0 || rectY > 0 || rectX + rectW < vw || rectY + rectH < vh);

      // 2. Bounded Isolated Part Canvas Artboard (drop shadow + backdrop strictly inside part bounds)
      if (visW > 0 && visH > 0) {
        if (artboardHasVisibleEdge) {
          const sx0 = Math.max(-32, rectX);
          const sy0 = Math.max(-32, rectY);
          const sx1 = Math.min(vw + 32, rectX + rectW);
          const sy1 = Math.min(vh + 32, rectY + rectH);
          ctx.save();
          ctx.shadowColor = isLightBackdrop ? "rgba(15, 23, 42, 0.20)" : "rgba(0, 0, 0, 0.55)";
          ctx.shadowBlur = 22;
          ctx.shadowOffsetX = 0;
          ctx.shadowOffsetY = 6;
          ctx.fillStyle = isLightBackdrop
            ? "#f8fafc"
            : (this._backdrop === "green" ? "#00e040" : "#181d2a");
          ctx.fillRect(sx0, sy0, Math.max(1, sx1 - sx0), Math.max(1, sy1 - sy0));
          ctx.restore();
        }

        ctx.save();
        if (this._backdrop === "dark") {
          ctx.fillStyle = "#161b28";
          ctx.fillRect(visX0, visY0, visW, visH);
          ctx.fillStyle = this._getCheckerPattern(ctx, "dark_part");
          ctx.globalAlpha = 0.45;
          ctx.fillRect(visX0, visY0, visW, visH);
        } else if (this._backdrop === "light") {
          ctx.fillStyle = "#f8fafc";
          ctx.fillRect(visX0, visY0, visW, visH);
          ctx.fillStyle = this._getCheckerPattern(ctx, "light_part");
          ctx.globalAlpha = 0.65;
          ctx.fillRect(visX0, visY0, visW, visH);
        } else if (this._backdrop === "green") {
          ctx.fillStyle = "#00e040";
          ctx.fillRect(visX0, visY0, visW, visH);
        } else {
          ctx.fillStyle = this._getCheckerPattern(ctx, "checker");
          ctx.fillRect(visX0, visY0, visW, visH);
        }
        ctx.strokeStyle = isLightTheme ? "rgba(45, 32, 92, 0.45)" : "rgba(120, 155, 255, 0.28)";
        ctx.lineWidth = 1.5;
        ctx.strokeRect(originX - 0.75, originY - 0.75, dispW + 1.5, dispH + 1.5);
        ctx.restore();
      }

      // 3. Optional Opt-In Onion-Skin Reference (Surrounding Parts — NEVER drawn when onionSkin === false)
      const onionActive = this._onionSkin && this._onionOpacity > 0.005;
      if (onionActive) {
        const sortedParts = this._rig.parts.slice().sort((a, b) => (a.z || 0) - (b.z || 0));
        ctx.save();
        ctx.imageSmoothingEnabled = !crispPixels;
        for (const p of sortedParts) {
          if (p.id === this._activePartId || p.visible === false) continue;
          const rec = this._rawBufferGet ? this._rawBufferGet(p.id) : this._buffers.get(p.id);
          if (!rec) continue;
          const dx = originX + (p.bbox[0] - activeBbox[0]) * this._zoom;
          const dy = originY + (p.bbox[1] - activeBbox[1]) * this._zoom;
          const dw = rec.width * this._zoom;
          const dh = rec.height * this._zoom;
          if (dx + dw < -4 || dy + dh < -4 || dx > vw + 4 || dy > vh + 4) continue;
          // Show paired partner slightly brighter when paired_lr symmetry is active
          ctx.globalAlpha = (pairedId && p.id === pairedId)
            ? Math.max(this._onionOpacity, 0.55)
            : this._onionOpacity;
          if (rec._hydrated && rec.editCanvas) {
            ctx.drawImage(rec.editCanvas, dx, dy, dw, dh);
          } else if (this._atlasImg && rec.sw > 0 && rec.sh > 0) {
            ctx.drawImage(this._atlasImg, rec.sx, rec.sy, rec.sw, rec.sh, dx, dy, dw, dh);
          }
        }
        ctx.restore();
      }

      // 4. Active Selected Part Editable RGBA Buffer (or Original when holding Compare '\')
      ctx.save();
      ctx.imageSmoothingEnabled = !crispPixels;
      ctx.drawImage(this._compareOriginal ? activeRec.origCanvas : activeRec.editCanvas, originX, originY, dispW, dispH);
      ctx.restore();

      if (this._compareOriginal) {
        ctx.save();
        ctx.font = "600 11px system-ui, -apple-system, sans-serif";
        const lbl = "Showing Original (release \\ to return)";
        const tw = ctx.measureText(lbl).width + 18;
        const bx = Math.max(8, (vw - tw) * 0.5);
        const by = 40;
        ctx.fillStyle = "rgba(15, 23, 42, 0.88)";
        ctx.fillRect(bx, by, tw, 24);
        ctx.strokeStyle = "rgba(251, 191, 36, 0.85)";
        ctx.lineWidth = 1.2;
        ctx.strokeRect(bx + 0.5, by + 0.5, tw - 1, 23);
        ctx.fillStyle = "#fde68a";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(lbl, bx + tw * 0.5, by + 12);
        ctx.restore();
      }

      // 5. Crisp Active Part Artboard Frame Border (HUD top-left displays active name & dims cleanly)
      ctx.save();
      ctx.strokeStyle = isLightBackdrop
        ? "rgba(15, 23, 42, 0.30)"
        : "rgba(148, 163, 184, 0.48)";
      ctx.lineWidth = 1;
      ctx.strokeRect(rectX + 0.5, rectY + 0.5, rectW, rectH);
      ctx.restore();

      // 6. Paired Partner Outline (only when Onion-Skin is enabled and partner is in viewport)
      if (onionActive && pairedId) {
        const pairRec = this._buffers.get(pairedId);
        if (pairRec) {
          const pdx = originX + (pairRec.part.bbox[0] - activeBbox[0]) * this._zoom;
          const pdy = originY + (pairRec.part.bbox[1] - activeBbox[1]) * this._zoom;
          const pdw = pairRec.width * this._zoom;
          const pdh = pairRec.height * this._zoom;
          if (pdx + pdw >= 0 && pdy + pdh >= 0 && pdx <= vw && pdy <= vh) {
            ctx.save();
            ctx.strokeStyle = "rgba(56, 189, 248, 0.78)";
            ctx.lineWidth = 1.25;
            ctx.setLineDash([5, 4]);
            ctx.strokeRect(Math.floor(pdx) + 0.5, Math.floor(pdy) + 0.5, Math.round(pdw), Math.round(pdh));
            ctx.setLineDash([]);
            ctx.font = "600 10px system-ui, -apple-system, sans-serif";
            const tag = `↔ ${pairRec.part.name || pairedId}`;
            const tw = ctx.measureText(tag).width + 10;
            const tx = clamp(pdx, 6, vw - tw - 6);
            const ty = Math.max(6, pdy - 20);
            ctx.fillStyle = "rgba(15, 23, 42, 0.78)";
            ctx.fillRect(tx, ty, tw, 16);
            ctx.fillStyle = "#7dd3fc";
            ctx.textAlign = "left";
            ctx.textBaseline = "middle";
            ctx.fillText(tag, tx + 5, ty + 8);
            ctx.restore();
          }
        }
      }

      // 7. Optional Faint Pixel Grid at >= 8x Zoom
      if (this._showPixelGrid && this._zoom >= 8.0) {
        const xStart = Math.max(0, Math.floor((0 - originX) / this._zoom));
        const xEnd = Math.min(activeRec.width, Math.ceil((vw - originX) / this._zoom));
        const yStart = Math.max(0, Math.floor((0 - originY) / this._zoom));
        const yEnd = Math.min(activeRec.height, Math.ceil((vh - originY) / this._zoom));

        ctx.save();
        ctx.strokeStyle = this._backdrop === "light"
          ? "rgba(15, 23, 42, 0.14)"
          : "rgba(148, 163, 184, 0.20)";
        ctx.lineWidth = 1;
        ctx.beginPath();
        const topClamped = Math.max(0, originY);
        const botClamped = Math.min(vh, originY + dispH);
        const leftClamped = Math.max(0, originX);
        const rightClamped = Math.min(vw, originX + dispW);

        for (let px = xStart; px <= xEnd; px++) {
          const gx = Math.round(originX + px * this._zoom) + 0.5;
          ctx.moveTo(gx, topClamped);
          ctx.lineTo(gx, botClamped);
        }
        for (let py = yStart; py <= yEnd; py++) {
          const gy = Math.round(originY + py * this._zoom) + 0.5;
          ctx.moveTo(leftClamped, gy);
          ctx.lineTo(rightClamped, gy);
        }
        ctx.stroke();
        ctx.restore();
      }

      // 8. Symmetry Axis Guide Line
      if (this._showSymmetryGuide && this._symmetry !== "off") {
        let axisLocalX = null;
        let axisLabel = "";
        const headCx = this._getHeadCenterX();

        if (this._symmetry === "part_x") {
          axisLocalX = activeRec.width * 0.5;
          axisLabel = "Part Mirror";
        } else if (this._symmetry === "canvas_x") {
          axisLocalX = headCx - activeBbox[0];
          axisLabel = "Face Center";
        } else if (this._symmetry === "paired_lr") {
          axisLocalX = headCx - activeBbox[0];
          axisLabel = pairedId ? "L ↔ R Axis" : "Single Part";
        }

        if (axisLocalX !== null) {
          const axVx = Math.round(this._partToViewportCssX(axisLocalX)) + 0.5;
          if (axVx >= -2 && axVx <= vw + 2) {
            ctx.save();
            // Dual-contrast dashed axis line
            ctx.lineWidth = 2.5;
            ctx.strokeStyle = "rgba(15, 23, 42, 0.55)";
            ctx.setLineDash([6, 5]);
            ctx.beginPath();
            ctx.moveTo(axVx, 0);
            ctx.lineTo(axVx, vh);
            ctx.stroke();

            ctx.lineWidth = 1.25;
            ctx.strokeStyle = this._symmetry === "paired_lr" ? "#38bdf8" : "#a78bfa";
            ctx.beginPath();
            ctx.moveTo(axVx, 0);
            ctx.lineTo(axVx, vh);
            ctx.stroke();
            ctx.setLineDash([]);

            // Axis label pill cleanly below top HUD bar
            ctx.font = "600 10px system-ui, -apple-system, sans-serif";
            const lw = ctx.measureText(axisLabel).width + 12;
            const lx = clamp(axVx - lw * 0.5, 6, vw - lw - 6);
            const ly = 36;
            ctx.fillStyle = "rgba(15, 23, 42, 0.82)";
            ctx.fillRect(lx, ly, lw, 18);
            ctx.strokeStyle = this._symmetry === "paired_lr" ? "rgba(56, 189, 248, 0.65)" : "rgba(167, 139, 250, 0.65)";
            ctx.lineWidth = 1;
            ctx.strokeRect(lx + 0.5, ly + 0.5, lw - 1, 17);
            ctx.fillStyle = "#f8fafc";
            ctx.textAlign = "center";
            ctx.textBaseline = "middle";
            ctx.fillText(axisLabel, lx + lw * 0.5, ly + 9);
            ctx.restore();
          }
        }
      }

      // 9. Interactive Free-Transform Gizmo OR Live Brush & Mirrored Brush Cursor Rings
      if (this._tool === "transform" && this._transform) {
        this._drawTransformGizmo(ctx);
      } else if (this._cursor.inside && !this._panning && !this._spaceHeld && this._tool !== "pan") {
        const effectiveTool = this._altHeld ? "eyedropper" : this._tool;
        this._drawCursorOverlay(ctx, activeRec, effectiveTool);
      }

      ctx.restore();

      // 10. Keep bound live Partner Mirror Preview canvas in 60fps sync
      if (this._partnerPreviewCanvas) {
        this.renderPartnerPreview(this._partnerPreviewCanvas);
      }
    }

    _drawSingleBrushRing(ctx, partX, partY, isMirror, tool) {
      const vx = this._partToViewportCssX(partX);
      const vy = this._partToViewportCssY(partY);
      const vw = this._viewW;
      const vh = this._viewH;
      const isLiquify = tool === "liquify";
      const isSmudge = tool === "smudge";
      const brushDia = isLiquify ? this._liquifySize : this._size;
      const rad = Math.max(isLiquify ? 4.0 : 1.5, brushDia * 0.5 * this._zoom);

      if (vx + rad < -8 || vy + rad < -8 || vx - rad > vw + 8 || vy - rad > vh + 8) return;

      ctx.save();
      const accent = isMirror
        ? "#38bdf8"
        : isLiquify
          ? "#a78bfa"
          : isSmudge
            ? "#22d3ee"
            : tool === "erase"
              ? "#fb7185"
              : tool === "restore"
                ? "#34d399"
                : "#ffffff";

      if (!isLiquify && !isSmudge && this._preset === "pixel") {
        const s = Math.max(1, Math.round(this._size));
        const px = Math.floor(partX - s * 0.5);
        const py = Math.floor(partY - s * 0.5);
        const rx = this._partToViewportCssX(px);
        const ry = this._partToViewportCssY(py);
        const rw = s * this._zoom;
        const rh = s * this._zoom;

        ctx.strokeStyle = "rgba(0, 0, 0, 0.72)";
        ctx.lineWidth = 2.4;
        if (isMirror) ctx.setLineDash([4, 3]);
        ctx.strokeRect(rx, ry, rw, rh);

        ctx.strokeStyle = accent;
        ctx.lineWidth = 1.25;
        ctx.strokeRect(rx, ry, rw, rh);
      } else {
        ctx.strokeStyle = "rgba(0, 0, 0, 0.72)";
        ctx.lineWidth = 2.4;
        if (isMirror) ctx.setLineDash([4, 3]);
        ctx.beginPath();
        ctx.arc(vx, vy, rad, 0, Math.PI * 2);
        ctx.stroke();

        ctx.strokeStyle = accent;
        ctx.lineWidth = 1.35;
        ctx.beginPath();
        ctx.arc(vx, vy, rad, 0, Math.PI * 2);
        ctx.stroke();

        if (isLiquify) {
          // Inner soft falloff ring + clean center cue (+ for Expand, - for Pinch, crosshair for Push)
          if (rad >= 14) {
            ctx.save();
            ctx.strokeStyle = isMirror ? "rgba(56, 189, 248, 0.45)" : "rgba(167, 139, 250, 0.50)";
            ctx.lineWidth = 1.0;
            ctx.setLineDash([3, 3]);
            ctx.beginPath();
            ctx.arc(vx, vy, rad * 0.48, 0, Math.PI * 2);
            ctx.stroke();
            ctx.restore();
          }
          ctx.setLineDash([]);
          ctx.strokeStyle = accent;
          ctx.lineWidth = 1.4;
          const arm = Math.min(5, Math.max(3, rad * 0.16));
          ctx.beginPath();
          if (this._liquifyMode === "expand") {
            ctx.moveTo(vx - arm, vy); ctx.lineTo(vx + arm, vy);
            ctx.moveTo(vx, vy - arm); ctx.lineTo(vx, vy + arm);
          } else if (this._liquifyMode === "pinch") {
            ctx.moveTo(vx - arm, vy); ctx.lineTo(vx + arm, vy);
          } else {
            ctx.arc(vx, vy, 2.0, 0, Math.PI * 2);
          }
          ctx.stroke();
        } else if (isSmudge) {
          if (rad >= 12) {
            ctx.save();
            ctx.strokeStyle = isMirror ? "rgba(56, 189, 248, 0.45)" : "rgba(34, 211, 238, 0.55)";
            ctx.lineWidth = 1.0;
            ctx.setLineDash([2, 2]);
            ctx.beginPath();
            ctx.arc(vx, vy, rad * 0.52, 0, Math.PI * 2);
            ctx.stroke();
            ctx.restore();
          }
          ctx.setLineDash([]);
          ctx.fillStyle = accent;
          ctx.beginPath();
          ctx.arc(vx, vy, 1.8, 0, Math.PI * 2);
          ctx.fill();
        } else if (rad >= 10) {
          // Tiny center crosshair dot when brush is large
          ctx.setLineDash([]);
          ctx.fillStyle = accent;
          ctx.beginPath();
          ctx.arc(vx, vy, 1.3, 0, Math.PI * 2);
          ctx.fill();
        }
      }

      // Live wheel-resize size HUD pill next to primary brush ring
      if (!isMirror && this._wheelSizeFlashUntil > performance.now() && this._wheelSizeFlashText) {
        const label = this._wheelSizeFlashText;
        ctx.setLineDash([]);
        ctx.font = "600 10.5px 'JetBrains Mono', ui-monospace, monospace";
        const tw = Math.ceil(ctx.measureText(label).width) + 12;
        const bx = clamp(vx + rad + 8, 6, Math.max(6, vw - tw - 6));
        const by = clamp(vy - 10, 6, Math.max(6, vh - 24));
        ctx.fillStyle = "rgba(15, 19, 30, 0.88)";
        ctx.fillRect(bx, by, tw, 19);
        ctx.strokeStyle = accent;
        ctx.lineWidth = 1.2;
        ctx.strokeRect(bx + 0.5, by + 0.5, tw - 1, 18);
        ctx.fillStyle = "#f8fafc";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(label, bx + tw * 0.5, by + 10);
      }
      ctx.restore();
    }

    _drawCursorOverlay(ctx, activeRec, effectiveTool) {
      const px = this._cursor.partX;
      const py = this._cursor.partY;

      if (effectiveTool === "eyedropper") {
        const vx = this._cursor.vx;
        const vy = this._cursor.vy;
        const sample = this.sampleColorAt(px, py, this._onionSkin);
        ctx.save();
        ctx.strokeStyle = "rgba(0,0,0,0.8)";
        ctx.lineWidth = 2.5;
        ctx.beginPath();
        ctx.moveTo(vx - 8, vy); ctx.lineTo(vx + 8, vy);
        ctx.moveTo(vx, vy - 8); ctx.lineTo(vx, vy + 8);
        ctx.stroke();
        ctx.strokeStyle = "#ffffff";
        ctx.lineWidth = 1.2;
        ctx.beginPath();
        ctx.moveTo(vx - 8, vy); ctx.lineTo(vx + 8, vy);
        ctx.moveTo(vx, vy - 8); ctx.lineTo(vx, vy + 8);
        ctx.stroke();

        // Live color preview ring next to eyedropper crosshair
        if (sample) {
          ctx.fillStyle = sample.hex;
          ctx.beginPath();
          ctx.arc(vx + 16, vy - 16, 8, 0, Math.PI * 2);
          ctx.fill();
          ctx.strokeStyle = "#ffffff";
          ctx.lineWidth = 2;
          ctx.stroke();
        }
        ctx.restore();
        return;
      }

      // Primary brush ring (tracks stabilized nib + draws subtle lazy-string tether when dragging!)
      const activeStab = this._stroke && this._stroke.stabilize > 0.02;
      const ringX = activeStab ? this._stroke.nibX : px;
      const ringY = activeStab ? this._stroke.nibY : py;
      if (activeStab) {
        const nvx = this._partToViewportCssX(ringX);
        const nvy = this._partToViewportCssY(ringY);
        const rvx = this._partToViewportCssX(px);
        const rvy = this._partToViewportCssY(py);
        if (Math.hypot(rvx - nvx, rvy - nvy) > 2.5) {
          ctx.save();
          ctx.strokeStyle = "rgba(56, 189, 248, 0.85)";
          ctx.lineWidth = 1.4;
          ctx.setLineDash([4, 3]);
          ctx.beginPath();
          ctx.moveTo(nvx, nvy);
          ctx.lineTo(rvx, rvy);
          ctx.stroke();
          ctx.setLineDash([]);
          ctx.fillStyle = "#38bdf8";
          ctx.beginPath();
          ctx.arc(rvx, rvy, 2.4, 0, Math.PI * 2);
          ctx.fill();
          ctx.restore();
        }
      }
      this._drawSingleBrushRing(ctx, ringX, ringY, false, effectiveTool);

      // Mirrored brush ring
      if (this._symmetry === "part_x") {
        const mx = activeRec.width - ringX;
        this._drawSingleBrushRing(ctx, mx, ringY, true, effectiveTool);
      } else if (this._symmetry === "canvas_x") {
        const axisLocalX = this._getHeadCenterX() - activeRec.part.bbox[0];
        const mx = 2 * axisLocalX - ringX;
        this._drawSingleBrushRing(ctx, mx, ringY, true, effectiveTool);
      } else if (this._symmetry === "paired_lr") {
        const pairId = this.getPairedPartId(this._activePartId);
        if (pairId) {
          const pairRec = this._buffers.get(pairId);
          const mp = this.getMirroredPartPoint(this._activePartId, ringX, ringY);
          if (pairRec && mp) {
            const relX = (pairRec.part.bbox[0] + mp.x) - activeRec.part.bbox[0];
            const relY = (pairRec.part.bbox[1] + mp.y) - activeRec.part.bbox[1];
            this._drawSingleBrushRing(ctx, relX, relY, true, effectiveTool);
          }
        }
      }
    }

    // -------------------------------------------------------------------------
    // Pointer, Wheel & Keyboard Modifier Wiring
    // -------------------------------------------------------------------------

    _addListener(target, type, fn, opts) {
      if (!target) return;
      target.addEventListener(type, fn, opts);
      this._boundHandlers.push({ target, type, fn, opts });
    }

    _updateCanvasCursor() {
      if (!this._canvas) return;
      if (this._panning) {
        this._canvas.style.cursor = "grabbing";
      } else if (this._spaceHeld || this._tool === "pan") {
        this._canvas.style.cursor = "grab";
      } else if (this._tool === "transform") {
        const h = this._transform && (this._transform.drag ? this._transform.drag.handle : this._transform.hoverHandle);
        if (h === "rot") this._canvas.style.cursor = "grab";
        else if (h === "nw" || h === "se") this._canvas.style.cursor = "nwse-resize";
        else if (h === "ne" || h === "sw") this._canvas.style.cursor = "nesw-resize";
        else if (h === "n" || h === "s") this._canvas.style.cursor = "ns-resize";
        else if (h === "e" || h === "w") this._canvas.style.cursor = "ew-resize";
        else if (h === "move") this._canvas.style.cursor = "move";
        else this._canvas.style.cursor = "default";
      } else if (this._altHeld || this._tool === "eyedropper") {
        this._canvas.style.cursor = "crosshair";
      } else {
        // Hide OS arrow so our crisp live brush ring is the star
        this._canvas.style.cursor = "none";
      }
    }

    _bindViewportEvents() {
      const canvas = this._canvas;
      if (!canvas) return;
      canvas.style.touchAction = "none";

      this._addListener(canvas, "contextmenu", (e) => e.preventDefault());

      this._addListener(canvas, "pointerdown", (e) => {
        if (!this._ready || !this._activePartId) return;
        const rect = canvas.getBoundingClientRect();
        const vx = e.clientX - rect.left;
        const vy = e.clientY - rect.top;
        const pt = this._viewportCssToPart(vx, vy);

        this._cursor.inside = true;
        this._cursor.vx = vx;
        this._cursor.vy = vy;
        this._cursor.partX = pt.x;
        this._cursor.partY = pt.y;

        // Pan on Space+drag, Pan tool, middle mouse, or right mouse
        const wantPan = this._spaceHeld || this._tool === "pan" || e.button === 1 || e.button === 2;
        if (wantPan) {
          e.preventDefault();
          this._panning = {
            pointerId: e.pointerId,
            startClientX: e.clientX,
            startClientY: e.clientY,
            startPanX: this._panX,
            startPanY: this._panY,
          };
          try { canvas.setPointerCapture(e.pointerId); } catch (_) {}
          this._updateCanvasCursor();
          this._scheduleRender();
          return;
        }

        if (e.button !== 0) return;

        // Quick Alt+click eyedropper or explicit Eyedropper tool (auto-switches to Paint after picking!)
        if (e.altKey || this._altHeld || this._tool === "eyedropper") {
          e.preventDefault();
          const explicitEyedropper = (this._tool === "eyedropper") && !(e.altKey || this._altHeld);
          this._pickColorAt(pt.x, pt.y, explicitEyedropper);
          return;
        }

        // Interactive Transform tool pointerdown
        if (this._tool === "transform") {
          if (!this._transform) this._initTransformSession();
          const tf = this._transform;
          if (!tf) return;
          const handle = this._hitTestTransformHandle(vx, vy) || "move";
          e.preventDefault();
          try { canvas.setPointerCapture(e.pointerId); } catch (_) {}
          const cxNow = tf.bounds.cx + tf.tx;
          const cyNow = tf.bounds.cy + tf.ty;
          tf.drag = {
            pointerId: e.pointerId,
            handle,
            startPartX: pt.x,
            startPartY: pt.y,
            origTx: tf.tx,
            origTy: tf.ty,
            origSx: tf.sx,
            origSy: tf.sy,
            origRot: tf.rot,
            startAngle: Math.atan2(pt.y - cyNow, pt.x - cxNow),
          };
          this._updateCanvasCursor();
          this._scheduleRender();
          return;
        }

        e.preventDefault();
        try { canvas.setPointerCapture(e.pointerId); } catch (_) {}
        if (this._tool === "liquify") {
          this._beginLiquify(pt.x, pt.y);
          return;
        }
        if (this._tool === "smudge") {
          this._beginSmudge(pt.x, pt.y);
          return;
        }
        const pressure = e.pointerType === "pen" ? e.pressure : 1.0;
        this._beginStroke(pt.x, pt.y, pressure);
      });

      this._addListener(canvas, "pointermove", (e) => {
        if (!this._ready || !this._activePartId) return;
        const rect = canvas.getBoundingClientRect();
        const vx = e.clientX - rect.left;
        const vy = e.clientY - rect.top;
        const pt = this._viewportCssToPart(vx, vy);

        this._cursor.inside = true;
        this._cursor.vx = vx;
        this._cursor.vy = vy;
        this._cursor.partX = pt.x;
        this._cursor.partY = pt.y;

        if (this._panning && this._panning.pointerId === e.pointerId) {
          this._panX = this._panning.startPanX + (e.clientX - this._panning.startClientX);
          this._panY = this._panning.startPanY + (e.clientY - this._panning.startClientY);
          this._scheduleRender();
          return;
        }

        if (this._tool === "transform" && this._transform) {
          const tf = this._transform;
          if (tf.drag && tf.drag.pointerId === e.pointerId) {
            const d = tf.drag;
            if (d.handle === "move") {
              tf.tx = d.origTx + (pt.x - d.startPartX);
              tf.ty = d.origTy + (pt.y - d.startPartY);
            } else if (d.handle === "rot") {
              const cxNow = tf.bounds.cx + tf.tx;
              const cyNow = tf.bounds.cy + tf.ty;
              const ang = Math.atan2(pt.y - cyNow, pt.x - cxNow);
              let nextRot = d.origRot + (ang - d.startAngle);
              if (e.shiftKey) {
                const step = Math.PI / 12;
                nextRot = Math.round(nextRot / step) * step;
              }
              tf.rot = nextRot;
            } else {
              const cxNow = tf.bounds.cx + d.origTx;
              const cyNow = tf.bounds.cy + d.origTy;
              const c = Math.cos(-d.origRot);
              const s = Math.sin(-d.origRot);
              const l0x = (d.startPartX - cxNow) * c - (d.startPartY - cyNow) * s;
              const l0y = (d.startPartX - cxNow) * s + (d.startPartY - cyNow) * c;
              const l1x = (pt.x - cxNow) * c - (pt.y - cyNow) * s;
              const l1y = (pt.x - cxNow) * s + (pt.y - cyNow) * c;
              const hasX = d.handle.includes("e") || d.handle.includes("w");
              const hasY = d.handle.includes("n") || d.handle.includes("s");
              const keepUniform = (hasX && hasY) ? (e.shiftKey ? !tf.lockAspect : tf.lockAspect) : false;
              let rx = hasX ? (l1x / (Math.abs(l0x) < 4 ? (l0x >= 0 ? 4 : -4) : l0x)) : 1.0;
              let ry = hasY ? (l1y / (Math.abs(l0y) < 4 ? (l0y >= 0 ? 4 : -4) : l0y)) : 1.0;
              if (keepUniform) {
                const u = Math.abs(rx - 1) >= Math.abs(ry - 1) ? rx : ry;
                rx = u;
                ry = u;
              }
              const sgnX = d.origSx < 0 ? -1 : 1;
              const sgnY = d.origSy < 0 ? -1 : 1;
              if (hasX) tf.sx = sgnX * clamp(Math.abs(d.origSx * rx), 0.08, 4.0);
              if (hasY) tf.sy = sgnY * clamp(Math.abs(d.origSy * ry), 0.08, 4.0);
            }
            this._applyTransformPreview();
            this._emitStateChange();
          } else {
            const hov = this._hitTestTransformHandle(vx, vy);
            if (hov !== tf.hoverHandle) {
              tf.hoverHandle = hov;
              this._updateCanvasCursor();
              this._scheduleRender();
            }
          }
          return;
        }

        if (this._liquify) {
          this._continueLiquify(pt.x, pt.y);
        } else if (this._smudge) {
          this._continueSmudge(pt.x, pt.y);
        } else if (this._stroke) {
          // Use coalesced events when available for ultra-smooth fast curves
          const events = (typeof e.getCoalescedEvents === "function" && e.getCoalescedEvents()) || [e];
          for (const ce of events) {
            const cpt = this._viewportCssToPart(ce.clientX - rect.left, ce.clientY - rect.top);
            const pressure = ce.pointerType === "pen" ? ce.pressure : 1.0;
            this._continueStroke(cpt.x, cpt.y, pressure);
          }
        } else {
          this._scheduleRender();
        }

        if (this._onCursorMove) {
          const rec = this._buffers.get(this._activePartId);
          if (rec) {
            const inBounds = pt.x >= 0 && pt.y >= 0 && pt.x < rec.width && pt.y < rec.height;
            this._onCursorMove({
              partX: pt.x,
              partY: pt.y,
              canvasX: rec.part.bbox[0] + pt.x,
              canvasY: rec.part.bbox[1] + pt.y,
              inBounds,
            });
          }
        }
      });

      const finishPointer = (e) => {
        if (this._panning && this._panning.pointerId === e.pointerId) {
          this._panning = null;
          this._updateCanvasCursor();
          this._scheduleRender();
          return;
        }
        if (this._transform && this._transform.drag && this._transform.drag.pointerId === e.pointerId) {
          this._transform.drag = null;
          this._updateCanvasCursor();
          this._scheduleRender();
          this._emitStateChange();
          return;
        }
        if (this._liquify) {
          this._endLiquify();
        }
        if (this._smudge) {
          this._endSmudge();
        }
        if (this._stroke) {
          this._endStroke();
        }
      };

      this._addListener(canvas, "pointerup", finishPointer);
      this._addListener(canvas, "pointercancel", finishPointer);
      this._addListener(canvas, "lostpointercapture", () => {
        if (this._panning) {
          this._panning = null;
          this._updateCanvasCursor();
        }
        if (this._transform && this._transform.drag) {
          this._transform.drag = null;
          this._updateCanvasCursor();
        }
        if (this._liquify) {
          this._endLiquify();
        }
        if (this._smudge) {
          this._endSmudge();
        }
        if (this._stroke) {
          this._endStroke();
        }
      });

      this._addListener(canvas, "pointerenter", () => {
        this._cursor.inside = true;
        this._updateCanvasCursor();
        this._scheduleRender();
      });

      this._addListener(canvas, "pointerleave", () => {
        this._cursor.inside = false;
        this._scheduleRender();
      });

      // Mouse wheel resizes active brush smoothly; Ctrl+Wheel (or Cmd+Wheel / Pan / Transform) zooms to cursor!
      this._addListener(canvas, "wheel", (e) => {
        if (!this._ready || !this._activePartId) return;
        e.preventDefault();
        const rect = canvas.getBoundingClientRect();
        const vx = e.clientX - rect.left;
        const vy = e.clientY - rect.top;
        const pt = this._viewportCssToPart(vx, vy);
        this._cursor.inside = true;
        this._cursor.vx = vx;
        this._cursor.vy = vy;
        this._cursor.partX = pt.x;
        this._cursor.partY = pt.y;

        if (e.ctrlKey || e.metaKey || this._tool === "pan" || this._tool === "transform") {
          const factor = e.deltaY < 0 ? 1.16 : (1 / 1.16);
          this.zoomBy(factor, vx, vy);
          return;
        }

        const dir = e.deltaY < 0 ? 1 : -1;
        if (this._tool === "liquify") {
          const cur = this._liquifySize || 120;
          const step = Math.max(4, Math.round(cur * 0.12));
          const next = clamp(cur + dir * step, 12, this._maxLiquifySize);
          this.setLiquifySize(next);
          this._wheelSizeFlashText = `${Math.round(this._liquifySize)}px`;
        } else {
          const cur = this._size || 12;
          const step = cur < 10 ? 1 : (cur < 28 ? 2 : Math.max(3, Math.round(cur * 0.12)));
          const next = clamp(cur + dir * step, 1, this._maxBrushSize);
          this.setBrushSize(next);
          this._wheelSizeFlashText = `${Math.round(this._size)}px`;
        }
        this._wheelSizeFlashUntil = performance.now() + 750;
        if (this._wheelSizeFlashTimer) clearTimeout(this._wheelSizeFlashTimer);
        this._wheelSizeFlashTimer = setTimeout(() => {
          this._wheelSizeFlashTimer = null;
          if (!this._destroyed) this._scheduleRender();
        }, 780);
        this._scheduleRender();
      }, { passive: false });

      // Track Space (pan) & Alt (quick eyedropper) modifiers safely
      this._addListener(global, "keydown", (e) => {
        if (isEditableElement(e.target)) return;
        // Only hijack Space when canvas is actually visible
        if (e.code === "Space" && canvas.offsetParent !== null) {
          if (!this._spaceHeld) {
            this._spaceHeld = true;
            this._updateCanvasCursor();
            this._scheduleRender();
          }
          e.preventDefault();
        } else if (e.key === "Alt") {
          if (!this._altHeld) {
            this._altHeld = true;
            this._updateCanvasCursor();
            this._scheduleRender();
          }
        }
      });

      this._addListener(global, "keyup", (e) => {
        if (e.code === "Space" && this._spaceHeld) {
          this._spaceHeld = false;
          this._updateCanvasCursor();
          this._scheduleRender();
        } else if (e.key === "Alt" && this._altHeld) {
          this._altHeld = false;
          this._updateCanvasCursor();
          this._scheduleRender();
        }
      });

      this._addListener(global, "blur", () => {
        this._spaceHeld = false;
        this._altHeld = false;
        this._panning = null;
        if (this._liquify) this._endLiquify();
        if (this._smudge) this._endSmudge();
        if (this._stroke) this._endStroke();
        this._updateCanvasCursor();
      });

      // Auto-handle responsive resize & tab/page visibility toggles!
      if (typeof ResizeObserver !== "undefined") {
        this._resizeObserver = new ResizeObserver(() => {
          if (!this._destroyed) this.resize();
        });
        this._resizeObserver.observe(canvas);
      } else {
        this._addListener(global, "resize", () => this.resize());
      }

      this._updateCanvasCursor();
    }

    // -------------------------------------------------------------------------
    // State Snapshot & Notifications
    // -------------------------------------------------------------------------

    getState() {
      const activeRec = this._activePartId ? this._buffers.get(this._activePartId) : null;
      const pairedId = this._activePartId ? this.getPairedPartId(this._activePartId) : null;
      const pairedRec = pairedId ? this._buffers.get(pairedId) : null;
      return {
        ready: this._ready,
        activePartId: this._activePartId,
        activePartName: activeRec ? (activeRec.part.name || activeRec.part.id) : null,
        activePartWidth: activeRec ? activeRec.width : 0,
        activePartHeight: activeRec ? activeRec.height : 0,
        pairedPartId: pairedId,
        pairedPartName: pairedRec ? (pairedRec.part.name || pairedRec.part.id) : null,
        tool: this._tool,
        preset: this._preset,
        size: this._size,
        maxBrushSize: this._maxBrushSize,
        resolutionScale: this._resScale,
        hardness: this._hardness,
        opacity: this._opacity,
        stabilize: this._stabilize,
        streamline: this._streamline,
        alphaLock: this._alphaLock,
        compareOriginal: this._compareOriginal,
        transform: this.getTransformState(),
        liquifyMode: this._liquifyMode,
        liquifyStrength: this._liquifyStrength,
        liquifySize: this._liquifySize,
        maxLiquifySize: this._maxLiquifySize,
        smudgeStrength: this._smudgeStrength,
        halftonePitch: this._halftonePitch,
        color: this._color,
        symmetry: this._symmetry,
        autoPairEnabled: !this._userDisabledAutoPair,
        showSymmetryGuide: this._showSymmetryGuide,
        backdrop: this._backdrop,
        onionSkin: this._onionSkin,
        onionOpacity: this._onionOpacity,
        showPixelGrid: this._showPixelGrid,
        zoom: this._zoom,
        canUndo: this._undoStack.length > 0,
        canRedo: this._redoStack.length > 0,
        undoCount: this._undoStack.length,
        redoCount: this._redoStack.length,
        modifiedPartIds: this.getModifiedPartIds(),
        unsavedPartIds: this.getUnsavedPartIds(),
      };
    }

    _emitStateChange() {
      if (!this._onStateChange || this._destroyed) return;
      try {
        this._onStateChange(this.getState());
      } catch (err) {
        console.error("PartPainter onStateChange error:", err);
      }
    }

    _emitPartModified(partIds, thumbsMap) {
      if (!this._onPartModified || this._destroyed) return;
      try {
        this._onPartModified(partIds, thumbsMap || {});
      } catch (err) {
        console.error("PartPainter onPartModified error:", err);
      }
    }

    destroy() {
      this._destroyed = true;
      this._clearLiquifyTimer();
      if (this._wheelSizeFlashTimer) {
        clearTimeout(this._wheelSizeFlashTimer);
        this._wheelSizeFlashTimer = null;
      }
      if (this._glSyncRaf) cancelAnimationFrame(this._glSyncRaf);
      if (this._renderRaf) cancelAnimationFrame(this._renderRaf);
      if (this._resizeObserver) {
        try { this._resizeObserver.disconnect(); } catch (_) {}
        this._resizeObserver = null;
      }
      if (this._atlasImg && this._atlasLoadHandler) {
        this._atlasImg.removeEventListener("load", this._atlasLoadHandler);
        this._atlasLoadHandler = null;
      }
      for (const h of this._boundHandlers) {
        h.target.removeEventListener(h.type, h.fn, h.opts);
      }
      this._boundHandlers = [];
      this._buffers.clear();
      this._undoStack = [];
      this._redoStack = [];
      this._checkerPatternCache.clear();
      this._halftonePatternCache.clear();
    }
  }

  // ---------------------------------------------------------------------------
  // Public Namespace Export
  // ---------------------------------------------------------------------------

  const api = {
    TOOLS,
    LIQUIFY_MODES,
    PRESETS,
    PRESET_DEFAULTS,
    SYMMETRY_MODES,
    BACKDROPS,
    PAIRED_PARTS,
    PartPainter,
    create(options) {
      return new PartPainter(options);
    },
    getPairedPartId(partId, partsOrIds) {
      if (!partId) return null;
      if (!partsOrIds) return PAIRED_PARTS[partId] || null;
      const map = new Map();
      if (partsOrIds instanceof Map) {
        return resolvePairedPartId(partId, partsOrIds);
      }
      if (Array.isArray(partsOrIds)) {
        for (const item of partsOrIds) {
          const id = typeof item === "string" ? item : (item && item.id);
          if (id) map.set(id, true);
        }
      }
      return resolvePairedPartId(partId, map);
    },
  };

  global.Live2DPartPainter = api;
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
})(typeof window !== "undefined" ? window : globalThis);
