#!/usr/bin/env python3
"""character_design.json → rig_plan.json。

绑定规格的生成规则移植自 OpenMontage 的 tools/character/character_animation.py
（SvgRigBuilder），但去掉了它的工具框架，改成独立脚本。

坐标系：部件图与枢轴同坐标系（640×640 画布），渲染时整体缩放到目标画幅。
层级：layer 数字越大越靠前；显式排序，不依赖生成顺序。
约束：表达成 joints.<part>.rotation 的角度区间，没有独立的 constraints 字段。

用法：
  python3 build_rig.py --design design.json --out rig_plan.json
"""
import argparse
import json
import os
import sys

# (part_id, kind, layer, parent, pivot)
BASE_PARTS = [
    ("body", "torso", 20, None, [320, 380]),
    ("head", "head", 40, "body", [320, 220]),
    ("eye_left", "eye", 50, "head", [288, 210]),
    ("eye_right", "eye", 50, "head", [352, 210]),
    ("pupil_left", "pupil", 51, "eye_left", [288, 210]),
    ("pupil_right", "pupil", 51, "eye_right", [352, 210]),
    ("mouth", "mouth", 52, "head", [320, 260]),
    ("arm_left", "limb", 35, "body", [260, 330]),
    ("arm_right", "limb", 35, "body", [380, 330]),
    ("leg_left", "limb", 10, "body", [285, 470]),
    ("leg_right", "limb", 10, "body", [355, 470]),
]

TAIL_PART = ("tail", "tail", 5, "body", [245, 425])
WING_PARTS = [
    ("wing_left", "wing", 30, "body", [275, 330]),
    ("wing_right", "wing", 30, "body", [365, 330]),
]

BASE_POSES = ["idle", "blink", "look_left", "look_right", "surprised"]

# 角色默认配色（源项目用的一组）
PALETTE = [
    ("#ff8f68", "#ffd39f"),
    ("#75b8ff", "#ffe7a3"),
    ("#8fd17f", "#f7c8ff"),
    ("#f2c94c", "#fce6c9"),
]


def base_parts_for(character):
    """按角色属性决定部件集合——用数据判断，不写分支代码。"""
    parts = list(BASE_PARTS)
    cid = str(character.get("id", "")).lower()
    body_type = str(character.get("body_type", "")).lower()
    actions = [str(a).lower() for a in character.get("required_actions", [])]

    if "tail" in body_type or "mouse" in cid:
        parts.append(TAIL_PART)
    if any("wing" in a for a in actions) or "bird" in cid:
        parts.extend(WING_PARTS)
    return parts


def build_character(character, index):
    cid = character.get("id") or f"character-{index + 1}"
    actions = list(character.get("required_actions", []))
    parts_spec = base_parts_for(character)

    parts = []
    for part_id, kind, layer, parent, _pivot in parts_spec:
        entry = {"id": part_id, "kind": kind, "layer": layer}
        if parent:
            entry["parent"] = parent
        parts.append(entry)

    joints = {}
    for part_id, kind, _l, _p, pivot in parts_spec:
        lo, hi = (-35, 35) if kind in {"head", "tail"} else (-75, 95)
        joints[part_id] = {"pivot": pivot, "rotation": [lo, hi], "scale": [0.8, 1.2]}

    required_poses = sorted(set(BASE_POSES + actions))
    views = list(character.get("required_views", ["front", "side"]))

    body_fill, head_fill = PALETTE[index % len(PALETTE)]

    return {
        "character_id": cid,
        "rig_type": "svg_rig",
        "parts": parts,
        "joints": joints,
        "layers": [p["id"] for p in sorted(parts, key=lambda p: p["layer"])],
        "views": views,
        "required_poses": required_poses,
        "required_actions": actions,
        "colors": {"body": body_fill, "head": head_fill},
        "risks": ["Generated pivots are first-pass estimates; review with preview frames."],
    }


def main():
    ap = argparse.ArgumentParser(description="由角色设计生成绑定规格")
    ap.add_argument("--design", required=True, help="character_design.json")
    ap.add_argument("--out", required=True, help="输出 rig_plan.json")
    args = ap.parse_args()

    if not os.path.exists(args.design):
        sys.exit(f"[build_rig] 找不到角色设计文件：{args.design}")

    with open(args.design, encoding="utf-8") as f:
        design = json.load(f)

    characters = design.get("characters", [])
    if not characters:
        sys.exit("[build_rig] character_design.json 里没有 characters")

    plan = {
        "version": "1.0",
        "characters": [build_character(c, i) for i, c in enumerate(characters)],
        "metadata": {
            "source": "build_rig.py",
            "note": "枢轴为初稿估计值，渲染预览帧后必须回来校正",
        },
    }

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=2)

    for ch in plan["characters"]:
        print(f"[build_rig] {ch['character_id']}: {len(ch['parts'])} 部件 / "
              f"{len(ch['joints'])} 枢轴 / {len(ch['required_poses'])} 姿态")
    print(f"[build_rig] 写出 {args.out}")


if __name__ == "__main__":
    main()
