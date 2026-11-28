from dataclasses import dataclass

TRANSITIONS: dict[str, frozenset[str]] = {
    "RECEIVED": frozenset({"EXTRACTED", "NEEDS_REVIEW"}),
    "EXTRACTED": frozenset({"MATCHED", "PENDING_STATEMENT", "NEEDS_REVIEW"}),
    "PENDING_STATEMENT": frozenset({"MATCHED", "NEEDS_REVIEW"}),
    "NEEDS_REVIEW": frozenset({"MATCHED", "REJECTED", "RECEIVED"}),
    "MATCHED": frozenset(),
    "REJECTED": frozenset(),
}


@dataclass(frozen=True)
class InvalidTransition(Exception):
    old: str
    new: str


def validate_transition(old: str, new: str) -> None:
    if new not in TRANSITIONS.get(old, frozenset()):
        raise InvalidTransition(old, new)
