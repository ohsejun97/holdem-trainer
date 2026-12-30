"""상대 범위 추정과 승률 패널. 숫자 하나하나보다 방향이 맞는지 본다."""

from collections.abc import Iterator
from random import Random

import numpy as np
import pytest

from holdem.analysis.combos import COMBO_CLASSES, COMBO_MASKS, mask_of
from holdem.analysis.panel import PanelValues, compute_panel
from holdem.analysis.preflop_table import PREFLOP_ORDER
from holdem.analysis.ranges import estimate_ranges
from holdem.analysis.strength import PREFLOP_TOP, board_strength
from holdem.core.actions import Action
from holdem.core.cards import parse_cards
from holdem.engine.hand import HandState
from holdem.session.view_builder import build_player_view
from tests.helpers import (
    BB,
    BTN,
    CALL,
    CHECK,
    CO,
    FOLD,
    SB,
    UTG,
    make_hand,
    play,
    with_hidden_cards_changed,
)
from tests.test_player_view import random_decisions


def share_of(hand: HandState, seat: int, *names: str) -> float:
    """추정 범위에서 그 패들이 차지하는 비율."""
    weights = estimate_ranges(build_player_view(hand))[seat].weights
    return float(sum(w for w, name in zip(weights, COMBO_CLASSES, strict=True) if name in names))


def panel(hand: HandState, seed: int = 1, iterations: int = 20_000) -> PanelValues:
    return compute_panel(build_player_view(hand), np.random.default_rng(seed), iterations)


def index_of(text: str) -> int:
    return int(np.flatnonzero(mask_of(parse_cards(text)) == COMBO_MASKS)[0])


# --- 패 세기 표 ---


def test_preflop_order_covers_every_class_once() -> None:
    assert len(PREFLOP_ORDER) == 169
    assert set(PREFLOP_ORDER) == set(COMBO_CLASSES)
    assert PREFLOP_ORDER[0] == "AA"
    assert PREFLOP_TOP.min() > 0 and PREFLOP_TOP.max() < 1
    assert np.average(PREFLOP_TOP) == pytest.approx(0.5, abs=0.001)


def test_board_strength_knows_draws() -> None:
    strength = board_strength(parse_cards("Ks 8s 7d"))
    assert strength.flush_draw[index_of("As 2s")] == 1
    assert strength.flush_draw[index_of("As 2d")] == 0
    assert strength.straight_ranks[index_of("Th 9h")] == 2  # 6과 J
    assert strength.straight_ranks[index_of("Jh 9h")] == 1  # T
    assert strength.made[index_of("Kh Kd")] > strength.made[index_of("Ah Kd")]
    assert strength.made[index_of("Ah Kd")] > strength.made[index_of("8h 2d")]


def test_board_only_straight_draw_is_not_mine() -> None:
    strength = board_strength(parse_cards("Js Td 9h 8c"))
    assert strength.straight_ranks[index_of("As Ad")] == 0


# --- 프리플랍 ---


def test_raise_means_better_cards() -> None:
    limped, raised = make_hand(), make_hand()
    play(limped, (UTG, CALL))
    play(raised, (UTG, Action.raise_to(150)))
    good, bad = ("AA", "KK", "AKs"), ("72o", "32o", "82o")
    assert share_of(raised, UTG, *good) > 2 * share_of(limped, UTG, *good)
    assert share_of(raised, UTG, *good) > 5 * share_of(raised, UTG, *bad)


def test_reraise_is_narrower_than_raise() -> None:
    hand = make_hand()
    play(hand, (UTG, Action.raise_to(150)), (CO, Action.raise_to(500)))
    assert share_of(hand, CO, "AA", "KK", "QQ") > 1.5 * share_of(hand, UTG, "AA", "KK", "QQ")


def test_late_position_raise_is_wider() -> None:
    early, late = make_hand(), make_hand()
    play(early, (UTG, Action.raise_to(150)), (CO, FOLD), (BTN, FOLD))
    play(late, (UTG, FOLD), (CO, FOLD), (BTN, Action.raise_to(150)))
    assert share_of(late, BTN, "AA") < share_of(early, UTG, "AA")


def test_unusual_hands_are_never_ruled_out() -> None:
    hand = make_hand()
    play(hand, (UTG, Action.raise_to(150)), (CO, Action.raise_to(500)))
    for opponent in estimate_ranges(build_player_view(hand)).values():
        assert np.count_nonzero(opponent.weights) == 50 * 49 // 2
        assert opponent.weights.sum() == pytest.approx(1)


def test_ace_king_can_call_a_raise() -> None:
    """뒤에 남은 세 명이 대부분 폴드하는 것을 반영하지 않으면 AK도 접어야 한다고 나온다."""
    hand = make_hand(hole={CO: "As Kd"})
    play(hand, (UTG, Action.raise_to(150)))
    values = panel(hand)
    assert values.opponents == 4
    assert values.required_equity == pytest.approx(0.4)
    assert values.random_equity < 0.4 < values.range_equity


def test_players_who_already_matched_are_assumed_to_stay() -> None:
    hand = make_hand()
    play(hand, (UTG, Action.raise_to(150)), (CO, CALL), (BTN, FOLD))
    ranges = estimate_ranges(build_player_view(hand))
    assert ranges[UTG].stay is None and ranges[CO].stay is None
    assert ranges[BB].stay is not None


# --- 플랍 이후: 플레이어 약점 사례 ---


def heads_up_flop(my_cards: str, board: str) -> HandState:
    """내가 UTG에서 레이즈하고 버튼만 콜했다. 팟 375."""
    hand = make_hand(hole={UTG: my_cards}, board=board)
    play(hand, (UTG, Action.raise_to(150)), (CO, FOLD), (BTN, CALL), (SB, FOLD), (BB, FOLD))
    return hand


def test_one_pair_loses_value_when_raised() -> None:
    called, raised = (heads_up_flop("As Kd", "Kh 8c 7d 2s 3d") for _ in range(2))
    play(called, (UTG, Action.bet(200)), (BTN, CALL))
    play(raised, (UTG, Action.bet(200)), (BTN, Action.raise_to(700)))
    assert panel(raised).range_equity < panel(called).range_equity - 0.03


def test_aces_are_behind_after_big_raise_on_four_to_a_straight() -> None:
    hand = heads_up_flop("As Ad", "Jh Tc 9d 8s 2h")
    play(hand, (UTG, Action.bet(200)), (BTN, CALL), (UTG, Action.bet(400)))
    play(hand, (BTN, Action.raise_to(1600)))
    values = panel(hand)
    assert values.required_equity is not None
    assert values.range_equity < values.required_equity < values.random_equity


def test_bigger_bet_represents_stronger_hands() -> None:
    results = []
    for size in (100, 375, 1500):
        hand = heads_up_flop("As Kd", "Kh 8c 7d 2s 3d")
        play(hand, (UTG, CHECK), (BTN, Action.bet(size)))
        results.append(panel(hand).range_equity)
    assert results == sorted(results, reverse=True)


def test_check_removes_some_strong_hands() -> None:
    checked, bet = (heads_up_flop("As Kd", "Kh 8c 7d 2s 3d") for _ in range(2))
    play(checked, (UTG, CHECK), (BTN, CHECK))
    play(bet, (UTG, CHECK), (BTN, Action.bet(200)))
    assert share_of(checked, BTN, "88", "77") < share_of(bet, BTN, "88", "77")


# --- 정보 차단과 재현성 ---


def every_nth(hands: Iterator[HandState], n: int) -> Iterator[HandState]:
    return (hand for i, hand in enumerate(hands) if i % n == 0)


def test_changing_hidden_cards_never_changes_the_panel() -> None:
    rng = Random(5)
    checked = 0
    for hand in every_nth(random_decisions(hands=150, seed=5), 2):
        changed = with_hidden_cards_changed(hand, rng)
        assert panel(changed, seed=checked, iterations=200) == panel(
            hand, seed=checked, iterations=200
        )
        checked += 1
    assert checked > 200


def test_same_seed_gives_same_panel() -> None:
    hand = heads_up_flop("As Kd", "Kh 8c 7d 2s 3d")
    assert panel(hand, seed=3) == panel(hand, seed=3)
    assert panel(hand, seed=3) != panel(hand, seed=4)


def test_shared_strength_table_is_read_only() -> None:
    with pytest.raises(ValueError):
        board_strength(parse_cards("Ks 8s 7d")).made[0] = 1


def test_every_random_situation_has_valid_panel_values() -> None:
    for i, hand in enumerate(random_decisions(hands=150, seed=6)):
        values = panel(hand, seed=i, iterations=100)
        assert 0 <= values.random_equity <= 1
        assert 0 <= values.range_equity <= 1
        assert sum(values.category_probabilities) == pytest.approx(1)
        assert len(values.category_probabilities) == 9
        assert values.opponents == len(build_player_view(hand).opponents)
