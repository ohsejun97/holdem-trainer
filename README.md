# 홀덤 연습 게임

성향이 다른 봇 4명과 치면서 실력을 키우는 1인용 텍사스 홀덤 게임입니다.

- 요구사항: [docs/spec.md](docs/spec.md)
- 설계 결정과 이유: [docs/decisions.md](docs/decisions.md)

## 개발

```bash
uv sync
uv run holdem        # 실행
uv run pytest        # 테스트
```

핸드 기록은 Windows에서 `%LOCALAPPDATA%\HoldemTrainer\hands.db`, Linux에서 `~/.local/share/HoldemTrainer/hands.db`에 저장됩니다.

화면 없이 봇끼리 치고 기록을 재생할 수도 있습니다.

```bash
uv run python -m holdem.cli simulate --hands 1000 --db sim.db
uv run python -m holdem.cli verify --db sim.db
uv run python -m holdem.cli replay --db sim.db --hand 1
```
