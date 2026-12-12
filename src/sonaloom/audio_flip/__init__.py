"""Entry B 音频智能重铸与 MIDI 工程化模块（Suno / Lyria / 任意 AI 音频 -> Live 11 可控分轨工程）。"""

from sonaloom.audio_flip.analyzer import (
    DEFAULT_FLIP_CACHE_DIR,
    FlipAnalysis,
    analyze_audio_for_flip,
    detect_bpm_and_downbeat,
    detect_key_and_bar_roots,
    find_golden_loop_windows,
    measure_stem_mix_ratios,
    separate_stems_demucs,
)
from sonaloom.audio_flip.rebuilder import (
    FlippedAssets,
    build_music_model_prompts,
    clean_transcribed_note_events,
    export_midi_source_window,
    export_reference_audio_wav,
    export_reference_stem_wavs,
    transcribe_wav_to_clean_midi,
)
from sonaloom.audio_flip.workflow import (
    build_chassis_patterns,
    build_flip_cocreate_round,
    build_flipped_beat_spec,
    calibrate_flipped_mix_in_daw,
    compute_proportional_mix_plan,
    flip_audio_files,
)

__all__ = [
    "DEFAULT_FLIP_CACHE_DIR",
    "FlipAnalysis",
    "FlippedAssets",
    "analyze_audio_for_flip",
    "build_chassis_patterns",
    "build_flip_cocreate_round",
    "build_flipped_beat_spec",
    "build_music_model_prompts",
    "calibrate_flipped_mix_in_daw",
    "clean_transcribed_note_events",
    "compute_proportional_mix_plan",
    "detect_bpm_and_downbeat",
    "detect_key_and_bar_roots",
    "export_midi_source_window",
    "export_reference_audio_wav",
    "export_reference_stem_wavs",
    "find_golden_loop_windows",
    "flip_audio_files",
    "measure_stem_mix_ratios",
    "separate_stems_demucs",
    "transcribe_wav_to_clean_midi",
]
