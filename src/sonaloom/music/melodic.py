"""旋律与 808 通用原子算子：音名解析、调式吸附、音区约束与 Legato 滑音重叠。"""

from __future__ import annotations

from sonaloom.bridge.models import MidiNote
from sonaloom.music.chords import apply_dropout
from sonaloom.music.theory import clamp_octave_range, parse_pitch, snap_pitch_to_scale
from sonaloom.spec.models import MelodicPattern


def compile_melodic_pattern(
    pattern: MelodicPattern,
    *,
    key_root: str,
    scale: str,
) -> list[MidiNote]:
    """将 MelodicPattern 编译为调式合法、音区安全、带精确 Legato 滑音重叠的 MIDI 列表。"""
    sorted_notes = sorted(pattern.notes, key=lambda n: n.start)
    compiled: list[MidiNote] = []

    for idx, note in enumerate(sorted_notes):
        midi_pitch = parse_pitch(note.pitch)
        if pattern.snap_to_scale:
            midi_pitch = snap_pitch_to_scale(midi_pitch, key_root, scale)
        midi_pitch = clamp_octave_range(midi_pitch, pattern.octave_min, pattern.octave_max)

        duration = note.duration
        # 标记 glide=True 时自动延长当前音符覆盖下一音符起拍，触发合成器/Simpler 的 Portamento Glide
        if note.glide and idx + 1 < len(sorted_notes):
            next_start = sorted_notes[idx + 1].start
            duration = round(max(duration, (next_start - note.start) + pattern.glide_overlap_beats), 4)

        compiled.append(
            MidiNote(
                pitch=midi_pitch,
                start_time=round(note.start, 4),
                duration=duration,
                velocity=note.velocity,
            )
        )

    return apply_dropout(compiled, pattern.bars * 4.0, pattern.dropout_last_beats)
