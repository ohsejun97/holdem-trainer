"""화면 테스트. 창 없이(offscreen) 실제 위젯을 만들어 누른다."""

import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QWidget

from holdem.analysis.panel import PanelValues, compute_panel
from holdem.bots.profiles import BotKind, create_bot
from holdem.core.actions import Action
from holdem.core.hand_rank import CATEGORY_NAMES
from holdem.core.positions import Position
from holdem.engine.events import HandsRevealed
from holdem.session.game import GameSession
from holdem.session.narration import STREET_NAMES
from holdem.session.view_builder import build_player_view
from holdem.storage.database import HandStore
from holdem.storage.replay import replay
from holdem.ui import controller as controller_module
from holdem.ui.action_bar import ActionBar
from holdem.ui.app import build_window
from holdem.ui.controller import THINKING_SECONDS, GameController, Speed
from holdem.ui.glossary import GLOSSARY, term_at
from holdem.ui.main_window import MainWindow
from holdem.ui.table_state import TableState
from holdem.view.player_view import PlayerView
from tests.helpers import BB, BTN, CALL, CHECK, CO, FOLD, SB, UTG, make_hand, play
from tests.test_game_session import human_action


@pytest.fixture(scope="session")
def app() -> QApplication:
    existing = QApplication.instance()
    return existing if isinstance(existing, QApplication) else QApplication([])


@pytest.fixture
def bar(app: QApplication) -> ActionBar:
    return ActionBar()


@pytest.fixture
def window(app: QApplication, tmp_path: Path) -> Iterator[MainWindow]:
    with HandStore(tmp_path / "ui.db") as store:
        opened = build_window(store, 5, Speed.INSTANT)
        yield opened
        opened.controller.close()


def wait_until(app: QApplication, done: Callable[[], bool], seconds: float = 20) -> None:
    deadline = time.monotonic() + seconds
    while not done():
        assert time.monotonic() < deadline, "시간 안에 끝나지 않았다"
        app.processEvents()
        time.sleep(0.001)


def chosen(bar: ActionBar) -> list[Action]:
    actions: list[Action] = []
    bar.action_chosen.connect(actions.append)
    return actions


# --- 이벤트로 만드는 화면 상태 ---


def test_table_state_follows_the_real_table() -> None:
    """이벤트만으로 만든 화면이 실제 스택, 팟, 보드와 늘 같다."""
    session = GameSession([None, *(create_bot(k) for k in BotKind)], 77)
    table, rng = TableState(["나", *(k.value for k in BotKind)]), np.random.default_rng(3)
    turns = 0
    for _ in range(60):
        revealed: set[int] = {0}
        events = session.start_hand()
        while True:
            for event in events:
                table.apply(event)
                if isinstance(event, HandsRevealed):
                    revealed |= {seat for seat, _ in event.hands}
            shown = {i for i, seat in enumerate(table.seats) if seat.cards}
            assert shown == revealed  # 공개되지 않은 패는 화면 상태에 아예 없다
            if session.current_actor is None:
                break
            if session.is_human_turn:
                view = session.human_view()
                turns += 1
                assert table.pot == view.pot
                assert table.board == view.board
                assert [s.stack for s in table.seats] == [s.stack for s in view.seats]
                assert [s.street_bet for s in table.seats] == [s.street_bet for s in view.seats]
                assert [s.position for s in table.seats] == [s.position for s in view.seats]
                events = session.submit(human_action(view, rng))
            else:
                events = session.play_bot()
        assert [seat.stack for seat in table.seats] == session.stacks
        assert table.pot == 0 and not table.in_hand
    assert turns > 60


# --- 액션 버튼 ---


def test_buttons_are_disabled_when_it_is_not_my_turn(bar: ActionBar) -> None:
    buttons = [*bar.size_buttons, bar.fold_button, bar.passive_button, bar.raise_button]
    assert not any(button.isEnabled() for button in [*buttons, bar.all_in_button])


def test_preflop_size_buttons_show_label_and_chips(bar: ActionBar) -> None:
    bar.show_turn(build_player_view(make_hand()))
    texts = [b.text() for b in bar.size_buttons if not b.isHidden()]
    assert texts == ["2.5BB\n125", "3BB\n150", "4BB\n200", "올인\n5,000"]
    assert bar.passive_button.text() == "콜 50"
    assert bar.raise_button.text() == "레이즈 100"


def test_flop_buttons_use_pot_percentages_and_disable_small_ones(bar: ActionBar) -> None:
    hand = make_hand()
    play(hand, (UTG, FOLD), (CO, FOLD), (BTN, FOLD), (SB, CALL), (BB, CHECK))
    bar.show_turn(build_player_view(hand))  # 팟 100, 최소 벳 50
    states = {b.text().split("\n")[0]: b.isEnabled() for b in bar.size_buttons}
    assert states == {
        "20%": False, "30%": False, "50%": True, "75%": True, "100%": True, "올인": True,
    }  # fmt: skip
    assert not bar.fold_button.isEnabled()
    assert bar.passive_button.text() == "체크"
    assert bar.raise_button.text() == "벳 50"


def test_size_button_sets_amount_and_raise_sends_it(bar: ActionBar) -> None:
    actions = chosen(bar)
    bar.show_turn(build_player_view(make_hand()))
    bar.size_buttons[1].click()
    assert (bar.amount.value(), bar.slider.value()) == (150, 150)
    assert actions == []  # 금액만 고르고, 레이즈를 눌러야 확정된다
    bar.raise_button.click()
    assert actions == [Action.raise_to(150)]
    assert not bar.raise_button.isEnabled()  # 두 번 보내지 않는다


def test_slider_and_typed_amount_stay_in_sync(bar: ActionBar) -> None:
    actions = chosen(bar)
    bar.show_turn(build_player_view(make_hand()))
    bar.slider.setValue(777)
    assert bar.amount.value() == 777
    line = bar.amount.lineEdit()
    line.setText("1234")
    bar.raise_button.click()
    assert actions == [Action.raise_to(1234)]


def test_amount_cannot_leave_the_legal_range(bar: ActionBar) -> None:
    bar.show_turn(build_player_view(make_hand()))
    bar.amount.setValue(3)
    assert bar.amount.value() == 100
    bar.amount.setValue(99_999)
    assert bar.amount.value() == 5000
    assert bar.raise_button.text() == "올인 5,000"


def test_all_in_needs_two_clicks(bar: ActionBar) -> None:
    actions = chosen(bar)
    bar.show_turn(build_player_view(make_hand()))
    bar.all_in_button.click()
    assert actions == []
    bar.all_in_button.click()
    assert actions == [Action.raise_to(5000)]


def test_short_stack_facing_a_big_bet(bar: ActionBar) -> None:
    hand = make_hand(stacks=[5000, 5000, 5000, 5000, 200])
    play(hand, (UTG, Action.raise_to(500)))
    bar.show_turn(build_player_view(hand))
    assert bar.passive_button.text() == "콜 200 (올인)"
    assert bar.all_in_button.isEnabled()
    assert not bar.raise_button.isEnabled() and not bar.slider.isEnabled()


def test_raise_is_disabled_when_a_short_all_in_does_not_reopen(bar: ActionBar) -> None:
    hand = make_hand(stacks=[600, 5000, 5000, 5000, 5000])
    play(hand, (UTG, Action.raise_to(500)), (CO, FOLD), (BTN, Action.raise_to(600)))
    play(hand, (SB, FOLD), (BB, FOLD))
    bar.show_turn(build_player_view(hand))
    assert bar.passive_button.isEnabled() and bar.fold_button.isEnabled()
    for button in (bar.raise_button, bar.all_in_button, *bar.size_buttons):
        assert not button.isEnabled()


# --- 진행과 승률 패널 ---


def play_through(app: QApplication, window: MainWindow, hands: int) -> None:
    """승률이 나올 때까지 기다린 뒤 체크/콜 버튼을 직접 누르며 친다."""
    finished: list[int] = []

    def press(_values: object) -> None:
        QTimer.singleShot(0, window.action_bar.passive_button.click)

    def next_hand() -> None:
        finished.append(1)
        if len(finished) < hands:
            QTimer.singleShot(0, window.next_hand.click)

    window.controller.panel_ready.connect(press)
    window.controller.hand_finished.connect(next_hand)
    window.start_hand()
    wait_until(app, lambda: len(finished) == hands)


@pytest.mark.parametrize("visible", [True, False])
def test_played_hands_are_saved_with_panel_visibility(
    app: QApplication, window: MainWindow, tmp_path: Path, visible: bool
) -> None:
    window.show_panel.setChecked(visible)
    assert window.panel.isHidden() is not visible
    play_through(app, window, hands=4)
    with HandStore(tmp_path / "ui.db") as store:
        records = [store.load_hand(i) for i in store.hand_ids()]
    assert len(records) == 4
    for record in records:
        replay(record)
    seen = {d.panel.was_visible for r in records for d in r.decisions if d.panel}
    assert seen == {visible}


def test_panel_is_computed_off_the_ui_thread(
    app: QApplication, window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    """계산이 오래 걸려도 창은 계속 반응하고, 기다리지 않고 액션할 수 있다."""
    release, threads = threading.Event(), []

    def slow(view: PlayerView, rng: np.random.Generator) -> PanelValues:
        threads.append(threading.current_thread())
        release.wait(10)
        return compute_panel(view, rng, 100)

    monkeypatch.setattr(controller_module, "compute_panel", slow)
    results: list[object] = []
    window.controller.panel_ready.connect(results.append)
    window.start_hand()
    wait_until(app, window.action_bar.passive_button.isEnabled)
    wait_until(app, lambda: bool(threads))
    assert threads[0] is not threading.main_thread()
    assert "계산 중" in window.panel.note.text()

    window.action_bar.fold_button.click()  # 계산이 끝나기 전에 액션
    release.set()
    wait_until(app, window.next_hand.isEnabled)
    window.controller.close()
    app.processEvents()
    assert results == []  # 늦게 도착한 옛날 값은 보여주지 않는다


def test_thinking_time_is_one_to_four_seconds_and_unrelated_to_decisions(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    """같은 시드면 봇이 누구든, 무엇을 하든 기다리는 시간의 순서가 같다."""

    def delays(kind: BotKind) -> list[float]:
        found: list[float] = []
        session = GameSession([create_bot(kind) for _ in range(5)], 9)
        game = GameController(session, ["봇"] * 5, Speed.INSTANT)

        def record(milliseconds: float) -> None:
            if game._thinking:
                found.append(milliseconds / 1000)

        monkeypatch.setattr(game, "_wait", record)
        game.start_hand()
        for _ in range(400):
            game._step()
        game.close()
        return found

    first, second = delays(BotKind.CALLER), delays(BotKind.MANIAC)
    assert len(first) >= 5
    assert all(THINKING_SECONDS[0] <= d <= THINKING_SECONDS[1] for d in first)
    shared = min(len(first), len(second))
    assert first[:shared] == second[:shared]


def test_hand_can_be_closed_while_waiting(app: QApplication, window: MainWindow) -> None:
    window.start_hand()
    app.processEvents()
    window.close()


def test_bot_personalities_never_reach_the_screen(app: QApplication, window: MainWindow) -> None:
    play_through(app, window, hands=4)
    assert window.controller.names == ["나", "bot1", "bot2", "bot3", "bot4"]
    widgets: list[Any] = window.findChildren(QWidget)
    texts = [window.log.toPlainText(), *(tip for _, tip in window.table._tips)]
    texts += [w.text() for w in widgets if hasattr(w, "text")] + [w.toolTip() for w in widgets]
    for kind in BotKind:
        assert not any(kind.value in text for text in texts)


# --- 용어 설명 ---


def test_glossary_covers_terms_on_screen() -> None:
    needed: set[str] = {
        *(p.value for p in Position if p != Position.HJ),
        *CATEGORY_NAMES.values(), *STREET_NAMES.values(),
        "팟", "팟 오즈", "레인지", "폴드", "체크", "콜", "벳", "레이즈", "올인",
        "리바이", "사이드팟", "빅 블라인드", "스몰 블라인드",
    }  # fmt: skip
    assert needed <= set(GLOSSARY)


@pytest.mark.parametrize(
    ("text", "word", "expected"),
    [
        ("bot2: 레이즈 150", "레이즈", "레이즈"),
        ("사이드팟 1 300: 나 300", "팟", "사이드팟"),
        ("bot1: 빅 블라인드 50", "빅", "빅 블라인드"),
        ("나의 패: A♠ K♦", "A♠", None),
    ],
)
def test_term_at_finds_the_longest_term(text: str, word: str, expected: str | None) -> None:
    assert term_at(text, text.index(word)) == expected


def test_every_labelled_widget_has_a_tooltip(app: QApplication, window: MainWindow) -> None:
    from holdem.ui.term_widgets import TermLabel

    labels: list[Any] = window.findChildren(TermLabel)
    assert len(labels) >= 12
    assert all(label.toolTip() for label in labels)
