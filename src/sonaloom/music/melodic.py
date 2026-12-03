"""旋律与 808 通用原子算子：调式吸附、音区保护、滑音重叠、倚音前导、和声叠层与力度曲线。"""

from __future__ import annotations

from sonaloom.bridge.models import MidiNote
from sonaloom.music.chords import apply_dropout
from sonaloom.music.theory import clamp_octave_range, parse_pitch, snap_pitch_to_scale
from sonaloom.spec.models import MelodicPattern

GRACE_OFFSET_BEATS = 0.125


def _contour_scale(contour: str, progress: float) -> float:
    """按乐句进度（0.0..1.0）计算力度呼吸缩放系数。"""
    if contour == "crescendo":
        return 0.78 + 0.28 * progress
    if contour == "decrescendo":
        return 1.06 - 0.28 * progress
    if contour == "phrase_arch":
        # 乐句拱形呼吸：前 65% 渐强推向句峰，后 35% 自然回落
        peak = 0.65
        if progress <= peak:
            return 0.84 + 0.22 * (progress / peak)
        return 1.06 - 0.22 * ((progress - peak) / (1.0 - peak))
    return 1.0


def compile_melodic_pattern(
    pattern: MelodicPattern,
    *,
    key_root: str,
    scale: str,
) -> list[MidiNote]:
    """将 MelodicPattern 编译为调式合法、带滑音/倚音/叠层与呼吸力度的 MIDI 列表。"""
    sorted_notes = sorted(pattern.notes, key=lambda n: n.start)
    total_beats = pattern.bars * 4.0
    compiled: list[MidiNote] = []

    for idx, note in enumerate(sorted_notes):
        midi_pitch = parse_pitch(note.pitch)
        if pattern.snap_to_scale:
            midi_pitch = snap_pitch_to_scale(midi_pitch, key_root, scale)
        midi_pitch = clamp_octave_range(midi_pitch, pattern.octave_min, pattern.octave_max)

        progress = min(1.0, max(0.0, note.start / max(total_beats, 1e-6)))
        vel = max(1, min(127, int(round(note.velocity * _contour_scale(pattern.velocity_contour, progress)))))

        # 可选倚音前导（grace_from）：在主音前 1/32 拍插入轻促装饰过渡音，增强 Trap Riff/808 甩味
        if note.grace_from is not None and note.start >= GRACE_OFFSET_BEATS:
            grace_pitch = parse_pitch(note.grace_from)
            if pattern.snap_to_scale:
                grace_pitch = snap_pitch_to_scale(grace_pitch, key_root, scale)
            grace_pitch = clamp_octave_range(grace_pitch, pattern.octave_min, pattern.octave_max)
            compiled.append(
                MidiNote(
                    pitch=grace_pitch,
                    start_time=round(note.start - GRACE_OFFSET_BEATS, 4),
                    duration=round(GRACE_OFFSET_BEATS + 0.02, 4),
                    velocity=max(1, int(vel * 0.78)),
                )
            )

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
                velocity=vel,
            )
        )

        # 可选八度/五度和声叠层（如 Synth Lead 叠 +12 八度或 +7 五度增强宽厚冲击力）
        for layer_idx, interval in enumerate(pattern.layer_intervals):
            layer_pitch = midi_pitch + interval
            if 0 <= layer_pitch <= 127:
                compiled.append(
                    MidiNote(
                        pitch=layer_pitch,
                        start_time=round(note.start, 4),
                        duration=duration,
                        velocity=max(1, vel - 10 * (layer_idx + 1)),
                    )
                )

    return apply_dropout(compiled, total_beats, pattern.dropout_last_beats)
