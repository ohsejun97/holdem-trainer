"""규칙과 몬테카를로로 치는 봇.

상황 파악 → 상대 범위 추정 → 승률 계산 → 실수 반영 → 성향별 확률 → 추첨 → 사이즈 → 규칙 보정
"""

from collections.abc import Mapping
from dataclasses import asdict
from math import exp
from typing import Final

import numpy as np

from holdem.analysis.board_texture import board_wetness
from holdem.analysis.combos import COMBO_INDEX
from holdem.analysis.equity import equity
from holdem.analysis.ranges import estimate_ranges
from holdem.analysis.strength import PREFLOP_TOP, board_strength
from holdem.bots.base import Bot
from holdem.bots.params import BotParams
from holdem.bots.sizing import postflop_target, preflop_target
from holdem.bots.tilt import TiltMeter, tilted
from holdem.core.actions import Action, ActionType, Street
from holdem.core.positions import Position
from holdem.view.hand_outcome import HandOutcome
from holdem.view.player_view import PlayerView

BOT_VERSION: Final = "rule-1"
BOT_ITERATIONS: Final = 400

POSITION_FACTOR: Final[Mapping[Position, float]] = {
    Position.UTG: 0.5,
    Position.HJ: 0.75,
    Position.CO: 1.0,
    Position.BTN: 1.6,
    Position.SB: 1.0,
    Position.BB: 1.0,
}
BIG_CALL_BB: Final = 12
"""프리플랍에서 이보다 큰 콜은 순위표 대신 승률을 계산해서 정한다."""
ALL_IN_SHARE: Final = 0.7
"""스택의 이 비율 이상을 걸게 되면 어중간하게 남기지 않고 올인한다."""


class RuleBot(Bot):
    def __init__(self, name: str, params: BotParams) -> None:
        self.name = name
        self.version = BOT_VERSION
        self.base_params = params
        self._tilt = TiltMeter(params)

    @property
    def is_tilted(self) -> bool:
        return self._tilt.is_tilted

    @property
    def parameters(self) -> Mapping[str, float]:
        return asdict(self.base_params)

    def on_hand_end(self, outcome: HandOutcome) -> None:
        self._tilt.record(outcome)

    def decide(self, view: PlayerView, rng: np.random.Generator) -> Action:
        params = tilted(self.base_params) if self.is_tilted else self.base_params
        if view.street == Street.PREFLOP:
            return _decide_preflop(view, params, rng)
        return _decide_postflop(view, params, rng)


# --- 프리플랍 ---


def _decide_preflop(view: PlayerView, params: BotParams, rng: np.random.Generator) -> Action:
    if view.to_call > BIG_CALL_BB * view.big_blind:
        return _decide_big_preflop_call(view, params, rng)

    past = [a for a in view.actions if a.street == Street.PREFLOP]
    raises = sum(a.type == ActionType.RAISE for a in past)
    limpers = sum(a.type == ActionType.CALL for a in past) if raises == 0 else 0
    rank = _my_preflop_rank(view, params, rng)
    seat_factor = 1 + params.position_awareness * (POSITION_FACTOR[view.position] - 1)

    if raises == 0:
        raise_cut = params.raise_range * seat_factor
        stay_cut = max(params.enter_range * seat_factor, raise_cut)
    else:
        raise_cut = params.reraise_range / raises
        # 비쌀수록 좁게 콜한다. BB는 이미 낸 칩이 있어 더 넓게 지킨다
        price = min((3 * view.big_blind / view.current_bet) ** 0.5, 1.2)
        defend = 1.3 if view.position == Position.BB else 1.0
        stay_cut = max(params.call_raise_range * price * defend * seat_factor, raise_cut)

    if view.legal.can_raise and _chance(_inside(rank, raise_cut), rng):
        target = preflop_target(
            raises=raises,
            limpers=limpers,
            current_bet=view.current_bet,
            big_blind=view.big_blind,
            size_bias=params.size_bias,
            rng=rng,
        )
        return _raise_or_call(view, target)
    if view.legal.can_check:
        return Action.check()
    return Action.call() if _chance(_inside(rank, stay_cut), rng) else Action.fold()


def _my_preflop_rank(view: PlayerView, params: BotParams, rng: np.random.Generator) -> float:
    """내 패가 상위 몇 %인지. 실수율만큼 흔들린다."""
    first, second = view.hole_cards
    rank = float(PREFLOP_TOP[COMBO_INDEX[first, second]])
    return rank * float(np.exp(rng.normal(0, params.mistake)))


def _decide_big_preflop_call(
    view: PlayerView, params: BotParams, rng: np.random.Generator
) -> Action:
    share = _perceived_equity(view, params, rng)
    if view.legal.can_raise and share > 0.62 and _chance(params.aggression, rng):
        return view.legal.raise_action(view.legal.max_raise_to)
    return _call_or_fold(view, share, params, rng)


# --- 플랍 이후 ---


def _decide_postflop(view: PlayerView, params: BotParams, rng: np.random.Generator) -> Action:
    share = _perceived_equity(view, params, rng)
    rivals = len(view.opponents)
    fair = 1 / (rivals + 1)
    # 공평한 몫보다 얼마나 앞서는지. 0이면 평균, 1이면 무조건 이긴다
    lead = (share - fair) / (1 - fair)

    if view.legal.can_raise:
        if view.legal.can_check:
            value_line, bluff_scale = 0.35 - 0.25 * params.aggression, 1.0
        else:
            value_line, bluff_scale = 0.62 - 0.22 * params.aggression, 0.25
        value = (0.35 + 0.6 * params.aggression) * _above(lead, value_line, 0.06)
        bluff = bluff_scale * _bluff_chance(view, params, lead)
        if _chance(max(value, bluff), rng):
            target = postflop_target(
                pot=view.pot,
                call_amount=view.current_bet - view.me.street_bet,
                current_bet=view.current_bet,
                wetness=board_wetness(view.board),
                size_bias=params.size_bias,
                rng=rng,
            )
            return _raise_or_call(view, target)
    if view.legal.can_check:
        return Action.check()
    return _call_or_fold(view, share, params, rng)


def _bluff_chance(view: PlayerView, params: BotParams, lead: float) -> float:
    """상대가 적을수록, 드로우가 있을수록, 마지막에 액션할수록 자주 블러핑한다."""
    if lead > 0.2:
        return 0.0
    chance = params.bluff / len(view.opponents) ** 1.5
    first, second = view.hole_cards
    draw = float(board_strength(view.board).draw_equity[COMBO_INDEX[first, second]])
    chance *= 0.7 + 2.5 * draw
    if _acts_last(view):
        chance *= 1 + 0.5 * params.position_awareness
    return min(chance, 0.9)


def _acts_last(view: PlayerView) -> bool:
    count = len(view.seats)

    def order(seat: int) -> int:
        return (seat - view.button_seat - 1) % count

    return all(order(rival.seat) < order(view.my_seat) for rival in view.opponents)


# --- 공통 ---


def _perceived_equity(view: PlayerView, params: BotParams, rng: np.random.Generator) -> float:
    ranges = list(estimate_ranges(view).values())
    share = equity(view.hole_cards, view.board, ranges, BOT_ITERATIONS, rng)
    return float(np.clip(share + rng.normal(0, params.mistake), 0, 1))


def _call_or_fold(
    view: PlayerView, share: float, params: BotParams, rng: np.random.Generator
) -> Action:
    needed = (view.required_equity or 0.0) - params.stickiness
    return Action.call() if _chance(_above(share, needed, 0.025), rng) else Action.fold()


def _raise_or_call(view: PlayerView, target: int) -> Action:
    """원하는 금액을 규칙이 허용하는 범위로 맞춘다."""
    legal = view.legal
    amount = max(target, legal.min_raise_to)
    if amount >= ALL_IN_SHARE * legal.max_raise_to:
        amount = legal.max_raise_to
    return legal.raise_action(amount)


def _chance(probability: float, rng: np.random.Generator) -> bool:
    return rng.random() < probability


def _above(value: float, line: float, softness: float) -> float:
    """value가 line을 넘을수록 1에 가까워진다. 경계에서는 섞어 친다."""
    return 1 / (1 + exp(min(max((line - value) / softness, -50), 50)))


def _inside(rank: float, cut: float) -> float:
    return _above(-rank, -cut, 0.1 * cut + 0.003)
