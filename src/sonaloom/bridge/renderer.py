"""将编译后的 CompiledBeat 实时渲染到 DAW，支持语义效果器预设、双高低通滤波与原地热更新。"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any, Sequence

from sonaloom.bridge.backend import DawBackend
from sonaloom.bridge.synth_presets import resolve_instrument_params
from sonaloom.spec.models import EffectSpec

if TYPE_CHECKING:
    from sonaloom.music.compiler import CompiledBeat

MANAGED_TRACK_PREFIX = "SL_"
URI_AUTO_FILTER = "query:AudioFx#EQ%20&%20Filters:Auto%20Filter"

# 基于本机 Ableton Live 11.3.43 实测参数名与范围封装的商业曲风效果器预设
FX_PRESETS: dict[str, dict[str, float]] = {
    # 808 温暖软削波：补足 100–250 Hz 小音箱可听泛音并控制输出余量
    "808_warm_clip": {
        "Drive": 7.5,
        "Soft Clip": 1.0,
        "Output": -3.5,
        "Dry/Wet": 0.65,
    },
    # Yeat / BNYX 赛博工业过载 808：更强谐波引擎轰鸣感
    "808_yeat_grit": {
        "Drive": 13.0,
        "Type": 2.0,
        "Soft Clip": 1.0,
        "Output": -6.0,
        "Dry/Wet": 0.75,
    },
    # 现代商业 Trap 硬鼓：紧致中高频冲击 + 瞬态突出，保留 9–11 dB Crest 动态
    "trap_drum_punch": {
        "Drive": 0.28,
        "Drive Type": 1.0,
        "Crunch": 0.22,
        "Transients": 0.25,
        "Dry/Wet": 0.85,
    },
    # Call Back / Mike Dean 式星海合成器宽度（Live 11 Chorus-Ensemble Ensemble 模式）
    "wide_synth_halo": {
        "Mode": 1.0,
        "Amount": 0.55,
        "Rate": 0.28,
        "HPF Enabled": 1.0,
        "Width": 0.92,
        "Warmth": 0.35,
        "Dry/Wet": 0.48,
    },
    # OCTANE 节拍同步乒乓空间延迟（ValhallaDelay 自带 Ducking 防脏）
    "octane_delay_space": {
        "Mix": 0.24,
        "DelayStyle": 0.75,
        "Feedback": 0.34,
        "Width": 0.9,
        "LowCut": 0.40,
        "HighCut": 0.55,
        "Ducking": 0.25,
    },
    # 暗黑/太空复古长混响（ValhallaVintageVerb 高低切防低中频泥泞）
    "dark_tape_verb": {
        "Mix": 0.32,
        "Decay": 0.42,
        "LowCut": 0.44,
        "HighCut": 0.52,
    },
    # MY EYES Part 1 式 Lo-Fi 暗暖磁带茧房（Waves Retro Fi Stereo：柔和低通 + 磁带微颤 + 极轻底噪）
    "my_eyes_lofi_cocoon": {
        "Device Mix": 0.42,
        "Tone": 0.38,
        "Squash": 0.35,
        "Wow A": 0.32,
        "Wobble A": 0.22,
        "Noise Level": 0.12,
        "LP": 0.58,
        "HP": 0.14,
        "Space Mix": 0.18,
    },
    # 模拟磁带暖化与轻微音高漂移（Abbey Road J37 Tape Stereo：7.5 ips 温暖饱和 + 微量 Wow/Flutter）
    "j37_tape_warmth": {
        "Speed": 0.0,
        "Saturation": 0.35,
        "Bias": 0.35,
        "WOW Depth": 0.22,
        "Flutter Depth": 0.18,
        "Noise Level": 0.0,
    },
    # 9AM in Calabasas / Trance 尾奏式太空八度闪烁星海（ValhallaShimmer +12st 发光云团）
    "shimmer_ethereal_cloud": {
        "wetDry": 0.34,
        "shift": 1.0,
        "feedback": 0.48,
        "diffusion": 0.90,
        "size": 0.62,
        "lowCut": 0.42,
        "highCut": 0.58,
        "modDepth": 0.35,
        "colorMode": 1.0,
    },
    # 巨型宇宙氛围长尾空间（ValhallaSupermassive 适合 Intro/Outro 悬浮合成器）
    "supermassive_space_wash": {
        "Mix": 0.32,
        "Feedback": 0.46,
        "Density": 0.65,
        "Width": 1.0,
        "LowCut": 0.42,
        "HighCut": 0.55,
        "ModDepth": 0.35,
    },
    # 节拍同步四分音符泵吸呼吸（Waves OneKnob Pumper Stereo：一压一弹侧链律动感）
    "pumper_quarter_bounce": {
        "Pump": 0.48,
        "Offset": 0.5,
        "Rate": 0.3333,
    },
    # 节奏切割门控 / 高速音量颤音（Live Auto Pan Phase=0°：把静态长 Pad 切成 1/16 电子脉冲）
    "trance_gate_16th": {
        "LFO Type": 1.0,
        "Sync Rate": 4.0,
        "Phase": 0.0,
        "Amount": 0.72,
        "Waveform": 0.0,
        "Shape": 0.85,
    },
    # 旗舰双电子管谐波染色（Black Box HG-2MS：Pentode+Triode+微空气感，替代超 128 参的 Saturn 2）
    "tube_harmonic_grit": {
        "Saturation In 1": 1.0,
        "Saturation In 2": 1.0,
        "Saturation 1": 0.55,
        "Saturation 2": 0.55,
        "Pentode 1": 0.58,
        "Pentode 2": 0.58,
        "Triode 1": 0.56,
        "Triode 2": 0.56,
        "Air In 1": 1.0,
        "Air In 2": 1.0,
        "Air 1": 0.32,
        "Air 2": 0.32,
    },
    # 前卫 Lo-Fi 降采样数字颗粒（Live Redux：12-bit 复古粗糙质感 + 后级滤镜防刺耳）
    "lofi_bitcrush_grit": {
        "Sample Rate": 0.62,
        "Bit Depth": 12.0,
        "Jitter": 0.15,
        "Post-Filter On": 1.0,
        "Post-Filter": 0.68,
        "Dry/Wet": 0.45,
    },
}


def resolve_effect_params(fx: EffectSpec) -> dict[str, float]:
    """合并效果器语义预设（preset）与显式旋钮覆盖值（后者优先级更高）。"""
    merged: dict[str, float] = {}
    if fx.preset:
        merged.update(FX_PRESETS[fx.preset])
    merged.update(fx.params)
    return merged


def hz_to_auto_filter_freq(hz: float) -> float:
    """将赫兹频率换算为 Live 11 Auto Filter 的 Frequency 参数值（MIDI 音高刻度 20..135）。"""
    midi_val = 69.0 + 12.0 * math.log2(hz / 440.0)
    return round(max(20.0, min(135.0, midi_val)), 3)


def _apply_named_params(
    daw: DawBackend,
    track_index: int,
    device_index: int,
    overrides: dict[str, float],
) -> dict[str, float]:
    """按参数名称匹配设备已暴露的旋钮并写入数值。"""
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


def tweak_track_in_place(
    daw: DawBackend,
    track_name: str,
    *,
    volume_db: float | None = None,
    panning: float | None = None,
    mute: bool | None = None,
    solo: bool | None = None,
    sends: dict[int, float] | None = None,
    device_index: int | None = None,
    device_params: dict[str, float] | None = None,
) -> dict[str, Any]:
    """原地热更新已存在轨道的混音参数或效果器旋钮，不删轨、不重载插件、不打断播放。"""
    track = daw.find_track_by_name(track_name)
    mixer_result: dict[str, Any] = {}
    if any(v is not None for v in (volume_db, panning, mute, solo, sends)):
        mixer_result = daw.set_track_mixer(
            track.index,
            volume_db=volume_db,
            panning=panning,
            mute=mute,
            solo=solo,
            sends=sends,
        )

    applied_params: dict[str, float] = {}
    if device_index is not None and device_params:
        applied_params = _apply_named_params(daw, track.index, device_index, device_params)

    return {
        "track_name": track.name,
        "track_index": track.index,
        "mixer": mixer_result,
        "device_index": device_index,
        "applied_params": applied_params,
    }


def render_beat_to_daw(
    compiled: CompiledBeat,
    daw: DawBackend,
    *,
    replace_managed: bool = True,
    only_track_ids: Sequence[str] | None = None,
    auto_play: bool = False,
    include_locators: bool = False,
) -> dict[str, Any]:
    """在 DAW 中渲染整首工程或单轨精准重建（--only-track），支持双高低通滤波、语义预设与 Return 发送。"""
    target_tracks = (
        tuple(t for t in compiled.tracks if t.spec.id in set(only_track_ids))
        if only_track_ids
        else compiled.tracks
    )

    deleted_tracks: list[str] = []
    if only_track_ids:
        # 单轨局部重建模式：仅删除并替换指定 id 对应的 SL_ 轨道
        for t in target_tracks:
            name = (
                t.spec.name
                if t.spec.name.startswith(MANAGED_TRACK_PREFIX)
                else f"{MANAGED_TRACK_PREFIX}{t.spec.name}"
            )
            if daw.delete_track_by_name(name):
                deleted_tracks.append(name)
    elif replace_managed:
        deleted_tracks = daw.delete_tracks_by_prefix(MANAGED_TRACK_PREFIX)

    daw.set_tempo(compiled.bpm)

    rendered_tracks: list[dict[str, Any]] = []
    for compiled_track in target_tracks:
        spec = compiled_track.spec
        track_name = (
            spec.name
            if spec.name.startswith(MANAGED_TRACK_PREFIX)
            else f"{MANAGED_TRACK_PREFIX}{spec.name}"
        )
        track_index = daw.create_midi_track(name=track_name)
        daw.load_browser_item(track_index, spec.instrument_uri)

        # 设备 0（音源本体）直控：支持原生合成器 Drift/Wavetable/Analog/Operator 捏音色与预设覆写
        inst_overrides = resolve_instrument_params(spec)
        applied_inst = _apply_named_params(daw, track_index, 0, inst_overrides) if inst_overrides else {}

        fx_summary: list[dict[str, Any]] = []
        next_device_index = 1

        # 声明式高通低切：在效果链最前端挂载干净的 Auto Filter Highpass 防止低中频浑浊
        if spec.highpass_hz is not None:
            daw.load_browser_item(track_index, URI_AUTO_FILTER)
            hp_params = {
                "Filter Type": 1.0,
                "Slope": 1.0,
                "Frequency": hz_to_auto_filter_freq(spec.highpass_hz),
                "Resonance": 0.0,
            }
            applied_hp = _apply_named_params(daw, track_index, next_device_index, hp_params)
            fx_summary.append({"uri": URI_AUTO_FILTER, "highpass_hz": spec.highpass_hz, "params": applied_hp})
            next_device_index += 1

        # 声明式低通暗化：挂载 Auto Filter Lowpass 制造暗化水下/滤波桥质感
        if spec.lowpass_hz is not None:
            daw.load_browser_item(track_index, URI_AUTO_FILTER)
            lp_params = {
                "Filter Type": 0.0,
                "Slope": 1.0,
                "Frequency": hz_to_auto_filter_freq(spec.lowpass_hz),
                "Resonance": 0.0,
            }
            applied_lp = _apply_named_params(daw, track_index, next_device_index, lp_params)
            fx_summary.append({"uri": URI_AUTO_FILTER, "lowpass_hz": spec.lowpass_hz, "params": applied_lp})
            next_device_index += 1

        for fx in spec.effects:
            daw.load_browser_item(track_index, fx.uri)
            merged_params = resolve_effect_params(fx)
            applied = _apply_named_params(daw, track_index, next_device_index, merged_params)
            fx_summary.append({"uri": fx.uri, "preset": fx.preset, "params": applied})
            next_device_index += 1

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

        daw.set_track_mixer(
            track_index,
            volume_db=spec.volume_db,
            panning=spec.panning,
            mute=True if spec.mute else None,
            sends=spec.sends or None,
        )
        rendered_tracks.append(
            {
                "id": spec.id,
                "name": track_name,
                "track_index": track_index,
                "clips": len(compiled_track.clips),
                "notes": total_notes,
                "instrument_preset": spec.instrument_preset,
                "instrument_params": applied_inst,
                "highpass_hz": spec.highpass_hz,
                "lowpass_hz": spec.lowpass_hz,
                "mute": spec.mute,
                "is_reference": spec.is_reference,
                "sends": spec.sends,
                "effects": fx_summary,
            }
        )

    # Ableton Live 11 的 CuePoint.name 为只读属性，仅在 Live 12+ 启用 Locator 命名写入
    if include_locators and not only_track_ids:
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
        "only_track_ids": list(only_track_ids) if only_track_ids else None,
        "deleted_managed_tracks": deleted_tracks,
        "tracks": rendered_tracks,
    }
