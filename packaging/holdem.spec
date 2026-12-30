# PyInstaller 설정. 저장소 루트에서 실행한다:
#   uv run pyinstaller --noconfirm packaging/holdem.spec
from pathlib import Path

ROOT = Path(SPECPATH).parent

a = Analysis(
    [str(ROOT / "src" / "holdem" / "__main__.py")],
    pathex=[str(ROOT / "src")],
    excludes=["tkinter"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    exclude_binaries=True,
    name="HoldemTrainer",
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="HoldemTrainer", upx=False)
