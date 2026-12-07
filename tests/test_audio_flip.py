"""Entry B（Suno / Lyria 音频重铸与 MIDI 工程化）离线全链路单元测试。"""

from __future__ import annotations

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
import soundfile as sf

from sonaloom.audio_flip import (
    build_chassis_patterns,
    build_music_model_prompts,
    clean_transcribed_note_events,
    flip_audio_files,
)
from sonaloom.cli import main
from sonaloom.music import compile_beat
from sonaloom.spec import parse_beat_spec


def _write_synthetic_minor_loop_wav(path: Path, *, bpm: float = 128.0, bars: int = 8, sr: int = 22050) -> None:
    """合成一段干净的 8 小节 F# Minor 立体声测试音频（含低音根音 + 中高频和弦/旋律正弦叠音）。"""
    bar_sec = 4.0 * (60.0 / bpm)
    total_samples = int(round(bars * bar_sec * sr))
    t = np.arange(total_samples, dtype=np.float64) / sr
    sig = np.zeros(total_samples, dtype=np.float64)

    # 8 小节根音进行：F# -> F# -> D -> D -> B -> B -> C# -> C#
    roots_hz = [92.5, 92.5, 73.42, 73.42, 61.74, 61.74, 69.30, 69.30]
    for b, f0 in enumerate(roots_hz):
        s0 = int(round(b * bar_sec * sr))
        s1 = min(total_samples, int(round((b + 1) * bar_sec * sr)))
        tb = t[s0:s1]
        env = np.exp(-1.2 * (tb - tb[0]))
        # 根音 + 小三度(×1.189) + 纯五度(×1.498) + 高八度旋律
        sig[s0:s1] = (
            0.35 * np.sin(2 * np.pi * f0 * tb)
            + 0.22 * np.sin(2 * np.pi * (f0 * 2.0) * tb) * env
            + 0.18 * np.sin(2 * np.pi * (f0 * 2.0 * 1.1892) * tb) * env
            + 0.20 * np.sin(2 * np.pi * (f0 * 4.0 * 1.4983) * tb) * env
        )
    stereo = np.stack([sig, sig * 0.96], axis=1).astype(np.float32)
    sf.write(str(path), stereo, sr, subtype="PCM_16")


class TestAudioFlip(unittest.TestCase):
    def test_clean_transcribed_note_events_quantizes_dedups_and_splits_voices(self) -> None:
        # 120 BPM -> 1 beat = 0.5s
        raw = [
            (0.01, 0.52, 54, 0.72),   # F#3 (chords)
            (0.02, 0.30, 54, 0.65),   # 同拍同音重复短音 -> 应被去重
            (0.00, 0.50, 73, 0.85),   # C#5 (topline)
            (0.50, 0.54, 76, 0.80),   # <0.20b 极短毛刺 -> 应被过滤
            (0.50, 1.00, 76, 0.20),   # amp < 0.36 弱噪点 -> 应被过滤
            (1.00, 1.75, 57, 0.70),   # A3 (chords)
            (1.00, 1.50, 78, 0.88),   # F#5 (topline)
        ]
        chords, top, full = clean_transcribed_note_events(raw, bpm=120.0, bars=4)
        self.assertEqual(len(full), 4)
        self.assertEqual(len(chords), 2)
        self.assertEqual(len(top), 2)
        self.assertEqual(chords[0]["duration"], 1.0)
        self.assertTrue(all(n["pitch"] < min(t["pitch"] for t in top) for n in chords))

    def test_build_chassis_patterns_locks_808_to_bar_roots_and_builds_40bar_spec(self) -> None:
        pats = build_chassis_patterns(["F#", "E", "D", "C#"], bars=4, drum_style="rage", bass_tail="punchy")
        self.assertIn("crash", pats["drums_hook"]["hits"])
        self.assertNotIn("open_hat", pats["drums_verse_a"]["hits"])
        pitches = [n["pitch"] for n in pats["bass808_verse"]["notes"]]
        self.assertEqual(pitches, ["F#1", "E1", "D1", "C#2"])

    def test_flip_audio_files_offline_hybrid_and_cocreate_compile_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            wav_in = tdir / "suno_dark_demo.wav"
            samples_out = tdir / "user_samples"
            _write_synthetic_minor_loop_wav(wav_in, bpm=128.0, bars=8)

            # 1. Hybrid 40-bar BeatSpec（跳过 Demucs 与 Basic Pitch 保证单测毫秒级跑完）
            res = flip_audio_files(
                [wav_in],
                bars=8,
                bpm_override=128.0,
                start_sec=0.0,
                mode="hybrid",
                verse_mode="halftime",
                skip_demucs=True,
                skip_midi=True,
                output_samples_dir=samples_out,
            )
            self.assertEqual(res["kind"], "beat_spec")
            spec = parse_beat_spec(res["payload"])
            compiled = compile_beat(spec)
            self.assertEqual(int(compiled.total_beats // 4), 40)
            self.assertTrue(Path(res["analyses"][0]["hook_wav"]).exists())
            self.assertTrue(Path(res["analyses"][0]["verse_wav"]).exists())

            # 2. Co-Create 3-window audition round
            cc = flip_audio_files(
                [wav_in],
                bars=4,
                bpm_override=128.0,
                mode="hybrid",
                skip_demucs=True,
                skip_midi=True,
                cocreate=True,
                output_samples_dir=samples_out,
            )
            self.assertEqual(cc["kind"], "cocreate_round")
            self.assertEqual(cc["payload"]["stage"], "flip_source")
            self.assertIn("A", cc["payload"]["options"])

    def test_cli_flip_prompt_outputs_suno_and_lyria_prompts(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["flip-prompt", "--style", "dark_synth_trap", "--bpm", "130", "--key", "G"])
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertIn("130 BPM", data["suno_instrumental_prompt"])
        self.assertIn("130 BPM", data["suno_instrumental_prompt_zh"])
        self.assertIn("G minor", data["lyria_prompt"])
        self.assertIn("G 小调", data["lyria_prompt_zh"])
        self.assertIn("no_drums_loop_prompt_zh", data)
        self.assertIn("suno_instrumental_prompt_zh", build_music_model_prompts())


if __name__ == "__main__":
    unittest.main()
