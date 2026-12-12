"""音频重铸分析器（Entry B）：htdemucs 源分离、BPM/首强拍对齐、调性与逐小节根音提取、黄金循环窗寻优。"""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
from pathlib import Path
import warnings

import librosa
import numpy as np
from scipy.signal import butter, sosfilt
import soundfile as sf

warnings.filterwarnings("ignore")

NOTE_NAMES = ("C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B")
DEFAULT_FLIP_CACHE_DIR = Path("/tmp/sonaloom_flip")

# Krumhansl-Schmuckler 大/小调色度模板
_MAJ_TEMPLATE = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
_MIN_TEMPLATE = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
_MINOR_SCALE_OFFSETS = (0, 2, 3, 5, 7, 8, 10)
_MAJOR_SCALE_OFFSETS = (0, 2, 4, 5, 7, 9, 11)


@dataclass(frozen=True)
class FlipAnalysis:
    """对输入 AI 生成音频执行源分离与乐理测绘后的结构化结果。"""

    source_path: str
    title: str
    bpm: float
    key_root: str
    scale: str
    bars: int
    window_start_sec: float
    downbeat_sec: float
    bar_roots: tuple[str, ...]
    other_stem_path: Path
    bass_stem_path: Path | None
    sample_rate: int
    drums_stem_path: Path | None = None
    vocals_stem_path: Path | None = None
    stem_ratios_db: dict[str, float] = field(default_factory=dict)


def _cache_slug(audio_path: Path) -> str:
    stat = audio_path.stat()
    sig = f"{audio_path.resolve()}:{stat.st_size}:{int(stat.st_mtime)}"
    short_hash = hashlib.sha1(sig.encode("utf-8")).hexdigest()[:8]
    clean = "".join(ch if ch.isalnum() else "_" for ch in audio_path.stem.lower()).strip("_")[:28] or "audio"
    return f"{clean}_{short_hash}"


def separate_stems_demucs(
    audio_path: str | Path,
    *,
    cache_dir: str | Path = DEFAULT_FLIP_CACHE_DIR,
    max_duration_sec: float = 120.0,
) -> tuple[Path, Path, Path, Path, int]:
    """使用 htdemucs（Apple Silicon MPS 加速）分轨并缓存全部 4 轨（other / bass / drums / vocals）至 /tmp。"""
    src = Path(audio_path).expanduser().resolve()
    out_dir = Path(cache_dir) / _cache_slug(src)
    other_path = out_dir / "other.wav"
    bass_path = out_dir / "bass.wav"
    drums_path = out_dir / "drums.wav"
    vocals_path = out_dir / "vocals.wav"

    if other_path.exists() and bass_path.exists() and drums_path.exists() and vocals_path.exists():
        info = sf.info(str(other_path))
        return other_path, bass_path, drums_path, vocals_path, int(info.samplerate)

    import torch
    from demucs.apply import apply_model
    from demucs.pretrained import get_model

    device = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
    model = get_model("htdemucs").to(device).eval()
    sr_target = int(model.samplerate)

    y, _ = librosa.load(str(src), sr=sr_target, mono=False, offset=0.0, duration=max_duration_sec)
    if y.ndim == 1:
        y = np.stack([y, y], axis=0)

    wav_t = torch.tensor(y, dtype=torch.float32, device=device).unsqueeze(0)
    with torch.no_grad():
        sources = apply_model(model, wav_t, shifts=0, split=True, overlap=0.25, progress=False)[0]

    other_np = sources[model.sources.index("other")].cpu().numpy().T
    bass_np = sources[model.sources.index("bass")].cpu().numpy().T
    drums_np = sources[model.sources.index("drums")].cpu().numpy().T
    vocals_np = sources[model.sources.index("vocals")].cpu().numpy().T

    out_dir.mkdir(parents=True, exist_ok=True)
    sf.write(str(other_path), other_np, sr_target, subtype="PCM_24")
    sf.write(str(bass_path), bass_np, sr_target, subtype="PCM_24")
    sf.write(str(drums_path), drums_np, sr_target, subtype="PCM_24")
    sf.write(str(vocals_path), vocals_np, sr_target, subtype="PCM_24")
    return other_path, bass_path, drums_path, vocals_path, sr_target


def _compute_band_flux(
    y_mono: np.ndarray, sr: int, hop_length: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """提取高时间分辨率（~6ms）的底鼓低频瞬态与军鼓/Clap 中高频瞬态包络。"""
    n_fft = 2048 if sr >= 32000 else 1024
    mag = np.abs(librosa.stft(y_mono, n_fft=n_fft, hop_length=hop_length))
    freqs = librosa.fft_frequencies(sr=sr, n_fft=n_fft)
    kick_band = (freqs >= 40.0) & (freqs <= 140.0)
    snare_band = (freqs >= 1100.0) & (freqs <= 4800.0)

    kick_e = mag[kick_band].mean(axis=0) if np.any(kick_band) else np.zeros(mag.shape[1])
    snare_e = mag[snare_band].mean(axis=0) if np.any(snare_band) else np.zeros(mag.shape[1])
    kick_flux = np.maximum(0.0, np.diff(kick_e, prepend=kick_e[0]))
    snare_flux = np.maximum(0.0, np.diff(snare_e, prepend=snare_e[0]))
    frame_times = librosa.frames_to_time(np.arange(mag.shape[1]), sr=sr, hop_length=hop_length)
    return frame_times, kick_flux, snare_flux


def _phase_histogram_score(
    frame_times: np.ndarray,
    weights: np.ndarray,
    cand_bpm: float,
    *,
    n_bins: int = 64,
) -> tuple[float, float]:
    """将全曲瞬态能量折叠到单拍周期直方图，返回峰值锐度分与亚毫秒级单拍相位偏移（秒）。"""
    beat_sec = 60.0 / cand_bpm
    phases = np.mod(frame_times, beat_sec) / beat_sec
    bins = np.minimum(n_bins - 1, (phases * n_bins).astype(np.int64))
    hist = np.bincount(bins, weights=weights, minlength=n_bins).astype(np.float64)
    # 3-bin 环形平滑（约 ±10ms 容差），避免瞬态恰好落在两格边界时分数塌陷
    smoothed = 0.25 * np.roll(hist, 1) + 0.50 * hist + 0.25 * np.roll(hist, -1)
    mean_val = float(smoothed.mean())
    if mean_val <= 1e-12:
        return 0.0, 0.0
    peak_idx = int(np.argmax(smoothed))
    score = float(smoothed[peak_idx]) / mean_val

    # 峰值邻域环形质心，获得亚帧级精准相位
    offsets = np.array([-2, -1, 0, 1, 2], dtype=np.float64)
    idxs = (peak_idx + offsets.astype(np.int64)) % n_bins
    local_w = hist[idxs]
    delta = float(np.sum(offsets * local_w) / (np.sum(local_w) + 1e-12))
    phase_frac = ((peak_idx + delta + 0.5) / n_bins) % 1.0
    return score, float(phase_frac * beat_sec)


def _norm_4(vec: np.ndarray) -> np.ndarray:
    span = float(vec.max() - vec.min())
    if span <= 1e-9:
        return np.zeros_like(vec, dtype=np.float64)
    return (vec - vec.min()) / span


def _lock_downbeat_offset(
    beat_phase: float,
    bpm: float,
    *,
    total_sec: float,
    sr: int,
    frame_times: np.ndarray,
    kick_flux: np.ndarray,
    snare_flux: np.ndarray,
    other_mono: np.ndarray | None,
    has_drums: bool,
) -> int:
    """在单拍网格的 4 个模 4 相位中锁定真正的小节第一拍（融合军鼓反拍、底鼓重音与和弦变化率）。"""
    beat_sec = 60.0 / bpm
    n_beats = int((total_sec - beat_phase) // beat_sec)
    if n_beats < 8:
        return 0

    beat_times = beat_phase + np.arange(n_beats, dtype=np.float64) * beat_sec
    hop_dt = float(frame_times[1] - frame_times[0]) if len(frame_times) > 1 else 0.006
    win_frames = max(2, int(round(0.035 / hop_dt)))

    # 仅在有效发声区统计，避开前奏静音/尾奏淡出干扰
    beat_k = np.zeros(n_beats, dtype=np.float64)
    beat_s = np.zeros(n_beats, dtype=np.float64)
    center_idx = np.clip(np.searchsorted(frame_times, beat_times), 0, len(frame_times) - 1)
    for k, ci in enumerate(center_idx):
        lo = max(0, int(ci) - win_frames)
        hi = min(len(frame_times), int(ci) + win_frames + 1)
        beat_k[k] = float(kick_flux[lo:hi].max())
        beat_s[k] = float(snare_flux[lo:hi].max())

    energy_ref = beat_k + beat_s
    active_thresh = float(np.percentile(energy_ref, 35)) if n_beats >= 16 else 0.0
    active_mask = energy_ref >= active_thresh

    # 谐波/和弦变化率（跨风格通用：无论有无鼓，和弦切换大概率落在小节第 1 拍）
    h_mod = np.zeros(4, dtype=np.float64)
    if other_mono is not None and len(other_mono) > sr * 2:
        hop_c = max(512, int(round(sr * 0.023)))
        chroma = librosa.feature.chroma_stft(y=other_mono, sr=sr, hop_length=hop_c)
        c_times = librosa.frames_to_time(np.arange(chroma.shape[1]), sr=sr, hop_length=hop_c)
        beat_chroma = np.zeros((n_beats, 12), dtype=np.float64)
        for k in range(n_beats):
            i0 = int(np.searchsorted(c_times, beat_times[k]))
            i1 = int(np.searchsorted(c_times, beat_times[k] + beat_sec))
            if i1 > i0:
                vec = chroma[:, i0:i1].mean(axis=1)
                norm = float(np.linalg.norm(vec))
                if norm > 1e-8:
                    beat_chroma[k] = vec / norm
        nov = np.zeros(n_beats, dtype=np.float64)
        nov[1:] = np.linalg.norm(beat_chroma[1:] - beat_chroma[:-1], axis=1)
        for c in range(4):
            idxs = [k for k in range(1, n_beats) if k % 4 == c and (not has_drums or active_mask[k])]
            if idxs:
                h_mod[c] = float(np.mean(nov[idxs]))

    k_mod = np.zeros(4, dtype=np.float64)
    s_mod = np.zeros(4, dtype=np.float64)
    for c in range(4):
        idxs = [k for k in range(n_beats) if k % 4 == c and active_mask[k]]
        if not idxs:
            idxs = [k for k in range(n_beats) if k % 4 == c]
        if idxs:
            k_mod[c] = float(np.mean(beat_k[idxs]))
            s_mod[c] = float(np.mean(beat_s[idxs]))

    k_n = _norm_4(k_mod)
    s_n = _norm_4(s_mod)
    h_n = _norm_4(h_mod)

    scores = np.zeros(4, dtype=np.float64)
    if has_drums:
        # 自动识别 Trap 半速单军鼓（每小节仅第 3 拍有重军鼓/Clap）vs 常规 2/4 拍双军鼓（Boom-Bap/House）
        s_peak = int(np.argmax(s_mod))
        s_opp = (s_peak + 2) % 4
        s_adj_max = max(float(s_mod[(s_peak + 1) % 4]), float(s_mod[(s_peak + 3) % 4]))
        is_halftime_trap = (
            bpm >= 106.0
            and float(s_mod[s_peak]) > 1.30 * float(s_mod[s_opp])
            and float(s_mod[s_peak]) > 1.25 * s_adj_max
        )
        for b in range(4):
            if is_halftime_trap:
                snare_score = 0.90 * s_n[(b + 2) % 4] - 0.35 * s_n[b]
            else:
                snare_score = 0.45 * (s_n[(b + 1) % 4] + s_n[(b + 3) % 4]) - 0.40 * s_n[b]
            scores[b] = snare_score + 0.35 * k_n[b] + 0.45 * h_n[b]
    else:
        for b in range(4):
            scores[b] = 0.70 * h_n[b] + 0.30 * k_n[b]

    return int(np.argmax(scores))


def detect_bpm_and_downbeat(
    y_mono: np.ndarray,
    sr: int,
    *,
    drums_mono: np.ndarray | None = None,
    other_mono: np.ndarray | None = None,
    bpm_override: float | None = None,
) -> tuple[float, float]:
    """高精度测算曲速（0.01 BPM 级相位直方图精校）与真正的小节第一拍偏移时间（秒）。"""
    has_drums = drums_mono is not None and float(np.sqrt(np.mean(drums_mono * drums_mono))) > 0.008
    rhythm_sig = drums_mono if has_drums else y_mono
    hop = max(128, int(round(sr * 0.0058)))

    frame_times, kick_flux, snare_flux = _compute_band_flux(rhythm_sig, sr, hop)
    if has_drums:
        # 归一化底鼓 + 军鼓瞬态，避开 16 分音符 Hi-Hat 干扰
        k_scale = float(np.percentile(kick_flux, 98)) + 1e-8
        s_scale = float(np.percentile(snare_flux, 98)) + 1e-8
        pulse_env = 0.55 * np.clip(kick_flux / k_scale, 0.0, 2.5) + 0.45 * np.clip(snare_flux / s_scale, 0.0, 2.5)
    else:
        onset_env = librosa.onset.onset_strength(y=rhythm_sig, sr=sr, hop_length=hop)
        n = min(len(frame_times), len(onset_env))
        frame_times = frame_times[:n]
        kick_flux = kick_flux[:n]
        snare_flux = snare_flux[:n]
        pulse_env = onset_env[:n].astype(np.float64)

    # 1. 粗测 BPM（折叠至嘻哈/电子适配区间 85–168 BPM）
    tempo, _ = librosa.beat.beat_track(onset_envelope=pulse_env, sr=sr, hop_length=hop)
    est_bpm = float(np.atleast_1d(tempo)[0]) if np.size(tempo) else 128.0
    if est_bpm < 1.0:
        est_bpm = 128.0
    while est_bpm < 85.0:
        est_bpm *= 2.0
    while est_bpm > 168.0:
        est_bpm /= 2.0

    # 仅使用有效能量帧参与相位折叠，过滤静音段
    active = pulse_env > float(np.percentile(pulse_env, 50))
    t_act = frame_times[active] if np.sum(active) >= 32 else frame_times
    w_act = pulse_env[active] if np.sum(active) >= 32 else pulse_env
    if has_drums:
        k_norm_all = np.clip(kick_flux / k_scale, 0.0, 2.5)
        s_norm_all = np.clip(snare_flux / s_scale, 0.0, 2.5)
        k_act = k_norm_all[active] if np.sum(active) >= 32 else k_norm_all
        s_act = s_norm_all[active] if np.sum(active) >= 32 else s_norm_all
    else:
        k_act = w_act
        s_act = w_act

    def _joint_bpm_score(cand_bpm: float) -> tuple[float, float]:
        sc_beat, ph_beat = _phase_histogram_score(t_act, w_act, cand_bpm, n_bins=64)
        if not has_drums:
            sc_bar, _ = _phase_histogram_score(t_act, w_act, cand_bpm / 4.0, n_bins=128)
            return 0.65 * sc_beat + 0.35 * sc_bar, ph_beat
        # 有鼓时联合小节级军鼓周期（Trap 单 Clap 或 2/4 双军鼓）+ 底鼓小节周期 + 单拍脉冲，彻底免疫 4:3 / 3:2 切分底鼓干扰
        sc_bar_s1, _ = _phase_histogram_score(t_act, s_act, cand_bpm / 4.0, n_bins=128)
        sc_half_s2, _ = _phase_histogram_score(t_act, s_act, cand_bpm / 2.0, n_bins=64)
        sc_bar_k, _ = _phase_histogram_score(t_act, k_act, cand_bpm / 4.0, n_bins=128)
        return 0.35 * sc_beat + 0.45 * max(sc_bar_s1, 0.85 * sc_half_s2) + 0.20 * sc_bar_k, ph_beat

    # 2. 两阶段高精度相位直方图精校 BPM 与单拍相位（同时扫描 1/1、3/4、4/3、2/3、3/2 比例簇防切分误判）
    if bpm_override is not None:
        bpm = round(float(bpm_override), 2)
        _, beat_phase = _phase_histogram_score(t_act, w_act, bpm, n_bins=64)
    else:
        centers: list[float] = []
        for ratio in (1.0, 0.75, 4.0 / 3.0, 2.0 / 3.0, 1.5):
            c = est_bpm * ratio
            while c < 85.0:
                c *= 2.0
            while c > 168.0:
                c /= 2.0
            if all(abs(c - existing) > 2.5 for existing in centers):
                centers.append(c)

        best_score, best_bpm, beat_phase = -1.0, est_bpm, 0.0
        for center in centers:
            lo_bpm = max(85.0, center - 4.0)
            hi_bpm = min(168.0, center + 4.0)
            for cand in np.arange(lo_bpm, hi_bpm + 0.01, 0.12):
                sc, ph = _joint_bpm_score(float(cand))
                if sc > best_score:
                    best_score, best_bpm, beat_phase = sc, float(cand), ph

        fine_lo = max(85.0, best_bpm - 0.30)
        fine_hi = min(168.0, best_bpm + 0.30)
        for cand in np.arange(fine_lo, fine_hi + 0.001, 0.01):
            sc, ph = _joint_bpm_score(float(cand))
            if sc > best_score:
                best_score, best_bpm, beat_phase = sc, float(cand), ph
        bpm = round(best_bpm, 2)

    # 3. 锁定模 4 小节第一拍（Downbeat）
    bar_offset = _lock_downbeat_offset(
        beat_phase,
        bpm,
        total_sec=len(rhythm_sig) / sr,
        sr=sr,
        frame_times=frame_times,
        kick_flux=kick_flux,
        snare_flux=snare_flux,
        other_mono=other_mono if other_mono is not None else y_mono,
        has_drums=has_drums,
    )
    beat_sec = 60.0 / bpm
    bar_sec = 4.0 * beat_sec
    downbeat_sec = (beat_phase + bar_offset * beat_sec) % bar_sec
    return bpm, round(float(downbeat_sec), 4)


def detect_key_and_bar_roots(
    other_mono: np.ndarray,
    bass_mono: np.ndarray | None,
    sr: int,
    *,
    bpm: float,
    start_sec: float,
    bars: int,
) -> tuple[str, str, tuple[str, ...]]:
    """结合 other 与 bass 干声估计调性（Key + minor/major）并逐小节提取平滑根音进行。"""
    bar_sec = 4.0 * (60.0 / bpm)
    s0 = int(max(0.0, start_sec) * sr)
    s1 = int(min(len(other_mono), (start_sec + bars * bar_sec) * sr))
    seg_other = other_mono[s0:s1]
    if len(seg_other) < sr // 4:
        return "F#", "minor", tuple(["F#"] * bars)

    chroma_full = librosa.feature.chroma_cqt(y=seg_other, sr=sr).mean(axis=1)
    best_corr = -99.0
    best_root_idx = 6
    best_scale = "minor"
    for i in range(12):
        c_min = float(np.corrcoef(chroma_full, np.roll(_MIN_TEMPLATE, i))[0, 1])
        c_maj = float(np.corrcoef(chroma_full, np.roll(_MAJ_TEMPLATE, i))[0, 1])
        # 小幅偏向小调打破同关系大/小调平手，符合暗黑/合成器 Trap 语境
        if c_min + 0.02 > best_corr:
            best_corr, best_root_idx, best_scale = c_min + 0.02, i, "minor"
        if c_maj > best_corr:
            best_corr, best_root_idx, best_scale = c_maj, i, "major"

    key_root = NOTE_NAMES[best_root_idx]
    offsets = _MINOR_SCALE_OFFSETS if best_scale == "minor" else _MAJOR_SCALE_OFFSETS
    allowed_pcs = {(best_root_idx + off) % 12 for off in offsets}

    # 逐小节提取根音：优先采信 bass 干声低频色度（权重 0.65）+ other 低中频色度（权重 0.35）
    roots: list[str] = []
    for b_idx in range(bars):
        bs0 = int((start_sec + b_idx * bar_sec) * sr)
        bs1 = int((start_sec + (b_idx + 1) * bar_sec) * sr)
        c_o = (
            librosa.feature.chroma_cqt(y=other_mono[bs0:bs1], sr=sr).mean(axis=1)
            if bs1 - bs0 > 2048
            else chroma_full
        )
        if bass_mono is not None and bs1 <= len(bass_mono) and bs1 - bs0 > 2048:
            b_seg = bass_mono[bs0:bs1]
            if float(np.max(np.abs(b_seg))) > 0.015:
                c_b = librosa.feature.chroma_cqt(
                    y=b_seg, sr=sr, fmin=librosa.note_to_hz("C1"), n_octaves=3
                ).mean(axis=1)
                score_vec = 0.65 * (c_b / (c_b.sum() + 1e-8)) + 0.35 * (c_o / (c_o.sum() + 1e-8))
            else:
                score_vec = c_o
        else:
            score_vec = c_o

        # 吸附到当前调式自然音级，防止 808 踩到离调杂音
        best_pc = max(allowed_pcs, key=lambda pc: float(score_vec[pc]))
        roots.append(NOTE_NAMES[best_pc])

    return key_root, best_scale, tuple(roots)


def _snap_window_start_local(
    win_start: float,
    *,
    bpm: float,
    bars: int,
    sr: int,
    drums_mono: np.ndarray | None,
    other_mono: np.ndarray,
) -> float:
    """在选中黄金窗内做 ±12% 单拍的局部强拍二次吸附，消除全曲微弱速度波动或编码器偏移。"""
    beat_sec = 60.0 / bpm
    bar_sec = 4.0 * beat_sec
    max_shift = 0.12 * beat_sec
    ref = drums_mono if (drums_mono is not None and float(np.sqrt(np.mean(drums_mono * drums_mono))) > 0.008) else other_mono
    total_sec = len(ref) / sr

    pad = max_shift + 0.10
    s0 = int(max(0.0, win_start - pad) * sr)
    s1 = int(min(total_sec, win_start + bars * bar_sec + pad) * sr)
    seg = ref[s0:s1]
    if len(seg) < sr:
        return round(max(0.0, win_start), 4)

    seg_offset = s0 / sr
    hop = max(128, int(round(sr * 0.0058)))
    if drums_mono is not None and ref is drums_mono:
        ft, kf, sf_env = _compute_band_flux(seg, sr, hop)
        env = 0.65 * (kf / (float(np.percentile(kf, 98)) + 1e-8)) + 0.35 * (
            sf_env / (float(np.percentile(sf_env, 98)) + 1e-8)
        )
    else:
        env = librosa.onset.onset_strength(y=seg, sr=sr, hop_length=hop).astype(np.float64)
        ft = librosa.frames_to_time(np.arange(len(env)), sr=sr, hop_length=hop)
    ft = ft + seg_offset

    # 扫描微小时间平移 delta，使窗内所有小节的 Beat 0（及有鼓时的 Beat 2）同时踩在真实瞬态峰值上
    best_delta = 0.0
    best_val = -1.0
    hop_dt = hop / sr
    half_win = max(1, int(round(0.015 / hop_dt)))
    has_drums = drums_mono is not None and ref is drums_mono
    grid_offsets = [b * bar_sec for b in range(bars)]
    if has_drums:
        grid_offsets.extend([b * bar_sec + 2.0 * beat_sec for b in range(bars)])

    for delta in np.linspace(-max_shift, max_shift, 49):
        probe_t = win_start + float(delta) + np.array(grid_offsets, dtype=np.float64)
        idxs = np.clip(np.searchsorted(ft, probe_t), 0, len(env) - 1)
        val = 0.0
        for ci in idxs:
            lo = max(0, int(ci) - half_win)
            hi = min(len(env), int(ci) + half_win + 1)
            val += float(env[lo:hi].max())
        # 轻微偏好靠近原网格的极值，避免多峰跳变
        val *= 1.0 - 0.08 * (abs(float(delta)) / (max_shift + 1e-9))
        if val > best_val:
            best_val = val
            best_delta = float(delta)

    return round(max(0.0, win_start + best_delta), 4)


def find_golden_loop_windows(
    other_mono: np.ndarray,
    sr: int,
    *,
    bpm: float,
    downbeat_sec: float,
    bars: int = 8,
    count: int = 1,
    drums_mono: np.ndarray | None = None,
) -> list[float]:
    """按精准小节第一拍网格扫描纯净 other 干声，选出能量饱满、旋律清晰且局部强拍吸附的黄金循环起点。"""
    bar_sec = 4.0 * (60.0 / bpm)
    win_sec = bars * bar_sec
    total_sec = len(other_mono) / sr
    if total_sec <= win_sec + 0.5:
        return [round(max(0.0, downbeat_sec), 4)]

    # 以 1 小节步长严格沿小节第一拍网格扫描，选能量饱满、旋律活跃且优先落在乐句起点的窗口
    candidates: list[tuple[float, float]] = []
    max_start = total_sec - win_sec
    bar_idx = 0
    while True:
        t = downbeat_sec + bar_idx * bar_sec
        if t > max_start:
            break
        s0 = int(t * sr)
        s1 = int((t + win_sec) * sr)
        seg = other_mono[s0:s1]
        rms = float(np.sqrt(np.mean(seg * seg)))
        onset_env = float(np.mean(librosa.onset.onset_strength(y=seg, sr=sr)))
        # 若窗口起点正好伴随明显的和弦切换（前一小节与本小节首拍色度差异大），给予乐句起点加分
        phrase_bonus = 1.0
        if s0 >= int(bar_sec * sr):
            prev_seg = other_mono[int((t - bar_sec) * sr) : s0]
            curr_seg = other_mono[s0 : int((t + bar_sec) * sr)]
            if len(prev_seg) > 2048 and len(curr_seg) > 2048:
                c_prev = librosa.feature.chroma_stft(y=prev_seg, sr=sr).mean(axis=1)
                c_curr = librosa.feature.chroma_stft(y=curr_seg, sr=sr).mean(axis=1)
                c_prev /= float(np.linalg.norm(c_prev)) + 1e-8
                c_curr /= float(np.linalg.norm(c_curr)) + 1e-8
                phrase_bonus = 1.0 + 0.12 * float(np.linalg.norm(c_curr - c_prev))
        score = rms * (0.6 + 0.4 * min(onset_env, 3.0)) * phrase_bonus
        candidates.append((score, round(t, 4)))
        bar_idx += 1

    candidates.sort(key=lambda x: x[0], reverse=True)
    picked: list[float] = []
    min_gap = max(bar_sec * 4.0, win_sec * 0.65)
    for _, ts in candidates:
        if all(abs(ts - p) >= min_gap for p in picked):
            snapped = _snap_window_start_local(
                ts, bpm=bpm, bars=bars, sr=sr, drums_mono=drums_mono, other_mono=other_mono
            )
            picked.append(snapped)
            if len(picked) >= count:
                break

    return sorted(picked) if picked else [round(downbeat_sec, 4)]


def _perceptual_p90_db(y: np.ndarray, sr: int) -> float:
    """计算近似 K 加权的 90 分位短时感知响度（dB），避免超低频电功率虚高掩盖中高频听感比例。"""
    if len(y) < 1024:
        return -90.0
    n_fft = 2048 if sr >= 32000 else 1024
    hop = max(256, n_fft // 4)
    mag2 = np.abs(librosa.stft(y, n_fft=n_fft, hop_length=hop)) ** 2
    freqs = librosa.fft_frequencies(sr=sr, n_fft=n_fft)
    # 轻度 K 加权：100 Hz 以下平滑滚降（贴合人耳等响度曲线），突出真实听感响度比例
    weight = 1.0 / np.sqrt(1.0 + (100.0 / np.maximum(freqs, 20.0)) ** 2)
    frame_e = (mag2 * (weight[:, None] ** 2)).mean(axis=0)
    return float(10.0 * np.log10(float(np.percentile(frame_e, 90)) + 1e-12))


def measure_stem_mix_ratios(
    other_mono: np.ndarray,
    bass_mono: np.ndarray | None,
    drums_mono: np.ndarray | None,
    sr: int,
    *,
    start_sec: float,
    bars: int,
    bpm: float,
    max_spread_db: float = 10.0,
) -> dict[str, float]:
    """测算输入源音频在黄金窗内各角色（drums / bass808 / chords / top）的相对听感响度比例（dB，最响角色=0.0）。"""
    win_sec = bars * 4.0 * (60.0 / bpm)
    s0 = int(max(0.0, start_sec) * sr)
    s1 = int(min(len(other_mono), (start_sec + win_sec) * sr))
    o_seg = other_mono[s0:s1]
    if len(o_seg) < max(2048, sr // 2):
        return {"drums": 0.0, "bass808": -1.5, "top": -4.0, "chords": -7.0}

    nyq = sr * 0.5
    sos_ch = butter(4, [110.0 / nyq, min(330.0, nyq * 0.85) / nyq], btype="band", output="sos")
    sos_tp = butter(4, [330.0 / nyq, min(4000.0, nyq * 0.90) / nyq], btype="band", output="sos")
    o_ch = sosfilt(sos_ch, o_seg)
    o_tp = sosfilt(sos_tp, o_seg)

    measured: dict[str, float] = {
        "chords": _perceptual_p90_db(o_ch, sr),
        "top": _perceptual_p90_db(o_tp, sr),
    }
    if drums_mono is not None and s1 <= len(drums_mono):
        d_seg = drums_mono[s0:s1]
        if float(np.sqrt(np.mean(d_seg * d_seg))) > 0.004:
            measured["drums"] = _perceptual_p90_db(d_seg, sr)
    if bass_mono is not None and s1 <= len(bass_mono):
        b_seg = bass_mono[s0:s1]
        if float(np.sqrt(np.mean(b_seg * b_seg))) > 0.004:
            measured["bass808"] = _perceptual_p90_db(b_seg, sr)

    # 若源音频本身无鼓或无独立低音轨，按已测旋律主峰补齐缺失角色的合理商业相对位
    peak_measured = max(measured.values())
    if "drums" not in measured:
        measured["drums"] = peak_measured + 1.5
    if "bass808" not in measured:
        measured["bass808"] = peak_measured + 0.0

    top_val = max(measured.values())
    raw_rel = {role: val - top_val for role, val in measured.items()}
    min_rel = min(raw_rel.values())
    # 若原曲因含响亮人声导致伴奏与鼓组跨度过大（>max_spread_db），按比例等比压缩至安全纯伴奏动态区间，严格保持相对排序与比例
    scale = (max_spread_db / abs(min_rel)) if min_rel < -max_spread_db else 1.0
    return {role: round(val * scale, 2) for role, val in raw_rel.items()}


def analyze_audio_for_flip(
    audio_path: str | Path,
    *,
    bars: int = 8,
    bpm_override: float | None = None,
    start_sec: float | None = None,
    skip_demucs: bool = False,
    cache_dir: str | Path = DEFAULT_FLIP_CACHE_DIR,
) -> FlipAnalysis:
    """端到端分析单首 AI 生成音频：源分离 -> 鼓/谐波高精度测 BPM 与小节强拍 -> 寻黄金循环窗 -> 提调性与逐小节根音。"""
    src = Path(audio_path).expanduser().resolve()
    if not src.exists():
        raise FileNotFoundError(f"Input audio not found: {src}")

    if skip_demucs:
        other_wav = src
        bass_wav = None
        drums_wav = None
        vocals_wav = None
        y_mix_mono, sr = librosa.load(str(src), sr=None, mono=True)
        other_mono = y_mix_mono
        bass_mono = None
        drums_mono = None
    else:
        other_wav, bass_wav, drums_wav, vocals_wav, sr = separate_stems_demucs(src, cache_dir=cache_dir)
        y_mix_mono, _ = librosa.load(str(src), sr=sr, mono=True, duration=120.0)
        other_mono, _ = librosa.load(str(other_wav), sr=sr, mono=True)
        bass_mono, _ = librosa.load(str(bass_wav), sr=sr, mono=True)
        drums_mono, _ = librosa.load(str(drums_wav), sr=sr, mono=True)

    bpm, downbeat_sec = detect_bpm_and_downbeat(
        y_mix_mono,
        sr,
        drums_mono=drums_mono,
        other_mono=other_mono,
        bpm_override=bpm_override,
    )
    if start_sec is not None:
        win_start = round(max(0.0, float(start_sec)), 4)
    else:
        win_start = find_golden_loop_windows(
            other_mono,
            sr,
            bpm=bpm,
            downbeat_sec=downbeat_sec,
            bars=bars,
            count=1,
            drums_mono=drums_mono,
        )[0]

    key_root, scale, bar_roots = detect_key_and_bar_roots(
        other_mono, bass_mono, sr, bpm=bpm, start_sec=win_start, bars=bars
    )
    stem_ratios_db = measure_stem_mix_ratios(
        other_mono,
        bass_mono,
        drums_mono,
        sr,
        start_sec=win_start,
        bars=bars,
        bpm=bpm,
    )
    return FlipAnalysis(
        source_path=str(src),
        title=src.stem,
        bpm=bpm,
        key_root=key_root,
        scale=scale,
        bars=bars,
        window_start_sec=win_start,
        downbeat_sec=downbeat_sec,
        bar_roots=bar_roots,
        other_stem_path=other_wav,
        bass_stem_path=bass_wav,
        sample_rate=int(sr),
        drums_stem_path=drums_wav,
        vocals_stem_path=vocals_wav,
        stem_ratios_db=stem_ratios_db,
    )
