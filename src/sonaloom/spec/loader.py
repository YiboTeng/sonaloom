"""BeatSpec JSON 解析与文件加载器。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sonaloom.spec.models import (
    ArrangementSection,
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
            dropout_last_beats=float(mods.get("dropout_last_beats", 0.0)),
        )

    raise ValueError(f"Unsupported pattern kind: {kind}")


def parse_beat_spec(data: dict[str, Any]) -> BeatSpec:
    """将 JSON 字典解析为强类型 BeatSpec 对象。"""
    tracks = tuple(
        TrackSpec(
            id=t["id"],
            name=t["name"],
            instrument_uri=t["instrument_uri"],
            effects=tuple(
                EffectSpec(uri=fx["uri"], params=dict(fx.get("params", {})))
                for fx in t.get("effects", [])
            ),
            volume_db=float(t.get("volume_db", -6.0)),
            panning=float(t.get("panning", 0.0)),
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
