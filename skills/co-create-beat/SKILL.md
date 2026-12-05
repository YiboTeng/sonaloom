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
  - 用户在 Live 11 Session 视图最右侧 Master 栏，**只需点一下第 1 / 2 / 3 行 Scene 播放三角**，即可在当前已有伴奏的真实语境里无缝盲听对比 A / B / C！

---

## 标准 5 步共创流程

### Round 0：风格方向确认（文字 3 选 1，不盲目出音）
先根据用户模糊想法，给出 **3 张极简风格卡片**（BPM、调性、核心气质、参考听感）供用户选定或微调：
- 例：
  - **风格 1（暗黑深邃合成器 Trap）**：`124 BPM · G Minor` · 忧郁厚重暗暖 Pad + 重长尾 808 + 歌唱性忧郁 Lead（Don Toliver / Metro 深夜氛围）
  - **风格 2（高压工业机械 Rage / Yeat）**：`136 BPM · F# Minor` · 饱和锯齿和弦 + 失真硬推 808 + 颗粒推进引擎 Lead（Yeat / Ken Carson 高能压迫）
  - **风格 3（冷冽太空迷幻旋律 Trap）**：`122 BPM · D Minor` · 宽阔微湿星海和弦 + 催眠律动鼓点 + 抓耳慢速玻璃/合成器 Hook（Travis Scott 深夜太空感）

> 确认风格与是否用**人机交互共创（推荐）**后，立即进入 Round 1！

---

### Round 1：确立核心和弦与情绪色盘（`stage: "chords"`，`mode: "tracks"`）
- **为什么用 `mode: "tracks"`**：这一轮不仅比和弦进行，更是在比**整首歌的音色质感与情绪底色**（3 个不同合成器配方各自独立成轨，分别只落在 Scene 1 / 2 / 3）。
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
- **使用 `mode: "slots"`**：共用同一套鼓组 + 长延音 808 双轨（`operator_custom_808_sub`），把 A / B / C 三套截然不同的律动分别填进 Scene 1 / 2 / 3（此时已锁定的和弦会自动叠在每一行一起响！）：
  - **A（稳健催眠重拍）**：经典 Trap 强拍稳落，808 长尾稳拖（`2.5–3.75` 拍），干净留白给说唱
  - **B（弹跳切分 Bounce）**：反拍 Kick 推拍 + 紧凑三连音 Hi-Hat Roll + 808 尾拍轻滑音呼应
  - **C（半拍极简狠压）**：克制极简鼓点 + 超重长延音低频压迫 + 808 跨小节滑音拉扯
- 写入 `work/round2_drums_808.json` 并推送试听 → 等待用户盲听选定 → 执行 `lock`：
  ```bash
  PYTHONPATH=src .venv/bin/python -m sonaloom.cli audition work/round2_drums_808.json
  # 用户选择后：
  PYTHONPATH=src .venv/bin/python -m sonaloom.cli lock <A|B|C>
  ```

---

### Round 3：主角抓耳旋律 / Lead（`stage: "lead"`，`mode: "slots"` 或 `"tracks"`）
- **核心秘诀（拒绝平庸零碎点音）**：在同一套已锁定的和弦+鼓组色盘上，把 A / B / C 做成**节奏型与落点截然不同的 3 种“可哼唱”流派**：
  - **A（长短交错歌唱式）**：长音拖腔配级进经过音与滑音，像人声副歌一样好哼（问句–答句结构）
  - **B（反拍切分记忆点 Hook）**：强切分反拍落点、短促干脆、极具辨识度的短乐句动机重复
  - **C（连绵快速琶音 / 律动驱动）**：16 分音符流动琶音或节奏音型，给副歌注入强烈推进感与张力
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
