---
name: refine-ableton-session
description: 作曲级与混音级双闭环精修：支持引导用户导出 WAV 由 AI 亲耳听审自评、频谱体检、原地拧原生合成器/FX 旋钮（tweak --device 0），以及单轨精准重写 MIDI（--only-track）。
---

# 伴奏听觉审评与双层精修（作曲级 + 混音级）

## 核心原则
- **告别“蒙眼改曲”**：凡是精雕旋律、律动或音色质感，优先引导用户 **5 秒导出一段立体声 WAV**，由 AI **一边跑定量频谱体检、一边用多模态音频能力亲耳听审自己的成品**，逐条指出旋律呆板、声部打架或音色单薄处再定向修改；
- **改音色/滤镜/音量/空间用 `tweak` 原地热更新（0.1 秒生效）**：支持 `--device 0` 直接拧 Live 11 原生合成器（`Drift` / `Wavetable` / `Analog` / `Operator`）的滤波、失谐、漂移与包络，也支持 `--device 1+` 拧效果器；
- **重写单轨旋律/对位/808/鼓点用 `render --only-track <id>`**：只替换那 1 条 `SL_` 轨，其余轨道与非 `SL_` 用户轨绝对不动。

---

## 一、听觉闭环：导出 WAV 亲耳听审 + 频谱体检

### 1. 主路径：引导用户 10 秒手动导出立体声 WAV
1. 在 Ableton Live 11 Arrangement 视图框选要精雕的段落（如 1–17 小节或高潮 8 小节）；
2. 按 **`Cmd + Shift + R`** 打开导出窗口；
3. 确认 `Rendered Track` = **`Master`**、`File Type` = **`WAV`**，导出为 `work/bounce.wav`；
4. 把文件路径交给 AI，AI 同时执行两步审评：
   - **定量硬指标体检**：
     ```bash
     PYTHONPATH=src .venv/bin/python -m sonaloom.cli verify work/bounce.wav --mode vocal_ready_beat
     ```
   - **AI 多模态亲耳听审（作曲级自检清单）**：直接用 `read_file` 听审导出的 WAV，按 4 项严格自评：
     1. *旋律抓耳度*：主角 Motif 是否有清晰切分与记忆点？有没有呆板重复或无呼吸爬楼梯？
     2. *声部对话*：和弦、主角、副旋律是否真正错开音区与拍点（Call & Response），还是糊成一团？
     3. *音色与空间*：原生合成器滤波是否偏闷/偏刺？808 够不够稳狠？鼓组冲击力如何？
     4. *段落反差*：8 小节后是否有明显推进或微变化，避免听觉疲劳？

### 2. 辅助快查与可选快捷键兜底
- **在线电平快查**（刚渲染完 1 秒抓哑巴轨/削顶轨，不录音）：
  ```bash
  PYTHONPATH=src .venv/bin/python -m sonaloom.cli verify --live-meters --duration 2.0
  ```
- **可选 AppleScript 呼出导出窗兜底**：
  ```bash
  PYTHONPATH=src .venv/bin/python -m sonaloom.cli verify --trigger-export
  ```

---

## 二、分层精准修改（按问题轻重选择最快路径）

### 路径 1：原地 0.1 秒拧原生合成器音色或混音参数（`tweak`，不删轨、不断播）
```bash
# 例 1：直接拧 Drift 合成器（device 0）让和弦更亮、更有模拟漂移感
PYTHONPATH=src .venv/bin/python -m sonaloom.cli tweak SL_Pad_Drift \
  --device 0 --param "LP Freq=0.68" --param "Drift=0.45" --param "Spread=0.82"

# 例 2：直接拧 Wavetable 合成器（device 0）提亮主 Lead 共振与驱动
PYTHONPATH=src .venv/bin/python -m sonaloom.cli tweak SL_Lead_Wavetable \
  --device 0 --param "Filter 1 Freq=0.74" --param "Filter 1 Drive=0.58"

# 例 3：调整轨道电平、Return 发送或后级效果器（device 1+）
PYTHONPATH=src .venv/bin/python -m sonaloom.cli tweak SL_Hero_Bell \
  --volume-db -7.5 --send 0:0.28 --device 2 --param Mix=0.30
```

### 路径 2：作曲级单轨重写 MIDI（重写主角旋律 / 补问答副旋律 / 改 808 滑音 / 改鼓切分）
1. 在 `work/current_beat.json` 中定向修改目标轨道的 `patterns`（或新增独立的 Call & Response 副旋律乐句）；
2. 先用 `--dry-run` 跑一遍 `composition_lint`，确认无同旋律撞车与留白不足告警：
   ```bash
   PYTHONPATH=src .venv/bin/python -m sonaloom.cli render work/current_beat.json --dry-run
   ```
3. 仅重建被修改的那 1 条（或几条）轨道：
   ```bash
   PYTHONPATH=src .venv/bin/python -m sonaloom.cli render work/current_beat.json --only-track hero_lead
   ```
4. 如需复验听感，再导出一段 WAV 听审，直到旋律、律动、音色与空间全部过关。
