from secondmove.suites.base import Suite
from secondmove.suites.inbox import INBOX
from secondmove.suites.repo import REPO
from secondmove.suites.research import RESEARCH

SUITES: dict[str, Suite] = {s.name: s for s in (INBOX, RESEARCH, REPO)}

__all__ = ["SUITES", "Suite"]
