"""轻量 MIDI 作曲体检器：仅拦截明确的低级编排失误（同旋律复制撞车与长段落零微变），不机械干涉旋律流畅度。"""

from __future__ import annotations

from dataclasses import dataclass

from sonaloom.music.compiler import CompiledBeat, CompiledClip
from sonaloom.spec.models import BeatSpec, DrumPattern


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


def lint_composition(spec: BeatSpec, compiled: CompiledBeat) -> list[CompositionLintIssue]:
    """仅做高信噪比作曲底线检查：防多轨机械复制同旋律/同音频源、防 8 小节以上毫无微变。"""
    issues: list[CompositionLintIssue] = []
    track_by_id = {t.id: t for t in spec.tracks}
    clip_lookup: dict[tuple[str, str], CompiledClip] = {}
    for ct in compiled.tracks:
        for clip in ct.clips:
            clip_lookup[(ct.spec.id, clip.name)] = clip

    for sec in spec.arrangement:
        active_items = [(tid, pid, track_by_id[tid], spec.patterns[pid]) for tid, pid in sec.clips.items()]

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

    return issues
