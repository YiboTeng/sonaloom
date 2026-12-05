"""迭代三单元测试：高通低切、Return 发送、原地热更新、单轨重建与伴奏体检。"""

from __future__ import annotations

import math
from pathlib import Path
import tempfile
from typing import Any, Sequence
import unittest

import numpy as np
import soundfile as sf

from sonaloom.bridge import (
    DeviceInfo,
    DeviceParameter,
    FX_PRESETS,
    MidiNote,
    SessionInfo,
    TrackSummary,
    hz_to_auto_filter_freq,
    render_beat_to_daw,
    resolve_effect_params,
    tweak_track_in_place,
)
from sonaloom.music import compile_beat
from sonaloom.spec import EffectSpec, parse_beat_spec
from sonaloom.verify import analyze_beat_wav, audit_live_meters


class FakeRefineDaw:
    """支持原地热更新、单轨精准替换与电平采样的内存模拟 DawBackend。"""

    def __init__(self, tracks: list[str], meter_map: dict[str, float] | None = None) -> None:
        self.tracks = list(tracks)
        self.meter_map = meter_map or {}
        self.master_meter = 0.72
        self.is_playing = False
        self.deleted_names: list[str] = []
        self.mixer_updates: list[tuple[int, dict[str, Any]]] = []
        self.param_updates: list[tuple[int, int, int, float]] = []
        self.loaded_uris: list[tuple[int, str]] = []

    def list_tracks(self) -> list[TrackSummary]:
        return [TrackSummary(i, name, f"id_{i}", "midi") for i, name in enumerate(self.tracks)]

    def find_track_by_name(self, name: str) -> TrackSummary:
        for t in self.list_tracks():
            if t.name == name:
                return t
        raise KeyError(name)

    def delete_track_by_name(self, name: str) -> bool:
        self.deleted_names.append(name)
        if name in self.tracks:
            self.tracks.remove(name)
            return True
        return False

    def delete_tracks_by_prefix(self, prefix: str = "SL_") -> list[str]:
        removed = [n for n in self.tracks if n.startswith(prefix)]
        self.tracks = [n for n in self.tracks if not n.startswith(prefix)]
        return removed

    def get_session_info(self) -> SessionInfo:
        return SessionInfo(146.0, len(self.tracks), 2, self.is_playing, 0.0)

    def get_track_meter_level(self, track_index: int) -> float:
        return self.meter_map.get(self.tracks[track_index], 0.5)

    def get_master_meter_level(self) -> float:
        return self.master_meter

    def set_tempo(self, bpm: float) -> float:
        return bpm

    def create_midi_track(self, name: str | None = None, index: int = -1) -> int:
        idx = len(self.tracks)
        self.tracks.append(name or f"Track_{idx}")
        return idx

    def load_browser_item(self, track_index: int, item_uri: str) -> dict[str, Any]:
        self.loaded_uris.append((track_index, item_uri))
        return {"loaded": True}

    def get_device_chain(self, track_index: int) -> list[DeviceInfo]:
        af_params = (
            DeviceParameter(1, "Filter Type", 0.0, 0.0, 4.0),
            DeviceParameter(4, "Slope", 1.0, 0.0, 1.0),
            DeviceParameter(5, "Frequency", 127.0, 20.0, 135.0),
            DeviceParameter(6, "Resonance", 0.14, 0.0, 1.25),
        )
        fx_params = (
            DeviceParameter(1, "Mix", 0.5, 0.0, 1.0),
            DeviceParameter(2, "Depth", 0.5, 0.0, 1.0),
        )
        return [
            DeviceInfo(0, "Synth", "Instrument", ()),
            DeviceInfo(1, "Auto Filter", "AutoFilter", af_params),
            DeviceInfo(2, "Auto Filter LP", "AutoFilter", af_params),
            DeviceInfo(3, "OTT", "PluginDevice", fx_params),
        ]

    def set_device_parameter(
        self, track_index: int, device_index: int, parameter_index: int, value: float
    ) -> dict[str, Any]:
        self.param_updates.append((track_index, device_index, parameter_index, value))
        return {"value": value}

    def create_clip(
        self, track_index: int, clip_index: int, length_beats: float, name: str | None = None
    ) -> dict[str, Any]:
        return {"length": length_beats}

    def add_notes(self, track_index: int, clip_index: int, notes: Sequence[MidiNote]) -> int:
        return len(notes)

    def duplicate_clip_to_arrangement(
        self, track_index: int, clip_index: int, destination_beat: float
    ) -> dict[str, Any]:
        return {"success": True}

    def set_track_mixer(self, track_index: int, **kwargs: Any) -> dict[str, Any]:
        self.mixer_updates.append((track_index, kwargs))
        return kwargs

    def switch_to_arrangement_view(self) -> None:
        return None

    def start_playback(self) -> None:
        self.is_playing = True

    def stop_playback(self) -> None:
        self.is_playing = False


class TestVerifyAndRefine(unittest.TestCase):
    def test_hz_to_auto_filter_freq_matches_live_11_scale(self) -> None:
        # 实测 Live 11：110 Hz = A2 = 45.0，440 Hz = A4 = 69.0
        self.assertAlmostEqual(hz_to_auto_filter_freq(110.0), 45.0, places=2)
        self.assertAlmostEqual(hz_to_auto_filter_freq(440.0), 69.0, places=2)

    def test_tweak_in_place_and_only_track_render(self) -> None:
        daw = FakeRefineDaw(["1-MIDI", "SL_Drums", "SL_Lead"])
        res = tweak_track_in_place(
            daw,
            "SL_Lead",
            volume_db=-12.0,
            sends={0: 0.25},
            device_index=3,
            device_params={"Depth": 0.22},
        )
        self.assertEqual(res["track_index"], 2)
        self.assertEqual(res["applied_params"], {"Depth": 0.22})
        self.assertEqual(daw.mixer_updates[0][1]["sends"], {0: 0.25})
        self.assertEqual(daw.deleted_names, [])

        # 单轨精准重渲仅删除并重建 SL_Lead，绝不触碰 1-MIDI 和 SL_Drums
        spec = parse_beat_spec(
            {
                "schema_version": "1.0",
                "title": "Single_Track_Update",
                "genre": "synth_trap",
                "bpm": 146.0,
                "key_root": "C#",
                "scale": "minor",
                "tracks": [
                    {"id": "drums", "name": "SL_Drums", "instrument_uri": "query:Drums#1"},
                    {
                        "id": "lead",
                        "name": "SL_Lead",
                        "instrument_uri": "query:Lead#1",
                        "highpass_hz": 180.0,
                        "sends": {"0": 0.2},
                    },
                ],
                "patterns": {
                    "p_lead": {"kind": "melodic", "bars": 1, "notes": [{"pitch": "C#4", "start": 0.0, "duration": 1.0}]}
                },
                "arrangement": [{"name": "Hook", "bars": 1, "clips": {"lead": "p_lead"}}],
            }
        )
        out = render_beat_to_daw(compile_beat(spec), daw, only_track_ids=["lead"])
        self.assertEqual(out["deleted_managed_tracks"], ["SL_Lead"])
        self.assertEqual(daw.tracks, ["1-MIDI", "SL_Drums", "SL_Lead"])
        # 确认自动挂载了 Auto Filter 高通与 sends 发送量
        self.assertTrue(any("Auto%20Filter" in uri for _, uri in daw.loaded_uris))
        self.assertEqual(daw.mixer_updates[-1][1]["sends"], {0: 0.2})

    def test_wav_analyzer_detects_phase_and_mud_and_clipping(self) -> None:
        sr = 48000
        t = np.linspace(0.0, 1.0, sr, endpoint=False)
        # 构造反相 60Hz 低频（左右声道相反）+ 250Hz 强浑浊中低频 + 削顶电平
        sub = 0.65 * np.sin(2.0 * math.pi * 60.0 * t)
        mud = 0.80 * np.sin(2.0 * math.pi * 250.0 * t)
        left = np.clip(sub + mud, -1.0, 1.0)
        right = np.clip(-sub + mud, -1.0, 1.0)
        stereo = np.stack([left, right], axis=1).astype(np.float32)

        with tempfile.TemporaryDirectory() as tmp:
            wav_path = Path(tmp) / "problem_beat.wav"
            sf.write(str(wav_path), stereo, sr)
            report = analyze_beat_wav(wav_path, mode="vocal_ready_beat")

        codes = {issue.code for issue in report.issues}
        self.assertFalse(report.passed)
        self.assertIn("peak_clipping_risk", codes)
        self.assertIn("low_end_phase_risk", codes)
        self.assertIn("low_mid_mud", codes)

    def test_live_meters_detects_silent_and_clipping_tracks(self) -> None:
        daw = FakeRefineDaw(
            ["1-MIDI", "SL_Drums", "SL_Silent_Pad", "SL_Hot_808"],
            meter_map={"SL_Drums": 0.65, "SL_Silent_Pad": 0.0, "SL_Hot_808": 1.0},
        )
        report = audit_live_meters(daw, duration_sec=0.05, interval_sec=0.05)
        codes = {issue.code for issue in report.issues}
        self.assertFalse(report.passed)
        self.assertIn("silent_track", codes)
        self.assertIn("track_clipping", codes)
        self.assertFalse(daw.is_playing)

    def test_dual_filter_and_fx_preset_merge(self) -> None:
        merged = resolve_effect_params(
            EffectSpec(uri="catalog://fx/saturator", preset="808_warm_clip", params={"Drive": 10.0})
        )
        self.assertEqual(merged["Drive"], 10.0)
        self.assertEqual(merged["Soft Clip"], FX_PRESETS["808_warm_clip"]["Soft Clip"])

        daw = FakeRefineDaw(["1-MIDI"])
        spec = parse_beat_spec(
            {
                "schema_version": "1.0",
                "title": "Dual_Filter_Test",
                "genre": "synth_trap",
                "bpm": 134.0,
                "key_root": "E",
                "scale": "phrygian",
                "tracks": [
                    {
                        "id": "pad",
                        "name": "SL_Pad_Bridge",
                        "instrument_uri": "query:Pad#1",
                        "highpass_hz": 200.0,
                        "lowpass_hz": 1250.0,
                    }
                ],
                "patterns": {
                    "p_pad": {"kind": "chords", "bars": 1, "events": [{"start": 0.0, "symbol": "Em", "duration": 4.0}]}
                },
                "arrangement": [{"name": "Bridge", "bars": 1, "clips": {"pad": "p_pad"}}],
            }
        )
        out = render_beat_to_daw(compile_beat(spec), daw)
        track_out = out["tracks"][0]
        self.assertEqual(track_out["highpass_hz"], 200.0)
        self.assertEqual(track_out["lowpass_hz"], 1250.0)
        # 应挂载 2 个 Auto Filter：设备 1 高通(Filter Type=1.0)，设备 2 低通(Filter Type=0.0)
        af_loads = [uri for _, uri in daw.loaded_uris if "Auto%20Filter" in uri]
        self.assertEqual(len(af_loads), 2)
        self.assertEqual(track_out["effects"][0]["params"]["Filter Type"], 1.0)
        self.assertEqual(track_out["effects"][1]["params"]["Filter Type"], 0.0)

    def test_creative_fx_presets_complete_and_curated(self) -> None:
        expected_presets = {
            "808_warm_clip",
            "808_yeat_grit",
            "trap_drum_punch",
            "wide_synth_halo",
            "octane_delay_space",
            "dark_tape_verb",
            "my_eyes_lofi_cocoon",
            "j37_tape_warmth",
            "shimmer_ethereal_cloud",
            "supermassive_space_wash",
            "pumper_quarter_bounce",
            "trance_gate_16th",
            "tube_harmonic_grit",
            "lofi_bitcrush_grit",
        }
        self.assertTrue(expected_presets.issubset(FX_PRESETS.keys()))
        # Auto Pan 门控预设必须把 Phase 锁死 0.0（纯振幅颤音/门控而非左右摇摆）
        self.assertEqual(FX_PRESETS["trance_gate_16th"]["Phase"], 0.0)
        self.assertEqual(FX_PRESETS["shimmer_ethereal_cloud"]["shift"], 1.0)


if __name__ == "__main__":
    unittest.main()
