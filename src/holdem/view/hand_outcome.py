"""핸드가 끝난 뒤 플레이어에게 알려주는 결과."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class HandOutcome:
    net: int
    """이번 핸드에서 내가 얻거나 잃은 칩."""
    big_blind: int
