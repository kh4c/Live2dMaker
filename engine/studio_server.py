"""
Live2dMaker - Local Studio Server with MediaPipe Tasks (478-Landmark + 52 Blendshapes),
Legacy MediaPipe FaceMesh, and OpenCV Haar Fallback VTuber Tracking,
plus CORS-enabled REST/SSE APIs and Direct Save-to-Project from the Visual Part Editor.

Usage:
    python engine/studio_server.py projects/aris_blue_archive --port 8765
Then open http://127.0.0.1:8765 in Chrome/Edge, or connect directly from the Antigravity Studio preview!
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import math
import os
import re
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from PIL import Image

ENGINE_DIR = Path(__file__).resolve().parent
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

from auto_rig import pack_atlas  # noqa: E402
from build_preview import build_preview  # noqa: E402
from tune_rig import deep_merge  # noqa: E402

MAX_SAVE_LAYER_BYTES = 50 * 1024 * 1024  # 50 MB max batch payload
_DATA_URL_RE = re.compile(
    r"^data:image/(png|webp|jpeg|jpg);base64,(.+)$",
    flags=re.IGNORECASE | re.DOTALL,
)
_SAFE_PART_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")

FACE_LANDMARKER_URL = (
    "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
    "face_landmarker/float16/1/face_landmarker.task"
)
DEFAULT_MODEL_CACHE = ENGINE_DIR / ".cache" / "face_landmarker.task"


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


class _OneEuroFilter:
    """Casiez et al. 1-Euro adaptive low-pass filter: steady at rest, zero-lag on fast motion."""

    def __init__(self, min_cutoff: float = 1.2, beta: float = 0.06, d_cutoff: float = 1.0):
        self.min_cutoff = float(min_cutoff)
        self.beta = float(beta)
        self.d_cutoff = float(d_cutoff)
        self._x_prev: float | None = None
        self._dx_prev: float = 0.0
        self._t_prev: float | None = None

    @staticmethod
    def _alpha(cutoff: float, dt: float) -> float:
        tau = 1.0 / (2.0 * math.pi * max(cutoff, 1e-4))
        return 1.0 / (1.0 + tau / max(dt, 1e-4))

    def reset(self) -> None:
        self._x_prev = None
        self._dx_prev = 0.0
        self._t_prev = None

    def filter(self, x: float, t_sec: float) -> float:
        if self._x_prev is None or self._t_prev is None:
            self._x_prev = x
            self._dx_prev = 0.0
            self._t_prev = t_sec
            return x
        dt = max(1e-3, min(0.25, t_sec - self._t_prev))
        self._t_prev = t_sec
        dx = (x - self._x_prev) / dt
        a_d = self._alpha(self.d_cutoff, dt)
        dx_hat = a_d * dx + (1.0 - a_d) * self._dx_prev
        self._dx_prev = dx_hat
        cutoff = self.min_cutoff + self.beta * abs(dx_hat)
        a = self._alpha(cutoff, dt)
        x_hat = a * x + (1.0 - a) * self._x_prev
        self._x_prev = x_hat
        return x_hat


def _solve_pnp_head_pose(lm: Any, img_w: float = 640.0, img_h: float = 480.0) -> tuple[float, float, float] | None:
    """Estimate decoupled 3D (yaw, pitch, roll) in degrees via 6-point cv2.solvePnP."""
    try:
        import cv2
        import numpy as np

        model_pts = np.array([
            (0.0, 0.0, 0.0),          # Nose tip (1)
            (0.0, -63.6, -12.5),      # Chin (152)
            (-43.3, 32.7, -26.0),     # Left eye outer corner (33)
            (43.3, 32.7, -26.0),      # Right eye outer corner (263)
            (-28.9, -28.9, -24.1),    # Left mouth corner (61)
            (28.9, -28.9, -24.1),     # Right mouth corner (291)
        ], dtype=np.float64)
        image_pts = np.array([
            (lm[1].x * img_w, lm[1].y * img_h),
            (lm[152].x * img_w, lm[152].y * img_h),
            (lm[33].x * img_w, lm[33].y * img_h),
            (lm[263].x * img_w, lm[263].y * img_h),
            (lm[61].x * img_w, lm[61].y * img_h),
            (lm[291].x * img_w, lm[291].y * img_h),
        ], dtype=np.float64)
        focal = img_w
        cam_mtx = np.array([
            [focal, 0.0, img_w * 0.5],
            [0.0, focal, img_h * 0.5],
            [0.0, 0.0, 1.0],
        ], dtype=np.float64)
        ok, rvec, _tvec = cv2.solvePnP(
            model_pts, image_pts, cam_mtx, np.zeros((4, 1), dtype=np.float64),
            flags=cv2.SOLVEPNP_ITERATIVE,
        )
        if not ok:
            return None
        rmat, _ = cv2.Rodrigues(rvec)
        sy = math.hypot(float(rmat[0, 0]), float(rmat[1, 0]))
        if sy < 1e-5:
            return None
        pitch_deg = math.degrees(math.atan2(float(rmat[2, 1]), float(rmat[2, 2])))
        yaw_deg = math.degrees(math.atan2(-float(rmat[2, 0]), sy))
        roll_deg = math.degrees(math.atan2(float(rmat[1, 0]), float(rmat[0, 0])))
        # Wrap pitch cleanly around 0 (solvePnP can return +/-180 deg depending on axis convention)
        if pitch_deg > 90.0:
            pitch_deg -= 180.0
        elif pitch_deg < -90.0:
            pitch_deg += 180.0
        return (
            _clamp(-yaw_deg * 1.15, -35.0, 35.0),
            _clamp(-pitch_deg * 1.15, -30.0, 30.0),
            _clamp(-roll_deg * 1.10, -30.0, 30.0),
        )
    except Exception:
        return None


def _ensure_face_landmarker_model(auto_download: bool = True, timeout: float = 12.0) -> Path | None:
    """Locate or download MediaPipe Tasks face_landmarker.task."""
    candidates: list[Path] = []
    env_path = os.environ.get("LIVE2D_FACE_LANDMARKER_MODEL")
    if env_path:
        candidates.append(Path(env_path))
    candidates.extend([
        DEFAULT_MODEL_CACHE,
        ENGINE_DIR / "models" / "face_landmarker.task",
    ])
    for p in candidates:
        if p.exists() and p.stat().st_size > 100_000:
            return p

    if not auto_download:
        return None

    try:
        DEFAULT_MODEL_CACHE.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = DEFAULT_MODEL_CACHE.with_suffix(".task.tmp")
        req = urllib.request.Request(
            FACE_LANDMARKER_URL,
            headers={"User-Agent": "Live2dMaker/2.0"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read()
        if len(data) < 100_000:
            return None
        tmp_path.write_bytes(data)
        tmp_path.replace(DEFAULT_MODEL_CACHE)
        return DEFAULT_MODEL_CACHE
    except Exception:
        return None


def _classify_vowels(
    open_amt: float,
    width_amt: float,
    aspect: float,
    pucker: float = 0.0,
    funnel: float = 0.0,
    stretch: float = 0.0,
) -> dict[str, Any]:
    """
    Classify continuous Japanese/VTuber A / I / U / E / O vowel weights (0..1)
    and dominant `activeVowel` ("A"|"I"|"U"|"E"|"O"|"") from mouth shape features.
    """
    open_amt = _clamp(open_amt, 0.0, 1.0)
    width_amt = _clamp(width_amt, 0.0, 1.0)
    aspect = _clamp(aspect, 0.0, 1.4)
    pucker = _clamp(pucker, 0.0, 1.0)
    funnel = _clamp(funnel, 0.0, 1.0)
    stretch = _clamp(stretch, 0.0, 1.0)

    open_gate = _clamp((open_amt - 0.06) / 0.10, 0.0, 1.0)
    u_gate = _clamp((max(open_amt, pucker * 0.32) - 0.06) / 0.10, 0.0, 1.0)

    # A (あ): large vertical open + medium-wide width, low pucker/funnel
    no_round_a = _clamp(1.0 - funnel * 0.85 - pucker * 0.95, 0.05, 1.0)
    no_wide_e = _clamp(
        1.0 - max(0.0, stretch - 0.45) * 0.75 * _clamp(1.0 - (open_amt - 0.65) * 2.0, 0.0, 1.0),
        0.25,
        1.0,
    )
    aspect_a = 0.70 + 0.30 * math.exp(-((aspect - 0.50) / 0.25) ** 2)
    raw_a = (
        open_gate
        * _clamp((open_amt - 0.28) / 0.44, 0.0, 1.0)
        * (1.0 - 0.55 * _clamp((0.36 - width_amt) / 0.26, 0.0, 1.0))
        * no_round_a
        * no_wide_e
        * aspect_a
    )

    # I (い): wide stretched corners + moderate-low opening + flat aspect
    wide_i = _clamp(0.55 * stretch + 0.45 * _clamp((width_amt - 0.48) / 0.38, 0.0, 1.0), 0.0, 1.0)
    open_i = _clamp(open_amt / 0.18, 0.0, 1.0) * _clamp(1.0 - (open_amt - 0.36) / 0.34, 0.0, 1.0)
    flat_i = _clamp(1.0 - (aspect - 0.16) / 0.24, 0.15, 1.0)
    no_round_i = _clamp(1.0 - pucker * 1.1 - funnel * 0.9, 0.0, 1.0)
    raw_i = open_gate * wide_i * open_i * flat_i * no_round_i * 1.25

    # U (う): tight small pucker + narrow width + small-medium opening
    narrow_u = _clamp(0.62 * pucker + 0.38 * _clamp((0.40 - width_amt) / 0.28, 0.0, 1.0), 0.0, 1.0)
    open_u = _clamp(1.0 - (open_amt - 0.42) / 0.38, 0.05, 1.0)
    not_o_u = _clamp(
        1.0 - max(0.0, funnel - pucker * 0.75) * _clamp((open_amt - 0.35) / 0.30, 0.0, 1.0),
        0.15,
        1.0,
    )
    not_wide_u = _clamp(1.0 - stretch * 1.1, 0.0, 1.0)
    raw_u = u_gate * narrow_u * open_u * not_o_u * not_wide_u * 1.25

    # E (え): medium-large open + wide stretch + medium aspect
    open_e = math.exp(-((open_amt - 0.54) / 0.26) ** 2) * _clamp((open_amt - 0.24) / 0.18, 0.0, 1.0)
    wide_e = _clamp(0.50 * stretch + 0.50 * _clamp((width_amt - 0.48) / 0.36, 0.0, 1.0), 0.0, 1.0)
    aspect_e = 0.65 + 0.35 * math.exp(-((aspect - 0.32) / 0.16) ** 2)
    no_round_e = _clamp(1.0 - pucker * 1.1 - funnel * 0.95, 0.0, 1.0)
    raw_e = open_gate * open_e * wide_e * aspect_e * no_round_e * 1.35

    # O (お): tall rounded funnel + medium-high open + narrow width
    open_o = _clamp((open_amt - 0.26) / 0.34, 0.0, 1.0)
    narrow_w_o = _clamp((0.46 - width_amt) / 0.24, 0.0, 1.0)
    tall_aspect_o = _clamp((aspect - 0.40) / 0.34, 0.0, 1.0)
    round_o = _clamp(0.55 * funnel + 0.25 * narrow_w_o + 0.20 * tall_aspect_o, 0.0, 1.0)
    not_wide_o = _clamp(1.0 - stretch * 1.05, 0.0, 1.0)
    not_u_o = _clamp(
        1.0 - max(0.0, pucker - funnel * 0.9) * _clamp((0.48 - open_amt) / 0.30, 0.0, 1.0),
        0.2,
        1.0,
    )
    raw_o = open_gate * open_o * round_o * not_wide_o * not_u_o * 1.35

    labels = ("A", "I", "U", "E", "O")
    raws = (raw_a, raw_i, raw_u, raw_e, raw_o)
    max_s = max(raws)
    if max_s < 0.14:
        vals = [_clamp(s, 0.0, 1.0) for s in raws]
        active = ""
    else:
        peak = min(1.0, max_s)
        vals = [_clamp(peak * ((s / max_s) ** 1.45), 0.0, 1.0) for s in raws]
        best_idx = max(range(5), key=lambda i: vals[i])
        active = labels[best_idx] if vals[best_idx] >= 0.18 else ""

    return {
        "vowelA": vals[0],
        "vowelI": vals[1],
        "vowelU": vals[2],
        "vowelE": vals[3],
        "vowelO": vals[4],
        "activeVowel": active,
    }


def _extract_params_from_468_landmarks(
    lm: Any,
    blendshapes: dict[str, float] | None = None,
    transform_matrix: Any = None,
) -> dict[str, Any]:
    """Convert MediaPipe 468/478 landmarks (+ optional 52 ARKit blendshapes & 4x4 matrix) to Live2D params."""
    def dist(a: Any, b: Any) -> float:
        return math.hypot(a.x - b.x, a.y - b.y)

    nose = lm[1]
    left_cheek, right_cheek = lm[234], lm[454]
    forehead, chin = lm[10], lm[152]
    l_outer, l_inner = lm[33], lm[133]
    r_inner, r_outer = lm[362], lm[263]
    l_top, l_bot = lm[159], lm[145]
    r_top, r_bot = lm[386], lm[374]
    m_top, m_bot = lm[13], lm[14]
    m_left, m_right = lm[61], lm[291]
    brow_l, brow_r = lm[105], lm[334]

    face_w = max(dist(left_cheek, right_cheek), 1e-4)
    face_h = max(dist(forehead, chin), 1e-4)

    # Head Pose X / Y / Z (3D transform matrix + 6-point solvePnP + landmark fallback)
    mid_x = 0.5 * (left_cheek.x + right_cheek.x)
    mid_y = 0.5 * (forehead.y + chin.y)
    yaw = _clamp(((nose.x - mid_x) / (face_w * 0.28)) * 30.0, -30.0, 30.0)
    pitch = _clamp(((mid_y - nose.y) / (face_h * 0.22)) * 30.0, -30.0, 30.0)
    roll_rad = math.atan2(r_outer.y - l_outer.y, r_outer.x - l_outer.x)
    roll = _clamp(-math.degrees(roll_rad) * 1.35, -30.0, 30.0)

    has_3d_pose = False
    if transform_matrix is not None:
        try:
            m = transform_matrix
            r00, r10, r20 = float(m[0][0]), float(m[1][0]), float(m[2][0])
            r21, r22 = float(m[2][1]), float(m[2][2])
            sy = math.hypot(r00, r10)
            if sy > 1e-5:
                m_pitch = math.degrees(math.atan2(r21, r22))
                m_yaw = math.degrees(math.atan2(-r20, sy))
                m_roll = math.degrees(math.atan2(r10, r00))
                yaw = _clamp(0.78 * _clamp(-m_yaw * 1.15, -32.0, 32.0) + 0.22 * yaw, -32.0, 32.0)
                pitch = _clamp(0.78 * _clamp(-m_pitch * 1.15, -28.0, 28.0) + 0.22 * pitch, -28.0, 28.0)
                roll = _clamp(0.65 * _clamp(m_roll * 1.15, -30.0, 30.0) + 0.35 * roll, -30.0, 30.0)
                has_3d_pose = True
        except Exception:
            pass

    if not has_3d_pose:
        pnp_pose = _solve_pnp_head_pose(lm)
        if pnp_pose is not None:
            p_yaw, p_pitch, p_roll = pnp_pose
            yaw = _clamp(0.70 * p_yaw + 0.30 * yaw, -32.0, 32.0)
            pitch = _clamp(0.65 * p_pitch + 0.35 * pitch, -28.0, 28.0)
            roll = _clamp(0.55 * p_roll + 0.45 * roll, -30.0, 30.0)

    # Eye Openness (EAR with subtle downward-pitch compensation so looking down never falsely blinks!)
    ear_l = dist(l_top, l_bot) / max(dist(l_outer, l_inner), 1e-4)
    ear_r = dist(r_top, r_bot) / max(dist(r_outer, r_inner), 1e-4)
    pitch_eye_boost = max(0.0, -pitch / 30.0) * 0.032
    eye_l = _clamp(((ear_l + pitch_eye_boost) - 0.145) / 0.175, 0.0, 1.15)
    eye_r = _clamp(((ear_r + pitch_eye_boost) - 0.145) / 0.175, 0.0, 1.15)

    # Mouth Open, Smile, and VBridger MouthX / Pucker / CheekPuff + Vowel Geometry
    lip_h = dist(m_top, m_bot)
    lip_w = max(dist(m_left, m_right), 1e-4)
    lip_aspect = lip_h / lip_w
    lip_ratio = lip_h / max(face_h, 1e-4)
    lm_open_norm = _clamp((lip_ratio - 0.008) / 0.082, 0.0, 1.0)
    mouth_open = _clamp(lm_open_norm ** 0.76, 0.0, 1.0) if lm_open_norm > 0.01 else 0.0
    mouth_w = lip_w / face_w
    smile = _clamp((mouth_w - 0.31) / 0.13, 0.0, 1.0)
    mouth_form = _clamp(0.10 + (mouth_w - 0.31) / 0.12, -1.0, 1.0)
    mouth_cx = 0.5 * (m_left.x + m_right.x)
    mouth_x = _clamp((mouth_cx - nose.x) / max(face_w * 0.12, 1e-4), -1.0, 1.0)
    mouth_pucker = _clamp((0.30 - mouth_w) / 0.10, 0.0, 1.0)
    cheek_puff = 0.0

    # Landmark-based vowel feature baseline (anatomical 0..1 scale so I vs E and U vs O stay razor-sharp!)
    lm_v_open = _clamp((lip_ratio - 0.012) / 0.145, 0.0, 1.0)
    v_width = _clamp((mouth_w - 0.25) / 0.23, 0.0, 1.0)
    v_open = lm_v_open
    v_pucker = _clamp((0.33 - mouth_w) / 0.10, 0.0, 1.0) * _clamp(1.0 - (lm_v_open - 0.45) / 0.35, 0.2, 1.0)
    v_funnel = _clamp((0.36 - mouth_w) / 0.11, 0.0, 1.0) * _clamp((lip_aspect - 0.42) / 0.30, 0.0, 1.0)
    v_stretch = _clamp((mouth_w - 0.36) / 0.12, 0.0, 1.0)

    # Eyebrow height
    brow_dist = 0.5 * (dist(brow_l, l_top) + dist(brow_r, r_top)) / face_h
    brow_y = _clamp((brow_dist - 0.085) / 0.04, -1.0, 1.0)

    # Iris gaze (if refined iris landmarks present: 468, 473)
    gaze_x, gaze_y = yaw / 30.0, pitch / 30.0
    if len(lm) > 474:
        li = lm[468]
        ri = lm[473]
        l_cx = 0.5 * (l_outer.x + l_inner.x)
        l_cy = 0.5 * (l_top.y + l_bot.y)
        r_cx = 0.5 * (r_outer.x + r_inner.x)
        r_cy = 0.5 * (r_top.y + r_bot.y)
        gx_l = (li.x - l_cx) / max(dist(l_outer, l_inner) * 0.25, 1e-4)
        gx_r = (ri.x - r_cx) / max(dist(r_outer, r_inner) * 0.25, 1e-4)
        gy_l = (l_cy - li.y) / max(dist(l_outer, l_inner) * 0.18, 1e-4)
        gy_r = (r_cy - ri.y) / max(dist(r_outer, r_inner) * 0.18, 1e-4)
        gaze_x = _clamp(0.5 * (gx_l + gx_r), -1.0, 1.0)
        gaze_y = _clamp(0.5 * (gy_l + gy_r), -1.0, 1.0)

    # Enhance with native 52 ARKit blendshapes when available (MediaPipe Tasks)
    if blendshapes:
        bs = blendshapes
        # Frame is horizontally mirrored -> MediaPipe anatomical Right is image-left (eyeL on avatar)
        blink_l = bs.get("eyeBlinkRight", 0.0)
        blink_r = bs.get("eyeBlinkLeft", 0.0)
        wide_l = bs.get("eyeWideRight", 0.0)
        wide_r = bs.get("eyeWideLeft", 0.0)
        eye_l = _clamp(0.75 * (1.0 - blink_l * 1.25 + wide_l * 0.20) + 0.25 * eye_l, 0.0, 1.15)
        eye_r = _clamp(0.75 * (1.0 - blink_r * 1.25 + wide_r * 0.20) + 0.25 * eye_r, 0.0, 1.15)

        jaw_open = bs.get("jawOpen", 0.0)
        mouth_close = bs.get("mouthClose", 0.0)
        close_sup = mouth_close * 0.55 if lip_ratio < 0.014 else mouth_close * 0.15
        jaw_norm = _clamp((jaw_open - close_sup - 0.030) / 0.44, 0.0, 1.0)
        fused_open = _clamp(max(jaw_norm * 0.92 + lm_open_norm * 0.18, lm_open_norm * 0.92), 0.0, 1.0)
        mouth_open = _clamp(fused_open ** 0.76, 0.0, 1.0) if fused_open > 0.01 else 0.0

        bs_smile = 0.5 * (bs.get("mouthSmileLeft", 0.0) + bs.get("mouthSmileRight", 0.0))
        bs_stretch = 0.5 * (bs.get("mouthStretchLeft", 0.0) + bs.get("mouthStretchRight", 0.0))
        bs_frown = 0.5 * (bs.get("mouthFrownLeft", 0.0) + bs.get("mouthFrownRight", 0.0))
        bs_funnel = _clamp(bs.get("mouthFunnel", 0.0) * 1.35, 0.0, 1.0)
        bs_pucker = _clamp(bs.get("mouthPucker", 0.0) * 1.35, 0.0, 1.0)
        smile = _clamp(max(bs_smile * 1.35, smile * 0.65), 0.0, 1.0)
        mouth_form = _clamp(0.10 + (bs_smile - bs_frown) * 1.25 + (mouth_form - 0.10) * 0.25, -1.0, 1.0)

        mouth_pucker = _clamp(max(bs_pucker, mouth_pucker * 0.5), 0.0, 1.0)
        cheek_puff = _clamp(bs.get("cheekPuff", 0.0) * 1.45, 0.0, 1.0)
        bs_mx = bs.get("mouthLeft", 0.0) - bs.get("mouthRight", 0.0)
        mouth_x = _clamp(bs_mx * 1.55 + mouth_x * 0.3, -1.0, 1.0)

        # Fuse ARKit blendshapes with inner-lip geometry for crisp A / I / U / E / O tracking
        v_open = _clamp(0.65 * _clamp(jaw_open - close_sup * 0.5, 0.0, 1.0) + 0.35 * lm_v_open, 0.0, 1.0)
        v_pucker = _clamp(max(bs_pucker, v_pucker * 0.55), 0.0, 1.0)
        v_funnel = _clamp(max(bs_funnel, v_funnel * 0.65), 0.0, 1.0)
        v_stretch = _clamp(max(bs_stretch * 1.25, bs_smile * 1.10, v_stretch * 0.65), 0.0, 1.0)
        v_width = _clamp(
            v_width + (max(bs_stretch, bs_smile) - max(bs_pucker, bs_funnel * 0.7)) * 0.25,
            0.0,
            1.0,
        )

        brow_up = (
            bs.get("browInnerUp", 0.0) * 0.6
            + 0.2 * (bs.get("browOuterUpLeft", 0.0) + bs.get("browOuterUpRight", 0.0))
        )
        brow_dn = 0.5 * (bs.get("browDownLeft", 0.0) + bs.get("browDownRight", 0.0))
        brow_y = _clamp((brow_up - brow_dn) * 1.45, -1.0, 1.0)

        look_x = 0.5 * (
            (bs.get("eyeLookInRight", 0.0) - bs.get("eyeLookOutRight", 0.0))
            + (bs.get("eyeLookOutLeft", 0.0) - bs.get("eyeLookInLeft", 0.0))
        )
        look_y = 0.5 * (
            (bs.get("eyeLookUpLeft", 0.0) + bs.get("eyeLookUpRight", 0.0))
            - (bs.get("eyeLookDownLeft", 0.0) + bs.get("eyeLookDownRight", 0.0))
        )
        if abs(look_x) > 0.02 or abs(look_y) > 0.02:
            gaze_x = _clamp(0.6 * look_x * 1.4 + 0.4 * gaze_x, -1.0, 1.0)
            gaze_y = _clamp(0.6 * look_y * 1.4 + 0.4 * gaze_y, -1.0, 1.0)

    vowels = _classify_vowels(
        open_amt=v_open,
        width_amt=v_width,
        aspect=lip_aspect,
        pucker=v_pucker,
        funnel=v_funnel,
        stretch=v_stretch,
    )

    return {
        "angleX": yaw,
        "angleY": pitch,
        "angleZ": roll,
        "eyeL": eye_l,
        "eyeR": eye_r,
        "smile": smile,
        "gazeX": gaze_x,
        "gazeY": gaze_y,
        "mouthOpen": mouth_open,
        "mouthForm": mouth_form,
        "mouthX": mouth_x,
        "mouthPucker": mouth_pucker,
        "cheekPuff": cheek_puff,
        "browY": brow_y,
        "headPosX": _clamp((mid_x - 0.5) * 2.0, -1.0, 1.0),
        "headPosY": _clamp((0.5 - mid_y) * 2.0, -1.0, 1.0),
        "headScale": face_w,
        "vowelA": vowels["vowelA"],
        "vowelI": vowels["vowelI"],
        "vowelU": vowels["vowelU"],
        "vowelE": vowels["vowelE"],
        "vowelO": vowels["vowelO"],
        "activeVowel": vowels["activeVowel"],
    }


def probe_available_backends() -> list[str]:
    """Return list of installed tracking backends without starting a webcam."""
    backends: list[str] = []
    try:
        from mediapipe.tasks.python import vision  # type: ignore
        if hasattr(vision, "FaceLandmarker"):
            backends.append("mediapipe_tasks")
    except Exception:
        pass
    try:
        import mediapipe as mp
        if hasattr(mp, "solutions") and hasattr(mp.solutions, "face_mesh"):
            backends.append("mediapipe_solutions")
    except Exception:
        pass
    try:
        import cv2
        hc = getattr(getattr(cv2, "data", None), "haarcascades", "")
        if hc and os.path.exists(os.path.join(hc, "haarcascade_frontalface_default.xml")):
            backends.append("opencv_haar")
    except Exception:
        pass
    return backends


class FaceTrackingEngine:
    """
    Multi-backend face tracker supporting:
      1. MediaPipe Tasks FaceLandmarker (Python 3.12 + MediaPipe 1.x/0.10.x, 478 landmarks + 52 blendshapes)
      2. Legacy MediaPipe Solutions FaceMesh (MediaPipe <= 0.10.20)
      3. OpenCV Haar Cascade + Eye/Mouth Contrast Tracker (100% offline zero-model fallback)
    """

    def __init__(self, preferred_backend: str = "auto", auto_download: bool = True):
        self.preferred_backend = preferred_backend
        self.auto_download = auto_download
        self.backend_name: str = "uninitialized"
        self.init_notes: list[str] = []
        self._mp = None
        self._cv2 = None
        self._landmarker = None
        self._face_mesh = None
        self._face_cascade = None
        self._face_cascade_alt = None
        self._eye_cascade = None
        self._smile_cascade = None
        self._last_ts_ms = 0
        self._calibrated = False
        self._baseline: dict[str, float] | None = None
        self._cal_samples = 0
        self._filters: dict[str, _OneEuroFilter] = self._make_filters()
        self._last_landmarks: Any = None
        self._smooth_box: tuple[float, float, float, float] | None = None
        self._haar_eye_smooth = [1.0, 1.0]
        self._haar_mouth_base: float | None = None
        self._haar_eye_base: float | None = None
        self._init_backend()

    @staticmethod
    def _make_filters() -> dict[str, _OneEuroFilter]:
        # Snappy minimal anti-jitter server pre-filters so client-side Smoothing slider
        # is the single master response control (no double-lag!).
        return {
            "angleX": _OneEuroFilter(min_cutoff=4.20, beta=0.55),
            "angleY": _OneEuroFilter(min_cutoff=4.20, beta=0.55),
            "angleZ": _OneEuroFilter(min_cutoff=3.80, beta=0.45),
            "bodyX": _OneEuroFilter(min_cutoff=3.00, beta=0.35),
            "bodyY": _OneEuroFilter(min_cutoff=3.00, beta=0.35),
            "bodyZ": _OneEuroFilter(min_cutoff=3.00, beta=0.35),
            "eyeL": _OneEuroFilter(min_cutoff=10.00, beta=1.80),
            "eyeR": _OneEuroFilter(min_cutoff=10.00, beta=1.80),
            "gazeX": _OneEuroFilter(min_cutoff=5.00, beta=0.70),
            "gazeY": _OneEuroFilter(min_cutoff=5.00, beta=0.70),
            "mouthOpen": _OneEuroFilter(min_cutoff=12.00, beta=2.00),
            "mouthForm": _OneEuroFilter(min_cutoff=8.00, beta=1.30),
            "mouthX": _OneEuroFilter(min_cutoff=8.00, beta=1.30),
            "mouthPucker": _OneEuroFilter(min_cutoff=8.50, beta=1.40),
            "cheekPuff": _OneEuroFilter(min_cutoff=8.00, beta=1.30),
            "smile": _OneEuroFilter(min_cutoff=7.50, beta=1.10),
            "browY": _OneEuroFilter(min_cutoff=5.00, beta=0.70),
            "vowelA": _OneEuroFilter(min_cutoff=9.00, beta=1.50),
            "vowelI": _OneEuroFilter(min_cutoff=9.00, beta=1.50),
            "vowelU": _OneEuroFilter(min_cutoff=9.00, beta=1.50),
            "vowelE": _OneEuroFilter(min_cutoff=9.00, beta=1.50),
            "vowelO": _OneEuroFilter(min_cutoff=9.00, beta=1.50),
        }

    def _init_backend(self) -> None:
        import cv2
        self._cv2 = cv2

        order: list[str]
        if self.preferred_backend == "mediapipe":
            order = ["mediapipe_tasks", "mediapipe_solutions", "opencv_haar"]
        elif self.preferred_backend == "opencv":
            order = ["opencv_haar"]
        else:
            order = ["mediapipe_tasks", "mediapipe_solutions", "opencv_haar"]

        for candidate in order:
            if candidate == "mediapipe_tasks" and self._try_init_mp_tasks():
                self.backend_name = "mediapipe_tasks"
                return
            if candidate == "mediapipe_solutions" and self._try_init_mp_solutions():
                self.backend_name = "mediapipe_solutions"
                return
            if candidate == "opencv_haar" and self._try_init_opencv_haar():
                self.backend_name = "opencv_haar"
                return

        raise RuntimeError(
            "No usable face tracking backend could be initialized: " + "; ".join(self.init_notes)
        )

    def _try_init_mp_tasks(self) -> bool:
        try:
            import mediapipe as mp
            from mediapipe.tasks.python import BaseOptions, vision

            model_path = _ensure_face_landmarker_model(auto_download=self.auto_download)
            if model_path is None:
                self.init_notes.append("mediapipe_tasks: face_landmarker.task unavailable")
                return False

            options = vision.FaceLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=str(model_path)),
                running_mode=vision.RunningMode.VIDEO,
                num_faces=1,
                min_face_detection_confidence=0.45,
                min_face_presence_confidence=0.45,
                min_tracking_confidence=0.45,
                output_face_blendshapes=True,
                output_facial_transformation_matrixes=True,
            )
            self._landmarker = vision.FaceLandmarker.create_from_options(options)
            self._mp = mp
            return True
        except Exception as exc:
            self.init_notes.append(f"mediapipe_tasks failed: {exc}")
            return False

    def _try_init_mp_solutions(self) -> bool:
        try:
            import mediapipe as mp
            if not (hasattr(mp, "solutions") and hasattr(mp.solutions, "face_mesh")):
                self.init_notes.append("mediapipe_solutions: mp.solutions not present")
                return False
            self._face_mesh = mp.solutions.face_mesh.FaceMesh(
                max_num_faces=1,
                refine_landmarks=True,
                min_detection_confidence=0.5,
                min_tracking_confidence=0.5,
            )
            self._mp = mp
            return True
        except Exception as exc:
            self.init_notes.append(f"mediapipe_solutions failed: {exc}")
            return False

    def _try_init_opencv_haar(self) -> bool:
        try:
            cv2 = self._cv2
            hc = getattr(getattr(cv2, "data", None), "haarcascades", "")
            if not hc:
                self.init_notes.append("opencv_haar: cv2.data.haarcascades missing")
                return False
            p_alt = os.path.join(hc, "haarcascade_frontalface_alt2.xml")
            p_def = os.path.join(hc, "haarcascade_frontalface_default.xml")
            p_eye = os.path.join(hc, "haarcascade_eye.xml")
            p_smile = os.path.join(hc, "haarcascade_smile.xml")

            c_alt = cv2.CascadeClassifier(p_alt) if os.path.exists(p_alt) else None
            c_def = cv2.CascadeClassifier(p_def) if os.path.exists(p_def) else None
            if (c_alt is None or c_alt.empty()) and (c_def is None or c_def.empty()):
                self.init_notes.append("opencv_haar: failed to load frontalface cascades")
                return False

            self._face_cascade_alt = c_alt if (c_alt is not None and not c_alt.empty()) else None
            self._face_cascade = c_def if (c_def is not None and not c_def.empty()) else self._face_cascade_alt
            eye_c = cv2.CascadeClassifier(p_eye) if os.path.exists(p_eye) else None
            smile_c = cv2.CascadeClassifier(p_smile) if os.path.exists(p_smile) else None
            self._eye_cascade = eye_c if (eye_c is not None and not eye_c.empty()) else None
            self._smile_cascade = smile_c if (smile_c is not None and not smile_c.empty()) else None
            return True
        except Exception as exc:
            self.init_notes.append(f"opencv_haar failed: {exc}")
            return False

    def request_calibrate(self) -> None:
        self._baseline = None
        self._cal_samples = 0
        self._calibrated = False
        self._haar_mouth_base = None
        self._haar_eye_base = None
        for flt in self._filters.values():
            flt.reset()

    def _apply_calibration(self, raw: dict[str, Any], ts_sec: float) -> dict[str, Any]:
        hpx = float(raw.get("headPosX", 0.0))
        hpy = float(raw.get("headPosY", 0.0))
        hsc = float(raw.get("headScale", 0.35))
        if self._baseline is None:
            self._baseline = {
                "angleX": float(raw["angleX"]),
                "angleY": float(raw["angleY"]),
                "angleZ": float(raw["angleZ"]),
                "browY": float(raw.get("browY", 0.0)),
                "mouthOpen": min(float(raw.get("mouthOpen", 0.0)), 0.14),
                "headPosX": hpx,
                "headPosY": hpy,
                "headScale": max(hsc, 0.12),
            }
            self._cal_samples = 1
            self._calibrated = True
        elif self._cal_samples < 12:
            # Smoothly average first 12 neutral frames for rock-solid baseline
            b = self._baseline
            w = 1.0 / float(self._cal_samples + 1)
            b["angleX"] = _lerp(b["angleX"], float(raw["angleX"]), w)
            b["angleY"] = _lerp(b["angleY"], float(raw["angleY"]), w)
            b["angleZ"] = _lerp(b["angleZ"], float(raw["angleZ"]), w)
            b["browY"] = _lerp(b["browY"], float(raw.get("browY", 0.0)), w)
            b["mouthOpen"] = min(b["mouthOpen"], float(raw.get("mouthOpen", 0.0)))
            b["headPosX"] = _lerp(b["headPosX"], hpx, w)
            b["headPosY"] = _lerp(b["headPosY"], hpy, w)
            b["headScale"] = _lerp(b["headScale"], max(hsc, 0.12), w)
            self._cal_samples += 1

        b = self._baseline
        out = dict(raw)
        cal_x = _clamp(float(raw["angleX"]) - b["angleX"], -32.0, 32.0)
        cal_y = _clamp(float(raw["angleY"]) - b["angleY"], -28.0, 28.0)
        cal_z = _clamp(float(raw["angleZ"]) - b["angleZ"], -30.0, 30.0)
        cal_brow = _clamp(float(raw.get("browY", 0.0)) - b["browY"] * 0.65, -1.0, 1.0)
        raw_mo = float(raw.get("mouthOpen", 0.0))
        base_mo = b["mouthOpen"]
        cal_mo = _clamp((raw_mo - base_mo * 0.75) / max(1.0 - base_mo * 0.75, 0.65), 0.0, 1.0) if raw_mo > 0.03 else 0.0
        # 3D body sway + lean from calibrated head translation
        dx_body = _clamp((hpx - b["headPosX"]) * 14.0 + cal_x * 0.24, -10.0, 10.0)
        dy_body = _clamp((hpy - b["headPosY"]) * 10.0 + cal_y * 0.15, -10.0, 10.0)
        dz_body = _clamp(cal_z * 0.26 - (hpx - b["headPosX"]) * 6.0, -10.0, 10.0)

        out["angleX"] = self._filters["angleX"].filter(cal_x, ts_sec)
        out["angleY"] = self._filters["angleY"].filter(cal_y, ts_sec)
        out["angleZ"] = self._filters["angleZ"].filter(cal_z, ts_sec)
        out["bodyX"] = self._filters["bodyX"].filter(dx_body, ts_sec)
        out["bodyY"] = self._filters["bodyY"].filter(dy_body, ts_sec)
        out["bodyZ"] = self._filters["bodyZ"].filter(dz_body, ts_sec)
        out["eyeL"] = _clamp(self._filters["eyeL"].filter(float(raw["eyeL"]), ts_sec), 0.0, 1.15)
        out["eyeR"] = _clamp(self._filters["eyeR"].filter(float(raw["eyeR"]), ts_sec), 0.0, 1.15)
        out["gazeX"] = _clamp(self._filters["gazeX"].filter(float(raw["gazeX"]), ts_sec), -1.0, 1.0)
        out["gazeY"] = _clamp(self._filters["gazeY"].filter(float(raw["gazeY"]), ts_sec), -1.0, 1.0)
        out["mouthOpen"] = _clamp(self._filters["mouthOpen"].filter(cal_mo, ts_sec), 0.0, 1.0)
        out["mouthForm"] = _clamp(self._filters["mouthForm"].filter(float(raw["mouthForm"]), ts_sec), -1.0, 1.0)
        out["mouthX"] = _clamp(self._filters["mouthX"].filter(float(raw["mouthX"]), ts_sec), -1.0, 1.0)
        out["mouthPucker"] = _clamp(self._filters["mouthPucker"].filter(float(raw["mouthPucker"]), ts_sec), 0.0, 1.0)
        out["cheekPuff"] = _clamp(self._filters["cheekPuff"].filter(float(raw["cheekPuff"]), ts_sec), 0.0, 1.0)
        out["smile"] = _clamp(self._filters["smile"].filter(float(raw["smile"]), ts_sec), 0.0, 1.0)
        out["browY"] = _clamp(self._filters["browY"].filter(cal_brow, ts_sec), -1.0, 1.0)
        for vk in ("vowelA", "vowelI", "vowelU", "vowelE", "vowelO"):
            out[vk] = _clamp(self._filters[vk].filter(float(raw.get(vk, 0.0)), ts_sec), 0.0, 1.0)
        best_v = max(("A", "I", "U", "E", "O"), key=lambda ch: out[f"vowel{ch}"])
        out["activeVowel"] = best_v if out[f"vowel{best_v}"] >= 0.18 else ""
        return out

    def render_debug_preview(self, bgr_frame: Any, result: dict[str, Any]) -> bytes | None:
        """Render a compact 320x240 JPEG preview with live face-tracking HUD overlay for Studio PiP."""
        try:
            cv2 = self._cv2
            small = cv2.resize(bgr_frame, (320, 240), interpolation=cv2.INTER_AREA)
            h, w = small.shape[:2]
            lm = self._last_landmarks
            if result.get("detected") and lm is not None and len(lm) > 460:
                # Draw subtle facial contour, eyes, iris dots & mouth outline
                for idx in (10, 152, 234, 454, 1, 33, 133, 362, 263, 159, 145, 386, 374, 61, 291, 13, 14):
                    pt = lm[idx]
                    cv2.circle(small, (int(pt.x * w), int(pt.y * h)), 2, (238, 211, 34), -1, cv2.LINE_AA)
                if len(lm) > 474:
                    for idx in (468, 473):
                        pt = lm[idx]
                        cv2.circle(small, (int(pt.x * w), int(pt.y * h)), 3, (182, 114, 244), -1, cv2.LINE_AA)
                # Eye-to-eye roll line
                p_l = (int(lm[33].x * w), int(lm[33].y * h))
                p_r = (int(lm[263].x * w), int(lm[263].y * h))
                cv2.line(small, p_l, p_r, (238, 211, 34), 1, cv2.LINE_AA)
            ok, enc = cv2.imencode(".jpg", small, [int(cv2.IMWRITE_JPEG_QUALITY), 72])
            return bytes(enc) if ok else None
        except Exception:
            return None

    def process_frame(self, bgr_frame: Any, timestamp_ms: int | None = None) -> dict[str, Any]:
        """Process a single BGR frame (already mirrored if desired) and return VTuber tracking dict."""
        cv2 = self._cv2
        if timestamp_ms is None:
            timestamp_ms = int(time.monotonic() * 1000)
        if timestamp_ms <= self._last_ts_ms:
            timestamp_ms = self._last_ts_ms + 1
        self._last_ts_ms = timestamp_ms

        raw: dict[str, Any] | None = None
        has_blink = True
        self._last_landmarks = None

        if self.backend_name == "mediapipe_tasks" and self._landmarker is not None:
            rgb = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)
            mp_img = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
            res = self._landmarker.detect_for_video(mp_img, timestamp_ms)
            if res.face_landmarks:
                lm = res.face_landmarks[0]
                self._last_landmarks = lm
                bs_map = None
                if res.face_blendshapes:
                    bs_map = {c.category_name: float(c.score) for c in res.face_blendshapes[0]}
                tmat = res.facial_transformation_matrixes[0] if res.facial_transformation_matrixes else None
                raw = _extract_params_from_468_landmarks(lm, blendshapes=bs_map, transform_matrix=tmat)

        elif self.backend_name == "mediapipe_solutions" and self._face_mesh is not None:
            rgb = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)
            res = self._face_mesh.process(rgb)
            if res.multi_face_landmarks:
                self._last_landmarks = res.multi_face_landmarks[0].landmark
                raw = _extract_params_from_468_landmarks(self._last_landmarks)

        elif self.backend_name == "opencv_haar":
            raw = self._process_opencv_haar(bgr_frame)

        if raw is None:
            return {
                "detected": False,
                "backend": self.backend_name,
                "calibrated": self._calibrated,
                "hasBlink": has_blink,
                "vowelA": 0.0,
                "vowelI": 0.0,
                "vowelU": 0.0,
                "vowelE": 0.0,
                "vowelO": 0.0,
                "activeVowel": "",
            }

        cal = self._apply_calibration(raw, timestamp_ms * 0.001)
        return {
            "detected": True,
            "backend": self.backend_name,
            "calibrated": self._calibrated,
            "hasBlink": has_blink,
            "angleX": round(cal["angleX"], 2),
            "angleY": round(cal["angleY"], 2),
            "angleZ": round(cal["angleZ"], 2),
            "bodyX": round(cal.get("bodyX", cal["angleX"] * 0.28), 2),
            "bodyY": round(cal.get("bodyY", cal["angleY"] * 0.16), 2),
            "bodyZ": round(cal.get("bodyZ", cal["angleZ"] * 0.25), 2),
            "eyeL": round(cal["eyeL"], 3),
            "eyeR": round(cal["eyeR"], 3),
            "smile": round(cal["smile"], 3),
            "gazeX": round(cal["gazeX"], 3),
            "gazeY": round(cal["gazeY"], 3),
            "mouthOpen": round(cal["mouthOpen"], 3),
            "mouthForm": round(cal["mouthForm"], 3),
            "mouthX": round(cal["mouthX"], 3),
            "mouthPucker": round(cal["mouthPucker"], 3),
            "cheekPuff": round(cal["cheekPuff"], 3),
            "browY": round(cal["browY"], 3),
            "vowelA": round(float(cal.get("vowelA", 0.0)), 3),
            "vowelI": round(float(cal.get("vowelI", 0.0)), 3),
            "vowelU": round(float(cal.get("vowelU", 0.0)), 3),
            "vowelE": round(float(cal.get("vowelE", 0.0)), 3),
            "vowelO": round(float(cal.get("vowelO", 0.0)), 3),
            "activeVowel": str(cal.get("activeVowel", "")),
        }

    def _process_opencv_haar(self, bgr_frame: Any) -> dict[str, Any] | None:
        cv2 = self._cv2
        h, w = bgr_frame.shape[:2]
        gray = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.equalizeHist(gray)

        min_face = max(36, int(min(w, h) * 0.14))
        faces = ()
        if self._face_cascade_alt is not None:
            faces = self._face_cascade_alt.detectMultiScale(
                gray, scaleFactor=1.12, minNeighbors=4, minSize=(min_face, min_face)
            )
        if len(faces) == 0 and self._face_cascade is not None:
            faces = self._face_cascade.detectMultiScale(
                gray, scaleFactor=1.12, minNeighbors=4, minSize=(min_face, min_face)
            )
        if len(faces) == 0:
            return None

        # Choose face closest to previous smoothed box (or largest if none)
        if self._smooth_box is not None:
            px, py, pw, ph = self._smooth_box
            pcx, pcy = px + pw * 0.5, py + ph * 0.5
            fx, fy, fw, fh = min(
                faces,
                key=lambda b: math.hypot((b[0] + b[2] * 0.5) - pcx, (b[1] + b[3] * 0.5) - pcy)
                - b[2] * 0.15,
            )
            sx = _lerp(px, float(fx), 0.45)
            sy = _lerp(py, float(fy), 0.45)
            sw = _lerp(pw, float(fw), 0.35)
            sh = _lerp(ph, float(fh), 0.35)
            self._smooth_box = (sx, sy, sw, sh)
        else:
            fx, fy, fw, fh = max(faces, key=lambda b: int(b[2]) * int(b[3]))
            self._smooth_box = (float(fx), float(fy), float(fw), float(fh))

        sx, sy, sw, sh = self._smooth_box
        cx = sx + sw * 0.5
        cy = sy + sh * 0.5
        nx = _clamp((cx - w * 0.5) / max(w * 0.24, 1.0), -1.0, 1.0)
        ny = _clamp((h * 0.5 - cy) / max(h * 0.22, 1.0), -1.0, 1.0)
        yaw = nx * 28.0
        pitch = ny * 22.0
        roll = -nx * 8.5

        x0, y0 = max(0, int(sx)), max(0, int(sy))
        x1, y1 = min(w, int(sx + sw)), min(h, int(sy + sh))
        roi = gray[y0:y1, x0:x1]
        rh, rw = roi.shape[:2]

        # Eye pair detection for roll + blinks
        eye_l, eye_r = 1.0, 1.0
        if self._eye_cascade is not None and rh > 32 and rw > 32:
            upper = roi[int(rh * 0.12):int(rh * 0.55), :]
            eyes = self._eye_cascade.detectMultiScale(
                upper, scaleFactor=1.1, minNeighbors=3, minSize=(max(12, rw // 9), max(10, rh // 12))
            )
            left_eyes = [e for e in eyes if (e[0] + e[2] * 0.5) < rw * 0.5]
            right_eyes = [e for e in eyes if (e[0] + e[2] * 0.5) >= rw * 0.5]
            if left_eyes and right_eyes:
                le = max(left_eyes, key=lambda e: int(e[2]) * int(e[3]))
                re = max(right_eyes, key=lambda e: int(e[2]) * int(e[3]))
                lcx, lcy = le[0] + le[2] * 0.5, le[1] + le[3] * 0.5
                rcx, rcy = re[0] + re[2] * 0.5, re[1] + re[3] * 0.5
                if (rcx - lcx) > rw * 0.18:
                    roll = _clamp(-math.degrees(math.atan2(rcy - lcy, rcx - lcx)) * 1.25, -30.0, 30.0)

            # Luminance-contrast eye openness combined with Haar detection
            raw_l = 1.0 if left_eyes else 0.18
            raw_r = 1.0 if right_eyes else 0.18
            self._haar_eye_smooth[0] = _lerp(self._haar_eye_smooth[0], raw_l, 0.5)
            self._haar_eye_smooth[1] = _lerp(self._haar_eye_smooth[1], raw_r, 0.5)
            eye_l, eye_r = self._haar_eye_smooth[0], self._haar_eye_smooth[1]

        # Mouth open & A/I/U/E/O aperture geometry from dark mouth cavity relative to mid-cheek luminance
        mouth_open = 0.0
        smile = 0.15
        mouth_pucker = 0.0
        vowels: dict[str, Any] = {
            "vowelA": 0.0,
            "vowelI": 0.0,
            "vowelU": 0.0,
            "vowelE": 0.0,
            "vowelO": 0.0,
            "activeVowel": "",
        }
        if rh > 32 and rw > 32:
            import numpy as np

            cheek_band = roi[int(rh * 0.45):int(rh * 0.62), int(rw * 0.22):int(rw * 0.78)]
            mouth_roi = roi[int(rh * 0.65):int(rh * 0.90), int(rw * 0.24):int(rw * 0.76)]
            m_w_norm = 0.50
            m_h_norm = 0.0
            m_aspect = 0.15
            has_cavity = False

            if self._smile_cascade is not None:
                lower = roi[int(rh * 0.55):, :]
                smiles = self._smile_cascade.detectMultiScale(
                    lower, scaleFactor=1.4, minNeighbors=12, minSize=(max(18, rw // 5), max(12, rh // 10))
                )
                smile = 0.78 if len(smiles) > 0 else 0.15

            if cheek_band.size > 0 and mouth_roi.size > 0:
                cheek_mean = float(cheek_band.mean())
                mouth_dark = float(mouth_roi.mean())
                contrast = _clamp((cheek_mean - mouth_dark) / max(cheek_mean, 40.0), 0.0, 1.0)
                if self._haar_mouth_base is None:
                    self._haar_mouth_base = contrast
                else:
                    self._haar_mouth_base = _lerp(
                        self._haar_mouth_base, min(self._haar_mouth_base, contrast), 0.03
                    )
                rel_open = _clamp((contrast - self._haar_mouth_base - 0.035) * 4.2, 0.0, 1.0)

                # Measure dark mouth cavity bounding span for A/I/U/E/O shape classification
                dark_thr = cheek_mean - max(18.0, cheek_mean * 0.18)
                ys, xs = np.where(mouth_roi < dark_thr)
                cavity_open = 0.0
                if xs.size >= 6:
                    has_cavity = True
                    x_lo, x_hi = float(np.percentile(xs, 10)), float(np.percentile(xs, 90))
                    y_lo, y_hi = float(np.percentile(ys, 10)), float(np.percentile(ys, 90))
                    cav_w = max(1.0, x_hi - x_lo)
                    cav_h = max(1.0, y_hi - y_lo)
                    m_w_norm = _clamp(cav_w / max(float(mouth_roi.shape[1]), 1.0), 0.0, 1.0)
                    m_h_norm = _clamp(cav_h / max(float(mouth_roi.shape[0]), 1.0), 0.0, 1.0)
                    m_aspect = _clamp(cav_h / cav_w, 0.0, 1.3)
                    dark_ratio = float(xs.size) / float(mouth_roi.size)
                    cavity_open = (
                        _clamp((m_h_norm - 0.10) / 0.50, 0.0, 1.0)
                        * _clamp((dark_ratio - 0.012) / 0.055, 0.0, 1.0)
                    )
                mouth_open = _clamp(max(rel_open, cavity_open), 0.0, 1.0)

                if has_cavity and mouth_open > 0.05:
                    h_width = _clamp(
                        max(_clamp((m_w_norm - 0.16) / 0.56, 0.0, 1.0), smile * 0.85),
                        0.0,
                        1.0,
                    )
                    h_pucker = (
                        _clamp((0.36 - m_w_norm) / 0.20, 0.0, 1.0)
                        * _clamp(1.0 - (mouth_open - 0.42) / 0.35, 0.15, 1.0)
                    )
                    h_funnel = (
                        _clamp((0.42 - m_w_norm) / 0.22, 0.0, 1.0)
                        * _clamp((m_aspect - 0.52) / 0.32, 0.0, 1.0)
                    )
                    h_stretch = _clamp(max(smile * 0.80, (m_w_norm - 0.52) / 0.22), 0.0, 1.0)
                    mouth_pucker = h_pucker
                    vowels = _classify_vowels(
                        open_amt=mouth_open,
                        width_amt=h_width,
                        aspect=m_aspect,
                        pucker=h_pucker,
                        funnel=h_funnel,
                        stretch=h_stretch,
                    )

        return {
            "angleX": yaw,
            "angleY": pitch,
            "angleZ": roll,
            "eyeL": eye_l,
            "eyeR": eye_r,
            "smile": smile,
            "gazeX": _clamp(nx * 1.05, -1.0, 1.0),
            "gazeY": _clamp(ny * 0.90, -1.0, 1.0),
            "mouthOpen": mouth_open,
            "mouthForm": _clamp(smile * 1.2 - 0.1, -1.0, 1.0),
            "mouthX": 0.0,
            "mouthPucker": mouth_pucker,
            "cheekPuff": 0.0,
            "browY": _clamp(ny * 0.35, -1.0, 1.0),
            "vowelA": vowels["vowelA"],
            "vowelI": vowels["vowelI"],
            "vowelU": vowels["vowelU"],
            "vowelE": vowels["vowelE"],
            "vowelO": vowels["vowelO"],
            "activeVowel": vowels["activeVowel"],
        }

    def close(self) -> None:
        try:
            if self._landmarker is not None:
                self._landmarker.close()
        except Exception:
            pass
        try:
            if self._face_mesh is not None:
                self._face_mesh.close()
        except Exception:
            pass
        self._landmarker = None
        self._face_mesh = None


class CameraTracker:
    """Thread-safe background webcam capture + FaceTrackingEngine loop."""

    def __init__(self, camera_index: int = 0, preferred_backend: str = "auto", auto_download: bool = True):
        self.camera_index = camera_index
        self.preferred_backend = preferred_backend
        self.auto_download = auto_download
        self.lock = threading.Lock()
        self.running = False
        self.starting = False
        self.backend = "none"
        self.detected = False
        self.calibrated = False
        self.active_vowel: str = ""
        self.fps = 0.0
        self.error: str | None = None
        self.error_code: str | None = None
        self.latest: dict[str, Any] = {
            "detected": False,
            "vowelA": 0.0,
            "vowelI": 0.0,
            "vowelU": 0.0,
            "vowelE": 0.0,
            "vowelO": 0.0,
            "activeVowel": "",
        }
        self._thread: threading.Thread | None = None
        self._engine: FaceTrackingEngine | None = None
        self._init_event = threading.Event()
        self._available_backends = probe_available_backends()
        self.latest_jpeg: bytes | None = None
        self._last_jpeg_ts: float = 0.0

    def get_status(self) -> dict[str, Any]:
        with self.lock:
            return {
                "ok": self.error is None,
                "running": self.running,
                "starting": self.starting,
                "backend": self.backend,
                "available_backends": list(self._available_backends),
                "detected": self.detected,
                "calibrated": self.calibrated,
                "activeVowel": self.active_vowel,
                "fps": round(self.fps, 1),
                "error": self.error,
                "error_code": self.error_code,
            }

    def start(self, wait_timeout: float = 2.0) -> dict[str, Any]:
        with self.lock:
            if self.running or self.starting:
                pass
            else:
                self.starting = True
                self.running = False
                self.detected = False
                self.active_vowel = ""
                self.fps = 0.0
                self.error = None
                self.error_code = None
                self.latest = {
                    "detected": False,
                    "vowelA": 0.0,
                    "vowelI": 0.0,
                    "vowelU": 0.0,
                    "vowelE": 0.0,
                    "vowelO": 0.0,
                    "activeVowel": "",
                }
                self._init_event.clear()
                self._thread = threading.Thread(target=self._loop, daemon=True)
                self._thread.start()

        self._init_event.wait(timeout=wait_timeout)
        return self.get_status()

    def stop(self) -> dict[str, Any]:
        with self.lock:
            self.running = False
            self.starting = False
            th = self._thread
        if th is not None and th.is_alive():
            th.join(timeout=1.2)
        with self.lock:
            self.detected = False
            self.active_vowel = ""
            self.fps = 0.0
            self.latest = {
                "detected": False,
                "running": False,
                "vowelA": 0.0,
                "vowelI": 0.0,
                "vowelU": 0.0,
                "vowelE": 0.0,
                "vowelO": 0.0,
                "activeVowel": "",
            }
        return self.get_status()

    def calibrate(self) -> bool:
        with self.lock:
            eng = self._engine
        if eng is not None:
            eng.request_calibrate()
            with self.lock:
                self.calibrated = False
            return True
        return False

    def _open_webcam(self, cv2: Any) -> Any:
        # Try platform-appropriate camera backends cleanly without hanging
        backends = [cv2.CAP_DSHOW, cv2.CAP_MSMF, cv2.CAP_ANY] if os.name == "nt" else [cv2.CAP_ANY]
        for api in backends:
            cap = None
            try:
                cap = cv2.VideoCapture(self.camera_index, api) if api != cv2.CAP_ANY else cv2.VideoCapture(self.camera_index)
                if not cap.isOpened():
                    cap.release()
                    continue
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                cap.set(cv2.CAP_PROP_FPS, 30)
                # Warmup read to verify device delivers real frames
                for _ in range(5):
                    ok, frame = cap.read()
                    if ok and frame is not None and frame.size > 0:
                        return cap
                    time.sleep(0.03)
                cap.release()
            except Exception:
                if cap is not None:
                    try:
                        cap.release()
                    except Exception:
                        pass
        return None

    def _fail(self, code: str, message: str) -> None:
        with self.lock:
            self.running = False
            self.starting = False
            self.detected = False
            self.active_vowel = ""
            self.fps = 0.0
            self.error = message
            self.error_code = code
            self.latest = {
                "detected": False,
                "running": False,
                "backend": self.backend,
                "error": message,
                "error_code": code,
                "vowelA": 0.0,
                "vowelI": 0.0,
                "vowelU": 0.0,
                "vowelE": 0.0,
                "vowelO": 0.0,
                "activeVowel": "",
            }
        self._init_event.set()

    def _loop(self) -> None:
        cap = None
        engine = None
        try:
            import cv2
        except Exception as exc:
            self._fail("missing_dependency", f"OpenCV (cv2) import failed: {exc}")
            return

        try:
            engine = FaceTrackingEngine(
                preferred_backend=self.preferred_backend,
                auto_download=self.auto_download,
            )
            with self.lock:
                self._engine = engine
                self.backend = engine.backend_name
        except Exception as exc:
            self._fail("backend_init_failed", str(exc))
            return

        cap = self._open_webcam(cv2)
        if cap is None:
            engine.close()
            with self.lock:
                self._engine = None
            self._fail(
                "no_webcam",
                f"No webcam device found at index {self.camera_index} (or camera is in use by another app).",
            )
            return

        with self.lock:
            self.starting = False
            self.running = True
            self.error = None
            self.error_code = None
        self._init_event.set()

        frames = 0
        fps_t0 = time.monotonic()
        read_failures = 0

        try:
            while True:
                with self.lock:
                    if not self.running:
                        break
                ok, frame = cap.read()
                if not ok or frame is None:
                    read_failures += 1
                    if read_failures > 45:
                        self._fail("camera_disconnected", "Webcam stopped delivering frames.")
                        break
                    time.sleep(0.025)
                    continue
                read_failures = 0

                frame = cv2.flip(frame, 1)
                ts_ms = int(time.monotonic() * 1000)
                result = engine.process_frame(frame, timestamp_ms=ts_ms)

                frames += 1
                now = time.monotonic()
                dt = now - fps_t0
                if dt >= 0.5:
                    cur_fps = frames / dt
                    frames = 0
                    fps_t0 = now
                else:
                    cur_fps = self.fps

                result["fps"] = round(cur_fps, 1)
                result["running"] = True
                result["hasFrame"] = True
                # Update PiP preview JPEG at ~15fps so Studio shows live landmark PiP in server mode
                if now - self._last_jpeg_ts >= 0.065:
                    jpg = engine.render_debug_preview(frame, result)
                    if jpg:
                        self._last_jpeg_ts = now
                        with self.lock:
                            self.latest_jpeg = jpg
                with self.lock:
                    self.fps = cur_fps
                    self.detected = bool(result.get("detected"))
                    self.calibrated = bool(result.get("calibrated"))
                    self.active_vowel = str(result.get("activeVowel", "")) if self.detected else ""
                    self.latest = result
        except Exception as exc:
            self._fail("runtime_error", f"Tracker runtime error: {exc}")
        finally:
            if cap is not None:
                try:
                    cap.release()
                except Exception:
                    pass
            if engine is not None:
                engine.close()
            with self.lock:
                self._engine = None
                self.running = False
                self.starting = False


def _atomic_write_text(path: Path, text: str) -> None:
    tmp_path = path.with_name(f".{path.name}.tmp.{os.getpid()}.{threading.get_ident()}")
    try:
        tmp_path.write_text(text, encoding="utf-8")
        os.replace(tmp_path, path)
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except Exception:
            pass
        raise


def _atomic_save_png(path: Path, img: Image.Image) -> None:
    tmp_path = path.with_name(f".{path.name}.tmp.{os.getpid()}.{threading.get_ident()}")
    try:
        img.save(tmp_path, format="PNG")
        os.replace(tmp_path, path)
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except Exception:
            pass
        raise


def _is_safe_filename(name: str) -> bool:
    if not isinstance(name, str) or not name:
        return False
    if "/" in name or "\\" in name or ".." in name or "\x00" in name:
        return False
    return not name.startswith(".")


def _resolve_layer_filenames(layer_dir: Path) -> dict[str, str]:
    """Read optional manifest files to map part_id -> safe filename inside layers/."""
    file_map: dict[str, str] = {}
    for mf_name in ("layers_manifest.json", "extras_manifest.json"):
        mf_path = layer_dir / mf_name
        if not mf_path.exists():
            continue
        try:
            data = json.loads(mf_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        for item in data.get("layers", []):
            if isinstance(item, dict):
                lid = item.get("id")
                fname = item.get("file")
                if isinstance(lid, str) and isinstance(fname, str) and _is_safe_filename(fname):
                    file_map[lid] = fname
    return file_map


def _decode_layer_png(part_id: str, data_url: Any) -> Image.Image:
    if not isinstance(data_url, str) or not data_url.strip():
        raise ValueError(f"Missing png_data_url for part '{part_id}'")

    raw_str = data_url.strip()
    if raw_str.startswith("data:"):
        m = _DATA_URL_RE.match(raw_str)
        if not m:
            raise ValueError(
                f"Invalid image data URL for part '{part_id}' (expected data:image/png;base64,...)"
            )
        b64_str = m.group(2)
    else:
        b64_str = raw_str

    b64_clean = re.sub(r"\s+", "", b64_str)
    if not b64_clean:
        raise ValueError(f"Empty base64 image payload for part '{part_id}'")

    try:
        raw_bytes = base64.b64decode(b64_clean, validate=True)
    except Exception as exc:
        raise ValueError(f"Invalid base64 encoding for part '{part_id}': {exc}") from exc

    try:
        with Image.open(io.BytesIO(raw_bytes)) as opened:
            im = opened.convert("RGBA")
    except Exception as exc:
        raise ValueError(f"Invalid PNG image data for part '{part_id}': {exc}") from exc

    if im.width <= 0 or im.height <= 0 or im.width > 8192 or im.height > 8192:
        raise ValueError(f"Invalid image dimensions {im.width}x{im.height} for part '{part_id}'")
    return im


def save_painted_layers(project_dir: Path, payload: Any) -> dict[str, Any]:
    """
    Validate and persist one or more painted RGBA part PNGs into:
      - `projects/<slug>/layers/<part_id>.png`
      - `projects/<slug>/rig/texture_00.png` (direct in-place atlas_rect update,
        or pack_atlas fallback if atlas/rect mismatched)
    while preserving 100% of user tuning, offsets, scale, pivot, z, opacity, and expressions.
    """
    if not isinstance(payload, dict):
        raise ValueError("Request body must be a JSON object")

    if "layers" in payload:
        raw_layers = payload["layers"]
        if not isinstance(raw_layers, list) or len(raw_layers) == 0:
            raise ValueError("'layers' must be a non-empty array of {part_id, png_data_url}")
        entries = raw_layers
    elif "part_id" in payload or "png_data_url" in payload:
        entries = [{"part_id": payload.get("part_id"), "png_data_url": payload.get("png_data_url")}]
    else:
        raise ValueError(
            "Expected {part_id, png_data_url} or {layers: [{part_id, png_data_url}, ...]}"
        )

    if len(entries) > 128:
        raise ValueError("Too many layers in a single request (max 128)")

    proj = project_dir.resolve()
    rig_dir = proj / "rig"
    rig_path = rig_dir / "rig_config.json"
    layer_dir = proj / "layers"

    if not rig_path.exists():
        raise FileNotFoundError(f"rig_config.json not found at {rig_path}")

    rig = json.loads(rig_path.read_text(encoding="utf-8"))
    parts_list = rig.get("parts", [])
    parts_by_id: dict[str, dict[str, Any]] = {
        p["id"]: p for p in parts_list if isinstance(p, dict) and isinstance(p.get("id"), str)
    }
    manifest_files = _resolve_layer_filenames(layer_dir)
    layer_dir_resolved = layer_dir.resolve()

    # Phase 1: Strictly validate & decode ALL items before writing anything to disk
    validated: list[tuple[str, Path, Image.Image, dict[str, Any]]] = []
    resized_ids: list[str] = []

    for idx, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError(f"Layer entry #{idx} must be an object")

        part_id = entry.get("part_id")
        if not isinstance(part_id, str) or not part_id:
            raise ValueError(f"Layer entry #{idx} is missing a valid string 'part_id'")
        if (
            "/" in part_id
            or "\\" in part_id
            or ".." in part_id
            or "\x00" in part_id
            or not _SAFE_PART_ID_RE.match(part_id)
        ):
            raise ValueError(f"Invalid part_id '{part_id}'")
        if part_id not in parts_by_id:
            raise ValueError(f"Unknown part_id '{part_id}' (not present in rig_config.json)")

        fname = manifest_files.get(part_id, f"{part_id}.png")
        if not _is_safe_filename(fname):
            raise ValueError(f"Unsafe target filename for part '{part_id}'")
        target_path = (layer_dir / fname).resolve()
        if target_path.parent != layer_dir_resolved:
            raise ValueError(f"Resolved layer path escapes layers directory for part '{part_id}'")

        im = _decode_layer_png(part_id, entry.get("png_data_url"))
        part = parts_by_id[part_id]

        exp_w: int | None = None
        exp_h: int | None = None
        rect = part.get("atlas_rect")
        if isinstance(rect, list) and len(rect) == 4 and int(rect[2]) > 0 and int(rect[3]) > 0:
            exp_w, exp_h = int(rect[2]), int(rect[3])
        else:
            bbox = part.get("bbox")
            if isinstance(bbox, list) and len(bbox) == 4:
                bw, bh = int(bbox[2]) - int(bbox[0]), int(bbox[3]) - int(bbox[1])
                if bw > 0 and bh > 0:
                    exp_w, exp_h = bw, bh

        if exp_w is not None and exp_h is not None and im.size != (exp_w, exp_h):
            im = im.resize((exp_w, exp_h), Image.Resampling.LANCZOS)
            if part_id not in resized_ids:
                resized_ids.append(part_id)

        validated.append((part_id, target_path, im, part))

    # Deduplicate same part_id in batch (last write wins while preserving order)
    deduped: dict[str, tuple[str, Path, Image.Image, dict[str, Any]]] = {}
    for item in validated:
        deduped[item[0]] = item
    final_items = list(deduped.values())

    # Phase 2: Persist each layer PNG atomically
    layer_dir.mkdir(parents=True, exist_ok=True)
    for _part_id, target_path, im, _part in final_items:
        _atomic_save_png(target_path, im)

    # Phase 3: Update rig/texture_00.png directly at atlas_rect (preserving rig_config.json 100%)
    atlas_file = rig.get("atlas_file") or "texture_00.png"
    if not _is_safe_filename(atlas_file):
        atlas_file = "texture_00.png"
    atlas_path = (rig_dir / atlas_file).resolve()
    if atlas_path.parent != rig_dir.resolve():
        raise ValueError("Unsafe atlas_file path in rig_config.json")

    patched_in_place = False
    atlas_size: list[int] = [0, 0]

    if atlas_path.exists():
        with Image.open(atlas_path) as existing_atlas:
            atlas_im = existing_atlas.convert("RGBA")
        rig_atlas_size = rig.get("atlas_size")
        size_matches = (
            isinstance(rig_atlas_size, list)
            and len(rig_atlas_size) == 2
            and int(rig_atlas_size[0]) == atlas_im.width
            and int(rig_atlas_size[1]) == atlas_im.height
        )
        can_patch = size_matches
        if can_patch:
            for _part_id, _target_path, im, part in final_items:
                rect = part.get("atlas_rect")
                if not (isinstance(rect, list) and len(rect) == 4):
                    can_patch = False
                    break
                px, py, pw, ph = int(rect[0]), int(rect[1]), int(rect[2]), int(rect[3])
                if (
                    pw != im.width
                    or ph != im.height
                    or px < 0
                    or py < 0
                    or px + pw > atlas_im.width
                    or py + ph > atlas_im.height
                ):
                    can_patch = False
                    break

        if can_patch:
            for _part_id, _target_path, im, part in final_items:
                px, py, _pw, _ph = [int(v) for v in part["atlas_rect"]]
                # Paste without mask so full RGBA (including erased alpha=0 pixels) replaces old rect
                atlas_im.paste(im, (px, py))
            _atomic_save_png(atlas_path, atlas_im)
            atlas_size = [atlas_im.width, atlas_im.height]
            patched_in_place = True

    if not patched_in_place:
        # Fallback: cleanly repack atlas via pack_atlas while preserving ALL user tuning/part settings
        layers_meta = []
        for p in parts_list:
            pid = p["id"]
            fname = manifest_files.get(pid, f"{pid}.png")
            layers_meta.append({"id": pid, "file": fname})
        atlas_im, pack_info = pack_atlas(layer_dir, layers_meta, pad=8)
        _atomic_save_png(atlas_path, atlas_im)
        atlas_size = [int(pack_info["atlas_size"][0]), int(pack_info["atlas_size"][1])]
        rig["atlas_size"] = atlas_size
        uv_map = pack_info["uv_map"]
        for p in parts_list:
            pid = p["id"]
            if pid in uv_map:
                p["atlas_rect"] = uv_map[pid]["atlas_rect"]
                p["uv"] = uv_map[pid]["uv"]
        _atomic_write_text(rig_path, json.dumps(rig, indent=2, ensure_ascii=False))

    return {
        "ok": True,
        "saved": [item[0] for item in final_items],
        "atlas_size": atlas_size,
        "resized": resized_ids,
    }


def make_studio_server(
    project_dir: str,
    port: int = 8765,
    camera_index: int = 0,
    preferred_backend: str = "auto",
    auto_download: bool = True,
    sync_html_paths: list[str] | None = None,
) -> tuple[ThreadingHTTPServer, CameraTracker]:
    """Create a configured ThreadingHTTPServer + CameraTracker (reusable by CLI & tests)."""
    proj = Path(project_dir).resolve()
    rig_path = proj / "rig" / "rig_config.json"
    rig_lock = threading.Lock()
    extra_html_targets = [Path(p).resolve() for p in (sync_html_paths or []) if p]
    tracker = CameraTracker(
        camera_index=camera_index,
        preferred_backend=preferred_backend,
        auto_download=auto_download,
    )

    _rebuild_timer_lock = threading.Lock()
    _rebuild_timer: threading.Timer | None = None

    def _rebuild_previews_locked() -> list[str]:
        rebuilt: list[str] = []
        if not rig_path.exists():
            return rebuilt
        main_html = build_preview(
            str(proj),
            out_html=str(proj / "rig" / "preview_studio.html"),
            max_atlas_dim=8192,
            local_server_mode=False,
        )
        rebuilt.append(str(main_html))
        if extra_html_targets:
            html_bytes = main_html.read_bytes()
            for tgt in extra_html_targets:
                if tgt == main_html.resolve():
                    continue
                tgt.parent.mkdir(parents=True, exist_ok=True)
                tmp = tgt.with_suffix(tgt.suffix + ".tmp")
                tmp.write_bytes(html_bytes)
                tmp.replace(tgt)
                rebuilt.append(str(tgt))
        return rebuilt

    def _schedule_preview_rebuild(delay_sec: float = 0.6) -> None:
        """Debounced background HTML rebuild so /api/save_settings & /api/save_layer respond in <50ms."""
        nonlocal _rebuild_timer

        def _worker() -> None:
            try:
                with rig_lock:
                    _rebuild_previews_locked()
            except Exception as exc:
                print(f"WARNING: background preview rebuild failed: {exc}", flush=True)

        with _rebuild_timer_lock:
            if _rebuild_timer is not None:
                _rebuild_timer.cancel()
            _rebuild_timer = threading.Timer(delay_sec, _worker)
            _rebuild_timer.daemon = True
            _rebuild_timer.start()

    try:
        rel_proj = proj.relative_to(ENGINE_DIR.parent).as_posix()
    except ValueError:
        rel_proj = proj.as_posix()

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args: Any) -> None:
            pass

        def _send_cors_headers(self) -> None:
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Cache-Control, Last-Event-ID")
            self.send_header("Access-Control-Allow-Private-Network", "true")
            self.send_header("Access-Control-Max-Age", "86400")

        def _send_json(self, code: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self._send_cors_headers()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self) -> None:
            self.send_response(204)
            self._send_cors_headers()
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self) -> None:
            path = self.path.split("?", 1)[0]
            if path in ("/", "/index.html"):
                try:
                    with rig_lock:
                        html_path = build_preview(
                            str(proj),
                            out_html=str(proj / "rig" / "preview_local.html"),
                            max_atlas_dim=8192,
                            local_server_mode=True,
                        )
                        data = html_path.read_bytes()
                    self.send_response(200)
                    self._send_cors_headers()
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                except Exception as exc:
                    self._send_json(500, {"ok": False, "error": f"Failed to build preview: {exc}"})

            elif path == "/api/health":
                bound_port = self.server.server_address[1] if hasattr(self.server, "server_address") else port
                self._send_json(200, {
                    "ok": True,
                    "project": rel_proj,
                    "port": bound_port,
                    "supports_layer_save": True,
                })

            elif path == "/api/camera/status":
                st = tracker.get_status()
                st["project"] = rel_proj
                self._send_json(200, st)

            elif path == "/api/camera/frame":
                with tracker.lock:
                    jpg = tracker.latest_jpeg
                if jpg:
                    self.send_response(200)
                    self._send_cors_headers()
                    self.send_header("Content-Type", "image/jpeg")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", str(len(jpg)))
                    self.end_headers()
                    self.wfile.write(jpg)
                else:
                    self._send_json(204, {"ok": False})

            elif path == "/api/camera/stream":
                self.close_connection = True
                self.send_response(200)
                self._send_cors_headers()
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "close")
                self.send_header("X-Accel-Buffering", "no")
                self.end_headers()
                try:
                    # Emit initial status/frame immediately
                    while True:
                        with tracker.lock:
                            running = tracker.running
                            starting = tracker.starting
                            payload_dict = dict(tracker.latest)
                            payload_dict.setdefault("backend", tracker.backend)
                            payload_dict["running"] = running
                            if tracker.error:
                                payload_dict["error"] = tracker.error
                                payload_dict["error_code"] = tracker.error_code
                        msg = f"data: {json.dumps(payload_dict)}\n\n".encode("utf-8")
                        self.wfile.write(msg)
                        self.wfile.flush()
                        if not running and not starting:
                            break
                        time.sleep(1.0 / 60.0)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                    pass

            else:
                self._send_json(404, {"ok": False, "error": f"Not found: {path}"})

        def do_POST(self) -> None:
            path = self.path.split("?", 1)[0]
            if path == "/api/camera/start":
                st = tracker.start(wait_timeout=2.5)
                st["project"] = rel_proj
                self._send_json(200, st)

            elif path == "/api/camera/stop":
                st = tracker.stop()
                st["project"] = rel_proj
                self._send_json(200, st)

            elif path == "/api/camera/calibrate":
                cal_ok = tracker.calibrate()
                self._send_json(200, {"ok": cal_ok, "calibrated": cal_ok})

            elif path == "/api/save_settings":
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length < 0 or length > MAX_SAVE_LAYER_BYTES:
                        self._send_json(413, {"ok": False, "saved": False, "error": "Payload too large"})
                        return
                    raw_body = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
                    cfg = json.loads(raw_body)
                    if not isinstance(cfg, dict):
                        raise ValueError("Settings payload must be a JSON object")
                    clean_cfg = {k: v for k, v in cfg.items() if k not in ("painted_layers", "painted_layer_count")}
                    settings_path = proj / "editor_settings.json"
                    with rig_lock:
                        _atomic_write_text(settings_path, json.dumps(clean_cfg, indent=2, ensure_ascii=False))
                        # Also bake tuning & part diffs directly into rig_config.json so all exports match!
                        if rig_path.exists():
                            rig = json.loads(rig_path.read_text(encoding="utf-8"))
                            if isinstance(clean_cfg.get("tuning"), dict):
                                deep_merge(rig.setdefault("tuning", {}), clean_cfg["tuning"])
                            if isinstance(clean_cfg.get("parts"), dict):
                                by_id = {p["id"]: p for p in rig.get("parts", [])}
                                for pid, upd in clean_cfg["parts"].items():
                                    if pid in by_id and isinstance(upd, dict):
                                        for fld in ("offset", "scale", "pivot", "parallax", "rotation", "opacity", "visible", "z"):
                                            if fld in upd:
                                                by_id[pid][fld] = upd[fld]
                                rig["parts"].sort(key=lambda x: x.get("z", 0))
                            _atomic_write_text(rig_path, json.dumps(rig, indent=2, ensure_ascii=False))
                    _schedule_preview_rebuild(0.75)
                    self._send_json(200, {"ok": True, "saved": True, "file": "editor_settings.json"})
                except Exception as exc:
                    self._send_json(400, {"ok": False, "saved": False, "error": str(exc)})

            elif path == "/api/save_patch":
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length < 0 or length > MAX_SAVE_LAYER_BYTES:
                        self._send_json(413, {"ok": False, "saved": False, "error": "Payload too large"})
                        return
                    raw_body = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
                    patch = json.loads(raw_body)
                    with rig_lock:
                        rig = json.loads(rig_path.read_text(encoding="utf-8"))
                        if "tuning" in patch and isinstance(patch["tuning"], dict):
                            deep_merge(rig["tuning"], patch["tuning"])
                        if "parts" in patch and isinstance(patch["parts"], dict):
                            by_id = {p["id"]: p for p in rig["parts"]}
                            for pid, upd in patch["parts"].items():
                                if pid in by_id and isinstance(upd, dict):
                                    by_id[pid].update(upd)
                            rig["parts"].sort(key=lambda x: x["z"])
                        _atomic_write_text(rig_path, json.dumps(rig, indent=2, ensure_ascii=False))
                    self._send_json(200, {"ok": True, "saved": True})
                except Exception as exc:
                    self._send_json(400, {"ok": False, "saved": False, "error": str(exc)})

            elif path == "/api/save_layer":
                try:
                    raw_len = self.headers.get("Content-Length", "0")
                    try:
                        length = int(raw_len)
                    except ValueError:
                        self._send_json(400, {"ok": False, "saved": [], "error": "Invalid Content-Length header"})
                        return
                    if length < 0 or length > MAX_SAVE_LAYER_BYTES:
                        self._send_json(413, {"ok": False, "saved": [], "error": "Payload too large (max 50 MB)"})
                        return
                    raw_body = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
                    try:
                        payload = json.loads(raw_body)
                    except json.JSONDecodeError as exc:
                        self._send_json(400, {"ok": False, "saved": [], "error": f"Invalid JSON: {exc}"})
                        return
                    with rig_lock:
                        result = save_painted_layers(proj, payload)
                    _schedule_preview_rebuild(0.35)
                    self._send_json(200, result)
                except ValueError as exc:
                    self._send_json(400, {"ok": False, "saved": [], "error": str(exc)})
                except Exception as exc:
                    self._send_json(500, {"ok": False, "saved": [], "error": str(exc)})

            else:
                self._send_json(404, {"ok": False, "error": f"Not found: {path}"})

    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    return srv, tracker


def run_server(
    project_dir: str,
    port: int = 8765,
    camera_index: int = 0,
    preferred_backend: str = "auto",
    auto_download: bool = True,
    sync_html_paths: list[str] | None = None,
) -> None:
    srv, tracker = make_studio_server(
        project_dir=project_dir,
        port=port,
        camera_index=camera_index,
        preferred_backend=preferred_backend,
        auto_download=auto_download,
        sync_html_paths=sync_html_paths,
    )
    backends = probe_available_backends()
    print(f"Live2D Maker Studio running at http://127.0.0.1:{port} (project: {Path(project_dir).resolve()})")
    print(f"Available tracking backends: {', '.join(backends) if backends else 'none'}")
    print("Click 'Camera Track' in the Studio (or connect from Antigravity Preview) for webcam tracking.")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        tracker.stop()
        srv.shutdown()


def _make_synthetic_478_landmarks(lip_h: float, lip_w: float) -> list[Any]:
    """Create a minimal synthetic 478-landmark list for deterministic vowel self-tests."""
    from types import SimpleNamespace

    pts = [SimpleNamespace(x=0.5, y=0.5, z=0.0) for _ in range(478)]
    pts[1] = SimpleNamespace(x=0.50, y=0.52, z=0.0)   # nose
    pts[234] = SimpleNamespace(x=0.25, y=0.52, z=0.0)  # left cheek (face_w = 0.50)
    pts[454] = SimpleNamespace(x=0.75, y=0.52, z=0.0)  # right cheek
    pts[10] = SimpleNamespace(x=0.50, y=0.20, z=0.0)   # forehead (face_h = 0.64)
    pts[152] = SimpleNamespace(x=0.50, y=0.84, z=0.0)  # chin
    pts[33] = SimpleNamespace(x=0.35, y=0.42, z=0.0)   # eye L outer
    pts[133] = SimpleNamespace(x=0.45, y=0.42, z=0.0)  # eye L inner
    pts[362] = SimpleNamespace(x=0.55, y=0.42, z=0.0)  # eye R inner
    pts[263] = SimpleNamespace(x=0.65, y=0.42, z=0.0)  # eye R outer
    pts[159] = SimpleNamespace(x=0.40, y=0.40, z=0.0)  # eye L top
    pts[145] = SimpleNamespace(x=0.40, y=0.44, z=0.0)  # eye L bot
    pts[386] = SimpleNamespace(x=0.60, y=0.40, z=0.0)  # eye R top
    pts[374] = SimpleNamespace(x=0.60, y=0.44, z=0.0)  # eye R bot
    pts[105] = SimpleNamespace(x=0.40, y=0.34, z=0.0)  # brow L
    pts[334] = SimpleNamespace(x=0.60, y=0.34, z=0.0)  # brow R
    pts[468] = SimpleNamespace(x=0.40, y=0.42, z=0.0)  # iris L
    pts[473] = SimpleNamespace(x=0.60, y=0.42, z=0.0)  # iris R
    # Mouth inner vertical (13/14) & outer horizontal corners (61/291)
    pts[13] = SimpleNamespace(x=0.50, y=0.66 - lip_h * 0.5, z=0.0)
    pts[14] = SimpleNamespace(x=0.50, y=0.66 + lip_h * 0.5, z=0.0)
    pts[61] = SimpleNamespace(x=0.50 - lip_w * 0.5, y=0.66, z=0.0)
    pts[291] = SimpleNamespace(x=0.50 + lip_w * 0.5, y=0.66, z=0.0)
    return pts


def run_self_test(image_path: str | None = None) -> int:
    """Self-test FaceTrackingEngine and A/I/U/E/O vowel classification across backends."""
    import cv2
    import numpy as np

    # 1. Verify A / I / U / E / O + Closed classification (blendshapes + landmarks AND landmark-only)
    vowel_cases = [
        ("closed", 0.008, 0.180, {"jawOpen": 0.02, "mouthFunnel": 0.0, "mouthPucker": 0.02, "mouthSmileLeft": 0.1, "mouthSmileRight": 0.1}, ""),
        ("A", 0.095, 0.190, {"jawOpen": 0.82, "mouthFunnel": 0.06, "mouthPucker": 0.04, "mouthSmileLeft": 0.12, "mouthSmileRight": 0.12, "mouthStretchLeft": 0.10, "mouthStretchRight": 0.10}, "A"),
        ("I", 0.032, 0.230, {"jawOpen": 0.22, "mouthFunnel": 0.02, "mouthPucker": 0.0, "mouthSmileLeft": 0.78, "mouthSmileRight": 0.78, "mouthStretchLeft": 0.72, "mouthStretchRight": 0.72}, "I"),
        ("U", 0.040, 0.130, {"jawOpen": 0.24, "mouthFunnel": 0.25, "mouthPucker": 0.84, "mouthSmileLeft": 0.0, "mouthSmileRight": 0.0, "mouthStretchLeft": 0.0, "mouthStretchRight": 0.0}, "U"),
        ("E", 0.064, 0.222, {"jawOpen": 0.50, "mouthFunnel": 0.04, "mouthPucker": 0.0, "mouthSmileLeft": 0.62, "mouthSmileRight": 0.62, "mouthStretchLeft": 0.76, "mouthStretchRight": 0.76}, "E"),
        ("O", 0.098, 0.140, {"jawOpen": 0.72, "mouthFunnel": 0.82, "mouthPucker": 0.25, "mouthSmileLeft": 0.02, "mouthSmileRight": 0.02, "mouthStretchLeft": 0.02, "mouthStretchRight": 0.02}, "O"),
    ]
    for label, lh, lw, bs, expected in vowel_cases:
        lm = _make_synthetic_478_landmarks(lh, lw)
        res_bs = _extract_params_from_468_landmarks(lm, blendshapes=bs)
        res_lm = _extract_params_from_468_landmarks(lm, blendshapes=None)
        summary = {k: round(res_bs[k], 3) if isinstance(res_bs[k], float) else res_bs[k] for k in ("vowelA", "vowelI", "vowelU", "vowelE", "vowelO", "activeVowel")}
        print(f"[vowel-test:{label}] blendshapes={json.dumps(summary)} landmark_only_active={res_lm['activeVowel']!r}")
        assert res_bs["activeVowel"] == expected, f"Blendshape vowel mismatch for {label}: got {res_bs['activeVowel']!r}, expected {expected!r} ({summary})"
        assert res_lm["activeVowel"] == expected, f"Landmark-only vowel mismatch for {label}: got {res_lm['activeVowel']!r}, expected {expected!r}"
        if expected:
            assert res_bs[f"vowel{expected}"] >= 0.60, f"Expected strong vowel{expected} >= 0.60, got {res_bs[f'vowel{expected}']}"

    # 2. Backend frame pipeline smoke test
    if image_path and Path(image_path).exists():
        img = cv2.imread(image_path)
    else:
        # Synthetic high-contrast portrait test image for pipeline smoke test
        img = np.full((480, 640, 3), 220, dtype=np.uint8)
        cv2.ellipse(img, (320, 240), (95, 125), 0, 0, 360, (185, 200, 232), -1)
        cv2.circle(img, (282, 215), 14, (40, 40, 40), -1)
        cv2.circle(img, (358, 215), 14, (40, 40, 40), -1)
        cv2.ellipse(img, (320, 295), (30, 12), 0, 0, 180, (70, 60, 120), 4)

    print("Available backends:", probe_available_backends())
    for mode in ("mediapipe", "opencv"):
        eng = FaceTrackingEngine(preferred_backend=mode, auto_download=True)
        res = eng.process_frame(img, timestamp_ms=100)
        for req_k in ("vowelA", "vowelI", "vowelU", "vowelE", "vowelO", "activeVowel"):
            assert req_k in res, f"Missing {req_k} in {mode} frame result"
        print(f"[{mode}] active_backend={eng.backend_name} result={json.dumps(res)}")
        eng.close()
    print("SELF-TEST PASSED: A/I/U/E/O vowel classification + backend frames verified.")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Live2dMaker Local Studio & Webcam Face-Tracking Server")
    ap.add_argument("project_dir", nargs="?", default="projects/aris_blue_archive")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--camera", type=int, default=0, help="Webcam device index (default: 0)")
    ap.add_argument("--backend", choices=["auto", "mediapipe", "opencv"], default="auto")
    ap.add_argument("--no-download", action="store_true", help="Disable auto-downloading MediaPipe face_landmarker.task")
    ap.add_argument("--sync-html", action="append", default=[], help="Extra Studio HTML path(s) to sync whenever layers/settings save")
    ap.add_argument("--self-test", action="store_true", help="Run backend self-test and exit")
    ap.add_argument("--test-image", default=None, help="Optional image path for --self-test")
    args = ap.parse_args()

    if args.self_test:
        sys.exit(run_self_test(args.test_image))
    run_server(
        args.project_dir,
        port=args.port,
        camera_index=args.camera,
        preferred_backend=args.backend,
        auto_download=not args.no_download,
        sync_html_paths=args.sync_html,
    )
