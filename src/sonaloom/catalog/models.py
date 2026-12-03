"""本机音色与采样资产图谱（SoundCatalog）的数据模型。"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class PitchCalibration:
    """单音采样（如 808）的实测基频标定结果与 Simpler 补偿参数。"""

    root_note: str
    root_midi: int
    cents_offset: float
    transpose_to_c: int
    detune_cents: float


@dataclass(frozen=True)
class AssetEntry:
    """单个可用音色、插件、自定义 .adg Rack 或本地采样的结构化索引条目。"""

    id: str
    name: str
    category: str
    uri: str
    source: str
    tags: tuple[str, ...] = ()
    path: str = ""
    pitch: PitchCalibration | None = None
    macros: tuple[str, ...] = ()


@dataclass(frozen=True)
class SoundCatalog:
    """本机音色资产全量或精选索引表。"""

    schema_version: str
    daw: str
    assets: dict[str, AssetEntry] = field(default_factory=dict)
