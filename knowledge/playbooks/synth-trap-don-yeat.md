# 曲风 Playbook：合成器 Trap（Don Toliver / Yeat 方向）

> **核心听感**：宽阔、失谐、带太空迷幻或工业未来感的现代合成器主干，搭配拳拳到肉的极简硬鼓与大能量 808 / Reese 低频底盘。

## 1. 两条代表子支线定位

| 子支线 | 代表参考 | BPM | 核心色彩 | 典型声部重心 |
| :--- | :--- | :---: | :--- | :--- |
| **Psychedelic Synth Trap** | Don Toliver（*No Idea*, *Tore Up*, *After Party*） | `134–146` | 迷幻、宽阔、暗暖、电影感 | 宽失谐模拟 Pad + 迷幻 Synth Keys + Reese Bass（前奏/主歌）切换重 808（副歌） |
| **Rage / Synth-Lead Trap** | Yeat（*Monëy so big*, *Sorry Bout That*, *Breathe*） | `142–156` | 冰冷、过载、高冲击、未来机械 | 锯齿波/FM 失谐 Lead Riff + 标志性 Bell 钟声点缀 + 过载跳动 808 + 极简硬 Clap/Hat |

## 2. 和声与调式规则
- **推荐调式**：`minor`（最稳）、`phrygian`（带异域暗黑张力，适合 Yeat 暗黑段）。
- **和弦进行**：保持 **2–4 小节强记忆循环**，忌复杂爵士频繁转调：
  - Don Toliver 太空迷幻：`i → bVI → bVII → i` 或 `i(add9) → bVI(maj7) → iv7 → v7`
  - Yeat Rage 极简冲击：`i5 → bVI5` 或单小调根音上方叠半音/五度持续音（`voicing: "open_wide"` 或 `"power"`）
- **声部处理**：Pad 轨优先用 `open_wide` 或 `upper_pad` 并加高切/低切混响，**绝不抢占 `250 Hz` 以下空间**。

## 3. 鼓组与低频写法
- **鼓组原则**：**旋律合成器越宽越厚，鼓组越要干脆极简**（呼应知识库“复杂旋律层配简单鼓组”）。
  - Clap/Snare 钉死在每小节第 `2.0` 拍（半速律动）；
  - Kick 走弹跳切分（如 `0.0, 1.5, 2.75` 或 `0.0, 0.75, 2.5`），避免连打发糊；
  - Hi-Hat 以紧致八分为底，仅在每 2/4 小节转折处点缀 1–2 处短促 `1/32` 碎镲滚奏（`step: 0.125`）。
- **低频策略（核心辨识度）**：
  - **Intro / Bridge**：可用持续翻滚的 **Reese Bass** 托起电影氛围；
  - **Hook**：切回重击 **808**，跟 Kick 重音对齐，在每 4/8 小节句尾用 `glide: true` 加五度或八度短滑音过门；
  - 音区控制在 `octave_range: [1, 2]`（主根音落在 `E1–A1` 区间冲击力最强）。

## 4. 段落结构与贴唱留白
- 推荐 16–32 小节骨架：`Intro (4小节，宽 Pad + Keys 或 Reese)` → `Hook A (4/8小节，全轨冲击)` → `Hook B (4小节，加高音 Lead/Bell 或开镲抬升 + 末尾 0.5 拍抽鼓)` → `Verse (8小节，撤出高频 Lead 与厚 Pad，只留暗 Keys + 鼓 + 精简 808 给说唱人声让出 300Hz–3kHz)`。

## 5. 本机 Ableton Live 11 Suite 实测推荐 URI 组合
- **鼓组**：`query:Drums#FileId_4197`（`808 Core Kit.adg`）→ `Drum Buss`
- **重 808**：`query:Sounds#Bass:FileId_4093`（`Hip-Hop Sub Bass.adg`）或 `query:Sounds#Bass:FileId_4062`（`808 Drifter.adg`）→ `Saturator`
- **Reese 铺底**：`query:Sounds#Bass:FileId_4102`（`Reese Bass Filtered.adg`）
- **宽合成器 Pad**：`query:Sounds#Pad:FileId_5297`（`Biig Saw Pad.adv`）或 `query:Sounds#Pad:FileId_3920`（`Dark Poly Pad.adg`）→ `ValhallaVintageVerb`（`Mix: 0.32, LowCut: 0.40`）
- **迷幻 Keys / Bell**：`query:Sounds#Synth%20Keys:FileId_3796`（`Dark Sky Keys.adg`）或 `query:Sounds#Synth%20Keys:FileId_3779`（`Basic Bell Keys.adg`）
- **Rage / 合成器 Lead**：`query:Sounds#Synth%20Lead:FileId_4941`（`Saw Stack.adv`）或 `query:Sounds#Synth%20Lead:FileId_5502`（`FM Glide Lead.adv`）→ `OTT`（`Depth: 0.25–0.35`）→ `ValhallaVintageVerb`（`Mix: 0.24`）
