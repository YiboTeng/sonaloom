"""5C-2 音频魔法模块单元测试：反向吸入 Riser、和弦倒放重排、HalfTime 降八度暗化与旗舰两幕工程编译。"""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

import numpy as np
import soundfile as sf

from sonaloom.audio import (
    make_halftime,
    make_reverse_chop,
    make_reverse_swell,
    prepare_generated_audio_assets,
)
from sonaloom.music import compile_beat
from sonaloom.spec import load_beat_spec

ROOT = Path(__file__).resolve().parent.parent


class TestAudioMagic(unittest.TestCase):
    def test_reverse_swell_builds_energy_toward_drop(self) -> None:
        audio = make_reverse_swell([49, 56, 64, 68], bpm=122.0, bars=2, sr=22050, pump_beats=0.5)
        self.assertEqual(audio.shape[1], 2)
        # 反向吸入后半段均方根能量应显著高于前半段，形成撞入 Drop 的加速吸入感
        mid = audio.shape[0] // 2
        rms_first = float(np.sqrt(np.mean(audio[:mid] ** 2)))
        rms_second = float(np.sqrt(np.mean(audio[mid:] ** 2)))
        self.assertGreater(rms_second, rms_first * 1.5)

    def test_reverse_chop_and_halftime_preserve_length_and_stereo(self) -> None:
        sr = 22050
        n = int(sr * 4.0)
        t = np.linspace(0.0, 4.0, n, endpoint=False)
        sig = (0.4 * np.sin(2.0 * np.pi * 440.0 * t)).astype(np.float32)
        stereo = np.stack([sig, sig * 0.8], axis=1)

        chopped = make_reverse_chop(stereo, sr=sr, bpm=120.0, chop_beats=4.0)
        self.assertEqual(chopped.shape, stereo.shape)

        ht = make_halftime(stereo, sr=sr, lowpass_hz=2600.0)
        self.assertEqual(ht.shape, stereo.shape)
        # HalfTime 降八度后 440Hz 基频应准确落到约 220Hz
        mono = ht.mean(axis=1)
        freqs = np.fft.rfftfreq(len(mono), d=1.0 / sr)
        peak_hz = float(freqs[np.argmax(np.abs(np.fft.rfft(mono)))])
        self.assertAlmostEqual(peak_hz, 220.0, delta=6.0)

    def test_my_eyes_trance_spec_generates_all_audio_wavs_and_keeps_c3_trigger(self) -> None:
        spec = load_beat_spec(ROOT / "knowledge/examples/synth_trap_my_eyes_trance.json")
        with tempfile.TemporaryDirectory() as tmp:
            prepared = prepare_generated_audio_assets(spec, daw=None, output_dir=tmp)
            wav_files = sorted(Path(tmp).glob("*.wav"))
            self.assertEqual(len(wav_files), 4)
            for wf in wav_files:
                data, sr = sf.read(str(wf), always_2d=True)
                self.assertEqual(sr, 44100)
                self.assertEqual(data.shape[1], 2)
                self.assertGreater(float(np.max(np.abs(data))), 0.1)

        # 验证编译器在 C# minor 调下也绝不对 audio_gen 轨的 C3(60) 触发音符做调式吸附移调！
        compiled = compile_beat(prepared)
        lofi_track = next(t for t in compiled.tracks if t.spec.id == "lofi_cocoon")
        self.assertEqual(lofi_track.clips[0].notes[0].pitch, 60)
        self.assertEqual(int(compiled.total_beats // 4), 30)


if __name__ == "__main__":
    unittest.main()
