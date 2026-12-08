# 资产清单（Stock-Footage-Video）

本 Mode 的专属资产只有参考截图。背景音乐、字体、参考音色、素材库都是技能级共享资产，各自有统一位置。

## 参考截图（`assets/pic/`）

四个参考视频的逐帧实测截图，用来对照版面；文字位置的实测值与模板取值见[文字样式规范](../text-style-guide.md)。

| 文件 | 画面尺寸 | 内容 | 对应模板 |
| --- | --- | --- | --- |
| `ref-T1-固定文字-全帧.jpg` | 576×1024 | 金色两行标题 + 白色五行正文 + 下方两行文字（参考片写的是地点「浙江温州 · 瓯海区 / wenzhou」；本 Mode 这一格放文章出处），城市夜景单镜头 | [T1](../templates/T1-static-text.md) |
| `ref-T2-文字连出-全帧.jpg` | 576×576 | 两行组「把暂时的失意 / 当成人生的失败」，按行标黄；底部两行页脚 | [T2](../templates/T2-sequential-text.md) |
| `ref-T2-开场闪现-第0秒.jpg` | 576×576 | 第 0 秒第一组带色散的闪现帧 | [T2](../templates/T2-sequential-text.md) |
| `ref-T3-多场景配音-全帧.jpg` | 720×1280 | 右上角 Logo + 粗体白字单行字幕「古树茶 · 沉香 · 石斛」 | [T3](../templates/T3-multi-scene-narration.md) |
| `ref-T3-片头封面-第0帧.jpg` | 720×1280 | 第 0 帧的整帧封面海报（只占 3 帧） | [T3](../templates/T3-multi-scene-narration.md) |
| `ref-T4-长镜头配音-全帧.jpg` | 576×1024 | 灰色圆角底条字幕「最后脱胎换骨」，山坡长镜头 | [T4](../templates/T4-long-take-narration.md) |

## 技能级共享资产

| 资产 | 位置 | 本 Mode 的用法 |
| --- | --- | --- |
| 素材库 | `<技能根>/mp4/down/<场景>/` + `index.json` | 背景视频与图片，由 `fetch_materials.py` 下载并登记（见[素材获取指南](../material-guide.md)） |
| 背景音乐 | `<技能根>/bgm/` | T1 默认曲库 `经典纯音乐15秒`；T2–T4 默认曲库 `中国风纯音乐---386首`；也可指定 `400首15秒音乐`、`经典歌15秒` 或任意单曲 |
| 字体 | `<技能根>/font/` | 粗黑体默认 `DouyinSansBold-sans.ttf`；宋体、常规字重取系统 Noto CJK（见[文字样式规范](../text-style-guide.md#字体角色)） |
| 参考音色 | `<技能根>/voices/` | T3/T4 默认克隆 `地缘-深沉.wav` |
| 凭证 | `<技能根>/ak/`（不进仓库） | 素材站 API Key（`key.md`）与站点 Cookie |

取曲规则：`pick_bgm` 按「作品名 + 取值 + seed」做可复现的随机选择，同一支作品重复规划拿到的是同一首；T1 要求曲子不短于成片时长减 1.5 秒，随到太短的曲子改选曲库里最长的那首。
