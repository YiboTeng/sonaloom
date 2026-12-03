# 现代合成器 Trap 深度调研报告（Don Toliver *OCTANE* / Yeat / 广泛合成器 Trap）

> **阶段**：Phase 5A（纯调研分析与配方沉淀，不动引擎代码）  
> **研究样本**：
> 1. **本机 3 首实测音频（定量声学分析 + 多模态亲耳听审）**：`Don Toliver - ATM.mp3`（*OCTANE*）、`Don Toliver - Call Back.mp3`（*OCTANE*）、`Yeat - COMË N GO.mp3`（*Dangerous Summer*）；
> 2. **全网公开曲库与制作人拆解**：Don Toliver *OCTANE*（2026 年 1 月，18 轨，制作阵容 206Derek / BNYX / Mike Dean / Jahaan Sweet / Wheezy / Cardo / FnZ / Synthetic）、Don Toliver *Hardstone Psycho*（含 `aizen-knowledge-base` 中《TORE UP》拆解）、Yeat（*2093* / *Up 2 Më* / BNYX）、Travis Scott（*ASTROWORLD* / *UTOPIA* / Mike Dean）、Playboi Carti & Ken Carson（F1lthy / *A Great Chaos*）。

---

## 一、本机 3 首标杆曲实测声学数据对比（硬核基准）

通过 `.venv`（`librosa` + `scipy` + `numpy`）对 3 首商业母带成品进行全曲定量测绘，得出以下极其关键的声学铁律：

| 实测指标 | Don Toliver — *ATM* | Don Toliver — *Call Back* | Yeat — *COMË N GO* | 商业合成器 Trap 黄金规律 |
| :--- | :---: | :---: | :---: | :--- |
| **时长 / 实测 BPM** | 180.7s / **84.7（169.4）BPM** | 123.8s / **126.1 BPM** | 198.6s / **143.6 BPM** | 并非只有 140 BPM！涵盖慢速重甩（~85/170）、中速推进（~126）与标准 Rage（140–157） |
| **实际低频重力 / 调式** | `D1 (36Hz)` ↔ `Bb1 (56.6Hz)` ↔ `E2`（小调/暗黑） | `C#1 (34.8Hz)` 为核心（`C#m / D#m` 暗亮交织） | `E1 (42.0Hz)` ↔ `F1 (43.5Hz)`（**E Phrygian 半音摩擦**） | **Sub 根音集中在 34–57 Hz（C#1–Bb1）**，极少复杂转调 |
| **RMS / Crest 动态** | `-9.79 dBFS` / **10.85 dB** | `-8.62 dBFS` / **9.10 dB** | `-8.88 dBFS` / **9.31 dB** | 极响的商业母带依然保留 **9–11 dB** 瞬态余量（靠削波+干净低频，绝非把鼓压扁） |
| **Sub `20–60 Hz` 占比** | **57.18%** | **63.26%** | **67.31%** | **超低频是绝对主角**，占全曲能量的 **57%–67%** |
| **Bass `60–150 Hz` 占比** | 17.19% | 9.50% | 13.74% | 紧实托底，不臃肿 |
| **Low-Mid `150–400 Hz`** | **7.03%** | **5.65%** | **8.99%** | **极其干净的“挖空区”！** 必须严控在 **10% 以下**，这是去浑浊的头号密码 |
| **Mid + High-Mid `400–3k`** | 15.00%（含人声） | 17.34%（含人声） | 7.79%（含人声） | 连加了主唱后中频都不到 18%！纯伴奏必须给主唱留出巨大中央空位 |
| **低频 `<120 Hz` 相关性** | `0.877`（偏居中） | **`0.991`**（铁板单声道） | `0.551`（宽失真 Bass 层） | 主 Sub 钉死单声道；Yeat/BNYX 流派会在上层叠宽失真谐波制造“引擎轰鸣” |
| **中高频 `400–8k` 宽窄** | `corr=0.792 / side=0.341` | **`corr=0.471 / side=0.600`** | `corr=0.823 / side=0.312` | *Call Back* 教科书级对比：**纯单声道低频 + 极宽星海合成器** |

---

## 二、3 首标杆曲逐段亲耳听审细拆

### 1. Don Toliver — *ATM*（*OCTANE* Track 6，206Derek / C.N.O.T.E. / Prince 85）
- **结构设计（极致的反差与 Beat Switch）**：
  - `0:00–0:11` **Dreamy R&B Intro**：温暖电钢 + 柔 Pad + 旋律人声，结尾字 `"house too"` 走节拍延迟切片重复（Delay Throw）制造吸入悬念；
  - `0:11–0:22` **突然 Beat Switch 引爆**：彻底抽干温暖 R&B，**先独奏 4 拍强机械弹跳感的单音合成器 Riff（带明显切分跳跃与滤镜质感）**，第 5–8 拍切入宽阔失真大合成器 Brass/Pad 和弦把张力顶满；
  - `0:22–1:20` **主 Drop**：85/170 BPM 沉重甩头鼓组，硬 Clap/Snare 钉死反拍，**Hi-Hat 极克制留白 + 突发性 1/32 干脆滚奏 + 切分 Perc**；极简超深 808（`D1 / Bb1`）留出宽阔空间；
  - `1:20–1:28` **骤降 12 dB 滤波桥段**：RMS 从 `-7.5 dB` 暴跌至 `-19.3 dB`，频谱质心从 `3300 Hz` 跌回 `1291 Hz`（大幅低通闷住 + 抽干低频），随后二次砸回高潮；
  - `2:40–3:00` **滤波淡出尾奏**。
- **核心启示**：**别从第 1 拍就一股脑堆满！** 用“单音强节奏 Synth Riff 独奏 2–4 小节 → 宽合成器和弦进入 → 重鼓 808 砸落 → 中段暴跌 12 dB 滤波桥”就能瞬间做出商业大专的电影感。

### 2. Don Toliver — *Call Back*（*OCTANE* Track 10，206Derek / Jahaan Sweet / Roark Bailey）
- **结构与音色**：
  - **无废话极速开场**：前 2 小节直接甩出极宽（`side_ratio = 0.60`）、闪烁带合唱失谐的 Pluck/Synth 和弦切分律动，配一记 `C#1` 重 808 瞬间定调；
  - **节奏型突破（126 BPM 推进感）**：不是拖沓的 140 BPM 半速，而是紧致、不断向前推的 126 BPM Club-Trap 融合律动，Kick 密集紧绷、鼓点极具弹性；
  - **声场黄金模板**：`low_120hz_corr = 0.991`（纯单声道超低频）配 `mid_400_8k_corr = 0.471`（极宽合成器星海），人声和 Kick/808 稳站正中央，毫不打架。
- **核心启示**：合成器 Trap 不必非要写 4 个复杂和弦！**2 和弦微动 + 极致宽立体声合唱/延迟合成器 + 铁板单声道 Sub + 126 BPM 紧致推进鼓组**，就能写出极高级的现代感。

### 3. Yeat — *COMË N GO*（BNYX® / Sapjer）
- **结构与音色**：
  - `0:00–0:08` **标志性失真脉冲 Riff 开场**：开场即甩出带模拟饱和 + 断奏切分脉冲的合成器 Bass/Lead Riff，核心围绕 **`E` ↔ `F` 小二度 Phrygian 半音摩擦**建立冷酷、电子摇滚/赛车引擎般的压迫感；
  - `0:08–0:15` **滤波渐亮推升**：滤镜缓缓打开 + 高音长音铺底，把张力拉到 Drop 边缘；
  - `0:15–0:30` **BNYX 工业重型主歌**：143.6 BPM 硬朗 Trap 鼓组，Sub 能量占全曲 **67.3%**，低频带饱和失真宽度（引擎轰鸣感），中频保持极度干冷克制；
  - `0:30+` **副歌频宽骤然打开（`"Go up, go down"`）**：上方突然叠入明亮宽阔的合成器 Pad / Choir 长音 + 更密集的弹跳 Hi-Hat，与干冷主歌形成极强“窄暗 → 宽亮”对比！
- **核心启示**：**Phrygian 半音摩擦（`1 ↔ b2`）+ 断奏脉冲节奏合成器 + 主歌窄干 / 副歌宽亮大反差**，是 Yeat / BNYX 辨识度的核心密码。

---

## 三、广泛合成器 Trap 曲库横向汇总（*OCTANE* 全专 + Yeat + Travis Scott + Opium/Rage）

综合调研 *OCTANE* 重点曲目（`E85` 132 BPM Bm、`Rendezvous feat. Yeat` 157 BPM Gm、`Tiramisu` 133 BPM Bm、`Rosary feat. Travis Scott` 148 BPM C#Maj、`ATM`、`Call Back`）、Don Toliver *TORE UP*（Post-Punk 粗粝失真采样 + Omnisphere 失真 Bass + Hi-Hat 起手简化 808）、Yeat *2093 / Up 2 Më*、Travis Scott / Mike Dean（*ASTROWORLD / UTOPIA*）以及 Playboi Carti / Ken Carson（F1lthy / *A Great Chaos*），现代合成器 Trap 可收敛为 **4 大成熟制作人风味模板**：

| 风味流派 | 代表制作人 / 曲目 | BPM / 调式 | 和声与旋律核心手法 | 标志性效果链与混音秘诀 |
| :--- | :--- | :--- | :--- | :--- |
| **1. Neon Sci-Fi / *OCTANE* 太空速度感** | 206Derek, Jahaan Sweet, Roark Bailey（*Call Back*, *ATM*, *E85*） | `124–136` 或 `85/170`<br>`minor` / `dorian` | 2–4 小节宽和弦（`m7/m9/sus2`）+ 强节奏单音机械 Riff 切入 + 剧烈 Beat Switch / 12 dB 滤波桥 | **单声道 Sub（corr > 0.95）+ 极宽合唱/失谐合成器（Chorus/Ensemble）+ `150–400 Hz` 深挖低切 + 节拍同步 Delay 尾音** |
| **2. Mike Dean 模拟电影迷幻流** | Mike Dean, Travis Scott（*Rosary*, *Utopia*, *Astroworld*） | `130–148`<br>`minor` / `harmonic_minor` | 渐进攀升小调延伸和弦（`i → bVI → bVII → i` + 低音阶梯移动/Slash Chord）+ 高音区哭泣式滑音 Mono Synth Lead（大幅 Portamento） | **模拟磁带/电子管饱和（Saturator）+ Juno 式宽 Chorus + 3–5s 长尾暗混响（HighCut/LowCut）+ 附点八分立体声 Delay + 抽鼓纯合成器 Outro** |
| **3. BNYX / Yeat 赛博工业流** | BNYX, Sapjer, Synthetic（*COMË N GO*, *2093*, *Rendezvous*） | `140–158`<br>`phrygian` / `minor` | **极简 `1 ↔ b2` 半音摩擦脉冲 Riff** + 副歌叠宽亮 Choir/Pad 制造宽窄反差 + Reese 切换重 808 | **808 硬削波/过载泛音（Saturator Soft Clip）+ 鼓组强瞬态（Drum Buss Crunch/Transients）+ OTT 细节放大 + 大幅低通/高通扫频转场** |
| **4. F1lthy / Opium 极简暴力 Rage** | F1lthy, Star Boy（Carti *WLR*, Ken Carson *A Great Chaos*） | `135–152`<br>`minor` / `phrygian` | 极简 2–3 个强力 `power` / 三和弦 Supersaw 脉冲撞击 + 尖锐高音 Bell/Square 反拍对位 + 过载削顶 808 跳八度 | **5–7 声部失谐 Supersaw + 1/4 或 1/8 滤波脉冲 + 808 暴力削波（波形方波化）+ 极干贴脸硬鼓** |

---

## 四、直接反哺 Phase 5B 的代码与引擎改造需求清单

通过对比这 3 首实测曲目与我们迭代一的初版引擎，暴露出 **5 项必须落地的精准升级**（直接指导 Phase 5B 改代码）：

1. **和弦算子升级（`src/sonaloom/music/theory.py` & `chords.py`）**：
   - 新增 **最小移动平滑声部连接（`smooth_voice_leading`）**：基于上一个和弦的音高重心自动转位，消灭生硬乱跳；
   - 新增 **低音转位（Slash Chords，如 `"Amaj7/C#"`、`"Dm/F"`）**，支持 Mike Dean 式稳定上层和弦配流动低音线；
   - 新增 **节奏化分解/琶音模式（`arp_pattern` / `pulse_steps`）**：不再每小节死按 1 下长音，可直接生成 *Call Back* 式的切分脉冲和弦或 *ATM* 式的跳动分解音型！
2. **旋律算子升级（`src/sonaloom/music/melodic.py`）**：
   - 支持 **倚音/装饰滑音前导（`grace_from`）**、**八度/五度叠层（`layer_intervals`）** 与 **力度渐强/渐弱呼吸曲线（`velocity_contour`）**；
   - 在 `compose-beat-from-brief` Skill 立死铁律：**禁止机械音阶爬楼梯**；强制采用 **2 小节强节奏脉冲 Motif（含休止留白 + 半音摩擦或大跳音程）+ 第 4 小节尾音微变**，并支持 **Intro 滤波单音独奏 / 中段低通滤波桥**。
3. **效果器语义调参打通（`src/sonaloom/bridge/renderer.py`）**：
   - 实测并封装 Live 11 原生 4 件套 + 第三方 `ValhallaDelay` 的语义参数：
     - **`Auto Filter`**：同时支持 `highpass_hz`（旋律低切至 `150–200 Hz`，将 `150–400 Hz` 压到 10% 以下！）与 **`lowpass_hz`**（为 Intro/暗 Pad/滤波桥制造 *ATM* 式暗暖对比！）；
     - **`Saturator`**：打通 `Drive`（dB）、`Soft Clip`、`Dry/Wet`（给 808 补上小音箱可听的凶狠中低频谐波）；
     - **`Drum Buss`**：打通 `Drive`、`Crunch`、`Boom`、`Transients`、`Damp`（把原生 `808 Core Kit` 瞬间推出商业冲击力）；
     - **`Chorus-Ensemble`**（Live 11 原生！）：打通宽度与干湿比，一键把普通合成器拉出 *Call Back* / Mike Dean 式星海立体声宽度；
     - **`ValhallaDelay`**：打通 `Mix`、`DelayMode`、`Feedback`、`LowCut`、`HighCut`（做出节拍同步回声空间）。
4. **伴奏体检阈值按真实商业数据标定（`src/sonaloom/verify/analyzer.py`）**：
   - 参考 3 首实测数据（`low_mid_150_400` 均仅 **5.6%–9.0%**！），将 `low_mid_mud` 告警阈值从偏宽松的 `0.38` 收紧到更贴近现代商业 Trap 的 **`0.22`**，让体检器真正能抓出浑浊伴奏！
5. **用新引擎重写标杆样例做 A/B 真机听感对比**：
   - 按 *OCTANE*（*ATM* / *Call Back* 融合）与 Yeat（*COMË N GO*）的真实制作结构，重写一份全新 `BeatSpec`（含真实滤波 Intro → 强节奏 Riff → 宽合成器+铁板单声道 Sub Drop → 滤波抽空桥段 → 副歌抬升），推到你 Live 11 里做 A/B 验收！
