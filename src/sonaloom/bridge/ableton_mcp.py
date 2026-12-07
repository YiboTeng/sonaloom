"""直连外部 AbletonMCP Remote Script 的 DAW 适配器。"""

from __future__ import annotations

import json
import socket
from typing import Any, Callable, Sequence

from sonaloom.bridge.models import (
    BrowserItem,
    DeviceInfo,
    DeviceParameter,
    DriverInfo,
    MidiNote,
    SessionInfo,
    TrackSummary,
)

TransportFn = Callable[[str, dict[str, Any]], dict[str, Any]]


class AbletonMcpError(RuntimeError):
    """外部 AbletonMCP 驱动返回错误状态时抛出的异常。"""


class AbletonMcpAdapter:
    """基于本地 TCP JSON 协议与 AbletonMCP 通信的 DawBackend 实现。

    外部驱动通过 uvx 独立安装，与本仓库源码完全隔离：
        uvx --from ableton-mcp ableton-mcp-install-script
    """

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 9877,
        timeout: float = 15.0,
        transport: TransportFn | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout
        self._transport = transport or self._tcp_send

    def _tcp_send(self, command_type: str, params: dict[str, Any]) -> dict[str, Any]:
        payload = json.dumps({"type": command_type, "params": params}).encode("utf-8")
        with socket.create_connection((self.host, self.port), timeout=self.timeout) as sock:
            sock.settimeout(self.timeout)
            sock.sendall(payload)
            chunks: list[bytes] = []
            while True:
                chunk = sock.recv(65536)
                if not chunk:
                    raise AbletonMcpError(f"Connection closed during '{command_type}'")
                chunks.append(chunk)
                try:
                    return json.loads(b"".join(chunks).decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    continue

    def _call(self, command_type: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        response = self._transport(command_type, params or {})
        if response.get("status") != "success":
            raise AbletonMcpError(response.get("message", f"Command '{command_type}' failed"))
        return response["result"]

    def handshake(self) -> DriverInfo:
        """查询外部驱动版本与支持的 capabilities 列表。"""
        data = self._call("get_script_info")
        return DriverInfo(
            name=data["name"],
            version=data["script_version"],
            protocol_version=data["protocol_version"],
            port=data["port"],
            capabilities=tuple(data["capabilities"]),
        )

    def get_session_info(self) -> SessionInfo:
        """读取当前 Live 工程的 BPM、轨道数量与走带信息。"""
        data = self._call("get_session_info")
        return SessionInfo(
            tempo=data["tempo"],
            track_count=data["track_count"],
            return_track_count=data["return_track_count"],
            is_playing=data["is_playing"],
            current_song_time=data["current_song_time"],
        )

    def list_tracks(self) -> list[TrackSummary]:
        """获取当前工程中所有常规轨道的索引、名称与 target_id。"""
        data = self._call("get_tracks_overview")
        return [
            TrackSummary(
                index=t["track_index"],
                name=t["name"],
                target_id=t["target_id"],
                track_type=t["type"],
            )
            for t in data["tracks"]
        ]

    def find_track_by_name(self, name: str) -> TrackSummary:
        """按轨道名查找工程中的目标轨道，未找到时抛出 KeyError。"""
        for track in self.list_tracks():
            if track.name == name:
                return track
        raise KeyError(f"Track not found in Ableton session: {name}")

    def delete_tracks_by_prefix(self, prefix: str = "SL_") -> list[str]:
        """仅删除名称以指定前缀（默认 SL_）开头的托管轨道，绝不触碰用户自有轨道。"""
        all_tracks = self.list_tracks()
        targets = [t for t in all_tracks if t.name.startswith(prefix)]
        # Ableton Live 禁止将工程删成 0 轨，若全为托管轨则先建 1 条默认空轨占位
        if targets and len(targets) == len(all_tracks):
            self.create_midi_track(name="1-MIDI")
        deleted: list[str] = []
        # 从高索引向低索引倒序删除，防止轨道索引前移导致错位
        for track in reversed(targets):
            self._call(
                "edit_structure",
                {
                    "action": "delete_track",
                    "track_index": track.index,
                    "target_id": track.target_id,
                },
            )
            deleted.append(track.name)
        return list(reversed(deleted))

    def delete_track_by_name(self, name: str) -> bool:
        """删除单条以 SL_ 开头的托管轨道（供 --only-track 局部重建使用）。"""
        if not name.startswith("SL_"):
            raise ValueError(f"Refusing to delete non-SL_ track: {name}")
        targets = [t for t in self.list_tracks() if t.name == name]
        for track in reversed(targets):
            self._call(
                "edit_structure",
                {
                    "action": "delete_track",
                    "track_index": track.index,
                    "target_id": track.target_id,
                },
            )
        return bool(targets)

    def get_track_meter_level(self, track_index: int) -> float:
        """读取指定轨道当前的实时输出电平（0.0 ~ 1.0+）。"""
        data = self._call("get_track_info", {"track_index": track_index})
        return float(data.get("output_meter_level", 0.0))

    def get_track_volume_db(self, track_index: int) -> float:
        """读取指定轨道混音台推子的当前 dB 值。"""
        vol = self._call("get_mixer_state", {"track_index": track_index}).get("volume", {})
        db = vol.get("db")
        return float(db) if db is not None else -60.0

    def get_master_meter_level(self) -> float:
        """读取 Master 总线当前的实时输出电平（0.0 ~ 1.0+）。"""
        data = self._call("get_session_info")
        return float(data.get("master_track", {}).get("output_meter_level", 0.0))

    def set_tempo(self, bpm: float) -> float:
        return self._call("set_tempo", {"tempo": bpm})["tempo"]

    def create_midi_track(self, name: str | None = None, index: int = -1) -> int:
        track_index = self._call("create_midi_track", {"index": index})["index"]
        if name:
            self._call("set_track_name", {"track_index": track_index, "name": name})
        return track_index

    def create_audio_track(self, name: str | None = None, index: int = -1) -> int:
        track_index = self._call("create_audio_track", {"index": index})["index"]
        if name:
            self._call("set_track_name", {"track_index": track_index, "name": name})
        return track_index

    def create_clip(
        self,
        track_index: int,
        clip_index: int,
        length_beats: float,
        name: str | None = None,
    ) -> dict[str, Any]:
        result = self._call(
            "create_clip",
            {"track_index": track_index, "clip_index": clip_index, "length": length_beats},
        )
        if name:
            self._call(
                "set_clip_name",
                {"track_index": track_index, "clip_index": clip_index, "name": name},
            )
        return result

    def add_notes(
        self,
        track_index: int,
        clip_index: int,
        notes: Sequence[MidiNote],
    ) -> int:
        result = self._call(
            "add_notes_to_clip",
            {
                "track_index": track_index,
                "clip_index": clip_index,
                "notes": [note.to_payload() for note in notes],
            },
        )
        return result["note_count"]

    def duplicate_clip_to_arrangement(
        self,
        track_index: int,
        clip_index: int,
        destination_beat: float,
    ) -> dict[str, Any]:
        return self._call(
            "duplicate_session_clip_to_arrangement",
            {
                "track_index": track_index,
                "clip_index": clip_index,
                "destination_time": destination_beat,
            },
        )

    def create_locator(self, name: str, beat: float) -> dict[str, Any]:
        return self._call("create_locator", {"name": name, "time": beat})

    def list_browser_items(self, path: str) -> list[BrowserItem]:
        data = self._call("get_browser_items_at_path", {"path": path})
        return [
            BrowserItem(
                name=item["name"],
                uri=item["uri"],
                is_folder=item["is_folder"],
                is_loadable=item["is_loadable"],
            )
            for item in data["items"]
        ]

    def load_browser_item(self, track_index: int, item_uri: str) -> dict[str, Any]:
        return self._call(
            "load_browser_item",
            {"track_index": track_index, "item_uri": item_uri},
        )

    def get_device_chain(self, track_index: int) -> list[DeviceInfo]:
        data = self._call("get_device_chain", {"track_index": track_index})
        devices: list[DeviceInfo] = []
        for idx, dev in enumerate(data["devices"]):
            params = tuple(
                DeviceParameter(
                    index=p["parameter_index"],
                    name=p["name"],
                    value=p["value"],
                    min_value=p["min"],
                    max_value=p["max"],
                    display=p.get("display", ""),
                )
                for p in dev["parameters"]
            )
            devices.append(
                DeviceInfo(
                    index=idx,
                    name=dev["name"],
                    class_name=dev["class_name"],
                    parameters=params,
                )
            )
        return devices

    def set_device_parameter(
        self,
        track_index: int,
        device_index: int,
        parameter_index: int,
        value: float,
    ) -> dict[str, Any]:
        return self._call(
            "set_device_parameter",
            {
                "track_index": track_index,
                "device_index": device_index,
                "parameter_index": parameter_index,
                "value": value,
            },
        )

    def set_track_mixer(
        self,
        track_index: int,
        *,
        volume_db: float | None = None,
        panning: float | None = None,
        mute: bool | None = None,
        solo: bool | None = None,
        sends: dict[int, float] | None = None,
    ) -> dict[str, Any]:
        # AbletonMCP 写入混音台前要求先读取轨道 target_id 以校验目标对象一致
        target_id = self._call("get_mixer_state", {"track_index": track_index})["target_id"]
        params: dict[str, Any] = {"track_index": track_index, "target_id": target_id}
        if volume_db is not None:
            params["volume_db"] = volume_db
        if panning is not None:
            params["panning"] = panning
        if mute is not None:
            params["mute"] = mute
        if solo is not None:
            params["solo"] = solo
        if sends is not None:
            params["sends"] = {str(k): v for k, v in sends.items()}
        return self._call("set_track_mixer", params)

    def switch_to_arrangement_view(self) -> None:
        self._call("switch_to_arrangement_view")

    def start_playback(self) -> None:
        self._call("start_playback")

    def stop_playback(self) -> None:
        self._call("stop_playback")

    def fire_clip(self, track_index: int, clip_index: int) -> dict[str, Any]:
        return self._call("fire_clip", {"track_index": track_index, "clip_index": clip_index})

    def stop_all_clips(self) -> None:
        self._call("stop_all_clips")
