"""和弦乐段原子算子：Voicing 展开、微扫弦错拍与段尾抽空。"""

from __future__ import annotations

from sonaloom.bridge.models import MidiNote
from sonaloom.music.theory import voice_chord
from sonaloom.spec.models import ChordPattern


def apply_dropout(notes: list[MidiNote], total_beats: float, dropout_last_beats: float) -> list[MidiNote]:
    """裁剪乐段末尾指定拍数内的音符，用于制造段落切入前的静默张力（Drop-out）。"""
    if dropout_last_beats <= 0.0:
        return notes
    cutoff = total_beats - dropout_last_beats
    return [n for n in notes if n.start_time < cutoff]


def compile_chord_pattern(pattern: ChordPattern) -> list[MidiNote]:
    """将声明式 ChordPattern 编译为带 Voicing 与微扫弦的 MIDI 音符列表。"""
    notes: list[MidiNote] = []
    for event in pattern.events:
        pitches = voice_chord(
            event.symbol,
            base_octave=pattern.base_octave,
            voicing=pattern.voicing,
            omit_root=pattern.omit_root,
        )
        for idx, pitch in enumerate(pitches):
            notes.append(
                MidiNote(
                    pitch=pitch,
                    start_time=round(event.start + idx * pattern.strum_beats, 4),
                    duration=event.duration,
                    velocity=min(127, event.velocity + idx * 2),
                )
            )

    return apply_dropout(notes, pattern.bars * 4.0, pattern.dropout_last_beats)
