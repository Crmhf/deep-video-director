"""产物目录路径解析（Python 侧）

与 Node 侧读同一份 config/paths.json（config/paths.js 是对应的 JS 实现）。

目录约定：
    <videoRoot>/<YYYYMMDD>/<作品名>/                    成片（最终交付）
    <videoRoot>/<YYYYMMDD>/<作品名>/temp/               过程文件
    <videoRoot>/<YYYYMMDD>/<作品名>/temp/<素材类型>/     关键帧 / 分段视频 / 音频 / 字幕 / 文档

作品名来源优先级：--work 参数 > DVP_WORK 环境变量 > "未命名作品"
日期来源优先级：DVP_DATE 环境变量 > 当前日期
"""

import json
import os
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)

with open(os.path.join(HERE, "paths.json"), "r", encoding="utf-8") as f:
    CFG = json.load(f)

DEFAULT_WORK = "未命名作品"


def date_stamp(date=None):
    fmt = CFG.get("dateFormat", "%Y%m%d")
    return (date or datetime.now()).strftime(fmt)


def date_dir(date=None, env=None):
    e = env if env is not None else os.environ
    return os.path.join(CFG["videoRoot"], e.get("DVP_DATE") or date_stamp(date))


def work_dir(work, date=None, env=None):
    """成片目录：<videoRoot>/<YYYYMMDD>/<作品名>"""
    return os.path.join(date_dir(date, env), work)


def temp_dir(work, date=None, env=None):
    """过程文件目录：<作品名>/temp"""
    return os.path.join(work_dir(work, date, env), CFG.get("tempDirName", "temp"))


def material_dir(work, kind, date=None, env=None):
    """素材目录：<作品名>/temp/<素材类型>"""
    name = (CFG.get("materialDirs") or {}).get(kind)
    if not name:
        raise KeyError(
            f"未知素材类型 {kind!r}，可选：{', '.join((CFG.get('materialDirs') or {}).keys())}"
        )
    return os.path.join(temp_dir(work, date, env), name)


def ensure_dir(dir):
    os.makedirs(dir, exist_ok=True)
    return dir


def resolve_work(argv=None, env=None):
    """从命令行/环境解析作品名"""
    a = argv if argv is not None else os.sys.argv[1:]
    e = env if env is not None else os.environ

    for arg in a:
        if arg.startswith("--work="):
            return arg[len("--work="):]

    if "--work" in a:
        i = a.index("--work")
        if i + 1 < len(a) and not a[i + 1].startswith("--"):
            return a[i + 1]

    return e.get("DVP_WORK") or DEFAULT_WORK


def arg_value(argv, name, env=None):
    """取 --name <value> 或 --name=value 形式的参数值"""
    a = argv if argv is not None else os.sys.argv[1:]

    for arg in a:
        if arg.startswith(f"--{name}="):
            return arg[len(name) + 3:]

    if f"--{name}" in a:
        i = a.index(f"--{name}")
        if i + 1 < len(a) and not a[i + 1].startswith("--"):
            return a[i + 1]

    return None


def next_version(work, date=None, env=None, pattern="成片-v{}.mp4"):
    """成片版本号递增：返回下一个可用的 vN（不覆盖旧版本）"""
    out_dir = work_dir(work, date, env)
    if not os.path.isdir(out_dir):
        return 1
    prefix = f"{work}-"
    versions = []
    for name in os.listdir(out_dir):
        if name.startswith(prefix) and name.endswith(".mp4"):
            mid = name[len(prefix):-len(".mp4")]
            if mid.startswith("成片-v"):
                tail = mid[len("成片-v"):]
                if tail.isdigit():
                    versions.append(int(tail))
    return (max(versions) + 1) if versions else 1


__all__ = [
    "CFG", "DEFAULT_WORK", "SKILL_DIR",
    "date_stamp", "date_dir", "work_dir", "temp_dir", "material_dir",
    "ensure_dir", "resolve_work", "arg_value", "next_version",
]
