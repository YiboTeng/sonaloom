---
name: co-create-beat
description: 【默认首选创作模式】人机交互逐层选样共创 Beat：先与用户敲定风格方向，再按“和弦骨架 → 鼓组+808律动 → 主角旋律”逐层在 Ableton Live 11 Session View 推送 A/B/C 三版 4–8 小节高辨识度备选小样，点击 Scene 1/2/3 一键盲听择优，锁定黄金 Loop 后一键展开为 40 小节完整工业编排。当用户想启动新 Beat 创作、做小样选歌、共创伴奏时优先使用本 Skill。
---

# 人机交互逐层共创 Beat（首选默认模式 — Co-Create）

> [!IMPORTANT]
> **创作入口双模式引导规则**：
> 每当用户启动一次新的 Beat 创作且未明确指定模式时，**优先推荐本模式（1. 人机交互逐层选样共创，默认推荐）**，同时保留 **2. 一次性直接生成完整伴奏（`compose-beat-from-brief`）** 作为快捷备选。

---

## 核心理念：把“说不清的好听感觉”变成“点 3 下盲听单选”

不要试图一轮猜中整首 40 小节伴奏！把创作拆成 **4 轮高辨识度微实验**，每轮只聚焦 1 个核心音乐维度的 **A / B / C 三选一**：
- **Ableton Live 11 Session View Scene 对齐交互（零手动 Mute/Solo）**：
  - `sonaloom audition` 会自动把所有**已锁定轨道**同步铺满 Scene 1/2/3 行，并把本轮 **A / B / C** 精准对齐到 **Scene 1 / Scene 2 / Scene 3**；
  - **Live 11 实时表头闭环自动定标 + 试听聚光灯（彻底杜绝饱和 Pad/808 淹没单音 Lead）**：由于不同合成器与插件（如 `HG-2MS`、`Saturator`）隐藏增益差异可达 `10–15 dB`，`sonaloom audition` 与 `lock` 默认自动执行 **2 轮实时表头闭环定标**（`auto_level_cocreate_session`），按真实输出表头阶梯自动收推子（试听态：主角 Lead `0.74` > Drums `0.64` > 808 `0.56` > Chords/Pad `0.44`；锁定后自动恢复正常初混表头阶梯：Drums `0.76` / Lead `0.73` / 808 `0.68` / Chords `0.54`），也可随时运行 `sonaloom level` 手动重校准！
  - 用户在 Live 11 Session 视图最右侧 Master 栏，**只需点一下第 1 / 2 / 3 行 Scene 播放三角**，即可在当前已有伴奏的真实语境里无缝盲听对比 A / B / C！

---

## 标准 5 步共创流程

### Round 0：风格方向确认（文字 3 选 1，不盲目出音）
- **调性默认偏好（用户长期审美硬规则）**：除非用户本次显式要求大调/明亮风格，否则**绝大部分创作默认选择小调**（自然小调 / 弗里吉亚小调 / 和声小调，贴合暗黑、悲伤、忧郁氛围）——**每次给出 3 个风格或和弦备选时，至少 2 个（乃至全部 3 个）必须是小调**！
- 先根据用户想法给出 **3 张极简风格卡片**（BPM、小调调性、核心气质、参考听感）供用户选定或微调：
- 例：
  - **风格 1（暗黑深邃合成器 Trap）**：`124 BPM · G Minor` · 忧郁厚重暗暖 Pad + 重长尾 808 + 歌唱性忧郁 Lead（Don Toliver / Metro 深夜氛围）
  - **风格 2（高压工业机械 Rage / Yeat）**：`136 BPM · F# Minor` · 饱和锯齿和弦 + 失真硬推 808 + 颗粒推进引擎 Lead（Yeat / Ken Carson 高能压迫）
  - **风格 3（冷冽太空迷幻旋律 Trap）**：`122 BPM · D Minor` · 宽阔微湿星海和弦 + 催眠律动鼓点 + 抓耳慢速玻璃/合成器 Hook（Travis Scott 深夜太空感）

> 确认风格与是否用**人机交互共创（推荐）**后，立即进入 Round 1！

---

### Round 1：确立全曲核心锚点（灵活开局：`stage: "chords"` 或 `"main_motif"`，`mode: "tracks"`）
- **不僵化锁死开局形态（防过拟合）**：根据 Round 0 选定的曲风灵活决定 Round 1 的主角形态：
  - 若偏向氛围/太空/重型和弦墙（如 *Trance* / *Call Back* / *MY EYES*），Round 1 先选 **核心和弦与情绪色盘**（3 个不同合成器配方各自独立成轨，分别落在 Scene 1 / 2 / 3）；
  - 若偏向强主旋律/极简钩子驱动（如 *FWU* / *I KNOW ?* / *Prague*），Round 1 可直接给出 **3 版能单轨撑起全场的“核心主旋律/主 Riff”**，后续按需再决定是否叠一层极轻暗空气 Pad。
- **设计 A / B / C 正交差异**（必须在同一风格框内，绝不做违和缝合）：
  - **A**：暗暖稳重持续型（如 `drift_dark_anchor_pad` 长音厚垫，忧郁下坠进行）
  - **B**：律动脉冲/绒面节奏型（如 `analog_dark_keys` 带 `pulse_steps` 或切分呼吸感，更有律动推力）
  - **C**：张力悬浮/暗色宽阔型（如 `drift_trance_dark_pad` 或 `wavetable` 低通暗涌，强小二度/大七悬停情绪）
- 写入 `work/round1_chords.json`，带 `--fresh` 开启全新会话（自动清理旧歌 `SL_` 轨，不动用户自定义轨）：
  ```bash
  PYTHONPATH=src .venv/bin/python -m sonaloom.cli audition work/round1_chords.json --fresh
  ```
- **停下来让用户听！** 告诉用户：点击 Live 11 Session View 最右侧 **Scene 1 / 2 / 3** 试听 A / B / C，只需回复选哪个（也可说“都差点意思，想要更暗/更慢/换个进行”直接重抽，或“要 A 的音色配 B 的节奏”）。
- 用户选定后立即锁定（清理 `SL_Aud_` 临时轨，保留唯一胜出轨）：
  ```bash
  PYTHONPATH=src .venv/bin/python -m sonaloom.cli lock <A|B|C>
  ```

---

### Round 2：耦合鼓组 + 808 律动骨架（`stage: "drums_808"`，`mode: "slots"`）
- **为什么鼓组和 808 必须绑在一起选**：Kick 与 808 的落点耦合（同落共振 vs 错位摇摆）决定了整首歌的 Bounce 灵魂，拆开选极易违和。
- **使用 `mode: "slots"` 或 `"tracks"`**：按当前曲风需要自由搭配**干脆渐弱短尾 808（`operator_punchy_808_sub`）**或**长延音重击 808（`operator_custom_808_sub`）**，甚至可在 A/B/C 中直接给出短尾弹跳 vs 长尾重压的真实对比（此时已锁定的和弦会自动叠在每一行一起响！）：
  - **A（稳健重拍）**：经典 Trap 强拍稳落，稳重耐听、干净留白给说唱
  - **B（弹跳切分 Bounce）**：反拍 Kick 推拍 + 紧凑 Hi-Hat Roll + 更干脆/灵动的 808 切分与跳音
  - **C（极简狠压）**：克制极简鼓点 + 深沉低频压迫 + 跨小节滑音拉扯
- 写入 `work/round2_drums_808.json` 并推送试听 → 等待用户盲听选定 → 执行 `lock`：
  ```bash
  PYTHONPATH=src .venv/bin/python -m sonaloom.cli audition work/round2_drums_808.json
  # 用户选择后：
  PYTHONPATH=src .venv/bin/python -m sonaloom.cli lock <A|B|C>
  ```

---

### Round 3：主角抓耳旋律 / Top-Line（`stage: "lead"`，遵循“4 大普适旋律原理”并调用 Motif Vault）
- **4 大普适旋律原理（去过拟合总纲 — 既不盲目追求零碎假切分，也不克隆特定某几首歌）**：
  1. **单一、纯粹、流畅的节奏发动机（Rhythmic Coherence）**：每一套候选旋律只使用一种清晰可预期的核心律动（如连贯歌唱曲线、等速宽分解、清晰 3-3-2 切分、或自相似流动瀑布），**严禁把 `.25 / .75` 碎拍与随机空拍胡乱拼成支离破碎的断续点音**；
  2. **单和弦内聚焦 3–4 核心音 + 保留 `b6` / `9` 暗黑张力 + 自动和弦避撞**：每个和弦内部聚焦 3–4 个核心音并跨八度展开，保留小调灵魂色 `b6` 与 `9`（**严禁把暗黑小调洗成平庸明亮的纯 `1-b3-5-b7` 电梯琶音**），同时传入 `--session work/cocreate_session.json` 自动避开对根音/斜杠低音的小二度与三全音硬撞车；
  3. **清晰的几何轮廓 + 循环闭环牵引力（Directional Contour & Loop Gravity）**：必须有明确的上下重心走向（攀升、拱形、平行小调平移或跨八度递进），并在小节/循环末尾停在带牵引张力的音（如 `b7`、`9`、`5`）让耳朵自然被拉回下一轮第 1 拍；
  4. **主次分明的频段与音色动作绑定**：若已有宽厚 Pad，Lead 在音区与包络上与 Pad 清晰分层；连贯曲线配顺滑单音 Glide，宽分解配复古延音键琴，高速流动配短音头拨弦+混响。
- **执行方式**：用 `sonaloom motif list / instantiate --session work/cocreate_session.json` 从 8 套聚焦 3–4 音级的通用母题（`knowledge/motifs/dark_synth_trap_motifs.json`）生成与当前已锁定和弦 **0 撞车** 的 3 套流派正交备选，推入 Live 11 并经实时表头闭环定标供用户盲听三选一！
- 如果用户听完 3 个都不够抓耳，**无需妥协，直接根据用户一句直觉反馈（如“太碎了”“想要音高再高一点、更悲伤一点”）重新生成一轮 `audition` 覆盖临时试听轨**，直到用户真心点头再 `lock`！
  ```bash
  PYTHONPATH=src .venv/bin/python -m sonaloom.cli audition work/round3_lead.json
  # 满意后锁定：
  PYTHONPATH=src .venv/bin/python -m sonaloom.cli lock <A|B|C>
  ```

---

### Round 4：可选点缀层 & 一键工业级整曲展开（`expand`）
- 黄金 4–8 小节 Loop 已经完全戳中用户审美！询问用户：
  1. 是否再叠加一轮可选点缀层（如副歌宽叠层 / Counter Melody，同样 3 选 1）；
  2. 或**直接一键展开为 40 小节完整商业结构**：
     ```bash
     PYTHONPATH=src .venv/bin/python -m sonaloom.cli expand --out work/expanded_beat.json --render
     ```
- `expand` 会自动以用户锁定的黄金 Loop 为副歌核心，按工业级减法矩阵派生：
  - `Intro (4)`：骨干和弦 + 自动 2 小节 `reverse_swell` 反向吸入过渡；
  - `Hook 1 (8)`：全员齐发 + 第 1 拍自动砸落 Crash；
  - `Verse A (8)`：保留骨干和弦，自动精简鼓组 & 稀疏化 808、撤出高音 Lead 为说唱腾出呼吸空间；
  - `Verse B (4)`：加回 Open Hat 与末拍抽鼓动量推升；
  - `Bridge / Pre-Hook (4)`：抽干鼓组与 808 + 自动反向吸入撞回副歌；
  - `Hook 2 (8)` → `Outro (4)` 自然淡出。
- 展开渲染后，如有局部微调需求，直接用 `sonaloom tweak` 原地热更新或 `sonaloom render --only-track` 单轨替换即可。

---

## Round JSON 结构规范（速查）

```json
{
  "session": {
    "title": "SL_Midnight_CoCreate",
    "genre": "dark_synth_trap",
    "bpm": 124,
    "key_root": "G",
    "scale": "minor",
    "swing": 0.03,
    "loop_bars": 4,
    "mode": "vocal_ready_beat"
  },
  "stage": "chords",
  "mode": "tracks",
  "options": {
    "A": {
      "label": "暗暖长音厚垫",
      "tracks": [
        {
          "id": "chords",
          "name": "SL_Chords_Anchor",
          "instrument_uri": "catalog://synth/drift",
          "instrument_preset": "drift_dark_anchor_pad",
          "volume_db": -6.0,
          "highpass_hz": 180.0,
          "effects": [{"uri": "catalog://fx/reverb/valhallavintageverb", "preset": "dark_tape_verb"}]
        }
      ],
      "patterns": {
        "chords_a": {
          "kind": "chords",
          "bars": 4,
          "events": [
            {"symbol": "Gm9", "start": 0.0, "duration": 4.0, "velocity": 82},
            {"symbol": "Ebmaj7", "start": 4.0, "duration": 4.0, "velocity": 80},
            {"symbol": "Cm9", "start": 8.0, "duration": 4.0, "velocity": 80},
            {"symbol": "D7", "start": 12.0, "duration": 4.0, "velocity": 82}
          ],
          "modifiers": {"smooth_voice_leading": true}
        }
      },
      "clip_map": {"chords": "chords_a"}
    },
    "B": { "...": "..." },
    "C": { "...": "..." }
  }
}
```
- `mode="tracks"` 时，A / B / C 各自的 `tracks` 可使用完全不同的合成器、预设与 FX；
- `mode="slots"` 时，A / B / C 共用 `options.A.tracks` 定义的轨道（支持多轨耦合，如 `drums` + `bass808`），各自提供不同的 `patterns` 与 `clip_map`。
