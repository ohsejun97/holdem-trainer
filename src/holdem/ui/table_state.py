"""화면에 그릴 테이블 상태.

사람에게 보이는 이벤트만 차례로 받아 만든다. 엔진 상태를 직접 읽지 않으므로, 이벤트를
천천히 보여주는 동안 앞으로 일어날 일이나 남의 패가 화면에 새지 않는다.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field

from holdem.core.actions import ActionTaken, ActionType, Street
from holdem.core.cards import Card
from holdem.core.hand_rank import CATEGORY_NAMES, category_of, evaluate
from holdem.core.positions import Position, position_of
from holdem.engine.events import (
    BlindPosted,
    BoardDealt,
    Event,
    HandEnded,
    HandsRevealed,
    HandStarted,
    HoleCardsDealt,
    PotAwarded,
    UncalledBetReturned,
)


@dataclass(slots=True)
class SeatState:
    name: str
    stack: int = 0
    street_bet: int = 0
    committed: int = 0
    position: Position | None = None
    folded: bool = False
    all_in: bool = False
    cards: tuple[Card, ...] = ()
    """화면에 앞면으로 보여줄 카드. 비어 있으면 뒷면이다."""
    last_action: str = ""
    hand_name: str = ""
    """쇼다운에서 완성된 족보."""
    won: int = 0


@dataclass(slots=True)
class TableState:
    names: Sequence[str]
    button: int = 0
    board: tuple[Card, ...] = ()
    street: Street = Street.PREFLOP
    seats: list[SeatState] = field(default_factory=list)
    actor: int | None = None
    in_hand: bool = False

    def __post_init__(self) -> None:
        self.seats = [SeatState(name) for name in self.names]

    @property
    def pot(self) -> int:
        return sum(seat.committed for seat in self.seats)

    def apply(self, event: Event) -> None:
        match event:
            case HandStarted():
                count = len(event.stacks)
                self.button, self.board, self.in_hand = event.button, (), True
                self.street = Street.PREFLOP
                self.seats = [
                    SeatState(name, stack, position=position_of(i, event.button, count))
                    for i, (name, stack) in enumerate(zip(self.names, event.stacks, strict=True))
                ]
            case BlindPosted():
                self._pay(event.seat, event.amount)
            case HoleCardsDealt():
                self.seats[event.seat].cards = event.cards
            case ActionTaken():
                seat = self.seats[event.seat]
                self._pay(event.seat, event.paid)
                seat.folded = event.type == ActionType.FOLD
                seat.last_action = _action_label(event)
            case BoardDealt():
                self.board += event.cards
                self.street = event.street
                for seat in self.seats:
                    seat.street_bet = 0
                    if not seat.folded and not seat.all_in:
                        seat.last_action = ""
            case UncalledBetReturned():
                self._pay(event.seat, -event.amount)
                self.seats[event.seat].all_in = False
            case HandsRevealed():
                for index, cards in event.hands:
                    self.seats[index].cards = cards
            case PotAwarded():
                self._award(event)
            case HandEnded():
                self.in_hand = False

    def _pay(self, index: int, chips: int) -> None:
        seat = self.seats[index]
        seat.stack -= chips
        seat.street_bet += chips
        seat.committed += chips
        seat.all_in = seat.stack == 0

    def _award(self, event: PotAwarded) -> None:
        showdown = sum(not seat.folded for seat in self.seats) > 1
        for seat in self.seats:
            seat.street_bet = seat.committed = 0
            if showdown and not seat.folded and len(self.board) == 5:
                score = evaluate(seat.cards + self.board)
                seat.hand_name = CATEGORY_NAMES[category_of(score)]
        for index, chips in event.shares:
            self.seats[index].stack += chips
            self.seats[index].won += chips


def _action_label(event: ActionTaken) -> str:
    if event.is_all_in and event.paid:
        return f"올인 {event.street_bet:,}"
    return {
        ActionType.FOLD: "폴드",
        ActionType.CHECK: "체크",
        ActionType.CALL: f"콜 {event.paid:,}",
        ActionType.BET: f"벳 {event.street_bet:,}",
        ActionType.RAISE: f"레이즈 {event.street_bet:,}",
    }[event.type]
