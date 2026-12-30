"""시작 패 169가지의 순위표를 만들어 analysis/preflop_table.py에 쓴다.

순위 = 1:1 승률 순위와 5인 팟 승률 순위의 평균. 1:1만 보면 K2o 같은 패가, 여러 명만 보면
작은 수딧 커넥터가 지나치게 높아져서 둘을 섞는다.

    uv run python scripts/build_preflop_table.py
"""

from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from holdem.analysis.combos import COMBO_CLASSES, COMBOS
from holdem.analysis.equity import RANDOM_OPPONENT, equity
from holdem.core.cards import Card

ITERATIONS = 200_000
WORKERS = 6
TARGET = Path(__file__).parents[1] / "src" / "holdem" / "analysis" / "preflop_table.py"
CLASSES = sorted(set(COMBO_CLASSES))


def equities(name: str) -> tuple[float, float]:
    hole = [Card(int(c)) for c in COMBOS[COMBO_CLASSES.index(name)]]
    rng = np.random.default_rng([20_260, CLASSES.index(name)])
    one, four = (
        np.mean([equity(hole, (), [RANDOM_OPPONENT] * n, ITERATIONS // 10, rng) for _ in range(10)])
        for n in (1, 4)
    )
    return float(one), float(four)


def main() -> None:
    with ProcessPoolExecutor(WORKERS) as pool:
        table = np.array(list(pool.map(equities, CLASSES)))
    ranks = (-table).argsort(axis=0).argsort(axis=0)
    order = [CLASSES[i] for i in np.lexsort((-table[:, 0], ranks.sum(axis=1)))]
    lines = [" ".join(order[i : i + 13]) for i in range(0, len(order), 13)]
    body = "\n".join(lines)
    TARGET.write_text(
        '"""시작 패 169가지를 강한 순서로 늘어놓은 표.\n\n'
        "scripts/build_preflop_table.py가 만든 파일이므로 직접 고치지 않는다.\n"
        f'"""\n\nPREFLOP_ORDER = """\n{body}\n""".split()  # noqa: SIM905\n',
        encoding="utf-8",
    )
    for name in ("AA", "KK", "AKs", "22", "72o"):
        print(name, table[CLASSES.index(name)].round(4))
    print(body)


if __name__ == "__main__":
    main()
