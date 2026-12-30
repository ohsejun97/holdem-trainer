"""메인 창. 위젯을 놓고 컨트롤러의 신호를 연결한다."""

from PySide6.QtCore import QSettings
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from holdem import __version__
from holdem.ui.action_bar import ActionBar
from holdem.ui.controller import GameController, Speed
from holdem.ui.panel_widget import PanelWidget
from holdem.ui.style import STYLE
from holdem.ui.table_widget import TableWidget
from holdem.ui.term_widgets import DealerLog, TermLabel
from holdem.view.player_view import PlayerView

WINDOW_TITLE = "홀덤 연습 게임"


class MainWindow(QMainWindow):
    def __init__(self, controller: GameController, settings: QSettings | None) -> None:
        super().__init__()
        self.controller = controller
        self._settings = settings
        self.setWindowTitle(f"{WINDOW_TITLE} v{__version__}")
        self.setStyleSheet(STYLE)
        self.resize(1240, 820)

        session = controller.session
        self.table = TableWidget(controller.table, session.config.big_blind)
        self.action_bar = ActionBar()
        self.panel = PanelWidget()
        self.log = DealerLog()
        self.next_hand = QPushButton("다음 핸드 (N)")
        self.next_hand.setObjectName("next")
        self.next_hand.setShortcut("N")
        self.next_hand.setMinimumHeight(38)
        self.result = QLabel()
        self.show_panel = QCheckBox("승률 패널 보기")
        self.show_panel.setToolTip("끄고 직접 계산해 본 뒤 켜서 맞춰볼 수 있습니다.")
        self.fast = QCheckBox("빠른 진행")
        self.fast.setToolTip("상대가 생각하는 시간과 연출을 줄입니다.")

        self._build_layout()
        self._connect()
        self._load_settings()
        self._show_result()

    def _build_layout(self) -> None:
        left = QVBoxLayout()
        left.addWidget(self.table, 1)
        left.addWidget(self.action_bar)

        status = QHBoxLayout()
        status.addWidget(TermLabel("내 손익", "리바이"))
        status.addWidget(self.result, 1)

        panel_card = QFrame()
        panel_card.setObjectName("card")
        card = QVBoxLayout(panel_card)
        card.addWidget(self.show_panel)
        card.addWidget(self.panel)

        right = QVBoxLayout()
        right.addLayout(status)
        right.addWidget(panel_card)
        right.addWidget(self.log, 1)
        right.addWidget(self.fast)
        right.addWidget(self.next_hand)
        side = QWidget()
        side.setLayout(right)
        side.setFixedWidth(350)
        right.setContentsMargins(0, 0, 0, 0)

        root = QWidget()
        root.setObjectName("root")
        layout = QHBoxLayout(root)
        layout.setContentsMargins(14, 12, 14, 14)
        layout.setSpacing(14)
        layout.addLayout(left, 1)
        layout.addWidget(side)
        self.setCentralWidget(root)

    def _connect(self) -> None:
        c = self.controller
        c.table_changed.connect(self.table.update)
        c.narrated.connect(self.log.appendPlainText)
        c.turn_started.connect(self._on_turn_started)
        c.turn_ended.connect(self.panel.clear)
        c.turn_ended.connect(self.action_bar.clear)
        c.panel_ready.connect(self.panel.show_values)
        c.hand_finished.connect(self._on_hand_finished)
        self.action_bar.action_chosen.connect(c.submit)
        self.next_hand.clicked.connect(self.start_hand)
        self.show_panel.toggled.connect(self._on_panel_toggled)
        self.fast.toggled.connect(lambda on: c.set_speed(Speed.FAST if on else Speed.NORMAL))

    # --- 진행 ---

    def start_hand(self) -> None:
        self.next_hand.setEnabled(False)
        self.log.appendPlainText(f"\n── {self.controller.session.hand_number + 2}번째 핸드 ──")
        self.controller.start_hand()

    def _on_turn_started(self, view: PlayerView) -> None:
        self.panel.start_turn(view)
        self.action_bar.show_turn(view)

    def _on_hand_finished(self) -> None:
        self.next_hand.setEnabled(True)
        self._show_result()

    def _show_result(self) -> None:
        session = self.controller.session
        rebuys = session.total_rebuys[0]
        profit = session.stacks[0] - session.config.starting_stack - rebuys
        text = f"{profit:+,} ({profit / session.config.big_blind:+g}BB)"
        self.result.setText(text + (f", 리바이 {rebuys:,}" if rebuys else ""))

    def _on_panel_toggled(self, visible: bool) -> None:
        self.panel.setVisible(visible)
        self.controller.set_panel_visible(visible)

    # --- 설정과 종료 ---

    def _load_settings(self) -> None:
        def saved(key: str, default: bool) -> bool:
            return bool(self._settings.value(key, default, bool)) if self._settings else default

        self.show_panel.setChecked(saved("show_panel", True))
        if self._settings:
            self.fast.setChecked(saved("fast", False))

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._settings and self.controller.table.in_hand:
            answer = QMessageBox.question(
                self,
                "게임 종료",
                "진행 중인 핸드는 기록되지 않습니다. 종료할까요?",
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        if self._settings:
            self._settings.setValue("show_panel", self.show_panel.isChecked())
            self._settings.setValue("fast", self.fast.isChecked())
        self.controller.close()
        event.accept()
