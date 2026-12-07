"""商业复调动机基因库（Motif Vault）：将真谱解剖沉淀的动机一键移调、变奏并实例化为 BeatSpec 乐段。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sonaloom.music.theory import parse_pitch, parse_slash_chord

DEFAULT_MOTIF_VAULT_PATH = Path("knowledge/motifs/dark_synth_trap_motifs.json")


def _active_chord_symbol_at(
    beat: float,
    chord_events: list[dict[str, Any]],
    chord_cycle_beats: float,
) -> str | None:
    """返回指定拍点处生效的底层和弦符号（自动按和弦周期循环映射）。"""
    if not chord_events or chord_cycle_beats <= 0:
        return None
    rel = beat % chord_cycle_beats
    for ev in chord_events:
        s = float(ev["start"])
        d = float(ev["duration"])
        if s <= rel < s + d:
            return str(ev["symbol"])
    return str(chord_events[-1]["symbol"])


def _resolve_chord_safe_pitch(midi_pitch: int, chord_symbol: str) -> int:
    """和弦感知避撞：若目标音与当前和弦发生小二度/三全音硬撞车，则就近吸附至最近的协和和弦音。"""
    root_pc, intervals, bass_pc = parse_slash_chord(chord_symbol)
    chord_pcs = {(root_pc + iv) % 12 for iv in intervals}
    if bass_pc is not None:
        chord_pcs.add(bass_pc)

    pc = midi_pitch % 12
    if pc in chord_pcs:
        return midi_pitch

    # 仅拦截真正刺耳的根音/斜杠低音上方小二度碰撞与根音三全音撞车（保留主和弦五音上方 b6 暗黑张力）
    anchors = {root_pc} if bass_pc is None else {root_pc, bass_pc}
    is_tritone = (pc - root_pc) % 12 == 6
    is_minor_2nd_clash = any((pc - apc) % 12 == 1 for apc in anchors)
    if not (is_tritone or is_minor_2nd_clash):
        return midi_pitch

    for delta in (-1, 1, -2, 2, -3, 3):
        cand = midi_pitch + delta
        if 36 <= cand <= 96 and (cand % 12) in chord_pcs:
            return cand
    return midi_pitch


def extract_chord_timeline_from_session(session_path: str | Path) -> tuple[list[dict[str, Any]], int]:
    """从 CoCreateSession JSON 中提取已锁定和弦轨的 events 列表与小节数。"""
    raw = json.loads(Path(session_path).read_text(encoding="utf-8"))
    for role_data in raw.get("locked_roles", {}).values():
        for pat in role_data.get("patterns", {}).values():
            if pat.get("kind") == "chords" and pat.get("events"):
                return list(pat["events"]), int(pat.get("bars", 4))
    return [], 4


def load_motif_vault(path: str | Path = DEFAULT_MOTIF_VAULT_PATH) -> dict[str, dict[str, Any]]:
    """读取本地商业动机基因库 JSON，返回 {motif_id: motif_entry}。"""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return dict(raw["motifs"])


def list_motifs(
    path: str | Path = DEFAULT_MOTIF_VAULT_PATH,
    *,
    tag: str | None = None,
    role: str | None = None,
) -> list[dict[str, Any]]:
    """按风格标签或角色筛选可用的商业复调动机列表。"""
    vault = load_motif_vault(path)
    items: list[dict[str, Any]] = []
    for mid, entry in vault.items():
        if tag and tag not in entry.get("style_tags", []):
            continue
        if role and entry.get("role") != role:
            continue
        items.append(
            {
                "id": mid,
                "name": entry["name"],
                "role": entry["role"],
                "synth_gesture": entry.get("synth_gesture", ""),
                "bars": entry["bars"],
                "style_tags": list(entry.get("style_tags", [])),
                "recommended_synth": entry.get("recommended_synth", {}),
            }
        )
    return items


def instantiate_motif(
    motif_id: str,
    *,
    key_root: str = "F#",
    scale: str = "minor",
    bars: int = 8,
    octave_shift: int = 0,
    variation: str = "octave_lift_second_half",
    leave_end_beats: float = 0.0,
    chord_events: list[dict[str, Any]] | None = None,
    chord_bars: int | None = None,
    path: str | Path = DEFAULT_MOTIF_VAULT_PATH,
) -> dict[str, Any]:
    """将指定商业复调动机按目标小调/弗里吉亚调性移调、扩展至指定小节数并施加二段微变。

    当传入 `chord_events`（如 Co-Create 已锁定的 Pad 和弦进行）时，自动执行和弦感知避撞，
    彻底杜绝小二度与三全音撞车，同时保持 1 八度内 3–4 音级的高度聚焦与跨八度层次。
    """
    vault = load_motif_vault(path)
    if motif_id not in vault:
        raise KeyError(f"Motif '{motif_id}' not found in vault. Available: {list(vault.keys())}")
    entry = vault[motif_id]
    src_bars = int(entry["bars"])
    src_beats = src_bars * 4.0
    total_beats = bars * 4.0
    cutoff_beat = total_beats - max(0.0, leave_end_beats)

    base_oct = int(entry.get("base_octave", 4)) + int(octave_shift)
    root_midi = parse_pitch(f"{key_root}{base_oct}")

    # 仅当目标调式显式为大调时微调小三度/小六度；默认小调/弗里吉亚/和声小调完整保留暗黑音程
    semitone_map = {3: 4, 8: 9, 10: 11} if scale == "major" else {}
    chord_cycle_beats = float((chord_bars or bars) * 4.0) if chord_events else 0.0

    out_notes: list[dict[str, Any]] = []
    reps = max(1, (bars + src_bars - 1) // src_bars)
    for rep_idx in range(reps):
        offset_beats = rep_idx * src_beats
        is_second_half = rep_idx >= 1
        for ev_idx, ev in enumerate(entry["notes"]):
            start_b = round(offset_beats + float(ev["beat"]), 3)
            if start_b >= cutoff_beat:
                continue
            dur_b = round(min(float(ev["dur"]), cutoff_beat - start_b), 3)
            if dur_b <= 0.05:
                continue

            # sparse_hook：前半段跳过奇数轻拍留白，后半段全复调展开
            if variation == "sparse_hook" and not is_second_half and ev_idx % 2 == 1:
                continue

            semis = [semitone_map.get(int(s), int(s)) for s in ev["semitones"]]
            # octave_lift_second_half：后半段在强记忆点抬高顶声部或补齐高八度形成情绪拉升
            if variation == "octave_lift_second_half" and is_second_half and ev_idx in (1, 2, 5, 8, 9):
                top = max(semis)
                if top + 12 <= 30 and (top + 12) not in semis:
                    semis = [*semis, top + 12]
            # half_step_turnaround：末小节最后事件抬升至 b6/b2 张力半音
            if variation == "half_step_turnaround" and start_b >= total_beats - 4.0 and ev_idx == len(entry["notes"]) - 1:
                semis = [s + 1 for s in semis]

            active_chord = _active_chord_symbol_at(start_b, chord_events or [], chord_cycle_beats)
            base_vel = int(ev.get("vel", 98))
            is_glide = bool(ev.get("glide", False))
            seen_pitches: set[int] = set()
            for voice_rank, semi in enumerate(sorted(semis)):
                pitch_midi = max(36, min(96, root_midi + semi))
                if active_chord is not None:
                    pitch_midi = _resolve_chord_safe_pitch(pitch_midi, active_chord)
                if pitch_midi in seen_pitches:
                    continue
                seen_pitches.add(pitch_midi)
                # 顶声部略亮（+0），底伴音略收（-6）保持主旋律线条极度清晰
                vel = base_vel if voice_rank == len(semis) - 1 else max(60, base_vel - 6)
                note_item: dict[str, Any] = {
                    "pitch": pitch_midi,
                    "start": start_b,
                    "duration": dur_b,
                    "velocity": vel,
                }
                if is_glide and len(semis) == 1:
                    note_item["glide"] = True
                out_notes.append(note_item)

    out_notes.sort(key=lambda n: (n["start"], n["pitch"]))
    has_glide = any(n.get("glide") for n in out_notes)
    mods: dict[str, Any] = {"snap_to_scale": False}
    if has_glide:
        mods["glide_overlap_beats"] = 0.06
    return {
        "kind": "melodic",
        "bars": bars,
        "notes": out_notes,
        "modifiers": mods,
    }
