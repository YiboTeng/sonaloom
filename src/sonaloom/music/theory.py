"""基础乐理原子函数：音名解析、调式吸附、斜杠转位和平滑声部连接 Voicing。"""

from __future__ import annotations

from typing import Sequence, Union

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
    "dim7": (0, 3, 6, 9),
    "sus2": (0, 2, 7),
    "sus4": (0, 5, 7),
    "7": (0, 4, 7, 10),
    "7b9": (0, 4, 7, 10, 13),
    "6": (0, 4, 7, 9),
    "m6": (0, 3, 7, 9),
    "maj7": (0, 4, 7, 11),
    "m7": (0, 3, 7, 10),
    "m7b5": (0, 3, 6, 10),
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


def parse_slash_chord(symbol: str) -> tuple[int, tuple[int, ...], int | None]:
    """解析和弦标记（支持斜杠转位如 'Fmaj7/E'、'Cm/Bb'），返回 (root_pc, intervals, bass_pc)。"""
    chord_part, _, bass_part = symbol.partition("/")
    if len(chord_part) >= 2 and chord_part[1] in ("#", "b"):
        root_name, quality = chord_part[:2], chord_part[2:]
    else:
        root_name, quality = chord_part[:1], chord_part[1:]
    bass_pc = PITCH_CLASSES[bass_part] if bass_part else None
    return PITCH_CLASSES[root_name], CHORD_INTERVALS[quality or "maj"], bass_pc


def parse_chord_symbol(symbol: str) -> tuple[int, tuple[int, ...]]:
    """解析和弦标记（如 'F#m9'、'C5'、'Dmadd9'），返回 (pitch_class, intervals)。"""
    root_pc, intervals, _ = parse_slash_chord(symbol)
    return root_pc, intervals


def _smooth_to_center(pitches: list[int], target_center: float) -> list[int]:
    """将各声部按八度微调，使整体重心最贴近前一和弦中心（最小半音移动连接）。"""
    shifted: list[int] = []
    for p in pitches:
        candidates = (p - 12, p, p + 12)
        best = min(candidates, key=lambda c: abs(c - target_center))
        shifted.append(best)
    return sorted(set(shifted))


def voice_chord(
    symbol: str,
    *,
    base_octave: int = 3,
    voicing: str = "close_smooth",
    omit_root: bool = False,
    prev_pitches: Sequence[int] | None = None,
    smooth_voice_leading: bool = False,
) -> list[int]:
    """按指定声部排列策略生成和弦 MIDI 音高列表，支持斜杠低音与最小移动平滑声部连接。"""
    pitch_class, intervals, bass_pc = parse_slash_chord(symbol)
    root = (base_octave + 1) * 12 + pitch_class
    pitches = [root + iv for iv in intervals]

    if omit_root and len(pitches) > 2:
        pitches = pitches[1:]

    if voicing == "close_smooth":
        # 紧凑顺滑排列：超过 E5(76) 的扩展音折叠低八度
        voiced = sorted(p - 12 if p > 76 else p for p in pitches)
    elif voicing == "open_wide":
        # 宽阔合成器排列：将三音（中间声部）抬高八度，适合 Don Toliver / Yeat 宽 Pad
        if len(pitches) >= 3:
            pitches[1] += 12
        voiced = sorted(pitches)
    elif voicing == "upper_pad":
        # 高音区铺底：仅保留上方色彩音，避开中低频竞争
        voiced = sorted(pitches[1:4] if len(pitches) >= 4 else pitches)
    elif voicing == "power":
        # 强力暗黑五度/八度骨架：适合 Dark Trap / Rage 合成器强音
        voiced = [root, root + 7, root + 12]
    else:
        voiced = sorted(pitches)

    # 启用平滑声部连接时，使上层声部围绕上一和弦重心就近落位，消除僵硬整体大跳
    if smooth_voice_leading and prev_pitches:
        target_center = sum(prev_pitches) / len(prev_pitches)
        voiced = _smooth_to_center(voiced, target_center)

    # 若为斜杠转位和弦（如 Fmaj7/E），将指定低音锚定在最底端声部
    if bass_pc is not None:
        bass_note = (base_octave + 1) * 12 + bass_pc
        while bass_note >= voiced[0]:
            bass_note -= 12
        voiced = [bass_note, *voiced]

    return voiced
