"""테이블 그림: 좌석, 카드, 칩, 보드."""

from math import cos, radians, sin
from typing import Final

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QHelpEvent, QPainter, QPaintEvent, QPen, QRadialGradient
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from holdem.core.cards import SUIT_SYMBOLS, Card
from holdem.session.narration import STREET_NAMES
from holdem.ui.glossary import explain, term_at
from holdem.ui.table_state import SeatState, TableState

SUIT_COLORS: Final = ("#1f8a4c", "#1f66d1", "#d02f3a", "#1d2430")
"""무늬마다 색을 다르게 해서 플러시 가능성이 눈에 잘 띄게 한다."""

DESIGN: Final = QSize(900, 560)
# 내 자리(0번)는 아래 가운데. 왼쪽 사람이 다음 차례이므로 시계 방향으로 놓는다
SEAT_ANGLES: Final = (90, 162, 234, 306, 18)
CENTER: Final = QPointF(450, 268)
SEAT_RADIUS: Final = (345, 196)
BET_RADIUS: Final = (215, 112)
MY_BET: Final = QPointF(560, 392)  # 내 카드와 겹치지 않게 옆으로 뺀다

GOLD: Final = QColor("#f2c14e")
TEXT: Final = QColor("#f4f6f8")
MUTED: Final = QColor("#a9b4bf")


class TableWidget(QWidget):
    def __init__(self, state: TableState, big_blind: int) -> None:
        super().__init__()
        self.state = state
        self._big_blind = big_blind
        self._tips: list[tuple[QRectF, str]] = []
        self.setMinimumSize(620, 390)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        scale, offset = self._layout()
        painter.translate(offset)
        painter.scale(scale, scale)
        self._tips = []
        self._draw_felt(painter)
        self._draw_center(painter)
        for index, seat in enumerate(self.state.seats):
            self._draw_bet(painter, index, seat)
        for index, seat in enumerate(self.state.seats):
            self._draw_seat(painter, index, seat)
        painter.end()

    def event(self, event: QEvent) -> bool:
        if isinstance(event, QHelpEvent) and event.type() == QEvent.Type.ToolTip:
            scale, offset = self._layout()
            point = (QPointF(event.pos()) - offset) / scale
            for rect, text in reversed(self._tips):
                if rect.contains(point):
                    QToolTip.showText(event.globalPos(), text, self)
                    return True
            QToolTip.hideText()
            return True
        return super().event(event)

    def _layout(self) -> tuple[float, QPointF]:
        scale = min(self.width() / DESIGN.width(), self.height() / DESIGN.height())
        left = (self.width() - DESIGN.width() * scale) / 2
        top = (self.height() - DESIGN.height() * scale) / 2
        return scale, QPointF(left, top)

    # --- 그리기 ---

    def _draw_felt(self, painter: QPainter) -> None:
        felt = QRectF(CENTER.x() - 330, CENTER.y() - 180, 660, 360)
        gradient = QRadialGradient(CENTER, 340)
        gradient.setColorAt(0, QColor("#2c7a59"))
        gradient.setColorAt(1, QColor("#1b5740"))
        painter.setPen(QPen(QColor("#3b2a1d"), 14))
        painter.setBrush(gradient)
        painter.drawRoundedRect(felt, 180, 180)

    def _draw_center(self, painter: QPainter) -> None:
        state = self.state
        if state.pot:
            text = f"팟 {state.pot:,}"
            rect = QRectF(CENTER.x() - 90, CENTER.y() - 78, 180, 26)
            self._text(painter, rect, text, 13, TEXT, bold=True)
            self._tips.append((rect, explain("팟")))
        width, height, gap = 50, 70, 8
        left = CENTER.x() - (5 * width + 4 * gap) / 2
        for i in range(5):
            rect = QRectF(left + i * (width + gap), CENTER.y() - 40, width, height)
            if i < len(state.board):
                _draw_card(painter, rect, state.board[i])
            else:
                painter.setPen(QPen(QColor(255, 255, 255, 40), 1.5, Qt.PenStyle.DashLine))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRoundedRect(rect, 6, 6)
        if state.in_hand:
            name = STREET_NAMES[state.street]
            rect = QRectF(CENTER.x() - 50, CENTER.y() + 34, 100, 20)
            self._text(painter, rect, name, 10, QColor("#b9d3c6"))
            self._tips.append((rect, explain(name)))

    def _draw_seat(self, painter: QPainter, index: int, seat: SeatState) -> None:
        center = _around(index, SEAT_RADIUS)
        box = QRectF(center.x() - 78, center.y() - 2, 156, 58)
        painter.setOpacity(0.45 if seat.folded else 1.0)

        self._draw_hole_cards(painter, index, seat, center)

        acting = self.state.actor == index
        border = GOLD if acting or seat.won else QColor("#46525e")
        painter.setPen(QPen(border, 3 if acting or seat.won else 1.5))
        painter.setBrush(QColor("#222b34"))
        painter.drawRoundedRect(box, 10, 10)

        name = QRectF(box.x() + 10, box.y() + 5, 96, 22)
        self._text(painter, name, seat.name, 11, TEXT, bold=True, align=Qt.AlignmentFlag.AlignLeft)
        if seat.position:
            badge = QRectF(box.right() - 46, box.y() + 7, 38, 18)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#3d5a73"))
            painter.drawRoundedRect(badge, 5, 5)
            self._text(painter, badge, seat.position.value, 8.5, TEXT, bold=True)
            self._tips.append((badge, explain(seat.position.value)))

        chips = QRectF(box.x() + 10, box.y() + 29, 136, 22)
        amount = f"{seat.stack:,}  ({seat.stack / self._big_blind:g}BB)"
        self._text(painter, chips, amount, 10, MUTED, align=Qt.AlignmentFlag.AlignLeft)
        self._tips.append((chips, explain("BB")))

        status = self._status(index, seat)
        if status:
            line = QRectF(box.x() - 20, box.bottom() + 3, box.width() + 40, 20)
            color = GOLD if acting or seat.won else TEXT
            self._text(painter, line, status, 10, color, bold=bool(seat.won))
            term = term_at(status, 0)
            if term:
                self._tips.append((line, explain(term)))
        painter.setOpacity(1.0)
        if self.state.button == index and seat.position:
            self._draw_button(painter, QPointF(box.x() - 4, box.y() + 2))

    def _status(self, index: int, seat: SeatState) -> str:
        if seat.won:
            return f"+{seat.won:,}" + (f"  {seat.hand_name}" if seat.hand_name else "")
        if seat.hand_name:
            return seat.hand_name
        if self.state.actor == index:
            return "내 차례" if index == 0 else "생각 중..."
        return seat.last_action

    def _draw_hole_cards(
        self, painter: QPainter, index: int, seat: SeatState, center: QPointF
    ) -> None:
        if not seat.position or (seat.folded and not seat.cards):
            return
        width, height = (54, 76) if index == 0 else (42, 59)
        top = center.y() - height - 6
        for i in range(2):
            rect = QRectF(center.x() + (i - 1) * (width + 4) + 2, top, width, height)
            if seat.cards:
                _draw_card(painter, rect, seat.cards[i])
            else:
                painter.setPen(QPen(QColor("#e8ebee"), 1.5))
                painter.setBrush(QColor("#8c2f39"))
                painter.drawRoundedRect(rect, 5, 5)

    def _draw_bet(self, painter: QPainter, index: int, seat: SeatState) -> None:
        if not seat.street_bet:
            return
        center = MY_BET if index == 0 else _around(index, BET_RADIUS)
        painter.setPen(QPen(QColor("#fff4d6"), 2, Qt.PenStyle.DotLine))
        painter.setBrush(GOLD)
        painter.drawEllipse(QPointF(center.x() - 28, center.y()), 9, 9)
        rect = QRectF(center.x() - 14, center.y() - 11, 70, 22)
        text = f"{seat.street_bet:,}"
        self._text(painter, rect, text, 11, TEXT, bold=True, align=Qt.AlignmentFlag.AlignLeft)

    def _draw_button(self, painter: QPainter, center: QPointF) -> None:
        painter.setPen(QPen(QColor("#20262c"), 1.5))
        painter.setBrush(QColor("#f7f3e8"))
        painter.drawEllipse(center, 12, 12)
        rect = QRectF(center.x() - 12, center.y() - 12, 24, 24)
        self._text(painter, rect, "D", 9, QColor("#20262c"), bold=True)
        self._tips.append((rect, explain("버튼")))

    def _text(
        self,
        painter: QPainter,
        rect: QRectF,
        text: str,
        size: float,
        color: QColor,
        *,
        bold: bool = False,
        align: Qt.AlignmentFlag = Qt.AlignmentFlag.AlignHCenter,
    ) -> None:
        painter.setFont(_font(painter, size, bold))
        painter.setPen(color)
        painter.drawText(rect, align | Qt.AlignmentFlag.AlignVCenter, text)


def _around(index: int, radius: tuple[int, int]) -> QPointF:
    angle = radians(SEAT_ANGLES[index])
    return CENTER + QPointF(radius[0] * cos(angle), radius[1] * sin(angle))


def _font(painter: QPainter, size: float, bold: bool) -> QFont:
    font = QFont(painter.font())
    font.setPixelSize(round(size * 1.33))
    font.setBold(bold)
    return font


def _draw_card(painter: QPainter, rect: QRectF, card: Card) -> None:
    painter.setPen(QPen(QColor("#c5ccd3"), 1))
    painter.setBrush(QColor("#fbfbf8"))
    painter.drawRoundedRect(rect, 6, 6)
    painter.setPen(QColor(SUIT_COLORS[card.suit]))
    rank = card.label[:-1]
    painter.setFont(_font(painter, rect.height() * 0.31, bold=True))
    top = QRectF(rect.x(), rect.y() + 2, rect.width(), rect.height() * 0.5)
    painter.drawText(top, Qt.AlignmentFlag.AlignCenter, rank)
    painter.setFont(_font(painter, rect.height() * 0.30, bold=False))
    bottom = QRectF(rect.x(), rect.center().y() - 2, rect.width(), rect.height() * 0.5)
    painter.drawText(bottom, Qt.AlignmentFlag.AlignCenter, SUIT_SYMBOLS[card.suit])
