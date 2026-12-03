---
name: curate-sound-assets
description: 扫描本机 Ableton Live 11 音色库、第三方 VST3、自定义 .adg Rack 与本地采样目录，生成双层资产索引并标定 808 基频。
---

# 本机音色与采样资产入库标定

## 核心目标
维护两份结构化资产索引，让 Agent 用语义引用（`catalog://<category>/<slug>`）选音色，彻底摆脱脆弱的原始 `FileId_xxxx` URI：
- **全量索引**：`knowledge/catalog/sound-catalog.json`（供程序精确解析本机全部可用 URI）
- **精选视图**：`knowledge/catalog/curated-catalog.json`（保留全部用户自定义 `.adg`/本地采样 + 约 50 条高频精选音色与效果器，供 Agent 快速检索）

## 常用操作命令（使用项目 `.venv`）

1. **扫描本机 Live 11 与 VST3（打开 Ableton Live 11 后执行）**：
   ```bash
   PYTHONPATH=src .venv/bin/python -m sonaloom.cli catalog scan
   ```
2. **追加扫描外部嘻哈采样包目录（自动检测 808 基频并计算 Simpler 移调补偿）**：
   ```bash
   PYTHONPATH=src .venv/bin/python -m sonaloom.cli catalog scan \
     --sample-dir "/path/to/your/hiphop-drum-kit"
   ```
3. **自动探测用户 `.adg` 的 Macro 旋钮名称**（追加 `--probe-macros`，会使用临时 `SL_Probe_Rack` 轨并在探测后自动删除）：
   ```bash
   PYTHONPATH=src .venv/bin/python -m sonaloom.cli catalog scan --probe-macros
   ```
4. **单文件测 808 基频**：
   ```bash
   PYTHONPATH=src .venv/bin/python -m sonaloom.cli catalog calibrate "/path/to/spinz_808.wav"
   ```
5. **按分类或标签检索精选资产**：
   ```bash
   PYTHONPATH=src .venv/bin/python -m sonaloom.cli catalog list --category bass --tag 808
   ```

## 第三方重型音源（Serum / Omnisphere / Keyscape）封装规范
由于 Ableton Live 对超 128 参数的第三方插件默认只暴露 `Device On`，请按以下 3 步沉淀顶级第三方音色：
1. 在 Live 11 中加载 `Serum` / `Omnisphere` / `Keyscape` 并选好喜欢的预设；
2. 点击插件外壳的 `Configure` 映射出核心旋钮（推荐按标准语义绑到 Instrument Rack 的前 8 个 Macro：`Cutoff`、`Resonance`、`Attack`、`Release`、`Glide`、`Drive`、`Width`、`Space`）；
3. 保存为 `.adg` 放入 `~/Music/Ableton/User Library/Presets/Instruments/Instrument Rack/`（或子目录 `SonaLoom/`），运行 `catalog scan --probe-macros` 即可自动入库供 Agent 调用。
