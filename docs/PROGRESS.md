# SonaLoom 项目开发进度与核心决策记录

> **用途**：防跨会话/上下文压缩失忆的唯一进度真源。每次迭代里程碑变更、架构决策更新或踩出宿主实机边界时，同步维护本文件。  
> **总体架构蓝图**：[AI驱动DAW嘻哈电子自动编曲系统_总体架构方案.md](AI驱动DAW嘻哈电子自动编曲系统_总体架构方案.md)

---

## 1. 当前状态总览

- **当前所处阶段**：**迭代五（Iteration 5，Phase 5A + 5B）—— 已完成验收**；下一步可按需开启 **迭代四（Suno / 参考音频 Flip 重铸）** 或继续微调曲风/音色
- **宿主实测环境**：macOS + Ableton Live 11.3.43 Suite（Education 版，全功能含 M4L 与 Python 3 Remote Scripts）
- **Python 音频虚拟环境**：`.venv`（`uv` 管理，CPython 3.10 + `numpy` + `scipy==1.14.1` + `soundfile` + `librosa`）
- **外部驱动状态**：`uvx --from ableton-mcp ableton-mcp-install-script` 独立安装 `AbletonMCP v1.9.0`（监听 `127.0.0.1:9877`，与本仓源码 100% 隔离）；已配置 `~/.config/ableton-mcp/safety.json` 开启 `delete` 权限以支持 `SL_` 托管轨道清理
- **Git 提交策略**：暂不自动 commit，由用户显式确认后再提交

---

## 2. 已拍板的核心架构决策（不可随意回退）

| 编号 | 决策主题 | 最终结论 | 原因与边界 |
| :--- | :--- | :--- | :--- |
| **D-01** | 生成路线 | **双入口融合（入口 A 正向编曲 + 入口 B Suno Flip 重铸）** | 共享 85% 底层底座；入口 A 已完整打透至商业级水准，入口 B（迭代四）待启动。 |
| **D-02** | DAW 驱动隔离 | **外部 `uvx` 独立安装驱动 + 内部 `DawBackend` / `AbletonMcpAdapter`** | 不嵌入第三方 4000 行 Remote Script 源码；保留抽象接口，未来可无缝替换自研桥。 |
| **D-03** | 创作权与算子粒度 | **混合细粒度（AI 掌控音乐创意，Python 算子只做精密加工）** | Agent 自由写和弦、斜杠低音、鼓点与旋律骨架；Python 算子负责平滑声部连接、切分脉冲/琶音、倚音/叠层/呼吸力度、Swing、滚奏、Legato 滑音与抽空。 |
| **D-04** | `BeatSpec` 格式 | **标准 JSON + JSON Schema（`schemas/beat-spec.schema.json`）** | Python 标准库零依赖、结构校验严格、大模型输出稳定不翻车。 |
| **D-05** | 首批核心曲风 | **4 大曲风 Playbook 全覆盖：合成器 Trap（Don Toliver / Yeat）、Dark Trap、Memphis、Drill** | 引擎代码 100% 曲风无关，曲风差异全部沉淀在 `knowledge/playbooks/`，不写死进 Python 代码。 |
| **D-06** | 旧轨清理策略 | **渲染前自动删除以 `SL_` 开头的旧轨道；严禁触碰任何非 `SL_` 轨道** | 支持同一 Live 工程反复迭代生成而不堆垃圾轨，同时绝对保护用户原有音轨。 |
| **D-07** | 代码与注释规范 | **规范模块化结构、中文为主的注释（保留英文术语/字段）、不做过度防御性编程** | 聚焦核心业务主链路，保持代码紧凑清晰、可读性强。 |
| **D-08** | 迭代顺序调整 | **先跳过迭代四（Suno Flip），优先完成迭代五（5A 调研沉淀 + 5B 音乐性引擎升级），之后再补迭代四** | 先把正向编曲做到商业级听感，再扩展 Suno 音频重铸入口。 |
| **D-09** | 混音诊断与执行分层 | **长远“诊断归 `Mix Analyzer`，执行归 `SonaLoom`”；当前阶段由 `sonaloom/verify/` 承担极简纯伴奏基础体检** | 避免当前双线大改拖慢主线；后续全面重构 `Mix Analyzer` 并补齐 `instrumental-beat` 模式后，`sonaloom/verify/` 通过统一 `AuditReport` 接口无缝接入。 |

---

## 3. 已踩清的 Ableton Live 11.3.43 真机边界

1. **第三方 VST3 参数 128 分水岭**：`OTT`（20 参）、`ValhallaVintageVerb`（18 参）、`ValhallaDelay`（39 参）开箱暴露全部旋钮并支持名称读写；`Serum`、`Omnisphere`、`Keyscape` 等超 128 参插件默认仅暴露 `Device On`，后续通过 `.adg` Rack 映射 Macro 解决。
2. **`set_track_mixer` 与 `edit_structure` 强校验 `target_id`**：写入混音台或删除轨道前必须先查询目标轨道的 `target_id`（`AbletonMcpAdapter` 已内置封装）。
3. **Live 11 `CuePoint.name` 为只读属性**：`create_locator` 命名在 Live 11 会报错 `can't set attribute`，因此默认关闭（`include_locators=False`），保留为 Live 12+ 可选参数。
4. **`search_browser` 盲搜全树易超时**：应使用确定路径 `get_browser_items_at_path` 或缓存精确 `item_uri`。
5. **Live 11 原生核心效果器参数映射已全量真机验证**：
   - `Auto Filter`：`Filter Type`（`0.0`=LP、`1.0`=HP）、`Slope`（`1.0`=24 dB）、`Frequency`（`20..135`，精确符合 `69 + 12*log2(hz/440)`）、`Resonance`（`0.0`）；
   - `Saturator`（17 参）：`Drive`（`-36..36 dB`）、`Soft Clip`（`0/1`）、`Output`（`-36..0 dB`）、`Type`（`0..6`）、`Dry/Wet`；
   - `Drum Buss`（14 参）：`Drive`、`Drive Type`（`0..2`）、`Crunch`、`Transients`（`-1..1`）、`Dry/Wet`；
   - `Chorus-Ensemble`（14 参，位于 `audio_effects/Pitch & Modulation`）：`Mode`（`0`=Classic、`1`=Ensemble、`2`=Vibrato）、`Amount`、`Rate`、`HPF Enabled`、`Width`、`Warmth`、`Dry/Wet`；
   - `ValhallaDelay`（39 参）：`Mix`、`DelayStyle`（`0.75`=PingPong）、`Feedback`、`Width`、`LowCut`、`HighCut`、`Ducking`。
6. **`AbletonMCP v1.9.0` 不暴露 Compressor 外部侧链路由**：通过避让排布与独立高低切保持低频清晰，暂不强行绕过。

---

## 4. 五轮迭代总路线与进度追踪

### 已完成：底座验证与垂直切片 Demo #0
- [x] 初始化 `sonaloom` 单仓 Monorepo 骨架、架构文档归档与 README `uvx` 指南
- [x] `uv / uvx` 安装外部 `AbletonMCP v1.9.0` 驱动，清理临时参考仓实现彻底隔离
- [x] 实现 `DawBackend`、`AbletonMcpAdapter` 与 `render_beat_to_daw`
- [x] 真机跑通 Live 11 原生音源 + 第三方 VST3 加载与调参 + 16 小节 5 轨垂直切片 Demo

### 迭代一（已完成验收）：通用 JSON `BeatSpec` + 细粒度原子算子 + 4 大曲风 Playbook + Agent 编曲 Skill
- [x] 定义 JSON `BeatSpec` Schema、强类型加载器、曲风无关原子算子与整曲编译器
- [x] 实现 `SL_` 前缀轨道自动清理与重建（严格保护非 `SL_` 轨道）及 `sonaloom render` CLI
- [x] 编写 4 份曲风 Playbook 与 `skills/compose-beat-from-brief/SKILL.md`

### 迭代二（已完成验收）：本机音色资产层（Phase 0 实战化）
- [x] `uv` 搭建独立 Python 3.10 `.venv`（`numpy` / `scipy==1.14.1` / `soundfile` / `librosa`）
- [x] 实现 `src/sonaloom/catalog/`：Live 11 工厂库/VST3/User Library/外部目录扫描器、YIN 808 基频标定（<6 音分精度）与 `catalog://` 语义 URI 解析器
- [x] 真机扫描本机 Live 11 生成全量 1872 条 `sound-catalog.json` 与 57 条精选 `curated-catalog.json`（含 `fx/chorus_ensemble`）

### 迭代三（已完成验收）：伴奏基础混音路由 + 轻量伴奏体检闭环 + 局部改轨精修
- [x] `TrackSpec` 新增 `highpass_hz` 与 `sends`（Return A/B 发送）
- [x] 在 `src/sonaloom/verify/` 自建极简纯伴奏基础体检器（`analyze_beat_wav`、`audit_live_meters`、`trigger_live_export_dialog`）
- [x] 实现对话式局部精修：`sonaloom tweak`（原地热更新）+ `sonaloom render --only-track <id>` 与 `skills/refine-ableton-session/SKILL.md`
- [ ] *(远期跨项目演进)*：全面重构 `Mix Analyzer` 架构并新增 `instrumental-beat` 模式后，接入 `sonaloom/verify/` 升级为专业参考级诊断大脑

### 迭代五（已完成验收）：音乐性与制作水准深度打磨

#### Phase 5A（已完成 — 商业参考曲深度拆解与 Playbook 2.0 沉淀）
- [x] 对 `Don Toliver - ATM`、`Don Toliver - Call Back`、`Yeat - COMË N GO` 完成定量声学测绘 + 多模态听审，结合 *OCTANE* / Yeat / Mike Dean / F1lthy / Dark Trap 全网资料产出 [synth-trap-octane-yeat-study.md](research/synth-trap-octane-yeat-study.md) 与 [dark-trap-study.md](research/dark-trap-study.md)
- [x] 全面升级 `knowledge/playbooks/synth-trap-don-yeat.md` 与 `knowledge/playbooks/dark-trap.md` 至 2.0（四大制作人风味、商业实测声学指标、`catalog://` 音色与效果链配方）

#### Phase 5B（已完成验收 — 引擎算子、效果器语义预设与 Live 11 真机渲染验证）
- [x] **和弦算子升级**（`theory.py` & `chords.py`）：新增最小移动平滑声部连接（`smooth_voice_leading`）、斜杠低音转位（Slash Chords 如 `"Fmaj7/E"`）及切分脉冲/分解琶音模式（`pulse_steps` / `arp_pattern` / `gate`）
- [x] **旋律表现力升级**（`melodic.py` + `compose-beat-from-brief` Skill）：新增倚音前导（`grace_from`）、八度/五度叠层（`layer_intervals`）、力度呼吸曲线（`velocity_contour`），并在 Skill 固化防爬楼梯与段落反差创作铁律
- [x] **效果器语义调参 & 双高低通打通**（`renderer.py` + `catalog/scanner.py`）：新增 `TrackSpec.lowpass_hz` 双滤波支持，实机标定并封装 6 套商业 `FX_PRESETS`（`808_warm_clip`、`808_yeat_grit`、`trap_drum_punch`、`wide_synth_halo`、`octane_delay_space`、`dark_tape_verb`），补齐 `Pitch & Modulation` 目录与 `catalog://fx/chorus_ensemble`
- [x] **体检阈值商业校准**（`verify/analyzer.py`）：依据 3 首商业实测基准（`low_mid_150_400` 均仅 5.6%–9.0%），将 `low_mid_mud` 告警阈值从 `0.38` 收紧至 `0.22`
- [x] **旗舰样例重写与真机验收**：编写 8 轨 28 小节 `knowledge/examples/synth_trap_octane_yeat.json`，同步 `docs/flows.json` 与 `docs/code-map.html`，20/20 单元测试全绿，并在本机 Live 11 完整渲染（8 轨 100% 旋钮精确生效、零削顶、非 `SL_` 轨完好无损）

### 迭代四（待启动）：入口 B（Suno / 参考音频智能 Flip 重铸）
- [ ] 实现 `audio_flip/`（源分离、BPM 网格校准、旋律转 MIDI 清洗去重、`Simpler` 切片挂载）
- [ ] 实现 `skills/flip-audio-to-project/`，复用前几轮资产与算子完成“氛围采样保留 + 底盘 100% 重铸 + 参考曲对齐混音”
