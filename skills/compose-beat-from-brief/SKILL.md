---
name: compose-beat-from-brief
description: 根据用户的自然语言风格简报，读取曲风 Playbook 2.0 与精选资产索引，产出商业级音乐性的 BeatSpec v1.0 JSON 并自动渲染至 Ableton Live 11。
---

# 从制作简报正向编曲（Entry A）

## 职责分工
- **Agent（你）负责全部音乐创意与审美决策**：定 BPM、调式、制作人风味子支线、和弦走向与斜杠转位、鼓组骨架与抽空、旋律/808 强记忆点 Motif、段落动态起伏，并从 `curated-catalog.json` 挑选 `catalog://` 音色与语义效果预设。
- **SonaLoom Python 确定性引擎负责精密执行**：解析 `catalog://` URI、平滑声部连接（`smooth_voice_leading`）、切分脉冲/分解琶音（`pulse_steps` / `arp_pattern`）、倚音/叠层/呼吸力度（`grace_from` / `layer_intervals` / `velocity_contour`）、Swing 与滚奏展开、调式吸附与 Legato 滑音、双高低通挂载、效果器语义预设写入，以及清理旧 `SL_` 轨并写入 Ableton Live 11。

## 商业级音乐性硬性铁律（严禁违背）

1. **和声拒绝呆板柱式四和弦**：
   - 优先 2–4 小节强记忆循环，善用斜杠低音转位（如 `"Fmaj7/E"`、`"Cm/Bb"`）与 `smooth_voice_leading: true`；
   - 节奏键/合成器轨优先用 `pulse_steps`（如 `[0.0, 0.75, 1.5, 2.5, 3.25]` + `gate: 0.72`）或 `arp_pattern`（`"up"` / `"down"` / `"up_down"`）做出律动弹性，仅把长音留给宽 Pad 轨。
2. **旋律严禁机械爬楼梯（音阶连跑）**：
   - **先定节奏与休止留白，再填音高**：2 小节一个强节奏断奏 Motif（至少留出 35%–45% 空白），第 4 小节只做尾音变化（A → A' → A → B）；
   - 优先使用 **半音摩擦（`1 ↔ b2` Phrygian、`5 ↔ b6` 小调张力）与五度/八度大跳**，并用 `grace_from`、`layer_intervals`、`velocity_contour` 增强表现力。
3. **段落严禁“从头到尾全轨铺满”**：
   - 必须构建清晰能量曲线：例如 `Intro`（单音 Riff 或暗化 Pad 独奏，无鼓）→ `Hook A`（重 808 + 硬鼓 + 宽合成器砸落）→ `Verse`（抽掉厚 Pad 与高频 Lead 给说唱让出 `400 Hz – 3 kHz` 贴唱空间）→ `Bridge`（抽干鼓组与低频，切入 `lowpass_hz: 1200–1600` 暗化滤波桥 + `dropout_last_beats` 静默悬念）→ `Hook B`（叠加高频 Bell/Choir 二次爆发）。
4. **混音与声场卫生零妥协（对齐实测商业基准）**：
   - **所有 Pad / Keys / Lead 轨强制设置 `highpass_hz: 160–220`**，把 `150–400 Hz` 能量死控在干净区间；
   - **暗化/滤波桥轨使用 `lowpass_hz`**（如暗钢琴 `3500–4500`，水下滤波桥 `1200–1500`）；
   - 善用经过 Live 11 实机标定的语义效果预设 `preset`：
     - 808 轨：`catalog://fx/saturator` + `preset: "808_warm_clip"` 或 `"808_yeat_grit"`（`sends` 归零保持单声道紧致）
     - 鼓组轨：`catalog://fx/drum_buss` + `preset: "trap_drum_punch"`（`sends` 归零保持贴脸干脆）
     - 宽合成器：`catalog://fx/chorus_ensemble` + `preset: "wide_synth_halo"`
     - 空间延迟/混响：`catalog://fx/valhalla_delay` + `preset: "octane_delay_space"`、`catalog://fx/valhalla_vintage_verb` + `preset: "dark_tape_verb"`

## 标准执行步骤

1. **解析需求并读取对应曲风 Playbook 2.0**：
   - 合成器 Trap（Don Toliver *OCTANE* / Yeat / Travis Scott / Rage）→ `knowledge/playbooks/synth-trap-don-yeat.md`
   - Dark Trap（Metro Boomin / 21 Savage / Future）→ `knowledge/playbooks/dark-trap.md`
   - Memphis → `knowledge/playbooks/memphis.md`
   - Drill（UK / NY / Sexy）→ `knowledge/playbooks/drill.md`
2. **查阅本机精选资产表选音色**：
   - 读取 `knowledge/catalog/curated-catalog.json`（或运行 `PYTHONPATH=src .venv/bin/python -m sonaloom.cli catalog list`）；
   - 在 `BeatSpec` 中统一使用 `catalog://` 语义引用（如 `"catalog://drums/808_core_kit"`、`"catalog://fx/chorus_ensemble"`），不手写原始 `FileId_xxxx`。
3. **编写合规的 `BeatSpec v1.0` JSON**（契约见 `schemas/beat-spec.schema.json`，标杆范例见 `knowledge/examples/synth_trap_octane_yeat.json`）：
   - 所有轨道 `name` **必须以 `SL_` 开头**（渲染器自动清理旧 `SL_` 轨，绝不触碰非 `SL_` 轨道）；
   - 将生成的 JSON 保存到 `work/current_beat.json`。
4. **先做离线预检（`--dry-run`）**：
   ```bash
   PYTHONPATH=src .venv/bin/python -m sonaloom.cli render work/current_beat.json --dry-run
   ```
5. **实时渲染到 Ableton Live 11**：
   ```bash
   PYTHONPATH=src .venv/bin/python -m sonaloom.cli render work/current_beat.json
   ```
   - 默认自动删除旧 `SL_` 轨道并重建；如用户要求保留旧轨，附加 `--keep-existing`。
