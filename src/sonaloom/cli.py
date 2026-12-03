"""SonaLoom 命令行入口（CLI）。"""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys
from typing import Sequence

from sonaloom import __version__
from sonaloom.bridge import AbletonMcpAdapter, render_beat_to_daw
from sonaloom.catalog import (
    DEFAULT_CATALOG_PATH,
    DEFAULT_CURATED_PATH,
    build_curated_catalog,
    detect_sample_pitch,
    load_catalog,
    resolve_beat_spec_assets,
    save_catalog,
    scan_live_catalog,
)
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

    # 渲染命令：支持自动解析 catalog:// 语义资产引用
    render_parser = subparsers.add_parser(
        "render",
        help="读取标准 BeatSpec JSON 文件并渲染到 Ableton Live 11",
    )
    render_parser.add_argument("spec_path", help="BeatSpec JSON 文件路径")
    render_parser.add_argument(
        "--catalog",
        default=str(DEFAULT_CATALOG_PATH),
        help="用于解析 catalog:// 引用的资产索引 JSON 路径",
    )
    render_parser.add_argument("--host", default="127.0.0.1", help="Ableton 驱动监听地址")
    render_parser.add_argument("--port", type=int, default=9877, help="Ableton 驱动监听端口")
    render_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="仅离线解析与编译 BeatSpec 并打印摘要，不连接 Ableton Live",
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

    # 资产图谱管理子命令：scan / list / calibrate
    catalog_parser = subparsers.add_parser("catalog", help="管理本机音色与采样资产图谱")
    catalog_sub = catalog_parser.add_subparsers(dest="catalog_cmd")

    scan_p = catalog_sub.add_parser("scan", help="扫描本机 Live 11 音色、VST3 与本地采样目录")
    scan_p.add_argument("--host", default="127.0.0.1", help="Ableton 驱动监听地址")
    scan_p.add_argument("--port", type=int, default=9877, help="Ableton 驱动监听端口")
    scan_p.add_argument(
        "--sample-dir",
        action="append",
        default=[],
        help="可选的外部本地采样目录（可重复传入多个）",
    )
    scan_p.add_argument(
        "--probe-macros",
        action="store_true",
        help="自动在临时 SL_Probe_Rack 轨探测用户 .adg 的 Macro 旋钮名",
    )
    scan_p.add_argument("--out", default=str(DEFAULT_CATALOG_PATH), help="全量索引输出路径")
    scan_p.add_argument("--curated-out", default=str(DEFAULT_CURATED_PATH), help="精选视图输出路径")

    list_p = catalog_sub.add_parser("list", help="按分类或标签查看精选/全量资产索引")
    list_p.add_argument("--catalog", default=str(DEFAULT_CURATED_PATH), help="索引文件路径")
    list_p.add_argument("--category", default="", help="按分类筛选（如 drums / bass / fx）")
    list_p.add_argument("--tag", default="", help="按语义标签筛选（如 808 / reese / reverb）")

    cal_p = catalog_sub.add_parser("calibrate", help="使用 YIN 算法检测单个 808/单音采样基频")
    cal_p.add_argument("audio_path", help="待检测的 .wav / .aiff / .flac 音频文件路径")

    return parser


def _handle_catalog(args: argparse.Namespace) -> int:
    if args.catalog_cmd == "scan":
        daw = AbletonMcpAdapter(host=args.host, port=args.port)
        full = scan_live_catalog(
            daw,
            sample_dirs=args.sample_dir,
            probe_user_macros=args.probe_macros,
        )
        curated = build_curated_catalog(full)
        full_path = save_catalog(full, args.out)
        curated_path = save_catalog(curated, args.curated_out)
        print(
            json.dumps(
                {
                    "full_catalog": str(full_path),
                    "full_count": len(full.assets),
                    "curated_catalog": str(curated_path),
                    "curated_count": len(curated.assets),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    if args.catalog_cmd == "list":
        catalog = load_catalog(args.catalog)
        entries = []
        for entry in catalog.assets.values():
            if args.category and entry.category != args.category:
                continue
            if args.tag and args.tag not in entry.tags:
                continue
            entries.append(
                {
                    "ref": f"catalog://{entry.id}",
                    "name": entry.name,
                    "category": entry.category,
                    "source": entry.source,
                    "tags": list(entry.tags),
                    "macros": list(entry.macros),
                }
            )
        print(json.dumps({"count": len(entries), "assets": entries}, ensure_ascii=False, indent=2))
        return 0

    if args.catalog_cmd == "calibrate":
        cal = detect_sample_pitch(args.audio_path)
        print(json.dumps(asdict(cal), ensure_ascii=False, indent=2))
        return 0

    return 1


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "info":
        payload = {
            "project": "sonaloom",
            "version": __version__,
            "target_daw": "Ableton Live 11 Suite (macOS)",
            "python": sys.version.split()[0],
            "status": "iteration_2_ready",
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    if args.command == "catalog":
        return _handle_catalog(args)

    if args.command == "render":
        spec = load_beat_spec(args.spec_path)
        catalog_path = Path(args.catalog)
        if catalog_path.exists():
            spec = resolve_beat_spec_assets(spec, load_catalog(catalog_path))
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
                        "instrument_uri": t.spec.instrument_uri,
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
