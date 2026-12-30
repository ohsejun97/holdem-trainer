"""봇, 승률, 힌트 함수가 볼 수 있는 정보의 전부.

여기에는 데이터 정의만 둔다. 전체 상태를 읽어 이 객체를 만드는 함수는 session에 있다.
시드와 핸드 번호는 일부러 넣지 않는다.
"""

from dataclasses import dataclass
from enum import Enum

from holdem.core.actions import ActionTaken, LegalActions, Street
from holdem.core.cards import Card
from holdem.core.positions import Position


class SeatStatus(Enum):
    ACTIVE = "active"
    ALL_IN = "all_in"
    FOLDED = "folded"


@dataclass(frozen=True, slots=True)
class SeatView:
    """모두에게 공개된 좌석 정보."""

    seat: int
    position: Position
    stack: int
    street_bet: int
    total_committed: int
    status: SeatStatus


@dataclass(frozen=True, slots=True)
class PlayerView:
    """결정할 차례인 플레이어가 보는 테이블."""

    my_seat: int
    hole_cards: tuple[Card, ...]
    street: Street
    board: tuple[Card, ...]
    button_seat: int
    small_blind: int
    big_blind: int
    seats: tuple[SeatView, ...]
    pot: int
    """이번 라운드에 나온 벳까지 포함한 전체 팟."""
    contestable_pot: int
    """콜했을 때 내가 딸 수 있는 팟(내 콜 금액은 빼고). 스택이 짧으면 전체 팟보다 작다."""
    current_bet: int
    legal: LegalActions
    actions: tuple[ActionTaken, ...]

    @property
    def me(self) -> SeatView:
        return self.seats[self.my_seat]

    @property
    def position(self) -> Position:
        return self.me.position

    @property
    def to_call(self) -> int:
        """실제로 낼 콜 금액. 내 스택을 넘지 않는다."""
        return self.legal.to_call

    @property
    def opponents(self) -> tuple[SeatView, ...]:
        """아직 폴드하지 않은 상대."""
        return tuple(
            s for s in self.seats if s.seat != self.my_seat and s.status != SeatStatus.FOLDED
        )

    @property
    def required_equity(self) -> float | None:
        """콜이 손해가 아니려면 필요한 최소 승률(팟 오즈). 콜할 금액이 없으면 None."""
        if self.to_call == 0:
            return None
        return self.to_call / (self.contestable_pot + self.to_call)
