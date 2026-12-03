"""和弦乐段原子算子：平滑声部连接、斜杠低音、切分脉冲、琶音分解与段尾抽空。"""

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


def _arp_sequence(pitches: list[int], mode: str) -> list[int]:
    """按琶音方向生成音高循环序列。"""
    if mode == "down":
        return list(reversed(pitches))
    if mode == "up_down" and len(pitches) > 2:
        return pitches + list(reversed(pitches[1:-1]))
    return pitches


def compile_chord_pattern(pattern: ChordPattern) -> list[MidiNote]:
    """将声明式 ChordPattern 编译为柱式、切分脉冲或分解琶音 MIDI 音符列表。"""
    notes: list[MidiNote] = []
    prev_pitches: list[int] | None = None

    for event in pattern.events:
        pitches = voice_chord(
            event.symbol,
            base_octave=pattern.base_octave,
            voicing=pattern.voicing,
            omit_root=pattern.omit_root,
            prev_pitches=prev_pitches,
            smooth_voice_leading=pattern.smooth_voice_leading,
        )
        prev_pitches = pitches

        if pattern.pulse_steps:
            # 切分脉冲和弦模式（如 Call Back / F1lthy 弹性合成器切分）：按相对拍点反复击发
            valid_steps = [s for s in pattern.pulse_steps if 0.0 <= s < event.duration]
            for s_idx, offset in enumerate(valid_steps):
                next_offset = valid_steps[s_idx + 1] if s_idx + 1 < len(valid_steps) else event.duration
                step_dur = round(max(0.06, (next_offset - offset) * pattern.gate), 4)
                accent = 6 if s_idx == 0 else -4
                for idx, pitch in enumerate(pitches):
                    notes.append(
                        MidiNote(
                            pitch=pitch,
                            start_time=round(event.start + offset + idx * pattern.strum_beats, 4),
                            duration=step_dur,
                            velocity=max(1, min(127, event.velocity + accent + idx * 2)),
                        )
                    )
        elif pattern.arp_pattern:
            # 分解琶音模式（up / down / up_down）：按固定步长分解流动，适合太空合成器与暗黑悬疑织体
            seq = _arp_sequence(pitches, pattern.arp_pattern)
            step = pattern.arp_step_beats
            cursor = 0.0
            step_idx = 0
            while cursor < event.duration - 1e-6:
                pitch = seq[step_idx % len(seq)]
                dur = round(min(step * pattern.gate, event.duration - cursor), 4)
                accent = 6 if step_idx % len(seq) == 0 else 0
                notes.append(
                    MidiNote(
                        pitch=pitch,
                        start_time=round(event.start + cursor, 4),
                        duration=max(0.05, dur),
                        velocity=min(127, event.velocity + accent),
                    )
                )
                cursor += step
                step_idx += 1
        else:
            # 标准持续和弦（带平滑连接与微扫弦）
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
