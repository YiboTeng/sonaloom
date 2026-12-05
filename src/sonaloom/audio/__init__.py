"""本地音频魔法模块：反向混响吸入 Riser、和弦倒放重排（Reverse-Chop）、HalfTime 半速暗化与模拟合成器干声渲染。"""

from sonaloom.audio.transforms import (
    DEFAULT_USER_LIBRARY_SAMPLES_DIR,
    USER_LIBRARY_SUBFOLDER,
    generate_track_audio_wav,
    make_halftime,
    make_reverse_chop,
    make_reverse_swell,
    prepare_generated_audio_assets,
    render_analog_chord_stem,
)

__all__ = [
    "DEFAULT_USER_LIBRARY_SAMPLES_DIR",
    "USER_LIBRARY_SUBFOLDER",
    "generate_track_audio_wav",
    "make_halftime",
    "make_reverse_chop",
    "make_reverse_swell",
    "prepare_generated_audio_assets",
    "render_analog_chord_stem",
]
