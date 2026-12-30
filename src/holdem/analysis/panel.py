"""승률 패널에 보여줄 값."""

from dataclasses import dataclass
from typing import Final

import numpy as np

from holdem.analysis.equity import RANDOM_OPPONENT, equity
from holdem.analysis.hand_odds import category_probabilities
from holdem.analysis.ranges import estimate_ranges
from holdem.view.player_view import PlayerView

PANEL_ITERATIONS: Final = 20_000
"""반복 횟수로 정해 두면 컴퓨터 속도와 상관없이 같은 시드에서 같은 값이 나온다."""


@dataclass(frozen=True, slots=True)
class PanelValues:
    opponents: int
    random_equity: float
    """남은 상대가 모두 아무 패나 들고 끝까지 간다고 볼 때 내 팟 지분."""
    range_equity: float
    """상대 액션으로 추정한 범위를 상대할 때 내 팟 지분. 추정치다.

    아직 결정하지 않은 상대가 폴드할 가능성도 반영한다."""
    category_probabilities: tuple[float, ...]
    required_equity: float | None
    """콜이 손해가 아니려면 필요한 최소 승률. 콜할 금액이 없으면 None."""


def compute_panel(
    view: PlayerView, rng: np.random.Generator, iterations: int = PANEL_ITERATIONS
) -> PanelValues:
    ranges = estimate_ranges(view)
    everyone_random = [RANDOM_OPPONENT] * len(ranges)
    return PanelValues(
        opponents=len(ranges),
        random_equity=equity(view.hole_cards, view.board, everyone_random, iterations, rng),
        range_equity=equity(view.hole_cards, view.board, list(ranges.values()), iterations, rng),
        category_probabilities=category_probabilities(view.hole_cards, view.board, rng, iterations),
        required_equity=view.required_equity,
    )
