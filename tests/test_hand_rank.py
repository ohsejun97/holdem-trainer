"""족보 규칙 테스트. 기준 버전과 고속 버전에 같은 예제를 적용한다."""

from collections.abc import Callable, Sequence

import numpy as np
import pytest

from holdem.core.cards import Card, parse_cards
from holdem.core.fast_eval import evaluate_batch
from holdem.core.hand_rank import HandCategory, category_of, evaluate

Evaluator = Callable[[Sequence[Card]], int]


def fast(cards: Sequence[Card]) -> int:
    return int(evaluate_batch(np.array([cards]))[0])


@pytest.fixture(params=[evaluate, fast], ids=["기준", "고속"])
def score(request: pytest.FixtureRequest) -> Callable[[str], int]:
    evaluator: Evaluator = request.param
    return lambda text: evaluator(parse_cards(text))


@pytest.mark.parametrize(
    ("cards", "category"),
    [
        ("As Kd 9h 7c 3s", HandCategory.HIGH_CARD),
        ("As Ad 9h 7c 3s", HandCategory.PAIR),
        ("As Ad 9h 9c 3s", HandCategory.TWO_PAIR),
        ("As Ad Ah 9c 3s", HandCategory.THREE_OF_A_KIND),
        ("9s 8d 7h 6c 5s", HandCategory.STRAIGHT),
        ("As Js 9s 7s 3s", HandCategory.FLUSH),
        ("As Ad Ah 9c 9s", HandCategory.FULL_HOUSE),
        ("As Ad Ah Ac 9s", HandCategory.FOUR_OF_A_KIND),
        ("9s 8s 7s 6s 5s", HandCategory.STRAIGHT_FLUSH),
        ("As Ks Qs Js Ts", HandCategory.STRAIGHT_FLUSH),
    ],
)
def test_category(score: Callable[[str], int], cards: str, category: HandCategory) -> None:
    assert category_of(score(cards)) == category


@pytest.mark.parametrize(
    ("better", "worse"),
    [
        pytest.param("As Kd 9h 7c 3s", "Ah Kc 9d 7s 2s", id="하이카드는 마지막 숫자까지 비교"),
        pytest.param("Ks Kd 4h 3c 2s", "Qs Qd Ah Kc Js", id="페어 숫자가 키커보다 먼저"),
        pytest.param("Ks Kd Ah 3c 2s", "Kh Kc Qh Jc Ts", id="같은 페어는 키커 비교"),
        pytest.param("As Ad 3h 3c 2s", "Ks Kd Qh Qc Js", id="투페어는 높은 페어부터"),
        pytest.param("As Ad 4h 4c 2s", "Ah Ac 3h 3d Ks", id="투페어는 낮은 페어가 키커보다 먼저"),
        pytest.param("6s 5d 4h 3c 2s", "As 2d 3h 4c 5s", id="A-2-3-4-5가 가장 낮은 스트레이트"),
        pytest.param("As Kd Qh Jc Ts", "Ks Qd Jh Tc 9s", id="A 하이가 가장 높은 스트레이트"),
        pytest.param("3s 3d 3h 2c 2s", "As Ks Qs Js 9s", id="풀하우스가 플러시를 이김"),
        pytest.param("3s 3d 3h 2c 2s", "2h 2d 2c As Ad", id="풀하우스는 트리플 숫자부터"),
        pytest.param("6s 5s 4s 3s 2s", "Ah 2h 3h 4h 5h", id="스트레이트 플러시도 숫자 비교"),
    ],
)
def test_ordering(score: Callable[[str], int], better: str, worse: str) -> None:
    assert score(better) > score(worse)


@pytest.mark.parametrize(
    ("seven", "best_five"),
    [
        pytest.param("As Ad Kh Kc Qs Qd Jh", "As Ad Kh Kc Qs", id="페어 셋이면 셋째는 키커"),
        pytest.param("As Ad Ah Kc Ks Kd 2h", "As Ad Ah Kc Ks", id="트리플 둘은 풀하우스"),
        pytest.param("As Ad Ah Kc Ks Qd Qh", "As Ad Ah Kc Ks", id="풀하우스는 높은 페어 사용"),
        pytest.param("7s 7d 7h 7c As Ad Ah", "7s 7d 7h 7c As", id="포카드가 트리플 A를 이김"),
        pytest.param("As Ks 9s 7s 4s 3s 2s", "As Ks 9s 7s 4s", id="플러시 7장은 높은 5장"),
        pytest.param("9s 8d 7h 6c 5s 4d 3h", "9s 8d 7h 6c 5s", id="스트레이트는 가장 높은 것"),
        pytest.param("As 2d 3h 4c 5s Kd Kh", "As 2d 3h 4c 5s", id="7장 속 A-2-3-4-5"),
        pytest.param("9h 8s 7s 6s 5s 4s Ad", "8s 7s 6s 5s 4s", id="플러시와 스트레이트가 다른 5장"),
        pytest.param("Ks Qs Js Ts 2s 9d Ah", "Ks Qs Js Ts 2s", id="무늬가 섞이면 그냥 플러시"),
    ],
)
def test_best_five_of_seven(score: Callable[[str], int], seven: str, best_five: str) -> None:
    assert score(seven) == score(best_five)


def test_wraparound_is_not_a_straight(score: Callable[[str], int]) -> None:
    assert category_of(score("Qs Kd Ah 2c 3s")) == HandCategory.HIGH_CARD


def test_suits_do_not_break_ties(score: Callable[[str], int]) -> None:
    assert score("As Ks 9s 7s 3s") == score("Ah Kh 9h 7h 3h")


def test_board_plays_is_a_tie(score: Callable[[str], int]) -> None:
    board = "As Kd Qh Jc Ts"
    assert score(f"{board} 2c 3d") == score(f"{board} 9h 9s")


def test_player_weakness_example_board_straight(score: Callable[[str], int]) -> None:
    """J-T-9-8 보드에서는 7이나 Q 한 장이 AA를 이긴다."""
    board = "Js Td 9h 8c 2s"
    aces = score(f"{board} As Ad")
    assert score(f"{board} 7c 3d") > aces
    assert score(f"{board} Qc 3d") > aces


@pytest.mark.parametrize("cards", ["As Kd Qh Jc", "As Kd Qh Jc Ts 9s 8s 7s"])
def test_rejects_wrong_card_count(score: Callable[[str], int], cards: str) -> None:
    with pytest.raises(ValueError):
        score(cards)


def test_reference_rejects_duplicate_cards() -> None:
    with pytest.raises(ValueError):
        evaluate(parse_cards("As As Kd Qh Jc"))
