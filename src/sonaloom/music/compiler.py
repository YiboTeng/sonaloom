"""通用 BeatSpec 整曲编译器：将曲风无关蓝图编译为去重 Session Clip 与 Arrangement 计划。"""

from __future__ import annotations

from dataclasses import dataclass, replace

from sonaloom.bridge.models import MidiNote
from sonaloom.music.chords import compile_chord_pattern
from sonaloom.music.drums import compile_drum_pattern
from sonaloom.music.melodic import compile_melodic_pattern
from sonaloom.spec.models import (
    BeatSpec,
    ChordPattern,
    DrumPattern,
    MelodicPattern,
    PatternSpec,
    TrackSpec,
)


@dataclass(frozen=True)
class CompiledClip:
    """待写入 Session 槽位的 MIDI Clip（后续再铺排至 Arrangement）。"""

    slot_index: int
    name: str
    length_beats: float
    notes: tuple[MidiNote, ...]


@dataclass(frozen=True)
class ArrangementPlacement:
    """Arrangement 时间线上的段落放置坐标，引用对应的 Session 槽位。"""

    slot_index: int
    start_beat: float


@dataclass(frozen=True)
class CompiledTrack:
    """单条轨道编译完成后的全量数据。"""

    spec: TrackSpec
    clips: tuple[CompiledClip, ...]
    placements: tuple[ArrangementPlacement, ...]


@dataclass(frozen=True)
class LocatorMarker:
    """Arrangement 段落标记点。"""

    name: str
    beat: float


@dataclass(frozen=True)
class CompiledBeat:
    """整首工程编译产物，可直接交由 DawBackend 渲染执行。"""

    title: str
    genre: str
    bpm: float
    total_beats: float
    tracks: tuple[CompiledTrack, ...]
    locators: tuple[LocatorMarker, ...]


def _compile_pattern(pattern: PatternSpec, spec: BeatSpec, *, is_audio_trigger: bool = False) -> list[MidiNote]:
    if isinstance(pattern, DrumPattern):
        return compile_drum_pattern(pattern, default_swing=spec.swing)
    if isinstance(pattern, ChordPattern):
        return compile_chord_pattern(pattern)
    if isinstance(pattern, MelodicPattern):
        # audio_gen 轨道使用 Simpler 触发 C3(60) 原始音高，必须关闭调式吸附防止自动移调走音
        target = replace(pattern, snap_to_scale=False) if is_audio_trigger else pattern
        return compile_melodic_pattern(target, key_root=spec.key_root, scale=spec.scale)
    raise ValueError(f"Unsupported pattern type: {type(pattern)}")


def compile_beat(spec: BeatSpec) -> CompiledBeat:
    """按 arrangement 段落矩阵展开各轨道乐段，并对相同 pattern_id 的 Session Clip 去重复用。"""
    locators: list[LocatorMarker] = []
    section_starts: list[tuple[float, int, dict[str, str]]] = []

    cursor_beat = 0.0
    for section in spec.arrangement:
        locators.append(LocatorMarker(name=section.name, beat=cursor_beat))
        section_starts.append((cursor_beat, section.bars, section.clips))
        cursor_beat += section.bars * 4.0

    compiled_tracks: list[CompiledTrack] = []
    for track in spec.tracks:
        clips: list[CompiledClip] = []
        placements: list[ArrangementPlacement] = []
        slot_by_pattern: dict[str, int] = {}

        for start_beat, section_bars, clip_map in section_starts:
            pattern_id = clip_map.get(track.id)
            if not pattern_id:
                continue

            pattern = spec.patterns[pattern_id]
            if pattern_id not in slot_by_pattern:
                slot_index = len(clips)
                notes = _compile_pattern(pattern, spec, is_audio_trigger=track.audio_gen is not None)
                clips.append(
                    CompiledClip(
                        slot_index=slot_index,
                        name=pattern_id,
                        length_beats=pattern.bars * 4.0,
                        notes=tuple(notes),
                    )
                )
                slot_by_pattern[pattern_id] = slot_index

            # 若段落长度是 pattern 长度的整数倍（如 8 小节段落复用 4 小节 loop），自动平铺铺满
            step_beats = pattern.bars * 4.0
            section_beats = section_bars * 4.0
            offset = 0.0
            while offset < section_beats - 1e-6:
                placements.append(
                    ArrangementPlacement(
                        slot_index=slot_by_pattern[pattern_id],
                        start_beat=start_beat + offset,
                    )
                )
                offset += step_beats

        compiled_tracks.append(
            CompiledTrack(
                spec=track,
                clips=tuple(clips),
                placements=tuple(placements),
            )
        )

    return CompiledBeat(
        title=spec.title,
        genre=spec.genre,
        bpm=spec.bpm,
        total_beats=cursor_beat,
        tracks=tuple(compiled_tracks),
        locators=tuple(locators),
    )
