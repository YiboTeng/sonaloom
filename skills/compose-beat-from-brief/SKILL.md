---
name: compose-beat-from-brief
description: 根据用户的自然语言风格简报，读取曲风 Playbook 与精选资产索引，产出标准 BeatSpec v1.0 JSON 并自动渲染至 Ableton Live 11。
---

# 从制作简报正向编曲（Entry A）

## 职责分工
- **Agent（你）负责全部音乐创意决策**：定 BPM、调式、和弦走向、鼓组各件套骨架拍点与滚奏位置、808 与旋律乐句骨架、段落进出与留白，并从 `curated-catalog.json` 按语义挑选音色与效果器。
- **SonaLoom Python 确定性引擎负责精密执行**：解析 `catalog://` 语义 URI、和弦 Voicing 排列与微扫弦、Swing 延迟、力度起伏、滚奏展开、调式吸附、音区保护、Legato 滑音重叠时长计算，以及清理旧 `SL_` 轨并写入 Ableton Live 11。

## 标准执行步骤

1. **解析需求并读取对应曲风 Playbook**：
   - 合成器 Trap（Don Toliver / Yeat）→ `knowledge/playbooks/synth-trap-don-yeat.md`
   - Dark Trap → `knowledge/playbooks/dark-trap.md`
   - Memphis → `knowledge/playbooks/memphis.md`
   - Drill（UK / NY / Sexy）→ `knowledge/playbooks/drill.md`
2. **查阅本机精选资产表选音色**：
   - 读取 `knowledge/catalog/curated-catalog.json`（或运行 `PYTHONPATH=src .venv/bin/python -m sonaloom.cli catalog list`）；
   - 在 `BeatSpec` 中优先使用可读的语义引用（如 `"catalog://drums/808_core_kit"`、`"catalog://bass/hip_hop_sub_bass"`、`"catalog://fx/valhalla_vintage_verb"`），不再手写原始 `FileId_xxxx`。
3. **编写合规的 `BeatSpec v1.0` JSON**（契约见 `schemas/beat-spec.schema.json`）：
   - 所有轨道 `name` **必须以 `SL_` 开头**（渲染器会自动清理旧 `SL_` 轨，绝不触碰非 `SL_` 轨道）；
   - 按 `vocal_ready_beat` 原则，在 `Verse` 段落主动撤出高频 Lead 或厚 Pad，留出 `300 Hz – 3 kHz` 说唱贴唱空间；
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
