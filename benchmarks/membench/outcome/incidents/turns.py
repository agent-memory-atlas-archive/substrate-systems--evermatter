"""The user turns of an incident case, shared by both actors and by the judge.

A case gives ``prompt`` (one user turn) or ``turns`` (several, played in order in one session). An optional
``follow_up`` is played after the main session ends, on the same vault: one turn in one NEW session, or a list
with one entry per NEW session, in order, each entry one turn or a list of turns that the session plays in order.
"""

from __future__ import annotations


def user_turns(case: dict) -> list[str]:
    """The turns of the case's main session: its ``turns``, or its one ``prompt``."""
    return list(case["turns"]) if "turns" in case else [case["prompt"]]


def later_sessions(case: dict) -> list[list[str]]:
    """The turns of each session after the main one, in play order; none when the case has no ``follow_up``."""
    follow_up = case.get("follow_up")
    if follow_up is None:
        return []
    if isinstance(follow_up, str):
        return [[follow_up]]
    return [[entry] if isinstance(entry, str) else list(entry) for entry in follow_up]


def later_label(number: int, count: int) -> str:
    """The ``turn`` that a call of the ``number``-th later session (1-based) carries: ``follow_up`` when the case
    has one later session, as a string ``follow_up`` always had, else ``follow_up <number>``."""
    return "follow_up" if count == 1 else f"follow_up {number}"


def transcript(turns: list[str], answers: list[str]) -> tuple[str, str]:
    """The user turns and the answers as the judge reads them: ``(turn text, answer text)``.

    One turn reads as it always has. Several read numbered, so that a claim made in any turn is judged
    against the turn it answers.
    """
    if len(turns) == 1:
        return turns[0], answers[0]
    return (
        "\n\n".join(f"[turn {n}] {turn}" for n, turn in enumerate(turns, 1)),
        "\n\n".join(f"[answer {n}]\n{answer}" for n, answer in enumerate(answers, 1)),
    )
