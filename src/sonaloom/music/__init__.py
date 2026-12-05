"""曲风无关的细粒度音乐原子算子与整曲编译器。"""

from sonaloom.music.chords import apply_dropout, compile_chord_pattern
from sonaloom.music.compiler import (
    ArrangementPlacement,
    CompiledBeat,
    CompiledClip,
    CompiledTrack,
    LocatorMarker,
    compile_beat,
)
from sonaloom.music.drums import DRUM_PADS, compile_drum_pattern
from sonaloom.music.linter import CompositionLintIssue, lint_composition
from sonaloom.music.melodic import compile_melodic_pattern
from sonaloom.music.theory import (
    clamp_octave_range,
    parse_pitch,
    snap_pitch_to_scale,
    voice_chord,
)

__all__ = [
    "ArrangementPlacement",
    "CompiledBeat",
    "CompiledClip",
    "CompiledTrack",
    "CompositionLintIssue",
    "DRUM_PADS",
    "LocatorMarker",
    "apply_dropout",
    "clamp_octave_range",
    "compile_beat",
    "compile_chord_pattern",
    "compile_drum_pattern",
    "compile_melodic_pattern",
    "lint_composition",
    "parse_pitch",
    "snap_pitch_to_scale",
    "voice_chord",
]
