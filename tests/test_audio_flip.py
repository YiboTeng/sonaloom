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
    FlipAnalysis,
    FlippedAssets,
    build_chassis_patterns,
    build_flipped_beat_spec,
    build_music_model_prompts,
    calibrate_flipped_mix_in_daw,
    clean_transcribed_note_events,
    compute_proportional_mix_plan,
    detect_bpm_and_downbeat,
    flip_audio_files,
    measure_stem_mix_ratios,
)
from sonaloom.bridge.models import TrackSummary
from sonaloom.cli import main
from sonaloom.music import compile_beat, lint_composition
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

    def test_flip_audio_files_offline_midi_with_ref_and_cocreate_compile_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            wav_in = tdir / "suno_dark_demo.wav"
            samples_out = tdir / "user_samples"
            _write_synthetic_minor_loop_wav(wav_in, bpm=128.0, bars=8)

            # 1. 默认 midi_with_ref：纯 MIDI 主力 + 单条默认静音原曲参考轨（SL_Flip_Ref_Audio）
            res = flip_audio_files(
                [wav_in],
                bars=8,
                bpm_override=128.0,
                start_sec=0.0,
                mode="midi_with_ref",
                skip_demucs=True,
                skip_midi=True,
                output_samples_dir=samples_out,
                cache_dir=tdir / "cache",
            )
            self.assertEqual(res["kind"], "beat_spec")
            spec = parse_beat_spec(res["payload"])
            compiled = compile_beat(spec)
            self.assertEqual(int(compiled.total_beats // 4), 40)
            self.assertTrue(Path(res["analyses"][0]["ref_wav"]).exists())
            self.assertTrue(res["analyses"][0]["ref_muted_by_default"])
            ref_tracks = [t for t in spec.tracks if t.is_reference]
            self.assertEqual(len(ref_tracks), 1)
            self.assertEqual(ref_tracks[0].name, "SL_Ref_Audio")
            self.assertTrue(ref_tracks[0].mute)
            # 绝不再生成原声主力 Hook / Verse 音频轨
            self.assertFalse(any(t.id in {"flip_audio_hook", "flip_audio_verse"} for t in spec.tracks))

            # 2. midi_only：不附带任何参考音轨
            res_only = flip_audio_files(
                [wav_in],
                bars=8,
                bpm_override=128.0,
                start_sec=0.0,
                mode="midi_only",
                skip_demucs=True,
                skip_midi=True,
                output_samples_dir=samples_out,
                cache_dir=tdir / "cache",
            )
            spec_only = parse_beat_spec(res_only["payload"])
            self.assertEqual([t for t in spec_only.tracks if t.is_reference], [])
            self.assertIsNone(res_only["analyses"][0]["ref_wav"])

            # 3. Co-Create 3-window audition round（参考轨同样默认静音）
            cc = flip_audio_files(
                [wav_in],
                bars=4,
                bpm_override=128.0,
                mode="midi_with_ref",
                skip_demucs=True,
                skip_midi=True,
                cocreate=True,
                output_samples_dir=samples_out,
                cache_dir=tdir / "cache",
            )
            self.assertEqual(cc["kind"], "cocreate_round")
            self.assertEqual(cc["payload"]["stage"], "flip_source")
            self.assertIn("A", cc["payload"]["options"])
            opt_a_tracks = cc["payload"]["options"]["A"]["tracks"]
            self.assertTrue(all(t.get("mute") and t.get("is_reference") for t in opt_a_tracks if t["id"] == "flip_ref_audio"))

    def test_reference_track_does_not_affect_midi_mix_or_lint(self) -> None:
        ana = FlipAnalysis(
            source_path="/tmp/fake.mp3",
            title="TestAI",
            bpm=128.0,
            key_root="F#",
            scale="minor",
            bars=8,
            window_start_sec=0.0,
            downbeat_sec=0.0,
            bar_roots=("F#", "F#", "D", "D", "B", "B", "C#", "C#"),
            other_stem_path=Path("/tmp/other.wav"),
            bass_stem_path=None,
            sample_rate=44100,
        )
        assets = FlippedAssets(
            midi_chords_notes=({"pitch": 54, "start": 0.0, "duration": 4.0, "velocity": 86},),
            midi_topline_notes=({"pitch": 73, "start": 1.0, "duration": 1.0, "velocity": 92},),
            midi_full_notes=(),
            ref_wav_path=Path("/tmp/ref.wav"),
            ref_uri="query:UserLibrary#Samples:SonaLoom:ref.wav",
        )
        spec_ref = parse_beat_spec(build_flipped_beat_spec(ana, assets, mode="midi_with_ref"))
        spec_only = parse_beat_spec(build_flipped_beat_spec(ana, assets, mode="midi_only"))

        # 有无参考轨时，所有 MIDI 乐器轨音量与编排完全一致
        midi_vols_ref = {t.id: t.volume_db for t in spec_ref.tracks if not t.is_reference}
        midi_vols_only = {t.id: t.volume_db for t in spec_only.tracks}
        self.assertEqual(midi_vols_ref, midi_vols_only)
        expected_faders, _ = compute_proportional_mix_plan(ana.stem_ratios_db)
        self.assertEqual(midi_vols_ref["flip_midi_chords"], expected_faders["chords"])
        self.assertEqual(midi_vols_ref["flip_midi_top"], expected_faders["top"])
        self.assertEqual(midi_vols_ref["drums"], expected_faders["drums"])
        self.assertEqual(midi_vols_ref["bass808"], expected_faders["bass808"])

        compiled = compile_beat(spec_ref)
        self.assertEqual(lint_composition(spec_ref, compiled), [])

    def test_source_proportional_mix_and_live_calibration_ignore_ref_track(self) -> None:
        # 1. 构造“旋律突出、鼓偏轻”的源分轨，验证比例随源音频动态变化而非写死
        sr = 22050
        t = np.arange(sr * 4) / sr
        drums_quiet = 0.08 * np.sin(2 * np.pi * 1500.0 * t)
        bass_mid = 0.25 * np.sin(2 * np.pi * 65.0 * t)
        other_loud_top = 0.55 * np.sin(2 * np.pi * 660.0 * t) + 0.12 * np.sin(2 * np.pi * 200.0 * t)
        ratios = measure_stem_mix_ratios(
            other_loud_top, bass_mid, drums_quiet, sr, start_sec=0.0, bars=2, bpm=120.0
        )
        self.assertEqual(ratios["top"], 0.0)
        self.assertLess(ratios["drums"], ratios["top"])
        self.assertLess(ratios["chords"], ratios["top"])

        _, target_meters = compute_proportional_mix_plan(ratios)
        self.assertGreater(target_meters["top"], target_meters["drums"])

        # 2. 模拟 Live 11 实时表头：验证鼓被插件顶高时会自动压回源比例目标，且静音参考轨绝不被触碰
        class _FakeCalDaw:
            def __init__(self) -> None:
                self.tracks = [
                    TrackSummary(index=1, name="SL_Flip_Ref_Audio", target_id="r", track_type="midi"),
                    TrackSummary(index=2, name="SL_Flip_MIDI_Chords", target_id="c", track_type="midi"),
                    TrackSummary(index=3, name="SL_Flip_MIDI_Top", target_id="t", track_type="midi"),
                    TrackSummary(index=4, name="SL_Drums_Core", target_id="d", track_type="midi"),
                    TrackSummary(index=5, name="SL_808_Sub", target_id="b", track_type="midi"),
                ]
                self.vols = {1: -6.0, 2: -10.0, 3: -8.0, 4: -6.0, 5: -8.0}
                # 模拟不同插件的隐藏增益差（鼓组被 Drum Buss 顶到高 10dB，钢琴偏轻）
                self.bias = {2: 0.72, 3: 0.60, 4: 0.96, 5: 0.80}
                self.touched_indices: set[int] = set()

            def list_tracks(self) -> list[TrackSummary]:
                return list(self.tracks)

            def stop_playback(self) -> None:
                pass

            def stop_all_clips(self) -> None:
                pass

            def start_playback(self) -> None:
                pass

            def switch_to_arrangement_view(self) -> None:
                pass

            def fire_clip(self, track_index: int, clip_index: int) -> dict:
                self.touched_indices.add(track_index)
                return {}

            def get_track_volume_db(self, track_index: int) -> float:
                return self.vols[track_index]

            def get_track_meter_level(self, track_index: int) -> float:
                # 模拟每改 1 dB 对应 1/46 表头变化
                base_db = {2: -10.0, 3: -8.0, 4: -6.0, 5: -8.0}[track_index]
                return max(0.0, min(1.0, self.bias[track_index] + (self.vols[track_index] - base_db) / 46.0))

            def set_track_mixer(self, track_index: int, **kwargs) -> dict:
                self.touched_indices.add(track_index)
                if kwargs.get("volume_db") is not None:
                    self.vols[track_index] = float(kwargs["volume_db"])
                return {}

        daw = _FakeCalDaw()
        res = calibrate_flipped_mix_in_daw(daw, target_meters, iterations=2, sample_sec=0.05, poll_interval=0.02)
        self.assertTrue(res["calibrated"])
        # 参考轨索引 1 绝不被触发或调整
        self.assertNotIn(1, daw.touched_indices)
        # 鼓组被插件顶高（0.96）后，被闭环压回到接近源比例目标
        self.assertAlmostEqual(daw.get_track_meter_level(4), target_meters["drums"], delta=0.03)
        self.assertAlmostEqual(daw.get_track_meter_level(3), target_meters["top"], delta=0.03)

    def test_split_reference_stems_skip_silent_and_preserve_relative_balance(self) -> None:
        from sonaloom.audio_flip import export_reference_stem_wavs

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            sr = 22050
            t = np.arange(sr * 4) / sr
            other_p = tdir / "other.wav"
            drums_p = tdir / "drums.wav"
            bass_p = tdir / "bass.wav"
            vocals_p = tdir / "vocals.wav"
            sf.write(str(other_p), np.stack([0.2 * np.sin(2 * np.pi * 440 * t)] * 2, axis=1), sr)
            sf.write(str(drums_p), np.stack([0.6 * np.sin(2 * np.pi * 120 * t)] * 2, axis=1), sr)
            sf.write(str(bass_p), np.stack([0.4 * np.sin(2 * np.pi * 60 * t)] * 2, axis=1), sr)
            # 模拟纯伴奏：vocals 几乎全静音，应被自动跳过不建空参考轨
            sf.write(str(vocals_p), np.zeros((sr * 4, 2), dtype=np.float32), sr)

            wavs, uris = export_reference_stem_wavs(
                {"other": other_p, "drums": drums_p, "bass": bass_p, "vocals": vocals_p},
                title="InstDemo",
                bpm=120.0,
                start_sec=0.0,
                bars=2,
                output_dir=tdir / "out",
            )
            self.assertEqual(set(wavs.keys()), {"other", "drums", "bass"})
            self.assertNotIn("vocals", uris)

            # 检验统一增益保留了 drums > bass > other 的原曲真实相对比例
            rms_d = float(np.sqrt(np.mean(sf.read(str(wavs["drums"]))[0] ** 2)))
            rms_b = float(np.sqrt(np.mean(sf.read(str(wavs["bass"]))[0] ** 2)))
            rms_o = float(np.sqrt(np.mean(sf.read(str(wavs["other"]))[0] ** 2)))
            self.assertGreater(rms_d, rms_b)
            self.assertGreater(rms_b, rms_o)
            self.assertAlmostEqual(rms_d / rms_o, 3.0, delta=0.15)

            # 打包成 BeatSpec 后生成 3 条默认静音的分轨参考轨（全部 mute=True, is_reference=True）
            ana = FlipAnalysis(
                source_path=str(other_p),
                title="InstDemo",
                bpm=120.0,
                key_root="F#",
                scale="minor",
                bars=2,
                window_start_sec=0.0,
                downbeat_sec=0.0,
                bar_roots=("F#", "D"),
                other_stem_path=other_p,
                bass_stem_path=bass_p,
                sample_rate=sr,
                drums_stem_path=drums_p,
                vocals_stem_path=vocals_p,
            )
            assets = FlippedAssets(
                midi_chords_notes=({"pitch": 54, "start": 0.0, "duration": 4.0, "velocity": 86},),
                midi_topline_notes=(),
                midi_full_notes=(),
                ref_stem_wavs=wavs,
                ref_stem_uris=uris,
            )
            spec = parse_beat_spec(build_flipped_beat_spec(ana, assets, mode="midi_with_ref"))
            ref_names = [t.name for t in spec.tracks if t.is_reference]
            self.assertEqual(ref_names, ["SL_Ref_Other", "SL_Ref_Drums", "SL_Ref_Bass"])
            self.assertTrue(all(t.mute for t in spec.tracks if t.is_reference))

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

    def test_detect_bpm_and_downbeat_locks_trap_downbeat_with_offset(self) -> None:
        # 构造真实非整数曲速 119.5 BPM + 1.37s 前导偏移的合成 Trap 鼓与和弦，验证能锁准小节第 1 拍而非第 3 拍军鼓
        sr = 22050
        true_bpm = 119.5
        beat_sec = 60.0 / true_bpm
        bar_sec = 4.0 * beat_sec
        offset_sec = 1.37
        bars = 12
        total_sec = offset_sec + bars * bar_sec + 0.5
        n_samples = int(round(total_sec * sr))
        drums = np.zeros(n_samples, dtype=np.float64)
        other = np.zeros(n_samples, dtype=np.float64)
        rng = np.random.default_rng(42)

        kick_len = int(0.14 * sr)
        kt = np.arange(kick_len) / sr
        kick = np.sin(2 * np.pi * (55.0 + 70.0 * np.exp(-kt * 28.0)) * kt) * np.exp(-kt * 18.0)

        snare_len = int(0.12 * sr)
        st = np.arange(snare_len) / sr
        # 带通噪声模拟 1.5–4kHz 军鼓/Clap 瞬态
        snare = (rng.standard_normal(snare_len) * 0.6 + np.sin(2 * np.pi * 2400.0 * st) * 0.4) * np.exp(-st * 26.0)

        chord_roots = [110.0, 98.0, 87.31, 82.41]
        for b in range(bars):
            t_bar = offset_sec + b * bar_sec
            # Kick on beat 0.0 and 1.5; Clap strictly on beat 2.0 (half-time Trap)
            for k_beat in (0.0, 1.5):
                i0 = int(round((t_bar + k_beat * beat_sec) * sr))
                drums[i0 : i0 + kick_len] += 0.9 * kick
            s0 = int(round((t_bar + 2.0 * beat_sec) * sr))
            drums[s0 : s0 + snare_len] += 0.95 * snare

            # 和弦在每小节 beat 0.0 切换
            o0 = int(round(t_bar * sr))
            o1 = int(round((t_bar + bar_sec) * sr))
            ot = np.arange(o1 - o0) / sr
            f0 = chord_roots[b % len(chord_roots)]
            other[o0:o1] = (
                0.30 * np.sin(2 * np.pi * f0 * ot)
                + 0.22 * np.sin(2 * np.pi * f0 * 1.189 * ot)
                + 0.22 * np.sin(2 * np.pi * f0 * 1.498 * ot)
            ) * np.exp(-0.4 * ot)

        mix = drums + other
        est_bpm, downbeat_sec = detect_bpm_and_downbeat(mix, sr, drums_mono=drums, other_mono=other)
        self.assertAlmostEqual(est_bpm, true_bpm, delta=0.10)
        # 检查 downbeat_sec 与真实 offset_sec 在模 bar_sec 下的环形误差 < 40ms
        expected_mod = offset_sec % bar_sec
        err = abs(downbeat_sec - expected_mod)
        err = min(err, bar_sec - err)
        self.assertLess(err, 0.04, f"downbeat_sec={downbeat_sec:.4f}s vs expected={expected_mod:.4f}s (err={err:.4f}s)")


if __name__ == "__main__":
    unittest.main()
