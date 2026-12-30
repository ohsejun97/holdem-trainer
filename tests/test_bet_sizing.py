"""요구사항 3번 "벳 사이즈"."""

from holdem.core.actions import Action
from holdem.core.bet_sizing import SizeOption, pot_raise_to, size_options
from holdem.engine.hand import HandState
from tests.helpers import BB, BTN, CALL, CHECK, CO, FOLD, SB, UTG, make_hand, play

TO_FLOP = [(UTG, CALL), (CO, CALL), (BTN, CALL), (SB, CALL), (BB, CHECK)]


def options(hand: HandState) -> dict[str, SizeOption]:
    assert hand.current_actor is not None
    found = size_options(
        hand.legal_actions(),
        street=hand.street,
        pot=hand.pot,
        current_bet=hand.betting.current_bet,
        my_street_bet=hand.players[hand.current_actor].street_bet,
        big_blind=hand.big_blind,
    )
    return {option.label: option for option in found}


def test_spec_example_pot_raise() -> None:
    # 팟 1,000에 상대가 500 벳 → 현재 팟은 1,500, 콜 500
    assert pot_raise_to(current_bet=500, pot=1500, call_amount=500, percent=100) == 2500


def test_preflop_open_sizes() -> None:
    found = options(make_hand())
    assert {label: o.to for label, o in found.items()} == {
        "2.5BB": 125,
        "3BB": 150,
        "4BB": 200,
        "올인": 5000,
    }


def test_preflop_uses_pot_percentages_after_a_raise() -> None:
    hand = make_hand()
    play(hand, (UTG, Action.raise_to(150)))
    found = options(hand)
    assert list(found) == ["20%", "30%", "50%", "75%", "100%", "올인"]
    assert found["100%"].to == 150 + (225 + 150)


def test_flop_sizes_and_disabled_below_minimum() -> None:
    hand = make_hand()
    play(hand, (UTG, FOLD), (CO, FOLD), (BTN, FOLD), (SB, CALL), (BB, CHECK))
    found = options(hand)  # 팟 100
    assert found["30%"].action is None
    assert found["50%"].action == Action.bet(50)
    assert found["100%"].action == Action.bet(100)


def test_size_above_stack_becomes_all_in() -> None:
    hand = make_hand(stacks=[5000, 200, 5000, 5000, 5000])
    play(hand, *TO_FLOP)  # 팟 250, SB는 150 남음
    found = options(hand)
    assert found["75%"].to == 150
    assert found["75%"].is_all_in
    assert found["50%"].to == 125
    assert not found["50%"].is_all_in


def test_all_sizes_disabled_when_raising_is_closed() -> None:
    hand = make_hand(stacks=[600, 5000, 5000, 5000, 5000])
    play(hand, (UTG, Action.raise_to(500)), (CO, FOLD), (BTN, Action.raise_to(600)))
    play(hand, (SB, FOLD), (BB, CALL))
    assert all(option.action is None for option in options(hand).values())


def test_all_in_button_is_a_call_for_short_stack() -> None:
    hand = make_hand(stacks=[5000, 5000, 5000, 5000, 200])
    play(hand, (UTG, Action.raise_to(500)))
    found = options(hand)
    assert found["올인"].action == CALL
    assert found["올인"].to == 200
    assert found["20%"].action is None


def test_every_enabled_button_is_legal() -> None:
    hand = make_hand(stacks=[900, 1500, 5000, 333, 5000])
    play(hand, (UTG, Action.raise_to(333)))
    legal = hand.legal_actions()
    actions = [option.action for option in options(hand).values() if option.action]
    assert actions
    assert all(legal.allows(action) for action in actions)
