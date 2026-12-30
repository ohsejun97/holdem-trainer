"""한글이 나오는 글꼴을 고른다."""

from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase

WINDOWS_FONT = "Malgun Gothic"
WSL_FONT_FILES = [Path("/mnt/c/Windows/Fonts") / name for name in ("malgun.ttf", "malgunbd.ttf")]


def app_font() -> QFont:
    """Windows에서는 맑은 고딕을 쓴다. 개발용 WSL에는 한글 글꼴이 없어 Windows 것을 빌려 쓴다."""
    if WINDOWS_FONT not in QFontDatabase.families():
        for path in WSL_FONT_FILES:
            if path.exists():
                QFontDatabase.addApplicationFont(str(path))
    font = QFont()
    if WINDOWS_FONT in QFontDatabase.families():
        font.setFamily(WINDOWS_FONT)
    font.setPointSize(10)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return font
