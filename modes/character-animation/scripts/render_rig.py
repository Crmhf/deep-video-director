#!/usr/bin/env python3
"""绑定 + 姿态库 + 动作时间轴 → 帧序列 PNG。

本地确定性渲染，不依赖浏览器、不依赖 GSAP、不依赖 AI 视频模型。
每一帧都从数据算出：时间 → 场景 → 动作 → 缓动进度 → 逐部件插值 → 绘制。

渲染规则（移植自 OpenMontage 的 svg-character-animation 规则，改写为本地口径）：
  - 只动 transform（x / y / scale / rotation），不动布局；
  - 部件永远绕自己的枢轴旋转，运动中不脱节；
  - 显式按 rig_plan.layers 的顺序绘制，不靠生成顺序；
  - 姿态之间的空隙是「停顿」——保持上一个姿态，不补动画；
  - 插值后的旋转夹到 joints.<part>.rotation 的角度区间内。

角色部件如果有 PNG 资产（assets/characters/<id>/parts/<part>.png，透明背景、
画布坐标与 rig 同坐标系）就贴图；没有就用内置矢量图形，保证最小可用。

用法：
  python3 render_rig.py --rig rig_plan.json --poses pose_library.json \
      --timeline action_timeline.json --out frames/ --fps 30 --width 1080 --height 1920
"""
import argparse
import json
import math
import os
import sys

try:
    import cairo
except ImportError:
    sys.exit("[render_rig] 缺 pycairo：pip install pycairo")

RIG_W, RIG_H = 640, 640
INK = (0.125, 0.149, 0.196)          # #202632 描边
SKY = (0.608, 0.843, 1.0)            # #9bd7ff 天空
GROUND = (0.459, 0.784, 0.471)       # #75c878 地面

# ---------------------------------------------------------------- 缓动

def _clamp01(v):
    return 0.0 if v < 0 else (1.0 if v > 1 else v)


def ease(name, p):
    p = _clamp01(p)
    if name == "linear":
        return p
    if name == "power1.inOut":
        return 2 * p * p if p < 0.5 else 1 - 2 * (1 - p) ** 2
    if name == "power2.inOut":
        return 4 * p ** 3 if p < 0.5 else 1 - 4 * (1 - p) ** 3
    if name == "power2.out":
        return 1 - (1 - p) ** 2
    if name == "back.out":
        c1, c3 = 1.70158, 2.70158
        return 1 + c3 * (p - 1) ** 3 + c1 * (p - 1) ** 2
    if name == "sine.inOut":
        return -(math.cos(math.pi * p) - 1) / 2
    return p


# ---------------------------------------------------------------- 姿态状态

NUM_KEYS = ("x", "y", "rotation", "scaleX", "scaleY")


def default_state():
    return {"x": 0.0, "y": 0.0, "rotation": 0.0, "scaleX": 1.0, "scaleY": 1.0, "shape": None}


def pose_state(pose):
    """姿态 → {部件 id: 变换}。

    姿态只写「改动的部件」；没写到的部件在插值时取绑定默认值。
    """
    st = {}
    for part_id, tr in (pose.get("parts") or {}).items():
        if not isinstance(tr, dict):
            continue
        entry = default_state()
        for key in NUM_KEYS:
            if key in tr:
                entry[key] = float(tr[key])
        if "shape" in tr:
            entry["shape"] = tr["shape"]
        st[part_id] = entry
    return st


def blend(from_state, to_state, p):
    """两个状态按进度插值；shape 是离散量，过半就切。"""
    out = {}
    keys = set(from_state) | set(to_state)
    for part_id in keys:
        a = from_state.get(part_id, default_state())
        b = to_state.get(part_id, default_state())
        entry = {}
        for key in NUM_KEYS:
            entry[key] = a[key] + (b[key] - a[key]) * p
        entry["shape"] = b["shape"] if p >= 0.5 else a["shape"]
        out[part_id] = entry
    return out


def clamp_to_joints(state, joints):
    """把旋转夹回角度区间 —— 超出区间说明绑定撑不住这个动作。"""
    for part_id, entry in state.items():
        joint = joints.get(part_id)
        if not joint:
            continue
        rng = joint.get("rotation")
        if rng and len(rng) == 2:
            lo, hi = float(rng[0]), float(rng[1])
            entry["rotation"] = max(lo, min(hi, entry["rotation"]))
        sc = joint.get("scale")
        if sc and len(sc) == 2:
            lo, hi = float(sc[0]), float(sc[1])
            entry["scaleX"] = max(lo, min(hi, entry["scaleX"]))
            entry["scaleY"] = max(lo, min(hi, entry["scaleY"]))
    return state


# ---------------------------------------------------------------- 绘制

def _hex_to_rgba(color, alpha=1.0):
    color = color.lstrip("#")
    r, g, b = (int(color[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    return (r, g, b, alpha)


def draw_background(ctx, W, H, path):
    if path and os.path.exists(path):
        surf = cairo.ImageSurface.create_from_png(path)
        sw, sh = surf.get_width(), surf.get_height()
        scale = max(W / sw, H / sh)
        nw, nh = sw * scale, sh * scale
        ctx.save()
        ctx.translate((W - nw) / 2, (H - nh) / 2)
        ctx.scale(scale, scale)
        ctx.set_source_surface(surf, 0, 0)
        ctx.paint()
        ctx.restore()
        return
    # 默认：天空 + 地面
    ctx.set_source_rgb(*SKY)
    ctx.rectangle(0, 0, W, H)
    ctx.fill()
    ctx.set_source_rgb(*GROUND)
    ctx.rectangle(0, H * 0.65, W, H * 0.35)
    ctx.fill()


def draw_part_shape(ctx, part_id, kind, colors):
    """没有贴图资产时的内置矢量图形（移植自源项目的 SVG 几何）。

    每个形状都在自己的 save/restore 块里完成「画路径 + 上色 + 描边」，
    避免 cairo 的路径与源在 restore 之后错位。
    """
    body = _hex_to_rgba(colors.get("body", "#ff8f68"))
    head = _hex_to_rgba(colors.get("head", "#ffd39f"))
    ctx.set_line_width(7)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)

    if kind == "torso":
        ctx.save()
        ctx.translate(320, 400)
        ctx.scale(1.0, 1.5)
        ctx.arc(0, 0, 80, 0, 2 * math.pi)
        ctx.set_source_rgba(*body)
        ctx.fill_preserve()
        ctx.set_source_rgba(*INK)
        ctx.stroke()
        ctx.restore()
    elif kind == "head":
        ctx.save()
        ctx.arc(320, 230, 90, 0, 2 * math.pi)
        ctx.set_source_rgba(*head)
        ctx.fill_preserve()
        ctx.set_source_rgba(*INK)
        ctx.stroke()
        ctx.restore()
    elif kind == "eye":
        cx = 285 if part_id.endswith("left") else 355
        ctx.save()
        ctx.translate(cx, 215)
        ctx.scale(1.0, 26 / 18.0)
        ctx.arc(0, 0, 18, 0, 2 * math.pi)
        ctx.set_source_rgb(1, 1, 1)
        ctx.fill_preserve()
        ctx.set_source_rgba(*INK)
        ctx.stroke()
        ctx.restore()
    elif kind == "pupil":
        cx = 289 if part_id.endswith("left") else 359
        ctx.save()
        ctx.arc(cx, 218, 8, 0, 2 * math.pi)
        ctx.set_source_rgb(0.125, 0.149, 0.196)
        ctx.fill()
        ctx.restore()
    elif kind == "mouth":
        ctx.save()
        ctx.move_to(285, 275)
        ctx.curve_to(300, 300, 340, 300, 355, 275)
        ctx.set_source_rgba(*INK)
        ctx.stroke()
        ctx.restore()
    elif kind == "limb":
        ctx.save()
        if part_id.startswith("arm"):
            left = part_id.endswith("left")
            if left:
                ctx.move_to(255, 360)
                ctx.curve_to(210, 380, 190, 420, 180, 455)
            else:
                ctx.move_to(385, 360)
                ctx.curve_to(440, 330, 465, 290, 475, 240)
        else:
            left = part_id.endswith("left")
            if left:
                ctx.move_to(285, 470)
                ctx.line_to(275, 560)
            else:
                ctx.move_to(355, 470)
                ctx.line_to(365, 560)
        ctx.set_source_rgba(*INK)
        ctx.stroke()
        ctx.restore()
    elif kind == "wing":
        left = part_id.endswith("left")
        ctx.save()
        ctx.translate(275 if left else 365, 330)
        ctx.scale(1.6, 0.7)
        ctx.arc(0, 0, 45, 0, 2 * math.pi)
        ctx.set_source_rgba(*body)
        ctx.fill_preserve()
        ctx.set_source_rgba(*INK)
        ctx.stroke()
        ctx.restore()
    elif kind == "tail":
        ctx.save()
        ctx.move_to(245, 425)
        ctx.curve_to(210, 440, 195, 470, 205, 495)
        ctx.set_source_rgba(*INK)
        ctx.stroke()
        ctx.restore()
    elif kind == "brow":
        ctx.save()
        ctx.move_to(270, 185)
        ctx.line_to(300, 180)
        ctx.set_source_rgba(*INK)
        ctx.stroke()
        ctx.restore()
    elif kind == "prop":
        ctx.save()
        ctx.rectangle(300, 300, 60, 40)
        ctx.set_source_rgba(*INK)
        ctx.stroke()
        ctx.restore()


def draw_character(ctx, rig_char, state, assets_dir, origin_x, scale, offset_y=0.0):
    """按 rig.layers 顺序画一个角色的所有部件。"""
    joints = rig_char.get("joints", {})
    parts_by_id = {p["id"]: p for p in rig_char.get("parts", [])}
    colors = rig_char.get("colors", {})

    # 影子（不参与变换）
    ctx.save()
    ctx.translate(origin_x, offset_y)
    ctx.scale(scale, scale)
    ctx.set_source_rgba(0, 0, 0, 0.18)
    ctx.translate(320, 560)
    ctx.scale(120 / 22.0, 1.0)
    ctx.arc(0, 0, 22, 0, 2 * math.pi)
    ctx.fill()
    ctx.restore()

    for part_id in rig_char.get("layers", []):
        part = parts_by_id.get(part_id)
        if not part:
            continue
        tr = state.get(part_id, default_state())
        joint = joints.get(part_id, {})
        pivot = joint.get("pivot", [0, 0])

        ctx.save()
        ctx.translate(origin_x, offset_y)
        ctx.scale(scale, scale)
        # 平移（rig 空间，未旋转）
        ctx.translate(tr.get("x", 0), tr.get("y", 0))
        # 绕枢轴旋转 + 缩放
        ctx.translate(pivot[0], pivot[1])
        ctx.rotate(math.radians(tr.get("rotation", 0)))
        sx, sy = tr.get("scaleX", 1.0), tr.get("scaleY", 1.0)
        if part.get("kind") == "mouth" and tr.get("shape"):
            if tr["shape"] == "small_o":
                sy *= 1.4
            elif tr["shape"] == "wide":
                sy *= 1.9
        ctx.scale(sx, sy)
        ctx.translate(-pivot[0], -pivot[1])

        asset = None
        if assets_dir:
            path = os.path.join(assets_dir, rig_char.get("character_id", ""), "parts",
                                f"{part_id}.png")
            if os.path.exists(path):
                asset = path
        if asset:
            surf = cairo.ImageSurface.create_from_png(asset)
            ctx.set_source_surface(surf, 0, 0)
            ctx.paint()
        else:
            draw_part_shape(ctx, part_id, part.get("kind", "torso"), colors)
        ctx.restore()


# ---------------------------------------------------------------- 主流程

def load_json(path, label):
    if not os.path.exists(path):
        sys.exit(f"[render_rig] 找不到{label}：{path}")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main():
    ap = argparse.ArgumentParser(description="把绑定数据渲染成帧序列")
    ap.add_argument("--rig", required=True)
    ap.add_argument("--poses", required=True)
    ap.add_argument("--timeline", required=True)
    ap.add_argument("--out", required=True, help="帧序列输出目录")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument("--height", type=int, default=1920)
    ap.add_argument("--background", default=None, help="背景 PNG（可选）")
    ap.add_argument("--assets", default=None, help="assets 根目录（找 characters/<id>/parts/）")
    ap.add_argument("--zoom", type=float, default=1.0)
    ap.add_argument("--qa", action="store_true", help="渲染后做帧差检查")
    args = ap.parse_args()

    rig = load_json(args.rig, "绑定规格")
    poses = load_json(args.poses, "姿态库")
    timeline = load_json(args.timeline, "动作时间轴")

    rig_by_id = {c["character_id"]: c for c in rig.get("characters", [])}
    pose_by_id = {c["character_id"]: c.get("poses", {}) for c in poses.get("characters", [])}

    total = max(float(s.get("end_seconds", 0)) for s in timeline.get("scenes", []))
    if total <= 0:
        sys.exit("[render_rig] 时间轴里没有有效时长")
    frame_count = max(2, int(round(total * args.fps)))

    W, H = args.width, args.height
    os.makedirs(args.out, exist_ok=True)

    base_scale = min(W / RIG_W, H / RIG_H) * args.zoom
    # rig 空间整体在画布里垂直居中
    offset_y = (H - RIG_H * base_scale) / 2
    char_count = len(rig_by_id) or 1
    spacing = 620 / max(char_count, 1)
    char_scale = 0.82 if char_count > 1 else 1.0

    # 每个角色的当前状态与上一次用到的动作
    live = {}
    for cid in rig_by_id:
        live[cid] = {"state": {}, "action_key": None}

    written = 0
    for frame in range(frame_count):
        t = frame / args.fps
        ctx = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H))
        draw_background(ctx, W, H, args.background)

        for scene in timeline.get("scenes", []):
            s_start = float(scene.get("start_seconds", 0))
            s_end = float(scene.get("end_seconds", 0))
            if not (s_start <= t < s_end):
                continue
            for action in scene.get("actions", []):
                cid = action.get("character_id")
                if cid not in rig_by_id:
                    continue
                at = float(action.get("at_seconds", 0))
                dur = float(action.get("duration_seconds", 0) or 0)
                key = (scene.get("scene_id"), at, cid, action.get("action"))
                if t < at:
                    continue
                if t >= at + dur:
                    # 动作已结束：动作完成时把状态落到目标姿态
                    if live[cid]["action_key"] == key:
                        live[cid]["state"] = clamp_to_joints(
                            pose_state(pose_by_id.get(cid, {}).get(action.get("pose"), {})),
                            rig_by_id[cid].get("joints", {}))
                    continue

                if live[cid]["action_key"] != key:
                    live[cid]["action_key"] = key
                    live[cid]["from"] = live[cid]["state"]
                p = 1.0 if dur <= 0 else (t - at) / dur
                eased = ease(action.get("easing", "power2.inOut"), p)
                target = pose_state(pose_by_id.get(cid, {}).get(action.get("pose"), {}))
                blended = blend(live[cid].get("from", {}), target, eased)
                live[cid]["state"] = clamp_to_joints(blended, rig_by_id[cid].get("joints", {}))

        for idx, cid in enumerate(sorted(rig_by_id)):
            x = (110 + spacing * idx) if char_count > 1 else 320
            draw_character(ctx, rig_by_id[cid], live[cid]["state"], args.assets,
                           x - 320, base_scale * char_scale, offset_y)

        surf = ctx.get_target()
        surf.write_to_png(os.path.join(args.out, f"{written:05d}.png"))
        written += 1

    print(f"[render_rig] 写出 {written} 帧 → {args.out}（{args.fps}fps, {W}x{H}）")

    if args.qa:
        report_motion(args.out, written, args.fps)


def report_motion(frames_dir, frame_count, fps):
    """帧差检查：确认画面不是冻住的。"""
    try:
        from PIL import Image
        import numpy as np
    except ImportError:
        print("[render_rig] 缺 PIL/numpy，跳过帧差检查")
        return
    idxs = list(range(0, frame_count, max(1, frame_count // 12)))[:12]
    diffs = []
    prev = None
    for i in idxs:
        path = os.path.join(frames_dir, f"{i:05d}.png")
        if not os.path.exists(path):
            continue
        arr = np.asarray(Image.open(path).convert("L"), dtype=np.float32)
        if prev is not None:
            diffs.append(float(np.abs(arr - prev).mean()))
        prev = arr
    if not diffs:
        print("[render_rig] 帧差检查：取不到帧")
        return
    avg = sum(diffs) / len(diffs)
    peak = max(diffs)
    # 冻帧的帧差是 0；只要有位移就会大于 0
    verdict = "有运动" if avg > 0.05 else "几乎没动（冻帧）"
    print(f"[render_rig] 帧差检查：平均 {avg:.2f}（峰值 {peak:.2f}）→ {verdict}")


if __name__ == "__main__":
    main()
