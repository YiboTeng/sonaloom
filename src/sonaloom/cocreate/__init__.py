"""人机交互逐层选样共创引擎（Co-Create）：Scene 对齐试听（audition）、锁定（lock）与一键工业整曲展开（expand）。"""

from sonaloom.cocreate.session import (
    DEFAULT_SESSION_PATH,
    AuditionRound,
    CoCreateSession,
    load_session,
    save_session,
)
from sonaloom.cocreate.leveler import (
    AUDITION_HERO_TARGET_METER,
    ROLE_TARGET_METER_NORMAL,
    ROLE_TARGET_METER_SPOTLIGHT,
    auto_level_cocreate_session,
)
from sonaloom.cocreate.workflow import (
    AUDITION_PREFIX,
    BACKING_SPOTLIGHT_DIM_DB,
    ROLE_MIX_CEILING_DB,
    apply_locked_backing_mix,
    audition_round_in_daw,
    expand_session_to_beat_spec,
    lock_audition_choice,
)

__all__ = [
    "AUDITION_HERO_TARGET_METER",
    "AUDITION_PREFIX",
    "BACKING_SPOTLIGHT_DIM_DB",
    "ROLE_MIX_CEILING_DB",
    "ROLE_TARGET_METER_NORMAL",
    "ROLE_TARGET_METER_SPOTLIGHT",
    "AuditionRound",
    "CoCreateSession",
    "DEFAULT_SESSION_PATH",
    "apply_locked_backing_mix",
    "audition_round_in_daw",
    "auto_level_cocreate_session",
    "expand_session_to_beat_spec",
    "load_session",
    "lock_audition_choice",
    "save_session",
]
