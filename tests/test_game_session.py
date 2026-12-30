"""여러 핸드 진행: 버튼, 리바이, 사람의 차례, 보이는 정보."""

from collections.abc import Sequence

import numpy as np
import pytest

from holdem.analysis.panel import compute_panel
from holdem.bots.base import Bot
from holdem.bots.profiles import BotKind, create_bot
from holdem.core.actions import Action, ActionTaken
from holdem.engine.betting import IllegalActionError
from holdem.engine.events import Event, HandEnded, HandStarted, HoleCardsDealt
from holdem.session.game import GameSession, SessionConfig
from holdem.session.records import HandRecord, PanelSnapshot
from holdem.view.player_view import PlayerView
from tests.helpers import CALL, CHECK, FOLD, events_of

HUMAN = 0


class MemoryRecorder:
    def __init__(self) -> None:
        self.records: list[HandRecord] = []

    def save_hand(self, record: HandRecord) -> None:
        self.records.append(record)


class ShoveBot(Bot):
    """항상 올인하거나 콜한다. 파산을 빨리 만들기 위한 봇."""

    name, version = "올인봇", "test"

    def decide(self, view: PlayerView, rng: np.random.Generator) -> Action:
        return view.legal.all_in_action() or CALL


def new_session(
    recorder: MemoryRecorder | None = None, seed: int = 11, bots: Sequence[Bot] | None = None
) -> GameSession:
    bots = bots or [create_bot(kind) for kind in BotKind]
    return GameSession([None, *bots], seed, recorder=recorder)


def human_action(view: PlayerView, rng: np.random.Generator) -> Action:
    legal = view.legal
    if legal.can_raise and rng.random() < 0.2:
        return legal.raise_action(legal.min_raise_to)
    if legal.can_check:
        return CHECK
    return CALL if rng.random() < 0.5 else FOLD


def play_hand(session: GameSession, rng: np.random.Generator) -> list[Event]:
    events = session.start_hand()
    while session.current_actor is not None:
        if session.is_human_turn:
            events += session.submit(human_action(session.human_view(), rng))
        else:
            events += session.play_bot()
    return events


def test_button_moves_one_seat_every_hand() -> None:
    session, rng = new_session(), np.random.default_rng(0)
    buttons = [events_of(play_hand(session, rng), HandStarted)[0].button for _ in range(7)]
    assert buttons == [0, 1, 2, 3, 4, 0, 1]


def test_stacks_carry_over_between_hands() -> None:
    session, rng = new_session(), np.random.default_rng(0)
    for _ in range(20):
        ended = events_of(play_hand(session, rng), HandEnded)[0]
        assert session.stacks == list(ended.stacks)
        started = events_of(session.start_hand(), HandStarted)[0]
        expected = [stack or 5000 for stack in ended.stacks]
        assert list(started.stacks) == expected
        while session.current_actor is not None:
            if session.is_human_turn:
                session.submit(human_action(session.human_view(), rng))
            else:
                session.play_bot()


def test_only_busted_players_rebuy_and_amounts_are_recorded() -> None:
    recorder = MemoryRecorder()
    session = new_session(recorder, bots=[ShoveBot() for _ in range(4)])
    for _ in range(30):
        before = list(session.stacks)
        session.start_hand()
        assert session.rebuys == tuple(5000 if stack == 0 else 0 for stack in before)
        while session.current_actor is not None:
            if session.is_human_turn:
                session.submit(FOLD if session.human_view().legal.can_fold else CHECK)
            else:
                session.play_bot()
        assert sum(session.stacks) == 25_000 + sum(session.total_rebuys)
    assert sum(session.total_rebuys) > 0
    recorded = [sum(r.players[seat].rebuy for r in recorder.records) for seat in range(5)]
    assert recorded == session.total_rebuys


def test_reset_mode_starts_every_hand_with_the_same_stack() -> None:
    bots = [ShoveBot() for _ in range(5)]
    session = GameSession(bots, 1, SessionConfig(reset_stacks=True))
    for _ in range(5):
        assert events_of(session.start_hand(), HandStarted)[0].stacks == (5000,) * 5
        while session.current_actor is not None:
            session.play_bot()
    assert session.total_rebuys == [0] * 5


def test_human_only_receives_visible_events() -> None:
    session, rng = new_session(), np.random.default_rng(0)
    for _ in range(20):
        dealt = events_of(play_hand(session, rng), HoleCardsDealt)
        assert [event.seat for event in dealt] == [HUMAN]


def test_turn_order_is_enforced() -> None:
    session = new_session()
    with pytest.raises(ValueError):
        session.play_bot()
    session.start_hand()
    with pytest.raises(ValueError):
        session.start_hand()
    while not session.is_human_turn:
        session.play_bot()
    with pytest.raises(ValueError):
        session.play_bot()
    decisions_before = session.human_view()
    with pytest.raises(IllegalActionError):
        session.submit(Action.raise_to(10**6))
    assert session.human_view() == decisions_before


def test_human_decisions_are_recorded_with_panel() -> None:
    recorder = MemoryRecorder()
    session, rng = new_session(recorder), np.random.default_rng(0)
    for _ in range(10):
        play_hand(session, rng)
    decisions = [d for r in recorder.records for d in r.decisions]
    assert any(d.action.seat == HUMAN for d in decisions)
    for decision in decisions:
        assert (decision.panel is not None) == (decision.action.seat == HUMAN)


def test_panel_value_is_the_same_whether_or_not_it_finished_in_time() -> None:
    """패널이 다 계산되기 전에 액션해도, 나중에 계산해 남기는 값이 화면에 나왔을 값과 같다."""
    recorders = MemoryRecorder(), MemoryRecorder()
    for recorder, waited in zip(recorders, (True, False), strict=True):
        session = new_session(recorder)
        session.start_hand()
        while session.current_actor is not None:
            if session.is_human_turn:
                view = session.human_view()
                values = compute_panel(view, session.panel_rng())
                panel = PanelSnapshot(values, was_visible=True) if waited else None
                session.submit(CHECK if view.legal.can_check else CALL, panel)
            else:
                session.play_bot()
    seen, late = ([d.panel for d in r.records[0].decisions if d.panel] for r in recorders)
    assert seen
    assert [p.values for p in seen] == [p.values for p in late]
    assert {p.was_visible for p in seen} == {True}
    assert {p.was_visible for p in late} == {False}


def test_same_seed_and_human_actions_repeat_the_session() -> None:
    def run() -> list[Event]:
        session, rng = new_session(seed=99), np.random.default_rng(5)
        return [event for _ in range(15) for event in play_hand(session, rng)]

    assert run() == run()


def test_tilt_state_is_recorded_for_each_action() -> None:
    recorder = MemoryRecorder()
    bots = [create_bot(BotKind.MANIAC) for _ in range(5)]
    session = GameSession(bots, 3, recorder=recorder)
    for _ in range(80):
        session.start_hand()
        tilted = [bot.is_tilted for bot in bots]
        while session.current_actor is not None:
            session.play_bot()
        for decision in recorder.records[-1].decisions:
            assert decision.is_tilted == tilted[decision.action.seat]
    assert any(d.is_tilted for r in recorder.records for d in r.decisions)


def test_only_one_human_can_sit() -> None:
    with pytest.raises(ValueError):
        GameSession([None, None, create_bot(BotKind.SOLID)], 1)


def test_actions_in_record_match_events() -> None:
    recorder = MemoryRecorder()
    session, rng = new_session(recorder), np.random.default_rng(1)
    events = play_hand(session, rng)
    assert [d.action for d in recorder.records[0].decisions] == events_of(events, ActionTaken)


def test_shuffled_bots_change_seats_but_chips_stay() -> None:
    recorder, rng = MemoryRecorder(), np.random.default_rng(1)
    players = [None, *(create_bot(kind) for kind in BotKind)]
    session = GameSession(players, 11, SessionConfig(shuffle_bots=True), recorder=recorder)
    seated: list[list[str]] = []
    for _ in range(120):
        before = list(session.stacks)
        play_hand(session, rng)
        record = recorder.records[-1]
        assert record.players[HUMAN].bot is None
        assert [p.starting_stack - p.rebuy for p in record.players] == before
        seated.append([p.bot.name for p in record.players if p.bot])
    names = {kind.value for kind in BotKind}
    assert all(set(order) == names for order in seated)
    for place in range(4):  # 어느 자리든 네 성향이 고르게 앉는다
        counts = [sum(order[place] == name for order in seated) for name in names]
        assert min(counts) >= 15
