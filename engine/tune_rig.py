"""
Live2dMaker - CLI Rig & Part Tuner (used by the live2d-tune Antigravity skill).

Allows clean, non-destructive chat-driven adjustments to `rig/rig_config.json`:
  - Per-part transforms: offset, scale, rotation, pivot, opacity, visibility, z-order, parallax
  - Physics & expression tuning: jelly_eyes, mouth, hair_physics, head_25d, body, visuals
  - Applying an exported JSON patch copied directly from the Visual Editor
"""

import argparse
import json
import sys
from pathlib import Path


def deep_merge(dst: dict, src: dict) -> dict:
    for k, v in src.items():
        if isinstance(v, dict) and isinstance(dst.get(k), dict):
            deep_merge(dst[k], v)
        else:
            dst[k] = v
    return dst


def tune_rig(project_dir: str, args: argparse.Namespace) -> None:
    rig_path = Path(project_dir) / "rig" / "rig_config.json"
    with open(rig_path, "r", encoding="utf-8") as f:
        rig = json.load(f)

    changed = []

    if args.apply_patch:
        patch_path = Path(args.apply_patch)
        patch = json.loads(patch_path.read_text(encoding="utf-8"))
        if "tuning" in patch:
            deep_merge(rig["tuning"], patch["tuning"])
            changed.append("tuning (patch)")
        if "parts" in patch:
            by_id = {p["id"]: p for p in rig["parts"]}
            for pid, p_upd in patch["parts"].items():
                if pid in by_id:
                    by_id[pid].update(p_upd)
                    changed.append(f"part:{pid}")
            rig["parts"].sort(key=lambda p: p["z"])

    if args.set_tuning:
        for item in args.set_tuning:
            # Format: section.key=value (e.g. jelly_eyes.jelly_strength=1.5)
            path_str, val_str = item.split("=", 1)
            sec, key = path_str.split(".", 1)
            if val_str.lower() in ("true", "false"):
                val = val_str.lower() == "true"
            else:
                try:
                    val = float(val_str)
                except ValueError:
                    val = val_str
            rig["tuning"].setdefault(sec, {})[key] = val
            changed.append(f"{sec}.{key}={val}")

    if args.pendulum:
        chains = rig["tuning"].setdefault("hair_pendulums", {})
        if args.pendulum not in chains:
            raise SystemExit(f"Unknown pendulum '{args.pendulum}'. Available: {', '.join(chains.keys())}")
        ch = chains[args.pendulum]
        verts = ch["vertices"]
        if args.segments is not None:
            n = max(2, min(8, int(args.segments)))
            while len(verts) < n:
                last = dict(verts[-1])
                last["mobility"] = round(max(0.5, last["mobility"] - 0.02), 2)
                verts.append(last)
            if len(verts) > n:
                del verts[n:]
            start_idx = 2 if ch.get("skip_v1_buffer", True) and n > 2 else 1
            ch["output_indices"] = list(range(start_idx, n))
            changed.append(f"{args.pendulum}.segments={n}")
        if args.mobility is not None:
            base_m = float(args.mobility)
            for idx in range(1, len(verts)):
                verts[idx]["mobility"] = round(max(0.1, min(1.0, base_m - (idx - 1) * 0.015)), 3)
            changed.append(f"{args.pendulum}.mobility={base_m}")
        if args.delay is not None:
            d = float(args.delay)
            for idx in range(1, len(verts)):
                verts[idx]["delay"] = round(max(0.1, min(1.0, d)), 3)
            changed.append(f"{args.pendulum}.delay={d}")
        if args.acceleration is not None:
            a = float(args.acceleration)
            for idx in range(1, len(verts)):
                verts[idx]["acceleration"] = round(max(0.1, min(2.5, a)), 3)
            changed.append(f"{args.pendulum}.acceleration={a}")
        if args.radius is not None:
            r = float(args.radius)
            for idx in range(1, len(verts)):
                verts[idx]["radius"] = round(max(2.0, min(40.0, r)), 2)
            changed.append(f"{args.pendulum}.radius={r}")
        if args.output_scale is not None:
            ch["output_scale"] = float(args.output_scale)
            changed.append(f"{args.pendulum}.output_scale={ch['output_scale']}")

    if args.part:
        by_id = {p["id"]: p for p in rig["parts"]}
        if args.part not in by_id:
            raise SystemExit(f"Unknown part '{args.part}'. Available: {', '.join(by_id.keys())}")
        p = by_id[args.part]
        if args.offset:
            p["offset"] = [float(x) for x in args.offset.split(",")]
            changed.append(f"{args.part}.offset={p['offset']}")
        if args.scale:
            p["scale"] = [float(x) for x in args.scale.split(",")]
            changed.append(f"{args.part}.scale={p['scale']}")
        if args.pivot:
            p["pivot"] = [float(x) for x in args.pivot.split(",")]
            changed.append(f"{args.part}.pivot={p['pivot']}")
        if args.parallax:
            p["parallax"] = [float(x) for x in args.parallax.split(",")]
            changed.append(f"{args.part}.parallax={p['parallax']}")
        if args.rotation is not None:
            p["rotation"] = float(args.rotation)
            changed.append(f"{args.part}.rotation={p['rotation']}")
        if args.opacity is not None:
            p["opacity"] = float(args.opacity)
            changed.append(f"{args.part}.opacity={p['opacity']}")
        if args.z is not None:
            p["z"] = int(args.z)
            rig["parts"].sort(key=lambda x: x["z"])
            changed.append(f"{args.part}.z={p['z']}")
        if args.visible is not None:
            p["visible"] = args.visible.lower() == "true"
            changed.append(f"{args.part}.visible={p['visible']}")

    if args.expr:
        by_expr = {e["id"]: e for e in rig.get("expressions", [])}
        for item in args.expr:
            eid, val_s = item.split("=", 1)
            if eid in by_expr:
                by_expr[eid]["default"] = val_s.lower() == "true"
                changed.append(f"expr:{eid}={by_expr[eid]['default']}")

    with open(rig_path, "w", encoding="utf-8") as f:
        json.dump(rig, f, indent=2, ensure_ascii=False)

    print("Updated rig_config.json:", ", ".join(changed) if changed else "(no changes)")


def main():
    ap = argparse.ArgumentParser(description="Tune Live2dMaker rig parts and physics parameters")
    ap.add_argument("project_dir", help="Path to character project folder")
    ap.add_argument("--part", help="Part ID to adjust (e.g. eye_l_iris, side_hair_l)")
    ap.add_argument("--offset", help="dx,dy pixel offset")
    ap.add_argument("--scale", help="sx,sy scale multiplier")
    ap.add_argument("--pivot", help="px,py canvas pivot")
    ap.add_argument("--parallax", help="px,py 2.5D head parallax weight")
    ap.add_argument("--rotation", type=float, help="Base rotation in degrees")
    ap.add_argument("--opacity", type=float, help="Layer opacity 0..1")
    ap.add_argument("--z", type=int, help="Layer draw Z-order")
    ap.add_argument("--visible", help="true or false")
    ap.add_argument("--set", dest="set_tuning", action="append",
                    help="Set tuning value, e.g. --set jelly_eyes.jelly_strength=1.6")
    ap.add_argument("--pendulum", help="Hair pendulum chain ID (side_hair_l, side_hair_r, bangs_y, back_hair_x, global_x, global_y)")
    ap.add_argument("--segments", type=int, help="Number of pendulum vertices (2..8)")
    ap.add_argument("--mobility", type=float, help="Cubism shaking influence / mobility (0.1..1.0)")
    ap.add_argument("--delay", type=float, help="Cubism reaction time / delay (0.1..1.0)")
    ap.add_argument("--acceleration", type=float, help="Cubism overall acceleration (0.1..2.5)")
    ap.add_argument("--radius", type=float, help="Cubism pendulum link radius / duration length")
    ap.add_argument("--output-scale", dest="output_scale", type=float, help="Cubism output angle scale")
    ap.add_argument("--expr", action="append", help="Set expression default toggle, e.g. --expr expr_blush=true")
    ap.add_argument("--apply-patch", help="Path to JSON tuning patch exported from visual editor")
    args = ap.parse_args()
    tune_rig(args.project_dir, args)


if __name__ == "__main__":
    main()
