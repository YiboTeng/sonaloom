"""SonaLoom 命令行入口（CLI）。"""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys
from typing import Sequence

from sonaloom import __version__
from sonaloom.bridge import AbletonMcpAdapter, render_beat_to_daw, tweak_track_in_place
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
from sonaloom.verify import analyze_beat_wav, audit_live_meters, trigger_live_export_dialog


def _parse_kv_pairs(raw_items: Sequence[str]) -> dict[str, float]:
    """将 ['Mix=0.25', 'Decay=0.3'] 解析为参数字典。"""
    parsed: dict[str, float] = {}
    for item in raw_items:
        key, value = item.split("=", 1)
        parsed[key.strip()] = float(value.strip())
    return parsed


def _parse_sends(raw_items: Sequence[str]) -> dict[int, float]:
    """将 ['0:0.25', '1:0.15'] 解析为 Return 发送量字典。"""
    parsed: dict[int, float] = {}
    for item in raw_items:
        idx, value = item.split(":", 1)
        parsed[int(idx.strip())] = float(value.strip())
    return parsed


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

    # 1. render：支持整曲渲染、自动解析 catalog:// 及 --only-track 单轨精准替换
    render_p = subparsers.add_parser("render", help="读取 BeatSpec JSON 并渲染到 Ableton Live 11")
    render_p.add_argument("spec_path", help="BeatSpec JSON 文件路径")
    render_p.add_argument("--catalog", default=str(DEFAULT_CATALOG_PATH), help="资产索引 JSON 路径")
    render_p.add_argument("--host", default="127.0.0.1")
    render_p.add_argument("--port", type=int, default=9877)
    render_p.add_argument(
        "--only-track",
        action="append",
        default=[],
        help="仅删除并重建指定 track id 对应的 SL_ 轨道（可重复传入多个）",
    )
    render_p.add_argument("--dry-run", action="store_true", help="离线解析并编译，不连接 Live 11")
    render_p.add_argument("--keep-existing", action="store_true", help="保留已有 SL_ 轨道")
    render_p.add_argument("--play", action="store_true", help="渲染完成后自动开始播放")

    # 2. tweak：原地热更新混音参数或效果器旋钮（不删轨、不打断播放）
    tweak_p = subparsers.add_parser("tweak", help="原地热更新指定轨道的混音或插件旋钮（0.1 秒生效）")
    tweak_p.add_argument("track_name", help="目标轨道名称（如 SL_Lead_SawStack）")
    tweak_p.add_argument("--host", default="127.0.0.1")
    tweak_p.add_argument("--port", type=int, default=9877)
    tweak_p.add_argument("--volume-db", type=float, default=None, help="目标音量（dB）")
    tweak_p.add_argument("--pan", type=float, default=None, help="声像（-1.0 ~ 1.0）")
    tweak_p.add_argument("--mute", action="store_true", default=None, help="静音该轨道")
    tweak_p.add_argument("--unmute", action="store_true", help="取消静音该轨道")
    tweak_p.add_argument("--send", action="append", default=[], help="Return 发送量（格式 index:value，如 0:0.25）")
    tweak_p.add_argument("--device", type=int, default=None, help="目标设备索引（0=音源，1+=效果器）")
    tweak_p.add_argument("--param", action="append", default=[], help="设备参数覆写（格式 Name=Value，如 Mix=0.25）")

    # 3. verify：纯伴奏 WAV 频谱体检 / 在线电平快查 / 可选 AppleScript 导出弹窗兜底
    verify_p = subparsers.add_parser("verify", help="伴奏健康体检（WAV 频谱相位分析或在线电平快查）")
    verify_p.add_argument("wav_path", nargs="?", default=None, help="从 Live 11 导出的立体声 WAV 文件路径")
    verify_p.add_argument(
        "--mode",
        choices=["vocal_ready_beat", "full_instrumental"],
        default="vocal_ready_beat",
        help="体检模式：贴唱伴奏（检查中频留白）或纯享电子",
    )
    verify_p.add_argument("--live-meters", action="store_true", help="采样实时电平表快速排查哑巴轨/削顶轨")
    verify_p.add_argument("--duration", type=float, default=2.0, help="在线电平采样时长（秒）")
    verify_p.add_argument("--trigger-export", action="store_true", help="可选兜底：通过 AppleScript 发送 Cmd+Shift+R 打开导出弹窗")
    verify_p.add_argument("--host", default="127.0.0.1")
    verify_p.add_argument("--port", type=int, default=9877)

    # 4. catalog：本机音色与采样资产图谱管理
    catalog_p = subparsers.add_parser("catalog", help="管理本机音色与采样资产图谱")
    catalog_sub = catalog_p.add_subparsers(dest="catalog_cmd")

    scan_p = catalog_sub.add_parser("scan", help="扫描本机 Live 11 音色、VST3 与本地采样目录")
    scan_p.add_argument("--host", default="127.0.0.1")
    scan_p.add_argument("--port", type=int, default=9877)
    scan_p.add_argument("--sample-dir", action="append", default=[])
    scan_p.add_argument("--probe-macros", action="store_true")
    scan_p.add_argument("--out", default=str(DEFAULT_CATALOG_PATH))
    scan_p.add_argument("--curated-out", default=str(DEFAULT_CURATED_PATH))

    list_p = catalog_sub.add_parser("list", help="按分类或标签查看精选/全量资产索引")
    list_p.add_argument("--catalog", default=str(DEFAULT_CURATED_PATH))
    list_p.add_argument("--category", default="")
    list_p.add_argument("--tag", default="")

    cal_p = catalog_sub.add_parser("calibrate", help="使用 YIN 算法检测单个 808/单音采样基频")
    cal_p.add_argument("audio_path")

    return parser


def _handle_catalog(args: argparse.Namespace) -> int:
    if args.catalog_cmd == "scan":
        daw = AbletonMcpAdapter(host=args.host, port=args.port)
        full = scan_live_catalog(daw, sample_dirs=args.sample_dir, probe_user_macros=args.probe_macros)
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
        entries = [
            {
                "ref": f"catalog://{e.id}",
                "name": e.name,
                "category": e.category,
                "source": e.source,
                "tags": list(e.tags),
                "macros": list(e.macros),
            }
            for e in catalog.assets.values()
            if (not args.category or e.category == args.category)
            and (not args.tag or args.tag in e.tags)
        ]
        print(json.dumps({"count": len(entries), "assets": entries}, ensure_ascii=False, indent=2))
        return 0

    if args.catalog_cmd == "calibrate":
        print(json.dumps(asdict(detect_sample_pitch(args.audio_path)), ensure_ascii=False, indent=2))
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
            "status": "iteration_5_ready",
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    if args.command == "catalog":
        return _handle_catalog(args)

    if args.command == "tweak":
        daw = AbletonMcpAdapter(host=args.host, port=args.port)
        mute_val = False if args.unmute else args.mute
        result = tweak_track_in_place(
            daw,
            args.track_name,
            volume_db=args.volume_db,
            panning=args.pan,
            mute=mute_val,
            sends=_parse_sends(args.send) if args.send else None,
            device_index=args.device,
            device_params=_parse_kv_pairs(args.param) if args.param else None,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    if args.command == "verify":
        if args.trigger_export:
            print(json.dumps(trigger_live_export_dialog(), ensure_ascii=False, indent=2))
            return 0
        if args.live_meters:
            daw = AbletonMcpAdapter(host=args.host, port=args.port)
            report = audit_live_meters(daw, duration_sec=args.duration)
            print(json.dumps(asdict(report), ensure_ascii=False, indent=2))
            return 0
        if args.wav_path:
            report = analyze_beat_wav(args.wav_path, mode=args.mode)
            print(json.dumps(asdict(report), ensure_ascii=False, indent=2))
            return 0
        parser.parse_args(["verify", "--help"])
        return 1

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
                "only_track_ids": args.only_track or None,
                "tracks": [
                    {
                        "id": t.spec.id,
                        "name": t.spec.name,
                        "instrument_uri": t.spec.instrument_uri,
                        "highpass_hz": t.spec.highpass_hz,
                        "lowpass_hz": t.spec.lowpass_hz,
                        "sends": t.spec.sends,
                        "clips": len(t.clips),
                        "notes": sum(len(c.notes) for c in t.clips),
                    }
                    for t in compiled.tracks
                    if not args.only_track or t.spec.id in set(args.only_track)
                ],
            }
            print(json.dumps(summary, ensure_ascii=False, indent=2))
            return 0

        daw = AbletonMcpAdapter(host=args.host, port=args.port)
        result = render_beat_to_daw(
            compiled,
            daw,
            replace_managed=not args.keep_existing,
            only_track_ids=args.only_track or None,
            auto_play=args.play,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
