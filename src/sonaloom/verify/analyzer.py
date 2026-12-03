"""极简纯伴奏 WAV 体检器：峰值余量、5 频段能量（浑浊/贴唱留白）、低频相位与动态范围。"""

from __future__ import annotations

import math
from pathlib import Path

from sonaloom.verify.models import AuditIssue, AuditReport

# 纯伴奏 5 核心频段划分（Hz）
BANDS_HZ: tuple[tuple[str, float, float], ...] = (
    ("sub_20_60", 20.0, 60.0),
    ("bass_60_150", 60.0, 150.0),
    ("low_mid_150_400", 150.0, 400.0),
    ("vocal_pocket_400_3k", 400.0, 3000.0),
    ("air_8k_16k", 8000.0, 16000.0),
)


def _db(linear: float) -> float:
    return round(20.0 * math.log10(max(linear, 1e-9)), 2)


def analyze_beat_wav(
    wav_path: str | Path,
    *,
    mode: str = "vocal_ready_beat",
) -> AuditReport:
    """对导出的立体声伴奏 WAV 执行 5 项硬指标体检并生成结构化修正建议。"""
    import numpy as np
    from scipy.signal import butter, sosfilt
    import soundfile as sf

    path = Path(wav_path)
    audio, sr = sf.read(str(path), always_2d=True)
    audio = audio.astype(np.float64)
    mono = audio.mean(axis=1)

    peak_lin = float(np.max(np.abs(audio)))
    rms_lin = float(np.sqrt(np.mean(mono**2)))
    peak_dbfs = _db(peak_lin)
    rms_dbfs = _db(rms_lin)
    crest_db = round(peak_dbfs - rms_dbfs, 2)

    # 1. 计算 5 频段能量占比（相对于全频段能量）
    spectrum = np.abs(np.fft.rfft(mono)) ** 2
    freqs = np.fft.rfftfreq(len(mono), d=1.0 / sr)
    total_energy = float(np.sum(spectrum)) + 1e-12
    band_ratios: dict[str, float] = {}
    for name, low_hz, high_hz in BANDS_HZ:
        mask = (freqs >= low_hz) & (freqs < high_hz)
        band_ratios[name] = round(float(np.sum(spectrum[mask]) / total_energy), 4)

    # 2. 计算 < 120 Hz 低频左右声道相关性（单声道兼容性，越接近 +1.0 越稳）
    low_corr = 1.0
    if audio.shape[1] >= 2:
        sos = butter(4, 120.0 / (sr * 0.5), btype="low", output="sos")
        left_low = sosfilt(sos, audio[:, 0])
        right_low = sosfilt(sos, audio[:, 1])
        denom = float(np.linalg.norm(left_low) * np.linalg.norm(right_low))
        if denom > 1e-9:
            low_corr = round(float(np.dot(left_low, right_low) / denom), 3)

    # 3. 诊断核心伴奏混音问题
    issues: list[AuditIssue] = []
    if rms_dbfs < -45.0:
        issues.append(
            AuditIssue(
                code="near_silent_export",
                severity="error",
                message=f"导出音频整体电平过低（RMS {rms_dbfs} dBFS），疑似轨道静音或插件未正常出声。",
                suggestion="先运行 verify --live-meters 定位哑巴轨并检查插件激活与轨道静音状态。",
            )
        )
    if peak_dbfs > -0.3:
        issues.append(
            AuditIssue(
                code="peak_clipping_risk",
                severity="error",
                message=f"峰值接近或超过 0 dBFS（Peak {peak_dbfs} dBFS），存在削波爆音风险。",
                suggestion="使用 sonaloom tweak 对 Kick / 808 或主旋律轨道统一回退 2–3 dB 留出余量。",
            )
        )
    if low_corr < 0.5:
        issues.append(
            AuditIssue(
                code="low_end_phase_risk",
                severity="warn",
                message=f"120 Hz 以下低频立体声相关性偏低（{low_corr}），单声道播放可能出现 808/Reese 抵消。",
                suggestion="检查 Reese/Pad 是否过宽且缺少低切；给非低频轨加上 highpass_hz >= 140。",
            )
        )
    # 商业合成器 Trap 实测 150–400 Hz 仅占 5.6%–9.0%，超过 22% 即提示存在明显浑浊堆积
    if band_ratios["low_mid_150_400"] > 0.22:
        issues.append(
            AuditIssue(
                code="low_mid_mud",
                severity="warn",
                message=f"150–400 Hz 低中频能量占比过高（{band_ratios['low_mid_150_400']:.0%}），伴奏听感易浑浊。",
                suggestion="给 Keys/Pad/Lead 轨设置 highpass_hz: 160–220，或降低厚 Pad 轨道音量 2–3 dB。",
            )
        )
    if mode == "vocal_ready_beat" and band_ratios["vocal_pocket_400_3k"] > 0.45:
        issues.append(
            AuditIssue(
                code="crowded_vocal_pocket",
                severity="warn",
                message=f"贴唱模式下 400 Hz–3 kHz 中频偏满（{band_ratios['vocal_pocket_400_3k']:.0%}），易与未来人声打架。",
                suggestion="在 Verse 撤出高频 Lead，或用 sonaloom tweak 将主旋律/Keys 轨拉低 2 dB 并略增 Return 混响后推。",
            )
        )
    if crest_db < 5.5 and rms_dbfs > -30.0:
        issues.append(
            AuditIssue(
                code="over_compressed_dynamics",
                severity="warn",
                message=f"动态余量偏小（Crest {crest_db} dB），鼓组瞬态可能发扁。",
                suggestion="调低 Drum Buss / OTT Depth 参数或检查总线上是否过度压限。",
            )
        )

    passed = not any(i.severity == "error" for i in issues)
    return AuditReport(
        source="wav_analysis",
        target=str(path),
        passed=passed,
        metrics={
            "mode": mode,
            "sample_rate": sr,
            "duration_sec": round(len(mono) / sr, 2),
            "peak_dbfs": peak_dbfs,
            "rms_dbfs": rms_dbfs,
            "crest_db": crest_db,
            "low_end_mono_correlation": low_corr,
            "band_ratios": band_ratios,
        },
        issues=tuple(issues),
    )
