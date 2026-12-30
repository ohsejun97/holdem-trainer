"""공용 테스트 설정."""

import os

# 화면이 없는 CI에서도 Qt 테스트가 돌도록 한다.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
