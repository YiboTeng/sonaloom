"""Ableton Live 11 在线实时电平冒烟检查（快速抓哑巴轨与严重削顶轨，不录制音频）。"""

from __future__ import annotations

import time

from sonaloom.bridge.backend import DawBackend
from sonaloom.verify.models import AuditIssue, AuditReport


def audit_live_meters(
    daw: DawBackend,
    *,
    duration_sec: float = 2.0,
    interval_sec: float = 0.2,
    prefix: str = "SL_",
) -> AuditReport:
    """播放指定秒数并采样所有 SL_ 轨道及 Master 的实时电平峰值，检测无声轨或过载轨。"""
    managed = [
        t for t in daw.list_tracks()
        if t.name.startswith(prefix) and "ref_audio" not in t.name.lower() and "_ref_" not in t.name.lower()
    ]
    peaks: dict[str, float] = {t.name: 0.0 for t in managed}
    master_peak = 0.0

    session = daw.get_session_info()
    was_playing = session.is_playing
    if not was_playing:
        daw.start_playback()

    try:
        steps = max(1, int(duration_sec / interval_sec))
        for _ in range(steps):
            master_peak = max(master_peak, daw.get_master_meter_level())
            for track in managed:
                level = daw.get_track_meter_level(track.index)
                if level > peaks[track.name]:
                    peaks[track.name] = level
            time.sleep(interval_sec)
    finally:
        if not was_playing:
            daw.stop_playback()

    issues: list[AuditIssue] = []
    for name, peak in peaks.items():
        if peak <= 1e-4:
            issues.append(
                AuditIssue(
                    code="silent_track",
                    severity="warn",
                    message=f"轨道 {name} 在采样窗口内实测电平为 0（无声）。",
                    suggestion="确认当前播放位置是否包含该轨 Clip（如 Intro 段鼓未进场属正常），或检查插件激活/静音状态。",
                )
            )
        elif peak >= 0.99:
            issues.append(
                AuditIssue(
                    code="track_clipping",
                    severity="error",
                    message=f"轨道 {name} 输出电平打顶（{peak:.2f}），存在严重削波。",
                    suggestion=f"运行 sonaloom tweak {name} --volume-db 调低 3 dB 留出余量。",
                )
            )

    if master_peak <= 1e-4:
        issues.append(
            AuditIssue(
                code="silent_master",
                severity="error",
                message="Master 总线在采样窗口内无任何输出信号。",
                suggestion="检查 Live 11 音频输出设备、播放头位置及工程是否处于暂停/全部静音状态。",
            )
        )

    passed = not any(i.severity == "error" for i in issues)
    return AuditReport(
        source="live_meters",
        target=f"Ableton Live ({len(managed)} managed tracks)",
        passed=passed,
        metrics={
            "duration_sec": duration_sec,
            "master_peak": round(master_peak, 4),
            "track_peaks": {name: round(val, 4) for name, val in peaks.items()},
        },
        issues=tuple(issues),
    )
