"""수학적으로 알려진 개수와 비교하고, 두 판정 버전을 서로 대조한다."""

from itertools import chain, combinations

import numpy as np
import numpy.typing as npt
import pytest

from holdem.core.cards import Card
from holdem.core.fast_eval import evaluate_batch
from holdem.core.hand_rank import CATEGORY_SHIFT, HandCategory, evaluate

FIVE_CARD_COUNTS = {
    HandCategory.HIGH_CARD: 1_302_540,
    HandCategory.PAIR: 1_098_240,
    HandCategory.TWO_PAIR: 123_552,
    HandCategory.THREE_OF_A_KIND: 54_912,
    HandCategory.STRAIGHT: 10_200,
    HandCategory.FLUSH: 5_108,
    HandCategory.FULL_HOUSE: 3_744,
    HandCategory.FOUR_OF_A_KIND: 624,
    HandCategory.STRAIGHT_FLUSH: 40,
}
DISTINCT_FIVE_CARD_STRENGTHS = 7_462


@pytest.fixture(scope="module")
def all_five_card_hands() -> npt.NDArray[np.int32]:
    flat = chain.from_iterable(combinations(range(52), 5))
    return np.fromiter(flat, dtype=np.int32, count=2_598_960 * 5).reshape(-1, 5)


@pytest.fixture(scope="module")
def all_five_card_scores(all_five_card_hands: npt.NDArray[np.int32]) -> npt.NDArray[np.int32]:
    return evaluate_batch(all_five_card_hands)


def test_every_five_card_hand_has_known_category_count(
    all_five_card_scores: npt.NDArray[np.int32],
) -> None:
    counts = np.bincount(all_five_card_scores >> CATEGORY_SHIFT, minlength=9)
    assert {category: int(counts[category]) for category in HandCategory} == FIVE_CARD_COUNTS


def test_reference_agrees_on_every_distinct_strength(
    all_five_card_hands: npt.NDArray[np.int32], all_five_card_scores: npt.NDArray[np.int32]
) -> None:
    """세기가 다른 7,462가지마다 대표 패를 뽑아 기준 버전과 대조한다."""
    strengths, first = np.unique(all_five_card_scores, return_index=True)
    assert len(strengths) == DISTINCT_FIVE_CARD_STRENGTHS
    reference = [evaluate([Card(c) for c in hand]) for hand in all_five_card_hands[first]]
    assert reference == strengths.tolist()


@pytest.mark.parametrize("size", [5, 6, 7])
def test_fast_matches_reference_on_random_hands(size: int) -> None:
    rng = np.random.default_rng(20_000 + size)
    hands = rng.permuted(np.tile(np.arange(52), (10_000, 1)), axis=1)[:, :size]
    reference = [evaluate([Card(c) for c in hand]) for hand in hands.tolist()]
    assert evaluate_batch(hands).tolist() == reference
