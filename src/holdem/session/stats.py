"""핸드 기록에서 성향 지표를 센다."""

from collections.abc import Sequence
from dataclasses import dataclass, field, fields

from holdem.core.actions import ActionTaken, ActionType, Street
from holdem.engine.events import Event, HandsRevealed

RAISES = (ActionType.BET, ActionType.RAISE)


@dataclass(slots=True)
class PlayerStats:
    hands: int = 0
    entered: int = 0
    """프리플랍에 자발적으로 칩을 낸 핸드(블라인드와 BB 체크는 제외)."""
    raised: int = 0
    """프리플랍에 레이즈한 핸드."""
    postflop_raises: int = 0
    postflop_calls: int = 0
    faced_bets: int = 0
    folds_to_bets: int = 0
    showdowns: int = 0
    net: int = 0
    results: list[int] = field(default_factory=list)

    @property
    def vpip(self) -> float:
        return 100 * self.entered / max(self.hands, 1)

    @property
    def pfr(self) -> float:
        return 100 * self.raised / max(self.hands, 1)

    @property
    def aggression_factor(self) -> float:
        """플랍 이후 벳/레이즈 횟수 ÷ 콜 횟수."""
        return self.postflop_raises / max(self.postflop_calls, 1)

    @property
    def fold_to_bet(self) -> float:
        """플랍 이후 벳을 받았을 때 폴드한 비율(%)."""
        return 100 * self.folds_to_bets / max(self.faced_bets, 1)

    def add_hand(self, seat: int, events: Sequence[Event], net: int) -> None:
        mine = [e for e in events if isinstance(e, ActionTaken) and e.seat == seat]
        before = [a for a in mine if a.street == Street.PREFLOP]
        after = [a for a in mine if a.street != Street.PREFLOP]
        self.hands += 1
        self.entered += any(a.paid > 0 for a in before)
        self.raised += any(a.type in RAISES for a in before)
        self.postflop_raises += sum(a.type in RAISES for a in after)
        self.postflop_calls += sum(a.type == ActionType.CALL for a in after)
        self.faced_bets += sum(a.to_call_before > 0 for a in after)
        self.folds_to_bets += sum(a.type == ActionType.FOLD for a in after)
        self.showdowns += any(seat in dict(e.hands) for e in events if isinstance(e, HandsRevealed))
        self.net += net
        self.results.append(net)

    def merge(self, other: "PlayerStats") -> None:
        for item in fields(self):
            setattr(self, item.name, getattr(self, item.name) + getattr(other, item.name))
