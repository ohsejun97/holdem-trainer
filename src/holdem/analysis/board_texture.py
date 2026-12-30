"""보드가 얼마나 위험한지(드로우와 스트레이트/플러시가 나오기 쉬운지)."""

from collections import Counter
from collections.abc import Sequence

from holdem.core.cards import Card


def board_wetness(board: Sequence[Card]) -> float:
    """0(마른 보드)~1(젖은 보드). K-7-2 무지개는 0, J-T-9 같은 무늬는 1이다."""
    if not board:
        return 0.0
    most_suited = max(Counter(card.suit for card in board).values())
    ranks = {card.rank for card in board}
    if 14 in ranks:
        ranks.add(1)
    most_connected = max(sum(low <= rank < low + 5 for rank in ranks) for low in range(1, 11))
    return (_level(most_suited) + _level(most_connected)) / 2


def _level(count: int) -> float:
    return {0: 0.0, 1: 0.0, 2: 0.5}.get(count, 1.0)
