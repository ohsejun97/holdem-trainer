"""공개된 액션으로 상대가 들고 있을 만한 패를 추정한다.

모든 패를 같은 무게로 두고 시작해, 상대가 액션할 때마다 "그 패였다면 이 액션을 했을 가능성"을
곱한다(베이즈 갱신). 가능성은 보통 사람의 플레이를 가정한 근사값이며, 실제 봇의 파라미터는
쓰지 않는다. 숫자는 정답이 아니라 추정치다.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Final

import numpy as np

from holdem.analysis.combos import FloatArray, available
from holdem.analysis.equity import OpponentRange
from holdem.analysis.strength import PREFLOP_TOP, BoardStrength, board_strength
from holdem.core.actions import ActionTaken, ActionType, Street
from holdem.core.cards import Card
from holdem.core.positions import Position
from holdem.view.player_view import PlayerView, SeatStatus, SeatView

BOARD_CARDS: Final = {Street.PREFLOP: 0, Street.FLOP: 3, Street.TURN: 4, Street.RIVER: 5}
RAISES: Final = (ActionType.BET, ActionType.RAISE)

# 아무도 레이즈하지 않았을 때 레이즈로 들어오는 범위(상위 비율)
OPEN_RANGE: Final[Mapping[Position, float]] = {
    Position.UTG: 0.20,
    Position.HJ: 0.23,
    Position.CO: 0.28,
    Position.BTN: 0.38,
    Position.SB: 0.32,
    Position.BB: 0.18,
}
LIMP_RANGE: Final = 0.55
ENTER_UNRAISED_RANGE: Final = 0.40  # 레이즈가 없을 때 뒷사람이 어떻게든 들어오는 범위
CALL_RAISE_RANGE: Final = 0.32
BB_CALL_RANGE: Final = 0.45
RERAISE_RANGES: Final = (0.09, 0.04, 0.025)  # 3벳, 4벳, 그 이상

MIN_LIKELIHOOD: Final = 0.03
"""아무리 어울리지 않는 패도 완전히 지우지 않는다. 상대가 이상하게 칠 수도 있다."""


@dataclass(slots=True)
class _Preflop:
    """지금까지 나온 프리플랍 레이즈."""

    raises: int = 0
    current_bet: int = 0


@dataclass(slots=True)
class RangeEstimator:
    """액션을 순서대로 받아 좌석별 가중치를 갱신한다."""

    view: PlayerView
    weights: dict[int, FloatArray] = field(default_factory=dict)
    _preflop: _Preflop = field(default_factory=_Preflop)

    def run(self) -> dict[int, OpponentRange]:
        view = self.view
        self._preflop.current_bet = view.big_blind
        self.weights = {s.seat: np.ones(len(PREFLOP_TOP)) for s in view.opponents}
        for action in view.actions:
            if action.street == Street.PREFLOP:
                likelihood = self._preflop_likelihood(action)
            else:
                likelihood = _postflop_likelihood(action, view.board[: BOARD_CARDS[action.street]])
            if action.seat in self.weights:
                self.weights[action.seat] *= np.maximum(likelihood, MIN_LIKELIHOOD)
        visible = available([*view.hole_cards, *view.board])
        return {
            s.seat: OpponentRange(_normalized(self.weights[s.seat] * visible), self._stay(s))
            for s in view.opponents
        }

    def _stay(self, opponent: SeatView) -> FloatArray | None:
        """아직 최고 벳을 맞추지 않은 상대가 패마다 팟에 남을 확률.

        뒤에 남은 사람이 모두 끝까지 간다고 보면 좋은 패의 승률도 지나치게 낮게 나온다.
        """
        view = self.view
        owed = min(view.current_bet - opponent.street_bet, opponent.stack)
        if owed <= 0 or opponent.status != SeatStatus.ACTIVE:
            return None
        if view.street == Street.PREFLOP:
            if self._preflop.raises == 0:
                return _top(ENTER_UNRAISED_RANGE)
            return _top(_call_range(opponent.position, self._preflop.raises))
        return _defends(board_strength(view.board), owed / max(view.pot - owed, 1))

    def _preflop_likelihood(self, action: ActionTaken) -> FloatArray:
        position = self.view.seats[action.seat].position
        state = self._preflop
        if action.type in RAISES:
            if state.raises == 0:
                cutoff = OPEN_RANGE[position]
                usual = 3 * self.view.big_blind
            else:
                cutoff = RERAISE_RANGES[min(state.raises, len(RERAISE_RANGES)) - 1]
                usual = 3 * state.current_bet
            # 보통보다 크게 올릴수록 더 좋은 패로 본다
            cutoff *= float(np.clip((usual / action.street_bet) ** 0.4, 0.4, 1.2))
            state.raises += 1
            state.current_bet = action.street_bet
            return _top(cutoff)
        if action.type == ActionType.CALL:
            if state.raises == 0:
                return _top(LIMP_RANGE) * (1 - 0.6 * _top(0.08))
            # 최상위 패는 콜 대신 다시 레이즈했을 가능성이 크다
            return _top(_call_range(position, state.raises)) * (1 - 0.5 * _top(0.03))
        if action.type == ActionType.CHECK:
            return 1 - 0.6 * _top(0.10)
        return np.ones(len(PREFLOP_TOP))


def estimate_ranges(view: PlayerView) -> dict[int, OpponentRange]:
    """남은 상대의 좌석 → 추정 범위(가중치의 합은 1)."""
    return RangeEstimator(view).run()


def _postflop_likelihood(action: ActionTaken, board: tuple[Card, ...]) -> FloatArray:
    strength = board_strength(board)
    if action.type in RAISES:
        size = _size_in_pots(action)
        threshold = 0.52 + 0.14 * min(size, 2.0)
        if action.type == ActionType.RAISE:
            threshold += 0.12
        value = _above(strength.made, min(threshold, 0.93), 0.05)
        semi_bluff = 1.2 * strength.draw_equity
        bluff = 0.12 / (1 + size)
        return np.maximum(np.maximum(value, semi_bluff), bluff)
    if action.type == ActionType.CALL:
        size = action.paid / max(action.pot_before - action.paid, 1)
        would_raise = 0.4 * _above(strength.made, 0.95, 0.02)
        return _defends(strength, size) * (1 - would_raise)
    if action.type == ActionType.CHECK:
        return 1 - 0.55 * _above(strength.made, 0.78, 0.05)
    return np.ones(len(PREFLOP_TOP))


def _defends(strength: BoardStrength, size: float) -> FloatArray:
    """팟의 size배 벳을 받고 폴드하지 않을 확률. 벳이 클수록 더 좋은 패가 필요하다."""
    capped = min(size, 1.5)
    threshold = 0.38 + 0.30 * capped / (0.5 + capped)
    draw = np.where(strength.draw_equity > 0, 0.4 + strength.draw_equity, 0)
    return _above(np.maximum(strength.made, draw), threshold, 0.06)


def _call_range(position: Position, raises: int) -> float:
    """레이즈가 거듭될수록 좁아진다. BB는 이미 낸 칩이 있어 더 넓게 콜한다."""
    return (BB_CALL_RANGE if position == Position.BB else CALL_RAISE_RANGE) / raises


def _size_in_pots(action: ActionTaken) -> float:
    """벳/레이즈가 '콜한 뒤의 팟'의 몇 배인지."""
    raised_by = action.paid - action.to_call_before
    return raised_by / max(action.pot_before + action.to_call_before, 1)


def _top(cutoff: float) -> FloatArray:
    """상위 cutoff 안이면 1, 밖이면 0. 경계는 부드럽게 바꾼다."""
    return _above(-PREFLOP_TOP, -cutoff, 0.15 * cutoff)


def _above(values: FloatArray, threshold: float, softness: float) -> FloatArray:
    exponent = np.clip((threshold - values) / softness, -50, 50)
    result: FloatArray = 1 / (1 + np.exp(exponent))
    return result


def _normalized(weights: FloatArray) -> FloatArray:
    result: FloatArray = weights / weights.sum()
    return result
