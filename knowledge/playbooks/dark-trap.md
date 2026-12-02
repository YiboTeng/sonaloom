# 曲风 Playbook：Dark Trap（暗黑陷阱）

> **核心听感**：冰冷、压迫、留白充足、低频深沉稳重（参考 Metro Boomin / 21 Savage / Future 经典暗黑美学）。

## 1. 核心参数基线
- **BPM**：`126–142`（偏慢速沉重感，`132–138` 最经典）
- **调式**：`phrygian`（小二度 `b2` 制造强阴暗压迫）或 `harmonic_minor`（增二度与导音张力）
- **Swing**：`0.0–0.05`（整体冷峻机械，不需要过多摇摆）

## 2. 和声与旋律写法
- **极简半音紧张感**：用 **2 小节反复的阴暗动机**，高频使用 `1 → b2 → 1` 或 `5 → b6 → 5` 的半音上下拉扯。
- **和弦进行**：多用 `i → bVI`、`i → bII` 或空心五度 `power` 和弦，避免明亮的大七/九和弦冲淡暗黑气氛。
- **音色选择**：偏暗钢琴、金属钟声（Bell）、阴冷弦乐/暗 Pad，挂暗色调长混响并做好低切（`LowCut >= 0.38`）。

## 3. 鼓组与 808 策略
- **鼓组**：稀疏、利落、高动态对比。
  - Clap/Snare 稳落 `2.0` 拍；
  - Hi-Hat 以冰冷八分/十六分为主，仅在 4 小节结尾加一次短促低音区滚奏；
  - 善用 `dropout_last_beats: 1.0` 在进入 Hook 前制造彻底冷场停顿。
- **808**：**稳、深、狠，不炫技**。大部分时间紧扣根音与 `b6` 音做长延音重击，极少高八度乱跳，只在 8 小节句尾偶尔加一次半音或五度短滑音。

## 4. 段落编排与本机 Live 11 推荐 URI
- 结构：`Intro (4小节，暗 Bell/钢琴独奏)` → `Hook (8小节，全轨重低频压入)` → `Verse (8小节，抽掉暗 Pad 与副旋律，只留极简主音动机 + 鼓 + 稀疏 808)`。
- **推荐 URI**：
  - 鼓：`query:Drums#FileId_4197`（`808 Core Kit.adg`）→ `Drum Buss`
  - 808：`query:Sounds#Bass:FileId_4093`（`Hip-Hop Sub Bass.adg`）或 `query:Sounds#Bass:FileId_4107`（`Sub 808 Pitch Boom.adg`）→ `Saturator`
  - 暗键/钟声：`query:Sounds#Piano%20&%20Keys:FileId_5781`（`Bellatine.adv`）、`query:Sounds#Synth%20Keys:FileId_3796`（`Dark Sky Keys.adg`）
  - 暗铺底：`query:Sounds#Pad:FileId_3919`（`Dark Corner Pad.adg`）→ `ValhallaVintageVerb`（`Mix: 0.35, Decay: 0.42, LowCut: 0.42`）
