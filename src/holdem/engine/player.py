"""핸드 하나가 진행되는 동안의 플레이어 상태."""

from dataclasses import dataclass

from holdem.core.cards import Card


@dataclass(slots=True)
class PlayerState:
    seat: int
    stack: int
    hole_cards: tuple[Card, ...] = ()
    street_bet: int = 0
    """이번 라운드에 낸 칩."""
    total_committed: int = 0
    """이번 핸드에 낸 칩."""
    folded: bool = False

    @property
    def can_act(self) -> bool:
        """폴드하지 않았고 걸 칩이 남아 있다."""
        return not self.folded and self.stack > 0

    @property
    def is_all_in(self) -> bool:
        return not self.folded and self.stack == 0

    def commit(self, amount: int) -> int:
        """칩을 낸다. 스택보다 많으면 있는 만큼만 내고, 실제로 낸 금액을 돌려준다."""
        paid = min(amount, self.stack)
        self.stack -= paid
        self.street_bet += paid
        self.total_committed += paid
        return paid

    def take_back(self, amount: int) -> None:
        """아무도 콜하지 않은 벳을 돌려받는다."""
        self.stack += amount
        self.street_bet -= amount
        self.total_committed -= amount
