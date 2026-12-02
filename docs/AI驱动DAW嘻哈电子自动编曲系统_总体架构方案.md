# AI 驱动 DAW 嘻哈/电子自动编曲系统 —— 总体架构与实施方案

> **版本**：v1.0（架构定稿）  
> **日期**：2026-12-01  
> **目标宿主**：Ableton Live 11 Suite (macOS)  
> **核心定位**：面向本地专业 DAW 的「工程版 Suno」——以 **Skills-first Agent Plugin + 确定性编曲引擎 + Ableton 控制桥** 为底座，支持「纯文字正向生成」与「Suno 音频智能拆解重铸（Producer Flip）」双入口，自动产出**干净、可编辑、贴合现代审美且可听觉自检**的成熟嘻哈/电子 Beat 工程（`.als`）。

---

## 1. 核心愿景与关键架构决策

### 1.1 问题本质：为什么不能让大模型直接“裸写 MIDI”或“硬扒 Suno 音频”？

成熟嘻哈/电子 Beat 工程的听感质量由四个核心要素共同决定：
> **成曲成熟度 = 音色与采样选型（60%） × 微律动与符号编曲（20%） × 段落留白与过渡设计（10%） × 混音路由与增益结构（10%）**

基于前期对 **纯正向生成（方案 A）**、**纯 Suno 音频逆向扒带（方案 B）** 以及 **混合重制（方案 C）** 的深度评估，本项目确立以下 5 项核心架构决策：

| 架构维度 | 最终决策 | 核心理由 |
| :--- | :--- | :--- |
| **生成路线** | **方案 C：双入口融合路线**（正向制作人引擎 + Suno 音频 Flip 重铸） | 兼得 Suno 的顶级旋律动机/氛围灵气，与本地 DAW 顶级采样/精准 808 滑音/零伪影分轨音质；避免纯正向旋律干巴与纯逆向音频发虚、音色不可逆反推的死穴。 |
| **项目形态** | **Skills-first Agent Plugin + Python 确定性引擎 + Ableton Remote Script** | 延续 `LightWeave Memory` 与 `mix-analyzer` 验证过的分层模式；打开着的 Ableton Live 11 本身就是最强 GUI，无需重复开发前端宿主界面。 |
| **DAW 操控方式** | **95% 定制 Remote Script (LOM) + MCP，5% M4L / AppleScript 兜底** | LOM 支持毫秒级批量写入带微偏移/概率的 MIDI、自动铺排 Arrangement 与绑定侧链；彻底规避 Computer Use 视觉点鼠标的精度灾难与耗时问题。 |
| **知识库耦合方式** | **三层编译绑定（L1 曲风企划卡 → L2 声明式规则 JSON → L3 Python 动作算子）** | 绝不做“仅供参考的纯文本 RAG”；将 `aizen-knowledge-base` 中的编曲与混音经验固化为可校验规则与确定性代码算子，确保执行稳定性。 |
| **质量闭环方式** | **音频渲染回听 + 复用 `mix-analyzer` 量化体检 + 多模态听审** | 解决“耳聋 Agent”盲写故障（空轨无声、低频打架、相位抵消、808 跑调），实现可回滚的自动迭代修正。 |

---

## 2. 总体系统架构图

系统采用 **六层解耦架构**，核心设计是将“语义创意与审美决策”留在 Agent 控制面，将“音高/拍号/滑音/路由/文件安全”完全下沉到确定性引擎与宿主桥。

```mermaid
flowchart TD
    subgraph L0["1. 双入口交互层 (Dual Entry)"]
        IN1["入口 A: 文字制作简报 / 风格与情绪需求"]
        IN2["入口 B: Suno 成品音频 / Studio 分轨与 MIDI / 参考曲"]
        IN3["对话式局部迭代指令 (如: 重写副歌 808 句尾)"]
    end

    subgraph L1["2. Agent 控制面 (Skills-first Control Plane)"]
        SK1["Genre Planning Skill\n风格企划与结构编排"]
        SK2["Audio Flip Skill\n音频角色分流与重制决策"]
        SK3["Mix & Audit Skill\n听审诊断与局部精修"]
        LLM["多模态大模型\n(Gemini / Codex / Claude)"]
        LLM --- SK1
        LLM --- SK2
        LLM --- SK3
    end

    subgraph L2["3. 知识与本机资产层 (Knowledge & Curated Assets)"]
        KB1["L1 曲风企划蓝图 (Markdown Playbooks)\n脱胎并补全自 aizen-knowledge-base"]
        KB2["L2 声明式规则库 (JSON Constraints)\n调式音域 / Live 11 设备映射 / 增益基准"]
        AST["L3 本机资产图谱 (sound-catalog.json)\n基频已校准 One-shot 采样 + 16 宏 .adg 预设"]
    end

    subgraph L3["4. 确定性引擎数据面 (Python Deterministic Engine)"]
        subgraph UP["上游音频解析管线 (Flip 模式启用)"]
            SEP["源分离与网格对齐\nBS-RoFormer / Demucs / BPM 校准"]
            EXT["特征与骨架提取\nallin1 结构分割 / 鼓点重音 / 旋律清洗转 MIDI"]
            SEP --> EXT
        end
        DSL["核心契约: BeatSpec (JSON/YAML)\n统一编曲中间表示 + Schema 强校验"]
        COMP["确定性编译与音乐算子层 (Operators)\n和弦 Voicing / Groove 微律动 / 808 滑音\n段落密度差分 / 过渡手势 / 侧链与空间计算"]
        EXT --> DSL
        DSL --> COMP
    end

    subgraph L4["5. Ableton Live 11 宿主执行层 (DAW Execution Bridge)"]
        MCP["Ableton MCP Server\n事务化任务编排与快照管理"]
        RS["定制 Python Remote Script (LOM)\n异步加载锁 / 轨道焦点同步 / 批量写音符\nduplicate_clip_to_arrangement"]
        M4L["M4L 自动内录设备 / AppleScript 导出触发\n+ .als 版本快照回退"]
        LIVE["Ableton Live 11 Suite\n原生设备 + 标准化 .adg Racks + Simpler"]
        MCP <--> RS
        RS <--> LIVE
        M4L <--> LIVE
    end

    subgraph L5["6. 听觉自检与闭环层 (Audio Verification Loop)"]
        CHK["基础健康体检\n静音检测 / 削波 / 基频调性一致性"]
        MIX["复用 mix-analyzer\n频谱遮蔽 / 低频碰撞 / 相位 / 参考曲对比"]
        EVAL["多模态模型听感复核\n律动 / 段落对比 / 贴唱留白评估"]
    end

    IN1 --> SK1
    IN2 --> UP
    IN2 --> SK2
    IN3 --> SK3

    KB1 --> L1
    KB2 --> COMP
    AST --> L1
    AST --> COMP

    SK1 --> DSL
    SK2 --> DSL
    SK3 --> DSL

    COMP --> MCP
    M4L --> CHK
    CHK --> MIX
    MIX --> EVAL
    EVAL -- "发现问题 / 自动迭代修正" --> SK3
```

---

## 3. 双入口核心工作流设计

系统底层 85% 的能力在两种入口间完全复用，差异仅在于 `BeatSpec` 的生成来源与音频素材的挂载策略。

### 3.1 入口 A vs 入口 B 业务流转对比

```mermaid
flowchart LR
    subgraph A["入口 A: 纯文字正向生成 (Text-to-DAW)"]
        A1["用户输入需求\n曲风 / BPM / 情绪 / 是否贴唱"] --> A2["检索 L1 曲风蓝图\n与 L3 本机音色库"]
        A2 --> A3["Agent 生成 BeatSpec\n和弦 / 动机 / 鼓型 / 段落矩阵"]
        A3 --> A4["Python 编译器展开\n微律动 / 808 滑音 / 过渡手势"]
    end

    subgraph B["入口 B: Suno 音频智能 Flip 重铸 (Audio-to-DAW)"]
        B1["输入 Suno 成品音频\n或 Studio 导出的 Stems"] --> B2["BPM 校准 + 段落结构分割\n+ 源分离"]
        B2 --> B3["按轨道角色分流决策"]
        B3 --> B4["纹理/人声采样轨\nEQ 去污后进 Simpler 切片"]
        B3 --> B5["旋律/和声轨\n转 MIDI 清洗 + 叠本机 .adg"]
        B3 --> B6["彻底丢弃劣质音频鼓/Bass\n抽重音骨架由算子重铸 MIDI"]
        B4 --> B7["汇总生成 BeatSpec"]
        B5 --> B7
        B6 --> B7
    end

    A4 --> C["Ableton Live 11 Bridge\n自动建轨 / 载预设 / 铺排工程"]
    B7 --> C
    C --> D["渲染音频自检闭环\nmix-analyzer + 原曲参考对比"]
    D --> E["交付干净可编辑 .als 工程\n支持对话式局部再修改"]
```

### 3.2 单次生成与自检闭环时序图

```mermaid
sequenceDiagram
    participant U as 用户
    participant AG as Agent 控制面 (Skills)
    participant ENG as Python 编曲与音频引擎
    participant BR as Ableton MCP + Remote Script
    participant DAW as Ableton Live 11 Suite
    participant VER as 体检与 mix-analyzer

    U->>AG: 发送需求 (文字简报 或 Suno 音频路径)
    alt 入口 B: 附带 Suno / 参考音频
        AG->>ENG: 调用 analyze_reference_audio(path)
        ENG-->>AG: 返回 BPM/调性/段落表/清洗后旋律MIDI/采样切片/鼓点重音
    end
    AG->>AG: 读取曲风蓝图 + 本机 sound-catalog.json，产出 BeatSpec
    AG->>ENG: validate_and_compile(BeatSpec)
    ENG-->>AG: 校验调式/音域/Live 11 兼容性，输出编译后执行计划
    AG->>BR: 执行快照备份 (v01) 并下发建轨/加载/写 MIDI 指令
    BR->>DAW: 异步加载 .adg 与基频校准后 Simpler，写入 MIDI 与 Arrangement
    DAW-->>BR: 确认设备就绪、路由与侧链连接完成
    BR->>DAW: 触发 M4L 内录 / 音频导出 (bounce_v01.wav)
    DAW-->>VER: 输出立体声及关键分组音频
    VER->>VER: 检查静音/削波 + 运行 mix-analyzer (对比参考曲或风格目标)
    VER-->>AG: 返回诊断报告 (如: 808 与钢琴 120Hz 遮蔽、副歌缺过渡)
    opt 自动修复循环 (最多 2 轮)
        AG->>BR: 微调 EQ / 音量 / 宏旋钮 / 补充过渡手势并另存 v02
    end
    AG-->>U: 交付工程路径、编排说明、体检报告与可调宏指南
```

### 3.3 三种路线核心对比（为什么锁定方案 C）

| 评估维度 | 方案 A（纯正向生成） | 方案 B（纯 Suno 1:1 逆向扒带） | 方案 C（本架构：双入口 + Flip 重铸） |
| :--- | :--- | :--- | :--- |
| **旋律灵气与采样氛围** | 偏弱（纯符号易套路化） | 极强 | **极强**（可借力 Suno 氛围与动机） |
| **鼓组瞬态与 808 品质** | 极强（原生干净采样） | 差（源分离发虚、滑音碎裂） | **极强**（底盘 100% 本机重铸） |
| **工程可编辑性** | 100% 干净可控 | 差（错音多、音色不可逆反推） | **极高**（干净 MIDI + 可编辑 Simpler 切片） |
| **贴唱留白可控性** | 极高 | 低（Suno 成品常偏满） | **高**（重配阶段可主动删减与动态让位） |
| **底座复用率** | 基准 100% | 另起炉灶且极脆弱 | **与方案 A 共享 85% 以上底座** |

---

## 4. 核心数据契约：`BeatSpec` 中间表示层

**设计原则**：LLM 绝不直接手写几百行裸 MIDI 坐标或底层 OSC 报文，只输出高语义、结构化的 `BeatSpec` JSON/YAML；由 Python 编译器将其编译成带微时值偏移、力度人性化、调式强合法的底层数据。

```yaml
schema_version: "1.0"
meta:
  title: "Night_Drift_Pluggnb"
  genre: "pluggnb"
  bpm: 140.0
  key: "F# minor"
  mode: "vocal_ready_beat"          # vocal_ready_beat | full_instrumental
  reference_audio: null             # 入口 B 时填入 Suno 参考音频路径

assets_binding:
  kick: "catalog://drums/plugg_punch_kick_01"
  clap: "catalog://drums/zay_crisp_clap_02"
  hihat: "catalog://drums/tight_closed_hat_04"
  bass_808: "catalog://808/zay_808_clean_03"   # 自动读取校准基频与音分偏移
  chords_synth: "catalog://racks/epiano_warm_plugg.adg"
  lead_synth: "catalog://racks/sine_asym_lead.adg"
  sample_layer: null                # 入口 B 时可挂载清洗后的 Simpler Slice 切片

harmony:
  progression_bars: 4
  chords: ["F#min9", "Dmaj7", "Bm9", "C#m7"]
  voicing_style: "neo_soul_close_spread"

operators:
  drum_groove:
    swing_amount: 0.14
    hihat_pattern: "plugg_bounce_with_triplet_fills"
    velocity_humanize: 0.18
  bass_808_rules:
    follow_chord_roots: true
    tail_fill: "fifth_triplet_glide"  # 对应知识库 808 句尾算子
    glide_overlap_beats: 0.06
    sidechain_from: "kick"
  mix_preset:
    headroom_profile: "vocal_pocket_300_3k"
    shared_returns: ["short_room", "long_hall", "tempo_1_4_delay"]

arrangement_matrix:                 # 按段落控制声部进出与宏观自动化
  - section: "Intro"
    bars: 8
    active_tracks: ["chords_synth"]
    macros: { chords_synth: { Cutoff: 0.45 } }
    transition_out: "reverse_snare_inhale"
  - section: "Hook_1"
    bars: 16
    active_tracks: ["chords_synth", "lead_synth", "kick", "clap", "hihat", "bass_808"]
    bar_5_6_lift: "add_counter_arp_and_openhat"   # 副歌第 5-6 小节二次抓耳点
    transition_out: "half_beat_drum_dropout"
  - section: "Verse_1"
    bars: 16
    active_tracks: ["chords_synth", "kick", "clap", "hihat", "bass_808"]
    macros: { chords_synth: { Cutoff: 0.62 } }    # 给说唱人声让出中高频
```

---

## 5. 知识库重构与本机资产体系设计

### 5.1 盘点与改造 `aizen-knowledge-base`

现有知识库（289 篇音乐制作笔记）呈现 **“75% 人声与混音后期 + 25% 编曲与音色单点技巧”** 的分布特征。为支撑自动编曲，需将其升级为三层耦合体系：

1. **L1 审美与曲风企划层（Markdown Playbooks）**
   * **补齐缺口**：针对首批聚焦的 2–3 个子曲风（如 `Pluggnb`、`Dark Trap / Memphis`、`UK/Sexy Drill` 或 `UKG`），新建完整的「子曲风全曲蓝图」，明确 BPM 区间、调式色彩、标准配器编制、8/16 小节能量曲线及贴唱留白策略。
   * **直接复用**：吸收现有高价值单点笔记（如 808 五度滚奏与句尾滑音、副歌第 5–6 小节二次抓耳点、微随机流动鼓组、对比思维层次、共享 Room/Hall/Plate 空间总线）。
2. **L2 声明式规则与宿主对齐层（JSON Constraints）**
   * **修正版本与宿主错位**：显式维护 **Ableton Live 11 Suite 合法设备白名单**，剔除知识库中混入的 Live 12 独占设备（如 `Roar`、`Auto Shift`）与 Studio One / FL Studio 专有操作（如将 FL 三角形 Slide Note 映射为 Ableton Simpler `Glide + Legato 重叠音符`）。
   * **声明式硬约束**：定义音域防浑浊规则（如 Sub 禁低于 `C1`、低音区禁小二度）、默认增益起点表（如 Kick `-6 dBFS`、808 `-8 dBFS`、Melody `-14 dBFS`）以及贴唱模式中频让位曲线。
3. **L3 确定性音乐动作算子（Python Operators）**
   * 将高频专业技法固化为标准化函数原语，由 Agent 组合调用：
     * `apply_808_tail_fill(clip, bar, fill_type, scale)`：自动计算三连音网格、调内五度跳进与触发滑音的 Legato 重叠。
     * `humanize_drum_groove(clip, swing, micro_shift_ms, prob_curve)`：注入微提前/拖拍与 Live 11 原生 Note Probability。
     * `setup_kick_bass_sidechain(kick_track, bass_track)`：自动挂载 Live 11 Compressor 并绑定外部侧链源。
     * `create_tempo_synced_returns(bpm)`：按 `60000 / BPM` 自动算好 Pre-delay、Decay 与延迟时值并建好三条共享 Return 轨。
     * `inject_section_transition(section_boundary, gesture_type)`：自动在段落交界前执行半拍抽鼓（Drop-out）、插入对齐拍点的反向吸入采样或写入 Auto Filter 扫频包络。

### 5.2 本机资产库标准化（`sound-catalog.json`）

* **One-shot 采样自动标定管线（防跑调核心）**：
  * 精选 50–100 个高质量鼓组与 808 采样，通过 Python（`librosa` / YIN 算法）自动检测**真实基频（Root Note）与音分偏移（Cents Deviation）**、瞬态硬度、衰减时长，写入 `sound-catalog.json`。
  * 挂载进 Live 11 `Simpler` 时，控制桥自动补偿 `Transpose` 与 `Detune`，根除 808 全曲跑调顽疾。
* **合成器与效果链 `.adg` 宏标准化**：
  * 将常用原生设备（Wavetable / Operator / Simpler）及本机第三方 VST3/AU（如 Serum、Omnisphere 等）预先封装为 Ableton `.adg`（Instrument / Audio Effect Rack）。
  * 统一映射 Live 11 的前 8 个标准语义宏旋钮：`Macro 1: Cutoff/Brightness`、`Macro 2: Resonance/Tone`、`Macro 3: Attack/Pluck`、`Macro 4: Release/Decay`、`Macro 5: Glide/PitchMod`、`Macro 6: Drive/Saturation`、`Macro 7: Width/Chorus`、`Macro 8: Space/Mix`。Agent 只需拧语义宏，彻底绕过第三方 VST 内部黑盒 GUI。

---

## 6. Ableton Live 11 Suite 宿主控制桥专项设计（驱动隔离架构）

针对本机 `/Applications/Ableton Live 11 Suite.app`（实测版本 `11.3.43`）的 Live Object Model (LOM) 特性，采用 **「外部驱动彻底隔离 + 内部 `DawBackend` 抽象适配层」** 架构：

1. **外部驱动零代码嵌入**：通过 `uvx --from ableton-mcp ableton-mcp-install-script` 独立安装与升级 `AbletonMCP`（v1.9.0，MIT 协议，60 个 LOM 能力，100% 本地 `127.0.0.1:9877` 监听），**不将其源码嵌入 `sonaloom` 仓库**。
2. **内部 `DawBackend` 抽象协议 + `AbletonMcpAdapter`**：`sonaloom/src/sonaloom/bridge/` 定义 DAW 无关的 `DawBackend` 接口，薄适配器直连本地 `9877` 端口，并在握手时检查驱动版本与能力集；未来若遇到上游能力边界，可无缝切换自研适配器而不改动上层编曲引擎。
3. **第三方插件 128 参数分水岭策略**：实测表明 `OTT`（20 参数）、`ValhallaVintageVerb`（18 参数）等中小参数 VST3 插件开箱即用、全部旋钮可直接读写；而 `Serum`、`Omnisphere`、`Keyscape` 等超 128 参数插件需提前配置关键旋钮并存为 `.adg` Rack，脚本一行加载 `.adg` 即可同时切预设与调音色。
4. **音频渲染闭环（M4L 优先）**：Live LOM 无静默 `export_audio()` 接口。优先在 Master 轨挂载轻量 **Max for Live 实时录音归档设备**（Live 11 Suite 原生自带 M4L），将工程指定段落自动内录落盘供 `mix-analyzer` 分析；完整离线导出时辅以 AppleScript 触发 `Cmd+Shift+R` 确认。
5. **工程版本快照保护**：每次大粒度生成或修改前自动递增保存版本（`v01_skeleton.als` → `v02_arranged.als` → `v03_refined.als`），避免大量 LOM 写入污染用户的 `Cmd+Z` 撤销历史。

---

## 7. 推荐项目目录结构（Skills-first 规范）

延续你在 `mix-analyzer` 与 `LightWeave Memory` 中建立的工程规范，项目仓库根目录为 `/Users/aizen/projects/sonaloom`：

```text
sonaloom/
├─ docs/                            # 架构方案与设计文档
├─ .plugin/                         # Agent 插件清单与宿主适配层 (Antigravity / Codex / Claude)
├─ skills/                          # 控制面：教 Agent 怎么企划、拆解与迭代
│  ├─ compose-beat-from-brief/      # 入口 A：纯文字需求 → BeatSpec
│  ├─ flip-audio-to-project/        # 入口 B：Suno/参考音频 → 角色分流与重铸
│  ├─ refine-ableton-session/       # 对话式局部修改与听觉自检迭代
│  └─ curate-sound-assets/          # 本机采样与 .adg 预设入库标定
├─ knowledge/                       # 知识层（同步自 aizen-knowledge-base 并结构化）
│  ├─ playbooks/                    # L1：各子曲风全曲蓝图 (.md)
│  ├─ rules/                        # L2：调式/音域/Live 11 设备白名单/增益基准 (.json)
│  └─ catalog/                      # L3：sound-catalog.json (本机采样与 .adg 标签字典)
├─ src/sonaloom/                    # 确定性数据面 (Python Core)
│  ├─ spec/                         # BeatSpec Schema 定义与强校验器
│  ├─ music/                        # 乐理、Voicing、Groove 微律动、808 滑音、过渡算子
│  ├─ audio_flip/                   # 入口 B 管线：源分离封装、BPM 校准、MIDI 清洗、重音提取
│  ├─ bridge/                       # DawBackend 抽象协议 + AbletonMcpAdapter（直连外部驱动）
│  └─ verify/                       # 静音/削波/调性体检 + mix-analyzer 适配器
├─ m4l_devices/                     # Max for Live 自动内录回听设备 (.amxd)
├─ schemas/                         # JSON Schema 契约文件
├─ scripts/                         # 资产扫描标定、环境体检、一键安装脚本
└─ tests/                           # 乐理/算子单测、离线 BeatSpec 编译测试、Mock Bridge 测试
```

---

## 8. 分阶段实施路线图（约 6–8 周跑通高可用版本）

```mermaid
flowchart LR
    P0["Phase 0\n资产与环境地基\n(3-5天)"] --> P1["Phase 1\nLive 11 深度控制桥\n(1-2周)"]
    P1 --> P2["Phase 2\nBeatSpec 与单曲风正向 MVP\n(2周)"]
    P2 --> P3["Phase 3\n全曲编排与听觉闭环\n(1-2周)"]
    P3 --> P4["Phase 4\nSuno Flip 入口集成\n(1-2周)"]
```

| 阶段 | 核心目标 | 关键交付物 | 完成验收标准（DoD） |
| :--- | :--- | :--- | :--- |
| **Phase 0**<br>地基搭建 | 盘点本机 Live 11 环境并建立首批高质量标定资产库 | 1. 复用 `mix-analyzer` 扫描 Live 11 可用设备与 VST3/AU<br>2. 精选 50–80 个采样（自动测基频入库）+ 15–20 个统一 8 宏 `.adg` 预设 | 任意挑选库中 808 采样，自动补偿音高后弹奏标准 `C1` 与正弦波基准误差 `< 5 cents`。 |
| **Phase 1**<br>宿主手脚 | 打通 Ableton Live 11 稳定高速读写与 Arrangement 铺排 | 1. `SonaLoomBridge` Remote Script + MCP Server<br>2. 异步加载锁、MIDI 批量写入、侧链绑定、版本快照脚本 | 10 秒内通过脚本在 Live 11 自动建 6 轨、载入 `.adg`、写入带微偏移的 8 小节 Clip 并无报错铺到时间线。 |
| **Phase 2**<br>单曲风 MVP | 跑通入口 A 核心链路，先死磕打透 **1 个标杆曲风**（如 Pluggnb 或 Memphis/Dark Trap） | 1. `BeatSpec` Schema 与 Python 编译器<br>2. 鼓组 Groove、和弦 Voicing、808 滑音算子与该曲风 Playbook | 输入一句话风格描述，一键产出 8–16 小节核心 Hook Loop，盲听达到商业 Type Beat 骨架水准。 |
| **Phase 3**<br>整曲与闭环 | 从 Loop 升级为完整 48–64 小节结构并接通“耳朵” | 1. 段落声部矩阵、Drop-out/反向过渡、共享空间返回轨<br>2. M4L 内录 + 接入 `mix-analyzer` 体检与多模态听审修复 | 一键生成完整带 Locator 标记的 `.als` 工程；故意静音一轨或制造低频冲突时，闭环能自动检出并修正。 |
| **Phase 4**<br>Suno Flip 融合 | 接入入口 B，打通 Suno / 参考音频到干净工程的智能重铸 | 1. 源分离 + BPM 对齐 + 旋律 MIDI 清洗去重脚本<br>2. Simpler 切片挂载 + 底盘重铸 + 以原曲为 Reference 的 `mix-analyzer` 对齐 | 拖入任意一首满意的 Suno 嘻哈/电子音频，自动生成“保留氛围采样/清洗旋律 + 本机硬核鼓与 808 重铸”的干净 `.als` 工程。 |

---

## 9. 核心风险与工程盲点清单（避坑指南）

1. **808 采样基频偏移导致“全曲低频跑调”**  
   * *对策*：资产入库强制执行 YIN 基频与音分检测，加载至 Simpler 时自动写入 `Transpose` / `Detune` 补偿。
2. **“耳聋 Agent”交出残废工程（静音轨、滤波器闷死、插件未授权白噪音）**  
   * *对策*：Phase 3 强制引入内录回听 + 轨道 RMS 静音/削波检查 + `mix-analyzer` 频谱与单声道相关性校验。
3. **Suno 音频 BPM 轻微漂移与 808 滑音转 MIDI 碎裂**  
   * *对策*：Flip 入口先执行节拍网格检测与 Live `Warp` 量化锁定；绝不直接把音频转出来的碎裂 Bass MIDI 喂给合成器，而是提取和弦根音与重音节奏后，用确定性 808 算子重新生成标准 Legato 滑音。
4. **Live 11 vs Live 12 设备代差引发加载失败**  
   * *对策*：在 L2 规则层建立基于本机实测的 `live11-device-manifest.json`，Schema 校验阶段直接拦截不存在的设备（如 `Roar`、`Auto Shift`）并自动映射替代链。
5. **“贴唱 Beat”与“纯享电子”的声部密度冲突**  
   * *对策*：`BeatSpec` 顶层强制指定 `mode: vocal_ready_beat | full_instrumental`，贴唱模式自动限制中频乐器并发数并预留 `300 Hz – 3 kHz` 中央频谱空间。
6. **“8 小节复制粘贴综合征”导致的机械听感**  
   * *对策*：编译器强制在每 4/8 小节末尾注入微差分（鼓组 B 段变化、句尾过门、副歌第 5–6 小节加层与进段落前抽空）。
7. **Suno 外部自动化接口的合规与稳定性风险**  
   * *对策*：架构层面保持 **音频文件解耦**——不依赖脆弱的第三方非官方 Suno 爬虫 API；个人工作流可通过官方 Suno MCP 或直接拖入 Suno Studio 导出的 WAV/Stems 文件夹触发入口 B，且同样无缝兼容任意本地参考曲或 Splice 采样。
