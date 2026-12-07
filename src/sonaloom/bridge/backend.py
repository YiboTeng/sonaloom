"""与具体宿主解耦的 DAW 后端抽象协议（DawBackend）。"""

from __future__ import annotations

from typing import Any, Protocol, Sequence

from sonaloom.bridge.models import (
    BrowserItem,
    DeviceInfo,
    DriverInfo,
    MidiNote,
    SessionInfo,
    TrackSummary,
)


class DawBackend(Protocol):
    """SonaLoom 编曲引擎驱动 DAW 所需的最小能力契约。"""

    def handshake(self) -> DriverInfo: ...

    def get_session_info(self) -> SessionInfo: ...

    def list_tracks(self) -> list[TrackSummary]: ...

    def find_track_by_name(self, name: str) -> TrackSummary: ...

    def delete_tracks_by_prefix(self, prefix: str = "SL_") -> list[str]: ...

    def delete_track_by_name(self, name: str) -> bool: ...

    def get_track_meter_level(self, track_index: int) -> float: ...

    def get_track_volume_db(self, track_index: int) -> float: ...

    def get_master_meter_level(self) -> float: ...

    def set_tempo(self, bpm: float) -> float: ...

    def create_midi_track(self, name: str | None = None, index: int = -1) -> int: ...

    def create_audio_track(self, name: str | None = None, index: int = -1) -> int: ...

    def create_clip(
        self,
        track_index: int,
        clip_index: int,
        length_beats: float,
        name: str | None = None,
    ) -> dict[str, Any]: ...

    def add_notes(
        self,
        track_index: int,
        clip_index: int,
        notes: Sequence[MidiNote],
    ) -> int: ...

    def duplicate_clip_to_arrangement(
        self,
        track_index: int,
        clip_index: int,
        destination_beat: float,
    ) -> dict[str, Any]: ...

    def create_locator(self, name: str, beat: float) -> dict[str, Any]: ...

    def list_browser_items(self, path: str) -> list[BrowserItem]: ...

    def load_browser_item(self, track_index: int, item_uri: str) -> dict[str, Any]: ...

    def get_device_chain(self, track_index: int) -> list[DeviceInfo]: ...

    def set_device_parameter(
        self,
        track_index: int,
        device_index: int,
        parameter_index: int,
        value: float,
    ) -> dict[str, Any]: ...

    def set_track_mixer(
        self,
        track_index: int,
        *,
        volume_db: float | None = None,
        panning: float | None = None,
        mute: bool | None = None,
        solo: bool | None = None,
        sends: dict[int, float] | None = None,
    ) -> dict[str, Any]: ...

    def switch_to_arrangement_view(self) -> None: ...

    def start_playback(self) -> None: ...

    def stop_playback(self) -> None: ...

    def fire_clip(self, track_index: int, clip_index: int) -> dict[str, Any]: ...

    def stop_all_clips(self) -> None: ...
