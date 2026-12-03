"""伴奏体检报告统一数据契约（AuditReport），预留未来无缝接入重构版 Mix Analyzer。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class AuditIssue:
    """单条伴奏混音或工程健康告警，附带面向 Agent 的可执行修正建议。"""

    code: str
    severity: str  # info | warn | error
    message: str
    suggestion: str


@dataclass(frozen=True)
class AuditReport:
    """统一的伴奏体检输出结构（兼容 WAV 频谱体检与在线实时电平冒烟检查）。"""

    source: str  # wav_analysis | live_meters | mix_analyzer
    target: str
    passed: bool
    metrics: dict[str, Any] = field(default_factory=dict)
    issues: tuple[AuditIssue, ...] = ()
