"""요구사항 3번 "액션"과 "노리밋 세부 규칙"."""

import pytest

from holdem.core.actions import Action, ActionType, Street
from holdem.engine.betting import IllegalActionError
from tests.helpers import BB, BTN, CALL, CHECK, CO, FOLD, SB, UTG, make_hand, play, stacks_of

TO_FLOP = [(UTG, CALL), (CO, CALL), (BTN, CALL), (SB, CALL), (BB, CHECK)]


def test_actions_without_a_bet_are_check_bet_all_in() -> None:
    hand = make_hand()
    play(hand, *TO_FLOP)
    legal = hand.legal_actions()
    assert (legal.can_check, legal.can_fold, legal.can_call) == (True, False, False)
    assert legal.raise_type == ActionType.BET
    assert legal.all_in_action() == Action.bet(4950)


def test_actions_facing_a_bet_are_fold_call_raise_all_in() -> None:
    hand = make_hand()
    play(hand, *TO_FLOP, (SB, Action.bet(100)))
    legal = hand.legal_actions()
    assert (legal.can_check, legal.can_fold, legal.can_call) == (False, True, True)
    assert legal.to_call == 100
    assert legal.raise_type == ActionType.RAISE
    assert legal.all_in_action() == Action.raise_to(4950)


def test_minimum_bet_is_one_big_blind() -> None:
    hand = make_hand()
    play(hand, *TO_FLOP)
    assert hand.legal_actions().min_raise_to == 50
    with pytest.raises(IllegalActionError):
        hand.apply(Action.bet(49))


def test_first_preflop_raise_is_at_least_two_big_blinds() -> None:
    assert make_hand().legal_actions().min_raise_to == 100


def test_minimum_raise_equals_previous_raise_size() -> None:
    hand = make_hand()
    play(hand, (UTG, Action.raise_to(150)))  # 100만큼 올림
    assert hand.legal_actions().min_raise_to == 250
    play(hand, (CO, Action.raise_to(500)))  # 350만큼 올림
    assert hand.legal_actions().min_raise_to == 850


def test_minimum_raise_resets_on_next_street() -> None:
    hand = make_hand()
    play(hand, (UTG, Action.raise_to(500)), (CO, CALL), (BTN, FOLD), (SB, FOLD), (BB, FOLD))
    assert hand.street == Street.FLOP
    assert hand.legal_actions().min_raise_to == 50


def test_illegal_action_changes_nothing() -> None:
    hand = make_hand()
    before = (stacks_of(hand), hand.pot, hand.current_actor, len(hand.events))
    for action in [CHECK, Action.bet(200), Action.raise_to(99), Action.raise_to(5001)]:
        with pytest.raises(IllegalActionError):
            hand.apply(action)
    assert (stacks_of(hand), hand.pot, hand.current_actor, len(hand.events)) == before


def test_short_stack_can_call_all_in() -> None:
    hand = make_hand(stacks=[5000, 5000, 5000, 5000, 200])
    play(hand, (UTG, Action.raise_to(500)))
    legal = hand.legal_actions()
    assert legal.to_call == 200  # 500이 아니라 실제로 낼 수 있는 금액
    assert legal.call_is_all_in
    assert not legal.can_raise
    assert legal.all_in_action() == CALL
    play(hand, (CO, CALL))
    assert hand.players[CO].is_all_in


def test_short_all_in_raise_is_allowed_below_minimum() -> None:
    hand = make_hand(stacks=[5000, 5000, 5000, 5000, 600])
    play(hand, (UTG, Action.raise_to(500)))
    legal = hand.legal_actions()
    assert (legal.min_raise_to, legal.max_raise_to) == (600, 600)
    play(hand, (CO, Action.raise_to(600)))
    # 정식 레이즈 폭은 450 그대로이므로 다음 최소 레이즈는 600 + 450
    assert hand.legal_actions().min_raise_to == 1050


def test_short_all_in_does_not_reopen_raising() -> None:
    hand = make_hand(stacks=[600, 5000, 5000, 5000, 5000])
    play(hand, (UTG, Action.raise_to(500)), (CO, CALL), (BTN, Action.raise_to(600)))
    assert hand.legal_actions().can_raise  # SB는 아직 액션하지 않았다
    play(hand, (SB, FOLD), (BB, FOLD))
    legal = hand.legal_actions()
    assert hand.current_actor == UTG
    assert (legal.to_call, legal.can_fold, legal.can_raise) == (100, True, False)
    assert legal.all_in_action() is None
    with pytest.raises(IllegalActionError):
        hand.apply(Action.raise_to(2000))


@pytest.mark.parametrize(
    ("second_all_in", "reopened"),
    [
        pytest.param(949, False, id="합계 449는 부족"),
        pytest.param(950, True, id="합계 450은 정확히 최소 폭이라 허용"),
        pytest.param(951, True, id="합계 451은 허용"),
    ],
)
def test_accumulated_short_all_ins_reopen_at_minimum_raise(
    second_all_in: int, reopened: bool
) -> None:
    """500으로 레이즈(폭 450)한 뒤 짧은 올인이 두 번 이어진다."""
    hand = make_hand(stacks=[700, second_all_in, 5000, 5000, 5000])
    play(hand, (UTG, Action.raise_to(500)), (CO, FOLD), (BTN, Action.raise_to(700)))
    play(hand, (SB, Action.raise_to(second_all_in)), (BB, CALL))
    assert hand.current_actor == UTG
    assert hand.legal_actions().can_raise is reopened


def test_reopening_is_judged_per_player() -> None:
    """같은 올인이라도 언제 마지막으로 액션했는지에 따라 권한이 다르다."""
    hand = make_hand(stacks=[700, 1000, 5000, 5000, 5000])
    play(hand, (UTG, Action.raise_to(500)), (CO, FOLD), (BTN, Action.raise_to(700)))
    play(hand, (SB, Action.raise_to(1000)), (BB, CALL))
    assert hand.legal_actions().can_raise  # UTG: 500 → 1000
    play(hand, (UTG, Action.raise_to(1450)))
    assert hand.current_actor == BB
    assert hand.legal_actions().can_raise  # 정식 레이즈가 나왔다


def test_short_all_in_bet_does_not_let_checkers_raise() -> None:
    hand = make_hand(stacks=[5000, 5000, 80, 5000, 5000])
    play(hand, *TO_FLOP, (SB, CHECK), (BB, Action.bet(30)))
    assert hand.legal_actions().min_raise_to == 80
    play(hand, (UTG, CALL), (CO, FOLD), (BTN, FOLD))
    assert hand.current_actor == SB
    assert (hand.legal_actions().to_call, hand.legal_actions().can_raise) == (30, False)


def test_cannot_raise_when_every_opponent_is_all_in() -> None:
    hand = make_hand(stacks=[5000, 5000, 5000, 1000, 5000])
    play(hand, (UTG, Action.raise_to(1000)), (CO, FOLD), (BTN, FOLD), (SB, FOLD))
    legal = hand.legal_actions()
    assert (legal.to_call, legal.can_raise) == (950, False)


def test_short_big_blind_still_sets_the_full_call_amount() -> None:
    hand = make_hand(stacks=[5000, 5000, 30, 5000, 5000])
    assert hand.legal_actions().to_call == 50


def test_last_player_only_matches_what_short_big_blind_put_in() -> None:
    hand = make_hand(stacks=[5000, 5000, 30, 5000, 5000])
    play(hand, (UTG, FOLD), (CO, FOLD), (BTN, FOLD))
    assert hand.current_actor == SB
    assert hand.legal_actions().to_call == 5


def test_blind_shorter_than_small_blind_needs_no_decision() -> None:
    hand = make_hand(stacks=[5000, 5000, 20, 5000, 5000])
    play(hand, (UTG, FOLD), (CO, FOLD), (BTN, FOLD))
    assert hand.is_complete  # SB는 이미 20보다 많이 냈으므로 바로 쇼다운
