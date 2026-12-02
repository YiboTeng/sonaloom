"""基础乐理原子函数：音名解析、调式吸附与和弦 Voicing 排列。"""

from __future__ import annotations

from typing import Union

PITCH_CLASSES: dict[str, int] = {
    "C": 0,
    "C#": 1,
    "Db": 1,
    "D": 2,
    "D#": 3,
    "Eb": 3,
    "E": 4,
    "F": 5,
    "F#": 6,
    "Gb": 6,
    "G": 7,
    "G#": 8,
    "Ab": 8,
    "A": 9,
    "A#": 10,
    "Bb": 10,
    "B": 11,
}

SCALE_INTERVALS: dict[str, tuple[int, ...]] = {
    "minor": (0, 2, 3, 5, 7, 8, 10),
    "harmonic_minor": (0, 2, 3, 5, 7, 8, 11),
    "phrygian": (0, 1, 3, 5, 7, 8, 10),
    "dorian": (0, 2, 3, 5, 7, 9, 10),
    "major": (0, 2, 4, 5, 7, 9, 11),
    "minor_pentatonic": (0, 3, 5, 7, 10),
}

CHORD_INTERVALS: dict[str, tuple[int, ...]] = {
    "maj": (0, 4, 7),
    "m": (0, 3, 7),
    "5": (0, 7, 12),
    "dim": (0, 3, 6),
    "sus2": (0, 2, 7),
    "sus4": (0, 5, 7),
    "maj7": (0, 4, 7, 11),
    "m7": (0, 3, 7, 10),
    "add9": (0, 4, 7, 14),
    "madd9": (0, 3, 7, 14),
    "maj9": (0, 4, 7, 11, 14),
    "m9": (0, 3, 7, 10, 14),
}


def parse_pitch(pitch: Union[str, int]) -> int:
    """将音名字符串（如 'F#1'、'Bb3'）或整数直接转换为 MIDI 音高（C3=48, C4=60）。"""
    if isinstance(pitch, int):
        return pitch
    if len(pitch) >= 3 and pitch[1] in ("#", "b"):
        note_name, octave_str = pitch[:2], pitch[2:]
    else:
        note_name, octave_str = pitch[:1], pitch[1:]
    return (int(octave_str) + 1) * 12 + PITCH_CLASSES[note_name]


def snap_pitch_to_scale(midi_pitch: int, key_root: str, scale: str) -> int:
    """将任意 MIDI 音高吸附到最近的调内合法音。"""
    root_pc = PITCH_CLASSES[key_root]
    allowed_pcs = {(root_pc + iv) % 12 for iv in SCALE_INTERVALS[scale]}
    if midi_pitch % 12 in allowed_pcs:
        return midi_pitch
    # 优先向半音距离更近的调内音吸附，等距时向低半音收敛
    for delta in (1, 2):
        if (midi_pitch - delta) % 12 in allowed_pcs:
            return midi_pitch - delta
        if (midi_pitch + delta) % 12 in allowed_pcs:
            return midi_pitch + delta
    return midi_pitch


def clamp_octave_range(midi_pitch: int, octave_min: int | None, octave_max: int | None) -> int:
    """按八度平移音高，将其约束在目标八度区间内（防止 808 过低发糊或过高变薄）。"""
    if octave_min is not None:
        low_bound = (octave_min + 1) * 12
        while midi_pitch < low_bound:
            midi_pitch += 12
    if octave_max is not None:
        high_bound = (octave_max + 2) * 12 - 1
        while midi_pitch > high_bound:
            midi_pitch -= 12
    return midi_pitch


def parse_chord_symbol(symbol: str) -> tuple[int, tuple[int, ...]]:
    """解析和弦标记（如 'F#m9'、'C5'、'Dmadd9'），返回 (pitch_class, intervals)。"""
    if len(symbol) >= 2 and symbol[1] in ("#", "b"):
        root_name, quality = symbol[:2], symbol[2:]
    else:
        root_name, quality = symbol[:1], symbol[1:]
    return PITCH_CLASSES[root_name], CHORD_INTERVALS[quality or "maj"]


def voice_chord(
    symbol: str,
    *,
    base_octave: int = 3,
    voicing: str = "close_smooth",
    omit_root: bool = False,
) -> list[int]:
    """按指定声部排列策略生成和弦 MIDI 音高列表。"""
    pitch_class, intervals = parse_chord_symbol(symbol)
    root = (base_octave + 1) * 12 + pitch_class
    pitches = [root + iv for iv in intervals]

    if omit_root and len(pitches) > 2:
        pitches = pitches[1:]

    if voicing == "close_smooth":
        # 紧凑顺滑排列：超过 E5(76) 的扩展音折叠低八度
        return sorted(p - 12 if p > 76 else p for p in pitches)
    if voicing == "open_wide":
        # 宽阔合成器排列：将三音（中间声部）抬高八度，适合 Don Toliver / Yeat 宽 Pad
        if len(pitches) >= 3:
            pitches[1] += 12
        return sorted(pitches)
    if voicing == "upper_pad":
        # 高音区铺底：仅保留上方色彩音，避开中低频竞争
        return sorted(pitches[1:4] if len(pitches) >= 4 else pitches)
    if voicing == "power":
        # 强力暗黑五度/八度骨架：适合 Dark Trap / Rage 合成器强音
        return [root, root + 7, root + 12]
    return sorted(pitches)
