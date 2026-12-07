---
name: flip-audio-to-project
description: 【Entry B — Suno / Lyria 等 AI 音频 MIDI 工程化与重铸】将用户通过 Suno / Lyria / Udio 生成的伴奏音频用 htdemucs 剥离纯净旋律干声、精准测 BPM/调性/逐小节根音、用 Basic Pitch 清洗分轨为可编辑和声+主旋律 MIDI（同时保留原味+暗化音频切片），并重铸商业级硬鼓、808 与 40 小节 Ableton Live 11 可编辑分轨工程。
---

# Suno / Lyria 音频智能重铸与 MIDI 工程化（Entry B）

> [!TIP]
> **为什么这是突破“抓耳旋律天花板”的王牌入口？**
> 让 Suno / Lyria 等专业音频大模型负责你最看重的**抓耳旋律与商业氛围灵感**，再由 **SonaLoom** 接管后续全部工程化重铸：剥离糊掉的 AI 鼓与发虚低频、提取逐小节真实根音、生成干净可编辑的双轨 MIDI（和声底 + 高声部主旋律，随时可换 `Serum / Omnisphere / Keyscape`）、自动派生主歌暗化/半速切片，并重铸商业级硬鼓、808 与 40 小节工业编排。

---

## 标准协作流程（无需外部 API Key）

### Step 1（可选）：先给用户生成 Suno / Lyria 专用的暗黑小调纯伴奏 Prompt
当用户还没生成音频时，一键产出专供粘贴的纯伴奏 Prompt（默认小调优先，避免人声混入）：
```bash
PYTHONPATH=src .venv/bin/python -m sonaloom.cli flip-prompt --style dark_synth_trap --bpm 128 --key F# --scale minor
```
> [!IMPORTANT]
> **强制输出规范（用户明确偏好）**：每次向用户展示任何 Suno / Lyria / 音乐模型英文提示词时，**必须在每一段英文提示词正下方附带对应的中文翻译**（脚本 `flip-prompt` 也会同步返回 `*_zh` 中文字段），方便用户一眼核对情绪、音色与乐器指向后再复制或微调。

把提示词（含每段中文翻译）发给用户，让用户在 Suno（开启 **Instrumental**）或 Lyria 生成 1–3 个 `.mp3 / .wav` 后直接把本地路径喂回来。

---

### Step 2：根据用户需求选择重铸模式

#### 模式 A：直接 MIDI 工程化 + 一键生成 40 小节完整 Live 11 工程（默认推荐）
- **混合模式（`--mode hybrid`，推荐默认）**：保留 Suno/Lyria 顶级原味旋律切片（`SL_Flip_Audio_Hook` + 主歌自动暗化/半速切片 `SL_Flip_Audio_Verse`），**同时附带清洗后的双轨可编辑 MIDI**（`SL_Flip_MIDI_Chords` + `SL_Flip_MIDI_Top`，方便随时在 Live 11 拖入 `Serum / Omnisphere / Keyscape` 叠层或改音符），配全新商业硬鼓 + 咬合逐小节根音的 808 + 反向吸入过渡：
  ```bash
  PYTHONPATH=src .venv/bin/python -m sonaloom.cli flip "/path/to/suno_track.mp3" \
    --bars 8 --mode hybrid --drum-style trap --bass-tail long --verse-mode dark_lowpass --render
  ```
- **纯 MIDI 工程化模式（`--mode midi_only`）**：100% 脱离音频采样，全部转为纯净可编辑分轨 MIDI（`SL_Flip_MIDI_Chords` + `SL_Flip_MIDI_Top` + `SL_Drums_Core` + `SL_808_Sub` + 反向吸入 Riser）：
  ```bash
  PYTHONPATH=src .venv/bin/python -m sonaloom.cli flip "/path/to/suno_track.mp3" \
    --bars 8 --mode midi_only --drum-style rage --bass-tail punchy --render
  ```

#### 模式 B：与 Co-Create 无缝联动（3 段盲听三选一）
- 若用户一次喂进来 **3 首** Suno/Lyria 小样（或者只喂 **1 首**，让引擎自动切出 3 个不同黄金高光段落），加 `--cocreate --render` 直接推送到 Live 11 **Session View Scene 1 / 2 / 3** 供用户一键盲听对比：
  ```bash
  PYTHONPATH=src .venv/bin/python -m sonaloom.cli flip "/path/a.mp3" "/path/b.mp3" "/path/c.mp3" \
    --bars 8 --mode hybrid --cocreate --render
  # 用户听完选定后：
  PYTHONPATH=src .venv/bin/python -m sonaloom.cli lock <A|B|C>
  # 随后按常规 Co-Create 进入 Round 2（鼓+808 三选一）与 sonaloom expand --render！
  ```

---

## 常用精调参数速查
- `--bpm 136`：当音频自带复杂切分导致自动测速倍速/半速时，可手动锁定准确 BPM；
- `--start-sec 16.5`：手动指定从第几秒开始截取 8 小节黄金段（省略则自动按能量与旋律清晰度寻优）；
- `--verse-mode halftime`：把主歌音频切片切换为 **HalfTime 半速降八度**（Metro Boomin / Future 标志性主副歌反差）；
- `--bass-tail punchy`：切换为 Spinz 干脆短尾 808（默认 `long` 为厚重长尾 808）；
- `--skip-demucs`：如果用户喂进来的音频本身已经是纯单乐器无鼓无人声干声，跳过源分离提速 5×。
- **版权与目录卫生**：中间分离干声仅缓存于 `/tmp/sonaloom_flip/`，生成的切片 WAV 写入 Ableton `User Library/Samples/SonaLoom/`，**绝不向 git 仓库提交任何音频文件**。
