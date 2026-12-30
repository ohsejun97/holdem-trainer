"""포커 용어에 마우스를 올리면 설명이 뜨는 위젯."""

from PySide6.QtCore import QEvent
from PySide6.QtGui import QHelpEvent
from PySide6.QtWidgets import QLabel, QPlainTextEdit, QToolTip

from holdem.ui.glossary import explain, term_at


class TermLabel(QLabel):
    """설명이 있는 용어. 점선 밑줄로 표시한다."""

    def __init__(self, text: str, term: str | None = None) -> None:
        super().__init__(text)
        self.setProperty("term", True)
        self.setToolTip(explain(term or text))


class DealerLog(QPlainTextEdit):
    """딜러의 진행 멘트. 글 속의 용어 위에서도 설명이 뜬다."""

    def __init__(self) -> None:
        super().__init__()
        self.setReadOnly(True)
        self.setMaximumBlockCount(2_000)

    def term_under(self, event: QHelpEvent) -> str | None:
        cursor = self.cursorForPosition(self.viewport().mapFromGlobal(event.globalPos()))
        return term_at(cursor.block().text(), cursor.positionInBlock())

    def viewportEvent(self, event: QEvent) -> bool:
        if isinstance(event, QHelpEvent) and event.type() == QEvent.Type.ToolTip:
            term = self.term_under(event)
            if term:
                QToolTip.showText(event.globalPos(), explain(term), self)
            else:
                QToolTip.hideText()
            return True
        return super().viewportEvent(event)
