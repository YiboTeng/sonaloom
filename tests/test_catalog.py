"""本机音色资产图谱扫描、808 YIN 基频标定与 catalog:// 解析单元测试。"""

from __future__ import annotations

import math
from pathlib import Path
import tempfile
import unittest

import numpy as np
import soundfile as sf

from sonaloom.bridge import BrowserItem, DeviceInfo, DeviceParameter
from sonaloom.catalog import (
    build_curated_catalog,
    detect_sample_pitch,
    load_catalog,
    resolve_asset_uri,
    resolve_beat_spec_assets,
    save_catalog,
    scan_live_catalog,
)
from sonaloom.spec import parse_beat_spec


class FakeCatalogDaw:
    """内存模拟 DawBackend，提供浏览器目录树与临时轨 Macro 探测响应。"""

    def __init__(self) -> None:
        self.tree: dict[str, list[BrowserItem]] = {
            "drums": [
                BrowserItem("808 Core Kit.adg", "query:Drums#FileId_4197", False, True),
                BrowserItem("Random Kit.adg", "query:Drums#FileId_9999", False, True),
            ],
            "sounds/Bass": [
                BrowserItem("Hip-Hop Sub Bass.adg", "query:Sounds#Bass:FileId_4093", False, True),
            ],
            "sounds/Synth Keys": [],
            "sounds/Piano & Keys": [],
            "sounds/Synth Lead": [
                BrowserItem("Saw Stack.adv", "query:Sounds#Synth%20Lead:FileId_4941", False, True),
            ],
            "sounds/Pad": [],
            "audio_effects/EQ & Filters": [
                BrowserItem("EQ Eight", "query:AudioFx#EQ%20&%20Filters:EQ%20Eight", False, True),
            ],
            "audio_effects/Drive & Color": [],
            "audio_effects/Dynamics": [],
            "audio_effects/Delay & Loop": [],
            "audio_effects/Reverb & Resonance": [],
            "plugins/VST3": [
                BrowserItem("Xfer Records", "query:Plugins#VST3:Xfer%20Records", True, False),
                BrowserItem("Valhalla DSP, LLC", "query:Plugins#VST3:Valhalla%20DSP,%20LLC", True, False),
            ],
            "plugins/VST3/Xfer Records": [
                BrowserItem("Serum", "query:Plugins#VST3:Xfer%20Records:Serum", False, True),
                BrowserItem("OTT", "query:Plugins#VST3:Xfer%20Records:OTT", False, True),
            ],
            "plugins/VST3/Valhalla DSP, LLC": [
                BrowserItem(
                    "ValhallaVintageVerb",
                    "query:Plugins#VST3:Valhalla%20DSP,%20LLC:ValhallaVintageVerb",
                    False,
                    True,
                ),
            ],
            "user_library/Presets": [
                BrowserItem("SonaLoom", "query:UserLibrary#Presets:SonaLoom", True, False),
            ],
            "user_library/Presets/SonaLoom": [
                BrowserItem("Yeat_Rage_Lead.adg", "query:UserLibrary#FileId_8888", False, True),
            ],
        }
        self.deleted_prefixes: list[str] = []

    def list_browser_items(self, path: str) -> list[BrowserItem]:
        return self.tree.get(path, [])

    def create_midi_track(self, name: str | None = None, index: int = -1) -> int:
        return 0

    def load_browser_item(self, track_index: int, item_uri: str) -> dict[str, bool]:
        return {"loaded": True}

    def get_device_chain(self, track_index: int) -> list[DeviceInfo]:
        return [
            DeviceInfo(
                index=0,
                name="Yeat_Rage_Lead",
                class_name="InstrumentGroupDevice",
                parameters=(
                    DeviceParameter(0, "Device On", 1.0, 0.0, 1.0),
                    DeviceParameter(1, "Cutoff", 0.65, 0.0, 1.0),
                    DeviceParameter(2, "Glide", 0.20, 0.0, 1.0),
                ),
            )
        ]

    def delete_tracks_by_prefix(self, prefix: str = "SL_") -> list[str]:
        self.deleted_prefixes.append(prefix)
        return [prefix]


class TestSoundCatalog(unittest.TestCase):
    def test_yin_pitch_calibration_for_detuned_808_wav(self) -> None:
        # 合成 1 秒 F#1 (MIDI 30) 偏高 +18 音分的 808 正弦低频采样验证 YIN 精度
        sr = 48000
        target_midi = 30.18
        freq_hz = 440.0 * (2.0 ** ((target_midi - 69.0) / 12.0))
        t = np.linspace(0.0, 1.0, sr, endpoint=False, dtype=np.float32)
        envelope = np.exp(-2.0 * t).astype(np.float32)
        wave = 0.8 * np.sin(2.0 * math.pi * freq_hz * t) * envelope

        with tempfile.TemporaryDirectory() as tmp:
            wav_path = Path(tmp) / "spinz_808_test.wav"
            sf.write(str(wav_path), wave, sr)
            cal = detect_sample_pitch(wav_path)

        self.assertEqual(cal.root_note, "F#1")
        self.assertEqual(cal.root_midi, 30)
        self.assertLess(abs(cal.cents_offset - 18.0), 6.0)
        self.assertEqual(cal.transpose_to_c, -6)
        self.assertLess(abs(cal.detune_cents - (-18.0)), 6.0)

    def test_scan_curate_save_load_and_resolve_catalog_refs(self) -> None:
        daw = FakeCatalogDaw()
        with tempfile.TemporaryDirectory() as tmp:
            sample_dir = Path(tmp) / "samples"
            sample_dir.mkdir()
            # 放入一个 C1 (32.703Hz) 808 样本验证外部目录扫描与基频自动标定
            sr = 48000
            t = np.linspace(0.0, 0.8, int(sr * 0.8), endpoint=False, dtype=np.float32)
            sf.write(str(sample_dir / "zay_808_clean.wav"), 0.7 * np.sin(2.0 * math.pi * 65.406 * t), sr)

            full = scan_live_catalog(daw, sample_dirs=[sample_dir], probe_user_macros=True)
            curated = build_curated_catalog(full)

            self.assertIn("drums/808_core_kit", full.assets)
            self.assertIn("drums/random_kit", full.assets)
            self.assertNotIn("drums/random_kit", curated.assets)
            # 用户自定义 .adg 与本地采样必须自动保留在精选视图中
            self.assertIn("user_rack/yeat_rage_lead", curated.assets)
            self.assertEqual(curated.assets["user_rack/yeat_rage_lead"].macros, ("Cutoff", "Glide"))
            self.assertIn("sample/zay_808_clean", curated.assets)
            self.assertEqual(curated.assets["sample/zay_808_clean"].pitch.root_note, "C2")
            self.assertEqual(daw.deleted_prefixes, ["SL_Probe_Rack"])

            catalog_file = save_catalog(full, Path(tmp) / "sound-catalog.json")
            reloaded = load_catalog(catalog_file)

            self.assertEqual(
                resolve_asset_uri("catalog://drums/808_core_kit", reloaded),
                "query:Drums#FileId_4197",
            )
            self.assertEqual(
                resolve_asset_uri("query:Raw#Passthrough", reloaded),
                "query:Raw#Passthrough",
            )

            spec = parse_beat_spec(
                {
                    "schema_version": "1.0",
                    "title": "Resolve_Test",
                    "genre": "synth_trap",
                    "bpm": 144.0,
                    "key_root": "C#",
                    "scale": "minor",
                    "tracks": [
                        {
                            "id": "lead",
                            "name": "SL_Lead",
                            "instrument_uri": "catalog://user_rack/yeat_rage_lead",
                            "effects": [{"uri": "catalog://fx/ott", "params": {"Depth": 0.3}}],
                        }
                    ],
                    "patterns": {
                        "p1": {"kind": "melodic", "bars": 1, "notes": [{"pitch": "C#4", "start": 0.0, "duration": 1.0}]}
                    },
                    "arrangement": [{"name": "Intro", "bars": 1, "clips": {"lead": "p1"}}],
                }
            )
            resolved_spec = resolve_beat_spec_assets(spec, reloaded)
            self.assertEqual(resolved_spec.tracks[0].instrument_uri, "query:UserLibrary#FileId_8888")
            self.assertEqual(resolved_spec.tracks[0].effects[0].uri, "query:Plugins#VST3:Xfer%20Records:OTT")


if __name__ == "__main__":
    unittest.main()
