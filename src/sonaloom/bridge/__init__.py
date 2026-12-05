"""DAW 桥接层对外接口、适配器与工程渲染器。"""

from sonaloom.bridge.ableton_mcp import AbletonMcpAdapter, AbletonMcpError
from sonaloom.bridge.backend import DawBackend
from sonaloom.bridge.models import (
    BrowserItem,
    DeviceInfo,
    DeviceParameter,
    DriverInfo,
    MidiNote,
    SessionInfo,
    TrackSummary,
)
from sonaloom.bridge.renderer import (
    FX_PRESETS,
    MANAGED_TRACK_PREFIX,
    hz_to_auto_filter_freq,
    render_beat_to_daw,
    resolve_effect_params,
    tweak_track_in_place,
)
from sonaloom.bridge.synth_presets import SYNTH_PRESETS, resolve_instrument_params

__all__ = [
    "AbletonMcpAdapter",
    "AbletonMcpError",
    "BrowserItem",
    "DawBackend",
    "DeviceInfo",
    "DeviceParameter",
    "DriverInfo",
    "FX_PRESETS",
    "MANAGED_TRACK_PREFIX",
    "MidiNote",
    "SYNTH_PRESETS",
    "SessionInfo",
    "TrackSummary",
    "hz_to_auto_filter_freq",
    "render_beat_to_daw",
    "resolve_effect_params",
    "resolve_instrument_params",
    "tweak_track_in_place",
]
