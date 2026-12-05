"""Ableton Live 11 本机资产扫描器、用户 .adg 宏识别与本地采样目录扫描器。"""

from __future__ import annotations

from pathlib import Path
import re
from typing import Sequence

from sonaloom.bridge.backend import DawBackend
from sonaloom.catalog.models import AssetEntry, SoundCatalog
from sonaloom.catalog.pitch import detect_sample_pitch

# 本机 Live 11 工厂库与效果器目录映射：(browser_path, category, source)
LIVE_FACTORY_PATHS: tuple[tuple[str, str, str], ...] = (
    ("instruments", "synth", "live_factory"),
    ("drums", "drums", "live_factory"),
    ("sounds/Bass", "bass", "live_factory"),
    ("sounds/Synth Keys", "keys", "live_factory"),
    ("sounds/Piano & Keys", "keys", "live_factory"),
    ("sounds/Synth Lead", "lead", "live_factory"),
    ("sounds/Pad", "pad", "live_factory"),
    ("audio_effects/EQ & Filters", "fx", "live_factory"),
    ("audio_effects/Drive & Color", "fx", "live_factory"),
    ("audio_effects/Dynamics", "fx", "live_factory"),
    ("audio_effects/Delay & Loop", "fx", "live_factory"),
    ("audio_effects/Reverb & Resonance", "fx", "live_factory"),
    ("audio_effects/Pitch & Modulation", "fx", "live_factory"),
)

# 已知第三方音源厂牌/插件名，用于在 VST3 扫描中区分 synth 与 fx
KNOWN_SYNTH_PLUGINS = frozenset(
    {"serum", "omnisphere", "keyscape", "trilian", "kontakt", "massive", "twin 2", "twin 3", "one"}
)

TAG_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("808", "808"),
    ("reese", "reese"),
    ("sub", "sub"),
    ("saw", "saw"),
    ("bell", "bell"),
    ("piano", "piano"),
    ("e-piano", "epiano"),
    ("pluck", "pluck"),
    ("dark", "dark"),
    ("glide", "glide"),
    ("pad", "pad"),
    ("flute", "flute"),
    ("boom", "boombap"),
    ("lo-fi", "lofi"),
    ("verb", "reverb"),
    ("delay", "delay"),
    ("echo", "delay"),
    ("eq", "eq"),
    ("filter", "filter"),
    ("saturat", "saturation"),
    ("ott", "multiband"),
    ("comp", "compressor"),
    ("limit", "limiter"),
    ("buss", "drum_buss"),
    ("chorus", "chorus"),
)

# 面向 Agent 的高频精选白名单（精确匹配资产 ID，避免 700+ 全量条目挤爆上下文）
CURATED_ASSET_IDS = frozenset(
    {
        # 鼓组
        "drums/808_core_kit",
        "drums/boom_bap_kit",
        "drums/lo_fi_tech_kit",
        "drums/subtle_electronics_kit",
        "drums/909_core_kit",
        # 808 / Reese / Sub 低音
        "bass/hip_hop_sub_bass",
        "bass/808_drifter",
        "bass/808_pure",
        "bass/sub_808_pitch_boom",
        "bass/reese_bass_filtered",
        "bass/basic_reese_bass",
        "bass/basic_analog_bass",
        "bass/basic_sub_sine",
        # 键盘 / 钢琴 / 钟声
        "keys/dark_sky_keys",
        "keys/basic_bell_keys",
        "keys/fuzzy_analog_keys",
        "keys/e_piano_dreamy",
        "keys/e_piano_mki_mellow",
        "keys/e_piano_cheap",
        "keys/childhood_home_piano",
        "keys/bellatine",
        "keys/plucked_keys",
        # Pad 铺底
        "pad/biig_saw_pad",
        "pad/dark_poly_pad",
        "pad/dark_corner_pad",
        "pad/5ths_detuned_pad",
        "pad/after_glow_pad",
        "pad/atmos_pad",
        # 合成器 Lead
        "lead/saw_stack",
        "lead/saw_detune_sync_lead",
        "lead/fm_glide_lead",
        "lead/basic_glide_lead",
        "lead/basic_sine_drive_lead",
        "lead/synthetic_flute",
        "lead/air_flute_magnus",
        # Live 11 原生可代码直控捏音色合成器（全参数开放）
        "synth/drift",
        "synth/wavetable",
        "synth/analog",
        "synth/operator",
        # 第三方重型音源（建议封装 .adg 后使用）
        "synth/serum",
        "synth/omnisphere",
        "synth/keyscape",
        # 核心效果器（原生 + 第三方 VST3，优先收录实测 100% 暴露参数的前卫创意 FX）
        "fx/drum_buss",
        "fx/saturator",
        "fx/chorus_ensemble",
        "fx/auto_pan",
        "fx/redux",
        "fx/beat_repeat",
        "fx/eq_eight",
        "fx/auto_filter",
        "fx/glue_compressor",
        "fx/compressor",
        "fx/limiter",
        "fx/ott",
        "fx/valhalla_vintage_verb",
        "fx/valhalla_delay",
        "fx/valhalla_shimmer",
        "fx/valhalla_room",
        "fx/valhalla_plate",
        "fx/valhalla_supermassive",
        "fx/one_knob_pumper_stereo",
        "fx/retro_fi_stereo",
        "fx/abbey_road_j37_tape_stereo",
        "fx/black_box_analog_design_hg_2_ms",
        "fx/sausage_fattener",
        "fx/endless_smile",
        "fx/submerge",
        "fx/pro_q_4",
        "fx/pro_q_3",
        "fx/saturn_2",
        "fx/pro_c_2",
        "fx/pro_l_2",
    }
)


def slugify_name(name: str) -> str:
    """将预设文件名转为干净的蛇形标识符（支持驼峰拆分并去除扩展名）。"""
    stem = re.sub(r"\.(adg|adv|amxd|wav|aiff|flac)$", "", name, flags=re.IGNORECASE)
    stem = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", stem)
    slug = re.sub(r"[^a-z0-9]+", "_", stem.lower()).strip("_")
    return slug or "asset"


def infer_tags(name: str, category: str, extra: Sequence[str] = ()) -> tuple[str, ...]:
    """根据名称与分类提取简洁的语义标签。"""
    lower = name.lower()
    tags = [category, *extra]
    for keyword, tag in TAG_KEYWORDS:
        if keyword in lower and tag not in tags:
            tags.append(tag)
    return tuple(tags)


def _unique_id(assets: dict[str, AssetEntry], category: str, name: str) -> str:
    base = f"{category}/{slugify_name(name)}"
    if base not in assets:
        return base
    idx = 2
    while f"{base}_{idx}" in assets:
        idx += 1
    return f"{base}_{idx}"


def inspect_rack_macros(daw: DawBackend, item_uri: str) -> tuple[str, ...]:
    """在临时 SL_Probe_Rack 轨加载 .adg 并提取其 Macro 旋钮名称，随后自动删除临时轨。"""
    track_index = daw.create_midi_track(name="SL_Probe_Rack")
    try:
        daw.load_browser_item(track_index, item_uri)
        chain = daw.get_device_chain(track_index)
        if not chain:
            return ()
        return tuple(
            p.name for p in chain[0].parameters if p.name != "Device On" and not p.name.startswith("Chain")
        )
    finally:
        daw.delete_tracks_by_prefix("SL_Probe_Rack")


def _scan_user_library_recursive(
    daw: DawBackend,
    path: str,
    assets: dict[str, AssetEntry],
    *,
    probe_macros: bool = False,
) -> None:
    """递归扫描 User Library 下的自定义 .adg / .adv 预设并收录。"""
    for item in daw.list_browser_items(path):
        if item.is_folder:
            _scan_user_library_recursive(daw, f"{path}/{item.name}", assets, probe_macros=probe_macros)
        elif item.is_loadable and item.name.lower().endswith((".adg", ".adv")):
            asset_id = _unique_id(assets, "user_rack", item.name)
            macros = inspect_rack_macros(daw, item.uri) if (probe_macros and item.name.lower().endswith(".adg")) else ()
            assets[asset_id] = AssetEntry(
                id=asset_id,
                name=item.name,
                category="user_rack",
                uri=item.uri,
                source="user_library",
                tags=infer_tags(item.name, "user_rack", ("custom",)),
                path=f"{path}/{item.name}",
                macros=macros,
            )


def scan_sample_directory(
    sample_dir: str | Path,
    assets: dict[str, AssetEntry],
) -> None:
    """扫描本地外部采样目录中的音频文件，并对 808/Bass 采样自动执行 YIN 基频标定。"""
    root = Path(sample_dir).expanduser().resolve()
    for audio_file in sorted(root.rglob("*")):
        if audio_file.suffix.lower() not in (".wav", ".aiff", ".flac"):
            continue
        lower = audio_file.name.lower()
        is_pitched_bass = any(k in lower for k in ("808", "sub", "bass", "reese"))
        pitch = detect_sample_pitch(audio_file) if is_pitched_bass else None
        asset_id = _unique_id(assets, "sample", audio_file.name)
        assets[asset_id] = AssetEntry(
            id=asset_id,
            name=audio_file.name,
            category="sample",
            uri=audio_file.as_uri(),
            source="local_sample",
            tags=infer_tags(audio_file.name, "sample"),
            path=str(audio_file),
            pitch=pitch,
        )


def scan_live_catalog(
    daw: DawBackend,
    *,
    sample_dirs: Sequence[str | Path] = (),
    probe_user_macros: bool = False,
) -> SoundCatalog:
    """扫描本机 Live 11 工厂库、VST3 插件、User Library 预设及可选本地采样目录。"""
    assets: dict[str, AssetEntry] = {}

    # 1. 扫描 Live 11 工厂音源与原生效果器
    for browser_path, category, source in LIVE_FACTORY_PATHS:
        for item in daw.list_browser_items(browser_path):
            if not item.is_loadable:
                continue
            asset_id = _unique_id(assets, category, item.name)
            assets[asset_id] = AssetEntry(
                id=asset_id,
                name=item.name,
                category=category,
                uri=item.uri,
                source=source,
                tags=infer_tags(item.name, category),
                path=f"{browser_path}/{item.name}",
            )

    # 2. 扫描本机已安装的 VST3 第三方插件（按厂牌目录展开）
    for vendor in daw.list_browser_items("plugins/VST3"):
        if not vendor.is_folder:
            continue
        vendor_path = f"plugins/VST3/{vendor.name}"
        for plug in daw.list_browser_items(vendor_path):
            if not plug.is_loadable:
                continue
            category = "synth" if plug.name.lower() in KNOWN_SYNTH_PLUGINS else "fx"
            asset_id = _unique_id(assets, category, plug.name)
            assets[asset_id] = AssetEntry(
                id=asset_id,
                name=plug.name,
                category=category,
                uri=plug.uri,
                source="vst3",
                tags=infer_tags(plug.name, category, ("vst3", slugify_name(vendor.name))),
                path=f"{vendor_path}/{plug.name}",
            )

    # 3. 递归扫描 User Library/Presets 下的用户自定义 .adg / .adv
    _scan_user_library_recursive(daw, "user_library/Presets", assets, probe_macros=probe_user_macros)

    # 4. 扫描外部本地采样目录并自动标定 808 基频
    for sample_dir in sample_dirs:
        scan_sample_directory(sample_dir, assets)

    return SoundCatalog(
        schema_version="1.0",
        daw="Ableton Live 11 Suite",
        assets=assets,
    )


def build_curated_catalog(full: SoundCatalog) -> SoundCatalog:
    """从全量索引提炼面向 Agent 的轻量精选子集（保留全部用户自定义资产与高频曲风音色）。"""
    curated = {
        asset_id: entry
        for asset_id, entry in full.assets.items()
        if entry.source in ("user_library", "local_sample") or asset_id in CURATED_ASSET_IDS
    }
    return SoundCatalog(
        schema_version=full.schema_version,
        daw=full.daw,
        assets=curated,
    )
