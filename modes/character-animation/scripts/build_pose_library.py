#!/usr/bin/env python3
"""rig_plan.json → pose_library.json。

姿态库的结构与默认姿态移植自 OpenMontage 的 PoseLibraryBuilder：
每个角色自带 5 个基础姿态（idle / blink / look_left / look_right / surprised），
外加口型表与动作循环表；角色需要的每个动作再补一个兜底姿态。

姿态只写「改动的部件」，其余部件保持绑定默认值 —— 渲染器按这个约定插值。

用法：
  python3 build_pose_library.py --rig rig_plan.json --out pose_library.json
"""
import argparse
import json
import os
import sys

BASE_POSES = {
    "idle": {
        "description": "Neutral readable hold",
        "parts": {},
        "hold_frames": 24,
    },
    "blink": {
        "description": "Quick eye close/open",
        "parts": {
            "eye_left": {"scaleY": 0.08},
            "eye_right": {"scaleY": 0.08},
        },
        "hold_frames": 3,
        "transition": "power1.inOut",
    },
    "look_left": {
        "description": "Gaze shifts left",
        "parts": {
            "pupil_left": {"x": -6},
            "pupil_right": {"x": -6},
        },
        "hold_frames": 18,
    },
    "look_right": {
        "description": "Gaze shifts right",
        "parts": {
            "pupil_left": {"x": 6},
            "pupil_right": {"x": 6},
        },
        "hold_frames": 18,
    },
    "surprised": {
        "description": "Head lifts, eyes widen, mouth opens",
        "parts": {
            "head": {"y": -4, "rotation": -4},
            "mouth": {"shape": "small_o"},
        },
        "expression": "surprised",
        "hold_frames": 24,
        "transition": "back.out",
    },
}

MOUTH_SHAPES = {
    "closed": {"description": "Neutral closed mouth"},
    "small_o": {"description": "Small open mouth for surprise or vowel"},
    "wide": {"description": "Wide open mouth"},
    "smile": {"description": "Smile shape"},
    "frown": {"description": "Frown shape"},
}

ACTION_CYCLES = {
    "walk": ["walk_contact", "walk_passing"],
    "breathe": ["idle"],
}


def main():
    ap = argparse.ArgumentParser(description="由绑定规格生成姿态库")
    ap.add_argument("--rig", required=True, help="rig_plan.json")
    ap.add_argument("--out", required=True, help="输出 pose_library.json")
    args = ap.parse_args()

    if not os.path.exists(args.rig):
        sys.exit(f"[build_pose_library] 找不到绑定规格：{args.rig}")

    with open(args.rig, encoding="utf-8") as f:
        rig = json.load(f)

    characters = []
    for r in rig.get("characters", []):
        cid = r.get("character_id", "character")
        poses = {k: json.loads(json.dumps(v)) for k, v in BASE_POSES.items()}
        for action in r.get("required_actions", []):
            poses.setdefault(
                action,
                {
                    "description": f"First-pass pose for {action}",
                    "parts": {},
                    "hold_frames": 18,
                    "transition": "power2.inOut",
                },
            )
        characters.append(
            {
                "character_id": cid,
                "poses": poses,
                "mouth_shapes": json.loads(json.dumps(MOUTH_SHAPES)),
                "action_cycles": json.loads(json.dumps(ACTION_CYCLES)),
            }
        )

    if not characters:
        sys.exit("[build_pose_library] rig_plan.json 里没有 characters")

    lib = {
        "version": "1.0",
        "characters": characters,
        "metadata": {
            "source": "build_pose_library.py",
            "note": "兜底姿态的 parts 为空，需要人工补动作细节",
        },
    }

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(lib, f, ensure_ascii=False, indent=2)

    for ch in lib["characters"]:
        print(f"[build_pose_library] {ch['character_id']}: {len(ch['poses'])} 姿态 / "
              f"{len(ch['mouth_shapes'])} 口型")
    print(f"[build_pose_library] 写出 {args.out}")


if __name__ == "__main__":
    main()
