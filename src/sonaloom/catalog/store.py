"""SoundCatalog JSON 持久化与 BeatSpec 的 catalog:// 语义 URI 解析器。"""

from __future__ import annotations

from dataclasses import asdict, replace
import json
from pathlib import Path

from sonaloom.catalog.models import AssetEntry, PitchCalibration, SoundCatalog
from sonaloom.spec.models import BeatSpec, EffectSpec, TrackSpec

CATALOG_SCHEME = "catalog://"
DEFAULT_CATALOG_PATH = Path("knowledge/catalog/sound-catalog.json")
DEFAULT_CURATED_PATH = Path("knowledge/catalog/curated-catalog.json")


def save_catalog(catalog: SoundCatalog, path: str | Path) -> Path:
    """将 SoundCatalog 序列化写入 JSON 文件。"""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": catalog.schema_version,
        "daw": catalog.daw,
        "asset_count": len(catalog.assets),
        "assets": {asset_id: asdict(entry) for asset_id, entry in sorted(catalog.assets.items())},
    }
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return target


def load_catalog(path: str | Path) -> SoundCatalog:
    """从 JSON 文件加载 SoundCatalog。"""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    assets: dict[str, AssetEntry] = {}
    for asset_id, item in raw["assets"].items():
        pitch_raw = item.get("pitch")
        pitch = PitchCalibration(**pitch_raw) if pitch_raw else None
        assets[asset_id] = AssetEntry(
            id=item["id"],
            name=item["name"],
            category=item["category"],
            uri=item["uri"],
            source=item["source"],
            tags=tuple(item.get("tags", ())),
            path=item.get("path", ""),
            pitch=pitch,
            macros=tuple(item.get("macros", ())),
        )
    return SoundCatalog(
        schema_version=raw.get("schema_version", "1.0"),
        daw=raw.get("daw", "Ableton Live 11 Suite"),
        assets=assets,
    )


def resolve_asset_uri(ref: str, catalog: SoundCatalog) -> str:
    """解析 'catalog://<id>' 语义引用为真实 DAW URI；非 catalog:// 原始 URI 原样透传。"""
    if not ref.startswith(CATALOG_SCHEME):
        return ref
    asset_id = ref[len(CATALOG_SCHEME) :]
    return catalog.assets[asset_id].uri


def resolve_beat_spec_assets(spec: BeatSpec, catalog: SoundCatalog) -> BeatSpec:
    """将 BeatSpec 中所有轨道音源与效果器的 catalog:// 引用统一展开为真实 URI。"""
    resolved_tracks: list[TrackSpec] = []
    for track in spec.tracks:
        resolved_fx = tuple(
            EffectSpec(uri=resolve_asset_uri(fx.uri, catalog), params=fx.params)
            for fx in track.effects
        )
        resolved_tracks.append(
            replace(
                track,
                instrument_uri=resolve_asset_uri(track.instrument_uri, catalog),
                effects=resolved_fx,
            )
        )
    return replace(spec, tracks=tuple(resolved_tracks))
