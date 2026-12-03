---
name: refine-ableton-session
description: 对话式伴奏体检与局部精修：引导用户导出立体声 WAV 体检、支持在线电平快查与可选快捷键导出兜底，并通过原地热更新（tweak）或单轨精准重渲（--only-track）快速改曲。
---

# 伴奏体检与对话式局部精修

## 核心原则
- **听觉体检以用户手动导出立体声 WAV 为主**（音质无损、频谱与相位最准、零系统权限依赖）；
- **改音量/声像/混响发送/旋钮用 `tweak` 原地热更新**（0.1 秒生效、不删轨、不打断播放）；
- **改单轨旋律/鼓点/808/换音色用 `render --only-track <id>`**（只删并重建那 1 条 `SL_` 轨，其余轨道与非 `SL_` 轨道绝对不动）。

---

## 一、伴奏体检标准流程

### 1. 主路径：引导用户从 Ableton Live 11 手动导出立体声 WAV
向用户清晰给出以下 4 步（约 10 秒完成）：
1. 在 Ableton Live 11 的 Arrangement 视图中，框选要体检的段落（或全曲 1–17 小节）；
2. 按快捷键 **`Cmd + Shift + R`** 打开导出窗口；
3. 确认 `Rendered Track` 为 **`Master`**、`File Type` 为 **`WAV`**（其余保持默认），点击 **`Export`** 保存到本地（例如 `work/bounce.wav`）；
4. 把导出的文件路径发给 AI，由 AI 执行体检：
   ```bash
   PYTHONPATH=src .venv/bin/python -m sonaloom.cli verify work/bounce.wav --mode vocal_ready_beat
   ```
   - 纯享电子曲风把 `--mode` 改为 `full_instrumental`。

### 2. 辅助快查：在线电平冒烟检查（不录音，1 秒抓哑巴轨/削顶轨）
刚生成完工程怀疑某轨没出声或爆红时，可直接运行：
```bash
PYTHONPATH=src .venv/bin/python -m sonaloom.cli verify --live-meters --duration 2.0
```
*注意：此命令只读轨道电平表峰值，不录音，不能代替 WAV 频谱/相位分析。*

### 3. 可选兜底：macOS AppleScript 自动呼出导出弹窗
如果用户明确表示懒得自己按快捷键，可调用可选兜底脚本帮用户切到 Live 11 并发送 `Cmd+Shift+R`：
```bash
PYTHONPATH=src .venv/bin/python -m sonaloom.cli verify --trigger-export
```
*首次运行时 macOS 会自动弹出“辅助功能 / 自动化”授权提示框，引导用户点弹窗中的「打开系统设置」勾选运行脚本的宿主应用（如 Antigravity 或 终端）即可。*

---

## 二、根据体检报告或用户听感做局部精修

### 场景 A：只调混音与旋钮（原地热更新，不重建轨道）
```bash
# 例：把 Lead 轨拉低 2 dB，把 Return A 混响发送加到 0.28
PYTHONPATH=src .venv/bin/python -m sonaloom.cli tweak SL_Lead_SawStack \
  --volume-db -13.5 --send 0:0.28

# 例：原地修改某轨第 2 个效果器的旋钮（device 0=音源, 1+=效果器）
PYTHONPATH=src .venv/bin/python -m sonaloom.cli tweak SL_Lead_SawStack \
  --device 2 --param Depth=0.22
```

### 场景 B：重写某一条轨的音符、换音色或加高通低切（单轨精准替换）
1. 在当前 `BeatSpec` JSON（如 `work/current_beat.json`）中只修改目标轨道的 `patterns`、`highpass_hz` 或 `instrument_uri`；
2. 仅重建该单轨：
   ```bash
   PYTHONPATH=src .venv/bin/python -m sonaloom.cli render work/current_beat.json --only-track bass808
   ```
3. 如用户有需要，再次导出 WAV 复测确认问题消失。
