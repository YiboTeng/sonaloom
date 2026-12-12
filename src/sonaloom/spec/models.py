"""曲风无关的声明式 BeatSpec v1.0 数据模型。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Union


@dataclass(frozen=True)
class EffectSpec:
    """效果器插件 URI、可选语义预设名（preset）及按参数名指定的旋钮覆盖值。"""

    uri: str
    params: dict[str, float] = field(default_factory=dict)
    preset: str | None = None


@dataclass(frozen=True)
class AudioGenSpec:
    """离线音频生成声明：支持 reverse_swell / reverse_chop_chords / halftime_chords / lofi_chords。"""

    kind: str
    bars: int = 2
    chord: str | None = None
    source_pattern: str | None = None
    chop_beats: float = 4.0
    lowpass_hz: float = 2800.0
    reverb_wet: float = 0.42
    pump_beats: float = 0.0


@dataclass(frozen=True)
class TrackSpec:
    """单条轨道的标识、命名（须以 SL_ 开头）、音源/手捏合成器参数、效果链、高低通滤波与混音发送参数。"""

    id: str
    name: str
    instrument_uri: str
    instrument_preset: str | None = None
    instrument_params: dict[str, float] = field(default_factory=dict)
    effects: tuple[EffectSpec, ...] = ()
    volume_db: float = -6.0
    panning: float = 0.0
    highpass_hz: float | None = None
    lowpass_hz: float | None = None
    sends: dict[int, float] = field(default_factory=dict)
    audio_gen: AudioGenSpec | None = None
    mute: bool = False
    is_reference: bool = False


@dataclass(frozen=True)
class DrumRoll:
    """局部鼓组滚奏修饰指令（支持 1/32 碎镲、三连音滚奏等）。"""

    drum: str
    start: float
    count: int
    step: float
    velocity_start: int = 64
    velocity_end: int = 96


@dataclass(frozen=True)
class DrumPattern:
    """鼓组乐段：由 Agent 指定各打击件套拍点与局部滚奏，算子执行 Swing/人性化/抽空。"""

    bars: int
    hits: dict[str, tuple[float, ...]]
    rolls: tuple[DrumRoll, ...] = ()
    swing: float | None = None
    velocity_humanize: float = 0.1
    dropout_last_beats: float = 0.0


@dataclass(frozen=True)
class ChordEvent:
    """单次和弦触发事件，以乐段内绝对拍点定位（支持斜杠转位如 'Fmaj7/E'）。"""

    start: float
    symbol: str
    duration: float
    velocity: int = 76


@dataclass(frozen=True)
class ChordPattern:
    """和声乐段：支持平滑声部连接、斜杠低音、节奏切分脉冲与琶音分解。"""

    bars: int
    events: tuple[ChordEvent, ...]
    base_octave: int = 3
    voicing: str = "close_smooth"
    strum_beats: float = 0.015
    omit_root: bool = False
    smooth_voice_leading: bool = False
    arp_pattern: str | None = None
    arp_step_beats: float = 0.5
    pulse_steps: tuple[float, ...] = ()
    gate: float = 0.85
    dropout_last_beats: float = 0.0


@dataclass(frozen=True)
class MelodicNote:
    """单音旋律或 808 音符骨架，支持音名/MIDI、Legato 滑音及倚音前导（grace_from）。"""

    pitch: Union[str, int]
    start: float
    duration: float
    velocity: int = 96
    glide: bool = False
    grace_from: Union[str, int, None] = None


@dataclass(frozen=True)
class MelodicPattern:
    """旋律/808 通用乐段：支持调式吸附、音区保护、滑音重叠、八度/五度叠层与力度曲线。"""

    bars: int
    notes: tuple[MelodicNote, ...]
    snap_to_scale: bool = True
    glide_overlap_beats: float = 0.06
    octave_min: int | None = None
    octave_max: int | None = None
    layer_intervals: tuple[int, ...] = ()
    velocity_contour: str = "flat"
    dropout_last_beats: float = 0.0


PatternSpec = Union[DrumPattern, ChordPattern, MelodicPattern]


@dataclass(frozen=True)
class ArrangementSection:
    """整曲时间线上的单个段落，将各轨道 id 映射到对应的 pattern 名称。"""

    name: str
    bars: int
    clips: dict[str, str]


@dataclass(frozen=True)
class BeatSpec:
    """整首编曲工程的声明式 JSON 顶层蓝图。"""

    schema_version: str
    title: str
    genre: str
    bpm: float
    key_root: str
    scale: str
    tracks: tuple[TrackSpec, ...]
    patterns: dict[str, PatternSpec]
    arrangement: tuple[ArrangementSection, ...]
    swing: float = 0.0
    mode: str = "vocal_ready_beat"
