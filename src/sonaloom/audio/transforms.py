"""确定性 Python 音频重采样与前卫纹理引擎（纯 numpy/scipy/soundfile，零外部二进制依赖）。"""

from __future__ import annotations

from dataclasses import replace
import math
from pathlib import Path
import re
import time
from typing import Sequence

import numpy as np
from scipy.signal import butter, sosfilt
import soundfile as sf

from sonaloom.bridge.backend import DawBackend
from sonaloom.bridge.models import MidiNote
from sonaloom.music.chords import compile_chord_pattern
from sonaloom.music.theory import voice_chord
from sonaloom.spec.models import AudioGenSpec, BeatSpec, ChordPattern, TrackSpec

USER_LIBRARY_SUBFOLDER = "SonaLoom"
DEFAULT_USER_LIBRARY_SAMPLES_DIR = (
    Path.home() / "Music" / "Ableton" / "User Library" / "Samples" / USER_LIBRARY_SUBFOLDER
)
DEFAULT_SR = 44100


def _midi_to_hz(midi_pitch: int) -> float:
    return 440.0 * (2.0 ** ((midi_pitch - 69) / 12.0))


def _normalize_peak(audio: np.ndarray, target_db: float = -1.0) -> np.ndarray:
    """将立体声音频归一化至安全峰值（默认 -1.0 dBFS），防止 Simpler 削波。"""
    peak = float(np.max(np.abs(audio)))
    if peak < 1e-9:
        return audio.astype(np.float32)
    gain = (10.0 ** (target_db / 20.0)) / peak
    return (audio * gain).astype(np.float32)


def _apply_stereo_reverb(
    audio: np.ndarray,
    sr: int,
    *,
    wet: float = 0.45,
    decay: float = 0.78,
) -> np.ndarray:
    """轻量多抽头立体声算法混响（无额外依赖，专为反向吸入与太空和弦纹理调优）。"""
    if wet <= 0.0:
        return audio
    n_samples = audio.shape[0]
    wet_buf = np.zeros_like(audio, dtype=np.float64)
    # 互质毫秒级左右非对称延迟抽头，自然拉开立体声扩散感
    taps_l = (29, 47, 73, 109, 163, 241, 359, 521)
    taps_r = (31, 53, 79, 113, 173, 257, 379, 547)
    for idx, (ms_l, ms_r) in enumerate(zip(taps_l, taps_r)):
        amp = (decay ** (idx + 1)) * 0.42
        dl = int(sr * ms_l / 1000.0)
        dr = int(sr * ms_r / 1000.0)
        if dl < n_samples:
            wet_buf[dl:, 0] += audio[: n_samples - dl, 0] * amp
            wet_buf[dl:, 1] += audio[: n_samples - dl, 0] * (amp * 0.35)
        if dr < n_samples:
            wet_buf[dr:, 1] += audio[: n_samples - dr, 1] * amp
            wet_buf[dr:, 0] += audio[: n_samples - dr, 1] * (amp * 0.35)

    # 二阶阻尼滤镜柔化混响尾音（低切 160 Hz 防糊、高切 5500 Hz 复古暗暖）
    sos_hp = butter(2, 160.0 / (sr * 0.5), btype="high", output="sos")
    sos_lp = butter(2, 5500.0 / (sr * 0.5), btype="low", output="sos")
    for ch in range(2):
        wet_buf[:, ch] = sosfilt(sos_lp, sosfilt(sos_hp, wet_buf[:, ch]))

    return (1.0 - wet) * audio + wet * wet_buf


def _soft_saturate(audio: np.ndarray, drive: float = 1.6) -> np.ndarray:
    """模拟磁带软饱和（tanh 曲线），为合成器干声注入温暖二次/三次谐波。"""
    return np.tanh(audio * drive) / math.tanh(drive)


def render_analog_chord_stem(
    notes: Sequence[MidiNote],
    *,
    bpm: float,
    total_beats: float,
    sr: int = DEFAULT_SR,
    lowpass_hz: float = 2800.0,
    reverb_wet: float = 0.38,
    tape_wow: float = 0.0025,
) -> np.ndarray:
    """用 5 声部失谐模拟合成器（Juno/Prophet 风格）将和弦 MIDI 渲染为立体声 WAV 数组。"""
    sec_per_beat = 60.0 / bpm
    n_samples = max(1, int(round(total_beats * sec_per_beat * sr)))
    buf = np.zeros((n_samples, 2), dtype=np.float64)

    # 5 声部左右对称失谐（cents）与声像分布，制造宽阔模拟合唱感
    detune_cents = (-11.0, -4.5, 0.0, 4.5, 11.0)
    pan_left = (0.85, 0.65, 0.50, 0.35, 0.15)
    t_global = np.arange(n_samples, dtype=np.float64) / sr
    # 模拟磁带缓慢音高漂移（Wow/Flutter）
    wow_mod = 1.0 + tape_wow * np.sin(2.0 * math.pi * 0.55 * t_global)

    for note in notes:
        start_idx = int(round(note.start_time * sec_per_beat * sr))
        dur_samples = int(round((note.duration + 0.18) * sec_per_beat * sr))
        if start_idx >= n_samples or dur_samples <= 16:
            continue
        end_idx = min(n_samples, start_idx + dur_samples)
        length = end_idx - start_idx
        t = np.arange(length, dtype=np.float64) / sr

        # 柔和模拟包络（软起音 + 自然释放，消灭咔哒声）
        attack = min(length // 3, max(16, int(0.035 * sr)))
        release = min(length // 2, max(16, int(0.14 * sr)))
        env = np.ones(length, dtype=np.float64)
        env[:attack] = np.linspace(0.0, 1.0, attack)
        env[-release:] *= np.linspace(1.0, 0.0, release)

        base_hz = _midi_to_hz(note.pitch)
        vel_gain = (note.velocity / 127.0) * 0.16
        wow_slice = wow_mod[start_idx:end_idx]

        for cents, pl in zip(detune_cents, pan_left):
            freq = base_hz * (2.0 ** (cents / 1200.0))
            phase = 2.0 * math.pi * freq * np.cumsum(wow_slice) / sr
            # 温暖模拟波形：锯齿谐波叠加（1~5 次谐波自然衰减）防数字混叠
            wave = (
                np.sin(phase)
                + 0.48 * np.sin(2.0 * phase)
                + 0.26 * np.sin(3.0 * phase)
                + 0.14 * np.sin(4.0 * phase)
                + 0.07 * np.sin(5.0 * phase)
            ) * env * vel_gain
            buf[start_idx:end_idx, 0] += wave * pl
            buf[start_idx:end_idx, 1] += wave * (1.0 - pl)

    # 温暖模拟低通 + 高通清理（140 Hz 低切留出 808 空间）+ 软饱和 + 立体声混响
    sos_hp = butter(2, 140.0 / (sr * 0.5), btype="high", output="sos")
    sos_lp = butter(4, min(lowpass_hz, sr * 0.45) / (sr * 0.5), btype="low", output="sos")
    for ch in range(2):
        buf[:, ch] = sosfilt(sos_lp, sosfilt(sos_hp, buf[:, ch]))
    buf = _soft_saturate(buf, drive=1.55)
    buf = _apply_stereo_reverb(buf, sr, wet=reverb_wet, decay=0.80)
    return _normalize_peak(buf, target_db=-1.5)


def make_reverse_swell(
    pitches: Sequence[int],
    *,
    bpm: float,
    bars: int = 2,
    sr: int = DEFAULT_SR,
    pump_beats: float = 0.0,
) -> np.ndarray:
    """生成精确对齐拍点的反向混响吸入 Riser（峰值精准落于最后一拍，直接撞进副歌 Drop）。"""
    total_beats = bars * 4.0
    sec_per_beat = 60.0 / bpm
    n_samples = max(1, int(round(total_beats * sec_per_beat * sr)))

    # 1. 在开头敲击一个高能和弦脉冲 + 空气噪声瞬态，再经重度长混响拉出宽阔尾音
    hit_dur_beats = min(1.0, total_beats * 0.25)
    notes = [MidiNote(pitch=p, start_time=0.0, duration=hit_dur_beats, velocity=115) for p in pitches]
    stem = render_analog_chord_stem(
        notes,
        bpm=bpm,
        total_beats=total_beats,
        sr=sr,
        lowpass_hz=6200.0,
        reverb_wet=0.72,
        tape_wow=0.003,
    ).astype(np.float64)

    # 叠入少量滤波白噪声呼吸感（模拟反向吊镲/空气吸入）
    rng = np.random.default_rng(seed=sum(pitches) + bars * 17)
    noise = rng.standard_normal((n_samples, 2))
    sos_bp = butter(2, [900.0 / (sr * 0.5), 7500.0 / (sr * 0.5)], btype="band", output="sos")
    for ch in range(2):
        noise[:, ch] = sosfilt(sos_bp, noise[:, ch])
    t_norm = np.linspace(0.0, 1.0, n_samples)[:, None]
    # 先正向衰减，倒放后即变成指数级加速吸入曲线！
    forward = stem * ((1.0 - t_norm) ** 1.4) + noise * 0.09 * ((1.0 - t_norm) ** 2.6)

    # 2. 整体倒放，使尾音平滑渐强并在末尾瞬间拉满撞入 Drop
    reversed_audio = forward[::-1].copy()

    # 可选节拍泵吸包络（类似 PHANTOM + OneKnob Pumper 进阶吸入感）
    if pump_beats > 0.0:
        beat_pos = (np.arange(n_samples, dtype=np.float64) / sr) / sec_per_beat
        phase = (beat_pos % pump_beats) / pump_beats
        pump_env = 0.28 + 0.72 * (phase**0.65)
        reversed_audio *= pump_env[:, None]

    # 末尾 8ms 极短防爆音淡出，开头 40ms 平滑淡入
    fade_in = min(n_samples // 4, int(0.04 * sr))
    fade_out = min(n_samples // 8, int(0.008 * sr))
    reversed_audio[:fade_in] *= np.linspace(0.0, 1.0, fade_in)[:, None]
    reversed_audio[-fade_out:] *= np.linspace(1.0, 0.0, fade_out)[:, None]
    return _normalize_peak(reversed_audio, target_db=-1.0)


def make_reverse_chop(
    audio: np.ndarray,
    *,
    sr: int = DEFAULT_SR,
    bpm: float,
    chop_beats: float = 4.0,
    crossfade_ms: float = 18.0,
) -> np.ndarray:
    """和弦倒放重排（Reverse-Chop）：整轨倒放后按小节切开并恢复原始和弦进行顺序。"""
    n_samples = audio.shape[0]
    chop_samples = max(64, int(round(chop_beats * (60.0 / bpm) * sr)))
    n_chunks = max(1, int(round(n_samples / chop_samples)))

    # 每个切片单独倒放并保持原来的时间顺序（等价于整轨倒放后再把切片倒序排回 1→2→3→4）
    out = np.zeros_like(audio, dtype=np.float64)
    xfade = min(chop_samples // 6, max(16, int(sr * crossfade_ms / 1000.0)))
    fade_in = np.linspace(0.0, 1.0, xfade)[:, None]
    fade_out = np.linspace(1.0, 0.0, xfade)[:, None]

    for idx in range(n_chunks):
        s0 = idx * chop_samples
        s1 = min(n_samples, (idx + 1) * chop_samples)
        if s1 - s0 <= 2 * xfade:
            out[s0:s1] = audio[s0:s1][::-1]
            continue
        chunk = audio[s0:s1][::-1].copy()
        chunk[:xfade] *= fade_in
        chunk[-xfade:] *= fade_out
        out[s0:s1] = chunk

    return _normalize_peak(out, target_db=-1.5)


def make_halftime(
    audio: np.ndarray,
    *,
    sr: int = DEFAULT_SR,
    lowpass_hz: float = 2600.0,
) -> np.ndarray:
    """HalfTime 半速降八度暗化（Metro Boomin / Future 招牌）：2x 减速 + 降 12 半音 + 温暖低通。"""
    n_samples = audio.shape[0]
    half_len = max(2, n_samples // 2)
    src = audio[:half_len].astype(np.float64)

    # 通过 2x 线性重采样实现精确的半速（0.5x 速度同时音高严格降低 12 半音 = 1 个八度）
    x_old = np.arange(half_len, dtype=np.float64)
    x_new = np.linspace(0.0, half_len - 1, n_samples)
    stretched = np.zeros((n_samples, 2), dtype=np.float64)
    for ch in range(2):
        stretched[:, ch] = np.interp(x_new, x_old, src[:, ch])

    sos_hp = butter(2, 130.0 / (sr * 0.5), btype="high", output="sos")
    sos_lp = butter(4, min(lowpass_hz, sr * 0.45) / (sr * 0.5), btype="low", output="sos")
    for ch in range(2):
        stretched[:, ch] = sosfilt(sos_lp, sosfilt(sos_hp, stretched[:, ch]))

    fade = min(n_samples // 16, int(0.015 * sr))
    stretched[:fade] *= np.linspace(0.0, 1.0, fade)[:, None]
    stretched[-fade:] *= np.linspace(1.0, 0.0, fade)[:, None]
    return _normalize_peak(stretched, target_db=-1.5)


def _slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_") or "audio"


def generate_track_audio_wav(
    spec: BeatSpec,
    track: TrackSpec,
    *,
    output_dir: str | Path = DEFAULT_USER_LIBRARY_SAMPLES_DIR,
    sr: int = DEFAULT_SR,
) -> Path:
    """根据 TrackSpec.audio_gen 声明离线生成立体声 WAV（供 Live 11 Simpler 自动加载）。"""
    gen: AudioGenSpec = track.audio_gen  # type: ignore[assignment]
    out_root = Path(output_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    filename = f"{_slugify(spec.title)}_{_slugify(track.id)}_{_slugify(gen.kind)}.wav"
    wav_path = out_root / filename

    if gen.kind == "reverse_swell":
        symbol = gen.chord or f"{spec.key_root}m9"
        pitches = voice_chord(symbol, base_octave=3, voicing="open_wide")
        audio = make_reverse_swell(
            pitches,
            bpm=spec.bpm,
            bars=gen.bars,
            sr=sr,
            pump_beats=gen.pump_beats,
        )
    else:
        if not gen.source_pattern or gen.source_pattern not in spec.patterns:
            raise ValueError(f"audio_gen '{gen.kind}' requires valid source_pattern in BeatSpec.patterns")
        src_pat = spec.patterns[gen.source_pattern]
        if not isinstance(src_pat, ChordPattern):
            raise ValueError(f"source_pattern '{gen.source_pattern}' must be a ChordPattern")
        chord_notes = compile_chord_pattern(src_pat)
        total_beats = src_pat.bars * 4.0
        stem = render_analog_chord_stem(
            chord_notes,
            bpm=spec.bpm,
            total_beats=total_beats,
            sr=sr,
            lowpass_hz=gen.lowpass_hz,
            reverb_wet=gen.reverb_wet,
            tape_wow=0.0035 if gen.kind == "lofi_chords" else 0.0022,
        )
        if gen.kind == "reverse_chop_chords":
            audio = make_reverse_chop(stem, sr=sr, bpm=spec.bpm, chop_beats=gen.chop_beats)
        elif gen.kind == "halftime_chords":
            audio = make_halftime(stem, sr=sr, lowpass_hz=gen.lowpass_hz)
        elif gen.kind == "lofi_chords":
            audio = stem
        else:
            raise ValueError(f"Unsupported audio_gen kind: {gen.kind}")

    sf.write(str(wav_path), audio, sr, subtype="PCM_24")
    return wav_path


def _wait_for_user_library_uri(daw: DawBackend, filename: str, timeout_sec: float = 3.0) -> str:
    """等待 Live 11 浏览器索引新生成的 User Library WAV 并返回精确可加载 URI。"""
    browser_path = f"user_library/Samples/{USER_LIBRARY_SUBFOLDER}"
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        for item in daw.list_browser_items(browser_path):
            if item.name == filename and item.is_loadable:
                return item.uri
        time.sleep(0.25)
    return f"query:UserLibrary#Samples:{USER_LIBRARY_SUBFOLDER}:{filename}"


def prepare_generated_audio_assets(
    spec: BeatSpec,
    daw: DawBackend | None = None,
    *,
    output_dir: str | Path = DEFAULT_USER_LIBRARY_SAMPLES_DIR,
) -> BeatSpec:
    """为所有声明 audio_gen 的轨道生成 24-bit WAV 并自动映射为 Live 11 Simpler 可加载 URI。"""
    updated_tracks: list[TrackSpec] = []
    for track in spec.tracks:
        if track.audio_gen is None:
            updated_tracks.append(track)
            continue
        wav_path = generate_track_audio_wav(spec, track, output_dir=output_dir)
        uri = (
            _wait_for_user_library_uri(daw, wav_path.name)
            if daw is not None
            else f"query:UserLibrary#Samples:{USER_LIBRARY_SUBFOLDER}:{wav_path.name}"
        )
        updated_tracks.append(replace(track, instrument_uri=uri))
    return replace(spec, tracks=tuple(updated_tracks))
