"""두 장짜리 시작 패 1,326가지를 번호로 다루기 위한 표."""

from collections.abc import Iterable
from itertools import combinations
from typing import Final

import numpy as np
import numpy.typing as npt

from holdem.core.cards import RANK_CHARS, Card

FloatArray = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int32]
MaskArray = npt.NDArray[np.int64]
BoolArray = npt.NDArray[np.bool_]

COMBO_COUNT: Final = 1326
COMBOS: Final[IntArray] = np.array(list(combinations(range(52), 2)), dtype=np.int32)
"""(1326, 2) 카드 번호."""

COMBO_INDEX: Final[IntArray] = np.full((52, 52), -1, dtype=np.int32)
"""카드 두 장(순서 무관) → 패 번호."""
COMBO_INDEX[COMBOS[:, 0], COMBOS[:, 1]] = np.arange(COMBO_COUNT)
COMBO_INDEX[COMBOS[:, 1], COMBOS[:, 0]] = np.arange(COMBO_COUNT)

CARD_MASKS: Final[MaskArray] = np.left_shift(np.int64(1), np.arange(52, dtype=np.int64))
COMBO_MASKS: Final[MaskArray] = CARD_MASKS[COMBOS[:, 0]] | CARD_MASKS[COMBOS[:, 1]]
"""카드 52장을 52비트로 나타낸 값. AND가 0이면 겹치는 카드가 없다."""


def mask_of(cards: Iterable[Card]) -> int:
    return sum(1 << int(card) for card in cards)


def available(cards: Iterable[Card]) -> BoolArray:
    """이미 보이는 카드와 겹치지 않는 패."""
    result: BoolArray = (COMBO_MASKS & mask_of(cards)) == 0
    return result


def hand_class(first: int, second: int) -> str:
    """무늬를 뺀 이름. AA, AKs(같은 무늬), AKo(다른 무늬) 등 169가지."""
    high, low = max(first, second), min(first, second)
    name = RANK_CHARS[high // 4] + RANK_CHARS[low // 4]
    if high // 4 == low // 4:
        return name
    return name + ("s" if high % 4 == low % 4 else "o")


COMBO_CLASSES: Final[tuple[str, ...]] = tuple(hand_class(int(a), int(b)) for a, b in COMBOS)
