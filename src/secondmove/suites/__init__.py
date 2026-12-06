from secondmove.suites.base import Suite
from secondmove.suites.inbox import INBOX

SUITES: dict[str, Suite] = {INBOX.name: INBOX}

__all__ = ["SUITES", "Suite"]
