#!/usr/bin/env python3
"""scene_plan.json → action_timeline.json。

时间轴编译规则移植自 OpenMontage 的 ActionTimelineCompiler：
每个角色在每个场景生成三拍 —— 主角 anticipate → perform → settle，
配角 react → follow → settle；时间按场景时长比例分配；
角色之间加偏移，避免完全同步，但也不拖出场景。

用法：
  python3 build_action_timeline.py --scenes scene_plan.json --out action_timeline.json [--fps 30]
"""
import argparse
import json
import os
import sys

DEFAULT_POSE = "idle"
SURPRISED = "surprised"


def scene_bounds(scene, index):
    start = float(scene.get("start_seconds", 0) or 0)
    end = scene.get("end_seconds")
    if end is None:
        end = start + 3.0
    end = float(end)
    if end <= start:
        end = start + 0.1
    return start, end


def main():
    ap = argparse.ArgumentParser(description="由场景规划编译动作时间轴")
    ap.add_argument("--scenes", required=True, help="scene_plan.json")
    ap.add_argument("--out", required=True, help="输出 action_timeline.json")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--characters", nargs="*", default=None,
                    help="参与演出的角色 id；默认取 scene 里的 character_actions")
    args = ap.parse_args()

    if not os.path.exists(args.scenes):
        sys.exit(f"[build_action_timeline] 找不到场景规划：{args.scenes}")

    with open(args.scenes, encoding="utf-8") as f:
        plan = json.load(f)

    scenes_out = []
    for index, scene in enumerate(plan.get("scenes", [])):
        start, end = scene_bounds(scene, index)
        duration = end - start

        char_ids = args.characters
        if not char_ids:
            char_ids = []
            for ca in scene.get("character_actions", []):
                cid = ca.get("character_id")
                if cid and cid not in char_ids:
                    char_ids.append(cid)
        if not char_ids:
            char_ids = ["main_character"]

        hero = bool(scene.get("hero_moment"))
        actions = []
        for i, cid in enumerate(char_ids):
            primary = i == 0
            offset = min(duration * 0.08 * i, duration * 0.2)
            beat_pose = scene.get("hero_pose") or (SURPRISED if hero else None)
            if not beat_pose:
                beat_pose = "look_right" if primary else SURPRISED
            actions.extend([
                {
                    "at_seconds": round(start + offset, 3),
                    "duration_seconds": round(min(0.5, duration / 4), 3),
                    "character_id": cid,
                    "action": "anticipate" if primary else "react",
                    "pose": DEFAULT_POSE,
                    "easing": "power2.out",
                },
                {
                    "at_seconds": round(start + duration * 0.25 + offset, 3),
                    "duration_seconds": round(duration * 0.35, 3),
                    "character_id": cid,
                    "action": "perform" if primary else "follow",
                    "pose": beat_pose,
                    "easing": "back.out",
                    "notes": scene.get("description", ""),
                },
                {
                    "at_seconds": round(start + duration * 0.7 + offset, 3),
                    "duration_seconds": round(duration * 0.25, 3),
                    "character_id": cid,
                    "action": "settle",
                    "pose": DEFAULT_POSE,
                    "easing": "power2.inOut",
                },
            ])

        scenes_out.append({
            "scene_id": scene.get("id", f"scene-{index + 1}"),
            "start_seconds": round(start, 3),
            "end_seconds": round(end, 3),
            "camera": {"framing": scene.get("framing", "medium")},
            "background": scene.get("background", scene.get("description", "")),
            "effects": scene.get("effects", []) or [],
            "actions": actions,
        })

    if not scenes_out:
        sys.exit("[build_action_timeline] scene_plan.json 里没有 scenes")

    timeline = {
        "version": "1.0",
        "fps": args.fps,
        "scenes": scenes_out,
        "metadata": {
            "source": "build_action_timeline.py",
            "note": "这是初稿时间轴；表演与节奏不对时要手工改，不要直接出片",
        },
    }

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(timeline, f, ensure_ascii=False, indent=2)

    total = sum(len(s["actions"]) for s in scenes_out)
    print(f"[build_action_timeline] {len(scenes_out)} 场景 / {total} 定时动作")
    print(f"[build_action_timeline] 写出 {args.out}")


if __name__ == "__main__":
    main()
