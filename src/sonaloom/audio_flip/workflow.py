"""Entry B 核心工作流：将 Suno / Lyria 等 AI 音频重铸为完整 40 小节 MIDI/混合工程或 Co-Create 三选一试听。"""

from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path
from typing import Any, Sequence

import librosa

from sonaloom.audio.transforms import DEFAULT_USER_LIBRARY_SAMPLES_DIR
from sonaloom.audio_flip.analyzer import (
    DEFAULT_FLIP_CACHE_DIR,
    FlipAnalysis,
    analyze_audio_for_flip,
    detect_key_and_bar_roots,
    find_golden_loop_windows,
)
from sonaloom.audio_flip.rebuilder import (
    FlippedAssets,
    export_aligned_flip_wavs,
    transcribe_wav_to_clean_midi,
)
from sonaloom.bridge.backend import DawBackend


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


def build_flipped_beat_spec(
    analysis: FlipAnalysis,
    assets: FlippedAssets,
    *,
    title: str | None = None,
    mode: str = "hybrid",
    drum_style: str = "trap",
    bass_tail: str = "long",
) -> dict[str, Any]:
    """将源分离音频切片 + 清洗分轨 MIDI + 商业底盘打包为标准 40 小节 BeatSpec v1.0 JSON。

    - mode="hybrid"（推荐默认）：保留 AI 音频原味氛围切片（Hook 原味 + Verse 暗化），同时附上清洗后的可编辑 MIDI 轨供换音源/精修；
    - mode="midi_only"：纯 MIDI 工程化，仅使用 Basic Pitch 清洗后的和声 MIDI + 主旋律 MIDI + 鼓组 + 808。
    """
    bars = analysis.bars
    loop_beats = float(bars * 4.0)
    beat_title = title or f"SL_Flip_{analysis.title[:24]}"
    bass_preset = "operator_punchy_808_sub" if bass_tail == "punchy" else "operator_custom_808_sub"
    sat_preset = "808_yeat_grit" if drum_style == "rage" else "808_warm_clip"

    tracks: list[dict[str, Any]] = []
    patterns: dict[str, dict[str, Any]] = build_chassis_patterns(
        analysis.bar_roots, bars=bars, drum_style=drum_style, bass_tail=bass_tail
    )

    # 1. 音频切片轨（仅 hybrid 模式挂载，100% 保留 Suno / Lyria 顶级音色质感）
    if mode != "midi_only":
        tracks.append(
            {
                "id": "flip_audio_hook",
                "name": "SL_Flip_Audio_Hook",
                "instrument_uri": assets.hook_uri,
                "volume_db": -6.5,
                "panning": 0.0,
                "highpass_hz": 160.0,
                "effects": [
                    {
                        "uri": "catalog://fx/valhalla_vintage_verb",
                        "preset": "dark_tape_verb",
                        "params": {"Mix": 0.14},
                    }
                ],
            }
        )
        tracks.append(
            {
                "id": "flip_audio_verse",
                "name": "SL_Flip_Audio_Verse",
                "instrument_uri": assets.verse_uri,
                "volume_db": -8.0,
                "panning": 0.0,
                "highpass_hz": 170.0,
            }
        )
        patterns["trig_flip_loop"] = {
            "kind": "melodic",
            "bars": bars,
            "notes": [{"pitch": 60, "start": 0.0, "duration": round(loop_beats - 0.05, 3), "velocity": 112}],
            "modifiers": {"snap_to_scale": False},
        }
        patterns["trig_flip_4bar"] = {
            "kind": "melodic",
            "bars": 4,
            "notes": [{"pitch": 60, "start": 0.0, "duration": 15.95, "velocity": 108}],
            "modifiers": {"snap_to_scale": False},
        }

    # 2. 清洗版可编辑 MIDI 轨（和声底 + 高声部主旋律，随时可在 Live 11 拖换 Serum / Omnisphere / Keyscape）
    has_midi_chords = bool(assets.midi_chords_notes)
    has_midi_top = bool(assets.midi_topline_notes)
    if has_midi_chords:
        tracks.append(
            {
                "id": "flip_midi_chords",
                "name": "SL_Flip_MIDI_Chords",
                "instrument_uri": "catalog://synth/drift",
                "instrument_preset": "drift_dark_anchor_pad",
                "volume_db": -11.5 if mode == "midi_only" else -20.0,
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
                "volume_db": -6.5 if mode == "midi_only" else -16.5,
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

    # 3. 全新商业级 MIDI 鼓组 + 808 + 自动反向吸入过渡轨
    tracks.extend(
        [
            {
                "id": "drums",
                "name": "SL_Drums_Core",
                "instrument_uri": "catalog://drums/808_core_kit",
                "volume_db": -5.5,
                "panning": 0.0,
                "effects": [{"uri": "catalog://fx/drum_buss", "preset": "trap_drum_punch"}],
            },
            {
                "id": "bass808",
                "name": "SL_808_Sub",
                "instrument_uri": "catalog://synth/operator",
                "instrument_preset": bass_preset,
                "volume_db": -8.5,
                "panning": 0.0,
                "lowpass_hz": 650.0,
                "effects": [{"uri": "catalog://fx/saturator", "preset": sat_preset}],
            },
            {
                "id": "auto_riser",
                "name": "SL_FX_Smooth_Swell",
                "instrument_uri": "generated://audio",
                "volume_db": -2.0,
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

    # 4. 组装标准 40 小节工业减法编排矩阵
    intro_clips: dict[str, str] = {"auto_riser": "trig_riser_4bar"}
    hook_clips: dict[str, str] = {"drums": "drums_hook", "bass808": "bass808_hook"}
    verse_a_clips: dict[str, str] = {"drums": "drums_verse_a", "bass808": "bass808_verse"}
    verse_b_clips: dict[str, str] = {"drums": "drums_verse_b", "bass808": "bass808_hook"}
    bridge_clips: dict[str, str] = {"auto_riser": "trig_riser_4bar"}
    outro_clips: dict[str, str] = {}

    if mode != "midi_only":
        intro_clips["flip_audio_verse"] = "trig_flip_4bar"
        hook_clips["flip_audio_hook"] = "trig_flip_loop"
        verse_a_clips["flip_audio_verse"] = "trig_flip_loop"
        verse_b_clips["flip_audio_verse"] = "trig_flip_4bar"
        bridge_clips["flip_audio_verse"] = "trig_flip_4bar"
        outro_clips["flip_audio_hook"] = "trig_flip_4bar"

    if has_midi_chords:
        if mode == "midi_only":
            intro_clips["flip_midi_chords"] = "midi_chords_main"
            verse_a_clips["flip_midi_chords"] = "midi_chords_main"
            verse_b_clips["flip_midi_chords"] = "midi_chords_main"
            bridge_clips["flip_midi_chords"] = "midi_chords_main"
            outro_clips["flip_midi_chords"] = "midi_chords_main"
        hook_clips["flip_midi_chords"] = "midi_chords_main"

    if has_midi_top:
        hook_clips["flip_midi_top"] = "midi_top_main"
        if mode == "midi_only":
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
    mode: str = "hybrid",
) -> dict[str, Any]:
    """将 1–3 个 AI 音频重铸候选打包为 Co-Create Round 1（Scene 1/2/3 一键盲听选最炸的一段）。"""
    if not candidates:
        raise ValueError("Need at least 1 flip candidate to build Co-Create round.")
    first = candidates[0][0]
    option_keys = ("A", "B", "C")
    options: dict[str, Any] = {}

    for key, (ana, assets) in zip(option_keys, candidates[:3]):
        loop_beats = float(ana.bars * 4.0)
        tracks: list[dict[str, Any]] = []
        patterns: dict[str, dict[str, Any]] = {}
        clip_map: dict[str, str] = {}

        if mode != "midi_only":
            tracks.append(
                {
                    "id": "flip_audio",
                    "name": "SL_Flip_Hook",
                    "instrument_uri": assets.hook_uri,
                    "volume_db": -6.5,
                    "highpass_hz": 160.0,
                }
            )
            patterns["trig_loop"] = {
                "kind": "melodic",
                "bars": ana.bars,
                "notes": [{"pitch": 60, "start": 0.0, "duration": round(loop_beats - 0.05, 3), "velocity": 112}],
                "modifiers": {"snap_to_scale": False},
            }
            clip_map["flip_audio"] = "trig_loop"

        if assets.midi_topline_notes:
            tracks.append(
                {
                    "id": "flip_midi_top",
                    "name": "SL_Flip_MIDI_Top",
                    "instrument_uri": "catalog://keys/childhood_home_piano",
                    "volume_db": -6.5 if mode == "midi_only" else -16.5,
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

        if mode == "midi_only" and assets.midi_chords_notes:
            tracks.append(
                {
                    "id": "flip_midi_chords",
                    "name": "SL_Flip_MIDI_Chords",
                    "instrument_uri": "catalog://synth/drift",
                    "instrument_preset": "drift_dark_anchor_pad",
                    "volume_db": -11.5,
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
    mode: str = "hybrid",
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
    """Entry B 总调度：支持单曲直出 40 小节 BeatSpec，或单曲切 3 高光段 / 3 曲对比打包 Co-Create Round。"""
    if not audio_paths:
        raise ValueError("At least one audio file path is required.")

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
        windows = find_golden_loop_windows(
            other_mono, sr, bpm=base_ana.bpm, downbeat_sec=base_ana.downbeat_sec, bars=bars, count=3
        )
        for ws in windows:
            kr, sc, roots = detect_key_and_bar_roots(
                other_mono, bass_mono, sr, bpm=base_ana.bpm, start_sec=ws, bars=bars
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
            )
            candidates.append(
                _build_assets_for_analysis(
                    ana,
                    verse_mode=verse_mode,
                    skip_midi=skip_midi,
                    output_samples_dir=output_samples_dir,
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
                    verse_mode=verse_mode,
                    skip_midi=skip_midi,
                    output_samples_dir=output_samples_dir,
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
            "hook_wav": str(assets.hook_wav_path),
            "verse_wav": str(assets.verse_wav_path),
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
    verse_mode: str,
    skip_midi: bool,
    output_samples_dir: str | Path,
    daw: DawBackend | None,
) -> tuple[FlipAnalysis, FlippedAssets]:
    hook_wav, hook_uri, verse_wav, verse_uri = export_aligned_flip_wavs(
        ana.other_stem_path,
        title=ana.title,
        bpm=ana.bpm,
        start_sec=ana.window_start_sec,
        bars=ana.bars,
        verse_mode=verse_mode,
        output_dir=output_samples_dir,
        daw=daw,
    )
    if skip_midi:
        chords_n, top_n, full_n = (), (), ()
    else:
        chords_n, top_n, full_n = transcribe_wav_to_clean_midi(hook_wav, bpm=ana.bpm, bars=ana.bars)
    return (
        ana,
        FlippedAssets(
            hook_wav_path=hook_wav,
            hook_uri=hook_uri,
            verse_wav_path=verse_wav,
            verse_uri=verse_uri,
            midi_chords_notes=chords_n,
            midi_topline_notes=top_n,
            midi_full_notes=full_n,
        ),
    )
