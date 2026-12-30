"""메인팟/사이드팟, 초과 벳 반환, 무승부 분배."""

from holdem.core.actions import Action
from holdem.engine.events import UncalledBetReturned
from holdem.engine.pots import Pot, build_pots, split_pot, uncalled_bet
from tests.helpers import (
    BB,
    BTN,
    CALL,
    CHECK,
    CO,
    FOLD,
    SB,
    UTG,
    events_of,
    make_hand,
    play,
    pots_of,
    stacks_of,
)

BOARD = "2c 7d 9h Js 3c"


def test_three_different_all_ins_make_main_and_side_pots() -> None:
    hand = make_hand(
        stacks=[3000, 5000, 5000, 500, 1000],
        hole={UTG: "As Ad", CO: "Ks Kd", BTN: "Qs Qd"},
        board=BOARD,
    )
    play(hand, (UTG, Action.raise_to(500)), (CO, Action.raise_to(1000)))
    play(hand, (BTN, Action.raise_to(3000)), (SB, FOLD), (BB, FOLD))
    assert events_of(hand.events, UncalledBetReturned) == [UncalledBetReturned(BTN, 2000)]
    assert pots_of(hand) == [(1575, {UTG: 1575}), (1000, {CO: 1000})]
    assert stacks_of(hand) == [2000, 4975, 4950, 1575, 1000]


def test_short_stack_cannot_win_more_than_it_matched() -> None:
    hand = make_hand(
        stacks=[5000, 5000, 5000, 400, 5000],
        hole={UTG: "As Ad", CO: "Ks Kd", BTN: "4h 5h"},
        board=BOARD,
    )
    play(hand, (UTG, Action.raise_to(400)), (CO, CALL), (BTN, CALL), (SB, FOLD), (BB, FOLD))
    play(hand, (CO, Action.bet(1000)), (BTN, CALL), (CO, CHECK), (BTN, CHECK))
    play(hand, (CO, CHECK), (BTN, CHECK))
    assert pots_of(hand) == [(1275, {UTG: 1275}), (2000, {CO: 2000})]


def test_folded_chips_stay_in_the_pot() -> None:
    assert build_pots({0: 100, 1: 100, 2: 60}, live=[0, 1]) == [Pot(260, (0, 1))]


def test_folded_chips_are_spread_over_side_pots() -> None:
    assert build_pots({0: 100, 1: 300, 2: 300, 3: 200}, live=[0, 1, 2]) == [
        Pot(400, (0, 1, 2)),
        Pot(500, (1, 2)),
    ]


def test_uncalled_bet_is_only_the_unmatched_part() -> None:
    assert uncalled_bet({0: 300, 1: 1000, 2: 50}) == (1, 700)
    assert uncalled_bet({0: 300, 1: 300}) is None


def test_tie_splits_evenly() -> None:
    hand = make_hand(hole={UTG: "As Kd", BB: "Ad Ks", SB: "4h 5h"}, board=BOARD)
    play(hand, (UTG, Action.raise_to(200)), (CO, FOLD), (BTN, FOLD), (SB, CALL), (BB, CALL))
    play(hand, *[(SB, CHECK), (BB, CHECK), (UTG, CHECK)] * 3)
    assert pots_of(hand) == [(600, {BB: 300, UTG: 300})]


def test_odd_chip_goes_to_winner_closest_to_buttons_left() -> None:
    hand = make_hand(
        stacks=[5000, 5000, 5000, 101, 5000], hole={UTG: "As Kd", BB: "Ad Ks"}, board=BOARD
    )
    play(hand, (UTG, Action.raise_to(101)), (CO, FOLD), (BTN, FOLD), (SB, FOLD), (BB, CALL))
    assert pots_of(hand) == [(227, {BB: 114, UTG: 113})]


def test_several_odd_chips_are_given_one_each() -> None:
    pot = Pot(101, (0, 2, 4))
    assert split_pot(pot, {0: 9, 2: 9, 4: 9}, odd_chip_order=[3, 4, 0, 1, 2]) == {
        4: 34,
        0: 34,
        2: 33,
    }
