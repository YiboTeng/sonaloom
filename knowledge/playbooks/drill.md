# 曲风 Playbook：Drill（UK / NY / Sexy Drill）

> **核心听感**：标志性 `3+3+2` 反拍切分律动、错位 Counter-Snare、凌厉高八度 808 滑音，以及冷峻弦乐/暗钢琴/人声切片氛围。

## 1. 核心参数基线
- **BPM**：`140–146`（UK Drill 经典 `142–144`，Sexy Drill 可在 `140–145` 配更柔和 R&B 和弦）
- **调式**：`minor` / `harmonic_minor`（冷峻紧张感）
- **Swing**：`0.04–0.08`

## 2. Drill 鼓组黄金律动公式（与普通 Trap 的本质区别！）
1. **标志性 `3+3+2`（Tresillo）Hi-Hat 骨架**（以 16 分音符 `0.25` 拍为单位，每 2 拍循环 `0.0 → 0.75 → 1.5`）：
   - 单小节标准 Drill Hi-Hat 拍点：`[0.0, 0.75, 1.5, 2.0, 2.75, 3.5]`（可在局部加短促双敲或 `step: 0.125` 滚奏制造跳跃感）；
   - **绝对不要写成平庸的均匀八分 Trap 踩镲！**
2. **错位 Counter-Snare（灵魂所在）**：
   - 第 1 小节 Snare 落在 `2.0` 拍，**第 2 小节第 2 拍反常延后到 `3.5` 拍**（即每 2 小节构成 `[2.0, 7.5]` 或 `[2.0, 3.5, 6.0, 7.5]` 的典型 Drill 错位重音）；
   - 辅以切分 Rim/Perc 填补空拍。
3. **Kick 极简狠击**：集中在 `0.0`、`2.75`、`3.25` 等切分点，避开与 Snare 同时打架。

## 3. 标志性高八度 808 Glide 滑音写法
- **音区跨度大**：底层根音稳压在 `octave 1`（如 `F#1`），但在每 2 小节与第 4 小节末尾猛然上跳高八度甚至五度+八度（如 `C#2 → F#2 → A2 → F#2`）。
- **必须触发连续滑音**：在 `BeatSpec` 的 `melodic` 乐段中，将滑音起音标记 `glide: true`，并设 `glide_overlap_beats: 0.08`、`octave_range: [1, 3]`，确保算子生成精确 Legato 重叠触发合成器滑音。

## 4. 旋律氛围与本机 Live 11 推荐 URI
- **暗黑 UK/NY Drill**：用冷峻小调钢琴或钟声写稀疏慢速和弦 + 阴森暗 Pad；
- **Sexy Drill 变体**：把暗钢琴换成丝滑的 `E-Piano Dreamy.adv` 写小七/九和弦，底盘保留正宗 `3+3+2` Drill 鼓组与丝滑 808！
- **推荐 URI**：
  - 鼓组：`query:Drums#FileId_4197`（`808 Core Kit.adg`）→ `Drum Buss`
  - 滑音 808：`query:Sounds#Bass:FileId_4062`（`808 Drifter.adg`）或 `query:Sounds#Bass:FileId_4093`（`Hip-Hop Sub Bass.adg`）→ `Saturator`
  - 冷峻键盘/暗钟：`query:Sounds#Piano%20&%20Keys:FileId_3874`（`Childhood Home Piano.adg`）、`query:Sounds#Piano%20&%20Keys:FileId_5781`（`Bellatine.adv`）
  - 暗黑 Pad：`query:Sounds#Pad:FileId_3919`（`Dark Corner Pad.adg`）→ `ValhallaVintageVerb`（`Mix: 0.30, Decay: 0.38, LowCut: 0.42`）
