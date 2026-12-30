"""numpy로 여러 패를 한꺼번에 판정하는 고속 버전.

`hand_rank.evaluate`와 똑같은 점수를 낸다. 몬테카를로 승률 계산에 쓴다.

핵심은 무늬마다 "가진 숫자"를 13비트로 나타내는 것이다(2가 0번 비트, 에이스가 12번 비트).

- 네 무늬의 비트를 AND/OR로 겹치면 원페어, 트리플, 포카드 숫자가 나온다.
- 13비트는 8,192가지뿐이라 "스트레이트인가", "높은 숫자 5개는?"을 미리 표로 만들어 둔다.
"""

from typing import Final

import numpy as np
import numpy.typing as npt

from holdem.core.hand_rank import CATEGORY_SHIFT, RANK_SHIFTS, HandCategory

IntArray = npt.NDArray[np.int32]

_MASK_COUNT: Final = 1 << 13


def _top_ranks(mask: int, limit: int) -> int:
    """높은 숫자부터 limit개를 점수의 숫자 자리에 채운 값."""
    ranks = [bit + 2 for bit in range(12, -1, -1) if mask >> bit & 1][:limit]
    return sum(rank << shift for rank, shift in zip(ranks, RANK_SHIFTS, strict=False))


def straight_high(mask: int) -> int:
    """스트레이트의 가장 높은 숫자. 없으면 0."""
    for high in range(14, 5, -1):
        needed = 0b11111 << (high - 6)
        if mask & needed == needed:
            return high
    wheel = 1 << 12 | 0b1111
    return 5 if mask & wheel == wheel else 0


def _table(values: list[int]) -> IntArray:
    return np.array(values, dtype=np.int32)


_MASKS: Final = range(_MASK_COUNT)
_TOP: Final = {n: _table([_top_ranks(m, n) for m in _MASKS]) for n in (1, 2, 3, 5)}
_STRAIGHT: Final = _table([straight_high(m) << RANK_SHIFTS[0] for m in _MASKS])
_HIGH_BIT: Final = _table([1 << m.bit_length() >> 1 for m in _MASKS])
_IS_FLUSH: Final = np.array([m.bit_count() >= 5 for m in _MASKS], dtype=np.bool_)


def evaluate_batch(cards: npt.NDArray[np.integer]) -> IntArray:
    """(패 개수, 5~7장) 모양의 카드 번호 배열을 받아 패마다 점수를 돌려준다.

    속도를 위해 같은 카드가 겹치는지는 검사하지 않는다. 호출하는 쪽이 보장해야 한다.
    """
    if cards.ndim != 2 or not 5 <= cards.shape[1] <= 7:
        raise ValueError(f"(n, 5~7) 모양이어야 합니다: {cards.shape}")

    bits = np.left_shift(1, cards // 4, dtype=np.int32)
    suits = cards % 4
    a, b, c, d = ((bits * (suits == s)).sum(axis=1, dtype=np.int32) for s in range(4))

    # 숫자별로 1장 이상, 2장 이상, 3장 이상, 4장 가진 비트
    one = a | b | c | d
    two = (a & b) | (c & d) | ((a | b) & (c | d))
    three = (a & b & (c | d)) | (c & d & (a | b))
    four = a & b & c & d

    top_two = _HIGH_BIT[two]
    second_two = _HIGH_BIT[two ^ top_two]
    top_three = _HIGH_BIT[three]
    house_pair = two & ~top_three  # 트리플이 둘이면 낮은 쪽이 페어 역할을 한다

    # 7장까지는 플러시가 가능한 무늬가 하나뿐이다
    flush = np.zeros_like(one)
    for suit_mask in (a, b, c, d):
        flush |= suit_mask * _IS_FLUSH[suit_mask]
    straight = _STRAIGHT[one]
    straight_flush = _STRAIGHT[flush]

    # 약한 족보부터 채우고 강한 족보로 덮어쓴다
    score: IntArray = _TOP[5][one]

    def upgrade(where: npt.NDArray[np.bool_], category: HandCategory, ranks: IntArray) -> None:
        np.copyto(score, (category << CATEGORY_SHIFT) + ranks, where=where)

    upgrade(two != 0, HandCategory.PAIR, _TOP[1][top_two] + (_TOP[3][one & ~top_two] >> 4))
    pairs = top_two | second_two
    upgrade(second_two != 0, HandCategory.TWO_PAIR, _TOP[2][pairs] + (_TOP[1][one & ~pairs] >> 8))
    upgrade(
        three != 0,
        HandCategory.THREE_OF_A_KIND,
        _TOP[1][top_three] + (_TOP[2][one & ~top_three] >> 4),
    )
    upgrade(straight != 0, HandCategory.STRAIGHT, straight)
    upgrade(flush != 0, HandCategory.FLUSH, _TOP[5][flush])
    upgrade(
        (three != 0) & (house_pair != 0),
        HandCategory.FULL_HOUSE,
        _TOP[1][top_three] + (_TOP[1][house_pair] >> 4),
    )
    upgrade(four != 0, HandCategory.FOUR_OF_A_KIND, _TOP[1][four] + (_TOP[1][one & ~four] >> 4))
    upgrade(straight_flush != 0, HandCategory.STRAIGHT_FLUSH, straight_flush)
    return score
