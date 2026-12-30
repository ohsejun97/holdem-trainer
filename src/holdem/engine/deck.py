"""덱. 섞은 순서를 그대로 저장하면 핸드를 다시 재생할 수 있다."""

from collections.abc import Iterable
from random import Random

from holdem.core.cards import ALL_CARDS, Card


class Deck:
    def __init__(self, order: Iterable[Card]) -> None:
        self.order: tuple[Card, ...] = tuple(order)
        if len(self.order) != len(ALL_CARDS) or set(self.order) != set(ALL_CARDS):
            raise ValueError("덱은 서로 다른 카드 52장이어야 합니다")
        self._next = 0

    @classmethod
    def shuffled(cls, rng: Random) -> "Deck":
        cards = list(ALL_CARDS)
        rng.shuffle(cards)
        return cls(cards)

    def deal(self, count: int = 1) -> tuple[Card, ...]:
        if self._next + count > len(self.order):
            raise ValueError("덱에 카드가 부족합니다")
        cards = self.order[self._next : self._next + count]
        self._next += count
        return cards
