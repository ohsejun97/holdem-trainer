"""승률 패널. 숫자만 보여주고 무엇을 하라고 권하지는 않는다."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QLabel, QProgressBar, QVBoxLayout, QWidget

from holdem.analysis.panel import PanelValues
from holdem.core.hand_rank import CATEGORY_NAMES, HandCategory
from holdem.ui.term_widgets import TermLabel
from holdem.view.player_view import PlayerView

EMPTY = "-"


class PanelWidget(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.random_equity = _value_label()
        self.range_equity = _value_label()
        self.required = _value_label()
        self.formula = QLabel()
        self.formula.setProperty("muted", True)
        self.note = QLabel()
        self.note.setProperty("muted", True)
        self.note.setWordWrap(True)
        self.note.setMinimumHeight(40)  # 두 줄이 되어도 아래 표가 밀리거나 글이 잘리지 않게 한다
        self.note.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.bars: dict[HandCategory, QProgressBar] = {}

        grid = QGridLayout()
        grid.setColumnStretch(0, 1)
        rows = [
            (TermLabel("랜덤 패 상대 승률", "승률"), self.random_equity),
            (TermLabel("레인지 상대 승률 (추정)", "레인지"), self.range_equity),
            (TermLabel("콜에 필요한 승률", "필요 승률"), self.required),
        ]
        for row, (label, value) in enumerate(rows):
            grid.addWidget(label, row, 0)
            grid.addWidget(value, row, 1)

        odds = QGridLayout()
        odds.setVerticalSpacing(3)
        for row, category in enumerate(reversed(HandCategory)):
            bar = QProgressBar()
            bar.setRange(0, 1000)
            bar.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.bars[category] = bar
            odds.addWidget(TermLabel(CATEGORY_NAMES[category]), row, 0)
            odds.addWidget(bar, row, 1)
        odds.setColumnStretch(1, 1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(grid)
        layout.addWidget(self.formula)
        layout.addWidget(self.note)
        title = QLabel("리버까지 갔을 때 내 족보")
        title.setProperty("heading", True)
        layout.addWidget(title)
        layout.addLayout(odds)
        self.clear()

    def clear(self) -> None:
        for label in (self.random_equity, self.range_equity, self.required):
            label.setText(EMPTY)
        self.formula.setText(" ")
        self.note.setText("내 차례가 되면 계산합니다.")
        for bar in self.bars.values():
            bar.setValue(0)
            bar.setFormat("")

    def start_turn(self, view: PlayerView) -> None:
        """필요 승률은 바로 알 수 있고, 나머지는 계산이 끝나면 채운다."""
        self.clear()
        self.note.setText("계산 중...")
        required = view.required_equity
        if required is None:
            self.required.setText("없음")
            self.formula.setText("콜할 금액이 없습니다.")
        else:
            self.required.setText(f"{required:.1%}")
            self.formula.setText(
                f"{view.to_call:,} ÷ ({view.contestable_pot:,} + {view.to_call:,})"
            )

    def show_values(self, values: PanelValues) -> None:
        self.random_equity.setText(f"{values.random_equity:.1%}")
        self.range_equity.setText(f"{values.range_equity:.1%}")
        self.note.setText(
            f"남은 상대 {values.opponents}명. 추정 승률은 상대의 액션으로 짐작한 값입니다."
        )
        for category, probability in zip(HandCategory, values.category_probabilities, strict=True):
            self.bars[category].setValue(round(probability * 1000))
            self.bars[category].setFormat(f"{probability:.1%}")


def _value_label() -> QLabel:
    label = QLabel(EMPTY)
    label.setProperty("value", True)
    label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    return label
