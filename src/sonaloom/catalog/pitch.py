"""基于 YIN 算法的 808 / One-shot 采样基频与音分自动标定模块。"""

from __future__ import annotations

import math
from pathlib import Path

from sonaloom.catalog.models import PitchCalibration

NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


def midi_to_note_name(midi_note: int) -> str:
    """将 MIDI 编号转换为标准音名（如 30 -> 'F#1'，60 -> 'C4'）。"""
    octave = (midi_note // 12) - 1
    return f"{NOTE_NAMES[midi_note % 12]}{octave}"


def detect_sample_pitch(
    audio_path: str | Path,
    *,
    fmin: float = 28.0,
    fmax: float = 220.0,
) -> PitchCalibration:
    """检测 808 或单音采样的稳定基频、音分偏移以及校准至 C 音的 Simpler 补偿值。"""
    import librosa
    import numpy as np
    import soundfile as sf

    samples, sr = sf.read(str(audio_path), always_2d=False)
    mono = samples.mean(axis=1) if samples.ndim > 1 else samples
    mono = mono.astype(np.float32)

    # 跳过前 20ms 瞬态冲击与末尾静音尾音，聚焦稳定延音主体做基频估计
    start_idx = min(int(sr * 0.02), len(mono) // 4)
    end_idx = min(len(mono), start_idx + int(sr * 1.2))
    segment = mono[start_idx:end_idx]

    # 使用 8192 帧长保证 48kHz 超低频 808 具备足够周期分辨率（< 6 音分误差）
    frame_length = min(8192, max(4096, len(segment)))
    f0 = librosa.yin(
        segment,
        fmin=fmin,
        fmax=fmax,
        sr=sr,
        frame_length=frame_length,
        center=len(segment) < frame_length,
    )
    valid = f0[(f0 > fmin * 1.02) & (f0 < fmax * 0.98)]
    median_hz = float(np.median(valid)) if len(valid) > 0 else float(np.median(f0))

    midi_float = 69.0 + 12.0 * math.log2(median_hz / 440.0)
    root_midi = int(round(midi_float))
    cents_offset = round((midi_float - root_midi) * 100.0, 2)

    # 计算校准到最近 C 音所需的半音移调与微调音分（供 Simpler Transpose / Detune 使用）
    pitch_class = root_midi % 12
    transpose_to_c = -pitch_class if pitch_class <= 6 else 12 - pitch_class
    detune_cents = round(-cents_offset, 2)

    return PitchCalibration(
        root_note=midi_to_note_name(root_midi),
        root_midi=root_midi,
        cents_offset=cents_offset,
        transpose_to_c=transpose_to_c,
        detune_cents=detune_cents,
    )
