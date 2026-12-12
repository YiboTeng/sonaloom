"""BeatSpec JSON 解析与文件加载器。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sonaloom.spec.models import (
    ArrangementSection,
    AudioGenSpec,
    BeatSpec,
    ChordEvent,
    ChordPattern,
    DrumPattern,
    DrumRoll,
    EffectSpec,
    MelodicNote,
    MelodicPattern,
    PatternSpec,
    TrackSpec,
)


def _parse_pattern(raw: dict[str, Any]) -> PatternSpec:
    """按 kind 字段将原始字典反序列化为对应的乐段模型。"""
    kind = raw["kind"]
    bars = int(raw["bars"])
    mods = raw.get("modifiers", {})

    if kind == "drums":
        hits = {drum: tuple(float(t) for t in beats) for drum, beats in raw.get("hits", {}).items()}
        rolls = tuple(
            DrumRoll(
                drum=r["drum"],
                start=float(r["start"]),
                count=int(r["count"]),
                step=float(r["step"]),
                velocity_start=int(r.get("velocity_start", 64)),
                velocity_end=int(r.get("velocity_end", 96)),
            )
            for r in raw.get("rolls", [])
        )
        return DrumPattern(
            bars=bars,
            hits=hits,
            rolls=rolls,
            swing=float(mods["swing"]) if "swing" in mods else None,
            velocity_humanize=float(mods.get("velocity_humanize", 0.1)),
            dropout_last_beats=float(mods.get("dropout_last_beats", 0.0)),
        )

    if kind == "chords":
        events = tuple(
            ChordEvent(
                start=float(ev["start"]),
                symbol=ev["symbol"],
                duration=float(ev["duration"]),
                velocity=int(ev.get("velocity", 76)),
            )
            for ev in raw["events"]
        )
        return ChordPattern(
            bars=bars,
            events=events,
            base_octave=int(mods.get("base_octave", 3)),
            voicing=mods.get("voicing", "close_smooth"),
            strum_beats=float(mods.get("strum_beats", 0.015)),
            omit_root=bool(mods.get("omit_root", False)),
            smooth_voice_leading=bool(mods.get("smooth_voice_leading", False)),
            arp_pattern=mods.get("arp_pattern"),
            arp_step_beats=float(mods.get("arp_step_beats", 0.5)),
            pulse_steps=tuple(float(x) for x in mods.get("pulse_steps", ())),
            gate=float(mods.get("gate", 0.85)),
            dropout_last_beats=float(mods.get("dropout_last_beats", 0.0)),
        )

    if kind == "melodic":
        notes = tuple(
            MelodicNote(
                pitch=n["pitch"],
                start=float(n["start"]),
                duration=float(n["duration"]),
                velocity=int(n.get("velocity", 96)),
                glide=bool(n.get("glide", False)),
                grace_from=n.get("grace_from"),
            )
            for n in raw["notes"]
        )
        oct_range = mods.get("octave_range")
        return MelodicPattern(
            bars=bars,
            notes=notes,
            snap_to_scale=bool(mods.get("snap_to_scale", True)),
            glide_overlap_beats=float(mods.get("glide_overlap_beats", 0.06)),
            octave_min=int(oct_range[0]) if oct_range else None,
            octave_max=int(oct_range[1]) if oct_range else None,
            layer_intervals=tuple(int(iv) for iv in mods.get("layer_intervals", ())),
            velocity_contour=str(mods.get("velocity_contour", "flat")),
            dropout_last_beats=float(mods.get("dropout_last_beats", 0.0)),
        )

    raise ValueError(f"Unsupported pattern kind: {kind}")


def _parse_audio_gen(raw: dict[str, Any] | None) -> AudioGenSpec | None:
    if not raw:
        return None
    return AudioGenSpec(
        kind=raw["kind"],
        bars=int(raw.get("bars", 2)),
        chord=raw.get("chord"),
        source_pattern=raw.get("source_pattern"),
        chop_beats=float(raw.get("chop_beats", 4.0)),
        lowpass_hz=float(raw.get("lowpass_hz", 2800.0)),
        reverb_wet=float(raw.get("reverb_wet", 0.42)),
        pump_beats=float(raw.get("pump_beats", 0.0)),
    )


def parse_beat_spec(data: dict[str, Any]) -> BeatSpec:
    """将 JSON 字典解析为强类型 BeatSpec 对象。"""
    tracks = tuple(
        TrackSpec(
            id=t["id"],
            name=t["name"],
            instrument_uri=t["instrument_uri"],
            instrument_preset=t.get("instrument_preset"),
            instrument_params={k: float(v) for k, v in t.get("instrument_params", {}).items()},
            effects=tuple(
                EffectSpec(
                    uri=fx["uri"],
                    params=dict(fx.get("params", {})),
                    preset=fx.get("preset"),
                )
                for fx in t.get("effects", [])
            ),
            volume_db=float(t.get("volume_db", -6.0)),
            panning=float(t.get("panning", 0.0)),
            highpass_hz=float(t["highpass_hz"]) if t.get("highpass_hz") is not None else None,
            lowpass_hz=float(t["lowpass_hz"]) if t.get("lowpass_hz") is not None else None,
            sends={int(k): float(v) for k, v in t.get("sends", {}).items()},
            audio_gen=_parse_audio_gen(t.get("audio_gen")),
            mute=bool(t.get("mute", False)),
            is_reference=bool(t.get("is_reference", False)),
        )
        for t in data["tracks"]
    )
    patterns = {name: _parse_pattern(pat) for name, pat in data["patterns"].items()}
    arrangement = tuple(
        ArrangementSection(
            name=sec["name"],
            bars=int(sec["bars"]),
            clips=dict(sec["clips"]),
        )
        for sec in data["arrangement"]
    )
    return BeatSpec(
        schema_version=data.get("schema_version", "1.0"),
        title=data["title"],
        genre=data["genre"],
        bpm=float(data["bpm"]),
        key_root=data["key_root"],
        scale=data["scale"],
        tracks=tracks,
        patterns=patterns,
        arrangement=arrangement,
        swing=float(data.get("swing", 0.0)),
        mode=data.get("mode", "vocal_ready_beat"),
    )


def load_beat_spec(path: str | Path) -> BeatSpec:
    """从磁盘 JSON 文件加载 BeatSpec。"""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return parse_beat_spec(raw)
