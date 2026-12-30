"""리버까지 갔을 때 내 패가 어떤 족보로 끝날 확률."""

from collections.abc import Sequence
from itertools import combinations
from typing import Final

import numpy as np

from holdem.analysis.combos import mask_of
from holdem.analysis.equity import sample_deals
from holdem.core.cards import ALL_CARDS, Card
from holdem.core.fast_eval import evaluate_batch
from holdem.core.hand_rank import CATEGORY_SHIFT, HandCategory

PREFLOP_ITERATIONS: Final = 20_000


def category_probabilities(
    hole: Sequence[Card],
    board: Sequence[Card],
    rng: np.random.Generator,
    iterations: int = PREFLOP_ITERATIONS,
) -> tuple[float, ...]:
    """HandCategory 순서대로 확률. 플랍부터는 남은 카드를 전부 세어 정확히 구한다.

    iterations는 프리플랍에서만 쓴다.
    """
    known = [*hole, *board]
    missing = 5 - len(board)
    if missing == 5:
        _, runouts = sample_deals(mask_of(known), [], missing, iterations, rng)
    else:
        deck = [card for card in ALL_CARDS if card not in known]
        runouts = np.array(list(combinations(deck, missing)), dtype=np.int32)
    hands = np.concatenate(
        [np.tile(np.array(known, dtype=np.int32), (len(runouts), 1)), runouts], 1
    )
    counts = np.bincount(evaluate_batch(hands) >> CATEGORY_SHIFT, minlength=len(HandCategory))
    return tuple((counts / len(hands)).tolist())
