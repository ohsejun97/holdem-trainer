"""카드 한 장의 표현."""

from collections.abc import Iterable
from typing import Final

RANK_CHARS: Final = "23456789TJQKA"
SUIT_CHARS: Final = "cdhs"  # 클럽, 다이아몬드, 하트, 스페이드
SUIT_SYMBOLS: Final = "♣♦♥♠"
DECK_SIZE: Final = 52


class Card(int):
    """0~51 정수로 표현한 카드.

    정수라서 numpy 배열에 그대로 들어가고, 화면과 로그에는 "As"처럼 보인다.
    같은 숫자끼리 붙어 있다: 0=2c, 1=2d, 2=2h, 3=2s, 4=3c, ..., 51=As
    """

    def __new__(cls, index: int) -> "Card":
        if not 0 <= index < DECK_SIZE:
            raise ValueError(f"카드 번호는 0~51이어야 합니다: {index}")
        return super().__new__(cls, index)

    @classmethod
    def parse(cls, text: str) -> "Card":
        """ "As", "Td" 같은 두 글자 표기를 카드로 바꾼다."""
        if len(text) != 2 or text[0] not in RANK_CHARS or text[1] not in SUIT_CHARS:
            raise ValueError(f"잘못된 카드 표기입니다: {text!r}")
        return cls(RANK_CHARS.index(text[0]) * 4 + SUIT_CHARS.index(text[1]))

    @property
    def rank(self) -> int:
        """숫자 크기. 2~14이고 에이스가 14다."""
        return int(self) // 4 + 2

    @property
    def suit(self) -> int:
        """무늬 번호 0~3. 무늬 사이에 높고 낮음은 없다."""
        return int(self) % 4

    @property
    def label(self) -> str:
        """사람이 읽는 표기. 예: 10♥"""
        return RANK_CHARS[self.rank - 2].replace("T", "10") + SUIT_SYMBOLS[self.suit]

    def __str__(self) -> str:
        return RANK_CHARS[self.rank - 2] + SUIT_CHARS[self.suit]

    def __repr__(self) -> str:
        return f"Card({str(self)!r})"


def parse_cards(text: str) -> tuple[Card, ...]:
    """ "As Kd 7h"처럼 공백으로 나눈 표기를 카드 묶음으로 바꾼다."""
    return tuple(Card.parse(token) for token in text.split())


def format_cards(cards: Iterable[Card]) -> str:
    return " ".join(str(card) for card in cards)


def card_labels(cards: Iterable[Card]) -> str:
    return " ".join(card.label for card in cards)


ALL_CARDS: Final[tuple[Card, ...]] = tuple(Card(i) for i in range(DECK_SIZE))
