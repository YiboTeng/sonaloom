"""本机音色与采样资产图谱：扫描、808 基频标定、持久化与 catalog:// 语义解析。"""

from sonaloom.catalog.models import AssetEntry, PitchCalibration, SoundCatalog
from sonaloom.catalog.pitch import detect_sample_pitch, midi_to_note_name
from sonaloom.catalog.scanner import (
    build_curated_catalog,
    inspect_rack_macros,
    scan_live_catalog,
    scan_sample_directory,
    slugify_name,
)
from sonaloom.catalog.store import (
    CATALOG_SCHEME,
    DEFAULT_CATALOG_PATH,
    DEFAULT_CURATED_PATH,
    load_catalog,
    resolve_asset_uri,
    resolve_beat_spec_assets,
    save_catalog,
)

__all__ = [
    "AssetEntry",
    "CATALOG_SCHEME",
    "DEFAULT_CATALOG_PATH",
    "DEFAULT_CURATED_PATH",
    "PitchCalibration",
    "SoundCatalog",
    "build_curated_catalog",
    "detect_sample_pitch",
    "inspect_rack_macros",
    "load_catalog",
    "midi_to_note_name",
    "resolve_asset_uri",
    "resolve_beat_spec_assets",
    "save_catalog",
    "scan_live_catalog",
    "scan_sample_directory",
    "slugify_name",
]
