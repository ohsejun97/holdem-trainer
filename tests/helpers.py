"""엔진 테스트용 도우미."""

from collections.abc import Mapping, Sequence

from holdem.core.actions import Action
from holdem.core.cards import ALL_CARDS, Card, parse_cards
from holdem.engine.deck import Deck
from holdem.engine.events import Event, PotAwarded
from holdem.engine.hand import HandState

# 버튼이 0번이면 좌석은 이렇게 된다
BTN, SB, BB, UTG, CO = range(5)

FOLD, CHECK, CALL = Action.fold(), Action.check(), Action.call()


def stacked_deck(
    players: int, button: int, hole: Mapping[int, str] | None = None, board: str = ""
) -> Deck:
    """원하는 패와 보드가 나오도록 순서를 맞춘 덱. 지정하지 않은 자리는 남은 카드로 채운다.

    채운 카드가 이길 수도 있으므로, 승자를 확인하는 테스트는 쇼다운까지 가는 패를 모두 지정한다.
    """
    slots: dict[int, Card] = {}
    for seat, text in (hole or {}).items():
        position = (seat - button - 1) % players
        slots[position], slots[position + players] = parse_cards(text)
    for i, card in enumerate(parse_cards(board)):
        slots[players * 2 + i] = card
    rest = iter([card for card in ALL_CARDS if card not in slots.values()])
    return Deck(slots[i] if i in slots else next(rest) for i in range(52))


def make_hand(
    stacks: Sequence[int] = (5000,) * 5,
    button: int = BTN,
    hole: Mapping[int, str] | None = None,
    board: str = "",
) -> HandState:
    return HandState(stacks, button, stacked_deck(len(stacks), button, hole, board))


def play(hand: HandState, *steps: tuple[int, Action]) -> list[Event]:
    """(좌석, 액션)을 차례로 적용한다. 차례가 예상과 다르면 실패한다."""
    events: list[Event] = []
    for seat, action in steps:
        assert hand.current_actor == seat, f"{seat}번 차례여야 하는데 {hand.current_actor}번 차례"
        events += hand.apply(action)
    return events


def events_of[T](events: Sequence[Event], kind: type[T]) -> list[T]:
    return [event for event in events if isinstance(event, kind)]


def pots_of(hand: HandState) -> list[tuple[int, dict[int, int]]]:
    return [(e.amount, dict(e.shares)) for e in events_of(hand.events, PotAwarded)]


def stacks_of(hand: HandState) -> list[int]:
    return [player.stack for player in hand.players]
