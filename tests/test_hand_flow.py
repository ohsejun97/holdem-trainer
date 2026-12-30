"""요구사항 3번 "진행" 규칙."""

from random import Random

import pytest

from holdem.core.actions import Action, ActionType, Street
from holdem.core.cards import parse_cards
from holdem.engine.betting import IllegalActionError
from holdem.engine.deck import Deck
from holdem.engine.events import (
    BlindPosted,
    BoardDealt,
    HandsRevealed,
    HoleCardsDealt,
    UncalledBetReturned,
    is_visible_to,
)
from holdem.engine.hand import HandState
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

LIMP_AROUND = [(UTG, CALL), (CO, CALL), (BTN, CALL), (SB, CALL), (BB, CHECK)]
CHECK_AROUND = [(SB, CHECK), (BB, CHECK), (UTG, CHECK), (CO, CHECK), (BTN, CHECK)]


def test_blinds_and_first_actor() -> None:
    hand = make_hand()
    blinds = events_of(hand.events, BlindPosted)
    assert [(b.seat, b.amount) for b in blinds] == [(SB, 25), (BB, 50)]
    assert hand.pot == 75
    assert hand.current_actor == UTG


@pytest.mark.parametrize("button", range(5))
def test_seats_follow_the_button(button: int) -> None:
    hand = make_hand(button=button)
    blinds = events_of(hand.events, BlindPosted)
    assert [b.seat for b in blinds] == [(button + 1) % 5, (button + 2) % 5]
    assert hand.current_actor == (button + 3) % 5


def test_full_hand_visits_every_street_in_order() -> None:
    weak = {SB: "4h 5h", CO: "4s 6h", BTN: "5c 6d"}
    hand = make_hand(hole={UTG: "As Ad", BB: "Kc Kd", **weak}, board="2c 7d 9h Js 3c")
    play(hand, *LIMP_AROUND, *CHECK_AROUND * 3)

    dealt = events_of(hand.events, BoardDealt)
    assert [d.street for d in dealt] == [Street.FLOP, Street.TURN, Street.RIVER]
    assert [len(d.cards) for d in dealt] == [3, 1, 1]
    assert hand.is_complete
    assert pots_of(hand) == [(250, {UTG: 250})]


def test_postflop_starts_left_of_button_among_remaining_players() -> None:
    hand = make_hand()
    play(hand, (UTG, CALL), (CO, FOLD), (BTN, CALL), (SB, FOLD), (BB, CHECK))
    assert len(hand.board) == 3
    assert hand.current_actor == BB
    play(hand, (BB, CHECK), (UTG, CHECK), (BTN, CHECK))
    assert len(hand.board) == 4


def test_big_blind_can_check_or_raise_when_nobody_raised() -> None:
    hand = make_hand()
    play(hand, *LIMP_AROUND[:4])
    legal = hand.legal_actions()
    assert hand.current_actor == BB
    assert legal.can_check
    assert legal.raise_type == ActionType.RAISE
    play(hand, (BB, Action.raise_to(200)))
    assert hand.current_actor == UTG


def test_everyone_folds_ends_hand_without_showing_cards() -> None:
    hand = make_hand()
    play(hand, (UTG, Action.raise_to(150)), (CO, FOLD), (BTN, FOLD), (SB, FOLD), (BB, FOLD))
    assert hand.is_complete
    assert not events_of(hand.events, HandsRevealed)
    assert not events_of(hand.events, BoardDealt)
    assert stacks_of(hand) == [5000, 4975, 4950, 5075, 5000]


def test_walk_gives_big_blind_the_small_blind() -> None:
    hand = make_hand()
    play(hand, (UTG, FOLD), (CO, FOLD), (BTN, FOLD), (SB, FOLD))
    assert stacks_of(hand) == [5000, 4975, 5025, 5000, 5000]


def test_showdown_reveals_only_remaining_hands() -> None:
    hand = make_hand(hole={BB: "As Ad", UTG: "Kc Kd"}, board="2c 7d 9h Js 3c")
    play(hand, (UTG, CALL), (CO, FOLD), (BTN, FOLD), (SB, FOLD), (BB, CHECK))
    play(hand, *[(BB, CHECK), (UTG, CHECK)] * 3)
    (revealed,) = events_of(hand.events, HandsRevealed)
    assert dict(revealed.hands) == {BB: parse_cards("As Ad"), UTG: parse_cards("Kc Kd")}


def test_all_in_reveals_hands_before_remaining_board() -> None:
    hand = make_hand()
    play(hand, (UTG, Action.raise_to(5000)), (CO, FOLD), (BTN, CALL), (SB, FOLD), (BB, FOLD))
    kinds = [type(e) for e in hand.events if isinstance(e, HandsRevealed | BoardDealt)]
    assert kinds == [HandsRevealed, BoardDealt, BoardDealt, BoardDealt]
    assert hand.is_complete


def test_no_more_betting_when_only_one_player_has_chips() -> None:
    hand = make_hand(stacks=[5000, 5000, 5000, 300, 5000])
    play(hand, (UTG, Action.raise_to(300)), (CO, CALL), (BTN, FOLD), (SB, FOLD), (BB, FOLD))
    assert hand.is_complete


def test_two_players_button_posts_small_blind_and_acts_last_after_flop() -> None:
    hand = make_hand(stacks=[5000, 5000], button=0)
    assert [b.seat for b in events_of(hand.events, BlindPosted)] == [0, 1]
    play(hand, (0, CALL), (1, CHECK))
    assert hand.current_actor == 1


def test_hole_card_event_is_visible_only_to_its_owner() -> None:
    hand = make_hand()
    dealt = events_of(hand.events, HoleCardsDealt)
    assert len(dealt) == 5
    for event in hand.events:
        viewers = [seat for seat in range(5) if is_visible_to(event, seat)]
        assert viewers == ([event.seat] if isinstance(event, HoleCardsDealt) else list(range(5)))


def test_finished_hand_rejects_actions() -> None:
    hand = make_hand()
    play(hand, (UTG, FOLD), (CO, FOLD), (BTN, FOLD), (SB, FOLD))
    with pytest.raises(IllegalActionError):
        hand.apply(CHECK)


def test_player_without_chips_cannot_start() -> None:
    with pytest.raises(ValueError):
        make_hand(stacks=[5000, 0, 5000, 5000, 5000])


def test_same_deck_and_actions_replay_identically() -> None:
    def run() -> HandState:
        hand = HandState([5000] * 5, 0, Deck.shuffled(Random(7)))
        play(hand, *LIMP_AROUND, (SB, Action.bet(125)), (BB, FOLD), (UTG, CALL), (CO, FOLD))
        play(hand, (BTN, FOLD), (SB, CHECK), (UTG, Action.bet(300)), (SB, CALL))
        play(hand, (SB, CHECK), (UTG, CHECK))
        return hand

    assert run().events == run().events


@pytest.mark.parametrize("bad", ["duplicate", "short"])
def test_deck_must_be_complete(bad: str) -> None:
    order = list(Deck.shuffled(Random(1)).order)
    order = [order[0], *order[:-1]] if bad == "duplicate" else order[:-1]
    with pytest.raises(ValueError):
        Deck(order)


def test_uncalled_river_bet_is_returned() -> None:
    hand = make_hand()
    play(hand, (UTG, CALL), (CO, FOLD), (BTN, FOLD), (SB, FOLD), (BB, CHECK))
    play(hand, (BB, Action.bet(1000)), (UTG, FOLD))
    assert events_of(hand.events, UncalledBetReturned) == [UncalledBetReturned(BB, 1000)]
    assert pots_of(hand) == [(125, {BB: 125})]
