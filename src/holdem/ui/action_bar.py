"""액션 버튼과 벳 금액 선택."""

from PySide6.QtCore import QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from holdem.core.actions import Action, ActionType
from holdem.core.bet_sizing import SizeOption, size_options
from holdem.ui.glossary import explain
from holdem.view.player_view import PlayerView

MAX_SIZE_BUTTONS = 6
CONFIRM_MS = 3_000


class ActionBar(QWidget):
    action_chosen = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self._view: PlayerView | None = None
        self._options: list[SizeOption] = []

        self.size_buttons = [QPushButton() for _ in range(MAX_SIZE_BUTTONS)]
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.amount = QSpinBox()
        self.amount.setGroupSeparatorShown(True)
        self.amount.setSuffix(" 칩")
        self.amount.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.fold_button = QPushButton("폴드")
        self.passive_button = QPushButton("체크")
        self.raise_button = QPushButton("벳")
        self.all_in_button = QPushButton("올인")
        self._confirm = QTimer(self)
        self._confirm.setSingleShot(True)
        self._confirm.setInterval(CONFIRM_MS)

        self._build_layout()
        self._connect()
        self.clear()

    def _build_layout(self) -> None:
        sizes = QHBoxLayout()
        for button in self.size_buttons:
            button.setProperty("kind", "size")
            sizes.addWidget(button, 1)
        amounts = QHBoxLayout()
        amounts.addWidget(self.slider, 1)
        amounts.addWidget(self.amount)
        actions = QGridLayout()
        for column, (button, kind) in enumerate(
            [
                (self.fold_button, "fold"),
                (self.passive_button, "call"),
                (self.raise_button, "raise"),
                (self.all_in_button, "allin"),
            ]
        ):
            button.setProperty("kind", kind)
            button.setMinimumHeight(44)
            actions.addWidget(button, 0, column)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(sizes)
        layout.addLayout(amounts)
        layout.addLayout(actions)
        for button, key in (
            (self.fold_button, "F"),
            (self.passive_button, "C"),
            (self.raise_button, "R"),
        ):
            button.setShortcut(key)
        self.fold_button.setToolTip(explain("폴드") + "단축키 F")
        self.all_in_button.setToolTip(explain("올인") + "실수로 누르지 않게 두 번 눌러야 합니다.")

    def _connect(self) -> None:
        for index, button in enumerate(self.size_buttons):
            button.clicked.connect(lambda _=False, i=index: self._pick_size(i))
        self.slider.valueChanged.connect(self.amount.setValue)
        self.amount.valueChanged.connect(self._on_amount_changed)
        self.fold_button.clicked.connect(lambda: self._choose(Action.fold()))
        self.passive_button.clicked.connect(self._choose_passive)
        self.raise_button.clicked.connect(self._choose_raise)
        self.all_in_button.clicked.connect(self._choose_all_in)
        self._confirm.timeout.connect(self._reset_all_in_text)

    # --- 상태 ---

    def clear(self) -> None:
        """내 차례가 아니면 모두 끈다."""
        self._view = None
        self._confirm.stop()
        self._reset_all_in_text()
        for widget in (
            *self.size_buttons, self.slider, self.amount,
            self.fold_button, self.passive_button, self.raise_button, self.all_in_button,
        ):  # fmt: skip
            widget.setEnabled(False)

    def show_turn(self, view: PlayerView) -> None:
        self._view = view
        legal = view.legal
        self.fold_button.setEnabled(legal.can_fold)
        self.passive_button.setEnabled(True)
        if legal.can_check:
            self.passive_button.setText("체크")
            self.passive_button.setToolTip(explain("체크") + "단축키 C")
        else:
            suffix = " (올인)" if legal.call_is_all_in else ""
            self.passive_button.setText(f"콜 {legal.to_call:,}{suffix}")
            self.passive_button.setToolTip(explain("콜") + "단축키 C")
        self.all_in_button.setEnabled(legal.all_in_action() is not None)
        self._show_sizes(view)

        for widget in (self.slider, self.amount, self.raise_button):
            widget.setEnabled(legal.can_raise)
        term = "벳" if legal.raise_type == ActionType.BET else "레이즈"
        self.raise_button.setToolTip(explain(term) + "단축키 R")
        if legal.can_raise:
            with QSignalBlocker(self.slider), QSignalBlocker(self.amount):
                self.slider.setRange(legal.min_raise_to, legal.max_raise_to)
                self.slider.setPageStep(view.big_blind)
                self.slider.setSingleStep(5)
                self.amount.setRange(legal.min_raise_to, legal.max_raise_to)
                self.amount.setSingleStep(view.small_blind)
            self._on_amount_changed(legal.min_raise_to)
        else:
            self.raise_button.setText(term)

    def _show_sizes(self, view: PlayerView) -> None:
        self._options = size_options(
            view.legal,
            street=view.street,
            pot=view.pot,
            current_bet=view.current_bet,
            my_street_bet=view.me.street_bet,
            big_blind=view.big_blind,
        )
        for index, button in enumerate(self.size_buttons):
            button.setVisible(index < len(self._options))
            if index >= len(self._options):
                continue
            option = self._options[index]
            button.setText(f"{option.label}\n{option.to:,}")
            button.setEnabled(option.action is not None and view.legal.can_raise)
            if option.label.endswith("%"):
                button.setToolTip(
                    f"<p>팟의 {option.label} 크기입니다. 콜할 금액이 있으면 "
                    "콜한 뒤의 팟을 기준으로 계산합니다.</p>"
                )
            else:
                button.setToolTip(explain("올인" if option.label == "올인" else "BB"))

    # --- 입력 ---

    def _pick_size(self, index: int) -> None:
        self.amount.setValue(self._options[index].to)

    def _on_amount_changed(self, value: int) -> None:
        with QSignalBlocker(self.slider), QSignalBlocker(self.amount):
            self.slider.setValue(value)
            self.amount.setValue(value)
        if self._view and self._view.legal.can_raise:
            if value == self._view.legal.max_raise_to:
                self.raise_button.setText(f"올인 {value:,}")
            else:
                bet = self._view.legal.raise_type == ActionType.BET
                self.raise_button.setText(f"{'벳' if bet else '레이즈'} {value:,}")

    def _choose_passive(self) -> None:
        if self._view:
            self._choose(Action.check() if self._view.legal.can_check else Action.call())

    def _choose_raise(self) -> None:
        if self._view:
            self.amount.interpretText()  # 입력 중이던 숫자를 확정한다
            self._choose(self._view.legal.raise_action(self.amount.value()))

    def _choose_all_in(self) -> None:
        action = self._view.legal.all_in_action() if self._view else None
        if action is None:
            return
        if self._confirm.isActive():
            self._choose(action)
        else:
            self.all_in_button.setText("한 번 더 누르면 올인")
            self._confirm.start()

    def _reset_all_in_text(self) -> None:
        self.all_in_button.setText("올인")

    def _choose(self, action: Action) -> None:
        self.clear()
        self.action_chosen.emit(action)
