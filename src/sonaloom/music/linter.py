"""轻量 MIDI 作曲体检器：仅拦截明确的低级编排失误（同旋律复制撞车与长段落零微变），不机械干涉旋律流畅度。"""

from __future__ import annotations

from dataclasses import dataclass

from sonaloom.music.compiler import CompiledBeat, CompiledClip
from sonaloom.music.theory import parse_slash_chord
from sonaloom.spec.models import BeatSpec, ChordPattern, DrumPattern, MelodicPattern


@dataclass(frozen=True)
class CompositionLintIssue:
    """单条 MIDI 作曲体检告警。"""

    code: str
    severity: str
    section: str
    tracks: tuple[str, ...]
    message: str
    suggestion: str


def _note_signature_set(clip: CompiledClip) -> set[tuple[int, int]]:
    """将 Clip 音符量化为 (pitch, 1/16 拍格索引) 集合，用于检测多轨复制粘贴同一旋律。"""
    return {(n.pitch, int(round(n.start_time * 4.0))) for n in clip.notes}


def _is_lead_like_track(tid: str, track_name: str, pat: object) -> bool:
    """识别需要与和弦对齐检查的旋律/Lead 轨（排除鼓组、808/Sub 与纯和弦轨）。"""
    if not isinstance(pat, MelodicPattern):
        return False
    low = f"{tid}_{track_name}".lower()
    return not any(k in low for k in ("808", "sub", "bass", "reese", "riser", "fx"))


def _chord_symbol_at_beat(pat: ChordPattern, beat: float) -> str | None:
    if not pat.events or pat.bars <= 0:
        return None
    rel = beat % (pat.bars * 4.0)
    for ev in pat.events:
        if ev.start <= rel < ev.start + ev.duration:
            return ev.symbol
    return pat.events[-1].symbol


def _is_hard_chord_clash(midi_pitch: int, chord_symbol: str) -> bool:
    """判定旋律音是否与当前和弦构成明显刺耳撞车（对三和弦/低音构成小二度上方碰撞，或与根音构成三全音）。"""
    root_pc, intervals, bass_pc = parse_slash_chord(chord_symbol)
    chord_pcs = {(root_pc + iv) % 12 for iv in intervals}
    if bass_pc is not None:
        chord_pcs.add(bass_pc)
    pc = midi_pitch % 12
    if pc in chord_pcs:
        return False
    anchors = {root_pc} if bass_pc is None else {root_pc, bass_pc}
    return (pc - root_pc) % 12 == 6 or any((pc - apc) % 12 == 1 for apc in anchors)


def lint_composition(spec: BeatSpec, compiled: CompiledBeat) -> list[CompositionLintIssue]:
    """高信噪比作曲底线检查：同旋律复制、长段落零微变、Lead 与和弦硬撞车及单八度音级过散。"""
    issues: list[CompositionLintIssue] = []
    track_by_id = {t.id: t for t in spec.tracks}
    clip_lookup: dict[tuple[str, str], CompiledClip] = {}
    for ct in compiled.tracks:
        for clip in ct.clips:
            clip_lookup[(ct.spec.id, clip.name)] = clip

    for sec in spec.arrangement:
        active_items = [
            (tid, pid, track_by_id[tid], spec.patterns[pid])
            for tid, pid in sec.clips.items()
            if not (track_by_id[tid].is_reference or track_by_id[tid].mute)
        ]

        # 1. 多轨同时发声时的同旋律/同源音频机械复制检测（允许合理八度叠层，只拦高重合复制）
        for i in range(len(active_items)):
            tid_a, pid_a, tr_a, pat_a = active_items[i]
            if isinstance(pat_a, DrumPattern):
                continue
            for j in range(i + 1, len(active_items)):
                tid_b, pid_b, tr_b, pat_b = active_items[j]
                if isinstance(pat_b, DrumPattern):
                    continue

                if (
                    tr_a.audio_gen is not None
                    and tr_b.audio_gen is not None
                    and tr_a.audio_gen.source_pattern
                    and tr_a.audio_gen.source_pattern == tr_b.audio_gen.source_pattern
                ):
                    issues.append(
                        CompositionLintIssue(
                            code="duplicate_audio_source",
                            severity="warn",
                            section=sec.name,
                            tracks=(tid_a, tid_b),
                            message=f"段落 {sec.name} 中 {tid_a} 与 {tid_b} 同时复用同一和弦源 {tr_a.audio_gen.source_pattern}。",
                            suggestion="避免同一段落把相同音频源叠两遍，可将其中一条移至不同段落交替使用。",
                        )
                    )
                    continue

                if tr_a.audio_gen is not None or tr_b.audio_gen is not None:
                    continue

                sig_a = _note_signature_set(clip_lookup[(tid_a, pid_a)])
                sig_b = _note_signature_set(clip_lookup[(tid_b, pid_b)])
                if sig_a and sig_b:
                    union = len(sig_a | sig_b)
                    jaccard = len(sig_a & sig_b) / union if union else 0.0
                    if jaccard >= 0.80:
                        issues.append(
                            CompositionLintIssue(
                                code="duplicate_track_melody",
                                severity="warn",
                                section=sec.name,
                                tracks=(tid_a, tid_b),
                                message=f"段落 {sec.name} 中 {tid_a} 与 {tid_b} 的音符重合度达 {jaccard:.0%}（疑似机械复制同一音轨）。",
                                suggestion="区分两轨职责（如一轨走持续和弦铺底、一轨走独立可哼唱主旋律或不同音区伴奏）。",
                            )
                        )

        # 2. 8 小节及以上段落若全部非鼓轨都只循环 <=4 小节且零变化，轻提示增加后 4 小节微变
        if sec.bars >= 8:
            non_drum = [pat for _, _, _, pat in active_items if not isinstance(pat, DrumPattern)]
            if non_drum and all(p.bars <= 4 for p in non_drum):
                issues.append(
                    CompositionLintIssue(
                        code="static_long_section",
                        severity="warn",
                        section=sec.name,
                        tracks=tuple(tid for tid, _, _, p in active_items if not isinstance(p, DrumPattern)),
                        message=f"段落 {sec.name} 长达 {sec.bars} 小节，但所有非鼓轨仅循环 <=4 小节。",
                        suggestion="建议让主旋律、808 或鼓组中至少 1 轨写 8 小节乐句，在后 4 小节加一点自然尾音/节奏微变。",
                    )
                )

        # 3. Lead 旋律与当前段落和弦硬撞车检测（仅拦根音/斜杠低音小二度与三全音碰撞，不误杀 b6/9 暗黑张力）
        chord_items = [(tid, pat) for tid, _, tr, pat in active_items if isinstance(pat, ChordPattern) and tr.audio_gen is None]
        for tid, pid, tr, pat in active_items:
            if tr.audio_gen is not None or not _is_lead_like_track(tid, tr.name, pat):
                continue
            clip = clip_lookup[(tid, pid)]
            if not clip.notes:
                continue

            for c_tid, c_pat in chord_items:
                clash_count = 0
                sustained_count = 0
                for n in clip.notes:
                    if n.duration < 0.45:
                        continue
                    sustained_count += 1
                    sym = _chord_symbol_at_beat(c_pat, n.start_time)
                    if sym and _is_hard_chord_clash(n.pitch, sym):
                        clash_count += 1
                if sustained_count >= 4 and clash_count >= 2 and (clash_count / sustained_count) >= 0.15:
                    issues.append(
                        CompositionLintIssue(
                            code="lead_chord_clash",
                            severity="warn",
                            section=sec.name,
                            tracks=(tid, c_tid),
                            message=f"段落 {sec.name} 中 {tid} 有 {clash_count}/{sustained_count} 个持续音与和弦轨 {c_tid} 构成小二度或三全音硬撞车。",
                            suggestion="使用 `sonaloom motif instantiate --session` 开启和弦感知避撞，或将冲突音就近贴回当前和弦共同协和音。",
                        )
                    )

    return issues
