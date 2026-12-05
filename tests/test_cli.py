"""SonaLoom CLI 与标准 JSON BeatSpec 离线编译冒烟测试。"""

from __future__ import annotations

import io
import json
from pathlib import Path
import unittest
from contextlib import redirect_stdout

from sonaloom import __version__
from sonaloom.cli import main

ROOT = Path(__file__).resolve().parent.parent


class TestCli(unittest.TestCase):
    def test_info_command_outputs_valid_json(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["info"])
        self.assertEqual(code, 0)
        data = json.loads(buf.getvalue())
        self.assertEqual(data["project"], "sonaloom")
        self.assertEqual(data["version"], __version__)
        self.assertEqual(data["status"], "iteration_6_ready")

    def test_render_dry_run_for_synth_trap_and_drill_specs(self) -> None:
        catalog_path = ROOT / "knowledge/catalog/sound-catalog.json"
        for rel_path, expected_genre, expected_bars in (
            ("knowledge/examples/synth_trap_don_yeat.json", "synth_trap", 16),
            ("knowledge/examples/synth_trap_octane_yeat.json", "synth_trap_octane_yeat", 28),
            ("knowledge/examples/drill_uk_dark.json", "drill", 16),
        ):
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = main(
                    [
                        "render",
                        str(ROOT / rel_path),
                        "--catalog",
                        str(catalog_path),
                        "--dry-run",
                    ]
                )
            self.assertEqual(code, 0)
            data = json.loads(buf.getvalue())
            self.assertEqual(data["genre"], expected_genre)
            self.assertEqual(data["total_bars"], expected_bars)
            self.assertTrue(all(t["name"].startswith("SL_") for t in data["tracks"]))


if __name__ == "__main__":
    unittest.main()
