"""音频重铸与 MIDI 工程化引擎：精确对网格切片、Verse 暗化/半速派生、Basic Pitch 清洗分轨 MIDI 与 Prompt 生成。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import Any

import numpy as np
from scipy.signal import butter, sosfilt
import soundfile as sf

from sonaloom.audio.transforms import (
    DEFAULT_USER_LIBRARY_SAMPLES_DIR,
    USER_LIBRARY_SUBFOLDER,
    _normalize_peak,
    _wait_for_user_library_uri,
)
from sonaloom.bridge.backend import DawBackend


@dataclass(frozen=True)
class FlippedAssets:
    """对黄金循环窗完成清洗分轨 MIDI 工程化与可选分轨原曲静音参考轨切片后的交付物。"""

    midi_chords_notes: tuple[dict[str, Any], ...]
    midi_topline_notes: tuple[dict[str, Any], ...]
    midi_full_notes: tuple[dict[str, Any], ...]
    ref_wav_path: Path | None = None
    ref_uri: str | None = None
    ref_stem_wavs: dict[str, Path] = field(default_factory=dict)
    ref_stem_uris: dict[str, str] = field(default_factory=dict)
    midi_source_wav_path: Path | None = None


def _slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:36] or "flip"


def _load_stereo_window(audio_path: Path, start_sec: float, duration_sec: float) -> tuple[np.ndarray, int]:
    """从任意格式音频文件（wav/mp3/flac）读取精确时长的立体声片段，自动补零并加 6ms 防爆音微淡入淡出。"""
    if audio_path.suffix.lower() in {".wav", ".flac", ".aiff", ".aif"}:
        data, sr = sf.read(str(audio_path), dtype="float64", always_2d=True)
        if data.shape[1] == 1:
            data = np.repeat(data, 2, axis=1)
        elif data.shape[1] > 2:
            data = data[:, :2]
        n_target = max(128, int(round(duration_sec * sr)))
        s0 = max(0, int(round(start_sec * sr)))
        s1 = min(data.shape[0], s0 + n_target)
        out = np.zeros((n_target, 2), dtype=np.float64)
        if s1 > s0:
            out[: s1 - s0] = data[s0:s1]
    else:
        import librosa

        sr = 44100
        y, _ = librosa.load(str(audio_path), sr=sr, mono=False, offset=max(0.0, start_sec), duration=duration_sec)
        if y.ndim == 1:
            y = np.stack([y, y], axis=0)
        data = y.T.astype(np.float64)
        n_target = max(128, int(round(duration_sec * sr)))
        out = np.zeros((n_target, 2), dtype=np.float64)
        copy_n = min(n_target, data.shape[0])
        if copy_n > 0:
            out[:copy_n] = data[:copy_n, :2]

    fade = min(n_target // 16, max(16, int(0.006 * sr)))
    out[:fade] *= np.linspace(0.0, 1.0, fade)[:, None]
    out[-fade:] *= np.linspace(1.0, 0.0, fade)[:, None]
    return out, int(sr)


def export_midi_source_window(
    other_wav_path: str | Path,
    *,
    title: str,
    bpm: float,
    start_sec: float,
    bars: int,
    temp_dir: str | Path = Path("/tmp/sonaloom_flip/midi_src"),
) -> Path:
    """将纯净乐器干声按整拍裁剪到临时目录（仅用于 Basic Pitch 扒谱，不进入 Live 11 采样库）。"""
    loop_sec = bars * 4.0 * (60.0 / bpm)
    raw_win, sr = _load_stereo_window(Path(other_wav_path), start_sec, loop_sec)
    sos_hp = butter(2, 110.0 / (sr * 0.5), btype="high", output="sos")
    cleaned = np.zeros_like(raw_win, dtype=np.float64)
    for ch in range(2):
        cleaned[:, ch] = sosfilt(sos_hp, raw_win[:, ch])
    cleaned = _normalize_peak(cleaned, target_db=-1.5)

    out_dir = Path(temp_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    slug = _slugify(title)
    tag = f"{int(round(start_sec))}s_{bars}bar"
    out_path = out_dir / f"midi_src_{slug}_{tag}.wav"
    sf.write(str(out_path), cleaned, sr, subtype="PCM_24")
    return out_path


def export_reference_audio_wav(
    source_audio_path: str | Path,
    *,
    title: str,
    bpm: float,
    start_sec: float,
    bars: int,
    output_dir: str | Path = DEFAULT_USER_LIBRARY_SAMPLES_DIR,
    daw: DawBackend | None = None,
) -> tuple[Path, str]:
    """导出与工程严格对拍的原曲参考音频 WAV（无染色，仅作默认静音 A/B 对照轨，不参与混音）。"""
    loop_sec = bars * 4.0 * (60.0 / bpm)
    ref_win, sr = _load_stereo_window(Path(source_audio_path), start_sec, loop_sec)
    ref_audio = _normalize_peak(ref_win, target_db=-1.5)

    out_root = Path(output_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    slug = _slugify(title)
    tag = f"{int(round(start_sec))}s_{bars}bar"
    ref_path = out_root / f"ref_{slug}_{tag}.wav"
    sf.write(str(ref_path), ref_audio, sr, subtype="PCM_24")

    if daw is not None:
        ref_uri = _wait_for_user_library_uri(daw, ref_path.name)
    else:
        ref_uri = f"query:UserLibrary#Samples:{USER_LIBRARY_SUBFOLDER}:{ref_path.name}"
    return ref_path, ref_uri


def export_reference_stem_wavs(
    stem_paths: dict[str, Path],
    *,
    title: str,
    bpm: float,
    start_sec: float,
    bars: int,
    output_dir: str | Path = DEFAULT_USER_LIBRARY_SAMPLES_DIR,
    daw: DawBackend | None = None,
    min_active_rms: float = 0.002,
) -> tuple[dict[str, Path], dict[str, str]]:
    """导出严格对拍的分轨原曲参考 WAV（other / drums / bass / vocals，自动过滤无声轨并共用同一安全增益以保持原曲混音比例）。"""
    loop_sec = bars * 4.0 * (60.0 / bpm)
    loaded: dict[str, tuple[np.ndarray, int]] = {}
    for stem_name, path in stem_paths.items():
        if not path.exists():
            continue
        win, sr = _load_stereo_window(path, start_sec, loop_sec)
        rms = float(np.sqrt(np.mean(win * win)))
        if rms >= min_active_rms:
            loaded[stem_name] = (win, sr)

    if not loaded:
        return {}, {}

    # 计算所有非静音参考干声叠加后的统一安全增益（目标峰值 -1.5 dB），确保同时取消静音即可无削波还原原曲平衡
    max_len = max(w.shape[0] for w, _ in loaded.values())
    mix_sum = np.zeros((max_len, 2), dtype=np.float64)
    max_individual = 0.0
    for win, _ in loaded.values():
        mix_sum[: win.shape[0]] += win
        max_individual = max(max_individual, float(np.max(np.abs(win))))
    ref_peak = max(max_individual, float(np.max(np.abs(mix_sum))), 1e-9)
    shared_gain = (10.0 ** (-1.5 / 20.0)) / ref_peak

    out_root = Path(output_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    slug = _slugify(title)
    tag = f"{int(round(start_sec))}s_{bars}bar"

    wav_map: dict[str, Path] = {}
    uri_map: dict[str, str] = {}
    for stem_name, (win, sr) in loaded.items():
        scaled = np.clip(win * shared_gain, -0.99, 0.99)
        out_path = out_root / f"ref_{slug}_{tag}_{_slugify(stem_name)}.wav"
        sf.write(str(out_path), scaled, sr, subtype="PCM_24")
        wav_map[stem_name] = out_path
        if daw is not None:
            uri_map[stem_name] = _wait_for_user_library_uri(daw, out_path.name)
        else:
            uri_map[stem_name] = f"query:UserLibrary#Samples:{USER_LIBRARY_SUBFOLDER}:{out_path.name}"

    return wav_map, uri_map


def clean_transcribed_note_events(
    raw_events: list[tuple[float, float, int, float]],
    *,
    bpm: float,
    bars: int,
    grid_div: int = 4,
    min_dur_beats: float = 0.20,
    min_amp: float = 0.36,
    split_pitch: int | None = None,
) -> tuple[tuple[dict[str, Any], ...], tuple[dict[str, Any], ...], tuple[dict[str, Any], ...]]:
    """清洗音频转 MIDI 原始事件：网格量化、去极短毛刺、同音高重叠加固去重，并智能分轨为和声底 + 高声部主旋律。

    raw_events 元素格式: (start_sec, end_sec, midi_pitch, amplitude_0_1)
    """
    beat_sec = 60.0 / bpm
    total_beats = float(bars * 4.0)
    cleaned: list[dict[str, Any]] = []

    for s_sec, e_sec, pitch, amp in raw_events:
        if amp < min_amp:
            continue
        sb = s_sec / beat_sec
        db = (e_sec - s_sec) / beat_sec
        if sb < -0.15 or sb >= total_beats - 0.05 or db < min_dur_beats:
            continue
        q_start = max(0.0, round(sb * grid_div) / float(grid_div))
        if q_start >= total_beats - 0.05:
            continue
        q_dur = max(1.0 / grid_div, round(db * grid_div) / float(grid_div))
        q_dur = min(q_dur, round(total_beats - q_start - 0.02, 3))
        if q_dur <= 0.05:
            continue
        vel = max(55, min(118, int(round(62 + amp * 58))))
        cleaned.append(
            {
                "pitch": max(36, min(96, int(pitch))),
                "start": round(q_start, 3),
                "duration": round(q_dur, 3),
                "velocity": vel,
            }
        )

    # 去重同一拍点同一音高的重叠碎音（保留最长/最强那条）
    dedup: dict[tuple[float, int], dict[str, Any]] = {}
    for note in cleaned:
        key = (note["start"], note["pitch"])
        prev = dedup.get(key)
        if prev is None or note["duration"] > prev["duration"]:
            dedup[key] = note
    full_notes = sorted(dedup.values(), key=lambda n: (n["start"], n["pitch"]))
    if not full_notes:
        return (), (), ()

    # 智能分轨阈值：若未指定则取音高中位数（钳制在 C4=60..G4=67 之间），把和声底与主旋律拆成两条可独立换音色的 MIDI 轨
    if split_pitch is None:
        med = int(round(float(np.median([n["pitch"] for n in full_notes]))))
        split_pitch = max(58, min(69, med))

    chords_notes = tuple(n for n in full_notes if n["pitch"] < split_pitch)
    topline_notes = tuple(n for n in full_notes if n["pitch"] >= split_pitch)
    # 若全曲都在高音区导致 chords 为空，把全量给 topline，不硬拆空轨
    if not topline_notes:
        topline_notes = tuple(full_notes)
        chords_notes = ()
    return chords_notes, topline_notes, tuple(full_notes)


def transcribe_wav_to_clean_midi(
    wav_path: str | Path,
    *,
    bpm: float,
    bars: int,
    grid_div: int = 4,
    min_dur_beats: float = 0.20,
    min_amp: float = 0.36,
) -> tuple[tuple[dict[str, Any], ...], tuple[dict[str, Any], ...], tuple[dict[str, Any], ...]]:
    """调用 Spotify Basic Pitch ONNX 对精准对网格的 Hook WAV 做复调转 MIDI 并自动分轨清洗。"""
    from basic_pitch import ICASSP_2022_MODEL_PATH
    from basic_pitch.inference import predict

    _, _, note_events = predict(
        str(wav_path),
        model_or_model_path=ICASSP_2022_MODEL_PATH,
        onset_threshold=0.50,
        frame_threshold=0.34,
        minimum_note_length=65.0,
        minimum_frequency=95.0,
        maximum_frequency=2800.0,
    )
    raw = [(float(s), float(e), int(p), float(a)) for s, e, p, a, _ in note_events]
    return clean_transcribed_note_events(
        raw, bpm=bpm, bars=bars, grid_div=grid_div, min_dur_beats=min_dur_beats, min_amp=min_amp
    )


def _translate_mood_zh(mood: str) -> str:
    """将常见英文氛围关键词映射为自然中文，用于自动生成提示词中文翻译。"""
    vocab = {
        "dark": "暗黑",
        "melancholic": "忧郁",
        "cinematic": "电影感",
        "nocturnal": "暗夜感",
        "hypnotic": "催眠感",
        "psychedelic": "迷幻",
        "futuristic": "未来主义",
        "aggressive": "凌厉凶狠",
        "moody": "阴郁深沉",
        "sad": "悲伤",
        "eerie": "诡谲",
        "spacey": "太空迷离",
        "emotional": "情绪浓郁",
        "sinister": "阴冷危险",
        "dreamy": "梦幻",
    }
    tokens = [w.strip(",. ") for w in mood.split() if w.strip(",. ")]
    translated: list[str] = []
    for tok in tokens:
        zh = vocab.get(tok.lower(), tok)
        if zh not in translated:
            translated.append(zh)
    return "、".join(translated) or mood


def build_music_model_prompts(
    style: str = "dark_synth_trap",
    *,
    bpm: int = 128,
    key_root: str = "F#",
    scale: str = "minor",
    mood: str = "dark melancholic cinematic",
) -> dict[str, str]:
    """为无 API 的用户生成即拷即用的 Suno / Lyria 纯伴奏专业 Prompt（小调优先、防人声干扰，并强制附带中文翻译）。"""
    style_presets = {
        "dark_synth_trap": (
            "dark atmospheric synth trap, Don Toliver and Metro Boomin vibe, lush analog minor pads, haunting emotional synth melody",
            "暗黑氛围合成器 Trap（Don Toliver 与 Metro Boomin 质感）、丰满的模拟小调 Pad、萦绕且富有情绪张力的合成器主旋律",
        ),
        "rage_synth_trap": (
            "futuristic rage synth trap, Yeat and F1lthy energy, detuned supersaws, hypnotic dark minor synth riff",
            "未来主义 Rage 合成器 Trap（Yeat 与 F1lthy 能量感）、失谐暗黑 Supersaw 和弦、催眠感小调合成器 Riff",
        ),
        "dark_trap": (
            "sinister dark trap instrumental, Metro Boomin and 21 Savage vibe, haunted vintage piano, eerie bell motif, minimal dark tension",
            "阴冷暗黑 Trap 伴奏（Metro Boomin 与 21 Savage 质感）、幽灵复古钢琴、诡谲钟琴动机、极简暗黑张力",
        ),
        "spacey_melodic_trap": (
            "psychedelic spacey trap instrumental, Travis Scott and Mike Dean vibe, wide reverb synths, soaring weeping analog lead",
            "迷幻太空感 Trap 伴奏（Travis Scott 与 Mike Dean 质感）、宽广混响合成器、高亢泣诉的模拟 Lead",
        ),
    }
    style_hint, style_hint_zh = style_presets.get(style, (style, style))
    scale_zh = {"minor": "小调", "major": "大调", "phrygian": "弗里吉亚暗黑调式", "harmonic_minor": "和声小调"}.get(
        scale.lower(), scale
    )
    mood_zh = _translate_mood_zh(mood)

    suno_prompt = (
        f"Instrumental only, no vocals, no rap, {bpm} BPM, {key_root} {scale}, "
        f"{mood}, {style_hint}, clean memorable melodic hook, wide stereo depth, studio quality"
    )
    suno_prompt_zh = (
        f"仅纯伴奏，无人声，无说唱，速度 {bpm} BPM，{key_root} {scale_zh}，{mood_zh}氛围，"
        f"{style_hint_zh}，干净且极具记忆点的旋律 Hook，宽广立体声纵深，录音室母带质感。"
    )
    lyria_prompt = (
        f"{mood}, {style_hint} in {key_root} {scale} at {bpm} BPM, "
        f"pure instrumental melody and chords focus, minimal drums, high-end analog synth texture, no singing"
    )
    lyria_prompt_zh = (
        f"{mood_zh}氛围的{style_hint_zh}，{key_root} {scale_zh}、速度 {bpm} BPM，"
        f"聚焦纯器乐旋律与和声走向，极简鼓组，高端模拟合成器音色质感，无演唱人声。"
    )
    no_drums_prompt = (
        f"Instrumental synth melody loop only, no drums, no percussion, no 808, no vocals, "
        f"{bpm} BPM, {key_root} {scale}, {mood}, {style_hint}, clean harmonic separation, studio quality"
    )
    no_drums_prompt_zh = (
        f"仅纯合成器旋律循环，无鼓组、无打击乐、无 808、无人声，速度 {bpm} BPM，{key_root} {scale_zh}，"
        f"{mood_zh}氛围，{style_hint_zh}，清晰的和声层次分离度（最适合高精度转 MIDI），录音室质感。"
    )
    return {
        "suno_instrumental_prompt": suno_prompt,
        "suno_instrumental_prompt_zh": suno_prompt_zh,
        "suno_exclude_styles": "vocals, singing, rap, choir, speech",
        "lyria_prompt": lyria_prompt,
        "lyria_prompt_zh": lyria_prompt_zh,
        "no_drums_loop_prompt": no_drums_prompt,
        "no_drums_loop_prompt_zh": no_drums_prompt_zh,
        "tip": "在 Suno 开启 Instrumental 模式（或在 Lyria 粘贴生成）下载 mp3/wav 后，直接运行 `sonaloom flip <音频路径>` 即可自动源分离、扒根音、转双轨可编辑 MIDI 并重铸商业鼓组与 808！",
    }
