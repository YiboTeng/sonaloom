"""Co-Create 人机交互共创引擎（audition / lock / expand）与 CLI 单元测试。"""

from __future__ import annotations

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from typing import Any, Sequence

from sonaloom.bridge.models import DeviceInfo, DeviceParameter, MidiNote, TrackSummary
from sonaloom.cli import main
from sonaloom.cocreate import (
    CoCreateSession,
    audition_round_in_daw,
    auto_level_cocreate_session,
    expand_session_to_beat_spec,
    load_session,
    lock_audition_choice,
    save_session,
)
from sonaloom.music import compile_beat, lint_composition
from sonaloom.spec import parse_beat_spec


class FakeDawBackend:
    """轻量内存 DAW 桩，精确校验 Scene 槽位写入与 SL_ / SL_Aud_ 安全清理。"""

    def __init__(self, initial_tracks: list[str] | None = None) -> None:
        self.tempo: float = 120.0
        self.playing: bool = False
        self.raw_gain_bias_db: dict[str, float] = {}
        self.tracks: list[dict[str, Any]] = [
            {"name": name, "devices": [], "clips": {}, "mixer": {"volume_db": 0.0}}
            for name in (initial_tracks or ["1-MIDI"])
        ]

    def list_tracks(self) -> list[TrackSummary]:
        return [
            TrackSummary(index=i, name=t["name"], target_id=f"track:{i}", track_type="midi")
            for i, t in enumerate(self.tracks)
        ]

    def delete_tracks_by_prefix(self, prefix: str = "SL_") -> list[str]:
        deleted = [t["name"] for t in self.tracks if t["name"].startswith(prefix)]
        self.tracks = [t for t in self.tracks if not t["name"].startswith(prefix)]
        if not self.tracks:
            self.tracks.append({"name": "1-MIDI", "devices": [], "clips": {}, "mixer": {}})
        return deleted

    def delete_track_by_name(self, name: str) -> bool:
        before = len(self.tracks)
        self.tracks = [t for t in self.tracks if t["name"] != name]
        return len(self.tracks) < before

    def set_tempo(self, bpm: float) -> float:
        self.tempo = bpm
        return bpm

    def create_midi_track(self, name: str | None = None, index: int = -1) -> int:
        idx = len(self.tracks)
        self.tracks.append({"name": name or f"MIDI-{idx}", "devices": [], "clips": {}, "mixer": {}})
        return idx

    def load_browser_item(self, track_index: int, item_uri: str) -> dict[str, Any]:
        self.tracks[track_index]["devices"].append({"uri": item_uri, "params": {}})
        return {"loaded": item_uri}

    def get_device_chain(self, track_index: int) -> list[DeviceInfo]:
        result: list[DeviceInfo] = []
        for idx, dev in enumerate(self.tracks[track_index]["devices"]):
            result.append(
                DeviceInfo(
                    index=idx,
                    name=dev["uri"],
                    class_name="MockDevice",
                    parameters=(
                        DeviceParameter(0, "Filter Type", 0.0, 0.0, 5.0),
                        DeviceParameter(1, "Slope", 0.0, 0.0, 1.0),
                        DeviceParameter(2, "Frequency", 0.5, 0.0, 1.0),
                        DeviceParameter(3, "Resonance", 0.0, 0.0, 1.0),
                    ),
                )
            )
        return result

    def set_device_parameter(
        self, track_index: int, device_index: int, parameter_index: int, value: float
    ) -> dict[str, Any]:
        self.tracks[track_index]["devices"][device_index]["params"][parameter_index] = value
        return {"ok": True}

    def create_clip(
        self, track_index: int, clip_index: int, length_beats: float, name: str | None = None
    ) -> dict[str, Any]:
        self.tracks[track_index]["clips"][clip_index] = {
            "name": name,
            "length": length_beats,
            "notes": [],
        }
        return {"ok": True}

    def add_notes(self, track_index: int, clip_index: int, notes: Sequence[MidiNote]) -> int:
        self.tracks[track_index]["clips"][clip_index]["notes"].extend(notes)
        return len(notes)

    def set_track_mixer(self, track_index: int, **kwargs: Any) -> dict[str, Any]:
        self.tracks[track_index]["mixer"].update(kwargs)
        return {"ok": True}

    def get_track_volume_db(self, track_index: int) -> float:
        return float(self.tracks[track_index]["mixer"].get("volume_db", 0.0))

    def get_track_meter_level(self, track_index: int) -> float:
        tr = self.tracks[track_index]
        vol_db = self.get_track_volume_db(track_index)
        bias = self.raw_gain_bias_db.get(tr["name"], 0.0)
        # 模拟 Live 对数表头曲线（0 dBFS -> 0.85, 每 1 dB ≈ 0.0217）
        return max(0.0, min(1.0, 0.85 + (vol_db + bias) / 46.0))

    def fire_clip(self, track_index: int, clip_index: int) -> dict[str, Any]:
        self.playing = True
        return {"fired": (track_index, clip_index)}

    def stop_all_clips(self) -> None:
        self.playing = False

    def stop_playback(self) -> None:
        self.playing = False


def _make_round1_chords_payload() -> dict[str, Any]:
    return {
        "session": {
            "title": "SL_Midnight_CoCreate",
            "genre": "dark_synth_trap",
            "bpm": 124,
            "key_root": "G",
            "scale": "minor",
            "swing": 0.03,
            "loop_bars": 4,
        },
        "stage": "chords",
        "mode": "tracks",
        "options": {
            "A": {
                "label": "暗暖长音厚垫",
                "tracks": [
                    {
                        "id": "chords",
                        "name": "SL_Chords_Anchor",
                        "instrument_uri": "query:Synths#Drift",
                        "volume_db": -6.0,
                        "highpass_hz": 180.0,
                    }
                ],
                "patterns": {
                    "c_a": {
                        "kind": "chords",
                        "bars": 4,
                        "events": [
                            {"symbol": "Gm9", "start": 0.0, "duration": 4.0, "velocity": 82},
                            {"symbol": "Ebmaj7", "start": 4.0, "duration": 4.0, "velocity": 80},
                            {"symbol": "Cm9", "start": 8.0, "duration": 4.0, "velocity": 80},
                            {"symbol": "D7", "start": 12.0, "duration": 4.0, "velocity": 82},
                        ],
                    }
                },
                "clip_map": {"chords": "c_a"},
            },
            "B": {
                "label": "绒面节奏电钢",
                "tracks": [
                    {
                        "id": "chords",
                        "name": "SL_Chords_Anchor",
                        "instrument_uri": "query:Synths#Analog",
                        "volume_db": -6.0,
                        "highpass_hz": 180.0,
                    }
                ],
                "patterns": {
                    "c_b": {
                        "kind": "chords",
                        "bars": 4,
                        "events": [
                            {"symbol": "Gm9", "start": 0.0, "duration": 4.0, "velocity": 82},
                            {"symbol": "F6", "start": 4.0, "duration": 4.0, "velocity": 80},
                            {"symbol": "Ebmaj7", "start": 8.0, "duration": 4.0, "velocity": 80},
                            {"symbol": "Dm7", "start": 12.0, "duration": 4.0, "velocity": 82},
                        ],
                        "modifiers": {"pulse_steps": [0.0, 1.5, 3.0]},
                    }
                },
                "clip_map": {"chords": "c_b"},
            },
            "C": {
                "label": "暗涌悬浮宽垫",
                "tracks": [
                    {
                        "id": "chords",
                        "name": "SL_Chords_Anchor",
                        "instrument_uri": "query:Synths#Wavetable",
                        "volume_db": -6.5,
                        "highpass_hz": 200.0,
                    }
                ],
                "patterns": {
                    "c_c": {
                        "kind": "chords",
                        "bars": 4,
                        "events": [
                            {"symbol": "Gm9", "start": 0.0, "duration": 4.0, "velocity": 80},
                            {"symbol": "Gm9/F", "start": 4.0, "duration": 4.0, "velocity": 78},
                            {"symbol": "Ebmaj7", "start": 8.0, "duration": 4.0, "velocity": 80},
                            {"symbol": "D7", "start": 12.0, "duration": 4.0, "velocity": 82},
                        ],
                    }
                },
                "clip_map": {"chords": "c_c"},
            },
        },
    }


def _make_round2_drums_808_payload() -> dict[str, Any]:
    shared_tracks = [
        {
            "id": "drums",
            "name": "SL_Drums_Core",
            "instrument_uri": "query:Drums#808%20Core%20Kit.adg",
            "volume_db": -4.0,
        },
        {
            "id": "bass808",
            "name": "SL_808_Sub",
            "instrument_uri": "query:Synths#Operator",
            "volume_db": -3.5,
        },
    ]
    return {
        "stage": "drums_808",
        "mode": "slots",
        "options": {
            "A": {
                "label": "稳健重拍",
                "tracks": shared_tracks,
                "patterns": {
                    "d_a": {
                        "kind": "drums",
                        "bars": 4,
                        "hits": {
                            "kick": [0.0, 2.75, 4.0, 6.75, 8.0, 10.75, 12.0, 14.5],
                            "clap": [2.0, 6.0, 10.0, 14.0],
                            "closed_hat": [i * 0.5 for i in range(32)],
                            "open_hat": [1.5, 9.5],
                        },
                    },
                    "b_a": {
                        "kind": "melodic",
                        "bars": 4,
                        "notes": [
                            {"pitch": "G1", "start": 0.0, "duration": 3.5, "velocity": 116},
                            {"pitch": "Eb1", "start": 4.0, "duration": 3.5, "velocity": 114},
                            {"pitch": "C1", "start": 8.0, "duration": 3.5, "velocity": 114},
                            {"pitch": "D1", "start": 12.0, "duration": 3.5, "velocity": 116},
                        ],
                    },
                },
                "clip_map": {"drums": "d_a", "bass808": "b_a"},
            },
            "B": {
                "label": "切分弹跳",
                "tracks": shared_tracks,
                "patterns": {
                    "d_b": {
                        "kind": "drums",
                        "bars": 4,
                        "hits": {
                            "kick": [0.0, 1.75, 3.0, 4.0, 5.75, 8.0, 9.75, 12.0, 14.25],
                            "clap": [2.0, 6.0, 10.0, 14.0],
                            "closed_hat": [i * 0.5 for i in range(32)],
                            "open_hat": [3.5, 11.5],
                        },
                    },
                    "b_b": {
                        "kind": "melodic",
                        "bars": 4,
                        "notes": [
                            {"pitch": "G1", "start": 0.0, "duration": 2.75, "velocity": 116},
                            {"pitch": "G1", "start": 2.75, "duration": 1.2, "velocity": 108},
                            {"pitch": "Eb1", "start": 4.0, "duration": 3.75, "velocity": 114},
                            {"pitch": "C1", "start": 8.0, "duration": 3.75, "velocity": 114},
                            {"pitch": "D1", "start": 12.0, "duration": 3.5, "velocity": 116},
                        ],
                    },
                },
                "clip_map": {"drums": "d_b", "bass808": "b_b"},
            },
            "C": {
                "label": "极简狠压",
                "tracks": shared_tracks,
                "patterns": {
                    "d_c": {
                        "kind": "drums",
                        "bars": 4,
                        "hits": {
                            "kick": [0.0, 4.0, 8.0, 12.0],
                            "clap": [2.0, 6.0, 10.0, 14.0],
                            "closed_hat": [i * 0.5 for i in range(32)],
                        },
                    },
                    "b_c": {
                        "kind": "melodic",
                        "bars": 4,
                        "notes": [
                            {"pitch": "G1", "start": 0.0, "duration": 3.9, "velocity": 120},
                            {"pitch": "Eb1", "start": 4.0, "duration": 3.9, "velocity": 118},
                            {"pitch": "C1", "start": 8.0, "duration": 3.9, "velocity": 118},
                            {"pitch": "D1", "start": 12.0, "duration": 3.75, "velocity": 120},
                        ],
                    },
                },
                "clip_map": {"drums": "d_c", "bass808": "b_c"},
            },
        },
    }


def _make_round3_lead_payload() -> dict[str, Any]:
    lead_track = [
        {
            "id": "lead",
            "name": "SL_Lead_Hero",
            "instrument_uri": "query:Synths#Drift",
            "volume_db": -6.0,
            "highpass_hz": 220.0,
        }
    ]
    return {
        "stage": "lead",
        "mode": "slots",
        "options": {
            "A": {
                "label": "歌唱式长短拖腔",
                "tracks": lead_track,
                "patterns": {
                    "l_a": {
                        "kind": "melodic",
                        "bars": 4,
                        "notes": [
                            {"pitch": "D5", "start": 0.0, "duration": 1.5, "velocity": 98},
                            {"pitch": "Bb4", "start": 1.5, "duration": 1.0, "velocity": 92},
                            {"pitch": "A4", "start": 2.5, "duration": 1.25, "velocity": 88},
                            {"pitch": "G4", "start": 4.0, "duration": 2.0, "velocity": 96},
                            {"pitch": "F4", "start": 6.0, "duration": 1.5, "velocity": 90},
                            {"pitch": "G4", "start": 8.0, "duration": 1.5, "velocity": 98},
                            {"pitch": "Bb4", "start": 9.5, "duration": 1.0, "velocity": 94},
                            {"pitch": "C5", "start": 10.5, "duration": 1.25, "velocity": 96},
                            {"pitch": "D5", "start": 12.0, "duration": 2.5, "velocity": 100},
                        ],
                    }
                },
                "clip_map": {"lead": "l_a"},
            },
            "B": {
                "label": "反拍切分记忆点",
                "tracks": lead_track,
                "patterns": {
                    "l_b": {
                        "kind": "melodic",
                        "bars": 4,
                        "notes": [
                            {"pitch": "D5", "start": 0.5, "duration": 0.5, "velocity": 102},
                            {"pitch": "C5", "start": 1.5, "duration": 0.5, "velocity": 94},
                            {"pitch": "Bb4", "start": 2.5, "duration": 1.0, "velocity": 96},
                            {"pitch": "G4", "start": 4.5, "duration": 0.5, "velocity": 96},
                            {"pitch": "Bb4", "start": 5.5, "duration": 1.25, "velocity": 94},
                            {"pitch": "D5", "start": 8.5, "duration": 0.5, "velocity": 102},
                            {"pitch": "Eb5", "start": 9.5, "duration": 0.75, "velocity": 100},
                            {"pitch": "D5", "start": 12.5, "duration": 1.5, "velocity": 98},
                        ],
                    }
                },
                "clip_map": {"lead": "l_b"},
            },
            "C": {
                "label": "快速琶音推进",
                "tracks": lead_track,
                "patterns": {
                    "l_c": {
                        "kind": "melodic",
                        "bars": 4,
                        "notes": [
                            {"pitch": p, "start": i * 0.5, "duration": 0.45, "velocity": 90}
                            for i, p in enumerate(
                                ["G4", "Bb4", "D5", "F5", "G5", "F5", "D5", "Bb4"] * 4
                            )
                        ],
                    }
                },
                "clip_map": {"lead": "l_c"},
            },
        },
    }


class TestCoCreateWorkflow(unittest.TestCase):
    def test_tracks_mode_audition_lock_slots_mode_and_expand(self) -> None:
        daw = FakeDawBackend(initial_tracks=["User_Vocal", "SL_OldSong_Pad"])
        session = CoCreateSession(
            title="SL_Midnight_CoCreate",
            genre="dark_synth_trap",
            bpm=124.0,
            key_root="G",
            scale="minor",
        )

        # Round 1: mode="tracks" + clear_all_managed=True 应清掉旧 SL_ 轨，绝对保护 User_Vocal
        r1 = audition_round_in_daw(
            session,
            _make_round1_chords_payload(),
            daw=daw,
            catalog_path="nonexistent.json",
            clear_all_managed=True,
        )
        self.assertEqual(r1["deleted_old_audition"], ["SL_OldSong_Pad"])
        names = [t["name"] for t in daw.tracks]
        self.assertIn("User_Vocal", names)
        self.assertEqual(
            names[1:],
            ["SL_Aud_A_Chords_Anchor", "SL_Aud_B_Chords_Anchor", "SL_Aud_C_Chords_Anchor"],
        )
        # 每条候选轨只落在对应的 Scene 行（0 / 1 / 2）
        self.assertEqual(list(daw.tracks[1]["clips"].keys()), [0])
        self.assertEqual(list(daw.tracks[2]["clips"].keys()), [1])
        self.assertEqual(list(daw.tracks[3]["clips"].keys()), [2])

        # Lock A -> 清理所有 SL_Aud_ 临时轨，正式落轨并铺满 Scene 0/1/2，且安全初混自动将和弦压到 <= -13.5 dB
        lock1 = lock_audition_choice(session, "A", daw=daw, catalog_path="nonexistent.json")
        self.assertEqual(lock1["locked_stage"], "chords")
        self.assertEqual([t["name"] for t in daw.tracks], ["User_Vocal", "SL_Chords_Anchor"])
        self.assertEqual(list(daw.tracks[1]["clips"].keys()), [0, 1, 2])
        self.assertLessEqual(daw.tracks[1]["mixer"]["volume_db"], -13.5)
        chords_base_db = daw.tracks[1]["mixer"]["volume_db"]

        # Round 2: mode="slots"（耦合 鼓+808 共用 2 条 SL_Aud_ 试听轨，已锁定和弦自动触发聚光灯临时压低 -3.5 dB）
        r2_res = audition_round_in_daw(
            session,
            _make_round2_drums_808_payload(),
            daw=daw,
            catalog_path="nonexistent.json",
        )
        names_r2 = [t["name"] for t in daw.tracks]
        self.assertEqual(
            names_r2,
            ["User_Vocal", "SL_Chords_Anchor", "SL_Aud_drums_808_Drums_Core", "SL_Aud_drums_808_808_Sub"],
        )
        self.assertEqual(list(daw.tracks[2]["clips"].keys()), [0, 1, 2])
        self.assertEqual(list(daw.tracks[3]["clips"].keys()), [0, 1, 2])
        self.assertAlmostEqual(daw.tracks[1]["mixer"]["volume_db"], chords_base_db - 3.5, places=2)
        self.assertAlmostEqual(r2_res["spotlight_backing_mix"]["SL_Chords_Anchor"], chords_base_db - 3.5, places=2)
        # 鼓组 <= -6.0 dB，808 <= -9.0 dB，防止总线顶爆
        self.assertLessEqual(daw.tracks[2]["mixer"]["volume_db"], -6.0)
        self.assertLessEqual(daw.tracks[3]["mixer"]["volume_db"], -9.0)

        # Lock B -> 清理 SL_Aud_，保留正式鼓组与 808，且已锁定和弦自动恢复标准初混音量
        lock2 = lock_audition_choice(session, "B", daw=daw, catalog_path="nonexistent.json")
        self.assertEqual(
            [t["name"] for t in daw.tracks],
            ["User_Vocal", "SL_Chords_Anchor", "SL_Drums_Core", "SL_808_Sub"],
        )
        self.assertAlmostEqual(daw.tracks[1]["mixer"]["volume_db"], chords_base_db, places=2)
        self.assertAlmostEqual(lock2["restored_mix"]["SL_Chords_Anchor"], chords_base_db, places=2)

        # Round 3: Lead 试听并锁定 A
        audition_round_in_daw(session, _make_round3_lead_payload(), daw=daw, catalog_path="nonexistent.json")
        lock_audition_choice(session, "A", daw=daw, catalog_path="nonexistent.json")

        # 一键展开为 40 小节工业级 BeatSpec，验证可干净编译且 0 作曲撞车错误
        expanded = expand_session_to_beat_spec(session)
        spec = parse_beat_spec(expanded)
        compiled = compile_beat(spec)
        self.assertEqual(int(compiled.total_beats // 4), 40)
        self.assertEqual(
            [s.name for s in spec.arrangement],
            ["Intro", "Hook_1", "Verse_A", "Verse_B", "Bridge_PreHook", "Hook_2", "Outro"],
        )
        # 验证 Hook 鼓组自动补了 Crash，Verse A 鼓组自动减法，且自动注入了 reverse_swell 过渡轨
        hook_drum_pid = spec.arrangement[1].clips["drums"]
        verse_a_drum_pid = spec.arrangement[2].clips["drums"]
        self.assertIn("crash", expanded["patterns"][hook_drum_pid]["hits"])
        self.assertNotIn("open_hat", expanded["patterns"][verse_a_drum_pid]["hits"])
        self.assertIn("sl_auto_riser", spec.arrangement[0].clips)
        self.assertIn("sl_auto_riser", spec.arrangement[4].clips)

        lint_issues = lint_composition(spec, compiled)
        self.assertEqual([i for i in lint_issues if i.severity == "error"], [])

    def test_session_persistence_and_cli_dry_run_cycle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            session_file = tmp_dir / "session.json"
            r1_file = tmp_dir / "r1.json"
            out_file = tmp_dir / "expanded.json"
            r1_file.write_text(json.dumps(_make_round1_chords_payload(), ensure_ascii=False), encoding="utf-8")

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = main(
                    [
                        "audition",
                        str(r1_file),
                        "--session",
                        str(session_file),
                        "--fresh",
                        "--dry-run",
                        "--catalog",
                        "nonexistent.json",
                    ]
                )
            self.assertEqual(rc, 0)
            self.assertTrue(json.loads(buf.getvalue())["dry_run"])

            loaded = load_session(session_file)
            self.assertIsNotNone(loaded.active_audition)
            save_session(loaded, session_file)

            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = main(
                    [
                        "lock",
                        "B",
                        "--session",
                        str(session_file),
                        "--dry-run",
                        "--catalog",
                        "nonexistent.json",
                    ]
                )
            self.assertEqual(rc2, 0)
            self.assertEqual(json.loads(buf2.getvalue())["choice"], "B")

            buf3 = io.StringIO()
            with redirect_stdout(buf3):
                rc3 = main(
                    [
                        "expand",
                        "--session",
                        str(session_file),
                        "--out",
                        str(out_file),
                        "--catalog",
                        "nonexistent.json",
                    ]
                )
            self.assertEqual(rc3, 0)
            exp_data = json.loads(buf3.getvalue())
            self.assertEqual(exp_data["total_bars"], 40)
            self.assertTrue(out_file.exists())

    def test_closed_loop_auto_level_converges_loud_pad_and_quiet_lead(self) -> None:
        daw = FakeDawBackend(initial_tracks=["1-MIDI"])
        # 模拟真实痛点：Pad 挂了饱和插件暗中 +11 dB，单音 Lead 偏轻 -6 dB
        daw.raw_gain_bias_db = {
            "SL_Chords_Anchor": 11.0,
            "SL_Aud_lead_Lead_Hero": -6.0,
        }
        session = CoCreateSession(
            title="SL_Level_Test",
            genre="dark_synth_trap",
            bpm=136.0,
            key_root="F#",
            scale="minor",
        )
        audition_round_in_daw(session, _make_round1_chords_payload(), daw=daw, catalog_path="nonexistent.json")
        lock_audition_choice(session, "A", daw=daw, catalog_path="nonexistent.json")
        audition_round_in_daw(session, _make_round3_lead_payload(), daw=daw, catalog_path="nonexistent.json")

        rep = auto_level_cocreate_session(session, daw, spotlight=True, iterations=3, sample_sec=0.0)
        self.assertTrue(rep["calibrated"])
        self.assertFalse(daw.playing)
        # 收敛后：试听主角 Lead 真实表头峰值必须明显高于背景 Pad，并靠近各自目标值
        pad_info = rep["tracks"]["SL_Chords_Anchor"]
        lead_info = rep["tracks"]["SL_Aud_lead_Lead_Hero"]
        self.assertAlmostEqual(pad_info["measured_peak"], 0.44, delta=0.04)
        self.assertAlmostEqual(lead_info["measured_peak"], 0.74, delta=0.04)
        self.assertGreater(lead_info["measured_peak"], pad_info["measured_peak"] + 0.25)


if __name__ == "__main__":
    unittest.main()
