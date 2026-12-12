"""基于 Ableton Live 11 实时输出电平表的闭环自动定标（Auto Gain-Staging）。

彻底解决“不同合成器/饱和插件隐藏增益差异达 10–15 dB，导致固定推子 dB 无法保证平衡”的痛点：
通过短时触发 Session 场景并读取每轨真实的 `output_meter_level`，按角色感知响度目标阶梯
（瞬态鼓 vs 持续全频 Pad/808 vs 前排单音 Lead）做 1–2 轮比例闭环推子收敛。
"""

from __future__ import annotations

import time
from typing import Any

from sonaloom.bridge.backend import DawBackend
from sonaloom.cocreate.session import CoCreateSession

# 正常初混态的目标真实表头峰值（0.0~1.0，区分持续宽频 Pad/808 与稀疏单音 Lead 的人耳响度差）
ROLE_TARGET_METER_NORMAL: dict[str, float] = {
    "drums": 0.76,
    "bass808": 0.68,
    "chords": 0.54,
    "lead": 0.73,
    "extra": 0.56,
}

# 试听聚光灯态：推送新轨给用户三选一时，已锁定背景轨目标表头再退一档，把舞台彻底让给试听主角
ROLE_TARGET_METER_SPOTLIGHT: dict[str, float] = {
    "drums": 0.64,
    "bass808": 0.56,
    "chords": 0.44,
    "lead": 0.60,
    "extra": 0.46,
}

AUDITION_HERO_TARGET_METER = 0.74
# Ableton Live 对数表头 0.40..0.85 工作区间近似斜率：1.0 dB ≈ 0.021 表头单位
METER_TO_DB_GAIN = 46.0
MIN_FADER_DB = -42.0
MAX_FADER_DB = 4.0
MAX_STEP_DOWN_DB = -12.0
MAX_STEP_UP_DB = 10.0


def _infer_role_from_name(track_label: str, stage_hint: str = "", fallback: str = "extra") -> str:
    """优先根据轨道自身 id/name 判断混音角色，避免 drums_808 组合阶段名把 808 误判成鼓组。"""
    for text in (track_label.lower(), stage_hint.lower()):
        if not text:
            continue
        if any(k in text for k in ("808", "sub", "bass", "reese")):
            return "bass808"
        if "drum" in text:
            return "drums"
        if any(k in text for k in ("lead", "melody", "bell", "hook", "hero", "cry", "glass")):
            return "lead"
        if any(k in text for k in ("chord", "pad", "anchor", "keys")):
            return "chords"
    return fallback


def _is_reference_track_name(name: str) -> bool:
    """判断是否为默认静音的参考音轨（混音与闭环自动定标一律跳过，不纳入平衡计算）。"""
    low = name.lower()
    return low.startswith("sl_ref_") or "ref_audio" in low or "_ref_" in low or low.endswith("_ref") or "reference" in low


def _build_track_targets(
    session: CoCreateSession,
    live_tracks: list[Any],
    *,
    spotlight: bool,
) -> tuple[dict[str, tuple[int, str, float]], list[tuple[int, list[int]]]]:
    """构建 {track_name: (track_index, mix_role, target_meter)} 及需要采样的 (scene_idx, track_indices)。"""
    live_by_name = {t.name: t.index for t in live_tracks}
    role_map = ROLE_TARGET_METER_SPOTLIGHT if spotlight else ROLE_TARGET_METER_NORMAL
    targets: dict[str, tuple[int, str, float]] = {}

    locked_indices: list[int] = []
    for role_id, rdata in session.locked_roles.items():
        for tr in rdata.get("tracks", []):
            if tr.get("is_reference") or tr.get("mute"):
                continue
            tname = tr["name"]
            if tname not in live_by_name or _is_reference_track_name(tname):
                continue
            mix_role = _infer_role_from_name(f"{tr.get('id', '')}_{tname}", stage_hint=role_id)
            targets[tname] = (live_by_name[tname], mix_role, role_map[mix_role])
            locked_indices.append(live_by_name[tname])

    scenes: list[tuple[int, list[int]]] = []
    aud = session.active_audition
    if aud is not None and aud.rendered_track_names:
        aud_live = [
            name for name in aud.rendered_track_names
            if name in live_by_name and not _is_reference_track_name(name)
        ]
        for tname in aud_live:
            mix_role = _infer_role_from_name(tname, stage_hint=aud.stage)
            # 试听轨为本轮绝对主角：Lead/旋律取 AUDITION_HERO_TARGET_METER，其余角色取正常初混高位
            hero_target = (
                AUDITION_HERO_TARGET_METER
                if mix_role == "lead"
                else ROLE_TARGET_METER_NORMAL[mix_role]
            )
            targets[tname] = (live_by_name[tname], mix_role, hero_target)

        if aud.mode == "tracks":
            # mode="tracks" 时，每个备选（A/B/C）各自独占 1 行 Scene，逐行独立采样
            opt_keys = [k for k in ("A", "B", "C") if k in aud.options]
            for row_idx, key in enumerate(opt_keys):
                prefix = f"SL_Aud_{key}_"
                row_aud_idxs = [live_by_name[n] for n in aud_live if n.startswith(prefix)]
                if row_aud_idxs:
                    scenes.append((row_idx, locked_indices + row_aud_idxs))
        else:
            scenes.append((0, locked_indices + [live_by_name[n] for n in aud_live]))
    elif locked_indices:
        scenes.append((0, locked_indices))

    return targets, scenes


def _sample_scene_peaks(
    daw: DawBackend,
    scene_idx: int,
    track_indices: list[int],
    *,
    sample_sec: float,
    poll_interval: float = 0.08,
) -> dict[int, float]:
    """独立触发指定 Scene 行的所有 Clip，采样持续时间内的真实表头峰值。"""
    daw.stop_all_clips()
    for tidx in track_indices:
        daw.fire_clip(tidx, scene_idx)
    if sample_sec > 0:
        time.sleep(min(0.28, sample_sec * 0.25))

    peaks: dict[int, float] = {tidx: 0.0 for tidx in track_indices}
    deadline = time.time() + max(0.0, sample_sec)
    while True:
        for tidx in track_indices:
            lvl = float(daw.get_track_meter_level(tidx))
            if lvl > peaks[tidx]:
                peaks[tidx] = lvl
        if time.time() >= deadline:
            break
        time.sleep(poll_interval)
    return peaks


def _sync_calibrated_volumes_to_session(
    session: CoCreateSession,
    final_faders: dict[str, float],
    *,
    spotlight: bool,
) -> None:
    """将实测校准后的推子写回 CoCreateSession，供后续 lock / expand 直接沿用。"""
    for role_id, rdata in session.locked_roles.items():
        for tr in rdata.get("tracks", []):
            tname = tr["name"]
            if tname not in final_faders:
                continue
            if spotlight:
                mix_role = _infer_role_from_name(f"{tr.get('id', '')}_{tname}", stage_hint=role_id)
                # 聚光灯态下反推出标准初混态的基础推子，确保 lock 恢复时无缝回到平衡态
                lift_db = (ROLE_TARGET_METER_NORMAL[mix_role] - ROLE_TARGET_METER_SPOTLIGHT[mix_role]) * METER_TO_DB_GAIN
                tr["volume_db"] = round(min(MAX_FADER_DB, final_faders[tname] + lift_db), 2)
            else:
                tr["volume_db"] = round(final_faders[tname], 2)
            tr["_meter_calibrated"] = True

    aud = session.active_audition
    if aud is not None:
        for key, opt in aud.options.items():
            for tr in opt.get("tracks", []):
                clean = tr["name"].removeprefix("SL_Aud_").removeprefix("SL_")
                cand_names = [
                    f"SL_Aud_{key}_{clean}",
                    f"SL_Aud_{aud.stage}_{clean}",
                    tr["name"],
                ]
                for cname in cand_names:
                    if cname in final_faders:
                        tr["volume_db"] = round(final_faders[cname], 2)
                        tr["_meter_calibrated"] = True
                        break


def auto_level_cocreate_session(
    session: CoCreateSession,
    daw: DawBackend,
    *,
    spotlight: bool = True,
    iterations: int = 2,
    sample_sec: float = 1.6,
    tolerance: float = 0.025,
) -> dict[str, Any]:
    """对 Live 11 当前共创轨道执行基于真实输出表头的闭环自动定标。"""
    live_tracks = daw.list_tracks()
    targets, scenes = _build_track_targets(session, live_tracks, spotlight=spotlight)
    if not targets or not scenes:
        return {"calibrated": False, "reason": "no_active_tracks", "tracks": {}}

    idx_to_name = {info[0]: name for name, info in targets.items()}
    final_peaks: dict[str, float] = {}
    final_faders: dict[str, float] = {}

    try:
        for _ in range(max(1, iterations)):
            merged_peaks: dict[int, float] = {}
            for scene_idx, track_idxs in scenes:
                scene_peaks = _sample_scene_peaks(daw, scene_idx, track_idxs, sample_sec=sample_sec)
                for tidx, val in scene_peaks.items():
                    merged_peaks[tidx] = max(merged_peaks.get(tidx, 0.0), val)

            adjusted_any = False
            for tidx, peak in merged_peaks.items():
                tname = idx_to_name[tidx]
                _, _, target_meter = targets[tname]
                final_peaks[tname] = round(peak, 3)
                cur_db = daw.get_track_volume_db(tidx)
                final_faders[tname] = round(cur_db, 2)
                if peak < 0.02:
                    continue
                err = target_meter - peak
                if abs(err) <= tolerance:
                    continue
                delta_db = max(MAX_STEP_DOWN_DB, min(MAX_STEP_UP_DB, err * METER_TO_DB_GAIN))
                new_db = round(max(MIN_FADER_DB, min(MAX_FADER_DB, cur_db + delta_db)), 2)
                if abs(new_db - cur_db) >= 0.2:
                    daw.set_track_mixer(tidx, volume_db=new_db)
                    final_faders[tname] = new_db
                    adjusted_any = True

            if not adjusted_any:
                break

        # 若最后一次迭代调整了推子，补采 1 轮极短校验表头以便精确回报最终状态
        verify_peaks: dict[int, float] = {}
        for scene_idx, track_idxs in scenes:
            sp = _sample_scene_peaks(daw, scene_idx, track_idxs, sample_sec=min(1.2, sample_sec))
            for tidx, val in sp.items():
                verify_peaks[tidx] = max(verify_peaks.get(tidx, 0.0), val)
        for tidx, peak in verify_peaks.items():
            final_peaks[idx_to_name[tidx]] = round(peak, 3)
    finally:
        daw.stop_playback()
        daw.stop_all_clips()

    _sync_calibrated_volumes_to_session(session, final_faders, spotlight=spotlight)

    return {
        "calibrated": True,
        "mode": "spotlight" if spotlight else "normal",
        "tracks": {
            tname: {
                "role": targets[tname][1],
                "target_meter": targets[tname][2],
                "measured_peak": final_peaks.get(tname, 0.0),
                "volume_db": final_faders.get(tname, 0.0),
            }
            for tname in targets
        },
    }
