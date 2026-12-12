"""Co-Create 核心工作流引擎：Scene 对齐试听、选定锁定、工业级减法整曲一键展开。"""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

from sonaloom.audio import prepare_generated_audio_assets
from sonaloom.bridge.backend import DawBackend
from sonaloom.bridge.renderer import (
    MANAGED_TRACK_PREFIX,
    URI_AUTO_FILTER,
    _apply_named_params,
    hz_to_auto_filter_freq,
    resolve_effect_params,
)
from sonaloom.bridge.synth_presets import resolve_instrument_params
from sonaloom.catalog import DEFAULT_CATALOG_PATH, load_catalog, resolve_beat_spec_assets
from sonaloom.cocreate.leveler import auto_level_cocreate_session
from sonaloom.cocreate.session import AuditionRound, CoCreateSession
from sonaloom.music.chords import compile_chord_pattern
from sonaloom.music.drums import compile_drum_pattern
from sonaloom.music.melodic import compile_melodic_pattern
from sonaloom.spec.loader import parse_beat_spec
from sonaloom.spec.models import (
    BeatSpec,
    ChordPattern,
    DrumPattern,
    MelodicPattern,
    TrackSpec,
)

AUDITION_PREFIX = "SL_Aud_"
OPTION_KEYS = ("A", "B", "C")

# 分角色安全初混上限（dB）：留足 Master Headroom 防止多轨叠加顶爆，同时确立清晰前后纵深
ROLE_MIX_CEILING_DB: dict[str, float] = {
    "drums": -6.0,
    "bass808": -9.0,
    "chords": -13.5,
    "lead": -6.5,
    "extra": -12.0,
}
HEAVY_SATURATION_MARKERS = ("tube_harmonic_grit", "hg_2_ms", "saturator", "sausage_fattener")
# 试听聚光灯压低量（dB）：推出新轨给用户三选一时，已锁定背景轨临时退后 -3.5 dB，锁定后自动恢复
BACKING_SPOTLIGHT_DIM_DB = -3.5


def _infer_mix_role(role_hint: str, track_raw: dict[str, Any], pat_kind: str = "") -> str:
    """根据角色名、轨道 ID 与乐段类型推断混音层级角色。"""
    role_l = role_hint.lower()
    tid_l = str(track_raw.get("id", "")).lower()
    name_l = str(track_raw.get("name", "")).lower()
    if pat_kind == "drums" or "drum" in tid_l or "drum" in name_l:
        return "drums"
    if any(k in tid_l or k in role_l or k in name_l for k in ("808", "sub", "bass", "reese")):
        return "bass808"
    if any(k in role_l or k in tid_l or k in name_l for k in ("chord", "pad", "anchor", "keys")):
        return "chords"
    if any(k in role_l or k in tid_l or k in name_l for k in ("lead", "melody", "bell", "hook", "hero")):
        return "lead"
    return "extra"


def _calibrate_track_mix_db(role_hint: str, track_raw: dict[str, Any], pat_kind: str = "") -> float:
    """按角色安全初混上限校准轨道基础音量（已实测表头闭环定标的轨道直接保留实测值）。"""
    if track_raw.get("_meter_calibrated") and "volume_db" in track_raw:
        return round(float(track_raw["volume_db"]), 2)
    mix_role = _infer_mix_role(role_hint, track_raw, pat_kind)
    ceiling = ROLE_MIX_CEILING_DB[mix_role]
    if mix_role == "chords":
        fx_blob = " ".join(
            f"{fx.get('uri', '')} {fx.get('preset', '')}" for fx in track_raw.get("effects", [])
        ).lower()
        if any(m in fx_blob for m in HEAVY_SATURATION_MARKERS):
            ceiling -= 1.5
    requested = float(track_raw.get("volume_db", ceiling))
    return round(min(requested, ceiling), 2)


def _calibrate_option_tracks(stage: str, opt: dict[str, Any]) -> None:
    """原地校准单组备选轨道的安全初混 volume_db（参考音轨与默认静音轨不参与混音干预）。"""
    patterns = opt.get("patterns", {})
    clip_map = opt.get("clip_map", {})
    for tr in opt.get("tracks", []):
        if tr.get("is_reference") or tr.get("mute"):
            continue
        pid = clip_map.get(tr["id"], "")
        pat_kind = str(patterns.get(pid, {}).get("kind", ""))
        tr["volume_db"] = _calibrate_track_mix_db(stage, tr, pat_kind)


def apply_locked_backing_mix(
    session: CoCreateSession,
    daw: DawBackend,
    *,
    dim_db: float = 0.0,
) -> dict[str, float]:
    """原地统一设置全部已锁定轨道的初混音量（dim_db < 0 为试听聚光灯压低，0.0 为恢复标准初混；跳过参考音轨）。"""
    live_by_name = {t.name: t.index for t in daw.list_tracks()}
    applied: dict[str, float] = {}
    for role_id, role_data in session.locked_roles.items():
        patterns = role_data.get("patterns", {})
        clip_map = role_data.get("clip_map", {})
        for tr in role_data.get("tracks", []):
            if tr.get("is_reference") or tr.get("mute"):
                continue
            pid = clip_map.get(tr["id"], "")
            pat_kind = str(patterns.get(pid, {}).get("kind", ""))
            base_db = _calibrate_track_mix_db(role_id, tr, pat_kind)
            tr["volume_db"] = base_db
            tname = tr["name"]
            if tname in live_by_name:
                target_db = round(base_db + dim_db, 2)
                daw.set_track_mixer(live_by_name[tname], volume_db=target_db)
                applied[tname] = target_db
    return applied


def _compile_single_pattern(spec: BeatSpec, pattern_id: str, *, is_audio_trigger: bool = False):
    pat = spec.patterns[pattern_id]
    if isinstance(pat, DrumPattern):
        return pat.bars * 4.0, compile_drum_pattern(pat, default_swing=spec.swing)
    if isinstance(pat, ChordPattern):
        return pat.bars * 4.0, compile_chord_pattern(pat)
    if isinstance(pat, MelodicPattern):
        if is_audio_trigger:
            pat = MelodicPattern(
                bars=pat.bars,
                notes=pat.notes,
                snap_to_scale=False,
                glide_overlap_beats=pat.glide_overlap_beats,
                octave_min=pat.octave_min,
                octave_max=pat.octave_max,
                layer_intervals=pat.layer_intervals,
                velocity_contour=pat.velocity_contour,
                dropout_last_beats=pat.dropout_last_beats,
            )
        return pat.bars * 4.0, compile_melodic_pattern(pat, key_root=spec.key_root, scale=spec.scale)
    raise ValueError(f"Unsupported pattern type: {type(pat)}")


def _build_session_track_in_daw(
    daw: DawBackend,
    track: TrackSpec,
    slot_clips: list[tuple[int, str, float, list[Any]]],
) -> dict[str, Any]:
    """在 Live 11 创建单条 MIDI 轨、挂载原生合成器/效果器并写入指定 Session 槽位（不跳 Arrangement）。"""
    track_name = (
        track.name if track.name.startswith(MANAGED_TRACK_PREFIX) else f"{MANAGED_TRACK_PREFIX}{track.name}"
    )
    track_index = daw.create_midi_track(name=track_name)
    daw.load_browser_item(track_index, track.instrument_uri)

    inst_params = resolve_instrument_params(track)
    applied_inst = _apply_named_params(daw, track_index, 0, inst_params) if inst_params else {}

    next_dev = 1
    if track.highpass_hz is not None:
        daw.load_browser_item(track_index, URI_AUTO_FILTER)
        _apply_named_params(
            daw,
            track_index,
            next_dev,
            {
                "Filter Type": 1.0,
                "Slope": 1.0,
                "Frequency": hz_to_auto_filter_freq(track.highpass_hz),
                "Resonance": 0.0,
            },
        )
        next_dev += 1

    if track.lowpass_hz is not None:
        daw.load_browser_item(track_index, URI_AUTO_FILTER)
        _apply_named_params(
            daw,
            track_index,
            next_dev,
            {
                "Filter Type": 0.0,
                "Slope": 1.0,
                "Frequency": hz_to_auto_filter_freq(track.lowpass_hz),
                "Resonance": 0.0,
            },
        )
        next_dev += 1

    for fx in track.effects:
        daw.load_browser_item(track_index, fx.uri)
        _apply_named_params(daw, track_index, next_dev, resolve_effect_params(fx))
        next_dev += 1

    total_notes = 0
    for slot_idx, clip_name, length_beats, notes in slot_clips:
        daw.create_clip(track_index, slot_idx, length_beats, name=clip_name)
        total_notes += daw.add_notes(track_index, slot_idx, notes)

    daw.set_track_mixer(
        track_index,
        volume_db=track.volume_db,
        panning=track.panning,
        mute=True if track.mute else None,
        sends=track.sends or None,
    )
    return {
        "name": track_name,
        "track_index": track_index,
        "slots": [s[0] for s in slot_clips],
        "notes": total_notes,
        "instrument_params": applied_inst,
    }


def _resolve_raw_track_and_patterns(
    session: CoCreateSession,
    raw_tracks: list[dict[str, Any]],
    raw_patterns: dict[str, dict[str, Any]],
    *,
    catalog_path: str | Path = DEFAULT_CATALOG_PATH,
) -> BeatSpec:
    """将共创片段打包为临时 BeatSpec 并完成 catalog:// 语义资产解析。"""
    dummy_clips = {t["id"]: next(iter(raw_patterns.keys())) for t in raw_tracks}
    temp_dict = {
        "schema_version": "1.0",
        "title": session.title,
        "genre": session.genre,
        "bpm": session.bpm,
        "key_root": session.key_root,
        "scale": session.scale,
        "swing": session.swing,
        "mode": session.mode,
        "tracks": raw_tracks,
        "patterns": raw_patterns,
        "arrangement": [{"name": "Loop", "bars": session.loop_bars, "clips": dummy_clips}],
    }
    spec = parse_beat_spec(temp_dict)
    cpath = Path(catalog_path)
    if cpath.exists():
        spec = resolve_beat_spec_assets(spec, load_catalog(cpath))
    return spec


def audition_round_in_daw(
    session: CoCreateSession,
    round_payload: dict[str, Any],
    daw: DawBackend | None = None,
    *,
    catalog_path: str | Path = DEFAULT_CATALOG_PATH,
    sync_locked: bool = True,
    clear_all_managed: bool = False,
    backing_dim_db: float = BACKING_SPOTLIGHT_DIM_DB,
    auto_level: bool = False,
) -> dict[str, Any]:
    """在 Ableton Live 11 Session View 中按 Scene 0/1/2 对齐推送 A/B/C 备选小样。

    UX 亮点：
    - 角色安全初混预算：自动按角色限制初混推子上限（含饱和补偿），杜绝多轨顶爆 Master；
    - 试听聚光灯（Audition Spotlight）：推新轨试听时，自动把已锁定背景轨临时压低 -3.5 dB，锁定后自动恢复；
    - mode="slots"（同音色换旋律/鼓点）：单条试听轨（或绑定的 鼓+808 双轨）把 A/B/C 分别写入 Scene 0/1/2；
    - mode="tracks"（不同合成器音色比质感）：创建 SL_Aud_A / B / C 三轨，A 只放 Scene 0、B 只放 Scene 1、C 只放 Scene 2；
    - 用户在 Live 11 Session 视图右侧只需点一下 Scene 1 / Scene 2 / Scene 3 播放三角，即可零手动 Mute/Solo 无缝盲听对比！
    """
    stage = str(round_payload["stage"])
    mode = str(round_payload.get("mode", "slots"))
    options_raw: dict[str, dict[str, Any]] = deepcopy(round_payload["options"])
    opt_keys = [k for k in OPTION_KEYS if k in options_raw]
    if not opt_keys:
        raise ValueError("audition options must contain at least one of A, B, C")

    for key in opt_keys:
        _calibrate_option_tracks(stage, options_raw[key])

    aud_round = AuditionRound(stage=stage, mode=mode, options=deepcopy(options_raw), rendered_track_names=[])
    session.active_audition = aud_round

    if daw is None:
        return {
            "dry_run": True,
            "stage": stage,
            "mode": mode,
            "options": {k: options_raw[k].get("label", k) for k in opt_keys},
            "locked_roles": list(session.locked_roles.keys()),
        }

    # 1. 清理残留轨道：新开会话时清理旧歌 SL_ 轨，常规轮次只清 SL_Aud_ 临时试听轨（绝不删非 SL_ 用户轨）
    prefix_to_clear = MANAGED_TRACK_PREFIX if clear_all_managed else AUDITION_PREFIX
    deleted_aud = daw.delete_tracks_by_prefix(prefix_to_clear)
    daw.set_tempo(session.bpm)

    # 2. 若需要同步已锁定轨道（例如首次启动或已有锁定轨），确保其 Clip 覆盖 Scene 0..len(opt_keys)-1
    existing_names = {t.name for t in daw.list_tracks()}
    synced_locked: list[str] = []
    if sync_locked:
        for role_id, role_data in session.locked_roles.items():
            raw_tracks = role_data["tracks"]
            raw_patterns = role_data["patterns"]
            clip_map = role_data["clip_map"]
            spec = _resolve_raw_track_and_patterns(session, raw_tracks, raw_patterns, catalog_path=catalog_path)
            if any(t.audio_gen is not None for t in spec.tracks):
                spec = prepare_generated_audio_assets(spec, daw)
            for track in spec.tracks:
                if track.name in existing_names:
                    continue
                pid = clip_map[track.id]
                length_beats, notes = _compile_single_pattern(spec, pid, is_audio_trigger=track.audio_gen is not None)
                slots = [(row, f"{role_id}_locked", length_beats, notes) for row in range(len(opt_keys))]
                _build_session_track_in_daw(daw, track, slots)
                synced_locked.append(track.name)

    # 2b. 开启“试听聚光灯”：把所有已锁定背景轨原地压低 backing_dim_db（默认 -3.5 dB），让本轮试听轨清晰居中
    spotlight_backing = apply_locked_backing_mix(session, daw, dim_db=backing_dim_db)

    rendered_aud: list[dict[str, Any]] = []
    if mode == "tracks":
        # 多音色对比模式：每个备选独立 1 组轨道，各自仅写入对应 Scene 行（Scene 0=A, 1=B, 2=C）
        for row_idx, key in enumerate(opt_keys):
            opt = options_raw[key]
            raw_tracks = deepcopy(opt["tracks"])
            for tr in raw_tracks:
                clean = tr["name"].removeprefix(MANAGED_TRACK_PREFIX)
                tr["name"] = f"{AUDITION_PREFIX}{key}_{clean}"
            spec = _resolve_raw_track_and_patterns(session, raw_tracks, opt["patterns"], catalog_path=catalog_path)
            if any(t.audio_gen is not None for t in spec.tracks):
                spec = prepare_generated_audio_assets(spec, daw)
            clip_map = opt["clip_map"]
            for track in spec.tracks:
                pid = clip_map[track.id]
                length_beats, notes = _compile_single_pattern(spec, pid, is_audio_trigger=track.audio_gen is not None)
                label = opt.get("label", key)
                info = _build_session_track_in_daw(daw, track, [(row_idx, f"{key}_{label}", length_beats, notes)])
                rendered_aud.append(info)
                aud_round.rendered_track_names.append(info["name"])
    else:
        # 同音色纵列槽位模式（如 鼓+808 或 主角 Lead）：共用一套轨道，A/B/C 垂直填入 Scene 0/1/2
        base_opt = options_raw[opt_keys[0]]
        base_tracks = deepcopy(base_opt["tracks"])
        for tr in base_tracks:
            clean = tr["name"].removeprefix(MANAGED_TRACK_PREFIX)
            tr["name"] = f"{AUDITION_PREFIX}{stage}_{clean}"

        # 收集每个 track.id 在 A/B/C 三个 Scene 下的 Clip 数据
        slots_by_tid: dict[str, list[tuple[int, str, float, list[Any]]]] = {tr["id"]: [] for tr in base_tracks}
        for row_idx, key in enumerate(opt_keys):
            opt = options_raw[key]
            spec = _resolve_raw_track_and_patterns(session, base_tracks, opt["patterns"], catalog_path=catalog_path)
            clip_map = opt["clip_map"]
            label = opt.get("label", key)
            for track in spec.tracks:
                pid = clip_map[track.id]
                length_beats, notes = _compile_single_pattern(spec, pid, is_audio_trigger=track.audio_gen is not None)
                slots_by_tid[track.id].append((row_idx, f"{key}_{label}", length_beats, notes))

        resolved_base = _resolve_raw_track_and_patterns(
            session, base_tracks, base_opt["patterns"], catalog_path=catalog_path
        )
        if any(t.audio_gen is not None for t in resolved_base.tracks):
            resolved_base = prepare_generated_audio_assets(resolved_base, daw)
        for track in resolved_base.tracks:
            info = _build_session_track_in_daw(daw, track, slots_by_tid[track.id])
            rendered_aud.append(info)
            aud_round.rendered_track_names.append(info["name"])

    level_report = (
        auto_level_cocreate_session(session, daw, spotlight=True)
        if auto_level
        else None
    )

    return {
        "stage": stage,
        "mode": mode,
        "bpm": session.bpm,
        "deleted_old_audition": deleted_aud,
        "synced_locked_tracks": synced_locked,
        "spotlight_backing_mix": spotlight_backing,
        "audition_tracks": rendered_aud,
        "auto_level": level_report,
        "how_to_listen": "在 Ableton Live 11 的 Session View 最右侧 Master 栏，点击第 1/2/3 行 Scene 播放按钮即可一键对比 A / B / C 备选！",
    }


def lock_audition_choice(
    session: CoCreateSession,
    choice: str,
    daw: DawBackend | None = None,
    *,
    catalog_path: str | Path = DEFAULT_CATALOG_PATH,
    scene_count: int = 3,
    auto_level: bool = False,
) -> dict[str, Any]:
    """锁定用户选中的 A/B/C 备选，清理临时 SL_Aud_ 试听轨，并将中选方案正式落轨。"""
    key = choice.strip().upper()
    if session.active_audition is None:
        raise ValueError("No active audition round to lock.")
    if key not in session.active_audition.options:
        raise KeyError(f"Choice '{key}' not in active audition options: {list(session.active_audition.options)}")

    stage = session.active_audition.stage
    winning = deepcopy(session.active_audition.options[key])
    if not winning.get("tracks"):
        # mode="slots" 时允许 B/C 省略重复 tracks，锁定自动继承首个非空备选的共享轨道定义
        for opt in session.active_audition.options.values():
            if opt.get("tracks"):
                winning["tracks"] = deepcopy(opt["tracks"])
                break
    # 规范化中选轨道名为正式 SL_ 名称并校准安全初混音量
    _calibrate_option_tracks(stage, winning)
    for tr in winning["tracks"]:
        clean = tr["name"].removeprefix(AUDITION_PREFIX).removeprefix(MANAGED_TRACK_PREFIX)
        tr["name"] = f"{MANAGED_TRACK_PREFIX}{clean}"

    session.locked_roles[stage] = {
        "choice": key,
        "label": winning.get("label", key),
        "tracks": winning["tracks"],
        "patterns": winning["patterns"],
        "clip_map": winning["clip_map"],
    }
    session.active_audition = None

    if daw is None:
        return {
            "dry_run": True,
            "locked_stage": stage,
            "choice": key,
            "label": winning.get("label", key),
            "locked_roles": list(session.locked_roles.keys()),
        }

    # 删除全部临时 SL_Aud_ 试听轨，以及该 stage 若此前已锁定过的旧轨
    deleted = daw.delete_tracks_by_prefix(AUDITION_PREFIX)
    for tr in winning["tracks"]:
        if daw.delete_track_by_name(tr["name"]):
            deleted.append(tr["name"])

    spec = _resolve_raw_track_and_patterns(
        session, winning["tracks"], winning["patterns"], catalog_path=catalog_path
    )
    if any(t.audio_gen is not None for t in spec.tracks):
        spec = prepare_generated_audio_assets(spec, daw)
    rendered: list[dict[str, Any]] = []
    for track in spec.tracks:
        pid = winning["clip_map"][track.id]
        length_beats, notes = _compile_single_pattern(spec, pid, is_audio_trigger=track.audio_gen is not None)
        slots = [(row, f"{stage}_{key}", length_beats, notes) for row in range(scene_count)]
        rendered.append(_build_session_track_in_daw(daw, track, slots))

    # 恢复全部已锁定轨道回标准安全初混电平（解除试听聚光灯压低），必要时再执行实测表头闭环微调
    restored_mix = apply_locked_backing_mix(session, daw, dim_db=0.0)
    level_report = (
        auto_level_cocreate_session(session, daw, spotlight=False)
        if auto_level
        else None
    )

    return {
        "locked_stage": stage,
        "choice": key,
        "label": winning.get("label", key),
        "deleted_tracks": deleted,
        "locked_tracks": rendered,
        "restored_mix": restored_mix,
        "auto_level": level_report,
    }


def _strip_drum_pattern_for_verse(raw_pat: dict[str, Any], *, keep_open_hat: bool = False) -> dict[str, Any]:
    """基于中选的 Hook 鼓组自动做工业级减法，派生干净贴唱的 Verse 鼓组。"""
    pat = deepcopy(raw_pat)
    hits: dict[str, list[float]] = pat.get("hits", {})
    hits.pop("crash", None)
    if not keep_open_hat:
        hits.pop("open_hat", None)
        hits.pop("rim", None)
        hits.pop("snare", None)
        # Verse A 精简密集切分 Kick，只保留强拍与关键推进点
        if "kick" in hits and len(hits["kick"]) > 4:
            hits["kick"] = [b for b in hits["kick"] if abs(b % 4.0) < 0.05 or abs((b % 4.0) - 2.75) < 0.05]
    else:
        mods = pat.setdefault("modifiers", {})
        mods["dropout_last_beats"] = 1.0
    pat["hits"] = hits
    return pat


def _add_hook_crash(raw_pat: dict[str, Any]) -> dict[str, Any]:
    """确保 Hook 鼓组第 1 拍砸落 Crash 增强段落衔接冲击力。"""
    pat = deepcopy(raw_pat)
    hits = pat.setdefault("hits", {})
    if "crash" not in hits:
        hits["crash"] = [0.0]
    mods = pat.setdefault("modifiers", {})
    mods.setdefault("dropout_last_beats", 0.75)
    return pat


def _thin_808_for_verse(raw_pat: dict[str, Any]) -> dict[str, Any]:
    """从 Hook 808 派生留白更充分的 Verse 808（保留小节强拍主根音）。"""
    pat = deepcopy(raw_pat)
    notes = pat.get("notes", [])
    sparse = [n for n in notes if abs(float(n["start"]) % 4.0) < 0.05 or abs((float(n["start"]) % 4.0) - 2.75) < 0.05]
    if sparse:
        pat["notes"] = sparse
    return pat


def expand_session_to_beat_spec(session: CoCreateSession) -> dict[str, Any]:
    """把用户已锁定的 4–8 小节黄金 Loop 按工业级减法矩阵一键展开为 40 小节标准完整 BeatSpec JSON。"""
    if not session.locked_roles:
        raise ValueError("Cannot expand empty session: lock at least one role first.")

    tracks: list[dict[str, Any]] = []
    patterns: dict[str, dict[str, Any]] = {}
    role_track_ids: dict[str, list[str]] = {}
    role_clip_maps: dict[str, dict[str, str]] = {}

    # 1. 收集所有已锁定轨与核心 Hook 乐段（加前缀防 pattern_id 冲突）
    for role, data in session.locked_roles.items():
        tids: list[str] = []
        cmap: dict[str, str] = {}
        for tr in data["tracks"]:
            clean_tr = deepcopy(tr)
            clean_tr.pop("_meter_calibrated", None)
            tracks.append(clean_tr)
            tids.append(tr["id"])
        for pid, pdata in data["patterns"].items():
            full_pid = f"{role}_{pid}"
            patterns[full_pid] = deepcopy(pdata)
        for tid, pid in data["clip_map"].items():
            cmap[tid] = f"{role}_{pid}"
        role_track_ids[role] = tids
        role_clip_maps[role] = cmap

    # 2. 按角色智能识别骨干和弦、鼓组、808、主角旋律与可选副层
    anchor_tids: list[str] = []
    drum_tids: list[str] = []
    bass_tids: list[str] = []
    lead_tids: list[str] = []
    extra_tids: list[str] = []
    clip_by_tid: dict[str, str] = {}

    for role, cmap in role_clip_maps.items():
        role_l = role.lower()
        for tid, pid in cmap.items():
            clip_by_tid[tid] = pid
            tid_l = tid.lower()
            pat_kind = patterns[pid]["kind"]
            if pat_kind == "drums" or "drum" in tid_l:
                drum_tids.append(tid)
            elif any(k in tid_l or k in role_l for k in ("808", "sub", "bass", "reese")):
                bass_tids.append(tid)
            elif any(k in role_l or k in tid_l for k in ("chord", "pad", "anchor", "keys")):
                anchor_tids.append(tid)
            elif any(k in role_l or k in tid_l for k in ("lead", "melody", "bell", "hook", "hero")):
                lead_tids.append(tid)
            else:
                extra_tids.append(tid)

    # 3. 为鼓组与 808 派生 Hook（含 Crash）与 Verse A / Verse B 减法版本
    hook_clips: dict[str, str] = dict(clip_by_tid)
    verse_a_clips: dict[str, str] = {}
    verse_b_clips: dict[str, str] = {}

    for tid in anchor_tids:
        verse_a_clips[tid] = clip_by_tid[tid]
        verse_b_clips[tid] = clip_by_tid[tid]

    for tid in drum_tids:
        base_pid = clip_by_tid[tid]
        hook_pid = f"{base_pid}_hook"
        va_pid = f"{base_pid}_verse_a"
        vb_pid = f"{base_pid}_verse_b"
        patterns[hook_pid] = _add_hook_crash(patterns[base_pid])
        patterns[va_pid] = _strip_drum_pattern_for_verse(patterns[base_pid], keep_open_hat=False)
        patterns[vb_pid] = _strip_drum_pattern_for_verse(patterns[base_pid], keep_open_hat=True)
        hook_clips[tid] = hook_pid
        verse_a_clips[tid] = va_pid
        verse_b_clips[tid] = vb_pid

    for tid in bass_tids:
        base_pid = clip_by_tid[tid]
        va_pid = f"{base_pid}_verse"
        patterns[va_pid] = _thin_808_for_verse(patterns[base_pid])
        verse_a_clips[tid] = va_pid
        verse_b_clips[tid] = base_pid

    for tid in extra_tids:
        verse_b_clips[tid] = clip_by_tid[tid]

    # 4. 自动补齐平滑 2 小节反向吸入过渡轨（Intro 第 3–4 小节 & Bridge 第 3–4 小节丝滑撞入 Hook）
    riser_id = "sl_auto_riser"
    tracks.append(
        {
            "id": riser_id,
            "name": "SL_FX_Smooth_Swell",
            "instrument_uri": "generated://audio",
            "volume_db": 0.5,
            "panning": 0.0,
            "highpass_hz": 240.0,
            "audio_gen": {
                "kind": "reverse_swell",
                "bars": 2,
                "chord": f"{session.key_root}m9",
                "pump_beats": 0.0,
            },
        }
    )
    patterns["trig_auto_riser_4bar"] = {
        "kind": "melodic",
        "bars": 4,
        "notes": [{"pitch": 60, "start": 8.0, "duration": 7.95, "velocity": 112}],
        "modifiers": {"snap_to_scale": False},
    }

    if not verse_a_clips:
        verse_a_clips = dict(clip_by_tid)
    if not verse_b_clips:
        verse_b_clips = dict(clip_by_tid)

    intro_clips = {tid: clip_by_tid[tid] for tid in anchor_tids}
    if not intro_clips and lead_tids:
        intro_clips[lead_tids[0]] = clip_by_tid[lead_tids[0]]
    intro_clips[riser_id] = "trig_auto_riser_4bar"

    bridge_clips = {tid: clip_by_tid[tid] for tid in anchor_tids}
    if not bridge_clips and lead_tids:
        bridge_clips[lead_tids[0]] = clip_by_tid[lead_tids[0]]
    bridge_clips[riser_id] = "trig_auto_riser_4bar"

    outro_clips = {tid: clip_by_tid[tid] for tid in anchor_tids}
    if lead_tids:
        outro_clips[lead_tids[0]] = clip_by_tid[lead_tids[0]]
    if not outro_clips:
        outro_clips = dict(clip_by_tid)

    # 5. 组装标准 40 小节工业编排骨架（Intro 4 -> Hook1 8 -> VerseA 8 -> VerseB 4 -> Bridge 4 -> Hook2 8 -> Outro 4）
    arrangement = [
        {"name": "Intro", "bars": 4, "clips": intro_clips},
        {"name": "Hook_1", "bars": 8, "clips": hook_clips},
        {"name": "Verse_A", "bars": 8, "clips": verse_a_clips},
        {"name": "Verse_B", "bars": 4, "clips": verse_b_clips},
        {"name": "Bridge_PreHook", "bars": 4, "clips": bridge_clips},
        {"name": "Hook_2", "bars": 8, "clips": hook_clips},
        {"name": "Outro", "bars": 4, "clips": outro_clips},
    ]

    return {
        "schema_version": "1.0",
        "title": session.title,
        "genre": session.genre,
        "bpm": session.bpm,
        "key_root": session.key_root,
        "scale": session.scale,
        "swing": session.swing,
        "mode": session.mode,
        "tracks": tracks,
        "patterns": patterns,
        "arrangement": arrangement,
    }
