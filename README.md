# SonaLoom

面向 **Ableton Live 11 Suite (macOS)** 的 AI 驱动嘻哈/电子自动编曲与 Beat 工程生成系统（Skills-first Agent Plugin + 本地确定性引擎 + Live 11 LOM 控制桥）。

支持双入口融合工作流：
- **入口 A（正向编曲）**：根据自然语言风格简报，结合曲风蓝图与本机标定音色库，直接编译并在 Ableton Live 11 中生成可编辑分轨 `.als` 工程。
- **入口 B（Suno / 参考音频 Flip 重铸）**：对 Suno 成品音频或参考曲进行结构分割、旋律清洗/切片，丢弃劣质音频鼓与发虚低频，用本机顶级采样与确定性算子重铸硬核底盘并对齐混音参考。

完整架构设计与分阶段路线图见：[AI驱动DAW嘻哈电子自动编曲系统_总体架构方案.md](docs/AI驱动DAW嘻哈电子自动编曲系统_总体架构方案.md)。

## 目录结构

```text
sonaloom/
├─ docs/                            # 架构方案与设计文档
├─ skills/                          # Agent 控制面（风格企划、音频 Flip、精修迭代、资产标定）
├─ knowledge/                       # 三层结构化知识库（playbooks / rules / catalog）
├─ schemas/                         # BeatSpec 与资产索引 JSON Schema
├─ src/sonaloom/                    # 确定性核心引擎 (Python 3.10+)
│  ├─ spec/                         # BeatSpec 数据契约与 Schema 强校验
│  ├─ music/                        # 乐理、Voicing、微律动、808 滑音、过渡手势算子与体检器
│  ├─ audio/                        # 离线音频魔法（反向吸入 Riser / 半速 / 倒放重排 / Lo-Fi）
│  ├─ cocreate/                     # 人机交互逐层选样共创（audition / lock / expand）
│  ├─ audio_flip/                   # 源分离、BPM 校准、MIDI 清洗与重音骨架提取
│  ├─ bridge/                       # DawBackend 抽象层 + AbletonMcpAdapter + 原生合成器预设
│  └─ verify/                       # 音频健康体检与 mix-analyzer 闭环适配器
├─ m4l_devices/                     # Max for Live 内录回听设备 (.amxd)
├─ scripts/                         # 环境探测、资产基频标定与测试脚本
└─ tests/                           # 单元测试与离线编译回归测试
```

## 外部 DAW 驱动安装（与本仓彻底隔离）

`sonaloom` 不嵌入第三方 Remote Script 源码，而是通过 `uvx` 独立安装与升级 `ableton-mcp` 外部驱动（首次需先安装 `uv`）：

```bash
# 1. 安装 uv / uvx（macOS 推荐官方脚本，秒装）
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"

# 2. 通过 uvx 安装 Ableton Live 驱动（国内网络建议附带清华镜像源）
uvx --default-index https://pypi.tuna.tsinghua.edu.cn/simple \
  --from ableton-mcp ableton-mcp-install-script
```

安装完成后，在 Ableton Live 11 Suite 中进入 **Preferences → Link Tempo MIDI → Control Surface** 选择 **`AbletonMCP`**（Input / Output 选 `None`）即可。如需自动清理重建 `SL_` 托管轨道，请在 `~/.config/ableton-mcp/safety.json` 中开启 `delete` 权限。后续日常运行 `sonaloom` 时无需再运行 `uvx`，适配器会直接连接 Live 内监听的本地驱动。

## 快速验证

```bash
# 扫描本机 Live 11 音色/VST3 生成全量与精选资产表（需先打开 Live 11）
PYTHONPATH=src .venv/bin/python -m sonaloom.cli catalog scan --probe-macros
PYTHONPATH=src .venv/bin/python -m sonaloom.cli catalog list --category bass

# 【入口 B — AI 音频 MIDI 工程化与重铸】生成 Suno/Lyria 提示词并将导出音频一键重铸为 40 小节可控分轨
PYTHONPATH=src .venv/bin/python -m sonaloom.cli flip-prompt --style dark_synth_trap --bpm 128 --key F#
PYTHONPATH=src .venv/bin/python -m sonaloom.cli flip /path/to/suno_track.mp3 --bars 8 --mode hybrid --render

# 【首选推荐】人机交互逐层选样共创（Scene 1/2/3 盲听对比 -> 锁定 -> 一键展开 40 小节完整编排）
PYTHONPATH=src .venv/bin/python -m sonaloom.cli audition work/round1_chords.json --fresh
PYTHONPATH=src .venv/bin/python -m sonaloom.cli lock A
PYTHONPATH=src .venv/bin/python -m sonaloom.cli expand --out work/expanded_beat.json --render

# 【备选快捷】离线解析 catalog:// 语义引用并一次性编译/渲染完整 BeatSpec（支持 --only-track 单轨重渲）
PYTHONPATH=src .venv/bin/python -m sonaloom.cli render knowledge/examples/synth_trap_don_yeat.json --dry-run

# 原地热更新混音/插件旋钮 & 伴奏体检（WAV 频谱相位 / 在线电平快查）
PYTHONPATH=src .venv/bin/python -m sonaloom.cli tweak SL_Lead_SawStack --volume-db -13.0 --send 0:0.25
PYTHONPATH=src .venv/bin/python -m sonaloom.cli verify work/bounce.wav --mode vocal_ready_beat
PYTHONPATH=src .venv/bin/python -m sonaloom.cli verify --live-meters --duration 2.0

# 运行全量单元测试（含 YIN 808 基频标定与伴奏体检测试）
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -p "test_*.py" -v

# 刷新交互式架构与调用链图谱（生成 docs/code-map.html，浏览器直接打开）
.venv/bin/python scripts/generate_code_map.py
```

## 路线图与进度

详细迭代记录与核心决策见：[docs/项目开发进度与核心决策.md](docs/项目开发进度与核心决策.md)。

- [x] **迭代一**：通用 JSON `BeatSpec` 契约 + 曲风无关细粒度原子算子 + `SL_` 轨道安全清理 + 4 大曲风 Playbook（Synth Trap / Dark Trap / Memphis / Drill）+ `compose-beat-from-brief` Skill
- [x] **迭代二**：本机 Live 11 / VST3 / 用户 `.adg` 与采样扫描 + YIN 808 基频标定 + `catalog://` 语义资产层 + `curate-sound-assets` Skill
- [x] **迭代三**：伴奏基础混音路由（高通低切 + Return 发送）+ 轻量伴奏体检器（WAV + 在线电平 + 可选导出快捷键）+ 原地热更新 `tweak` / `--only-track` 单轨重渲 + `refine-ableton-session` Skill
- [x] **迭代四**：入口 B（Suno / Lyria 音频智能 Flip 重铸与 MIDI 工程化：`htdemucs` 源分离 + 扒根音 + `Basic Pitch` 分轨清洗 MIDI + `Simpler` 切片挂载 + 商业鼓/808 40 小节重铸，`sonaloom flip` / `flip-prompt`）
- [x] **迭代五**：标杆金曲深度拆解调研 + 和弦/旋律/FX 算子升级 + 离线音频魔法 + Live 11 原生 4 大合成器代码捏音色（12 套预设）+ 作曲体检器与工业编排矩阵
- [x] **迭代六**：Co-Create 人机交互逐层选样共创模式（首选推荐 `co-create-beat`，保留一次性直出 `compose-beat-from-brief` 作为备选）
