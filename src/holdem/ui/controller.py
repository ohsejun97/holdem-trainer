"""게임을 화면 속도에 맞춰 한 걸음씩 진행한다.

QTimer로 기다리므로 창이 멈추지 않는다. 승률 패널은 오래 걸릴 수 있어 별도 스레드에서 계산한다.
"""

from collections import deque
from concurrent.futures import ThreadPoolExecutor
from enum import Enum
from typing import Final

from PySide6.QtCore import QObject, QTimer, Signal

from holdem.analysis.panel import PanelValues, compute_panel
from holdem.core.actions import Action, ActionTaken
from holdem.engine.events import (
    BlindPosted,
    BoardDealt,
    Event,
    HandsRevealed,
    HandStarted,
    HoleCardsDealt,
    PotAwarded,
)
from holdem.session.game import GameSession
from holdem.session.narration import narrate
from holdem.session.records import PanelSnapshot
from holdem.ui.table_state import TableState
from holdem.view.player_view import PlayerView

THINKING_SECONDS: Final = (1.0, 4.0)
"""봇이 액션하기 전에 기다리는 시간. 패나 결정과 상관없이 정한다."""

EVENT_MS: Final[dict[type, int]] = {
    HandStarted: 400,
    BlindPosted: 250,
    HoleCardsDealt: 500,
    ActionTaken: 350,
    BoardDealt: 900,
    HandsRevealed: 1300,
    PotAwarded: 700,
}


class Speed(Enum):
    NORMAL = 1.0
    FAST = 0.12
    INSTANT = 0.0  # 테스트와 빌드 검증용


class GameController(QObject):
    table_changed = Signal()
    narrated = Signal(str)
    turn_started = Signal(object)
    """내 차례. PlayerView를 보낸다."""
    turn_ended = Signal()
    panel_ready = Signal(object)
    hand_finished = Signal()
    _panel_computed = Signal(int, object)

    def __init__(self, session: GameSession, names: list[str], speed: Speed) -> None:
        super().__init__()
        self.session = session
        self.names = names
        self.table = TableState(names)
        self.speed = speed
        self.panel_visible = True

        self._events: deque[Event] = deque()
        self._thinking = False
        self._turn = 0
        self._view: PlayerView | None = None
        self._panel: PanelValues | None = None
        self._panel_was_seen = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._step)
        self._worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="panel")
        self._panel_computed.connect(self._on_panel_computed)

    # --- 화면에서 부르는 것 ---

    def start_hand(self) -> None:
        self._events.extend(self.session.start_hand())
        for name, amount in zip(self.names, self.session.rebuys, strict=True):
            if amount:
                self.narrated.emit(f"{name}: 칩을 모두 잃어 {amount:,}을 리바이합니다.")
        self._wait(0)

    def submit(self, action: Action) -> None:
        if self._view is None:
            return
        snapshot = PanelSnapshot(self._panel, self._panel_was_seen) if self._panel else None
        self._events.extend(self.session.submit(action, snapshot))
        self._view = None
        self.table.actor = None
        self.turn_ended.emit()
        self._wait(0)

    def set_panel_visible(self, visible: bool) -> None:
        self.panel_visible = visible
        if visible and self._panel is not None:
            self._panel_was_seen = True

    def set_speed(self, speed: Speed) -> None:
        """기다리는 중이었다면 새 속도로 바로 이어 간다."""
        self.speed = speed
        if self._timer.isActive() and speed != Speed.NORMAL:
            self._timer.start(0)

    def close(self) -> None:
        self._timer.stop()
        self._worker.shutdown(wait=True)

    # --- 진행 ---

    def _wait(self, milliseconds: float) -> None:
        self._timer.start(round(milliseconds * self.speed.value))

    def _step(self) -> None:
        if self._events:
            self._show(self._events.popleft())
        elif self.session.current_actor is None:
            self.table.actor = None
            self.table_changed.emit()
            self.hand_finished.emit()
        elif self.session.is_human_turn:
            self._begin_human_turn()
        elif not self._thinking:
            self._thinking = True
            self.table.actor = self.session.current_actor
            self.table_changed.emit()
            self._wait(1000 * self.session.delay_rng.uniform(*THINKING_SECONDS))
        else:
            self._thinking = False
            self.table.actor = None
            self._events.extend(self.session.play_bot())
            self._step()

    def _show(self, event: Event) -> None:
        self.table.apply(event)
        self.table_changed.emit()
        line = narrate(event, self.names)
        if line:
            self.narrated.emit(line)
        self._wait(EVENT_MS.get(type(event), 0))

    def _begin_human_turn(self) -> None:
        view = self.session.human_view()
        rng = self.session.panel_rng()
        self._view, self._panel, self._panel_was_seen = view, None, False
        self._turn += 1
        turn = self._turn
        self.table.actor = view.my_seat
        self.table_changed.emit()
        self.turn_started.emit(view)

        def compute() -> None:
            try:
                result: object = compute_panel(view, rng)
            except Exception as error:
                result = error
            self._panel_computed.emit(turn, result)

        self._worker.submit(compute)

    def _on_panel_computed(self, turn: int, result: object) -> None:
        if isinstance(result, Exception):
            raise result
        if turn != self._turn or self._view is None:
            return  # 이미 액션한 뒤에 도착한 옛날 값
        assert isinstance(result, PanelValues)
        self._panel = result
        self._panel_was_seen = self.panel_visible
        self.panel_ready.emit(result)
