import pytest

from holdem.core.cards import ALL_CARDS, Card, format_cards, parse_cards


def test_deck_has_52_unique_cards() -> None:
    assert len({(card.rank, card.suit) for card in ALL_CARDS}) == 52


def test_text_round_trip() -> None:
    assert all(Card.parse(str(card)) == card for card in ALL_CARDS)
    assert format_cards(parse_cards("As Td 2c")) == "As Td 2c"


def test_ace_is_highest_and_deuce_is_lowest() -> None:
    assert Card.parse("As").rank == 14
    assert Card.parse("2c").rank == 2


@pytest.mark.parametrize("text", ["", "A", "1s", "Ax", "10s", "as"])
def test_rejects_bad_text(text: str) -> None:
    with pytest.raises(ValueError):
        Card.parse(text)


@pytest.mark.parametrize("index", [-1, 52])
def test_rejects_out_of_range_index(index: int) -> None:
    with pytest.raises(ValueError):
        Card(index)
