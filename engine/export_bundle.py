"""
Live2dMaker - 4K VTuber Standard Multi-Format Exporter:
  1. Live2D-Ready Grouped Photoshop `.psd` (pure-Python RGBA writer)
  2. Cubism / VTube Studio Companion Bundle:
     - `texture_00.png` (2K RGBA atlas)
     - `<Name>.model3.json` (with Expressions + Idle Motion + EyeBlink + LipSync)
     - `<Name>.physics3.json` (full 4K VTuber physics: 2-stage head smooth,
       5-channel jelly eyes per eye, bouncy mouth height/width, 4-segment side/back hair,
       vertical pitch bangs, optional floating halo)
     - `<Name>_idle.motion3.json` (4.0s breathing + highlight shimmer idle loop `高光待机`)
     - `<Name>.cdi3.json`
     - `expressions/*.exp3.json` (every built-in & custom toggle expression!)
     - `<Name>.vtube.json` (with VBridger MouthX/Pucker/CheekPuff bindings + expression hotkeys)
  3. Standalone Web / OBS VTuber Studio (`index.html` + `rig_config.json` + `texture_00.png`).
"""

import argparse
import json
import shutil
import struct
import uuid
from pathlib import Path

import numpy as np
from PIL import Image

from build_preview import build_preview


# ---------------------------------------------------------------------------
# 1. Pure-Python Photoshop .PSD Writer (RGBA Layers with Exact Positions)
# ---------------------------------------------------------------------------

def _pascal_str(name: str, pad: int = 4) -> bytes:
    raw = name.encode("ascii", errors="replace")[:255]
    b = bytes([len(raw)]) + raw
    rem = len(b) % pad
    if rem:
        b += b"\x00" * (pad - rem)
    return b


def _psd_image_resource_block(res_id: int, data: bytes) -> bytes:
    """Build a standard Photoshop 8BIM Image Resource block (2-byte aligned)."""
    pad = b"\x00" if (len(data) % 2 == 1) else b""
    return b"8BIM" + struct.pack(">H2sI", res_id, b"\x00\x00", len(data)) + data + pad


def _build_psd_image_resources(dpi: int = 72, app_name: str = "Live2dMaker") -> bytes:
    """Emit standard Photoshop ResolutionInfo (0x03ED) + VersionInfo (0x0421).

    Live2D Cubism 5.x's PSD parser requires a non-empty Image Resources section
    with valid 8BIM blocks (an empty 0-byte section triggers an 'error signature @ 0x26'
    parse abort in Cubism Editor).
    """
    # 0x03ED: ResolutionInfo (hRes fixed 16.16, hResUnit=1 ppi, widthUnit=1 in, vRes, vResUnit=1, heightUnit=1)
    res_fixed = int(dpi) << 16
    res_data = struct.pack(">IHHIHH", res_fixed, 1, 1, res_fixed, 1, 1)
    blk_res = _psd_image_resource_block(0x03ED, res_data)

    # 0x0421: VersionInfo (version=1, hasRealMergedData=1, writerName, readerName, fileVersion=1)
    u16 = app_name.encode("utf-16-be")
    u_str = struct.pack(">I", len(app_name)) + u16
    ver_data = struct.pack(">IB", 1, 1) + u_str + u_str + struct.pack(">I", 1)
    blk_ver = _psd_image_resource_block(0x0421, ver_data)

    body = blk_res + blk_ver
    return struct.pack(">I", len(body)) + body


def write_psd(out_path: Path, canvas_w: int, canvas_h: int,
              layers: list[tuple[str, tuple[int, int, int, int], np.ndarray]]):
    header = struct.pack(
        ">4sH6sHIIHH",
        b"8BPS", 1, b"\x00" * 6, 4, canvas_h, canvas_w, 8, 3,
    )
    color_mode = struct.pack(">I", 0)
    img_resources = _build_psd_image_resources(dpi=72, app_name="Live2dMaker")

    layer_records = bytearray()
    channel_data = bytearray()

    for idx, (name, (x0, y0, x1, y1), rgba) in enumerate(layers):
        h, w = rgba.shape[:2]
        top, left, bottom, right = y0, x0, y0 + h, x0 + w
        ch_planes = [rgba[:, :, 3], rgba[:, :, 0], rgba[:, :, 1], rgba[:, :, 2]]
        ch_ids = [-1, 0, 1, 2]
        ch_bytes_len = 2 + w * h

        layer_records += struct.pack(">iiiiH", top, left, bottom, right, 4)
        for cid in ch_ids:
            layer_records += struct.pack(">hI", cid, ch_bytes_len)

        extra = bytearray()
        extra += struct.pack(">I", 0)
        extra += struct.pack(">I", 0)
        extra += _pascal_str(name, pad=4)
        # Official Photoshop `luni` Unicode layer name block + `lyid` unique Layer ID (Cubism / Procreate / CSP)
        u16 = name.encode("utf-16-be")
        luni_body = struct.pack(">I", len(name)) + u16
        if len(luni_body) % 4:
            luni_body += b"\x00" * (4 - (len(luni_body) % 4))
        extra += b"8BIMluni" + struct.pack(">I", len(luni_body)) + luni_body
        extra += b"8BIMlyid" + struct.pack(">II", 4, idx + 1)

        layer_records += struct.pack(
            ">4s4sBBBB I", b"8BIM", b"norm", 255, 0, 0, 0, len(extra),
        )
        layer_records += extra

        for plane in ch_planes:
            channel_data += struct.pack(">H", 0)
            channel_data += np.ascontiguousarray(plane, dtype=np.uint8).tobytes()

    # Negative layer count tells Photoshop, Procreate, CSP, and Cubism that the merged image's
    # 4th channel is true document transparency (prevents opaque black background in Procreate!).
    layer_info_body = struct.pack(">h", -len(layers)) + bytes(layer_records) + bytes(channel_data)
    if len(layer_info_body) % 2 == 1:
        layer_info_body += b"\x00"

    layer_info = struct.pack(">I", len(layer_info_body)) + layer_info_body
    global_mask = struct.pack(">I", 0)
    layer_and_mask_body = layer_info + global_mask
    layer_and_mask = struct.pack(">I", len(layer_and_mask_body)) + layer_and_mask_body

    comp = np.zeros((canvas_h, canvas_w, 4), dtype=np.float32)
    for name, (x0, y0, x1, y1), rgba in layers:
        if name == "mouth_open" or name.startswith("extra_"):
            continue
        h, w = rgba.shape[:2]
        # Clamp safely inside canvas bounds
        sy0, sx0 = max(0, -y0), max(0, -x0)
        dy0, dx0 = max(0, y0), max(0, x0)
        ch_h = min(h - sy0, canvas_h - dy0)
        ch_w = min(w - sx0, canvas_w - dx0)
        if ch_h <= 0 or ch_w <= 0:
            continue
        patch = rgba[sy0:sy0 + ch_h, sx0:sx0 + ch_w]
        sa = patch[:, :, 3:4].astype(np.float32) / 255.0
        srgb = patch[:, :, :3].astype(np.float32)
        dst = comp[dy0:dy0 + ch_h, dx0:dx0 + ch_w]
        da = dst[:, :, 3:4]
        oa = sa + da * (1.0 - sa)
        orgb = (srgb * sa + dst[:, :, :3] * da * (1.0 - sa)) / np.maximum(oa, 1e-5)
        dst[:, :, :3] = orgb
        dst[:, :, 3:4] = oa

    # Per Adobe PSD spec for transparent documents: matte merged RGB cleanly over white (255)
    # and scale merged alpha from [0..1] -> [0..255] so iPad Procreate / QuickLook NEVER show black!
    oa_full = np.clip(comp[:, :, 3:4], 0.0, 1.0)
    merged_rgb = np.clip(comp[:, :, :3] * oa_full + 255.0 * (1.0 - oa_full), 0.0, 255.0).astype(np.uint8)
    merged_a = np.clip(oa_full[:, :, 0] * 255.0, 0.0, 255.0).astype(np.uint8)
    merged = bytearray(struct.pack(">H", 0))
    for ch_idx in (0, 1, 2):
        merged += np.ascontiguousarray(merged_rgb[:, :, ch_idx]).tobytes()
    merged += np.ascontiguousarray(merged_a).tobytes()

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(header + color_mode + img_resources + layer_and_mask + bytes(merged))


# ---------------------------------------------------------------------------
# 2. Cubism physics3.json, motion3.json, exp3.json, vtube.json
# ---------------------------------------------------------------------------

def build_physics3_json(rig: dict) -> dict:
    """Emit full Live2dMaker Cubism v3 physics spec."""
    t_hair = rig["tuning"]["hair_physics"]
    t_jelly = rig["tuning"]["jelly_eyes"]
    t_mouth = rig["tuning"]["mouth"]
    has_halo = any(p["id"] == "halo" for p in rig["parts"])

    def make_chain(pid: str, name: str, inputs: list[tuple[str, float, str]],
                   outputs: list[tuple[str, int, float]],
                   n_verts: int, mob: float, delay: float, acc: float, radius: float):
        verts = [{"Position": {"X": 0.0, "Y": 0.0}, "Mobility": mob, "Delay": delay, "Acceleration": acc, "Radius": 0.0}]
        y_acc = 0.0
        for _ in range(1, n_verts):
            y_acc += radius
            verts.append({"Position": {"X": 0.0, "Y": round(y_acc, 2)}, "Mobility": mob, "Delay": delay, "Acceleration": acc, "Radius": round(radius, 2)})
        return name, {
            "Id": pid,
            "Input": [{"Source": {"Target": "Parameter", "Id": p}, "Weight": w, "Type": tp, "Reflect": False} for p, w, tp in inputs],
            "Output": [{"Destination": {"Target": "Parameter", "Id": op}, "VertexIndex": vi, "Scale": round(sc, 2), "Weight": 100, "Type": "Angle", "Reflect": False} for op, vi, sc in outputs],
            "Vertices": verts,
            "Normalization": {
                "Position": {"Minimum": -10, "Default": 0, "Maximum": 10},
                "Angle": {"Minimum": -10, "Default": 0, "Maximum": 10},
            },
        }

    chains = [
        # 2-Stage Head Smooth Buffers (*x, *y, *z)
        make_chain("PhysicsSetting1", "*x (Head Smooth X)", [("ParamAngleX", 100, "Angle")], [("ParamAngleX2", 1, 1.0)], 2, 0.90, 0.72, 1.0, 8.0),
        make_chain("PhysicsSetting2", "*y (Head Smooth Y)", [("ParamAngleY", 100, "Angle")], [("ParamAngleY2", 1, 1.0)], 2, 0.90, 0.72, 1.0, 8.0),
        make_chain("PhysicsSetting3", "*z (Head Smooth Z)", [("ParamAngleZ", 100, "Angle")], [("ParamAngleZ2", 1, 1.0)], 2, 0.90, 0.72, 1.0, 8.0),
        # 5-Channel Jelly Eyes — LEFT
        make_chain("PhysicsSetting4", "眼眶L", [("ParamEyeLOpen", 40, "X")], [("ParamEyeSocketL1", 1, 1.0 * t_jelly["socket_bounce"]), ("ParamEyeSocketL2", 2, 1.0 * t_jelly["socket_bounce"])], 3, 0.90, 0.71, 1.0, 7.0),
        make_chain("PhysicsSetting5", "睫毛L", [("ParamEyeLOpen", 45, "X")], [("ParamEyeLashL1", 1, 1.5 * t_jelly["lash_flutter"]), ("ParamEyeLashL2", 2, 1.2 * t_jelly["lash_flutter"])], 3, 0.88, 1.0, 0.90, 6.5),
        make_chain("PhysicsSetting6", "瞳孔L", [("ParamEyeLOpen", 60, "X"), ("ParamEyeBallX", 20, "X"), ("ParamEyeBallY", 20, "X")], [("ParamEyeIrisL1", 1, 1.0 * t_jelly["jelly_strength"]), ("ParamEyeIrisL2", 2, 0.7 * t_jelly["jelly_strength"])], 3, 0.94, 0.80, 1.5, 7.5),
        make_chain("PhysicsSetting7", "高光L", [("ParamEyeLOpen", 30, "Angle"), ("ParamEyeBallX", 18, "Angle")], [("ParamEyeHlL1", 2, 1.2 * t_jelly["highlight_bounce"]), ("ParamEyeHlL2", 3, 1.2 * t_jelly["highlight_bounce"]), ("ParamEyeHlL3", 4, 1.2 * t_jelly["highlight_bounce"])], 5, 0.90, 0.90, 1.0, 5.5),
        make_chain("PhysicsSetting8", "瞳缩L", [("ParamEyeLOpen", 30, "X"), ("ParamBreath", 20, "X"), ("ParamBrowLY", 40, "Angle")], [("ParamPupilScaleL", 1, 1.4)], 3, 0.60, 1.0, 1.0, 6.0),
        # 5-Channel Jelly Eyes — RIGHT
        make_chain("PhysicsSetting9", "眼眶R", [("ParamEyeROpen", 40, "X")], [("ParamEyeSocketR1", 1, 1.0 * t_jelly["socket_bounce"]), ("ParamEyeSocketR2", 2, 1.0 * t_jelly["socket_bounce"])], 3, 0.90, 0.71, 1.0, 7.0),
        make_chain("PhysicsSetting10", "睫毛R", [("ParamEyeROpen", 45, "X")], [("ParamEyeLashR1", 1, 1.5 * t_jelly["lash_flutter"]), ("ParamEyeLashR2", 2, 1.2 * t_jelly["lash_flutter"])], 3, 0.88, 1.0, 0.90, 6.5),
        make_chain("PhysicsSetting11", "瞳孔R", [("ParamEyeROpen", 60, "X"), ("ParamEyeBallX", 20, "X"), ("ParamEyeBallY", 20, "X")], [("ParamEyeIrisR1", 1, 1.0 * t_jelly["jelly_strength"]), ("ParamEyeIrisR2", 2, 0.7 * t_jelly["jelly_strength"])], 3, 0.94, 0.80, 1.5, 7.5),
        make_chain("PhysicsSetting12", "高光R", [("ParamEyeROpen", 30, "Angle"), ("ParamEyeBallX", 18, "Angle")], [("ParamEyeHlR1", 2, 1.2 * t_jelly["highlight_bounce"]), ("ParamEyeHlR2", 3, 1.2 * t_jelly["highlight_bounce"]), ("ParamEyeHlR3", 4, 1.2 * t_jelly["highlight_bounce"])], 5, 0.90, 0.90, 1.0, 5.5),
        make_chain("PhysicsSetting13", "瞳缩R", [("ParamEyeROpen", 30, "X"), ("ParamBreath", 20, "X"), ("ParamBrowRY", 40, "Angle")], [("ParamPupilScaleR", 1, 1.4)], 3, 0.60, 1.0, 1.0, 6.0),
        # Bouncy Secondary Mouth Physics (嘴高, 嘴宽)
        make_chain("PhysicsSetting14", "嘴巴张开 (嘴高)", [("ParamMouthOpenY", 100, "Angle")], [("ParamMouthHeightPhys", 2, 1.5 * (t_mouth["height_bounce"] / 0.22))], 4, 0.88, 0.80, 1.0, 6.5),
        make_chain("PhysicsSetting15", "嘴宽", [("ParamMouthForm", 100, "Angle")], [("ParamMouthWidthPhys", 2, 1.5 * (t_mouth["width_bounce"] / 0.18))], 4, 0.88, 0.80, 1.0, 6.5),
    ]

    def make_pendulum_from_spec(pid: str, spec: dict, out_param_prefix: str):
        """Export an exact per-vertex Cubism v3 pendulum chain from rig_config hair_pendulums."""
        smooth_map = {"ParamAngleX": "ParamAngleX2", "ParamAngleY": "ParamAngleY2", "ParamAngleZ": "ParamAngleZ2"}
        verts = []
        y_acc = 0.0
        for idx, v in enumerate(spec["vertices"]):
            rad = float(v["radius"])
            if idx > 0:
                y_acc += rad
            verts.append({
                "Position": {"X": 0.0, "Y": round(y_acc, 2)},
                "Mobility": round(float(v["mobility"]), 3),
                "Delay": round(float(v["delay"]), 3),
                "Acceleration": round(float(v["acceleration"]), 3),
                "Radius": round(rad, 2),
            })
        out_indices = spec.get("output_indices") or list(range(1, len(verts)))
        out_scale = round(float(spec.get("output_scale", 1.0)), 2)
        norm_p = float(spec.get("norm_pos", 18.0))
        norm_a = float(spec.get("norm_angle", 55.0))
        return spec["name"], {
            "Id": pid,
            "Input": [
                {
                    "Source": {"Target": "Parameter", "Id": smooth_map.get(inp["id"], inp["id"])},
                    "Weight": round(float(inp["weight"]), 2),
                    "Type": inp.get("type", "Angle"),
                    "Reflect": bool(inp.get("reflect", False)),
                }
                for inp in spec.get("inputs", [])
            ],
            "Output": [
                {
                    "Destination": {"Target": "Parameter", "Id": f"{out_param_prefix}{i + 1}"},
                    "VertexIndex": int(vi),
                    "Scale": out_scale,
                    "Weight": 100,
                    "Type": "Angle",
                    "Reflect": False,
                }
                for i, vi in enumerate(out_indices)
                if vi < len(verts)
            ],
            "Vertices": verts,
            "Normalization": {
                "Position": {"Minimum": -norm_p, "Default": 0, "Maximum": norm_p},
                "Angle": {"Minimum": -norm_a, "Default": 0, "Maximum": norm_a},
            },
        }

    pend_specs = rig["tuning"].get("hair_pendulums", {})
    hair_order = [
        ("side_hair_l", "ParamHairSideL"),
        ("side_hair_r", "ParamHairSideR"),
        ("bangs_x", "ParamHairFrontX"),
        ("bangs_y", "ParamHairFrontY"),
        ("back_hair_l", "ParamHairBackL"),
        ("back_hair_r", "ParamHairBackR"),
        ("back_hair_x", "ParamHairBack"),
        ("global_x", "ParamHairGlobalX"),
        ("global_y", "ParamHairGlobalY"),
    ]
    next_pid = 16
    if pend_specs:
        for key, prefix in hair_order:
            if key in pend_specs:
                chains.append(make_pendulum_from_spec(f"PhysicsSetting{next_pid}", pend_specs[key], prefix))
                next_pid += 1
    else:
        chains.extend([
            make_chain("PhysicsSetting16", "侧发左", [("ParamAngleX2", 30, "Angle"), ("ParamAngleY2", 30, "Angle"), ("ParamAngleZ2", 30, "Angle")], [("ParamHairSideL1", 2, 1.0), ("ParamHairSideL2", 3, 1.0), ("ParamHairSideL3", 4, 1.0), ("ParamHairSideL4", 5, 1.0)], 6, 0.93, 0.70, 0.98, 8.0),
            make_chain("PhysicsSetting17", "侧发右", [("ParamAngleX2", 30, "Angle"), ("ParamAngleY2", 30, "Angle"), ("ParamAngleZ2", 30, "Angle")], [("ParamHairSideR1", 2, 1.0), ("ParamHairSideR2", 3, 1.0), ("ParamHairSideR3", 4, 1.0), ("ParamHairSideR4", 5, 1.0)], 6, 0.93, 0.70, 0.98, 8.0),
            make_chain("PhysicsSetting18", "前发y", [("ParamAngleY2", 30, "Angle")], [("ParamHairFrontY1", 2, 1.3), ("ParamHairFrontY2", 3, 1.3), ("ParamHairFrontY3", 4, 1.3)], 6, 0.93, 0.70, 0.98, 8.0),
            make_chain("PhysicsSetting19", "后发x", [("ParamAngleX2", 30, "Angle"), ("ParamAngleZ2", 30, "Angle")], [("ParamHairBack1", 2, 1.3), ("ParamHairBack2", 3, 1.3), ("ParamHairBack3", 5, 1.3)], 6, 0.93, 0.70, 0.98, 8.0),
        ])
        next_pid = 20
    if has_halo:
        chains.append(
            make_chain(f"PhysicsSetting{next_pid}", "头顶光环", [("ParamAngleX2", 25, "Angle"), ("ParamAngleY2", 25, "Angle"), ("ParamAngleZ2", 35, "Angle")], [("ParamHaloSway", 1, 1.1)], 3, 0.92, 0.85, 0.90, 8.0)
        )

    settings = [c[1] for c in chains]
    return {
        "Version": 3,
        "Meta": {
            "PhysicsSettingCount": len(settings),
            "TotalInputCount": sum(len(s["Input"]) for s in settings),
            "TotalOutputCount": sum(len(s["Output"]) for s in settings),
            "VertexCount": sum(len(s["Vertices"]) for s in settings),
            "Fps": 60,
            "EffectiveForces": {"Gravity": {"X": 0, "Y": -1}, "Wind": {"X": round(t_hair["wind_strength"], 2), "Y": 0}},
            "PhysicsDictionary": [{"Id": s["Id"], "Name": nm} for nm, s in chains],
        },
        "PhysicsSettings": settings,
    }


def build_idle_motion3_json() -> dict:
    """4.0s looping idle motion matching standard breath & highlight shimmer (呼吸 + 高光待机)."""
    return {
        "Version": 3,
        "Meta": {
            "Duration": 4.0,
            "Fps": 60.0,
            "Loop": True,
            "AreBeziersRestricted": True,
            "CurveCount": 3,
            "TotalSegmentCount": 7,
            "TotalPointCount": 19,
            "UserDataCount": 0,
            "TotalUserDataSize": 0,
        },
        "Curves": [
            {
                "Target": "Parameter",
                "Id": "ParamBreath",
                "Segments": [0, 0, 1, 0.667, 0, 1.333, 1, 2, 1, 1, 2.667, 1, 3.333, 0, 4, 0],
            },
            {
                "Target": "Parameter",
                "Id": "ParamHighlightIdleLoop",
                "Segments": [0, -1, 0, 4, 1],
            },
            {
                "Target": "Parameter",
                "Id": "ParamHighlightShimmer",
                "Segments": [0, -1, 1, 0.333, -1, 0.667, 1, 1, 1, 1, 1.333, 1, 1.667, -1, 2, -1, 1, 2.333, -1, 2.667, 1, 3, 1, 1, 3.333, 1, 3.667, -1, 4, -1],
            },
        ],
    }


def build_vtube_json(name: str, rig: dict) -> dict:
    """Generate VTube Studio config with VBridger mouth bindings & expression hotkeys."""
    bindings = [
        ("Face Angle X", "FaceAngleX", -30, 30, -30, 30, "ParamAngleX", 14),
        ("Face Angle Y", "FaceAngleY", -30, 30, -30, 30, "ParamAngleY", 14),
        ("Face Angle Z", "FaceAngleZ", -30, 30, -30, 30, "ParamAngleZ", 14),
        ("Eye Open Left", "EyeOpenLeft", 0, 1, 0, 1.25, "ParamEyeLOpen", 8),
        ("Eye Open Right", "EyeOpenRight", 0, 1, 0, 1.25, "ParamEyeROpen", 8),
        ("Eye Smile Left", "MouthSmile", 0, 1, 0, 1, "ParamEyeLSmile", 10),
        ("Eye Smile Right", "MouthSmile", 0, 1, 0, 1, "ParamEyeRSmile", 10),
        ("Eye X", "EyeRightX", -1, 1, -1, 1, "ParamEyeBallX", 8),
        ("Eye Y", "EyeRightY", -1, 1, -1, 1, "ParamEyeBallY", 8),
        ("Brow Height Left", "Brows", 0, 1, -1, 1, "ParamBrowLY", 12),
        ("Brow Height Right", "Brows", 0, 1, -1, 1, "ParamBrowRY", 12),
        ("Mouth Open", "MouthOpen", 0, 1, 0, 1, "ParamMouthOpenY", 8),
        ("Mouth Smile", "MouthSmile", 0, 1, -1, 1, "ParamMouthForm", 12),
        ("Mouth X (VBridger)", "MouthX", -1, 1, -1, 1, "MouthX", 10),
        ("Mouth Pucker (VBridger)", "MouthPucker", 0, 1, 0, 1, "MouthPucker", 10),
        ("Cheek Puff (VBridger)", "CheekPuff", 0, 1, 0, 1, "CheekPuff", 10),
        ("Vowel A (あ)", "VoiceA", 0, 1, 0, 1, "ParamVowelA", 10),
        ("Vowel I (い)", "VoiceI", 0, 1, 0, 1, "ParamVowelI", 10),
        ("Vowel U (う)", "VoiceU", 0, 1, 0, 1, "ParamVowelU", 10),
        ("Vowel E (え)", "VoiceE", 0, 1, 0, 1, "ParamVowelE", 10),
        ("Vowel O (お)", "VoiceO", 0, 1, 0, 1, "ParamVowelO", 10),
        ("Body Rotation X", "FaceAngleX", -30, 30, -10, 10, "ParamBodyAngleX", 22),
        ("Body Rotation Z", "FaceAngleZ", -30, 30, -10, 10, "ParamBodyAngleZ", 22),
    ]
    hotkeys = []
    for idx, expr in enumerate(rig.get("expressions", [])):
        hotkeys.append({
            "HotkeyID": uuid.uuid4().hex,
            "Name": expr["label"],
            "Action": "ToggleExpression",
            "File": f"expressions/{expr['file']}",
            "IsGlobal": True,
            "IsActive": True,
            "FadeSeconds": 0.25,
        })
    return {
        "Version": 1,
        "Name": name,
        "ModelID": uuid.uuid4().hex,
        "FileReferences": {
            "Icon": "",
            "Model": f"{name}.model3.json",
            "IdleAnimation": f"{name}_idle.motion3.json",
            "IdleAnimationWhenTrackingLost": f"{name}_idle.motion3.json",
        },
        "PhysicsSettings": {
            "Use": True,
            "UseLegacyPhysics": False,
            "Live2DPhysicsFPS": 3,
            "PhysicsStrength": 55,
            "WindStrength": int(round(rig["tuning"]["hair_physics"]["wind_strength"] * 100)),
            "DraggingPhysicsStrength": 0,
        },
        "ParameterSettings": [
            {
                "Folder": "",
                "Name": b_name,
                "Input": b_in,
                "InputRangeLower": float(in_lo),
                "InputRangeUpper": float(in_hi),
                "OutputRangeLower": float(out_lo),
                "OutputRangeUpper": float(out_hi),
                "ClampInput": False,
                "ClampOutput": False,
                "UseBlinking": False,
                "UseBreathing": False,
                "OutputLive2D": b_out,
                "Smoothing": sm,
                "Minimized": False,
            }
            for b_name, b_in, in_lo, in_hi, out_lo, out_hi, b_out, sm in bindings
        ],
        "Hotkeys": hotkeys,
    }


def export_all(project_dir: str):
    proj = Path(project_dir)
    rig_dir = proj / "rig"
    layer_dir = proj / "layers"
    exp_dir = proj / "export"
    exp_dir.mkdir(parents=True, exist_ok=True)

    rig = json.loads((rig_dir / "rig_config.json").read_text(encoding="utf-8"))
    name = rig["name"]
    W, H = rig["canvas_size"]

    # 1. Layered Photoshop .PSD
    psd_layers = []
    for p in rig["parts"]:
        im = Image.open(layer_dir / f"{p['id']}.png").convert("RGBA")
        arr = np.array(im, dtype=np.uint8)
        x0, y0, x1, y1 = p["bbox"]
        ox, oy = int(round(p["offset"][0])), int(round(p["offset"][1]))
        psd_layers.append((p["id"], (x0 + ox, y0 + oy, x1 + ox, y1 + oy), arr))

    psd_path = exp_dir / f"{name}_live2d_layers.psd"
    write_psd(psd_path, W, H, psd_layers)
    print(f"Exported Live2D-ready layered PSD ({len(psd_layers)} layers) -> {psd_path}")

    # 2. Cubism / VTube Studio Companion Bundle
    vts_dir = exp_dir / f"{name}_cubism_bundle"
    atlas_tag = max(rig.get("atlas_size", [4096, 4096]))
    tex_dir = vts_dir / f"{name}.{atlas_tag}"
    expr_dir = vts_dir / "expressions"
    tex_dir.mkdir(parents=True, exist_ok=True)
    expr_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(rig_dir / "texture_00.png", tex_dir / "texture_00.png")

    expr_refs = []
    for expr in rig.get("expressions", []):
        exp_payload = {
            "Type": "Live2D Expression",
            "Parameters": expr.get(
                "exp3_params",
                [{"Id": expr.get("param_id") or f"Param_{expr['id']}", "Value": 1.0, "Blend": "Add"}],
            ),
        }
        (expr_dir / expr["file"]).write_text(json.dumps(exp_payload, indent=4, ensure_ascii=False), encoding="utf-8")
        expr_refs.append({"Name": expr["label"], "File": f"expressions/{expr['file']}"})

    model3 = {
        "Version": 3,
        "FileReferences": {
            "Moc": f"{name}.moc3",
            "Textures": [f"{name}.{atlas_tag}/texture_00.png"],
            "Physics": f"{name}.physics3.json",
            "DisplayInfo": f"{name}.cdi3.json",
            "Expressions": expr_refs,
            "Motions": {
                "Idle": [{"File": f"{name}_idle.motion3.json"}]
            },
        },
        "Groups": [
            {"Target": "Parameter", "Name": "EyeBlink", "Ids": ["ParamEyeLOpen", "ParamEyeROpen"]},
            {
                "Target": "Parameter",
                "Name": "LipSync",
                "Ids": [
                    "ParamMouthOpenY",
                    "ParamVowelA",
                    "ParamVowelI",
                    "ParamVowelU",
                    "ParamVowelE",
                    "ParamVowelO",
                ],
            },
        ],
    }
    vowel_ids = {"ParamVowelA", "ParamVowelI", "ParamVowelU", "ParamVowelE", "ParamVowelO"}
    cdi_params = [
        {
            "Id": p["id"],
            "GroupId": "ParamGroupVowels" if p["id"] in vowel_ids else "",
            "Name": p["name"],
        }
        for p in rig["parameters"]
    ]
    existing_param_ids = {p["Id"] for p in cdi_params}
    for vid, vname in (
        ("ParamVowelA", "Vowel A (あ)"),
        ("ParamVowelI", "Vowel I (い)"),
        ("ParamVowelU", "Vowel U (う)"),
        ("ParamVowelE", "Vowel E (え)"),
        ("ParamVowelO", "Vowel O (お)"),
    ):
        if vid not in existing_param_ids:
            cdi_params.append({"Id": vid, "GroupId": "ParamGroupVowels", "Name": vname})
    cdi3 = {
        "Version": 3,
        "Parameters": cdi_params,
        "ParameterGroups": [
            {"Id": "ParamGroupVowels", "GroupId": "", "Name": "Vowels (A / I / U / E / O)"},
        ],
        "Parts": [{"Id": p["id"], "Name": p["name"]} for p in rig["parts"]],
        "CombinedParameters": [
            ["ParamAngleX", "ParamAngleY"],
            ["ParamEyeBallX", "ParamEyeBallY"],
            ["ParamMouthForm", "ParamMouthOpenY"],
            ["ParamBodyAngleX", "ParamBodyAngleY"],
        ],
    }
    (vts_dir / f"{name}.model3.json").write_text(json.dumps(model3, indent=2, ensure_ascii=False), encoding="utf-8")
    (vts_dir / f"{name}.physics3.json").write_text(json.dumps(build_physics3_json(rig), indent=2, ensure_ascii=False), encoding="utf-8")
    (vts_dir / f"{name}_idle.motion3.json").write_text(json.dumps(build_idle_motion3_json(), indent=2, ensure_ascii=False), encoding="utf-8")
    (vts_dir / f"{name}.cdi3.json").write_text(json.dumps(cdi3, indent=2, ensure_ascii=False), encoding="utf-8")
    (vts_dir / f"{name}.vtube.json").write_text(json.dumps(build_vtube_json(name, rig), indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Exported Cubism/VTS bundle ({len(expr_refs)} .exp3.json + physics3 + idle motion3) -> {vts_dir}")

    # 3. Standalone Web / OBS VTuber Bundle
    web_dir = exp_dir / f"{name}_web_vtuber"
    web_dir.mkdir(parents=True, exist_ok=True)
    build_preview(str(proj), out_html=str(web_dir / "index.html"), max_atlas_dim=4096, webp_quality=96)
    shutil.copy2(rig_dir / "rig_config.json", web_dir / "rig_config.json")
    shutil.copy2(rig_dir / "texture_00.png", web_dir / "texture_00.png")
    print(f"Exported standalone Web/OBS VTuber Studio -> {web_dir / 'index.html'}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("project_dir")
    args = ap.parse_args()
    export_all(args.project_dir)
