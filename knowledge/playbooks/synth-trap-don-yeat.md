# 曲风 Playbook 2.0：现代合成器 Trap（Don Toliver *OCTANE* / Yeat / 广泛合成器 Trap）

> **核心听感**：极窄、极狠的纯单声道超低频底盘（Sub 占全曲能量 57%–67%），对抗极宽、失谐、带太空迷幻或工业未来感的立体声合成器星海；中低频 `150–400 Hz` 极其干净（< 10%），靠**强节奏断奏 Riff + 剧烈段落反差（Beat Switch / 滤波骤降）**立住商业级高级感。  
> **数据来源**：基于 [现代合成器Trap深度调研报告.md](../../docs/research/现代合成器Trap深度调研报告.md)（实测 `Don Toliver - ATM` / `Call Back` + `Yeat - COMË N GO` + *OCTANE* / *2093* / *ASTROWORLD* / *A Great Chaos* 制作人拆解）。

---

## 1. 四大商业制作人风味模板（写 Spec 前先选定一条）

| 风味子支线 | 代表参考 / 制作人 | 推荐 BPM | 推荐调式 | 核心编曲签名 |
| :--- | :--- | :---: | :---: | :--- |
| **A. Neon Sci-Fi / *OCTANE* 推进流** | Don Toliver（*Call Back*, *ATM*, *E85*）<br>206Derek / Jahaan Sweet / Roark Bailey | `124–136`（Club-Trap 推进）<br>或 `84–88 / 168–176`（重甩） | `minor` / `dorian` | **铁板单声道 Sub（corr > 0.95）+ 极宽闪烁合唱 Pluck/Pad（side > 0.55）** + 机械弹跳单音 Riff 切入 + 剧烈 Beat Switch / `-12 dB` 低通滤波桥 |
| **B. Mike Dean 电影模拟迷幻流** | Don Toliver（*Rosary*, *No Idea*）<br>Travis Scott / Mike Dean | `130–148` | `minor` / `harmonic_minor` | 温暖失谐模拟长 Pad + 低音阶梯流动（Slash Chord）+ 高音区大滑音哭泣 Mono Synth Lead + 抽鼓纯合成器星海 Outro |
| **C. BNYX / Yeat 赛博工业流** | Yeat（*COMË N GO*, *2093*, *Rendezvous*）<br>BNYX® / Sapjer / Synthetic | `140–158` | `phrygian` / `minor` | **`1 ↔ b2` 小二度 Phrygian 半音摩擦** + 断奏饱和合成器 Bass/Lead Riff + Reese 切重 808 + **主歌窄干冷 vs 副歌宽亮 Choir/Pad 骤开** |
| **D. F1lthy / Opium 极简暴力 Rage** | Playboi Carti（*WLR*）、Ken Carson（*A Great Chaos*）<br>F1lthy / Star Boy | `135–152` | `minor` / `phrygian` | 极简 2–3 个强力 `power` / Supersaw 脉冲撞击 + 尖锐高音 Bell/Square 反拍对位 + 过载削顶 808 八度跳进 + 贴脸极干硬鼓 |

---

## 2. 和声与旋律铁律（彻底杜绝“口水四和弦 + 机械爬楼梯”）

### 和弦写作规则
1. **极简高记忆优先（2–4 小节循环）**：
   - *OCTANE* 太空速度感：`i7 → bVI(maj7)`（2 小节宽和弦微动）或 `i(add9) → bVI(maj7) → iv7 → v7`；
   - Yeat / BNYX 压迫感：`i5 → bII5`（Phrygian 半音撞击，如 `Em → F`）或单根音踏板叠五度/小二度；
   - Mike Dean 电影流：`i → i/b7 → bVI → bVII`（上层平滑声部连接，下层低音阶梯移动）。
2. **禁止死板每小节按 1 下柱式全音符**：
   - 宽 Pad 层负责长音铺底（`voicing: "open_wide"` 或 `"upper_pad"`，配合平滑声部连接）；
   - Synth Keys / Pluck 层用**切分脉冲或分解音型**（如 *Call Back* 开场闪烁和弦），制造向前推进的弹性。

### 旋律写作规则（耳虫 5 铁律）
1. **蔡加尼克未完成闭环**：2–4 小节核心 Motif 结尾刻意悬停在 `5`、`b6`、`b2` 等未解决音上（或抢拍切入下小节），制造“永远听不完”的循环上瘾感。
2. **先立切分与留白，再填音高**：80% 音符落在 3–4 个紧邻窄音高（含至少 35%–45% 休止空白），重音错开正拍与 808 推拉错位，第 4 小节只改尾音（A → A' → A → B），**严禁音阶上下爬楼梯**。
3. **半音摩擦 + 单次特征大跳**：核心围绕 `1 ↔ b2`（Phrygian）或 `5 ↔ b6`（自然小调）做半音拉扯，再在第 3/4 拍甩出 1 次五度/八度大跳钉住记忆点。
4. **声部错峰分工**：主 Riff 轨（窄、靠前、短促切分）与宽和声垫（宽、靠后、慢动，Pad 动时 Lead 歇）严格错开。

### 前卫创意 FX 语义预设（本机 Live 11 实测开箱即用）
- **Lo-Fi 暗暖磁带茧房（*MY EYES* Part 1 范式）**：`catalog://fx/retro_fi_stereo`（`preset: "my_eyes_lofi_cocoon"`）或 `catalog://fx/abbey_road_j37_tape_stereo`（`preset: "j37_tape_warmth"`）
- **太空八度发光星海（*9AM in Calabasas* / *Trance* 尾奏）**：`catalog://fx/valhalla_shimmer`（`preset: "shimmer_ethereal_cloud"`）或 `catalog://fx/valhalla_supermassive`（`preset: "supermassive_space_wash"`）
- **节奏泵吸 / 1/16 门控切割**：`catalog://fx/one_knob_pumper_stereo`（`preset: "pumper_quarter_bounce"`）、`catalog://fx/auto_pan`（`preset: "trance_gate_16th"`，0° 相位颤音）
- **电子管谐波染色 / 复古降采样颗粒**：`catalog://fx/black_box_analog_design_hg_2_ms`（`preset: "tube_harmonic_grit"`）、`catalog://fx/redux`（`preset: "lofi_bitcrush_grit"`）

---

## 3. 鼓组、808 与量化混音基线（对齐商业实测数据）

### 鼓组与低频黄金法则
- **旋律越宽越满，鼓组越要干脆极简**：
  - Clap/Snare 稳钉反拍（半速 `2.0` 拍，或 126 BPM Club-Trap 推进律动）；
  - Kick 走紧致弹跳切分（如 `0.0, 1.5, 2.75` 或 `0.0, 0.75, 2.5`），**保留 9–11 dB Crest 瞬态余量**，绝不把鼓压扁；
  - Hi-Hat 克制留白，只在每 2/4 小节转折处插 1–2 处干脆 `1/32` 滚奏（`step: 0.125`）+ 切分 Perc 点缀；
  - **段落切换必做抽鼓**（`dropout_last_beats: 0.5–1.0`），让下一段 Drop 砸得更狠。
- **低频策略（34–57 Hz 黄金区）**：
  - 主根音首选 **`C#1 (34.8 Hz)` ~ `Bb1 (56.6 Hz)`**（`octave_range: [1, 2]`）；
  - **Intro / Bridge** 用过滤后的 **Reese Bass** 托起电影张力，**Hook** 切回重击 **808**；
  - 主 Sub 必须铁板居中（`<120 Hz` 相关性 > `0.85`，理想 > `0.95`）；Yeat/BNYX 风味可在上层叠少量失真谐波拉出引擎轰鸣感。

### 声学体检目标（对齐 `sonaloom verify`）
| 声学指标 | 商业实测基准（*ATM* / *Call Back* / *COMË N GO*） | 纯伴奏（未加人声）目标值 |
| :--- | :---: | :---: |
| **Sub `20–60 Hz` 能量占比** | `57% – 67%` | 绝对低频主角，稳固饱满 |
| **Low-Mid `150–400 Hz` 占比** | **`5.6% – 9.0%`** | **严格 < 18%（越接近 10% 越通透，严防浑浊！）** |
| **Mid `400–3000 Hz` 贴唱留白** | `7.8% – 17.3%`（已含主唱！） | 纯伴奏给主唱留出中央通道，不堆厚中频锯齿 |
| **Crest Factor（峰值-均方根差）** | `9.1 – 10.9 dB` | `9 – 14 dB`（有冲击力不发瘪） |
| **低频 `<120 Hz` 单声道相关性** | `0.88 – 0.99`（Yeat 失真层可低至 `0.55`） | `>= 0.85`（主 Sub 锁死单声道） |
| **每轨强制定点高通（`highpass_hz`）** | 实测低中频干净的头号原因 | **Pad / Keys / Lead 全员 `160–220 Hz` 高通**，零例外 |

---

## 4. 商业级段落编排模板（拒绝“从头到尾铺满”）

1. **电影反差 / *ATM* 风格（24–32 小节）**：
   - `Intro (4 小节)`：单音强节奏 Synth Riff 独奏（带低通暗化）或 Dreamy Keys 铺垫；
   - `Build / Switch (4 小节)`：宽失谐 Pad/Brass 切入 + Reese Bass 托起，末拍抽空；
   - `Hook A (8 小节)`：重 808 + 硬鼓全开 + 主 Riff；
   - `Bridge / Filter Drop (4 小节)`：抽干鼓组与 808，仅留大幅低通闷住的宽 Pad（制造 `-10~12 dB` 呼吸低谷）；
   - `Verse / Hook B (8 小节)`：主歌抽掉高频 Lead 给说唱让位，或副歌二次叠加高音 Bell/宽 Choir 全面引爆。
2. **极速推进 / *Call Back* & *COMË N GO* 风格（16–24 小节）**：
   - `Intro (2–4 小节)`：极宽切分 Synth 和弦或饱和断奏 Bass Riff 直接定调（无废话）；
   - `Verse (8 小节)`：窄而干冷的鼓 + 重 Sub + 极简 Riff，把中频空位留给主唱；
   - `Hook (8 小节)`：瞬间叠入极宽明亮的 Pad / Choir + 活跃 Hi-Hat，打出强烈的“窄暗 → 宽亮”爆发。

---

## 5. 本机 Ableton Live 11 Suite 精选 `catalog://` 音色与效果链配方

> 编写 `BeatSpec` 时**一律优先使用下列 `catalog://` 语义 ID**（渲染器自动映射本机实测 URI，切勿手写 `FileId_xxxx`）。

- **鼓组（干脆硬核）**：
  - `catalog://drums/808_core_kit`（主力 Trap 鼓组）或 `catalog://drums/909_core_kit`（偏 *Call Back* 126 BPM 推进感）
  - 效果链：`catalog://fx/drum_buss`（推 `Drive / Crunch / Transients`）；`sends` 归零保持贴脸干脆
- **主 808 / Sub（单声道重击）**：
  - `catalog://bass/hip_hop_sub_bass`（最稳纯厚 Sub）或 `catalog://bass/808_drifter` / `catalog://bass/sub_808_pitch_boom`
  - 效果链：`catalog://fx/saturator`（轻中度 `Drive` + `Soft Clip` 补小音箱可听泛音）；`sends` 归零
- **Reese 铺底（Intro / Bridge 氛围）**：
  - `catalog://bass/reese_bass_filtered` 或 `catalog://bass/basic_reese_bass`
- **极宽合成器 Pad（*Call Back* / Mike Dean 星海）**：
  - `catalog://pad/biig_saw_pad`、`catalog://pad/dark_poly_pad`、`catalog://pad/5ths_detuned_pad`、`catalog://pad/after_glow_pad`
  - 混音：`highpass_hz: 180` + `catalog://fx/valhalla_vintage_verb`（`Mix: 0.30–0.38, LowCut: 0.42`）+ Return 发送 `sends: {"A": 0.25}`
- **切分 Keys / Bell 点缀**：
  - `catalog://keys/plucked_keys`（*Call Back* 切分脉冲）、`catalog://keys/dark_sky_keys`、`catalog://keys/basic_bell_keys`、`catalog://keys/e_piano_dreamy`（*ATM* 式 Dreamy Intro）
  - 混音：`highpass_hz: 180–220` + `catalog://fx/valhalla_delay`（节拍同步空间感）
- **核心 Riff / Rage Lead**：
  - `catalog://lead/saw_stack`、`catalog://lead/saw_detune_sync_lead`、`catalog://lead/fm_glide_lead`（Mike Dean 大滑音）、`catalog://lead/basic_sine_drive_lead`
  - 混音：`highpass_hz: 200` + `catalog://fx/ott`（`Depth: 0.20–0.32`）+ `catalog://fx/valhalla_vintage_verb`（`Mix: 0.20–0.28, LowCut: 0.45`）
