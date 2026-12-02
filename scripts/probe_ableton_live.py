#!/usr/bin/env python3
"""用于验证 Ableton Live 11 驱动连通性的轻量探测脚本。"""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json

from sonaloom.bridge import AbletonMcpAdapter, MidiNote


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="探测 Ableton Live 11 桥接连通性")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=9877)
    parser.add_argument("--mode", choices=["ping", "demo"], default="ping")
    args = parser.parse_args(argv)

    daw = AbletonMcpAdapter(host=args.host, port=args.port)
    result: dict[str, object] = {
        "driver": asdict(daw.handshake()),
        "session": asdict(daw.get_session_info()),
    }

    if args.mode == "demo":
        daw.set_tempo(140.0)
        track_index = daw.create_midi_track(name="SonaLoom_Adapter_Demo")
        daw.load_browser_item(track_index, "query:Synths#Electric")
        daw.create_clip(track_index, clip_index=0, length_beats=16.0, name="Chords_4Bar")

        # 4 小节和弦进行：F#m9 -> Dmaj7 -> Bm9 -> C#m7（带轻微扫弦错拍）
        chords = [
            (0.0, [54, 57, 61, 64, 68]),
            (4.0, [50, 54, 57, 61, 64]),
            (8.0, [47, 50, 54, 57, 61]),
            (12.0, [49, 52, 56, 59, 64]),
        ]
        notes = [
            MidiNote(pitch=pitch, start_time=round(beat + idx * 0.015, 4), duration=3.8, velocity=82)
            for beat, pitches in chords
            for idx, pitch in enumerate(pitches)
        ]
        note_count = daw.add_notes(track_index, clip_index=0, notes=notes)
        daw.duplicate_clip_to_arrangement(track_index, clip_index=0, destination_beat=0.0)
        daw.switch_to_arrangement_view()
        result["demo"] = {"track_index": track_index, "note_count": note_count}

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
