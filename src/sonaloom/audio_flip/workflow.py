"""Entry B 核心工作流：将 Suno / Lyria 等 AI 音频重铸为完整 40 小节 MIDI/混合工程或 Co-Create 三选一试听。"""

from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path
import time
from typing import Any, Sequence

import librosa

from sonaloom.audio.transforms import DEFAULT_USER_LIBRARY_SAMPLES_DIR
from sonaloom.audio_flip.analyzer import (
    DEFAULT_FLIP_CACHE_DIR,
    FlipAnalysis,
    analyze_audio_for_flip,
    detect_key_and_bar_roots,
    find_golden_loop_windows,
    measure_stem_mix_ratios,
)
from sonaloom.audio_flip.rebuilder import (
    FlippedAssets,
    export_midi_source_window,
    export_reference_audio_wav,
    export_reference_stem_wavs,
    transcribe_wav_to_clean_midi,
)
from sonaloom.bridge.backend import DawBackend
from sonaloom.cocreate.leveler import (
    MAX_STEP_DOWN_DB,
    MAX_STEP_UP_DB,
    METER_TO_DB_GAIN,
    MIN_FADER_DB,
    _is_reference_track_name,
)

# 各默认合成器/效果链的已知初始增益补偿（离线近似，在线渲染后由实时表头闭环精准收敛）
_ROLE_SYNTH_GAIN_COMP_DB: dict[str, float] = {
    "drums": -2.0,
    "bass808": -1.0,
    "chords": -1.5,
    "top": 0.5,
}
_DEFAULT_STEM_RATIOS_DB: dict[str, float] = {
    "drums": 0.0,
    "bass808": -1.5,
    "top": -4.0,
    "chords": -7.0,
}


def compute_proportional_mix_plan(
    stem_ratios_db: dict[str, float] | None,
    *,
    anchor_meter: float = 0.72,
    anchor_db: float = -7.5,
) -> tuple[dict[str, float], dict[str, float]]:
    """将输入源音频各分轨的相对响度比例（dB）映射为离线初始推子与 Live 11 实时目标表头比例。"""
    rel = dict(_DEFAULT_STEM_RATIOS_DB)
    if stem_ratios_db:
        for k, v in stem_ratios_db.items():
            if k in rel:
                rel[k] = float(v)

    fader_db: dict[str, float] = {}
    target_meters: dict[str, float] = {}
    for role in ("drums", "bass808", "chords", "top"):
        raw_db = anchor_db + rel[role] + _ROLE_SYNTH_GAIN_COMP_DB[role]
        fader_db[role] = round(max(-36.0, min(0.0, raw_db)), 2)
        target_meters[role] = round(max(0.42, min(0.75, anchor_meter + rel[role] / METER_TO_DB_GAIN)), 4)

    fader_db["fx"] = round(max(-12.0, min(-2.0, anchor_db + min(rel["chords"], rel["top"]) + 4.5)), 2)
    return fader_db, target_meters


def calibrate_flipped_mix_in_daw(
    daw: DawBackend,
    target_meters: dict[str, float],
    *,
    hook_slot: int = 0,
    iterations: int = 2,
    sample_sec: float = 2.0,
    poll_interval: float = 0.12,
) -> dict[str, Any]:
    """基于输入源比例生成的 target_meters，在 Live 11 中对主力 MIDI 轨做闭环实时电平收敛（严格跳过静音参考轨）。"""
    role_by_name = {
        "SL_Drums_Core": "drums",
        "SL_808_Sub": "bass808",
        "SL_Flip_MIDI_Chords": "chords",
        "SL_Flip_MIDI_Top": "top",
    }
    managed: list[tuple[int, str, str, float]] = []
    for tr in daw.list_tracks():
        if _is_reference_track_name(tr.name):
            continue
        role = role_by_name.get(tr.name)
        if role and role in target_meters:
            managed.append((tr.index, tr.name, role, float(target_meters[role])))

    if not managed:
        return {"calibrated": False, "reason": "no_matching_tracks", "tracks": {}}

    daw.stop_playback()
    daw.stop_all_clips()
    history: list[dict[str, Any]] = []
    final_report: dict[str, dict[str, Any]] = {}

    try:
        for it in range(max(1, iterations)):
            daw.stop_all_clips()
            for tidx, _, _, _ in managed:
                daw.fire_clip(tidx, hook_slot)
            daw.start_playback()
            time.sleep(0.25)

            peaks: dict[int, float] = {tidx: 0.0 for tidx, _, _, _ in managed}
            steps = max(1, int(sample_sec / poll_interval))
            for _ in range(steps):
                for tidx, _, _, _ in managed:
                    lvl = daw.get_track_meter_level(tidx)
                    if lvl > peaks[tidx]:
                        peaks[tidx] = lvl
                time.sleep(poll_interval)
            daw.stop_playback()

            step_log: dict[str, Any] = {"iteration": it + 1, "adjustments": {}}
            for tidx, name, role, target in managed:
                measured = peaks[tidx]
                cur_db = daw.get_track_volume_db(tidx)
                if measured <= 1e-4:
                    final_report[name] = {
                        "role": role,
                        "target_meter": target,
                        "measured_meter": 0.0,
                        "final_volume_db": round(cur_db, 2),
                    }
                    continue
                err = target - measured
                delta_db = max(MAX_STEP_DOWN_DB, min(MAX_STEP_UP_DB, err * METER_TO_DB_GAIN))
                new_db = round(max(MIN_FADER_DB, min(3.0, cur_db + delta_db)), 2)
                if abs(new_db - cur_db) >= 0.35:
                    daw.set_track_mixer(tidx, volume_db=new_db)
                step_log["adjustments"][name] = {
                    "role": role,
                    "measured_meter": round(measured, 4),
                    "target_meter": target,
                    "old_db": round(cur_db, 2),
                    "new_db": new_db,
                }
                final_report[name] = {
                    "role": role,
                    "target_meter": target,
                    "measured_meter": round(measured, 4),
                    "final_volume_db": new_db,
                }
            history.append(step_log)
    finally:
        daw.stop_playback()
        daw.stop_all_clips()
        daw.switch_to_arrangement_view()

    return {
        "calibrated": True,
        "target_meters": target_meters,
        "iterations": len(history),
        "tracks": final_report,
        "history": history,
    }


def _root_to_808_pitch(root: str, *, octave_up: bool = False) -> str:
    """将根音音名映射至最饱满的商业 808 音域（D1..B1 = 36–62 Hz，C/C# 放 C2/C#2 防扬声器丢失）。"""
    base_oct = 2 if root in ("C", "C#") else 1
    if octave_up:
        base_oct += 1
    return f"{root}{base_oct}"


def build_chassis_patterns(
    bar_roots: Sequence[str],
    *,
    bars: int = 8,
    drum_style: str = "trap",
    bass_tail: str = "long",
) -> dict[str, dict[str, Any]]:
    """基于提取出的逐小节真实根音，生成 100% 咬合调性的商业级 MIDI 鼓组与 808（Hook + Verse A/B）。"""
    roots = list(bar_roots) if bar_roots else ["F#"] * bars
    while len(roots) < bars:
        roots.extend(roots)
    roots = roots[:bars]

    kicks_hook: list[float] = []
    kicks_va: list[float] = []
    claps: list[float] = []
    closed_hats: list[float] = []
    open_hats: list[float] = []
    rolls: list[dict[str, Any]] = []
    bass_hook: list[dict[str, Any]] = []
    bass_va: list[dict[str, Any]] = []

    dur_main = 2.65 if bass_tail == "long" else 1.35
    dur_sec = 1.15 if bass_tail == "long" else 0.75

    for b in range(bars):
        off = b * 4.0
        root = roots[b]
        p_main = _root_to_808_pitch(root)
        p_oct = _root_to_808_pitch(root, octave_up=True)

        claps.append(off + 2.0)
        for step in range(8):
            closed_hats.append(off + step * 0.5)

        if drum_style == "rage":
            bar_kicks = [0.0, 1.5, 2.75] if b % 2 == 0 else [0.0, 2.5]
        elif drum_style == "dark":
            bar_kicks = [0.0, 3.25] if b % 2 == 0 else [0.0]
        else:
            bar_kicks = [0.0, 2.75] if b % 2 == 0 else [0.0, 2.5]

        for k in bar_kicks:
            kicks_hook.append(off + k)
        kicks_va.append(off + 0.0)
        if b % 2 == 0:
            kicks_va.append(off + 2.75)

        if b % 2 == 0:
            open_hats.append(off + 1.5)
        else:
            rolls.append(
                {
                    "drum": "closed_hat",
                    "start": off + 3.5,
                    "count": 4,
                    "step": 0.125,
                    "velocity_start": 74,
                    "velocity_end": 108,
                }
            )

        # Hook 808 紧扣 Kick 落点；最后一个小节尾拍加入经典高八度滑音弹跳惊喜
        bass_hook.append({"pitch": p_main, "start": off + 0.0, "duration": dur_main, "velocity": 116})
        if b == bars - 1:
            bass_hook.append(
                {"pitch": p_oct, "start": off + 2.5, "duration": 1.35, "velocity": 114, "glide": True}
            )
        elif len(bar_kicks) > 1:
            second_k = bar_kicks[-1]
            bass_hook.append({"pitch": p_main, "start": off + second_k, "duration": dur_sec, "velocity": 110})

        # Verse A 808 留白更充分，只落每小节首拍稳住和声底盘
        bass_va.append({"pitch": p_main, "start": off + 0.0, "duration": min(3.4, dur_main + 0.5), "velocity": 112})

    return {
        "drums_hook": {
            "kind": "drums",
            "bars": bars,
            "hits": {
                "crash": [0.0],
                "kick": kicks_hook,
                "clap": claps,
                "closed_hat": closed_hats,
                "open_hat": open_hats,
            },
            "rolls": rolls,
            "modifiers": {"swing": 0.02, "velocity_humanize": 0.08, "dropout_last_beats": 0.75},
        },
        "drums_verse_a": {
            "kind": "drums",
            "bars": bars,
            "hits": {
                "kick": kicks_va,
                "clap": claps,
                "closed_hat": closed_hats,
            },
            "rolls": rolls[::2],
            "modifiers": {"swing": 0.02, "velocity_humanize": 0.08},
        },
        "drums_verse_b": {
            "kind": "drums",
            "bars": bars,
            "hits": {
                "kick": kicks_hook,
                "clap": claps,
                "closed_hat": closed_hats,
                "open_hat": open_hats,
            },
            "rolls": rolls,
            "modifiers": {"swing": 0.02, "velocity_humanize": 0.08, "dropout_last_beats": 1.0},
        },
        "bass808_hook": {
            "kind": "melodic",
            "bars": bars,
            "notes": bass_hook,
            "modifiers": {"snap_to_scale": False, "glide_overlap_beats": 0.08},
        },
        "bass808_verse": {
            "kind": "melodic",
            "bars": bars,
            "notes": bass_va,
            "modifiers": {"snap_to_scale": False, "glide_overlap_beats": 0.08},
        },
    }


# 分轨参考音轨的稳定排序与命名（全部默认静音且不参与混音/自动定标）
_REF_STEM_TRACK_META: tuple[tuple[str, str, str], ...] = (
    ("other", "flip_ref_other", "SL_Ref_Other"),
    ("drums", "flip_ref_drums", "SL_Ref_Drums"),
    ("bass", "flip_ref_bass", "SL_Ref_Bass"),
    ("vocals", "flip_ref_vocals", "SL_Ref_Vocals"),
    ("mix", "flip_ref_audio", "SL_Ref_Audio"),
)


def _iter_reference_tracks(assets: FlippedAssets) -> list[tuple[str, str, str]]:
    """返回需要挂载的 (track_id, track_name, uri) 参考轨列表（优先分轨干声，缺省回退至单条原曲参考轨）。"""
    if assets.ref_stem_uris:
        out: list[tuple[str, str, str]] = []
        for stem_key, tid, tname in _REF_STEM_TRACK_META:
            uri = assets.ref_stem_uris.get(stem_key)
            if uri:
                out.append((tid, tname, uri))
        if out:
            return out
    if assets.ref_uri:
        return [("flip_ref_audio", "SL_Ref_Audio", assets.ref_uri)]
    return []


def build_flipped_beat_spec(
    analysis: FlipAnalysis,
    assets: FlippedAssets,
    *,
    title: str | None = None,
    mode: str = "midi_with_ref",
    drum_style: str = "trap",
    bass_tail: str = "long",
) -> dict[str, Any]:
    """将清洗分轨 MIDI + 商业底盘打包为标准 40 小节纯 MIDI 主力 BeatSpec v1.0 JSON。

    - 所有主力乐器均为可编辑 MIDI 轨（和声底 + 高声部主旋律 + 鼓组 + 808 + 过渡音效），音色与混音完全独立；
    - mode="midi_with_ref"（默认）：额外附带 1 条默认静音的原曲对拍参考轨 `SL_Flip_Ref_Audio`（`mute=True, is_reference=True`），
      仅供随时取消静音做 A/B 对照，绝不参与混音与自动定标；
    - mode="midi_only"：不附带任何音频参考轨，仅输出纯 MIDI 工程。
    """
    bars = analysis.bars
    loop_beats = float(bars * 4.0)
    beat_title = title or f"SL_Flip_{analysis.title[:24]}"
    bass_preset = "operator_punchy_808_sub" if bass_tail == "punchy" else "operator_custom_808_sub"
    sat_preset = "808_yeat_grit" if drum_style == "rage" else "808_warm_clip"
    fader_db, _ = compute_proportional_mix_plan(analysis.stem_ratios_db)

    tracks: list[dict[str, Any]] = []
    patterns: dict[str, dict[str, Any]] = build_chassis_patterns(
        analysis.bar_roots, bars=bars, drum_style=drum_style, bass_tail=bass_tail
    )

    # 1. 可选分轨原曲对拍参考轨（other / drums / bass / vocals 各分一轨，默认静音，绝不染色，绝不参与混音与定标）
    ref_specs = _iter_reference_tracks(assets) if mode != "midi_only" else []
    if ref_specs:
        for ref_id, ref_name, ref_uri in ref_specs:
            tracks.append(
                {
                    "id": ref_id,
                    "name": ref_name,
                    "instrument_uri": ref_uri,
                    "volume_db": -6.0,
                    "panning": 0.0,
                    "mute": True,
                    "is_reference": True,
                }
            )
        patterns["trig_ref_loop"] = {
            "kind": "melodic",
            "bars": bars,
            "notes": [{"pitch": 60, "start": 0.0, "duration": round(loop_beats - 0.05, 3), "velocity": 112}],
            "modifiers": {"snap_to_scale": False},
        }

    # 2. 清洗版可编辑 MIDI 主力轨（按输入源分轨比例计算音量，完全独立于参考轨）
    has_midi_chords = bool(assets.midi_chords_notes)
    has_midi_top = bool(assets.midi_topline_notes)
    if has_midi_chords:
        tracks.append(
            {
                "id": "flip_midi_chords",
                "name": "SL_Flip_MIDI_Chords",
                "instrument_uri": "catalog://synth/drift",
                "instrument_preset": "drift_dark_anchor_pad",
                "volume_db": fader_db["chords"],
                "panning": 0.0,
                "highpass_hz": 180.0,
                "lowpass_hz": 4400.0,
                "effects": [
                    {"uri": "catalog://fx/valhalla_vintage_verb", "preset": "dark_tape_verb", "params": {"Mix": 0.24}}
                ],
            }
        )
        patterns["midi_chords_main"] = {
            "kind": "melodic",
            "bars": bars,
            "notes": list(assets.midi_chords_notes),
            "modifiers": {"snap_to_scale": False},
        }

    if has_midi_top:
        tracks.append(
            {
                "id": "flip_midi_top",
                "name": "SL_Flip_MIDI_Top",
                "instrument_uri": "catalog://keys/childhood_home_piano",
                "volume_db": fader_db["top"],
                "panning": 0.0,
                "highpass_hz": 240.0,
                "lowpass_hz": 6200.0,
                "effects": [
                    {"uri": "catalog://fx/valhalla_vintage_verb", "preset": "dark_tape_verb", "params": {"Mix": 0.26}}
                ],
            }
        )
        patterns["midi_top_main"] = {
            "kind": "melodic",
            "bars": bars,
            "notes": list(assets.midi_topline_notes),
            "modifiers": {"snap_to_scale": False},
        }

    # 3. 商业级 MIDI 鼓组 + 808 + 自动反向吸入过渡轨（音量按源音频分轨比例映射）
    tracks.extend(
        [
            {
                "id": "drums",
                "name": "SL_Drums_Core",
                "instrument_uri": "catalog://drums/808_core_kit",
                "volume_db": fader_db["drums"],
                "panning": 0.0,
                "effects": [{"uri": "catalog://fx/drum_buss", "preset": "trap_drum_punch"}],
            },
            {
                "id": "bass808",
                "name": "SL_808_Sub",
                "instrument_uri": "catalog://synth/operator",
                "instrument_preset": bass_preset,
                "volume_db": fader_db["bass808"],
                "panning": 0.0,
                "lowpass_hz": 650.0,
                "effects": [{"uri": "catalog://fx/saturator", "preset": sat_preset}],
            },
            {
                "id": "auto_riser",
                "name": "SL_FX_Smooth_Swell",
                "instrument_uri": "generated://audio",
                "volume_db": fader_db["fx"],
                "panning": 0.0,
                "highpass_hz": 240.0,
                "audio_gen": {
                    "kind": "reverse_swell",
                    "bars": 2,
                    "chord": f"{analysis.key_root}m9" if analysis.scale == "minor" else f"{analysis.key_root}maj7",
                    "pump_beats": 0.0,
                },
            },
        ]
    )
    patterns["trig_riser_4bar"] = {
        "kind": "melodic",
        "bars": 4,
        "notes": [{"pitch": 60, "start": 8.0, "duration": 7.95, "velocity": 112}],
        "modifiers": {"snap_to_scale": False},
    }

    # 4. 组装标准 40 小节纯 MIDI 工业减法编排矩阵（参考轨仅在 8 小节段落对拍挂载且默认静音）
    intro_clips: dict[str, str] = {"auto_riser": "trig_riser_4bar"}
    hook_clips: dict[str, str] = {"drums": "drums_hook", "bass808": "bass808_hook"}
    verse_a_clips: dict[str, str] = {"drums": "drums_verse_a", "bass808": "bass808_verse"}
    verse_b_clips: dict[str, str] = {"drums": "drums_verse_b", "bass808": "bass808_hook"}
    bridge_clips: dict[str, str] = {"auto_riser": "trig_riser_4bar"}
    outro_clips: dict[str, str] = {}

    for ref_id, _, _ in ref_specs:
        hook_clips[ref_id] = "trig_ref_loop"
        verse_a_clips[ref_id] = "trig_ref_loop"

    if has_midi_chords:
        intro_clips["flip_midi_chords"] = "midi_chords_main"
        hook_clips["flip_midi_chords"] = "midi_chords_main"
        verse_a_clips["flip_midi_chords"] = "midi_chords_main"
        verse_b_clips["flip_midi_chords"] = "midi_chords_main"
        bridge_clips["flip_midi_chords"] = "midi_chords_main"
        outro_clips["flip_midi_chords"] = "midi_chords_main"

    if has_midi_top:
        hook_clips["flip_midi_top"] = "midi_top_main"
        outro_clips["flip_midi_top"] = "midi_top_main"
        if not has_midi_chords:
            intro_clips["flip_midi_top"] = "midi_top_main"
            verse_a_clips["flip_midi_top"] = "midi_top_main"
            verse_b_clips["flip_midi_top"] = "midi_top_main"
            bridge_clips["flip_midi_top"] = "midi_top_main"

    arrangement = [
        {"name": "Intro", "bars": 4, "clips": intro_clips},
        {"name": "Hook_1", "bars": 8, "clips": hook_clips},
        {"name": "Verse_A", "bars": 8, "clips": verse_a_clips},
        {"name": "Verse_B", "bars": 4, "clips": verse_b_clips},
        {"name": "Bridge_PreHook", "bars": 4, "clips": bridge_clips},
        {"name": "Hook_2", "bars": 8, "clips": hook_clips},
        {"name": "Outro", "bars": 4, "clips": outro_clips},
    ]

    return {
        "schema_version": "1.0",
        "title": beat_title,
        "genre": f"flip_{drum_style}",
        "bpm": analysis.bpm,
        "key_root": analysis.key_root,
        "scale": analysis.scale,
        "swing": 0.02,
        "mode": "vocal_ready_beat",
        "tracks": tracks,
        "patterns": patterns,
        "arrangement": arrangement,
    }


def build_flip_cocreate_round(
    candidates: Sequence[tuple[FlipAnalysis, FlippedAssets]],
    *,
    mode: str = "midi_with_ref",
) -> dict[str, Any]:
    """将 1–3 个 AI 音频 MIDI 工程化候选打包为 Co-Create Round 1（Scene 1/2/3 纯 MIDI 盲听，参考轨默认静音）。"""
    if not candidates:
        raise ValueError("Need at least 1 flip candidate to build Co-Create round.")
    first = candidates[0][0]
    option_keys = ("A", "B", "C")
    options: dict[str, Any] = {}

    for key, (ana, assets) in zip(option_keys, candidates[:3]):
        loop_beats = float(ana.bars * 4.0)
        fader_db, _ = compute_proportional_mix_plan(ana.stem_ratios_db)
        tracks: list[dict[str, Any]] = []
        patterns: dict[str, dict[str, Any]] = {}
        clip_map: dict[str, str] = {}

        if assets.midi_chords_notes:
            tracks.append(
                {
                    "id": "flip_midi_chords",
                    "name": "SL_Flip_MIDI_Chords",
                    "instrument_uri": "catalog://synth/drift",
                    "instrument_preset": "drift_dark_anchor_pad",
                    "volume_db": fader_db["chords"],
                    "highpass_hz": 180.0,
                }
            )
            patterns["midi_chords"] = {
                "kind": "melodic",
                "bars": ana.bars,
                "notes": list(assets.midi_chords_notes),
                "modifiers": {"snap_to_scale": False},
            }
            clip_map["flip_midi_chords"] = "midi_chords"

        if assets.midi_topline_notes:
            tracks.append(
                {
                    "id": "flip_midi_top",
                    "name": "SL_Flip_MIDI_Top",
                    "instrument_uri": "catalog://keys/childhood_home_piano",
                    "volume_db": fader_db["top"],
                    "highpass_hz": 240.0,
                }
            )
            patterns["midi_top"] = {
                "kind": "melodic",
                "bars": ana.bars,
                "notes": list(assets.midi_topline_notes),
                "modifiers": {"snap_to_scale": False},
            }
            clip_map["flip_midi_top"] = "midi_top"

        ref_specs = _iter_reference_tracks(assets) if mode != "midi_only" else []
        if ref_specs:
            patterns["trig_ref_loop"] = {
                "kind": "melodic",
                "bars": ana.bars,
                "notes": [{"pitch": 60, "start": 0.0, "duration": round(loop_beats - 0.05, 3), "velocity": 112}],
                "modifiers": {"snap_to_scale": False},
            }
            for ref_id, ref_name, ref_uri in ref_specs:
                tracks.append(
                    {
                        "id": ref_id,
                        "name": ref_name,
                        "instrument_uri": ref_uri,
                        "volume_db": -6.0,
                        "mute": True,
                        "is_reference": True,
                    }
                )
                clip_map[ref_id] = "trig_ref_loop"

        options[key] = {
            "label": f"{ana.title[:16]}_{int(round(ana.window_start_sec))}s",
            "tracks": tracks,
            "patterns": patterns,
            "clip_map": clip_map,
        }

    return {
        "session": {
            "title": f"SL_FlipCoCreate_{first.title[:18]}",
            "genre": "flip_synth_trap",
            "bpm": first.bpm,
            "key_root": first.key_root,
            "scale": first.scale,
            "swing": 0.02,
            "loop_bars": first.bars,
            "mode": "vocal_ready_beat",
        },
        "stage": "flip_source",
        "mode": "tracks",
        "options": options,
    }


def flip_audio_files(
    audio_paths: Sequence[str | Path],
    *,
    bars: int = 8,
    bpm_override: float | None = None,
    start_sec: float | None = None,
    mode: str = "midi_with_ref",
    drum_style: str = "trap",
    bass_tail: str = "long",
    verse_mode: str = "dark_lowpass",
    skip_demucs: bool = False,
    skip_midi: bool = False,
    cocreate: bool = False,
    output_samples_dir: str | Path = DEFAULT_USER_LIBRARY_SAMPLES_DIR,
    cache_dir: str | Path = DEFAULT_FLIP_CACHE_DIR,
    daw: DawBackend | None = None,
) -> dict[str, Any]:
    """Entry B 总调度：纯 MIDI 工程化直出 40 小节 BeatSpec（可选默认静音原曲参考轨），或打包 Co-Create 三选一。"""
    if not audio_paths:
        raise ValueError("At least one audio file path is required.")

    include_ref = mode != "midi_only"
    candidates: list[tuple[FlipAnalysis, FlippedAssets]] = []
    if cocreate and len(audio_paths) == 1 and start_sec is None:
        # 单首音频开启 --cocreate：自动寻找 3 个不重叠的黄金段落作为 Scene 1/2/3 A/B/C 备选
        base_ana = analyze_audio_for_flip(
            audio_paths[0],
            bars=bars,
            bpm_override=bpm_override,
            skip_demucs=skip_demucs,
            cache_dir=cache_dir,
        )
        other_mono, sr = librosa.load(str(base_ana.other_stem_path), sr=base_ana.sample_rate, mono=True)
        bass_mono = (
            librosa.load(str(base_ana.bass_stem_path), sr=base_ana.sample_rate, mono=True)[0]
            if base_ana.bass_stem_path is not None
            else None
        )
        drums_mono = (
            librosa.load(str(base_ana.drums_stem_path), sr=base_ana.sample_rate, mono=True)[0]
            if base_ana.drums_stem_path is not None
            else None
        )
        windows = find_golden_loop_windows(
            other_mono,
            sr,
            bpm=base_ana.bpm,
            downbeat_sec=base_ana.downbeat_sec,
            bars=bars,
            count=3,
            drums_mono=drums_mono,
        )
        for ws in windows:
            kr, sc, roots = detect_key_and_bar_roots(
                other_mono, bass_mono, sr, bpm=base_ana.bpm, start_sec=ws, bars=bars
            )
            ratios = measure_stem_mix_ratios(
                other_mono, bass_mono, drums_mono, sr, start_sec=ws, bars=bars, bpm=base_ana.bpm
            )
            ana = FlipAnalysis(
                source_path=base_ana.source_path,
                title=base_ana.title,
                bpm=base_ana.bpm,
                key_root=kr,
                scale=sc,
                bars=bars,
                window_start_sec=ws,
                downbeat_sec=base_ana.downbeat_sec,
                bar_roots=roots,
                other_stem_path=base_ana.other_stem_path,
                bass_stem_path=base_ana.bass_stem_path,
                sample_rate=base_ana.sample_rate,
                drums_stem_path=base_ana.drums_stem_path,
                vocals_stem_path=base_ana.vocals_stem_path,
                stem_ratios_db=ratios,
            )
            candidates.append(
                _build_assets_for_analysis(
                    ana,
                    include_ref=include_ref,
                    skip_midi=skip_midi,
                    output_samples_dir=output_samples_dir,
                    cache_dir=cache_dir,
                    daw=daw,
                )
            )
    else:
        for ap in audio_paths[:3]:
            ana = analyze_audio_for_flip(
                ap,
                bars=bars,
                bpm_override=bpm_override,
                start_sec=start_sec,
                skip_demucs=skip_demucs,
                cache_dir=cache_dir,
            )
            candidates.append(
                _build_assets_for_analysis(
                    ana,
                    include_ref=include_ref,
                    skip_midi=skip_midi,
                    output_samples_dir=output_samples_dir,
                    cache_dir=cache_dir,
                    daw=daw,
                )
            )

    summary_items = [
        {
            "title": ana.title,
            "bpm": ana.bpm,
            "key": f"{ana.key_root} {ana.scale}",
            "window_start_sec": ana.window_start_sec,
            "bar_roots": list(ana.bar_roots),
            "stem_ratios_db": dict(ana.stem_ratios_db),
            "target_meters": compute_proportional_mix_plan(ana.stem_ratios_db)[1],
            "ref_wav": str(assets.ref_wav_path) if assets.ref_wav_path else None,
            "ref_stems": {k: str(p) for k, p in assets.ref_stem_wavs.items()},
            "ref_muted_by_default": bool(assets.ref_stem_wavs or assets.ref_wav_path),
            "midi_chords_notes": len(assets.midi_chords_notes),
            "midi_topline_notes": len(assets.midi_topline_notes),
        }
        for ana, assets in candidates
    ]

    if cocreate:
        return {
            "kind": "cocreate_round",
            "analyses": summary_items,
            "payload": build_flip_cocreate_round(candidates, mode=mode),
        }

    ana0, assets0 = candidates[0]
    return {
        "kind": "beat_spec",
        "analyses": summary_items,
        "payload": build_flipped_beat_spec(
            ana0,
            assets0,
            mode=mode,
            drum_style=drum_style,
            bass_tail=bass_tail,
        ),
    }


def _build_assets_for_analysis(
    ana: FlipAnalysis,
    *,
    include_ref: bool,
    skip_midi: bool,
    output_samples_dir: str | Path,
    cache_dir: str | Path,
    daw: DawBackend | None,
) -> tuple[FlipAnalysis, FlippedAssets]:
    midi_src_wav = export_midi_source_window(
        ana.other_stem_path,
        title=ana.title,
        bpm=ana.bpm,
        start_sec=ana.window_start_sec,
        bars=ana.bars,
        temp_dir=Path(cache_dir) / "midi_src",
    )
    ref_wav: Path | None = None
    ref_uri: str | None = None
    ref_stem_wavs: dict[str, Path] = {}
    ref_stem_uris: dict[str, str] = {}
    if include_ref:
        stem_inputs: dict[str, Path] = {}
        # 只要经过 Demucs 分轨（存在 drums/bass/vocals 任意分轨），就把全部非静音分轨各自导成独立参考轨
        if any(p is not None for p in (ana.drums_stem_path, ana.bass_stem_path, ana.vocals_stem_path)):
            stem_inputs["other"] = ana.other_stem_path
            if ana.drums_stem_path is not None:
                stem_inputs["drums"] = ana.drums_stem_path
            if ana.bass_stem_path is not None:
                stem_inputs["bass"] = ana.bass_stem_path
            if ana.vocals_stem_path is not None:
                stem_inputs["vocals"] = ana.vocals_stem_path
            ref_stem_wavs, ref_stem_uris = export_reference_stem_wavs(
                stem_inputs,
                title=ana.title,
                bpm=ana.bpm,
                start_sec=ana.window_start_sec,
                bars=ana.bars,
                output_dir=output_samples_dir,
                daw=daw,
            )
            if ref_stem_wavs:
                first_key = "other" if "other" in ref_stem_wavs else next(iter(ref_stem_wavs))
                ref_wav = ref_stem_wavs[first_key]
                ref_uri = ref_stem_uris[first_key]
        else:
            ref_wav, ref_uri = export_reference_audio_wav(
                ana.source_path,
                title=ana.title,
                bpm=ana.bpm,
                start_sec=ana.window_start_sec,
                bars=ana.bars,
                output_dir=output_samples_dir,
                daw=daw,
            )
            ref_stem_wavs = {"mix": ref_wav}
            ref_stem_uris = {"mix": ref_uri}
    if skip_midi:
        chords_n, top_n, full_n = (), (), ()
    else:
        chords_n, top_n, full_n = transcribe_wav_to_clean_midi(midi_src_wav, bpm=ana.bpm, bars=ana.bars)
    return (
        ana,
        FlippedAssets(
            midi_chords_notes=chords_n,
            midi_topline_notes=top_n,
            midi_full_notes=full_n,
            ref_wav_path=ref_wav,
            ref_uri=ref_uri,
            ref_stem_wavs=ref_stem_wavs,
            ref_stem_uris=ref_stem_uris,
            midi_source_wav_path=midi_src_wav,
        ),
    )
