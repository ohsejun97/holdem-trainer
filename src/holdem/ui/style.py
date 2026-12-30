"""화면 전체의 색과 모양."""

STYLE = """
QMainWindow, QWidget#root { background: #171d23; }
QLabel, QCheckBox { color: #e6eaee; background: transparent; }
QLabel[muted="true"] { color: #9aa6b2; }
QLabel[heading="true"] { font-weight: bold; margin-top: 6px; }
QLabel[value="true"] { font-size: 17px; font-weight: bold; }
QLabel[term="true"] { border-bottom: 1px dotted #6f7d8a; }
QFrame#card { background: #1f272f; border: 1px solid #2d3741; border-radius: 10px; }
QPlainTextEdit { background: #1f272f; color: #dfe5ea; border: 1px solid #2d3741;
                 border-radius: 8px; padding: 6px; }
QPushButton { background: #33404c; color: #f4f6f8; border: none; border-radius: 7px;
              padding: 6px 10px; font-weight: bold; }
QPushButton:hover { background: #40505f; }
QPushButton:disabled { background: #242c34; color: #5d6974; }
QPushButton:focus { border: 1px solid #f2c14e; }
QPushButton[kind="fold"]:enabled { background: #6b3036; }
QPushButton[kind="call"]:enabled { background: #2b6a4b; }
QPushButton[kind="raise"]:enabled { background: #2f5d92; }
QPushButton[kind="allin"]:enabled { background: #8a5a16; }
QPushButton#next:enabled { background: #f2c14e; color: #20262c; }
QSpinBox { background: #242c34; color: #f4f6f8; border: 1px solid #3a4652; border-radius: 6px;
           padding: 4px 6px; min-width: 110px; }
QSpinBox:disabled { color: #5d6974; }
QSlider::groove:horizontal { height: 6px; background: #33404c; border-radius: 3px; }
QSlider::handle:horizontal { width: 18px; margin: -6px 0; border-radius: 9px; background: #f2c14e; }
QSlider::handle:horizontal:disabled { background: #46525e; }
QProgressBar { background: #242c34; border: none; border-radius: 4px; height: 17px;
               color: #f4f6f8; font-size: 11px; padding-right: 4px; }
QProgressBar::chunk { background: #2f6f8f; border-radius: 4px; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid #6f7d8a; border-radius: 4px;
                       background: #242c34; }
QCheckBox::indicator:checked { background: #f2c14e; border-color: #f2c14e; }
QScrollBar:vertical { background: transparent; width: 10px; }
QScrollBar::handle:vertical { background: #46525e; border-radius: 5px; min-height: 24px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QToolTip { background: #fdf8ea; color: #20262c; border: 1px solid #c9b98a; padding: 6px; }
"""
