"""PlayerView의 내용과 정보 차단."""

from collections.abc import Iterator
from dataclasses import FrozenInstanceError, fields, is_dataclass
from enum import Enum
from random import Random
from types import NoneType
from typing import Any

import pytest

from holdem.core.actions import Action, ActionTaken, Street
from holdem.core.cards import Card, parse_cards
from holdem.core.positions import Position, position_of
from holdem.engine.deck import Deck
from holdem.engine.hand import HandState
from holdem.session.view_builder import build_player_view
from holdem.view.player_view import PlayerView, SeatStatus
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
    random_action,
    with_hidden_cards_changed,
)


def leaves(value: Any) -> Iterator[Any]:
    """view 안에 들어 있는 모든 값을 끝까지 펼친다."""
    if is_dataclass(value) and not isinstance(value, type):
        for field in fields(value):
            yield from leaves(getattr(value, field.name))
    elif isinstance(value, tuple):
        for item in value:
            yield from leaves(item)
    else:
        yield value


def random_decisions(hands: int, seed: int) -> Iterator[HandState]:
    """무작위 핸드의 모든 결정 지점."""
    rng = Random(seed)
    for _ in range(hands):
        stacks = [rng.choice([rng.randint(1, 500), 5000]) for _ in range(5)]
        hand = HandState(stacks, rng.randrange(5), Deck.shuffled(rng))
        while not hand.is_complete:
            yield hand
            hand.apply(random_action(hand, rng))


def test_view_shows_my_information() -> None:
    hand = make_hand(hole={CO: "As Kd"})
    play(hand, (UTG, Action.raise_to(150)))
    view = build_player_view(hand)
    assert (view.my_seat, view.position) == (CO, Position.CO)
    assert view.hole_cards == parse_cards("As Kd")
    assert (view.street, view.board) == (Street.PREFLOP, ())
    assert (view.pot, view.contestable_pot, view.current_bet, view.to_call) == (225, 225, 150, 150)
    assert [(a.seat, a.street_bet) for a in view.actions] == [(UTG, 150)]
    assert view.legal == hand.legal_actions()


def test_view_tracks_opponents() -> None:
    hand = make_hand(stacks=[5000, 5000, 5000, 150, 5000])
    play(hand, (UTG, Action.raise_to(150)), (CO, FOLD))
    view = build_player_view(hand)
    assert view.seats[UTG].status == SeatStatus.ALL_IN
    assert view.seats[CO].status == SeatStatus.FOLDED
    assert [s.seat for s in view.opponents] == [SB, BB, UTG]


@pytest.mark.parametrize("button", range(5))
def test_positions_rotate_with_button(button: int) -> None:
    names = [position_of((button + i) % 5, button, 5) for i in range(5)]
    assert names == [Position.BTN, Position.SB, Position.BB, Position.UTG, Position.CO]


# --- 팟 오즈 ---


def test_required_equity_without_side_pot() -> None:
    hand = make_hand()
    play(hand, (UTG, CALL), (CO, FOLD), (BTN, FOLD), (SB, CALL), (BB, CHECK))
    play(hand, (SB, Action.bet(150)))
    view = build_player_view(hand)  # 팟 300에 150 콜
    assert view.required_equity == pytest.approx(150 / 450)


def test_required_equity_is_none_when_checking_is_free() -> None:
    hand = make_hand()
    play(hand, (UTG, CALL), (CO, FOLD), (BTN, FOLD), (SB, CALL))
    assert build_player_view(hand).required_equity is None


def test_required_equity_when_bet_is_larger_than_my_stack() -> None:
    """200칩으로 1,000 벳을 콜하면 200끼리만 겨룬다. 800은 상대가 돌려받는다."""
    hand = make_hand(stacks=[5000, 5000, 5000, 5000, 200])
    play(hand, (UTG, Action.raise_to(1000)))
    view = build_player_view(hand)
    assert (view.pot, view.to_call) == (1075, 200)
    assert view.contestable_pot == 200 + 25 + 50
    assert view.required_equity == pytest.approx(200 / 475)


def test_required_equity_excludes_side_pot_i_cannot_win() -> None:
    """600칩인 내 앞에서 두 명이 2,000씩 냈다. 나는 각자 600까지만 딸 수 있다."""
    hand = make_hand(stacks=[600, 5000, 5000, 5000, 5000])
    play(hand, (UTG, Action.raise_to(2000)), (CO, CALL))
    view = build_player_view(hand)
    assert view.pot == 4075
    assert view.contestable_pot == 600 + 600 + 75
    # 전체 팟으로 계산하면 600 / 4675 = 13%로 잘못 나온다
    assert view.required_equity == pytest.approx(600 / 1875)  # 32%


def test_required_equity_includes_side_pot_when_i_cover_it() -> None:
    hand = make_hand(stacks=[5000, 5000, 5000, 300, 1000])
    play(hand, (UTG, Action.raise_to(300)), (CO, Action.raise_to(1000)))
    view = build_player_view(hand)
    assert view.contestable_pot == view.pot == 1375
    assert view.required_equity == pytest.approx(1000 / 2375)


def test_contestable_pot_counts_chips_from_earlier_streets() -> None:
    hand = make_hand(stacks=[5000, 5000, 500, 5000, 5000])
    play(hand, (UTG, Action.raise_to(200)), (CO, FOLD), (BTN, FOLD), (SB, FOLD), (BB, CALL))
    play(hand, (BB, CHECK), (UTG, Action.bet(1000)))
    view = build_player_view(hand)
    assert view.to_call == 300
    assert view.contestable_pot == 200 + 25 + 500


# --- 정보 차단 ---


def test_view_contains_only_plain_public_values() -> None:
    """전체 상태로 돌아갈 수 있는 객체가 섞여 들어가지 않는다."""
    for hand in random_decisions(hands=50, seed=1):
        for value in leaves(build_player_view(hand)):
            assert type(value) in (int, bool, Card, NoneType) or isinstance(value, Enum), value


def test_view_contains_no_card_except_mine_and_the_board() -> None:
    for hand in random_decisions(hands=200, seed=2):
        assert hand.current_actor is not None
        cards = {v for v in leaves(build_player_view(hand)) if isinstance(v, Card)}
        assert cards == {*hand.players[hand.current_actor].hole_cards, *hand.board}


def test_view_is_read_only() -> None:
    view = build_player_view(make_hand())
    with pytest.raises(FrozenInstanceError):
        view.pot = 0  # type: ignore[misc]


def test_old_view_does_not_change_when_hand_continues() -> None:
    hand = make_hand()
    view = build_player_view(hand)
    before = repr(view)
    play(hand, (UTG, Action.raise_to(150)), (CO, CALL))
    assert repr(view) == before


def test_view_has_no_seed_or_hand_number() -> None:
    names = {field.name for cls in (PlayerView, ActionTaken) for field in fields(cls)}
    assert not [n for n in names if "seed" in n or "number" in n or "deck" in n or "rng" in n]


def test_changing_hidden_cards_never_changes_the_view() -> None:
    """모든 결정 지점에서 남의 패, 앞으로 깔릴 보드, 남은 덱을 바꿔도 같은 View가 나온다."""
    rng = Random(3)
    checked = really_changed = 0
    for hand in random_decisions(hands=300, seed=3):
        changed = with_hidden_cards_changed(hand, rng)
        assert build_player_view(changed) == build_player_view(hand)
        checked += 1
        really_changed += [p.hole_cards for p in changed.players] != [
            p.hole_cards for p in hand.players
        ]
    assert checked > 1_000
    assert really_changed > checked * 0.99  # 실제로 패가 바뀐 비교였는지 확인


def test_finished_hand_has_no_view() -> None:
    hand = make_hand()
    play(hand, (UTG, FOLD), (CO, FOLD), (BTN, FOLD), (SB, FOLD))
    with pytest.raises(ValueError):
        build_player_view(hand)
