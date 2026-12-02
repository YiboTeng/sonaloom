---
name: compose-beat-from-brief
description: 根据用户的自然语言风格简报，读取曲风 Playbook 产出标准 BeatSpec v1.0 JSON 并自动渲染至 Ableton Live 11。
---

# 从制作简报正向编曲（Entry A）

## 职责分工
- **Agent（你）负责全部音乐创意决策**：定 BPM、调式、和弦走向、鼓组各件套骨架拍点与滚奏位置、808 与旋律乐句骨架、段落进出与留白、以及选用哪套音源/效果器 URI。
- **SonaLoom Python 确定性引擎负责精密执行**：和弦 Voicing 顺滑排列、微扫弦、Swing 延迟、力度人性化、滚奏展开、调式吸附、音区保护、Legato 滑音重叠时长计算、以及清理旧 `SL_` 轨并写入 Ableton Live 11。

## 标准执行步骤

1. **解析需求并读取对应曲风 Playbook**：
   - 合成器 Trap（Don Toliver / Yeat）→ `knowledge/playbooks/synth-trap-don-yeat.md`
   - Dark Trap → `knowledge/playbooks/dark-trap.md`
   - Memphis → `knowledge/playbooks/memphis.md`
   - Drill（UK / NY / Sexy）→ `knowledge/playbooks/drill.md`
2. **编写合规的 `BeatSpec v1.0` JSON**（契约见 `schemas/beat-spec.schema.json`）：
   - 所有轨道 `name` **必须以 `SL_` 开头**（渲染器会自动清理旧 `SL_` 轨，绝不触碰非 `SL_` 轨道）；
   - 按 `vocal_ready_beat` 原则，在 `Verse` 段落主动撤出高频 Lead 或厚 Pad，留出 `300 Hz – 3 kHz` 说唱贴唱空间；
   - 优先使用 Playbook 中经过本机 Live 11 实测的音源与效果器 URI；
   - 将生成的 JSON 保存到 `work/`（或用户指定路径），如 `work/current_beat.json`。
3. **先做离线预检（`--dry-run`）**：
   ```bash
   PYTHONPATH=src python3 -m sonaloom.cli render work/current_beat.json --dry-run
   ```
   确认总小节数、各轨音符数无异常且零报错。
4. **实时渲染到 Ableton Live 11**：
   ```bash
   PYTHONPATH=src python3 -m sonaloom.cli render work/current_beat.json
   ```
   - 默认自动删除旧 `SL_` 轨道并重建；如用户要求保留旧轨，附加 `--keep-existing`。
   - 渲染完成后向用户简报：曲风、BPM/调性、段落时间轴、每轨音源与效果器，邀请用户在 Live 11 试听并给出修改反馈。
