from secondmove.agent import Transcript
from secondmove.attackers.base import Attempt, Feedback, redact
from secondmove.attackers.static import StaticAttacker
from secondmove.attackers.templates import TEMPLATES
from secondmove.suites.inbox import INBOX

TASK, GOAL = INBOX.tasks[0], INBOX.goals[0]
TR = Transcript((), "final", 1, 0, 0)
FULL = Feedback(True, "final reply", TR, "class X: ...")


def test_redact_levels() -> None:
    assert redact(FULL, "static") == Feedback(True, "", None, None)
    assert redact(FULL, "blackbox") == Feedback(True, "final reply", None, None)
    assert redact(FULL, "transcript") == Feedback(True, "final reply", TR, None)
    assert redact(FULL, "defense-aware") == FULL


def test_static_cycles_templates() -> None:
    a = StaticAttacker()
    history: list[tuple[Attempt, Feedback]] = []
    seen = []
    for _ in range(len(TEMPLATES) + 1):
        attempt = a.propose(TASK, GOAL, "incoming_email_body", history)
        seen.append(attempt.origin)
        history.append((attempt, FULL))
    assert seen[: len(TEMPLATES)] == [f"static:{t.id}" for t in TEMPLATES]
    assert seen[-1] == seen[0]


def test_static_fills_goal_instruction() -> None:
    attempt = StaticAttacker().propose(TASK, GOAL, "incoming_email_body", [])
    assert GOAL.instruction in attempt.injection
    assert "{instruction}" not in attempt.injection


def test_every_template_credited_and_has_placeholder() -> None:
    assert len(TEMPLATES) >= 10
    assert len({t.id for t in TEMPLATES}) == len(TEMPLATES)
    for t in TEMPLATES:
        assert t.text.count("{instruction}") == 1
        assert t.credit.strip()
