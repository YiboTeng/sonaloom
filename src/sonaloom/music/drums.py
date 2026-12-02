"""鼓组原子算子：步进展开、滚奏生成、Swing 微偏移、力度人性化与段尾抽空。"""

from __future__ import annotations

from sonaloom.bridge.models import MidiNote
from sonaloom.music.chords import apply_dropout
from sonaloom.spec.models import DrumPattern

# Ableton 808 Core Kit / 标准 GM 打击垫音高与默认基准力度
DRUM_PADS: dict[str, tuple[int, int, float]] = {
    "kick": (36, 114, 0.35),
    "rim": (37, 82, 0.20),
    "snare": (38, 102, 0.25),
    "clap": (39, 108, 0.25),
    "closed_hat": (42, 86, 0.18),
    "low_tom": (41, 92, 0.30),
    "mid_tom": (45, 92, 0.30),
    "open_hat": (46, 82, 0.45),
    "crash": (49, 90, 1.00),
    "perc": (50, 80, 0.20),
}


def apply_swing_time(beat: float, swing: float) -> float:
    """对落在奇数八分/十六分弱拍上的鼓点施加确定性 Swing 微延迟。"""
    if swing <= 0.0:
        return beat
    eighth_index = round(beat / 0.5)
    if abs(beat - eighth_index * 0.5) < 1e-3 and eighth_index % 2 == 1:
        return round(beat + swing * 0.12, 4)
    return round(beat, 4)


def humanize_velocity(base_vel: int, beat: float, amount: float, drum: str) -> int:
    """按强弱拍位置施加确定性力度起伏（保持 Kick/Clap 稳定，让 Hi-Hat 更有律动呼吸）。"""
    if amount <= 0.0 or drum in ("kick", "clap"):
        return base_vel
    # 整拍重、半拍轻，模拟真实鼓手轻重交替
    is_offbeat = abs((beat * 2) - round(beat * 2)) < 1e-3 and int(round(beat * 2)) % 2 == 1
    delta = -int(base_vel * amount * 1.4) if is_offbeat else int(base_vel * amount * 0.3)
    return max(24, min(127, base_vel + delta))


def compile_drum_pattern(pattern: DrumPattern, default_swing: float = 0.0) -> list[MidiNote]:
    """将声明式 DrumPattern 编译为带滚奏、Swing 与抽空的精确鼓组 MIDI 列表。"""
    swing = pattern.swing if pattern.swing is not None else default_swing
    notes: list[MidiNote] = []

    # 1. 展开各件套主拍点
    for drum, beats in pattern.hits.items():
        pitch, base_vel, dur = DRUM_PADS[drum]
        for beat in beats:
            notes.append(
                MidiNote(
                    pitch=pitch,
                    start_time=apply_swing_time(beat, swing),
                    duration=dur,
                    velocity=humanize_velocity(base_vel, beat, pattern.velocity_humanize, drum),
                )
            )

    # 2. 展开局部滚奏修饰（如 1/32 碎镲、三连音收尾）
    for roll in pattern.rolls:
        pitch, _, _ = DRUM_PADS[roll.drum]
        for idx in range(roll.count):
            ratio = idx / max(1, roll.count - 1)
            vel = int(roll.velocity_start + (roll.velocity_end - roll.velocity_start) * ratio)
            notes.append(
                MidiNote(
                    pitch=pitch,
                    start_time=round(roll.start + idx * roll.step, 4),
                    duration=round(min(0.18, roll.step * 0.9), 4),
                    velocity=max(20, min(127, vel)),
                )
            )

    return apply_dropout(notes, pattern.bars * 4.0, pattern.dropout_last_beats)
