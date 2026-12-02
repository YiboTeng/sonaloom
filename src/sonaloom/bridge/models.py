"""DAW 桥接层通用的领域数据模型。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class MidiNote:
    """对齐 Ableton Live Clip 拍点坐标的单条 MIDI 音符事件。"""

    pitch: int
    start_time: float
    duration: float
    velocity: int = 100
    mute: bool = False

    def to_payload(self) -> dict[str, Any]:
        """序列化为 AbletonMCP 的 JSON 协议字典。"""
        return {
            "pitch": self.pitch,
            "start_time": self.start_time,
            "duration": self.duration,
            "velocity": self.velocity,
            "mute": self.mute,
        }


@dataclass(frozen=True)
class DriverInfo:
    """外部 DAW 驱动握手返回的版本与能力元数据。"""

    name: str
    version: str
    protocol_version: int
    port: int
    capabilities: tuple[str, ...]


@dataclass(frozen=True)
class SessionInfo:
    """当前 DAW 工程的曲速、轨道数与走带状态快照。"""

    tempo: float
    track_count: int
    return_track_count: int
    is_playing: bool
    current_song_time: float


@dataclass(frozen=True)
class BrowserItem:
    """Ableton Browser 树中的可浏览目录或可加载项。"""

    name: str
    uri: str
    is_folder: bool
    is_loadable: bool


@dataclass(frozen=True)
class DeviceParameter:
    """原生设备或第三方插件对外暴露的单个参数。"""

    index: int
    name: str
    value: float
    min_value: float
    max_value: float
    display: str = ""


@dataclass(frozen=True)
class DeviceInfo:
    """轨道设备链中的单个设备及其参数列表。"""

    index: int
    name: str
    class_name: str
    parameters: tuple[DeviceParameter, ...]


@dataclass(frozen=True)
class TrackSummary:
    """工程中单条常规轨道的概览与身份令牌（target_id）。"""

    index: int
    name: str
    target_id: str
    track_type: str = "midi"
