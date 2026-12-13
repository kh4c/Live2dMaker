/* ============================================================================
 * Live2dMaker — Pure Client-Side Multi-Format Export Engine
 * Exposes: window.Live2DStudioExporter
 *
 * Works 100% offline inside any browser (zero CDN/server required) and bakes
 * ALL live user edits (Paint, Erase, Liquify, Transform, Part Editor offsets/
 * pivots/Z-order, Physics, Color Grading, and active Expressions) directly into:
 *   1. Layered Photoshop / Procreate / Clip Studio .PSD (RGBA, PackBits RLE,
 *      negative layer count for transparent background in iPad Procreate!)
 *   2. Complete Live2D / VTube Studio Bundle .ZIP (texture_00.png + rig_config
 *      + model3.json + cdi3.json + expressions/*.exp3.json + optional layers/*.png)
 *   3. Posed Character Snapshot (.PNG transparent or backdrop, .WEBP, .JPG)
 *   4. Single Edited Part (.PNG / .WEBP) & Full Texture Atlas (.PNG / .WEBP)
 *   5. Rig & Tuning Configuration (.JSON)
 * ============================================================================ */

(function (global) {
  "use strict";

  const textEncoder = typeof TextEncoder !== "undefined" ? new TextEncoder() : null;

  function utf8Bytes(str) {
    const s = String(str || "");
    if (textEncoder) return textEncoder.encode(s);
    const out = [];
    for (let i = 0; i < s.length; i++) {
      let c = s.charCodeAt(i);
      if (c < 0x80) out.push(c);
      else if (c < 0x800) out.push(0xc0 | (c >> 6), 0x80 | (c & 0x3f));
      else out.push(0xe0 | (c >> 12), 0x80 | ((c >> 6) & 0x3f), 0x80 | (c & 0x3f));
    }
    return new Uint8Array(out);
  }

  function asciiBytes(str) {
    const s = String(str || "");
    const out = new Uint8Array(s.length);
    for (let i = 0; i < s.length; i++) out[i] = s.charCodeAt(i) & 0x7f;
    return out;
  }

  function sanitizeFilename(name, fallback = "Live2DModel") {
    const cleaned = String(name || fallback).trim().replace(/[\\/:*?"<>|]+/g, "_").replace(/\s+/g, "_");
    return cleaned || fallback;
  }

  // Keep recent Blob URLs alive (up to 8) so large 30-120MB downloads NEVER abort mid-transfer
  // and so the UI can show a clickable fallback download link if the browser blocked auto-download!
  const _activeBlobUrls = [];

  function registerBlobUrl(blob) {
    const url = URL.createObjectURL(blob);
    _activeBlobUrls.push(url);
    while (_activeBlobUrls.length > 8) {
      const old = _activeBlobUrls.shift();
      try { URL.revokeObjectURL(old); } catch (_) {}
    }
    return url;
  }

  function triggerBlobDownload(blob, filename) {
    const url = registerBlobUrl(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.rel = "noopener";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    return url;
  }

  async function saveBlobWithPicker(blob, filename) {
    if (typeof window !== "undefined" && typeof window.showSaveFilePicker === "function") {
      try {
        const extMatch = /\.([a-z0-9]+)$/i.exec(filename || "");
        const ext = extMatch ? `.${extMatch[1].toLowerCase()}` : "";
        const pickerOpts = { suggestedName: filename };
        if (ext && blob && blob.type) {
          pickerOpts.types = [{ description: `${ext.toUpperCase().slice(1)} File`, accept: { [blob.type]: [ext] } }];
        }
        const handle = await window.showSaveFilePicker(pickerOpts);
        const writable = await handle.createWritable();
        await writable.write(blob);
        await writable.close();
        return { savedViaPicker: true, filename: handle.name || filename };
      } catch (err) {
        if (err && err.name === "AbortError") {
          return { savedViaPicker: false, cancelled: true };
        }
        // On file:// or sandboxed frames, SecurityError is expected -> fall back cleanly to blob download
      }
    }
    const url = triggerBlobDownload(blob, filename);
    return { savedViaPicker: false, downloadUrl: url, filename };
  }

  function canvasToBlob(canvas, mime, quality) {
    return new Promise((resolve, reject) => {
      if (!canvas) return reject(new Error("Canvas unavailable"));
      canvas.toBlob((blob) => {
        if (blob) resolve(blob);
        else reject(new Error(`Failed to encode ${mime}`));
      }, mime, quality);
    });
  }

  async function canvasToUint8(canvas, mime = "image/png", quality) {
    const blob = await canvasToBlob(canvas, mime, quality);
    const buf = await blob.arrayBuffer();
    return new Uint8Array(buf);
  }

  function concatUint8(chunks) {
    let total = 0;
    for (const c of chunks) total += c.byteLength;
    const out = new Uint8Array(total);
    let offset = 0;
    for (const c of chunks) {
      out.set(c, offset);
      offset += c.byteLength;
    }
    return out;
  }

  function base64ToUint8(b64) {
    const clean = String(b64 || "").replace(/\s+/g, "");
    const bin = atob(clean);
    const out = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
    return out;
  }

  function hasActiveColorGrade(visuals) {
    if (!visuals || typeof visuals !== "object") return false;
    const b = Number(visuals.brightness ?? 0);
    const c = Number(visuals.contrast ?? 1);
    const s = Number(visuals.saturation ?? 1);
    return Math.abs(b) > 1e-3 || Math.abs(c - 1) > 1e-3 || Math.abs(s - 1) > 1e-3;
  }

  function applyColorGradeToRgbaInPlace(rgba, visuals) {
    if (!hasActiveColorGrade(visuals)) return rgba;
    const br = Number(visuals.brightness ?? 0);
    const co = Number(visuals.contrast ?? 1);
    const sa = Number(visuals.saturation ?? 1);
    for (let i = 0; i < rgba.length; i += 4) {
      if (rgba[i + 3] === 0) continue;
      let r = (rgba[i] / 255.0 + br - 0.5) * co + 0.5;
      let g = (rgba[i + 1] / 255.0 + br - 0.5) * co + 0.5;
      let b = (rgba[i + 2] / 255.0 + br - 0.5) * co + 0.5;
      const lum = 0.2126 * r + 0.7152 * g + 0.0722 * b;
      r = lum + (r - lum) * sa;
      g = lum + (g - lum) * sa;
      b = lum + (b - lum) * sa;
      rgba[i] = r <= 0 ? 0 : (r >= 1 ? 255 : Math.round(r * 255));
      rgba[i + 1] = g <= 0 ? 0 : (g >= 1 ? 255 : Math.round(g * 255));
      rgba[i + 2] = b <= 0 ? 0 : (b >= 1 ? 255 : Math.round(b * 255));
    }
    return rgba;
  }

  function applyColorGradeToCanvas(srcCanvas, visuals) {
    if (!srcCanvas || !hasActiveColorGrade(visuals)) return srcCanvas;
    const out = document.createElement("canvas");
    out.width = srcCanvas.width;
    out.height = srcCanvas.height;
    const ctx = out.getContext("2d", { willReadFrequently: true });
    ctx.drawImage(srcCanvas, 0, 0);
    const img = ctx.getImageData(0, 0, out.width, out.height);
    applyColorGradeToRgbaInPlace(img.data, visuals);
    ctx.putImageData(img, 0, 0);
    return out;
  }

  // ---------------------------------------------------------------------------
  // 1. IEEE CRC32 + Pure-JS PKZIP (STORE, UTF-8 Filenames) Builder
  // ---------------------------------------------------------------------------

  const CRC32_TABLE = (() => {
    const tbl = new Uint32Array(256);
    for (let i = 0; i < 256; i++) {
      let c = i;
      for (let k = 0; k < 8; k++) {
        c = (c & 1) ? (0xedb88320 ^ (c >>> 1)) : (c >>> 1);
      }
      tbl[i] = c >>> 0;
    }
    return tbl;
  })();

  function crc32(bytes) {
    let c = 0xffffffff;
    for (let i = 0; i < bytes.length; i++) {
      c = CRC32_TABLE[(c ^ bytes[i]) & 0xff] ^ (c >>> 8);
    }
    return (c ^ 0xffffffff) >>> 0;
  }

  function buildZipBytes(entries) {
    // entries: [{ name: "path/in/zip.ext", data: Uint8Array }]
    const localParts = [];
    const centralParts = [];
    let offset = 0;

    const now = new Date();
    const dosTime =
      ((now.getHours() & 0x1f) << 11) |
      ((now.getMinutes() & 0x3f) << 5) |
      ((now.getSeconds() >> 1) & 0x1f);
    const dosDate =
      ((Math.max(1980, now.getFullYear()) - 1980) << 9) |
      (((now.getMonth() + 1) & 0x0f) << 5) |
      (now.getDate() & 0x1f);

    for (const entry of entries) {
      const nameBytes = utf8Bytes(entry.name);
      const data = entry.data instanceof Uint8Array ? entry.data : utf8Bytes(String(entry.data || ""));
      const crc = crc32(data);
      const size = data.byteLength;

      // Local File Header (30 bytes + name)
      const lfh = new ArrayBuffer(30);
      const lv = new DataView(lfh);
      lv.setUint32(0, 0x04034b50, true);  // signature
      lv.setUint16(4, 20, true);          // version needed (2.0)
      lv.setUint16(6, 0x0800, true);      // UTF-8 filename flag
      lv.setUint16(8, 0, true);           // STORE (no compression)
      lv.setUint16(10, dosTime, true);
      lv.setUint16(12, dosDate, true);
      lv.setUint32(14, crc, true);
      lv.setUint32(18, size, true);
      lv.setUint32(22, size, true);
      lv.setUint16(26, nameBytes.byteLength, true);
      lv.setUint16(28, 0, true);

      localParts.push(new Uint8Array(lfh), nameBytes, data);

      // Central Directory Header (46 bytes + name)
      const cdh = new ArrayBuffer(46);
      const cv = new DataView(cdh);
      cv.setUint32(0, 0x02014b50, true);
      cv.setUint16(4, 20, true);
      cv.setUint16(6, 20, true);
      cv.setUint16(8, 0x0800, true);
      cv.setUint16(10, 0, true);
      cv.setUint16(12, dosTime, true);
      cv.setUint16(14, dosDate, true);
      cv.setUint32(16, crc, true);
      cv.setUint32(20, size, true);
      cv.setUint32(24, size, true);
      cv.setUint16(28, nameBytes.byteLength, true);
      cv.setUint16(30, 0, true);
      cv.setUint16(32, 0, true);
      cv.setUint16(34, 0, true);
      cv.setUint16(36, 0, true);
      cv.setUint32(38, 0, true);
      cv.setUint32(42, offset, true);

      centralParts.push(new Uint8Array(cdh), nameBytes);
      offset += 30 + nameBytes.byteLength + size;
    }

    const centralBytes = concatUint8(centralParts);
    const eocd = new ArrayBuffer(22);
    const ev = new DataView(eocd);
    ev.setUint32(0, 0x06054b50, true);
    ev.setUint16(4, 0, true);
    ev.setUint16(6, 0, true);
    ev.setUint16(8, entries.length, true);
    ev.setUint16(10, entries.length, true);
    ev.setUint32(12, centralBytes.byteLength, true);
    ev.setUint32(16, offset, true);
    ev.setUint16(20, 0, true);

    return concatUint8([...localParts, centralBytes, new Uint8Array(eocd)]);
  }

  // ---------------------------------------------------------------------------
  // 2. Photoshop .PSD (v1, 8-bit RGBA, PackBits RLE) Pure-JS Binary Encoder
  //    Compatible with Photoshop, iPad Procreate (transparent canvas!), CSP & Cubism
  // ---------------------------------------------------------------------------

  function packBitsEncodeRow(src, rowOffset, width, stride, channelOffset, scratch) {
    // Fast Apple/Adobe PackBits RLE for a single 8-bit channel scanline
    let outLen = 0;
    let i = 0;
    while (i < width) {
      const val = src[rowOffset + i * stride + channelOffset];
      let run = 1;
      while (i + run < width && run < 128 && src[rowOffset + (i + run) * stride + channelOffset] === val) {
        run++;
      }
      if (run >= 3) {
        scratch[outLen++] = (257 - run) & 0xff;
        scratch[outLen++] = val;
        i += run;
      } else {
        const litStart = i;
        let lit = 0;
        while (i < width && lit < 128) {
          const cur = src[rowOffset + i * stride + channelOffset];
          let nextRun = 1;
          while (i + nextRun < width && nextRun < 3 && src[rowOffset + (i + nextRun) * stride + channelOffset] === cur) {
            nextRun++;
          }
          if (nextRun >= 3 && lit > 0) break;
          i++;
          lit++;
          if (nextRun >= 3) break;
        }
        scratch[outLen++] = (lit - 1) & 0xff;
        for (let k = 0; k < lit; k++) {
          scratch[outLen++] = src[rowOffset + (litStart + k) * stride + channelOffset];
        }
      }
    }
    return scratch.slice(0, outLen);
  }

  function encodeChannelPackBits(rgbaData, width, height, channelOffset) {
    const scratch = new Uint8Array(width * 2 + 16);
    const rowLens = new Uint16Array(height);
    const rows = new Array(height);
    let bodyBytes = 0;
    const rowStride = width * 4;
    for (let y = 0; y < height; y++) {
      const enc = packBitsEncodeRow(rgbaData, y * rowStride, width, 4, channelOffset, scratch);
      rows[y] = enc;
      rowLens[y] = enc.byteLength;
      bodyBytes += enc.byteLength;
    }
    return { rowLens, rows, bodyBytes };
  }

  function buildPascalName4(name) {
    const raw = asciiBytes(String(name || "Layer").replace(/[^\x20-\x7e]/g, "_").slice(0, 255));
    const total = Math.ceil((1 + raw.length) / 4) * 4;
    const out = new Uint8Array(total);
    out[0] = raw.length;
    out.set(raw, 1);
    return out;
  }

  function buildLuniBlock(name) {
    // Additional Layer Info: '8BIM' + 'luni' + length + uint32 charCount + UTF-16BE chars (padded to 4 bytes)
    const s = String(name || "Layer");
    const n = s.length;
    const dataLenRaw = 4 + n * 2;
    const dataLenPad = Math.ceil(dataLenRaw / 4) * 4;
    const buf = new ArrayBuffer(12 + dataLenPad);
    const view = new DataView(buf);
    const bytes = new Uint8Array(buf);
    bytes.set(asciiBytes("8BIMluni"), 0);
    view.setUint32(8, dataLenPad, false);
    view.setUint32(12, n, false);
    for (let i = 0; i < n; i++) {
      view.setUint16(16 + i * 2, s.charCodeAt(i), false);
    }
    return bytes;
  }

  function buildPsdImageResources(dpi = 72, appName = "Live2dMaker") {
    function makeResBlock(resId, data) {
      const pad = (data.byteLength & 1) ? 1 : 0;
      const out = new Uint8Array(12 + data.byteLength + pad);
      const dv = new DataView(out.buffer);
      out.set(asciiBytes("8BIM"), 0);
      dv.setUint16(4, resId, false);
      dv.setUint16(6, 0, false); // empty 2-byte aligned Pascal name
      dv.setUint32(8, data.byteLength, false);
      out.set(data, 12);
      return out;
    }
    // 0x03ED: ResolutionInfo (72 DPI)
    const resData = new Uint8Array(16);
    const rv = new DataView(resData.buffer);
    const fixed = (dpi << 16) >>> 0;
    rv.setUint32(0, fixed, false);
    rv.setUint16(4, 1, false);
    rv.setUint16(6, 1, false);
    rv.setUint32(8, fixed, false);
    rv.setUint16(12, 1, false);
    rv.setUint16(14, 1, false);

    // 0x0421: VersionInfo (required non-empty 8BIM resource for Live2D Cubism 5.x PSD parser)
    const uStr = new Uint8Array(4 + appName.length * 2);
    const uv = new DataView(uStr.buffer);
    uv.setUint32(0, appName.length, false);
    for (let i = 0; i < appName.length; i++) uv.setUint16(4 + i * 2, appName.charCodeAt(i), false);
    const verData = new Uint8Array(4 + 1 + uStr.byteLength * 2 + 4);
    const vv = new DataView(verData.buffer);
    vv.setUint32(0, 1, false);
    vv.setUint8(4, 1);
    verData.set(uStr, 5);
    verData.set(uStr, 5 + uStr.byteLength);
    vv.setUint32(5 + uStr.byteLength * 2, 1, false);

    const body = concatUint8([makeResBlock(0x03ED, resData), makeResBlock(0x0421, verData)]);
    const lenBuf = new Uint8Array(4);
    new DataView(lenBuf.buffer).setUint32(0, body.byteLength, false);
    return concatUint8([lenBuf, body]);
  }

  function buildLyidBlock(layerId) {
    const out = new Uint8Array(16);
    const dv = new DataView(out.buffer);
    out.set(asciiBytes("8BIMlyid"), 0);
    dv.setUint32(8, 4, false);
    dv.setUint32(12, layerId >>> 0, false);
    return out;
  }

  function buildLayeredPsdBytes(partPainter, rig, opts = {}) {
    if (!partPainter || !partPainter.isReady() || !rig) {
      throw new Error("Painter or rig not ready for PSD export");
    }
    const visuals = opts.bakeColorGrade ? (rig.tuning && rig.tuning.visuals) : null;
    const doGrade = hasActiveColorGrade(visuals);
    const canvasW = Math.max(1, Math.round((rig.canvas_size && rig.canvas_size[0]) || 3072));
    const canvasH = Math.max(1, Math.round((rig.canvas_size && rig.canvas_size[1]) || 4096));

    // Bottom-to-top Z-order matching Photoshop & Cubism stacking
    const sortedParts = rig.parts.slice().sort((a, b) => (a.z || 0) - (b.z || 0));

    // Also render clean merged RGBA composite for the PSD Image Data section (Procreate preview!)
    const mergedCanvas = document.createElement("canvas");
    mergedCanvas.width = canvasW;
    mergedCanvas.height = canvasH;
    const mctx = mergedCanvas.getContext("2d");
    mctx.clearRect(0, 0, canvasW, canvasH);

    const layerRecords = [];
    const layerChannelBlocks = [];

    for (const part of sortedParts) {
      const rec = partPainter._buffers && partPainter._buffers.get(part.id);
      if (!rec || !rec.editCanvas) continue;
      const srcCanvas = doGrade ? applyColorGradeToCanvas(rec.editCanvas, visuals) : rec.editCanvas;
      const srcCtx = doGrade ? srcCanvas.getContext("2d") : rec.editCtx;

      const offX = (part.offset && Number.isFinite(part.offset[0])) ? Math.round(part.offset[0]) : 0;
      const offY = (part.offset && Number.isFinite(part.offset[1])) ? Math.round(part.offset[1]) : 0;
      const rawLeft = Math.round(part.bbox[0]) + offX;
      const rawTop = Math.round(part.bbox[1]) + offY;
      const left = Math.max(0, Math.min(canvasW, rawLeft));
      const top = Math.max(0, Math.min(canvasH, rawTop));
      const right = Math.max(left, Math.min(canvasW, rawLeft + rec.width));
      const bottom = Math.max(top, Math.min(canvasH, rawTop + rec.height));
      const lw = right - left;
      const lh = bottom - top;

      // Composite visible layers onto merged preview canvas
      if (part.visible !== false && lw > 0 && lh > 0) {
        mctx.save();
        mctx.globalAlpha = Math.max(0, Math.min(1, part.opacity ?? 1.0));
        mctx.drawImage(srcCanvas, left - rawLeft, top - rawTop, lw, lh, left, top, lw, lh);
        mctx.restore();
      }

      // Extract cropped layer RGBA pixels
      let rgbaData = new Uint8ClampedArray(0);
      if (lw > 0 && lh > 0) {
        rgbaData = srcCtx.getImageData(left - rawLeft, top - rawTop, lw, lh).data;
      }

      // Encode 4 channels in Adobe order: Alpha (-1), Red (0), Green (1), Blue (2)
      const chSpec = [
        { id: -1, offset: 3 },
        { id: 0, offset: 0 },
        { id: 1, offset: 1 },
        { id: 2, offset: 2 },
      ];
      const chEncoded = [];
      for (const ch of chSpec) {
        if (lw > 0 && lh > 0) {
          const enc = encodeChannelPackBits(rgbaData, lw, lh, ch.offset);
          const dataLen = 2 + lh * 2 + enc.bodyBytes;
          chEncoded.push({ id: ch.id, enc, dataLen });
        } else {
          chEncoded.push({ id: ch.id, enc: null, dataLen: 2 });
        }
      }

      const layerName = part.id || part.name || "Layer";
      const pascal = buildPascalName4(layerName);
      const luni = buildLuniBlock(part.name || layerName);
      const lyid = buildLyidBlock(layerRecords.length + 1);
      const extraLen = 4 + 4 + pascal.byteLength + luni.byteLength + lyid.byteLength;

      const recSize = 16 + 2 + chEncoded.length * 6 + 4 + 4 + 4 + 4 + extraLen;
      const rbuf = new ArrayBuffer(recSize);
      const rv = new DataView(rbuf);
      const rb = new Uint8Array(rbuf);
      let p = 0;
      rv.setInt32(p, top, false); p += 4;
      rv.setInt32(p, left, false); p += 4;
      rv.setInt32(p, bottom, false); p += 4;
      rv.setInt32(p, right, false); p += 4;
      rv.setUint16(p, chEncoded.length, false); p += 2;
      for (const ch of chEncoded) {
        rv.setInt16(p, ch.id, false); p += 2;
        rv.setUint32(p, ch.dataLen, false); p += 4;
      }
      rb.set(asciiBytes("8BIMnorm"), p); p += 8;
      rv.setUint8(p++, Math.round(Math.max(0, Math.min(1, part.opacity ?? 1.0)) * 255));
      rv.setUint8(p++, 0); // clipping
      rv.setUint8(p++, part.visible === false ? 0x02 : 0x00); // bit 1 = hidden
      rv.setUint8(p++, 0); // filler
      rv.setUint32(p, extraLen, false); p += 4;
      rv.setUint32(p, 0, false); p += 4; // layer mask length
      rv.setUint32(p, 0, false); p += 4; // blending ranges length
      rb.set(pascal, p); p += pascal.byteLength;
      rb.set(luni, p); p += luni.byteLength;
      rb.set(lyid, p); p += lyid.byteLength;
      layerRecords.push(rb);

      // Build channel image data blocks
      for (const ch of chEncoded) {
        if (!ch.enc) {
          const empty = new Uint8Array(2); // compression = 0 (raw empty)
          layerChannelBlocks.push(empty);
        } else {
          const chBuf = new ArrayBuffer(ch.dataLen);
          const cv = new DataView(chBuf);
          const cb = new Uint8Array(chBuf);
          cv.setUint16(0, 1, false); // PackBits RLE
          let cp = 2;
          for (let y = 0; y < lh; y++) {
            cv.setUint16(cp, ch.enc.rowLens[y], false);
            cp += 2;
          }
          for (let y = 0; y < lh; y++) {
            cb.set(ch.enc.rows[y], cp);
            cp += ch.enc.rows[y].byteLength;
          }
          layerChannelBlocks.push(cb);
        }
      }
    }

    // Assemble Layer Info Block (even padded)
    const layerCountBuf = new ArrayBuffer(2);
    // Negative layer count tells Photoshop & Procreate the 4th merged channel is real transparency!
    new DataView(layerCountBuf).setInt16(0, -layerRecords.length, false);

    const layerInfoBodyRaw = concatUint8([new Uint8Array(layerCountBuf), ...layerRecords, ...layerChannelBlocks]);
    const layerInfoPad = (layerInfoBodyRaw.byteLength & 1) ? new Uint8Array([0]) : new Uint8Array(0);
    const layerInfoLen = layerInfoBodyRaw.byteLength + layerInfoPad.byteLength;

    const layerInfoLenBuf = new ArrayBuffer(4);
    new DataView(layerInfoLenBuf).setUint32(0, layerInfoLen, false);
    const globalMaskBuf = new Uint8Array(4); // 0 length

    const layerMaskSectionBody = concatUint8([
      new Uint8Array(layerInfoLenBuf),
      layerInfoBodyRaw,
      layerInfoPad,
      globalMaskBuf,
    ]);
    const layerMaskLenBuf = new ArrayBuffer(4);
    new DataView(layerMaskLenBuf).setUint32(0, layerMaskSectionBody.byteLength, false);

    // Merged Composite Image Data Section (4 channels: R, G, B, Alpha, PackBits RLE)
    const mergedData = mctx.getImageData(0, 0, canvasW, canvasH).data;
    const mergedChannels = [0, 1, 2, 3].map((off) => encodeChannelPackBits(mergedData, canvasW, canvasH, off));
    const mergedHdrLen = 2 + 4 * canvasH * 2;
    let mergedBodyLen = 0;
    for (const mc of mergedChannels) mergedBodyLen += mc.bodyBytes;
    const mergedBuf = new ArrayBuffer(mergedHdrLen + mergedBodyLen);
    const mv = new DataView(mergedBuf);
    const mb = new Uint8Array(mergedBuf);
    mv.setUint16(0, 1, false); // PackBits RLE
    let mp = 2;
    for (const mc of mergedChannels) {
      for (let y = 0; y < canvasH; y++) {
        mv.setUint16(mp, mc.rowLens[y], false);
        mp += 2;
      }
    }
    for (const mc of mergedChannels) {
      for (let y = 0; y < canvasH; y++) {
        mb.set(mc.rows[y], mp);
        mp += mc.rows[y].byteLength;
      }
    }

    // 26-byte PSD Header + 0-byte Color Mode + Standard 8BIM Image Resources (Cubism 5.x + Procreate + PS compatible)
    const headerBuf = new ArrayBuffer(26 + 4);
    const hv = new DataView(headerBuf);
    const hb = new Uint8Array(headerBuf);
    hb.set(asciiBytes("8BPS"), 0);
    hv.setUint16(4, 1, false);        // PSD version 1
    hv.setUint16(12, 4, false);       // 4 channels (RGBA)
    hv.setUint32(14, canvasH, false); // height
    hv.setUint32(18, canvasW, false); // width
    hv.setUint16(22, 8, false);       // 8-bit depth
    hv.setUint16(24, 3, false);       // RGB color mode
    hv.setUint32(26, 0, false);       // Color Mode Data length = 0
    const imgResources = buildPsdImageResources(72, "Live2dMaker");

    return concatUint8([hb, imgResources, new Uint8Array(layerMaskLenBuf), layerMaskSectionBody, mb]);
  }

  // ---------------------------------------------------------------------------
  // 3. Cubism / Live2D Bundle Metadata Builders (for Client-Side .ZIP Export)
  // ---------------------------------------------------------------------------

  function buildCubismFiles(rig, baseName, atlasDim = 8192) {
    const bundle = (rig && rig.cubism_bundle && typeof rig.cubism_bundle === "object") ? rig.cubism_bundle : {};
    const texDir = bundle.tex_dir || `${baseName}.${atlasDim}`;
    const texRelPath = `${texDir}/texture_00.png`;
    const exprs = Array.isArray(rig.expressions) ? rig.expressions : [];
    const exprFiles = [];
    const exprRefs = [];
    for (const ex of exprs) {
      const fn = ex.file || `${sanitizeFilename(ex.id)}.exp3.json`;
      const params = Array.isArray(ex.exp3_params)
        ? ex.exp3_params
        : [{ Id: ex.param_id || ex.id, Value: 1.0, Blend: "Add" }];
      const payload = {
        Type: "Live2D Expression",
        FadeInTime: 0.25,
        FadeOutTime: 0.25,
        Parameters: params,
      };
      exprFiles.push({
        name: `expressions/${fn}`,
        data: utf8Bytes(JSON.stringify(payload, null, 2)),
      });
      exprRefs.push({ Name: ex.label || ex.id, File: `expressions/${fn}` });
    }

    const extraFiles = [];
    const hasPhysics = !!(bundle.physics3 && typeof bundle.physics3 === "object");
    const hasIdle = !!(bundle.idle_motion3 && typeof bundle.idle_motion3 === "object");
    const hasVtube = !!(bundle.vtube && typeof bundle.vtube === "object");
    const hasMoc3 = !!(typeof bundle.moc3_b64 === "string" && bundle.moc3_b64.length > 32);

    const windVal = Number(rig && rig.tuning && rig.tuning.hair_physics && rig.tuning.hair_physics.wind_strength);
    if (hasPhysics) {
      const physCopy = JSON.parse(JSON.stringify(bundle.physics3));
      if (Number.isFinite(windVal) && physCopy.Meta && physCopy.Meta.EffectiveForces && physCopy.Meta.EffectiveForces.Wind) {
        physCopy.Meta.EffectiveForces.Wind.X = Math.round(windVal * 100) / 100;
      }
      extraFiles.push({
        name: `${baseName}.physics3.json`,
        data: utf8Bytes(JSON.stringify(physCopy, null, 2)),
      });
    }
    if (hasIdle) {
      extraFiles.push({
        name: `${baseName}_idle.motion3.json`,
        data: utf8Bytes(JSON.stringify(bundle.idle_motion3, null, 2)),
      });
    }
    if (hasVtube) {
      const vtsCopy = JSON.parse(JSON.stringify(bundle.vtube));
      if (Number.isFinite(windVal) && vtsCopy.PhysicsSettings) {
        vtsCopy.PhysicsSettings.WindStrength = Math.round(windVal * 100);
      }
      extraFiles.push({
        name: `${baseName}.vtube.json`,
        data: utf8Bytes(JSON.stringify(vtsCopy, null, 2)),
      });
    }
    if (hasMoc3) {
      extraFiles.push({
        name: bundle.moc3_file || `${baseName}.moc3`,
        data: base64ToUint8(bundle.moc3_b64),
      });
    }

    const fileRefs = {
      Moc: bundle.moc3_file || `${baseName}.moc3`,
      Textures: [texRelPath],
      DisplayInfo: `${baseName}.cdi3.json`,
      Expressions: exprRefs,
    };
    if (hasPhysics) fileRefs.Physics = `${baseName}.physics3.json`;
    if (hasIdle) {
      fileRefs.Motions = {
        Idle: [{ File: `${baseName}_idle.motion3.json`, FadeInTime: 0.5, FadeOutTime: 0.5 }],
      };
    }

    const model3 = {
      Version: 3,
      FileReferences: fileRefs,
      Groups: [
        { Target: "Parameter", Name: "EyeBlink", Ids: ["ParamEyeLOpen", "ParamEyeROpen"] },
        { Target: "Parameter", Name: "LipSync", Ids: ["ParamMouthOpenY"] },
      ],
    };

    const cdi3 = {
      Version: 3,
      Parameters: (rig.parameters || []).map((p) => ({
        Id: p.id,
        GroupId: String(p.id || "").startsWith("ParamVowel") ? "ParamGroupVowels" : "",
        Name: p.name || p.id,
      })),
      ParameterGroups: [{ Id: "ParamGroupVowels", GroupId: "", Name: "Vowels (A / I / U / E / O)" }],
      Parts: (rig.parts || []).map((p) => ({ Id: p.id, Name: p.name || p.id })),
    };

    return {
      texRelPath,
      hasMoc3,
      model3Bytes: utf8Bytes(JSON.stringify(model3, null, 2)),
      cdi3Bytes: utf8Bytes(JSON.stringify(cdi3, null, 2)),
      exprFiles,
      extraFiles,
    };
  }

  // ---------------------------------------------------------------------------
  // 4. High-Level Export Actions (Return Blob + Metadata, Optional Auto-Download)
  // ---------------------------------------------------------------------------

  async function exportLayeredPSD(partPainter, rig, opts = {}) {
    const base = sanitizeFilename(rig && rig.name, "Live2DModel");
    const filename = opts.filename || `${base}_live2d_layers.psd`;
    const bytes = buildLayeredPsdBytes(partPainter, rig, { bakeColorGrade: !!opts.bakeColorGrade });
    const blob = new Blob([bytes], { type: "application/octet-stream" });
    const downloadUrl = opts.download !== false ? triggerBlobDownload(blob, filename) : registerBlobUrl(blob);
    return { blob, bytes, filename, downloadUrl, sizeBytes: bytes.byteLength, layerCount: rig.parts.length };
  }

  async function exportBundleZIP(partPainter, rig, opts = {}) {
    if (!partPainter || !partPainter.isReady() || !rig) {
      throw new Error("Painter or rig not ready for ZIP export");
    }
    const base = sanitizeFilename(rig.name, "Live2DModel");
    const includeLayers = opts.includeLayers !== false;
    const visuals = opts.bakeColorGrade ? (rig.tuning && rig.tuning.visuals) : null;
    const doGrade = hasActiveColorGrade(visuals);
    const filename = opts.filename || `${base}_live2d_bundle.zip`;
    const entries = [];

    // Encode atlas + all individual PNG layers IN PARALLEL (~20x faster than sequential toBlob!)
    const rawAtlasCanvas = partPainter.buildAtlasCanvas ? partPainter.buildAtlasCanvas() : null;
    const atlasDim = rawAtlasCanvas ? Math.max(rawAtlasCanvas.width, rawAtlasCanvas.height) : 8192;
    const cubism = buildCubismFiles(rig, base, atlasDim);
    const pngJobs = [];
    if (rawAtlasCanvas) {
      const expAtlas = doGrade ? applyColorGradeToCanvas(rawAtlasCanvas, visuals) : rawAtlasCanvas;
      pngJobs.push(
        canvasToUint8(expAtlas, "image/png").then((data) => ({ name: cubism.texRelPath, data }))
      );
    }
    if (includeLayers && partPainter._buffers) {
      for (const part of rig.parts) {
        const rec = partPainter._buffers.get(part.id);
        if (!rec || !rec.editCanvas) continue;
        const expLayer = doGrade ? applyColorGradeToCanvas(rec.editCanvas, visuals) : rec.editCanvas;
        pngJobs.push(
          canvasToUint8(expLayer, "image/png").then((data) => ({ name: `layers/${part.id}.png`, data }))
        );
      }
    }

    // Metadata files (JSON + optional compiled .moc3)
    const cleanRig = JSON.parse(JSON.stringify(rig));
    if (cleanRig.cubism_bundle && cleanRig.cubism_bundle.moc3_b64) {
      delete cleanRig.cubism_bundle.moc3_b64; // already stored natively as binary .moc3 in ZIP!
    }
    entries.push({ name: "rig_config.json", data: utf8Bytes(JSON.stringify(cleanRig, null, 2)) });
    entries.push({ name: `${base}.model3.json`, data: cubism.model3Bytes });
    entries.push({ name: `${base}.cdi3.json`, data: cubism.cdi3Bytes });
    for (const xf of cubism.extraFiles) entries.push(xf);
    for (const ef of cubism.exprFiles) entries.push(ef);

    const pngEntries = await Promise.all(pngJobs);
    for (const pe of pngEntries) entries.push(pe);

    const bytes = buildZipBytes(entries);
    const blob = new Blob([bytes], { type: "application/zip" });
    const downloadUrl = opts.download !== false ? triggerBlobDownload(blob, filename) : registerBlobUrl(blob);
    return {
      blob,
      bytes,
      filename,
      downloadUrl,
      sizeBytes: bytes.byteLength,
      fileCount: entries.length,
      hasMoc3: cubism.hasMoc3,
    };
  }

  async function exportSelfContainedHtml(htmlParts, partPainter, rig, savedSettings, opts = {}) {
    if (!htmlParts || !htmlParts.beforeRig || !htmlParts.betweenRigAndAtlas || !htmlParts.afterAtlas) {
      throw new Error("Standalone HTML template snapshot unavailable");
    }
    if (!partPainter || !partPainter.isReady() || !rig) {
      throw new Error("Painter or rig not ready for HTML export");
    }
    const base = sanitizeFilename(rig.name, "Live2DModel");
    const filename = opts.filename || `${base}_edited.html`;

    // Build updated atlas canvas (all painted/liquified/transformed edits baked right into the texture!)
    const atlasCanvas = partPainter.buildAtlasCanvas ? partPainter.buildAtlasCanvas() : null;
    if (!atlasCanvas) throw new Error("Could not assemble texture atlas");

    let atlasDataUri = "";
    try {
      const candidate = atlasCanvas.toDataURL("image/webp", 0.96);
      if (candidate && candidate.startsWith("data:image/webp")) atlasDataUri = candidate;
    } catch (_) {}
    if (!atlasDataUri) {
      atlasDataUri = atlasCanvas.toDataURL("image/png");
    }

    // Deep-clone RIG with all live parts, live tuning, preserved cubism_bundle/.moc3, and fresh saved_settings
    const bakedRig = JSON.parse(JSON.stringify(rig));
    const cleanSettings = savedSettings && typeof savedSettings === "object"
      ? JSON.parse(JSON.stringify(savedSettings))
      : {};
    delete cleanSettings.painted_layers;
    delete cleanSettings.painted_layer_count;
    cleanSettings.saved_at = new Date().toISOString();
    cleanSettings.baked_revision = Date.now();
    bakedRig.saved_settings = cleanSettings;

    const safeRigJson = JSON.stringify(bakedRig)
      .replace(/<\//g, "<\\/")
      .replace(/<!--/g, "<\\!--");

    const htmlText =
      htmlParts.beforeRig +
      safeRigJson +
      htmlParts.betweenRigAndAtlas +
      JSON.stringify(atlasDataUri) +
      htmlParts.afterAtlas;

    const blob = new Blob([htmlText], { type: "text/html;charset=utf-8" });
    const downloadUrl = opts.download !== false ? triggerBlobDownload(blob, filename) : registerBlobUrl(blob);
    return {
      blob,
      filename,
      downloadUrl,
      sizeBytes: blob.size,
      bakedRevision: cleanSettings.baked_revision,
      atlasMime: atlasDataUri.startsWith("data:image/webp") ? "webp" : "png",
    };
  }

  async function exportStageSnapshot(glCanvas, opts = {}) {
    if (!glCanvas) throw new Error("Live Stage canvas unavailable");
    const fmt = (opts.format || "png").toLowerCase();
    const transparent = !!opts.transparent && fmt !== "jpg" && fmt !== "jpeg";
    const base = sanitizeFilename(opts.modelName, "Live2DModel");
    const ext = fmt === "jpeg" ? "jpg" : fmt;
    const mime = ext === "webp" ? "image/webp" : (ext === "jpg" ? "image/jpeg" : "image/png");
    const filename = opts.filename || `${base}_snapshot.${ext}`;

    // Render onto crisp 2D canvas so we can either preserve pure transparency OR composite chosen backdrop
    const out = document.createElement("canvas");
    out.width = glCanvas.width;
    out.height = glCanvas.height;
    const ctx = out.getContext("2d");
    if (!transparent) {
      ctx.fillStyle = opts.bgColor || "#121521";
      ctx.fillRect(0, 0, out.width, out.height);
    } else {
      ctx.clearRect(0, 0, out.width, out.height);
    }
    ctx.drawImage(glCanvas, 0, 0);

    const blob = await canvasToBlob(out, mime, ext === "png" ? undefined : 0.95);
    const downloadUrl = opts.download !== false ? triggerBlobDownload(blob, filename) : registerBlobUrl(blob);
    return { blob, filename, downloadUrl, sizeBytes: blob.size, width: out.width, height: out.height };
  }

  async function exportPartImage(partPainter, partId, opts = {}) {
    if (!partPainter || !partPainter.isReady()) throw new Error("Painter not ready");
    const id = partId || partPainter.getActivePartId();
    const rec = partPainter._buffers && partPainter._buffers.get(id);
    if (!rec || !rec.editCanvas) throw new Error("Selected part not found");
    const fmt = (opts.format || "png").toLowerCase();
    const ext = fmt === "webp" ? "webp" : "png";
    const mime = ext === "webp" ? "image/webp" : "image/png";
    const filename = opts.filename || `${sanitizeFilename(id, "part")}.${ext}`;
    const blob = await canvasToBlob(rec.editCanvas, mime, ext === "webp" ? 0.96 : undefined);
    const downloadUrl = opts.download !== false ? triggerBlobDownload(blob, filename) : registerBlobUrl(blob);
    return { blob, filename, downloadUrl, sizeBytes: blob.size };
  }

  async function exportAtlasImage(partPainter, opts = {}) {
    if (!partPainter || !partPainter.isReady()) throw new Error("Painter not ready");
    const atlasCanvas = partPainter.buildAtlasCanvas ? partPainter.buildAtlasCanvas() : null;
    if (!atlasCanvas) throw new Error("Could not assemble texture atlas");
    const fmt = (opts.format || "png").toLowerCase();
    const ext = fmt === "webp" ? "webp" : "png";
    const mime = ext === "webp" ? "image/webp" : "image/png";
    const base = sanitizeFilename(opts.modelName, "texture_00");
    const filename = opts.filename || `${base}_atlas.${ext}`;
    const blob = await canvasToBlob(atlasCanvas, mime, ext === "webp" ? 0.96 : undefined);
    const downloadUrl = opts.download !== false ? triggerBlobDownload(blob, filename) : registerBlobUrl(blob);
    return { blob, filename, downloadUrl, sizeBytes: blob.size };
  }

  function exportJsonFile(obj, filename = "rig_patch.json", opts = {}) {
    const txt = JSON.stringify(obj, null, 2);
    const blob = new Blob([txt], { type: "application/json" });
    const downloadUrl = opts.download !== false ? triggerBlobDownload(blob, filename) : registerBlobUrl(blob);
    return { blob, filename, downloadUrl, sizeBytes: blob.size };
  }

  const api = {
    buildZipBytes,
    buildLayeredPsdBytes,
    exportLayeredPSD,
    exportBundleZIP,
    exportSelfContainedHtml,
    exportStageSnapshot,
    exportPartImage,
    exportAtlasImage,
    exportJsonFile,
    saveBlobWithPicker,
  };

  global.Live2DStudioExporter = api;
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
})(typeof window !== "undefined" ? window : globalThis);
