"""5C-3 & 5C-4 单元测试：Live 11 原生合成器预设、设备 0 旋钮写入与 MIDI 作曲体检拦截器。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence
import unittest

from sonaloom.bridge import (
    DeviceInfo,
    DeviceParameter,
    MidiNote,
    SYNTH_PRESETS,
    render_beat_to_daw,
    resolve_instrument_params,
)
from sonaloom.music import compile_beat, lint_composition
from sonaloom.spec import TrackSpec, load_beat_spec, parse_beat_spec

ROOT = Path(__file__).resolve().parent.parent


class FakeSynthDaw:
    """模拟支持设备 0 原生合成器参数写入的 DawBackend。"""

    def __init__(self) -> None:
        self.tracks: list[str] = []
        self.param_calls: list[tuple[int, int, int, float]] = []

    def delete_tracks_by_prefix(self, prefix: str = "SL_") -> list[str]:
        return []

    def set_tempo(self, bpm: float) -> float:
        return bpm

    def create_midi_track(self, name: str | None = None, index: int = -1) -> int:
        idx = len(self.tracks)
        self.tracks.append(name or f"Track_{idx}")
        return idx

    def load_browser_item(self, track_index: int, item_uri: str) -> dict[str, Any]:
        return {"loaded": True}

    def get_device_chain(self, track_index: int) -> list[DeviceInfo]:
        drift_params = (
            DeviceParameter(1, "LP Freq", 1.0, 0.0, 1.0),
            DeviceParameter(60, "Drift", 0.07, 0.0, 1.0),
            DeviceParameter(57, "Spread", 0.1, 0.0, 1.0),
        )
        return [DeviceInfo(0, "Drift", "Drift", drift_params)]

    def set_device_parameter(
        self, track_index: int, device_index: int, parameter_index: int, value: float
    ) -> dict[str, Any]:
        self.param_calls.append((track_index, device_index, parameter_index, value))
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
        return kwargs

    def switch_to_arrangement_view(self) -> None:
        return None


class TestNativeSynthsAndLinter(unittest.TestCase):
    def test_synth_preset_merge_and_device_0_render(self) -> None:
        self.assertGreaterEqual(len(SYNTH_PRESETS), 13)
        self.assertIn("operator_punchy_808_sub", SYNTH_PRESETS)
        # 确保 808 定制预设拥有饱满长延音，避免短促发瘪
        self.assertGreaterEqual(SYNTH_PRESETS["operator_custom_808_sub"]["Ae Decay"], 0.90)
        self.assertGreaterEqual(SYNTH_PRESETS["operator_custom_808_sub"]["Ae Sustain"], 0.65)
        tr = TrackSpec(
            id="pad",
            name="SL_Pad_Drift",
            instrument_uri="query:Synths#Drift",
            instrument_preset="drift_my_eyes_chords",
            instrument_params={"LP Freq": 0.72},
        )
        merged = resolve_instrument_params(tr)
        self.assertEqual(merged["LP Freq"], 0.72)
        self.assertEqual(merged["Drift"], SYNTH_PRESETS["drift_my_eyes_chords"]["Drift"])

        spec = parse_beat_spec(
            {
                "schema_version": "1.0",
                "title": "SynthDevice0Test",
                "genre": "synth_trap",
                "bpm": 118.0,
                "key_root": "G",
                "scale": "minor",
                "tracks": [
                    {
                        "id": "pad",
                        "name": "SL_Pad_Drift",
                        "instrument_uri": "query:Synths#Drift",
                        "instrument_preset": "drift_my_eyes_chords",
                        "instrument_params": {"LP Freq": 0.72},
                    }
                ],
                "patterns": {
                    "p": {"kind": "chords", "bars": 1, "events": [{"start": 0.0, "symbol": "Gm9", "duration": 4.0}]}
                },
                "arrangement": [{"name": "Intro", "bars": 1, "clips": {"pad": "p"}}],
            }
        )
        daw = FakeSynthDaw()
        out = render_beat_to_daw(compile_beat(spec), daw)
        self.assertEqual(out["tracks"][0]["instrument_params"]["LP Freq"], 0.72)
        self.assertTrue(any(dev_idx == 0 for _, dev_idx, _, _ in daw.param_calls))

    def test_linter_catches_duplicate_melody_crowded_lead_and_static_section(self) -> None:
        bad_spec = parse_beat_spec(
            {
                "schema_version": "1.0",
                "title": "Bad_Composition",
                "genre": "synth_trap",
                "bpm": 130.0,
                "key_root": "G",
                "scale": "minor",
                "tracks": [
                    {"id": "lead1", "name": "SL_Lead1", "instrument_uri": "query:Synths#Drift"},
                    {"id": "lead2", "name": "SL_Lead2", "instrument_uri": "query:Synths#Analog"},
                ],
                "patterns": {
                    "crowded": {
                        "kind": "melodic",
                        "bars": 2,
                        "notes": [
                            {"pitch": "G4", "start": i * 0.5, "duration": 0.5, "velocity": 95}
                            for i in range(16)
                        ],
                    }
                },
                "arrangement": [
                    {"name": "Hook", "bars": 8, "clips": {"lead1": "crowded", "lead2": "crowded"}}
                ],
            }
        )
        issues = lint_composition(bad_spec, compile_beat(bad_spec))
        codes = {i.code for i in issues}
        self.assertIn("duplicate_track_melody", codes)
        self.assertIn("static_long_section", codes)

    def test_native_sculpted_flagship_passes_linter_with_zero_warnings(self) -> None:
        for rel in (
            "knowledge/examples/synth_trap_native_sculpted.json",
            "knowledge/examples/dark_melancholic_synth_trap.json",
        ):
            spec = load_beat_spec(ROOT / rel)
            compiled = compile_beat(spec)
            issues = lint_composition(spec, compiled)
            self.assertEqual(issues, [], f"{rel} should have zero lint warnings, got: {issues}")


if __name__ == "__main__":
    unittest.main()
