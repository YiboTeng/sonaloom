---
name: compose-beat-from-brief
description: 【备选快捷模式】一次性根据用户的自然语言风格简报，直接生成完整的 BeatSpec v1.0 整曲并渲染至 Ableton Live 11。注意：启动新 Beat 创作时优先推荐人机交互逐层选样共创（co-create-beat），仅当用户明确要求一次性直接出完整成品时使用本 Skill。
---

# 从制作简报一次性生成完整伴奏（备选快捷模式 — One-Shot Full Beat）

> [!NOTE]
> **默认模式提示**：启动新创作时，请**优先向用户推荐人机交互逐层选样共创（`co-create-beat`）**，仅当用户选择“一次性直接生成完整伴奏”时走本流程。

## 最高创作原则（防过拟合与缝合怪）
1. **调性默认小调优先 + 情绪色盘高度统一**：除非用户显式要求明亮/大调风格，**默认优先使用小调（自然小调 / 弗里吉亚小调 / 和声小调）**契合暗黑悲伤忧郁审美；一首歌从头到尾共用**同一套情绪音色家族**，副歌抬升靠**同族音色叠厚/拓宽**，**严禁把暗黑忧郁 Pad 与仙气明亮 Pad 硬拼进同一首歌**。
2. **严禁堆砌花活过拟合**：Lo-Fi、Beat Switch、极端少轨、Trance Gate 等属于**按本次用户明确要求单选的可选风味**，不要为了展示功能而强行全塞进同一首曲子。
3. **核心骨干贯穿 + 减法编排（工业级结构矩阵）**：
   - 先确立 1 条最有情绪感染力的**核心和弦骨干（Anchor）**贯穿 `Intro → Hook → Verse → Bridge → Hook 2 → Outro`，绝不在不同段落里突然把核心和弦轨切没换陌生轨；
   - 标准工业编排矩阵（详阅 `docs/research/trap-arrangement-and-singable-melody-guide.md`）：
     - `Intro (4/8)`：骨干和弦 + 轻铺垫，无重鼓无 808，末 2 小节可接柔和反向吸入；
     - `Hook 1 / Hook 2 (8)`：能量全开（骨干 + 同族副歌宽层 + 完整可哼唱主旋律 + 硬鼓 + 贴合曲风的 808），**第 1 拍必落 Crash 砸实落点**；
     - `Verse A (8)`：**在 Hook 基础上做减法**——保留骨干和弦、精简鼓组、稀疏 808，撤出副歌宽层与高音主旋律给说唱让位；
     - `Verse B (4/8)`：悄然加回 1 层节奏键或 Open Hat 推升动量，结尾 1 拍抽鼓接过渡；
     - `Bridge / Pre-Hook (4)`：抽干鼓组与 808（可切 Reese 托底），末 2 小节接反向吸入丝滑砸回 Hook 2；
     - `Outro (4)`：抽干鼓组与 808，留骨干与温柔主旋律自然淡出。
4. **商业级主旋律 / Top-Line 核心原则（防过拟合，优先调用 Motif Vault `knowledge/motifs/dark_synth_trap_motifs.json`）**：
   - **单和弦聚焦 3–4 音 + 保留 `b6`/`9` 暗黑张力 + 避开硬撞车**：每个和弦内聚焦核心音并跨八度展开，保留暗黑小调色彩 `b6` 与 `9`（切忌洗成平淡的纯 `1-b3-5-b7`），并经 `lead_chord_clash` 自动防范根音/低音硬撞车；
   - **纯粹连贯的节奏发动机 + 清晰几何轮廓与闭环张力**：选用一种清晰可预期的核心律动（连贯歌唱曲线、等速宽分解、整齐 3-3-2 切分或自相似流动），具备明确方向感与末尾回扣闭环；
   - **主次频段分离 + 音色包络动作绑定**：优先通过 `sonaloom motif list / instantiate`（可附带 `--session` 自动和弦避撞）实例化母题并按需变奏。
5. **按曲风与律动动态选择 808 尾音形态（防一刀切过拟合）**：
   - 需要厚重拖尾压迫感（如慢速暗黑/太空 Trap）时，选用长延音预设 `operator_custom_808_sub`（`Decay=0.94, Sustain=0.72`）并给足时值；
   - 需要干脆弹跳、高频切分或清晰低频呼吸感（如 Bounce / Spinz / 快节奏切分）时，选用短尾渐弱预设 `operator_punchy_808_sub`（`Decay=0.56, Sustain=0.14`）。

---

## 本机原生合成器与创意 FX 速查

### 1. 同色盘原生手捏合成器配方（`instrument_preset`，设备 0 直控）
- **暗黑忧郁套组（高度统一，推荐互配）**：
  - `catalog://synth/drift`：`drift_dark_anchor_pad`（暗黑骨干和弦）、`drift_dark_swell_layer`（同族副歌暗宽叠层）、`drift_melancholic_lead`（忧郁歌唱性滑音 Lead）
  - `catalog://synth/analog`：`analog_dark_keys`（暗暖绒面节奏键）
- **太空迷幻 / Rage 补充套组**：
  - `catalog://synth/drift`：`drift_my_eyes_chords`、`drift_trance_dark_pad`
  - `catalog://synth/wavetable`：`wavetable_calabasas_supersaw`、`wavetable_yeat_motor_lead`、`wavetable_reese_sub`
  - `catalog://synth/operator`：`operator_niagara_glass_bell`、`operator_custom_808_sub`（长延音重击 808）、`operator_punchy_808_sub`（干脆渐弱短尾 808）
  - `catalog://synth/analog`：`analog_octane_pluck`

### 2. 效果器预设（`effects[].preset`）与基础卫生
- 所有 Pad / Keys / Lead 轨设置 `highpass_hz: 160–240`；808 与鼓组 `sends` 归零；
- 常用预设：`trap_drum_punch`、`808_warm_clip`、`808_yeat_grit`、`tube_harmonic_grit`、`wide_synth_halo`、`octane_delay_space`、`dark_tape_verb`、`j37_tape_warmth`、`my_eyes_lofi_cocoon`、`shimmer_ethereal_cloud`、`supermassive_space_wash`、`pumper_quarter_bounce`、`trance_gate_16th`、`lofi_bitcrush_grit`。
- 可选音频过渡：`audio_gen.kind = "reverse_swell"`（2 小节反向吸入 Riser，用 MIDI `60` 触发）。

---

## 标准执行步骤（附先听后交闭环）

1. 读取对应曲风 Playbook 与精选资产表（`knowledge/catalog/curated-catalog.json`），将 `BeatSpec` 保存至 `work/current_beat.json`（所有轨道名以 `SL_` 开头）。
2. 先执行 `--dry-run` 确认 `composition_lint` 无低级复制撞车告警：
   ```bash
   PYTHONPATH=src .venv/bin/python -m sonaloom.cli render work/current_beat.json --dry-run
   ```
3. 实时渲染至 Ableton Live 11：
   ```bash
   PYTHONPATH=src .venv/bin/python -m sonaloom.cli render work/current_beat.json
   ```
4. **交付前优先走一遍“真·听觉精雕闭环”**：邀请用户 5 秒 `Cmd+Shift+R` 导出初版 WAV，AI 亲耳听审自纠音色统一性、808 延音、旋律抓耳度与过渡顺滑度后再定稿。
