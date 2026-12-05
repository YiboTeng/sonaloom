# 曲风 Playbook 2.0：Dark Trap（暗黑陷阱）

> **核心听感**：冰冷、电影悬疑感、极致留白、前干后湿 3D 纵深、克制而致命的深沉 808 重击（参考 Metro Boomin / 21 Savage / Future / Wheezy / Southside 标杆美学）。  
> **数据来源**：基于 [DarkTrap编曲深度调研报告.md](../../docs/research/DarkTrap编曲深度调研报告.md) 深度调研沉淀。

---

## 1. 核心基线与美学边界（与 Synth Trap 明确区分）

- **核心差异**：Synth Trap 靠“宽阔未来合成器墙 + 剧烈段落反差”赢速度感；Dark Trap 靠**“阴冷留白 + 半音压迫和声 + 复古/管弦乐暗化质感 + 干脸硬鼓对比湿冷后景”**赢悬疑压迫感。
- **BPM**：`128–144`（**`132–138 BPM`** 最具沉重威胁感），严格半速律动（Clap/Snare 稳钉 `2.0` 拍）。
- **调式（按阴暗压迫度排序）**：
  1. `phrygian`（核心 **`b2` 小二度**，最冷血街头压迫，如 E Phrygian 的 `E ↔ F`）
  2. `harmonic_minor`（核心 **`#7` 导音与 `b6–#7` 增二度**，哥特/电影配乐悬疑感）
  3. `minor`（通过 `i → bVI` 的 `5 → b6` 上方半音拉扯制造宿命感）
- **Swing**：`0.0–0.04`（保持冷峻、机械、毫不拖泥带水）。

---

## 2. 高级暗黑和声公式（杜绝口水流行进行）

| 情绪场景 | 罗马数字公式 | 示例（Am / Em） | 编曲与声部连接要点 |
| :--- | :--- | :--- | :--- |
| **Metro 哥特悬疑** | `i → bVI → V` | `Am → Fmaj7 → E`（或 `E7`） | 上层保持共同音 `E`，高音走 `C → C → B` 或 `A → A → G#` 半音下行 |
| **21 Savage 冷血极简** | `i → bII`（2 小节循环） | `Em → F`（或 `Em(add9) → Fmaj7/E`） | **低音死守根音踏板 `E`（Slash Chord）**，上层半音推拉，极度阴森 |
| **悬留未解压迫** | `i(sus2) → i → bVI(add9) → v` | `Asus2 → Am → Fadd9 → Em` | 用 `sus2` 二度摩擦悬住张力，等 808 砸下才落地 |
| **宿命阶梯下行** | `i → i/b7 → bVI → V` | `Cm → Cm/Bb → Ab → G` | 低音阶梯下行，上层平滑声部连接，避免生硬大跳 |

> **禁忌**：避免明亮的大七/十三和弦（如温暖 R&B 色彩）与高饱和塑料 Supersaw，以免冲淡阴暗压迫氛围。

---

## 3. 旋律与配器法则（“少即是多 + 水下暗化”）

1. **大面积休止留白**：4 小节旋律内**至少留出 40% 以上的空白**给说唱人声，切忌连绵不绝的音符流。
2. **3–4 音半音动机 + 蔡加尼克悬停铁律**：
   - 优先围绕 `5 → b6 → 5` 或 `1 → b2 → 1 → 5` 的窄音程半音拉扯写 2 小节阴暗 Motif，**句尾刻意悬停在 `5 / b6 / b2` 不落回主音**，形成无限循环压迫上瘾感；
   - 重音切分错开正拍，仅在第 4 小节结尾加 1 次高八度或小六度大跳制造寒意，绝不机械爬音阶。
3. **Half-Speed（半速水下暗化）与磁带做旧思维**：
   - 副旋律或复古钢琴降八度、拉长时值、加低通滤镜削掉 `2.5–4.5 kHz` 以上尖刺高频，并可叠 `catalog://fx/abbey_road_j37_tape_stereo`（`preset: "j37_tape_warmth"`）或 `catalog://fx/retro_fi_stereo`（`preset: "my_eyes_lofi_cocoon"`）增加模拟暗旧质感，只把清亮空气留给极干的 Hi-Hat 与主唱。
4. **前干后湿 3D 纵深**：
   - **前景（极干贴脸）**：Clap / Kick / Hi-Hat / 808 零混响发送（`sends` 归零），高瞬态直接打脸；
   - **后景（极湿阴冷）**：暗钢琴 / 冷钟 / 暗弦乐 Pad 挂长混响 + 轻附点八分延迟，推远到黑暗隧道深处。

---

## 4. 鼓组、808 与混音基线

- **鼓组（稀疏、利落、致命）**：
  - Clap/Snare 钉死 `2.0` 拍；
  - Hi-Hat 以冰冷紧致 2-step 八分为底，不要乱堆浮夸炫技滚奏；仅在每 2 或 4 小节末尾插一次**突然降音高或骤停的三连音/1/32 短滚奏**；
  - 进副歌前务必使用 `dropout_last_beats: 1.0` 制造 1 拍彻底冷场。
- **808 与 Kick 分工**：
  - **808 重在“稳、深、狠”**：紧扣根音与 `b6` 音做长延音重击（`octave_range: [1, 2]`），极少浮夸高八度乱跳，只在 8 小节换段前偶发短促半音/五度滑音；挂 `Saturator` 少量软削波增强 `100–250 Hz` 穿透力；
  - **Kick 选择性点射**：不必每个 808 音符都叠 Kick，仅在最关键砸头重拍（如 `0.0`、`2.75`）叠 Kick 补瞬态，让 808 自身呼吸。
- **强制频段清理（对齐 `sonaloom verify`）**：
  - **所有旋律/钢琴/暗 Pad 轨强制 `highpass_hz: 180–250`**（复古暗钢琴与暗 Pad 极易堆积低中频，必须狠切，保证 `150–400 Hz` 占比远低于 `18%`）；
  - 主 Sub 严锁单声道（`<120 Hz` 相关性 `>= 0.90`）。

---

## 5. 段落结构与本机 Ableton Live 11 Suite `catalog://` 推荐配方

- **推荐 16–24 小节骨架**：
  - `Intro (4 小节)`：暗钢琴或冰冷 Bell 独奏（可叠低通暗化）+ 末拍冷场抽空；
  - `Hook (8 小节)`：重 808 + 极干硬鼓砸入 + 暗 Pad 铺底（后景阴冷）+ 极稀疏 Whistle/Flute 点缀；
  - `Verse (8 小节)`：撤掉暗 Pad 与点缀副旋律，只留核心 3–4 音极简暗动机 + 极干鼓组 + 稀疏稳重 808，把中频完全交给人声。
- **本机精选 `catalog://` 音色与效果链**：
  - **鼓组**：`catalog://drums/808_core_kit` → `catalog://fx/drum_buss`（提 `Transients` 与少量 `Crunch`），`sends` 归零
  - **重 808**：`catalog://bass/hip_hop_sub_bass` 或 `catalog://bass/sub_808_pitch_boom` → `catalog://fx/saturator`（轻度软削波），`sends` 归零
  - **暗钢琴 / 冰冷钟声（主记忆层）**：`catalog://keys/childhood_home_piano`、`catalog://keys/bellatine`、`catalog://keys/dark_sky_keys`
    - 混音：`highpass_hz: 200` + 低通暗化（`3.0–4.5 kHz`）+ `catalog://fx/valhalla_vintage_verb`（`Mix: 0.32–0.40, Decay: 0.42, LowCut: 0.44`）+ 轻 `catalog://fx/valhalla_delay`
  - **暗氛围铺底**：`catalog://pad/dark_corner_pad` 或 `catalog://pad/dark_poly_pad`
    - 混音：`highpass_hz: 220` + `sends: {"A": 0.30}`
  - **Wheezy 式阴冷点缀（每 4 小节只出现 1–2 次）**：`catalog://lead/air_flute_magnus` 或 `catalog://lead/synthetic_flute`（`highpass_hz: 250`，挂长混响退入后景）
