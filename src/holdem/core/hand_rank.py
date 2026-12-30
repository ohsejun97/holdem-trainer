"""족보 판정의 기준 버전.

규칙을 그대로 옮겨 읽기 쉽게 만들었다. 쇼다운에 쓰고, 고속 버전이 맞는지 대조하는 기준이 된다.

점수는 정수 하나이고, 크면 이기고 같으면 비긴다.

    [족보 4비트][숫자1][숫자2][숫자3][숫자4][숫자5]   (숫자는 각 4비트)

숫자는 비교할 순서대로 놓는다. 예: K 페어에 A-9-4 → [원페어][K][A][9][4][0]
"""

from collections import Counter
from collections.abc import Sequence
from enum import IntEnum
from itertools import combinations
from typing import Final

from holdem.core.cards import Card


class HandCategory(IntEnum):
    """족보. 클수록 강하다. 로열 플러시는 가장 높은 스트레이트 플러시로 본다."""

    HIGH_CARD = 0
    PAIR = 1
    TWO_PAIR = 2
    THREE_OF_A_KIND = 3
    STRAIGHT = 4
    FLUSH = 5
    FULL_HOUSE = 6
    FOUR_OF_A_KIND = 7
    STRAIGHT_FLUSH = 8


CATEGORY_NAMES: Final = {
    HandCategory.HIGH_CARD: "하이카드",
    HandCategory.PAIR: "원페어",
    HandCategory.TWO_PAIR: "투페어",
    HandCategory.THREE_OF_A_KIND: "트리플",
    HandCategory.STRAIGHT: "스트레이트",
    HandCategory.FLUSH: "플러시",
    HandCategory.FULL_HOUSE: "풀하우스",
    HandCategory.FOUR_OF_A_KIND: "포카드",
    HandCategory.STRAIGHT_FLUSH: "스트레이트 플러시",
}

CATEGORY_SHIFT: Final = 20
RANK_SHIFTS: Final = (16, 12, 8, 4, 0)
WHEEL: Final = [14, 5, 4, 3, 2]


def category_of(score: int) -> HandCategory:
    return HandCategory(score >> CATEGORY_SHIFT)


def evaluate(cards: Sequence[Card]) -> int:
    """5~7장에서 만들 수 있는 가장 좋은 5장의 점수."""
    if not 5 <= len(cards) <= 7:
        raise ValueError(f"카드는 5~7장이어야 합니다: {len(cards)}장")
    if len(set(cards)) != len(cards):
        raise ValueError("같은 카드가 두 번 들어 있습니다")
    return max(_evaluate_five(five) for five in combinations(cards, 5))


def _evaluate_five(cards: Sequence[Card]) -> int:
    ranks = sorted((card.rank for card in cards), reverse=True)
    is_flush = len({card.suit for card in cards}) == 1
    straight_high = _straight_high(ranks)

    if is_flush and straight_high:
        return _score(HandCategory.STRAIGHT_FLUSH, [straight_high])

    # 많이 나온 숫자부터, 같은 횟수면 높은 숫자부터. 예: K K 9 9 A → [(K,2), (9,2), (A,1)]
    groups = sorted(Counter(ranks).items(), key=lambda item: (item[1], item[0]), reverse=True)
    ordered = [rank for rank, _ in groups]
    shape = [count for _, count in groups]

    if shape == [4, 1]:
        return _score(HandCategory.FOUR_OF_A_KIND, ordered)
    if shape == [3, 2]:
        return _score(HandCategory.FULL_HOUSE, ordered)
    if is_flush:
        return _score(HandCategory.FLUSH, ordered)
    if straight_high:
        return _score(HandCategory.STRAIGHT, [straight_high])
    if shape == [3, 1, 1]:
        return _score(HandCategory.THREE_OF_A_KIND, ordered)
    if shape == [2, 2, 1]:
        return _score(HandCategory.TWO_PAIR, ordered)
    if shape == [2, 1, 1, 1]:
        return _score(HandCategory.PAIR, ordered)
    return _score(HandCategory.HIGH_CARD, ordered)


def _straight_high(ranks_desc: list[int]) -> int:
    """스트레이트면 가장 높은 숫자, 아니면 0. A-2-3-4-5는 5가 가장 높다."""
    if ranks_desc == WHEEL:
        return 5
    if len(set(ranks_desc)) == 5 and ranks_desc[0] - ranks_desc[4] == 4:
        return ranks_desc[0]
    return 0


def _score(category: HandCategory, ranks: list[int]) -> int:
    score = category << CATEGORY_SHIFT
    for rank, shift in zip(ranks, RANK_SHIFTS, strict=False):
        score |= rank << shift
    return score
