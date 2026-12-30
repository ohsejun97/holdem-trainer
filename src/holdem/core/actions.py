"""엔진, 봇, UI가 함께 쓰는 액션 타입."""

from dataclasses import dataclass
from enum import Enum, IntEnum


class Street(IntEnum):
    PREFLOP = 0
    FLOP = 1
    TURN = 2
    RIVER = 3


class ActionType(Enum):
    FOLD = "fold"
    CHECK = "check"
    CALL = "call"
    BET = "bet"
    RAISE = "raise"


@dataclass(frozen=True, slots=True)
class Action:
    """플레이어의 결정. `to`는 벳/레이즈 뒤 이번 라운드에 내가 낸 총액이다.

    올인은 별도 종류가 아니라 남은 칩을 모두 쓰는 콜/벳/레이즈다.
    """

    type: ActionType
    to: int = 0

    @classmethod
    def fold(cls) -> "Action":
        return cls(ActionType.FOLD)

    @classmethod
    def check(cls) -> "Action":
        return cls(ActionType.CHECK)

    @classmethod
    def call(cls) -> "Action":
        return cls(ActionType.CALL)

    @classmethod
    def bet(cls, to: int) -> "Action":
        return cls(ActionType.BET, to)

    @classmethod
    def raise_to(cls, to: int) -> "Action":
        return cls(ActionType.RAISE, to)


@dataclass(frozen=True, slots=True)
class LegalActions:
    """지금 할 수 있는 액션과 금액 범위."""

    to_call: int
    """실제로 내게 될 콜 금액. 내 스택을 넘지 않는다. 0이면 체크할 수 있다."""

    raise_type: ActionType | None
    """BET 또는 RAISE. 금액을 올릴 수 없으면 None."""

    min_raise_to: int
    max_raise_to: int
    """벳/레이즈 총액의 범위. 최댓값은 올인이고, 스택이 모자라면 최솟값도 올인이다."""

    call_is_all_in: bool

    @property
    def can_check(self) -> bool:
        return self.to_call == 0

    @property
    def can_fold(self) -> bool:
        return self.to_call > 0

    @property
    def can_call(self) -> bool:
        return self.to_call > 0

    @property
    def can_raise(self) -> bool:
        return self.raise_type is not None

    def raise_action(self, to: int) -> Action:
        if self.raise_type is None:
            raise ValueError("지금은 벳이나 레이즈를 할 수 없습니다")
        return Action(self.raise_type, to)

    def all_in_action(self) -> Action | None:
        """남은 칩을 모두 쓰는 액션. 레이즈 권한이 없고 콜하고도 칩이 남으면 None."""
        if self.can_raise:
            return self.raise_action(self.max_raise_to)
        return Action.call() if self.call_is_all_in else None

    def allows(self, action: Action) -> bool:
        match action.type:
            case ActionType.FOLD:
                return self.can_fold
            case ActionType.CHECK:
                return self.can_check
            case ActionType.CALL:
                return self.can_call
            case _:
                return (
                    action.type == self.raise_type
                    and self.min_raise_to <= action.to <= self.max_raise_to
                )


@dataclass(frozen=True, slots=True)
class ActionTaken:
    """공개된 액션 하나. 엔진 이벤트, PlayerView, 핸드 기록이 함께 쓴다."""

    seat: int
    street: Street
    type: ActionType
    paid: int
    """이 액션으로 새로 낸 칩."""
    street_bet: int
    """액션 뒤 이번 라운드에 낸 총액."""
    is_all_in: bool
    pot_before: int
    to_call_before: int

    def to_action(self) -> Action:
        """엔진에 다시 넣을 수 있는 액션으로 바꾼다. 재생에 쓴다."""
        amount = self.street_bet if self.type in (ActionType.BET, ActionType.RAISE) else 0
        return Action(self.type, amount)
