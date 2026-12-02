"""细粒度音乐原子算子、JSON BeatSpec 编译与 DAW 渲染闭环单元测试。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence
import unittest

from sonaloom.bridge import DeviceInfo, DeviceParameter, MidiNote, render_beat_to_daw
from sonaloom.music import (
    compile_beat,
    compile_melodic_pattern,
    parse_pitch,
    snap_pitch_to_scale,
    voice_chord,
)
from sonaloom.spec import MelodicNote, MelodicPattern, load_beat_spec

ROOT = Path(__file__).resolve().parent.parent


class FakeDawBackend:
    """内存模拟 DawBackend，用于离线验证清理旧轨与渲染调用序列。"""

    def __init__(self, initial_tracks: list[str] | None = None) -> None:
        self.tempo: float = 120.0
        self.tracks: list[str] = list(initial_tracks or ["1-MIDI", "2-Audio"])
        self.deleted_prefixes: list[str] = []
        self.loaded_items: list[tuple[int, str]] = []
        self.placements: list[tuple[int, int, float]] = []
        self.param_calls: list[tuple[int, int, int, float]] = []

    def delete_tracks_by_prefix(self, prefix: str = "SL_") -> list[str]:
        self.deleted_prefixes.append(prefix)
        removed = [name for name in self.tracks if name.startswith(prefix)]
        self.tracks = [name for name in self.tracks if not name.startswith(prefix)]
        return removed

    def set_tempo(self, bpm: float) -> float:
        self.tempo = bpm
        return bpm

    def create_midi_track(self, name: str | None = None, index: int = -1) -> int:
        idx = len(self.tracks)
        self.tracks.append(name or f"Track_{idx}")
        return idx

    def load_browser_item(self, track_index: int, item_uri: str) -> dict[str, Any]:
        self.loaded_items.append((track_index, item_uri))
        return {"loaded": True}

    def get_device_chain(self, track_index: int) -> list[DeviceInfo]:
        params = (
            DeviceParameter(1, "Depth", 1.0, 0.0, 1.0),
            DeviceParameter(1, "Mix", 1.0, 0.0, 1.0),
            DeviceParameter(3, "Decay", 0.4, 0.0, 1.0),
            DeviceParameter(15, "LowCut", 0.0, 0.0, 1.0),
        )
        return [
            DeviceInfo(0, "Synth", "Instrument", ()),
            DeviceInfo(1, "FX1", "PluginDevice", params),
            DeviceInfo(2, "FX2", "PluginDevice", params),
        ]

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
        self.placements.append((track_index, clip_index, destination_beat))
        return {"success": True}

    def set_track_mixer(self, track_index: int, **kwargs: Any) -> dict[str, Any]:
        return kwargs

    def switch_to_arrangement_view(self) -> None:
        return None


class TestAtomicOperatorsAndCompiler(unittest.TestCase):
    def test_pitch_scale_snap_and_chord_voicing(self) -> None:
        self.assertEqual(parse_pitch("C4"), 60)
        self.assertEqual(parse_pitch("F#1"), 30)
        # C# minor 调内不含 G(67)，应吸附至最近的调内音 F#(66)
        self.assertEqual(snap_pitch_to_scale(67, "C#", "minor"), 66)
        wide = voice_chord("C#m", base_octave=3, voicing="open_wide")
        self.assertEqual(wide, [49, 56, 64])

    def test_melodic_glide_overlap_and_octave_clamp(self) -> None:
        pat = MelodicPattern(
            bars=1,
            notes=(
                MelodicNote(pitch="F#0", start=0.0, duration=0.5, velocity=110, glide=True),
                MelodicNote(pitch="C#2", start=1.0, duration=0.5, velocity=105, glide=False),
            ),
            glide_overlap_beats=0.08,
            octave_min=1,
            octave_max=2,
        )
        notes = compile_melodic_pattern(pat, key_root="F#", scale="minor")
        # F#0 自动抬升至 F#1(30)，且时值拉长至 1.0 + 0.08 触发 Legato 滑音
        self.assertEqual(notes[0].pitch, 30)
        self.assertEqual(notes[0].duration, 1.08)

    def test_compile_multi_genre_specs_and_replace_only_sl_tracks(self) -> None:
        synth_spec = load_beat_spec(ROOT / "knowledge/examples/synth_trap_don_yeat.json")
        drill_spec = load_beat_spec(ROOT / "knowledge/examples/drill_uk_dark.json")

        daw = FakeDawBackend(initial_tracks=["1-MIDI", "SL_Old_Drums", "User_Guitar", "SL_Old_808"])
        res1 = render_beat_to_daw(compile_beat(drill_spec), daw, replace_managed=True)
        self.assertEqual(res1["deleted_managed_tracks"], ["SL_Old_Drums", "SL_Old_808"])
        self.assertIn("1-MIDI", daw.tracks)
        self.assertIn("User_Guitar", daw.tracks)

        # 切换到 Synth Trap 时应自动清理旧 Drill 的 SL_ 轨，仍完整保留用户自有轨
        res2 = render_beat_to_daw(compile_beat(synth_spec), daw, replace_managed=True)
        self.assertEqual(len(res2["deleted_managed_tracks"]), 4)
        self.assertEqual(daw.tracks[:2], ["1-MIDI", "User_Guitar"])
        self.assertEqual(len(daw.tracks), 2 + 6)
        self.assertGreater(len(daw.param_calls), 0)


if __name__ == "__main__":
    unittest.main()
