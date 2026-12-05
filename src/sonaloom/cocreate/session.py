"""共创会话（CoCreateSession）数据结构与磁盘持久化。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
from typing import Any

DEFAULT_SESSION_PATH = Path("work/cocreate_session.json")


@dataclass
class AuditionRound:
    """当前正在 Live 11 Session View 中对比试听的一轮多备选记录。"""

    stage: str
    mode: str  # "tracks"（多音色对比轨，每轨占 1 行 Scene）或 "slots"（同音色纵列 3 槽位）
    options: dict[str, dict[str, Any]]  # key: "A" / "B" / "C" -> {label, tracks, patterns}
    rendered_track_names: list[str] = field(default_factory=list)


@dataclass
class CoCreateSession:
    """跨轮次保存用户已锁定的核心 Loop 轨道与乐段状态，供下一轮叠加试听与最终整曲展开。"""

    title: str
    genre: str
    bpm: float
    key_root: str
    scale: str
    swing: float = 0.03
    loop_bars: int = 4
    mode: str = "vocal_ready_beat"
    locked_roles: dict[str, dict[str, Any]] = field(default_factory=dict)
    active_audition: AuditionRound | None = None


def save_session(session: CoCreateSession, path: str | Path = DEFAULT_SESSION_PATH) -> Path:
    """将共创会话写入 JSON 文件。"""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(asdict(session), ensure_ascii=False, indent=2), encoding="utf-8")
    return target


def load_session(path: str | Path = DEFAULT_SESSION_PATH) -> CoCreateSession:
    """从磁盘加载共创会话。"""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    aud_raw = raw.get("active_audition")
    aud = AuditionRound(**aud_raw) if aud_raw else None
    return CoCreateSession(
        title=raw["title"],
        genre=raw["genre"],
        bpm=float(raw["bpm"]),
        key_root=raw["key_root"],
        scale=raw["scale"],
        swing=float(raw.get("swing", 0.03)),
        loop_bars=int(raw.get("loop_bars", 4)),
        mode=raw.get("mode", "vocal_ready_beat"),
        locked_roles=dict(raw.get("locked_roles", {})),
        active_audition=aud,
    )
