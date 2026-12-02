# SonaLoom 项目开发进度与核心决策记录

> **用途**：防跨会话/上下文压缩失忆的唯一进度真源。每次迭代里程碑变更、架构决策更新或踩出宿主实机边界时，同步维护本文件。  
> **总体架构蓝图**：[AI驱动DAW嘻哈电子自动编曲系统_总体架构方案.md](AI驱动DAW嘻哈电子自动编曲系统_总体架构方案.md)

---

## 1. 当前状态总览

- **当前所处阶段**：**迭代一（Iteration 1）—— 已完成验收，准备进入迭代二**
- **宿主实测环境**：macOS + Ableton Live 11.3.43 Suite（Education 版，全功能含 M4L 与 Python 3 Remote Scripts）
- **外部驱动状态**：`uvx --from ableton-mcp ableton-mcp-install-script` 独立安装 `AbletonMCP v1.9.0`（监听 `127.0.0.1:9877`，与本仓源码 100% 隔离）；已配置 `~/.config/ableton-mcp/safety.json` 开启 `delete` 权限以支持 `SL_` 托管轨道清理
- **Git 提交策略**：暂不自动 commit，由用户显式确认后再提交

---

## 2. 已拍板的核心架构决策（不可随意回退）

| 编号 | 决策主题 | 最终结论 | 原因与边界 |
| :--- | :--- | :--- | :--- |
| **D-01** | 生成路线 | **双入口融合（入口 A 正向编曲 + 入口 B Suno Flip 重铸）** | 共享 85% 底层底座；入口 A 先行打透，入口 B 复用同一套 `BeatSpec`、资产库与算子重铸干净底盘。 |
| **D-02** | DAW 驱动隔离 | **外部 `uvx` 独立安装驱动 + 内部 `DawBackend` / `AbletonMcpAdapter`** | 不嵌入第三方 4000 行 Remote Script 源码；保留抽象接口，未来可无缝替换自研桥。 |
| **D-03** | 创作权与算子粒度 | **混合细粒度（AI 掌控音乐创意，Python 算子只做精密加工）** | Agent 自由写和弦、鼓点步进、旋律/808 乐句骨架与局部修饰标签；Python 算子负责 Voicing、Swing 微偏移、力度起伏、滚奏展开、Legato 滑音重叠与段落前抽空。 |
| **D-04** | `BeatSpec` 格式 | **标准 JSON + JSON Schema（`schemas/beat-spec.schema.json`）** | Python 标准库零依赖、结构校验严格、大模型输出稳定不翻车。 |
| **D-05** | 首批核心曲风 | **4 大曲风 Playbook 全覆盖：合成器 Trap（Don Toliver / Yeat）、Dark Trap、Memphis、Drill** | 引擎代码 100% 曲风无关，曲风差异全部沉淀在 `knowledge/playbooks/`，不写死进 Python 代码。 |
| **D-06** | 旧轨清理策略 | **渲染前自动删除以 `SL_` 开头的旧轨道；严禁触碰任何非 `SL_` 轨道** | 支持同一 Live 工程反复迭代生成而不堆垃圾轨，同时绝对保护用户原有音轨。 |
| **D-07** | 代码与注释规范 | **规范模块化结构、中文为主的注释（保留英文术语/字段）、不做过度防御性编程** | 聚焦核心业务主链路，保持代码紧凑清晰、可读性强。 |

---

## 3. 已踩清的 Ableton Live 11.3.43 真机边界

1. **第三方 VST3 参数 128 分水岭**：`OTT`（20 参）、`ValhallaVintageVerb`（18 参）开箱自动暴露全部旋钮并支持名称/归一化值读写；`Serum`、`Omnisphere`、`Keyscape` 等超 128 参插件默认仅暴露 `Device On`，后续在迭代二统一用 `.adg` Rack 映射 Macro 解决。
2. **`set_track_mixer` 与 `edit_structure` 强校验 `target_id`**：写入混音台或删除轨道前必须先查询目标轨道的 `target_id`（`AbletonMcpAdapter` 已内置封装）。
3. **Live 11 `CuePoint.name` 为只读属性**：`create_locator` 命名在 Live 11 会报错 `can't set attribute`，因此默认关闭（`include_locators=False`），保留为 Live 12+ 可选参数。
4. **`search_browser` 盲搜全树易超时**：应使用确定路径 `get_browser_items_at_path` 或缓存精确 `item_uri`。

---

## 4. 四轮迭代总路线与进度追踪

### 已完成：底座验证与垂直切片 Demo #0
- [x] 初始化 `sonaloom` 单仓 Monorepo 骨架、架构文档归档与 README `uvx` 指南
- [x] `uv / uvx` 安装外部 `AbletonMCP v1.9.0` 驱动，清理临时参考仓实现彻底隔离
- [x] 实现 `DawBackend`、`AbletonMcpAdapter` 与 `render_beat_to_daw`
- [x] 真机跑通 Live 11 原生音源 + 第三方 VST3（`Serum` / `OTT` / `ValhallaVintageVerb`）加载与调参
- [x] 跑通 16 小节 5 轨 Pluggnb 垂直切片 Demo 并统一全仓中文注释规范

### 迭代一（已完成验收）：通用 JSON `BeatSpec` + 细粒度原子算子 + 4 大曲风 Playbook + Agent 编曲 Skill
- [x] 新建 `docs/PROGRESS.md` 锁定进度与核心决策
- [x] 定义 JSON `BeatSpec` Schema（`schemas/beat-spec.schema.json`）与 `spec/` 加载器
- [x] 将 `music/` 重构为曲风无关的细粒度原子算子（和弦 Voicing/扫弦、鼓组步进/Swing/局部滚奏/抽空、旋律/808 音符乐句 + Legato 滑音、通用编译器）
- [x] 在 `AbletonMcpAdapter` 与 `renderer.py` 实现 `SL_` 前缀轨道自动清理与重建（严格保护非 `SL_` 轨道）
- [x] CLI 新增 `sonaloom render <spec.json>`（支持 `--dry-run`、`--keep-existing`、`--play`）
- [x] 编写 4 份高质量曲风 Playbook：
  - `knowledge/playbooks/synth-trap-don-yeat.md`（Don Toliver / Yeat 合成器 Trap）
  - `knowledge/playbooks/dark-trap.md`（Dark Trap）
  - `knowledge/playbooks/memphis.md`（Memphis 说唱伴奏，融合 `aizen-knowledge-base` 经验）
  - `knowledge/playbooks/drill.md`（UK / NY / Sexy Drill）
- [x] 编写 `skills/compose-beat-from-brief/SKILL.md`（指导 Agent 按简报 + Playbook 产出合规 `BeatSpec` JSON 并渲染）
- [x] 同步 `docs/flows.json` 并重新生成 `docs/code-map.html`
- [x] 单元测试全绿（10/10）+ 真机在空白 Live 11 工程验收：**同一引擎零改动先生成 UK Drill，再自动删除 4 条旧 `SL_` 轨（原非 `SL_` 轨完好无损）无缝切换生成 Don Toliver / Yeat 合成器 Trap**

### 迭代二（规划中）：本机音色资产层（Phase 0 实战化）
- [ ] 扫描本机 Live 11 工厂库、第三方 VST3 与用户鼓组采样，生成 `knowledge/catalog/sound-catalog.json`
- [ ] 编写 808 采样自动基频/音分检测标定脚本（解决采样跑调）
- [ ] 沉淀首批常用 `Serum / Omnisphere / Keyscape` 的 `.adg` 宏标准化预设

### 迭代三（规划中）：混音路由、听觉闭环与对话式局部改曲
- [ ] 增加 Kick → 808 侧链路由、共享 Room/Hall/Delay Return 轨与贴唱中频让位算子
- [ ] 接通 M4L 内录 / 音频导出 + 复用 `mix-analyzer` 自动频谱/相位/低频冲突体检
- [ ] 实现 `skills/refine-ableton-session/`（保留工程现状，仅局部重写指定单轨或段落）

### 迭代四（规划中）：入口 B（Suno / 参考音频智能 Flip 重铸）
- [ ] 实现 `audio_flip/`（源分离、BPM 网格校准、旋律转 MIDI 清洗去重、`Simpler` 切片挂载）
- [ ] 实现 `skills/flip-audio-to-project/`，复用前 3 轮资产与算子完成“氛围采样保留 + 底盘 100% 重铸 + 参考曲对齐混音”
