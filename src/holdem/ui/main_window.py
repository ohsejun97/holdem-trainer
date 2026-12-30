"""메인 창. 지금은 exe 빌드 검증용 빈 창이다."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QMainWindow

from holdem import __version__

WINDOW_TITLE = "홀덤 연습 게임"


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{WINDOW_TITLE} v{__version__}")
        self.resize(1100, 720)
        label = QLabel("홀덤 연습 게임 준비 중 ♠ ♥ ♦ ♣")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setCentralWidget(label)
