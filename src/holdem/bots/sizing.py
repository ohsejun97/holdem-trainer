"""벳 사이즈 선택.

내 패와 벳하는 이유(밸류/블러핑)를 일부러 입력받지 않는다. 그래서 사이즈만 보고는
패의 세기를 알 수 없다.
"""

from collections.abc import Sequence
from typing import Final

import numpy as np

from holdem.core.bet_sizing import pot_raise_to

POT_PERCENTS: Final = np.array([30, 45, 60, 75, 100, 130])
BASE_WEIGHTS: Final = np.array([1.0, 1.6, 1.8, 1.5, 0.8, 0.2])
OPEN_BB: Final = np.array([2.5, 3.0, 3.5, 4.0])
OPEN_WEIGHTS: Final = np.array([1.2, 1.6, 0.8, 0.4])
RERAISE_TIMES: Final = np.array([2.6, 3.0, 3.5])
CHIP_STEP: Final = 5


def postflop_target(
    *,
    pot: int,
    call_amount: int,
    current_bet: int,
    wetness: float,
    size_bias: float,
    rng: np.random.Generator,
) -> int:
    """벳/레이즈 총액. 젖은 보드일수록 드로우에 비싼 값을 매기려고 크게 친다."""
    percent = _pick(POT_PERCENTS, BASE_WEIGHTS, size_bias + 0.5 * (wetness - 0.5), rng)
    percent *= rng.uniform(0.9, 1.1)
    return _round(pot_raise_to(current_bet, pot, call_amount, round(percent)))


def preflop_target(
    *,
    raises: int,
    limpers: int,
    current_bet: int,
    big_blind: int,
    size_bias: float,
    rng: np.random.Generator,
) -> int:
    if raises == 0:
        size = _pick(OPEN_BB, OPEN_WEIGHTS, size_bias, rng) + limpers
        return _round(size * big_blind)
    return _round(_pick(RERAISE_TIMES, np.ones(3), size_bias, rng) * current_bet)


def _pick(
    options: np.ndarray[tuple[int], np.dtype[np.generic]],
    weights: Sequence[float] | np.ndarray[tuple[int], np.dtype[np.float64]],
    bias: float,
    rng: np.random.Generator,
) -> float:
    """bias가 크면 뒤쪽(큰 사이즈)의 무게를 늘려 하나 고른다."""
    tilt = np.exp(bias * np.linspace(-1.5, 1.5, len(options)))
    probabilities = np.asarray(weights) * tilt
    return float(rng.choice(options, p=probabilities / probabilities.sum()))


def _round(chips: float) -> int:
    return round(chips / CHIP_STEP) * CHIP_STEP
