"""人机交互逐层选样共创引擎（Co-Create）：Scene 对齐试听（audition）、锁定（lock）与一键工业整曲展开（expand）。"""

from sonaloom.cocreate.session import (
    DEFAULT_SESSION_PATH,
    AuditionRound,
    CoCreateSession,
    load_session,
    save_session,
)
from sonaloom.cocreate.workflow import (
    audition_round_in_daw,
    expand_session_to_beat_spec,
    lock_audition_choice,
)

__all__ = [
    "AuditionRound",
    "CoCreateSession",
    "DEFAULT_SESSION_PATH",
    "audition_round_in_daw",
    "expand_session_to_beat_spec",
    "load_session",
    "lock_audition_choice",
    "save_session",
]
