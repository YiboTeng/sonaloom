"""商业复调动机基因库（Motif Vault）与 CLI 单元测试。"""

from __future__ import annotations

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import unittest

from sonaloom.cli import main
from sonaloom.motif import instantiate_motif, list_motifs, load_motif_vault

ROOT = Path(__file__).resolve().parent.parent
VAULT_PATH = ROOT / "knowledge/motifs/dark_synth_trap_motifs.json"


class TestMotifVault(unittest.TestCase):
    def test_load_and_instantiate_all_polyphonic_motifs(self) -> None:
        vault = load_motif_vault(VAULT_PATH)
        self.assertGreaterEqual(len(vault), 6)

        for mid in vault:
            pat = instantiate_motif(
                mid,
                key_root="F#",
                scale="minor",
                bars=8,
                variation="octave_lift_second_half",
                leave_end_beats=1.5,
                path=VAULT_PATH,
            )
            self.assertEqual(pat["kind"], "melodic")
            self.assertEqual(pat["bars"], 8)
            self.assertFalse(pat["modifiers"]["snap_to_scale"])
            self.assertGreater(len(pat["notes"]), 16)
            # 验证留白截断生效（第 8 小节最后 1.5 拍留给 808 弹跳）
            self.assertTrue(all(n["start"] < 30.5 for n in pat["notes"]))
            # 验证复调母题具备同一拍点多声部，滑音单音母题具备 glide 标记
            if vault[mid].get("synth_gesture") == "glide_mono":
                self.assertTrue(any(n.get("glide") for n in pat["notes"]))
            elif vault[mid].get("role") in ("poly_riff", "top_hook", "hero_keys"):
                starts = [n["start"] for n in pat["notes"]]
                self.assertLess(len(set(starts)), len(starts))

    def test_chord_aware_alignment_eliminates_hard_clashes(self) -> None:
        chords = [
            {"symbol": "F#m9", "start": 0.0, "duration": 8.0},
            {"symbol": "F#m9/E", "start": 8.0, "duration": 8.0},
            {"symbol": "Dmaj7", "start": 16.0, "duration": 8.0},
            {"symbol": "C#m7", "start": 24.0, "duration": 4.0},
            {"symbol": "Dmaj7", "start": 28.0, "duration": 4.0},
        ]
        # walkem_dark_minor_ostinato 含 b6 (D)，在 C#m7 (24..28) 上原本会与根音 C# 发生小二度硬撞车
        pat = instantiate_motif(
            "walkem_dark_minor_ostinato",
            key_root="F#",
            scale="minor",
            bars=8,
            chord_events=chords,
            chord_bars=8,
            path=VAULT_PATH,
        )
        # 在 C#m7 小节（24..28）中，绝不能再出现与根音 C#(pc=1) 撞车的 D(pc=2)
        c_sharp_bar_pcs = {n["pitch"] % 12 for n in pat["notes"] if 24.0 <= n["start"] < 28.0}
        self.assertNotIn(2, c_sharp_bar_pcs)

    def test_sparse_hook_variation_reduces_first_half_density(self) -> None:
        full = instantiate_motif("niagara_two_register_ostinato", bars=8, variation="original", path=VAULT_PATH)
        sparse = instantiate_motif("niagara_two_register_ostinato", bars=8, variation="sparse_hook", path=VAULT_PATH)
        full_first = [n for n in full["notes"] if n["start"] < 16.0]
        sparse_first = [n for n in sparse["notes"] if n["start"] < 16.0]
        self.assertLess(len(sparse_first), len(full_first))

    def test_cli_motif_list_and_instantiate(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["motif", "list", "--vault", str(VAULT_PATH), "--tag", "rage"])
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertGreaterEqual(data["count"], 2)

        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            rc2 = main(
                [
                    "motif",
                    "instantiate",
                    "callback_octave_sweep_riff",
                    "--key",
                    "G",
                    "--bars",
                    "8",
                    "--vault",
                    str(VAULT_PATH),
                ]
            )
        self.assertEqual(rc2, 0)
        pat = json.loads(buf2.getvalue())
        self.assertEqual(pat["bars"], 8)
        self.assertGreater(len(pat["notes"]), 20)


if __name__ == "__main__":
    unittest.main()
