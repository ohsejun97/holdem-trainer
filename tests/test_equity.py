"""승률 계산의 정확도. 전부 세어 구한 값, 널리 알려진 값과 비교한다."""

from itertools import combinations

import numpy as np
import pytest

from holdem.analysis.combos import COMBO_CLASSES, COMBO_COUNT, COMBOS, FloatArray, available
from holdem.analysis.equity import RANDOM_OPPONENT, OpponentRange, equity
from holdem.analysis.hand_odds import category_probabilities
from holdem.core.cards import ALL_CARDS, parse_cards
from holdem.core.fast_eval import evaluate_batch
from holdem.core.hand_rank import HandCategory

N = 60_000
TOLERANCE = 0.01  # 표준 오차의 약 5배


def rng() -> np.random.Generator:
    return np.random.default_rng(2024)


def only(*names: str) -> OpponentRange:
    """이름(AKs)이나 정확한 카드(KsKh)로 지정한 패만 드는 상대."""
    weights = np.zeros(COMBO_COUNT)
    for i, (combo, name) in enumerate(zip(COMBOS, COMBO_CLASSES, strict=True)):
        exact = "".join(str(ALL_CARDS[c]) for c in combo)
        if name in names or exact in names:
            weights[i] = 1
    assert weights.any()
    return OpponentRange(weights)


def exact_heads_up(hole: str, board: str, weights: FloatArray) -> float:
    """상대 패와 남은 보드를 전부 세어 구한 지분."""
    mine, shown = parse_cards(hole), parse_cards(board)
    total = weight_sum = 0.0
    for index in np.flatnonzero(weights * available([*mine, *shown])):
        theirs = COMBOS[index].tolist()
        rest = [c for c in ALL_CARDS if c not in mine and c not in shown and c not in theirs]
        runouts = np.array(list(combinations(rest, 5 - len(shown))), dtype=np.int32)
        a, b = (
            evaluate_batch(np.concatenate([np.tile(cards, (len(runouts), 1)), runouts], axis=1))
            for cards in ([*mine, *shown], [*theirs, *shown])
        )
        total += weights[index] * float(np.mean((a > b) + 0.5 * (a == b)))
        weight_sum += weights[index]
    return total / weight_sum


@pytest.mark.parametrize(
    ("hole", "expected"),
    [("As Ad", 0.852), ("Ks Kd", 0.824), ("As Ks", 0.670), ("2s 2d", 0.503), ("7s 2d", 0.346)],
)
def test_known_heads_up_equity_against_random_hand(hole: str, expected: float) -> None:
    result = equity(parse_cards(hole), (), [RANDOM_OPPONENT], N, rng())
    assert result == pytest.approx(expected, abs=TOLERANCE)


def test_known_five_way_equity_of_aces() -> None:
    result = equity(parse_cards("As Ad"), (), [RANDOM_OPPONENT] * 4, N, rng())
    assert result == pytest.approx(0.559, abs=TOLERANCE)


@pytest.mark.parametrize(
    ("hole", "board", "opponent"),
    [
        pytest.param("As Ad", "", only("KhKs"), id="프리플랍 AA 대 KK"),
        pytest.param("As Kd", "", only("QhQs"), id="프리플랍 AK 대 QQ"),
        pytest.param("As Kd", "Kh 8c 7d", RANDOM_OPPONENT, id="플랍 탑페어"),
        pytest.param("9s 8s", "7s 6d 2s", only("AA", "KK", "AKs"), id="플랍 드로우 대 범위"),
        pytest.param("As Ad", "Js Td 9h 8c", RANDOM_OPPONENT, id="턴 위험한 보드"),
        pytest.param("As Ad", "Js Td 9h 8c 2c", RANDOM_OPPONENT, id="리버"),
    ],
)
def test_matches_full_enumeration(hole: str, board: str, opponent: OpponentRange) -> None:
    expected = exact_heads_up(hole, board, opponent.weights)
    result = equity(parse_cards(hole), parse_cards(board), [opponent], N, rng())
    assert result == pytest.approx(expected, abs=TOLERANCE)


@pytest.mark.parametrize("board", ["As Ks Qs Js", "As Ks Qs Js Ts"])
@pytest.mark.parametrize("opponents", [1, 2, 4])
def test_tie_counts_as_a_share_of_the_pot(board: str, opponents: int) -> None:
    """보드가 로열 플러시면 모두 비긴다. 네 장이면 T♠을 가진 내가 항상 이긴다."""
    hole = parse_cards("Ts 2d" if "Ts" not in board else "3c 2d")
    result = equity(hole, parse_cards(board), [RANDOM_OPPONENT] * opponents, 500, rng())
    assert result == pytest.approx(1 / (1 + opponents) if "Ts" in board else 1.0)


def test_symmetric_hands_share_equally() -> None:
    """세 명이 모두 AA/KK 범위로 같은 조건이면 지분의 합이 1이어야 한다.

    먼저 뽑는 사람이 유리해지는 식으로 추출이 치우치면 여기서 어긋난다.
    """
    kings, aces = only("KhKs", "AhAs"), only("AhAs", "KhKs")
    result = equity(parse_cards("Ad Ac"), (), [kings, aces], N, rng())
    swapped = equity(parse_cards("Ad Ac"), (), [aces, kings], N, rng())
    assert result == pytest.approx(swapped, abs=TOLERANCE)


def test_opponent_order_does_not_bias_colliding_ranges() -> None:
    """상대 A는 AsKs 또는 2c2d, 상대 B는 항상 AsQd. 그러면 A는 항상 2c2d여야 한다."""
    a, b = only("KsAs", "2c2d"), only("QdAs")
    first = equity(parse_cards("3h 3s"), (), [a, b], N, rng())
    certain = equity(parse_cards("3h 3s"), (), [only("2c2d"), b], N, rng())
    assert first == pytest.approx(certain, abs=TOLERANCE)


@pytest.mark.parametrize("board", ["", "Kh 8c 7d", "Kh 8c 7d 2s 3d"])
def test_opponents_who_fold_do_not_reduce_my_equity(board: str) -> None:
    hole, shown = parse_cards("As Kd"), parse_cards(board)
    folds = OpponentRange(RANDOM_OPPONENT.weights, stay=np.zeros(COMBO_COUNT))
    assert equity(hole, shown, [folds], 1_000, rng()) == 1.0
    alone = equity(hole, shown, [RANDOM_OPPONENT], N, rng())
    with_folder = equity(hole, shown, [RANDOM_OPPONENT, folds], N, rng())
    assert with_folder == pytest.approx(alone, abs=TOLERANCE)


def test_no_opponents_means_i_win() -> None:
    assert equity(parse_cards("7s 2d"), (), [], 10, rng()) == 1.0


def test_impossible_range_is_an_error() -> None:
    with pytest.raises(ValueError):
        equity(parse_cards("As Ks"), (), [only("KsAs")], 100, rng())
    with pytest.raises(ValueError):
        equity(parse_cards("2c 2d"), (), [only("KsAs"), only("KsAs")], 100, rng())


# --- 족보 확률 ---


def test_flush_draw_probability_uses_47_unseen_cards() -> None:
    """플랍 플러시 드로우의 완성 확률은 35.0%. 버닝 카드나 상대 패를 빼지 않는다."""
    odds = category_probabilities(parse_cards("As 9s"), parse_cards("Ks 5s 2d"), rng())
    at_least_flush = sum(odds[HandCategory.FLUSH :])
    exact = 1 - (38 * 37) / (47 * 46)
    # 플러시 이상에는 플러시 없이 만든 풀하우스 이상이 섞일 수 있지만, 이 보드에서는 불가능하다
    assert at_least_flush == pytest.approx(exact)


def test_one_card_straight_outs_on_the_turn() -> None:
    odds = category_probabilities(parse_cards("As Ad"), parse_cards("Js Td 9h 8c"), rng())
    assert odds[HandCategory.STRAIGHT] == pytest.approx(8 / 46)  # 7 네 장, Q 네 장


def test_river_category_is_certain() -> None:
    odds = category_probabilities(parse_cards("As Ad"), parse_cards("Js Td 9h 8c 2c"), rng())
    assert odds[HandCategory.PAIR] == 1.0


def test_preflop_pair_makes_a_set_or_better_about_a_fifth() -> None:
    odds = category_probabilities(parse_cards("As Ad"), (), rng())
    assert sum(odds) == pytest.approx(1)
    assert odds[HandCategory.HIGH_CARD] == 0
    assert odds[HandCategory.THREE_OF_A_KIND] == pytest.approx(0.118, abs=0.01)
