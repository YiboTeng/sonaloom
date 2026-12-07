"""音频重铸分析器（Entry B）：htdemucs 源分离、BPM/首强拍对齐、调性与逐小节根音提取、黄金循环窗寻优。"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
import warnings

import librosa
import numpy as np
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
) -> tuple[Path, Path, int]:
    """使用 htdemucs（Apple Silicon MPS 加速）剥离人声与鼓组，缓存纯净 other 与 bass 干声至 /tmp。"""
    src = Path(audio_path).expanduser().resolve()
    out_dir = Path(cache_dir) / _cache_slug(src)
    other_path = out_dir / "other.wav"
    bass_path = out_dir / "bass.wav"

    if other_path.exists() and bass_path.exists():
        info = sf.info(str(other_path))
        return other_path, bass_path, int(info.samplerate)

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

    out_dir.mkdir(parents=True, exist_ok=True)
    sf.write(str(other_path), other_np, sr_target, subtype="PCM_24")
    sf.write(str(bass_path), bass_np, sr_target, subtype="PCM_24")
    return other_path, bass_path, sr_target


def detect_bpm_and_downbeat(
    y_mono: np.ndarray,
    sr: int,
    *,
    bpm_override: float | None = None,
) -> tuple[float, float]:
    """估算嘻哈/电子适配区间（85–168 BPM）的精确曲速与首个强拍偏移时间（秒）。"""
    tempo, beats = librosa.beat.beat_track(y=y_mono, sr=sr)
    est_bpm = float(np.atleast_1d(tempo)[0]) if np.size(tempo) else 128.0
    if est_bpm < 1.0:
        est_bpm = 128.0
    while est_bpm < 85.0:
        est_bpm *= 2.0
    while est_bpm > 168.0:
        est_bpm /= 2.0
    bpm = round(float(bpm_override), 2) if bpm_override is not None else round(est_bpm, 2)

    beat_times = librosa.frames_to_time(beats, sr=sr) if len(beats) else np.array([0.0])
    downbeat_sec = float(beat_times[0]) if len(beat_times) else 0.0
    return bpm, round(downbeat_sec, 4)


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


def find_golden_loop_windows(
    other_mono: np.ndarray,
    sr: int,
    *,
    bpm: float,
    downbeat_sec: float,
    bars: int = 8,
    count: int = 1,
) -> list[float]:
    """按小节网格扫描纯净 other 干声，自动找出能量最饱满、旋律最清晰的 count 个不重叠黄金循环起点。"""
    bar_sec = 4.0 * (60.0 / bpm)
    win_sec = bars * bar_sec
    total_sec = len(other_mono) / sr
    if total_sec <= win_sec + 0.5:
        return [round(max(0.0, downbeat_sec), 4)]

    # 以 2 小节步长滑动评分（能量 RMS × 旋律活跃度，避开全静音前奏/淡出尾奏）
    candidates: list[tuple[float, float]] = []
    step_bars = 2
    max_start = total_sec - win_sec
    t = downbeat_sec
    while t <= max_start:
        s0 = int(t * sr)
        s1 = int((t + win_sec) * sr)
        seg = other_mono[s0:s1]
        rms = float(np.sqrt(np.mean(seg * seg)))
        onset_env = float(np.mean(librosa.onset.onset_strength(y=seg, sr=sr)))
        score = rms * (0.6 + 0.4 * min(onset_env, 3.0))
        candidates.append((score, round(t, 4)))
        t += step_bars * bar_sec

    candidates.sort(key=lambda x: x[0], reverse=True)
    picked: list[float] = []
    min_gap = max(bar_sec * 4.0, win_sec * 0.65)
    for _, ts in candidates:
        if all(abs(ts - p) >= min_gap for p in picked):
            picked.append(ts)
            if len(picked) >= count:
                break

    return sorted(picked) if picked else [round(downbeat_sec, 4)]


def analyze_audio_for_flip(
    audio_path: str | Path,
    *,
    bars: int = 8,
    bpm_override: float | None = None,
    start_sec: float | None = None,
    skip_demucs: bool = False,
    cache_dir: str | Path = DEFAULT_FLIP_CACHE_DIR,
) -> FlipAnalysis:
    """端到端分析单首 AI 生成音频：源分离 -> 测 BPM/首拍 -> 寻黄金循环窗 -> 提调性与逐小节根音。"""
    src = Path(audio_path).expanduser().resolve()
    if not src.exists():
        raise FileNotFoundError(f"Input audio not found: {src}")

    if skip_demucs:
        other_wav = src
        bass_wav = None
        y_mix_mono, sr = librosa.load(str(src), sr=None, mono=True)
        other_mono = y_mix_mono
        bass_mono = None
    else:
        other_wav, bass_wav, sr = separate_stems_demucs(src, cache_dir=cache_dir)
        y_mix_mono, _ = librosa.load(str(src), sr=sr, mono=True, duration=120.0)
        other_mono, _ = librosa.load(str(other_wav), sr=sr, mono=True)
        bass_mono, _ = librosa.load(str(bass_wav), sr=sr, mono=True)

    bpm, downbeat_sec = detect_bpm_and_downbeat(y_mix_mono, sr, bpm_override=bpm_override)
    if start_sec is not None:
        win_start = round(max(0.0, float(start_sec)), 4)
    else:
        win_start = find_golden_loop_windows(
            other_mono, sr, bpm=bpm, downbeat_sec=downbeat_sec, bars=bars, count=1
        )[0]

    key_root, scale, bar_roots = detect_key_and_bar_roots(
        other_mono, bass_mono, sr, bpm=bpm, start_sec=win_start, bars=bars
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
    )
