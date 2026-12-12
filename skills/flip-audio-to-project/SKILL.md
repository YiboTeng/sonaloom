---
name: flip-audio-to-project
description: 【Entry B — Suno / Lyria 等 AI 音频纯 MIDI 工程化】将用户通过 Suno / Lyria / Udio 生成的伴奏音频用 htdemucs 分轨、高精度锁准 BPM 与小节第 1 拍、用 Basic Pitch 清洗分轨为可编辑和声+主旋律 MIDI 主力轨，搭配商业硬鼓、锁根音 808 与 40 小节 Ableton Live 11 可编辑分轨工程；可选保留一条默认静音的原曲参考轨（绝不作为主力轨、不参与混音与自动定标）。
---

# Suno / Lyria 音频纯 MIDI 工程化（Entry B）

> [!TIP]
> **核心定位（用户明确原则）**：本模块的目标是将 AI 音乐模型生成的成品音频**彻底 MIDI 工程化**（主力音轨 100% 为可编辑 MIDI + 独立音源，方便在 Live 11 中随时改音符、换 `Serum / Omnisphere / Keyscape` 与精细混音）。
> - **绝不**将原音频采样作为主力音轨发声；
> - 默认附带严格对拍的**分轨原曲参考轨**（由 `htdemucs` 4 轨源分离：`SL_Ref_Other` 伴奏乐器 / `SL_Ref_Drums` 鼓组 / `SL_Ref_Bass` 低音 / `SL_Ref_Vocals` 人声，无声轨自动跳过，保持原曲一致增益比例且**全部默认静音 `mute=True`、`is_reference=True`**），仅供需要时单听或组合取消静音做 A/B 对照；**工程中其他音轨的编排、音量、混音、按源比例自动定标与体检一律不受参考轨影响**。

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

### Step 2：根据用户需求选择工程化模式

#### 模式 A：直接 MIDI 工程化 + 一键生成 40 小节完整 Live 11 工程（默认推荐）
- **纯 MIDI 主力 + 默认静音原曲参考轨（`--mode midi_with_ref`，默认）**：全部主力乐器为可编辑 MIDI（`SL_Flip_MIDI_Chords` 和声底 + `SL_Flip_MIDI_Top` 高声部主旋律 + `SL_Drums_Core` 商业硬鼓 + `SL_808_Sub` 逐小节锁根音 808 + 反向吸入过渡），额外附带 1 条默认静音的 `SL_Flip_Ref_Audio` 供随时对照（完全不参与混音）：
  ```bash
  PYTHONPATH=src .venv/bin/python -m sonaloom.cli flip "/path/to/suno_track.mp3" \
    --bars 8 --mode midi_with_ref --drum-style trap --bass-tail long --render
  ```
- **无参考轨纯净模式（`--mode midi_only`）**：不生成参考音频轨，工程内 100% 仅包含 MIDI 乐器轨与过渡音效：
  ```bash
  PYTHONPATH=src .venv/bin/python -m sonaloom.cli flip "/path/to/suno_track.mp3" \
    --bars 8 --mode midi_only --drum-style rage --bass-tail punchy --render
  ```

#### 模式 B：与 Co-Create 无缝联动（3 段盲听三选一）
- 若用户一次喂进来 **3 首** Suno/Lyria 小样（或者只喂 **1 首**，让引擎自动切出 3 个不同黄金高光段落），加 `--cocreate --render` 直接以纯 MIDI 主力推送到 Live 11 **Session View Scene 1 / 2 / 3** 供用户一键盲听对比（参考轨同样默认静音且不参与自动定标）：
  ```bash
  PYTHONPATH=src .venv/bin/python -m sonaloom.cli flip "/path/a.mp3" "/path/b.mp3" "/path/c.mp3" \
    --bars 8 --mode midi_with_ref --cocreate --render
  # 用户听完选定后：
  PYTHONPATH=src .venv/bin/python -m sonaloom.cli lock <A|B|C>
  # 随后按常规 Co-Create 进入 Round 2（鼓+808 三选一）与 sonaloom expand --render！
  ```

---

## 常用精调参数速查
- `--bpm 136`：当音频自带复杂变速/rubato 需要手工锁定曲速时可显式指定；
- `--start-sec 16.5`：手动指定从第几秒开始截取 8 小节黄金段（省略则自动按小节第一拍网格 + 局部强拍吸附寻优）；
- `--bass-tail punchy`：切换为 Spinz 干脆短尾 808（默认 `long` 为厚重长尾 808）；
- `--skip-demucs`：如果用户喂进来的音频本身已经是纯单乐器无鼓无人声干声，跳过源分离提速 5×。
- **版权与目录卫生**：中间分离干声与扒谱切片仅缓存于 `/tmp/sonaloom_flip/`，参考轨 WAV 写入 Ableton `User Library/Samples/SonaLoom/`，**绝不向 git 仓库提交任何音频文件**。
