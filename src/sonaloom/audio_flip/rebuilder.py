"""音频重铸与 MIDI 工程化引擎：精确对网格切片、Verse 暗化/半速派生、Basic Pitch 清洗分轨 MIDI 与 Prompt 生成。"""

from __future__ import annotations

from dataclasses import dataclass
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
    make_halftime,
)
from sonaloom.bridge.backend import DawBackend


@dataclass(frozen=True)
class FlippedAssets:
    """对黄金循环窗完成音频切片与分轨 MIDI 清洗后的完整交付物。"""

    hook_wav_path: Path
    hook_uri: str
    verse_wav_path: Path
    verse_uri: str
    midi_chords_notes: tuple[dict[str, Any], ...]
    midi_topline_notes: tuple[dict[str, Any], ...]
    midi_full_notes: tuple[dict[str, Any], ...]


def _slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:36] or "flip"


def _load_stereo_window(wav_path: Path, start_sec: float, duration_sec: float) -> tuple[np.ndarray, int]:
    """从音频文件读取精确时长的立体声片段，不足处自动补零并施加 6ms 防爆音微淡入淡出。"""
    data, sr = sf.read(str(wav_path), dtype="float64", always_2d=True)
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

    fade = min(n_target // 16, max(16, int(0.006 * sr)))
    out[:fade] *= np.linspace(0.0, 1.0, fade)[:, None]
    out[-fade:] *= np.linspace(1.0, 0.0, fade)[:, None]
    return out, int(sr)


def _make_dark_verse_variant(audio: np.ndarray, sr: int, *, mode: str = "dark_lowpass") -> np.ndarray:
    """从原味 Hook 旋律切片派生 Verse 专用变体（低通暗化茧房 或 HalfTime 半速降八度）。"""
    if mode == "halftime":
        return make_halftime(audio, sr=sr, lowpass_hz=2200.0)
    sos_hp = butter(2, 160.0 / (sr * 0.5), btype="high", output="sos")
    sos_lp = butter(4, min(1650.0, sr * 0.45) / (sr * 0.5), btype="low", output="sos")
    filtered = np.zeros_like(audio, dtype=np.float64)
    for ch in range(2):
        filtered[:, ch] = sosfilt(sos_lp, sosfilt(sos_hp, audio[:, ch]))
    return _normalize_peak(filtered, target_db=-2.0)


def export_aligned_flip_wavs(
    other_wav_path: str | Path,
    *,
    title: str,
    bpm: float,
    start_sec: float,
    bars: int,
    verse_mode: str = "dark_lowpass",
    output_dir: str | Path = DEFAULT_USER_LIBRARY_SAMPLES_DIR,
    daw: DawBackend | None = None,
) -> tuple[Path, str, Path, str]:
    """将纯净旋律干声按整拍精确裁剪并导出 Hook 原味 + Verse 暗化双 WAV 至 Live 11 User Library。"""
    loop_sec = bars * 4.0 * (60.0 / bpm)
    raw_win, sr = _load_stereo_window(Path(other_wav_path), start_sec, loop_sec)

    # Hook 原味版：轻高切 140 Hz 清掉残留超低频，留出干干净净的 808 通道
    sos_hp = butter(2, 140.0 / (sr * 0.5), btype="high", output="sos")
    hook_audio = np.zeros_like(raw_win, dtype=np.float64)
    for ch in range(2):
        hook_audio[:, ch] = sosfilt(sos_hp, raw_win[:, ch])
    hook_audio = _normalize_peak(hook_audio, target_db=-1.5)
    verse_audio = _make_dark_verse_variant(raw_win, sr, mode=verse_mode)

    out_root = Path(output_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    slug = _slugify(title)
    tag = f"{int(round(start_sec))}s_{bars}bar"
    hook_path = out_root / f"flip_{slug}_{tag}_hook.wav"
    verse_path = out_root / f"flip_{slug}_{tag}_verse_{_slugify(verse_mode)}.wav"

    sf.write(str(hook_path), hook_audio, sr, subtype="PCM_24")
    sf.write(str(verse_path), verse_audio, sr, subtype="PCM_24")

    if daw is not None:
        hook_uri = _wait_for_user_library_uri(daw, hook_path.name)
        verse_uri = _wait_for_user_library_uri(daw, verse_path.name)
    else:
        hook_uri = f"query:UserLibrary#Samples:{USER_LIBRARY_SUBFOLDER}:{hook_path.name}"
        verse_uri = f"query:UserLibrary#Samples:{USER_LIBRARY_SUBFOLDER}:{verse_path.name}"

    return hook_path, hook_uri, verse_path, verse_uri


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
