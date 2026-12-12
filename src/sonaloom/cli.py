"""SonaLoom 命令行入口（CLI）。"""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys
from typing import Sequence

from sonaloom import __version__
from sonaloom.audio import prepare_generated_audio_assets
from sonaloom.audio_flip import (
    build_music_model_prompts,
    calibrate_flipped_mix_in_daw,
    flip_audio_files,
)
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
from sonaloom.cocreate import (
    CoCreateSession,
    DEFAULT_SESSION_PATH,
    audition_round_in_daw,
    auto_level_cocreate_session,
    expand_session_to_beat_spec,
    load_session,
    lock_audition_choice,
    save_session,
)
from sonaloom.motif import (
    DEFAULT_MOTIF_VAULT_PATH,
    extract_chord_timeline_from_session,
    instantiate_motif,
    list_motifs,
)
from sonaloom.music import compile_beat, lint_composition
from sonaloom.spec import load_beat_spec, parse_beat_spec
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

    # 5. audition：人机交互共创（首选推荐模式）—— 向 Session View Scene 1/2/3 推送 A/B/C 备选小样
    aud_p = subparsers.add_parser("audition", help="人机共创：将当前轮次的 A/B/C 备选小样按 Scene 1/2/3 对齐推入 Live 11")
    aud_p.add_argument("round_path", help="本轮 A/B/C 备选小样 JSON 文件路径")
    aud_p.add_argument("--session", default=str(DEFAULT_SESSION_PATH), help="共创会话状态 JSON 路径")
    aud_p.add_argument("--fresh", action="store_true", help="开启全新共创会话，清理旧歌 SL_ 轨道")
    aud_p.add_argument("--catalog", default=str(DEFAULT_CATALOG_PATH), help="资产索引 JSON 路径")
    aud_p.add_argument("--host", default="127.0.0.1")
    aud_p.add_argument("--port", type=int, default=9877)
    aud_p.add_argument("--dry-run", action="store_true", help="仅离线校验并写入会话，不连接 Live 11")
    aud_p.add_argument("--no-auto-level", action="store_true", help="跳过推送后的实时表头闭环自动定标")

    # 6. lock：锁定用户选中的 A/B/C 方案，清理 SL_Aud_ 临时试听轨并正式落轨
    lock_p = subparsers.add_parser("lock", help="人机共创：锁定选中的 A/B/C 备选方案并清理临时试听轨")
    lock_p.add_argument("choice", help="选中项（A / B / C）")
    lock_p.add_argument("--session", default=str(DEFAULT_SESSION_PATH), help="共创会话状态 JSON 路径")
    lock_p.add_argument("--catalog", default=str(DEFAULT_CATALOG_PATH), help="资产索引 JSON 路径")
    lock_p.add_argument("--host", default="127.0.0.1")
    lock_p.add_argument("--port", type=int, default=9877)
    lock_p.add_argument("--dry-run", action="store_true", help="仅离线锁定会话，不连接 Live 11")
    lock_p.add_argument("--no-auto-level", action="store_true", help="跳过锁定后的实时表头闭环自动定标")

    # 6b. level：随时手动触发基于 Live 11 实时输出表头的闭环自动定标
    lvl_p = subparsers.add_parser("level", help="人机共创：读取 Live 11 实时表头执行闭环自动推子定标")
    lvl_p.add_argument("--session", default=str(DEFAULT_SESSION_PATH), help="共创会话状态 JSON 路径")
    lvl_p.add_argument("--normal", action="store_true", help="按标准初混态定标（默认若有活跃试听轨则按聚光灯态）")
    lvl_p.add_argument("--iterations", type=int, default=2, help="闭环收敛迭代轮数（默认 2）")
    lvl_p.add_argument("--sample-sec", type=float, default=1.6, help="每场景采样时长（秒，默认 1.6）")
    lvl_p.add_argument("--host", default="127.0.0.1")
    lvl_p.add_argument("--port", type=int, default=9877)

    # 7. expand：将用户锁定的核心 Loop 按工业级减法矩阵一键展开为 40 小节完整 BeatSpec（并可选直接渲染）
    exp_p = subparsers.add_parser("expand", help="人机共创：将已锁定黄金 Loop 一键展开为 40 小节完整工业编排")
    exp_p.add_argument("--session", default=str(DEFAULT_SESSION_PATH), help="共创会话状态 JSON 路径")
    exp_p.add_argument("--out", default="work/expanded_beat.json", help="展开后的 BeatSpec JSON 输出路径")
    exp_p.add_argument("--catalog", default=str(DEFAULT_CATALOG_PATH), help="资产索引 JSON 路径")
    exp_p.add_argument("--render", action="store_true", help="展开后立即渲染整曲至 Live 11 Arrangement")
    exp_p.add_argument("--keep-existing", action="store_true", help="渲染时保留已有 SL_ 轨道")
    exp_p.add_argument("--play", action="store_true", help="渲染后自动开始播放")
    exp_p.add_argument("--host", default="127.0.0.1")
    exp_p.add_argument("--port", type=int, default=9877)

    # 8. motif：商业复调动机基因库浏览与一键移调实例化
    motif_p = subparsers.add_parser("motif", help="查看或实例化商业复调旋律动机基因库（Motif Vault）")
    motif_sub = motif_p.add_subparsers(dest="motif_cmd")

    mlist_p = motif_sub.add_parser("list", help="列出可用的商业复调动机模板")
    mlist_p.add_argument("--vault", default=str(DEFAULT_MOTIF_VAULT_PATH))
    mlist_p.add_argument("--tag", default=None)
    mlist_p.add_argument("--role", default=None)

    minst_p = motif_sub.add_parser("instantiate", help="按目标调性与小节数实例化复调动机为 BeatSpec 乐段 JSON")
    minst_p.add_argument("motif_id", help="动机 ID（如 trance_shimmer_top_hook）")
    minst_p.add_argument("--key", default="F#", help="调性根音（如 F#, G, C#, D）")
    minst_p.add_argument("--scale", default="minor", help="调式（默认 minor）")
    minst_p.add_argument("--bars", type=int, default=8)
    minst_p.add_argument("--octave-shift", type=int, default=0)
    minst_p.add_argument(
        "--variation",
        default="octave_lift_second_half",
        choices=["original", "octave_lift_second_half", "sparse_hook", "half_step_turnaround"],
    )
    minst_p.add_argument("--leave-end-beats", type=float, default=0.0)
    minst_p.add_argument("--session", default=None, help="可选：读取共创会话中已锁定和弦轨自动避撞对齐")
    minst_p.add_argument("--vault", default=str(DEFAULT_MOTIF_VAULT_PATH))

    # 9. flip：Entry B（Suno / Lyria 等 AI 音乐音频 -> 源分离 + 扒根音 + 清洗分轨 MIDI + 硬核鼓/808 重铸）
    flip_p = subparsers.add_parser("flip", help="Entry B：将 Suno/Lyria 生成的音频去鼓去人声、转分轨 MIDI 并重铸为 Live 11 工程")
    flip_p.add_argument("audio_paths", nargs="+", help="输入的 1–3 个 AI 音频路径（mp3/wav/flac）")
    flip_p.add_argument("--bars", type=int, default=8, help="核心循环小节数（默认 8）")
    flip_p.add_argument("--bpm", type=float, default=None, help="手动指定 BPM（省略则自动精准检测）")
    flip_p.add_argument("--start-sec", type=float, default=None, help="手动指定切片起始秒数（省略则自动寻优黄金循环窗）")
    flip_p.add_argument(
        "--mode",
        choices=["midi_with_ref", "midi_only"],
        default="midi_with_ref",
        help="midi_with_ref=纯MIDI工程化+默认静音原曲参考轨(默认)；midi_only=纯MIDI工程化(不含参考轨)",
    )
    flip_p.add_argument("--drum-style", choices=["trap", "rage", "dark"], default="trap", help="重铸鼓组风格")
    flip_p.add_argument("--bass-tail", choices=["long", "punchy"], default="long", help="重铸 808 尾音形态（长延音或 Spinz 短尾）")
    flip_p.add_argument("--verse-mode", choices=["dark_lowpass", "halftime"], default="dark_lowpass", help="主歌旋律变体（低通暗化或 HalfTime 半速）")
    flip_p.add_argument("--skip-demucs", action="store_true", help="输入本身已是纯净无鼓无人声乐器干声时跳过 Demucs")
    flip_p.add_argument("--skip-midi", action="store_true", help="跳过 Basic Pitch 转 MIDI（仅音频切片+重铸底盘）")
    flip_p.add_argument("--cocreate", action="store_true", help="生成 Co-Create Scene 1/2/3 三选一试听轮次（单曲自动切 3 高光段，多曲按序对比）")
    flip_p.add_argument("--out", default="work/flipped_beat.json", help="生成的 BeatSpec 或 Co-Create Round JSON 输出路径")
    flip_p.add_argument("--catalog", default=str(DEFAULT_CATALOG_PATH), help="资产索引 JSON 路径")
    flip_p.add_argument("--render", action="store_true", help="生成后立即推送/渲染至 Ableton Live 11")
    flip_p.add_argument("--no-auto-level", action="store_true", help="渲染后跳过按源音频比例执行的实时表头闭环定标")
    flip_p.add_argument("--keep-existing", action="store_true", help="渲染时保留已有 SL_ 轨道")
    flip_p.add_argument("--play", action="store_true", help="渲染完成后自动播放")
    flip_p.add_argument("--host", default="127.0.0.1")
    flip_p.add_argument("--port", type=int, default=9877)

    # 10. flip-prompt：生成专供 Suno / Lyria 粘贴使用的暗黑小调纯伴奏 Prompt
    fp_p = subparsers.add_parser("flip-prompt", help="生成专供 Suno / Lyria 粘贴使用的纯伴奏小调提示词")
    fp_p.add_argument("--style", default="dark_synth_trap", help="风格（dark_synth_trap / rage_synth_trap / dark_trap / spacey_melodic_trap）")
    fp_p.add_argument("--bpm", type=int, default=128)
    fp_p.add_argument("--key", default="F#")
    fp_p.add_argument("--scale", default="minor")
    fp_p.add_argument("--mood", default="dark melancholic cinematic")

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


def _handle_cocreate(args: argparse.Namespace) -> int:
    session_path = Path(args.session)

    if args.command == "audition":
        raw_round = json.loads(Path(args.round_path).read_text(encoding="utf-8"))
        if args.fresh or not session_path.exists():
            meta = raw_round.get("session", raw_round)
            session = CoCreateSession(
                title=meta["title"],
                genre=meta["genre"],
                bpm=float(meta["bpm"]),
                key_root=meta["key_root"],
                scale=meta["scale"],
                swing=float(meta.get("swing", 0.03)),
                loop_bars=int(meta.get("loop_bars", 4)),
                mode=meta.get("mode", "vocal_ready_beat"),
            )
        else:
            session = load_session(session_path)

        daw = None if args.dry_run else AbletonMcpAdapter(host=args.host, port=args.port)
        result = audition_round_in_daw(
            session,
            raw_round,
            daw=daw,
            catalog_path=args.catalog,
            clear_all_managed=args.fresh,
            auto_level=(daw is not None and not args.no_auto_level),
        )
        save_session(session, session_path)
        result["session_path"] = str(session_path)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    if args.command == "lock":
        session = load_session(session_path)
        daw = None if args.dry_run else AbletonMcpAdapter(host=args.host, port=args.port)
        result = lock_audition_choice(
            session,
            args.choice,
            daw=daw,
            catalog_path=args.catalog,
            auto_level=(daw is not None and not args.no_auto_level),
        )
        save_session(session, session_path)
        result["session_path"] = str(session_path)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    if args.command == "level":
        session = load_session(session_path)
        daw = AbletonMcpAdapter(host=args.host, port=args.port)
        use_spotlight = (not args.normal) and (session.active_audition is not None)
        result = auto_level_cocreate_session(
            session,
            daw,
            spotlight=use_spotlight,
            iterations=args.iterations,
            sample_sec=args.sample_sec,
        )
        save_session(session, session_path)
        result["session_path"] = str(session_path)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    if args.command == "expand":
        session = load_session(session_path)
        expanded_dict = expand_session_to_beat_spec(session)
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(expanded_dict, ensure_ascii=False, indent=2), encoding="utf-8")

        spec = parse_beat_spec(expanded_dict)
        catalog_path = Path(args.catalog)
        if catalog_path.exists():
            spec = resolve_beat_spec_assets(spec, load_catalog(catalog_path))
        compiled = compile_beat(spec)
        lint_issues = lint_composition(spec, compiled)

        payload: dict[str, object] = {
            "session_path": str(session_path),
            "out_path": str(out_path),
            "title": compiled.title,
            "bpm": compiled.bpm,
            "total_bars": int(compiled.total_beats // 4),
            "track_count": len(compiled.tracks),
            "composition_lint": [asdict(i) for i in lint_issues],
        }
        if args.render:
            daw = AbletonMcpAdapter(host=args.host, port=args.port)
            spec = prepare_generated_audio_assets(spec, daw)
            compiled = compile_beat(spec)
            payload["render_result"] = render_beat_to_daw(
                compiled,
                daw,
                replace_managed=not args.keep_existing,
                auto_play=args.play,
            )
        print(json.dumps(payload, ensure_ascii=False, indent=2))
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
            "status": "iteration_6_ready",
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    if args.command == "flip-prompt":
        prompts = build_music_model_prompts(
            args.style,
            bpm=args.bpm,
            key_root=args.key,
            scale=args.scale,
            mood=args.mood,
        )
        print(json.dumps(prompts, ensure_ascii=False, indent=2))
        return 0

    if args.command == "flip":
        daw = AbletonMcpAdapter(host=args.host, port=args.port) if args.render else None
        flipped = flip_audio_files(
            args.audio_paths,
            bars=args.bars,
            bpm_override=args.bpm,
            start_sec=args.start_sec,
            mode=args.mode,
            drum_style=args.drum_style,
            bass_tail=args.bass_tail,
            verse_mode=args.verse_mode,
            skip_demucs=args.skip_demucs,
            skip_midi=args.skip_midi,
            cocreate=args.cocreate,
            daw=daw,
        )
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(flipped["payload"], ensure_ascii=False, indent=2), encoding="utf-8")

        report: dict[str, object] = {
            "kind": flipped["kind"],
            "out_path": str(out_path),
            "analyses": flipped["analyses"],
        }
        if args.render and daw is not None:
            if flipped["kind"] == "cocreate_round":
                meta = flipped["payload"]["session"]
                session = CoCreateSession(
                    title=meta["title"],
                    genre=meta["genre"],
                    bpm=float(meta["bpm"]),
                    key_root=meta["key_root"],
                    scale=meta["scale"],
                    swing=float(meta.get("swing", 0.02)),
                    loop_bars=int(meta.get("loop_bars", args.bars)),
                    mode=meta.get("mode", "vocal_ready_beat"),
                )
                aud_res = audition_round_in_daw(
                    session,
                    flipped["payload"],
                    daw=daw,
                    catalog_path=args.catalog,
                    clear_all_managed=not args.keep_existing,
                    auto_level=True,
                )
                save_session(session, DEFAULT_SESSION_PATH)
                report["audition_result"] = aud_res
            else:
                spec = parse_beat_spec(flipped["payload"])
                cpath = Path(args.catalog)
                if cpath.exists():
                    spec = resolve_beat_spec_assets(spec, load_catalog(cpath))
                spec = prepare_generated_audio_assets(spec, daw)
                compiled = compile_beat(spec)
                report["render_result"] = render_beat_to_daw(
                    compiled,
                    daw,
                    replace_managed=not args.keep_existing,
                    auto_play=False,
                )
                if not args.no_auto_level and flipped["analyses"]:
                    target_meters = flipped["analyses"][0].get("target_meters", {})
                    if target_meters:
                        cal = calibrate_flipped_mix_in_daw(daw, target_meters)
                        report["mix_calibration"] = cal
                        # 将实测闭环收敛后的推子同步回写 JSON，保证落盘配置与 Live 11 一致
                        by_name = cal.get("tracks", {})
                        for tr in flipped["payload"].get("tracks", []):
                            if tr.get("name") in by_name and not tr.get("is_reference"):
                                tr["volume_db"] = by_name[tr["name"]]["final_volume_db"]
                        out_path.write_text(
                            json.dumps(flipped["payload"], ensure_ascii=False, indent=2), encoding="utf-8"
                        )
                if args.play:
                    daw.start_playback()
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    if args.command == "catalog":
        return _handle_catalog(args)

    if args.command == "motif":
        if args.motif_cmd == "list":
            items = list_motifs(args.vault, tag=args.tag, role=args.role)
            print(json.dumps({"count": len(items), "motifs": items}, ensure_ascii=False, indent=2))
            return 0
        if args.motif_cmd == "instantiate":
            chord_events, chord_bars = (
                extract_chord_timeline_from_session(args.session)
                if args.session and Path(args.session).exists()
                else ([], None)
            )
            pat = instantiate_motif(
                args.motif_id,
                key_root=args.key,
                scale=args.scale,
                bars=args.bars,
                octave_shift=args.octave_shift,
                variation=args.variation,
                leave_end_beats=args.leave_end_beats,
                chord_events=chord_events or None,
                chord_bars=chord_bars,
                path=args.vault,
            )
            print(json.dumps(pat, ensure_ascii=False, indent=2))
            return 0
        parser.parse_args(["motif", "--help"])
        return 1

    if args.command in {"audition", "lock", "level", "expand"}:
        return _handle_cocreate(args)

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
        if args.dry_run:
            compiled = compile_beat(spec)
            lint_issues = lint_composition(spec, compiled)
            summary = {
                "title": compiled.title,
                "genre": compiled.genre,
                "bpm": compiled.bpm,
                "total_bars": int(compiled.total_beats // 4),
                "only_track_ids": args.only_track or None,
                "composition_lint": [asdict(i) for i in lint_issues],
                "tracks": [
                    {
                        "id": t.spec.id,
                        "name": t.spec.name,
                        "instrument_uri": t.spec.instrument_uri,
                        "instrument_preset": t.spec.instrument_preset,
                        "audio_gen": t.spec.audio_gen.kind if t.spec.audio_gen else None,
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
        spec = prepare_generated_audio_assets(spec, daw)
        compiled = compile_beat(spec)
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
