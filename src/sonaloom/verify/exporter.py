"""可选的 macOS AppleScript 快捷键兜底：激活 Ableton Live 11 并呼出导出窗口。"""

from __future__ import annotations

import subprocess

EXPORT_SHORTCUT_SCRIPT = """
tell application "Ableton Live 11 Suite" to activate
delay 0.4
tell application "System Events"
    keystroke "r" using {command down, shift down}
end tell
"""


def trigger_live_export_dialog() -> dict[str, object]:
    """通过 macOS osascript 向 Live 11 发送 Cmd+Shift+R 打开导出弹窗（需系统辅助功能权限）。"""
    proc = subprocess.run(
        ["osascript", "-e", EXPORT_SHORTCUT_SCRIPT],
        capture_output=True,
        text=True,
        check=False,
    )
    return {
        "triggered": proc.returncode == 0,
        "returncode": proc.returncode,
        "stderr": proc.stderr.strip(),
    }
