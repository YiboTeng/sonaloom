"""SonaLoom 命令行入口（CLI）。"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Sequence

from sonaloom import __version__
from sonaloom.bridge import AbletonMcpAdapter, render_beat_to_daw
from sonaloom.music import compile_beat
from sonaloom.spec import load_beat_spec


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sonaloom",
        description="面向 Ableton Live 11 的 AI 嘻哈/电子自动编曲 CLI",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    subparsers = parser.add_subparsers(dest="command")
    subparsers.add_parser("info", help="以 JSON 输出项目运行环境与当前状态")

    render_parser = subparsers.add_parser(
        "render",
        help="读取标准 BeatSpec JSON 文件并渲染到 Ableton Live 11",
    )
    render_parser.add_argument("spec_path", help="BeatSpec JSON 文件路径")
    render_parser.add_argument("--host", default="127.0.0.1", help="Ableton 驱动监听地址")
    render_parser.add_argument("--port", type=int, default=9877, help="Ableton 驱动监听端口")
    render_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="仅离线编译 BeatSpec 并打印摘要，不连接 Ableton Live",
    )
    render_parser.add_argument(
        "--keep-existing",
        action="store_true",
        help="保留工程中已有的 SL_ 轨道（默认渲染前自动清理旧 SL_ 轨道）",
    )
    render_parser.add_argument(
        "--play",
        action="store_true",
        help="渲染完成后自动开始播放",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "info":
        payload = {
            "project": "sonaloom",
            "version": __version__,
            "target_daw": "Ableton Live 11 Suite (macOS)",
            "python": sys.version.split()[0],
            "status": "iteration_1_ready",
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    if args.command == "render":
        spec = load_beat_spec(args.spec_path)
        compiled = compile_beat(spec)
        if args.dry_run:
            summary = {
                "title": compiled.title,
                "genre": compiled.genre,
                "bpm": compiled.bpm,
                "total_bars": int(compiled.total_beats // 4),
                "locators": [{"name": loc.name, "beat": loc.beat} for loc in compiled.locators],
                "tracks": [
                    {
                        "id": t.spec.id,
                        "name": t.spec.name,
                        "clips": len(t.clips),
                        "notes": sum(len(c.notes) for c in t.clips),
                        "placements": len(t.placements),
                    }
                    for t in compiled.tracks
                ],
            }
            print(json.dumps(summary, ensure_ascii=False, indent=2))
            return 0

        daw = AbletonMcpAdapter(host=args.host, port=args.port)
        result = render_beat_to_daw(
            compiled,
            daw,
            replace_managed=not args.keep_existing,
            auto_play=args.play,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
