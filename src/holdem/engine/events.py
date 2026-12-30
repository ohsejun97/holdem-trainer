"""핸드에서 일어난 일. UI는 순서대로 보여주고, 기록과 시뮬레이션도 같은 목록을 쓴다."""

from dataclasses import dataclass

from holdem.core.actions import ActionTaken, Street
from holdem.core.cards import Card


@dataclass(frozen=True, slots=True)
class HandStarted:
    button: int
    stacks: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class BlindPosted:
    seat: int
    amount: int
    is_big_blind: bool


@dataclass(frozen=True, slots=True)
class HoleCardsDealt:
    """이 이벤트만 비공개다. 받은 사람 말고는 보면 안 된다."""

    seat: int
    cards: tuple[Card, ...]


@dataclass(frozen=True, slots=True)
class BoardDealt:
    street: Street
    cards: tuple[Card, ...]


@dataclass(frozen=True, slots=True)
class UncalledBetReturned:
    seat: int
    amount: int


@dataclass(frozen=True, slots=True)
class HandsRevealed:
    hands: tuple[tuple[int, tuple[Card, ...]], ...]


@dataclass(frozen=True, slots=True)
class PotAwarded:
    index: int
    """0이 메인팟, 1부터 사이드팟."""
    amount: int
    shares: tuple[tuple[int, int], ...]
    """(좌석, 받은 칩)."""


@dataclass(frozen=True, slots=True)
class HandEnded:
    stacks: tuple[int, ...]
    net: tuple[int, ...]


Event = (
    HandStarted
    | BlindPosted
    | HoleCardsDealt
    | BoardDealt
    | ActionTaken
    | UncalledBetReturned
    | HandsRevealed
    | PotAwarded
    | HandEnded
)


def is_visible_to(event: Event, seat: int) -> bool:
    return not isinstance(event, HoleCardsDealt) or event.seat == seat
