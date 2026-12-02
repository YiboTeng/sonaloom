"""将编译后的 CompiledBeat 通过 DawBackend 实时渲染到 DAW 工程。"""

from __future__ import annotations

from typing import Any

from sonaloom.bridge.backend import DawBackend
from sonaloom.music.compiler import CompiledBeat

MANAGED_TRACK_PREFIX = "SL_"


def _apply_effect_params(
    daw: DawBackend,
    track_index: int,
    device_index: int,
    overrides: dict[str, float],
) -> dict[str, float]:
    """按参数名称匹配设备已暴露的旋钮并写入归一化值。"""
    if not overrides:
        return {}
    chain = daw.get_device_chain(track_index)
    device = chain[device_index]
    param_by_name = {param.name: param.index for param in device.parameters}
    applied: dict[str, float] = {}
    for name, value in overrides.items():
        if name in param_by_name:
            daw.set_device_parameter(track_index, device_index, param_by_name[name], value)
            applied[name] = value
    return applied


def render_beat_to_daw(
    compiled: CompiledBeat,
    daw: DawBackend,
    *,
    replace_managed: bool = True,
    auto_play: bool = False,
    include_locators: bool = False,
) -> dict[str, Any]:
    """在 DAW 中清理旧 SL_ 轨道（可选）并建轨、加载音源与效果链、写入 MIDI 与 Arrangement。"""
    deleted_tracks = (
        daw.delete_tracks_by_prefix(MANAGED_TRACK_PREFIX) if replace_managed else []
    )
    daw.set_tempo(compiled.bpm)

    rendered_tracks: list[dict[str, Any]] = []
    for compiled_track in compiled.tracks:
        spec = compiled_track.spec
        # 确保由 SonaLoom 创建的托管轨道统一带 SL_ 前缀，便于后续安全清理更新
        track_name = (
            spec.name
            if spec.name.startswith(MANAGED_TRACK_PREFIX)
            else f"{MANAGED_TRACK_PREFIX}{spec.name}"
        )
        track_index = daw.create_midi_track(name=track_name)
        daw.load_browser_item(track_index, spec.instrument_uri)

        fx_summary: list[dict[str, Any]] = []
        for fx_offset, fx in enumerate(spec.effects, start=1):
            daw.load_browser_item(track_index, fx.uri)
            applied = _apply_effect_params(daw, track_index, fx_offset, fx.params)
            fx_summary.append({"uri": fx.uri, "params": applied})

        total_notes = 0
        for clip in compiled_track.clips:
            daw.create_clip(track_index, clip.slot_index, clip.length_beats, name=clip.name)
            total_notes += daw.add_notes(track_index, clip.slot_index, clip.notes)

        for placement in compiled_track.placements:
            daw.duplicate_clip_to_arrangement(
                track_index,
                placement.slot_index,
                placement.start_beat,
            )

        daw.set_track_mixer(track_index, volume_db=spec.volume_db, panning=spec.panning)
        rendered_tracks.append(
            {
                "id": spec.id,
                "name": track_name,
                "track_index": track_index,
                "clips": len(compiled_track.clips),
                "notes": total_notes,
                "effects": fx_summary,
            }
        )

    # Ableton Live 11 的 CuePoint.name 为只读属性，仅在 Live 12+ 启用 Locator 命名写入
    if include_locators:
        for locator in compiled.locators:
            daw.create_locator(locator.name, locator.beat)

    daw.switch_to_arrangement_view()
    if auto_play:
        daw.start_playback()

    return {
        "title": compiled.title,
        "genre": compiled.genre,
        "bpm": compiled.bpm,
        "total_bars": int(compiled.total_beats // 4),
        "deleted_managed_tracks": deleted_tracks,
        "tracks": rendered_tracks,
        "locators": [{"name": loc.name, "beat": loc.beat} for loc in compiled.locators],
    }
